# 08. MindGraph 目标在线平台源码架构与节点渲染机制开发参考

> **调研基准代码库**：`MindGraph-main`（v5.180.295，Python 3.13 + FastAPI + PostgreSQL/Redis 后端，Vue 3.5 + TypeScript + Pinia + Vue Flow `@vue-flow/core` 前端）  
> **文档目的**：为后续将**全新诺瓦克层级概念图自动生成方案**接入 MindGraph 在线交互画布提供完整的项目架构地图、数据契约、Vue Flow 节点/连线渲染机制与精准改造挂接点。

---

## ⚠️ 一、核心开发红线：旧版概念图生成代码黑名单（严禁参考！）

> [!CAUTION]
> **强制开发纪律（用户明确指令）**：  
> `MindGraph-main` 仓库中**所有现有的“概念图生成”相关代码、Prompt、流式头脑风暴、焦点问题评审、连接词推荐与旧布局逻辑均已废弃且无参考价值**。在后续设计、编写和调试全新诺瓦克层级概念图生成系统时，**严禁参考、复用或模仿以下任何模块的生成思路、提示词或旧语义结构**！下表列出这些文件**仅用于明确黑名单边界与后续清理/替换挂接点**。

### 1.1 后端黑名单：独立旧版概念图生成模块（`DO NOT REFERENCE`）

| 相对路径（`MindGraph-main/` 下） | 所属路由 / 导出符号 | 黑名单说明（禁止参考） |
| :--- | :--- | :--- |
| `agents/concept_maps/__init__.py` | `ConceptMapAgent` | **禁止参考**：旧版概念图 Agent 入口导出。 |
| `agents/concept_maps/concept_map_agent.py` | `ConceptMapAgent(BaseAgent)` | **禁止参考**：旧版概念图主生成逻辑、旧坐标启发式与仅关系词模式。 |
| `agents/concept_maps/concept_map_generation.py` | `generate_concept_map_*`（4 个旧生成函数） | **禁止参考**：旧版多阶段/统一概念图 LLM 生成实现。 |
| `prompts/concept_maps.py` | `CONCEPT_MAP_PROMPTS`（20 个 Prompt 键） | **禁止参考**：全部旧版概念图生成、关系词、焦点问题与根概念 Prompt。 |
| `routers/concept_map_focus.py` | `POST /api/concept_map/root_concept/generate`<br>`POST /api/concept_map/focus_question_review/{validate,suggestions/stream}`<br>`POST /api/concept_map/root_concept/suggestions/stream` | **禁止参考**：旧版焦点问题校验/建议与根概念生成接口。 |
| `agents/ai_brainstorm/concept_map.py` | `ConceptMapBrainstormGenerator` | **禁止参考**：旧版概念图瀑布流头脑风暴生成器。 |
| `routers/relationship_labels.py` | `POST /thinking_mode/relationship_labels/{start,next_batch,cleanup}` | **禁止参考**：旧版流式连接词推荐接口。 |
| `agents/relationship_labels/__init__.py` & `relationship_labels_generator.py` | `RelationshipLabelsGenerator` | **禁止参考**：旧版关系词流式生成器。 |
| `agents/inline_recommendations/prompts/concept_map.py` | `build_concept_map_relationship_labels_prompt` | **禁止参考**：旧版行内推荐连接词提示词构建器。 |

### 1.2 后端黑名单：公共文件中嵌含的旧概念图生成分支（替换挂接点，勿学其逻辑）

- `agents/__init__.py`（`AGENT_REGISTRY["concept_map"]`）与 `agents/core/workflow.py`（`_instantiate_agent()` 及 `concept_map_relationship_only` 提前返回分支）
- `prompts/__init__.py`（并入 `CONCEPT_MAP_PROMPTS`）、`prompts/prompt_to_diagram_agent.py`（`CONCEPT_MAP_SPEC_{EN,ZH}`）、`prompts/requirements_schemas.py`、`prompts/autocomplete_json_schema.py`（旧扁平 `{topic, concepts, relationships}` 严格 Schema）
- `agents/core/prompt_requirements.py`（`concept_map` 映射）、`routers/ai_brainstorm.py` & `routers/ai_brainstorm_streaming.py`（`_GENERATOR_MAP["concept_map"]`）、`agents/inline_recommendations/prompts/__init__.py` & `context_extractors.py`
- `models/requests/requests_diagram.py`（旧 `concept_map_relationship_only` / `FocusQuestion*` / `RootConcept*` 字段）与 `models/requests/requests_thinking.py`（`RelationshipLabels*`）
- `services/diagram/optimize*.py`（旧一键优化模板假设扁平 `{topic, concepts, relationships}` 结构）

