"""Unit tests for Novak concept-map conversational incremental editor & geometry."""

from __future__ import annotations

import json
from typing import Any

import pytest

from agents.novak_concept_map.chat_edit_geometry import (
    extract_existing_boxes,
    overlap_area_with_clearance,
)
from agents.novak_concept_map.chat_editor import (
    apply_novak_chat_operations,
    run_novak_chat_edit,
    serialize_canvas_for_chat_edit,
)
from agents.novak_concept_map.pipeline import LLMStageRequest


def _sample_seasons_spec() -> dict[str, Any]:
    """Minimal Novak bipartite Canvas Persist Spec with shared 1:2 linking phrase."""
    return {
        "type": "concept_map",
        "topic": "焦点问题：为什么地球上会有四季变化？",
        "focus_question": "为什么地球上会有四季变化？",
        "_mindmap_theme": "ocean",
        "nodes": [
            {
                "id": "focus-question",
                "type": "topic",
                "text": "焦点问题：为什么地球上会有四季变化？",
                "position": {"x": 220.0, "y": 16.0},
                "data": {"novakRole": "focus_question", "estimatedWidth": 320.0, "estimatedHeight": 42.0},
            },
            {
                "id": "c1",
                "type": "branch",
                "text": "四季",
                "position": {"x": 330.0, "y": 96.0},
                "data": {"novakRole": "root", "level": 0, "estimatedWidth": 96.0, "estimatedHeight": 42.0},
            },
            {
                "id": "lp1",
                "type": "linking_phrase",
                "text": "决定于",
                "position": {"x": 338.0, "y": 168.0},
                "data": {"novakRole": "linking_phrase", "estimatedWidth": 80.0, "estimatedHeight": 26.0},
            },
            {
                "id": "c2",
                "type": "branch",
                "text": "太阳光照量",
                "position": {"x": 310.0, "y": 236.0},
                "data": {"novakRole": "concept", "level": 1, "estimatedWidth": 136.0, "estimatedHeight": 42.0},
            },
            {
                "id": "lp2",
                "type": "linking_phrase",
                "text": "取决于",
                "position": {"x": 338.0, "y": 308.0},
                "data": {"novakRole": "linking_phrase", "estimatedWidth": 80.0, "estimatedHeight": 26.0},
            },
            {
                "id": "c3",
                "type": "branch",
                "text": "白昼长度",
                "position": {"x": 180.0, "y": 376.0},
                "data": {"novakRole": "concept", "level": 2, "estimatedWidth": 120.0, "estimatedHeight": 42.0},
            },
            {
                "id": "c4",
                "type": "branch",
                "text": "太阳地平高度",
                "position": {"x": 450.0, "y": 376.0},
                "data": {"novakRole": "concept", "level": 2, "estimatedWidth": 144.0, "estimatedHeight": 42.0},
            },
        ],
        "connections": [
            {"id": "e1", "source": "c1", "target": "lp1", "arrowheadDirection": "none", "handlesLocked": False},
            {"id": "e2", "source": "lp1", "target": "c2", "arrowheadDirection": "target", "handlesLocked": False},
            {"id": "e3", "source": "c2", "target": "lp2", "arrowheadDirection": "none", "handlesLocked": False},
            {"id": "e4", "source": "lp2", "target": "c3", "arrowheadDirection": "target", "handlesLocked": False},
            {"id": "e5", "source": "lp2", "target": "c4", "arrowheadDirection": "target", "handlesLocked": False},
        ],
    }


def _assert_zero_box_overlap(spec: dict[str, Any]) -> None:
    boxes = list(extract_existing_boxes(spec["nodes"]).values())
    for idx, first in enumerate(boxes):
        for second in boxes[idx + 1 :]:
            area = overlap_area_with_clearance(first, second, clearance=0.0)
            assert area == 0.0, f"Overlap between {first.node_id} and {second.node_id}: {area}"


