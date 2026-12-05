"""Create 14 core v2.0 tables and PostgreSQL indexes

Revision ID: 20261205_0001
Revises:
Create Date: 2026-12-05 00:00:00+00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "20261205_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

UUID_COL = postgresql.UUID(as_uuid=True)
NOW_DEFAULT = sa.text("now()")
TRUE_DEFAULT = sa.text("true")
FALSE_DEFAULT = sa.text("false")
EMPTY_JSONB = sa.text("'{}'::jsonb")


def _create_auth_and_project_tables() -> None:
    op.create_table(
        "users",
        sa.Column("id", UUID_COL, primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("display_name", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("global_role", sa.String(32), nullable=False, server_default="viewer"),
        sa.Column("sso_provider", sa.String(64), nullable=True),
        sa.Column("sso_subject", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=TRUE_DEFAULT),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW_DEFAULT
        ),
        sa.CheckConstraint("global_role IN ('admin', 'viewer')", name="ck_users_global_role_valid"),
    )
    op.create_index(
        "uq_users_sso_identity",
        "users",
        ["sso_provider", "sso_subject"],
        unique=True,
        postgresql_where=sa.text("sso_provider IS NOT NULL AND sso_subject IS NOT NULL"),
    )

    op.create_table(
        "auth_sessions",
        sa.Column("id", UUID_COL, primary_key=True),
        sa.Column(
            "user_id", UUID_COL, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("family_id", UUID_COL, nullable=False),
        sa.Column("refresh_token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW_DEFAULT
        ),
    )
    op.create_index("ix_auth_sessions_user_id", "auth_sessions", ["user_id"])
    op.create_index("ix_auth_sessions_family_id", "auth_sessions", ["family_id"])
    op.create_index("ix_auth_sessions_expires_at", "auth_sessions", ["expires_at"])

    op.create_table(
        "projects",
        sa.Column("id", UUID_COL, primary_key=True),
        sa.Column("app_id", sa.String(100), nullable=False, unique=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Shanghai"),
        sa.Column(
            "allowed_origins",
            postgresql.ARRAY(sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::text[]"),
        ),
        sa.Column("raw_retention_days", sa.Integer(), nullable=False, server_default="90"),
        sa.Column("diag_retention_days", sa.Integer(), nullable=False, server_default="14"),
        sa.Column("diag_daily_quota_mb", sa.Integer(), nullable=False, server_default="200"),
        sa.Column(
            "health_thresholds", postgresql.JSONB(), nullable=False, server_default=EMPTY_JSONB
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=TRUE_DEFAULT),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW_DEFAULT
        ),
    )

    op.create_table(
        "project_members",
        sa.Column(
            "project_id",
            UUID_COL,
            sa.ForeignKey("projects.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "user_id", UUID_COL, sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("role", sa.String(32), nullable=False, server_default="viewer"),
        sa.Column(
            "can_read_diagnostics", sa.Boolean(), nullable=False, server_default=FALSE_DEFAULT
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW_DEFAULT
        ),
        sa.CheckConstraint(
            "role IN ('owner', 'admin', 'viewer')", name="ck_project_members_role_valid"
        ),
    )

    op.create_table(
        "modules",
        sa.Column("id", UUID_COL, primary_key=True),
        sa.Column(
            "project_id", UUID_COL, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("module_key", sa.String(100), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=TRUE_DEFAULT),
        sa.UniqueConstraint("project_id", "module_key", name="uq_modules_project_key"),
    )

    op.create_table(
        "pages",
        sa.Column("id", UUID_COL, primary_key=True),
        sa.Column(
            "project_id", UUID_COL, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "module_id", UUID_COL, sa.ForeignKey("modules.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("page_route", sa.String(512), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("is_core", sa.Boolean(), nullable=False, server_default=FALSE_DEFAULT),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=TRUE_DEFAULT),
        sa.UniqueConstraint("project_id", "page_route", name="uq_pages_project_route"),
    )


def _create_telemetry_tables() -> None:
    op.create_table(
        "events",
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW_DEFAULT
        ),
        sa.Column("event_id", UUID_COL, nullable=False),
        sa.Column("project_id", UUID_COL, nullable=False),
        sa.Column("env", sa.String(32), nullable=False),
        sa.Column("release", sa.String(128), nullable=True),
        sa.Column("event", sa.String(32), nullable=False),
        sa.Column("page_route", sa.String(512), nullable=True),
        sa.Column("user_id", sa.String(255), nullable=True),
        sa.Column("device_id", sa.String(128), nullable=True),
        sa.Column("session_id", sa.String(128), nullable=True),
        sa.Column("page_view_id", sa.String(128), nullable=True),
        sa.Column("os", sa.String(64), nullable=True),
        sa.Column("browser", sa.String(64), nullable=True),
        sa.Column("viewport", sa.String(32), nullable=True),
        sa.Column("duration_ms", sa.Double(), nullable=True),
        sa.Column("visible_duration_ms", sa.Double(), nullable=True),
        sa.Column("vital_name", sa.String(32), nullable=True),
        sa.Column("vital_value", sa.Double(), nullable=True),
        sa.Column("api_method", sa.String(16), nullable=True),
        sa.Column("api_path", sa.String(512), nullable=True),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("api_success", sa.Boolean(), nullable=True),
        sa.Column("error_category", sa.String(32), nullable=True),
        sa.Column("error_group_id", sa.Text(), nullable=True),
        sa.Column("task_key", sa.String(128), nullable=True),
        sa.Column("task_instance_id", sa.String(128), nullable=True),
        sa.Column("task_status", sa.String(32), nullable=True),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default=EMPTY_JSONB),
        sa.PrimaryKeyConstraint("ts", "project_id", "event_id", name="pk_events"),
    )
    op.create_index(
        "ix_events_project_env_event_ts",
        "events",
        ["project_id", "env", "event", sa.text("ts DESC")],
    )
    op.create_index(
        "ix_events_project_env_error_group_ts",
        "events",
        ["project_id", "env", "error_group_id", sa.text("ts DESC")],
    )

    op.create_table(
        "error_diagnostics",
        sa.Column("ts", sa.DateTime(timezone=True), nullable=False),
        sa.Column("project_id", UUID_COL, nullable=False),
        sa.Column("env", sa.String(32), nullable=False),
        sa.Column("release", sa.String(128), nullable=True),
        sa.Column("event_id", UUID_COL, nullable=False),
        sa.Column("error_group_id", sa.Text(), nullable=True),
        sa.Column("message_raw", sa.Text(), nullable=True),
        sa.Column("stack_raw", sa.Text(), nullable=True),
        sa.Column("envelope", postgresql.JSONB(), nullable=False, server_default=EMPTY_JSONB),
        sa.PrimaryKeyConstraint("ts", "project_id", "event_id", name="pk_error_diagnostics"),
    )
    op.create_index(
        "ix_error_diagnostics_project_event", "error_diagnostics", ["project_id", "event_id"]
    )
    op.execute(
        "CREATE INDEX ix_error_diagnostics_message_trgm "
        "ON error_diagnostics USING gin (message_raw gin_trgm_ops)"
    )

    op.create_table(
        "error_groups",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column(
            "project_id", UUID_COL, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("env", sa.String(32), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("top_frame", sa.Text(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="open"),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("first_release", sa.String(128), nullable=True),
        sa.Column("last_release", sa.String(128), nullable=True),
        sa.Column("total_count", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("affected_users", sa.BigInteger(), nullable=False, server_default="0"),
        sa.CheckConstraint(
            "status IN ('open', 'resolved', 'ignored')", name="ck_error_groups_status"
        ),
    )
    op.create_index(
        "ix_error_groups_project_env_status_last_seen",
        "error_groups",
        ["project_id", "env", "status", sa.text("last_seen_at DESC")],
    )


def _create_artifact_and_governance_tables() -> None:
    op.create_table(
        "sourcemap_artifacts",
        sa.Column("id", UUID_COL, primary_key=True),
        sa.Column(
            "project_id", UUID_COL, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("release", sa.String(128), nullable=False),
        sa.Column("file_name", sa.String(512), nullable=False),
        sa.Column("storage_path", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("byte_size", sa.BigInteger(), nullable=False),
        sa.Column(
            "uploaded_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW_DEFAULT
        ),
        sa.UniqueConstraint(
            "project_id", "release", "file_name", name="uq_sourcemap_project_release_file"
        ),
    )

    op.create_table(
        "api_tokens",
        sa.Column("id", UUID_COL, primary_key=True),
        sa.Column(
            "project_id", UUID_COL, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("scope", sa.String(32), nullable=False),
        sa.Column("token_prefix", sa.String(24), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "scope IN ('sourcemap_upload', 'metrics_read')", name="ck_api_tokens_scope_valid"
        ),
    )

    op.create_table(
        "alert_rules",
        sa.Column("id", UUID_COL, primary_key=True),
        sa.Column(
            "project_id", UUID_COL, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("env", sa.String(32), nullable=False, server_default="prod"),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("rule_type", sa.String(32), nullable=False),
        sa.Column("threshold", sa.Double(), nullable=False),
        sa.Column("window_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("cooldown_minutes", sa.Integer(), nullable=False, server_default="30"),
        sa.Column("webhook_url", sa.Text(), nullable=False),
        sa.Column("webhook_kind", sa.String(32), nullable=False, server_default="generic"),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=TRUE_DEFAULT),
        sa.CheckConstraint(
            "rule_type IN ('pipeline_silent', 'error_rate', 'lcp_p75', 'api_fail_rate')",
            name="ck_alert_rules_type_valid",
        ),
        sa.CheckConstraint(
            "webhook_kind IN ('feishu', 'dingtalk', 'wecom', 'generic')",
            name="ck_alert_rules_webhook_kind_valid",
        ),
    )

    op.create_table(
        "alert_deliveries",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "rule_id", UUID_COL, sa.ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "triggered_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW_DEFAULT
        ),
        sa.Column("metric_value", sa.Double(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.CheckConstraint("status IN ('sent', 'failed')", name="ck_alert_deliveries_status_valid"),
    )
    op.create_index(
        "ix_alert_deliveries_rule_triggered",
        "alert_deliveries",
        ["rule_id", sa.text("triggered_at DESC")],
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column(
            "actor_user_id", UUID_COL, sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column(
            "project_id", UUID_COL, sa.ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("target_type", sa.String(64), nullable=False),
        sa.Column("target_id", sa.String(128), nullable=True),
        sa.Column("meta", postgresql.JSONB(), nullable=False, server_default=EMPTY_JSONB),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=NOW_DEFAULT
        ),
    )
    op.create_index(
        "ix_audit_logs_project_created", "audit_logs", ["project_id", sa.text("created_at DESC")]
    )
    op.create_index(
        "ix_audit_logs_actor_created", "audit_logs", ["actor_user_id", sa.text("created_at DESC")]
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS timescaledb")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    _create_auth_and_project_tables()
    _create_telemetry_tables()
    _create_artifact_and_governance_tables()


def downgrade() -> None:
    for table_name in (
        "audit_logs",
        "alert_deliveries",
        "alert_rules",
        "api_tokens",
        "sourcemap_artifacts",
        "error_groups",
        "error_diagnostics",
        "events",
        "pages",
        "modules",
        "project_members",
        "projects",
        "auth_sessions",
        "users",
    ):
        op.drop_table(table_name)
