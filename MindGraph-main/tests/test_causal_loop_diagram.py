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
from agents.causal_loop.validator import (
    enforce_canonical_loop_closure,
    is_polluted_variable_label,
)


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


def test_user_specified_ignored_without_collaborative_terms() -> None:
    """Variables mentioned only in dynamic_question must NOT get user_specified=True when no required terms were provided."""

    async def fake_llm(req: CldStageRequest) -> str:
        if req.stage_name == "cld_plan_and_variables":
            return json.dumps(
                {
                    "title": "短视频与专注力循环",
                    "domain": "心理学",
                    "archetype": "fixes_that_fail",
                    "loop_blueprints": [
                        {"intended_type": "B", "name": "短期情绪缓解", "summary": "刷视频短期缓解焦虑"},
                        {"intended_type": "R", "name": "专注力损耗循环", "summary": "长期透支专注力加重焦虑"},
                    ],
                    "variables": [
                        {"id": "v1", "label": "短视频使用时长", "role": "core", "user_specified": True},
                        {"id": "v2", "label": "专注力水平", "role": "endogenous", "user_specified": True},
                        {"id": "v3", "label": "焦虑水平", "role": "endogenous", "user_specified": True},
                    ],
                },
                ensure_ascii=False,
            )
        return json.dumps(
            {
                "links": [
                    {"id": "l1", "source": "v3", "target": "v1", "polarity": "+"},
                    {"id": "l2", "source": "v1", "target": "v3", "polarity": "-"},
                    {"id": "l3", "source": "v1", "target": "v2", "polarity": "-", "has_delay": True},
                    {"id": "l4", "source": "v2", "target": "v3", "polarity": "-"},
                ],
                "loops": [
                    {"id": "B1", "loop_type": "B", "name": "短期缓解", "node_ids": ["v3", "v1"]},
                    {"id": "R1", "loop_type": "R", "name": "专注力损耗", "node_ids": ["v3", "v1", "v2"]},
                ],
            },
            ensure_ascii=False,
        )

    # Without collaborative_terms -> NO node should be marked user_specified.
    res_no_terms = asyncio.run(
        run_cld_generation_pipeline(
            "为什么越刷短视频越容易陷入专注力下降与焦虑循环？",
            llm_caller=fake_llm,
            language="zh",
        )
    )
    assert all(not v.user_specified for v in res_no_terms.compiled.ir.variables)
    assert all(
        not n.get("data", {}).get("userSpecified")
        for n in res_no_terms.compiled.canvas_spec["nodes"]
        if n.get("type") == "cld_variable"
    )

    # With explicit collaborative_terms -> ONLY matching variable(s) get user_specified=True.
    res_with_terms = asyncio.run(
        run_cld_generation_pipeline(
            "为什么越刷短视频越容易陷入专注力下降与焦虑循环？",
            collaborative_terms=["专注力"],
            llm_caller=fake_llm,
            language="zh",
        )
    )
    by_id = {v.id: v.user_specified for v in res_with_terms.compiled.ir.variables}
    assert by_id == {"v1": False, "v2": True, "v3": False}


def test_loop_polarity_name_conflict_sanitization_and_error_gate() -> None:
    """Contradictory loop names (e.g. a balancing loop called '刷屏焦虑增强环') trigger Critic error and sanitize."""
    ir = CausalLoopIR(
        dynamic_question="为什么刷短视频会短期缓解焦虑但长期削弱专注力？",
        language="zh",
        variables=[
            CldVariable(id="v1", label="短视频使用时长", role="core"),
            CldVariable(id="v2", label="即时情绪缓解", role="endogenous"),
            CldVariable(id="v3", label="焦虑水平", role="endogenous"),
        ],
        links=[
            CldLink(id="l1", source="v3", target="v1", polarity="+"),
            CldLink(id="l2", source="v1", target="v2", polarity="+"),
            CldLink(id="l3", source="v2", target="v3", polarity="-"),
        ],
        loops=[
            # 1 negative link => mathematically B, yet named '增强环'
            CldLoop(id="B1", loop_type="B", name="刷屏焦虑增强环", node_ids=["v1", "v2", "v3"]),
        ],
    )
    normalized, report = validate_and_normalize_cld(ir)
    assert any(iss.code == "LOOP_POLARITY_NAME_CONFLICT" and iss.severity == "error" for iss in report.issues)
    assert len(normalized.loops) == 1
    assert normalized.loops[0].loop_type == "B"
    assert "增强" not in normalized.loops[0].name


