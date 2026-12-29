"""
AI-assisted one-click layout for user-drawn or edited Novak concept maps.

Pipeline:
1. Losslessly parse any MindGraph concept-map Canvas Spec (hand-drawn direct edges,
   existing bipartite linking phrases, unlabeled edges, isolated concepts, custom
   node styles, and optional focus-question banner).
2. Infer semantic hierarchy (root concept, abstraction levels 0..8, balanced
   branch groups, concept/example role, cross-links, and horizontal chains) via
   a lightweight LLM call — strictly forbidden from adding, deleting, or renaming
   user nodes/propositions — with automatic deterministic topology fallback.
3. Fold shared linking phrases (1:N, N:1, M:N) via `fold_to_bipartite` and compute
   collision-free Sugiyama coordinates via `compute_novak_layout`, honoring real
   frontend `measured_dims`.
4. Merge computed coordinates back into the original Canvas Spec while preserving
   node IDs, custom styles/theme, dangling phrases, and isolated concepts.
"""

from __future__ import annotations

import copy
import json
import logging
import re
from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Literal

from agents.core.json_parser import extract_json_from_response
from agents.core.llm_spec_stream import JSON_OBJECT_RESPONSE_FORMAT, dispatch_llm_chat
from agents.novak_concept_map.bipartite_folder import fold_to_bipartite
from agents.novak_concept_map.layout_engine import (
    FOCUS_NODE_ID,
    LayoutConfig,
    compute_novak_layout,
    estimate_text_box,
)
from agents.novak_concept_map.mindgraph_adapter import (
    CONCEPT_NODE_STYLE,
    NOVAK_DEFAULT_THEME_ID,
    ROOT_NODE_STYLE,
    UNIFIED_EDGE_STYLE,
)
from agents.novak_concept_map.pipeline import (
    PASSTHROUGH_LLM_ERRORS,
    LLMStageCaller,
    LLMStageRequest,
    detect_prompt_language,
    preserve_user_focus_question,
)
from agents.novak_concept_map.prompts import is_zh_language
from agents.novak_concept_map.schema import (
    BipartiteConceptMap,
    BipartiteLinkingPhrase,
    ConceptNodeKind,
    LayoutHintKind,
    NodeBoxLayout,
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
)
from services.utils.error_types import JSON_PARSE_ERRORS, LLM_CALL_FAILURES

logger = logging.getLogger(__name__)

LayoutMode = Literal["ai", "fast"]

_EMPTY_NODE_SENTINEL_PREFIX = "__EMPTY_LP_NODE__"
_EMPTY_DIRECT_SENTINEL_PREFIX = "__EMPTY_LP_DIRECT__"
_SENTINEL_SUFFIX = "__"
_UNFOLDED_DIRECT_SEP = "\u2063"
_COMPONENT_H_GAP = 84.0
_ISOLATED_TOP_GAP = 72.0
_ISOLATED_H_GAP = 48.0
_ISOLATED_V_GAP = 40.0
_ISOLATED_MAX_PER_ROW = 6
_DANGLING_OFFSET_Y = 56.0
_FOCUS_TOP_MARGIN = 16.0
_FOCUS_TO_ROOT_GAP = 34.0
_BRANCH_GROUP_SAFE_RE = re.compile(r"[^a-zA-Z0-9_\u4e00-\u9fff-]+")


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _clean_text(value: Any) -> str:
    return " ".join(str(value or "").strip().split())


def _norm_phrase(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _node_pos(node: dict[str, Any]) -> tuple[float, float]:
    pos = node.get("position")
    if isinstance(pos, dict):
        try:
            return float(pos.get("x", 0.0)), float(pos.get("y", 0.0))
        except (TypeError, ValueError):
            return 0.0, 0.0
    return 0.0, 0.0


def _is_phrase_node(node: dict[str, Any]) -> bool:
    ntype = str(node.get("type") or "")
    data = _as_dict(node.get("data"))
    return ntype == "linking_phrase" or str(data.get("novakRole") or "") == "linking_phrase"


def _is_focus_candidate(node: dict[str, Any], connected_ids: set[str]) -> bool:
    nid = str(node.get("id") or "")
    ntype = str(node.get("type") or "")
    data = _as_dict(node.get("data"))
    role = str(data.get("novakRole") or "")
    if nid == FOCUS_NODE_ID or role == "focus_question":
        return True
    if ntype == "topic" and role != "root" and nid not in connected_ids:
        return True
    return False


def _is_empty_node_sentinel(label: str) -> bool:
    return label.startswith(_EMPTY_NODE_SENTINEL_PREFIX) and label.endswith(_SENTINEL_SUFFIX)


def _is_empty_direct_sentinel(label: str) -> bool:
    return label.startswith(_EMPTY_DIRECT_SENTINEL_PREFIX) and label.endswith(_SENTINEL_SUFFIX)


def _extract_sentinel_id(label: str, prefix: str) -> str:
    return label[len(prefix) : -len(_SENTINEL_SUFFIX)]


def _normalize_measured_dims(
    raw_dims: dict[str, dict[str, float]] | None,
) -> dict[str, tuple[float, float]]:
    out: dict[str, tuple[float, float]] = {}
    if not isinstance(raw_dims, dict):
        return out
    for node_id, box in raw_dims.items():
        if not isinstance(box, dict):
            continue
        try:
            w = float(box.get("width", 0.0))
            h = float(box.get("height", 0.0))
        except (TypeError, ValueError):
            continue
        if w >= 24.0 and h >= 16.0:
            out[str(node_id)] = (round(w, 1), round(h, 1))
    return out


@dataclass
class _RawProposition:
    index: int
    source_id: str
    target_id: str
    phrase_text: str
    phrase_node_id: str | None
    is_direct: bool
    explicit_cross: bool
    direct_edge: dict[str, Any] | None = None
    in_edge: dict[str, Any] | None = None
    out_edge: dict[str, Any] | None = None


@dataclass
class _DanglingPhrase:
    node: dict[str, Any]
    attached_concept_id: str | None
    attached_edge: dict[str, Any] | None


@dataclass
class _ParsedCanvas:
    focus_node: dict[str, Any] | None
    focus_question: str
    language: str
    concepts: dict[str, dict[str, Any]]
    concept_order: list[str]
    phrase_nodes: dict[str, dict[str, Any]]
    propositions: list[_RawProposition]
    dangling_phrases: list[_DanglingPhrase]
    extra_nodes: list[dict[str, Any]]
    default_edge_style: dict[str, Any]
    explicit_root_id: str | None


@dataclass(frozen=True)
class NovakRelayoutSummary:
    """Compact telemetry returned alongside the relaid-out Canvas Spec."""

    mode_requested: LayoutMode
    ai_used: bool
    fallback_used: bool
    folded_shared_phrases: bool
    concept_count: int
    proposition_count: int
    phrase_node_count: int
    isolated_concept_count: int
    component_count: int
    root_concept_id: str | None
    crossing_count: int
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "mode_requested": self.mode_requested,
            "ai_used": self.ai_used,
            "fallback_used": self.fallback_used,
            "folded_shared_phrases": self.folded_shared_phrases,
            "concept_count": self.concept_count,
            "proposition_count": self.proposition_count,
            "phrase_node_count": self.phrase_node_count,
            "isolated_concept_count": self.isolated_concept_count,
            "component_count": self.component_count,
            "root_concept_id": self.root_concept_id,
            "crossing_count": self.crossing_count,
            "warnings": list(self.warnings),
        }


@dataclass(frozen=True)
class NovakRelayoutResult:
    """Complete response payload of `run_novak_canvas_relayout`."""

    success: bool
    mutated: bool
    spec: dict[str, Any]
    summary: NovakRelayoutSummary


