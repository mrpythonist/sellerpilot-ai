"""Auth endpoints: register, login, refresh, logout, email verification,
password recovery, and the current user profile.

Login is blocked until the email address is verified. Failed logins are
rate limited per email (5 failures in 15 minutes, then 429). The key is
the email alone: the client IP comes from X-Forwarded-For and can be
spoofed, so it must not reset the counter.
Refresh tokens rotate on every use. Email verification and password
reset tokens are random values stored hashed, single use, time limited.
In development the mail is written to the dev outbox file; no real email
is sent and no token is written to the application logs.
"""

import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..audit import write_audit
from ..config import settings
from ..database import as_aware, get_db
from ..deps import client_ip, get_current_user
from ..mail import send_password_reset_email, send_verification_email
from ..models import EmailVerificationToken, PasswordResetToken, RefreshToken, User
from ..schemas import (
    LoginIn,
    LogoutIn,
    ProfileUpdateIn,
    RefreshIn,
    RegisterIn,
    RequestPasswordResetIn,
    ResetPasswordIn,
    TokenOut,
    UserOut,
    VerifyEmailIn,
)
from ..security import (
    create_access_token,
    hash_password,
    hash_token,
    new_token,
    password_is_acceptable,
    verify_password,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

# In memory login rate limiting: email -> list of failure timestamps.
# The key is the email alone, never the client IP. The client IP comes
# from X-Forwarded-For, which anyone can spoof, so keying on (email, ip)
# let an attacker reset the counter by rotating the header. A Redis
# backed limiter is the production follow up.
_LOGIN_FAILURES: dict[str, list[float]] = {}
_LOGIN_WINDOW_SECONDS = 15 * 60
_LOGIN_MAX_FAILURES = 5


def _login_blocked(email: str) -> bool:
    now = time.time()
    failures = [t for t in _LOGIN_FAILURES.get(email, []) if now - t < _LOGIN_WINDOW_SECONDS]
    _LOGIN_FAILURES[email] = failures
    return len(failures) >= _LOGIN_MAX_FAILURES


def _record_login_failure(email: str) -> None:
    _LOGIN_FAILURES.setdefault(email, []).append(time.time())


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        email_verified=user.email_verified_at is not None,
        created_at=user.created_at,
    )


def _issue_tokens(db: Session, user: User) -> tuple[str, str]:
    access = create_access_token(str(user.id))
    refresh_value = new_token()
    refresh = RefreshToken(
        user_id=user.id,
        token_hash=hash_token(refresh_value),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.jwt_refresh_token_expire_days),
    )
    db.add(refresh)
    return access, refresh_value


def _send_verification(db: Session, user: User) -> None:
    token = new_token()
    record = EmailVerificationToken(
        user_id=user.id,
        token_hash=hash_token(token),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.email_verification_expire_hours),
    )
    db.add(record)
    db.flush()
    verify_url = f"{settings.app_url}/verify-email?token={token}"
    send_verification_email(user.email, token, verify_url)


