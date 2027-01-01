# 因果循环图（CLD）参考样例与反例图库解析（Examples Catalog）

本目录 `examples/images/` 共收录 **13 张经逐一视觉与数学极性验算**的参考图示（其中包含 **11 张标准因果循环图正例** [含 10 张新增国际权威网络开源标准图 + 1 张中文 Vensim 学术 5 环图]、**1 张概念速查卡**与 **1 张高价值易混反例**），用于全面校准 MindGraph 因果循环图的**符号体系（`R/B`、`+/-`、雪球/天平三套标准）**、**多回路几何布局基准**、**跨学科教学范本**与**边界防退化校验**。

### 图库总览速查表

| 编号 | 文件名 | 类别 | 领域 / 基模 | 回路数 | 符号风格 | 来源与许可 |
| :---: | :--- | :--- | :--- | :---: | :--- | :--- |
| 01 | [`01_cld_summary_card.png`](images/01_cld_summary_card.png) | 速查卡 | 核心要素与五步法 | — | `R / B` + `||` | 教学速查整理 |
| 02 | [`02_vensim_green_cert_power_market_cld.jpg`](images/02_vensim_green_cert_power_market_cld.jpg) | 学术正例（中文） | 绿证与电力市场 | 5（5B） | 学术圆弧 `+ / -`（Vensim 无框） | 中文系统动力学论文 |
| 03 | [`03_counterexample_tca_biochemical_cycle.jpg`](images/03_counterexample_tca_biochemical_cycle.jpg) | 易混反例 | 三羧酸循环（生化物质流） | 非 CLD | 无极性物质流 | 生化教材反例对照 |
| 04 | [`04_bass_product_adoption_cld.png`](images/04_bass_product_adoption_cld.png) | 标准入门正例 | Bass 产品采纳模型 | 2（1R 1B） | 现代圆弧 `R / B` | Wikimedia Commons（CC BY-SA 3.0） |
| 05 | [`05_population_dynamics_four_loop_cld.png`](images/05_population_dynamics_four_loop_cld.png) | 经典教科书正例 | 人口-资源-预期寿命动力学 | 4（2R 2B） | 现代圆弧 `R / B` + 双 `||` 延迟 | Praxis Framework |
| 06 | [`06_archetype_limits_to_growth_cld.png`](images/06_archetype_limits_to_growth_cld.png) | 系统基模正例 | 成长上限（Limits to Growth） | 2（1R 1B） | Senge 雪球 / 天平图标 | Wikimedia Commons（CC BY-SA 3.0） |
| 07 | [`07_archetype_shifting_the_burden_cld.png`](images/07_archetype_shifting_the_burden_cld.png) | 系统基模正例 | 舍本逐末（Shifting the Burden） | 3（1R 2B） | Senge 雪球 / 天平 + `delay \|\|` | Wikimedia Commons（CC BY-SA 3.0） |
| 08 | [`08_archetype_tragedy_of_the_commons_cld.png`](images/08_archetype_tragedy_of_the_commons_cld.png) | 系统基模正例 | 公地悲剧（Tragedy of the Commons） | 4（2R 2B） | Senge 雪球 / 天平 + `delay \|\|` | Wikimedia Commons（CC BY-SA 3.0） |
| 09 | [`09_archetype_accidental_adversaries_cld.jpg`](images/09_archetype_accidental_adversaries_cld.jpg) | 系统基模正例 | 意外的敌人（Accidental Adversaries） | 4（2R 2B） | 蓝 `+` / 红 `-` 双色极性 + `R/B` | Wikimedia Commons（CC BY 3.0） |
| 10 | [`10_earth_climate_temperature_feedback_cld.png`](images/10_earth_climate_temperature_feedback_cld.png) | 跨学科多环正例 | 地球气候与深海热交换 | 3（3B） | 学术圆弧 `-` + 外生部门盒 | PLOS ONE 2021（CC BY 4.0） |
| 11 | [`11_hydrologic_cycle_feedback_cld.png`](images/11_hydrologic_cycle_feedback_cld.png) | 跨学科多环正例 | 地球水循环反馈系统（正反照应） | 7（4R 3B） | 学术编号圆弧 `1(+)–7(-)` | PLOS ONE 2021（CC BY 4.0） |
| 12 | [`12_capital_investment_economy_cld.png`](images/12_capital_investment_economy_cld.png) | 跨学科多环正例 | 宏观经济资本投资与折旧 | 6（3R 3B） | 学术编号圆弧 `1(-)–6(-)` | PLOS ONE 2021（CC BY 4.0） |
| 13 | [`13_urban_healthy_food_access_cld.png`](images/13_urban_healthy_food_access_cld.png) | 高阶彩色多环正例 | 城市低收入社区健康饮食系统 | 7（5R 2B） | 4 色主题 + 图例 + `\|\|` + 影子变量 | PLOS ONE 2019（CC BY 4.0） |

