import logging
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, UnauthorizedError, ValidationError
from app.core.permissions import ROLE_SECURITY_OFFICER, get_role_permissions
from app.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    sha256_hex,
    validate_password_strength,
    verify_password,
)
from app.db.base import utc_now
from app.models.audit import AppSetting
from app.models.user import PasswordResetToken, Role, User, UserSession
from app.schemas.auth import UserOut
from app.services.audit import record_audit_event

logger = logging.getLogger("aegissight.auth")


def user_to_out(user: User) -> UserOut:
    role_name = user.role.name if user.role else ROLE_SECURITY_OFFICER
    role_display = user.role.display_name if user.role else role_name
    perms = user.role.permissions_json if (user.role and user.role.permissions_json) else get_role_permissions(role_name)
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        badge_number=user.badge_number,
        department=user.department,
        role=role_name,
        role_display_name=role_display,
        permissions=list(perms),
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


def get_allow_self_registration(db: Session) -> bool:
    setting = db.query(AppSetting).filter(AppSetting.key == "allow_self_registration").first()
    if setting is not None:
        return bool(setting.value_json)
    return get_settings().ALLOW_SELF_REGISTRATION


def _create_session_tokens(
    db: Session,
    user: User,
    ip_address: Optional[str],
    user_agent: Optional[str],
) -> tuple[str, str]:
    settings = get_settings()
    access_token = create_access_token(user.id, user.role.name)
    raw_refresh = generate_opaque_token()
    session = UserSession(
        user_id=user.id,
        refresh_token_hash=sha256_hex(raw_refresh),
        expires_at=utc_now() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
        ip_address=ip_address,
        user_agent=user_agent[:500] if user_agent else None,
    )
    db.add(session)
    db.flush()
    return access_token, raw_refresh


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> tuple[str, str, User]:
    normalized_email = email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(password, user.password_hash):
        record_audit_event(
            db,
            action="AUTH_LOGIN_FAILED",
            entity_type="user",
            entity_id=user.id if user else None,
            actor_email=normalized_email,
            ip_address=ip_address,
            details={"reason": "invalid_credentials"},
            commit=True,
        )
        raise UnauthorizedError("Invalid email address or password.", code="invalid_credentials")

    if not user.is_active:
        record_audit_event(
            db,
            action="AUTH_LOGIN_BLOCKED",
            entity_type="user",
            entity_id=user.id,
            actor=user,
            ip_address=ip_address,
            details={"reason": "account_disabled"},
            commit=True,
        )
        raise ForbiddenError("Your account has been deactivated. Contact a Security Administrator.", code="account_disabled")

    user.last_login_at = utc_now()
    access_token, refresh_token = _create_session_tokens(db, user, ip_address, user_agent)
    record_audit_event(
        db,
        action="AUTH_LOGIN",
        entity_type="user",
        entity_id=user.id,
        actor=user,
        ip_address=ip_address,
        details={"role": user.role.name},
        commit=True,
    )
    return access_token, refresh_token, user


