"""
Unit tests for the isolated Novak hierarchical concept map deterministic engine (M2).

Covers Pydantic schemas, NetworkX/Vossen topology validation, IHMC CXL bipartite
folding (1:N, N:1, M:N), pure-Python Sugiyama layered layout (zero overlap,
horizontal chains, outer corridors), and MindGraph Canvas Persist Spec compatibility.
"""

from __future__ import annotations

from xml.etree import ElementTree

from agents.novak_concept_map import (
    FOCUS_NODE_ID,
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
    compile_novak_ir_to_mindgraph_spec,
    export_to_cxl,
    fold_to_bipartite,
    validate_novak_graph,
)
from services.diagram.semantic_spec_validation import (
    is_canvas_persist_spec,
    validate_semantic_spec,
)


def _build_seasons_ir() -> NovakGraphIR:
    """Build classic Novak & Canas 'Why Do We Have Seasons?' raw triple IR (zero coords)."""
    concepts = [
        NovakConcept(id="c1", label="四季", level=0, branch_group="root"),
        NovakConcept(id="c2", label="太阳光照量", level=1, branch_group="core"),
        NovakConcept(id="c3", label="季节性温度变化", level=1, branch_group="effect"),
        NovakConcept(id="c4", label="白昼长度", level=2, branch_group="day_length"),
        NovakConcept(id="c5", label="太阳地平高度", level=2, branch_group="sun_height"),
        NovakConcept(id="c6", label="夏季", level=3, branch_group="day_length", node_type="example"),
        NovakConcept(id="c7", label="冬季", level=3, branch_group="sun_height", node_type="example"),
        NovakConcept(id="c8", label="地轴 23.5° 倾角", level=3, branch_group="axial_tilt"),
        NovakConcept(id="c9", label="公转轨道位置", level=3, branch_group="orbit"),
        NovakConcept(id="c10", label="太阳", level=4, branch_group="axial_tilt"),
        NovakConcept(id="c11", label="日地距离微小变化", level=4, branch_group="orbit"),
        NovakConcept(id="c12", label="可忽略的影响", level=5, branch_group="orbit"),
    ]
    propositions = [
        NovakProposition(from_concept="c1", linking_phrase="决定于", to_concept="c2"),
        NovakProposition(
            from_concept="c2",
            linking_phrase="导致",
            to_concept="c3",
            layout_hint="horizontal_chain",
        ),
        NovakProposition(from_concept="c2", linking_phrase="决定于", to_concept="c4"),
        NovakProposition(from_concept="c2", linking_phrase="决定于", to_concept="c5"),
        NovakProposition(
            from_concept="c4",
            linking_phrase="更长于",
            to_concept="c6",
            proposition_type="static",
        ),
        NovakProposition(
            from_concept="c5",
            linking_phrase="更低在",
            to_concept="c7",
            proposition_type="static",
        ),
        NovakProposition(from_concept="c4", linking_phrase="共同决定于", to_concept="c8", is_cross_link=True),
        NovakProposition(from_concept="c4", linking_phrase="共同决定于", to_concept="c9", is_cross_link=True),
        NovakProposition(from_concept="c5", linking_phrase="共同决定于", to_concept="c8", is_cross_link=True),
        NovakProposition(from_concept="c5", linking_phrase="共同决定于", to_concept="c9", is_cross_link=True),
        NovakProposition(from_concept="c8", linking_phrase="在夏季指向", to_concept="c10"),
        NovakProposition(
            from_concept="c9",
            linking_phrase="使地轴指向或背离",
            to_concept="c10",
            is_cross_link=True,
        ),
        NovakProposition(
            from_concept="c9",
            linking_phrase="伴随",
            to_concept="c11",
            proposition_type="static",
        ),
        NovakProposition(from_concept="c11", linking_phrase="仅具有", to_concept="c12"),
        NovakProposition(
            from_concept="c12",
            linking_phrase="对……几乎无影响",
            to_concept="c3",
            is_cross_link=True,
        ),
    ]
    return NovakGraphIR(
        focus_question="为什么地球上会有四季变化？",
        language="zh",
        domain="Earth Science",
        root_concept_id="c1",
        concepts=concepts,
        propositions=propositions,
        parking_lot=["地球公转周期", "太阳直射点"],
    )


