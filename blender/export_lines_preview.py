"""
Pure-Python 2D Naval Architecture Lines Plan SVG generator.

Generates `renders/sprint0/lines_preview.svg` directly from `shared/ship_spec.json`
and `blender/hull_lines.py` (zero `bpy` dependency), proving 100% SSOT-to-2D alignment:
  - Sheer Plan (side elevation with 17 station lines, gunports, stern castle, masts, yards)
  - Half-Breadth Plan (waterlines, gunwale & max-beam contours, station ticks)
  - Body Plan (port/starboard split cross-sections BH-01..BH-17)
  - Metric scale bar (0..1000 mm) and architectural title block.
"""
from __future__ import annotations

import argparse
import os
import sys
import xml.etree.ElementTree as ET
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from hull_lines import HullLines
from ship_spec import (
    RENDERS_SPRINT0_DIR,
    bowsprit_point_mm,
    deck_z_at_mm,
    load_ship_spec,
    mast_center_x_mm,
)

DEFAULT_OUTPUT = os.path.join(RENDERS_SPRINT0_DIR, "lines_preview.svg")

# Sheet geometry (SVG user units in px; true-to-scale 1 mm = 0.90 px)
SHEET_W = 1600.0
SHEET_H = 1300.0
SCALE = 0.90  # px per mm


def _fmt_pts(points: list[tuple[float, float]]) -> str:
    return " ".join(f"{x:.2f},{y:.2f}" for x, y in points)


def _polyline(points: list[tuple[float, float]], stroke: str, width: float, dash: str = "", fill: str = "none") -> str:
    if len(points) < 2:
        return ""
    dash_attr = f' stroke-dasharray="{dash}"' if dash else ""
    return (
        f'<polyline points="{_fmt_pts(points)}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{width:.2f}" stroke-linejoin="round" '
        f'stroke-linecap="round"{dash_attr}/>'
    )


