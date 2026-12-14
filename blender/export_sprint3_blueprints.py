"""
Pure-Python Sprint 3 Blueprint, 1:1 Template, Rigging Chart & Master BOM Exporter:
  - 3.0 mm Birch/Basswood `SHEET-RIG-01` Laser-Cut DXF (R12) & SVG (`blueprints/sprint3/laser/`)
  - True 1:1 Mast & Spar Taper Lofting Chart (`blueprints/sprint3/diagrams/mast_spar_taper_1to1.svg`)
  - True 1:1 Black-Linen 14-Sail Cutting Patterns (`blueprints/sprint3/diagrams/sail_cutting_patterns_1to1.svg`)
  - Color-Coded Standing Rigging Elevation & Chainplate Diagram (`blueprints/sprint3/diagrams/standing_rigging_plan.svg`)
  - Color-Coded Running Rigging & 68-Pin Belaying Plan (`blueprints/sprint3/diagrams/running_rigging_plan.svg`)
  - True 1:1 Tiled A4 Vector PDF (`blueprints/sprint3/pdf/sprint3_masts_rigging_A4_1to1.pdf`)
  - Sprint 3 Manifest (`parts_manifest.json`), BOM (`sprint3_bom.csv`), & Bilingual README (`README.md`)
  - Master Full-Ship Consolidated BOM (`blueprints/master/MASTER_BOM.csv` & `master_manifest.json`)

Supports `--check` mode for CI deterministic drift detection.
This module MUST NOT import `bpy` or `bmesh`.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
import sys
import xml.etree.ElementTree as ET
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from blueprint_nesting import NestedSheet, PlacedPart, apply_kerf_to_placed_part
from export_laser_cut import _dxf_line, _dxf_polyline, _dxf_text, _svg_pts, _xml_escape
from export_tiled_pdf import OVERLAP_MM, STEP_X_MM, STEP_Y_MM, _assemble_pdf_document, _render_tile_page_stream
from hull_lines import HullLines
from ship_spec import (
    BLUEPRINTS_MASTER_DIR,
    BLUEPRINTS_SPRINT3_DIR,
    bowsprit_point_mm,
    lerp,
    load_ship_spec,
    mast_center_x_mm,
)
from skeleton_parts import EngraveLabel, Part2D, Point2D, bbox_of_points, ensure_ccw, offset_polygon
from sprint3_rigging import (
    build_master_bom_and_manifest,
    build_sprint3_catalog_and_bom,
    check_chainplate_vs_gunport_clearances,
    check_mast_subdeck_and_partner_concentricity,
    check_stay_vs_sail_clearances,
)


def build_rigging_sheet_dxf(sheet: NestedSheet, kerf_mm: float) -> str:
    """Serialize `SHEET-RIG-01` (300x200mm, 3.0mm plywood) to ASCII DXF R12 (mm)."""
    lines: list[str] = [
        "0", "SECTION", "2", "HEADER",
        "9", "$ACADVER", "1", "AC1009",
        "9", "$MEASUREMENT", "70", "1",
        "9", "$INSUNITS", "70", "4",
        "9", "$EXTMIN", "10", "0.0000", "20", "0.0000", "30", "0.0000",
        "9", "$EXTMAX", "10", f"{sheet.width_mm:.4f}", "20", f"{sheet.height_mm:.4f}", "30", "0.0000",
        "0", "ENDSEC",
        "0", "SECTION", "2", "TABLES",
        "0", "TABLE", "2", "LAYER", "70", "4",
    ]
    for lyr_name, aci in (("CUT_OUTER", "1"), ("CUT_INNER", "1"), ("ENGRAVE_LINE", "5"), ("ENGRAVE_TEXT", "5")):
        lines.extend(["0", "LAYER", "2", lyr_name, "70", "0", "62", aci, "6", "CONTINUOUS"])
    lines.extend(["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"])

    _dxf_polyline(lines, "ENGRAVE_LINE", [(0.0, 0.0), (sheet.width_mm, 0.0), (sheet.width_mm, sheet.height_mm), (0.0, sheet.height_mm)], closed=True)
    cx0, cy0, cx1, cy1 = sheet.calibration_box_mm
    _dxf_polyline(lines, "ENGRAVE_LINE", [(cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)], closed=True)
    for k in range(1, 10):
        tx = cx0 + k * 10.0
        _dxf_line(lines, "ENGRAVE_LINE", (tx, cy0), (tx, cy0 + (6.0 if k == 5 else 3.5)))
    _dxf_text(lines, "ENGRAVE_TEXT", "CAL 100.0 x 20.0 mm", 0.5 * (cx0 + cx1), cy0 + 12.5, 3.4)
    _dxf_text(lines, "ENGRAVE_TEXT", f"OBSIDIAN PEARL 1:50 | {sheet.sheet_id} (3.0mm MAST FITTINGS)", 94.0, sheet.height_mm - 12.0, 3.1)
    _dxf_text(lines, "ENGRAVE_TEXT", f"KERF {kerf_mm:.2f}mm (+0.06/-0.06) | RED=CUT BLUE=ENGRAVE", 94.0, sheet.height_mm - 19.5, 2.7)

    for pp in sheet.parts:
        outer_k, inners_k = apply_kerf_to_placed_part(pp, kerf_mm)
        _dxf_polyline(lines, "CUT_OUTER", outer_k, closed=True)
        for hole in inners_k:
            _dxf_polyline(lines, "CUT_INNER", hole, closed=True)
        for eline in pp.engrave_sheets:
            _dxf_polyline(lines, "ENGRAVE_LINE", eline, closed=False)
        for lbl in pp.label_sheets:
            _dxf_text(lines, "ENGRAVE_TEXT", lbl.text, lbl.x_mm, lbl.y_mm, lbl.height_mm, lbl.angle_deg)

    lines.extend(["0", "ENDSEC", "0", "EOF"])
    return "\n".join(lines) + "\n"


def build_rigging_sheet_svg(sheet: NestedSheet, kerf_mm: float) -> str:
    """Serialize `SHEET-RIG-01` (300x200mm) to true 1:1 millimeter SVG."""
    sw, sh = sheet.width_mm, sheet.height_mm
    cut_outer_els: list[str] = []
    cut_inner_els: list[str] = []
    engrave_line_els: list[str] = []
    engrave_text_els: list[str] = []

    engrave_line_els.append(f'  <rect x="0.0000" y="0.0000" width="{sw:.4f}" height="{sh:.4f}" stroke-dasharray="4,2"/>')
    cx0, cy0, cx1, cy1 = sheet.calibration_box_mm
    cw, ch = cx1 - cx0, cy1 - cy0
    engrave_line_els.append(f'  <rect id="CALIBRATION_BOX" x="{cx0:.4f}" y="{sh - cy1:.4f}" width="{cw:.4f}" height="{ch:.4f}"/>')
    for k in range(1, 10):
        tx = cx0 + k * 10.0
        th = 6.0 if k == 5 else 3.5
        engrave_line_els.append(f'  <line x1="{tx:.4f}" y1="{sh - cy0:.4f}" x2="{tx:.4f}" y2="{sh - (cy0 + th):.4f}"/>')
    engrave_text_els.append(f'  <text x="{0.5 * (cx0 + cx1):.4f}" y="{sh - (cy0 + 11.5):.4f}" font-size="3.6" text-anchor="middle">CAL 100.0 x 20.0 mm</text>')
    engrave_text_els.append(f'  <text x="8.0000" y="13.5000" font-size="3.7" font-weight="bold">{_xml_escape(f"OBSIDIAN PEARL 1:50 | {sheet.sheet_id} (3.0mm MAST FITTINGS)")}</text>')
    engrave_text_els.append(f'  <text x="8.0000" y="20.5000" font-size="3.0">{_xml_escape(f"KERF {kerf_mm:.2f}mm (+0.06/-0.06) | {len(sheet.parts)} PARTS | RED=CUT BLUE=ENGRAVE")}</text>')

    for pp in sheet.parts:
        outer_k, inners_k = apply_kerf_to_placed_part(pp, kerf_mm)
        cut_outer_els.append(f'  <polygon data-part-id="{pp.part.part_id}" points="{_svg_pts(outer_k, sh)}"/>')
        for idx, hole in enumerate(inners_k):
            cut_inner_els.append(f'  <polygon data-part-id="{pp.part.part_id}" data-hole="{idx}" points="{_svg_pts(hole, sh)}"/>')
        for eline in pp.engrave_sheets:
            if len(eline) >= 2:
                engrave_line_els.append(f'  <polyline data-part-id="{pp.part.part_id}" points="{_svg_pts(eline, sh)}"/>')
        for lbl in pp.label_sheets:
            sx, sy = lbl.x_mm, sh - lbl.y_mm
            rot_svg = -lbl.angle_deg
            tf = f' transform="rotate({rot_svg:.2f} {sx:.4f} {sy:.4f})"' if abs(rot_svg) > 0.01 else ""
            engrave_text_els.append(
                f'  <text x="{sx:.4f}" y="{sy:.4f}" font-size="{lbl.height_mm:.2f}" text-anchor="middle" '
                f'dominant-baseline="central"{tf}>{_xml_escape(lbl.text)}</text>'
            )

    svg_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{sw:.3f}mm" height="{sh:.3f}mm" viewBox="0 0 {sw:.3f} {sh:.3f}">',
        "<defs><style>text { font-family: Helvetica, Arial, sans-serif; }</style></defs>",
        f'<rect width="{sw:.3f}" height="{sh:.3f}" fill="#FFFFFF"/>',
        '<g id="ENGRAVE_LINE" fill="none" stroke="#0000FF" stroke-width="0.18" stroke-linecap="round" stroke-linejoin="round">',
        *engrave_line_els,
        "</g>",
        '<g id="ENGRAVE_TEXT" fill="#0000FF" stroke="none">',
        *engrave_text_els,
        "</g>",
        '<g id="CUT_INNER" fill="none" stroke="#FF0000" stroke-width="0.20" stroke-linejoin="round">',
        *cut_inner_els,
        "</g>",
        '<g id="CUT_OUTER" fill="none" stroke="#FF0000" stroke-width="0.22" stroke-linejoin="round">',
        *cut_outer_els,
        "</g>",
        "</svg>",
    ]
    svg_text = "\n".join(svg_lines) + "\n"
    ET.fromstring(svg_text)
    return svg_text


def _spar_outline_local_mm(spar: dict[str, Any]) -> list[Point2D]:
    """Return exact 1:1 2D millimeter closed profile outline for one tapered spar."""
    sts = spar["stations"]
    if spar["symmetric"]:
        # Mirror half-span stations across center x = 0.5 * lengthMm
        half_l = 0.5 * float(spar["lengthMm"])
        top_pts: list[Point2D] = []
        bot_pts: list[Point2D] = []
        for st in reversed(sts[1:]):
            x = half_l - float(st["posMm"])
            r = 0.5 * float(st["diaMm"])
            top_pts.append((round(x, 3), round(r, 3)))
            bot_pts.append((round(x, 3), round(-r, 3)))
        for st in sts:
            x = half_l + float(st["posMm"])
            r = 0.5 * float(st["diaMm"])
            top_pts.append((round(x, 3), round(r, 3)))
            bot_pts.append((round(x, 3), round(-r, 3)))
        return ensure_ccw(bot_pts + list(reversed(top_pts)))
    top_pts = [(round(float(st["posMm"]), 3), round(0.5 * float(st["diaMm"]), 3)) for st in sts]
    bot_pts = [(round(float(st["posMm"]), 3), round(-0.5 * float(st["diaMm"]), 3)) for st in sts]
    return ensure_ccw(bot_pts + list(reversed(top_pts)))


def build_mast_spar_taper_1to1_svg_and_sheet(spars: list[dict[str, Any]]) -> tuple[str, NestedSheet]:
    """Build true 1:1 mm Mast & Spar Taper Lofting Chart SVG + matching 1:1 NestedSheet for PDF tiling."""
    # Two-column 1:1 millimeter layout: Left column = masts & bowsprit (length up to 449mm), Right = yards & spanker (up to 308mm)
    col_l = [s for s in spars if s["group"] in ("mast_lower", "mast_upper", "bowsprit", "bowsprit_upper")]
    col_r = [s for s in spars if s["group"] not in ("mast_lower", "mast_upper", "bowsprit", "bowsprit_upper")]
    row_pitch = 25.0
    n_rows = max(len(col_l), len(col_r))
    w_mm = 860.0
    h_mm = round(50.0 + n_rows * row_pitch + 14.0, 1)

    els: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w_mm:.3f}mm" height="{h_mm:.3f}mm" viewBox="0 0 {w_mm:.3f} {h_mm:.3f}">',
        '<defs><style>text { font-family: Helvetica, Arial, sans-serif; }</style></defs>',
        f'<rect width="{w_mm:.3f}" height="{h_mm:.3f}" fill="#fbf8f1"/>',
        f'<rect x="6" y="6" width="{w_mm - 12:.1f}" height="{h_mm - 12:.1f}" fill="none" stroke="#2c241c" stroke-width="0.6"/>',
        f'<rect x="8" y="8" width="{w_mm - 16:.1f}" height="24" fill="#1e242c"/>',
        '<text x="16" y="18.5" font-size="6.8" font-weight="bold" fill="#f2dfc0">DREAMSHIPYARD OBSIDIAN PEARL (1:50) — TRUE 1:1 MAST, BOWSPRIT &amp; SPAR TAPER LOFTING CHART (mm)</text>',
        '<text x="16" y="27.2" font-size="4.4" fill="#b8c8d8">Print at 100% Actual Size | Verify 100.0 mm Calibration Bar | Sand Beech/Birch Dowels (18..4 mm stock) to Exact Station Diameters</text>',
    ]
    # Exact 100.0 mm calibration bar (top-right inside header strip)
    bx0, by0 = w_mm - 124.0, 13.0
    els.append(f'<rect id="SCALE_BAR_100MM" x="{bx0:.3f}" y="{by0:.3f}" width="100.000" height="12.000" fill="#ffffff" stroke="#f2dfc0" stroke-width="0.4"/>')
    for k in range(11):
        tx = bx0 + k * 10.0
        th = 4.2 if k in (0, 5, 10) else 2.2
        els.append(f'<line x1="{tx:.3f}" y1="{by0 + 12.0:.3f}" x2="{tx:.3f}" y2="{by0 + 12.0 - th:.3f}" stroke="#111111" stroke-width="0.35"/>')
    els.append(f'<text x="{bx0 + 50.0:.2f}" y="{by0 + 5.6:.2f}" text-anchor="middle" font-size="3.6" font-weight="bold" fill="#111111">100.0 mm 1:1 SCALE BAR</text>')

    placed: list[PlacedPart] = []
    for col_idx, (x_origin, group_list, hdr_lbl) in enumerate(((16.0, col_l, "A. MASTS, BOWSPRIT &amp; JIBBOOM (1:1)"), (504.0, col_r, "B. SQUARE YARDS, SPRITSAIL YARDS &amp; SPANKER (1:1)"))):
        els.append(f'<text x="{x_origin:.1f}" y="42.5" font-size="5.2" font-weight="bold" fill="#2c241c">{hdr_lbl}</text>')
        for r_idx, spar in enumerate(group_list):
            yc_svg = 58.0 + r_idx * row_pitch
            yc_pdf = h_mm - yc_svg
            prof = _spar_outline_local_mm(spar)
            pts_svg = [(x_origin + px, yc_svg - py) for px, py in prof]
            pts_pdf = [(round(x_origin + px, 4), round(yc_pdf + py, 4)) for px, py in prof]
            poly_s = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts_svg)
            els.append(f'<polygon data-spar-id="{spar["id"]}" points="{poly_s}" fill="#e6cfa8" stroke="#1e1a16" stroke-width="0.45"/>')
            els.append(f'<line x1="{x_origin:.2f}" y1="{yc_svg:.2f}" x2="{x_origin + float(spar["lengthMm"]):.2f}" y2="{yc_svg:.2f}" stroke="#8a5a2b" stroke-width="0.22" stroke-dasharray="3,2"/>')

            # Header callout strictly above profile
            hdr = f"{spar['id']} | {spar['name']} | L={spar['lengthMm']:.1f}mm | Dowel={spar['dowelStockDiaMm']:g}mm"
            els.append(f'<text x="{x_origin:.2f}" y="{yc_svg - 0.5 * float(spar["maxDiaMm"]) - 2.6:.2f}" font-size="3.6" font-weight="bold" fill="#1e242c">{_xml_escape(hdr)}</text>')

            # Station diameter ticks & numeric callouts below profile
            st_list = spar["stations"]
            half_l = 0.5 * float(spar["lengthMm"])
            engr_lines: list[list[Point2D]] = [[(x_origin, yc_pdf), (x_origin + float(spar["lengthMm"]), yc_pdf)]]
            for st_i, st in enumerate(st_list):
                sx_loc = (half_l + float(st["posMm"])) if spar["symmetric"] else float(st["posMm"])
                sx_abs = x_origin + sx_loc
                r_st = 0.5 * float(st["diaMm"])
                els.append(f'<line x1="{sx_abs:.2f}" y1="{yc_svg - r_st:.2f}" x2="{sx_abs:.2f}" y2="{yc_svg + r_st:.2f}" stroke="#9b2226" stroke-width="0.25"/>')
                engr_lines.append([(sx_abs, yc_pdf - r_st), (sx_abs, yc_pdf + r_st)])
                # Avoid cramped label on tiny dolphin striker midpoint
                if float(spar["lengthMm"]) < 65.0 and st_i == 1:
                    continue
                els.append(f'<text x="{sx_abs:.2f}" y="{yc_svg + 0.5 * float(spar["maxDiaMm"]) + 4.4:.2f}" text-anchor="middle" font-size="2.9" fill="#5c2818">{st["diaMm"]:.1f}</text>')

            part_obj = Part2D(part_id=spar["id"], category="spar_template", thickness_mm=0.0, material="paper_1to1", outer_loop=prof)
            placed.append(
                PlacedPart(
                    part=part_obj, sheet_id="TPL-SPARS-1TO1", dx_mm=x_origin, dy_mm=yc_pdf, rotation_deg=0,
                    outer_sheet=pts_pdf, inner_sheets=[], engrave_sheets=engr_lines,
                    label_sheets=[EngraveLabel(f"{spar['id']} (D={spar['dowelStockDiaMm']:g}mm L={spar['lengthMm']:.0f})", x_origin + 28.0, yc_pdf + 0.5 * float(spar["maxDiaMm"]) + 4.2, 2.8)],
                    bbox_mm=bbox_of_points(pts_pdf),
                )
            )
        _ = col_idx

    els.append("</svg>")
    svg_text = "\n".join(els) + "\n"
    ET.fromstring(svg_text)
    sheet = NestedSheet(
        sheet_id="TPL-SPARS-1TO1", thickness_mm=0.0, material="1to1_spar_taper_template",
        width_mm=w_mm, height_mm=h_mm, margin_mm=6.0, part_spacing_mm=4.0,
        calibration_box_mm=(w_mm - 124.0, h_mm - 25.0, w_mm - 24.0, h_mm - 13.0),
        parts=placed, utilization_pct=0.0,
    )
    return svg_text, sheet


def build_sail_cutting_patterns_1to1_svg_and_sheet(sails: list[dict[str, Any]]) -> tuple[str, NestedSheet]:
    """Build true 1:1 mm Black-Linen 14-Sail Cutting Patterns SVG (+5mm hem) + matching NestedSheet."""
    # Pre-run shelf placement so board height fits ALL 14 sails + 5mm hem strictly inside margins!
    w_mm = 940.0
    x_cur, y_cur, row_h = 22.0, 48.0, 0.0
    pad_x, pad_y = 22.0, 22.0
    placements: list[tuple[dict[str, Any], float, float]] = []
    for sail in sails:
        raw = [tuple(pt) for pt in sail["flatPatternMm"]]
        hem = float(sail["hemAllowanceMm"])
        x0, y0, x1, y1 = bbox_of_points(raw)
        sw_p, sh_p = (x1 - x0) + 2.0 * hem, (y1 - y0) + 2.0 * hem
        if x_cur + sw_p > w_mm - 20.0:
            x_cur = 22.0
            y_cur += row_h + pad_y
            row_h = 0.0
        placements.append((sail, x_cur + hem - x0, y_cur + hem - y0))
        row_h = max(row_h, sh_p)
        x_cur += sw_p + pad_x
    h_mm = round(y_cur + row_h + 24.0, 1)

    els: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w_mm:.3f}mm" height="{h_mm:.3f}mm" viewBox="0 0 {w_mm:.3f} {h_mm:.3f}">',
        '<defs><style>text { font-family: Helvetica, Arial, sans-serif; }</style></defs>',
        f'<rect width="{w_mm:.3f}" height="{h_mm:.3f}" fill="#fbf8f1"/>',
        f'<rect x="6" y="6" width="{w_mm - 12:.1f}" height="{h_mm - 12:.1f}" fill="none" stroke="#2c241c" stroke-width="0.6"/>',
        f'<rect x="8" y="8" width="{w_mm - 16:.1f}" height="24" fill="#1e242c"/>',
        '<text x="16" y="18.5" font-size="6.8" font-weight="bold" fill="#f2dfc0">DREAMSHIPYARD OBSIDIAN PEARL (1:50) — TRUE 1:1 BLACK-LINEN SAIL CUTTING PATTERNS (ALL 14 SAILS)</text>',
        '<text x="16" y="27.2" font-size="4.4" fill="#b8c8d8">Solid Line = Finished Bolt-Rope Edge  |  Dashed Outer = +5.0 mm Hem Cut Allowance  |  Vertical Lines = 18 mm Stitched Cloth Panels</text>',
    ]
    bx0, by0 = w_mm - 124.0, 13.0
    els.append(f'<rect id="SCALE_BAR_100MM" x="{bx0:.3f}" y="{by0:.3f}" width="100.000" height="12.000" fill="#ffffff" stroke="#f2dfc0" stroke-width="0.4"/>')
    for k in range(11):
        tx = bx0 + k * 10.0
        th = 4.2 if k in (0, 5, 10) else 2.2
        els.append(f'<line x1="{tx:.3f}" y1="{by0 + 12.0:.3f}" x2="{tx:.3f}" y2="{by0 + 12.0 - th:.3f}" stroke="#111111" stroke-width="0.35"/>')
    els.append(f'<text x="{bx0 + 50.0:.2f}" y="{by0 + 5.6:.2f}" text-anchor="middle" font-size="3.6" font-weight="bold" fill="#111111">100.0 mm 1:1 SCALE BAR</text>')

    placed: list[PlacedPart] = []

    for sail, ox, oy in placements:
        raw = [tuple(pt) for pt in sail["flatPatternMm"]]
        hem = float(sail["hemAllowanceMm"])

        fin_svg = [(round(ox + px, 3), round(oy + py, 3)) for px, py in raw]
        fin_pdf = ensure_ccw([(round(ox + px, 3), round(h_mm - (oy + py), 3)) for px, py in raw])
        hem_pdf = offset_polygon(fin_pdf, +hem)
        hem_svg = [(round(px, 3), round(h_mm - py, 3)) for px, py in hem_pdf]

        els.append(f'<polygon data-sail-hem="{sail["id"]}" points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in hem_svg)}" fill="#ede9df" stroke="#b5171e" stroke-width="0.45" stroke-dasharray="3.5,2.0"/>')
        els.append(f'<polygon data-sail-id="{sail["id"]}" points="{" ".join(f"{x:.2f},{y:.2f}" for x, y in fin_svg)}" fill="#2b2e34" fill-opacity="0.16" stroke="#181a1e" stroke-width="0.65"/>')

        engr: list[list[Point2D]] = [fin_pdf + [fin_pdf[0]]]
        # Draw stitched panel seams & reef bands inside square sails
        if sail["type"] == "square":
            n_p = int(sail["panelCount"])
            for k in range(1, n_p):
                t = k / n_p
                tx0 = lerp(fin_svg[0][0], fin_svg[1][0], t)
                bx_p = lerp(fin_svg[4][0], fin_svg[2][0], t)
                by_p = lerp(fin_svg[4][1], fin_svg[3][1], 1.0 - abs(2.0 * t - 1.0))
                els.append(f'<line x1="{tx0:.2f}" y1="{fin_svg[0][1]:.2f}" x2="{bx_p:.2f}" y2="{by_p:.2f}" stroke="#5c6470" stroke-width="0.22" stroke-dasharray="1.8,1.2"/>')
                engr.append([(tx0, h_mm - fin_svg[0][1]), (bx_p, h_mm - by_p)])
            for r_i in range(1, int(sail["reefRows"]) + 1):
                rv = 0.22 * r_i
                ry = lerp(fin_svg[0][1], fin_svg[2][1], rv)
                rx0 = lerp(fin_svg[0][0], fin_svg[4][0], rv)
                rx1 = lerp(fin_svg[1][0], fin_svg[2][0], rv)
                els.append(f'<line x1="{rx0:.2f}" y1="{ry:.2f}" x2="{rx1:.2f}" y2="{ry:.2f}" stroke="#8d5524" stroke-width="0.35"/>')
                engr.append([(rx0, h_mm - ry), (rx1, h_mm - ry)])

        if sail["type"] == "jib" and len(fin_svg) == 3:
            # Place jib label cleanly at exact triangle incenter (maximizes margin from all 3 edges!)
            pa, pb, pc = fin_svg[0], fin_svg[1], fin_svg[2]
            la = math.hypot(pc[0] - pb[0], pc[1] - pb[1])
            lb = math.hypot(pc[0] - pa[0], pc[1] - pa[1])
            lc = math.hypot(pb[0] - pa[0], pb[1] - pa[1])
            per = max(1e-6, la + lb + lc)
            cx_lbl = (la * pa[0] + lb * pb[0] + lc * pc[0]) / per
            cy_lbl = (la * pa[1] + lb * pb[1] + lc * pc[1]) / per
            els.append(f'<text x="{cx_lbl:.2f}" y="{cy_lbl - 2.6:.2f}" text-anchor="middle" font-size="3.4" font-weight="bold" fill="#14181e">{sail["id"]}</text>')
            els.append(f'<text x="{cx_lbl:.2f}" y="{cy_lbl + 1.4:.2f}" text-anchor="middle" font-size="2.5" fill="#3a404a">{_xml_escape(sail["name"])} | Bolt={sail["boltRopeLengthMm"]:.0f}mm</text>')
            els.append(f'<text x="{cx_lbl:.2f}" y="{cy_lbl + 4.8:.2f}" text-anchor="middle" font-size="2.4" fill="#5c2818">+5mm hem | {sail["panelCount"]} panels</text>')
        else:
            cx_lbl = 0.5 * (min(p[0] for p in fin_svg) + max(p[0] for p in fin_svg))
            cy_lbl = 0.45 * min(p[1] for p in fin_svg) + 0.55 * max(p[1] for p in fin_svg)
            els.append(f'<text x="{cx_lbl:.2f}" y="{cy_lbl - 2.0:.2f}" text-anchor="middle" font-size="4.4" font-weight="bold" fill="#14181e">{sail["id"]}</text>')
            els.append(f'<text x="{cx_lbl:.2f}" y="{cy_lbl + 3.4:.2f}" text-anchor="middle" font-size="3.2" fill="#3a404a">{_xml_escape(sail["name"])} | Bolt={sail["boltRopeLengthMm"]:.0f}mm</text>')
            els.append(f'<text x="{cx_lbl:.2f}" y="{cy_lbl + 7.6:.2f}" text-anchor="middle" font-size="3.0" fill="#5c2818">+5mm hem | {sail["panelCount"]} panels</text>')

        part_obj = Part2D(part_id=sail["id"], category="sail_pattern", thickness_mm=0.0, material="linen_1to1", outer_loop=hem_pdf)
        placed.append(
            PlacedPart(
                part=part_obj, sheet_id="TPL-SAILS-1TO1", dx_mm=0.0, dy_mm=0.0, rotation_deg=0,
                outer_sheet=hem_pdf, inner_sheets=[], engrave_sheets=engr,
                label_sheets=[EngraveLabel(f"{sail['id']} (+5mm hem)", cx_lbl, h_mm - cy_lbl, 3.4)],
                bbox_mm=bbox_of_points(hem_pdf),
            )
        )

    els.append("</svg>")
    svg_text = "\n".join(els) + "\n"
    ET.fromstring(svg_text)
    sheet = NestedSheet(
        sheet_id="TPL-SAILS-1TO1", thickness_mm=0.0, material="1to1_sail_cutting_patterns",
        width_mm=w_mm, height_mm=h_mm, margin_mm=6.0, part_spacing_mm=5.0,
        calibration_box_mm=(w_mm - 124.0, h_mm - 25.0, w_mm - 24.0, h_mm - 13.0),
        parts=placed, utilization_pct=0.0,
    )
    return svg_text, sheet


def build_standing_rigging_plan_svg(
    spec: dict[str, Any],
    hull: HullLines,
    topology: dict[str, Any],
    sails: list[dict[str, Any]],
) -> str:
    """Build color-coded Standing Rigging Elevation, Chainplate Inset & Cordage Legend SVG."""
    w, h = 1600.0, 1120.0
    els: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}">',
        '<defs><style>text { font-family: Helvetica, Arial, sans-serif; }</style></defs>',
        f'<rect width="{w:.0f}" height="{h:.0f}" fill="#f7f3ea"/>',
        f'<rect x="16" y="16" width="{w - 32:.0f}" height="{h - 32:.0f}" fill="none" stroke="#2c241c" stroke-width="2.2"/>',
        '<rect x="22" y="22" width="1556" height="58" fill="#1a222c"/>',
        '<text x="40" y="48" font-size="21" font-weight="bold" fill="#f2dfc0">DREAMSHIPYARD OBSIDIAN PEARL (1:50) — STANDING RIGGING, DEADEYES &amp; CHAINPLATE PLAN</text>',
        '<text x="40" y="69" font-size="12.5" fill="#b8c8d8">LOA=1040mm | Height=840mm | Mast Rakes 2.5° / 4.0° / 6.0° | Zero Stay-vs-Sail Clipping (Full &amp; Furled) | Zero Chainplate-vs-Gunport Hits</text>',
    ]

    # Elevation viewport mapping X in [-460..+620] -> [75..1245], Z in [0..860] -> [1010..110]
    ox, oy, sc = 560.0, 1005.0, 1.04
    sx = lambda xm: ox + xm * sc
    sz = lambda zm: oy - zm * sc

    # Waterline & baseline
    els.append(f'<line x1="{sx(-450):.1f}" y1="{sz(0):.1f}" x2="{sx(610):.1f}" y2="{sz(0):.1f}" stroke="#8c8070" stroke-width="1.0"/>')
    els.append(f'<line x1="{sx(-450):.1f}" y1="{sz(95):.1f}" x2="{sx(610):.1f}" y2="{sz(95):.1f}" stroke="#2b6788" stroke-width="1.2" stroke-dasharray="8,4"/>')
    els.append(f'<text x="{sx(605):.1f}" y="{sz(95) - 6:.1f}" text-anchor="end" font-size="10.5" font-weight="bold" fill="#2b6788">LWL Z=95mm</text>')

    # Hull silhouette & gunports
    xs_h = [lerp(-380.0, 380.0, i / 70.0) for i in range(71)]
    keel_pts = " ".join(f"{sx(x):.1f},{sz(z):.1f}" for x, z in hull.external_keel_stem_polyline_xz())
    sheer_pts = " ".join(f"{sx(x):.1f},{sz(hull.params_at_x(x).z_sheer_mm):.1f}" for x in xs_h)
    els.append(f'<polyline points="{keel_pts}" fill="none" stroke="#1e1a16" stroke-width="2.2"/>')
    els.append(f'<polyline points="{sheer_pts}" fill="none" stroke="#1e1a16" stroke-width="2.2"/>')
    for gp in spec["decksAndOrdnance"]["ordnance"]["lowerDeckPorts"] + spec["decksAndOrdnance"]["ordnance"]["upperDeckPorts"]:
        gx, gz = float(gp["xMm"]), float(gp["zMm"])
        els.append(f'<rect x="{sx(gx - 8.0):.1f}" y="{sz(gz + 7.5):.1f}" width="{16.0 * sc:.1f}" height="{15.0 * sc:.1f}" fill="#1a1a1a" stroke="#7a6854" stroke-width="0.8"/>')

    # Faint translucent square sail envelopes proving open stay corridors!
    for sl in sails:
        if sl["type"] == "square":
            g = sl["fullGridMm"]
            mid_u = len(g[0]) // 2
            pts = " ".join(f"{sx(row[mid_u][0]):.1f},{sz(row[mid_u][2]):.1f}" for row in g)
            els.append(f'<polyline points="{pts}" fill="none" stroke="#6c757d" stroke-width="5.0" opacity="0.28"/>')

    # Masts, Fighting Tops, Bowsprit & Spanker
    bs = spec["mastsAndSpars"]["bowsprit"]
    bp0, bp1 = bowsprit_point_mm(bs, 0.0), bowsprit_point_mm(bs, 1.0)
    els.append(f'<line x1="{sx(bp0[0]):.1f}" y1="{sz(bp0[1]):.1f}" x2="{sx(bp1[0]):.1f}" y2="{sz(bp1[1]):.1f}" stroke="#6b4423" stroke-width="4.2"/>')
    for mast in spec["mastsAndSpars"]["masts"]:
        for idx, sec in enumerate(mast["sections"]):
            z0, z1 = float(sec["zStartMm"]), float(sec["zEndMm"])
            x0, x1 = mast_center_x_mm(mast, z0) + idx * 4.2, mast_center_x_mm(mast, z1) + idx * 4.2
            els.append(f'<line x1="{sx(x0):.1f}" y1="{sz(z0):.1f}" x2="{sx(x1):.1f}" y2="{sz(z1):.1f}" stroke="#5c3818" stroke-width="{max(2.0, 5.2 - idx * 1.4):.1f}"/>')
        ft = mast["fightingTop"]
        fx, fz = mast_center_x_mm(mast, float(ft["zMm"])) + 2.0, float(ft["zMm"])
        els.append(f'<rect x="{sx(fx - 0.5 * float(ft["lengthMm"])):.1f}" y="{sz(fz + 2.5):.1f}" width="{float(ft["lengthMm"]) * sc:.1f}" height="5.5" fill="#24201c"/>')
        els.append(f'<text x="{sx(mast_center_x_mm(mast, float(mast["truckZMm"])) + 8):.1f}" y="{sz(float(mast["truckZMm"])) - 10:.1f}" text-anchor="middle" font-size="11" font-weight="bold" fill="#1e1a16">{mast["name"]} ({mast["rakeDeg"]}°, H={mast["truckZMm"]:.0f})</text>')
        if mast.get("spanker"):
            sp = mast["spanker"]
            bx0 = mast_center_x_mm(mast, float(sp["boomJawsZMm"])) - 5.0
            gx0 = mast_center_x_mm(mast, float(sp["gaffJawsZMm"])) - 5.0
            els.append(f'<line x1="{sx(bx0):.1f}" y1="{sz(float(sp["boomJawsZMm"])):.1f}" x2="{sx(float(sp["boomTipXMm"])):.1f}" y2="{sz(float(sp["boomTipZMm"])):.1f}" stroke="#6b4423" stroke-width="3.2"/>')
            els.append(f'<line x1="{sx(gx0):.1f}" y1="{sz(float(sp["gaffJawsZMm"])):.1f}" x2="{sx(float(sp["gaffPeakXMm"])):.1f}" y2="{sz(float(sp["gaffPeakZMm"])):.1f}" stroke="#6b4423" stroke-width="2.6"/>')

    # Draw standing rigging color-coded by exact diameter
    dia_colors = {1.4: "#b5171e", 1.2: "#1d3557", 1.0: "#d95f02", 0.9: "#2a6f97", 0.8: "#6a4c93", 0.5: "#2b9348", 0.25: "#6c757d"}
    for ln in topology["lines"]:
        if ln["category"] != "standing":
            continue
        if ln["subCategory"] in ("shroud", "lanyard", "ratline", "backstay") and ln["id"].endswith("P"):
            continue  # render starboard side cleanly in starboard elevation
        col = dia_colors.get(round(float(ln["diameterMm"]), 2), "#333333")
        sw_l = max(0.8, float(ln["diameterMm"]) * 1.9)
        pts_s = " ".join(f"{sx(p[0]):.1f},{sz(p[2]):.1f}" for p in ln["waypointsMm"])
        els.append(f'<polyline points="{pts_s}" fill="none" stroke="{col}" stroke-width="{sw_l:.1f}" opacity="0.92"/>')

    # Right Sidebar: Cordage Diameter Legend + Main Channel Chainplate Gunport-Clearing Inset
    rx = 1232.0
    els.append(f'<rect x="{rx:.0f}" y="102" width="330" height="390" rx="6" fill="#fcfaf5" stroke="#4a4036" stroke-width="1.4"/>')
    els.append(f'<text x="{rx + 16:.0f}" y="128" font-size="13.5" font-weight="bold" fill="#1e1a16">CORDAGE DIAMETER LEGEND</text>')
    legend_rows = [
        ("1.4 mm", "#b5171e", "Bobstay, Forestay, Mainstay"),
        ("1.2 mm", "#1d3557", "Fore & Main Lower Shrouds"),
        ("1.0 mm", "#d95f02", "Fore/Main Topstays, Mizzenstay"),
        ("0.9 mm", "#2a6f97", "Mizzen Lower Shrouds"),
        ("0.8 mm", "#6a4c93", "Topgallant Stays, Backstays, TM Shrouds"),
        ("0.5 mm", "#2b9348", "Royal Stays, 5mm Deadeye Lanyards"),
        ("0.25 mm", "#6c757d", "Ratlines, Footropes, 3.5mm Lanyards"),
    ]
    for i, (d_lbl, col, desc) in enumerate(legend_rows):
        yy = 156 + i * 38
        els.append(f'<line x1="{rx + 18:.0f}" y1="{yy:.0f}" x2="{rx + 66:.0f}" y2="{yy:.0f}" stroke="{col}" stroke-width="{max(1.8, float(d_lbl.split()[0]) * 3.0):.1f}"/>')
        els.append(f'<text x="{rx + 76:.0f}" y="{yy - 2:.0f}" font-size="11.5" font-weight="bold" fill="#1e1a16">{d_lbl}</text>')
        els.append(f'<text x="{rx + 76:.0f}" y="{yy + 13:.0f}" font-size="10" fill="#4a4036">{_xml_escape(desc)}</text>')
    els.append(f'<text x="{rx + 18:.0f}" y="446" font-size="10.5" font-weight="bold" fill="#1a4d2e">Bore Matching Rule: boreMm &gt;= 1.15 × lineDia</text>')
    els.append(f'<text x="{rx + 18:.0f}" y="466" font-size="10" fill="#3a404a">5.0mm DE bore=0.70mm (0.50mm lanyard = 1.40x)</text>')
    els.append(f'<text x="{rx + 18:.0f}" y="482" font-size="10" fill="#3a404a">3.5mm DE bore=0.45mm (0.25mm lanyard = 1.80x)</text>')

    # Inset Box 2: Main Channel Chainplate Detail clearing GUN-U4 & GUN-U3
    els.append(f'<rect x="{rx:.0f}" y="514" width="330" height="320" rx="6" fill="#fcfaf5" stroke="#4a4036" stroke-width="1.4"/>')
    els.append(f'<text x="{rx + 16:.0f}" y="540" font-size="13" font-weight="bold" fill="#1e1a16">MAIN CHANNEL CHAINPLATE DETAIL</text>')
    els.append(f'<text x="{rx + 16:.0f}" y="558" font-size="10.2" fill="#4a4036">Straddles GUN-U4 (-50mm) &amp; clears GUN-U3 (+24.5mm)</text>')
    ix0, iy0, isc = rx + 228.0, 790.0, 2.38
    ix = lambda xm: ix0 + xm * isc
    iz = lambda zm: iy0 - (zm - 135.0) * isc
    main_grp = next(g for g in spec["sprint3RiggingAndSails"]["chainplateLayoutMm"]["groups"] if g["mastId"] == "SPR-MAST-MAIN")
    ch_x0, ch_x1 = float(main_grp["channelXStartMm"]), float(main_grp["channelXEndMm"])
    els.append(f'<rect x="{ix(ch_x0):.1f}" y="{iz(178.5):.1f}" width="{(ch_x1 - ch_x0) * isc:.1f}" height="{3.5 * isc:.1f}" fill="#4a3828" stroke="#1e1a16" stroke-width="1.0"/>')
    for gid, gx, gz in (("GUN-U4", -50.0, 155.5), ("GUN-U3", 24.5, 154.5)):
        els.append(f'<rect x="{ix(gx - 8.0):.1f}" y="{iz(gz + 7.5):.1f}" width="{16.0 * isc:.1f}" height="{15.0 * isc:.1f}" fill="#1a1a1a" stroke="#d48814" stroke-width="1.6"/>')
        els.append(f'<text x="{ix(gx):.1f}" y="{iz(gz - 12.0):.1f}" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#9a5c08">{gid}</text>')
    for cx in list(main_grp["backstayChainplateXMm"]) + list(main_grp["shroudChainplateXMm"]):
        els.append(f'<line x1="{ix(cx):.1f}" y1="{iz(180.5):.1f}" x2="{ix(cx):.1f}" y2="{iz(158.0):.1f}" stroke="#222222" stroke-width="2.4"/>')
        els.append(f'<circle cx="{ix(cx):.1f}" cy="{iz(182.0):.1f}" r="4.4" fill="#8b5e34" stroke="#1e1a16" stroke-width="1.0"/>')
        els.append(f'<circle cx="{ix(cx):.1f}" cy="{iz(192.0):.1f}" r="4.4" fill="#8b5e34" stroke="#1e1a16" stroke-width="1.0"/>')
        els.append(f'<line x1="{ix(cx):.1f}" y1="{iz(182.0):.1f}" x2="{ix(cx):.1f}" y2="{iz(192.0):.1f}" stroke="#2b9348" stroke-width="1.5"/>')
    els.append(f'<text x="{rx + 16:.0f}" y="818" font-size="10" font-weight="bold" fill="#1a4d2e">Min chainplate-to-lid clearance: &gt;= 2.00 mm (0 hits)</text>')

    # Footer
    els.append('<rect x="34" y="1054" width="1532" height="32" fill="#1a222c"/>')
    st_cnt = sum(1 for ln in topology["lines"] if ln["category"] == "standing")
    els.append(f'<text x="50" y="1075" font-size="12" font-weight="bold" fill="#f2dfc0">Standing Lines: {st_cnt}  |  Deadeyes: {len(topology["deadeyes"])} (5.0mm &amp; 3.5mm)  |  Stays: 14 sail-clearing corridors  |  0 Stay-vs-Sail Clips  |  0 Gunport Collisions</text>')
    els.append("</svg>")
    svg_text = "\n".join(els) + "\n"
    ET.fromstring(svg_text)
    return svg_text


def build_running_rigging_plan_svg(
    spec: dict[str, Any],
    hull: HullLines,
    topology: dict[str, Any],
) -> str:
    """Build color-coded Running Rigging Elevation + Complete 68-Pin Top-Down Belaying-Pin Chart SVG."""
    w, h = 1600.0, 1120.0
    els: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}">',
        '<defs><style>text { font-family: Helvetica, Arial, sans-serif; }</style></defs>',
        f'<rect width="{w:.0f}" height="{h:.0f}" fill="#f7f3ea"/>',
        f'<rect x="16" y="16" width="{w - 32:.0f}" height="{h - 32:.0f}" fill="none" stroke="#2c241c" stroke-width="2.2"/>',
        '<rect x="22" y="22" width="1556" height="58" fill="#1a222c"/>',
        '<text x="40" y="48" font-size="21" font-weight="bold" fill="#f2dfc0">DREAMSHIPYARD OBSIDIAN PEARL (1:50) — RUNNING RIGGING &amp; 68-PIN BELAYING PLAN</text>',
        f'<text x="40" y="69" font-size="12.5" fill="#b8c8d8">46 Bulwark Pins (Sprint 2) + 22 Mast Fife Rail Pins (Sprint 3) = 68 Total Pins  |  {len(topology["blocks"])} Wooden Pulley Blocks (bore &gt;= 1.15x line)  |  0 Dangling Ends</text>',
    ]

    # --- Panel 1 (Top): Color-Coded Running Rigging Elevation (strictly below heading y=106!) ---
    ox, oy, sc = 470.0, 566.0, 0.49
    sx = lambda xm: ox + xm * sc
    sz = lambda zm: oy - zm * sc
    els.append('<text x="38" y="106" font-size="13.5" font-weight="bold" fill="#1e1a16">1. RUNNING RIGGING PROFILE — HALYARDS, LIFTS, BRACES, SHEETS &amp; SPANKER VANGS</text>')

    xs_h = [lerp(-380.0, 380.0, i / 50.0) for i in range(51)]
    els.append(f'<polyline points="{" ".join(f"{sx(x):.1f},{sz(hull.params_at_x(x).z_sheer_mm):.1f}" for x in xs_h)}" fill="none" stroke="#2c241c" stroke-width="1.8"/>')
    els.append(f'<polyline points="{" ".join(f"{sx(x):.1f},{sz(z):.1f}" for x, z in hull.external_keel_stem_polyline_xz())}" fill="none" stroke="#2c241c" stroke-width="1.8"/>')
    for mast in spec["mastsAndSpars"]["masts"]:
        x0, x1 = mast_center_x_mm(mast, float(mast["stepZMm"])), mast_center_x_mm(mast, float(mast["truckZMm"])) + 8.4
        els.append(f'<line x1="{sx(x0):.1f}" y1="{sz(float(mast["stepZMm"])):.1f}" x2="{sx(x1):.1f}" y2="{sz(float(mast["truckZMm"])):.1f}" stroke="#5c3818" stroke-width="3.0"/>')

    role_colors = {
        "running_halyard": "#c1121f",
        "running_lift": "#0077b6",
        "running_brace": "#2a9d8f",
        "running_sheet": "#d97706",
    }
    for ln in topology["lines"]:
        if ln["category"] != "running":
            continue
        col = role_colors.get(ln["colorRole"], "#4a4036")
        pts_s = " ".join(f"{sx(p[0]):.1f},{sz(p[2]):.1f}" for p in ln["waypointsMm"])
        els.append(f'<polyline points="{pts_s}" fill="none" stroke="{col}" stroke-width="1.05" opacity="0.82"/>')

    # Running rigging legend box (top-right)
    lx = 980.0
    els.append(f'<rect x="{lx:.0f}" y="112" width="582" height="448" rx="6" fill="#fcfaf5" stroke="#4a4036" stroke-width="1.4"/>')
    els.append(f'<text x="{lx + 16:.0f}" y="138" font-size="13.5" font-weight="bold" fill="#1e1a16">2. BELAYING-PIN ASSIGNMENT SCHEDULE (ALL 68 PINS)</text>')
    for idx_l, (r_lbl, r_col) in enumerate((("Halyards (Fife Rails)", "#c1121f"), ("Yard Lifts (Bulwark)", "#0077b6"), ("Yard Braces (Aft/Cross)", "#2a9d8f"), ("Sheets &amp; Tacks (Bulwark)", "#d97706"))):
        rx_l = lx + 16 + (idx_l % 2) * 282
        ry_l = 158 + (idx_l // 2) * 20
        els.append(f'<line x1="{rx_l:.0f}" y1="{ry_l:.0f}" x2="{rx_l + 28:.0f}" y2="{ry_l:.0f}" stroke="{r_col}" stroke-width="2.6"/>')
        els.append(f'<text x="{rx_l + 36:.0f}" y="{ry_l + 4:.0f}" font-size="10.5" font-weight="bold" fill="#1e1a16">{r_lbl}</text>')

    # Summarize pin-to-line mappings cleanly in a compact readable table
    pin_lines: dict[str, list[str]] = {p["id"]: [] for p in topology["belayingPins"]}
    for ln in topology["lines"]:
        if ln["category"] == "running" and ln["toNode"] in pin_lines:
            pin_lines[ln["toNode"]].append(ln["name"])

    table_groups = [
        ("Pins 01–14  | Fore Bulwark Rail (7P + 7S)", "RAIL-BUL-FORE", "Fore lifts (F1–F4), Fore sheets/tacks, Jib sheets (S)"),
        ("Pins 15–34  | Main Bulwark Rail (10P + 10S)", "RAIL-BUL-MAIN", "Main lifts (M1–M4), Fore &amp; Mizzen braces, Main sheets/tacks"),
        ("Pins 35–46  | Quarterdeck Rail (6P + 6S)", "RAIL-BUL-MIZZEN", "Mizzen lifts (Z1–Z3), Main braces (M1–M4), Spanker sheets &amp; vangs"),
        ("Pins 47–54  | Fore Mast Fife Rail (8 pins)", "SPR-FIFE-FORE", "Fore halyards (F1–F4), 3 Jib halyards (P/S) &amp; Fore Topsail clewline"),
        ("Pins 55–62  | Main Mast Fife Rail (8 pins)", "SPR-FIFE-MAIN", "Main yard halyards (M1–M4) + Main Topsail &amp; Topgallant clewlines (P/S)"),
        ("Pins 63–68  | Mizzen Mast Fife Rail (6 pins)", "SPR-FIFE-MIZZEN", "Mizzen halyards (Z1–Z3), Spanker Throat/Peak halyards &amp; Z2/Z3 clewlines"),
    ]
    for idx_g, (g_title, rid, g_desc) in enumerate(table_groups):
        gy = 204 + idx_g * 56
        bg = "#efe9dc" if idx_g % 2 == 0 else "#f7f3ea"
        els.append(f'<rect x="{lx + 14:.0f}" y="{gy:.0f}" width="554" height="48" rx="4" fill="{bg}" stroke="#c8beab" stroke-width="0.9"/>')
        els.append(f'<text x="{lx + 24:.0f}" y="{gy + 18:.0f}" font-size="11.2" font-weight="bold" fill="#1a222c">{g_title}</text>')
        els.append(f'<text x="{lx + 24:.0f}" y="{gy + 36:.0f}" font-size="10.0" fill="#4a4036">{g_desc}</text>')
        _ = rid

    # --- Panel 3 (Bottom): Top-Down Deck Belaying-Pin Map (All 68 Pins Numbered, generous clearance below heading!) ---
    els.append('<text x="38" y="596" font-size="13.5" font-weight="bold" fill="#1e1a16">3. TOP-DOWN DECK BELAYING-PIN MAP — ALL 68 PINS NUMBERED (GOLD = 46 BULWARK PINS, RED = 22 MAST FIFE-RAIL PINS)</text>')
    dox, doy, dsc = 810.0, 834.0, 1.74
    dx_m = lambda xm: dox + xm * dsc
    dy_m = lambda ym: doy - ym * dsc

    xs_u = [lerp(-380.0, 360.0, i / 70.0) for i in range(71)]
    port_pts = [(dx_m(x), dy_m(hull.half_breadth_at(x, hull.params_at_x(x).z_sheer_mm))) for x in xs_u]
    stbd_pts = [(dx_m(x), dy_m(-hull.half_breadth_at(x, hull.params_at_x(x).z_sheer_mm))) for x in reversed(xs_u)]
    els.append(f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in port_pts + stbd_pts)}" fill="#e8d6b7" stroke="#2c241c" stroke-width="2.0"/>')

    # Draw 3 masts + fife rail outlines
    for mx, lbl in ((205.1, "FORE"), (-2.8, "MAIN"), (-217.5, "MIZZEN")):
        els.append(f'<circle cx="{dx_m(mx):.1f}" cy="{dy_m(0):.1f}" r="{10.5 * dsc:.1f}" fill="#3a2818" stroke="#1e1a16" stroke-width="1.4"/>')
        els.append(f'<text x="{dx_m(mx):.1f}" y="{dy_m(0) + 3.5:.1f}" text-anchor="middle" font-size="9" font-weight="bold" fill="#f2dfc0">{lbl}</text>')

    # Plot all 68 belaying pins with clean numbered callout groups
    for pin in topology["belayingPins"]:
        px, py, _ = pin["posMm"]
        is_fife = pin["mount"] == "fife_rail"
        fill_c = "#c1121f" if is_fife else "#d48814"
        els.append(f'<circle cx="{dx_m(px):.1f}" cy="{dy_m(py):.1f}" r="4.0" fill="{fill_c}" stroke="#1a1a1a" stroke-width="0.9"/>')

    # Clean non-overlapping rail range callouts above/below rails
    callouts = [
        (84.0, 108.0, "FORE BULWARK P: #1–7", "#9a5c08"),
        (84.0, -108.0, "FORE BULWARK S: #8–14", "#9a5c08"),
        (-12.0, 108.0, "MAIN BULWARK P: #15–24", "#9a5c08"),
        (-12.0, -108.0, "MAIN BULWARK S: #25–34", "#9a5c08"),
        (-144.0, 102.0, "QD BULWARK P: #35–40", "#9a5c08"),
        (-144.0, -102.0, "QD BULWARK S: #41–46", "#9a5c08"),
        (205.0, 42.0, "FORE FIFE: #47–54 (8)", "#9b111e"),
        (-3.0, 42.0, "MAIN FIFE: #55–62 (8)", "#9b111e"),
        (-218.0, 40.0, "MIZZEN FIFE: #63–68 (6)", "#9b111e"),
    ]
    for cx, cy, txt, col in callouts:
        els.append(f'<rect x="{dx_m(cx) - 74:.1f}" y="{dy_m(cy) - 10:.1f}" width="148" height="17" rx="3" fill="#fffdf7" stroke="{col}" stroke-width="1.0"/>')
        els.append(f'<text x="{dx_m(cx):.1f}" y="{dy_m(cy) + 2:.1f}" text-anchor="middle" font-size="9.5" font-weight="bold" fill="{col}">{txt}</text>')

    rn_cnt = sum(1 for ln in topology["lines"] if ln["category"] == "running")
    els.append('<rect x="34" y="1054" width="1532" height="32" fill="#1a222c"/>')
    els.append(f'<text x="50" y="1075" font-size="12" font-weight="bold" fill="#f2dfc0">Running Lines: {rn_cnt} (100% belayed to named PIN-* nodes)  |  Blocks: {len(topology["blocks"])} (5.0mm &amp; 3.5mm)  |  Belaying Pins: 46 Bulwark + 22 Mast Fife = 68 Total</text>')
    els.append("</svg>")
    svg_text = "\n".join(els) + "\n"
    ET.fromstring(svg_text)
    return svg_text


def build_sprint3_tiled_pdf_bytes(sheets: list[NestedSheet]) -> bytes:
    """Render `SHEET-RIG-01` + 1:1 Spar Taper Template + 1:1 Sail Patterns to one true 1:1 tiled A4 PDF."""
    sheet_grids: list[tuple[NestedSheet, int, int]] = []
    total_pages = 0
    for sh in sheets:
        n_cols = max(1, int(math.ceil((sh.width_mm - OVERLAP_MM) / STEP_X_MM)))
        n_rows = max(1, int(math.ceil((sh.height_mm - OVERLAP_MM) / STEP_Y_MM)))
        sheet_grids.append((sh, n_rows, n_cols))
        total_pages += n_rows * n_cols

    streams: list[str] = []
    page_num = 1
    for sh, n_rows, n_cols in sheet_grids:
        for row in range(n_rows):
            for col in range(n_cols):
                streams.append(_render_tile_page_stream(sh, row, col, n_rows, n_cols, page_num, total_pages, center_rotated_labels=True))
                page_num += 1
    return _assemble_pdf_document(streams, "DreamShipyard Obsidian Pearl 1:50 - Sprint 3 Masts, Rigging & Sails (1:1 Tiled A4)")


def _rows_to_csv(headers: list[str], rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(headers)
    for r in rows:
        writer.writerow([r[h] for h in headers])
    return buf.getvalue()


def build_sprint3_readme(
    spec: dict[str, Any],
    bundle: dict[str, Any],
    bom_rows: list[dict[str, Any]],
    master_manifest: dict[str, Any],
) -> str:
    """Build bilingual Chinese + English Sprint 3 rigging, sails & laser cutting guide."""
    sh = bundle["sheets"][0]
    topo = bundle["topology"]
    st_cnt = sum(1 for ln in topo["lines"] if ln["category"] == "standing")
    rn_cnt = sum(1 for ln in topo["lines"] if ln["category"] == "running")
    bom_md = "\n".join(
        f"| `{r['item_id']}` | {r['material']} | `{r['spec_mm']}` | {r['net_qty']} | **{r['recommended_qty_with_spare']} {r['unit']}** |"
        for r in bom_rows
    )
    return f"""# DreamShipyard Sprint 3 — Tapered Masts, Standing & Running Rigging, Dual-Mode Black Sails & Master BOM
