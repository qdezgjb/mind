# 因果循环图（Causal Loop Diagram, CLD）系统调研与研发基础库

本项目沿用前期**诺瓦克层级概念图（Novak Concept Map）**的“理论规范 → 构建方法与反例辨析 → 质量评价与自动评分 → 数据模型与布局算法 → 学术自动生成综述 → 主流软件与开源生态 → 平台端到端工程蓝图”七维调研范式，系统梳理**因果循环图（Causal Loop Diagram, CLD）**的全部理论依据、权威标准、主流工具与 AI 自动生成/评测方案，为 MindGraph 平台引入系统思维高级图示（`causal_loop_diagram`）奠定工程底座。

---

## 目录结构

```text
causal_loop_diagram_research/
├── README.md                                       # 本文件：调研总览、核心结论与 M1–M5 研发路线图
├── docs/
│   ├── 01_cld_definition_and_theory.md             # 1. 定义、系统动力学理论根基（Forrester/Sterman/Meadows/Senge/Richardson）与八大核心要素
│   ├── 02_construction_and_system_archetypes.md    # 2. 标准七步构建法、变量命名铁律、极性判定法则、十大系统基模与跨图示边界辨析
│   ├── 03_evaluation_and_automated_scoring.md      # 3. 质量评价体系与自动评分调研（Kastens 2024 量表、图论环路检测与神经符号评分蓝图）
│   ├── 04_dev_foundation_schema_and_layout.md      # 4. 工程开发基础：JSON / XMILE 数据模型、图论硬约束、环形/环基/曲线防交叉布局引擎
│   ├── 05_literature_review_auto_generation.md     # 5. 因果循环图自动生成学术文献综述（NLP 因果抽取 → LLM 提示词工程 → 多智能体 2015–2026）
│   ├── 06_software_and_opensource_survey.md        # 6. 主流软件与开源生态剖析（Vensim、Stella、Kumu、Loopy、Insight Maker 及 GitHub 开源项目）
│   └── 07_mindgraph_end_to_end_solution_and_plan.md# 7. MindGraph 平台端到端技术方案、画布交互规范、定性动态推演与 M1–M5 实施路线图
├── examples/
│   ├── EXAMPLES_CATALOG.md                         # 参考样例与反例图库解析（11 张标准正例 + 1 张速查卡 + 1 张三羧酸循环反例逐环数学验算）
│   ├── images/                                     # 归档参考正例与反例图片（13 张，含 10 张国际权威开源标准因果循环图）
│   └── sample_cld_spec.json                        # 跨学科标准 JSON 原型（《全球气候变暖与反照率反馈》《学习投入、焦虑与成绩》）
└── references/
    ├── REFERENCES.md                               # 经典著作、核心论文、OASIS XMILE 标准与 2024–2026 LLM-CLD 文献清单
    ├── 系统思考入门（中文版）.pdf                   # Daniel H. Kim (1999) 经典入门全本（五层透视、显式差距、四大滞延、BOT 配对）
    └── 第五项修炼.pdf                              # 《〈第五项修炼〉管理法则》（彼得·圣吉系统思考法则、基模诊断与微世界实践）
```

---

## 核心调研结论速览

1. **认知跃迁定位（为什么 MindGraph 值得做因果循环图）**：
   - MindGraph 已有八大思维图示中的**复流程图（`multi_flow_map`，线性单向因果：原因 → 事件 → 结果）**，也已建成**诺瓦克概念图（`concept_map`，自上而下的层级知识网络）**。
   - **因果循环图（CLD）**填补了最关键的**非线性闭环反馈思维（Systems Thinking）**空白：它不问“A 导致什么结果就结束”，而追问“结果如何反过来增强（R）或抑制（B）原因，以及时间延迟（`||`）如何引发震荡与政策阻力”。
