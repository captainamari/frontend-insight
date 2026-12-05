# Stage 1: Build Vue 3 static bundle (Node.js never enters the runtime image)
FROM node:22-slim AS web-builder
WORKDIR /build

RUN corepack enable && corepack prepare pnpm@10.12.1 --activate

COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/web/package.json apps/web/package.json
COPY packages/contract/package.json packages/contract/package.json
COPY packages/sdk/package.json packages/sdk/package.json
COPY e2e/package.json e2e/package.json

RUN pnpm install --frozen-lockfile --filter @frontend-insight/web...

COPY apps/web apps/web
COPY packages packages

RUN pnpm --filter @frontend-insight/web build

# Stage 2: Build Python production virtualenv (Debian glibc, zero dev dependencies)
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim AS py-builder
WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

COPY apps/server/pyproject.toml apps/server/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY apps/server/src ./src
COPY apps/server/alembic ./alembic
COPY apps/server/alembic.ini ./alembic.ini
COPY apps/server/scripts ./scripts

RUN uv sync --frozen --no-dev --no-editable

# Stage 3: Minimal Debian slim runtime (non-root, FastAPI serves API + static SPA)
FROM python:3.12-slim AS runtime
WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    STATIC_DIR="/app/static" \
    PORT="8000"

RUN groupadd --gid 10001 insight \
    && useradd --uid 10001 --gid 10001 --create-home --shell /usr/sbin/nologin insight \
    && mkdir -p /data/sourcemaps \
    && chown -R insight:insight /app /data

COPY --from=py-builder --chown=insight:insight /app/.venv /app/.venv
COPY --from=py-builder --chown=insight:insight /app/alembic /app/alembic
COPY --from=py-builder --chown=insight:insight /app/alembic.ini /app/alembic.ini
COPY --from=py-builder --chown=insight:insight /app/scripts/entrypoint.sh /app/scripts/entrypoint.sh
COPY --from=web-builder --chown=insight:insight /build/apps/web/dist /app/static

RUN chmod +x /app/scripts/entrypoint.sh

USER insight

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=3)"

ENTRYPOINT ["/app/scripts/entrypoint.sh"]
