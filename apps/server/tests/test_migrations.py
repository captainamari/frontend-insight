from __future__ import annotations

import threading
import time

import psycopg
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from insight.core.config import Settings
from insight.core.db import MIGRATION_ADVISORY_LOCK_KEY, run_migrations_with_advisory_lock

EXPECTED_CORE_TABLES = {
    "users",
    "auth_sessions",
    "projects",
    "project_members",
    "modules",
    "pages",
    "events",
    "error_diagnostics",
    "error_groups",
    "sourcemap_artifacts",
    "api_tokens",
    "alert_rules",
    "alert_deliveries",
    "audit_logs",
}


@pytest.mark.asyncio
async def test_schema_contains_all_14_tables_hypertables_and_caggs(
    db_engine: AsyncEngine,
) -> None:
    async with db_engine.connect() as conn:
        tables_res = await conn.execute(
            text(
                "SELECT table_name FROM information_schema.tables "
                "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
            )
        )
        tables = {row[0] for row in tables_res.all()}
        assert EXPECTED_CORE_TABLES.issubset(tables)

        hypertables_res = await conn.execute(
            text(
                "SELECT hypertable_name, compression_enabled "
                "FROM timescaledb_information.hypertables "
                "WHERE hypertable_schema = 'public'"
            )
        )
        hypertables = {row[0]: bool(row[1]) for row in hypertables_res.all()}
        assert hypertables.get("events") is True
        assert hypertables.get("error_diagnostics") is True

        caggs_res = await conn.execute(
            text(
                "SELECT view_name FROM timescaledb_information.continuous_aggregates "
                "WHERE view_schema = 'public'"
            )
        )
        caggs = {row[0] for row in caggs_res.all()}
        assert {"metrics_hourly", "metrics_daily"}.issubset(caggs)

        jobs_res = await conn.execute(
            text(
                "SELECT proc_name, hypertable_name "
                "FROM timescaledb_information.jobs "
                "WHERE proc_name IN ("
                "'policy_compression', 'policy_retention', 'policy_refresh_continuous_aggregate'"
                ")"
            )
        )
        jobs = list(jobs_res.all())
        proc_names = {row[0] for row in jobs}
        assert "policy_compression" in proc_names
        assert "policy_retention" in proc_names
        assert "policy_refresh_continuous_aggregate" in proc_names


def test_advisory_lock_migration_is_idempotent_and_serializes(
    test_settings: Settings,
) -> None:
    # Repeat run must succeed cleanly as a no-op.
    run_migrations_with_advisory_lock(test_settings, revision="head")

    # Verify PostgreSQL session advisory lock blocks concurrent migrator until released.
    acquired = threading.Event()
    finished = threading.Event()
    errors: list[BaseException] = []

    def _run_second_migrator() -> None:
        try:
            acquired.wait(timeout=5)
            run_migrations_with_advisory_lock(test_settings, revision="head")
        except BaseException as exc:  # pragma: no cover
            errors.append(exc)
        finally:
            finished.set()

    with psycopg.connect(test_settings.sync_database_url, autocommit=True) as holder:
        holder.execute("SELECT pg_advisory_lock(%s)", (MIGRATION_ADVISORY_LOCK_KEY,))
        worker = threading.Thread(target=_run_second_migrator)
        worker.start()
        acquired.set()
        time.sleep(0.25)
        assert not finished.is_set(), "Second migrator must wait while advisory lock is held"
        holder.execute("SELECT pg_advisory_unlock(%s)", (MIGRATION_ADVISORY_LOCK_KEY,))
        worker.join(timeout=10)

    assert finished.is_set()
    assert errors == []
