"""Dependency guard untuk endpoint yang butuh login / role admin."""
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .db import get_db
from .models_auth import User
from .services.auth import bearer_from_header, decode_access_token


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    payload = decode_access_token(bearer_from_header(request.headers.get("authorization")))
    if not payload:
        raise HTTPException(401, "Sesi login tidak valid atau sudah berakhir. Silakan login kembali.")
    user = db.get(User, int(payload["sub"]))
    if not user:
        raise HTTPException(401, "Akun tidak ditemukan")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    """Role Guard: hanya user dengan role 'admin' yang boleh lewat."""
    if user.role != "admin":
        raise HTTPException(403, "Akses ditolak: halaman ini khusus admin")
    return user