def register_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    badge_number: Optional[str],
    department: Optional[str],
    ip_address: Optional[str] = None,
) -> User:
    if not get_allow_self_registration(db):
        raise ForbiddenError(
            "Self-registration is disabled. Personnel accounts must be provisioned by a Security Administrator.",
            code="registration_disabled",
        )

    strength_err = validate_password_strength(password)
    if strength_err:
        raise ValidationError(strength_err, code="weak_password")

    normalized_email = email.strip().lower()
    if db.query(User).filter(User.email == normalized_email).first():
        raise ConflictError("An account with this email address already exists.", code="email_exists")

    officer_role = db.query(Role).filter(Role.name == ROLE_SECURITY_OFFICER).first()
    if not officer_role:
        raise ValidationError("Default officer role is not initialized.")

    user = User(
        email=normalized_email,
        full_name=full_name.strip(),
        badge_number=badge_number.strip() if badge_number else None,
        department=department.strip() if department else None,
        password_hash=hash_password(password),
        role_id=officer_role.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    record_audit_event(
        db,
        action="AUTH_REGISTER",
        entity_type="user",
        entity_id=user.id,
        actor=user,
        ip_address=ip_address,
        details={"role": ROLE_SECURITY_OFFICER},
        commit=True,
    )
    db.refresh(user)
    return user


def refresh_user_session(
    db: Session,
    *,
    raw_refresh_token: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> tuple[str, str, User]:
    token_hash = sha256_hex(raw_refresh_token)
    session = db.query(UserSession).filter(UserSession.refresh_token_hash == token_hash).first()
    if not session or session.revoked_at is not None:
        raise UnauthorizedError("Session is invalid or has been revoked.", code="invalid_session")

    now = utc_now()
    expires_at = session.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise UnauthorizedError("Session has expired. Please sign in again.", code="session_expired")

    user = db.query(User).filter(User.id == session.user_id).first()
    if not user or not user.is_active:
        raise ForbiddenError("Account is inactive or unavailable.", code="account_disabled")

    session.revoked_at = now
    access_token, new_refresh = _create_session_tokens(db, user, ip_address, user_agent)
    db.commit()
    return access_token, new_refresh, user


def logout_user(
    db: Session,
    *,
    user: User,
    raw_refresh_token: Optional[str] = None,
    ip_address: Optional[str] = None,
) -> None:
    now = utc_now()
    if raw_refresh_token:
        token_hash = sha256_hex(raw_refresh_token)
        session = (
            db.query(UserSession)
            .filter(UserSession.refresh_token_hash == token_hash, UserSession.user_id == user.id)
            .first()
        )
        if session and session.revoked_at is None:
            session.revoked_at = now
    else:
        db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.revoked_at.is_(None)).update(
            {"revoked_at": now}
        )

    record_audit_event(
        db,
        action="AUTH_LOGOUT",
        entity_type="user",
        entity_id=user.id,
        actor=user,
        ip_address=ip_address,
        commit=True,
    )


def create_password_reset(
    db: Session,
    *,
    email: str,
    ip_address: Optional[str] = None,
) -> Optional[str]:
    normalized_email = email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email, User.is_active.is_(True)).first()
    if not user:
        return None

    raw_token = generate_opaque_token()
    reset_entry = PasswordResetToken(
        user_id=user.id,
        token_hash=sha256_hex(raw_token),
        expires_at=utc_now() + timedelta(minutes=30),
    )
    db.add(reset_entry)
    record_audit_event(
        db,
        action="AUTH_PASSWORD_RESET_REQUESTED",
        entity_type="user",
        entity_id=user.id,
        actor=user,
        ip_address=ip_address,
        commit=True,
    )
    settings = get_settings()
    if settings.APP_ENV == "development":
        logger.info("Password reset token generated for %s: /reset-password?token=%s", normalized_email, raw_token)
    return raw_token


def reset_password_with_token(
    db: Session,
    *,
    raw_token: str,
    new_password: str,
    ip_address: Optional[str] = None,
) -> None:
    strength_err = validate_password_strength(new_password)
    if strength_err:
        raise ValidationError(strength_err, code="weak_password")

    token_hash = sha256_hex(raw_token)
    reset_entry = db.query(PasswordResetToken).filter(PasswordResetToken.token_hash == token_hash).first()
    if not reset_entry or reset_entry.used_at is not None:
        raise ValidationError("Reset token is invalid or has already been used.", code="invalid_reset_token")

    now = utc_now()
    expires_at = reset_entry.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise ValidationError("Reset token has expired. Request a new password reset.", code="expired_reset_token")

    user = db.query(User).filter(User.id == reset_entry.user_id).first()
    if not user or not user.is_active:
        raise ForbiddenError("Account is inactive or unavailable.")

    user.password_hash = hash_password(new_password)
    reset_entry.used_at = now
    # Revoke all active refresh sessions
    db.query(UserSession).filter(UserSession.user_id == user.id, UserSession.revoked_at.is_(None)).update(
        {"revoked_at": now}
    )
    record_audit_event(
        db,
        action="AUTH_PASSWORD_RESET",
        entity_type="user",
        entity_id=user.id,
        actor=user,
        ip_address=ip_address,
        commit=True,
    )
