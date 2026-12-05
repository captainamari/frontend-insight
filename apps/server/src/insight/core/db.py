from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from insight.core.config import Settings, get_settings

MIGRATION_ADVISORY_LOCK_KEY = 724910384712093847


def create_engine_from_settings(settings: Settings | None = None) -> AsyncEngine:
    cfg = settings or get_settings()
    return create_async_engine(
        cfg.database_url,
        pool_size=cfg.db_pool_size,
        max_overflow=cfg.db_max_overflow,
        pool_pre_ping=True,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )


async def check_database_connection(engine: AsyncEngine) -> bool:
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def _resolve_alembic_config(settings: Settings) -> Config:
    server_root = Path(__file__).resolve().parents[3]
    ini_path = server_root / "alembic.ini"
    script_dir = server_root / "alembic"
    if not ini_path.exists():
        cwd_ini = Path.cwd() / "alembic.ini"
        if cwd_ini.exists():
            ini_path = cwd_ini
            script_dir = Path.cwd() / "alembic"
    alembic_cfg = Config(str(ini_path))
    alembic_cfg.set_main_option("script_location", str(script_dir))
    alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)
    return alembic_cfg


def run_migrations_with_advisory_lock(
    settings: Settings | None = None,
    revision: str = "head",
) -> None:
    """Acquire a PostgreSQL Session Advisory Lock and execute Alembic upgrade."""
    cfg = settings or get_settings()
    alembic_cfg = _resolve_alembic_config(cfg)
    with psycopg.connect(cfg.sync_database_url, autocommit=True) as lock_conn:
        lock_conn.execute(
            "SELECT pg_advisory_lock(%s)",
            (MIGRATION_ADVISORY_LOCK_KEY,),
        )
        try:
            command.upgrade(alembic_cfg, revision)
        finally:
            lock_conn.execute(
                "SELECT pg_advisory_unlock(%s)",
                (MIGRATION_ADVISORY_LOCK_KEY,),
            )


async def session_scope(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    async with session_factory() as session:
        yield session
