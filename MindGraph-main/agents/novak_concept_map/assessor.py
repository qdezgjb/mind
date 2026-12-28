"""
Neuro-Symbolic Automated Concept Map Assessor for Novak concept maps.

Combines:
- Layer 1 (Deterministic Symbolic & Graph Engine): universal Canvas Spec -> IR
  reconstruction (supports both AI-generated and hand-drawn concept maps),
  connectivity, Cañas (2006) Topological Taxonomy (L0-L6), Kinchin/Vossen
  morphology (Net/Spoke/Chain/Fragmented), Novak-Gowin classic score, and
  structural hygiene checks.
- Layer 2 (LLM Atomic Proposition Evaluator): per-proposition factual accuracy
  (0-3 Yin/McClure scale), causal direction verification, misconception
  detection, focus alignment, cross-link insight, and actionable modification
  suggestions.
- Layer 3 (Programmatic Aggregation & Callout Prioritization): deterministic
  5-dimension weighted scoring (100 pts) + prioritized canvas callouts anchored
  to exact node/linking-phrase IDs for left/right blank-space annotations.

Completely isolated from the generation pipeline (`pipeline.py`, `co_creation.py`).
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from agents.core.json_parser import extract_json_from_response
from agents.core.llm_spec_stream import JSON_OBJECT_RESPONSE_FORMAT, dispatch_llm_chat
from agents.novak_concept_map.pipeline import (
    LLMStageRequest,
    detect_prompt_language,
    preserve_user_focus_question,
)
from agents.novak_concept_map.prompts import is_zh_language
from agents.novak_concept_map.schema import (
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
    TopologyClass,
)
from agents.novak_concept_map.validator import (
    BANNED_LINKING_PHRASES,
    ValidatorConfig,
    validate_novak_graph,
)
from services.utils.error_types import JSON_PARSE_ERRORS, LLM_CALL_FAILURES

logger = logging.getLogger(__name__)

AssessmentLLMCaller = Callable[[LLMStageRequest], Awaitable[str | dict[Any, Any]]]
CalloutSeverity = Literal["error", "warning"]
PropositionVerdict = Literal["accurate", "improvable", "misconception"]

_SENTENCE_PUNCT_RE = re.compile(r"[。！？?!；;]")
_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_FORMULA_RE = re.compile(r"(?:->|→|=>|=|\+)")
_MISSING_LINK_CLAIM_RE = re.compile(
    r"(没连|未连|没有连|没和|未和|未与|没有直接连|缺少.{0,8}连|缺.{0,6}连线|补.{0,6}连线|"
    r"加一条|只连了|未体现.{0,8}连|脱节|not connected|missing link|unconnected|add a link)",
    re.IGNORECASE,
)
_WRONG_BRANCH_CLAIM_RE = re.compile(
    r"(挂错|只挂在|挂在.{0,12}(?:脱节|不当|不对)|改挂|移到.{0,8}下|wrong branch)",
    re.IGNORECASE,
)
_SAME_DIR_CLAIM_RE = re.compile(
    r"(方向不清|箭头从|箭头应从|方向反|direction unclear|arrow should point)",
    re.IGNORECASE,
)
_AWKWARD_FRAME_CLAIM_RE = re.compile(r"(别扭|绕口|太绕|拗口|awkward)", re.IGNORECASE)
_MIN_CANVAS_CALLOUTS = 3
_TARGET_CANVAS_CALLOUTS = 4
_MAX_CANVAS_CALLOUTS = 5
_GENERIC_STATIC_PHRASES = frozenset(
    {
        "包括",
        "包含",
        "分为",
        "例如",
        "如",
        "比如",
        "属于",
        "表现为",
        "实现",
        "具有",
        "includes",
        "contains",
        "such as",
        "for example",
        "has",
    }
)


@dataclass(frozen=True)
class ExtractedConceptNode:
    """Concept node normalized from a raw MindGraph Canvas Spec."""

    id: str
    label: str
    x: float
    y: float
    level: int
    branch_group: str
    is_root: bool
    node_type: Literal["concept", "example"] = "concept"


@dataclass(frozen=True)
class ExtractedProposition:
    """Directed proposition mapped back to exact frontend canvas node/edge IDs."""

    index: int
    source_node_id: str
    source_label: str
    phrase_node_id: str | None
    linking_phrase: str
    target_node_id: str
    target_label: str
    edge_ids: list[str]
    is_cross_link: bool
    has_linking_phrase: bool

    @property
    def statement(self) -> str:
        """Human-readable proposition text."""
        phrase = self.linking_phrase if self.has_linking_phrase else "（无连接词）"
        return f"{self.source_label} —[{phrase}]→ {self.target_label}"


@dataclass(frozen=True)
class ExtractedCanvasGraph:
    """Reconstructed Novak graph representation with canvas-ID provenance."""

    focus_node_id: str | None
    focus_question: str
    language: str
    root_node_id: str | None
    concepts: list[ExtractedConceptNode]
    propositions: list[ExtractedProposition]
    graph_ir: NovakGraphIR


@dataclass(frozen=True)
class SymbolicAssessment:
    """Layer-1 deterministic graph & topological assessment."""

    concept_count: int
    proposition_count: int
    hierarchy_depth: int
    cross_link_count: int
    branch_point_count: int
    isolated_node_ids: list[str]
    long_concept_node_ids: list[str]
    unlabeled_prop_indices: list[int]
    banned_phrase_prop_indices: list[int]
    topology_class: TopologyClass
    canas_topological_level: int
    structure_score: float
    structural_findings: list[dict[str, Any]] = field(default_factory=list)


def _is_focus_node(node: dict[str, Any]) -> bool:
    nid = str(node.get("id") or "")
    ntype = str(node.get("type") or "")
    raw_data = node.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    role = str(data.get("novakRole") or "")
    if nid == "focus-question" or role == "focus_question":
        return True
    return ntype == "topic" and role != "root"


def _is_phrase_node(node: dict[str, Any]) -> bool:
    ntype = str(node.get("type") or "")
    raw_data = node.get("data")
    data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
    return ntype == "linking_phrase" or str(data.get("novakRole") or "") == "linking_phrase"


def _node_pos(node: dict[str, Any]) -> tuple[float, float]:
    raw_pos = node.get("position")
    if isinstance(raw_pos, dict):
        try:
            return float(raw_pos.get("x", 0.0)), float(raw_pos.get("y", 0.0))
        except (TypeError, ValueError):
            return 0.0, 0.0
    return 0.0, 0.0


def _is_text_too_long_for_concept(text: str) -> bool:
    cleaned = " ".join(text.strip().split())
    if not cleaned:
        return False
    if _SENTENCE_PUNCT_RE.search(cleaned):
        return True
    cjk_chars = len(_CJK_RE.findall(cleaned))
    if cjk_chars >= 3:
        return len(cleaned.replace(" ", "")) > 18
    return len(cleaned.split()) > 8


def _is_banned_phrase(phrase: str) -> bool:
    norm = " ".join(phrase.strip().lower().split())
    return bool(norm) and norm in BANNED_LINKING_PHRASES


def extract_concept_map_for_assessment(
    spec: dict[str, Any],
    *,
    language_hint: str = "zh",
) -> ExtractedCanvasGraph:
    """Reconstruct a complete Novak graph & proposition table from any Canvas Spec."""
    maybe_nodes = spec.get("nodes")
    raw_nodes: list[Any] = maybe_nodes if isinstance(maybe_nodes, list) else []
    maybe_conns = spec.get("connections")
    raw_conns: list[Any] = maybe_conns if isinstance(maybe_conns, list) else []

    focus_node_id: str | None = None
    raw_focus_text = str(spec.get("focus_question") or spec.get("topic") or "").strip()

    phrase_nodes: dict[str, dict[str, Any]] = {}
    concept_raw_map: dict[str, dict[str, Any]] = {}

    for item in raw_nodes:
        if not isinstance(item, dict):
            continue
        nid = str(item.get("id") or "").strip()
        if not nid:
            continue
        raw_type = str(item.get("type") or "")
        if raw_type == "boundary":
            continue
        text = " ".join(str(item.get("text") or "").strip().split())
        if _is_focus_node(item):
            focus_node_id = nid
            if text:
                raw_focus_text = text
            continue
        if _is_phrase_node(item):
            phrase_nodes[nid] = item
            continue
        if text:
            concept_raw_map[nid] = item

    focus_question = preserve_user_focus_question(raw_focus_text)
    sample_text = focus_question or " ".join(
        str(n.get("text") or "") for n in list(concept_raw_map.values())[:6]
    )
    resolved_lang = detect_prompt_language(sample_text, fallback=language_hint or "zh")
    if not focus_question:
        focus_question = "未命名概念图" if is_zh_language(resolved_lang) else "Untitled Concept Map"

    # Collect raw directed edges into bipartite phrases and direct concept-to-concept links.
    phrase_in: dict[str, list[tuple[str, str]]] = defaultdict(list)
    phrase_out: dict[str, list[tuple[str, str]]] = defaultdict(list)
    raw_direct_edges: list[tuple[str, str, str, str]] = []  # (src, tgt, label, edge_id)

    for idx, conn in enumerate(raw_conns, start=1):
        if not isinstance(conn, dict):
            continue
        cid = str(conn.get("id") or f"e_{idx}")
        src = str(conn.get("source") or "").strip()
        tgt = str(conn.get("target") or "").strip()
        if not src or not tgt or src == tgt:
            continue
        if src == focus_node_id or tgt == focus_node_id:
            continue

        arrow_dir = str(conn.get("arrowheadDirection") or "target").strip().lower()
        if arrow_dir == "source":
            src, tgt = tgt, src

        if src in concept_raw_map and tgt in phrase_nodes:
            phrase_in[tgt].append((src, cid))
        elif src in phrase_nodes and tgt in concept_raw_map:
            phrase_out[src].append((tgt, cid))
        elif src in concept_raw_map and tgt in concept_raw_map:
            label = " ".join(str(conn.get("label") or "").strip().split())
            raw_direct_edges.append((src, tgt, label, cid))

    # Build provisional proposition tuples before inferring levels & branches.
    raw_props: list[dict[str, Any]] = []
    seen_triples: set[tuple[str, str, str]] = set()

    for pid, pnode in phrase_nodes.items():
        ptext = " ".join(str(pnode.get("text") or "").strip().split())
        raw_pdata = pnode.get("data")
        pdata: dict[str, Any] = raw_pdata if isinstance(raw_pdata, dict) else {}
        explicit_cross = bool(pdata.get("isCrossLink", False))
        ins = phrase_in.get(pid, [])
        outs = phrase_out.get(pid, [])
        for src, in_eid in ins:
            for tgt, out_eid in outs:
                if src == tgt:
                    continue
                tkey = (src, ptext.lower(), tgt)
                if tkey in seen_triples:
                    continue
                seen_triples.add(tkey)
                raw_props.append(
                    {
                        "source": src,
                        "target": tgt,
                        "phrase_node_id": pid,
                        "phrase": ptext,
                        "edge_ids": [in_eid, out_eid],
                        "explicit_cross": explicit_cross,
                    }
                )

    for src, tgt, label, eid in raw_direct_edges:
        tkey = (src, label.lower(), tgt)
        if tkey in seen_triples:
            continue
        seen_triples.add(tkey)
        raw_props.append(
            {
                "source": src,
                "target": tgt,
                "phrase_node_id": None,
                "phrase": label,
                "edge_ids": [eid],
                "explicit_cross": False,
            }
        )

    # Identify root concept (handles both AI-generated & hand-drawn maps).
    in_deg: dict[str, int] = {cid: 0 for cid in concept_raw_map}
    out_adj: dict[str, list[str]] = defaultdict(list)
    undirected_adj: dict[str, list[str]] = defaultdict(list)
    for rp in raw_props:
        s, t = rp["source"], rp["target"]
        in_deg[t] = in_deg.get(t, 0) + 1
        out_adj[s].append(t)
        undirected_adj[s].append(t)
        undirected_adj[t].append(s)

    root_id: str | None = None
    for cid, node in concept_raw_map.items():
        raw_data = node.get("data")
        data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
        if data.get("novakRole") == "root":
            root_id = cid
            break
    if root_id is None:
        for cid, node in concept_raw_map.items():
            raw_data = node.get("data")
            data = raw_data if isinstance(raw_data, dict) else {}
            if data.get("level") == 0:
                root_id = cid
                break
    if root_id is None and concept_raw_map:
        # Pick zero-in-degree node with highest out-degree (tie-break by topmost Y).
        candidates = list(concept_raw_map.keys())
        root_id = min(
            candidates,
            key=lambda cid: (
                0 if in_deg.get(cid, 0) == 0 else 1,
                -len(out_adj.get(cid, [])),
                _node_pos(concept_raw_map[cid])[1],
                _node_pos(concept_raw_map[cid])[0],
            ),
        )

    # Infer hierarchy levels via directed BFS from root (fallback to stored level or undirected BFS).
    inferred_level: dict[str, int] = {}
    inferred_branch: dict[str, str] = {}
    if root_id is not None:
        inferred_level[root_id] = 0
        inferred_branch[root_id] = "root"
        queue: deque[str] = deque([root_id])
        branch_idx = 0
        while queue:
            cur = queue.popleft()
            cur_lvl = inferred_level[cur]
            cur_branch = inferred_branch[cur]
            for nxt in sorted(
                out_adj.get(cur, []),
                key=lambda nid: _node_pos(concept_raw_map[nid])[0],
            ):
                if nxt in inferred_level:
                    continue
                inferred_level[nxt] = min(8, cur_lvl + 1)
                if cur == root_id:
                    branch_idx += 1
                    raw_nd = concept_raw_map[nxt].get("data")
                    nd: dict[str, Any] = raw_nd if isinstance(raw_nd, dict) else {}
                    existing_bg = str(nd.get("branchGroup") or "").strip()
                    inferred_branch[nxt] = (
                        existing_bg if existing_bg and existing_bg != "root" else f"branch_{branch_idx}"
                    )
                else:
                    inferred_branch[nxt] = cur_branch
                queue.append(nxt)

        # Undirected pass for nodes reachable via reversed edges.
        uqueue: deque[str] = deque(inferred_level.keys())
        while uqueue:
            cur = uqueue.popleft()
            for nxt in undirected_adj.get(cur, []):
                if nxt in inferred_level:
                    continue
                inferred_level[nxt] = min(8, inferred_level[cur] + 1)
                inferred_branch[nxt] = (
                    inferred_branch[cur] if inferred_branch[cur] != "root" else "branch_1"
                )
                uqueue.append(nxt)

    concepts: list[ExtractedConceptNode] = []
    ir_concepts: list[NovakConcept] = []
    branch_order: list[str] = []

    for cid, node in concept_raw_map.items():
        x, y = _node_pos(node)
        raw_data = node.get("data")
        data = raw_data if isinstance(raw_data, dict) else {}
        stored_level = data.get("level")
        lvl = (
            inferred_level[cid]
            if cid in inferred_level
            else (
                int(stored_level)
                if isinstance(stored_level, int) and 0 <= stored_level <= 8
                else (0 if cid == root_id else 1)
            )
        )
        stored_branch = str(data.get("branchGroup") or "").strip()
        if cid == root_id:
            branch = "root"
        elif cid in inferred_branch and inferred_branch[cid] != "root":
            branch = inferred_branch[cid]
        elif stored_branch and stored_branch != "root":
            branch = stored_branch
        else:
            branch = "main"
        if branch != "root" and branch not in branch_order:
            branch_order.append(branch)

        label = " ".join(str(node.get("text") or "").strip().split())
        role = str(data.get("novakRole") or "")
        ntype: Literal["concept", "example"] = "example" if role == "example" else "concept"
        concepts.append(
            ExtractedConceptNode(
                id=cid,
                label=label,
                x=x,
                y=y,
                level=lvl,
                branch_group=branch,
                is_root=(cid == root_id),
                node_type=ntype,
            )
        )
        ir_concepts.append(
            NovakConcept(
                id=cid,
                label=label,
                level=lvl,
                branch_group=branch,
                node_type=ntype,
            )
        )

    concept_by_id = {c.id: c for c in concepts}
    propositions: list[ExtractedProposition] = []
    ir_propositions: list[NovakProposition] = []

    for idx, rp in enumerate(raw_props, start=1):
        src_c = concept_by_id[rp["source"]]
        tgt_c = concept_by_id[rp["target"]]
        phrase = str(rp["phrase"] or "").strip()
        cross_by_branch = (
            src_c.branch_group != "root"
            and tgt_c.branch_group != "root"
            and src_c.branch_group != tgt_c.branch_group
        )
        is_cross = bool(rp["explicit_cross"]) or cross_by_branch
        propositions.append(
            ExtractedProposition(
                index=idx,
                source_node_id=src_c.id,
                source_label=src_c.label,
                phrase_node_id=rp["phrase_node_id"],
                linking_phrase=phrase,
                target_node_id=tgt_c.id,
                target_label=tgt_c.label,
                edge_ids=list(rp["edge_ids"]),
                is_cross_link=is_cross,
                has_linking_phrase=bool(phrase),
            )
        )
        ir_propositions.append(
            NovakProposition(
                from_concept=src_c.id,
                linking_phrase=phrase or ("未填连接词" if is_zh_language(resolved_lang) else "unlabeled"),
                to_concept=tgt_c.id,
                is_cross_link=is_cross,
            )
        )

    graph_ir = NovakGraphIR(
        focus_question=focus_question,
        language=resolved_lang,
        root_concept_id=root_id,
        branch_order=branch_order,
        concepts=ir_concepts,
        propositions=ir_propositions,
    )
    return ExtractedCanvasGraph(
        focus_node_id=focus_node_id,
        focus_question=focus_question,
        language=resolved_lang,
        root_node_id=root_id,
        concepts=concepts,
        propositions=propositions,
        graph_ir=graph_ir,
    )


def compute_symbolic_assessment(extracted: ExtractedCanvasGraph) -> SymbolicAssessment:
    """Layer-1 deterministic graph metrics, Cañas L0-L6 taxonomy, and structural findings."""
    is_zh = is_zh_language(extracted.language)
    concepts = extracted.concepts
    props = extracted.propositions
    concept_by_id = {c.id: c for c in concepts}

    # Compute node connectivity & branching points.
    degree: dict[str, int] = {c.id: 0 for c in concepts}
    out_count: dict[str, int] = {c.id: 0 for c in concepts}
    for prop in props:
        degree[prop.source_node_id] = degree.get(prop.source_node_id, 0) + 1
        degree[prop.target_node_id] = degree.get(prop.target_node_id, 0) + 1
        out_count[prop.source_node_id] = out_count.get(prop.source_node_id, 0) + 1

    isolated_ids = [c.id for c in concepts if degree.get(c.id, 0) == 0]
    long_concept_ids = [c.id for c in concepts if _is_text_too_long_for_concept(c.label)]
    unlabeled_indices = [p.index for p in props if not p.has_linking_phrase]
    banned_indices = [p.index for p in props if p.has_linking_phrase and _is_banned_phrase(p.linking_phrase)]

    branch_points = sum(1 for cid in concept_by_id if out_count.get(cid, 0) >= 2)
    distinct_levels = {c.level for c in concepts if degree.get(c.id, 0) > 0 or c.is_root}
    hierarchy_depth = len(distinct_levels)
    cross_link_count = sum(1 for p in props if p.is_cross_link)

    if len(concepts) >= 2 and props:
        val_report = validate_novak_graph(extracted.graph_ir, config=ValidatorConfig())
        topology_class: TopologyClass = val_report.metrics.topology_class
    else:
        topology_class = "Fragmented"

    valid_phrase_ratio = (
        (len(props) - len(unlabeled_indices)) / len(props) if props else 0.0
    )

    # Cañas et al. (2006) Topological Taxonomy Level (0..6)
    if len(concepts) < 2 or not props:
        canas_level = 0
    elif len(isolated_ids) > len(concepts) * 0.4 or valid_phrase_ratio < 0.5:
        canas_level = 1
    elif topology_class == "Chain" or branch_points == 0:
        canas_level = 2
    elif topology_class == "Spoke" or hierarchy_depth <= 2:
        canas_level = 3
    elif cross_link_count == 0:
        canas_level = 4
    elif (
        topology_class == "Net"
        and hierarchy_depth >= 4
        and branch_points >= 3
        and cross_link_count >= 2
        and len(isolated_ids) == 0
    ):
        canas_level = 6
    else:
        canas_level = 5

    # Dimension 3 deterministic score (0..20)
    topo_base_map = {0: 2.0, 1: 5.0, 2: 7.5, 3: 10.5, 4: 13.5, 5: 16.5, 6: 18.5}
    score = topo_base_map[canas_level]
    if topology_class == "Net" and hierarchy_depth >= 3:
        score += 1.5
    elif topology_class == "Fragmented" and len(concepts) >= 3:
        score -= 2.0

    # Deduct for isolated nodes and overly long sentence-like concept boxes.
    score -= min(5.0, len(isolated_ids) * 1.8)
    score -= min(3.0, len(long_concept_ids) * 1.0)
    structure_score = round(max(0.0, min(20.0, score)), 1)

    findings: list[dict[str, Any]] = []

    for nid in isolated_ids[:2]:
        node = concept_by_id[nid]
        findings.append(
            {
                "id": f"struct_iso_{nid}",
                "anchor_node_id": nid,
                "related_node_ids": [nid],
                "edge_ids": [],
                "severity": "warning",
                "category": "structure",
                "short_title": "孤立概念节点" if is_zh else "Isolated Concept",
                "statement": node.label,
                "problem": (
                    f"「{node.label}」未与图中其他概念建立连线，处于游离状态。"
                    if is_zh
                    else f'"{node.label}" is disconnected from the rest of the map.'
                ),
                "suggestion": (
                    "建议从上级或相关概念拖出连线接入它，并补上说明关系的连接词。"
                    if is_zh
                    else "Connect this node to a related concept with a clear linking phrase."
                ),
            }
        )

    for prop_idx in unlabeled_indices[:2]:
        prop = props[prop_idx - 1]
        findings.append(
            {
                "id": f"struct_unlabeled_{prop_idx}",
                "anchor_node_id": prop.target_node_id,
                "related_node_ids": [prop.source_node_id, prop.target_node_id],
                "edge_ids": list(prop.edge_ids),
                "severity": "warning",
                "category": "linking",
                "short_title": "缺少连接词" if is_zh else "Missing Linking Phrase",
                "statement": prop.statement,
                "problem": (
                    f"「{prop.source_label}」到「{prop.target_label}」的连线没有连接词，无法构成完整命题。"
                    if is_zh
                    else f'The link from "{prop.source_label}" to "{prop.target_label}" has no linking phrase.'
                ),
                "suggestion": (
                    "建议补充简洁动词短语（如「导致」「取决于」「包括」）以明确两者关系。"
                    if is_zh
                    else "Add a concise verb/relational phrase explaining how these two concepts relate."
                ),
            }
        )

    for prop_idx in banned_indices[:2]:
        prop = props[prop_idx - 1]
        anchor = prop.phrase_node_id or prop.target_node_id
        findings.append(
            {
                "id": f"struct_banned_{prop_idx}",
                "anchor_node_id": anchor,
                "related_node_ids": [prop.source_node_id, prop.target_node_id],
                "edge_ids": list(prop.edge_ids),
                "severity": "warning",
                "category": "linking",
                "short_title": "连接词过于笼统" if is_zh else "Vague Linking Phrase",
                "statement": prop.statement,
                "problem": (
                    f"连接词「{prop.linking_phrase}」偏泛化，未点明具体的因果、条件或包含关系。"
                    if is_zh
                    else f'"{prop.linking_phrase}" is too generic to specify the exact relationship.'
                ),
                "suggestion": (
                    "建议替换为更精准的机制动词（如「驱动」「决定于」「转化为」「包含」）。"
                    if is_zh
                    else 'Replace with a specific dynamic verb phrase (e.g. "causes", "depends on", "converts into").'
                ),
            }
        )

    for nid in long_concept_ids[:2]:
        node = concept_by_id[nid]
        findings.append(
            {
                "id": f"struct_long_{nid}",
                "anchor_node_id": nid,
                "related_node_ids": [nid],
                "edge_ids": [],
                "severity": "warning",
                "category": "structure",
                "short_title": "概念框文字过长" if is_zh else "Overly Long Concept",
                "statement": node.label,
                "problem": (
                    f"「{node.label[:18]}…」接近完整句子，削弱了概念图的核心概括力。"
                    if is_zh
                    else f'"{node.label[:24]}..." reads like a full sentence rather than a concise concept.'
                ),
                "suggestion": (
                    "建议精简为 2–8 字核心名词短语，把动作与因果表述拆分到连接词中。"
                    if is_zh
                    else "Shorten into a concise noun phrase and move actions into linking phrases."
                ),
            }
        )

    if topology_class in ("Spoke", "Chain") and extracted.root_node_id and len(concepts) >= 4:
        topo_zh = "辐条型" if topology_class == "Spoke" else "链状型"
        findings.append(
            {
                "id": f"struct_topo_{extracted.root_node_id}",
                "anchor_node_id": extracted.root_node_id,
                "related_node_ids": [extracted.root_node_id],
                "edge_ids": [],
                "severity": "warning",
                "category": "structure",
                "short_title": f"结构偏{topo_zh}" if is_zh else f"{topology_class} Structure",
                "statement": concept_by_id[extracted.root_node_id].label,
                "problem": (
                    f"当前概念图整体呈{topo_zh}，层级分化或跨分支关联偏弱。"
                    if is_zh
                    else f"The overall layout is {topology_class}-like with limited hierarchy or cross-branch links."
                ),
                "suggestion": (
                    "建议向下细分 1–2 层下位概念，并在不同分支之间补充 1–2 条交叉连接。"
                    if is_zh
                    else "Add 1–2 deeper sub-levels and 1–2 cross-branch links to form a richer network."
                ),
            }
        )

    return SymbolicAssessment(
        concept_count=len(concepts),
        proposition_count=len(props),
        hierarchy_depth=hierarchy_depth,
        cross_link_count=cross_link_count,
        branch_point_count=branch_points,
        isolated_node_ids=isolated_ids,
        long_concept_node_ids=long_concept_ids,
        unlabeled_prop_indices=unlabeled_indices,
        banned_phrase_prop_indices=banned_indices,
        topology_class=topology_class,
        canas_topological_level=canas_level,
        structure_score=structure_score,
        structural_findings=findings,
    )


def _build_node_adjacency_maps(
    extracted: ExtractedCanvasGraph,
) -> tuple[
    dict[str, list[ExtractedProposition]],
    dict[str, list[ExtractedProposition]],
    dict[str, set[str]],
    set[tuple[str, str]],
    set[tuple[str, str]],
]:
    """Build exact incoming/outgoing/undirected/multi-branch adjacency maps from extracted propositions."""
    incoming: dict[str, list[ExtractedProposition]] = defaultdict(list)
    outgoing: dict[str, list[ExtractedProposition]] = defaultdict(list)
    directed_pairs: set[tuple[str, str]] = set()
    undirected_pairs: set[tuple[str, str]] = set()

    concept_branch: dict[str, str] = {c.id: c.branch_group for c in extracted.concepts}
    concept_branches: dict[str, set[str]] = {
        c.id: ({c.branch_group} if c.branch_group else set()) for c in extracted.concepts
    }

    for p in extracted.propositions:
        incoming[p.target_node_id].append(p)
        outgoing[p.source_node_id].append(p)
        directed_pairs.add((p.source_node_id, p.target_node_id))
        undirected_pairs.add((p.source_node_id, p.target_node_id))
        undirected_pairs.add((p.target_node_id, p.source_node_id))
        src_branch = concept_branch.get(p.source_node_id, "")
        if src_branch and src_branch != "root":
            concept_branches.setdefault(p.target_node_id, set()).add(src_branch)

    return incoming, outgoing, concept_branches, directed_pairs, undirected_pairs


def _build_objective_improvement_hints(
    extracted: ExtractedCanvasGraph,
    symbolic: SymbolicAssessment,
    incoming: dict[str, list[ExtractedProposition]],
    outgoing: dict[str, list[ExtractedProposition]],
    is_zh: bool,
) -> list[str]:
    """Pre-compute 100% graph-verified structural/wording cues so the LLM grounds its advice in real facts."""
    hints: list[str] = []
    concept_by_id = {c.id: c for c in extracted.concepts}

    # 1. Isolated nodes (real fact)
    for nid in symbolic.isolated_node_ids[:2]:
        c = concept_by_id.get(nid)
        if c:
            hints.append(
                f"- 孤立节点：{c.id}「{c.label}」目前没有任何连线。"
                if is_zh
                else f'- Isolated node: {c.id} "{c.label}" has no connections.'
            )

    # 2. Terminal branch leaves with single incoming edge and 0 outgoing edges (genuinely unlinked to other branches)
    branch_leaves: list[ExtractedConceptNode] = []
    for c in extracted.concepts:
        if c.is_root:
            continue
        ins = incoming.get(c.id, [])
        outs = outgoing.get(c.id, [])
        if len(ins) == 1 and len(outs) == 0 and not _FORMULA_RE.search(c.label):
            branch_leaves.append(c)
    if branch_leaves:
        sample = branch_leaves[:5]
        desc = "、".join(
            f"{c.id}「{c.label}」(仅连自「{incoming[c.id][0].source_label}」)" for c in sample
        )
        hints.append(
            f"- 尚未与其他分支相连的末端概念：{desc}（这些节点确实只有单边挂接、0条出边，适合检查是否缺跨分支联系或例子）。"
            if is_zh
            else "- Unlinked terminal concepts (only 1 incoming link, 0 outgoing): "
            + ", ".join(f'{c.id} "{c.label}"' for c in sample)
        )

    # 3. Overly long sentence-like concept labels (excluding chemical/math formulas)
    long_labels = [
        c
        for c in extracted.concepts
        if not c.is_root
        and not _FORMULA_RE.search(c.label)
        and len(_CJK_RE.findall(c.label)) >= 9
    ]
    if long_labels:
        desc = "、".join(f"{c.id}「{c.label}」" for c in long_labels[:3])
        hints.append(
            f"- 文字偏长像完整句子的概念节点：{desc}（可建议精简为核心词，把动作放到连接词上）。"
            if is_zh
            else "- Sentence-like concept labels that can be shortened: "
            + ", ".join(f'{c.id} "{c.label}"' for c in long_labels[:3])
        )

    # 4. Generic static linking phrases (explicitly excluding valid Chinese frame prepositions containing ……)
    generic_props = [
        p
        for p in extracted.propositions
        if p.has_linking_phrase
        and "……" not in p.linking_phrase
        and "..." not in p.linking_phrase
        and p.linking_phrase.strip().lower() in _GENERIC_STATIC_PHRASES
    ]
    if generic_props:
        desc = "、".join(
            f"{p.phrase_node_id or p.target_node_id}({p.source_label}—[{p.linking_phrase}]→{p.target_label})"
            for p in generic_props[:3]
        )
        hints.append(
            f"- 偏笼统的静态连接词：{desc}（可按需换成更能说明具体因果或机制的动词）。"
            if is_zh
            else "- Generic linking phrases that could be more specific: "
            + ", ".join(
                f'{p.phrase_node_id or p.target_node_id} ("{p.linking_phrase}")'
                for p in generic_props[:3]
            )
        )

    return hints


def _build_semantic_assessment_prompt(
    extracted: ExtractedCanvasGraph,
    symbolic: SymbolicAssessment,
    *,
    reference_text: str | None = None,
) -> str:
    """Build fact-grounded, plain-language prompt with full node adjacency and verified hints."""
    is_zh = is_zh_language(extracted.language)
    incoming, outgoing, concept_branches, _, _ = _build_node_adjacency_maps(extracted)

    concept_lines: list[str] = []
    for c in extracted.concepts:
        ins = incoming.get(c.id, [])
        outs = outgoing.get(c.id, [])
        in_str = (
            "；".join(f"←[{p.linking_phrase or '无'}] {p.source_label}" for p in ins)
            if ins
            else ("无" if is_zh else "none")
        )
        out_str = (
            "；".join(f"→[{p.linking_phrase or '无'}] {p.target_label}" for p in outs)
            if outs
            else ("无" if is_zh else "none")
        )
        branches = sorted(b for b in concept_branches.get(c.id, set()) if b)
        branch_tag = "/".join(branches) if branches else c.branch_group
        if is_zh:
            concept_lines.append(
                f"- {c.id}「{c.label}」(L{c.level}, 涉及分支:{branch_tag}) | 已连入: {in_str} | 已连出: {out_str}"
            )
        else:
            concept_lines.append(
                f'- {c.id} "{c.label}" (L{c.level}, branches:{branch_tag}) | IN: {in_str} | OUT: {out_str}'
            )

    prop_lines = [
        f"- #{p.index} (连接词ID={p.phrase_node_id or p.target_node_id}, {'交叉' if p.is_cross_link else '主干'}): "
        f"{p.source_label} --[{p.linking_phrase or '（无连接词）'}]--> {p.target_label}"
        if is_zh
        else f"- #{p.index} (anchor={p.phrase_node_id or p.target_node_id}, {'cross' if p.is_cross_link else 'main'}): "
        f"{p.source_label} --[{p.linking_phrase or '(missing)'}]--> {p.target_label}"
        for p in extracted.propositions
    ]

    objective_hints = _build_objective_improvement_hints(
        extracted, symbolic, incoming, outgoing, is_zh
    )
    hints_block = (
        ("\n【图论实测客观线索（已验证为真，优先参考）】\n" + "\n".join(objective_hints) + "\n")
        if (objective_hints and is_zh)
        else (
            ("\n[Verified Objective Graph Cues]\n" + "\n".join(objective_hints) + "\n")
            if objective_hints
            else ""
        )
    )

    ref_block = ""
    if reference_text and reference_text.strip():
        snippet = reference_text.strip()[:2400]
        ref_block = (
            f"\n【参考资料节选】\n{snippet}\n"
            if is_zh
            else f"\n[Reference Excerpt]\n{snippet}\n"
        )

    if is_zh:
        return (
            "你是一位严谨又亲切、擅长讲透知识点的学科教研老师。请严格对照下方【概念节点全量连接账本】和【命题清单】评分、做内容分析，并给出 **4–5 条备选的具体改进建议**（后端将精选最准确的 3–4 条标在画布节点旁）。\n\n"
            f"【焦点问题】：{extracted.focus_question}\n"
            f"【图概况】：{symbolic.concept_count} 个概念、{symbolic.proposition_count} 条命题、"
            f"{symbolic.hierarchy_depth} 层结构、{symbolic.cross_link_count} 条交叉连接\n"
            f"{ref_block}\n"
            "【概念节点全量连接账本（每个节点已经连入、连出的关系都在这里，写建议前务必逐字核对）】\n"
            + "\n".join(concept_lines)
            + "\n\n【命题清单】\n"
            + "\n".join(prop_lines)
            + f"{hints_block}\n"
            "【核心要求与事实红线（极其重要，必须严格遵守）】\n"
            "1. **严禁与画布事实矛盾（零幻觉红线）**：\n"
            "   - 写任何建议前，必须先查上方【概念节点全量连接账本】的「已连入 / 已连出」；**只要两个概念之间已经存在任何方向的连线，绝对禁止说“没连上 / 缺连线”或建议重复连线**！\n"
            "   - 如果一个节点有 2 条及以上「已连入」，说明它本来就汇合了多个分支，**绝对禁止说它“只挂在某分支 / 与另一分支脱节”**！\n"
            "   - **绝对禁止建议“让箭头从 A 指向 B”而实际图中已经是 A → B**！\n"
            "   - 中文框式连接词（带「……」的如「为……提供能量基础」「为……提供原料」，读作“A 为 B 提供……”）属于规范表达，只要科学无误，**不要指责它“太绕 / 别扭 / 方向不清”**。\n"
            "2. **语言通俗易懂、简短直白**：像老师在旁边点拨一样说大白话，不堆砌生涩术语。\n"
            "3. **讲清内容分析 & 好在哪里**：\n"
            "   - `content_summary`：用 **2 句大白话（≤75字）**说清这幅图讲了哪几块核心内容、逻辑顺不顺。\n"
            "   - `strengths`：给 **2–3 条具体亮点（每条≤28字）**，必须点出图里真实的概念名。\n"
            "4. **给出 4–5 条真实、经得起核对的待改进点（`improvement_spots`）**：\n"
            "   - 有科学错误/因果倒置优先标 `error`；若图整体准确，则优先从【图论实测客观线索】和真实学科知识补全中找 **4–5 个确实成立的改进点**标 `warning`（如：确实 0 跨分支连线的末端场所节点、确实缺少的中间关键环节、确实偏长像句子的概念词、或确实缺另一侧来源的枢纽概念）。\n"
            "   - 每条 `anchor_node_id` 必须从上面的真实节点ID中选，且各条选不同节点、分散在不同分支。\n"
            "   - 如果该建议涉及“把当前节点连到图中另一个已有概念”，请把对方概念名填入 `target_concept` 字段（否则留空），方便系统核验确实尚未相连。\n"
            "   - 每条 `short_title` 4–8字、`problem` 1句大白话（≤24字）、`suggestion` 1句直接做法（≤28字）。\n"
            "5. **命题核验（`proposition_reviews`）保持精简**：\n"
            "   - 按 0–3 分评定（3=准确、2=可优化、1=有偏差、0=科学错误）；完全准确的3分命题只写 `{\"index\": 1, \"accuracy_score\": 3, \"is_dynamic\": true}`（或省略），只需对有错误或可改进的命题补充简短 `problem` 与 `suggestion`。\n\n"
            "请仅返回一个严格 JSON 对象：\n"
            "{\n"
            '  "domain": "学科（如高中生物/初中物理）",\n'
            '  "inferred_grade": "primary | middle | high | university | general",\n'
            '  "content_summary": "用2句大白话总结这幅图讲了什么内容、主线是否清楚（≤75字）",\n'
            '  "strengths": ["结合真实概念名说明好在哪里（≤28字）", "亮点2", "亮点3"],\n'
            '  "improvement_spots": [\n'
            "    {\n"
            '      "anchor_node_id": "真实节点ID",\n'
            '      "target_concept": "若建议连到图中另一个已有概念则填其名称，否则留空",\n'
            '      "severity": "error | warning",\n'
            '      "short_title": "4-8字短标题",\n'
            '      "problem": "一句话大白话指出真实存在的问题（≤24字）",\n'
            '      "suggestion": "一句话告诉怎么改（≤28字）"\n'
            "    }\n"
            "  ],\n"
            '  "proposition_reviews": [\n'
            '    {"index": 1, "accuracy_score": 3, "verdict": "accurate", "is_dynamic": true}\n'
            "  ],\n"
            '  "focus_alignment_score": 8.5,\n'
            '  "content_completeness_score": 8.0,\n'
            '  "cross_link_insight_score": 7.5,\n'
            '  "missing_key_concepts": [\n'
            '    {"concept": "可补充的概念", "reason": "一句话原因（≤20字）", "attach_to": "挂在哪个概念下"}\n'
            "  ],\n"
            '  "suggested_cross_links": [\n'
            '    {"from_concept": "尚未直接相连的概念A", "to_concept": "尚未直接相连的概念B", "suggestion": "用什么连接词连起来（≤22字）"}\n'
            "  ],\n"
            '  "dimension_summaries": {\n'
            '    "propositional_accuracy": "一句话大白话点评（≤22字）",\n'
            '    "focus_coverage": "一句话大白话点评（≤22字）",\n'
            '    "hierarchical_structure": "一句话大白话点评（≤22字）",\n'
            '    "cross_link_integration": "一句话大白话点评（≤22字）",\n'
            '    "linking_phrase_quality": "一句话大白话点评（≤22字）"\n'
            "  },\n"
            '  "priority_improvements": ["最建议先改的第1点（≤26字）", "第2点", "第3点"]\n'
            "}"
        )

    return (
        "You are a friendly, rigorous teacher evaluating a Novak concept map.\n"
        "Use plain, concise, everyday language (no dense academic jargon).\n"
        "CRITICAL FACTUAL GROUNDING RULE: Always check the [Concept Nodes & Full Connections] ledger below BEFORE making any claim. "
        "NEVER claim two concepts are unconnected if ANY link already exists between them in IN or OUT. "
        "NEVER claim a multi-parent node only belongs to one branch. "
        "NEVER suggest reversing or setting an arrow to A -> B when the map already has A -> B.\n"
        "Always return `content_summary`, `strengths`, and **4 to 5** fact-checked `improvement_spots` anchored to distinct real node IDs.\n\n"
        f"[Focus Question]: {extracted.focus_question}\n"
        f"[Map Stats]: {symbolic.concept_count} concepts, {symbolic.proposition_count} propositions, "
        f"{symbolic.hierarchy_depth} levels, {symbolic.cross_link_count} cross-links\n"
        f"{ref_block}\n"
        "[Concept Nodes & Full Connections]\n"
        + "\n".join(concept_lines)
        + "\n\n[Propositions]\n"
        + "\n".join(prop_lines)
        + f"{hints_block}\n"
        "Keep each `short_title` concise (3-6 words), `problem` <= 16 words, `suggestion` <= 18 words.\n"
        "In `proposition_reviews`, keep accurate (score 3) entries compact or omit empty text fields.\n"
        "Return ONLY a single raw JSON object:\n"
        "{\n"
        '  "domain": "subject", "inferred_grade": "primary | middle | high | university | general",\n'
        '  "content_summary": "2 short plain-English sentences explaining what the map covers and how clear its logic is.",\n'
        '  "strengths": ["specific strength naming real concepts", "..."],\n'
        '  "improvement_spots": [{"anchor_node_id": "real_node_id", "target_concept": "", "severity": "error | warning", '
        '"short_title": "short title", "problem": "1 short plain sentence", "suggestion": "1 short actionable fix"}],\n'
        '  "proposition_reviews": [{"index": 1, "accuracy_score": 3, "verdict": "accurate", "is_dynamic": true}],\n'
        '  "focus_alignment_score": 8.0, "content_completeness_score": 8.0, "cross_link_insight_score": 7.5,\n'
        '  "missing_key_concepts": [{"concept": "", "reason": "", "attach_to": ""}],\n'
        '  "suggested_cross_links": [{"from_concept": "", "to_concept": "", "suggestion": ""}],\n'
        '  "dimension_summaries": {"propositional_accuracy": "", "focus_coverage": "", "hierarchical_structure": "", '
        '"cross_link_integration": "", "linking_phrase_quality": ""},\n'
        '  "priority_improvements": ["...", "...", "..."]\n'
        "}"
    )


def _clamp_score(value: Any, low: float, high: float, default: float) -> float:
    try:
        num = float(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, num))


def _grade_band(total_score: float, is_zh: bool) -> dict[str, str]:
    if total_score >= 90:
        return {"code": "A", "label": "优秀" if is_zh else "Excellent"}
    if total_score >= 80:
        return {"code": "B+", "label": "良好偏优" if is_zh else "Very Good"}
    if total_score >= 70:
        return {"code": "B", "label": "良好" if is_zh else "Good"}
    if total_score >= 60:
        return {"code": "C", "label": "合格" if is_zh else "Satisfactory"}
    return {"code": "D", "label": "待提升" if is_zh else "Needs Work"}


def _build_empty_map_report(
    extracted: ExtractedCanvasGraph,
    symbolic: SymbolicAssessment,
) -> dict[str, Any]:
    """Immediate deterministic assessment when a map has 0 propositions."""
    is_zh = is_zh_language(extracted.language)
    dim_scores = {
        "propositional_accuracy": {
            "score": 0.0,
            "max": 30,
            "summary": (
                "画布上尚未形成有效命题连线。" if is_zh else "No connected propositions yet."
            ),
        },
        "focus_coverage": {
            "score": round(min(8.0, symbolic.concept_count * 2.5), 1),
            "max": 25,
            "summary": (
                "已出现少量概念，建议围绕焦点问题继续展开核心分支。"
                if is_zh
                else "A few concepts exist; expand key branches around the focus question."
            ),
        },
        "hierarchical_structure": {
            "score": symbolic.structure_score,
            "max": 20,
            "summary": (
                "当前尚未形成层级结构，需要用连接线建立自上而下的概念关系。"
                if is_zh
                else "No hierarchy yet; connect concepts top-down."
            ),
        },
        "cross_link_integration": {
            "score": 0.0,
            "max": 15,
            "summary": (
                "暂无跨分支交叉连接。" if is_zh else "No cross-branch links yet."
            ),
        },
        "linking_phrase_quality": {
            "score": 0.0,
            "max": 10,
            "summary": (
                "尚未添加连接词。" if is_zh else "No linking phrases added yet."
            ),
        },
    }
    total = round(sum(float(d["score"]) for d in dim_scores.values()), 1)
    return {
        "assessment_version": "1.0",
        "language": extracted.language,
        "focus_question": extracted.focus_question,
        "domain": "",
        "inferred_grade": "general",
        "content_summary": (
            f"当前围绕「{extracted.focus_question}」放了 {symbolic.concept_count} 个概念，但还没有用连线和连接词串成完整的知识关系。"
            if is_zh
            else f'You have {symbolic.concept_count} concept(s) around "{extracted.focus_question}", but no labeled links connecting them yet.'
        ),
        "overall_score": total,
        "grade": _grade_band(total, is_zh),
        "novak_classic_score": 0,
        "topology_profile": {
            "kinchin_class": symbolic.topology_class,
            "canas_topological_level": symbolic.canas_topological_level,
            "concept_count": symbolic.concept_count,
            "proposition_count": 0,
            "hierarchy_depth": symbolic.hierarchy_depth,
            "cross_link_count": 0,
            "dynamic_proposition_ratio": 0.0,
            "isolated_node_count": len(symbolic.isolated_node_ids),
        },
        "dimension_scores": dim_scores,
        "proposition_diagnostics": [],
        "canvas_callouts": symbolic.structural_findings[:_MAX_CANVAS_CALLOUTS],
        "missing_key_concepts": [],
        "suggested_cross_links": [],
        "strengths": [
            (
                "已明确核心焦点问题，做好了概念图建构起点。"
                if is_zh
                else "Focus question is set as a clear starting point."
            )
        ],
        "priority_improvements": [
            (
                "在焦点问题下方建立顶层根概念，并向外拖出 2–4 个一级分支。"
                if is_zh
                else "Add a root concept below the focus question and branch out 2–4 main sub-concepts."
            ),
            (
                "为每条连线补上清晰的连接词（如「包括」「导致」「取决于」），形成完整命题。"
                if is_zh
                else "Label each connection with a clear linking phrase to form valid propositions."
            ),
        ],
        "llm_used": False,
    }


def assemble_assessment_report(
    extracted: ExtractedCanvasGraph,
    symbolic: SymbolicAssessment,
    llm_data: dict[str, Any] | None,
) -> dict[str, Any]:
    """Deterministically fuse Layer-1 symbolic metrics + Layer-2 LLM atomic reviews."""
    is_zh = is_zh_language(extracted.language)
    props = extracted.propositions
    if not props:
        return _build_empty_map_report(extracted, symbolic)

    llm_obj = llm_data if isinstance(llm_data, dict) else {}
    maybe_reviews = llm_obj.get("proposition_reviews")
    raw_reviews: list[Any] = maybe_reviews if isinstance(maybe_reviews, list) else []
    review_by_index: dict[int, dict[str, Any]] = {}
    for item in raw_reviews:
        if not isinstance(item, dict):
            continue
        try:
            idx = int(item.get("index", 0))
        except (TypeError, ValueError):
            continue
        if 1 <= idx <= len(props):
            review_by_index[idx] = item

    diagnostics: list[dict[str, Any]] = []
    acc_scores: list[float] = []
    dynamic_count = 0
    misconception_count = 0
    improvable_count = 0
    valid_prop_count = 0
    valid_cross_links = 0

    for prop in props:
        rev = review_by_index.get(prop.index, {})
        has_banned = prop.index in symbolic.banned_phrase_prop_indices
        missing_phrase = not prop.has_linking_phrase

        default_acc = (
            1.0
            if missing_phrase
            else (2.0 if has_banned else (2.9 if llm_data is not None else 2.5))
        )
        acc = _clamp_score(rev.get("accuracy_score"), 0.0, 3.0, default_acc)
        if missing_phrase:
            acc = min(acc, 1.0)
        elif has_banned:
            acc = min(acc, 2.0)

        raw_verdict = str(rev.get("verdict") or "").strip().lower()
        if acc <= 0.5 or raw_verdict == "misconception":
            verdict: PropositionVerdict = "misconception"
            misconception_count += 1
        elif acc < 2.5 or raw_verdict == "improvable" or missing_phrase or has_banned:
            verdict = "improvable"
            improvable_count += 1
        else:
            verdict = "accurate"

        if acc >= 2.0:
            valid_prop_count += 1
            if prop.is_cross_link:
                valid_cross_links += 1

        is_dynamic = bool(rev.get("is_dynamic", not missing_phrase and not has_banned))
        if is_dynamic and not missing_phrase:
            dynamic_count += 1

        issue_type = str(rev.get("issue_type") or "none").strip().lower()
        if missing_phrase and issue_type == "none":
            issue_type = "missing_linking_phrase"
        elif has_banned and issue_type == "none":
            issue_type = "vague_linking_phrase"

        short_title = " ".join(str(rev.get("short_title") or "").strip().split())
        problem = " ".join(str(rev.get("problem") or "").strip().split())
        suggestion = " ".join(str(rev.get("suggestion") or "").strip().split())

        if verdict != "accurate" and not problem:
            if missing_phrase:
                short_title = short_title or ("缺少连接词" if is_zh else "Missing Linking Phrase")
                problem = (
                    "连线缺少连接词，语义关系不明确。"
                    if is_zh
                    else "Connection lacks a linking phrase."
                )
                suggestion = suggestion or (
                    "请补充具体动词或关系短语（如「导致」「取决于」「包括」）。"
                    if is_zh
                    else "Add a specific relational verb phrase."
                )
            elif has_banned:
                short_title = short_title or ("连接词偏泛化" if is_zh else "Vague Linking Phrase")
                problem = (
                    f"连接词「{prop.linking_phrase}」过于笼统，未阐明具体逻辑关系。"
                    if is_zh
                    else f'Linking phrase "{prop.linking_phrase}" is overly generic.'
                )
                suggestion = suggestion or (
                    "建议替换为明确体现因果或结构关系的动词短语。"
                    if is_zh
                    else "Replace with a more precise dynamic verb phrase."
                )

        acc_scores.append(acc)
        anchor_node_id = prop.phrase_node_id or prop.target_node_id
        diagnostics.append(
            {
                "id": f"prop_{prop.index}",
                "index": prop.index,
                "source_node_id": prop.source_node_id,
                "phrase_node_id": prop.phrase_node_id,
                "target_node_id": prop.target_node_id,
                "anchor_node_id": anchor_node_id,
                "edge_ids": list(prop.edge_ids),
                "statement": prop.statement,
                "is_cross_link": prop.is_cross_link,
                "accuracy_score": round(acc, 1),
                "verdict": verdict,
                "is_dynamic": is_dynamic,
                "issue_type": issue_type,
                "short_title": short_title,
                "problem": problem,
                "suggestion": suggestion,
            }
        )

    # Programmatic 5-dimension scoring (total = 100 pts)
    avg_acc_ratio = (sum(acc_scores) / (len(acc_scores) * 3.0)) if acc_scores else 0.0
    volume_factor = min(1.0, len(props) / 4.0)
    dim1_raw = avg_acc_ratio * 30.0 * (0.65 + 0.35 * volume_factor) - min(
        9.0, misconception_count * 1.8
    )
    dim1_score = round(max(0.0, min(30.0, dim1_raw)), 1)

    focus_align = _clamp_score(llm_obj.get("focus_alignment_score"), 0.0, 10.0, 7.5)
    completeness = _clamp_score(llm_obj.get("content_completeness_score"), 0.0, 10.0, 7.0)
    dim2_score = round(max(0.0, min(25.0, focus_align * 1.3 + completeness * 1.2)), 1)

    dim3_score = symbolic.structure_score

    cross_insight = _clamp_score(
        llm_obj.get("cross_link_insight_score"),
        0.0,
        10.0,
        7.0 if valid_cross_links > 0 else 0.0,
    )
    if symbolic.cross_link_count == 0:
        dim4_score = 0.0
    else:
        cross_count_pts = min(6.0, valid_cross_links * 2.5 + (symbolic.cross_link_count - valid_cross_links) * 0.5)
        dim4_score = round(max(0.0, min(15.0, cross_count_pts + cross_insight * 0.9)), 1)

    non_banned_non_empty = len(props) - len(
        set(symbolic.unlabeled_prop_indices) | set(symbolic.banned_phrase_prop_indices)
    )
    phrase_clarity_ratio = non_banned_non_empty / len(props)
    dynamic_ratio = dynamic_count / len(props)
    dim5_score = round(
        max(0.0, min(10.0, phrase_clarity_ratio * 5.0 + min(1.0, dynamic_ratio / 0.55) * 5.0)),
        1,
    )

    overall_score = round(
        max(0.0, min(100.0, dim1_score + dim2_score + dim3_score + dim4_score + dim5_score)),
        1,
    )

    example_count = sum(1 for c in extracted.concepts if c.node_type == "example")
    novak_classic = (
        valid_prop_count * 1
        + max(0, symbolic.hierarchy_depth - 1) * 5
        + valid_cross_links * 10
        + example_count * 1
    )

    maybe_summaries = llm_obj.get("dimension_summaries")
    raw_summaries: dict[str, Any] = maybe_summaries if isinstance(maybe_summaries, dict) else {}

    def _summary(key: str, fallback: str) -> str:
        val = str(raw_summaries.get(key) or "").strip()
        return val or fallback

    dimension_scores = {
        "propositional_accuracy": {
            "score": dim1_score,
            "max": 30,
            "summary": _summary(
                "propositional_accuracy",
                (
                    f"共 {len(props)} 条命题，{valid_prop_count} 条准确，{misconception_count} 条存在错误/迷思。"
                    if is_zh
                    else f"{valid_prop_count}/{len(props)} propositions accurate; {misconception_count} misconception(s)."
                ),
            ),
        },
        "focus_coverage": {
            "score": dim2_score,
            "max": 25,
            "summary": _summary(
                "focus_coverage",
                (
                    "整体围绕焦点问题展开，核心概念覆盖较清晰。"
                    if is_zh
                    else "Covers the focus question with solid conceptual breadth."
                ),
            ),
        },
        "hierarchical_structure": {
            "score": dim3_score,
            "max": 20,
            "summary": _summary(
                "hierarchical_structure",
                (
                    f"{symbolic.hierarchy_depth} 层结构，形态为 {symbolic.topology_class}（Cañas 拓扑 L{symbolic.canas_topological_level}）。"
                    if is_zh
                    else f"{symbolic.hierarchy_depth} levels, {symbolic.topology_class} morphology (Cañas L{symbolic.canas_topological_level})."
                ),
            ),
        },
        "cross_link_integration": {
            "score": dim4_score,
            "max": 15,
            "summary": _summary(
                "cross_link_integration",
                (
                    f"包含 {symbolic.cross_link_count} 条跨分支交叉连接。"
                    if symbolic.cross_link_count > 0
                    else ("尚未建立跨分支交叉连接，建议补充跨模块关联。" if is_zh else "No cross-branch links yet.")
                )
                if is_zh
                else f"{symbolic.cross_link_count} cross-branch link(s) detected.",
            ),
        },
        "linking_phrase_quality": {
            "score": dim5_score,
            "max": 10,
            "summary": _summary(
                "linking_phrase_quality",
                (
                    f"动态因果/机制类命题占比 {round(dynamic_ratio * 100)}%。"
                    if is_zh
                    else f"Dynamic causal/process propositions account for {round(dynamic_ratio * 100)}%."
                ),
            ),
        },
    }

    # Build prioritized left/right canvas callouts (target 3-4 clear, plain-language callouts).
    valid_concept_ids = {c.id for c in extracted.concepts}
    valid_phrase_ids = {p.phrase_node_id for p in props if p.phrase_node_id}
    all_valid_anchors = valid_concept_ids | valid_phrase_ids
    label_to_node_id: dict[str, str] = {}
    for c in extracted.concepts:
        label_to_node_id[c.label.strip().lower()] = c.id
    for p in props:
        if p.phrase_node_id and p.linking_phrase:
            label_to_node_id.setdefault(p.linking_phrase.strip().lower(), p.phrase_node_id)

    def _resolve_anchor_id(raw_id: Any) -> str:
        candidate = str(raw_id or "").strip()
        if candidate in all_valid_anchors:
            return candidate
        matched = label_to_node_id.get(candidate.lower())
        if matched:
            return matched
        # Substring fallback when LLM includes extra quotes/brackets around a label
        cleaned = candidate.strip("「」\"'“”[]() ")
        if cleaned in all_valid_anchors:
            return cleaned
        return label_to_node_id.get(cleaned.lower(), "")

    canvas_callouts: list[dict[str, Any]] = []
    used_anchors: set[str] = set()

    def _push_callout(callout: dict[str, Any], *, max_cap: int = _TARGET_CANVAS_CALLOUTS) -> None:
        if len(canvas_callouts) >= max_cap:
            return
        anchor = _resolve_anchor_id(callout.get("anchor_node_id"))
        if not anchor or anchor in used_anchors:
            return
        if not str(callout.get("suggestion") or "").strip():
            return
        used_anchors.add(anchor)
        normalized = dict(callout)
        normalized["anchor_node_id"] = anchor
        canvas_callouts.append(normalized)

    # Priority 1: Misconceptions / factual errors / causal inversions (error severity, up to 5)
    for diag in diagnostics:
        if diag["verdict"] != "misconception":
            continue
        _push_callout(
            {
                "id": f"callout_{diag['id']}",
                "anchor_node_id": diag["anchor_node_id"],
                "related_node_ids": [diag["source_node_id"], diag["target_node_id"]],
                "edge_ids": diag["edge_ids"],
                "severity": "error",
                "category": "proposition",
                "short_title": diag["short_title"]
                or ("这里有误" if is_zh else "Needs Fix"),
                "statement": diag["statement"],
                "problem": diag["problem"],
                "suggestion": diag["suggestion"],
            },
            max_cap=_MAX_CANVAS_CALLOUTS,
        )

    # Priority 2: Dedicated plain-language LLM improvement_spots with Layer-3 graph fact-check guard
    incoming_map, outgoing_map, concept_branches_map, directed_pairs, undirected_pairs = (
        _build_node_adjacency_maps(extracted)
    )
    concept_by_id = {c.id: c for c in extracted.concepts}
    phrase_props_by_id: dict[str, list[ExtractedProposition]] = defaultdict(list)
    for p in props:
        if p.phrase_node_id:
            phrase_props_by_id[p.phrase_node_id].append(p)

    def _find_mentioned_concept_ids(text: str, *, exclude_id: str | None = None) -> set[str]:
        low = text.lower()
        matched_ids: set[str] = set()
        for c in extracted.concepts:
            if c.id == exclude_id:
                continue
            clow = c.label.strip().lower()
            if len(clow) >= 2 and clow in low:
                matched_ids.add(c.id)
        return matched_ids

    def _is_contradicted_by_graph(
        *,
        anchor_id: str,
        target_concept_raw: str,
        severity: CalloutSeverity,
        short_title: str,
        problem: str,
        suggestion: str,
    ) -> str | None:
        """Deterministic contradiction guard rejecting LLM hallucinations that conflict with actual edges."""
        combined = f"{short_title} {problem} {suggestion}"

        # Guard A: Claiming two concepts are unconnected / suggesting a duplicate link when already connected.
        if _MISSING_LINK_CLAIM_RE.search(combined):
            candidate_targets: set[str] = set()
            if target_concept_raw:
                tid = _resolve_anchor_id(target_concept_raw)
                if tid in valid_concept_ids and tid != anchor_id:
                    candidate_targets.add(tid)
            if anchor_id in valid_concept_ids:
                problem_mentions = _find_mentioned_concept_ids(
                    f"{short_title} {problem}", exclude_id=anchor_id
                )
                candidate_targets |= problem_mentions
                for tid in candidate_targets:
                    if (anchor_id, tid) in undirected_pairs:
                        return f"already_connected:{anchor_id}<->{tid}"
                # Also catch short-stem Chinese references like "没连呼吸" when "细胞呼吸" is directly connected
                problem_text = f"{short_title} {problem}"
                for nb_prop in [*incoming_map.get(anchor_id, []), *outgoing_map.get(anchor_id, [])]:
                    other_id = (
                        nb_prop.source_node_id
                        if nb_prop.target_node_id == anchor_id
                        else nb_prop.target_node_id
                    )
                    other_node = concept_by_id.get(other_id)
                    other_label = other_node.label if other_node is not None else ""
                    if len(other_label) >= 4:
                        stems = {other_label[:2], other_label[-2:]}
                        for stem in stems:
                            if len(_CJK_RE.findall(stem)) == 2 and (
                                f"没连{stem}" in problem_text
                                or f"未连{stem}" in problem_text
                                or f"没连到{stem}" in problem_text
                                or f"未连到{stem}" in problem_text
                            ):
                                return f"already_connected_stem:{anchor_id}<->{other_id}"

        # Guard B: Claiming a multi-parent convergence node is on the wrong branch / disconnected from a branch it already receives from.
        if anchor_id in valid_concept_ids and _WRONG_BRANCH_CLAIM_RE.search(combined):
            ins = incoming_map.get(anchor_id, [])
            if len(ins) >= 2:
                anchor_branches = concept_branches_map.get(anchor_id, set())
                mentioned = _find_mentioned_concept_ids(combined, exclude_id=anchor_id)
                for mid in mentioned:
                    m_branches = concept_branches_map.get(mid, set())
                    if (anchor_id, mid) in undirected_pairs or (anchor_branches & m_branches):
                        return f"multi_branch_already_linked:{anchor_id}"
                if len(anchor_branches) >= 2:
                    return f"multi_branch_convergence:{anchor_id}"

        # Guard C: Linking-phrase false alarms (same-direction arrow already present, or criticizing valid …… frame phrase).
        if anchor_id in phrase_props_by_id and severity != "error":
            p_list = phrase_props_by_id[anchor_id]
            for p in p_list:
                is_frame_phrase = "……" in p.linking_phrase or "..." in p.linking_phrase
                if is_frame_phrase and (
                    _AWKWARD_FRAME_CLAIM_RE.search(combined) or _SAME_DIR_CLAIM_RE.search(combined)
                ):
                    return f"valid_frame_phrase:{anchor_id}"
                if _SAME_DIR_CLAIM_RE.search(combined):
                    src_pos = combined.find(p.source_label)
                    tgt_pos = combined.find(p.target_label)
                    if src_pos != -1 and tgt_pos != -1 and src_pos < tgt_pos:
                        if (p.source_node_id, p.target_node_id) in directed_pairs:
                            return f"same_direction_already:{p.source_node_id}->{p.target_node_id}"

        return None

    maybe_spots = llm_obj.get("improvement_spots")
    raw_spots: list[Any] = maybe_spots if isinstance(maybe_spots, list) else []
    for idx, spot in enumerate(raw_spots, start=1):
        if not isinstance(spot, dict):
            continue
        anchor = _resolve_anchor_id(spot.get("anchor_node_id"))
        if not anchor:
            continue
        sev_raw = str(spot.get("severity") or "warning").strip().lower()
        sev: CalloutSeverity = "error" if sev_raw == "error" else "warning"
        short_title = " ".join(str(spot.get("short_title") or "").strip().split())
        problem = " ".join(str(spot.get("problem") or "").strip().split())
        suggestion = " ".join(str(spot.get("suggestion") or "").strip().split())
        target_concept_raw = str(spot.get("target_concept") or "").strip()
        if not suggestion:
            continue

        contradiction = _is_contradicted_by_graph(
            anchor_id=anchor,
            target_concept_raw=target_concept_raw,
            severity=sev,
            short_title=short_title,
            problem=problem,
            suggestion=suggestion,
        )
        if contradiction:
            logger.info(
                "Filtered contradicted concept-map assessment callout (%s): %s | %s",
                contradiction,
                short_title,
                problem,
            )
            continue

        # Collect related nodes if anchor is a phrase node
        related = [anchor]
        edge_ids: list[str] = []
        for p in props:
            if p.phrase_node_id == anchor:
                related = [p.source_node_id, p.target_node_id]
                edge_ids = list(p.edge_ids)
                break
        _push_callout(
            {
                "id": f"callout_spot_{idx}_{anchor}",
                "anchor_node_id": anchor,
                "related_node_ids": related,
                "edge_ids": edge_ids,
                "severity": sev,
                "category": "proposition" if anchor in valid_phrase_ids else "structure",
                "short_title": short_title or ("可以更完善" if is_zh else "Can Improve"),
                "statement": "",
                "problem": problem,
                "suggestion": suggestion,
            },
            max_cap=_TARGET_CANVAS_CALLOUTS,
        )

    # Priority 3: Improvable propositions (warning severity)
    for diag in diagnostics:
        if diag["verdict"] != "improvable" or not diag["problem"]:
            continue
        _push_callout(
            {
                "id": f"callout_{diag['id']}",
                "anchor_node_id": diag["anchor_node_id"],
                "related_node_ids": [diag["source_node_id"], diag["target_node_id"]],
                "edge_ids": diag["edge_ids"],
                "severity": "warning",
                "category": "proposition",
                "short_title": diag["short_title"]
                or ("可以更精准" if is_zh else "Can Be Clearer"),
                "statement": diag["statement"],
                "problem": diag["problem"],
                "suggestion": diag["suggestion"],
            },
            max_cap=_TARGET_CANVAS_CALLOUTS,
        )

    # Priority 4: Deterministic structural findings (isolated, missing phrase, overly long, spoke/chain)
    for finding in symbolic.structural_findings:
        _push_callout(finding, max_cap=_TARGET_CANVAS_CALLOUTS)

    # Priority 5: Deterministic refinement floor — guarantee 3-4 helpful, plain-language callouts
    # even on high-scoring maps when LLM returned fewer than 3 spots or fell back.
    if len(canvas_callouts) < _MIN_CANVAS_CALLOUTS and len(extracted.concepts) >= 4:
        # 5a. Suggest cross-links from LLM's suggested_cross_links (only truly unconnected pairs!)
        maybe_xlinks = llm_obj.get("suggested_cross_links")
        if isinstance(maybe_xlinks, list):
            for idx, item in enumerate(maybe_xlinks, start=1):
                if len(canvas_callouts) >= _MIN_CANVAS_CALLOUTS or not isinstance(item, dict):
                    break
                src_label = str(item.get("from_concept") or "").strip()
                tgt_label = str(item.get("to_concept") or "").strip()
                sugg = " ".join(str(item.get("suggestion") or "").strip().split())
                src_id = _resolve_anchor_id(src_label)
                tgt_id = _resolve_anchor_id(tgt_label)
                if src_id and tgt_id and (src_id, tgt_id) in undirected_pairs:
                    continue
                anchor = src_id or tgt_id
                if anchor and sugg:
                    _push_callout(
                        {
                            "id": f"callout_xlink_{idx}_{anchor}",
                            "anchor_node_id": anchor,
                            "related_node_ids": [
                                nid
                                for nid in (_resolve_anchor_id(src_label), _resolve_anchor_id(tgt_label))
                                if nid
                            ],
                            "edge_ids": [],
                            "severity": "warning",
                            "category": "structure",
                            "short_title": "可补跨分支连线" if is_zh else "Add Cross-Link",
                            "statement": "",
                            "problem": (
                                f"「{src_label}」和「{tgt_label}」之间还没有直接连上。"
                                if is_zh and src_label and tgt_label
                                else "Here is a useful connection you can still add."
                            ),
                            "suggestion": sugg,
                        },
                        max_cap=_TARGET_CANVAS_CALLOUTS,
                    )

        # 5b. Suggest attaching missing key concepts
        maybe_missing = llm_obj.get("missing_key_concepts")
        if isinstance(maybe_missing, list):
            for idx, item in enumerate(maybe_missing, start=1):
                if len(canvas_callouts) >= _MIN_CANVAS_CALLOUTS or not isinstance(item, dict):
                    break
                cname = str(item.get("concept") or "").strip()
                attach = str(item.get("attach_to") or "").strip()
                reason = " ".join(str(item.get("reason") or "").strip().split())
                anchor = _resolve_anchor_id(attach)
                if anchor and cname:
                    _push_callout(
                        {
                            "id": f"callout_missing_{idx}_{anchor}",
                            "anchor_node_id": anchor,
                            "related_node_ids": [anchor],
                            "edge_ids": [],
                            "severity": "warning",
                            "category": "structure",
                            "short_title": "可补充关键概念" if is_zh else "Add Key Concept",
                            "statement": "",
                            "problem": reason or (
                                f"「{attach}」下面还可以再展开一点。" if is_zh else f'"{attach}" can be expanded further.'
                            ),
                            "suggestion": (
                                f"建议在「{attach}」下补充「{cname}」并写清关系。"
                                if is_zh
                                else f'Add "{cname}" under "{attach}" with a clear link.'
                            ),
                        },
                        max_cap=_TARGET_CANVAS_CALLOUTS,
                    )

        # 5c. Generic/static linking phrases that can be upgraded to stronger causal verbs
        for prop in props:
            if len(canvas_callouts) >= _MIN_CANVAS_CALLOUTS:
                break
            phrase_norm = prop.linking_phrase.strip().lower()
            if phrase_norm in _GENERIC_STATIC_PHRASES:
                anchor = prop.phrase_node_id or prop.target_node_id
                _push_callout(
                    {
                        "id": f"callout_phrase_refine_{prop.index}",
                        "anchor_node_id": anchor,
                        "related_node_ids": [prop.source_node_id, prop.target_node_id],
                        "edge_ids": list(prop.edge_ids),
                        "severity": "warning",
                        "category": "linking",
                        "short_title": "连接词可更具体" if is_zh else "Sharpen Link Word",
                        "statement": prop.statement,
                        "problem": (
                            f"「{prop.linking_phrase}」偏笼统，看不出具体的因果或作用。"
                            if is_zh
                            else f'"{prop.linking_phrase}" is a bit general.'
                        ),
                        "suggestion": (
                            f"可换成更说明关系的词，讲清「{prop.source_label}」怎样作用于「{prop.target_label}」。"
                            if is_zh
                            else f'Use a more specific verb showing how "{prop.source_label}" acts on "{prop.target_label}".'
                        ),
                    },
                    max_cap=_TARGET_CANVAS_CALLOUTS,
                )

        # 5d. Long concept labels (softer threshold > 9 CJK chars) or leaf nodes without outgoing links
        out_counts: dict[str, int] = defaultdict(int)
        for p in props:
            out_counts[p.source_node_id] += 1
        leaf_concepts = [
            c for c in extracted.concepts if not c.is_root and out_counts.get(c.id, 0) == 0
        ]
        # Prefer spreading across distinct branches (left & right)
        leaf_concepts.sort(key=lambda c: (c.x, c.y))
        if len(leaf_concepts) >= 2:
            # Interleave leftmost and rightmost leaves for balanced left/right callouts
            ordered_leaves: list[ExtractedConceptNode] = []
            lo, hi = 0, len(leaf_concepts) - 1
            while lo <= hi:
                ordered_leaves.append(leaf_concepts[lo])
                if lo != hi:
                    ordered_leaves.append(leaf_concepts[hi])
                lo += 1
                hi -= 1
        else:
            ordered_leaves = leaf_concepts

        for leaf in ordered_leaves:
            if len(canvas_callouts) >= _MIN_CANVAS_CALLOUTS:
                break
            cjk_len = len(_CJK_RE.findall(leaf.label))
            if cjk_len >= 9:
                _push_callout(
                    {
                        "id": f"callout_long_refine_{leaf.id}",
                        "anchor_node_id": leaf.id,
                        "related_node_ids": [leaf.id],
                        "edge_ids": [],
                        "severity": "warning",
                        "category": "structure",
                        "short_title": "文字可再精简" if is_zh else "Keep Label Short",
                        "statement": "",
                        "problem": (
                            f"「{leaf.label}」字数偏多，像一句完整的话。"
                            if is_zh
                            else f'"{leaf.label}" reads like a full sentence.'
                        ),
                        "suggestion": (
                            "建议拆成简短核心词，把动作放到连接词上，图会更清爽。"
                            if is_zh
                            else "Trim into a short noun phrase and move actions to the link."
                        ),
                    },
                    max_cap=_TARGET_CANVAS_CALLOUTS,
                )
            else:
                _push_callout(
                    {
                        "id": f"callout_leaf_refine_{leaf.id}",
                        "anchor_node_id": leaf.id,
                        "related_node_ids": [leaf.id],
                        "edge_ids": [],
                        "severity": "warning",
                        "category": "structure",
                        "short_title": "可继续连线延伸" if is_zh else "Connect Further",
                        "statement": "",
                        "problem": (
                            f"「{leaf.label}」目前是末端节点，还没和其它分支呼应。"
                            if is_zh
                            else f'"{leaf.label}" ends here without linking to other branches.'
                        ),
                        "suggestion": (
                            f"可把「{leaf.label}」连向相关过程，或往下补 1 个具体例子。"
                            if is_zh
                            else f'Link "{leaf.label}" to a related process or add a concrete example.'
                        ),
                    },
                    max_cap=_TARGET_CANVAS_CALLOUTS,
                )

        # 5e. Mid-level non-root concept refinement if still under 3 callouts
        for concept in sorted(extracted.concepts, key=lambda c: (-c.level, c.x)):
            if len(canvas_callouts) >= _MIN_CANVAS_CALLOUTS:
                break
            if concept.is_root or concept.id in used_anchors:
                continue
            _push_callout(
                {
                    "id": f"callout_concept_refine_{concept.id}",
                    "anchor_node_id": concept.id,
                    "related_node_ids": [concept.id],
                    "edge_ids": [],
                    "severity": "warning",
                    "category": "structure",
                    "short_title": "这里还能再补充" if is_zh else "Can Expand Here",
                    "statement": "",
                    "problem": (
                        f"「{concept.label}」附近还可以补出条件或具体细节。"
                        if is_zh
                        else f'"{concept.label}" could include one more supporting detail.'
                    ),
                    "suggestion": (
                        f"可在「{concept.label}」下补充具体条件、过程或跨分支连线。"
                        if is_zh
                        else f'Add a concrete condition, step, or cross-link from "{concept.label}".'
                    ),
                },
                max_cap=_TARGET_CANVAS_CALLOUTS,
            )

    # Parse missing key concepts, cross-link ideas, content summary, strengths, and priority improvements.
    missing_concepts: list[dict[str, str]] = []
    maybe_missing_list = llm_obj.get("missing_key_concepts")
    if isinstance(maybe_missing_list, list):
        for item in maybe_missing_list[:4]:
            if not isinstance(item, dict):
                continue
            cname = " ".join(str(item.get("concept") or "").strip().split())
            if not cname:
                continue
            missing_concepts.append(
                {
                    "concept": cname,
                    "reason": " ".join(str(item.get("reason") or "").strip().split()),
                    "attach_to": " ".join(str(item.get("attach_to") or "").strip().split()),
                }
            )

    suggested_cross_links: list[dict[str, str]] = []
    maybe_suggested_x = llm_obj.get("suggested_cross_links")
    if isinstance(maybe_suggested_x, list):
        for item in maybe_suggested_x[:4]:
            if not isinstance(item, dict):
                continue
            sugg = " ".join(str(item.get("suggestion") or "").strip().split())
            if not sugg:
                continue
            from_c = " ".join(str(item.get("from_concept") or "").strip().split())
            to_c = " ".join(str(item.get("to_concept") or "").strip().split())
            from_id = _resolve_anchor_id(from_c)
            to_id = _resolve_anchor_id(to_c)
            # Filter out cross-link suggestions between concepts that are already directly connected.
            if from_id and to_id and (from_id, to_id) in undirected_pairs:
                continue
            suggested_cross_links.append(
                {
                    "from_concept": from_c,
                    "to_concept": to_c,
                    "suggestion": sugg,
                }
            )
            if len(suggested_cross_links) >= 3:
                break

    root_label = next((c.label for c in extracted.concepts if c.is_root), "")
    level1_labels = [c.label for c in extracted.concepts if c.level == 1][:4]
    raw_content_summary = " ".join(str(llm_obj.get("content_summary") or "").strip().split())
    if raw_content_summary:
        content_summary = raw_content_summary
    elif is_zh:
        branch_text = "、".join(f"「{lbl}」" for lbl in level1_labels)
        if root_label and branch_text:
            content_summary = (
                f"这幅图以「{root_label}」为核心，从 {branch_text} 等方向展开回答焦点问题，整体框架比较清楚。"
            )
        else:
            content_summary = (
                f"这幅图围绕「{extracted.focus_question}」梳理了 {symbolic.concept_count} 个核心概念与 {len(props)} 组关系，脉络较清晰。"
            )
    else:
        branch_text = ", ".join(f'"{lbl}"' for lbl in level1_labels)
        if root_label and branch_text:
            content_summary = (
                f'This map centers on "{root_label}" and unfolds through {branch_text} to answer the focus question clearly.'
            )
        else:
            content_summary = (
                f'This map connects {symbolic.concept_count} concepts across {len(props)} propositions around "{extracted.focus_question}".'
            )

    maybe_strengths = llm_obj.get("strengths")
    raw_strengths: list[Any] = maybe_strengths if isinstance(maybe_strengths, list) else []
    strengths = [
        " ".join(str(s).strip().split())
        for s in raw_strengths
        if str(s).strip()
    ][:4]
    if not strengths:
        if is_zh:
            fallback_strengths: list[str] = []
            if root_label and level1_labels:
                fallback_strengths.append(
                    f"以「{root_label}」统领「{'」「'.join(level1_labels[:3])}」等主线，分工清楚。"
                )
            if symbolic.cross_link_count > 0:
                fallback_strengths.append(
                    f"打通了 {symbolic.cross_link_count} 处跨分支联系，把孤立知识点串成了网。"
                )
            if not fallback_strengths:
                fallback_strengths.append("主题聚焦明确，已经搭起了基本知识框架。")
            strengths = fallback_strengths
        else:
            strengths = [
                f'Centers clearly on "{root_label or extracted.focus_question}" with structured branches.'
            ]

    maybe_improvements = llm_obj.get("priority_improvements")
    raw_improvements: list[Any] = (
        maybe_improvements if isinstance(maybe_improvements, list) else []
    )
    priority_improvements = [
        " ".join(str(s).strip().split())
        for s in raw_improvements
        if str(s).strip()
    ][:4]
    if not priority_improvements:
        priority_improvements = [c["suggestion"] for c in canvas_callouts[:4]]

    return {
        "assessment_version": "1.0",
        "language": extracted.language,
        "focus_question": extracted.focus_question,
        "domain": str(llm_obj.get("domain") or "").strip(),
        "inferred_grade": str(llm_obj.get("inferred_grade") or "general").strip(),
        "content_summary": content_summary,
        "overall_score": overall_score,
        "grade": _grade_band(overall_score, is_zh),
        "novak_classic_score": novak_classic,
        "topology_profile": {
            "kinchin_class": symbolic.topology_class,
            "canas_topological_level": symbolic.canas_topological_level,
            "concept_count": symbolic.concept_count,
            "proposition_count": len(props),
            "hierarchy_depth": symbolic.hierarchy_depth,
            "cross_link_count": symbolic.cross_link_count,
            "dynamic_proposition_ratio": round(dynamic_ratio, 3),
            "isolated_node_count": len(symbolic.isolated_node_ids),
            "misconception_count": misconception_count,
            "improvable_count": improvable_count,
            "accurate_count": len(props) - misconception_count - improvable_count,
        },
        "dimension_scores": dimension_scores,
        "proposition_diagnostics": diagnostics,
        "canvas_callouts": canvas_callouts,
        "missing_key_concepts": missing_concepts,
        "suggested_cross_links": suggested_cross_links,
        "strengths": strengths,
        "priority_improvements": priority_improvements,
        "llm_used": llm_data is not None,
    }


def _parse_assessment_llm_payload(raw: str | dict[Any, Any]) -> dict[str, Any] | None:
    """Robustly unpack dict or JSON string returned by the LLM caller."""
    if isinstance(raw, dict):
        if "_error" in raw:
            return None
        # Handle envelope shapes if an upstream wrapper returns {"content": "..."}
        if "content" in raw and isinstance(raw["content"], str) and "dimension_summaries" not in raw:
            raw = raw["content"]
        else:
            return raw

    if isinstance(raw, str):
        parsed = extract_json_from_response(raw, allow_partial=False)
        if isinstance(parsed, dict) and "_error" not in parsed:
            return parsed
        # Last-chance partial JSON recovery so clipped tail fields do not wipe out the whole review.
        partial = extract_json_from_response(raw, allow_partial=True)
        if isinstance(partial, dict) and "_error" not in partial:
            logger.warning(
                "Concept map LLM assessment JSON needed partial recovery (raw_len=%d).",
                len(raw),
            )
            return partial
    return None


async def run_concept_map_assessment(
    spec: dict[str, Any],
    *,
    language: str = "zh",
    model: str = "qwen",
    reference_text: str | None = None,
    dispatch_kwargs: dict[str, Any] | None = None,
    llm_caller: AssessmentLLMCaller | None = None,
) -> dict[str, Any]:
    """Run the complete Neuro-Symbolic automated assessment on a concept map Canvas Spec."""
    extracted = extract_concept_map_for_assessment(spec, language_hint=language)
    symbolic = compute_symbolic_assessment(extracted)

    if not extracted.propositions:
        return _build_empty_map_report(extracted, symbolic)

    prompt = _build_semantic_assessment_prompt(
        extracted,
        symbolic,
        reference_text=reference_text,
    )
    stage_req = LLMStageRequest(
        stage_name="concept_map_assess",
        prompt=prompt,
        max_tokens=3800,
        temperature=0.2,
    )

    base_kwargs = dict(dispatch_kwargs or {})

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
            request_type="concept_map_assessment",
            **base_kwargs,
        )

    caller = llm_caller or _default_caller
    llm_data: dict[str, Any] | None = None

    try:
        raw = await caller(stage_req)
        llm_data = _parse_assessment_llm_payload(raw)
        if llm_data is None:
            logger.warning(
                "Concept map LLM assessment returned unparseable payload (len=%d); retrying once.",
                len(str(raw)),
            )
            retry_req = LLMStageRequest(
                stage_name="concept_map_assess_retry",
                prompt=prompt,
                max_tokens=3800,
                temperature=0.1,
            )
            raw_retry = await caller(retry_req)
            llm_data = _parse_assessment_llm_payload(raw_retry)
            if llm_data is None:
                logger.warning(
                    "Concept map LLM assessment retry still unparseable; falling back to symbolic score."
                )
    except (*LLM_CALL_FAILURES, *JSON_PARSE_ERRORS, ValueError) as exc:
        logger.warning("Concept map LLM assessment failed (%s); falling back to symbolic score.", exc)
        llm_data = None

    return assemble_assessment_report(extracted, symbolic, llm_data)
