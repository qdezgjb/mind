# 权威参考文献、官方文档与工程工具索引

## 1. 诺瓦克概念图奠基性著作与技术报告

1. **Novak, J. D., & Gowin, D. B. (1984).** *Learning How to Learn.* Cambridge University Press.  
   - 奠基之作，正式系统阐述了概念图理论及经典的**诺瓦克-高文定量评分体系**（命题 1 分、层级 5 分/层、交叉连接 10 分/条、具体例子 1 分/个）。
2. **Novak, J. D., & Cañas, A. J. (2006 / Rev. 2008).** *The Theory Underlying Concept Maps and How to Construct and Use Them.* Technical Report IHMC CmapTools 2006-01 Rev 01-2008, Florida Institute for Human and Machine Cognition (IHMC).  
   - **本地已保存原文 PDF**：[`Novak_Canas_2008_TheoryUnderlyingConceptMaps.pdf`](Novak_Canas_2008_TheoryUnderlyingConceptMaps.pdf)
   - **官方在线版**：https://cmap.ihmc.us/docs/theory-of-concept-maps
   - **官方 PDF 源地址**：https://cmap.ihmc.us/docs/pdf/TheoryUnderlyingConceptMaps.pdf
3. **Ausubel, D. P. (1968).** *Educational Psychology: A Cognitive View.* Holt, Rinehart & Winston.（及 Ausubel, Novak & Hanesian, 1978）  
   - 诺瓦克概念图的心理学理论根基：同化理论（Assimilation Theory）、有意义学习（Meaningful Learning）、上位/下位包容（Subsumption）、渐进分化（Progressive Differentiation）与综合贯通（Integrative Reconciliation）。

---

## 2. 拓扑分类与语义质量评价文献

4. **Kinchin, I. M., Hay, D. B., & Adams, A. (2000).** How a qualitative approach to concept map analysis can be used to aid learning by illustrating patterns of conceptual development. *Educational Research*, 42(1), 43–57.  
   - 提出经典的 **Spoke（辐条型）/ Chain（链状型）/ Net（网络型）** 拓扑分类法。
5. **Cañas, A. J., Novak, J. D., Miller, N. L., Collado, C., Rodríguez, M., Concepción, M., Santana, C., & Peña, L. (2006).** Confiabilidad de una taxonomía topológica para mapas conceptuales（A Topological Taxonomy for Concept Maps）. *Proceedings of CMC 2006*.  
   - 提出概念图拓扑复杂度的分层分类标准。
6. **Miller, N. L., & Cañas, A. J. (2008).** A Semantic Scoring Rubric for Concept Maps: Design and Reliability. *Proceedings of CMC 2008*.  
   - 深入区分**静态命题（Static Propositions）**与**动态命题（Dynamic Propositions）**，提出语义质量评分量表。
7. **Cañas, A. J., Novak, J. D., & Reiska, P. (2015).** How Good is My Concept Map? Am I a Good Cmapper? *Knowledge Management & E-Learning (KM&EL)*, 7(1), 6–19.  
   - 总结“好概念图”的拓扑与语义双维度综合评判标准，以及 CmapAnalysis 自动化分析工具的指标体系。

---

## 3. 官方工具、文件格式标准与开源生态（供后续开发）

### 3.1 IHMC CmapTools 与 CXL 标准
- **IHMC Cmap 官方文档门户**：https://cmap.ihmc.us/docs/
- **CXL（Concept Mapping Extensible Language）**：IHMC 官方 XML 交换格式，采用 `concept-list`、`linking-phrase-list`、`connection-list` 三表分离（语义内容与视觉样式解耦），便于导入/导出至 CmapTools。

### 3.2 分层有向图自动布局引擎（Sugiyama 算法生态）
- **ELK.js（Eclipse Layout Kernel）**：https://github.com/kieler/elkjs  
  - 强推荐用于前端/Node 交互式层级概念图自动排版（支持 `elk.layered`、边标签避让、层次分组与跨层曲线）。
- **Graphviz (`dot`)**：https://graphviz.org/  
  - 强推荐用于 Python/后端脚本自动化生成标准自上而下层级图（`rankdir=TB` + `rank=same` + `constraint=false` 处理交叉连接）。