def _parse_canvas(spec: dict[str, Any], language_hint: str) -> _ParsedCanvas:
    raw_nodes = [n for n in _as_list(spec.get("nodes")) if isinstance(n, dict)]
    raw_conns = [c for c in _as_list(spec.get("connections")) if isinstance(c, dict)]

    # Pre-scan connected node IDs so a legacy `type: "topic"` node with actual edges
    # is preserved as the root concept instead of being treated as a disconnected banner.
    connected_ids: set[str] = set()
    default_edge_style: dict[str, Any] = dict(UNIFIED_EDGE_STYLE)
    for conn in raw_conns:
        src = str(conn.get("source") or "").strip()
        tgt = str(conn.get("target") or "").strip()
        if src and tgt and src != tgt:
            connected_ids.add(src)
            connected_ids.add(tgt)
        cstyle = conn.get("style")
        if isinstance(cstyle, dict) and cstyle.get("strokeColor"):
            default_edge_style = {
                **UNIFIED_EDGE_STYLE,
                **{k: v for k, v in cstyle.items() if v is not None},
            }

    focus_node: dict[str, Any] | None = None
    raw_focus_text = str(spec.get("focus_question") or spec.get("topic") or "").strip()
    concepts: dict[str, dict[str, Any]] = {}
    concept_order: list[str] = []
    phrase_nodes: dict[str, dict[str, Any]] = {}
    extra_nodes: list[dict[str, Any]] = []
    explicit_root_id: str | None = None

    for item in raw_nodes:
        nid = str(item.get("id") or "").strip()
        if not nid:
            continue
        ntype = str(item.get("type") or "")
        if ntype == "boundary":
            extra_nodes.append(copy.deepcopy(item))
            continue
        if focus_node is None and _is_focus_candidate(item, connected_ids):
            focus_node = copy.deepcopy(item)
            ftext = _clean_text(item.get("text"))
            if ftext:
                raw_focus_text = ftext
            continue
        if _is_phrase_node(item):
            phrase_nodes[nid] = copy.deepcopy(item)
            continue
        concepts[nid] = copy.deepcopy(item)
        concept_order.append(nid)
        data = _as_dict(item.get("data"))
        if explicit_root_id is None and (
            data.get("novakRole") == "root" or (ntype == "topic" and nid in connected_ids)
        ):
            explicit_root_id = nid

    focus_node_id = str(focus_node.get("id") or "") if focus_node is not None else None
    focus_question = preserve_user_focus_question(raw_focus_text)
    sample_text = focus_question or " ".join(
        _clean_text(concepts[cid].get("text")) for cid in concept_order[:8]
    )
    resolved_lang = detect_prompt_language(sample_text, fallback=language_hint or "zh")
    if not focus_question:
        focus_question = "概念图" if is_zh_language(resolved_lang) else "Concept Map"

    # Reconstruct bipartite propositions and direct concept-to-concept connections.
    phrase_in: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    phrase_out: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    phrase_all_edges: dict[str, list[tuple[str, dict[str, Any], str]]] = defaultdict(list)
    raw_direct_edges: list[tuple[str, str, str, dict[str, Any]]] = []

    for conn in raw_conns:
        src = str(conn.get("source") or "").strip()
        tgt = str(conn.get("target") or "").strip()
        if not src or not tgt or src == tgt:
            continue
        if focus_node_id and (src == focus_node_id or tgt == focus_node_id):
            continue

        arrow_dir = str(conn.get("arrowheadDirection") or "target").strip().lower()
        eff_src, eff_tgt = (tgt, src) if arrow_dir == "source" else (src, tgt)

        if eff_src in concepts and eff_tgt in phrase_nodes:
            phrase_in[eff_tgt].append((eff_src, conn))
            phrase_all_edges[eff_tgt].append((eff_src, conn, "in"))
        elif eff_src in phrase_nodes and eff_tgt in concepts:
            phrase_out[eff_src].append((eff_tgt, conn))
            phrase_all_edges[eff_src].append((eff_tgt, conn, "out"))
        elif eff_src in concepts and eff_tgt in concepts:
            label = _clean_text(conn.get("label"))
            raw_direct_edges.append((eff_src, eff_tgt, label, conn))

    propositions: list[_RawProposition] = []
    dangling_phrases: list[_DanglingPhrase] = []
    seen_triples: set[tuple[str, str, str]] = set()

    for pid, pnode in phrase_nodes.items():
        ptext = _clean_text(pnode.get("text"))
        pdata = _as_dict(pnode.get("data"))
        explicit_cross = bool(pdata.get("isCrossLink", False))
        ins = list(phrase_in.get(pid, []))
        outs = list(phrase_out.get(pid, []))

        # Recover hand-drawn phrases where user wired >=2 edges all inward or all outward.
        if (not ins or not outs) and len(ins) + len(outs) >= 2:
            combined = ins + outs
            distinct_concepts: list[tuple[str, dict[str, Any]]] = []
            seen_c: set[str] = set()
            for cid, edge in combined:
                if cid not in seen_c:
                    seen_c.add(cid)
                    distinct_concepts.append((cid, edge))
            if len(distinct_concepts) >= 2:
                # Prefer edge with explicit arrowhead into concept as target; else sort by Y.
                explicit_targets = [
                    (cid, edge)
                    for cid, edge in distinct_concepts
                    if (
                        str(edge.get("target") or "") == cid
                        and str(edge.get("arrowheadDirection") or "target").lower() == "target"
                    )
                    or (
                        str(edge.get("source") or "") == cid
                        and str(edge.get("arrowheadDirection") or "").lower() == "source"
                    )
                ]
                if explicit_targets and len(explicit_targets) < len(distinct_concepts):
                    tgt_set = {cid for cid, _ in explicit_targets}
                    outs = explicit_targets
                    ins = [(cid, edge) for cid, edge in distinct_concepts if cid not in tgt_set]
                else:
                    ordered_by_y = sorted(
                        distinct_concepts,
                        key=lambda item: (_node_pos(concepts[item[0]])[1], _node_pos(concepts[item[0]])[0]),
                    )
                    ins = [ordered_by_y[0]]
                    outs = ordered_by_y[1:]

        emitted_any = False
        for src_id, in_edge in ins:
            for tgt_id, out_edge in outs:
                if src_id == tgt_id:
                    continue
                tkey = (src_id, _norm_phrase(ptext), tgt_id)
                if tkey in seen_triples:
                    continue
                seen_triples.add(tkey)
                propositions.append(
                    _RawProposition(
                        index=len(propositions) + 1,
                        source_id=src_id,
                        target_id=tgt_id,
                        phrase_text=ptext,
                        phrase_node_id=pid,
                        is_direct=False,
                        explicit_cross=explicit_cross,
                        in_edge=copy.deepcopy(in_edge),
                        out_edge=copy.deepcopy(out_edge),
                    )
                )
                emitted_any = True

        if not emitted_any:
            attached = phrase_all_edges.get(pid, [])
            if attached:
                attached_cid, attached_edge, _ = attached[0]
                dangling_phrases.append(
                    _DanglingPhrase(
                        node=pnode,
                        attached_concept_id=attached_cid,
                        attached_edge=copy.deepcopy(attached_edge),
                    )
                )
            else:
                dangling_phrases.append(
                    _DanglingPhrase(node=pnode, attached_concept_id=None, attached_edge=None)
                )

    for src_id, tgt_id, label, edge in raw_direct_edges:
        tkey = (src_id, _norm_phrase(label), tgt_id)
        if tkey in seen_triples:
            continue
        seen_triples.add(tkey)
        propositions.append(
            _RawProposition(
                index=len(propositions) + 1,
                source_id=src_id,
                target_id=tgt_id,
                phrase_text=label,
                phrase_node_id=None,
                is_direct=True,
                explicit_cross=False,
                direct_edge=copy.deepcopy(edge),
            )
        )

    return _ParsedCanvas(
        focus_node=focus_node,
        focus_question=focus_question,
        language=resolved_lang,
        concepts=concepts,
        concept_order=concept_order,
        phrase_nodes=phrase_nodes,
        propositions=propositions,
        dangling_phrases=dangling_phrases,
        extra_nodes=extra_nodes,
        default_edge_style=default_edge_style,
        explicit_root_id=explicit_root_id,
    )