### 1.3 前端黑名单：旧版概念图生成 UI 与调用点（仅作替换入口参考）

- **旧自动补全拦截与跳转**：`frontend/src/composables/editor/autoCompleteValidation.ts`（显式拦截 `concept_map`）、`frontend/src/composables/aiBrainstorm/openConceptMapBrainstorm.ts`，以及 5 处将 `concept_map` AI 按钮重定向到旧头脑风暴的入口（`useCanvasToolbarApps.ts`、`useMindMapAudienceGenerate.ts`、`CanvasToolbarMindMap.vue`、`DiagramCanvas.vue:runAiSubgraph`、`useMobileCanvasToolbar.ts`）。
- **旧瀑布流头脑风暴面板**：`frontend/src/components/panels/RootConceptModal.vue`、`frontend/src/composables/aiBrainstorm/{useDiagramBrainstorm,diagramDataBuilder,streamBrainstormBatch}.ts`。
- **旧连接词自动推荐**：`frontend/src/components/canvas/{AIModelSelector,ConceptMapLabelPicker}.vue`、`frontend/src/composables/editor/useConceptMapRelationship.ts`、`frontend/src/stores/conceptMapRelationship.ts`。
- **旧焦点问题/根概念审核弹窗**：`frontend/src/components/canvas/{ConceptMapFocusQuestionModal,ConceptMapFocusReviewPicker,ConceptMapRootConceptPicker}.vue`、`frontend/src/stores/{conceptMapFocusReview,conceptMapRootConceptReview}.ts`、`frontend/src/composables/editor/{conceptMapFocusQuestionApi,conceptMapRootConceptApi}.ts`。
- **旧语义结构加载器与简易两列布局**：`frontend/src/stores/specLoader/conceptMap.ts`（`loadConceptMapSpec` 仅在 spec 缺少 `nodes[]` 时触发；新方案直接下发预排布 `nodes[] + connections[]` 即可绕过它！）。

---

## 二、MindGraph 整体项目架构全景

### 2.1 技术栈与外围生态

| 层级 | 技术栈 |
| :--- | :--- |
| **前端 SPA** | Vue `3.5.47`（`<script setup lang="ts">`）+ TypeScript `6.0.3` + Vite `8.4.1` + Pinia `4.1.0` + Vue Router `5.6.1` + **Vue Flow (`@vue-flow/core` `1.48.2`)** + Element Plus `2.14.9` + Tailwind CSS `4.3.5` + KaTeX `0.19.1` + `html-to-image` / `jspdf` / `fflate` |
| **后端服务** | Python `3.13` + FastAPI + Uvicorn（async ASGI，默认端口 `9527`）+ SQLAlchemy 2.x（`psycopg3` 异步/同步双引擎 + Alembic 215 个迁移脚本启动自动执行） |
| **存储与消息** | PostgreSQL（JSONB 存储 `spec` + 行级安全策略 **RLS**）+ Redis 8+（会话、Write-Through 图表缓存、Streams Token 计费缓冲、Pub/Sub 协作广播、限流）+ Celery（异步文档/封面/作业任务）+ 阿里云 OSS / VibeFlow（个人知识库） |
| **无头导出** | Playwright + Chromium 渲染前端 `/export-render` 页面截取服务端 PNG |
| **多端外围** | Chrome/Edge 扩展（`chrome-extension/`）、Microsoft Word Office.js 插件（`word-addin/`）、ESP32 语音硬件（`esp32/`）、OpenClaw/WorkBuddy MCP 集成（`openclaw/` + `/api/mcp`） |

### 2.2 后端目录分层与关键基础设施

