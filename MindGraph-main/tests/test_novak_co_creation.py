"""Unit and integration tests for isolated Novak Human-AI Co-Creation pipeline."""

from __future__ import annotations

import asyncio
from typing import Any

from agents.novak_concept_map.agent import NovakConceptMapAgent
from agents.novak_concept_map.co_creation import (
    CoCreationTermPlan,
    ensure_required_concepts_in_stage2,
    normalize_collaborative_terms,
    parse_co_creation_plans,
    run_novak_co_creation_pipeline,
    validate_co_creation_graph,
)
from agents.novak_concept_map.pipeline import LLMStageRequest, NovakPipelineConfig
from agents.novak_concept_map.schema import (
    FocusBrief,
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
)
from agents.novak_concept_map.validator import ValidatorConfig
from services.diagram.generation_result_cache import fingerprint_generation_request


def test_normalize_collaborative_terms_splits_dedupes_and_caps() -> None:
    terms = normalize_collaborative_terms(
        ["地轴倾斜，公转", "决定于, 导致、公转", "  地轴倾斜  ", "产生；影响\n四季"]
    )
    assert terms == ["地轴倾斜", "公转", "决定于", "导致", "产生", "影响", "四季"]

    many = [f"概念{i}" for i in range(40)]
    assert len(normalize_collaborative_terms(many)) == 25


def test_parse_co_creation_plans_enforces_verbatim_unless_explicit_error_fix() -> None:
    focus_data = {
        "collaborative_term_plans": [
            {
                "original_term": "决定于",
                "role": "linking_phrase",
                # LLM tried to paraphrase without flagging adjusted=True -> must revert to verbatim!
                "final_text": "取决于",
                "adjusted": False,
                "adjustment_reason": "",
            },
            {
                "original_term": "光和作用",
                "role": "concept",
                # Genuine typo fix with explicit adjusted=True + reason -> allowed!
                "final_text": "光合作用",
                "adjusted": True,
                "adjustment_reason": "修正错别字：光和作用应为光合作用",
                "suggested_branch": "process",
            },
            {
                "original_term": "叶绿体",
                "role": "concept",
                "final_text": "叶绿体",
                "adjusted": False,
                "adjustment_reason": "",
                "suggested_branch": "structure",
            },
        ]
    }
    plans = parse_co_creation_plans(
        focus_data,
        ["决定于", "光和作用", "叶绿体", "漏掉的词"],
        ["structure", "process"],
    )
    by_orig = {p.original_term: p for p in plans}

    assert by_orig["决定于"].role == "linking_phrase"
    assert by_orig["决定于"].final_text == "决定于"
    assert by_orig["决定于"].adjusted is False

    assert by_orig["光和作用"].role == "concept"
    assert by_orig["光和作用"].final_text == "光合作用"
    assert by_orig["光和作用"].adjusted is True
    assert "错别字" in by_orig["光和作用"].adjustment_reason

    assert by_orig["叶绿体"].final_text == "叶绿体"
    assert by_orig["叶绿体"].suggested_branch == "structure"

    # Term omitted by Stage 1 is still guaranteed to be preserved.
    assert by_orig["漏掉的词"].final_text == "漏掉的词"
    assert by_orig["漏掉的词"].role == "concept"


def test_stage2_guard_injects_omitted_user_concept() -> None:
    brief = FocusBrief(
        original_query="为什么地球上会有四季变化？",
        focus_question="为什么地球上会有四季变化？",
        root_concept="四季变化",
        branch_groups=["orbit", "sunlight"],
        language="zh",
    )
    ir = NovakGraphIR(
        focus_question=brief.focus_question,
        language="zh",
        root_concept_id="c1",
        branch_order=["orbit", "sunlight"],
        concepts=[
            NovakConcept(id="c1", label="四季变化", level=0, branch_group="root"),
            NovakConcept(id="c2", label="太阳高度角", level=1, branch_group="sunlight"),
        ],
    )
    plans = [
        CoCreationTermPlan(
            original_term="黄赤交角",
            role="concept",
            final_text="黄赤交角",
            suggested_branch="orbit",
        )
    ]
    patched = ensure_required_concepts_in_stage2(ir, plans, brief)
    labels = [c.label for c in patched.concepts]
    assert "黄赤交角" in labels
    injected = next(c for c in patched.concepts if c.label == "黄赤交角")
    assert injected.branch_group == "orbit"


