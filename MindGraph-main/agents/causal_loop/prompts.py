"""
Prompt builders for the multi-stage Causal Loop Diagram (CLD) generation pipeline.

Grounded in System Dynamics canonical conventions (Sterman 2000; Richardson 1997;
Senge 1990; Kim 1999):
- Preserves the user's exact dynamic question without distorting intent.
- Enforces neutral, quantifiable variable naming (no directional words like "增加/下降").
- Enforces genuine feedback loops (forbids non-polarity material cycles like TCA/water cycle).
- Distinguishes 4 delay types (physical, transactional, informational, perceptual).
- Supports optional human-AI co-creation required variables.
"""

from __future__ import annotations

import json
from typing import Any

from agents.causal_loop.schema import CldValidationIssue


def is_zh_language(language: str) -> bool:
    return (language or "zh").strip().lower().startswith("zh")


def build_plan_and_variables_prompt(
    *,
    dynamic_question: str,
    language: str = "zh",
    collaborative_terms: list[str] | None = None,
    reference_text: str | None = None,
) -> str:
    """Stage 1+2 prompt: Dynamic problem framing, archetype planning & neutral variable pool."""
    terms = [t.strip() for t in (collaborative_terms or []) if t.strip()]
    ref_block = (reference_text or "").strip()[:2400]

    if is_zh_language(language):
        terms_section = (
            f"\n【人机协作必含词汇（必须融入核心变量中，除非包含明显方向词需轻微中性化）】：{', '.join(terms)}\n"
            if terms
            else ""
        )
        ref_section = f"\n【参考资料片段】：\n{ref_block}\n" if ref_block else ""
        return f"""你是系统动力学与因果循环图（Causal Loop Diagram, CLD）资深专家，精通 Sterman《商业动力学》、彼得·圣吉《第五项修炼》与 Daniel H. Kim《系统思考入门》。

用户输入的动态问题/主题：
「{dynamic_question}」
{terms_section}{ref_section}
请围绕用户原问题（不要擅自更改用户问题意图），完成第一步规划并输出严格 JSON：
1. 识别最契合的系统基模（archetype，如 limits_to_growth / fixes_that_fail / shifting_the_burden / tragedy_of_the_commons / escalation / success_to_the_successful / eroding_goals / balancing_with_delay / reinforcing_and_balancing）。
2. 规划 **2–3 条核心闭合反馈回路**（既有增强回路 R 也有调节/制约回路 B 最佳，除非问题纯属单环稳态；严禁堆砌超过 3 条冗杂衍生环）。
3. 构建 **6–9 个精炼核心变量**（硬上限 10 个），必须严格遵守变量命名铁律：
   - **绝对中性、可增可减的名词短语**（如「全球平均气温」「学习投入时长」「土壤肥力」「客户满意度」）；
   - **严禁把方向词写进变量名**（❌ 禁止「气温升高」「成绩下降」「减少碳排放」「增加投入」）；
   - **严禁画成无极性的物质转化循环**（如「柠檬酸→异柠檬酸」「水蒸气→云→雨」不是因果循环图！若用户问及水循环/碳循环/三羧酸循环，必须提炼出可增减的浓度、速率、酶活性、反照率等反馈变量）；
   - 标明变量角色 `role`：`core`（1 个核心枢纽变量）、`endogenous`（必须处于至少一个闭合反馈环内，占比 ≥ 75%，**严禁出现只进不出的死胡同末端变量**）、`exogenous`（最多 **0–2 个**最关键的外生驱动或政策杠杆变量，仅作为单向输入连入 1 个最直接的环内节点）。

仅输出纯 JSON 对象，不要包含 Markdown 代码块或多余解释：
{{
  "title": "简明标题（6-18字）",
  "domain": "所属学科或领域",
  "archetype": "系统基模英文标识",
  "loop_blueprints": [
    {{
      "intended_type": "R 或 B",
      "name": "3-8字通俗回路故事名",
      "summary": "一句话说明该闭环如何运转"
    }}
  ],
  "variables": [
    {{
      "id": "v1",
      "label": "中性可量化变量名（2-12字）",
      "role": "core | endogenous | exogenous",
      "unit_hint": "量纲或程度（如 °C / 小时 / 程度）",
      "user_specified": false
    }}
  ]
}}
注意：仅当变量来自上文【人机协作必含词汇】时 `user_specified` 才为 `true`；未提供必含词汇时，所有变量一律为 `false`（不要把仅出现在动态问题中的词标为 `true`）。"""

    terms_section = (
        f"\nRequired co-creation terms (must be woven into variables; neutralize directional wording if needed): {', '.join(terms)}\n"
        if terms
        else ""
    )
    ref_section = f"\nReference context:\n{ref_block}\n" if ref_block else ""
    return f"""You are a senior System Dynamics specialist trained in Sterman's *Business Dynamics*, Senge's *The Fifth Discipline*, and Daniel H. Kim's *Introduction to Systems Thinking*.

User's dynamic question/topic (preserve exact intent, do not rewrite into a different topic):
"{dynamic_question}"
{terms_section}{ref_section}
Return a single strict JSON object planning the Causal Loop Diagram:
1. Choose the best-fitting system archetype (e.g., limits_to_growth, fixes_that_fail, shifting_the_burden, tragedy_of_the_commons, escalation, eroding_goals, balancing_with_delay, reinforcing_and_balancing).
2. Plan **2–3 core closed feedback loops** (ideally pairing reinforcing R and balancing B loops; avoid bloated 4+ loop webs).
3. Build **6–9 concise neutral, quantifiable variables** (hard max 10) obeying strict CLD variable discipline:
   - Neutral noun phrases that can increase or decrease (e.g., "Global Mean Temperature", "Study Focus", "Soil Fertility");
   - NEVER embed trend direction in variable labels (NO "Rising Temperature", "Decreasing Sales", "Reduce Emissions");
   - NEVER output a non-polarity material conversion cycle (e.g., citric acid -> isocitric acid). Convert biochemical/ecological topics into feedback variables (rates, concentrations, enzyme activity, albedo);
   - Assign `role`: 1 `core` hub variable, mostly `endogenous` loop variables (>= 75%), and at most **0–2** `exogenous` policy/external drivers (each ideally entering a single direct loop node).

Output pure JSON only (no markdown fences):
{{
  "title": "Concise title",
  "domain": "Subject or domain",
  "archetype": "archetype_key",
  "loop_blueprints": [
    {{
      "intended_type": "R or B",
      "name": "Short loop story name (2-5 words)",
      "summary": "One sentence explaining this feedback loop"
    }}
  ],
  "variables": [
    {{
      "id": "v1",
      "label": "Neutral Variable Name",
      "role": "core | endogenous | exogenous",
      "unit_hint": "unit or scale",
      "user_specified": false
    }}
  ]
}}
Note: Set "user_specified": true ONLY for variables explicitly provided in Required co-creation terms; otherwise always set false."""