---

## 一、入门速查与核心规范校验

### 1. 因果循环图（CLD）核心要素与五步绘制速查卡
- **文件**：[`01_cld_summary_card.png`](images/01_cld_summary_card.png)
- **内容概览**：总结了 CLD 的四大核心要素（变量、因果链、`+`/`-` 极性符号、`R`/`B` 回路标识）、两类回路（增强回路偶负、调节回路奇负）、时间延迟双斜杠 `||` 以及 5 步绘制法（找问题 → 找原因 → 找后果 → 找回路 → 定回路类型）。
- **与调研体系一致性评估**：**约 95% 高度一致**，但在工程落地时必须补充两条严谨修正：
  1. **连线几何不应写死为“直线”**：卡片中写作“带箭头直线”，但在真实复杂 CLD（见样例 2）中几乎统一采用**外凸光滑圆弧曲线**，以呈现清晰环状感并避免双向互连边重合。
  2. **变量“有明确方向”的严谨解读**：是指变量必须具有**可衡量高低的连续尺度**（如库存量、客户满意度），但**节点文字本身必须保持中性无方向词**（严禁写成“库存增加”“满意度下降”），否则会导致与连线极性 `+`/`-` 双重否定。
  3. **绘制顺序补充**：卡片中给出的“加班↑ → 疲劳↑ → 效率↓ → 未完成↑ → 加班↑”案例有 **2 个负号（`疲劳 →(-) 效率` 与 `效率 →(-) 未完成`）**，偶数个负号构成恶性增强回路 `R`；而“库存低于目标 → 增加订货 → 库存回升”实际上已隐含了 Daniel H. Kim 强调的**“期望目标 vs. 实际水平 → 差距”**结构。

---

## 二、专业学术正例：Vensim 多回路真实范本（核心视觉与布局标杆）

### 2. 绿证与电力市场五回路因果循环图（Vensim 学术标准风格）
- **文件**：[`02_vensim_green_cert_power_market_cld.jpg`](images/02_vensim_green_cert_power_market_cld.jpg)
- **内容与拓扑解剖**：展示电力市场与绿色电力证书交易联动机制，共包含 **14 个中性可量化变量**、**5 个相互耦合的调节回路（均为奇数负号）**，全部共享核心枢纽变量（`电力价格`、`电力供给`、`可再生能源发电量`、`可再生能源发电厂商利润空间`、`绿证超额需求`）：
  1. **最右侧火电供给调节环（B1，顺时针）**：`电力价格` —(`+`)→ `火电厂商利润空间` —(`+`)→ `火电厂商装机建设` —(`+`)→ `火力发电量` —(`+`)→ `电力供给` —(`-`)→ `电力价格`（1 个 `-` → 调节环）
  2. **中上方电力需求-价格 2-节点直连环（B2，逆时针）**：`电力价格` —(`-`)→ `电力需求` —(`+`)→ `电力价格`（1 个 `-` → 调节环，两条弧线**左右对称外凸**，零重叠！）
  3. **中下方绿电供给调节环（B3，逆时针）**：`电力价格` —(`+`)→ `可再生能源发电厂商利润空间` —(`+`)→ `可再生能源装机建设` —(`+`)→ `可再生能源发电量` —(`+`)→ `电力供给` —(`-`)→ `电力价格`（1 个 `-` → 调节环）
  4. **中左侧绿证供给调节环（B4，顺时针）**：`绿证超额需求` —(`+`)→ `绿证价格` —(`+`)→ `可再生能源发电厂商利润空间` —(`+`)→ `可再生能源装机建设` —(`+`)→ `可再生能源发电量` —(`+`)→ `绿电厂商绿证持有量` —(`+`)→ `绿证预计销售量` —(`-`)→ `绿证超额需求`（1 个 `-` → 调节环）
  5. **最左侧绿证需求调节环（B5，顺时针）**：`绿证超额需求` → `绿证价格` → … → `绿电厂商绿证持有量` —(`+`)→ `需求方绿证持有量` —(`-`)→ `绿证预计购买量` —(`+`)→ `绿证超额需求`（1 个 `-` → 调节环）
