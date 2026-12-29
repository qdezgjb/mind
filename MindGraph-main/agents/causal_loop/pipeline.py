"""
Multi-stage neuro-symbolic generation pipeline for Causal Loop Diagrams (CLD).

Stages (optimized for ~8–12s total latency with 100% mathematical R/B consistency):
1. Dynamic Question Framing + System Archetype + Neutral Variable Pool (LLM Call 1)
2. Causal Links (+/-), 4-Type Delays (||) & Feedback Loop Stories (LLM Call 2)
3. Deterministic Graph-Theory Validation + Johnson Cycle Detection + Mathematical R/B Parity Lock
4. Conditional Surgical Critic Repair (LLM Call 3 ONLY if hard errors exist)
5. Cycle-Basis Ring Layout + Outward Arc Routing + Shoelace Direction Lock + Canvas Spec Compilation
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from agents.causal_loop.layout_engine import CldLayoutConfig
from agents.causal_loop.mindgraph_adapter import CompiledCldResult, compile_cld_ir
from agents.causal_loop.prompts import (
    build_critic_repair_prompt,
    build_links_and_loops_prompt,
    build_plan_and_variables_prompt,
    is_zh_language,
)
from agents.causal_loop.schema import (
    BotPattern,
    CausalLoopIR,
    CldLink,
    CldLoop,
    CldVariable,
    DelayType,
    LoopBadgeStyle,
    NodeStylePreset,
    PolarityDisplayMode,
    VariableRole,
)
from agents.causal_loop.validator import (
    CldValidatorConfig,
    enforce_canonical_loop_closure,
    validate_and_normalize_cld,
)
from agents.core.generate_events import EventEmitter, GenerateGraphEvent
from agents.core.json_parser import extract_json_from_response
from services.infrastructure.http.error_handler import (
    LLMAccessDeniedError,
    LLMContentFilterError,
    LLMInvalidParameterError,
    LLMModelNotFoundError,
    LLMQuotaExhaustedError,
    ThinkingCoinInsufficientError,
    UserDailyTokenCapExceededError,
)

logger = logging.getLogger(__name__)

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_QUESTION_PREFIX_RE = re.compile(
    r"^(?:动态问题\s*[：:]\s*|焦点问题\s*[：:]\s*|dynamic\s+question\s*:\s*|focus\s+question\s*:\s*)",
    re.IGNORECASE,
)

PASSTHROUGH_LLM_ERRORS = (
    LLMQuotaExhaustedError,
    LLMContentFilterError,
    LLMAccessDeniedError,
    LLMModelNotFoundError,
    LLMInvalidParameterError,
    ThinkingCoinInsufficientError,
    UserDailyTokenCapExceededError,
)


@dataclass(frozen=True)
class CldStageRequest:
    """Single LLM stage invocation payload."""

    stage_name: str
    prompt: str
    max_tokens: int = 2200
    temperature: float = 0.25


CldStageCaller = Callable[[CldStageRequest], Awaitable[str | dict[Any, Any]]]


@dataclass(frozen=True)
class CldPipelineConfig:
    """Tunable parameters for the CLD generation pipeline."""

    max_critic_rounds: int = 1
    validator_config: CldValidatorConfig = CldValidatorConfig()
    layout_config: CldLayoutConfig = CldLayoutConfig()
    polarity_display_mode: PolarityDisplayMode = "plus_minus"
    loop_badge_style: LoopBadgeStyle = "rb"
    node_style_preset: NodeStylePreset = "kumu_card"


@dataclass
class CldPipelineResult:
    """End-to-end result of running the CLD generation pipeline."""

    compiled: CompiledCldResult
    critic_rounds_used: int = 0
    stage_timings: dict[str, float] | None = None


def detect_cld_language(prompt: str, fallback: str = "zh") -> str:
    """Auto-detect Chinese vs English from prompt characters while respecting explicit fallback."""
    if _CJK_RE.search(prompt or ""):
        return "zh"
    if (fallback or "").lower().startswith("zh") and re.search(r"[A-Za-z]{4,}", prompt or ""):
        return "en"
    return fallback or "zh"


def strip_dynamic_question_prefix(text: str) -> str:
    return _QUESTION_PREFIX_RE.sub("", (text or "").strip()).strip()


def _parse_json_payload(raw: str | dict[Any, Any]) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        parsed = extract_json_from_response(raw)
        if isinstance(parsed, dict):
            return parsed
    raise ValueError("LLM stage did not return a valid JSON object")


def _coerce_role(value: object) -> VariableRole:
    text = str(value or "endogenous").strip().lower()
    if text in ("core", "hub", "central"):
        return "core"
    if text in ("exogenous", "external", "policy", "driver"):
        return "exogenous"
    return "endogenous"


def _coerce_delay_type(value: object, has_delay: bool) -> DelayType:
    if not has_delay:
        return "none"
    text = str(value or "physical").strip().lower()
    if text in ("physical", "transactional", "informational", "perceptual"):
        return text  # type: ignore[return-value]
    return "physical"


def _coerce_bot_pattern(value: object, loop_type: str) -> BotPattern:
    text = str(value or "").strip().lower()
    valid = {
        "exponential_growth",
        "exponential_decay",
        "goal_seeking",
        "oscillation",
        "s_curve",
        "overshoot_collapse",
    }
    if text in valid:
        return text  # type: ignore[return-value]
    return "exponential_growth" if loop_type == "R" else "goal_seeking"


def _matches_collaborative_term(label: str, collab_lower: set[str], llm_flag: bool) -> bool:
    """Only mark user_specified when the user explicitly supplied collaborative terms."""
    if not collab_lower:
        return False
    norm_label = label.strip().lower()
    if any(term in norm_label or norm_label in term for term in collab_lower):
        return True
    if not llm_flag:
        return False
    # Allow neutralized variants of a user-entered term (e.g. "专注力下降" -> "专注力水平")
    # while blocking unrelated words copied from the dynamic question.
    for term in collab_lower:
        if len(term) >= 2 and any(term[i : i + 2] in norm_label for i in range(len(term) - 1)):
            return True
    return False


def _build_ir_from_payloads(
    *,
    dynamic_question: str,
    language: str,
    plan_data: dict[str, Any],
    links_data: dict[str, Any],
    collaborative_terms: list[str],
    config: CldPipelineConfig,
) -> CausalLoopIR:
    """Assemble a raw CausalLoopIR from Stage 1+2 and Stage 3 JSON outputs."""
    collab_lower = {t.strip().lower() for t in collaborative_terms if t.strip()}
    raw_vars = plan_data.get("variables") if isinstance(plan_data.get("variables"), list) else []
    variables: list[CldVariable] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw_vars):
        if not isinstance(item, dict):
            continue
        vid = str(item.get("id") or f"v{idx + 1}").strip()
        label = str(item.get("label") or item.get("name") or "").strip()
        if not label or vid in seen_ids:
            continue
        seen_ids.add(vid)
        user_spec = _matches_collaborative_term(
            label,
            collab_lower,
            bool(item.get("user_specified")),
        )
        variables.append(
            CldVariable(
                id=vid,
                label=label[:60],
                role=_coerce_role(item.get("role")),
                unit_hint=str(item.get("unit_hint") or "")[:32],
                user_specified=user_spec,
            )
        )

    raw_links = links_data.get("links") if isinstance(links_data.get("links"), list) else []
    links: list[CldLink] = []
    for idx, item in enumerate(raw_links):
        if not isinstance(item, dict):
            continue
        src = str(item.get("source") or item.get("from") or "").strip()
        tgt = str(item.get("target") or item.get("to") or "").strip()
        if not src or not tgt or src == tgt:
            continue
        has_delay = bool(item.get("has_delay") or item.get("delay"))
        delay_type = _coerce_delay_type(item.get("delay_type"), has_delay)
        links.append(
            CldLink(
                id=str(item.get("id") or f"l{idx + 1}").strip(),
                source=src,
                target=tgt,
                polarity=item.get("polarity", "+"),
                has_delay=has_delay,
                delay_type=delay_type,
                delay_label=str(item.get("delay_label") or "")[:40],
                mechanism=str(item.get("mechanism") or "")[:240],
            )
        )

    raw_loops = links_data.get("loops") if isinstance(links_data.get("loops"), list) else []
    loops: list[CldLoop] = []
    for idx, item in enumerate(raw_loops):
        if not isinstance(item, dict):
            continue
        node_ids = [str(n).strip() for n in (item.get("node_ids") or []) if str(n).strip()]
        if len(node_ids) < 2:
            continue
        lt = "B" if str(item.get("loop_type") or "R").strip().upper().startswith("B") else "R"
        loops.append(
            CldLoop(
                id=str(item.get("id") or f"{lt}{idx + 1}").strip(),
                loop_type=lt,  # type: ignore[arg-type]
                name=str(item.get("name") or "")[:48],
                node_ids=node_ids,
                bot_pattern=_coerce_bot_pattern(item.get("bot_pattern"), lt),
                story=str(item.get("story") or "")[:280],
            )
        )

    return CausalLoopIR(
        dynamic_question=dynamic_question,
        title=str(plan_data.get("title") or dynamic_question)[:120],
        domain=str(plan_data.get("domain") or "")[:80],
        language=language,
        archetype=str(plan_data.get("archetype") or "")[:80],
        polarity_display_mode=config.polarity_display_mode,
        loop_badge_style=config.loop_badge_style,
        node_style_preset=config.node_style_preset,
        variables=variables,
        links=links,
        loops=loops,
    )


async def _emit_stage(
    event_emit: EventEmitter | None,
    *,
    stage_index: int,
    stage_total: int,
    message: str,
    model: str | None = None,
) -> None:
    if event_emit is None:
        return
    await event_emit(
        GenerateGraphEvent(
            event="progress",
            diagram_type="causal_loop_diagram",
            model=model,
            message=message,
            extra={"stage_index": stage_index, "stage_total": stage_total},
        )
    )


def _check_cancelled(cancel_event: asyncio.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise asyncio.CancelledError("CLD generation cancelled")


async def run_cld_generation_pipeline(
    raw_prompt: str,
    *,
    llm_caller: CldStageCaller,
    language: str = "zh",
    collaborative_terms: list[str] | None = None,
    reference_text: str | None = None,
    config: CldPipelineConfig | None = None,
    event_emit: EventEmitter | None = None,
    cancel_event: asyncio.Event | None = None,
    model: str | None = None,
) -> CldPipelineResult:
    """Execute the complete neuro-symbolic Causal Loop Diagram generation pipeline."""
    cfg = config or CldPipelineConfig()
    dynamic_question = strip_dynamic_question_prefix(raw_prompt)
    resolved_lang = detect_cld_language(dynamic_question, fallback=language)
    is_zh = is_zh_language(resolved_lang)
    terms = [t.strip() for t in (collaborative_terms or []) if t.strip()]
    stage_total = 4

    # Stage 1+2: Dynamic framing, archetype selection & neutral variable pool
    _check_cancelled(cancel_event)
    await _emit_stage(
        event_emit,
        stage_index=1,
        stage_total=stage_total,
        message="正在解析动态问题、匹配系统基模并构建中性变量池…"
        if is_zh
        else "Framing dynamic question, archetype & neutral variables...",
        model=model,
    )
    plan_prompt = build_plan_and_variables_prompt(
        dynamic_question=dynamic_question,
        language=resolved_lang,
        collaborative_terms=terms,
        reference_text=reference_text,
    )
    raw_plan = await llm_caller(
        CldStageRequest(
            stage_name="cld_plan_and_variables",
            prompt=plan_prompt,
            max_tokens=1800,
            temperature=0.25,
        )
    )
    plan_data = _parse_json_payload(raw_plan)

    # Stage 3: Causal links, +/- polarities, 4-type delays & feedback loops
    _check_cancelled(cancel_event)
    await _emit_stage(
        event_emit,
        stage_index=2,
        stage_total=stage_total,
        message="正在构建直接因果链、判定正负极性与时间延迟…"
        if is_zh
        else "Building causal links, +/- polarities & time delays...",
        model=model,
    )
    links_prompt = build_links_and_loops_prompt(
        dynamic_question=dynamic_question,
        plan_json=plan_data,
        language=resolved_lang,
    )
    raw_links = await llm_caller(
        CldStageRequest(
            stage_name="cld_links_and_loops",
            prompt=links_prompt,
            max_tokens=2400,
            temperature=0.20,
        )
    )
    links_data = _parse_json_payload(raw_links)

    ir = _build_ir_from_payloads(
        dynamic_question=dynamic_question,
        language=resolved_lang,
        plan_data=plan_data,
        links_data=links_data,
        collaborative_terms=terms,
        config=cfg,
    )

    # Stage 4: Deterministic Johnson cycle check & mathematical R/B lock (+ optional repair)
    _check_cancelled(cancel_event)
    await _emit_stage(
        event_emit,
        stage_index=3,
        stage_total=stage_total,
        message="正在进行闭环图论校验与 R/B 回路极性数学锁定…"
        if is_zh
        else "Running cycle detection & mathematical R/B polarity lock...",
        model=model,
    )
    normalized_ir, report = validate_and_normalize_cld(ir, config=cfg.validator_config)
    critic_rounds = 0

    while not report.is_valid and critic_rounds < cfg.max_critic_rounds:
        _check_cancelled(cancel_event)
        critic_rounds += 1
        logger.info(
            "CLD critic repair round %d triggered for issues: %s",
            critic_rounds,
            [iss.code for iss in report.error_issues],
        )
        repair_prompt = build_critic_repair_prompt(
            dynamic_question=dynamic_question,
            current_ir_dict=normalized_ir.model_dump(mode="json"),
            issues=report.error_issues,
            language=resolved_lang,
        )
        try:
            raw_repair = await llm_caller(
                CldStageRequest(
                    stage_name=f"cld_critic_repair_{critic_rounds}",
                    prompt=repair_prompt,
                    max_tokens=2600,
                    temperature=0.15,
                )
            )
            repaired_data = _parse_json_payload(raw_repair)
            repaired_ir = _build_ir_from_payloads(
                dynamic_question=dynamic_question,
                language=resolved_lang,
                plan_data=repaired_data,
                links_data=repaired_data,
                collaborative_terms=terms,
                config=cfg,
            )
            candidate_ir, candidate_report = validate_and_normalize_cld(
                repaired_ir,
                config=cfg.validator_config,
            )
            # Accept repair if it keeps valid loops and reduces/matches hard error count
            if candidate_report.detected_loops and len(candidate_report.error_issues) <= len(
                report.error_issues
            ):
                normalized_ir, report = candidate_ir, candidate_report
        except PASSTHROUGH_LLM_ERRORS:
            raise
        except Exception as exc:
            logger.warning("CLD critic repair round %d failed softly: %s", critic_rounds, exc)
            break

    # Deterministic canonical closure guard: ensure zero orphan internal chords or dead-end sinks
    normalized_ir, report = enforce_canonical_loop_closure(
        normalized_ir,
        config=cfg.validator_config,
    )

    # Stage 5: Deterministic cycle-basis ring layout + canvas spec compilation
    _check_cancelled(cancel_event)
    await _emit_stage(
        event_emit,
        stage_index=4,
        stage_total=stage_total,
        message="正在执行环基圆环布局与外凸圆弧排版…"
        if is_zh
        else "Computing cycle-basis ring layout & outward curved arcs...",
        model=model,
    )
    compiled = compile_cld_ir(
        normalized_ir,
        validator_config=cfg.validator_config,
        layout_config=cfg.layout_config,
    )
    return CldPipelineResult(compiled=compiled, critic_rounds_used=critic_rounds)