def _build_novak_figure1_ir() -> NovakGraphIR:
    """Build a 16-concept Figure 1 ('What is a Concept Map?') raw triple IR."""
    concepts = [
        NovakConcept(id="c0", label="Concept Maps", level=0, branch_group="root"),
        NovakConcept(id="c1", label="Organized Knowledge", level=1, branch_group="structure"),
        NovakConcept(id="c2", label="Focus Question", level=1, branch_group="context"),
        NovakConcept(id="c3", label="Effective Teaching", level=1, branch_group="learning"),
        NovakConcept(id="c4", label="Concepts", level=2, branch_group="structure"),
        NovakConcept(id="c5", label="Linking Words", level=2, branch_group="structure"),
        NovakConcept(id="c6", label="Propositions", level=2, branch_group="structure"),
        NovakConcept(id="c7", label="Context Dependent", level=2, branch_group="context"),
        NovakConcept(id="c8", label="Effective Learning", level=2, branch_group="learning"),
        NovakConcept(id="c9", label="Hierarchically Structured", level=3, branch_group="structure"),
        NovakConcept(id="c10", label="Cognitive Structure", level=3, branch_group="learning"),
        NovakConcept(id="c11", label="Crosslinks", level=3, branch_group="context"),
        NovakConcept(id="c12", label="Creativity", level=4, branch_group="learning"),
        NovakConcept(id="c13", label="Interrelationships", level=5, branch_group="context"),
        NovakConcept(id="c14", label="Personal", level=4, branch_group="context", node_type="example"),
        NovakConcept(id="c15", label="Social", level=4, branch_group="context", node_type="example"),
    ]
    propositions = [
        NovakProposition(from_concept="c0", linking_phrase="represent", to_concept="c1"),
        NovakProposition(from_concept="c0", linking_phrase="help to answer", to_concept="c2"),
        NovakProposition(from_concept="c0", linking_phrase="necessary for", to_concept="c3"),
        NovakProposition(from_concept="c1", linking_phrase="is comprised of", to_concept="c4"),
        NovakProposition(from_concept="c1", linking_phrase="is comprised of", to_concept="c6"),
        NovakProposition(
            from_concept="c4",
            linking_phrase="connected using",
            to_concept="c5",
            layout_hint="horizontal_chain",
        ),
        NovakProposition(
            from_concept="c5",
            linking_phrase="used to form",
            to_concept="c6",
            layout_hint="horizontal_chain",
        ),
        NovakProposition(from_concept="c4", linking_phrase="are", to_concept="c9", proposition_type="static"),
        NovakProposition(from_concept="c6", linking_phrase="are", to_concept="c9", proposition_type="static"),
        NovakProposition(from_concept="c2", linking_phrase="establishes", to_concept="c7"),
        NovakProposition(from_concept="c7", linking_phrase="includes", to_concept="c11", proposition_type="static"),
        NovakProposition(from_concept="c3", linking_phrase="promotes", to_concept="c8"),
        NovakProposition(from_concept="c8", linking_phrase="builds", to_concept="c10"),
        NovakProposition(from_concept="c10", linking_phrase="enables", to_concept="c12"),
        NovakProposition(
            from_concept="c12",
            linking_phrase="needed to see",
            to_concept="c13",
            is_cross_link=True,
        ),
        NovakProposition(from_concept="c11", linking_phrase="show", to_concept="c13"),
        NovakProposition(from_concept="c7", linking_phrase="e.g.", to_concept="c14", proposition_type="static"),
        NovakProposition(from_concept="c7", linking_phrase="e.g.", to_concept="c15", proposition_type="static"),
    ]
    return NovakGraphIR(
        focus_question="What is a concept map?",
        language="en",
        domain="Education",
        root_concept_id="c0",
        branch_order=["structure", "learning", "context"],
        concepts=concepts,
        propositions=propositions,
    )


def _boxes_overlap(box_a: tuple[float, float, float, float], box_b: tuple[float, float, float, float]) -> bool:
    """Return True when two axis-aligned rectangles overlap with positive area."""
    ax, ay, aw, ah = box_a
    bx, by, bw, bh = box_b
    return ax < bx + bw - 0.5 and ax + aw - 0.5 > bx and ay < by + bh - 0.5 and ay + ah - 0.5 > by


def test_validator_accepts_seasons_and_figure1_as_net_topology() -> None:
    """Valid Novak maps pass all hard checks and classify as Net with positive scores."""
    seasons_report = validate_novak_graph(_build_seasons_ir())
    assert seasons_report.is_valid is True
    assert seasons_report.metrics.topology_class == "Net"
    assert seasons_report.metrics.hierarchy_depth == 6
    assert seasons_report.metrics.cross_link_count >= 2
    assert seasons_report.score.total_score > 60

    fig1_report = validate_novak_graph(_build_novak_figure1_ir())
    assert fig1_report.is_valid is True
    assert fig1_report.metrics.topology_class == "Net"
    assert fig1_report.metrics.concept_count == 16
    assert fig1_report.score.cross_link_score >= 10


