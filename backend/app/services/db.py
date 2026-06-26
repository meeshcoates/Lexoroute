"""Async SQLAlchemy engine + per-request transaction helper.

Runtime engine uses:
  - NullPool (transaction-pooler-safe — Supavisor on port 6543)
  - statement_cache_size=0 (asyncpg prepared-statement cache disabled)
  - SET LOCAL ROLE + set_config() for per-transaction RLS identity

Startup: fail-closed guard checks that RLS/FORCE RLS/policies are live
before serving traffic.
"""

import json
import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncConnection,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.config import settings

log = logging.getLogger(__name__)

_engine = None
_session_factory: async_sessionmaker[AsyncSession] | None = None

_APP_TABLES = ["profiles", "stories", "daily_usage", "feedback", "comic_books", "story_stars"]


def _build_engine():
    global _engine, _session_factory
    if not settings.database_url:
        return
    _engine = create_async_engine(
        settings.database_url,
        poolclass=NullPool,
        connect_args={
            "statement_cache_size": 0,
            "prepared_statement_cache_size": 0,
        },
        echo=False,
    )
    _session_factory = async_sessionmaker(_engine, expire_on_commit=False)


def get_engine():
    return _engine


# ---------------------------------------------------------------------------
# Fail-closed startup guard
# ---------------------------------------------------------------------------

async def verify_db_security() -> None:
    """Refuse to start if any app table is missing RLS/FORCE RLS or policies.

    If Supabase is paused or bootstrap.sql was never run, this surfaces a
    clear error instead of silently serving data without row-level security.
    """
    if _engine is None:
        log.info("DATABASE_URL not set — DB security check skipped.")
        return

    async with _engine.connect() as conn:
        for table in _APP_TABLES:
            row = (await conn.execute(
                text(
                    "SELECT relrowsecurity, relforcerowsecurity "
                    "FROM pg_class WHERE relname = :t AND relkind = 'r'"
                ),
                {"t": table},
            )).mappings().first()

            if row is None:
                raise RuntimeError(
                    f"Table '{table}' not found — run: python -m app.scripts.provision\n"
                    "If using Supabase free tier, check that the project is not paused."
                )
            if not row["relrowsecurity"] or not row["relforcerowsecurity"]:
                raise RuntimeError(
                    f"RLS/FORCE RLS not enabled on '{table}'. "
                    "Run: python -m app.scripts.provision  (see backend/db/bootstrap.sql)"
                )

        # Check policies exist on stories (the most critical table).
        policy_count = (await conn.execute(
            text("SELECT count(*) FROM pg_policies WHERE tablename = 'stories'")
        )).scalar()
        if not policy_count:
            raise RuntimeError(
                "No RLS policies found on 'stories'. "
                "Run: python -m app.scripts.provision  (see backend/db/bootstrap.sql)"
            )

        daily_usage_quota_key = (await conn.execute(
            text(
                """
                SELECT count(*)
                FROM pg_constraint c
                WHERE c.conrelid = 'daily_usage'::regclass
                  AND c.contype IN ('p', 'u')
                  AND c.conkey = ARRAY[
                      (SELECT attnum FROM pg_attribute
                       WHERE attrelid = 'daily_usage'::regclass AND attname = 'owner_id'),
                      (SELECT attnum FROM pg_attribute
                       WHERE attrelid = 'daily_usage'::regclass AND attname = 'day'),
                      (SELECT attnum FROM pg_attribute
                       WHERE attrelid = 'daily_usage'::regclass AND attname = 'kind')
                  ]::smallint[]
                """
            )
        )).scalar()
        if not daily_usage_quota_key:
            raise RuntimeError(
                "daily_usage is missing a unique constraint on (owner_id, day, kind). "
                "Run: python -m app.scripts.provision  (see backend/db/bootstrap.sql)"
            )

        # Check Supabase built-in roles have no grants on app tables.
        for table in _APP_TABLES:
            result = (await conn.execute(
                text(
                    "SELECT grantee FROM information_schema.role_table_grants "
                    "WHERE table_name = :t AND grantee IN ('anon', 'authenticated') "
                    "LIMIT 1"
                ),
                {"t": table},
            )).first()
            if result:
                raise RuntimeError(
                    f"Supabase role '{result[0]}' has grants on '{table}'. "
                    "Run bootstrap.sql to revoke PostgREST access."
                )

    log.info("DB security check passed (RLS + FORCE RLS + policies verified).")


# ---------------------------------------------------------------------------
# Per-request authenticated session
# ---------------------------------------------------------------------------

@asynccontextmanager
async def authenticated_session(
    user_id: str,
    claims_json_str: str,
) -> AsyncGenerator[AsyncSession, None]:
    """Yield a session with the transaction-scoped RLS identity set.

    Runs SET LOCAL ROLE app_authenticated and injects the JWT claims so
    auth.uid() resolves correctly for every RLS policy in the transaction.
    """
    if _session_factory is None:
        raise RuntimeError("DB not initialised — DATABASE_URL not set")
    async with _session_factory() as session:
        async with session.begin():
            await session.execute(text("SET LOCAL ROLE app_authenticated"))
            await session.execute(
                text("SELECT set_config('request.jwt.claims', :claims, true)"),
                {"claims": claims_json_str},
            )
            await session.execute(
                text("SELECT set_config('request.jwt.claim.sub', :sub, true)"),
                {"sub": user_id},
            )
            yield session
            # Transaction commits on context exit; SET LOCAL expires at commit.


@asynccontextmanager
async def public_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a session as app_public (anonymous gallery reads)."""
    if _session_factory is None:
        raise RuntimeError("DB not initialised — DATABASE_URL not set")
    async with _session_factory() as session:
        async with session.begin():
            await session.execute(text("SET LOCAL ROLE app_public"))
            yield session


@asynccontextmanager
async def raw_connection() -> AsyncGenerator[AsyncConnection, None]:
    """Direct connection without role switching — internal/admin use only."""
    if _engine is None:
        raise RuntimeError("DB not initialised")
    async with _engine.connect() as conn:
        yield conn


# ---------------------------------------------------------------------------
# Shared daily cap helper
# ---------------------------------------------------------------------------

async def reserve_daily_cap(
    session,
    owner_id,
    limit: int,
    *,
    kind: str = "story",
) -> None:
    """Atomically increment (owner_id, day, kind) usage and raise 429 if at limit.

    *kind* separates story-generation quota from TTS quota — both are part of
    the free tier's daily allowance but tracked independently so they can have
    different limits.  The same atomic upsert pattern is used for both.
    """
    from fastapi import HTTPException, status

    result = await session.execute(
        text(
            "INSERT INTO daily_usage(owner_id, day, kind, used) "
            "VALUES(:u, current_date, :kind, 1) "
            "ON CONFLICT (owner_id, day, kind) DO UPDATE "
            "SET used = daily_usage.used + 1 "
            "WHERE daily_usage.used < :limit "
            "RETURNING used"
        ),
        {"u": str(owner_id), "kind": kind, "limit": limit},
    )
    if result.fetchone() is None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Daily {kind} limit ({limit}) reached. Try again tomorrow.",
        )
