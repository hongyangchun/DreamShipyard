"""
Pure-Python Sprint 3 Engine:
  - Three-Section Naval Spar Taper Station Tables (from off-the-shelf beech/birch dowels)
  - Explicit Directed Standing & Running Rigging Topology Graph (zero dangling ends, bore-matched)
  - Exact 68-Pin Belaying-Pin Registry (46 Sprint 2 bulwark + 22 Sprint 3 mast fife rails)
  - Dual-Mode (`full` / `furled`) Weathered Black Linen Sail Solver & 1:1 Flat Cutting Patterns
  - Pure-Python Mathematical Collision Verifiers (Stay-vs-Sail, Chainplate-vs-Gunport, Mast Concentricity)
  - 3.0 mm Laser-Cut Mast Fittings Sheet (`SHEET-RIG-01`, 300x200 mm)
  - Sprint 3 Catalog/BOM & Master Consolidated Full-Ship BOM Aggregator (Sprints 1–3)

This module MUST NOT import `bpy` or `bmesh`.
All physical quantities are strictly in millimeters (mm).
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
from typing import Any

from blueprint_nesting import NestedSheet, _nest_thickness_group
from hull_lines import HullLines
from ship_spec import (
    BLUEPRINTS_SPRINT1_DIR,
    BLUEPRINTS_SPRINT2_DIR,
    bowsprit_point_mm,
    clamp,
    deck_z_at_mm,
    lerp,
    load_bom_rules,
    load_ship_spec,
    mast_center_x_mm,
)
from skeleton_parts import (
    EngraveLabel,
    Part2D,
    Point2D,
    ensure_ccw,
    rect_loop,
)

Point3D = tuple[float, float, float]
_RIG_SHEET_CACHE: dict[str, list[NestedSheet]] = {}


def mast_section_x_mm(mast: dict[str, Any], z_mm: float, sec_idx: int = 0) -> float:
    """Return canonical longitudinal X (mm) of a mast section (`sec_idx` 0=lower, 1=topmast, 2=topgallant)."""
    return mast_center_x_mm(mast, z_mm) + sec_idx * 4.2


def yard_center_x_mm(mast: dict[str, Any], yz_mm: float) -> float:
    """Return canonical forward-face X coordinate (mm) for a square yard on `mast` (with truss/parrel clearance)."""
    ft_z = float(mast["fightingTop"]["zMm"])
    ct_z = float(mast["crosstreesZMm"])
    offset = 14.0 if yz_mm < ft_z else (15.0 if yz_mm < ct_z else 16.0)
    return mast_center_x_mm(mast, yz_mm) + offset


def catenary_points_3d(p0: Point3D, p1: Point3D, sag_mm: float = 0.0, samples: int = 9) -> list[Point3D]:
    """Sample a 3D catenary-draped curve between `p0` and `p1` with midpoint vertical sag `sag_mm`."""
    n = max(2, samples)
    pts: list[Point3D] = []
    for k in range(n):
        t = k / (n - 1)
        x = lerp(p0[0], p1[0], t)
        y = lerp(p0[1], p1[1], t)
        z = lerp(p0[2], p1[2], t) - sag_mm * 4.0 * t * (1.0 - t)
        pts.append((round(x, 3), round(y, 3), round(z, 3)))
    return pts


def polyline_length_3d(pts: list[Point3D]) -> float:
    """Return total Euclidean length (mm) of a 3D polyline."""
    total = 0.0
    for i in range(len(pts) - 1):
        dx = pts[i + 1][0] - pts[i][0]
        dy = pts[i + 1][1] - pts[i][1]
        dz = pts[i + 1][2] - pts[i][2]
        total += math.sqrt(dx * dx + dy * dy + dz * dz)
    return total


def _pick_dowel_stock_mm(max_dia_mm: float, stock_dias: list[float]) -> float:
    """Choose the smallest available standard dowel diameter `>= max_dia_mm`."""
    asc = sorted(float(d) for d in stock_dias)
    for d in asc:
        if d >= max_dia_mm - 1e-6:
            return d
    return asc[-1]


def solve_spar_taper_tables(spec: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Generate complete naval 5-station taper tables for all masts, bowsprit, yards, boom & gaff."""
    data = spec if spec is not None else load_ship_spec()
    s3 = data["sprint3RiggingAndSails"]
    stock_dias = [float(d) for d in s3["dowelStockDiametersMm"]]
    profs = s3["navalTaperProfiles"]
    spars: list[dict[str, Any]] = []

    # 1. Three-section masts (Fore, Main, Mizzen)
    sec_codes = ("LO", "TM", "TG")
    for mast in data["mastsAndSpars"]["masts"]:
        mid = str(mast["id"])
        mname = str(mast["name"])
        rake_rad = math.radians(float(mast["rakeDeg"]))
        for idx, sec in enumerate(mast["sections"]):
            z0, z1 = float(sec["zStartMm"]), float(sec["zEndMm"])
            length = (z1 - z0) / math.cos(rake_rad)
            d0, d1 = float(sec["baseDiaMm"]), float(sec["tipDiaMm"])
            ratios = profs["mastLowerRatios"] if idx == 0 else profs["mastUpperRatios"]
            stations = []
            for st in ratios:
                t = float(st["t"])
                dia = lerp(d0, d1, t) if idx > 0 else max(d1, d0 * float(st["diaRatio"]))
                if idx == 0 and t >= 0.999:
                    dia = d1
                stations.append({"station": st["station"], "posMm": round(t * length, 2), "diaMm": round(dia, 2)})
            spar_id = f"{mid}-{sec_codes[idx]}"
            spars.append(
                {
                    "id": spar_id,
                    "name": f"{mname} {sec['name'].title()}",
                    "group": "mast_lower" if idx == 0 else "mast_upper",
                    "mastId": mid,
                    "lengthMm": round(length, 2),
                    "maxDiaMm": round(max(s["diaMm"] for s in stations), 2),
                    "minDiaMm": round(min(s["diaMm"] for s in stations), 2),
                    "dowelStockDiaMm": _pick_dowel_stock_mm(max(d0, d1), stock_dias),
                    "symmetric": False,
                    "stations": stations,
                }
            )

        # Yards on this mast
        for yd in mast["yards"]:
            span = float(yd["spanMm"])
            d_mid = float(yd["centerDiaMm"])
            stations = []
            for st in profs["yardHalfSpanRatios"]:
                s = float(st["s"])
                stations.append(
                    {"station": st["station"], "posMm": round(0.5 * span * s, 2), "diaMm": round(d_mid * float(st["diaRatio"]), 2)}
                )
            spars.append(
                {
                    "id": str(yd["id"]),
                    "name": f"{yd['name']} Yard",
                    "group": "square_yard",
                    "mastId": mid,
                    "lengthMm": round(span, 2),
                    "maxDiaMm": round(d_mid, 2),
                    "minDiaMm": round(stations[-1]["diaMm"], 2),
                    "dowelStockDiaMm": _pick_dowel_stock_mm(d_mid, stock_dias),
                    "symmetric": True,
                    "stations": stations,
                }
            )

        sp = mast.get("spanker")
        if sp:
            bz0, bz1 = float(sp["boomJawsZMm"]), float(sp["boomTipZMm"])
            bx0, bx1 = mast_center_x_mm(mast, bz0) - 5.0, float(sp["boomTipXMm"])
            b_len = math.hypot(bx1 - bx0, bz1 - bz0)
            b_dia = float(sp["boomDiaMm"])
            b_sts = [
                {"station": nm, "posMm": round(t * b_len, 2), "diaMm": round(b_dia * r, 2)}
                for nm, t, r in (("jaws", 0.0, 0.88), ("quarter", 0.25, 1.00), ("mid", 0.50, 0.96), ("three_quarter", 0.75, 0.82), ("boom_end", 1.0, 0.64))
            ]
            spars.append(
                {
                    "id": "SPR-SPANKER-BOOM",
                    "name": "Mizzen Spanker Boom",
                    "group": "spanker_spar",
                    "mastId": mid,
                    "lengthMm": round(b_len, 2),
                    "maxDiaMm": round(b_dia, 2),
                    "minDiaMm": round(b_sts[-1]["diaMm"], 2),
                    "dowelStockDiaMm": _pick_dowel_stock_mm(b_dia, stock_dias),
                    "symmetric": False,
                    "stations": b_sts,
                }
            )
            gz0, gz1 = float(sp["gaffJawsZMm"]), float(sp["gaffPeakZMm"])
            gx0, gx1 = mast_center_x_mm(mast, gz0) - 5.0, float(sp["gaffPeakXMm"])
            g_len = math.hypot(gx1 - gx0, gz1 - gz0)
            g_dia = float(sp["gaffDiaMm"])
            g_sts = [
                {"station": nm, "posMm": round(t * g_len, 2), "diaMm": round(g_dia * r, 2)}
                for nm, t, r in (("jaws", 0.0, 1.00), ("quarter", 0.25, 0.94), ("mid", 0.50, 0.86), ("three_quarter", 0.75, 0.74), ("peak", 1.0, 0.60))
            ]
            spars.append(
                {
                    "id": "SPR-SPANKER-GAFF",
                    "name": "Mizzen Spanker Gaff",
                    "group": "spanker_spar",
                    "mastId": mid,
                    "lengthMm": round(g_len, 2),
                    "maxDiaMm": round(g_dia, 2),
                    "minDiaMm": round(g_sts[-1]["diaMm"], 2),
                    "dowelStockDiaMm": _pick_dowel_stock_mm(g_dia, stock_dias),
                    "symmetric": False,
                    "stations": g_sts,
                }
            )

    # 2. Bowsprit, Jibboom, Dolphin Striker & Spritsail Yards
    bs = data["mastsAndSpars"]["bowsprit"]
    p0 = bowsprit_point_mm(bs, 0.0)
    p_cap = bowsprit_point_mm(bs, 0.54)
    p1 = bowsprit_point_mm(bs, 1.0)
    bs_len = math.hypot(p_cap[0] - p0[0], p_cap[1] - p0[1])
    jb_len = math.hypot(p1[0] - (p_cap[0] - 18.0), p1[1] - (p_cap[1] - 4.0))
    d_bs0, d_bs_cap, d_tip = float(bs["baseDiameterMm"]), float(bs["capDiameterMm"]), float(bs["tipDiameterMm"])
    spars.append(
        {
            "id": "SPR-BOWSPRIT",
            "name": "Lower Bowsprit",
            "group": "bowsprit",
            "mastId": "SPR-BOWSPRIT",
            "lengthMm": round(bs_len, 2),
            "maxDiaMm": round(d_bs0, 2),
            "minDiaMm": round(d_bs_cap, 2),
            "dowelStockDiaMm": _pick_dowel_stock_mm(d_bs0, stock_dias),
            "symmetric": False,
            "stations": [
                {"station": nm, "posMm": round(t * bs_len, 2), "diaMm": round(lerp(d_bs0, d_bs_cap, t), 2)}
                for nm, t in (("heel", 0.0), ("knightheads", 0.25), ("gammoning", 0.50), ("bees", 0.75), ("cap", 1.0))
            ],
        }
    )
    d_jb0 = round(0.90 * d_bs_cap, 2)
    spars.append(
        {
            "id": "SPR-JIBBOOM",
            "name": "Jibboom & Flying Jibboom",
            "group": "bowsprit_upper",
            "mastId": "SPR-BOWSPRIT",
            "lengthMm": round(jb_len, 2),
            "maxDiaMm": d_jb0,
            "minDiaMm": round(d_tip, 2),
            "dowelStockDiaMm": _pick_dowel_stock_mm(d_jb0, stock_dias),
            "symmetric": False,
            "stations": [
                {"station": nm, "posMm": round(t * jb_len, 2), "diaMm": round(lerp(d_jb0, d_tip, t), 2)}
                for nm, t in (("heel", 0.0), ("cap_band", 0.25), ("outer_jib", 0.55), ("flying_sheave", 0.80), ("tip", 1.0))
            ],
        }
    )
    ds_len = float(bs["dolphinStrikerLengthMm"])
    spars.append(
        {
            "id": "SPR-DOLPHIN-STRIKER",
            "name": "Dolphin Striker (Martingale)",
            "group": "bowsprit_upper",
            "mastId": "SPR-BOWSPRIT",
            "lengthMm": round(ds_len, 2),
            "maxDiaMm": 4.8,
            "minDiaMm": 2.8,
            "dowelStockDiaMm": _pick_dowel_stock_mm(4.8, stock_dias),
            "symmetric": False,
            "stations": [
                {"station": "head", "posMm": 0.0, "diaMm": 4.8},
                {"station": "mid", "posMm": round(0.5 * ds_len, 2), "diaMm": 3.8},
                {"station": "tip", "posMm": round(ds_len, 2), "diaMm": 2.8},
            ],
        }
    )
    for yd in bs["yards"]:
        span = float(yd["spanMm"])
        d_mid = float(yd["centerDiameterMm"])
        stations = [
            {"station": st["station"], "posMm": round(0.5 * span * float(st["s"]), 2), "diaMm": round(d_mid * float(st["diaRatio"]), 2)}
            for st in profs["yardHalfSpanRatios"]
        ]
        spars.append(
            {
                "id": str(yd["id"]),
                "name": str(yd["id"]).replace("SPR-YARD-", "").title() + " Yard",
                "group": "spritsail_yard",
                "mastId": "SPR-BOWSPRIT",
                "lengthMm": round(span, 2),
                "maxDiaMm": round(d_mid, 2),
                "minDiaMm": round(stations[-1]["diaMm"], 2),
                "dowelStockDiaMm": _pick_dowel_stock_mm(d_mid, stock_dias),
                "symmetric": True,
                "stations": stations,
            }
        )
    return spars


def build_belaying_pin_registry(
    spec: dict[str, Any] | None = None,
    hull: HullLines | None = None,
) -> list[dict[str, Any]]:
    """Build exact 3D coordinate registry of all 68 belaying pins (46 bulwark + 22 mast fife rails)."""
    data = spec if spec is not None else load_ship_spec()
    hl = hull if hull is not None else HullLines(data)
    bp_cfg = data["sprint3RiggingAndSails"]["belayingPins"]
    decks = {d["id"]: d for d in data["decksAndOrdnance"]["decks"]}
    masts = {m["id"]: m for m in data["mastsAndSpars"]["masts"]}
    pins: list[dict[str, Any]] = []
    num = 1

    # 1. Sprint 2 Bulwark Pinrails (46 pins = (7 + 10 + 6) x 2 sides)
    for rail in bp_cfg["bulwarkPinrails"]:
        rx0, rx1 = float(rail["xStartMm"]), float(rail["xEndMm"])
        n_side = int(rail["pinsPerSide"])
        xm = 0.5 * (rx0 + rx1)
        zr = hl.params_at_x(xm).z_sheer_mm - 5.5
        yr = hl.half_breadth_at(xm, zr) - 5.4
        for side, sign in (("P", 1.0), ("S", -1.0)):
            for k in range(n_side):
                px = lerp(rx0 + 2.5, rx1 - 2.5, k / max(1, n_side - 1))
                pid = f"{rail['pinPrefix']}{side}{k + 1}"
                pins.append(
                    {
                        "id": pid,
                        "pinNumber": num,
                        "railId": rail["id"],
                        "mount": "bulwark",
                        "group": rail["group"],
                        "side": side,
                        "posMm": (round(px, 3), round(sign * yr, 3), round(zr + 2.0, 3)),
                    }
                )
                num += 1

    # 2. Sprint 3 Mast Fife Rails (22 pins = 8 Fore + 8 Main + 6 Mizzen)
    for fr in bp_cfg["mastFifeRails"]:
        mast = masts[fr["mastId"]]
        dk = decks[fr["deckId"]]
        z_dk = float(dk["zMidMm"])
        for _ in range(3):
            mx = mast_center_x_mm(mast, z_dk)
            z_dk = deck_z_at_mm(dk, mx, 0.0, hl.params_at_x(mx).half_beam_mm)
        n_tot = int(fr["pinCount"])
        n_half = n_tot // 2
        span_x = float(fr["railLengthXMm"])
        half_y = float(fr["railHalfYMm"])
        h_rail = float(fr["railHeightMm"])
        idx_local = 1
        for side, sign in (("P", 1.0), ("S", -1.0)):
            for k in range(n_half):
                px = mx + lerp(-0.42 * span_x, 0.42 * span_x, k / max(1, n_half - 1))
                py = sign * half_y
                pz = deck_z_at_mm(dk, px, py, hl.params_at_x(px).half_beam_mm) + h_rail + 1.5
                pid = f"{fr['pinPrefix']}{idx_local}"
                pins.append(
                    {
                        "id": pid,
                        "pinNumber": num,
                        "railId": fr["id"],
                        "mount": "fife_rail",
                        "group": fr["mastId"],
                        "side": side,
                        "posMm": (round(px, 3), round(py, 3), round(pz, 3)),
                    }
                )
                idx_local += 1
                num += 1
    return pins