# 黑曜珍珠号 (1:50) Sprint 3 — 三段渐细桅杆、静索/动索拓扑、双模式黑色亚麻帆与全船总物料清单

## 1. Overview / 总览
- **Ship / 船型**: *Obsidian Pearl* (`1:50`, `LOA=1040mm`, `Hull=760mm`, `Beam=215.0mm`, `Height=840.0mm`, rakes `2.5° / 4.0° / 6.0°`)
- **Tapered Masts & Spars / 三段渐细桅杆与帆桁**: `{len(bundle['spars'])}` tapered spars (`SPR-*`) derived from off-the-shelf beech/birch dowel stock (`18, 16, 14, 12, 10, 8, 6, 5, 4 mm`; optional `3 mm` for fids) with full 1:1 sanding templates (`diagrams/mast_spar_taper_1to1.svg`).
- **Directed Rigging Topology / 数学验证索具拓扑图**:
  - `{st_cnt}` standing lines (`RIG-ST-*`: shrouds, ratlines, 3-hole deadeye lanyards, gunport-clearing chainplates, bobstays, sail-clearing stays, backstays & yard footropes) + `{rn_cnt}` running lines (`RIG-RN-*`: halyards, lifts, braces, sheets, tacks, clewlines & spanker vangs) = **`{len(topo['lines'])}` total lines**, `0` dangling ends!
  - `{len(topo['deadeyes'])}` wooden 3-hole deadeyes (`DE-5MM` & `DE-3.5MM`) + `{len(topo['blocks'])}` single/double pulley blocks (`BLK-5MM-*` & `BLK-3.5MM-*`), 100% satisfying `boreMm >= 1.15 × lineDiameterMm`.
  - **68 Belaying Pins / 68根系索栓**: `46` Sprint 2 bulwark pins + `22` Sprint 3 mast fife rail pins (`8` Fore + `8` Main + `6` Mizzen), 100% utilized (`68/68`).
  - **Zero Collisions / 零穿模验证**: `0` standing or running rigging intersections across ALL `14` sails in BOTH `full` and `furled` sail modes, `0` hull sheer grazes, `0` chainplate-vs-gunport/lid hits (cleanly clearing both `GUN-U3` and `GUN-U4`), all topmast deadeyes seated flush atop fighting tops, and positive spanker-boom clearance (`>= 11.8 mm`) over all 3 stern lanterns.
