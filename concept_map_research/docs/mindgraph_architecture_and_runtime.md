# MindGraph 平台架构与运行机制记录文档

> **调研对象**：`MindGraph-main`（版本 `v5.180.295`）  
> **文档目标**：客观记录 MindGraph 平台本身的整体架构、前后端启动与运行机制、核心数据流、持久化/缓存、多 LLM 调度底座及 Vue Flow 画布渲染机制，为在其上开发**全新概念图自动生成方案**提供干净的工程底座参考。  
> **隔离原则**：本文**仅剖析平台基础架构与通用管线**，**不参考、不沿用**平台原有的概念图生成算法、提示词或旧交互流程；文末仅以清单形式标出旧概念图代码位置，用于后续接入新方案时绕过或替换。

---

## 一、平台整体架构全景

### 1.1 系统分层架构图

```mermaid
flowchart TB
    subgraph Client["客户端与多端入口"]
        SPA["Vue 3 + TypeScript SPA（Vue Flow 画布 / 移动壳 /m/*）"]
        EXT["外围端（Chrome 扩展 / Word 插件 / ESP32 / MCP 客户端）"]
    end

    subgraph Edge["接入与请求治理层"]
        VITE["Vite 8 Dev Server (:41732) — 开发态反向代理 /api /ws /static"]
        MW["FastAPI 中间件栈 (:9527) — Auth+RLS → Geo → FeatureGate → Log → Cache → CSP → CSRF → BodyLimit → GZip → CORS"]
    end

    subgraph App["FastAPI 后端应用层 (Python 3.13 + Uvicorn)"]
        ROUTERS["路由层 (routers/) — 95+ API 子路由 / SSE / WebSocket / /api/mcp / Vue SPA 兜底"]
        PIPE["通用图表生成与编排层 (agents/core/) — 纯 Python asyncio 管线"]
        SVC["领域与基础服务层 (services/) — 多 LLM 调度 / 写穿缓存 / 协同广播 / Playwright 导出 / 计费限流"]
        REPO["数据访问层 (repositories/ & models/domain/) — 57 个 ORM 模型 + SQLAlchemy 2.1 双引擎"]
    end

    subgraph Infra["数据与基础设施层"]
        PG["PostgreSQL (18+ 推荐) — JSONB 存储 spec + 行级安全 RLS + 215 个 Alembic 迁移"]
        REDIS["Redis (7+/8+ 推荐) — 会话 / 写穿缓存 / 单飞缓存 / Pub-Sub 协同 / Token 缓冲"]
        CELERY["Celery Worker (按需启用) — 知识空间文档解析 / 封面与异步任务"]
        LLM["外部模型与存储 — DashScope / Volcengine ARK / 机构自定义模型 / OSS & COS"]
    end

    SPA --> VITE
    SPA --> MW
    EXT --> MW
    VITE --> MW
    MW --> ROUTERS
    ROUTERS --> PIPE
    ROUTERS --> SVC
    PIPE --> SVC
    SVC --> REPO
    SVC --> REDIS
    SVC --> LLM
    SVC --> CELERY
    REPO --> PG
    CELERY --> REDIS
    CELERY --> PG
```

### 1.2 实际核验技术栈（以源码与依赖清单为准）

| 层级 | 核心技术与版本（实测源码核验） | 说明与纠偏 |
| :--- | :--- | :--- |
| **前端框架** | Vue `3.5.47` + TypeScript `6.0.3` + Pinia `4.1.0` + Vue Router `5.6.1` | 组合式 API (`<script setup lang="ts">`)；TanStack Vue Query `5.108.4` 管理服务端状态 |
| **构建工具** | **Vite `8.4.1`**（Rolldown 打包器）+ Tailwind CSS `4.3.5` + Element Plus `2.14.9` | `package.json` 要求 `node >= 26.0.0`（README 仍写 Vite 7，以源码为准） |
| **图形画布** | **Vue Flow** (`@vue-flow/core` `1.48.2` / `background` / `minimap`) | 节点支持 Markdown + KaTeX (`0.19.1` + `mhchem`)；导出基于 `html-to-image`、`jspdf`、`fflate` |
| **后端框架** | Python `3.13+` + FastAPI `>=0.165.0` + Uvicorn `[standard]` + Pydantic `2.14+` | 纯异步 ASGI；默认端口 `9527`；仅当 `DEBUG=True` 时开放 `/docs` 与 `/openapi.json` |
| **编排机制** | **纯 Python `asyncio` 编排** | `requirements.txt` 虽列有 `langgraph`，但核心生成管线实际为纯 `asyncio` 协程编排 |
| **关系数据库** | PostgreSQL + SQLAlchemy `2.1.x` + **`psycopg[binary]` (psycopg3)** + Alembic | `config/database.py` 自动将 `postgresql://` 规范化为 `postgresql+psycopg://`（而非 README 中的 `asyncpg`） |
| **缓存与消息** | Redis `7.0+`（推荐 `8.6+`，支持 RedisJSON / `HEXPIRE` / `SPUBLISH`） | 强依赖；涵盖认证缓存、图表写穿缓存、协同状态、限流与异步 Token 记账 |
| **异步与导出** | Celery（条件依赖）+ Playwright Chromium（服务端 PNG 导出） | 服务端无独立 SVG 引擎，PNG 导出通过无头浏览器渲染前端 `/export-render` 截图 |

