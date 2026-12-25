"""
Bilingual (Chinese / English) 5-stage prompt builders for Novak concept maps.

Each stage enforces a focused pedagogical contract aligned with Novak & Canas
(2008), Falke & Gurevych (2017), and Vossen et al. (2025):
1. Focus Analyzer: dynamic focus question, unique Level-0 root, 3-4 branches.
2. Parking Lot & Ranker: 14-24 concise noun concepts ranked across Levels 0-5.
3. Backbone Builder: top-down DAG propositions with specific dynamic verbs.
4. Cross-Link Synthesizer: 2-4 high-value adjacent-branch cross-links.
5. Critic & Refine: targeted repair from deterministic NetworkX diagnostics.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass

from agents.novak_concept_map.schema import (
    FocusBrief,
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
    NovakValidationReport,
)


@dataclass(frozen=True)
class BranchGroupSpec:
    """Planned thematic branch group returned by Stage 1."""

    group_id: str
    title: str
    scope: str


def is_zh_language(language: str) -> bool:
    """Return True when the target output language is Chinese."""
    return language.strip().lower().startswith("zh")


def _truncate_reference(reference_text: str | None, max_chars: int = 4000) -> str:
    """Trim optional reference material to a safe prompt window."""
    if not reference_text:
        return ""
    cleaned = reference_text.strip()
    if len(cleaned) <= max_chars:
        return cleaned
    return f"{cleaned[:max_chars]}\n...[truncated]"


def build_focus_analyzer_prompt(
    user_prompt: str,
    *,
    language: str,
    reference_text: str | None = None,
) -> str:
    """Build Stage 1 prompt to analyze the focus question and plan branches."""
    ref_block = _truncate_reference(reference_text)
    if is_zh_language(language):
        ref_section = f"\n参考材料（优先据此界定知识范围）：\n{ref_block}\n" if ref_block else ""
        return (
            "你是一位精通诺瓦克（Joseph D. Novak）层级概念图理论的学科知识建模专家。\n"
            "现在执行【第 1 阶段：焦点问题解析与分支规划】。\n\n"
            f"用户输入：{user_prompt}\n"
            f"{ref_section}\n"
            "请严格完成以下任务并只输出合法 JSON：\n"
            "1. focus_question：如果用户输入本身已经是以问号结尾的清晰问题（如“为什么地球上会有四季变化？”），请原样忠实保留，不要画蛇添足改长；"
            "如果只是一个词或静态主题（如“光合作用”），才将其升华为一个简短且具有因果/机制解释力的动态焦点问题（如“植物如何通过光合作用将光能转化为化学能？”）。\n"
            "2. root_concept：确定最宏观、最具包容性的唯一顶层核心概念（Level 0），必须是 2-8 字的精炼名词短语，不要句子或标点。\n"
            "3. domain：简短学科领域名称（如“地球科学”“生物学”“计算机科学”“教育学”）。\n"
            "4. branch_groups：规划 3-4 个互补的知识主分支（按从左到右逻辑递进顺序排列，使容易产生跨分支联系的分支尽量相邻）。\n"
            "   每个分支含：\n"
            "   - id：简短英文 snake_case 标识（不能叫 root）\n"
            "   - title：中文分支标题\n"
            "   - scope：一句话说明该分支涵盖的子机制或维度\n\n"
            "严格输出以下 JSON 格式（不要 Markdown 解释文字）：\n"
            "{\n"
            '  "original_query": "...",\n'
            '  "focus_question": "...",\n'
            '  "root_concept": "...",\n'
            '  "domain": "...",\n'
            '  "language": "zh",\n'
            '  "branch_groups": [\n'
            '    {"id": "branch_a", "title": "...", "scope": "..."}\n'
            "  ]\n"
            "}"
        )

    ref_section = f"\nReference material (ground scope in this text):\n{ref_block}\n" if ref_block else ""
    return (
        "You are an expert in Joseph D. Novak hierarchical concept mapping and knowledge modeling.\n"
        "Execute [Stage 1: Focus Question Analysis & Branch Planning].\n\n"
        f"User input: {user_prompt}\n"
        f"{ref_section}\n"
        "Complete these tasks and output ONLY valid JSON:\n"
        "1. focus_question: If the user already supplied a clear question ending in '?', keep it verbatim without "
        "making it longer. Only when the input is a bare topic phrase (e.g. 'Photosynthesis'), elevate it into a "
        "concise dynamic focus question (e.g. 'How does photosynthesis convert light energy into chemical energy?').\n"
        "2. root_concept: Pick ONE most inclusive top-level root concept (Level 0) as a concise noun "
        "phrase (1-4 words, no sentence punctuation).\n"
        "3. domain: Concise discipline name (e.g. 'Earth Science', 'Biology', 'Education').\n"
        "4. branch_groups: Plan 3-4 complementary thematic branches ordered left-to-right so branches "
        "that naturally interact are placed adjacent to one another.\n"
        "   Each item has:\n"
        "   - id: short ASCII snake_case slug (never 'root')\n"
        "   - title: concise branch title\n"
        "   - scope: one-sentence summary of what this branch covers\n\n"
        "Return strictly this JSON structure (no extra prose):\n"
        "{\n"
        '  "original_query": "...",\n'
        '  "focus_question": "...",\n'
        '  "root_concept": "...",\n'
        '  "domain": "...",\n'
        '  "language": "en",\n'
        '  "branch_groups": [\n'
        '    {"id": "branch_a", "title": "...", "scope": "..."}\n'
        "  ]\n"
        "}"
    )


def build_parking_lot_prompt(
    brief: FocusBrief,
    branch_specs: list[BranchGroupSpec],
    *,
    reference_text: str | None = None,
) -> str:
    """Build Stage 2 prompt to generate a ranked, deduplicated concept pool."""
    ref_block = _truncate_reference(reference_text, max_chars=3000)
    branches_json = json.dumps(
        [{"id": b.group_id, "title": b.title, "scope": b.scope} for b in branch_specs],
        ensure_ascii=False,
        indent=2,
    )

    if is_zh_language(brief.language):
        ref_section = f"\n参考材料：\n{ref_block}\n" if ref_block else ""
        return (
            "你正在构建一幅出版级诺瓦克层级概念图，现在执行【第 2 阶段：概念池生成与抽象度分层】。\n\n"
            f"焦点问题：{brief.focus_question}\n"
            f"唯一根概念（Level 0）：{brief.root_concept}\n"
            f"学科领域：{brief.domain or '通用'}\n"
            f"规划主分支（按从左到右顺序）：\n{branches_json}\n"
            f"{ref_section}\n"
            "请严格遵守以下诺瓦克建图规范：\n"
            "1. 总概念数量严格控制在 14 到 18 个之间（含根概念 c1），画面清透舒展，切忌贪多堆砌。\n"
            "2. 概念 id 统一编号为 c1, c2, c3, ...，其中 c1 必须是根概念且 level=0, branch_group='root'。\n"
            "3. 其余概念按抽象度分布到 level 1 至 level 4（必要时到 level 5），且整体/容器/上位机制的 level 必须严格小于其组成部件/具体步骤的 level：\n"
            "   - level 1：3-4 个高阶核心概念（对应各主分支入口或核心枢纽）；\n"
            "   - level 2-3：中层机制、组件、过程与条件概念；\n"
            "   - level 4-5：底层具体产物、结果或 1-3 个具体实例（node_type='example'）。\n"
            "4. 每个概念 label 必须是 2-10 字的精炼名词/名词短语，严禁出现整句、动词长句或句号/问号/感叹号/分号；"
            "小数点（如 23.5°）允许。\n"
            "5. 同义概念必须合并为同一个唯一节点（不得重复出现相同概念），被合并的近义词可写入 variants。\n"
            "6. 另提供 3-5 个未入主图但值得延伸的候选词放入 parking_lot。\n\n"
            "只输出合法 JSON：\n"
            "{\n"
            '  "branch_order": ["branch_a", "branch_b", "..."],\n'
            '  "concepts": [\n'
            "    {\n"
            '      "id": "c1",\n'
            f'      "label": "{brief.root_concept}",\n'
            '      "level": 0,\n'
            '      "branch_group": "root",\n'
            '      "node_type": "concept",\n'
            '      "variants": []\n'
            "    }\n"
            "  ],\n"
            '  "parking_lot": ["候选概念1", "候选概念2"]\n'
            "}"
        )

    ref_section = f"\nReference material:\n{ref_block}\n" if ref_block else ""
    return (
        "You are constructing a publication-grade Novak hierarchical concept map.\n"
        "Execute [Stage 2: Concept Parking Lot & Abstraction Ranking].\n\n"
        f"Focus question: {brief.focus_question}\n"
        f"Unique root concept (Level 0): {brief.root_concept}\n"
        f"Domain: {brief.domain or 'General'}\n"
        f"Planned branches (left-to-right order):\n{branches_json}\n"
        f"{ref_section}\n"
        "Follow these strict Novak rules:\n"
        "1. Select 14 to 18 high-value concepts in total (including root c1) so the map stays crisp and uncluttered.\n"
        "2. Use sequential ids c1, c2, c3, ... where c1 MUST be the root concept with level=0 "
        "and branch_group='root'.\n"
        "3. Distribute subordinate concepts across levels 1 to 4 (or 5 when warranted), ensuring every "
        "broader system/container always has a strictly smaller level number than its sub-components:\n"
        "   - level 1: 3-4 broad anchor concepts (branch heads or core hubs)\n"
        "   - levels 2-3: intermediate mechanisms, structures, processes, and conditions\n"
        "   - levels 4-5: specific outcomes plus 1-3 concrete examples (node_type='example')\n"
        "4. Every concept label must be a concise noun phrase (1-5 words). Never write full "
        "sentences or sentence punctuation (. ? ! ;); decimals like 23.5° are allowed.\n"
        "5. Deduplicate synonyms so every concept appears at most once; store merged synonyms in variants.\n"
        "6. Provide 3-5 extra unplaced concepts in parking_lot.\n\n"
        "Output ONLY valid JSON:\n"
        "{\n"
        '  "branch_order": ["branch_a", "branch_b", "..."],\n'
        '  "concepts": [\n'
        "    {\n"
        '      "id": "c1",\n'
        f'      "label": "{brief.root_concept}",\n'
        '      "level": 0,\n'
        '      "branch_group": "root",\n'
        '      "node_type": "concept",\n'
        '      "variants": []\n'
        "    }\n"
        "  ],\n"
        '  "parking_lot": ["Extra Concept 1", "Extra Concept 2"]\n'
        "}"
    )


def _format_concepts_table(concepts: list[NovakConcept]) -> str:
    """Format ranked concepts compactly by level for downstream prompts."""
    by_level: dict[int, list[NovakConcept]] = defaultdict(list)
    for concept in concepts:
        by_level[concept.level].append(concept)
    lines: list[str] = []
    for level in sorted(by_level.keys()):
        items = ", ".join(
            f"{c.id}='{c.label}' [branch={c.branch_group}, type={c.node_type}]"
            for c in by_level[level]
        )
        lines.append(f"Level {level}: {items}")
    return "\n".join(lines)


def build_backbone_prompt(
    brief: FocusBrief,
    concepts: list[NovakConcept],
) -> str:
    """Build Stage 3 prompt to wire the top-down hierarchical DAG backbone."""
    concepts_text = _format_concepts_table(concepts)

    if is_zh_language(brief.language):
        return (
            "你正在构建一幅出版级诺瓦克层级概念图，现在执行【第 3 阶段：自上而下层级主干命题构建】。\n\n"
            f"焦点问题：{brief.focus_question}\n"
            f"已分层的概念列表：\n{concepts_text}\n\n"
            "请将上述【全部概念】连接成一个无环、全连通、精炼清爽的自上而下知识主干骨架，严格遵守：\n"
            "1. 精炼覆盖、零孤立：除 c1 外，每个概念原则上只连 1 条（最多 2 条）来自同一分支更高层的骨干入边，"
            "主干总命题数控制在【概念数 ~ 概念数+3】之间；跨分支联系留到下一阶段专门构建，本阶段不要乱拉跨分支线。\n"
            "2. 严格核对 level 数值（严禁出错！）：每条 layout_hint='vertical' 的命题必须严格满足 level(from_concept) < level(to_concept)！\n"
            "   输出前请逐条核对两端概念的 Level 数字；如果确实需要连接两个同一 Level 的相邻概念构成紧密定义链（如“概念 → 连接词 → 命题”），"
            "必须将 layout_hint 设为 'horizontal_chain'（全图最多 1-2 条），严禁输出同层或反向的 'vertical' 边。\n"
            "3. 禁止退化：禁止所有节点都直接挂在 c1 下的星型图，也禁止没有分支的单链条。\n"
            "4. 精准动词连接词：\n"
            "   - 每条命题 [from_concept] + linking_phrase + [to_concept] 必须连起来读成一句通顺准确的完整陈述句；\n"
            "   - linking_phrase 限 2-8 个汉字，必须含明确动词或因果/功能谓词（如“决定于”“驱动”“转化为”“依赖于”“促进”“生成”“调控”“例如”）；\n"
            "   - 严禁使用空泛废词：有关、相关、有关系、联系、关系、和、与、以及、的；\n"
            "   - 避免反复滥用“包括/包含”（全图最多出现 2 次），动态因果/过程类命题（proposition_type='dynamic'）占比必须 >= 60%。\n"
            "5. 共享连接词意识（关键！）：当同一个上位概念以相同关系指向多个同级下位概念（1:N），或多个同级概念以相同关系"
            "共同指向同一目标（N:1）时，请故意使用【完全相同的 linking_phrase 文字】，后续算法会自动折叠为共享连接短语。\n"
            "6. from_concept 和 to_concept 必须严格填写概念 id（如 'c1'、'c4'），不得编造未列出的 id。\n\n"
            "只输出合法 JSON：\n"
            "{\n"
            '  "propositions": [\n'
            "    {\n"
            '      "from_concept": "c1",\n'
            '      "linking_phrase": "决定于",\n'
            '      "to_concept": "c2",\n'
            '      "proposition_type": "dynamic",\n'
            '      "layout_hint": "vertical"\n'
            "    }\n"
            "  ]\n"
            "}"
        )

    return (
        "You are constructing a publication-grade Novak hierarchical concept map.\n"
        "Execute [Stage 3: Hierarchical Top-Down Backbone Construction].\n\n"
        f"Focus question: {brief.focus_question}\n"
        f"Ranked concepts:\n{concepts_text}\n\n"
        "Wire ALL listed concepts into a clean, concise, connected acyclic top-down backbone:\n"
        "1. Sparse full coverage, zero orphans: give each non-root concept 1 (at most 2) incoming backbone edge "
        "within its own branch; keep total backbone propositions around N to N+3 "
        "(leave cross-branch links for Stage 4).\n"
        "2. Verify level numbers strictly: EVERY 'vertical' proposition MUST satisfy "
        "level(from_concept) < level(to_concept). "
        "Double-check the Level numbers before emitting each edge! Only for a tight same-level definition chain "
        "(e.g. Concepts -> Linking Words -> Propositions), set layout_hint='horizontal_chain' (max 2 edges total); "
        "NEVER output a same-level or upward 'vertical' edge.\n"
        "3. No degeneration: never attach everything radially to c1 (Spoke) and never form a single branchless chain.\n"
        "4. Precise verb linking phrases:\n"
        "   - Reading [from_concept] + linking_phrase + [to_concept] must form a fluent, accurate proposition.\n"
        "   - Keep linking_phrase to 1-4 words with specific verbs/predicates (e.g. 'drives', 'is comprised of', "
        "'converts into', 'depends on', 'regulates', 'e.g.').\n"
        "   - NEVER use vague banned phrases: related to, relates to, associated with, connected to, and, or, about.\n"
        "   - Avoid overusing 'includes'/'contains' (at most twice); "
        "at least 60% must be dynamic (proposition_type='dynamic').\n"
        "5. Shared linking phrase discipline: when one parent links to multiple siblings with the same relation (1:N) "
        "or multiple siblings converge with the same relation (N:1), reuse the EXACT same linking_phrase text so our "
        "bipartite folder merges them cleanly.\n"
        "6. Use ONLY exact concept ids (c1, c2, ...) for from_concept and to_concept.\n\n"
        "Output ONLY valid JSON:\n"
        "{\n"
        '  "propositions": [\n'
        "    {\n"
        '      "from_concept": "c1",\n'
        '      "linking_phrase": "is comprised of",\n'
        '      "to_concept": "c2",\n'
        '      "proposition_type": "static",\n'
        '      "layout_hint": "vertical"\n'
        "    }\n"
        "  ]\n"
        "}"
    )


def format_propositions_as_sentences(
    concepts: list[NovakConcept],
    propositions: list[NovakProposition],
) -> str:
    """Render propositions into numbered human-readable sentences for LLM audit."""
    label_by_id = {concept.id: concept.label for concept in concepts}
    lines: list[str] = []
    for idx, prop in enumerate(propositions, start=1):
        src_label = label_by_id.get(prop.from_concept, prop.from_concept)
        tgt_label = label_by_id.get(prop.to_concept, prop.to_concept)
        tag = "CROSS-LINK" if prop.is_cross_link else prop.layout_hint
        lines.append(
            f"{idx}. [{prop.from_concept}:{src_label}] --({prop.linking_phrase})--> "
            f"[{prop.to_concept}:{tgt_label}] ({prop.proposition_type}, {tag})"
        )
    return "\n".join(lines)


def build_cross_links_prompt(
    brief: FocusBrief,
    concepts: list[NovakConcept],
    branch_order: list[str],
    backbone_props: list[NovakProposition],
) -> str:
    """Build Stage 4 prompt to synthesize 2-4 high-value cross-branch links."""
    by_branch: dict[str, list[NovakConcept]] = defaultdict(list)
    for concept in concepts:
        by_branch[concept.branch_group].append(concept)

    ordered_groups = ["root", *[g for g in branch_order if g != "root"]]
    for group in by_branch:
        if group not in ordered_groups:
            ordered_groups.append(group)

    branch_lines: list[str] = []
    for group in ordered_groups:
        members = sorted(by_branch.get(group, []), key=lambda item: (item.level, item.id))
        if not members:
            continue
        formatted = ", ".join(f"{c.id}='{c.label}'(L{c.level})" for c in members)
        branch_lines.append(f"- {group}: {formatted}")
    branches_summary = "\n".join(branch_lines)
    existing_sentences = format_propositions_as_sentences(concepts, backbone_props)

    if is_zh_language(brief.language):
        return (
            "你正在完善一幅诺瓦克层级概念图，现在执行【第 4 阶段：跨分支交叉连接挖掘】。\n\n"
            f"焦点问题：{brief.focus_question}\n"
            f"各分支概念分布（按画布从左到右排列）：\n{branches_summary}\n\n"
            f"已有主干命题：\n{existing_sentences}\n\n"
            "请跳出单一分支内部，在不同非 root 分支之间精挑细选 2 到 3 条【最高含金量交叉连接】（宁缺毋滥，不要超过 4 条）：\n"
            "1. 必须连接两个不同 branch_group（且都不是 root、level >= 1）的概念。\n"
            "2. 空间亲和性优先（防乱线关键！）：优先连接上方列表中【直接相邻】的两个分支之间、且层级差不超过 1-2 层的概念；"
            "避免横穿整个画布最左端到最右端的长斜线（除非是一条从底层指向高层的经典反馈边）。\n"
            "3. 禁止重复已有 (from_concept, to_concept) 边，禁止使用空泛连接词（有关/相关/联系/和/与）。\n"
            "4. 优先动态机制关系（如“提供能量给”“共同决定”“调节”“抑制”“依赖于”“反馈影响”），每条附简短 rationale。\n\n"
            "只输出合法 JSON：\n"
            "{\n"
            '  "cross_links": [\n'
            "    {\n"
            '      "from_concept": "c5",\n'
            '      "linking_phrase": "提供能量给",\n'
            '      "to_concept": "c9",\n'
            '      "proposition_type": "dynamic",\n'
            '      "rationale": "揭示光反应产物如何驱动暗反应碳固定"\n'
            "    }\n"
            "  ]\n"
            "}"
        )

    return (
        "You are refining a Novak hierarchical concept map.\n"
        "Execute [Stage 4: Cross-Branch Cross-Link Synthesis].\n\n"
        f"Focus question: {brief.focus_question}\n"
        f"Concepts by branch (left-to-right canvas order):\n{branches_summary}\n\n"
        f"Existing backbone propositions:\n{existing_sentences}\n\n"
        "Look ACROSS distinct non-root branches and synthesize 2 to 3 highest-insight cross-links "
        "(never more than 4):\n"
        "1. Each cross-link MUST connect two concepts in different branch_groups (neither 'root', both level >= 1).\n"
        "2. Spatial affinity first (keeps straight-line layout clean): strongly prefer connecting ADJACENT branches "
        "within 1-2 hierarchy levels; avoid long diagonal cuts across non-adjacent branches "
        "(except at most 1 upward feedback link).\n"
        "3. Never duplicate an existing (from_concept, to_concept) pair, and never use banned vague phrases "
        "(related to / associated with / and).\n"
        "4. Prefer dynamic mechanism verbs (e.g. 'supplies energy to', 'regulates', 'needed to see', "
        "'jointly determines') and include a one-sentence rationale.\n\n"
        "Output ONLY valid JSON:\n"
        "{\n"
        '  "cross_links": [\n'
        "    {\n"
        '      "from_concept": "c12",\n'
        '      "linking_phrase": "needed to see",\n'
        '      "to_concept": "c13",\n'
        '      "proposition_type": "dynamic",\n'
        '      "rationale": "Shows why creativity bridges cognitive structure and cross-links."\n'
        "    }\n"
        "  ]\n"
        "}"
    )


def build_critic_refine_prompt(
    graph_ir: NovakGraphIR,
    report: NovakValidationReport,
) -> str:
    """Build Stage 5 prompt for targeted symbolic repair + semantic review."""
    sentences = format_propositions_as_sentences(graph_ir.concepts, graph_ir.propositions)
    diagnostics = report.format_feedback_for_llm()
    current_json = json.dumps(
        {
            "branch_order": graph_ir.branch_order,
            "concepts": [
                {
                    "id": c.id,
                    "label": c.label,
                    "level": c.level,
                    "branch_group": c.branch_group,
                    "node_type": c.node_type,
                }
                for c in graph_ir.concepts
            ],
            "propositions": [
                {
                    "from_concept": p.from_concept,
                    "linking_phrase": p.linking_phrase,
                    "to_concept": p.to_concept,
                    "proposition_type": p.proposition_type,
                    "is_cross_link": p.is_cross_link,
                    "layout_hint": p.layout_hint,
                }
                for p in graph_ir.propositions
            ],
            "parking_lot": graph_ir.parking_lot,
        },
        ensure_ascii=False,
        indent=2,
    )

    if is_zh_language(graph_ir.language):
        return (
            "你是诺瓦克概念图质量审查与修复专家，现在执行【第 5 阶段：定向质检修复】。\n\n"
            f"焦点问题：{graph_ir.focus_question}\n"
            f"当前拓扑分类：{report.metrics.topology_class} | 概念数：{report.metrics.concept_count} | "
            f"层级深度：{report.metrics.hierarchy_depth} | 交叉连接：{report.metrics.cross_link_count} | "
            f"动态命题占比：{report.metrics.dynamic_proposition_ratio:.0%}\n\n"
            f"程序质检发现的问题清单：\n{diagnostics}\n\n"
            f"当前所有命题自然语言读法：\n{sentences}\n\n"
            f"当前图 JSON：\n{current_json}\n\n"
            "请完成以下精准修复：\n"
            "1. 彻底解决上述清单中的全部 ERROR，并尽可能消除 WARNING（如补全孤立节点连线、消除主干环路、"
            "修正方向颠倒的骨干边或将合理反馈边标为 is_cross_link=true、替换禁用/过长连接词、缩短超长概念、"
            "确保至少 2 条跨分支交叉连接且拓扑为网状 Net）。\n"
            "2. 逐条检查自然语言命题读法，修正任何逻辑倒置（箭头画反）、语病或事实偏差。\n"
            "3. 保持已经正确的概念 id 和结构尽量稳定，不要无故推翻重做。\n"
            "4. 确保唯一 Level 0 根概念且所有概念 2-10 字名词短语、无句号/问号/感叹号。\n\n"
            "只输出修复后的完整合法 JSON：\n"
            "{\n"
            '  "branch_order": [...],\n'
            '  "concepts": [...],\n'
            '  "propositions": [...],\n'
            '  "parking_lot": [...],\n'
            '  "repair_summary": "一句话说明修复了什么"\n'
            "}"
        )

    return (
        "You are a Novak concept map quality auditor and repair specialist.\n"
        "Execute [Stage 5: Targeted Critic & Repair].\n\n"
        f"Focus question: {graph_ir.focus_question}\n"
        f"Metrics: topology={report.metrics.topology_class}, concepts={report.metrics.concept_count}, "
        f"depth={report.metrics.hierarchy_depth}, cross_links={report.metrics.cross_link_count}, "
        f"dynamic_ratio={report.metrics.dynamic_proposition_ratio:.0%}\n\n"
        f"Deterministic validator diagnostics:\n{diagnostics}\n\n"
        f"Current propositions as sentences:\n{sentences}\n\n"
        f"Current graph JSON:\n{current_json}\n\n"
        "Repair instructions:\n"
        "1. Fix EVERY ERROR above and resolve WARNINGS where possible (connect orphans, break backbone cycles, "
        "fix level reversals or mark genuine feedback links is_cross_link=true, replace banned/long linking phrases, "
        "shorten verbose concepts, ensure >= 2 cross-branch links and Net topology).\n"
        "2. Audit every sentence above for factual accuracy, grammar, and arrow direction.\n"
        "3. Preserve already-valid concepts and ids instead of rewriting from scratch.\n"
        "4. Maintain exactly one Level-0 root concept and concise noun labels without sentence punctuation.\n\n"
        "Output ONLY the repaired complete valid JSON:\n"
        "{\n"
        '  "branch_order": [...],\n'
        '  "concepts": [...],\n'
        '  "propositions": [...],\n'
        '  "parking_lot": [...],\n'
        '  "repair_summary": "One sentence summarizing what was fixed."\n'
        "}"
    )