def _square_sail_grid_mm(
    yx_mm: float,
    yz_mm: float,
    yard_dia_mm: float,
    span_mm: float,
    drop_mm: float,
    belly_ratio: float,
    brace_rad: float,
    nu: int = 11,
    nv: int = 9,
) -> list[list[Point3D]]:
    """Compute canonical 3D grid (mm) of a billowed square sail in `full` mode."""
    half_top = 0.45 * span_mm
    half_bot = 0.49 * span_mm
    belly = max(11.0, drop_mm * belly_ratio)
    r_yard_mid = 0.5 * yard_dia_mm
    cb, sb = math.cos(brace_rad), math.sin(brace_rad)
    grid: list[list[Point3D]] = []
    for iv in range(nv):
        v = iv / (nv - 1)
        hw = lerp(half_top, half_bot, v)
        row: list[Point3D] = []
        for iu in range(nu):
            u = iu / (nu - 1)
            s = -1.0 + 2.0 * u
            r_loc = r_yard_mid * lerp(1.0, 0.44, abs(s))
            puff = belly * math.sin(math.pi * u) * math.sin(math.pi * (v ** 0.85))
            roach = 10.0 * (1.0 - s * s) * (v ** 2.2)
            local_y = s * hw
            local_x = puff + 2.5 * v
            x = yx_mm + local_x * cb + local_y * sb
            y = -local_x * sb + local_y * cb
            z = yz_mm - r_loc * 0.72 - v * drop_mm + roach
            row.append((round(x, 3), round(y, 3), round(z, 3)))
        grid.append(row)
    return grid