### 1.3 仓库目录结构与职责分层

```text
MindGraph-main/
├── main.py                      # FastAPI 应用实例化、中间件挂载、静态资源与路由注册入口
├── uvicorn_config.py            # Uvicorn 日志格式化、连接数与超时参数配置
├── env.example                  # 全部环境变量模板（含启动必检占位符规则）
├── requirements.txt             # Python 依赖清单
├── alembic/                     # 数据库迁移目录（215 个版本脚本，启动时自动 upgrade）
├── config/                      # Mixin 组合的 Config 单例（base / database / llm / features / rate_limiting 等）
├── models/
│   ├── common.py                # DiagramType / LLMModel / Language 等公共枚举
│   ├── domain/                  # 57 个 SQLAlchemy ORM 实体（核心如 diagrams.py / auth.py / diagram_snapshots.py）
│   └── requests/ & responses.py # Pydantic 请求/响应 Schema
├── repositories/                # 20 个异步数据访问仓储（封装 SQLAlchemy 查询）
├── routers/
│   ├── register.py              # 统一路由挂载顺序表（vue_spa 兜底路由必须最后挂载）
│   ├── api/                     # 95 个核心业务路由（图表 CRUD、生成、导出、协作 WS、知识包、MCP 等）
│   ├── auth/ & admin/           # 登录/OAuth/SSO、系统管理面板
│   ├── core/                    # health.py、pages.py、vue_spa.py（含 /export-render）
│   └── features/                # kitty、library、showcase、learning_space、workshop_chat、vod 等
├── services/                    # 领域服务与基础设施（infrastructure / llm / diagram / online_collab / redis / auth 等）
├── agents/
│   ├── core/                    # 平台通用生成底座（generate_pipeline / workflow / base_agent / llm_spec_stream）
│   ├── thinking_maps/ & mind_maps/ # 其他图类型的 Agent 实现
│   └── concept_maps/            # [旧概念图隔离区] 既有概念图 Agent，新开发勿参考
├── prompts/                     # 提示词注册表与 JSON Schema 约束
├── clients/                     # LLM 底层 SDK 封装与桌面/硬件客户端代码
├── utils/                       # 鉴权（JWT/mgat_/API Key）、RLS 上下文管理、语言策略、配额工具
└── frontend/
    ├── vite.config.ts           # 开发端口 41732、API/WS 代理、PWA、分包策略
    ├── package.json             # 前端脚本与依赖（Vue 3.5 / Vite 8 / Vue Flow）
    └── src/
        ├── main.ts              # SPA 启动引导（Pinia / i18n / Router / VueQuery / CSRF 拦截器）
        ├── router/index.ts      # 桌面端与移动端 (/m/*) 路由表及权限守卫
        ├── types/               # diagram.ts & vueflow.ts 核心前后端图形类型契约
        ├── stores/
        │   ├── diagram/         # createDiagramSession.ts + 20+ 可组合 Slice（状态、历史、渲染转换、保存）
        │   └── specLoader/      # spec → 节点/边加载器（generic.ts 负责已保存画布透传）
        ├── components/diagram/  # DiagramCanvas.vue、nodes/、edges/、diagramCanvasVueFlowTypes.ts
        ├── composables/         # 画布交互、自动保存、导出、协同、AI 调用等组合式逻辑
        ├── pages/               # MindGraphPage / CanvasPage / ExportRenderPage / MobileCanvasPage 等
        └── utils/               # generateGraphStream.ts、mgInterchange.ts、installCsrfFetchInterceptor.ts 等
```

---

## 二、平台如何运行（启动链路与运行模式）

### 2.1 当前本地工作区状态快照

经对 `c:\Users\Administrator\Desktop\concept map\MindGraph-main` 实地检查：
- **已就绪**：`.env`、Python 虚拟环境 `.venv`、`frontend/node_modules`、本地应用托管数据库目录 `storage/postgresql` 均已存在。
- **尚未构建**：`frontend/dist` 不存在，说明当前本地处于**前后端分离开发模式**（后端 Uvicorn `:9527` + 前端 Vite `:41732`）。

### 2.2 后端启动全链路（`python main.py`）

执行 `python main.py` 时，后端依次经历 **三个阶段**（模块加载 → 启动器守护拉起基础设施 → FastAPI `lifespan` 初始化）：

```mermaid
flowchart TD
    S0["Phase 0: main.py 模块加载 — 打印横幅 → load_dotenv & RLS 引导 → 生成 COLLAB_FANOUT_ORIGIN_SECRET → 创建 FastAPI 并注册中间件/静态目录/路由"]
    S1["Phase 1: server_launcher.py:run_server() — 强检 .env 占位符 → 检测 9527 端口 → 检测/拉起 Redis 与 PostgreSQL (+RLS 角色) → 条件拉起 Celery → 启动 Uvicorn"]
    S2["Phase 2: lifespan.py 启动序列 — 安全检查 → Redis + 6 路 Pub/Sub 监听 → init_db() 自动执行 Alembic 迁移 + 连接池校验 → llm_service.initialize() → 启动 ~15 个后台协程 → 启动 MCP 会话管理"]

    S0 --> S1 --> S2
```