```text
MindGraph-main/
├── main.py                # FastAPI 入口 (MindGraphFastAPI, lifespan, 中间件, SPA /assets, register_routers)
├── config/                # Mixin 组合 Config 单例 (settings.py, database.py, llm_config.py, features_config.py)
├── routers/               # HTTP / SSE / WebSocket 路由层 (register.py 统一挂载，vue_spa 兜底路由必须放最后)
│   ├── api/               # 核心图表 CRUD/生成/导出/协作/分享/节点操作/配置等 ~55 个子路由
│   ├── auth/ & admin/     # 登录/OAuth/SSO/Token/管理面板
│   ├── core/              # health.py, pages.py, vue_spa.py (/export-render 公开无头导出路由)
│   └── features/          # kitty, library, showcase, learning_space, mind_classroom, workshop_chat 等
├── services/              # 核心领域服务层 (diagram/, diagram_edit/, online_collab/, llm/, redis/, auth/, infrastructure/ 等)
├── models/                # common.py (DiagramType/LLMModel), domain/ (56 个 ORM 表), requests/ & responses.py (Pydantic)
├── repositories/          # 异步 SQLAlchemy 数据访问层 (diagram_repo.py 等)
├── agents/                # 图表生成 Agent 编排层 (core/ 为公共底座，thinking_maps/、mind_maps/ 等为各图实现)
├── prompts/               # PROMPT_REGISTRY 统一提示词注册中心 + 严格 JSON Schema 定义
├── clients/               # LLM 厂商 SDK 封装 (dashscope.py, volcengine.py, org_custom/ 支持 OpenAI/Anthropic/Gemini)
└── utils/                 # 鉴权 (JWT / mgat_ / mg_), PostgreSQL RLS 上下文, 语言策略, 配额/思维币
```

### 2.3 必须掌握的 4 个后端关键机制

1. **编排引擎真相（重要澄清）**：虽然 README 与 `requirements.txt` 提及 `langgraph`，但**全库运行时没有任何活跃代码导入 `langgraph`**！所有图表生成均采用**纯 Python `asyncio` 编排**：
   `routers/api/diagram_generation.py` → `agents/core/generate_pipeline.py` → `agents/core/workflow.py` → `BaseAgent.generate_graph()` → `agents/core/llm_spec_stream.py:dispatch_llm_chat()` → `services/llm/`。
2. **多 LLM 统一调度与计费（可直接白嫖复用！）**：
   - 路由优先级（`services/llm/org_custom_client.py`）：用户个人自定义模型 → 机构自定义模型（原生支持 OpenAI Chat/Responses、Anthropic、Gemini）→ 平台默认供应商（DashScope Qwen / 火山引擎 Doubao、DeepSeek、Kimi，默认逻辑别名 `express`）。
   - 只要新 Agent 调用 `dispatch_llm_chat()`，即可自动继承：**SSE `waiting`/`streaming` 阶段推送、限流、Redis 机构级单飞合并缓存（`generation_result_cache.py`）、Redis Stream 异步 Token 记账（`redis_token_buffer.py`）、每日 Token 上限（`USER_DAILY_TOKEN_CAP`）以及思维币预检与结算**。
3. **鉴权、CSRF 与 PostgreSQL RLS**：
   - 支持三种凭据：浏览器 JWT（`access_token` Cookie + 双提交 `X-CSRF-Token`）、个人令牌（`Bearer mgat_...` + `X-MG-Account`）、平台 API Key（`X-API-Key: mg_...`）。
   - 所有数据库会话通过 `utils/db/session_open.py`（`user_rls_session` / `actor_rls_session`）绑定 PostgreSQL 行级安全策略（RLS）。
4. **概念图功能总开关 `FEATURE_CONCEPT_MAP`**：
   - 定义在 `config/features_config.py`（默认 **`False`**），通过 `GET /api/config/features` 暴露为 `feature_concept_map`。
   - 后端在 `routers/api/diagram_generation.py`（`_reject_closed_concept_map_generation`）和 `services/workbuddy/library.py` 中拦截新建概念图（允许编辑已保存的旧 `diagram_id`）；前端在 `src/stores/featureFlags.ts` 与 `src/config/landingQuickAccess.ts` 控制画廊入口和新建空白画布。**联调新概念图时需在 `.env` 开启 `FEATURE_CONCEPT_MAP=True`**。

---

## 三、后端数据模型、持久化、协作与导出契约

### 3.1 核心数据库表与缓存

- **`diagrams` 表（`models/domain/diagrams.py`）**：
  - 核心字段：`id (UUID)`, `user_id`, `title`, `diagram_type (含 "concept_map")`, `language`, **`spec (JSONB)`**, `thumbnail`, `folder_id`, `is_pinned`, `is_deleted`, `knowledge_package_id`（关联 RAG 文档包）, `workshop_code` / `workshop_visibility` / `workshop_expires_at`（在线协作）, `source_channel`。
  - **Write-Through Redis 缓存**（`services/redis/cache/redis_diagram_cache.py`）：先写 PostgreSQL，再写 Redis（`diagram:{uid}:{id}` TTL 7天）。
  - **大小与清理护栏**：单个画布 `spec` 上限 **`500 KB`**（含多模型 `llm_results` 上限 `4000 KB`）；写入前自动剥离 `\x00` 字节。
