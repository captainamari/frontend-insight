# Frontend Insight v2.0 详细开发与验收计划（Python + TimescaleDB + Vue 3）

> **文档状态**：待确认执行  
> **参考基线**：`refactor` @ `aad88a6`（旧版仅作算法参考，v2.0 为干净架构重写，不迁移未上线的 v1.8 测试数据）  
> **配套审计报告**：[v2-audit-and-refactor-plan.md](../reviews/v2-audit-and-refactor-plan.md)  
> **适用假设**：1 名 Python 背景全栈开发者（AI 辅助）；内网私有化部署；**≤20 项目、日事件 ≤100 万、平均 20 events/s、峰值 200 events/s**；单台 **4C8G**（最低 2C4G）Ubuntu Linux 服务器流畅运行。

---

## 0. 核心交付原则与强制非目标

### 0.1 五条交付原则
1. **逐批交付、真环境驱动**：按 **P0 → P5** 顺序分批实现；每批对应独立分支、自动化门禁与最短手工验收路径，当前批验收合入后再启下一批。
2. **第 3 周强制真机灰度（P2 硬门禁）**：P2 完成后必须把镜像真正部署到目标 Ubuntu 22.04 服务器并接入第 1 个真实内部业务项目跑满真实流量，**禁止再次连堆数月未上线分支**。
3. **单一真相源**：后端 Pydantic v2 模型自动导出 OpenAPI 3.1 → 前端 `openapi-typescript` 自动生成全套类型与客户端；SDK 与后端共享 1 份极简 JSON Schema（`packages/contract/`），严禁手写平行 DTO。
4. **先稳再扩，单库扛全部**：在真实业务日事件量达到 500 万之前，坚决只维护 **PostgreSQL 17 + TimescaleDB** 单库与 `uvicorn --workers 1` 单进程应用，绝不提前引入 Kafka、ClickHouse、Redis、Celery 或 Elasticsearch。
5. **代码与文档轻量化**：单个 `.py`/`.ts`/`.vue` 文件超过 **400 行** 必须拆分；活文档只维护 4 份（`README.md`、开发指南、SDK 接入指南、运维部署手册），拒绝堆砌阶段流水账。

### 0.2 强制非目标清单（v2.0 严禁引入，触发 Stop 条件）
以下功能在审计中已被证实投入产出比极低，**任何阶段实现时不得顺手加回**：
- ❌ 自定义业务指标 AST 公式引擎、不可变指标版本库、指标血缘 DAG、历史试算快照；
- ❌ 双套四维评分引擎（运营分数/质量分数 70% 叶子权重门禁、1000 样本锁定、4 步评分向导）；
- ❌ 24 小时延迟窗口锁（`LATENESS_WINDOW_OPEN`）与单条异常作废整项目数据；
- ❌ Kafka / MySQL / ClickHouse / Redis / Celery / Elasticsearch；
- ❌ 48 小时双通道重复操作短引用（`repeated_operation_rate`）与独立签名后端；
- ❌ 组织目录 JSON 上传、k=5 整族抑制、C07-A 全量覆盖声明；
- ❌ 异常访问审批规则（`abnormal_access`、`multi_ip`、`permission_denied`）；
- ❌ 探针版本治理策略（`probe_policies`）与 SDK 远程策略 60 秒轮询；
- ❌ 20 步复杂工作流状态机、CSS 选择器监听、表单字段级效率、整页录屏；
- ❌ 生产机现场源码编译 Docker 镜像、`sudo + GID 10001` 密钥脚本、停服全表排序备份。

---

## 1. 冻结技术栈与版本基线

| 层级 | 锁定选型 | 关键说明 |
| --- | --- | --- |
| **数据库** | `timescale/timescaledb:latest-pg17`（PostgreSQL 17 + TimescaleDB） | Hypertable 按天分片、7 天自动压缩、按 chunk 秒级 TTL、Continuous Aggregates 支撑 13 个月查询 |
| **后端运行时** | Python 3.12、`uv`、`ruff`、`pyright`/`mypy` | 生产镜像固定 `python:3.12-slim`（Debian glibc），严禁 Alpine musl |
| **后端框架与库** | `FastAPI`、`Pydantic v2`、`pydantic-settings`、`orjson`、`uvicorn[standard]` | `uvloop` + `httptools`，起步 `--workers 1` + `--proxy-headers` |
| **数据库访问** | `SQLAlchemy 2.0 (async)` + `psycopg[binary,pool]` + `Alembic` | 元数据用 ORM，高频批写用 `psycopg` 原生异步 `COPY`，分析查询用参数化 SQL / 连续聚合 |
| **认证与源码定位** | `PyJWT`、`pwdlib[argon2]`、`symbolic`（Sentry Rust wheel）、`cachetools` | `symbolic` + 进程内 LRU 缓存 + `asyncio.to_thread()` |
| **后端与接口测试** | `pytest` + `pytest-asyncio` + `httpx`（白盒单测与进程内异步 DB 集成）+ **`xat`**（`captainamari/xat >= 0.7.0`，黑盒 HTTP 业务回归与容器发布冒烟） | `pytest` 直连真实 TimescaleDB 事务回滚，2 秒反馈；`xat` 对真实启动的 2 容器栈跑契约负向、`wait_until` 异步收敛与 `--tag smoke` 发布冒烟（仅列于 `dev` 依赖组，绝不打入生产镜像） |
| **前端** | Node 22 LTS、`pnpm 10`、TS 5.8、`Vue 3.5`、`Vite 6`、`Vue Router 4`、`Pinia`、`@tanstack/vue-query`、`Element Plus`、`Tailwind CSS v4`、`ECharts` | 全站 100% 统一 Element Plus + Tailwind + 封装 `<AppChart>`；`openapi-typescript` + `openapi-fetch` |
| **SDK** | TS 5.8 + `tsup`、`web-vitals` | 仅 2 入口：`@frontend-insight/sdk`（≤18 KiB gzip）与 `@frontend-insight/sdk/diagnostics` |
| **部署与 CI** | 3 阶段 `Dockerfile`、2 容器 `docker-compose.yml`、可选 `Caddy`、2 个 GitHub Actions（`ci.yml` + `release.yml`）、1 份 `playwright.config.ts` | CI 预构建推送 GHCR 并执行 `xatrun --tag smoke`；Playwright 必须覆盖 **Chromium + Firefox + WebKit** |

---

## 2. 冻结的核心架构与数据契约

### 2.1 事件契约 v4（极简 6 类规范事件）

单一契约源文件：`packages/contract/event-batch-v4.schema.json`（与 Python Pydantic 模型互为自动化契约测试）。

