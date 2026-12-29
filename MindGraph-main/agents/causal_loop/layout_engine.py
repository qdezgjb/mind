"""
Cycle-Basis + Constrained Force-Directed + Obstacle-Aware Layout Engine for CLDs.

Produces publication-grade, clean Causal Loop Diagrams across 1..4+ feedback loops:
1. Cycle-basis dual-graph initial placement with multi-orientation search
   - 1 loop: balanced ellipse
   - 2 loops: bowtie with curved S-spine when >= 3 nodes are shared (zero vertical skewers)
   - 3-4+ loops: dual-graph petal/quad arrangement honoring directed cycle order & weighted
     centroids for shared nodes, eliminating single-ring collapse and twisted self-intersections
2. Deterministic constrained force-directed refinement + 2-opt swap
   - Edge length springs + generous box-aware repulsion + loop cavity inflation
3. Multi-neighbor convex-hull-outside exogenous variable placement
4. Multi-candidate obstacle-aware quadratic Bézier arc routing + port fanning
5. Pole-of-inaccessibility loop badge placement (inside each cycle, clear of nodes & arcs)
6. Unified 2D collision-free solver for polarity (+/-) badges and delay (|| + chip) anchors
"""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from dataclasses import dataclass

from agents.causal_loop.schema import (
    CausalLoopIR,
    CldEdgeGeometry,
    CldLayoutResult,
    CldLink,
    CldLoop,
    CldLoopBadgeGeometry,
    CldNodeGeometry,
    LoopDirection,
)

Rect = tuple[float, float, float, float]  # (left, top, right, bottom)
Point = tuple[float, float]


@dataclass(frozen=True)
class CldLayoutConfig:
    """Geometric spacing and sizing constants (px in Vue Flow canvas coordinates)."""

    canvas_center_x: float = 640.0
    banner_top_y: float = 28.0
    banner_height: float = 48.0
    banner_max_width: float = 700.0
    top_margin_below_banner: float = 74.0
    min_node_width: float = 112.0
    max_node_width: float = 228.0
    node_height: float = 48.0
    badge_width: float = 124.0
    badge_height: float = 70.0
    min_node_gap: float = 62.0
    exogenous_distance: float = 215.0


def _char_visual_width(ch: str) -> float:
    code = ord(ch)
    if (
        0x4E00 <= code <= 0x9FFF
        or 0x3000 <= code <= 0x303F
        or 0xFF00 <= code <= 0xFFEF
        or 0x3400 <= code <= 0x4DBF
    ):
        return 15.5
    if ch.isupper():
        return 10.0
    return 8.5


def estimate_variable_box(
    label: str,
    *,
    is_core: bool = False,
    cfg: CldLayoutConfig | None = None,
) -> tuple[float, float]:
    """Estimate rounded-box width and height matching CldVariableNode.vue DOM metrics."""
    c = cfg or CldLayoutConfig()
    text = (label or "").strip()
    raw_text_w = sum(_char_visual_width(ch) for ch in text)
    padding_x = 36.0 if is_core else 34.0
    scale = 1.08 if is_core else 1.0
    desired_w = raw_text_w * scale + padding_x
    if desired_w <= c.max_node_width:
        width = max(c.min_node_width, desired_w)
        height = c.node_height + (4.0 if is_core else 0.0)
        return round(width, 1), round(height, 1)
    lines = max(2, math.ceil(desired_w / (c.max_node_width - 28.0)))
    width = c.max_node_width
    height = c.node_height + (lines - 1) * 21.0 + (4.0 if is_core else 0.0)
    return round(width, 1), round(height, 1)


def estimate_banner_box(banner_text: str, cfg: CldLayoutConfig) -> tuple[float, float]:
    """Estimate wide banner width/height matching TopicNodeDiagram.vue CLD banner CSS."""
    raw_text_w = sum(_char_visual_width(ch) for ch in (banner_text or "").strip())
    pad_x = 48.0
    max_w = cfg.banner_max_width
    if raw_text_w + pad_x <= max_w:
        width = max(320.0, raw_text_w + pad_x)
        height = cfg.banner_height
    else:
        inner_max = max(240.0, max_w - pad_x)
        lines = max(2, math.ceil(raw_text_w / inner_max))
        width = max_w
        height = cfg.banner_height + (lines - 1) * 22.0
    return round(width, 1), round(height, 1)


def _estimate_delay_chip_size(label: str) -> tuple[float, float]:
    text = (label or "").strip() or "延迟"
    w = sum(_char_visual_width(ch) * 0.74 for ch in text) + 18.0
    return round(max(42.0, min(140.0, w)), 1), 22.0


def _estimate_badge_size(name: str, cfg: CldLayoutConfig) -> tuple[float, float]:
    """Estimate real CldLoopBadgeNode.vue width/height accounting for Chinese loop story names."""
    text = (name or "").strip()
    # CldLoopBadgeNode renders 12px bold text with max-width ~168px (usually single line)
    raw_w = sum(_char_visual_width(ch) * 0.80 for ch in text) + 22.0
    width = max(cfg.badge_width, min(176.0, raw_w))
    height = cfg.badge_height if raw_w <= 176.0 else cfg.badge_height + 16.0
    return round(width, 1), round(height, 1)


# ---------------------------------------------------------------------------
# 2D Computational Geometry Primitives
# ---------------------------------------------------------------------------
def _make_rect(cx: float, cy: float, w: float, h: float, pad: float = 0.0) -> Rect:
    hw = w / 2.0 + pad
    hh = h / 2.0 + pad
    return (cx - hw, cy - hh, cx + hw, cy + hh)


def _rects_overlap(a: Rect, b: Rect) -> bool:
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def _rect_distance(pt: Point, r: Rect) -> float:
    dx = max(r[0] - pt[0], 0.0, pt[0] - r[2])
    dy = max(r[1] - pt[1], 0.0, pt[1] - r[3])
    return math.hypot(dx, dy)


def _orient(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _seg_intersects_seg(a1: Point, a2: Point, b1: Point, b2: Point) -> bool:
    if max(a1[0], a2[0]) < min(b1[0], b2[0]) or max(b1[0], b2[0]) < min(a1[0], a2[0]):
        return False
    if max(a1[1], a2[1]) < min(b1[1], b2[1]) or max(b1[1], b2[1]) < min(a1[1], a2[1]):
        return False
    o1 = _orient(a1, a2, b1)
    o2 = _orient(a1, a2, b2)
    o3 = _orient(b1, b2, a1)
    o4 = _orient(b1, b2, a2)
    return (o1 * o2 < 0.0) and (o3 * o4 < 0.0)


def _seg_intersects_rect(p1: Point, p2: Point, rect: Rect) -> bool:
    left, top, right, bottom = rect
    if left >= right or top >= bottom:
        return False
    x1, y1 = p1
    x2, y2 = p2
    dx = x2 - x1
    dy = y2 - y1
    t0, t1 = 0.0, 1.0
    for p_val, q_val in (
        (-dx, x1 - left),
        (dx, right - x1),
        (-dy, y1 - top),
        (dy, bottom - y1),
    ):
        if abs(p_val) < 1e-9:
            if q_val < 0.0:
                return False
        else:
            r = q_val / p_val
            if p_val < 0.0:
                if r > t1:
                    return False
                if r > t0:
                    t0 = r
            else:
                if r < t0:
                    return False
                if r < t1:
                    t1 = r
    return t0 <= t1


def _point_to_segment_dist(pt: Point, a: Point, b: Point) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    denom = dx * dx + dy * dy
    if denom < 1e-9:
        return math.hypot(pt[0] - ax, pt[1] - ay)
    t = max(0.0, min(1.0, ((pt[0] - ax) * dx + (pt[1] - ay) * dy) / denom))
    return math.hypot(pt[0] - (ax + t * dx), pt[1] - (ay + t * dy))


def _point_in_polygon(pt: Point, poly: list[Point]) -> bool:
    n = len(poly)
    if n < 3:
        return False
    x, y = pt
    inside = False
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1):
            inside = not inside
    return inside


def _polygon_self_intersects(poly: list[Point]) -> bool:
    n = len(poly)
    if n < 4:
        return False
    for i in range(n):
        a1, a2 = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b1, b2 = poly[j], poly[(j + 1) % n]
            if _seg_intersects_seg(a1, a2, b1, b2):
                return True
    return False


def _convex_hull(points: list[Point]) -> list[Point]:
    """Andrew's monotone chain 2D convex hull."""
    pts = sorted(set(points))
    if len(pts) <= 2:
        return pts
    lower: list[Point] = []
    for p in pts:
        while len(lower) >= 2 and _orient(lower[-2], lower[-1], p) <= 0.0:
            lower.pop()
        lower.append(p)
    upper: list[Point] = []
    for p in reversed(pts):
        while len(upper) >= 2 and _orient(upper[-2], upper[-1], p) <= 0.0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def shoelace_direction(points: list[Point]) -> LoopDirection:
    """
    Compute directed polygon orientation in screen coordinates (Y-axis pointing down).

    In screen space (x right, y down), positive signed area corresponds to clockwise
    traversal and negative signed area corresponds to counterclockwise traversal.
    """
    n = len(points)
    if n < 2:
        return "clockwise"
    if n == 2:
        return "clockwise"
    area2 = 0.0
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    return "clockwise" if area2 >= 0.0 else "counterclockwise"


