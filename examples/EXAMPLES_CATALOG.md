# 诺瓦克层级概念图权威样例图库解析（Examples Catalog）

本目录 `examples/images/` 下共保存了 **10 张经视觉逐一核验**的权威来源概念图样例，分为三大类：
- **核心正例（7 张）**：严格符合诺瓦克自上而下层级规范的经典样例（全部来自诺瓦克与卡尼亚斯 IHMC 官方技术报告），涵盖元定义、自然科学因果机制、教学骨架与概念池、复杂学科课程、航天工程主图与子图。
- **软件生态正例（2 张）**：展示 IHMC CmapTools 中嵌套多图与多媒体资源挂载。
- **边界对照例（2 张：1 张反例 + 1 张非层级变体）**：用于明确告诉后续自动生成算法**哪些形态需要规避**。

---

## 一、核心正例：标准诺瓦克层级概念图（重点开发参考）

### 1. 元概念图：关于概念图的概念图（最权威的定义示范）
- **文件**：[`01_concept_map_about_concept_maps.png`](images/01_concept_map_about_concept_maps.png)
- **来源**：Novak & Cañas (2008), *The Theory Underlying Concept Maps and How to Construct and Use Them*, Figure 1（IHMC 官方）
- **焦点问题**：*什么是概念图？它有哪些核心特征？*
- **层级与拓扑特征**：
  - **层级深度**：6 层（从 `Concept Maps` → `Organized Knowledge` → `Concepts / Propositions` → `Hierarchically Structured / Units of Meaning / Crosslinks` → `Creativity / Cognitive Structure / Interrelationships` → `Infants / Different Map Segments`）。
  - **关键交叉连接**：`Creativity` —（needed to see）→ `Interrelationships`；`Concepts` 与 `Propositions` 共同经由 `are` 指向 `Hierarchically Structured`。
  - **具体例子**：右侧分支 `Context Dependent` —（e.g.）→ `Personal` / `Social`。
- **对自动生成的工程启发**：
  - 展示**多对一汇聚**与**一对多共享连接词**（如 `Organized Knowledge` —`is comprised of`→ `Concepts` & `Propositions`）。
  - 视觉极为清爽：白底、直角矩形概念框、纯文字无边框连接词、清晰单向箭头。

---

### 2. 自然科学动态因果图：为什么会有四季？（最优小型单图范本）
- **文件**：[`02_why_do_we_have_seasons.png`](images/02_why_do_we_have_seasons.png)
- **来源**：Novak & Cañas (2008), Figure 5（IHMC 官方）
- **焦点问题**：*Why do we have seasons?（为什么地球上会有四季？）*
- **层级与拓扑特征**：
  - **概念数量**：11 个核心概念，**层级深度 5 层**（紧凑、零冗余、认知负荷极佳）。
  - **高比例动态因果命题**：几乎全是因果与机制动词（`are determined by`、`results in`、`is longer in`、`in summer points toward`、`has`），几乎没有枯燥的纯静态分类。
  - **典型多对多共享连接词**：`Length of Day` 与 `Height of Sun above Horizon` 共同经由同一个 `is determined by` 指向 `23.5 Degrees Tilt of Axis` 和 `Position in Orbit`。
  - **横向交叉对照**：`Length of Day` 与 `Height of Sun above Horizon` 分别斜向交叉连向左侧 `Summer` 与右侧 `Winter`，构成清晰的对比机制网。
- **对自动生成的工程启发**：
  - 我们已将此图完整编码为标准 JSON 原型 [`sample_novak_cmap.json`](sample_novak_cmap.json)，可直接作为后续 Schema 校验器与布局渲染器的**第一个基准测试用例（Golden Test Case）**！

---

