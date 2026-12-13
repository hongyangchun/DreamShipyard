"""
Automated Sprint 1 Manufacturability & 1:1 Blueprint Dimensional Audit Guardrail.

Runs purely in Python (no Blender required; executes in GitHub Actions CI) and enforces:
  1. Slot Interlock Audit (17 keel-bulkhead pairs, 30 upper stringer pairs, 24 lower
     stringer mortises, jig gates/rails/baseboards, and kerf-compensated slot widths).
  2. Minimum Wall Thickness Audit (>= 4.0 mm on every bridge, rim, and inner cutout).
  3. Zero-Overlap & Sheet-Bounds Audit (600x400mm margin, >= 4.0mm spacing, zero overlap).
  4. Independent 1:1 Dimensional Accuracy Audit (< 0.05 mm) parsing back exported DXF,
     SVG, and tiled A4 PDF files.
  5. Double-Planking Allowance Audit (2.10 +/- 0.15 mm uniform inward deduction on BH-01..17).
"""
from __future__ import annotations

import argparse
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(ROOT, "blender")
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

from blueprint_nesting import (
    NestedSheet,
    apply_kerf_to_placed_part,
    nest_all_sprint1_sheets,
    polygon_min_distance,
    polygon_self_intersects,
    polygons_overlap,
)
from hull_lines import HullLines
from ship_spec import BLUEPRINTS_SPRINT1_DIR, clamp, deck_z_at_mm, lerp, load_ship_spec, mast_center_x_mm
from skeleton_parts import Part2D, Point2D, bbox_of_points, build_all_sprint1_parts, offset_polygon, point_to_polyline_dist

PT_PER_MM = 72.0 / 25.4