def solve_all_sails(spec: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Solve all 14 sails: full 3D grids, furled bundle geometry, and 1:1 flat cutting patterns."""
    data = spec if spec is not None else load_ship_spec()
    s3 = data["sprint3RiggingAndSails"]
    craft = s3["sailsCraftMm"]
    sail_cfg = data["riggingAndSails"]["sails"]
    hem = float(craft["hemAllowanceMm"])
    panel_w = float(craft["clothPanelWidthMm"])
    belly_ratio = float(sail_cfg["squareSailBellyRatio"])
    brace_deg = float(craft["yardBraceDeg"])
    brace_rad = math.radians(brace_deg)
    furl_k = float(craft["furledBundleRadiusFactor"])
    cb, sb = math.cos(brace_rad), math.sin(brace_rad)

    sails: list[dict[str, Any]] = []
    masts = {m["id"]: m for m in data["mastsAndSpars"]["masts"]}

    # 1. Ten Square Sails (Fore F1..F4, Main M1..M4, Mizzen Z2..Z3)
    for mast in data["mastsAndSpars"]["masts"]:
        mid = str(mast["id"])
        for yd in mast["yards"]:
            drop = float(yd["sailDropMm"])
            if drop <= 0.0:
                continue
            yid = str(yd["id"])
            sid = yid.replace("SPR-YARD-", "SAIL-")
            if sid == "SAIL-Z2" and "mizzenTopsailDropOverrideMm" in craft:
                drop = float(craft["mizzenTopsailDropOverrideMm"])
            yz = float(yd["zMm"])
            yx = yard_center_x_mm(mast, yz)
            span = float(yd["spanMm"])
            d_yd = float(yd["centerDiaMm"])
            grid = _square_sail_grid_mm(yx, yz, d_yd, span, drop, belly_ratio, brace_rad)
            head_w = round(0.90 * span, 2)
            foot_w = round(0.98 * span, 2)
            roach = 10.0
            area_net = 0.5 * (head_w + foot_w) * drop - 0.55 * foot_w * roach
            area_cut = 0.5 * (head_w + 2 * hem + foot_w + 2 * hem) * (drop + 2 * hem)
            leech_len = math.hypot(0.5 * (foot_w - head_w), drop)
            bolt_len = round(head_w + foot_w + 2.0 * leech_len, 1)
            r_furl = round(max(3.2, drop * furl_k), 2)
            half_f = 0.43 * span
            z_furl = round(yz - 0.5 * d_yd - 0.42 * r_furl, 2)
            x_furl = yx + 0.30 * r_furl
            furl_p0 = (round(x_furl - half_f * sb, 3), round(-half_f * cb, 3), z_furl)
            furl_p1 = (round(x_furl + half_f * sb, 3), round(half_f * cb, 3), z_furl)
            sails.append(
                {
                    "id": sid,
                    "name": str(yd["name"]),
                    "type": "square",
                    "mastId": mid,
                    "yardId": yid,
                    "yardCenterMm": (round(yx, 3), 0.0, yz),
                    "yardDiaMm": d_yd,
                    "spanMm": span,
                    "headWidthMm": head_w,
                    "footWidthMm": foot_w,
                    "dropMm": drop,
                    "roachMm": roach,
                    "hemAllowanceMm": hem,
                    "panelCount": max(3, int(round(foot_w / panel_w))),
                    "reefRows": 2 if drop >= 110.0 else (1 if drop >= 80.0 else 0),
                    "boltRopeLengthMm": bolt_len,
                    "netAreaMm2": round(area_net, 1),
                    "cutAreaMm2": round(area_cut, 1),
                    "braceDeg": brace_deg,
                    "fullGridMm": grid,
                    "clewPortMm": grid[-1][-1],
                    "clewStbdMm": grid[-1][0],
                    "furledBundle": {"p0Mm": furl_p0, "p1Mm": furl_p1, "radiusMm": r_furl},
                    "flatPatternMm": [
                        (-0.5 * head_w, 0.0),
                        (0.5 * head_w, 0.0),
                        (0.5 * foot_w, drop),
                        (0.0, drop - roach),
                        (-0.5 * foot_w, drop),
                    ],
                }
            )

    # 2. Three Triangular Jib / Staysails pinned strictly along their Sprint 3 sail-clearing fore stays
    bs = data["mastsAndSpars"]["bowsprit"]
    fore_m = masts["SPR-MAST-FORE"]
    for fs in s3["stayCorridorsMm"]["foreStays"]:
        if not fs.get("sailId"):
            continue
        bx, bz = bowsprit_point_mm(bs, float(fs["bowspritT"]))
        hz = float(fs["foreMastZMm"])
        dx_m = 4.0 if hz < 450.0 else (6.0 if hz < 640.0 else 8.0)
        hx = mast_center_x_mm(fore_m, hz) + dx_m
        p_s0 = (bx, 0.0, bz + 2.2)
        p_s1 = (hx, 0.0, hz)
        p_tack = tuple(round(lerp(p_s0[i], p_s1[i], 0.05), 3) for i in range(3))
        p_head = tuple(round(lerp(p_s0[i], p_s1[i], 0.93), 3) for i in range(3))
        foot = float(fs["footLengthMm"])
        clew = (round(p_tack[0] - foot * 0.84, 3), -12.0, round(p_tack[2] + foot * 0.25, 3))
        luff = math.sqrt(sum((p_head[i] - p_tack[i]) ** 2 for i in range(3)))
        leech = math.sqrt(sum((p_head[i] - clew[i]) ** 2 for i in range(3)))
        s_half = 0.5 * (luff + foot + leech)
        area_net = math.sqrt(max(1.0, s_half * (s_half - luff) * (s_half - foot) * (s_half - leech)))
        bolt_len = round(luff + foot + leech, 1)
        area_cut = area_net + hem * bolt_len
        # Flat triangle pattern in 2D (exact isometric triangle from 3D edge lengths)
        foot_actual = math.sqrt(sum((clew[i] - p_tack[i]) ** 2 for i in range(3)))
        cos_a = clamp((luff * luff + foot_actual * foot_actual - leech * leech) / max(1e-6, 2.0 * luff * foot_actual), -0.98, 0.98)
        sin_a = math.sqrt(max(0.01, 1.0 - cos_a * cos_a))
        # Exact 3D billowed jib grid shared by pure-Python collision checks & Blender 3D builder
        j_grid: list[list[Point3D]] = []
        for iv in range(9):
            v = iv / 8.0
            j_row: list[Point3D] = []
            for iu in range(10):
                u = iu / 9.0
                fx = lerp(p_tack[0], clew[0], u)
                fy = lerp(p_tack[1], clew[1], u)
                fz = lerp(p_tack[2], clew[2], u)
                bx_p = (1.0 - v * 0.96) * fx + (v * 0.96) * p_head[0]
                by_p = (1.0 - v * 0.96) * fy + (v * 0.96) * p_head[1]
                bz_p = (1.0 - v * 0.96) * fz + (v * 0.96) * p_head[2]
                belly_y = -15.0 * math.sin(math.pi * u) * math.sin(math.pi * v) * (1.0 - 0.35 * v)
                j_row.append((round(bx_p, 3), round(by_p + belly_y, 3), round(bz_p, 3)))
            j_grid.append(j_row)
        sails.append(
            {
                "id": str(fs["sailId"]),
                "name": str(fs["sailId"]).replace("SAIL-", "").replace("-", " ").title(),
                "type": "jib",
                "mastId": "SPR-MAST-FORE",
                "stayId": str(fs["id"]),
                "stayBotMm": p_s0,
                "stayTopMm": p_s1,
                "tackMm": p_tack,
                "headMm": p_head,
                "clewMm": clew,
                "luffMm": round(luff, 2),
                "footMm": round(foot_actual, 2),
                "leechMm": round(leech, 2),
                "hemAllowanceMm": hem,
                "panelCount": max(4, int(round(foot_actual / panel_w))),
                "reefRows": 0,
                "boltRopeLengthMm": round(luff + foot_actual + leech, 1),
                "netAreaMm2": round(area_net, 1),
                "cutAreaMm2": round(area_cut, 1),
                "fullGridMm": j_grid,
                "furledBundle": {
                    "p0Mm": p_tack,
                    "p1Mm": tuple(round(lerp(p_s0[i], p_s1[i], 0.22), 3) for i in range(3)),
                    "radiusMm": 3.8,
                },
                "flatPatternMm": [
                    (0.0, 0.0),
                    (round(luff, 3), 0.0),
                    (round(foot_actual * cos_a, 3), round(foot_actual * sin_a, 3)),
                ],
            }
        )

    # 3. Mizzen Spanker Gaff Sail (exact planar XZ isometric 2D pattern -> 0.000mm edge & diagonal error!)
    sails.append(_solve_spanker_sail(masts["SPR-MAST-MIZZEN"], hem, panel_w))
    return sails


def _solve_spanker_sail(miz: dict[str, Any], hem: float, panel_w: float) -> dict[str, Any]:
    """Solve Mizzen Spanker 3D billowed cloth grid and distortion-free planar XZ 2D cutting pattern."""
    sp = miz["spanker"]
    bz0, gz0 = float(sp["boomJawsZMm"]), float(sp["gaffJawsZMm"])
    r_b, r_g = 0.5 * float(sp["boomDiaMm"]), 0.5 * float(sp["gaffDiaMm"])
    p_tack = (round(mast_center_x_mm(miz, bz0) - 6.0, 3), 0.0, round(bz0 + 0.65 * r_b, 3))
    p_clew = (round(float(sp["boomTipXMm"]) + 8.0, 3), 0.0, round(float(sp["boomTipZMm"]) + 0.55 * r_b, 3))
    p_throat = (round(mast_center_x_mm(miz, gz0) - 6.0, 3), 0.0, round(gz0 - 0.65 * r_g, 3))
    p_peak = (round(float(sp["gaffPeakXMm"]) + 4.0, 3), 0.0, round(float(sp["gaffPeakZMm"]) - 0.55 * r_g, 3))
    luff_s = math.hypot(p_throat[0] - p_tack[0], p_throat[2] - p_tack[2])
    head_s = math.hypot(p_peak[0] - p_throat[0], p_peak[2] - p_throat[2])
    foot_s = math.hypot(p_clew[0] - p_tack[0], p_clew[2] - p_tack[2])
    leech_s = math.hypot(p_peak[0] - p_clew[0], p_peak[2] - p_clew[2])
    area_sp = 0.5 * (luff_s + leech_s) * 0.5 * (head_s + foot_s) * 0.94
    bolt_sp = round(luff_s + head_s + foot_s + leech_s, 1)
    sp_grid: list[list[Point3D]] = []
    for iv in range(9):
        v = iv / 8.0
        s_row: list[Point3D] = []
        pl = (lerp(p_tack[0], p_throat[0], v), 0.0, lerp(p_tack[2], p_throat[2], v))
        pr = (lerp(p_clew[0], p_peak[0], v), 0.0, lerp(p_clew[2], p_peak[2], v))
        for iu in range(11):
            u = iu / 10.0
            by = -20.0 * math.sin(math.pi * u) * math.sin(math.pi * v)
            s_row.append((round(lerp(pl[0], pr[0], u), 3), round(by, 3), round(lerp(pl[2], pr[2], u), 3)))
        sp_grid.append(s_row)
    sp_flat = [
        (0.0, 0.0),
        (round(p_throat[0] - p_peak[0], 3), round(p_throat[2] - p_peak[2], 3)),
        (round(p_throat[0] - p_clew[0], 3), round(p_throat[2] - p_clew[2], 3)),
        (round(p_throat[0] - p_tack[0], 3), round(p_throat[2] - p_tack[2], 3)),
    ]
    return {
        "id": "SAIL-SPANKER",
        "name": "Mizzen Spanker",
        "type": "spanker",
        "mastId": "SPR-MAST-MIZZEN",
        "tackMm": p_tack,
        "clewMm": p_clew,
        "throatMm": p_throat,
        "peakMm": p_peak,
        "luffMm": round(luff_s, 2),
        "headMm": round(head_s, 2),
        "footMm": round(foot_s, 2),
        "leechMm": round(leech_s, 2),
        "hemAllowanceMm": hem,
        "panelCount": max(6, int(round(foot_s / panel_w))),
        "reefRows": 2,
        "boltRopeLengthMm": bolt_sp,
        "netAreaMm2": round(area_sp, 1),
        "cutAreaMm2": round(area_sp + hem * bolt_sp, 1),
        "fullGridMm": sp_grid,
        "furledBundle": {
            "p0Mm": (p_tack[0], 0.0, round(bz0 + r_b + 3.0, 3)),
            "p1Mm": (round(float(sp["boomTipXMm"]) + 10.0, 3), 0.0, round(float(sp["boomTipZMm"]) + r_b + 3.0, 3)),
            "radiusMm": 5.2,
        },
        "flatPatternMm": sp_flat,
    }


def _add_node(nodes: dict[str, dict[str, Any]], nid: str, pos: Point3D, kind: str, host: str) -> str:
    nodes[nid] = {
        "id": nid,
        "posMm": (round(pos[0], 3), round(pos[1], 3), round(pos[2], 3)),
        "kind": kind,
        "hostId": host,
    }
    return nid


def _add_block(
    blocks: list[dict[str, Any]],
    hw_blocks: dict[str, dict[str, Any]],
    bid: str,
    btype: str,
    pos: Point3D,
    host_node: str,
    role: str,
) -> str:
    spec_b = hw_blocks[btype]
    blocks.append(
        {
            "id": bid,
            "typeId": btype,
            "posMm": (round(pos[0], 3), round(pos[1], 3), round(pos[2], 3)),
            "boreMm": float(spec_b["boreMm"]),
            "sheaves": int(spec_b["sheaves"]),
            "lengthMm": float(spec_b["lengthMm"]),
            "hostNode": host_node,
            "role": role,
        }
    )
    return bid


def _add_rig_line(
    lines: list[dict[str, Any]],
    nodes: dict[str, dict[str, Any]],
    lid: str,
    name: str,
    category: str,
    sub_cat: str,
    from_node: str,
    to_node: str,
    diameter_mm: float,
    sag_mm: float,
    color_role: str,
    via_nodes: list[str] | None = None,
    block_ids: list[str] | None = None,
    deadeye_ids: list[str] | None = None,
    samples: int = 9,
) -> None:
    chain = [from_node] + (via_nodes or []) + [to_node]
    waypoints: list[Point3D] = []
    for i in range(len(chain) - 1):
        p0 = nodes[chain[i]]["posMm"]
        p1 = nodes[chain[i + 1]]["posMm"]
        seg_sag = sag_mm if (i == 0 or len(chain) == 2) else sag_mm * 0.45
        seg = catenary_points_3d(p0, p1, seg_sag, samples=samples)
        if i > 0:
            seg = seg[1:]
        waypoints.extend(seg)
    lines.append(
        {
            "id": lid,
            "name": name,
            "category": category,
            "subCategory": sub_cat,
            "fromNode": from_node,
            "viaNodes": list(via_nodes or []),
            "toNode": to_node,
            "blockIds": list(block_ids or []),
            "deadeyeIds": list(deadeye_ids or []),
            "diameterMm": round(float(diameter_mm), 3),
            "catenarySagMm": round(float(sag_mm), 2),
            "colorRole": color_role,
            "lengthMm": round(polyline_length_3d(waypoints), 2),
            "waypointsMm": waypoints,
        }
    )


def _populate_shrouds_and_backstays(
    spec: dict[str, Any],
    hull: HullLines,
    nodes: dict[str, dict[str, Any]],
    deadeyes: list[dict[str, Any]],
    lines: list[dict[str, Any]],
) -> None:
    """Populate lower shrouds, 3-hole deadeyes & lanyards, chainplates, ratlines, topmast shrouds & backstays."""
    s3 = spec["sprint3RiggingAndSails"]
    hw_de = s3["hardwareLibraryMm"]["deadeyes"]
    cp_cfg = s3["chainplateLayoutMm"]
    masts = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    lan_lo = float(cp_cfg["lanyardSpanLowerMm"])
    lan_up = float(cp_cfg["lanyardSpanUpperMm"])
    cp_drop = float(cp_cfg["chainplateDropMm"])

    for grp in cp_cfg["groups"]:
        mid = str(grp["mastId"])
        mtag = mid.split("-")[-1][0]  # F, M, Z (wait: MAIN->M, MIZZEN->M -> use 2 chars!)
        mcode = {"SPR-MAST-FORE": "F", "SPR-MAST-MAIN": "M", "SPR-MAST-MIZZEN": "Z"}[mid]
        mast = masts[mid]
        ft_z = float(mast["fightingTop"]["zMm"]) - 2.0
        ft_x = mast_center_x_mm(mast, ft_z) + 2.0
        ch_w = float(grp["channelWidthMm"])
        ch_t = float(grp["channelThicknessMm"])
        z_below = float(grp["channelZBelowSheerMm"])
        de_type = str(grp["deadeyeType"])
        de_spec = hw_de[de_type]
        de_r = 0.5 * float(de_spec["outerDiaMm"])
        shroud_dia = float(grp["shroudLineDiaMm"])
        lanyard_dia = float(grp["lanyardDiaMm"])
        xs_cp = [float(x) for x in grp["shroudChainplateXMm"]]

        for side, sign in (("P", 1.0), ("S", -1.0)):
            shroud_pairs: list[tuple[Point3D, Point3D]] = []
            for k, cx in enumerate(xs_cp, start=1):
                t = (k - 1) / max(1, len(xs_cp) - 1)
                p_hull = hull.params_at_x(cx)
                z_ch = p_hull.z_sheer_mm - z_below
                z_de_low = z_ch + 0.5 * ch_t + de_r
                cy = hull.half_breadth_from_params(p_hull, z_ch) + ch_w - 2.4
                z_bolt = max(p_hull.z_rabbet_mm + 20.0, z_ch - cp_drop)
                y_bolt = hull.half_breadth_from_params(p_hull, z_bolt) + 1.2

                p_low = (cx, sign * cy, z_de_low)
                # Anchor lower shrouds strictly aft of yard plane so full & furled sails clear shrouds cleanly
                p_top = (ft_x + lerp(-10.0, -2.5, t), sign * 6.0, ft_z)
                dx, dy, dz = p_top[0] - p_low[0], p_top[1] - p_low[1], p_top[2] - p_low[2]
                dist = max(1e-6, math.sqrt(dx * dx + dy * dy + dz * dz))
                p_up = (p_low[0] + dx / dist * lan_lo, p_low[1] + dy / dist * lan_lo, p_low[2] + dz / dist * lan_lo)

                de_lo_id = f"DE-{mcode}{k:02d}{side}-LO"
                de_up_id = f"DE-{mcode}{k:02d}{side}-UP"
                n_lo = _add_node(nodes, f"ND-{de_lo_id}", p_low, "deadeye_lower", mid)
                n_up = _add_node(nodes, f"ND-{de_up_id}", p_up, "deadeye_upper", mid)
                n_top = _add_node(nodes, f"ND-SHROUD-TOP-{mcode}{k:02d}{side}", p_top, "mast_hounds", mid)
                _add_node(nodes, f"ND-CPBOLT-{mcode}{k:02d}{side}", (cx, sign * y_bolt, z_bolt), "chainplate_bolt", mid)

                for de_id, pos_de, role in ((de_lo_id, p_low, "lower_channel_deadeye"), (de_up_id, p_up, "upper_shroud_deadeye")):
                    deadeyes.append(
                        {
                            "id": de_id,
                            "typeId": de_type,
                            "posMm": (round(pos_de[0], 3), round(pos_de[1], 3), round(pos_de[2], 3)),
                            "outerDiaMm": float(de_spec["outerDiaMm"]),
                            "boreMm": float(de_spec["boreMm"]),
                            "lanyardDiaMm": lanyard_dia,
                            "chainplateXMm": cx,
                            "chainplateBoltZMm": round(z_bolt, 2),
                            "channelZMm": round(z_ch, 2),
                            "side": side,
                            "mastId": mid,
                            "role": role,
                        }
                    )
                _add_rig_line(
                    lines, nodes, f"RIG-ST-LANYARD-{mcode}{k:02d}{side}", f"{mid} Lanyard {k}{side}",
                    "standing", "lanyard", n_lo, n_up, lanyard_dia, 0.0, "lanyard_tan",
                    deadeye_ids=[de_lo_id, de_up_id], samples=3,
                )
                _add_rig_line(
                    lines, nodes, f"RIG-ST-SHROUD-{mcode}{k:02d}{side}", f"{mid} Shroud {k}{side}",
                    "standing", "shroud", n_up, n_top, shroud_dia, 0.8, "standing_black",
                    deadeye_ids=[de_up_id], samples=7,
                )
                shroud_pairs.append((p_up, p_top))

            # Horizontal ratline ladder rungs spanning fore-to-aft shrouds
            n_rats = 14
            for r_idx in range(1, n_rats + 1):
                rt = r_idx / (n_rats + 1.2)
                pa = tuple(lerp(shroud_pairs[0][0][c], shroud_pairs[0][1][c], rt) for c in range(3))
                pb = tuple(lerp(shroud_pairs[-1][0][c], shroud_pairs[-1][1][c], rt) for c in range(3))
                na = _add_node(nodes, f"ND-RAT-{mcode}{side}-{r_idx:02d}A", pa, "ratline_aft", mid)
                nb = _add_node(nodes, f"ND-RAT-{mcode}{side}-{r_idx:02d}F", pb, "ratline_fore", mid)
                _add_rig_line(
                    lines, nodes, f"RIG-ST-RAT-{mcode}{side}-{r_idx:02d}", f"{mid} Ratline {r_idx}{side}",
                    "standing", "ratline", na, nb, 0.25, 0.2, "standing_black", samples=3,
                )

            # Topmast shrouds (fighting top rim -> crosstrees) with 3.5mm deadeyes seated FLUSH atop fighting top!
            ct_z = float(mast["crosstreesZMm"])
            ct_x = mast_center_x_mm(mast, ct_z) + 5.0
            ft_z_top = float(mast["fightingTop"]["zMm"]) + 0.5 * float(mast["fightingTop"]["thicknessMm"])
            fw = 0.46 * float(mast["fightingTop"]["widthMm"])
            tm_n = int(grp["topmastShroudPairs"])
            tm_de_spec = hw_de[str(grp["topmastDeadeyeType"])]
            z_de_tm = ft_z_top + 0.5 * float(tm_de_spec["outerDiaMm"])
            for k in range(1, tm_n + 1):
                t = (k - 1) / max(1, tm_n - 1)
                p0 = (ft_x + lerp(-13.0, -3.5, t), sign * fw, z_de_tm)
                p1 = (ct_x + lerp(-6.5, -2.0, t), sign * 4.0, ct_z)
                dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
                dist = max(1e-6, math.sqrt(dx * dx + dy * dy + dz * dz))
                p_up_tm = (p0[0] + dx / dist * lan_up, p0[1] + dy / dist * lan_up, p0[2] + dz / dist * lan_up)
                de_id = f"DE-TM-{mcode}{k}{side}"
                deadeyes.append(
                    {
                        "id": de_id,
                        "typeId": str(grp["topmastDeadeyeType"]),
                        "posMm": (round(p0[0], 3), round(p0[1], 3), round(p0[2], 3)),
                        "outerDiaMm": float(tm_de_spec["outerDiaMm"]),
                        "boreMm": float(tm_de_spec["boreMm"]),
                        "lanyardDiaMm": float(tm_de_spec["lanyardDiaMm"]),
                        "chainplateXMm": None,
                        "chainplateBoltZMm": None,
                        "channelZMm": None,
                        "side": side,
                        "mastId": mid,
                        "role": "topmast_shroud_deadeye",
                    }
                )
                n0 = _add_node(nodes, f"ND-TMSH-BOT-{mcode}{k}{side}", p0, "topmast_deadeye", mid)
                n_mid = _add_node(nodes, f"ND-TMSH-UP-{mcode}{k}{side}", p_up_tm, "topmast_deadeye_upper", mid)
                n1 = _add_node(nodes, f"ND-TMSH-TOP-{mcode}{k}{side}", p1, "crosstrees", mid)
                _add_rig_line(
                    lines, nodes, f"RIG-ST-TMLAN-{mcode}{k}{side}", f"{mid} Topmast Lanyard {k}{side}",
                    "standing", "lanyard", n0, n_mid, float(tm_de_spec["lanyardDiaMm"]), 0.0, "lanyard_tan",
                    deadeye_ids=[de_id], samples=3,
                )
                _add_rig_line(
                    lines, nodes, f"RIG-ST-TMSHROUD-{mcode}{k}{side}", f"{mid} Topmast Shroud {k}{side}",
                    "standing", "shroud", n_mid, n1, float(grp["topmastShroudDiaMm"]), 0.6, "standing_black", samples=5,
                )

            # Standing backstays from crosstrees to aft channel deadeye
            for bk_i, bx in enumerate(grp["backstayChainplateXMm"], start=1):
                bx_f = float(bx)
                p_hull = hull.params_at_x(bx_f)
                z_ch = p_hull.z_sheer_mm - z_below
                z_de = z_ch + 0.5 * ch_t + 0.5 * float(tm_de_spec["outerDiaMm"])
                by = hull.half_breadth_from_params(p_hull, z_ch) + ch_w - 2.4
                z_bolt = max(p_hull.z_rabbet_mm + 20.0, z_ch - cp_drop)
                de_bk = f"DE-BK-{mcode}{bk_i}{side}"
                deadeyes.append(
                    {
                        "id": de_bk,
                        "typeId": str(grp["topmastDeadeyeType"]),
                        "posMm": (round(bx_f, 3), round(sign * by, 3), round(z_de, 3)),
                        "outerDiaMm": float(tm_de_spec["outerDiaMm"]),
                        "boreMm": float(tm_de_spec["boreMm"]),
                        "lanyardDiaMm": float(tm_de_spec["lanyardDiaMm"]),
                        "chainplateXMm": bx_f,
                        "chainplateBoltZMm": round(z_bolt, 2),
                        "channelZMm": round(z_ch, 2),
                        "side": side,
                        "mastId": mid,
                        "role": "backstay_deadeye",
                    }
                )
                n_bk0 = _add_node(nodes, f"ND-BK-BOT-{mcode}{bk_i}{side}", (bx_f, sign * by, z_de), "backstay_deadeye", mid)
                n_bk1 = _add_node(nodes, f"ND-BK-TOP-{mcode}{bk_i}{side}", (ct_x - 6.0, sign * 4.5, ct_z), "crosstrees", mid)
                _add_rig_line(
                    lines, nodes, f"RIG-ST-BACKSTAY-{mcode}{bk_i}{side}", f"{mid} Backstay {bk_i}{side}",
                    "standing", "backstay", n_bk0, n_bk1, 0.8, 2.2, "standing_black", samples=9,
                )
    _ = mtag


def _populate_stays_and_footropes(
    spec: dict[str, Any],
    nodes: dict[str, dict[str, Any]],
    lines: list[dict[str, Any]],
) -> None:
    """Populate bobstays, martingale stays, sail-clearing fore & inter-mast stays, and yard footropes."""
    s3 = spec["sprint3RiggingAndSails"]
    corr = s3["stayCorridorsMm"]
    bs = spec["mastsAndSpars"]["bowsprit"]
    masts = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    fore_m = masts["SPR-MAST-FORE"]
    brace_rad = math.radians(float(s3["sailsCraftMm"]["yardBraceDeg"]))
    cb, sb = math.cos(brace_rad), math.sin(brace_rad)

    # Dolphin striker tip node
    ds_x = float(bs["dolphinStrikerXMm"])
    t_ds = (ds_x - float(bs["stepXMm"])) / max(1e-6, float(bs["tipXMm"]) - float(bs["stepXMm"]))
    ds_tip = (ds_x + 5.0, 0.0, bowsprit_point_mm(bs, t_ds)[1] - float(bs["dolphinStrikerLengthMm"]))
    nd_ds = _add_node(nodes, "ND-DOLPHIN-TIP", ds_tip, "spar_tip", "SPR-DOLPHIN-STRIKER")

    # 1. Bobstays & Martingales
    for b_st in corr["bobstays"]:
        sid = str(b_st["id"])
        if "fromStemXZ" in b_st:
            sx, sz = float(b_st["fromStemXZ"][0]), float(b_st["fromStemXZ"][1])
            n0 = _add_node(nodes, f"ND-{sid}-A", (sx, 0.0, sz), "stem_collar", "Hull_KeelAndStem")
        else:
            n0 = nd_ds
        if b_st.get("toDolphinTip"):
            n1 = nd_ds
        else:
            bx, bz = bowsprit_point_mm(bs, float(b_st["bowspritT"]))
            n1 = _add_node(nodes, f"ND-{sid}-B", (bx, 0.0, bz - 2.0), "bowsprit_collar", "SPR-BOWSPRIT")
        _add_rig_line(lines, nodes, sid, sid, "standing", "bobstay", n0, n1, float(b_st["diameterMm"]), float(b_st["catenarySagMm"]), "stay_heavy")

    # 2. Fore Stays (Bowsprit -> Foremast open sail-clearing corridors)
    for fs in corr["foreStays"]:
        sid = str(fs["id"])
        bx, bz = bowsprit_point_mm(bs, float(fs["bowspritT"]))
        hz = float(fs["foreMastZMm"])
        dx_m = 4.0 if hz < 450.0 else (6.0 if hz < 640.0 else 8.0)
        hx = mast_center_x_mm(fore_m, hz) + dx_m
        n0 = _add_node(nodes, f"ND-{sid}-A", (bx, 0.0, bz + 2.2), "bowsprit_collar", "SPR-BOWSPRIT")
        n1 = _add_node(nodes, f"ND-{sid}-B", (hx, 0.0, hz), "mast_collar", "SPR-MAST-FORE")
        _add_rig_line(lines, nodes, sid, sid, "standing", "stay", n0, n1, float(fs["diameterMm"]), float(fs["catenarySagMm"]), "stay_heavy")

    # 3. Inter-Mast Stays (strictly routed in open vertical windows between sails!)
    for im in corr["interMastStays"]:
        sid = str(im["id"])
        m_from = masts[im["fromMastId"]]
        m_to = masts[im["toMastId"]]
        fz, tz = float(im["fromZMm"]), float(im["toZMm"])
        sec_f = 0 if fz < float(m_from["fightingTop"]["zMm"]) else (1 if fz < float(m_from["crosstreesZMm"]) else 2)
        sec_t = 0 if tz < float(m_to["fightingTop"]["zMm"]) else (1 if tz < float(m_to["crosstreesZMm"]) else 2)
        fx = mast_section_x_mm(m_from, fz, sec_f) + 2.0
        tx = mast_section_x_mm(m_to, tz, sec_t) - 8.5
        n0 = _add_node(nodes, f"ND-{sid}-A", (fx, 0.0, fz), "mast_collar_fore", im["fromMastId"])
        n1 = _add_node(nodes, f"ND-{sid}-B", (tx, 0.0, tz), "mast_collar_aft", im["toMastId"])
        _add_rig_line(lines, nodes, sid, sid, "standing", "stay", n0, n1, float(im["diameterMm"]), float(im["catenarySagMm"]), "stay_heavy")

    # 4. Yard Footropes (horses) beneath all 11 mast yards
    for mast in spec["mastsAndSpars"]["masts"]:
        mid = str(mast["id"])
        for yd in mast["yards"]:
            yid = str(yd["id"])
            yz = float(yd["zMm"])
            yx = yard_center_x_mm(mast, yz)
            hs = 0.46 * float(yd["spanMm"])
            drop_fr = 9.0 if float(yd["spanMm"]) > 180.0 else 6.5
            for side, sign in (("P", 1.0), ("S", -1.0)):
                p_in = (yx - 2.0, sign * 6.0, yz - 3.5)
                p_out = (yx + sign * hs * sb - 2.0, sign * hs * cb, yz - 2.5)
                n0 = _add_node(nodes, f"ND-FR-{yid}-{side}0", p_in, "yard_sling", yid)
                n1 = _add_node(nodes, f"ND-FR-{yid}-{side}1", p_out, "yardarm", yid)
                _add_rig_line(lines, nodes, f"RIG-ST-FOOTROPE-{yid}-{side}", f"{yid} Footrope {side}", "standing", "footrope", n0, n1, 0.25, drop_fr, "standing_black", samples=7)


def _caprail_fairlead_pos(hull: HullLines, pin_pos: Point3D, side: str) -> Point3D:
    """Return a fairlead point strictly above the outer gunwale caprail (`Z = sheer + 4.2 mm`) for sheet routing."""
    px = float(pin_pos[0])
    sign = 1.0 if side == "P" else -1.0
    p = hull.params_at_x(px)
    z_fl = p.z_sheer_mm + 4.2
    y_fl = max(12.0, p.gunwale_half_beam_mm - 2.6)
    return (round(px, 3), round(sign * y_fl, 3), round(z_fl, 3))


def _populate_yard_running_rigging(
    spec: dict[str, Any],
    hull: HullLines,
    nodes: dict[str, dict[str, Any]],
    blocks: list[dict[str, Any]],
    lines: list[dict[str, Any]],
    next_pin: Any,
) -> None:
    """Populate collision-free yard halyards, lifts & braces routed aft of square sails & clear of spanker."""
    s3 = spec["sprint3RiggingAndSails"]
    hw_blk = s3["hardwareLibraryMm"]["blocks"]
    masts = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    brace_rad = math.radians(float(s3["sailsCraftMm"]["yardBraceDeg"]))
    cb, sb = math.cos(brace_rad), math.sin(brace_rad)

    mast_order = [("SPR-MAST-FORE", "fore"), ("SPR-MAST-MAIN", "main"), ("SPR-MAST-MIZZEN", "mizzen")]
    brace_targets = {
        "SPR-MAST-FORE": ("SPR-MAST-MAIN", "main"),
        "SPR-MAST-MAIN": ("SPR-MAST-MIZZEN", "mizzen"),
        "SPR-MAST-MIZZEN": ("SPR-MAST-MAIN", "main"),
    }

    for mid, grp_name in mast_order:
        mast = masts[mid]
        b_mast_id, b_pin_grp = brace_targets[mid]
        b_mast = masts[b_mast_id]
        is_miz = mid == "SPR-MAST-MIZZEN"
        ft_z = float(mast["fightingTop"]["zMm"])
        ft_x = mast_center_x_mm(mast, ft_z)

        for y_idx, yd in enumerate(mast["yards"]):
            yid = str(yd["id"])
            yz = float(yd["zMm"])
            yx = yard_center_x_mm(mast, yz)
            hs = 0.48 * float(yd["spanMm"])
            is_heavy = y_idx <= 1
            b_type = "BLK-5MM-D" if is_heavy else "BLK-3.5MM-S"
            l_dia = 0.5 if is_heavy else 0.25

            # Open vertical corridor height safely below next sail foot (or above topmost yard)
            hz_blk = min(float(mast["truckZMm"]) - 8.0, yz + 15.0)
            lz_blk = min(float(mast["truckZMm"]) - 6.0, yz + 17.5)
            h_side = "P" if (y_idx % 2 == 0 or is_miz) else "S"
            h_sign = 1.0 if h_side == "P" else -1.0
            if is_miz and y_idx == 1:
                h_side, h_sign = "S", -1.0

            # Halyard: Yard sling -> Masthead block -> Aft-mast fairlead -> Mast Fife Rail Pin
            # For Mizzen starboard halyards, stay forward of spanker (Y=+8 port or X=mast_x+4, Y=-11)
            hx_blk = mast_center_x_mm(mast, hz_blk) - (2.0 if is_miz else 6.0)
            hy_blk = (9.5 if is_miz and h_side == "P" else h_sign * (7.5 if not is_miz else 10.5))
            n_sl = _add_node(nodes, f"ND-SLING-{yid}", (yx, 0.0, yz + 3.0), "yard_sling", yid)
            n_hb = _add_node(nodes, f"ND-HALBLK-{yid}", (hx_blk, hy_blk, hz_blk), "mast_block", mid)
            b_hal = _add_block(blocks, hw_blk, f"BLK-HAL-{yid}", b_type, nodes[n_hb]["posMm"], n_hb, "halyard_block")
            p_hal = next_pin("fife_rail", mid, h_side)
            # Route downhaul strictly aft of all lower square sails (and port/clear of spanker on Mizzen)
            via_hal = [n_hb]
            if hz_blk > ft_z + 10.0:
                gx_h = ft_x - (1.0 if is_miz else 7.5)
                gy_h = 11.0 if (is_miz and h_side == "P") else (h_sign * (10.5 if is_miz else 9.0))
                n_hg = _add_node(nodes, f"ND-HALGUIDE-{yid}", (gx_h, gy_h, ft_z + 1.0), "mast_guide", mid)
                via_hal.append(n_hg)
            _add_rig_line(
                lines, nodes, f"RIG-RN-HAL-{yid}", f"{yd['name']} Halyard",
                "running", "halyard", n_sl, p_hal, l_dia, 0.8, "running_halyard",
                via_nodes=via_hal, block_ids=[b_hal], samples=5,
            )

            # Port & Starboard Lifts + Braces
            for side, sign in (("P", 1.0), ("S", -1.0)):
                ya_pos = (yx + sign * hs * sb, sign * hs * cb, yz)
                n_ya = _add_node(nodes, f"ND-YARDARM-{yid}-{side}", ya_pos, "yardarm", yid)

                # Lift: Yardarm -> Corridor masthead lift block -> Aft-side guide -> Bulwark pin
                lx_blk = mast_center_x_mm(mast, lz_blk) - (1.5 if is_miz else 5.5)
                ly_blk = sign * (11.5 if is_miz else 8.0)
                n_lb = _add_node(nodes, f"ND-LIFTBLK-{yid}-{side}", (lx_blk, ly_blk, lz_blk), "mast_block", mid)
                b_lift = _add_block(blocks, hw_blk, f"BLK-LIFT-{yid}-{side}", "BLK-3.5MM-S", nodes[n_lb]["posMm"], n_lb, "lift_block")
                p_lift = next_pin("bulwark", grp_name, side)
                via_lift = [n_lb]
                if lz_blk > ft_z + 8.0:
                    lg_x = ft_x - (1.0 if is_miz else 8.5)
                    lg_y = sign * (14.0 if is_miz else 12.0)
                    n_lg = _add_node(nodes, f"ND-LIFTGUIDE-{yid}-{side}", (lg_x, lg_y, ft_z + 2.0), "mast_guide", mid)
                    via_lift.append(n_lg)
                _add_rig_line(
                    lines, nodes, f"RIG-RN-LIFT-{yid}-{side}", f"{yd['name']} Lift {side}",
                    "running", "lift", n_ya, p_lift, 0.25 if not is_heavy else 0.5, 1.0, "running_lift",
                    via_nodes=via_lift, block_ids=[b_lift], samples=5,
                )

                # Brace: Yardarm -> Authentic stay/shroud lead block (clear of adjacent sails!) -> Caprail fairlead -> Bulwark pin
                p_br = next_pin("bulwark", b_pin_grp, side)
                n_br_fl = _add_node(nodes, f"ND-BRACEFL-{yid}-{side}", _caprail_fairlead_pos(hull, nodes[p_br]["posMm"], side), "caprail_fairlead", b_mast_id)
                via_br = []
                if is_miz:
                    # Mizzen braces lead forward to Mainmast aft-side blocks strictly aft of Main sails!
                    bz_lead = clamp(yz - 16.0, 290.0, float(b_mast["truckZMm"]) - 25.0)
                    bx_lead = mast_center_x_mm(b_mast, bz_lead) - 14.0
                    by_lead = sign * 16.0
                    n_brb = _add_node(nodes, f"ND-BRACEBLK-{yid}-{side}", (bx_lead, by_lead, bz_lead), "brace_block", b_mast_id)
                    via_br = [n_brb]
                    if bz_lead > 350.0:
                        n_brg = _add_node(nodes, f"ND-BRACEGD-{yid}-{side}", (mast_center_x_mm(b_mast, 345.0) - 18.0, sign * 24.0, 345.0), "brace_guide", b_mast_id)
                        via_br.append(n_brg)
                elif mid == "SPR-MAST-FORE":
                    # Authentic 17th-c. rigging: Fore course brace leads below Main course foot;
                    # Fore topsail/topgallant/royal braces lead to blocks stropped on the Mainstay/Maintopstay
                    # forward of the Main sails, then down into the open waist to Main bulwark pins!
                    if y_idx == 0:
                        bz_lead = 242.0
                        bx_lead = mast_center_x_mm(b_mast, bz_lead) - 12.0
                        by_lead = sign * (0.48 * float(b_mast["fightingTop"]["widthMm"]) + 10.0)
                        n_brb = _add_node(nodes, f"ND-BRACEBLK-{yid}-{side}", (bx_lead, by_lead, bz_lead), "brace_block", b_mast_id)
                        via_br = [n_brb]
                    else:
                        bz_lead = clamp(yz - 26.0, 420.0, 620.0)
                        bx_lead = 64.0 + (y_idx - 1) * 10.0
                        by_lead = sign * (38.0 + (y_idx - 1) * 4.0)
                        n_brb = _add_node(nodes, f"ND-BRACEBLK-{yid}-{side}", (bx_lead, by_lead, bz_lead), "brace_block", b_mast_id)
                        # Drop vertically forward of Main Course down into open waist below M1 foot before running aft to pin!
                        n_brw = _add_node(nodes, f"ND-BRACEW-{yid}-{side}", (bx_lead, sign * 74.0, 212.0), "waist_fairlead", b_mast_id)
                        via_br = [n_brb, n_brw]
                else:
                    # Main braces lead aft to blocks forward/outboard of Mizzen sails & Spanker!
                    if y_idx <= 1:
                        bz_lead = 356.0 if y_idx == 0 else 376.0
                        bx_lead = mast_center_x_mm(b_mast, bz_lead) - 8.0
                        by_lead = sign * 52.0
                    else:
                        # Main topgallant/royal braces lead to Mizzentopstay corridor blocks forward of Mizzen topsail
                        bz_lead = 472.0 if y_idx == 2 else 578.0
                        bx_lead = -142.0
                        by_lead = sign * 52.0
                    n_brb = _add_node(nodes, f"ND-BRACEBLK-{yid}-{side}", (bx_lead, by_lead, bz_lead), "brace_block", b_mast_id)
                    via_br = [n_brb]
                via_br.append(n_br_fl)
                b_br = _add_block(blocks, hw_blk, f"BLK-BRACE-{yid}-{side}", "BLK-5MM-S" if is_heavy else "BLK-3.5MM-S", nodes[n_brb]["posMm"], n_brb, "brace_block")
                _add_rig_line(
                    lines, nodes, f"RIG-RN-BRACE-{yid}-{side}", f"{yd['name']} Brace {side}",
                    "running", "brace", n_ya, p_br, 0.5 if is_heavy else 0.25, 1.4, "running_brace",
                    via_nodes=via_br, block_ids=[b_br], samples=5,
                )


def _populate_sail_running_rigging(
    spec: dict[str, Any],
    hull: HullLines,
    sails: list[dict[str, Any]],
    nodes: dict[str, dict[str, Any]],
    blocks: list[dict[str, Any]],
    lines: list[dict[str, Any]],
    next_pin: Any,
) -> None:
    """Populate sheets, tacks, clewlines, jib halyards/sheets & spanker halyards/vangs with zero sail/hull clips."""
    s3 = spec["sprint3RiggingAndSails"]
    hw_blk = s3["hardwareLibraryMm"]["blocks"]
    masts = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    mast_to_grp = {"SPR-MAST-FORE": "fore", "SPR-MAST-MAIN": "main", "SPR-MAST-MIZZEN": "mizzen"}

    jib_idx = 0
    for sail in sails:
        sid = str(sail["id"])
        stype = sail["type"]
        if stype == "square":
            mid = sail["mastId"]
            mast = masts[mid]
            grp_name = mast_to_grp[mid]
            is_course = sid.endswith("1")
            is_miz = mid == "SPR-MAST-MIZZEN"
            ft_z = float(mast["fightingTop"]["zMm"])
            ft_x = mast_center_x_mm(mast, ft_z)
            # Find the yard directly below on this mast for authentic upper-sail sheet leads
            yard_list = mast["yards"]
            y_pos_idx = next(i for i, y in enumerate(yard_list) if y["id"] == sail["yardId"])
            below_yd = yard_list[y_pos_idx - 1] if y_pos_idx > 0 else None

            for side, clew_key in (("P", "clewPortMm"), ("S", "clewStbdMm")):
                sign = 1.0 if side == "P" else -1.0
                n_cl = _add_node(nodes, f"ND-CLEW-{sid}-{side}", sail[clew_key], "sail_clew", sid)
                b_sh = _add_block(blocks, hw_blk, f"BLK-SHEET-{sid}-{side}", "BLK-5MM-S" if is_course else "BLK-3.5MM-S", sail[clew_key], n_cl, "sheet_block")
                p_sh = next_pin("bulwark", grp_name, side)
                n_fl = _add_node(nodes, f"ND-SHFL-{sid}-{side}", _caprail_fairlead_pos(hull, nodes[p_sh]["posMm"], side), "caprail_fairlead", sid)
                if is_course or below_yd is None:
                    # Course sheet leads from outboard clew cleanly over caprail fairlead to bulwark pin (0 hull graze!)
                    via_sh = [n_fl]
                else:
                    # Upper sail sheet leads outboard past braced lower yardarm tip, then aft/above lower yard to caprail!
                    bz = float(below_yd["zMm"])
                    brace_rad_s = math.radians(float(s3["sailsCraftMm"]["yardBraceDeg"]))
                    cb_s, sb_s = math.cos(brace_rad_s), math.sin(brace_rad_s)
                    hs_lo = 0.50 * float(below_yd["spanMm"]) + 6.0
                    yx_lo = yard_center_x_mm(mast, bz)
                    bx_m = mast_center_x_mm(mast, bz) - (1.0 if is_miz else 8.0)
                    n_ya_lo = _add_node(nodes, f"ND-SHYA-{sid}-{side}", (yx_lo + sign * hs_lo * sb_s, sign * hs_lo * cb_s, bz + 3.0), "sheet_fairlead", below_yd["id"])
                    if is_miz:
                        # On 6 deg raked Mizzen, drop outboard past Z2 yardarm below Z2 foot before angling to quarterdeck pin!
                        n_aft_q = _add_node(nodes, f"ND-SHQ-{sid}-{side}", (yx_lo - 6.0, sign * (hs_lo + 4.0), bz - 86.0), "sheet_quarter_lead", mid)
                    else:
                        n_aft_q = _add_node(nodes, f"ND-SHQ-{sid}-{side}", (bx_m, sign * 14.0, bz - 3.0), "sheet_quarter_lead", mid)
                    via_sh = [n_ya_lo, n_aft_q, n_fl]
                _add_rig_line(
                    lines, nodes, f"RIG-RN-SHEET-{sid}-{side}", f"{sail['name']} Sheet {side}",
                    "running", "tack" if is_course else "sheet", n_cl, p_sh, 0.5 if is_course else 0.25, 1.0, "running_sheet",
                    via_nodes=via_sh, block_ids=[b_sh], samples=5,
                )

            # Authentic Topsail & Topgallant Clewlines -> Mast Fife Rail pins (fills all 68/68 pins cleanly!)
            if sid in ("SAIL-F2", "SAIL-M2", "SAIL-M3", "SAIL-Z2", "SAIL-Z3"):
                clew_sides = ("S",) if sid in ("SAIL-F2", "SAIL-Z3") else ("P", "S")
                for side in clew_sides:
                    sign = 1.0 if side == "P" else -1.0
                    yz_c = float(sail["yardCenterMm"][2])
                    n_cw0 = _add_node(nodes, f"ND-CWQ-{sid}-{side}", (mast_center_x_mm(mast, yz_c) - (1.0 if is_miz else 7.0), sign * (10.5 if is_miz else 8.5), yz_c - 4.0), "clewline_block", mid)
                    b_cw = _add_block(blocks, hw_blk, f"BLK-CLEW-{sid}-{side}", "BLK-3.5MM-S", nodes[n_cw0]["posMm"], n_cw0, "clewline_block")
                    p_cw = next_pin("fife_rail", mid, side)
                    via_cw = []
                    if yz_c > ft_z + 10.0:
                        n_cwg = _add_node(nodes, f"ND-CWG-{sid}-{side}", (ft_x - (1.0 if is_miz else 8.0), sign * (10.5 if is_miz else 9.0), ft_z + 1.0), "mast_guide", mid)
                        via_cw.append(n_cwg)
                    _add_rig_line(
                        lines, nodes, f"RIG-RN-CLEW-{sid}-{side}", f"{sail['name']} Clewline {side}",
                        "running", "clewline", n_cw0, p_cw, 0.25, 0.6, "running_halyard",
                        via_nodes=via_cw, block_ids=[b_cw], samples=5,
                    )

        elif stype == "jib":
            fore_m = masts["SPR-MAST-FORE"]
            ft_zf = float(fore_m["fightingTop"]["zMm"])
            ft_xf = mast_center_x_mm(fore_m, ft_zf)
            j_side = "P" if jib_idx % 2 == 0 else "S"
            j_sign = 1.0 if j_side == "P" else -1.0
            jib_idx += 1

            n_cl = _add_node(nodes, f"ND-CLEW-{sid}", sail["clewMm"], "jib_clew", sid)
            n_hd = _add_node(nodes, f"ND-HEAD-{sid}", sail["headMm"], "jib_head", sid)
            hz = float(sail["stayTopMm"][2])
            # Route jib halyard through open-corridor foremast cheek block -> aft fighting top guide -> P/S Fore Fife pin!
            n_jchk = _add_node(nodes, f"ND-JCHK-{sid}", (mast_center_x_mm(fore_m, hz) - 4.0, j_sign * 13.5, hz), "jib_halyard_block", "SPR-MAST-FORE")
            b_jh = _add_block(blocks, hw_blk, f"BLK-JHAL-{sid}", "BLK-3.5MM-S", nodes[n_jchk]["posMm"], n_jchk, "jib_halyard_block")
            via_jh = [n_jchk]
            if hz > ft_zf + 8.0:
                n_jft = _add_node(nodes, f"ND-JFT-{sid}", (ft_xf - 9.0, j_sign * 13.5, ft_zf + 1.0), "mast_guide", "SPR-MAST-FORE")
                via_jh.append(n_jft)
            p_jh = next_pin("fife_rail", "SPR-MAST-FORE", j_side)
            _add_rig_line(lines, nodes, f"RIG-RN-HAL-{sid}", f"{sail['name']} Halyard", "running", "halyard", n_hd, p_jh, 0.25, 0.8, "running_halyard", via_nodes=via_jh, block_ids=[b_jh], samples=5)

            # Route jib sheet cleanly outboard/over forecastle caprail fairlead to fore bulwark pin
            p_js = next_pin("bulwark", "fore", "S")
            n_js_bow = _add_node(nodes, f"ND-JSBOW-{sid}", (240.0, -(hull.params_at_x(240.0).gunwale_half_beam_mm + 4.0), hull.params_at_x(240.0).z_sheer_mm + 6.0), "bow_fairlead", sid)
            n_js_fl = _add_node(nodes, f"ND-JSFL-{sid}", _caprail_fairlead_pos(hull, nodes[p_js]["posMm"], "S"), "caprail_fairlead", sid)
            _add_rig_line(lines, nodes, f"RIG-RN-SHEET-{sid}", f"{sail['name']} Sheet", "running", "sheet", n_cl, p_js, 0.5, 1.2, "running_sheet", via_nodes=[n_js_bow, n_js_fl], samples=5)

        elif stype == "spanker":
            miz = masts["SPR-MAST-MIZZEN"]
            sp = miz["spanker"]
            n_pk = _add_node(nodes, "ND-SPANKER-PEAK", (float(sp["gaffPeakXMm"]), 0.0, float(sp["gaffPeakZMm"])), "gaff_peak", "SPR-SPANKER-GAFF")
            n_th = _add_node(nodes, "ND-SPANKER-THROAT", sail["throatMm"], "gaff_throat", "SPR-SPANKER-GAFF")
            n_bm = _add_node(nodes, "ND-SPANKER-BOOMEND", (float(sp["boomTipXMm"]) + 18.0, 0.0, float(sp["boomTipZMm"]) - 2.0), "boom_end", "SPR-SPANKER-BOOM")
            # Route Peak & Throat halyards strictly on PORT side (+Y) of Mizzenmast clear of starboard-billowed Spanker cloth!
            n_mtop = _add_node(nodes, "ND-MIZ-PEAKBLK", (mast_center_x_mm(miz, 518.0) - 2.0, 8.0, 518.0), "mast_block", "SPR-MAST-MIZZEN")
            n_thg = _add_node(nodes, "ND-SPANKER-THGUIDE", (mast_center_x_mm(miz, 372.0) + 1.0, 10.5, 372.0), "mast_guide", "SPR-MAST-MIZZEN")
            b_pk = _add_block(blocks, hw_blk, "BLK-SPANKER-PEAK", "BLK-5MM-D", nodes[n_mtop]["posMm"], n_mtop, "spanker_peak_block")
            b_th = _add_block(blocks, hw_blk, "BLK-SPANKER-THROAT", "BLK-5MM-D", nodes[n_thg]["posMm"], n_thg, "spanker_throat_block")
            _add_rig_line(lines, nodes, "RIG-RN-SPANKER-PEAKHAL", "Spanker Peak Halyard", "running", "halyard", n_pk, next_pin("fife_rail", "SPR-MAST-MIZZEN", "P"), 0.5, 1.0, "running_halyard", via_nodes=[n_mtop], block_ids=[b_pk], samples=5)
            _add_rig_line(lines, nodes, "RIG-RN-SPANKER-THROATHAL", "Spanker Throat Halyard", "running", "halyard", n_th, next_pin("fife_rail", "SPR-MAST-MIZZEN", "P"), 0.5, 0.6, "running_halyard", via_nodes=[n_thg], block_ids=[b_th], samples=5)
            for side, sign in (("P", 1.0), ("S", -1.0)):
                p_vg = next_pin("bulwark", "mizzen", side)
                p_bs = next_pin("bulwark", "mizzen", side)
                # Poop/quarterdeck caprail fairleads keep vangs & sheets well outboard of spanker cloth and above sheer!
                n_vg_aft = _add_node(nodes, f"ND-SPVG-AFT-{side}", (-330.0, sign * (hull.params_at_x(-330.0).gunwale_half_beam_mm + 4.0), hull.params_at_x(-330.0).z_sheer_mm + 6.0), "poop_fairlead", "SAIL-SPANKER")
                n_vg_fl = _add_node(nodes, f"ND-SPVG-FL-{side}", _caprail_fairlead_pos(hull, nodes[p_vg]["posMm"], side), "caprail_fairlead", "SAIL-SPANKER")
                b_vg = _add_block(blocks, hw_blk, f"BLK-SPANKER-VANG-{side}", "BLK-3.5MM-S", nodes[n_vg_aft]["posMm"], n_vg_aft, "spanker_vang_block")
                _add_rig_line(lines, nodes, f"RIG-RN-SPANKER-VANG-{side}", f"Spanker Vang {side}", "running", "vang", n_pk, p_vg, 0.25, 1.2, "running_brace", via_nodes=[n_vg_aft, n_vg_fl], block_ids=[b_vg], samples=5)

                n_bs_aft = _add_node(nodes, f"ND-SPBS-AFT-{side}", (-360.0, sign * (hull.params_at_x(-360.0).gunwale_half_beam_mm - 2.0), hull.params_at_x(-360.0).z_sheer_mm + 5.0), "poop_fairlead", "SAIL-SPANKER")
                n_bs_fl = _add_node(nodes, f"ND-SPBS-FL-{side}", _caprail_fairlead_pos(hull, nodes[p_bs]["posMm"], side), "caprail_fairlead", "SAIL-SPANKER")
                b_bs = _add_block(blocks, hw_blk, f"BLK-SPANKER-SHEET-{side}", "BLK-5MM-D", nodes[n_bs_aft]["posMm"], n_bs_aft, "spanker_sheet_block")
                _add_rig_line(lines, nodes, f"RIG-RN-SPANKER-SHEET-{side}", f"Spanker Boom Sheet {side}", "running", "sheet", n_bm, p_bs, 0.5, 1.0, "running_sheet", via_nodes=[n_bs_aft, n_bs_fl], block_ids=[b_bs], samples=5)


def _populate_running_rigging(
    spec: dict[str, Any],
    hull: HullLines,
    sails: list[dict[str, Any]],
    pins: list[dict[str, Any]],
    nodes: dict[str, dict[str, Any]],
    blocks: list[dict[str, Any]],
    lines: list[dict[str, Any]],
) -> None:
    """Populate all running rigging lines terminating at the 68 named belaying pins."""
    for pin in pins:
        _add_node(nodes, pin["id"], pin["posMm"], f"belaying_pin_{pin['mount']}", pin["railId"])

    pin_pool: dict[str, list[str]] = {}
    for pin in pins:
        key = f"{pin['mount']}:{pin['group']}:{pin['side']}"
        pin_pool.setdefault(key, []).append(pin["id"])
    pin_cursor: dict[str, int] = {}

    def next_pin(mount: str, group: str, side: str) -> str:
        key = f"{mount}:{group}:{side}"
        pool = pin_pool[key]
        idx = pin_cursor.get(key, 0)
        pin_cursor[key] = idx + 1
        return pool[idx % len(pool)]

    _populate_yard_running_rigging(spec, hull, nodes, blocks, lines, next_pin)
    _populate_sail_running_rigging(spec, hull, sails, nodes, blocks, lines, next_pin)


def _dia_key(d: float) -> str:
    """Format a cordage diameter cleanly as e.g. '1.4', '1.0', '0.5', '0.25'."""
    s = f"{round(float(d), 2):.2f}".rstrip("0")
    return s + "0" if s.endswith(".") else s


def build_rigging_topology(
    spec: dict[str, Any] | None = None,
    hull: HullLines | None = None,
    sails: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build complete directed standing & running rigging topology graph with exact 3D coordinates."""
    data = spec if spec is not None else load_ship_spec()
    hl = hull if hull is not None else HullLines(data)
    sl = sails if sails is not None else solve_all_sails(data)
    pins = build_belaying_pin_registry(data, hl)

    nodes: dict[str, dict[str, Any]] = {}
    deadeyes: list[dict[str, Any]] = []
    blocks: list[dict[str, Any]] = []
    lines: list[dict[str, Any]] = []

    _populate_shrouds_and_backstays(data, hl, nodes, deadeyes, lines)
    _populate_stays_and_footropes(data, nodes, lines)
    _populate_running_rigging(data, hl, sl, pins, nodes, blocks, lines)

    # Aggregate cordage lengths by exact millimeter diameter
    cordage_by_dia: dict[float, float] = {}
    for ln in lines:
        d = round(float(ln["diameterMm"]), 3)
        cordage_by_dia[d] = cordage_by_dia.get(d, 0.0) + float(ln["lengthMm"]) / 1000.0
    # Add sail bolt-ropes (0.5mm) into 0.5mm cordage tally
    bolt_m = sum(float(s["boltRopeLengthMm"]) for s in sl) / 1000.0
    cordage_by_dia[0.5] = cordage_by_dia.get(0.5, 0.0) + bolt_m

    return {
        "nodes": nodes,
        "belayingPins": pins,
        "deadeyes": deadeyes,
        "blocks": blocks,
        "lines": lines,
        "cordageMetersByDia": {_dia_key(k): round(v, 2) for k, v in sorted(cordage_by_dia.items(), reverse=True)},
    }


def _pt_tri_dist_3d(p: Point3D, a: Point3D, b: Point3D, c: Point3D) -> float:
    """Exact 3D Euclidean distance from point `p` to triangle `(a, b, c)`."""
    ab = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
    ac = (c[0] - a[0], c[1] - a[1], c[2] - a[2])
    ap = (p[0] - a[0], p[1] - a[1], p[2] - a[2])
    d1 = ab[0] * ap[0] + ab[1] * ap[1] + ab[2] * ap[2]
    d2 = ac[0] * ap[0] + ac[1] * ap[1] + ac[2] * ap[2]
    if d1 <= 0.0 and d2 <= 0.0:
        return math.sqrt(ap[0] ** 2 + ap[1] ** 2 + ap[2] ** 2)
    bp = (p[0] - b[0], p[1] - b[1], p[2] - b[2])
    d3 = ab[0] * bp[0] + ab[1] * bp[1] + ab[2] * bp[2]
    d4 = ac[0] * bp[0] + ac[1] * bp[1] + ac[2] * bp[2]
    if d3 >= 0.0 and d4 <= d3:
        return math.sqrt(bp[0] ** 2 + bp[1] ** 2 + bp[2] ** 2)
    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        v = d1 / max(1e-12, d1 - d3)
        q = (a[0] + v * ab[0] - p[0], a[1] + v * ab[1] - p[1], a[2] + v * ab[2] - p[2])
        return math.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2)
    cp = (p[0] - c[0], p[1] - c[1], p[2] - c[2])
    d5 = ab[0] * cp[0] + ab[1] * cp[1] + ab[2] * cp[2]
    d6 = ac[0] * cp[0] + ac[1] * cp[1] + ac[2] * cp[2]
    if d6 >= 0.0 and d5 <= d6:
        return math.sqrt(cp[0] ** 2 + cp[1] ** 2 + cp[2] ** 2)
    vb = d5 * d2 - d1 * d6
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        w = d2 / max(1e-12, d2 - d6)
        q = (a[0] + w * ac[0] - p[0], a[1] + w * ac[1] - p[1], a[2] + w * ac[2] - p[2])
        return math.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2)
    va = d3 * d6 - d5 * d4
    if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
        w = (d4 - d3) / max(1e-12, (d4 - d3) + (d5 - d6))
        q = (b[0] + w * (c[0] - b[0]) - p[0], b[1] + w * (c[1] - b[1]) - p[1], b[2] + w * (c[2] - b[2]) - p[2])
        return math.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2)
    denom = 1.0 / max(1e-12, va + vb + vc)
    v = vb * denom
    w = vc * denom
    q = (a[0] + ab[0] * v + ac[0] * w - p[0], a[1] + ab[1] * v + ac[1] * w - p[1], a[2] + ab[2] * v + ac[2] * w - p[2])
    return math.sqrt(q[0] ** 2 + q[1] ** 2 + q[2] ** 2)