def _split_components(
    concept_order: list[str],
    concepts: dict[str, dict[str, Any]],
    propositions: list[_RawProposition],
    explicit_root_id: str | None,
) -> tuple[list[list[str]], list[str]]:
    """Partition concepts into connected components (>=2 nodes) and isolated concepts."""
    adj: dict[str, set[str]] = {cid: set() for cid in concept_order}
    for prop in propositions:
        if prop.source_id in adj and prop.target_id in adj:
            adj[prop.source_id].add(prop.target_id)
            adj[prop.target_id].add(prop.source_id)

    visited: set[str] = set()
    multi_components: list[list[str]] = []
    isolated: list[str] = []

    for cid in concept_order:
        if cid in visited:
            continue
        if not adj[cid]:
            visited.add(cid)
            isolated.append(cid)
            continue
        comp: list[str] = []
        queue: deque[str] = deque([cid])
        visited.add(cid)
        while queue:
            cur = queue.popleft()
            comp.append(cur)
            for nxt in adj[cur]:
                if nxt not in visited:
                    visited.add(nxt)
                    queue.append(nxt)
        multi_components.append(comp)

    def _component_sort_key(comp: list[str]) -> tuple[int, int, float, float]:
        has_root = 0 if (explicit_root_id and explicit_root_id in comp) else 1
        min_y = min(_node_pos(concepts[c])[1] for c in comp)
        min_x = min(_node_pos(concepts[c])[0] for c in comp)
        return (has_root, -len(comp), min_y, min_x)

    multi_components.sort(key=_component_sort_key)
    isolated.sort(key=lambda c: (_node_pos(concepts[c])[1], _node_pos(concepts[c])[0]))
    return multi_components, isolated


@dataclass
class _ComponentHierarchy:
    root_id: str
    levels: dict[str, int]
    branches: dict[str, str]
    node_types: dict[str, ConceptNodeKind]
    branch_order: list[str]
    prop_cross: dict[int, bool]
    prop_hint: dict[int, LayoutHintKind]


def _deterministic_component_hierarchy(
    comp_ids: list[str],
    concepts: dict[str, dict[str, Any]],
    comp_props: list[_RawProposition],
    explicit_root_id: str | None,
) -> _ComponentHierarchy:
    """Compute a clean topology + visual-Y fallback hierarchy for one connected component."""
    comp_set = set(comp_ids)
    in_deg: dict[str, int] = {cid: 0 for cid in comp_ids}
    out_adj: dict[str, list[str]] = defaultdict(list)
    undirected_adj: dict[str, list[str]] = defaultdict(list)

    for prop in comp_props:
        if prop.source_id in comp_set and prop.target_id in comp_set:
            in_deg[prop.target_id] += 1
            out_adj[prop.source_id].append(prop.target_id)
            undirected_adj[prop.source_id].append(prop.target_id)
            undirected_adj[prop.target_id].append(prop.source_id)

    root_id: str | None = explicit_root_id if explicit_root_id in comp_set else None
    if root_id is None:
        for cid in comp_ids:
            data = _as_dict(concepts[cid].get("data"))
            if data.get("level") == 0:
                root_id = cid
                break
    if root_id is None:
        root_id = min(
            comp_ids,
            key=lambda cid: (
                0 if in_deg[cid] == 0 else 1,
                -len(out_adj[cid]),
                _node_pos(concepts[cid])[1],
                _node_pos(concepts[cid])[0],
            ),
        )

    levels: dict[str, int] = {root_id: 0}
    branches: dict[str, str] = {root_id: "root"}
    branch_order: list[str] = []

    queue: deque[str] = deque([root_id])
    branch_counter = 0
    while queue:
        cur = queue.popleft()
        cur_lvl = levels[cur]
        cur_branch = branches[cur]
        children = sorted(
            out_adj.get(cur, []),
            key=lambda nid: (_node_pos(concepts[nid])[0], _node_pos(concepts[nid])[1]),
        )
        for nxt in children:
            if nxt in levels:
                continue
            levels[nxt] = min(8, cur_lvl + 1)
            if cur == root_id:
                branch_counter += 1
                bname = f"branch_{branch_counter}"
                branches[nxt] = bname
                if bname not in branch_order:
                    branch_order.append(bname)
            else:
                branches[nxt] = cur_branch
            queue.append(nxt)

    # Undirected pass for nodes only reachable via reversed arrows.
    uqueue: deque[str] = deque(levels.keys())
    while uqueue:
        cur = uqueue.popleft()
        for nxt in sorted(
            undirected_adj.get(cur, []),
            key=lambda nid: (_node_pos(concepts[nid])[0], _node_pos(concepts[nid])[1]),
        ):
            if nxt in levels:
                continue
            levels[nxt] = min(8, levels[cur] + 1)
            if branches[cur] == "root":
                branch_counter += 1
                bname = f"branch_{branch_counter}"
                branches[nxt] = bname
                if bname not in branch_order:
                    branch_order.append(bname)
            else:
                branches[nxt] = branches[cur]
            uqueue.append(nxt)

    node_types: dict[str, ConceptNodeKind] = {}
    for cid in comp_ids:
        data = _as_dict(concepts[cid].get("data"))
        role = str(data.get("novakRole") or "")
        node_types[cid] = "example" if role == "example" else "concept"

    prop_cross: dict[int, bool] = {}
    prop_hint: dict[int, LayoutHintKind] = {}
    for prop in comp_props:
        s_lvl = levels[prop.source_id]
        t_lvl = levels[prop.target_id]
        s_br = branches[prop.source_id]
        t_br = branches[prop.target_id]
        cross_branch = s_br != "root" and t_br != "root" and s_br != t_br
        prop_cross[prop.index] = bool(prop.explicit_cross or cross_branch or s_lvl >= t_lvl)
        prop_hint[prop.index] = "vertical"

    return _ComponentHierarchy(
        root_id=root_id,
        levels=levels,
        branches=branches,
        node_types=node_types,
        branch_order=branch_order,
        prop_cross=prop_cross,
        prop_hint=prop_hint,
    )


def _sanitize_branch_name(raw: Any, fallback: str) -> str:
    text = _clean_text(raw)
    if not text:
        return fallback
    cleaned = _BRANCH_GROUP_SAFE_RE.sub("_", text).strip("_")
    return cleaned[:40] or fallback


