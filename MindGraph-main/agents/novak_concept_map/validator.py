"""
Deterministic symbolic validator and Novak-Gowin scorer for Novak concept maps.

Uses NetworkX to enforce connectivity, hierarchical DAG monotonicity, concise
noun/verb phrasing, banned linking words, and Vossen et al. (2025) degree-based
anti-degeneration checks (preventing Spoke and Chain collapses).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import networkx

from agents.novak_concept_map.schema import (
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
    NovakScoreSummary,
    NovakValidationReport,
    TopologyClass,
    ValidationIssue,
    VossenTopologyMetrics,
)

_SENTENCE_PUNCT_RE = re.compile(r"[。！？?!；;]|(?<!\d)\.(?!\d)(?=\s|$)")
_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")

BANNED_LINKING_PHRASES: frozenset[str] = frozenset(
    {
        "有关",
        "相关",
        "有关系",
        "联系",
        "关系",
        "和",
        "与",
        "以及",
        "的",
        "and",
        "or",
        "related to",
        "relates to",
        "associated with",
        "connected to",
        "about",
        "with respect to",
    }
)


@dataclass(frozen=True)
class ValidatorConfig:
    """Configurable structural and pedagogical thresholds."""

    min_concepts_hard: int = 6
    max_concepts_hard: int = 34
    min_concepts_recommended: int = 12
    max_concepts_recommended: int = 28
    max_concept_cjk_chars: int = 16
    max_concept_latin_words: int = 7
    max_phrase_cjk_chars: int = 14
    max_phrase_latin_words: int = 7
    min_hierarchy_depth: int = 3
    min_cross_links: int = 1
    min_dynamic_ratio: float = 0.40


def _normalize_key(text: str) -> str:
    """Case-folded whitespace-collapsed comparison key."""
    return " ".join(text.strip().lower().split())


def _is_cjk_dominant(text: str) -> bool:
    """Return True when CJK characters make up at least a third of non-space chars."""
    non_space = [char for char in text if not char.isspace()]
    if not non_space:
        return False
    cjk_count = sum(1 for char in non_space if _CJK_CHAR_RE.match(char))
    return cjk_count * 3 >= len(non_space)


def _count_latin_words(text: str) -> int:
    """Count whitespace-separated tokens for non-CJK text."""
    return len([token for token in text.strip().split() if token])


def _count_cjk_length(text: str) -> int:
    """Count non-whitespace characters for CJK text."""
    return len([char for char in text if not char.isspace()])


def _percentile(sorted_values: list[int], fraction: float) -> float:
    """Compute linear-interpolated percentile on a non-empty sorted list."""
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return float(sorted_values[0])
    position = (len(sorted_values) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return float(sorted_values[lower])
    weight = position - lower
    return sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight


def _check_concepts(
    concepts: list[NovakConcept],
    cfg: ValidatorConfig,
    issues: list[ValidationIssue],
) -> dict[str, NovakConcept]:
    """Validate concept uniqueness, root count, and concise phrase bounds."""
    concept_map: dict[str, NovakConcept] = {}
    seen_labels: dict[str, str] = {}

    for concept in concepts:
        if concept.id in concept_map:
            issues.append(
                ValidationIssue(
                    code="DUPLICATE_CONCEPT_ID",
                    severity="error",
                    message=f"Duplicate concept id '{concept.id}'.",
                    target_ids=[concept.id],
                )
            )
            continue
        concept_map[concept.id] = concept

        norm_label = _normalize_key(concept.label)
        if norm_label in seen_labels:
            issues.append(
                ValidationIssue(
                    code="DUPLICATE_CONCEPT_LABEL",
                    severity="error",
                    message=(
                        f"Concept label '{concept.label}' appears more than once "
                        f"({seen_labels[norm_label]}, {concept.id})."
                    ),
                    target_ids=[seen_labels[norm_label], concept.id],
                )
            )
        else:
            seen_labels[norm_label] = concept.id

        if _SENTENCE_PUNCT_RE.search(concept.label):
            issues.append(
                ValidationIssue(
                    code="CONCEPT_CONTAINS_SENTENCE_PUNCT",
                    severity="error",
                    message=f"Concept '{concept.label}' looks like a sentence rather than a concise phrase.",
                    target_ids=[concept.id],
                )
            )

        if _is_cjk_dominant(concept.label):
            if _count_cjk_length(concept.label) > cfg.max_concept_cjk_chars:
                issues.append(
                    ValidationIssue(
                        code="CONCEPT_TOO_LONG",
                        severity="error",
                        message=(
                            f"Concept '{concept.label}' exceeds {cfg.max_concept_cjk_chars} characters; "
                            "shorten to a concise noun phrase."
                        ),
                        target_ids=[concept.id],
                    )
                )
        elif _count_latin_words(concept.label) > cfg.max_concept_latin_words:
            issues.append(
                ValidationIssue(
                    code="CONCEPT_TOO_LONG",
                    severity="error",
                    message=(
                        f"Concept '{concept.label}' exceeds {cfg.max_concept_latin_words} words; "
                        "shorten to a concise noun phrase."
                    ),
                    target_ids=[concept.id],
                )
            )

    root_concepts = [concept for concept in concept_map.values() if concept.level == 0]
    if len(root_concepts) != 1:
        issues.append(
            ValidationIssue(
                code="INVALID_ROOT_COUNT",
                severity="error",
                message=f"Expected exactly 1 Level-0 root concept, found {len(root_concepts)}.",
                target_ids=[concept.id for concept in root_concepts],
            )
        )

    concept_count = len(concept_map)
    if concept_count < cfg.min_concepts_hard:
        issues.append(
            ValidationIssue(
                code="TOO_FEW_CONCEPTS",
                severity="error",
                message=f"Only {concept_count} concepts; need at least {cfg.min_concepts_hard}.",
            )
        )
    elif concept_count < cfg.min_concepts_recommended:
        issues.append(
            ValidationIssue(
                code="CONCEPT_COUNT_BELOW_TARGET",
                severity="warning",
                message=(
                    f"Concept count ({concept_count}) is below the recommended range "
                    f"[{cfg.min_concepts_recommended}, {cfg.max_concepts_recommended}]."
                ),
            )
        )

    if concept_count > cfg.max_concepts_hard:
        issues.append(
            ValidationIssue(
                code="TOO_MANY_CONCEPTS",
                severity="error",
                message=f"{concept_count} concepts exceeds hard limit {cfg.max_concepts_hard}.",
            )
        )
    elif concept_count > cfg.max_concepts_recommended:
        issues.append(
            ValidationIssue(
                code="CONCEPT_COUNT_ABOVE_TARGET",
                severity="warning",
                message=(
                    f"Concept count ({concept_count}) exceeds the recommended upper bound "
                    f"{cfg.max_concepts_recommended}."
                ),
            )
        )

    return concept_map


def _check_propositions(
    propositions: list[NovakProposition],
    concept_map: dict[str, NovakConcept],
    cfg: ValidatorConfig,
    issues: list[ValidationIssue],
) -> tuple[list[NovakProposition], int]:
    """Validate proposition endpoints, linking phrase quality, and level monotonicity."""
    valid_propositions: list[NovakProposition] = []

    for idx, prop in enumerate(propositions):
        prop_ref = prop.id or f"prop-{idx + 1}"
        if prop.from_concept not in concept_map or prop.to_concept not in concept_map:
            issues.append(
                ValidationIssue(
                    code="DANGLING_PROPOSITION_ENDPOINT",
                    severity="error",
                    message=(
                        f"Proposition {prop_ref} references unknown concept "
                        f"('{prop.from_concept}' -> '{prop.to_concept}')."
                    ),
                    target_ids=[prop.from_concept, prop.to_concept],
                )
            )
            continue

        if prop.from_concept == prop.to_concept:
            issues.append(
                ValidationIssue(
                    code="SELF_LOOP_PROPOSITION",
                    severity="error",
                    message=f"Proposition {prop_ref} forms a self-loop on '{prop.from_concept}'.",
                    target_ids=[prop.from_concept],
                )
            )
            continue

        phrase = prop.linking_phrase.strip()
        if not phrase:
            issues.append(
                ValidationIssue(
                    code="EMPTY_LINKING_PHRASE",
                    severity="error",
                    message=f"Proposition {prop_ref} has an empty linking phrase.",
                    target_ids=[prop.from_concept, prop.to_concept],
                )
            )
            continue

        norm_phrase = _normalize_key(phrase)
        if norm_phrase in BANNED_LINKING_PHRASES:
            issues.append(
                ValidationIssue(
                    code="BANNED_LINKING_PHRASE",
                    severity="error",
                    message=(
                        f"Linking phrase '{phrase}' in {prop_ref} is too vague; "
                        "use a specific verb or causal/structural predicate."
                    ),
                    target_ids=[prop.from_concept, prop.to_concept],
                )
            )
            continue

        if _is_cjk_dominant(phrase):
            if _count_cjk_length(phrase) > cfg.max_phrase_cjk_chars:
                issues.append(
                    ValidationIssue(
                        code="LINKING_PHRASE_TOO_LONG",
                        severity="warning",
                        message=f"Linking phrase '{phrase}' is longer than {cfg.max_phrase_cjk_chars} characters.",
                        target_ids=[prop.from_concept, prop.to_concept],
                    )
                )
        elif _count_latin_words(phrase) > cfg.max_phrase_latin_words:
            issues.append(
                ValidationIssue(
                    code="LINKING_PHRASE_TOO_LONG",
                    severity="warning",
                    message=f"Linking phrase '{phrase}' is longer than {cfg.max_phrase_latin_words} words.",
                    target_ids=[prop.from_concept, prop.to_concept],
                )
            )

        src = concept_map[prop.from_concept]
        tgt = concept_map[prop.to_concept]

        if not prop.is_cross_link:
            if prop.layout_hint == "horizontal_chain":
                if src.level != tgt.level:
                    issues.append(
                        ValidationIssue(
                            code="HORIZONTAL_CHAIN_LEVEL_MISMATCH",
                            severity="warning",
                            message=(
                                f"Horizontal chain {prop_ref} connects level {src.level} "
                                f"to level {tgt.level}."
                            ),
                            target_ids=[src.id, tgt.id],
                        )
                    )
            elif src.level >= tgt.level:
                issues.append(
                    ValidationIssue(
                        code="BACKBONE_LEVEL_REVERSAL",
                        severity="error",
                        message=(
                            f"Backbone proposition {prop_ref} ('{src.label}' L{src.level} -> "
                            f"'{tgt.label}' L{tgt.level}) must point strictly downward or be marked "
                            "is_cross_link=True / layout_hint='horizontal_chain'."
                        ),
                        target_ids=[src.id, tgt.id],
                    )
                )

        valid_propositions.append(prop)

    in_degree: dict[str, int] = {}
    for prop in valid_propositions:
        in_degree[prop.to_concept] = in_degree.get(prop.to_concept, 0) + 1

    cross_link_count = 0
    for prop in valid_propositions:
        src = concept_map[prop.from_concept]
        tgt = concept_map[prop.to_concept]
        is_structural_cross = (
            prop.layout_hint != "horizontal_chain"
            and src.branch_group != tgt.branch_group
            and src.branch_group != "root"
            and tgt.branch_group != "root"
            and src.level > 0
            and tgt.level > 0
            and (src.level >= tgt.level or in_degree.get(tgt.id, 0) >= 2)
        )
        if prop.is_cross_link or is_structural_cross:
            cross_link_count += 1

    return valid_propositions, cross_link_count


def _classify_topology(
    undirected: networkx.Graph,
    hierarchy_depth: int,
    degrees: list[int],
    issues: list[ValidationIssue],
) -> TopologyClass:
    """Classify map topology into Fragmented, Spoke, Chain, or Net (Vossen / Kinchin)."""
    concept_count = undirected.number_of_nodes()
    if concept_count == 0:
        return "Fragmented"

    components = list(networkx.connected_components(undirected))
    if len(components) > 1:
        isolated = [node_id for node_id, deg in undirected.degree() if deg == 0]
        issues.append(
            ValidationIssue(
                code="DISCONNECTED_GRAPH",
                severity="error",
                message=(
                    f"Concept map has {len(components)} disconnected components"
                    + (f" (isolated nodes: {', '.join(isolated)})" if isolated else "")
                    + "."
                ),
                target_ids=isolated,
            )
        )
        return "Fragmented"

    if not degrees:
        return "Fragmented"

    max_degree = max(degrees)
    edge_count = undirected.number_of_edges()

    if concept_count >= 6:
        leaf_count = sum(1 for deg in degrees if deg <= 1)
        is_hub_dominated = edge_count > 0 and max_degree >= 0.75 * edge_count and leaf_count >= 0.75 * concept_count
        if hierarchy_depth <= 2 or is_hub_dominated:
            issues.append(
                ValidationIssue(
                    code="SPOKE_DEGENERATION",
                    severity="error",
                    message=(
                        "Topology collapsed into a flat Spoke (radial hub) map; "
                        "add deeper subordinate hierarchy levels and inter-branch links."
                    ),
                )
            )
            return "Spoke"

        branching_nodes = sum(1 for deg in degrees if deg >= 3)
        if max_degree <= 2 or (hierarchy_depth >= 4 and branching_nodes == 0):
            issues.append(
                ValidationIssue(
                    code="CHAIN_DEGENERATION",
                    severity="error",
                    message=(
                        "Topology collapsed into a linear Chain with no branching; "
                        "expand multiple parallel branches and cross-links."
                    ),
                )
            )
            return "Chain"

    return "Net"


def validate_novak_graph(
    graph_ir: NovakGraphIR,
    config: ValidatorConfig | None = None,
) -> NovakValidationReport:
    """Run deterministic NetworkX, Vossen topology, and Novak-Gowin validation."""
    cfg = config or ValidatorConfig()
    issues: list[ValidationIssue] = []

    concept_map = _check_concepts(graph_ir.concepts, cfg, issues)
    valid_propositions, cross_link_count = _check_propositions(
        graph_ir.propositions,
        concept_map,
        cfg,
        issues,
    )

    undirected = networkx.Graph()
    backbone_dag = networkx.DiGraph()
    for concept_id in concept_map:
        undirected.add_node(concept_id)
        backbone_dag.add_node(concept_id)

    for prop in valid_propositions:
        undirected.add_edge(prop.from_concept, prop.to_concept)
        if not prop.is_cross_link:
            backbone_dag.add_edge(prop.from_concept, prop.to_concept)

    if not networkx.is_directed_acyclic_graph(backbone_dag):
        cycle_nodes: list[str] = []
        try:
            cycle_edges = networkx.find_cycle(backbone_dag)
            cycle_nodes = sorted({node for edge in cycle_edges for node in edge})
        except networkx.NetworkXNoCycle:
            cycle_nodes = []
        issues.append(
            ValidationIssue(
                code="BACKBONE_CYCLE",
                severity="error",
                message=(
                    "Non-cross-link backbone contains a cycle; break the cycle or "
                    "mark feedback edges with is_cross_link=True."
                ),
                target_ids=cycle_nodes,
            )
        )

    distinct_levels = {concept.level for concept in concept_map.values()}
    hierarchy_depth = len(distinct_levels)
    if concept_map and hierarchy_depth < cfg.min_hierarchy_depth:
        issues.append(
            ValidationIssue(
                code="SHALLOW_HIERARCHY",
                severity="warning",
                message=(
                    f"Hierarchy has only {hierarchy_depth} level(s); "
                    f"target at least {cfg.min_hierarchy_depth} distinct levels."
                ),
            )
        )

    degrees = sorted(int(deg) for _, deg in undirected.degree())
    mean_degree = sum(degrees) / len(degrees) if degrees else 0.0
    variance = (
        sum((deg - mean_degree) ** 2 for deg in degrees) / len(degrees)
        if degrees
        else 0.0
    )
    std_degree = math.sqrt(variance)
    q3_degree = _percentile(degrees, 0.75)
    max_degree = max(degrees) if degrees else 0

    topology_class = _classify_topology(undirected, hierarchy_depth, degrees, issues)

    dynamic_count = sum(1 for prop in valid_propositions if prop.proposition_type == "dynamic")
    dynamic_ratio = dynamic_count / len(valid_propositions) if valid_propositions else 0.0

    if cross_link_count < cfg.min_cross_links:
        issues.append(
            ValidationIssue(
                code="TOO_FEW_CROSS_LINKS",
                severity="warning",
                message=(
                    f"Found {cross_link_count} cross-link(s); add at least {cfg.min_cross_links} "
                    "meaningful cross-branch proposition(s)."
                ),
            )
        )

    if valid_propositions and dynamic_ratio < cfg.min_dynamic_ratio:
        issues.append(
            ValidationIssue(
                code="LOW_DYNAMIC_PROPOSITION_RATIO",
                severity="warning",
                message=(
                    f"Dynamic proposition ratio is {dynamic_ratio:.0%}; "
                    f"aim for at least {cfg.min_dynamic_ratio:.0%} causal/process predicates."
                ),
            )
        )

    example_count = sum(1 for concept in concept_map.values() if concept.node_type == "example")
    proposition_score = len(valid_propositions)
    hierarchy_score = max(0, hierarchy_depth - 1) * 5
    cross_link_score = cross_link_count * 10
    example_score = example_count
    total_score = proposition_score + hierarchy_score + cross_link_score + example_score

    metrics = VossenTopologyMetrics(
        concept_count=len(concept_map),
        proposition_count=len(valid_propositions),
        hierarchy_depth=hierarchy_depth,
        mean_degree=round(mean_degree, 3),
        std_degree=round(std_degree, 3),
        q3_degree=round(q3_degree, 3),
        max_degree=max_degree,
        cross_link_count=cross_link_count,
        dynamic_proposition_ratio=round(dynamic_ratio, 3),
        topology_class=topology_class,
    )
    score = NovakScoreSummary(
        proposition_score=proposition_score,
        hierarchy_score=hierarchy_score,
        cross_link_score=cross_link_score,
        example_score=example_score,
        total_score=total_score,
    )

    is_valid = all(issue.severity != "error" for issue in issues)
    return NovakValidationReport(
        is_valid=is_valid,
        issues=issues,
        metrics=metrics,
        score=score,
    )