# ---------------------------------------------------------------------------
# Quadratic Bézier Helpers (mirrors CldCausalArcEdge.vue exact math!)
# ---------------------------------------------------------------------------
def _clip_segment_to_rect(
    cx: float,
    cy: float,
    w: float,
    h: float,
    target_x: float,
    target_y: float,
    pad: float = 4.0,
) -> Point:
    dx = target_x - cx
    dy = target_y - cy
    hw = w / 2.0 + pad
    hh = h / 2.0 + pad
    if abs(dx) < 1e-4 and abs(dy) < 1e-4:
        return (cx, cy)
    tx = hw / abs(dx) if abs(dx) > 1e-4 else float("inf")
    ty = hh / abs(dy) if abs(dy) > 1e-4 else float("inf")
    t = min(tx, ty, 1.0)
    return (cx + dx * t, cy + dy * t)


def _eval_quad(p0: Point, pc: Point, p1: Point, t: float) -> Point:
    u = 1.0 - t
    return (
        u * u * p0[0] + 2.0 * u * t * pc[0] + t * t * p1[0],
        u * u * p0[1] + 2.0 * u * t * pc[1] + t * t * p1[1],
    )


def _eval_quad_tangent(p0: Point, pc: Point, p1: Point, t: float) -> Point:
    dx = 2.0 * (1.0 - t) * (pc[0] - p0[0]) + 2.0 * t * (p1[0] - pc[0])
    dy = 2.0 * (1.0 - t) * (pc[1] - p0[1]) + 2.0 * t * (p1[1] - pc[1])
    length = math.hypot(dx, dy) or 1.0
    return (dx / length, dy / length)


def _is_inside_rounded_rect(
    pt: Point,
    cx: float,
    cy: float,
    w: float,
    h: float,
    pad: float = 3.0,
    radius: float = 10.0,
) -> bool:
    """Exact rounded-rectangle signed-distance hit test matching CldVariableNode CSS."""
    hw = w / 2.0 + pad
    hh = h / 2.0 + pad
    r = min(radius + pad, hw, hh)
    dx = abs(pt[0] - cx)
    dy = abs(pt[1] - cy)
    if dx > hw or dy > hh:
        return False
    ix = max(0.0, dx - (hw - r))
    iy = max(0.0, dy - (hh - r))
    return ix * ix + iy * iy <= r * r


def _apply_port_anchor_offset(
    center: Point,
    size: tuple[float, float],
    other: Point,
    port_offset: float,
) -> Point:
    """Subtle anchor spread strictly inside the node box when multiple edges converge."""
    if abs(port_offset) <= 0.1:
        return center
    cx, cy = center
    w, h = size
    dx = other[0] - cx
    dy = other[1] - cy
    if abs(dx) / max(1.0, w) >= abs(dy) / max(1.0, h):
        ny = max(cy - h / 2.0 + 8.0, min(cy + h / 2.0 - 8.0, cy + port_offset))
        return (cx, ny)
    nx = max(cx - w / 2.0 + 14.0, min(cx + w / 2.0 - 14.0, cx + port_offset))
    return (nx, cy)


def _subdivide_quad(p0: Point, pc: Point, p1: Point, t0: float, t1: float) -> tuple[Point, Point, Point]:
    """Exact quadratic Bézier re-parameterization onto sub-interval [t0, t1]."""
    q0 = _eval_quad(p0, pc, p1, t0)
    q1 = _eval_quad(p0, pc, p1, t1)
    mid = _eval_quad(p0, pc, p1, (t0 + t1) / 2.0)
    qc = (
        2.0 * mid[0] - (q0[0] + q1[0]) / 2.0,
        2.0 * mid[1] - (q0[1] + q1[1]) / 2.0,
    )
    return q0, qc, q1


def _build_arc_polyline(
    src_center: Point,
    src_size: tuple[float, float],
    tgt_center: Point,
    tgt_size: tuple[float, float],
    offset: Point,
    *,
    src_port_offset: float = 0.0,
    tgt_port_offset: float = 0.0,
    samples: int = 20,
) -> tuple[Point, Point, Point, list[Point]]:
    """
    Build exact rounded-box boundary-clipped quadratic Bézier curve via de Casteljau
    subdivision (mirrors CldCausalArcEdge.vue 1:1 so curves never hook back into cards).
    """
    p0 = _apply_port_anchor_offset(src_center, src_size, tgt_center, src_port_offset)
    p1 = _apply_port_anchor_offset(tgt_center, tgt_size, src_center, tgt_port_offset)

    chord_mid = ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0)
    apex = (chord_mid[0] + offset[0], chord_mid[1] + offset[1])
    raw_ctrl = (2.0 * apex[0] - chord_mid[0], 2.0 * apex[1] - chord_mid[1])

    steps = 48
    # Find LAST parameter t where curve exits the expanded source rounded-box
    last_in_src = 0
    for i in range(steps):
        if _is_inside_rounded_rect(
            _eval_quad(p0, raw_ctrl, p1, i / steps),
            src_center[0],
            src_center[1],
            src_size[0],
            src_size[1],
            pad=3.0,
            radius=10.0,
        ):
            last_in_src = i
    lo = last_in_src / steps
    hi = min(1.0, (last_in_src + 1) / steps)
    for _ in range(14):
        mid_t = (lo + hi) / 2.0
        if _is_inside_rounded_rect(
            _eval_quad(p0, raw_ctrl, p1, mid_t),
            src_center[0],
            src_center[1],
            src_size[0],
            src_size[1],
            pad=3.0,
            radius=10.0,
        ):
            lo = mid_t
        else:
            hi = mid_t
    t_start = hi

    # Find FIRST parameter t >= t_start where curve enters the expanded target rounded-box
    first_in_tgt = steps
    span = max(1e-4, 1.0 - t_start)
    for j in range(1, steps + 1):
        tj = t_start + (j / steps) * span
        if _is_inside_rounded_rect(
            _eval_quad(p0, raw_ctrl, p1, tj),
            tgt_center[0],
            tgt_center[1],
            tgt_size[0],
            tgt_size[1],
            pad=4.0,
            radius=10.0,
        ):
            first_in_tgt = j
            break
    lo = t_start + (max(0, first_in_tgt - 1) / steps) * span
    hi = t_start + (first_in_tgt / steps) * span
    for _ in range(14):
        mid_t = (lo + hi) / 2.0
        if _is_inside_rounded_rect(
            _eval_quad(p0, raw_ctrl, p1, mid_t),
            tgt_center[0],
            tgt_center[1],
            tgt_size[0],
            tgt_size[1],
            pad=4.0,
            radius=10.0,
        ):
            hi = mid_t
        else:
            lo = mid_t
    t_end = lo

    if t_end <= t_start + 0.015:
        start = _clip_segment_to_rect(
            src_center[0], src_center[1], src_size[0], src_size[1], tgt_center[0], tgt_center[1], pad=3.0
        )
        end = _clip_segment_to_rect(
            tgt_center[0], tgt_center[1], tgt_size[0], tgt_size[1], src_center[0], src_center[1], pad=4.0
        )
        ctrl = ((start[0] + end[0]) / 2.0, (start[1] + end[1]) / 2.0)
    else:
        start, ctrl, end = _subdivide_quad(p0, raw_ctrl, p1, t_start, t_end)

    pts = [_eval_quad(start, ctrl, end, i / samples) for i in range(samples + 1)]
    return start, ctrl, end, pts


def _polyline_intersects_rect(pts: list[Point], rect: Rect, *, trim: int = 1) -> bool:
    sub = pts[trim:-trim] if len(pts) > trim * 2 + 2 else pts
    return any(_seg_intersects_rect(sub[i], sub[i + 1], rect) for i in range(len(sub) - 1))


def _polylines_cross(pts1: list[Point], pts2: list[Point], *, shared_endpoint: bool) -> bool:
    trim = 3 if shared_endpoint else 1
    a = pts1[trim:-trim] if len(pts1) > trim * 2 + 2 else pts1
    b = pts2[trim:-trim] if len(pts2) > trim * 2 + 2 else pts2
    for i in range(len(a) - 1):
        for j in range(len(b) - 1):
            if _seg_intersects_seg(a[i], a[i + 1], b[j], b[j + 1]):
                return True
    return False


# ---------------------------------------------------------------------------
# Stage A: Dual-Graph Ring-Basis Initial Placement + Orientation Search
# ---------------------------------------------------------------------------
def _rotate_cycle_to_anchor(cycle: list[str], anchors: set[str]) -> list[str]:
    for idx, nid in enumerate(cycle):
        if nid in anchors:
            return cycle[idx:] + cycle[:idx]
    return list(cycle)


def _place_single_loop(
    cycle: list[str],
    cx: float,
    cy: float,
    rx: float,
    ry: float,
    *,
    start_angle: float = -math.pi / 2.0,
    clockwise: bool = True,
) -> dict[str, Point]:
    n = len(cycle)
    coords: dict[str, Point] = {}
    if n == 0:
        return coords
    if n == 2:
        coords[cycle[0]] = (cx, cy - ry * 0.72)
        coords[cycle[1]] = (cx, cy + ry * 0.72)
        return coords
    sign = 1.0 if clockwise else -1.0
    for i, nid in enumerate(cycle):
        angle = start_angle + sign * (2.0 * math.pi * i / n)
        coords[nid] = (cx + rx * math.cos(angle), cy + ry * math.sin(angle))
    return coords