### 3. 专家骨架图与概念池：宇宙的结构（展示 Focus Question + Parking Lot）
- **文件**：[`04_structure_of_universe_skeleton.png`](images/04_structure_of_universe_skeleton.png)
- **来源**：Novak & Cañas (2008), Figure 11（IHMC 官方）
- **焦点问题**：图顶部明确标注 *`Focus question: What is the structure of the Universe?`*
- **层级与拓扑特征**：
  - **概念池（Parking Lot）可视化**：画面左侧整齐排列 17 个待归位候选概念（`Atoms`, `Molecules`, `Heat`, `Light`, `Solids`...），直观演示诺瓦克构建法的中间步骤。
  - **双向交叉连接**：`Matter` ←—（`transformed where E=mc2`）—→ `Energy`（罕见但经典的双向箭头跨分支核心物理定律！）。
  - **共用下位概念汇聚**：`Matter` 和 `Energy` 共同汇聚到 `Usually Conserved` 与 `Organized`。
- **对自动生成的工程启发**：
  - 如果未来要做交互式概念图生成产品，可借鉴这种**“左侧概念池（Parking Lot）+ 右侧层级画布 + 顶部焦点问题栏”**的 UI 布局！
  - 数据模型需支持**双向交叉连接（bidirectional cross-link）**或两条互逆命题。

---

### 4. 高复杂度学科课程图：康奈尔大学兽医课程体系
- **文件**：[`06_veterinary_curriculum_cmap.jpg`](images/06_veterinary_curriculum_cmap.jpg)
- **来源**：Novak & Cañas (2008), Figure 15（康奈尔大学兽医学院教师团队协作构建）
- **层级与拓扑特征**：
  - **规模与深度**：约 26 个概念，**深度达 8–9 层**，属于复杂专家级学术概念图。
  - **高密度跨分支汇合**：中层 `Structures`、`Functions`、`Dysfunctions` 共同经由 `involve` → `Regulation` 以及 `in` → `Multiple Species` & `Multiple levels of Organization`；右下分支 `Maintain` 通过两条长跨度弧线回连左侧底部的 `Population` 与 `Individual`。
  - **规范举例**：`Skills` —`e.g.`→ `Manual` / `Analytic`；`Managements` —`e.g.`→ `Prevention` / `Treatment`。
- **对自动生成的工程启发**：
  - 展示大型专业领域图在**黑白学术出版风格**下如何通过纵向拉深和长曲线路由维持清晰度，是测试布局引擎在 25+ 节点高交叉场景下抗杂乱能力的标杆。

---

### 5. 工程知识模型主图：NASA 火星探索（Home Map + 分支配色典范）
- **文件**：[`07_nasa_mars_exploration_home.png`](images/07_nasa_mars_exploration_home.png)
- **来源**：Novak & Cañas (2008), Figure 16（NASA 火星探索知识模型主图）
- **层级与拓扑特征**：
  - **概念数量**：20 个核心概念，4 层清晰宽幅层级，顶层 `Exploring Mars` 统领三大支柱：`Mars Science Goals`（红框）、`Robotic Missions`（紫框）、`Human Missions`（蓝框），以及交叉主题 `Astrobiology / Life on Earth`（绿框）。
  - **典型跨支柱交叉连接**：`Robotic Missions` —`can serve as precursors to`→ `Human Missions`；`Robotic Missions` 与 `Human Missions` 共同 `require` `Technology Development`。
  - **嵌套子图图标**：每个概念下方的小图标指示其可点击下钻到对应子概念图。
- **对自动生成的工程启发**：
  - **极佳的现代视觉配色参考**：不同主分支用不同边框颜色编码，连接词统一柔和紫色，既清晰区分模块边界，又保持整体学术克制。
  - 证明了超大知识体系应通过**主图（20 概念左右）+ 子图下钻**来控制单图认知负荷。

---

### 6. 工程知识模型子图：NASA 载人探索（长跨度曲线交叉连接典范）
- **文件**：[`09_nasa_human_exploration_submap.png`](images/09_nasa_human_exploration_submap.png)
- **来源**：Novak & Cañas (2008), Figure 17（NASA 载人探索子图，承接图 `07` 中的 `Human Missions` 节点）
- **层级与拓扑特征**：
  - **多维引导标签**：在顶层分叉附近用 `WHY?`、`WHEN?`、`HOW?` 三个维度辅助定位三大子树。
  - **长距离底部回绕交叉连接**：右下底部的 `Mars Surface Stay time of 500 days` 通过一条平滑的大弧线绕过底部直连左上方的 `Science Goals`（连接词：`allows achievement of`），完美避开中间密集区域！