def test_add_concept_and_add_link_bipartite_zero_overlap() -> None:
    """Adding a concept + linking phrase and a cross-link maintains valid bipartite edges."""
    spec = _sample_seasons_spec()
    updated, summary, mutated = apply_novak_chat_operations(
        spec,
        [
            {
                "op": "add_concept",
                "label": "大气削弱作用",
                "anchor_node": "太阳光照量",
                "direction": "from_anchor",
                "linking_phrase": "受影响于",
            },
            {
                "op": "add_link",
                "source": "大气削弱作用",
                "target": "太阳地平高度",
                "linking_phrase": "强弱取决于",
                "is_cross_link": True,
            },
        ],
        language="zh",
    )

    assert mutated is True
    assert summary.applied_ops == ["add_concept", "add_link"]
    labels = {n["text"] for n in updated["nodes"]}
    assert "大气削弱作用" in labels
    assert "受影响于" in labels
    assert "强弱取决于" in labels
    assert updated["_mindmap_theme"] == "ocean"

    # Untouched existing nodes keep exact positions.
    orig_by_id = {n["id"]: n["position"] for n in spec["nodes"]}
    for node in updated["nodes"]:
        if node["id"] in orig_by_id:
            assert node["position"] == orig_by_id[node["id"]]

    # All newly added edges follow Novak unified handle/arrow rules.
    new_conns = [c for c in updated["connections"] if c["id"] in summary.added_connection_ids]
    assert len(new_conns) == 4
    assert all(c["handlesLocked"] is False and c["arrowheadLocked"] is True for c in new_conns)
    _assert_zero_box_overlap(updated)


def test_delete_node_prunes_orphan_phrase_and_preserves_shared_phrase() -> None:
    """Deleting one branch of a 1:2 shared phrase keeps the shared phrase; deleting both prunes it."""
    spec = _sample_seasons_spec()
    updated, _summary, mutated = apply_novak_chat_operations(
        spec,
        [{"op": "delete_node", "target": "白昼长度"}],
        language="zh",
    )
    assert mutated is True
    remaining_ids = {n["id"] for n in updated["nodes"]}
    assert "c3" not in remaining_ids
    # lp2 still links c2 -> c4, so it must stay!
    assert "lp2" in remaining_ids
    assert "c4" in remaining_ids

    # Now delete c4 as well -> lp2 has 0 outgoing concepts -> must be pruned!
    updated2, _summary2, mutated2 = apply_novak_chat_operations(
        updated,
        [{"op": "delete_node", "target": "太阳地平高度"}],
        language="zh",
    )
    assert mutated2 is True
    remaining_ids2 = {n["id"] for n in updated2["nodes"]}
    assert "c4" not in remaining_ids2
    assert "lp2" not in remaining_ids2


def test_delete_link_and_delete_linking_phrase() -> None:
    """Deleting a leg of a shared link keeps sibling legs; deleting phrase removes all its edges."""
    spec = _sample_seasons_spec()
    updated, _summary, mutated = apply_novak_chat_operations(
        spec,
        [{"op": "delete_link", "source": "太阳光照量", "target": "白昼长度"}],
        language="zh",
    )
    assert mutated is True
    assert any(n["id"] == "lp2" for n in updated["nodes"])
    assert not any(c["source"] == "lp2" and c["target"] == "c3" for c in updated["connections"])
    assert any(c["source"] == "lp2" and c["target"] == "c4" for c in updated["connections"])

    updated2, _summary2, mutated2 = apply_novak_chat_operations(
        updated,
        [{"op": "delete_linking_phrase", "target": "决定于"}],
        language="zh",
    )
    assert mutated2 is True
    assert not any(n["id"] == "lp1" for n in updated2["nodes"])
    assert not any(c["source"] == "lp1" or c["target"] == "lp1" for c in updated2["connections"])


def test_update_node_and_linking_phrase_by_endpoints() -> None:
    """Renaming a concept and updating a linking phrase between two concepts works cleanly."""
    spec = _sample_seasons_spec()
    updated, summary, mutated = apply_novak_chat_operations(
        spec,
        [
            {"op": "update_node", "target": "四季", "new_label": "四季更替"},
            {
                "op": "update_linking_phrase",
                "source": "四季更替",
                "target_concept": "太阳光照量",
                "new_label": "主要由",
            },
        ],
        language="zh",
    )
    assert mutated is True
    assert "c1" in summary.updated_node_ids
    assert "lp1" in summary.updated_node_ids
    by_id = {n["id"]: n["text"] for n in updated["nodes"]}
    assert by_id["c1"] == "四季更替"
    assert by_id["lp1"] == "主要由"