def test_validator_rejects_spoke_and_chain_and_banned_phrases() -> None:
    """Validator catches Spoke, Chain, disconnected nodes, cycles, and banned predicates."""
    spoke_ir = NovakGraphIR(
        focus_question="什么是太阳系？",
        concepts=[
            NovakConcept(id="r", label="太阳系", level=0, branch_group="root"),
            *[
                NovakConcept(id=f"p{idx}", label=f"行星{idx}", level=1, branch_group=f"b{idx}")
                for idx in range(1, 8)
            ],
        ],
        propositions=[
            NovakProposition(from_concept="r", linking_phrase="包含", to_concept=f"p{idx}")
            for idx in range(1, 8)
        ],
    )
    spoke_report = validate_novak_graph(spoke_ir)
    assert spoke_report.is_valid is False
    assert spoke_report.metrics.topology_class == "Spoke"
    assert any(issue.code == "SPOKE_DEGENERATION" for issue in spoke_report.issues)

    chain_ir = NovakGraphIR(
        focus_question="水如何循环？",
        concepts=[
            NovakConcept(id=f"n{idx}", label=f"阶段{idx}", level=idx, branch_group="main")
            for idx in range(6)
        ],
        propositions=[
            NovakProposition(from_concept=f"n{idx}", linking_phrase="进入", to_concept=f"n{idx + 1}")
            for idx in range(5)
        ],
    )
    chain_report = validate_novak_graph(chain_ir)
    assert chain_report.is_valid is False
    assert chain_report.metrics.topology_class == "Chain"
    assert any(issue.code == "CHAIN_DEGENERATION" for issue in chain_report.issues)

    bad_ir = _build_seasons_ir()
    bad_ir.concepts.append(NovakConcept(id="orphan", label="这是一个完整的句子。", level=2, branch_group="x"))
    bad_ir.propositions.append(NovakProposition(from_concept="c2", linking_phrase="有关", to_concept="c1"))
    bad_ir.propositions.append(NovakProposition(from_concept="c4", linking_phrase="回指", to_concept="c2"))
    bad_report = validate_novak_graph(bad_ir)
    codes = {issue.code for issue in bad_report.issues}
    assert bad_report.is_valid is False
    assert "DISCONNECTED_GRAPH" in codes
    assert "BANNED_LINKING_PHRASE" in codes
    assert "CONCEPT_CONTAINS_SENTENCE_PUNCT" in codes
    assert "BACKBONE_LEVEL_REVERSAL" in codes
    assert "BACKBONE_CYCLE" in codes
    assert "DISCONNECTED_GRAPH" in bad_report.format_feedback_for_llm()


def test_bipartite_folder_merges_1_to_n_and_n_to_1_and_m_to_n_and_exports_cxl() -> None:
    """Folding merges 1:N, N:1, and M:N shared linking phrases and emits valid CXL XML."""
    seasons_bi = fold_to_bipartite(_build_seasons_ir())

    # 1:N fan-out: c2 --决定于--> {c4, c5}
    fan_out = [
        phrase
        for phrase in seasons_bi.linking_phrases
        if phrase.source_ids == ["c2"] and set(phrase.target_ids) == {"c4", "c5"}
    ]
    assert len(fan_out) == 1
    assert fan_out[0].label == "决定于"

    # M:N biclique: {c4, c5} --共同决定于--> {c8, c9} collapses 4 triples into 1 phrase
    biclique = [
        phrase
        for phrase in seasons_bi.linking_phrases
        if set(phrase.source_ids) == {"c4", "c5"} and set(phrase.target_ids) == {"c8", "c9"}
    ]
    assert len(biclique) == 1
    assert biclique[0].label == "共同决定于"

    # N:1 convergence on Figure 1: {c4, c6} --are--> {c9}
    fig1_bi = fold_to_bipartite(_build_novak_figure1_ir())
    converge = [
        phrase
        for phrase in fig1_bi.linking_phrases
        if set(phrase.source_ids) == {"c4", "c6"} and phrase.target_ids == ["c9"]
    ]
    assert len(converge) == 1
    assert converge[0].label == "are"

    cxl_xml = export_to_cxl(seasons_bi)
    root_el = ElementTree.fromstring(cxl_xml)
    assert root_el.tag.endswith("cmap")
    assert "决定于" in cxl_xml
    assert "共同决定于" in cxl_xml