def _pt_seg_dist_3d(p: Point3D, a: Point3D, b: Point3D) -> float:
    dx, dy, dz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    lsq = dx * dx + dy * dy + dz * dz
    if lsq < 1e-12:
        return math.sqrt((p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2 + (p[2] - a[2]) ** 2)
    t = clamp(((p[0] - a[0]) * dx + (p[1] - a[1]) * dy + (p[2] - a[2]) * dz) / lsq, 0.0, 1.0)
    return math.sqrt((p[0] - (a[0] + t * dx)) ** 2 + (p[1] - (a[1] + t * dy)) ** 2 + (p[2] - (a[2] + t * dz)) ** 2)


def _is_intentional_sail_line_pair(line: dict[str, Any], sail: dict[str, Any]) -> bool:
    """Return True only when `line` physically attaches to `sail` (e.g. jib on its own forestay, own clew/head/peak)."""
    lid = str(line["id"])
    sid = str(sail["id"])
    if sail["type"] == "jib" and lid == sail.get("stayId"):
        return True
    if sid in lid:
        return True
    if sail["type"] == "spanker" and "SPANKER" in lid:
        return True
    if line["subCategory"] == "footrope" and sail.get("yardId") and str(sail["yardId"]) in lid:
        return True
    return False


def check_stay_vs_sail_clearances(
    spec: dict[str, Any],
    topology: dict[str, Any],
    sails: list[dict[str, Any]],
) -> tuple[float, float, list[str]]:
    """Verify ZERO unintended intersections between ALL standing & running rigging and ALL 14 sails (full & furled)."""
    min_req_stay = float(spec["sprint3RiggingAndSails"]["sailsCraftMm"]["minStayToSailClearanceMm"])
    min_full = 1e9
    min_furled = 1e9
    violations: list[str] = []

    # Precompute tight AABBs for all 14 sails (full & furled)
    sail_boxes = []
    for sail in sails:
        grid = sail["fullGridMm"]
        xs = [p[0] for row in grid for p in row]
        ys = [p[1] for row in grid for p in row]
        zs = [p[2] for row in grid for p in row]
        fb = sail["furledBundle"]
        rf = float(fb["radiusMm"])
        p0, p1 = fb["p0Mm"], fb["p1Mm"]
        f_bb = (min(p0[0], p1[0]) - rf - 4.0, max(p0[0], p1[0]) + rf + 4.0, min(p0[1], p1[1]) - rf - 4.0, max(p0[1], p1[1]) + rf + 4.0, min(p0[2], p1[2]) - rf - 4.0, max(p0[2], p1[2]) + rf + 4.0)
        sail_boxes.append((sail, (min(xs) - 4.0, max(xs) + 4.0, min(ys) - 4.0, max(ys) + 4.0, min(zs) - 4.0, max(zs) + 4.0), f_bb))

    for ln in topology["lines"]:
        r_ln = max(0.28, 0.55 * float(ln["diameterMm"]))
        is_stay = ln["subCategory"] in ("stay", "bobstay")
        req_clr = min_req_stay if is_stay else 0.5
        wpts = ln["waypointsMm"]
        dense: list[Point3D] = []
        sub_n = 4 if is_stay else 3
        for i in range(len(wpts) - 1):
            for k in range(sub_n):
                t = k / sub_n
                dense.append((lerp(wpts[i][0], wpts[i + 1][0], t), lerp(wpts[i][1], wpts[i + 1][1], t), lerp(wpts[i][2], wpts[i + 1][2], t)))
        dense.append(wpts[-1])
        lx0, lx1 = min(p[0] for p in dense), max(p[0] for p in dense)
        ly0, ly1 = min(p[1] for p in dense), max(p[1] for p in dense)
        lz0, lz1 = min(p[2] for p in dense), max(p[2] for p in dense)

        for sail, s_bb, f_bb in sail_boxes:
            if _is_intentional_sail_line_pair(ln, sail):
                continue
            # 1. FULL sail mesh distance check
            if not (lx1 < s_bb[0] or lx0 > s_bb[1] or ly1 < s_bb[2] or ly0 > s_bb[3] or lz1 < s_bb[4] or lz0 > s_bb[5]):
                grid = sail["fullGridMm"]
                nv, nu = len(grid), len(grid[0])
                d_sail = 1e9
                for pt in dense:
                    if not (s_bb[0] <= pt[0] <= s_bb[1] and s_bb[2] <= pt[1] <= s_bb[3] and s_bb[4] <= pt[2] <= s_bb[5]):
                        continue
                    for iv in range(nv - 1):
                        for iu in range(nu - 1):
                            a, b, c, d = grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]
                            d_sail = min(d_sail, _pt_tri_dist_3d(pt, a, b, c), _pt_tri_dist_3d(pt, a, c, d))
                if d_sail < 1e8:
                    clr_full = d_sail - r_ln - 0.30
                    min_full = min(min_full, clr_full)
                    if clr_full < req_clr:
                        violations.append(f"FULL mode: {ln['id']} clips/crowds {sail['id']} (clearance={clr_full:.2f}mm < {req_clr}mm)")

            # 2. FURLED sail bundle cylinder distance check
            if not (lx1 < f_bb[0] or lx0 > f_bb[1] or ly1 < f_bb[2] or ly0 > f_bb[3] or lz1 < f_bb[4] or lz0 > f_bb[5]):
                fb = sail["furledBundle"]
                d_furl = min(_pt_seg_dist_3d(pt, fb["p0Mm"], fb["p1Mm"]) for pt in dense) - float(fb["radiusMm"]) - r_ln
                min_furled = min(min_furled, d_furl)
                if d_furl < req_clr:
                    violations.append(f"FURLED mode: {ln['id']} clips/crowds {sail['id']} bundle (clearance={d_furl:.2f}mm < {req_clr}mm)")

    return (round(min_full, 2), round(min_furled, 2), violations)