```json
{
  "schemaVersion": 4,
  "sentAt": 1787155200123,
  "sdkVersion": "2.0.0",
  "events": [
    {
      "eventId": "0193a8f2-7c4d-7000-8000-000000000001",
      "event": "page_view | page_leave | performance | api | error | custom",
      "appId": "fuwuyun-web",
      "env": "prod | staging | dev",
      "release": "2.4.1",
      "timestamp": 1787155200000,
      "pageUrl": "https://app.internal/energy/overview",
      "pageRoute": "/energy/overview",
      "userId": "u_hashed_or_id",
      "deviceId": "d_stable_uuid",
      "sessionId": "s_30m_sliding",
      "pageViewId": "pv_uuid",
      "os": "macOS",
      "browser": "Chrome",
      "viewport": "desktop",
      "payload": {},
      "diagnostic": null
    }
  ]
}
```

**契约硬约束**：
- **6 类事件职责**：
  1. `page_view`：页面进入（含 `navigationType`、`referrerRoute`）；
  2. `page_leave`：页面离开/隐藏（含 `visibleDurationMs`、`totalDurationMs`，通过 `pageViewId` 与 `page_view` 关联）；
  3. `performance`：Web Vitals（`metric`: `lcp|inp|cls|fcp|ttfb`，`value`，`rating`）；
  4. `api`：受控接口请求（`method`、`path`、`statusCode`、`durationMs`、`success`、`errorType`——成功与失败请求共同上报以形成真实分母）；
  5. `error`：统一错误事实（`category`: `js|promise|resource|vue|react|other`，`name`、`message`、`topFrame`、`resourceUrl`）；
  6. `custom`：轻量自定义事件与任务生命周期（`name`、`taskKey`、`taskInstanceId`、`status`: `started|succeeded|failed|canceled`、`durationMs`、`props` 受控扁平键值）。
- **容量限制**：普通单事件 ≤ 16 KiB；含 `diagnostic` 原文信封单事件 ≤ 64 KiB；单批 ≤ 100 条 / ≤ 256 KiB。
- **隐私与原文分离原则**：
  - `pageUrl` 在常规统计字段中默认剔除 `query`/`hash`，`userId` 持久化前可选按项目配置单向 HMAC-SHA256；
  - 完整错误消息、完整编译栈、`cause` 链、`console` 缓冲（≤50 条 / 24 KiB）、失败请求完整 URL/headers/body（≤16 KiB）与面包屑（≤30 条）**只允许放入可选的 `diagnostic` 字段**，服务端入库时拆入独立表 `error_diagnostics`，与基础统计表 `events` 物理隔离并受独立权限保护。

### 2.2 PostgreSQL 17 + TimescaleDB 核心数据模型（14 表 + 2 连续聚合）

| 分组 | 表 / 视图 | 核心字段与索引设计 | 分片 / 压缩 / TTL |
| --- | --- | --- | --- |
| **认证与成员（4）** | `users` | `id (UUID PK)`, `email (UNIQUE)`, `display_name`, `password_hash`, `global_role (admin/viewer)`, `sso_provider`, `sso_subject`, `is_active`, `created_at` | 普通表 |
| | `auth_sessions` | `id (UUID PK)`, `user_id (FK)`, `family_id (UUID)`, `refresh_token_hash (UNIQUE)`, `expires_at`, `revoked_at`, `last_seen_at` | 普通表；支持 Refresh Token 重用检测（同一 `family_id` 异常重放吊销整族） |
| | `projects` | `id (UUID PK)`, `app_id (UNIQUE)`, `name`, `timezone`, `allowed_origins (TEXT[])`, `raw_retention_days (default 90)`, `diag_retention_days (default 14)`, `diag_daily_quota_mb (default 200)`, `health_thresholds (JSONB)`, `is_active`, `created_at` | 普通表 |
| | `project_members` | `(project_id, user_id) PK`, `role (owner/admin/viewer)`, `can_read_diagnostics (BOOL default false)`, `created_at` | 普通表；**项目 `owner`/`admin` 真正拥有该项目写权限**（无需全局 `admin`） |
| **分析结构（2）** | `modules` | `id (UUID PK)`, `project_id (FK)`, `module_key`, `name`, `display_order`, `is_active`, `UNIQUE(project_id, module_key)` | 普通表（取消 SCD-2 revision 复杂表） |
| | `pages` | `id (UUID PK)`, `project_id (FK)`, `module_id (FK NULL)`, `page_route`, `name`, `is_core`, `is_active`, `UNIQUE(project_id, page_route)` | 普通表 |
| **时序事实（2 Hypertable）** | `events` | `ts (TIMESTAMPTZ NOT NULL)`, `received_at`, `event_id (UUID)`, `project_id (UUID)`, `env`, `release`, `event`, `page_route`, `user_id`, `device_id`, `session_id`, `page_view_id`, `os`, `browser`, `viewport`, `duration_ms`, `visible_duration_ms`, `vital_name`, `vital_value`, `api_method`, `api_path`, `http_status`, `api_success`, `error_category`, `error_group_id`, `task_key`, `task_instance_id`, `task_status`, `payload (JSONB)` | **Hypertable 按 `ts` 每天分片**；索引 `(project_id, env, event, ts DESC)` 与 `(project_id, env, error_group_id, ts DESC)`；7 天后列式压缩；90 天 `drop_chunks` TTL |
| | `error_diagnostics` | `ts (TIMESTAMPTZ NOT NULL)`, `project_id (UUID)`, `env`, `release`, `event_id (UUID)`, `error_group_id`, `message_raw`, `stack_raw`, `envelope (JSONB)` | **Hypertable 按 `ts` 每天分片**；索引 `(project_id, event_id)` + `message_raw` `pg_trgm` GIN 索引；3 天压缩；14 天 `drop_chunks` TTL |
| **聚合读模型（1 表 + 2 视图）** | `error_groups` | `id (TEXT PK, sha256指纹)`, `project_id`, `env`, `category`, `title`, `top_frame`, `status (open/resolved/ignored)`, `first_seen_at`, `last_seen_at`, `first_release`, `last_release`, `total_count`, `affected_users` | 普通表，入库批写器顺带 `ON CONFLICT DO UPDATE` 增量维护，毫秒级列表查询 |
| | `metrics_hourly`（Continuous Aggregate） | 按 `(bucket 1h, project_id, env, page_route)` 增量聚合：PV、UV（`count(DISTINCT)` 或 `hyperloglog`）、VV、有效停留和/样本、JS/API/资源错误数、API 请求总数/耗时分位状态、Web Vitals 分位状态 | 自动增量刷新，**保留 400 天（13 个月+）** |
| | `metrics_daily`（Continuous Aggregate） | 按 `(bucket 1d, project_id, env, page_route)` 增量聚合，供 90d / 180d / 365d / 13 月趋势与 DAU/WAU/MAU 毫秒级查询 | 自动增量刷新，**保留 400 天+** |
| **SourceMap 与令牌（2）** | `sourcemap_artifacts` | `id (UUID PK)`, `project_id`, `release`, `file_name`, `storage_path`, `sha256`, `byte_size`, `uploaded_at`, `UNIQUE(project_id, release, file_name)` | 普通表；按保留策略定时清理磁盘文件与记录 |
| | `api_tokens` | `id (UUID PK)`, `project_id`, `name`, `scope (sourcemap_upload/metrics_read)`, `token_prefix`, `token_hash (UNIQUE)`, `expires_at`, `revoked_at`, `last_used_at` | 普通表；明文仅创建时展示一次 |
| **告警与审计（3）** | `alert_rules` | `id (UUID PK)`, `project_id`, `env`, `name`, `rule_type (pipeline_silent/error_rate/lcp_p75/api_fail_rate)`, `threshold`, `window_minutes`, `cooldown_minutes`, `webhook_url`, `webhook_kind (feishu/dingtalk/wecom/generic)`, `is_enabled` | 普通表 |
| | `alert_deliveries` | `id (BIGSERIAL PK)`, `rule_id (FK)`, `triggered_at`, `metric_value`, `status (sent/failed)`, `error_message` | 普通表（90 天定时清理） |
| | `audit_logs` | `id (BIGSERIAL PK)`, `actor_user_id`, `project_id`, `action`, `target_type`, `target_id`, `meta (JSONB)`, `created_at` | 普通表（记录管理变更与诊断原文读取/导出，绝不写入敏感原文正文） |

