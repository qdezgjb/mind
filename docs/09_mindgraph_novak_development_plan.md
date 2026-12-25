# 09. 基于 MindGraph 现有架构的诺瓦克层级概念图开发路径（平台适配版）

> **核心原则**：
> 1. **严禁参考黑名单代码**：完全不复用 `MindGraph-main` 中原有的废弃概念图生成逻辑（详见 [`08_mindgraph_platform_architecture_reference.md`](08_mindgraph_platform_architecture_reference.md) 第一章）。
> 2. **最大化复用平台底座**：深度借力 MindGraph 已有的 `POST /api/generate_graph/stream`（SSE 流式管线）、`dispatch_llm_chat()`（多模型路由/限流/Token 计费/单飞缓存）、`loadGenericSpec()`（预排布坐标透传）、Vue Flow 画布交互、自动保存、快照、撤销重做、学习单、导出与多人协作。
> 3. **目标对标**：在 MindGraph 画布内实现**输入一个焦点问题 → 全自动生成对标诺瓦克 Figure 1 出版级水准的概念图，且每个概念框、每个共享连接词、每条连线均可自由移动、编辑、增删**。

---

## 一、结合 MindGraph 已有逻辑做的 5 项关键流程调整

相比通用独立方案（文档 `07`），接入 MindGraph 现有平台后，我们在架构和流程上做出以下 **5 项精准适配调整**：

| 调整点 | 原通用方案设想 | 结合 MindGraph 平台后的最优调整 | 带来的工程收益 |
| :--- | :--- | :--- | :--- |
| **1. 输出格式直接对齐“画布持久化 Spec”** | 输出自定义 Novak JSON 再写前端 Adapter | 后端新 Agent 直接输出 MindGraph 原生 **Canvas Persist Spec**（`{ type: "concept_map", focus_question, nodes: [...], connections: [...], novak_meta: {...} }`） | 后端 `is_canvas_persist_spec()` 原生放行；前端 `loadGenericSpec()` **100% 原样保留坐标与样式**；自动保存、快照、`.mg`、WebSocket 协作、Playwright 导出**零改动全部兼容** |
| **2. 布局引擎改用纯 Python Sugiyama（零外部依赖）** | 依赖系统安装 Graphviz `dot` 或前端 ELK.js | 后端直接使用已安装的 **`networkx 3.7` + 纯 Python 诺瓦克定制 Sugiyama 分层布局器**计算精准 `(x, y, width, height)` 与 `curveOffset` | 无需在 Windows/Linux 安装系统级 Graphviz；精准支持按 `level` 锁层、横向定义链（`rank=same`）、共享连接词重心对齐、相邻分支排序最小化边交叉；前后端零布局抖动 |
| **3. 接入现有双入口 & SSE 进度条** | 另起一套独立 API 和页面 | 直接复用 **`POST /api/generate_graph/stream`**，打通两大现有入口：① 首页 `/mindgraph` 选中概念图输入焦点问题；② 画布 `/canvas?type=concept_map` 点击 AI 生成按钮（替换旧 `openConceptMapBrainstorm`） | 零重复造轮子；复用现有登录态、CSRF、单飞缓存、限流、计费与 SSE 进度反馈 |
| **4. 跳过旧版 `extract_prompt_requirements`** | 沿用平台统一 Stage-2 需求抽取 | 在 `agents/core/workflow.py` 中对 `concept_map` 跳过旧版占位符 `extract_prompt_requirements()`，直接把用户原始焦点问题透传给新 `NovakConceptMapAgent` | 避免被旧 `prompts/requirements_schemas.py` 扁平模板污染，且省掉 1 次多余 LLM 调用 |
| **5. 最小侵入式前端 6 点升级** | 重写整套画布组件 | 仅新增 **1 个轻节点组件 `LinkingPhraseNode.vue`**，并对 `ConceptNode.vue`、`CurvedEdge.vue`、`conceptMapHandles.ts`、`useNodeActions.ts` 等做精准小改 | 100% 保留 MindGraph 现有的 KaTeX 数学公式、双语第二行、学习单挖空、演示模式、悬浮样式条、拖线建节点与全部导出格式 |

---

## 二、总体端到端数据流（MindGraph 平台内运转全景）

