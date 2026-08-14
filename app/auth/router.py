"""Authentication endpoints: register, login, refresh rotation, logout,
email verification, password reset and RBAC-protected admin helpers.

Every security-relevant action writes an entry to the audit log.
"""

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_roles
from app.auth.jwt import (
    create_access_token,
    create_service_token,
    decode_service_token,
)
from app.auth.refresh import generate_refresh_token, hash_refresh_token
from app.auth.security import hash_password, verify_password
from app.core.config import settings
from app.core.rate_limit import rate_limiter
from app.db.database import get_db
from app.models.refresh_token import RefreshToken
from app.models.user import User
from app.repositories.session_repository import SessionRepository
from app.repositories.token_repository import RefreshTokenRepository
from app.schemas.auth import (
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterResponse,
    ResetPasswordRequest,
    TokenResponse,
    UserMe,
)
from app.schemas.user import UserCreate, UserRead
from app.services.audit_service import record_audit
from app.services.user_service import (
    add_user,
    find_existing_user,
    find_user,
    find_user_by_email,
    list_users,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _service_token_for_response(token: str) -> str | None:
    """Expose one-time service tokens only outside production.

    Production must deliver verification / reset tokens by email (future work)
    and must never return them in the JSON body.
    """
    if settings.APP_ENV == "production":
        return None
    return token


@router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(user: UserCreate, request: Request, db: Session = Depends(get_db)):
    """Register a new user and issue an email-verification token."""
    rate_limiter.check(
        request,
        "register",
        settings.RATE_LIMIT_REGISTER_LIMIT,
        settings.RATE_LIMIT_REGISTER_WINDOW,
    )

    existing_user = find_existing_user(
        db,
        email=user.email,
        passport_number=user.passport_number,
    )
    if existing_user:
        record_audit(db, "register_failed", request=request, details={"reason": "duplicate"})
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email or passport number already registered",
        )

    db_user = add_user(db, user)
    verification_token = create_service_token(
        db_user.id,
        "email_verify",
        settings.EMAIL_VERIFY_TOKEN_EXPIRE_MINUTES,
    )
    record_audit(db, "register", user_id=db_user.id, request=request)

    return RegisterResponse(
        user=UserRead.model_validate(db_user),
        verification_token=_service_token_for_response(verification_token),
    )


@router.post("/login", response_model=TokenResponse)
def login(login_data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """Authenticate a user and issue an access + refresh token pair."""
    # IP-level guard runs first; per-email counters only tick on failures.
    rate_limiter.check(
        request,
        "login_ip",
        settings.RATE_LIMIT_LOGIN_IP_LIMIT,
        settings.RATE_LIMIT_LOGIN_IP_WINDOW,
    )

    user = find_user_by_email(db, login_data.email)
    if user is None or user.hashed_password is None or not user.is_active:
        rate_limiter.check(
            request,
            "login_email",
            settings.RATE_LIMIT_LOGIN_EMAIL_LIMIT,
            settings.RATE_LIMIT_LOGIN_EMAIL_WINDOW,
            extra=login_data.email,
        )
        record_audit(
            db,
            "login_failed",
            request=request,
            details={"email": login_data.email, "reason": "invalid_credentials"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    if not verify_password(login_data.password, user.hashed_password):
        rate_limiter.check(
            request,
            "login_email",
            settings.RATE_LIMIT_LOGIN_EMAIL_LIMIT,
            settings.RATE_LIMIT_LOGIN_EMAIL_WINDOW,
            extra=login_data.email,
        )
        record_audit(
            db,
            "login_failed",
            user_id=user.id,
            request=request,
            details={"reason": "wrong_password"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
        )

    access_token = create_access_token({"sub": str(user.id), "role": user.role})
    refresh_token_plain = generate_refresh_token()
    refresh_expires = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )

    token_repo = RefreshTokenRepository(db)
    refresh_record = token_repo.create(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(refresh_token_plain),
            expires_at=refresh_expires,
        )
    )

    SessionRepository(db).create_session(
        user_id=user.id,
        refresh_token_id=refresh_record.id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        expires_at=refresh_expires,
    )

    record_audit(db, "login", user_id=user.id, request=request)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token_plain,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.get("/me", response_model=UserMe)
def read_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user's profile."""
    return current_user


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(data: RefreshRequest, request: Request, db: Session = Depends(get_db)):
    """Rotate a refresh token and return a fresh access + refresh pair."""
    token_hash = hash_refresh_token(data.refresh_token)
    token_repo = RefreshTokenRepository(db)
    record = token_repo.find_active_by_hash(token_hash)

    if record is None or record.expires_at <= datetime.now(timezone.utc):
        record_audit(db, "refresh_failed", request=request, details={"reason": "invalid_or_expired"})
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    user = record.user
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User no longer exists or is inactive",
        )

    # Rotation: revoke the old token and issue a new one (keeps the lineage).
    new_plain = generate_refresh_token()
    new_expires = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    new_record = token_repo.create(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(new_plain),
            expires_at=new_expires,
            replaced_by=record.replaced_by or record.id,
        )
    )
    record.revoked_at = datetime.now(timezone.utc)
    record.replaced_by = new_record.id
    token_repo.db.commit()

    # Move the session onto the new token.
    session_repo = SessionRepository(db)
    session_repo.revoke_by_refresh_token(record.id)
    session_repo.create_session(
        user_id=user.id,
        refresh_token_id=new_record.id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        expires_at=new_expires,
    )

    record_audit(db, "refresh", user_id=user.id, request=request)

    return TokenResponse(
        access_token=create_access_token({"sub": str(user.id), "role": user.role}),
        refresh_token=new_plain,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(data: LogoutRequest, request: Request, db: Session = Depends(get_db)):
    """Revoke a refresh token and its login session."""
    token_hash = hash_refresh_token(data.refresh_token)
    token_repo = RefreshTokenRepository(db)
    record = token_repo.find_active_by_hash(token_hash)

    if record is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already revoked refresh token",
        )

    token_repo.revoke(record)
    SessionRepository(db).revoke_by_refresh_token(record.id)
    record_audit(db, "logout", user_id=record.user_id, request=request)

    return MessageResponse(message="Logged out successfully")