- **关联表**：`diagram_snapshots`（每图最多 10 个版本快照）、`diagram_folders`（文件夹）、`diagram_shares`（机构成员共享权限）、`diagram_share_links`（分享链接）。
- **`.mg` 原生交换格式**（`docs/MG_FILE_FORMAT.md`）：AES-256-GCM 加密的 `spec` JSON 载荷（前端编解码器 `frontend/src/utils/mgInterchange.ts`，CLI 解码 `scripts/decode_mg_file.py`）。

### 3.2 `Diagram.spec` 的双形态约定（极其关键！）

MindGraph 的 `spec`（JSONB）支持**两种合法形态**（详见 `services/diagram/semantic_spec_validation.py`）：

1. **画布持久化形态（Canvas Persist Spec — 推荐新方案优先对齐！）**：
   ```json
   {
     "type": "concept_map",
     "focus_question": "为什么地球上会有四季变化？",
     "nodes": [
       { "id": "c1", "type": "branch", "text": "四季", "position": { "x": 400, "y": 40 }, "style": { ... }, "data": { ... } }
     ],
     "connections": [
       { "id": "e1", "source": "c1", "target": "lp1", "arrowheadDirection": "none", "arrowheadLocked": true, "style": { ... } }
     ]
   }
   ```
   - **极大工程利好**：后端 `is_canvas_persist_spec()` 检测到包含 `nodes` 与 `connections` 时，**直接放行，不会触发旧版扁平语义校验器报错**；前端 `loadGenericSpec()` 也**直接原样加载所有节点、坐标、样式与连线，零篡改**！
2. **语义形态（Semantic Spec）**：`POST /api/generate_graph[/stream]` 传统返回的纯语义 JSON（旧 `concept_map` 仅允许 `{topic, concepts, relationships}`，由 `prompts/autocomplete_json_schema.py` 与 `_validate_concept_map()` 约束）。若新方案通过 `generate_graph/stream` 直接返回预排布好的 Canvas Persist Spec（或扩展后的诺瓦克语义+坐标 Spec），两者均可无缝贯通。

### 3.3 SSE 流式生成协议与服务端无头导出

- **SSE 流式端点**：`POST /api/generate_graph/stream`（`routers/api/diagram_generation.py`）
  - 依次推送事件：`accepted` → `detecting`（可选）→ `requirements`（可选）→ `progress` → `waiting` → `streaming` → **`complete`**（携带 `spec`, `diagram_type`, `topics`, `language`, `llm_model`, `request_id`, `thinking_coins`）或 `error`。
  - 前端统一由 `frontend/src/utils/generateGraphStream.ts`（`consumeGenerateGraphStream`）消费。
- **在线多人协作（WebSocket）**：
  - 研习社多人协作：`WS /api/ws/canvas-collab/{code}`（RedisJSON 实时 `live_spec` + 节点编辑锁 + 仅变更顶层 Key 的局部 JSONB 刷库，见 `MindGraph-main/docs/ARCHITECTURE.md`）。协作开启期间暂停普通 REST `PUT /api/diagrams/{id}`。
  - 分享只读实时同步：`WS /api/ws/diagram-share/{diagram_id}?tab_id=...`。
- **服务端 Playwright PNG 导出**（`routers/api/vueflow_screenshot.py`）：
  - 无服务端 SVG 生成（SVG/PDF 导出均在前端）；服务端 PNG 导出（`/api/export_png`、`/api/generate_png`、`/api/diagrams/{id}/png`）通过无头 Chromium 打开 `/export-render`（`ExportRenderPage.vue`），从 `sessionStorage['mindgraph_export_spec']` 注入 `spec` 挂载 `DiagramCanvasHost` 截图。**只要前端 Vue Flow 能渲染出新诺瓦克概念图，服务端 PNG 导出自动开箱即用！**

---

## 四、前端架构与 Vue Flow 节点/连线显示与交互深度剖析

### 4.1 前端核心架构与状态流

- **页面入口**（`frontend/src/router/index.ts`）：
  - `/mindgraph`（`MindGraphPage.vue`）：首页输入框 + 图表卡片画廊；
  - `/canvas`（`CanvasPage.vue`）：桌面端主编辑器（承载 `DiagramCanvasHost.vue` → `DiagramCanvas.vue`）；
  - `/export-render`（`ExportRenderPage.vue`）：Playwright 无头导出专用裸画布；
  - `/m/canvas`（`MobileCanvasPage.vue`）：移动端触控画布。