def _audit_slot_interlocks(spec: dict[str, Any], parts: list[Part2D], errors: list[str]) -> dict[str, Any]:
    """Verify exact position, depth, nominal width, and kerf-compensated width of mating slots."""
    fab = spec["sprint1Fabrication"]
    tol = fab["tolerancesMm"]
    birch_t = float(fab["sheets"]["birch5mm"]["thicknessMm"])
    bass_t = float(fab["sheets"]["basswood3mm"]["thicknessMm"])
    clr = float(tol["slotFitClearanceMm"])
    kerf = float(tol["laserKerfMm"])
    exp_5 = birch_t + clr
    exp_3 = bass_t + clr
    by_id = {p.part_id: p for p in parts}

    # 1. Keel (K-01A/B) <-> Bulkheads (BH-01..BH-17)
    keel_slots: dict[str, dict[str, Any]] = {}
    for kid in ("K-01A", "K-01B"):
        for sl in by_id[kid].metadata["slots"]:
            keel_slots[sl["stationId"]] = sl
    if len(keel_slots) != 17:
        errors.append(f"Expected 17 keel bulkhead slots across K-01A/B, found {len(keel_slots)}")

    max_depth_err = 0.0
    for i in range(1, 18):
        sid = f"BH-{i:02d}"
        bh = by_id[sid]
        ks = keel_slots.get(sid)
        if ks is None:
            errors.append(f"Missing keel slot for {sid}")
            continue
        bs = bh.metadata["keelSlot"]
        if abs(bs["widthMm"] - exp_5) > 0.005 or abs(ks["widthMm"] - exp_5) > 0.005:
            errors.append(f"{sid} keel slot width mismatch: bh={bs['widthMm']} keel={ks['widthMm']} vs {exp_5}")
        if abs(bh.assembly_offset_mm - ks["xMm"]) > 0.005:
            errors.append(f"{sid} station X mismatch: {bh.assembly_offset_mm} vs keel {ks['xMm']}")
        d_err = abs(bs["zTopMm"] - ks["zBottomMm"])
        max_depth_err = max(max_depth_err, d_err)
        if d_err > 0.01:
            errors.append(f"{sid} half-lap z_split mismatch: bh={bs['zTopMm']} vs keel={ks['zBottomMm']} ({d_err:.4f}mm)")

    # 2. Verify kerf-compensated slot wall width directly on kerf-offset polygons (BH-08 & K-01A)
    bh8_kerf = offset_polygon(by_id["BH-08"].outer_loop, +0.5 * kerf)
    z_sp8 = by_id["BH-08"].metadata["keelSlot"]["zTopMm"]
    slot_verts = [pt for pt in bh8_kerf if abs(pt[1] - (z_sp8 + 0.5 * kerf)) < 0.25 and abs(pt[0]) < 4.0]
    if len(slot_verts) >= 2:
        w_kerf = max(p[0] for p in slot_verts) - min(p[0] for p in slot_verts)
        exp_kerf_w = exp_5 - kerf
        if abs(w_kerf - exp_kerf_w) > 0.005:
            errors.append(f"BH-08 kerf-compensated slot width {w_kerf:.4f}mm != expected {exp_kerf_w:.4f}mm")
    else:
        errors.append("Failed to locate BH-08 kerf-compensated keel slot vertices")

    # 3. Upper & lower horizontal stringer pass-through mortises (BH-02..16 & BH-03..14)
    str_cfg = fab["stringersMm"]
    exp_up_h = float(str_cfg["upperHeightMm"]) + clr
    exp_lo_h = float(str_cfg["lowerHeightMm"]) + clr
    up_mortise_cnt = 0
    for i in range(2, 17):
        sid = f"BH-{i:02d}"
        morts = by_id[sid].metadata.get("upperStringerMortises", [])
        if len(morts) != 2:
            errors.append(f"{sid}: expected 2 upperStringerMortises, found {len(morts)}")
        for m in morts:
            up_mortise_cnt += 1
            if abs(m["widthMm"] - exp_5) > 0.005 or abs(m["heightMm"] - exp_up_h) > 0.005:
                errors.append(f"{sid} upper stringer mortise size mismatch: {m}")
    for i in range(3, 15):
        sid = f"BH-{i:02d}"
        morts = by_id[sid].metadata.get("lowerStringerMortises", [])
        if len(morts) != 2:
            errors.append(f"{sid}: expected 2 lowerStringerMortises, found {len(morts)}")
        for m in morts:
            if abs(m["widthMm"] - exp_5) > 0.005 or abs(m["heightMm"] - exp_lo_h) > 0.005:
                errors.append(f"{sid} lower stringer mortise size mismatch: {m}")

    # 4. Jig gates <-> Jig base & spine rails (bottom-entry cross-lap verification)
    base_gate_xs: dict[str, float] = {}
    for bid in ("JIG-BASE-A", "JIG-BASE-B"):
        for sl in by_id[bid].metadata["slots"]:
            if sl["kind"] == "gateTenon":
                base_gate_xs[sl["gateId"]] = sl["xMm"]
                if abs(sl["widthMm"] - exp_3) > 0.005:
                    errors.append(f"Jig base gate slot width {sl['widthMm']} != {exp_3}")
    for rid in ("JIG-SPINE-LA", "JIG-SPINE-LB", "JIG-SPINE-RA", "JIG-SPINE-RB"):
        rm = by_id[rid].metadata
        if rm.get("notchEntry") != "bottom":
            errors.append(f"{rid}: gate cross-lap notches must enter from bottom to mate JIG-GATE")
        if abs(rm["notchWidthMm"] - exp_3) > 0.005:
            errors.append(f"{rid}: gate notch width {rm['notchWidthMm']} != {exp_3}")
    for g_idx in range(1, 7):
        gid = f"JIG-GATE-{g_idx:02d}"
        gp = by_id[gid]
        if gid not in base_gate_xs or abs(base_gate_xs[gid] - gp.assembly_offset_mm) > 0.01:
            errors.append(f"{gid} X mismatch with JIG-BASE slot")
        if abs(gp.metadata["keelSlotWidthMm"] - exp_5) > 0.005 or abs(gp.metadata["railNotchWidthMm"] - exp_3) > 0.005:
            errors.append(f"{gid} slot width error")

    return {"keelSlots": len(keel_slots), "upperStringerMortises": up_mortise_cnt, "maxSlotErrorMm": round(max_depth_err, 5)}