@router.post("/logout-all", response_model=MessageResponse)
def logout_all(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Revoke every refresh token and session belonging to the user."""
    RefreshTokenRepository(db).revoke_all_for_user(current_user.id)
    SessionRepository(db).revoke_all_for_user(current_user.id)
    record_audit(db, "logout_all", user_id=current_user.id, request=request)

    return MessageResponse(message="All sessions revoked")


@router.get("/verify-email", response_model=MessageResponse)
def verify_email(
    token: str = Query(..., description="Email verification token"),
    request: Request = None,  # injected by FastAPI; may be None in tests
    db: Session = Depends(get_db),
):
    """Mark the user's email as verified using a one-time token."""
    user_id = decode_service_token(token, "email_verify")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired verification token",
        )

    user = find_user(db, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    if not user.is_email_verified:
        user.is_email_verified = True
        db.commit()
        db.refresh(user)

    record_audit(db, "email_verified", user_id=user.id, request=request)
    return MessageResponse(message="Email verified successfully")


@router.post("/forgot-password", response_model=MessageResponse)
def forgot_password(
    data: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Generate a password-reset token for the given email address.

    Development returns ``detail.reset_token`` so demo/tests/e2e work without
    email. Production omits the token entirely — real email delivery is still
    future work.
    """
    rate_limiter.check(
        request,
        "forgot_password",
        settings.RATE_LIMIT_FORGOT_PASSWORD_LIMIT,
        settings.RATE_LIMIT_FORGOT_PASSWORD_WINDOW,
        extra=data.email,
    )

    user = find_user_by_email(db, data.email)
    if user is None:
        # Do not leak whether the email is registered.
        record_audit(db, "forgot_password_failed", request=request, details={"reason": "not_found"})
        return MessageResponse(
            message="If this email is registered, a reset link has been sent"
        )

    reset_token = create_service_token(
        user.id,
        "password_reset",
        settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES,
    )
    record_audit(db, "forgot_password", user_id=user.id, request=request)

    exposed = _service_token_for_response(reset_token)
    return MessageResponse(
        message="If this email is registered, a reset link has been sent",
        detail={"reset_token": exposed} if exposed else None,
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(
    data: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Set a new password using a reset token; revoke all existing sessions."""
    user_id = decode_service_token(data.token, "password_reset")
    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )

    user = find_user(db, user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    user.hashed_password = hash_password(data.new_password)
    db.commit()
    db.refresh(user)

    # A reset means every existing session becomes invalid immediately.
    RefreshTokenRepository(db).revoke_all_for_user(user.id)
    SessionRepository(db).revoke_all_for_user(user.id)
    record_audit(db, "password_reset", user_id=user.id, request=request)

    return MessageResponse(message="Password reset successfully")


@router.get("/admin/users", response_model=list[UserRead])
def admin_list_users(
    current_user: User = Depends(require_roles("admin")),
    db: Session = Depends(get_db),
):
    """List all users — admin only (RBAC demonstration endpoint)."""
    return list_users(db, skip=0, limit=100)

