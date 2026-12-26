"""
Pure-Python Novak-tailored Sugiyama layered layout engine (zero external binaries).

Computes clean, deterministic 2D coordinates, box sizes, and side handles for
CXL-isomorphic bipartite concept maps:
- Accurate CJK + Latin text dimension estimation
- Strict top-down Novak hierarchy row locking by concept.level
- Atomic horizontal definition chain alignment (rank=same)
- Branch-group permutation optimization + Sugiyama barycenter crossing reduction
- Centroid relaxation with symmetric zero-overlap collision resolution
- Outer left/right corridor routing for upward or long-span cross-links
"""

from __future__ import annotations

import itertools
import math
import re
from collections import defaultdict
from dataclasses import dataclass

from agents.novak_concept_map.schema import (
    BipartiteConceptMap,
    BipartiteEdge,
    BipartiteLinkingPhrase,
    EdgeRouteLayout,
    HandleSide,
    NodeBoxLayout,
    NovakConcept,
    NovakLayoutResult,
)

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf\u3000-\u303f\uff00-\uffef]")

FOCUS_NODE_ID = "focus-question"


@dataclass(frozen=True)
class LayoutConfig:
    """Spacing and sizing constants tuned for MindGraph straight-line rendering."""

    top_margin: float = 16.0
    left_margin: float = 48.0
    focus_to_root_gap: float = 34.0
    concept_row_step: float = 140.0
    concept_h_gap: float = 64.0
    chain_h_gap: float = 32.0
    phrase_h_gap: float = 44.0
    corridor_h_gap: float = 84.0
    corridor_v_gap: float = 32.0
    relaxation_passes: int = 4


def _char_visual_width(char: str, font_size: float) -> float:
    """Estimate rendered bold glyph width in px for CJK and Latin characters."""
    if char.isspace():
        return font_size * 0.34
    if _CJK_RE.match(char):
        return font_size * 1.12
    if char.isupper():
        return font_size * 0.72
    return font_size * 0.60


def estimate_text_box(
    text: str,
    *,
    font_size: float,
    h_pad: float,
    v_pad: float,
    min_width: float,
    max_width: float,
) -> tuple[float, float]:
    """Estimate rendered (width, height) in px accounting for line wrapping."""
    cleaned = text.strip() or " "
    raw_text_width = sum(_char_visual_width(char, font_size) for char in cleaned)
    max_inner = max(24.0, max_width - h_pad)
    if raw_text_width <= max_inner:
        width = max(min_width, raw_text_width + h_pad)
        height = font_size * 1.4 + v_pad
        return round(width, 1), round(height, 1)

    lines = max(1, math.ceil(raw_text_width / max_inner))
    avg_line_width = raw_text_width / lines
    width = max(min_width, min(max_width, avg_line_width + h_pad + font_size * 0.6))
    height = lines * (font_size * 1.38) + v_pad
    return round(width, 1), round(height, 1)


def _format_focus_banner_text(focus_question: str, language: str) -> str:
    """Format the top focus-question banner label consistently with MindGraph."""
    stripped = focus_question.strip()
    is_zh = language.lower().startswith("zh")
    prefix = "焦点问题：" if is_zh else "Focus question: "
    if stripped.startswith(prefix):
        return stripped
    return f"{prefix}{stripped}"


def _build_node_dimensions(
    bipartite: BipartiteConceptMap,
    root_id: str | None,
) -> dict[str, tuple[float, float]]:
    """Precompute estimated (width, height) for focus banner, concepts, and phrases."""
    dims: dict[str, tuple[float, float]] = {}

    banner_text = _format_focus_banner_text(bipartite.focus_question, bipartite.language)
    dims[FOCUS_NODE_ID] = estimate_text_box(
        banner_text,
        font_size=15.0,
        h_pad=56.0,
        v_pad=22.0,
        min_width=240.0,
        max_width=560.0,
    )

    for concept in bipartite.concepts:
        is_root = concept.id == root_id
        # Match ConceptNode.vue's wide single-line cap (480px) so long Chinese/English
        # noun phrases are sized accurately as single lines without phantom wrapping.
        dims[concept.id] = estimate_text_box(
            concept.label,
            font_size=17.0 if is_root else 15.0,
            h_pad=46.0 if is_root else 42.0,
            v_pad=18.0 if is_root else 16.0,
            min_width=96.0 if is_root else 88.0,
            max_width=460.0,
        )

    for phrase in bipartite.linking_phrases:
        dims[phrase.id] = estimate_text_box(
            phrase.label,
            font_size=13.0,
            h_pad=22.0,
            v_pad=10.0,
            min_width=44.0,
            max_width=200.0,
        )

    return dims


@dataclass
class _RowUnit:
    """Atomic horizontal sequence on a concept row (single node or horizontal chain)."""

    unit_id: str
    member_ids: list[str]
    concept_ids: list[str]
    branch_group: str
    total_width: float
    original_index: int