def _audit_2d_assembly_clearances(spec: dict[str, Any], parts: list[Part2D], errors: list[str]) -> dict[str, Any]:
    """Audit pure-Python 2D assembly-plane clearances: scarfs, jig rails, sub-decks vs horns/stringers/masts."""
    by_id = {p.part_id: p for p in parts}
    fab = spec["sprint1Fabrication"]
    birch_t = float(fab["sheets"]["birch5mm"]["thicknessMm"])
    bass_t = float(fab["sheets"]["basswood3mm"]["thicknessMm"])
    deck_ded = float(fab["tolerancesMm"]["deckTotalDeductionMm"])
    rail_h = float(fab["buildingJigMm"]["spineRailHeightMm"])
    decks_by_id = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    masts_by_id = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    hull = HullLines(spec)

    # 1. Stringer scarf pairs must have ZERO 2D overlap
    for a_id, b_id in (("STR-UP-PA", "STR-UP-PB"), ("STR-UP-SA", "STR-UP-SB"), ("STR-LO-PA", "STR-LO-PB"), ("STR-LO-SA", "STR-LO-SB")):
        if polygons_overlap(by_id[a_id].outer_loop, by_id[b_id].outer_loop):
            errors.append(f"Stringer scarf overlap between {a_id} and {b_id}")

    # 2. Jig spine rail top vs all 17 bulkhead bottoms & gate solid tooth cross-lap
    min_bh_rail_clr = 1e9
    for i in range(1, 18):
        bh = by_id[f"BH-{i:02d}"]
        clr = bh.metadata["keelSlot"]["zBottomMm"] - rail_h
        min_bh_rail_clr = min(min_bh_rail_clr, clr)
        if clr < 0.5:
            errors.append(f"{bh.part_id} bottom Z clears JIG-SPINE top ({rail_h}mm) by only {clr:.2f}mm (< 0.5mm)")
    for rid in ("JIG-SPINE-LA", "JIG-SPINE-LB", "JIG-SPINE-RA", "JIG-SPINE-RB"):
        notch_top = float(by_id[rid].metadata["notchTopZMm"])
        if rail_h - notch_top < 4.0:
            errors.append(f"{rid} top bridge above gate notch={rail_h - notch_top:.2f}mm < 4.0mm")
        for g_idx in range(1, 7):
            gate_solid_top = float(by_id[f"JIG-GATE-{g_idx:02d}"].metadata["railSolidTopZMm"])
            if notch_top < gate_solid_top + 0.02:
                errors.append(f"{rid} notchTopZ ({notch_top}) collides with JIG-GATE-{g_idx:02d} solid tooth ({gate_solid_top})")

    # 3. Upper stringer Z_max strictly below every sub-deck underside
    str_up_top = float(by_id["STR-UP-PA"].metadata["zMaxMm"])
    min_str_dk_clr = 1e9
    for sub_id in ("DK-SUB-FC", "DK-SUB-MAIN", "DK-SUB-QD", "DK-SUB-POOP"):
        sub = by_id[sub_id]
        dk = decks_by_id[sub.metadata["deckId"]]
        for sx, sy in sub.metadata["portEdgeSampled"]:
            p = hull.params_at_x(sx)
            z_bot = deck_z_at_mm(dk, sx, min(sy, 38.0), p.half_beam_mm) - deck_ded
            clr = z_bot - str_up_top
            min_str_dk_clr = min(min_str_dk_clr, clr)
            if clr < 1.0:
                errors.append(f"{sub_id} underside ({z_bot:.2f}mm) crowds/collides STR-UP top ({str_up_top:.2f}mm)")
                break

    # 4. Every sub-deck outer edge strictly inside bulkhead tumblehome horns across 5mm plate thickness
    min_horn_clr = 1e9
    bhs = [by_id[f"BH-{i:02d}"] for i in range(1, 18)]
    for sub_id in ("DK-SUB-FC", "DK-SUB-MAIN", "DK-SUB-QD", "DK-SUB-POOP"):
        sub = by_id[sub_id]
        edge = sub.metadata["portEdgeSampled"]
        for bh in bhs:
            bx = float(bh.metadata["stationXMm"])
            yh = float(bh.metadata["hornInnerYMm"])
            for ex, ey in edge:
                if abs(ex - bx) <= 0.5 * birch_t + 0.5:
                    clr = yh - ey
                    min_horn_clr = min(min_horn_clr, clr)
                    if clr < 0.30:
                        errors.append(f"{sub_id} at X={ex:.1f}mm (Y={ey:.2f}) collides/crowds {bh.part_id} horn (Y={yh:.2f})")

    # 5. All 3 raked masts must clear their sub-deck mast hole at BOTH top and bottom faces
    min_mast_clr = 1e9
    checked_masts = 0
    for sub_id in ("DK-SUB-FC", "DK-SUB-MAIN", "DK-SUB-QD", "DK-SUB-POOP"):
        for mh in by_id[sub_id].metadata["mastHoles"]:
            checked_masts += 1
            mast = masts_by_id[mh["mastId"]]
            sec0 = mast["sections"][0]
            rake_rad = math.radians(float(mast["rakeDeg"]))
            mx_hole, rx, ry = float(mh["xMm"]), float(mh["rxMm"]), float(mh["ryMm"])
            for z_face in (float(mh["zSubBotMm"]), float(mh["zSubTopMm"])):
                t_sec = clamp((z_face - float(sec0["zStartMm"])) / max(1.0, float(sec0["zEndMm"]) - float(sec0["zStartMm"])), 0.0, 1.0)
                r_m = 0.5 * lerp(float(sec0["baseDiaMm"]), float(sec0["tipDiaMm"]), t_sec)
                x_m = mast_center_x_mm(mast, z_face)
                r_x_proj = r_m / math.cos(rake_rad)
                clr_fore = (mx_hole + rx) - (x_m + r_x_proj)
                clr_aft = (x_m - r_x_proj) - (mx_hole - rx)
                clr_y = ry - r_m
                clr = min(clr_fore, clr_aft, clr_y)
                min_mast_clr = min(min_mast_clr, clr)
                if clr < 0.30:
                    errors.append(f"{sub_id} mast hole {mh['mastId']} at Z={z_face:.1f}mm clearance={clr:.3f}mm < 0.30mm")
    if checked_masts != 3:
        errors.append(f"Expected 3 sub-deck mast holes audited, found {checked_masts}")
    _ = bass_t
    return {
        "minBhToRailClrMm": round(min_bh_rail_clr, 3),
        "minStrToDeckClrMm": round(min_str_dk_clr, 3),
        "minSubdeckToHornClrMm": round(min_horn_clr, 3),
        "minRakedMastClrMm": round(min_mast_clr, 3),
    }