#### 启动阶段必须注意的 4 个硬性机制

1. **`.env` 占位符强检门禁**（`services/infrastructure/lifecycle/startup_env_requirements.py`）：
   - 启动时会检查 `.env` 中是否存在 `env.example` 的示例占位符（如 `your-workspace-api-key-here`、`ep-20250101000000-dummy`、`dev_yourname` 等），若未替换则打印缺失项清单并直接退出。
   - **默认必检项**包括：`QWEN_API_KEY`、`DASHSCOPE_WORKSPACE_ID`（或显式 `QWEN_API_URL`）、`ARK_API_KEY`、`ARK_DEEPSEEK_ENDPOINT`、`ARK_DOUBAO_ENDPOINT`、`GLM_FLASH_MODEL`、`DOUBAO_MODEL`、`MINDMATE_DIFY_USER_PREFIX`。
   - **按开关追加检查**：如开启 `FEATURE_MINDMATE=True` 需配 `DIFY_API_KEY`/`DIFY_API_URL`；开启 `FEATURE_KNOWLEDGE_SPACE=True` 需 Celery 与 Tesseract OCR；开启 `FEATURE_SMART_RESPONSE=True` 需 `DEVICE_REGISTRATION_SECRET`。
2. **基础设施自动托管逻辑**（`services/infrastructure/process/process_manager.py`）：
   - **Redis**：检测 `REDIS_HOST:REDIS_PORT`（默认 `localhost:6379`）；若已有实例则直接复用，否则尝试拉起，失败则中止启动。
   - **PostgreSQL**：若 `DATABASE_URL` 包含 `postgresql` 且指向本机，已运行则直接复用，未运行则按 `POSTGRESQL_MANAGED_BY_APP=true` + `POSTGRESQL_DATA_DIR=./storage/postgresql` 以子进程方式启动，并执行 `prepare_postgresql_rls_runtime()` 确保 RLS 数据库角色就绪。
   - **数据库连接池硬校验**（`config/database.py:_check_pool_vs_max_connections`）：启动时计算 `workers × (async_pool + async_overflow + sync_pool + sync_overflow) + celery + reserves`，若超过 PostgreSQL `SHOW max_connections` 将**拒绝启动**。
3. **Alembic 自动迁移**：
   - 每次启动 `lifespan_startup_database_phase()` 自动调用 `init_db()` → `run_alembic_upgrade()`，无需手工执行迁移；若首次建库且 `organizations` 表为空，会自动写入默认测试组织与邀请码。
4. **Windows 运行特异点（重要）**：
   - Windows 下默认强制单进程 `workers = 1`。
   - 因 `psycopg3` 异步驱动在 Windows 上不兼容默认的 `ProactorEventLoop`，`server_launcher.py` 会自动注入 `services.infrastructure.process.uvicorn_selector_loop:windows_loop_factory`（使用 `SelectorEventLoop`），除非显式设置 `WINDOWS_PROACTOR_EVENT_LOOP=1`。
   - **连带影响**：Windows 上 Playwright 启动无头 Chromium 子进程依赖 `ProactorEventLoop`，因此在 `SelectorEventLoop` 下启动日志中 Playwright 诊断会捕获 `NotImplementedError`（影响服务端 `/api/export_png` 无头截图，**不影响**浏览器端画布编辑与前端导出 PNG/SVG/PDF）。

### 2.3 前端运行模式（开发模式 vs 生产模式）

| 运行模式 | 启动方式 | 访问地址 | 请求流向与静态资源机制 |
| :--- | :--- | :--- | :--- |
| **开发模式（本地推荐）** | 终端 1：后端 `python main.py`<br/>终端 2：`cd frontend` → `npm run dev` | **`http://localhost:41732`**<br/>（端口由 `vite.config.ts` 的 `PORT \|\| 41732` 决定，注：后端启动日志里打印的 `:3000` 为旧提示） | 浏览器访问 Vite `:41732`；`vite.config.ts` 将 `/api`（含 WS 与 `timeout: 0` 的长连接 SSE）、`/thinking_mode`、`/ws`、`/static`、`/health`、`/sso`、`/loginByXz`、`^/c/` 全部代理至 `VITE_BACKEND_HOST`（默认 `http://localhost:9527`）。后端在 `DEBUG=True` 时自动交出 SPA HTML 接管权给 Vite。 |
| **生产模式（单端口一体化）** | `cd frontend` → `npm run build` 生成 `frontend/dist/`；后端 `DEBUG=False` 运行 `python main.py` | **`http://localhost:9527`** | FastAPI 同时承载 API 与前端：`spa_handler.py` 挂载 `/assets`（1 年 `immutable` 缓存）和 `/gallery`；`routers/core/vue_spa.py` 兜底返回 `index.html`（`no-store`），每次请求动态生成 CSP Nonce 注入 `<script>` 并剥离静态 CSP `<meta>`。 |