def _classify_phrases(
    bipartite: BipartiteConceptMap,
    concept_map: dict[str, NovakConcept],
) -> tuple[
    list[BipartiteLinkingPhrase],
    dict[int, list[BipartiteLinkingPhrase]],
    list[BipartiteLinkingPhrase],
]:
    """
    Partition linking phrases into:
    1. horizontal_chains: same-level inline definition chains
    2. main_half_rows: half-layer integer key k -> phrases positioned between level k and k+1
    3. corridor_phrases: upward or long-span (>=3 levels) bypass phrases
    """
    horizontal_chains: list[BipartiteLinkingPhrase] = []
    main_half_rows: dict[int, list[BipartiteLinkingPhrase]] = defaultdict(list)
    corridor_phrases: list[BipartiteLinkingPhrase] = []

    for phrase in bipartite.linking_phrases:
        src_levels = [concept_map[cid].level for cid in phrase.source_ids if cid in concept_map]
        tgt_levels = [concept_map[cid].level for cid in phrase.target_ids if cid in concept_map]
        if not src_levels or not tgt_levels:
            continue

        max_src = max(src_levels)
        min_src = min(src_levels)
        min_tgt = min(tgt_levels)
        max_tgt = max(tgt_levels)

        if (
            phrase.layout_hint == "horizontal_chain"
            and len(phrase.source_ids) == 1
            and len(phrase.target_ids) == 1
            and max_src == min_tgt
        ):
            horizontal_chains.append(phrase)
            continue

        # Same-level non-chain links (e.g. L2 -> L2 cross-links like 细胞呼吸 -> 光合作用)
        # sit cleanly in the half-row pocket directly below the midpoint of their two nodes
        # instead of being banished to a far-left/right outer corridor.
        if min_src == max_src == min_tgt == max_tgt:
            main_half_rows[min_tgt].append(phrase)
            continue

        # Short 1-level upward cross-links (e.g. L3 -> L2 or L2 -> L1) sit cleanly in
        # the half-row gap between the two adjacent levels instead of slashing across
        # the whole map from an outer corridor.
        if min_src == max_src and min_tgt == max_tgt and max_src - min_tgt == 1:
            main_half_rows[min_tgt].append(phrase)
            continue

        span = max_tgt - min_src
        if max_src >= min_tgt or span >= 3:
            corridor_phrases.append(phrase)
            continue

        half_row_index = max(min_src, min(min_tgt - 1, (max_src + min_tgt - 1) // 2))
        main_half_rows[half_row_index].append(phrase)

    return horizontal_chains, main_half_rows, corridor_phrases


def _build_concept_row_units(
    concepts_at_level: list[NovakConcept],
    horizontal_chains: list[BipartiteLinkingPhrase],
    dims: dict[str, tuple[float, float]],
    chain_gap: float,
) -> list[_RowUnit]:
    """Bundle horizontal_chain links on the same level into atomic _RowUnit blocks."""
    level_ids = {concept.id for concept in concepts_at_level}
    concept_order = {concept.id: idx for idx, concept in enumerate(concepts_at_level)}
    concept_by_id = {concept.id: concept for concept in concepts_at_level}

    next_link: dict[str, tuple[str, str]] = {}
    has_incoming: set[str] = set()
    for phrase in horizontal_chains:
        src_id = phrase.source_ids[0]
        tgt_id = phrase.target_ids[0]
        if src_id in level_ids and tgt_id in level_ids and src_id != tgt_id:
            if src_id not in next_link and tgt_id not in has_incoming:
                next_link[src_id] = (phrase.id, tgt_id)
                has_incoming.add(tgt_id)

    visited: set[str] = set()
    units: list[_RowUnit] = []
    for concept in concepts_at_level:
        if concept.id in visited:
            continue
        if concept.id in has_incoming:
            continue
        members: list[str] = [concept.id]
        chain_concepts: list[str] = [concept.id]
        visited.add(concept.id)
        cursor = concept.id
        while cursor in next_link:
            phrase_id, nxt_id = next_link[cursor]
            if nxt_id in visited:
                break
            members.append(phrase_id)
            members.append(nxt_id)
            chain_concepts.append(nxt_id)
            visited.add(nxt_id)
            cursor = nxt_id

        total_w = sum(dims[mid][0] for mid in members) + chain_gap * max(0, len(members) - 1)
        units.append(
            _RowUnit(
                unit_id=concept.id,
                member_ids=members,
                concept_ids=chain_concepts,
                branch_group=concept.branch_group,
                total_width=total_w,
                original_index=concept_order[concept.id],
            )
        )

    for concept in concepts_at_level:
        if concept.id in visited:
            continue
        visited.add(concept.id)
        units.append(
            _RowUnit(
                unit_id=concept.id,
                member_ids=[concept.id],
                concept_ids=[concept.id],
                branch_group=concept_by_id[concept.id].branch_group,
                total_width=dims[concept.id][0],
                original_index=concept_order[concept.id],
            )
        )

    return units


def _optimize_branch_order(
    bipartite: BipartiteConceptMap,
    concept_map: dict[str, NovakConcept],
) -> list[str]:
    """Choose a left-to-right ordering of branch groups minimizing cross-branch span."""
    discovered: list[str] = []
    for group in bipartite.branch_order:
        if group and group != "root" and group not in discovered:
            discovered.append(group)
    for concept in bipartite.concepts:
        if concept.branch_group and concept.branch_group != "root" and concept.branch_group not in discovered:
            discovered.append(concept.branch_group)

    if len(discovered) <= 2:
        return discovered

    pair_weights: dict[tuple[str, str], float] = defaultdict(float)
    for phrase in bipartite.linking_phrases:
        src_groups = {
            concept_map[cid].branch_group
            for cid in phrase.source_ids
            if cid in concept_map and concept_map[cid].branch_group != "root"
        }
        tgt_groups = {
            concept_map[cid].branch_group
            for cid in phrase.target_ids
            if cid in concept_map and concept_map[cid].branch_group != "root"
        }
        weight = 3.0 if phrase.is_cross_link else 1.0
        for g1 in src_groups:
            for g2 in tgt_groups:
                if g1 == g2:
                    continue
                pair = (g1, g2) if g1 < g2 else (g2, g1)
                pair_weights[pair] += weight

    if not pair_weights:
        return discovered

    if len(discovered) <= 6:
        best_order = list(discovered)
        best_cost = float("inf")
        orig_index = {name: idx for idx, name in enumerate(discovered)}
        for perm in itertools.permutations(discovered):
            if orig_index[perm[0]] > orig_index[perm[-1]]:
                continue
            pos = {name: idx for idx, name in enumerate(perm)}
            cost = sum(
                weight * ((pos[g1] - pos[g2]) ** 2)
                for (g1, g2), weight in pair_weights.items()
                if g1 in pos and g2 in pos
            )
            if cost < best_cost:
                best_cost = cost
                best_order = list(perm)
        return best_order

    ordered = [discovered[0]]
    remaining = set(discovered[1:])
    while remaining:
        last = ordered[-1]
        best_next = max(
            remaining,
            key=lambda cand: (
                pair_weights.get((last, cand) if last < cand else (cand, last), 0.0),
                -discovered.index(cand),
            ),
        )
        ordered.append(best_next)
        remaining.remove(best_next)
    return ordered


def _resolve_horizontal_overlaps(
    entries: list[tuple[str, float, float]],
    gap: float,
) -> dict[str, float]:
    """
    Resolve overlaps among (item_id, desired_center_x, width) while keeping order.

    Performs a left-to-right sweep and re-centers to preserve the original mean X.
    """
    if not entries:
        return {}
    if len(entries) == 1:
        item_id, center_x, width = entries[0]
        return {item_id: center_x - width / 2.0}

    desired_mean = sum(item[1] for item in entries) / len(entries)
    lefts: list[float] = []
    for idx, (_item_id, center_x, width) in enumerate(entries):
        left = center_x - width / 2.0
        if idx > 0:
            prev_right = lefts[idx - 1] + entries[idx - 1][2] + gap
            left = max(left, prev_right)
        lefts.append(left)

    actual_mean = sum(lefts[idx] + entries[idx][2] / 2.0 for idx in range(len(entries))) / len(entries)
    shift = desired_mean - actual_mean
    return {entries[idx][0]: lefts[idx] + shift for idx in range(len(entries))}


def _resolve_vertical_overlaps(
    entries: list[tuple[str, float, float]],
    gap: float,
) -> dict[str, float]:
    """Resolve vertical overlaps for outer-corridor phrases."""
    if not entries:
        return {}
    ordered = sorted(entries, key=lambda item: item[1])
    tops: list[float] = []
    for idx, (_item_id, center_y, height) in enumerate(ordered):
        top = center_y - height / 2.0
        if idx > 0:
            prev_bottom = tops[idx - 1] + ordered[idx - 1][2] + gap
            top = max(top, prev_bottom)
        tops.append(top)
    return {ordered[idx][0]: tops[idx] for idx in range(len(ordered))}


def _segments_intersect(
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    p4: tuple[float, float],
) -> bool:
    """Return True if open line segments (p1, p2) and (p3, p4) properly cross."""
    def cross(origin: tuple[float, float], a_pt: tuple[float, float], b_pt: tuple[float, float]) -> float:
        return (a_pt[0] - origin[0]) * (b_pt[1] - origin[1]) - (a_pt[1] - origin[1]) * (b_pt[0] - origin[0])

    d1 = cross(p3, p4, p1)
    d2 = cross(p3, p4, p2)
    d3 = cross(p1, p2, p3)
    d4 = cross(p1, p2, p4)
    return ((d1 > 1e-6 and d2 < -1e-6) or (d1 < -1e-6 and d2 > 1e-6)) and (
        (d3 > 1e-6 and d4 < -1e-6) or (d3 < -1e-6 and d4 > 1e-6)
    )


def _count_edge_crossings(
    edges: list[BipartiteEdge],
    boxes: dict[str, NodeBoxLayout],
) -> int:
    """Count pairwise proper crossings among non-incident straight edges."""
    segments: list[tuple[str, str, tuple[float, float], tuple[float, float]]] = []
    for edge in edges:
        src_box = boxes.get(edge.source)
        tgt_box = boxes.get(edge.target)
        if src_box is None or tgt_box is None:
            continue
        p1 = (src_box.x + src_box.width / 2.0, src_box.y + src_box.height / 2.0)
        p2 = (tgt_box.x + tgt_box.width / 2.0, tgt_box.y + tgt_box.height / 2.0)
        segments.append((edge.source, edge.target, p1, p2))

    crossings = 0
    total = len(segments)
    for idx in range(total):
        s1, t1, p1, p2 = segments[idx]
        for jdx in range(idx + 1, total):
            s2, t2, p3, p4 = segments[jdx]
            if s1 in (s2, t2) or t1 in (s2, t2):
                continue
            if _segments_intersect(p1, p2, p3, p4):
                crossings += 1
    return crossings


def _boxes_clear_2d(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
    clearance: float,
) -> bool:
    """Return True when two axis-aligned boxes stay separated by at least `clearance` px."""
    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b
    ox = min(ax + aw, bx + bw) - max(ax, bx) + clearance
    oy = min(ay + ah, by + bh) - max(ay, by) + clearance
    return ox <= 0.0 or oy <= 0.0


def _pick_collinear_phrase_box(
    p_box: NodeBoxLayout,
    s_box: NodeBoxLayout,
    t_box: NodeBoxLayout,
    fixed_obstacles: list[NodeBoxLayout],
    placed_phrases: list[NodeBoxLayout],
) -> NodeBoxLayout:
    """Place a 1:1 linking phrase on the straight ray connecting source and target centers."""
    s_cx, s_cy = s_box.x + s_box.width / 2.0, s_box.y + s_box.height / 2.0
    t_cx, t_cy = t_box.x + t_box.width / 2.0, t_box.y + t_box.height / 2.0
    for t_val in (0.50, 0.56, 0.44, 0.62, 0.38, 0.68, 0.32):
        cand_x = s_cx + t_val * (t_cx - s_cx) - p_box.width / 2.0
        cand_y = s_cy + t_val * (t_cy - s_cy) - p_box.height / 2.0
        cand_rect = (cand_x, cand_y, p_box.width, p_box.height)
        if not all(
            _boxes_clear_2d(cand_rect, (obs.x, obs.y, obs.width, obs.height), 14.0)
            for obs in fixed_obstacles
        ):
            continue
        if not all(
            _boxes_clear_2d(cand_rect, (other.x, other.y, other.width, other.height), 16.0)
            for other in placed_phrases
        ):
            continue
        return NodeBoxLayout(
            node_id=p_box.node_id,
            kind=p_box.kind,
            x=cand_x,
            y=cand_y,
            width=p_box.width,
            height=p_box.height,
            corridor=p_box.corridor,
        )
    return p_box


def _align_one_to_one_phrases_on_rays(
    main_half_rows: dict[int, list[BipartiteLinkingPhrase]],
    raw_boxes: dict[str, NodeBoxLayout],
) -> None:
    """
    Place every cross-level 1:1 linking phrase directly on the straight line connecting
    its source and target centers so propositions read as single collinear lines.
    """
    one_to_one: list[BipartiteLinkingPhrase] = []
    fixed_obstacles: list[NodeBoxLayout] = [
        box for box in raw_boxes.values() if box.kind != "linking_phrase"
    ]

    for phrases in main_half_rows.values():
        for phrase in phrases:
            if (
                len(phrase.source_ids) == 1
                and len(phrase.target_ids) == 1
                and phrase.id in raw_boxes
                and phrase.source_ids[0] in raw_boxes
                and phrase.target_ids[0] in raw_boxes
            ):
                s_box = raw_boxes[phrase.source_ids[0]]
                t_box = raw_boxes[phrase.target_ids[0]]
                if abs((t_box.y + t_box.height / 2.0) - (s_box.y + s_box.height / 2.0)) > 36.0:
                    one_to_one.append(phrase)
                    continue
            if phrase.id in raw_boxes:
                fixed_obstacles.append(raw_boxes[phrase.id])

    def _mid_x(phrase: BipartiteLinkingPhrase) -> float:
        sb = raw_boxes[phrase.source_ids[0]]
        tb = raw_boxes[phrase.target_ids[0]]
        return (sb.x + sb.width / 2.0 + tb.x + tb.width / 2.0) / 2.0

    one_to_one.sort(key=_mid_x)
    placed_phrases: list[NodeBoxLayout] = []
    for phrase in one_to_one:
        chosen = _pick_collinear_phrase_box(
            raw_boxes[phrase.id],
            raw_boxes[phrase.source_ids[0]],
            raw_boxes[phrase.target_ids[0]],
            fixed_obstacles,
            placed_phrases,
        )
        raw_boxes[phrase.id] = chosen
        placed_phrases.append(chosen)


def _turn_phrase_sides(
    edge: BipartiteEdge,
    boxes: dict[str, NodeBoxLayout],
    phrase_neighbors: dict[str, list[str]],
) -> tuple[HandleSide, HandleSide] | None:
    """For V-dip / arch same-level linking phrases, attach lines to the phrase's left/right sides."""
    src_box = boxes[edge.source]
    tgt_box = boxes[edge.target]
    src_is_phrase = src_box.kind == "linking_phrase"
    tgt_is_phrase = tgt_box.kind == "linking_phrase"
    if src_is_phrase == tgt_is_phrase:
        return None

    phrase_id = edge.source if src_is_phrase else edge.target
    phrase_box = src_box if src_is_phrase else tgt_box
    concept_box = tgt_box if src_is_phrase else src_box
    neighbor_ids = phrase_neighbors.get(phrase_id, [])
    neighbor_boxes = [boxes[nid] for nid in neighbor_ids if nid in boxes and boxes[nid].kind != "linking_phrase"]
    if len(neighbor_boxes) < 2:
        return None

    p_top = phrase_box.y
    p_bottom = phrase_box.y + phrase_box.height
    all_above = all(nb.y + nb.height <= p_top + 8.0 for nb in neighbor_boxes)
    all_below = all(nb.y >= p_bottom - 8.0 for nb in neighbor_boxes)
    if not (all_above or all_below):
        return None

    concept_side: HandleSide = "bottom" if all_above else "top"
    p_cx = phrase_box.x + phrase_box.width / 2.0
    c_cx = concept_box.x + concept_box.width / 2.0
    phrase_side: HandleSide = "left" if c_cx < p_cx else "right"
    if src_is_phrase:
        return phrase_side, concept_side
    return concept_side, phrase_side


def _choose_edge_route(
    edge: BipartiteEdge,
    boxes: dict[str, NodeBoxLayout],
    phrase_neighbors: dict[str, list[str]] | None = None,
) -> EdgeRouteLayout:
    """Pick clean facing or corridor handle sides for a straight bipartite edge."""
    src_box = boxes[edge.source]
    tgt_box = boxes[edge.target]

    src_cx = src_box.x + src_box.width / 2.0
    src_cy = src_box.y + src_box.height / 2.0
    tgt_cx = tgt_box.x + tgt_box.width / 2.0
    tgt_cy = tgt_box.y + tgt_box.height / 2.0

    source_side: HandleSide
    target_side: HandleSide

    turn_sides = (
        _turn_phrase_sides(edge, boxes, phrase_neighbors) if phrase_neighbors is not None else None
    )
    down_gap = tgt_box.y - (src_box.y + src_box.height)
    up_gap = src_box.y - (tgt_box.y + tgt_box.height)
    dx_abs = abs(tgt_cx - src_cx)

    if turn_sides is not None:
        source_side, target_side = turn_sides
    elif tgt_box.corridor in ("left", "right"):
        source_side = tgt_box.corridor
        target_side = "bottom" if src_cy > tgt_cy else "top"
    elif src_box.corridor in ("left", "right"):
        source_side = "top" if tgt_cy < src_cy else "bottom"
        target_side = src_box.corridor
    elif down_gap >= 10.0 and (dx_abs <= 1.0 or down_gap / dx_abs >= 0.08):
        source_side, target_side = "bottom", "top"
    elif up_gap >= 10.0 and (dx_abs <= 1.0 or up_gap / dx_abs >= 0.08):
        source_side, target_side = "top", "bottom"
    elif tgt_cx >= src_cx:
        source_side, target_side = "right", "left"
    else:
        source_side, target_side = "left", "right"

    return EdgeRouteLayout(
        edge_id=edge.id,
        source_side=source_side,
        target_side=target_side,
        source_handle=f"source-{source_side}",
        target_handle=f"target-{target_side}",
    )


def compute_novak_layout(
    bipartite: BipartiteConceptMap,
    config: LayoutConfig | None = None,
) -> NovakLayoutResult:
    """
    Compute deterministic top-down Sugiyama layered coordinates for a bipartite map.

    Guarantees zero bounding-box overlap within every row and outer corridor,
    aligned shared linking phrases, and locked straight-line side handles.
    """
    cfg = config or LayoutConfig()
    if not bipartite.concepts:
        return NovakLayoutResult()

    concept_map = {concept.id: concept for concept in bipartite.concepts}
    root_id = bipartite.root_concept_id
    dims = _build_node_dimensions(bipartite, root_id)

    horizontal_chains, main_half_rows, corridor_phrases = _classify_phrases(bipartite, concept_map)
    branch_order = _optimize_branch_order(bipartite, concept_map)
    branch_rank = {group: idx for idx, group in enumerate(branch_order)}
    branch_rank["root"] = len(branch_order) // 2

    levels = sorted({concept.level for concept in bipartite.concepts})
    level_index_map = {level: idx for idx, level in enumerate(levels)}

    concepts_by_level: dict[int, list[NovakConcept]] = defaultdict(list)
    for concept in bipartite.concepts:
        concepts_by_level[concept.level].append(concept)

    row_units_by_level: dict[int, list[_RowUnit]] = {}
    for level in levels:
        units = _build_concept_row_units(
            concepts_by_level[level],
            horizontal_chains,
            dims,
            cfg.chain_h_gap,
        )
        units.sort(
            key=lambda unit: (
                branch_rank.get(unit.branch_group, len(branch_order)),
                unit.original_index,
            )
        )
        row_units_by_level[level] = units

    # Build geometric above/below neighbor lookup among main-grid nodes so both
    # downward edges and 1-level upward cross-links pull their endpoints together.
    neighbors_above: dict[str, list[str]] = defaultdict(list)
    neighbors_below: dict[str, list[str]] = defaultdict(list)
    corridor_ids = {phrase.id for phrase in corridor_phrases}
    half_row_of_phrase: dict[str, int] = {
        phrase.id: half_key
        for half_key, phrases in main_half_rows.items()
        for phrase in phrases
    }

    for phrase in bipartite.linking_phrases:
        if phrase.id in corridor_ids or phrase.layout_hint == "horizontal_chain":
            continue
        half_key = half_row_of_phrase.get(phrase.id, 0)
        for endpoint_id in (*phrase.source_ids, *phrase.target_ids):
            concept = concept_map.get(endpoint_id)
            if concept is None:
                continue
            if concept.level <= half_key:
                neighbors_above[phrase.id].append(endpoint_id)
                neighbors_below[endpoint_id].append(phrase.id)
            else:
                neighbors_below[phrase.id].append(endpoint_id)
                neighbors_above[endpoint_id].append(phrase.id)

    # Initial X coordinates per unit and per half-row phrase (centered at 0).
    unit_center_x: dict[str, float] = {}
    member_left_x: dict[str, float] = {}
    phrase_center_x: dict[str, float] = {}

    def _assign_unit_members(level: int, unit_lefts: dict[str, float]) -> None:
        for unit in row_units_by_level[level]:
            cursor_x = unit_lefts[unit.unit_id]
            unit_center_x[unit.unit_id] = cursor_x + unit.total_width / 2.0
            for member_id in unit.member_ids:
                member_left_x[member_id] = cursor_x
                cursor_x += dims[member_id][0] + cfg.chain_h_gap

    def _node_center_x(node_id: str) -> float | None:
        if node_id in member_left_x:
            return member_left_x[node_id] + dims[node_id][0] / 2.0
        if node_id in phrase_center_x:
            return phrase_center_x[node_id]
        return None

    for level in levels:
        units = row_units_by_level[level]
        total_w = sum(unit.total_width for unit in units) + cfg.concept_h_gap * max(0, len(units) - 1)
        cursor_x = -total_w / 2.0
        init_lefts: dict[str, float] = {}
        for unit in units:
            init_lefts[unit.unit_id] = cursor_x
            cursor_x += unit.total_width + cfg.concept_h_gap
        _assign_unit_members(level, init_lefts)

    sorted_half_keys = sorted(main_half_rows.keys())
    for half_key in sorted_half_keys:
        phrases = main_half_rows[half_key]
        entries: list[tuple[str, float, float]] = []
        for phrase in phrases:
            ref_xs = [
                cx
                for nid in (*phrase.source_ids, *phrase.target_ids)
                if (cx := _node_center_x(nid)) is not None
            ]
            desired = sum(ref_xs) / len(ref_xs) if ref_xs else 0.0
            entries.append((phrase.id, desired, dims[phrase.id][0]))
        entries.sort(key=lambda item: item[1])
        resolved = _resolve_horizontal_overlaps(entries, cfg.phrase_h_gap)
        for pid, left_x in resolved.items():
            phrase_center_x[pid] = left_x + dims[pid][0] / 2.0

    # Iterative Sugiyama barycenter ordering + centroid relaxation passes.
    for _pass_idx in range(cfg.relaxation_passes):
        # Top-down sweep: reorder and relax units toward parents above.
        for level in levels[1:]:
            units = row_units_by_level[level]
            scored: list[tuple[float, int, _RowUnit]] = []
            for idx, unit in enumerate(units):
                parent_xs = [
                    cx
                    for cid in unit.concept_ids
                    for pid in neighbors_above.get(cid, [])
                    for sid in neighbors_above.get(pid, [])
                    if (cx := _node_center_x(sid)) is not None
                ]
                desired = sum(parent_xs) / len(parent_xs) if parent_xs else unit_center_x[unit.unit_id]
                scored.append((desired, idx, unit))
            scored.sort(key=lambda item: (item[0], item[1]))
            row_units_by_level[level] = [item[2] for item in scored]
            entries = [(item[2].unit_id, item[0], item[2].total_width) for item in scored]
            unit_lefts = _resolve_horizontal_overlaps(entries, cfg.concept_h_gap)
            _assign_unit_members(level, unit_lefts)

        # Bottom-up sweep: reorder & relax parent rows toward children below.
        for level in reversed(levels[:-1]):
            units = row_units_by_level[level]
            scored_bu: list[tuple[float, int, _RowUnit]] = []
            for idx, unit in enumerate(units):
                child_xs = [
                    cx
                    for cid in unit.concept_ids
                    for pid in neighbors_below.get(cid, [])
                    for tid in neighbors_below.get(pid, [])
                    if (cx := _node_center_x(tid)) is not None
                ]
                parent_xs = [
                    cx
                    for cid in unit.concept_ids
                    for pid in neighbors_above.get(cid, [])
                    for sid in neighbors_above.get(pid, [])
                    if (cx := _node_center_x(sid)) is not None
                ]
                if child_xs and parent_xs:
                    desired = 0.65 * (sum(child_xs) / len(child_xs)) + 0.35 * (sum(parent_xs) / len(parent_xs))
                elif child_xs:
                    desired = sum(child_xs) / len(child_xs)
                else:
                    desired = unit_center_x[unit.unit_id]
                scored_bu.append((desired, idx, unit))
            scored_bu.sort(key=lambda item: (item[0], item[1]))
            row_units_by_level[level] = [item[2] for item in scored_bu]
            entries_bu = [(item[2].unit_id, item[0], item[2].total_width) for item in scored_bu]
            unit_lefts = _resolve_horizontal_overlaps(entries_bu, cfg.concept_h_gap)
            _assign_unit_members(level, unit_lefts)

        # Snap every main-grid linking phrase to the barycenter of its endpoints.
        for half_key in sorted_half_keys:
            phrases = main_half_rows[half_key]
            entries_lp: list[tuple[str, float, float]] = []
            for phrase in phrases:
                ref_xs = [
                    cx
                    for nid in (*phrase.source_ids, *phrase.target_ids)
                    if (cx := _node_center_x(nid)) is not None
                ]
                desired = sum(ref_xs) / len(ref_xs) if ref_xs else phrase_center_x.get(phrase.id, 0.0)
                entries_lp.append((phrase.id, desired, dims[phrase.id][0]))
            entries_lp.sort(key=lambda item: item[1])
            resolved_lp = _resolve_horizontal_overlaps(entries_lp, cfg.phrase_h_gap)
            for pid, left_x in resolved_lp.items():
                phrase_center_x[pid] = left_x + dims[pid][0] / 2.0

    # Local adjacent-swap refinement on concept rows to directly cut edge crossings.
    def _place_row_by_order(level: int) -> None:
        units = row_units_by_level[level]
        old_centers = [unit_center_x[unit.unit_id] for unit in units]
        if not old_centers:
            return
        span_center = sum(old_centers) / len(old_centers)
        total_w = sum(unit.total_width for unit in units) + cfg.concept_h_gap * max(0, len(units) - 1)
        cursor = span_center - total_w / 2.0
        new_lefts: dict[str, float] = {}
        for unit in units:
            new_lefts[unit.unit_id] = cursor
            cursor += unit.total_width + cfg.concept_h_gap
        _assign_unit_members(level, new_lefts)

    def _snap_half_rows() -> None:
        for half_key in sorted_half_keys:
            phrases = main_half_rows[half_key]
            entries_lp: list[tuple[str, float, float]] = []
            for phrase in phrases:
                ref_xs = [
                    cx
                    for nid in (*phrase.source_ids, *phrase.target_ids)
                    if (cx := _node_center_x(nid)) is not None
                ]
                desired = sum(ref_xs) / len(ref_xs) if ref_xs else phrase_center_x.get(phrase.id, 0.0)
                entries_lp.append((phrase.id, desired, dims[phrase.id][0]))
            entries_lp.sort(key=lambda item: item[1])
            resolved_lp = _resolve_horizontal_overlaps(entries_lp, cfg.phrase_h_gap)
            for pid, left_x in resolved_lp.items():
                phrase_center_x[pid] = left_x + dims[pid][0] / 2.0

    def _quick_main_crossings() -> int:
        level_y_preview = {level: level_index_map[level] * cfg.concept_row_step for level in levels}
        preview_boxes: dict[str, NodeBoxLayout] = {}
        for level in levels:
            for unit in row_units_by_level[level]:
                for member_id in unit.member_ids:
                    box_w, box_h = dims[member_id]
                    preview_boxes[member_id] = NodeBoxLayout(
                        node_id=member_id,
                        kind="concept" if member_id in concept_map else "linking_phrase",
                        x=member_left_x[member_id],
                        y=level_y_preview[level],
                        width=box_w,
                        height=box_h,
                    )
        for half_key in sorted_half_keys:
            upper_idx = level_index_map.get(half_key if half_key in level_y_preview else levels[0], 0)
            mid_y = (upper_idx + 0.5) * cfg.concept_row_step
            for phrase in main_half_rows[half_key]:
                box_w, box_h = dims[phrase.id]
                preview_boxes[phrase.id] = NodeBoxLayout(
                    node_id=phrase.id,
                    kind="linking_phrase",
                    x=phrase_center_x[phrase.id] - box_w / 2.0,
                    y=mid_y,
                    width=box_w,
                    height=box_h,
                )
        main_edges = [
            edge for edge in bipartite.edges if edge.source in preview_boxes and edge.target in preview_boxes
        ]
        return _count_edge_crossings(main_edges, preview_boxes)

    current_crossings = _quick_main_crossings()
    for _swap_round in range(2):
        if current_crossings == 0:
            break
        improved_any = False
        for level in levels[1:]:
            units = row_units_by_level[level]
            if len(units) < 2:
                continue
            for idx in range(len(units) - 1):
                saved_member_lefts = dict(member_left_x)
                saved_unit_centers = dict(unit_center_x)
                saved_phrase_centers = dict(phrase_center_x)

                units[idx], units[idx + 1] = units[idx + 1], units[idx]
                _place_row_by_order(level)
                _snap_half_rows()
                cand_crossings = _quick_main_crossings()
                if cand_crossings < current_crossings:
                    current_crossings = cand_crossings
                    improved_any = True
                else:
                    units[idx], units[idx + 1] = units[idx + 1], units[idx]
                    member_left_x.clear()
                    member_left_x.update(saved_member_lefts)
                    unit_center_x.clear()
                    unit_center_x.update(saved_unit_centers)
                    phrase_center_x.clear()
                    phrase_center_x.update(saved_phrase_centers)
        if not improved_any:
            break

    # Vertical coordinate assignment.
    focus_w, focus_h = dims[FOCUS_NODE_ID]
    root_y = cfg.top_margin + focus_h + cfg.focus_to_root_gap
    level_y = {level: root_y + level_index_map[level] * cfg.concept_row_step for level in levels}

    raw_boxes: dict[str, NodeBoxLayout] = {}

    for level in levels:
        row_top = level_y[level]
        row_concept_height = max(dims[cid][1] for cid in (c.id for c in concepts_by_level[level]))
        row_mid_y = row_top + row_concept_height / 2.0
        for unit in row_units_by_level[level]:
            for member_id in unit.member_ids:
                box_w, box_h = dims[member_id]
                kind = "concept" if member_id in concept_map else "linking_phrase"
                raw_boxes[member_id] = NodeBoxLayout(
                    node_id=member_id,
                    kind=kind,
                    x=member_left_x[member_id],
                    y=row_mid_y - box_h / 2.0,
                    width=box_w,
                    height=box_h,
                    corridor="main",
                )

    for half_key in sorted_half_keys:
        upper_level = half_key if half_key in level_y else levels[0]
        upper_idx = level_index_map.get(upper_level, 0)
        next_idx = min(len(levels) - 1, upper_idx + 1)
        upper_y = level_y[levels[upper_idx]]
        lower_y = level_y[levels[next_idx]]
        upper_max_h = max(dims[c.id][1] for c in concepts_by_level[levels[upper_idx]])
        gap_mid_y = (upper_y + upper_max_h + lower_y) / 2.0 if lower_y > upper_y else upper_y + upper_max_h + 44.0
        for phrase in main_half_rows[half_key]:
            box_w, box_h = dims[phrase.id]
            raw_boxes[phrase.id] = NodeBoxLayout(
                node_id=phrase.id,
                kind="linking_phrase",
                x=phrase_center_x[phrase.id] - box_w / 2.0,
                y=gap_mid_y - box_h / 2.0,
                width=box_w,
                height=box_h,
                corridor="main",
            )

    # Center the Focus Question banner over the Level-0 root concept (or global center).
    if root_id and root_id in raw_boxes:
        root_box = raw_boxes[root_id]
        focus_cx = root_box.x + root_box.width / 2.0
    else:
        all_centers = [box.x + box.width / 2.0 for box in raw_boxes.values()]
        focus_cx = sum(all_centers) / len(all_centers) if all_centers else 0.0
    raw_boxes[FOCUS_NODE_ID] = NodeBoxLayout(
        node_id=FOCUS_NODE_ID,
        kind="focus_question",
        x=focus_cx - focus_w / 2.0,
        y=cfg.top_margin,
        width=focus_w,
        height=focus_h,
        corridor="main",
    )

    # Align cross-level 1:1 linking phrases directly onto their source-to-target rays
    # (center t=0.50, or staggered along the exact ray) for straight CmapTools lines.
    _align_one_to_one_phrases_on_rays(main_half_rows, raw_boxes)

    # Place outer-corridor upward / long-span cross-link phrases snugly outside the
    # local vertical band of nodes they pass beside (never drifting far past unrelated rows).
    main_boxes = list(raw_boxes.values())
    main_min_x = min(box.x for box in main_boxes)
    main_max_x = max(box.x + box.width for box in main_boxes)
    main_mid_x = (main_min_x + main_max_x) / 2.0
    corridor_pad = cfg.corridor_h_gap * 0.7

    def _local_band_bounds(top_y: float, height: float) -> tuple[float, float]:
        band_top = top_y - 36.0
        band_bottom = top_y + height + 36.0
        overlapping = [
            box for box in main_boxes if box.y <= band_bottom and box.y + box.height >= band_top
        ]
        if not overlapping:
            return main_min_x, main_max_x
        return (
            min(box.x for box in overlapping),
            max(box.x + box.width for box in overlapping),
        )

    left_corridor: list[tuple[str, float, float]] = []
    right_corridor: list[tuple[str, float, float]] = []
    for phrase in corridor_phrases:
        endpoints = [raw_boxes[cid] for cid in (*phrase.source_ids, *phrase.target_ids) if cid in raw_boxes]
        if not endpoints:
            continue
        avg_cx = sum(box.x + box.width / 2.0 for box in endpoints) / len(endpoints)
        avg_cy = sum(box.y + box.height / 2.0 for box in endpoints) / len(endpoints)
        _pw, ph = dims[phrase.id]
        if avg_cx >= main_mid_x:
            right_corridor.append((phrase.id, avg_cy, ph))
        else:
            left_corridor.append((phrase.id, avg_cy, ph))

    right_tops = _resolve_vertical_overlaps(right_corridor, cfg.corridor_v_gap)
    for pid, top_y in right_tops.items():
        box_w, box_h = dims[pid]
        _band_min, band_max = _local_band_bounds(top_y, box_h)
        raw_boxes[pid] = NodeBoxLayout(
            node_id=pid,
            kind="linking_phrase",
            x=band_max + corridor_pad,
            y=top_y,
            width=box_w,
            height=box_h,
            corridor="right",
        )

    left_tops = _resolve_vertical_overlaps(left_corridor, cfg.corridor_v_gap)
    for pid, top_y in left_tops.items():
        box_w, box_h = dims[pid]
        band_min, _band_max = _local_band_bounds(top_y, box_h)
        raw_boxes[pid] = NodeBoxLayout(
            node_id=pid,
            kind="linking_phrase",
            x=band_min - corridor_pad - box_w,
            y=top_y,
            width=box_w,
            height=box_h,
            corridor="left",
        )

    # Shift coordinates into positive canvas space with clean left margin.
    global_min_x = min(box.x for box in raw_boxes.values())
    shift_x = cfg.left_margin - global_min_x
    final_boxes: dict[str, NodeBoxLayout] = {}
    for node_id, box in raw_boxes.items():
        final_boxes[node_id] = NodeBoxLayout(
            node_id=box.node_id,
            kind=box.kind,
            x=round(box.x + shift_x, 1),
            y=round(box.y, 1),
            width=box.width,
            height=box.height,
            corridor=box.corridor,
        )

    phrase_neighbors: dict[str, list[str]] = {
        phrase.id: [*phrase.source_ids, *phrase.target_ids]
        for phrase in bipartite.linking_phrases
    }
    edge_routes: dict[str, EdgeRouteLayout] = {}
    for edge in bipartite.edges:
        if edge.source in final_boxes and edge.target in final_boxes:
            edge_routes[edge.id] = _choose_edge_route(edge, final_boxes, phrase_neighbors)

    crossings = _count_edge_crossings(bipartite.edges, final_boxes)
    canvas_width = max(box.x + box.width for box in final_boxes.values()) + cfg.left_margin
    canvas_height = max(box.y + box.height for box in final_boxes.values()) + cfg.top_margin * 2.0

    return NovakLayoutResult(
        nodes=final_boxes,
        edges=edge_routes,
        branch_order=branch_order,
        crossing_count=crossings,
        canvas_width=round(canvas_width, 1),
        canvas_height=round(canvas_height, 1),
    )
