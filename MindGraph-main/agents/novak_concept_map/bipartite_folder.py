"""
IHMC CXL-isomorphic bipartite folding algorithm and .cxl XML exporter.

Automatically merges shared linking phrases across 1:N fan-out, N:1 convergence,
and M:N biclique propositions into independent linking-phrase nodes connected by
strictly alternating edges (Concept -> LinkingPhrase -> Concept).
"""

from __future__ import annotations

from collections import defaultdict
from xml.etree import ElementTree

from agents.novak_concept_map.schema import (
    BipartiteConceptMap,
    BipartiteEdge,
    BipartiteLinkingPhrase,
    LayoutHintKind,
    NovakConcept,
    NovakGraphIR,
    NovakLayoutResult,
    NovakProposition,
    PropositionKind,
)


def _normalize_phrase(text: str) -> str:
    """Case-insensitive normalized key for merging equivalent linking phrases."""
    return " ".join(text.strip().lower().split())


def _levels_compatible(levels: list[int], max_span: int = 1) -> bool:
    """Return True when all concept levels lie within max_span of each other."""
    if len(levels) <= 1:
        return True
    return max(levels) - min(levels) <= max_span


def _partition_by_level_bands(
    node_ids: list[str],
    concept_map: dict[str, NovakConcept],
    max_span: int = 1,
) -> list[list[str]]:
    """Split node ids into deterministic level-compatible groups (max_span apart)."""
    if len(node_ids) <= 1:
        return [node_ids] if node_ids else []
    ordered = sorted(node_ids, key=lambda cid: (concept_map[cid].level, cid))
    bands: list[list[str]] = []
    current_band: list[str] = [ordered[0]]
    band_min_level = concept_map[ordered[0]].level
    for cid in ordered[1:]:
        level = concept_map[cid].level
        if level - band_min_level <= max_span:
            current_band.append(cid)
        else:
            bands.append(current_band)
            current_band = [cid]
            band_min_level = level
    bands.append(current_band)
    return bands


def _extract_biclique_groups(
    props: list[NovakProposition],
    concept_map: dict[str, NovakConcept],
) -> list[tuple[list[str], list[str], list[NovakProposition]]]:
    """
    Fold a same-phrase bucket into deterministic (sources, targets, props) groups.

    Strategy:
    1. Group per source -> target set, splitting distant target levels so one
       linking phrase never spans disjoint vertical strata.
    2. Merge sources that share the exact same target set (capturing both M:N
       bicliques and N:1 convergences) when their levels are compatible.
    """
    prop_lookup: dict[tuple[str, str], NovakProposition] = {}
    targets_by_source: dict[str, list[str]] = defaultdict(list)

    for prop in props:
        pair = (prop.from_concept, prop.to_concept)
        if pair in prop_lookup:
            continue
        prop_lookup[pair] = prop
        targets_by_source[prop.from_concept].append(prop.to_concept)

    sources_by_target_signature: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for src_id, raw_targets in targets_by_source.items():
        if _levels_compatible([concept_map[tid].level for tid in raw_targets]):
            target_bands = [sorted(raw_targets)]
        else:
            target_bands = _partition_by_level_bands(raw_targets, concept_map)
        for band in target_bands:
            signature = tuple(sorted(band))
            sources_by_target_signature[signature].append(src_id)

    groups: list[tuple[list[str], list[str], list[NovakProposition]]] = []
    for target_sig, raw_sources in sources_by_target_signature.items():
        source_bands = _partition_by_level_bands(raw_sources, concept_map)
        target_list = list(target_sig)
        for src_band in source_bands:
            member_props = [
                prop_lookup[(src_id, tgt_id)]
                for src_id in src_band
                for tgt_id in target_list
                if (src_id, tgt_id) in prop_lookup
            ]
            groups.append((src_band, target_list, member_props))

    return groups


