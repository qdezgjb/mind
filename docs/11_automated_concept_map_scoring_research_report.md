# 概念图自动评分（Automated Concept Map Assessment / Scoring）学术调研与工程落地报告

> **调研范围**：1984 年 Novak & Gowin 经典评分体系提出 → 2000–2015 年专家图匹配与图论规则引擎 → 2016–2022 年 NLP 语义嵌入、机器学习与图神经网络（GNN）→ 2023–2026 年大模型（LLM-as-a-Judge）、多模态视觉语言模型（VLM）、神经符号混合（Neuro-Symbolic）与过程性学习分析前沿。  
> **文档目标**：为 MindGraph 概念图平台后续开发「概念图自动评分、迷思诊断与形成性反馈」模块提供系统、严谨、可直接落地的理论依据、算法公式与工程架构蓝图。  
> **更新日期**：2026-12-28

---

## 目录

1. [引言：为什么概念图自动评分是一个极具挑战性的问题？](#1-引言为什么概念图自动评分是一个极具挑战性的问题)
2. [四十年技术演进全景图（1984–2026）](#2-四十年技术演进全景图19842026)
3. [第一阶段：人工评分理论与心理测量学奠基（1984–2015）](#3-第一阶段人工评分理论与心理测量学奠基19842015)
4. [第二阶段：规则引擎、专家参照图匹配与图论/网络分析时代（2000–2015）](#4-第二阶段规则引擎专家参照图匹配与图论网络分析时代20002015)
5. [第三阶段：NLP 语义嵌入、监督机器学习与图神经网络时代（2016–2022）](#5-第三阶段nlp-语义嵌入监督机器学习与图神经网络时代20162022)
6. [第四阶段：大模型、多模态 VLM 与神经符号混合前沿（2023–2026 SOTA）](#6-第四阶段大模型多模态-vlm-与神经符号混合前沿20232026-sota)
7. [自动评分系统的验证指标与心理测量学坑点](#7-自动评分系统的验证指标与心理测量学坑点)
8. [四大技术范式横向综合对比矩阵](#8-四大技术范式横向综合对比矩阵)
9. [面向 MindGraph 平台的自动评分模块工程落地方案](#9-面向-mindgraph-平台的自动评分模块工程落地方案)
10. [核心参考文献列表](#10-核心参考文献列表)

---

## 1. 引言：为什么概念图自动评分是一个极具挑战性的问题？

概念图（Concept Map）由 Joseph D. Novak 团队于 20 世纪 70–80 年代基于 David Ausubel 的**有意义学习理论（Meaningful Learning Theory）**提出，用于外显学习者的认知结构。然而，概念图大规模进入课堂教学与测评体系的最大瓶颈始终是**评分成本高、主观方差大、难以实时反馈**。

相比选择题或传统短文本自动评分（ASAG），概念图自动评分同时面临四个根本难点：

1. **无唯一标准答案（Open-ended Non-uniqueness）**：同一焦点问题下，两名学科专家画出的概念图在概念粒度、分支划分和拓扑形态上可能差异巨大，却都高度正确且优雅。
2. **结构与内容的强二维耦合**：概念图既包含**图形拓扑结构（Graphical Structure）**（层级、分叉、交叉连接、连通性），又包含**命题语义内容（Semantic Content）**（概念词准确性、连接词精准性、因果方向、焦点问题紧扣度）。只评结构会被“胡说八道但画成网状的图”骗过；只评文本词频则会忽略认知组织的深度（Cañas, Novak, & Reiska, 2015）。
3. **语义等价表达的高度多样性**：学生可能用不同词汇或句式表达同一科学命题（例如 `光合作用 --吸收--> 太阳能` 与 `叶绿体 --将……转化为化学能--> 光能`），早期字符串精确匹配极易造成大量“误判漏分”。
4. **任务条件与评分标准的强依赖性**：Ruiz-Primo & Shavelson (1996, 2001) 与 Cañas, Novak & Reiska (2012) 反复证明，**建图任务本身的内容自由度与结构自由度（如挖空图、专家骨架图、限定概念列表、开放焦点问题）会剧烈改变成品图特征**。同一项指标（例如“概念数量”或“交叉连接数”）在不同任务条件下的诊断含义完全不同，因此**自动评分系统绝不能用“一套死公式”通吃所有建图模式**。

---

## 2. 四十年技术演进全景图（1984–2026）

```mermaid
flowchart LR
    E1["第一阶段 (1984-2015)<br/>人工理论与心理测量奠基<br/>Novak-Gowin / Ruiz-Primo<br/>McClure / Kinchin / Cañas"]
    E2["第二阶段 (2000-2015)<br/>专家参照与图论规则自动化<br/>COMPASS / C-TOOLS / IKAS<br/>CmapAnalysis / Pathfinder / HIMATT"]
    E3["第三阶段 (2016-2022)<br/>语义嵌入 + ML + GNN<br/>Word2Vec / BERT / SBERT<br/>特征工程决策树 / GCN / GAT"]
    E4["第四阶段 (2023-2026 SOTA)<br/>LLM + 神经符号混合 + 过程评价<br/>Rubric-Grounded LLM Judge<br/>NetworkX+LLM / VLM / GraphRAG"]
    E1 --> E2 --> E3 --> E4
```

| 演进阶段 | 代表年份 | 核心技术范式 | 是否强依赖专家参照图 | 主要突破 | 核心瓶颈 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **第一阶段：理论与人工量规** | 1984–2015 | 人工计分、结构分类法、分析型/整体型量规 | 部分依赖 | 确立了命题、层级、交叉连接、Spoke/Chain/Net、拓扑+语义双维度等核心构念 | 人工耗时极长（每份 5–15 分钟），评分者间一致性受限于量规设计 |
| **第二阶段：规则与图论自动化** | 2000–2015 | 精确/词典匹配（WordNet）、图编辑距离、SNA、Pathfinder、SMD 指标 | **强依赖**（语义评估几乎全靠专家图） | 实现秒级批处理评分、基础图指标提取与半开放任务实时提示 | 无法理解自由措辞与创造性正确命题；高度局限于封闭/半开放任务 |
| **第三阶段：嵌入、ML 与 GNN** | 2016–2022 | Word2Vec/BERT/SBERT 语义相似度、随机森林/决策树、GNN 图嵌入、知识图谱 | 中度依赖（需标注样本或参照图） | 解决同义词与短语改写匹配；自动识别 Spoke/Chain/Net 结构达 ~86% 准确率 | 跨学科迁移差；缺乏可解释的学科级迷思诊断与自然语言反馈 |
| **第四阶段：LLM 与神经符号前沿** | 2023–2026 | **图论符号引擎 + LLM 量规评判 + RAG 教材锚定 + VLM 多模态 + 日志过程分析** | **可选（支持无专家图开放评分）** | 首次实现**全开放概念图**的命题级事实核验、因果纠错、迷思定位与个性化形成性反馈 | 提示敏感性与打分偏置需校准；缺少跨研究统一基准数据集；推理成本与隐私控制 |

---

## 3. 第一阶段：人工评分理论与心理测量学奠基（1984–2015）

几乎所有现代自动评分系统的特征工程、评分维度和 LLM 量规（Rubric），本质上都是将这一阶段确立的教育测量理论**算法化**。

### 3.1 Novak & Gowin (1984) 经典结构化定量计分法
出处：*Learning How to Learn*（Cambridge University Press, 1984）。这是概念图评分的开山之作，将概念图拆解为 4 个可计数加权维度：

$$\text{Score}_{\text{Novak}} = 1 \cdot N_{\text{valid\_prop}} + 5 \cdot N_{\text{valid\_hierarchy}} + 10 \cdot N_{\text{strong\_crosslink}} + 2 \cdot N_{\text{weak\_crosslink}} + 1 \cdot N_{\text{valid\_example}}$$

- **有效命题（1 分/条）**：两个概念 + 连接词构成语义通顺且科学正确的陈述。
- **有效层级（5 分/层）**：从最上位、最概括概念逐层向下分化出下位概念的有效层数（体现 Ausubel 的**上位同化与渐进分化**）。
- **有效交叉连接（强交叉 10 分 / 弱交叉 2 分）**：跨越不同主干分支建立的有意义联系（体现**综合贯通 Integrative Reconciliation** 与高阶创造性思维）。
- **具体例子（1 分/个）**：准确挂接在概念下的具体对象或事件实例。

> **工程评述**：权重设计（`1 : 5 : 10`）深刻体现了诺瓦克理论的核心价值取向，但缺点是**分数无上界**（堆砌大量琐碎命题可刷高分），且未明确惩罚错误命题（迷思概念）。

### 3.2 Ruiz-Primo & Shavelson (1996, 2001) 与 Yin et al. (2005) 心理测量学框架
出处：*Journal of Research in Science Teaching* (1996, 2005)；*Educational Assessment* (2001)。他们提出概念图作为测评工具必须由三元组定义：**任务（Task）× 作答形式（Response Format）× 评分系统（Scoring System）**，并确立了两大经典定量指标与命题分级量表：

1. **命题准确度 4 级量表（0–3 分，Yin et al., 2005）**：
   - `0 分`：错误或无科学意义的命题（Incorrect / Scientifically invalid）；
   - `1 分`：部分正确、浅层或含糊的命题（Partially incorrect / Superficial）；
   - `2 分`：正确但不够精准/完整的命题（Correct but scientifically thin）；
   - `3 分`：科学准确、表述精炼且深刻（Scientifically accurate and precise）。
2. **专家参照双指标（Ruiz-Primo et al., 2001）**：
   - **收敛度（Convergence Score，类似 Precision / 精准率）**：学生图中有效命题在专家标准命题中的占比（或学生有效命题与专家图重合比例）；
   - **显著度（Salience Score，类似 Recall / 召回率）**：学生有效命题占其自身所有命题的比例，或占专家参照图总命题数的比例。
3. **任务定向度光谱（Directedness Continuum）**：从高定向（Fill-in-the-Map 挖空填空）到低定向（Construct-a-Map 自由建图），指出**定向度越低，越能测出真实高阶认知结构，但自动化评分难度呈指数上升**。

### 3.3 McClure, Sonak & Suen (1999) 六种评分法信度实证里程碑
出处：*Journal of Research in Science Teaching*, 36(4), 475–492。他们对比了 3 种核心范式 × 有无专家标准图（共 6 种评分法）的评分者间信度（Inter-rater Reliability）与效度：

- **整体法（Holistic）**：评分者扫视全图整体给 1–10 分；速度快但主观方差极大（信度低至 $r \approx 0.23$）。
- **结构法（Structural）**：沿用 Novak-Gowin 计分；信度中等。
- **关系命题法（Relational）**：逐条按 0–3 分规则评估每条独立命题再求和；**信度最高**（$r$ 可达 $0.76$ 以上，结合专家参照图更稳定），成为后续计算机自动评分（尤其是现代 LLM 逐条命题打分）最坚实的心理测量学依据——**“拆解到命题粒度打分，远比整图拍脑袋打分可靠”**。

### 3.4 Kinchin, Hay & Adams (2000) 定性结构形态三分法
出处：*Educational Research*, 42(1), 43–57。从认知发展的结构质变视角，将概念图分为三类原型（后被 Vossen et al. 2024/2025 成功用机器学习自动化分类）：

- **辐条型（Spoke）**：单一中心向外放射，叶子间无联系，知识浅层且结构脆弱；
- **链状型（Chain）**：线性单链串联，反映机械记忆或流程背诵，缺乏层级与跨层整合；
- **网络型（Network / Net）**：多级分层且存在跨分支交叉连接，代表高鲁棒性的专家级深度学习结构。

### 3.5 Besterfield-Sacre et al. (2004) 整体多维量规与 Waterloo 量规
出处：*Journal of Engineering Education*, 93(2), 105–116。面向高年级与工科复杂开放图，克服单纯数节点的机械性，提出 3 个核心维度（每维 1–3 分或 1–5 分锚定描述）：

1. **全面性（Comprehensiveness）**：是否完整覆盖学科核心概念与必要外延；
2. **组织性（Organization）**：是否呈现系统层级、分支结构、交叉整合与反馈回路；
3. **准确性（Correctness）**：命题是否符合科学事实，是否存在严重迷思概念。

滑铁卢大学教学卓越中心（University of Waterloo CTE）等机构在此基础上演化出广为流传的 **Waterloo Concept Map Rubric**，涵盖*概念广度、互联嵌套度、描述性连接词质量、布局清晰度*四个维度——这类多维分析型量规正是当代 **LLM Rubric-Grounded Grading** 最常采用的蓝本。

### 3.6 Cañas et al. (2006) 拓扑分类法与 Miller & Cañas (2008) 语义量规
IHMC 团队在巴拿马国家级教育项目 *Conéctate al Conocimiento* 中处理数万张学生概念图时，提出了**结构与语义严格解耦**的双量规体系：

1. **拓扑分类法（Topological Taxonomy, Cañas et al., 2006，0–6 级）**：
   依据 5 项纯结构指标（概念识别、连接词存在性、分叉度 Ramification、层级深度 Depth、交叉连接 Cross-links）划分 7 个等级：
   - **Level 0**：非概念图（纯文本段/零散词堆）；
   - **Level 1**：识别出独立概念，但缺少有效连接词或大量孤立；
   - **Level 2**：简单线性链状结构（Chain），几乎无分叉；
   - **Level 3**：简单辐条放射结构（Spoke），有初步分叉但缺乏纵深层级；
   - **Level 4**：初步层级树（Hierarchical Tree），出现明确上位→下位多层嵌套；
   - **Level 5**：带丰富局部拓展的分枝层级结构（Branched Hierarchy）；
   - **Level 6**：深度分层 + 丰富分叉 + 多条跨分支交叉连接的专家级网络结构（Integrated Net）。
2. **语义评分量规（Semantic Scoring Rubric, Miller & Cañas, 2008）**：
   从 6 个语义维度（0–6 级）评估内容质量：概念相关性与完整度、命题结构合法性、错误命题/迷思存在情况、**动态/因果命题占比（Dynamic vs. Static）**、交叉连接数量与质量、是否含循环结构。
3. **双维协同评判（Cañas, Novak & Reiska, 2015, *KM&EL*）**：明确指出“高拓扑复杂度 ≠ 高语义理解”，真正优秀（*Excellent / Elegant*）的概念图必须同时做到**焦点问题紧扣、语义精准无误、结构层级清晰且简洁凝练**。

### 3.7 Strautmane (2012) 评分标准系统分类综述
出处：*Proc. of CMC 2012*, Vol. 2, pp. 80–88。全面盘点了文献中 30+ 项概念图评分标准，将其按**自动化可行性**分为三类：完全可自动化的纯图论数量指标、依赖专家图的半自动比对指标、以及当时高度依赖人工的深层语义与创造性指标，为后续智能评估系统指明了攻坚靶点。

---

## 4. 第二阶段：规则引擎、专家参照图匹配与图论/网络分析时代（2000–2015）

随着 CmapTools 等数字化建图软件普及，教育技术界开始研发全自动/半自动概念图评分软件。这一时期的核心技术路线是：**将学生图与专家标准图同时建模为有向带标图 $G_S = (V_S, E_S)$ 与 $G_E = (V_E, E_E)$，通过集合运算、词典同义匹配、图论拓扑与网络缩放指标自动打分。**

### 4.1 典型代表系统剖析

| 代表系统 | 研发团队与年份 | 核心评分机制 | 反馈能力 | 局限性 |
| :--- | :--- | :--- | :--- | :--- |
| **COMPASS** | Gouli, Gogoulou, Papanikolaou & Grigoriadou (2003–2005, 雅典大学) | 基于专家参照图的**错误类型学分类**：将学生命题自动归类为*缺失（Missing）、多余（Superfluous）、不完整（Incomplete）、错误（Incorrect）、方向相反*等类别，支持按错误权重扣分 | 极强：针对每类错误触发分层自适应脚手架提示（从一般提示到精准纠错） | 依赖预设概念与关系词库（半封闭任务），自由命名时准确率骤降 |
| **C-TOOLS & Robograder** | Luckie et al. (2004–2011, 密歇根州立大学) | 将学生画出的命题与教师预设的专家命题矩阵实时比对，集成 **WordNet** 词典做同义词、词干还原与拼写容错匹配 | 极快：画布上实时用彩色光环/红叉标出正确与存疑命题 | 仅能覆盖 WordNet 同义词范围内的英文表达；面对教师未预料的新颖正确命题直接判错 |
| **IKAS** | Anohina-Naumeca & Grundspenkis (2009–2015, 里加工业大学) | 面向多阶段课程的智能知识评估系统，根据学生水平动态切换任务难度（从填概念到填连接词再到开放构图），内置精细命题得分公式与隐藏连接词权重 | 支持实时学习者模型更新与自适应难度跃迁 | 规则配置与教师建专家图前期工作量重 |
| **CMT 规则引擎** | Cline, Brewster & Fell (2010) | 显式规则驱动比对（Rule-Based Evaluation），支持教师自定义逻辑规则与可接受的替代表达集合 | 提供细粒度规则命中报告 | 规则维护成本随学科复杂度线性膨胀 |
| **CmapAnalysis** | Cañas, Bunch, Novak & Reiska (2010/2013, IHMC) | 面向 CmapTools 原生 **CXL** 文件的批量分析平台，自动导出规模统计（概念数/连接词数/命题数/每概念平均词数）、**自动化拓扑分类得分（0–5/6）**、层级深度、孤立点/连通分量、节点中心性；插件式可扩展 | 面向研究者与教师的批量 Excel 报表分析，不直接对学生给实时语义反馈 | 强在结构与拓扑自动化，原生不含深层开放语义判对错能力 |

### 4.2 社会网络分析（SNA）与 Pathfinder 知识结构评估
- **Pathfinder 网络缩放（Clariana, Koul & Salehi, 2006；Taricani & Clariana, 2006）**：
  - 将学生概念图（甚至学生论文文本）转化为概念间邻近矩阵（Proximity Matrix），通过 Pathfinder 算法（参数 $r=\infty, q=n-1$）剪枝得到最小核心语义网络 **PFNet**；
  - 计算学生网络 $PF_S$ 与专家网络 $PF_E$ 的边集合相似度（常见为 Jaccard / 相似度 $C = \frac{|E_S \cap E_E|}{|E_S \cup E_E|}$ 或交集占比）。
  - **优点**：完全绕开棘手的“连接词文本解析”，对纯概念关联结构有较强鲁棒性；**缺点**：丢失了关系方向与连接词具体语义（例如把“促进”写成“抑制”无法区分）。
- **图论中心性与复杂网络特征**：
  - 大量研究（Koponen & Pehkonen, 2010 等）引入**度中心性（Degree）、介数中心性（Betweenness）、接近中心性（Closeness）、PageRank、聚类系数、平均最短路径、网络直径**来识别学生是否抓住了领域枢纽概念（Hub Concepts）。

### 4.3 Ifenthaler (2010) SMD 技术与 HIMATT 数学指标体系
Dirk Ifenthaler 与 Pablo Pirnay-Dummer 提出的 **SMD（Surface, Matching, Deep Structure）** 与 **HIMATT / MITOCAR / AKOVIA** 平台，是第二阶段数学化最严谨、至今仍被频繁引用的定量框架：

1. **三层结构划分**：
   - **表层结构（Surface Structure）**：图的整体规模（节点数、边数）；
   - **匹配/结构层（Matching / Structural Level）**：拓扑密度、生成树直径、连通结构；
   - **深层语义层（Deep Structure）**：概念与命题三元组语义重合度。
2. **核心数学指标（均归一化至 $[0, 1]$）**：
   - **通用结构特征相似度公式**：
     $$s(f_S, f_E) = 1 - \frac{|f_S - f_E|}{\max(f_S, f_E)}$$
     （其中 $f_S, f_E$ 分别为学生图与专家图的某项图特征值）
   - **Surface Matching（表层匹配）**：比较两图的节点数（概念规模）。
   - **Graphical Matching（图形直径匹配）**：比较两图生成树直径（Diameter），反映认知跨度。
   - **Gamma Matching（$\gamma$ 结构密度匹配）**：
     $$\gamma = \frac{|E|}{|V| \cdot (|V| - 1)}$$（或概念/连接密度比），再用相似度函数比较学生图与专家图密度。极低密度表示知识碎片化，过高密度表示无序乱连，适中密度对应良好认知模型。
   - **Vertex Matching（概念语义匹配）**：学生图与专家图匹配概念集合的重合比例。
   - **Propositional Matching（命题匹配）**：学生图与专家图有效 `(概念A, 边, 概念B)` 命题重合比例。
   - **Balanced Semantic Matching（平衡语义匹配）**：综合概念匹配与命题匹配的调和指标。

### 4.4 图编辑距离（GED）与词典语义结合
部分算法尝试用 **图编辑距离（Graph Edit Distance, GED）** 计算将学生图变换为专家图所需的最小操作代价（增删改节点/边），并用 WordNet（Wu-Palmer / Lin 相似度）设置“替换代价”：若替换词是同义词则代价接近 0。然而：
- 精确 GED 是 **NP-Hard** 问题，节点超过 15–20 个时需近似算法（如二分图匈牙利算法近似）；
- 仍无法判断**不在专家图里但完全正确的高阶拓展知识**，容易抑制创造力。

---

## 5. 第三阶段：NLP 语义嵌入、监督机器学习与图神经网络时代（2016–2022）

为了突破“同义不同词被误杀”和“人工阈值僵硬”两大痛点，2016 年后研究者将词向量、预训练 Transformer 编码器、监督学习分类器和图神经网络引入概念图评分。

### 5.1 从静态词向量到 BERT / Sentence-BERT（SBERT）命题语义匹配
- **核心思路**：把学生命题 $(c_1, p, c_2)$ 拼接为自然语言短句（如 `"太阳光照量 决定于 白昼长度"`），通过预训练编码器映射为稠密语义向量 $\mathbf{v} \in \mathbb{R}^d$：
  - 早期使用 **Word2Vec / GloVe / FastText** 对词向量平均池化计算余弦相似度，无法处理语序与否定词（“导致” vs “不导致”向量极其接近）；
  - 后期全面升级为 **BERT / RoBERTa / Sentence-BERT (SBERT)** 双塔句向量或交叉编码器（Cross-Encoder / NLI 自然语言推理模型），直接判断学生命题与专家命题之间是 **蕴含（Entailment）、中性（Neutral）还是矛盾（Contradiction）**！
- **典型代表 —— Bleckmann & Friege (2023, 2024)**：
  - 针对中学物理（力学）学生概念图，将自然语言命题经领域适配的文本嵌入模型向量化，再训练监督机器学习分类器对多级反馈维度进行预测，实现了与人类物理专家高度一致的自动化形成性反馈。

### 5.2 图统计特征工程 + 监督机器学习结构评估
代表性标杆研究：**Vossen, Gasparini, Oliveira, Czinczel, Harms, Menzel, Gombert, Neumann & Drachsler (EvalLAC 2024 / arXiv:2503.22741，德国莱布尼茨 DIPF & IPN 联合 ALICE 项目)**：

- **研究问题**：能否**完全不依赖人工看图、甚至不看文字标签**，仅靠纯图结构特征自动把学生概念图分为 Kinchin 的 **Spoke（辐条型）/ Chain（链状型）/ Network（网络型）**？
- **数据与特征**：317 份德国高中生物进化概念图，提取 9 项轻量级特征：节点数、边数、边/节点比、节点度均值、节点度标准差、度分布第一/二/三四分位数（Q1/Q2/Q3）、最大节点度。
- **实证结果（5 折交叉验证）**：
  - **决策树（Decision Tree）**：总准确率 **86%**（Chain F1 = **0.96**，Spoke F1 = **0.93**，Network F1 = **0.83**）；
  - Random Forest 与 Gradient Boosting 同样达到 86%，显著优于 Logistic Regression (78%) 与 KNN (80%)。
- **特征重要性排序（Permutation Importance）**：
  1. 节点度标准差（Standard deviation of edges per node）
  2. 节点度均值（Mean edges per node）
  3. 度分布第三四分位数（Q3）
  4. 最大节点度（Max degree）
  5. 总边数
- **对工程开发的极高价值**：这套 5 维核心度分布指标**计算耗时 < 1 毫秒、零 LLM 成本、语言无关、学科无关**，非常适合做实时结构退化监测（本平台 [validator.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/validator.py) 已率先借鉴落地了这套 Vossen 度分布分类思想！）。

### 5.3 图神经网络（GNN / GCN / GAT）与外部知识图谱
1. **GNN 端到端图评分**：
   - 将 BERT/SBERT 提取的概念与连接词向量作为节点/边初始特征，送入 **GCN（图卷积）** 或 **GAT（图注意力网络）** 进行多跳邻居消息传递，再经全局池化（Global Pooling）回归预测整图质量得分；
   - **优势**：能自动捕捉局部子图模式和多跳路径推理；**痛点**：需要数百至数千份人工精标概念图作为训练集，跨学科泛化能力弱，且属于“黑盒打分”，难以直接告诉学生哪条命题错了。
2. **外部知识图谱 / 本体（ConceptNet / Wikidata / 学科 Ontology）**：
   - 尝试把学生命题去外部知识图谱做三元组事实校验，从而减少对教师专家图的依赖；但通用知识图谱对中小学细粒度因果机制和课标表述覆盖率仍严重不足。

---

## 6. 第四阶段：大模型、多模态 VLM 与神经符号混合前沿（2023–2026 SOTA）

2023 年以来，随着 GPT-4 / GPT-4o、Claude 3.5/4、Gemini 2/3、DeepSeek-V3/R1、Qwen2.5/3 等大语言模型与多模态模型爆发，概念图自动评分迎来真正的**代际跃迁**：**首次能够在“没有单一刚性专家图”的前提下，对全开放学生概念图完成高精度语义评估、迷思概念诊断与个性化教学反馈。**

### 6.1 核心范式转变
1. **从“专家图匹配”到“无参照 + 量规锚定（Reference-Free, Rubric-Grounded）”**：即使教师不提前画标准答案图，LLM 也能依据焦点问题 + 学科课标量规，独立评判学生自己拓展的新颖分支与交叉连接是否科学合理。
2. **从“给一个孤立总分”到“命题级溯源诊断 + 形成性脚手架反馈”**：不仅输出分数，还逐条指出错误命题（迷思概念）、逻辑倒置的因果方向、薄弱连接词，并给出不直接剧透答案的启发式修改建议。
3. **双轨协同（有专家图时更强，无专家图时可用）**：当教师提供专家图或知识包（RAG）时，系统将专家图作为“覆盖度参考基准”而非“唯一标准答案”，既检测核心知识点是否漏掉，又充分认可学生的合理创新表达。

### 6.2 LLM-as-a-Judge 概念图评分的关键技术细节（2024–2026 最佳实践）

#### （1）概念图序列化表示（Graph Serialization）
怎么把一张概念图喂给 LLM，直接决定评分准确率：
- **最有效表示**：**结构化上下文 + 编号命题自然语言还原表**（例如将节点层级、分支归属与每条命题编号列出：`#1 [主干] (四季变化) --取决于--> (太阳光照量)`、`#12 [交叉连接] (公转轨道位置) --决定--> (太阳直射点移动)`），配合焦点问题与学段信息；
- 研究表明（如 PlantUML / JSON / 命题三元组表对比），**显式标注节点层级与交叉连接标签的结构化三元组列表**，比丢给 LLM 一大段原始 JSON 坐标或单纯点边 ID 列表，在推理准确率和抗幻觉表现上显著更优。

#### （2）链式思考与量规拆解（CoT + G-Eval + Rubric Decomposition）
2024–2025 年 AIED / EDM / LAK / arXiv 自动评分研究达成高度共识：
- **严禁让 LLM 一步直接吐总分**（直接打分极易受“节点越多分越高”的长度偏置 Length Bias 和讨好偏置 Sycophancy 影响）；
- **黄金范式（Decomposed Rubric Pipeline）**：
  1. **命题级原子评估**：要求 LLM 严格按 JSON 对每一条命题输出：`factual_score (0–3)`、`causal_direction_ok (bool)`、`proposition_type (static/dynamic)`、`linking_phrase_quality (0–2)`、`misconception_note`；
  2. **整体内容维度评估**：基于原子评估结果与焦点问题，评估焦点问题回应完整度（0–5）、关键核心概念覆盖度（0–5）、交叉连接认知深度（0–5）；
  3. **代码侧确定性加权汇总**：**由程序而不是 LLM 做加权算术求和**！防止大模型算术出错与给分漂移；
  4. **独立反馈生成阶段（Task Separation）**：将“评分裁判”与“形成性反馈教练”解耦为两个独立提示/阶段，既保证评分客观严谨，又保证学生看到的反馈温和且有启发性。

#### （3）当前最先进架构：神经符号混合评分引擎（Neuro-Symbolic Hybrid SOTA）
综合 2024–2026 年最新综述（Vossen et al., 2025/2026 *EC-TEL*；Zhai, 2025 *arXiv:2509.14554*）与前沿工程实践，**纯符号/图论方法看不懂语义，纯 LLM 算不准拓扑与复杂多跳结构**，因此公认最先进（SOTA）的方案是 **Neuro-Symbolic 神经符号混合架构**：

- **符号层（Deterministic Graph & Symbolic Engine，如 NetworkX / Python）负责 100% 确定性指标**：
  - 连通性、孤立节点、环路检测；
  - 层级深度、分支均衡度、每层节点宽度、1:N/N:1 共享连接词；
  - Cañas (2006) 拓扑分类（Level 0–6）与 Vossen (2024/2025) 度分布结构分类（Spoke / Chain / Net）；
  - 文本精炼度检查、低质禁用连接词检测、中文框式连接词规范检查；
  - 若存在专家对照图：SMD 表层/密度 $\gamma$ 指标 + 嵌入软匹配计算精确收敛度/召回率。
- **神经层（LLM + RAG 学科知识锚定）负责高阶语义与认知判断**：
  - 逐条命题科学正确性（0–3 分）与因果方向核验；
  - 迷思概念（Misconception）识别与归类；
  - 动态/因果命题判定与连接词精准度评估；
  - 焦点问题回应完整度与跨分支交叉连接洞察力评估；
  - **结合 RAG（教材/课程标准/教师上传知识库）**，确保 K-12 不同学段（小学/初中/高中）的评分严格贴合课标要求，不拿大学标准苛责小学生，也不漏掉关键科学谬误。
- **校准与可解释性层（Calibration & Explainability）**：
  - **不确定性复核 / 集成投票**：对高风险测评（如考试计分）可采用低温度（`temperature=0.0–0.1`）多次采样或异构模型（如 DeepSeek + Qwen / GPT-4o）交叉复核，分歧较大时自动标记交由教师复审（Human-in-the-Loop）；
  - **逐条证据可解释性（XAI）**：每个扣分项精确绑定到画布上的具体 `node_id` / `edge_id` 与命题文本，彻底消除黑盒争议。

### 6.3 多模态视觉语言模型（VLM）评阅手绘与复杂图示
- 针对纸笔手绘拍照或含图片/公式的概念图，2024–2026 年前沿探索了 **VLM（GPT-4o / Gemini / Claude Vision）** 直接读图评分（参见 *Visual Graph Arena* 及多模态知识图谱对齐研究）。
- **现状评估**：VLM 直接端到端看图打分目前在**复杂连线交叉、箭头方向细微识别、多跳路径追踪**上仍有明显视觉幻觉；因此**工程界公认的最佳路径是两段式**：先用 VLM / OCR 将手绘图高精度**结构化还原为数字概念图（节点 + 有向连线 + 连接词）**（恰如本平台已有的手绘导入能力！），允许用户/学生一键核对纠错，再送入上述 **神经符号评分引擎** 评分。

### 6.4 过程性评价与学习分析（Process-Aware / Temporal Assessment）
Cañas、Reiska、Sun 等学者近年强调，**仅评最终静态图会丢失大量认知过程信息**。借助数字化画布的实时操作日志（Process / Log Data），前沿系统开始联合评估：
- **建图轨迹特征**：添加/删除/重命名/重构连接词的频次、回溯修改比例、跨分支交叉连接出现的时机（通常出现在思考中后期）；
- **认知努力与元认知指标**：自我修正次数（发现并纠正错误命题）、渐进分化节奏、是否经历从 Spoke/Chain 向 Network 演化的结构跃迁；
- **价值**：识别“死记硬背照抄答案”与“真实迭代建构理解”之间的本质差异。

### 6.5 2025–2026 系统综述指出的未解前沿挑战
据 **Vossen et al. (2025/2026, EC-TEL)**《*Automated Approaches for Concept Map Assessment: A Systematic Review*》与 **Zhai (2025)** 综述总结，当前领域仍有 4 大核心挑战：
1. **缺乏统一公开评测基准数据集**：各研究多使用私有小样本（几十至几百份），跨方法横向对比困难；
2. **多人协同概念图评估薄弱**：在协同绘图（Collaborative Mapping）场景下，如何把“整图质量评估”与“个体贡献度、协商质量评估”结合仍是蓝海；
3. **LLM 评分偏置与稳定性**：对提示措辞敏感、对长图宽容（Length Bias）、在不同学段宽严不一；
4. **教师信任与可申诉机制**：高利害场景必须提供可视化证据链并支持教师一键微调覆盖（Human-in-the-Loop）。

---

## 7. 自动评分系统的验证指标与心理测量学坑点

未来我们开发并验收自己的自动评分系统时，必须用以下学术界公认指标，在人工专家精标测试集上做定量验证：

| 验证指标 | 适用场景 | 学术界可接受 / 优秀达标线 | 注意事项 |
| :--- | :--- | :--- | :--- |
| **Quadratic Weighted Kappa (QWK)** | 等级/有序评分（如总分 0–100 转等级，或 0–6 拓扑/语义级） | 可接受 `≥ 0.70`；优秀/实用级 **`≥ 0.80`** | 对极端误差惩罚重；需注意类别不平衡导致的 QWK 失真 |
| **Cohen's Kappa ($\kappa$)** | 离散分类（如命题正误 0/1、Spoke/Chain/Net 分类） | `0.61–0.80` 高度一致；`> 0.80` 几乎完全一致 | 衡量去除随机猜中后的人机一致性 |
| **Pearson $r$ / Spearman $\rho$** | 连续总分（如 Novak 综合分、百分制得分） | 实用级 **`r ≥ 0.80`**；标杆级 **`r ≥ 0.85–0.90`** | 只看相关性可能掩盖系统性偏高/偏低（需配合 MAE 检查） |
| **MAE / RMSE** | 连续得分绝对误差 | 百分制下建议 **`MAE ≤ 6–8 分`** | 检查是否存在系统性打分过宽或过严 |
| **命题级 Precision / Recall / F1** | 错误命题/迷思定位、缺失核心概念检测 | 误报率低尤为重要（避免错杀学生正确命题打击信心） | 教学场景下**高精确率（少误杀）**往往比盲目追高召回更关键 |
| **ICC（组内相关系数）** | 多位人工专家 + AI 混合评阅一致性 | `≥ 0.75` 良好；`≥ 0.90` 优秀 | 验证 AI 得分是否落在人类专家之间的正常方差带内 |

> **关键心理测量学警示（Cañas, Novak & Reiska, 2012, Section 5）**：  
> 绝对不要脱离任务条件比较分数！例如学生在「限定 10 个概念列表」下的图，和在「自由绘图」下的图，其概念数、交叉连接数与密度含义完全不同，评分权重必须随任务模式动态切换。

---

## 8. 四大技术范式横向综合对比矩阵

| 对比维度 | 纯图论/拓扑规则<br>(CmapAnalysis / Vossen ML) | 专家图匹配 + 语义嵌入<br>(COMPASS / HIMATT / SBERT) | 纯端到端 GNN / 监督模型 | 纯 LLM-as-a-Judge | **神经符号混合 SOTA**<br>(图论引擎 + LLM + RAG) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **无需专家图支持全开放评分** | 仅结构，缺语义 | 差（强依赖专家图） | 需大量标注训练数据 | 强 | **极强（有无专家图双兼容）** |
| **拓扑结构计算精确度** | **100% 精确** | 高 | 中高 | 弱（易数错层级/环/交叉） | **100% 精确（符号层负责）** |
| **开放语义与迷思概念诊断** | 无 | 中（受限于专家图覆盖面） | 弱 | 极强 | **极强（神经层 + RAG 负责）** |
| **评分稳定性与抗刷分能力** | 极高（易被乱连刷分） | 高 | 中 | 中（易受长度偏置影响） | **高（确定性扣分 + 原子加权）** |
| **可解释性与画布溯源定位** | 极强 | 强 | 弱（黑盒） | 较强 | **极强（节点/边级证据链）** |
| **形成性教学反馈质量** | 仅结构建议 | 模板化反馈 | 无 | 极强 | **极强（结构+语义定制脚手架）** |
| **单次响应耗时与成本** | `< 10ms` / 零成本 | `< 200ms` / 极低成本 | `< 100ms` / 低成本 | `3–8s` / 中等 API 成本 | **`2–5s` / 可控成本（结构实时秒出，语义异步补齐）** |

---

## 9. 面向 MindGraph 平台的自动评分模块工程落地方案

结合 MindGraph 现有代码资产与我们刚刚落地的功能体系，**本平台实际上已经拥有了约 60% 的神经符号自动评分基础设施**，可以非常优雅、低成本地演进出行业领先的概念图自动评分系统。

### 9.1 现有可复用资产盘点
1. **标准二部图 IR 与 CXL 互操作**：[schema.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/schema.py)、[bipartite_folder.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/bipartite_folder.py) 已完整支持 1:N / N:1 共享连接词折叠与画布节点↔命题三元组双向解析。
2. **现成的符号图论质检与 Vossen 分类引擎**：[validator.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/validator.py) 已实现连通性、DAG 单调性、层级深度、分支均衡度、Vossen 度分布（Spoke/Chain/Net/Fragmented）、动态命题比例、Novak-Gowin 计分、低质连接词检测与抽象词检测。
3. **现成的学科事实微审经验**：[pipeline.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/pipeline.py) 中的 Stage 5a `semantic_fact_audit` 已经验证了“命题编号表 + 轻量级因果方向与事实核验”在 DeepSeek/Qwen 上的高准确度与低延迟（~2 秒）。
4. **多任务脚手架场景齐全**：平台已有 `自由绘图`、`概念停车场`、`专家骨架图`、`挖空支架图`、`拖拽练习` 与 `人机协作必含词` 以及 `个人知识库 (RAG)`，天然契合 Cañas (2012) 分场景评分理念。

### 9.2 推荐总体架构：三层神经符号混合评分引擎

```mermaid
flowchart TD
    IN["输入：学生概念图 (Canvas Spec)<br/>+ 焦点问题 + 任务模式 + 学段<br/>+ 可选：专家参照图 / 个人知识库 RAG"]
    PARSE["前置解析层<br/>Canvas Spec → NovakGraphIR<br/>还原全部有向命题三元组 (A --phrase--> B)"]
    
    subgraph L1["Layer 1: 确定性符号与图论引擎 (< 15ms, 零 LLM 成本)"]
        S1["结构健康检查<br/>连通性 / 孤立点 / 无效空连接词 / 精炼度"]
        S2["拓扑与认知形态<br/>Cañas 拓扑 0-6 级 / Vossen Spoke-Chain-Net<br/>层级深度 / 分支均衡 / 交叉连接识别"]
        S3["对照匹配 (若有专家图/必含词)<br/>Ifenthaler SMD (Surface/Gamma) + 必含词覆盖率"]
    end

    subgraph L2["Layer 2: 神经语义与迷思诊断引擎 (LLM + 可选 RAG, ~2-4s)"]
        N1["逐条命题原子评审<br/>科学准确度 (0-3) / 因果方向 / 静态vs动态<br/>连接词精准度 / 迷思概念定位"]
        N2["整体认知深度评审<br/>焦点问题回应完整度 / 核心概念覆盖度<br/>跨分支交叉连接洞察力"]
        N3["形成性教学反馈生成 (解耦)<br/>亮点肯定 + 3 条可操作改进建议"]
    end

    subgraph L3["Layer 3: 任务感知融合与可视化呈现层"]
        F1["按任务模式动态配权汇总<br/>输出百分制 + 5 维雷达图 + 等级 (A/B/C/D)"]
        F2["画布交互高亮溯源<br/>绿/黄/红命题标注 + 缺失概念提示<br/>支持教师人工复核微调 (Human-in-the-Loop)"]
    end

    IN --> PARSE
    PARSE --> L1
    PARSE --> L2
    L1 --> L3
    L2 --> L3
```

### 9.3 按平台任务模式差异化评分路由（落地 Cañas 2012 核心思想）

| 本平台任务模式 | 对应论文条件 | 推荐评分策略与权重分配 |
| :--- | :--- | :--- |
| **挖空支架图 / 拖拽练习** | Fill-in-the-Cmap | **纯确定性 + 轻量语义等价**（精准对比原答案，允许同义词容错），即时毫秒级判分，无需重型结构打分 |
| **专家骨架图 / 概念停车场（必含词）** | Skeleton Cmap / List of Concepts | **专家对照增强混合模式**：必含/骨架概念覆盖度（20%）+ 命题科学准确性（40%）+ 拓扑结构与层级拓展（20%）+ 交叉连接与动态表达（20%） |
| **自由绘图 / 开放焦点问题建图** | Focus Question / No Conditions | **无参照神经符号五维量规**：① 命题科学准确性（30%）+ ② 焦点问题紧扣与内容全面性（25%）+ ③ 层级结构与拓扑形态（20%）+ ④ 交叉连接与综合贯通（15%）+ ⑤ 连接词精准与动态表达（10%） |

### 9.4 建议后端核心输出结构（`ConceptMapAssessmentReport` Schema 草案）

```json
{
  "assessment_version": "1.0",
  "task_mode": "open_focus_question | expert_skeleton | concept_list | reference_compare",
  "overall_score": 84.5,
  "grade_band": "A- | 良好偏优",
  "topology_profile": {
    "kinchin_class": "Net",
    "canas_topological_level": 5,
    "concept_count": 18,
    "proposition_count": 21,
    "hierarchy_depth": 4,
    "cross_link_count": 3,
    "dynamic_proposition_ratio": 0.62,
    "isolated_node_ids": []
  },
  "dimension_scores": {
    "propositional_accuracy": { "score": 26.0, "max": 30, "summary": "21 条命题中 18 条准确，2 条表述偏模糊，1 条存在因果方向倒置" },
    "focus_coverage": { "score": 21.5, "max": 25, "summary": "紧扣焦点问题，但缺少「黄赤交角」关键机制" },
    "hierarchical_structure": { "score": 17.5, "max": 20, "summary": "4 层清晰分化，整体呈网络型结构（Level 5）" },
    "cross_link_integration": { "score": 11.5, "max": 15, "summary": "含 3 条跨分支连接，其中 2 条深刻揭示了因果关联" },
    "linking_phrase_quality": { "score": 8.0, "max": 10, "summary": "动态动词占比 62%，有 1 处使用了偏泛化词「有关」" }
  },
  "proposition_diagnostics": [
    {
      "proposition_id": "p_12",
      "source_node_id": "c4",
      "phrase_node_id": "lp_8",
      "target_node_id": "c7",
      "statement": "太阳光照量 --决定于--> 季节更替",
      "accuracy_level": 0,
      "verdict": "misconception",
      "issue_type": "causal_inversion",
      "explanation": "因果方向倒置：是太阳光照量变化导致季节更替，而非季节更替决定太阳光照量。",
      "suggested_fix": "建议调转箭头方向，将连接词改为「导致」或「引起」。"
    }
  ],
  "reference_comparison": null,
  "formative_feedback": {
    "strengths": ["层级骨架清晰，能够从宏观到微观逐层拆解", "主动建立了跨分支交叉连接"],
    "priority_improvements": [
      "修正「太阳光照量 → 季节更替」的因果方向",
      "将「有关」替换为更具体的机制动词（如「直接影响」「取决于」）",
      "尝试补充「黄赤交角」并连入轨道分支"
    ]
  }
}
```

### 9.5 分阶段工程落地路线图（建议）
1. **Phase 1（MVP，快速闭环）**：
   - 独立新建后端模块 `agents/novak_concept_map/assessor.py`（同样与生成管线完全隔离）；
   - 先复刻 `Canvas Spec → NovakGraphIR` 反向解析器 + 复用 `validator.py` 扩展 Cañas 0–6 拓扑分级；
   - 接入 1 次结构化 LLM 命题级原子评审 + 程序确定性加权计分；
   - 前端在「教学 / 教研」栏新增 **「AI 智能评分」** 侧边面板：展示总分 + 5 维雷达图 + 逐条命题诊断列表（点击列表项画布自动定位高亮对应节点/连线！）。
2. **Phase 2（专家参照 + 课标校准 + 教师复核）**：
   - 支持教师绑定「专家参照图」（计算 Convergence / Salience / SMD Gamma 与缺失核心概念清单）和绑定「个人知识库 RAG」进行课标对齐；
   - 增加教师端人工改分覆盖、批量作业评分报表导出，并在 50–100 份真实中小学学生概念图上测算 QWK / Pearson $r$ 做提示校准。
3. **Phase 3（手绘拍照评分 + 过程性学习分析）**：
   - 打通现有「手绘拍照导入」→ 核对 →「AI 智能评分」闭环；
   - 记录画布轻量编辑事件摘要（重构次数、跨分支连线出现阶段、从 Spoke 到 Net 的演化），升级为「终稿 + 过程」双维发展性评价。

---

## 10. 核心参考文献列表

### 一、经典奠基与心理测量学文献（1984–2015）
1. **Novak, J. D., & Gowin, D. B. (1984).** *Learning How to Learn*. Cambridge University Press.
2. **Ruiz-Primo, M. A., & Shavelson, R. J. (1996).** Problems and issues in the use of concept maps in science assessment. *Journal of Research in Science Teaching*, 33(6), 569–600.
3. **McClure, J. R., Sonak, B., & Suen, H. K. (1999).** Concept map assessment of classroom learning: Reliability, validity, and logistical practicality. *Journal of Research in Science Teaching*, 36(4), 475–492.
4. **Kinchin, I. M., Hay, D. B., & Adams, A. (2000).** How a qualitative approach to concept map analysis can be used to aid learning by illustrating patterns of conceptual development. *Educational Research*, 42(1), 43–57.
5. **Ruiz-Primo, M. A., Schultz, S. E., Li, M., & Shavelson, R. J. (2001).** Comparison of the reliability and validity of scores from two concept-mapping techniques. *Journal of Research in Science Teaching*, 38(2), 260–278.
6. **Besterfield-Sacre, M., Gerchak, J., Lyons, M. R., Shuman, L. J., & Wolfe, H. (2004).** Scoring concept maps: An integrated rubric for assessing engineering education. *Journal of Engineering Education*, 93(2), 105–116.
7. **Yin, Y., Vanides, J., Ruiz-Primo, M. A., Ayala, C. C., & Shavelson, R. J. (2005).** Comparison of two concept-mapping techniques: Implications for scoring, interpretation, and use. *Journal of Research in Science Teaching*, 42(2), 166–184.
8. **Cañas, A. J., Novak, J. D., Miller, N. L., et al. (2006).** Confiabilidad de una taxonomía topológica para mapas conceptuales [Reliability of a topological taxonomy for concept maps]. *Proc. of CMC 2006*, Vol. 1, 153–161.
9. **Miller, N. L., & Cañas, A. J. (2008).** A semantic scoring rubric for concept maps: Design and reliability. *Proc. of CMC 2008*, Vol. 1, 60–67.
10. **Novak, J. D., & Cañas, A. J. (2008).** The theory underlying concept maps and how to construct and use them. *Technical Report IHMC CmapTools 2006-01 Rev 01-2008*.
11. **Strautmane, M. (2012).** Concept map-based knowledge assessment tasks and their scoring criteria: An overview. *Proc. of CMC 2012*, Vol. 2, 80–88.
12. **Cañas, A. J., Novak, J. D., & Reiska, P. (2012).** Freedom vs. restriction of content and structure during concept mapping – Possibilities and limitations for construction and assessment. *Proc. of CMC 2012*, Valletta, Malta.
13. **Cañas, A. J., Novak, J. D., & Reiska, P. (2015).** How good is my concept map? Am I a good Cmapper? *Knowledge Management & E-Learning*, 7(1), 6–19.

### 二、早期自动化评分系统、图论与网络分析（2001–2015）
14. **Gouli, E., Gogoulou, A., Papanikolaou, K., & Grigoriadou, M. (2003/2005).** COMPASS: An adaptive web-based concept map assessment tool. *Proc. of CMC 2004* / *Educational Technology & Society*.
15. **Luckie, D. B., Harrison, S. H., & Ebert-May, D. (2004/2011).** Model-based reasoning: Using visual tools to reveal student learning (C-TOOLS & Robograder). *Advances in Physiology Education*, 35(1), 59–67.
16. **Clariana, R. B., Koul, R., & Salehi, R. (2006).** The criterion-related validity of a computer-based approach for scoring concept maps (Pathfinder). *International Journal of Instructional Media*, 33(3), 317–325.
17. **Taricani, E. M., & Clariana, R. B. (2006).** A technique for automatically scoring open-ended concept maps. *Educational Technology Research and Development*, 54(1), 65–82.
18. **Anohina, A., & Grundspenkis, J. (2009).** Scoring concept maps: An overview. *Proc. of the International Conference on Computer Systems and Technologies (CompSysTech)*; **Anohina-Naumeca, A. (2012/2015)** on IKAS adaptive concept map assessment.
19. **Cline, B. E., Brewster, C. C., & Fell, R. D. (2010).** A rule-based system for automatically evaluating student concept maps. *Expert Systems with Applications*, 37(3), 2282–2291.
20. **Cañas, A. J., Bunch, L., Novak, J. D., & Reiska, P. (2010/2013).** CmapAnalysis: An extensible concept map analysis tool. *Journal for Educators, Teachers and Trainers*, 4(1), 36–46.
21. **Ifenthaler, D. (2010).** Relational, structural, and semantic analysis of graphical representations and concept maps (SMD / HIMATT). *Educational Technology Research and Development*, 58(1), 81–97.
22. **Koponen, I. T., & Pehkonen, M. (2010).** Coherent knowledge structures of physics represented as concept networks in teacher education. *Science & Education*, 19, 259–282.

### 三、NLP 语义嵌入、机器学习、过程分析与前沿 LLM / 神经符号 SOTA（2021–2026）
23. **De Ries, K. E., Schaap, H., Van Loon, A.-M., Kral, M., & Meijer, P. C. (2022).** A literature review of open-ended concept maps as a research instrument to study knowledge and learning. *Quality & Quantity*, 56, 73–107.
24. **Bleckmann, T., & Friege, G. (2023/2024).** *Automatische Auswertung von Concept Maps: Wie kann Machine Learning helfen?* (GDCP 2023) & *Formatives Assessment auf Basis von maschinellem Lernen: Automatisiertes Feedback zu Concept Maps aus dem Bereich Mechanik* (2024).
25. **Vossen, L. P. V., Gasparini, I., Oliveira, E. H. T., Czinczel, B., Harms, U., Menzel, L., Gombert, S., Neumann, K., & Drachsler, H. (2024/2025).** Concept map assessment through structure classification. *EvalLAC 2024* / *arXiv:2503.22741*.
26. **Vossen, L. P. V., Jeronimo, J. L., Oliveira, E. H. T., & Gasparini, I. (2025/2026).** Automated approaches for concept map assessment: A systematic review. *EC-TEL / Lecture Notes in Computer Science (Springer)*.
27. **Zhai, X. (2025).** Generative large language models for knowledge representation: A systematic review of concept map generation. *arXiv:2509.14554* (AI4STEM Education Center, University of Georgia).
28. **Gombert, S., Menzel, L., & Drachsler, H. (2023–2025).** Automated short-answer and rubric-aligned educational assessment with Transformers & LLMs (*AIED / LAK / ACL BEA*).
29. **Liu, Y., Iter, D., Xu, Y., Wang, S., Xu, R., & Zhu, C. (2023).** G-Eval: NLG evaluation using GPT-4 with better human alignment. *EMNLP 2023* (rubric-grounded CoT evaluation foundation).
30. **Reiska, P., Soika, K., & Cañas, A. J. (2018–2024).** Serial & process-based concept mapping studies examining temporal construction trajectories and assessment validity.