- **NetworkX（Python）**：https://networkx.org/  
  - 强推荐用于图论校验与指标计算（连通性检测、DAG 拓扑层级检查、分叉度、最短路径、子树归属与交叉连接判定）。

### 3.3 自动概念图生成核心文献与本地已下载开放获取 PDF

详细学术综述请见 [`../docs/05_literature_review_auto_generation.md`](../docs/05_literature_review_auto_generation.md)，30+ 篇结构化对比清单请见 [`LITERATURE_MATRIX.md`](LITERATURE_MATRIX.md)。

本目录已保存的 5 篇核心论文全文 PDF：
- [`Novak_Canas_2008_TheoryUnderlyingConceptMaps.pdf`](Novak_Canas_2008_TheoryUnderlyingConceptMaps.pdf) — Novak & Cañas (2008)，诺瓦克概念图奠基性技术报告
- [`Zhai_2025_LLM_ConceptMapGeneration_SystematicReview_arXiv2509.14554.pdf`](Zhai_2025_LLM_ConceptMapGeneration_SystematicReview_arXiv2509.14554.pdf) — Zhai (2025)，大语言模型概念图生成系统综述（涵盖 28 篇研究与六大范式）
- [`Falke_Gurevych_2017_BringingStructureIntoSummaries_arXiv1704.04452.pdf`](Falke_Gurevych_2017_BringingStructureIntoSummaries_arXiv1704.04452.pdf) — Falke & Gurevych (EMNLP 2017 Best Resource Paper)，多文档概念图基准语料库与评测协议
- [`Lu_Dong_Yang_2021_GT_D2G_ConceptMapGeneration_arXiv2110.15720.pdf`](Lu_Dong_Yang_2021_GT_D2G_ConceptMapGeneration_arXiv2110.15720.pdf) — Lu, Dong & Yang (IEEE TKDE 2023)，弱监督任务引导图翻译框架 `GT-D2G`
- [`Vossen_2025_ConceptMapAssessmentStructure_arXiv2503.22741.pdf`](Vossen_2025_ConceptMapAssessmentStructure_arXiv2503.22741.pdf) — Vossen et al. (EvalLAC 2024 / arXiv 2025)，基于图特征的 Spoke/Chain/Network 自动拓扑分类（86% 准确率）

核心开源基准仓库：
- **UKPLab EMNLP 2017 Corpus & Eval Scripts**：https://github.com/UKPLab/emnlp2017-cmapsum-corpus
- **Sony CSL Paris Neuro-Symbolic + LLM Pipeline (LDK 2025)**：https://github.com/SonyCSLParis/concept_map

---

## 4. 本库下载图片原始来源清单

| 本地文件名 | 原始来源 URL |
| :--- | :--- |
| `01_concept_map_about_concept_maps.png` | https://cmap.ihmc.us/docs/images/Theory/Fig1CmapAboutCmaps-large.png |
| `02_why_do_we_have_seasons.png` | https://cmap.ihmc.us/docs/images/Theory/Fig5CmapSeasons-large.png |
| `03_birds_hierarchical_cmap.png` | https://cmap.ihmc.us/docs/images/Theory/Fig7Birds-large.png |
| `04_structure_of_universe_skeleton.png` | https://cmap.ihmc.us/docs/images/Theory/Fig11SkelStrUniv-large.png |
| `05_energy_transformations_submap.png` | https://cmap.ihmc.us/docs/images/Theory/Fig12EnergyTransf-large.png |
| `06_veterinary_curriculum_cmap.jpg` | https://cmap.ihmc.us/docs/images/Theory/Fig15CmapVeterinary-large.jpg |
| `07_nasa_mars_exploration_home.png` | https://cmap.ihmc.us/docs/images/Theory/Fig16ExploringMars-large.png |
| `08_anti_example_string_map.png` | https://cmap.ihmc.us/docs/images/Theory/Fig6PaperMillStringCmap-large.png |
| `09_nasa_human_exploration_submap.png` | https://cmap.ihmc.us/docs/images/Theory/Fig17HumanExploration-large.png |
| `10_variant_radial_water_cmap.jpg` | https://commons.wikimedia.org/wiki/File:Concept_map_Water_and_Its_Patterns_on_Earth%27s_Surface.jpg |