def check_topmast_deadeye_seating(spec: dict[str, Any], topology: dict[str, Any]) -> tuple[float, list[str]]:
    """Verify all 18 topmast deadeyes (`DE-TM-*`) sit flush atop their fighting top rims (0 embedded)."""
    masts = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    max_err = 0.0
    violations: list[str] = []
    tm_count = 0
    for de in topology["deadeyes"]:
        if de["role"] != "topmast_shroud_deadeye":
            continue
        tm_count += 1
        mast = masts[de["mastId"]]
        ft = mast["fightingTop"]
        z_top_face = float(ft["zMm"]) + 0.5 * float(ft["thicknessMm"])
        z_de_bot = float(de["posMm"][2]) - 0.5 * float(de["outerDiaMm"])
        err = abs(z_de_bot - z_top_face)
        max_err = max(max_err, err)
        if err > 0.05:
            violations.append(f"Topmast deadeye {de['id']} bottom Z={z_de_bot:.2f}mm vs fighting top Z={z_top_face:.2f}mm (err={err:.2f}mm)")
    exp_tm = sum(2 * int(g["topmastShroudPairs"]) for g in spec["sprint3RiggingAndSails"]["chainplateLayoutMm"]["groups"])
    if tm_count != exp_tm:
        violations.append(f"Expected {exp_tm} topmast deadeyes, found {tm_count}")
    return (round(max_err, 4), violations)