def test_layout_and_mindgraph_adapter_produce_zero_overlap_valid_canvas_spec() -> None:
    """Full compile produces non-overlapping layout, outer corridors, and valid MindGraph spec."""
    for builder in (_build_seasons_ir, _build_novak_figure1_ir):
        compiled = compile_novak_ir_to_mindgraph_spec(builder())
        assert compiled.validation.is_valid is True

        # Check zero pairwise overlaps among all laid-out nodes.
        box_list = list(compiled.layout.nodes.values())
        for idx, box_a in enumerate(box_list):
            for box_b in box_list[idx + 1 :]:
                assert not _boxes_overlap(
                    (box_a.x, box_a.y, box_a.width, box_a.height),
                    (box_b.x, box_b.y, box_b.width, box_b.height),
                ), f"Overlap between {box_a.node_id} and {box_b.node_id}"

        # Strict top-down Y monotonicity across concept hierarchy levels.
        concept_y_by_level: dict[int, list[float]] = {}
        for concept in compiled.bipartite.concepts:
            box = compiled.layout.nodes[concept.id]
            concept_y_by_level.setdefault(concept.level, []).append(box.y)
        sorted_levels = sorted(concept_y_by_level.keys())
        for idx in range(len(sorted_levels) - 1):
            upper_max = max(concept_y_by_level[sorted_levels[idx]])
            lower_min = min(concept_y_by_level[sorted_levels[idx + 1]])
            assert upper_max < lower_min

        # Verify MindGraph backend spec validator accepts the compiled Canvas Persist Spec.
        spec = compiled.canvas_spec
        assert is_canvas_persist_spec(spec) is True
        ok, issues, normalized_type = validate_semantic_spec("concept_map", spec)
        assert ok is True
        assert not issues
        assert normalized_type == "concept_map"

        # Verify unified visual style: platform default palette (#3B5BDB topic, #4A72D4 borders/edges, #e9eefa fill).
        assert spec["_mindmap_theme"] == "rainbow"
        focus_node = next((node for node in spec["nodes"] if node["id"] == FOCUS_NODE_ID), None)
        assert focus_node is not None
        assert focus_node["style"]["backgroundColor"] == "#3B5BDB"
        assert focus_node["style"]["textColor"] == "#ffffff"
        for node in spec["nodes"]:
            if node["type"] == "branch":
                assert node["style"]["backgroundColor"] == "#e9eefa"
                assert node["style"]["borderColor"] == "#4A72D4"
                assert node["style"]["textColor"] == "#2a3d66"
                assert node["style"]["borderWidth"] >= 2
                assert node["style"]["nodeShape"] == "rounded"
                assert node["style"]["borderRadius"] == 10
        for conn in spec["connections"]:
            assert conn["style"]["strokeColor"] == "#4A72D4"
            assert "strokeDasharray" not in conn["style"]
            assert "curveOffset" not in conn
            assert conn["handlesLocked"] is False
            assert conn["arrowheadLocked"] is True

    # Specifically verify Seasons upward cross-link (c12 -> c3) routes into an outer corridor.
    seasons_compiled = compile_novak_ir_to_mindgraph_spec(_build_seasons_ir())
    upward_phrases = [
        phrase
        for phrase in seasons_compiled.bipartite.linking_phrases
        if phrase.source_ids == ["c12"] and phrase.target_ids == ["c3"]
    ]
    assert len(upward_phrases) == 1
    upward_box = seasons_compiled.layout.nodes[upward_phrases[0].id]
    assert upward_box.corridor in ("left", "right")

    # Specifically verify Figure 1 horizontal definition chain (c4 -> c5 -> c6) shares same Y row.
    fig1_compiled = compile_novak_ir_to_mindgraph_spec(_build_novak_figure1_ir())
    c4_box = fig1_compiled.layout.nodes["c4"]
    c5_box = fig1_compiled.layout.nodes["c5"]
    c6_box = fig1_compiled.layout.nodes["c6"]
    assert abs(c4_box.y - c5_box.y) < 5.0
    assert abs(c5_box.y - c6_box.y) < 5.0
    assert c4_box.x < c5_box.x < c6_box.x


