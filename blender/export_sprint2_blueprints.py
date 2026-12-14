"""
Pure-Python Sprint 2 Blueprint Exporter:
  - 1.0 mm Pearwood 300x200 mm Laser-Cut DXF (R12) & SVG sheets (`blueprints/sprint2/laser/`)
  - True 1:1 Tiled A4 Vector PDF (`blueprints/sprint2/pdf/sprint2_details_1mm_A4_1to1.pdf`)
  - Hull Planking Map & 4-Butt Shift SVG (`blueprints/sprint2/diagrams/hull_planking_map.svg`)
  - Deck Planking, Cutaway & 3-Lantern LED Routing SVG (`blueprints/sprint2/diagrams/deck_planking_and_cutaway.svg`)
  - 100% Part-ID <-> BOM Manifest (`parts_manifest.json`), BOM (`sprint2_bom.csv`), & Bilingual README (`README.md`)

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

from blueprint_nesting import NestedSheet, apply_kerf_to_placed_part
from export_laser_cut import _dxf_line, _dxf_polyline, _dxf_text, _svg_pts, _xml_escape
from export_tiled_pdf import OVERLAP_MM, STEP_X_MM, STEP_Y_MM, _assemble_pdf_document, _render_tile_page_stream
from hull_lines import HullLines
from ship_spec import BLUEPRINTS_SPRINT2_DIR, deck_z_at_mm, lerp, load_ship_spec
from sprint2_parts import (
    build_sprint2_catalog_and_bom,
    get_sprint2_ordnance_ports,
    nest_sprint2_pearwood_sheets,
)


def build_pearwood_sheet_dxf(sheet: NestedSheet, kerf_mm: float) -> str:
    """Serialize one 300x200mm 1mm pearwood nested sheet to ASCII DXF R12 (mm)."""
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
        th = 6.0 if k == 5 else 3.5
        _dxf_line(lines, "ENGRAVE_LINE", (tx, cy0), (tx, cy0 + th))
    _dxf_text(lines, "ENGRAVE_TEXT", "CAL 100.0 x 20.0 mm", 0.5 * (cx0 + cx1), cy0 + 12.5, 3.4)

    hdr1 = f"OBSIDIAN PEARL 1:50 | {sheet.sheet_id} (1.0mm PEARWOOD)"
    hdr2 = f"KERF {kerf_mm:.2f}mm (+0.06/-0.06) | RED=CUT BLUE=ENGRAVE"
    _dxf_text(lines, "ENGRAVE_TEXT", hdr1, 98.0, sheet.height_mm - 12.0, 3.2)
    _dxf_text(lines, "ENGRAVE_TEXT", hdr2, 98.0, sheet.height_mm - 19.5, 2.7)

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


def build_pearwood_sheet_svg(sheet: NestedSheet, kerf_mm: float) -> str:
    """Serialize one 300x200mm 1mm pearwood nested sheet to true 1:1 millimeter SVG."""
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
    engrave_text_els.append(
        f'  <text x="{0.5 * (cx0 + cx1):.4f}" y="{sh - (cy0 + 11.5):.4f}" font-size="3.6" text-anchor="middle">CAL 100.0 x 20.0 mm</text>'
    )
    engrave_text_els.append(
        f'  <text x="8.0000" y="{13.5:.4f}" font-size="3.8" font-weight="bold">{_xml_escape(f"OBSIDIAN PEARL 1:50 | {sheet.sheet_id} (1.0mm PEARWOOD)")}</text>'
    )
    engrave_text_els.append(
        f'  <text x="8.0000" y="{20.5:.4f}" font-size="3.1">{_xml_escape(f"KERF {kerf_mm:.2f}mm (+0.06/-0.06) | {len(sheet.parts)} PARTS | RED=CUT BLUE=ENGRAVE")}</text>'
    )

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


def build_sprint2_tiled_pdf_bytes(sheets: list[NestedSheet]) -> bytes:
    """Render 300x200mm pearwood sheets to true 1:1 tiled A4 PDF (kerf=0.0mm nominal)."""
    sw = sheets[0].width_mm
    sh = sheets[0].height_mm
    n_cols = max(1, int(math.ceil((sw - OVERLAP_MM) / STEP_X_MM)))
    n_rows = max(1, int(math.ceil((sh - OVERLAP_MM) / STEP_Y_MM)))
    total_pages = len(sheets) * n_rows * n_cols
    streams: list[str] = []
    page_num = 1
    for sheet in sheets:
        for row in range(n_rows):
            for col in range(n_cols):
                streams.append(_render_tile_page_stream(sheet, row, col, n_rows, n_cols, page_num, total_pages))
                page_num += 1
    return _assemble_pdf_document(streams, "DreamShipyard Obsidian Pearl 1:50 - Sprint 2 1mm Pearwood Details (1:1 Tiled A4)")


def build_hull_planking_map_svg(spec: dict[str, Any], hull: HullLines, hull_plk: dict[str, Any]) -> str:
    """Build museum-grade Hull Planking Belt, Taper Table & 4-Butt Shift Workshop Diagram SVG."""
    w, h = 1600.0, 1120.0
    els: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}">',
        '<defs><style>text { font-family: Helvetica, Arial, sans-serif; }</style></defs>',
        f'<rect width="{w:.0f}" height="{h:.0f}" fill="#f7f3ea"/>',
        f'<rect x="18" y="18" width="{w - 36:.0f}" height="{h - 36:.0f}" fill="none" stroke="#2c241c" stroke-width="2.2"/>',
        '<rect x="24" y="24" width="1552" height="58" fill="#1e242c"/>',
        '<text x="42" y="50" font-size="21" font-weight="bold" fill="#f2dfc0">DREAMSHIPYARD OBSIDIAN PEARL (1:50) — SPRINT 2 HULL DOUBLE-PLANKING &amp; 4-BUTT SHIFT MAP</text>',
        f'<text x="42" y="71" font-size="12.5" fill="#b8c8d8">1st Planking: 1.5x5.0mm Basswood ({hull_plk["firstPlanking"]["recommendedStrips1000mm"]} strips)  |  2nd Planking: 0.6x4.0mm Charred-Oak ({hull_plk["secondPlanking"]["recommendedStrips1000mm"]} strips)  |  Rubbing Wales: 1.2x4.5mm  |  100% Butts on BH-01..17</text>',
    ]

    # --- Panel 1: Side Elevation Planking Belt & Wales Map ---
    ox, oy, sc = 780.0, 428.0, 1.06
    sx = lambda xm: ox + xm * sc
    sz = lambda zm: oy - zm * sc
    els.append('<text x="42" y="108" font-size="14" font-weight="bold" fill="#1e1a16">1. SHEER ELEVATION — PLANKING BELTS, RUBBING WALES (WALE-1/2), BOW DROPS, AFT STEALERS &amp; 28 GUNPORTS</text>')
    els.append(f'<line x1="{sx(-410):.1f}" y1="{sz(95):.1f}" x2="{sx(485):.1f}" y2="{sz(95):.1f}" stroke="#2c6788" stroke-width="1.2" stroke-dasharray="8,4"/>')
    els.append(f'<text x="{sx(483):.1f}" y="{sz(95) - 6:.1f}" text-anchor="end" font-size="10.5" font-weight="bold" fill="#2c6788">LWL Z=95mm</text>')

    stations = spec["hullLines"]["stations"]
    for st in stations:
        xm, zs = float(st["xMm"]), float(st["zSheerMm"])
        els.append(f'<line x1="{sx(xm):.1f}" y1="{sz(0):.1f}" x2="{sx(xm):.1f}" y2="{sz(zs):.1f}" stroke="#d5cbb8" stroke-width="0.9"/>')
        els.append(f'<text x="{sx(xm):.1f}" y="{sz(0) + 14:.1f}" text-anchor="middle" font-size="9" fill="#5e5448">{st["id"].replace("BH-", "")}</text>')

    # Hull outline & strake belt flow lines
    xs_f = [lerp(-380.0, 380.0, i / 76.0) for i in range(77)]
    sheer_pts = " ".join(f"{sx(x):.1f},{sz(hull.params_at_x(x).z_sheer_mm):.1f}" for x in xs_f)
    rab_pts = " ".join(f"{sx(x):.1f},{sz(hull.params_at_x(x).z_rabbet_mm):.1f}" for x in xs_f)
    keel_pts = " ".join(f"{sx(x):.1f},{sz(z):.1f}" for x, z in hull.external_keel_stem_polyline_xz())
    els.append(f'<polyline points="{keel_pts}" fill="none" stroke="#1e1a16" stroke-width="2.2"/>')
    els.append(f'<polyline points="{sheer_pts}" fill="none" stroke="#1e1a16" stroke-width="2.2"/>')
    els.append(f'<polyline points="{rab_pts}" fill="none" stroke="#785838" stroke-width="1.3"/>')

    # Draw 11 representative flowing strake belt curves from rabbet to sheer
    for k in range(1, 11):
        frac = k / 11.0
        pts = []
        for x in xs_f:
            p = hull.params_at_x(x)
            pts.append(f"{sx(x):.1f},{sz(lerp(p.z_rabbet_mm, p.z_sheer_mm, frac)):.1f}")
        col = "#9e7a4f" if frac < 0.45 else "#4c3b2c"
        els.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{col}" stroke-width="0.85" opacity="0.72"/>')

    # Rubbing Wales WALE-1 & WALE-2
    for wale in spec["sprint2HullAndFittings"]["doubleHullPlankingMm"]["rubbingWales"]:
        zm0, sf = float(wale["zMidMm"]), float(wale["sheerFactor"])
        w_pts = " ".join(
            f"{sx(x):.1f},{sz(zm0 + sf * (hull.params_at_x(x).z_sheer_mm - 178.0)):.1f}"
            for x in xs_f[1:-1]
        )
        els.append(f'<polyline points="{w_pts}" fill="none" stroke="#8f2419" stroke-width="3.6"/>')

    # Gunports (showing refined GUN-U3 in gold highlight!)
    lower_ports, upper_ports = get_sprint2_ordnance_ports(spec)
    pw, ph = 16.0 * sc, 15.0 * sc
    for gp in lower_ports + upper_ports:
        px, pz = sx(float(gp["xMm"])) - 0.5 * pw, sz(float(gp["zMm"])) - 0.5 * ph
        stroke_c = "#d48814" if gp["id"] == "GUN-U3" else "#1e1a16"
        sw_p = "2.2" if gp["id"] == "GUN-U3" else "1.1"
        els.append(f'<rect x="{px:.1f}" y="{pz:.1f}" width="{pw:.1f}" height="{ph:.1f}" fill="#1a1a1a" stroke="{stroke_c}" stroke-width="{sw_p}"/>')
    els.append(f'<rect x="{sx(24.5) - 120:.1f}" y="{sz(216) - 13:.1f}" width="240" height="17" rx="3" fill="#fffdf5" fill-opacity="0.92" stroke="#d48814" stroke-width="0.9"/>')
    els.append(f'<text x="{sx(24.5):.1f}" y="{sz(216):.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#9a5c08">GUN-U3 X=+24.5mm (clears 7th/8th chainplates)</text>')
    els.append(f'<line x1="{sx(24.5):.1f}" y1="{sz(216) + 4:.1f}" x2="{sx(24.5):.1f}" y2="{sz(163):.1f}" stroke="#d48814" stroke-width="1.1" stroke-dasharray="3,2"/>')

    # Callout boxes for Bow Drop Strakes & Aft Stealers
    els.append(f'<rect x="{sx(298):.1f}" y="{sz(258):.1f}" width="150" height="34" rx="4" fill="#fff7e2" stroke="#9e6b20" stroke-width="1.2"/>')
    els.append(f'<text x="{sx(298) + 75:.1f}" y="{sz(258) + 14:.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#6b440c">BOW DROP ZONE</text>')
    els.append(f'<text x="{sx(298) + 75:.1f}" y="{sz(258) + 27:.1f}" text-anchor="middle" font-size="9.5" fill="#6b440c">4 drops/side (BH-01..02)</text>')

    els.append(f'<rect x="{sx(-540):.1f}" y="{sz(185):.1f}" width="152" height="34" rx="4" fill="#eef6ff" stroke="#2c6788" stroke-width="1.2"/>')
    els.append(f'<text x="{sx(-540) + 76:.1f}" y="{sz(185) + 14:.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#1e4964">AFT STEALER ZONE</text>')
    els.append(f'<text x="{sx(-540) + 76:.1f}" y="{sz(185) + 27:.1f}" text-anchor="middle" font-size="9.5" fill="#1e4964">5-6 stealers (BH-12..17)</text>')

    # --- Panel 2: 4-Butt Plank Shift Pattern Matrix ---
    y_m0 = 468.0
    els.append(f'<text x="42" y="{y_m0:.1f}" font-size="14" font-weight="bold" fill="#1e1a16">2. SECOND PLANKING 4-BUTT SHIFT RULE (100% BUTTS LAND ON BULKHEAD CENTERS BH-01..BH-17, &gt;= 2-STATION STAGGER)</text>')
    x_tbl0, row_h = 115.0, 19.5
    col_w = 88.0
    for c_idx, st in enumerate(stations):
        cx = x_tbl0 + c_idx * col_w
        els.append(f'<line x1="{cx:.1f}" y1="{y_m0 + 18:.1f}" x2="{cx:.1f}" y2="{y_m0 + 18 + 8 * row_h:.1f}" stroke="#c8beab" stroke-width="1.0"/>')
        els.append(f'<text x="{cx:.1f}" y="{y_m0 + 14:.1f}" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#3a3026">{st["id"]}</text>')

    butts_list = hull_plk["secondPlanking"]["strakeButts"][:8]
    for r_idx, sb in enumerate(butts_list):
        ry = y_m0 + 22.0 + r_idx * row_h
        fill_r = "#dfd4c1" if r_idx % 2 == 0 else "#eae2d2"
        els.append(f'<rect x="{x_tbl0:.1f}" y="{ry:.1f}" width="{16 * col_w:.1f}" height="{row_h - 4:.1f}" fill="{fill_r}" stroke="#6c5844" stroke-width="0.9"/>')
        els.append(f'<text x="{x_tbl0 - 10:.1f}" y="{ry + 11.5:.1f}" text-anchor="end" font-size="10" font-weight="bold" fill="#2c241c">{sb["strakeId"]}</text>')
        for b_idx in sb["buttStationIndices"]:
            bx = x_tbl0 + b_idx * col_w
            els.append(f'<line x1="{bx:.1f}" y1="{ry:.1f}" x2="{bx:.1f}" y2="{ry + row_h - 4:.1f}" stroke="#b82218" stroke-width="3.0"/>')
            els.append(f'<circle cx="{bx:.1f}" cy="{ry + 0.5 * (row_h - 4):.1f}" r="3.2" fill="#b82218"/>')

    # --- Panel 3: Per-Station Girth & Taper Width Table (BH-01..BH-17) ---
    yt = 668.0
    els.append(f'<text x="42" y="{yt:.1f}" font-size="14" font-weight="bold" fill="#1e1a16">3. PER-STATION GIRTH, STRAKE COUNT &amp; TAPER WIDTH SCHEDULE (ALL DIMENSIONS IN mm, MIN WIDTH &gt;= 2.20 mm)</text>')
    headers = ["Station", "X (mm)", "Girth 1st", "Strakes 1st", "1st Width (5.0)", "Girth 2nd", "Strakes 2nd", "2nd Width (4.0)", "Drops / Stealers"]
    col_xs = [46, 155, 275, 405, 540, 710, 840, 975, 1145]
    els.append(f'<rect x="42" y="{yt + 10:.1f}" width="1516" height="22" fill="#2c343e"/>')
    for hx, htxt in zip(col_xs, headers):
        els.append(f'<text x="{hx:.1f}" y="{yt + 25:.1f}" font-size="11" font-weight="bold" fill="#f2dfc0">{htxt}</text>')

    st1 = hull_plk["firstPlanking"]["stations"]
    st2 = hull_plk["secondPlanking"]["stations"]
    for idx in range(len(st1)):
        ry = yt + 33.0 + idx * 20.6
        if idx % 2 == 1:
            els.append(f'<rect x="42" y="{ry:.1f}" width="1516" height="20.6" fill="#efe9dc"/>')
        r1, r2 = st1[idx], st2[idx]
        vals = [
            r1["stationId"],
            f"{r1['xMm']:+.1f}",
            f"{r1['girthMm']:.1f}",
            f"{r1['activeStrakesPerSide']}",
            f"{r1['taperedStrakeWidthMm']:.2f} mm",
            f"{r2['girthMm']:.1f}",
            f"{r2['activeStrakesPerSide']}",
            f"{r2['taperedStrakeWidthMm']:.2f} mm",
            f"{r2['bowDrops']} drops / {r2['aftStealers']} stealers",
        ]
        for vx, vtxt in zip(col_xs, vals):
            els.append(f'<text x="{vx:.1f}" y="{ry + 14.0:.1f}" font-size="10.5" fill="#1e1a16">{vtxt}</text>')

    # Footer Summary Strip
    els.append('<rect x="42" y="1058" width="1516" height="30" fill="#242a32"/>')
    summary = (
        f"1st Planking Min/Max: {hull_plk['firstPlanking']['computedMinWidthMm']:.2f} / {hull_plk['firstPlanking']['computedMaxWidthMm']:.2f} mm "
        f"({hull_plk['firstPlanking']['netLinearMeters']:.1f}m net)  |  "
        f"2nd Planking Min/Max: {hull_plk['secondPlanking']['computedMinWidthMm']:.2f} / {hull_plk['secondPlanking']['computedMaxWidthMm']:.2f} mm "
        f"({hull_plk['secondPlanking']['netLinearMeters']:.1f}m net)  |  "
        f"Wales: {hull_plk['rubbingWales']['netLinearMeters']:.1f}m net"
    )
    els.append(f'<text x="56" y="1078" font-size="12" font-weight="bold" fill="#f2dfc0">{_xml_escape(summary)}</text>')
    els.append("</svg>")
    svg_text = "\n".join(els) + "\n"
    ET.fromstring(svg_text)
    return svg_text


def build_deck_cutaway_and_led_svg(spec: dict[str, Any], hull: HullLines, deck_plk: dict[str, Any]) -> str:
    """Build Deck Planking, Removable Cutaway Framing, Lower Gun Deck & 3-Lantern LED Wire Routing SVG."""
    w, h = 1600.0, 1120.0
    cut = spec["sprint2HullAndFittings"]["camberedDecksAndCutawayMm"]["removableCutaway"]
    furn = spec["sprint2HullAndFittings"]["deckFurnitureMm"]
    led = spec["sprint2HullAndFittings"]["sternAndLanternsMm"]
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    lower_ports, upper_ports = get_sprint2_ordnance_ports(spec)

    els: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="0 0 {w:.0f} {h:.0f}">',
        '<defs><style>text { font-family: Helvetica, Arial, sans-serif; }</style></defs>',
        f'<rect width="{w:.0f}" height="{h:.0f}" fill="#f7f3ea"/>',
        f'<rect x="18" y="18" width="{w - 36:.0f}" height="{h - 36:.0f}" fill="none" stroke="#2c241c" stroke-width="2.2"/>',
        '<rect x="24" y="24" width="1552" height="58" fill="#1e242c"/>',
        '<text x="42" y="50" font-size="21" font-weight="bold" fill="#f2dfc0">DREAMSHIPYARD OBSIDIAN PEARL (1:50) — DECK PLANKING, REMOVABLE CUTAWAY &amp; STERN LED ROUTING</text>',
        f'<text x="42" y="71" font-size="12.5" fill="#b8c8d8">Weathered Teak 0.5x3.5mm ({deck_plk["recommendedStrips1000mm"]} strips, 0.25mm caulk, 5.5mm king plank)  |  Lift-Off Cutaway: BH-07..BH-10  |  3.0mm Internal Lantern LED Conduit</text>',
    ]

    # --- Left Top: Upper Weather / Forecastle / Quarter / Poop Deck Plan ---
    ox, oy1, sc = 560.0, 290.0, 1.24
    sx = lambda xm: ox + xm * sc
    sy1 = lambda ym: oy1 - ym * sc
    els.append('<text x="42" y="108" font-size="13.5" font-weight="bold" fill="#1e1a16">1. UPPER DECKS PLAN — STAGGERED 4-BUTT PLANKING, REMOVABLE CUTAWAY (DK-CUTAWAY-MAIN) &amp; DECK FURNITURE</text>')

    # Hull gunwale plan outline + SVG clipPath so deck plank lines NEVER overshoot bow/stern taper!
    xs_u = [lerp(-380.0, 360.0, i / 70.0) for i in range(71)]
    port_pts = [(sx(x), sy1(hull.half_breadth_at(x, hull.params_at_x(x).z_sheer_mm))) for x in xs_u]
    stbd_pts = [(sx(x), sy1(-hull.half_breadth_at(x, hull.params_at_x(x).z_sheer_mm))) for x in reversed(xs_u)]
    poly_hull = " ".join(f"{px:.1f},{py:.1f}" for px, py in port_pts + stbd_pts)
    els.append(f'<clipPath id="hullPlanClip"><polygon points="{poly_hull}"/></clipPath>')
    els.append(f'<polygon points="{poly_hull}" fill="#e6d3b3" stroke="#2c241c" stroke-width="2.0"/>')

    # Deck plank lines + king plank cleanly clipped inside hull outline
    els.append('<g clip-path="url(#hullPlanClip)">')
    for dy_mm in range(-84, 85, 8):
        els.append(f'<line x1="{sx(-385):.1f}" y1="{sy1(dy_mm):.1f}" x2="{sx(365):.1f}" y2="{sy1(dy_mm):.1f}" stroke="#9a7d58" stroke-width="0.65" opacity="0.58"/>')
    els.append(f'<rect x="{sx(-385):.1f}" y="{sy1(2.75):.1f}" width="{750.0 * sc:.1f}" height="{5.5 * sc:.1f}" fill="#c9a574" stroke="#5a4228" stroke-width="0.9"/>')
    els.append('</g>')
    els.append(f'<polygon points="{poly_hull}" fill="none" stroke="#2c241c" stroke-width="2.0"/>')

    # Deck break lines
    for bx, lbl in ((175.0, "FC BREAK"), (-85.0, "QD BREAK"), (-244.0, "POOP BREAK")):
        hb = hull.half_breadth_at(bx, 180.0)
        els.append(f'<line x1="{sx(bx):.1f}" y1="{sy1(hb):.1f}" x2="{sx(bx):.1f}" y2="{sy1(-hb):.1f}" stroke="#2c241c" stroke-width="2.2"/>')
        els.append(f'<text x="{sx(bx):.1f}" y="{sy1(hb) - 6:.1f}" text-anchor="middle" font-size="9" font-weight="bold" fill="#2c241c">{lbl}</text>')

    # Removable L-shaped cutaway (DK-CUTAWAY-MAIN) + 6 deck beams
    cx0, cx1 = float(cut["xMinMm"]), float(cut["xMaxMm"])
    cys, cypf, cynp, cxsp = float(cut["yStbdMm"]), float(cut["yPortForeMm"]), float(cut["yNotchPortMm"]), float(cut["xNotchSplitMm"])
    cut_poly = " ".join(
        f"{sx(px):.1f},{sy1(py):.1f}"
        for px, py in ((cx0, cys), (cx1, cys), (cx1, cypf), (cxsp, cypf), (cxsp, cynp), (cx0, cynp))
    )
    els.append(f'<polygon points="{cut_poly}" fill="#fff3c4" fill-opacity="0.88" stroke="#b82218" stroke-width="2.6" stroke-dasharray="6,3"/>')
    for bx in cut["deckBeamXMm"]:
        y_top = cypf if float(bx) >= cxsp else cynp
        els.append(f'<line x1="{sx(float(bx)):.1f}" y1="{sy1(cys):.1f}" x2="{sx(float(bx)):.1f}" y2="{sy1(y_top):.1f}" stroke="#7a3e14" stroke-width="2.2"/>')
    els.append(f'<rect x="{sx(-48):.1f}" y="{sy1(-22):.1f}" width="136" height="32" rx="4" fill="#fffdf5" fill-opacity="0.94" stroke="#b82218" stroke-width="1.2"/>')
    els.append(f'<text x="{sx(-48) + 68:.1f}" y="{sy1(-22) + 13:.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#9c1c14">DK-CUTAWAY-MAIN</text>')
    els.append(f'<text x="{sx(-48) + 68:.1f}" y="{sy1(-22) + 26:.1f}" text-anchor="middle" font-size="9" fill="#9c1c14">Lift-Off (BH-07..10)</text>')

    # Hatches, Mast Partners, Capstan, Helm, Belfry & Upper 12 Guns
    for ht in furn["hatches"]:
        hx, hy, hl, hw = float(ht["xCenterMm"]), float(ht["yCenterMm"]), float(ht["lengthMm"]), float(ht["widthMm"])
        els.append(f'<rect x="{sx(hx - 0.5 * hl):.1f}" y="{sy1(hy + 0.5 * hw):.1f}" width="{hl * sc:.1f}" height="{hw * sc:.1f}" fill="#5c4630" stroke="#1e1a16" stroke-width="1.3"/>')
    for mx, lbl in ((205.1, "FORE"), (-2.8, "MAIN"), (-217.5, "MIZ")):
        els.append(f'<circle cx="{sx(mx):.1f}" cy="{sy1(0):.1f}" r="{11.0 * sc:.1f}" fill="#322820" stroke="#d49b38" stroke-width="1.8"/>')
        els.append(f'<text x="{sx(mx):.1f}" y="{sy1(0) + 3.5:.1f}" text-anchor="middle" font-size="8.5" font-weight="bold" fill="#f2dfc0">{lbl}</text>')
    for gp in upper_ports:
        gx = float(gp["xMm"])
        yh = hull.half_breadth_at(gx, float(gp["zMm"]))
        for sgn in (1.0, -1.0):
            els.append(f'<rect x="{sx(gx - 5.3):.1f}" y="{sy1(sgn * (yh - 16.0) + 10.0):.1f}" width="{10.6 * sc:.1f}" height="{20.0 * sc:.1f}" fill="#7c4c26" stroke="#1e1a16" stroke-width="1.0"/>')

    # --- Left Bottom: Lower Gun Deck (DK-01) Plan with 16 Cannons ---
    oy2 = 760.0
    sy2 = lambda ym: oy2 - ym * sc
    els.append('<text x="42" y="572" font-size="13.5" font-weight="bold" fill="#1e1a16">2. LOWER GUN DECK (DK-01) PLAN — 16 HEAVY NAVAL CANNONS (GUN-L1..L8 P/S) &amp; CUTAWAY VIEW WINDOW</text>')
    dk1 = decks["DK-01_lower_gundeck"]
    xs_l = [lerp(float(dk1["xStartMm"]), float(dk1["xEndMm"]), i / 60.0) for i in range(61)]
    lp_pts = [(sx(x), sy2(hull.half_breadth_at(x, deck_z_at_mm(dk1, x)) - 4.0)) for x in xs_l]
    ls_pts = [(sx(x), sy2(-(hull.half_breadth_at(x, deck_z_at_mm(dk1, x)) - 4.0))) for x in reversed(xs_l)]
    els.append(f'<polygon points="{" ".join(f"{px:.1f},{py:.1f}" for px, py in lp_pts + ls_pts)}" fill="#d9c09c" stroke="#2c241c" stroke-width="2.0"/>')

    # Station bulkhead lines + 4-butt staggered deck joints
    dk1_info = next(d for d in deck_plk["decks"] if d["deckId"] == "DK-01_lower_gundeck")
    for b_x in dk1_info["supportBeamsXMm"]:
        hb = hull.half_breadth_at(b_x, deck_z_at_mm(dk1, b_x)) - 4.5
        els.append(f'<line x1="{sx(b_x):.1f}" y1="{sy2(hb):.1f}" x2="{sx(b_x):.1f}" y2="{sy2(-hb):.1f}" stroke="#9a8c78" stroke-width="0.9" stroke-dasharray="3,2"/>')
    for sb in dk1_info["strakeButts"][:14]:
        for sgn in (1.0, -1.0):
            ym = sgn * sb["yCenterMm"]
            for bx in sb["buttXMm"]:
                els.append(f'<circle cx="{sx(bx):.1f}" cy="{sy2(ym):.1f}" r="1.8" fill="#4c3824"/>')

    # Highlight cutaway projection on lower gun deck
    cut_poly2 = " ".join(
        f"{sx(px):.1f},{sy2(py):.1f}"
        for px, py in ((cx0, cys), (cx1, cys), (cx1, cypf), (cxsp, cypf), (cxsp, cynp), (cx0, cynp))
    )
    els.append(f'<polygon points="{cut_poly2}" fill="#fff8d6" fill-opacity="0.45" stroke="#b82218" stroke-width="2.2" stroke-dasharray="6,3"/>')

    # 16 Lower-deck cannons + breeching ropes
    for gp in lower_ports:
        gx, gz = float(gp["xMm"]), float(gp["zMm"])
        yh = hull.half_breadth_at(gx, gz)
        for sgn in (1.0, -1.0):
            yc = sgn * (yh - 19.0)
            els.append(f'<rect x="{sx(gx - 6.5):.1f}" y="{sy2(yc + 13.0):.1f}" width="{13.0 * sc:.1f}" height="{26.0 * sc:.1f}" fill="#6e3f1d" stroke="#1e1a16" stroke-width="1.1"/>')
            els.append(f'<line x1="{sx(gx):.1f}" y1="{sy2(sgn * (yh - 26.0)):.1f}" x2="{sx(gx):.1f}" y2="{sy2(sgn * (yh + 18.0)):.1f}" stroke="#222222" stroke-width="3.2"/>')
        els.append(f'<text x="{sx(gx):.1f}" y="{sy2(yh + 24):.1f}" text-anchor="middle" font-size="9" font-weight="bold" fill="#2c241c">{gp["id"]}</text>')

    # --- Right Panel: Stern Castle & 3-Lantern 3.0mm LED Wire Routing Section ---
    rx0, ry0, rsc = 1130.0, 120.0, 1.92
    els.append(f'<rect x="{rx0 - 18:.1f}" y="{ry0 - 16:.1f}" width="458" height="946" fill="#fcfaf5" stroke="#5a4e40" stroke-width="1.4"/>')
    els.append(f'<text x="{rx0:.1f}" y="{ry0 + 6:.1f}" font-size="13.5" font-weight="bold" fill="#1e1a16">3. STERN CASTLE &amp; 3-LANTERN LED WIRE ROUTING</text>')
    els.append(f'<text x="{rx0:.1f}" y="{ry0 + 24:.1f}" font-size="11" fill="#5a4e40">3.0 mm Internal Warm-LED Conduit (Taffrail -&gt; Sternpost -&gt; Hull)</text>')

    # Shifted section mapper so all lantern & conduit labels stay strictly inside Panel 3 with zero overlap
    lx_m = lambda xm: rx0 + (xm + 474.0) * rsc
    lz_m = lambda zm: 930.0 - zm * rsc
    stn = spec["sternCastle"]
    stern_poly = " ".join(
        f"{lx_m(px):.1f},{lz_m(pz):.1f}"
        for px, pz in (
            (-380.0, 0.0),
            (-380.0, 138.0),
            (float(stn["transomTopXMm"]), float(stn["transomTopZMm"])),
            (-350.0, 270.0),
            (-295.0, 250.0),
            (-295.0, 0.0),
        )
    )
    els.append(f'<polygon points="{stern_poly}" fill="#e8dfd0" stroke="#1e1a16" stroke-width="2.0"/>')
    rud = " ".join(f"{lx_m(x):.1f},{lz_m(z):.1f}" for x, z in hull.rudder_profile_xz())
    els.append(f'<polygon points="{rud}" fill="#c6b59d" stroke="#2c241c" stroke-width="1.5"/>')
    for tier in stn["galleryTiers"]:
        zc = float(tier["zCenterMm"])
        wh = float(tier["windowHeightMm"])
        tx = lerp(float(stn["transomBaseXMm"]), float(stn["transomTopXMm"]), (zc - 138.0) / 140.0)
        els.append(f'<rect x="{lx_m(tx - 2.0):.1f}" y="{lz_m(zc + 0.5 * wh):.1f}" width="{8.0 * rsc:.1f}" height="{wh * rsc:.1f}" fill="#f6c453" stroke="#8b5d16" stroke-width="1.4"/>')
    for lan in stn["lanterns"]:
        lx, zb, lh, lr = float(lan["xMm"]), float(lan["zBaseMm"]), float(lan["heightMm"]), float(lan["radiusMm"])
        els.append(f'<rect x="{lx_m(lx - lr):.1f}" y="{lz_m(zb + lh):.1f}" width="{2.0 * lr * rsc:.1f}" height="{lh * rsc:.1f}" fill="#f5b83d" fill-opacity="0.65" stroke="#8b5d16" stroke-width="1.8"/>')
    els.append(f'<text x="{lx_m(-405):.1f}" y="{lz_m(332):.1f}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#8b5d16">3x Pierced Hex Brass Lanterns</text>')

    # 3.0mm LED wire routing channel (highlighted orange-red conduit) with cleanly spaced callout pills
    route_pts = " ".join(f"{lx_m(px):.1f},{lz_m(pz):.1f}" for px, pz in led["ledWireRoutePointsXZ"])
    els.append(f'<polyline points="{route_pts}" fill="none" stroke="#d9480f" stroke-width="6.0" stroke-linecap="round" stroke-linejoin="round" opacity="0.32"/>')
    els.append(f'<polyline points="{route_pts}" fill="none" stroke="#d9480f" stroke-width="2.4" stroke-dasharray="6,3"/>')
    for px, pz in led["ledWireRoutePointsXZ"]:
        els.append(f'<circle cx="{lx_m(px):.1f}" cy="{lz_m(pz):.1f}" r="3.8" fill="#d9480f"/>')

    # Clean non-overlapping leader callouts
    els.append(f'<line x1="{lx_m(-416):.1f}" y1="{lz_m(274):.1f}" x2="{lx_m(-365):.1f}" y2="{lz_m(296):.1f}" stroke="#b03200" stroke-width="1.0"/>')
    els.append(f'<text x="{lx_m(-362):.1f}" y="{lz_m(296) + 3:.1f}" font-size="10" font-weight="bold" fill="#b03200">Lantern Feed (Z=274)</text>')
    els.append(f'<line x1="{lx_m(-392):.1f}" y1="{lz_m(240):.1f}" x2="{lx_m(-365):.1f}" y2="{lz_m(240):.1f}" stroke="#b03200" stroke-width="1.0"/>')
    els.append(f'<text x="{lx_m(-362):.1f}" y="{lz_m(240) + 3:.1f}" font-size="10" font-weight="bold" fill="#b03200">Taffrail/Gallery Drop</text>')
    els.append(f'<line x1="{lx_m(-340):.1f}" y1="{lz_m(92):.1f}" x2="{lx_m(-342):.1f}" y2="{lz_m(122):.1f}" stroke="#b03200" stroke-width="1.0"/>')
    els.append(f'<rect x="{lx_m(-352):.1f}" y="{lz_m(134):.1f}" width="128" height="17" rx="3" fill="#fcfbf7" stroke="#d9480f" stroke-width="0.9"/>')
    els.append(f'<text x="{lx_m(-352) + 64:.1f}" y="{lz_m(134) + 12:.1f}" text-anchor="middle" font-size="9.8" font-weight="bold" fill="#b03200">3mm Cavity Exit (Z=92)</text>')

    # Battery/Switch cavity callout placed cleanly below exit node (0 overlap!)
    els.append(f'<rect x="{lx_m(-350):.1f}" y="{lz_m(74):.1f}" width="124" height="44" rx="4" fill="#fff3e0" stroke="#d9480f" stroke-width="1.4"/>')
    els.append(f'<text x="{lx_m(-350) + 62:.1f}" y="{lz_m(74) + 18:.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#8f2900">LOWER HULL CAVITY</text>')
    els.append(f'<text x="{lx_m(-350) + 62:.1f}" y="{lz_m(74) + 33:.1f}" text-anchor="middle" font-size="9.5" fill="#8f2900">3V Coin/AAA LED Feed</text>')

    els.append('<rect x="42" y="1058" width="1516" height="30" fill="#242a32"/>')
    els.append(f'<text x="56" y="1078" font-size="12" font-weight="bold" fill="#f2dfc0">Deck Planking Total: {deck_plk["totalAreaMm2"]:.0f} mm^2  |  Net {deck_plk["netLinearMeters"]:.1f} m ({deck_plk["recommendedStrips1000mm"]}x 1000mm strips)  |  Cutaway Beams: BEAM-01..06  |  LED Channel: dia {led["ledWireChannelDiaMm"]:.1f} mm</text>')
    els.append("</svg>")
    svg_text = "\n".join(els) + "\n"
    ET.fromstring(svg_text)
    return svg_text


def build_sprint2_bom_csv(bom_rows: list[dict[str, Any]]) -> str:
    """Serialize Sprint 2 BOM rows deterministically to UTF-8 CSV."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["item_id", "category", "material", "spec_mm", "net_qty", "recommended_qty_with_spare", "unit", "notes"])
    for r in bom_rows:
        writer.writerow([r["item_id"], r["category"], r["material"], r["spec_mm"], r["net_qty"], r["recommended_qty_with_spare"], r["unit"], r["notes"]])
    return buf.getvalue()


