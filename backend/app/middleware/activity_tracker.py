"""Middleware pencatat aktivitas otomatis (History Log) — NON-INVASIVE.

Middleware ini hanya *mengamati* request ke endpoint lama (tanpa mengubah request maupun
response) dan, bila request membawa token login (Authorization: Bearer ...) dan endpoint
lama sukses (2xx), mencatat:

  POST /sessions               -> "Membuat Sesi Wawancara" (+ simpan file CV -> "Upload/Update CV")
  POST /sessions/{id}/plan     -> "Analisis CV & Lowongan"
  POST /sessions/{id}/start    -> "Memulai Wawancara"
  POST /sessions/{id}/finish   -> "Menjalankan Penilaian" / "Update Hasil Penilaian" (+ user_assessments)

Semua kesalahan pencatatan ditelan (try/except) sehingga tidak pernah merusak alur lama.
Request tanpa token diteruskan apa adanya tanpa buffering.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from urllib.parse import parse_qs

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request

from ..db import SessionLocal
from ..models_auth import User
from ..services import activity
from ..services.auth import bearer_from_header, decode_access_token

_ROUTES = [
    (re.compile(r"^/sessions$"), "create_session"),
    (re.compile(r"^/sessions/([^/]+)/plan$"), "run_analysis"),
    (re.compile(r"^/sessions/([^/]+)/start$"), "start_interview"),
    (re.compile(r"^/sessions/([^/]+)/finish$"), "finish"),
]
_CAPTURE_RESPONSE = {"create_session", "finish"}
_MAX_CAPTURE = 5 * 1024 * 1024


def _match(path: str):
    for rx, kind in _ROUTES:
        m = rx.match(path)
        if m:
            return kind, (m.group(1).strip() if m.groups() else None)
    return None, None


class ActivityTrackerMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") != "POST":
            return await self.app(scope, receive, send)

        path = scope.get("path", "").rstrip("/") or "/"
        kind, session_id = _match(path)
        if not kind:
            return await self.app(scope, receive, send)

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        payload = decode_access_token(bearer_from_header(headers.get("authorization")))
        if not payload:
            return await self.app(scope, receive, send)  # anonim -> alur lama 100% apa adanya

        # Buffer body hanya untuk POST /sessions (butuh file CV); body diputar ulang ke app lama
        body = b""
        app_receive = receive
        if kind == "create_session":
            chunks, more = [], True
            while more:
                msg = await receive()
                if msg["type"] != "http.request":
                    break
                chunks.append(msg.get("body", b""))
                more = msg.get("more_body", False)
            body = b"".join(chunks)
            replayed = False

            async def app_receive():  # noqa: F811
                nonlocal replayed
                if not replayed:
                    replayed = True
                    return {"type": "http.request", "body": body, "more_body": False}
                return await receive()

        status = {"code": 0}
        resp_chunks: list[bytes] = []
        resp_size = {"n": 0}

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                status["code"] = message["status"]
            elif message["type"] == "http.response.body" and kind in _CAPTURE_RESPONSE:
                chunk = message.get("body", b"")
                if resp_size["n"] + len(chunk) <= _MAX_CAPTURE:
                    resp_chunks.append(chunk)
                resp_size["n"] += len(chunk)
            await send(message)

        await self.app(scope, app_receive, send_wrapper)

        if not (200 <= status["code"] < 300):
            return
        try:
            response_json = None
            if kind in _CAPTURE_RESPONSE and resp_size["n"] <= _MAX_CAPTURE:
                try:
                    response_json = json.loads(b"".join(resp_chunks) or b"null")
                except ValueError:
                    response_json = None

            cv_file = None
            if kind == "create_session" and body:
                cv_file = await _extract_cv(scope, body)

            query = parse_qs(scope.get("query_string", b"").decode("latin-1"))
            refresh = (query.get("refresh", ["false"])[0].lower() in {"1", "true", "yes"})
            ip = scope.get("client")[0] if scope.get("client") else None

            await run_in_threadpool(
                _record, int(payload["sub"]), kind, session_id, response_json, cv_file, refresh, ip
            )
        except Exception as e:  # pencatatan tidak boleh mengganggu alur lama
            print(f"[activity] gagal mencatat aktivitas {kind}: {e}")


async def _extract_cv(scope, body: bytes):
    sent = False

    async def rcv():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    form = await Request(scope, rcv).form()
    try:
        cv = form.get("cv")
        if cv is None or isinstance(cv, str) or not getattr(cv, "filename", None):
            return None
        data = await cv.read()
        if not data:
            return None
        return {"filename": cv.filename, "content_type": cv.content_type or "application/pdf", "data": data}
    finally:
        await form.close()


def _record(user_id: int, kind: str, session_id: str | None, response_json, cv_file, refresh: bool, ip):
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if not user:
            return

        if kind == "create_session":
            if not isinstance(response_json, dict) or not response_json.get("id"):
                return
            sid = str(response_json["id"])
            activity.ensure_assessment(db, user.id, sid)
            activity.log_activity(db, user.id, "create_session",
                                  f"Skenario: {response_json.get('scenario', '-')}", session_id=sid, ip=ip)
            if cv_file:
                activity.save_user_cv(db, user, cv_file["filename"], cv_file["data"], sid,
                                      cv_file["content_type"])
            db.commit()
            return

        if not session_id:
            return
        owner = activity.session_owner_id(db, session_id)
        if owner is not None and owner != user.id:
            return  # sesi milik user lain -> jangan dicatat ke akun ini

        a = activity.ensure_assessment(db, user.id, session_id)

        if kind == "run_analysis":
            activity.log_activity(db, user.id, "run_analysis", f"Skenario: {a.scenario or '-'}",
                                  session_id=session_id, ip=ip)
        elif kind == "start_interview":
            activity.log_activity(db, user.id, "start_interview", f"Skenario: {a.scenario or '-'}",
                                  session_id=session_id, ip=ip)
        elif kind == "finish":
            if not isinstance(response_json, dict):
                db.commit()
                return
            was_completed = a.status == "completed"
            if was_completed and not refresh:
                db.commit()  # hanya membaca laporan tersimpan -> tidak ada perubahan nilai
                return
            score = response_json.get("overall_score")
            a.overall_score = float(score) if isinstance(score, (int, float)) else None
            a.details = response_json
            a.status = "completed"
            a.updated_at = datetime.utcnow()
            activity.log_activity(
                db, user.id, "update_assessment" if was_completed else "run_assessment",
                f"Skor: {score if score is not None else '-'}/100 · {a.scenario or '-'}",
                session_id=session_id, ip=ip,
            )
        db.commit()
    finally:
        db.close()