def test_long_cjk_labels_and_one_level_upward_cross_links_stay_inline_without_overlap() -> None:
    """Long Chinese labels stay single-line width and 1-level upward links place inline."""
    concepts = [
        NovakConcept(id="c1", label="光合能量转化", level=0, branch_group="root"),
        NovakConcept(id="c2", label="碳固定与化学能储存", level=1, branch_group="carbon"),
        NovakConcept(id="c3", label="电子传递与能量载体生成", level=1, branch_group="electron"),
        NovakConcept(id="c4", label="光能捕获与激发", level=1, branch_group="light"),
        NovakConcept(id="c5", label="调控与能量转化效率", level=1, branch_group="control"),
        NovakConcept(id="c6", label="卡尔文循环", level=2, branch_group="carbon"),
        NovakConcept(id="c7", label="类囊体膜电子传递链", level=2, branch_group="electron"),
        NovakConcept(id="c8", label="环境因素限制", level=2, branch_group="control"),
    ]
    propositions = [
        NovakProposition(from_concept="c1", linking_phrase="实现于", to_concept="c2"),
        NovakProposition(from_concept="c1", linking_phrase="经由", to_concept="c3"),
        NovakProposition(from_concept="c1", linking_phrase="始于", to_concept="c4"),
        NovakProposition(from_concept="c1", linking_phrase="受控于", to_concept="c5"),
        NovakProposition(from_concept="c2", linking_phrase="通过", to_concept="c6"),
        NovakProposition(from_concept="c3", linking_phrase="经由", to_concept="c7"),
        NovakProposition(from_concept="c5", linking_phrase="受限于", to_concept="c8"),
        NovakProposition(
            from_concept="c8",
            linking_phrase="限制光能捕获效率",
            to_concept="c4",
            is_cross_link=True,
        ),
    ]
    compiled = compile_novak_ir_to_mindgraph_spec(
        NovakGraphIR(
            focus_question="光合作用如何将光能转化为化学能？",
            language="zh",
            root_concept_id="c1",
            concepts=concepts,
            propositions=propositions,
        )
    )
    assert compiled.validation.is_valid is True

    # All Level-1 concepts stay single-line height, never overlap, and exhibit gentle organic Y stagger.
    lvl1_boxes = [compiled.layout.nodes[cid] for cid in ("c2", "c3", "c4", "c5")]
    lvl1_ys = [box.y for box in lvl1_boxes]
    assert max(lvl1_ys) - min(lvl1_ys) >= 18.0
    assert max(lvl1_ys) - min(lvl1_ys) <= 55.0
    for box in lvl1_boxes:
        assert box.height < 42.0
    for idx, box_a in enumerate(lvl1_boxes):
        for box_b in lvl1_boxes[idx + 1 :]:
            assert not _boxes_overlap(
                (box_a.x, box_a.y, box_a.width, box_a.height),
                (box_b.x, box_b.y, box_b.width, box_b.height),
            )

    # Every cross-level 1:1 linking phrase sits centered between visible borders (balanced stems, no tiny stubs).
    for phrase in compiled.bipartite.linking_phrases:
        if len(phrase.source_ids) != 1 or len(phrase.target_ids) != 1:
            continue
        p_box = compiled.layout.nodes[phrase.id]
        s_box = compiled.layout.nodes[phrase.source_ids[0]]
        t_box = compiled.layout.nodes[phrase.target_ids[0]]
        if abs((t_box.y + t_box.height / 2.0) - (s_box.y + s_box.height / 2.0)) <= 40.0:
            continue
        from agents.novak_concept_map.layout_engine import _visible_segment_lengths_for_phrase

        seg1, seg2 = _visible_segment_lengths_for_phrase(p_box, s_box, t_box)
        assert min(seg1, seg2) >= 20.0, f"Cramped stub on {phrase.id} ('{phrase.label}'): {seg1:.1f} vs {seg2:.1f}"
        assert max(seg1, seg2) / max(1.0, min(seg1, seg2)) <= 2.2, (
            f"Lopsided segments on {phrase.id} ('{phrase.label}'): {seg1:.1f} vs {seg2:.1f}"
        )

    # 1-level upward cross-link (L2 -> L1) places cleanly inline ('main'), not far corridor.
    upward_lp = next(
        phrase
        for phrase in compiled.bipartite.linking_phrases
        if phrase.source_ids == ["c8"] and phrase.target_ids == ["c4"]
    )
    assert compiled.layout.nodes[upward_lp.id].corridor == "main"