### 2.3 RBAC 权限矩阵（简洁无歧义）

| 能力 | 平台 `admin` | 项目 `owner` / `admin` | 项目 `viewer`（`can_read_diagnostics=true`） | 项目 `viewer`（默认） |
| --- | :---: | :---: | :---: | :---: |
| 创建项目 / 管理全局用户 | ✅ | ❌ | ❌ | ❌ |
| 修改本项目设置 / 模块 / 页面 / 成员 / 告警 / Token | ✅ | ✅ | ❌ | ❌ |
| 查看本项目运营、性能、错误聚类与摘要 | ✅ | ✅ | ✅ | ✅ |
| 修改错误组状态（标记已解决/忽略） | ✅ | ✅ | ✅ | ❌ |
| 查看/搜索/复制/导出诊断原文与 SourceMap 源码行 | ✅（审计） | ✅（需开开关或默认开，审计） | ✅（审计） | ❌（403） |

### 2.4 前端 5 模块信息架构

```mermaid
flowchart TD
    L["/login 登录"] --> P["/projects 全部项目（搜索 / 健康灯 / 创建项目）"]
    P --> O["/projects/:id/overview 项目概览（健康灯 + 核心卡片 + 趋势 + 最近错误）"]
    P --> U["/projects/:id/usage 运营分析（模块汇总 + 页面排行 + 13月趋势 + 未归类页面）"]
    P --> Q["/projects/:id/quality 质量与诊断（错误聚类/实例抽屉/原文搜索 + 性能 Vitals + 慢接口 TOP）"]
    P --> T["/projects/:id/tasks 任务与漏斗（显式任务成功率/耗时 + 步骤漏斗）"]
    P --> S["/projects/:id/settings 设置（接入指南与测试 / 模块与页面管理 / 成员权限 / SourceMap 与令牌 / 告警 Webhook）"]
```

### 2.5 三层测试体系与私有库 `captainamari/xat` 接入指南

#### 三层分工（各司其职，避免错配）
1. **白盒单测与进程内异步 DB 集成（`apps/server/tests/`）→ `pytest` + `pytest-asyncio` + `httpx`**
   - 负责：堆栈解析、错误指纹、Pydantic 契约边界、SQLAlchemy/TimescaleDB 聚合 SQL、`EventBatchWriter` 批写与背压、`symbolic` 缓存、时间/故障 mock。通过 `scope="session"` 迁移 + `scope="function"` 自动 `ROLLBACK` 事务隔离，2 秒反馈。
2. **黑盒 HTTP 业务回归与发布冒烟（`tests/api_regression/`）→ `xat`（`captainamari/xat >= 0.7.0`）**
   - 负责：对着真实启动的 **2 容器 Compose 栈（`app` + `postgres`）** 跑业务接口契约负向（`JsonTemplateProvider` + `OMIT` + `strict=False`）、异步批写入库收敛观察（`wait_until`）、脱敏 HTTP 现场（`--redact-http` + JSON v2 报告）以及容器发布冒烟（`--tag smoke -c 4 --junit-xml`），彻底替代旧仓库 15 个散装冒烟/集成脚本。
   - **安全隔离**：`xat` 仅放在 `pyproject.toml` 的 `[dependency-groups] dev` 组中；生产 Dockerfile 执行 `uv sync --frozen --no-dev`，**生产镜像绝不包含 `xat` 或私有拉取密钥**。
3. **浏览器采集与核心 UI 回归（`e2e/`）→ `Playwright`**
   - 负责：Chromium / Firefox / WebKit 三浏览器下的真实 SDK 采集与核心界面交互闭环。

#### 在 GitHub 同账号/组织下接入私有仓库 `captainamari/xat`

> [!NOTE]
> **先说明一个平台限制**：GitHub Packages 目前**不支持原生 Python (PyPI) 仓库**（仅支持 npm/Docker/Maven/NuGet/RubyGems）。因此在 GitHub 上拉取私有 `captainamari/xat`，推荐 **方案 A（SSH Deploy Key + `uv` Git 依赖）**，若未来想给多个项目分发纯 `.whl` 则选 **方案 B**。

##### 方案 A（推荐，零维护、永不过期）：SSH Deploy Key + `uv` Git 依赖

1. **生成专用只读密钥对**（本地临时生成，勿提交到 Git）：
   ```bash
   ssh-keygen -t ed25519 -C "frontend-insight-ci-read-xat" -f xat_deploy_key -N ""
   ```
2. **在 `captainamari/xat` 添加只读 Deploy Key**：
   - 打开 `captainamari/xat` → **Settings → Deploy keys → Add deploy key**；
   - Title 填 `frontend-insight-ci-readonly`，Key 粘贴 `xat_deploy_key.pub` 全文；
   - **不要勾选** `Allow write access`（最小只读权限）。
3. **在 `captainamari/frontend-insight` 写入 Actions Secret**：
   - 打开 `captainamari/frontend-insight` → **Settings → Secrets and variables → Actions → New repository secret**；
   - Name 填 `XAT_DEPLOY_KEY`，Secret 粘贴私钥 `xat_deploy_key` 全文；随后删除本地临时私钥文件。