- **模块化 Pinia Store（`frontend/src/stores/diagram/createDiagramSession.ts`）**：
  - 由 20+ 个 Slice 共享可变上下文 `DiagramContext` 组装而成（`history`, `selection`, `customPositions`, `nodeStyles`, `specIO`, `connectionManagement`, `nodeManagement`, `copyPaste`, `vueFlowIntegration`, `nodeDimensionSlice` 等），支持编辑态（`mode: 'edit'`）与只读预览态（`mode: 'readonly'`）隔离实例化。
  - **撤销/重做**（`history.ts`）：深拷贝全量快照栈，协作模式下受 `useCanvasCollabHistoryGuard.ts` 保护。
  - **自动保存**（`useDiagramAutoSave.ts`）：监听内容指纹防抖 + 定时全量指纹（含节点坐标与样式），序列化调用 `diagramStore.getSpecForSave()` → `POST/PUT /api/diagrams`。

### 4.2 精确的前端核心数据结构（`frontend/src/types/diagram.ts` & `vueflow.ts`）

```ts
// 节点样式：已原生支持丰富外观，但注意 ConceptNode.vue 当前硬编码了圆角！
export interface NodeStyle {
  backgroundColor?: string
  borderColor?: string
  textColor?: string
  fontSize?: number
  fontFamily?: string
  fontWeight?: 'normal' | 'bold'
  fontStyle?: 'normal' | 'italic'
  textDecoration?: 'none' | 'underline' | 'line-through' | 'underline line-through'
  textAlign?: 'left' | 'center' | 'right'
  borderWidth?: number
  borderStyle?: 'solid' | 'dashed' | 'dotted' | 'double' | 'dash-dot' | 'dash-dot-dot'
  borderRadius?: number
  nodeShape?: 'rounded' | 'rectangle' | 'oval' | 'underline'
  width?: number
  height?: number
  minWidth?: number
  noWrap?: boolean
}

export interface DiagramNode {
  id: string
  text: string
  textSecondary?: string         // 支持双语第二行
  type: NodeType                 // 当前含 'topic'|'branch'|'label'|'boundary' 等，建议扩展 'linking_phrase'
  position?: { x: number; y: number }
  style?: NodeStyle
  childIds?: string[]
  parentId?: string
  data?: Record<string, unknown> // 可安全存放 novakRole, level, branch_group 等自定义元数据
}

export interface Connection {
  id: string
  source: string
  target: string
  label?: string
  edgeType?: string              // 'curved' (默认) | 'straight' | 'step' 等
  sourcePosition?: 'top' | 'bottom' | 'left' | 'right'
  targetPosition?: 'top' | 'bottom' | 'left' | 'right'
  sourceHandle?: string
  targetHandle?: string
  style?: {
    strokeColor?: string
    strokeWidth?: number
    strokeDasharray?: string     // 已原生支持虚线！（非常适合跨分支交叉连接）
  }
  arrowheadDirection?: 'none' | 'source' | 'target' | 'both' // 已原生支持四态箭头！
  arrowheadLocked?: boolean      // 已原生支持锁定箭头（防止拖动节点时被自动翻转！）
  linkedFromConnectionId?: string // 旧版 1-to-N 从父边标签引出分支的机制
  curveOffset?: { x: number; y: number } // 弧线顶点偏移（当前仅 isAssociation 使用，可扩展给交叉连接）
}
```

### 4.3 概念图渲染管线与节点/连线组件实况

数据从后端到达 Vue Flow 画布的完整路径如下：
```text
spec JSON
  └─► diagramStore.loadFromSpec(spec, 'concept_map')       [stores/diagram/specIO.ts]
        ├─ 若含 spec.nodes[] → loadGenericSpec(spec)        [stores/specLoader/generic.ts] ← 100% 保留坐标与属性！
        └─ relayoutLoadedSpecNodes('concept_map', ...)      ← 原样返回，不破坏任何坐标！
  └─► vueFlowNodes (computed)                               [stores/diagram/vueFlowIntegration.ts]
        └─ diagramNodeToVueFlowNode(): concept_map 所有节点强制 draggable = true
  └─► vueFlowEdges (computed)                               [stores/diagram/vueFlowIntegration.ts]
        ├─ ⚠️ 注意：当前无条件调用 augmentConnectionWithOptimalHandles() 重算锚点（且用写死的 120×50 宽高）
        └─ splitMixedArrowHandleGroups() + 同锚点箭头去重
  └─► DiagramCanvas.vue (<VueFlow :nodes-connectable="false">)
        ├─ 节点组件：ConceptNode.vue ('concept') / LabelNode.vue ('label')
        └─ 连线组件：CurvedEdge.vue ('curved' 默认) / StraightEdge.vue ('straight')
```

