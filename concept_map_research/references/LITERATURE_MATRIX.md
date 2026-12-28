# 概念图自动生成核心学术文献索引矩阵（Literature Matrix）

本清单汇总了 2004–2026 年间概念图自动生成、层级先修关系构建与自动评估领域的 **30 篇代表性文献**，按技术时代与专题分类，便于后续开发查阅具体方法、数据集与指标。

---

## 一、系统性综述（Systematic Reviews & Surveys）

| 年份 | 作者 | 论文标题 | 发表期刊/会议 | 涵盖范围与核心贡献 |
| :--- | :--- | :--- | :--- | :--- |
| **2025** | Xiaoming Zhai | *Generative Large Language Models for Knowledge Representation: A Systematic Review of Concept Map Generation* | arXiv:2509.14554 (**本地已存 PDF**) | 按 PRISMA 2020 综合 28 篇 LLM 概念图生成研究，提出**六大方法分类**与分层验证体系，指明多语言与课堂实证缺口。 |
| **2026** | Laís P. V. Vossen et al. | *Automated Approaches for Concept Map Assessment: A Systematic Review* | Springer LNCS / EC-TEL | 系统梳理基于图论、相似度与 AI 的概念图自动评分与结构评估方法。 |
| **2021** | A. Nugumanova et al. | *Natural Language Processing Methods for Concept Map Mining: The Case for English, Kazakh and Russian Texts* | J. Math., Mech. & Comp. Sci. | 综述 2001–2020 年约 50 篇传统 NLP 概念图挖掘文献，归纳词法/句法与排序聚类流程。 |
| **2019** | V. Dos Santos et al. | *Conceptual Map Creation from Natural Language Processing: A Systematic Mapping Study* | RBIE (27:3) | 梳理 23 篇 NLP 建图研究，提出“语言学派 vs. 统计学派 × 概念识别 vs. 关系抽取”二维分类框架。 |
| **2023** | C.-C. Chang, G.-J. Hwang & Y.-F. Tu | *Roles, applications, and trends of concept map-supported learning (1992–2020)* | *Interactive Learning Environments* | 教育技术领域近 30 年概念图辅助学习的计量与趋势综述。 |

---

## 二、第四代：大语言模型、神经符号混合与人机交互（2023–2026）

| 年份 | 作者 | 论文标题 | 会议/期刊 | 核心技术与实证亮点 | 对本项目的直接借鉴 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **2025** | Martina Galletti, Inès Blin & Eleni Ilkou (Sony CSL Paris) | *Automated Concept Map Extraction from Text* | **LDK 2025** (ACL Anthology `2025.ldk-1.10`) | 开源神经符号管线 `SonyCSLParis/concept_map`；前置摘要压缩 + LLM 零/单样本与**分解提示**，WIKI 数据集 F1 达 **28.5%**（传统 <20%）。 | **分解式提示**优于单步直出；前置摘要兼顾降成本与提精度。 |
| **2025** | Junzhi Han & Jinho D. Choi (Emory Univ.) | *Beyond Linear Digital Reading: An LLM-Powered Concept Mapping Approach for Reducing Cognitive Load* | **BEA 2025 @ ACL** | GPT-4o-mini 跨 10 学科抽取概念图；对比章节级（精确度 **83.62%**）与段落级（召回率 **74.51%**）；降低 **31.5%** 认知负荷。 | **章节级建骨干 + 段落级补细节**双粒度切分策略。 |
| **2025** | B. Ma & L. Chen | *A Framework for Constructing Concept Maps from E-Books Using Large Language Models* | **LAK 2025 Workshops** | 面向整本电子书长文本的 LLM 概念图分层构建框架与挑战分析。 | 适用于超长教材的分章主图 + 子图架构。 |
| **2025** | D. Schicchi et al. | *A closer look at ChatGPT's role in concept map generation for education* | *Interactive Learning Environments* | 实证评估 ChatGPT 生成教学概念图与教师人工建图的结构质量对比。 | 验证 LLM 具备接近教师级结构建图潜力，但需人工/规则兜底。 |
| **2025** | Nicy Scaria et al. | *Harnessing Structured Knowledge: A Concept Map-Based Approach for High-Quality MCQ Generation* | arXiv:2505.02850 | 先用 LLM 从教材构建结构化概念图，再基于概念图命题生成高质量多选题与干扰项。 | 展示概念图作为下游教学应用（出题、导学）的核心中间表示价值。 |
| **2024** | Y. Wu, X. Han et al. | *MindMap: Constructing Evidence Chains for Multi-Step Reasoning in Large Language Models* | **AAAI 2024** | 融合外部知识图谱（ConceptNet）校验和增强 GPT 抽取的概念与证据链。 | 引入外部知识或原文 RAG 校验抑制幻觉。 |
| **2024** | K. Cheng, N. K. Ahmed et al. | *Structure Guided Prompt: Instructing LLM in Multi-Step Reasoning by Exploring Graph Structure of the Text* | arXiv:2402.13415 | 结构引导提示法，指导 LLM 先显式探索文本图结构再做多步推理。 | Prompt 中显式规划节点-层级-关系推理链（CoT）。 |
| **2024** | L. Chen et al. | *A Three-Step Knowledge Graph Approach Using LLMs in Collaborative Problem Solving-Based STEM Education* | IADIS / STEM Ed | 面向 STEM 协作学习的三步式 LLM 概念结构构建法。 | 验证分步建图在 STEM 学科中的教学有效性。 |
| **2024** | J. Arango | *LLMapper: An AI Concept Mapping Tool* | Research / Tool | 交互式 LLM 概念图工具；实证指出在提示中**显式指定层级数与因果关系**可显著提升结构保真度。 | Prompt 必须显式规定层级深度、动态因果动词与输出 Schema。 |
| **2023** | Peiling Jiang et al. | *Graphologue: Exploring Large Language Model Responses with Interactive Diagrams* | **ACM UIST 2023** | 将 GPT-4 文本回答转为实时可探索的关系图；结合纠错后实体 F1 **97.2%**、关系 F1 **92.4%**。 | 文本与交互式概念图双向同步高亮的 UI/UX 范本。 |
| **2023** | W. d. A. Perin et al. | *From Text to Maps: Automated Concept Map Generation Using Fine-tuned LLM* | SBIE 2023 | 在“文本-专家概念图”对上微调大语言模型直接输出命题元组。 | 展示垂直领域数据充足时的微调路线。 |

