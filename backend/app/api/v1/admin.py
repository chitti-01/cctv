from datetime import datetime
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, require_permission
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.permissions import (
    PERM_ADMIN_ACCESS,
    PERM_AUDIT_READ,
    PERM_SETTINGS_MANAGE,
    PERM_SETTINGS_READ,
    PERM_USERS_MANAGE_ALL,
    ROLE_SUPER_ADMIN,
    user_has_permission,
)
from app.core.security import hash_password, validate_password_strength
from app.db.session import get_db
from app.models.audit import AppSetting, AuditLog
from app.models.image import ImageAsset
from app.models.investigation import Investigation
from app.models.processing import ProcessingJob
from app.models.user import Role, User, UserSession
from app.schemas.auth import (
    AdminCreateUserRequest,
    AdminUpdateUserRequest,
    AppSettingOut,
    AppSettingsUpdateRequest,
    AuditLogOut,
    RoleOut,
    UserOut,
)
from app.services.audit import record_audit_event
from app.services.auth import user_to_out
from app.services.processing.registry import provider_registry

router = APIRouter(prefix="/admin", tags=["Administration"])


class AdminStatsResponse(BaseModel):
    total_users: int
    active_users: int
    total_investigations: int
    investigations_by_status: Dict[str, int]
    investigations_by_category: Dict[str, int]
    total_images: int
    archived_images: int
    total_jobs: int
    jobs_by_status: Dict[str, int]
    storage_originals_bytes: int
    storage_processed_bytes: int
    storage_total_bytes: int


class AuditLogListResponse(BaseModel):
    items: List[AuditLogOut]
    total: int


@router.get("/roles", response_model=List[RoleOut])
def list_roles(
    _admin: User = Depends(require_permission(PERM_ADMIN_ACCESS)),
    db: Session = Depends(get_db),
):
    roles = db.query(Role).order_by(Role.name.asc()).all()
    return [
        RoleOut(
            id=r.id,
            name=r.name,
            display_name=r.display_name,
            description=r.description,
            permissions=list(r.permissions_json or []),
        )
        for r in roles
    ]


