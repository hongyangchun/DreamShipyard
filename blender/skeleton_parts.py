"""
Pure-Python parametric POB structural skeleton & building jig 2D geometry engine.

Generates exact closed 2D millimeter part contours (outer_loop, inner_loops,
engrave_lines, engrave_labels, assembly transforms, and engineering audit metadata)
strictly from `shared/ship_spec.json` and `blender/hull_lines.py`.

This module MUST NOT import `bpy` or `bmesh`.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from hull_lines import HullLines
from ship_spec import clamp, deck_z_at_mm, lerp, load_ship_spec, mast_center_x_mm

Point2D = tuple[float, float]


@dataclass(frozen=True)
class EngraveLabel:
    """Engraved text annotation in part-local 2D millimeters."""

    text: str
    x_mm: float
    y_mm: float
    height_mm: float = 4.2
    angle_deg: float = 0.0


@dataclass(frozen=True)
class Part2D:
    """Complete laser-cuttable / CNC-extrudable 2D part definition (all units mm)."""

    part_id: str
    category: str
    thickness_mm: float
    material: str
    outer_loop: list[Point2D]
    inner_loops: list[list[Point2D]] = field(default_factory=list)
    engrave_lines: list[list[Point2D]] = field(default_factory=list)
    engrave_labels: list[EngraveLabel] = field(default_factory=list)
    assembly_plane: str = "XZ"
    assembly_offset_mm: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


def polygon_signed_area(pts: list[Point2D]) -> float:
    """Return signed shoelace area of a closed polygon (>0 for CCW)."""
    n = len(pts)
    if n < 3:
        return 0.0
    total = 0.0
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        total += x0 * y1 - x1 * y0
    return 0.5 * total


def clean_polygon(pts: list[Point2D], eps: float = 1e-4) -> list[Point2D]:
    """Remove consecutive duplicate or near-zero-length vertices from a closed loop."""
    out: list[Point2D] = []
    for p in pts:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > eps:
            out.append((round(float(p[0]), 4), round(float(p[1]), 4)))
    while len(out) > 2 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= eps:
        out.pop()
    return out


def ensure_ccw(pts: list[Point2D]) -> list[Point2D]:
    """Return cleaned polygon strictly in counter-clockwise winding order."""
    cleaned = clean_polygon(pts)
    if polygon_signed_area(cleaned) < 0.0:
        cleaned.reverse()
    return cleaned


def rect_loop(x0: float, y0: float, x1: float, y1: float) -> list[Point2D]:
    """Return a CCW axis-aligned rectangle polygon."""
    lo_x, hi_x = (x0, x1) if x0 <= x1 else (x1, x0)
    lo_y, hi_y = (y0, y1) if y0 <= y1 else (y1, y0)
    return ensure_ccw([(lo_x, lo_y), (hi_x, lo_y), (hi_x, hi_y), (lo_x, hi_y)])


def circle_loop(cx: float, cy: float, radius: float, segments: int = 24) -> list[Point2D]:
    """Return a CCW polygonal circle approximation centered at `(cx, cy)`."""
    pts = [
        (
            cx + radius * math.cos(2.0 * math.pi * i / segments),
            cy + radius * math.sin(2.0 * math.pi * i / segments),
        )
        for i in range(segments)
    ]
    return ensure_ccw(pts)


def ellipse_loop(cx: float, cy: float, rx: float, ry: float, segments: int = 28) -> list[Point2D]:
    """Return a CCW polygonal ellipse approximation centered at `(cx, cy)`."""
    pts = [
        (
            cx + rx * math.cos(2.0 * math.pi * i / segments),
            cy + ry * math.sin(2.0 * math.pi * i / segments),
        )
        for i in range(segments)
    ]
    return ensure_ccw(pts)


def offset_polygon(pts: list[Point2D], delta_mm: float) -> list[Point2D]:
    """Offset a CCW closed polygon uniformly along edge normals.

    Positive `delta_mm` expands outward (material expansion for outer contours);
    negative `delta_mm` shrinks inward (kerf compensation for internal cutouts).
    """
    poly = ensure_ccw(pts)
    if abs(delta_mm) < 1e-9 or len(poly) < 3:
        return poly

    n = len(poly)
    edges: list[tuple[Point2D, Point2D, Point2D]] = []
    for i in range(n):
        p0 = poly[i]
        p1 = poly[(i + 1) % n]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        length = math.hypot(dx, dy)
        if length < 1e-9:
            continue
        # Outward unit normal for CCW polygon: (dy, -dx) / L
        nx, ny = dy / length, -dx / length
        q0 = (p0[0] + delta_mm * nx, p0[1] + delta_mm * ny)
        q1 = (p1[0] + delta_mm * nx, p1[1] + delta_mm * ny)
        edges.append((q0, q1, (nx, ny)))

    m = len(edges)
    out: list[Point2D] = []
    max_miter = 3.5 * abs(delta_mm)
    for i in range(m):
        a0, a1, na = edges[(i - 1) % m]
        b0, b1, nb = edges[i]
        dax, day = a1[0] - a0[0], a1[1] - a0[1]
        dbx, dby = b1[0] - b0[0], b1[1] - b0[1]
        denom = dax * dby - day * dbx
        if abs(denom) < 1e-9:
            out.append((0.5 * (a1[0] + b0[0]), 0.5 * (a1[1] + b0[1])))
            continue
        t = ((b0[0] - a0[0]) * dby - (b0[1] - a0[1]) * dbx) / denom
        ix = a0[0] + t * dax
        iy = a0[1] + t * day
        orig = poly[i] if i < len(poly) else a1
        if math.hypot(ix - orig[0], iy - orig[1]) > max_miter:
            # Bevel extreme acute miters safely
            out.append(a1)
            out.append(b0)
        else:
            out.append((ix, iy))
    return ensure_ccw(out)


def bbox_of_points(pts: list[Point2D]) -> tuple[float, float, float, float]:
    """Return `(xmin, ymin, xmax, ymax)` bounding box of 2D points."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def point_to_segment_dist(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    """Return exact Euclidean distance from `(px, py)` to segment `(a, b)`."""
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = clamp(((px - ax) * dx + (py - ay) * dy) / len_sq, 0.0, 1.0)
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def point_to_polyline_dist(px: float, py: float, poly: list[Point2D], closed: bool = False) -> float:
    """Return minimum Euclidean distance from `(px, py)` to a polyline or closed polygon."""
    n = len(poly)
    if n == 0:
        return 1e9
    if n == 1:
        return math.hypot(px - poly[0][0], py - poly[0][1])
    best = 1e9
    limit = n if closed else n - 1
    for i in range(limit):
        a = poly[i]
        b = poly[(i + 1) % n]
        d = point_to_segment_dist(px, py, a[0], a[1], b[0], b[1])
        if d < best:
            best = d
    return best


def primary_deck_for_x(decks_by_id: dict[str, dict[str, Any]], x_mm: float) -> dict[str, Any]:
    """Return the primary structural upper deck spanning longitudinal coordinate `x_mm`."""
    if x_mm >= float(decks_by_id["DK-03_forecastle"]["xStartMm"]):
        return decks_by_id["DK-03_forecastle"]
    if x_mm <= float(decks_by_id["DK-05_poop_deck"]["xEndMm"]):
        return decks_by_id["DK-05_poop_deck"]
    if x_mm <= float(decks_by_id["DK-04_quarterdeck"]["xEndMm"]):
        return decks_by_id["DK-04_quarterdeck"]
    return decks_by_id["DK-02_weather_deck"]


def _inward_offset_hull_half_profile(
    hull: HullLines,
    x_mm: float,
    deduction_mm: float,
    slot_half_w: float,
    num_samples: int = 44,
) -> list[Point2D]:
    """Compute exact uniform inward-normal offset of starboard hull profile by `deduction_mm`.

    Includes the fair garboard run from centerline keel up into the rabbet so the
    trimmed landing at `y = slot_half_w` maintains uniform `deduction_mm` clearance
    across all 17 stations.
    """
    p = hull.params_at_x(x_mm)
    outer: list[Point2D] = []
    # Include fair garboard segment from centerline keel to rabbet (matching section_profile)
    z_cl = p.z_keel_mm if p.z_keel_mm < p.z_rabbet_mm - 0.5 else max(0.0, p.z_rabbet_mm - 2.0)
    y_rab = hull.half_breadth_from_params(p, p.z_rabbet_mm)
    for k in range(3):
        frac = k / 3.0
        outer.append((lerp(0.0, y_rab, frac), lerp(z_cl, p.z_rabbet_mm, frac)))
    for i in range(num_samples):
        t = i / max(1, num_samples - 1)
        s = 0.5 * (1.0 - math.cos(math.pi * t))
        z = lerp(p.z_rabbet_mm, p.z_sheer_mm, s)
        y = hull.half_breadth_from_params(p, z)
        outer.append((y, z))

    raw_in: list[Point2D] = []
    for i in range(len(outer)):
        i0 = max(0, i - 1)
        i1 = min(len(outer) - 1, i + 1)
        dy = outer[i1][0] - outer[i0][0]
        dz = outer[i1][1] - outer[i0][1]
        norm = math.hypot(dy, dz)
        if norm < 1e-9:
            ny, nz = -1.0, 0.0
        else:
            ny, nz = -dz / norm, dy / norm
        raw_in.append((outer[i][0] + deduction_mm * ny, outer[i][1] + deduction_mm * nz))

    # Trim / intersect cleanly with vertical keel-slot face y = slot_half_w at bottom
    trimmed: list[Point2D] = []
    for idx in range(len(raw_in) - 1):
        y0, z0 = raw_in[idx]
        y1, z1 = raw_in[idx + 1]
        if y0 < slot_half_w <= y1:
            frac = (slot_half_w - y0) / max(1e-9, y1 - y0)
            trimmed.append((slot_half_w, lerp(z0, z1, frac)))
            trimmed.append((y1, z1))
        elif trimmed and y1 >= slot_half_w:
            trimmed.append((y1, z1))
    if not trimmed:
        trimmed = [(slot_half_w, p.z_rabbet_mm + deduction_mm), (max(slot_half_w + 4.0, p.half_beam_mm - deduction_mm), p.z_max_beam_mm)]

    # Ensure strictly non-decreasing Z along the half-profile (no kinks or foldbacks)
    monotone: list[Point2D] = [trimmed[0]]
    for pt in trimmed[1:]:
        if pt[1] >= monotone[-1][1] + 0.05 and pt[0] >= slot_half_w - 1e-4:
            monotone.append(pt)
    return monotone


def _interp_y_at_z(curve: list[Point2D], z_target: float) -> float:
    """Interpolate half-breadth `y` along a Z-monotone `(y, z)` curve."""
    if z_target <= curve[0][1]:
        return curve[0][0]
    if z_target >= curve[-1][1]:
        return curve[-1][0]
    for i in range(len(curve) - 1):
        y0, z0 = curve[i]
        y1, z1 = curve[i + 1]
        if z0 <= z_target <= z1:
            t = (z_target - z0) / max(1e-9, z1 - z0)
            return lerp(y0, y1, t)
    return curve[-1][0]


def compute_station_schedule(spec: dict[str, Any], hull: HullLines) -> list[dict[str, Any]]:
    """Compute exact shared geometric schedule across all 17 bulkhead stations."""
    fab = spec["sprint1Fabrication"]
    tol = fab["tolerancesMm"]
    birch_t = float(fab["sheets"]["birch5mm"]["thicknessMm"])
    slot_w = birch_t + float(tol["slotFitClearanceMm"])
    slot_half_w = 0.5 * slot_w
    plank_ded = float(tol["plankingDeductionMm"])
    deck_ded = float(tol["deckTotalDeductionMm"])
    str_cfg = fab["stringersMm"]
    y_str_up = float(str_cfg["upperYOffsetMm"])
    decks_by_id = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}

    schedule: list[dict[str, Any]] = []
    for idx, st in enumerate(spec["hullLines"]["stations"]):
        sid = str(st["id"])
        x_mm = float(st["xMm"])
        p = hull.params_at_x(x_mm)
        dk = primary_deck_for_x(decks_by_id, x_mm)
        z_dk_center_bot = deck_z_at_mm(dk, x_mm, 0.0, p.half_beam_mm) - deck_ded
        # Account for 5mm plate half-thickness under sloped forecastle/poop sheer so square edges never clip sub-deck
        z_dk_fore = deck_z_at_mm(dk, x_mm + 2.5, 0.0, p.half_beam_mm) - deck_ded
        z_dk_aft = deck_z_at_mm(dk, x_mm - 2.5, 0.0, p.half_beam_mm) - deck_ded
        sheer_drop = max(0.0, z_dk_center_bot - min(z_dk_fore, z_dk_aft))
        z_dk_center_bot -= sheer_drop
        z_dk_str_bot = deck_z_at_mm(dk, x_mm, y_str_up, p.half_beam_mm) - deck_ded - sheer_drop
        inner_prof = _inward_offset_hull_half_profile(hull, x_mm, plank_ded, slot_half_w, num_samples=44)
        z_bh_bot = inner_prof[0][1]
        z_split = round(z_bh_bot + 0.48 * (z_dk_center_bot - z_bh_bot), 2)
        schedule.append(
            {
                "index": idx,
                "id": sid,
                "x_mm": x_mm,
                "params": p,
                "deck": dk,
                "deck_id": dk["id"],
                "sheer_drop_mm": round(sheer_drop, 4),
                "z_keel_mm": p.z_keel_mm,
                "z_rabbet_mm": p.z_rabbet_mm,
                "z_bh_bot_mm": round(z_bh_bot, 3),
                "z_dk_center_bot_mm": round(z_dk_center_bot, 3),
                "z_dk_str_bot_mm": round(z_dk_str_bot, 3),
                "z_split_mm": z_split,
                "slot_w_mm": slot_w,
                "inner_profile": inner_prof,
            }
        )
    return schedule


def _keel_spine_top_z(x_mm: float, decks_by_id: dict[str, dict[str, Any]], hull: HullLines, deck_ded: float) -> float:
    """Evaluate false keel spine top Z (flush with underside of primary sub-deck)."""
    p = hull.params_at_x(x_mm)
    dk = primary_deck_for_x(decks_by_id, x_mm)
    return deck_z_at_mm(dk, x_mm, 0.0, p.half_beam_mm) - deck_ded


def _build_scarf_seam_points(fab: dict[str, Any], z_bot: float, z_top: float, is_female: bool) -> list[Point2D]:
    """Build interlocking T-key scarf joint boundary points from `z_bot` up to `z_top`."""
    sc = fab["backboneScarfMm"]
    clr = 0.5 * float(fab["tolerancesMm"]["slotFitClearanceMm"]) if is_female else 0.0
    xs = float(sc["splitXMm"])
    zc = float(sc["keyCenterZMm"])
    hn = 0.5 * float(sc["keyNeckHeightMm"]) + clr
    hh = 0.5 * float(sc["keyHeadHeightMm"]) + clr
    dn = float(sc["keyNeckDepthMm"])
    dh = float(sc["keyHeadDepthMm"]) + (2.0 * clr if is_female else 0.0)
    # T-key projects aft (-X) from K-01A into female pocket of K-01B
    x_neck_end = xs - dn + (clr if is_female else 0.0)
    x_head_end = xs - dn - dh
    return [
        (xs, z_bot),
        (xs, zc - hn),
        (x_neck_end, zc - hn),
        (x_neck_end, zc - hh),
        (x_head_end, zc - hh),
        (x_head_end, zc + hh),
        (x_neck_end, zc + hh),
        (x_neck_end, zc + hn),
        (xs, zc + hn),
        (xs, z_top),
    ]


def _build_mast_mortise_loop(mast: dict[str, Any], hull: HullLines) -> tuple[list[Point2D], dict[str, Any]]:
    """Create a raked rectangular mast-step mortise cutout inside the false keel spine."""
    step_x = float(mast["stepXMm"])
    z_rab = hull.params_at_x(step_x).z_rabbet_mm
    z0 = max(float(mast["stepZMm"]), z_rab + 4.0)
    height = 20.0
    z1 = z0 + height
    base_dia = float(mast["sections"][0]["baseDiaMm"])
    mortise_w = round(clamp(base_dia * 0.68, 9.0, 12.0), 2)
    half_w = 0.5 * mortise_w
    x0 = mast_center_x_mm(mast, z0)
    x1 = mast_center_x_mm(mast, z1)
    loop = ensure_ccw(
        [
            (x0 - half_w, z0),
            (x0 + half_w, z0),
            (x1 + half_w, z1),
            (x1 - half_w, z1),
        ]
    )
    meta = {
        "mastId": mast["id"],
        "stepXMm": round(x0, 2),
        "zMinMm": round(z0, 2),
        "zMaxMm": round(z1, 2),
        "widthMm": mortise_w,
        "rakeDeg": float(mast["rakeDeg"]),
    }
    return loop, meta


def _build_top_spine_profile(
    x_start: float,
    x_end: float,
    stations_sub: list[dict[str, Any]],
    decks_by_id: dict[str, dict[str, Any]],
    hull: HullLines,
    deck_ded: float,
    half_sw: float,
) -> list[Point2D]:
    """Build top spine edge in ascending X with exact deck breaks and bulkhead half-lap slots."""
    lo_x, hi_x = min(x_start, x_end), max(x_start, x_end)
    ordered = sorted(stations_sub, key=lambda s: s["x_mm"])
    pts: list[Point2D] = [(lo_x, _keel_spine_top_z(lo_x, decks_by_id, hull, deck_ded))]
    breaks = [
        float(decks_by_id["DK-05_poop_deck"]["xEndMm"]),
        float(decks_by_id["DK-04_quarterdeck"]["xEndMm"]),
        float(decks_by_id["DK-03_forecastle"]["xStartMm"]),
    ]
    events: list[tuple[float, str, Any]] = [(s["x_mm"], "station", s) for s in ordered]
    for bx in breaks:
        if lo_x + 4.0 < bx < hi_x - 4.0:
            events.append((bx, "break", bx))
    events.sort(key=lambda e: e[0])

    def _append_curved_span(x_a: float, x_b: float) -> None:
        if x_b - x_a > 12.0:
            n_sub = max(2, int((x_b - x_a) / 10.0))
            for k in range(1, n_sub):
                xk = lerp(x_a, x_b, k / n_sub)
                pts.append((xk, _keel_spine_top_z(xk, decks_by_id, hull, deck_ded)))

    for ev_x, kind, payload in events:
        if kind == "break":
            _append_curved_span(pts[-1][0], ev_x - 0.5)
            pts.append((ev_x - 0.5, _keel_spine_top_z(ev_x - 0.5, decks_by_id, hull, deck_ded)))
            pts.append((ev_x + 0.5, _keel_spine_top_z(ev_x + 0.5, decks_by_id, hull, deck_ded)))
        else:
            xc = payload["x_mm"]
            z_top = payload["z_dk_center_bot_mm"]
            z_sp = payload["z_split_mm"]
            _append_curved_span(pts[-1][0], xc - half_sw)
            pts.extend([(xc - half_sw, z_top), (xc - half_sw, z_sp), (xc + half_sw, z_sp), (xc + half_sw, z_top)])
    _append_curved_span(pts[-1][0], hi_x)
    pts.append((hi_x, _keel_spine_top_z(hi_x, decks_by_id, hull, deck_ded)))
    return pts


def _collect_spine_inner_features(
    spec: dict[str, Any],
    hull: HullLines,
    decks_by_id: dict[str, dict[str, Any]],
    deck_ded: float,
    x_split: float,
    is_fore: bool,
) -> tuple[list[list[Point2D]], list[dict[str, Any]], list[list[Point2D]]]:
    """Collect raked mast mortises, scarf pin holes, mast axis rays, and rabbet curve for a spine half."""
    sc = spec["sprint1Fabrication"]["backboneScarfMm"]
    inners: list[list[Point2D]] = []
    mast_meta: list[dict[str, Any]] = []
    engraves: list[list[Point2D]] = []

    for mast in spec["mastsAndSpars"]["masts"]:
        mx = float(mast["stepXMm"])
        if (is_fore and mx > x_split) or (not is_fore and mx < x_split):
            mloop, mmeta = _build_mast_mortise_loop(mast, hull)
            inners.append(mloop)
            mast_meta.append(mmeta)
            z_top_m = _keel_spine_top_z(mx, decks_by_id, hull, deck_ded) - 4.0
            engraves.append(
                [
                    (mast_center_x_mm(mast, mmeta["zMinMm"]), mmeta["zMinMm"]),
                    (mast_center_x_mm(mast, z_top_m), z_top_m),
                ]
            )

    pin_r = 0.5 * float(sc["pinHoleDiaMm"])
    for px, pz in sc["pinHoleCoordsXZ"]:
        if (is_fore and float(px) > x_split) or (not is_fore and float(px) < x_split):
            inners.append(circle_loop(float(px), float(pz), pin_r, segments=20))

    x_a, x_b = (x_split, 358.0) if is_fore else (-372.0, x_split)
    engraves.append([(lerp(x_a, x_b, i / 36.0), hull.params_at_x(lerp(x_a, x_b, i / 36.0)).z_rabbet_mm) for i in range(37)])
    return inners, mast_meta, engraves


def _build_backbone_spine_parts(
    spec: dict[str, Any],
    hull: HullLines,
    schedule: list[dict[str, Any]],
) -> list[Part2D]:
    """Generate K-01A (Fore False Keel), K-01B (Aft False Keel), and K-01D-L/R scarf doublers."""
    fab = spec["sprint1Fabrication"]
    birch_t = float(fab["sheets"]["birch5mm"]["thicknessMm"])
    mat_birch = str(fab["sheets"]["birch5mm"]["material"])
    tol = fab["tolerancesMm"]
    slot_w = birch_t + float(tol["slotFitClearanceMm"])
    half_sw = 0.5 * slot_w
    deck_ded = float(tol["deckTotalDeductionMm"])
    sc = fab["backboneScarfMm"]
    x_split = float(sc["splitXMm"])
    decks_by_id = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    z_top_split = _keel_spine_top_z(x_split, decks_by_id, hull, deck_ded)

    fore_tabs, aft_tabs = [52.0, 185.0], [-256.0, -124.0]
    tab_half_w, tab_drop = 8.0, 7.0

    # --- K-01A: Fore False Keel ---
    fore_stations = [s for s in schedule if s["x_mm"] > x_split]
    k01a_bot: list[Point2D] = []
    for tx in fore_tabs:
        k01a_bot.extend([(tx - tab_half_w, 14.0), (tx - tab_half_w, 14.0 - tab_drop), (tx + tab_half_w, 14.0 - tab_drop), (tx + tab_half_w, 14.0)])
    k01a_bot.extend(
        [
            (260.0, 14.0),
            (290.0, 22.0),
            (318.0, 42.0),
            (342.0, 68.0),
            (360.0, 108.0),
            (366.0, 168.0),
            (366.0, 206.0),
            (344.0, _keel_spine_top_z(344.0, decks_by_id, hull, deck_ded)),
        ]
    )
    k01a_top = _build_top_spine_profile(x_split, 344.0, fore_stations, decks_by_id, hull, deck_ded, half_sw)
    scarf_a = _build_scarf_seam_points(fab, 14.0, z_top_split, is_female=False)
    k01a_in, k01a_mm, k01a_en = _collect_spine_inner_features(spec, hull, decks_by_id, deck_ded, x_split, is_fore=True)
    k01a_labels = [EngraveLabel("K-01A FORE FALSE KEEL (5mm BIRCH)", 125.0, 42.0, 5.0), EngraveLabel("FWD ->", 295.0, 118.0, 4.5)]
    k01a_labels.extend(EngraveLabel(s["id"], s["x_mm"], s["z_split_mm"] - 9.0, 3.2) for s in fore_stations)
    part_k01a = Part2D(
        part_id="K-01A",
        category="backbone",
        thickness_mm=birch_t,
        material=mat_birch,
        outer_loop=ensure_ccw(list(reversed(scarf_a)) + k01a_bot + list(reversed(k01a_top))),
        inner_loops=k01a_in,
        engrave_lines=k01a_en,
        engrave_labels=k01a_labels,
        assembly_plane="XZ",
        assembly_offset_mm=0.0,
        metadata={
            "slots": [{"stationId": s["id"], "xMm": s["x_mm"], "widthMm": slot_w, "zTopMm": s["z_dk_center_bot_mm"], "zBottomMm": s["z_split_mm"], "zKeelMm": s["z_keel_mm"]} for s in fore_stations],
            "mastMortises": k01a_mm,
            "registrationTabsX": fore_tabs,
            "scarfSplitXMm": x_split,
        },
    )

    # --- K-01B: Aft False Keel ---
    aft_stations = [s for s in schedule if s["x_mm"] < x_split]
    k01b_bot: list[Point2D] = [(-372.0, 14.0)]
    for tx in aft_tabs:
        k01b_bot.extend([(tx - tab_half_w, 14.0), (tx - tab_half_w, 14.0 - tab_drop), (tx + tab_half_w, 14.0 - tab_drop), (tx + tab_half_w, 14.0)])
    scarf_b = _build_scarf_seam_points(fab, 14.0, z_top_split, is_female=True)
    k01b_top = _build_top_spine_profile(-372.0, x_split, aft_stations, decks_by_id, hull, deck_ded, half_sw)
    k01b_in, k01b_mm, k01b_en = _collect_spine_inner_features(spec, hull, decks_by_id, deck_ded, x_split, is_fore=False)
    k01b_labels = [EngraveLabel("K-01B AFT FALSE KEEL (5mm BIRCH)", -125.0, 44.0, 4.8), EngraveLabel("FWD ->", -90.0, 128.0, 4.5)]
    k01b_labels.extend(EngraveLabel(s["id"], s["x_mm"], s["z_split_mm"] - 9.0, 3.2) for s in aft_stations)
    part_k01b = Part2D(
        part_id="K-01B",
        category="backbone",
        thickness_mm=birch_t,
        material=mat_birch,
        outer_loop=ensure_ccw(k01b_bot + scarf_b + list(reversed(k01b_top))),
        inner_loops=k01b_in,
        engrave_lines=k01b_en,
        engrave_labels=k01b_labels,
        assembly_plane="XZ",
        assembly_offset_mm=0.0,
        metadata={
            "slots": [{"stationId": s["id"], "xMm": s["x_mm"], "widthMm": slot_w, "zTopMm": s["z_dk_center_bot_mm"], "zBottomMm": s["z_split_mm"], "zKeelMm": s["z_keel_mm"]} for s in aft_stations],
            "mastMortises": k01b_mm,
            "registrationTabsX": aft_tabs,
            "scarfSplitXMm": x_split,
        },
    )

    # --- K-01D-L & K-01D-R: Scarf Doubler Plates ---
    pin_r = 0.5 * float(sc["pinHoleDiaMm"])
    d_outer = rect_loop(float(sc["doublerXMinMm"]), float(sc["doublerZMinMm"]), float(sc["doublerXMaxMm"]), float(sc["doublerZMaxMm"]))
    d_inners = [circle_loop(float(px), float(pz), pin_r, segments=20) for px, pz in sc["pinHoleCoordsXZ"]]
    d_thick = float(sc["doublerThicknessMm"])
    doublers = [
        Part2D(
            part_id=side_id,
            category="backbone",
            thickness_mm=d_thick,
            material=mat_birch,
            outer_loop=d_outer,
            inner_loops=d_inners,
            engrave_lines=[[(x_split, float(sc["doublerZMinMm"]) + 4.0), (x_split, float(sc["doublerZMaxMm"]) - 4.0)]],
            engrave_labels=[EngraveLabel(side_id, x_split + 6.5, 75.0, 3.8, angle_deg=90.0)],
            assembly_plane="XZ",
            assembly_offset_mm=y_off,
            metadata={"pinHoleCoordsXZ": sc["pinHoleCoordsXZ"], "pinHoleDiaMm": float(sc["pinHoleDiaMm"])},
        )
        for side_id, y_off in (("K-01D-L", 0.5 * (birch_t + d_thick)), ("K-01D-R", -0.5 * (birch_t + d_thick)))
    ]
    return [part_k01a, part_k01b, *doublers]


def _build_external_keel_parts(spec: dict[str, Any], hull: HullLines) -> list[Part2D]:
    """Generate K-02A (Sternpost + Aft Keel), K-02B (Fore Keel), K-02C (Curved Stem + Knee)."""
    fab = spec["sprint1Fabrication"]
    birch_t = float(fab["sheets"]["birch5mm"]["thicknessMm"])
    mat_birch = str(fab["sheets"]["birch5mm"]["material"])
    clr = float(fab["tolerancesMm"]["slotFitClearanceMm"])
    half_nw = 8.0 + 0.5 * clr
    notch_d = 7.0 + 0.5 * clr
    x_aft = float(spec["principalDimensionsMm"]["xSternpostAft"])
    z_tr_base = float(spec["sternCastle"]["transomBaseZMm"])

    # K-02A: Sternpost (-380..-372) + Aft External Keel (-380..-52) with stepped scarf at -60
    k02a_pts: list[Point2D] = [
        (x_aft, 0.0),
        (-60.0, 0.0),
        (-60.0, 7.0),
        (-52.0, 7.0),
        (-52.0, 14.0),
        (-124.0 + half_nw, 14.0),
        (-124.0 + half_nw, 14.0 - notch_d),
        (-124.0 - half_nw, 14.0 - notch_d),
        (-124.0 - half_nw, 14.0),
        (-256.0 + half_nw, 14.0),
        (-256.0 + half_nw, 14.0 - notch_d),
        (-256.0 - half_nw, 14.0 - notch_d),
        (-256.0 - half_nw, 14.0),
        (-372.0, 14.0),
        (-372.0, z_tr_base + 4.0),
        (x_aft, z_tr_base + 4.0),
    ]
    k02a = Part2D(
        part_id="K-02A",
        category="keel_external",
        thickness_mm=birch_t,
        material=mat_birch,
        outer_loop=ensure_ccw(k02a_pts),
        engrave_lines=[[(-372.0, 14.0), (-380.0, 14.0)]],
        engrave_labels=[EngraveLabel("K-02A AFT KEEL & STERNPOST", -210.0, 5.5, 3.6)],
        assembly_plane="XZ",
        assembly_offset_mm=0.0,
        metadata={"registrationNotchesX": [-256.0, -124.0]},
    )

    # K-02B: Fore External Keel (-60..+264) with stepped scarf joints at both ends & 2 registration notches
    k02b_pts: list[Point2D] = [
        (-59.9, 0.0),
        (256.0, 0.0),
        (256.0, 7.0),
        (264.0, 7.0),
        (264.0, 14.0),
        (185.0 + half_nw, 14.0),
        (185.0 + half_nw, 14.0 - notch_d),
        (185.0 - half_nw, 14.0 - notch_d),
        (185.0 - half_nw, 14.0),
        (52.0 + half_nw, 14.0),
        (52.0 + half_nw, 14.0 - notch_d),
        (52.0 - half_nw, 14.0 - notch_d),
        (52.0 - half_nw, 14.0),
        (-51.9, 14.0),
        (-51.9, 6.9),
        (-59.9, 6.9),
    ]
    k02b = Part2D(
        part_id="K-02B",
        category="keel_external",
        thickness_mm=birch_t,
        material=mat_birch,
        outer_loop=ensure_ccw(k02b_pts),
        engrave_labels=[EngraveLabel("K-02B FORE KEEL", 115.0, 5.5, 3.6)],
        assembly_plane="XZ",
        assembly_offset_mm=0.0,
        metadata={"registrationNotchesX": [52.0, 185.0]},
    )

    # K-02C: Curved Stempost, Forefoot & Knee of the Head directly from HullLines
    ext_poly = hull.external_keel_stem_polyline_xz()
    bow_outer = [pt for pt in ext_poly if pt[0] >= 260.0]
    knee = hull.knee_of_head_profile_xz()
    # Combine forefoot -> stem cutwater -> beakhead knee -> stemhead -> inner rabbet seat along K-01A
    k02c_pts: list[Point2D] = [(256.1, 0.0), (264.0, 0.0)]
    for bx, bz in bow_outer:
        if bx > 264.0 and bz < 138.0:
            k02c_pts.append((bx, bz))
    # Sweeping cutwater knee nose
    k02c_pts.extend(
        [
            (380.0, 138.0),
            (404.0, 172.0),
            (424.0, 206.0),
            (414.0, 218.0),
            (394.0, 198.0),
            (380.0, 222.0),
            (366.0, 222.0),
            (366.0, 168.0),
            (360.0, 108.0),
            (342.0, 68.0),
            (318.0, 42.0),
            (290.0, 22.0),
            (264.1, 14.0),
            (264.1, 6.9),
            (256.1, 6.9),
        ]
    )
    k02c = Part2D(
        part_id="K-02C",
        category="keel_external",
        thickness_mm=birch_t,
        material=mat_birch,
        outer_loop=ensure_ccw(k02c_pts),
        engrave_lines=[[(knee[0][0], knee[0][1]), (knee[1][0], knee[1][1])]],
        engrave_labels=[EngraveLabel("K-02C STEM & KNEE", 358.0, 130.0, 4.0, angle_deg=60.0)],
        assembly_plane="XZ",
        assembly_offset_mm=0.0,
        metadata={"matchesHullLinesStem": True},
    )
    return [k02a, k02b, k02c]


def _build_bulkhead_parts(
    spec: dict[str, Any],
    hull: HullLines,
    schedule: list[dict[str, Any]],
) -> list[Part2D]:
    """Generate all 17 interlocking bulkheads BH-01..BH-17 with bevel lines & lightening cutouts."""
    fab = spec["sprint1Fabrication"]
    birch_t = float(fab["sheets"]["birch5mm"]["thicknessMm"])
    mat_birch = str(fab["sheets"]["birch5mm"]["material"])
    tol = fab["tolerancesMm"]
    slot_w = birch_t + float(tol["slotFitClearanceMm"])
    half_sw = 0.5 * slot_w
    deck_ded = float(tol["deckTotalDeductionMm"])
    plank_ded = float(tol["plankingDeductionMm"])
    wl_z = float(spec["principalDimensionsMm"]["draft"])

    str_cfg = fab["stringersMm"]
    y_str_up = float(str_cfg["upperYOffsetMm"])
    z_str_up_c = float(str_cfg["upperZCenterMm"])
    h_str_up = float(str_cfg["upperHeightMm"]) + float(tol["slotFitClearanceMm"])
    y_str_lo = float(str_cfg["lowerYOffsetMm"])
    z_str_lo_c = float(str_cfg["lowerZCenterMm"])
    h_str_lo = float(str_cfg["lowerHeightMm"]) + float(tol["slotFitClearanceMm"])
    up_ids = {f"BH-{i:02d}" for i in range(2, 17)}
    lo_ids = {f"BH-{i:02d}" for i in range(3, 15)}

    bh_cfg = fab["bulkheadDetailMm"]
    horn_w = float(bh_cfg["bulwarkHornWidthMm"])
    min_rim = float(bh_cfg["minLighteningRimMm"])
    y_light_in = float(bh_cfg["lighteningInnerYMm"])

    parts: list[Part2D] = []
    for st in schedule:
        sid = st["id"]
        x_mm = st["x_mm"]
        p = st["params"]
        dk = st["deck"]
        inner_prof: list[Point2D] = st["inner_profile"]
        z_split = st["z_split_mm"]
        z_dk_c = st["z_dk_center_bot_mm"]
        has_up_str = sid in up_ids
        has_lo_str = sid in lo_ids

        # Trim outer profile top at z_sheer - plank_ded so bulwark tips stay strictly inside hull
        z_horn_top = min(inner_prof[-1][1], p.z_sheer_mm - plank_ded)
        stbd_curve = [pt for pt in inner_prof if pt[1] < z_horn_top - 0.1]
        y_top_tip = _interp_y_at_z(inner_prof, z_horn_top)
        stbd_curve.append((y_top_tip, z_horn_top))

        # Bulwark horn inner face descends cleanly to smooth unbroken cambered deck saddle
        sheer_drop = float(st["sheer_drop_mm"])
        y_horn_in = max(half_sw + 8.0, y_top_tip - horn_w)
        z_saddle_edge = deck_z_at_mm(dk, x_mm, y_horn_in, p.half_beam_mm) - deck_ded - sheer_drop
        saddle_pos: list[Point2D] = [(y_horn_in, z_horn_top), (y_horn_in, z_saddle_edge)]
        for k in range(1, 9):
            yk = lerp(y_horn_in, 0.0, k / 8.0)
            zk = deck_z_at_mm(dk, x_mm, yk, p.half_beam_mm) - deck_ded - sheer_drop
            saddle_pos.append((yk, zk))

        # Mirror symmetrically across Y=0 for complete CCW outer contour
        port_curve = [(-y, z) for y, z in reversed(stbd_curve)]
        saddle_neg = [(-y, z) for y, z in reversed(saddle_pos[:-1])]
        center_slot = [(-half_sw, stbd_curve[0][1]), (-half_sw, z_split), (half_sw, z_split), (half_sw, stbd_curve[0][1])]
        outer_pts = ensure_ccw(stbd_curve + saddle_pos + saddle_neg + port_curve + center_slot)

        # Inner cutouts: upper hull-clamp stringer mortises, lower bilge stringer mortises, and lightening cutouts
        inner_loops: list[list[Point2D]] = []
        up_slot_meta: list[dict[str, float]] = []
        if has_up_str:
            z_up_0 = z_str_up_c - 0.5 * h_str_up
            z_up_1 = z_str_up_c + 0.5 * h_str_up
            for sgn in (1.0, -1.0):
                yc = sgn * y_str_up
                inner_loops.append(rect_loop(yc - half_sw, z_up_0, yc + half_sw, z_up_1))
                up_slot_meta.append({"yCenterMm": yc, "widthMm": slot_w, "heightMm": h_str_up, "zMinMm": round(z_up_0, 3), "zMaxMm": round(z_up_1, 3)})

        lo_slot_meta: list[dict[str, float]] = []
        if has_lo_str:
            z_lo_0 = z_str_lo_c - 0.5 * h_str_lo
            z_lo_1 = z_str_lo_c + 0.5 * h_str_lo
            for sgn in (1.0, -1.0):
                yc = sgn * y_str_lo
                inner_loops.append(rect_loop(yc - half_sw, z_lo_0, yc + half_sw, z_lo_1))
                lo_slot_meta.append({"yCenterMm": yc, "widthMm": slot_w, "heightMm": h_str_lo, "zMinMm": round(z_lo_0, 3), "zMaxMm": round(z_lo_1, 3)})

        # Safe symmetric lightening cutouts outboard of lower stringer and >= 10mm below upper stringer
        z_l0 = max(st["z_rabbet_mm"] + 26.0, 56.0)
        z_l1 = (z_str_up_c - 0.5 * h_str_up) - 10.0
        if z_l1 - z_l0 >= 22.0:
            y_out_lo = _interp_y_at_z(stbd_curve, z_l0) - min_rim
            y_out_mid = _interp_y_at_z(stbd_curve, 0.5 * (z_l0 + z_l1)) - min_rim
            y_out_hi = _interp_y_at_z(stbd_curve, z_l1) - min_rim
            if min(y_out_lo, y_out_mid, y_out_hi) - y_light_in >= 14.0:
                for sgn in (1.0, -1.0):
                    raw_cut = [
                        (sgn * y_light_in, z_l0),
                        (sgn * y_out_lo, z_l0),
                        (sgn * y_out_mid, 0.5 * (z_l0 + z_l1)),
                        (sgn * y_out_hi, z_l1),
                        (sgn * y_light_in, z_l1),
                    ]
                    inner_loops.append(ensure_ccw(raw_cut))

        # Engraved alignment lines (CL, WL, and longitudinal fairing bevel guide curves!)
        engraves: list[list[Point2D]] = [
            [(0.0, z_split + 4.0), (0.0, z_dk_c - 3.0)],
        ]
        if stbd_curve[0][1] < wl_z < z_dk_c - 6.0:
            y_wl = _interp_y_at_z(stbd_curve, wl_z) - 4.0
            if y_wl > half_sw + 6.0:
                engraves.append([(-y_wl, wl_z), (-half_sw - 3.0, wl_z)])
                engraves.append([(half_sw + 3.0, wl_z), (y_wl, wl_z)])

        # Compute exact local longitudinal bevel offset = birch_t * |dy/dx|
        max_bevel_deg = 0.0
        bevel_pos: list[Point2D] = []
        dx_step = 2.0
        for y_pt, z_pt in stbd_curve[1:-1]:
            x_p = min(hull.x_stem_fore - 1.0, x_mm + dx_step)
            x_m = max(hull.x_stern_aft + 1.0, x_mm - dx_step)
            dydx = (hull.half_breadth_at(x_p, z_pt) - hull.half_breadth_at(x_m, z_pt)) / max(1e-6, x_p - x_m)
            ang = math.degrees(math.atan(abs(dydx)))
            max_bevel_deg = max(max_bevel_deg, ang)
            bev_off = min(birch_t * abs(dydx), 6.0)
            if bev_off >= 0.35 and y_pt - bev_off > half_sw + 2.0:
                bevel_pos.append((y_pt - bev_off, z_pt))
        if len(bevel_pos) >= 6:
            engraves.append(bevel_pos)
            engraves.append([(-y, z) for y, z in bevel_pos])

        # Engraved labels (ID, Station X, Bevel angle, WL)
        z_lbl = min(z_dk_c - 12.0, z_split + 0.5 * (z_dk_c - z_split))
        labels = [
            EngraveLabel(sid, 0.0, z_lbl + 5.5, 4.8),
            EngraveLabel(f"X={x_mm:+.0f}mm", 0.0, z_lbl - 1.0, 3.3),
            EngraveLabel(f"BEV {max_bevel_deg:.0f}deg", 0.0, z_lbl - 6.8, 3.0),
        ]
        if stbd_curve[0][1] < wl_z < z_dk_c - 10.0 and _interp_y_at_z(stbd_curve, wl_z) > 20.0:
            labels.append(EngraveLabel("WL", 15.0, wl_z + 2.0, 2.8))

        parts.append(
            Part2D(
                part_id=sid,
                category="bulkhead",
                thickness_mm=birch_t,
                material=mat_birch,
                outer_loop=outer_pts,
                inner_loops=inner_loops,
                engrave_lines=engraves,
                engrave_labels=labels,
                assembly_plane="YZ",
                assembly_offset_mm=x_mm,
                metadata={
                    "stationXMm": x_mm,
                    "deckId": st["deck_id"],
                    "hornInnerYMm": round(y_horn_in, 3),
                    "keelSlot": {"yCenterMm": 0.0, "widthMm": slot_w, "zBottomMm": round(stbd_curve[0][1], 3), "zTopMm": z_split},
                    "zDeckCenterBotMm": z_dk_c,
                    "upperStringerMortises": up_slot_meta,
                    "lowerStringerMortises": lo_slot_meta,
                    "hullOuterCurveSampled": stbd_curve,
                    "maxBevelDeg": round(max_bevel_deg, 2),
                    "hasBevelGuide": len(bevel_pos) >= 6,
                },
            )
        )
    return parts


def _make_scarfed_stringer_pair(
    prefix: str,
    xs: list[float],
    y_off: float,
    z_center: float,
    height_mm: float,
    x_split: float,
    scarf_len: float,
    clr: float,
    birch_t: float,
    mat_birch: str,
) -> list[Part2D]:
    """Build a non-overlapping stepped half-lap scarfed stringer pair (Fore A + Aft B)."""
    x_aft, x_fore = xs[0] - 8.0, xs[-1] + 8.0
    zb, zt, zm = z_center - 0.5 * height_mm, z_center + 0.5 * height_mm, z_center
    # Fore half: full height [x_split, x_fore], upper lip [x_split - scarf_len, x_split]
    fore_poly = ensure_ccw(
        [
            (x_split, zb),
            (x_fore, zb),
            (x_fore, zt),
            (x_split - scarf_len, zt),
            (x_split - scarf_len, zm + 0.5 * clr),
            (x_split, zm + 0.5 * clr),
        ]
    )
    # Aft half: full height [x_aft, x_split - scarf_len - clr], lower lip [x_split - scarf_len - clr, x_split - clr]
    x_aft_shoulder = x_split - scarf_len - clr
    x_aft_tip = x_split - clr
    aft_poly = ensure_ccw(
        [
            (x_aft, zb),
            (x_aft_tip, zb),
            (x_aft_tip, zm - 0.5 * clr),
            (x_aft_shoulder, zm - 0.5 * clr),
            (x_aft_shoulder, zt),
            (x_aft, zt),
        ]
    )
    fore_ticks = [[(x, zb + 1.0), (x, zt - 1.0)] for x in xs if x > x_split]
    aft_ticks = [[(x, zb + 1.0), (x, zt - 1.0)] for x in xs if x < x_split]
    # Place labels cleanly centered inside wide station bays (+96 between +74/+118; -124 between -102/-146)
    fore_lbl_x = 96.0
    aft_lbl_x = -124.0
    return [
        Part2D(
            part_id=f"{prefix}A",
            category="stringer",
            thickness_mm=birch_t,
            material=mat_birch,
            outer_loop=fore_poly,
            engrave_lines=fore_ticks,
            engrave_labels=[EngraveLabel(f"{prefix}A", fore_lbl_x, zm, 3.2)],
            assembly_plane="XZ",
            assembly_offset_mm=y_off,
            metadata={"heightMm": height_mm, "zCenterMm": z_center, "zMinMm": zb, "zMaxMm": zt, "scarfSplitXMm": x_split},
        ),
        Part2D(
            part_id=f"{prefix}B",
            category="stringer",
            thickness_mm=birch_t,
            material=mat_birch,
            outer_loop=aft_poly,
            engrave_lines=aft_ticks,
            engrave_labels=[EngraveLabel(f"{prefix}B", aft_lbl_x, zm, 3.2)],
            assembly_plane="XZ",
            assembly_offset_mm=y_off,
            metadata={"heightMm": height_mm, "zCenterMm": z_center, "zMinMm": zb, "zMaxMm": zt, "scarfSplitXMm": x_split},
        ),
    ]


def _build_stringer_parts(
    spec: dict[str, Any],
    schedule: list[dict[str, Any]],
) -> list[Part2D]:
    """Generate straight horizontal upper hull clamps (STR-UP-*) and lower bilge keelsons (STR-LO-*)."""
    fab = spec["sprint1Fabrication"]
    birch_t = float(fab["sheets"]["birch5mm"]["thicknessMm"])
    mat_birch = str(fab["sheets"]["birch5mm"]["material"])
    clr = float(fab["tolerancesMm"]["slotFitClearanceMm"])
    sc = fab["stringersMm"]
    x_split = float(sc["splitXMm"])
    scarf_len = float(sc.get("scarfLengthMm", 8.0))
    y_up, z_up_c, h_up = float(sc["upperYOffsetMm"]), float(sc["upperZCenterMm"]), float(sc["upperHeightMm"])
    y_lo, z_lo_c, h_lo = float(sc["lowerYOffsetMm"]), float(sc["lowerZCenterMm"]), float(sc["lowerHeightMm"])

    up_xs = sorted(s["x_mm"] for s in schedule if 1 <= s["index"] <= 15)  # BH-02..BH-16
    lo_xs = sorted(s["x_mm"] for s in schedule if 2 <= s["index"] <= 13)  # BH-03..BH-14

    parts: list[Part2D] = []
    for s_tag, y_off in (("P", y_up), ("S", -y_up)):
        parts.extend(_make_scarfed_stringer_pair(f"STR-UP-{s_tag}", up_xs, y_off, z_up_c, h_up, x_split, scarf_len, clr, birch_t, mat_birch))
    for s_tag, y_off in (("P", y_lo), ("S", -y_lo)):
        parts.extend(_make_scarfed_stringer_pair(f"STR-LO-{s_tag}", lo_xs, y_off, z_lo_c, h_lo, x_split, scarf_len, clr, birch_t, mat_birch))
    return parts


def _build_subdeck_parts(
    spec: dict[str, Any],
    hull: HullLines,
    schedule: list[dict[str, Any]],
    bulkheads: list[Part2D],
) -> list[Part2D]:
    """Generate 3mm basswood false sub-decks cleanly inside bulkhead tumblehome horns with raked mast holes."""
    fab = spec["sprint1Fabrication"]
    bass_t = float(fab["sheets"]["basswood3mm"]["thicknessMm"])
    mat_bass = str(fab["sheets"]["basswood3mm"]["material"])
    plank_ded = float(fab["tolerancesMm"]["plankingDeductionMm"])
    deck_ded = float(fab["tolerancesMm"]["deckTotalDeductionMm"])
    horn_w = float(fab["bulkheadDetailMm"]["bulwarkHornWidthMm"])
    birch_t = float(fab["sheets"]["birch5mm"]["thicknessMm"])
    decks_by_id = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    masts = spec["mastsAndSpars"]["masts"]

    # Station-exact bulkhead horn inner Y lookup (ascending X) so sub-decks NEVER clip tumblehome horns
    bh_horns = sorted((float(b.metadata["stationXMm"]), float(b.metadata["hornInnerYMm"])) for b in bulkheads)

    def safe_subdeck_half_y(x_mm: float, dk: dict[str, Any]) -> float:
        p = hull.params_at_x(x_mm)
        z_dk = deck_z_at_mm(dk, x_mm, 0.0, p.half_beam_mm) - deck_ded
        y_sheer_in = hull.half_breadth_at(x_mm, p.z_sheer_mm - plank_ded) - plank_ded - horn_w
        y_dk_in = hull.half_breadth_at(x_mm, z_dk) - plank_ded - horn_w
        # Linearly interpolate station horn inner Y
        if x_mm <= bh_horns[0][0]:
            y_interp = bh_horns[0][1]
        elif x_mm >= bh_horns[-1][0]:
            y_interp = bh_horns[-1][1]
        else:
            y_interp = y_sheer_in
            for idx in range(len(bh_horns) - 1):
                xa, ya = bh_horns[idx]
                xb, yb = bh_horns[idx + 1]
                if xa <= x_mm <= xb:
                    y_interp = lerp(ya, yb, (x_mm - xa) / max(1e-9, xb - xa))
                    break
        y_lim = min(y_sheer_in, y_dk_in, y_interp)
        # Also clamp strictly inside any bulkhead whose 5mm plate overlaps x_mm (with 0.6mm margin)
        half_plate = 0.5 * birch_t + 0.6
        for sx, yh in bh_horns:
            if abs(x_mm - sx) <= half_plate + 4.0:
                y_lim = min(y_lim, yh)
        return max(12.0, round(y_lim - 0.65, 3))

    deck_defs = [
        ("DK-SUB-FC", "DK-03_forecastle", 180.0, 336.0, None),
        ("DK-SUB-MAIN", "DK-02_weather_deck", -80.0, 174.0, (48.0, 114.0, 26.0)),
        ("DK-SUB-QD", "DK-04_quarterdeck", -240.0, -86.0, (-176.0, -120.0, 20.0)),
        ("DK-SUB-POOP", "DK-05_poop_deck", -364.0, -246.0, None),
    ]

    parts: list[Part2D] = []
    for part_id, dk_id, x0, x1, hatch in deck_defs:
        dk = decks_by_id[dk_id]
        # Include uniform grid + exact station bracket points (sx +/- 3.0mm) so chords never clip horns
        x_samples = {round(lerp(x0, x1, i / 18.0), 3) for i in range(19)}
        for sx, _ in bh_horns:
            for dx_s in (-3.0, 0.0, 3.0):
                xc = sx + dx_s
                if x0 + 0.5 < xc < x1 - 0.5:
                    x_samples.add(round(xc, 3))
        xs_ordered = sorted(x_samples)
        port_edge: list[Point2D] = [(x, safe_subdeck_half_y(x, dk)) for x in xs_ordered]
        stbd_edge = [(x, -y) for x, y in reversed(port_edge)]
        outer = ensure_ccw(stbd_edge + port_edge)

        inners: list[list[Point2D]] = []
        mast_holes: list[dict[str, Any]] = []
        for mast in masts:
            # Evaluate exact mast center at sub-deck midplane and account for 3mm raked travel
            z_est = deck_z_at_mm(dk, float(mast["stepXMm"]), 0.0, 90.0) - deck_ded + 0.5 * bass_t
            mx = mast_center_x_mm(mast, z_est)
            z_dk_at_mx = deck_z_at_mm(dk, mx, 0.0, 90.0)
            z_sub_bot = z_dk_at_mx - deck_ded
            z_sub_mid = z_sub_bot + 0.5 * bass_t
            mx = mast_center_x_mm(mast, z_sub_mid)
            if x0 + 10.0 <= mx <= x1 - 10.0:
                sec0 = mast["sections"][0]
                t_sec = clamp((z_sub_bot - float(sec0["zStartMm"])) / max(1.0, float(sec0["zEndMm"]) - float(sec0["zStartMm"])), 0.0, 1.0)
                dia_bot = lerp(float(sec0["baseDiaMm"]), float(sec0["tipDiaMm"]), t_sec)
                r_mast = 0.5 * dia_bot
                rake_rad = math.radians(float(mast["rakeDeg"]))
                ry = r_mast + 0.55
                rx = (r_mast / math.cos(rake_rad)) + (0.5 * bass_t * math.tan(rake_rad)) + 0.55
                inners.append(ellipse_loop(mx, 0.0, rx, ry, segments=28))
                mast_holes.append(
                    {
                        "mastId": mast["id"],
                        "xMm": round(mx, 3),
                        "rxMm": round(rx, 3),
                        "ryMm": round(ry, 3),
                        "zSubBotMm": round(z_sub_bot, 3),
                        "zSubTopMm": round(z_sub_bot + bass_t, 3),
                    }
                )

        if hatch is not None:
            hx0, hx1, hy_half = hatch
            inners.append(rect_loop(hx0, -hy_half, hx1, hy_half))

        engraves: list[list[Point2D]] = [[(x0 + 4.0, 0.0), (x1 - 4.0, 0.0)]]
        for st in schedule:
            sx = st["x_mm"]
            if x0 + 3.0 < sx < x1 - 3.0:
                y_s = max(8.0, safe_subdeck_half_y(sx, dk) - 3.5)
                engraves.append([(sx, -y_s), (sx, y_s)])

        z_mid = deck_z_at_mm(dk, 0.5 * (x0 + x1), 0.0, 90.0) - deck_ded + 0.5 * bass_t
        labels = [
            EngraveLabel(part_id, 0.5 * (x0 + x1), -12.0 if hatch is None else -hy_half - 10.0, 4.2),
            EngraveLabel("FWD ->", x1 - 24.0, 0.0, 3.6),
        ]
        parts.append(
            Part2D(
                part_id=part_id,
                category="subdeck",
                thickness_mm=bass_t,
                material=mat_bass,
                outer_loop=outer,
                inner_loops=inners,
                engrave_lines=engraves,
                engrave_labels=labels,
                assembly_plane="XY",
                assembly_offset_mm=round(z_mid, 3),
                metadata={"deckId": dk_id, "xMinMm": x0, "xMaxMm": x1, "mastHoles": mast_holes, "portEdgeSampled": port_edge},
            )
        )
    return parts


def _build_jig_base_parts(
    spec: dict[str, Any],
    gates_info: list[dict[str, Any]],
    fore_rail_tenons: list[tuple[float, float]],
    aft_rail_tenons: list[tuple[float, float]],
    y_rail: float,
    gate_tenon_half_y: float,
) -> list[Part2D]:
    """Generate scarfed 3mm building jig baseboard halves JIG-BASE-A and JIG-BASE-B."""
    fab = spec["sprint1Fabrication"]
    bass_t = float(fab["sheets"]["basswood3mm"]["thicknessMm"])
    mat_bass = str(fab["sheets"]["basswood3mm"]["material"])
    clr = float(fab["tolerancesMm"]["slotFitClearanceMm"])
    jig_slot_w = bass_t + clr
    half_js = 0.5 * jig_slot_w
    jcfg = fab["buildingJigMm"]
    x_min, x_max = float(jcfg["baseXMinMm"]), float(jcfg["baseXMaxMm"])
    half_w, x_split = float(jcfg["baseHalfWidthMm"]), float(jcfg["splitXMm"])

    def base_scarf(is_female: bool) -> list[Point2D]:
        c = 0.5 * clr if is_female else 0.0
        hn, hh = 18.0 + c, 34.0 + c
        dn, dh = 8.0, 8.0 + (2.0 * c if is_female else 0.0)
        xn = x_split - dn + (c if is_female else 0.0)
        xh = x_split - dn - dh
        return [
            (x_split, -half_w), (x_split, -hn), (xn, -hn), (xn, -hh),
            (xh, -hh), (xh, hh), (xn, hh), (xn, hn), (x_split, hn), (x_split, half_w),
        ]

    bases: list[Part2D] = []
    for part_id, is_fore in (("JIG-BASE-A", True), ("JIG-BASE-B", False)):
        outer = (
            ensure_ccw(list(reversed(base_scarf(False))) + [(x_max, -half_w), (x_max, half_w)])
            if is_fore
            else ensure_ccw([(x_min, -half_w)] + base_scarf(True) + [(x_min, half_w)])
        )
        inners: list[list[Point2D]] = []
        engraves: list[list[Point2D]] = [[(x_split + 4.0, 0.0), (x_max - 6.0, 0.0)] if is_fore else [(x_min + 6.0, 0.0), (x_split - 20.0, 0.0)]]
        labels: list[EngraveLabel] = []
        slot_meta: list[dict[str, Any]] = []

        for tx0, tx1 in (fore_rail_tenons if is_fore else aft_rail_tenons):
            for sgn in (1.0, -1.0):
                yc = sgn * y_rail
                inners.append(rect_loop(tx0 - 0.5 * clr, yc - half_js, tx1 + 0.5 * clr, yc + half_js))
                slot_meta.append({"kind": "spineRailTenon", "xMinMm": tx0, "xMaxMm": tx1, "yCenterMm": yc, "widthMm": jig_slot_w})

        for g in gates_info:
            gx = g["xMm"]
            if (is_fore and gx > x_split) or (not is_fore and gx < x_split):
                inners.append(rect_loop(gx - half_js, -gate_tenon_half_y - 0.5 * clr, gx + half_js, gate_tenon_half_y + 0.5 * clr))
                engraves.append([(gx, -half_w + 8.0), (gx, half_w - 8.0)])
                labels.append(EngraveLabel(f"{g['gateId']} ({g['stationId']})", gx + 6.0, -half_w + 18.0, 3.6, angle_deg=90.0))
                slot_meta.append({"kind": "gateTenon", "gateId": g["gateId"], "xMm": gx, "widthMm": jig_slot_w})

        bx = 40.0 if is_fore else -320.0
        engraves.append([(bx, half_w - 14.0), (bx + 100.0, half_w - 14.0)])
        labels.append(EngraveLabel("JIG-BASE-A FORE (3mm)" if is_fore else "JIG-BASE-B AFT (3mm)", bx + 110.0, half_w - 16.0, 4.5))
        bases.append(
            Part2D(
                part_id=part_id,
                category="jig",
                thickness_mm=bass_t,
                material=mat_bass,
                outer_loop=outer,
                inner_loops=inners,
                engrave_lines=engraves,
                engrave_labels=labels,
                assembly_plane="XY",
                assembly_offset_mm=-0.5 * bass_t,
                metadata={"slots": slot_meta, "scarfSplitXMm": x_split},
            )
        )
    return bases


def _build_jig_parts(
    spec: dict[str, Any],
    hull: HullLines,
    schedule: list[dict[str, Any]],
) -> list[Part2D]:
    """Generate 3mm basswood building slip alignment jig (baseboards, spine clamp rails, 6 gates)."""
    fab = spec["sprint1Fabrication"]
    bass_t = float(fab["sheets"]["basswood3mm"]["thicknessMm"])
    mat_bass = str(fab["sheets"]["basswood3mm"]["material"])
    birch_t = float(fab["sheets"]["birch5mm"]["thicknessMm"])
    clr = float(fab["tolerancesMm"]["slotFitClearanceMm"])
    jig_slot_w = bass_t + clr
    keel_slot_w = birch_t + clr
    half_js = 0.5 * jig_slot_w
    half_ks = 0.5 * keel_slot_w

    jcfg = fab["buildingJigMm"]
    half_w = float(jcfg["baseHalfWidthMm"])
    x_split = float(jcfg["splitXMm"])
    rail_h = float(jcfg["spineRailHeightMm"])
    tab_d = float(jcfg["spineRailTabDepthMm"])
    gate_dx = float(jcfg["gateOffsetFromStationMm"])
    gate_clr = float(jcfg["gateHullClearanceMm"])
    gate_h_max = float(jcfg["gateMaxHeightMm"])
    y_rail = half_ks + 0.5 * bass_t
    gate_tenon_half_y = 62.0

    sched_by_id = {s["id"]: s for s in schedule}
    gates_info = [
        {"gateId": f"JIG-GATE-{idx:02d}", "stationId": sid, "xMm": round(sched_by_id[sid]["x_mm"] + gate_dx, 2), "station": sched_by_id[sid]}
        for idx, sid in enumerate(jcfg["gateStationIds"], start=1)
    ]
    fore_rail_tenons = [(-16.0, 12.0), (105.0, 135.0), (218.0, 248.0)]
    aft_rail_tenons = [(-350.0, -324.0), (-212.0, -182.0), (-88.0, -62.0)]

    parts = _build_jig_base_parts(spec, gates_info, fore_rail_tenons, aft_rail_tenons, y_rail, gate_tenon_half_y)

    # Twin 3mm keel clamp rails (JIG-SPINE-LA/LB/RA/RB) with BOTTOM-entry gate cross-lap notches!
    z_lap = 0.5 * rail_h
    z_notch_top = round(z_lap + 0.5 * clr, 3)
    for tag, y_off in (("L", y_rail), ("R", -y_rail)):
        for sub_id, x0, x1, tenons, lbl_x in (
            (f"JIG-SPINE-{tag}A", x_split + 0.1, 260.0, fore_rail_tenons, 120.0),
            (f"JIG-SPINE-{tag}B", -376.0, x_split - 0.1, aft_rail_tenons, -197.0),
        ):
            g_in = sorted([g for g in gates_info if x0 + 6.0 < g["xMm"] < x1 - 6.0], key=lambda g: g["xMm"])
            events: list[tuple[float, str, Any]] = [(tx0, "tenon", (tx0, tx1)) for tx0, tx1 in tenons]
            events.extend((g["xMm"] - half_js, "gate", g["xMm"]) for g in g_in)
            events.sort(key=lambda e: e[0])

            bot: list[Point2D] = [(x0, 0.0)]
            for _, kind, payload in events:
                if kind == "tenon":
                    tx0, tx1 = payload
                    bot.extend([(tx0, 0.0), (tx0, -tab_d), (tx1, -tab_d), (tx1, 0.0)])
                else:
                    gx = float(payload)
                    bot.extend([(gx - half_js, 0.0), (gx - half_js, z_notch_top), (gx + half_js, z_notch_top), (gx + half_js, 0.0)])
            bot.append((x1, 0.0))
            top: list[Point2D] = [(x1, rail_h), (x0, rail_h)]
            parts.append(
                Part2D(
                    part_id=sub_id,
                    category="jig",
                    thickness_mm=bass_t,
                    material=mat_bass,
                    outer_loop=ensure_ccw(bot + top),
                    engrave_labels=[EngraveLabel(sub_id, lbl_x, z_notch_top + 0.5 * (rail_h - z_notch_top), 3.4)],
                    assembly_plane="XZ",
                    assembly_offset_mm=y_off,
                    metadata={
                        "gateNotchesX": [g["xMm"] for g in g_in],
                        "notchEntry": "bottom",
                        "notchWidthMm": jig_slot_w,
                        "notchTopZMm": z_notch_top,
                        "railHeightMm": rail_h,
                    },
                )
            )

    # 6 Transverse U-cradle alignment gates (JIG-GATE-01..06)
    for g in gates_info:
        gx = g["xMm"]
        p = hull.params_at_x(gx)
        z_top = min(gate_h_max, p.z_max_beam_mm + 4.0)
        z_start = max(rail_h + 2.0, p.z_rabbet_mm)
        cradle_pos = [
            (max(y_rail + half_js + 4.5, hull.half_breadth_at(gx, lerp(z_start, z_top, k / 13.0)) + gate_clr), lerp(z_start, z_top, k / 13.0))
            for k in range(14)
        ]
        y_outer = min(half_w - 4.0, max(78.0, cradle_pos[-1][0] + 12.0))
        u_top_right: list[Point2D] = (
            [(y_outer, 0.0), (y_outer, z_top)]
            + list(reversed(cradle_pos))
            + [
                (y_rail + half_js, z_start),
                (y_rail + half_js, 0.5 * rail_h),
                (half_ks, 0.5 * rail_h),
                (half_ks, 0.0),
            ]
        )
        u_top_left = [(-y, z) for y, z in reversed(u_top_right)]
        u_bot = [
            (-y_outer, 0.0),
            (-gate_tenon_half_y, 0.0),
            (-gate_tenon_half_y, -11.0),
            (gate_tenon_half_y, -11.0),
            (gate_tenon_half_y, 0.0),
        ]
        parts.append(
            Part2D(
                part_id=g["gateId"],
                category="jig",
                thickness_mm=bass_t,
                material=mat_bass,
                outer_loop=ensure_ccw(u_bot + u_top_right + u_top_left),
                engrave_lines=[[(0.0, -9.0), (0.0, -2.0)]],
                engrave_labels=[EngraveLabel(f"{g['gateId']} {g['stationId']}", 28.0, -5.8, 3.2)],
                assembly_plane="YZ",
                assembly_offset_mm=gx,
                metadata={
                    "stationId": g["stationId"],
                    "xMm": gx,
                    "keelSlotWidthMm": keel_slot_w,
                    "railNotchWidthMm": jig_slot_w,
                    "railSolidTopZMm": z_lap,
                    "baseTenonSpanYMm": [-gate_tenon_half_y, gate_tenon_half_y],
                },
            )
        )
    return parts


def build_all_sprint1_parts(spec: dict[str, Any] | None = None) -> list[Part2D]:
    """Build and return the complete deterministic list of all Sprint 1 POB & Jig 2D parts."""
    data = spec if spec is not None else load_ship_spec()
    hull = HullLines(data)
    schedule = compute_station_schedule(data, hull)

    bulkheads = _build_bulkhead_parts(data, hull, schedule)
    parts: list[Part2D] = []
    parts.extend(_build_backbone_spine_parts(data, hull, schedule))
    parts.extend(_build_external_keel_parts(data, hull))
    parts.extend(bulkheads)
    parts.extend(_build_stringer_parts(data, schedule))
    parts.extend(_build_subdeck_parts(data, hull, schedule, bulkheads))
    parts.extend(_build_jig_parts(data, hull, schedule))
    return parts