- **与调研体系一致性评估**：**100% 标准教科书级因果循环图！** 全部变量中性（无“增加/下降”字样）、全圆弧外凸、极性 `+`/`-` 全部紧贴箭头头部外侧、2-节点闭环对称弯曲。
- **提炼出的 3 项关键开发参考**：
  1. **回路中心徽标的学术变体（`+ / -` vs. `R / B`）**：本图未在环心写 `B`，而是采用 Vensim 中文论文极常用的 **3/4 顺/逆时针圆弧箭头内嵌粗体 `-`（或 `+`）** 记法！MindGraph 应在样式设置中支持一键切换 **`R / B` 模式**、**`+ / -` 学术模式** 与 **雪球/天平启蒙图标模式**（Peter Senge 经典教学符号）。
  2. **节点样式双预设（Vensim 无框学术极简 vs. Kumu 圆角教学卡片）**：本图采用极度清爽的**无边框纯文本节点**，信息密度高、论文导出感极强；MindGraph 可默认使用 Kumu 风格圆角卡片（适配中小学课堂），同时提供一键切换「学术无框（Vensim 风格）」供高校/论文导出！
  3. **5-回路密集耦合的视觉基准**：可将此图的 14 节点 5 环结构作为 M2 布局引擎的高阶基准测试用例（检验多环共享长链主干时的零边交叉与环心防重叠能力）。

---

## 三、关键反例与跨图示边界警示（避免误把“物质循环图”当“因果循环图”！）

### 3. 反例对照：三羧酸循环（TCA / 柠檬酸循环）生化物质代谢图
- **文件**：[`03_counterexample_tca_biochemical_cycle.jpg`](images/03_counterexample_tca_biochemical_cycle.jpg)
- **内容解剖**：展示细胞有氧呼吸中的经典生化反应途径（`草酰乙酸 → 柠檬酸 → 异柠檬酸 → α-酮戊二酸 → 琥珀酸单酰辅酶A → 琥珀酸 → 延胡索酸 → 苹果酸 → 草酰乙酸`），伴随丙酮酸/脂肪酸/多种氨基酸花括号支流汇入、葡萄糖/血红素/胆固醇等支流流出，以及外侧两个 `蛋白质 ⇄ 氨基酸（分解 / 合成）` 可逆反应小环。
- **与因果循环图的一致性结论**：**❌ 不是系统动力学意义上的因果循环图（CLD）！而是「物质转化循环图 / 生化代谢途径图（Material / Biochemical Cycle）」**。
  - **五大本质区别**：
    1. **节点不是“可增可减的状态变量”**，而是具体的化学物质分子名称（`柠檬酸`、`苹果酸`）；
    2. **箭头不是“因果增减影响”**，而是**化学物质转化/反应流向**（A 经酶促反应变成 B），外侧甚至出现双反向可逆反应箭头（`⇄`）；
    3. **完全没有因果极性（`+`/`-`）与时间延迟（`||`）**，也不存在负号奇偶法则决定的 **增强回路（R）/ 调节回路（B）**；
    4. **外侧标注的是过程动词（`分解`、`合成`）**，属于流程/反应标注而非因果极性；
    5. **同类常见教学误区**：自然界的水循环（蒸发→凝结→降水→径流）、碳循环、岩石圈循环、三羧酸循环都属于**物质/形态循环图**；只有当它们被改写为**“变量浓度/速率之间的反馈调节关系”**（例如：ATP 浓度 —(`-`)→ 异柠檬酸脱氢酶活性 —(`+`)→ 三羧酸循环速率 —(`+`)→ ATP 浓度，构成一个负反馈调节环 `B`！）时，才真正成为**因果循环图（CLD）**！
- **对开发的双重借鉴价值**：
  1. **反例规则沉淀（防 AI 与学生跑偏）**：必须在 Prompt 约束与自动评分规则（`02` / `03`）中明确警示“不要把水循环、碳循环、三羧酸循环这类物质转化流程画成无极性假 CLD”，并示范如何将“三羧酸循环”升维改写为“ATP 负反馈调节细胞呼吸速率的真 CLD”（亦可见下文 **图 11《水循环因果循环图》**，直接示范物质水循环如何严谨改写为 7 回路真 CLD）。
  2. **构图美学借鉴（布局器参考）**：尽管语义非 CLD，该图的**“高圆度主循环环 + 径向切线平滑汇入/流出的外生支流 + 侧翼独立 2-节点微循环”**构图极具秩序感与出版级视觉平衡，可直接启发 M2 布局引擎处理**多外生输入/输出支流（Exogenous Inflows/Outflows）**的切向接入算法！

