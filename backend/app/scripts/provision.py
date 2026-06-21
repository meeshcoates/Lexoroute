"""Provision the Supabase database.

Run ONCE before first app boot, as the migration role (owner):

    python -m app.scripts.provision

Steps (in order — bootstrap.sql must run AFTER create_all):
  1. create_all() — creates tables if they don't exist (SQLAlchemy ORM).
  2. bootstrap.sql — applies custom roles, GRANT/REVOKE, RLS policies,
     triggers, and indexes.

Uses MIGRATION_DATABASE_URL (session-mode, not the transaction pooler)
so DDL is safe. Never run as app_login.
"""

import asyncio
import logging
from pathlib import Path

from sqlalchemy.ext.asyncio import create_async_engine

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

BOOTSTRAP_SQL = Path(__file__).resolve().parents[2] / "db" / "bootstrap.sql"


async def provision() -> None:
    from app.config import settings

    if not settings.migration_database_url:
        raise SystemExit("MIGRATION_DATABASE_URL is not set — cannot provision.")

    url = settings.migration_database_url
    # Session-mode URL: no NullPool, no statement_cache tweaks needed for DDL.
    engine = create_async_engine(url, echo=False)

    log.info("Step 1: create_all() …")
    from app.models.db_models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    log.info("Tables created (or already exist).")

    log.info("Step 2: bootstrap.sql …")
    sql = BOOTSTRAP_SQL.read_text(encoding="utf-8")
    # asyncpg's Connection.execute() natively handles multi-statement scripts.
    # SQLAlchemy's asyncpg dialect would try to prepare the whole script as one
    # prepared statement, which fails with "cannot insert multiple commands".
    # Bypass by extracting the raw asyncpg connection.
    raw_url = settings.migration_database_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    import asyncpg as _asyncpg
    raw_conn = await _asyncpg.connect(raw_url)
    try:
        await raw_conn.execute(sql)
    finally:
        await raw_conn.close()
    log.info("Bootstrap SQL applied.")

    await engine.dispose()
    log.info("Provisioning complete.")


if __name__ == "__main__":
    asyncio.run(provision())
