"""
Multi-stage LLM pipeline and critic-refinement loop for Novak concept maps.

Orchestrates the 5 pedagogical LLM stages + deterministic sanitization +
NetworkX/Vossen validation + M2 bipartite folding & Sugiyama layout compilation.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from agents.core.generate_events import EventEmitter, GenerateGraphEvent
from agents.core.json_parser import extract_json_from_response
from agents.novak_concept_map.layout_engine import LayoutConfig
from agents.novak_concept_map.mindgraph_adapter import (
    CompiledNovakResult,
    compile_novak_ir_to_mindgraph_spec,
)
from agents.novak_concept_map.prompts import (
    BranchGroupSpec,
    build_backbone_prompt,
    build_critic_refine_prompt,
    build_cross_links_prompt,
    build_focus_analyzer_prompt,
    build_parking_lot_prompt,
    is_zh_language,
)
from agents.novak_concept_map.schema import (
    ConceptNodeKind,
    FocusBrief,
    LayoutHintKind,
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
    NovakValidationReport,
    PropositionKind,
)
from agents.novak_concept_map.validator import ValidatorConfig, validate_novak_graph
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

_CJK_DETECT_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_TRAILING_SENTENCE_PUNCT_RE = re.compile(r"[。！？?!；;]+$")
_NON_SLUG_RE = re.compile(r"[^a-z0-9_]+")

PASSTHROUGH_LLM_ERRORS = (
    UserDailyTokenCapExceededError,
    ThinkingCoinInsufficientError,
    LLMContentFilterError,
    LLMQuotaExhaustedError,
    LLMAccessDeniedError,
    LLMModelNotFoundError,
    LLMInvalidParameterError,
)

ACTIONABLE_WARNING_CODES: frozenset[str] = frozenset(
    {
        "TOO_FEW_CROSS_LINKS",
        "LOW_DYNAMIC_PROPOSITION_RATIO",
        "SHALLOW_HIERARCHY",
        "CONCEPT_COUNT_BELOW_TARGET",
        "LINKING_PHRASE_TOO_LONG",
        "HORIZONTAL_CHAIN_LEVEL_MISMATCH",
    }
)


@dataclass(frozen=True)
class LLMStageRequest:
    """Parameters passed to the injected LLM caller for one pipeline stage."""

    stage_name: str
    prompt: str
    max_tokens: int
    temperature: float


LLMStageCaller = Callable[[LLMStageRequest], Awaitable[str | dict[Any, Any]]]


@dataclass(frozen=True)
class NovakPipelineConfig:
    """Tuning parameters for the 5-stage Novak LLM generation pipeline."""

    max_critic_rounds: int = 2
    always_run_semantic_audit: bool = False
    max_json_retries_per_stage: int = 1
    focus_max_tokens: int = 900
    parking_lot_max_tokens: int = 2400
    backbone_max_tokens: int = 3000
    cross_links_max_tokens: int = 1500
    critic_max_tokens: int = 3800
    validator_config: ValidatorConfig = field(default_factory=ValidatorConfig)
    layout_config: LayoutConfig = field(default_factory=LayoutConfig)


@dataclass(frozen=True)
class NovakPipelineResult:
    """Full structured output of one Novak generation pipeline run."""

    focus_brief: FocusBrief
    graph_ir: NovakGraphIR
    compiled: CompiledNovakResult
    critic_rounds_used: int
    stages_completed: list[str]
    repair_summaries: list[str]


def detect_prompt_language(user_prompt: str, fallback: str = "zh") -> str:
    """Detect zh vs en directly from the prompt text when mixed/unspecified."""
    cleaned = user_prompt.strip()
    if not cleaned:
        return fallback
    if _CJK_DETECT_RE.search(cleaned):
        return "zh"
    if any("a" <= char.lower() <= "z" for char in cleaned):
        return "en"
    return fallback


def _check_cancelled(cancel_event: asyncio.Event | None) -> None:
    """Abort promptly when the caller cancels an in-flight generation."""
    if cancel_event is not None and cancel_event.is_set():
        raise asyncio.CancelledError("Novak concept map generation cancelled")


async def _emit_stage_progress(
    event_emit: EventEmitter | None,
    *,
    stage_key: str,
    stage_index: int,
    stage_total: int,
    topic: str,
    language: str,
    model: str | None = None,
) -> None:
    """Emit structured SSE progress events for MindGraph frontend consumers."""
    if event_emit is None:
        return
    zh_messages = {
        "focus_analyzer": "正在解析焦点问题与知识维度...",
        "parking_lot": "正在提炼核心概念池并划分层级...",
        "backbone": "正在构建自上而下的层级主干命题...",
        "cross_links": "正在挖掘跨分支深层交叉连接...",
        "critic_refine": "正在进行诺瓦克拓扑质检与定向优化...",
        "compile_layout": "正在折叠共享连接短语并计算零重叠排版...",
    }
    en_messages = {
        "focus_analyzer": "Analyzing focus question and knowledge branches...",
        "parking_lot": "Building and ranking the concept parking lot...",
        "backbone": "Constructing top-down hierarchical backbone propositions...",
        "cross_links": "Synthesizing cross-branch integrative cross-links...",
        "critic_refine": "Running Novak topology audit and targeted refinement...",
        "compile_layout": "Folding shared linking phrases and computing layout...",
    }
    message = (zh_messages if is_zh_language(language) else en_messages).get(stage_key, stage_key)
    await event_emit(
        GenerateGraphEvent(
            event="progress",
            topic=topic,
            diagram_type="concept_map",
            model=model,
            message=message,
            extra={
                "stage": stage_key,
                "stage_index": stage_index,
                "stage_total": stage_total,
            },
        )
    )


async def _invoke_json_stage(
    llm_caller: LLMStageCaller,
    request: LLMStageRequest,
    *,
    max_retries: int,
    cancel_event: asyncio.Event | None,
) -> dict[str, Any]:
    """Call an LLM stage and parse its JSON response with bounded retry."""
    prompt = request.prompt
    last_preview = ""
    for attempt in range(max_retries + 1):
        _check_cancelled(cancel_event)
        raw_response = await llm_caller(
            LLMStageRequest(
                stage_name=request.stage_name,
                prompt=prompt,
                max_tokens=request.max_tokens,
                temperature=request.temperature if attempt == 0 else min(0.2, request.temperature),
            )
        )
        if isinstance(raw_response, dict):
            if "_error" not in raw_response:
                return raw_response
            last_preview = str(raw_response)[:240]
        else:
            parsed = extract_json_from_response(raw_response, allow_partial=False)
            if isinstance(parsed, dict) and "_error" not in parsed:
                return parsed
            last_preview = str(raw_response)[:240]

        if attempt < max_retries:
            logger.warning(
                "Novak stage '%s' returned non-JSON on attempt %d; retrying with strict JSON reminder.",
                request.stage_name,
                attempt + 1,
            )
            prompt = (
                f"{request.prompt}\n\n"
                "IMPORTANT: Your previous response could not be parsed as valid JSON. "
                "Return ONLY a single raw JSON object with double-quoted keys and strings, "
                "no markdown fences and no explanatory text."
            )

    raise ValueError(
        f"Novak stage '{request.stage_name}' failed to return valid JSON "
        f"after {max_retries + 1} attempt(s). Preview: {last_preview}"
    )


def _slugify_branch(raw_value: str, fallback_idx: int) -> str:
    """Normalize a branch group identifier into a clean non-root slug."""
    lowered = _NON_SLUG_RE.sub("_", raw_value.strip().lower()).strip("_")
    if not lowered or lowered == "root":
        return f"branch_{fallback_idx}"
    return lowered[:32]


def _clean_concept_label(raw_label: str) -> str:
    """Trim whitespace and accidental trailing sentence punctuation."""
    cleaned = " ".join(raw_label.strip().split())
    cleaned = _TRAILING_SENTENCE_PUNCT_RE.sub("", cleaned).strip()
    if cleaned.endswith(".") and not re.search(r"\d\.$", cleaned):
        cleaned = cleaned[:-1].strip()
    return cleaned


def _parse_focus_stage(
    data: dict[str, Any],
    *,
    user_prompt: str,
    language: str,
) -> tuple[FocusBrief, list[BranchGroupSpec]]:
    """Coerce Stage 1 JSON into a typed FocusBrief and ordered branch specs."""
    focus_question = str(data.get("focus_question") or user_prompt).strip() or user_prompt.strip()
    root_concept = _clean_concept_label(str(data.get("root_concept") or ""))
    if not root_concept:
        fallback_root = "核心概念" if is_zh_language(language) else "Core Concept"
        root_concept = _clean_concept_label(user_prompt)[:16] or fallback_root
    domain = str(data.get("domain") or "").strip()
    resolved_lang = str(data.get("language") or language).strip().lower()
    if resolved_lang not in ("zh", "en"):
        resolved_lang = language

    raw_branches = data.get("branch_groups")
    branch_specs: list[BranchGroupSpec] = []
    seen_ids: set[str] = set()
    if isinstance(raw_branches, list):
        for idx, item in enumerate(raw_branches, start=1):
            if isinstance(item, dict):
                raw_id = str(item.get("id") or item.get("name") or f"branch_{idx}")
                title = str(item.get("title") or item.get("name") or raw_id).strip()
                scope = str(item.get("scope") or item.get("description") or title).strip()
            else:
                raw_id = str(item)
                title = raw_id.strip()
                scope = title
            group_id = _slugify_branch(raw_id, idx)
            if group_id in seen_ids:
                group_id = f"{group_id}_{idx}"
            seen_ids.add(group_id)
            branch_specs.append(BranchGroupSpec(group_id=group_id, title=title, scope=scope))

    if not branch_specs:
        is_zh = is_zh_language(resolved_lang)
        branch_specs = [
            BranchGroupSpec("structure", "结构与组成" if is_zh else "Structure", "Core components"),
            BranchGroupSpec("mechanism", "核心机制" if is_zh else "Mechanism", "Key causal processes"),
            BranchGroupSpec("impact", "结果与应用" if is_zh else "Impact", "Outcomes and examples"),
        ]

    brief = FocusBrief(
        original_query=user_prompt.strip(),
        focus_question=focus_question,
        root_concept=root_concept,
        branch_groups=[spec.group_id for spec in branch_specs],
        language=resolved_lang,
        domain=domain,
    )
    return brief, branch_specs


def _coerce_node_type(raw_value: Any) -> ConceptNodeKind:
    """Coerce raw LLM node_type string into literal ConceptNodeKind."""
    return "example" if str(raw_value or "").strip().lower() == "example" else "concept"


def _coerce_prop_type(raw_value: Any) -> PropositionKind:
    """Coerce raw LLM proposition_type string into literal PropositionKind."""
    return "static" if str(raw_value or "").strip().lower() == "static" else "dynamic"


def _coerce_layout_hint(raw_value: Any) -> LayoutHintKind:
    """Coerce raw LLM layout_hint string into literal LayoutHintKind."""
    return "horizontal_chain" if str(raw_value or "").strip().lower() == "horizontal_chain" else "vertical"


def _parse_concepts_payload(
    raw_concepts: Any,
    *,
    root_concept_fallback: str,
    default_branch: str,
) -> tuple[list[NovakConcept], dict[str, str]]:
    """
    Parse and deduplicate concepts, returning (concepts, alias_to_canonical_id).

    Builds a lookup mapping original ids, normalized labels, and variants to the
    surviving canonical concept id so downstream propositions resolve reliably.
    """
    concepts: list[NovakConcept] = []
    alias_to_id: dict[str, str] = {}
    label_to_id: dict[str, str] = {}
    used_ids: set[str] = set()

    if isinstance(raw_concepts, list):
        for idx, item in enumerate(raw_concepts, start=1):
            if not isinstance(item, dict):
                continue
            raw_label = _clean_concept_label(str(item.get("label") or item.get("text") or ""))
            if not raw_label:
                continue
            raw_id = str(item.get("id") or f"c{idx}").strip() or f"c{idx}"
            norm_label = " ".join(raw_label.lower().split())

            if norm_label in label_to_id:
                canonical_id = label_to_id[norm_label]
                alias_to_id[raw_id] = canonical_id
                continue

            cid = raw_id
            if cid in used_ids:
                cid = f"c{len(concepts) + 1}"
                while cid in used_ids:
                    cid = f"{cid}_x"

            try:
                level_val = int(item.get("level", 0 if not concepts else 1))
            except (TypeError, ValueError):
                level_val = 0 if not concepts else 1
            level_val = max(0, min(8, level_val))

            branch_raw = str(item.get("branch_group") or default_branch).strip() or default_branch
            raw_variants = item.get("variants")
            variants = (
                [str(v).strip() for v in raw_variants if str(v).strip()]
                if isinstance(raw_variants, list)
                else []
            )

            concept = NovakConcept(
                id=cid,
                label=raw_label,
                level=level_val,
                branch_group=branch_raw,
                node_type=_coerce_node_type(item.get("node_type")),
                variants=variants,
                source_evidence=(
                    str(item["source_evidence"]).strip()
                    if item.get("source_evidence")
                    else None
                ),
            )
            concepts.append(concept)
            used_ids.add(cid)
            label_to_id[norm_label] = cid
            alias_to_id[raw_id] = cid
            alias_to_id[cid] = cid
            alias_to_id[norm_label] = cid
            for variant in variants:
                alias_to_id[" ".join(variant.lower().split())] = cid

    if not concepts:
        root = NovakConcept(id="c1", label=root_concept_fallback, level=0, branch_group="root")
        concepts.append(root)
        alias_to_id["c1"] = "c1"
        alias_to_id[" ".join(root_concept_fallback.lower().split())] = "c1"
        return concepts, alias_to_id

    # Guarantee exactly one Level-0 root concept.
    level_zero_indices = [idx for idx, concept in enumerate(concepts) if concept.level == 0]
    if not level_zero_indices:
        min_idx = min(range(len(concepts)), key=lambda idx: concepts[idx].level)
        root_idx = min_idx
    else:
        root_idx = level_zero_indices[0]

    normalized_concepts: list[NovakConcept] = []
    for idx, concept in enumerate(concepts):
        if idx == root_idx:
            normalized_concepts.append(
                concept.model_copy(update={"level": 0, "branch_group": "root", "node_type": "concept"})
            )
        else:
            new_level = concept.level if concept.level >= 1 else 1
            new_branch = default_branch if concept.branch_group == "root" else concept.branch_group
            normalized_concepts.append(
                concept.model_copy(update={"level": new_level, "branch_group": new_branch})
            )

    return normalized_concepts, alias_to_id


def _resolve_endpoint(raw_endpoint: Any, alias_to_id: dict[str, str]) -> str:
    """Resolve raw concept id or label to canonical concept id."""
    text = str(raw_endpoint or "").strip()
    if not text:
        return ""
    if text in alias_to_id:
        return alias_to_id[text]
    norm = " ".join(text.lower().split())
    return alias_to_id.get(norm, text)


def _parse_propositions_payload(
    raw_props: Any,
    alias_to_id: dict[str, str],
    *,
    force_cross_link: bool = False,
) -> list[NovakProposition]:
    """Parse raw proposition dicts, resolving aliases and deduplicating."""
    parsed: list[NovakProposition] = []
    seen_triples: set[tuple[str, str, str]] = set()
    if not isinstance(raw_props, list):
        return parsed

    for item in raw_props:
        if not isinstance(item, dict):
            continue
        src = _resolve_endpoint(item.get("from_concept") or item.get("source"), alias_to_id)
        tgt = _resolve_endpoint(item.get("to_concept") or item.get("target"), alias_to_id)
        phrase = str(item.get("linking_phrase") or item.get("label") or "").strip()
        if not src or not tgt or not phrase or src == tgt:
            continue
        triple_key = (src, " ".join(phrase.lower().split()), tgt)
        if triple_key in seen_triples:
            continue
        seen_triples.add(triple_key)
        is_cross = True if force_cross_link else bool(item.get("is_cross_link", False))
        parsed.append(
            NovakProposition(
                from_concept=src,
                linking_phrase=phrase,
                to_concept=tgt,
                proposition_type=_coerce_prop_type(item.get("proposition_type")),
                is_cross_link=is_cross,
                layout_hint=_coerce_layout_hint(item.get("layout_hint")),
                rationale=str(item["rationale"]).strip() if item.get("rationale") else None,
            )
        )
    return parsed


def sanitize_graph_ir(
    brief: FocusBrief,
    raw_concepts: Any,
    raw_propositions: Any,
    *,
    raw_branch_order: Any = None,
    raw_parking_lot: Any = None,
) -> NovakGraphIR:
    """Assemble and deterministically sanitize a NovakGraphIR from raw LLM dicts."""
    default_branch = brief.branch_groups[0] if brief.branch_groups else "main"
    concepts, alias_to_id = _parse_concepts_payload(
        raw_concepts,
        root_concept_fallback=brief.root_concept,
        default_branch=default_branch,
    )
    propositions = _parse_propositions_payload(raw_propositions, alias_to_id)

    branch_order: list[str] = []
    if isinstance(raw_branch_order, list):
        for group in raw_branch_order:
            text = str(group).strip()
            if text and text != "root" and text not in branch_order:
                branch_order.append(text)
    for group in brief.branch_groups:
        if group and group != "root" and group not in branch_order:
            branch_order.append(group)

    parking_lot: list[str] = []
    concept_labels_lower = {" ".join(c.label.lower().split()) for c in concepts}
    if isinstance(raw_parking_lot, list):
        for item in raw_parking_lot:
            text = _clean_concept_label(str(item))
            if text and " ".join(text.lower().split()) not in concept_labels_lower and text not in parking_lot:
                parking_lot.append(text)

    root_id = next((c.id for c in concepts if c.level == 0), concepts[0].id)
    return NovakGraphIR(
        focus_question=brief.focus_question,
        language=brief.language,
        domain=brief.domain,
        root_concept_id=root_id,
        branch_order=branch_order,
        concepts=concepts,
        propositions=propositions,
        parking_lot=parking_lot,
    )


def _merge_cross_links(
    base_ir: NovakGraphIR,
    raw_cross_links: Any,
) -> NovakGraphIR:
    """Merge valid non-duplicate Stage 4 cross-links into the backbone NovakGraphIR."""
    alias_to_id: dict[str, str] = {}
    for concept in base_ir.concepts:
        alias_to_id[concept.id] = concept.id
        alias_to_id[" ".join(concept.label.lower().split())] = concept.id
        for variant in concept.variants:
            alias_to_id[" ".join(variant.lower().split())] = concept.id

    new_links = _parse_propositions_payload(raw_cross_links, alias_to_id, force_cross_link=True)
    concept_ids = {c.id for c in base_ir.concepts}
    existing_pairs = {(p.from_concept, p.to_concept) for p in base_ir.propositions}

    merged = list(base_ir.propositions)
    for link in new_links:
        if link.from_concept not in concept_ids or link.to_concept not in concept_ids:
            continue
        if (link.from_concept, link.to_concept) in existing_pairs:
            continue
        existing_pairs.add((link.from_concept, link.to_concept))
        merged.append(link)

    return base_ir.model_copy(update={"propositions": merged})


def _needs_critic_refinement(
    report: NovakValidationReport,
    *,
    always_run_semantic_audit: bool,
    round_index: int,
) -> bool:
    """Decide whether another Stage 5 critic refinement round is warranted."""
    if not report.is_valid:
        return True
    if any(issue.code in ACTIONABLE_WARNING_CODES for issue in report.issues):
        return True
    if always_run_semantic_audit and round_index == 0:
        return True
    return False


def _quality_rank_key(report: NovakValidationReport) -> tuple[int, int, int, int]:
    """Comparable tuple where strictly larger means higher graph quality."""
    error_count = sum(1 for issue in report.issues if issue.severity == "error")
    warning_count = sum(1 for issue in report.issues if issue.severity == "warning")
    net_bonus = 1 if report.metrics.topology_class == "Net" else 0
    return (
        1 if report.is_valid else 0,
        net_bonus,
        -error_count * 10 - warning_count,
        report.score.total_score,
    )


async def run_novak_generation_pipeline(
    user_prompt: str,
    *,
    llm_caller: LLMStageCaller,
    language: str = "zh",
    reference_text: str | None = None,
    config: NovakPipelineConfig | None = None,
    event_emit: EventEmitter | None = None,
    cancel_event: asyncio.Event | None = None,
    model: str | None = None,
) -> NovakPipelineResult:
    """
    Execute the end-to-end 5-stage Novak LLM pipeline + deterministic compiler.

    Stages:
    1. Focus Analyzer -> FocusBrief + branch specs
    2. Parking Lot & Ranker -> 14-22 ranked concepts + parking lot
    3. Backbone Builder -> top-down hierarchical DAG propositions
    4. Cross-Link Synthesizer -> 2-4 cross-branch integrative links
    5. Critic & Refine (0..max_critic_rounds) -> targeted fix on validator diagnostics
    6. Compile -> M2 validate + fold + Sugiyama layout + MindGraph Canvas Spec + CXL
    """
    cfg = config or NovakPipelineConfig()
    resolved_lang = detect_prompt_language(user_prompt, fallback=language or "zh")
    stage_total = 5
    stages_completed: list[str] = []
    repair_summaries: list[str] = []

    # Stage 1: Focus Analyzer
    await _emit_stage_progress(
        event_emit,
        stage_key="focus_analyzer",
        stage_index=1,
        stage_total=stage_total,
        topic=user_prompt.strip()[:80],
        language=resolved_lang,
        model=model,
    )
    focus_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="focus_analyzer",
            prompt=build_focus_analyzer_prompt(
                user_prompt,
                language=resolved_lang,
                reference_text=reference_text,
            ),
            max_tokens=cfg.focus_max_tokens,
            temperature=0.3,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    brief, branch_specs = _parse_focus_stage(
        focus_data,
        user_prompt=user_prompt,
        language=resolved_lang,
    )
    stages_completed.append("focus_analyzer")

    # Stage 2: Parking Lot & Hierarchy Ranker
    await _emit_stage_progress(
        event_emit,
        stage_key="parking_lot",
        stage_index=2,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    parking_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="parking_lot",
            prompt=build_parking_lot_prompt(
                brief,
                branch_specs,
                reference_text=reference_text,
            ),
            max_tokens=cfg.parking_lot_max_tokens,
            temperature=0.4,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    stage2_ir = sanitize_graph_ir(
        brief,
        parking_data.get("concepts"),
        [],
        raw_branch_order=parking_data.get("branch_order"),
        raw_parking_lot=parking_data.get("parking_lot"),
    )
    stages_completed.append("parking_lot")

    # Stage 3: Hierarchical Backbone Builder
    await _emit_stage_progress(
        event_emit,
        stage_key="backbone",
        stage_index=3,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    backbone_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="backbone",
            prompt=build_backbone_prompt(brief, stage2_ir.concepts),
            max_tokens=cfg.backbone_max_tokens,
            temperature=0.3,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    backbone_ir = sanitize_graph_ir(
        brief,
        [c.model_dump() for c in stage2_ir.concepts],
        backbone_data.get("propositions"),
        raw_branch_order=stage2_ir.branch_order,
        raw_parking_lot=stage2_ir.parking_lot,
    )
    stages_completed.append("backbone")

    # Stage 4: Cross-Link Synthesizer
    await _emit_stage_progress(
        event_emit,
        stage_key="cross_links",
        stage_index=4,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    cross_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="cross_links",
            prompt=build_cross_links_prompt(
                brief,
                backbone_ir.concepts,
                backbone_ir.branch_order,
                backbone_ir.propositions,
            ),
            max_tokens=cfg.cross_links_max_tokens,
            temperature=0.4,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    current_ir = _merge_cross_links(backbone_ir, cross_data.get("cross_links"))
    stages_completed.append("cross_links")

    # Stage 5: Deterministic Validator + Bounded Critic-Refine Loop
    best_ir = current_ir
    best_report = validate_novak_graph(best_ir, config=cfg.validator_config)
    critic_rounds_used = 0

    for round_idx in range(cfg.max_critic_rounds):
        if not _needs_critic_refinement(
            best_report,
            always_run_semantic_audit=cfg.always_run_semantic_audit,
            round_index=round_idx,
        ):
            break

        await _emit_stage_progress(
            event_emit,
            stage_key="critic_refine",
            stage_index=5,
            stage_total=stage_total,
            topic=brief.focus_question,
            language=brief.language,
            model=model,
        )
        critic_data = await _invoke_json_stage(
            llm_caller,
            LLMStageRequest(
                stage_name=f"critic_refine_r{round_idx + 1}",
                prompt=build_critic_refine_prompt(best_ir, best_report),
                max_tokens=cfg.critic_max_tokens,
                temperature=0.2,
            ),
            max_retries=cfg.max_json_retries_per_stage,
            cancel_event=cancel_event,
        )
        critic_rounds_used += 1
        stages_completed.append(f"critic_refine_r{round_idx + 1}")
        summary = str(critic_data.get("repair_summary") or "").strip()
        if summary:
            repair_summaries.append(summary)

        candidate_ir = sanitize_graph_ir(
            brief,
            critic_data.get("concepts") or [c.model_dump() for c in best_ir.concepts],
            critic_data.get("propositions") or [p.model_dump() for p in best_ir.propositions],
            raw_branch_order=critic_data.get("branch_order") or best_ir.branch_order,
            raw_parking_lot=critic_data.get("parking_lot") or best_ir.parking_lot,
        )
        candidate_report = validate_novak_graph(candidate_ir, config=cfg.validator_config)

        if _quality_rank_key(candidate_report) >= _quality_rank_key(best_report):
            best_ir = candidate_ir
            best_report = candidate_report
        else:
            logger.info(
                "Novak critic round %d did not improve quality rank; retaining prior IR.",
                round_idx + 1,
            )

    # Final deterministic compile: fold -> Sugiyama layout -> Canvas Spec + CXL
    await _emit_stage_progress(
        event_emit,
        stage_key="compile_layout",
        stage_index=5,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    compiled = compile_novak_ir_to_mindgraph_spec(
        best_ir,
        validator_config=cfg.validator_config,
        layout_config=cfg.layout_config,
    )
    stages_completed.append("compile_layout")

    # Enrich novak_meta with pipeline provenance.
    novak_meta = compiled.canvas_spec.setdefault("novak_meta", {})
    novak_meta["criticRoundsUsed"] = critic_rounds_used
    novak_meta["stagesCompleted"] = list(stages_completed)
    novak_meta["repairSummaries"] = list(repair_summaries)
    novak_meta["originalQuery"] = brief.original_query

    return NovakPipelineResult(
        focus_brief=brief,
        graph_ir=best_ir,
        compiled=compiled,
        critic_rounds_used=critic_rounds_used,
        stages_completed=stages_completed,
        repair_summaries=repair_summaries,
    )