---

## 四、国际标准入门与经典教科书正例（现代 `R / B` 圆形箭头规范）

### 4. Bass 产品采纳双环模型（最经典的 8 字形 `R + B` 入门标杆）
- **文件**：[`04_bass_product_adoption_cld.png`](images/04_bass_product_adoption_cld.png)（1920×873，矢量高清渲染）
- **来源**：Wikimedia Commons `File:Adoption CLD.svg`（Wikipedia *Causal loop diagram* 词条主图，CC BY-SA 3.0）
- **变量与回路数学验算（3 变量、2 回路）**：
  - **左侧调节环 `B`（Market saturation，逆时针）**：`Adoption rate` —(`-`)→ `Potential adopters` —(`+`)→ `Adoption rate`（含 1 个 `-` → 调节环 `B` ✓）
  - **右侧增强环 `R`（Word of mouth，顺时针）**：`Adoption rate` —(`+`)→ `Adopters` —(`+`)→ `Adoption rate`（含 0 个 `-` → 增强环 `R` ✓）
- **工程与教学参考**：
  - **对称“8 字形”极简范本**：中心枢纽变量 `Adoption rate` 被左右两环共享，四条边完全对称外凸，零边交叉、环标居中且附带可读回路命名（`Market saturation` / `Word of mouth`）。
  - 非常适合作为 MindGraph 的 **2-回路基础回归测试样例（Golden Test Case）** 与新手引导示例。

---

### 5. 人口动力学四回路经典模型（带双时间延迟 `||`）
- **文件**：[`05_population_dynamics_four_loop_cld.png`](images/05_population_dynamics_four_loop_cld.png)（471×297）
- **来源**：Praxis Framework — *Causal Loops*（`https://www.praxisframework.org/images/causal-loops-8.png`，经典 Meadows / Sterman 人口增长与资源约束教学模型）
- **变量与回路数学验算（7 变量、4 回路、2 处延迟）**：
  - **左上增强环 `R`**：`Population` —(`+`, `||`)→ `Births` —(`+`)→ `Population`（0 个 `-` → `R` ✓）
  - **右上调节环 `B`**：`Population` —(`+`, `||`)→ `Deaths` —(`-`)→ `Population`（1 个 `-` → `B` ✓）
  - **左下增强环 `R`**：`Population` —(`-`)→ `Resources per person` —(`+`)→ `Life expectancy` —(`-`)→ `Desired family size` —(`+`)→ `Births per person` —(`+`)→ `Births` —(`+`)→ `Population`（2 个 `-` → 偶数负号构成增强环 `R` ✓）
  - **右下调节环 `B`**：`Population` —(`-`)→ `Resources per person` —(`+`)→ `Life expectancy` —(`-`)→ `Deaths` —(`-`)→ `Population`（3 个 `-` → 奇数负号构成调节环 `B` ✓）
- **工程与教学参考**：
  - **负号奇偶法则绝佳教学案例**：下方两环分别含 **2 个负号（`R`）** 与 **3 个负号（`B`）**，比单纯全正或单负环更能检验后端 Johnson 环路算法与极性校验器的准确性。
  - 顶部两条出边清晰标注**双竖线时间延迟 `||`**，视觉风格干净克制，非常适合 K-12 地理/生物与系统思维入门课堂。

---

## 五、经典系统基模标准正例（Peter Senge 雪球/天平图标与双色极性编码）

### 6. 系统基模：成长上限（Limits to Growth）
- **文件**：[`06_archetype_limits_to_growth_cld.png`](images/06_archetype_limits_to_growth_cld.png)（648×281）
- **来源**：Wikimedia Commons `File:Limits to growth.PNG`（Wikipedia *System archetype*，Vensim 导出，CC BY-SA 3.0）
- **变量与回路数学验算（4 变量 [含 1 外生变量]、2 回路）**：
  - **左侧增强环（雪球图标 `R`）**：`growing action` —(`+`)→ `condition` —(`+`)→ `growing action`（0 个 `-` → `R` ✓）
  - **右侧调节环（天平图标 `B`）**：`condition` —(`+`)→ `slowing action` —(`-`)→ `condition`（1 个 `-` → `B` ✓）
  - **外生约束支流**：`limiting condition` —(`-`)→ `slowing action`