**核心展示组件能力与已知陷阱核验**：

1. **`ConceptNode.vue`**（`frontend/src/components/diagram/nodes/ConceptNode.vue`）：
   - **已具备能力**：使用 `ResizeObserver`（`useNodeDimensions`）实时回写实测宽高；内置 `InlineEditableText.vue`（双击编辑 + **原生 Markdown & KaTeX 数学/化学公式渲染** + 双语第二行 + 协同编辑锁）；4 边共 **24 个透明 `<Handle>`**（每边主锚点 + `-8px`/`+8px` 偏移锚点）；选中态上方展示类 CmapTools 的汉堡菜单拖线手柄（`data-mg-concept-link-handle`）；支持全部 `borderStyle`（实/虚/点/双线）。
   - **⚠️ 陷阱 A（硬编码胶囊圆角）**：`ConceptNode.vue` 写死了 `borderRadius: '9999px'`（胶囊形），**忽略了 `style.nodeShape` 与 `style.borderRadius`**（尽管浮动工具栏 `CanvasNodeFloatingToolbar.vue` 会写入这些字段！）。
   - **⚠️ 陷阱 B（`topic` 节点强制劫持为“焦点问题”）**：只要 `data.nodeType === 'topic'`（或 `id === 'topic'`），组件会强制拼接不可删前缀 `焦点问题：` / `Focus question:`、**隐藏拖线手柄**、编辑时同步改写 `data.focus_question`，且 `nodeManagement.ts` 禁止删除该节点。
2. **`CurvedEdge.vue`**（`frontend/src/components/diagram/edges/CurvedEdge.vue`）：
   - **已具备能力**：基于 `getBezierPath({ curvature: 0.25 })` 绘制；通过 `splitBezierPathAtMidpoint` 把线分成两段，点击任意半段可直接切换箭头方向（`toggleConnectionArrowhead`）；支持 `style.strokeColor` / `strokeWidth` / `strokeDasharray`；标签位于 `<EdgeLabelRenderer>` 中点，双击可内联编辑；已实现 `linkedFromConnectionId` 单向 1-to-N 视觉扇出。
   - **⚠️ 局限**：边标签是纯文本 `<input>`（无 KaTeX），不能独立拖拽移动，也不能做多对一（N-to-1）汇聚；忽略 `curveOffset`（除非 `isAssociation === true`）。
3. **`LabelNode.vue`**（`frontend/src/components/diagram/nodes/LabelNode.vue`）：
   - 无边框透明背景 + `InlineEditableText`（支持 KaTeX），但**缺少 `<Handle>` 锚点**且耦合了思维图维度前缀逻辑，不建议直接混用，应新建干净的 `LinkingPhraseNode.vue`。

### 4.4 概念图交互编辑与导出机制（全部已验证支持可移动/可编辑/可新增！）

- **拖拽移动节点**：`nodesDraggable` 对 `concept_map` 为 `true`；拖拽过程开启网格吸附，松手后写入 `_customPositions[id]`、触发自动保存并记入撤销栈。**注意**：拖动时若连线未设 `arrowheadLocked: true`，会按上下坐标自动重算箭头方向。
- **双击编辑文本**：节点双击触发 `InlineEditableText` → 更新 `diagramStore.updateNode` + `pushHistory`；连线标签双击直接编辑。
- **新增节点**：支持**双击空白画布新增概念**、**右键菜单新增概念**、以及**从节点拖线手柄拖到空白处自动建新节点并连线**（`useDiagramCanvasConceptMapLink.ts`）。*(小缺陷：Ribbon 顶栏 `+` 按钮 `useNodeActions.ts:handleAddNode()` 尚未实现 `concept_map` 分支，需顺手补齐；`nodeManagement.ts:addNode()` 当前把节点类型硬限制在 `'topic'|'center'|'branch'`，扩展新节点类型时需放开。)*
- **拉线建立连接**：`<VueFlow :nodes-connectable="false">`，改由自定义全局指针跟踪（`useDiagramCanvasConceptMapLink.ts`）从节点/边标签汉堡手柄拉出实时贝塞尔预览线（`DiagramCanvasZoomPaneOverlays.vue`），松手调用 `diagramStore.addConnection()`。
- **删除节点与连线**：节点支持 `Delete`/`Backspace` 及右键删除；连线目前仅支持 **Ctrl/Cmd + 点击**删除（`useNodeActions.ts` 的键盘删除暂未处理 `selectedConnectionId`，需补 3 行代码支持选中连线按 Delete 删除）。
- **视口缩放**：桌面端 `concept_map` 为手动视口模式（`isDesktopConceptMapManualViewport === true`），加载或编辑时不会强制乱跳镜头；**生成完毕后需显式派发 `view:fit_to_canvas_requested` (`{ animate: true, userInitiated: true }`)** 让整张图自适应居中显示。
- **前端导出（PNG/SVG/PDF/DOCX/JSON/`.mg`）**：`useDiagramExport.ts` 通过 `html-to-image` 捕获 Vue Flow 容器，自动扫描 `.vue-flow__node` / `.vue-flow__edge-path` / `.edge-label` 包围盒，因此**新增的任何自定义 Vue Flow 节点与样式均天然兼容全部导出格式与服务端无头 PNG 导出**！