def test_same_level_cross_link_phrases_stay_between_their_two_connected_nodes() -> None:
    """Same-level cross-link phrases sit right below the midpoint of their connected nodes."""
    concepts = [
        NovakConcept(id="c1", label="细胞能量代谢", level=0, branch_group="root"),
        NovakConcept(id="c2", label="能量与物质循环", level=1, branch_group="cycle"),
        NovakConcept(id="c3", label="细胞器与结构基础", level=1, branch_group="organelle"),
        NovakConcept(id="c4", label="光合作用", level=2, branch_group="cycle"),
        NovakConcept(id="c5", label="细胞呼吸", level=2, branch_group="cycle"),
        NovakConcept(id="c6", label="ATP与还原力", level=2, branch_group="cycle"),
        NovakConcept(id="c7", label="叶绿体", level=2, branch_group="organelle"),
        NovakConcept(id="c8", label="线粒体", level=2, branch_group="organelle"),
        NovakConcept(id="c9", label="膜系统与区室化", level=3, branch_group="organelle"),
    ]
    propositions = [
        NovakProposition(from_concept="c1", linking_phrase="驱动", to_concept="c2"),
        NovakProposition(from_concept="c1", linking_phrase="依赖于", to_concept="c3"),
        NovakProposition(from_concept="c2", linking_phrase="涵盖", to_concept="c4"),
        NovakProposition(from_concept="c2", linking_phrase="涵盖", to_concept="c5"),
        NovakProposition(from_concept="c2", linking_phrase="生成", to_concept="c6"),
        NovakProposition(from_concept="c3", linking_phrase="依托", to_concept="c7"),
        NovakProposition(from_concept="c3", linking_phrase="依托", to_concept="c8"),
        NovakProposition(from_concept="c7", linking_phrase="依赖", to_concept="c9"),
        NovakProposition(from_concept="c8", linking_phrase="依赖", to_concept="c9"),
        NovakProposition(
            from_concept="c5",
            linking_phrase="通过释放CO2供给",
            to_concept="c4",
            is_cross_link=True,
        ),
        NovakProposition(
            from_concept="c6",
            linking_phrase="供给能量与还原力给",
            to_concept="c7",
            is_cross_link=True,
        ),
    ]
    compiled = compile_novak_ir_to_mindgraph_spec(
        NovakGraphIR(
            focus_question="细胞呼吸与光合作用有什么联系？",
            language="zh",
            root_concept_id="c1",
            concepts=concepts,
            propositions=propositions,
        )
    )
    assert compiled.validation.is_valid is True

    for src_id, tgt_id in (("c5", "c4"), ("c6", "c7")):
        phrase = next(
            lp
            for lp in compiled.bipartite.linking_phrases
            if lp.source_ids == [src_id] and lp.target_ids == [tgt_id]
        )
        lp_box = compiled.layout.nodes[phrase.id]
        src_box = compiled.layout.nodes[src_id]
        tgt_box = compiled.layout.nodes[tgt_id]
        assert lp_box.corridor == "main"
        min_x = min(src_box.x, tgt_box.x) - 40.0
        max_x = max(src_box.x + src_box.width, tgt_box.x + tgt_box.width) + 40.0
        lp_cx = lp_box.x + lp_box.width / 2.0
        assert min_x <= lp_cx <= max_x
        assert lp_box.y > max(src_box.y, tgt_box.y)

        # V-dip same-level phrase attaches edges to its LEFT and RIGHT sides (Novak Figure 1 style).
        in_edge = next(e for e in compiled.bipartite.edges if e.source == src_id and e.target == phrase.id)
        out_edge = next(e for e in compiled.bipartite.edges if e.source == phrase.id and e.target == tgt_id)
        in_route = compiled.layout.edges[in_edge.id]
        out_route = compiled.layout.edges[out_edge.id]
        assert {in_route.target_side, out_route.source_side} == {"left", "right"}
        assert in_route.source_side == "bottom"
        assert out_route.target_side == "bottom"