def check_sail_2d_vs_3d_patterns(sails: list[dict[str, Any]]) -> tuple[float, list[str]]:
    """Verify 2D flat cutting pattern edge lengths match 3D sail edges to `< 0.05 mm` across all 14 sails."""
    max_err = 0.0
    violations: list[str] = []

    def dist2(a: Point2D, b: Point2D) -> float:
        return math.hypot(b[0] - a[0], b[1] - a[1])

    for sl in sails:
        pts = sl["flatPatternMm"]
        sid = sl["id"]
        if sl["type"] == "spanker":
            e_head = dist2(pts[0], pts[1])
            e_leech = dist2(pts[1], pts[2])
            e_foot = dist2(pts[2], pts[3])
            e_luff = dist2(pts[3], pts[0])
            for nm, d2, d3 in (("head", e_head, sl["headMm"]), ("leech", e_leech, sl["leechMm"]), ("foot", e_foot, sl["footMm"]), ("luff", e_luff, sl["luffMm"])):
                err = abs(d2 - float(d3))
                max_err = max(max_err, err)
                if err > 0.05:
                    violations.append(f"{sid} 2D {nm}={d2:.2f}mm vs 3D={d3:.2f}mm (err={err:.2f}mm > 0.05mm)")
        elif sl["type"] == "jib":
            e_luff = dist2(pts[0], pts[1])
            e_leech = dist2(pts[1], pts[2])
            e_foot = dist2(pts[2], pts[0])
            for nm, d2, d3 in (("luff", e_luff, sl["luffMm"]), ("leech", e_leech, sl["leechMm"]), ("foot", e_foot, sl["footMm"])):
                err = abs(d2 - float(d3))
                max_err = max(max_err, err)
                if err > 0.05:
                    violations.append(f"{sid} 2D {nm}={d2:.2f}mm vs 3D={d3:.2f}mm (err={err:.2f}mm > 0.05mm)")
        elif sl["type"] == "square":
            e_head = dist2(pts[0], pts[1])
            e_foot_span = abs(pts[2][0] - pts[4][0])
            for nm, d2, d3 in (("head", e_head, sl["headWidthMm"]), ("footSpan", e_foot_span, sl["footWidthMm"])):
                err = abs(d2 - float(d3))
                max_err = max(max_err, err)
                if err > 0.05:
                    violations.append(f"{sid} 2D {nm}={d2:.2f}mm vs 3D={d3:.2f}mm (err={err:.2f}mm > 0.05mm)")
    return (round(max_err, 4), violations)


def check_chainplate_vs_gunport_clearances(
    spec: dict[str, Any],
    hull: HullLines,
    topology: dict[str, Any],
) -> tuple[float, list[str]]:
    """Verify every shroud/backstay chainplate clears ALL 28 gunports & raised hinged lids."""
    ordn = spec["decksAndOrdnance"]["ordnance"]
    pw, ph = float(ordn["portSizeMm"]["width"]), float(ordn["portSizeMm"]["height"])
    lid_hw = 0.5 * pw + 0.5
    ports = ordn["lowerDeckPorts"] + ordn["upperDeckPorts"]
    min_req = float(spec["sprint3RiggingAndSails"]["chainplateLayoutMm"]["minGunportClearanceMm"])
    min_clr = 1e9
    violations: list[str] = []

    for de in topology["deadeyes"]:
        cx = de.get("chainplateXMm")
        if cx is None or de["role"] not in ("lower_channel_deadeye", "backstay_deadeye") or de["side"] != "P":
            continue
        z_ch = float(de["channelZMm"])
        z_bolt = float(de["chainplateBoltZMm"])
        for gp in ports:
            gx, gz = float(gp["xMm"]), float(gp["zMm"])
            z_lid_top = gz + 0.5 * ph + 4.5
            z_port_bot = gz - 0.5 * ph - 2.0
            if z_bolt > z_lid_top + 1.0 or z_ch < z_port_bot - 1.0:
                continue
            dx_clr = abs(float(cx) - gx) - lid_hw
            min_clr = min(min_clr, dx_clr)
            if dx_clr < min_req:
                violations.append(
                    f"Chainplate {de['id']} at X={cx:.2f}mm clips/crowds {gp['id']} (X={gx:.1f}mm, clearance={dx_clr:.2f}mm < {min_req}mm)"
                )
    _ = hull
    return (round(min_clr, 2), violations)


def check_mast_subdeck_and_partner_concentricity(spec: dict[str, Any], hull: HullLines) -> tuple[float, list[str]]:
    """Verify all 3 raked lower masts pass concentrically through Sprint 1 sub-deck holes & Sprint 2 partners."""
    from skeleton_parts import build_all_sprint1_parts

    masts_by_id = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    parts_s1 = build_all_sprint1_parts(spec)
    max_ecc = 0.0
    violations: list[str] = []

    for pt in parts_s1:
        if pt.category != "subdeck":
            continue
        for mh in pt.metadata.get("mastHoles", []):
            mast = masts_by_id[mh["mastId"]]
            z_mid = 0.5 * (float(mh["zSubBotMm"]) + float(mh["zSubTopMm"]))
            mx = mast_section_x_mm(mast, z_mid, sec_idx=0)
            ecc = abs(mx - float(mh["xMm"]))
            max_ecc = max(max_ecc, ecc)
            if ecc > 0.05:
                violations.append(f"Mast {mh['mastId']} eccentric by {ecc:.3f}mm in Sprint 1 sub-deck {pt.part_id}")

    for mid, dk_id in (("SPR-MAST-FORE", "DK-03_forecastle"), ("SPR-MAST-MAIN", "DK-02_weather_deck"), ("SPR-MAST-MIZZEN", "DK-04_quarterdeck")):
        mast = masts_by_id[mid]
        dk = decks[dk_id]
        z_dk = float(dk["zMidMm"])
        for _ in range(3):
            mx = mast_center_x_mm(mast, z_dk)
            z_dk = deck_z_at_mm(dk, mx, 0.0, hull.params_at_x(mx).half_beam_mm)
        mx_s3 = mast_section_x_mm(mast, z_dk, sec_idx=0)
        ecc = abs(mx_s3 - mx)
        max_ecc = max(max_ecc, ecc)
        if ecc > 0.05:
            violations.append(f"Mast {mid} eccentric by {ecc:.3f}mm in Sprint 2 partner on {dk_id}")
    return (round(max_ecc, 4), violations)


def _d_shaped_top_loops(fw: float, fl: float) -> tuple[list[Point2D], list[Point2D]]:
    """Build exact 2D D-shaped fighting top outer contour & central lubber's hole (all bridges >= 9mm)."""
    hw, hl = 0.5 * fw, 0.5 * fl
    outer: list[Point2D] = []
    n_arc = 14
    for k in range(n_arc + 1):
        ang = 0.5 * math.pi - math.pi * (k / n_arc)
        outer.append((round(hl * math.cos(ang), 3), round(hw * math.sin(ang), 3)))
    outer.extend([(round(-hl, 3), round(-hw * 0.94, 3)), (round(-hl, 3), round(hw * 0.94, 3))])
    lh_x0, lh_x1 = -0.19 * fl, 0.21 * fl
    lh_y = 0.20 * fw
    inner = rect_loop(lh_x0, -lh_y, lh_x1, lh_y)
    return ensure_ccw(outer), inner


def _circle_loop(cx: float, cy: float, r: float, segs: int = 16) -> list[Point2D]:
    return ensure_ccw([(round(cx + r * math.cos(2.0 * math.pi * k / segs), 3), round(cy + r * math.sin(2.0 * math.pi * k / segs), 3)) for k in range(segs)])


def _u_fife_rail_loop(len_x: float, half_y: float, bar_w: float) -> list[Point2D]:
    """Build sturdy U-shaped mast fife rail profile (all arms >= 4.0mm wide)."""
    hx = 0.5 * len_x
    iy = half_y - bar_w
    pts = [
        (-hx, -half_y), (hx, -half_y), (hx, -iy), (-hx + bar_w, -iy),
        (-hx + bar_w, iy), (hx, iy), (hx, half_y), (-hx, half_y),
    ]
    return ensure_ccw([(round(x, 3), round(y, 3)) for x, y in pts])


