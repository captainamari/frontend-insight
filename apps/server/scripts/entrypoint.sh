#!/usr/bin/env sh
set -eu

# Run Alembic migrations serialized under a PostgreSQL Session Advisory Lock.
python -m insight.cli migrate

exec uvicorn insight.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}" \
  --workers 1 \
  --proxy-headers \
  --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}"