def _render_sheer_plan(spec: dict[str, Any], hull: HullLines, ox: float, oy: float) -> list[str]:
    """Render Sheer Plan (side profile) with origin (X=0, Z=0) mapped to (ox, oy)."""
    elems: list[str] = []

    def sx(x_mm: float) -> float:
        return ox + x_mm * SCALE

    def sz(z_mm: float) -> float:
        return oy - z_mm * SCALE

    pr = spec["principalDimensionsMm"]
    wl_z = float(pr["draft"])
    x_aft = float(pr["xSternpostAft"])
    x_fore = float(pr["xStempostFore"])

    # Baseline & Waterline
    elems.append(f'<line x1="{sx(-455):.1f}" y1="{sz(0):.1f}" x2="{sx(615):.1f}" y2="{sz(0):.1f}" stroke="#6c6256" stroke-width="1.0" stroke-dasharray="8,4"/>')
    elems.append(f'<line x1="{sx(-455):.1f}" y1="{sz(wl_z):.1f}" x2="{sx(615):.1f}" y2="{sz(wl_z):.1f}" stroke="#2d5f7c" stroke-width="1.2" stroke-dasharray="10,4"/>')
    elems.append(f'<text x="{sx(612):.1f}" y="{sz(wl_z) - 5:.1f}" text-anchor="end" font-size="11" fill="#2d5f7c">LWL Z={wl_z:.0f}mm</text>')
    elems.append(f'<text x="{sx(612):.1f}" y="{sz(0) - 5:.1f}" text-anchor="end" font-size="11" fill="#6c6256">BASE Z=0mm</text>')

    # 17 station grid lines
    for st in spec["hullLines"]["stations"]:
        x = float(st["xMm"])
        z_top = float(st["zSheerMm"])
        elems.append(
            f'<line x1="{sx(x):.2f}" y1="{sz(0):.2f}" x2="{sx(x):.2f}" y2="{sz(z_top):.2f}" '
            f'stroke="#cfc5b4" stroke-width="0.75"/>'
        )
        elems.append(
            f'<text x="{sx(x):.1f}" y="{sz(0) + 14:.1f}" text-anchor="middle" font-size="8.5" fill="#6c6256">{st["id"].replace("BH-", "")}</text>'
        )

    # Hull sheer & rabbet profile
    sheer_pts = []
    rabbet_pts = []
    for i in range(120):
        x = x_aft + (x_fore - x_aft) * (i / 119.0)
        p = hull.params_at_x(x)
        sheer_pts.append((sx(x), sz(p.z_sheer_mm)))
        rabbet_pts.append((sx(x), sz(p.z_rabbet_mm)))

    # External keel & stempost & rudder silhouette
    ext_keel = [
        (sx(x_aft), sz(0.0)),
        (sx(275.0), sz(0.0)),
        (sx(325.0), sz(34.0)),
        (sx(365.0), sz(102.0)),
        (sx(x_fore), sz(176.0)),
        (sx(x_fore), sz(220.0)),
    ]
    elems.append(_polyline(ext_keel, "#1e1a16", 2.2))
    elems.append(_polyline(sheer_pts, "#1e1a16", 2.2))
    elems.append(_polyline(rabbet_pts, "#7a6955", 1.1, dash="4,3"))

    # Sternpost & rudder + raked stern transom
    stn = spec["sternCastle"]
    transom = [
        (sx(x_aft), sz(0.0)),
        (sx(x_aft), sz(138.0)),
        (sx(float(stn["transomTopXMm"])), sz(float(stn["transomTopZMm"]))),
    ]
    elems.append(_polyline(transom, "#1e1a16", 2.2))
    rudder = [
        (sx(x_aft), sz(4.0)),
        (sx(x_aft - 24.0), sz(6.0)),
        (sx(x_aft - 16.0), sz(118.0)),
        (sx(x_aft), sz(124.0)),
    ]
    elems.append(_polyline(rudder, "#3c3228", 1.5, fill="#dfd5c5"))

    # Three brass stern lanterns
    for lan in stn["lanterns"]:
        lx = sx(float(lan["xMm"]))
        lz_b = sz(float(lan["zBaseMm"]))
        lz_t = sz(float(lan["zBaseMm"]) + float(lan["heightMm"]))
        r = float(lan["radiusMm"]) * SCALE * 0.75
        elems.append(
            f'<rect x="{lx - r:.1f}" y="{lz_t:.1f}" width="{2 * r:.1f}" height="{lz_b - lz_t:.1f}" '
            f'fill="#e6b655" fill-opacity="0.45" stroke="#8b5d16" stroke-width="1.2"/>'
        )

    # Deck sheer lines (dashed)
    for dk in spec["decksAndOrdnance"]["decks"]:
        x0, x1 = float(dk["xStartMm"]), float(dk["xEndMm"])
        d_pts = [(sx(x0 + (x1 - x0) * (k / 24.0)), sz(deck_z_at_mm(dk, x0 + (x1 - x0) * (k / 24.0)))) for k in range(25)]
        elems.append(_polyline(d_pts, "#8c4a2b", 1.0, dash="5,3"))

    # Dual-deck gunports
    ordn = spec["decksAndOrdnance"]["ordnance"]
    pw = float(ordn["portSizeMm"]["width"]) * SCALE
    ph = float(ordn["portSizeMm"]["height"]) * SCALE
    for port in ordn["lowerDeckPorts"] + ordn["upperDeckPorts"]:
        px = sx(float(port["xMm"])) - 0.5 * pw
        pz = sz(float(port["zMm"])) - 0.5 * ph
        elems.append(f'<rect x="{px:.2f}" y="{pz:.2f}" width="{pw:.2f}" height="{ph:.2f}" fill="#1e1a16" fill-opacity="0.78" stroke="#8b5d16" stroke-width="0.8"/>')

    # Bowsprit + dolphin striker
    bs = spec["mastsAndSpars"]["bowsprit"]
    b0 = bowsprit_point_mm(bs, 0.0)
    b1 = bowsprit_point_mm(bs, 1.0)
    elems.append(f'<line x1="{sx(b0[0]):.1f}" y1="{sz(b0[1]):.1f}" x2="{sx(b1[0]):.1f}" y2="{sz(b1[1]):.1f}" stroke="#1e1a16" stroke-width="2.4"/>')
    ds_x = float(bs["dolphinStrikerXMm"])
    ds_t = (ds_x - b0[0]) / max(1e-6, b1[0] - b0[0])
    ds_z = bowsprit_point_mm(bs, ds_t)[1]
    elems.append(f'<line x1="{sx(ds_x):.1f}" y1="{sz(ds_z):.1f}" x2="{sx(ds_x + 4.0):.1f}" y2="{sz(ds_z - float(bs["dolphinStrikerLengthMm"])):.1f}" stroke="#3c3228" stroke-width="1.4"/>')

    # Three raked masts, fighting tops, yards, and spanker gaff/boom
    for mast in spec["mastsAndSpars"]["masts"]:
        z0 = float(mast["stepZMm"])
        z1 = float(mast["truckZMm"])
        x0 = mast_center_x_mm(mast, z0)
        x1 = mast_center_x_mm(mast, z1)
        elems.append(f'<line x1="{sx(x0):.1f}" y1="{sz(z0):.1f}" x2="{sx(x1):.1f}" y2="{sz(z1):.1f}" stroke="#1e1a16" stroke-width="2.2"/>')

        ft = mast["fightingTop"]
        ft_z = float(ft["zMm"])
        ft_x = mast_center_x_mm(mast, ft_z)
        ft_l = float(ft["lengthMm"]) * SCALE * 0.5
        elems.append(f'<line x1="{sx(ft_x) - ft_l:.1f}" y1="{sz(ft_z):.1f}" x2="{sx(ft_x) + ft_l:.1f}" y2="{sz(ft_z):.1f}" stroke="#1e1a16" stroke-width="3.2"/>')

        for yd in mast["yards"]:
            yz = float(yd["zMm"])
            yx = mast_center_x_mm(mast, yz)
            elems.append(f'<circle cx="{sx(yx):.1f}" cy="{sz(yz):.1f}" r="2.8" fill="#8b5d16"/>')

        sp = mast.get("spanker")
        if sp:
            bx0 = mast_center_x_mm(mast, float(sp["boomJawsZMm"]))
            gx0 = mast_center_x_mm(mast, float(sp["gaffJawsZMm"]))
            elems.append(
                f'<line x1="{sx(bx0):.1f}" y1="{sz(float(sp["boomJawsZMm"])):.1f}" '
                f'x2="{sx(float(sp["boomTipXMm"])):.1f}" y2="{sz(float(sp["boomTipZMm"])):.1f}" stroke="#1e1a16" stroke-width="1.9"/>'
            )
            elems.append(
                f'<line x1="{sx(gx0):.1f}" y1="{sz(float(sp["gaffJawsZMm"])):.1f}" '
                f'x2="{sx(float(sp["gaffPeakXMm"])):.1f}" y2="{sz(float(sp["gaffPeakZMm"])):.1f}" stroke="#1e1a16" stroke-width="1.7"/>'
            )

    # Standing stays (light rigging reference lines)
    fore_m = spec["mastsAndSpars"]["masts"][0]
    main_m = spec["mastsAndSpars"]["masts"][1]
    miz_m = spec["mastsAndSpars"]["masts"][2]
    stays = [
        (b1, (mast_center_x_mm(fore_m, 700.0), 700.0)),
        (bowsprit_point_mm(bs, 0.72), (mast_center_x_mm(fore_m, 598.0), 598.0)),
        ((mast_center_x_mm(fore_m, 408.0), 408.0), (mast_center_x_mm(main_m, 660.0), 660.0)),
        ((mast_center_x_mm(fore_m, 600.0), 600.0), (mast_center_x_mm(main_m, 780.0), 780.0)),
        ((mast_center_x_mm(main_m, 446.0), 446.0), (mast_center_x_mm(miz_m, 546.0), 546.0)),
        ((mast_center_x_mm(miz_m, 675.0), 675.0), (float(stn["transomTopXMm"]), float(stn["transomTopZMm"]))),
    ]
    for p0, p1 in stays:
        elems.append(
            f'<line x1="{sx(p0[0]):.1f}" y1="{sz(p0[1]):.1f}" x2="{sx(p1[0]):.1f}" y2="{sz(p1[1]):.1f}" '
            f'stroke="#6e6357" stroke-width="0.9" stroke-dasharray="3,2"/>'
        )

    # Principal dimension callouts (LOA, Hull Length, Overall Height)
    x_min = float(pr["xAftExtreme"])
    x_max = float(pr["xForeExtreme"])
    h_max = float(pr["heightOverall"])
    y_loa = sz(h_max) - 22.0
    elems.append(f'<line x1="{sx(x_min):.1f}" y1="{y_loa:.1f}" x2="{sx(x_max):.1f}" y2="{y_loa:.1f}" stroke="#8b5d16" stroke-width="1.1"/>')
    elems.append(f'<line x1="{sx(x_min):.1f}" y1="{y_loa - 6:.1f}" x2="{sx(x_min):.1f}" y2="{sz(286):.1f}" stroke="#8b5d16" stroke-width="0.7" stroke-dasharray="3,3"/>')
    elems.append(f'<line x1="{sx(x_max):.1f}" y1="{y_loa - 6:.1f}" x2="{sx(x_max):.1f}" y2="{sz(312):.1f}" stroke="#8b5d16" stroke-width="0.7" stroke-dasharray="3,3"/>')
    elems.append(f'<text x="{0.5 * (sx(x_min) + sx(x_max)):.1f}" y="{y_loa - 6:.1f}" text-anchor="middle" font-size="12" font-weight="bold" fill="#8b5d16">LOA = {pr["lengthOverall"]:.1f} mm  (Hull = {pr["hullLength"]:.1f} mm)</text>')

    x_dim = sx(x_max) + 28.0
    elems.append(f'<line x1="{x_dim:.1f}" y1="{sz(0):.1f}" x2="{x_dim:.1f}" y2="{sz(h_max):.1f}" stroke="#8b5d16" stroke-width="1.1"/>')
    elems.append(f'<text x="{x_dim + 14:.1f}" y="{0.5 * (sz(0) + sz(h_max)):.1f}" text-anchor="middle" font-size="12" font-weight="bold" fill="#8b5d16" transform="rotate(-90 {x_dim + 14:.1f} {0.5 * (sz(0) + sz(h_max)):.1f})">HEIGHT = {h_max:.1f} mm</text>')

    return elems


