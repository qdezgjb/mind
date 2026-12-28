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
    max_display_loops: int = 4
    max_cycle_length: int = 8
    min_endogenous_ratio: float = 0.50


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

    Greedy set-cover preferring:
    1) Covering the most uncovered directed edges;
    2) Preferring loops explicitly named by the LLM when ties occur;
    3) Preferring compact 2-5 node cycles over bloated composite outer cycles.
    """
    if len(all_cycles) <= max_display_loops:
        return list(all_cycles)

    cycle_edges: list[set[str]] = []
    for cyc in all_cycles:
        eids: set[str] = set()
        for i in range(len(cyc)):
            u, v = cyc[i], cyc[(i + 1) % len(cyc)]
            link = edge_lookup.get((u, v))
            if link:
                eids.add(link.id)
        cycle_edges.append(eids)

    selected_indices: list[int] = []
    covered_edges: set[str] = set()

    while len(selected_indices) < max_display_loops:
        best_idx = -1
        best_score = (-1.0, -1, -1)
        for idx, cyc in enumerate(all_cycles):
            if idx in selected_indices:
                continue
            new_edges = len(cycle_edges[idx] - covered_edges)
            if new_edges == 0 and selected_indices:
                # Skip composite cycles that add zero new edges once we have core cycles
                continue
            key = canonical_cycle_key(cyc)
            llm_bonus = 1.5 if key in llm_loop_keys else 0.0
            length_bonus = 1.0 if 2 <= len(cyc) <= 5 else 0.3
            score = (new_edges + llm_bonus + length_bonus, new_edges, -len(cyc))
            if score > best_score:
                best_score = score
                best_idx = idx
        if best_idx < 0:
            break
        selected_indices.append(best_idx)
        covered_edges |= cycle_edges[best_idx]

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
    is_zh = ir.language.lower().startswith("zh")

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

        llm_match = llm_loops_by_key.get(canonical_cycle_key(cyc))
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

        default_name = (
            f"{'增强反馈' if computed_type == 'R' else '调节反馈'}{r_counter if computed_type == 'R' else b_counter}"
            if is_zh
            else f"{'Reinforcing' if computed_type == 'R' else 'Balancing'} Loop {r_counter if computed_type == 'R' else b_counter}"
        )
        loop_name = (llm_match.name if llm_match and llm_match.name else default_name)[:24]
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

    # 4. Reconcile variable roles with detected cycles & check connectivity
    nodes_in_cycles: set[str] = set()
    for cyc in all_cycles:
        nodes_in_cycles.update(cyc)

    in_degree: dict[str, int] = defaultdict(int)
    for lk in clean_links:
        in_degree[lk.target] += 1

    for var in clean_vars:
        if var.id in nodes_in_cycles:
            if var.role == "exogenous":
                var.role = "endogenous"
        elif in_degree[var.id] == 0:
            var.role = "exogenous"

    # Guarantee at least one core node (most central node inside cycles)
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
            key=lambda v: (v.id in nodes_in_cycles, loop_membership[v.id], degree[v.id]),
        )
        best_core.role = "core"

    endogenous_ratio = (len(nodes_in_cycles) / len(clean_vars)) if clean_vars else 0.0
    if clean_vars and endogenous_ratio < cfg.min_endogenous_ratio and normalized_loops:
        issues.append(
            CldValidationIssue(
                code="LOW_ENDOGENOUS_RATIO",
                severity="warning",
                message=f"处于反馈回路内的内生变量占比仅 {endogenous_ratio:.0%}（建议 ≥ 65%）。",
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
