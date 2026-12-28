"""Unit tests for the Neuro-Symbolic Novak Concept Map Assessor (Phase 1)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from agents.novak_concept_map.assessor import (
    compute_symbolic_assessment,
    extract_concept_map_for_assessment,
    run_concept_map_assessment,
)
from agents.novak_concept_map.pipeline import LLMStageRequest


def _make_bipartite_seasons_spec() -> dict[str, Any]:
    """AI-generated bipartite Novak concept map with 1:N fan-out and a cross-link."""
    return {
        "type": "concept_map",
        "topic": "为什么地球上会有四季变化？",
        "focus_question": "为什么地球上会有四季变化？",
        "nodes": [
            {
                "id": "focus-question",
                "type": "topic",
                "text": "焦点问题：为什么地球上会有四季变化？",
                "position": {"x": 420, "y": 20},
                "data": {"novakRole": "focus_question"},
            },
            {
                "id": "c_root",
                "type": "branch",
                "text": "四季变化",
                "position": {"x": 420, "y": 120},
                "data": {"novakRole": "root", "level": 0, "branchGroup": "root"},
            },
            {
                "id": "p_1",
                "type": "linking_phrase",
                "text": "根本原因在于",
                "position": {"x": 240, "y": 210},
                "data": {"novakRole": "linking_phrase"},
            },
            {
                "id": "p_2",
                "type": "linking_phrase",
                "text": "直接取决于",
                "position": {"x": 600, "y": 210},
                "data": {"novakRole": "linking_phrase"},
            },
            {
                "id": "c_tilt",
                "type": "branch",
                "text": "地轴倾斜",
                "position": {"x": 200, "y": 300},
                "data": {"novakRole": "concept", "level": 1, "branchGroup": "b1"},
            },
            {
                "id": "c_orbit",
                "type": "branch",
                "text": "地球公转",
                "position": {"x": 340, "y": 300},
                "data": {"novakRole": "concept", "level": 1, "branchGroup": "b1"},
            },
            {
                "id": "c_solar",
                "type": "branch",
                "text": "太阳辐射量",
                "position": {"x": 600, "y": 300},
                "data": {"novakRole": "concept", "level": 1, "branchGroup": "b2"},
            },
            {
                "id": "p_3",
                "type": "linking_phrase",
                "text": "引起",
                "position": {"x": 270, "y": 390},
                "data": {"novakRole": "linking_phrase"},
            },
            {
                "id": "c_angle",
                "type": "branch",
                "text": "正午太阳高度变化",
                "position": {"x": 270, "y": 480},
                "data": {"novakRole": "concept", "level": 2, "branchGroup": "b1"},
            },
            {
                "id": "p_cross",
                "type": "linking_phrase",
                "text": "决定",
                "position": {"x": 450, "y": 420},
                "data": {"novakRole": "linking_phrase", "isCrossLink": True},
            },
            {
                "id": "p_4",
                "type": "linking_phrase",
                "text": "导致",
                "position": {"x": 600, "y": 390},
                "data": {"novakRole": "linking_phrase"},
            },
            {
                "id": "c_temp",
                "type": "branch",
                "text": "季节性温度变化",
                "position": {"x": 600, "y": 480},
                "data": {"novakRole": "concept", "level": 2, "branchGroup": "b2"},
            },
        ],
        "connections": [
            {"id": "e_root_p1", "source": "c_root", "target": "p_1"},
            {"id": "e_p1_tilt", "source": "p_1", "target": "c_tilt"},
            {"id": "e_p1_orbit", "source": "p_1", "target": "c_orbit"},
            {"id": "e_root_p2", "source": "c_root", "target": "p_2"},
            {"id": "e_p2_solar", "source": "p_2", "target": "c_solar"},
            {"id": "e_tilt_p3", "source": "c_tilt", "target": "p_3"},
            {"id": "e_p3_angle", "source": "p_3", "target": "c_angle"},
            {"id": "e_angle_pc", "source": "c_angle", "target": "p_cross"},
            {"id": "e_pc_solar", "source": "p_cross", "target": "c_solar"},
            {"id": "e_solar_p4", "source": "c_solar", "target": "p_4"},
            {"id": "e_p4_temp", "source": "p_4", "target": "c_temp"},
        ],
    }


def _make_handdrawn_spec() -> dict[str, Any]:
    """Pure freehand concept map without novakRole/level/branchGroup metadata."""
    return {
        "type": "concept_map",
        "nodes": [
            {
                "id": "topic_focus",
                "type": "topic",
                "text": "焦点问题：光合作用如何将光能转化为化学能？",
                "position": {"x": 300, "y": 30},
                "data": {},
            },
            {
                "id": "n1",
                "type": "branch",
                "text": "光合作用",
                "position": {"x": 300, "y": 140},
                "data": {},
            },
            {
                "id": "n2",
                "type": "branch",
                "text": "光反应",
                "position": {"x": 160, "y": 280},
                "data": {},
            },
            {
                "id": "n3",
                "type": "branch",
                "text": "暗反应",
                "position": {"x": 440, "y": 280},
                "data": {},
            },
            {
                "id": "n_orphan",
                "type": "branch",
                "text": "叶绿体",
                "position": {"x": 660, "y": 280},
                "data": {},
            },
        ],
        "connections": [
            # Direct edge WITH label (legacy/hand-drawn style)
            {"id": "e1", "source": "n1", "target": "n2", "label": "包含"},
            # Direct edge WITHOUT label (Ctrl-drag unlabeled edge)
            {"id": "e2", "source": "n1", "target": "n3", "label": ""},
        ],
    }


def test_extract_bipartite_spec_preserves_fanout_crosslink_and_ids() -> None:
    extracted = extract_concept_map_for_assessment(_make_bipartite_seasons_spec())
    assert extracted.focus_question == "为什么地球上会有四季变化？"
    assert extracted.root_node_id == "c_root"
    assert len(extracted.concepts) == 6
    # p_1 fans out to c_tilt & c_orbit (2 props) + p_2 (1) + p_3 (1) + p_cross (1) + p_4 (1) = 6
    assert len(extracted.propositions) == 6
    cross_props = [p for p in extracted.propositions if p.is_cross_link]
    assert len(cross_props) == 1
    assert cross_props[0].source_node_id == "c_angle"
    assert cross_props[0].phrase_node_id == "p_cross"
    assert cross_props[0].target_node_id == "c_solar"
    assert set(cross_props[0].edge_ids) == {"e_angle_pc", "e_pc_solar"}


def test_extract_handdrawn_spec_infers_root_orphan_and_unlabeled_edges() -> None:
    extracted = extract_concept_map_for_assessment(_make_handdrawn_spec())
    assert extracted.focus_question == "光合作用如何将光能转化为化学能？"
    assert extracted.root_node_id == "n1"
    assert len(extracted.concepts) == 4
    assert len(extracted.propositions) == 2

    symbolic = compute_symbolic_assessment(extracted)
    assert symbolic.isolated_node_ids == ["n_orphan"]
    assert len(symbolic.unlabeled_prop_indices) == 1
    assert symbolic.topology_class in ("Spoke", "Fragmented")
    # Structural findings should surface both the isolated node and the missing linking phrase.
    finding_anchors = {f["anchor_node_id"] for f in symbolic.structural_findings}
    assert "n_orphan" in finding_anchors
    assert "n3" in finding_anchors


def test_symbolic_assessment_distinguishes_network_from_spoke() -> None:
    net_extracted = extract_concept_map_for_assessment(_make_bipartite_seasons_spec())
    net_sym = compute_symbolic_assessment(net_extracted)
    assert net_sym.topology_class == "Net"
    assert net_sym.cross_link_count == 1
    assert net_sym.hierarchy_depth >= 2
    assert net_sym.canas_topological_level >= 4

    # Star-shaped spoke map: root -> 5 children with depth 1 and 0 cross-links
    spoke_spec = {
        "type": "concept_map",
        "focus_question": "什么是水？",
        "nodes": [
            {"id": "r", "type": "branch", "text": "水", "position": {"x": 300, "y": 100}},
            *[
                {"id": f"c{i}", "type": "branch", "text": f"特性{i}", "position": {"x": 100 * i, "y": 260}}
                for i in range(1, 6)
            ],
        ],
        "connections": [
            {"id": f"e{i}", "source": "r", "target": f"c{i}", "label": "具有"}
            for i in range(1, 6)
        ],
    }
    spoke_sym = compute_symbolic_assessment(extract_concept_map_for_assessment(spoke_spec))
    assert spoke_sym.topology_class == "Spoke"
    assert net_sym.structure_score > spoke_sym.structure_score


@pytest.mark.asyncio
async def test_run_assessment_with_mock_llm_detects_misconception_and_sums_accurately() -> None:
    spec = _make_bipartite_seasons_spec()

    async def _mock_llm(_req: LLMStageRequest) -> str:
        return json.dumps(
            {
                "domain": "初中地理",
                "inferred_grade": "middle",
                "proposition_reviews": [
                    {
                        "index": 1,
                        "accuracy_score": 3,
                        "verdict": "accurate",
                        "is_dynamic": True,
                        "issue_type": "none",
                        "short_title": "",
                        "problem": "",
                        "suggestion": "",
                    },
                    {
                        "index": 2,
                        "accuracy_score": 3,
                        "verdict": "accurate",
                        "is_dynamic": True,
                        "issue_type": "none",
                        "short_title": "",
                        "problem": "",
                        "suggestion": "",
                    },
                    {
                        "index": 3,
                        "accuracy_score": 0,
                        "verdict": "misconception",
                        "is_dynamic": True,
                        "issue_type": "causal_inversion",
                        "short_title": "因果方向倒置",
                        "problem": "应强调太阳辐射量差异引起四季变化，并补充白昼长度共同作用。",
                        "suggestion": "将连接词改为「取决于……与白昼长度的综合变化」，或调转因果方向。",
                    },
                    {
                        "index": 4,
                        "accuracy_score": 2,
                        "verdict": "improvable",
                        "is_dynamic": True,
                        "issue_type": "vague_linking_phrase",
                        "short_title": "连接词可更精准",
                        "problem": "仅写「引起」未体现地轴倾斜与公转协同作用。",
                        "suggestion": "改为「随公转共同引起」。",
                    },
                    {
                        "index": 5,
                        "accuracy_score": 3,
                        "verdict": "accurate",
                        "is_dynamic": True,
                        "issue_type": "none",
                        "short_title": "",
                        "problem": "",
                        "suggestion": "",
                    },
                    {
                        "index": 6,
                        "accuracy_score": 3,
                        "verdict": "accurate",
                        "is_dynamic": True,
                        "issue_type": "none",
                        "short_title": "",
                        "problem": "",
                        "suggestion": "",
                    },
                ],
                "focus_alignment_score": 8.5,
                "content_completeness_score": 7.5,
                "cross_link_insight_score": 8.0,
                "missing_key_concepts": [
                    {
                        "concept": "白昼长度变化",
                        "reason": "与太阳高度角共同决定地表获得辐射总量",
                        "attach_to": "太阳辐射量",
                    }
                ],
                "suggested_cross_links": [
                    {
                        "from_concept": "地球公转",
                        "to_concept": "正午太阳高度变化",
                        "suggestion": "补充「协同导致」交叉连接",
                    }
                ],
                "dimension_summaries": {
                    "propositional_accuracy": "多数命题准确，1条存在因果表述问题。",
                    "focus_coverage": "紧扣四季焦点问题，缺少白昼长度分支。",
                    "hierarchical_structure": "层级清晰且构成网络形态。",
                    "cross_link_integration": "已建立跨分支连接，贯通性较好。",
                    "linking_phrase_quality": "动态动词丰富，个别连接词可更精确。",
                },
                "strengths": ["层级结构清晰，已形成跨分支交叉连接"],
                "priority_improvements": ["修正「四季变化→太阳辐射量」的因果表述", "补充「白昼长度变化」分支"],
            },
            ensure_ascii=False,
        )

    report = await run_concept_map_assessment(spec, language="zh", llm_caller=_mock_llm)
    assert report["llm_used"] is True
    assert report["domain"] == "初中地理"
    # Deterministic sum of 5 dimensions must equal overall_score
    dims = report["dimension_scores"]
    expected_total = round(sum(float(dims[k]["score"]) for k in dims), 1)
    assert report["overall_score"] == expected_total
    assert 0.0 <= report["overall_score"] <= 100.0
    assert report["topology_profile"]["misconception_count"] == 1
    assert report["topology_profile"]["improvable_count"] == 1
    # First canvas callout must prioritize the misconception error anchored on its phrase node
    assert len(report["canvas_callouts"]) >= 2
    first_callout = report["canvas_callouts"][0]
    assert first_callout["severity"] == "error"
    assert first_callout["anchor_node_id"] == "p_2"
    assert first_callout["short_title"] == "因果方向倒置"
    assert report["missing_key_concepts"][0]["concept"] == "白昼长度变化"


@pytest.mark.asyncio
async def test_run_assessment_handles_empty_map_and_llm_failure_gracefully() -> None:
    # 1. Empty map (0 propositions) should not call LLM and still produce deterministic report
    called = False

    async def _never_called(_req: LLMStageRequest) -> str:
        nonlocal called
        called = True
        return "{}"

    empty_spec = {
        "type": "concept_map",
        "focus_question": "什么是细胞呼吸？",
        "nodes": [
            {"id": "focus-question", "type": "topic", "text": "焦点问题：什么是细胞呼吸？"},
            {"id": "c1", "type": "branch", "text": "细胞呼吸", "position": {"x": 200, "y": 200}},
        ],
        "connections": [],
    }
    empty_report = await run_concept_map_assessment(empty_spec, language="zh", llm_caller=_never_called)
    assert called is False
    assert empty_report["topology_profile"]["proposition_count"] == 0
    assert empty_report["overall_score"] < 30.0

    # 2. LLM failure / invalid JSON falls back cleanly to symbolic report
    async def _broken_llm(_req: LLMStageRequest) -> str:
        return "not valid json {{"

    fallback_report = await run_concept_map_assessment(
        _make_handdrawn_spec(), language="zh", llm_caller=_broken_llm
    )
    assert fallback_report["llm_used"] is False
    assert 0.0 <= fallback_report["overall_score"] <= 100.0
    assert fallback_report["content_summary"]
    assert len(fallback_report["canvas_callouts"]) >= 1


@pytest.mark.asyncio
async def test_excellent_map_still_returns_content_analysis_and_3_to_4_canvas_callouts() -> None:
    """Even a 100% accurate map must receive plain-language content analysis and 3-4 canvas callouts."""
    spec = _make_bipartite_seasons_spec()

    async def _excellent_llm(_req: LLMStageRequest) -> str:
        return json.dumps(
            {
                "domain": "初中地理",
                "inferred_grade": "middle",
                "content_summary": "这幅图围绕四季成因，从地轴倾斜、地球公转和太阳辐射三条线展开，思路清晰、因果顺畅。",
                "strengths": [
                    "把地轴倾斜和太阳高度角串在一起，讲透了关键机制",
                    "用交叉连接打通了太阳高度变化与太阳辐射量",
                ],
                "improvement_spots": [
                    {
                        "anchor_node_id": "c_orbit",
                        "severity": "warning",
                        "short_title": "公转分支还能展开",
                        "problem": "地球公转后面还没写出对昼夜长短的影响。",
                        "suggestion": "从地球公转往下补「白昼长度变化」并连到太阳辐射量。",
                    },
                    {
                        "anchor_node_id": "c_temp",
                        "severity": "warning",
                        "short_title": "可补个季节例子",
                        "problem": "末端缺少贴近生活的具体现象举例。",
                        "suggestion": "在季节性温度变化下补「夏季炎热/冬季寒冷」更直观。",
                    },
                    {
                        "anchor_node_id": "p_1",
                        "severity": "warning",
                        "short_title": "可交代倾斜角度",
                        "problem": "只写地轴倾斜，少了关键角度信息。",
                        "suggestion": "把地轴倾斜补成「地轴倾斜约23.5°」更严谨。",
                    },
                ],
                "proposition_reviews": [
                    {"index": i, "accuracy_score": 3, "verdict": "accurate", "is_dynamic": True}
                    for i in range(1, 7)
                ],
                "focus_alignment_score": 9.2,
                "content_completeness_score": 8.6,
                "cross_link_insight_score": 8.8,
                "missing_key_concepts": [],
                "suggested_cross_links": [],
                "dimension_summaries": {
                    "propositional_accuracy": "每条关系都很准确，没有科学错误。",
                    "focus_coverage": "紧扣四季问题，可补昼夜长短。",
                    "hierarchical_structure": "层次清楚，已连成知识网。",
                    "cross_link_integration": "跨分支联系抓得很准。",
                    "linking_phrase_quality": "连接词简明有力，因果清楚。",
                },
                "priority_improvements": [
                    "补充白昼长度变化分支",
                    "在末端加具体季节例子",
                    "标出地轴23.5°倾角",
                ],
            },
            ensure_ascii=False,
        )

    report = await run_concept_map_assessment(spec, language="zh", llm_caller=_excellent_llm)
    assert report["llm_used"] is True
    assert report["overall_score"] >= 85.0
    assert "四季" in report["content_summary"]
    assert len(report["strengths"]) >= 2
    assert 3 <= len(report["canvas_callouts"]) <= 4
    anchors = [c["anchor_node_id"] for c in report["canvas_callouts"]]
    assert len(anchors) == len(set(anchors))
    assert set(anchors) == {"c_orbit", "c_temp", "p_1"}

    # Even if an LLM omits improvement_spots completely, deterministic floor still gives 3+ callouts
    async def _minimal_llm(_req: LLMStageRequest) -> str:
        return json.dumps(
            {
                "domain": "初中地理",
                "inferred_grade": "middle",
                "content_summary": "主线清晰。",
                "strengths": ["逻辑顺畅"],
                "proposition_reviews": [],
                "focus_alignment_score": 9.0,
                "content_completeness_score": 9.0,
                "cross_link_insight_score": 9.0,
            },
            ensure_ascii=False,
        )

    floor_report = await run_concept_map_assessment(spec, language="zh", llm_caller=_minimal_llm)
    assert floor_report["llm_used"] is True
    assert 3 <= len(floor_report["canvas_callouts"]) <= 4


@pytest.mark.asyncio
async def test_contradiction_guard_filters_already_connected_multi_branch_and_frame_phrase_hallucinations() -> None:
    """Layer-3 contradiction guard must drop hallucinations that conflict with real canvas edges."""
    spec = {
        "type": "concept_map",
        "focus_question": "细胞呼吸与光合作用有什么联系？",
        "nodes": [
            {"id": "focus-question", "type": "topic", "text": "焦点问题：细胞呼吸与光合作用有什么联系？", "data": {"novakRole": "focus_question"}},
            {"id": "c_root", "type": "branch", "text": "细胞能量代谢", "position": {"x": 400, "y": 80}, "data": {"novakRole": "root", "level": 0}},
            {"id": "c_gas", "type": "branch", "text": "气体交换", "position": {"x": 160, "y": 200}, "data": {"level": 1, "branchGroup": "b1"}},
            {"id": "c_mat", "type": "branch", "text": "物质与能量转化", "position": {"x": 420, "y": 200}, "data": {"level": 1, "branchGroup": "b2"}},
            {"id": "c_site", "type": "branch", "text": "细胞场所", "position": {"x": 680, "y": 200}, "data": {"level": 1, "branchGroup": "b3"}},
            {"id": "c_photo", "type": "branch", "text": "光合作用", "position": {"x": 340, "y": 320}, "data": {"level": 2, "branchGroup": "b2"}},
            {"id": "c_resp", "type": "branch", "text": "细胞呼吸", "position": {"x": 500, "y": 320}, "data": {"level": 2, "branchGroup": "b2"}},
            {"id": "c_light", "type": "branch", "text": "光能转化为化学能", "position": {"x": 340, "y": 440}, "data": {"level": 3, "branchGroup": "b2"}},
            {"id": "c_org", "type": "branch", "text": "有机物", "position": {"x": 480, "y": 440}, "data": {"level": 3, "branchGroup": "b2"}},
            {"id": "c_eq", "type": "branch", "text": "6CO2+6H2O->C6H12O6+6O2", "position": {"x": 220, "y": 560}, "data": {"level": 4, "branchGroup": "b1"}},
            {"id": "c_chloro", "type": "branch", "text": "叶绿体", "position": {"x": 660, "y": 320}, "data": {"level": 2, "branchGroup": "b3"}},
            {"id": "c_mito", "type": "branch", "text": "线粒体", "position": {"x": 760, "y": 320}, "data": {"level": 2, "branchGroup": "b3"}},
            {"id": "p_r1", "type": "linking_phrase", "text": "表现为"},
            {"id": "p_r2", "type": "linking_phrase", "text": "依赖于"},
            {"id": "p_r3", "type": "linking_phrase", "text": "发生于"},
            {"id": "p_m", "type": "linking_phrase", "text": "包括"},
            {"id": "p_s", "type": "linking_phrase", "text": "包括"},
            {"id": "p_pl", "type": "linking_phrase", "text": "实现"},
            {"id": "p_po", "type": "linking_phrase", "text": "生成"},
            {"id": "p_ro", "type": "linking_phrase", "text": "分解"},
            {"id": "p_frame", "type": "linking_phrase", "text": "为……提供能量基础", "data": {"isCrossLink": True}},
            {"id": "p_g_eq", "type": "linking_phrase", "text": "为……提供原料"},
            {"id": "p_l_eq", "type": "linking_phrase", "text": "例如"},
        ],
        "connections": [
            {"id": "e1", "source": "c_root", "target": "p_r1"}, {"id": "e2", "source": "p_r1", "target": "c_gas"},
            {"id": "e3", "source": "c_root", "target": "p_r2"}, {"id": "e4", "source": "p_r2", "target": "c_mat"},
            {"id": "e5", "source": "c_root", "target": "p_r3"}, {"id": "e6", "source": "p_r3", "target": "c_site"},
            {"id": "e7", "source": "c_mat", "target": "p_m"}, {"id": "e8", "source": "p_m", "target": "c_photo"}, {"id": "e9", "source": "p_m", "target": "c_resp"},
            {"id": "e10", "source": "c_site", "target": "p_s"}, {"id": "e11", "source": "p_s", "target": "c_chloro"}, {"id": "e12", "source": "p_s", "target": "c_mito"},
            {"id": "e13", "source": "c_photo", "target": "p_pl"}, {"id": "e14", "source": "p_pl", "target": "c_light"},
            {"id": "e15", "source": "c_photo", "target": "p_po"}, {"id": "e16", "source": "p_po", "target": "c_org"},
            {"id": "e17", "source": "c_resp", "target": "p_ro"}, {"id": "e18", "source": "p_ro", "target": "c_org"},
            {"id": "e19", "source": "c_light", "target": "p_frame"}, {"id": "e20", "source": "p_frame", "target": "c_org"},
            {"id": "e21", "source": "c_gas", "target": "p_g_eq"}, {"id": "e22", "source": "p_g_eq", "target": "c_eq"},
            {"id": "e23", "source": "c_light", "target": "p_l_eq"}, {"id": "e24", "source": "p_l_eq", "target": "c_eq"},
        ],
    }

    captured_prompt = ""

    async def _hallucinating_llm(req: LLMStageRequest) -> str:
        nonlocal captured_prompt
        captured_prompt = req.prompt
        return json.dumps(
            {
                "domain": "高中生物",
                "inferred_grade": "high",
                "content_summary": "围绕细胞呼吸与光合作用展开。",
                "strengths": ["把有机物作为光合与呼吸的共同纽带"],
                "improvement_spots": [
                    # Hallucination 1: 有机物 already connected to 细胞呼吸 via 分解
                    {
                        "anchor_node_id": "c_org",
                        "target_concept": "细胞呼吸",
                        "severity": "warning",
                        "short_title": "有机物没连呼吸",
                        "problem": "「有机物」只连了光合，没连到细胞呼吸分解。",
                        "suggestion": "加一条「有机物」→「细胞呼吸」的「被分解」连线。",
                    },
                    # Hallucination 2: c_eq already has incoming edges from BOTH b1 (气体交换) and b2 (光能转化为化学能)
                    {
                        "anchor_node_id": "c_eq",
                        "target_concept": "",
                        "severity": "warning",
                        "short_title": "方程式挂错分支",
                        "problem": "光合方程式挂在气体分支下，和能量脱节。",
                        "suggestion": "把方程式改挂到「光合作用」下。",
                    },
                    # Hallucination 3: valid Chinese frame phrase + same direction already present
                    {
                        "anchor_node_id": "p_frame",
                        "target_concept": "",
                        "severity": "warning",
                        "short_title": "连接词太绕",
                        "problem": "「为……提供能量基础」读着别扭，方向也不清。",
                        "suggestion": "改成「储存能量于」，箭头从光能转化为化学能指向有机物。",
                    },
                    # Genuine valid suggestions (truly unconnected nodes!)
                    {
                        "anchor_node_id": "c_chloro",
                        "target_concept": "光合作用",
                        "severity": "warning",
                        "short_title": "场所未连光合",
                        "problem": "叶绿体单独挂在场所分支，没和光合作用连上。",
                        "suggestion": "从「光合作用」拉一条「发生于」连向「叶绿体」。",
                    },
                    {
                        "anchor_node_id": "c_mito",
                        "target_concept": "细胞呼吸",
                        "severity": "warning",
                        "short_title": "场所未连呼吸",
                        "problem": "线粒体还没和细胞呼吸建立直接连线。",
                        "suggestion": "从「细胞呼吸」拉一条「主要发生于」连向「线粒体」。",
                    },
                ],
                "proposition_reviews": [],
                "suggested_cross_links": [
                    # Already connected -> MUST be filtered out!
                    {
                        "from_concept": "细胞呼吸",
                        "to_concept": "有机物",
                        "suggestion": "补充细胞呼吸分解有机物",
                    },
                    # Truly unconnected -> MUST survive!
                    {
                        "from_concept": "光合作用",
                        "to_concept": "叶绿体",
                        "suggestion": "用「发生于」连接光合作用与叶绿体",
                    },
                ],
                "focus_alignment_score": 8.5,
                "content_completeness_score": 8.2,
                "cross_link_insight_score": 8.0,
            },
            ensure_ascii=False,
        )

    report = await run_concept_map_assessment(spec, language="zh", llm_caller=_hallucinating_llm)

    # Verify prompt included full incoming/outgoing adjacency ledger for 有机物
    assert "已连入:" in captured_prompt
    assert "←[分解] 细胞呼吸" in captured_prompt
    assert "←[生成] 光合作用" in captured_prompt

    # All 3 hallucinated callouts MUST be filtered out; genuine c_chloro & c_mito MUST survive
    callout_anchors = {c["anchor_node_id"] for c in report["canvas_callouts"]}
    assert "c_org" not in callout_anchors
    assert "c_eq" not in callout_anchors
    assert "p_frame" not in callout_anchors
    assert "c_chloro" in callout_anchors
    assert "c_mito" in callout_anchors

    # Duplicate already-connected cross-link suggestion MUST be filtered out
    cross_pairs = {(x["from_concept"], x["to_concept"]) for x in report["suggested_cross_links"]}
    assert ("细胞呼吸", "有机物") not in cross_pairs
    assert ("光合作用", "叶绿体") in cross_pairs


