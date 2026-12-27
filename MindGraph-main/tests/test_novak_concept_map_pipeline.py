"""
Unit tests for the M3 multi-stage Novak concept map LLM pipeline and agent.

Uses deterministic mock LLM callers (zero network dependency) to verify:
- 4-stage happy path + SSE progress event emission + MindGraph spec validity
- Validator-driven Stage 5 critic-refinement loop repairing real defects
- Anti-regression guard keeping the better IR when a critic pass degrades quality
- Label-to-ID resolution, duplicate concept merging, JSON retry, and error propagation
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from agents.core.generate_events import GenerateGraphEvent
from agents.novak_concept_map import (
    FocusBrief,
    LLMStageRequest,
    NovakConceptMapAgent,
    NovakPipelineConfig,
    SemanticAuditPatch,
    apply_semantic_audit_patches,
    sanitize_graph_ir,
    validate_novak_graph,
)
from agents.novak_concept_map.pipeline import (
    normalize_linking_phrase,
    preserve_user_focus_question,
)
from services.diagram.semantic_spec_validation import (
    is_canvas_persist_spec,
    validate_semantic_spec,
)
from services.infrastructure.http.error_handler import LLMContentFilterError


def _focus_payload_photosynthesis() -> dict[str, Any]:
    """Return a clean Stage 1 focus brief JSON for photosynthesis."""
    return {
        "original_query": "光合作用",
        "focus_question": "植物如何通过光合作用将光能转化为化学能？",
        "root_concept": "光合作用",
        "domain": "生物学",
        "target_grade": "high",
        "must_include_concepts": ["光合作用", "光反应", "碳反应", "卡尔文循环"],
        "subject_artifacts_hint": "标注关键能量载体 ATP 与 NADPH",
        "language": "zh",
        "branch_groups": [
            {"id": "light_reaction", "title": "光反应阶段", "scope": "捕光与能量转换"},
            {"id": "calvin_cycle", "title": "碳反应阶段", "scope": "碳固定与有机物合成"},
            {"id": "conditions", "title": "环境条件与实例", "scope": "影响因素与植物实例"},
        ],
    }


def _concepts_payload_photosynthesis() -> dict[str, Any]:
    """Return a clean Stage 2 ranked 14-concept pool for photosynthesis."""
    return {
        "branch_order": ["light_reaction", "calvin_cycle", "conditions"],
        "concepts": [
            {"id": "c1", "label": "光合作用", "level": 0, "branch_group": "root", "node_type": "concept"},
            {"id": "c2", "label": "光反应", "level": 1, "branch_group": "light_reaction", "node_type": "concept"},
            {"id": "c3", "label": "碳反应", "level": 1, "branch_group": "calvin_cycle", "node_type": "concept"},
            {"id": "c4", "label": "环境因子", "level": 1, "branch_group": "conditions", "node_type": "concept"},
            {"id": "c5", "label": "类囊体薄膜", "level": 2, "branch_group": "light_reaction", "node_type": "concept"},
            {"id": "c6", "label": "叶绿素", "level": 2, "branch_group": "light_reaction", "node_type": "concept"},
            {"id": "c7", "label": "叶绿体基质", "level": 2, "branch_group": "calvin_cycle", "node_type": "concept"},
            {"id": "c8", "label": "二氧化碳", "level": 2, "branch_group": "calvin_cycle", "node_type": "concept"},
            {"id": "c9", "label": "光照强度", "level": 2, "branch_group": "conditions", "node_type": "concept"},
            {"id": "c10", "label": "ATP与NADPH", "level": 3, "branch_group": "light_reaction", "node_type": "concept"},
            {"id": "c11", "label": "氧气", "level": 3, "branch_group": "light_reaction", "node_type": "concept"},
            {"id": "c12", "label": "卡尔文循环", "level": 3, "branch_group": "calvin_cycle", "node_type": "concept"},
            {"id": "c13", "label": "葡萄糖", "level": 4, "branch_group": "calvin_cycle", "node_type": "concept"},
            {"id": "c14", "label": "菠菜叶肉细胞", "level": 3, "branch_group": "conditions", "node_type": "example"},
        ],
        "parking_lot": ["光呼吸", "水光解", "气孔开闭"],
    }


def _backbone_payload_photosynthesis() -> dict[str, Any]:
    """Return a clean Stage 3 top-down DAG backbone covering all 14 concepts."""
    return {
        "propositions": [
            {"from_concept": "c1", "linking_phrase": "包含阶段", "to_concept": "c2", "proposition_type": "static"},
            {"from_concept": "c1", "linking_phrase": "包含阶段", "to_concept": "c3", "proposition_type": "static"},
            {"from_concept": "c1", "linking_phrase": "受限于", "to_concept": "c4", "proposition_type": "dynamic"},
            {"from_concept": "c2", "linking_phrase": "发生于", "to_concept": "c5", "proposition_type": "static"},
            {"from_concept": "c2", "linking_phrase": "依赖捕获光能的", "to_concept": "c6", "proposition_type": "dynamic"},
            {"from_concept": "c5", "linking_phrase": "生成", "to_concept": "c10", "proposition_type": "dynamic"},
            {"from_concept": "c6", "linking_phrase": "驱动水分解产生", "to_concept": "c11", "proposition_type": "dynamic"},
            {"from_concept": "c3", "linking_phrase": "发生于", "to_concept": "c7", "proposition_type": "static"},
            {"from_concept": "c3", "linking_phrase": "固定吸收", "to_concept": "c8", "proposition_type": "dynamic"},
            {"from_concept": "c7", "linking_phrase": "运行", "to_concept": "c12", "proposition_type": "dynamic"},
            {"from_concept": "c8", "linking_phrase": "进入", "to_concept": "c12", "proposition_type": "dynamic"},
            {"from_concept": "c12", "linking_phrase": "合成", "to_concept": "c13", "proposition_type": "dynamic"},
            {"from_concept": "c4", "linking_phrase": "包括核心参数", "to_concept": "c9", "proposition_type": "static"},
            {"from_concept": "c9", "linking_phrase": "典型体现于", "to_concept": "c14", "proposition_type": "static"},
        ]
    }


def _cross_links_payload_photosynthesis() -> dict[str, Any]:
    """Return Stage 4 cross-branch links connecting light_reaction, calvin_cycle, and conditions."""
    return {
        "cross_links": [
            {
                "from_concept": "c10",
                "linking_phrase": "提供能量驱动",
                "to_concept": "c12",
                "proposition_type": "dynamic",
                "rationale": "ATP与NADPH是卡尔文循环还原三碳化合物的直接能量来源",
            },
            {
                "from_concept": "c9",
                "linking_phrase": "直接调控",
                "to_concept": "c2",
                "proposition_type": "dynamic",
                "rationale": "光照强度直接决定光反应速率",
            },
        ]
    }


def _fact_audit_clean_payload() -> dict[str, Any]:
    """Return a clean Stage 5a diff-only fact-audit response with zero patches."""
    return {
        "passed": True,
        "audit_summary": "未发现学科事实、因果倒置或学段硬伤",
        "patches": [],
    }


@pytest.mark.asyncio
async def test_novak_agent_happy_path_emits_progress_and_valid_canvas_spec() -> None:
    """Valid 4-stage LLM responses run lightweight Stage 5a fact audit without full critic churn."""
    stage_responses: dict[str, dict[str, Any]] = {
        "focus_analyzer": _focus_payload_photosynthesis(),
        "parking_lot": _concepts_payload_photosynthesis(),
        "backbone": _backbone_payload_photosynthesis(),
        "cross_links": _cross_links_payload_photosynthesis(),
        "semantic_fact_audit": _fact_audit_clean_payload(),
    }
    called_stages: list[str] = []
    emitted_events: list[GenerateGraphEvent] = []

    async def fake_llm(request: LLMStageRequest) -> str:
        called_stages.append(request.stage_name)
        return json.dumps(stage_responses[request.stage_name], ensure_ascii=False)

    async def capture_event(event: GenerateGraphEvent) -> None:
        emitted_events.append(event)

    agent = NovakConceptMapAgent(model="deepseek", llm_caller=fake_llm)
    result = await agent.generate_graph(
        "光合作用",
        language="zh",
        event_emit=capture_event,
    )

    assert result["success"] is True
    assert "warning" not in result
    assert called_stages == [
        "focus_analyzer",
        "parking_lot",
        "backbone",
        "cross_links",
        "semantic_fact_audit",
    ]

    spec = result["spec"]
    assert is_canvas_persist_spec(spec) is True
    ok, issues, normalized = validate_semantic_spec("concept_map", spec)
    assert ok is True
    assert not issues
    assert normalized == "concept_map"
    assert spec["focus_question"] == "光合作用"
    assert spec["topic"] == "焦点问题：光合作用"
    assert spec["novak_meta"]["originalQuery"] == "光合作用"
    assert spec["novak_meta"]["isValid"] is True
    assert spec["novak_meta"]["criticRoundsUsed"] == 0
    assert spec["novak_meta"]["factAuditRan"] is True
    assert spec["novak_meta"]["factAuditPatchCount"] == 0
    assert spec["novak_meta"]["targetGrade"] == "high"
    assert spec["novak_meta"]["metrics"]["topology_class"] == "Net"
    assert spec["novak_meta"]["score"]["total_score"] >= 45

    progress_stages = [ev.extra.get("stage") for ev in emitted_events if ev.event == "progress"]
    assert progress_stages == [
        "focus_analyzer",
        "parking_lot",
        "backbone",
        "cross_links",
        "semantic_fact_audit",
        "compile_layout",
    ]


@pytest.mark.asyncio
async def test_critic_refine_loop_repairs_orphan_banned_phrase_and_level_reversal() -> None:
    """When Stage 3/4 outputs defects, Stage 5 receives validator diagnostics and repairs them."""
    broken_backbone = _backbone_payload_photosynthesis()
    # Introduce three real defects:
    # 1. Remove c14's incoming edge -> DISCONNECTED_GRAPH
    broken_backbone["propositions"] = [
        prop for prop in broken_backbone["propositions"] if prop["to_concept"] != "c14"
    ]
    # 2. Replace a linking phrase with banned vague word -> BANNED_LINKING_PHRASE
    broken_backbone["propositions"][0]["linking_phrase"] = "有关"
    # 3. Add a backbone level reversal (L3 -> L1) -> BACKBONE_LEVEL_REVERSAL
    broken_backbone["propositions"].append(
        {"from_concept": "c10", "linking_phrase": "回流至", "to_concept": "c2", "proposition_type": "dynamic"}
    )

    repaired_propositions = [
        *_backbone_payload_photosynthesis()["propositions"],
        *[
            {**item, "is_cross_link": True}
            for item in _cross_links_payload_photosynthesis()["cross_links"]
        ],
    ]
    captured_critic_prompt = ""

    async def fake_llm(request: LLMStageRequest) -> str:
        nonlocal captured_critic_prompt
        if request.stage_name == "focus_analyzer":
            return json.dumps(_focus_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "parking_lot":
            return json.dumps(_concepts_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "backbone":
            return json.dumps(broken_backbone, ensure_ascii=False)
        if request.stage_name == "cross_links":
            return json.dumps(_cross_links_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "critic_refine_r1":
            captured_critic_prompt = request.prompt
            return json.dumps(
                {
                    "branch_order": ["light_reaction", "calvin_cycle", "conditions"],
                    "concepts": _concepts_payload_photosynthesis()["concepts"],
                    "propositions": repaired_propositions,
                    "parking_lot": ["光呼吸"],
                    "repair_summary": "重新接入孤立节点c14，替换禁用词，移除骨干回指环。",
                },
                ensure_ascii=False,
            )
        if request.stage_name == "semantic_fact_audit":
            return json.dumps(_fact_audit_clean_payload(), ensure_ascii=False)
        raise AssertionError(f"Unexpected stage {request.stage_name}")

    agent = NovakConceptMapAgent(model="deepseek", llm_caller=fake_llm)
    result = await agent.generate_graph("光合作用", language="zh")

    assert result["success"] is True
    assert "DISCONNECTED_GRAPH" in captured_critic_prompt
    assert "BANNED_LINKING_PHRASE" in captured_critic_prompt
    assert "BACKBONE_LEVEL_REVERSAL" in captured_critic_prompt
    assert result["spec"]["novak_meta"]["isValid"] is True
    assert result["spec"]["novak_meta"]["criticRoundsUsed"] == 1
    assert result["spec"]["novak_meta"]["factAuditRan"] is True
    assert len(result["spec"]["novak_meta"]["repairSummaries"]) == 1


@pytest.mark.asyncio
async def test_critic_anti_regression_retains_stronger_candidate() -> None:
    """If a critic round degrades graph quality, the pipeline retains the stronger prior IR."""
    # Trigger a warning (no cross-links) so critic runs, then have critic return a broken Spoke.
    async def fake_llm(request: LLMStageRequest) -> str:
        if request.stage_name == "focus_analyzer":
            return json.dumps(_focus_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "parking_lot":
            return json.dumps(_concepts_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "backbone":
            return json.dumps(_backbone_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "cross_links":
            return json.dumps({"cross_links": []}, ensure_ascii=False)
        return json.dumps(
            {
                "concepts": [
                    {"id": "c1", "label": "光合作用", "level": 0, "branch_group": "root"},
                    {"id": "c2", "label": "光反应", "level": 1, "branch_group": "a"},
                ],
                "propositions": [
                    {"from_concept": "c1", "linking_phrase": "包含", "to_concept": "c2"},
                ],
                "repair_summary": "accidental collapse",
            },
            ensure_ascii=False,
        )

    config = NovakPipelineConfig(max_critic_rounds=1)
    agent = NovakConceptMapAgent(model="deepseek", pipeline_config=config, llm_caller=fake_llm)
    result = await agent.generate_graph("光合作用", language="zh")

    assert result["success"] is True
    assert result["spec"]["novak_meta"]["isValid"] is True
    assert result["spec"]["novak_meta"]["metrics"]["concept_count"] == 14


def test_sanitize_graph_ir_resolves_label_endpoints_and_deduplicates_concepts() -> None:
    """sanitize_graph_ir merges duplicate labels, resolves label endpoints, and enforces single root."""
    brief = FocusBrief(
        original_query="光合作用",
        focus_question="光合作用如何发生？",
        root_concept="光合作用",
        branch_groups=["light", "dark"],
        language="zh",
    )
    ir = sanitize_graph_ir(
        brief,
        raw_concepts=[
            {"id": "c1", "label": "光合作用。", "level": 0, "branch_group": "root"},
            {"id": "c2", "label": "光反应", "level": 0, "branch_group": "root"},
            {"id": "c3", "label": "光反应", "level": 1, "branch_group": "light"},
            {"id": "c4", "label": "碳反应", "level": 1, "branch_group": "dark"},
        ],
        raw_propositions=[
            {"from_concept": "光合作用", "linking_phrase": "包含", "to_concept": "c3"},
            {"from_concept": "c3", "linking_phrase": "供能给", "to_concept": "碳反应"},
        ],
    )

    assert len(ir.concepts) == 3
    assert ir.concepts[0].label == "光合作用"
    assert sum(1 for c in ir.concepts if c.level == 0) == 1
    assert ir.propositions[0].from_concept == "c1"
    assert ir.propositions[0].to_concept == "c2"
    assert ir.propositions[1].from_concept == "c2"
    assert ir.propositions[1].to_concept == "c4"


@pytest.mark.asyncio
async def test_json_retry_passthrough_errors_and_cancellation() -> None:
    """Pipeline retries malformed JSON once, propagates content-filter errors, and honors cancel_event."""
    attempts = 0

    async def flaky_llm(request: LLMStageRequest) -> str:
        nonlocal attempts
        if request.stage_name == "focus_analyzer":
            attempts += 1
            if attempts == 1:
                return "Here is my thinking without valid JSON!"
            return json.dumps(_focus_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "parking_lot":
            return json.dumps(_concepts_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "backbone":
            return json.dumps(_backbone_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "cross_links":
            return json.dumps(_cross_links_payload_photosynthesis(), ensure_ascii=False)
        return json.dumps(_fact_audit_clean_payload(), ensure_ascii=False)

    agent = NovakConceptMapAgent(model="deepseek", llm_caller=flaky_llm)
    recovered = await agent.generate_graph("光合作用", language="zh")
    assert recovered["success"] is True
    assert attempts == 2

    async def filter_llm(_request: LLMStageRequest) -> str:
        raise LLMContentFilterError("blocked by safety filter")

    filter_agent = NovakConceptMapAgent(model="deepseek", llm_caller=filter_llm)
    with pytest.raises(LLMContentFilterError):
        await filter_agent.generate_graph("光合作用", language="zh")

    cancel_event = asyncio.Event()
    cancel_event.set()
    with pytest.raises(asyncio.CancelledError):
        await agent.generate_graph("光合作用", language="zh", cancel_event=cancel_event)


@pytest.mark.asyncio
async def test_semantic_fact_audit_applies_safe_patches_and_rolls_back_unsafe_ones() -> None:
    """Stage 5a applies valid factual/causal patches and atomically rolls back unsafe mutations."""
    brief = FocusBrief(
        original_query="光合作用",
        focus_question="植物如何通过光合作用将光能转化为化学能？",
        root_concept="光合作用",
        branch_groups=["light_reaction", "calvin_cycle", "conditions"],
        language="zh",
        domain="生物学",
        target_grade="high",
        must_include_concepts=["光合作用", "光反应", "碳反应", "卡尔文循环"],
    )
    raw_props = [
        *_backbone_payload_photosynthesis()["propositions"],
        *[
            {**item, "is_cross_link": True}
            for item in _cross_links_payload_photosynthesis()["cross_links"]
        ],
    ]
    # Inject a causal inversion on edge 3 ("c1 --驱动--> c4") to be fixed by rephrase_edge.
    raw_props[2] = {
        "from_concept": "c1",
        "linking_phrase": "驱动",
        "to_concept": "c4",
        "proposition_type": "dynamic",
    }
    base_ir = sanitize_graph_ir(
        brief,
        _concepts_payload_photosynthesis()["concepts"],
        raw_props,
        raw_branch_order=["light_reaction", "calvin_cycle", "conditions"],
    )
    base_report = validate_novak_graph(base_ir)
    assert base_report.is_valid is True

    patches = [
        # Valid 1: fix causal inversion via rephrase_edge
        SemanticAuditPatch(
            op="rephrase_edge",
            edge_index=3,
            from_concept="c1",
            to_concept="c4",
            new_linking_phrase="受控于",
            proposition_type="dynamic",
            reason="修正因果倒置",
        ),
        # Valid 2: rename a non-required concept cleanly
        SemanticAuditPatch(
            op="rename_concept",
            concept_id="c6",
            new_label="光合色素",
            reason="更贴合课标表述",
        ),
        # Valid 2b: reparent an edge via rephrase_edge + new_from_concept (c9 -> c14 becomes c4 -> c14)
        SemanticAuditPatch(
            op="rephrase_edge",
            edge_index=14,
            from_concept="c9",
            to_concept="c14",
            new_from_concept="c4",
            new_linking_phrase="体现于",
            proposition_type="static",
            reason="调整归属到更上层概念",
        ),
        # Valid 3: delete one of two cross-links (leaves 1 valid cross-link)
        SemanticAuditPatch(
            op="delete_edge",
            edge_index=16,
            from_concept="c9",
            to_concept="c2",
            reason="删除多余跨链",
        ),
        # Unsafe 1: delete the LAST remaining cross-link -> triggers TOO_FEW_CROSS_LINKS -> rollback!
        SemanticAuditPatch(
            op="delete_edge",
            edge_index=15,
            from_concept="c10",
            to_concept="c12",
            reason="尝试删掉最后一条跨链",
        ),
        # Unsafe 2: delete a backbone edge -> ignored!
        SemanticAuditPatch(
            op="delete_edge",
            edge_index=1,
            from_concept="c1",
            to_concept="c2",
            reason="非法删骨干边",
        ),
        # Unsafe 3: rename a must-include concept away -> triggers MISSING_FOCUS_KEY_CONCEPT -> rollback!
        SemanticAuditPatch(
            op="rename_concept",
            concept_id="c12",
            new_label="碳固定途径",
            reason="试图抹掉必含核心词卡尔文循环",
        ),
    ]

    patched_ir, patched_report, applied = apply_semantic_audit_patches(
        base_ir,
        base_report,
        patches,
        validator_config=NovakPipelineConfig().validator_config,
    )
    assert patched_report.is_valid is True
    assert len(applied) == 4
    assert patched_ir.propositions[2].linking_phrase == "受控于"
    assert patched_ir.propositions[13].from_concept == "c4"
    assert patched_ir.propositions[13].linking_phrase == "体现于"
    assert next(c for c in patched_ir.concepts if c.id == "c6").label == "光合色素"
    # Last cross-link c10 -> c12 was preserved, backbone c1 -> c2 preserved, 卡尔文循环 preserved!
    assert any(p.from_concept == "c10" and p.to_concept == "c12" for p in patched_ir.propositions)
    assert any(p.from_concept == "c1" and p.to_concept == "c2" for p in patched_ir.propositions)
    assert next(c for c in patched_ir.concepts if c.id == "c12").label == "卡尔文循环"


@pytest.mark.asyncio
async def test_fact_audit_json_failure_gracefully_retains_validated_ir() -> None:
    """If Stage 5a returns malformed JSON, generation still succeeds with the validated IR."""

    async def broken_audit_llm(request: LLMStageRequest) -> str:
        if request.stage_name == "focus_analyzer":
            return json.dumps(_focus_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "parking_lot":
            return json.dumps(_concepts_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "backbone":
            return json.dumps(_backbone_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "cross_links":
            return json.dumps(_cross_links_payload_photosynthesis(), ensure_ascii=False)
        return "NOT VALID JSON AT ALL"

    agent = NovakConceptMapAgent(model="deepseek", llm_caller=broken_audit_llm)
    result = await agent.generate_graph("光合作用", language="zh")
    assert result["success"] is True
    assert result["spec"]["novak_meta"]["isValid"] is True
    assert result["spec"]["novak_meta"]["factAuditRan"] is False


def test_normalize_linking_phrase_inserts_missing_chinese_preposition_ellipsis() -> None:
    """Missing object slots in Chinese prepositional frames get standard '……' without false positives."""
    # Exact broken patterns observed on generated concept maps
    assert normalize_linking_phrase("为确立提供思想基础") == "为……确立提供思想基础"
    assert normalize_linking_phrase("为确立提供制度前提") == "为……确立提供制度前提"
    assert normalize_linking_phrase("为提供社会基础") == "为……提供社会基础"
    assert normalize_linking_phrase("为发展创造条件") == "为……发展创造条件"
    assert normalize_linking_phrase("由主导") == "由……主导"
    assert normalize_linking_phrase("由激化") == "由……激化"
    assert normalize_linking_phrase("对产生影响") == "对……产生影响"
    assert normalize_linking_phrase("给带来影响") == "给……带来影响"
    assert normalize_linking_phrase("向输送能量") == "向……输送能量"
    assert normalize_linking_phrase("把转化为") == "把……转化为"

    # Normalize ASCII ellipsis in Chinese phrases to standard '……'
    assert normalize_linking_phrase("为...提供条件") == "为……提供条件"
    assert normalize_linking_phrase("由…决定") == "由……决定"
    assert normalize_linking_phrase("为……提供外部条件") == "为……提供外部条件"

    # Zero false positives on valid Chinese and English linking phrases
    assert normalize_linking_phrase("为了") == "为了"
    assert normalize_linking_phrase("作为") == "作为"
    assert normalize_linking_phrase("表现为") == "表现为"
    assert normalize_linking_phrase("转化为") == "转化为"
    assert normalize_linking_phrase("由于") == "由于"
    assert normalize_linking_phrase("对应") == "对应"
    assert normalize_linking_phrase("给予") == "给予"
    assert normalize_linking_phrase("提供能量给") == "提供能量给"
    assert normalize_linking_phrase("为民族资本主义发展创造条件") == "为民族资本主义发展创造条件"
    assert normalize_linking_phrase("e.g.") == "e.g."
    assert normalize_linking_phrase("is determined by") == "is determined by"


def test_preserve_user_focus_question_keeps_wording_and_strips_only_wrappers() -> None:
    """User wording and punctuation stay verbatim while duplicate prefixes and router suffixes strip."""
    assert preserve_user_focus_question("初中物理电路答题的解题思路") == "初中物理电路答题的解题思路"
    assert preserve_user_focus_question("  面向初中生的电路分析  ") == "面向初中生的电路分析"
    assert preserve_user_focus_question("为什么地球上会有四季变化？") == "为什么地球上会有四季变化？"
    assert preserve_user_focus_question("焦点问题：辛亥革命的历史意义") == "辛亥革命的历史意义"
    assert preserve_user_focus_question("焦点问题: 光合作用") == "光合作用"
    assert (
        preserve_user_focus_question("Focus question: How does photosynthesis work?")
        == "How does photosynthesis work?"
    )
    assert (
        preserve_user_focus_question(
            "光合作用\n\n【用户要求】\n请按「小学」专业程度生成内容。\n深度：不要原理、分类框架或因果链。"
        )
        == "光合作用"
    )
    assert (
        preserve_user_focus_question(
            "Photosynthesis\n\nUser requirements:\nWrite this content for a primary-school classroom."
        )
        == "Photosynthesis"
    )


@pytest.mark.asyncio
async def test_focus_question_preserves_verbatim_user_input_and_propagates_downstream() -> None:
    """Even if Stage-1 LLM rewrites focus_question, the user's exact input stays locked end-to-end."""
    user_input = "初中物理电路答题的解题思路"
    rewritten_by_llm = "初中物理电路题如何依据电路结构、电学规律与已知条件，系统地选择公式并完成求解？"
    focus_payload = {
        **_focus_payload_photosynthesis(),
        "original_query": user_input,
        "focus_question": rewritten_by_llm,
    }
    captured_prompts: dict[str, str] = {}

    async def fake_llm(request: LLMStageRequest) -> str:
        captured_prompts[request.stage_name] = request.prompt
        if request.stage_name == "focus_analyzer":
            return json.dumps(focus_payload, ensure_ascii=False)
        if request.stage_name == "parking_lot":
            return json.dumps(_concepts_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "backbone":
            return json.dumps(_backbone_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "cross_links":
            return json.dumps(_cross_links_payload_photosynthesis(), ensure_ascii=False)
        if request.stage_name == "semantic_fact_audit":
            return json.dumps(_fact_audit_clean_payload(), ensure_ascii=False)
        raise AssertionError(f"Unexpected stage {request.stage_name}")

    agent = NovakConceptMapAgent(model="deepseek", llm_caller=fake_llm)
    result = await agent.generate_graph(user_input, language="zh")

    assert result["success"] is True
    assert agent.last_pipeline_result is not None
    assert agent.last_pipeline_result.focus_brief.focus_question == user_input
    assert agent.last_pipeline_result.graph_ir.focus_question == user_input

    spec = result["spec"]
    assert spec["focus_question"] == user_input
    assert spec["topic"] == f"焦点问题：{user_input}"
    focus_node = next(n for n in spec["nodes"] if n["id"] == "focus-question")
    assert focus_node["text"] == f"焦点问题：{user_input}"

    for stage in ("parking_lot", "backbone", "cross_links", "semantic_fact_audit"):
        assert f"焦点问题：{user_input}" in captured_prompts[stage]
        assert rewritten_by_llm not in captured_prompts[stage]