- **工程与教学参考**：直接展示 Peter Senge《第五项修炼》原典的**滚雪球（增强）+ 天平（调节）**象形环标，为 MindGraph 启蒙教学符号预设提供像素级样式参照。

---

### 7. 系统基模：舍本逐末（Shifting the Burden）
- **文件**：[`07_archetype_shifting_the_burden_cld.png`](images/07_archetype_shifting_the_burden_cld.png)（381×303）
- **来源**：Wikimedia Commons `File:Shifting the burden.PNG`（Wikipedia *System archetype*，Vensim 导出，CC BY-SA 3.0）
- **变量与回路数学验算（4 变量、3 回路、1 处延迟）**：
  - **左上调节环（天平 `B1` — 症状解）**：`problem symptom` —(`+`)→ `symptomatic "solution"` —(`-`)→ `problem symptom`（1 个 `-` → `B` ✓）
  - **左下调节环（天平 `B2` — 含延迟根本解）**：`problem symptom` —(`+`, `delay ||`)→ `fundamental solution` —(`-`)→ `problem symptom`（1 个 `-` → `B` ✓）
  - **右侧外环增强（雪球 `R` — 副作用与能力退化）**：`symptomatic "solution"` —(`+`)→ `side effect` —(`-`)→ `fundamental solution` —(`-`)→ `problem symptom` —(`+`)→ `symptomatic "solution"`（2 个 `-` → `R` ✓）
- **工程与教学参考**：演示**“纵向双调节 8 字环 + 右侧外包络增强大弧”**的非对称基模布局，是检验 M2 布局引擎对 3-回路共享枢纽节点（`problem symptom`）与外包络边弧度控制的标准模板。

---

### 8. 系统基模：公地悲剧（Tragedy of the Commons）
- **文件**：[`08_archetype_tragedy_of_the_commons_cld.png`](images/08_archetype_tragedy_of_the_commons_cld.png)（435×330）
- **来源**：Wikimedia Commons `File:Tragedy of the commons.PNG`（Wikipedia *System archetype*，Vensim 导出，CC BY-SA 3.0）
- **变量与回路数学验算（7 变量 [含 1 外生限制]、4 回路、1 处共享瓶颈延迟）**：
  - **左上增强环（雪球 `R1`）**：`individual A's activity` —(`+`)→ `net gains for A` —(`+`)→ `individual A's activity`（0 个 `-` → `R` ✓）
  - **左下增强环（雪球 `R2`）**：`individual B's activity` —(`+`)→ `net gains for B` —(`+`)→ `individual B's activity`（0 个 `-` → `R` ✓）
  - **右上调节环（天平 `B1`）**：`individual A's activity` —(`+`)→ `total activity` —(`-`, `delay ||`)→ `gain per individual activity` —(`+`)→ `net gains for A` —(`+`)→ `individual A's activity`（1 个 `-` → `B` ✓）
  - **右下调节环（天平 `B2`）**：`individual B's activity` —(`+`)→ `total activity` —(`-`, `delay ||`)→ `gain per individual activity` —(`+`)→ `net gains for B` —(`+`)→ `individual B's activity`（1 个 `-` → `B` ✓）
  - **外生支流**：`resource limit` —(`+`)→ `gain per individual activity`
- **工程与教学参考**：展现**上下镜像对称多主体耦合结构**，中轴横边 `total activity —(-, delay ||)→ gain per individual activity` 被两个大调节环共享，极适合作为 MindGraph 系统基模模板库内置预设之一。

---

### 9. 系统基模：意外的敌人（Accidental Adversaries，双色极性编码标杆）
- **文件**：[`09_archetype_accidental_adversaries_cld.jpg`](images/09_archetype_accidental_adversaries_cld.jpg)（882×823）
- **来源**：Wikimedia Commons `File:Accidental Adversaries Causal Loop.jpg`（CC BY 3.0）
- **变量与回路数学验算（8 变量、4 回路）**：
  - **最外层合作增强环 `R1`（蓝色）**：`A's success` —(`+`)→ `A's actions in B's favour` —(`+`)→ `B's success` —(`+`)→ `B's actions in A's favour` —(`+`)→ `A's success`（0 个 `-` → `R1` ✓）
  - **左侧自纠调节环 `B1`（红色）**：`A's success` —(`-`)→ `A's actions to improve A's success` —(`+`)→ `A's success`（1 个 `-` → `B1` ✓）
  - **右侧自纠调节环 `B2`（红色）**：`B's success` —(`-`)→ `B's actions to improve B's success` —(`+`)→ `B's success`（1 个 `-` → `B2` ✓）
  - **内层恶性对抗增强环 `R2`（蓝色）**：`A's success` —(`-`)→ `A's actions to improve A's success` —(`+`)→ `A's unintended obstruction of B's success` —(`-`)→ `B's success` —(`-`)→ `B's actions to improve B's success` —(`+`)→ `B's unintended obstruction of A's success` —(`-`)→ `A's success`（含 **4 个 `-`** → 偶数负号构成恶性增强环 `R2` ✓）