def test_morphology_guards_catch_unreachable_subtrees_empty_branches_overwide_rows_and_cap_crosslinks() -> None:
    """Validator catches detached subtrees (#49), empty L1 stubs (#37), pancake rows (#48), and caps XL score."""
    # Detached floating subtree (undirected-connected at bottom, NOT directed-reachable from root)
    detached_ir = NovakGraphIR(
        focus_question="制度如何保障民主？",
        root_concept_id="c1",
        concepts=[
            NovakConcept(id="c1", label="全过程人民民主", level=0, branch_group="root"),
            NovakConcept(id="c2", label="人民代表大会制度", level=1, branch_group="b1"),
            NovakConcept(id="c3", label="政党制度", level=1, branch_group="b2"),
            NovakConcept(id="c4", label="空壳分支", level=1, branch_group="b3"),
            NovakConcept(id="c5", label="立法职能", level=2, branch_group="b1"),
            NovakConcept(id="c6", label="协商民主", level=2, branch_group="b2"),
            NovakConcept(id="c7", label="代表联系", level=2, branch_group="b1"),
            NovakConcept(id="c8", label="监督职能", level=2, branch_group="b1"),
            NovakConcept(id="c9", label="选举机制", level=2, branch_group="b1"),
            NovakConcept(id="c10", label="民主集中", level=2, branch_group="b1"),
            NovakConcept(id="c11", label="宪法保障", level=2, branch_group="b1"),
            NovakConcept(id="c12", label="基层参与", level=2, branch_group="b1"),
            NovakConcept(id="c13", label="人民当家作主", level=2, branch_group="b1"),
        ],
        propositions=[
            NovakProposition(from_concept="c1", linking_phrase="依托", to_concept="c2"),
            NovakProposition(from_concept="c1", linking_phrase="依托", to_concept="c4"),
            *[
                NovakProposition(from_concept="c2", linking_phrase="涵盖", to_concept=f"c{i}")
                for i in (5, 7, 8, 9, 10, 11, 12, 13)
            ],
            NovakProposition(from_concept="c3", linking_phrase="运行", to_concept="c6"),
            NovakProposition(from_concept="c6", linking_phrase="促进", to_concept="c5", is_cross_link=True),
        ],
    )
    report = validate_novak_graph(detached_ir)
    codes = {iss.code for iss in report.issues}
    assert report.is_valid is False
    assert "UNREACHABLE_FROM_ROOT" in codes
    assert "EMPTY_TOP_BRANCH" in codes
    assert "OVERWIDE_ROW" in codes
    assert "BRANCH_IMBALANCE" in codes

    # Cross-link score caps at 40 even when 6 cross-links are injected.
    seasons_xl = _build_seasons_ir()
    for src, tgt in (("c6", "c10"), ("c7", "c11"), ("c6", "c12"), ("c7", "c10")):
        seasons_xl.propositions.append(
            NovakProposition(from_concept=src, linking_phrase="关联影响", to_concept=tgt, is_cross_link=True)
        )
    xl_report = validate_novak_graph(seasons_xl)
    assert xl_report.metrics.cross_link_count >= 5
    assert xl_report.score.cross_link_score == 40
    assert any(iss.code == "TOO_MANY_CROSS_LINKS" for iss in xl_report.issues)


def test_bipartite_folder_tightens_skip_levels_and_never_merges_mixed_direction_phrases() -> None:
    """Folder pulls artificial L1->L4 jumps to L2 and never folds downward edges with same-level links."""
    ir = NovakGraphIR(
        focus_question="内外力作用如何塑造地表形态？",
        root_concept_id="c1",
        concepts=[
            NovakConcept(id="c1", label="地表形态", level=0, branch_group="root"),
            NovakConcept(id="c2", label="内力作用", level=1, branch_group="endo"),
            NovakConcept(id="c3", label="外力作用", level=1, branch_group="exo"),
            NovakConcept(id="c4", label="板块运动", level=2, branch_group="endo"),
            NovakConcept(id="c5", label="侵蚀作用", level=2, branch_group="exo"),
            NovakConcept(id="c6", label="造山过程", level=3, branch_group="endo"),
            NovakConcept(id="c7", label="岩浆活动", level=3, branch_group="endo"),
            NovakConcept(id="c8", label="河流阶地", level=4, branch_group="exo", node_type="example"),
        ],
        propositions=[
            NovakProposition(from_concept="c1", linking_phrase="决定于", to_concept="c2"),
            NovakProposition(from_concept="c1", linking_phrase="决定于", to_concept="c3"),
            NovakProposition(from_concept="c2", linking_phrase="表现为", to_concept="c4"),
            NovakProposition(from_concept="c3", linking_phrase="表现为", to_concept="c5"),
            NovakProposition(from_concept="c4", linking_phrase="驱动", to_concept="c6"),
            NovakProposition(from_concept="c4", linking_phrase="驱动", to_concept="c7"),
            NovakProposition(from_concept="c4", linking_phrase="驱动", to_concept="c5", is_cross_link=True),
            NovakProposition(from_concept="c3", linking_phrase="例如", to_concept="c8"),
        ],
    )
    compiled = compile_novak_ir_to_mindgraph_spec(ir)
    cmap = {c.id: c for c in compiled.bipartite.concepts}
    # Artificial L1 -> L4 example jump tightens cleanly to L2.
    assert cmap["c8"].level == 2
    # Downward `c4 -> {c6, c7}` and same-level cross-link `c4 -> c5` stay separate phrases!
    drive_phrases = [p for p in compiled.bipartite.linking_phrases if p.label == "驱动"]
    assert len(drive_phrases) == 2
    for dp in drive_phrases:
        assert compiled.layout.nodes[dp.id].corridor == "main"


