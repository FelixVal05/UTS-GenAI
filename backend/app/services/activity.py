"""Pencatatan History Log & penyimpanan CV/penilaian user (dipakai oleh middleware & auth)."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session

from ..auth_config import auth_settings
from ..models import InterviewSession
from ..models_auth import User, UserActivityLog, UserAssessment, UserCV

# Jenis aktivitas -> label yang ditampilkan di Dashboard Admin
ACTIVITY_LABELS: dict[str, str] = {
    "login": "Login",
    "logout": "Logout",
    "app_visit": "Membuka Aplikasi",
    "upload_cv": "Upload CV",
    "update_cv": "Update CV",
    "create_session": "Membuat Sesi Wawancara",
    "run_analysis": "Analisis CV & Lowongan",
    "start_interview": "Memulai Wawancara",
    "run_assessment": "Menjalankan Penilaian",
    "update_assessment": "Update Hasil Penilaian",
}

APP_VISIT_THROTTLE = timedelta(minutes=30)


def activity_label(activity_type: str) -> str:
    return ACTIVITY_LABELS.get(activity_type, activity_type.replace("_", " ").title())


def log_activity(db: Session, user_id: int, activity_type: str, detail: str | None = None,
                 session_id: str | None = None, ip: str | None = None) -> UserActivityLog:
    row = UserActivityLog(user_id=user_id, activity_type=activity_type, detail=detail,
                          session_id=session_id, ip_address=ip, created_at=datetime.utcnow())
    db.add(row)
    return row


def log_app_visit_throttled(db: Session, user_id: int, ip: str | None = None) -> bool:
    """Catat 'Membuka Aplikasi' maksimal sekali per 30 menit per user."""
    last = (db.query(UserActivityLog)
            .filter(UserActivityLog.user_id == user_id,
                    UserActivityLog.activity_type.in_(("app_visit", "login")))
            .order_by(UserActivityLog.created_at.desc()).first())
    if last and datetime.utcnow() - last.created_at < APP_VISIT_THROTTLE:
        return False
    log_activity(db, user_id, "app_visit", "Mengakses aplikasi Simulacra", ip=ip)
    return True


# ------------------------------------------------------------------- CV files
def storage_root() -> Path:
    root = Path(auth_settings.cv_storage_dir)
    if not root.is_absolute():
        root = Path(__file__).resolve().parents[2] / root  # relatif ke folder backend/
    return root


def save_user_cv(db: Session, user: User, filename: str, data: bytes,
                 session_id: str | None, content_type: str = "application/pdf") -> UserCV:
    digest = hashlib.sha256(data).hexdigest()
    previous = db.query(UserCV).filter(UserCV.user_id == user.id).order_by(UserCV.uploaded_at.desc()).first()

    # File identik dengan CV milik user yang sudah tersimpan -> pakai ulang file di disk
    same = db.query(UserCV).filter(UserCV.user_id == user.id, UserCV.sha256 == digest).first()
    if same and Path(same.stored_path).exists():
        stored = same.stored_path
    else:
        folder = storage_root() / str(user.id)
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{uuid.uuid4().hex}.pdf"
        path.write_bytes(data)
        stored = str(path)

    safe_name = Path(filename or "cv.pdf").name[:255] or "cv.pdf"
    cv = UserCV(user_id=user.id, session_id=session_id, original_filename=safe_name,
                stored_path=stored, content_type=content_type or "application/pdf",
                file_size=len(data), sha256=digest, uploaded_at=datetime.utcnow())
    db.add(cv)
    kind = "update_cv" if previous else "upload_cv"
    log_activity(db, user.id, kind, f"{safe_name} ({round(len(data) / 1024)} KB)", session_id=session_id)
    return cv


# ---------------------------------------------------------------- assessments
def ensure_assessment(db: Session, user_id: int, session_id: str) -> UserAssessment:
    a = db.query(UserAssessment).filter(UserAssessment.session_id == session_id).first()
    if a:
        return a
    s = db.get(InterviewSession, session_id)
    a = UserAssessment(user_id=user_id, session_id=session_id,
                       scenario=s.scenario if s else None, status="in_progress",
                       created_at=datetime.utcnow(), updated_at=datetime.utcnow())
    db.add(a)
    return a


def session_owner_id(db: Session, session_id: str) -> int | None:
    a = db.query(UserAssessment).filter(UserAssessment.session_id == session_id).first()
    return a.user_id if a else None