def test_validate_co_creation_graph_flags_missing_and_exempts_user_banned_phrase() -> None:
    ir = NovakGraphIR(
        focus_question="为什么地球上会有四季变化？",
        language="zh",
        root_concept_id="c1",
        branch_order=["b1", "b2"],
        concepts=[
            NovakConcept(id="c1", label="四季变化", level=0, branch_group="root"),
            NovakConcept(id="c2", label="地轴倾斜", level=1, branch_group="b1"),
            NovakConcept(id="c3", label="太阳光照", level=1, branch_group="b2"),
            NovakConcept(id="c4", label="公转", level=2, branch_group="b1"),
            NovakConcept(id="c5", label="夏季", level=2, branch_group="b2", node_type="example"),
            NovakConcept(id="c6", label="冬季", level=2, branch_group="b2", node_type="example"),
        ],
        propositions=[
            NovakProposition(from_concept="c1", linking_phrase="相关", to_concept="c2"),
            NovakProposition(from_concept="c1", linking_phrase="决定于", to_concept="c3"),
            NovakProposition(from_concept="c2", linking_phrase="伴随", to_concept="c4"),
            NovakProposition(from_concept="c3", linking_phrase="形成", to_concept="c5"),
            NovakProposition(from_concept="c3", linking_phrase="形成", to_concept="c6"),
            NovakProposition(
                from_concept="c4", linking_phrase="改变", to_concept="c3", is_cross_link=True
            ),
        ],
    )
    # User explicitly asked for "相关" (normally banned) and "回归线" (missing).
    plans = [
        CoCreationTermPlan(original_term="相关", role="linking_phrase", final_text="相关"),
        CoCreationTermPlan(original_term="回归线", role="concept", final_text="回归线"),
    ]
    report = validate_co_creation_graph(ir, plans, base_config=ValidatorConfig())
    codes = [issue.code for issue in report.issues]
    assert "BANNED_LINKING_PHRASE" not in codes
    assert "MISSING_USER_REQUIRED_TERM" in codes
    assert report.is_valid is False


def test_cache_fingerprint_isolates_collaborative_terms() -> None:
    base_kwargs = {
        "prompt": "为什么地球上会有四季变化？",
        "language": "zh",
        "llm": "deepseek",
        "diagram_type": "concept_map",
        "request_type": "diagram_generation",
        "generation_instructions": None,
        "is_learning_sheet": False,
        "dimension_preference": None,
    }
    fp_plain = fingerprint_generation_request(**base_kwargs)
    fp_empty = fingerprint_generation_request(**base_kwargs, collaborative_terms=[])
    fp_collab_a = fingerprint_generation_request(
        **base_kwargs, collaborative_terms=["地轴倾斜", "导致"]
    )
    fp_collab_b = fingerprint_generation_request(
        **base_kwargs, collaborative_terms=["黄赤交角", "决定于"]
    )
    # Empty collaborative_terms keeps standard auto-generation fingerprint byte-identical.
    assert fp_plain == fp_empty
    assert fp_collab_a != fp_plain
    assert fp_collab_b != fp_plain
    assert fp_collab_a != fp_collab_b


def _make_mock_llm_caller(*, omit_terms_in_llm: bool = False):
    """Build deterministic mock LLM caller for end-to-end co-creation pipeline tests."""
    calls: list[str] = []

    async def caller(req: LLMStageRequest) -> dict[str, Any]:
        calls.append(req.stage_name)
        if req.stage_name == "focus_analyzer":
            return {
                "focus_question": "为什么地球上会有四季变化？",
                "root_concept": "四季变化",
                "domain": "初中地理",
                "target_grade": "middle",
                "must_include_concepts": ["四季变化", "地轴倾斜"],
                "branch_groups": [
                    {"id": "orbit", "title": "公转与倾角", "scope": "地球公转与地轴倾斜"},
                    {"id": "sunlight", "title": "太阳光照", "scope": "太阳高度与昼夜长短"},
                    {"id": "seasons", "title": "季节表现", "scope": "四季气候变化"},
                ],
                "collaborative_term_plans": [
                    {
                        "original_term": "地轴倾斜",
                        "role": "concept",
                        "final_text": "地轴倾斜",
                        "adjusted": False,
                        "adjustment_reason": "",
                        "suggested_branch": "orbit",
                    },
                    {
                        "original_term": "导致",
                        "role": "linking_phrase",
                        "final_text": "导致",
                        "adjusted": False,
                        "adjustment_reason": "",
                    },
                ],
            }
        if req.stage_name == "parking_lot":
            concepts = [
                {"id": "c1", "label": "四季变化", "level": 0, "branch_group": "root"},
                {"id": "c2", "label": "地球公转", "level": 1, "branch_group": "orbit"},
                {"id": "c3", "label": "太阳光照变化", "level": 1, "branch_group": "sunlight"},
                {"id": "c4", "label": "气温周期变化", "level": 1, "branch_group": "seasons"},
                {"id": "c5", "label": "太阳高度角", "level": 2, "branch_group": "sunlight"},
                {"id": "c6", "label": "白昼长度", "level": 2, "branch_group": "sunlight"},
                {"id": "c7", "label": "夏至日照长", "level": 3, "branch_group": "seasons", "node_type": "example"},
            ]
            if not omit_terms_in_llm:
                concepts.append(
                    {"id": "c8", "label": "地轴倾斜", "level": 2, "branch_group": "orbit"}
                )
            return {"branch_order": ["orbit", "sunlight", "seasons"], "concepts": concepts}
        if req.stage_name == "backbone":
            props = [
                {"from_concept": "c1", "linking_phrase": "源于", "to_concept": "c2"},
                {"from_concept": "c1", "linking_phrase": "取决于", "to_concept": "c3"},
                {"from_concept": "c1", "linking_phrase": "表现为", "to_concept": "c4"},
                {"from_concept": "c3", "linking_phrase": "包含", "to_concept": "c5"},
                {"from_concept": "c3", "linking_phrase": "包含", "to_concept": "c6"},
                {"from_concept": "c4", "linking_phrase": "例如", "to_concept": "c7"},
            ]
            if not omit_terms_in_llm:
                props.append(
                    {"from_concept": "c2", "linking_phrase": "结合", "to_concept": "c8"}
                )
                props.append(
                    {"from_concept": "c8", "linking_phrase": "导致", "to_concept": "c3"}
                )
            return {"propositions": props}
        if req.stage_name == "cross_links":
            return {
                "cross_links": [
                    {
                        "from_concept": "c2",
                        "linking_phrase": "周期性改变",
                        "to_concept": "c5",
                        "is_cross_link": True,
                    }
                ]
            }
        if req.stage_name.startswith("critic_refine"):
            # Simulate critic keeping current structure (tests fallback if omit_terms_in_llm=True)
            return {"repair_summary": "checked"}
        if req.stage_name == "semantic_fact_audit":
            return {"audit_summary": "ok", "patches": []}
        if req.stage_name == "co_creation_integrate":
            return {"add_concepts": [], "add_propositions": [], "rephrase_edges": []}
        return {}

    return caller, calls