def _build_semantic_hierarchy_prompt(
    parsed: _ParsedCanvas,
    components: list[list[str]],
) -> str:
    """Build a compact JSON-only prompt asking the LLM for semantic Novak hierarchy."""
    is_zh = is_zh_language(parsed.language)
    connected_ids = [cid for comp in components for cid in comp]
    comp_index_by_id = {cid: idx + 1 for idx, comp in enumerate(components) for cid in comp}

    concept_lines: list[str] = []
    for cid in connected_ids:
        node = parsed.concepts[cid]
        label = _clean_text(node.get("text")) or "(空)"
        x, y = _node_pos(node)
        comp_tag = f", cluster={comp_index_by_id[cid]}" if len(components) > 1 else ""
        concept_lines.append(f'- id="{cid}" | label="{label}" | pos=({round(x)},{round(y)}){comp_tag}')

    prop_lines: list[str] = []
    for prop in parsed.propositions:
        s_label = _clean_text(parsed.concepts[prop.source_id].get("text")) or prop.source_id
        t_label = _clean_text(parsed.concepts[prop.target_id].get("text")) or prop.target_id
        phrase = prop.phrase_text or ("(无连接词)" if is_zh else "(unlabeled)")
        prop_lines.append(
            f'- index={prop.index}: "{prop.source_id}"({s_label}) --[{phrase}]--> "{prop.target_id}"({t_label})'
        )

    focus_line = parsed.focus_question or ("无" if is_zh else "None")
    cluster_hint = (
        f"\nNote: The canvas has {len(components)} disconnected clusters (cluster=1..{len(components)}). "
        "Assign level=0 to the single most general concept inside EACH cluster."
        if len(components) > 1
        else ""
    )

    if is_zh:
        return (
            "你是诺瓦克（Novak）概念图语义层次与布局规划专家。\n"
            "用户已经在画布上自己绘制了概念图，你需要**只基于现有节点和命题的语义逻辑**，"
            "为布局引擎规划最佳的“自上而下抽象层级、核心根概念、分支归属与交叉连接”。\n\n"
            "【严格硬约束】\n"
            "1. 绝对禁止新增、删除或改写任何概念节点 ID 或文本，只对下方列出的全部概念 ID 分配层级属性。\n"
            "2. 找出最宏观、最能统领全局（最契合焦点问题）的概念作为顶层根概念 `level: 0`，`branch_group: \"root\"`。\n"
            "3. 按诺瓦克“由一般到具体”原则为其余概念分配 `level`（1=一级主干概念，2=二级细化机制/要素，3~6=更具体的子概念或具体例子）。\n"
            "4. 将属于同一语义脉络的子树归入同一个 `branch_group`（如 \"branch_1\", \"branch_2\", \"branch_3\"），尽量让各分支宽度均衡，并给出从左到右的自然阅读顺序 `branch_order`。\n"
            "5. 尽量让大多数主干命题满足 `level(起点) < level(终点)`（自上而下自然流动）；"
            "对于跨分支综合连线、同层横向关联或向上反馈回指的命题，将 `is_cross_link` 设为 `true`。\n"
            "6. 具体实例/个案节点的 `node_type` 设为 `\"example\"`，其余设为 `\"concept\"`。\n"
            "7. 仅返回合法 JSON，不要任何解释或 Markdown 代码块之外的文字。\n"
            f"{cluster_hint}\n\n"
            f"焦点问题：{focus_line}\n\n"
            "现有概念节点：\n"
            + "\n".join(concept_lines)
            + "\n\n现有有向命题：\n"
            + "\n".join(prop_lines)
            + "\n\n请返回如下 JSON 结构：\n"
            + json.dumps(
                {
                    "root_concept_id": "主图顶层核心概念ID",
                    "branch_order": ["branch_1", "branch_2"],
                    "concepts": [
                        {"id": "概念ID", "level": 0, "branch_group": "root", "node_type": "concept"}
                    ],
                    "propositions": [
                        {"index": 1, "is_cross_link": False, "layout_hint": "vertical"}
                    ],
                },
                ensure_ascii=False,
            )
        )

    return (
        "You are an expert in Novak hierarchical concept-map semantics and layout planning.\n"
        "A user has drawn a concept map on the canvas. Your ONLY job is to assign semantic "
        "abstraction levels, root concept(s), balanced branch groups, and cross-link flags "
        "for the deterministic layout engine.\n\n"
        "STRICT RULES:\n"
        "1. NEVER add, delete, or rename any concept ID or proposition. Assign attributes ONLY to the listed IDs.\n"
        "2. Pick the most inclusive concept aligned with the focus question as `level: 0` with `branch_group: \"root\"`.\n"
        "3. Assign remaining concepts `level` from 1 (primary sub-concepts) down to 2..6 (specific details/examples).\n"
        "4. Group semantically cohesive subtrees into balanced `branch_group` labels (e.g. \"branch_1\", \"branch_2\") "
        "and provide left-to-right `branch_order`.\n"
        "5. Keep primary hierarchical propositions flowing top-down (`level(source) < level(target)`); "
        "set `is_cross_link: true` for cross-branch synthesis links, same-level bridges, or upward feedback loops.\n"
        "6. Set `node_type: \"example\"` for concrete instances and `\"concept\"` otherwise.\n"
        "7. Return ONLY a single valid JSON object.\n"
        f"{cluster_hint}\n\n"
        f"Focus question: {focus_line}\n\n"
        "Concepts:\n"
        + "\n".join(concept_lines)
        + "\n\nPropositions:\n"
        + "\n".join(prop_lines)
        + "\n\nReturn JSON with keys: root_concept_id, branch_order, concepts, propositions."
    )


def _merge_llm_hierarchy_for_component(
    comp_ids: list[str],
    comp_props: list[_RawProposition],
    fallback: _ComponentHierarchy,
    llm_payload: dict[str, Any],
    *,
    is_primary_component: bool,
) -> _ComponentHierarchy:
    """Apply and deterministically sanitize LLM hierarchy assignments for one component."""
    comp_set = set(comp_ids)
    raw_concepts = {
        str(item.get("id") or "").strip(): item
        for item in _as_list(llm_payload.get("concepts"))
        if isinstance(item, dict) and str(item.get("id") or "").strip() in comp_set
    }
    raw_props = {
        int(item["index"]): item
        for item in _as_list(llm_payload.get("propositions"))
        if isinstance(item, dict) and isinstance(item.get("index"), int)
    }

    # Resolve component root.
    llm_root = str(llm_payload.get("root_concept_id") or "").strip()
    if is_primary_component and llm_root in comp_set:
        root_id = llm_root
    else:
        lvl0_candidates = [
            cid
            for cid in comp_ids
            if cid in raw_concepts and raw_concepts[cid].get("level") == 0
        ]
        if lvl0_candidates:
            root_id = lvl0_candidates[0]
        else:
            root_id = fallback.root_id

    levels: dict[str, int] = {}
    branches: dict[str, str] = {}
    node_types: dict[str, ConceptNodeKind] = {}

    for cid in comp_ids:
        entry = raw_concepts.get(cid)
        if cid == root_id:
            levels[cid] = 0
            branches[cid] = "root"
        elif entry is not None:
            raw_lvl = entry.get("level")
            try:
                lvl = int(raw_lvl)
            except (TypeError, ValueError):
                lvl = fallback.levels[cid]
            levels[cid] = max(1, min(8, lvl))
            raw_bg = _sanitize_branch_name(entry.get("branch_group"), fallback.branches[cid])
            branches[cid] = raw_bg if raw_bg != "root" else fallback.branches[cid]
            if branches[cid] == "root":
                branches[cid] = "branch_1"
        else:
            levels[cid] = max(1, fallback.levels[cid])
            branches[cid] = fallback.branches[cid] if fallback.branches[cid] != "root" else "branch_1"

        if entry is not None and str(entry.get("node_type") or "").strip().lower() == "example":
            node_types[cid] = "example"
        else:
            node_types[cid] = fallback.node_types[cid]

    # Normalize level gaps (e.g., if levels jumped 0 -> 2 -> 4, compact to 0 -> 1 -> 2).
    unique_lvls = sorted(set(levels.values()))
    if unique_lvls and unique_lvls[0] == 0:
        compact_map = {lvl: idx for idx, lvl in enumerate(unique_lvls)}
        levels = {cid: compact_map[lvl] for cid, lvl in levels.items()}

    # Build clean branch_order honoring LLM order first, then any remaining branch names.
    branch_order: list[str] = []
    present_branches = {branches[cid] for cid in comp_ids if branches[cid] != "root"}
    for raw_b in _as_list(llm_payload.get("branch_order")):
        bname = _sanitize_branch_name(raw_b, "")
        if bname and bname in present_branches and bname not in branch_order:
            branch_order.append(bname)
    for cid in comp_ids:
        bname = branches[cid]
        if bname != "root" and bname not in branch_order:
            branch_order.append(bname)

    # Reconcile proposition cross-link & horizontal-chain hints with assigned levels.
    prop_cross: dict[int, bool] = {}
    prop_hint: dict[int, LayoutHintKind] = {}
    for prop in comp_props:
        p_entry = raw_props.get(prop.index)
        s_lvl = levels[prop.source_id]
        t_lvl = levels[prop.target_id]
        s_br = branches[prop.source_id]
        t_br = branches[prop.target_id]

        raw_hint = str(p_entry.get("layout_hint") or "").strip().lower() if p_entry else ""
        hint: LayoutHintKind = (
            "horizontal_chain" if raw_hint == "horizontal_chain" and s_lvl == t_lvl else "vertical"
        )
        prop_hint[prop.index] = hint

        llm_cross = bool(p_entry.get("is_cross_link", False)) if p_entry is not None else False
        if s_lvl > t_lvl:
            prop_cross[prop.index] = True
        elif s_lvl == t_lvl and hint != "horizontal_chain":
            prop_cross[prop.index] = True
        elif s_br != "root" and t_br != "root" and s_br != t_br:
            prop_cross[prop.index] = True
        else:
            prop_cross[prop.index] = bool(llm_cross or prop.explicit_cross)

    return _ComponentHierarchy(
        root_id=root_id,
        levels=levels,
        branches=branches,
        node_types=node_types,
        branch_order=branch_order,
        prop_cross=prop_cross,
        prop_hint=prop_hint,
    )


