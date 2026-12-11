from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import Response
from sqlalchemy import asc, desc
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.permissions import (
    PERM_IMAGES_ARCHIVE_ANY,
    PERM_IMAGES_READ_ALL,
    PERM_IMAGES_UPLOAD,
    can_access_image,
    can_edit_investigation,
    user_has_permission,
)
from app.core.security import sha256_hex
from app.db.base import generate_uuid, utc_now
from app.db.session import get_db
from app.models.audit import AppSetting
from app.models.image import ImageAsset
from app.models.investigation import Investigation, InvestigationAttachment
from app.models.processing import ProcessingJob
from app.models.user import User
from app.schemas.image import (
    AssociatedInvestigationRef,
    ImageListResponse,
    ImageOut,
    ImageProcessingSummaryOut,
    ImageVerifyResponse,
)
from app.services.audit import record_audit_event
from app.services.storage import LocalFilesystemStorage
from app.services.validation import validate_image_content

router = APIRouter(prefix="/images", tags=["Images"])


def _get_max_upload_bytes(db: Session) -> int:
    setting = db.query(AppSetting).filter(AppSetting.key == "max_upload_size_mb").first()
    if setting and isinstance(setting.value_json, (int, float)):
        return int(setting.value_json) * 1024 * 1024
    return get_settings().max_upload_bytes


def image_to_out(db: Session, image: ImageAsset) -> ImageOut:
    latest_completed = (
        db.query(ProcessingJob)
        .filter(ProcessingJob.image_id == image.id, ProcessingJob.status == "completed")
        .order_by(ProcessingJob.completed_at.desc(), ProcessingJob.created_at.desc())
        .first()
    )
    summary = None
    if latest_completed:
        summary = ImageProcessingSummaryOut(
            job_id=latest_completed.id,
            status=latest_completed.status,
            processing_method=latest_completed.processing_method,
            provider_id=latest_completed.provider_id,
            model_name=latest_completed.model_name,
            model_version=latest_completed.model_version,
            output_width=latest_completed.output_width,
            output_height=latest_completed.output_height,
            output_file_size_bytes=latest_completed.output_file_size_bytes,
            output_sha256_hash=latest_completed.output_sha256_hash,
            duration_ms=latest_completed.duration_ms,
            completed_at=latest_completed.completed_at,
        )

    attachments = (
        db.query(InvestigationAttachment)
        .filter(InvestigationAttachment.image_id == image.id)
        .all()
    )
    inv_refs = [
        AssociatedInvestigationRef(
            id=att.investigation.id,
            case_number=att.investigation.case_number,
            title=att.investigation.title,
            status=att.investigation.status,
        )
        for att in attachments
        if att.investigation is not None
    ]

    return ImageOut(
        id=image.id,
        original_filename=image.original_filename,
        mime_type=image.mime_type,
        image_format=image.image_format,
        file_size_bytes=image.file_size_bytes,
        width=image.width,
        height=image.height,
        sha256_hash=image.sha256_hash,
        uploaded_by_id=image.uploaded_by_id,
        uploaded_by_name=image.uploaded_by.full_name if image.uploaded_by else None,
        status=image.status,
        is_archived=image.is_archived,
        archived_at=image.archived_at,
        camera_label=image.camera_label,
        captured_at=image.captured_at,
        created_at=image.created_at,
        updated_at=image.updated_at,
        latest_completed_job=summary,
        investigations=inv_refs,
    )


def _get_accessible_image(db: Session, user: User, image_id: str) -> ImageAsset:
    image = db.query(ImageAsset).filter(ImageAsset.id == image_id).first()
    if not image:
        raise NotFoundError("Evidence image not found.")
    if not can_access_image(db, user, image):
        raise ForbiddenError("You are not authorized to access this evidence image.")
    return image