> **开发态无头导出提示**：若在开发模式（无 `frontend/dist`）需要测试服务端 Playwright `/api/export_png`，需配置 `FRONTEND_URL=http://localhost:41732`（参见 `routers/api/vueflow_screenshot.py:_get_base_url()`），或先执行一次 `npm run build`。

### 2.4 关键配置与概念图功能开关

平台所有配置通过 `config/settings.py` 的 `Config` 单例（由 15 个 Mixin 组合，带 30 秒进程内缓存，支持管理员后台热刷新）统一读取。对后续概念图开发最关键的开关与配置如下：

| 配置项 | 定义位置 | 默认值 | 作用说明 |
| :--- | :--- | :--- | :--- |
| **`FEATURE_CONCEPT_MAP`** | `config/features_config.py` | **`False`** | **概念图总开关**。为 `False` 时，后端 `_reject_closed_concept_map_generation()` 对新建 `concept_map` 请求直接返回 `404`（允许打开/编辑已有 `diagram_id` 的旧图），前端也阻止新建空白概念图画布。**开发联调前需在 `.env` 中设为 `True`**。 |
| `PORT` / `DEBUG` | `config/base_config.py` | `9527` / `False` | 后端端口；`DEBUG=True` 开启 uvicorn 自动重载、放宽本地 CORS、开放 `/docs` 并进入前端开发协作模式。 |
| `DATABASE_URL` | `config/database.py` | 本机 PG | PostgreSQL 连接串；若开启独立迁移权限可同时设 `DATABASE_MIGRATION_URL`。 |
| `REDIS_URL` / `REDIS_HOST` | `services/redis/` | `localhost:6379/0` | Redis 连接配置（必填）。 |
| `GEN_RESULT_CACHE_TTL` | `env.example` | `7200`（秒） | 同机构完全匹配生成结果的 Redis 缓存 TTL；设为 `0` 可在开发调试期关闭缓存。 |
| `DIAGRAM_MAX_SPEC_SIZE_KB` | `env.example` | `500`（KB） | 单个图表 `spec` 存储与缓存大小上限（带多模型 `llm_results` 时上限为 `4000 KB`）。 |

---

## 三、核心子系统架构深度解析

### 3.1 HTTP 中间件管道与安全鉴权机制

`services/infrastructure/http/middleware.py:setup_middleware()` 中注册的中间件在 Starlette 中按**后注册先执行**的顺序包裹请求，实际入站执行链路如下：

1. **最外层协议/主机治理**：`TrustedHostMiddleware`（`ALLOWED_HOSTS`）→ `CORSMiddleware` → `SelectiveGZipMiddleware`（自动跳过 PDF 与音视频以保护 HTTP Range 请求）。
2. **身份解析与 RLS 绑定**：`auth_context_middleware`（跳过 `/assets/`、`/static/`、`/health` 等公开静态路径避免打爆 Redis）——一次请求内统一解析用户身份，并立即向 `ContextVar` 写入 PostgreSQL `RlsContext`（未登录请求强制 `deny_default()`）。
   - **三种合法认证方式**：
     1. 浏览器登录态：`access_token` HttpOnly Cookie + 双提交 `X-CSRF-Token` 请求头；
     2. 个人访问令牌（扩展/MCP/CLI）：`Authorization: Bearer mgat_...` + `X-MG-Account`（自动豁免双提交 CSRF）；
     3. 平台 API Key：`X-API-Key: mg_...`。
3. **功能与风控守卫**：`vpn_cn_geo_middleware` → `feature_flag_gate`（按 `FEATURE_*` 动态拦截对应模块 API）→ `log_requests`（记录耗时并对慢请求告警：普通 >5s、`/generate_graph` >8s、`/generate_png` >20s）。
4. **安全响应与输入防线**：`add_cache_control_headers` → `add_security_headers`（动态 CSP Nonce、`X-Frame-Options`、HSTS）→ `csrf_protection`（校验 POST/PUT/PATCH/DELETE 的 `X-CSRF-Token`；前端在 `main.ts` 通过 `installCsrfFetchInterceptor.ts` 劫持全局 `window.fetch` 自动携带）→ `abuseipdb_middleware` → `limit_request_body_size` & `enforce_streaming_body_limit`（默认请求体上限 `5 MB`，文档/视频上传路由按白名单放宽）。

### 3.2 数据持久化、PostgreSQL RLS 与 Write-Through 缓存

- **ORM 与核心表 `diagrams`（`models/domain/diagrams.py`）**：
  - 主键 `id` 为 UUID 字符串；核心查询列包括 `user_id`、`title`、`diagram_type`（含 `"concept_map"`）、`language`、`folder_id`、`is_pinned`、`is_deleted`、`knowledge_package_id`（绑定的个人知识包/文档总结包）、`workshop_code`/`workshop_visibility`/`workshop_expires_at`（在线协同会话）、`source_channel`。
  - 图表主体内容全部存在 **`spec`（PostgreSQL `JSONB` 列）**中，写入前通过 `pg_json_dumps` 清理空字节。
  - 关联版本表 `diagram_snapshots`：每张图最多保存 10 个历史快照，支持点击回溯。
