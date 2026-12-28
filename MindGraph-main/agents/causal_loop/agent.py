"""
MindGraph BaseAgent wrapper for the Causal Loop Diagram (CLD) generator.

Connects the isolated neuro-symbolic CLD pipeline and cycle-basis ring layout
engine to MindGraph's native ``dispatch_llm_chat()`` routing and SSE progress
events, completely independent of concept maps and thinking maps.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from typing import Any, Dict

from agents.causal_loop.pipeline import (
    PASSTHROUGH_LLM_ERRORS,
    CldPipelineConfig,
    CldPipelineResult,
    CldStageCaller,
    CldStageRequest,
    detect_cld_language,
    run_cld_generation_pipeline,
)
from agents.causal_loop.prompts import is_zh_language
from agents.core.agent_result import agent_validation_failure
from agents.core.base_agent import BaseAgent
from agents.core.generate_events import EventEmitter, phase_emitter_from_event_emitter
from agents.core.llm_spec_stream import (
    JSON_OBJECT_RESPONSE_FORMAT,
    dispatch_llm_chat,
    llm_dispatch_kwargs,
)
from services.utils.error_types import JSON_PARSE_ERRORS, LLM_CALL_FAILURES

logger = logging.getLogger(__name__)


def _normalize_terms(raw_terms: Any) -> list[str]:
    if not raw_terms:
        return []
    if isinstance(raw_terms, str):
        items = raw_terms.replace("，", ",").split(",")
    elif isinstance(raw_terms, (list, tuple)):
        items = [str(x) for x in raw_terms]
    else:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for item in items:
        text = item.strip()
        if not text:
            continue
        key = text.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(text[:40])
        if len(cleaned) >= 20:
            break
    return cleaned


class CausalLoopDiagramAgent(BaseAgent):
    """Multi-stage Causal Loop Diagram generator implementing MindGraph BaseAgent."""

    def __init__(
        self,
        model: str = "qwen",
        *,
        pipeline_config: CldPipelineConfig | None = None,
        llm_caller: CldStageCaller | None = None,
    ) -> None:
        super().__init__(model=model)
        self.diagram_type = "causal_loop_diagram"
        self.pipeline_config = pipeline_config or CldPipelineConfig()
        self._custom_llm_caller = llm_caller
        self.last_pipeline_result: CldPipelineResult | None = None

    def _build_llm_caller(self, call_context: dict[str, Any]) -> CldStageCaller:
        if self._custom_llm_caller is not None:
            return self._custom_llm_caller

        event_emit: EventEmitter | None = call_context.get("event_emit")
        phase_emit = call_context.get("phase_emit") or phase_emitter_from_event_emitter(event_emit)
        base_kwargs = llm_dispatch_kwargs(
            {**call_context, "phase_emit": phase_emit},
            diagram_type="causal_loop_diagram",
            request_type=call_context.get("request_type", "diagram_generation"),
        )
        model_name = self.model

        async def _call_stage(stage_request: CldStageRequest) -> str | dict[Any, Any]:
            logger.debug(
                "CausalLoopDiagramAgent stage '%s' (model=%s, max_tokens=%d, temp=%.2f)",
                stage_request.stage_name,
                model_name,
                stage_request.max_tokens,
                stage_request.temperature,
            )
            return await dispatch_llm_chat(
                prompt=stage_request.prompt,
                model=model_name,
                structured_json=True,
                response_format=JSON_OBJECT_RESPONSE_FORMAT,
                max_tokens=stage_request.max_tokens,
                temperature=stage_request.temperature,
                **base_kwargs,
            )

        return _call_stage

    async def generate_graph(
        self,
        user_prompt: str,
        language: str = "zh",
        dimension_preference: str | None = None,
        fixed_dimension: str | None = None,
        dimension_only_mode: bool | None = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Generate a MindGraph Canvas Persist Spec for a Causal Loop Diagram."""
        _ = (dimension_preference, fixed_dimension, dimension_only_mode)
        cleaned_prompt = (user_prompt or "").strip()
        resolved_lang = detect_cld_language(cleaned_prompt, fallback=language or "zh")
        if not cleaned_prompt:
            msg = (
                "请输入一个动态问题或系统现象后再生成因果循环图。"
                if is_zh_language(resolved_lang)
                else "Please enter a dynamic question or system phenomenon to generate a Causal Loop Diagram."
            )
            return agent_validation_failure(msg)

        effective_config = self.pipeline_config
        if kwargs.get("max_critic_rounds") is not None:
            try:
                rounds = max(0, min(3, int(kwargs["max_critic_rounds"])))
                effective_config = replace(effective_config, max_critic_rounds=rounds)
            except (TypeError, ValueError):
                pass

        event_emit: EventEmitter | None = kwargs.get("event_emit")
        cancel_event: asyncio.Event | None = kwargs.get("cancel_event")
        reference_text: str | None = kwargs.get("reference_text")
        collaborative_terms = _normalize_terms(kwargs.get("collaborative_terms"))
        caller = self._build_llm_caller(kwargs)

        try:
            result = await run_cld_generation_pipeline(
                cleaned_prompt,
                llm_caller=caller,
                language=resolved_lang,
                collaborative_terms=collaborative_terms,
                reference_text=reference_text,
                config=effective_config,
                event_emit=event_emit,
                cancel_event=cancel_event,
                model=self.model,
            )
            self.last_pipeline_result = result
            return result.compiled.canvas_spec
        except asyncio.CancelledError:
            raise
        except PASSTHROUGH_LLM_ERRORS:
            raise
        except (*LLM_CALL_FAILURES, *JSON_PARSE_ERRORS, ValueError) as exc:
            logger.error("CausalLoopDiagramAgent generation failed: %s", exc)
            msg = (
                f"因果循环图生成失败：{exc}"
                if is_zh_language(resolved_lang)
                else f"Causal Loop Diagram generation failed: {exc}"
            )
            return {"error": msg, "error_type": "generation"}
