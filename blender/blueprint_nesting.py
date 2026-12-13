"""
Pure-Python deterministic polygon-aware 2D nesting engine for DreamShipyard Sprint 1.

Nests all `Part2D` laser-cuttable parts grouped by material thickness onto standard
`600.0 x 400.0 mm` Taobao plywood sheets (`8.0 mm` border margin, `>= 4.0 mm` exact
polygon-to-polygon clearance, reserved header + `100.0 x 20.0 mm` calibration box),
guaranteeing strictly zero polygon overlaps.

This module MUST NOT import `bpy` or `bmesh`.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from typing import Any

from ship_spec import load_ship_spec
from skeleton_parts import (
    EngraveLabel,
    Part2D,
    Point2D,
    bbox_of_points,
    build_all_sprint1_parts,
    offset_polygon,
    point_to_segment_dist,
    polygon_signed_area,
)

HEADER_STRIP_MM = 28.0


@dataclass(frozen=True)
class PlacedPart:
    """A single `Part2D` positioned on a nested 2D fabrication sheet (mm)."""

    part: Part2D
    sheet_id: str
    dx_mm: float
    dy_mm: float
    rotation_deg: int
    outer_sheet: list[Point2D]
    inner_sheets: list[list[Point2D]]
    engrave_sheets: list[list[Point2D]]
    label_sheets: list[EngraveLabel]
    bbox_mm: tuple[float, float, float, float]


@dataclass(frozen=True)
class NestedSheet:
    """A single `600.0 x 400.0 mm` fabrication sheet containing placed parts."""

    sheet_id: str
    thickness_mm: float
    material: str
    width_mm: float
    height_mm: float
    margin_mm: float
    part_spacing_mm: float
    calibration_box_mm: tuple[float, float, float, float]
    parts: list[PlacedPart]
    utilization_pct: float


def rotate_point(pt: Point2D, rot_deg: int) -> Point2D:
    """Rotate 2D point counter-clockwise by an exact multiple of 90 degrees."""
    x, y = pt
    r = rot_deg % 360
    if r == 0:
        return (x, y)
    if r == 90:
        return (-y, x)
    if r == 180:
        return (-x, -y)
    if r == 270:
        return (y, -x)
    rad = math.radians(rot_deg)
    ca, sa = math.cos(rad), math.sin(rad)
    return (x * ca - y * sa, x * sa + y * ca)


def transform_points(pts: list[Point2D], dx: float, dy: float, rot_deg: int) -> list[Point2D]:
    """Rotate `pts` by `rot_deg` and translate by `(dx, dy)`."""
    out: list[Point2D] = []
    for pt in pts:
        rx, ry = rotate_point(pt, rot_deg)
        out.append((round(rx + dx, 4), round(ry + dy, 4)))
    return out


def _cross(ax: float, ay: float, bx: float, by: float) -> float:
    return ax * by - ay * bx


def _on_segment(a: Point2D, b: Point2D, p: Point2D, eps: float = 1e-7) -> bool:
    return (
        min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps
        and min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps
    )


def segments_intersect(a: Point2D, b: Point2D, c: Point2D, d: Point2D, eps: float = 1e-7) -> bool:
    """Exact 2D closed segment intersection test including collinear overlap."""
    if max(a[0], b[0]) < min(c[0], d[0]) - eps or max(c[0], d[0]) < min(a[0], b[0]) - eps:
        return False
    if max(a[1], b[1]) < min(c[1], d[1]) - eps or max(c[1], d[1]) < min(a[1], b[1]) - eps:
        return False
    o1 = _cross(b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1])
    o2 = _cross(b[0] - a[0], b[1] - a[1], d[0] - a[0], d[1] - a[1])
    o3 = _cross(d[0] - c[0], d[1] - c[1], a[0] - c[0], a[1] - c[1])
    o4 = _cross(d[0] - c[0], d[1] - c[1], b[0] - c[0], b[1] - c[1])
    if (o1 > eps and o2 < -eps or o1 < -eps and o2 > eps) and (o3 > eps and o4 < -eps or o3 < -eps and o4 > eps):
        return True
    if abs(o1) <= eps and _on_segment(a, b, c, eps):
        return True
    if abs(o2) <= eps and _on_segment(a, b, d, eps):
        return True
    if abs(o3) <= eps and _on_segment(c, d, a, eps):
        return True
    if abs(o4) <= eps and _on_segment(c, d, b, eps):
        return True
    return False


def point_in_polygon(pt: Point2D, poly: list[Point2D]) -> bool:
    """Ray-casting point-in-polygon test (returns True if strictly inside)."""
    px, py = pt
    inside = False
    n = len(poly)
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        if (y0 > py) != (y1 > py):
            x_int = x0 + (py - y0) * (x1 - x0) / (y1 - y0)
            if px < x_int:
                inside = not inside
    return inside


def polygons_overlap(poly_a: list[Point2D], poly_b: list[Point2D]) -> bool:
    """Return True if two closed polygons intersect or one contains the other."""
    na, nb = len(poly_a), len(poly_b)
    for i in range(na):
        a0, a1 = poly_a[i], poly_a[(i + 1) % na]
        for j in range(nb):
            if segments_intersect(a0, a1, poly_b[j], poly_b[(j + 1) % nb]):
                return True
    if point_in_polygon(poly_a[0], poly_b) or point_in_polygon(poly_b[0], poly_a):
        return True
    return False


def polygon_min_distance(poly_a: list[Point2D], poly_b: list[Point2D]) -> float:
    """Return exact minimum Euclidean distance between two closed polygons (0.0 if overlapping)."""
    if polygons_overlap(poly_a, poly_b):
        return 0.0
    best = 1e9
    na, nb = len(poly_a), len(poly_b)
    for px, py in poly_a:
        for j in range(nb):
            b0, b1 = poly_b[j], poly_b[(j + 1) % nb]
            d = point_to_segment_dist(px, py, b0[0], b0[1], b1[0], b1[1])
            if d < best:
                best = d
    for px, py in poly_b:
        for i in range(na):
            a0, a1 = poly_a[i], poly_a[(i + 1) % na]
            d = point_to_segment_dist(px, py, a0[0], a0[1], a1[0], a1[1])
            if d < best:
                best = d
    return best


def polygon_self_intersects(poly: list[Point2D]) -> bool:
    """Return True if any non-adjacent edges of `poly` intersect."""
    n = len(poly)
    for i in range(n):
        a0, a1 = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b0, b1 = poly[j], poly[(j + 1) % n]
            if segments_intersect(a0, a1, b0, b1):
                return True
    return False


_NEST_CACHE: dict[str, list[NestedSheet]] = {}
_SegTuple = tuple[float, float, float, float, float, float, float, float]


def _build_seg_table(poly: list[Point2D], clearance: float) -> list[_SegTuple]:
    """Precompute segment coordinates and clearance-inflated AABBs for a closed polygon."""
    n = len(poly)
    out: list[_SegTuple] = []
    for j in range(n):
        x0, y0 = poly[j]
        x1, y1 = poly[(j + 1) % n]
        out.append(
            (
                x0, y0, x1, y1,
                (x0 if x0 <= x1 else x1) - clearance,
                (x1 if x0 <= x1 else x0) + clearance,
                (y0 if y0 <= y1 else y1) - clearance,
                (y1 if y0 <= y1 else y0) + clearance,
            )
        )
    return out


def _pt_seg_dist_sq(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx = bx - ax
    dy = by - ay
    lsq = dx * dx + dy * dy
    if lsq < 1e-12:
        ex, ey = px - ax, py - ay
        return ex * ex + ey * ey
    t = ((px - ax) * dx + (py - ay) * dy) / lsq
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    ex = px - (ax + t * dx)
    ey = py - (ay + t * dy)
    return ex * ex + ey * ey


def polygons_too_close(
    poly_a: list[Point2D],
    poly_b: list[Point2D],
    clearance: float,
    b_segs: list[_SegTuple] | None = None,
    b_bb: tuple[float, float, float, float] | None = None,
) -> bool:
    """Fast exact check: return True if `poly_a` and `poly_b` overlap or come closer than `clearance`."""
    if point_in_polygon(poly_a[0], poly_b) or point_in_polygon(poly_b[0], poly_a):
        return True
    c_sq = clearance * clearance
    na = len(poly_a)
    segs_b = b_segs if b_segs is not None else _build_seg_table(poly_b, clearance)
    bb_b = b_bb if b_bb is not None else bbox_of_points(poly_b)
    b_x0, b_y0, b_x1, b_y1 = bb_b[0] - clearance, bb_b[1] - clearance, bb_b[2] + clearance, bb_b[3] + clearance

    for i in range(na):
        ax0, ay0 = poly_a[i]
        ax1, ay1 = poly_a[(i + 1) % na]
        amin_x, amax_x = (ax0, ax1) if ax0 <= ax1 else (ax1, ax0)
        if amax_x < b_x0 or amin_x > b_x1:
            continue
        amin_y, amax_y = (ay0, ay1) if ay0 <= ay1 else (ay1, ay0)
        if amax_y < b_y0 or amin_y > b_y1:
            continue
        for bx0, by0, bx1, by1, bmin_x, bmax_x, bmin_y, bmax_y in segs_b:
            if amax_x < bmin_x or amin_x > bmax_x or amax_y < bmin_y or amin_y > bmax_y:
                continue
            if segments_intersect((ax0, ay0), (ax1, ay1), (bx0, by0), (bx1, by1)):
                return True
            if _pt_seg_dist_sq(ax0, ay0, bx0, by0, bx1, by1) < c_sq:
                return True
            if _pt_seg_dist_sq(bx0, by0, ax0, ay0, ax1, ay1) < c_sq:
                return True
    return False


def _aabb_gap_too_close(bb_a: tuple[float, float, float, float], bb_b: tuple[float, float, float, float], clearance: float) -> bool:
    return not (
        bb_a[2] + clearance <= bb_b[0]
        or bb_b[2] + clearance <= bb_a[0]
        or bb_a[3] + clearance <= bb_b[1]
        or bb_b[3] + clearance <= bb_a[1]
    )


def _fits_on_sheet_at(
    poly_zero: list[Point2D],
    x_pos: float,
    y_pos: float,
    w: float,
    h: float,
    x_min: float,
    y_min: float,
    x_max: float,
    y_max: float,
    placed_polys: list[tuple[list[Point2D], tuple[float, float, float, float], list[_SegTuple]]],
    clearance: float,
) -> list[Point2D] | None:
    """Return translated polygon if valid within bounds and clear of all placed polygons."""
    if x_pos < x_min - 1e-6 or y_pos < y_min - 1e-6 or x_pos + w > x_max + 1e-6 or y_pos + h > y_max + 1e-6:
        return None
    bb = (x_pos, y_pos, x_pos + w, y_pos + h)
    near = [(p_poly, p_bb, p_segs) for p_poly, p_bb, p_segs in placed_polys if _aabb_gap_too_close(bb, p_bb, clearance)]
    cand = [(px + x_pos, py + y_pos) for px, py in poly_zero]
    for p_poly, p_bb, p_segs in near:
        if polygons_too_close(cand, p_poly, clearance, b_segs=p_segs, b_bb=p_bb):
            return None
    return [(round(px, 4), round(py, 4)) for px, py in cand]


def _find_best_placement(
    part: Part2D,
    placed_polys: list[tuple[list[Point2D], tuple[float, float, float, float], list[_SegTuple]]],
    x_min: float,
    y_min: float,
    x_max: float,
    y_max: float,
    clearance: float,
) -> tuple[float, float, int, list[Point2D]] | None:
    """Find deterministic bottom-left polygon-aware placement across 0/90/180/270 deg rotations."""
    best: tuple[float, float, float, int, list[Point2D]] | None = None
    # Axis-aligned rectangles have identical shape under 180/270 deg rotations
    rots = (0, 90) if len(part.outer_loop) == 4 else (0, 90, 180, 270)

    for rot in rots:
        rot_pts = [rotate_point(p, rot) for p in part.outer_loop]
        rx0, ry0, rx1, ry1 = bbox_of_points(rot_pts)
        w, h = rx1 - rx0, ry1 - ry0
        if w > (x_max - x_min) + 1e-6 or h > (y_max - y_min) + 1e-6:
            continue
        poly_zero = [(px - rx0, py - ry0) for px, py in rot_pts]

        y_cands = {round(y_min, 3)}
        x_cands = {round(x_min, 3)}
        for _, p_bb, _ in placed_polys:
            y_cands.add(round(p_bb[3] + clearance, 3))
            y_cands.add(round(p_bb[1], 3))
            x_cands.add(round(p_bb[2] + clearance, 3))
            x_cands.add(round(p_bb[0], 3))
        grid_step = 10.0 if min(w, h) <= 30.0 else 24.0
        y_cur = y_min
        while y_cur <= y_max - h + 1e-6:
            y_cands.add(round(y_cur, 3))
            y_cur += grid_step
        x_cur = x_min
        while x_cur <= x_max - w + 1e-6:
            x_cands.add(round(x_cur, 3))
            x_cur += grid_step

        xs_sorted = sorted(x for x in x_cands if x_min - 1e-6 <= x <= x_max - w + 1e-6)
        ys_sorted = sorted(y for y in y_cands if y_min - 1e-6 <= y <= y_max - h + 1e-6)

        found_rot: tuple[float, float, list[Point2D]] | None = None
        for y_try in ys_sorted:
            if best is not None and y_try > best[0] + 10.0:
                break
            for x_try in xs_sorted:
                cand = _fits_on_sheet_at(poly_zero, x_try, y_try, w, h, x_min, y_min, x_max, y_max, placed_polys, clearance)
                if cand is not None:
                    cur_x, cur_y, cur_poly = x_try, y_try, cand
                    for step in (8.0, 2.5, 0.5):
                        while True:
                            nxt = _fits_on_sheet_at(poly_zero, cur_x, cur_y - step, w, h, x_min, y_min, x_max, y_max, placed_polys, clearance)
                            if nxt is None:
                                break
                            cur_y -= step
                            cur_poly = nxt
                        while True:
                            nxt = _fits_on_sheet_at(poly_zero, cur_x - step, cur_y, w, h, x_min, y_min, x_max, y_max, placed_polys, clearance)
                            if nxt is None:
                                break
                            cur_x -= step
                            cur_poly = nxt
                    found_rot = (cur_x, cur_y, cur_poly)
                    break
            if found_rot is not None:
                break

        if found_rot is not None:
            fx, fy, fpoly = found_rot
            score = (fy + 0.35 * h) * 1.15 + fx * 0.55
            dx = fx - rx0
            dy = fy - ry0
            if best is None or score < best[0]:
                best = (score, dx, dy, rot, fpoly)

    if best is None:
        return None
    return (best[1], best[2], best[3], best[4])


def _make_placed_part(part: Part2D, sheet_id: str, dx: float, dy: float, rot: int, outer_sheet: list[Point2D]) -> PlacedPart:
    inners = [transform_points(loop, dx, dy, rot) for loop in part.inner_loops]
    engraves = [transform_points(line, dx, dy, rot) for line in part.engrave_lines]
    labels = []
    for lb in part.engrave_labels:
        rx, ry = rotate_point((lb.x_mm, lb.y_mm), rot)
        raw_ang = (lb.angle_deg + rot) % 360.0
        # Keep engraved labels readable upright (never upside-down)
        if 90.0 < raw_ang <= 270.0:
            raw_ang = (raw_ang + 180.0) % 360.0
        labels.append(
            EngraveLabel(
                text=lb.text,
                x_mm=round(rx + dx, 4),
                y_mm=round(ry + dy, 4),
                height_mm=lb.height_mm,
                angle_deg=raw_ang,
            )
        )
    return PlacedPart(
        part=part,
        sheet_id=sheet_id,
        dx_mm=round(dx, 4),
        dy_mm=round(dy, 4),
        rotation_deg=rot,
        outer_sheet=outer_sheet,
        inner_sheets=inners,
        engrave_sheets=engraves,
        label_sheets=labels,
        bbox_mm=bbox_of_points(outer_sheet),
    )


def _nest_thickness_group(
    parts: list[Part2D],
    sheet_prefix: str,
    sheet_cfg: dict[str, Any],
    cal_box_size: tuple[float, float],
    kerf_mm: float,
) -> list[NestedSheet]:
    """Deterministically pack one thickness group onto 600x400mm sheets."""
    sw = float(sheet_cfg["widthMm"])
    sh = float(sheet_cfg["heightMm"])
    margin = float(sheet_cfg["borderMarginMm"])
    spacing = float(sheet_cfg["partSpacingMm"])
    thick = float(sheet_cfg["thicknessMm"])
    mat = str(sheet_cfg["material"])

    # Add kerf safety buffer so kerf-compensated outer paths STILL satisfy >= spacing_mm & margin_mm!
    eff_clearance = spacing + kerf_mm + 0.15
    eff_margin = margin + kerf_mm + 0.16
    x_min, x_max = eff_margin, sw - eff_margin
    y_min, y_max = eff_margin, sh - margin - HEADER_STRIP_MM

    cal_w, cal_h = cal_box_size
    cal_box = (round(sw - margin - cal_w, 3), round(sh - margin - cal_h - 2.0, 3), round(sw - margin, 3), round(sh - margin - 2.0, 3))

    ordered = sorted(
        parts,
        key=lambda p: (
            -abs(polygon_signed_area(p.outer_loop)),
            -max(bbox_of_points(p.outer_loop)[2] - bbox_of_points(p.outer_loop)[0], bbox_of_points(p.outer_loop)[3] - bbox_of_points(p.outer_loop)[1]),
            p.part_id,
        ),
    )

    sheet_buckets: list[tuple[list[PlacedPart], list[tuple[list[Point2D], tuple[float, float, float, float], list[_SegTuple]]]]] = []
    for part in ordered:
        placed_ok = False
        for s_idx, (placed_list, placed_polys) in enumerate(sheet_buckets):
            res = _find_best_placement(part, placed_polys, x_min, y_min, x_max, y_max, eff_clearance)
            if res is not None:
                dx, dy, rot, outer_s = res
                sid = f"{sheet_prefix}-{s_idx + 1:02d}"
                pp = _make_placed_part(part, sid, dx, dy, rot, outer_s)
                placed_list.append(pp)
                placed_polys.append((outer_s, pp.bbox_mm, _build_seg_table(outer_s, eff_clearance)))
                placed_ok = True
                break
        if not placed_ok:
            sid = f"{sheet_prefix}-{len(sheet_buckets) + 1:02d}"
            res = _find_best_placement(part, [], x_min, y_min, x_max, y_max, eff_clearance)
            if res is None:
                raise RuntimeError(f"Part {part.part_id} exceeds usable sheet bounds ({x_max - x_min:.1f} x {y_max - y_min:.1f} mm)")
            dx, dy, rot, outer_s = res
            pp = _make_placed_part(part, sid, dx, dy, rot, outer_s)
            sheet_buckets.append(([pp], [(outer_s, pp.bbox_mm, _build_seg_table(outer_s, eff_clearance))]))

    sheets: list[NestedSheet] = []
    for s_idx, (placed_list, _) in enumerate(sheet_buckets):
        sid = f"{sheet_prefix}-{s_idx + 1:02d}"
        used_area = sum(abs(polygon_signed_area(pp.outer_sheet)) for pp in placed_list)
        util = round(100.0 * used_area / (sw * sh), 2)
        sheets.append(
            NestedSheet(
                sheet_id=sid,
                thickness_mm=thick,
                material=mat,
                width_mm=sw,
                height_mm=sh,
                margin_mm=margin,
                part_spacing_mm=spacing,
                calibration_box_mm=cal_box,
                parts=placed_list,
                utilization_pct=util,
            )
        )
    return sheets


def apply_kerf_to_placed_part(placed: PlacedPart, kerf_mm: float) -> tuple[list[Point2D], list[list[Point2D]]]:
    """Return `(outer_kerf, inners_kerf)` for `placed` with `±kerf/2` compensation."""
    if abs(kerf_mm) < 1e-9:
        return (placed.outer_sheet, placed.inner_sheets)
    half_k = 0.5 * kerf_mm
    outer_k = offset_polygon(placed.outer_sheet, +half_k)
    inners_k = [offset_polygon(loop, -half_k) for loop in placed.inner_sheets]
    return (outer_k, inners_k)


def nest_all_sprint1_sheets(
    spec: dict[str, Any] | None = None,
    parts: list[Part2D] | None = None,
) -> list[NestedSheet]:
    """Nest all Sprint 1 parts into deterministic 5mm birch & 3mm basswood 600x400mm sheets."""
    data = spec if spec is not None else load_ship_spec()
    cache_key: str | None = None
    if parts is None:
        cache_key = hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()
        if cache_key in _NEST_CACHE:
            return _NEST_CACHE[cache_key]

    all_parts = parts if parts is not None else build_all_sprint1_parts(data)
    fab = data["sprint1Fabrication"]
    kerf = float(fab["tolerancesMm"]["laserKerfMm"])
    cal = (float(fab["calibrationBoxMm"][0]), float(fab["calibrationBoxMm"][1]))

    parts_5mm = [p for p in all_parts if abs(p.thickness_mm - 5.0) < 0.05]
    parts_3mm = [p for p in all_parts if abs(p.thickness_mm - 3.0) < 0.05]

    sheets_5mm = _nest_thickness_group(parts_5mm, "SHEET-5MM", fab["sheets"]["birch5mm"], cal, kerf)
    sheets_3mm = _nest_thickness_group(parts_3mm, "SHEET-3MM", fab["sheets"]["basswood3mm"], cal, kerf)
    result = sheets_5mm + sheets_3mm
    if cache_key is not None:
        _NEST_CACHE[cache_key] = result
    return result
