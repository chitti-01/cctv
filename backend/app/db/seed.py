from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.permissions import ROLE_DEFINITIONS, ROLE_SUPER_ADMIN
from app.core.security import hash_password
from app.models.audit import AppSetting
from app.models.user import Role, User


def seed_database(db: Session) -> None:
    settings = get_settings()

    # 1. Seed canonical roles idempotently
    role_map = {}
    for role_name, defn in ROLE_DEFINITIONS.items():
        role = db.query(Role).filter(Role.name == role_name).first()
        if not role:
            role = Role(
                name=role_name,
                display_name=str(defn["display_name"]),
                description=str(defn["description"]),
                permissions_json=list(defn["permissions"]),  # type: ignore[arg-type]
            )
            db.add(role)
            db.flush()
        else:
            role.display_name = str(defn["display_name"])
            role.description = str(defn["description"])
            role.permissions_json = list(defn["permissions"])  # type: ignore[arg-type]
        role_map[role_name] = role

    # 2. Seed default application settings idempotently
    default_settings = [
        (
            "allow_self_registration",
            settings.ALLOW_SELF_REGISTRATION,
            "Allow new personnel to self-register (creates Security Officer accounts only when enabled).",
        ),
        (
            "max_upload_size_mb",
            settings.MAX_UPLOAD_SIZE_MB,
            "Maximum allowed CCTV image file size in megabytes.",
        ),
        (
            "retention_policy_days",
            365,
            "Minimum institutional evidence retention period in days.",
        ),
        (
            "active_processing_provider",
            settings.ACTIVE_PROCESSING_PROVIDER,
            "Legacy alias for active processing provider.",
        ),
        (
            "active_ai_provider",
            settings.AI_ACTIVE_PROVIDER,
            "Single active image-processing provider (local, nvidia, stability, replicate).",
        ),
        (
            "active_ai_model",
            settings.AI_ACTIVE_MODEL,
            "Single active model identifier for the active provider.",
        ),
    ]
    for key, value, desc in default_settings:
        existing = db.query(AppSetting).filter(AppSetting.key == key).first()
        if not existing:
            db.add(AppSetting(key=key, value_json=value, description=desc))

    # 3. Seed initial Super Administrator only if no super_admin exists
    super_role = role_map[ROLE_SUPER_ADMIN]
    has_super_admin = db.query(User.id).filter(User.role_id == super_role.id).first()
    if not has_super_admin:
        existing_email = db.query(User).filter(User.email == settings.DEFAULT_ADMIN_EMAIL.lower()).first()
        if not existing_email:
            admin_user = User(
                email=settings.DEFAULT_ADMIN_EMAIL.lower(),
                full_name=settings.DEFAULT_ADMIN_NAME,
                badge_number="ADMIN-001",
                department="Institutional Security Operations",
                password_hash=hash_password(settings.DEFAULT_ADMIN_PASSWORD),
                role_id=super_role.id,
                is_active=True,
            )
            db.add(admin_user)

    db.commit()