def test_semantic_fallback_loop_name_and_compact_delay_label() -> None:
    """Unnamed detected loops get semantic names (never '调节反馈1') and verbose delay labels compact to <=5 CJK chars."""
    ir = CausalLoopIR(
        dynamic_question="草原鹿群与植被动态",
        language="zh",
        variables=[
            CldVariable(id="v1", label="鹿群数量", role="core"),
            CldVariable(id="v2", label="草场植被量", role="endogenous"),
            CldVariable(id="v3", label="鹿群死亡率", role="endogenous"),
        ],
        links=[
            CldLink(
                id="l1",
                source="v1",
                target="v2",
                polarity="-",
                has_delay=True,
                delay_type="physical",
                delay_label="数月到数年缓慢累积",
            ),
            CldLink(id="l2", source="v2", target="v3", polarity="-"),
            CldLink(id="l3", source="v3", target="v1", polarity="-"),
        ],
        loops=[],
    )
    normalized, report = validate_and_normalize_cld(ir)
    assert report.is_valid is True
    assert len(normalized.loops) == 1
    assert not normalized.loops[0].name.startswith(("调节反馈", "增强反馈"))
    delayed = next(lk for lk in normalized.links if lk.has_delay)
    assert 0 < len(delayed.delay_label) <= 5


def test_cld_layout_emits_collision_free_edge_hints_and_wide_banner() -> None:
    """Compiled canvas_spec emits cldLayout hints on every connection and keeps banner width within 700px."""
    ir = CausalLoopIR(
        dynamic_question="合成氨可逆反应体系中，温度、压强与产物浓度变化如何通过勒夏特列原理自我削弱外界扰动？",
        language="zh",
        variables=[
            CldVariable(id="v1", label="氨浓度", role="core"),
            CldVariable(id="v2", label="正反应速率"),
            CldVariable(id="v3", label="反应物浓度"),
            CldVariable(id="v4", label="逆反应速率"),
            CldVariable(id="v5", label="体系温度", role="exogenous"),
        ],
        links=[
            CldLink(id="l1", source="v2", target="v1", polarity="+", has_delay=True, delay_label="分钟累积"),
            CldLink(id="l2", source="v1", target="v3", polarity="-"),
            CldLink(id="l3", source="v3", target="v2", polarity="+"),
            CldLink(id="l4", source="v1", target="v4", polarity="+"),
            CldLink(id="l5", source="v4", target="v1", polarity="-", has_delay=True, delay_label="分钟消耗"),
            CldLink(id="l6", source="v5", target="v4", polarity="+"),
        ],
        loops=[
            CldLoop(id="B1", loop_type="B", name="氨浓度-反应物调节环", node_ids=["v1", "v3", "v2"]),
            CldLoop(id="B2", loop_type="B", name="氨积累促逆消耗环", node_ids=["v1", "v4"]),
        ],
    )
    compiled = compile_cld_ir(ir)
    spec = compiled.canvas_spec
    topic = next(n for n in spec["nodes"] if n["type"] == "topic")
    assert 300 <= topic["style"]["width"] <= 700
    assert len(spec["connections"]) == 6
    for conn in spec["connections"]:
        hints = conn.get("cldLayout")
        assert isinstance(hints, dict)
        assert 0.15 <= hints["polarityT"] <= 0.85
        assert hints["polaritySide"] in (-1, 1)
        assert "sourcePortOffset" in hints and "targetPortOffset" in hints