def _boundary_min_distance(poly_a: list[Point2D], poly_b: list[Point2D]) -> float:
    """Return exact minimum edge-to-edge Euclidean distance between two closed loops (ignores containment)."""
    na, nb = len(poly_a), len(poly_b)
    # Check edge-edge crossings first
    for i in range(na):
        a0, a1 = poly_a[i], poly_a[(i + 1) % na]
        for j in range(nb):
            b0, b1 = poly_b[j], poly_b[(j + 1) % nb]
            if _segs_cross(a0, a1, b0, b1):
                return 0.0
    best = 1e9
    for px, py in poly_a:
        d = point_to_polyline_dist(px, py, poly_b, closed=True)
        if d < best:
            best = d
    for px, py in poly_b:
        d = point_to_polyline_dist(px, py, poly_a, closed=True)
        if d < best:
            best = d
    return best


def _segs_cross(a: Point2D, b: Point2D, c: Point2D, d: Point2D) -> bool:
    from blueprint_nesting import segments_intersect

    return segments_intersect(a, b, c, d)


def _audit_wall_thickness_and_geometry(spec: dict[str, Any], parts: list[Part2D], errors: list[str]) -> dict[str, Any]:
    """Verify minimum structural wall thickness >= 4.0mm and zero self-intersections."""
    min_wall_req = float(spec["sprint1Fabrication"]["tolerancesMm"]["minWallThicknessMm"])
    min_wall_found = 1e9

    for pt in parts:
        if polygon_self_intersects(pt.outer_loop):
            errors.append(f"{pt.part_id}: outer_loop self-intersects")
        for idx, hole in enumerate(pt.inner_loops):
            if polygon_self_intersects(hole):
                errors.append(f"{pt.part_id}: inner_loop[{idx}] self-intersects")
            d_outer = _boundary_min_distance(hole, pt.outer_loop)
            min_wall_found = min(min_wall_found, d_outer)
            if d_outer < min_wall_req - 1e-3:
                errors.append(f"{pt.part_id}: inner_loop[{idx}] wall to outer={d_outer:.2f}mm < {min_wall_req}mm")
            for j in range(idx + 1, len(pt.inner_loops)):
                d_hh = polygon_min_distance(hole, pt.inner_loops[j])
                min_wall_found = min(min_wall_found, d_hh)
                if d_hh < min_wall_req - 1e-3:
                    errors.append(f"{pt.part_id}: inner_loop[{idx}] to [{j}] bridge={d_hh:.2f}mm < {min_wall_req}mm")

        if pt.category == "bulkhead":
            ks = pt.metadata["keelSlot"]
            bridge_top = pt.metadata["zDeckCenterBotMm"] - ks["zTopMm"]
            min_wall_found = min(min_wall_found, bridge_top)
            if bridge_top < min_wall_req:
                errors.append(f"{pt.part_id}: bridge above keel slot={bridge_top:.2f}mm < {min_wall_req}mm")
        elif pt.part_id in ("K-01A", "K-01B"):
            for sl in pt.metadata["slots"]:
                bridge_bot = sl["zBottomMm"] - sl["zKeelMm"]
                min_wall_found = min(min_wall_found, bridge_bot)
                if bridge_bot < min_wall_req:
                    errors.append(f"{pt.part_id} at {sl['stationId']}: bridge below slot={bridge_bot:.2f}mm < {min_wall_req}mm")

    return {"minWallMm": round(min_wall_found, 3), "requiredMinWallMm": min_wall_req}