4. **在 `apps/server/pyproject.toml` 中固定版本 Tag（推荐先在 `xat` 打 `v0.7.0` Tag）**：
   ```toml
   [dependency-groups]
   dev = [
     "pytest>=8.3",
     "pytest-asyncio>=0.25",
     "httpx>=0.28",
     "ruff>=0.9",
     "pyright>=1.1",
     "xat",
   ]

   [tool.uv.sources]
   xat = { git = "https://github.com/captainamari/xat.git", tag = "v0.7.0" }
   ```
   > 本地开发时你的 Git 凭据已登录 GitHub，`uv sync` 直接通过 HTTPS 即可拉通；CI 通过下方的 `insteadOf` 自动重定向到 SSH Deploy Key，本地与 CI 无需写两套配置。
5. **在 `.github/workflows/ci.yml` 与 `release.yml` 的测试 Job 中注入密钥**：
   ```yaml
   - name: Configure SSH Deploy Key for private xat
     uses: webfactory/ssh-agent@v0.9.0
     with:
       ssh-private-key: ${{ secrets.XAT_DEPLOY_KEY }}

   - name: Rewrite xat HTTPS URL to SSH for uv
     run: |
       git config --global \
         url."ssh://git@github.com/captainamari/xat.git".insteadOf \
         "https://github.com/captainamari/xat.git"

   - name: Install backend & xat dev dependencies
     working-directory: apps/server
     run: uv sync --frozen
   ```
   *(替代备选 — **Fine-grained PAT**：若运行环境防火墙封锁 SSH 22 端口，可在 GitHub **Developer settings → Fine-grained tokens** 建一个**仅授权 `captainamari/xat` 的 `Contents: Read-only`** 令牌存入 `XAT_READ_TOKEN`，CI 中改用 `git config --global url."https://x-access-token:${{ secrets.XAT_READ_TOKEN }}@github.com/captainamari/xat.git".insteadOf "https://github.com/captainamari/xat.git"`；缺点是 Fine-grained PAT 最长 1 年过期需定期轮换，而 Deploy Key 永不过期。)*

##### 方案 B（多项目复用时升级）：私有 Wheel 分发 / 私有 PyPI 源

- **零额外服务器的轻量 Wheel 分发（GitHub Release）**：在 `captainamari/xat` 打 tag 时由 Actions 执行 `uv build` 将 `xat-0.7.0-py3-none-any.whl` 上传为 Release 附件；下游 CI 用只读 `XAT_READ_TOKEN` 执行 `gh release download v0.7.0 -R captainamari/xat -p '*.whl'` 后 `uv pip install xat-*.whl`，免除 Git clone。
- **公司内网私有 PyPI 源**：若内网已有 Nexus / Gitea / GitLab Package Registry 或独立 `pypiserver` 容器，发布 wheel 后在 `apps/server/pyproject.toml` 增加 `[[tool.uv.index]]` 指向私有 Simple Index 即可完全按标准版本号 `xat>=0.7.0` 安装。

---

## 3. 分阶段开发与验收计划（P0–P5，共 6 周）

### 里程碑总览

| 阶段 | 周次 | 建议分支 | 核心交付物 | 关键门禁 |
| --- | --- | --- | --- | --- |
| **P0** | 第 1 周 | `v2/p0-foundation` | 新仓库骨架、TimescaleDB 14 表迁移、认证 RBAC、项目管理、FastAPI→Vue OpenAPI 联调、Docker + `ci.yml` + `xat` 接入 | 本地 30 秒启停；PR CI 5 分钟跑绿；`pytest` + `xat` 权限冒烟全通过 |
| **P1** | 第 2 周 | `v2/p1-sdk-and-usage` | 核心 SDK（`core`）、`asyncio`+`COPY` 批写器、连续聚合、页面与模块运营分析、接入测试页 | 200 eps p95 ≤30ms；可见 ≤3s；13 月查询 ≤300ms；`xat` 契约负向与 `wait_until` 通过；三浏览器通过 |
| **P2** | 第 3 周 | `v2/p2-errors-perf-pilot` | 统一错误提取（含 Firefox 修复）、错误聚类与状态流转、Web Vitals & API 性能看板、`release.yml` 镜像发布 + `xat --tag smoke` | **强制真机灰度**：部署到目标 Ubuntu 22.04 服务器并接入第 1 个真实业务项目运行 48h |
| **P3** | 第 4 周 | `v2/p3-runtime-diagnostics` | `sdk/diagnostics`（console/fetch/XHR/面包屑）、`error_diagnostics` 隔离存储、全文检索、安全词法高亮详情抽屉 | `xat --redact-http` 六身份权限隔离与撤权即时生效；XSS 惰性；三浏览器原文一致性；零高频轮询 |
| **P4** | 第 5 周 | `v2/p4-sourcemaps` | multipart 直传 API、SourceMap 批量 CLI、`symbolic` Rust 解析 + LRU 缓存、详情源码高亮 | 真实 Vite 压缩构建报错 10 秒定位原始行列；缓存命中 ≤10ms；`xat` 令牌/上传/映射回归通过 |
| **P5** | 第 6 周 | `v2/p5-tasks-alerts-ga` | 轻量任务与事件漏斗、透明健康灯、Webhook 告警、200 eps 长期压测与在线 `pg_dump` 灾备演练、精简活文档 | 全量 Go/No-Go 检查表（含恢复后 `xat` 全量黑盒回归）通过，正式投产切换 |

---

### P0 — 工程底座、单库基线、认证权限与 CI 闭环（第 1 周）

**分支**：`v2/p0-foundation`（从干净结构起步，保留 `refactor` 分支只读参考）

#### 实施清单
- **工程与部署底座**
  - [ ] 初始化 `apps/server`（Python 3.12 + `uv` + `ruff` + `pyright` + `pytest` + `xat` dev 依赖）、`apps/web`（Node 22 + `pnpm 10` + Vue 3.5 + Vite 6 + Element Plus + Tailwind CSS v4 + Pinia + Vue Query + ECharts）、`packages/contract`、`packages/sdk`、`tests/api_regression`。
  - [ ] 完成 `captainamari/xat` 的 `v0.7.0` Tag 与 GitHub 只读 Deploy Key（`XAT_DEPLOY_KEY`）配置，验证本地与 CI `uv sync --frozen` 拉取正常且生产镜像 `--no-dev` 不含 `xat`。
  - [ ] 编写 `deploy/docker-compose.dev.yml`（仅起 1 个 `timescaledb` 容器）与 `deploy/Dockerfile`（3 阶段构建：`node:22-slim` → `uv:python3.12-bookworm-slim` → `python:3.12-slim`）+ `deploy/docker-compose.yml`（`app` + `postgres` 2 容器）+ `deploy/Caddyfile.example`。
  - [ ] 实现容器入口脚本：用 PostgreSQL Session Advisory Lock 串行执行 `alembic upgrade head`，完成后 `exec uvicorn`。
  - [ ] 建立 `.github/workflows/ci.yml`（触发于 `pull_request` 和 `push` 到 `main`，启用 `uv`、`pnpm`、Playwright 缓存，串联 `pytest`、`xatrun`、Playwright）。
