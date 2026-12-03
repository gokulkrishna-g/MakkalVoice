"""Authentication, OTP rate limiting, Admin 2FA, JWT httpOnly cookies, and RBAC routes."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    REFRESH_COOKIE,
    clear_auth_cookies,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    get_optional_user,
    hash_password,
    set_auth_cookies,
    verify_password,
)
from app.db.session import get_db
from app.models.models import AuditLog, OTPChallenge, User, Ward
from app.schemas.schemas import (
    AdminLoginStep1In,
    AdminLoginStep2In,
    LanguageUpdateIn,
    OTPRequestIn,
    PublicOTPLoginIn,
    PublicRegisterIn,
    UserOut,
    WorkerLoginIn,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _issue_otp(db: Session, identifier: str, purpose: str) -> str:
    now = datetime.now(timezone.utc)
    ten_min_ago = now - timedelta(minutes=10)
    recent_cnt = db.execute(
        select(func.count(OTPChallenge.id)).where(
            OTPChallenge.identifier == identifier,
            OTPChallenge.created_at >= ten_min_ago,
        )
    ).scalar() or 0
    if recent_cnt >= 5:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="OTP rate limit exceeded (max 5 requests per 10 minutes). Please wait.",
        )
    code = f"{secrets.randbelow(900000) + 100000}"
    db.add(OTPChallenge(
        identifier=identifier,
        purpose=purpose,
        otp_code_hash=hash_password(code),
        expires_at=now + timedelta(minutes=10),
    ))
    db.commit()
    return code


def _verify_otp(db: Session, identifier: str, purpose: str, otp_code: str) -> None:
    now = datetime.now(timezone.utc)
    chal = db.execute(
        select(OTPChallenge)
        .where(
            OTPChallenge.identifier == identifier,
            OTPChallenge.purpose == purpose,
            OTPChallenge.consumed_at.is_(None),
        )
        .order_by(OTPChallenge.id.desc())
        .limit(1)
    ).scalar_one_or_none()
    if not chal:
        raise HTTPException(status_code=400, detail="No active OTP challenge found. Request a new OTP.")
    if chal.expires_at < now:
        raise HTTPException(status_code=400, detail="OTP expired. Request a new OTP.")
    if chal.attempts >= 5:
        raise HTTPException(status_code=429, detail="Maximum OTP verification attempts exceeded.")
    chal.attempts += 1
    if not verify_password(otp_code, chal.otp_code_hash):
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid OTP code.")
    chal.consumed_at = now
    db.commit()


def _login_success(response: Response, db: Session, user: User, request: Request, action: str):
    access = create_access_token(user)
    refresh = create_refresh_token(user)
    set_auth_cookies(response, access, refresh)
    db.add(AuditLog(
        actor_user_id=user.id,
        actor_role=user.role,
        action=action,
        entity_type="USER",
        entity_id=str(user.id),
        details_json={"preferred_lang": user.preferred_lang},
        ip_address=request.client.host if request.client else None,
    ))
    db.commit()
    return {
        "access_token": access,
        "token_type": "bearer",
        "user": UserOut.model_validate(user),
    }


@router.post("/otp/request")
def request_otp(body: OTPRequestIn, db: Session = Depends(get_db)):
    code = _issue_otp(db, body.identifier.strip(), body.purpose)
    payload = {
        "message": "OTP generated and valid for 10 minutes.",
        "identifier": body.identifier.strip(),
        "purpose": body.purpose,
    }
    if settings.APP_ENV == "development":
        payload["demo_otp_preview"] = code
    return payload


@router.post("/public/register")
def register_public(body: PublicRegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    phone = body.phone.strip()
    existing = db.execute(select(User).where(User.phone == phone)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="Phone number already registered. Please login with OTP.")
    _verify_otp(db, phone, "PUBLIC_LOGIN", body.otp_code.strip())
    ward_id = None
    if body.ward_number:
        w = db.execute(select(Ward).where(Ward.ward_number == body.ward_number)).scalar_one_or_none()
        if w:
            ward_id = w.id
    user = User(
        role="PUBLIC",
        full_name=body.full_name.strip(),
        phone=phone,
        password_hash=hash_password(secrets.token_urlsafe(16)),
        preferred_lang=body.preferred_lang if body.preferred_lang in ("ta", "en") else "ta",
        ward_id=ward_id,
        otp_verified_at=datetime.now(timezone.utc),
        is_synthetic=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _login_success(response, db, user, request, "PUBLIC_REGISTER")


@router.post("/public/login")
def login_public(body: PublicOTPLoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    phone = body.phone.strip()
    user = db.execute(select(User).where(User.phone == phone, User.role == "PUBLIC")).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Citizen account not found for this phone number.")
    _verify_otp(db, phone, "PUBLIC_LOGIN", body.otp_code.strip())
    user.otp_verified_at = datetime.now(timezone.utc)
    db.commit()
    return _login_success(response, db, user, request, "PUBLIC_OTP_LOGIN")


@router.post("/worker/login")
def login_worker(body: WorkerLoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    user = db.execute(
        select(User).where(User.worker_code == body.worker_code.strip(), User.role == "WORKER")
    ).scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid worker ID or password.")
    return _login_success(response, db, user, request, "WORKER_LOGIN")


@router.post("/admin/login-step1")
def admin_login_step1(body: AdminLoginStep1In, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.execute(
        select(User).where(func.lower(User.email) == email, User.role == "ADMIN_OFFICER")
    ).scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid officer email or password.")
    code = _issue_otp(db, email, "ADMIN_2FA")
    resp = {
        "message": "Step 1 verified. Second-step verification OTP issued.",
        "email": email,
        "requires_2fa": True,
    }
    if settings.APP_ENV == "development":
        resp["demo_otp_preview"] = code
    return resp


@router.post("/admin/login-step2")
def admin_login_step2(body: AdminLoginStep2In, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.execute(
        select(User).where(func.lower(User.email) == email, User.role == "ADMIN_OFFICER")
    ).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Administrator account not found.")
    _verify_otp(db, email, "ADMIN_2FA", body.otp_code.strip())
    return _login_success(response, db, user, request, "ADMIN_2FA_LOGIN")


@router.post("/refresh")
def refresh_access(response: Response, mv_refresh_token: str | None = Cookie(default=None), db: Session = Depends(get_db)):
    if not mv_refresh_token:
        raise HTTPException(status_code=401, detail="Refresh token missing")
    payload = decode_token(mv_refresh_token)
    if payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account inactive")
    new_access = create_access_token(user)
    new_refresh = create_refresh_token(user)
    set_auth_cookies(response, new_access, new_refresh)
    return {"access_token": new_access, "user": UserOut.model_validate(user)}


@router.post("/logout")
def logout(response: Response):
    clear_auth_cookies(response)
    return {"message": "Logged out"}


@router.get("/session")
def get_session(user: User | None = Depends(get_optional_user)):
    if not user:
        return {"authenticated": False, "user": None}
    return {"authenticated": True, "user": UserOut.model_validate(user)}


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)):
    return user


@router.patch("/language", response_model=UserOut)
def update_language(body: LanguageUpdateIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.preferred_lang = body.preferred_lang
    db.commit()
    db.refresh(user)
    return user