def _evaluate_node_layout(
    coords: dict[str, Point],
    loops: list[CldLoop],
    links: list[CldLink],
) -> tuple[int, int, float]:
    """Lower is better: (self_intersecting_loops, straight_edge_crossings, edge_length_cost)."""
    self_x = 0
    for lp in loops:
        poly = [coords[nid] for nid in lp.node_ids if nid in coords]
        if len(poly) >= 4 and _polygon_self_intersects(poly):
            self_x += 1

    active_links = [lk for lk in links if lk.source in coords and lk.target in coords]
    crossings = 0
    len_penalty = 0.0
    for i in range(len(active_links)):
        l1 = active_links[i]
        a1, a2 = coords[l1.source], coords[l1.target]
        d1 = math.hypot(a2[0] - a1[0], a2[1] - a1[1])
        len_penalty += abs(d1 - 245.0)
        for j in range(i + 1, len(active_links)):
            l2 = active_links[j]
            if len({l1.source, l1.target, l2.source, l2.target}) < 4:
                continue
            if _seg_intersects_seg(a1, a2, coords[l2.source], coords[l2.target]):
                crossings += 1

    return (self_x, crossings, round(len_penalty, 1))


def _place_two_loops_bowtie(
    c1: list[str],
    c2: list[str],
    cx: float,
    cy: float,
    links: list[CldLink],
    loops: list[CldLoop],
) -> tuple[dict[str, Point], list[Point]]:
    """
    Horizontal Figure-8 / Bowtie layout.

    When >= 3 nodes are shared between the two loops, bends the shared chain into a
    gentle S-arc (rather than a rigid straight vertical line) so edges along the shared
    segment never skewer intermediate boxes, and evaluates cycle-direction flips to
    guarantee zero twisted/self-intersecting polygons.
    """
    set2 = set(c2)
    shared = [nid for nid in c1 if nid in set2]
    if not shared:
        rx1 = max(175.0, len(c1) * 48.0)
        ry1 = max(135.0, len(c1) * 36.0)
        rx2 = max(175.0, len(c2) * 48.0)
        ry2 = max(135.0, len(c2) * 36.0)
        sep = rx1 + rx2 + 130.0
        left_cx = cx - sep / 2.0
        right_cx = cx + sep / 2.0
        coords = {
            **_place_single_loop(c1, left_cx, cy, rx1, ry1, clockwise=True),
            **_place_single_loop(c2, right_cx, cy, rx2, ry2, clockwise=True),
        }
        return coords, [(left_cx, cy), (right_cx, cy)]

    shared_set = set(shared)
    n_shared = len(shared)

    # Order shared nodes along c1 starting right after c1's exclusive segment so the spine is contiguous
    c1_rot = _rotate_cycle_to_anchor(c1, shared_set)
    # Find first shared node whose predecessor in c1 is NOT shared (if any)
    start_shared_idx = 0
    for idx, nid in enumerate(c1):
        prev_nid = c1[(idx - 1) % len(c1)]
        if nid in shared_set and prev_nid not in shared_set:
            start_shared_idx = idx
            break
    c1_ordered = c1[start_shared_idx:] + c1[:start_shared_idx]
    shared_ordered = [nid for nid in c1_ordered if nid in shared_set]
    c1_excl = [nid for nid in c1_ordered if nid not in shared_set]

    # Order c2 exclusive nodes starting right after the last shared node encountered in c2
    start_c2_excl = 0
    for idx, nid in enumerate(c2):
        prev_nid = c2[(idx - 1) % len(c2)]
        if nid not in shared_set and prev_nid in shared_set:
            start_c2_excl = idx
            break
    c2_ordered = c2[start_c2_excl:] + c2[:start_c2_excl]
    c2_excl = [nid for nid in c2_ordered if nid not in shared_set]

    rx1 = max(215.0, (len(c1_excl) + 1) * 68.0)
    ry1 = max(160.0, (max(len(c1_excl), n_shared) + 1) * 52.0)
    rx2 = max(215.0, (len(c2_excl) + 1) * 68.0)
    ry2 = max(160.0, (max(len(c2_excl), n_shared) + 1) * 52.0)
    left_center = (cx - rx1 * 0.96, cy)
    right_center = (cx + rx2 * 0.96, cy)

    best_coords: dict[str, Point] | None = None
    best_score: tuple[int, int, float] = (999, 999, float("inf"))

    for flip_left in (False, True):
        for flip_right in (False, True):
            for spine_bow in (1.0, -1.0) if n_shared >= 3 else (0.0,):
                cand: dict[str, Point] = {}
                if n_shared == 1:
                    cand[shared_ordered[0]] = (cx, cy)
                else:
                    spine_span = max(170.0, (n_shared - 1) * 126.0)
                    for idx, nid in enumerate(shared_ordered):
                        t = idx / (n_shared - 1)
                        # Gentle bow prevents straight vertical collinearity when n_shared >= 3
                        bow_x = spine_bow * 54.0 * math.sin(math.pi * t) if n_shared >= 3 else 0.0
                        cand[nid] = (cx + bow_x, cy - spine_span / 2.0 + t * spine_span)

                left_seq = list(reversed(c1_excl)) if flip_left else list(c1_excl)
                if len(left_seq) == 1:
                    cand[left_seq[0]] = (left_center[0] - rx1 * 0.78, cy)
                else:
                    for i, nid in enumerate(left_seq):
                        frac = (i + 1) / (len(left_seq) + 1)
                        # Sweep smoothly from bottom-left -> far-left -> top-left
                        angle = math.pi * (0.56 + 0.88 * frac)
                        cand[nid] = (
                            left_center[0] + rx1 * 0.94 * math.cos(angle),
                            cy + ry1 * 0.92 * math.sin(angle),
                        )

                right_seq = list(reversed(c2_excl)) if flip_right else list(c2_excl)
                if len(right_seq) == 1:
                    cand[right_seq[0]] = (right_center[0] + rx2 * 0.78, cy)
                else:
                    for i, nid in enumerate(right_seq):
                        frac = (i + 1) / (len(right_seq) + 1)
                        # Sweep smoothly from top-right -> far-right -> bottom-right
                        angle = math.pi * (-0.44 + 0.88 * frac)
                        cand[nid] = (
                            right_center[0] + rx2 * 0.94 * math.cos(angle),
                            cy + ry2 * 0.92 * math.sin(angle),
                        )

                score = _evaluate_node_layout(cand, loops, links)
                if score < best_score:
                    best_score = score
                    best_coords = cand

    return best_coords or {}, [left_center, right_center]


def _order_loops_by_dual_overlap(loops: list[CldLoop]) -> list[int]:
    """Order loop indices around the dual polygon so heavily sharing loops sit adjacent."""
    k = len(loops)
    if k <= 2:
        return list(range(k))
    sets = [set(lp.node_ids) for lp in loops]
    best_perm = list(range(k))
    best_adj = -1
    # Fix index 0 to break rotational symmetry; test all permutations (k <= 5 -> <= 24 perms)
    for rest in itertools.permutations(range(1, k)):
        perm = [0, *rest]
        adj_score = sum(len(sets[perm[i]] & sets[perm[(i + 1) % k]]) for i in range(k))
        if adj_score > best_adj:
            best_adj = adj_score
            best_perm = perm
    return best_perm


