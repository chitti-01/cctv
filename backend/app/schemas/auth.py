from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, EmailStr, Field


class RoleOut(BaseModel):
    id: str
    name: str
    display_name: str
    description: str
    permissions: List[str]


class UserOut(BaseModel):
    id: str
    email: str
    full_name: str
    badge_number: Optional[str] = None
    department: Optional[str] = None
    role: str
    role_display_name: str
    permissions: List[str]
    is_active: bool
    last_login_at: Optional[datetime] = None
    created_at: datetime


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=10, max_length=128)
    badge_number: Optional[str] = Field(default=None, max_length=50)
    department: Optional[str] = Field(default=None, max_length=150)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=10, max_length=128)


class RegistrationStatusResponse(BaseModel):
    allow_self_registration: bool


class AdminCreateUserRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=10, max_length=128)
    role_name: str
    badge_number: Optional[str] = Field(default=None, max_length=50)
    department: Optional[str] = Field(default=None, max_length=150)
    is_active: bool = True


class AdminUpdateUserRequest(BaseModel):
    full_name: Optional[str] = Field(default=None, min_length=2, max_length=150)
    role_name: Optional[str] = None
    badge_number: Optional[str] = Field(default=None, max_length=50)
    department: Optional[str] = Field(default=None, max_length=150)
    is_active: Optional[bool] = None


class AuditLogOut(BaseModel):
    id: str
    actor_id: Optional[str] = None
    actor_email: Optional[str] = None
    action: str
    entity_type: str
    entity_id: Optional[str] = None
    ip_address: Optional[str] = None
    details: Dict[str, Any]
    created_at: datetime


class AppSettingOut(BaseModel):
    key: str
    value: Any
    description: str
    updated_at: datetime


class AppSettingsUpdateRequest(BaseModel):
    allow_self_registration: Optional[bool] = None
    max_upload_size_mb: Optional[int] = Field(default=None, ge=1, le=200)
    retention_policy_days: Optional[int] = Field(default=None, ge=30, le=3650)
    active_processing_provider: Optional[str] = None
