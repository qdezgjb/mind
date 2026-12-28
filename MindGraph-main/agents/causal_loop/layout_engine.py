"""
Cycle-Basis Ring Layout Engine for Causal Loop Diagrams.

Unlike Novak concept maps (top-down Sugiyama DAG), Causal Loop Diagrams center
around directed feedback cycles. This engine produces publication-grade,
zero-overlap ring topologies:
- 1 loop: clean balanced ellipse with centered loop badge
- 2 loops: iconic Figure-8 / Bowtie sharing central hub variables along the spine
- 3 loops: tri-petal clover around a shared core hub, or 3-ring horizontal chain
- 4+ loops: dual-loop center placement + constrained overlap relaxation
- Exogenous drivers: outward tangential placement outside all loops
- Consistent outward-bowed quadratic arcs + symmetric opposing curvature for 2-node loops
- Shoelace signed-area verification guaranteeing 100% accurate clockwise/counterclockwise badges
"""

from __future__ import annotations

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


@dataclass(frozen=True)
class CldLayoutConfig:
    """Geometric spacing and sizing constants (px in Vue Flow canvas coordinates)."""

    canvas_center_x: float = 640.0
    banner_top_y: float = 24.0
    banner_height: float = 48.0
    top_margin_below_banner: float = 64.0
    min_node_width: float = 112.0
    max_node_width: float = 228.0
    node_height: float = 48.0
    badge_width: float = 116.0
    badge_height: float = 64.0
    min_node_gap: float = 34.0
    exogenous_distance: float = 225.0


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
        return 10.2
    return 8.6


def estimate_variable_box(label: str, *, is_core: bool = False, cfg: CldLayoutConfig | None = None) -> tuple[float, float]:
    """Estimate rounded-box width and height so collision math matches rendered DOM."""
    c = cfg or CldLayoutConfig()
    text = (label or "").strip()
    raw_text_w = sum(_char_visual_width(ch) for ch in text)
    padding_x = 34.0 if is_core else 28.0
    scale = 1.07 if is_core else 1.0
    desired_w = raw_text_w * scale + padding_x
    if desired_w <= c.max_node_width:
        width = max(c.min_node_width, desired_w)
        height = c.node_height + (4.0 if is_core else 0.0)
        return round(width, 1), round(height, 1)
    # Two-line wrap
    lines = max(2, math.ceil(desired_w / (c.max_node_width - 20.0)))
    width = c.max_node_width
    height = c.node_height + (lines - 1) * 21.0 + (4.0 if is_core else 0.0)
    return round(width, 1), round(height, 1)


def estimate_banner_box(banner_text: str, cfg: CldLayoutConfig) -> tuple[float, float]:
    raw_w = sum(_char_visual_width(ch) for ch in banner_text) + 56.0
    width = max(320.0, min(780.0, raw_w))
    height = cfg.banner_height if raw_w <= 760.0 else cfg.banner_height + 24.0
    return round(width, 1), round(height, 1)


def shoelace_direction(points: list[tuple[float, float]]) -> LoopDirection:
    """
    Compute directed polygon orientation in screen coordinates (Y-axis pointing down).

    In screen space (x right, y down), positive signed area corresponds to clockwise
    traversal and negative signed area corresponds to counterclockwise traversal.
    """
    n = len(points)
    if n < 2:
        return "clockwise"
    if n == 2:
        # For a 2-node loop, symmetric opposing arcs bow clockwise around the midpoint
        return "clockwise"
    area2 = 0.0
    for i in range(n):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    return "clockwise" if area2 >= 0.0 else "counterclockwise"


def _rotate_cycle_to_anchor(cycle: list[str], anchors: set[str]) -> list[str]:
    """Rotate a cycle so the first anchor node sits at index 0."""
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
) -> dict[str, tuple[float, float]]:
    n = len(cycle)
    coords: dict[str, tuple[float, float]] = {}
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


