"""Tes integrasi fitur Auth Google + Admin read-only + History Log otomatis.

Jalankan dari folder backend:   venv\\Scripts\\python.exe tests\\test_auth_admin.py
(kompatibel juga dengan pytest).  Memakai DB SQLite sementara; Google & LLM di-mock.
"""
import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="simulacra_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_TMP, 'test.db').as_posix()}"
os.environ["CV_STORAGE_DIR"] = str(Path(_TMP, "cvs"))
os.environ["ADMIN_EMAILS"] = "admin@petra.ac.id"
os.environ["GOOGLE_CLIENT_ID"] = "test-client-id"
os.environ["AUTH_SECRET_KEY"] = "test-secret"
os.environ["ALLOW_EMAIL_SUBDOMAINS"] = "false"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Kode lama (github_tool.py) memakai `tomllib` (Python 3.11+). Shim khusus tes untuk venv 3.10.
if sys.version_info < (3, 11):
    import tomli
    sys.modules.setdefault("tomllib", tomli)

import fitz  # noqa: E402  (pymupdf, sudah ada di requirements)
from fastapi.testclient import TestClient  # noqa: E402

from app import main  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Turn  # noqa: E402
from app.routers import auth as auth_router, interview as interview_router  # noqa: E402
from app.services.auth import GoogleIdentity, is_allowed_email  # noqa: E402

client = TestClient(main.app)


def _fake_verify(*, credential=None, access_token=None):
    email = credential or access_token
    return GoogleIdentity(sub="g-" + email, email=email, name=email.split("@")[0].title(), picture=None)


auth_router.verify_google_token = _fake_verify
interview_router.planner.build_plan = lambda s: {"candidate_summary": "ok"}
interview_router.evaluator.evaluate = lambda s, d: {"overall_score": 81, "scores": {"relevansi": 8},
                                                    "strengths": ["a"], "weaknesses": ["b"],
                                                    "per_answer": [], "recommendations": ["c"]}


def _pdf_bytes() -> bytes:
    doc = fitz.open()
    doc.new_page().insert_text((72, 72), "Budi Santoso - Python Developer, FastAPI, React")
    data = doc.tobytes()
    doc.close()
    return data


def _login(email):
    return client.post("/api/auth/google", json={"credential": email})


def _h(token):
    return {"Authorization": f"Bearer {token}"}


def test_domain_validation():
    assert is_allowed_email("a@petra.ac.id")
    assert is_allowed_email("A@PETRA.AC.ID")
    assert not is_allowed_email("a@gmail.com")
    assert not is_allowed_email("a@john.petra.ac.id")  # subdomain off by default
    assert not is_allowed_email("a@petra.ac.id.evil.com")
    assert not is_allowed_email("a@notpetra.ac.id")


def test_login_rejects_non_petra_with_403():
    r = _login("someone@gmail.com")
    assert r.status_code == 403, r.text
    assert r.json()["detail"]["code"] == "domain_not_allowed"


def test_login_roles_and_redirect():
    r = _login("budi@petra.ac.id")
    assert r.status_code == 200, r.text
    assert r.json()["user"]["role"] == "user" and r.json()["redirect_to"] == "/"
    r = _login("admin@petra.ac.id")
    assert r.json()["user"]["role"] == "admin" and r.json()["redirect_to"] == "/admin"


def test_admin_guard():
    user_tok = _login("budi@petra.ac.id").json()["access_token"]
    assert client.get("/api/admin/users").status_code == 401
    assert client.get("/api/admin/users", headers=_h("garbage")).status_code == 401
    assert client.get("/api/admin/users", headers=_h(user_tok)).status_code == 403


def test_admin_is_read_only():
    admin_tok = _login("admin@petra.ac.id").json()["access_token"]
    for method in ("post", "put", "patch", "delete"):
        r = getattr(client, method)("/api/admin/users/1", headers=_h(admin_tok))
        assert r.status_code == 405, (method, r.status_code)


def test_old_endpoints_unchanged_without_token():
    r = client.post("/sessions", data={"scenario": "Anon"}, files={"cv": ("cv.pdf", _pdf_bytes(), "application/pdf")})
    assert r.status_code == 200 and r.json()["cv_chars"] > 0
    assert client.get("/sessions").status_code == 200
    # Validasi lama tetap jalan
    r = client.post("/sessions", data={"scenario": "x", "persona": "aneh"})
    assert r.status_code == 400


