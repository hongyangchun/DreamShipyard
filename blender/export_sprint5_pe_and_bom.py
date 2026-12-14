"""
Pure-Python Deterministic Exporter for DreamShipyard Sprint 5 (Extension Pack A):
  - `blueprints/sprint5/photo_etch/PE-BRASS-01.dxf` & `.svg` (120.0 x 80.0 x 0.30 mm C260 Brass)
  - `blueprints/sprint5/parts_manifest.json` (all 43 Sprint 5 Part IDs + STL & PE metadata)
  - `blueprints/sprint5/sprint5_bom.csv` (7 Optional Museum Upgrade Pack A BOM rows)
  - `blueprints/sprint5/README.md` (Bilingual Taobao 12K SLA Resin + 0.3mm Brass Photo-Etch Guide)

NEVER imports `bpy` or `bmesh`. Supports `--check` for CI determinism verification.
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
from dataclasses import dataclass, field
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from export_laser_cut import _dxf_line, _dxf_polyline, _dxf_text, _svg_pts, _xml_escape
from ship_spec import (
    BLUEPRINTS_SPRINT5_DIR,
    load_bom_rules,
    load_ship_spec,
)
from skeleton_parts import Point2D, bbox_of_points, ensure_ccw, rect_loop


@dataclass
class PhotoEtchPart:
    part_id: str
    group: str
    outer_loop: list[Point2D]
    inner_loops: list[list[Point2D]] = field(default_factory=list)
    half_etch_loops: list[list[Point2D]] = field(default_factory=list)
    half_etch_lines: list[list[Point2D]] = field(default_factory=list)
    tabs: list[tuple[Point2D, Point2D]] = field(default_factory=list)
    label_text: str = ""
    label_pos: Point2D = (0.0, 0.0)
    label_height_mm: float = 2.0


def _circle_poly(cx: float, cy: float, r: float, n: int = 16) -> list[Point2D]:
    return [(cx + r * math.cos(2.0 * math.pi * i / n), cy + r * math.sin(2.0 * math.pi * i / n)) for i in range(n)]


def _rounded_rect_poly(x0: float, y0: float, x1: float, y1: float, ch: float = 0.4) -> list[Point2D]:
    c = min(ch, 0.25 * (x1 - x0), 0.25 * (y1 - y0))
    return ensure_ccw([
        (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
        (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
    ])


def _make_lantern_grille(
    pid: str,
    x0: float,
    y0: float,
    w: float,
    h: float,
    y_bot_runner: float,
    y_top_runner: float,
) -> PhotoEtchPart:
    """Create a pierced gothic-arch hexagonal lantern window grille connected to top & bottom brass runners."""
    outer = _rounded_rect_poly(x0, y0, x0 + w, y0 + h, ch=0.35)
    m = 0.90  # perimeter frame width >= 0.90mm (> 0.35mm min bridge)
    bar_w = 0.75
    cw = 0.5 * (w - 2.0 * m - bar_w)
    # Two vertical gothic-pointed window openings separated by a 0.75mm central mullion
    inners: list[list[Point2D]] = []
    for col in (0, 1):
        lx0 = x0 + m + col * (cw + bar_w)
        lx1 = lx0 + cw
        ly0 = y0 + m
        ly1 = y0 + h - m
        arch_y = ly1 - 0.85
        inners.append(ensure_ccw([
            (lx0, ly0), (lx1, ly0), (lx1, arch_y), (0.5 * (lx0 + lx1), ly1), (lx0, arch_y),
        ]))
    # Half-etch decorative cross-tracery bevels
    half_lines = [
        [(x0 + 0.45, y0 + 0.5 * h), (x0 + w - 0.45, y0 + 0.5 * h)],
        [(x0 + 0.45, y0 + 0.45), (x0 + w - 0.45, y0 + 0.45)],
        [(x0 + 0.45, y0 + h - 0.45), (x0 + w - 0.45, y0 + h - 0.45)],
    ]
    tabs = [
        ((x0 + 0.5 * w, y0), (x0 + 0.5 * w, y_bot_runner)),
        ((x0 + 0.5 * w, y0 + h), (x0 + 0.5 * w, y_top_runner)),
    ]
    return PhotoEtchPart(pid, "PE-LANTERN-GRILLES", outer, inners, [], half_lines, tabs)


def _make_lantern_crown(
    pid: str,
    cx: float,
    cy: float,
    r_out: float,
    r_in: float,
    x_left_runner: float,
    x_right_runner: float,
) -> PhotoEtchPart:
    """Create a scalloped 6-lobe gothic brass lantern crown ring (`r_out - r_in >= 1.1mm`) connected to flanking runners."""
    outer: list[Point2D] = []
    for i in range(18):
        ang = 2.0 * math.pi * i / 18.0
        rad = r_out if (i % 3 == 0) else (r_out - 0.32)
        outer.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    inner = list(reversed(_circle_poly(cx, cy, r_in, n=12)))
    half_ring = _circle_poly(cx, cy, 0.5 * (r_out + r_in), n=12)
    tabs = [
        ((cx - r_out, cy), (x_left_runner, cy)),
        ((cx + r_out, cy), (x_right_runner, cy)),
    ]
    return PhotoEtchPart(pid, "PE-LANTERN-GRILLES", ensure_ccw(outer), [inner], [half_ring], [], tabs)


def _make_gunport_hinge(
    pid: str,
    x0: float,
    y0: float,
    x_runner: float,
    attach_side: str = "left",
    length: float = 8.0,
    width: float = 1.7,
) -> PhotoEtchPart:
    """Create an ornate tapered fleur-de-lis gunport strap hinge with its wide butt tabbed directly to a runner bar."""
    ym = y0 + 0.5 * width
    hw = 0.5 * width
    if attach_side == "left":
        outer = ensure_ccw([
            (x0, ym - hw),
            (x0 + 0.72 * length, ym - 0.68 * hw),
            (x0 + 0.86 * length, ym - 0.92 * hw),
            (x0 + length, ym),
            (x0 + 0.86 * length, ym + 0.92 * hw),
            (x0 + 0.72 * length, ym + 0.68 * hw),
            (x0, ym + hw),
        ])
        half_lines = [
            [(x0 + 0.9, ym), (x0 + 0.76 * length, ym)],
            [(x0 + 1.1, ym - 0.38 * hw), (x0 + 1.1, ym + 0.38 * hw)],
            [(x0 + 3.4, ym - 0.30 * hw), (x0 + 3.4, ym + 0.30 * hw)],
            [(x0 + 5.4, ym - 0.28 * hw), (x0 + 5.4, ym + 0.28 * hw)],
        ]
        tabs = [((x0, ym), (x_runner, ym))]
    else:
        xr = x0 + length
        outer = ensure_ccw([
            (xr, ym + hw),
            (xr - 0.72 * length, ym + 0.68 * hw),
            (xr - 0.86 * length, ym + 0.92 * hw),
            (x0, ym),
            (xr - 0.86 * length, ym - 0.92 * hw),
            (xr - 0.72 * length, ym - 0.68 * hw),
            (xr, ym - hw),
        ])
        half_lines = [
            [(xr - 0.9, ym), (xr - 0.76 * length, ym)],
            [(xr - 1.1, ym - 0.38 * hw), (xr - 1.1, ym + 0.38 * hw)],
            [(xr - 3.4, ym - 0.30 * hw), (xr - 3.4, ym + 0.30 * hw)],
            [(xr - 5.4, ym - 0.28 * hw), (xr - 5.4, ym + 0.28 * hw)],
        ]
        tabs = [((xr, ym), (x_runner, ym))]
    return PhotoEtchPart(pid, "PE-GUNPORT-HINGES", outer, [], [], half_lines, tabs)


def _make_rudder_pintle(
    pid: str,
    x0: float,
    y0: float,
    x_left_runner: float,
    x_right_runner: float,
    length: float = 16.0,
    width: float = 2.6,
) -> PhotoEtchPart:
    """Create a rudder pintle/gudgeon strap tabbed at both ends directly into flanking vertical brass runners."""
    outer = _rounded_rect_poly(x0, y0, x0 + length, y0 + width, ch=0.35)
    ym = y0 + 0.5 * width
    half_lines = [
        [(x0 + 0.5 * length, y0 + 0.3), (x0 + 0.5 * length, y0 + width - 0.3)],
        [(x0 + 2.2, ym), (x0 + 6.2, ym)],
        [(x0 + 9.8, ym), (x0 + 13.8, ym)],
    ]
    half_loops = [_circle_poly(x0 + dx, ym, 0.42, n=8) for dx in (2.5, 5.5, 10.5, 13.5)]
    tabs = [((x0, ym), (x_left_runner, ym)), ((x0 + length, ym), (x_right_runner, ym))]
    return PhotoEtchPart(pid, "PE-RUDDER-PINTLES", outer, [], half_loops, half_lines, tabs)


def build_pe_brass_01_layout(spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build deterministic 120.0 x 80.0 mm PE-BRASS-01 fret with contiguous brass carrier runner grid (83/83 connected)."""
    data = spec if spec is not None else load_ship_spec()
    pe = data["sprint5MicroCarvingAndFigures"]["photoEtchBrass"]
    w_mm, h_mm = float(pe["widthMm"]), float(pe["heightMm"])
    parts: list[PhotoEtchPart] = []

    # Contiguous 0.30 mm brass carrier skeleton (outer 3.5 mm border + >= 2.0 mm internal runner grid)
    carrier_bars: list[dict[str, Any]] = [
        {"id": "FRAME-BOT", "kind": "border", "rect": (0.0, 0.0, w_mm, 3.5)},
        {"id": "FRAME-TOP", "kind": "border", "rect": (0.0, h_mm - 3.5, w_mm, h_mm)},
        {"id": "FRAME-LEFT", "kind": "border", "rect": (0.0, 0.0, 3.5, h_mm)},
        {"id": "FRAME-RIGHT", "kind": "border", "rect": (w_mm - 3.5, 0.0, w_mm, h_mm)},
        # Solid lower calibration ruler apron & primary horizontal runner bars (H0..H3)
        {"id": "RUNNER-CAL-APRON", "kind": "runner", "rect": (3.5, 3.5, w_mm - 3.5, 16.5)},
        {"id": "RUNNER-H1", "kind": "runner", "rect": (3.5, 28.6, w_mm - 3.5, 30.6)},
        {"id": "RUNNER-H2", "kind": "runner", "rect": (3.5, 46.4, w_mm - 3.5, 48.4)},
        {"id": "RUNNER-H3", "kind": "runner", "rect": (3.5, 62.2, w_mm - 3.5, 64.2)},
        # Bay 1 vertical runners (flanking medallion & crown 01)
        {"id": "RUNNER-V1", "kind": "runner", "rect": (90.2, 16.5, 92.2, 28.6)},
        {"id": "RUNNER-V2", "kind": "runner", "rect": (102.0, 16.5, 104.0, 28.6)},
        # Bay 2 vertical runner (flanking crowns 02 & 03)
        {"id": "RUNNER-V3", "kind": "runner", "rect": (105.4, 30.6, 107.4, 46.4)},
        # Bay 3 vertical runners (pintles & fishbone hinge columns)
        {"id": "RUNNER-V4", "kind": "runner", "rect": (23.2, 48.4, 25.2, 62.2)},
        {"id": "RUNNER-V5", "kind": "runner", "rect": (42.8, 48.4, 44.8, 62.2)},
        {"id": "RUNNER-V6", "kind": "runner", "rect": (62.4, 48.4, 64.4, 62.2)},
        {"id": "RUNNER-V7", "kind": "runner", "rect": (83.0, 48.4, 85.0, 62.2)},
        {"id": "RUNNER-V8", "kind": "runner", "rect": (103.6, 48.4, 105.6, 62.2)},
        # Bay 4 vertical runners (top fishbone hinge tree anchored to H3 & top border)
        {"id": "RUNNER-VB1", "kind": "runner", "rect": (22.1, 64.2, 24.1, 76.5)},
        {"id": "RUNNER-VB2", "kind": "runner", "rect": (42.7, 64.2, 44.7, 76.5)},
        {"id": "RUNNER-VB3", "kind": "runner", "rect": (63.3, 64.2, 65.3, 76.5)},
        {"id": "RUNNER-VB4", "kind": "runner", "rect": (83.9, 64.2, 85.9, 76.5)},
        {"id": "RUNNER-VB5", "kind": "runner", "rect": (104.5, 64.2, 106.5, 76.5)},
    ]

    # 1. Plinth Nameplate (1 pc): 84.0 x 10.5 mm in Bay 1 (Y=[17.3, 27.8]), tabbed to CAL-APRON & H1
    np_w, np_h = float(pe["nameplateSizeMm"][0]), float(pe["nameplateSizeMm"][1])
    npx0, npy0 = 5.0, 17.3
    np_outer = _rounded_rect_poly(npx0, npy0, npx0 + np_w, npy0 + np_h, ch=1.2)
    np_inner_border = _rounded_rect_poly(npx0 + 1.2, npy0 + 1.2, npx0 + np_w - 1.2, npy0 + np_h - 1.2, ch=0.7)
    np_rivets = [
        _circle_poly(npx0 + rx, npy0 + ry, 0.55, n=8)
        for rx in (2.4, np_w - 2.4)
        for ry in (2.4, np_h - 2.4)
    ]
    np_tabs = [
        ((npx0 + 16.0, npy0), (npx0 + 16.0, 16.5)),
        ((npx0 + np_w - 16.0, npy0), (npx0 + np_w - 16.0, 16.5)),
        ((npx0 + 16.0, npy0 + np_h), (npx0 + 16.0, 28.6)),
        ((npx0 + np_w - 16.0, npy0 + np_h), (npx0 + np_w - 16.0, 28.6)),
    ]
    parts.append(
        PhotoEtchPart(
            "PE-NAMEPLATE",
            "PE-NAMEPLATE",
            np_outer,
            [],
            [np_inner_border, *np_rivets],
            [],
            np_tabs,
            label_text=str(pe["nameplateText"]),
            label_pos=(npx0 + 0.5 * np_w, npy0 + 0.5 * np_h),
            label_height_mm=3.6,
        )
    )

    # 2. Spoked Helm Hub Medallion (1 pc): dia 6.4 mm in Bay 1 between V1 (92.2) & V2 (102.0)
    mcx, mcy, mr = 97.1, 22.55, 3.2
    med_lines = [
        [(mcx + 1.0 * math.cos(a), mcy + 1.0 * math.sin(a)), (mcx + 2.6 * math.cos(a), mcy + 2.6 * math.sin(a))]
        for a in (k * math.pi / 4.0 for k in range(8))
    ]
    parts.append(
        PhotoEtchPart(
            "PE-HELM-MEDALLION",
            "PE-HELM-MEDALLION",
            ensure_ccw(_circle_poly(mcx, mcy, mr, n=16)),
            [],
            [_circle_poly(mcx, mcy, 2.5, n=16), _circle_poly(mcx, mcy, 0.9, n=10)],
            med_lines,
            [((mcx - mr, mcy), (92.2, mcy)), ((mcx + mr, mcy), (102.0, mcy))],
        )
    )

    # 3. Three Ornate Pierced Lantern Crowns (3 pcs) tabbed cleanly to V2/V3 & right outer frame
    parts.append(_make_lantern_crown("PE-LANTERN-CROWN-01", 110.25, 22.55, 3.2, 1.85, 104.0, 116.5))
    parts.append(_make_lantern_crown("PE-LANTERN-CROWN-02", 111.95, 34.7, 2.9, 1.65, 107.4, 116.5))
    parts.append(_make_lantern_crown("PE-LANTERN-CROWN-03", 111.95, 42.3, 2.9, 1.65, 107.4, 116.5))

    # 4. Eighteen Pierced Hexagonal Filigree Lantern Window Grilles (tabbed top & bottom to H1/H2/H3)
    for i in range(6):
        parts.append(_make_lantern_grille(f"PE-LANTERN-GRILLE-{i + 1:02d}", 4.6 + i * 7.4, 31.4, 6.4, 14.2, 30.6, 46.4))
    for i in range(9):
        parts.append(_make_lantern_grille(f"PE-LANTERN-GRILLE-{i + 7:02d}", 49.4 + i * 6.2, 32.4, 5.2, 12.2, 30.6, 46.4))
    for i in range(3):
        parts.append(_make_lantern_grille(f"PE-LANTERN-GRILLE-{i + 16:02d}", 4.6 + i * 6.2, 49.2, 5.2, 12.2, 48.4, 62.2))

    # 5. Four Rudder Pintle/Gudgeon Straps (4 pcs) bridging V4-V5 & V5-V6 in Bay 3
    pintle_specs = [
        (26.0, 50.6, 25.2, 42.8),
        (45.6, 50.6, 44.8, 62.4),
        (26.0, 57.4, 25.2, 42.8),
        (45.6, 57.4, 44.8, 62.4),
    ]
    for idx, (px, py, xl, xr) in enumerate(pintle_specs, start=1):
        parts.append(_make_rudder_pintle(f"PE-PINTLE-{idx:02d}", px, py, xl, xr))

    # 6. Fifty-Six Ornate Gunport Strap Hinges (28 pairs = 56 pcs) on fishbone vertical runner trees!
    hinge_idx = 1
    # Block A (Bay 3): 5 fishbone columns x 5 rows = 25 hinges attached to V6, V7, V8
    bay3_cols = [
        (65.2, 64.4, "left"),
        (74.2, 83.0, "right"),
        (85.8, 85.0, "left"),
        (94.8, 103.6, "right"),
        (106.4, 105.6, "left"),
    ]
    for r in range(5):
        hy = 49.4 + r * 2.55
        for hx, rx, side in bay3_cols:
            parts.append(_make_gunport_hinge(f"PE-HINGE-{hinge_idx:02d}", hx, hy, rx, attach_side=side))
            hinge_idx += 1
    # Block B (Bay 4): 11 + 10 + 10 = 31 hinges attached to FRAME-LEFT & VB1..VB5
    bay4_cols = [
        (4.3, 3.5, "left"),
        (13.3, 22.1, "right"),
        (24.9, 24.1, "left"),
        (33.9, 42.7, "right"),
        (45.5, 44.7, "left"),
        (54.5, 63.3, "right"),
        (66.1, 65.3, "left"),
        (75.1, 83.9, "right"),
        (86.7, 85.9, "left"),
        (95.7, 104.5, "right"),
        (107.3, 106.5, "left"),
    ]
    for r, n_cols in enumerate((11, 10, 10)):
        hy = 65.4 + r * 3.45
        for c in range(n_cols):
            hx, rx, side = bay4_cols[c]
            parts.append(_make_gunport_hinge(f"PE-HINGE-{hinge_idx:02d}", hx, hy, rx, attach_side=side))
            hinge_idx += 1

    # 17 etched-through window bays strictly bounded by the solid unbroken brass carrier skeleton
    # (zero FULL_ETCH lines cross any brass T-junction, so the entire frame + runners stay 1 monolithic brass sheet!)
    bay_voids: list[dict[str, Any]] = [
        {"id": "BAY-1A", "rect": (3.5, 16.5, 90.2, 28.6)},
        {"id": "BAY-1B", "rect": (92.2, 16.5, 102.0, 28.6)},
        {"id": "BAY-1C", "rect": (104.0, 16.5, 116.5, 28.6)},
        {"id": "BAY-2A", "rect": (3.5, 30.6, 105.4, 46.4)},
        {"id": "BAY-2B", "rect": (107.4, 30.6, 116.5, 46.4)},
        {"id": "BAY-3A", "rect": (3.5, 48.4, 23.2, 62.2)},
        {"id": "BAY-3B", "rect": (25.2, 48.4, 42.8, 62.2)},
        {"id": "BAY-3C", "rect": (44.8, 48.4, 62.4, 62.2)},
        {"id": "BAY-3D", "rect": (64.4, 48.4, 83.0, 62.2)},
        {"id": "BAY-3E", "rect": (85.0, 48.4, 103.6, 62.2)},
        {"id": "BAY-3F", "rect": (105.6, 48.4, 116.5, 62.2)},
        {"id": "BAY-4A", "rect": (3.5, 64.2, 22.1, 76.5)},
        {"id": "BAY-4B", "rect": (24.1, 64.2, 42.7, 76.5)},
        {"id": "BAY-4C", "rect": (44.7, 64.2, 63.3, 76.5)},
        {"id": "BAY-4D", "rect": (65.3, 64.2, 83.9, 76.5)},
        {"id": "BAY-4E", "rect": (85.9, 64.2, 104.5, 76.5)},
        {"id": "BAY-4F", "rect": (106.5, 64.2, 116.5, 76.5)},
    ]

    cal_box = (10.0, 4.2, 110.0, 14.2)  # exact 100.0 x 10.0 mm calibration ruler bar on solid lower apron
    return {
        "sheetId": str(pe["sheetId"]),
        "widthMm": w_mm,
        "heightMm": h_mm,
        "thicknessMm": float(pe["thicknessMm"]),
        "halfEtchDepthMm": float(pe["halfEtchDepthMm"]),
        "supportTabWidthMm": float(pe["supportTabWidthMm"]),
        "calibrationBoxMm": cal_box,
        "carrierBars": carrier_bars,
        "bayVoids": bay_voids,
        "parts": parts,
    }


