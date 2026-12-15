import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .db import Base, engine, ensure_schema
from .routers import sessions, interview
from .services import llm, semantic

Base.metadata.create_all(bind=engine)
ensure_schema()

# --- [Additive] Auth Google + Admin read-only: migration tabel baru, router & middleware baru ---
from .migrations import run_migrations
from .routers import auth as auth_router, admin as admin_router
from .middleware.activity_tracker import ActivityTrackerMiddleware

run_migrations()

app = FastAPI(title="Simulacra API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_origin,
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def _prewarm():
    # Muat model fastembed di background supaya server langsung siap menerima request
    threading.Thread(target=semantic.warmup, daemon=True).start()


app.include_router(sessions.router)
app.include_router(interview.router)

# --- [Additive] grup route baru, tidak bentrok dengan route lama ---
app.include_router(auth_router.router)
app.include_router(admin_router.router)
# Pencatat History Log otomatis (hanya mengamati; request tanpa token diteruskan apa adanya)
app.add_middleware(ActivityTrackerMiddleware)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "qdrant": semantic.qdrant_status(),
        "llm_providers": llm.available_providers(),
    }