- **工程与教学参考**：
  - **视觉配色王牌**：全图采用**蓝色 = 正向极性（`+`）与增强环（`R`）、红色 = 反向极性（`-`）与调节环（`B`）**的双色语义编码，在零边框纯文本节点下仍具备极高可读性，可直接指导 MindGraph 画布的极性着色方案！
  - **内外同心嵌套布局**：外环 `R1` 完整包裹内层 `B1`、`R2`、`B2`，零边交叉，是布局引擎处理嵌套同心环的绝佳基准。

---

## 六、跨学科发表级多回路学术正例（PLOS ONE 开放获取期刊，CC BY 4.0）

### 10. 地球气候与深海热交换三回路 CLD（物理 / 地球科学标杆）
- **文件**：[`10_earth_climate_temperature_feedback_cld.png`](images/10_earth_climate_temperature_feedback_cld.png)（2220×1973，出版级高清）
- **来源**：Breach, P. A., & Simonovic, S. P. (2021). *ANEMI3: An updated tool for global change analysis*. **PLOS ONE**, 16(5), e0251489, Figure 3（DOI: `10.1371/journal.pone.0251489`，CC BY 4.0）
- **变量与回路数学验算（7 核心变量 + 1 跨部门外生接口盒、3 调节回路）**：
  - **上部辐射冷却调节环（`-`）**：`Atmosphere and Upper Ocean Temperature` —(`+`)→ `Feedback Cooling` —(`-`)→ `Change in Atmosphere and Upper Ocean Temperature` —(`+`)→ `Atmosphere and Upper Ocean Temperature`（1 个 `-` → 调节环 `-` ✓）
  - **中部表层热传递调节环（`-`）**：`Atmosphere and Upper Ocean Temperature` —(`+`)→ `Temperature Difference` —(`+`)→ `Heat Transfer` —(`-`)→ `Change in Atmosphere and Upper Ocean Temperature` —(`+`)→ `Atmosphere and Upper Ocean Temperature`（1 个 `-` → 调节环 `-` ✓）
  - **下部深海升温调节环（`-`）**：`Temperature Difference` —(`+`)→ `Heat Transfer` —(`+`)→ `Change in Deep Ocean Temperature` —(`+`)→ `Deep Ocean Temperature` —(`-`)→ `Temperature Difference`（1 个 `-` → 调节环 `-` ✓）
  - **外生跨子系统接口**：蓝色方框 `Carbon Cycle: Radiative Forcing` —(`+`)→ `Change in Atmosphere and Upper Ocean Temperature`
- **工程与教学参考**：清晰示范**跨子系统外生输入盒（Sector Interface Box）**的视觉表达（主模型无框文字 + 外部子系统彩色线框区分边界），且全部 3 个物理热力学负反馈环构图极度利落，适合作为高中物理/地理与高校气候建模标杆。

---