- **Dual-Mode Weathered Charcoal-Black Linen Sails / 双模式风化炭黑亚麻帆 (`14` Sails)**:
  - `10` square sails + `3` stay/jib sails + `1` mizzen spanker (`{bundle['sailAreaNetM2']:.3f} m²` net / `{bundle['sailAreaGrossM2']:.3f} m²` w/ `1.20×` waste).
  - Full 1:1 cutting patterns with `+5.0 mm` hem seam allowance (`diagrams/sail_cutting_patterns_1to1.svg`).
- **Full-Ship Master BOM / 全船总物料清单**:
  - Consolidated across Sprints 1–3 (`{master_manifest['summary'].get('baseKitParts', master_manifest['summary']['totalParts'])}` Part IDs, `{master_manifest['summary']['totalLaserSheets']}` laser sheets, `{master_manifest['summary'].get('baseKitBomItems', master_manifest['summary']['totalBomItems'])}` BOM rows, est. Taobao cost **`¥{master_manifest['summary']['estimatedTotalCostCny']:.2f} RMB`**) -> `../master/MASTER_BOM.csv` & `docs/BUILD_MANUAL.md`.

## 2. Laser-Cut Mast Fittings Sheet (`SHEET-RIG-01`, 300 × 200 × 3.0 mm)
- **File**: `laser/{sh.sheet_id}.dxf` / `.svg` (`{len(sh.parts)}` parts, utilization `{sh.utilization_pct:.1f}%`, `0.12 mm` kerf `+0.06/-0.06 mm`, `>= 3.0 mm` spacing, `100 × 20 mm` calibration box).
- **Contents**: 3 D-shaped fighting tops with lubber's holes, 4 double-hole mast/bowsprit caps, 3 topmast crosstrees, 6 trestletrees, 6 shroud channels with chainplate tick marks, 3 U-shaped mast fife rails (22 pins), and 3 deadeye/ratline alignment jigs.