def _place_multi_loops_dual(
    loops: list[CldLoop],
    links: list[CldLink],
    cx: float,
    cy: float,
) -> tuple[dict[str, Point], list[Point]]:
    """
    Dual-graph weighted-centroid ring placement for 3+ feedback loops.

    Unlike naive first-come-first-served placement, every loop computes ideal cyclic
    positions around its own dedicated petal/ring center; shared nodes receive the
    average of their ideal positions across all containing loops, and we search across
    orientations to eliminate self-intersecting loops and minimize crossings.
    """
    k = len(loops)
    order = _order_loops_by_dual_overlap(loops)
    ordered_loops = [loops[i] for i in order]

    # Identify any universal hub node shared by all loops (or >= k - 1 loops)
    membership: dict[str, int] = defaultdict(int)
    for lp in ordered_loops:
        for nid in lp.node_ids:
            membership[nid] += 1
    common_all = [nid for nid, cnt in sorted(membership.items(), key=lambda kv: (-kv[1], kv[0])) if cnt == k]
    hub_id = common_all[0] if common_all else None

    # Dual ring centers (well-separated open petals)
    if k == 3 and hub_id is not None:
        petal_angles = [math.pi, 0.0, math.pi / 2.0]
        dual_dist = 275.0
        ring_centers = [
            (cx + dual_dist * math.cos(a), cy + dual_dist * math.sin(a) * 0.90)
            for a in petal_angles
        ]
    elif k == 3:
        ring_centers = [(cx - 275.0, cy - 35.0), (cx + 275.0, cy - 35.0), (cx, cy + 235.0)]
    else:
        # 4+ loops: balanced diamond/quad with wider horizontal aspect (~1.35)
        dual_rx = max(270.0, k * 72.0)
        dual_ry = max(210.0, k * 54.0)
        ring_centers = [
            (
                cx + dual_rx * math.cos(-math.pi / 2.0 + 2.0 * math.pi * i / k),
                cy + dual_ry * math.sin(-math.pi / 2.0 + 2.0 * math.pi * i / k),
            )
            for i in range(k)
        ]

    # Build candidate direction combinations (2^k <= 16 for k <= 4)
    dir_combos = list(itertools.product((1.0, -1.0), repeat=min(k, 4)))
    best_coords: dict[str, Point] | None = None
    best_score: tuple[int, int, float] = (999, 999, float("inf"))

    for dirs in dir_combos:
        full_dirs = list(dirs) + [1.0] * max(0, k - len(dirs))
        accum_x: dict[str, float] = defaultdict(float)
        accum_y: dict[str, float] = defaultdict(float)
        accum_w: dict[str, float] = defaultdict(float)

        for idx, lp in enumerate(ordered_loops):
            ocx, ocy = ring_centers[idx]
            n = len(lp.node_ids)
            rx = max(170.0, n * 48.0)
            ry = max(138.0, n * 38.0)
            # Rotate cycle so hub (or highest-shared node) sits facing the global center (cx, cy)
            shared_in_lp = [nid for nid in lp.node_ids if membership[nid] >= 2]
            anchor = hub_id if (hub_id and hub_id in lp.node_ids) else (
                max(shared_in_lp, key=lambda nid: membership[nid]) if shared_in_lp else lp.node_ids[0]
            )
            rot = _rotate_cycle_to_anchor(lp.node_ids, {anchor})
            inward_angle = math.atan2(cy - ocy, cx - ocx)
            sign = full_dirs[idx]

            for j, nid in enumerate(rot):
                if nid == hub_id and j == 0:
                    px, py = cx, cy
                    w = 2.0
                else:
                    theta = inward_angle + sign * (2.0 * math.pi * j / max(1, n))
                    px = ocx + rx * math.cos(theta)
                    py = ocy + ry * math.sin(theta)
                    w = 1.0
                accum_x[nid] += px * w
                accum_y[nid] += py * w
                accum_w[nid] += w

        cand: dict[str, Point] = {
            nid: (accum_x[nid] / accum_w[nid], accum_y[nid] / accum_w[nid])
            for nid in accum_x
        }
        score = _evaluate_node_layout(cand, ordered_loops, links)
        if score < best_score:
            best_score = score
            best_coords = cand

    # Map ring centers back to original loop order
    inv_centers: list[Point] = [(cx, cy)] * k
    for pos_idx, orig_idx in enumerate(order):
        inv_centers[orig_idx] = ring_centers[pos_idx]
    return best_coords or {}, inv_centers


# ---------------------------------------------------------------------------
# Stage B: Constrained Force-Directed Refinement + 2-opt Uncrossing
# ---------------------------------------------------------------------------
def _refine_cycle_nodes_force_directed(
    coords: dict[str, Point],
    sizes: dict[str, tuple[float, float]],
    loops: list[CldLoop],
    links: list[CldLink],
    *,
    iterations: int = 85,
) -> None:
    """
    Deterministic constrained spring + box-repulsion + loop-cavity inflation pass.

    Keeps each feedback loop expanded into a clean readable cavity while balancing
    edge lengths, separating boxes generously, and avoiding extreme aspect ratios.
    """
    node_ids = list(coords.keys())
    if len(node_ids) <= 2:
        return

    active_edges = [(lk.source, lk.target) for lk in links if lk.source in coords and lk.target in coords]
    ideal_edge_len = 250.0
    box_pad = 72.0

    for step in range(iterations):
        temp = 1.0 - (step / iterations) * 0.78
        fx: dict[str, float] = {nid: 0.0 for nid in node_ids}
        fy: dict[str, float] = {nid: 0.0 for nid in node_ids}

        # 1. Edge attraction/repulsion spring toward ideal_edge_len
        for u, v in active_edges:
            ux, uy = coords[u]
            vx, vy = coords[v]
            dx = vx - ux
            dy = vy - uy
            dist = math.hypot(dx, dy) or 1.0
            diff = dist - ideal_edge_len
            force = 0.045 * diff
            ux_f = (dx / dist) * force
            uy_f = (dy / dist) * force
            fx[u] += ux_f
            fy[u] += uy_f
            fx[v] -= ux_f
            fy[v] -= uy_f

        # 2. Box-aware pairwise repulsion (generous clearance for curved arcs + +/- badges)
        for i in range(len(node_ids)):
            a = node_ids[i]
            ax, ay = coords[a]
            aw, ah = sizes[a]
            for j in range(i + 1, len(node_ids)):
                b = node_ids[j]
                bx, by = coords[b]
                bw, bh = sizes[b]
                dx = bx - ax
                dy = by - ay
                req_x = (aw + bw) / 2.0 + box_pad
                req_y = (ah + bh) / 2.0 + box_pad
                ox = req_x - abs(dx)
                oy = req_y - abs(dy)
                if ox > 0.0 and oy > 0.0:
                    dist = math.hypot(dx, dy) or 1.0
                    # Stronger push along the axis of least penetration
                    strength = min(ox, oy) * 0.34
                    nx = dx / dist
                    ny = dy / dist
                    fx[a] -= nx * strength
                    fy[a] -= ny * strength
                    fx[b] += nx * strength
                    fy[b] += ny * strength
                else:
                    # Mild inverse-square global repulsion prevents unrelated wings crowding
                    dist = math.hypot(dx, dy) or 1.0
                    if dist < 340.0:
                        rep = 2200.0 / (dist * dist + 400.0)
                        fx[a] -= (dx / dist) * rep
                        fy[a] -= (dy / dist) * rep
                        fx[b] += (dx / dist) * rep
                        fy[b] += (dy / dist) * rep

        # 3. Loop cavity inflation force: opens each loop's interior pocket for R/B badges
        loop_centroids: list[Point] = []
        for lp in loops:
            pts = [coords[nid] for nid in lp.node_ids if nid in coords]
            if len(pts) == 2:
                # 2-node lens: ensure comfortable span so the loop badge fits cleanly between both boxes
                u_id, v_id = lp.node_ids[0], lp.node_ids[1]
                ux, uy = coords[u_id]
                vx, vy = coords[v_id]
                loop_centroids.append(((ux + vx) / 2.0, (uy + vy) / 2.0))
                dx, dy = vx - ux, vy - uy
                dist = math.hypot(dx, dy) or 1.0
                bw_u, bh_u = sizes[u_id]
                bw_v, bh_v = sizes[v_id]
                badge_w, _ = _estimate_badge_size(lp.name, CldLayoutConfig())
                # Horizontal pairs need wider separation than vertical pairs due to wide rectangles
                horiz_weight = abs(dx) / dist
                min_span = horiz_weight * ((bw_u + bw_v) / 2.0 + badge_w + 54.0) + (
                    1.0 - horiz_weight
                ) * ((bh_u + bh_v) / 2.0 + 175.0)
                if dist < min_span:
                    push = (min_span - dist) * 0.14
                    fx[u_id] -= (dx / dist) * push
                    fy[u_id] -= (dy / dist) * push
                    fx[v_id] += (dx / dist) * push
                    fy[v_id] += (dy / dist) * push
                continue
            if len(pts) < 3:
                loop_centroids.append(
                    (
                        sum(p[0] for p in pts) / max(1, len(pts)),
                        sum(p[1] for p in pts) / max(1, len(pts)),
                    )
                )
                continue
            lcx = sum(p[0] for p in pts) / len(pts)
            lcy = sum(p[1] for p in pts) / len(pts)
            loop_centroids.append((lcx, lcy))
            target_rx = max(175.0, len(pts) * 48.0)
            target_ry = max(136.0, len(pts) * 37.0)
            for nid in lp.node_ids:
                if nid not in coords:
                    continue
                nx, ny = coords[nid]
                dx = nx - lcx
                dy = ny - lcy
                ell = math.hypot(dx / target_rx, dy / target_ry) or 0.01
                if ell < 0.94:
                    push = (0.98 - ell) * 18.0
                    dist = math.hypot(dx, dy) or 1.0
                    fx[nid] += (dx / dist) * push
                    fy[nid] += (dy / dist) * push

        # 4. Separate overly close distinct loop cavities so 3-4 loops don't collapse into 1 ring
        for i in range(len(loops)):
            for j in range(i + 1, len(loops)):
                c1x, c1y = loop_centroids[i]
                c2x, c2y = loop_centroids[j]
                dx = c2x - c1x
                dy = c2y - c1y
                dist = math.hypot(dx, dy) or 1.0
                if dist < 245.0:
                    set_i = set(loops[i].node_ids)
                    set_j = set(loops[j].node_ids)
                    excl_i = set_i - set_j
                    excl_j = set_j - set_i
                    push = (245.0 - dist) * 0.06
                    ux, uy = dx / dist, dy / dist
                    for nid in excl_i:
                        if nid in fx:
                            fx[nid] -= ux * push
                            fy[nid] -= uy * push
                    for nid in excl_j:
                        if nid in fx:
                            fx[nid] += ux * push
                            fy[nid] += uy * push

        # 5. Gentle aspect-ratio balance toward ~1.45 landscape proportion
        gx = sum(coords[n][0] for n in node_ids) / len(node_ids)
        gy = sum(coords[n][1] for n in node_ids) / len(node_ids)
        xs = [coords[n][0] for n in node_ids]
        ys = [coords[n][1] for n in node_ids]
        span_x = max(1.0, max(xs) - min(xs))
        span_y = max(1.0, max(ys) - min(ys))
        if span_y > span_x * 1.15:
            for nid in node_ids:
                fx[nid] += (coords[nid][0] - gx) * 0.012
                fy[nid] -= (coords[nid][1] - gy) * 0.014
        elif span_x > span_y * 2.05:
            for nid in node_ids:
                fx[nid] -= (coords[nid][0] - gx) * 0.012
                fy[nid] += (coords[nid][1] - gy) * 0.014

        max_step = 18.0 * temp
        for nid in node_ids:
            mag = math.hypot(fx[nid], fy[nid])
            if mag > max_step:
                scale = max_step / mag
                fx[nid] *= scale
                fy[nid] *= scale
            coords[nid] = (coords[nid][0] + fx[nid], coords[nid][1] + fy[nid])


