"""
Automated Sprint 2 Planking Continuity, 100% Part-ID <-> BOM Mapping, and
1.0 mm Pearwood Laser + 1:1 A4 PDF Manufacturability Audit Guardrail.

Runs purely in Python (no Blender required; executes in GitHub Actions CI) and enforces:
  1. Plank Continuity & Butt-on-Bulkhead Audit:
     - 100% of hull 2nd-planking butts & deck butts land within <= 0.05 mm of a bulkhead/beam X
     - Adjacent strakes staggered by >= 2 stations/beams (zero aligned seams)
     - Minimum tapered hull strake width >= 2.2 mm (and <= nominal strip width) across BH-01..BH-17
  2. 100% Part-ID <-> BOM Mapping Audit:
     - Every Part ID in `blueprints/sprint2/parts_manifest.json` maps to a valid row in `sprint2_bom.csv`
     - Every BOM row has positive net & recommended quantities and is referenced by >= 1 Part ID
  3. 1mm Pearwood Laser & A4 PDF Manufacturability Audit:
     - Exact kerf sign (+0.06 mm outer / -0.06 mm inner), 0 self-intersections, 0 overlaps
     - >= 3.0 mm post-kerf inter-part clearance inside 300x200 mm usable margin
     - Independent 1:1 DXF/SVG/PDF parse proving dimensional error < 0.05 mm
     - Deterministic `--check-exports` regeneration across all 12 Sprint 2 blueprint files
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(ROOT, "blender")
SCRIPTS_DIR = os.path.join(ROOT, "scripts")
for _p in (BLENDER_DIR, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from blueprint_nesting import (
    NestedSheet,
    apply_kerf_to_placed_part,
    polygon_min_distance,
    polygon_self_intersects,
    polygons_overlap,
)
from check_sprint1_manufacturability import PT_PER_MM, _parse_dxf_polylines
from ship_spec import BLUEPRINTS_SPRINT2_DIR, load_ship_spec
from skeleton_parts import Point2D, bbox_of_points, offset_polygon, rect_loop
from sprint2_parts import (
    nest_sprint2_pearwood_sheets,
    solve_deck_planking,
    solve_hull_planking,
)


def _audit_planking_and_butts(spec: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    """Audit hull first/second planking widths, 4-butt bulkhead alignment, and deck butt stagger."""
    hp = solve_hull_planking(spec)
    dp = solve_deck_planking(spec)
    plk_cfg = spec["sprint2HullAndFittings"]["doubleHullPlankingMm"]
    station_xs = [float(s["xMm"]) for s in spec["hullLines"]["stations"]]
    tol_butt = float(plk_cfg["secondPlanking"]["buttToleranceMm"])
    min_stagger = int(plk_cfg["secondPlanking"]["minAdjacentStaggerStations"])

    for key in ("firstPlanking", "secondPlanking"):
        layer = hp[key]
        if layer["computedMinWidthMm"] < float(layer["minAllowedWidthMm"]) - 1e-6:
            errors.append(f"{key}: min tapered width {layer['computedMinWidthMm']}mm < {layer['minAllowedWidthMm']}mm")
        if layer["computedMaxWidthMm"] > float(layer["nominalWidthMm"]) + 1e-6:
            errors.append(f"{key}: max tapered width {layer['computedMaxWidthMm']}mm > stock {layer['nominalWidthMm']}mm")

    # Hull 2nd planking 4-butt alignment & >= 2-station adjacent stagger
    butts = hp["secondPlanking"]["strakeButts"]
    max_hull_butt_err = 0.0
    min_hull_stagger = 99
    for idx, sb in enumerate(butts):
        for bx in sb["buttXMm"]:
            d_min = min(abs(bx - sx) for sx in station_xs)
            max_hull_butt_err = max(max_hull_butt_err, d_min)
            if d_min > tol_butt:
                errors.append(f"{sb['strakeId']}: butt at X={bx}mm misses bulkhead center by {d_min:.4f}mm > {tol_butt}mm")
        if idx > 0:
            prev_idxs = butts[idx - 1]["buttStationIndices"]
            for a in sb["buttStationIndices"]:
                for b in prev_idxs:
                    min_hull_stagger = min(min_hull_stagger, abs(a - b))
    if min_hull_stagger < min_stagger:
        errors.append(f"Hull 2nd planking adjacent butt stagger={min_hull_stagger} < {min_stagger} stations")

    # Deck planking butt-on-beam alignment & >= 2 support stagger across all 5 decks
    max_deck_butt_err = 0.0
    min_deck_stagger = 99
    for dk in dp["decks"]:
        sup_xs = dk["supportBeamsXMm"]
        sbs = dk["strakeButts"]
        for idx, sb in enumerate(sbs):
            for bx in sb["buttXMm"]:
                d_min = min(abs(bx - sx) for sx in sup_xs)
                max_deck_butt_err = max(max_deck_butt_err, d_min)
                if d_min > tol_butt:
                    errors.append(f"{dk['deckId']} plank {sb['plankIndex']}: butt X={bx}mm misses beam by {d_min:.4f}mm")
            if idx > 0 and len(sup_xs) >= 3:
                prev_idxs = sbs[idx - 1]["buttSupportIndices"]
                for a in sb["buttSupportIndices"]:
                    for b in prev_idxs:
                        min_deck_stagger = min(min_deck_stagger, abs(a - b))
    if min_deck_stagger < min_stagger:
        errors.append(f"Deck planking adjacent butt stagger={min_deck_stagger} < {min_stagger} beams")

    return {
        "hull1MinW": hp["firstPlanking"]["computedMinWidthMm"],
        "hull2MinW": hp["secondPlanking"]["computedMinWidthMm"],
        "maxHullButtErrMm": round(max_hull_butt_err, 5),
        "minHullStagger": min_hull_stagger,
        "maxDeckButtErrMm": round(max_deck_butt_err, 5),
        "minDeckStagger": min_deck_stagger,
    }


def _audit_bom_mapping(errors: list[str]) -> dict[str, Any]:
    """Verify 100% Part-ID <-> BOM mapping between parts_manifest.json and sprint2_bom.csv."""
    manifest_path = os.path.join(BLUEPRINTS_SPRINT2_DIR, "parts_manifest.json")
    bom_path = os.path.join(BLUEPRINTS_SPRINT2_DIR, "sprint2_bom.csv")
    if not os.path.exists(manifest_path):
        errors.append(f"Missing Sprint 2 manifest: {manifest_path}")
        return {"partCount": 0, "bomCount": 0}
    if not os.path.exists(bom_path):
        errors.append(f"Missing Sprint 2 BOM CSV: {bom_path}")
        return {"partCount": 0, "bomCount": 0}

    with open(manifest_path, "r", encoding="utf-8") as mh:
        manifest = json.load(mh)
    bom_by_id: dict[str, dict[str, Any]] = {}
    with open(bom_path, "r", encoding="utf-8", newline="") as bh:
        for row in csv.DictReader(bh):
            iid = row["item_id"].strip()
            net_q = float(row["net_qty"])
            rec_q = float(row["recommended_qty_with_spare"])
            if net_q <= 0 or rec_q < net_q:
                errors.append(f"BOM {iid} has invalid quantities net={net_q}, rec={rec_q}")
            bom_by_id[iid] = row

    used_bom_ids: set[str] = set()
    seen_part_ids: set[str] = set()
    for p in manifest["parts"]:
        pid = str(p["partId"])
        if pid in seen_part_ids:
            errors.append(f"Duplicate Sprint 2 Part ID in manifest: {pid}")
        seen_part_ids.add(pid)
        bid = str(p.get("bomItemId", ""))
        if bid not in bom_by_id:
            errors.append(f"Part ID `{pid}` maps to unknown BOM ID `{bid}`")
        else:
            used_bom_ids.add(bid)

    unused = sorted(set(bom_by_id.keys()) - used_bom_ids)
    if unused:
        errors.append(f"Unreferenced Sprint 2 BOM rows: {unused}")
    return {"partCount": len(seen_part_ids), "bomCount": len(bom_by_id)}


def _aabb_close(a: tuple[float, float, float, float], b: tuple[float, float, float, float], pad: float) -> bool:
    return not (a[2] + pad < b[0] or b[2] + pad < a[0] or a[3] + pad < b[1] or b[3] + pad < a[1])


def _audit_pearwood_nesting_and_kerf(spec: dict[str, Any], sheets: list[NestedSheet], errors: list[str]) -> dict[str, Any]:
    """Audit kerf offset sign, zero self-intersections, zero overlaps & >= 3.0mm clearance on 300x200mm sheets."""
    pw_cfg = spec["sprint2HullAndFittings"]["pearwoodSheet1mm"]
    kerf = float(pw_cfg["laserKerfMm"])
    spacing = float(pw_cfg["partSpacingMm"])
    margin = float(pw_cfg["borderMarginMm"])

    # Exact kerf sign check on reference 20x15mm rectangle
    ref = rect_loop(0.0, 0.0, 20.0, 15.0)
    ok_bb = bbox_of_points(offset_polygon(ref, +0.5 * kerf))
    ik_bb = bbox_of_points(offset_polygon(ref, -0.5 * kerf))
    if abs((ok_bb[2] - ok_bb[0]) - (20.0 + kerf)) > 1e-4 or abs((ik_bb[2] - ik_bb[0]) - (20.0 - kerf)) > 1e-4:
        errors.append("Pearwood kerf compensation sign/magnitude check failed")

    min_gap = 1e9
    total_parts = 0
    for sh in sheets:
        cx0, cy0, cx1, cy1 = sh.calibration_box_mm
        cal_poly = [(cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)]
        kerf_items: list[tuple[str, list[Point2D], tuple[float, float, float, float]]] = []
        for pp in sh.parts:
            total_parts += 1
            if polygon_self_intersects(pp.part.outer_loop):
                errors.append(f"{pp.part.part_id}: outer_loop self-intersects")
            for idx, hole in enumerate(pp.part.inner_loops):
                if polygon_self_intersects(hole):
                    errors.append(f"{pp.part.part_id}: inner_loop[{idx}] self-intersects")
            outer_k, _ = apply_kerf_to_placed_part(pp, kerf)
            bb = bbox_of_points(outer_k)
            if bb[0] < margin - 0.1 or bb[1] < margin - 0.1 or bb[2] > sh.width_mm - margin + 0.1 or bb[3] > sh.height_mm - margin + 0.1:
                errors.append(f"{sh.sheet_id}/{pp.part.part_id}: exceeds 300x200mm margin bounds")
            if polygons_overlap(outer_k, cal_poly):
                errors.append(f"{sh.sheet_id}/{pp.part.part_id}: overlaps calibration box")
            kerf_items.append((pp.part.part_id, outer_k, bb))

        # AABB-prefiltered exact pairwise polygon distance check
        n = len(kerf_items)
        for i in range(n):
            ida, pa, bba = kerf_items[i]
            for j in range(i + 1, n):
                idb, pb, bbb = kerf_items[j]
                if not _aabb_close(bba, bbb, spacing + 2.0):
                    continue
                d = polygon_min_distance(pa, pb)
                min_gap = min(min_gap, d)
                if d < spacing - 1e-3:
                    errors.append(f"{sh.sheet_id}: {ida} & {idb} kerf gap={d:.3f}mm < {spacing}mm")

    return {"sheetCount": len(sheets), "nestedParts": total_parts, "minGapMm": round(min_gap, 3)}


def _audit_sprint2_exports_1to1(spec: dict[str, Any], sheets: list[NestedSheet], errors: list[str]) -> dict[str, Any]:
    """Independently parse Sprint 2 DXF, SVG, and A4 PDF files proving < 0.05 mm 1:1 accuracy."""
    tol_mm = float(spec["manufacturing"]["tolerancesMm"]["blueprintMaxError"])
    max_err = 0.0

    for sh in sheets:
        dxf_path = os.path.join(BLUEPRINTS_SPRINT2_DIR, "laser", f"{sh.sheet_id}.dxf")
        svg_path = os.path.join(BLUEPRINTS_SPRINT2_DIR, "laser", f"{sh.sheet_id}.svg")
        if not os.path.exists(dxf_path) or not os.path.exists(svg_path):
            errors.append(f"Missing Sprint 2 laser files for {sh.sheet_id}")
            continue
        layers = _parse_dxf_polylines(dxf_path)
        if len(layers.get("CUT_OUTER", [])) != len(sh.parts):
            errors.append(f"{sh.sheet_id}.dxf CUT_OUTER count mismatch")
        cal_ok = False
        for poly in layers.get("ENGRAVE_LINE", []):
            x0, y0, x1, y1 = bbox_of_points(poly)
            if abs((x1 - x0) - 100.0) < 0.5 and abs((y1 - y0) - 20.0) < 0.5:
                cal_ok = True
                max_err = max(max_err, abs((x1 - x0) - 100.0), abs((y1 - y0) - 20.0))
        if not cal_ok:
            errors.append(f"{sh.sheet_id}.dxf missing 100x20mm calibration box")

        root = ET.parse(svg_path).getroot()
        if root.attrib.get("width") != "300.000mm" or root.attrib.get("height") != "200.000mm":
            errors.append(f"{sh.sheet_id}.svg root size mismatch: {root.attrib.get('width')} x {root.attrib.get('height')}")
        ns = {"s": "http://www.w3.org/2000/svg"}
        cal_el = root.find(".//s:rect[@id='CALIBRATION_BOX']", ns)
        if cal_el is None:
            errors.append(f"{sh.sheet_id}.svg missing CALIBRATION_BOX")
        else:
            max_err = max(max_err, abs(float(cal_el.attrib["width"]) - 100.0), abs(float(cal_el.attrib["height"]) - 20.0))

    pdf_path = os.path.join(BLUEPRINTS_SPRINT2_DIR, "pdf", "sprint2_details_1mm_A4_1to1.pdf")
    if not os.path.exists(pdf_path):
        errors.append(f"Missing Sprint 2 PDF: {pdf_path}")
    else:
        with open(pdf_path, "rb") as ph:
            raw = ph.read().decode("latin-1")
        mboxes = re.findall(r"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]", raw)
        h_bars = re.findall(r"% CAL_H_100MM\n[^\n]*\n([0-9.]+)\s+([0-9.]+)\s+m\s+([0-9.]+)\s+([0-9.]+)\s+l\s+S", raw)
        v_bars = re.findall(r"% CAL_V_100MM\n([0-9.]+)\s+([0-9.]+)\s+m\s+([0-9.]+)\s+([0-9.]+)\s+l\s+S", raw)
        if not mboxes or len(h_bars) != len(mboxes) or len(v_bars) != len(mboxes):
            errors.append("sprint2_details_1mm_A4_1to1.pdf page/calibration bar count mismatch")
        for w_pt, h_pt in mboxes:
            max_err = max(max_err, abs(float(w_pt) / PT_PER_MM - 210.0), abs(float(h_pt) / PT_PER_MM - 297.0))
        for x0, y0, x1, y1 in h_bars + v_bars:
            max_err = max(max_err, abs(math.hypot(float(x1) - float(x0), float(y1) - float(y0)) / PT_PER_MM - 100.0))

    if max_err > tol_mm:
        errors.append(f"Sprint 2 blueprint 1:1 error {max_err:.4f}mm > {tol_mm}mm")
    return {"max1to1ErrMm": round(max_err, 5), "limitMm": tol_mm}


def run_sprint2_audit(spec: dict[str, Any] | None = None, sheets: list[NestedSheet] | None = None) -> tuple[list[str], dict[str, Any]]:
    """Run all Sprint 2 planking, BOM mapping, and 1mm pearwood manufacturability checks."""
    data = spec if spec is not None else load_ship_spec()
    sh = sheets if sheets is not None else nest_sprint2_pearwood_sheets(data)
    errors: list[str] = []
    metrics = {
        "planking": _audit_planking_and_butts(data, errors),
        "bom": _audit_bom_mapping(errors),
        "pearwood": _audit_pearwood_nesting_and_kerf(data, sh, errors),
        "blueprints": _audit_sprint2_exports_1to1(data, sh, errors),
    }
    return errors, metrics


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Sprint 2 planking, BOM & 1mm pearwood blueprint audit.")
    parser.add_argument("--check-exports", action="store_true", help="Also verify deterministic Sprint 2 blueprint exports")
    args = parser.parse_args()

    errors, m = run_sprint2_audit()
    if args.check_exports:
        from export_sprint2_blueprints import export_sprint2_blueprints

        ok, msgs = export_sprint2_blueprints(check=True)
        if not ok:
            errors.extend(msgs)

    if errors:
        print("SPRINT 2 AUDIT FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    plk, bom, pw, bp = m["planking"], m["bom"], m["pearwood"], m["blueprints"]
    print(
        f"OK: Sprint 2 planking, BOM & 1mm pearwood audit passed "
        f"({pw['nestedParts']} pearwood parts on {pw['sheetCount']}x 300x200mm sheets, minGap={pw['minGapMm']:.2f}mm; "
        f"{bom['partCount']} Part IDs <-> {bom['bomCount']} BOM rows [100%]; "
        f"hullMinW={plk['hull1MinW']:.2f}/{plk['hull2MinW']:.2f}mm, buttErr={plk['maxHullButtErrMm']:.4f}mm, "
        f"stagger={plk['minHullStagger']} stations; max1to1Err={bp['max1to1ErrMm']:.4f}mm, 0 overlaps)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
