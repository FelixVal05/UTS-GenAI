"""Endpoint Admin (READ-ONLY, GET saja). Grup route baru: /api/admin.

Seluruh route dilindungi Role Guard `require_admin`. Tidak ada endpoint POST/PUT/PATCH/DELETE —
nilai & log hanya berubah dari aktivitas user sendiri.
"""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..auth_deps import require_admin
from ..db import get_db
from ..models import InterviewSession
from ..models_auth import User, UserActivityLog, UserAssessment, UserCV
from ..services.activity import activity_label

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


def _iso(dt):
    return dt.isoformat() + "Z" if dt else None


def _cv_dict(cv: UserCV) -> dict:
    base = f"/api/admin/users/{cv.user_id}/cvs/{cv.id}/file"
    return {
        "id": cv.id,
        "session_id": cv.session_id,
        "filename": cv.original_filename,
        "file_size": cv.file_size,
        "content_type": cv.content_type,
        "uploaded_at": _iso(cv.uploaded_at),
        "preview_url": base,
        "download_url": f"{base}?download=true",
        "file_available": Path(cv.stored_path).exists(),
    }


def _assessment_summary(a: UserAssessment | None) -> dict | None:
    if not a:
        return None
    return {
        "id": a.id,
        "session_id": a.session_id,
        "scenario": a.scenario,
        "overall_score": a.overall_score,
        "status": a.status,
        "created_at": _iso(a.created_at),
        "updated_at": _iso(a.updated_at),
    }


def _log_dict(l: UserActivityLog) -> dict:
    return {
        "id": l.id,
        "activity_type": l.activity_type,
        "activity_label": activity_label(l.activity_type),
        "detail": l.detail,
        "session_id": l.session_id,
        "created_at": _iso(l.created_at),
    }


@router.get("/users")
def list_users(
    q: str | None = Query(None, description="Cari berdasarkan nama/email"),
    cv_status: str | None = Query(None, pattern="^(uploaded|missing)$"),
    assessment_status: str | None = Query(None, pattern="^(completed|in_progress|none)$"),
    db: Session = Depends(get_db),
):
    users = db.query(User).order_by(User.created_at.desc()).all()

    cv_stats = {
        uid: (cnt, last) for uid, cnt, last in
        db.query(UserCV.user_id, func.count(UserCV.id), func.max(UserCV.uploaded_at)).group_by(UserCV.user_id)
    }
    latest_assessment: dict[int, UserAssessment] = {}
    latest_completed: dict[int, UserAssessment] = {}
    assessment_count: dict[int, int] = {}
    for a in db.query(UserAssessment).order_by(UserAssessment.updated_at.desc()):
        assessment_count[a.user_id] = assessment_count.get(a.user_id, 0) + 1
        latest_assessment.setdefault(a.user_id, a)
        if a.status == "completed":
            latest_completed.setdefault(a.user_id, a)

    last_log_sub = (db.query(UserActivityLog.user_id, func.max(UserActivityLog.id).label("mid"))
                    .group_by(UserActivityLog.user_id).subquery())
    last_logs = {
        l.user_id: l for l in
        db.query(UserActivityLog).join(last_log_sub, UserActivityLog.id == last_log_sub.c.mid)
    }

    items = []
    for u in users:
        cnt, last_cv = cv_stats.get(u.id, (0, None))
        la = latest_assessment.get(u.id)
        lc = latest_completed.get(u.id)
        a_status = lc.status if lc else (la.status if la else "none")
        items.append({
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "avatar_url": u.avatar_url,
            "role": u.role,
            "created_at": _iso(u.created_at),
            "last_login_at": _iso(u.last_login_at),
            "cv": {"status": "uploaded" if cnt else "missing", "count": cnt, "last_uploaded_at": _iso(last_cv)},
            "assessment": {
                "status": a_status,
                "count": assessment_count.get(u.id, 0),
                "latest": _assessment_summary(la),
                "latest_completed": _assessment_summary(lc),
            },
            "last_activity": _log_dict(last_logs[u.id]) if u.id in last_logs else None,
        })

    stats = {
        "total_users": len(items),
        "users_with_cv": sum(1 for i in items if i["cv"]["status"] == "uploaded"),
        "users_with_assessment": sum(1 for i in items if i["assessment"]["status"] == "completed"),
        "average_score": (
            round(sum(s) / len(s), 1)
            if (s := [i["assessment"]["latest_completed"]["overall_score"] for i in items
                      if i["assessment"]["latest_completed"]
                      and i["assessment"]["latest_completed"]["overall_score"] is not None])
            else None
        ),
    }

    if q:
        needle = q.strip().lower()
        items = [i for i in items if needle in (i["name"] or "").lower() or needle in i["email"].lower()]
    if cv_status:
        items = [i for i in items if i["cv"]["status"] == cv_status]
    if assessment_status:
        items = [i for i in items if i["assessment"]["status"] == assessment_status]

    return {"stats": stats, "count": len(items), "users": items}


@router.get("/users/{user_id}")
def user_detail(user_id: int, db: Session = Depends(get_db)):
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(404, "User tidak ditemukan")

    cvs = db.query(UserCV).filter(UserCV.user_id == u.id).order_by(UserCV.uploaded_at.desc()).all()
    assessments = (db.query(UserAssessment).filter(UserAssessment.user_id == u.id)
                   .order_by(UserAssessment.updated_at.desc()).all())
    logs = (db.query(UserActivityLog).filter(UserActivityLog.user_id == u.id)
            .order_by(UserActivityLog.created_at.desc(), UserActivityLog.id.desc()).all())

    latest_completed = next((a for a in assessments if a.status == "completed"), None)
    latest_detail = None
    if latest_completed:
        s = db.get(InterviewSession, latest_completed.session_id) if latest_completed.session_id else None
        latest_detail = {
            **_assessment_summary(latest_completed),
            "report": latest_completed.details,
            "session": {
                "persona": s.persona, "language": s.language, "status": s.status,
                "created_at": _iso(s.created_at), "turn_count": len(s.turns),
            } if s else None,
        }

    latest_cv = cvs[0] if cvs else None
    return {
        "user": {
            "id": u.id, "name": u.name, "email": u.email, "avatar_url": u.avatar_url, "role": u.role,
            "created_at": _iso(u.created_at), "last_login_at": _iso(u.last_login_at),
        },
        "cv": _cv_dict(latest_cv) if latest_cv else None,
        "cv_preview_url": _cv_dict(latest_cv)["preview_url"] if latest_cv else None,
        "cv_history": [_cv_dict(c) for c in cvs],
        "latest_assessment": latest_detail,
        "assessments": [_assessment_summary(a) for a in assessments],
        "activity_logs": [_log_dict(l) for l in logs],
    }


@router.get("/users/{user_id}/cvs/{cv_id}/file")
def cv_file(user_id: int, cv_id: int, download: bool = False, db: Session = Depends(get_db)):
    cv = db.get(UserCV, cv_id)
    if not cv or cv.user_id != user_id:
        raise HTTPException(404, "CV tidak ditemukan")
    path = Path(cv.stored_path)
    if not path.exists():
        raise HTTPException(404, "File CV tidak tersedia di server")
    return FileResponse(
        path,
        media_type=cv.content_type or "application/pdf",
        filename=cv.original_filename,
        content_disposition_type="attachment" if download else "inline",
    )
