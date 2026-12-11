from collections import deque
from threading import Lock
import time
from typing import Deque, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError
from app.core.permissions import (
    PERM_IMAGES_PROCESS,
    PERM_IMAGES_READ_ALL,
    can_access_image,
    user_has_permission,
)
from app.db.session import get_db
from app.models.image import ImageAsset
from app.models.investigation import Investigation, InvestigationAttachment
from app.models.processing import ProcessingHistory, ProcessingJob
from app.models.user import User
from app.schemas.processing import (
    ActiveProviderOut,
    CreateProcessingJobRequest,
    ProcessingHistoryOut,
    ProcessingJobOut,
    ProviderInfoOut,
    SetActiveProviderRequest,
)
from app.services.audit import record_audit_event
from app.services.processing.registry import provider_registry
from app.services.processing.runner import processing_runner
from app.services.processing.schemas.provider import ProcessingParameters, ProviderStatus
from app.services.storage import LocalFilesystemStorage

router = APIRouter(prefix="/processing", tags=["Image Processing"])

_RATE_LIMIT_LOCK = Lock()
_AI_RATE_WINDOW: Dict[str, Deque[float]] = {}
AI_RATE_LIMIT_MAX_PER_MIN = 20


def _enforce_ai_rate_limit(user_id: str) -> None:
    now = time.monotonic()
    with _RATE_LIMIT_LOCK:
        dq = _AI_RATE_WINDOW.setdefault(user_id, deque())
        while dq and now - dq[0] > 60.0:
            dq.popleft()
        if len(dq) >= AI_RATE_LIMIT_MAX_PER_MIN:
            raise AppError(
                "External AI processing rate limit exceeded (20 requests/minute). Please wait briefly.",
                status_code=429,
                code="rate_limited",
            )
        dq.append(now)


def _disclosure_for_method(method: str) -> str:
    if method == "ai_enhanced":
        return "GENERATIVE AI RECONSTRUCTION — NOT VERIFIED EVIDENCE."
    return "IMAGE RESTORED — ORIGINAL PRESERVED."


def _status_to_out(st: ProviderStatus) -> ProviderInfoOut:
    return ProviderInfoOut(
        id=st.id,
        provider_name=st.provider_name,
        model_name=st.model_name,
        display_name=st.display_name,
        group_label=st.group_label,
        processing_method=st.processing_method,
        model_version=st.model_version,
        description=st.description,
        configured=st.configured,
        credentials_configured=st.credentials_configured,
        available=st.available,
        active=st.active,
        unavailable_reason=st.unavailable_reason,
        disclosure=st.disclosure,
        supports_prompt=st.supports_prompt,
        supports_upscale_factor=st.supports_upscale_factor,
        supports_creativity=st.supports_creativity,
        supports_face_enhance=st.supports_face_enhance,
        is_local_cv=st.is_local_cv,
        model_family=st.model_family,
        deployment_type=st.deployment_type,
        model_category=st.model_category,
        supports_image_editing=st.supports_image_editing,
        selectable=st.selectable,
        endpoint_url=st.endpoint_url,
        api_interface=st.api_interface,
        license_name=st.license_name,
        license_allowed_for_cctv=st.license_allowed_for_cctv,
    )


def _job_to_out(job: ProcessingJob) -> ProcessingJobOut:
    params = job.parameters_json or {}
    pre = params.get("input_preprocessing") if isinstance(params, dict) else None
    pre = pre if isinstance(pre, dict) else {}
    return ProcessingJobOut(
        id=job.id,
        image_id=job.image_id,
        image_filename=job.image.original_filename if job.image else None,
        original_width=job.image.width if job.image else pre.get("original_width"),
        original_height=job.image.height if job.image else pre.get("original_height"),
        input_width=job.input_width or (job.image.width if job.image else None),
        input_height=job.input_height or (job.image.height if job.image else None),
        input_file_size_bytes=job.input_file_size_bytes or (job.image.file_size_bytes if job.image else None),
        provider_input_width=pre.get("provider_input_width"),
        provider_input_height=pre.get("provider_input_height"),
        provider_input_file_size_bytes=pre.get("provider_input_file_size_bytes"),
        provider_input_downscaled=pre.get("downscaled"),
        initiated_by_id=job.initiated_by_id,
        initiated_by_name=job.initiated_by.full_name if job.initiated_by else None,
        provider_id=job.provider_id,
        provider_name=job.provider_name,
        processing_method=job.processing_method,
        model_name=job.model_name,
        model_version=job.model_version,
        parameters=job.parameters_json or {},
        status=job.status,
        request_status=job.request_status,
        http_status=job.http_status,
        progress_percent=job.progress_percent,
        progress_stage=job.progress_stage,
        estimated_seconds=job.estimated_seconds,
        started_at=job.started_at,
        completed_at=job.completed_at,
        duration_ms=job.duration_ms,
        processing_duration_ms=job.processing_duration_ms or job.duration_ms,
        provider_duration_ms=job.provider_duration_ms,
        upload_duration_ms=job.upload_duration_ms,
        download_duration_ms=job.download_duration_ms,
        cost_estimate=job.cost_estimate,
        error_message=job.error_message,
        error_category=job.error_category,
        error_details=job.error_details,
        output_width=job.output_width,
        output_height=job.output_height,
        output_file_size_bytes=job.output_file_size_bytes,
        output_sha256_hash=job.output_sha256_hash,
        disclosure=_disclosure_for_method(job.processing_method),
        created_at=job.created_at,
    )