def _uncross_two_opt_swaps(
    coords: dict[str, Point],
    loops: list[CldLoop],
    links: list[CldLink],
) -> None:
    """Try deterministic pairwise node swaps to strictly untangle twisted loops or crossings."""
    ids = list(coords.keys())
    if len(ids) < 4 or len(ids) > 16:
        return
    best = _evaluate_node_layout(coords, loops, links)
    if best[0] == 0 and best[1] == 0:
        return
    for _round in range(3):
        improved = False
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                a, b = ids[i], ids[j]
                coords[a], coords[b] = coords[b], coords[a]
                cand = _evaluate_node_layout(coords, loops, links)
                if cand < best:
                    best = cand
                    improved = True
                else:
                    coords[a], coords[b] = coords[b], coords[a]
        if not improved or (best[0] == 0 and best[1] == 0):
            break


# ---------------------------------------------------------------------------
# Stage C: Convex-Hull-Outside Multi-Neighbor Exogenous Placement
# ---------------------------------------------------------------------------
def _place_remaining_nodes(
    ir: CausalLoopIR,
    coords: dict[str, Point],
    sizes: dict[str, tuple[float, float]],
    loops: list[CldLoop],
    cx: float,
    cy: float,
    cfg: CldLayoutConfig,
) -> None:
    """
    Place exogenous drivers and non-cycle nodes strictly outside the combined loop
    convex hull, evaluating multi-neighbor centroids and choosing 0-pierce / min-crossing slots.
    """
    unplaced = [v.id for v in ir.variables if v.id not in coords]
    if not unplaced:
        return

    neighbors: dict[str, list[str]] = defaultdict(list)
    for lk in ir.links:
        neighbors[lk.source].append(lk.target)
        neighbors[lk.target].append(lk.source)

    cycle_pts = list(coords.values())
    hull = _convex_hull(cycle_pts) if len(cycle_pts) >= 3 else []
    loop_polys = [
        [coords[n] for n in lp.node_ids if n in coords]
        for lp in loops
        if len(lp.node_ids) >= 3
    ]
    existing_edges = [
        (lk.source, lk.target) for lk in ir.links if lk.source in coords and lk.target in coords
    ]

    if cycle_pts:
        gx = sum(p[0] for p in cycle_pts) / len(cycle_pts)
        gy = sum(p[1] for p in cycle_pts) / len(cycle_pts)
    else:
        gx, gy = cx, cy

    angle_deltas_deg = (0, 22, -22, 44, -44, 68, -68, 95, -95, 130, -130)
    dist_steps = (cfg.exogenous_distance, cfg.exogenous_distance + 55.0, cfg.exogenous_distance + 115.0)

    for idx_u, nid in enumerate(unplaced):
        nw, nh = sizes[nid]
        placed_nbs = [nb for nb in neighbors.get(nid, []) if nb in coords]
        if not placed_nbs:
            ang = -math.pi / 4.0 + idx_u * 0.65
            coords[nid] = (gx + 360.0 * math.cos(ang), gy + 260.0 * math.sin(ang))
            continue

        # Multi-neighbor centroid
        ax = sum(coords[nb][0] for nb in placed_nbs) / len(placed_nbs)
        ay = sum(coords[nb][1] for nb in placed_nbs) / len(placed_nbs)
        dx = ax - gx
        dy = ay - gy
        norm = math.hypot(dx, dy)
        base_angle = math.atan2(dy, dx) if norm >= 8.0 else (-math.pi * 0.75 + idx_u * 0.8)

        # Anchor radial extrusion from the furthest neighbor along base_angle
        best_pt: Point = (ax + cfg.exogenous_distance * math.cos(base_angle), ay + cfg.exogenous_distance * math.sin(base_angle))
        best_cost = float("inf")

        for deg in angle_deltas_deg:
            theta = base_angle + math.radians(deg)
            ux, uy = math.cos(theta), math.sin(theta)
            for dist in dist_steps:
                px = ax + dist * ux
                py = ay + dist * uy
                cand_rect = _make_rect(px, py, nw, nh, pad=cfg.min_node_gap * 0.55)

                cost = 0.0
                # Never drop an exogenous box inside any feedback loop or the combined convex hull
                if hull and _point_in_polygon((px, py), hull):
                    cost += 6000.0
                for poly in loop_polys:
                    if _point_in_polygon((px, py), poly):
                        cost += 6000.0

                # Never overlap any already-placed variable
                for oid, (ox, oy) in coords.items():
                    ow, oh = sizes[oid]
                    if _rects_overlap(cand_rect, _make_rect(ox, oy, ow, oh, pad=8.0)):
                        cost += 4000.0

                # Penalize piercing unrelated nodes or crossing existing edges
                for nb in placed_nbs:
                    nb_pt = coords[nb]
                    for oid, (ox, oy) in coords.items():
                        if oid == nb:
                            continue
                        ow, oh = sizes[oid]
                        if _seg_intersects_rect((px, py), nb_pt, _make_rect(ox, oy, ow, oh, pad=6.0)):
                            cost += 1200.0
                    for e_u, e_v in existing_edges:
                        if nb in (e_u, e_v):
                            continue
                        if _seg_intersects_seg((px, py), nb_pt, coords[e_u], coords[e_v]):
                            cost += 220.0

                # Keep exogenous box tidy, near its neighbors, and prefer clean side/top margins
                total_nb_dist = sum(math.hypot(px - coords[nb][0], py - coords[nb][1]) for nb in placed_nbs)
                cost += total_nb_dist * 0.45 + abs(deg) * 0.4
                if cost < best_cost:
                    best_cost = cost
                    best_pt = (px, py)

        coords[nid] = best_pt


def _resolve_node_overlaps(
    coords: dict[str, Point],
    sizes: dict[str, tuple[float, float]],
    min_gap: float,
    *,
    iterations: int = 42,
) -> None:
    """Iteratively separate any overlapping variable bounding boxes with minimal drift."""
    ids = list(coords.keys())
    for _ in range(iterations):
        moved = False
        for i in range(len(ids)):
            a = ids[i]
            ax, ay = coords[a]
            aw, ah = sizes[a]
            for j in range(i + 1, len(ids)):
                b = ids[j]
                bx, by = coords[b]
                bw, bh = sizes[b]
                dx = bx - ax
                dy = by - ay
                req_x = (aw + bw) / 2.0 + min_gap
                req_y = (ah + bh) / 2.0 + min_gap
                ox = req_x - abs(dx)
                oy = req_y - abs(dy)
                if ox > 0.0 and oy > 0.0:
                    moved = True
                    if ox < oy:
                        push = (ox / 2.0 + 1.0) * (1.0 if dx >= 0 else -1.0)
                        ax -= push
                        bx += push
                    else:
                        push = (oy / 2.0 + 1.0) * (1.0 if dy >= 0 else -1.0)
                        ay -= push
                        by += push
                    coords[a] = (ax, ay)
                    coords[b] = (bx, by)
        if not moved:
            break


# ---------------------------------------------------------------------------
# Stage D: Port Fanning + Multi-Candidate Obstacle-Aware Arc Routing
# ---------------------------------------------------------------------------
def _compute_port_fanning(
    ir: CausalLoopIR,
    centers: dict[str, Point],
    sizes: dict[str, tuple[float, float]],
) -> tuple[dict[str, float], dict[str, float]]:
    """Spread converging/diverging arrows slightly along box edges so heads never stack on corners."""
    src_groups: dict[tuple[str, str], list[tuple[float, str]]] = defaultdict(list)
    tgt_groups: dict[tuple[str, str], list[tuple[float, str]]] = defaultdict(list)

    def _hit_side(c: Point, sz: tuple[float, float], other: Point) -> str:
        dx = other[0] - c[0]
        dy = other[1] - c[1]
        if abs(dx) / max(1.0, sz[0]) >= abs(dy) / max(1.0, sz[1]):
            return "right" if dx >= 0 else "left"
        return "bottom" if dy >= 0 else "top"

    for lk in ir.links:
        p1, p2 = centers.get(lk.source), centers.get(lk.target)
        if not p1 or not p2:
            continue
        s_side = _hit_side(p1, sizes[lk.source], p2)
        t_side = _hit_side(p2, sizes[lk.target], p1)
        s_key = p2[1] if s_side in ("left", "right") else p2[0]
        t_key = p1[1] if t_side in ("left", "right") else p1[0]
        src_groups[(lk.source, s_side)].append((s_key, lk.id))
        tgt_groups[(lk.target, t_side)].append((t_key, lk.id))

    src_offsets: dict[str, float] = {lk.id: 0.0 for lk in ir.links}
    tgt_offsets: dict[str, float] = {lk.id: 0.0 for lk in ir.links}

    for (_nid, side), items in src_groups.items():
        if len(items) <= 1:
            continue
        items.sort(key=lambda it: it[0])
        step = 11.0 if side in ("left", "right") else 18.0
        n = len(items)
        for idx, (_, lid) in enumerate(items):
            src_offsets[lid] = round((idx - (n - 1) / 2.0) * step, 1)

    for (_nid, side), items in tgt_groups.items():
        if len(items) <= 1:
            continue
        items.sort(key=lambda it: it[0])
        step = 11.0 if side in ("left", "right") else 18.0
        n = len(items)
        for idx, (_, lid) in enumerate(items):
            tgt_offsets[lid] = round((idx - (n - 1) / 2.0) * step, 1)

    return src_offsets, tgt_offsets