async def _call_semantic_hierarchy_llm(
    parsed: _ParsedCanvas,
    components: list[list[str]],
    *,
    model: str,
    llm_caller: LLMStageCaller | None,
    dispatch_kwargs: dict[str, Any] | None,
) -> dict[str, Any] | None:
    prompt = _build_semantic_hierarchy_prompt(parsed, components)

    async def _default_caller(req: LLMStageRequest) -> str | dict[Any, Any]:
        return await dispatch_llm_chat(
            phase_emit=None,
            prompt=req.prompt,
            model=model,
            structured_json=True,
            response_format=JSON_OBJECT_RESPONSE_FORMAT,
            max_tokens=req.max_tokens,
            temperature=req.temperature,
            diagram_type="concept_map",
            request_type="novak_auto_layout",
            **(dispatch_kwargs or {}),
        )

    caller = llm_caller or _default_caller
    raw = await caller(
        LLMStageRequest(
            stage_name="novak_auto_layout",
            prompt=prompt,
            max_tokens=1800,
            temperature=0.1,
        )
    )
    extracted = raw if isinstance(raw, dict) else extract_json_from_response(str(raw))
    return extracted if isinstance(extracted, dict) else None


def _build_component_ir(
    parsed: _ParsedCanvas,
    comp_ids: list[str],
    comp_props: list[_RawProposition],
    hierarchy: _ComponentHierarchy,
    *,
    fold_shared_phrases: bool,
) -> tuple[NovakGraphIR, dict[str, _RawProposition], dict[str, str]]:
    """Build NovakGraphIR for one component, preserving empty linking phrases via sentinels."""
    ir_concepts: list[NovakConcept] = []
    for cid in comp_ids:
        raw_text = _clean_text(parsed.concepts[cid].get("text"))
        ir_concepts.append(
            NovakConcept(
                id=cid,
                label=raw_text or " ",
                level=hierarchy.levels[cid],
                branch_group=hierarchy.branches[cid],
                node_type=hierarchy.node_types[cid],
            )
        )

    ir_props: list[NovakProposition] = []
    direct_sentinel_map: dict[str, _RawProposition] = {}
    empty_node_sentinel_map: dict[str, str] = {}

    for prop in comp_props:
        if prop.phrase_text:
            phrase_label = prop.phrase_text
            if not fold_shared_phrases:
                # Keep every distinct original edge/phrase separate when folding is disabled.
                tag = prop.phrase_node_id or f"dir_{prop.index}"
                phrase_label = f"{prop.phrase_text}{_UNFOLDED_DIRECT_SEP}{tag}"
        elif prop.phrase_node_id is not None:
            sentinel = f"{_EMPTY_NODE_SENTINEL_PREFIX}{prop.phrase_node_id}{_SENTINEL_SUFFIX}"
            phrase_label = sentinel
            empty_node_sentinel_map[sentinel] = prop.phrase_node_id
        else:
            sentinel = f"{_EMPTY_DIRECT_SENTINEL_PREFIX}{prop.index}{_SENTINEL_SUFFIX}"
            phrase_label = sentinel
            direct_sentinel_map[sentinel] = prop

        ir_props.append(
            NovakProposition(
                from_concept=prop.source_id,
                linking_phrase=phrase_label,
                to_concept=prop.target_id,
                is_cross_link=hierarchy.prop_cross.get(prop.index, False),
                layout_hint=hierarchy.prop_hint.get(prop.index, "vertical"),
            )
        )

    ir = NovakGraphIR(
        focus_question=parsed.focus_question,
        language=parsed.language,
        root_concept_id=hierarchy.root_id,
        branch_order=list(hierarchy.branch_order),
        concepts=ir_concepts,
        propositions=ir_props,
    )
    return ir, direct_sentinel_map, empty_node_sentinel_map


def _match_folded_phrases_to_originals(
    bipartite: BipartiteConceptMap,
    comp_props: list[_RawProposition],
    empty_node_sentinel_map: dict[str, str],
) -> dict[str, str]:
    """Map folded BipartiteLinkingPhrase.id -> original canvas linking_phrase node ID when unambiguous."""
    # Group original phrase_node_ids by (normalized_text, src, tgt)
    orig_by_triple: dict[tuple[str, str, str], str] = {}
    for prop in comp_props:
        if prop.phrase_node_id:
            orig_by_triple[(prop.source_id, _norm_phrase(prop.phrase_text), prop.target_id)] = (
                prop.phrase_node_id
            )

    used_orig_ids: set[str] = set()
    mapping: dict[str, str] = {}

    for phrase in bipartite.linking_phrases:
        label = phrase.label
        if label in empty_node_sentinel_map:
            cand_id = empty_node_sentinel_map[label]
            if cand_id not in used_orig_ids:
                mapping[phrase.id] = cand_id
                used_orig_ids.add(cand_id)
            continue

        clean_label = label.split(_UNFOLDED_DIRECT_SEP, 1)[0]
        norm_l = _norm_phrase(clean_label)
        counts: dict[str, int] = defaultdict(int)
        for src_id in phrase.source_ids:
            for tgt_id in phrase.target_ids:
                oid = orig_by_triple.get((src_id, norm_l, tgt_id))
                if oid and oid not in used_orig_ids:
                    counts[oid] += 1
        if counts:
            best_oid = max(counts.items(), key=lambda item: item[1])[0]
            mapping[phrase.id] = best_oid
            used_orig_ids.add(best_oid)

    return mapping


def _estimate_concept_box(
    node: dict[str, Any],
    measured: dict[str, tuple[float, float]],
    *,
    is_root: bool = False,
) -> tuple[float, float]:
    nid = str(node.get("id") or "")
    if nid in measured:
        return measured[nid]
    text = _clean_text(node.get("text")) or " "
    return estimate_text_box(
        text,
        font_size=17.0 if is_root else 15.0,
        h_pad=46.0 if is_root else 42.0,
        v_pad=18.0 if is_root else 16.0,
        min_width=96.0 if is_root else 88.0,
        max_width=480.0,
    )