def test_full_user_flow_is_logged_and_visible_to_admin():
    user = _login("budi@petra.ac.id").json()
    tok, uid = user["access_token"], user["user"]["id"]
    pdf = _pdf_bytes()

    r = client.post("/sessions", headers=_h(tok), data={"scenario": "Backend Engineer"},
                    files={"cv": ("CV_Budi.pdf", pdf, "application/pdf")})
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    assert r.json()["cv_chars"] > 0  # response lama identik

    assert client.post(f"/sessions/{sid}/plan", headers=_h(tok)).status_code == 200
    with SessionLocal() as db:
        db.add(Turn(session_id=sid, role="ai", text="Pertanyaan 1"))
        db.add(Turn(session_id=sid, role="user", text="Jawaban saya"))
        db.commit()
    r = client.post(f"/sessions/{sid}/finish", headers=_h(tok))
    assert r.status_code == 200 and r.json()["overall_score"] == 81
    client.post(f"/sessions/{sid}/finish", headers=_h(tok))               # baca ulang -> tidak dicatat
    client.post(f"/sessions/{sid}/finish?refresh=true", headers=_h(tok))  # hitung ulang -> update

    admin_tok = _login("admin@petra.ac.id").json()["access_token"]
    data = client.get("/api/admin/users", headers=_h(admin_tok)).json()
    row = next(u for u in data["users"] if u["id"] == uid)
    assert row["cv"]["status"] == "uploaded"
    assert row["assessment"]["status"] == "completed"
    assert row["assessment"]["latest_completed"]["overall_score"] == 81
    assert row["last_activity"]["activity_type"] == "update_assessment"
    assert data["stats"]["users_with_cv"] >= 1 and data["stats"]["users_with_assessment"] >= 1

    f = client.get("/api/admin/users", params={"q": "budi", "cv_status": "uploaded"}, headers=_h(admin_tok)).json()
    assert [u["id"] for u in f["users"]] == [uid]

    d = client.get(f"/api/admin/users/{uid}", headers=_h(admin_tok)).json()
    types = [l["activity_type"] for l in d["activity_logs"]]
    assert types.count("run_assessment") == 1 and types.count("update_assessment") == 1
    for t in ("login", "create_session", "upload_cv", "run_analysis"):
        assert t in types, (t, types)
    assert d["latest_assessment"]["report"]["overall_score"] == 81
    assert d["cv"]["filename"] == "CV_Budi.pdf"

    pdf_resp = client.get(d["cv_preview_url"], headers=_h(admin_tok))
    assert pdf_resp.status_code == 200 and pdf_resp.content == pdf
    assert "inline" in pdf_resp.headers["content-disposition"]
    dl = client.get(d["cv"]["download_url"], headers=_h(admin_tok))
    assert "attachment" in dl.headers["content-disposition"]
    user_tok = _login("budi@petra.ac.id").json()["access_token"]
    assert client.get(d["cv_preview_url"], headers=_h(user_tok)).status_code == 403

    # Upload kedua -> "Update CV", file identik tidak diduplikasi di disk
    client.post("/sessions", headers=_h(tok), data={"scenario": "Data Engineer"},
                files={"cv": ("CV_Budi.pdf", pdf, "application/pdf")})
    d2 = client.get(f"/api/admin/users/{uid}", headers=_h(admin_tok)).json()
    assert d2["activity_logs"][0]["activity_type"] in {"update_cv", "create_session"}
    assert len(d2["cv_history"]) == 2
    assert len(list(Path(os.environ["CV_STORAGE_DIR"], str(uid)).glob("*.pdf"))) == 1


def test_me_and_migrations_idempotent():
    tok = _login("budi@petra.ac.id").json()["access_token"]
    assert client.get("/api/auth/me", headers=_h(tok)).json()["email"] == "budi@petra.ac.id"
    from app.migrations import run_migrations
    assert run_migrations() == []  # sudah diterapkan semua


if __name__ == "__main__":
    tests = [(n, f) for n, f in list(globals().items()) if n.startswith("test_") and callable(f)]
    failed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"PASS  {name}")
        except Exception as e:  # noqa: BLE001
            failed += 1
            import traceback
            traceback.print_exc()
            print(f"FAIL  {name}: {e!r}")
    print(f"\n{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