def _route_arcs_obstacle_aware(
    ir: CausalLoopIR,
    centers: dict[str, Point],
    sizes: dict[str, tuple[float, float]],
    banner_rect: Rect,
    src_port_offsets: dict[str, float],
    tgt_port_offsets: dict[str, float],
    *,
    badge_rects: list[Rect] | None = None,
    initial_offsets: dict[str, Point] | None = None,
    initial_polylines: dict[str, list[Point]] | None = None,
) -> tuple[dict[str, Point], dict[str, list[Point]]]:
    """
    Search multiple curvature candidates per causal link to eliminate variable/banner
    piercing and minimize curve-curve crossings.
    """
    pair_set = {(lk.source, lk.target) for lk in ir.links}
    link_to_loops: dict[str, list[CldLoop]] = defaultdict(list)
    for lp in ir.loops:
        for lid in lp.link_ids:
            link_to_loops[lid].append(lp)

    loop_raw_centroids: dict[str, Point] = {}
    for lp in ir.loops:
        pts = [centers[n] for n in lp.node_ids if n in centers]
        if pts:
            loop_raw_centroids[lp.id] = (
                sum(p[0] for p in pts) / len(pts),
                sum(p[1] for p in pts) / len(pts),
            )

    if centers:
        gx = sum(p[0] for p in centers.values()) / len(centers)
        gy = sum(p[1] for p in centers.values()) / len(centers)
    else:
        gx, gy = 640.0, 360.0

    var_rects: dict[str, Rect] = {
        nid: _make_rect(centers[nid][0], centers[nid][1], sizes[nid][0], sizes[nid][1], pad=6.0)
        for nid in centers
    }

    # Route shorter / primary-loop edges first so outer backbone stabilizes before long chords
    def _link_priority(lk: CldLink) -> tuple[int, float]:
        p1, p2 = centers.get(lk.source, (0.0, 0.0)), centers.get(lk.target, (0.0, 0.0))
        in_loop = 0 if link_to_loops.get(lk.id) else 1
        return (in_loop, math.hypot(p2[0] - p1[0], p2[1] - p1[1]))

    ordered_links = sorted(ir.links, key=_link_priority)
    offsets: dict[str, Point] = dict(initial_offsets or {})
    polylines: dict[str, list[Point]] = dict(initial_polylines or {})
    link_endpoints: dict[str, tuple[str, str]] = {lk.id: (lk.source, lk.target) for lk in ir.links}
    active_badge_rects = badge_rects or []

    def _pick_best_for_link(lk: CldLink) -> tuple[Point, list[Point]]:
        p1 = centers.get(lk.source)
        p2 = centers.get(lk.target)
        if not p1 or not p2:
            return (0.0, 0.0), []
        dx = p2[0] - p1[0]
        dy = p2[1] - p1[1]
        chord = math.hypot(dx, dy)
        if chord < 1e-3:
            return (0.0, 0.0), [p1, p2]

        nx, ny = -dy / chord, dx / chord
        mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
        is_mutual = (lk.target, lk.source) in pair_set

        if is_mutual:
            pref_sign = 1.0
            # Keep mutual pair strictly bowing to its own left-hand side with generous lens height
            ratios = (0.34, 0.44, 0.56, 0.26, 0.68, 0.84)
        else:
            owner_loops = link_to_loops.get(lk.id, [])
            if owner_loops and owner_loops[0].id in loop_raw_centroids:
                ocx, ocy = loop_raw_centroids[owner_loops[0].id]
            else:
                ocx, ocy = gx, gy
            out_x, out_y = mx - ocx, my - ocy
            pref_sign = 1.0 if (nx * out_x + ny * out_y) >= 0.0 else -1.0
            ratios = (
                0.22,
                0.32,
                0.14,
                0.44,
                0.58,
                -0.22,
                -0.36,
                -0.50,
                0.74,
                -0.68,
                0.92,
                -0.86,
            )

        best_off: Point = (0.0, 0.0)
        best_pts: list[Point] = []
        best_cost = float("inf")

        for ratio in ratios:
            sign = pref_sign * (1.0 if ratio >= 0.0 else -1.0)
            mag = max(26.0 if not is_mutual else 64.0, min(280.0, chord * abs(ratio)))
            cand_off = (round(sign * nx * mag, 1), round(sign * ny * mag, 1))
            _, _, _, pts = _build_arc_polyline(
                p1,
                sizes[lk.source],
                p2,
                sizes[lk.target],
                cand_off,
                src_port_offset=src_port_offsets.get(lk.id, 0.0),
                tgt_port_offset=tgt_port_offsets.get(lk.id, 0.0),
                samples=20,
            )

            # 1. Variable & banner piercing penalty (strict top priority)
            pierces = 0
            for vid, vrect in var_rects.items():
                if vid in (lk.source, lk.target):
                    continue
                if _polyline_intersects_rect(pts, vrect, trim=1):
                    pierces += 1
            if _polyline_intersects_rect(pts, banner_rect, trim=1):
                pierces += 1

            # 1b. Badge piercing penalty (active on post-badge arc polish pass)
            badge_pierces = sum(
                1 for brect in active_badge_rects if _polyline_intersects_rect(pts, brect, trim=1)
            )

            # 2. Curve-curve crossing penalty against already routed links
            crossings = 0
            for other_id, other_pts in polylines.items():
                if other_id == lk.id or not other_pts:
                    continue
                o_src, o_tgt = link_endpoints[other_id]
                shared = bool({lk.source, lk.target} & {o_src, o_tgt})
                if _polylines_cross(pts, other_pts, shared_endpoint=shared):
                    crossings += 1

            # 3. Aesthetic preference: favor outward bow and moderate natural curvature
            wrong_side_pen = 75.0 if ratio < 0.0 else 0.0
            excess_bow_pen = max(0.0, abs(ratio) - 0.36) * 125.0 + mag * 0.11
            cost = (
                pierces * 1400.0
                + badge_pierces * 950.0
                + crossings * 320.0
                + wrong_side_pen
                + excess_bow_pen
            )

            if cost < best_cost:
                best_cost = cost
                best_off = cand_off
                best_pts = pts

        return best_off, best_pts

    # Pass 1: route all edges
    for lk in ordered_links:
        off, pts = _pick_best_for_link(lk)
        offsets[lk.id] = off
        polylines[lk.id] = pts

    # Pass 2: polish edges now that every sibling arc is known
    for lk in ordered_links:
        off, pts = _pick_best_for_link(lk)
        offsets[lk.id] = off
        polylines[lk.id] = pts

    return offsets, polylines