- **数据库与后端核心**
  - [ ] 用 SQLAlchemy 2.0 + Alembic 创建初始迁移：14 张核心表 + `events` / `error_diagnostics` Hypertable + 压缩与 TTL 策略 + `metrics_hourly` / `metrics_daily` 连续聚合骨架。
  - [ ] 实现 Auth 模块：`POST /api/v1/auth/login`、`refresh`（HttpOnly Cookie 旋转 + `family_id` 重用吊销）、`logout`、`GET /api/v1/auth/me`、CLI `python -m insight.cli create-admin`（空库初始化首个管理员）+ 管理员创建/禁用/重置用户接口。
  - [ ] 实现项目管理与成员 RBAC：`GET/POST/PATCH /api/v1/projects`、`modules`、`pages`、`members` CRUD 与审计日志；确保项目 `owner`/`admin` 可管理本项目、`viewer` 只读、跨项目返回 403。
  - [ ] 实现 `/health/live`（进程存活）与 `/health/ready`（PG 连通性 + 批写队列背压状态）。
  - [ ] 编写首批 `xat` 黑盒用例 `tests/api_regression/test_auth_projects.py`（标 `@case_meta(tags=("smoke", "auth"))`，覆盖登录、刷新旋转、建项目、跨项目 403 与清理）。
- **前端底座**
  - [ ] 配置 `openapi-typescript` 脚本，从 FastAPI OpenAPI 一键生成 `apps/web/src/api/schema.d.ts` 与 `openapi-fetch` 客户端（含并发 401 刷新单飞锁 mutex，修复旧版并发刷新互踢 Bug）。
  - [ ] 完成登录页、`/projects` 项目卡片列表（搜索/分页/创建项目弹窗）、统一左右导航框架 `AppLayout.vue`、全局时间窗（`7d/30d/90d/180d/365d/custom`）与 `env`（`prod/staging/dev`）URL 状态管理、设置页中的成员与模块/页面管理。
  - [ ] 封装通用 `<AppChart>`（ECharts）与状态空态组件。

#### P0 验收门禁
- **自动化**：`ruff check` + `pyright` + `pytest`（覆盖 Auth 旋转/重用检测、四类角色跨项目 RBAC、Alembic 空库与重复执行幂等）+ `xatrun tests/api_regression --tag smoke -c 2 --redact-http --junit-xml report.xml` + 前端 `vue-tsc` + `pnpm build` + Playwright 基础登录/建项目/授权 E2E（Chromium + Firefox + WebKit）。
- **手工**：执行 `docker compose up -d` 30 秒内就绪；创建管理员 → 登录 → 建项目 → 添加项目 `owner` 与 `viewer` → 验证 `owner` 可配模块/页面、`viewer` 仅只读、未授权用户 403；刷新浏览器 URL 状态不丢。
- **Stop 条件**：任何前端代码出现手写后端响应 DTO、引入裸 `<table>` 或 `min-width: 1080px`、Dockerfile 使用 Alpine 或把 `pytest`/`xat` 等 devDependencies 打入运行镜像。

---

### P1 — 核心 SDK（`core`）、内存批量入库与基础运营分析（第 2 周）

**分支**：`v2/p1-sdk-and-usage`（前置：P0 合入）

#### 实施清单
- **事件契约与核心 SDK（`@frontend-insight/sdk`）**
  - [ ] 冻结 `packages/contract/event-batch-v4.schema.json` 与测试夹具（合法/非法样本）。
  - [ ] 实现 `@frontend-insight/sdk`（`tsup` 输出 ESM + IIFE，体积 ≤ 18 KiB gzip，无 `mangleProps` 正则）：
    - 自动 PV + SPA `history.pushState`/`popstate` 监听 + 可见停留时长状态机（`visibilitychange` + `pagehide`）；
    - 30 分钟滑窗 `sessionId`、稳定 `deviceId`、可选 `setUser(userId)`；
    - 路由参数归一化（数字/UUID/长十六进制替换）；
    - **兼容修复**：安全封装 `localStorage`/`sessionStorage`（沙箱降级内存不崩）、非 HTTPS 环境 UUID 降级生成（不依赖 `crypto.randomUUID`）、$O(N)$ 增量拆批、`429/408/5xx` 指数退避重试、`sendBeacon` 优先 + `fetch(keepalive)` 降级、`destroy()` 保证末次 `page_leave` 发出。
  - [ ] 提供最小受控 Demo 页用于开发与 E2E 联调。
- **高吞吐接收与批写管道（Python 后端）**
  - [ ] 实现 `POST /v1/events`：先查项目配置缓存（30s TTL）验证 `appId` + **精确 Origin 白名单后再设 CORS 头**（修复旧版无条件反射 Bug）；基于真实客户端 IP（`--proxy-headers`）+ 项目维度做滑动窗口限流；Pydantic v2 严格校验 + 可选 `userId` HMAC-SHA256 哈希。
  - [ ] 实现进程内有界批写器 `EventBatchWriter`（`asyncio.Queue(maxsize=20000)`，每 1 秒或 500 条触发一次 `psycopg` 异步 `COPY` 批量写入 `events` 表；背压满队列返回 503 并计指标；`lifespan` 关闭时排空刷盘）。
  - [ ] 完善 TimescaleDB `metrics_hourly` & `metrics_daily` 连续聚合刷新策略（每 1 分钟刷新最近窗口）与 `page_view`/`page_leave` 关联统计 SQL。
- **运营分析 API、黑盒契约回归与前端页面**
  - [ ] 实现运营分析接口：项目汇总卡（单次 SQL 批查无 N+1）、页面与模块运营读模型（PV、已登录 UV 与匿名访客并列展示、VV、DAU/WAU/MAU、平均有效停留时长、项目时区小时分布、跳出率、13 个月日/周/月趋势、未归类路由列表）。
  - [ ] 新增 `xat` 契约模板 `tests/api_regression/contracts/ingestion.json` 与 `test_ingestion_usage.py`：用 `JsonTemplateProvider` + `OMIT` + `strict=False` 覆盖 `POST /v1/events` 正/负向契约与非法 Origin CORS 断言，用 `wait_until` 验收“上报 → 批写落库 → 运营分析接口可见”。
  - [ ] 交付前端：`/projects/:id/usage` 运营分析页（模块筛选、指标卡、ECharts 趋势与小时分布柱图、页面排行表、未归类路由一键绑定弹窗）+ 设置页“接入指南”（复制带当前 `appId` 的代码片段 + 一键发测试事件并实时轮询确认已入库）。