def _render_half_breadth_plan(spec: dict[str, Any], hull: HullLines, ox: float, oy: float) -> list[str]:
    """Render Half-Breadth Plan (centerline at Y=0 -> oy, port/starboard symmetric)."""
    elems: list[str] = []

    def sx(x_mm: float) -> float:
        return ox + x_mm * SCALE

    def sy(y_mm: float) -> float:
        return oy - y_mm * SCALE

    pr = spec["principalDimensionsMm"]
    x_aft = float(pr["xSternpostAft"])
    x_fore = float(pr["xStempostFore"])

    # Centerline
    elems.append(f'<line x1="{sx(x_aft - 35):.1f}" y1="{oy:.1f}" x2="{sx(x_fore + 40):.1f}" y2="{oy:.1f}" stroke="#6c6256" stroke-width="1.1" stroke-dasharray="10,4,2,4"/>')
    elems.append(f'<text x="{sx(x_aft - 35):.1f}" y="{oy - 118:.1f}" font-size="13" font-weight="bold" fill="#1e1a16">HALF-BREADTH PLAN (Waterlines &amp; Sheer)</text>')

    # Station ticks
    for st in spec["hullLines"]["stations"]:
        x = float(st["xMm"])
        hb = float(st["halfBeamMm"])
        elems.append(f'<line x1="{sx(x):.2f}" y1="{sy(-hb):.2f}" x2="{sx(x):.2f}" y2="{sy(hb):.2f}" stroke="#d7cebe" stroke-width="0.75"/>')

    # Waterlines (port = upper, starboard = lower mirror)
    wl_styles = [
        (35.0, "#7f96a8", 0.9, "4,3"),
        (65.0, "#4c7591", 1.0, "5,2"),
        (95.0, "#1d5d82", 1.7, ""),
        (135.0, "#7a5e44", 1.1, "3,2"),
    ]
    for z_wl, color, width, dash in wl_styles:
        curve = hull.waterline_curve(z_wl, num_x=110)
        port_pts = [(sx(x), sy(y)) for x, y in curve]
        stbd_pts = [(sx(x), sy(-y)) for x, y in curve]
        elems.append(_polyline(port_pts, color, width, dash=dash))
        elems.append(_polyline(stbd_pts, color, width, dash=dash))

    # Max beam envelope & gunwale sheer outline
    max_port, max_stbd, gun_port, gun_stbd = [], [], [], []
    for i in range(120):
        x = x_aft + (x_fore - x_aft) * (i / 119.0)
        p = hull.params_at_x(x)
        max_port.append((sx(x), sy(p.half_beam_mm)))
        max_stbd.append((sx(x), sy(-p.half_beam_mm)))
        gun_port.append((sx(x), sy(p.gunwale_half_beam_mm)))
        gun_stbd.append((sx(x), sy(-p.gunwale_half_beam_mm)))

    elems.append(_polyline(max_port, "#1e1a16", 2.0))
    elems.append(_polyline(max_stbd, "#1e1a16", 2.0))
    elems.append(_polyline(gun_port, "#8c4a2b", 1.3, dash="6,3"))
    elems.append(_polyline(gun_stbd, "#8c4a2b", 1.3, dash="6,3"))

    # Mast steps on centerline
    for mast in spec["mastsAndSpars"]["masts"]:
        mx = sx(float(mast["stepXMm"]))
        elems.append(f'<circle cx="{mx:.1f}" cy="{oy:.1f}" r="4.5" fill="#8b5d16" stroke="#1e1a16" stroke-width="1.0"/>')

    return elems