- **FastAPI 路由数据库会话规范**：
  - 异步路由必须使用 `db: AsyncSession = Depends(get_async_db, scope="function")`（使用 `scope="function"` 确保路由函数返回即释放连接，不会在 SSE 流式输出期间长时间占坑）；后台任务或非请求上下文使用 `user_rls_session` / `actor_rls_session` / `system_rls_session`。
- **Write-Through 缓存（`services/redis/cache/redis_diagram_cache.py`）**：
  - 读优先查 Redis（TTL 7 天），未命中回源 PostgreSQL；写操作同步落盘 PostgreSQL 后更新 Redis，保障一致性与低延迟。
- **核心 REST CRUD 路由（`routers/api/diagrams.py`）**：
  - `POST /api/diagrams`（新建）、`GET /api/diagrams`（分页列表）、`GET /api/diagrams/{id}`（读取详情）、`PUT /api/diagrams/{id}`（保存更新，协同开启期间由 WebSocket 接管）、`DELETE /api/diagrams/{id}`（软删除）、`POST /api/diagrams/{id}/duplicate`、`POST /api/diagrams/{id}/pin` 以及快照相关端点。

### 3.3 平台通用图表生成管线与多 LLM 调度底座

> 注：本节描述的是 MindGraph 面向**所有图表类型**的通用生成基础设施，新概念图生成方式可直接复用此底座（或按需独立扩展路由）。

1. **统一入口端点（`routers/api/diagram_generation.py`）**：
   - `POST /api/generate_graph`：同步返回 JSON（`GenerateResponse`）。
   - `POST /api/generate_graph/stream`：主用 **SSE 流式端点**（`text/event-stream`），通过 `asyncio.Queue` 依次推送状态事件：
     `accepted` → `detecting`（未指定图类型时）→ `progress` → `waiting` → `streaming` → **`complete`**（携带完整 `spec`、`diagram_type`、`llm_model`、`request_id`、`thinking_coins` 等）或 `error`。
   - 前端由 `frontend/src/utils/generateGraphStream.ts`（`consumeGenerateGraphStream()`）统一解析该 SSE 流。
2. **前置治理与单飞缓存**：
   - 限流（100 次/分钟/用户或 IP）→ 协同房主权限校验（协作房客不可触发 AI）→ 学生端 AI 能力门禁 → `FEATURE_CONCEPT_MAP` 开关检查。
   - 组织级结果缓存与单飞合并（`services/diagram/generation_result_cache.py`）：同机构用户在 TTL 内提交完全相同指纹（`CACHE_SCHEMA_VERSION = "v2"`）的非 RAG 请求时，通过 Redis `SETNX` 合并并发调用并复用首个成功结果。
3. **编排与 Agent 抽象层（`agents/core/`）**：
   - 调用链：`run_generate_pipeline()` → `agent_graph_workflow_with_styles()` → `_instantiate_agent(diagram_type, model)` → `BaseAgent.generate_graph(...)`。
   - `BaseAgent`（`agents/core/base_agent.py`）接口极简，仅要求子类实现异步方法 `async def generate_graph(self, user_prompt, language="zh", **kwargs) -> dict`。
   - **注意现有 `workflow.py` 的两个公共前置步骤**：在调用具体 Agent 前，主流程会依次执行 `extract_prompt_requirements()`（抽需求参数）和 `structured_output_scope(diagram_spec_response_format(...))`（绑定旧版输出 JSON Schema），生成结束后会过 `coerce_prompt_to_diagram_spec()`。**接入新概念图生成方式时，必须按需在 `workflow.py` 为新生成链路绕过或更新这些环节，避免被旧扁平 Schema 约束**。
4. **多 LLM 统一调度与计费底座（`agents/core/llm_spec_stream.py` + `services/llm/`）**：
   - 只要新 Agent 通过 `dispatch_llm_chat(phase_emit=..., prompt=..., model=..., structured_json=...)`（或直接调用 `llm_service.chat()` / `llm_service.chat_stream()`）发起模型调用，即可**零成本自动获得**：
     - **三级模型路由**（`resolve_chat_routing`）：用户个人自定义模型 → 机构自定义模型（原生支持 OpenAI / Anthropic / Gemini 协议）→ 平台默认供应商（DashScope Qwen/DeepSeek + Volcengine ARK 权重负载均衡，支持管理员 Redis 热覆盖）；
     - **SSE 阶段推送**（自动发送 `waiting` 与首字 `streaming` 事件）；
     - **配额与计费**（并发/QPM 限流、每日个人 Token 上限 `USER_DAILY_TOKEN_CAP`、Redis Stream 异步 Token 记账、思维币预算预检与结算）。

### 3.4 前端架构、Pinia 状态管理与 Vue Flow 渲染底座