def _history_to_out(entry: ProcessingHistory) -> ProcessingHistoryOut:
    params = entry.parameters_json or {}
    pre = params.get("input_preprocessing") if isinstance(params, dict) else None
    pre = pre if isinstance(pre, dict) else {}
    return ProcessingHistoryOut(
        id=entry.id,
        image_id=entry.image_id,
        image_filename=entry.image.original_filename if entry.image else None,
        job_id=entry.job_id,
        initiated_by_id=entry.initiated_by_id,
        initiated_by_name=entry.initiated_by.full_name if entry.initiated_by else None,
        processing_method=entry.processing_method,
        provider_id=entry.provider_id,
        provider_name=entry.provider_name,
        model_name=entry.model_name,
        model_version=entry.model_version,
        parameters=params,
        original_width=(entry.image.width if entry.image else None) or pre.get("original_width") or entry.input_width,
        original_height=(entry.image.height if entry.image else None) or pre.get("original_height") or entry.input_height,
        input_width=entry.input_width,
        input_height=entry.input_height,
        input_file_size_bytes=entry.input_file_size_bytes,
        provider_input_width=pre.get("provider_input_width"),
        provider_input_height=pre.get("provider_input_height"),
        provider_input_file_size_bytes=pre.get("provider_input_file_size_bytes"),
        provider_input_downscaled=pre.get("downscaled"),
        status=entry.status,
        request_status=entry.request_status,
        http_status=entry.http_status,
        duration_ms=entry.duration_ms,
        processing_duration_ms=entry.processing_duration_ms or entry.duration_ms,
        provider_duration_ms=entry.provider_duration_ms,
        upload_duration_ms=entry.upload_duration_ms,
        download_duration_ms=entry.download_duration_ms,
        cost_estimate=entry.cost_estimate,
        output_width=entry.output_width,
        output_height=entry.output_height,
        output_file_size_bytes=entry.output_file_size_bytes,
        output_sha256_hash=entry.output_sha256_hash,
        error_message=entry.error_message,
        error_category=entry.error_category,
        error_details=entry.error_details,
        recorded_at=entry.recorded_at,
    )


def _get_accessible_job(db: Session, user: User, job_id: str) -> ProcessingJob:
    job = db.query(ProcessingJob).filter(ProcessingJob.id == job_id).first()
    if not job or not job.image:
        raise NotFoundError("Processing job not found.")
    if not can_access_image(db, user, job.image):
        raise ForbiddenError("You are not authorized to access this processing job.")
    return job