def build_sprint2_manifest(
    spec: dict[str, Any],
    sheets: list[NestedSheet],
    catalog: list[dict[str, Any]],
    bom_rows: list[dict[str, Any]],
    hull_plk: dict[str, Any],
    deck_plk: dict[str, Any],
) -> dict[str, Any]:
    """Build deterministic Sprint 2 JSON manifest with 100% Part-ID <-> BOM mapping."""
    pw_cfg = spec["sprint2HullAndFittings"]["pearwoodSheet1mm"]
    u3_cfg = spec["sprint2HullAndFittings"]["ordnanceRefinementMm"]["gunU3ChainplatePolish"]
    return {
        "schemaVersion": spec["schemaVersion"],
        "sprint": 2,
        "project": spec["meta"]["project"],
        "codename": spec["meta"]["codename"],
        "scale": spec["meta"]["scale"],
        "units": "mm",
        "pearwoodKerfMm": float(pw_cfg["laserKerfMm"]),
        "pearwoodSheetCount": len(sheets),
        "pearwoodLaserPartCount": sum(len(s.parts) for s in sheets),
        "totalRegisteredPartIds": len(catalog),
        "totalBomItems": len(bom_rows),
        "gunU3Polish": u3_cfg,
        "plankingSummary": {
            "firstPlankingNetMeters": hull_plk["firstPlanking"]["netLinearMeters"],
            "firstPlankingMinWidthMm": hull_plk["firstPlanking"]["computedMinWidthMm"],
            "secondPlankingNetMeters": hull_plk["secondPlanking"]["netLinearMeters"],
            "secondPlankingMinWidthMm": hull_plk["secondPlanking"]["computedMinWidthMm"],
            "secondPlankingButtShift": hull_plk["secondPlanking"]["buttShiftRule"],
            "deckPlankingNetMeters": deck_plk["netLinearMeters"],
            "deckPlankingButtShift": deck_plk["buttShiftRule"],
        },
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


def build_sprint2_readme(
    spec: dict[str, Any],
    sheets: list[NestedSheet],
    hull_plk: dict[str, Any],
    deck_plk: dict[str, Any],
    bom_rows: list[dict[str, Any]],
) -> str:
    """Build bilingual Chinese + English Sprint 2 build & Taobao ordering guide."""
    rows = "\n".join(
        f"| `{s.sheet_id}` | `1.0 mm` | `Swiss Pearwood` | {len(s.parts)} | {s.utilization_pct:.1f}% | `laser/{s.sheet_id}.dxf` / `.svg` |"
        for s in sheets
    )
    bom_md = "\n".join(
        f"| `{r['item_id']}` | {r['material']} | `{r['spec_mm']}` | {r['net_qty']} | **{r['recommended_qty_with_spare']} {r['unit']}** |"
        for r in bom_rows
    )
    return f"""# DreamShipyard Sprint 2 — Double Planking, Cutaway Decks, Stern Castle, 28-Gun Ordnance & 1mm Pearwood Blueprints
# 黑曜珍珠号 (1:50) Sprint 2 — 双层蒙皮、可拆甲板剖面、船尾楼提灯、28门舰炮与 1mm 梨木激光切割图指南

## 1. Overview / 总览
- **Ship / 船型**: *Obsidian Pearl* (`1:50`, `LOA=1040mm`, `Hull=760mm`, `Beam=215.0mm`, `17` stations `BH-01..BH-17`, `28` dual-deck guns, `3` brass stern lanterns)
- **Double Hull Planking / 双层船壳蒙皮**:
  - **1st Planking / 第一层蒙皮**: `1.5 × 5.0 mm` basswood (`-2.10 mm` -> `-0.60 mm`), `{hull_plk['firstPlanking']['netLinearMeters']} m` net (`{hull_plk['firstPlanking']['recommendedStrips1000mm']}` strips of `1000 mm`, min taper `{hull_plk['firstPlanking']['computedMinWidthMm']:.2f} mm`).
  - **2nd Planking / 第二层蒙皮**: `0.6 × 4.0 mm` charred-oak/walnut veneer (`-0.60 mm` -> exact `0.00 mm` SSOT `215.0 mm` beam), `{hull_plk['secondPlanking']['netLinearMeters']} m` net (`{hull_plk['secondPlanking']['recommendedStrips1000mm']}` strips of `1000 mm`, min taper `{hull_plk['secondPlanking']['computedMinWidthMm']:.2f} mm`, **4-butt shift**, 100% butts strictly on `BH-01..BH-17`, `>= 2`-station stagger).
  - **Rubbing Wales / 护舷材**: `WALE-1` & `WALE-2` (`1.2 × 4.5 mm` proud chamfered charred oak, cleanly clear of every gunport sill).
- **Cambered Decks & Removable Cutaway / 弧面甲板与可拆中段剖面**:
  - `0.5 × 3.5 mm` weathered teak (`0.25 mm` black caulk, `5.5 mm` king plank), `{deck_plk['netLinearMeters']} m` net (`{deck_plk['recommendedStrips1000mm']}` strips).
  - **`DK-CUTAWAY-MAIN`** (`BH-07..BH-10`): Lift-off deck panel seated on 6 cambered oak beams (`BEAM-01..06`), exposing the fully planked Lower Gun Deck (`DK-01`) and internal 24-pdr cannons!
- **Stern Castle & 3 Brass Lanterns LED Routing / 船尾楼与3盏黄铜提灯 LED 走线**:
  - Two-tier recessed leaded-glass gallery windows (`STN-WIN-*`), contoured quarter galleries (`STN-QGAL-P/S`), 3 pierced hexagonal brass lanterns (`STN-LANTERN-*`), and a **`3.0 mm` internal warm-LED wire channel (`STN-LED-CHANNEL`)** routed cleanly from the taffrail (`Z=274mm`) through the sternpost into the lower hull cavity (`Z=92mm`).
- **28-Gun Dual-Deck Ordnance / 28门双层舰炮**:
  - `16` lower-deck 24-pdr + `12` upper-deck 12-pdr cannons with stepped 1mm pearwood carriages, 4 trucks, elevation quoins, curved hemp breeching ropes, gunport frames & brass-hinged lids.
  - **Belaying Pin Allocation / 系索栓分配 (`68` base total)**: `46` antique-brass belaying pins mount on Sprint 2 bulwark pinrails (`(7 + 10 + 6) × 2`); `22` pins reserve for Sprint 3 mast fife rails.
  - **Sprint 0 P2 Polish**: Upper-deck `GUN-U3` unified at `X = +24.5 mm` in SSOT (lid aft edge `+16.0 mm`), clearing Sprint 3's mainmast 7th chainplate (`+4.57 mm`) by `11.43 mm` and 8th chainplate (`+14.0 mm`) by `2.00 mm` (note: trim `BH-08` temporary bulwark horn flush with `DK-02` per standard POB practice).

## 2. 1.0 mm Pearwood Laser-Cut Sheets (300 × 200 mm) / 1mm 梨木激光切割板材清单

| Sheet ID | Thickness | Material | Parts | Utilization | Files |
| :--- | :---: | :--- | :---: | :---: | :--- |
{rows}

## 3. Track A: Taobao Laser Cutting Rules / 淘宝激光切割下单说明
1. Send `laser/SHEET-1MM-01..{len(sheets):02d}.dxf` (DXF R12, units = **mm**, exact `300.0 × 200.0 mm`).
2. **Red (`#FF0000` / ACI 1 — `CUT_OUTER`, `CUT_INNER`)**: **切穿 (Cut Through)** — cut `CUT_INNER` first.
3. **Blue (`#0000FF` / ACI 5 — `ENGRAVE_LINE`, `ENGRAVE_TEXT`)**: **浅雕划线 (Light Vector Score / Engrave)**.
4. **Kerf / 切缝补偿**: Pre-compensated at `0.12 mm` (`+0.06 mm` outer / `-0.06 mm` inner). **请告知客服不要重复开启切缝补偿！**
5. **Recommended Material / 推荐板材**: **1.0 mm 进口瑞士梨木薄板 (Swiss Pearwood 300×200×1.0mm)** — tight grain ideal for 28 gun carriages, window mullions, and cutaway beams.

## 4. Track B: Home Printer 1:1 Tiled A4 PDF & Workshop Diagrams / 家用 A4 1:1 图纸与工艺图
- `pdf/sprint2_details_1mm_A4_1to1.pdf` (`kerf = 0.0 mm` hand-cut nominal, `100.0 mm` H/V calibration bars, `(+)` overlap crosshairs)
- `diagrams/hull_planking_map.svg` (strake belts, per-station taper schedule `BH-01..17`, bow drops, aft stealers & 4-butt shift chart)
- `diagrams/deck_planking_and_cutaway.svg` (all 5 decks, removable midships cutaway framing & `3.0 mm` stern lantern LED conduit)

## 5. Complete Sprint 2 Bill of Materials (100% Part-ID Mapped) / 完整物料清单

| BOM ID | Material / 材质 | Spec (mm) | Net Qty | Order Qty (w/ Spare) |
| :--- | :--- | :--- | :---: | :---: |
{bom_md}
"""


def build_all_sprint2_outputs(spec: dict[str, Any] | None = None) -> tuple[dict[str, str], dict[str, bytes]]:
    """Build deterministic in-memory maps of all Sprint 2 text and binary (PDF) blueprint files."""
    data = spec if spec is not None else load_ship_spec()
    hull = HullLines(data)
    kerf = float(data["sprint2HullAndFittings"]["pearwoodSheet1mm"]["laserKerfMm"])
    sheets = nest_sprint2_pearwood_sheets(data)
    catalog, bom_rows, hull_plk, deck_plk = build_sprint2_catalog_and_bom(data, hull, sheets)

    text_out: dict[str, str] = {}
    for sh in sheets:
        text_out[f"laser/{sh.sheet_id}.dxf"] = build_pearwood_sheet_dxf(sh, kerf)
        text_out[f"laser/{sh.sheet_id}.svg"] = build_pearwood_sheet_svg(sh, kerf)
    text_out["diagrams/hull_planking_map.svg"] = build_hull_planking_map_svg(data, hull, hull_plk)
    text_out["diagrams/deck_planking_and_cutaway.svg"] = build_deck_cutaway_and_led_svg(data, hull, deck_plk)
    text_out["parts_manifest.json"] = json.dumps(build_sprint2_manifest(data, sheets, catalog, bom_rows, hull_plk, deck_plk), indent=2) + "\n"
    text_out["sprint2_bom.csv"] = build_sprint2_bom_csv(bom_rows)
    text_out["README.md"] = build_sprint2_readme(data, sheets, hull_plk, deck_plk, bom_rows)

    bin_out: dict[str, bytes] = {
        "pdf/sprint2_details_1mm_A4_1to1.pdf": build_sprint2_tiled_pdf_bytes(sheets),
    }
    return text_out, bin_out


def export_sprint2_blueprints(out_dir: str = BLUEPRINTS_SPRINT2_DIR, check: bool = False) -> tuple[bool, list[str]]:
    """Write or deterministically verify all Sprint 2 blueprint files."""
    text_out, bin_out = build_all_sprint2_outputs()
    messages: list[str] = []
    ok = True

    if check:
        for rel_path, expected in sorted(text_out.items()):
            full_path = os.path.join(out_dir, rel_path)
            if not os.path.exists(full_path):
                ok = False
                messages.append(f"MISSING: {rel_path}")
                continue
            with open(full_path, "r", encoding="utf-8") as handle:
                if handle.read() != expected:
                    ok = False
                    messages.append(f"DRIFT: {rel_path} does not match deterministic Sprint 2 SSOT output")
        for rel_path, expected_b in sorted(bin_out.items()):
            full_path = os.path.join(out_dir, rel_path)
            if not os.path.exists(full_path):
                ok = False
                messages.append(f"MISSING: {rel_path}")
                continue
            with open(full_path, "rb") as handle:
                if handle.read() != expected_b:
                    ok = False
                    messages.append(f"DRIFT: {rel_path} does not match deterministic Sprint 2 PDF output")
        if ok:
            messages.append(f"OK: Verified {len(text_out) + len(bin_out)} deterministic Sprint 2 blueprint files in {out_dir}")
        return ok, messages

    for rel_path, content in sorted(text_out.items()):
        full_path = os.path.join(out_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as handle:
            handle.write(content)
    for rel_path, raw in sorted(bin_out.items()):
        full_path = os.path.join(out_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "wb") as handle:
            handle.write(raw)
    messages.append(f"Exported {len(text_out) + len(bin_out)} Sprint 2 blueprint files to {out_dir}")
    return True, messages


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Sprint 2 1mm pearwood laser sheets, PDF, diagrams, manifest & BOM.")
    parser.add_argument("--out-dir", default=BLUEPRINTS_SPRINT2_DIR, help="Output directory")
    parser.add_argument("--check", action="store_true", help="Verify existing Sprint 2 exports match SSOT deterministically")
    args = parser.parse_args()
    ok, msgs = export_sprint2_blueprints(out_dir=args.out_dir, check=args.check)
    for m in msgs:
        print(m)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
