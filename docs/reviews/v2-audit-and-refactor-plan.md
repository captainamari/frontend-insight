# Frontend Insight 项目全面审计与 v2.0 重构方案（Python 后端版）

> **审计基线**：`refactor` 分支 @ `aad88a6`（覆盖 v1.8 R0–R8 全部模块、运行时诊断 D0–D7、PR #37 VPS 验证更新）  
> **技术路线**：**Python 后端（FastAPI + Pydantic v2 + SQLAlchemy 2 / psycopg3 + `symbolic` + `uv`）+ PostgreSQL 17/TimescaleDB 单库 + Vue 3 前端 + 精简 TS SDK**  
> **业务真实定位**：面向内网 Web 产品（如“弗物云”类 B 端/管理后台/大屏）的私有化运营分析与前端排障平台；**≤20 个项目、日事件量 ≤100 万、平均 20 events/s、峰值 200 events/s、1 名 Python 背景全栈开发者（AI 辅助）维护、单台 Linux VPS 部署**（依据 [requirements-v1.8.md](../product/requirements-v1.8.md#L985-L998)、[mvp-plan-v1.5.md](../planning/mvp-plan-v1.5.md#L35)）。  
> **配套逐批开发与验收计划**：见 [v2-development-plan.md](../planning/v2-development-plan.md)。

---

## 执行摘要（Executive Summary）

经过 4 个月（337 次提交、37 个 PR），当前 `refactor` 分支已膨胀至 **84,891 行核心代码（含配置脚本约 9.2 万行 + 2.37 万行 Markdown 文档）**、**51 张数据库表（MySQL 47 张 + ClickHouse 4 张）**、**6 个常驻生产容器（含 3 套独立有状态基础设施：MySQL 8.4 + ClickHouse 25.8 + Kafka 4.1.1）**、**15 GiB 内存硬门槛**，但截至审计基线，**v1.8 与 D7 仍处于发布 `No-Go` 状态**，且尚未在目标生产服务器完成真实上线（见 [v1.8-r8-results.md](../progress/v1.8-r8-results.md#L3)、[runtime-diagnostics-results.md](../progress/runtime-diagnostics-results.md#L652)）。

> [!CAUTION]
> **根本病因总结**：这不是单纯“写得不够好”，而是**四个结构性错配叠加**导致的熵增失控：
> 1. **产品范围错配**：把 4 个独立产品（Web 使用分析 + 可配置公式/版本化 BI 评分引擎 + 多阶段工作流/组织治理平台 + Sentry 级运行时诊断与 SourceMap 平台）硬塞进单人维护的内网项目，踩中了项目第一天在 [v1.3-review.md](v1.3-review.md#L12-L19) 里明确警告的反模式。
> 2. **技术栈与流量规模错配**：用面向日亿级吞吐的“MySQL + ClickHouse + Kafka”三件套，去扛 **平均 20 events/s** 的内网工具流量；不仅带来 9.875 GiB 常驻内存占用、全停服双库备份和跨库事务隐患，且 15/16 的 ClickHouse 查询实际绕过了主键、把 ClickHouse 当原始 Blob 库往 Node.js 内存拉 5 万行算。
> 3. **后端语言与维护者背景错配**：维护者本身是 Python 开发者，却引入了 NestJS 11 + TypeScript 6 + pnpm 11 + Fastify + KafkaJS + 裸 `mysql2` 后端体系，导致代码审查、深层排障和架构把关难度倍增（出现 11 个 ClickHouse client、连接池会话锁 Bug、伪 DI God File 等隐蔽架构腐化）。
> 4. **AI 高速生成 + 防御式治理过度叠加**：AI 让“加一个复杂抽象”的短期成本极低，导致系统堆叠了大量高治理成本但低业务回报的机制（不可变版本库、AST 公式、48h 双通道 Kafka 事务短引用、k=5 组织整族抑制、29 个历史阶段 CI 工作流、17 份 Playwright 配置），最终维护、部署与验收成本彻底压垮实际产出。

### 现状 vs. v2.0 重构目标核心对比

| 维度 | 当前 `refactor` 分支现状 | v2.0 重构目标（Python 后端版） |
| --- | --- | --- |
| **代码规模** | ~85,000 行代码 + 23,700 行文档 | **~12,000–18,000 行**（缩减 ~78%） |
| **后端技术栈** | Node 24 + TS 6 + NestJS 11 + 裸 `mysql2` + `kafkajs` | **Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2 / psycopg3 + `symbolic` + `uv`** |
| **有状态中间件** | 3 套（MySQL 8.4 + ClickHouse 25.8 + Kafka 4.1.1） | **1 套（PostgreSQL 17 + TimescaleDB）** |
| **生产常驻容器** | 6 个（`mysql`, `clickhouse`, `kafka`, `api`, `consumer`, `web`） | **2 个（`app` + `postgres`，外层可选 `caddy`）** |
| **数据库表规模** | 47 张 MySQL 表 + 4 张 ClickHouse 表（0 物化视图） | **14 张核心表 + 2 个连续聚合视图** |
| **最低硬件要求** | 8C / ≥15 GiB 内存 / 40 GiB 空闲盘（常驻上限 9.875 GiB） | **2C4G 起步，4C8G 充裕**（常驻 ~1–1.8 GiB） |
| **备份与升级** | 需全停服 + 等 Kafka 零延迟 + 两次全表外部排序 | **`pg_dump` 在线热备，0 停服**；镜像拉取 10 秒升级 |
| **发布方式** | 目标服务器现场 `git pull` + 单阶段无缓存 Docker 构建 | **CI 预构建多架构镜像推 GHCR，服务器仅 `pull & up`** |
| **CI / E2E 体系** | 29 个工作流（0 个在 PR/main 触发）、17 份 Playwright 配置 | **2 个工作流（`ci.yml` + `release.yml`）、1 份 Playwright 配置** |
| **SDK 形态** | 6 个碎片子入口、基础包距上限仅剩 1–15 字节、依赖脆弱混淆正则 | **2 个清晰入口（`core` + `diagnostics`），无脆弱属性混淆** |

---

## 第一部分：项目全栈深度审计（核心缺陷清单）

### 1.1 产品与演进轨迹审计：为什么 4 个月还没上线？

回顾提交历史与文档演进，项目经历了**两次剧烈的方向反转**：
1. **起初非常清醒（2026-07-19）**：[v1.3-review.md](v1.3-review.md#L61-L71) 明确移除了自定义指标引擎、健康度总分、SourceMap 管理、跳出率，并在 [第 5.3 节](v1.3-review.md#L181) 指出：**“Kafka 仅因组织已有且可运维而保留；若需要为本项目单独部署 Kafka，应改为接收服务异步批量写 ClickHouse。”** 结果 M0–M5 仅用 9 天就跑通了干净的 MVP。
2. **第一次膨胀（2026-08，v1.6 → v1.8 规范重写）**：外部指标字典与“弗物云”需求涌入，先做了 v1.7 后推倒重来改为 v1.8，一次性引入了 **AST 公式引擎、不可变版本快照、两套四维评分、多阶段工作流、组织目录 k=5 抑制、48 小时短引用、探针版本策略、外部 API/Prometheus、异常访问规则**。工期骤增至 73–104 开发日，代码飙升 3 倍；直到 9 月底 R4-C 阶段才提出“内部监测系统以快速开发、简化使用为原则”（[requirements-v1.8.md](../product/requirements-v1.8.md#L1292)），但最重的基础抽象已全部固化。
3. **第二次 180° 反转（2026-10，D0–D7 运行时诊断）**：R8 手工验收时发现——前期花了数千行代码做的“全链路脱敏、不采消息/正文/SourceMap”导致**真实 JS 错误根本无法排障**（甚至出现相对路径栈被解析成空数组，见 [runtime-diagnostics-development-plan.md](../planning/runtime-diagnostics-development-plan.md#L19-L28)）。于是 [ADR-021](../adr/ADR-021-runtime-diagnostics-and-access.md) 彻底推翻隐私前提，在旧脱敏管线上叠加了一整套平行原文诊断体系（双存储、权限能力、墓碑删除、SourceMap Worker、远程策略同步）。

**产品现状的致命反差**：
- 在 [canonical-names.json](../../packages/event-contract/canonical-names.json) 的 37 个规范指标中，仍有 **11 个处于 `partial` 或 `not_collected`**；在 [system-metric-catalog.ts](../../packages/server-core/src/system-metric-catalog.ts#L632-L768) 的 10 个评分输入项中，**7 个 R6 运营输入仍硬编码为 `not_collected`**。
- 异常访问规则（`abnormal_access`、`multi_ip`、`permission_denied`）完全未获真实业务审批且缺可信事实，上线即默认关闭（[v1.8-r8-results.md](../progress/v1.8-r8-results.md#L132-L133)）。
- 新建项目进入系统后，因为要走完“分析对象 → 指标草稿/激活 → 目标与工作日 → 评分模板激活 → 组织目录 + C07-A 覆盖声明 → 凑够 1000 PV/API/资源样本 + 过 24 小时延迟窗口”等繁琐门槛，**正常项目几乎全程满屏显示 `—`（不可用）**。

---

### 1.2 后端、数据链路与数据库核心缺陷

| 严重度 | 缺陷分类 | 代码实证与根因 |
| --- | --- | --- |
| **P0** | **ClickHouse 主键与分区剪枝大面积失效** | [001_v18_baseline.sql](../../infra/clickhouse/migrations/001_v18_baseline.sql#L61-L64) 定义 `PARTITION BY toYYYYMM(received_at)`、`ORDER BY (app_id, env, toDate(received_at), ...)`，但 **15/16 条查询**（[overview-facts.ts](../../packages/server-core/src/overview-facts.ts#L65)、[quality-facts.ts](../../packages/server-core/src/quality-facts.ts#L480)、[page-quality.ts](../../packages/server-core/src/page-quality.ts#L300) 等）仅按 `project_id` 过滤且缺少 `received_at` 下界，导致 ClickHouse 无法利用主键索引与分区剪枝。 |
| **P0** | **把 ClickHouse 当 Blob 仓库用，拉 5 万行进 Node 算** | 7 条核心查询路径均带 `LIMIT 50001` 将原始行和 `payload_json` 拉回 Node.js 逐行 `JSON.parse()` 聚合，单窗超过 5 万事件即直接报错失败；[quality-facts.ts](../../packages/server-core/src/quality-facts.ts#L365) 循环内存在 $O(N^2)$ 数组展开拷贝；[observability.ts](../../packages/server-core/src/observability.ts#L87) 使用 `SELECT *`；[analytics.ts](../../packages/server-core/src/analytics.ts#L148) 查项目列表竟无时间条件全扫 90 天原始表。 |
| **P0** | **90 天 TTL 与 13 个月查询契约自相矛盾** | 需求与 UI 提供“最近半年 / 最近 1 年 / 最长 13 个月”查询（[requirements-v1.8.md](../product/requirements-v1.8.md#L328-L336)），但 ClickHouse **0 物化视图、0 汇总表**，且 `raw_events` 写死了 `TTL received_at + INTERVAL 90 DAY DELETE`（[001_v18_baseline.sql](../../infra/clickhouse/migrations/001_v18_baseline.sql#L64)）——上线 90 天后，所有半年/1 年查询都会静默变空。 |
| **P0** | **同步 `ALTER TABLE DELETE` 死循环隐患** | [diagnostic-operations.ts](../../packages/server-core/src/diagnostic-operations.ts#L244-L265) 每 5 分钟查询 `diagnostic_deletions` 时**没有 `WHERE cleaned_at IS NULL`**，并对每条历史墓碑反复执行 `mutations_sync: "1"` 同步 ClickHouse 分区重写，数据量上来后会直接拖死 ClickHouse。 |
| **P0** | **24 小时延迟门禁导致当日质量指标全空** | [quality-facts.ts](../../packages/server-core/src/quality-facts.ts#L112-L119) 硬编码 `to > asOf - 86400000 ? "LATENESS_WINDOW_OPEN"`，只要查询截止时间在过去 24 小时内（即默认“最近 7 天”），所有质量指标全部置空；同时任意单条未登录 PV 或未闭合离开即整项目作废。 |
| **P0** | **Kafka 过度设计 + 已停维 `kafkajs` 事务暗坑** | 单机内网 20 eps 却自建 Kafka 4.1.1 KRaft，客户端使用早已停维的 `kafkajs@2.2.4`；为支撑 48 小时重复操作证明，[pipeline.ts](../../packages/server-core/src/pipeline.ts#L94-L150) 构造随机 `transactionalId` + 进程内单线程串行 `objectQueue`，引发事务控制记录 offset 卡死；[consumer/index.ts](../../apps/consumer/src/index.ts#L194-L409) 逐条重算 48h 证明、逐条同步写诊断、重试向无去重 `raw_events` 写重复行；为防原文留存被迫将全局 Kafka 保留期从 7 天砍到 24 小时。 |
| **P0** | **MySQL 事务内跨网络调 ClickHouse & 连接池锁 Bug** | [project-overview.ts](../../packages/server-core/src/project-overview.ts#L201-L232)、[business-analysis.ts](../../packages/server-core/src/business-analysis.ts#L71-L167) 持 MySQL `REPEATABLE READ` 事务跨网络查 ClickHouse，极易打满连接池；[migrations.ts](../../packages/database/src/migrations.ts#L115-L169) 在连接池上直接跑会话级 `GET_LOCK`/`RELEASE_LOCK`，释放可能落在不同连接；ClickHouse 迁移完全无锁。 |
| **P1** | **Nginx 代理下限流失效 & CORS 反射漏洞** | [m5.conf](../../infra/nginx/m5.conf#L44-L63) 未透传 `X-Forwarded-For` 且 [main.ts](../../apps/api/src/main.ts#L13) `trustProxy: false`，导致所有客户端共享一个 Nginx 容器 IP 限流桶（600 req/min 归全项目共享），且任意 IP 可锁死任意管理员邮箱；[ingestion.controller.ts](../../apps/api/src/ingestion.controller.ts#L29-L38) 在校验白名单前无条件反射 `Access-Control-Allow-Origin`。 |
| **P1** | **SourceMap 无缓存每读起 Worker + 本地卷不可扩展** | [sourcemaps.ts](../../packages/server-core/src/sourcemaps.ts#L251-L520) 每次查看错误都新起 `worker_threads` 重读磁盘、重算 SHA-256、重验 10 万条 VLQ 段（并发上限 2 且无队列），单次详情调用 `authorize()` 5–7 次；上传配额统计未过滤已删除项导致配额泄漏 90 天；上传需把整份 JS base64 传上来算完哈希即丢弃。 |
| **P1** | **架构腐化：无 ORM、God File、伪 NestJS DI** | 裸写 `mysql2` 导致 [mysql-store.ts](../../packages/server-core/src/mysql-store.ts) 膨胀至 **2,323 行**，[metric-library.ts](../../packages/server-core/src/metric-library.ts) **1,849 行**，58 个核心文件全平铺在 `server-core/src`；NestJS 仅注册 1 个 God Provider [core.service.ts](../../apps/api/src/core.service.ts#L61-L175)，内部竟实例化了 **11 个独立 `@clickhouse/client`**；RBAC 拦截在 8 个 Controller 反复复制，且非全局 admin 的项目 `owner`/`admin` 实际无法执行任何写操作（[projects.controller.ts](../../apps/api/src/projects.controller.ts#L526)）；881 行手写 [generate-types.mjs](../../packages/event-contract/scripts/generate-types.mjs) 抹掉了所有事件 `payload` 区分联合类型，跨包改写其他包文件。 |

---

### 1.3 前端与 Web Tracker SDK 核心缺陷

#### 前端 (`apps/web`, 17,240 LOC)
1. **严重巨型单文件组件**：仅 4 个文件（[MetricsView.vue](../../apps/web/src/views/MetricsView.vue) 1,978 行、[MetricLibraryPanel.vue](../../apps/web/src/components/MetricLibraryPanel.vue) 1,960 行、[BusinessAnalysisView.vue](../../apps/web/src/views/BusinessAnalysisView.vue) 1,206 行、[ScoreManagementPanel.vue](../../apps/web/src/components/ScoreManagementPanel.vue) 998 行）就占全前端 **36% 代码量**。
2. **UI 体系严重分裂**：安装了 `element-plus` 与 `echarts`，但 32 个 `.vue` 中仅 9 个用 Element Plus，其余 23 个手写 27 张裸 `<table>` 和 `window.confirm`；弹窗/抽屉并存 4 套实现（`<el-dialog>`、`<ElDrawer>`、原生 `.showModal()`、手写 `<dialog open>` 假遮罩）；`echarts` 仅被 1 个组件使用，雷达图、趋势折线图、DAG 全是手写 `<svg>`；1,419 行 [styles.css](../../apps/web/src/styles.css) 中 **56%（61/109）类名已成死代码**，还硬编码了 `min-width: 1080px`，且多处引用了未定义的 CSS 变量（如 `--text-secondary`）。
3. **无服务端状态管理导致的请求风暴与竞态**：缺少 `@tanstack/vue-query` 和 Pinia，[router.ts](../../apps/web/src/router.ts#L75-L112) 在每次 query 参数变化时都阻塞请求 `/access`；[api.ts](../../apps/web/src/api.ts#L44-L58) 并发 401 刷新无去重互斥，旋转 token 下会直接把用户踢下线；前端手写 ~1,000+ 行重复响应 DTO（`MetricDefinition` 重复定义了 4 遍）。
4. **高频轮询与反直觉 UX Bug**：
   - [DiagnosticDetail.vue](../../apps/web/src/components/DiagnosticDetail.vue#L220-L253) 与 [DiagnosticSearch.vue](../../apps/web/src/components/DiagnosticSearch.vue#L44-L65) **每 1 秒持续轮询后端**，含 SourceMap 时甚至每秒整包重拉并重渲染代码块；且监听 `window.blur`——**用户一切换到 IDE 或 DevTools，页面刚打开的错误详情和搜索词立刻被清空**！
   - [ScoreManagementPanel.vue](../../apps/web/src/components/ScoreManagementPanel.vue#L534-L541) 仍链接到 R8 已删除的路由名 `operational-config`，点击即路由报错；[SettingsView.vue](../../apps/web/src/views/SettingsView.vue#L244-L251) 并发刷新可能静默丢弃一次性明文外部 Token。

#### Web Tracker SDK (`packages/web-tracker`, 5,056 LOC)
1. **Firefox 错误堆栈全毁**：[errors.ts](../../packages/web-tracker/src/errors.ts#L4-L55) 用 `Object.getOwnPropertyDescriptor(new Error(), "stack")?.get` 识别原生栈 getter，这只对 V8 有效；Firefox 的 `stack` 定义在 `Error.prototype` 上，导致**所有 Firefox 错误栈全部变成 `"[unreadable]"`**（因 CI 从未跑真实 Firefox 漏检）。
2. **内网非 HTTPS 与沙箱环境直接崩溃失效**：[tracker.ts](../../packages/web-tracker/src/tracker.ts#L60) 等多处无条件调用 `crypto.randomUUID()`，内网纯 HTTP 站点（`isSecureContext === false`）直接抛 `TypeError`；[runtime.ts](../../packages/web-tracker/src/runtime.ts#L11-L12) 在 `try/catch` 外直接访问 `window.localStorage`，受限 iframe/隐私模式直接让整个 SDK 降级为 noop。
3. **仅剩 1–15 字节的体积死胡同 & 双套重复采集器**：为死守 12,288 B gzip 基础包上限，[build-bundle.mjs](../../packages/web-tracker/scripts/build-bundle.mjs#L7-L26) 靠 40 个标识符的手工 `mangleProps` 正则硬挤（历史上已经误混淆过契约字段），且已拆出 6 个互相依赖的子入口；实际启用完整能力仍需下载 **30.2 KiB gzip**。同时基础包的 [observability.ts](../../packages/web-tracker/src/observability.ts) 与 `./quality` 的 [quality.ts](../../packages/web-tracker/src/quality.ts) 两套错误/性能监听并存，配置不当会重复上报。
4. **主线程序列化热点与可靠投递缺陷**：[tracker.ts](../../packages/web-tracker/src/tracker.ts#L930-L949) 拆批存在 $O(N^2)$ `JSON.stringify`；[console.ts](../../packages/web-tracker/src/console.ts#L232) 每次 `console.*` 都序列化整个环形缓冲区；`429/408` 状态码被当作永久 4xx 直接丢弃（[tracker.ts](../../packages/web-tracker/src/tracker.ts#L1049)）；`destroy()` 在并发 flush 时丢失最终 `page_leave`。

---

### 1.4 部署、基础设施与 CI/CD 运维痛点

1. **生产机源码构建 + 单阶段臃肿镜像**：[app.Dockerfile](../../infra/docker/app.Dockerfile#L1-L15) 先 `COPY . .` 再 `pnpm install`（零层缓存），未做多阶段构建，直接把 Playwright、Vitest、ESLint、TypeScript 6、全部测试和文档打包进生产镜像，且 [scripts/production](../../scripts/production#L258-L259) 在目标生产服务器现场编译，构建时抢占线上数据库内存并强依赖服务器外网访问 npm/Docker Hub。
2. **三层历史 Compose 叠加 + 15 GiB 内存硬门槛**：生产编排硬拼 `m2-m4.compose.yml` + `m5.compose.yml` + `production.compose.yml` 三份文件，常驻内存限额 **9.875 GiB**，[scripts/production](../../scripts/production#L175-L186) 要求主机 Docker 可见内存 ≥15 GiB、工作区与 Docker 数据盘各 ≥20 GiB；CI 在 2 GiB 限制下已经出现过未根治的 `CLICKHOUSE_241` OOM（[v1.8-r8-results.md](../progress/v1.8-r8-results.md#L86)）；连续诊断流量在 14 天保留下未压缩投影高达 **480 GB–4.8 TB**，与目标机 42 GiB 可用磁盘严重失配（[runtime-diagnostics-results.md](../progress/runtime-diagnostics-results.md#L673)）。
3. **高摩擦运维细节**：
   - 全流程 `sudo` + 写死 `GID 10001` 文件权限 + ClickHouse 魔改 `entrypoint` 读密文 + `kafka-init` root `chown` hack；
   - **每次 `backup` / `restore` / `rollback` 都必须全停服**，再对每张 ClickHouse 表做**两轮 `ORDER BY tuple(*)` 全表外部排序**（[scripts/production](../../scripts/production#L327-L357)）；
   - [m5.conf](../../infra/nginx/m5.conf#L12) 与生产指南外层 Nginx 示例均配置 `error_log /dev/null`，运维完全失明，且外层 TLS 示例漏配 `client_max_body_size 4500000` 导致大 SourceMap 上传直接 413；
   - [scripts/dev](../../scripts/dev#L85-L97) 在非 ARM64 机器上默认直接报错拒跑；前沿工具链（Node 24 / TS 6.0.2 / pnpm 11.15.1 / ESLint 10）持续引发宿主机与本地 launcher 兼容摩擦。
4. **CI 与测试配置极度失控**：29 个 GitHub Actions 文件（3,762 行 YAML），**0 个在 `pull_request` 或 `main` 自动触发**，28 个无任何依赖/浏览器/镜像缓存；[publish-vps-validated.yml](../../.github/workflows/publish-vps-validated.yml) 甚至写死了单个 commit SHA；根目录外还散落着 17 份几乎重复的 Playwright 配置。

---

## 第二部分：功能实用性审计与优先级重排

> [!IMPORTANT]
> **评审原则**：面向 **≤20 个内部 Web 项目**，先回答“**一线产品、研发、负责人每周真正会打开看什么**”，把 20% 创造 80% 实际价值的功能做成极致稳定好用，果断切除“开发成本极高、维护极重、用户配置不动、平时没人看”的过度设计。

### 2.1 全量功能实用性评审矩阵

| 功能域 / 特性 | 当前投入/复杂度 | 实际使用频率与价值 | 优先级 | 重构处置建议 |
| --- | --- | --- | --- | --- |
| **项目管理 & 接入引导**（项目 CRUD、`appId`、Origin 白名单、一键接入代码、测试事件验证链路通不通） | 低 | **极高**（没有顺畅接入一切归零） | **P0** | **保留并简化**：新建项目 1 分钟拿到代码片段并点“发测试事件”立刻看到入库，支持 `prod/staging/dev` 环境切换。 |
| **用户认证 & 简明权限**（本地登录、项目成员授权、管理员/普通成员/诊断原文查看权限） | 低 | **极高** | **P0** | **保留并修复**：修复项目级 `owner/admin` 写权限形同虚设的 Bug；保留 `can_read_diagnostics` 控制原文可见性；增加管理员创建/重置用户界面；预留 OIDC/SSO 字段。 |
| **基础流量与页面运营**（PV、UV、会话数 VV、DAU/WAU/MAU、有效停留时长、小时分布、跳出率、页面排行与趋势、多时间窗 7d/30d/90d/半年/1年） | 中 | **极高**（产品/运营/负责人最核心诉求） | **P0** | **保留并统一口径**：UV 明确区分“已登录用户”与“匿名访客”并列展示，不再在不同页面用两套暗口径；靠 TimescaleDB 小时/天级连续聚合视图真正支撑 13 个月毫秒级查询。 |
| **功能模块与页面归类**（功能模块 CRUD、页面路由归一化绑定模块、模块维度汇总趋势、未归类路由一键纳管） | 低 | **高**（大屏/管理后台按模块看数据很实用） | **P0** | **保留并砍掉 SCD-2 重版本**：取消 `module_revisions`/`page_definition_revisions` 复杂时间窗口关联，改为普通配置表 + 审计日志；未归类页面自动列出供一键绑定。 |
| **前端错误监控与运行时诊断**（JS/Promise/Vue/React/资源/API 报错、指纹聚类、原文消息与堆栈、console 上下文、失败请求摘要与正文、搜索与复制证据） | 中高 | **极高**（研发每天排障刚需） | **P0** | **核心保留并大修**：合并双套采集器、修好 Firefox 栈与非 HTTPS 兼容、取消 1 秒轮询与失焦清空、用 PG JSONB/trgm 索引替代 32MB 内存扫描；控制诊断保留期（默认 14 天）与每日单项目存储配额熔断。 |
| **前端核心性能监控**（LCP/INP/CLS/FCP/TTFB 分位数、API 耗时与慢接口 TOP、错误率、数据链路新鲜度状态） | 中 | **高**（定位慢页面/慢接口很实用） | **P0** | **保留并去掉 24h 锁**：直接聚合真实分母与分位数，**移除 24 小时延迟窗口锁定**与单条异常整项目作废规则，改为直接展示当前值 + 样本量弱提示。 |
| **SourceMap 上传与源码定位**（CLI 批量上传、服务端缓存映射、展示原始代码行与上下文） | 中 | **高**（生产压缩代码排障刚需） | **P1** | **保留并重构实现**：CLI 支持 `--dir` 批量直传 `.map`（不再传 JS、不用 base64）；Python 后端使用 Sentry 官方 Rust 轮子 `symbolic` + 内存 LRU 缓存，支持按版本自动清理。 |
| **轻量关键任务 / 漏斗追踪**（显式 SDK `trackEvent` / `startTask` → `succeed/fail` 统计成功率与耗时 P50/P90） | 低 | **中高**（跟踪关键业务操作如“模型下载/报表导出”） | **P1** | **大幅降维简化**：去掉 20 步复杂状态机、5 种触发器、`sessionStorage` 32 实例持久化、脆弱 CSS 选择器监听，收敛为**简洁的事件漏斗 + 显式任务耗时/终态 API**，代码量减少 85%。 |
| **项目概览与透明健康灯**（项目卡片列表、概览指标卡、关键趋势、简单阈值告警状态） | 中 | **中高**（负责人快速巡检） | **P1** | **去玄学化简化**：去掉复杂的两层加权四维评分引擎、70% 叶子覆盖门禁、1000 样本锁死；改为**透明可配置的红/黄/绿规则健康灯**（如 JS 错误率 >1% 或 LCP P75 >4s 或 30 分钟无上报即告警），一眼看懂原因，不再满屏 `—`。 |
| **基础告警通知**（错误突增、链路中断推送钉钉/飞书/企微/Webhook） | 低 | **高**（现状竟然没做外部通知，只能人工刷页面！） | **P1** | **建议新增（高性价比）**：内网运维系统最实用的是异常主动推送 Webhook + 冷却去重，价值远超复杂公式引擎。 |
| **只读指标导出 API / Prometheus** | 低 | **中低**（仅当公司已有 Grafana/大盘集成时有用） | **P2** | **延后按需开放**：如确实要接公司 Prometheus，仅暴露 1 个标准 `/metrics` 低基数端点即可，无需一整套接口管理后台与多凭证表。 |
| **部门/角色简单分布统计** | 低 | **中低** | **P2** | **大幅简化后延后**：若业务方真要看“哪部门用得多”，直接允许 SDK 上报脱敏后的 `deptId`/`roleId` 或后端查一张简单映射表即可；**彻底砍掉**版本化 JSON 上传、k=5 整族日历抑制、C07-A 全量覆盖声明。 |
| **自定义业务指标 AST 公式引擎 + 不可变版本库 + 血缘 DAG + 历史试算** | **极高**（~1.2 万+行代码，占全仓近 1/3！） | **极低**（内部 ≤20 个项目几乎无人编写公式与管理草稿/激活/回滚） | **❌ 砍掉** | **彻底移除**：所有核心指标用代码清晰维护并统一展示口径说明，用户仅需配置“展示哪些卡片”和“告警阈值”。未来若真出现 3 个以上跨项目自定义需求，直接加标准后端指标只要半天。 |
| **双套四维运营/质量评分版本管理向导**（4 步向导、双写表+JSON、预检、历史试算快照） | **极高** | **低**（配置门槛太高，黑盒总分无法指导具体行动） | **❌ 砍掉** | **彻底移除**：由 P1“透明规则健康灯 + 核心指标面板”替代。 |
| **48 小时双通道 Kafka 事务短引用（`repeated_operation_rate`）** | **极高**（Kafka 事务生产者 + 专用 topic + 2 张 CH 表 + 独立签名后端） | **极低**（几乎没人为了算 24h 重复操作额外搭签名后端） | **❌ 砍掉** | **彻底移除**。 |
| **表单字段级效率（`form_efficiency`）、列表行分桶渲染（`list_render_duration`）、白屏 DOM 探针（`blank_screen_rate`）** | 中高（强入侵业务代码） | **极低**（接入成本高，落地率极低） | **❌ 砍掉** | **移除专用协议**：特殊场景直接用通用 `trackEvent(name, props)` + `trackTiming(name, ms)` 解决。 |
| **异常访问检测（`abnormal_access` / `multi_ip` / `permission_denied`）** | 中（审批流 + 规则快照） | **极低**（安全审计属于网关/IAM 职责，前端埋点不可信，且至今 0 审批） | **❌ 砍掉** | **彻底移除**。 |
| **探针版本策略治理与远程诊断策略实时同步**（`probe_policies`、`./policy` 60 秒轮询 + 健康心跳锁表） | 中 | **极低**（内部 20 个项目通过 npm/CDN 发版即可） | **❌ 砍掉** | **大幅降级**：改为 SDK 初始化参数配置采样率/诊断开关；服务端仅保留项目级总开关和每日配额防刷保护。 |

---

## 第三部分：面向 Python 维护者的技术栈选型与部署设计

### 3.1 为什么后端选 Python（对比 Node.js + TS 的客观评估）

| 评估维度 | Python 后端（FastAPI + Pydantic v2 + SQLAlchemy 2 / psycopg3） | Node.js + TS 后端（Fastify/Hono + Drizzle + Zod） |
| --- | --- | --- |
| **维护者掌控力（第一权重）** | **极高**：你是 Python 开发者，可一眼审出 AI 代码中的 SQL/事务锁/异步阻塞缺陷，排障效率高数倍 | 中低：陌生生态下容易积累隐蔽架构债（如现有 11 个 CH Client、连接池锁 Bug） |
| **数据契约与 OpenAPI** | **原生一体**：Pydantic v2（Rust 底层）同时提供入参校验 + OpenAPI 3.1，前端一键 `openapi-typescript` 生成全套 TS 类型，彻底消灭手写 DTO | 需拼装 Zod + OpenAPI 插件，且面临 TS/Zod/pnpm 大版本演进摩擦 |
| **吞吐与延迟（20–200 eps）** | 批量上报下仅 1–50 req/s；FastAPI + `uvloop` + `orjson` 单进程轻松扛 1,500+ req/s，接收延迟 ~3–8 ms，远低于 100 ms 预算 | 裸吞吐高 2–4 倍，但本项目完全用不到这层余量 |
| **SourceMap 源码解析** | 使用 Sentry 官方 Rust 轮子 **`symbolic`**（PyPI 提供预编译 `manylinux` / macOS wheel），释放 GIL、支持 `SourceMapCache`，性能与兼容性不逊于甚至优于 JS 库 | 直接复用 `@jridgewell/trace-mapping` |
| **跨端代码共享（主要权衡）** | 后端（Python）与 SDK/前端（TS）为双语言，不能直接 `import` 代码；通过 **FastAPI OpenAPI → 前端 TS 客户端** + **极简 6 事件 JSON Schema → SDK 契约测试** 化解 | 全仓单语言共享 Zod Schema 与纯函数 |
| **扩展潜力** | 未来若做异常统计、自动归因或 AI 诊断助手，Python 是天然主场 | 偏 Web I/O |

### 3.2 架构对比：6+ 容器三套中间件 → 2 容器单库极简架构

```mermaid
flowchart LR
    subgraph Before["现状架构（6+ 容器，9.875 GiB 内存上限，3 套有状态服务）"]
        B_SDK["Web SDK（6 子入口）"] --> B_NGX["Nginx Web"]
        B_NGX --> B_API["NestJS API（11 个 CH Client）"]
        B_API --> B_KAFKA["Kafka 4.1.1 KRaft（2G）"]
        B_API --> B_MYSQL["MySQL 8.4（2G，47 表）"]
        B_KAFKA --> B_CON["Consumer 进程（1G）"]
        B_CON --> B_CH["ClickHouse 25.8（4G，0 汇总表）"]
        B_CON --> B_MYSQL
        B_API --> B_CH
        B_API --> B_DISK["本地 SourceMap 卷"]
    end

    subgraph After["v2.0 目标架构（2 容器，~1.5 GiB 内存，1 套有状态服务）"]
        A_SDK["Web SDK（core + diagnostics）"] --> A_APP["App 容器（Python FastAPI 单进程 + 静态 Web + asyncio 批写器 + 定时任务）"]
        A_APP --> A_PG["PostgreSQL 17 + TimescaleDB（元数据 + 分区事件 + 连续聚合 + JSONB 诊断）"]
        A_APP --> A_SM["SourceMap 持久卷 / S3 抽象（symbolic + LRU 缓存）"]
    end
```

### 3.3 各层最终锁定技术栈

1. **数据库与消息队列（单库扛全部）**：**`PostgreSQL 17 + TimescaleDB`**（`timescale/timescaledb:latest-pg17`）
   - **彻底移除 Kafka**：应用进程内 `asyncio.Queue` 有界批量缓冲（每 1 秒或每 500 条通过 `psycopg` 异步 **`COPY`** 批量写入 PG，进程 `SIGTERM` 优雅刷盘），单进程即可写入 10,000–30,000 rows/s，可见延迟降至 **1–2 秒**。
   - **彻底移除 MySQL + ClickHouse 双库**：元数据与事件明细同库强一致；Hypertable 按天自动分片，过期 `drop_chunks` 毫秒级释放空间（彻底根治 ClickHouse 同步 `ALTER TABLE DELETE` 死循环）；列式压缩获得 85%–95% 压缩率；**Continuous Aggregates（连续聚合视图）** 让 13 个月趋势查询毫秒级返回，彻底解决 90 天 TTL 矛盾；`JSONB` + `GIN`/`pg_trgm` 原生支撑诊断全文检索。
   - **未来演进边界**：仅当真实流量突破 **500 万–1,000 万事件/天** 时，才沿后端 `EventRepository` 抽象接口把事件表切向 ClickHouse（直写 `async_insert`，仍不盲目引入 Kafka）。
2. **后端（Python 3.12）**：
   - 工具链：**`uv`**（包管理与 `uv.lock`）+ **`ruff`**（lint + format）+ **`mypy`/`pyright`**。
   - **三层测试金字塔**：
     - 白盒单测与进程内异步 DB 集成：**`pytest` + `pytest-asyncio` + `httpx`**（支持 `async/await`、参数化矩阵、事务自动回滚，2 秒反馈）；
     - 黑盒 HTTP 业务回归与容器发布冒烟：**`xat`**（自研 `captainamari/xat >= 0.7.0`，方法级子进程隔离、超时强杀、`JsonTemplateProvider + OMIT` 契约负向、`wait_until` 异步收敛轮询、`--redact-http` 脱敏失败现场、`--tag smoke` + JUnit XML），彻底替代旧仓库 15 个散装集成/冒烟脚本；
     - 浏览器端采集与核心 UI 闭环：**`Playwright`**（Chromium + Firefox + WebKit 三浏览器）。
   - Web 与契约：**`FastAPI`** + **`Pydantic v2`** + **`pydantic-settings`** + **`orjson`** + **`uvicorn[standard]`**（内置 `uvloop` + `httptools`，起步 **`--workers 1`**，零多进程锁冲突，无需 Redis/Celery）。
   - 数据访问：**`SQLAlchemy 2.0 (async)`** + **`psycopg[binary,pool]`**（v3 原生异步 + `COPY`）+ **`Alembic`**。
   - 安全与 SourceMap：**`PyJWT`** + **`pwdlib[argon2]`**；**`symbolic`**（Sentry 官方 Rust wheel）+ **`cachetools`**（LRU 缓存）+ `asyncio.to_thread()`。
3. **前端（Vue 3，彻底统一工程规范）**：
   - **Node.js 22 LTS + pnpm 10 + TypeScript 5.8 + Vue 3.5 + Vite 6 + Vue Router 4**。
   - **Pinia**（仅存登录态与当前项目上下文）+ **`@tanstack/vue-query`**（统一请求缓存、刷新、防竞态与取消，根治导航守卫风暴与手写 `AbortController`）。
   - **全站统一 Element Plus + Tailwind CSS v4**（禁用裸 `<table>` 与手写 `<dialog>`，彻底删除 1,419 行全局 `styles.css` 与 `min-width: 1080px`）；**统一 `<AppChart>` 封装 ECharts**（删除所有手写 `<svg>` 图表）。
   - **`openapi-typescript` + `openapi-fetch`**：直接读取 FastAPI `/openapi.json` 自动生成全套前端类型与请求客户端，零手写重复 DTO。
4. **Web Tracker SDK（TypeScript + `tsup`）**：
   - 收敛为 **2 个入口**：`@frontend-insight/sdk`（核心包，合理预算 **≤18 KiB gzip**，废除脆弱的 `mangleProps` 正则，统一错误提取器 + 官方 `web-vitals`）和 `@frontend-insight/sdk/diagnostics`（可选 `console` / 受控 `fetch` & XHR / 面包屑 / SourceMap 构建标识）。
   - 彻底修复 Firefox `Error.prototype.stack` 读取、内网 HTTP UUID 降级、storage `try/catch` 封装、`429/408` 退避重试、$O(N)$ 增量字节预算。

### 3.4 Python 架构专属部署改造方案

1. **单一 3 阶段 Dockerfile（关键：**必须用 Debian `slim`，绝不用 `alpine`！**）**：
   - **Stage 1 (`node:22-slim`)**：构建 `apps/web` 与 `packages/sdk`，产出静态 `dist/`（Node 不进运行镜像）。
   - **Stage 2 (`ghcr.io/astral-sh/uv:python3.12-bookworm-slim`)**：先仅拷贝 `pyproject.toml` + `uv.lock` 运行 `uv sync --frozen --no-dev --no-install-project`（100% 命中层缓存；**生产镜像不安装 `pytest`/`xat` 等 dev 依赖，构建期也无需任何私有 `xat` 密钥**），再拷贝 `apps/server/`。
   - **Stage 3 (`python:3.12-slim`)**：基于 glibc 的 Debian slim，直接秒装 `symbolic`、`psycopg[binary]`、`orjson`、`pydantic-core` 的 `manylinux` 预编译 wheel（无须编译 Rust/C 扩展）；仅拷贝 `.venv`、后端源码和静态前端资源，非 root 用户运行，镜像约 **200 MB**。
2. **2 容器生产编排 + 可选外层 Caddy**：
   - `app` 容器由 FastAPI 直接托管 API、前端 SPA 静态文件及 `/sdk/tracker.js`（不再维护容易丢头的内层 Nginx）；Uvicorn 开启 `--proxy-headers --forwarded-allow-ips="*"` 还原真实客户端 IP。
   - `postgres` 容器运行 `timescale/timescaledb:latest-pg17`（4C8G 主机分配 1–1.5 GiB 内存上限即可）。
   - 外层使用 15 行 `Caddyfile`（或公司现有外层 Nginx）终结 HTTPS，并明确给 SourceMap 上传路径设置 `20 MiB` 请求体上限，**严禁配置 `error_log /dev/null`**。
3. **极简迁移、配置、发布与在线热备**：
   - **迁移**：容器入口通过 PostgreSQL Session Advisory Lock 串行执行 `alembic upgrade head`，成功后再 `exec uvicorn`。
   - **密钥**：单机部署使用仓库外 `chmod 600 .env` + `pydantic-settings`（同时兼容 `*_FILE`），彻底告别 `sudo` + `GID 10001` 权限脚本。
   - **发布**：GitHub Actions `release.yml` 构建多架构镜像推 GHCR/私有仓，并在 Runner 上启动 2 容器栈执行 `xatrun tests/api_regression --tag smoke -c 4 --redact-http` 作为发布冒烟门禁；目标 Ubuntu 22.04 服务器**不装 Python/Node/git、不拉源码**，仅放 `docker-compose.yml` + `.env`，升级只需 `docker compose pull && docker compose up -d`。
   - **备份**：宿主机每日 `cron` 执行 `pg_dump -Fc` **在线热备（0 停服）**，彻底告别全停服 + 双轮 ClickHouse 外部排序。

---

## 第四部分：精简架构蓝图与资产处置总览

### 4.1 精简后的仓库目录结构

```text
frontend-insight/
├── apps/
│   ├── server/                 # Python 3.12 + FastAPI 模块化单体（uv 管理）
│   │   ├── pyproject.toml
│   │   ├── uv.lock
│   │   ├── alembic/            # PostgreSQL + TimescaleDB 前向迁移
│   │   ├── src/insight/
│   │   │   ├── core/           # config / db / security / rate_limit / logging
│   │   │   ├── models/         # SQLAlchemy 2.0 模型（14 张核心表）
│   │   │   ├── schemas/        # Pydantic v2 请求/响应契约（导出 OpenAPI）
│   │   │   ├── modules/        # auth / projects / ingestion / analytics / errors / diagnostics / sourcemaps / tasks / alerts
│   │   │   └── jobs/           # asyncio 批量刷盘器、告警巡检、过期清理
│   │   └── tests/              # pytest + httpx 白盒单测与进程内异步 PG 集成测试
│   └── web/                    # Vue 3 + Pinia + Vue Query + Element Plus + Tailwind + ECharts
│       └── src/
│           ├── api/            # openapi-typescript 自动生成客户端
│           ├── layouts/        # 统一左右框架
│           ├── pages/          # 5 个一级模块（全部项目 / 概览 / 运营分析 / 质量诊断 / 任务与设置）
│           └── components/     # 可复用组件（单文件严控 ≤400 行）
├── packages/
│   ├── contract/               # 极简 6 事件 JSON Schema（SDK 与 Python 后端共同校验）
│   └── sdk/                    # TypeScript + tsup（core + diagnostics 双入口 + 最小 Demo）
├── tests/
│   └── api_regression/         # xat 黑盒 HTTP 业务回归、契约模板（contracts/）与发布冒烟
├── tools/
│   └── sourcemap-cli/          # 批量目录上传 CLI（Node 或 Python 单文件均可）
├── deploy/
│   ├── Dockerfile              # 3 阶段构建单一 app 镜像（Python 后端 + Vue 静态产物）
│   ├── docker-compose.yml      # 2 容器生产编排（app + timescaledb）
│   ├── docker-compose.dev.yml  # 本地开发 1 容器依赖（仅 timescaledb）
│   └── Caddyfile.example       # 外层自动 HTTPS 反代示例
├── e2e/                        # 1 份 playwright.config.ts + Chromium/Firefox/WebKit 回归
└── .github/workflows/          # 仅 ci.yml + release.yml 2 个工作流
```

### 4.2 现有 4 个月代码资产的处置清单

| 处置分类 | 具体模块与现有文件 | 说明 |
| --- | --- | --- |
| **直接提炼复用（前端/SDK/算法思想）** | • 安全词法高亮渲染器（零 `v-html`）：[diagnostic-code.ts](../../apps/web/src/diagnostic-code.ts)、[DiagnosticCodeBlock.vue](../../apps/web/src/components/DiagnosticCodeBlock.vue)<br>• 多浏览器堆栈解析规则（转写为 Python）：[error-stack.ts](../../packages/server-core/src/error-stack.ts)<br>• 错误指纹归一化算法（转写为 Python）：[consumer/index.ts](../../apps/consumer/src/index.ts#L64-L103)<br>• 页面可见时长分段与路由归一化状态机：[tracker.ts](../../packages/web-tracker/src/tracker.ts)<br>• Refresh Token 旋转与权限隔离设计：[auth.ts](../../packages/server-core/src/auth.ts) | 过去 4 个月最值钱的业务语义沉淀，清洗后迁入 v2.0。 |
| **用 Python + 新架构重写** | • Ingestion 批写与查询聚合（Python FastAPI + `psycopg COPY` + TimescaleDB 连续聚合）<br>• SourceMap 解析与批量上传（`symbolic` Rust wheel + LRU 缓存 + multipart 直传）<br>• 黑盒接口回归与冒烟（统一迁至 **`xat`**，替代旧 `m5/m6/m8-http-smoke.mjs` 与 12 个 `*-integration.ts`）<br>• Web SDK（合并为 `core` + `diagnostics`，修复 Firefox/HTTP/storage 缺陷）<br>• Vue 管理端（Vue Query + Tailwind + 统一 Element Plus/ECharts，按 ≤400 行拆分） | 旧实现债台高筑且语言不匹配，重写比修补更干净、更快。 |
| **果断废弃删除** | • 公式 AST 引擎、指标版本库、血缘 DAG、四维评分向导（`formula.ts`, `metric-library.ts`, `score-*.ts`, `MetricsView.vue`, `MetricLibraryPanel.vue`, `ScoreManagementPanel.vue`）<br>• 48h 重复操作双通道与 Kafka 事务（`repeated-*.ts`, `object-reference*.ts`, `apps/consumer`）<br>• 组织目录 k=5 与 C07-A 声明（`organization-*.ts`, `usage-source.ts`）<br>• 异常访问规则、探针策略、远程诊断策略轮询（`policy.ts`, `DiagnosticSettings` 策略部分）<br>• 29 个历史 CI、16 份阶段 Playwright 配置、M0–M8 历史脚本与 130 篇冗余文档 | 一次性卸掉 ~6.5 万行最大历史包袱。 |

### 4.3 详细分阶段开发与验收计划

完整的 **P0–P5 六阶段逐项任务清单、冻结数据模型（14 张表）、事件契约 v4、API 与权限矩阵、私有 `xat` 仓库 Deploy Key / 私有源集成指南、性能硬红线、人工验收步骤、Stop 条件以及 AI 接力开发提示词**，请直接查阅配套文档：
- 详细逐批开发与验收计划：[v2-development-plan.md](../planning/v2-development-plan.md)
