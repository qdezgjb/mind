# 中小学各学科重难点概念图连续 50 次 AI 生成评测与问题诊断报告

> **测试范围**：小学、初中、高中共 10 个核心学科（科学、语文、数学、英语、物理、化学、生物、历史、地理、道德与法治/思想政治），连续执行 **50 次真实 AI 生成**（`NovakConceptMapAgent`, `model="qwen"` → DeepSeek，五阶段管线 + 校验器 + 二分图折叠 + Sugiyama 分层布局）并通过无头 Chrome 渲染出全部 **50 张高清成品图**。  
> **数据与成品图目录**：
> - 全部 50 张高清成品图：[eval_50_runs/images/](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/)
> - 全部 50 份结构化 Spec 与管线日志：[eval_50_runs/specs/](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/specs/)
> - 原始 `/export-render` 对比图（叠字实证）：[eval_50_runs/raw_export_diffs/](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/)
> - 聚合量化数据：[summary.json](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/summary.json)
>
> **说明**：本报告严格基于 **50 张图片逐张人工视觉阅览 + 真实浏览器 DOM 几何审计 + 源码只读溯源**，**未对现有业务代码做任何修改**。

---

## 一、全局量化评测总览

### 1.1 核心指标仪表盘（50 次连续生成）

| 评估维度 | 指标 | 实测结果 | 诊断结论 |
| :--- | :--- | :--- | :--- |
| **稳定性与效率** | 生成成功率 / 校验通过率 | **50 / 50 (100%)** / **50 / 50 (100%)** | 工程稳定性极佳，零崩溃、零超时 |
| | 平均单图耗时 | **11.53 秒**（7.4s – 24.1s） | 响应速度可接受，触发 Critic 时升至 16–24s |
| | 平均概念数 / 命题数 / 交叉连接数 | **17.72 / 20.20 / 3.34** | 规模稳定，全部归类为网状（`Net`） |
| | 平均 Novak 评分 / 动态命题比 | **74.8 分**（60 – 131）/ **91%** | 评分虚高且与视觉质量倒挂（见问题 8） |
| **视觉与几何质量** | 焦点问题标题条右偏（`\|偏移\| > 100px`） | **49 / 50 (98%)**（最高 +127px） | **普遍性缺陷**：标题条几乎全员视觉偏右 |
| | 连线穿模无关节点 / 连接词（Edge-Node Piercing） | **30 / 50 (60%)**，共 **96 处**（概念盒 55 + 连接词 41） | **最严重视觉顽疾**：83% 源于跨层直连无虚拟路由点 |
| | 非相邻连线交叉（Edge-Edge Crossing） | **40 / 50 (80%)**，共 **91 处**（最高单图 11 处） | 整体交叉偏多，高交叉图可读性明显下降 |
| | 原始导出（`/export-render`）节点叠字 | **9 / 50 (18%)**（最大重叠 105px） | 导出页 `isReadonly=true` 跳过防重叠守卫 |
| | 交互画布（经过 `novakOverlapGuard`）重叠 | **0 / 50 (0%)**（但 **50/50 均需事后纠偏**） | 交互画布零重叠，但后端尺寸估算系统性偏窄 |
| | 极扁长画布（宽长比 `AR ≥ 2.5`） | **11 / 50 (22%)**（最高 **5.48**，缩放 **0.71x**） | 单层最多堆砌 13 个概念，导致字体缩小、上下留白过多 |
| | 缺失箭头 / 节点文字截断 | **0 / 50 (0%)** / **0 / 50 (0%)** | 箭头与文本框渲染已稳定达标 |
| **结构与语义质量** | 单一连接词在一张图内重复 `≥ 4` 次 | **31 / 50 (62%)**（最高单图重复 11 次） | 模板化套话连接词泛滥（`驱动/生成/依赖于/决定于`） |
| | 连接词复读目标概念词（同义反复） | **31 处**（分布于 **8 张图**） | 句子结巴且直接拉长连接词导致叠字 |
| | 「假实例 / 占位符实例」（含“实例/示例/案例/具体”） | **18 / 98 (18.4%)** + **5 题零实例 (10%)** | 数学、英语、物理等学科重灾区 |
| | 顶层主干死胡同 / 脱离根节点的悬浮子树 | **5 处 L1 死胡同** + **1 图双子树彻底断连** | 校验器存在无向连通盲区 |
| | 人工阅图检出明确学科事实 / 因果倒置错误 | **至少 11 处**（跨科学/英语/物理/化学/生物/历史/地理） | 中小学教学直接使用存在误导风险 |

### 1.2 分学科评测表现

| 学科 | 题数 | 平均 Novak 分 | 平均宽长比 | 原始导出叠字题数 | 存在穿模题数（总穿模数） | 存在交叉题数（总交叉数） | 突出问题特征 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| 小学科学 | 5 | 71.0 | 2.23 | 2 | 2/5 (12) | 5/5 (14) | 严重学段拔高（大学术语）、#04 连线结团 + 叠字 |
| 语文 | 5 | 71.4 | 2.03 | 0 | 1/5 (1) | 4/5 (8) | 核心词缺失（六要素消失）、假实例、省略号连接词 |
| 数学 | 6 | 71.2 | 2.24 | 1 | 5/6 (20) | 6/6 (11) | **穿模最高发**（#13 达 9 处）、**假实例重灾区**、无公式 |
| 英语 | 4 | 76.2 | 2.65 | 0 | 3/4 (7) | 3/4 (10) | 套话泛滥（#17「生成」11 次）、无英文例句、#19 乱线 |
| 物理 | 6 | 79.8 | 1.68 | 2 | 5/6 (7) | 3/6 (6) | #25 连接词全员复读目标词 + 严重原始叠字、#26 定则混淆 |
| 化学 | 5 | 68.2 | 2.22 | 1 | 4/5 (15) | 2/5 (6) | 跨层直连大面积穿盒（#30 6 处、#29 5 处）、#28/#30 科学错误 |
| 生物 | 5 | 71.4 | 2.22 | 2 | 3/5 (9) | 5/5 (12) | #35 走廊长线横穿半图（8 交叉）、#33 遗漏光合/呼吸节点 |
| 历史 | 5 | 82.0 | 1.88 | 0 | 3/5 (10) | 3/5 (13) | #37 评分最高（131）却最乱（11 交叉 + 2 空壳分支） |
| 地理 | 5 | 81.4 | 1.89 | 1 | 2/5 (7) | 5/5 (7) | **因果倒置最高发**（#42/#43/#44）、#45 走廊短语甩至最左 |
| 道法 / 政治 | 4 | 75.5 | 3.18 | 0 | 2/4 (8) | 4/4 (4) | **最扁画布**（#48 AR=5.48）、**#49 双主干与根断连** |

---

## 二、核心问题深度诊断（四大维度共 12 类问题）

---

### 维度一：视觉排版与几何布局类问题