2. **与概念图在“拓扑与布局”上的本质相反性（工程核心避坑！）**：
   - 诺瓦克概念图本质是**自上而下的无环有向分层主干（DAG）+ 少量交叉边**，适合 Sugiyama 分层布局；
   - 因果循环图本质是**以有向闭环（Directed Cycles）为核心主角的循环反馈网络**！如果把概念图的 Sugiyama 布局直接套到 CLD 上，反馈边会被生硬拉成大跨度折返线，完全失去“圆环循环感”与回路中心放 `R/B` 徽标的视觉张力。
   - 因此 CLD 必须采用 **「环基优先（Cycle-Basis First）+ 同心/邻接几何圆环锚定 + 统一外凸圆弧边 + 回路几何质心 `R/B` 徽标」** 的专属确定性布局引擎。
3. **三条最容易被 AI 和新手踩坑的铁律（必须由后端 Validator 硬校验）**：
   - **变量必须可增可减（Variable Discipline）**：节点必须是**中性、可量化/可程度化的名词短语**（如「学习投入度」「温室气体浓度」），**严禁把方向写进节点名**（反例：「温室气体增加」「成绩下降」——一旦把“增加/下降”写进节点，连线上的 `+ / -` 极性就会发生双重否定灾难！）。
   - **回路极性由负边奇偶性决定（数学硬规则）**：一条有向简单环路中，含**偶数个（含 0 个）`-` 号**必为**增强回路（R / Reinforcing）**，含**奇数个 `-` 号**必为**调节/平衡回路（B / Balancing）**。这必须由程序通过 **Johnson 初等环路算法**自动计算并锁定，**绝不能由 LLM 拍脑袋标 `R` 或 `B`**！
   - **优先使用 `+ / -` 极性记法（Richardson & Sterman 规范）**：学界已证明 `+ / -` 在与存量-流量（Stock & Flow）衔接时比 `S / O` 更严谨（但在 K-12 教学视图中可支持一键切换显示 `同向(+) / 反向(-)` 辅助初学者理解）。
4. **MindGraph 差异化亮点（教学王牌）**：
   - 融合 **Vensim/Stella 的严谨符号规范** + **Kumu 的现代高颜值曲线画风** + **Loopy（Nicky Case）的一键定性脉冲推演（Click `+ / -` 沿回路看动态传播动画）** + **神经符号自动生成与自动评分闭环**，打造全网最适合中小学与高校系统思维课堂的因果循环图工作台。

---

## 推荐的 M1–M5 分阶段研发路线

| 阶段 | 目标 | 核心交付物 |
| :--- | :--- | :--- |
| **M1（Schema & Validator）** | 定义 `CausalLoopIR`、JSON/XMILE 互转与图论硬校验器（Johnson 环路检测 + 自动 R/B 极性校验 + 变量方向词拦截） | `agents/causal_loop/schema.py`, `validator.py` |
| **M2（环基几何布局引擎）** | 实现基于环基分解、邻接圆环排布、外凸圆弧边路由、极性/延迟标注与质心 `R/B` 环标定位的确定性布局引擎 | `agents/causal_loop/layout_engine.py`, `mindgraph_adapter.py` |
| **M3（多阶段 AI 生成管线）** | 实现“动态问题解析 → 关键变量池（去方向词）→ 因果边与极性/延迟构建 → 反馈闭环与系统基模识别 → 校验返修” 5 阶段流水线 | `agents/causal_loop/pipeline.py`, `agent.py` |
| **M4（前端画布与交互）** | 专属 `VariableNode`、`CausalArcEdge`（`+`/`-`、延迟 `||` 双斜杠）、`LoopBadgeNode`（顺/逆时针 `R`/`B` 图标）、自由绘图与一键 Loopy 式定性脉冲推演 | Vue Flow 节点/边/推演组件 |
| **M5（自动评分与教学支架）** | 落地基于 Kastens (2024) 量表 + 图论硬校验的五维神经符号自动评分、画布外侧批注卡片、极性挖空练习与系统基模模板库 | `assessor.py` + 教学工具栏 |
