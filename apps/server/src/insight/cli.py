from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from sqlalchemy import func, select

from insight.core.config import Settings, get_settings
from insight.core.db import (
    create_engine_from_settings,
    create_session_factory,
    run_migrations_with_advisory_lock,
)
from insight.main import create_app
from insight.models.auth import User
from insight.modules.auth.service import bootstrap_first_admin


async def _run_create_admin(
    *,
    email: str,
    password: str,
    display_name: str,
    if_empty: bool,
    settings: Settings,
) -> int:
    engine = create_engine_from_settings(settings)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            if if_empty:
                count = (await session.execute(select(func.count(User.id)))).scalar_one()
                if count > 0:
                    print("Users already exist; skipping create-admin (--if-empty).")
                    return 0
            admin = await bootstrap_first_admin(
                session,
                email=email,
                password=password,
                display_name=display_name,
            )
            print(f"Created initial platform admin: {admin.email} ({admin.id})")
            return 0
    finally:
        await engine.dispose()


def _cmd_create_admin(args: argparse.Namespace) -> int:
    email = args.email or os.environ.get("INSIGHT_ADMIN_EMAIL")
    password = args.password or os.environ.get("INSIGHT_ADMIN_PASSWORD")
    display_name = (
        args.display_name or os.environ.get("INSIGHT_ADMIN_DISPLAY_NAME") or "Platform Admin"
    )
    if not email or not password:
        print(
            "Error: --email and --password (or INSIGHT_ADMIN_EMAIL/INSIGHT_ADMIN_PASSWORD) "
            "are required.",
            file=sys.stderr,
        )
        return 2
    try:
        return asyncio.run(
            _run_create_admin(
                email=email,
                password=password,
                display_name=display_name,
                if_empty=bool(args.if_empty),
                settings=get_settings(),
            )
        )
    except (RuntimeError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


def _cmd_migrate(args: argparse.Namespace) -> int:
    run_migrations_with_advisory_lock(get_settings(), revision=args.revision)
    print(f"Database migrated to {args.revision} under PostgreSQL session advisory lock.")
    return 0


def _cmd_export_openapi(args: argparse.Namespace) -> int:
    application = create_app(
        Settings(
            auth_secret_key="openapi-export-placeholder-secret-key-32-chars",
            static_dir=None,
        )
    )
    schema_json = json.dumps(application.openapi(), ensure_ascii=False, indent=2) + "\n"
    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(schema_json, encoding="utf-8")
    else:
        sys.stdout.write(schema_json)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m insight.cli",
        description="Frontend Insight v2.0 administration CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    admin_parser = sub.add_parser(
        "create-admin", help="Bootstrap initial platform admin on empty DB"
    )
    admin_parser.add_argument("--email", help="Admin email address")
    admin_parser.add_argument("--password", help="Admin password (min 12 chars)")
    admin_parser.add_argument("--display-name", help="Admin display name")
    admin_parser.add_argument(
        "--if-empty",
        action="store_true",
        help="Exit 0 without error if at least one user already exists",
    )
    admin_parser.set_defaults(func=_cmd_create_admin)

    migrate_parser = sub.add_parser(
        "migrate",
        help="Run Alembic upgrade serialized with PostgreSQL session advisory lock",
    )
    migrate_parser.add_argument("--revision", default="head", help="Target Alembic revision")
    migrate_parser.set_defaults(func=_cmd_migrate)

    openapi_parser = sub.add_parser("export-openapi", help="Export OpenAPI 3.1 JSON schema")
    openapi_parser.add_argument("--output", help="Optional destination path (defaults to stdout)")
    openapi_parser.set_defaults(func=_cmd_export_openapi)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
