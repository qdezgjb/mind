# 04. 工程开发基础：数据模型（JSON / XMILE）、图论约束与环形布局引擎

本文件将因果循环图（CLD）的系统动力学规范转化为可直接用于后端代码实现的**中间表示（`CausalLoopIR`）**、**开放格式互转（OASIS XMILE / Vensim）**、**确定性校验器规则**以及**专为有向闭环设计的自动布局与弧线路由算法**。

---

## 1. 为什么概念图的“二分图 + Sugiyama 分层”不能直接复用？

在架构设计之初，必须清醒区分**概念图**与**因果循环图**在数据结构与图论布局上的两大本质差异：

| 对比项 | 诺瓦克概念图（`concept_map`） | 因果循环图（`causal_loop_diagram`） |
| :--- | :--- | :--- |
| **边模型** | **二分图**（Concept → LinkingPhraseNode → Concept），用于 1:N / N:1 共享长连接词 | **有向符号多重图（Signed Directed Graph）**：变量间直接用弯曲弧线连接，边属性为轻量符号（`polarity: "+" | "-"`、`has_delay: bool`、`mechanism_note`），极少需要独立连接词节点 |
| **环路性质** | 主干必须**无环（DAG）**；环路是错误 | **环路是主角！** 每个核心变量应至少位于 1 个闭合有向环中 |
| **Sugiyama 布局表现** | 极其契合（自上而下清晰分层） | **严重破坏美感**：Sugiyama 会强行做 Feedback Arc Set 拆环，将反馈边拉成怪异的长折返线，完全看不出圆形循环结构，也找不到回路几何中心来放 `R/B` 环标 |
| **额外专属画布元素** | 焦点问题横幅 + 概念框 + 无框连接词 | 动态问题横幅 + 中性变量节点 + **外凸圆弧因果边（带极性徽标 & `||` 延迟双斜杠）** + **独立可定位的回路中心徽章节点（`R1 / B1` + 顺/逆时针环标 + 故事短名）** |

---

## 2. 推荐的核心中间表示：`CausalLoopIR` JSON Schema

完整样例参见 [`../examples/sample_cld_spec.json`](../examples/sample_cld_spec.json)。推荐后端使用 Pydantic v2 定义如下核心结构：

```jsonc
{
  "schema_version": "1.0",
  "diagram_type": "causal_loop_diagram",
  "meta": {
    "title": "全球变暖中的气候正负反馈",
    "dynamic_question": "为什么全球变暖突破临界点后容易自我加速？",
    "domain": "高中地理 / 环境科学",
    "language": "zh",
    "archetype": "limits_to_growth_or_runaway", // 可选：识别的系统基模 ID
    "polarity_display_mode": "plus_minus",      // "plus_minus" (+ / -) | "same_opposite" (同 / 反)
    "loop_badge_style": "rb",                   // "rb" (R/B) | "plus_minus" (Vensim圆弧+/-) | "metaphor_icons" (雪球/天平)
    "node_style_preset": "kumu_card"            // "kumu_card" (教学圆角卡片) | "vensim_borderless" (学术无框纯文本)
  },
  "variables": [
    {
      "id": "v1",
      "label": "全球平均气温",
      "role": "core",          // "core"(核心目标变量) | "endogenous"(环内变量) | "exogenous"(外生输入/政策杠杆)
      "unit_hint": "°C",       // 可选：量纲/程度提示，帮助校验“可增可减”
      "initial_level": 0.5     // 供前端 Loopy 式定性推演使用 (0.0 ~ 1.0)
    }
  ],
  "links": [
    {
      "id": "l1",
      "source": "v1",
      "target": "v2",
      "polarity": "-",          // 严格枚举："+" | "-"
      "has_delay": false,       // true 时在线中段绘制双斜杠 ||
      "delay_type": "none",     // "none" | "physical" | "transactional" | "informational" | "perceptual" (Daniel Kim 四类滞延)
      "delay_label": "",        // 可选：如 "数年~数十年"
      "mechanism": "气温升高加速海冰与积雪融化，降低地表反照率", // 悬停详情 & 自动评分依据
      "strength": 1.0           // 可选：定性推演权重 (0.5 ~ 1.5)
    }
  ],
  "loops": [
    {
      "id": "R1",
      "loop_type": "R",         // 由后端 Johnson 环路 + 奇偶校验确定性计算覆盖，严禁信任 LLM 手填！
      "name": "冰雪反照率放大",   // 3–8 字通俗故事名
      "node_ids": ["v1", "v2", "v3"],
      "link_ids": ["l1", "l2", "l3"],
      "direction": "clockwise", // 由布局后的环路顶点有向面积（Shoelace 公式）自动决定！
      "bot_pattern": "exponential_growth", // 对应行为-时间曲线形态，供 BOT 联动小图与基模向导使用
      "story": "气温升高使冰雪融化、地表反照率下降，吸收更多太阳辐射，进一步推高气温。"
    }
  ]
}
```