@router.post("/register", status_code=201)
def register(payload: RegisterIn, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower()
    problem = password_is_acceptable(payload.password)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    existing = db.query(User).filter_by(email=email).first()
    if existing is not None:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
    user = User(email=email, password_hash=hash_password(payload.password), full_name=payload.full_name)
    db.add(user)
    db.flush()
    _send_verification(db, user)
    write_audit(
        db,
        action="register",
        resource_type="user",
        resource_id=str(user.id),
        result="success",
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": _user_out(user), "message": "Registration complete. Check your email to verify your address."}


@router.post("/verify-email")
def verify_email(payload: VerifyEmailIn, request: Request, db: Session = Depends(get_db)):
    record = db.query(EmailVerificationToken).filter_by(token_hash=hash_token(payload.token)).first()
    now = datetime.now(timezone.utc)
    if record is None or record.used_at is not None or as_aware(record.expires_at) < now:
        raise HTTPException(status_code=400, detail="This verification link is invalid or has expired.")
    user = db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="This verification link is invalid or has expired.")
    record.used_at = now
    user.email_verified_at = now
    write_audit(
        db,
        action="email_verified",
        resource_type="user",
        resource_id=str(user.id),
        result="success",
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": _user_out(user)}


@router.post("/login")
def login(payload: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower()
    ip = client_ip(request) or "unknown"
    if _login_blocked(email):
        raise HTTPException(status_code=429, detail="Too many failed login attempts. Try again later.")
    user = db.query(User).filter_by(email=email).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        _record_login_failure(email)
        write_audit(
            db,
            action="login",
            resource_type="user",
            resource_id=str(user.id) if user else None,
            result="failure",
            user_id=user.id if user else None,
            ip_address=ip,
        )
        db.commit()
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    if user.email_verified_at is None:
        raise HTTPException(status_code=403, detail="Verify your email address before logging in.")
    access, refresh_value = _issue_tokens(db, user)
    user.last_login_at = datetime.now(timezone.utc)
    write_audit(
        db,
        action="login",
        resource_type="user",
        resource_id=str(user.id),
        result="success",
        user_id=user.id,
        ip_address=ip,
    )
    db.commit()
    return {"data": TokenOut(access_token=access, refresh_token=refresh_value, user=_user_out(user))}


@router.post("/refresh")
def refresh(payload: RefreshIn, request: Request, db: Session = Depends(get_db)):
    record = db.query(RefreshToken).filter_by(token_hash=hash_token(payload.refresh_token)).first()
    now = datetime.now(timezone.utc)
    if record is None or record.revoked_at is not None or as_aware(record.expires_at) < now:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or has expired.")
    user = db.get(User, record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or has expired.")
    record.revoked_at = now
    access, refresh_value = _issue_tokens(db, user)
    db.commit()
    return {"data": TokenOut(access_token=access, refresh_token=refresh_value, user=_user_out(user))}


@router.post("/logout")
def logout(payload: LogoutIn, request: Request, db: Session = Depends(get_db)):
    record = db.query(RefreshToken).filter_by(token_hash=hash_token(payload.refresh_token)).first()
    if record is not None and record.revoked_at is None:
        record.revoked_at = datetime.now(timezone.utc)
        write_audit(
            db,
            action="logout",
            resource_type="user",
            resource_id=str(record.user_id),
            result="success",
            user_id=record.user_id,
            ip_address=client_ip(request),
        )
        db.commit()
    return {"data": {"logged_out": True}}


@router.post("/request-password-reset")
def request_password_reset(payload: RequestPasswordResetIn, request: Request, db: Session = Depends(get_db)):
    # Always return success so the endpoint does not reveal whether an
    # email address has an account.
    user = db.query(User).filter_by(email=payload.email.lower()).first()
    if user is not None:
        token = new_token()
        record = PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=datetime.now(timezone.utc) + timedelta(hours=settings.password_reset_expire_hours),
        )
        db.add(record)
        db.flush()
        reset_url = f"{settings.app_url}/reset-password?token={token}"
        send_password_reset_email(user.email, token, reset_url)
        write_audit(
            db,
            action="password_reset_requested",
            resource_type="user",
            resource_id=str(user.id),
            result="success",
            user_id=user.id,
            ip_address=client_ip(request),
        )
    db.commit()
    return {"data": {"message": "If an account exists for this email, a reset link has been sent."}}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    problem = password_is_acceptable(payload.new_password)
    if problem:
        raise HTTPException(status_code=400, detail=problem)
    record = db.query(PasswordResetToken).filter_by(token_hash=hash_token(payload.token)).first()
    now = datetime.now(timezone.utc)
    if record is None or record.used_at is not None or as_aware(record.expires_at) < now:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired.")
    user = db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status_code=400, detail="This reset link is invalid or has expired.")
    record.used_at = now
    user.password_hash = hash_password(payload.new_password)
    # Revoke every refresh token so old sessions end on password change.
    db.query(RefreshToken).filter_by(user_id=user.id, revoked_at=None).update({"revoked_at": now})
    write_audit(
        db,
        action="password_reset",
        resource_type="user",
        resource_id=str(user.id),
        result="success",
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": {"message": "Password has been reset. Log in with the new password."}}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"data": _user_out(user)}


@router.patch("/me")
def update_me(
    payload: ProfileUpdateIn, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    if payload.full_name is not None:
        user.full_name = payload.full_name
    write_audit(
        db,
        action="profile_updated",
        resource_type="user",
        resource_id=str(user.id),
        result="success",
        user_id=user.id,
        ip_address=client_ip(request),
    )
    db.commit()
    return {"data": _user_out(user)}