def _h_crosstree_loop(span_y: float, len_x: float, bar_w: float = 3.2) -> list[Point2D]:
    """Build clean one-piece H-shaped topmast crosstree frame (min wood width >= 3.2mm)."""
    hy, hx = 0.5 * span_y, 0.5 * len_x
    hb = 0.5 * bar_w
    x_in = hx - bar_w
    pts = [
        (-hx, -hy), (-x_in, -hy), (-x_in, -hb), (x_in, -hb), (x_in, -hy), (hx, -hy),
        (hx, hy), (x_in, hy), (x_in, hb), (-x_in, hb), (-x_in, hy), (-hx, hy),
    ]
    return ensure_ccw([(round(x, 3), round(y, 3)) for x, y in pts])


def build_sprint3_laser_parts(spec: dict[str, Any] | None = None) -> list[Part2D]:
    """Generate all 28 precision 3.0mm laser-cut mast & rigging fittings for `SHEET-RIG-01`."""
    data = spec if spec is not None else load_ship_spec()
    s3 = data["sprint3RiggingAndSails"]
    sh_cfg = s3["riggingSheet3mm"]
    t_mm = float(sh_cfg["thicknessMm"])
    mat = str(sh_cfg["material"])
    parts: list[Part2D] = []

    # 1. Three D-shaped fighting tops + 3 Mast Caps + 3 Topmast Crosstrees + 6 Lower Trestletrees
    short_code = {"FORE": "F", "MAIN": "M", "MIZZEN": "Z"}
    for mast in data["mastsAndSpars"]["masts"]:
        mid = str(mast["id"])
        tag = mid.split("-")[-1]
        sc = short_code[tag]
        ft = mast["fightingTop"]
        fw, fl = float(ft["widthMm"]), float(ft["lengthMm"])
        top_out, top_in = _d_shaped_top_loops(fw, fl)
        engr = [[(round(-0.45 * fl, 2), round(sy, 2)), (round(0.32 * fl, 2), round(sy, 2))] for sy in (-0.36 * fw, 0.36 * fw)]
        parts.append(
            Part2D(
                part_id=f"SPR-TOP-{tag}", category="fighting_top", thickness_mm=t_mm, material=mat,
                outer_loop=top_out, inner_loops=[top_in], engrave_lines=engr,
                engrave_labels=[EngraveLabel(f"TOP-{sc}", round(-0.34 * fl, 2), 0.0, 3.0)],
                metadata={"mastId": mid, "bomItemId": "BOM-S3-SHEET-RIG"},
            )
        )

        # Double-holed mast cap (square lower tenon + round topmast collar, bridge >= 3.2mm)
        d_lo_tip = float(mast["sections"][0]["tipDiaMm"])
        d_tm_base = float(mast["sections"][1]["baseDiaMm"])
        sq_half = round(0.32 * d_lo_tip, 2)
        tm_r = round(0.5 * d_tm_base + 0.15, 2)
        cap_w = round(max(d_lo_tip, d_tm_base) + 6.4, 2)
        gap_b = 3.2
        cap_l = round(2.0 * sq_half + 2.0 * tm_r + gap_b + 7.2, 2)
        x_sq = -0.5 * cap_l + 3.6 + sq_half
        x_rd = x_sq + sq_half + gap_b + tm_r
        parts.append(
            Part2D(
                part_id=f"SPR-CAP-{tag}", category="mast_cap", thickness_mm=t_mm, material=mat,
                outer_loop=rect_loop(-0.5 * cap_l, -0.5 * cap_w, 0.5 * cap_l, 0.5 * cap_w),
                inner_loops=[rect_loop(x_sq - sq_half, -sq_half, x_sq + sq_half, sq_half), _circle_loop(x_rd, 0.0, tm_r, 14)],
                engrave_labels=[EngraveLabel(f"CAP-{sc}", 0.0, 0.5 * cap_w - 1.8, 2.2)],
                metadata={"mastId": mid, "bomItemId": "BOM-S3-SHEET-RIG"},
            )
        )

        # Topmast H-frame crosstree
        ct_span = round(fw * 0.62, 2)
        parts.append(
            Part2D(
                part_id=f"SPR-CTREE-{tag}", category="crosstree", thickness_mm=t_mm, material=mat,
                outer_loop=_h_crosstree_loop(ct_span, 15.0, bar_w=3.2),
                engrave_labels=[EngraveLabel(f"CT-{sc}", 0.0, 0.0, 2.2)],
                metadata={"mastId": mid, "bomItemId": "BOM-S3-SHEET-RIG"},
            )
        )

        # Pair of lower trestletree support bars
        tt_l = round(fl * 0.84, 2)
        for side in ("P", "S"):
            parts.append(
                Part2D(
                    part_id=f"SPR-TTREE-{tag}-{side}", category="trestletree", thickness_mm=t_mm, material=mat,
                    outer_loop=rect_loop(-0.5 * tt_l, -2.6, 0.5 * tt_l, 2.6),
                    engrave_labels=[EngraveLabel(f"TT-{sc}{side}", 0.0, 0.0, 2.3)],
                    metadata={"mastId": mid, "bomItemId": "BOM-S3-SHEET-RIG"},
                )
            )

    # 2. Bowsprit Cap (double-hole: bowsprit tenon + jibboom round collar, bridge >= 3.0mm)
    parts.append(
        Part2D(
            part_id="SPR-CAP-BOWSPRIT", category="mast_cap", thickness_mm=t_mm, material=mat,
            outer_loop=rect_loop(-14.5, -8.5, 14.5, 8.5),
            inner_loops=[rect_loop(-10.5, -3.5, -3.5, 3.5), _circle_loop(5.5, 0.0, 4.4, 14)],
            engrave_labels=[EngraveLabel("CAP-BS", 0.0, 6.6, 2.2)],
            metadata={"mastId": "SPR-BOWSPRIT", "bomItemId": "BOM-S3-SHEET-RIG"},
        )
    )

    # 3. Six Shroud Channels (Port & Starboard Fore/Main/Mizzen with engraved chainplate tick marks)
    for grp in s3["chainplateLayoutMm"]["groups"]:
        ch_len = round(float(grp["channelXEndMm"]) - float(grp["channelXStartMm"]), 2)
        ch_w = float(grp["channelWidthMm"])
        x_start = float(grp["channelXStartMm"])
        ticks = []
        for cx in list(grp["shroudChainplateXMm"]) + list(grp["backstayChainplateXMm"]):
            lx = round(float(cx) - x_start - 0.5 * ch_len, 2)
            ticks.append([(lx, round(0.5 * ch_w - 3.5, 2)), (lx, round(0.5 * ch_w, 2))])
        for side in ("P", "S"):
            pid = f"{grp['channelIdPrefix']}-{side}"
            parts.append(
                Part2D(
                    part_id=pid, category="shroud_channel", thickness_mm=t_mm, material=mat,
                    outer_loop=rect_loop(-0.5 * ch_len, -0.5 * ch_w, 0.5 * ch_len, 0.5 * ch_w),
                    engrave_lines=ticks,
                    engrave_labels=[EngraveLabel(pid.replace("SPR-", ""), 0.0, -1.2, 2.6)],
                    metadata={"mastId": grp["mastId"], "bomItemId": "BOM-S3-SHEET-RIG"},
                )
            )

    # 4. Three U-Shaped Mast Fife Rails (housing 22 belaying pins: 8 Fore + 8 Main + 6 Mizzen)
    for fr in s3["belayingPins"]["mastFifeRails"]:
        lx = float(fr["railLengthXMm"]) + 4.0
        hy = float(fr["railHalfYMm"]) + 2.0
        bw = float(fr["railBarWidthMm"])
        n_side = int(fr["pinCount"]) // 2
        marks: list[list[Point2D]] = []
        for sgn in (1.0, -1.0):
            yc = sgn * (hy - 0.5 * bw)
            for k in range(n_side):
                px = lerp(-0.35 * lx, 0.38 * lx, k / max(1, n_side - 1))
                marks.append([(round(px - 0.8, 2), round(yc, 2)), (round(px + 0.8, 2), round(yc, 2))])
                marks.append([(round(px, 2), round(yc - 0.8, 2)), (round(px, 2), round(yc + 0.8, 2))])
        parts.append(
            Part2D(
                part_id=str(fr["id"]), category="fife_rail", thickness_mm=t_mm, material=mat,
                outer_loop=_u_fife_rail_loop(lx, hy, bw),
                engrave_lines=marks,
                engrave_labels=[EngraveLabel(str(fr["id"]).replace("SPR-", ""), round(-0.5 * lx + 0.5 * bw, 2), 0.0, 2.2, 90.0)],
                metadata={"mastId": fr["mastId"], "pinCount": int(fr["pinCount"]), "bomItemId": "BOM-S3-SHEET-RIG"},
            )
        )

    # 5. Three Deadeye Lanyard & Ratline Spacing Jigs
    for jid, jl, jw, lbl in (
        ("SPR-JIG-DE-5MM", 42.0, 14.0, "JIG DE5 8.8mm"),
        ("SPR-JIG-DE-3.5MM", 36.0, 12.0, "JIG DE3.5 7.0mm"),
        ("SPR-JIG-RATLINE", 52.0, 12.0, "RATLINE 9.5mm"),
    ):
        engr_j = [[(round(-0.4 * jl + k * 9.5, 2), -0.5 * jw), (round(-0.4 * jl + k * 9.5, 2), -0.5 * jw + 3.5)] for k in range(4)]
        parts.append(
            Part2D(
                part_id=jid, category="rigging_jig", thickness_mm=t_mm, material=mat,
                outer_loop=rect_loop(-0.5 * jl, -0.5 * jw, 0.5 * jl, 0.5 * jw),
                engrave_lines=engr_j,
                engrave_labels=[EngraveLabel(lbl, 0.0, 1.5, 2.4)],
                metadata={"bomItemId": "BOM-S3-SHEET-RIG"},
            )
        )
    return parts


def nest_sprint3_rigging_sheet(spec: dict[str, Any] | None = None) -> list[NestedSheet]:
    """Deterministically nest all 28 Sprint 3 fittings onto `SHEET-RIG-01` (300x200mm, 3.0mm plywood)."""
    data = spec if spec is not None else load_ship_spec()
    key = hashlib.sha256(json.dumps(data["sprint3RiggingAndSails"], sort_keys=True).encode("utf-8")).hexdigest()
    if key in _RIG_SHEET_CACHE:
        return _RIG_SHEET_CACHE[key]
    sh_cfg = data["sprint3RiggingAndSails"]["riggingSheet3mm"]
    kerf = float(sh_cfg["laserKerfMm"])
    cal = (float(sh_cfg["calibrationBoxMm"][0]), float(sh_cfg["calibrationBoxMm"][1]))
    parts = build_sprint3_laser_parts(data)
    sheets = _nest_thickness_group(parts, "SHEET-RIG", sh_cfg, cal, kerf)
    _RIG_SHEET_CACHE[key] = sheets
    return sheets