@router.get("/users", response_model=List[UserOut])
def list_users(
    _admin: User = Depends(require_permission(PERM_ADMIN_ACCESS)),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at.desc()).all()
    return [user_to_out(u) for u in users]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(
    payload: AdminCreateUserRequest,
    request: Request,
    admin_user: User = Depends(require_permission(PERM_ADMIN_ACCESS)),
    db: Session = Depends(get_db),
):
    target_role = db.query(Role).filter(Role.name == payload.role_name).first()
    if not target_role:
        raise ValidationError(f"Unknown role '{payload.role_name}'.")

    if target_role.name == ROLE_SUPER_ADMIN and not user_has_permission(admin_user, PERM_USERS_MANAGE_ALL):
        raise ForbiddenError("Only a Super Administrator can provision another Super Administrator.")

    strength_err = validate_password_strength(payload.password)
    if strength_err:
        raise ValidationError(strength_err, code="weak_password")

    normalized_email = payload.email.strip().lower()
    if db.query(User).filter(User.email == normalized_email).first():
        raise ConflictError("An account with this email address already exists.")

    new_user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        badge_number=payload.badge_number.strip() if payload.badge_number else None,
        department=payload.department.strip() if payload.department else None,
        password_hash=hash_password(payload.password),
        role_id=target_role.id,
        is_active=payload.is_active,
    )
    db.add(new_user)
    db.flush()

    record_audit_event(
        db,
        action="USER_CREATED",
        entity_type="user",
        entity_id=new_user.id,
        actor=admin_user,
        ip_address=get_client_ip(request),
        details={"created_email": normalized_email, "role": target_role.name},
    )
    db.commit()
    db.refresh(new_user)
    return user_to_out(new_user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(
    user_id: str,
    payload: AdminUpdateUserRequest,
    request: Request,
    admin_user: User = Depends(require_permission(PERM_ADMIN_ACCESS)),
    db: Session = Depends(get_db),
):
    target_user = db.query(User).filter(User.id == user_id).first()
    if not target_user:
        raise NotFoundError("User account not found.")

    can_manage_all = user_has_permission(admin_user, PERM_USERS_MANAGE_ALL)
    if target_user.role and target_user.role.name == ROLE_SUPER_ADMIN and not can_manage_all:
        raise ForbiddenError("Only a Super Administrator can modify a Super Administrator account.")

    if payload.role_name is not None:
        new_role = db.query(Role).filter(Role.name == payload.role_name).first()
        if not new_role:
            raise ValidationError(f"Unknown role '{payload.role_name}'.")
        if new_role.name == ROLE_SUPER_ADMIN and not can_manage_all:
            raise ForbiddenError("Only a Super Administrator can assign the Super Administrator role.")

        if target_user.role and target_user.role.name == ROLE_SUPER_ADMIN and new_role.name != ROLE_SUPER_ADMIN:
            active_super_count = (
                db.query(func.count(User.id))
                .join(Role, Role.id == User.role_id)
                .filter(Role.name == ROLE_SUPER_ADMIN, User.is_active.is_(True))
                .scalar()
                or 0
            )
            if active_super_count <= 1:
                raise ConflictError("Cannot demote the last active Super Administrator.")

        if target_user.role_id != new_role.id:
            old_role_name = target_user.role.name if target_user.role else ""
            target_user.role_id = new_role.id
            record_audit_event(
                db,
                action="USER_ROLE_CHANGED",
                entity_type="user",
                entity_id=target_user.id,
                actor=admin_user,
                ip_address=get_client_ip(request),
                details={"target_email": target_user.email, "from_role": old_role_name, "to_role": new_role.name},
            )

    if payload.is_active is not None and payload.is_active != target_user.is_active:
        if target_user.id == admin_user.id and not payload.is_active:
            raise ConflictError("You cannot deactivate your own active administrator account.")
        if target_user.role and target_user.role.name == ROLE_SUPER_ADMIN and not payload.is_active:
            active_super_count = (
                db.query(func.count(User.id))
                .join(Role, Role.id == User.role_id)
                .filter(Role.name == ROLE_SUPER_ADMIN, User.is_active.is_(True))
                .scalar()
                or 0
            )
            if active_super_count <= 1:
                raise ConflictError("Cannot deactivate the last active Super Administrator.")

        target_user.is_active = payload.is_active
        if not payload.is_active:
            # Immediately revoke active sessions when deactivated
            db.query(UserSession).filter(UserSession.user_id == target_user.id, UserSession.revoked_at.is_(None)).update(
                {"revoked_at": datetime.now(target_user.created_at.tzinfo)}
            )
        record_audit_event(
            db,
            action="USER_STATUS_CHANGED",
            entity_type="user",
            entity_id=target_user.id,
            actor=admin_user,
            ip_address=get_client_ip(request),
            details={"target_email": target_user.email, "is_active": payload.is_active},
        )

    if payload.full_name is not None:
        target_user.full_name = payload.full_name.strip()
    if payload.badge_number is not None:
        target_user.badge_number = payload.badge_number.strip() or None
    if payload.department is not None:
        target_user.department = payload.department.strip() or None

    db.commit()
    db.refresh(target_user)
    return user_to_out(target_user)


@router.get("/stats", response_model=AdminStatsResponse)
def get_admin_stats(
    _admin: User = Depends(require_permission(PERM_ADMIN_ACCESS)),
    db: Session = Depends(get_db),
):
    total_users = db.query(func.count(User.id)).scalar() or 0
    active_users = db.query(func.count(User.id)).filter(User.is_active.is_(True)).scalar() or 0

    total_investigations = db.query(func.count(Investigation.id)).scalar() or 0
    inv_status_rows = db.query(Investigation.status, func.count(Investigation.id)).group_by(Investigation.status).all()
    inv_cat_rows = db.query(Investigation.category, func.count(Investigation.id)).group_by(Investigation.category).all()

    total_images = db.query(func.count(ImageAsset.id)).scalar() or 0
    archived_images = db.query(func.count(ImageAsset.id)).filter(ImageAsset.is_archived.is_(True)).scalar() or 0

    total_jobs = db.query(func.count(ProcessingJob.id)).scalar() or 0
    job_status_rows = db.query(ProcessingJob.status, func.count(ProcessingJob.id)).group_by(ProcessingJob.status).all()

    originals_bytes = db.query(func.coalesce(func.sum(ImageAsset.file_size_bytes), 0)).scalar() or 0
    processed_bytes = (
        db.query(func.coalesce(func.sum(ProcessingJob.output_file_size_bytes), 0))
        .filter(ProcessingJob.status == "completed")
        .scalar()
        or 0
    )

    return AdminStatsResponse(
        total_users=int(total_users),
        active_users=int(active_users),
        total_investigations=int(total_investigations),
        investigations_by_status={row[0]: int(row[1]) for row in inv_status_rows},
        investigations_by_category={row[0]: int(row[1]) for row in inv_cat_rows},
        total_images=int(total_images),
        archived_images=int(archived_images),
        total_jobs=int(total_jobs),
        jobs_by_status={row[0]: int(row[1]) for row in job_status_rows},
        storage_originals_bytes=int(originals_bytes),
        storage_processed_bytes=int(processed_bytes),
        storage_total_bytes=int(originals_bytes) + int(processed_bytes),
    )


@router.get("/audit-logs", response_model=AuditLogListResponse)
def list_audit_logs(
    action: Optional[str] = Query(default=None),
    actor_email: Optional[str] = Query(default=None),
    entity_type: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    _admin: User = Depends(require_permission(PERM_AUDIT_READ)),
    db: Session = Depends(get_db),
):
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action.ilike(f"%{action.strip()}%"))
    if actor_email:
        query = query.filter(AuditLog.actor_email.ilike(f"%{actor_email.strip()}%"))
    if entity_type:
        query = query.filter(AuditLog.entity_type == entity_type.strip())
    if date_from:
        query = query.filter(AuditLog.created_at >= date_from)
    if date_to:
        query = query.filter(AuditLog.created_at <= date_to)

    total = query.count()
    logs = query.order_by(AuditLog.created_at.desc()).offset(offset).limit(limit).all()
    return AuditLogListResponse(
        items=[
            AuditLogOut(
                id=l.id,
                actor_id=l.actor_id,
                actor_email=l.actor_email,
                action=l.action,
                entity_type=l.entity_type,
                entity_id=l.entity_id,
                ip_address=l.ip_address,
                details=l.details_json or {},
                created_at=l.created_at,
            )
            for l in logs
        ],
        total=total,
    )