### 11. 地球水循环七回路因果循环图（与反例图 03 正反照应！）
- **文件**：[`11_hydrologic_cycle_feedback_cld.png`](images/11_hydrologic_cycle_feedback_cld.png)（2220×1809，出版级高清）
- **来源**：Breach, P. A., & Simonovic, S. P. (2021). *ANEMI3: An updated tool for global change analysis*. **PLOS ONE**, 16(5), e0251489, Figure 8（DOI: `10.1371/journal.pone.0251489`，CC BY 4.0）
- **变量与回路数学验算（11 核心水文变量 + 2 跨部门接口盒、7 个编号回路）**：
  - **Loop 1（`+`）**：`Ocean` —(`+`)→ `Evaporation` —(`+`)→ `Marine Atmosphere` —(`+`)→ `Rainfall over Ocean` —(`+`)→ `Ocean`（0 个 `-` → `+` ✓）
  - **Loop 2（`+`）**：`Ocean` —(`+`)→ `Evaporation` —(`+`)→ `Marine Atmosphere` —(`+`)→ `Terrestrial Atmosphere` —(`+`)→ `Rainfall over Land` —(`+`)→ `Surface Water` —(`+`)→ `Groundwater / Streamflow` —(`+`)→ `Ocean`（0 个 `-` → `+` ✓）
  - **Loop 3（`+`）**：`Terrestrial Atmosphere` —(`+`)→ `Rainfall over Land` —(`+`)→ `Surface Water` —(`+`)→ `Evapotranspiration` —(`+`)→ `Terrestrial Atmosphere`（0 个 `-` → `+` ✓）
  - **Loop 4（`+`）**：`Ocean` —(`+`)→ `Evaporation` —(`+`)→ `Marine Atmosphere` —(`+`)→ `Terrestrial Atmosphere` —(`+`)→ `Snowfall` —(`+`)→ `Ice` —(`+`)→ `Melting` —(`+`)→ `Ocean`（0 个 `-` → `+` ✓）
  - **Loop 5（`-`）**：`Ocean` —(`+`)→ `Evaporation` —(`-`)→ `Ocean`（1 个 `-` → `-` ✓，蒸发消耗海洋存量！）
  - **Loop 6（`-`）**：`Surface Water` —(`+`)→ `Evapotranspiration` —(`-`)→ `Surface Water`（1 个 `-` → `-` ✓，蒸散发消耗地表水存量！）
  - **Loop 7（`-`）**：`Marine Atmosphere` —(`+`)→ `Terrestrial Atmosphere` —(`-`)→ `Marine Atmosphere`（1 个 `-` → `-` ✓）
  - **外生干预盒**：红色 `Climate: Temperature Feedback` 与蓝色 `Water Demand / Supply: Human Consumption and Withdrawal`
- **工程与教学参考**：**极具教学里程碑意义！** 图 03 反例警示了不能把普通“水循环/三羧酸循环”画成无极性物质流图；而本图 11 完美示范了**如何通过引入存量消耗负反馈边（如 `Evaporation —(-)→ Ocean`、`Evapotranspiration —(-)→ Surface Water`）与全边极性编号，把自然界水循环升维成 100% 严谨的 7 回路因果循环图！**

---

### 12. 宏观经济资本投资与折旧六回路 CLD（经济学多环标杆）
- **文件**：[`12_capital_investment_economy_cld.png`](images/12_capital_investment_economy_cld.png)（2220×2166，出版级高清）
- **来源**：Breach, P. A., & Simonovic, S. P. (2021). *ANEMI3: An updated tool for global change analysis*. **PLOS ONE**, 16(5), e0251489, Figure 9（DOI: `10.1371/journal.pone.0251489`，CC BY 4.0）
- **变量与回路数学验算（14 变量 + 2 外生资源接口盒、6 个编号回路）**：
  - **Loop 1（`-` — 边际报酬递减调节）**：`Capital` —(`-`)→ `Marginal Output per Capital` —(`+`)→ `Marginal Product of Capital` —(`+`)→ `Perceived Relative Return to Capital` —(`+`)→ `Effect of Return` —(`+`)→ `Desired Capital` —(`+`)→ `Capital Correction` —(`+`)→ `Desired Capital Order Rate` —(`+`)→ `Desired Investment` —(`+`)→ `Capital`（1 个 `-` → `-` ✓）
  - **Loop 2（`+` — 期望资本规模增强）**：`Capital` —(`+`)→ `Desired Capital` —(`+`)→ `Capital Correction` —(`+`)→ `Desired Capital Order Rate` —(`+`)→ `Desired Investment` —(`+`)→ `Capital`（0 个 `-` → `+` ✓）
  - **Loop 3（`-` — 资本缺口修正调节）**：`Capital` —(`-`)→ `Capital Correction` —(`+`)→ `Desired Capital Order Rate` —(`+`)→ `Desired Investment` —(`+`)→ `Capital`（1 个 `-` → `-` ✓）
  - **Loop 4（`+` — 增长预期投资增强）**：`Capital` —(`+`)→ `Desired Capital Growth` —(`+`)→ `Desired Capital Order Rate` —(`+`)→ `Desired Investment` —(`+`)→ `Capital`（0 个 `-` → `+` ✓）
  - **Loop 5（`+` — 折旧重置订购增强）**：`Capital` —(`+`)→ `Capital Discard Rate` —(`+`)→ `Desired Capital Order Rate` —(`+`)→ `Desired Investment` —(`+`)→ `Capital`（0 个 `-` → `+` ✓）
  - **Loop 6（`-` — 资本折旧损耗调节）**：`Capital` —(`+`)→ `Capital Discard Rate` —(`-`)→ `Capital`（1 个 `-` → `-` ✓）
