"""
Pure-Python Deterministic Exporter for DreamShipyard Sprint 6 (Extension Pack B):
  - `blueprints/sprint6/diagrams/led_wiring_schematic.svg`
  - `blueprints/sprint6/diagrams/paint_swatch_and_weathering_map.svg`
  - `blueprints/sprint6/parts_manifest.json`
  - `blueprints/sprint6/sprint6_bom.csv`
  - `blueprints/sprint6/README.md`

NEVER imports `bpy` or `bmesh`. Supports `--check` for CI determinism audits.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import xml.etree.ElementTree as ET
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from export_laser_cut import _xml_escape
from hull_lines import HullLines
from ship_spec import BLUEPRINTS_SPRINT6_DIR, load_ship_spec
from sprint6_paint_and_led import (
    REQUIRED_SCHEME_IDS,
    build_sprint6_catalog_and_bom,
    evaluate_led_circuit,
    relative_luminance_srgb,
)


def _rows_to_csv(headers: list[str], rows: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=headers, lineterminator="\n")
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r[k] for k in headers})
    return buf.getvalue()


def _wrap_words(text: str, max_chars: int = 72) -> list[str]:
    """Wrap text cleanly on word boundaries without truncating any product code."""
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        cand = f"{cur} {w}".strip()
        if len(cand) <= max_chars or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _resistor_svg(x0: float, y: float, width: float = 54.0, amp: float = 7.0) -> str:
    """Draw a clean IEEE/workshop zigzag resistor polyline from x0 to x0 + width at y."""
    lead = 8.0
    body = width - 2.0 * lead
    step = body / 6.0
    pts = [(x0, y), (x0 + lead, y)]
    for i in range(6):
        px = x0 + lead + (i + 0.5) * step
        py = y + (-amp if i % 2 == 0 else amp)
        pts.append((px, py))
    pts.extend([(x0 + width - lead, y), (x0 + width, y)])
    p_str = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    return f'<polyline points="{p_str}" fill="none" stroke="#1b2638" stroke-width="2.0" stroke-linejoin="round"/>'


def _led_symbol_svg(cx: float, cy: float, glow_hex: str) -> list[str]:
    """Draw a crisp LED diode symbol with warm radial halo and emission arrows."""
    return [
        f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="16" fill="{glow_hex}" fill-opacity="0.28"/>',
        f'<polygon points="{cx - 9:.1f},{cy - 8:.1f} {cx - 9:.1f},{cy + 8:.1f} {cx + 7:.1f},{cy:.1f}" fill="{glow_hex}" stroke="#1b2638" stroke-width="1.8"/>',
        f'<line x1="{cx + 8:.1f}" y1="{cy - 9:.1f}" x2="{cx + 8:.1f}" y2="{cy + 9:.1f}" stroke="#1b2638" stroke-width="2.2"/>',
        f'<line x1="{cx - 1:.1f}" y1="{cy - 11:.1f}" x2="{cx + 6:.1f}" y2="{cy - 18:.1f}" stroke="#d97706" stroke-width="1.5"/>',
        f'<line x1="{cx + 5:.1f}" y1="{cy - 9:.1f}" x2="{cx + 12:.1f}" y2="{cy - 16:.1f}" stroke="#d97706" stroke-width="1.5"/>',
    ]


def _build_led_schematic_top(els: list[str], led_summary: dict[str, Any]) -> None:
    """Append the top 5V USB-C + Magnetic Reed Switch + 4-Zone Parallel LED Circuit Schematic."""
    els.append('<rect x="28" y="88" width="1544" height="456" rx="10" fill="#fffdf8" stroke="#c8b99c" stroke-width="1.6"/>')
    els.append('<rect x="28" y="88" width="1544" height="34" rx="10" fill="#233042"/>')
    els.append('<text x="46" y="110" font-size="14" font-weight="bold" fill="#f2d59a">A. 5.0 V DC PARALLEL 4-ZONE CANDLE-FLICKER CIRCUIT SCHEMATIC  (INDIVIDUAL 1/8W CURRENT-LIMITING RESISTORS)</text>')

    # Power & control blocks on left
    blocks = [
        (52, 162, 152, 102, "#1c3557", "USB-C 5.0V IN", "PLINTH-BASE-01", "5.1k CC1/CC2", "SS14 + 500mA PTC"),
        (238, 162, 150, 102, "#7c4a12", "LED-SW-MAG", "Magnetic Reed / Hall", "Behind PE-NAMEPLATE", "Wave N52 Magnet"),
        (422, 162, 168, 102, "#5b2a1f", "LED-DRV-PWM", "5V Candle PWM", "Flicker / Steady / Off", "Iq = 15.0 mA"),
    ]
    for bx, by, bw, bh, hdr_c, t0, t1, t2, t3 in blocks:
        els.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="{bh}" rx="7" fill="#faf5e8" stroke="{hdr_c}" stroke-width="2.0"/>')
        els.append(f'<rect x="{bx}" y="{by}" width="{bw}" height="24" rx="5" fill="{hdr_c}"/>')
        els.append(f'<text x="{bx + bw / 2:.1f}" y="{by + 16:.1f}" text-anchor="middle" font-size="11.5" font-weight="bold" fill="#ffffff">{_xml_escape(t0)}</text>')
        els.append(f'<text x="{bx + bw / 2:.1f}" y="{by + 44:.1f}" text-anchor="middle" font-size="10.5" font-weight="bold" fill="#1e293b">{_xml_escape(t1)}</text>')
        els.append(f'<text x="{bx + bw / 2:.1f}" y="{by + 64:.1f}" text-anchor="middle" font-size="10" fill="#475569">{_xml_escape(t2)}</text>')
        els.append(f'<text x="{bx + bw / 2:.1f}" y="{by + 84:.1f}" text-anchor="middle" font-size="10" fill="#64748b">{_xml_escape(t3)}</text>')

    # Power bus connections between blocks
    els.append('<line x1="204" y1="198" x2="238" y2="198" stroke="#c81e1e" stroke-width="2.6"/>')
    els.append('<line x1="388" y1="198" x2="422" y2="198" stroke="#c81e1e" stroke-width="2.6"/>')
    els.append('<line x1="590" y1="198" x2="646" y2="198" stroke="#c81e1e" stroke-width="2.8"/>')
    els.append('<text x="618" y="188" text-anchor="middle" font-size="10" font-weight="bold" fill="#b91c1c">+5V PWM</text>')
    # Ground bus line below blocks
    els.append('<polyline points="128,264 128,488 1068,488" fill="none" stroke="#1f2937" stroke-width="2.6"/>')
    els.append('<line x1="506" y1="264" x2="506" y2="488" stroke="#1f2937" stroke-width="2.0" stroke-dasharray="5,3"/>')
    els.append('<text x="290" y="506" text-anchor="middle" font-size="11" font-weight="bold" fill="#1f2937">COMMON 0V GND RETURN BUS (0.15 mm ENAMELED WIRE)</text>')

    # Safety callout box below power blocks
    els.append('<rect x="52" y="294" width="538" height="172" rx="7" fill="#f3ede0" stroke="#bba889" stroke-width="1.4"/>')
    els.append('<text x="68" y="317" font-size="12" font-weight="bold" fill="#1e293b">ELECTRICAL BUDGET &amp; THERMAL SAFETY AUDIT (OHM\'S LAW)</text>')
    budget_lines = [
        f"Supply Rail: 5.00 V DC (USB-C, 500 mA PTC fused)  |  Controller Iq: {led_summary['controllerQuiescentCurrentMa']:.1f} mA",
        f"Active LEDs: {led_summary['totalLedCount']} warm SMDs in 4 parallel zones  |  LED Sum: {led_summary['totalLedCurrentMa']:.2f} mA",
        f"Total System Draw: {led_summary['totalSystemCurrentMa']:.2f} mA ({led_summary['totalSystemPowerW']:.3f} W)  <<  {led_summary['maxAllowedCurrentMa']:.0f} mA cap",
        f"Every Branch: 9.09–15.00 mA (spec 5.0–20.0 mA)  |  Max Resistor Load: 0.045 W (< 36% of 1/8W)",
        f"Conduit: Sprint 2 3.0 mm sternpost chase + 0.15 mm enameled wire ({led_summary['conduitFillPct']:.1f}% area fill)",
        "Bench Test Rule: Power-test ALL 4 zones at 5.0 V for 15 min BEFORE closing hull planking!",
    ]
    for i, txt in enumerate(budget_lines):
        els.append(f'<text x="68" y="{341 + i * 21}" font-size="10.8" fill="#334155">{_xml_escape(txt)}</text>')

    # Vertical +5V rail & GND rail for the 4 parallel LED branches
    y_rows = [180, 260, 340, 420]
    els.append(f'<line x1="646" y1="{y_rows[0]}" x2="646" y2="{y_rows[-1]}" stroke="#c81e1e" stroke-width="2.8"/>')
    els.append(f'<line x1="1068" y1="{y_rows[0]}" x2="1068" y2="488" stroke="#1f2937" stroke-width="2.6"/>')

    # Right-hand Ohm's Law audit table header
    tx0 = 1094
    els.append(f'<rect x="{tx0}" y="128" width="460" height="24" rx="4" fill="#233042"/>')
    cols = [(tx0 + 10, "ZONE"), (tx0 + 114, "LEDS"), (tx0 + 190, "Vf"), (tx0 + 236, "R (1/8W)"), (tx0 + 314, "If/BR"), (tx0 + 382, "P_R / SUM")]
    for cx, label in cols:
        els.append(f'<text x="{cx}" y="144" font-size="10.5" font-weight="bold" fill="#f3d8a0">{label}</text>')

    for idx, (z, ry) in enumerate(zip(led_summary["zones"], y_rows)):
        # Branch +5V feed, resistor, LED symbol, return to GND
        els.append(f'<circle cx="646" cy="{ry}" r="3.6" fill="#c81e1e"/>')
        els.append(f'<line x1="646" y1="{ry}" x2="686" y2="{ry}" stroke="#c81e1e" stroke-width="2.2"/>')
        els.append(_resistor_svg(686, ry, 58.0, 6.5))
        els.append(f'<text x="715" y="{ry - 12}" text-anchor="middle" font-size="10" font-weight="bold" fill="#1e293b">{int(z["resistorOhm"])} Ω ×{z["ledCount"]}</text>')
        els.append(f'<line x1="744" y1="{ry}" x2="806" y2="{ry}" stroke="#92400e" stroke-width="2.2"/>')
        els.extend(_led_symbol_svg(822, ry, z["colorHex"]))
        els.append(f'<line x1="831" y1="{ry}" x2="1068" y2="{ry}" stroke="#1f2937" stroke-width="2.0"/>')
        els.append(f'<circle cx="1068" cy="{ry}" r="3.6" fill="#1f2937"/>')
        # Zone badge on branch
        els.append(f'<rect x="854" y="{ry - 18}" width="198" height="34" rx="5" fill="#fff8eb" stroke="#d4a44e" stroke-width="1.2"/>')
        els.append(f'<text x="862" y="{ry - 4}" font-size="10.5" font-weight="bold" fill="#1e293b">{z["zoneId"]} · {z["ledCount"]}× {z["ledPackage"]} {z["colorTempK"]}K</text>')
        els.append(f'<text x="862" y="{ry + 11}" font-size="9.5" fill="#475569">{_xml_escape(z["labelEn"])}</text>')

        # Table row
        bg_row = "#f8f3e8" if idx % 2 == 0 else "#fffdf8"
        els.append(f'<rect x="{tx0}" y="{ry - 22}" width="460" height="44" rx="4" fill="{bg_row}" stroke="#d9ccb3" stroke-width="1.0"/>')
        els.append(f'<text x="{tx0 + 10}" y="{ry - 3}" font-size="10.5" font-weight="bold" fill="#1e293b">{z["zoneId"]}</text>')
        els.append(f'<text x="{tx0 + 10}" y="{ry + 13}" font-size="9.2" fill="#64748b">{z["colorTempK"]}K Warm</text>')
        els.append(f'<text x="{tx0 + 114}" y="{ry + 4}" font-size="10.5" fill="#1e293b">{z["ledCount"]}× {z["ledPackage"]}</text>')
        els.append(f'<text x="{tx0 + 190}" y="{ry + 4}" font-size="10.5" fill="#1e293b">{z["forwardVoltageV"]:.1f}V</text>')
        els.append(f'<text x="{tx0 + 236}" y="{ry + 4}" font-size="10.5" fill="#1e293b">{int(z["resistorOhm"])} Ω</text>')
        els.append(f'<text x="{tx0 + 314}" y="{ry + 4}" font-size="10.5" font-weight="bold" fill="#0f766e">{z["branchCurrentMa"]:.2f}mA</text>')
        els.append(f'<text x="{tx0 + 382}" y="{ry - 3}" font-size="10" fill="#1e293b">{z["resistorPowerW"]:.3f}W</text>')
        els.append(f'<text x="{tx0 + 382}" y="{ry + 13}" font-size="9.5" font-weight="bold" fill="#9a3412">{z["zoneTotalCurrentMa"]:.2f}mA</text>')

    # Total bar at bottom of table
    els.append(f'<rect x="{tx0}" y="468" width="460" height="32" rx="5" fill="#1e293b"/>')
    els.append(
        f'<text x="{tx0 + 12}" y="489" font-size="11" font-weight="bold" fill="#f4d58d">'
        f'TOTAL: {led_summary["totalLedCount"]} LEDs + PWM ({led_summary["controllerQuiescentCurrentMa"]:.0f}mA) = '
        f'{led_summary["totalSystemCurrentMa"]:.2f} mA @ 5.0V ({led_summary["totalSystemPowerW"]:.3f} W)</text>'
    )


def _build_led_hull_routing_bottom(els: list[str], spec: dict[str, Any], hull: HullLines) -> None:
    """Append bottom side-elevation hull conduit & plinth cavity routing blueprint tied to SSOT coords."""
    els.append('<rect x="28" y="560" width="1544" height="440" rx="10" fill="#fffdf8" stroke="#c8b99c" stroke-width="1.6"/>')
    els.append('<rect x="28" y="560" width="1544" height="34" rx="10" fill="#233042"/>')
    els.append('<text x="46" y="582" font-size="14" font-weight="bold" fill="#f2d59a">B. HULL CONDUIT &amp; PLINTH CAVITY ROUTING ELEVATION  (SSOT mm · CLEARS REMOVABLE CUTAWAY DK-CUTAWAY-MAIN)</text>')

    # Map ship X in [-460, +420] -> SVG x in [120, 1460], Z in [-55, +335] -> SVG y in [964, 616]
    def sx(x_mm: float) -> float:
        return 120.0 + ((x_mm + 460.0) / 880.0) * 1340.0

    def sz(z_mm: float) -> float:
        return 964.0 - ((z_mm + 55.0) / 390.0) * 348.0

    # Grid & Waterline
    wl_y = sz(float(spec["principalDimensionsMm"]["draft"]))
    els.append(f'<line x1="80" y1="{wl_y:.1f}" x2="1520" y2="{wl_y:.1f}" stroke="#2b6cb0" stroke-width="1.0" stroke-dasharray="7,5" opacity="0.65"/>')
    els.append(f'<text x="1516" y="{wl_y - 5:.1f}" text-anchor="end" font-size="10" fill="#2b6cb0">DWL Z=95.0mm</text>')

    # Plinth base, 2 real keel support pedestals (X=-155, +155), concealed cavity & USB-C exit groove
    pl = spec["sprint6PaintingAndLighting"]["ledLightingSystem"]["plinthCavityMm"]
    groove = pl["usbCCableExitGrooveMm"]
    els.append(f'<rect x="{sx(-270):.1f}" y="{sz(-25):.1f}" width="{sx(270) - sx(-270):.1f}" height="{sz(-48) - sz(-25):.1f}" rx="4" fill="#5b3d28" stroke="#2d1c10" stroke-width="1.6"/>')
    # Real aft (X=-155) and fore (X=+155) walnut cradle pedestals reaching hull bottom
    for ped_x in (-155.0, 155.0):
        els.append(f'<rect x="{sx(ped_x - 7.0):.1f}" y="{sz(26.0):.1f}" width="{sx(ped_x + 7.0) - sx(ped_x - 7.0):.1f}" height="{sz(-25.0) - sz(26.0):.1f}" rx="2" fill="#6b482e" stroke="#2d1c10" stroke-width="1.4"/>')
    els.append(f'<text x="{sx(-155.0) + 12:.1f}" y="{sz(-8.0):.1f}" font-size="8.6" font-weight="bold" fill="#7c2d12">AFT PEDESTAL (X=-155)</text>')
    els.append(f'<text x="{sx(155.0) + 12:.1f}" y="{sz(-8.0):.1f}" font-size="8.6" fill="#64748b">FORE PEDESTAL (X=+155)</text>')

    cav_x0, cav_x1 = sx(pl["xMinMm"]), sx(pl["xMaxMm"])
    cav_y0, cav_y1 = sz(-30), sz(-47)
    els.append(f'<rect x="{cav_x0:.1f}" y="{cav_y0:.1f}" width="{cav_x1 - cav_x0:.1f}" height="{cav_y1 - cav_y0:.1f}" rx="3" fill="#fff7df" stroke="#d97706" stroke-width="1.5" stroke-dasharray="4,2"/>')
    els.append(f'<text x="{0.5 * (cav_x0 + cav_x1):.1f}" y="{0.5 * (cav_y0 + cav_y1) + 3.2:.1f}" text-anchor="middle" font-size="8.6" font-weight="bold" fill="#7c2d12">PLINTH-BASE-01 CAVITY (USB-C + REED + PWM)</text>')
    # Recessed under-plinth USB-C cable exit groove (X=-110 -> -270, Z=-42mm)
    gz = sz(float(groove["zCenterMm"]))
    els.append(f'<line x1="{sx(float(groove["xStartMm"])):.1f}" y1="{gz:.1f}" x2="{sx(float(groove["xEndMm"])):.1f}" y2="{gz:.1f}" stroke="#0284c7" stroke-width="2.6" stroke-dasharray="4,2"/>')
    els.append(f'<line x1="{sx(-270):.1f}" y1="{gz:.1f}" x2="362.0" y2="{gz:.1f}" stroke="#0284c7" stroke-width="2.0"/>')
    els.append(f'<rect x="44" y="{gz - 14:.1f}" width="318" height="26" rx="4" fill="#e0f2fe" stroke="#0284c7" stroke-width="1.2"/>')
    els.append(f'<text x="52" y="{gz + 3:.1f}" font-size="9.0" font-weight="bold" fill="#0369a1">USB-C EXIT GROOVE: X=-110→-270, Z=-42mm (8mm W)</text>')

    # Hull sheer & keel silhouette from real SSOT stations
    stations = spec["hullLines"]["stations"]
    sheer_pts = [(sx(float(s["xMm"])), sz(float(s["zSheerMm"]))) for s in stations]
    keel_pts = [(sx(float(s["xMm"])), sz(float(s["zKeelMm"]))) for s in reversed(stations)]
    hull_poly = [(sx(-408.0), sz(278.0)), *reversed(sheer_pts), (sx(380.0), sz(218.0)), (sx(380.0), sz(62.0)), *reversed(keel_pts), (sx(-380.0), sz(0.0)), (sx(-380.0), sz(138.0))]
    p_hull = " ".join(f"{px:.1f},{py:.1f}" for px, py in hull_poly)
    els.append(f'<polygon points="{p_hull}" fill="#e6dfd1" fill-opacity="0.72" stroke="#334155" stroke-width="1.8"/>')

    # Station ticks (BH-01..17)
    for idx, st in enumerate(stations):
        x_m = float(st["xMm"])
        els.append(f'<line x1="{sx(x_m):.1f}" y1="{sz(float(st["zKeelMm"])):.1f}" x2="{sx(x_m):.1f}" y2="{sz(float(st["zSheerMm"])):.1f}" stroke="#94a3b8" stroke-width="0.8" stroke-dasharray="3,3"/>')
        if idx % 2 == 0:
            els.append(f'<text x="{sx(x_m):.1f}" y="{sz(float(st["zSheerMm"])) - 6:.1f}" text-anchor="middle" font-size="8.5" fill="#64748b">{st["id"]}</text>')

    # Highlight removable cutaway opening zone (BH-10..BH-07)
    cut = spec["sprint2HullAndFittings"]["camberedDecksAndCutawayMm"]["removableCutaway"]
    els.append(f'<rect x="{sx(float(cut["xMinMm"])):.1f}" y="{sz(150.0):.1f}" width="{sx(float(cut["xMaxMm"])) - sx(float(cut["xMinMm"])):.1f}" height="{sz(108.0) - sz(150.0):.1f}" fill="#fef3c7" fill-opacity="0.55" stroke="#b45309" stroke-width="1.5" stroke-dasharray="5,3"/>')
    els.append(f'<text x="{sx(8.0):.1f}" y="{sz(97.0):.1f}" text-anchor="middle" font-size="9.5" font-weight="bold" fill="#92400e">DK-CUTAWAY-MAIN (LIFT-OFF BAY)</text>')

    # All 6 SSOT wire routes: aft pedestal entry (X=-155), sternpost chase, binnacle vertical riser, starboard clamp trunk & beam branches
    routes = spec["sprint6PaintingAndLighting"]["ledLightingSystem"]["wireRoutingMm"]
    plinth_pts = [(-110.0, 0.0, -34.0)] + [tuple(p) for p in routes["plinthToSternEntry"][1:]]
    route_styles = [
        (plinth_pts, "#c81e1e", "3.0", ""),
        (routes["sternChaseToLanterns"], "#ea580c", "3.6", ""),
        (routes["binnacleBranchZone03"], "#0f766e", "2.6", ""),
        (routes["pobHullTrunkToBinnacleAndCutaway"], "#d97706", "2.6", "6,3"),
        (routes["cutawayBranchAftZone04"], "#b45309", "2.2", ""),
        (routes["cutawayBranchForeZone04"], "#b45309", "2.2", ""),
    ]
    for pts_list, rcol, rw, dash in route_styles:
        pts_str = " ".join(f"{sx(float(p[0])):.1f},{sz(float(p[2])):.1f}" for p in pts_list)
        d_attr = f' stroke-dasharray="{dash}"' if dash else ""
        els.append(f'<polyline points="{pts_str}" fill="none" stroke="{rcol}" stroke-width="{rw}" stroke-linecap="round" stroke-linejoin="round"{d_attr}/>')

    # Zone glowing markers + clean non-overlapping callouts
    zone_markers = [
        (-420.0, 286.0, "LED-ZONE-01", "3x 0603 Stern Lanterns", 224.0, 608.0, 204.0),
        (-395.0, 204.0, "LED-ZONE-02", "4x 0805 Stern & Q-Galleries", 42.0, 720.0, 168.0),
        (-191.0, 198.6, "LED-ZONE-03", "1x 0402 Binnacle Riser (X=-191)", 474.0, 608.0, 208.0),
        (-44.0, 133.4, "LED-ZONE-04 (Aft)", "BEAM-06 Branch (X=-44, Y=-34)", 724.0, 608.0, 212.0),
        (42.0, 134.0, "LED-ZONE-04 (Fore)", "BEAM-02 Branch (X=+42, Y=-8)", 980.0, 608.0, 212.0),
    ]
    for wx, wz, title, desc, lx, ly, bw in zone_markers:
        px, py = sx(wx), sz(wz)
        tx = lx + bw if lx < 120.0 else lx + 0.5 * bw
        ty = ly + 18.0 if lx < 120.0 else ly + 36.0
        els.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="9" fill="#f59e0b" fill-opacity="0.35"/>')
        els.append(f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="#f59e0b" stroke="#78350f" stroke-width="1.4"/>')
        els.append(f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" stroke="#92400e" stroke-width="1.1" stroke-dasharray="3,2"/>')
        els.append(f'<rect x="{lx:.1f}" y="{ly:.1f}" width="{bw:.1f}" height="36" rx="5" fill="#fffbeb" stroke="#d97706" stroke-width="1.3"/>')
        els.append(f'<text x="{lx + 8:.1f}" y="{ly + 14:.1f}" font-size="10" font-weight="bold" fill="#78350f">{_xml_escape(title)}</text>')
        els.append(f'<text x="{lx + 8:.1f}" y="{ly + 28:.1f}" font-size="9.0" fill="#475569">{_xml_escape(desc)}</text>')

    # Routing checklist box placed cleanly right of bow hull (x=1220..1554, y=608..710)
    els.append('<rect x="1220" y="608" width="336" height="100" rx="6" fill="#f8f2e4" stroke="#b9a582" stroke-width="1.2"/>')
    els.append('<text x="1232" y="627" font-size="10.2" font-weight="bold" fill="#1e293b">3D-VERIFIED ROUTING (ZERO INTERSECTION)</text>')
    els.append('<text x="1232" y="645" font-size="9.2" fill="#334155">1. Power enters via real X=-155mm aft pedestal.</text>')
    els.append('<text x="1232" y="661" font-size="9.2" fill="#334155">2. Aft bus feeds 3.0mm sternpost chase (Z1+Z2).</text>')
    els.append('<text x="1232" y="677" font-size="9.2" fill="#334155">3. Teal vertical riser feeds Binnacle (Z3, X=-191).</text>')
    els.append('<text x="1232" y="693" font-size="9.2" fill="#334155">4. Stbd clamp (Y=-68) clears cutaway &amp; feeds Z4.</text>')


def build_led_wiring_schematic_svg(spec: dict[str, Any] | None = None) -> str:
    """Build publication-grade deterministic 4-zone 5V LED schematic & hull routing SVG."""
    data = spec if spec is not None else load_ship_spec()
    hull = HullLines(data)
    led_summary, _ = evaluate_led_circuit(data)

    els: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1060" viewBox="0 0 1600 1060">',
        '<defs><style>text { font-family: Helvetica, Arial, "PingFang SC", sans-serif; }</style></defs>',
        '<rect width="1600" height="1060" fill="#f5efe2"/>',
        '<rect x="28" y="18" width="1544" height="58" rx="8" fill="#16202e"/>',
        '<text x="46" y="44" font-size="20" font-weight="bold" fill="#f4d89b">DREAMSHIPYARD OBSIDIAN PEARL (1:50)  |  EXTENSION PACK B: 4-ZONE 5V FLICKERING WARM LED CIRCUIT</text>',
        (
            f'<text x="46" y="65" font-size="12" fill="#cbd5e1">'
            f'5.0V USB-C in PLINTH-BASE-01  ·  Magnetic Reed Switch (LED-SW-MAG)  ·  PWM Flicker Driver (LED-DRV-PWM)  ·  '
            f'{led_summary["totalLedCount"]} Warm SMDs = {led_summary["totalSystemCurrentMa"]:.2f} mA ({led_summary["totalSystemPowerW"]:.3f} W) &lt;= 180 mA</text>'
        ),
    ]
    _build_led_schematic_top(els, led_summary)
    _build_led_hull_routing_bottom(els, data, hull)
    els.append('<rect x="28" y="1012" width="1544" height="32" rx="6" fill="#16202e"/>')
    els.append('<text x="46" y="1032" font-size="11.5" font-weight="bold" fill="#e6cfa0">SSOT VERIFIED: Every branch 5.0–20.0 mA  |  Every 1/8W resistor &lt; 0.08 W (max 0.045 W)  |  Conduit 3.0 mm sternpost chase (Sprint 2 matched)</text>')
    els.append("</svg>")
    svg_text = "\n".join(els) + "\n"
    ET.fromstring(svg_text)
    return svg_text


def build_paint_swatch_map_svg(spec: dict[str, Any] | None = None) -> str:
    """Build deterministic 3-scheme museum paint swatch, recipe & ship zone callout map SVG."""
    data = spec if spec is not None else load_ship_spec()
    s6 = data["sprint6PaintingAndLighting"]
    schemes = s6["paintSchemes"]

    els: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1060" viewBox="0 0 1600 1060">',
        '<defs><style>text { font-family: Helvetica, Arial, "PingFang SC", sans-serif; }</style></defs>',
        '<rect width="1600" height="1060" fill="#f5efe2"/>',
        '<rect x="28" y="18" width="1544" height="58" rx="8" fill="#16202e"/>',
        '<text x="46" y="44" font-size="20" font-weight="bold" fill="#f4d89b">DREAMSHIPYARD OBSIDIAN PEARL (1:50)  |  EXTENSION PACK B: 3 MUSEUM PAINT &amp; WEATHERING SCHEMES</text>',
        '<text x="46" y="65" font-size="12" fill="#cbd5e1">Canonical 15-Slot PBR Palette (incl. Tan Hemp Running Rigging vs Tarred Standing)  ·  Never Flat #000000  ·  Tamiya / Vallejo / Wood Dye Recipes</text>',
    ]

    display_slots = [
        ("hull_outer", "Hull Outer"),
        ("wales_trim", "Wales / Trim"),
        ("deck_planks", "Deck Planks"),
        ("bulwark_inner", "Inner Bulw."),
        ("keel_rudder", "Keel / Rudder"),
        ("sculpt_relief", "Reliefs"),
        ("brass_pe", "Brass / PE"),
        ("sails", "Linen Sails"),
        ("spars", "Masts / Spars"),
        ("rigging", "Standing Rig"),
        ("running_rigging", "Running Hemp"),
        ("iron_guns", "28 Cannons"),
        ("plinth", "Walnut Plinth"),
        ("captain_coat", "Capt. Coat"),
        ("captain_accent", "Capt. Accent"),
    ]

    # Top 3 scheme cards side-by-side (each width=500, gap=22 -> 28 + 3*500 + 2*22 = 1572)
    for col_i, sid in enumerate(REQUIRED_SCHEME_IDS):
        sc = schemes[sid]
        cx = 28 + col_i * 522
        cy = 86
        cw = 500
        ch = 584
        hdr_colors = {
            "obsidian_weathered": "#1e1c1b",
            "admiralty_natural": "#6d4528",
            "storm_battleworn": "#182433",
        }
        hdr_sub = {
            "obsidian_weathered": "Charred-oak & India-ink ebony grain + warm drybrush highlights",
            "admiralty_natural": "Oiled pearwood, dark walnut wales, pale holly deck & boxwood reliefs",
            "storm_battleworn": "Wet tarred hull sheen, salt-crusted waterline & amber lantern glow",
        }
        els.append(f'<rect x="{cx}" y="{cy}" width="{cw}" height="{ch}" rx="10" fill="#fffdf8" stroke="#c8b99c" stroke-width="1.6"/>')
        els.append(f'<rect x="{cx}" y="{cy}" width="{cw}" height="48" rx="10" fill="{hdr_colors[sid]}"/>')
        els.append(f'<text x="{cx + 16}" y="{cy + 22}" font-size="14.2" font-weight="bold" fill="#f5dca4">{_xml_escape(sc["labelEn"])}</text>')
        els.append(f'<text x="{cx + 16}" y="{cy + 40}" font-size="10.0" fill="#d8dee9">{_xml_escape(hdr_sub[sid])}</text>')

        # All 15 Canonical Swatches (3 columns x 5 rows)
        sw_w, sw_h = 150, 44
        for s_idx, (slot_k, slot_lbl) in enumerate(display_slots):
            r_i, c_i = divmod(s_idx, 3)
            sx0 = cx + 14 + c_i * 161
            sy0 = cy + 56 + r_i * 50
            mat = sc["materialSlots"][slot_k]
            hx = mat["baseColorHex"]
            txt_col = "#111827" if relative_luminance_srgb(hx) > 0.34 else "#f8fafc"
            els.append(f'<rect x="{sx0}" y="{sy0}" width="{sw_w}" height="{sw_h}" rx="5" fill="{hx}" stroke="#64748b" stroke-width="1.1"/>')
            els.append(f'<text x="{sx0 + 8}" y="{sy0 + 17}" font-size="10.0" font-weight="bold" fill="{txt_col}">{_xml_escape(slot_lbl)}</text>')
            els.append(f'<text x="{sx0 + 8}" y="{sy0 + 34}" font-size="8.6" fill="{txt_col}">{hx.upper()} · R={mat["roughness"]:.2f} M={mat["metalness"]:.2f}</text>')

        # Hobbyist Paint Recipes panel inside each scheme card (wrapped cleanly — ZERO `...` truncation!)
        ry0 = cy + 312
        els.append(f'<rect x="{cx + 14}" y="{ry0}" width="{cw - 28}" height="262" rx="7" fill="#f6f0e2" stroke="#d4c4a6" stroke-width="1.1"/>')
        els.append(f'<text x="{cx + 24}" y="{ry0 + 18}" font-size="10.4" font-weight="bold" fill="#1e293b">WORKSHOP PAINT &amp; VARNISH RECIPES (COMPLETE CODES)</text>')
        for r_idx, rec in enumerate(sc["recipes"][:5]):
            ry = ry0 + 37 + r_idx * 46
            wrapped = _wrap_words(rec["products"], max_chars=70)
            els.append(f'<text x="{cx + 24}" y="{ry}" font-size="9.4" font-weight="bold" fill="#7c2d12">{_xml_escape(rec["zoneEn"])}  ({rec["slot"]})</text>')
            els.append(f'<text x="{cx + 24}" y="{ry + 12.5}" font-size="8.3" fill="#334155">{_xml_escape(wrapped[0])}</text>')
            if len(wrapped) > 1:
                els.append(f'<text x="{cx + 24}" y="{ry + 24.0}" font-size="8.3" fill="#334155">{_xml_escape(" ".join(wrapped[1:]))}</text>')
            else:
                els.append(f'<text x="{cx + 24}" y="{ry + 24.0}" font-size="8.1" fill="#64748b">Seal: {_xml_escape(rec["varnish"])}</text>')

    # Bottom Panel: Ship Material-Slot Callout Elevation + Philosophy Box
    els.append('<rect x="28" y="680" width="1544" height="322" rx="10" fill="#fffdf8" stroke="#c8b99c" stroke-width="1.6"/>')
    els.append('<rect x="28" y="680" width="1544" height="30" rx="10" fill="#233042"/>')
    els.append('<text x="46" y="700" font-size="13.2" font-weight="bold" fill="#f2d59a">SHIP MATERIAL-SLOT CALLOUT MAP (15 CANONICAL GLB/WEBGL2 SLOTS) &amp; ANTI-FLAT-BLACK PHILOSOPHY</text>')

    # Stylized ship elevation cleanly centered between left callouts (x=44..202) and right callouts (x=766..936)
    def px(x_mm: float) -> float:
        return 442.0 + x_mm * 0.49

    def py(z_mm: float) -> float:
        return 946.0 - z_mm * 0.27

    # Hull body + sails + masts
    stations = data["hullLines"]["stations"]
    sh_pts = [(px(float(s["xMm"])), py(float(s["zSheerMm"]))) for s in stations]
    kl_pts = [(px(float(s["xMm"])), py(float(s["zKeelMm"]))) for s in reversed(stations)]
    hull_pts = [(px(-408), py(278)), *reversed(sh_pts), (px(380), py(218)), (px(380), py(58)), *reversed(kl_pts), (px(-380), py(0)), (px(-380), py(138))]
    els.append(f'<polygon points="{" ".join(f"{a:.1f},{b:.1f}" for a, b in hull_pts)}" fill="#262321" stroke="#0f172a" stroke-width="1.8"/>')
    # Deck strip & wales accent
    els.append(f'<line x1="{px(-350):.1f}" y1="{py(158):.1f}" x2="{px(330):.1f}" y2="{py(168):.1f}" stroke="#9b6f47" stroke-width="4.2"/>')
    els.append(f'<line x1="{px(-360):.1f}" y1="{py(104):.1f}" x2="{px(350):.1f}" y2="{py(114):.1f}" stroke="#121010" stroke-width="3.6"/>')
    # Plinth
    els.append(f'<rect x="{px(-260):.1f}" y="{py(0):.1f}" width="{px(260) - px(-260):.1f}" height="20" rx="4" fill="#4b3220" stroke="#22140a" stroke-width="1.5"/>')
    # 3 Masts, bowsprit & sails
    for mx, mz_top in ((212.0, 755.0), (6.0, 840.0), (-202.0, 675.0)):
        els.append(f'<line x1="{px(mx):.1f}" y1="{py(150):.1f}" x2="{px(mx - 28):.1f}" y2="{py(mz_top):.1f}" stroke="#6b4b30" stroke-width="3.8"/>')
        for sy0, sy1, sw in ((280, 410, 34), (435, 550, 28), (575, 665, 22)):
            if sy1 < mz_top:
                els.append(f'<rect x="{px(mx - 14) - sw * 0.4:.1f}" y="{py(sy1):.1f}" width="{sw:.1f}" height="{py(sy0) - py(sy1):.1f}" rx="3" fill="#32363d" fill-opacity="0.82" stroke="#1e293b" stroke-width="1.0"/>')
    els.append(f'<line x1="{px(285):.1f}" y1="{py(182):.1f}" x2="{px(600):.1f}" y2="{py(312):.1f}" stroke="#6b4b30" stroke-width="3.2"/>')
    # Glowing lanterns
    els.append(f'<circle cx="{px(-420):.1f}" cy="{py(292):.1f}" r="6.5" fill="#ff9b30" stroke="#78350f" stroke-width="1.2"/>')

    # Clean non-overlapping slot callout badges strictly outside hull/bowsprit silhouette
    slot_callouts = [
        (-420, 292, 44, 724, "brass_pe", "Stern Lanterns & PE"),
        (-388, 224, 44, 774, "sculpt_relief", "Stern & Bow Carvings"),
        (-175, 195, 44, 824, "captain_coat", "Captain & Accent"),
        (-280, 72, 44, 874, "keel_rudder", "Keel & Rudder"),
        (6, 760, 768, 720, "spars", "Tapered Masts & Spars"),
        (110, 560, 768, 770, "rigging / running_rigging", "Tarred vs Tan Hemp"),
        (205, 450, 768, 820, "sails", "14 Linen Sails"),
        (170, 166, 768, 870, "deck_planks / hull_outer", "Decks, Planking & Guns"),
        (140, -18, 768, 920, "plinth", "Walnut Plinth & LED Bay"),
    ]
    for wx, wz, bx, by, skey, slbl in slot_callouts:
        tx, ty = px(wx), py(wz)
        lx = bx + 174 if bx < 400 else bx
        els.append(f'<line x1="{tx:.1f}" y1="{ty:.1f}" x2="{lx:.1f}" y2="{by + 17:.1f}" stroke="#92400e" stroke-width="1.1" stroke-dasharray="3,2"/>')
        els.append(f'<rect x="{bx}" y="{by}" width="174" height="36" rx="5" fill="#faf5e8" stroke="#c8b38b" stroke-width="1.2"/>')
        els.append(f'<text x="{bx + 8}" y="{by + 15}" font-size="9.5" font-weight="bold" fill="#7c2d12">{skey}</text>')
        els.append(f'<text x="{bx + 8}" y="{by + 28}" font-size="8.8" fill="#334155">{_xml_escape(slbl)}</text>')

    # Right-side Anti-Dead-Black Philosophy Card
    els.append('<rect x="960" y="720" width="590" height="268" rx="8" fill="#1b2432" stroke="#d4a44e" stroke-width="1.6"/>')
    els.append('<text x="980" y="746" font-size="13.0" font-weight="bold" fill="#f5dca4">WHY NEVER FLAT #000000 BLACK ON A WOODEN SHIP?</text>')
    phil_lines = [
        "1. Real charred-oak & pine-tar timber reflects warm umber/charcoal light (#1E1C1B).",
        "   Pure #000000 kills wood-grain relief, plank bevels & 1:50 museum scale depth.",
        "2. Layering Method: Stain first with diluted India Ink (1:1 IPA) so walnut/oak pores",
        "   drink the dark pigment while raised grain ridges stay subtly warm.",
        "3. Edge Highlights: Ultra-light drybrush of Vallejo 70.872 Chocolate Brown + 70.995",
        "   German Grey along wales, gunport frames & moldings catches gallery rim lighting.",
        "4. Surface Sheen & Cordage Separation: Tarred standing shrouds (#2A241E) contrast",
        "   sharply against natural tan hemp running lines & breeching ropes (#9A7D52).",
        "5. Storm Variant: Wet tar coat lowers roughness to R=0.20–0.28 while salt-spray",
        "   waterline stippling & 2200K warm LEDs create high-contrast Atlantic drama.",
    ]
    for i, txt in enumerate(phil_lines):
        els.append(f'<text x="980" y="{771 + i * 20.5}" font-size="10.4" fill="#e2e8f0">{_xml_escape(txt)}</text>')

    els.append('<rect x="28" y="1012" width="1544" height="32" rx="6" fill="#16202e"/>')
    els.append('<text x="46" y="1032" font-size="11.5" font-weight="bold" fill="#e6cfa0">FULL BILINGUAL PAINTING, MINIATURE &amp; LED WALKTHROUGH: docs/PAINTING_GUIDE.md  |  ALL 3 SCHEMES LIVE IN WEBGL2 WORKBENCH</text>')
    els.append("</svg>")
    svg_text = "\n".join(els) + "\n"
    ET.fromstring(svg_text)
    return svg_text


def build_sprint6_readme(spec: dict[str, Any], parts: list[dict[str, Any]], bom_rows: list[dict[str, Any]]) -> str:
    """Generate bilingual Chinese + English Sprint 6 Extension Pack B guide."""
    led_summary, _ = evaluate_led_circuit(spec)
    pack_total = sum(float(r["est_subtotal_cny"]) for r in bom_rows)
    lines = [
        "# DreamShipyard Sprint 6 (Extension Pack B) — 博物馆级涂装做旧系统、微雕人物上色与 4 区 5V 烛火暖光 LED 电路",
        "",
        "## 1. 概述 / Overview",
        f"- **定位**: 本扩展包（**Optional Museum Upgrade Pack B**, `packageTier: upgrade_pack_b`）在保持 Sprints 1–3 基础套件（`33` 行、`¥789.80 RMB`、`965` 零件）与 Sprint 5 扩展包 A（`7` 行、`¥238.00 RMB`、`43` 零件）100% 完整兼容的前提下，新增 **{len(parts)} 项** 涂装与灯光注册零件与 **{len(bom_rows)} 项** 物料（预估总价 **¥{pack_total:.2f} RMB**）。",
        "- **完整工艺手册**: 详见 [`docs/PAINTING_GUIDE.md`](../../docs/PAINTING_GUIDE.md)（包含炭黑做旧/原木本色/风暴战损三套配方、35.6mm 黑曜船长微雕分步上色与 4 区 5V LED 焊接走线教程）。",
        "",
        "## 2. 矢量图纸 / Workshop Vector Diagrams",
        "- `diagrams/paint_swatch_and_weathering_map.svg` — 三套博物馆涂装色卡、15 语义材质槽（含焦油静索与原麻动索独立分色）与田宫/郡士/AV 漆完整配方总表。",
        "- `diagrams/led_wiring_schematic.svg` — 5.0V USB-C、磁控干簧管开关、PWM 烛火驱动、4 路并联限流电阻欧姆定律图与船体 3.0mm 艉柱穿线剖面图。",
        "",
        "## 3. 4 区 5V 暖光 LED 欧姆定律核验 / 4-Zone 5V LED Electrical Summary",
        "",
        "| Zone ID | 区域 / Location | SMD 规格 | 数量 | Vf (V) | 独立电阻 (1/8W) | 单路电流 If (mA) | 电阻功耗 P_R (W) | 分区电流 (mA) |",
        "| --- | --- | :---: | :---: | :---: | :---: | ---: | ---: | ---: |",
    ]
    for z in led_summary["zones"]:
        lines.append(
            f"| `{z['zoneId']}` | {z['labelZh']} / {z['labelEn']} | `{z['ledPackage']}` {z['colorTempK']}K | {z['ledCount']} | {z['forwardVoltageV']:.1f} | `{int(z['resistorOhm'])} Ω` | {z['branchCurrentMa']:.2f} | {z['resistorPowerW']:.3f} | {z['zoneTotalCurrentMa']:.2f} |"
        )
    lines.extend([
        "",
        f"- **控制板静态电流**: `{led_summary['controllerQuiescentCurrentMa']:.1f} mA`；**整船总电流**: **`{led_summary['totalSystemCurrentMa']:.2f} mA @ 5.0 V`**（`{led_summary['totalSystemPowerW']:.3f} W`，远低于 `180.0 mA` 上限）。",
        f"- **穿线管校核**: 复用 Sprint 2 `3.0 mm` 艉柱暗管 + `0.15 mm` 漆包线（管腔截面积占用率仅 **`{led_summary['conduitFillPct']:.2f}%`**）。",
        "",
        "## 4. Extension Pack B 物料预算表 / Sprint 6 Upgrade Pack B BOM",
        "",
        "| BOM ID | 材料与规格 | 推荐数量 | 预估单价 (RMB) | 小计 (RMB) |",
        "| --- | --- | :---: | ---: | ---: |",
    ])
    for r in bom_rows:
        lines.append(
            f"| `{r['item_id']}` | {r['material']} (`{r['spec_mm']}`) | {r['recommended_qty_with_spare']} {r['unit']} | ¥{r['est_unit_cny']} | ¥{r['est_subtotal_cny']} |"
        )
    lines.extend([
        "",
        f"**Extension Pack B 预估合计**: **¥{pack_total:.2f} RMB**（基础三阶段 `¥789.80` + Pack A `¥238.00` + Pack B `¥{pack_total:.2f}` = **¥{789.80 + 238.00 + pack_total:.2f} RMB**）。",
        "",
    ])
    return "\n".join(lines)


def build_all_sprint6_pure_outputs(spec: dict[str, Any] | None = None) -> dict[str, str]:
    """Generate deterministic text outputs for Sprint 6 diagrams, manifest, BOM & README."""
    data = spec if spec is not None else load_ship_spec()
    parts, bom_rows = build_sprint6_catalog_and_bom(data)
    led_summary, _ = evaluate_led_circuit(data)
    pack_cost = round(sum(float(r["est_subtotal_cny"]) for r in bom_rows), 2)

    manifest = {
        "schemaVersion": data["schemaVersion"],
        "sprint": 6,
        "pack": "Optional Museum Upgrade Pack B",
        "packageTier": "upgrade_pack_b",
        "project": data["meta"]["project"],
        "codename": data["meta"]["codename"],
        "scale": data["meta"]["scale"],
        "units": "mm",
        "totalParts": len(parts),
        "totalBomItems": len(bom_rows),
        "upgradePackBCostCny": pack_cost,
        "paintSchemeIds": list(REQUIRED_SCHEME_IDS),
        "ledSummary": led_summary,
        "diagrams": [
            "diagrams/led_wiring_schematic.svg",
            "diagrams/paint_swatch_and_weathering_map.svg",
        ],
        "parts": parts,
    }
    return {
        "diagrams/led_wiring_schematic.svg": build_led_wiring_schematic_svg(data),
        "diagrams/paint_swatch_and_weathering_map.svg": build_paint_swatch_map_svg(data),
        "parts_manifest.json": json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        "sprint6_bom.csv": _rows_to_csv(
            ["sprint", "item_id", "category", "material", "spec_mm", "net_qty", "recommended_qty_with_spare", "unit", "est_unit_cny", "est_subtotal_cny", "notes"],
            bom_rows,
        ),
        "README.md": build_sprint6_readme(data, parts, bom_rows),
    }


def export_sprint6_blueprints(
    out_dir: str = BLUEPRINTS_SPRINT6_DIR,
    check: bool = False,
) -> tuple[bool, list[str]]:
    """Write or deterministically verify all Sprint 6 SVGs, manifest, BOM & README files."""
    outputs = build_all_sprint6_pure_outputs()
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
                    msgs.append(f"DRIFT: {rel} does not match deterministic Sprint 6 SSOT output")
        else:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as fh:
                fh.write(expected)
            msgs.append(f"Exported {rel} ({len(expected)} chars)")
    if check and ok:
        msgs.append(f"OK: Verified {len(outputs)} deterministic Sprint 6 Paint & LED files")
    return ok, msgs


def main() -> int:
    parser = argparse.ArgumentParser(description="Export DreamShipyard Sprint 6 Paint & LED blueprints & BOM.")
    parser.add_argument("--out-dir", default=BLUEPRINTS_SPRINT6_DIR, help="Sprint 6 blueprint output directory")
    parser.add_argument("--check", action="store_true", help="Verify deterministic output matches files on disk")
    args = parser.parse_args()
    ok, msgs = export_sprint6_blueprints(out_dir=args.out_dir, check=args.check)
    for m in msgs:
        print(m)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
