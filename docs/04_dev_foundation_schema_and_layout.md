# 04. 面向自动生成开发的工程基础：数据结构、约束规则与布局方案

本文件将前序调研的诺瓦克理论与规范，翻译为后续工程开发可直接落地的**数据模型（CXL / JSON）**、**视觉与层级布局规范**以及**端到端自动生成架构建议**。

---

## 1. 关键工程洞察：为什么要采用“二分图”模型？

通过深度拆解 IHMC 官方软件 CmapTools 的底层格式 **CXL（Concept Mapping Extensible Language）** 以及 Novak & Cañas 的官方原图（如 [`01_concept_map_about_concept_maps.png`](../examples/images/01_concept_map_about_concept_maps.png)、[`02_why_do_we_have_seasons.png`](../examples/images/02_why_do_we_have_seasons.png)），我们发现一个极其关键的建模事实：

> **真实的诺瓦克概念图不是简单的 `(Node A) --[label]--> (Node B)` 边标注图，而是由“概念节点（Concept）”与“连接短语节点（Linking Phrase）”交替连接构成的二分有向图（Bipartite Directed Graph）。**

**为什么这在工程和视觉上极其重要？**
在官方示例 `02_why_do_we_have_seasons.png` 中：
- `[白昼长度]` 和 `[太阳地平高度]` **共同汇聚**到同一个连接短语 `决定于 (is determined by)`，再**同时发散**指向 `[地轴 23.5° 倾角]` 和 `[公转轨道位置]`。
- 如果采用简单带标签边，就必须画 4 条重叠交叉的独立长线，重复写 4 遍 `决定于`，导致画面极度杂乱；而采用**连接短语独立建模（共享连接词节点）**，既完全符合 IHMC CXL 标准，又能极大减少视觉冗余和文字重复！

### IHMC CXL 官方核心 XML 结构参考

```xml
<map>
  <concept-list>
    <concept id="c1" label="Seasons"/>
    <concept id="c2" label="Amount of Sunlight"/>
  </concept-list>
  <linking-phrase-list>
    <linking-phrase id="lp1" label="are determined by"/>
  </linking-phrase-list>
  <connection-list>
    <connection from-id="c1" to-id="lp1"/>
    <connection from-id="lp1" to-id="c2"/>
  </connection-list>
</map>
```

> **开发优势**：内部数据结构采用与 CXL 同构的 JSON Schema 后，系统既可以轻松渲染为 SVG/PNG/Canvas，也可以**一键导出标准 `.cxl` 文件**，直接在 IHMC CmapTools 中打开二次编辑！

---

## 2. 推荐的核心 JSON 数据模型设计

推荐在项目内部采用如下分层清晰、易于 LLM 生成也易于程序校验的 JSON Schema（完整实例见 [`../examples/sample_novak_cmap.json`](../examples/sample_novak_cmap.json)）：

```jsonc
{
  "schema_version": "1.0",
  "meta": {
    "title": "概念图标题",
    "focus_question": "明确的焦点问题（如：为什么地球上会有四季变化？）",
    "domain": "学科/领域",
    "language": "zh-CN"
  },
  "parking_lot": [
    // 可选：概念池中间产物（便于溯源与人机协同增删）
    { "label": "概念名", "generality_rank": 1, "used": true }
  ],
  "concepts": [
    {
      "id": "c1",
      "label": "四季",
      "level": 0,                 // 0 = 顶层根概念，数值越大越具体
      "node_type": "concept",     // "concept" | "example"（区分抽象概念与具体实例）
      "branch_group": "root",     // 所属主分支标识（便于判定交叉连接与分支配色）
      "source_evidence": "..."    // 可选：来源文本依据（用于 RAG 防幻觉）
    }
  ],
  "linking_phrases": [
    {
      "id": "lp1",
      "label": "决定于",
      "proposition_type": "dynamic", // "static" | "dynamic"
      "is_cross_link": false         // 是否属于跨分支交叉连接
    }
  ],
  "connections": [
    // 严格交替：concept -> linking_phrase -> concept
    { "from": "c1", "to": "lp1" },
    { "from": "lp1", "to": "c2" }
  ],
  "propositions": [
    // 由 connections 自动派生或显式存储，用于语义核验与自动评分
    {
      "from_concept": "c1",
      "linking_phrase": "lp1",
      "to_concept": "c2",
      "statement": "四季决定于太阳光照量",
      "proposition_type": "dynamic",
      "is_cross_link": false
    }
  ]
}
```

> **工程技巧**：让 LLM 输出时，可以先让 LLM 输出更符合直觉的 `concepts`（带 `level`、`branch_group`、`node_type`）和 `propositions`（三元组列表），再由**确定性算法**自动合并可共享的 `linking_phrases` 生成二分图 `connections`！这样既降低了 LLM 输出格式的出错率，又获得了 CXL 级别的优雅视觉排版。

---

## 3. 层级布局算法与视觉渲染规范

### 3.1 层级布局引擎选型对比

为了严格保证**自上而下的诺瓦克层级结构（Top-Down Layered Layout）**，核心应采用 **Sugiyama 分层图布局算法**（按层分配 Y 坐标 → 减少边交叉重排 X 顺序 → 坐标对齐与样条布线）：