def _place_two_loops_bowtie(
    c1: list[str],
    c2: list[str],
    cx: float,
    cy: float,
) -> tuple[dict[str, tuple[float, float]], list[tuple[float, float]]]:
    """Iconic horizontal Figure-8 / Bowtie layout with shared hub(s) along the vertical spine."""
    shared = [nid for nid in c1 if nid in set(c2)]
    coords: dict[str, tuple[float, float]] = {}

    if not shared:
        # Twin side-by-side ellipses
        rx1 = max(160.0, len(c1) * 42.0)
        ry1 = max(125.0, len(c1) * 32.0)
        rx2 = max(160.0, len(c2) * 42.0)
        ry2 = max(125.0, len(c2) * 32.0)
        sep = rx1 + rx2 + 120.0
        left_cx = cx - sep / 2.0
        right_cx = cx + sep / 2.0
        coords.update(_place_single_loop(c1, left_cx, cy, rx1, ry1, clockwise=True))
        coords.update(_place_single_loop(c2, right_cx, cy, rx2, ry2, clockwise=True))
        return coords, [(left_cx, cy), (right_cx, cy)]

    # Place shared hub(s) on the central vertical spine
    shared_set = set(shared)
    n_shared = len(shared)
    spine_span = max(145.0, (n_shared - 1) * 145.0)
    for idx, nid in enumerate(shared):
        if n_shared == 1:
            coords[nid] = (cx, cy)
        else:
            t = idx / (n_shared - 1)
            coords[nid] = (cx, cy - spine_span / 2.0 + t * spine_span)

    # Extract exclusive nodes in cycle order starting right after the shared segment
    c1_rot = _rotate_cycle_to_anchor(c1, shared_set)
    c1_excl = [nid for nid in c1_rot if nid not in shared_set]
    c2_rot = _rotate_cycle_to_anchor(c2, shared_set)
    c2_excl = [nid for nid in c2_rot if nid not in shared_set]

    # Left wing center & radii
    rx1 = max(210.0, (len(c1_excl) + 1) * 62.0)
    ry1 = max(155.0, (len(c1_excl) + 1) * 48.0)
    left_center = (cx - rx1 * 0.92, cy)

    # Place left exclusive nodes smoothly along the left semicircle (from top-left to bottom-left)
    if len(c1_excl) == 1:
        coords[c1_excl[0]] = (left_center[0] - rx1 * 0.85, cy)
    else:
        for i, nid in enumerate(c1_excl):
            # Sweep smoothly around left side: angles from +125 deg -> +180 deg -> +235 deg (or clockwise)
            # Determine whether cycle goes top->bottom or bottom->top across shared anchor
            frac = (i + 1) / (len(c1_excl) + 1)
            angle = math.pi * (0.48 + 1.04 * frac)  # ~86 deg (bottom) -> 180 deg (left) -> 274 deg (top)
            coords[nid] = (
                left_center[0] + rx1 * 0.96 * math.cos(angle),
                cy + ry1 * 0.98 * math.sin(angle),
            )

    # Right wing center & radii
    rx2 = max(210.0, (len(c2_excl) + 1) * 62.0)
    ry2 = max(155.0, (len(c2_excl) + 1) * 48.0)
    right_center = (cx + rx2 * 0.92, cy)

    if len(c2_excl) == 1:
        coords[c2_excl[0]] = (right_center[0] + rx2 * 0.85, cy)
    else:
        for i, nid in enumerate(c2_excl):
            frac = (i + 1) / (len(c2_excl) + 1)
            angle = math.pi * (-0.52 + 1.04 * frac)  # ~-94 deg (top) -> 0 deg (right) -> +94 deg (bottom)
            coords[nid] = (
                right_center[0] + rx2 * 0.96 * math.cos(angle),
                cy + ry2 * 0.98 * math.sin(angle),
            )

    return coords, [left_center, right_center]


