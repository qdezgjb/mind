"""
Deterministic graph-theory & Systems Thinking validator for Causal Loop Diagrams.

Enforces the hard invariants established in System Dynamics (Sterman 2000;
Richardson 1997; Kim 1999):
1. Neutral variable naming discipline (blocks directional pollution words).
2. Zero self-loops and deduplicated directed edges.
3. Elementary directed cycle detection (Johnson-style bounded DFS).
4. Mathematical R/B loop polarity lock by negative-link parity (even -> R, odd -> B).
5. Primary cycle selection (1-4 core display loops covering maximum structure).
6. Weak connectivity & endogenous ratio checks.
7. Material/biochemical cycle confusion guard.
"""

from __future__ import annotations

import re
from collections import defaultdict, deque
from dataclasses import dataclass

from agents.causal_loop.schema import (
    BotPattern,
    CausalLoopIR,
    CldLink,
    CldLoop,
    CldValidationIssue,
    CldValidationReport,
)

# Directional prefixes/suffixes that indicate baked-in trend direction rather than a neutral variable.
_ZH_POLLUTED_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        r"^(增加|减少|升高|降低|上升|下降|提高|提升|加剧|缓解|恶化|改善|扩大|缩小|变多|变少|变快|变慢|加强|削弱|推行|禁止)"
    ),
    re.compile(
        r"(增加|减少|升高|下降|降低|加剧|缓解|恶化|变多|变少|变高|变低|飙升|暴跌|骤降|激增|过快|不足加深)$"
    ),
)

# Neutral compound endings allowed even if a stem contains words like "增长" or "下降".
_ZH_NEUTRAL_SUFFIX_WHITELIST = (
    "率",
    "速度",
    "速率",
    "指数",
    "程度",
    "水平",
    "规模",
    "数量",
    "浓度",
    "强度",
    "时长",
    "时间",
    "能力",
    "压力",
    "差距",
    "意愿",
    "额度",
    "上限",
    "潜力",
    "空间",
)

_EN_POLLUTED_RE = re.compile(
    r"(?:^|\b)(increasing|decreasing|rising|falling|growing|shrinking|higher|lower|more|less|"
    r"increase in|decrease in|rise in|drop in|decline in|reduce|boost|worsening|improving)\b",
    re.IGNORECASE,
)

_MATERIAL_PROCESS_WORDS = frozenset(
    {"分解", "合成", "蒸发", "凝结", "降水", "径流", "氧化", "还原", "光合", "呼吸"}
)


@dataclass(frozen=True)
class CldValidatorConfig:
    """Thresholds for deterministic CLD quality gating."""

    min_variables: int = 3
    max_variables: int = 18
    min_loops: int = 1
    max_display_loops: int = 3
    max_cycle_length: int = 8
    min_endogenous_ratio: float = 0.50
    max_recommended_links: int = 16
    max_elementary_cycles_before_prune: int = 14
    max_exogenous_vars: int = 2


_R_ONLY_NAME_WORDS_ZH = ("增强", "强化", "放大", "飞轮", "恶性循环", "螺旋升级", "自我加速", "加速", "滚雪球")
_B_ONLY_NAME_WORDS_ZH = ("调节", "平衡", "制约", "抑制", "稳态", "缓解", "缓冲", "制动", "削弱")
_R_ONLY_NAME_RE_EN = re.compile(r"\b(reinforc\w*|escalat\w*|snowball|vicious|spiral)\b", re.IGNORECASE)
_B_ONLY_NAME_RE_EN = re.compile(r"\b(balanc\w*|stabiliz\w*|damp\w*|homeosta\w*|limit\w*)\b", re.IGNORECASE)


def _compact_delay_label(raw: str, delay_type: str, language: str) -> str:
    """Keep delay chips crisp (<= 5 CJK chars or <= 16 Latin chars) so they never crowd arcs."""
    text = " ".join((raw or "").strip().split())
    is_zh = language.lower().startswith("zh")
    if not text:
        return ""
    if is_zh:
        # Collapse verbose ranges like "数十分钟至数小时" -> "数十分钟", "数年到多年" -> "数年滞后"
        if len(text) > 5:
            for sep in ("至", "到", "~", "-", "—", "、", "/"):
                if sep in text:
                    head = text.split(sep, 1)[0].strip()
                    if 2 <= len(head) <= 5:
                        text = head
                        break
        if len(text) > 5:
            for trim_suffix in ("后显现", "后爆发", "才显现", "累积效应", "热扩散累积", "蓄热释放"):
                if text.endswith(trim_suffix) and len(text) > len(trim_suffix) + 1:
                    text = text[: -len(trim_suffix)]
        if len(text) > 5:
            text = text[:5]
        return text
    if len(text) > 16:
        words = text.split()
        text = " ".join(words[:2])[:16]
    return text


