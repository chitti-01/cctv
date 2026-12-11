from typing import Dict, List, TYPE_CHECKING

from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from app.models.image import ImageAsset
    from app.models.investigation import Investigation
    from app.models.user import User

ROLE_SUPER_ADMIN = "super_admin"
ROLE_SECURITY_ADMIN = "security_admin"
ROLE_SECURITY_OFFICER = "security_officer"
ROLE_INVESTIGATOR = "investigator"

PERM_ADMIN_ACCESS = "admin:access"
PERM_USERS_MANAGE_ALL = "users:manage_all"
PERM_USERS_MANAGE_OPERATIONAL = "users:manage_operational"
PERM_ROLES_MANAGE = "roles:manage"
PERM_SETTINGS_MANAGE = "settings:manage"
PERM_SETTINGS_READ = "settings:read"
PERM_AUDIT_READ = "audit:read"

PERM_INVESTIGATIONS_READ_ALL = "investigations:read_all"
PERM_INVESTIGATIONS_WRITE_ALL = "investigations:write_all"
PERM_INVESTIGATIONS_CREATE = "investigations:create"
PERM_INVESTIGATIONS_READ_SCOPED = "investigations:read_assigned_or_created"
PERM_INVESTIGATIONS_WRITE_SCOPED = "investigations:write_assigned_or_created"

PERM_ATTACHMENTS_ADD = "attachments:add"
PERM_ATTACHMENTS_REMOVE_ANY = "attachments:remove_any"

PERM_IMAGES_UPLOAD = "images:upload"
PERM_IMAGES_PROCESS = "images:process"
PERM_IMAGES_READ_ALL = "images:read_all"
PERM_IMAGES_READ_SCOPED = "images:read_own_or_case"
PERM_IMAGES_ARCHIVE_ANY = "images:archive_any"

ROLE_DEFINITIONS: Dict[str, Dict[str, object]] = {
    ROLE_SUPER_ADMIN: {
        "display_name": "Super Administrator",
        "description": "Full institutional platform control including system settings, roles, and all security records.",
        "permissions": [
            PERM_ADMIN_ACCESS,
            PERM_USERS_MANAGE_ALL,
            PERM_ROLES_MANAGE,
            PERM_SETTINGS_MANAGE,
            PERM_SETTINGS_READ,
            PERM_AUDIT_READ,
            PERM_INVESTIGATIONS_READ_ALL,
            PERM_INVESTIGATIONS_WRITE_ALL,
            PERM_INVESTIGATIONS_CREATE,
            PERM_INVESTIGATIONS_READ_SCOPED,
            PERM_INVESTIGATIONS_WRITE_SCOPED,
            PERM_ATTACHMENTS_ADD,
            PERM_ATTACHMENTS_REMOVE_ANY,
            PERM_IMAGES_UPLOAD,
            PERM_IMAGES_PROCESS,
            PERM_IMAGES_READ_ALL,
            PERM_IMAGES_READ_SCOPED,
            PERM_IMAGES_ARCHIVE_ANY,
        ],
    },
    ROLE_SECURITY_ADMIN: {
        "display_name": "Security Administrator",
        "description": "Oversees campus security operations, operational user accounts, audit logs, and all investigations.",
        "permissions": [
            PERM_ADMIN_ACCESS,
            PERM_USERS_MANAGE_OPERATIONAL,
            PERM_SETTINGS_READ,
            PERM_AUDIT_READ,
            PERM_INVESTIGATIONS_READ_ALL,
            PERM_INVESTIGATIONS_WRITE_ALL,
            PERM_INVESTIGATIONS_CREATE,
            PERM_INVESTIGATIONS_READ_SCOPED,
            PERM_INVESTIGATIONS_WRITE_SCOPED,
            PERM_ATTACHMENTS_ADD,
            PERM_ATTACHMENTS_REMOVE_ANY,
            PERM_IMAGES_UPLOAD,
            PERM_IMAGES_PROCESS,
            PERM_IMAGES_READ_ALL,
            PERM_IMAGES_READ_SCOPED,
            PERM_IMAGES_ARCHIVE_ANY,
        ],
    },
    ROLE_SECURITY_OFFICER: {
        "display_name": "Security Officer",
        "description": "Uploads CCTV evidence, runs image processing, and manages assigned or created incident investigations.",
        "permissions": [
            PERM_IMAGES_UPLOAD,
            PERM_IMAGES_PROCESS,
            PERM_IMAGES_READ_SCOPED,
            PERM_INVESTIGATIONS_CREATE,
            PERM_INVESTIGATIONS_READ_SCOPED,
            PERM_INVESTIGATIONS_WRITE_SCOPED,
            PERM_ATTACHMENTS_ADD,
        ],
    },
    ROLE_INVESTIGATOR: {
        "display_name": "Investigator",
        "description": "Analyzes CCTV evidence, performs enhancements, and investigates assigned or created cases.",
        "permissions": [
            PERM_IMAGES_UPLOAD,
            PERM_IMAGES_PROCESS,
            PERM_IMAGES_READ_SCOPED,
            PERM_INVESTIGATIONS_CREATE,
            PERM_INVESTIGATIONS_READ_SCOPED,
            PERM_INVESTIGATIONS_WRITE_SCOPED,
            PERM_ATTACHMENTS_ADD,
        ],
    },
}


def get_role_permissions(role_name: str) -> List[str]:
    defn = ROLE_DEFINITIONS.get(role_name)
    if not defn:
        return []
    return list(defn["permissions"])  # type: ignore[arg-type]


def user_has_permission(user: "User", permission: str) -> bool:
    if not user.is_active or not user.role:
        return False
    perms = user.role.permissions_json or get_role_permissions(user.role.name)
    return permission in perms


def is_admin_role(user: "User") -> bool:
    return bool(user.role and user.role.name in (ROLE_SUPER_ADMIN, ROLE_SECURITY_ADMIN))


def can_access_investigation(user: "User", investigation: "Investigation") -> bool:
    if user_has_permission(user, PERM_INVESTIGATIONS_READ_ALL):
        return True
    return (
        investigation.created_by_id == user.id
        or investigation.assigned_officer_id == user.id
    )


def can_edit_investigation(user: "User", investigation: "Investigation") -> bool:
    if user_has_permission(user, PERM_INVESTIGATIONS_WRITE_ALL):
        return True
    return (
        investigation.created_by_id == user.id
        or investigation.assigned_officer_id == user.id
    )


def can_access_image(db: Session, user: "User", image: "ImageAsset") -> bool:
    if user_has_permission(user, PERM_IMAGES_READ_ALL):
        return True
    if image.uploaded_by_id == user.id:
        return True

    from app.models.investigation import Investigation, InvestigationAttachment

    accessible_case = (
        db.query(InvestigationAttachment.id)
        .join(Investigation, Investigation.id == InvestigationAttachment.investigation_id)
        .filter(
            InvestigationAttachment.image_id == image.id,
            (Investigation.created_by_id == user.id)
            | (Investigation.assigned_officer_id == user.id),
        )
        .first()
    )
    return accessible_case is not None


def can_remove_attachment(user: "User", investigation: "Investigation", image: "ImageAsset") -> bool:
    if user_has_permission(user, PERM_ATTACHMENTS_REMOVE_ANY):
        return True
    return investigation.created_by_id == user.id and image.uploaded_by_id == user.id