def test_content_guards_catch_placeholder_examples_missing_examples_core_terms_and_k12_jargon() -> None:
    """Validator catches placeholder examples, zero examples, missing core terms, and K-12 jargon."""
    # 1. Placeholder examples (both node_type='example' and target of '例如'), plus missing core terms & primary jargon.
    bad_k12_ir = NovakGraphIR(
        focus_question="记叙文六要素如何构成完整故事？",
        language="zh",
        domain="语文",
        target_grade="primary",
        must_include_concepts=["时间", "地点", "人物", "起因", "经过", "结果"],
        root_concept_id="c1",
        concepts=[
            NovakConcept(id="c1", label="记叙文六要素", level=0, branch_group="root"),
            NovakConcept(id="c2", label="叙事框架体系", level=1, branch_group="b1"),
            NovakConcept(id="c3", label="情节推进机制", level=1, branch_group="b2"),
            NovakConcept(id="c4", label="时间", level=2, branch_group="b1"),
            NovakConcept(id="c5", label="地点", level=2, branch_group="b1"),
            NovakConcept(id="c6", label="人物", level=2, branch_group="b1"),
            NovakConcept(id="c7", label="具体事件意象", level=3, branch_group="b2", node_type="example"),
            NovakConcept(id="c8", label="典型例句对比", level=3, branch_group="b2", node_type="concept"),
        ],
        propositions=[
            NovakProposition(from_concept="c1", linking_phrase="依托", to_concept="c2"),
            NovakProposition(from_concept="c1", linking_phrase="展开为", to_concept="c3"),
            NovakProposition(from_concept="c2", linking_phrase="包括", to_concept="c4"),
            NovakProposition(from_concept="c2", linking_phrase="包括", to_concept="c5"),
            NovakProposition(from_concept="c2", linking_phrase="塑造", to_concept="c6"),
            NovakProposition(from_concept="c3", linking_phrase="例如", to_concept="c7"),
            NovakProposition(from_concept="c3", linking_phrase="例如", to_concept="c8"),
            NovakProposition(from_concept="c6", linking_phrase="推动", to_concept="c3", is_cross_link=True),
        ],
    )
    report = validate_novak_graph(bad_k12_ir)
    codes = {iss.code for iss in report.issues}
    assert report.is_valid is False
    assert "PLACEHOLDER_EXAMPLE" in codes
    placeholder_issue = next(iss for iss in report.issues if iss.code == "PLACEHOLDER_EXAMPLE")
    assert set(placeholder_issue.target_ids) == {"c7", "c8"}
    assert "MISSING_FOCUS_KEY_CONCEPT" in codes
    missing_issue = next(iss for iss in report.issues if iss.code == "MISSING_FOCUS_KEY_CONCEPT")
    assert "起因" in missing_issue.message and "经过" in missing_issue.message and "结果" in missing_issue.message
    assert "EXCESSIVE_ABSTRACT_JARGON" in codes

    # 2. Focus-question exemption + '具体问题具体分析' non-false-positive + general grade never trips K-12 jargon.
    exempt_ir = _build_seasons_ir().model_copy(
        update={
            "focus_question": "为什么四季体系会周期性变化？",
            "target_grade": "primary",
            "must_include_concepts": ["四季", "白昼长度", "地轴23.5°倾角"],
            "concepts": [
                c.model_copy(update={"label": "四季体系"}) if c.id == "c1" else c
                for c in _build_seasons_ir().concepts
            ],
        }
    )
    exempt_report = validate_novak_graph(exempt_ir)
    exempt_codes = {iss.code for iss in exempt_report.issues}
    assert exempt_report.is_valid is True
    assert "EXCESSIVE_ABSTRACT_JARGON" not in exempt_codes
    assert "MISSING_FOCUS_KEY_CONCEPT" not in exempt_codes
    assert "PLACEHOLDER_EXAMPLE" not in exempt_codes

    # 3. Full-sized map (>=12 concepts) with 0 examples triggers MISSING_EXAMPLES warning,
    #    and meta-diagram/formula names ('光合作用总反应式', '季节移动示意图') are rejected as placeholders.
    no_example_concepts = [
        c.model_copy(update={"node_type": "concept"}) for c in _build_seasons_ir().concepts
    ]
    no_example_ir = _build_seasons_ir().model_copy(update={"concepts": no_example_concepts})
    no_example_report = validate_novak_graph(no_example_ir)
    assert any(iss.code == "MISSING_EXAMPLES" for iss in no_example_report.issues)

    meta_diagram_concepts = [
        c.model_copy(update={"label": "季节移动示意图"}) if c.id == "c6" else (
            c.model_copy(update={"label": "光合作用总反应式"}) if c.id == "c7" else c
        )
        for c in _build_seasons_ir().concepts
    ]
    meta_diagram_report = validate_novak_graph(
        _build_seasons_ir().model_copy(update={"concepts": meta_diagram_concepts})
    )
    assert meta_diagram_report.is_valid is False
    meta_issue = next(iss for iss in meta_diagram_report.issues if iss.code == "PLACEHOLDER_EXAMPLE")
    assert set(meta_issue.target_ids) == {"c6", "c7"}