---

## 五、将“诺瓦克七步自动生成方案”接入 MindGraph 的精准挂接与最小改造清单

> **总体判断**：MindGraph 的底层基础设施（Vue Flow 自由拖拽画布、预排布坐标透传、四态锁定箭头、虚线边、KaTeX、Auto-Save、快照、WebSocket 多人协作、多 LLM 统一调度/缓存/计费、Playwright 导出）与我们的诺瓦克技术方案**契合度高达 90%**！只需极小范围、边界清晰的前后端改造即可达到**出版级诺瓦克层级概念图 + 全元素可拖拽可编辑**体验。

### 5.1 后端精准挂接点（复用全部底座，彻底替换旧生成逻辑）

1. **新建独立诺瓦克生成包**（如 `agents/novak_concept_map/`，完全隔离于黑名单中的 `agents/concept_maps/`）：
   - 继承 `BaseAgent`，实现我们 `07_end_to_end_technical_solution.md` 中的 **Step 1–6**（焦点问题解析 → 概念池分层 → 主干 DAG → 交叉连接挖掘 → NetworkX/Vossen 双层校验与自修正 → IHMC CXL 二分图折叠）+ **后端分层初始坐标计算（Sugiyama 布局）**，输出带精确 `(x, y)` 坐标的 **Canvas Persist Spec（`nodes[]` + `connections[]` + `focus_question` + 评分元数据）**；
   - 底层 LLM 调用走 `agents/core/llm_spec_stream.py:dispatch_llm_chat()`，自动复用多模型路由、SSE 阶段推送、限流、Token 缓冲记账与思维币结算。
2. **挂接现有主链路（6 个精准点位）**：
   - `agents/__init__.py` → 将 `AGENT_REGISTRY["concept_map"]` 切换为新 `NovakConceptMapAgent`；
   - `agents/core/workflow.py` → `_instantiate_agent()` 实例化新 Agent，移除旧 `concept_map_relationship_only` 短路分支；
   - `services/diagram/generation_result_cache.py` → 升级 `CACHE_SCHEMA_VERSION`（当前 `"v2"` → `"v3"`），避免命中 Redis 里缓存的旧版扁平概念图；
   - `services/diagram/semantic_spec_validation.py` → `is_canvas_persist_spec()` 已原生放行 `{nodes, connections}`，同时按需放宽 `_validate_concept_map()` 以兼容诺瓦克扩展字段；
   - `prompts/autocomplete_json_schema.py` & `agents/core/prompt_to_diagram_result.py` → 若仍走语义形态或单次 `/api/generate_png`，同步更新 `concept_map` Schema；
   - `config/features_config.py` / `.env` → 开启 `FEATURE_CONCEPT_MAP=True`。
3. **零改动自动复用的后端基础设施**：`POST/GET/PUT/DELETE /api/diagrams`、`diagram_snapshots`、Redis Write-Through 缓存、`.mg` 交换格式、`WS /api/ws/canvas-collab/{code}` 多人协作、`WS /api/ws/diagram-share/{id}` 分享同步、Playwright `/export-render` 无头 PNG 导出。

### 5.2 前端 6 项最小改造清单（解锁“原图级诺瓦克渲染 + 全元素可编辑可移动”）