- **对自动生成的工程启发**：
  - 展示了**跨分支长距离反馈弧线（curved back-edge routing）**的重要性：布局渲染器在处理从底层指向高层/对侧分支的交叉连接时，应采用外绕平滑贝塞尔曲线，避免直线穿刺中间所有节点。

---

## 二、软件生态正例：CmapTools 多图联动与多媒体资源挂载

### 7. 生物分类概念图：鸟类（Birds）
- **文件**：[`03_birds_hierarchical_cmap.png`](images/03_birds_hierarchical_cmap.png)
- **来源**：Novak & Cañas (2008), Figure 7（高中生构建的 CmapTools 实景截图）
- **特征与启发**：顶层 `Birds` 向下分化出 `have`（`Two Feet`, `Hollow Bones`, `Beaks`, `Two Wings`）、`lay`（`Eggs`）、`require`（`Food`）、`reproduce`（`Sexually`）、`are`（`Endotherms` → `Warm-Blooded Animals`），且下方多个分支汇聚到 `Light body weights` → `Fly`。展示了概念图作为“知识门户”挂载图片、网页与视频资源的形态。

### 8. 嵌套子图联动：能量转化与光合作用（Energy Transformations & Photosynthesis）
- **文件**：[`05_energy_transformations_submap.png`](images/05_energy_transformations_submap.png)
- **来源**：Novak & Cañas (2008), Figure 12（IHMC 官方）
- **特征与启发**：展示右上 `Energy types and transformations` 主图如何通过 `Photosynthesis` 节点展开左下角的 `Photosynthesis` 独立层级子图（`Photosynthesis` —`uses`→ `light energy / water / carbon dioxide molecules` → 逐层反应分解为 `oxygen ions` / `hydrogen ions`）。验证了**“概念点击展开子概念图”**的多粒度知识组织架构。

---

## 三、边界对照例：反例与非层级变体（用于校验器与防退化）

### 9. 典型反例：线性“链状图 / 绳状图”（String Map — 必须避免！）
- **文件**：[`08_anti_example_string_map.png`](images/08_anti_example_string_map.png)
- **来源**：Novak & Cañas (2008), Figure 6（四年级学生参观造纸厂后画出的典型低质量“链状图”）
- **问题诊断**：
  1. **退化为 Kinchin 链状结构（Chain）**：`Paper → wood → trees → cut → logs → grow → mill → water → soft` 一路单线串到底，没有任何层级概括与分支结构（分叉度 = 1）。
  2. **概念与动词混淆**：把动词 `cut`、`grow` 和形容词 `soft` 错放进概念框。
  3. **命题逻辑断裂**：如 `trees made to cut`、`logs to grow`、`mill goes to water` 语义不通或违背常识。
  4. **无箭头导致方向歧义**：连线未画箭头，且左右折返使阅读顺序混乱。
- **工程用途**：可作为后续自动校验器（Validator）与 LLM Prompt 中最直观的**负面样例（Negative Example）**。

### 10. 布局变体对照：径向分簇概念图（NASA Aquarius 水与地球表面模式）
- **文件**：[`10_variant_radial_water_cmap.jpg`](images/10_variant_radial_water_cmap.jpg)
- **来源**：Wikimedia Commons（NASA Aquarius 任务教育概念图）
- **特征对比**：
  - **优点（值得借鉴）**：拥有清晰的连接词命题、规范的 `e.g.` 具体实例、以及非常醒目的**虚线箭头交叉连接（dashed cross-links）**与四大功能分区背景色块。
  - **局限（与我们目标的区别）**：它采用的是**中心向左右放射的径向布局**（中心为 `Water & its patterns on Earth's surface`），而非严格的**诺瓦克自上而下层级结构（Top-down Hierarchy）**。
- **工程用途**：明确区分“带连接词的径向图”与“严格自上而下诺瓦克层级图”，提醒布局引擎必须强制使用 `Top-to-Bottom` 分层方向，但可以吸收其**虚线交叉连接**的优秀视觉设计。