#### P1 验收门禁
- **自动化**：
  - SDK 三浏览器（Chromium/Firefox/WebKit）实测：含非 HTTPS UUID、阻断 storage、SPA 切换先 leave 后 view、429 重试与包体 ≤ 18 KiB；
  - `xatrun tests/api_regression -c 4 --redact-http` 全通过（含 `POST /v1/events` 缺参/非法类型/CORS 负向与 `wait_until` 异步收敛）；
  - 后端压测脚本（`httpx`）：200 eps 持续 30 秒，接收 HTTP p95 ≤ 30 ms，入库可见 ≤ 3 s，零事件丢失；
  - 灌入 13 个月模拟聚合数据，1 年趋势查询 p95 ≤ 300 ms。
- **手工**：新建项目 → 复制接入代码到 Demo → 点击“发送测试事件” 3 秒内在设置页看到链路绿色就绪 → 访问运营分析页核对 PV/UV/VV/停留/未归类归类。
- **Stop 条件**：任何查询将 >2,000 行原始明细拉入 Python 内存做循环聚合；基础包超过 18 KiB 或引入 `mangleProps`。

---

### P2 — 错误聚类、核心性能监控与首个真实内网项目灰度上线（第 3 周，关键里程碑！）

**分支**：`v2/p2-errors-perf-pilot`（前置：P1 合入）

#### 实施清单
- **SDK 统一错误与性能采集（纳入核心包）**
  - [ ] 集成官方 `web-vitals`（LCP/INP/CLS/FCP/TTFB，按 `pageRoute` 上报 `performance` 事件）。
  - [ ] 实现唯一一套错误提取器：监听 `window.onerror`、`unhandledrejection`、资源加载失败（捕获阶段）、显式 `captureError()`、以及 Vue `app.config.errorHandler` / React ErrorBoundary 适配器（防重复计数）。
  - [ ] **彻底修复 Firefox 堆栈读取**：兼容读取 `Error.prototype.stack` 与实例自身 `stack`，在真实 Firefox 浏览器断言具体文件名与行列号。
  - [ ] 实现受控 API 性能与失败上报适配器（记录成功与失败请求，形成真实 `api_error_rate` 分母与 `api_duration` P50/P90；明确区分 `no-cors` 与主动取消 `AbortError`）。
