"""
Adapter translating compiled CausalLoopIR + layout into MindGraph Canvas Persist Spec.

Emits `{type: "causal_loop_diagram", nodes, connections, ...}` directly compatible
with MindGraph's PostgreSQL JSONB storage and Vue Flow generic spec loader.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from agents.causal_loop.layout_engine import CldLayoutConfig, compute_cld_layout
from agents.causal_loop.schema import (
    CausalLoopIR,
    CldLayoutResult,
    CldValidationReport,
)
from agents.causal_loop.validator import CldValidatorConfig, validate_and_normalize_cld

DYNAMIC_QUESTION_NODE_ID = "dynamic-question"

CLD_BANNER_STYLE: dict[str, Any] = {
    "backgroundColor": "#3B5BDB",
    "borderColor": "#3B5BDB",
    "borderWidth": 1.5,
    "borderStyle": "solid",
    "borderRadius": 8,
    "nodeShape": "rounded",
    "textColor": "#ffffff",
    "fontSize": 15,
    "fontWeight": "bold",
}

CLD_CORE_NODE_STYLE: dict[str, Any] = {
    "backgroundColor": "#e6f4f1",
    "borderColor": "#0D9488",
    "borderWidth": 2.4,
    "borderStyle": "solid",
    "borderRadius": 12,
    "nodeShape": "rounded",
    "textColor": "#115e59",
    "fontSize": 16,
    "fontWeight": "bold",
}

CLD_ENDOGENOUS_NODE_STYLE: dict[str, Any] = {
    "backgroundColor": "#f8fafc",
    "borderColor": "#4A72D4",
    "borderWidth": 1.8,
    "borderStyle": "solid",
    "borderRadius": 10,
    "nodeShape": "rounded",
    "textColor": "#1e293b",
    "fontSize": 14,
    "fontWeight": "bold",
}

CLD_EXOGENOUS_NODE_STYLE: dict[str, Any] = {
    "backgroundColor": "#fffbeb",
    "borderColor": "#d97706",
    "borderWidth": 1.6,
    "borderStyle": "dashed",
    "borderRadius": 10,
    "nodeShape": "rounded",
    "textColor": "#92400e",
    "fontSize": 14,
    "fontWeight": "normal",
}

CLD_POSITIVE_EDGE_COLOR = "#3B5BDB"
CLD_NEGATIVE_EDGE_COLOR = "#E11D48"


@dataclass(frozen=True)
class CompiledCldResult:
    """Bundled deterministic compilation output for a Causal Loop Diagram."""

    ir: CausalLoopIR
    validation: CldValidationReport
    layout: CldLayoutResult
    canvas_spec: dict[str, Any]


def _dynamic_question_label(question: str, language: str) -> str:
    stripped = (question or "").strip()
    is_zh = language.lower().startswith("zh")
    prefix = "动态问题：" if is_zh else "Dynamic question: "
    if stripped.startswith(prefix) or stripped.startswith("焦点问题："):
        return stripped
    return f"{prefix}{stripped}"


def to_mindgraph_cld_spec(
    ir: CausalLoopIR,
    layout: CldLayoutResult,
    validation: CldValidationReport | None = None,
) -> dict[str, Any]:
    """Build a MindGraph Canvas Persist Spec for `causal_loop_diagram`."""
    nodes: list[dict[str, Any]] = []
    connections: list[dict[str, Any]] = []

    # Index loop membership for spotlight highlighting on frontend
    node_loop_ids: dict[str, list[str]] = defaultdict(list)
    link_loop_ids: dict[str, list[str]] = defaultdict(list)
    for lp in ir.loops:
        for nid in lp.node_ids:
            if lp.id not in node_loop_ids[nid]:
                node_loop_ids[nid].append(lp.id)
        for lid in lp.link_ids:
            if lp.id not in link_loop_ids[lid]:
                link_loop_ids[lid].append(lp.id)

    # 1. Dynamic question banner node
    banner_text = _dynamic_question_label(ir.dynamic_question, ir.language)
    nodes.append(
        {
            "id": DYNAMIC_QUESTION_NODE_ID,
            "type": "topic",
            "text": banner_text,
            "position": {"x": layout.banner_geometry.x, "y": layout.banner_geometry.y},
            "style": {
                **CLD_BANNER_STYLE,
                "width": layout.banner_geometry.width,
                "height": layout.banner_geometry.height,
            },
            "data": {
                "cldRole": "dynamic_question",
                "dynamicQuestion": ir.dynamic_question,
            },
        }
    )

    # 2. Variable nodes
    for var in ir.variables:
        geom = layout.variable_geometries[var.id]
        base_style = (
            CLD_CORE_NODE_STYLE
            if var.role == "core"
            else CLD_EXOGENOUS_NODE_STYLE
            if var.role == "exogenous"
            else CLD_ENDOGENOUS_NODE_STYLE
        )
        nodes.append(
            {
                "id": var.id,
                "type": "cld_variable",
                "text": var.label,
                "position": {"x": geom.x, "y": geom.y},
                "style": {
                    **base_style,
                    "width": geom.width,
                    "height": geom.height,
                },
                "data": {
                    "cldRole": var.role,
                    "unitHint": var.unit_hint,
                    "initialLevel": var.initial_level,
                    "userSpecified": var.user_specified,
                    "loopIds": node_loop_ids.get(var.id, []),
                },
            }
        )

    # 3. Loop badge nodes (positioned inside each primary loop's whitespace centroid)
    loops_meta: list[dict[str, Any]] = []
    for lp in ir.loops:
        bgeom = layout.loop_badge_geometries.get(lp.id)
        if not bgeom:
            continue
        direction = bgeom.direction
        nodes.append(
            {
                "id": f"loop-{lp.id}",
                "type": "cld_loop_badge",
                "text": lp.name,
                "position": {"x": bgeom.x, "y": bgeom.y},
                "style": {
                    "width": bgeom.width,
                    "height": bgeom.height,
                },
                "data": {
                    "cldRole": "loop_badge",
                    "loopId": lp.id,
                    "loopType": lp.loop_type,
                    "negativeLinkCount": lp.negative_link_count,
                    "direction": direction,
                    "nodeIds": list(lp.node_ids),
                    "linkIds": list(lp.link_ids),
                    "botPattern": lp.bot_pattern,
                    "story": lp.story,
                },
            }
        )
        loops_meta.append(
            {
                "id": lp.id,
                "loopType": lp.loop_type,
                "negativeLinkCount": lp.negative_link_count,
                "name": lp.name,
                "nodeIds": list(lp.node_ids),
                "linkIds": list(lp.link_ids),
                "direction": direction,
                "botPattern": lp.bot_pattern,
                "story": lp.story,
            }
        )

    # 4. Causal arc edges
    for lk in ir.links:
        egeom = layout.edge_geometries.get(lk.id)
        stroke = CLD_POSITIVE_EDGE_COLOR if lk.polarity == "+" else CLD_NEGATIVE_EDGE_COLOR
        connections.append(
            {
                "id": lk.id,
                "source": lk.source,
                "target": lk.target,
                "edgeType": "cldArc",
                "arrowheadDirection": "target",
                "arrowheadLocked": True,
                "handlesLocked": False,
                "curveOffset": {
                    "x": egeom.curve_offset_x if egeom else 0.0,
                    "y": egeom.curve_offset_y if egeom else 0.0,
                },
                "cldLayout": (
                    {
                        "polarityT": egeom.polarity_t,
                        "polaritySide": egeom.polarity_side,
                        "polarityDist": egeom.polarity_dist,
                        "delayT": egeom.delay_t,
                        "delaySide": egeom.delay_side,
                        "delayDist": egeom.delay_dist,
                        "sourcePortOffset": egeom.source_port_offset,
                        "targetPortOffset": egeom.target_port_offset,
                    }
                    if egeom
                    else None
                ),
                "polarity": lk.polarity,
                "hasDelay": lk.has_delay,
                "delayType": lk.delay_type,
                "delayLabel": lk.delay_label,
                "mechanism": lk.mechanism,
                "strength": lk.strength,
                "loopIds": link_loop_ids.get(lk.id, []),
                "style": {
                    "strokeColor": stroke,
                    "strokeWidth": 2.2,
                },
            }
        )

    spec: dict[str, Any] = {
        "type": "causal_loop_diagram",
        "title": ir.title or ir.dynamic_question,
        "dynamic_question": ir.dynamic_question,
        "domain": ir.domain,
        "language": ir.language,
        "archetype": ir.archetype,
        "cld_polarity_mode": ir.polarity_display_mode,
        "cld_loop_badge_style": ir.loop_badge_style,
        "cld_node_style_preset": ir.node_style_preset,
        "cld_loops": loops_meta,
        "nodes": nodes,
        "connections": connections,
    }
    if validation is not None:
        spec["cld_validation"] = {
            "is_valid": validation.is_valid,
            "reinforcing_count": validation.reinforcing_count,
            "balancing_count": validation.balancing_count,
            "endogenous_ratio": validation.endogenous_ratio,
            "all_elementary_cycle_count": validation.all_elementary_cycle_count,
        }
    return spec


def compile_cld_ir(
    ir: CausalLoopIR,
    *,
    validator_config: CldValidatorConfig | None = None,
    layout_config: CldLayoutConfig | None = None,
) -> CompiledCldResult:
    """Validate, mathematically lock R/B loops, compute ring layout, and build MindGraph spec."""
    normalized_ir, report = validate_and_normalize_cld(ir, config=validator_config)
    layout = compute_cld_layout(normalized_ir, config=layout_config)
    spec = to_mindgraph_cld_spec(normalized_ir, layout, report)
    return CompiledCldResult(
        ir=normalized_ir,
        validation=report,
        layout=layout,
        canvas_spec=spec,
    )
