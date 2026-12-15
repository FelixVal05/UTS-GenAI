"""Endpoint autentikasi Google OAuth 2.0 (grup route baru: /api/auth)."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth_config import auth_settings
from ..auth_deps import get_current_user
from ..db import get_db
from ..models_auth import User
from ..services import activity
from ..services.auth import (
    DomainNotAllowedError, GoogleAuthError, create_access_token, is_allowed_email, verify_google_token,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class GoogleLoginBody(BaseModel):
    credential: str | None = None     # ID token (Google Identity Services)
    access_token: str | None = None   # OAuth 2.0 access token (token client)


def _client_ip(request: Request) -> str | None:
    fwd = request.headers.get("x-forwarded-for")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else None


def user_public(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "avatar_url": u.avatar_url, "role": u.role}


@router.get("/config")
def auth_config():
    """Konfigurasi publik untuk halaman login (tidak berisi rahasia)."""
    return {
        "google_client_id": auth_settings.google_client_id,
        "allowed_domain": auth_settings.allowed_email_domain,
        "allow_subdomains": auth_settings.allow_email_subdomains,
    }


@router.post("/google")
async def google_login(body: GoogleLoginBody, request: Request, db: Session = Depends(get_db)):
    try:
        ident = await run_in_threadpool(
            verify_google_token, credential=body.credential, access_token=body.access_token
        )
    except GoogleAuthError as e:
        raise HTTPException(401, str(e))

    # Validasi domain di server — tidak bergantung pada pembatasan di frontend
    if not is_allowed_email(ident.email):
        raise HTTPException(
            403,
            {
                "code": "domain_not_allowed",
                "message": f"Akses ditolak. Email {ident.email} bukan akun institusi "
                           f"@{auth_settings.allowed_email_domain}.",
                "email": ident.email,
            },
        )

    user = db.query(User).filter(User.google_id == ident.sub).first() \
        or db.query(User).filter(User.email == ident.email).first()
    if user is None:
        user = User(email=ident.email, role="user", created_at=datetime.utcnow())
        db.add(user)
    user.email = ident.email
    user.google_id = ident.sub
    user.name = ident.name or user.name or ident.email.split("@")[0]
    user.avatar_url = ident.picture or user.avatar_url
    if ident.email in auth_settings.admin_email_set:
        user.role = "admin"
    user.last_login_at = datetime.utcnow()
    db.flush()
    activity.log_activity(db, user.id, "login", "Login dengan Google", ip=_client_ip(request))
    db.commit()
    db.refresh(user)

    return {
        "access_token": create_access_token(user.id, user.role),
        "token_type": "bearer",
        "expires_in": auth_settings.auth_token_ttl_hours * 3600,
        "user": user_public(user),
        "redirect_to": "/admin" if user.role == "admin" else "/",
    }


@router.get("/me")
def me(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if activity.log_app_visit_throttled(db, user.id, ip=_client_ip(request)):
        db.commit()
    return user_public(user)


@router.post("/logout")
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    activity.log_activity(db, user.id, "logout", "Keluar dari aplikasi", ip=_client_ip(request))
    db.commit()
    return {"ok": True}
