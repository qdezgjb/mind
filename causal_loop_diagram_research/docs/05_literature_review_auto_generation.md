# 05. 因果循环图自动生成学术文献深度综述（2015–2026）

将非结构化自然语言、领域问题或专家访谈自动转化为严谨的**因果循环图（CLD）**，是系统动力学（SD）与人工智能（NLP / LLM）交叉领域近年来增长最快的研究方向。以下按技术代际梳理核心里程碑文献与对 MindGraph 研发的直接启发。

---

## 一、三代技术演进全景

| 代际与时期 | 代表范式 | 核心做法 | 代表工作 | 优势与核心瓶颈 |
| :--- | :--- | :--- | :--- | :--- |
| **第一代（2015–2021）** | 传统 NLP 依存句法 + 规则模板抽取 | 利用 POS/依存树、因果提示词典（because/leads to/increases）从访谈文本抽取因果对，再人工合环 | Kim & Andersen (2012) 编码法；早期文本挖掘 SD 辅助工具 | 可解释性强；但召回率低、无法识别隐含因果、极易漏掉跨段落闭环 |
| **第二代（2022–2024）** | LLM 零样本/少样本单轮生成 + 提示词工程 | 用 GPT-4/Claude 通过精心设计的结构化 Prompt 将动态问题或访谈文本转为变量、极性与反馈环 | **Hosseinichimeh et al. (2024)** (*System Dynamics Review*)；**Liu & Keith (2024/2025)**；**Lam et al. (2024)** | 大幅降低建图门槛；但单轮生成常出现“方向污染变量”“R/B 极性算错”“孤立开环”与布局混乱 |
| **第三代（2025–2026）** | **神经符号流水线 + 多智能体群体建模 + 形式化校验与自动评测** | 将 LLM 语义抽取与符号代数/图论校验（Johnson 环路、奇偶锁定、系统基模识别、多角色 GMB 评审）深度融合 | **Pipeline Algebra (MDPI, 2025)**；**LLM-CLD Review (ISDC, 2025)**；**Multi-Agent GMB (2025–2026)**；**CaLMo (2026)** | 兼具语义洞察力与数学严谨度，具备可复现、可验证、可教学落地的工程成熟度 |

---

## 二、重点里程碑文献精读

### 1. *From Text to Map: A System Dynamics Bot for Constructing Causal Loop Diagrams*
- **作者与出处**：Niyousha Hosseinichimeh, Aritra Majumdar, Ross Williams, Navid Ghaffarzadegan（Virginia Tech），发表于系统动力学顶级期刊 ***System Dynamics Review***, Vol. 40, Issue 3 (2024) / `arXiv:2402.11400`。
- **核心贡献**：
  - 提出首个面向系统动力学社区的 **System Dynamics Bot（SD Bot）**，自动化地从定性文本和利益相关者访谈中抽取变量、因果连线、极性并组装反馈回路。
  - 在两个基准数据集上做了系统实证评测：① 20 篇经典 SD 文献的文本-CLD 配对集；② 30 名受试者访谈文本与 3 位人类建模专家手工绘制 CLD 的盲评对照。
- **关键实测发现**：
  - SD Bot 在两个数据集上成功识别出约 **60% 的人类专家核心变量关系与反馈回路**，且耗时从数小时缩短至数十秒；
  - **主要失误类型**：① 将同一概念的不同措辞拆成重复变量（变量同义合并不足）；② 偶尔混淆 `+`/`-` 极性；③ 倾向于生成过多细枝末节变量导致图臃肿。
- **对 MindGraph 的直接启发**：必须设立独立的**变量归一化与精简阶段（Variable Canonicalization & Pruning）**，合并近义词并将全图严格限流在 6–14 个核心变量。

