"""Migration runner ringan (tanpa Alembic) untuk tabel tambahan Auth/Admin.

Setiap file `mXXXX_*.py` di folder ini berisi `VERSION`, `DESCRIPTION`, dan `upgrade(conn)`.
Versi yang sudah dijalankan dicatat di tabel `schema_migrations`, sehingga tiap
migration hanya dijalankan sekali. Migration hanya MENAMBAH tabel baru — tidak
pernah mengubah / menghapus tabel lama.
"""
import importlib
import pkgutil
from datetime import datetime

from sqlalchemy import Column, DateTime, MetaData, String, Table, select

from ..db import engine

_meta = MetaData()
schema_migrations = Table(
    "schema_migrations",
    _meta,
    Column("version", String(64), primary_key=True),
    Column("description", String(255)),
    Column("applied_at", DateTime, default=datetime.utcnow),
)


def _discover():
    mods = []
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("m") and info.name[1:5].isdigit():
            mods.append(importlib.import_module(f"{__name__}.{info.name}"))
    return sorted(mods, key=lambda m: m.VERSION)


def run_migrations(bind=None) -> list[str]:
    """Jalankan migration yang belum pernah diterapkan. Mengembalikan daftar versi baru."""
    bind = bind or engine
    applied_now: list[str] = []
    _meta.create_all(bind=bind, tables=[schema_migrations])
    with bind.begin() as conn:
        done = {r[0] for r in conn.execute(select(schema_migrations.c.version))}
    for mod in _discover():
        if mod.VERSION in done:
            continue
        with bind.begin() as conn:
            mod.upgrade(conn)
            conn.execute(
                schema_migrations.insert().values(
                    version=mod.VERSION, description=mod.DESCRIPTION, applied_at=datetime.utcnow()
                )
            )
        applied_now.append(mod.VERSION)
        print(f"[migrations] applied {mod.VERSION}: {mod.DESCRIPTION}")
    return applied_now