#### 1. 启动与页面结构
- `frontend/src/main.ts` 按序初始化：全局能力补丁（CSRF `fetch` 拦截器、Office 嵌入检测）→ Pinia → `vue-i18n`（79 语种按需懒加载）→ Vue Router → TanStack Vue Query → 全局错误上报 → PWA Service Worker（无头导出页跳过 SW）。
- 核心画布相关路由（`frontend/src/router/index.ts`）：
  - `/mindgraph`（`MindGraphPage.vue`）：图表画廊与新建/提示词入口；
  - `/canvas`（`CanvasPage.vue`）：桌面端主编辑器，承载 `DiagramCanvasHost.vue` → `DiagramCanvas.vue`；
  - `/export-render`（`ExportRenderPage.vue`）：无头导出专用极简画布（无顶栏/侧边栏/登录守卫）；
  - `/m/canvas`（`MobileCanvasPage.vue`）：移动端触控画布。

#### 2. 模块化图表会话 Store（`frontend/src/stores/diagram/createDiagramSession.ts`）
- 平台不把所有逻辑堆在一个巨型 Store 里，而是由 `createDiagramSession()` 创建共享上下文 `DiagramContext`，组装 **20+ 个独立 Slice**（`specIO`、`vueFlowIntegration`、`nodeManagement`、`connectionManagement`、`nodeStyles`、`customPositions`、`nodeDimensionSlice`、`history`、`selection`、`copyPaste`、`learningSheet` 等）。
- 支持实例化为 **`mode: 'edit'`**（全局编辑器 Pinia Store）或 **`mode: 'readonly'`**（案例广场/预览/导出隔离实例），互不串态。
- **自动保存与撤销重做**：撤销栈（`history.ts`）采用全量深拷贝快照；自动保存（`useDiagramAutoSave.ts`）监听数据指纹防抖，调用 `diagramStore.getSpecForSave()` 序列化后请求 `POST/PUT /api/diagrams`。

#### 3. 核心数据结构与双形态 `spec` 契约（前后端对接核心！）

MindGraph 前后端在 `Diagram.spec`（JSONB）上采用**双形态约定**，这对开发全新概念图生成系统非常友好：

- **形态 A：画布持久化形态（Canvas Persist Spec）——推荐直接对齐**
  ```json
  {
    "type": "concept_map",
    "focus_question": "可选：焦点问题文本",
    "nodes": [
      {
        "id": "node-1",
        "type": "branch",
        "text": "节点主文本（支持 Markdown / KaTeX）",
        "textSecondary": "可选：双语第二行",
        "position": { "x": 400, "y": 80 },
        "style": {
          "backgroundColor": "#ffffff",
          "borderColor": "#1B2A7A",
          "borderWidth": 2,
          "borderStyle": "solid",
          "borderRadius": 6,
          "nodeShape": "rectangle",
          "textColor": "#111827",
          "fontSize": 15,
          "fontWeight": "bold"
        },
        "data": { "customMeta": "可安全透传任意自定义元数据" }
      }
    ],
    "connections": [
      {
        "id": "edge-1",
        "source": "node-1",
        "target": "node-2",
        "label": "可选：边标签",
        "edgeType": "curved",
        "sourceHandle": "source-bottom",
        "targetHandle": "target-top",
        "arrowheadDirection": "target",
        "arrowheadLocked": true,
        "style": {
          "strokeColor": "#1B2A7A",
          "strokeWidth": 1.8,
          "strokeDasharray": "6,4"
        },
        "curveOffset": { "x": 0, "y": 0 }
      }
    ]
  }
  ```
  - **后端验证行为**（`services/diagram/semantic_spec_validation.py`）：`is_canvas_persist_spec()` 只要检测到 `nodes` 为非空列表，即**直接校验放行**，不会走旧版概念图扁平语义校验器 `_validate_concept_map()`。
  - **前端加载行为**（`stores/diagram/specIO.ts` → `stores/specLoader/index.ts` → `generic.ts`）：检测到 `Array.isArray(spec.nodes) && spec.nodes.length > 0` 时，对 `concept_map` **直接走 `loadGenericSpec()` 原样加载所有节点、坐标、样式、自定义 `data` 与连线**，且 `relayoutLoadedSpecNodes()` 对 `concept_map` 不做坐标篡改。

- **形态 B：语义形态（Semantic Spec）**
  - 不包含 `nodes[]`，由后端返回纯语义 JSON，前端通过 `specLoader/` 对应加载器现场生成节点、边和坐标。**注意**：若新方案走形态 B，则必须同步更新后端 `semantic_spec_validation.py`、`prompts/autocomplete_json_schema.py` 以及替换前端 `specLoader/conceptMap.ts`。

#### 4. Vue Flow 渲染管线与现有组件客观特征

数据从 Store 到画布 DOM 的映射链路如下：

