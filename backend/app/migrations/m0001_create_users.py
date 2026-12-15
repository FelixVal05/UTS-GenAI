"""Membuat tabel `users` (akun Google @petra.ac.id + role)."""
from ..db import Base
from .. import models  # noqa: F401  (pastikan tabel lama terdaftar untuk FK)
from ..models_auth import User

VERSION = "0001"
DESCRIPTION = "create users table (google_id, avatar_url, role)"


def upgrade(conn) -> None:
    Base.metadata.create_all(bind=conn, tables=[User.__table__], checkfirst=True)
