from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import asc, desc, func
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user, require_permission
from app.api.v1.images import image_to_out
from app.api.v1.processing import _history_to_out
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.permissions import (
    PERM_ATTACHMENTS_ADD,
    PERM_INVESTIGATIONS_CREATE,
    PERM_INVESTIGATIONS_READ_ALL,
    can_access_image,
    can_access_investigation,
    can_edit_investigation,
    can_remove_attachment,
    user_has_permission,
)
from app.db.session import get_db
from app.models.image import ImageAsset
from app.models.investigation import Investigation, InvestigationAttachment, InvestigationNote
from app.models.processing import ProcessingHistory
from app.models.user import User
from app.schemas.investigation import (
    AddInvestigationNoteRequest,
    AssignableOfficerOut,
    AttachImageRequest,
    InvestigationAttachmentOut,
    InvestigationCreateRequest,
    InvestigationDetailOut,
    InvestigationListResponse,
    InvestigationNoteOut,
    InvestigationOut,
    InvestigationUpdateRequest,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/investigations", tags=["Investigations"])


def _generate_case_number(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    prefix = f"INV-{year}-"
    existing = (
        db.query(Investigation.case_number)
        .filter(Investigation.case_number.like(f"{prefix}%"))
        .order_by(Investigation.case_number.desc())
        .first()
    )
    seq = 1
    if existing and existing[0]:
        try:
            seq = int(existing[0].rsplit("-", 1)[-1]) + 1
        except ValueError:
            seq = db.query(func.count(Investigation.id)).scalar() + 1
    return f"{prefix}{seq:04d}"


def _investigation_to_out(db: Session, inv: Investigation) -> InvestigationOut:
    img_count = (
        db.query(func.count(InvestigationAttachment.id))
        .filter(InvestigationAttachment.investigation_id == inv.id)
        .scalar()
        or 0
    )
    return InvestigationOut(
        id=inv.id,
        case_number=inv.case_number,
        title=inv.title,
        description=inv.description,
        incident_date=inv.incident_date,
        incident_location=inv.incident_location,
        category=inv.category,
        priority=inv.priority,
        status=inv.status,
        assigned_officer_id=inv.assigned_officer_id,
        assigned_officer_name=inv.assigned_officer.full_name if inv.assigned_officer else None,
        created_by_id=inv.created_by_id,
        created_by_name=inv.created_by.full_name if inv.created_by else "System",
        image_count=int(img_count),
        created_at=inv.created_at,
        updated_at=inv.updated_at,
    )


def _investigation_to_detail(db: Session, inv: Investigation) -> InvestigationDetailOut:
    base = _investigation_to_out(db, inv)
    notes_out = [
        InvestigationNoteOut(
            id=n.id,
            investigation_id=n.investigation_id,
            author_id=n.author_id,
            author_name=n.author.full_name if n.author else "Unknown",
            content=n.content,
            created_at=n.created_at,
        )
        for n in inv.notes
    ]
    attachments_out: List[InvestigationAttachmentOut] = []
    for att in inv.attachments:
        if not att.image:
            continue
        hist_entries = (
            db.query(ProcessingHistory)
            .filter(ProcessingHistory.image_id == att.image_id)
            .order_by(ProcessingHistory.recorded_at.desc())
            .all()
        )
        attachments_out.append(
            InvestigationAttachmentOut(
                id=att.id,
                investigation_id=att.investigation_id,
                image_id=att.image_id,
                attached_by_id=att.attached_by_id,
                attached_by_name=att.attached_by.full_name if att.attached_by else "Unknown",
                notes=att.notes,
                attached_at=att.attached_at,
                image=image_to_out(db, att.image),
                processing_history=[_history_to_out(h) for h in hist_entries],
            )
        )

    return InvestigationDetailOut(
        **base.model_dump(),
        notes=notes_out,
        attachments=attachments_out,
    )


def _get_accessible_investigation(db: Session, user: User, investigation_id: str) -> Investigation:
    inv = db.query(Investigation).filter(Investigation.id == investigation_id).first()
    if not inv:
        raise NotFoundError("Investigation record not found.")
    if not can_access_investigation(user, inv):
        raise ForbiddenError("You are not authorized to access this investigation record.")
    return inv


@router.get("/assignable-officers", response_model=List[AssignableOfficerOut])
def list_assignable_officers(
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    users = db.query(User).filter(User.is_active.is_(True)).order_by(User.full_name.asc()).all()
    return [
        AssignableOfficerOut(
            id=u.id,
            full_name=u.full_name,
            email=u.email,
            badge_number=u.badge_number,
            role=u.role.display_name if u.role else "",
        )
        for u in users
    ]


@router.get("", response_model=InvestigationListResponse)
def list_investigations(
    search: Optional[str] = Query(default=None),
    status: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    priority: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    sort_by: str = Query(default="updated_at"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Investigation)
    if not user_has_permission(current_user, PERM_INVESTIGATIONS_READ_ALL):
        query = query.filter(
            (Investigation.created_by_id == current_user.id)
            | (Investigation.assigned_officer_id == current_user.id)
        )

    if search:
        term = f"%{search.strip()}%"
        query = query.filter(
            Investigation.case_number.ilike(term)
            | Investigation.title.ilike(term)
            | Investigation.incident_location.ilike(term)
            | Investigation.description.ilike(term)
        )
    if status:
        query = query.filter(Investigation.status == status)
    if category:
        query = query.filter(Investigation.category == category)
    if priority:
        query = query.filter(Investigation.priority == priority)
    if date_from:
        query = query.filter(Investigation.incident_date >= date_from)
    if date_to:
        query = query.filter(Investigation.incident_date <= date_to)

    sort_map = {
        "updated_at": Investigation.updated_at,
        "created_at": Investigation.created_at,
        "incident_date": Investigation.incident_date,
        "case_number": Investigation.case_number,
        "priority": Investigation.priority,
        "status": Investigation.status,
    }
    sort_col = sort_map.get(sort_by, Investigation.updated_at)
    order_fn = asc if sort_dir.lower() == "asc" else desc

    total = query.count()
    items = query.order_by(order_fn(sort_col)).offset(offset).limit(limit).all()
    return InvestigationListResponse(items=[_investigation_to_out(db, i) for i in items], total=total)


@router.post("", response_model=InvestigationDetailOut, status_code=201)
def create_investigation(
    payload: InvestigationCreateRequest,
    request: Request,
    current_user: User = Depends(require_permission(PERM_INVESTIGATIONS_CREATE)),
    db: Session = Depends(get_db),
):
    if payload.assigned_officer_id:
        officer = db.query(User).filter(User.id == payload.assigned_officer_id, User.is_active.is_(True)).first()
        if not officer:
            raise ValidationError("Selected assigned officer does not exist or is inactive.")

    case_number = _generate_case_number(db)
    inv = Investigation(
        case_number=case_number,
        title=payload.title.strip(),
        description=payload.description.strip(),
        incident_date=payload.incident_date,
        incident_location=payload.incident_location.strip(),
        category=payload.category,
        priority=payload.priority,
        status=payload.status,
        assigned_officer_id=payload.assigned_officer_id,
        created_by_id=current_user.id,
    )
    db.add(inv)
    db.flush()

    if payload.initial_note and payload.initial_note.strip():
        db.add(
            InvestigationNote(
                investigation_id=inv.id,
                author_id=current_user.id,
                content=payload.initial_note.strip(),
            )
        )

    record_audit_event(
        db,
        action="INVESTIGATION_CREATED",
        entity_type="investigation",
        entity_id=inv.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"case_number": case_number, "category": inv.category, "priority": inv.priority},
    )
    db.commit()
    db.refresh(inv)
    return _investigation_to_detail(db, inv)


@router.get("/{investigation_id}", response_model=InvestigationDetailOut)
def get_investigation(
    investigation_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = _get_accessible_investigation(db, current_user, investigation_id)
    return _investigation_to_detail(db, inv)


@router.patch("/{investigation_id}", response_model=InvestigationDetailOut)
def update_investigation(
    investigation_id: str,
    payload: InvestigationUpdateRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = _get_accessible_investigation(db, current_user, investigation_id)
    if not can_edit_investigation(current_user, inv):
        raise ForbiddenError("You do not have permission to edit this investigation.")

    update_data = payload.model_dump(exclude_unset=True)
    if "assigned_officer_id" in update_data and update_data["assigned_officer_id"]:
        officer = (
            db.query(User)
            .filter(User.id == update_data["assigned_officer_id"], User.is_active.is_(True))
            .first()
        )
        if not officer:
            raise ValidationError("Selected assigned officer does not exist or is inactive.")

    changed_fields = []
    for field, val in update_data.items():
        if isinstance(val, str):
            val = val.strip()
        if getattr(inv, field) != val:
            setattr(inv, field, val)
            changed_fields.append(field)

    record_audit_event(
        db,
        action="INVESTIGATION_UPDATED",
        entity_type="investigation",
        entity_id=inv.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"case_number": inv.case_number, "changed_fields": changed_fields},
    )
    db.commit()
    db.refresh(inv)
    return _investigation_to_detail(db, inv)


@router.post("/{investigation_id}/attachments", response_model=InvestigationDetailOut, status_code=201)
def attach_image_to_investigation(
    investigation_id: str,
    payload: AttachImageRequest,
    request: Request,
    current_user: User = Depends(require_permission(PERM_ATTACHMENTS_ADD)),
    db: Session = Depends(get_db),
):
    inv = _get_accessible_investigation(db, current_user, investigation_id)
    if not can_edit_investigation(current_user, inv):
        raise ForbiddenError("You do not have permission to attach evidence to this investigation.")

    image = db.query(ImageAsset).filter(ImageAsset.id == payload.image_id).first()
    if not image:
        raise NotFoundError("Evidence image not found.")
    if not can_access_image(db, current_user, image):
        raise ForbiddenError("You are not authorized to access the selected image.")

    existing = (
        db.query(InvestigationAttachment)
        .filter(
            InvestigationAttachment.investigation_id == inv.id,
            InvestigationAttachment.image_id == image.id,
        )
        .first()
    )
    if existing:
        raise ConflictError("This image is already attached to the investigation.")

    db.add(
        InvestigationAttachment(
            investigation_id=inv.id,
            image_id=image.id,
            attached_by_id=current_user.id,
            notes=payload.notes.strip() if payload.notes else None,
        )
    )
    record_audit_event(
        db,
        action="INVESTIGATION_IMAGE_ATTACHED",
        entity_type="investigation",
        entity_id=inv.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"case_number": inv.case_number, "image_id": image.id},
    )
    db.commit()
    db.refresh(inv)
    return _investigation_to_detail(db, inv)


@router.delete("/{investigation_id}/attachments/{image_id}", response_model=InvestigationDetailOut)
def remove_attachment_from_investigation(
    investigation_id: str,
    image_id: str,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = _get_accessible_investigation(db, current_user, investigation_id)
    attachment = (
        db.query(InvestigationAttachment)
        .filter(
            InvestigationAttachment.investigation_id == inv.id,
            InvestigationAttachment.image_id == image_id,
        )
        .first()
    )
    if not attachment:
        raise NotFoundError("Image attachment not found on this investigation.")

    image = attachment.image
    if not can_remove_attachment(current_user, inv, image):
        raise ForbiddenError("Only a Security Administrator or the case creator (for their own uploads) can detach evidence.")

    db.delete(attachment)
    record_audit_event(
        db,
        action="INVESTIGATION_IMAGE_DETACHED",
        entity_type="investigation",
        entity_id=inv.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"case_number": inv.case_number, "image_id": image_id},
    )
    db.commit()
    db.refresh(inv)
    return _investigation_to_detail(db, inv)


@router.post("/{investigation_id}/notes", response_model=InvestigationDetailOut, status_code=201)
def add_investigation_note(
    investigation_id: str,
    payload: AddInvestigationNoteRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = _get_accessible_investigation(db, current_user, investigation_id)
    if not can_edit_investigation(current_user, inv):
        raise ForbiddenError("You do not have permission to add notes to this investigation.")

    db.add(
        InvestigationNote(
            investigation_id=inv.id,
            author_id=current_user.id,
            content=payload.content.strip(),
        )
    )
    record_audit_event(
        db,
        action="INVESTIGATION_NOTE_ADDED",
        entity_type="investigation",
        entity_id=inv.id,
        actor=current_user,
        ip_address=get_client_ip(request),
        details={"case_number": inv.case_number},
    )
    db.commit()
    db.refresh(inv)
    return _investigation_to_detail(db, inv)