def build_pe_brass_dxf(layout: dict[str, Any]) -> str:
    """Serialize PE-BRASS-01 (120 x 80 mm) to universal R12 DXF with contiguous brass carrier grid & tabs."""
    w, h = float(layout["widthMm"]), float(layout["heightMm"])
    tab_w = float(layout["supportTabWidthMm"])
    cx0, cy0, cx1, cy1 = layout["calibrationBoxMm"]
    lines: list[str] = [
        "0", "SECTION", "2", "HEADER",
        "9", "$ACADVER", "1", "AC1009",
        "9", "$MEASUREMENT", "70", "1",
        "9", "$INSUNITS", "70", "4",
        "9", "$EXTMIN", "10", "0.0000", "20", "0.0000", "30", "0.0000",
        "9", "$EXTMAX", "10", f"{w:.4f}", "20", f"{h:.4f}", "30", "0.0000",
        "0", "ENDSEC",
        "0", "SECTION", "2", "TABLES",
        "0", "TABLE", "2", "LAYER", "70", "3",
        "0", "LAYER", "2", "FULL_ETCH", "70", "0", "62", "1", "6", "CONTINUOUS",
        "0", "LAYER", "2", "HALF_ETCH", "70", "0", "62", "5", "6", "CONTINUOUS",
        "0", "LAYER", "2", "FRAME_REF", "70", "0", "62", "7", "6", "CONTINUOUS",
        "0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES",
    ]

    # Outer brass fret border, unbroken bay cutouts (FULL_ETCH) & carrier bar reference geometry (FRAME_REF)
    _dxf_polyline(lines, "FULL_ETCH", rect_loop(0.0, 0.0, w, h), closed=True)
    _dxf_polyline(lines, "FRAME_REF", rect_loop(3.5, 3.5, w - 3.5, h - 3.5), closed=True)
    for bar in layout["carrierBars"]:
        bx0, by0, bx1, by1 = bar["rect"]
        _dxf_polyline(lines, "FRAME_REF", rect_loop(bx0, by0, bx1, by1), closed=True)
    for bay in layout["bayVoids"]:
        vx0, vy0, vx1, vy1 = bay["rect"]
        _dxf_polyline(lines, "FULL_ETCH", rect_loop(vx0, vy0, vx1, vy1), closed=True)

    # 100.0 x 10.0 mm Calibration Ruler Bar (HALF_ETCH on solid lower brass apron)
    _dxf_polyline(lines, "HALF_ETCH", rect_loop(cx0, cy0, cx1, cy1), closed=True)
    for k in range(1, 10):
        tx = cx0 + k * 10.0
        _dxf_line(lines, "HALF_ETCH", (tx, cy0), (tx, cy0 + (4.2 if k == 5 else 2.5)))
    _dxf_text(lines, "HALF_ETCH", "CAL 100.0 x 10.0 mm | PE-BRASS-01 | 0.30mm C260 BRASS", 0.5 * (cx0 + cx1), cy0 + 6.4, 2.3)
    _dxf_text(lines, "HALF_ETCH", "DREAMSHIPYARD OBSIDIAN PEARL 1:50 | RED=FULL_ETCH (0.30mm) BLUE=HALF_ETCH (0.15mm)", 0.5 * w, h - 2.1, 1.9)

    for part in layout["parts"]:
        _dxf_polyline(lines, "FULL_ETCH", part.outer_loop, closed=True)
        for hole in part.inner_loops:
            _dxf_polyline(lines, "FULL_ETCH", hole, closed=True)
        for hl in part.half_etch_loops:
            _dxf_polyline(lines, "HALF_ETCH", hl, closed=True)
        for line_pts in part.half_etch_lines:
            _dxf_polyline(lines, "HALF_ETCH", line_pts, closed=False)
        for p0, p1 in part.tabs:
            dx, dy = p1[0] - p0[0], p1[1] - p0[1]
            ln = max(1e-6, math.hypot(dx, dy))
            nx, ny = -dy / ln * 0.5 * tab_w, dx / ln * 0.5 * tab_w
            tab_rect = [(p0[0] - nx, p0[1] - ny), (p1[0] - nx, p1[1] - ny), (p1[0] + nx, p1[1] + ny), (p0[0] + nx, p0[1] + ny)]
            _dxf_polyline(lines, "HALF_ETCH", tab_rect, closed=True)
        if part.label_text:
            _dxf_text(lines, "HALF_ETCH", part.label_text, part.label_pos[0], part.label_pos[1], part.label_height_mm)

    lines.extend(["0", "ENDSEC", "0", "EOF"])
    return "\n".join(lines) + "\n"


