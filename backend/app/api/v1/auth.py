from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import get_client_ip, get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    RegistrationStatusResponse,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from app.services.auth import (
    authenticate_user,
    create_password_reset,
    get_allow_self_registration,
    logout_user,
    refresh_user_session,
    register_user,
    reset_password_with_token,
    user_to_out,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/registration-status", response_model=RegistrationStatusResponse)
def registration_status(db: Session = Depends(get_db)):
    return RegistrationStatusResponse(allow_self_registration=get_allow_self_registration(db))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    access_token, refresh_token, user = authenticate_user(
        db,
        email=payload.email,
        password=payload.password,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=user_to_out(user),
    )


@router.post("/register", response_model=UserOut, status_code=201)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    user = register_user(
        db,
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        badge_number=payload.badge_number,
        department=payload.department,
        ip_address=get_client_ip(request),
    )
    return user_to_out(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    access_token, new_refresh, user = refresh_user_session(
        db,
        raw_refresh_token=payload.refresh_token,
        ip_address=get_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    return TokenResponse(
        access_token=access_token,
        refresh_token=new_refresh,
        user=user_to_out(user),
    )


@router.post("/logout")
def logout(
    payload: LogoutRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    logout_user(
        db,
        user=current_user,
        raw_refresh_token=payload.refresh_token,
        ip_address=get_client_ip(request),
    )
    return {"message": "Signed out successfully."}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return user_to_out(current_user)


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)):
    create_password_reset(db, email=payload.email, ip_address=get_client_ip(request))
    return {
        "message": "If an active institutional account matches that email, password reset instructions have been issued."
    }


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    reset_password_with_token(
        db,
        raw_token=payload.token,
        new_password=payload.new_password,
        ip_address=get_client_ip(request),
    )
    return {"message": "Password has been reset successfully. You may now sign in."}