def test_excessive_exogenous_and_dense_link_gates() -> None:
    """Graphs with >2 exogenous drivers or >16 links fail validation so Critic actively prunes them."""
    ir = CausalLoopIR(
        dynamic_question="外生过多校验",
        language="zh",
        variables=[
            CldVariable(id="v1", label="核心量", role="core"),
            CldVariable(id="v2", label="内生量", role="endogenous"),
            CldVariable(id="e1", label="外生一", role="exogenous"),
            CldVariable(id="e2", label="外生二", role="exogenous"),
            CldVariable(id="e3", label="外生三", role="exogenous"),
        ],
        links=[
            CldLink(id="l1", source="v1", target="v2", polarity="+"),
            CldLink(id="l2", source="v2", target="v1", polarity="-"),
            CldLink(id="l3", source="e1", target="v1", polarity="+"),
            CldLink(id="l4", source="e2", target="v1", polarity="+"),
            CldLink(id="l5", source="e3", target="v2", polarity="-"),
        ],
    )
    _, report = validate_and_normalize_cld(ir)
    assert report.is_valid is False
    assert any(iss.code == "EXCESSIVE_EXOGENOUS" for iss in report.error_issues)


def test_unowned_internal_chord_and_dead_end_detection_and_closure() -> None:
    """Spurious internal shortcut chords & dead-end sinks fail validation and are safely pruned while keeping exogenous inputs."""
    ir = CausalLoopIR(
        dynamic_question="为什么草原过度放牧会导致草场与牧民收入崩溃？",
        language="zh",
        variables=[
            CldVariable(id="v_herd", label="牲畜存栏量", role="core"),
            CldVariable(id="v_graze", label="放牧强度"),
            CldVariable(id="v_deg", label="草场退化程度"),
            CldVariable(id="v_cost", label="单位牲畜饲养成本"),
            CldVariable(id="v_inc", label="牧民收入"),
            CldVariable(id="v_bio", label="草场生物量"),
            CldVariable(id="v_reg", label="牧草再生速率"),
            CldVariable(id="v_rule", label="草场公共产权约束强度", role="exogenous"),
            CldVariable(id="v_sink", label="地方财政赤字"),  # dead-end tail node
        ],
        links=[
            # Exogenous valid input
            CldLink(id="l_ex", source="v_rule", target="v_graze", polarity="-"),
            # B1: graze -> deg -> cost -> inc -> herd -> graze
            CldLink(id="l1", source="v_graze", target="v_deg", polarity="+", has_delay=True, delay_label="多年累积"),
            CldLink(id="l2", source="v_deg", target="v_cost", polarity="+"),
            CldLink(id="l3", source="v_cost", target="v_inc", polarity="-"),
            CldLink(id="l4", source="v_inc", target="v_herd", polarity="+", has_delay=True, delay_label="数季滞后"),
            CldLink(id="l5", source="v_herd", target="v_graze", polarity="+"),
            # B2: graze -> bio -> inc -> herd -> graze
            CldLink(id="l6", source="v_graze", target="v_bio", polarity="-"),
            CldLink(id="l7", source="v_bio", target="v_inc", polarity="+"),
            # R1: bio -> reg -> bio
            CldLink(id="l8", source="v_bio", target="v_reg", polarity="+", has_delay=True, delay_label="生长季滞后"),
            CldLink(id="l9", source="v_reg", target="v_bio", polarity="+"),
            # Spurious internal shortcut chord (NOT in any of the 3 named loops)
            CldLink(id="l_chord", source="v_deg", target="v_herd", polarity="+"),
            # Dead-end tail link
            CldLink(id="l_tail", source="v_inc", target="v_sink", polarity="-"),
        ],
        loops=[
            CldLoop(id="B1", loop_type="B", name="退化成本侵蚀环", node_ids=["v_graze", "v_deg", "v_cost", "v_inc", "v_herd"]),
            CldLoop(id="B2", loop_type="B", name="草场承载制约环", node_ids=["v_graze", "v_bio", "v_inc", "v_herd"]),
            CldLoop(id="R1", loop_type="R", name="牧草再生强化环", node_ids=["v_bio", "v_reg"]),
        ],
    )
    _, raw_report = validate_and_normalize_cld(ir)
    assert raw_report.is_valid is False
    error_codes = {iss.code for iss in raw_report.error_issues}
    assert "UNOWNED_INTERNAL_LINKS" in error_codes
    assert "DEAD_END_VARIABLE" in error_codes

    closed_ir, closed_report = enforce_canonical_loop_closure(ir)
    assert closed_report.is_valid is True
    assert len(closed_ir.loops) == 3
    kept_var_ids = {v.id for v in closed_ir.variables}
    assert "v_rule" in kept_var_ids  # valid exogenous driver preserved
    assert "v_sink" not in kept_var_ids  # dead-end sink removed
    kept_link_ids = {lk.id for lk in closed_ir.links}
    assert "l_ex" in kept_link_ids
    assert "l_chord" not in kept_link_ids
    assert "l_tail" not in kept_link_ids

    # Every non-exogenous connection in compiled canvas_spec has non-empty loopIds
    compiled = compile_cld_ir(closed_ir)
    exog_ids = {v.id for v in closed_ir.variables if v.role == "exogenous"}
    for conn in compiled.canvas_spec["connections"]:
        if conn["source"] not in exog_ids:
            assert conn.get("loopIds"), f"Non-exogenous link {conn['id']} has empty loopIds"


