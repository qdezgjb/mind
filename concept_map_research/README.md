# 诺瓦克层级概念图（Novak Hierarchical Concept Map）调研与开发基础库

本项目旨在分阶段实现**诺瓦克层级概念图的自动生成系统**。本目录保存了第一阶段（理论与规范调研阶段）的全部研究成果、权威参考文献、经过视觉校验的标准样例图片以及面向后续工程开发的数据结构原型，为后续的 LLM 抽取、结构校验、层级自动布局与质量评估模块提供统一依据。

---

## 目录结构

```text
concept map/
├── README.md                                       # 本文件：调研总览与后续开发路线图
├── docs/
│   ├── 01_novak_concept_map_definition.md          # 1. 诺瓦克概念图定义、认知理论基础与八大核心要素
│   ├── 02_hierarchy_and_construction.md            # 2. 层级结构规范、标准七步构建法、与思维导图/知识图谱的辨析
│   ├── 03_evaluation_and_quality_metrics.md        # 3. 质量评价体系：诺瓦克-高文评分法、Kinchin 拓扑分类与语义指标
│   ├── 04_dev_foundation_schema_and_layout.md      # 4. 工程开发基础：CXL/JSON 数据模型、约束规则、视觉布局与生成管线
│   ├── 05_literature_review_auto_generation.md     # 5. 概念图自动生成学术文献深度综述（2004–2026，含 LLM/神经符号/评测）
│   ├── 06_github_projects_and_code_survey.md       # 6. GitHub 论文配套源码与社区开源方案深度调查报告（15 个仓库剖析）
│   ├── 07_end_to_end_technical_solution.md         # 7. 焦点问题→出版级诺瓦克层级概念图 完整七步技术方案（开发蓝图）
│   ├── 08_mindgraph_platform_architecture_reference.md # 8. MindGraph 平台源码架构、Vue Flow 节点渲染与旧代码黑名单参考
│   └── 09_mindgraph_novak_development_plan.md      # 9. 适配 MindGraph 平台逻辑的五阶段开发路径（M1–M5 实施计划）
├── examples/
│   ├── images/                                     # 10 张权威来源概念图样例（8张层级正例 + 1张反例 + 1张径向变体对照）
│   ├── EXAMPLES_CATALOG.md                         # 全部样例图片的逐张结构拆解与开发参考点
│   └── sample_novak_cmap.json                      # 经典案例《四季成因》的标准 JSON 结构化原型
└── references/
    ├── REFERENCES.md                               # 权威论文、官方规范、CXL 标准与布局算法参考清单
    ├── LITERATURE_MATRIX.md                        # 30+ 篇概念图自动生成核心文献结构化索引矩阵（2004–2026）
    ├── Novak_Canas_2008_TheoryUnderlyingConceptMaps.pdf
    ├── Zhai_2025_LLM_ConceptMapGeneration_SystematicReview_arXiv2509.14554.pdf
    ├── Falke_Gurevych_2017_BringingStructureIntoSummaries_arXiv1704.04452.pdf
    ├── Lu_Dong_Yang_2021_GT_D2G_ConceptMapGeneration_arXiv2110.15720.pdf
    └── Vossen_2025_ConceptMapAssessmentStructure_arXiv2503.22741.pdf
```

---

## 核心调研结论速览

1. **严格定义**：诺瓦克概念图（Joseph D. Novak, 1972）是植根于**奥苏贝尔有意义学习理论（Ausubel's Assimilation Theory）**的知识表征工具，通过**层级化的概念节点**与**带连接词的有向连线**构成可读的**命题（Propositions）**，并围绕明确的**焦点问题（Focus Question）**组织知识。
2. **与思维导图/知识图谱的核心边界**：
   - **绝非思维导图（Mind Map）**：思维导图以单一中心发散、无连接词、罕有跨分支连接；诺瓦克概念图要求**自上而下的包容性层级**、**强制显式连接词**（构成完整语义命题）以及**跨分支的交叉连接（Cross-links）**。
   - **不同于开放知识图谱（Knowledge Graph）**：概念图面向人类认知理解与教学，强调**焦点问题约束**、**可控认知负荷（推荐 15–25 个核心概念）**与**清晰的顶层到底层抽象递减**。
3. **关键工程发现（来自 IHMC 官方 CXL 标准与原图分析）**：
   - 真实的诺瓦克概念图在拓扑上常表现为**“概念节点 — 连接短语节点 — 概念节点”的二分有向图**（而非简单的带标签边），从而优雅地支持“共享连接词”的一对多（1-to-N）与多对一（N-to-1）汇聚表达。
   - 高质量概念图需具备**动态因果命题（Dynamic Propositions）**与**跨分支交叉连接（Cross-links）**，避免退化为扁平的“辐条图（Spoke）”或线性无分叉的“链状图（Chain/String）”。

---

## 推荐的后续分步开发路线

| 阶段 | 目标 | 依赖本阶段产出 |
| :--- | :--- | :--- |
| **Phase 1（已完成）** | 理论调研、权威样例收集、评价指标与工程规范确立 | `docs/`、`examples/`、`references/` |
| **Phase 2** | 定义正式 Schema（JSON / CXL 互转）与图结构校验器（Validator） | `04_dev_foundation_schema_and_layout.md`、`sample_novak_cmap.json` |
| **Phase 3** | 实现基于 LLM 的多阶段抽取与构建管线（焦点问题 → 概念池 → 层级排序 → 命题连接 → 交叉连接） | `02_hierarchy_and_construction.md` |
| **Phase 4** | 实现自上而下层级布局与渲染引擎（ELK.js / Graphviz DOT / SVG 导出，支持共享连接词与交叉连接样式） | `04_dev_foundation_schema_and_layout.md`、`examples/images/` |
| **Phase 5** | 构建自动化评分与迭代优化闭环（基于诺瓦克-高文评分 + Kinchin 拓扑检测 + 语义准确性校验） | `03_evaluation_and_quality_metrics.md` |