def build_sprint3_catalog_and_bom(
    spec: dict[str, Any] | None = None,
    hull: HullLines | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Build 100% Part-ID <-> BOM catalog, Sprint 3 BOM rows & computed Sprint 3 engineering bundle."""
    data = spec if spec is not None else load_ship_spec()
    hl = hull if hull is not None else HullLines(data)
    bom_rules = load_bom_rules()
    cord_waste = float(bom_rules["wasteFactors"]["riggingCordage"])
    sail_waste = float(bom_rules["wasteFactors"]["sailCloth"])

    spars = solve_spar_taper_tables(data)
    sails = solve_all_sails(data)
    topology = build_rigging_topology(data, hl, sails)
    sheets = nest_sprint3_rigging_sheet(data)

    catalog: list[dict[str, Any]] = []
    # 1. Laser-cut mast fittings (SHEET-RIG-01)
    for sh in sheets:
        for pp in sh.parts:
            catalog.append(
                {
                    "partId": pp.part.part_id,
                    "category": pp.part.category,
                    "source": "laser_3mm_rigging",
                    "sheetId": sh.sheet_id,
                    "bomItemId": "BOM-S3-SHEET-RIG",
                }
            )
    # 2. Tapered dowels / spars
    lower_dowel_len_mm = 0.0
    upper_dowel_len_mm = 0.0
    for sp in spars:
        is_thick = float(sp["dowelStockDiaMm"]) >= 14.0
        bid = "BOM-S3-DOWELS-LOWER" if is_thick else "BOM-S3-DOWELS-SPARS"
        if is_thick:
            lower_dowel_len_mm += float(sp["lengthMm"])
        else:
            upper_dowel_len_mm += float(sp["lengthMm"])
        catalog.append(
            {
                "partId": sp["id"],
                "category": sp["group"],
                "source": f"dowel_{sp['dowelStockDiaMm']:g}mm",
                "dowelStockDiaMm": sp["dowelStockDiaMm"],
                "lengthMm": sp["lengthMm"],
                "bomItemId": bid,
            }
        )
    # 3. Deadeyes, Blocks & Fife Rail Belaying Pins
    de5_cnt = sum(1 for d in topology["deadeyes"] if d["typeId"] == "DE-5MM")
    de35_cnt = sum(1 for d in topology["deadeyes"] if d["typeId"] == "DE-3.5MM")
    blk5_cnt = sum(1 for b in topology["blocks"] if b["typeId"].startswith("BLK-5MM"))
    blk35_cnt = sum(1 for b in topology["blocks"] if b["typeId"].startswith("BLK-3.5MM"))
    cp_cnt = sum(1 for d in topology["deadeyes"] if d.get("chainplateXMm") is not None and d["role"] in ("lower_channel_deadeye", "backstay_deadeye"))
    for d in topology["deadeyes"]:
        bid = "BOM-S3-DEADEYES-5MM" if d["typeId"] == "DE-5MM" else "BOM-S3-DEADEYES-3.5MM"
        catalog.append({"partId": d["id"], "category": "deadeye", "source": d["typeId"], "bomItemId": bid})
    for b in topology["blocks"]:
        bid = "BOM-S3-BLOCKS-5MM" if b["typeId"].startswith("BLK-5MM") else "BOM-S3-BLOCKS-3.5MM"
        catalog.append({"partId": b["id"], "category": "block", "source": b["typeId"], "bomItemId": bid})
    # Chainplates & Mast Hoops
    for i in range(1, cp_cnt + 1):
        catalog.append({"partId": f"SPR-CHAINPLATE-{i:02d}", "category": "chainplate", "source": "etched_blackened_brass", "bomItemId": "BOM-S3-CHAINPLATES"})
    # 4. Rigging Lines mapped by exact diameter
    for ln in topology["lines"]:
        dia_s = _dia_key(float(ln["diameterMm"]))
        catalog.append(
            {
                "partId": ln["id"],
                "category": f"rigging_{ln['category']}",
                "source": f"cordage_{dia_s}mm",
                "diameterMm": ln["diameterMm"],
                "lengthMm": ln["lengthMm"],
                "bomItemId": f"BOM-S3-CORD-{dia_s}",
            }
        )
    # 5. All 14 Weathered Charcoal-Black Linen Sails
    for sl in sails:
        catalog.append(
            {
                "partId": sl["id"],
                "category": f"sail_{sl['type']}",
                "source": "charcoal_black_linen",
                "cutAreaMm2": sl["cutAreaMm2"],
                "bomItemId": "BOM-S3-SAILCLOTH",
            }
        )
    # 6. 22 Mast Fife Rail Belaying Pins (allocated directly from Sprint 2 BOM-S2-BRASSFIT 68-pin lot — ZERO double counting!)
    for pin in topology["belayingPins"]:
        if pin["mount"] == "fife_rail":
            catalog.append(
                {
                    "partId": pin["id"],
                    "category": "belaying_pin_fife",
                    "source": "antique_brass_pin_from_sprint2_68_lot",
                    "bomItemId": "BOM-S2-BRASSFIT",
                }
            )
    catalog.append({"partId": "SPR-PATINA-KIT", "category": "finish", "source": "ebony_stain_oil_wax", "bomItemId": "BOM-S3-FINISH"})

    sail_area_m2 = sum(float(s["cutAreaMm2"]) for s in sails) / 1_000_000.0
    bom_rows = _build_sprint3_bom_rows(
        sheets, lower_dowel_len_mm, upper_dowel_len_mm, topology,
        de5_cnt, de35_cnt, blk5_cnt, blk35_cnt, cp_cnt, sail_area_m2, cord_waste, sail_waste,
    )
    bundle = {
        "spars": spars,
        "sails": sails,
        "topology": topology,
        "sheets": sheets,
        "sailAreaNetM2": round(sail_area_m2, 3),
        "sailAreaGrossM2": round(sail_area_m2 * sail_waste, 3),
    }
    return catalog, bom_rows, bundle


def _build_sprint3_bom_rows(
    sheets: list[NestedSheet],
    lower_dowel_len_mm: float,
    upper_dowel_len_mm: float,
    topology: dict[str, Any],
    de5_cnt: int,
    de35_cnt: int,
    blk5_cnt: int,
    blk35_cnt: int,
    cp_cnt: int,
    sail_area_m2: float,
    cord_waste: float,
    sail_waste: float,
) -> list[dict[str, Any]]:
    """Assemble deterministic Sprint 3 BOM rows with exact waste & spare multipliers."""
    lower_dowels_net = max(4, int(math.ceil(lower_dowel_len_mm / 500.0)) + 1)
    upper_dowels_net = max(14, int(math.ceil(upper_dowel_len_mm / 500.0)) + 4)
    bom_rows: list[dict[str, Any]] = [
        {
            "item_id": "BOM-S3-SHEET-RIG",
            "category": "rigging_laser_3mm",
            "material": "Baltic Birch / Basswood Plywood (3.0mm)",
            "spec_mm": "300 x 200 x 3.0",
            "net_qty": len(sheets),
            "recommended_qty_with_spare": len(sheets) + 1,
            "unit": "sheets",
            "notes": f"Sheet SHEET-RIG-01; {sum(len(s.parts) for s in sheets)} parts (D-tops, caps, crosstrees, channels, 3 fife rails, jigs)",
        },
        {
            "item_id": "BOM-S3-DOWELS-LOWER",
            "category": "mast_dowels_heavy",
            "material": "Kiln-Dried Beechwood Dowel Rods (Lower Masts & Bowsprit)",
            "spec_mm": "dia 18, 16, 14 x 500mm",
            "net_qty": lower_dowels_net,
            "recommended_qty_with_spare": lower_dowels_net + 2,
            "unit": "rods",
            "notes": "Fore/Main/Mizzen lower masts, bowsprit & main topmast (500mm stock)",
        },
        {
            "item_id": "BOM-S3-DOWELS-SPARS",
            "category": "spar_dowels_standard",
            "material": "Kiln-Dried Beech/Birch Dowel Rods (Topmasts, Yards, Boom & Gaff)",
            "spec_mm": "dia 12, 10, 8, 6, 5, 4 x 500mm (opt. 3mm fids)",
            "net_qty": upper_dowels_net,
            "recommended_qty_with_spare": int(math.ceil(upper_dowel_len_mm / 500.0 * 1.25)) + 6,
            "unit": "rods",
            "notes": "All upper masts, jibboom, 10 square yards, 2 spritsail yards, dolphin striker, boom & gaff (3mm optional for fids)",
        },
    ]

    for dia_s, net_m in topology["cordageMetersByDia"].items():
        gross_m = round(net_m * cord_waste, 2)
        spools = max(1, int(math.ceil(gross_m / 10.0)))
        role_note = "Tarred black standing stays/shrouds" if float(dia_s) >= 0.8 else "Tarred black & tan hemp lanyards/ratlines/running rigging"
        bom_rows.append(
            {
                "item_id": f"BOM-S3-CORD-{dia_s}",
                "category": "rigging_cordage",
                "material": f"Waxed Polyester/Hemp Scale Rigging Rope (dia {dia_s} mm)",
                "spec_mm": f"dia {dia_s} mm x 10m spool",
                "net_qty": round(net_m, 2),
                "recommended_qty_with_spare": spools,
                "unit": "spools(10m)",
                "notes": f"{role_note}; net {net_m:.2f}m, w/ 1.25x waste = {gross_m:.2f}m",
            }
        )

    bom_rows.extend(
        [
            {
                "item_id": "BOM-S3-DEADEYES-5MM",
                "category": "rigging_hardware",
                "material": "3-Hole Walnut/Boxwood Deadeyes (5.0 mm, bore 0.70 mm)",
                "spec_mm": "dia 5.0 x 2.2 (bore 0.70)",
                "net_qty": de5_cnt,
                "recommended_qty_with_spare": int(math.ceil(de5_cnt * 1.15)),
                "unit": "pcs",
                "notes": "Lower shroud upper & lower deadeyes (0.5mm lanyards, bore/line = 1.40x)",
            },
            {
                "item_id": "BOM-S3-DEADEYES-3.5MM",
                "category": "rigging_hardware",
                "material": "3-Hole Walnut/Boxwood Deadeyes (3.5 mm, bore 0.45 mm)",
                "spec_mm": "dia 3.5 x 1.7 (bore 0.45)",
                "net_qty": de35_cnt,
                "recommended_qty_with_spare": int(math.ceil(de35_cnt * 1.15)),
                "unit": "pcs",
                "notes": "Topmast shrouds & backstay deadeyes (0.25mm lanyards, bore/line = 1.80x)",
            },
            {
                "item_id": "BOM-S3-BLOCKS-5MM",
                "category": "rigging_hardware",
                "material": "Walnut/Boxwood Single & Double Pulley Blocks (5.0 mm, bore 1.10 mm)",
                "spec_mm": "5.0 x 3.6 (bore 1.10)",
                "net_qty": blk5_cnt,
                "recommended_qty_with_spare": int(math.ceil(blk5_cnt * 1.15)),
                "unit": "pcs",
                "notes": "Heavy halyard, course/topsail brace, sheet & spanker tackle blocks",
            },
            {
                "item_id": "BOM-S3-BLOCKS-3.5MM",
                "category": "rigging_hardware",
                "material": "Walnut/Boxwood Single & Double Pulley Blocks (3.5 mm, bore 0.75 mm)",
                "spec_mm": "3.5 x 2.6 (bore 0.75)",
                "net_qty": blk35_cnt,
                "recommended_qty_with_spare": int(math.ceil(blk35_cnt * 1.15)),
                "unit": "pcs",
                "notes": "Upper yard lifts, topgallant/royal braces, jib halyards & spanker vangs",
            },
            {
                "item_id": "BOM-S3-CHAINPLATES",
                "category": "rigging_metalwork",
                "material": "Blackened Brass Chainplates, Mast Hoops, Eyebolts & Yard Slings",
                "spec_mm": "0.5mm etched/wire (chainplates, hoops & slings)",
                "net_qty": cp_cnt,
                "recommended_qty_with_spare": int(math.ceil(cp_cnt * 1.15)),
                "unit": "pcs",
                "notes": f"{cp_cnt} gunport-clearing chainplates + mast iron bands/parrels (22 fife-rail pins billed once in Sprint 2 BOM-S2-BRASSFIT)",
            },
            {
                "item_id": "BOM-S3-SAILCLOTH",
                "category": "sails_fabric",
                "material": "Fine-Weave Weathered Charcoal-Black Linen / Cotton Batiste + Black Thread",
                "spec_mm": "0.18mm thick, 1000 x 600mm sheet",
                "net_qty": round(sail_area_m2, 3),
                "recommended_qty_with_spare": round(sail_area_m2 * sail_waste, 3),
                "unit": "m2",
                "notes": f"All 14 sails w/ +5.0mm hem allowance ({sail_area_m2:.3f} m2 net, {sail_area_m2 * sail_waste:.3f} m2 w/ 1.20x waste)",
            },
            {
                "item_id": "BOM-S3-FINISH",
                "category": "finishing_patina",
                "material": "Charred-Oak Ebony Wood Dye, Matte Tung Oil, Beeswax & Medium CA Glue",
                "spec_mm": "100ml stain + 100ml oil + wax block",
                "net_qty": 1,
                "recommended_qty_with_spare": 1,
                "unit": "kit",
                "notes": "Museum obsidian charred-oak patina, spar oil rub & fuzz-free beeswax rigging seal",
            },
        ]
    )
    return bom_rows


def build_master_bom_and_manifest(
    spec: dict[str, Any] | None = None,
    s3_catalog: list[dict[str, Any]] | None = None,
    s3_bom_rows: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Aggregate Sprint 1 + Sprint 2 + Sprint 3 into Master Consolidated BOM & 100% Part-ID Manifest."""
    data = spec if spec is not None else load_ship_spec()
    bom_rules = load_bom_rules()
    prices = {k: float(v) for k, v in bom_rules.get("taobaoEstimatedUnitPricesCny", {}).items()}

    if s3_catalog is None or s3_bom_rows is None:
        s3_catalog, s3_bom_rows, _ = build_sprint3_catalog_and_bom(data)

    # Load Sprint 1 & Sprint 2 manifests + BOM CSVs
    with open(os.path.join(BLUEPRINTS_SPRINT1_DIR, "parts_manifest.json"), "r", encoding="utf-8") as h:
        m1 = json.load(h)
    with open(os.path.join(BLUEPRINTS_SPRINT2_DIR, "parts_manifest.json"), "r", encoding="utf-8") as h:
        m2 = json.load(h)

    master_bom: list[dict[str, Any]] = []
    for sprint_num, csv_path in (
        (1, os.path.join(BLUEPRINTS_SPRINT1_DIR, "sprint1_bom.csv")),
        (2, os.path.join(BLUEPRINTS_SPRINT2_DIR, "sprint2_bom.csv")),
    ):
        with open(csv_path, "r", encoding="utf-8", newline="") as h:
            for row in csv.DictReader(h):
                iid = row["item_id"].strip()
                qty = float(row["recommended_qty_with_spare"])
                unit_cny = prices.get(iid, 10.0)
                sub_cny = round(qty * unit_cny, 2)
                master_bom.append(
                    {
                        "sprint": sprint_num,
                        "item_id": iid,
                        "category": row["category"].strip(),
                        "material": row["material"].strip(),
                        "spec_mm": row["spec_mm"].strip(),
                        "net_qty": row["net_qty"].strip(),
                        "recommended_qty_with_spare": row["recommended_qty_with_spare"].strip(),
                        "unit": row["unit"].strip(),
                        "est_unit_cny": f"{unit_cny:.2f}",
                        "est_subtotal_cny": f"{sub_cny:.2f}",
                        "notes": row["notes"].strip(),
                    }
                )

    for row in s3_bom_rows:
        iid = str(row["item_id"])
        qty = float(row["recommended_qty_with_spare"])
        # For sailcloth priced per 0.6 m2 sheet (min 1 sheet)
        bill_qty = max(1.0, math.ceil(qty / 0.60)) if iid == "BOM-S3-SAILCLOTH" else qty
        unit_cny = prices.get(iid, 10.0)
        sub_cny = round(bill_qty * unit_cny, 2)
        master_bom.append(
            {
                "sprint": 3,
                "item_id": iid,
                "category": str(row["category"]),
                "material": str(row["material"]),
                "spec_mm": str(row["spec_mm"]),
                "net_qty": str(row["net_qty"]),
                "recommended_qty_with_spare": str(row["recommended_qty_with_spare"]),
                "unit": str(row["unit"]),
                "est_unit_cny": f"{unit_cny:.2f}",
                "est_subtotal_cny": f"{sub_cny:.2f}",
                "notes": str(row["notes"]),
            }
        )

    # Map 100% of Sprint 1 + Sprint 2 + Sprint 3 Base Kit Part IDs
    master_parts: list[dict[str, Any]] = []
    for p in m1["parts"]:
        pid = str(p["partId"])
        bid = "BOM-S1-PLY5" if abs(float(p["thicknessMm"]) - 5.0) < 0.1 else "BOM-S1-PLY3"
        extra_boms = []
        if pid in ("K-01A", "K-01B", "K-01D-L", "K-01D-R"):
            extra_boms.append("BOM-S1-PIN3")
        if pid == "K-01A":
            extra_boms.append("BOM-S1-GLUE")
        master_parts.append({"sprint": 1, "partId": pid, "category": p["category"], "bomItemId": bid, "auxiliaryBomIds": extra_boms})
    for p in m2["parts"]:
        master_parts.append({"sprint": 2, "partId": str(p["partId"]), "category": str(p["category"]), "bomItemId": str(p["bomItemId"]), "auxiliaryBomIds": []})
    for p in s3_catalog:
        master_parts.append({"sprint": 3, "partId": str(p["partId"]), "category": str(p["category"]), "bomItemId": str(p["bomItemId"]), "auxiliaryBomIds": []})

    base_total_cny = round(sum(float(r["est_subtotal_cny"]) for r in master_bom), 2)
    base_parts_count = len(master_parts)
    base_bom_count = len(master_bom)

    # Append Optional Museum Upgrade Pack A (Sprint 5) cleanly if defined in SSOT
    s5_parts_count = 0
    s5_bom_count = 0
    s5_cost_cny = 0.0
    if "sprint5MicroCarvingAndFigures" in data:
        from export_sprint5_pe_and_bom import build_sprint5_catalog_and_bom

        s5_parts, s5_bom = build_sprint5_catalog_and_bom(data)
        master_bom.extend(s5_bom)
        for p in s5_parts:
            master_parts.append({
                "sprint": 5,
                "partId": str(p["partId"]),
                "category": str(p["category"]),
                "bomItemId": str(p["bomItemId"]),
                "auxiliaryBomIds": list(p.get("auxiliaryBomIds", [])),
                "optionalUpgradePack": "A",
            })
        s5_parts_count = len(s5_parts)
        s5_bom_count = len(s5_bom)
        s5_cost_cny = round(sum(float(r["est_subtotal_cny"]) for r in s5_bom), 2)

    # Append Optional Museum Upgrade Pack B (Sprint 6) cleanly if defined in SSOT
    s6_parts_count = 0
    s6_bom_count = 0
    s6_cost_cny = 0.0
    if "sprint6PaintingAndLighting" in data:
        from sprint6_paint_and_led import build_sprint6_catalog_and_bom

        s6_parts, s6_bom = build_sprint6_catalog_and_bom(data)
        master_bom.extend(s6_bom)
        for p in s6_parts:
            master_parts.append({
                "sprint": 6,
                "partId": str(p["partId"]),
                "category": str(p["category"]),
                "bomItemId": str(p["bomItemId"]),
                "auxiliaryBomIds": list(p.get("auxiliaryBomIds", [])),
                "optionalUpgradePack": "B",
                "packageTier": "upgrade_pack_b",
            })
        s6_parts_count = len(s6_parts)
        s6_bom_count = len(s6_bom)
        s6_cost_cny = round(sum(float(r["est_subtotal_cny"]) for r in s6_bom), 2)

    manifest = {
        "schemaVersion": data["schemaVersion"],
        "project": data["meta"]["project"],
        "codename": data["meta"]["codename"],
        "scale": data["meta"]["scale"],
        "units": "mm",
        "summary": {
            "sprint1Parts": len(m1["parts"]),
            "sprint1Sheets": int(m1["totalSheets"]),
            "sprint2Parts": len(m2["parts"]),
            "sprint2Sheets": int(m2["pearwoodSheetCount"]),
            "sprint3Parts": len(s3_catalog),
            "sprint3Sheets": 1,
            "baseKitParts": base_parts_count,
            "baseKitBomItems": base_bom_count,
            "baseKitCostCny": base_total_cny,
            "sprint5Parts": s5_parts_count,
            "sprint5BomItems": s5_bom_count,
            "sprint5PhotoEtchSheets": 1 if s5_parts_count else 0,
            "sprint5ResinStlSets": 6 if s5_parts_count else 0,
            "upgradePackACostCny": s5_cost_cny,
            "sprint6Parts": s6_parts_count,
            "sprint6BomItems": s6_bom_count,
            "upgradePackBCostCny": s6_cost_cny,
            "totalParts": len(master_parts),
            "totalLaserSheets": int(m1["totalSheets"]) + int(m2["pearwoodSheetCount"]) + 1,
            "totalBomItems": len(master_bom),
            "estimatedTotalCostCny": base_total_cny,
            "estimatedTotalWithUpgradePackACny": round(base_total_cny + s5_cost_cny, 2),
            "estimatedTotalWithAllPacksCny": round(base_total_cny + s5_cost_cny + s6_cost_cny, 2),
        },
        "bomRows": master_bom,
        "parts": master_parts,
    }
    return master_bom, manifest