def build_pe_brass_svg(layout: dict[str, Any]) -> str:
    """Serialize PE-BRASS-01 to true 1:1 millimeter SVG showing contiguous brass carrier frame, runners & tabs."""
    w, h = float(layout["widthMm"]), float(layout["heightMm"])
    tab_w = float(layout["supportTabWidthMm"])
    cx0, cy0, cx1, cy1 = layout["calibrationBoxMm"]

    carrier_els: list[str] = []
    full_els: list[str] = [f'  <rect id="SHEET_OUTER" x="0.0000" y="0.0000" width="{w:.4f}" height="{h:.4f}"/>']
    for bar in layout["carrierBars"]:
        bx0, by0, bx1, by1 = bar["rect"]
        carrier_els.append(
            f'  <rect id="{bar["id"]}" data-carrier-kind="{bar["kind"]}" '
            f'x="{bx0:.4f}" y="{h - by1:.4f}" width="{bx1 - bx0:.4f}" height="{by1 - by0:.4f}"/>'
        )
    for bay in layout["bayVoids"]:
        vx0, vy0, vx1, vy1 = bay["rect"]
        full_els.append(
            f'  <rect id="{bay["id"]}" data-bay-void="true" '
            f'x="{vx0:.4f}" y="{h - vy1:.4f}" width="{vx1 - vx0:.4f}" height="{vy1 - vy0:.4f}"/>'
        )

    half_els: list[str] = [
        f'  <rect id="CALIBRATION_RULER" x="{cx0:.4f}" y="{h - cy1:.4f}" width="{cx1 - cx0:.4f}" height="{cy1 - cy0:.4f}"/>'
    ]
    text_els: list[str] = [
        f'  <text x="{0.5 * (cx0 + cx1):.4f}" y="{h - (cy0 + 6.4):.4f}" font-size="2.5" text-anchor="middle" dominant-baseline="central">CAL 100.0 x 10.0 mm | PE-BRASS-01 | 0.30mm BRASS</text>',
        f'  <text x="{0.5 * w:.4f}" y="1.8500" font-size="1.85" font-weight="bold" text-anchor="middle" dominant-baseline="central">DREAMSHIPYARD OBSIDIAN PEARL 1:50 | PE-BRASS-01 (120x80x0.30mm) | RED=FULL_ETCH BLUE=HALF_ETCH</text>',
    ]
    for k in range(1, 10):
        tx = cx0 + k * 10.0
        th = 4.2 if k == 5 else 2.5
        half_els.append(f'  <line x1="{tx:.4f}" y1="{h - cy0:.4f}" x2="{tx:.4f}" y2="{h - (cy0 + th):.4f}"/>')

    for part in layout["parts"]:
        full_els.append(f'  <polygon data-part-id="{part.part_id}" data-group="{part.group}" points="{_svg_pts(part.outer_loop, h)}"/>')
        for idx, hole in enumerate(part.inner_loops):
            full_els.append(f'  <polygon data-part-id="{part.part_id}" data-hole="{idx}" points="{_svg_pts(hole, h)}"/>')
        for hl in part.half_etch_loops:
            half_els.append(f'  <polygon data-part-id="{part.part_id}" points="{_svg_pts(hl, h)}"/>')
        for lp in part.half_etch_lines:
            half_els.append(f'  <polyline data-part-id="{part.part_id}" points="{_svg_pts(lp, h)}"/>')
        for p0, p1 in part.tabs:
            half_els.append(
                f'  <line data-tab-for="{part.part_id}" x1="{p0[0]:.4f}" y1="{h - p0[1]:.4f}" '
                f'x2="{p1[0]:.4f}" y2="{h - p1[1]:.4f}" stroke-width="{tab_w:.2f}"/>'
            )
        if part.label_text:
            text_els.append(
                f'  <text data-part-id="{part.part_id}" x="{part.label_pos[0]:.4f}" y="{h - part.label_pos[1]:.4f}" '
                f'font-size="{part.label_height_mm:.2f}" font-weight="bold" text-anchor="middle" dominant-baseline="central">'
                f'{_xml_escape(part.label_text)}</text>'
            )

    svg_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.3f}mm" height="{h:.3f}mm" viewBox="0 0 {w:.3f} {h:.3f}">',
        "<defs><style>text { font-family: Helvetica, Arial, sans-serif; }</style></defs>",
        f'<rect width="{w:.3f}" height="{h:.3f}" fill="#FAF6EE"/>',
        '<g id="CARRIER_FRAME" fill="#E8D29D" fill-opacity="0.80" stroke="none">',
        *carrier_els,
        "</g>",
        '<g id="HALF_ETCH" fill="none" stroke="#0000FF" stroke-width="0.18" stroke-linecap="round" stroke-linejoin="round">',
        *half_els,
        "</g>",
        '<g id="HALF_ETCH_TEXT" fill="#0000FF" stroke="none">',
        *text_els,
        "</g>",
        '<g id="FULL_ETCH" fill="none" stroke="#FF0000" stroke-width="0.22" stroke-linejoin="round">',
        *full_els,
        "</g>",
        "</svg>",
    ]
    svg_text = "\n".join(svg_lines) + "\n"
    ET.fromstring(svg_text)
    return svg_text