def test_agent_co_creation_annotates_user_terms_and_leaves_auto_gen_isolated() -> None:
    caller, _ = _make_mock_llm_caller(omit_terms_in_llm=False)
    agent = NovakConceptMapAgent(
        model="deepseek",
        pipeline_config=NovakPipelineConfig(max_critic_rounds=1, enable_fact_audit=True),
        llm_caller=caller,
    )

    # 1. Standard auto-generation (no collaborative_terms) has zero co-creation metadata/flags.
    auto_res = asyncio.run(agent.generate_graph("为什么地球上会有四季变化？", language="zh"))
    assert auto_res["success"] is True
    auto_spec = auto_res["spec"]
    assert "coCreation" not in auto_spec.get("novak_meta", {})
    assert not any(
        (node.get("data") or {}).get("coCreatedUserTerm") for node in auto_spec["nodes"]
    )

    # 2. Co-creation run marks matched concept & linking_phrase nodes for subtle highlight.
    collab_res = asyncio.run(
        agent.generate_graph(
            "为什么地球上会有四季变化？",
            language="zh",
            collaborative_terms=["地轴倾斜", "导致"],
        )
    )
    assert collab_res["success"] is True
    collab_spec = collab_res["spec"]
    co_meta = collab_spec["novak_meta"]["coCreation"]
    assert co_meta["enabled"] is True
    assert co_meta["coveredCount"] == 2
    assert co_meta["totalCount"] == 2

    highlighted_concepts = [
        n["text"]
        for n in collab_spec["nodes"]
        if n.get("type") != "linking_phrase" and (n.get("data") or {}).get("coCreatedUserTerm")
    ]
    highlighted_phrases = [
        n["text"]
        for n in collab_spec["nodes"]
        if n.get("type") == "linking_phrase" and (n.get("data") or {}).get("coCreatedUserTerm")
    ]
    assert "地轴倾斜" in highlighted_concepts
    assert "导致" in highlighted_phrases


def test_co_creation_fallback_guarantees_100_percent_coverage_when_llm_omits_terms() -> None:
    caller, _ = _make_mock_llm_caller(omit_terms_in_llm=True)
    result = asyncio.run(
        run_novak_co_creation_pipeline(
            "为什么地球上会有四季变化？",
            ["地轴倾斜", "导致"],
            llm_caller=caller,
            language="zh",
            config=NovakPipelineConfig(max_critic_rounds=1, enable_fact_audit=False),
        )
    )
    spec = result.compiled.canvas_spec
    co_meta = spec["novak_meta"]["coCreation"]
    assert co_meta["coveredCount"] == 2
    assert co_meta["totalCount"] == 2

    all_node_texts = [n["text"] for n in spec["nodes"]]
    assert any("地轴倾斜" in text for text in all_node_texts)
    assert any("导致" in text for text in all_node_texts)
    assert any(
        n["text"] == "地轴倾斜" and (n.get("data") or {}).get("coCreatedUserTerm")
        for n in spec["nodes"]
    )
    assert any(
        n["text"] == "导致" and (n.get("data") or {}).get("coCreatedUserTerm")
        for n in spec["nodes"]
    )