```text
spec JSON
  └─► diagramStore.loadFromSpec(spec, 'concept_map')      [stores/diagram/specIO.ts]
        └─ loadGenericSpec(spec)                           [有 nodes[] 时 100% 保留坐标与属性]
  └─► vueFlowNodes / vueFlowEdges (computed)               [stores/diagram/vueFlowIntegration.ts]
        ├─ diagramNodeToVueFlowNode()                      [types/vueflow.ts: 映射节点组件与 draggable=true]
        ├─ augmentConnectionWithOptimalHandles()           [composables/diagrams/conceptMapHandles.ts]
        └─ splitMixedArrowHandleGroups() + 同锚点箭头去重
  └─► DiagramCanvas.vue (<VueFlow :nodes-connectable="false">)
        └─ 组件注册表：diagramCanvasVueFlowTypes.ts (markRaw)
             ├─ 节点组件：ConceptNode.vue ('concept') / LabelNode.vue ('label') / ...
             └─ 连线组件：CurvedEdge.vue ('curved') / StraightEdge.vue ('straight') / ...
```

**开发新概念图渲染时需了解的 5 个平台既有行为（避免踩坑）**：

1. **`ConceptNode.vue` 胶囊圆角硬编码**：组件内目前写死 `borderRadius: '9999px'`，暂未读取 `style.borderRadius` / `style.nodeShape`；且 `borderWidth` 采用 `||` 运算，传入 `0` 会回退默认值（若需矩形框或无边框节点，需微调此组件）。
2. **`ConceptNode.vue` 对 `topic` 节点的特殊劫持**：当 `diagramType === 'concept_map'` 且节点类型为 `topic` 时，组件会自动拼接不可删前缀（如“焦点问题：”）并隐藏拖线手柄。若新概念图需要区分“焦点问题展示”与“可连线的根概念”，应注意节点类型与角色解耦。
3. **`conceptMapHandles.ts` 的自动锚点覆盖**：`vueFlowEdges` 计算属性当前会对 `concept_map` 边调用 `augmentConnectionWithOptimalHandles()`，且内部按写死常量 `120×50` 估算节点中心并覆写 `sourceHandle`/`targetHandle`。若新布局算法需要精准锁定锚点或利用实测 DOM 尺寸（`nodeDimensions`），需在此处放行显式锚点或接入实测尺寸。
4. **`CurvedEdge.vue` 的能力与边界**：已原生支持四态箭头（`none`/`source`/`target`/`both`）、`arrowheadLocked` 锁定、虚线 `strokeDasharray`、点击半段切换箭头、双击编辑纯文本边标签；但目前 `curveOffset`（自定义弧线偏移控制点）仅对思维导图 `isAssociation` 生效，且边标签不支持 KaTeX 与独立拖拽。
5. **交互与连线机制**：画布禁用 Vue Flow 默认拖线（`:nodes-connectable="false"`），改由自定义全局指针事件（`useDiagramCanvasConceptMapLink.ts`）从节点汉堡手柄拉线建立连接；桌面端 `concept_map` 为手动视口模式，加载新生成图后应派发 `view:fit_to_canvas_requested` 让画布自动居中缩放。

### 3.5 导出与实时在线协作（可零改动复用的平台能力）

- **前端多格式导出（PNG / SVG / PDF / JSON / `.mg`）**：`useDiagramExport.ts` 基于 `html-to-image` 与 DOM 包围盒扫描 `.vue-flow__node` / `.vue-flow__edge-path` 进行捕获，`.mg` 为 AES-256-GCM 加密的 `spec` JSON 交换格式（`frontend/src/utils/mgInterchange.ts`）。只要节点与边在 Vue Flow 中正常渲染，全部前端导出自动兼容。
- **服务端无头 PNG 导出（`routers/api/png_export.py` + `vueflow_screenshot.py`）**：Playwright 打开 `/export-render`（`ExportRenderPage.vue`），将 `spec` 写入 `sessionStorage['mindgraph_export_spec']`，完成两次适配与绘制后截取 `.vue-flow-wrapper`。
- **在线多人协作（`WS /api/ws/canvas-collab/{code}`，`docs/ARCHITECTURE.md`）**：基于 RedisJSON `live_spec` + Redis Sharded Pub/Sub (`SPUBLISH`) 跨 Worker 广播 + 每连接有界异步写队列 + 50ms 编辑态合并；落盘 PostgreSQL 时仅对变更顶层 Key 执行局部 `jsonb_set` 更新，协同开启期间前端暂停普通 REST `PUT /api/diagrams/{id}`。

---

## 四、新概念图自动生成的接入地图与隔离边界

### 4.1 干净的架构级扩展点（不耦合任何特定生成算法）

基于上述架构，在 MindGraph 上接入**全新概念图自动生成系统**的推荐解耦路径如下：