def _estimate_focus_box(
    focus_node: dict[str, Any],
    measured: dict[str, tuple[float, float]],
) -> tuple[float, float]:
    fid = str(focus_node.get("id") or "")
    if fid in measured:
        return measured[fid]
    if FOCUS_NODE_ID in measured:
        return measured[FOCUS_NODE_ID]
    text = _clean_text(focus_node.get("text")) or "焦点问题"
    return estimate_text_box(
        text,
        font_size=15.0,
        h_pad=56.0,
        v_pad=24.0,
        min_width=240.0,
        max_width=640.0,
    )


def _merge_concept_node(
    orig_node: dict[str, Any],
    *,
    x: float,
    y: float,
    width: float,
    height: float,
    level: int,
    branch_group: str,
    is_root: bool,
    node_type: ConceptNodeKind,
) -> dict[str, Any]:
    out = copy.deepcopy(orig_node)
    # Normalize legacy `topic` root-concept nodes to `branch` so frontend Novak
    # overlap guard and concept-node renderers never confuse them with a focus banner.
    if str(out.get("type") or "") in ("topic", "center", ""):
        out["type"] = "branch"
    out["position"] = {"x": round(x, 1), "y": round(y, 1)}

    # Preserve custom user style; fill default Novak concept style only if absent.
    orig_style = out.get("style")
    if not isinstance(orig_style, dict) or not orig_style:
        out["style"] = dict(ROOT_NODE_STYLE if is_root else CONCEPT_NODE_STYLE)

    orig_data = _as_dict(out.get("data"))
    role = "root" if is_root else ("example" if node_type == "example" else "concept")
    out["data"] = {
        **orig_data,
        "novakRole": role,
        "level": level,
        "branchGroup": branch_group,
        "estimatedWidth": round(width, 1),
        "estimatedHeight": round(height, 1),
    }
    return out


def _place_isolated_strip(
    isolated_nodes: list[dict[str, Any]],
    measured: dict[str, tuple[float, float]],
    *,
    center_x: float,
    start_y: float,
) -> list[tuple[dict[str, Any], float, float, float, float]]:
    """Lay out unattached concept nodes in centered horizontal row(s)."""
    placed: list[tuple[dict[str, Any], float, float, float, float]] = []
    if not isolated_nodes:
        return placed

    cursor_y = start_y
    for row_start in range(0, len(isolated_nodes), _ISOLATED_MAX_PER_ROW):
        row = isolated_nodes[row_start : row_start + _ISOLATED_MAX_PER_ROW]
        row_dims = [_estimate_concept_box(node, measured, is_root=False) for node in row]
        total_w = sum(w for w, _ in row_dims) + _ISOLATED_H_GAP * max(0, len(row) - 1)
        row_h = max(h for _, h in row_dims)
        cursor_x = center_x - total_w / 2.0
        for node, (w, h) in zip(row, row_dims):
            y = cursor_y + (row_h - h) / 2.0
            placed.append((node, cursor_x, y, w, h))
            cursor_x += w + _ISOLATED_H_GAP
        cursor_y += row_h + _ISOLATED_V_GAP

    return placed