def test_compact_two_node_core_loop_selected_when_slot_available() -> None:
    """Pass 2 selects a genuine 2-node mutual feedback pair even when only 1 edge is uncovered."""
    ir = CausalLoopIR(
        dynamic_question="草原放牧核心驱动与承载制约",
        language="zh",
        variables=[
            CldVariable(id="v_herd", label="牲畜存栏量", role="core"),
            CldVariable(id="v_graze", label="放牧强度"),
            CldVariable(id="v_bio", label="草场生物量"),
            CldVariable(id="v_inc", label="牧民收入"),
        ],
        links=[
            # B1: graze -> bio -> inc -> herd -> graze
            CldLink(id="l1", source="v_graze", target="v_bio", polarity="-"),
            CldLink(id="l2", source="v_bio", target="v_inc", polarity="+"),
            CldLink(id="l3", source="v_inc", target="v_herd", polarity="+"),
            CldLink(id="l4", source="v_herd", target="v_graze", polarity="+"),
            # R1 (2-node mutual pair sharing l3, only l5 is uncovered!)
            CldLink(id="l5", source="v_herd", target="v_inc", polarity="+"),
        ],
        loops=[
            # Suppose LLM forgot to list the 2-node R loop
            CldLoop(id="B1", loop_type="B", name="草场承载制约环", node_ids=["v_graze", "v_bio", "v_inc", "v_herd"]),
        ],
    )
    normalized, report = validate_and_normalize_cld(ir)
    assert report.is_valid is True
    assert len(normalized.loops) == 2
    assert {lp.loop_type for lp in normalized.loops} == {"B", "R"}
    loop_edge_ids = {lid for lp in normalized.loops for lid in lp.link_ids}
    assert "l5" in loop_edge_ids