def _render_body_plan(spec: dict[str, Any], hull: HullLines, cx: float, by: float) -> list[str]:
    """Render Body Plan (right = Forebody BH-01..BH-08, left = Afterbody BH-09..BH-17)."""
    elems: list[str] = []
    b_scale = SCALE * 1.15

    def bx(y_mm: float) -> float:
        return cx + y_mm * b_scale

    def bz(z_mm: float) -> float:
        return by - z_mm * b_scale

    wl_z = float(spec["principalDimensionsMm"]["draft"])
    max_hb = 0.5 * float(spec["principalDimensionsMm"]["beamMax"])

    # Axes & reference frame
    elems.append(f'<text x="{cx:.1f}" y="{bz(295):.1f}" text-anchor="middle" font-size="13" font-weight="bold" fill="#1e1a16">BODY PLAN (17 Stations)</text>')
    elems.append(f'<text x="{bx(-65):.1f}" y="{bz(278):.1f}" text-anchor="middle" font-size="10" fill="#6c6256">AFT (BH-09..17)</text>')
    elems.append(f'<text x="{bx(65):.1f}" y="{bz(278):.1f}" text-anchor="middle" font-size="10" fill="#6c6256">FORE (BH-01..08)</text>')
    elems.append(f'<line x1="{cx:.1f}" y1="{bz(-5):.1f}" x2="{cx:.1f}" y2="{bz(285):.1f}" stroke="#1e1a16" stroke-width="1.2" stroke-dasharray="8,3,2,3"/>')
    elems.append(f'<line x1="{bx(-122):.1f}" y1="{bz(0):.1f}" x2="{bx(122):.1f}" y2="{bz(0):.1f}" stroke="#6c6256" stroke-width="1.0"/>')
    elems.append(f'<line x1="{bx(-122):.1f}" y1="{bz(wl_z):.1f}" x2="{bx(122):.1f}" y2="{bz(wl_z):.1f}" stroke="#2d5f7c" stroke-width="1.2" stroke-dasharray="8,3"/>')

    # Draw all 17 bulkhead sections
    for idx, st in enumerate(spec["hullLines"]["stations"]):
        prof = hull.section_profile(float(st["xMm"]), num_samples=32, include_centerline_bottom=True)
        sign = 1.0 if idx < 8 else -1.0
        color = "#1e1a16" if idx in (0, 7, 8, 16) else "#4b4138"
        width = 1.7 if idx in (7, 8) else 1.1
        pts = [(bx(sign * y), bz(z)) for y, z in prof]
        elems.append(_polyline(pts, color, width))

    # Max beam callout
    y_dim = bz(-22.0)
    elems.append(f'<line x1="{bx(-max_hb):.1f}" y1="{y_dim:.1f}" x2="{bx(max_hb):.1f}" y2="{y_dim:.1f}" stroke="#8b5d16" stroke-width="1.2"/>')
    elems.append(f'<text x="{cx:.1f}" y="{y_dim + 14:.1f}" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#8b5d16">BEAM MAX = {2.0 * max_hb:.1f} mm</text>')
    return elems