def _has_polarity_name_contradiction(name: str, computed_type: str, language: str) -> bool:
    """True when a loop's text label contradicts its mathematically verified R/B polarity."""
    cleaned = (name or "").strip()
    if not cleaned:
        return False
    if language.lower().startswith("zh"):
        if computed_type == "B":
            return any(w in cleaned for w in _R_ONLY_NAME_WORDS_ZH)
        return any(w in cleaned for w in _B_ONLY_NAME_WORDS_ZH)
    if computed_type == "B":
        return bool(_R_ONLY_NAME_RE_EN.search(cleaned))
    return bool(_B_ONLY_NAME_RE_EN.search(cleaned))


def _sanitize_contradictory_loop_name(name: str, computed_type: str, language: str) -> str:
    """Deterministically repair conflicting R/B polarity words so canvas never displays contradictions."""
    cleaned = (name or "").strip()
    if not cleaned:
        return cleaned
    if language.lower().startswith("zh"):
        if computed_type == "B":
            for old, new in (
                ("增强回路", "调节回路"),
                ("强化回路", "调节回路"),
                ("增强环", "调节环"),
                ("强化环", "调节环"),
                ("恶性循环", "制约循环"),
                ("螺旋升级", "反向制约"),
                ("飞轮", "平衡环"),
                ("滚雪球", "调节环"),
                ("自我加速", "反向调节"),
                ("加速", "调节"),
                ("增强", "调节"),
                ("强化", "制约"),
                ("放大", "抑制"),
            ):
                if old in cleaned:
                    cleaned = cleaned.replace(old, new)
        else:
            for old, new in (
                ("调节回路", "增强回路"),
                ("平衡回路", "增强回路"),
                ("制约回路", "增强回路"),
                ("调节环", "增强环"),
                ("平衡环", "增强环"),
                ("制约环", "增强环"),
                ("自削弱", "自放大"),
                ("削弱", "放大"),
                ("调节", "强化"),
                ("平衡", "放大"),
                ("制约", "强化"),
                ("抑制", "放大"),
                ("稳态", "加速"),
                ("缓解", "强化"),
                ("缓冲", "放大"),
                ("制动", "加速"),
            ):
                if old in cleaned:
                    cleaned = cleaned.replace(old, new)
        return cleaned[:24]
    if computed_type == "B":
        return _R_ONLY_NAME_RE_EN.sub("Balancing", cleaned)[:36]
    return _B_ONLY_NAME_RE_EN.sub("Reinforcing", cleaned)[:36]


def _short_var_stem(label: str) -> str:
    text = (label or "").strip()
    for suffix in ("速率", "程度", "水平", "浓度", "强度", "时长", "数量", "规模", "比例", "占比", "能力"):
        if len(text) > len(suffix) + 1 and text.endswith(suffix):
            text = text[: -len(suffix)]
            break
    return text[:4]


def _semantic_fallback_loop_name(
    cyc: list[str],
    var_labels: dict[str, str],
    computed_type: str,
    language: str,
) -> str:
    """Generate a meaningful semantic story name from loop variables instead of '调节反馈1'."""
    labels = [var_labels.get(nid, "").strip() for nid in cyc if var_labels.get(nid, "").strip()]
    if language.lower().startswith("zh"):
        suffix = "强化环" if computed_type == "R" else "调节环"
        if len(labels) >= 2:
            s1 = _short_var_stem(labels[0])
            s2 = _short_var_stem(labels[1])
            if s1 and s2 and s1 != s2:
                return f"{s1}-{s2}{suffix}"[:12]
        if labels:
            return f"{_short_var_stem(labels[0])}{suffix}"[:10]
        return "正向强化环" if computed_type == "R" else "负向调节环"
    suffix = "Reinforcing" if computed_type == "R" else "Balancing"
    if labels:
        return f"{labels[0].split()[0]} {suffix}"[:28]
    return f"{suffix} Loop"


def is_polluted_variable_label(label: str) -> bool:
    """Return True when a variable name embeds change direction instead of staying neutral."""
    text = (label or "").strip()
    if not text:
        return True
    # Check English directional prefixes/modifiers
    if _EN_POLLUTED_RE.search(text):
        return True
    # Check Chinese neutral noun-phrase whitelist first for suffixes like "增长率"
    if any(text.endswith(suffix) for suffix in _ZH_NEUTRAL_SUFFIX_WHITELIST):
        # Still block explicit leading imperatives like "提高增长率" or "减少碳排放量"
        if re.match(r"^(增加|减少|升高|降低|提高|提升|加强|削弱|推行|禁止)", text):
            return True
        return False
    return any(pattern.search(text) for pattern in _ZH_POLLUTED_PATTERNS)