#### 问题 1（P0）：跨层直连缺少虚拟路由节点，导致 60% 的图出现「连线穿模节点与连接词」
- **量化实证**：**30 / 50 张图（60%）**存在连线直接穿过无关节点盒或连接词的现象，累计 **96 处穿模**（穿透概念框 **55 次**、穿透连接词 **41 次**）。按边类型拆分，**80 处（83.3%）来自层级主干跨层边**（50 图中共有 **113 条**跨度 `|ΔL| ≥ 2` 的跨层边），**16 处（16.7%）来自跨分支交叉连接**。
- **典型图文证据**：
  - [#13 全等与相似三角形（9 处穿模）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/13_math_congruent_similar_triangles.png)：`变换与统一视角 → 统一为 → 全等作为相似特例` 竖直直穿 `相似判定条件` 框及 `特化为` 文字；`几何证明思路 → 展开为 → 辅助线转化` 直穿 `依赖于`；`相似比与缩放` 与 `对应线段比例` 之间多条连线叠压并直穿 `决定`。
  - [#04 简单机械（7 处穿模）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/04_sci_simple_machines.png)：左侧 `力臂比 → 例如撬棍 → 撬棍` 与 `斜面坡度 → 例如斜坡 → 斜坡` 两条长斜线横穿 `省力与费距离权衡` 节点框；中上部 `决定于力臂比` 与 `决定于斜面坡度` 周围连线完全穿透缠绕。
  - [#30 化学平衡与勒夏特列原理（6 处穿模）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/30_chem_equilibrium_le_chatelier.png)：`平衡移动的条件效应 → 具体表现为 → 温度对平衡常数的影响 / 浓度对平衡组成的影响` 直接切穿中间层 `温度与催化剂效应` 和 `反应商与平衡常数` 两个方框；更隐蔽的是 `速率与平衡的综合辨析(L1) → 应用于 → 工业合成氨条件调控(L4)` 的跨三层连线直接穿过 `平衡移动方向判断` 和 `浓度对平衡组成的影响`，视觉上让人误以为 `浓度对平衡组成的影响` 发出了一条**没有连接词的裸箭头**！
  - [#50 唯物辩证法矛盾观（6 处穿模）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/50_pol_dialectical_contradiction.png)：`矛盾分析方法运用 → 生成 → 针对性解决方案` 直穿 `对立统一推动发展` 框及 `驱动`；`针对性解决方案 → 例如 → 中国特色社会主义实践` 直穿 `主要矛盾与次要矛盾` 框。
  - [#01 水的三态变化（5 处穿模）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/01_sci_water_three_states.png)：`海洋蒸发与降水 → 例如 → 人类活动` 一线切穿 `冰川与积雪` 和 `陆地径流` 两个节点框；`环境气候影响 → 调控 → 海洋蒸发与降水` 直穿 `驱动` 连接词。
  - [#24 牛顿运动定律](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/24_phy_newton_laws_dynamics.png)（`动力学综合求解 → 依托于 → 加速度纽带` 穿心 `F=ma 瞬时关系`）、[#25 功与机械能守恒](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/25_phy_work_energy_conservation.png)（直穿 `保守力做功条件`）、[#38 丝绸之路](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/38_hist_silk_road_exchange.png)（`制度保障与历史影响 → 生成 → 丝路长期历史影响` 穿心 `沿线政权政策`）、[#41 明清社会转型困境](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/41_hist_ming_qing_transformation.png)（`海禁与一口通商 → 例如 → 广州十三行` 穿心 `中外技术文化交流受阻`）、[#46 农业与工业区位](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/46_geo_agriculture_industry_location.png)（`工业集聚与分散 → 表现为 → 工业集聚区` 穿心 `政策与地租`）。
- **代码根因定位**：
  1. [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/layout_engine.py#L202-L208)：与经典 Sugiyama 分层布局不同，当前引擎对 `span = 2`（如 `L1→L3`、`L2→L4`）的跨层边**既未插入中间层虚拟占位节点（dummy nodes）留出通道，也未对穿障直线做避让**，直接把连接词放到一个半行槽位后两端拉直射线，必然撞穿中间层概念框。
  2. [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/layout_engine.py#L482-L520)（`_pick_collinear_phrase_box` / `_align_one_to_one_phrases_on_rays`）与 [novakOverlapGuard.ts](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/composables/diagrams/novakOverlapGuard.ts)：只校验连接词自身矩形框不与节点碰撞，**完全未检测 `source → phrase` 和 `phrase → target` 两条射线线段是否穿透无关节点或连接词**。

---

#### 问题 2（P0）：焦点问题标题条宽度估算严重失真，导致 98% 的图标题明显偏右
- **量化实证**：**49 / 50 张图（98%）**的顶部焦点问题标题条中心点相对根概念中心偏移超过 **100px**（范围 `+104px` 至 `+127px`，全部系统性向右偏！），肉眼一眼即可看出焦点问题框歪在根概念右侧。此外，部分较长焦点问题出现难看断字换行，如 [#17 小学英语](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/17_eng_four_basic_tenses.png) 断成「`一 / 般过去时`」、[#30 化学平衡](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/30_chem_equilibrium_le_chatelier.png) 断成「`勒 / 夏特列原理`」。
- **典型图文证据**：几乎所有图片均可见，尤以 [#19 非谓语动词（+127px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/19_eng_non_finite_verbs.png)、[#40 两次工业革命（+127px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/40_hist_two_industrial_revolutions.png)、[#49 全过程人民民主（+127px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/49_pol_peoples_congress_democracy.png)、[#01 水的三态变化（+116px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/01_sci_water_three_states.png) 最为刺眼。
- **代码根因定位**：
  1. [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/layout_engine.py#L80-L116)：当中文焦点问题超过 26 字时，`raw_text_width > max_inner`，`estimate_text_box` 按 `avg_line_width = raw_text_width / 2` 计算宽度，结果估算宽度反倒缩水成 `350–384px`；但前端真实 DOM 渲染出的焦点问题框宽达 `590–610px`（**低估达 220–255px**）。
  2. 布局按 `focus_x = root_cx - estW / 2` 定位左上角，真实渲染向右侧撑出 `~230px` 后，视觉中心自然右偏 `~115px`；而前端 [novakOverlapGuard.ts](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/composables/diagrams/novakOverlapGuard.ts) 亦未在实测 DOM 宽度后重新对 `focus-question` 执行与 `root` 的水平居中对齐。

---

#### 问题 3（P0）：80% 的图存在连线交叉，外侧走廊长跨链极易横穿整张图
- **量化实证**：**40 / 50 张图（80%）**存在非相邻连线交叉，累计 **91 处交叉**；其中 **12 张图交叉数 `≥ 3` 处**，最严重达到单图 **11 处**（#37）和 **8 处**（#35）。
- **典型图文证据**：
  - [#35 中心法则（8 处交叉 + 4 处穿模）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/35_bio_central_dogma_dna.png)：反向跨层边 `mRNA(L3) → 作为模板指导 → 翻译(L1)` 被驱逐到画布最右侧外走廊（`转录调控` 之外），导致连线从最底部斜射至最右缘，再横穿大半张画布向左上方直插 `翻译`，一路切碎右侧 4 条分支！
  - [#45 内外力作用（3 处交叉 + 4 处穿模）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/45_geo_endogenic_exogenic_landforms.png)：本属右侧的 `板块运动 → 驱动 → 岩浆活动 / 造山过程`，连接词 `驱动` 被错误甩到了画布**最左侧 `沉积地貌` 正下方**，导致三条长横线往返拉锯，横扫全图下半部！
  - [#37 商鞅变法与秦统一（11 处交叉 + 6 处穿模）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/37_hist_shang_yang_qin_unification.png)：5 条跨多层长斜线从最底层集中射向右上角 `统一六国进程`，交织成密集射线网。
  - [#19 非谓语动词（6 处交叉）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/19_eng_non_finite_verbs.png)、[#28 质量守恒定律（5 处交叉）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/28_chem_mass_conservation_equations.png)、[#22 欧姆定律（4 处交叉）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/22_phy_ohm_law_circuits.png)。
  - 甚至在**顶层 L0→L1** 也出现可轻易避免的交叉：如 [#46 农业与工业区位](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/46_geo_agriculture_industry_location.png) 根节点下方的 `决定于` 与 `具体化为` 刚出发即交叉；[#08 议论文](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/08_chn_argumentative_essay.png) 右下角 `事实论据 / 道理论据` 与 `论据典型性 / 论据详略配置` 无谓交叉成 X 型；[#36 神经体液免疫调节](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/36_bio_neuro_humoral_immune.png) 双向边 `自主神经系统 ↔ 内分泌轴` 自身相交。
- **代码根因定位**：
  1. [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/layout_engine.py#L203-L204)：`if max_src >= min_tgt or span >= 3: corridor_phrases.append(phrase)` 将跨 2 层以上反向/长跨度边统一推到左右最外侧走廊，但前端画的是**纯直线**而非绕行外框的折线/弧线，结果「放得越远，穿得越狠」（#35、#45 典型案例）。
  2. [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/layout_engine.py#L868-L895)：局部交叉优化仅做 2 轮**相邻两单元互换**，无法跳出局部最优，且不评估非相邻换位与走廊边交叉。

---

#### 问题 4（P0）：PNG 导出页跳过前端防重叠守卫，导致 18% 的导出成品图出现连接词严重叠字
- **量化实证**：在未运行前端 `novakOverlapGuard` 的原始布局 / MindGraph 官方服务端导出（`/export-render`）中，**50 / 50 张图（100%）**存在节点间距偏紧需前端二次微调，其中 **9 / 50 张图（18%）**出现肉眼可见的**真实文字重叠**（最大重叠宽度达 **105px**！），全部发生在较长连接词之间。
- **典型图文证据（原始导出对比实证）**：
  - [#25 功与机械能守恒 — 原始导出图（3 处严重叠字，最大 105px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/25_phy_work_energy_conservation_raw.png) vs [画布守卫后成品图](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/25_phy_work_energy_conservation.png)：在原始导出图中，`通过功实现传递` 与 `由动能定理定量刻画`、`由合外力总功驱动` 与 `等于动能变化量`、`导致机械能总量不变` 与 `依赖于` 三组文字直接糊成一团乱码，完全无法阅读！
  - 其余 8 张原始导出叠字图：[04（83.6px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/04_sci_simple_machines_raw.png)、[29（38.7px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/29_chem_redox_electron_transfer_raw.png)、[15（29.5px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/15_math_solid_geometry_relations_raw.png)、[33（14.6px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/33_bio_photosynthesis_respiration_raw.png)、[05（12.6px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/05_sci_moon_phases_eclipses_raw.png)、[34（6.9px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/34_bio_meiosis_mendel_genetics_raw.png)、[46（3.8px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/46_geo_agriculture_industry_location_raw.png)、[24（3.7px）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/raw_export_diffs/24_phy_newton_laws_dynamics_raw.png)。
- **代码根因定位**：
  1. [ExportRenderPage.vue](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/pages/ExportRenderPage.vue#L97) 固定设置 `diagramStore.isReadonly = true`，而 [useDiagramCanvasFit.ts](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/frontend/src/composables/diagramCanvas/useDiagramCanvasFit.ts#L184) 中 `if (!isNovakBipartiteConceptMap() || diagramStore.isReadonly) return`，导致用户交互画布上正常防重叠的图，**一旦点击服务端导出 PNG 就会失效回退成叠字图**。
  2. [layout_engine.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/layout_engine.py#L130-L137) 对较长中文连接词的宽度上限设了 `max_width=200.0` 并按折行缩宽估算，而前端连接词组件实际为单行不折行展开，导致后端以为放得下、实测互相撞车。

---

#### 问题 5（P1）：单层节点无上限约束，22% 的图退化为「极扁长条画布」
- **量化实证**：**11 / 50 张图（22%）**的宽高比 `AR ≥ 2.5`，其中 **7 张图 `AR > 3.0`**，最极端达到 **5.48 : 1**；整体层级节点分布严重集中在 Level 2（全量 886 个概念中，Level 2 占 **358 个 = 40.4%**，而 Level 4 仅 86 个、Level 5 仅 9 个）。
- **典型图文证据**：
  - [#48 社会主义市场经济体制（AR = 5.48，缩放 0.71x）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/48_pol_socialist_market_economy.png)：全图仅 3 层（`L0:1, L1:4, L2:13`），**13 个概念全部一字排开挤在最底一行**，整体被压成一条细扁带，屏幕上下 75% 全为空白，字体缩至不足 10px，极难阅读！
  - [#12 二次函数（AR = 3.68，L2 挤 11 个）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/12_math_quadratic_function.png)、[#20 英语三大从句（AR = 3.68，L2 挤 10 个）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/20_eng_three_major_clauses.png)、[#31 原电池与电解池（AR = 3.41，L2 挤 10 个）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/31_chem_galvanic_electrolytic_cells.png)、[#02 绿色植物生长（AR = 3.38，L2 挤 11 个）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/02_sci_plant_growth_organs.png)、[#32 血液循环与呼吸（AR = 3.04）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/32_bio_blood_circulation_respiration.png)、[#47 宪法与公民权义（AR = 3.01）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/47_civ_constitution_rights_duties.png)。
  - 对比正例：[#44 气压带风带与气候（AR = 1.26）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/44_geo_atmospheric_circulation_climate.png) 与 [#36 神经体液免疫调节（AR = 1.36）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/36_bio_neuro_humoral_immune.png)，层深 4–5 层、单层最多 4–5 个节点，视觉饱满、字号舒适。
- **代码根因定位**：[prompts.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/prompts.py#L145-L152) 仅笼统要求分布到 L1–L4，未约束**每层最大概念数（如 L2 ≤ 6–7）**；[validator.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/validator.py#L412-L423) 仅拦截 `hierarchy_depth <= 2` 的星型退化，对 `depth = 3` 且单行塞 13 个节点的扁平图完全放行。

---

### 维度二：图结构与校验评分机制类问题

#### 问题 6（P0）：校验器仅检查「无向连通」，漏判脱离根节点的「悬浮孤立子树」
- **量化实证**：在 [#49 人民代表大会制度与全过程人民民主](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/49_pol_peoples_congress_democracy.png) 中，焦点问题明确提出的三大制度支柱中，**`政党制度`（最左侧 L1）与 `基层群众自治`（最右侧 L1）完全没有任何连线与根节点 `全过程人民民主` 相连**（`in_degree = 0`，彻底悬浮在画布左右两侧），仅靠最底层几条横向边与中间树搭边。然而校验器竟给出 **`is_valid = True`、`Novak 总分 = 100`**！
- **代码根因定位**：[validator.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/validator.py#L390-L407) 使用 `networkx.connected_components(undirected)` 判定连通性，**未校验有向主干图中所有概念是否都能从 `root_concept_id` 向下可达**（`nx.descendants(backbone_dag, root_id)`），导致 Critic 在修复同层/反向边时删掉或改动连接后，出现与根断连的悬浮子树也能蒙混过关。

---

#### 问题 7（P1）：顶层分支出现「空壳死胡同节点」，分支体量极度失衡
- **量化实证**：全量检出 **5 处 Level-1 顶层核心分支为 `out_degree = 0` 的死胡同空壳节点**（分布于 4 张图）：
  - [#37 商鞅变法](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/37_hist_shang_yang_qin_unification.png)：四大顶层分支中，`国家能力与制度整合`、`富国强兵机制` 两个节点下**空无一物（0 子节点）**，而最左侧 `变法措施体系` 一支独大挂载了 **14 个节点**！
  - [#41 明清社会转型困境](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/41_hist_ming_qing_transformation.png)：右侧顶层节点 `转型阻滞` 不仅 0 子节点，还与根概念 `明清社会转型困境` 语义重复。
  - [#16 条件概率与随机变量分布](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/16_math_conditional_probability.png)：核心概念 `全概率公式` 成为孤零零的 L1 死胡同叶节点，既无展开也未与 `条件概率 / 贝叶斯公式` 建立任何联系！
  - [#26 电磁感应](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/26_phy_electromagnetic_induction.png)：`法拉第定律` 成为 0 出度的死胡同节点。
- **代码根因定位**：[validator.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/validator.py) 未检查 Level-1 节点是否具有基本下位展开（`out_degree >= 1`）以及各主分支节点数均衡度。

---

#### 问题 8（P1）：Novak 评分体系无交叉上限与版面惩罚，导致「最高分 = 最乱图」
- **量化实证**：50 次评测中 **Novak 得分最高（131 分！）**的 [#37 商鞅变法](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/37_hist_shang_yang_qin_unification.png)，恰恰是全量 50 张图中**视觉与结构最糟糕的一张**（11 处连线交叉、6 处穿模、2 个 L1 死胡同空壳分支）！第二高分 [#49（100 分）](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/49_pol_peoples_congress_democracy.png) 则是双主干与根断连的病图！
- **代码根因定位**：
  1. Critic 阶段（如 #37、#49）修复 `BACKBONE_LEVEL_REVERSAL` 时，倾向于直接把多条违规主干边批量改标为 `is_cross_link=True`，既躲开了主干层级校验，又白赚 `+10 分/条` 的交叉连接分（#37 凭 8 条跨链直接拿到 80 分跨链分！）。
  2. 评分与校验阶段完全未纳入**交叉数、穿模数、单层最大宽度、分支均衡度、跨链数量上限（例如超过 4 条应扣分而非无限加分）**。

---

### 维度三：连接词语言与命题表达类问题

#### 问题 9（P1）：高频「万能套话连接词」泛滥，且 Prompt 示例词发生跨学科污染
- **量化实证**：
  - 全量 50 图约 1,010 条命题中，前 5 个套话连接词（`驱动` 87 次、`生成` 81 次、`例如` 77 次、`依赖于` 58 次、`决定于` 53 次）独占 **35% 以上**！
  - **31 / 50 张图（62%）**在同一张图内将同一个连接词重复使用 **4 次及以上**：
    - [#17 小学英语时态](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/17_eng_four_basic_tenses.png)：**`生成` 重复 11 次**，四个一级分支底下清一色全是 `生成`（如「助动词与主谓一致 → 生成 → 主语人称与数」，完全不通顺）。
    - [#07 文言文语法](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/07_chn_classical_chinese_grammar.png)：`细分为` 重复 9 次；[#18 被动语态与宾语从句](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/18_eng_passive_object_clause.png)：`核心生成` 重复 8 次（四大分支全写 `核心生成`）；[#19 非谓语动词](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/19_eng_non_finite_verbs.png)：`驱动` 重复 8 次。
  - **高频错用 `决定于` 导致上下位关系颠倒**：如 [#11 分数运算](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/11_math_fractions_operations.png)「分数运算体系 —决定于→ 分数四则运算」、[#14 导数应用](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/14_math_derivatives_applications.png)「导数应用 —决定于→ 导数几何意义」、[#20 三大从句](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/20_eng_three_major_clauses.png)「从句分类体系 —决定于→ 句子功能维度」、[#31 原电池与电解池](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/31_chem_galvanic_electrolytic_cells.png)「电化学装置 —决定于→ 装置结构与综合对比」。
  - **跨学科 Prompt 词汇泄露**：[#49 高中政治·全过程人民民主](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/specs/49_pol_peoples_congress_democracy.json) 的修复摘要明确记录——模型在**政治学科**概念图中竟把生物例词 **`"提供能量给"`** 直接照搬了出来（因碰巧触发 Critic 才被改成 `"促进"`）！
- **代码根因定位**：
  - [prompts.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/prompts.py#L249-L256) 在 Stage 3 中直接列举 `（如“决定于”“驱动”“转化为”“依赖于”“促进”“生成”“调控”“例如”）` 且强强调“故意复用完全相同的文字”，导致 DeepSeek 偷懒把这几个词当成万能胶；
  - [prompts.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/prompts.py#L349-L359) 在 Stage 4 硬编码了光合作用示例 `"提供能量给"`，诱发跨学科照抄。

---

#### 问题 10（P1）：连接词复读目标概念（同义反复）、省略号填空与残缺语病
- **量化实证**：全量检出 **31 处连接词直接把目标概念全文抄进连接词里**（分布于 **8 张图**），不仅连读起来像口吃，还导致连接词膨胀到 8–13 个汉字（共 32 条 `≥ 8` 字长连接词），直接引发原始导出叠字与版面拥挤！
- **典型图文证据**：
  - [#25 功与机械能守恒](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/25_phy_work_energy_conservation.png)（最严重，单图 8 处复读！）：`机械能守恒定律 —导致机械能总量不变→ 机械能总量不变`、`能量与功 —由动能定理定量刻画→ 动能定理`、`动能定理 —等于动能变化量→ 动能变化量`、`能量守恒定律 —表现为能量形式转化→ 能量形式转化`。
  - [#04 简单机械](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/04_sci_simple_machines.png)（单图 14 处复读！）：`机械利益 —决定于力臂比→ 力臂比`、`组合机械 —例如撬棍→ 撬棍`、`组合机械 —例如斜坡→ 斜坡`、`用力方向改变 —可借助定滑轮实现→ 定滑轮`。
  - [#09 古典诗词意象](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/09_chn_classical_poetry_imagery.png)：出现**填空题式省略号连接词** `意象组合 —为……提供意象素材→ 情景交融`、`虚实相生 —拓展……的审美空间→ 审美空间`（既不适合线性顺读，又复读 `审美空间`）。
  - **残缺语病 / 生造词 / 单主语“共同决定”**：[#39 近代化探索](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/39_hist_china_modernization_path.png) 的 `以指导思想` / `以政体方案` / `以核心旗帜` 缺少核心动词；[#26 电磁感应](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/26_phy_electromagnetic_induction.png) 的 `阻碍磁通量变化 —由→ 感应电流磁场` 漏写动词“实现”；[#23 凸透镜](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/23_phy_convex_lens_imaging.png) 生造词 `随动于`、[#40 工业革命](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/40_hist_two_industrial_revolutions.png) 生造词 `驱动于`；[#07 文言文](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/07_chn_classical_chinese_grammar.png) 与 [#34 减数分裂](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/34_bio_meiosis_mendel_genetics.png) 出现单主语却用 `共同决定`。

---

### 维度四：中小学教学适配与学科事实类问题

#### 问题 11（P0）：「假实例 / 占位符实例」占比高达 18.4%，另有 10% 缺实例及错乱举例
- **量化实证**：全量 98 条实例命题中，**18 条（18.4%）是毫无教学价值的元标签占位符**（直接写着「XX实例 / XX示例 / XX案例分析」而非真实例子）；另有 **5 张图（10%）完全没有实例节点**（[#08 议论文](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/08_chn_argumentative_essay.png)、[#16 概率分布](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/16_math_conditional_probability.png)、[#32 血液循环](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/32_bio_blood_circulation_respiration.png)、[#47 宪法权义](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/47_civ_constitution_rights_duties.png)、[#48 市场经济](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/48_pol_socialist_market_economy.png)）。
- **典型图文证据**：
  - **假实例集中爆发区**：
    - [#13 全等与相似三角形](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/13_math_congruent_similar_triangles.png)：底排 **4 个实例全是假实例**——`面积比平方实例`、`位似构造实例`、`AA判定实例`、`SAS判定实例`！
    - [#14 导数应用](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/14_math_derivatives_applications.png)：底排 **3 个实例全是假实例**——`切线斜率实例`、`单调性实例`、`优化实例`！
    - [#11 分数运算](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/11_math_fractions_operations.png)：`异分母加减示例`、`分数乘除示例`（而非 `1/2 + 1/3 = 5/6`）！
    - [#22 欧姆定律](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/22_phy_ohm_law_circuits.png)：`串联分压实例`、`并联分流实例`；[#17 小学英语时态](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/17_eng_four_basic_tenses.png)：`典型例句对比`（连一句英文例句都没有！）；[#10 小说三要素](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/10_chn_novel_three_elements.png)：`具体事件意象`；[#12 二次函数](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/12_math_quadratic_function.png)：`实际建模求解`；[#50 矛盾观](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/50_pol_dialectical_contradiction.png)：`具体矛盾案例分析`。
  - **逻辑荒谬的 `例如` 归类**：
    - [#01 水的三态变化](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/01_sci_water_three_states.png)：`海洋蒸发与降水 —例如→ 人类活动`（人类活动不是海洋蒸发与降水的例子！）；
    - [#02 绿色植物生长](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/02_sci_plant_growth_organs.png)：`传粉与受精 —例如→ 种子萌发`（时序后继被当成了举例！）；
    - [#07 文言文语法](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/07_chn_classical_chinese_grammar.png)：`一词多义 —例如→ 语境定词义`（方法被当成了例子！）；
    - [#40 两次工业革命](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/40_hist_two_industrial_revolutions.png)：`全球格局与国际分工 —例如→ 殖民体系与国际分工`（大类重复）。
- **代码根因定位**：[prompts.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/prompts.py#L149) 仅写了一句“1-3 个具体实例（`node_type='example'`）”，既未禁止“实例/示例/案例”等占位词，也未在 [validator.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/validator.py) 中校验实例的具体性。

---

#### 问题 12（P0）：严重的「学段错配 / 学术黑话化」、焦点核心词缺失与 11 处学科事实错误
这一问题直接决定概念图能否真正用于**中小学课堂教学**，在人工逐图阅览中暴露最为突出：

1. **严重的学段拔高与「学术黑话化」（65 个概念含 `体系/机制/整合/建构/框架/耦合/闭环/维度` 等抽象套壳词）**：
   - **小学题目生成大学/高中专业术语**：
     - [#02 小学科学·绿色植物](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/02_sci_plant_growth_organs.png)：出现 `源库关系`、`维管运输`、`激素信号`、`物质能量代谢`，不见小学生应学的 `根/茎/叶/花/果实/种子`；
     - [#03 小学科学·食物链](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/03_sci_food_chain_ecosystem.png)：出现 `营养结构`、`网络复杂性`、`冗余路径`、`负反馈调节`、`枯落物分解`，却连最核心的 **`生产者 / 消费者 / 分解者`** 都没有；
     - [#04 小学科学·简单机械](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/04_sci_simple_machines.png)：满屏 `机械利益`、`机械利益边界`、`功的原理`，题目问的 **`杠杆`** 居然不是主概念；
     - [#05 小学科学·月相与日食月食](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/05_sci_moon_phases_eclipses.png)：引入天体力学专业词 `黄白交角`、`食季与食限`、`沙罗周期`；
     - [#17 小学英语·四种基本时态](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/17_eng_four_basic_tenses.png)：满屏 `时态系统与时间维度`、`动词形态变化机制`，**零英文动词变形与例句**。
   - **初中题目生成大学本科/专业课术语**：
     - [#23 初中物理·凸透镜成像](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/23_phy_convex_lens_imaging.png)：出现大学几何光学的 `薄透镜近似`、`近轴光线`、`像差`，却完全没画出初中必考的 **`u > 2f / f < u < 2f / u < f`** 与实像虚像规律；
     - [#32 初中生物·血液循环与呼吸](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/32_bio_blood_circulation_respiration.png)：出现医学院生理学词汇 `通气/血流匹配`、`碳酸氢盐运输`、`化学感受器`、`呼吸膜结构`；
     - [#47 初中道法·宪法与公民权义](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/47_civ_constitution_rights_duties.png)：满屏法学研究生黑话 `制宪权`、`规范位阶`、`合宪性审查`、`规范互构性`、`价值同源性`，毫无初中生熟悉的公民权利义务实例。
2. **焦点问题明确点名的核心概念被「抽象改写或彻底遗漏」**：
   - [#06 记叙文六要素](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/06_chn_narrative_six_elements.png)：**时间、地点、人物、起因、经过、结果一个没出现**，全被偷换成空洞的 `六要素叙事框架 → 事件要素配置 → 事实基础`；且 `中心思想` 一词在 3 个概念盒中反复出现（`记叙文中心思想表达` / `中心思想凝聚` / `中心思想凸显`），小学语文题还配了初中课文 `《背影》`。
   - [#19 非谓语动词](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/19_eng_non_finite_verbs.png)：焦点问题问「不定式、动名词和分词」，但 **`分词` 整张图彻底消失**！
   - [#33 光合作用与细胞呼吸](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/33_bio_photosynthesis_respiration.png)：正图中连 **`光合作用`** 和 **`细胞呼吸`** 两个核心节点框都不存在！
   - [#39 中国近代化探索](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/39_hist_china_modernization_path.png)：课标核心事件名 `洋务运动`、`戊戌变法`、`辛亥革命`、`新文化运动` 全部被改写成抽象短语。
   - **理科缺公式、英语缺例句**：[#12 二次函数](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/12_math_quadratic_function.png) 无解析式公式、[#17](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/17_eng_four_basic_tenses.png)/[#19](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/19_eng_non_finite_verbs.png)/[#20](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/20_eng_three_major_clauses.png) 几乎全中文谈语法、零英文例句。
3. **人工逐图检出的 11 处明确学科事实与因果倒置错误（教学红线）**：

| 题号与图链接 | 学科 | 图中错误命题 | 学科事实纠错 |
| :--- | :--- | :--- | :--- |
| [#05](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/05_sci_moon_phases_eclipses.png) | 小学科学 | `日照半球 —决定→ 本影与半影`；`朔望月周期 —调节→ 沙罗周期` | 日月食本影/半影由光源与遮挡体几何位置决定，与月球日照半球无关；沙罗周期是朔望月、交点月、近点月的最小公倍数，非“调节”关系 |
| [#18](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/18_eng_passive_object_clause.png) | 初中英语 | `复合宾语被动转换 —制约→ that引导宾语从句` | 幻觉跨链：复合宾语被动转换与 `that` 引导宾语从句无语法制约关系 |
| [#26](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/26_phy_electromagnetic_induction.png) | 高中物理 | `右手定则 —判定→ 感应电流磁场` | 混淆核心物理定则：判定电流磁场方向应为**安培定则（右手螺旋定则）**，右手定则用于判定导体切割磁感线的感应电流方向 |
| [#28](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/28_chem_mass_conservation_equations.png) | 初中化学 | `原子种类不变 —约束→ 化学计量数`；`原子数目不变 —决定→ 质量比` | 对应关系写反：**原子数目不变**决定配平（化学计量数），**原子质量（相对原子质量×计量数）**决定质量比 |
| [#30](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/30_chem_equilibrium_le_chatelier.png) | 高中化学 | `温度与催化剂效应 —改变→ 温度对平衡常数的影响` | 典型高中化学易错红线：**催化剂不改变化学平衡常数 $K$**，把温度与催化剂绑在同一个概念盒再连向平衡常数会造成严重概念误导 |
| [#33](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/33_bio_photosynthesis_respiration.png) | 高中生物 | `ATP与NADPH/NADH循环 —在光反应与呼吸链间循环再生→ CO₂与O₂循环` | 生物学事实错误：ATP/NADPH 是能量与还原力载体，并不“循环再生”$\text{CO}_2$ 与 $\text{O}_2$ 循环 |
| [#41](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/41_hist_ming_qing_transformation.png) | 高中历史 | `明清社会转型困境 —受制于→ 商品经济发展` | 为强凑 1:N 共享连接词，将推动转型的正面因素（商品经济发展）与阻碍因素（闭关锁国、君主专制）一并归入 `受制于`，导致历史逻辑颠倒 |
| [#42](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/42_geo_earth_rotation_revolution.png) | 初中地理 | `四季更替 —反馈影响→ 五带划分`；`太阳高度角 —调节→ 昼夜长短变化`；`运动耦合效应 —生成→ 地方时与时区 / 地转偏向力` | 三连科学错误：四季与五带为并列结果非反馈关系；太阳高度角不调节昼夜长短；地方时与地转偏向力仅由**地球自转**产生，非自转公转耦合 |
| [#43](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/43_geo_china_terrain_climate_rivers.png) | 初中地理 | `阶梯地势对气流的阻挡 —驱动→ 青藏高原隆起` | **180° 因果倒置**：是青藏高原隆起造就了阶梯地势阻挡气流，而非气流阻挡驱动青藏高原隆起 |
| [#44](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/44_geo_atmospheric_circulation_climate.png) | 高中地理 | `气压带风带季节移动 —驱动→ 太阳直射点移动` | **180° 因果倒置**：是太阳直射点季节移动驱动气压带风带移动 |
| [#45](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/45_geo_endogenic_exogenic_landforms.png) | 高中地理 | `地表形态塑造 —决定于→ 沉积作用`（与 `外力作用` 并列 L1） | 层级归属错误：`沉积作用` 属于 `外力作用` 下位过程，与风化、侵蚀、搬运同级，不应拔高至与外力作用并列 |

- **代码根因定位**：
  1. [prompts.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/prompts.py#L140-L154) 缺乏**学段/受众识别约束**（小学/初中/高中用词标准），且反复强调“出版级”专业学术基调，诱导模型放弃课标术语改写学术黑话；
  2. [pipeline.py](file:///c:/Users/Administrator/Desktop/concept%20map/MindGraph-main/agents/novak_concept_map/pipeline.py#L96) 默认 `always_run_semantic_audit = False`，全量 50 次中 **44 次（88%）完全未触发 Stage 5 语义审查**（仅 6 次因结构报错被动触发），因此命题顺读逻辑、学科事实正确性、因果箭头方向完全处于**零审核裸奔状态**！

---

## 三、全部 50 题逐题评测明细总表

> 列说明：`C/P/XL` = 概念数/命题数/交叉连接数；`AR(zoom)` = 渲染宽高比（画布缩放倍数）；`标题偏` = 焦点问题相对根节点的水平像素偏移（正值向右）；`叠字(原→终)` = 原始导出重叠数 → 交互守卫后重叠数；`穿模` = 连线穿透无关节点/连接词数；`交叉` = 真实 DOM 连线交叉数。

| 题号 | 学段学科 | 焦点问题 | C/P/XL | Novak分 | Critic轮 | AR (zoom) | 标题偏 | 叠字(原→终) | 穿模 | 交叉 | 人工阅图核心问题摘录 |
| :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| [01](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/01_sci_water_three_states.png) | 小学科学 | 水的三态变化受哪些条件影响，又是如何在自然界中相互转化的？ | 18/20/3 | 71 | 0 | 2.07 (1.27x) | +116 | 0→0 | 5 | 4 | `海洋蒸发与降水→例如→人类活动` 逻辑荒谬且穿两框 |
| [02](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/02_sci_plant_growth_organs.png) | 小学科学 | 绿色植物生长需要哪些条件，各器官如何协同完成生长与繁殖？ | 18/20/3 | 66 | 0 | 3.38 (0.97x) | +114 | 0→0 | 0 | 1 | 极扁（L2 挤 11 节点）；大学术语（源库关系）；`传粉受精→例如→种子萌发`错类 |
| [03](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/03_sci_food_chain_ecosystem.png) | 小学科学 | 生态系统中的食物链与食物网如何维持生态平衡？ | 18/20/3 | 72 | 0 | 1.71 (1.34x) | -18 | 0→0 | 0 | 1 | 版面较佳；学段拔高（缺失生产者/消费者/分解者） |
| [04](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/04_sci_simple_machines.png) | 小学科学 | 杠杆、滑轮和斜面等简单机械是如何帮助人们省力或改变用力方向的？ | 18/20/3 | 72 | 0 | 2.35 (1.12x) | +120 | **2→0** | **7** | **6** | 左侧连线大打结穿框；14 处连接词复读目标词；原始导出 83.6px 叠字；无杠杆主干 |
| [05](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/05_sci_moon_phases_eclipses.png) | 小学科学 | 月相变化以及日食、月食是如何由日地月三者的相对运动产生的？ | 18/20/3 | 74 | 0 | 1.65 (1.30x) | +117 | **1→0** | 0 | 2 | 科学错误（`日照半球→决定→本影与半影`）；超出小学难度（沙罗周期） |
| [06](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/06_chn_narrative_six_elements.png) | 小学语文 | 记叙文的六要素与写人叙事手法如何共同表达文章的中心思想？ | 16/19/3 | 75 | 0 | 1.39 (1.08x) | +116 | 0→0 | 0 | 2 | 六要素完全缺失；“中心思想”在 3 节点重复；配初中篇目《背影》 |
| [07](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/07_chn_classical_chinese_grammar.png) | 初中语文 | 文言文中的实词、虚词与特殊句式如何影响句意理解与翻译？ | 18/20/3 | 71 | 0 | 2.39 (1.10x) | +110 | 0→0 | 1 | 3 | `细分为` 重复 9 次；`一词多义→例如→语境定词义`错类；无文言实词虚词实例 |
| [08](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/08_chn_argumentative_essay.png) | 初中语文 | 议论文的论点、论据和论证方法如何构成严密的说理结构？ | 18/24/3 | 69 | 0 | 2.78 (1.18x) | +107 | 0→0 | 0 | 1 | 扁平画布；右下角无谓 X 交叉；零实例；过多抽象套壳词 |
| [09](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/09_chn_classical_poetry_imagery.png) | 高中语文 | 中国古典诗词如何通过意象、意境与表现手法传达诗人情感？ | 18/20/3 | 72 | 0 | 1.92 (1.30x) | +109 | 0→0 | 0 | 2 | 省略号填空连接词（`为……提供意象素材`、`拓展……的审美空间`复读） |
| [10](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/10_chn_novel_three_elements.png) | 高中语文 | 小说中的人物、情节与环境三要素如何相互作用以揭示主题？ | 17/19/3 | 70 | 0 | 1.68 (1.30x) | +111 | 0→0 | 0 | 0 | 视觉清透零交叉；假实例（`具体事件意象`） |
| [11](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/11_math_fractions_operations.png) | 小学数学 | 分数的意义、基本性质与通分约分如何支撑分数的四则运算？ | 18/21/3 | 73 | 0 | 1.94 (1.30x) | +109 | 0→0 | 2 | 3 | 2 个假实例（`异分母加减示例`/`分数乘除示例`）；`生成` 6 次；根下 `决定于` 倒置 |
| [12](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/12_math_quadratic_function.png) | 初中数学 | 二次函数的解析式、图像特征与最值性质之间存在怎样的内在联系？ | 18/20/3 | 66 | 0 | **3.68** (0.89x) | +117 | 0→0 | 3 | 3 | 极扁画布（L2 挤 11 节点）；底部交叉穿模；假实例（`实际建模求解`）；缺公式 |
| [13](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/13_math_congruent_similar_triangles.png) | 初中数学 | 全等三角形与相似三角形的判定定理、性质及几何证明思路有何异同？ | 18/20/3 | 74 | 0 | 1.36 (1.30x) | +123 | 0→0 | **9** | 1 | **全量穿模冠军（9 处）**；底排 4 个全为假实例（`AA/SAS判定实例`等） |
| [14](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/14_math_derivatives_applications.png) | 高中数学 | 导数如何用来研究函数的单调性、极值、最值与切线方程？ | 18/20/3 | 73 | 0 | 1.95 (1.30x) | +104 | 0→0 | 0 | 2 | 3 个全为假实例（`切线斜率/单调性/优化实例`）；中部交叉 |
| [15](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/15_math_solid_geometry_relations.png) | 高中数学 | 立体几何中点、线、面之间的平行与垂直关系如何相互转化与证明？ | 18/24/3 | 76 | 0 | 1.64 (1.21x) | +119 | **1→0** | **4** | 1 | 连线直穿 `驱动` 与 `落实为`；原始导出叠字；底部复读 `在正方体模型中具体化→正方体模型` |
| [16](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/16_math_conditional_probability.png) | 高中数学 | 条件概率、全概率公式与常见离散型随机变量分布之间有何联系？ | 18/20/3 | 65 | 0 | 2.86 (1.15x) | +113 | 0→0 | 2 | 1 | `全概率公式` 成孤立死胡同；扁平画布；零实例；超纲大学术语（混合分布等） |
| [17](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/17_eng_four_basic_tenses.png) | 小学英语 | 英语中一般现在时、现在进行时、一般过去时和一般将来时如何通过动词变化区分？ | 18/21/4 | 82 | 0 | 1.98 (1.30x) | +107 | 0→0 | 2 | 3 | **`生成` 重复 11 次**；假实例（`典型例句对比`）；零英文动词；严重学段拔高；标题断词 |
| [18](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/18_eng_passive_object_clause.png) | 初中英语 | 英语的被动语态与宾语从句在句型结构、时态呼应和语序上有哪些核心规则？ | 18/20/3 | 72 | 0 | 2.21 (1.19x) | +120 | 0→0 | 2 | 0 | `核心生成` 重复 8 次；幻觉跨链（`复合宾语被动转换→制约→that引导宾语从句`） |
| [19](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/19_eng_non_finite_verbs.png) | 高中英语 | 英语中不定式、动名词和分词等非谓语动词在句中分别承担什么语法功能？ | 18/20/3 | 72 | 0 | 2.74 (0.96x) | +127 | 0→0 | 3 | **6** | 右侧跨链大打结（6 交叉 3 穿模）；核心词 **`分词` 完全缺失**；`驱动` 8 次 |
| [20](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/20_eng_three_major_clauses.png) | 高中英语 | 定语从句、名词性从句与状语从句在引导词选择和句子功能上如何区分？ | 18/21/4 | 79 | 0 | **3.68** (0.89x) | +126 | 0→0 | 0 | 1 | 极扁画布（L2 挤 10 节点）；2 个元标签实例；无真实英文例句 |
| [21](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/21_phy_buoyancy_archimedes.png) | 初中物理 | 浮力产生的原因是什么，阿基米德原理与物体浮沉条件之间有何关系？ | 17/19/3 | 72 | 0 | 1.10 (1.30x) | +119 | 0→0 | 1 | 0 | 比例紧凑；中部连线擦穿 `依据`；`浮力来源` 错挂在 `浮力计算` 下 |
| [22](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/22_phy_ohm_law_circuits.png) | 初中物理 | 欧姆定律如何联系电流、电压和电阻，并在串并联电路分析中发挥作用？ | 17/21/4 | 84 | 0 | 1.49 (1.30x) | +124 | 0→0 | 1 | 4 | 右下角 4 处密集交叉 + 穿词 `化简为`；2 个假实例（`串联分压/并联分流实例`） |
| [23](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/23_phy_convex_lens_imaging.png) | 初中物理 | 凸透镜成像规律如何随物距变化，并应用于照相机、投影仪和放大镜？ | 17/20/4 | 83 | 0 | 1.64 (1.30x) | +121 | 0→0 | 3 | 1 | `例如→照相机` 穿心 `像距与像大小演变`；生造词 `随动于`；超纲光学词且缺 `u/f` 规律 |
| [24](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/24_phy_newton_laws_dynamics.png) | 高中物理 | 牛顿三大运动定律如何连接受力分析与运动学规律来解决动力学问题？ | 18/19/2 | 65 | 0 | 1.73 (1.08x) | +124 | **1→0** | 1 | 1 | `动力学综合求解→依托于` 穿心 `F=ma 瞬时关系` 框；原始导出轻微叠字 |
| [25](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/25_phy_work_energy_conservation.png) | 高中物理 | 功、动能定理、机械能守恒定律与能量守恒之间存在怎样的逻辑关系？ | 18/21/4 | 84 | 0 | 2.32 (1.13x) | +120 | **3→0** | 1 | 0 | **8 处连接词复读目标词**；**原始导出 3 处重度叠字（105px）**；直穿 `保守力做功条件` |
| [26](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/26_phy_electromagnetic_induction.png) | 高中物理 | 法拉第电磁感应定律与楞次定律如何共同决定感应电动势与感应电流的方向和大小？ | 17/19/5 | 91 | 1 | 1.80 (1.30x) | +105 | 0→0 | 0 | 0 | **物理定则混淆**（右手定则 vs 安培定则）；`法拉第定律` 成死胡同；`由` 缺动词 |
| [27](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/27_chem_acid_base_salt_metathesis.png) | 初中化学 | 酸、碱、盐的化学性质与复分解反应的发生条件之间有怎样的规律？ | 18/19/2 | 62 | 0 | 1.84 (1.30x) | +120 | 0→0 | 1 | 0 | 2 处长连接词复读目标词；左下方交叉穿线；版面整体较整洁 |
| [28](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/28_chem_mass_conservation_equations.png) | 初中化学 | 质量守恒定律的微观实质是什么，如何指导化学方程式的书写与计算？ | 17/19/3 | 71 | 0 | 1.74 (1.30x) | +122 | 0→0 | 3 | **5** | **化学事实写反**（种类/数目对应配平与质量比颠倒）；`例如→密闭容器实验` 穿心 `误差判断` |
| [29](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/29_chem_redox_electron_transfer.png) | 高中化学 | 氧化还原反应的本质是什么，化合价升降与电子转移如何配平并判断氧化性还原性？ | 18/20/3 | 72 | 0 | 2.18 (1.20x) | +107 | **1→0** | **5** | 1 | `例如→铁生锈` 穿心 `金属冶炼`；多线直穿 `生成`；12–13 字超长连接词引发原始叠字 |
| [30](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/30_chem_equilibrium_le_chatelier.png) | 高中化学 | 温度、压强和浓度等因素如何依据勒夏特列原理影响化学反应速率与化学平衡移动？ | 17/19/3 | 70 | 0 | 1.93 (1.30x) | +110 | 0→0 | **6** | 0 | **3 处直穿概念盒**（跨三层线形成“裸箭头”假象）；**化学错误**（催化剂绑温度改变 $K$） |
| [31](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/31_chem_galvanic_electrolytic_cells.png) | 高中化学 | 原电池与电解池在能量转化、电极反应和离子移动方向上有何异同？ | 18/20/3 | 66 | 1 | **3.41** (0.96x) | +118 | 0→0 | 0 | 0 | 极扁画布（L2 挤 10 节点）；根节点滥用 `决定于`；无交叉穿模 |
| [32](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/32_bio_blood_circulation_respiration.png) | 初中生物 | 人体的血液循环系统如何与呼吸系统协同完成氧气和二氧化碳的气体交换？ | 18/20/3 | 65 | 0 | **3.04** (0.99x) | +126 | 0→0 | 2 | 1 | 极扁；横向跨链直穿 `体循环路径` 和 `血红蛋白运输`；大学医学术语；零实例 |
| [33](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/33_bio_photosynthesis_respiration.png) | 高中生物 | 光合作用与细胞呼吸在场所、物质变化和能量转换上如何相互联系？ | 18/20/3 | 66 | 0 | 2.34 (1.29x) | +119 | **1→0** | 0 | 1 | **缺失 `光合作用`/`细胞呼吸` 节点**；生物事实错误（ATP 循环再生 CO₂）；原始叠字 |
| [34](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/34_bio_meiosis_mendel_genetics.png) | 高中生物 | 减数分裂中染色体的行为变化如何解释孟德尔遗传定律与伴性遗传？ | 17/19/3 | 71 | 0 | 2.29 (1.15x) | +121 | **1→0** | 3 | 1 | 直穿 `性染色体组成差异` 框；单主语误用 `共同决定`；概念盒过长（13 字）；原始叠字 |
| [35](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/35_bio_central_dogma_dna.png) | 高中生物 | 遗传信息如何通过DNA复制、转录和翻译实现从基因到蛋白质的中心法则？ | 18/20/3 | 72 | 0 | 2.07 (1.27x) | +122 | 0→0 | **4** | **8** | **`mRNA→作为模板指导→翻译` 走廊线横扫半图**（8 交叉 4 穿模） |
| [36](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/36_bio_neuro_humoral_immune.png) | 高中生物 | 神经调节、体液调节与免疫调节如何共同构成内环境稳态的调节网络？ | 17/20/4 | 83 | 0 | 1.36 (1.30x) | +126 | 0→0 | 0 | 1 | **全量最佳标杆之一**：构图饱满、实例恰当，仅双向边有 1 处小交叉 |
| [37](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/37_hist_shang_yang_qin_unification.png) | 初中历史 | 商鞅变法的主要措施如何推动秦国富国强兵并最终实现统一六国？ | 18/25/8 | **131** | 1 | 1.61 (1.08x) | +114 | 0→0 | **6** | **11** | **全量最典型反例**：最高 Novak 分却有 **11 交叉 + 6 穿模 + 2 个 L1 空壳死胡同** |
| [38](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/38_hist_silk_road_exchange.png) | 初中历史 | 陆上与海上丝绸之路的开通如何促进古代中外经济贸易与文化交流？ | 18/21/3 | 73 | 0 | 1.51 (1.30x) | +119 | 0→0 | 3 | 1 | 多条跨层线直穿 `宗教传播`、`沿线政权政策` 框及 `驱动` 文字 |
| [39](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/39_hist_china_modernization_path.png) | 初中历史 | 中国近代化探索中洋务运动、戊戌变法、辛亥革命与新文化运动如何层层递进？ | 18/20/3 | 73 | 0 | 2.42 (1.08x) | +117 | 0→0 | 0 | 0 | 视觉极佳、实例扎实；课标事件名被抽象改写；`以指导思想` 等残缺连接词 |
| [40](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/40_hist_two_industrial_revolutions.png) | 高中历史 | 两次工业革命的技术突破如何推动资本主义世界市场形成与社会结构变革？ | 17/19/3 | 70 | 0 | 2.29 (1.15x) | +127 | 0→0 | 0 | 1 | 视觉整洁；生造词 `驱动于`；`例如→殖民体系与国际分工` 非具体实例且重复 |
| [41](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/41_hist_ming_qing_transformation.png) | 高中历史 | 明清时期君主专制强化、商品经济发展与闭关锁国政策如何导致社会转型困境？ | 18/21/2 | 63 | 0 | 1.56 (1.30x) | +118 | 0→0 | 1 | 0 | `例如→广州十三行` 穿心一框；`转型阻滞` 空壳死胡同；`受制于→商品经济发展` 逻辑反 |
| [42](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/42_geo_earth_rotation_revolution.png) | 初中地理 | 地球自转与公转运动如何导致昼夜交替、四季更替与五带划分？ | 18/20/3 | 71 | 0 | 1.95 (1.30x) | +112 | 0→0 | 0 | 1 | **三处地理事实错误**（四季反馈五带、太阳高度角调节昼夜、地方时错归耦合）；`温带` 层级错落 |
| [43](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/43_geo_china_terrain_climate_rivers.png) | 初中地理 | 中国的三大阶梯地形、季风气候与主要外流河内流河分布之间有何相互影响？ | 18/20/4 | 83 | 1 | 2.19 (1.20x) | +122 | 0→0 | 0 | 1 | **180° 因果倒置**（`阶梯地势对气流的阻挡→驱动→青藏高原隆起`）；11 字整句概念盒 |
| [44](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/44_geo_atmospheric_circulation_climate.png) | 高中地理 | 气压带风带的季节移动与海陆热力性质差异如何共同塑造世界主要气候类型？ | 17/20/5 | 99 | 1 | 1.26 (1.08x) | +120 | 0→0 | 0 | 1 | 版面比例最佳之一；**180° 因果倒置**（`气压带风带季节移动→驱动→太阳直射点移动`） |
| [45](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/45_geo_endogenic_exogenic_landforms.png) | 高中地理 | 内力作用与外力作用如何通过板块运动、风化侵蚀与沉积共同塑造地表形态？ | 18/21/4 | 82 | 0 | 1.90 (1.30x) | +120 | 0→0 | **4** | 3 | **`板块运动→驱动` 被甩到最左侧横扫全图**；`沉积作用` 错与 `外力作用` 并列 L1 |
| [46](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/46_geo_agriculture_industry_location.png) | 高中地理 | 自然条件与社会经济因素如何共同决定农业区位选择与工业集聚分散？ | 18/20/3 | 72 | 0 | 2.14 (1.23x) | +122 | **1→0** | 3 | 1 | 顶层 L0→L1 即交叉；`工业集聚与分散→表现为→工业集聚区` 穿心 `政策与地租`；原始叠字 |
| [47](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/47_civ_constitution_rights_duties.png) | 初中道法 | 宪法为何具有最高法律效力，公民的基本权利与基本义务之间有何统一关系？ | 18/20/3 | 65 | 0 | **3.01** (1.00x) | +123 | 0→0 | 0 | 1 | 极扁画布；严重学段拔高（法学研究生术语）；零实例 |
| [48](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/48_pol_socialist_market_economy.png) | 高中政治 | 社会主义市场经济体制中市场决定性作用与政府宏观调控如何有机结合？ | 18/20/3 | 60 | 0 | **5.48** (0.71x) | +126 | 0→0 | 0 | 1 | **全量最扁纪录（AR=5.48，L2 挤 13 个节点，缩放 0.71x 字极小）**；零实例 |
| [49](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/49_pol_peoples_congress_democracy.png) | 高中政治 | 人民代表大会制度、政党制度与基层群众自治如何保障全过程人民民主？ | 17/19/6 | **100** | 1 | 2.60 (1.01x) | +127 | 0→0 | 2 | 1 | **重大结构缺陷**：`政党制度` 与 `基层群众自治` 与根节点彻底断连；曾泄露 `"提供能量给"` |
| [50](file:///c:/Users/Administrator/Desktop/concept%20map/eval_50_runs/images/50_pol_dialectical_contradiction.png) | 高中政治 | 唯物辩证法的矛盾同一性与斗争性、普遍性与特殊性如何指导具体问题具体分析？ | 18/20/3 | 77 | 0 | 1.62 (1.08x) | +111 | 0→0 | **6** | 1 | 6 处穿模（穿心 `对立统一推动发展` 与 `主要矛盾与次要矛盾`）；假实例（`具体矛盾案例分析`） |

---

## 四、后续优化优先级路线图建议（供确认，当前未改代码）

### P0（必须优先根治的高影响缺陷）
1. **消灭跨层穿模（治本 60% 图的 96 处穿模）**：
   - 在 `layout_engine.py` 为所有 `|ΔL| ≥ 2` 的跨层边引入 **Sugiyama 虚拟通道节点（dummy nodes）** 预留横向安全走廊，或在 `CurvedEdge.vue` / `layout_engine.py` 对无法避免障碍的跨层边/走廊边支持避障折线或轻弧绕行；同时为 `_pick_collinear_phrase_box` 增加**线段-无关节点盒相交检测**。
2. **修复焦点问题居中偏移（一劳永逸修复 98% 的图）**：
   - 修正 `layout_engine.py` 中 `FOCUS_NODE_ID` 宽度估算（与 `ConceptNode.vue` 实际渲染宽度对齐），并在 `novakOverlapGuard.ts` 中基于实测 DOM 宽度强制 `focus-question` 相对 `root` 水平居中。
3. **修复 `/export-render` 导出叠字（根治 18% 导出乱码图）**：
   - 同步放大后端 `layout_engine.py` 长连接词宽度估算（取消导致缩宽的 `max_width=200` 折行误判），并在 `ExportRenderPage.vue` 导出定稿前对 Novak 概念图显式运行 `applyNovakMeasuredOverlapGuard()`。
4. **堵住结构校验漏洞（根治 #49 断连子树与 #37 高分烂图）**：
   - 在 `validator.py` 中增补：① **从 `root_concept_id` 出发的有向可达性校验**（拦截悬浮子树）；② **Level-1 节点非空壳校验**（禁止 0 出度死胡同分支）；③ **跨链数软上限（如超过 4 条不再无限加分并警告）**，阻止 Critic 把主干边批量转跨链刷分。
5. **消除学科事实与因果倒置错误 + 严禁假实例**：
   - 将轻量级 **学科事实与因果方向审查（Semantic & Pedagogical Audit）** 纳入默认流水线（或专门针对动态因果箭头方向与中小学课标事实做一次低成本校验）；在 Prompt 与 `validator.py` 中双端封杀「XX实例 / XX示例 / XX案例分析 / 典型例句」类假实例占位词。

### P1（显著提升中小学教学可用性与美观度）
6. **引入中小学学段自适应与核心词保底机制**：
   - 在 Stage 1 自动识别学段（小学 / 初中 / 高中 / 大学通用）并下发对应的术语难度约束（禁止向小学/初中塞入大学学术黑话），强制保留焦点问题中点名的核心学科概念（如记叙文六要素、分词、光合/呼吸、课标公式与英文例句）。
7. **治理单层过度扁平（消灭 AR=5.48 扁长图）**：
   - 在 Stage 2 Prompt 与 `validator.py` 中约束单层最大概念数（如 `L2 ≤ 7`、鼓励拆深至 4–5 层），并在 `layout_engine.py` 中对宽行增加紧凑折行或错层布局策略。
8. **整治连接词套话泛滥与复读机现象**：
   - 在 `validator.py` 增加「同图单一连接词重复次数上限（如 ≤ 3，排除 1:N 共享折叠后的同一短语）」与「连接词不得包含目标概念完整词（防同义反复）」检测；移除 Stage 4 中硬编码的生物词 `"提供能量给"`，避免跨学科污染。

### P2（体验打磨与工程指标对齐）
9. **强化交叉最小化算法**：升级 `layout_engine.py` 为多轮全行重排 / 小规模分支全排列（4 分支仅 `4! = 24` 种）+ 双向边对称分开，消除如 #46 顶层 L0→L1 交叉、#08 底部无谓 X 交叉及 #36 双向边交叉。
10. **对齐后端与前端交叉统计口径**：在 `_align_one_to_one_phrases_on_rays` 与走廊放置完成后再计算 `crossing_count` 并增加 `piercing_count` 指标，使质量监控指标与人眼真实所见一致。