---

## 三、第三代：弱监督图神经网络与图翻译（2020–2023）

| 年份 | 作者 | 论文标题 | 会议/期刊 | 核心技术与亮点 | 对本项目的借鉴 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **2023** | Jiaying Lu, Xiangjue Dong & Carl Yang | *Weakly Supervised Concept Map Generation through Task-Guided Graph Translation (`GT-D2G`)* | **IEEE TKDE 2023** (arXiv:2110.15720, **本地已存 PDF**) | CoreNLP 短语初图 + GCN 编码 + Graph Pointer Network（Coverage Loss）+ RNN 边解码 + 长度惩罚；解决定长与单词割裂问题。 | 必须保留完整名词短语而非单词；引入**覆盖率约束**避免遗漏次要分支。 |
| **2022** | Hejie Cui, Jiaying Lu, Yao Ge & Carl Yang | *How Can Graph Neural Networks Help Document Retrieval: CORD19 with Concept Map Generation* | arXiv:2201.04672 | 将自动生成的概念图结合 GNN 用于科学文献检索。 | 面向长论文集的图表示压缩思路。 |
| **2020** | Carl Yang et al. | *Neural Concept Map Generation for Effective Document Classification (`Doc2Graph`)* | **ACM SIGIR 2020** | 首个利用下游分类弱监督端到端生成概念图的神经框架。 | 反面警示：脱离语言学短语分析会导致节点不完整、连边含噪。 |

---

## 四、第二代：OpenIE、谓词-论元与全局图优化摘要（2017–2020）

| 年份 | 作者 | 论文标题 | 会议/期刊 | 核心技术与亮点 | 对本项目的借鉴 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **2019** | Tobias Falke | *Automatic Structured Text Summarization with Concept Maps* | **TU Darmstadt PhD Thesis** | 集大成之作：完整构建多文档概念图摘要的抽取、共指、排序与优化体系。 | 概念图生成=压缩+结构化+连通优化的经典工程范式。 |
| **2017** | Tobias Falke & Iryna Gurevych | *Bringing Structure into Summaries: Crowdsourcing a Benchmark Corpus of Concept Maps* | **EMNLP 2017 (Best Resource Paper)** (**本地已存 PDF**) | 发布首个公开 30 主题多文档概念图语料库（25 概念标准图）及 Strict/METEOR/ROUGE-2 评测协议；统计出**82% 概念为名词头、94% 关系为动词头**。 | 直接采用 **25 概念认知上限**、命题合格三准则与词性校验规则。 |
| **2017** | Tobias Falke & Iryna Gurevych | *Concept-Map-Based Multi-Document Summarization using Concept Coreference Resolution and Global Importance Optimization* | **IJCNLP 2017** | 引入概念共指消解合并同义节点，并使用 **ILP（整数线性规划）** 在连通约束下全局选择高重要性命题。 | **概念合并（去重）**是保证图连通与浮现交叉连接的关键前置步。 |
| **2017** | Tobias Falke & Iryna Gurevych | *Utilizing Automatic Predicate-Argument Analysis for Concept Map Mining* | **IWCS 2017** | 证明谓词-论元（SRL）比浅层正则/词性模板抽取的命题更完整准确。 | 命题抽取需围绕核心谓词及其主客论元展开。 |
| **2019** | Irene Li et al. | *What Should I Learn First: Introducing LectureBank for NLP Education and Prerequisite Chain Learning* | **AAAI / ACL 2019** | 构建涵盖多门课程讲义的 **LectureBank** 数据集，研究概念间**先修层级依赖（Prerequisite Graph）**自动预测。 | 为概念图纵向层级排序提供“先修/基础性”维度参考。 |

