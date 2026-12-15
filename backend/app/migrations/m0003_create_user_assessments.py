"""Membuat tabel `user_assessments` (hasil penilaian per sesi, FK -> users.id)."""
from ..db import Base
from .. import models  # noqa: F401
from ..models_auth import UserAssessment

VERSION = "0003"
DESCRIPTION = "create user_assessments table"


def upgrade(conn) -> None:
    Base.metadata.create_all(bind=conn, tables=[UserAssessment.__table__], checkfirst=True)