def build_links_and_loops_prompt(
    *,
    dynamic_question: str,
    plan_json: dict[str, Any],
    language: str = "zh",
) -> str:
    """Stage 3 prompt: Construct strict +/- causal links, 4-type delays, and closed loop stories."""
    plan_dump = json.dumps(plan_json, ensure_ascii=False, indent=2)

    if is_zh_language(language):
        return f"""你是系统动力学建模专家。请基于下方已锁定的中性变量池与回路蓝图，构建严谨的因果链（links）与闭合回路描述（loops）。

动态问题：「{dynamic_question}」

已锁定规划与变量池：
{plan_dump}

严格建模铁律（严格遵循 Sterman《商业动力学》与 Richardson 系统动力学规范）：
1. **只能使用上面 `variables` 中已有的 `id`**，严禁发明新 id，严禁自环（source == target）。
   - **精炼边数**：全图总边数严格控制在 **9–14 条**（硬上限 15 条）；若 A 已通过 B 传导至 C（`A→B→C`），**严禁再画多余的 `A→C` 捷径弦边**，以免形成乱线交叉与多余衍生环。
2. **直接因果与极性科学判定（ceteris paribus）**：
   - 逐条校验**直接因果性**：仅当“其他条件不变时，A 变化会**直接**引起 B 变化”才允许连线，严禁跳过中介画跳跃边（例如「草场退化」不会直接长出更多牛羊，只能通过草量/成本/收入传导）；
   - `+`（同向）：当原因 A 升高时，其他条件不变，结果 B 会**高于**原本应有的水平（注意：坏事导致更坏的事如「疲劳度 → 失误率」也是 **`+`**，绝不能按好坏标正负！）；
   - `-`（反向）：当原因 A 升高时，其他条件不变，结果 B 会**低于**原本应有的水平。
3. **时间延迟（`has_delay` & `delay_type`）**：
   - 仅在因果影响确实存在显著滞后时设 `has_delay: true`（全图严格控制在 **1–3 条**最关键滞后边）；
   - `delay_type` 必须精准归类：`physical`（物理滞延）、`transactional`（流程/业务滞延）、`informational`（信息滞延）、`perceptual`（感知/口碑滞延）；无延迟时填 `none`；
   - `delay_label` 必须极度精简，**严格控制在 2–5 个字**（如 `数天累积`、`数周滞后`、`长期累积`、`分钟级`、`延迟`），严禁超过 6 字。
4. **闭环归属与耦合铁律（严禁游离内部边、孤立小圈与死胡同节点）**：
   - 必须形成清晰的 **2–3 个核心闭合反馈回路**（每个回路 2–5 个变量），并确保回路中所有边真实存在于 `links` 中；若存在决定系统驱动的核心 2 节点环（如「存栏量 ↔ 牧民收入」「温度 ↔ 辐射散热」），必须正式列入 `loops` 并命名，绝不可遗漏核心主导环；
   - **共享枢纽耦合**：多条回路之间必须通过**共享至少 1 个公共变量**（优先共享 `core` 核心变量）彼此耦合连通，严禁画成两个不共享任何节点、仅靠单向箭头串联的孤立小圈；
   - **除由 `exogenous`（外生变量）出发指向环内节点的单向输入边之外，`links` 中的每一条内部因果边都必须属于你所列 `loops` 中的至少一个闭合回路！** 严禁在环内节点之间添加不属于任何已命名回路的多余连线，也严禁保留只进不出的非闭环末端变量。
5. **数学奇偶自洽 & 命名一致**：回路内负边（`-`）为偶数（0, 2, 4）标 `R`，为奇数（1, 3, 5）标 `B`；回路 `name` 必须与极性严格匹配（`R` 环严禁出现“调节/平衡/制约/稳态”，`B` 环严禁出现“增强/强化/放大/飞轮/恶性循环”）。

仅输出纯 JSON 对象，不要 Markdown 围栏：
{{
  "links": [
    {{
      "id": "l1",
      "source": "v1",
      "target": "v2",
      "polarity": "+ 或 -",
      "has_delay": false,
      "delay_type": "none | physical | transactional | informational | perceptual",
      "delay_label": "无延迟留空，有延迟写简短耗时如 数天累积 / 多年滞后",
      "mechanism": "15-40字通俗解释为什么A变化会同向/反向影响B"
    }}
  ],
  "loops": [
    {{
      "id": "R1",
      "loop_type": "R 或 B",
      "name": "3-8字通俗故事名",
      "node_ids": ["v1", "v2", "v3"],
      "bot_pattern": "exponential_growth | exponential_decay | goal_seeking | oscillation | s_curve | overshoot_collapse",
      "story": "30-70字沿回路讲故事说明动态机制"
    }}
  ]
}}"""

    return f"""You are a System Dynamics modeler. Using ONLY the locked variables and loop blueprints below, construct rigorous causal links and closed feedback loops.

Dynamic question: "{dynamic_question}"

Locked plan and variables:
{plan_dump}

Strict rules (Sterman's *Business Dynamics* & Richardson's CLD discipline):
1. Use ONLY existing variable IDs from `variables`. No self-loops (`source == target`). Keep total links concise (**9–14 links, hard max 15**); NEVER add redundant shortcut chords `A->C` when `A->B->C` already expresses the mechanism.
2. Direct causality & strict polarity (*ceteris paribus*):
   - Connect `A -> B` ONLY if changing A *directly* changes B holding all else constant; never draw skipped-mediator shortcuts;
   - `"+"`: an increase in A pushes B higher than it otherwise would be (bad -> worse is still `"+"`, NEVER judge by good/bad!);
   - `"-"`: an increase in A pushes B lower than it otherwise would be.
3. Delays: mark `has_delay: true` only on genuinely lagged causal links (1–3 links max) and classify `delay_type` into `physical | transactional | informational | perceptual` (or `none` when false). Keep `delay_label` ultra-short (1–2 words, e.g. `Days lag`, `Long-term`).
4. Strict loop-closure & coupling discipline (zero orphan internal links, disjoint sub-loops, or dead-end sinks):
   - Close **2–3 core feedback loops** (2–5 nodes each) using edges actually present in `links`; explicitly name dominant 2-node driving loops rather than leaving them unlabeled;
   - **Coupled via shared variables**: multiple loops MUST couple by sharing at least one common variable (preferring the `core` hub) rather than forming disjoint loops bridged only by a one-way arrow;
   - **Every non-exogenous link in `links` MUST belong to at least one listed loop in `loops`**, and every `core`/`endogenous` variable must sit inside at least one listed loop. Only `exogenous` variables (0–2) may have one-way input links entering a loop node.
5. Loop polarity parity & name alignment: even `"-"` edges -> `"R"` (never name it balancing/stabilizing); odd `"-"` edges -> `"B"` (never name it reinforcing/escalating).

Output pure JSON only (no markdown fences):
{{
  "links": [
    {{
      "id": "l1",
      "source": "v1",
      "target": "v2",
      "polarity": "+ or -",
      "has_delay": false,
      "delay_type": "none | physical | transactional | informational | perceptual",
      "delay_label": "",
      "mechanism": "Concise 10-25 word causal explanation"
    }}
  ],
  "loops": [
    {{
      "id": "R1",
      "loop_type": "R or B",
      "name": "Short loop name (2-5 words)",
      "node_ids": ["v1", "v2", "v3"],
      "bot_pattern": "exponential_growth | exponential_decay | goal_seeking | oscillation | s_curve | overshoot_collapse",
      "story": "Concise walk-the-loop story"
    }}
  ]
}}"""


