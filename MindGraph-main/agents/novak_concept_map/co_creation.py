"""
Isolated Human-AI Co-Creation pipeline for Novak hierarchical concept maps.

When the user supplies collaborative terms (concepts and/or linking phrases)
alongside a focus question, this module runs a dedicated co-creation workflow
that reuses the deterministic core (sanitizer, validator, bipartite folder,
Sugiyama layout, MindGraph adapter) while leaving the standard auto-generation
pipeline (`pipeline.py`, `prompts.py`, `validator.py`) 100% untouched.

Design guarantees:
1. Strict verbatim preservation by default; AI may adjust a term ONLY when it
   contains an input error/typo or would harm concept-map structure/accuracy,
   and must record the explicit original -> final mapping.
2. Four-layer coverage assurance:
   - Layer 1: Stage-1 role classification (concept vs linking_phrase) & branch weaving
   - Layer 2: Stage-2 deterministic concept injection guard + Stage-3/4 phrase prompts
   - Layer 3: Co-creation validator gate (`MISSING_USER_REQUIRED_TERM`) + exemptions +
     Stage-5a anti-drop patch guard
   - Layer 4: Final targeted LLM + deterministic fallback inserter (100% coverage)
3. Canvas node annotation (`coCreatedUserTerm`, `coCreatedOriginalTerm`,
   `coCreatedAdjusted`) so the frontend renders a subtle visual highlight on
   both concept nodes and linking phrases contributed by the user.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from dataclasses import dataclass, replace
from typing import Any, Literal

from agents.core.generate_events import EventEmitter
from agents.novak_concept_map.mindgraph_adapter import compile_novak_ir_to_mindgraph_spec
from agents.novak_concept_map.pipeline import (
    PASSTHROUGH_LLM_ERRORS,
    LLMStageCaller,
    LLMStageRequest,
    NovakPipelineConfig,
    NovakPipelineResult,
    _clean_concept_label,
    _emit_stage_progress,
    _invoke_json_stage,
    _merge_cross_links,
    _needs_critic_refinement,
    _parse_focus_stage,
    _parse_semantic_audit_patches,
    _quality_rank_key,
    apply_semantic_audit_patches,
    detect_prompt_language,
    normalize_linking_phrase,
    preserve_user_focus_question,
    sanitize_graph_ir,
)
from agents.novak_concept_map.prompts import (
    build_backbone_prompt,
    build_critic_refine_prompt,
    build_cross_links_prompt,
    build_focus_analyzer_prompt,
    build_parking_lot_prompt,
    build_semantic_fact_audit_prompt,
    is_zh_language,
)
from agents.novak_concept_map.schema import (
    FocusBrief,
    NovakConcept,
    NovakGraphIR,
    NovakProposition,
    NovakValidationReport,
    SemanticAuditPatch,
    ValidationIssue,
)
from agents.novak_concept_map.validator import (
    ValidatorConfig,
    validate_novak_graph,
)
from services.utils.error_types import JSON_PARSE_ERRORS, LLM_CALL_FAILURES

logger = logging.getLogger(__name__)

CoCreationRole = Literal["concept", "linking_phrase"]

MAX_COLLABORATIVE_TERMS = 25
MAX_COLLABORATIVE_TERM_LENGTH = 40

_TERM_SPLIT_RE = re.compile(r"[，,、；;\r\n]+")
_COMPACT_RE = re.compile(r"[\s《》〈〉「」『』“”\"'‘’()（）\[\]【】,，、。：:·\-—…\.]+")

# Fallback cues only used when Stage 1 omits a term from collaborative_term_plans.
_OBVIOUS_LINKING_PHRASE_CUES: frozenset[str] = frozenset(
    {
        "导致",
        "引起",
        "引发",
        "决定",
        "决定于",
        "取决于",
        "影响",
        "促进",
        "抑制",
        "转化为",
        "转化成",
        "产生",
        "形成",
        "包含",
        "包括",
        "分为",
        "属于",
        "需要",
        "依赖",
        "依赖于",
        "通过",
        "例如",
        "比如",
        "用于",
        "作用于",
        "causes",
        "leads to",
        "determines",
        "depends on",
        "produces",
        "includes",
        "contains",
        "requires",
        "converts into",
        "for example",
        "such as",
    }
)

_EXEMPTIBLE_USER_TERM_ISSUE_CODES: frozenset[str] = frozenset(
    {
        "BANNED_LINKING_PHRASE",
        "LINKING_PHRASE_TOO_LONG",
        "CONCEPT_TOO_LONG",
        "EXCESSIVE_ABSTRACT_JARGON",
    }
)


@dataclass(frozen=True)
class CoCreationTermPlan:
    """Resolved role and rendering target for one user-provided collaborative term."""

    original_term: str
    role: CoCreationRole
    final_text: str
    adjusted: bool = False
    adjustment_reason: str = ""
    suggested_branch: str = ""


@dataclass(frozen=True)
class CoCreationCoverageItem:
    """Coverage evaluation result for a single CoCreationTermPlan."""

    plan: CoCreationTermPlan
    matched_as: CoCreationRole | None
    matched_concept_ids: list[str]
    matched_proposition_indices: list[int]

    @property
    def is_covered(self) -> bool:
        """True when the term appears as either a concept node or a linking phrase."""
        return self.matched_as is not None


def _compact_norm(text: str) -> str:
    """Normalize text for reliable substring/equality comparisons across punctuation."""
    return _COMPACT_RE.sub("", (text or "").strip().lower())


def _term_matches_text(candidate_text: str, target_term: str) -> bool:
    """Return True when target_term visibly appears in candidate_text."""
    norm_candidate = " ".join((candidate_text or "").strip().lower().split())
    norm_target = " ".join((target_term or "").strip().lower().split())
    if not norm_candidate or not norm_target:
        return False
    if norm_target == norm_candidate or norm_target in norm_candidate:
        return True
    compact_candidate = _compact_norm(candidate_text)
    compact_target = _compact_norm(target_term)
    if not compact_candidate or not compact_target:
        return False
    return compact_target == compact_candidate or compact_target in compact_candidate


def normalize_collaborative_terms(raw_terms: Any) -> list[str]:
    """Parse, trim, deduplicate, and cap user-supplied collaborative terms."""
    if raw_terms is None:
        return []
    candidates: list[str] = []
    if isinstance(raw_terms, str):
        candidates.extend(_TERM_SPLIT_RE.split(raw_terms))
    elif isinstance(raw_terms, (list, tuple)):
        for item in raw_terms:
            if not isinstance(item, str):
                continue
            candidates.extend(_TERM_SPLIT_RE.split(item))
    else:
        return []

    cleaned: list[str] = []
    seen: set[str] = set()
    for part in candidates:
        term = " ".join(part.strip().split())
        if not term:
            continue
        if len(term) > MAX_COLLABORATIVE_TERM_LENGTH:
            term = term[:MAX_COLLABORATIVE_TERM_LENGTH].strip()
        if not term:
            continue
        key = term.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(term)
        if len(cleaned) >= MAX_COLLABORATIVE_TERMS:
            break
    return cleaned


def _guess_fallback_role(term: str) -> CoCreationRole:
    """Heuristic fallback role used only if Stage 1 omits a term."""
    lowered = term.strip().lower()
    if lowered in _OBVIOUS_LINKING_PHRASE_CUES:
        return "linking_phrase"
    if "……" in term or "..." in term:
        return "linking_phrase"
    return "concept"


# ---------------------------------------------------------------------------
# Layer 1: Prompt augmenters (pure wrappers around prompts.py; never mutate it)
# ---------------------------------------------------------------------------


def augment_focus_prompt_for_co_creation(
    base_prompt: str,
    terms: list[str],
    *,
    language: str,
) -> str:
    """Append co-creation term classification rules onto Stage 1 prompt."""
    terms_json = json.dumps(terms, ensure_ascii=False)
    if is_zh_language(language):
        return (
            f"{base_prompt}\n\n"
            "【人机协作必含词汇分配规则（最高优先级）】\n"
            f"用户额外指定了以下必须出现在最终概念图中的词汇：{terms_json}\n"
            "请在返回的 JSON 对象中额外新增一个字段 `collaborative_term_plans`（数组），"
            "对上述**每一个**词汇逐一分配角色与展示文本：\n"
            "```json\n"
            '  "collaborative_term_plans": [\n'
            "    {\n"
            '      "original_term": "用户原词",\n'
            '      "role": "concept 或 linking_phrase",\n'
            '      "final_text": "最终写入图中的文本",\n'
            '      "adjusted": false,\n'
            '      "adjustment_reason": "",\n'
            '      "suggested_branch": "最适合归属的 branch_groups id（仅 concept 需要）"\n'
            "    }\n"
            "  ]\n"
            "```\n"
            "严格遵守以下规则：\n"
            "1. **全量覆盖**：用户提供的每个词都必须在 `collaborative_term_plans` 中出现且仅出现一次，不可遗漏。\n"
            "2. **角色判断**：名词/概念/现象/公式/具体实例设为 `concept`；动词/介词关系短语（如「决定于」「导致」「转化为」「例如」）设为 `linking_phrase`。\n"
            "3. **原词优先原则**：绝大多数情况下必须严格保持 `final_text == original_term` 且 `adjusted: false`，"
            "严禁无故同义改写、润色或加修饰（例如不要把「决定于」改成「取决于」，不要把「地轴倾斜」改成「地轴倾角变化」）。\n"
            "4. **例外微调机制**：仅当该词存在明显错别字/笔误（如「光和作用」→「光合作用」）、"
            "明显学科事实错误、或过长句子会破坏概念图生成时，才允许设 `adjusted: true`，给出最小幅度的修正后 `final_text`，"
            "并在 `adjustment_reason` 中用一句话写明修改原因。\n"
            "5. 请在 `branch_groups` 规划中自然覆盖所有 `concept` 角色的用户词汇，不要把它们边缘化。\n"
        )

    return (
        f"{base_prompt}\n\n"
        "[Human-AI Co-Creation Required Terms (Highest Priority)]\n"
        f"The user requires every one of these terms to appear in the final concept map: {terms_json}\n"
        "Include an additional JSON array field `collaborative_term_plans` with one entry per term:\n"
        "```json\n"
        '  "collaborative_term_plans": [\n'
        "    {\n"
        '      "original_term": "exact user term",\n'
        '      "role": "concept | linking_phrase",\n'
        '      "final_text": "exact final text to render",\n'
        '      "adjusted": false,\n'
        '      "adjustment_reason": "",\n'
        '      "suggested_branch": "best matching branch_groups id (for concepts)"\n'
        "    }\n"
        "  ]\n"
        "```\n"
        "Rules:\n"
        "1. Every user term MUST appear exactly once in `collaborative_term_plans`.\n"
        "2. Assign `concept` to entities/phenomena/principles/examples, and `linking_phrase` to relational verbs/prepositions.\n"
        "3. Verbatim by default: keep `final_text == original_term` and `adjusted: false` whenever the term is valid; "
        "do NOT paraphrase valid user terms.\n"
        "4. Exception only for errors/conflicts: set `adjusted: true` with a minimal correction and brief `adjustment_reason` "
        "ONLY if the input has an obvious typo/spelling error, factual error, or would break concept-map structure.\n"
        "5. Ensure `branch_groups` naturally accommodates all `concept`-role user terms.\n"
    )


def parse_co_creation_plans(
    focus_data: dict[str, Any],
    raw_terms: list[str],
    branch_ids: list[str],
) -> list[CoCreationTermPlan]:
    """Parse Stage 1 collaborative_term_plans, guaranteeing 1-to-1 coverage of raw_terms."""
    raw_plans = focus_data.get("collaborative_term_plans")
    plan_by_key: dict[str, dict[str, Any]] = {}
    if isinstance(raw_plans, list):
        for item in raw_plans:
            if not isinstance(item, dict):
                continue
            orig = " ".join(str(item.get("original_term") or "").strip().split())
            if orig:
                plan_by_key[orig.lower()] = item
                plan_by_key[_compact_norm(orig)] = item

    valid_branches = set(branch_ids)
    default_branch = branch_ids[0] if branch_ids else "main"
    resolved: list[CoCreationTermPlan] = []

    for term in raw_terms:
        item = plan_by_key.get(term.lower()) or plan_by_key.get(_compact_norm(term))
        if item is None:
            resolved.append(
                CoCreationTermPlan(
                    original_term=term,
                    role=_guess_fallback_role(term),
                    final_text=term,
                    adjusted=False,
                    adjustment_reason="",
                    suggested_branch=default_branch,
                )
            )
            continue

        raw_role = str(item.get("role") or "").strip().lower()
        role: CoCreationRole = (
            "linking_phrase"
            if raw_role in ("linking_phrase", "linking", "phrase", "relation", "连接词")
            else "concept"
        )
        raw_final = " ".join(str(item.get("final_text") or "").strip().split())
        if role == "linking_phrase":
            raw_final = normalize_linking_phrase(raw_final)
        else:
            raw_final = _clean_concept_label(raw_final)

        explicit_adjusted = bool(item.get("adjusted", False))
        reason = " ".join(str(item.get("adjustment_reason") or "").strip().split())[:120]

        # Enforce verbatim-by-default: only accept text change if AI explicitly
        # flagged adjusted=True with a non-empty reason (typo/error/conflict).
        if (
            explicit_adjusted
            and reason
            and raw_final
            and _compact_norm(raw_final) != _compact_norm(term)
        ):
            final_text = raw_final
            adjusted = True
        else:
            final_text = normalize_linking_phrase(term) if role == "linking_phrase" else term
            adjusted = False
            reason = ""

        suggested_branch = str(item.get("suggested_branch") or "").strip()
        if suggested_branch not in valid_branches:
            suggested_branch = default_branch

        resolved.append(
            CoCreationTermPlan(
                original_term=term,
                role=role,
                final_text=final_text,
                adjusted=adjusted,
                adjustment_reason=reason,
                suggested_branch=suggested_branch,
            )
        )

    return resolved


def augment_parking_lot_prompt_for_co_creation(
    base_prompt: str,
    term_plans: list[CoCreationTermPlan],
    *,
    language: str,
) -> str:
    """Inject required concept terms into Stage 2 prompt."""
    concept_plans = [p for p in term_plans if p.role == "concept"]
    if not concept_plans:
        return base_prompt

    lines = [
        f"- 「{p.final_text}」" + (f"（建议分支：{p.suggested_branch}）" if p.suggested_branch else "")
        for p in concept_plans
    ]
    if is_zh_language(language):
        min_count = max(14, len(concept_plans) + 4)
        max_count = max(22, len(concept_plans) + 8)
        return (
            f"{base_prompt}\n\n"
            "【人机协作必含概念硬约束（必须 100% 保留）】\n"
            "以下由用户指定的概念必须**逐一、原样**出现在返回的 `concepts` 数组中（禁止遗漏、禁止同义替换、禁止丢进 `parking_lot`）：\n"
            + "\n".join(lines)
            + f"\n- 若用户指定的概念与总概念高度重合，可直接作为 Level-0 根概念；其余按逻辑层级自然排入 Level 1~4。\n"
            f"- 本次概念池规模可按需调整为 {min_count}~{max_count} 个，确保既完整覆盖用户必含概念，又保持概念图清晰分层。\n"
        )

    en_lines = [
        f'- "{p.final_text}"' + (f" (suggested branch: {p.suggested_branch})" if p.suggested_branch else "")
        for p in concept_plans
    ]
    min_count = max(14, len(concept_plans) + 4)
    max_count = max(22, len(concept_plans) + 8)
    return (
        f"{base_prompt}\n\n"
        "[Human-AI Co-Creation Required Concepts (Hard Constraint)]\n"
        "Every user-required concept below MUST appear **verbatim** in the returned `concepts` list "
        "(never omit, paraphrase, or demote them to `parking_lot`):\n"
        + "\n".join(en_lines)
        + f"\n- Target total concept count may expand to {min_count}-{max_count} so all user concepts fit cleanly.\n"
    )


def ensure_required_concepts_in_stage2(
    stage2_ir: NovakGraphIR,
    term_plans: list[CoCreationTermPlan],
    brief: FocusBrief,
) -> NovakGraphIR:
    """Deterministically inject any concept-role user term omitted by Stage 2 before Stage 3 runs."""
    concept_plans = [p for p in term_plans if p.role == "concept"]
    if not concept_plans:
        return stage2_ir

    concepts = list(stage2_ir.concepts)
    used_ids = {c.id for c in concepts}
    branch_order = list(stage2_ir.branch_order) or list(brief.branch_groups) or ["main"]
    branch_counts: dict[str, int] = {b: 0 for b in branch_order}
    for c in concepts:
        if c.level > 0 and c.branch_group in branch_counts:
            branch_counts[c.branch_group] += 1

    next_num = len(concepts) + 1
    injected = False
    for plan in concept_plans:
        if any(_term_matches_text(c.label, plan.final_text) for c in concepts):
            continue
        while f"c{next_num}" in used_ids:
            next_num += 1
        cid = f"c{next_num}"
        used_ids.add(cid)
        next_num += 1

        target_branch = (
            plan.suggested_branch
            if plan.suggested_branch in branch_counts
            else min(branch_order, key=lambda b: branch_counts.get(b, 0))
        )
        branch_counts[target_branch] = branch_counts.get(target_branch, 0) + 1
        concepts.append(
            NovakConcept(
                id=cid,
                label=plan.final_text,
                level=2,
                branch_group=target_branch,
                node_type="concept",
            )
        )
        injected = True
        logger.info(
            "Co-creation Stage-2 guard injected missing user concept %s='%s' into branch '%s'.",
            cid,
            plan.final_text,
            target_branch,
        )

    if not injected:
        return stage2_ir
    return stage2_ir.model_copy(update={"concepts": concepts})


def augment_backbone_prompt_for_co_creation(
    base_prompt: str,
    term_plans: list[CoCreationTermPlan],
    concepts: list[NovakConcept],
    *,
    language: str,
) -> str:
    """Inject required linking phrases and required concept connectivity rules into Stage 3."""
    phrase_plans = [p for p in term_plans if p.role == "linking_phrase"]
    concept_plans = [p for p in term_plans if p.role == "concept"]

    matched_concept_ids = [
        f"{c.id}({c.label})"
        for c in concepts
        if any(_term_matches_text(c.label, p.final_text) for p in concept_plans)
    ]

    parts: list[str] = []
    if is_zh_language(language):
        parts.append("\n\n【人机协作硬约束】")
        if matched_concept_ids:
            parts.append(
                f"- 以下用户必含概念节点必须全部连入有意义的上下级命题中，严禁孤立：{', '.join(matched_concept_ids)}。"
            )
        if phrase_plans:
            phrases_str = "、".join(f"「{p.final_text}」" for p in phrase_plans)
            parts.append(
                f"- 以下由用户指定的连接词必须**原样使用**在至少一条语义合理的命题的 `linking_phrase` 中（严禁同义改写或遗漏）：{phrases_str}。"
            )
    else:
        parts.append("\n\n[Human-AI Co-Creation Hard Constraints]")
        if matched_concept_ids:
            parts.append(
                f"- Every user-required concept must be connected into meaningful propositions (no orphans): {', '.join(matched_concept_ids)}."
            )
        if phrase_plans:
            phrases_str = ", ".join(f'"{p.final_text}"' for p in phrase_plans)
            parts.append(
                f"- Every user-required linking phrase MUST be used **verbatim** on at least one semantically valid proposition: {phrases_str}."
            )

    return base_prompt + "\n".join(parts)


def augment_cross_links_prompt_for_co_creation(
    base_prompt: str,
    unused_phrase_plans: list[CoCreationTermPlan],
    *,
    language: str,
) -> str:
    """Ask Stage 4 cross-links to incorporate any user linking phrases not yet used in Stage 3."""
    if not unused_phrase_plans:
        return base_prompt
    if is_zh_language(language):
        phrases_str = "、".join(f"「{p.final_text}」" for p in unused_phrase_plans)
        return (
            f"{base_prompt}\n\n"
            "【人机协作未用连接词补齐要求】\n"
            f"以下用户指定的连接词在主干命题中尚未用到，请优先在跨分支交叉连接中**原样使用**它们：{phrases_str}。\n"
        )
    phrases_str = ", ".join(f'"{p.final_text}"' for p in unused_phrase_plans)
    return (
        f"{base_prompt}\n\n"
        "[Human-AI Co-Creation Remaining Linking Phrases]\n"
        f"The following user-required linking phrases have not been used yet — incorporate them **verbatim** in cross-links: {phrases_str}.\n"
    )


def augment_critic_prompt_for_co_creation(
    base_prompt: str,
    term_plans: list[CoCreationTermPlan],
    missing_plans: list[CoCreationTermPlan],
    *,
    language: str,
) -> str:
    """Protect user terms and explicitly list any missing terms for Stage 5 Critic."""
    all_terms = [p.final_text for p in term_plans]
    if is_zh_language(language):
        block = [
            "\n\n【人机协作必含词保护与补全要求（最高优先级）】",
            f"- 以下用户指定词汇受保护，修复过程中严禁删除或随意改写：{'、'.join(f'「{t}」' for t in all_terms)}。",
        ]
        if missing_plans:
            missing_desc = "、".join(
                f"「{p.final_text}」({'概念节点' if p.role == 'concept' else '连接词'})"
                for p in missing_plans
            )
            block.append(
                f"- 当前以下用户词汇尚未出现在图中，必须在本次修复中自然补入（保持原词）：{missing_desc}。"
            )
        return base_prompt + "\n".join(block)

    block = [
        "\n\n[Human-AI Co-Creation Protection & Repair (Highest Priority)]",
        f"- Protected user terms (do NOT drop or paraphrase): {', '.join(all_terms)}.",
    ]
    if missing_plans:
        missing_desc = ", ".join(f'"{p.final_text}" ({p.role})' for p in missing_plans)
        block.append(
            f"- Still missing from the graph — you MUST integrate each term naturally and verbatim: {missing_desc}."
        )
    return base_prompt + "\n".join(block)


def augment_fact_audit_prompt_for_co_creation(
    base_prompt: str,
    term_plans: list[CoCreationTermPlan],
    *,
    language: str,
) -> str:
    """Protect user-provided terms from unnecessary rewrites during Stage 5a fact audit."""
    all_terms = [p.final_text for p in term_plans]
    if is_zh_language(language):
        return (
            f"{base_prompt}\n\n"
            "【人机协作词保护】\n"
            f"以下词汇由用户显式指定：{'、'.join(f'「{t}」' for t in all_terms)}。\n"
            "严禁删除或无故改写这些词；仅当某词本身存在明确错别字或严重学科错误时，才允许给出最小化修正并在 reason 中注明「修正输入有误」。\n"
        )
    return (
        f"{base_prompt}\n\n"
        "[Human-AI Co-Creation Protection]\n"
        f"Protected user-requested terms: {', '.join(all_terms)}.\n"
        "Never delete or casually paraphrase these terms; modify one ONLY to fix an undeniable typo or factual error (note it in reason).\n"
    )


# ---------------------------------------------------------------------------
# Layer 3: Coverage evaluator, co-creation validator gate, and Stage 5a guard
# ---------------------------------------------------------------------------


def evaluate_co_creation_coverage(
    graph_ir: NovakGraphIR,
    term_plans: list[CoCreationTermPlan],
) -> list[CoCreationCoverageItem]:
    """Check whether each user term appears as a concept node or a linking phrase."""
    results: list[CoCreationCoverageItem] = []
    for plan in term_plans:
        targets = [plan.final_text]
        if not plan.adjusted and plan.original_term not in targets:
            targets.append(plan.original_term)

        concept_hits = [
            c.id
            for c in graph_ir.concepts
            if any(_term_matches_text(c.label, target) for target in targets)
        ]
        prop_hits = [
            idx
            for idx, prop in enumerate(graph_ir.propositions)
            if any(_term_matches_text(prop.linking_phrase, target) for target in targets)
        ]

        matched_as: CoCreationRole | None = None
        if plan.role == "linking_phrase":
            if prop_hits:
                matched_as = "linking_phrase"
            elif concept_hits:
                matched_as = "concept"
        else:
            if concept_hits:
                matched_as = "concept"
            elif prop_hits:
                matched_as = "linking_phrase"

        results.append(
            CoCreationCoverageItem(
                plan=plan,
                matched_as=matched_as,
                matched_concept_ids=concept_hits,
                matched_proposition_indices=prop_hits,
            )
        )
    return results


def build_co_creation_validator_config(
    base_config: ValidatorConfig,
    term_plans: list[CoCreationTermPlan],
) -> ValidatorConfig:
    """Expand concept-count bounds only when the user supplied many required concepts."""
    concept_count = sum(1 for p in term_plans if p.role == "concept")
    if concept_count <= 10:
        return base_config
    return replace(
        base_config,
        max_concepts_recommended=max(base_config.max_concepts_recommended, concept_count + 10),
        max_concepts_hard=max(base_config.max_concepts_hard, concept_count + 16),
    )


def validate_co_creation_graph(
    graph_ir: NovakGraphIR,
    term_plans: list[CoCreationTermPlan],
    *,
    base_config: ValidatorConfig,
) -> NovakValidationReport:
    """Validate Novak IR with user-term exemptions and MISSING_USER_REQUIRED_TERM gate."""
    effective_cfg = build_co_creation_validator_config(base_config, term_plans)
    base_report = validate_novak_graph(graph_ir, config=effective_cfg)

    protected_concept_ids: set[str] = set()
    protected_phrases: set[str] = set()
    for plan in term_plans:
        for c in graph_ir.concepts:
            if _term_matches_text(c.label, plan.final_text):
                protected_concept_ids.add(c.id)
        protected_phrases.add(_compact_norm(plan.final_text))

    filtered_issues: list[ValidationIssue] = []
    for issue in base_report.issues:
        if issue.code in _EXEMPTIBLE_USER_TERM_ISSUE_CODES:
            if issue.code in ("CONCEPT_TOO_LONG", "EXCESSIVE_ABSTRACT_JARGON"):
                if issue.target_ids and all(tid in protected_concept_ids for tid in issue.target_ids):
                    continue
            if issue.code in ("BANNED_LINKING_PHRASE", "LINKING_PHRASE_TOO_LONG"):
                if any(p and p in _compact_norm(issue.message) for p in protected_phrases):
                    continue
        filtered_issues.append(issue)

    coverage = evaluate_co_creation_coverage(graph_ir, term_plans)
    missing = [item.plan for item in coverage if not item.is_covered]
    if missing:
        missing_labels = ", ".join(p.final_text for p in missing)
        filtered_issues.append(
            ValidationIssue(
                code="MISSING_USER_REQUIRED_TERM",
                severity="error",
                message=(
                    f"User-required collaborative term(s) missing from concept map: "
                    f"{missing_labels}; every term must appear verbatim as a concept node or linking phrase."
                ),
            )
        )

    is_valid = all(issue.severity != "error" for issue in filtered_issues)
    return base_report.model_copy(update={"is_valid": is_valid, "issues": filtered_issues})


def _apply_co_creation_safe_audit_patches(
    graph_ir: NovakGraphIR,
    base_report: NovakValidationReport,
    patches: list[SemanticAuditPatch],
    term_plans: list[CoCreationTermPlan],
    *,
    validator_config: ValidatorConfig,
) -> tuple[NovakGraphIR, NovakValidationReport, list[CoCreationTermPlan], list[str]]:
    """Apply Stage 5a patches one-by-one while preventing accidental drops of user terms."""
    if not patches:
        return graph_ir, base_report, term_plans, []

    working_ir = graph_ir
    working_report = base_report
    working_plans = list(term_plans)
    applied_summaries: list[str] = []

    for patch in patches:
        prev_coverage = evaluate_co_creation_coverage(working_ir, working_plans)
        prev_covered = sum(1 for item in prev_coverage if item.is_covered)

        cand_ir, _raw_report, summaries = apply_semantic_audit_patches(
            working_ir,
            working_report,
            [patch],
            validator_config=validator_config,
        )
        if not summaries:
            continue

        cand_plans = list(working_plans)
        cand_coverage = evaluate_co_creation_coverage(cand_ir, cand_plans)
        cand_covered = sum(1 for item in cand_coverage if item.is_covered)

        if cand_covered < prev_covered:
            # Allow a genuine typo/error correction on a single renamed/rephrased term
            # if Stage 5a explicitly provided a correction reason; reject deletions.
            if patch.op == "rename_concept" and patch.new_label and patch.reason:
                updated_plans: list[CoCreationTermPlan] = []
                recovered = False
                for item in prev_coverage:
                    if (
                        item.is_covered
                        and patch.concept_id
                        and patch.concept_id in item.matched_concept_ids
                        and not any(
                            _term_matches_text(c.label, item.plan.final_text)
                            for c in cand_ir.concepts
                        )
                    ):
                        updated_plans.append(
                            replace(
                                item.plan,
                                final_text=_clean_concept_label(patch.new_label),
                                adjusted=True,
                                adjustment_reason=patch.reason[:120],
                            )
                        )
                        recovered = True
                    else:
                        updated_plans.append(item.plan)
                if recovered:
                    cand_plans = updated_plans
                    cand_coverage = evaluate_co_creation_coverage(cand_ir, cand_plans)
                    cand_covered = sum(1 for item in cand_coverage if item.is_covered)

            if cand_covered < prev_covered:
                logger.info(
                    "Co-creation Stage-5a guard blocked patch %s because it would drop user term(s).",
                    summaries[0],
                )
                continue

        cand_report = validate_co_creation_graph(
            cand_ir,
            cand_plans,
            base_config=validator_config,
        )
        working_ir = cand_ir
        working_report = cand_report
        working_plans = cand_plans
        applied_summaries.extend(summaries)

    return working_ir, working_report, working_plans, applied_summaries


# ---------------------------------------------------------------------------
# Layer 4: Final targeted LLM + deterministic fallback (100% coverage)
# ---------------------------------------------------------------------------


def _build_missing_term_integration_prompt(
    graph_ir: NovakGraphIR,
    missing_plans: list[CoCreationTermPlan],
) -> str:
    """Build a compact prompt to attach only the still-missing user terms."""
    concepts_lines = [
        f"- {c.id}: 「{c.label}」 (level={c.level}, branch={c.branch_group})"
        for c in graph_ir.concepts
    ]
    props_lines = [
        f"- #{idx}: {p.from_concept} --[{p.linking_phrase}]--> {p.to_concept}"
        for idx, p in enumerate(graph_ir.propositions, start=1)
    ]
    missing_json = json.dumps(
        [
            {
                "term": p.final_text,
                "role": p.role,
                "suggested_branch": p.suggested_branch,
            }
            for p in missing_plans
        ],
        ensure_ascii=False,
    )

    if is_zh_language(graph_ir.language):
        return (
            "你正在完成一幅诺瓦克概念图的人机协作收尾补全。\n"
            f"焦点问题：{graph_ir.focus_question}\n\n"
            "【已有概念】\n"
            + "\n".join(concepts_lines)
            + "\n\n【已有命题】\n"
            + "\n".join(props_lines)
            + f"\n\n【仍未出现的用户必含词】\n{missing_json}\n\n"
            "请为每个缺失词汇规划最自然的接入方式，仅返回严格 JSON 对象：\n"
            "```json\n"
            "{\n"
            '  "add_concepts": [\n'
            '    {"label": "原词", "parent_id": "已有概念id", "linking_phrase": "简洁动宾连接词", "branch_group": "分支id"}\n'
            "  ],\n"
            '  "add_propositions": [\n'
            '    {"from_concept": "已有概念id", "linking_phrase": "缺失连接词原词", "to_concept": "已有概念id", "is_cross_link": true}\n'
            "  ],\n"
            '  "rephrase_edges": [\n'
            '    {"edge_index": 1, "new_linking_phrase": "缺失连接词原词"}\n'
            "  ]\n"
            "}\n"
            "```\n"
            "规则：严禁改动已有概念；所有新增概念必须挂在已有父节点下形成合理命题；所有缺失连接词必须原样使用。\n"
        )

    return (
        "You are finishing a Human-AI co-created Novak concept map by integrating remaining user terms.\n"
        f"Focus question: {graph_ir.focus_question}\n\n"
        "[Existing Concepts]\n"
        + "\n".join(concepts_lines)
        + "\n\n[Existing Propositions]\n"
        + "\n".join(props_lines)
        + f"\n\n[Missing User Terms]\n{missing_json}\n\n"
        "Return ONLY raw JSON:\n"
        "```json\n"
        "{\n"
        '  "add_concepts": [\n'
        '    {"label": "exact term", "parent_id": "existing_id", "linking_phrase": "concise verb phrase", "branch_group": "branch_id"}\n'
        "  ],\n"
        '  "add_propositions": [\n'
        '    {"from_concept": "existing_id", "linking_phrase": "exact linking phrase", "to_concept": "existing_id", "is_cross_link": true}\n'
        "  ],\n"
        '  "rephrase_edges": [\n'
        '    {"edge_index": 1, "new_linking_phrase": "exact linking phrase"}\n'
        "  ]\n"
        "}\n"
        "```\n"
    )


def _apply_integration_ops(
    graph_ir: NovakGraphIR,
    raw_ops: dict[str, Any],
    term_plans: list[CoCreationTermPlan],
) -> NovakGraphIR:
    """Apply additive integration ops from the targeted co-creation fallback LLM call."""
    concepts = list(graph_ir.concepts)
    propositions = list(graph_ir.propositions)
    concept_by_id = {c.id: c for c in concepts}
    used_ids = set(concept_by_id.keys())
    existing_pairs = {(p.from_concept, p.to_concept) for p in propositions}
    root_id = graph_ir.resolved_root_id() or (concepts[0].id if concepts else "c1")

    protected_phrases = {
        _compact_norm(p.final_text) for p in term_plans if p.role == "linking_phrase"
    }

    next_num = len(concepts) + 1
    add_concepts = raw_ops.get("add_concepts")
    if isinstance(add_concepts, list):
        for item in add_concepts:
            if not isinstance(item, dict):
                continue
            label = _clean_concept_label(str(item.get("label") or ""))
            if not label or any(_term_matches_text(c.label, label) for c in concepts):
                continue
            parent_id = str(item.get("parent_id") or "").strip()
            if parent_id not in concept_by_id:
                parent_id = root_id
            parent = concept_by_id[parent_id]
            phrase = normalize_linking_phrase(str(item.get("linking_phrase") or ""))
            if not phrase:
                phrase = "涉及" if is_zh_language(graph_ir.language) else "involves"

            while f"c{next_num}" in used_ids:
                next_num += 1
            cid = f"c{next_num}"
            used_ids.add(cid)
            next_num += 1

            branch = str(item.get("branch_group") or "").strip()
            if not branch or branch == "root":
                branch = (
                    parent.branch_group
                    if parent.branch_group != "root"
                    else (graph_ir.branch_order[0] if graph_ir.branch_order else "main")
                )
            new_concept = NovakConcept(
                id=cid,
                label=label,
                level=min(6, parent.level + 1),
                branch_group=branch,
                node_type="concept",
            )
            concepts.append(new_concept)
            concept_by_id[cid] = new_concept
            propositions.append(
                NovakProposition(
                    from_concept=parent_id,
                    linking_phrase=phrase,
                    to_concept=cid,
                    proposition_type="dynamic",
                    is_cross_link=False,
                )
            )
            existing_pairs.add((parent_id, cid))

    rephrase_edges = raw_ops.get("rephrase_edges")
    if isinstance(rephrase_edges, list):
        for item in rephrase_edges:
            if not isinstance(item, dict):
                continue
            try:
                edge_idx = int(item.get("edge_index", 0)) - 1
            except (TypeError, ValueError):
                continue
            if edge_idx < 0 or edge_idx >= len(propositions):
                continue
            old_prop = propositions[edge_idx]
            if _compact_norm(old_prop.linking_phrase) in protected_phrases:
                continue
            new_phrase = normalize_linking_phrase(str(item.get("new_linking_phrase") or ""))
            if not new_phrase:
                continue
            propositions[edge_idx] = old_prop.model_copy(update={"linking_phrase": new_phrase})

    add_props = raw_ops.get("add_propositions")
    if isinstance(add_props, list):
        for item in add_props:
            if not isinstance(item, dict):
                continue
            src = str(item.get("from_concept") or "").strip()
            tgt = str(item.get("to_concept") or "").strip()
            phrase = normalize_linking_phrase(str(item.get("linking_phrase") or ""))
            if (
                src not in concept_by_id
                or tgt not in concept_by_id
                or src == tgt
                or not phrase
                or (src, tgt) in existing_pairs
            ):
                continue
            propositions.append(
                NovakProposition(
                    from_concept=src,
                    linking_phrase=phrase,
                    to_concept=tgt,
                    proposition_type="dynamic",
                    is_cross_link=bool(item.get("is_cross_link", True)),
                )
            )
            existing_pairs.add((src, tgt))

    return graph_ir.model_copy(update={"concepts": concepts, "propositions": propositions})


def _apply_deterministic_fallback_coverage(
    graph_ir: NovakGraphIR,
    term_plans: list[CoCreationTermPlan],
) -> tuple[NovakGraphIR, list[str]]:
    """Guaranteed deterministic insertion for any term still uncovered after LLM attempts."""
    coverage = evaluate_co_creation_coverage(graph_ir, term_plans)
    missing = [item.plan for item in coverage if not item.is_covered]
    if not missing:
        return graph_ir, []

    concepts = list(graph_ir.concepts)
    propositions = list(graph_ir.propositions)
    used_ids = {c.id for c in concepts}
    existing_pairs = {(p.from_concept, p.to_concept) for p in propositions}
    root_id = graph_ir.resolved_root_id() or (concepts[0].id if concepts else "c1")
    is_zh = is_zh_language(graph_ir.language)
    summaries: list[str] = []

    next_num = len(concepts) + 1
    protected_phrases = {
        _compact_norm(p.final_text) for p in term_plans if p.role == "linking_phrase"
    }

    for plan in missing:
        if plan.role == "linking_phrase":
            # Prefer attaching a clean cross-link between two existing concepts from different branches.
            non_root = [c for c in concepts if c.id != root_id]
            attached = False
            for src in non_root:
                for tgt in non_root:
                    if (
                        src.id != tgt.id
                        and src.branch_group != tgt.branch_group
                        and (src.id, tgt.id) not in existing_pairs
                        and (tgt.id, src.id) not in existing_pairs
                    ):
                        propositions.append(
                            NovakProposition(
                                from_concept=src.id,
                                linking_phrase=plan.final_text,
                                to_concept=tgt.id,
                                proposition_type="dynamic",
                                is_cross_link=True,
                            )
                        )
                        existing_pairs.add((src.id, tgt.id))
                        attached = True
                        summaries.append(
                            f"co_creation_fallback_phrase({src.id}--{plan.final_text}-->{tgt.id})"
                        )
                        break
                if attached:
                    break
            if not attached:
                # Replace an unprotected non-critical proposition's linking phrase if graph is tiny.
                for idx, prop in enumerate(propositions):
                    if _compact_norm(prop.linking_phrase) not in protected_phrases:
                        propositions[idx] = prop.model_copy(
                            update={"linking_phrase": plan.final_text}
                        )
                        summaries.append(
                            f"co_creation_fallback_rephrase(#{idx + 1}->{plan.final_text})"
                        )
                        attached = True
                        break
            if attached:
                continue

        # Attach missing concept under a level-1 node in its suggested branch (or root).
        parent = next(
            (
                c
                for c in concepts
                if c.level == 1 and c.branch_group == plan.suggested_branch
            ),
            None,
        ) or next((c for c in concepts if c.id == root_id), concepts[0])

        while f"c{next_num}" in used_ids:
            next_num += 1
        cid = f"c{next_num}"
        used_ids.add(cid)
        next_num += 1

        branch = (
            parent.branch_group
            if parent.branch_group != "root"
            else (plan.suggested_branch or (graph_ir.branch_order[0] if graph_ir.branch_order else "main"))
        )
        concepts.append(
            NovakConcept(
                id=cid,
                label=plan.final_text,
                level=min(6, parent.level + 1),
                branch_group=branch,
                node_type="concept",
            )
        )
        propositions.append(
            NovakProposition(
                from_concept=parent.id,
                linking_phrase="涉及" if is_zh else "involves",
                to_concept=cid,
                proposition_type="dynamic",
                is_cross_link=False,
            )
        )
        existing_pairs.add((parent.id, cid))
        summaries.append(f"co_creation_fallback_concept({parent.id}->{cid}:'{plan.final_text}')")

    return graph_ir.model_copy(update={"concepts": concepts, "propositions": propositions}), summaries


# ---------------------------------------------------------------------------
# Canvas Spec Annotation (subtle highlight metadata on rendered nodes)
# ---------------------------------------------------------------------------


def annotate_co_creation_canvas_spec(
    canvas_spec: dict[str, Any],
    term_plans: list[CoCreationTermPlan],
) -> dict[str, Any]:
    """Stamp coCreatedUserTerm highlight flags and coverage metadata onto Canvas Persist Spec."""
    nodes = canvas_spec.get("nodes")
    if not isinstance(nodes, list):
        return canvas_spec

    term_mappings: list[dict[str, Any]] = []
    covered_count = 0

    for plan in term_plans:
        targets = [plan.final_text]
        if not plan.adjusted and plan.original_term not in targets:
            targets.append(plan.original_term)

        concept_nodes: list[dict[str, Any]] = []
        phrase_nodes: list[dict[str, Any]] = []
        for node in nodes:
            if not isinstance(node, dict):
                continue
            node_type = node.get("type")
            raw_data = node.get("data")
            node_data: dict[str, Any] = raw_data if isinstance(raw_data, dict) else {}
            if node_type == "topic" or node_data.get("novakRole") == "focus_question":
                continue
            text = str(node.get("text") or "")
            if not any(_term_matches_text(text, target) for target in targets):
                continue
            if node_type == "linking_phrase" or node_data.get("novakRole") == "linking_phrase":
                phrase_nodes.append(node)
            else:
                concept_nodes.append(node)

        if plan.role == "linking_phrase":
            chosen_nodes = phrase_nodes or concept_nodes
            matched_as: CoCreationRole | None = (
                "linking_phrase" if phrase_nodes else ("concept" if concept_nodes else None)
            )
        else:
            chosen_nodes = concept_nodes or phrase_nodes
            matched_as = (
                "concept" if concept_nodes else ("linking_phrase" if phrase_nodes else None)
            )

        matched_ids: list[str] = []
        for node in chosen_nodes:
            node_id = str(node.get("id") or "")
            if node_id:
                matched_ids.append(node_id)
            data_obj = node.setdefault("data", {})
            if isinstance(data_obj, dict):
                data_obj["coCreatedUserTerm"] = True
                data_obj["coCreatedOriginalTerm"] = plan.original_term
                if plan.adjusted:
                    data_obj["coCreatedAdjusted"] = True
                    if plan.adjustment_reason:
                        data_obj["coCreatedAdjustmentReason"] = plan.adjustment_reason

        if matched_as is not None:
            covered_count += 1

        term_mappings.append(
            {
                "originalTerm": plan.original_term,
                "finalText": plan.final_text,
                "role": plan.role,
                "matchedAs": matched_as,
                "adjusted": plan.adjusted,
                "adjustmentReason": plan.adjustment_reason,
                "nodeIds": matched_ids,
            }
        )

    novak_meta = canvas_spec.setdefault("novak_meta", {})
    if isinstance(novak_meta, dict):
        novak_meta["coCreation"] = {
            "enabled": True,
            "requestedTerms": [p.original_term for p in term_plans],
            "termMappings": term_mappings,
            "coveredCount": covered_count,
            "totalCount": len(term_plans),
        }

    return canvas_spec


# ---------------------------------------------------------------------------
# Dedicated Co-Creation Pipeline Entry Point
# ---------------------------------------------------------------------------


async def run_novak_co_creation_pipeline(
    user_prompt: str,
    collaborative_terms: list[str],
    *,
    llm_caller: LLMStageCaller,
    language: str = "zh",
    reference_text: str | None = None,
    config: NovakPipelineConfig | None = None,
    event_emit: EventEmitter | None = None,
    cancel_event: asyncio.Event | None = None,
    model: str | None = None,
) -> NovakPipelineResult:
    """Execute the isolated 5-stage Human-AI Co-Creation Novak concept map pipeline."""
    cfg = config or NovakPipelineConfig()
    normalized_terms = normalize_collaborative_terms(collaborative_terms)
    verbatim_prompt = preserve_user_focus_question(user_prompt)
    resolved_lang = detect_prompt_language(verbatim_prompt, fallback=language or "zh")
    stage_total = 5
    stages_completed: list[str] = []
    repair_summaries: list[str] = []

    # Stage 1: Focus Analyzer + Co-Creation Term Classification
    await _emit_stage_progress(
        event_emit,
        stage_key="focus_analyzer",
        stage_index=1,
        stage_total=stage_total,
        topic=verbatim_prompt[:80],
        language=resolved_lang,
        model=model,
    )
    stage1_prompt = augment_focus_prompt_for_co_creation(
        build_focus_analyzer_prompt(
            verbatim_prompt,
            language=resolved_lang,
            reference_text=reference_text,
        ),
        normalized_terms,
        language=resolved_lang,
    )
    focus_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="focus_analyzer",
            prompt=stage1_prompt,
            max_tokens=max(cfg.focus_max_tokens, 1500),
            temperature=0.3,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    brief, branch_specs = _parse_focus_stage(
        focus_data,
        user_prompt=verbatim_prompt,
        language=resolved_lang,
    )
    term_plans = parse_co_creation_plans(focus_data, normalized_terms, brief.branch_groups)
    stages_completed.append("focus_analyzer")

    # Stage 2: Parking Lot & Hierarchy Ranker + Deterministic Concept Guard
    await _emit_stage_progress(
        event_emit,
        stage_key="parking_lot",
        stage_index=2,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    stage2_prompt = augment_parking_lot_prompt_for_co_creation(
        build_parking_lot_prompt(
            brief,
            branch_specs,
            reference_text=reference_text,
        ),
        term_plans,
        language=brief.language,
    )
    parking_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="parking_lot",
            prompt=stage2_prompt,
            max_tokens=max(cfg.parking_lot_max_tokens, 2800),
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
    stage2_ir = ensure_required_concepts_in_stage2(stage2_ir, term_plans, brief)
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
    stage3_prompt = augment_backbone_prompt_for_co_creation(
        build_backbone_prompt(brief, stage2_ir.concepts),
        term_plans,
        stage2_ir.concepts,
        language=brief.language,
    )
    backbone_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="backbone",
            prompt=stage3_prompt,
            max_tokens=max(cfg.backbone_max_tokens, 3400),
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

    # Stage 4: Cross-Link Synthesizer (nudged with any still-unused user linking phrases)
    await _emit_stage_progress(
        event_emit,
        stage_key="cross_links",
        stage_index=4,
        stage_total=stage_total,
        topic=brief.focus_question,
        language=brief.language,
        model=model,
    )
    post_backbone_coverage = evaluate_co_creation_coverage(backbone_ir, term_plans)
    unused_phrase_plans = [
        item.plan
        for item in post_backbone_coverage
        if not item.is_covered and item.plan.role == "linking_phrase"
    ]
    stage4_prompt = augment_cross_links_prompt_for_co_creation(
        build_cross_links_prompt(
            brief,
            backbone_ir.concepts,
            backbone_ir.branch_order,
            backbone_ir.propositions,
        ),
        unused_phrase_plans,
        language=brief.language,
    )
    cross_data = await _invoke_json_stage(
        llm_caller,
        LLMStageRequest(
            stage_name="cross_links",
            prompt=stage4_prompt,
            max_tokens=max(cfg.cross_links_max_tokens, 1800),
            temperature=0.4,
        ),
        max_retries=cfg.max_json_retries_per_stage,
        cancel_event=cancel_event,
    )
    current_ir = _merge_cross_links(backbone_ir, cross_data.get("cross_links"))
    stages_completed.append("cross_links")

    # Stage 5: Co-Creation Validator + Bounded Critic-Refine Loop
    effective_validator_cfg = build_co_creation_validator_config(cfg.validator_config, term_plans)
    best_ir = current_ir
    best_report = validate_co_creation_graph(
        best_ir,
        term_plans,
        base_config=cfg.validator_config,
    )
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
        missing_before = [
            item.plan
            for item in evaluate_co_creation_coverage(best_ir, term_plans)
            if not item.is_covered
        ]
        critic_prompt = augment_critic_prompt_for_co_creation(
            build_critic_refine_prompt(best_ir, best_report),
            term_plans,
            missing_before,
            language=brief.language,
        )
        critic_data = await _invoke_json_stage(
            llm_caller,
            LLMStageRequest(
                stage_name=f"critic_refine_r{round_idx + 1}",
                prompt=critic_prompt,
                max_tokens=max(cfg.critic_max_tokens, 4000),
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
        candidate_report = validate_co_creation_graph(
            candidate_ir,
            term_plans,
            base_config=cfg.validator_config,
        )

        best_cov = sum(1 for i in evaluate_co_creation_coverage(best_ir, term_plans) if i.is_covered)
        cand_cov = sum(
            1 for i in evaluate_co_creation_coverage(candidate_ir, term_plans) if i.is_covered
        )
        if (cand_cov, _quality_rank_key(candidate_report)) >= (
            best_cov,
            _quality_rank_key(best_report),
        ):
            best_ir = candidate_ir
            best_report = candidate_report
        else:
            logger.info(
                "Co-creation critic round %d did not improve coverage/quality; retaining prior IR.",
                round_idx + 1,
            )

    # Stage 5a: Lightweight factual audit with user-term anti-drop protection
    fact_audit_ran = False
    fact_audit_patch_count = 0
    fact_audit_summary = ""
    if cfg.enable_fact_audit:
        await _emit_stage_progress(
            event_emit,
            stage_key="semantic_fact_audit",
            stage_index=5,
            stage_total=stage_total,
            topic=brief.focus_question,
            language=brief.language,
            model=model,
        )
        try:
            audit_prompt = augment_fact_audit_prompt_for_co_creation(
                build_semantic_fact_audit_prompt(best_ir),
                term_plans,
                language=brief.language,
            )
            audit_data = await _invoke_json_stage(
                llm_caller,
                LLMStageRequest(
                    stage_name="semantic_fact_audit",
                    prompt=audit_prompt,
                    max_tokens=cfg.fact_audit_max_tokens,
                    temperature=0.1,
                ),
                max_retries=cfg.max_json_retries_per_stage,
                cancel_event=cancel_event,
            )
            fact_audit_ran = True
            stages_completed.append("semantic_fact_audit")
            fact_audit_summary = str(audit_data.get("audit_summary") or "").strip()
            parsed_patches = _parse_semantic_audit_patches(audit_data.get("patches"))
            if parsed_patches:
                best_ir, best_report, term_plans, applied = _apply_co_creation_safe_audit_patches(
                    best_ir,
                    best_report,
                    parsed_patches,
                    term_plans,
                    validator_config=effective_validator_cfg,
                )
                fact_audit_patch_count = len(applied)
                repair_summaries.extend(applied)
        except asyncio.CancelledError:
            raise
        except PASSTHROUGH_LLM_ERRORS:
            raise
        except (*LLM_CALL_FAILURES, *JSON_PARSE_ERRORS, ValueError, RuntimeError) as exc:
            logger.warning(
                "Co-creation Stage 5a semantic_fact_audit failed (%s); retaining validated IR.",
                exc,
            )

    # Layer 4: Final targeted LLM + deterministic safety net if ANY user term is still missing
    still_missing = [
        item.plan
        for item in evaluate_co_creation_coverage(best_ir, term_plans)
        if not item.is_covered
    ]
    if still_missing:
        try:
            ops_data = await _invoke_json_stage(
                llm_caller,
                LLMStageRequest(
                    stage_name="co_creation_integrate",
                    prompt=_build_missing_term_integration_prompt(best_ir, still_missing),
                    max_tokens=1200,
                    temperature=0.2,
                ),
                max_retries=1,
                cancel_event=cancel_event,
            )
            best_ir = _apply_integration_ops(best_ir, ops_data, term_plans)
            stages_completed.append("co_creation_integrate")
        except asyncio.CancelledError:
            raise
        except PASSTHROUGH_LLM_ERRORS:
            raise
        except (*LLM_CALL_FAILURES, *JSON_PARSE_ERRORS, ValueError, RuntimeError) as exc:
            logger.warning(
                "Co-creation targeted LLM integration failed (%s); falling back deterministically.",
                exc,
            )

        best_ir, fallback_summaries = _apply_deterministic_fallback_coverage(best_ir, term_plans)
        if fallback_summaries:
            repair_summaries.extend(fallback_summaries)
            stages_completed.append("co_creation_fallback")

    # Final deterministic compile + user-term visual highlight annotation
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
        validator_config=effective_validator_cfg,
        layout_config=cfg.layout_config,
    )
    annotate_co_creation_canvas_spec(compiled.canvas_spec, term_plans)
    stages_completed.append("compile_layout")

    novak_meta = compiled.canvas_spec.setdefault("novak_meta", {})
    novak_meta["criticRoundsUsed"] = critic_rounds_used
    novak_meta["stagesCompleted"] = list(stages_completed)
    novak_meta["repairSummaries"] = list(repair_summaries)
    novak_meta["originalQuery"] = brief.original_query
    novak_meta["targetGrade"] = brief.target_grade
    novak_meta["mustIncludeConcepts"] = list(brief.must_include_concepts)
    novak_meta["factAuditRan"] = fact_audit_ran
    novak_meta["factAuditPatchCount"] = fact_audit_patch_count
    if fact_audit_summary:
        novak_meta["factAuditSummary"] = fact_audit_summary

    return NovakPipelineResult(
        focus_brief=brief,
        graph_ir=best_ir,
        compiled=compiled,
        critic_rounds_used=critic_rounds_used,
        stages_completed=stages_completed,
        repair_summaries=repair_summaries,
    )