@router.post("/upload", response_model=List[ImageOut], status_code=201)
async def upload_images(
    request: Request,
    files: List[UploadFile] = File(...),
    investigation_id: Optional[str] = Form(default=None),
    camera_label: Optional[str] = Form(default=None),
    current_user: User = Depends(require_permission(PERM_IMAGES_UPLOAD)),
    db: Session = Depends(get_db),
):
    if not files:
        raise ValidationError("No files were provided for upload.")

    target_investigation: Optional[Investigation] = None
    if investigation_id:
        target_investigation = db.query(Investigation).filter(Investigation.id == investigation_id).first()
        if not target_investigation:
            raise NotFoundError("Target investigation not found.")
        if not can_edit_investigation(current_user, target_investigation):
            raise ForbiddenError("You do not have permission to attach evidence to this investigation.")

    max_bytes = _get_max_upload_bytes(db)
    storage = LocalFilesystemStorage()
    created_images: List[ImageAsset] = []

    for upload in files:
        raw_bytes = await upload.read()
        meta = validate_image_content(raw_bytes, max_bytes=max_bytes)

        image_id = generate_uuid()
        storage_key, sha256_digest = storage.save_original(image_id, meta.extension, raw_bytes)
        thumb_key = storage.save_thumbnail(image_id, meta.thumbnail_bytes)

        safe_filename = (upload.filename or f"cctv-{image_id[:8]}.{meta.extension}").strip()[:255]

        img_record = ImageAsset(
            id=image_id,
            original_filename=safe_filename,
            storage_key=storage_key,
            thumbnail_key=thumb_key,
            mime_type=meta.mime_type,
            image_format=meta.image_format,
            file_size_bytes=meta.file_size_bytes,
            width=meta.width,
            height=meta.height,
            sha256_hash=sha256_digest,
            uploaded_by_id=current_user.id,
            status="uploaded",
            camera_label=camera_label.strip() if camera_label else None,
        )
        db.add(img_record)
        db.flush()

        if target_investigation:
            db.add(
                InvestigationAttachment(
                    investigation_id=target_investigation.id,
                    image_id=img_record.id,
                    attached_by_id=current_user.id,
                )
            )
            record_audit_event(
                db,
                action="INVESTIGATION_IMAGE_ATTACHED",
                entity_type="investigation",
                entity_id=target_investigation.id,
                actor=current_user,
                ip_address=get_client_ip(request),
                details={"image_id": img_record.id, "case_number": target_investigation.case_number},
            )

        record_audit_event(
            db,
            action="IMAGE_UPLOAD",
            entity_type="image",
            entity_id=img_record.id,
            actor=current_user,
            ip_address=get_client_ip(request),
            details={
                "filename": safe_filename,
                "format": meta.image_format,
                "width": meta.width,
                "height": meta.height,
                "sha256": sha256_digest,
            },
        )
        created_images.append(img_record)

    db.commit()
    for img in created_images:
        db.refresh(img)
    return [image_to_out(db, img) for img in created_images]