```text
[用户入口 A: /mindgraph 选“概念图”输入焦点问题]
[用户入口 B: /canvas?type=concept_map 点“AI生成”输入焦点问题]
                           │
                           ▼  POST /api/generate_graph/stream (复用现有 SSE 协议)
┌────────────────────────────────────────────────────────────────────────────┐
│  MindGraph 后端：agents/novak_concept_map/ (全新隔离模块，不碰旧代码)        │
│                                                                            │
│  [Step 1] FocusAnalyzer        — 解析动态焦点问题、根概念(Level 0)、3–4主分支 │
│  [Step 2] ParkingLotRanker     — 生成 18–26 精炼概念池，去重分层(Level 0~5) │
│  [Step 3] BackboneBuilder      — 构建自上而下 DAG 主干 + 动态连接词 + 横向链 │
│  [Step 4] CrossLinkSynthesizer — 挖掘 2–5 条相邻分支高价值交叉连接           │
│  [Step 5] ValidatorCriticLoop  — NetworkX/Vossen 拓扑硬检 + Novak 评分返修  │
│  [Step 6] BipartiteFolder      — 折叠 1:N / N:1 / M:N 共享连接词为二分图     │
│  [Step 7] NovakLayeredLayout   — 纯 Python Sugiyama 算坐标/锚点/交叉弧线     │
│           └─ 输出 MindGraph 原生 Canvas Persist Spec (nodes + connections)  │
└────────────────────────────────────────────────────────────────────────────┘
                           │  SSE event="complete" { spec, diagram_type: "concept_map" }
                           ▼
┌────────────────────────────────────────────────────────────────────────────┐
│  MindGraph 前端：Vue Flow 画布 (DiagramCanvas.vue)                          │
│                                                                            │
│  1. loadFromSpec(spec, 'concept_map') → loadGenericSpec() 原样加载坐标      │
│  2. 自动派发 view:fit_to_canvas_requested 居中框选全图                       │
│  3. 节点渲染：                                                              │
│     • ConceptNode.vue      — 深靛蓝矩形概念框 / 根概念加粗 / 无框斜体例子    │
│     • LinkingPhraseNode.vue— 无边框可拖拽共享连接词（支持 KaTeX 与拉线）     │
│     • Focus Question 横幅  — 顶部独立展示焦点问题，不抢占根概念拖线手柄      │
│  4. 连线渲染：CurvedEdge.vue                                                │
│     • 概念 → 连接词：实线无箭头 (arrowheadDirection='none', locked=true)    │
│     • 连接词 → 概念：实线锐箭头 (arrowheadDirection='target', locked=true)  │
│     • 跨分支交叉连接：平滑虚线/弧线 (strokeDasharray + curveOffset)          │
│  5. 全交互编辑：自由拖拽、双击改字、新增概念/连接词、拉线、Delete 删边、      │
│     自动保存、10 版本快照、PNG/SVG/PDF/.mg 导出、多人协同全量开箱即用！      │
└────────────────────────────────────────────────────────────────────────────┘
```

---

## 三、分阶段实施路线（5 个清晰里程碑，每步均可独立验收）

遵循“**先建核心引擎与排版标杆 → 再打通前端原图级显示 → 再接通全自动 LLM 生成流 → 最后打磨交互与质检闭环**”的稳健顺序，每完成一个阶段你都能直观看到实际效果：

---

### 阶段 1（M1）：前端 Vue Flow 诺瓦克渲染与编辑能力升级（先让画布“画得出、改得动”原图级效果！）

> **为什么先做 M1？** 因为你已经登录了本地 MindGraph！先花最小改动把画布的“显示与编辑底座”铺好，我们立刻拿一份**手工构造的《概念图》Figure 1 +《四季成因》标准二分图 Spec** 直接喂进画布验收——亲眼确认你的 MindGraph 画布已经能 100% 呈现目标原图级的视觉质感，且每个概念、连接词、连线都可自由拖拽编辑！

- **具体开发任务**：
  1. **新增无边框共享连接词节点 `LinkingPhraseNode.vue`**（`frontend/src/components/diagram/nodes/LinkingPhraseNode.vue`）：
     - 无外框、白底微留白（线绝不穿字）、居中粗体小字号，复用 `InlineEditableText`（原生支持双击编辑 + KaTeX 公式）；
     - 4 边中心 `<Handle>`（`source/target-{top,bottom,left,right}`）+ 选中态拖线手柄（可从已有连接词直接拖出新箭头连向新概念，实现 1:N / N:1 手工编辑）；
     - 注册至 `types/diagram.ts`（`NodeType` 加 `'linking_phrase'`）、`types/vueflow.ts`、`diagramCanvasVueFlowTypes.ts`、`stores/diagram/nodeManagement.ts`（`addNode` 放行 `'linking_phrase'`）。
  2. **升级 `ConceptNode.vue` 样式与角色解耦**：
     - 放开 `borderRadius: '9999px'` 硬编码，改为读取 `style.nodeShape` / `style.borderRadius`（复用 `nodeShapeStyle.ts`），并将 `borderWidth` 判断从 `||` 改为 `??` 以支持 `borderWidth: 0` 无边框斜体**具体例子**；
     - 解耦“焦点问题”与“第 0 层根概念”：仅当 `isTopic && !data.novakRole`（兼容旧图）或 `data.novakRole === 'focus_question'` 时加 `"焦点问题："` 前缀；诺瓦克第 0 层根概念（`data.novakRole === 'root'`）保留完整拖线手柄与自由编辑能力。
  3. **升级连线锚点保护与交叉弧线路由**：
     - `frontend/src/composables/diagrams/conceptMapHandles.ts` & `vueFlowIntegration.ts`：优先读取实测 `nodeDimensions`（替代写死的 `120×50`），当连接携带显式 `sourceHandle`/`targetHandle`（且 `handlesLocked: true`）时不强行覆写（拖动节点时再按需动态更新未锁定锚点）；
     - `frontend/src/components/diagram/edges/CurvedEdge.vue`：向 `concept_map` 开放 `curveOffset` 控制点偏移，让跨分支虚线交叉连接优雅外绕避让；
     - `frontend/src/composables/editor/useNodeActions.ts`：补齐**选中连线按 `Delete`/`Backspace` 删除** + 工具栏 `+` 按钮新增概念/连接词节点。