def fold_to_bipartite(graph_ir: NovakGraphIR) -> BipartiteConceptMap:
    """
    Convert a NovakGraphIR into an IHMC CXL-isomorphic bipartite concept map.

    Shared linking phrases (1:N, N:1, and M:N) are folded into single
    BipartiteLinkingPhrase nodes with non-arrow incoming edges and arrowed
    outgoing edges.
    """
    concept_map = {concept.id: concept for concept in graph_ir.concepts}

    deduped_props: list[NovakProposition] = []
    seen_triples: set[tuple[str, str, str]] = set()
    for prop in graph_ir.propositions:
        if prop.from_concept not in concept_map or prop.to_concept not in concept_map:
            continue
        if prop.from_concept == prop.to_concept:
            continue
        phrase_key = _normalize_phrase(prop.linking_phrase)
        if not phrase_key:
            continue
        triple = (prop.from_concept, phrase_key, prop.to_concept)
        if triple in seen_triples:
            continue
        seen_triples.add(triple)
        deduped_props.append(prop)

    buckets: dict[tuple[str, LayoutHintKind], list[NovakProposition]] = defaultdict(list)
    bucket_order: list[tuple[str, LayoutHintKind]] = []
    for prop in deduped_props:
        key = (_normalize_phrase(prop.linking_phrase), prop.layout_hint)
        if key not in buckets:
            bucket_order.append(key)
        buckets[key].append(prop)

    linking_phrases: list[BipartiteLinkingPhrase] = []
    edges: list[BipartiteEdge] = []
    phrase_counter = 0

    for key in bucket_order:
        bucket_props = buckets[key]
        layout_hint = key[1]
        if layout_hint == "horizontal_chain":
            # Keep horizontal definition chains strictly 1:1 to preserve inline chaining.
            folded_groups = [
                ([prop.from_concept], [prop.to_concept], [prop])
                for prop in bucket_props
            ]
        else:
            folded_groups = _extract_biclique_groups(bucket_props, concept_map)

        for src_ids, tgt_ids, member_props in folded_groups:
            phrase_counter += 1
            phrase_id = f"lp-{phrase_counter}"
            display_label = member_props[0].linking_phrase
            prop_type: PropositionKind = (
                "dynamic"
                if any(prop.proposition_type == "dynamic" for prop in member_props)
                else "static"
            )
            is_cross = any(prop.is_cross_link for prop in member_props)

            linking_phrases.append(
                BipartiteLinkingPhrase(
                    id=phrase_id,
                    label=display_label,
                    proposition_type=prop_type,
                    is_cross_link=is_cross,
                    layout_hint=layout_hint,
                    source_ids=list(src_ids),
                    target_ids=list(tgt_ids),
                )
            )
            for src_id in src_ids:
                edges.append(
                    BipartiteEdge(
                        id=f"e-{src_id}-{phrase_id}",
                        source=src_id,
                        target=phrase_id,
                        has_arrow=False,
                        is_cross_link=is_cross,
                        layout_hint=layout_hint,
                    )
                )
            for tgt_id in tgt_ids:
                edges.append(
                    BipartiteEdge(
                        id=f"e-{phrase_id}-{tgt_id}",
                        source=phrase_id,
                        target=tgt_id,
                        has_arrow=True,
                        is_cross_link=is_cross,
                        layout_hint=layout_hint,
                    )
                )

    return BipartiteConceptMap(
        focus_question=graph_ir.focus_question,
        language=graph_ir.language,
        domain=graph_ir.domain,
        root_concept_id=graph_ir.resolved_root_id(),
        branch_order=list(graph_ir.branch_order),
        concepts=list(graph_ir.concepts),
        linking_phrases=linking_phrases,
        edges=edges,
        propositions=deduped_props,
        parking_lot=list(graph_ir.parking_lot),
    )


def export_to_cxl(
    bipartite_map: BipartiteConceptMap,
    layout: NovakLayoutResult | None = None,
) -> str:
    """Serialize a BipartiteConceptMap to IHMC CmapTools-compatible CXL XML."""
    cmap = ElementTree.Element(
        "cmap",
        attrib={
            "xmlns": "http://cmap.ihmc.us/xml/cmap/",
            "xmlns:dc": "http://purl.org/dc/elements/1.1/",
        },
    )
    res_meta = ElementTree.SubElement(cmap, "res-meta")
    title_el = ElementTree.SubElement(res_meta, "dc:title")
    title_el.text = bipartite_map.focus_question

    map_el = ElementTree.SubElement(cmap, "map")

    concept_list = ElementTree.SubElement(map_el, "concept-list")
    for concept in bipartite_map.concepts:
        ElementTree.SubElement(
            concept_list,
            "concept",
            attrib={"id": concept.id, "label": concept.label},
        )

    phrase_list = ElementTree.SubElement(map_el, "linking-phrase-list")
    for phrase in bipartite_map.linking_phrases:
        ElementTree.SubElement(
            phrase_list,
            "linking-phrase",
            attrib={"id": phrase.id, "label": phrase.label},
        )

    connection_list = ElementTree.SubElement(map_el, "connection-list")
    for edge in bipartite_map.edges:
        ElementTree.SubElement(
            connection_list,
            "connection",
            attrib={"id": edge.id, "from-id": edge.source, "to-id": edge.target},
        )

    if layout is not None and layout.nodes:
        concept_app_list = ElementTree.SubElement(map_el, "concept-appearance-list")
        for concept in bipartite_map.concepts:
            box = layout.nodes.get(concept.id)
            if box is None:
                continue
            ElementTree.SubElement(
                concept_app_list,
                "concept-appearance",
                attrib={
                    "id": concept.id,
                    "x": str(round(box.x + box.width / 2)),
                    "y": str(round(box.y + box.height / 2)),
                    "width": str(round(box.width)),
                    "height": str(round(box.height)),
                },
            )

        phrase_app_list = ElementTree.SubElement(map_el, "linking-phrase-appearance-list")
        for phrase in bipartite_map.linking_phrases:
            box = layout.nodes.get(phrase.id)
            if box is None:
                continue
            ElementTree.SubElement(
                phrase_app_list,
                "linking-phrase-appearance",
                attrib={
                    "id": phrase.id,
                    "x": str(round(box.x + box.width / 2)),
                    "y": str(round(box.y + box.height / 2)),
                    "width": str(round(box.width)),
                    "height": str(round(box.height)),
                },
            )

    ElementTree.indent(cmap, space="  ")
    xml_body = ElementTree.tostring(cmap, encoding="unicode")
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{xml_body}\n'