def test_pipeline_triggers_critic_on_unowned_internal_chord() -> None:
    """End-to-end pipeline catches unowned internal chords, invokes Critic, and guarantees zero orphan internal edges."""
    calls: list[str] = []

    async def fake_llm(req: CldStageRequest) -> str:
        calls.append(req.stage_name)
        if req.stage_name == "cld_plan_and_variables":
            return json.dumps(
                {
                    "title": "草原放牧动态",
                    "domain": "生态",
                    "archetype": "tragedy_of_the_commons",
                    "loop_blueprints": [
                        {"intended_type": "R", "name": "扩群增收环", "summary": "存栏与收入互促"},
                        {"intended_type": "B", "name": "草场承载环", "summary": "过牧消耗草场"},
                    ],
                    "variables": [
                        {"id": "v1", "label": "牲畜存栏量", "role": "core"},
                        {"id": "v2", "label": "牧民收入", "role": "endogenous"},
                        {"id": "v3", "label": "放牧强度", "role": "endogenous"},
                        {"id": "v4", "label": "草场生物量", "role": "endogenous"},
                        {"id": "v5", "label": "产权约束强度", "role": "exogenous"},
                        {"id": "v6", "label": "草场退化程度", "role": "endogenous"},
                        {"id": "v7", "label": "饲养成本", "role": "endogenous"},
                    ],
                },
                ensure_ascii=False,
            )
        if req.stage_name == "cld_links_and_loops":
            # Deliberately emit 3 named loops + 1 spurious shortcut chord (v6 -> v1)
            return json.dumps(
                {
                    "links": [
                        {"id": "l_ex", "source": "v5", "target": "v3", "polarity": "-"},
                        {"id": "l1", "source": "v1", "target": "v2", "polarity": "+"},
                        {"id": "l2", "source": "v2", "target": "v1", "polarity": "+"},
                        {"id": "l3", "source": "v1", "target": "v3", "polarity": "+"},
                        {"id": "l4", "source": "v3", "target": "v4", "polarity": "-"},
                        {"id": "l5", "source": "v4", "target": "v2", "polarity": "+"},
                        {"id": "l6", "source": "v3", "target": "v6", "polarity": "+"},
                        {"id": "l7", "source": "v6", "target": "v7", "polarity": "+"},
                        {"id": "l8", "source": "v7", "target": "v2", "polarity": "-"},
                        {"id": "l_bad", "source": "v6", "target": "v1", "polarity": "+"},
                    ],
                    "loops": [
                        {"id": "R1", "loop_type": "R", "name": "扩群增收环", "node_ids": ["v1", "v2"]},
                        {"id": "B1", "loop_type": "B", "name": "草场承载环", "node_ids": ["v1", "v3", "v4", "v2"]},
                        {"id": "B2", "loop_type": "B", "name": "退化成本环", "node_ids": ["v1", "v3", "v6", "v7", "v2"]},
                    ],
                },
                ensure_ascii=False,
            )
        # Critic round: verify UNOWNED_INTERNAL_LINKS was reported in prompt and return repaired JSON
        assert "UNOWNED_INTERNAL_LINKS" in req.prompt
        return json.dumps(
            {
                "title": "草原放牧动态",
                "domain": "生态",
                "archetype": "tragedy_of_the_commons",
                "variables": [
                    {"id": "v1", "label": "牲畜存栏量", "role": "core"},
                    {"id": "v2", "label": "牧民收入", "role": "endogenous"},
                    {"id": "v3", "label": "放牧强度", "role": "endogenous"},
                    {"id": "v4", "label": "草场生物量", "role": "endogenous"},
                    {"id": "v5", "label": "产权约束强度", "role": "exogenous"},
                    {"id": "v6", "label": "草场退化程度", "role": "endogenous"},
                    {"id": "v7", "label": "饲养成本", "role": "endogenous"},
                ],
                "links": [
                    {"id": "l_ex", "source": "v5", "target": "v3", "polarity": "-"},
                    {"id": "l1", "source": "v1", "target": "v2", "polarity": "+"},
                    {"id": "l2", "source": "v2", "target": "v1", "polarity": "+"},
                    {"id": "l3", "source": "v1", "target": "v3", "polarity": "+"},
                    {"id": "l4", "source": "v3", "target": "v4", "polarity": "-"},
                    {"id": "l5", "source": "v4", "target": "v2", "polarity": "+"},
                    {"id": "l6", "source": "v3", "target": "v6", "polarity": "+"},
                    {"id": "l7", "source": "v6", "target": "v7", "polarity": "+"},
                    {"id": "l8", "source": "v7", "target": "v2", "polarity": "-"},
                ],
                "loops": [
                    {"id": "R1", "loop_type": "R", "name": "扩群增收环", "node_ids": ["v1", "v2"]},
                    {"id": "B1", "loop_type": "B", "name": "草场承载环", "node_ids": ["v1", "v3", "v4", "v2"]},
                    {"id": "B2", "loop_type": "B", "name": "退化成本环", "node_ids": ["v1", "v3", "v6", "v7", "v2"]},
                ],
            },
            ensure_ascii=False,
        )

    res = asyncio.run(
        run_cld_generation_pipeline(
            "为什么草原过度放牧会导致草场与牧民收入双双崩溃？",
            llm_caller=fake_llm,
            language="zh",
        )
    )
    assert calls == ["cld_plan_and_variables", "cld_links_and_loops", "cld_critic_repair_1"]
    assert res.critic_rounds_used == 1
    assert res.compiled.validation.is_valid is True
    exog_ids = {v.id for v in res.compiled.ir.variables if v.role == "exogenous"}
    assert exog_ids == {"v5"}
    for conn in res.compiled.canvas_spec["connections"]:
        if conn["source"] not in exog_ids:
            assert conn.get("loopIds")