def build_critic_repair_prompt(
    *,
    dynamic_question: str,
    current_ir_dict: dict[str, Any],
    issues: list[CldValidationIssue],
    language: str = "zh",
) -> str:
    """Conditional Stage 4 prompt: Surgical repair when hard validator errors occur."""
    issues_lines = "\n".join(
        f"- [{iss.code}] ({iss.severity}) {iss.message}" for iss in issues
    )
    ir_dump = json.dumps(current_ir_dict, ensure_ascii=False, indent=2)

    if is_zh_language(language):
        return f"""你是系统动力学质检修复专家。下方因果循环图草稿触发了确定性校验错误，请仅针对所列问题做最小必要修复，输出完整的修复后 JSON。

动态问题：「{dynamic_question}」

必须修复的校验问题：
{issues_lines}

当前草稿 JSON：
{ir_dump}

修复要求：
1. 若存在含方向词的变量（如“气温升高”“减少投入”），改为中性可量化名词（如“平均气温”“资金投入量”），并核对关联边极性 `+`/`-`。
2. 若缺少闭合回路或存在孤立子图，补齐合理直接因果边，使核心变量形成 2–3 个清晰闭环且全图单连通。
3. 若提示 `TOO_MANY_LINKS` 或边/环过密，精简可经由中间节点传导的冗余弦边，将总边数压至 **10–14 条**，并保留 **2–3 个**最核心且有清晰故事名的主回路。
4. 若提示 `EXCESSIVE_EXOGENOUS`，保留最关键的 1–2 个外生驱动变量，合并或移除次要外生项。
5. 若提示 `LOOP_POLARITY_NAME_CONFLICT`，先核实该环路中是否存在标反的 `+`/`-` 因果边；若边极性无误，则修正回路 `loop_type` 与 `name`，确保 `R` 环不带“调节/平衡/制约”字样、`B` 环不带“增强/强化/放大”字样。
6. 若提示 `UNOWNED_INTERNAL_LINKS`（存在既非外生输入、又不属于任何主展示回路的内部边），请逐条判断：① 若该边构成了不可遗漏的核心主导环（如 2–3 节点驱动飞轮），请将其正式列入 `loops` 并命名（同时精简次要环，总环数控制在 2–3 个）；② 若该边只是单向桥接两个未共享节点的独立小环，请改由核心枢纽变量耦合这两条环路（使各环共享至少 1 个公共变量）或补齐反向回流；③ 若该边是违背直接因果或可经中介传导的多余捷径弦边，请直接删除该边。
7. 若提示 `DEAD_END_VARIABLE`（存在只进不出、未闭合成环的末端变量），请补齐其回到主系统的直接反馈边使其入环，或删除该非闭环尾节点。
8. 严禁自环；严禁物质转化过程动词节点；延迟标签 `delay_label` 控制在 2–5 字内。

仅输出完整修复后的纯 JSON 对象（含 `title`, `domain`, `archetype`, `variables`, `links`, `loops`），不要 Markdown 围栏。"""

    return f"""You are a System Dynamics QA repair specialist. Fix the deterministic validation errors listed below with minimal surgical changes and return the complete repaired JSON object.

Dynamic question: "{dynamic_question}"

Validation issues to fix:
{issues_lines}

Current draft JSON:
{ir_dump}

Output the complete repaired pure JSON object containing `title`, `domain`, `archetype`, `variables`, `links`, and `loops` (no markdown fences)."""