def _render_scale_bar_and_title(spec: dict[str, Any]) -> list[str]:
    """Render metric scale bar (0..1000 mm) and architectural title block."""
    elems: list[str] = []
    meta = spec["meta"]
    pr = spec["principalDimensionsMm"]
    ordn = spec["decksAndOrdnance"]["ordnance"]

    # True-to-scale metric scale bar (0..1000 mm) at bottom left
    sx0, sy0 = 60.0, SHEET_H - 64.0
    seg_w = 100.0 * SCALE
    elems.append(f'<text x="{sx0:.1f}" y="{sy0 - 12:.1f}" font-size="11" font-weight="bold" fill="#1e1a16">METRIC SCALE BAR (TRUE SHEET SCALE: 0..1000 mm, 1:50 MODEL)</text>')
    for i in range(10):
        x = sx0 + i * seg_w
        fill = "#1e1a16" if i % 2 == 0 else "#f6f0e4"
        elems.append(f'<rect x="{x:.1f}" y="{sy0:.1f}" width="{seg_w:.1f}" height="10" fill="{fill}" stroke="#1e1a16" stroke-width="0.9"/>')
        if i % 2 == 0:
            elems.append(f'<text x="{x:.1f}" y="{sy0 + 24:.1f}" text-anchor="middle" font-size="10" fill="#1e1a16">{i * 100}</text>')
    x_end = sx0 + 10.0 * seg_w
    elems.append(f'<text x="{x_end:.1f}" y="{sy0 + 24:.1f}" text-anchor="middle" font-size="10" font-weight="bold" fill="#1e1a16">1000 mm</text>')

    # Architectural title block at bottom right
    tx, ty, tw, th = SHEET_W - 430.0, SHEET_H - 138.0, 396.0, 108.0
    elems.append(f'<rect x="{tx:.1f}" y="{ty:.1f}" width="{tw:.1f}" height="{th:.1f}" fill="#f1e8d6" stroke="#1e1a16" stroke-width="1.6"/>')
    elems.append(f'<line x1="{tx:.1f}" y1="{ty + 34:.1f}" x2="{tx + tw:.1f}" y2="{ty + 34:.1f}" stroke="#1e1a16" stroke-width="1.0"/>')
    elems.append(f'<text x="{tx + 14:.1f}" y="{ty + 23:.1f}" font-size="15" font-weight="bold" fill="#1e1a16">DREAMSHIPYARD — {meta["codename"].upper()}</text>')
    elems.append(f'<text x="{tx + 14:.1f}" y="{ty + 54:.1f}" font-size="11" fill="#3c3228">Scale: {meta["scale"]} | Method: POB Double-Planked + Building Jig</text>')
    elems.append(
        f'<text x="{tx + 14:.1f}" y="{ty + 73:.1f}" font-size="11" fill="#3c3228">'
        f'LOA {pr["lengthOverall"]:.0f}mm | Hull {pr["hullLength"]:.0f}mm | Beam {pr["beamMax"]:.0f}mm | H {pr["heightOverall"]:.0f}mm</text>'
    )
    elems.append(
        f'<text x="{tx + 14:.1f}" y="{ty + 93:.1f}" font-size="10.5" fill="#6c6256">'
        f'17 Stations (BH-01..BH-17) | {ordn["totalGuns"]} Guns | 3 Stern Lanterns | SSOT v{spec["schemaVersion"]}</text>'
    )
    return elems