### 2.1 OASIS XMILE v1.0 兼容导出（对标 CXL 之于概念图）
- 如同概念图支持导出 IHMC `.cxl` 打开 CmapTools，因果循环图可将 `CausalLoopIR` 一键导出为 **OASIS XMILE v1.0（`.stmx` / `.xmile`）** 视图文件（`<variables><aux>` + `<views><view><connector polarity="+">`），无缝导入 **Stella Architect、Vensim、CL-DIY** 等专业工具继续升级为定量存量-流量仿真模型！

---

## 3. 确定性图论校验器规则（`validator.py` 硬门控）

在进入布局与渲染前，后端使用 `NetworkX` 对 `CausalLoopIR` 执行 7 项确定性硬校验：

1. **变量中性词检测（`POLLUTED_VARIABLE_NAME`）**：正则拦截含方向词（`增加/减少/升高/下降/加剧/缓解/提升/恶化/变多/变少/increase/decrease`）或动词口号（`加强/推行/禁止`）的节点，自动触发返修或规范化建议。
2. **闭环存在性检测（`NO_FEEDBACK_LOOP`）**：运行 **Johnson 初等环路算法（`nx.simple_cycles`）**，全图至少须包含 **1 个长度为 2–6 的有效反馈闭环**（典型优质教学图包含 **2–4 个独立主环路**）。
3. **回路极性数学锁定（`LOOP_POLARITY_AUTO_SYNC`）**：对每条主环路统计负边数 $m$：偶数强制锁为 `R`，奇数强制锁为 `B`，彻底消灭 AI 标反 `R/B` 的低级错误！
4. **内生占比与连通性（`LOW_ENDOGENOUS_RATIO` / `DISCONNECTED`）**：弱连通分量必须为 1；位于至少一个闭环内的内生变量占比应 $\ge 65\%$（其余允许为 1–3 个外生驱动/政策杠杆变量）。
5. **双向平行边规范（`MUTUAL_PAIR_CURVATURE`）**：若 $A \to B$ 与 $B \to A$ 同时存在（2-节点直接反馈环），布局器必须为两条边分配**对称相反的曲率偏移**，严禁两条线重合叠在一起。
6. **规模与认知负荷限制（`SCALE_BOUNDS`）**：面向教学与可读性，强制控制 **5–16 个变量、1–5 个主展示回路**（若存在组合嵌套大环，用**最小环基 Minimal Cycle Basis** 筛选最具解释力的 2–4 个核心环路展示徽标，避免画布上塞满 10 个重叠环标！）。
7. **自环禁用（`NO_SELF_LOOP`）**：禁用 `A → A` 自环，至少通过 1 个中间机制变量展开（`A → M → A`）。
8. **物质转化循环误用预警（`MATERIAL_CYCLE_GUARD`）**：若全图所有边均缺失 `+`/`-` 极性且节点呈纯化学/物质实体序列（如水循环、碳循环、三羧酸循环）或边标签为过程动词（`分解`/`合成`/`蒸发`/`凝结`），触发结构预警，拦截“把物质循环误当 CLD 生成”的退化输出。

---

## 4. 专为因果循环图设计的自动布局引擎（Cycle-Basis Ring Layout）

这是决定因果循环图能否达到 **Vensim / Kumu / 《系统之美》插图级美感**的核心工程算法，分 5 步纯确定性执行（耗时 < 15ms）：

### Step 1：提取主环基与共享枢纽变量（Primary Cycle Selection）
- 运行 `nx.simple_cycles(G)` 枚举全部简单有向环，按**“环长短优先（3–5 节点最佳）+ 覆盖未覆盖边数最多”**贪心选出 **2–4 个核心展示回路** $\{C_1, C_2, \dots, C_k\}$。
- 识别**共享枢纽变量（Shared Hub Variables）**：同时属于 2 个及以上核心环路的节点（如《增长极限》中的核心增长量、气候反馈中的「全球平均气温」）。

### Step 2：拓扑模式匹配与圆环骨架锚定（Geometric Ring Placement）
针对最常见的 4 种 CLD 拓扑结构，直接生成出版级几何圆环骨架：
- **单环（$k = 1$）**：将 $n$ 个节点按有向环顺序均匀排布在标准椭圆/圆周上（半径 $R \approx \max(130, 38n)$ px），环标 `R1/B1` 精准居中于圆心 $(cx, cy)$。
- **双环“8 字形” / 蝴蝶结耦合（$k = 2$，最常见！对应增长极限、饮鸩止渴、舍本逐末、富者愈富）**：
  - 将共享枢纽变量（1–2 个）锚定在中央纵轴 $(0, y)$；
  - 将 $C_1$ 的其余节点沿**左侧半圆弧**展开（圆心在左），$C_2$ 的其余节点沿**右侧半圆弧**展开（圆心在右）——呈现极其经典的左右对称“双环蝴蝶结”！
