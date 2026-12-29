"""Unit tests for AI semantic layering + Novak one-click canvas relayout."""

from __future__ import annotations

import json
import pytest

from agents.novak_concept_map.canvas_relayout import run_novak_canvas_relayout
from agents.novak_concept_map.pipeline import LLMStageRequest


def _boxes_overlap(a: dict, b: dict, margin: float = 0.0) -> bool:
    ax, ay = a["position"]["x"], a["position"]["y"]
    aw = a.get("data", {}).get("estimatedWidth", 100.0)
    ah = a.get("data", {}).get("estimatedHeight", 40.0)
    bx, by = b["position"]["x"], b["position"]["y"]
    bw = b.get("data", {}).get("estimatedWidth", 100.0)
    bh = b.get("data", {}).get("estimatedHeight", 40.0)
    return not (
        ax + aw + margin <= bx
        or bx + bw + margin <= ax
        or ay + ah + margin <= by
        or by + bh + margin <= ay
    )


@pytest.mark.asyncio
async def test_ai_semantic_relayout_folds_shared_phrases_and_preserves_styles() -> None:
    """AI hierarchy places semantic root at top, folds 1:N/N:1 phrases, and keeps user styles."""
    custom_style = {
        "backgroundColor": "#fef3c7",
        "borderColor": "#d97706",
        "borderWidth": 2,
        "textColor": "#78350f",
    }
    scrambled_spec = {
        "type": "concept_map",
        "_mindmap_theme": "sunset",
        "focus_question": "为什么地球上会有四季变化？",
        "nodes": [
            {
                "id": "focus-question",
                "type": "topic",
                "text": "焦点问题：为什么地球上会有四季变化？",
                "position": {"x": 800, "y": 500},
                "data": {"novakRole": "focus_question"},
            },
            # Deliberately scrambled positions: true root placed at the bottom!
            {
                "id": "c_seasons",
                "type": "branch",
                "text": "四季",
                "position": {"x": 920, "y": 760},
                "style": dict(custom_style),
            },
            {
                "id": "c_sunlight",
                "type": "branch",
                "text": "太阳光照量",
                "position": {"x": 120, "y": 140},
            },
            {
                "id": "c_daylen",
                "type": "branch",
                "text": "白昼长度",
                "position": {"x": 450, "y": 110},
            },
            {
                "id": "c_altitude",
                "type": "branch",
                "text": "太阳地平高度",
                "position": {"x": 150, "y": 620},
            },
            {
                "id": "c_orbit",
                "type": "branch",
                "text": "公转轨道位置",
                "position": {"x": 40, "y": 40},
            },
        ],
        # Hand-drawn direct edges with repeated linking phrases (1:N and N:1).
        "connections": [
            {"id": "e1", "source": "c_seasons", "target": "c_sunlight", "label": "决定于"},
            {"id": "e2", "source": "c_sunlight", "target": "c_daylen", "label": "决定于"},
            {"id": "e3", "source": "c_sunlight", "target": "c_altitude", "label": "决定于"},
            {"id": "e4", "source": "c_daylen", "target": "c_orbit", "label": "共同决定于"},
            {"id": "e5", "source": "c_altitude", "target": "c_orbit", "label": "共同决定于"},
        ],
    }

    async def fake_llm(req: LLMStageRequest) -> str:
        assert "c_seasons" in req.prompt
        return json.dumps(
            {
                "root_concept_id": "c_seasons",
                "branch_order": ["branch_left", "branch_right"],
                "concepts": [
                    {"id": "c_seasons", "level": 0, "branch_group": "root", "node_type": "concept"},
                    {"id": "c_sunlight", "level": 1, "branch_group": "branch_left", "node_type": "concept"},
                    {"id": "c_daylen", "level": 2, "branch_group": "branch_left", "node_type": "concept"},
                    {"id": "c_altitude", "level": 2, "branch_group": "branch_right", "node_type": "concept"},
                    {"id": "c_orbit", "level": 3, "branch_group": "branch_left", "node_type": "concept"},
                ],
                "propositions": [
                    {"index": 1, "is_cross_link": False, "layout_hint": "vertical"},
                    {"index": 2, "is_cross_link": False, "layout_hint": "vertical"},
                    {"index": 3, "is_cross_link": False, "layout_hint": "vertical"},
                    {"index": 4, "is_cross_link": False, "layout_hint": "vertical"},
                    {"index": 5, "is_cross_link": False, "layout_hint": "vertical"},
                ],
            },
            ensure_ascii=False,
        )

    result = await run_novak_canvas_relayout(
        scrambled_spec,
        measured_dims={
            "c_seasons": {"width": 112.0, "height": 48.0},
            "c_sunlight": {"width": 144.0, "height": 46.0},
        },
        mode="ai",
        fold_shared_phrases=True,
        llm_caller=fake_llm,
    )

    assert result.success is True
    assert result.mutated is True
    assert result.summary.ai_used is True
    assert result.summary.fallback_used is False
    assert result.summary.root_concept_id == "c_seasons"
    assert result.spec["_mindmap_theme"] == "sunset"

    nodes_by_id = {n["id"]: n for n in result.spec["nodes"]}
    # Original user IDs and custom style survive verbatim.
    assert nodes_by_id["c_seasons"]["style"] == custom_style
    assert nodes_by_id["c_seasons"]["data"]["estimatedWidth"] == 112.0
    assert nodes_by_id["c_sunlight"]["data"]["estimatedWidth"] == 144.0

    # Top-down hierarchy order: focus < root < sunlight < daylen/altitude < orbit.
    assert nodes_by_id["focus-question"]["position"]["y"] < nodes_by_id["c_seasons"]["position"]["y"]
    assert nodes_by_id["c_seasons"]["position"]["y"] < nodes_by_id["c_sunlight"]["position"]["y"]
    assert nodes_by_id["c_sunlight"]["position"]["y"] < nodes_by_id["c_daylen"]["position"]["y"]
    assert nodes_by_id["c_daylen"]["position"]["y"] < nodes_by_id["c_orbit"]["position"]["y"]

    # Shared linking phrases folded: 5 propositions -> 3 phrase nodes ("决定于" 1:1, "决定于" 1:2, "共同决定于" 2:1).
    phrase_nodes = [n for n in result.spec["nodes"] if n.get("type") == "linking_phrase"]
    assert len(phrase_nodes) == 3
    shared_converge = [n for n in phrase_nodes if n["text"] == "共同决定于"]
    assert len(shared_converge) == 1
    converge_id = shared_converge[0]["id"]
    in_to_converge = [c for c in result.spec["connections"] if c["target"] == converge_id]
    out_from_converge = [c for c in result.spec["connections"] if c["source"] == converge_id]
    assert len(in_to_converge) == 2
    assert len(out_from_converge) == 1

    # Zero bounding-box overlaps across all rendered nodes.
    all_nodes = result.spec["nodes"]
    for i, a in enumerate(all_nodes):
        for b in all_nodes[i + 1 :]:
            assert not _boxes_overlap(a, b), f"Nodes {a['id']} and {b['id']} overlap"