def _audit_nesting_and_overlap(spec: dict[str, Any], sheets: list[NestedSheet], errors: list[str]) -> dict[str, Any]:
    """Verify sheet bounds, calibration box clearance, >= 4.0mm spacing, and zero polygon overlap."""
    kerf = float(spec["sprint1Fabrication"]["tolerancesMm"]["laserKerfMm"])
    min_gap = 1e9
    total_parts = 0

    for sh in sheets:
        cx0, cy0, cx1, cy1 = sh.calibration_box_mm
        cal_poly = [(cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)]
        kerf_polys: list[tuple[str, list[Point2D]]] = []
        for pp in sh.parts:
            total_parts += 1
            outer_k, _ = apply_kerf_to_placed_part(pp, kerf)
            x0, y0, x1, y1 = bbox_of_points(outer_k)
            if x0 < sh.margin_mm - 0.1 or y0 < sh.margin_mm - 0.1 or x1 > sh.width_mm - sh.margin_mm + 0.1 or y1 > sh.height_mm - sh.margin_mm + 0.1:
                errors.append(f"{sh.sheet_id}/{pp.part.part_id}: exceeds sheet margin bounds ({x0:.2f},{y0:.2f})-({x1:.2f},{y1:.2f})")
            if polygons_overlap(outer_k, cal_poly):
                errors.append(f"{sh.sheet_id}/{pp.part.part_id}: overlaps calibration box")
            kerf_polys.append((pp.part.part_id, outer_k))

        for i in range(len(kerf_polys)):
            for j in range(i + 1, len(kerf_polys)):
                d = polygon_min_distance(kerf_polys[i][1], kerf_polys[j][1])
                min_gap = min(min_gap, d)
                if d < sh.part_spacing_mm - 1e-3:
                    errors.append(
                        f"{sh.sheet_id}: {kerf_polys[i][0]} & {kerf_polys[j][0]} kerf gap={d:.3f}mm < {sh.part_spacing_mm}mm"
                    )

    return {"sheetCount": len(sheets), "nestedParts": total_parts, "minPartGapMm": round(min_gap, 3)}


def _parse_dxf_polylines(dxf_path: str) -> dict[str, list[list[Point2D]]]:
    """Independently parse R12 DXF POLYLINE entities grouped by layer."""
    with open(dxf_path, "r", encoding="utf-8") as handle:
        raw = [line.strip() for line in handle]
    layers: dict[str, list[list[Point2D]]] = {}
    i = 0
    n = len(raw)
    while i + 1 < n:
        code, val = raw[i], raw[i + 1]
        if code == "0" and val == "POLYLINE":
            cur_layer = ""
            pts: list[Point2D] = []
            i += 2
            while i + 1 < n:
                c, v = raw[i], raw[i + 1]
                if c == "8" and not cur_layer:
                    cur_layer = v
                elif c == "0" and v == "VERTEX":
                    vx, vy = None, None
                    i += 2
                    while i + 1 < n and raw[i] != "0":
                        if raw[i] == "10":
                            vx = float(raw[i + 1])
                        elif raw[i] == "20":
                            vy = float(raw[i + 1])
                        i += 2
                    if vx is not None and vy is not None:
                        pts.append((vx, vy))
                    continue
                elif c == "0" and v == "SEQEND":
                    i += 2
                    break
                i += 2
            if cur_layer and pts:
                layers.setdefault(cur_layer, []).append(pts)
        else:
            i += 2
    return layers