@router.get("", response_model=ImageListResponse)
def list_images(
    search: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    processing_state: Optional[str] = Query(default=None),  # original_only | conventional | ai_enhanced
    archived: Optional[bool] = Query(default=False),
    investigation_id: Optional[str] = Query(default=None),
    sort_by: str = Query(default="created_at"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(ImageAsset)

    if not user_has_permission(current_user, PERM_IMAGES_READ_ALL):
        attached_ids = (
            db.query(InvestigationAttachment.image_id)
            .join(Investigation, Investigation.id == InvestigationAttachment.investigation_id)
            .filter(
                (Investigation.created_by_id == current_user.id)
                | (Investigation.assigned_officer_id == current_user.id)
            )
        )
        query = query.filter(
            (ImageAsset.uploaded_by_id == current_user.id) | (ImageAsset.id.in_(attached_ids))
        )

    if archived is not None:
        query = query.filter(ImageAsset.is_archived == archived)

    if status:
        query = query.filter(ImageAsset.status == status)

    if investigation_id:
        case_img_ids = db.query(InvestigationAttachment.image_id).filter(
            InvestigationAttachment.investigation_id == investigation_id
        )
        query = query.filter(ImageAsset.id.in_(case_img_ids))

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            ImageAsset.original_filename.ilike(term)
            | ImageAsset.sha256_hash.ilike(term)
            | ImageAsset.camera_label.ilike(term)
        )

    if processing_state == "original_only":
        completed_ids = db.query(ProcessingJob.image_id).filter(ProcessingJob.status == "completed")
        query = query.filter(~ImageAsset.id.in_(completed_ids))
    elif processing_state in ("conventional", "ai_enhanced"):
        method_ids = db.query(ProcessingJob.image_id).filter(
            ProcessingJob.status == "completed",
            ProcessingJob.processing_method == processing_state,
        )
        query = query.filter(ImageAsset.id.in_(method_ids))

    sort_col_map = {
        "created_at": ImageAsset.created_at,
        "original_filename": ImageAsset.original_filename,
        "file_size_bytes": ImageAsset.file_size_bytes,
        "status": ImageAsset.status,
    }
    sort_col = sort_col_map.get(sort_by, ImageAsset.created_at)
    order_fn = asc if sort_dir.lower() == "asc" else desc

    total = query.count()
    items = query.order_by(order_fn(sort_col)).offset(offset).limit(limit).all()
    return ImageListResponse(items=[image_to_out(db, img) for img in items], total=total)


@router.get("/{image_id}", response_model=ImageOut)
def get_image_detail(
    image_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = _get_accessible_image(db, current_user, image_id)
    return image_to_out(db, image)


@router.get("/{image_id}/original")
def stream_original_image(
    image_id: str,
    request: Request,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = _get_accessible_image(db, current_user, image_id)
    storage = LocalFilesystemStorage()
    if not storage.exists(image.storage_key):
        raise NotFoundError("Original evidence file is missing from storage.")

    raw = storage.read_bytes(image.storage_key)
    if download:
        record_audit_event(
            db,
            action="IMAGE_DOWNLOAD",
            entity_type="image",
            entity_id=image.id,
            actor=current_user,
            ip_address=get_client_ip(request),
            details={"variant": "original", "filename": image.original_filename},
            commit=True,
        )

    disposition = "attachment" if download else "inline"
    safe_name = image.original_filename.replace('"', "")
    return Response(
        content=raw,
        media_type=image.mime_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{safe_name}"',
            "X-Evidence-SHA256": image.sha256_hash,
        },
    )


@router.get("/{image_id}/thumbnail")
def stream_thumbnail(
    image_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = _get_accessible_image(db, current_user, image_id)
    storage = LocalFilesystemStorage()
    key = image.thumbnail_key or image.storage_key
    if not storage.exists(key):
        raise NotFoundError("Image thumbnail not found.")
    raw = storage.read_bytes(key)
    media = "image/jpeg" if image.thumbnail_key else image.mime_type
    return Response(content=raw, media_type=media)


@router.get("/{image_id}/verify", response_model=ImageVerifyResponse)
def verify_image_integrity(
    image_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = _get_accessible_image(db, current_user, image_id)
    storage = LocalFilesystemStorage()
    if not storage.exists(image.storage_key):
        raise NotFoundError("Original evidence file is missing from storage.")

    actual_hash = sha256_hex(storage.read_bytes(image.storage_key))
    intact = actual_hash == image.sha256_hash

    record_audit_event(
        db,
        action="IMAGE_INTEGRITY_VERIFIED",
        entity_type="image",
        entity_id=image.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"intact": intact, "expected_sha256": image.sha256_hash, "actual_sha256": actual_hash},
        commit=True,
    )

    return ImageVerifyResponse(
        image_id=image.id,
        expected_sha256=image.sha256_hash,
        actual_sha256=actual_hash,
        intact=intact,
        verified_at=utc_now(),
    )


@router.post("/{image_id}/archive", response_model=ImageOut)
def archive_image(
    image_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = _get_accessible_image(db, current_user, image_id)
    if not user_has_permission(current_user, PERM_IMAGES_ARCHIVE_ANY) and image.uploaded_by_id != current_user.id:
        raise ForbiddenError("Only the uploader or a Security Administrator may archive this image.")

    image.is_archived = True
    image.archived_at = utc_now()
    image.archived_by_id = current_user.id
    record_audit_event(
        db,
        action="IMAGE_ARCHIVED",
        entity_type="image",
        entity_id=image.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        commit=True,
    )
    db.refresh(image)
    return image_to_out(db, image)


@router.post("/{image_id}/unarchive", response_model=ImageOut)
def unarchive_image(
    image_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = _get_accessible_image(db, current_user, image_id)
    if not user_has_permission(current_user, PERM_IMAGES_ARCHIVE_ANY) and image.uploaded_by_id != current_user.id:
        raise ForbiddenError("Only the uploader or a Security Administrator may restore this image.")

    image.is_archived = False
    image.archived_at = None
    image.archived_by_id = None
    record_audit_event(
        db,
        action="IMAGE_RESTORED",
        entity_type="image",
        entity_id=image.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        commit=True,
    )
    db.refresh(image)
    return image_to_out(db, image)


@router.delete("/{image_id}")
def delete_unprocessed_image(
    image_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    image = _get_accessible_image(db, current_user, image_id)
    if not user_has_permission(current_user, PERM_IMAGES_ARCHIVE_ANY) and image.uploaded_by_id != current_user.id:
        raise ForbiddenError("You are not authorized to remove this image.")

    has_jobs = db.query(ProcessingJob.id).filter(ProcessingJob.image_id == image.id).first() is not None
    has_cases = db.query(InvestigationAttachment.id).filter(InvestigationAttachment.image_id == image.id).first() is not None
    if has_jobs or has_cases:
        raise ConflictError(
            "Evidence images with processing history or investigation attachments cannot be permanently deleted. Use Archive instead.",
            code="evidence_retention_protected",
        )

    storage = LocalFilesystemStorage()
    storage.delete_file(image.storage_key)
    storage.delete_file(image.thumbnail_key)

    record_audit_event(
        db,
        action="IMAGE_REMOVED_PRE_PROCESSING",
        entity_type="image",
        entity_id=image.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"filename": image.original_filename},
    )
    db.delete(image)
    db.commit()
    return {"message": "Unprocessed image removed."}
