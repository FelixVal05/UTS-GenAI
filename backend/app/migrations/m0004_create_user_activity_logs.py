"""Membuat tabel `user_activity_logs` (History Log, FK -> users.id)."""
from ..db import Base
from .. import models  # noqa: F401
from ..models_auth import UserActivityLog

VERSION = "0004"
DESCRIPTION = "create user_activity_logs table"


def upgrade(conn) -> None:
    Base.metadata.create_all(bind=conn, tables=[UserActivityLog.__table__], checkfirst=True)