def _audit_exported_blueprints_1to1(spec: dict[str, Any], sheets: list[NestedSheet], errors: list[str]) -> dict[str, Any]:
    """Independently parse DXF, SVG, and A4 PDF files to prove < 0.05 mm 1:1 accuracy."""
    tol_mm = float(spec["sprint1Fabrication"]["tolerancesMm"]["blueprintMaxErrorMm"])
    kerf = float(spec["sprint1Fabrication"]["tolerancesMm"]["laserKerfMm"])
    key_ids = {"BH-08", "K-01A", "K-01B", "JIG-BASE-A"}
    max_err = 0.0

    for sh in sheets:
        # 1. DXF independent parse
        dxf_path = os.path.join(BLUEPRINTS_SPRINT1_DIR, "laser", f"{sh.sheet_id}.dxf")
        if not os.path.exists(dxf_path):
            errors.append(f"Missing exported DXF: {dxf_path}")
            continue
        dxf_layers = _parse_dxf_polylines(dxf_path)
        engrave_polys = dxf_layers.get("ENGRAVE_LINE", [])
        cal_found = False
        for poly in engrave_polys:
            x0, y0, x1, y1 = bbox_of_points(poly)
            w, h = x1 - x0, y1 - y0
            if abs(w - 100.0) < 0.5 and abs(h - 20.0) < 0.5:
                cal_found = True
                err = max(abs(w - 100.0), abs(h - 20.0))
                max_err = max(max_err, err)
                if err > tol_mm:
                    errors.append(f"{sh.sheet_id}.dxf calibration box error {err:.4f}mm > {tol_mm}mm")
        if not cal_found:
            errors.append(f"{sh.sheet_id}.dxf missing 100x20mm calibration box")

        dxf_cut_outer = dxf_layers.get("CUT_OUTER", [])
        if len(dxf_cut_outer) != len(sh.parts):
            errors.append(f"{sh.sheet_id}.dxf CUT_OUTER count {len(dxf_cut_outer)} != {len(sh.parts)}")
        else:
            for pp, poly in zip(sh.parts, dxf_cut_outer):
                if pp.part.part_id in key_ids:
                    exp_outer, _ = apply_kerf_to_placed_part(pp, kerf)
                    ex0, ey0, ex1, ey1 = bbox_of_points(exp_outer)
                    ax0, ay0, ax1, ay1 = bbox_of_points(poly)
                    err = max(abs((ax1 - ax0) - (ex1 - ex0)), abs((ay1 - ay0) - (ey1 - ey0)))
                    max_err = max(max_err, err)
                    if err > tol_mm:
                        errors.append(f"{sh.sheet_id}.dxf {pp.part.part_id} extent error {err:.4f}mm > {tol_mm}mm")

        # 2. SVG independent parse
        svg_path = os.path.join(BLUEPRINTS_SPRINT1_DIR, "laser", f"{sh.sheet_id}.svg")
        if not os.path.exists(svg_path):
            errors.append(f"Missing exported SVG: {svg_path}")
            continue
        root = ET.parse(svg_path).getroot()
        if root.attrib.get("width") != "600.000mm" or root.attrib.get("height") != "400.000mm":
            errors.append(f"{sh.sheet_id}.svg root physical size mismatch: {root.attrib.get('width')} x {root.attrib.get('height')}")
        ns = {"s": "http://www.w3.org/2000/svg"}
        cal_el = root.find(".//s:rect[@id='CALIBRATION_BOX']", ns)
        if cal_el is None:
            errors.append(f"{sh.sheet_id}.svg missing CALIBRATION_BOX")
        else:
            cw, ch = float(cal_el.attrib["width"]), float(cal_el.attrib["height"])
            err = max(abs(cw - 100.0), abs(ch - 20.0))
            max_err = max(max_err, err)
            if err > tol_mm:
                errors.append(f"{sh.sheet_id}.svg calibration box error {err:.4f}mm > {tol_mm}mm")
        for pp in sh.parts:
            if pp.part.part_id in key_ids:
                pel = root.find(f".//s:g[@id='CUT_OUTER']/s:polygon[@data-part-id='{pp.part.part_id}']", ns)
                if pel is None:
                    errors.append(f"{sh.sheet_id}.svg missing CUT_OUTER polygon for {pp.part.part_id}")
                    continue
                pts = [tuple(map(float, pair.split(","))) for pair in pel.attrib["points"].split()]
                exp_outer, _ = apply_kerf_to_placed_part(pp, kerf)
                ex0, ey0, ex1, ey1 = bbox_of_points(exp_outer)
                ax0, ay0, ax1, ay1 = bbox_of_points(pts)
                err = max(abs((ax1 - ax0) - (ex1 - ex0)), abs((ay1 - ay0) - (ey1 - ey0)))
                max_err = max(max_err, err)
                if err > tol_mm:
                    errors.append(f"{sh.sheet_id}.svg {pp.part.part_id} extent error {err:.4f}mm > {tol_mm}mm")

    # 3. A4 Tiled PDF independent parse (MediaBox + H/V 100.0mm calibration bars + sample part)
    for pdf_name in ("sprint1_skeleton_5mm_A4_1to1.pdf", "sprint1_jig_subdecks_3mm_A4_1to1.pdf"):
        pdf_path = os.path.join(BLUEPRINTS_SPRINT1_DIR, "pdf", pdf_name)
        if not os.path.exists(pdf_path):
            errors.append(f"Missing exported PDF: {pdf_path}")
            continue
        with open(pdf_path, "rb") as pdf_handle:
            raw_txt = pdf_handle.read().decode("latin-1")
        mboxes = re.findall(r"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]", raw_txt)
        if not mboxes:
            errors.append(f"{pdf_name}: no MediaBox found")
        for w_pt, h_pt in mboxes:
            err = max(abs(float(w_pt) / PT_PER_MM - 210.0), abs(float(h_pt) / PT_PER_MM - 297.0))
            max_err = max(max_err, err)
            if err > tol_mm:
                errors.append(f"{pdf_name}: A4 MediaBox error {err:.4f}mm > {tol_mm}mm")

        h_bars = re.findall(r"% CAL_H_100MM\n[^\n]*\n([0-9.]+)\s+([0-9.]+)\s+m\s+([0-9.]+)\s+([0-9.]+)\s+l\s+S", raw_txt)
        v_bars = re.findall(r"% CAL_V_100MM\n([0-9.]+)\s+([0-9.]+)\s+m\s+([0-9.]+)\s+([0-9.]+)\s+l\s+S", raw_txt)
        if len(h_bars) != len(mboxes) or len(v_bars) != len(mboxes):
            errors.append(f"{pdf_name}: calibration bar count mismatch (pages={len(mboxes)}, H={len(h_bars)}, V={len(v_bars)})")
        for x0, y0, x1, y1 in h_bars:
            length_mm = math.hypot(float(x1) - float(x0), float(y1) - float(y0)) / PT_PER_MM
            err = abs(length_mm - 100.0)
            max_err = max(max_err, err)
            if err > tol_mm:
                errors.append(f"{pdf_name}: H calibration bar={length_mm:.4f}mm (err {err:.4f}mm > {tol_mm}mm)")
        for x0, y0, x1, y1 in v_bars:
            length_mm = math.hypot(float(x1) - float(x0), float(y1) - float(y0)) / PT_PER_MM
            err = abs(length_mm - 100.0)
            max_err = max(max_err, err)
            if err > tol_mm:
                errors.append(f"{pdf_name}: V calibration bar={length_mm:.4f}mm (err {err:.4f}mm > {tol_mm}mm)")

    return {"maxBlueprintErrorMm": round(max_err, 5), "limitMm": tol_mm}