async def run_novak_canvas_relayout(
    spec: dict[str, Any],
    *,
    measured_dims: dict[str, dict[str, float]] | None = None,
    mode: LayoutMode = "ai",
    fold_shared_phrases: bool = True,
    language: str = "zh",
    model: str = "qwen",
    llm_caller: LLMStageCaller | None = None,
    dispatch_kwargs: dict[str, Any] | None = None,
    layout_config: LayoutConfig | None = None,
) -> NovakRelayoutResult:
    """
    Re-layout a user-drawn or edited Novak concept map using AI semantic hierarchy
    inference + bipartite phrase folding + deterministic Novak Sugiyama layout.
    """
    parsed = _parse_canvas(spec, language_hint=language)
    measured = _normalize_measured_dims(measured_dims)
    warnings: list[str] = []

    if len(parsed.concepts) < 2:
        warnings.append("fewer_than_two_concepts")
        return NovakRelayoutResult(
            success=True,
            mutated=False,
            spec=copy.deepcopy(spec),
            summary=NovakRelayoutSummary(
                mode_requested=mode,
                ai_used=False,
                fallback_used=False,
                folded_shared_phrases=fold_shared_phrases,
                concept_count=len(parsed.concepts),
                proposition_count=len(parsed.propositions),
                phrase_node_count=len(parsed.phrase_nodes),
                isolated_concept_count=len(parsed.concepts),
                component_count=0,
                root_concept_id=parsed.explicit_root_id,
                crossing_count=0,
                warnings=warnings,
            ),
        )

    multi_components, isolated_ids = _split_components(
        parsed.concept_order,
        parsed.concepts,
        parsed.propositions,
        parsed.explicit_root_id,
    )

    # 1. Compute deterministic baseline hierarchy for every connected component.
    comp_props_list: list[list[_RawProposition]] = []
    hierarchies: list[_ComponentHierarchy] = []
    for idx, comp_ids in enumerate(multi_components):
        comp_set = set(comp_ids)
        cprops = [
            p for p in parsed.propositions if p.source_id in comp_set and p.target_id in comp_set
        ]
        comp_props_list.append(cprops)
        hierarchies.append(
            _deterministic_component_hierarchy(
                comp_ids,
                parsed.concepts,
                cprops,
                parsed.explicit_root_id if idx == 0 else None,
            )
        )

    # 2. Optional AI semantic hierarchy refinement (strictly non-destructive).
    ai_used = False
    fallback_used = False
    if mode == "ai" and multi_components:
        try:
            llm_payload = await _call_semantic_hierarchy_llm(
                parsed,
                multi_components,
                model=model,
                llm_caller=llm_caller,
                dispatch_kwargs=dispatch_kwargs,
            )
            if isinstance(llm_payload, dict) and _as_list(llm_payload.get("concepts")):
                hierarchies = [
                    _merge_llm_hierarchy_for_component(
                        comp_ids,
                        cprops,
                        fb,
                        llm_payload,
                        is_primary_component=(idx == 0),
                    )
                    for idx, (comp_ids, cprops, fb) in enumerate(
                        zip(multi_components, comp_props_list, hierarchies)
                    )
                ]
                ai_used = True
            else:
                fallback_used = True
                warnings.append("ai_hierarchy_empty_fallback_used")
        except PASSTHROUGH_LLM_ERRORS:
            raise
        except (*JSON_PARSE_ERRORS, *LLM_CALL_FAILURES) as exc:
            logger.warning("Novak auto-layout AI hierarchy failed; falling back to topology: %s", exc)
            fallback_used = True
            warnings.append("ai_hierarchy_fallback_used")

    # 3. Fold & lay out each connected component with the Novak Sugiyama layout engine.
    cfg = layout_config or LayoutConfig()
    has_focus = parsed.focus_node is not None
    focus_w, focus_h = (
        _estimate_focus_box(parsed.focus_node, measured) if parsed.focus_node is not None else (0.0, 0.0)
    )

    out_nodes: list[dict[str, Any]] = []
    out_connections: list[dict[str, Any]] = []
    used_node_ids: set[str] = set()
    used_conn_ids: set[str] = set()
    concept_box_map: dict[str, tuple[float, float, float, float]] = {}

    if parsed.focus_node is not None:
        used_node_ids.add(str(parsed.focus_node.get("id") or FOCUS_NODE_ID))
    for cid in parsed.concepts:
        used_node_ids.add(cid)

    def _alloc_phrase_id(preferred: str | None) -> str:
        if preferred and preferred not in used_node_ids:
            used_node_ids.add(preferred)
            return preferred
        counter = 1
        while True:
            cand = f"lp-{counter}"
            if cand not in used_node_ids:
                used_node_ids.add(cand)
                return cand
            counter += 1

    def _alloc_conn_id(preferred: str | None) -> str:
        if preferred and preferred not in used_conn_ids:
            used_conn_ids.add(preferred)
            return preferred
        counter = 1
        while True:
            cand = f"e-layout-{counter}"
            if cand not in used_conn_ids:
                used_conn_ids.add(cand)
                return cand
            counter += 1

    total_crossings = 0
    total_phrase_nodes = 0
    cursor_x = cfg.left_margin
    primary_root_id: str | None = hierarchies[0].root_id if hierarchies else None
    all_branch_order: list[str] = []

    single_component_with_focus = has_focus and len(multi_components) == 1
    multi_top_y = (
        (_FOCUS_TOP_MARGIN + focus_h + _FOCUS_TO_ROOT_GAP) if has_focus else cfg.top_margin
    )

    focus_box_from_single: NodeBoxLayout | None = None

    for comp_idx, (comp_ids, cprops, hierarchy) in enumerate(
        zip(multi_components, comp_props_list, hierarchies)
    ):
        ir, direct_sentinel_map, empty_node_sentinel_map = _build_component_ir(
            parsed,
            comp_ids,
            cprops,
            hierarchy,
            fold_shared_phrases=fold_shared_phrases,
        )
        bipartite = fold_to_bipartite(ir)
        phrase_id_matches = _match_folded_phrases_to_originals(
            bipartite,
            cprops,
            empty_node_sentinel_map,
        )

        # Build measured_dims dict keyed by the bipartite IDs.
        comp_measured: dict[str, tuple[float, float]] = {}
        if single_component_with_focus and parsed.focus_node is not None:
            comp_measured[FOCUS_NODE_ID] = (focus_w, focus_h)
        for cid in comp_ids:
            if cid in measured:
                comp_measured[cid] = measured[cid]
        for phrase in bipartite.linking_phrases:
            orig_pid = phrase_id_matches.get(phrase.id)
            if orig_pid and orig_pid in measured:
                comp_measured[phrase.id] = measured[orig_pid]
            elif _is_empty_direct_sentinel(phrase.label) or _is_empty_node_sentinel(phrase.label):
                comp_measured[phrase.id] = (44.0, 24.0)
            elif _UNFOLDED_DIRECT_SEP in phrase.label:
                display_txt = phrase.label.split(_UNFOLDED_DIRECT_SEP, 1)[0]
                comp_measured[phrase.id] = estimate_text_box(
                    display_txt,
                    font_size=13.0,
                    h_pad=26.0,
                    v_pad=12.0,
                    min_width=44.0,
                    max_width=400.0,
                )

        layout = compute_novak_layout(
            bipartite,
            config=cfg,
            measured_dims=comp_measured,
            include_focus_node=single_component_with_focus,
        )
        total_crossings += layout.crossing_count
        for bname in layout.branch_order:
            if bname not in all_branch_order:
                all_branch_order.append(bname)

        non_focus_boxes = [box for nid, box in layout.nodes.items() if nid != FOCUS_NODE_ID]
        if not non_focus_boxes:
            continue

        if single_component_with_focus:
            dx = 0.0
            dy = 0.0
            focus_box_from_single = layout.nodes.get(FOCUS_NODE_ID)
        else:
            min_x = min(box.x for box in non_focus_boxes)
            min_y = min(box.y for box in non_focus_boxes)
            dx = cursor_x - min_x
            dy = multi_top_y - min_y
            comp_width = max(box.x + box.width for box in non_focus_boxes) - min_x
            cursor_x += comp_width + _COMPONENT_H_GAP

        # Emit laid-out concept nodes (preserving original IDs and user styles).
        for concept in bipartite.concepts:
            box = layout.nodes.get(concept.id)
            if box is None:
                continue
            gx = box.x + dx
            gy = box.y + dy
            is_root = concept.id == bipartite.root_concept_id and comp_idx == 0
            out_nodes.append(
                _merge_concept_node(
                    parsed.concepts[concept.id],
                    x=gx,
                    y=gy,
                    width=box.width,
                    height=box.height,
                    level=concept.level,
                    branch_group=concept.branch_group,
                    is_root=is_root,
                    node_type=concept.node_type,
                )
            )
            concept_box_map[concept.id] = (gx, gy, box.width, box.height)

        # Emit linking_phrase nodes + connections (unwrapping direct unlabeled sentinels).
        phrase_out_id_map: dict[str, str] = {}
        direct_unwrapped_phrase_ids: set[str] = set()

        for phrase in bipartite.linking_phrases:
            box = layout.nodes.get(phrase.id)
            if box is None:
                continue
            if _is_empty_direct_sentinel(phrase.label) and phrase.label in direct_sentinel_map:
                raw_direct = direct_sentinel_map[phrase.label]
                direct_unwrapped_phrase_ids.add(phrase.id)
                orig_edge = raw_direct.direct_edge or {}
                edge_style = (
                    dict(orig_edge["style"])
                    if isinstance(orig_edge.get("style"), dict) and orig_edge["style"]
                    else dict(parsed.default_edge_style)
                )
                out_connections.append(
                    {
                        "id": _alloc_conn_id(str(orig_edge.get("id") or "") or None),
                        "source": raw_direct.source_id,
                        "target": raw_direct.target_id,
                        "label": "",
                        "arrowheadDirection": "target",
                        "arrowheadLocked": True,
                        "handlesLocked": False,
                        "style": edge_style,
                    }
                )
                continue

            orig_pid = phrase_id_matches.get(phrase.id)
            final_pid = _alloc_phrase_id(orig_pid)
            phrase_out_id_map[phrase.id] = final_pid
            total_phrase_nodes += 1

            if _is_empty_node_sentinel(phrase.label):
                display_text = ""
            else:
                display_text = phrase.label.split(_UNFOLDED_DIRECT_SEP, 1)[0]

            orig_pnode = parsed.phrase_nodes.get(orig_pid) if orig_pid else None
            orig_pdata = _as_dict(orig_pnode.get("data")) if orig_pnode else {}
            pnode_out: dict[str, Any] = {
                "id": final_pid,
                "type": "linking_phrase",
                "text": display_text,
                "position": {"x": round(box.x + dx, 1), "y": round(box.y + dy, 1)},
                "data": {
                    **orig_pdata,
                    "novakRole": "linking_phrase",
                    "propositionType": phrase.proposition_type,
                    "isCrossLink": phrase.is_cross_link,
                    "estimatedWidth": round(box.width, 1),
                    "estimatedHeight": round(box.height, 1),
                },
            }
            if orig_pnode and isinstance(orig_pnode.get("style"), dict) and orig_pnode["style"]:
                pnode_out["style"] = copy.deepcopy(orig_pnode["style"])
            out_nodes.append(pnode_out)

        for edge in bipartite.edges:
            if edge.source in direct_unwrapped_phrase_ids or edge.target in direct_unwrapped_phrase_ids:
                continue
            final_src = phrase_out_id_map.get(edge.source, edge.source)
            final_tgt = phrase_out_id_map.get(edge.target, edge.target)
            route = layout.edges.get(edge.id)
            conn_out: dict[str, Any] = {
                "id": _alloc_conn_id(f"e-{final_src}-{final_tgt}"),
                "source": final_src,
                "target": final_tgt,
                "arrowheadDirection": "target" if edge.has_arrow else "none",
                "arrowheadLocked": True,
                "handlesLocked": False,
                "style": dict(parsed.default_edge_style),
            }
            if route is not None:
                conn_out["sourcePosition"] = route.source_side
                conn_out["targetPosition"] = route.target_side
                conn_out["sourceHandle"] = route.source_handle
                conn_out["targetHandle"] = route.target_handle
            out_connections.append(conn_out)

    # 4. Determine main content bounds for centering the focus banner and isolated strip.
    if out_nodes:
        main_min_x = min(float(n["position"]["x"]) for n in out_nodes)
        main_max_x = max(
            float(n["position"]["x"]) + float(_as_dict(n.get("data")).get("estimatedWidth", 120.0))
            for n in out_nodes
        )
        main_max_y = max(
            float(n["position"]["y"]) + float(_as_dict(n.get("data")).get("estimatedHeight", 46.0))
            for n in out_nodes
        )
        main_center_x = (main_min_x + main_max_x) / 2.0
    else:
        main_center_x = 400.0
        main_max_y = multi_top_y - _ISOLATED_TOP_GAP

    # 5. Place isolated concepts cleanly in centered horizontal row(s) below main map.
    isolated_nodes = [parsed.concepts[cid] for cid in isolated_ids]
    placed_isolated = _place_isolated_strip(
        isolated_nodes,
        measured,
        center_x=main_center_x,
        start_y=(main_max_y + _ISOLATED_TOP_GAP) if out_nodes else multi_top_y,
    )
    for iso_node, ix, iy, iw, ih in placed_isolated:
        cid = str(iso_node.get("id") or "")
        out_nodes.append(
            _merge_concept_node(
                iso_node,
                x=ix,
                y=iy,
                width=iw,
                height=ih,
                level=1,
                branch_group="unconnected",
                is_root=False,
                node_type="concept",
            )
        )
        concept_box_map[cid] = (ix, iy, iw, ih)

    # 6. Preserve dangling linking_phrase nodes so half-finished hand-drawn work is never lost.
    unattached_dangling: list[dict[str, Any]] = []
    for idx_d, dangling in enumerate(parsed.dangling_phrases):
        pnode = copy.deepcopy(dangling.node)
        pid = _alloc_phrase_id(str(pnode.get("id") or "") or None)
        pnode["id"] = pid
        pw, ph = measured.get(
            pid,
            estimate_text_box(
                _clean_text(pnode.get("text")) or " ",
                font_size=13.0,
                h_pad=26.0,
                v_pad=12.0,
                min_width=44.0,
                max_width=400.0,
            ),
        )
        if dangling.attached_concept_id and dangling.attached_concept_id in concept_box_map:
            cx, cy, cw, ch = concept_box_map[dangling.attached_concept_id]
            px = cx + (cw - pw) / 2.0 + idx_d * 18.0
            py = cy + ch + _DANGLING_OFFSET_Y
            pnode["position"] = {"x": round(px, 1), "y": round(py, 1)}
            pdata = _as_dict(pnode.get("data"))
            pnode["data"] = {
                **pdata,
                "novakRole": "linking_phrase",
                "estimatedWidth": round(pw, 1),
                "estimatedHeight": round(ph, 1),
            }
            out_nodes.append(pnode)
            total_phrase_nodes += 1
            if dangling.attached_edge is not None:
                edge_copy = copy.deepcopy(dangling.attached_edge)
                edge_copy["id"] = _alloc_conn_id(str(edge_copy.get("id") or "") or None)
                out_connections.append(edge_copy)
        else:
            unattached_dangling.append(pnode)

    if unattached_dangling:
        bottom_y = (
            max(
                float(n["position"]["y"]) + float(_as_dict(n.get("data")).get("estimatedHeight", 46.0))
                for n in out_nodes
            )
            + 48.0
            if out_nodes
            else multi_top_y
        )
        cx_cursor = main_center_x - (len(unattached_dangling) * 110.0) / 2.0
        for pnode in unattached_dangling:
            pnode["position"] = {"x": round(cx_cursor, 1), "y": round(bottom_y, 1)}
            out_nodes.append(pnode)
            total_phrase_nodes += 1
            cx_cursor += 110.0

    # 7. Place original Focus Question banner centered at top (only if originally present).
    if parsed.focus_node is not None:
        focus_out = copy.deepcopy(parsed.focus_node)
        if focus_box_from_single is not None:
            fx = focus_box_from_single.x
            fy = focus_box_from_single.y
            fw = focus_box_from_single.width
            fh = focus_box_from_single.height
        else:
            if out_nodes:
                all_min_x = min(float(n["position"]["x"]) for n in out_nodes)
                all_max_x = max(
                    float(n["position"]["x"])
                    + float(_as_dict(n.get("data")).get("estimatedWidth", 120.0))
                    for n in out_nodes
                )
                center_x = (all_min_x + all_max_x) / 2.0
            else:
                center_x = main_center_x
            fx = center_x - focus_w / 2.0
            fy = _FOCUS_TOP_MARGIN
            fw = focus_w
            fh = focus_h
        focus_out["position"] = {"x": round(fx, 1), "y": round(fy, 1)}
        fdata = _as_dict(focus_out.get("data"))
        focus_out["data"] = {
            **fdata,
            "novakRole": "focus_question",
            "estimatedWidth": round(fw, 1),
            "estimatedHeight": round(fh, 1),
        }
        out_nodes.insert(0, focus_out)

    # Shift everything into positive canvas margins if isolated/dangling nodes pushed left < left_margin.
    if out_nodes:
        min_all_x = min(float(n["position"]["x"]) for n in out_nodes)
        min_all_y = min(float(n["position"]["y"]) for n in out_nodes)
        shift_x = (cfg.left_margin - min_all_x) if min_all_x < cfg.left_margin else 0.0
        shift_y = (cfg.top_margin - min_all_y) if min_all_y < cfg.top_margin else 0.0
        if shift_x != 0.0 or shift_y != 0.0:
            for n in out_nodes:
                n["position"] = {
                    "x": round(float(n["position"]["x"]) + shift_x, 1),
                    "y": round(float(n["position"]["y"]) + shift_y, 1),
                }

    # Append any untouched boundary nodes.
    out_nodes.extend(parsed.extra_nodes)

    # 8. Assemble output spec preserving theme, languages, and extra user metadata.
    out_spec = copy.deepcopy(spec)
    out_spec["type"] = "concept_map"
    if not out_spec.get("_mindmap_theme"):
        out_spec["_mindmap_theme"] = NOVAK_DEFAULT_THEME_ID
    out_spec["nodes"] = out_nodes
    out_spec["connections"] = out_connections
    if parsed.focus_node is not None and parsed.focus_question:
        out_spec["focus_question"] = parsed.focus_question

    existing_meta = _as_dict(out_spec.get("novak_meta"))
    out_spec["novak_meta"] = {
        **existing_meta,
        "schemaVersion": str(existing_meta.get("schemaVersion") or "1.0"),
        "branchOrder": all_branch_order,
        "crossingCount": total_crossings,
        "relayoutMode": "ai" if ai_used else "fast",
        "foldedSharedPhrases": fold_shared_phrases,
    }

    summary = NovakRelayoutSummary(
        mode_requested=mode,
        ai_used=ai_used,
        fallback_used=fallback_used,
        folded_shared_phrases=fold_shared_phrases,
        concept_count=len(parsed.concepts),
        proposition_count=len(parsed.propositions),
        phrase_node_count=total_phrase_nodes,
        isolated_concept_count=len(isolated_ids),
        component_count=len(multi_components),
        root_concept_id=primary_root_id,
        crossing_count=total_crossings,
        warnings=warnings,
    )
    return NovakRelayoutResult(
        success=True,
        mutated=True,
        spec=out_spec,
        summary=summary,
    )


__all__ = [
    "LayoutMode",
    "NovakRelayoutResult",
    "NovakRelayoutSummary",
    "run_novak_canvas_relayout",
]
