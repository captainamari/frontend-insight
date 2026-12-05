# Frontend Insight v2.0

面向内网 Web 产品（≤20 项目、日事件 ≤100 万、单台 2C4G–4C8G Linux 服务器）的私有化前端运营分析与质量诊断平台。

> 当前分支：`v2/p0-foundation`（P0 工程底座、单库基线、认证 RBAC 与 CI 闭环）。  
> 详细规划与架构审计见 [docs/planning/v2-development-plan.md](docs/planning/v2-development-plan.md) 与 [docs/reviews/v2-audit-and-refactor-plan.md](docs/reviews/v2-audit-and-refactor-plan.md)。

## 技术栈

- **数据库（单库）**：PostgreSQL 17 + TimescaleDB（`timescale/timescaledb:latest-pg17`，14 张核心表 + 2 张 Hypertable + `metrics_hourly` / `metrics_daily` 连续聚合骨架）
- **后端（`apps/server`）**：Python 3.12 · `uv` · FastAPI · Pydantic v2 · `pydantic-settings` · `orjson` · `uvicorn[standard]`（`--workers 1 --proxy-headers`）· SQLAlchemy 2.0 (async) · `psycopg[binary,pool]` · Alembic · PyJWT · `pwdlib[argon2]` · `ruff` · `pyright`
- **前端（`apps/web`）**：Node 22 LTS · `pnpm 10` · TypeScript 5.8 · Vue 3.5 · Vite 6 · Vue Router 4 · Pinia · `@tanstack/vue-query` · Element Plus · Tailwind CSS v4 · ECharts (`<AppChart>`) · `openapi-typescript` + `openapi-fetch`
- **三层测试**：
  - `apps/server/tests/`：`pytest` + `pytest-asyncio` + `httpx`（真实 TimescaleDB 事务回滚）
  - `tests/api_regression/`：`captainamari/xat@v0.7.1` 黑盒 HTTP 冒烟与契约回归（仅 `dev` 依赖）
  - `e2e/`：单一 `playwright.config.ts` 覆盖 Chromium + Firefox + WebKit

## 快速启动（2 容器栈）

```bash
cp .env.example .env
docker compose -f deploy/docker-compose.yml up -d --build --wait

# 首次空库初始化平台管理员
docker compose -f deploy/docker-compose.yml exec app \
  python -m insight.cli create-admin \
  --email admin@internal.local \
  --password "ChangeMe123456!" \
  --display-name "Platform Admin"
```

浏览器访问 `http://127.0.0.1:8000` 即可登录。外层 HTTPS 反代配置示例见 [deploy/Caddyfile.example](deploy/Caddyfile.example)。

## 本地开发

```bash
# 1. 启动单容器 TimescaleDB 开发库
docker compose -f deploy/docker-compose.dev.yml up -d --wait

# 2. 同步后端依赖并运行迁移
cd apps/server
uv sync --frozen
uv run python -m insight.cli migrate
uv run uvicorn insight.main:app --reload --port 8000

# 3. 安装前端依赖、同步 OpenAPI 类型并启动 Vite
cd ../..
pnpm install --frozen-lockfile
pnpm run web:gen-api
pnpm run web:dev
```

## 自动化验证命令

```bash
# 后端静态检查与集成测试
uv --project apps/server run ruff check apps/server/src apps/server/alembic apps/server/tests
uv --project apps/server run pyright --project apps/server/pyproject.toml
uv --project apps/server run pytest -v apps/server/tests

# 前端 OpenAPI 一致性、Lint、类型检查与构建
pnpm run web:gen-api && git diff --exit-code apps/web/src/api/schema.d.ts
pnpm run web:lint && pnpm run web:typecheck && pnpm run web:build

# 黑盒 HTTP 冒烟（需 2 容器栈已启动并初始化管理员）
uv --project apps/server run xatrun tests/api_regression --tag smoke -c 2 --redact-http --junit-xml smoke.xml

# 三浏览器 E2E
pnpm run e2e
```
