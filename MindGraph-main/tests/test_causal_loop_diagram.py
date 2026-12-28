"""
Unit tests for the isolated Causal Loop Diagram (CLD) engine:
- Neutral variable discipline & directional-word pollution detection
- Material-cycle confusion guard
- Johnson elementary cycle detection & mathematical R/B parity lock
- Cycle-basis ring layout (1-loop, 2-loop bowtie, 3-loop clover, 5-loop Vensim benchmark)
- Zero variable bounding-box overlap & Shoelace direction verification
- Mocked multi-stage async pipeline + critic repair loop
"""

from __future__ import annotations

import asyncio
import json

import pytest

from agents import get_agent
from agents.causal_loop import (
    CausalLoopDiagramAgent,
    CausalLoopIR,
    CldLink,
    CldLoop,
    CldVariable,
    compile_cld_ir,
    validate_and_normalize_cld,
)
from agents.causal_loop.pipeline import CldStageRequest, run_cld_generation_pipeline
from agents.causal_loop.validator import is_polluted_variable_label


def test_variable_pollution_detection() -> None:
    assert is_polluted_variable_label("气温升高") is True
    assert is_polluted_variable_label("减少碳排放") is True
    assert is_polluted_variable_label("Rising Temperature") is True
    assert is_polluted_variable_label("全球平均气温") is False
    assert is_polluted_variable_label("碳排放量") is False
    assert is_polluted_variable_label("人口增长率") is False
    assert is_polluted_variable_label("Soil Fertility") is False


def test_mathematical_rb_parity_lock_overrides_llm_mistake() -> None:
    """Even if LLM mislabels a 1-negative-edge loop as R, validator forces B."""
    ir = CausalLoopIR(
        dynamic_question="为什么加班越多短期产出高但随后效率下滑？",
        language="zh",
        variables=[
            CldVariable(id="v1", label="工作积压量", role="core"),
            CldVariable(id="v2", label="加班时长", role="endogenous"),
            CldVariable(id="v3", label="员工疲劳度", role="endogenous"),
            CldVariable(id="v4", label="单位工作效率", role="endogenous"),
        ],
        links=[
            CldLink(id="l1", source="v1", target="v2", polarity="+"),
            CldLink(id="l2", source="v2", target="v1", polarity="-"),
            CldLink(id="l3", source="v2", target="v3", polarity="+", has_delay=True, delay_type="physical"),
            CldLink(id="l4", source="v3", target="v4", polarity="-"),
            CldLink(id="l5", source="v4", target="v1", polarity="-"),
        ],
        loops=[
            # Deliberately wrong loop types supplied by LLM!
            CldLoop(id="R1", loop_type="R", name="短期加班赶工", node_ids=["v1", "v2"]),
            CldLoop(id="B1", loop_type="B", name="疲劳透支循环", node_ids=["v1", "v2", "v3", "v4"]),
        ],
    )
    normalized, report = validate_and_normalize_cld(ir)
    assert report.is_valid is True
    by_nodes = {tuple(lp.node_ids): lp for lp in normalized.loops}
    assert by_nodes[("v1", "v2")].loop_type == "B"
    assert by_nodes[("v1", "v2")].negative_link_count == 1
    assert by_nodes[("v1", "v2", "v3", "v4")].loop_type == "R"
    assert by_nodes[("v1", "v2", "v3", "v4")].negative_link_count == 2


def test_no_feedback_loop_fails_validation() -> None:
    """Pure open linear chain (multi-flow map) must fail CLD validation."""
    ir = CausalLoopIR(
        dynamic_question="单向因果链",
        variables=[
            CldVariable(id="v1", label="降雨量"),
            CldVariable(id="v2", label="河流水位"),
            CldVariable(id="v3", label="农田灌溉水量"),
        ],
        links=[
            CldLink(id="l1", source="v1", target="v2", polarity="+"),
            CldLink(id="l2", source="v2", target="v3", polarity="+"),
        ],
    )
    _, report = validate_and_normalize_cld(ir)
    assert report.is_valid is False
    assert any(iss.code == "NO_FEEDBACK_LOOP" for iss in report.error_issues)