@router.get("/providers", response_model=List[ProviderInfoOut])
def list_providers(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return [_status_to_out(st) for st in provider_registry.list_provider_statuses(db)]


@router.get("/active-provider", response_model=ActiveProviderOut)
def get_active_provider(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    provider = provider_registry.get_active_provider(db)
    status = provider.get_provider_status(is_active=True)
    return ActiveProviderOut(
        provider_name=provider.provider_name,
        model_name=provider.model_name,
        provider_id=provider.provider_id,
        ai_provider_enabled=get_settings().AI_PROVIDER_ENABLED,
        provider=_status_to_out(status),
    )


@router.put("/active-provider", response_model=ActiveProviderOut)
def set_active_provider(
    payload: SetActiveProviderRequest,
    request: Request,
    current_user: User = Depends(require_permission(PERM_IMAGES_PROCESS)),
    db: Session = Depends(get_db),
):
    status = provider_registry.set_active_selection(
        db,
        provider_name=payload.provider_name,
        model_name=payload.model_name,
        actor=current_user,
    )
    record_audit_event(
        db,
        action="ACTIVE_PROVIDER_CHANGED",
        entity_type="app_settings",
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"provider_name": status.provider_name, "model_name": status.model_name},
    )
    db.commit()
    return ActiveProviderOut(
        provider_name=status.provider_name,
        model_name=status.model_name,
        provider_id=status.id,
        ai_provider_enabled=get_settings().AI_PROVIDER_ENABLED,
        provider=_status_to_out(status),
    )


@router.post("/jobs", response_model=ProcessingJobOut, status_code=201)
def create_processing_job(
    payload: CreateProcessingJobRequest,
    request: Request,
    current_user: User = Depends(require_permission(PERM_IMAGES_PROCESS)),
    db: Session = Depends(get_db),
):
    image = db.query(ImageAsset).filter(ImageAsset.id == payload.image_id).first()
    if not image:
        raise NotFoundError("Evidence image not found.")
    if not can_access_image(db, current_user, image):
        raise ForbiddenError("You are not authorized to process this evidence image.")

    running_job = (
        db.query(ProcessingJob.id)
        .filter(ProcessingJob.image_id == image.id, ProcessingJob.status.in_(["queued", "processing"]))
        .first()
    )
    if running_job:
        raise ConflictError("Another processing job is already running for this image.", code="job_already_running")

    provider = provider_registry.validate_active_provider_for_execution(
        db,
        requested_provider_id=payload.provider_id,
        requested_provider_name=payload.provider_name,
        requested_model_name=payload.model_name,
    )

    settings = get_settings()
    if not provider.is_local_cv:
        if image.file_size_bytes > settings.ai_max_upload_bytes:
            raise AppError(
                f"Image exceeds external AI size limit of {settings.AI_MAX_UPLOAD_MB} MB.",
                status_code=413,
                code="ai_payload_too_large",
            )
        _enforce_ai_rate_limit(current_user.id)

    eta = provider.estimate_seconds(image.width, image.height, payload.parameters)
    job = ProcessingJob(
        image_id=image.id,
        initiated_by_id=current_user.id,
        provider_id=provider.provider_id,
        provider_name=provider.provider_name,
        processing_method=provider.processing_method,
        model_name=provider.model_name,
        model_version=provider.model_version,
        parameters_json=payload.parameters.model_dump(),
        input_width=image.width,
        input_height=image.height,
        input_file_size_bytes=image.file_size_bytes,
        status="queued",
        request_status="queued",
        progress_percent=0 if provider.is_local_cv else None,
        progress_stage=f"Queued for {provider.display_name}",
        estimated_seconds=eta,
    )
    image.status = "queued"
    db.add(job)
    db.flush()

    record_audit_event(
        db,
        action="PROCESSING_QUEUED",
        entity_type="processing_job",
        entity_id=job.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={
            "image_id": image.id,
            "provider_id": provider.provider_id,
            "provider_name": provider.provider_name,
            "model_name": provider.model_name,
        },
    )
    db.commit()
    db.refresh(job)

    processing_runner.submit(job.id, storage_root=str(settings.storage_path))
    db.refresh(job)
    return _job_to_out(job)


@router.get("/jobs", response_model=List[ProcessingJobOut])
def list_processing_jobs(
    image_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(ProcessingJob)
    if not user_has_permission(current_user, PERM_IMAGES_READ_ALL):
        attached_ids = (
            db.query(InvestigationAttachment.image_id)
            .join(Investigation, Investigation.id == InvestigationAttachment.investigation_id)
            .filter(
                (Investigation.created_by_id == current_user.id)
                | (Investigation.assigned_officer_id == current_user.id)
            )
        )
        accessible_img_ids = db.query(ImageAsset.id).filter(
            (ImageAsset.uploaded_by_id == current_user.id) | (ImageAsset.id.in_(attached_ids))
        )
        query = query.filter(ProcessingJob.image_id.in_(accessible_img_ids))

    if image_id:
        query = query.filter(ProcessingJob.image_id == image_id)
    if status:
        query = query.filter(ProcessingJob.status == status)

    jobs = query.order_by(ProcessingJob.created_at.desc()).limit(limit).all()
    return [_job_to_out(job) for job in jobs]


@router.get("/jobs/{job_id}", response_model=ProcessingJobOut)
def get_processing_job(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_accessible_job(db, current_user, job_id)
    return _job_to_out(job)


@router.post("/jobs/{job_id}/cancel", response_model=ProcessingJobOut)
def cancel_processing_job(
    job_id: str,
    request: Request,
    current_user: User = Depends(require_permission(PERM_IMAGES_PROCESS)),
    db: Session = Depends(get_db),
):
    job = _get_accessible_job(db, current_user, job_id)
    if job.status in ("completed", "failed", "cancelled"):
        raise ConflictError(f"Job cannot be cancelled because it is already {job.status}.")

    signalled = processing_runner.request_cancel(job.id)
    if job.status == "queued" or not signalled:
        processing_runner._mark_cancelled(db, job)  # noqa: SLF001
    record_audit_event(
        db,
        action="PROCESSING_CANCEL_REQUESTED",
        entity_type="processing_job",
        entity_id=job.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        commit=True,
    )
    db.refresh(job)
    return _job_to_out(job)


@router.post("/jobs/{job_id}/retry", response_model=ProcessingJobOut, status_code=201)
def retry_processing_job(
    job_id: str,
    request: Request,
    current_user: User = Depends(require_permission(PERM_IMAGES_PROCESS)),
    db: Session = Depends(get_db),
):
    prev_job = _get_accessible_job(db, current_user, job_id)
    if prev_job.status not in ("failed", "cancelled"):
        raise ConflictError("Only failed or cancelled jobs can be retried.")

    provider = provider_registry.validate_active_provider_for_execution(
        db,
        requested_provider_id=prev_job.provider_id,
    )
    params = ProcessingParameters.model_validate(prev_job.parameters_json or {})
    eta = provider.estimate_seconds(prev_job.image.width, prev_job.image.height, params)

    new_job = ProcessingJob(
        image_id=prev_job.image_id,
        initiated_by_id=current_user.id,
        provider_id=provider.provider_id,
        provider_name=provider.provider_name,
        processing_method=provider.processing_method,
        model_name=provider.model_name,
        model_version=provider.model_version,
        parameters_json=params.model_dump(),
        input_width=prev_job.image.width,
        input_height=prev_job.image.height,
        input_file_size_bytes=prev_job.image.file_size_bytes,
        status="queued",
        request_status="queued",
        progress_percent=0 if provider.is_local_cv else None,
        progress_stage=f"Queued for retry ({provider.display_name})",
        estimated_seconds=eta,
    )
    prev_job.image.status = "queued"
    db.add(new_job)
    db.flush()

    record_audit_event(
        db,
        action="PROCESSING_RETRIED",
        entity_type="processing_job",
        entity_id=new_job.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"previous_job_id": prev_job.id, "image_id": prev_job.image_id, "provider_id": provider.provider_id},
    )
    db.commit()
    db.refresh(new_job)

    processing_runner.submit(new_job.id, storage_root=str(get_settings().storage_path))
    db.refresh(new_job)
    return _job_to_out(new_job)


@router.get("/jobs/{job_id}/output")
def stream_processed_output(
    job_id: str,
    request: Request,
    download: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = _get_accessible_job(db, current_user, job_id)
    if job.status != "completed" or not job.output_storage_key:
        raise NotFoundError("Processed output image is not available for this job.")

    storage = LocalFilesystemStorage()
    if not storage.exists(job.output_storage_key):
        raise NotFoundError("Processed output file is missing from storage.")

    raw = storage.read_bytes(job.output_storage_key)
    if download:
        record_audit_event(
            db,
            action="PROCESSED_IMAGE_DOWNLOAD",
            entity_type="processing_job",
            entity_id=job.id,
            actor=current_user,
            ip_address=get_client_ip(request),
            details={"image_id": job.image_id, "processing_method": job.processing_method},
            commit=True,
        )

    base_name = job.image.original_filename.rsplit(".", 1)[0] if job.image else "evidence"
    suffix = "ai-reconstructed" if job.processing_method == "ai_enhanced" else "restored"
    download_name = f"{base_name}_{suffix}_{job.id[:8]}.png".replace('"', "")
    disposition = "attachment" if download else "inline"
    return Response(
        content=raw,
        media_type="image/png",
        headers={
            "Content-Disposition": f'{disposition}; filename="{download_name}"',
            "X-Processed-Method": job.processing_method,
            "X-Processed-SHA256": job.output_sha256_hash or "",
        },
    )


@router.get("/history", response_model=List[ProcessingHistoryOut])
def list_processing_history(
    image_id: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    processing_method: Optional[str] = Query(default=None),
    provider_name: Optional[str] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(ProcessingHistory)
    if not user_has_permission(current_user, PERM_IMAGES_READ_ALL):
        attached_ids = (
            db.query(InvestigationAttachment.image_id)
            .join(Investigation, Investigation.id == InvestigationAttachment.investigation_id)
            .filter(
                (Investigation.created_by_id == current_user.id)
                | (Investigation.assigned_officer_id == current_user.id)
            )
        )
        accessible_img_ids = db.query(ImageAsset.id).filter(
            (ImageAsset.uploaded_by_id == current_user.id) | (ImageAsset.id.in_(attached_ids))
        )
        query = query.filter(ProcessingHistory.image_id.in_(accessible_img_ids))

    if image_id:
        query = query.filter(ProcessingHistory.image_id == image_id)
    if status:
        query = query.filter(ProcessingHistory.status == status)
    if processing_method:
        query = query.filter(ProcessingHistory.processing_method == processing_method)
    if provider_name:
        query = query.filter(ProcessingHistory.provider_name == provider_name)

    entries = query.order_by(ProcessingHistory.recorded_at.desc()).offset(offset).limit(limit).all()
    return [_history_to_out(e) for e in entries]
