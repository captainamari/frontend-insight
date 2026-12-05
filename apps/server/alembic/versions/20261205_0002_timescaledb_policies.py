"""Configure TimescaleDB hypertables, compression/TTL policies, and continuous aggregates

Revision ID: 20261205_0002
Revises: 20261205_0001
Create Date: 2026-12-05 00:01:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "20261205_0002"
down_revision: str | None = "20261205_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CAGG_METRICS_SELECT = """
    project_id,
    env,
    COALESCE(page_route, '') AS page_route,
    COUNT(*) FILTER (WHERE event = 'page_view') AS pv_count,
    COUNT(*) FILTER (WHERE event = 'page_leave') AS leave_count,
    COALESCE(SUM(visible_duration_ms) FILTER (WHERE event = 'page_leave'), 0)
        AS visible_duration_sum_ms,
    COUNT(*) FILTER (
        WHERE event = 'error'
          AND error_category IN ('js', 'promise', 'vue', 'react', 'other')
    ) AS js_error_count,
    COUNT(*) FILTER (
        WHERE event = 'error' AND error_category = 'resource'
    ) AS resource_error_count,
    COUNT(*) FILTER (WHERE event = 'api') AS api_total_count,
    COUNT(*) FILTER (WHERE event = 'api' AND api_success IS FALSE) AS api_error_count,
    COALESCE(SUM(duration_ms) FILTER (WHERE event = 'api'), 0) AS api_duration_sum_ms,
    COUNT(*) FILTER (WHERE event = 'performance') AS perf_count
FROM events
GROUP BY 1, 2, 3, 4
WITH NO DATA
"""


def upgrade() -> None:
    op.execute(
        "SELECT create_hypertable("
        "'events', by_range('ts', INTERVAL '1 day'), if_not_exists => TRUE)"
    )
    op.execute(
        "ALTER TABLE events SET ("
        "timescaledb.compress, "
        "timescaledb.compress_segmentby = 'project_id, env', "
        "timescaledb.compress_orderby = 'ts DESC')"
    )
    op.execute("SELECT add_compression_policy('events', INTERVAL '7 days', if_not_exists => TRUE)")
    op.execute("SELECT add_retention_policy('events', INTERVAL '90 days', if_not_exists => TRUE)")

    op.execute(
        "SELECT create_hypertable("
        "'error_diagnostics', by_range('ts', INTERVAL '1 day'), if_not_exists => TRUE)"
    )
    op.execute(
        "ALTER TABLE error_diagnostics SET ("
        "timescaledb.compress, "
        "timescaledb.compress_segmentby = 'project_id, env', "
        "timescaledb.compress_orderby = 'ts DESC')"
    )
    op.execute(
        "SELECT add_compression_policy("
        "'error_diagnostics', INTERVAL '3 days', if_not_exists => TRUE)"
    )
    op.execute(
        "SELECT add_retention_policy("
        "'error_diagnostics', INTERVAL '14 days', if_not_exists => TRUE)"
    )

    with op.get_context().autocommit_block():
        op.execute(
            "CREATE MATERIALIZED VIEW IF NOT EXISTS metrics_hourly "
            "WITH (timescaledb.continuous) AS "
            "SELECT time_bucket('1 hour', ts) AS bucket, " + _CAGG_METRICS_SELECT
        )
        op.execute(
            "SELECT add_continuous_aggregate_policy("
            "'metrics_hourly', "
            "start_offset => INTERVAL '3 hours', "
            "end_offset => INTERVAL '1 minute', "
            "schedule_interval => INTERVAL '1 minute', "
            "if_not_exists => TRUE)"
        )
        op.execute(
            "SELECT add_retention_policy("
            "'metrics_hourly', INTERVAL '400 days', if_not_exists => TRUE)"
        )

        op.execute(
            "CREATE MATERIALIZED VIEW IF NOT EXISTS metrics_daily "
            "WITH (timescaledb.continuous) AS "
            "SELECT time_bucket('1 day', ts) AS bucket, " + _CAGG_METRICS_SELECT
        )
        op.execute(
            "SELECT add_continuous_aggregate_policy("
            "'metrics_daily', "
            "start_offset => INTERVAL '3 days', "
            "end_offset => INTERVAL '1 hour', "
            "schedule_interval => INTERVAL '1 hour', "
            "if_not_exists => TRUE)"
        )
        op.execute(
            "SELECT add_retention_policy("
            "'metrics_daily', INTERVAL '400 days', if_not_exists => TRUE)"
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("DROP MATERIALIZED VIEW IF EXISTS metrics_daily CASCADE")
        op.execute("DROP MATERIALIZED VIEW IF EXISTS metrics_hourly CASCADE")
    op.execute("SELECT remove_retention_policy('error_diagnostics', if_exists => TRUE)")
    op.execute("SELECT remove_compression_policy('error_diagnostics', if_exists => TRUE)")
    op.execute("SELECT remove_retention_policy('events', if_exists => TRUE)")
    op.execute("SELECT remove_compression_policy('events', if_exists => TRUE)")