| 布局引擎 | 技术栈 | 优势 | 局限 | 推荐场景 |
| :--- | :--- | :--- | :--- | :--- |
| **ELK.js (`layered`)** | TypeScript / JS（前端/Node） | 支持严格分层约束（`elk.layered`）、端口与边标签避让、支持子图与交叉线优化，现代前端最强大 | 配置项较丰富，需做一次默认参数封装 | **Web 交互式概念图生成与编辑（首选）** |
| **Graphviz (`dot`)** | CLI / Python (`graphviz`) / WASM (`@viz-js/viz`) | 学术级经典 Sugiyama 实现，`rankdir=TB` + `rank=same` 精确锁定层级，`constraint=false` 完美处理交叉连接不破坏层级！ | 样式定制不如前端 SVG/Canvas 灵活 | **后端/Python 批量生成高质量静态 SVG/PNG（首选）** |
| **Dagre / Cytoscape-dagre** | JS | 轻量易上手，快速实现基础分层 | 维护放缓，复杂边标签与共享连接词避让较弱 | 轻量原型验证 |
| **Mermaid (`flowchart TD`)** | Markdown / JS | 极简文本语法，适合快速预览 | 对多对多共享连接词、层级锁定与交叉连接样式控制较弱 | 文本调试与快速草图 |

> **关键布局技巧（针对交叉连接不破坏层级）**：  
> 在分层布局中，如果把**交叉连接（Cross-links）**与主干边同等对待，布局器可能会把底层节点生生拉歪。正确做法是：
> 1. 仅使用**主干层级边**计算节点的层级（`rank` / `Y` 坐标），或在布局引擎中显式按 `concept.level` 固定层级；
> 2. 将交叉连接标记为 `constraint=false`（Graphviz）或低层级权重边，最后用平滑曲线（贝塞尔曲线/正交折线）叠加绘制并做避让。

### 3.2 视觉设计规范（总结自 IHMC 官方样例）

1. **焦点问题区（Header）**：置于画布最顶部居中，明确展示 `焦点问题：...`。
2. **概念节点（Concept Nodes）**：
   - 使用清晰的**矩形或圆角矩形**（带边框与柔和浅底色，字体加粗或常规清晰无衬线体）。
   - 可选：按顶层主分支采用柔和的**分支边框色/浅底色编码**（参考 NASA 样例 `07_nasa_mars_exploration_home.png`），既不花哨又能一眼识别知识模块与跨分支交叉连接。
   - **层高视觉梯度（可选增强）**：第 0 层根概念字号略大、边框略粗，强化自上而下的视觉层级锚点。
3. **具体例子节点（Example Nodes）**：
   - 位于最底层，采用**无边框纯文本**、**虚线边框**或斜体淡色标签，与抽象概念节点形成明确视觉区分。
4. **连接词（Linking Phrases）**：
   - **不加外框**，以纯文字置于连接线中段（可用白色背景垫底遮挡穿过文字的线条，保证零文字遮挡，完全复刻样例 `01` 和 `02` 的清爽质感）。
   - 字号略小于概念节点，字重常规，必要时支持自动换行避免超宽。
5. **连线与箭头（Connections & Cross-links）**：
   - 统一绘制清晰的**单向/双向箭头**指向目标概念，杜绝阅读方向歧义。
   - **主干层级边**：实线（深灰/黑色），自然向下延伸。
   - **交叉连接边**：建议采用**虚线（dashed）或不同色系弯曲实线**（参考样例 `09` 与 `10`），让读者一眼捕捉到跨分支的“综合贯通”洞见。

---

## 4. 推荐的端到端自动生成架构（下一阶段开发蓝图）

结合诺瓦克七步法与现代 LLM + 符号校验（Neuro-Symbolic）最佳实践，建议下一阶段采用**五阶段可控管线**：

```text
[输入：主题 / 焦点问题 / 源文本(PDF/Markdown)]
                      │
                      ▼
  Stage 1: 焦点问题锚定与概念池抽取 (Focus Question & Parking Lot)
           - 提炼/确认焦点问题
           - 抽取 15–25 个候选核心概念，规范化去重，估算抽象度
                      │
                      ▼
  Stage 2: 层级骨架构建与主干命题生成 (Hierarchical Skeleton)
           - 确定顶层根概念 (Level 0) 与 2–4 个主分支
           - 逐层展开下位概念，生成精确动词/动态连接词
                      │
                      ▼
  Stage 3: 综合贯通与实例化增强 (Cross-links & Examples)
           - 跨分支检索潜在因果/机制关联，生成高价值交叉连接
           - 按需在叶节点补充具体实例 (node_type="example")
                      │
                      ▼
  Stage 4: 符号校验 + 诺瓦克评分闭环 (Validator & Critic Loop)
           - 确定性图检查（连通性、层级递减、防链状/辐条退化、字数与禁用词）
           - 语义核验与 Novak-Gowin 评分；未达阈值则带反馈定向修订
                      │
                      ▼
  Stage 5: 二分图归一化与层级渲染导出 (Bipartite Layout & Export)
           - 合并共享连接词 -> 标准 JSON / IHMC CXL
           - Sugiyama 分层布局 (ELK.js / Graphviz) -> 交互式 Web / SVG / PNG
```