- **后端错误聚类与性能查询**
  - [ ] 移植多浏览器堆栈解析器与错误指纹归一化算法至 Python（参考旧版 [error-stack.ts](../../packages/server-core/src/error-stack.ts) 与 [consumer/index.ts](../../apps/consumer/src/index.ts#L64-L103)）。
  - [ ] 在 `EventBatchWriter` 批量落盘时同步 `UPSERT` `error_groups` 表（维护首见/末见时间、发布版本、总次数、影响用户数）。
  - [ ] 实现错误聚类列表 API（按路由/类别/版本/状态筛选 + 游标分页）、状态流转 API（`open`/`resolved`/`ignored`，新版本复发自动重开）、以及性能看板 API（LCP/INP/CLS/FCP/TTFB P75/P90、慢接口 TOP、JS/API/资源错误率——**绝无 24 小时延迟锁**，样本不足仅返回 `sampleCount` 提示）。
  - [ ] 新增 `xat` 用例 `tests/api_regression/test_quality_errors.py`（覆盖错误上报 → `wait_until` 聚类可见 → 标记已解决 → 新版本复发自动重开、以及错误率分母精确断言）。
- **前端质量与性能页面**
  - [ ] 交付 `/projects/:id/quality` 基础版：错误组列表（可折叠查看最近实例、筛选、标记已解决/忽略）+ 性能 Tab（Web Vitals 卡片与趋势、慢接口 TOP 表）。
- **CI/CD 生产发布流**
  - [ ] 建立 `.github/workflows/release.yml`：打 `v*` Tag 时自动构建 `linux/amd64` + `linux/arm64` 多架构单一 `app` 镜像推送到 GHCR，并在 Runner 上启动 2 容器 Compose 栈执行 `xatrun tests/api_regression --tag smoke -c 4 --redact-http --junit-xml smoke.xml` 作为发布冒烟门禁。

#### P2 验收门禁（含强制真机灰度！）
- **自动化**：Chromium + **Firefox** + WebKit 三浏览器真实抛错（JS 同步异常、Promise 拒绝、资源 404、API 500、Vue 组件报错），断言错误组聚类准确、Firefox 栈帧完整、错误率分母精确、刚发生的错误 3 秒内刷新立即可见；`release.yml` 容器栈 `xat` 冒烟门禁全绿。
- **强制真机灰度验收（不通过不得进入 P3！）**：
  1. 在目标 Ubuntu 22.04 服务器上仅放置 `docker-compose.yml` + `.env`（**零源码、零编译**），执行 `docker compose pull && docker compose up -d` 完成部署并配通 HTTPS；
  2. 接入公司第 1 个真实内部 Web 业务项目（测试/预发环境），运行 **≥48 小时**；
  3. 核验 `docker stats` 常驻内存 ≤ 1.5 GiB、无 5xx、页面 PV/UV/错误/Web Vitals 真实可见，并记录真实业务方反馈。
- **Stop 条件**：未在目标生产服务器完成镜像拉取部署与真实项目接入就急着开发 P3。

---

### P3 — 运行时诊断原文、权限隔离与安全富展示（第 4 周）

**分支**：`v2/p3-runtime-diagnostics`（前置：P2 真机灰度通过并合入）

#### 实施清单
- **SDK 诊断插件（`@frontend-insight/sdk/diagnostics`）**
  - [ ] 实现可选 `console` 环形缓冲（默认 `error`/`warn`，可配 5 级，上限 50 条 / 24 KiB / 60s，防止循环引用/BigInt/getter 副作用、防递归自采集、销毁完整恢复原方法）。
  - [ ] 实现受控 `fetch`/XHR 请求诊断包装器：自动排除 SDK 自身上报与大文件上传（覆盖 `File`/`Blob`/`ReadableStream`），记录完整 URL、方法、状态码、耗时与失败文本正文（可配路由白名单，绝不阻塞或破坏宿主业务响应流）。
  - [ ] 实现操作面包屑缓冲（路由跳转、受控点击标识 `data-fi-action`、自定义动作，上限 30 条），仅在触发错误时随 `diagnostic` 信封一并上报。
- **后端隔离存储、配额熔断与检索**
  - [ ] `EventBatchWriter` 将含 `diagnostic` 的事件拆分为两部分写入：基础统计进 `events`，原始信封进 `error_diagnostics`（独立 Hypertable，默认 14 天 TTL）；增加**项目每日诊断容量配额熔断**（超配额仅拒收诊断原文，**基础错误计数不丢**）。
  - [ ] 实现授权详情 API `GET /api/v1/projects/:id/diagnostics/:eventId`、全文搜索 API `POST /api/v1/projects/:id/diagnostics/search`（走 PG `pg_trgm` / `JSONB` 索引，查询范围默认 ≤7 天，严禁 32MB 内存全扫）与单实例 JSON/文本导出 API。
  - [ ] 严格执行 `can_read_diagnostics` 服务端拦截：普通列表接口绝不夹带原文；无权返回 403；撤权即时生效（无前端权限缓存绕过）；所有原文读取与导出写 `audit_logs`（不记录原文内容）；详情响应带 `Cache-Control: no-store`。
  - [ ] 新增 `xat` 用例 `tests/api_regression/test_diagnostics_access.py`：以 `--redact-http` 完整验证 6 身份权限矩阵、撤权即时 403、普通列表不夹带原文以及日配额熔断。
- **前端安全富展示详情抽屉**
  - [ ] 移植安全词法高亮器 [diagnostic-code.ts](../../apps/web/src/diagnostic-code.ts)（纯 Vue 文本节点，严禁 `v-html`），展示：错误原文与结构化栈帧、关联 `console` 时间线、关联失败请求头/正文、用户面包屑、环境快照、一键复制证据与受限导出。
  - [ ] **根治旧版 UX 灾难**：**禁止 1 秒轮询**，**禁止监听 `window.blur` 清空页面**；通过稳定的单实例深链接 `/projects/:id/quality?eventId=...` 方便研发在群里分享排障。

#### P3 验收门禁
- **自动化**：
  - `pytest` + `xatrun tests/api_regression/test_diagnostics_access.py --redact-http` 覆盖 6 身份权限矩阵、即时撤权、JSON v2 报告凭证脱敏与超日配额熔断；
  - 含 `<script>`/`<svg onload>` XSS 载荷与含 `token=` 原文的端到端三浏览器一致性与渲染惰性断言。
- **手工**：在 Demo 依次打 `console.info/warn/error` → 发起返回 503 JSON 的接口 → 抛真实异常 → 授权账号在详情抽屉看全完整证据链并一键复制；普通 viewer 仅见错误统计，看不到任何原文。
- **Stop 条件**：普通错误列表 API 响应中泄露任何原文消息/正文；详情抽屉存在 `v-html` 或定时高频轮询；诊断表缺少每日容量配额保护。

---

### P4 — SourceMap 批量 CLI 与 `symbolic` 源码定位（第 5 周）

**分支**：`v2/p4-sourcemaps`（前置：P3 合入）

#### 实施清单
- **令牌与上传 API（Python 后端）**
  - [ ] 实现 `api_tokens` 管理接口（签发一次性明文令牌、列表、吊销，数据库仅存 SHA-256 hash，支持 `scope=sourcemap_upload`）。
  - [ ] 实现 `POST /api/v1/projects/:id/sourcemaps` **multipart/form-data 直传接口**：直接接收 `.map` 文件（单文件 ≤ 20 MiB，不再要求 base64 编码，不再强制上传并丢弃编译后 JS！），按 `project_id + release + file_name` 幂等落盘到抽象存储层 `ArtifactStorage`（默认本地卷 `/data/sourcemaps`，接口兼容 S3/MinIO）。
  - [ ] 实现 SourceMap 管理与自动清理任务：支持设置页查看已上传版本与占用体积、按版本删除，定时清理超过保留期的 `.map` 文件与元数据（配额统计严格过滤已删除记录）。
- **Rust 高性能解析与缓存**
  - [ ] 使用 Sentry 官方 **`symbolic`** 库实现 SourceMap 映射服务：先查内存 LRU 缓存（`cachetools.LRUCache` 缓存已编译 `SourceMapCache` / 映射结果），未命中时在 `asyncio.to_thread()` 中解析并提取原始文件路径、函数名、行列号及上下 5 行源码片段。
  - [ ] 明确区分映射状态：`mapped`、`no_sourcemap`、`version_mismatch`、`no_sources_content`、`parse_failed`；始终保留原始编译栈供切换对照。
- **批量上传 CLI、黑盒回归与前端展示**
  - [ ] 编写极简 `tools/sourcemap-cli`（支持 `upload --url ... --token ... --project ... --release ... --dir ./dist/assets`，自动扫描目录内全部 `*.js.map` 并发上传 + 429/5xx 重试 + 上传完可选自动删 `.map` 防误发布到公网）。
  - [ ] 新增 `xat` 用例 `tests/api_regression/test_sourcemaps.py`：覆盖令牌签发 → multipart 上传 `.map` → 跨 release 隔离 → 吊销令牌 401 → 删除版本配额释放。
  - [ ] 在详情抽屉新增“源码视图 / 原始编译栈”切换与命中行高亮；在设置页新增 SourceMap 令牌签发与版本列表。

#### P4 验收门禁
- **自动化**：
  - 真实 Vite 生产压缩构建一个含 TypeScript/Vue 报错的测试页 → 用 CLI 批量上传 `.map` → 真实浏览器触发错误 → 后端经 `symbolic` 精准还原原文件/行号/源码片段；
  - 重复读取同一错误断言命中 LRU 缓存耗时 ≤ 10 ms；不同 `release` 同名 `index.js` 绝不串配；缺失 `.map` 时优雅降级显示编译栈；`xat` SourceMap 回归全通过。
- **手工**：在公司真实项目构建流水线（或本地打包）试跑一次 CLI 批量上传，验证从报错到定位原始源码行全程 ≤ 10 秒。
- **Stop 条件**：仍要求 base64 上传或连带上传 JS 文件；每次查询都重新磁盘全量解析无 LRU 缓存；无权限控制直接暴露 `.map` 原文件下载。

---

### P5 — 轻量任务漏斗、透明健康灯、Webhook 告警与投产验收（第 6 周）

**分支**：`v2/p5-tasks-alerts-ga`（前置：P4 合入）

#### 实施清单
- **轻量任务与事件漏斗**
  - [ ] SDK 补充 `startTask(taskKey)` Handle（`succeed()` / `fail(reason?)` / `cancel()`，自动记录耗时与终态）及通用 `trackEvent(name, props)`。
  - [ ] 后端实现任务统计 API（开始数、成功率、失败/取消率、耗时 P50/P90）与极简步骤漏斗查询（由管理员配置 2–8 个有序 `event/custom name` 步骤，基于 `sessionId` 在 SQL 中按时间序算各步转化与流失）。
  - [ ] 交付前端 `/projects/:id/tasks` 页面（任务成功率/耗时表 + 漏斗条形图）。
- **项目概览透明健康灯与 Webhook 告警**
  - [ ] 交付 `/projects/:id/overview` 完整版：基于项目可配置阈值（如 30 分钟无数据、JS 错误率 >1%、API 错误率 >3%、LCP P75 >4s）输出清晰**红/黄/绿健康状态与具体触发原因**，彻底取代黑盒评分；并展示核心流量/质量卡片、近期趋势与最新未解决错误 TOP 5。
  - [ ] 实现后台轻量告警巡检任务（每 5 分钟运行一次，带 `cooldown_minutes` 冷却防风暴），支持推送 **飞书 / 钉钉 / 企业微信 / 通用 Webhook JSON**，并提供“发送测试告警”按钮与投递历史表。
- **最终压测、灾备演练与精简文档**
  - [ ] 在 4C8G 限制容器中完成 200 eps 持续压测、TimescaleDB 压缩率实测与 13 个月查询压测。
  - [ ] 编写并演练在线热备脚本（`pg_dump -Fc` + SourceMap 同步）与破坏性 `pg_restore` 恢复演练（恢复后执行全量 `xatrun tests/api_regression -c 4 --redact-http` 验证业务读写 100% 正常）。
  - [ ] 编写最终 **4 份精简活文档**：根目录 `README.md`、`docs/development.md`、`docs/sdk-integration.md`、`docs/operations.md`（历史 v1.8 归档或清理，不再并行维护 130 篇文档）。

#### P5 最终投产 Go / No-Go 检查表

| 检查项 | 验收硬指标 | 验收方式 |
| --- | --- | --- |
| **写入吞吐与延迟** | 200 eps 峰值下 `POST /v1/events` p95 ≤ 30 ms，入库可见 ≤ 3 s，0 丢数 | 自动化压测 |
| **查询性能** | 20 项目首页、核心运营/质量看板、13 个月趋势 p95 ≤ 300 ms | 自动化压测 |
| **资源占用** | 4C8G 限制下 `app` + `postgres` 常驻总内存 ≤ 2 GiB | `docker stats` 实测 |
| **全栈自动化回归** | `pytest`（白盒/异步集成）+ `xat`（黑盒 API 回归与冒烟）+ Playwright（Chromium/Firefox/WebKit）全绿 | `ci.yml` + `release.yml` |
| **安全与权限** | CORS 精确白名单、真实 IP 限流生效、项目级 RBAC 与 `can_read_diagnostics` 撤权即时生效、零 `v-html` | `pytest` + `xat --redact-http` |
| **SourceMap 与告警** | 真实压缩项目 10 秒定位源码行；飞书/钉钉/企微 Webhook 真实收到告警 | 手工实测 |
| **零停服备份与发布** | CI 推镜像 → 生产机 `pull & up` 10 秒升级；在线 `pg_dump` 0 停服 + `pg_restore` 后 `xat` 回归通过 | 目标服务器实测 |
| **真实业务验证** | 至少 2 个真实内部项目持续接入运行 ≥ 7 天，产品与研发日常使用反馈正向 | Owner 签署 |

---

## 4. 非功能质量与代码卫生红线（全阶段持续检查）

| 指标 | 硬红线 | 检查手段 |
| --- | --- | --- |
| 单文件代码行数 | `.py` / `.ts` / `.vue` 均 **≤ 400 行** | PR Review / CI 脚本 |
| 后端静态质量 | `ruff check` + `ruff format --check` + `pyright` 零报错 | `ci.yml` |
| 前端契约同步 | OpenAPI 生成物与后端路由 100% 一致，零手写重复接口类型 | `ci.yml` diff 校验 |
| 前端样式统一 | 严禁裸 HTML `<table>` / 手写 `<dialog>` / `v-html` / 全局 `min-width` | ESLint + PR Review |
| SDK 包体 | `@frontend-insight/sdk` 核心包 ≤ 18 KiB gzip（不靠脆弱属性混淆） | `tsup` 构建门禁 |
| 定时/批写安全 | 任何单次 SQL 查询不得把 >2,000 行原始明细拉到 Python 内存做聚合 | 代码审查 + 慢查询日志 |

---

## 5. 分支、PR 与 AI 接力开发规范

### 5.1 分支与 PR 流程
1. 主开发分支：`v2-main`（待 P5 验收通过后替换或合入默认分支；历史 `refactor` 保留为只读归档参考）。
2. 每阶段从最新 `v2-main` 拉出阶段分支：`v2/p0-foundation`、`v2/p1-sdk-and-usage`、`v2/p2-errors-perf-pilot`、`v2/p3-runtime-diagnostics`、`v2/p4-sourcemaps`、`v2/p5-tasks-alerts-ga`。
3. 每个 PR 控制体量，描述仅需包含 5 项高价值内容（拒绝形式主义）：
   - 本批勾选完成的任务清单；
   - 新增/变更的数据库迁移与 API 路由；
   - `ci.yml` 通过记录（含 `pytest`、`xat` 黑盒回归与三浏览器 Playwright）；
   - 性能/资源实测数据（适用阶段）；
   - 最短人工复验步骤与遗留问题。

### 5.2 可直接复用的下一阶段启动提示词模板

每开始一个新阶段（以 P0 为例，后续替换为 P1–P5），可直接复制以下说明作为任务指令：

> 请基于 `docs/planning/v2-development-plan.md` 和 `docs/reviews/v2-audit-and-refactor-plan.md` 实施 **Frontend Insight v2.0 的 P0 阶段**。先核对当前目标分支最新提交，创建分支 `v2/p0-foundation`。严格遵守技术栈冻结（Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2.0 async + psycopg3 + Alembic + PostgreSQL 17/TimescaleDB + Vue 3 + Vue Query + Element Plus + Tailwind + ECharts；测试分层为 `pytest` 白盒/异步集成 + `xat` 黑盒 HTTP 回归与冒烟 + Playwright 三浏览器 E2E）与非目标清单（严禁引入 Kafka、ClickHouse、MySQL、公式 AST、四维评分引擎或任何非本阶段范围功能）。按 P0 实施清单逐项完成代码、迁移、自动化测试与 Docker/CI 骨架，确保单文件 ≤ 400 行、全部自动化门禁通过，并输出最短手工验收步骤供我确认后再合并。