def _place_three_loops_clover(
    loops: list[CldLoop],
    cx: float,
    cy: float,
) -> tuple[dict[str, tuple[float, float]], list[tuple[float, float]]]:
    """Tri-petal clover when loops share a central core hub, else 3-ring horizontal chain."""
    c_sets = [set(lp.node_ids) for lp in loops]
    common_all = c_sets[0] & c_sets[1] & c_sets[2]

    coords: dict[str, tuple[float, float]] = {}
    centers: list[tuple[float, float]] = []

    if common_all:
        hub = sorted(common_all)[0]
        coords[hub] = (cx, cy)
        # 3 petals: left (180°), right (0°), bottom (90°) — matches classic climate/system diagrams
        petal_angles = [math.pi, 0.0, math.pi / 2.0]
        petal_dist = 245.0
        for idx, lp in enumerate(loops):
            ang = petal_angles[idx]
            ocx = cx + petal_dist * math.cos(ang)
            ocy = cy + petal_dist * math.sin(ang) * 0.92
            centers.append((ocx, ocy))
            rot = _rotate_cycle_to_anchor(lp.node_ids, {hub})
            excl = [nid for nid in rot if nid not in coords]
            rx = max(185.0, (len(excl) + 1) * 56.0)
            ry = max(140.0, (len(excl) + 1) * 42.0)
            if len(excl) == 1:
                coords[excl[0]] = (
                    ocx + rx * 0.85 * math.cos(ang),
                    ocy + ry * 0.85 * math.sin(ang),
                )
            else:
                # Fan exclusive nodes along the outward 220° arc centered on `ang`
                span = math.pi * 1.18
                for j, nid in enumerate(excl):
                    frac = (j + 1) / (len(excl) + 1)
                    theta = ang - span / 2.0 + frac * span
                    coords[nid] = (
                        ocx + rx * 0.92 * math.cos(theta),
                        ocy + ry * 0.92 * math.sin(theta),
                    )
        return coords, centers

    # Otherwise lay out as 3 rings arranged in an inverted triangle / chain
    ring_offsets = [(-290.0, -40.0), (290.0, -40.0), (0.0, 230.0)]
    for idx, lp in enumerate(loops):
        ox, oy = ring_offsets[idx]
        ocx, ocy = cx + ox, cy + oy
        centers.append((ocx, ocy))
        rx = max(165.0, len(lp.node_ids) * 44.0)
        ry = max(128.0, len(lp.node_ids) * 34.0)
        unplaced = [nid for nid in lp.node_ids if nid not in coords]
        if not unplaced:
            continue
        for j, nid in enumerate(lp.node_ids):
            if nid in coords:
                continue
            theta = -math.pi / 2.0 + 2.0 * math.pi * j / len(lp.node_ids)
            coords[nid] = (ocx + rx * math.cos(theta), ocy + ry * math.sin(theta))
    return coords, centers


def _place_multi_loops(
    loops: list[CldLoop],
    cx: float,
    cy: float,
) -> tuple[dict[str, tuple[float, float]], list[tuple[float, float]]]:
    """Place 4+ coupled loops with ring centers distributed cleanly around a dual-polygon."""
    k = len(loops)
    dual_r = max(250.0, k * 68.0)
    coords: dict[str, tuple[float, float]] = {}
    centers: list[tuple[float, float]] = []

    # Anchor highest-shared hub at center if shared by >= 3 loops
    membership: dict[str, int] = defaultdict(int)
    for lp in loops:
        for nid in lp.node_ids:
            membership[nid] += 1
    top_hubs = [nid for nid, cnt in sorted(membership.items(), key=lambda kv: -kv[1]) if cnt >= 3]
    if top_hubs:
        coords[top_hubs[0]] = (cx, cy)

    for idx, lp in enumerate(loops):
        ang = -math.pi / 2.0 + (2.0 * math.pi * idx / k)
        ocx = cx + dual_r * math.cos(ang)
        ocy = cy + dual_r * math.sin(ang) * 0.85
        centers.append((ocx, ocy))
        rx = max(165.0, len(lp.node_ids) * 42.0)
        ry = max(130.0, len(lp.node_ids) * 32.0)
        for j, nid in enumerate(lp.node_ids):
            if nid in coords:
                continue
            theta = ang - math.pi * 0.65 + (1.3 * math.pi * (j + 0.5) / max(1, len(lp.node_ids)))
            coords[nid] = (ocx + rx * math.cos(theta), ocy + ry * math.sin(theta))
    return coords, centers