def canonical_cycle_key(node_ids: list[str]) -> tuple[str, ...]:
    """Rotate a directed cycle so its lexicographically smallest node ID comes first."""
    if not node_ids:
        return ()
    min_idx = min(range(len(node_ids)), key=lambda i: node_ids[i])
    return tuple(node_ids[min_idx:] + node_ids[:min_idx])


def find_elementary_cycles(
    node_ids: list[str],
    links: list[CldLink],
    *,
    max_length: int = 8,
    max_cycles: int = 48,
) -> list[list[str]]:
    """
    Find all elementary directed cycles (up to ``max_length``) in deterministic order.

    Uses canonical minimum-start-node DFS (equivalent to Johnson's cycle partition
    for CLD graph sizes <= 25 nodes) so every simple directed cycle is emitted once.
    """
    adj: dict[str, list[str]] = defaultdict(list)
    valid_nodes = set(node_ids)
    for link in links:
        if link.source in valid_nodes and link.target in valid_nodes and link.source != link.target:
            if link.target not in adj[link.source]:
                adj[link.source].append(link.target)

    ordered_nodes = sorted(valid_nodes)
    rank = {nid: idx for idx, nid in enumerate(ordered_nodes)}
    cycles: list[list[str]] = []

    for start in ordered_nodes:
        start_rank = rank[start]
        path = [start]
        visited = {start}

        def _dfs(curr: str) -> None:
            if len(cycles) >= max_cycles:
                return
            for nxt in sorted(adj.get(curr, [])):
                if nxt == start and len(path) >= 2:
                    cycles.append(list(path))
                    continue
                if rank.get(nxt, -1) <= start_rank:
                    continue
                if nxt in visited or len(path) >= max_length:
                    continue
                visited.add(nxt)
                path.append(nxt)
                _dfs(nxt)
                path.pop()
                visited.remove(nxt)

        _dfs(start)
        if len(cycles) >= max_cycles:
            break

    # Deterministic sort: shorter, cleaner loops first
    cycles.sort(key=lambda cyc: (len(cyc), canonical_cycle_key(cyc)))
    return cycles


def _select_primary_cycles(
    all_cycles: list[list[str]],
    edge_lookup: dict[tuple[str, str], CldLink],
    llm_loop_keys: set[tuple[str, ...]],
    max_display_loops: int,
) -> list[list[str]]:
    """
    Select 1..max_display_loops representative primary feedback loops.

    Strategy:
    1) Strongly prioritize real cycles explicitly named by the LLM (compact 2-6 nodes),
       so we never discard user/LLM story loops for unnamed composite mega-cycles;
    2) Only add an extra unnamed cycle when >= 2 directed edges remain uncovered AND
       the candidate cycle is compact (2-5 nodes).
    """
    if not all_cycles:
        return []

    cycle_edges: list[set[str]] = []
    cycle_types: list[str] = []
    for cyc in all_cycles:
        eids: set[str] = set()
        neg = 0
        for i in range(len(cyc)):
            u, v = cyc[i], cyc[(i + 1) % len(cyc)]
            link = edge_lookup.get((u, v))
            if link:
                eids.add(link.id)
                if link.polarity == "-":
                    neg += 1
        cycle_edges.append(eids)
        cycle_types.append("R" if neg % 2 == 0 else "B")

    selected_indices: list[int] = []
    covered_edges: set[str] = set()
    selected_types: set[str] = set()

    # Pass 1: Prefer LLM-named real cycles up to max_display_loops
    # Favor compact core loops (2-4 nodes) and R+B polarity diversity
    llm_candidates = [
        idx for idx, cyc in enumerate(all_cycles) if canonical_cycle_key(cyc) in llm_loop_keys
    ]
    while len(selected_indices) < max_display_loops and llm_candidates:
        best_idx = -1
        best_score = (-1.0, -1, -1)
        for idx in llm_candidates:
            if idx in selected_indices:
                continue
            cyc = all_cycles[idx]
            new_edges = len(cycle_edges[idx] - covered_edges)
            if new_edges == 0 and selected_indices:
                continue
            compact_bonus = 1.5 if 2 <= len(cyc) <= 4 else (1.0 if len(cyc) == 5 else 0.3)
            diversity_bonus = 0.8 if (selected_types and cycle_types[idx] not in selected_types) else 0.0
            score = (new_edges + compact_bonus + diversity_bonus, new_edges, -len(cyc))
            if score > best_score:
                best_score = score
                best_idx = idx
        if best_idx < 0:
            break
        selected_indices.append(best_idx)
        covered_edges |= cycle_edges[best_idx]
        selected_types.add(cycle_types[best_idx])

    # Pass 2: Fill remaining slots with compact uncovered cycles:
    # - 2-3 node core loops (e.g. mutual feedback pairs) need >= 1 uncovered edge
    # - 4-5 node loops need >= 2 uncovered edges to avoid bloated composite mega-cycles
    while len(selected_indices) < max_display_loops:
        best_idx = -1
        best_score = (-1.0, -1, -1)
        for idx, cyc in enumerate(all_cycles):
            if idx in selected_indices:
                continue
            new_edges = len(cycle_edges[idx] - covered_edges)
            if selected_indices:
                if len(cyc) > 5:
                    continue
                min_new = 1 if len(cyc) <= 3 else 2
                if new_edges < min_new:
                    continue
            elif new_edges == 0:
                continue
            length_bonus = 1.4 if len(cyc) <= 3 else (1.0 if len(cyc) <= 5 else 0.2)
            diversity_bonus = 0.8 if (selected_types and cycle_types[idx] not in selected_types) else 0.0
            score = (new_edges + length_bonus + diversity_bonus, new_edges, -len(cyc))
            if score > best_score:
                best_score = score
                best_idx = idx
        if best_idx < 0:
            break
        selected_indices.append(best_idx)
        covered_edges |= cycle_edges[best_idx]
        selected_types.add(cycle_types[best_idx])

    return [all_cycles[i] for i in selected_indices]


