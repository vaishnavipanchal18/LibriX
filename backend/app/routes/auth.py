"""Authentication, registration, token refresh, and profile routes."""

from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.config import get_settings
from backend.app.database import get_db
from backend.app.models.operations import Library, Role, User
from backend.app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from backend.app.security.deps import get_current_user, login_rate_limiter, record_audit_log
from backend.app.security.jwt import create_access_token, create_refresh_token, decode_token
from backend.app.security.passwords import hash_password, hash_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _user_to_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        member_code=user.member_code,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name if user.role else "Student",
        status=user.status,
        department=user.department,
        phone=user.phone,
        created_at=user.created_at,
    )


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    settings = get_settings()
    response.set_cookie(
        key="librix_access_token",
        value=access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )
    response.set_cookie(
        key="librix_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        max_age=settings.refresh_token_expire_days * 86400,
        path="/api/auth",
    )


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_student(req: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> UserOut:
    """Public registration endpoint. Always assigns Student role; never Admin or Librarian."""
    existing = db.scalar(select(User).where(func.lower(User.email) == req.email.lower()))
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    student_role = db.scalar(select(Role).where(Role.name == "Student"))
    if not student_role:
        raise HTTPException(status_code=500, detail="Student role is not initialized")

    main_lib = db.scalar(select(Library).where(Library.code == "LIB-001"))
    max_id = db.scalar(select(func.max(User.id))) or 0
    member_code = f"STU-{max_id + 1001:04d}"

    user = User(
        library_id=main_lib.id if main_lib else None,
        role_id=student_role.id,
        member_code=member_code,
        email=req.email.lower(),
        full_name=req.full_name.strip(),
        password_hash=hash_password(req.password),
        status="active",
        department=req.department,
        phone=req.phone,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        user.id,
        "USER_REGISTERED",
        entity_type="user",
        entity_id=str(user.id),
        ip_address=request.client.host if request.client else None,
    )
    db.commit()
    db.refresh(user)
    return _user_to_out(user)


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate user with Argon2 password check and issue JWT access + HttpOnly refresh cookies."""
    client_ip = request.client.host if request.client else "unknown"
    login_rate_limiter.check(f"login:{client_ip}")

    user = db.scalar(select(User).where(func.lower(User.email) == req.email.lower()))
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    if user.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Account is '{user.status}'")

    role_name = user.role.name if user.role else "Student"
    access_token = create_access_token(user.id, user.email, role_name)
    refresh_token, _ = create_refresh_token(user.id, role_name)

    user.refresh_token_hash = hash_token(refresh_token)
    record_audit_log(db, user.id, "USER_LOGIN", entity_type="user", entity_id=str(user.id), ip_address=client_ip)
    db.commit()

    _set_auth_cookies(response, access_token, refresh_token)
    settings = get_settings()
    return TokenResponse(
        access_token=access_token,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=_user_to_out(user),
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_session(request: Request, response: Response, db: Session = Depends(get_db)) -> TokenResponse:
    """Rotate refresh token and issue a fresh short-lived access token."""
    raw_refresh = request.cookies.get("librix_refresh_token")
    if not raw_refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token missing")

    try:
        payload = decode_token(raw_refresh, expected_type="refresh")
        user_id = int(payload["sub"])
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token") from exc

    user = db.scalar(select(User).where(User.id == user_id))
    if not user or user.status != "active" or user.refresh_token_hash != hash_token(raw_refresh):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh session revoked")

    role_name = user.role.name if user.role else "Student"
    new_access = create_access_token(user.id, user.email, role_name)
    new_refresh, _ = create_refresh_token(user.id, role_name)
    user.refresh_token_hash = hash_token(new_refresh)
    db.commit()

    _set_auth_cookies(response, new_access, new_refresh)
    settings = get_settings()
    return TokenResponse(
        access_token=new_access,
        expires_in_minutes=settings.access_token_expire_minutes,
        user=_user_to_out(user),
    )


@router.post("/logout")
def logout(response: Response, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    """Revoke refresh token and clear auth cookies."""
    user.refresh_token_hash = None
    record_audit_log(db, user.id, "USER_LOGOUT", entity_type="user", entity_id=str(user.id))
    db.commit()
    response.delete_cookie("librix_access_token", path="/")
    response.delete_cookie("librix_refresh_token", path="/api/auth")
    return {"message": "Logged out successfully"}


@router.post("/forgot-password")
def forgot_password(req: ForgotPasswordRequest, db: Session = Depends(get_db)) -> dict:
    """Generate a time-limited reset token (never exposes real email delivery if SMTP is unconfigured)."""
    user = db.scalar(select(User).where(func.lower(User.email) == req.email.lower()))
    if user:
        raw_token = secrets.token_urlsafe(24)
        user.reset_token_hash = hash_token(raw_token)
        user.reset_token_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
        record_audit_log(db, user.id, "PASSWORD_RESET_REQUESTED", entity_type="user", entity_id=str(user.id))
        db.commit()
    return {
        "message": "If an account with that email exists, a password reset token has been generated.",
        "email_delivery": "disabled_in_local_demo",
    }


@router.post("/reset-password")
def reset_password(req: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict:
    """Reset password using a valid reset token."""
    token_digest = hash_token(req.token)
    user = db.scalar(select(User).where(User.reset_token_hash == token_digest))
    if not user or not user.reset_token_expires_at:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")
    exp = user.reset_token_expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired")

    user.password_hash = hash_password(req.new_password)
    user.reset_token_hash = None
    user.reset_token_expires_at = None
    user.refresh_token_hash = None
    record_audit_log(db, user.id, "PASSWORD_RESET_COMPLETED", entity_type="user", entity_id=str(user.id))
    db.commit()
    return {"message": "Password reset successfully"}


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)) -> UserOut:
    """Return currently authenticated user profile."""
    return _user_to_out(user)


@router.patch("/me", response_model=UserOut)
def update_me(
    req: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    """Update current user's non-privileged profile fields."""
    if req.full_name is not None:
        user.full_name = req.full_name.strip()
    if req.department is not None:
        user.department = req.department.strip()
    if req.phone is not None:
        user.phone = req.phone.strip()
    db.commit()
    db.refresh(user)
    return _user_to_out(user)