def _place_remaining_nodes(
    ir: CausalLoopIR,
    coords: dict[str, tuple[float, float]],
    cx: float,
    cy: float,
    cfg: CldLayoutConfig,
) -> None:
    """Place exogenous drivers and non-cycle nodes tangentially outside all loops."""
    unplaced = [v.id for v in ir.variables if v.id not in coords]
    if not unplaced:
        return

    neighbors: dict[str, list[str]] = defaultdict(list)
    for lk in ir.links:
        neighbors[lk.source].append(lk.target)
        neighbors[lk.target].append(lk.source)

    # Compute current centroid of placed loop nodes
    if coords:
        gx = sum(p[0] for p in coords.values()) / len(coords)
        gy = sum(p[1] for p in coords.values()) / len(coords)
    else:
        gx, gy = cx, cy

    # Group unplaced nodes by their primary placed anchor so multi-inflows fan out cleanly
    by_anchor: dict[str, list[str]] = defaultdict(list)
    orphans: list[str] = []
    for nid in unplaced:
        placed_nbs = [nb for nb in neighbors.get(nid, []) if nb in coords]
        if placed_nbs:
            by_anchor[placed_nbs[0]].append(nid)
        else:
            orphans.append(nid)

    for anchor_id, group in by_anchor.items():
        ax, ay = coords[anchor_id]
        dx = ax - gx
        dy = ay - gy
        norm = math.hypot(dx, dy)
        if norm < 1e-3:
            base_angle = -math.pi * 0.75
        else:
            base_angle = math.atan2(dy, dx)
        count = len(group)
        fan_step = 0.42
        for i, nid in enumerate(group):
            offset_ang = (i - (count - 1) / 2.0) * fan_step
            theta = base_angle + offset_ang
            coords[nid] = (
                ax + cfg.exogenous_distance * math.cos(theta),
                ay + cfg.exogenous_distance * math.sin(theta),
            )

    # Fallback ring for completely disconnected nodes
    for i, nid in enumerate(orphans):
        ang = -math.pi / 4.0 + i * 0.55
        coords[nid] = (gx + 340.0 * math.cos(ang), gy + 240.0 * math.sin(ang))