def _default_bot_pattern(loop_type: str, has_delay: bool) -> BotPattern:
    if loop_type == "R":
        return "exponential_growth"
    return "oscillation" if has_delay else "goal_seeking"


def _build_loop_story(
    node_ids: list[str],
    links: list[CldLink],
    var_labels: dict[str, str],
    loop_type: str,
    language: str,
) -> str:
    """Build a crisp 'Walk the Loop' deterministic causality narrative."""
    is_zh = language.lower().startswith("zh")
    if not node_ids or not links:
        return ""
    direction = 1  # Start by assuming first variable increases (+)
    parts: list[str] = []
    first_label = var_labels.get(node_ids[0], node_ids[0])
    parts.append(f"{first_label}↑")
    for link in links:
        if link.polarity == "-":
            direction = -direction
        arrow = "↑" if direction > 0 else "↓"
        target_label = var_labels.get(link.target, link.target)
        delay_tag = "(延迟)" if (link.has_delay and is_zh) else ("(delay)" if link.has_delay else "")
        parts.append(f"{delay_tag}{target_label}{arrow}")
    chain = " → ".join(parts)
    if is_zh:
        kind = "自我放大（增强回路）" if loop_type == "R" else "反向制约趋稳（调节回路）"
        return f"沿回路推演：{chain}，形成{kind}。"
    kind = "self-reinforcing feedback" if loop_type == "R" else "goal-seeking balancing feedback"
    return f"Walk the loop: {chain}, creating {kind}."


def _weakly_connected_components(node_ids: list[str], links: list[CldLink]) -> list[set[str]]:
    adj: dict[str, set[str]] = {nid: set() for nid in node_ids}
    for link in links:
        if link.source in adj and link.target in adj:
            adj[link.source].add(link.target)
            adj[link.target].add(link.source)
    seen: set[str] = set()
    comps: list[set[str]] = []
    for nid in node_ids:
        if nid in seen:
            continue
        comp: set[str] = set()
        queue = deque([nid])
        seen.add(nid)
        while queue:
            cur = queue.popleft()
            comp.add(cur)
            for nb in adj[cur]:
                if nb not in seen:
                    seen.add(nb)
                    queue.append(nb)
        comps.append(comp)
    return comps