- **阶段 1 验收标准**：
  - 在浏览器 `http://localhost:41732/canvas` 加载标准测试 Spec，视觉效果直接对标你上传的 Figure 1 原图；
  - 所有概念框、共享连接词均可单独拖拽、双击改字、新增节点、拉线建连、按 Delete 删除并自动保存刷新不丢。

---

### 阶段 2（M2）：后端诺瓦克数据模型、双层校验器、二分图折叠与纯 Python 分层布局引擎

> **目标**：把确定性工程底座写扎实（不依赖大模型随机性，纯 Python 单元测试 100% 可验证）。

- **新建完全隔离的后端模块**：`MindGraph-main/agents/novak_concept_map/`
  - `schema.py`：Pydantic 强类型定义（`FocusBrief`、`NovakConcept`、`NovakProposition`、`NovakGraphIR`、`NovakValidationReport`、`NovakScoreSummary`）；
  - `validator.py`：第一层确定性符号校验（基于已安装的 `networkx`）——连通性、主干 DAG 无环、层级递减、字数/禁用连接词拦截、**Vossen et al. (2025) 5 大度数特征防 Chain/Spoke 退化**、动态命题占比、Novak-Gowin 基础定量评分；
  - `bipartite_folder.py`：确定性二分图折叠算法——自动把 1:N 发散、N:1 汇聚、M:N 共享连接词归并为独立 `linking_phrase` 节点，拆分为 `Concept —(无箭头)— LinkingPhrase —(箭头)→ Concept`；
  - `layout_engine.py`：纯 Python **诺瓦克定制 Sugiyama 分层布局器**——精确估算中/英文自动换行后节点宽高、按 `level` 纵向分层、对齐 `horizontal_chain` 同层定义链、按 `branch_group` 左右排列枚举最小化边交叉、共享连接词质心定位、防重叠碰撞推开、计算跨分支 `curveOffset` 避让弧线；
  - `mindgraph_adapter.py`：将排布好的二分图一键转换为 MindGraph 原生 **Canvas Persist Spec**（含出版级默认配色 `#1B2A7A` 深靛蓝框、纯白底、实线/虚线交叉连接、锁定四态箭头、顶部焦点问题节点与 `focus_question` 字段），并支持附带导出标准 IHMC **`.cxl` XML**。
- **阶段 2 验收标准**：
  - 全部通过 `pytest` 单元测试、`pylint` 与 `basedpyright` 零告警；
  - 将手工写的《概念图》与《四季成因》原始三元组 IR 输入 `bipartite_folder → layout_engine → mindgraph_adapter`，自动输出的 Canvas Spec 导入 MindGraph 画布即可呈现近零交叉、16:10 舒展比例的出版级画面！

---

### 阶段 3（M3）：后端多阶段 LLM 诺瓦克生成管线与自修正闭环

> **目标**：打通“输入任意中/英文焦点问题 → 调 DeepSeek 自动产出高质量诺瓦克概念图”的智能大脑。