### 2. *Leveraging Large Language Models for Automated Causal Loop Diagram Generation: Enhancing System Dynamics Modeling through Curated Prompting Techniques*
- **作者与出处**：Ning-Yuan Georgia Liu & David R. Keith，SSRN 4906094 / `arXiv:2503.21798`（2024–2025）。
- **核心贡献**：
  - 针对**“给定动态假设/问题描述（无长文本），直接由 LLM 生成标准有向图 CLD”**的场景（与 MindGraph 用户输入一个问题直接生成 CLD 高度吻合！），系统对比了零样本、思维链（CoT）、角色扮演、规则清单约束、少样本系统基模示范等多种精选提示词组合。
  - 以经典系统动力学教科书中的专家参考 CLD 为金标准评测，证明**分步结构化精选提示（Curated Structured Prompting）**可使 LLM 生成出在回路完整度与结构质量上媲美人类专家的模型。
- **对 MindGraph 的直接启发**：直接支持我们采用**分阶段拆解管线**（先界定动态问题与系统基模 → 再生成中性变量池 → 再构建因果边与极性/延迟 → 最后校验闭环），效果远胜“一句话让模型直接输出整张图”。

### 3. *LLM-Powered, Expert-Refined Causal Loop Diagramming via Pipeline Algebra*
- **出处**：MDPI（2025 年 9 月）。
- **核心贡献**：
  - 提出 **Pipeline Algebra（PA）**，将 LLM 提示算子、确定性符号图变换（环路检测、极性验证、格式导出）与专家人工精修统一建模为强类型、幂等、可复现的代数流水线，解决纯 LLM 编排难以审计和复现的工程痛点。
- **对 MindGraph 的直接启发**：与我们在诺瓦克概念图中践行的**“LLM 负责语义 + Python 符号引擎负责图论校验与确定性布局 + 人类画布交互微调”**完全同频！

### 4. *Multi-Agent Group Model Building (GMB) & CoT Scaffolding*（2024–2026）
- **代表研究**：Lam et al. (2024–2025) 探索用教师-学生脚手架（Teacher-Student CoT Scaffolding）引导学习者逐步识别变量、极性与杠杆点；2025–2026 年多项系统动力学大会研究利用多智能体（领域专家 Agent + 主持人一致性校验 Agent）模拟群体建模工作坊（Group Model Building），先生成高质量初稿再交由人类讨论修订。
- **对 MindGraph 的直接启发**：非常适合延伸到 MindGraph 的**「人机协作生成 CLD」**（用户输入几个必含变量或核心矛盾，AI 补全反馈回路）与**「对话式增量修改」**（如“帮我加一条政策调节回路”“把熬夜的影响加上时间延迟”）。

### 5. *CaLMo (2026)* 与 *Evaluation and Review of CLDs using LLMs (2025)*
- **CaLMo (2026)**（`arXiv`）聚焦结构化 CLD 建模、自动反馈回路识别与系统基模自动检测，降低手工建模与排版错误。
- **ISDC 2025 LLM 评审研究**验证了使用 LLM + 结构规则自动审阅既有 CLD、指出缺失变量和逻辑漏洞的可行性，为 MindGraph 的**因果循环图自动评分**提供了直接学术背书。

---

## 三、学术综述提炼出的 5 条核心工程设计原则

1. **绝不让 LLM 承担数学计算**：环路枚举（Johnson 算法）、`R/B` 奇偶极性判定、顺/逆时针方向（Shoelace 公式）和坐标布局必须 100% 由确定性算法接管。
2. **先控变量、再连因果、后查闭环**：分阶段生成可显著降低“方向污染变量”和“开环退化”。
3. **显式引入系统基模先验**：在 Stage 1 动态问题分析时先判断主题贴近哪类系统基模（如增长极限、饮鸩止渴、公地悲剧、带延迟调节），生成的闭环会比盲目发散深刻一个量级。
4. **必须包含变量去重与节点限流**：防止产生 20+ 碎片变量组成的“毛球图”，保持 6–14 个变量、2–4 个主回路的最佳教学可读密度。
5. **神经符号自修正闭环（Critic Loop ≤ 2 轮）**：若 Validator 检出方向污染词、零闭环、孤立节点或语义极性存疑，带着精确缺陷清单定向返修，保障高一次通过率。