def validate_and_normalize_cld(
    ir: CausalLoopIR,
    *,
    config: CldValidatorConfig | None = None,
) -> tuple[CausalLoopIR, CldValidationReport]:
    """
    Validate a CausalLoopIR and return a mathematically normalized copy plus report.

    Guarantees:
    - Self-loops and dangling/duplicate directed edges are cleaned.
    - Every closed loop's R/B polarity is mathematically computed from negative edge parity.
    - Variable `role` (endogenous vs exogenous) is reconciled with detected cycles.
    """
    cfg = config or CldValidatorConfig()
    issues: list[CldValidationIssue] = []

    # 1. Deduplicate variables & check directional pollution
    seen_var_ids: set[str] = set()
    clean_vars = []
    polluted_ids: list[str] = []
    for var in ir.variables:
        if not var.id or var.id in seen_var_ids or not var.label:
            continue
        seen_var_ids.add(var.id)
        clean_vars.append(var.model_copy())
        if is_polluted_variable_label(var.label):
            polluted_ids.append(var.id)

    if polluted_ids:
        labels = [v.label for v in clean_vars if v.id in polluted_ids]
        issues.append(
            CldValidationIssue(
                code="POLLUTED_VARIABLE_NAME",
                severity="error" if len(polluted_ids) >= 2 else "warning",
                message=f"变量名包含增减方向词，应改为中性可量化名词：{', '.join(labels)}",
                target_ids=tuple(polluted_ids),
            )
        )

    if len(clean_vars) < cfg.min_variables:
        issues.append(
            CldValidationIssue(
                code="SCALE_TOO_SMALL",
                severity="error",
                message=f"有效变量数仅 {len(clean_vars)} 个，至少需要 {cfg.min_variables} 个变量。",
            )
        )
    elif len(clean_vars) > cfg.max_variables:
        issues.append(
            CldValidationIssue(
                code="SCALE_TOO_LARGE",
                severity="warning",
                message=f"变量数达到 {len(clean_vars)} 个，建议精简至 {cfg.max_variables} 个以内以降低认知负荷。",
            )
        )

    # 2. Clean links (drop dangling, self-loops, duplicate directed edges)
    valid_var_ids = {v.id for v in clean_vars}
    seen_pairs: set[tuple[str, str]] = set()
    clean_links: list[CldLink] = []
    for idx, link in enumerate(ir.links):
        if link.source not in valid_var_ids or link.target not in valid_var_ids:
            issues.append(
                CldValidationIssue(
                    code="DANGLING_LINK",
                    severity="warning",
                    message=f"因果边 {link.id} 引用了不存在的变量，已忽略。",
                    target_ids=(link.id,),
                )
            )
            continue
        if link.source == link.target:
            issues.append(
                CldValidationIssue(
                    code="NO_SELF_LOOP",
                    severity="warning",
                    message=f"变量 {link.source} 存在自环，已移除（需通过中间机制变量展开）。",
                    target_ids=(link.source,),
                )
            )
            continue
        pair = (link.source, link.target)
        if pair in seen_pairs:
            continue
        seen_pairs.add(pair)
        copy_link = link.model_copy()
        if not copy_link.id:
            copy_link.id = f"l{idx + 1}"
        if copy_link.has_delay and copy_link.delay_type == "none":
            copy_link.delay_type = "physical"
        if copy_link.has_delay:
            copy_link.delay_label = _compact_delay_label(
                copy_link.delay_label,
                copy_link.delay_type,
                ir.language,
            )
        if not copy_link.has_delay:
            copy_link.delay_type = "none"
            copy_link.delay_label = ""
        clean_links.append(copy_link)

    # Guard against material-cycle confusion (process verbs in mechanism/labels with zero negative edges or zero polarity variety)
    material_hits = [
        v.id
        for v in clean_vars
        if v.label in _MATERIAL_PROCESS_WORDS
    ]
    if len(material_hits) >= 2:
        issues.append(
            CldValidationIssue(
                code="MATERIAL_CYCLE_GUARD",
                severity="error",
                message="检测到节点为纯物质转化过程动词而非可增减状态变量，请改写为因果反馈变量。",
                target_ids=tuple(material_hits),
            )
        )

    # 3. Elementary directed cycle extraction & mathematical R/B lock
    edge_lookup: dict[tuple[str, str], CldLink] = {(l.source, l.target): l for l in clean_links}
    all_cycles = find_elementary_cycles(
        [v.id for v in clean_vars],
        clean_links,
        max_length=cfg.max_cycle_length,
    )

    # Index any LLM-provided loop metadata by canonical node cycle key
    llm_loops_by_key: dict[tuple[str, ...], CldLoop] = {}
    for lp in ir.loops:
        key = canonical_cycle_key(lp.node_ids)
        if key:
            llm_loops_by_key[key] = lp

    primary_cycles = _select_primary_cycles(
        all_cycles,
        edge_lookup,
        set(llm_loops_by_key.keys()),
        cfg.max_display_loops,
    )

    var_labels = {v.id: v.label for v in clean_vars}
    normalized_loops: list[CldLoop] = []
    r_counter = 0
    b_counter = 0
    used_llm_keys: set[tuple[str, ...]] = set()

    for cyc in primary_cycles:
        cyc_links: list[CldLink] = []
        for i in range(len(cyc)):
            u, v = cyc[i], cyc[(i + 1) % len(cyc)]
            lk = edge_lookup.get((u, v))
            if lk:
                cyc_links.append(lk)
        if len(cyc_links) != len(cyc):
            continue

        neg_count = sum(1 for lk in cyc_links if lk.polarity == "-")
        # MATHEMATICAL INVARIANT: even negatives -> R, odd negatives -> B
        computed_type = "R" if neg_count % 2 == 0 else "B"
        has_delay = any(lk.has_delay for lk in cyc_links)

        if computed_type == "R":
            r_counter += 1
            loop_id = f"R{r_counter}"
        else:
            b_counter += 1
            loop_id = f"B{b_counter}"

        cyc_key = canonical_cycle_key(cyc)
        llm_match = llm_loops_by_key.get(cyc_key)
        if llm_match is not None:
            used_llm_keys.add(cyc_key)
        else:
            # Fuzzy-match against an unused LLM loop sharing >= 60% of nodes & same polarity
            cyc_set = set(cyc)
            best_overlap = 0.0
            best_key: tuple[str, ...] | None = None
            for cand_key, cand_lp in llm_loops_by_key.items():
                if cand_key in used_llm_keys or not cand_lp.name:
                    continue
                cand_set = set(cand_lp.node_ids)
                if not cand_set:
                    continue
                jacc = len(cyc_set & cand_set) / len(cyc_set | cand_set)
                if jacc >= 0.60 and jacc > best_overlap:
                    best_overlap = jacc
                    best_key = cand_key
            if best_key is not None:
                llm_match = llm_loops_by_key[best_key]
                used_llm_keys.add(best_key)

        if llm_match and llm_match.loop_type != computed_type:
            issues.append(
                CldValidationIssue(
                    code="LOOP_POLARITY_AUTO_SYNC",
                    severity="warning",
                    message=(
                        f"回路 {llm_match.name or loop_id} 原标注为 {llm_match.loop_type}，"
                        f"但含 {neg_count} 条负边，已由奇偶法则自动锁定为 {computed_type}。"
                    ),
                    target_ids=tuple(cyc),
                )
            )

        raw_name = (
            llm_match.name
            if llm_match and llm_match.name
            else _semantic_fallback_loop_name(cyc, var_labels, computed_type, ir.language)
        )[:24]

        if _has_polarity_name_contradiction(raw_name, computed_type, ir.language):
            issues.append(
                CldValidationIssue(
                    code="LOOP_POLARITY_NAME_CONFLICT",
                    severity="error",
                    message=(
                        f"回路 {loop_id} 经数学校验为 {computed_type}（含 {neg_count} 条负边），"
                        f"但名称「{raw_name}」与 {computed_type} 极性矛盾，请检查边极性或修正回路名称。"
                    ),
                    target_ids=tuple(cyc),
                )
            )
            loop_name = _sanitize_contradictory_loop_name(raw_name, computed_type, ir.language)
        else:
            loop_name = raw_name

        loop_story = (
            llm_match.story
            if llm_match and llm_match.story and llm_match.loop_type == computed_type
            else _build_loop_story(cyc, cyc_links, var_labels, computed_type, ir.language)
        )
        bot_pattern = (
            llm_match.bot_pattern
            if llm_match and llm_match.loop_type == computed_type
            else _default_bot_pattern(computed_type, has_delay)
        )

        normalized_loops.append(
            CldLoop(
                id=loop_id,
                loop_type=computed_type,
                negative_link_count=neg_count,
                name=loop_name,
                node_ids=list(cyc),
                link_ids=[lk.id for lk in cyc_links],
                direction="clockwise",
                bot_pattern=bot_pattern,
                story=loop_story,
            )
        )

    if len(normalized_loops) < cfg.min_loops:
        issues.append(
            CldValidationIssue(
                code="NO_FEEDBACK_LOOP",
                severity="error",
                message="全图未检测到任何闭合反馈回路（至少需要 1 个 2–6 节点的闭合因果环）。",
            )
        )

    # 4. Reconcile variable roles with displayed feedback loops & check canonical closure
    nodes_in_selected_loops: set[str] = {
        nid for lp in normalized_loops for nid in lp.node_ids
    }
    edges_in_selected_loops: set[str] = {
        lid for lp in normalized_loops for lid in lp.link_ids
    }

    in_degree: dict[str, int] = defaultdict(int)
    out_targets: dict[str, list[str]] = defaultdict(list)
    for lk in clean_links:
        in_degree[lk.target] += 1
        out_targets[lk.source].append(lk.target)

    # Canonical exogenous driver: strictly outside displayed loops, zero incoming links,
    # and directly enters at least one displayed loop node.
    valid_exogenous_ids: set[str] = {
        v.id
        for v in clean_vars
        if v.id not in nodes_in_selected_loops
        and in_degree[v.id] == 0
        and any(tgt in nodes_in_selected_loops for tgt in out_targets.get(v.id, []))
    }

    for var in clean_vars:
        if var.id in nodes_in_selected_loops:
            if var.role == "exogenous":
                var.role = "endogenous"
        elif var.id in valid_exogenous_ids:
            var.role = "exogenous"

    # Guarantee at least one core node (most central node inside displayed cycles)
    if clean_vars and not any(v.role == "core" for v in clean_vars):
        loop_membership: dict[str, int] = defaultdict(int)
        for lp in normalized_loops:
            for nid in lp.node_ids:
                loop_membership[nid] += 1
        degree: dict[str, int] = defaultdict(int)
        for lk in clean_links:
            degree[lk.source] += 1
            degree[lk.target] += 1
        best_core = max(
            clean_vars,
            key=lambda v: (v.id in nodes_in_selected_loops, loop_membership[v.id], degree[v.id]),
        )
        best_core.role = "core"

    endogenous_ratio = (len(nodes_in_selected_loops) / len(clean_vars)) if clean_vars else 0.0
    if clean_vars and endogenous_ratio < cfg.min_endogenous_ratio and normalized_loops:
        issues.append(
            CldValidationIssue(
                code="LOW_ENDOGENOUS_RATIO",
                severity="warning",
                message=f"处于展示反馈回路内的内生变量占比仅 {endogenous_ratio:.0%}（建议 ≥ 65%）。",
            )
        )

    comps = _weakly_connected_components([v.id for v in clean_vars], clean_links)
    if len(comps) > 1:
        isolated = [nid for comp in comps[1:] for nid in comp]
        issues.append(
            CldValidationIssue(
                code="DISCONNECTED_GRAPH",
                severity="error",
                message=f"存在 {len(comps)} 个不连通子图，部分变量未连入主系统。",
                target_ids=tuple(isolated),
            )
        )

    # Canonical Sterman/Richardson closure check:
    # Every displayed non-exogenous variable must belong to a displayed R/B loop,
    # and every non-exogenous link must belong to at least one displayed R/B loop.
    if normalized_loops:
        dead_end_var_ids = [
            v.id
            for v in clean_vars
            if v.id not in nodes_in_selected_loops and v.id not in valid_exogenous_ids
        ]
        if dead_end_var_ids:
            dead_labels = [var_labels.get(vid, vid) for vid in dead_end_var_ids]
            issues.append(
                CldValidationIssue(
                    code="DEAD_END_VARIABLE",
                    severity="error",
                    message=(
                        f"存在未归属任何展示反馈回路且非外生输入的游离/末端变量：{', '.join(dead_labels)}；"
                        "请补齐其直接反馈边使其闭合入环，或删除非闭环尾节点。"
                    ),
                    target_ids=tuple(dead_end_var_ids),
                )
            )

        unowned_internal_links = [
            lk
            for lk in clean_links
            if lk.id not in edges_in_selected_loops
            and not (lk.source in valid_exogenous_ids and lk.target in nodes_in_selected_loops)
        ]
        if unowned_internal_links:
            edge_desc = "、".join(
                f"{var_labels.get(lk.source, lk.source)}→{var_labels.get(lk.target, lk.target)}"
                for lk in unowned_internal_links[:6]
            )
            issues.append(
                CldValidationIssue(
                    code="UNOWNED_INTERNAL_LINKS",
                    severity="error",
                    message=(
                        f"存在 {len(unowned_internal_links)} 条既非外生输入、又不属于任何展示 R/B 回路的游离内部边"
                        f"（{edge_desc}）；依据系统动力学规范，请将核心主导闭环正式列入 loops 命名，"
                        "或删除违背直接因果的多余捷径弦边。"
                    ),
                    target_ids=tuple(lk.id for lk in unowned_internal_links),
                )
            )

    if len(clean_links) > cfg.max_recommended_links or len(all_cycles) > cfg.max_elementary_cycles_before_prune:
        issues.append(
            CldValidationIssue(
                code="TOO_MANY_LINKS",
                severity="error",
                message=(
                    f"因果边过密（当前 {len(clean_links)} 条边、{len(all_cycles)} 个衍生闭环），"
                    f"请裁剪可经中间节点传导的冗余弦边，将总边数控制在 10–14 条。"
                ),
            )
        )

    exog_vars = [v.id for v in clean_vars if v.role == "exogenous"]
    if len(exog_vars) > cfg.max_exogenous_vars:
        issues.append(
            CldValidationIssue(
                code="EXCESSIVE_EXOGENOUS",
                severity="error",
                message=(
                    f"外生驱动变量过多（当前 {len(exog_vars)} 个，上限 {cfg.max_exogenous_vars} 个），"
                    "请仅保留 1–2 个最核心的外部输入或政策杠杆变量。"
                ),
                target_ids=tuple(exog_vars),
            )
        )

    normalized_ir = ir.model_copy(
        update={
            "variables": clean_vars,
            "links": clean_links,
            "loops": normalized_loops,
        }
    )

    has_errors = any(issue.severity == "error" for issue in issues)
    report = CldValidationReport(
        is_valid=not has_errors,
        issues=issues,
        detected_loops=normalized_loops,
        all_elementary_cycle_count=len(all_cycles),
        endogenous_ratio=round(endogenous_ratio, 3),
        reinforcing_count=r_counter,
        balancing_count=b_counter,
        polluted_variable_ids=polluted_ids,
    )
    return normalized_ir, report