| 层次 | 推荐接入/扩展方式 | 需触及的平台挂接点 | 可直接复用的平台能力 |
| :--- | :--- | :--- | :--- |
| **1. 后端生成核心** | 在 `agents/` 下新建完全独立的包（如 `agents/new_concept_map/`），继承 `BaseAgent` 实现异步 `generate_graph()` | `agents/__init__.py`、`agents/core/workflow.py`（替换 `concept_map` 路由并按需跳过旧 `extract_prompt_requirements` 与旧 schema 绑定） | `POST /api/generate_graph[/stream]` SSE 管线、`dispatch_llm_chat()` 多模型路由/限流/Token 记账/思维币、鉴权与速率限制 |
| **2. 缓存与校验** | 优先让新生成器输出标准 **Canvas Persist Spec（`nodes[] + connections[]`）**；若自定义语义 Spec 则更新对应校验器 | `services/diagram/generation_result_cache.py`（升级 `CACHE_SCHEMA_VERSION` 避免命中旧缓存）、`services/diagram/semantic_spec_validation.py`（仅语义形态需改） | `is_canvas_persist_spec()` 原生放行、Write-Through Redis 缓存、500KB 大小护栏 |
| **3. 功能开关** | 开启概念图创建权限 | `.env` 中设置 `FEATURE_CONCEPT_MAP=True` | `GET /api/config/features` 自动同步前端 `featureFlags` Store |
| **4. 前端调用入口** | 替换画廊/画布中触发旧概念图生成的按钮行为，统一通过 `consumeGenerateGraphStream()` 接收新 `spec` 并调用 `diagramStore.loadFromSpec(spec, 'concept_map')` | `autoCompleteValidation.ts`（解除旧拦截）、画布工具栏 AI 生成按钮入口、按需新建输入弹窗 | SSE 阶段状态展示、自动保存、撤销/重做、10 版本快照、多人协同 |
| **5. 前端画布表现** | 按新生成方式的数据模型需要，决定是否新增自定义 Vue Flow 节点/边组件或微调现有组件 | `types/diagram.ts`、`types/vueflow.ts`、`diagramCanvasVueFlowTypes.ts`、`stores/diagram/nodeManagement.ts`、`ConceptNode.vue`、`CurvedEdge.vue`、`conceptMapHandles.ts` | Vue Flow 自由拖拽、网格吸附、KaTeX 公式、双语第二行、学习单模式、全格式导出 |

### 4.2 旧版概念图代码隔离边界清单（切勿参考其生成逻辑）

以下文件属于 MindGraph 既有的概念图生成实现。**后续开发新方案时请勿参考其中的生成流程、Prompt 设计或旧扁平结构**，仅在切换入口或清理旧代码时定位使用：

- **后端旧生成模块（禁止参考）**：
  - `agents/concept_maps/`（`__init__.py`、`concept_map_agent.py`、`concept_map_generation.py`）
  - `prompts/concept_maps.py`（旧版全部概念图 Prompt）及 `prompts/autocomplete_json_schema.py` 中旧 `concept_map` 扁平 Schema
  - `routers/concept_map_focus.py`（旧焦点问题评审 / 根概念建议接口）
  - `routers/relationship_labels.py` & `agents/relationship_labels/`（旧流式连接词推荐）
  - `agents/ai_brainstorm/concept_map.py`（旧头脑风暴概念图生成器）
  - `agents/inline_recommendations/prompts/concept_map.py`（旧行内连接词推荐）
  - `agents/core/workflow.py` 中的 `concept_map_relationship_only` 提前返回分支
- **前端旧生成 UI 与加载器（仅作替换入口定位）**：
  - `frontend/src/composables/editor/autoCompleteValidation.ts`（显式拦截 `concept_map` 自动补全）
  - `frontend/src/composables/aiBrainstorm/openConceptMapBrainstorm.ts` 及旧头脑风暴弹窗/面板（`RootConceptModal.vue`、`useDiagramBrainstorm.ts` 等）
  - 旧连接词与焦点问题评审组件及 Store（`ConceptMapLabelPicker.vue`、`ConceptMapFocusQuestionModal.vue`、`ConceptMapFocusReviewPicker.vue`、`ConceptMapRootConceptPicker.vue`、`stores/conceptMapRelationship.ts`、`stores/conceptMapFocusReview.ts`、`stores/conceptMapRootConceptReview.ts`）
  - `frontend/src/stores/specLoader/conceptMap.ts`（仅当 `spec` 缺少 `nodes[]` 时触发的旧语义加载器；输出 Canvas Persist Spec 即可直接绕过）

---

## 五、仓库工程规范与质量门禁速查（摘自 `MindGraph-main/AGENTS.md`）

后续直接在 `MindGraph-main` 中进行二次开发时，仓库自带严格的质量门禁：

1. **Python 规范**：严格遵循 PEP 8，通过 `pylint` 与 `basedpyright` 全量检查；**禁止使用 `# pylint: disable`、`# noqa`、`# type: ignore` 内联抑制**；必须遵守 4 条硬化规则（禁止 `global-statement`、`protected-access`、`broad-except`、`import-outside-toplevel`），异常捕获使用 `services/utils/error_types.py` 中的窄异常元组；单文件建议控制在 `600–800` 行以内。
2. **前端规范**：所有新增界面文案必须接入 `vue-i18n`（以 `zh` 为源，不硬编码双语模板）；提交前运行 `npm run check`（`vue-tsc` + `eslint` + `prettier`）以及项目根目录的 `./scripts/ci-local.sh`（开发期可加 `--backend-only` / `--frontend-only`）。
3. **版本与运行纪律**：应用版本号以根目录 `VERSION` 为唯一真源；默认不在未确认时自行 `git commit / push`。
