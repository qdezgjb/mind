# 中小学核心重难点因果循环图（CLD）连续 50 次生成排版评测、问题汇总与重构方案

> **测试范围**：覆盖小学、初中、高中共 10 个学科板块（小学科学、初中生物、高中生物、初中物理、高中物理、化学、地理、历史、道法/政治、学习与心理），连续执行 **50 次真实 AI 生成**（`CausalLoopDiagramAgent`, `model="qwen"`），并通过本地无头 Chrome（`/export-render`）渲染出全部 **50 张高清成品图**，采集真实 DOM 节点盒与 SVG 贝塞尔弧线路径执行像素级几何审计。
>
> **原始数据与实证产物目录**：
> - 全部 50 张渲染成品图：[eval_50_runs/images/](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/)
> - 全部 50 份结构化 Spec 与校验日志：[eval_50_runs/specs/](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/specs/)
> - 逐题 DOM 几何审计明细：[eval_50_runs/audits/](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/audits/)
> - 全局量化聚合报告：[summary.json](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/summary.json)
>
> **约束声明**：本次测试与诊断为**纯只读评测**，**未对现有因果循环图排版与生成代码做任何修改**；以下问题汇总与修改方案可直接作为后续重构依据。

---

## 一、50 次实测全局量化总览

### 1.1 核心指标仪表盘

| 评估维度 | 核心指标 | 50 题实测结果 | 诊断结论 |
| :--- | :--- | :--- | :--- |
| **生成稳定性与规模** | 生成成功率 / 渲染成功率 / 校验通过率 | **50/50 (100%)** / **50/50 (100%)** / **50/50 (100%)** | 工程管线稳定，零报错、零超时 |
| | 平均单图耗时 / Critic 返修触发率 | **8.07 秒** / **0 / 50 (0%)** | 速度快，但 Critic 校验门限形同虚设 |
| | 平均变量数 / 因果边数 / 展示环数 / 延迟边数 | **9.80** / **13.70** / **3.46** / **3.04** | 边数与环数偏密（54% 为 4 环，最高 23 边 / 40 衍生环） |
| | 变量方向词污染（`polluted_var`） | **0 / 50 (0%)** | 变量中性命名纪律控制良好 |
| **综合排版达标率** | **零几何缺陷成品图**（无穿框/无撞标/无自交/无重叠） | **0 / 50 (0%)** | **全员带病**：每张图都存在至少 1 类以上排版缺陷 |
| **核心几何缺陷** | **顶部「动态问题」横幅严重左偏 & 缩窄** | **50 / 50 (100%)**（平均偏移 **-216.9px**） | **100% 普遍性缺陷**：实测宽度比后端少 275–459px |
| | **曲线连线交叉（Edge-Edge Crossing）** | **47 / 50 (94%)**，共 **183 处**（最高单图 **24 处**） | 高密度连线与无交叉优化导致局部乱线 |
| | **极性 `+`/`-` 圆标碰撞** | **46 / 50 (92%)**，共 **122 处**（压节点 79 + 压延迟 36 + 互撞 7） | 极性符号频繁直接盖在变量文字与延迟标签上 |
| | **曲线穿模无关变量盒（Edge-Node Piercing）** | **41 / 50 (82%)**，共 **123 处**（最高单图 **13 处**） | **最刺眼缺陷**：弧线直接横穿中间节点文字 |
| | **曲线劈穿 `R/B` 回路徽标（Edge-Badge Piercing）** | **40 / 50 (80%)**，共 **110 处**（最高单图 **7 处**） | 长弦边横切圆心，直接划穿中心徽标 |
| | **延迟 `||` 标签芯片碰撞** | **36 / 50 (72%)**，共 **54 处**（压节点 31 + 压徽标 21 + 互撞 2） | 延迟文字固定向上偏移，频繁遮挡上方节点/徽标 |
| | **反馈环多边形自相交扭结（Self-Intersecting Loop）** | **30 / 50 (60%)**，共 **41 个环** | 节点在平面上排错顺序，环路扭成“8 字/五角星结” |
| | **回路徽标压住变量框 / 漂出所属环外** | **9 / 50 (18%)** / **9 / 50 (18%, 共 12 处)** | 复杂耦合环下质心失真 |
| | **变量框与变量框直接重叠** | **0 / 50 (0%)** | 仅节点矩形排斥生效，其余元素均失守 |
| | **极端宽高比（`AR ≥ 2.2` 或 `≤ 0.55`）/ 低缩放（`<0.8x`）** | **7 / 50 (14%)**（0.50–2.83）/ **6 / 50 (12%)**（最低 0.656x） | 局部呈细长竖条或过扁布局 |
| **结构与标注质量** | **无语义占位环名（`调节反馈1`/`增强反馈3`）** | **34 / 50 (68%)**，共 **89 个环** | 超过三分之二图表出现机械编号环名 |
| | **环标极性与中文环名自相矛盾**（如 `B2 刷取-焦虑增强环`） | **7 / 50 (14%)**，共 **7 处** | 奇偶校验翻转极性后未同步修正名称，严重误导教学 |

### 1.2 按环路数量分层对比（揭示排版恶化的结构拐点）