# ---------------------------------------------------------------------------
# Stage E: Pole-of-Inaccessibility Loop Badge Placement (Post-Arc Routing!)
# ---------------------------------------------------------------------------
def _actual_loop_visual_direction(
    lp: CldLoop,
    centers: dict[str, Point],
    polylines: dict[str, list[Point]],
) -> LoopDirection:
    """Verify exact CW/CCW direction using sampled curve midpoints (accurate even for 2-node loops)."""
    sampled_ring: list[Point] = []
    for idx, nid in enumerate(lp.node_ids):
        if nid in centers:
            sampled_ring.append(centers[nid])
        if idx < len(lp.link_ids):
            pts = polylines.get(lp.link_ids[idx])
            if pts and len(pts) >= 5:
                sampled_ring.append(pts[len(pts) // 2])
    return shoelace_direction(sampled_ring)


def _compute_loop_badge_positions_post_arcs(
    loops: list[CldLoop],
    centers: dict[str, Point],
    sizes: dict[str, tuple[float, float]],
    banner_rect: Rect,
    polylines: dict[str, list[Point]],
    cfg: CldLayoutConfig,
) -> dict[str, CldLoopBadgeGeometry]:
    """
    Place each loop badge at the clearest open interior pocket of its cycle polygon,
    explicitly avoiding variable boxes, other badges, AND every routed causal arc.
    """
    var_rects = [
        _make_rect(centers[nid][0], centers[nid][1], sizes[nid][0], sizes[nid][1], pad=10.0)
        for nid in centers
    ]
    var_rects.append(banner_rect)
    all_polylines = [pts for pts in polylines.values() if len(pts) >= 4]

    placed_badge_rects: list[Rect] = []
    result: dict[str, CldLoopBadgeGeometry] = {}

    for lp in loops:
        poly = [centers[nid] for nid in lp.node_ids if nid in centers]
        if not poly:
            continue

        bw, bh = _estimate_badge_size(lp.name, cfg)
        cx_cent = sum(p[0] for p in poly) / len(poly)
        cy_cent = sum(p[1] for p in poly) / len(poly)
        is_simple_poly = len(poly) >= 3 and not _polygon_self_intersects(poly)

        candidates: list[Point] = [(cx_cent, cy_cent)]
        if len(poly) == 2:
            # 2-node lens: sample midpoint between actual curved arc midpoints + generous offsets
            arc_mids = [
                polylines[lid][len(polylines[lid]) // 2]
                for lid in lp.link_ids
                if lid in polylines and len(polylines[lid]) >= 3
            ]
            if arc_mids:
                mx = sum(p[0] for p in arc_mids) / len(arc_mids)
                my = sum(p[1] for p in arc_mids) / len(arc_mids)
                candidates.insert(0, (mx, my))
            p0, p1 = poly[0], poly[1]
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            chord = math.hypot(dx, dy) or 1.0
            nx, ny = -dy / chord, dx / chord
            for s in (-48.0, -24.0, 0.0, 24.0, 48.0):
                for t in (-32.0, -16.0, 0.0, 16.0, 32.0):
                    candidates.append((cx_cent + nx * s + (dx / chord) * t, cy_cent + ny * s + (dy / chord) * t))
        else:
            min_x = min(p[0] for p in poly)
            max_x = max(p[0] for p in poly)
            min_y = min(p[1] for p in poly)
            max_y = max(p[1] for p in poly)
            grid_n = 11
            for gx_i in range(1, grid_n):
                for gy_i in range(1, grid_n):
                    px = min_x + (max_x - min_x) * (gx_i / grid_n)
                    py = min_y + (max_y - min_y) * (gy_i / grid_n)
                    if not is_simple_poly or _point_in_polygon((px, py), poly):
                        candidates.append((px, py))
            for r in (24.0, 48.0, 74.0):
                for k_ang in range(8):
                    a = k_ang * math.pi / 4.0
                    pt = (cx_cent + r * math.cos(a), cy_cent + r * math.sin(a))
                    if not is_simple_poly or _point_in_polygon(pt, poly):
                        candidates.append(pt)

        best_pt = (cx_cent, cy_cent)
        best_cost = float("inf")

        for bx, by in candidates:
            brect = _make_rect(bx, by, bw, bh, pad=6.0)
            brect_arc = _make_rect(bx, by, bw, bh, pad=8.0)

            var_hits = sum(1 for vr in var_rects if _rects_overlap(brect, vr))
            badge_hits = sum(1 for br in placed_badge_rects if _rects_overlap(brect, br))
            arc_hits = sum(1 for pts in all_polylines if _polyline_intersects_rect(pts, brect_arc, trim=1))
            outside_pen = 500.0 if (is_simple_poly and not _point_in_polygon((bx, by), poly)) else 0.0

            min_clear = min(
                (_rect_distance((bx, by), vr) for vr in var_rects),
                default=200.0,
            )
            for br in placed_badge_rects:
                min_clear = min(min_clear, _rect_distance((bx, by), br))
            for pts in all_polylines:
                for k_seg in range(1, len(pts) - 2, 2):
                    min_clear = min(min_clear, _point_to_segment_dist((bx, by), pts[k_seg], pts[k_seg + 1]))

            dist_cent = math.hypot(bx - cx_cent, by - cy_cent)
            cost = (
                var_hits * 2400.0
                + badge_hits * 2400.0
                + arc_hits * 1200.0
                + outside_pen
                - min(min_clear, 95.0) * 1.9
                + dist_cent * 0.20
            )
            if cost < best_cost:
                best_cost = cost
                best_pt = (bx, by)

        bx, by = best_pt
        placed_badge_rects.append(_make_rect(bx, by, bw, bh, pad=10.0))
        direction = _actual_loop_visual_direction(lp, centers, polylines)
        result[lp.id] = CldLoopBadgeGeometry(
            x=round(bx - bw / 2.0, 1),
            y=round(by - bh / 2.0, 1),
            width=bw,
            height=bh,
            direction=direction,
        )

    return result


# ---------------------------------------------------------------------------
# Stage F: Unified 2D Collision-Free Polarity (+/-) & Delay Chip Placement
# ---------------------------------------------------------------------------
def _solve_edge_labels(
    ir: CausalLoopIR,
    centers: dict[str, Point],
    sizes: dict[str, tuple[float, float]],
    banner_rect: Rect,
    badge_geoms: dict[str, CldLoopBadgeGeometry],
    arc_offsets: dict[str, Point],
    polylines: dict[str, list[Point]],
    src_port_offsets: dict[str, float],
    tgt_port_offsets: dict[str, float],
) -> dict[str, CldEdgeGeometry]:
    """
    Find collision-free (t, normal_side, normal_dist) positions for every edge's
    delay chip and +/- polarity badge, avoiding nodes, loop badges, other labels,
    and other causal arcs.
    """
    static_rects: list[Rect] = [
        _make_rect(centers[nid][0], centers[nid][1], sizes[nid][0], sizes[nid][1], pad=5.0)
        for nid in centers
    ]
    static_rects.append(banner_rect)
    for bg in badge_geoms.values():
        static_rects.append((bg.x - 5.0, bg.y - 5.0, bg.x + bg.width + 5.0, bg.y + bg.height + 5.0))

    placed_label_rects: list[Rect] = []
    arc_ctrl_cache: dict[str, tuple[Point, Point, Point, float]] = {}

    for lk in ir.links:
        p1, p2 = centers.get(lk.source), centers.get(lk.target)
        off = arc_offsets.get(lk.id, (0.0, 0.0))
        if not p1 or not p2:
            continue
        start, ctrl, end, _ = _build_arc_polyline(
            p1,
            sizes[lk.source],
            p2,
            sizes[lk.target],
            off,
            src_port_offset=src_port_offsets.get(lk.id, 0.0),
            tgt_port_offset=tgt_port_offsets.get(lk.id, 0.0),
            samples=16,
        )
        mid_tan = _eval_quad_tangent(start, ctrl, end, 0.5)
        mid_perp = (-mid_tan[1], mid_tan[0])
        out_dot = mid_perp[0] * off[0] + mid_perp[1] * off[1]
        out_sign = 1.0 if abs(out_dot) < 1e-3 or out_dot >= 0.0 else -1.0
        arc_ctrl_cache[lk.id] = (start, ctrl, end, out_sign)

    delay_solutions: dict[str, tuple[float, float, float]] = {}
    polarity_solutions: dict[str, tuple[float, float, float]] = {}

    def _other_curve_hits(rect: Rect, own_id: str) -> int:
        hits = 0
        for other_id, pts in polylines.items():
            if other_id == own_id or len(pts) < 4:
                continue
            if _polyline_intersects_rect(pts, rect, trim=1):
                hits += 1
        return hits

    # Pass 1: Place delay chips (larger rectangles) first so +/- badges smoothly dodge them
    for lk in ir.links:
        if not lk.has_delay or lk.id not in arc_ctrl_cache:
            delay_solutions[lk.id] = (0.50, 1.0, 22.0)
            continue
        start, ctrl, end, out_sign = arc_ctrl_cache[lk.id]
        chip_w, chip_h = _estimate_delay_chip_size(lk.delay_label)

        best_cfg = (0.50, out_sign, 22.0)
        best_rect: Rect = (0.0, 0.0, 0.0, 0.0)
        best_cost = float("inf")

        for t_cand in (0.50, 0.44, 0.56, 0.38, 0.62, 0.33):
            pt = _eval_quad(start, ctrl, end, t_cand)
            tan = _eval_quad_tangent(start, ctrl, end, t_cand)
            perp = (-tan[1], tan[0])
            for side in (out_sign, -out_sign):
                for dist in (22.0, 30.0, 38.0, 46.0):
                    cx = pt[0] + side * perp[0] * dist
                    cy = pt[1] + side * perp[1] * dist
                    rect = _make_rect(cx, cy, chip_w, chip_h, pad=3.0)

                    static_hits = sum(1 for sr in static_rects if _rects_overlap(rect, sr))
                    label_hits = sum(1 for lr in placed_label_rects if _rects_overlap(rect, lr))
                    curve_hits = _other_curve_hits(rect, lk.id)
                    own_curve_hit = 1 if _polyline_intersects_rect(polylines.get(lk.id, []), _make_rect(cx, cy, chip_w, chip_h, pad=0.0), trim=1) else 0

                    cost = (
                        static_hits * 1800.0
                        + label_hits * 1400.0
                        + curve_hits * 380.0
                        + own_curve_hit * 260.0
                        + (45.0 if side != out_sign else 0.0)
                        + abs(t_cand - 0.50) * 140.0
                        + (dist - 22.0) * 1.4
                    )
                    if cost < best_cost:
                        best_cost = cost
                        best_cfg = (t_cand, side, dist)
                        best_rect = rect

        delay_solutions[lk.id] = best_cfg
        placed_label_rects.append(best_rect)
        # Also reserve the || double-slash zone at delay_t on the curve itself
        slash_pt = _eval_quad(start, ctrl, end, best_cfg[0])
        placed_label_rects.append(_make_rect(slash_pt[0], slash_pt[1], 18.0, 18.0, pad=2.0))

    # Pass 2: Place +/- polarity badges (22x22 circle) centered near the arc midpoint, dodging everything
    for lk in ir.links:
        if lk.id not in arc_ctrl_cache:
            polarity_solutions[lk.id] = (0.50, 1.0, 17.0)
            continue
        start, ctrl, end, out_sign = arc_ctrl_cache[lk.id]
        pol_size = 24.0

        best_cfg = (0.50, out_sign, 17.0)
        best_rect = (0.0, 0.0, 0.0, 0.0)
        best_cost = float("inf")

        t_candidates = (
            (0.50, 0.58, 0.42, 0.64, 0.36, 0.70, 0.30)
            if lk.has_delay
            else (0.50, 0.46, 0.54, 0.42, 0.58, 0.36, 0.64)
        )
        for t_cand in t_candidates:
            pt = _eval_quad(start, ctrl, end, t_cand)
            tan = _eval_quad_tangent(start, ctrl, end, t_cand)
            perp = (-tan[1], tan[0])
            for side in (out_sign, -out_sign):
                for dist in (17.0, 23.0, 30.0, 37.0):
                    cx = pt[0] + side * perp[0] * dist
                    cy = pt[1] + side * perp[1] * dist
                    rect = _make_rect(cx, cy, pol_size, pol_size, pad=2.5)

                    static_hits = sum(1 for sr in static_rects if _rects_overlap(rect, sr))
                    label_hits = sum(1 for lr in placed_label_rects if _rects_overlap(rect, lr))
                    curve_hits = _other_curve_hits(rect, lk.id)

                    cost = (
                        static_hits * 1800.0
                        + label_hits * 1500.0
                        + curve_hits * 320.0
                        + (36.0 if side != out_sign else 0.0)
                        + abs(t_cand - 0.50) * 180.0
                        + (dist - 17.0) * 1.6
                    )
                    if cost < best_cost:
                        best_cost = cost
                        best_cfg = (t_cand, side, dist)
                        best_rect = rect

        polarity_solutions[lk.id] = best_cfg
        placed_label_rects.append(best_rect)

    edge_geoms: dict[str, CldEdgeGeometry] = {}
    for lk in ir.links:
        off = arc_offsets.get(lk.id, (0.0, 0.0))
        pt, ps, pd = polarity_solutions.get(lk.id, (0.50, 1.0, 17.0))
        dt, ds, dd = delay_solutions.get(lk.id, (0.50, 1.0, 22.0))
        edge_geoms[lk.id] = CldEdgeGeometry(
            curve_offset_x=round(off[0], 1),
            curve_offset_y=round(off[1], 1),
            polarity_t=round(pt, 3),
            polarity_side=1.0 if ps >= 0.0 else -1.0,
            polarity_dist=round(pd, 1),
            delay_t=round(dt, 3),
            delay_side=1.0 if ds >= 0.0 else -1.0,
            delay_dist=round(dd, 1),
            source_port_offset=src_port_offsets.get(lk.id, 0.0),
            target_port_offset=tgt_port_offsets.get(lk.id, 0.0),
        )
    return edge_geoms


# ---------------------------------------------------------------------------
# Main Layout Entrypoint
# ---------------------------------------------------------------------------
def compute_cld_layout(
    ir: CausalLoopIR,
    *,
    config: CldLayoutConfig | None = None,
) -> CldLayoutResult:
    """Compute publication-grade ring geometry for all variables, arcs, badges, and labels."""
    cfg = config or CldLayoutConfig()
    sizes: dict[str, tuple[float, float]] = {
        v.id: estimate_variable_box(v.label, is_core=(v.role == "core"), cfg=cfg)
        for v in ir.variables
    }

    cx = cfg.canvas_center_x
    cy = 410.0
    loops = ir.loops
    centers: dict[str, Point] = {}

    # Stage A: Dual-graph ring-basis initial placement
    if len(loops) == 0:
        n = len(ir.variables)
        rx = max(230.0, n * 54.0)
        ry = max(165.0, n * 38.0)
        centers = _place_single_loop([v.id for v in ir.variables], cx, cy, rx, ry)
    elif len(loops) == 1:
        c1 = loops[0].node_ids
        rx = max(240.0, len(c1) * 62.0)
        ry = max(170.0, len(c1) * 44.0)
        centers = _place_single_loop(c1, cx, cy, rx, ry, clockwise=True)
    elif len(loops) == 2:
        centers, _ = _place_two_loops_bowtie(
            loops[0].node_ids, loops[1].node_ids, cx, cy, ir.links, loops
        )
    else:
        centers, _ = _place_multi_loops_dual(loops, ir.links, cx, cy)

    # Stage B: Constrained force-directed cavity refinement + 2-opt uncrossing
    if len(loops) >= 2 and len(centers) >= 4:
        _refine_cycle_nodes_force_directed(centers, sizes, loops, ir.links)
        _uncross_two_opt_swaps(centers, loops, ir.links)

    # Guarantee generous box separation before placing exogenous drivers
    _resolve_node_overlaps(centers, sizes, cfg.min_node_gap)

    # Stage C: Multi-neighbor convex-hull-outside exogenous variable placement
    _place_remaining_nodes(ir, centers, sizes, loops, cx, cy, cfg)

    # Final zero-overlap pass across all variables
    _resolve_node_overlaps(centers, sizes, cfg.min_node_gap)

    # Normalize coordinates vertically below banner and horizontally centered on canvas_center_x
    is_zh = ir.language.lower().startswith("zh")
    prefix = "动态问题：" if is_zh else "Dynamic question: "
    banner_text = (
        ir.dynamic_question
        if ir.dynamic_question.startswith(prefix)
        else f"{prefix}{ir.dynamic_question}"
    )
    banner_w, banner_h = estimate_banner_box(banner_text, cfg)

    if centers:
        min_x = min(centers[nid][0] - sizes[nid][0] / 2.0 for nid in centers)
        max_x = max(centers[nid][0] + sizes[nid][0] / 2.0 for nid in centers)
        min_y = min(centers[nid][1] - sizes[nid][1] / 2.0 for nid in centers)
        target_top_y = cfg.banner_top_y + banner_h + cfg.top_margin_below_banner
        shift_x = cfg.canvas_center_x - (min_x + max_x) / 2.0
        shift_y = target_top_y - min_y
        for nid in list(centers.keys()):
            px, py = centers[nid]
            centers[nid] = (round(px + shift_x, 1), round(py + shift_y, 1))

    banner_geom = CldNodeGeometry(
        x=round(cfg.canvas_center_x - banner_w / 2.0, 1),
        y=cfg.banner_top_y,
        width=banner_w,
        height=banner_h,
    )
    banner_rect: Rect = (
        banner_geom.x - 8.0,
        banner_geom.y - 8.0,
        banner_geom.x + banner_geom.width + 8.0,
        banner_geom.y + banner_geom.height + 8.0,
    )

    var_geoms: dict[str, CldNodeGeometry] = {}
    for v in ir.variables:
        px, py = centers.get(v.id, (cfg.canvas_center_x, 380.0))
        w, h = sizes[v.id]
        var_geoms[v.id] = CldNodeGeometry(
            x=round(px - w / 2.0, 1),
            y=round(py - h / 2.0, 1),
            width=w,
            height=h,
        )

    # Stage D: Port fanning + multi-candidate obstacle-aware arc routing
    src_port_offsets, tgt_port_offsets = _compute_port_fanning(ir, centers, sizes)
    arc_offsets, polylines = _route_arcs_obstacle_aware(
        ir, centers, sizes, banner_rect, src_port_offsets, tgt_port_offsets
    )

    # Stage E: Pole-of-inaccessibility loop badge placement (avoiding nodes AND routed arcs)
    loop_badge_geoms = _compute_loop_badge_positions_post_arcs(
        loops, centers, sizes, banner_rect, polylines, cfg
    )

    # Stage E2: Post-badge arc polish pass so any arc grazing a placed badge bows cleanly around it
    badge_rects: list[Rect] = [
        (bg.x - 6.0, bg.y - 6.0, bg.x + bg.width + 6.0, bg.y + bg.height + 6.0)
        for bg in loop_badge_geoms.values()
    ]
    if badge_rects:
        arc_offsets, polylines = _route_arcs_obstacle_aware(
            ir,
            centers,
            sizes,
            banner_rect,
            src_port_offsets,
            tgt_port_offsets,
            badge_rects=badge_rects,
            initial_offsets=arc_offsets,
            initial_polylines=polylines,
        )
        # Re-verify loop visual direction after arc polish
        loop_badge_geoms = {
            lp.id: CldLoopBadgeGeometry(
                x=loop_badge_geoms[lp.id].x,
                y=loop_badge_geoms[lp.id].y,
                width=loop_badge_geoms[lp.id].width,
                height=loop_badge_geoms[lp.id].height,
                direction=_actual_loop_visual_direction(lp, centers, polylines),
            )
            for lp in loops
            if lp.id in loop_badge_geoms
        }

    # Stage F: Unified 2D collision-free polarity & delay label placement
    edge_geoms = _solve_edge_labels(
        ir,
        centers,
        sizes,
        banner_rect,
        loop_badge_geoms,
        arc_offsets,
        polylines,
        src_port_offsets,
        tgt_port_offsets,
    )

    all_boxes = [banner_geom, *var_geoms.values()]
    max_right = max((b.x + b.width for b in all_boxes), default=1200.0) + 120.0
    max_bottom = max((b.y + b.height for b in all_boxes), default=780.0) + 120.0

    return CldLayoutResult(
        banner_geometry=banner_geom,
        variable_geometries=var_geoms,
        edge_geometries=edge_geoms,
        loop_badge_geometries=loop_badge_geoms,
        canvas_width=round(max_right, 1),
        canvas_height=round(max_bottom, 1),
    )