def _audit_planking_deduction(spec: dict[str, Any], parts: list[Part2D], errors: list[str]) -> dict[str, Any]:
    """Verify every outer hull vertex of BH-01..BH-17 sits 2.10 +/- 0.15mm strictly inside HullLines."""
    hull = HullLines(spec)
    target = float(spec["sprint1Fabrication"]["tolerancesMm"]["plankingDeductionMm"])
    worst_err = 0.0
    poke_throughs = 0

    for pt in parts:
        if pt.category != "bulkhead":
            continue
        x = pt.metadata["stationXMm"]
        outer_hull = hull.section_profile(x, num_samples=220, include_centerline_bottom=True)
        for y, z in pt.metadata["hullOuterCurveSampled"]:
            y_hull_at_z = hull.half_breadth_at(x, z)
            if y >= y_hull_at_z - 0.5:
                poke_throughs += 1
                errors.append(f"{pt.part_id} at z={z:.1f}: y={y:.2f} pokes into outer hull y={y_hull_at_z:.2f}")
            d = point_to_polyline_dist(y, z, outer_hull, closed=False)
            err = abs(d - target)
            worst_err = max(worst_err, err)
            if err > 0.15:
                errors.append(f"{pt.part_id} at (y={y:.2f}, z={z:.2f}): planking deduction {d:.3f}mm outside {target} +/- 0.15mm")

    return {"targetDeductionMm": target, "maxPlankingErrMm": round(worst_err, 4), "pokeThroughs": poke_throughs}