- **工程与教学参考**：全部 6 个回路共享同一高中心度枢纽节点 **`Capital`**，形成极规整的**“单核心多瓣花瓣状（Multi-Petal Hub-Centric）”**零交叉拓扑！这是检验 M2 布局引擎处理**单枢纽高入度/高出度多环辐射布局**的黄金基准测试案例。

---

### 13. 城市低收入社区健康饮食系统七回路彩色 CLD（高阶可视化与影子变量典范）
- **文件**：[`13_urban_healthy_food_access_cld.png`](images/13_urban_healthy_food_access_cld.png)（2100×1579，出版级高清）
- **来源**：Mui, Y., Ballard, E., Lopatin, E., Thornton, R. L. J., Pollack Porter, K. M., & Gittelsohn, J. (2019). *A community-based system dynamics approach suggests solutions for improving healthy food access in a low-income urban environment*. **PLOS ONE**, 14(5), e0216985, Figure 1（DOI: `10.1371/journal.pone.0216985`，CC BY 4.0）
- **变量与回路数学验算（18 变量 + 1 影子变量、7 个具名回路）**：
  - **`B`（Health motivation）**：`Perceived value of unhealthy food over healthy food` —(`+`)→ `Purchasing of unhealthy food` —(`-`, 延迟)→ `State of health` —(`-`)→ `Desire to improve health status` —(`-`)→ `Perceived value of unhealthy food over healthy food`（3 个 `-` → 调节环 `B` ✓）
  - **`B`（Time trade-off）**：`Perceived value of unhealthy food over healthy food` —(`-`)→ `Purchasing of healthy food` —(`-`)→ `Available time` —(`-`)→ `Perceived value of unhealthy food over healthy food`（3 个 `-` → 调节环 `B` ✓）
  - **`R`（"Chicken box stores"）**：`<Purchasing of unhealthy food>`（影子变量）—(`+`)→ `Riskiness of stocking new & healthy food` —(`+`)→ `Stores stocking unhealthy food` —(`+`)→ `Availability of unhealthy food` —(`+`)→ `Purchasing of unhealthy food`（0 个 `-` → 增强环 `R` ✓）
  - **`R`（"Risky" healthy food）**：`Purchasing of healthy food` —(`-`)→ `Riskiness of stocking new & healthy food` —(`-`)→ `Stores stocking healthy food` —(`+`)→ `Availability of healthy food` —(`+`)→ `Purchasing of healthy food`（2 个 `-` → 增强环 `R` ✓）
  - **`R`（Food business development）**：`"Income in the community"` —(`+`, 延迟)→ `New stores` —(`+`)→ `"Income in the community"`（0 个 `-` → 增强环 `R` ✓）
  - **`R`（Economic opportunity）**：`Employment` —(`+`)→ `Income` —(`-`)→ `Crime` —(`+`)→ `Incarceration` —(`-`)→ `Employment`（2 个 `-` → 增强环 `R` ✓）
  - **`R`（Social support）**：`Crime` —(`+`)→ `Incarceration` —(`-`)→ `Mentors & stable family structure` —(`-`)→ `Crime`（2 个 `-` → 增强环 `R` ✓）
- **对 MindGraph 高阶研发的 4 项核心启发**：
  1. **多主题配色 + 右下角 Themes 图例 + 左下角 Legend 图例**：用橙/绿/紫/品红四色区分四大社会子系统，视觉层次清晰而不凌乱，完美契合 MindGraph 复杂社会议题的多模块展示需求。
  2. **Vensim 影子变量（Shadow Variable）降交叉技巧**：图中用灰色尖括号 **`<Purchasing of unhealthy food>`** 复制远端节点，一举消除横穿全图的长跨度交叉边！当 MindGraph 面对 15+ 节点复杂 CLD 时，可引入可选影子变量机制显著降低边交叉数。
  3. **具名斜体回路副标题**：每个 `R` / `B` 圆环图标下方均配简短斜体回路故事名（如 *Health motivation*、*Time trade-off*），大幅提升读者对复杂系统故事线的理解速度。
  4. **高复杂度综合压测标杆**：包含 18 节点、7 回路（含 3-负号调节环与 2-负号增强环）、多处时间延迟与影子变量，可作为 MindGraph 布局器与自动评分器的最高难度端到端压测样例。