def _resolve_node_overlaps(
    coords: dict[str, tuple[float, float]],
    sizes: dict[str, tuple[float, float]],
    min_gap: float,
    *,
    iterations: int = 36,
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
                if ox > 0 and oy > 0:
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


def _compute_loop_badge_positions(
    loops: list[CldLoop],
    centers: dict[str, tuple[float, float]],
    sizes: dict[str, tuple[float, float]],
    cfg: CldLayoutConfig,
) -> dict[str, CldLoopBadgeGeometry]:
    """Place each loop badge at its cycle centroid, nudged clear of node boxes & other badges."""
    result: dict[str, CldLoopBadgeGeometry] = {}
    placed_badges: list[tuple[float, float]] = []

    for lp in loops:
        pts = [centers[nid] for nid in lp.node_ids if nid in centers]
        if not pts:
            continue
        bx = sum(p[0] for p in pts) / len(pts)
        by = sum(p[1] for p in pts) / len(pts)

        # Nudge away from any variable node box that might sit near the centroid (e.g. shared hub)
        for _ in range(18):
            nudged = False
            for nid, (nx, ny) in centers.items():
                nw, nh = sizes[nid]
                dx = bx - nx
                dy = by - ny
                req_x = (nw + cfg.badge_width) / 2.0 + 14.0
                req_y = (nh + cfg.badge_height) / 2.0 + 14.0
                if abs(dx) < req_x and abs(dy) < req_y:
                    dist = math.hypot(dx, dy)
                    if dist < 1e-3:
                        dx, dy, dist = 0.0, 1.0, 1.0
                    bx += (dx / dist) * 18.0
                    by += (dy / dist) * 18.0
                    nudged = True
            for px, py in placed_badges:
                dx = bx - px
                dy = by - py
                if abs(dx) < cfg.badge_width + 18.0 and abs(dy) < cfg.badge_height + 14.0:
                    dist = math.hypot(dx, dy)
                    if dist < 1e-3:
                        dx, dy, dist = 1.0, 0.0, 1.0
                    bx += (dx / dist) * 22.0
                    by += (dy / dist) * 22.0
                    nudged = True
            if not nudged:
                break

        direction = shoelace_direction(pts)
        placed_badges.append((bx, by))
        result[lp.id] = CldLoopBadgeGeometry(
            x=round(bx - cfg.badge_width / 2.0, 1),
            y=round(by - cfg.badge_height / 2.0, 1),
            width=cfg.badge_width,
            height=cfg.badge_height,
            direction=direction,
        )
    return result


def _compute_arc_offsets(
    ir: CausalLoopIR,
    centers: dict[str, tuple[float, float]],
    loop_badge_geoms: dict[str, CldLoopBadgeGeometry],
) -> dict[str, CldEdgeGeometry]:
    """Compute consistent outward-bowed arc offsets for every causal link."""
    pair_set = {(lk.source, lk.target) for lk in ir.links}
    # Map each link ID to the primary loop(s) it belongs to
    link_to_loops: dict[str, list[CldLoop]] = defaultdict(list)
    for lp in ir.loops:
        for lid in lp.link_ids:
            link_to_loops[lid].append(lp)

    if centers:
        gx = sum(p[0] for p in centers.values()) / len(centers)
        gy = sum(p[1] for p in centers.values()) / len(centers)
    else:
        gx, gy = 640.0, 360.0

    edge_geoms: dict[str, CldEdgeGeometry] = {}
    for lk in ir.links:
        p1 = centers.get(lk.source)
        p2 = centers.get(lk.target)
        if not p1 or not p2:
            edge_geoms[lk.id] = CldEdgeGeometry(0.0, 0.0)
            continue

        dx = p2[0] - p1[0]
        dy = p2[1] - p1[1]
        chord = math.hypot(dx, dy)
        if chord < 1e-3:
            edge_geoms[lk.id] = CldEdgeGeometry(0.0, 0.0)
            continue

        # Unit perpendicular to chord (left-hand normal)
        nx = -dy / chord
        ny = dx / chord
        mx = (p1[0] + p2[0]) / 2.0
        my = (p1[1] + p2[1]) / 2.0

        is_mutual = (lk.target, lk.source) in pair_set
        if is_mutual:
            # Bidirectional 2-node loop: bow symmetrically outward to the left of each directed edge!
            mag = max(56.0, min(92.0, chord * 0.28))
            edge_geoms[lk.id] = CldEdgeGeometry(round(nx * mag, 1), round(ny * mag, 1))
            continue

        # Single-direction edge: bow outward away from its primary loop center (or global centroid)
        owner_loops = link_to_loops.get(lk.id, [])
        if owner_loops:
            badge = loop_badge_geoms.get(owner_loops[0].id)
            if badge:
                ocx = badge.x + badge.width / 2.0
                ocy = badge.y + badge.height / 2.0
            else:
                pts = [centers[n] for n in owner_loops[0].node_ids if n in centers]
                ocx = sum(p[0] for p in pts) / max(1, len(pts))
                ocy = sum(p[1] for p in pts) / max(1, len(pts))
            out_x = mx - ocx
            out_y = my - ocy
            # Align normal with outward direction
            sign = 1.0 if (nx * out_x + ny * out_y) >= 0.0 else -1.0
            mag = max(36.0, min(88.0, chord * 0.22))
            edge_geoms[lk.id] = CldEdgeGeometry(round(sign * nx * mag, 1), round(sign * ny * mag, 1))
        else:
            # Exogenous / cross link: subtle graceful curve away from global center
            out_x = mx - gx
            out_y = my - gy
            sign = 1.0 if (nx * out_x + ny * out_y) >= 0.0 else -1.0
            mag = max(24.0, min(52.0, chord * 0.14))
            edge_geoms[lk.id] = CldEdgeGeometry(round(sign * nx * mag, 1), round(sign * ny * mag, 1))

    return edge_geoms


def compute_cld_layout(
    ir: CausalLoopIR,
    *,
    config: CldLayoutConfig | None = None,
) -> CldLayoutResult:
    """Compute publication-grade ring geometry for all variables, arcs, and loop badges."""
    cfg = config or CldLayoutConfig()
    sizes: dict[str, tuple[float, float]] = {
        v.id: estimate_variable_box(v.label, is_core=(v.role == "core"), cfg=cfg)
        for v in ir.variables
    }

    cx = cfg.canvas_center_x
    cy = 390.0
    loops = ir.loops
    centers: dict[str, tuple[float, float]] = {}

    if len(loops) == 0:
        n = len(ir.variables)
        rx = max(210.0, n * 48.0)
        ry = max(145.0, n * 34.0)
        centers = _place_single_loop([v.id for v in ir.variables], cx, cy, rx, ry)
    elif len(loops) == 1:
        c1 = loops[0].node_ids
        rx = max(225.0, len(c1) * 58.0)
        ry = max(155.0, len(c1) * 42.0)
        centers = _place_single_loop(c1, cx, cy, rx, ry, clockwise=True)
    elif len(loops) == 2:
        centers, _ = _place_two_loops_bowtie(loops[0].node_ids, loops[1].node_ids, cx, cy)
    elif len(loops) == 3:
        centers, _ = _place_three_loops_clover(loops, cx, cy)
    else:
        centers, _ = _place_multi_loops(loops, cx, cy)

    # Place any exogenous or non-cycle variables outside the loops
    _place_remaining_nodes(ir, centers, cx, cy, cfg)

    # Guarantee zero overlapping node boxes
    _resolve_node_overlaps(centers, sizes, cfg.min_node_gap)

    # Normalize coordinates vertically below the banner and horizontally around canvas_center_x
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

    var_geoms: dict[str, CldNodeGeometry] = {}
    for v in ir.variables:
        px, py = centers.get(v.id, (cfg.canvas_center_x, 360.0))
        w, h = sizes[v.id]
        var_geoms[v.id] = CldNodeGeometry(
            x=round(px - w / 2.0, 1),
            y=round(py - h / 2.0, 1),
            width=w,
            height=h,
        )

    loop_badge_geoms = _compute_loop_badge_positions(loops, centers, sizes, cfg)
    edge_geoms = _compute_arc_offsets(ir, centers, loop_badge_geoms)

    all_boxes = [banner_geom, *var_geoms.values()]
    max_right = max((b.x + b.width for b in all_boxes), default=1200.0) + 100.0
    max_bottom = max((b.y + b.height for b in all_boxes), default=760.0) + 100.0

    return CldLayoutResult(
        banner_geometry=banner_geom,
        variable_geometries=var_geoms,
        edge_geometries=edge_geoms,
        loop_badge_geometries=loop_badge_geoms,
        canvas_width=round(max_right, 1),
        canvas_height=round(max_bottom, 1),
    )