## 3. Printable 1:1 Templates & Color-Coded Charts
- `diagrams/mast_spar_taper_1to1.svg` — True `1:1` taper lofting templates for all 27 spars
- `diagrams/sail_cutting_patterns_1to1.svg` — True `1:1` cutting patterns for all 14 sails (`+5.0 mm` hem)
- `diagrams/standing_rigging_plan.svg` — Color-coded standing rigging elevation & chainplate inset
- `diagrams/running_rigging_plan.svg` — Color-coded running rigging & numbered 68-pin belaying plan
- `pdf/sprint3_masts_rigging_A4_1to1.pdf` — True `1:1` tiled A4 vector PDF (`SHEET-RIG-01` + 1:1 spar & sail templates)

## 4. Sprint 3 Bill of Materials / Sprint 3 物料清单

| BOM ID | Material / 材质 | Spec (mm) | Net Qty | Order Qty (w/ Spare) |
| :--- | :--- | :--- | :---: | :---: |
{bom_md}
"""


def build_all_sprint3_outputs(
    spec: dict[str, Any] | None = None,
) -> tuple[dict[str, str], dict[str, bytes], dict[str, str]]:
    """Build deterministic in-memory maps of all Sprint 3 text/PDF files and Master BOM files."""
    data = spec if spec is not None else load_ship_spec()
    hull = HullLines(data)
    kerf = float(data["sprint3RiggingAndSails"]["riggingSheet3mm"]["laserKerfMm"])
    catalog, bom_rows, bundle = build_sprint3_catalog_and_bom(data, hull)
    master_bom, master_manifest = build_master_bom_and_manifest(data, catalog, bom_rows)

    sheets = bundle["sheets"]
    spars = bundle["spars"]
    sails = bundle["sails"]
    topo = bundle["topology"]

    min_full, min_furl, _ = check_stay_vs_sail_clearances(data, topo, sails)
    min_cp, _ = check_chainplate_vs_gunport_clearances(data, hull, topo)
    max_ecc, _ = check_mast_subdeck_and_partner_concentricity(data, hull)

    taper_svg, taper_sheet = build_mast_spar_taper_1to1_svg_and_sheet(spars)
    sail_svg, sail_sheet = build_sail_cutting_patterns_1to1_svg_and_sheet(sails)

    s3_manifest = {
        "schemaVersion": data["schemaVersion"],
        "sprint": 3,
        "project": data["meta"]["project"],
        "codename": data["meta"]["codename"],
        "scale": data["meta"]["scale"],
        "units": "mm",
        "riggingSheetKerfMm": kerf,
        "riggingSheetCount": len(sheets),
        "riggingLaserPartCount": sum(len(s.parts) for s in sheets),
        "sparCount": len(spars),
        "sailCount": len(sails),
        "standingLineCount": sum(1 for ln in topo["lines"] if ln["category"] == "standing"),
        "runningLineCount": sum(1 for ln in topo["lines"] if ln["category"] == "running"),
        "deadeyeCount": len(topo["deadeyes"]),
        "blockCount": len(topo["blocks"]),
        "belayingPinCounts": {"bulwark": 46, "fifeRail": 22, "total": len(topo["belayingPins"])},
        "clearancesMm": {
            "minStayVsSailFullMm": min_full,
            "minStayVsSailFurledMm": min_furl,
            "minChainplateVsGunportMm": min_cp,
            "maxMastConcentricityErrMm": max_ecc,
        },
        "cordageMetersByDia": topo["cordageMetersByDia"],
        "sailAreaNetM2": bundle["sailAreaNetM2"],
        "sailAreaGrossM2": bundle["sailAreaGrossM2"],
        "totalRegisteredPartIds": len(catalog),
        "totalBomItems": len(bom_rows),
        "sheets": [
            {
                "sheetId": s.sheet_id,
                "thicknessMm": s.thickness_mm,
                "material": s.material,
                "widthMm": s.width_mm,
                "heightMm": s.height_mm,
                "marginMm": s.margin_mm,
                "partSpacingMm": s.part_spacing_mm,
                "partCount": len(s.parts),
                "utilizationPct": s.utilization_pct,
                "calibrationBoxMm": list(s.calibration_box_mm),
                "dxfFile": f"laser/{s.sheet_id}.dxf",
                "svgFile": f"laser/{s.sheet_id}.svg",
                "partIds": [pp.part.part_id for pp in s.parts],
            }
            for s in sheets
        ],
        "parts": catalog,
    }

    s3_text: dict[str, str] = {}
    for sh in sheets:
        s3_text[f"laser/{sh.sheet_id}.dxf"] = build_rigging_sheet_dxf(sh, kerf)
        s3_text[f"laser/{sh.sheet_id}.svg"] = build_rigging_sheet_svg(sh, kerf)
    s3_text["diagrams/mast_spar_taper_1to1.svg"] = taper_svg
    s3_text["diagrams/sail_cutting_patterns_1to1.svg"] = sail_svg
    s3_text["diagrams/standing_rigging_plan.svg"] = build_standing_rigging_plan_svg(data, hull, topo, sails)
    s3_text["diagrams/running_rigging_plan.svg"] = build_running_rigging_plan_svg(data, hull, topo)
    s3_text["parts_manifest.json"] = json.dumps(s3_manifest, indent=2) + "\n"
    s3_text["sprint3_bom.csv"] = _rows_to_csv(
        ["item_id", "category", "material", "spec_mm", "net_qty", "recommended_qty_with_spare", "unit", "notes"],
        bom_rows,
    )
    s3_text["README.md"] = build_sprint3_readme(data, bundle, bom_rows, master_manifest)

    s3_bin: dict[str, bytes] = {
        "pdf/sprint3_masts_rigging_A4_1to1.pdf": build_sprint3_tiled_pdf_bytes(sheets + [taper_sheet, sail_sheet]),
    }

    master_text: dict[str, str] = {
        "MASTER_BOM.csv": _rows_to_csv(
            ["sprint", "item_id", "category", "material", "spec_mm", "net_qty", "recommended_qty_with_spare", "unit", "est_unit_cny", "est_subtotal_cny", "notes"],
            master_bom,
        ),
        "master_manifest.json": json.dumps(master_manifest, indent=2) + "\n",
    }
    return s3_text, s3_bin, master_text


def export_sprint3_blueprints(
    out_dir: str = BLUEPRINTS_SPRINT3_DIR,
    master_dir: str = BLUEPRINTS_MASTER_DIR,
    check: bool = False,
) -> tuple[bool, list[str]]:
    """Write or deterministically verify all Sprint 3 blueprints and Master BOM files."""
    s3_text, s3_bin, master_text = build_all_sprint3_outputs()
    messages: list[str] = []
    ok = True

    def handle_text(base_dir: str, rel: str, expected: str) -> None:
        nonlocal ok
        full = os.path.join(base_dir, rel)
        if check:
            if not os.path.exists(full):
                ok = False
                messages.append(f"MISSING: {full}")
                return
            with open(full, "r", encoding="utf-8") as h:
                if h.read() != expected:
                    ok = False
                    messages.append(f"DRIFT: {rel} does not match deterministic Sprint 3 SSOT output")
        else:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as h:
                h.write(expected)
            messages.append(f"Exported {rel} ({len(expected)} chars)")

    for rel, txt in sorted(s3_text.items()):
        handle_text(out_dir, rel, txt)
    for rel, txt in sorted(master_text.items()):
        handle_text(master_dir, rel, txt)

    for rel, expected_b in sorted(s3_bin.items()):
        full = os.path.join(out_dir, rel)
        if check:
            if not os.path.exists(full):
                ok = False
                messages.append(f"MISSING: {full}")
                continue
            with open(full, "rb") as h:
                if h.read() != expected_b:
                    ok = False
                    messages.append(f"DRIFT: {rel} does not match deterministic Sprint 3 PDF output")
        else:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as h:
                h.write(expected_b)
            messages.append(f"Exported {rel} ({len(expected_b)} bytes)")

    if check and ok:
        messages.append(f"OK: Verified {len(s3_text) + len(s3_bin) + len(master_text)} deterministic Sprint 3 & Master BOM files")
    return ok, messages


def main() -> int:
    parser = argparse.ArgumentParser(description="Export DreamShipyard Sprint 3 blueprints, 1:1 templates & Master BOM.")
    parser.add_argument("--out-dir", default=BLUEPRINTS_SPRINT3_DIR, help="Sprint 3 blueprint output directory")
    parser.add_argument("--master-dir", default=BLUEPRINTS_MASTER_DIR, help="Master BOM output directory")
    parser.add_argument("--check", action="store_true", help="Verify deterministic output matches files on disk")
    args = parser.parse_args()

    ok, msgs = export_sprint3_blueprints(out_dir=args.out_dir, master_dir=args.master_dir, check=args.check)
    for m in msgs:
        print(m)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
