"""Membuat tabel `user_cvs` (file CV PDF milik user, FK -> users.id)."""
from ..db import Base
from .. import models  # noqa: F401
from ..models_auth import UserCV

VERSION = "0002"
DESCRIPTION = "create user_cvs table"


def upgrade(conn) -> None:
    Base.metadata.create_all(bind=conn, tables=[UserCV.__table__], checkfirst=True)