- **在 `agents/novak_concept_map/` 下新增 LLM 生成模块**：
  - `prompts/`（YAML / 独立模块，中英双语）：
    - **Stage 1 Prompt (`focus_analyzer`)**：焦点问题解析 → 动态焦点问题 + 唯一 Level-0 根概念 + 3–4 互补知识视角；
    - **Stage 2 Prompt (`parking_lot`)**：生成 18–26 个去重精炼概念池 + `level (0..5)` + `branch_group` + `concept/example` 分类；
    - **Stage 3 Prompt (`backbone`)**：构建自上而下层级主干命题（要求动态动词 $\ge 40\%$、统一共享连接词用语、可选标记紧凑横向定义链）；
    - **Stage 4 Prompt (`cross_links`)**：多视角反思挖掘 2–5 条相邻分支高价值交叉连接；
    - **Stage 5 Prompt (`critic_refine`)**：当 `validator.py` 报错或语义核验发现箭头反转/事实瑕疵时，携带精确错误清单执行定点局部修复（最多 2 轮）。
  - `agent.py`（`NovakConceptMapAgent(BaseAgent)`）：
    - 统一通过 MindGraph 现成的 `dispatch_llm_chat()` 调用大模型（自动走你配好的 DeepSeek，后续切换 Qwen/Claude/Gemini 零改动）；
    - 实时向前端推送每一步的 SSE `progress` 事件（让用户在画布看到当前走到第几步！）。
- **阶段 3 验收标准**：
  - 用 5 个不同学科的中英文焦点问题（如“什么是概念图？”、“为什么地球上会有四季？”、“光合作用如何将光能转化为化学能？”、“Transformer 架构是如何工作的？”、“细胞呼吸与光合作用有什么联系？”）批量端到端跑测，全部通过符号门禁且 Novak 评分优良。

---

### 阶段 4（M4）：接入 MindGraph 全链路入口与联调验证

> **目标**：把新引擎正式无缝挂接到 MindGraph 前后端主链路，彻底绕开所有黑名单旧代码。

- **后端精准挂接（仅改 5 个文件）**：
  1. `agents/__init__.py`：`AGENT_REGISTRY["concept_map"] = NovakConceptMapAgent`；
  2. `agents/core/workflow.py`：`_instantiate_agent()` 实例化 `NovakConceptMapAgent`，并对 `concept_map` 跳过旧版 `extract_prompt_requirements()`、移除旧 `concept_map_relationship_only` 短路；
  3. `agents/core/prompt_to_diagram_result.py`：`coerce_prompt_to_diagram_spec()` 遇到含 `nodes[] + connections[]` 的 Canvas Persist Spec 直接原样返回不裁切；
  4. `services/diagram/generation_result_cache.py`：升级 `CACHE_SCHEMA_VERSION` 防止命中旧缓存；
  5. `services/diagram/semantic_spec_validation.py`：核验 `is_canvas_persist_spec()` 放行新 Spec，保存/快照/导出全链路畅通。
- **前端精准挂接**：
  1. **首页 `/mindgraph`**：选中概念图卡片输入焦点问题 → 直接走新流生成并跳进 `/canvas` + 自动 `fitView` 居中；
  2. **画布 `/canvas?type=concept_map`**：解除 `autoCompleteValidation.ts` 的旧拦阻，把画布 AI 按钮从废弃 `openConceptMapBrainstorm()` 切换为简洁的**“输入焦点问题生成诺瓦克概念图”弹窗**，生成完毕自动加载并居中适配视野。
- **阶段 4 验收标准**：
  - 你在浏览器 `http://localhost:41732` 亲自输入任意焦点问题 → 20–40 秒内画布呈现完整出版级诺瓦克层级概念图 → 拖拽节点/连接词、双击改字、新增节点、拉线、保存刷新、导出 PNG/SVG/PDF 全部顺畅无报错！

---

### 阶段 5（M5，可选产品化增强）：体验打磨与高级诺瓦克功能

在 M1–M4 核心闭环跑通并让你满意后，可按需迭代以下高价值特性：
1. **一键重新自动排布（Auto Re-layout）**：用户增删很多节点后，点击按钮重新调用 Sugiyama 布局整理版面（支持锁定手动拖过的节点）；
2. **侧边栏“概念池（Parking Lot）+ 诺瓦克实时评分”面板**：展示未上图的候选概念（拖拽即上画布）以及实时 Novak-Gowin 得分/结构诊断；
3. **基于上传文档生成（PDF / Markdown / Word）**：复用 MindGraph 已有文档解析与 RAG 能力，结合“章节级骨架 + 段落级细节 + 原文证据溯源”；
4. **一键导出 IHMC `.cxl` 文件**：与官方 CmapTools 互通。

---

## 四、开发纪律与代码质量承诺

遵循 `MindGraph-main/AGENTS.md` 规范：
- 所有新增 Python 代码均通过 `pylint`（含四大硬化规则，**零内联 disable/noqa/type:ignore**）与 `basedpyright`；
- 所有新增前端 TypeScript/Vue 代码通过 `vue-tsc` + `eslint` + `prettier`，新增 UI 文案走 `vue-i18n`；
- 新代码放在独立目录 `agents/novak_concept_map/`，尽量最小化修改 MindGraph 原有公共文件，保持可维护性与低回归风险。