- **三环“花瓣/三叶草”或线性串联（$k = 3$）**：
  - 若三环共享同一核心枢纽（如气候变暖中的「全球平均气温」连接左 R1、右 B1、下 R2），以枢纽为中心按 **120° 三叶花瓣**向外排布三个椭圆环；
  - 若呈链式接力（$C_1$ 连 $C_2$ 连 $C_3$），沿横向依次排布三个相切椭圆环。
- **四环及以上复杂网络（$k \ge 4$）**：
  - 以**环中心图（Dual Loop Graph）**用 Stress Majorization / Kamada-Kawai 先排布各环圆心位置，再将各环节点沿所属圆心圆周展开，最后用**带环圆度约束的弹簧松弛（Constrained Force Relaxation + 节点碰撞分离）**微调坐标，既保证零节点重叠，又牢牢保持每个回路的圆润轮廓！
  - **高阶多环压测基准**：参考归档样例 [`02_vensim_green_cert_power_market_cld.jpg`](../examples/images/02_vensim_green_cert_power_market_cld.jpg)（14 节点、5 个耦合调节环共享多段长主干链，并嵌套一个 2-节点对称互连环 `电力需求 ↔ 电力价格`），检验布局器在 5 环密集耦合下能否实现 0 边交叉、环心充裕。
- **外生驱动 / 政策杠杆节点与多支流汇入**：
  - 统一安置在所指向目标节点的外侧法线方向（距离约 180px），用清晰外缘箭头切向接入环内，绝不闯入任何回路内部；
  - 借鉴归档图 [`03_counterexample_tca_biochemical_cycle.jpg`](../examples/images/03_counterexample_tca_biochemical_cycle.jpg) 的**“高圆度主环 + 径向切线外生支流汇入/流出 + 侧翼独立 2-节点微循环”**构图美学，当同一主环变量接入 3+ 个外生政策/环境因素时，沿外法线扇形分组排列并以平滑切线箭头汇入，保持主环视觉洁净。

### Step 3：外凸圆弧路由（Consistent Outward-Bowed Arc Routing）
- **CLD 视觉高级感的第一秘密**：因果循环图里的每条边**必须是外凸圆弧（Circular / Quadratic Bézier Arc）**，且同一回路中所有边的弯曲方向必须**统一向外拱出**，使整条环路连成一个浑然天成的圆！
- **数学计算**：
  - 对于属于主环 $C_i$（圆心 $O_i$）的边 $u \to v$，取弦中点 $M = \frac{P_u + P_v}{2}$，沿 $\overrightarrow{O_i M}$ 的外法线方向推出控制点 $Q = M + \kappa \cdot \|P_v - P_u\| \cdot \hat{n}_{\text{out}}$（推荐曲率系数 $\kappa \in [0.18, 0.28]$）。
  - 对于双向平行边 $u \to v$ 与 $v \to u$，强制分别向左/右法线推出对称弧度，彻底零重叠！
- **起止锚点切向贴边**：连线从节点矩形/圆角框的边缘精确交点出发与抵达（类似我们概念图已调优的 `0px` 贴边算法），绝不穿过节点文字。

### Step 4：用 Shoelace 有向面积公式自动锁定回路顺/逆时针方向（100% 不画反！）
- 对每个主环路按有向边顺序取出节点屏幕坐标 $(x_0, y_0), \dots, (x_{m-1}, y_{m-1})$，计算有向面积：
  $$A = \frac{1}{2}\sum_{i=0}^{m-1}(x_i y_{i+1} - x_{i+1} y_i)$$
- 在屏幕坐标系（Y 轴向下）中：**$A > 0$ 为顺时针（`↻`），$A < 0$ 为逆时针（`↺`）**。前端 `LoopBadgeNode` 据此渲染旋转箭头，确保回路中心的旋转方向与外围箭头走向 **100% 物理一致**！

### Step 5：环标与极性/延迟标注零碰撞放置
- **回路徽标（`R1 / B1` + 故事短名）**：放置在环路顶点的**视觉质心 / 最大内切圆圆心（Pole of Inaccessibility）**，保证永远位于环路内部最宽敞的空白处，绝不压在任何边或节点上。
- **极性符号（`+` / `-`）**：放置在曲线参数 $t = 0.84$ 处并沿外法线偏移 `14px`（紧贴箭头头部外侧）。
- **时间延迟双斜杠（`||`）**：放置在曲线中点 $t = 0.50$ 处，垂直于该点曲线切线方向绘制两条间距 `5px`、长 `14px` 的清晰短杠。
