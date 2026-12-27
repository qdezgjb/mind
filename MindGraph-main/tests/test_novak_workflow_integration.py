"""
Integration tests for M4 MindGraph backend workflow wiring of NovakConceptMapAgent.

Verifies:
- AGENT_REGISTRY['concept_map'] resolves to NovakConceptMapAgent
- agent_graph_workflow_with_styles skips legacy extract_prompt_requirements for concept_map
- SSE progress events flow through event_emit to callers
- coerce_prompt_to_diagram_spec preserves Novak Canvas Persist Specs verbatim
- validate_semantic_spec('concept_map', spec) accepts the workflow output
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from fastapi import Request

import agents
from agents.core import workflow
from agents.core.generate_events import GenerateGraphEvent
from agents.core.prompt_to_diagram_result import (
    coerce_prompt_to_diagram_spec,
    normalize_prompt_to_diagram_result,
)
from agents.novak_concept_map import LLMStageRequest, NovakConceptMapAgent
from models import DiagramType, GenerateRequest
from routers.api import diagram_generation as diagram_generation_router
from services.diagram.generation_result_cache import CACHE_SCHEMA_VERSION
from services.diagram.semantic_spec_validation import (
    is_canvas_persist_spec,
    validate_semantic_spec,
)
from tests.test_novak_concept_map_pipeline import (
    _backbone_payload_photosynthesis,
    _concepts_payload_photosynthesis,
    _cross_links_payload_photosynthesis,
    _focus_payload_photosynthesis,
)


def test_agent_registry_uses_novak_concept_map_agent() -> None:
    """Central agent registry routes concept_map to NovakConceptMapAgent."""
    assert agents.AGENT_REGISTRY["concept_map"] is NovakConceptMapAgent
    assert isinstance(agents.get_agent("concept_map"), NovakConceptMapAgent)
    assert CACHE_SCHEMA_VERSION == "v6"


def test_prompt_to_diagram_result_preserves_canvas_persist_spec() -> None:
    """Canvas Persist Specs pass through coercion and type inference intact."""
    canvas_spec: dict[str, Any] = {
        "type": "concept_map",
        "topic": "焦点问题：光合作用如何进行？",
        "focus_question": "光合作用如何进行？",
        "nodes": [
            {"id": "focus-question", "type": "topic", "text": "焦点问题：光合作用如何进行？"},
            {"id": "c1", "type": "branch", "text": "光合作用"},
            {"id": "lp-1", "type": "linking_phrase", "text": "包含"},
        ],
        "connections": [
            {"id": "e1", "source": "c1", "target": "lp-1", "arrowheadDirection": "none"},
        ],
        "novak_meta": {"schemaVersion": "1.0", "isValid": True},
    }
    coerced = coerce_prompt_to_diagram_spec(canvas_spec, "concept_map")
    assert coerced["nodes"] == canvas_spec["nodes"]
    assert coerced["connections"] == canvas_spec["connections"]
    assert coerced["novak_meta"] == canvas_spec["novak_meta"]

    normalized = normalize_prompt_to_diagram_result(canvas_spec)
    assert normalized is not None
    assert normalized["diagram_type"] == "concept_map"
    assert normalized["spec"] == canvas_spec


@pytest.mark.asyncio
async def test_workflow_routes_concept_map_through_novak_agent_skipping_legacy_requirements(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Workflow invokes NovakConceptMapAgent directly, skipping legacy requirements extraction."""
    stage_payloads = {
        "focus_analyzer": _focus_payload_photosynthesis(),
        "parking_lot": _concepts_payload_photosynthesis(),
        "backbone": _backbone_payload_photosynthesis(),
        "cross_links": _cross_links_payload_photosynthesis(),
        "semantic_fact_audit": {
            "passed": True,
            "audit_summary": "未发现学科事实错误",
            "patches": [],
        },
    }

    async def fake_llm(request: LLMStageRequest) -> str:
        return json.dumps(stage_payloads[request.stage_name], ensure_ascii=False)

    async def fail_if_legacy_requirements_called(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("Legacy extract_prompt_requirements must NOT be called for concept_map")

    monkeypatch.setattr(workflow, "extract_prompt_requirements", fail_if_legacy_requirements_called)
    monkeypatch.setattr(
        workflow,
        "NovakConceptMapAgent",
        lambda model="qwen": NovakConceptMapAgent(model=model, llm_caller=fake_llm),
    )

    events: list[GenerateGraphEvent] = []

    async def capture_event(event: GenerateGraphEvent) -> None:
        events.append(event)

    result = await workflow.agent_graph_workflow_with_styles(
        user_prompt="光合作用",
        language="zh",
        forced_diagram_type="concept_map",
        model="qwen",
        event_emit=capture_event,
    )

    assert result["success"] is True
    assert result["diagram_type"] == "concept_map"
    spec = result["spec"]
    assert is_canvas_persist_spec(spec) is True
    ok, issues, normalized_type = validate_semantic_spec("concept_map", spec)
    assert ok is True
    assert not issues
    assert normalized_type == "concept_map"
    assert spec["novak_meta"]["isValid"] is True
    assert spec["novak_meta"]["metrics"]["topology_class"] == "Net"

    stages = [ev.extra.get("stage") for ev in events if ev.event == "progress" and ev.extra.get("stage")]
    assert stages == [
        "focus_analyzer",
        "parking_lot",
        "backbone",
        "cross_links",
        "semantic_fact_audit",
        "compile_layout",
    ]


@pytest.mark.asyncio
async def test_prepare_generate_graph_keeps_concept_map_prompt_verbatim(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Router prep does not strip audience phrases or splice mind-map instructions for concept_map."""

    async def noop_rate_limit(*_args: Any, **_kwargs: Any) -> None:
        return None

    async def noop_collab(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(diagram_generation_router, "check_endpoint_rate_limit", noop_rate_limit)
    monkeypatch.setattr(diagram_generation_router, "assert_collab_blocks_canvas_ai", noop_collab)
    monkeypatch.setattr(
        diagram_generation_router,
        "_reject_closed_concept_map_generation",
        lambda _req: None,
    )

    raw_prompt = "面向初中生的电路答题学习单设计思路"
    req = GenerateRequest(prompt=raw_prompt, diagram_type=DiagramType.CONCEPT_MAP, language="zh")
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/generate_graph/stream",
        "headers": [],
        "client": ("127.0.0.1", 12345),
    }
    prepared = await diagram_generation_router._prepare_generate_graph(
        req,
        Request(scope),
        current_user=None,
        x_language="zh",
        endpoint_path="/api/generate_graph/stream",
    )

    assert prepared["prompt"] == raw_prompt
    assert prepared["workflow_kwargs"]["user_prompt"] == raw_prompt
    assert prepared["is_learning_sheet"] is False
    assert prepared["generation_instructions"] is None