def enforce_canonical_loop_closure(
    ir: CausalLoopIR,
    *,
    config: CldValidatorConfig | None = None,
) -> tuple[CausalLoopIR, CldValidationReport]:
    """
    Deterministic post-Critic safety net enforcing canonical CLD loop closure:

    - Preserves 100% of links and variables belonging to displayed R/B loops.
    - Preserves valid exogenous driver variables (in-degree == 0) entering displayed loop nodes.
    - Safely prunes stray unowned internal shortcut chords and dead-end tail variables
      without disconnecting the core feedback graph.
    """
    normalized, report = validate_and_normalize_cld(ir, config=config)
    if not normalized.loops:
        return normalized, report

    selected_loop_nodes = {nid for lp in normalized.loops for nid in lp.node_ids}
    selected_loop_edge_ids = {lid for lp in normalized.loops for lid in lp.link_ids}

    in_degree: dict[str, int] = defaultdict(int)
    out_targets: dict[str, list[str]] = defaultdict(list)
    for lk in normalized.links:
        in_degree[lk.target] += 1
        out_targets[lk.source].append(lk.target)

    valid_exogenous_ids = {
        v.id
        for v in normalized.variables
        if v.id not in selected_loop_nodes
        and in_degree[v.id] == 0
        and any(tgt in selected_loop_nodes for tgt in out_targets.get(v.id, []))
    }

    canonical_links: list[CldLink] = []
    for lk in normalized.links:
        is_loop_edge = lk.id in selected_loop_edge_ids
        is_valid_exog_edge = (
            lk.source in valid_exogenous_ids and lk.target in selected_loop_nodes
        )
        if is_loop_edge or is_valid_exog_edge:
            canonical_links.append(lk)

    # Ensure displayed loops themselves form a single coupled connected component
    # (never leave an unowned one-way bridge edge between two disjoint sub-loops).
    loop_only_links = [lk for lk in canonical_links if lk.id in selected_loop_edge_ids]
    loop_comps = _weakly_connected_components(list(selected_loop_nodes), loop_only_links)
    if len(loop_comps) > 1:
        cfg = config or CldValidatorConfig()
        core_ids = {v.id for v in normalized.variables if v.role == "core"}

        # First attempt: check if an existing compact cycle in the raw graph bridges >= 2 components
        raw_cycles = find_elementary_cycles(
            [v.id for v in normalized.variables],
            normalized.links,
            max_length=min(6, cfg.max_cycle_length),
        )
        bridging_cycle: list[str] | None = None
        for cyc in raw_cycles:
            touched = sum(1 for comp in loop_comps if comp & set(cyc))
            if touched >= 2:
                bridging_cycle = cyc
                break

        if bridging_cycle is not None:
            # Replace the smallest non-core loop with the bridging cycle, then re-close cleanly
            kept_loops = list(normalized.loops)
            drop_idx = min(
                range(len(kept_loops)),
                key=lambda i: (bool(core_ids & set(kept_loops[i].node_ids)), len(kept_loops[i].node_ids)),
            )
            kept_loops[drop_idx] = CldLoop(
                id="L_bridge",
                loop_type="R",
                name="",
                node_ids=list(bridging_cycle),
            )
            bridged_ir = normalized.model_copy(update={"loops": kept_loops})
            return enforce_canonical_loop_closure(bridged_ir, config=config)

        # No directed cycle connects the disjoint loop components -> keep the primary coupled component
        primary_comp = max(
            loop_comps,
            key=lambda comp: (bool(comp & core_ids), len(comp)),
        )
        selected_loop_nodes = set(primary_comp)
        kept_loop_objs = [lp for lp in normalized.loops if set(lp.node_ids) <= selected_loop_nodes]
        selected_loop_edge_ids = {lid for lp in kept_loop_objs for lid in lp.link_ids}
        canonical_links = [
            lk
            for lk in normalized.links
            if lk.id in selected_loop_edge_ids
            or (lk.source in valid_exogenous_ids and lk.target in selected_loop_nodes)
        ]

    active_exog_sources = {
        lk.source for lk in canonical_links if lk.source in valid_exogenous_ids
    }
    canonical_vars = [
        v
        for v in normalized.variables
        if v.id in selected_loop_nodes or v.id in active_exog_sources
    ]

    if len(canonical_links) == len(normalized.links) and len(canonical_vars) == len(normalized.variables):
        return normalized, report

    pruned_ir = normalized.model_copy(
        update={
            "variables": canonical_vars,
            "links": canonical_links,
            "loops": [lp for lp in normalized.loops if set(lp.node_ids) <= selected_loop_nodes],
        }
    )
    return validate_and_normalize_cld(pruned_ir, config=config)