| 展示环路数 | 题数占比 | 平均穿变量盒 | 平均穿环标 | 平均边交叉 | 平均极性碰撞 | 平均延迟碰撞 | 含自相交环题数 | 含机械环名题数 |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1 环** | 1 (2%) | 0.00 | 0.00 | 5.00 | 0.00 | 0.00 | 0 / 1 | 1 / 1 |
| **2 环** | 2 (4%) | **7.00** | 1.00 | 3.00 | 2.50 | 2.50 | **2 / 2** | 2 / 2 |
| **3 环** | 20 (40%) | 1.25 | 1.10 | 2.25 | 1.75 | 0.75 | 12 / 20 (60%) | 7 / 20 (35%) |
| **4 环** | **27 (54%)** | **3.11** | **3.19** | **4.70** | **3.04** | **1.26** | **16 / 27 (59%)** | **24 / 27 (89%)** |

> **关键发现**：
> 1. **边数密度是交叉爆炸的直接推手**：边数 `≥ 16` 的 9 题平均交叉高达 **8.8 处**、平均穿变量 **4.0 处**；边数 `≤ 12` 的 18 题平均交叉仅 **2.3 处**、穿变量 **1.3 处**。
> 2. **54% 的图被强行推入 4 环分支**，导致缺陷率较 3 环暴增 **2.1–2.9 倍**，机械占位环名飙升至 **89%**！

---

## 二、九大核心问题汇总与源码根因定位

---

### 问题 1（P0 · 100% 普遍性缺陷）：顶部「动态问题」横幅严重左偏且被压缩成 3–4 行窄块