def build_sprint5_catalog_and_bom(spec: dict[str, Any] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return `(sprint5_parts_list, sprint5_bom_rows)` strictly from SSOT & bom_rules.json."""
    data = spec if spec is not None else load_ship_spec()
    bom_rules = load_bom_rules()
    prices = {k: float(v) for k, v in bom_rules.get("taobaoEstimatedUnitPricesCny", {}).items()}
    s5 = data["sprint5MicroCarvingAndFigures"]

    stl_base = "blueprints/sprint5/stl"
    pe_svg = "blueprints/sprint5/photo_etch/PE-BRASS-01.svg"
    pe_dxf = "blueprints/sprint5/photo_etch/PE-BRASS-01.dxf"

    parts: list[dict[str, Any]] = [
        {
            "partId": "FIG-CAPTAIN-JACKDAW",
            "category": "figure_captain",
            "bomItemId": "BOM-S5-RESIN-CAPTAIN",
            "auxiliaryBomIds": ["BOM-S5-PINS-PAINT"],
            "stlRef": f"{stl_base}/{s5['captain']['stlFile']}",
            "peRef": None,
            "sizeSpecMm": f"H{s5['captain']['standingHeightMm']:.1f} mm (1:50 = 1.78m), pin socket dia 1.0 x 2.5 mm",
            "stations": sorted(s5["captain"]["stations"].keys()),
        },
        {
            "partId": "FIG-MONKEY-COMPANION",
            "category": "figure_companion",
            "bomItemId": "BOM-S5-RESIN-CAPTAIN",
            "auxiliaryBomIds": ["BOM-S5-PINS-PAINT"],
            "stlRef": f"{stl_base}/{s5['monkey']['stlFile']}",
            "peRef": None,
            "sizeSpecMm": f"H{s5['monkey']['seatedHeightMm']:.1f} mm seated on {s5['monkey']['hostBarrelId']}",
        },
        {
            "partId": "SCULPT-FIGUREHEAD",
            "category": "sculpt_figurehead",
            "bomItemId": "BOM-S5-RESIN-FIGUREHEAD",
            "auxiliaryBomIds": ["BOM-S5-PINS-PAINT"],
            "stlRef": f"{stl_base}/{s5['figurehead']['stlFile']}",
            "peRef": None,
            "sizeSpecMm": f"L{s5['figurehead']['lengthMm']:.1f} mm, stem slot {s5['figurehead']['mountingSlotWidthMm']:.2f} mm",
        },
    ]

    stern_stl = f"{stl_base}/{s5['sternReliefs']['stlFile']}"
    for pil in s5["sternReliefs"]["pilasters"]:
        parts.append({
            "partId": str(pil["partId"]),
            "category": "sculpt_stern_relief",
            "bomItemId": "BOM-S5-RESIN-STERN",
            "auxiliaryBomIds": [],
            "stlRef": stern_stl,
            "peRef": None,
            "sizeSpecMm": f"{pil['widthMm']:.1f} x {pil['depthMm']:.1f} x {float(pil['zMaxMm']) - float(pil['zMinMm']):.1f} mm",
        })
    cr = s5["sternReliefs"]["crest"]
    parts.append({
        "partId": str(cr["partId"]),
        "category": "sculpt_stern_relief",
        "bomItemId": "BOM-S5-RESIN-STERN",
        "auxiliaryBomIds": [],
        "stlRef": stern_stl,
        "peRef": None,
        "sizeSpecMm": f"{2.0 * float(cr['halfWidthMm']):.1f} x {cr['reliefDepthMm']:.1f} x {float(cr['zMaxMm']) - float(cr['zMinMm']):.1f} mm",
    })
    for qg in s5["sternReliefs"]["quarterGalleryOrnaments"]:
        parts.append({
            "partId": str(qg["partId"]),
            "category": "sculpt_stern_relief",
            "bomItemId": "BOM-S5-RESIN-STERN",
            "auxiliaryBomIds": [],
            "stlRef": stern_stl,
            "peRef": None,
            "sizeSpecMm": f"dia {2.0 * float(qg['baseRadiusMm']):.1f} x H{qg['heightMm']:.1f} mm",
        })

    props_stl = f"{stl_base}/{s5['deckProps']['stlFile']}"
    bspec = s5["deckProps"]["barrelSpecMm"]
    for br in s5["deckProps"]["barrels"]:
        parts.append({
            "partId": str(br["partId"]),
            "category": "prop_deck_life",
            "bomItemId": "BOM-S5-RESIN-PROPS",
            "auxiliaryBomIds": [],
            "stlRef": props_stl,
            "peRef": None,
            "sizeSpecMm": f"dia {bspec['bilgeDiaMm']:.1f} x H{bspec['heightMm']:.1f} mm",
        })
    rspec = s5["deckProps"]["ropeCoilSpecMm"]
    for rc in s5["deckProps"]["ropeCoils"]:
        parts.append({
            "partId": str(rc["partId"]),
            "category": "prop_deck_life",
            "bomItemId": "BOM-S5-RESIN-PROPS",
            "auxiliaryBomIds": [],
            "stlRef": props_stl,
            "peRef": None,
            "sizeSpecMm": f"dia {rspec['outerDiaMm']:.1f} x H{rspec['thicknessMm']:.1f} mm",
        })
    gspec = s5["deckProps"]["shotGarlandSpecMm"]
    for sg in s5["deckProps"]["shotGarlands"]:
        parts.append({
            "partId": str(sg["partId"]),
            "category": "prop_deck_life",
            "bomItemId": "BOM-S5-RESIN-PROPS",
            "auxiliaryBomIds": [],
            "stlRef": props_stl,
            "peRef": None,
            "sizeSpecMm": f"{gspec['sideMm']:.1f} mm triangle + 6x dia {gspec['ballDiaMm']:.1f} mm shot",
        })

    jb = s5["jollyBoat"]
    boat_stl = f"{stl_base}/{jb['stlFile']}"
    parts.append({
        "partId": str(jb["partId"]),
        "category": "boat_jolly",
        "bomItemId": "BOM-S5-RESIN-BOAT",
        "auxiliaryBomIds": [],
        "stlRef": boat_stl,
        "peRef": None,
        "sizeSpecMm": f"L{jb['loaMm']:.1f} x B{jb['beamMm']:.1f} x D{jb['depthMm']:.1f} mm (wall >= {jb['minWallMm']:.1f} mm)",
    })
    for oid in jb["oarIds"]:
        parts.append({
            "partId": str(oid),
            "category": "boat_jolly",
            "bomItemId": "BOM-S5-RESIN-BOAT",
            "auxiliaryBomIds": [],
            "stlRef": boat_stl,
            "peRef": None,
            "sizeSpecMm": f"L{jb['oarLengthMm']:.1f} mm miniature oar",
        })
    for chk in jb["chocks"]:
        parts.append({
            "partId": str(chk["partId"]),
            "category": "boat_jolly",
            "bomItemId": "BOM-S5-RESIN-BOAT",
            "auxiliaryBomIds": [],
            "stlRef": boat_stl,
            "peRef": None,
            "sizeSpecMm": f"t={chk['thicknessMm']:.1f} mm contoured deck chock",
        })

    pe_specs = [
        ("PE-BRASS-01", "120.0 x 80.0 x 0.30 mm C260 brass fret (83 parts)"),
        ("PE-NAMEPLATE", "84.0 x 10.5 x 0.30 mm raised-letter plinth nameplate"),
        ("PE-LANTERN-GRILLES", "18 pierced hexagonal lantern grilles + 3 crowns (0.30 mm)"),
        ("PE-GUNPORT-HINGES", "56 ornate fleur-de-lis gunport strap hinges (28 pairs, 0.30 mm)"),
        ("PE-RUDDER-PINTLES", "4 photo-etch rudder pintle/gudgeon straps (16.0 x 2.6 x 0.30 mm)"),
        ("PE-HELM-MEDALLION", "dia 6.4 x 0.30 mm compass-rose helm hub medallion"),
    ]
    for pid, sz in pe_specs:
        parts.append({
            "partId": pid,
            "category": "photo_etch_brass",
            "bomItemId": "BOM-S5-PE-BRASS",
            "auxiliaryBomIds": [],
            "stlRef": None,
            "peRef": pe_svg,
            "peDxfRef": pe_dxf,
            "sizeSpecMm": sz,
        })

    raw_bom = [
        ("BOM-S5-RESIN-CAPTAIN", "upgrade_pack_a_resin", "12K MSLA Grey Resin Print: Captain Jackdaw (35.6mm) + Ship's Monkey (8.5mm)", "0.03mm layer, 2 watertight STLs", 1, 1, "set", "[Optional Upgrade Pack A] FIG-CAPTAIN-JACKDAW_1to50_36mm.stl + FIG-MONKEY-COMPANION_1to50.stl"),
        ("BOM-S5-RESIN-FIGUREHEAD", "upgrade_pack_a_resin", "12K MSLA Resin Print: Baroque Winged-Maiden Figurehead w/ 5.15mm Stem Slot", "L56mm, 5.15mm K-02C slot, 0.03mm layer", 1, 1, "pc", "[Optional Upgrade Pack A] SCULPT-FIGUREHEAD_1to50.stl (upgrades Sprint 2 placeholder)"),
        ("BOM-S5-RESIN-STERN", "upgrade_pack_a_resin", "12K MSLA Resin Print: Stern Castle Caryatid Pilasters, Kraken Crest & Q-Gallery Cupolas/Finials", "9 physical resin pieces (7 assemblies), 0.03mm layer", 1, 1, "set", "[Optional Upgrade Pack A] SCULPT-STERN-RELIEF-SET_1to50.stl (9 pcs / 7 assemblies; clears windows, lanterns & spanker boom)"),
        ("BOM-S5-RESIN-PROPS", "upgrade_pack_a_resin", "12K MSLA Resin Print: Deck Life Props Set (6 Rum Barrels, 8 Rope Coils, 6 Shot Garlands)", "20 micro-props, 0.03mm layer", 1, 1, "set", "[Optional Upgrade Pack A] PROP-DECK-LIFE-SET_1to50.stl"),
        ("BOM-S5-RESIN-BOAT", "upgrade_pack_a_resin", "12K MSLA Resin Print: 1:50 Ship's Jolly Boat (110x36x18mm) + 4 Oars + 2 Deck Chocks", "wall >= 1.4mm, 7 ribs, 4 thwarts, 0.03mm layer", 1, 1, "set", "[Optional Upgrade Pack A] BOAT-JOLLY-01_1to50_110mm.stl (clears DK-CUTAWAY-MAIN)"),
        ("BOM-S5-PE-BRASS", "upgrade_pack_a_photo_etch", "0.30mm Half-Hard C260 Brass Photo-Etch Fret (PE-BRASS-01, 83 Etched Details)", "120 x 80 x 0.30mm (0.15mm half-etch)", 1, 2, "sheets", "[Optional Upgrade Pack A] PE-BRASS-01.dxf/.svg: 18 lantern grilles, 3 crowns, 56 hinges, nameplate, 4 pintles, medallion"),
        ("BOM-S5-PINS-PAINT", "upgrade_pack_a_finish", "1.0mm Brass Mounting Pin Wire + Fine Miniature Primer & Acrylic Paint Set", "dia 1.0mm brass rod (200mm) + primer + 6 acrylics", 1, 1, "kit", "[Optional Upgrade Pack A] Pins Captain Jackdaw cleanly to helm/bowsprit/maintop & finishes carvings"),
    ]
    bom_rows: list[dict[str, Any]] = []
    for iid, cat, mat, sp_mm, net_q, rec_q, unit, note in raw_bom:
        u_cny = prices.get(iid, 25.0)
        sub_cny = round(float(rec_q) * u_cny, 2)
        bom_rows.append({
            "sprint": 5,
            "item_id": iid,
            "category": cat,
            "material": mat,
            "spec_mm": sp_mm,
            "net_qty": str(net_q),
            "recommended_qty_with_spare": str(rec_q),
            "unit": unit,
            "est_unit_cny": f"{u_cny:.2f}",
            "est_subtotal_cny": f"{sub_cny:.2f}",
            "notes": note,
        })
    return parts, bom_rows


def _rows_to_csv(headers: list[str], rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=headers, lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r[k] for k in headers})
    return buf.getvalue()


def build_sprint5_readme(spec: dict[str, Any], parts: list[dict[str, Any]], bom_rows: list[dict[str, Any]]) -> str:
    """Generate bilingual Chinese + English Sprint 5 12K SLA resin & 0.3mm brass photo-etch fabrication guide."""
    s5 = spec["sprint5MicroCarvingAndFigures"]
    pack_total = sum(float(r["est_subtotal_cny"]) for r in bom_rows)
    lines = [
        "# DreamShipyard Sprint 5 (Extension Pack A) — 1:50 黑曜船长微雕、12K 树脂船饰、110mm 小艇与 0.3mm 黄铜蚀刻片",
        "",
        "## 1. 概述 / Overview",
        f"- **定位**: 本扩展包（**Optional Museum Upgrade Pack A**）在保持 Sprints 1–3 基础套件（`33` 项物料、`¥789.80 RMB`、`965` 编号零件）100% 完整兼容的前提下，新增 **{len(parts)} 项** 1:50 博物馆级树脂微雕、船员人物、甲板生活道具、小艇与 `0.30 mm` 黄铜蚀刻片（预估淘宝加工总价 **¥{pack_total:.2f} RMB**）。",
        "- **原创声明 / Original IP**: *Captain Jackdaw（黑曜船长）*、展翼仕女艏雕、巴洛克尾楼海怪卷草浮雕与所有蚀刻纹样均为原创 17–18 世纪航海史风格雕塑，不含任何第三方电影版权标识。",
        "",
        "## 2. 淘宝 12K SLA 光固化树脂打印指南 / Taobao 12K MSLA Resin Printing Guide",
        "将 `blueprints/sprint5/stl/` 下全部 **6 份 1:1 毫米级全闭合水密二进制 STL** 发给淘宝 12K/14K 红蜡或高韧深灰光固化代打店铺（推荐 **0.03 mm 层厚**，45° 仰角加细支撑）：",
        "",
        "| STL 文件 | 比例实寸 (mm) | 推荐工艺与支撑角度 | 对应 BOM |",
        "| --- | --- | --- | --- |",
        "| `stl/FIG-CAPTAIN-JACKDAW_1to50_36mm.stl` | 身高 `35.6 mm`（鞋底内置 `φ1.0 × 2.5 mm` 铜钉插孔） | 12K 灰树脂 `0.03 mm`；后仰 `45°` 支撑置于鞋底与衣摆背面 | `BOM-S5-RESIN-CAPTAIN` |",
        "| `stl/FIG-MONKEY-COMPANION_1to50.stl` | 坐姿高 `8.5 mm`（落座于 `PROP-BARREL-01` 桶顶） | 与船长同版 12K 打印，底部轻支撑 | `BOM-S5-RESIN-CAPTAIN` |",
        "| `stl/SCULPT-FIGUREHEAD_1to50.stl` | 长 `~56 mm`；内置 **`5.15 mm`** 艏膝卡槽（适配 `5.0 mm` `K-02C` + `0.15 mm` 滑配合） | 45° 斜向打印，支撑避开面庞与羽翼正面 | `BOM-S5-RESIN-FIGUREHEAD` |",
        "| `stl/SCULPT-STERN-RELIEF-SET_1to50.stl` | 9 件实体树脂件（7 组尾楼雕刻：上下双层左右女像柱 4 件 + 海怪卷草额枋 1 件 + 侧廊穹顶/莲瓣垂饰 4 件） | 背面贴底斜置 `35°–45°`，保留浮雕正面极致锐度 | `BOM-S5-RESIN-STERN` |",
        "| `stl/PROP-DECK-LIFE-SET_1to50.stl` | 20 件套：6 橡木朗姆酒桶 + 8 佛兰德盘绳 + 6 三角炮弹架 | 底面抬高 `3 mm` 轻支撑，固化后用 `1000#` 水砂修平底面 | `BOM-S5-RESIN-PROPS` |",
        "| `stl/BOAT-JOLLY-01_1to50_110mm.stl` | `110.0 × 36.0 × 18.0 mm`（壳壁 `>= 1.4 mm`、7 肋骨、4 坐板、4 船桨 + 2 甲板艇座） | 船底朝下抬高 `45°` 倾角，内部免支撑（零破坏肋骨与坐板） | `BOM-S5-RESIN-BOAT` |",
        "",
        "### 船长三站位无损插装说明 / Captain 3-Station Pin Mounting",
        "- 在 `FIG-CAPTAIN-JACKDAW` 右靴底 `φ1.0 × 2.5 mm` 预留孔内粘入一段 `φ1.0 mm` 黄铜丝（外露 `2.0 mm`），即可在三个零碰撞船上站位之间随时插拔换景：",
        "  1. **`helm`（默认 · 后甲板舵轮旁）**: `DK-04` (`X=-175.0, Y=+26.0 mm`)，紧邻八辐舵轮与朗姆酒桶上的小猴。",
        "  2. **`bowsprit`（艏楼船首）**: `DK-03` (`X=+296.0, Y=-21.0 mm`)，立于艏斜桅根部远眺前方。",
        "  3. **`maintop`（主桅 D 形桅楼）**: `SPR-TOP-MAIN` (`X=-42.5, Y=0.0, Z=448.25 mm`)，避开满帆主中帆与全部静动索具。",
        "",
        "## 3. 0.30 mm 黄铜蚀刻片下单指南 / 0.30mm Brass Photo-Etch Ordering (`PE-BRASS-01`)",
        f"- **图纸文件**: `photo_etch/PE-BRASS-01.dxf`（R12 毫米版）与 `photo_etch/PE-BRASS-01.svg`（1:1 核验图），外框尺寸严格 **`{s5['photoEtchBrass']['widthMm']:.1f} × {s5['photoEtchBrass']['heightMm']:.1f} mm`**。",
        "- **工艺参数**: `0.30 mm` 半硬 H62/C260 黄铜板；**红色图层 `FULL_ETCH` (`#FF0000` / ACI 1)** = 双面蚀穿；**蓝色图层 `HALF_ETCH` (`#0000FF` / ACI 5)** = 单面半蚀刻 `0.15 mm`（浮雕纹路、铆钉、铭牌阴底、0.45 mm 微连接桥与 `100.0 × 10.0 mm` 校准尺）。",
        "- **包含 83 件精密铜饰**: `18` 片六角镂空灯笼花窗格栅 + `3` 顶哥特灯笼顶冠 + `56` 枚百合花炮窗铰链（28 对）+ `1` 块阳文铭牌 (`OBSIDIAN PEARL · 1:50 · 1040mm`) + `4` 组舵叶铜铰链带 + `1` 枚罗盘星舵轮徽章。",
        "",
        "## 4. Extension Pack A 物料预算表 / Sprint 5 Upgrade Pack A BOM",
        "",
        "| BOM ID | 材料与工艺 | 规格 | 推荐数量 | 预估单价 (RMB) | 小计 (RMB) |",
        "| --- | --- | --- | --- | ---: | ---: |",
    ]
    for r in bom_rows:
        lines.append(
            f"| `{r['item_id']}` | {r['material']} | {r['spec_mm']} | {r['recommended_qty_with_spare']} {r['unit']} | ¥{r['est_unit_cny']} | ¥{r['est_subtotal_cny']} |"
        )
    lines.extend([
        "",
        f"**Optional Museum Upgrade Pack A 预估合计**: **¥{pack_total:.2f} RMB**（基础三阶段全船 `¥789.80 RMB` + Upgrade Pack A `¥{pack_total:.2f} RMB` = **¥{789.80 + pack_total:.2f} RMB**）。",
        "",
    ])
    return "\n".join(lines)


def build_all_sprint5_pure_outputs(spec: dict[str, Any] | None = None) -> dict[str, str]:
    """Generate deterministic text outputs for Sprint 5 PE fret, manifest, BOM & README."""
    data = spec if spec is not None else load_ship_spec()
    layout = build_pe_brass_01_layout(data)
    parts, bom_rows = build_sprint5_catalog_and_bom(data)
    pe = data["sprint5MicroCarvingAndFigures"]["photoEtchBrass"]

    manifest = {
        "schemaVersion": data["schemaVersion"],
        "sprint": 5,
        "pack": "Optional Museum Upgrade Pack A",
        "project": data["meta"]["project"],
        "codename": data["meta"]["codename"],
        "scale": data["meta"]["scale"],
        "units": "mm",
        "totalParts": len(parts),
        "totalBomItems": len(bom_rows),
        "upgradePackACostCny": round(sum(float(r["est_subtotal_cny"]) for r in bom_rows), 2),
        "stlFiles": [
            "stl/FIG-CAPTAIN-JACKDAW_1to50_36mm.stl",
            "stl/FIG-MONKEY-COMPANION_1to50.stl",
            "stl/SCULPT-FIGUREHEAD_1to50.stl",
            "stl/SCULPT-STERN-RELIEF-SET_1to50.stl",
            "stl/PROP-DECK-LIFE-SET_1to50.stl",
            "stl/BOAT-JOLLY-01_1to50_110mm.stl",
        ],
        "stlPhysicalPieceCounts": {
            "FIG-CAPTAIN-JACKDAW_1to50_36mm.stl": 1,
            "FIG-MONKEY-COMPANION_1to50.stl": 1,
            "SCULPT-FIGUREHEAD_1to50.stl": 1,
            "SCULPT-STERN-RELIEF-SET_1to50.stl": 9,
            "PROP-DECK-LIFE-SET_1to50.stl": 20,
            "BOAT-JOLLY-01_1to50_110mm.stl": 7,
        },
        "photoEtchSheet": {
            "sheetId": str(pe["sheetId"]),
            "widthMm": float(pe["widthMm"]),
            "heightMm": float(pe["heightMm"]),
            "thicknessMm": float(pe["thicknessMm"]),
            "halfEtchDepthMm": float(pe["halfEtchDepthMm"]),
            "etchedComponentCount": len(layout["parts"]),
            "carrierBarCount": len(layout["carrierBars"]),
            "counts": pe["counts"],
            "dxfFile": "photo_etch/PE-BRASS-01.dxf",
            "svgFile": "photo_etch/PE-BRASS-01.svg",
            "calibrationRulerMm": list(pe["calibrationRulerMm"]),
            "boundingBoxMm": [round(v, 3) for v in bbox_of_points(rect_loop(0.0, 0.0, float(pe["widthMm"]), float(pe["heightMm"])))],
        },
        "parts": parts,
    }

    return {
        "photo_etch/PE-BRASS-01.dxf": build_pe_brass_dxf(layout),
        "photo_etch/PE-BRASS-01.svg": build_pe_brass_svg(layout),
        "parts_manifest.json": json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        "sprint5_bom.csv": _rows_to_csv(
            ["sprint", "item_id", "category", "material", "spec_mm", "net_qty", "recommended_qty_with_spare", "unit", "est_unit_cny", "est_subtotal_cny", "notes"],
            bom_rows,
        ),
        "README.md": build_sprint5_readme(data, parts, bom_rows),
    }


def export_sprint5_pe_and_bom(
    out_dir: str = BLUEPRINTS_SPRINT5_DIR,
    check: bool = False,
) -> tuple[bool, list[str]]:
    """Write or deterministically verify all Sprint 5 PE-BRASS-01, manifest, BOM & README files."""
    outputs = build_all_sprint5_pure_outputs()
    ok = True
    msgs: list[str] = []
    for rel, expected in sorted(outputs.items()):
        full = os.path.join(out_dir, rel)
        if check:
            if not os.path.exists(full):
                ok = False
                msgs.append(f"MISSING: {full}")
                continue
            with open(full, "r", encoding="utf-8") as fh:
                if fh.read() != expected:
                    ok = False
                    msgs.append(f"DRIFT: {rel} does not match deterministic Sprint 5 SSOT output")
        else:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(expected)
            msgs.append(f"Exported {rel} ({len(expected)} chars)")
    if check and ok:
        msgs.append(f"OK: Verified {len(outputs)} deterministic Sprint 5 PE-BRASS-01 & BOM files")
    return ok, msgs


def main() -> int:
    parser = argparse.ArgumentParser(description="Export DreamShipyard Sprint 5 PE-BRASS-01 fret & BOM.")
    parser.add_argument("--out-dir", default=BLUEPRINTS_SPRINT5_DIR, help="Sprint 5 blueprint output directory")
    parser.add_argument("--check", action="store_true", help="Verify deterministic output matches files on disk")
    args = parser.parse_args()
    ok, msgs = export_sprint5_pe_and_bom(out_dir=args.out_dir, check=args.check)
    for m in msgs:
        print(m)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
