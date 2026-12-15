from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from .config import settings

connect_args = (
    {"check_same_thread": False}
    if settings.database_url.startswith("sqlite")
    else {}
)

engine = create_engine(settings.database_url, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def ensure_schema() -> None:
    """Migrasi ringan aman untuk kolom baru pada DB SQLite yang sudah ada."""
    try:
        inspector = inspect(engine)
        if "interview_sessions" in inspector.get_table_names():
            cols = {c["name"] for c in inspector.get_columns("interview_sessions")}
            if "llm_provider" not in cols:
                with engine.begin() as conn:
                    conn.execute(
                        text(
                            "ALTER TABLE interview_sessions "
                            "ADD COLUMN llm_provider VARCHAR(20) DEFAULT 'auto'"
                        )
                    )
    except Exception as e:
        print(f"[db] ensure_schema dilewati: {e}")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
