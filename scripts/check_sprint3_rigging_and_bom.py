"""
Automated Sprint 3 Rigging Topology, Hardware Bore-Matching, Clearance, Laser Sheet,
Master BOM & Illustrated Build Manual Integrity Guardrail.

Runs purely in Python (no Blender required; executes in GitHub Actions CI) and enforces:
  1. Rigging Topology Connectivity Audit:
     - 100% of standing & running lines connect valid named anchor nodes (0 dangling ends)
     - 0 zero-length lines; 100% of running lines terminate at real named belaying pins (`PIN-*`)
     - Exact 68 belaying pins (46 Sprint 2 bulwark + 22 Sprint 3 mast fife rails)
  2. Cordage-to-Block/Deadeye Bore Matching Audit:
     - 100% of line diameters exist in `specs/bom_rules.json` (`riggingLineDiametersMm`)
     - Every block (`BLK-*`) & deadeye (`DE-*`) referenced by a line satisfies `boreMm >= lineDia * 1.15`
  3. Zero Clipping & Geometric Clearance Audit:
     - 0 stay-vs-square-sail clips in BOTH `full` and `furled` sail modes
     - 0 chainplate-vs-gunport/lid collisions across all 28 guns (explicitly checking GUN-U3 & GUN-U4)
     - Positive spanker-boom vertical clearance over all 3 stern lanterns (`>= 8.0 mm`)
     - All 3 raked lower masts pass concentrically through Sprint 1 sub-decks & Sprint 2 partners
     - Every spar dowel stock diameter `>= maxDiaMm`
  4. Laser Sheet `SHEET-RIG-01` & A4 1:1 PDF Audit:
     - Exact kerf sign (+0.06/-0.06 mm), 0 self-intersections, 0 overlaps, >= 3.0 mm gap, >= 1.5 mm bridge
     - Independent 1:1 DXF/SVG/PDF parse proving dimensional error < 0.05 mm
  5. Master Consolidated BOM (Sprints 1–3) & Build Manual Integrity Audit:
     - 100% Sprint 1 + Sprint 2 + Sprint 3 Part IDs mapped into `MASTER_BOM.csv` & `master_manifest.json`
     - Zero orphan Part IDs, zero unreferenced BOM rows, realistic Taobao CNY total in [500, 900] RMB
     - Every cited file path & Part ID in `docs/BUILD_MANUAL.md` verified to exist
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
from hull_lines import HullLines
from ship_spec import (
    BLUEPRINTS_MASTER_DIR,
    BLUEPRINTS_SPRINT3_DIR,
    DOCS_DIR,
    lerp,
    load_bom_rules,
    load_ship_spec,
    mast_center_x_mm,
)
from skeleton_parts import Point2D, bbox_of_points, offset_polygon, point_to_segment_dist, rect_loop
from sprint3_rigging import (
    build_rigging_topology,
    check_chainplate_vs_gunport_clearances,
    check_mast_subdeck_and_partner_concentricity,
    check_sail_2d_vs_3d_patterns,
    check_stay_vs_sail_clearances,
    check_topmast_deadeye_seating,
    nest_sprint3_rigging_sheet,
    solve_all_sails,
    solve_spar_taper_tables,
)


def _audit_topology_and_bores(spec: dict[str, Any], topo: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    """Audit 100% node connectivity, 0 dangling ends, 68 pins, and bore >= 1.15 * lineDia."""
    bom = load_bom_rules()
    valid_dias = {round(float(d), 3) for d in bom["riggingLineDiametersMm"]}
    min_ratio = float(spec["sprint3RiggingAndSails"]["hardwareLibraryMm"]["minBoreToLineRatio"])

    nodes = topo["nodes"]
    blocks_by_id = {b["id"]: b for b in topo["blocks"]}
    deadeyes_by_id = {d["id"]: d for d in topo["deadeyes"]}
    pins = topo["belayingPins"]
    pin_ids = {p["id"] for p in pins}

    bul_cnt = sum(1 for p in pins if p["mount"] == "bulwark")
    fife_cnt = sum(1 for p in pins if p["mount"] == "fife_rail")
    if bul_cnt != 46 or fife_cnt != 22 or len(pins) != 68:
        errors.append(f"Belaying pin count mismatch: bulwark={bul_cnt}, fife={fife_cnt}, total={len(pins)}")

    min_bore_ratio = 999.0
    standing_cnt, running_cnt = 0, 0
    for ln in topo["lines"]:
        lid = ln["id"]
        if ln["category"] == "standing":
            standing_cnt += 1
        else:
            running_cnt += 1
        for nid in [ln["fromNode"], *ln["viaNodes"], ln["toNode"]]:
            if nid not in nodes:
                errors.append(f"Rigging line `{lid}` references missing anchor node `{nid}`")
        if float(ln["lengthMm"]) <= 0.5:
            errors.append(f"Rigging line `{lid}` has degenerate length {ln['lengthMm']}mm")
        if ln["category"] == "running" and ln["toNode"] not in pin_ids:
            errors.append(f"Running rigging line `{lid}` does not belay to a valid PIN-* node (got `{ln['toNode']}`)")

        dia = round(float(ln["diameterMm"]), 3)
        if dia not in valid_dias:
            errors.append(f"Rigging line `{lid}` diameter {dia}mm missing from bom_rules.json")

        for bid in ln["blockIds"]:
            blk = blocks_by_id.get(bid)
            if blk is None:
                errors.append(f"Rigging line `{lid}` references unknown block `{bid}`")
            else:
                ratio = float(blk["boreMm"]) / max(1e-6, dia)
                min_bore_ratio = min(min_bore_ratio, ratio)
                if ratio < min_ratio - 1e-6:
                    errors.append(f"Block `{bid}` bore {blk['boreMm']}mm too tight for `{lid}` dia {dia}mm (ratio {ratio:.2f} < {min_ratio})")

        for did in ln["deadeyeIds"]:
            de = deadeyes_by_id.get(did)
            if de is None:
                errors.append(f"Rigging line `{lid}` references unknown deadeye `{did}`")
            elif ln["subCategory"] == "lanyard":
                ratio = float(de["boreMm"]) / max(1e-6, dia)
                min_bore_ratio = min(min_bore_ratio, ratio)
                if ratio < min_ratio - 1e-6:
                    errors.append(f"Deadeye `{did}` bore {de['boreMm']}mm too tight for lanyard `{lid}` dia {dia}mm")

    used_pins = {ln["toNode"] for ln in topo["lines"] if ln["category"] == "running"}
    unused_pins = sorted(pin_ids - used_pins)
    if unused_pins:
        errors.append(f"Unused belaying pins with zero running lines attached: {unused_pins}")

    return {
        "standingLines": standing_cnt,
        "runningLines": running_cnt,
        "totalLines": len(topo["lines"]),
        "deadeyes": len(topo["deadeyes"]),
        "blocks": len(topo["blocks"]),
        "pins": len(pins),
        "usedPins": len(used_pins),
        "minBoreRatio": round(min_bore_ratio, 3),
    }


def _audit_clearances_and_spars(
    spec: dict[str, Any],
    hull: HullLines,
    topo: dict[str, Any],
    sails: list[dict[str, Any]],
    errors: list[str],
) -> dict[str, Any]:
    """Audit stay-vs-sail (full & furled), chainplates, boom-vs-lanterns, mast concentricity & dowel stock."""
    min_full, min_furl, sv = check_stay_vs_sail_clearances(spec, topo, sails)
    errors.extend(sv)

    min_cp, cv = check_chainplate_vs_gunport_clearances(spec, hull, topo)
    errors.extend(cv)

    max_tm_err, tmv = check_topmast_deadeye_seating(spec, topo)
    errors.extend(tmv)

    max_pat_err, pv = check_sail_2d_vs_3d_patterns(sails)
    errors.extend(pv)

    max_ecc, ev = check_mast_subdeck_and_partner_concentricity(spec, hull)
    errors.extend(ev)

    # Spanker boom vertical clearance over all 3 stern lanterns (>= 8.0 mm)
    miz = next(m for m in spec["mastsAndSpars"]["masts"] if m.get("spanker"))
    sp = miz["spanker"]
    bx0, bx1 = mast_center_x_mm(miz, float(sp["boomJawsZMm"])) - 5.0, float(sp["boomTipXMm"])
    bz0, bz1 = float(sp["boomJawsZMm"]), float(sp["boomTipZMm"])
    min_lan_clr = 999.0
    for lan in spec["sternCastle"]["lanterns"]:
        lx = float(lan["xMm"])
        if min(bx0, bx1) <= lx <= max(bx0, bx1):
            tb = (lx - bx0) / (bx1 - bx0)
            z_bot = lerp(bz0, bz1, tb) - 0.5 * float(sp["boomDiaMm"])
            clr = z_bot - (float(lan["zBaseMm"]) + float(lan["heightMm"]))
            min_lan_clr = min(min_lan_clr, clr)
            if clr < 8.0:
                errors.append(f"Spanker boom clears {lan['id']} by only {clr:.2f}mm (< 8.0mm)")

    # Verify every spar has valid dowel stock >= maxDiaMm
    spars = solve_spar_taper_tables(spec)
    for sp_item in spars:
        if float(sp_item["dowelStockDiaMm"]) < float(sp_item["maxDiaMm"]) - 1e-6:
            errors.append(f"Spar `{sp_item['id']}` dowel stock {sp_item['dowelStockDiaMm']}mm < maxDia {sp_item['maxDiaMm']}mm")

    if len(sails) != 14:
        errors.append(f"Expected exactly 14 sails, found {len(sails)}")

    return {
        "minStayFullMm": min_full,
        "minStayFurledMm": min_furl,
        "minChainplateMm": min_cp,
        "maxTopmastDeErrMm": max_tm_err,
        "maxSailPatternErrMm": max_pat_err,
        "minBoomLanternMm": round(min_lan_clr, 2),
        "maxMastEccMm": max_ecc,
        "sparCount": len(spars),
        "sailCount": len(sails),
    }


def _min_bridge_of_part(outer: list[Point2D], inners: list[list[Point2D]]) -> float:
    """Return minimum wood bridge (mm) between inner holes and outer perimeter / adjacent holes."""
    if not inners:
        return 99.0
    best = 99.0
    for h_idx, hole in enumerate(inners):
        for px, py in hole:
            for i in range(len(outer)):
                a, b = outer[i], outer[(i + 1) % len(outer)]
                best = min(best, point_to_segment_dist(px, py, a[0], a[1], b[0], b[1]))
        for j_idx in range(h_idx + 1, len(inners)):
            best = min(best, polygon_min_distance(hole, inners[j_idx]))
    return best


def _audit_rigging_sheet_and_pdf(spec: dict[str, Any], sheets: list[NestedSheet], errors: list[str]) -> dict[str, Any]:
    """Audit SHEET-RIG-01 kerf, overlaps, spacing, min wood bridge & 1:1 DXF/SVG/PDF dimensional error."""
    sh_cfg = spec["sprint3RiggingAndSails"]["riggingSheet3mm"]
    kerf = float(sh_cfg["laserKerfMm"])
    spacing = float(sh_cfg["partSpacingMm"])
    margin = float(sh_cfg["borderMarginMm"])
    min_br_req = float(sh_cfg["minBridgeMm"])
    tol_mm = float(spec["manufacturing"]["tolerancesMm"]["blueprintMaxError"])

    ref = rect_loop(0.0, 0.0, 20.0, 15.0)
    ok_bb = bbox_of_points(offset_polygon(ref, +0.5 * kerf))
    ik_bb = bbox_of_points(offset_polygon(ref, -0.5 * kerf))
    if abs((ok_bb[2] - ok_bb[0]) - (20.0 + kerf)) > 1e-4 or abs((ik_bb[2] - ik_bb[0]) - (20.0 - kerf)) > 1e-4:
        errors.append("SHEET-RIG-01 kerf sign/magnitude verification failed")

    if len(sheets) != 1 or sheets[0].sheet_id != "SHEET-RIG-01":
        errors.append(f"Expected exactly 1 sheet `SHEET-RIG-01`, found {[s.sheet_id for s in sheets]}")

    min_gap, min_bridge, max_err = 999.0, 999.0, 0.0
    for sh in sheets:
        cx0, cy0, cx1, cy1 = sh.calibration_box_mm
        cal_poly = [(cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)]
        kerf_items: list[tuple[str, list[Point2D]]] = []
        for pp in sh.parts:
            if polygon_self_intersects(pp.part.outer_loop):
                errors.append(f"{pp.part.part_id}: outer_loop self-intersects")
            for idx, hole in enumerate(pp.part.inner_loops):
                if polygon_self_intersects(hole):
                    errors.append(f"{pp.part.part_id}: inner_loop[{idx}] self-intersects")
            outer_k, inners_k = apply_kerf_to_placed_part(pp, kerf)
            bb = bbox_of_points(outer_k)
            if bb[0] < margin - 0.1 or bb[1] < margin - 0.1 or bb[2] > sh.width_mm - margin + 0.1 or bb[3] > sh.height_mm - margin + 0.1:
                errors.append(f"{sh.sheet_id}/{pp.part.part_id}: exceeds 300x200mm margin")
            if polygons_overlap(outer_k, cal_poly):
                errors.append(f"{sh.sheet_id}/{pp.part.part_id}: overlaps calibration box")
            br = _min_bridge_of_part(outer_k, inners_k)
            if inners_k:
                min_bridge = min(min_bridge, br)
                if br < min_br_req - 1e-3:
                    errors.append(f"{pp.part.part_id}: post-kerf wood bridge {br:.2f}mm < {min_br_req}mm")
            kerf_items.append((pp.part.part_id, outer_k))

        for i in range(len(kerf_items)):
            for j in range(i + 1, len(kerf_items)):
                d = polygon_min_distance(kerf_items[i][1], kerf_items[j][1])
                min_gap = min(min_gap, d)
                if d < spacing - 1e-3:
                    errors.append(f"{sh.sheet_id}: {kerf_items[i][0]} & {kerf_items[j][0]} kerf gap={d:.3f}mm < {spacing}mm")

        # Independent DXF & SVG 1:1 verification
        dxf_p = os.path.join(BLUEPRINTS_SPRINT3_DIR, "laser", f"{sh.sheet_id}.dxf")
        svg_p = os.path.join(BLUEPRINTS_SPRINT3_DIR, "laser", f"{sh.sheet_id}.svg")
        if not os.path.exists(dxf_p) or not os.path.exists(svg_p):
            errors.append(f"Missing laser export files for {sh.sheet_id}")
        else:
            lyrs = _parse_dxf_polylines(dxf_p)
            if len(lyrs.get("CUT_OUTER", [])) != len(sh.parts):
                errors.append(f"{sh.sheet_id}.dxf CUT_OUTER count mismatch")
            root = ET.parse(svg_p).getroot()
            if root.attrib.get("width") != "300.000mm" or root.attrib.get("height") != "200.000mm":
                errors.append(f"{sh.sheet_id}.svg root size mismatch")
            ns = {"s": "http://www.w3.org/2000/svg"}
            cal_el = root.find(".//s:rect[@id='CALIBRATION_BOX']", ns)
            if cal_el is None:
                errors.append(f"{sh.sheet_id}.svg missing CALIBRATION_BOX")
            else:
                max_err = max(max_err, abs(float(cal_el.attrib["width"]) - 100.0), abs(float(cal_el.attrib["height"]) - 20.0))

    # Independent A4 1:1 PDF MediaBox + H/V 100mm calibration bar check
    pdf_p = os.path.join(BLUEPRINTS_SPRINT3_DIR, "pdf", "sprint3_masts_rigging_A4_1to1.pdf")
    if not os.path.exists(pdf_p):
        errors.append(f"Missing Sprint 3 tiled A4 PDF: {pdf_p}")
    else:
        with open(pdf_p, "rb") as ph:
            raw = ph.read().decode("latin-1")
        mboxes = re.findall(r"/MediaBox\s*\[\s*0\s+0\s+([0-9.]+)\s+([0-9.]+)\s*\]", raw)
        h_bars = re.findall(r"% CAL_H_100MM\n[^\n]*\n([0-9.]+)\s+([0-9.]+)\s+m\s+([0-9.]+)\s+([0-9.]+)\s+l\s+S", raw)
        v_bars = re.findall(r"% CAL_V_100MM\n([0-9.]+)\s+([0-9.]+)\s+m\s+([0-9.]+)\s+([0-9.]+)\s+l\s+S", raw)
        if not mboxes or len(h_bars) != len(mboxes) or len(v_bars) != len(mboxes):
            errors.append("sprint3_masts_rigging_A4_1to1.pdf page/calibration bar count mismatch")
        for w_pt, h_pt in mboxes:
            max_err = max(max_err, abs(float(w_pt) / PT_PER_MM - 210.0), abs(float(h_pt) / PT_PER_MM - 297.0))
        for x0, y0, x1, y1 in h_bars + v_bars:
            max_err = max(max_err, abs(math.hypot(float(x1) - float(x0), float(y1) - float(y0)) / PT_PER_MM - 100.0))

    if max_err > tol_mm:
        errors.append(f"Sprint 3 blueprint 1:1 error {max_err:.4f}mm > {tol_mm}mm")

    return {
        "sheetParts": sum(len(s.parts) for s in sheets),
        "minGapMm": round(min_gap, 3),
        "minBridgeMm": round(min_bridge, 3),
        "max1to1ErrMm": round(max_err, 5),
    }


def _audit_master_bom_and_manual(topo: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    """Audit 100% Master BOM (Sprints 1–3) Part-ID mapping and verify all citations in docs/BUILD_MANUAL.md."""
    m_csv = os.path.join(BLUEPRINTS_MASTER_DIR, "MASTER_BOM.csv")
    m_json = os.path.join(BLUEPRINTS_MASTER_DIR, "master_manifest.json")
    manual_p = os.path.join(DOCS_DIR, "BUILD_MANUAL.md")

    for req_p in (m_csv, m_json, manual_p):
        if not os.path.exists(req_p):
            errors.append(f"Missing required Sprint 3 deliverable: {req_p}")
            return {"totalParts": 0, "totalBom": 0, "totalCny": 0.0, "manualCitations": 0}

    with open(m_json, "r", encoding="utf-8") as h:
        man = json.load(h)
    bom_ids: set[str] = set()
    bom_rows_by_id: dict[str, dict[str, str]] = {}
    base_cny = 0.0
    base_bom_cnt = 0
    with open(m_csv, "r", encoding="utf-8", newline="") as h:
        for row in csv.DictReader(h):
            iid = row["item_id"].strip()
            bom_ids.add(iid)
            bom_rows_by_id[iid] = row
            if int(row["sprint"]) in (1, 2, 3):
                base_cny += float(row["est_subtotal_cny"])
                base_bom_cnt += 1
            if float(row["net_qty"]) <= 0 or float(row["recommended_qty_with_spare"]) <= 0:
                errors.append(f"MASTER_BOM {iid} has non-positive quantity")

    # P1-3 Zero Double-Counting Guardrail: 22 fife-rail belaying pins are billed once in BOM-S2-BRASSFIT
    cp_cnt = sum(1 for d in topo["deadeyes"] if d.get("chainplateXMm") is not None and d["role"] in ("lower_channel_deadeye", "backstay_deadeye"))
    cp_row = bom_rows_by_id.get("BOM-S3-CHAINPLATES")
    if cp_row is None or int(round(float(cp_row["net_qty"]))) != cp_cnt:
        errors.append(f"MASTER_BOM BOM-S3-CHAINPLATES net_qty must equal {cp_cnt} (no duplicate fife-rail pins), got {cp_row['net_qty'] if cp_row else None}")

    if base_bom_cnt != 33 or not (500.0 <= base_cny <= 900.0):
        errors.append(f"MASTER_BOM base kit (Sprints 1-3) expected 33 rows in [500, 900] RMB, got {base_bom_cnt} rows / {base_cny:.2f} RMB")
    total_cny = base_cny

    used_boms: set[str] = set()
    all_part_ids: set[str] = set()
    for p in man["parts"]:
        pid = str(p["partId"])
        if pid in all_part_ids:
            errors.append(f"Duplicate Part ID in master_manifest.json: {pid}")
        all_part_ids.add(pid)
        bid = str(p["bomItemId"])
        if pid.startswith("PIN-FIFE-") and bid != "BOM-S2-BRASSFIT":
            errors.append(f"Fife-rail pin `{pid}` must map to BOM-S2-BRASSFIT (no double-count), got `{bid}`")
        if bid not in bom_ids:
            errors.append(f"Master part `{pid}` maps to unknown BOM ID `{bid}`")
        used_boms.add(bid)
        for aux in p.get("auxiliaryBomIds", []):
            if aux in bom_ids:
                used_boms.add(aux)

    unused = sorted(bom_ids - used_boms)
    if unused:
        errors.append(f"Unreferenced rows in MASTER_BOM.csv: {unused}")

    # Verify every file path and explicit Part ID cited in docs/BUILD_MANUAL.md exists!
    with open(manual_p, "r", encoding="utf-8") as h:
        manual_txt = h.read()

    # 1. File paths in backticks or markdown image links
    cited_paths = set(re.findall(r"`((?:blueprints|renders|shared|specs|docs)/[A-Za-z0-9_./-]+)`", manual_txt))
    img_links = re.findall(r"!\[[^\]]*\]\(([^)]+)\)", manual_txt)
    for rel in sorted(cited_paths):
        if not os.path.exists(os.path.join(ROOT, rel)):
            errors.append(f"docs/BUILD_MANUAL.md cites missing file path: `{rel}`")
    for img_rel in img_links:
        resolved = os.path.normpath(os.path.join(DOCS_DIR, img_rel))
        if not os.path.exists(resolved):
            errors.append(f"docs/BUILD_MANUAL.md embeds missing image: `{img_rel}`")

    # 2. Explicit non-wildcard Part IDs in backticks
    id_pat = re.compile(r"`((?:K|BH|STR|JIG|DK|BEAM|PLK|WALE|STN|ORD|FIT|SPR|RIG|BLK|DE|PIN|SAIL)-[A-Z0-9.-]+)`")
    cited_ids = {m for m in id_pat.findall(manual_txt) if "*" not in m and not m.endswith("-")}
    # Exclude valid spec-level hardware type codes & deck/gunport names that aren't individual part IDs
    pin_node_ids = {str(p["id"]) for p in topo["belayingPins"]}
    spec_type_allow = {"DE-5MM", "DE-3.5MM", "BLK-5MM-S/D", "BLK-3.5MM-S/D", "DK-02_weather_deck", "ORD-CHK-L01P-A/B"}
    for cid in sorted(cited_ids):
        if cid in spec_type_allow or cid in pin_node_ids or "/" in cid or cid.startswith("DK-0"):
            continue
        if cid not in all_part_ids:
            errors.append(f"docs/BUILD_MANUAL.md cites unregistered Part ID: `{cid}`")

    return {
        "totalParts": len(all_part_ids),
        "totalBom": len(bom_ids),
        "totalCny": round(total_cny, 2),
        "manualFiles": len(cited_paths) + len(img_links),
        "manualPartIds": len(cited_ids),
    }


def run_sprint3_audit(spec: dict[str, Any] | None = None) -> tuple[list[str], dict[str, Any]]:
    """Run all Sprint 3 rigging, bore, clearance, laser, Master BOM & manual audits."""
    data = spec if spec is not None else load_ship_spec()
    hull = HullLines(data)
    sails = solve_all_sails(data)
    topo = build_rigging_topology(data, hull, sails)
    sheets = nest_sprint3_rigging_sheet(data)
    errors: list[str] = []
    metrics = {
        "topology": _audit_topology_and_bores(data, topo, errors),
        "clearances": _audit_clearances_and_spars(data, hull, topo, sails, errors),
        "sheet": _audit_rigging_sheet_and_pdf(data, sheets, errors),
        "master": _audit_master_bom_and_manual(topo, errors),
    }
    return errors, metrics


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Sprint 3 rigging topology, clearance, laser, Master BOM & manual audit.")
    parser.add_argument("--check-exports", action="store_true", help="Also verify deterministic Sprint 3 & Master BOM exports")
    args = parser.parse_args()

    errors, m = run_sprint3_audit()
    if args.check_exports:
        from export_sprint3_blueprints import export_sprint3_blueprints

        ok, msgs = export_sprint3_blueprints(check=True)
        if not ok:
            errors.extend(msgs)

    if errors:
        print("SPRINT 3 AUDIT FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    t, c, sh, ma = m["topology"], m["clearances"], m["sheet"], m["master"]
    print(
        f"OK: Sprint 3 rigging, sails, SHEET-RIG-01, Master BOM & Build Manual audit passed "
        f"({t['totalLines']} lines [{t['standingLines']}st/{t['runningLines']}rn], {t['deadeyes']} DE, {t['blocks']} BLK, "
        f"{t['usedPins']}/{t['pins']} pins [46+22], minBoreRatio={t['minBoreRatio']:.2f}x; "
        f"rigClr(full={c['minStayFullMm']:.2f}mm/furl={c['minStayFurledMm']:.2f}mm), cpClr={c['minChainplateMm']:.2f}mm, "
        f"tmDeErr={c['maxTopmastDeErrMm']:.4f}mm, sailPatErr={c['maxSailPatternErrMm']:.4f}mm, "
        f"boomLanClr={c['minBoomLanternMm']:.2f}mm, mastEcc={c['maxMastEccMm']:.4f}mm; "
        f"SHEET-RIG-01={sh['sheetParts']} parts minGap={sh['minGapMm']:.2f}mm minBr={sh['minBridgeMm']:.2f}mm err={sh['max1to1ErrMm']:.4f}mm; "
        f"Master={ma['totalParts']} parts / {ma['totalBom']} BOM / ¥{ma['totalCny']:.2f} RMB; Manual={ma['manualFiles']} files & {ma['manualPartIds']} IDs verified)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
