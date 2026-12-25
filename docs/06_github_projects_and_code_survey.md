# 06. GitHub 概念图自动生成开源项目与论文配套代码深度调查报告

本报告通过检索 GitHub 公开仓库并**直接审查核心仓库的目录结构、依赖配置、Prompt 模板与关键源码**，系统盘点了此前文献综述中**论文附带的官方开源程序**以及**社区代表性工程方案**，总结出可直接复用于本项目开发的技术选型与避坑清单。

---

## 一、全网核心仓库全景总览表（15 个经源码核验仓库）

### 1.1 论文配套官方开源仓库（10 个）

| 仓库（GitHub） | 对应论文与会议 | Stars | 语言/协议 | 核心技术栈 | 是否支持诺瓦克层级？ | 核心参考价值 |
| :--- | :--- | :---: | :--- | :--- | :---: | :--- |
| [`emorynlp/cognitext`](https://github.com/emorynlp/cognitext) | Han & Choi (**BEA@ACL 2025**) | 0 | Python + Node/Express + D3.js | OpenAI API, Streamlit/Express, D3.js 力导向图 | 部分（3层重要度分级，非自上而下树） | **极高**：`Entity` 溯源/变体合并数据结构、缓存管理、渐进揭示 UX |
| [`SonyCSLParis/concept_map`](https://github.com/SonyCSLParis/concept_map) | Galletti, Blin & Ilkou (**LDK 2025**) | 0 | Python / Apache-2.0 | spaCy, NLTK, REBEL, DBpedia Spotlight, OpenAI | 否（扁平三元组图） | **高**：标准模块化神经符号管线 `CMPipeline` + 内置 `data_WIKI.zip` 评测集 |
| [`foundation-interface/graphologue`](https://github.com/foundation-interface/graphologue) | Jiang et al. (**ACM UIST 2023**) | **370** | TypeScript / MIT | React 18, **React Flow v11**, **Dagre**, MUI, OpenAI | 部分（Dagre 分层布局） | **极高**：流式 LLM 实时渲染交互图画布的标杆前端架构 |
| [`jorgearango/llmapper`](https://github.com/jorgearango/llmapper) | Arango (2024，**Zhai 2025 综述重点案例**) | **104** | Shell + Markdown Prompts / Apache-2.0 | `llm` CLI, 3阶段 Prompt (Summary→RDF→DOT), **Graphviz** | 部分（依赖 Graphviz 默认排布） | **极高**：多专家批判 Prompt、显式区分动态/静态焦点问题、DOT 模板 |
| [`UKPLab/emnlp2017-cmapsum-corpus`](https://github.com/UKPLab/emnlp2017-cmapsum-corpus) | Falke & Gurevych (**EMNLP 2017 Best Resource**) | 13 | Java / MIT | Java, Weka, METEOR, ROUGE-2 | 否（25概念摘要图） | **高**：权威 30 主题多文档基准语料与 `cmapsum-eval.jar` 自动评测套件 |
| [`UKPLab/ijcnlp2017-cmaps`](https://github.com/UKPLab/ijcnlp2017-cmaps) | Falke & Gurevych (**IJCNLP 2017**) | 11 | Java / MIT | Java Maven, 共指消解, **ILP 整数线性规划** | 否（全局优化子图） | **中**：概念共指合并 + 连通规模受限子图优化算法参考 |
| [`JieyuZ2/doc2graph`](https://github.com/JieyuZ2/doc2graph) | Yang et al. (**ACM SIGIR 2020**) | 20 | Python (PyTorch) | Pointer Network, GNN | 否（无标签分类辅助图） | **低**（学术基线参考） |
| [`lujiaying/GT-doc2graph`](https://github.com/lujiaying/GT-doc2graph) | Lu, Dong & Yang (**IEEE TKDE 2023**) | 5 | Python (PyTorch) | CoreNLP, GCN, GIN, Graph Pointer Network | 否（无向短语图） | **中**：覆盖率损失防遗漏分支、可变图规模正则思路 |
| [`HennyJie/GNN-DocRetrieval`](https://github.com/HennyJie/GNN-DocRetrieval) | Cui, Lu, Ge & Yang (**ECIR 2022**) | 14 | Python (PyTorch) | GAT, GIN, 概念图检索 | 否 | **低**（检索下游任务参考） |
| [`wyl-willing/MindMap`](https://github.com/wyl-willing/MindMap) / [`Yale-LILY/LectureBank`](https://github.com/Yale-LILY/LectureBank) | Wu et al. (**ACL/AAAI 2024**) / Li et al. (**ACL 2019**) | **390** / **138** | Python | KG Prompting / 课程先修图数据集 | 先修有向图（LectureBank） | **中**：KG 证据链防幻觉思路 & 课程先修层级评测数据 |

### 1.2 社区高参考价值工程/工具项目（5 个）

| 仓库（GitHub） | Stars | 语言/协议 | 核心技术与亮点 | 核心参考价值 |
| :--- | :---: | :--- | :--- | :--- |
| [`whiskyboy/paper2cmap`](https://github.com/whiskyboy/paper2cmap) | 18 | Python / MIT | PDF 分节解析 → SVO 句式预处理 → 分节子图生成 → `merge_and_prune` 全局合并剪枝；YAML 外部化 Prompt + Few-shot JSON | **极高**：最贴近长文档（PDF/教材）自动建图的简洁 Python 工程骨架 |
| [`yutoshima/concept-map-system`](https://github.com/yutoshima/concept-map-system) | 0 | Python（纯标准库零依赖） | 实现 **McClure、Novak（一对多/多对一限定结构 +4 加分）、LEA** 自动概念图评分算法与 CLI | **高**：可直接借鉴其 Novak 评分与最优命题匹配算法构建 Evaluator |
| [`lycosa9527/MindGraph`](https://github.com/lycosa9527/MindGraph) | 4 | TypeScript (Vue 3) + Python (FastAPI) | 支持 Thinking Maps / 思维导图 / 概念图，配套 PostgreSQL + Redis + Qdrant 向量库 | **中**：重型全栈产品架构参考 |
| [`umsgpa/convert_opml_to_cxl`](https://github.com/umsgpa/convert_opml_to_cxl) | 0 | PowerShell | 层级大纲 OPML ↔ IHMC CmapTools 原生 **`.cxl` XML** 双向转换脚本 | **中**：快速核验 CXL XML 合法坐标与标签结构 |
| [`xyflow/react-flow-mindmap-app`](https://github.com/xyflow/react-flow-mindmap-app) | 官方示例 | TypeScript (React Flow) | React Flow 官方脑图/概念图交互底座，社区广泛结合 `elkjs` 做分层自动布局 | **高**：若采用 Web 交互前端，此栈为当前工业界事实标准 |

---

## 二、重点项目源码级深度拆解（精华与缺陷并陈）

### 1. `jorgearango/llmapper`（★104）——最懂“诺瓦克焦点问题”的极简 Prompt 链

通过直接读取其 `llmapper` 脚本及 3 个 Prompt 文件（`prompt-summarize.md`、`prompt-rdf.md`、`prompt-dot.md`），可见其精妙的**三段式串行管线**：

```text
Web/Wikipedia HTML
   │
   ▼  Stage 1: prompt-summarize.md（核心亮点！）
      - 角色扮演“三人专家评审小组 (Eugene, Mark, Jennie)”互相纠错
      - 显式声明“动态焦点问题 vs. 静态焦点问题”的区别
      - 要求先写出一个动态焦点问题，再严格依据原文抽取回答该问题的核心概念与关系
   │
   ▼  Stage 2: prompt-rdf.md
      - 将概念与关系编码为标准 RDF Turtle 三元组，强制围绕单一主概念连通
   │
   ▼  Stage 3: prompt-dot.md
      - 将 RDF 转为 Graphviz DOT 代码（shape=box, style="rounded,filled"）
      - 强制规则：主语/宾语必须是简洁名词（严禁句子），边标签必须是动词谓词
   │
   ▼  Graphviz `dot -Tpng` 渲染出图
```

- **值得直接借鉴的精华**：
  1. 在 Prompt 第一步就引入**“动态焦点问题（Dynamic Focus Question）”**约束，这在 GitHub 绝大多数项目里是独一份的、高度契合诺瓦克理论的设计！
  2. 把“语义抽取”、“结构标准化（RDF/JSON）”和“可视化语法（DOT）”彻底解耦为独立阶段，显著降低幻觉与语法报错。
- **工程短板（本项目需补强）**：
  1. 仅为一个 Bash 脚本，没有程序化 JSON Schema 校验或出错重试机制；
  2. 直接让 LLM 手写 DOT 边，不支持 **CXL 二分图共享连接词**，也没有显式分层（`level`）和交叉连接（`constraint=false`）区分，图一复杂就会布局凌乱。

---

### 2. `whiskyboy/paper2cmap`（★18）——最清晰的长文档分治 Python 架构

审查其 `paper2cmap/cmapgpt.py` 与 `metas/prompts.yaml`，它解决了“整篇长论文/长教材直接塞给 LLM 会超出认知负荷或遗漏重点”的痛点：

```text
PDF 文档 (PyPDF2 / pdfminer.six) → 按章节切分
   │
   ▼  Stage 1: preprocess（极佳的语言学预处理技巧！）
      Prompt 指令：“用简单的 主-谓-宾 (SVO) 简单句概括文本，避免复杂从句”
   │
   ▼  Stage 2: generate（分节生成子概念图）
      - 强制规则：概念 ≤ 3 词（名词/动名词短语）；关系 ≤ 5 词（动词/介词短语）
      - 强制规则：[source, relationship, target] 必须读成合法句子
      - 预算参数：max_num_concepts & max_num_relationships
   │
   ▼  Stage 3: merge_and_prune（全局合并与剪枝）
      - 汇总各节子图 JSON，合并重复概念并剪枝至全局节点预算内
```

- **值得直接借鉴的精华**：
  1. **SVO 简单句预简化（`preprocess`）**：在抽取前先把学术长难句压平为“主-谓-宾”短句，能大幅提升命题抽取准确率（尤其适合中文/英文学术长文本）。
  2. **Prompt 与 Few-shot 样本外部化管理**（`prompts.yaml` + `*_examples.json`），非常便于迭代调优和版本对比。
  3. **分治合并策略（Section Map → Merge & Prune）**：天然适配任意长度的教材、论文或长文档。
- **工程短板（本项目需补强）**：
  1. 依赖已过时的 LangChain 旧版 API，且输出仅为扁平列表 `[[source, rel, target]]`，**无层级 `level`、无 `branch_group`、无焦点问题、无交叉连接标注**；
  2. 其 README 中规划的 `CXL / SVG` 导出与质量检验均未实现。

---

### 3. `emorynlp/cognitext`（BEA@ACL 2025 官方代码）——最佳数据溯源与防过载交互范本

审查其 `python/entity_extraction.py` 与 `network_generator.py`：

- **核心数据结构设计亮点**（`Entity` dataclass）：
  ```python
  @dataclass
  class Entity:
      id: str                     # 归一化概念主名称
      layer: str                  # "priority" | "secondary" | "tertiary" 三级分层
      frequency: int              # 出现频次
      section_count: int          # 跨章节覆盖数（衡量全局重要性！）
      variants: Set[str]          # 同义词/不同表述变体集合（解决共指分裂）
      appearances: List[Dict]     # 记录每次出现的 section_index 与原文 evidence 证据句
  ```
- **工程与 UX 亮点**：
  1. **`CacheManager` 磁盘缓存**：按文档与阶段缓存 LLM 调用结果，调试布局与渲染时零 API 成本；
  2. **渐进式信息披露（Progressive Disclosure）**：首屏仅展示 `priority` 核心层，用发光节点提示存在可展开的 `secondary` / `tertiary` 深层连接，实测降低 **31.5%** 阅读认知负荷；
  3. **跨章节频次（`section_count`）**作为概念上位重要度指标，比单纯 TF 词频更稳健。
- **工程短板（本项目需补强）**：
  - 可视化采用 **D3.js 力导向图（Force-directed）**，虽具探索感但不满足你要求的**诺瓦克自上而下严格层级结构**。

---

### 4. `SonyCSLParis/concept_map`（LDK 2025 官方代码）——模块化神经符号 + 评测基准范本

审查其 `src/pipeline.py` 与模块清单（`data_load.py`, `preprocess.py`, `summary.py`, `importance_ranking.py`, `entity.py`, `relation.py`, `postprocess.py`, `evaluation.py`）：

- **亮点**：
  1. 完整封装了**可插拔式实验管线 `CMPipeline`**，可自由切换摘要器（LexRank vs. ChatGPT）、排序器（PageRank / TF-IDF / Word2Vec）和关系抽取器（微调 REBEL vs. LLM 分解提示），非常适合做消融实验（Ablation Study）；
  2. 仓库自带 `data_WIKI.zip` 数据集与 `evaluation.py`，可直接用来跑回归评测。
- **短板**：
  - 依赖过重（spaCy 大模型 + NLTK + Word2Vec + DBpedia Spotlight + REBEL），工程部署复杂，且不负责层级排序与图形渲染。

---

### 5. `foundation-interface/graphologue`（★370，ACM UIST 2023 官方代码）——现代交互式 Web 前端范本

审查其 `package.json` 与 `src/`：
- 技术栈：**React 18 + TypeScript + `reactflow` v11 + `dagre` + OpenAI Streaming**。
- **核心创新**：不等待 LLM 全部输出完毕，而是边流式接收带标注的实体/关系、边调用 `dagre` 实时增量渲染交互式画布，点击节点可定位对应文本。
- **升级建议**：`dagre` 维护已放缓且对跨层交叉连接与边标签避让较弱；如果本项目做 Web 端，建议沿用 **React Flow (`@xyflow/react`)** 作为画布，将布局引擎从 `dagre` 升级为 **`elkjs` (`elk.layered`)**！

---

### 6. `UKPLab`（EMNLP/IJCNLP 2017）与 `yutoshima/concept-map-system`——自动化评分与评测底座

- **`UKPLab/emnlp2017-cmapsum-corpus/eval/`**：提供 `cmapsum-eval.jar` 与 `README_METRICS.md`，实现了命题集合的 **Strict Match、METEOR、ROUGE-2** 标准评测协议。
- **`yutoshima/concept-map-system`**：纯 Python 标准库（零第三方依赖）实现 **McClure 法、Novak 法（对多对一/一对多限定结构额外 +4 分）、LEA 最优匹配算法**，非常适合参考其评分代码来编写我们的无参考/有参考自动打分模块。

---

## 三、全网方案对比诊断：为什么不能直接套用某一个现有仓库？

调查完所有论文代码和社区项目后，一个非常清晰的结论浮现出来：**GitHub 上目前没有任何一个开箱即用的开源项目完整实现了“严格诺瓦克层级概念图自动生成”！**

| 诺瓦克层级概念图核心要求 | `llmapper` | `paper2cmap` | `cognitext` | `SonyCSL` | `Graphologue` | **本项目目标** |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **动态焦点问题锚定** | ✅ | ❌ | ❌ | ❌ | ❌ | **✅ 强制锚定** |
| **长文本分治合并 + 原文证据溯源** | ❌ | ✅（无溯源） | ✅ | ✅ | 部分 | **✅ 分节合并 + 证据句溯源** |
| **显式自上而下层级 (`level`) + DAG 校验** | ❌ | ❌ | 仅3级重要度 | ❌ | ❌ | **✅ 严格分层 + 防环/防退化校验** |
| **共享连接词二分图 & IHMC `.cxl` 导出** | ❌ | TODO未做 | ❌ | ❌ | ❌ | **✅ 原生二分图 + 一键导出 `.cxl`** |
| **显式区分跨分支交叉连接与具体例子** | ❌ | ❌ | ❌ | ❌ | ❌ | **✅ 独立建模与虚线/外绕样式** |
| **自动拓扑质检 + Novak 评分自修正闭环** | ❌ | ❌ | ❌ | 仅离线评测 | ❌ | **✅ Vossen 拓扑检测 + 自修正闭环** |
| **中文原生优化（短语与动态动词规范）** | ❌ | ❌ | ❌ | ❌ | ❌ | **✅ 中英双语支持** |

---

## 四、给本项目后续开发的“最佳实践融合蓝图”

综合所有开源仓库的真实源码教训，建议我们在接下来的开发中采取**“博采众长、Python 核心引擎先行 + 可选 Web 交互画布”**的分步落地路线：

1. **Prompt 层（借鉴 `llmapper` + `paper2cmap`）**：
   - 采用 YAML 外部化管理多阶段 Prompt（方便调优与中英切换）；
   - 引入 `llmapper` 的**动态焦点问题提炼**与**专家反思校对**；
   - 对长文本引入 `paper2cmap` 的 **SVO 简单句预简化 + 章节级骨架/段落级补全 + `merge_and_prune`**。
2. **数据与缓存层（借鉴 `cognitext` + IHMC CXL）**：
   - 使用 Pydantic / Dataclass 定义强类型 Schema，吸收 `cognitext` 的 `variants`（同义变体归并）、`appearances/evidence`（原文溯源）和磁盘 `CacheManager`（节省调试 Token）；
   - 实现确定性算法，将 LLM 产出的三元组自动折叠为 **IHMC CXL 同构二分图**（合并共享连接词），支持导出 `.json` 与 `.cxl`。
3. **校验与评分闭环（借鉴 `Vossen 2025` + `concept-map-system` + `UKPLab`）**：
   - 用 `networkx` 实现零 LLM 成本的**确定性符号校验器**：检查弱连通性、主干 DAG 无环、层级递减、防 Chain/Spoke 退化（基于 Vossen 5 个度数特征）、字数与禁用连接词过滤；
   - 未通过门禁时，将具体错误列表回传 LLM 执行定向修订（最多 2 轮）。
4. **渲染与交互层（按需两阶段交付）**：
   - **Phase 2（快速闭环原型）**：后端 **Python + Graphviz `dot`**（`rankdir=TB` + `rank=same` 精确锁层 + `constraint=false` 处理交叉连接 + 独立无框连接词节点模拟二分图），一键输出高质量 **SVG / PNG / `.cxl`**；
   - **Phase 3（交互式 Web 产品化，参考 `Graphologue`）**：**React + TypeScript + `@xyflow/react` (React Flow) + `elkjs` (`elk.layered`)**，支持左侧概念池（Parking Lot）、点击展开子图（Progressive Disclosure）与原文证据高亮。