---

## 五、第一代：语言学挖掘、教学文本与统计规则法（2007–2025）

| 年份 | 作者 | 论文标题 | 会议/期刊 | 核心技术与亮点 | 对本项目的借鉴 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **2024/2025** | M. Bayrak & D. Dal | *A new methodology for automatic creation of concept maps of Turkish texts* | *Language Resources & Evaluation* | 形态分析 + 依存句法 + **动词奖惩句筛选（奖励结构因果动词、惩罚空泛定义词）** + Graphviz DOT 自动出图。 | 借鉴其**动词类型奖惩机制**提升动态命题比例；用 Graphviz 输出层级图。 |
| **2017** | Thushari Atapattu, Katrina Falkner & Nickolas Falkner | *A comprehensive text analysis of lecture slides to generate concept maps* | *Computers & Education* | 利用讲义 PPT 的标题/缩进层级先验 + NLP 三元组抽取 + 对数词频与图特征排序生成诺瓦克式教学概念图。 | 输入含 Markdown/PPT/教材大纲时，**务必利用文档结构先验辅助定层**。 |
| **2013** | I. Qasim et al. | *Concept map construction from text documents using affinity propagation* | *Journal of Information Science* | 利用近邻传播聚类（Affinity Propagation）对文本概念分组并生成层级概念图。 | 聚类可用于大规模概念池的主题分支划分（`branch_group`）。 |
| **2012/2015** | K. Zubrinic, D. Kalpic & M. Milicevic | *The automatic creation of concept maps from documents written using morphologically rich languages* | arXiv:1210.7599 / SoftCOM | 针对非英语形态复杂语言的规则与句法概念图生成。 | 提示中文等非英语场景需单独处理分词与短语规范化。 |
| **2011** | J. Villalón & R. A. Calvo | *Concept Maps as Cognitive Visualizations of Writing Assignments* | *IEEE TLT / ET&S* | 奠基性的 **Concept Map Mining (CMM)** 体系，从学生写作自动生成概念图辅助反思。 | 明确“面向写作/阅读认知脚手架”的设计原则。 |
| **2011** | A. Olney, W. Cade & C. Williams | *Generating Concept Map Exercises from Textbooks* | **BEA 2011 @ ACL** | 从教科书抽取概念图并用于构建教学填空/连线练习。 | 支持未来扩展“挖空概念池（Parking Lot）”教学互动模式。 |
| **2008** | N.-S. Chen, C.-W. Wei & H.-J. Chen | *Mining e-Learning domain concept map from academic articles* | *Computers & Education* | 结合文本挖掘与主成分分析从学术文献自动构建领域概念图。 | 早期多文档领域图谱统计基线。 |
| **2007** | S.-S. Tseng et al. | *A new approach for constructing the concept map* | *Computers & Education* | 提出 TP-CMC，基于学生测验记录与模糊关联规则自动挖掘课程概念先修图。 | 统计先修关联挖掘的经典早期代表。 |

---

## 六、概念图自动结构评估专项文献（供 Evaluator 模块直接复用）

| 年份 | 作者 | 论文标题 | 会议/期刊 | 核心方法与可复用指标 |
| :--- | :--- | :--- | :--- | :--- |
| **2025** | Laís P. V. Vossen et al. | *Concept Map Assessment Through Structure Classification* | EvalLAC 2024 / arXiv:2503.22741 (**本地已存 PDF**) | 用 9 个无标签图论统计特征训练决策树，以 **86% 准确率** 自动识别 Kinchin 的 **Spoke / Chain / Network**（Chain F1=0.96, Spoke F1=0.93）；Top-5 特征为度数标准差、平均度数、Q3、最大度数、边数。 |
| **2015** | A. J. Cañas, J. D. Novak & P. Reiska | *How Good is My Concept Map? Am I a Good Cmapper?* | *KM&EL* (7:1) | 提出拓扑复杂度 + 语义质量双维度评测体系（CmapAnalysis）。 |
| **2008** | N. L. Miller & A. J. Cañas | *A Semantic Scoring Rubric for Concept Maps* | CMC 2008 | 严格区分静态命题与动态命题，建立语义质量评分细则。 |