def test_expand_around_node_creates_three_mutually_linked_zero_overlap_concepts() -> None:
    """expand_around_node generates exactly 3 unique, mutually linked, collision-free concepts."""
    spec = _sample_seasons_spec()
    updated, summary, mutated = apply_novak_chat_operations(
        spec,
        [
            {
                "op": "expand_around_node",
                "anchor": "白昼长度",
                "concepts": [
                    {"label": "纬度高低", "node_type": "concept"},
                    {"label": "昼弧占比", "node_type": "concept"},
                    {"label": "日照时长差异", "node_type": "concept"},
                ],
                "outward_links": [
                    {"target": "纬度高低", "linking_phrase": "受控于"},
                    {"target": "昼弧占比", "linking_phrase": "表现为"},
                    {"target": "日照时长差异", "linking_phrase": "导致"},
                ],
                "inter_links": [
                    {"source": "纬度高低", "target": "昼弧占比", "linking_phrase": "决定"},
                    {"source": "昼弧占比", "target": "日照时长差异", "linking_phrase": "直接引发"},
                ],
            }
        ],
        language="zh",
    )

    assert mutated is True
    assert summary.expanded_anchor_id == "c3"

    added_nodes = [n for n in updated["nodes"] if n["id"] in summary.added_node_ids]
    added_concepts = [n for n in added_nodes if n["type"] == "branch"]
    added_phrases = [n for n in added_nodes if n["type"] == "linking_phrase"]
    assert len(added_concepts) == 3
    assert {n["text"] for n in added_concepts} == {"纬度高低", "昼弧占比", "日照时长差异"}
    # 3 outward phrases + 2 inter-link phrases = 5 phrase nodes
    assert len(added_phrases) == 5

    # Verify all 3 new concepts are reachable outward from anchor c3 and mutually interconnected.
    props = serialize_canvas_for_chat_edit(updated)["propositions"]
    outward_targets = {
        tgt["label"]
        for p in props
        if any(src["id"] == "c3" for src in p.get("sources", []))
        for tgt in p.get("targets", [])
    }
    assert outward_targets == {"纬度高低", "昼弧占比", "日照时长差异"}

    new_labels = {"纬度高低", "昼弧占比", "日照时长差异"}
    inter_props = [
        p
        for p in props
        if any(src["label"] in new_labels for src in p.get("sources", []))
        and any(tgt["label"] in new_labels for tgt in p.get("targets", []))
    ]
    assert len(inter_props) >= 2
    _assert_zero_box_overlap(updated)


@pytest.mark.asyncio
async def test_run_novak_chat_edit_resolves_selected_node_and_returns_reply() -> None:
    """Async chat-edit orchestrator passes selected node context and applies LLM plan."""
    spec = _sample_seasons_spec()
    captured_prompts: list[str] = []

    async def _fake_llm(req: LLMStageRequest) -> str:
        captured_prompts.append(req.prompt)
        return json.dumps(
            {
                "reply": "已在「太阳地平高度」附近向外拓展了 3 个相互关联的主题概念。",
                "operations": [
                    {
                        "op": "expand_around_node",
                        "anchor": "这个节点",
                        "concepts": [
                            {"label": "太阳直射点", "node_type": "concept"},
                            {"label": "正午太阳高度角", "node_type": "concept"},
                            {"label": "单位面积辐射量", "node_type": "concept"},
                        ],
                        "outward_links": [
                            {"target": "太阳直射点", "linking_phrase": "随季节变化于"},
                            {"target": "正午太阳高度角", "linking_phrase": "量化为"},
                            {"target": "单位面积辐射量", "linking_phrase": "直接决定"},
                        ],
                        "inter_links": [
                            {"source": "太阳直射点", "target": "正午太阳高度角", "linking_phrase": "控制"},
                            {"source": "正午太阳高度角", "target": "单位面积辐射量", "linking_phrase": "决定"},
                        ],
                    }
                ],
                "clarify_choices": [],
            },
            ensure_ascii=False,
        )

    result = await run_novak_chat_edit(
        instruction="在这个节点附近拓展部分内容",
        spec=spec,
        selected_node_ids=["c4"],
        language="zh",
        llm_caller=_fake_llm,
    )

    assert result.success is True
    assert result.mutated is True
    assert result.summary.expanded_anchor_id == "c4"
    assert "太阳地平高度" in captured_prompts[0]
    _assert_zero_box_overlap(result.spec)