- **现象与实证**：**50 / 50（100%）** 成品图中，蓝色「动态问题」标题块被强制压窄到约 `240–260px`、折成 3–4 行，视觉中心相对整图平均**偏左 `-216.9px`**（最小 `-135.4px`，最大 `-249.6px`）。且在交互编辑画布中，偏左的标题框直接与左上角 `反馈回路 (4)` 悬浮栏发生重叠遮挡。
- **典型图文实证**：全部 50 张图均可见，例如 [#28 合成氨化学平衡](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/28_chem_le_chatelier_equilibrium.png)、[#02 地下水超采](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/02_sci_water_saving_shortage.png)、[#23 楞次定律](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/23_hphy_lenz_electromagnetic_damping.png)。
- **源码根因**：
  1. 后端 [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/layout_engine.py#L84-L88) 的 `estimate_banner_box()` 按单行宽条估算出 `width = 567–722px`，并按 `x = canvas_center_x - banner_w / 2` 计算左上角坐标；
  2. 但前端 [TopicNodeDiagram.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/components/diagram/nodes/TopicNodeDiagram.vue#L216-L275) 渲染 `type: "topic"` 节点时，既未对 `causal_loop_diagram` 读取 `style.width`，也没有设置宽横幅 `maxWidth`，导致 `InlineEditableText` 退回到思维导图默认窄栏宽（约 `240px`）自动换行——后端估算宽与真实 DOM 宽相差 **275–459px**，视觉中心自然左移一半（~220px）。

---

### 问题 2（P0 · 82% 穿变量 + 80% 穿环标）：弧线完全无避障路由，大面积穿框、劈穿回路徽标

- **现象与实证**：
  - **41 / 50（82%）** 出现弧线直接穿过无关变量框（累计 **123 处**）；
  - **40 / 50（80%）** 出现弧线直接劈穿 `R/B` 回路中心徽标（累计 **110 处**）。
- **典型图文实证**：
  - [#14 水盐调节（13 处穿变量！）](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/14_hbio_water_salt_adh.png)：中央竖直一列 5 个节点，上下弧线像烤串一样连续穿透所有中间方框；
  - [#08 血糖调节（6 处穿变量 + 2 处穿环标）](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/08_bio_blood_glucose_insulin.png)：顶部弧线横穿 `胰高血糖素浓度`、`胰岛素浓度`；内部竖线直穿 `B4` 徽标；
  - [#28 合成氨化学平衡（6 处穿变量 + 7 处穿环标）](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/28_chem_le_chatelier_equilibrium.png) 与 [#49 短视频焦虑（6 处穿环标）](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/49_edu_short_video_anxiety.png)：多条跨环弦边直劈 `R1`/`B1`/`B2`/`B3`/`B4` 文字。
- **源码根因**：
  1. [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/layout_engine.py#L482-L558) 的 `_compute_arc_offsets()` 仅凭 `chord * 0.22` 和“第 1 个所属环心”盲算单一弯度，**从不检测二次贝塞尔曲线路径是否碰撞任何非端点变量盒或回路徽标**；
  2. `_compute_loop_badge_positions()`（[layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/layout_engine.py#L430-L479)）只把徽标推离变量框和其他徽标，**完全不检测经过环心的弦边**，导致徽标刚好摆在弦边路径上。

---

### 问题 3（P0 · 60% 自相交扭结环 + 54% 四环塌缩）：多环拓扑布局算法过于简陋，导致单圈塌缩、竖柱堆叠与节点失序

- **现象与实证**：
  - **30 / 50（60%，共 41 个环）** 的反馈环顶点在平面上形成**自相交扭结多边形**（连线交叉打结而非舒展圆环）；
  - **9 / 50（18%，共 12 处）** 回路徽标被挤出所属环外，**9 / 50（18%）** 徽标直接压在变量框上；
  - **7 / 50（14%）** 呈现极端纵横比（如 `#32 缓冲溶液` `AR = 0.50` 极度竖长、`#36 城市热岛` `AR = 2.83` 极度扁长）。
- **典型图文实证**：
  - **两环共享多节点竖柱灾难**：[#14 水盐调节](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/14_hbio_water_salt_adh.png) 两个环共享 5 个节点，被 `_place_two_loops_bowtie` 硬排成笔直 5 层竖柱，导致 13 处穿框；
  - **四环大圆塌缩 + 中心挤麻将**：[#08 血糖调节](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/08_bio_blood_glucose_insulin.png)、[#28 合成氨](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/28_chem_le_chatelier_equilibrium.png)、[#42 冷战军备竞赛](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/42_hist_cold_war_arms_race.png)（及用户上传的「草原过度放牧」截图）：4 个环共享同一空腔，4 个 `R/B` 徽标全堆在中央，完全看不清每个环由哪些节点构成；
  - **三环无公共中心点失序**：[#36 城市热岛](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/36_geo_urban_heat_island_ac.png) 徽标 `B1` 直接骑在 `建筑节能与隔热标准` 框上，外生节点 `城市绿化与遮荫面积` 落进 `R1` 环内部；
  - **局部簇团扭结**：[#12 甲状腺轴](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/12_hbio_thyroid_hpt_axis.png) 左下半部大片空洞，右下角 3 个环（`B1/B2/B3`）挤作一团且 3 环自相交。
- **源码根因**：
  1. `_place_two_loops_bowtie`（[layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/layout_engine.py#L140-L212)）：把全部 `shared` 节点无脑排成竖直线，一旦 `len(shared) >= 3` 必成串烧；
  2. `_place_three_loops_clover`（`#L215-L275`）与 `_place_multi_loops`（`#L278-L310`）：采用“先到先占 + 跳过已放节点”的一锤子几何映射，**无视环内有向顺序与环间共享边拓扑**，也没有后续**力导向松弛 / 环路展开 / 交叉最小化迭代**；
  3. 缺少「全局拓扑质量评分」：不会对不同环顺逆时针翻转、节点置换或环心旋转做候选寻优。

---

### 问题 4（P0 · 92% 极性撞车 + 72% 延迟遮挡）：极性 `+`/`-` 与延迟 `||` 文字固定偏置，无任何碰撞避让

- **现象与实证**：
  - **极性圆标（`+`/`-`）碰撞**：**46 / 50（92%）**，共 **122 处**——压住节点/文字 **79 处**、与延迟标签叠压 **36 处**、两个 `+`/`-` 互撞 **7 处**；
  - **延迟文字芯片碰撞**：**36 / 50（72%）**，共 **54 处**——压住变量框 **31 处**、压住 `R/B` 环标 **21 处**、延迟标签互撞 **2 处**。
- **典型图文实证**：
  - [#28 合成氨](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/28_chem_le_chatelier_equilibrium.png)：蓝色 `+` 直接盖在 `氨浓度`、`氮气浓度`、`体系总物质的量` 的字上，上方两个 `+` 死死压住 `数分钟至数小时`；
  - [#08 血糖调节](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/08_bio_blood_glucose_insulin.png)：红 `-` 直接盖住 `胰高血糖素浓度` 的字，右上角 `数十分钟至数小时` 压住 `胰岛素浓度`；
  - [#48 熬夜刷题](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/48_edu_cramming_sleep_grades.png)：左侧 `数天滞后` 被红 `-` 直接覆盖；
  - [#36 城市热岛](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/36_geo_urban_heat_island_ac.png)：`数小时热扩散累积` 压住 `城市绿化与遮荫面积`，`数小时至数天蓄热释放` 压住 `城市热岛强度`。
- **源码根因**：
  1. [CldCausalArcEdge.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/components/diagram/edges/CldCausalArcEdge.vue#L194-L202)：极性圆标硬编码放在曲线 `t = 0.80` 外侧 `16px`，在短弧、大入度汇入角或急转弯弧线上极易直接贴入目标节点框内部或撞上相邻边的 `+`/`-`；
  2. [CldCausalArcEdge.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/components/diagram/edges/CldCausalArcEdge.vue#L368-L378)：延迟标签芯片**硬编码 `translate(-50%, calc(-50% - 18px))`（永远强行向上偏移 18px，不沿曲线外法线偏移！）**，当弧线下方空旷而上方紧贴节点或环标时，必然一头撞进上方节点里；
  3. 延迟文字无长度控制（Prompt 未限制 `delay_label` 长度，LLM 常输出 `数十分钟至数小时`、`数小时至数天蓄热释放` 等 7–10 字长串，视觉占用过大）。

---

### 问题 5（P0 · 94% 边交叉）：高密度边与环外长弦线叠加，导致局部严重乱线

- **现象与实证**：**47 / 50（94%）** 存在曲线交叉，总计 **183 处**（非共端点交叉 134 处 + 共端点内部自交 49 处）。最严重个案：[#28 合成氨（24 处交叉）](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/28_chem_le_chatelier_equilibrium.png)、[#32 缓冲溶液（15 处交叉）](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/32_chem_buffer_solution_ph.png)、[#42 冷战军备竞赛（12 处交叉）](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/42_hist_cold_war_arms_race.png)、[#19 剧烈运动出汗（10 处交叉）](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/19_phy_evaporation_cooling_sweat.png)。
- **源码根因**：
  1. [prompts.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/prompts.py) 未对全图总边数设软上限（如建议 `≤ 14` 条、最多 `16` 条），化学平衡/缓冲溶液等复杂体系一次吐出 21–23 条稠密边（产生 14–40 个衍生闭环），平铺到 2D 平面必然非平面化；
  2. 平均每图有 **2.74 条边游离在展示环外**（最高 8 条），这些边既不参与环基定位，也没有弧线避障与交叉最小化路由；
  3. 共端点弧线（例如同一对节点间的双向边或同源扇出边）曲率缺乏协同分离，导致 **49 处共端点内部互交**。

---

### 问题 6（P1 · 20%+ 外生节点错位）：多目标外生变量定位盲目，落入环内或拉出穿心长斜线

- **现象与实证**：当外生变量连接 `≥ 2` 个环内目标，或邻居正好朝向另一环路时，外生框会掉进环路内部，或拉出横跨全图的长斜线。
- **典型图文实证**：
  - [#23 楞次定律](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/23_hphy_lenz_electromagnetic_damping.png)：单环极简图原本应 0 交叉，但右上角 `磁感应强度` 与 `导体棒有效长度` 同时连向 `感应电动势` 和左下角 `安培力`，拉出两条横贯圆心的平行斜线，硬生生制造 **5 处交叉**；
  - [#36 城市热岛](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/36_geo_urban_heat_island_ac.png)：`城市绿化与遮荫面积` 直接被放进 `R1` 环内；
  - [#48 熬夜刷题](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/48_edu_cramming_sleep_grades.png)：`考试临近程度` 直接塞在 `考前刷题时长 → 疲劳程度` 连线正中，被红线拦腰劈穿！
- **源码根因**：[layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/layout_engine.py#L313-L372) `_place_remaining_nodes()` 仅按第 1 个邻居 `placed_nbs[0]` 相对全局质心的方向外推 `225px`，**既不取多邻居质心，也不检测落点是否落入其他环的凸包内部或撞在已有边线上**。

---

### 问题 7（P1 · 68% 机械环名 + 14% 极性/名称自相矛盾）：回路筛选与命名机制失配，直接误导教学

- **现象与实证**：
  - **34 / 50（68%，共 89 个环）** 出现毫无教学语义的机械占位环名 `调节反馈1`、`增强反馈2`、`调节反馈3`（如 `#08`、`#13`、`#15`、`#28`、`#32`、`#39` 全图 4 个环全是机械编号）；
  - **7 / 50（14%）** 出现严重的**环标极性与中文故事名直接矛盾**：
    - `#48 熬夜刷题`：**`R1 疲劳累积调节回路`**（标记为增强环 R1，名称却写“调节回路”！）
    - `#49 短视频焦虑`：**`B2 刷取-焦虑增强环`**（标记为调节环 B2，名称却写“增强环”！）
    - `#50 拍照搜题`：**`B1 搜题捷径强化环`**（标记为调节环 B1，名称却写“强化环”！）
    - 另有 `#10` (`R2 天敌制约削弱环`)、`#18` (`B3 启停振荡放大`)、`#37` (`R2 温跃层恢复调节`)、`#43` (`R3 税基侵蚀制约回路`)。
- **源码根因**：
  1. [validator.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/validator.py#L75-L85) 默认 `max_display_loops = 4`，贪心算法为了覆盖多余弦边，频繁强行选出 LLM 从未规划过的派生组合环（6–8 节点大环），命中不了 `llm_loops_by_key` 就直接落入 `调节反馈N / 增强反馈N`；
  2. [validator.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/validator.py#L438-L462) 虽然在数学奇偶性不符时锁定了 `computed_type`（R/B），但既**没有检测环名中与 `computed_type` 矛盾的词（增强/强化 vs 调节/平衡/制约）**，也未对高重合度的派生环做模糊匹配或触发 Critic 修复命名/极性错误（导致 `critic_triggered_cases = 0/50`）。

---

### 问题 8（P1 · 实时编辑器重叠与视觉一致性）：画布顶部悬浮控件遮挡标题 + 边弧端点进入角不均

- **现象与实证**：
  - 在实时交互画布中，[CausalLoopToolbarOverlay.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/components/canvas/CausalLoopToolbarOverlay.vue) 左上角固定悬浮 `反馈回路 (4)` 胶囊条（约 420px 宽 × 60–90px 高），在 4 环折行时直接压住顶部蓝色 `动态问题` 横幅；
  - [CldCausalArcEdge.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/components/diagram/edges/CldCausalArcEdge.vue#L140-L150) 使用中心点到 `rawControl` 射线裁剪矩形框边界，当弧线偏移较小且多条边汇聚同一长矩形框左右端时，多条箭头几乎叠在矩形同一个角点上（如 `#28` 右侧 `体系总物质的量`、`#08` 底部 `血糖浓度`）。

---

## 三、系统性重构与修改方案（分 5 大模块，按 P0 → P2 排序）

> 以下方案严格针对上述 50 题实证数据设计，目标是将 **P0 类穿框/穿标/标题偏左/极性遮挡降至接近 0%**、边交叉降低 **75%+**、消除 100% 环名极性矛盾。

---

### 模块 1（P0 · 立竿见影）：彻底修复「动态问题」横幅居中与顶部安全留白

- **涉及文件**：
  - [TopicNodeDiagram.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/components/diagram/nodes/TopicNodeDiagram.vue)
  - [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/layout_engine.py)
  - [CausalLoopToolbarOverlay.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/components/canvas/CausalLoopToolbarOverlay.vue)
- **修改方案**：
  1. 在 `TopicNodeDiagram.vue` 中为 `diagramType === 'causal_loop_diagram'`（或 `data.cldRole === 'dynamic_question'`）放宽横幅宽度上限：设置 `width: fit-content; max-width: 720px; white-space: normal;` 并将 `topicMaxWidth` 设为 `664px`（与概念图焦点问题横幅保持一致），使 20–35 字中文动态问题优雅呈现为 **1–2 行宽条横幅**；
  2. 同步校准后端 `estimate_banner_box()` 的字宽系数与 `max_width = 720px`，并在前端 `useDiagramCanvasFit.ts` 测量真实 DOM 宽度后执行一次轻量 `dynamic-question` 水平居中对齐（对准全部内容外接框中心 `content_cx`），把 100% 的标题左偏直接归零；
  3. 增大画布顶部留白 `banner_top_y`（或在交互画布 fit 视图时计入 `CausalLoopToolbarOverlay` 顶部安全区高度 `topInset += 56px`），彻底消除左上角 `反馈回路` 胶囊遮挡蓝色标题条的问题。

---

### 模块 2（P0 · 核心排版引擎重构）：从「粗糙一次性公式」升级为「四阶段平面环基 + 力导向防交叉引擎」

- **涉及文件**：[layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/layout_engine.py)
- **修改方案（彻底重写节点布局与环标定位四阶段流程）**：

  1. **阶段 A — 改进环基初始几何展开（根治 2 环竖柱与 4 环塌缩）**：
     - **2 环（Bowtie）**：当两环共享 `≥ 3` 个节点（如 `#14 水盐调节`）时，不再把共享节点排成笔直竖线，而是按**共享链在环中的有向顺序排成微弯 S 弧 / 中央脊柱弧（水平微错位 ±36px）**，防止同列节点间的弦边串烧穿心；
     - **3–4 环（平面花瓣 / 对偶图展开）**：先构建**环-环共享图（Dual Graph）**（两环共享节点越多、距离越近），再把各环心摆在对应平面拓扑位置（如 3 环三角形 / 链式，4 环田字 / 菱形 / 中心+三叶），**严格按各环的节点有向顺序（Cycle Order）沿环心极角展开**，并对共享节点取其所属全部环期望坐标的**加权质心**，绝不再用“先到先占、后环盲跳”的粗暴策略！
  2. **阶段 B — 环顺逆时针优化 + 局部受约束力导向松弛（展开自相交扭结环、降低交叉 70%+）**：
     - 对每个环评估顺/逆时针翻转与相邻共享段方向，搜索**环多边形自相交数为 0、总边交叉数最少、边长方差最小**的初始构型；
     - 运行 **60–100 步确定性受约束力导向松弛（Deterministic Constrained Force-Directed Refinement）**：
       - **边弹簧力（Edge Attraction）**：拉近有直接连线的节点，使理想边长稳定在 `220–300px`；
       - **节点矩形排斥力（Box Repulsion）**：保证节点外框之间留出 `≥ 68px` 的通道供弧线和标签通行；
       - **环展开圆度力（Cycle Inflation Force）**：把每个展示环的成员节点轻推向各自环心的目标椭圆周，撑开每个回路的内部空白空腔，确保 3–4 环各自拥有独立舒展的“花瓣空腔”而不是挤成单一巨圆！
       - **交叉惩罚微调（2-opt Swap）**：对交叉数 `> 0` 的构型，尝试小规模节点对换与环翻转，仅接受严格降低 `(自相交环数, 边交叉数, 总边长)` 的移动。
  3. **阶段 C — 多目标感知的外生节点布局（根治外生节点进环与跨图长线）**：
     - 计算外生节点连接的**全部环内邻居的几何质心**与外法线方向（而不是只取 `placed_nbs[0]`）；
     - 强制要求外生节点坐标落在**所有展示环联合凸包之外**（若距离不够则沿外法线推至凸包外 `+160px`），并在多个候选方位角 `base_angle ± {0°, 20°, 40°, 60°}` 中挑选**穿框 = 0 且与已有边交叉最少**的落点！
  4. **阶段 D — 障碍感知的回路徽标精定位（Pole of Inaccessibility）**：
     - 不再简单用算术平均质心（凹多边形或长条环下算术质心常落在环外或弦边上！）；
     - 在每个环多边形内部采样候选网格点，最大化该点到 **（所有变量框 + 所有已路由弧线 + 其他徽标 + 环边界）的最小距离（最大内切圆心 / 视觉中心）**，确保徽标 **100% 落在环内空腔正中且不被任何边劈穿**！

---

### 模块 3（P0 · 彻底解决 82% 穿框与 80% 穿标）：障碍感知的自适应弧线路由器

- **涉及文件**：
  - [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/layout_engine.py)（重写 `_compute_arc_offsets`）
  - [CldCausalArcEdge.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/components/diagram/edges/CldCausalArcEdge.vue)（端口分散 + 接收精确标签锚点）
- **修改方案**：
  1. **多候选曲率搜索（Obstacle-Aware Curve Search）**：对每条因果边，生成 `10–14` 个候选弯曲偏移（左右两侧 × 不同弯度系数 `k ∈ {0.10, 0.18, 0.28, 0.40, 0.55}`，以及大跨度外绕弧 `0.72`），沿真实贝塞尔曲线采样 20 个点，按严格字典序代价函数选最优弧线：
     $$\text{Cost} = 1000 \times N_{\text{穿变量盒}} + 600 \times N_{\text{穿环标}} + 250 \times N_{\text{边交叉}} + 80 \times \mathbb{I}_{\text{偏离主环外凸方向}} + 0.3 \times |\text{弯度}|$$
     只要存在不穿框的合法弧度，就能 100% 避开中途节点与徽标！
  2. **多入射边端口分散（Port Fanning）**：当同一变量框有 `≥ 2` 条入射/出射边落在同一侧边框时，在 `CldCausalArcEdge.vue` 中按入射角度顺序沿边框微错开 `±14px` 落点，彻底消除多箭头叠死在矩形角点上的问题。

---

### 模块 4（P0 · 彻底解决 92% 极性撞车与 72% 延迟遮挡）：前端/后端协同的标签避障定位器

- **涉及文件**：
  - [CldCausalArcEdge.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/components/diagram/edges/CldCausalArcEdge.vue)
  - [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/layout_engine.py) / [prompts.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/prompts.py)
- **修改方案**：
  1. **延迟标签芯片改沿曲线外法线偏移（不再固定向上 `-18px`！）**：
     - 用曲线中点外法线 `(outSign * midPerp.x, outSign * midPerp.y) * 20px` 放置延迟芯片，保证文字始终落在弧线外侧空旷处，不再一头撞进上方节点；
     - 在 Prompt 和 Validator 中将 `delay_label` 限制在 **2–5 个汉字**（如 `数天累积`、`数周滞后`、`长期累积`、`分钟级`），禁止 8–10 字长句。
  2. **统一 2D 标签防碰撞贪心排布（Unified Label Placement Pass）**：
     - 在布局引擎末尾（或前端挂载后基于真实 `nodeDimensions` 执行一次轻量 `resolveCldLabelCollisions()`），把全部变量框、横幅、回路徽标和曲线中段登记为障碍物；
     - 为每条边的 **`+`/`-` 极性圆标** 在候选位 `t ∈ {0.78, 0.72, 0.84, 0.65}` × `{外侧 16px, 内侧 16px, 外侧 24px}` 中选出**零碰撞**位置并登记占用；
     - 为每条延迟边的 **延迟文字芯片** 在 `t ∈ {0.50, 0.42, 0.58}` × `{外侧 22px, 内侧 22px, 外侧 30px}` 中选出**零碰撞**位置（自动避开节点、环标以及同边/邻边的 `+`/`-` 圆标）！

---

### 模块 5（P1 · 控密度 + 消机械环名 + 消极性矛盾）：优化生成规划与校验器门限

- **涉及文件**：
  - [prompts.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/prompts.py)
  - [validator.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/validator.py)
  - [pipeline.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/causal_loop/pipeline.py)
- **修改方案**：
  1. **严控认知负荷与边密度（从源头减乱）**：
     - Prompt 明确要求：**变量 6–9 个、因果边 9–14 条（硬上限 ≤ 15）、外生变量 0–2 个、核心展示环 2–3 个（默认 `max_display_loops = 3`，仅在复杂多环确实必要且全部命名时开放至 4）**；
     - 在 `validator.py` 中新增两条触发 Critic 精简的规则：`TOO_MANY_LINKS`（边数 `> 16` 或衍生初等环 `> 12` 时触发精简冗余弦边）、`EXCESSIVE_EXOGENOUS`（外生变量 `> 2` 时合并或裁剪）；
  2. **彻底消灭 `调节反馈1` 与 `B2 刷取-焦虑增强环` 矛盾**：
     - `_select_primary_cycles()` 强优先采纳 LLM 已命名且真实存在的合法闭环，**禁止为了覆盖单条边而强行塞入未命名的 6–8 节点巨型复合环**；
     - 对极少数仍需自动补选的环，采用**基于环内核心动词/变量语义生成的短名**（或在 Critic 阶段让 LLM 补齐故事名），彻底告别 `调节反馈1`；
     - 当 `validator.py` 检测到 `llm_match.loop_type != computed_type`（或环名包含与 `computed_type` 冲突的关键词，如 `B` 环名含“增强/强化/放大/飞轮”，`R` 环名含“调节/平衡/制约/稳态”）时，**不再静默保留矛盾环名**——而是升级为 `LOOP_POLARITY_CONFLICT` 错误触发 Critic 校验（检查究竟是某条边极性标反了，还是环名写反了），确保教学科学性 100% 严谨！

---

## 四、建议实施节奏与验收量化目标

| 阶段 | 实施内容 | 预期改动文件 | 验收量化目标（复测同一套 50 题） |
| :---: | :--- | :--- | :--- |
| **Phase 1（P0 速赢）** | 模块 1（横幅居中与安全区）+ 模块 4（极性 & 延迟标签零碰撞定位 + 延迟短标） | `TopicNodeDiagram.vue`、`CldCausalArcEdge.vue`、`CausalLoopToolbarOverlay.vue`、`layout_engine.py` | 标题偏左 **100% → 0%**；极性碰撞 **92% → < 5%**；延迟遮挡 **72% → < 5%** |
| **Phase 2（P0 核心引擎）** | 模块 2（环基对偶展开 + 受约束力导向松弛 + 外生凸包外置 + 徽标最大内切空腔定位）+ 模块 3（多候选障碍感知弧线路由 + 端口分散） | `agents/causal_loop/layout_engine.py`、`CldCausalArcEdge.vue` | 弧线穿变量 **82% → < 6%**；弧线穿环标 **80% → < 4%**；自相交环 **60% → < 8%**；平均边交叉 **3.66 → < 0.8** |
| **Phase 3（P1 拓扑与教学质控）** | 模块 5（控边数 ≤ 14、默认 2–3 主环、Critic 真正介入超密图与极性/环名冲突校验） | `prompts.py`、`validator.py`、`pipeline.py` | 机械环名 **68% → 0%**；极性-名称矛盾 **14% → 0%**；零缺陷达标图 **0% → ≥ 80%** |

---

## 五、最严重 Top 10 个案索引（可直接点开原图核验）

| 排名 | 题目 | 学科 | 环/点/边 | 穿变量 | 穿环标 | 边交叉 | 极性撞 | 延迟撞 | 自相交环 | 机械环名数 | 原图链接 |
| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 1 | 合成氨勒夏特列平衡 | 化学 | 4 / 10 / 23 | 6 | 7 | **24** | 9 | 1 | **4** | 4 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/28_chem_le_chatelier_equilibrium.png) |
| 2 | 缓冲溶液 pH 平衡 | 化学 | 4 / 10 / 21 | 7 | 7 | **15** | 6 | 1 | 2 | 4 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/32_chem_buffer_solution_ph.png) |
| 3 | 水盐平衡与抗利尿激素 | 高中生物 | 2 / 10 / 15 | **13** | 2 | 5 | 4 | 4 | 1 | 2 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/14_hbio_water_salt_adh.png) |
| 4 | 美苏冷战军备竞赛 | 历史 | 4 / 11 / 19 | 7 | 4 | **12** | 6 | 0 | 1 | 0 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/42_hist_cold_war_arms_race.png) |
| 5 | 剧烈运动出汗散热 | 初中物理 | 4 / 11 / 16 | 3 | 3 | 10 | 5 | 2 | 0 | 1 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/19_phy_evaporation_cooling_sweat.png) |
| 6 | 凝血正反馈与抗凝 | 高中生物 | 4 / 9 / 16 | 3 | 5 | 5 | 4 | 1 | 2 | 4 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/15_hbio_blood_clotting_positive.png) |
| 7 | 城市热岛与空调废热 | 地理 | 3 / 9 / 12 | 4 | 2 | 4 | 7 | 2 | 0 | 2 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/36_geo_urban_heat_island_ac.png) |
| 8 | 人体体温神经-体液调节 | 高中生物 | 4 / 11 / 16 | 5 | 1 | 6 | 3 | 1 | 1 | 4 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/13_hbio_thermoregulation.png) |
| 9 | 下丘脑-垂体-甲状腺轴 | 高中生物 | 4 / 10 / 13 | 3 | 3 | 1 | 3 | 2 | 3 | 2 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/12_hbio_thyroid_hpt_axis.png) |
| 10 | 湖泊富营养化与蓝藻水华 | 初中生物 | 4 / 9 / 14 | 5 | 3 | 4 | 3 | 1 | 0 | 4 | [查看原图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/images/07_bio_eutrophication_algal_bloom.png) |

---

## 六、全部修改落地后的 50 题复测前后对比验收

按上述 **Phase 1 + Phase 2 + Phase 3（全部 5 大模块）** 完成前后端完整重构后，使用同一套 50 道中小学学科重难点动态问题重新跑完全量 LLM 生成（`50/50`）与真实 Headless Chrome `/export-render` DOM 像素几何审计（`50/50`）。

- 改后 50 题复测汇总：[after_layout_fix/summary.json](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/after_layout_fix/summary.json)
- 改后 50 张高清成品截图目录：[after_layout_fix/images/](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/after_layout_fix/images)

### 6.1 50 题核心指标改前 vs 改后量化对比

| 评估指标 | 改前基线（50 题） | 改后复测（50 题） | 变化幅度 |
| :--- | :---: | :---: | :---: |
| **零几何缺陷达标图（严苛 0 缺陷）** | 0 / 50 (**0%**) | **33 / 50 (66%)** | **+66 个百分点** |
| **顶部动态问题横幅偏左** | 50 / 50 (100%) | **0 / 50 (0%)** | **-100%** |
| **节点/横幅估算宽度误差 > 30px** | 50 / 50 (100%) | **0 / 50 (0%)** | **-100%** |
| **极性 `+`/`-` 圆标碰撞（图数 / 总处数）** | 46 / 50（92%，122 处） | **0 / 50（0%，0 处）** | **-100%** |
| **延迟芯片碰撞（图数 / 总处数）** | 36 / 50（72%，54 处） | **2 / 50（4%，2 处）** | **-96.3%**（压变量框 31→0） |
| **弧线穿模无关变量盒（图数 / 总处数）** | 41 / 50（82%，123 处） | **3 / 50（6%，3 处）** | **-97.6%** |
| **弧线劈穿 `R/B` 环标（图数 / 总处数）** | 40 / 50（80%，110 处） | **6 / 50（12%，9 处）** | **-91.8%** |
| **曲线连线交叉（图数 / 总处数）** | 47 / 50（94%，183 处） | **8 / 50（16%，10 处）** | **-94.5%**（平均 3.66→0.20） |
| **自相交扭结环（图数 / 总环数）** | 30 / 50（60%，41 环） | **0 / 50（0%，0 环）** | **-100%** |
| **环徽标压住变量框（图数）** | 9 / 50 (18%) | **3 / 50 (6%)** | **-66.7%** |
| **环徽标漂出环外（图数 / 总处数）** | 9 / 50（18%，12 处） | **1 / 50（2%，1 处）** | **-91.7%** |
| **无语义机械环名（图数 / 总环数）** | 34 / 50（68%，89 环） | **0 / 50（0%，0 环）** | **-100%** |
| **极性-环名自相矛盾（如 B 环叫"增强环"）** | 7 / 50（14%，7 处） | **0 / 50（0%，0 环）** | **-100%** |
| **低缩放紧凑度告警（`zoom < 0.8`）** | 6 / 50 (12%) | **1 / 50 (2%)** | **-83.3%** |
| **图规模均值（变量 / 连线 / 回路 / 延迟）** | 9.8 / 13.7 / 3.46 / 3.04 | **8.2 / 10.76 / 2.60 / 2.06** | 拓扑更聚焦教学核心 |
| **Critic 质控介入率 / 平均生成耗时** | 0 / 50（0%），8.07 s | **14 / 50（28%），8.56 s** | 质控真正生效，仅增 0.49 s |

### 6.2 典型重灾题改前 vs 改后直达对比

| 题目 | 改前严重度 / 缺陷 | 改后严重度 / 缺陷 | 改后高清成图 |
| :--- | :---: | :---: | :--- |
| **#28 合成氨勒夏特列平衡（化学）** | 164（24 交叉 / 4 自相交 / 4 机械名） | **0（零缺陷）** | [查看改后成图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/after_layout_fix/images/28_chem_le_chatelier_equilibrium.png) |
| **#49 短视频专注力与焦虑（心理）** | 67（6 穿环标 / 3 机械名 / 极性名冲突） | **0（零缺陷）** | [查看改后成图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/after_layout_fix/images/49_edu_short_video_anxiety.png) |
| **#39 古代王朝土地兼并（历史）** | 61（5 穿环标 / 4 交叉 / 4 机械名） | **0（零缺陷）** | [查看改后成图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/after_layout_fix/images/39_hist_dynastic_land_annexation.png) |
| **#01 草原狼群与鹿群（小学科学）** | 1 穿变量 / 2 穿环标 / 4 交叉 / 1 极性撞 / 2 机械名 | **0（零缺陷）** | [查看改后成图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/after_layout_fix/images/01_sci_food_chain_wolf_deer.png) |
| **#14 水盐平衡与抗利尿激素（高中生物）** | 119（13 处穿变量 / 4 极性撞 / 4 延迟撞） | **4（仅 1 处轻微擦边）** | [查看改后成图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/after_layout_fix/images/14_hbio_water_salt_adh.png) |
| **#48 考前熬夜刷题（学习）** | 2 穿环标 / 1 交叉 / 3 极性撞 / R1 极性名矛盾 | **0（零缺陷）** | [查看改后成图](file:///c:/Users/Administrator/Desktop/concept%20map/causal_loop_diagram_research/eval_50_runs/after_layout_fix/images/48_edu_cramming_sleep_grades.png) |

> [!NOTE]
> 剩余非零缺陷的 17 幅图中，有 16 幅严重度 ≤ 10（多为 1 处局部单交叉或轻微擦边，极性碰撞均为 0），仅 1 幅极高密度多环耦合图（`15_hbio_blood_clotting_positive`，8 点 14 边 3 嵌套环，严重度从 78 降至 30）存在局部穿边，整体教学可读性与专业度已全面跃升。