def build_lines_svg(spec: dict[str, Any] | None = None) -> str:
    """Generate complete deterministic SVG markup for the Sprint 0 naval lines plan."""
    data = spec if spec is not None else load_ship_spec()
    hull = HullLines(data)

    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{int(SHEET_W)}" height="{int(SHEET_H)}" viewBox="0 0 {int(SHEET_W)} {int(SHEET_H)}">',
        "<defs><style>text { font-family: 'Helvetica Neue', Helvetica, Arial, sans-serif; }</style></defs>",
        f'<rect width="{int(SHEET_W)}" height="{int(SHEET_H)}" fill="#f7f2e7"/>',
        f'<rect x="18" y="18" width="{int(SHEET_W - 36)}" height="{int(SHEET_H - 36)}" fill="none" stroke="#1e1a16" stroke-width="2.0"/>',
        f'<rect x="24" y="24" width="{int(SHEET_W - 48)}" height="{int(SHEET_H - 48)}" fill="none" stroke="#8b5d16" stroke-width="0.8"/>',
        '<text x="48" y="54" font-size="16" font-weight="bold" fill="#1e1a16">SHEER PLAN — 1:50 OBSIDIAN PEARL (SSOT ORTHOGRAPHIC LINES PREVIEW)</text>',
    ]

    # Sheer Plan placed in top-left/wide band; origin (X=0, Z=0) at (485, 885)
    parts.extend(_render_sheer_plan(data, hull, ox=485.0, oy=885.0))
    # Half-Breadth Plan below Sheer Plan, aligned vertically at X=0 -> ox=485
    parts.extend(_render_half_breadth_plan(data, hull, ox=485.0, oy=1075.0))
    # Body Plan at upper right clear of bowsprit
    parts.extend(_render_body_plan(data, hull, cx=1365.0, by=510.0))
    # Metric scale bar & title block
    parts.extend(_render_scale_bar_and_title(data))

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def export_lines_preview(output_path: str = DEFAULT_OUTPUT) -> str:
    """Write `lines_preview.svg` and validate its XML structure."""
    svg_text = build_lines_svg()
    ET.fromstring(svg_text)
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as handle:
        handle.write(svg_text)
    return output_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Sprint 0 naval lines preview SVG from SSOT.")
    parser.add_argument("--output", default=DEFAULT_OUTPUT, help="Output SVG path")
    parser.add_argument("--check", action="store_true", help="Verify existing SVG matches deterministic SSOT output")
    args = parser.parse_args()

    expected = build_lines_svg()
    ET.fromstring(expected)

    if args.check:
        if not os.path.exists(args.output):
            print(f"ERROR: Missing SVG at {args.output}")
            return 1
        with open(args.output, "r", encoding="utf-8") as handle:
            actual = handle.read()
        if actual != expected:
            print(f"ERROR: {args.output} is out of date with shared/ship_spec.json")
            return 1
        print(f"OK: {args.output} is valid XML and matches SSOT deterministically ({len(expected)} bytes).")
        return 0

    out = export_lines_preview(args.output)
    print(f"Exported lines preview SVG: {out} ({len(expected)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