| # | 目标能力 | 涉及文件 | 最小改动说明 |
| :-: | :--- | :--- | :--- |
| **1** | **支持真正的“共享连接词二分图”（1:N / N:1 / M:N + 连接词独立拖拽编辑 + KaTeX）** | 新增 `src/components/diagram/nodes/LinkingPhraseNode.vue`；注册至 `types/diagram.ts`、`types/vueflow.ts`、`diagramCanvasVueFlowTypes.ts`、`stores/diagram/nodeManagement.ts` | 新增约 100 行无边框透明/浅白底文本节点（复用 `InlineEditableText` 支持双击编辑与 KaTeX），自带 4 边中心 `<Handle>` 与拖线手柄，支持自由拖动与连线；`Concept → LinkingPhrase` 设 `arrowheadDirection: 'none', arrowheadLocked: true`，`LinkingPhrase → Concept` 设 `arrowheadDirection: 'target', arrowheadLocked: true`。 |
| **2** | **放开概念框形状与无框具体例子样式（复刻目标原图矩形/圆角/实例样式）** | `src/components/diagram/nodes/ConceptNode.vue` | 解除 `borderRadius: '9999px'` 硬编码，改为优先读取 `props.data.style?.borderRadius` 与 `props.data.style?.nodeShape`（复用现成的 `src/utils/nodeShapeStyle.ts`），并允许 `borderWidth: 0` 实现无边框/斜体具体例子节点。 |
| **3** | **解耦“焦点问题横幅”与“第 0 层根概念”** | `ConceptNode.vue`、`stores/diagram/nodeManagement.ts` | 避免根概念被强制加上 `"焦点问题："` 前缀并隐藏拖线手柄：仅对真正的焦点问题节点（如 `data.novakRole === 'focus_question'` 或旧图无 `novakRole` 的 `topic`）应用前缀；诺瓦克第 0 层根概念使用 `type: 'branch'` + `data.novakRole = 'root'`，享有完整连线与拖拽能力；顶部焦点问题以独立展示横幅/无连线标题节点呈现并绑定 `diagramStore.data.focus_question`。 |
| **4** | **保护初始分层锚点与优雅交叉连接弧线** | `src/composables/diagrams/conceptMapHandles.ts`、`src/stores/diagram/vueFlowIntegration.ts`、`src/components/diagram/edges/CurvedEdge.vue` | (a) `conceptMapHandles.ts` 优先使用 `nodeDimensions` 实测宽高而非写死的 `120×50`，且当连接显式声明 `handlesLocked: true`（或给定 `sourceHandle`/`targetHandle`）时不强行覆盖；(b) `CurvedEdge.vue` 对 `concept_map` 边开放 `curveOffset`（配合 `style.strokeDasharray`），让跨分支交叉连接以平滑虚线弧线优雅绕过中间层级。 |
| **5** | **接入新生成入口并解除旧拦截** | `src/composables/editor/autoCompleteValidation.ts`、`CanvasToolbarMindMap.vue`、`useCanvasToolbarApps.ts`、`DiagramCanvas.vue` 等 | 将画布“AI 生成概念图”入口从旧 `openConceptMapBrainstorm()` 切换为调用新的诺瓦克焦点问题生成弹窗 + `POST /api/generate_graph/stream`，收到结果后调用 `loadFromSpec(spec, 'concept_map')` 并派发 `view:fit_to_canvas_requested` (`{ animate: true, userInitiated: true }`) 自动居中框选全图。 |
| **6** | **交互体验细节补齐** | `src/composables/editor/useNodeActions.ts` | (a) 在 `handleDeleteNode()` 中补充支持选中连线（`selectedConnectionId`）时按 `Delete`/`Backspace` 直接删除连线；(b) 在 `handleAddNode()` 中补齐 `concept_map` 分支（点击工具栏 `+` 可直接新增概念节点或连接词节点）。 |

---

## 六、MindGraph 仓库工程规范与质量门禁备忘（摘自 `MindGraph-main/AGENTS.md`）

后续直接在 `MindGraph-main` 中编写代码时，必须严格遵守该仓库的 CI 纪律：
1. **Python 质量红线**：遵循 PEP 8，通过 `pylint` 与 `basedpyright` 全部检查；**严禁使用 `# pylint: disable`、`# noqa`、`# type: ignore` 内联抑制**；严格遵守四大硬化规则（禁止 `global-statement`、`protected-access`、`broad-except`、`import-outside-toplevel`），错误捕获使用 `services/utils/error_types.py` 的窄异常元组；单文件建议控制在 `600–800` 行以内。
2. **前端与 i18n 规范**：所有新增界面文案必须走 `vue-i18n`（从 `zh` 翻译，不直接硬编码双语模板）；提交前需通过 `npm run check`（`vue-tsc` + `eslint` + `prettier`）及 `./scripts/ci-local.sh`。
3. **运行限制**：按 `.cursor/rules/no-app-or-browser.mdc` 约束，开发改动后由用户自行启动应用和在浏览器验证，不擅自拉起前后端常驻进程，不擅自 `git commit / push`。