def test_disjoint_subloops_with_one_way_bridge_never_leave_unowned_edge() -> None:
    """When two disjoint loops are only linked by a one-way bridge, canonical closure removes the unowned bridge cleanly."""
    ir = CausalLoopIR(
        dynamic_question="双孤立环单向桥接清理",
        language="zh",
        variables=[
            CldVariable(id="a", label="主环甲", role="core"),
            CldVariable(id="b", label="主环乙"),
            CldVariable(id="c", label="主环丙"),
            CldVariable(id="d", label="孤立环丁"),
            CldVariable(id="e", label="孤立环戊"),
        ],
        links=[
            CldLink(id="l1", source="a", target="b", polarity="+"),
            CldLink(id="l2", source="b", target="c", polarity="+"),
            CldLink(id="l3", source="c", target="a", polarity="-"),
            CldLink(id="l4", source="d", target="e", polarity="+"),
            CldLink(id="l5", source="e", target="d", polarity="+"),
            # One-way bridge with no return path
            CldLink(id="l_bridge", source="e", target="a", polarity="+"),
        ],
        loops=[
            CldLoop(id="B1", loop_type="B", name="主调节环", node_ids=["a", "b", "c"]),
            CldLoop(id="R1", loop_type="R", name="孤立增强环", node_ids=["d", "e"]),
        ],
    )
    closed_ir, closed_report = enforce_canonical_loop_closure(ir)
    assert closed_report.is_valid is True
    compiled = compile_cld_ir(closed_ir)
    exog_ids = {v.id for v in closed_ir.variables if v.role == "exogenous"}
    for conn in compiled.canvas_spec["connections"]:
        if conn["source"] not in exog_ids:
            assert conn.get("loopIds")


def test_arc_boundary_clipping_never_reenters_source_or_target_box_and_polarity_centered() -> None:
    """Exact de Casteljau clipping keeps all arc points outside rounded cards and centers +/- near midpoint."""
    from agents.causal_loop.layout_engine import _build_arc_polyline, _is_inside_rounded_rect

    # Tight exogenous-below-target geometry matching the bottom-right exogenous arc case
    src_c, src_sz = (720.0, 610.0), (148.0, 48.0)
    tgt_c, tgt_sz = (640.0, 490.0), (168.0, 48.0)
    for offset in ((32.0, 12.0), (-32.0, -12.0), (48.0, -18.0), (-48.0, 18.0)):
        _, _, _, pts = _build_arc_polyline(src_c, src_sz, tgt_c, tgt_sz, offset, samples=32)
        for pt in pts[1:-1]:
            assert not _is_inside_rounded_rect(pt, src_c[0], src_c[1], src_sz[0], src_sz[1], pad=1.5), (
                f"Curve re-entered source box at {pt} for offset={offset}"
            )
            assert not _is_inside_rounded_rect(pt, tgt_c[0], tgt_c[1], tgt_sz[0], tgt_sz[1], pad=1.5), (
                f"Curve re-entered target box at {pt} for offset={offset}"
            )

    # Verify non-delayed unobstructed link places +/- polarity badge at the segment midpoint (~0.50)
    ir = CausalLoopIR(
        dynamic_question="全球变暖正反馈",
        language="zh",
        variables=[
            CldVariable(id="v1", label="全球平均气温", role="core"),
            CldVariable(id="v2", label="冰雪覆盖面积"),
            CldVariable(id="v3", label="地表反照率"),
            CldVariable(id="v4", label="太阳辐射吸收量"),
        ],
        links=[
            CldLink(id="l1", source="v1", target="v2", polarity="-"),
            CldLink(id="l2", source="v2", target="v3", polarity="+"),
            CldLink(id="l3", source="v3", target="v4", polarity="-"),
            CldLink(id="l4", source="v4", target="v1", polarity="+"),
        ],
        loops=[
            CldLoop(id="R1", loop_type="R", name="冰反照率正反馈", node_ids=["v1", "v2", "v3", "v4"]),
        ],
    )
    compiled = compile_cld_ir(ir)
    for conn in compiled.canvas_spec["connections"]:
        pol_t = conn["cldLayout"]["polarityT"]
        assert 0.42 <= pol_t <= 0.58, f"Expected midpoint polarityT near 0.50, got {pol_t}"