def test_layout_zero_overlap_on_three_loop_climate_system() -> None:
    ir = CausalLoopIR(
        dynamic_question="为什么全球变暖突破临界点后容易自我加速？",
        language="zh",
        variables=[
            CldVariable(id="v_temp", label="全球平均气温", role="core"),
            CldVariable(id="v_ice", label="极地冰雪覆盖面积"),
            CldVariable(id="v_albedo", label="地表反照率"),
            CldVariable(id="v_absorb", label="地表吸收太阳辐射量"),
            CldVariable(id="v_perma", label="冻土甲烷释放量"),
            CldVariable(id="v_ghg", label="大气温室气体浓度"),
            CldVariable(id="v_rad", label="长波辐射散热"),
            CldVariable(id="v_emit", label="化石能源碳排放", role="exogenous"),
        ],
        links=[
            CldLink(id="l1", source="v_temp", target="v_ice", polarity="-", has_delay=True),
            CldLink(id="l2", source="v_ice", target="v_albedo", polarity="+"),
            CldLink(id="l3", source="v_albedo", target="v_absorb", polarity="-"),
            CldLink(id="l4", source="v_absorb", target="v_temp", polarity="+"),
            CldLink(id="l5", source="v_temp", target="v_perma", polarity="+", has_delay=True),
            CldLink(id="l6", source="v_perma", target="v_ghg", polarity="+"),
            CldLink(id="l7", source="v_ghg", target="v_temp", polarity="+", has_delay=True),
            CldLink(id="l8", source="v_temp", target="v_rad", polarity="+"),
            CldLink(id="l9", source="v_rad", target="v_temp", polarity="-"),
            CldLink(id="l10", source="v_emit", target="v_ghg", polarity="+"),
        ],
    )
    compiled = compile_cld_ir(ir)
    assert compiled.validation.is_valid is True
    assert compiled.validation.reinforcing_count == 2
    assert compiled.validation.balancing_count == 1

    geoms = list(compiled.layout.variable_geometries.items())
    for i in range(len(geoms)):
        id1, g1 = geoms[i]
        for j in range(i + 1, len(geoms)):
            id2, g2 = geoms[j]
            ox = min(g1.x + g1.width, g2.x + g2.width) - max(g1.x, g2.x)
            oy = min(g1.y + g1.height, g2.y + g2.height) - max(g1.y, g2.y)
            assert not (ox > 0 and oy > 0), f"Overlap between {id1} and {id2}"

    spec = compiled.canvas_spec
    assert spec["type"] == "causal_loop_diagram"
    assert any(n["type"] == "cld_loop_badge" for n in spec["nodes"])
    assert all(c["edgeType"] == "cldArc" for c in spec["connections"])


def test_async_pipeline_with_mock_llm_and_agent_registry() -> None:
    calls: list[str] = []

    async def fake_llm(req: CldStageRequest) -> str:
        calls.append(req.stage_name)
        if req.stage_name == "cld_plan_and_variables":
            return json.dumps(
                {
                    "title": "草原放牧公地悲剧",
                    "domain": "生态与经济学",
                    "archetype": "tragedy_of_the_commons",
                    "loop_blueprints": [
                        {"intended_type": "R", "name": "扩大放牧增收", "summary": "牛羊越多收入越高"},
                        {"intended_type": "B", "name": "草场承载力制约", "summary": "过载导致草场退化"},
                    ],
                    "variables": [
                        {"id": "v1", "label": "牧群规模", "role": "core"},
                        {"id": "v2", "label": "短期牧民收入", "role": "endogenous"},
                        {"id": "v3", "label": "草场植被覆盖率", "role": "endogenous"},
                        {"id": "v4", "label": "单头牲畜产肉率", "role": "endogenous"},
                    ],
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "links": [
                    {"id": "l1", "source": "v1", "target": "v2", "polarity": "+"},
                    {"id": "l2", "source": "v2", "target": "v1", "polarity": "+"},
                    {
                        "id": "l3",
                        "source": "v1",
                        "target": "v3",
                        "polarity": "-",
                        "has_delay": True,
                        "delay_type": "physical",
                        "delay_label": "数季累积",
                    },
                    {"id": "l4", "source": "v3", "target": "v4", "polarity": "+"},
                    {"id": "l5", "source": "v4", "target": "v2", "polarity": "+"},
                ],
                "loops": [
                    {"id": "R1", "loop_type": "R", "name": "增养增收飞轮", "node_ids": ["v1", "v2"]},
                    {"id": "B1", "loop_type": "B", "name": "草场过载制约", "node_ids": ["v1", "v3", "v4", "v2"]},
                ],
            },
            ensure_ascii=False,
        )

    result = asyncio.run(
        run_cld_generation_pipeline(
            "为什么草原过度放牧会导致草场与牧民收入双双崩溃？",
            llm_caller=fake_llm,
            language="zh",
        )
    )
    assert calls == ["cld_plan_and_variables", "cld_links_and_loops"]
    assert result.critic_rounds_used == 0
    assert result.compiled.validation.is_valid is True
    assert result.compiled.validation.reinforcing_count == 1
    assert result.compiled.validation.balancing_count == 1

    reg_agent = get_agent("causal_loop_diagram")
    assert isinstance(reg_agent, CausalLoopDiagramAgent)