@router.get("/settings", response_model=List[AppSettingOut])
def list_settings(
    _admin: User = Depends(require_permission(PERM_SETTINGS_READ)),
    db: Session = Depends(get_db),
):
    rows = db.query(AppSetting).order_by(AppSetting.key.asc()).all()
    return [
        AppSettingOut(
            key=r.key,
            value=r.value_json,
            description=r.description,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.patch("/settings", response_model=List[AppSettingOut])
def update_settings(
    payload: AppSettingsUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_permission(PERM_SETTINGS_MANAGE)),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump(exclude_unset=True)
    if "active_processing_provider" in updates:
        prov = provider_registry.get_provider(updates["active_processing_provider"])
        ok, err_msg = prov.validate_configuration()
        if not ok:
            raise ValidationError(err_msg or "Provider is not configured.")
        provider_registry.set_active_selection(
            db,
            provider_name=prov.provider_name,
            model_name=prov.model_name,
            actor=admin_user,
        )

    changed = {}
    for key, val in updates.items():
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row:
            row.value_json = val
            row.updated_by_id = admin_user.id
            changed[key] = val

    record_audit_event(
        db,
        action="SETTINGS_UPDATED",
        entity_type="app_settings",
        actor=admin_user,
        ip_address=get_client_ip(request),
        details={"updated": changed},
    )
    db.commit()
    rows = db.query(AppSetting).order_by(AppSetting.key.asc()).all()
    return [
        AppSettingOut(
            key=r.key,
            value=r.value_json,
            description=r.description,
            updated_at=r.updated_at,
        )
        for r in rows
    ]