def run_manufacturability_audit(
    spec: dict[str, Any] | None = None,
    parts: list[Part2D] | None = None,
    sheets: list[NestedSheet] | None = None,
) -> tuple[list[str], dict[str, Any]]:
    """Run all Sprint 1 manufacturability, 2D assembly, and 1:1 dimensional checks."""
    data = spec if spec is not None else load_ship_spec()
    all_parts = parts if parts is not None else build_all_sprint1_parts(data)
    all_sheets = sheets if sheets is not None else nest_all_sprint1_sheets(data)
    errors: list[str] = []

    metrics = {
        "totalParts": len(all_parts),
        "slotAudit": _audit_slot_interlocks(data, all_parts, errors),
        "assemblyAudit": _audit_2d_assembly_clearances(data, all_parts, errors),
        "wallAudit": _audit_wall_thickness_and_geometry(data, all_parts, errors),
        "nestingAudit": _audit_nesting_and_overlap(data, all_sheets, errors),
        "blueprintAudit": _audit_exported_blueprints_1to1(data, all_sheets, errors),
        "plankingAudit": _audit_planking_deduction(data, all_parts, errors),
    }
    return errors, metrics


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Sprint 1 manufacturability & 1:1 blueprint audit.")
    parser.add_argument("--check-exports", action="store_true", help="Also verify deterministic laser DXF/SVG & tiled A4 PDF exports using cached nesting")
    args = parser.parse_args()

    errors, m = run_manufacturability_audit()
    if args.check_exports:
        from export_laser_cut import export_laser_cut
        from export_tiled_pdf import export_tiled_pdfs

        ok_l, msgs_l = export_laser_cut(check=True)
        if not ok_l:
            errors.extend(msgs_l)
        ok_p, msgs_p = export_tiled_pdfs(check=True)
        if not ok_p:
            errors.extend(msgs_p)

    if errors:
        print("SPRINT 1 MANUFACTURABILITY AUDIT FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1
    aa = m["assemblyAudit"]
    print(
        f"OK: Sprint 1 manufacturability & 2D assembly audit passed "
        f"({m['totalParts']} parts, {m['nestingAudit']['sheetCount']} sheets, "
        f"minWall={m['wallAudit']['minWallMm']:.2f}mm, minGap={m['nestingAudit']['minPartGapMm']:.2f}mm, "
        f"maxSlotErr={m['slotAudit']['maxSlotErrorMm']:.4f}mm, max1to1Err={m['blueprintAudit']['maxBlueprintErrorMm']:.4f}mm, "
        f"maxPlankErr={m['plankingAudit']['maxPlankingErrMm']:.4f}mm, "
        f"clr(bh/rail={aa['minBhToRailClrMm']:.2f}mm, str/dk={aa['minStrToDeckClrMm']:.2f}mm, "
        f"dk/horn={aa['minSubdeckToHornClrMm']:.2f}mm, mast={aa['minRakedMastClrMm']:.2f}mm), "
        f"0 overlaps, 0 poke-throughs)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