@pytest.mark.asyncio
async def test_relayout_preserves_unlabeled_edges_isolated_nodes_and_no_focus_banner() -> None:
    """Maps without a focus banner, with unlabeled edges and isolated nodes, lose zero user data."""
    spec = {
        "type": "concept_map",
        "nodes": [
            {"id": "c1", "type": "branch", "text": "细胞", "position": {"x": 50, "y": 50}},
            {"id": "c2", "type": "branch", "text": "细胞核", "position": {"x": 60, "y": 55}},
            {"id": "c3", "type": "branch", "text": "细胞质", "position": {"x": 65, "y": 60}},
            {"id": "c_iso", "type": "branch", "text": "未连线概念", "position": {"x": 70, "y": 65}},
            {"id": "lp_blank", "type": "linking_phrase", "text": "", "position": {"x": 55, "y": 52}},
        ],
        "connections": [
            {"id": "e1", "source": "c1", "target": "lp_blank", "arrowheadDirection": "none"},
            {"id": "e2", "source": "lp_blank", "target": "c2", "arrowheadDirection": "target"},
            # Direct unlabeled concept -> concept edge
            {"id": "e3", "source": "c1", "target": "c3", "label": "", "arrowheadDirection": "target"},
        ],
    }

    # Simulate transient LLM JSON failure -> graceful deterministic fallback.
    async def broken_llm(_req: LLMStageRequest) -> str:
        return "not valid json"

    result = await run_novak_canvas_relayout(
        spec,
        mode="ai",
        fold_shared_phrases=True,
        llm_caller=broken_llm,
    )

    assert result.success is True
    assert result.mutated is True
    assert result.summary.ai_used is False
    assert result.summary.fallback_used is True
    assert result.summary.isolated_concept_count == 1

    nodes_by_id = {n["id"]: n for n in result.spec["nodes"]}
    # No focus banner should be invented when the original canvas had none.
    assert "focus-question" not in nodes_by_id
    # All 4 concepts survive, including isolated concept positioned below main graph.
    for cid in ("c1", "c2", "c3", "c_iso"):
        assert cid in nodes_by_id
    assert nodes_by_id["c_iso"]["position"]["y"] > nodes_by_id["c2"]["position"]["y"]

    # Existing blank linking_phrase node survives with empty text (no fake placeholder text).
    assert "lp_blank" in nodes_by_id
    assert nodes_by_id["lp_blank"]["text"] == ""

    # Unlabeled direct edge survives as a clean direct edge c1 -> c3.
    direct_edges = [
        c for c in result.spec["connections"] if c["source"] == "c1" and c["target"] == "c3"
    ]
    assert len(direct_edges) == 1
    assert direct_edges[0]["label"] == ""


@pytest.mark.asyncio
async def test_relayout_noop_when_fewer_than_two_concepts() -> None:
    spec = {
        "type": "concept_map",
        "nodes": [
            {"id": "focus-question", "type": "topic", "text": "焦点问题：光合作用", "position": {"x": 0, "y": 0}},
            {"id": "c1", "type": "branch", "text": "光合作用", "position": {"x": 100, "y": 100}},
        ],
        "connections": [],
    }
    result = await run_novak_canvas_relayout(spec, mode="fast")
    assert result.success is True
    assert result.mutated is False
    assert "fewer_than_two_concepts" in result.summary.warnings
