"""
Pure-Python Sprint 2 Planking Solver, 1mm Pearwood Laser-Cut Detail Parts Engine,
Fast 300x200mm Nesting Engine, and 100% Part-ID <-> BOM Catalog Builder.

All physical quantities are strictly in millimeters (mm) sourced from
`shared/ship_spec.json` and `specs/bom_rules.json`.

This module MUST NOT import `bpy` or `bmesh`.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from blueprint_nesting import (
    HEADER_STRIP_MM,
    NestedSheet,
    PlacedPart,
    _build_seg_table,
    _fits_on_sheet_at,
    _make_placed_part,
    rotate_point,
)
from hull_lines import HullLines
from ship_spec import deck_z_at_mm, lerp, load_bom_rules, load_ship_spec
from skeleton_parts import (
    EngraveLabel,
    Part2D,
    Point2D,
    bbox_of_points,
    ensure_ccw,
    polygon_signed_area,
    rect_loop,
)

_SPRINT2_NEST_CACHE: dict[str, list[NestedSheet]] = {}


def get_sprint2_ordnance_ports(spec: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return `(lower_ports, upper_ports)` applying Sprint 2 GUN-U3 chainplate polish."""
    ordn = spec["decksAndOrdnance"]["ordnance"]
    lower = [dict(p) for p in ordn["lowerDeckPorts"]]
    upper = [dict(p) for p in ordn["upperDeckPorts"]]
    u3_cfg = spec["sprint2HullAndFittings"]["ordnanceRefinementMm"]["gunU3ChainplatePolish"]
    u3_x = float(u3_cfg["sprint2RefinedXMm"])
    for p in upper:
        if p["id"] == u3_cfg["portId"]:
            p["xMm"] = u3_x
    return lower, upper


def _station_girth_mm(hull: HullLines, x_mm: float, radial_offset_mm: float = 0.0) -> float:
    """Compute half-hull arc length from keel rabbet to gunwale sheer at `x_mm`."""
    prof = hull.section_profile(x_mm, num_samples=80, include_centerline_bottom=False)
    total = 0.0
    for i in range(len(prof) - 1):
        total += math.hypot(prof[i + 1][0] - prof[i][0], prof[i + 1][1] - prof[i][1])
    # Mild inward offset slightly reduces girth along curved bilge
    return max(40.0, total + 1.35 * radial_offset_mm)


def _active_strakes_at_station(
    st_idx: int,
    mid_strakes: int,
    bow_drops: int,
    aft_stealers: int,
) -> tuple[int, int, int]:
    """Return `(active_count, bow_drop_count, aft_stealer_count)` for station index `0..16`."""
    # Station 0 = BH-01 (bow), Station 16 = BH-17 (stern)
    if st_idx == 0:
        drops = bow_drops
    elif st_idx == 1:
        drops = bow_drops // 2
    else:
        drops = 0

    if st_idx in (12, 13, 14, 15):
        stealers = aft_stealers
    elif st_idx in (11, 16):
        stealers = max(1, aft_stealers // 2)
    else:
        stealers = 0
    return (mid_strakes - drops + stealers, drops, stealers)


def solve_hull_planking(spec: dict[str, Any] | None = None, hull: HullLines | None = None) -> dict[str, Any]:
    """Solve first & second hull planking tapers, stealers/drops, 4-butt shift, and strip BOM."""
    data = spec if spec is not None else load_ship_spec()
    hl = hull if hull is not None else HullLines(data)
    bom = load_bom_rules()
    plk_cfg = data["sprint2HullAndFittings"]["doubleHullPlankingMm"]
    stations = data["hullLines"]["stations"]
    station_xs = [float(s["xMm"]) for s in stations]
    station_ids = [str(s["id"]) for s in stations]
    hull_len_arc = float(data["principalDimensionsMm"]["hullLength"]) * 1.045

    results: dict[str, Any] = {}
    for layer_key, waste_key in (("firstPlanking", "firstPlankingStrips"), ("secondPlanking", "secondPlankingStrips")):
        cfg = plk_cfg[layer_key]
        nom_w = float(cfg["nominalWidthMm"])
        garb_w = float(cfg["garboardWidthMm"])
        mid_n = int(cfg["midshipsStrakesPerSide"])
        bow_drops = int(cfg["bowDropStrakesPerSide"])
        aft_stealers = int(cfg["aftStealerStrakesPerSide"])
        mid_off = 0.5 * (float(cfg["innerOffsetMm"]) + float(cfg["outerOffsetMm"]))
        waste = float(bom["wasteFactors"][waste_key])
        stock_len = float(cfg["stockLengthMm"])

        station_rows: list[dict[str, Any]] = []
        min_w = 1e9
        max_w = 0.0
        for idx, st in enumerate(stations):
            x_mm = float(st["xMm"])
            girth = _station_girth_mm(hl, x_mm, mid_off)
            n_act, n_drop, n_steal = _active_strakes_at_station(idx, mid_n, bow_drops, aft_stealers)
            garb_local = min(garb_w, max(float(cfg["minWidthMm"]), garb_w * (girth / 220.0)))
            rem_girth = max(10.0, girth - garb_local)
            plank_w = rem_girth / max(1, n_act - 1)
            min_w = min(min_w, plank_w, garb_local)
            max_w = max(max_w, plank_w)
            station_rows.append(
                {
                    "stationId": st["id"],
                    "xMm": x_mm,
                    "girthMm": round(girth, 2),
                    "activeStrakesPerSide": n_act,
                    "bowDrops": n_drop,
                    "aftStealers": n_steal,
                    "garboardWidthMm": round(garb_local, 3),
                    "taperedStrakeWidthMm": round(plank_w, 3),
                }
            )

        # Total linear meters for BOTH sides (port + starboard), accounting for midship + aft stealers
        eff_strakes_per_side = mid_n + 0.45 * aft_stealers - 0.12 * bow_drops
        net_linear_m = round(2.0 * eff_strakes_per_side * hull_len_arc / 1000.0, 2)
        gross_linear_m = round(net_linear_m * waste, 2)
        net_strips = int(math.ceil(net_linear_m / (stock_len / 1000.0)))
        gross_strips = int(math.ceil(gross_linear_m / (stock_len / 1000.0)))

        layer_out: dict[str, Any] = {
            "thicknessMm": float(cfg["thicknessMm"]),
            "nominalWidthMm": nom_w,
            "minAllowedWidthMm": float(cfg["minWidthMm"]),
            "computedMinWidthMm": round(min_w, 3),
            "computedMaxWidthMm": round(max_w, 3),
            "midshipsStrakesPerSide": mid_n,
            "bowDropStrakesPerSide": bow_drops,
            "aftStealerStrakesPerSide": aft_stealers,
            "netLinearMeters": net_linear_m,
            "grossLinearMeters": gross_linear_m,
            "wasteFactor": waste,
            "netStrips1000mm": net_strips,
            "recommendedStrips1000mm": gross_strips,
            "stations": station_rows,
        }

        if layer_key == "secondPlanking":
            pattern = [list(map(int, row)) for row in cfg["buttStationPatternIndices"]]
            strake_butts: list[dict[str, Any]] = []
            for s_idx in range(mid_n):
                cls = s_idx % len(pattern)
                butt_indices = pattern[cls]
                strake_butts.append(
                    {
                        "strakeIndex": s_idx + 1,
                        "strakeId": f"PLK-2-S{s_idx + 1:02d}",
                        "shiftClass": cls,
                        "buttStationIndices": butt_indices,
                        "buttStationIds": [station_ids[k] for k in butt_indices],
                        "buttXMm": [station_xs[k] for k in butt_indices],
                    }
                )
            layer_out["buttShiftRule"] = str(cfg["buttShiftRule"])
            layer_out["strakeButts"] = strake_butts
        results[layer_key] = layer_out

    # Rubbing wales linear stock (2 pairs x 2 sides = 4 strips)
    wales_cfg = plk_cfg["rubbingWales"]
    wale_len_m = round(len(wales_cfg) * 2.0 * hull_len_arc / 1000.0, 2)
    results["rubbingWales"] = {
        "countPerSide": len(wales_cfg),
        "netLinearMeters": wale_len_m,
        "recommendedStrips1000mm": int(math.ceil(wale_len_m * 1.15)),
        "wales": wales_cfg,
    }
    return results


def solve_deck_planking(spec: dict[str, Any] | None = None, hull: HullLines | None = None) -> dict[str, Any]:
    """Solve staggered-butt cambered deck planking across all 5 decks (4-butt beam-aligned shift)."""
    data = spec if spec is not None else load_ship_spec()
    hl = hull if hull is not None else HullLines(data)
    bom = load_bom_rules()
    dk_cfg = data["sprint2HullAndFittings"]["camberedDecksAndCutawayMm"]
    plank_w = float(dk_cfg["deckPlankWidthMm"])
    caulk_w = float(dk_cfg["caulkWidthMm"])
    pitch = plank_w + caulk_w
    king_w = float(dk_cfg["kingPlankWidthMm"])
    waterway_w = float(dk_cfg["waterwayWidthMm"])
    waste = float(bom["wasteFactors"]["deckPlankingStrips"])
    station_xs = sorted(float(s["xMm"]) for s in data["hullLines"]["stations"])
    beam_xs = sorted(float(x) for x in dk_cfg["removableCutaway"]["deckBeamXMm"])

    deck_reports: list[dict[str, Any]] = []
    total_net_linear_m = 0.0
    total_area_mm2 = 0.0

    for dk in data["decksAndOrdnance"]["decks"]:
        x0, x1 = float(dk["xStartMm"]), float(dk["xEndMm"])
        dk_id = str(dk["id"])
        # Support beams = bulkhead stations inside (x0+6, x1-6), augmented with cutaway beams on weather deck
        sup_xs = [x for x in station_xs if x0 + 6.0 < x < x1 - 6.0]
        if dk_id == "DK-02_weather_deck":
            for bx in beam_xs:
                if all(abs(bx - sx) > 4.0 for sx in sup_xs):
                    sup_xs.append(bx)
            sup_xs.sort()

        # Estimate area and max half-width by numerical integration
        n_steps = 24
        dx = (x1 - x0) / n_steps
        area = 0.0
        max_hb = 0.0
        for i in range(n_steps):
            xm = x0 + (i + 0.5) * dx
            zm = deck_z_at_mm(dk, xm)
            hb = max(8.0, hl.half_breadth_at(xm, zm) - 4.2)
            max_hb = max(max_hb, hb)
            area += 2.0 * hb * dx
        total_area_mm2 += area

        # Planks per side outside king plank and waterway margin
        usable_half = max(pitch, max_hb - 0.5 * king_w - waterway_w)
        planks_per_side = max(4, int(math.floor(usable_half / pitch)))

        # 4-butt shift pattern on support beam indices (guarantees >= 2 support stagger everywhere!)
        n_sup = len(sup_xs)
        strake_butts: list[dict[str, Any]] = []
        pattern_offsets = (0, 3, 1, 4)
        for s_idx in range(planks_per_side):
            off = pattern_offsets[s_idx % 4]
            if n_sup >= 6:
                b_idxs = [k for k in range(off, n_sup, 6)]
            elif n_sup >= 3:
                # For shorter forecastle/poop decks, alternate fore/aft beams separated by >= 2 supports
                b_idxs = [0] if (s_idx % 2 == 0) else [n_sup - 1]
            else:
                b_idxs = []
            strake_butts.append(
                {
                    "plankIndex": s_idx + 1,
                    "yCenterMm": round(0.5 * king_w + (s_idx + 0.5) * pitch, 2),
                    "buttSupportIndices": b_idxs,
                    "buttXMm": [sup_xs[k] for k in b_idxs],
                }
            )

        net_m = area / (pitch * 1000.0)
        total_net_linear_m += net_m
        deck_reports.append(
            {
                "deckId": dk_id,
                "xStartMm": x0,
                "xEndMm": x1,
                "areaMm2": round(area, 1),
                "maxHalfWidthMm": round(max_hb, 2),
                "planksPerSide": planks_per_side,
                "supportBeamsXMm": sup_xs,
                "netLinearMeters": round(net_m, 2),
                "strakeButts": strake_butts,
            }
        )

    gross_linear_m = round(total_net_linear_m * waste, 2)
    return {
        "plankThicknessMm": float(dk_cfg["deckPlankThicknessMm"]),
        "plankWidthMm": plank_w,
        "caulkWidthMm": caulk_w,
        "kingPlankWidthMm": king_w,
        "waterwayWidthMm": waterway_w,
        "buttShiftRule": str(dk_cfg["buttShiftRule"]),
        "totalAreaMm2": round(total_area_mm2, 1),
        "netLinearMeters": round(total_net_linear_m, 2),
        "grossLinearMeters": gross_linear_m,
        "wasteFactor": waste,
        "netStrips1000mm": int(math.ceil(total_net_linear_m)),
        "recommendedStrips1000mm": int(math.ceil(gross_linear_m)),
        "decks": deck_reports,
    }


def _stepped_carriage_cheek_loop(length_mm: float, height_mm: float, wheel_r: float) -> list[Point2D]:
    """Build authentic 3-step naval gun carriage side cheek profile with trunnion notch."""
    l_mm = length_mm
    h_mm = height_mm
    # Bottom edge sits cleanly above axle cutouts; stepped rear drops gracefully toward breech
    y_bot = 0.0
    h1 = h_mm
    h2 = round(h_mm * 0.78, 3)
    h3 = round(h_mm * 0.56, 3)
    x_tr0 = round(l_mm * 0.14, 3)
    x_tr1 = round(l_mm * 0.28, 3)
    tr_d = round(min(2.2, 0.20 * h_mm), 3)
    x_s1 = round(l_mm * 0.48, 3)
    x_s2 = round(l_mm * 0.74, 3)
    ax_h = round(min(2.0, 0.55 * wheel_r), 3)
    pts: list[Point2D] = [
        (0.0, y_bot),
        (round(l_mm * 0.18, 3), y_bot),
        (round(l_mm * 0.22, 3), ax_h),
        (round(l_mm * 0.78, 3), ax_h),
        (round(l_mm * 0.82, 3), y_bot),
        (l_mm, y_bot),
        (l_mm, h3),
        (x_s2, h3),
        (x_s2, h2),
        (x_s1, h2),
        (x_s1, h1),
        (x_tr1, h1),
        (x_tr1, round(h1 - tr_d, 3)),
        (x_tr0, round(h1 - tr_d, 3)),
        (x_tr0, h1),
        (0.0, h1),
    ]
    return ensure_ccw(pts)


def _build_carriage_and_gunport_pearwood_parts(spec: dict[str, Any]) -> list[Part2D]:
    """Build 56 stepped carriage cheeks, 28 transoms, 28 gunport frames, and 28 hinged lids (1mm pearwood)."""
    pw_cfg = spec["sprint2HullAndFittings"]["pearwoodSheet1mm"]
    thick = float(pw_cfg["thicknessMm"])
    mat = str(pw_cfg["material"])
    ordn_ref = spec["sprint2HullAndFittings"]["ordnanceRefinementMm"]
    port_sz = spec["decksAndOrdnance"]["ordnance"]["portSizeMm"]
    port_w, port_h = float(port_sz["width"]), float(port_sz["height"])
    lower_ports, upper_ports = get_sprint2_ordnance_ports(spec)

    parts: list[Part2D] = []
    groups = [
        ("L", lower_ports, ordn_ref["lowerCarriageMm"]),
        ("U", upper_ports, ordn_ref["upperCarriageMm"]),
    ]
    for tier, ports, car_cfg in groups:
        c_len = float(car_cfg["lengthMm"])
        c_wid = float(car_cfg["widthMm"])
        c_h = float(car_cfg["cheekHeightMm"])
        w_r = float(car_cfg["wheelRadiusMm"])
        cheek_poly = _stepped_carriage_cheek_loop(c_len, c_h, w_r)
        tr_w = round(c_wid - 2.0 * thick, 3)
        tr_h = round(max(5.5, c_h * 0.72), 3)
        transom_poly = rect_loop(0.0, 0.0, tr_w, tr_h)

        for idx, gp in enumerate(ports, start=1):
            for side in ("P", "S"):
                tag = f"{tier}{idx:02d}{side}"
                for lr in ("A", "B"):
                    pid = f"ORD-CHK-{tag}-{lr}"
                    parts.append(
                        Part2D(
                            part_id=pid,
                            category="ordnance_carriage",
                            thickness_mm=thick,
                            material=mat,
                            outer_loop=cheek_poly,
                            engrave_labels=[EngraveLabel(f"{tag}{lr}", 0.48 * c_len, 0.34 * c_h, 2.2)],
                            metadata={"gunId": gp["id"], "side": side, "tier": tier, "bomItemId": "BOM-S2-PEAR1"},
                        )
                    )
                tr_id = f"ORD-TRN-{tag}"
                parts.append(
                    Part2D(
                        part_id=tr_id,
                        category="ordnance_carriage",
                        thickness_mm=thick,
                        material=mat,
                        outer_loop=transom_poly,
                        engrave_labels=[EngraveLabel(f"T{tag}", 0.5 * tr_w, 0.5 * tr_h, 1.45)],
                        metadata={"gunId": gp["id"], "side": side, "tier": tier, "bomItemId": "BOM-S2-PEAR1"},
                    )
                )

                # Gunport coaming lining frame (2.0mm border wall around 16x15mm opening)
                wall = 2.0
                pf_outer = rect_loop(0.0, 0.0, port_w + 2.0 * wall, port_h + 2.0 * wall)
                pf_inner = rect_loop(wall, wall, wall + port_w, wall + port_h)
                parts.append(
                    Part2D(
                        part_id=f"ORD-PORT-{tag}",
                        category="ordnance_gunport",
                        thickness_mm=thick,
                        material=mat,
                        outer_loop=pf_outer,
                        inner_loops=[pf_inner],
                        engrave_labels=[EngraveLabel(f"P{tag}", 0.5 * (port_w + 2.0 * wall), 1.0, 1.5)],
                        metadata={"gunId": gp["id"], "side": side, "bomItemId": "BOM-S2-PEAR1"},
                    )
                )

                # Hinged gunport lid (16.4 x 15.4 mm with engraved twin strap hinge guides)
                lid_w, lid_h = port_w + 0.4, port_h + 0.4
                parts.append(
                    Part2D(
                        part_id=f"ORD-LID-{tag}",
                        category="ordnance_gunport",
                        thickness_mm=thick,
                        material=mat,
                        outer_loop=rect_loop(0.0, 0.0, lid_w, lid_h),
                        engrave_lines=[
                            [(0.28 * lid_w, 2.0), (0.28 * lid_w, lid_h - 1.5)],
                            [(0.72 * lid_w, 2.0), (0.72 * lid_w, lid_h - 1.5)],
                        ],
                        engrave_labels=[EngraveLabel(f"L{tag}", 0.5 * lid_w, 0.5 * lid_h, 2.2)],
                        metadata={"gunId": gp["id"], "side": side, "bomItemId": "BOM-S2-PEAR1"},
                    )
                )
    return parts


def _build_window_frame_part(
    part_id: str,
    width_mm: float,
    height_mm: float,
    pane_count: int,
    border_mm: float,
    mullion_mm: float,
    thick_mm: float,
    mat: str,
) -> Part2D:
    """Create a multi-bay recessed stern/quarter-gallery window frame with leaded muntin engraves."""
    outer = rect_loop(0.0, 0.0, width_mm, height_mm)
    usable_w = width_mm - 2.0 * border_mm - (pane_count - 1) * mullion_mm
    pane_w = usable_w / pane_count
    pane_h = height_mm - 2.0 * border_mm
    inners: list[list[Point2D]] = []
    engraves: list[list[Point2D]] = []
    for i in range(pane_count):
        px0 = border_mm + i * (pane_w + mullion_mm)
        px1 = px0 + pane_w
        inners.append(rect_loop(px0, border_mm, px1, border_mm + pane_h))
        # Engraved top arch scroll accent above each bay
        engraves.append([(px0, height_mm - 0.5 * border_mm), (px1, height_mm - 0.5 * border_mm)])
    return Part2D(
        part_id=part_id,
        category="stern_windows",
        thickness_mm=thick_mm,
        material=mat,
        outer_loop=outer,
        inner_loops=inners,
        engrave_lines=engraves,
        engrave_labels=[EngraveLabel(part_id, 0.5 * width_mm, 0.5 * border_mm, 1.8)],
        metadata={"paneCount": pane_count, "bomItemId": "BOM-S2-PEAR1"},
    )


def _build_stern_cutaway_and_furniture_pearwood_parts(spec: dict[str, Any], hull: HullLines) -> list[Part2D]:
    """Build stern/quarter window frames, cutaway coaming frame, 6 cambered beams, ladders, and hatches."""
    pw_cfg = spec["sprint2HullAndFittings"]["pearwoodSheet1mm"]
    thick = float(pw_cfg["thicknessMm"])
    mat = str(pw_cfg["material"])
    stn = spec["sternCastle"]
    cut = spec["sprint2HullAndFittings"]["camberedDecksAndCutawayMm"]["removableCutaway"]
    furn = spec["sprint2HullAndFittings"]["deckFurnitureMm"]
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_w = decks["DK-02_weather_deck"]

    parts: list[Part2D] = []

    # 1. Six stern & quarter gallery window frames
    lo_t, up_t = stn["galleryTiers"][0], stn["galleryTiers"][1]
    parts.append(_build_window_frame_part("STN-WIN-LO", 66.0, float(lo_t["windowHeightMm"]) + 4.0, int(lo_t["windowCount"]), 2.6, 2.2, thick, mat))
    parts.append(_build_window_frame_part("STN-WIN-UP", 62.0, float(up_t["windowHeightMm"]) + 4.0, int(up_t["windowCount"]), 2.6, 2.2, thick, mat))
    for side in ("P", "S"):
        parts.append(_build_window_frame_part(f"STN-WIN-QG{side}-LO", 44.0, 21.0, 3, 2.4, 2.2, thick, mat))
        parts.append(_build_window_frame_part(f"STN-WIN-QG{side}-UP", 42.0, 21.0, 3, 2.4, 2.2, thick, mat))

    # 2. Removable midships deck cutaway L-shaped coaming frame (DK-CUTAWAY-FRAME)
    x0, x1 = float(cut["xMinMm"]), float(cut["xMaxMm"])
    ys, ypf, ynp = float(cut["yStbdMm"]), float(cut["yPortForeMm"]), float(cut["yNotchPortMm"])
    xsp = float(cut["xNotchSplitMm"])
    rim = float(cut["coamingRimWidthMm"])
    # Shift to local (0, 0) origin for compact sheet coordinates
    w_tot = x1 - x0
    h_tot = ypf - ys
    x_sp_l = xsp - x0
    y_np_l = ynp - ys
    outer_l = ensure_ccw(
        [
            (0.0, 0.0),
            (w_tot, 0.0),
            (w_tot, h_tot),
            (x_sp_l, h_tot),
            (x_sp_l, y_np_l),
            (0.0, y_np_l),
        ]
    )
    inner_l = ensure_ccw(
        [
            (rim, rim),
            (w_tot - rim, rim),
            (w_tot - rim, h_tot - rim),
            (x_sp_l + rim, h_tot - rim),
            (x_sp_l + rim, y_np_l - rim),
            (rim, y_np_l - rim),
        ]
    )
    parts.append(
        Part2D(
            part_id=str(cut["framePartId"]),
            category="deck_cutaway",
            thickness_mm=thick,
            material=mat,
            outer_loop=outer_l,
            inner_loops=[inner_l],
            engrave_labels=[EngraveLabel("DK-CUTAWAY-FRAME (BH-07..10)", 0.5 * w_tot, 0.5 * rim, 2.6)],
            metadata={"bomItemId": "BOM-S2-PEAR1"},
        )
    )

    # 3. Six cambered transverse oak deck beams spanning the cutaway bay (BEAM-01..BEAM-06)
    beam_d = float(cut["beamDepthMm"])
    for idx, bx in enumerate(cut["deckBeamXMm"], start=1):
        bx_f = float(bx)
        y_a = ys
        y_b = ypf if bx_f >= xsp else ynp
        span = y_b - y_a
        p_h = hull.params_at_x(bx_f)
        z_ref = deck_z_at_mm(dk_w, bx_f, y_a, p_h.half_beam_mm)
        top_pts: list[Point2D] = []
        bot_pts: list[Point2D] = []
        for k in range(13):
            yk = lerp(y_a, y_b, k / 12.0)
            dz = deck_z_at_mm(dk_w, bx_f, yk, p_h.half_beam_mm) - z_ref
            u = yk - y_a
            top_pts.append((round(u, 3), round(beam_d + dz, 3)))
            bot_pts.append((round(u, 3), round(dz, 3)))
        beam_poly = ensure_ccw(bot_pts + list(reversed(top_pts)))
        dz_mid = deck_z_at_mm(dk_w, bx_f, 0.5 * (y_a + y_b), p_h.half_beam_mm) - z_ref
        parts.append(
            Part2D(
                part_id=f"BEAM-{idx:02d}",
                category="deck_beams",
                thickness_mm=thick,
                material=mat,
                outer_loop=beam_poly,
                engrave_labels=[EngraveLabel(f"BEAM-{idx:02d}", 0.5 * span, round(dz_mid + 0.5 * beam_d, 2), 2.0)],
                metadata={"xMm": bx_f, "yMinMm": y_a, "yMaxMm": y_b, "bomItemId": "BOM-S2-PEAR1"},
            )
        )

    # 4. Twelve companionway ladder side stringers (short edge step ticks leave clear center label strip!)
    for lad in furn["ladders"]:
        dk_from = decks[lad["fromDeckId"]]
        dk_to = decks[lad["toDeckId"]]
        xf, xh = float(lad["xFootMm"]), float(lad["xHeadMm"])
        zf = deck_z_at_mm(dk_from, xf, float(lad["yOffsetsMm"][0]))
        zt = deck_z_at_mm(dk_to, xh, float(lad["yOffsetsMm"][0]))
        run_len = math.hypot(xh - xf, zt - zf)
        str_w = 5.4
        steps = int(lad["steps"])
        step_lines: list[list[Point2D]] = []
        for k in range(1, steps + 1):
            tx = run_len * (k / (steps + 1))
            step_lines.append([(tx, 0.4), (tx, 1.35)])
            step_lines.append([(tx, str_w - 1.35), (tx, str_w - 0.4)])
        for side_tag in ("PL", "PR", "SL", "SR"):
            pid = f"{lad['id']}-{side_tag}"
            parts.append(
                Part2D(
                    part_id=pid,
                    category="deck_ladders",
                    thickness_mm=thick,
                    material=mat,
                    outer_loop=rect_loop(0.0, 0.0, round(run_len, 2), str_w),
                    engrave_lines=step_lines,
                    engrave_labels=[EngraveLabel(pid.replace("FIT-LADDER-", "LD-"), 0.5 * run_len, 0.5 * str_w, 1.65)],
                    metadata={"ladderId": lad["id"], "bomItemId": "BOM-S2-PEAR1"},
                )
            )

    # 5. Three hatch coaming frames (compact labels strictly inside solid 3.2mm coaming walls)
    for hatch in furn["hatches"]:
        hl_mm = float(hatch["lengthMm"])
        hw_mm = float(hatch["widthMm"])
        wall = 3.2
        short_lbl = str(hatch["id"]).replace("FIT-HATCH-", "H-")
        parts.append(
            Part2D(
                part_id=str(hatch["id"]),
                category="deck_hatches",
                thickness_mm=thick,
                material=mat,
                outer_loop=rect_loop(0.0, 0.0, hl_mm, hw_mm),
                inner_loops=[rect_loop(wall, wall, hl_mm - wall, hw_mm - wall)],
                engrave_labels=[EngraveLabel(short_lbl, 0.5 * hl_mm, 0.5 * wall, 1.65)],
                metadata={"deckId": hatch["deckId"], "bomItemId": "BOM-S2-PEAR1"},
            )
        )
    return parts


def build_sprint2_pearwood_parts(spec: dict[str, Any] | None = None, hull: HullLines | None = None) -> list[Part2D]:
    """Build complete deterministic list of all 1.0mm pearwood laser-cut detail parts."""
    data = spec if spec is not None else load_ship_spec()
    hl = hull if hull is not None else HullLines(data)
    return _build_carriage_and_gunport_pearwood_parts(data) + _build_stern_cutaway_and_furniture_pearwood_parts(data, hl)


def _fast_place_part_on_sheet(
    part: Part2D,
    placed_polys: list[tuple[list[Point2D], tuple[float, float, float, float], list[Any]]],
    x_min: float,
    y_min: float,
    x_max: float,
    y_max: float,
    clearance: float,
    hint_xy: tuple[float, float, int] | None = None,
) -> tuple[float, float, int, list[Point2D]] | None:
    """Fast deterministic shelf/skyline + polygon-aware bottom-left placer for 300x200mm sheets."""
    # Fast-path: try right next to previous identical-shape part first (O(1) for batches of 28/56 parts)
    if hint_xy is not None:
        hx, hy, hrot = hint_xy
        rot_pts = [rotate_point(p, hrot) for p in part.outer_loop]
        rx0, ry0, rx1, ry1 = bbox_of_points(rot_pts)
        w, h = rx1 - rx0, ry1 - ry0
        if hx + w <= x_max + 1e-6 and hy + h <= y_max + 1e-6:
            poly_zero = [(px - rx0, py - ry0) for px, py in rot_pts]
            cand = _fits_on_sheet_at(poly_zero, hx, hy, w, h, x_min, y_min, x_max, y_max, placed_polys, clearance)
            if cand is not None:
                return (hx - rx0, hy - ry0, hrot, cand)

    rots = (0, 90) if len(part.outer_loop) <= 4 else (0, 90, 180)
    best: tuple[float, float, float, int, list[Point2D]] | None = None

    # Compact shelf Y anchors (rounded to 0.5mm to avoid redundant micro-offsets)
    base_ys = {round(y_min, 2)}
    base_xs = {round(x_min, 2)}
    for _, p_bb, _ in placed_polys:
        base_ys.add(round(p_bb[1], 2))
        base_ys.add(round(p_bb[3] + clearance, 2))
        base_xs.add(round(p_bb[0], 2))
        base_xs.add(round(p_bb[2] + clearance, 2))

    for rot in rots:
        rot_pts = [rotate_point(p, rot) for p in part.outer_loop]
        rx0, ry0, rx1, ry1 = bbox_of_points(rot_pts)
        w, h = rx1 - rx0, ry1 - ry0
        if w > (x_max - x_min) + 1e-6 or h > (y_max - y_min) + 1e-6:
            continue
        poly_zero = [(px - rx0, py - ry0) for px, py in rot_pts]
        ys_sorted = sorted(y for y in base_ys if y_min - 1e-6 <= y <= y_max - h + 1e-6)
        xs_sorted = sorted(x for x in base_xs if x_min - 1e-6 <= x <= x_max - w + 1e-6)

        for y_try in ys_sorted:
            if best is not None and y_try > best[0] + 1.0:
                break
            placed_here = False
            for x_try in xs_sorted:
                cand = _fits_on_sheet_at(poly_zero, x_try, y_try, w, h, x_min, y_min, x_max, y_max, placed_polys, clearance)
                if cand is not None:
                    score = y_try * 1.15 + x_try * 0.25 + 0.15 * h
                    if best is None or score < best[0]:
                        best = (score, x_try - rx0, y_try - ry0, rot, cand)
                    placed_here = True
                    break
            if placed_here:
                break

    if best is None:
        return None
    return (best[1], best[2], best[3], best[4])


def nest_sprint2_pearwood_sheets(
    spec: dict[str, Any] | None = None,
    parts: list[Part2D] | None = None,
) -> list[NestedSheet]:
    """Deterministically pack all 1mm pearwood detail parts onto 300x200mm laser sheets."""
    data = spec if spec is not None else load_ship_spec()
    cache_key: str | None = None
    if parts is None:
        cache_key = hashlib.sha256(json.dumps(data["sprint2HullAndFittings"], sort_keys=True).encode("utf-8")).hexdigest()
        if cache_key in _SPRINT2_NEST_CACHE:
            return _SPRINT2_NEST_CACHE[cache_key]

    all_parts = parts if parts is not None else build_sprint2_pearwood_parts(data)
    pw_cfg = data["sprint2HullAndFittings"]["pearwoodSheet1mm"]
    sw = float(pw_cfg["widthMm"])
    sh = float(pw_cfg["heightMm"])
    margin = float(pw_cfg["borderMarginMm"])
    spacing = float(pw_cfg["partSpacingMm"])
    kerf = float(pw_cfg["laserKerfMm"])
    thick = float(pw_cfg["thicknessMm"])
    mat = str(pw_cfg["material"])
    cal_w, cal_h = float(pw_cfg["calibrationBoxMm"][0]), float(pw_cfg["calibrationBoxMm"][1])

    # Reserve exact kerf buffer so post-kerf polygons strictly obey >= spacing & >= margin
    eff_clearance = spacing + kerf + 0.18
    eff_margin = margin + kerf + 0.18
    x_min, x_max = eff_margin, sw - eff_margin
    y_min, y_max = eff_margin, sh - margin - HEADER_STRIP_MM
    cal_box = (round(sw - margin - cal_w, 3), round(sh - margin - cal_h - 1.5, 3), round(sw - margin, 3), round(sh - margin - 1.5, 3))

    # Sort largest area/height first for dense deterministic shelf packing
    ordered = sorted(
        all_parts,
        key=lambda p: (
            -abs(polygon_signed_area(p.outer_loop)),
            -(bbox_of_points(p.outer_loop)[3] - bbox_of_points(p.outer_loop)[1]),
            p.part_id,
        ),
    )

    buckets: list[tuple[list[PlacedPart], list[tuple[list[Point2D], tuple[float, float, float, float], list[Any]]], dict[tuple[int, float, float], tuple[float, float, int]], set[tuple[int, float, float]]]] = []
    for part in ordered:
        bx0, by0, bx1, by1 = bbox_of_points(part.outer_loop)
        shape_sig = (len(part.outer_loop), round(bx1 - bx0, 2), round(by1 - by0, 2))
        placed_ok = False
        for s_idx, (plist, ppolys, hints, failed_sigs) in enumerate(buckets):
            if shape_sig in failed_sigs:
                continue
            res = _fast_place_part_on_sheet(part, ppolys, x_min, y_min, x_max, y_max, eff_clearance, hint_xy=hints.get(shape_sig))
            if res is not None:
                dx, dy, rot, outer_s = res
                sid = f"SHEET-1MM-{s_idx + 1:02d}"
                pp = _make_placed_part(part, sid, dx, dy, rot, outer_s)
                plist.append(pp)
                ppolys.append((outer_s, pp.bbox_mm, _build_seg_table(outer_s, eff_clearance)))
                hints[shape_sig] = (round(pp.bbox_mm[2] + eff_clearance, 2), round(pp.bbox_mm[1], 2), rot)
                placed_ok = True
                break
            failed_sigs.add(shape_sig)
        if not placed_ok:
            sid = f"SHEET-1MM-{len(buckets) + 1:02d}"
            res = _fast_place_part_on_sheet(part, [], x_min, y_min, x_max, y_max, eff_clearance)
            if res is None:
                raise RuntimeError(f"Pearwood part {part.part_id} exceeds usable 300x200mm bounds")
            dx, dy, rot, outer_s = res
            pp = _make_placed_part(part, sid, dx, dy, rot, outer_s)
            hints_new = {shape_sig: (round(pp.bbox_mm[2] + eff_clearance, 2), round(pp.bbox_mm[1], 2), rot)}
            buckets.append(([pp], [(outer_s, pp.bbox_mm, _build_seg_table(outer_s, eff_clearance))], hints_new, set()))

    sheets: list[NestedSheet] = []
    for s_idx, (plist, _, _, _) in enumerate(buckets):
        sid = f"SHEET-1MM-{s_idx + 1:02d}"
        used_area = sum(abs(polygon_signed_area(pp.outer_sheet)) for pp in plist)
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
                parts=plist,
                utilization_pct=round(100.0 * used_area / (sw * sh), 2),
            )
        )
    if cache_key is not None:
        _SPRINT2_NEST_CACHE[cache_key] = sheets
    return sheets


def _build_sprint2_bom_rows(
    data: dict[str, Any],
    bom_rules: dict[str, Any],
    sheets: list[NestedSheet],
    hull_plk: dict[str, Any],
    deck_plk: dict[str, Any],
) -> list[dict[str, Any]]:
    """Build all Sprint 2 BOM rows from solved planking, pearwood sheets, and hardware rules."""
    p1 = hull_plk["firstPlanking"]
    p2 = hull_plk["secondPlanking"]
    wales = hull_plk["rubbingWales"]
    n_guns = int(data["decksAndOrdnance"]["ordnance"]["totalGuns"])
    spare_gun = float(bom_rules["fittingsMultipliers"]["cannonBarrels"]["spareRatio"])
    belay_base = int(bom_rules["fittingsMultipliers"]["belayingPins"]["baseCount"])
    belay_spare = float(bom_rules["fittingsMultipliers"]["belayingPins"]["spareRatio"])

    return [
        {
            "item_id": "BOM-S2-PEAR1",
            "category": "pearwood_laser_1mm",
            "material": "Swiss Pearwood Sheet (1.0mm)",
            "spec_mm": "300 x 200 x 1.0",
            "net_qty": len(sheets),
            "recommended_qty_with_spare": len(sheets) + 1,
            "unit": "sheets",
            "notes": f"Sheets {', '.join(s.sheet_id for s in sheets)}; {sum(len(s.parts) for s in sheets)} precision laser-cut parts",
        },
        {
            "item_id": "BOM-S2-PLK1",
            "category": "first_planking",
            "material": "Basswood / Limewood Planking Strip",
            "spec_mm": "1000 x 5.0 x 1.5",
            "net_qty": p1["netStrips1000mm"],
            "recommended_qty_with_spare": p1["recommendedStrips1000mm"],
            "unit": "strips",
            "notes": f"First hull planking ({p1['netLinearMeters']}m net, {p1['grossLinearMeters']}m w/ {p1['wasteFactor']:.2f}x waste)",
        },
        {
            "item_id": "BOM-S2-PLK2",
            "category": "second_planking",
            "material": "Charred-Oak / Dark Walnut Veneer Strip",
            "spec_mm": "1000 x 4.0 x 0.6",
            "net_qty": p2["netStrips1000mm"],
            "recommended_qty_with_spare": p2["recommendedStrips1000mm"],
            "unit": "strips",
            "notes": f"Second hull planking ({p2['netLinearMeters']}m net, 4-butt shift on BH-01..17)",
        },
        {
            "item_id": "BOM-S2-WALE",
            "category": "rubbing_wales",
            "material": "Ebonized Charred-Oak Armor Strip",
            "spec_mm": "1000 x 4.5 x 1.2",
            "net_qty": max(3, int(math.ceil(wales["netLinearMeters"]))),
            "recommended_qty_with_spare": wales["recommendedStrips1000mm"],
            "unit": "strips",
            "notes": "WALE-1 & WALE-2 proud chamfered rubbing strakes clear of all gunport sills",
        },
        {
            "item_id": "BOM-S2-DECK",
            "category": "deck_planking",
            "material": "Weathered Teak / Maple Deck Strip + Black Caulk Thread",
            "spec_mm": "1000 x 3.5 x 0.5",
            "net_qty": deck_plk["netStrips1000mm"],
            "recommended_qty_with_spare": deck_plk["recommendedStrips1000mm"],
            "unit": "strips",
            "notes": f"All 5 cambered decks incl. lower gun deck & removable cutaway ({deck_plk['netLinearMeters']}m net)",
        },
        {
            "item_id": "BOM-S2-OAKTRIM",
            "category": "stern_and_bulwarks",
            "material": "Carved Charred-Oak / Pearwood Timber Stock",
            "spec_mm": "assorted 2.0-8.0mm billets",
            "net_qty": 8,
            "recommended_qty_with_spare": 10,
            "unit": "billets",
            "notes": "Raked stern transom, quarter galleries, inner bulwarks, headrails, figurehead, catheads & furniture",
        },
        {
            "item_id": "BOM-S2-LANTERN",
            "category": "stern_lanterns_led",
            "material": "Pierced Hexagonal Antique-Brass Lantern Kit + 3mm Warm-White Micro-LED Wire",
            "spec_mm": "1x H38mm + 2x H32mm + 3.0mm wire harness",
            "net_qty": 3,
            "recommended_qty_with_spare": 3,
            "unit": "assemblies",
            "notes": "STN-LANTERN-PORT/CENTER/STBD + 3.0mm internal sternpost LED conduit & warm gallery glazing",
        },
        {
            "item_id": "BOM-S2-BARREL-L",
            "category": "ordnance_barrels",
            "material": "CNC-Turned Blackened Brass Naval Cannon Barrel (Lower 24-pdr)",
            "spec_mm": "L44.0 x breech dia 7.6 x muzzle 4.8",
            "net_qty": 16,
            "recommended_qty_with_spare": int(math.ceil(16 * spare_gun)),
            "unit": "pcs",
            "notes": "GUN-L1..L8 Port & Starboard with cascabel, trunnions & muzzle swell",
        },
        {
            "item_id": "BOM-S2-BARREL-U",
            "category": "ordnance_barrels",
            "material": "CNC-Turned Blackened Brass Naval Cannon Barrel (Upper 12-pdr)",
            "spec_mm": "L38.0 x breech dia 6.6 x muzzle 4.2",
            "net_qty": 12,
            "recommended_qty_with_spare": int(math.ceil(12 * spare_gun)),
            "unit": "pcs",
            "notes": "GUN-U1..U6 Port & Starboard (GUN-U3 refined to X=+24.5mm clear of 7th mainmast chainplate)",
        },
        {
            "item_id": "BOM-S2-CARHW",
            "category": "ordnance_hardware",
            "material": "Turned Carriage Truck Wheels (112), Brass Ringbolts, Hinges & Hemp Breeching Rope",
            "spec_mm": "dia 6.4/4.0mm wheels + 1.0mm hemp cord (5m)",
            "net_qty": n_guns,
            "recommended_qty_with_spare": int(math.ceil(n_guns * spare_gun)),
            "unit": "gun-sets",
            "notes": "Complete carriage trucks, axles, quoins, gunport brass hinges & curved breeching ropes for all 28 guns",
        },
        {
            "item_id": "BOM-S2-BRASSFIT",
            "category": "brass_fittings",
            "material": "Burnished Antique-Brass Ship Fittings (Belaying Pins, Bell, Rudder Pintles, Anchors, Binnacle)",
            "spec_mm": f"{belay_base} pins (46 bulwark + 22 Sprint 3 fife rails) + bell + 4 pintles + 2 anchors + helm/compass",
            "net_qty": belay_base + 12,
            "recommended_qty_with_spare": int(math.ceil(belay_base * belay_spare)) + 14,
            "unit": "pcs",
            "notes": "46 belaying pins mount on Sprint 2 bulwark pinrails + 22 reserved for Sprint 3 mast fife rails (68 base); plus bell, pintles, anchors & binnacle",
        },
        {
            "item_id": "BOM-S2-CRADLE",
            "category": "display_cradle",
            "material": "Satin Dark Walnut Museum Display Plinth & Engraved Brass Nameplate",
            "spec_mm": "540 x 175 x 64mm plinth + 145 x 11mm brass plates",
            "net_qty": 1,
            "recommended_qty_with_spare": 1,
            "unit": "set",
            "notes": "Hull-contoured display cradle seated outside keel & garboard strakes",
        },
    ]


def build_sprint2_catalog_and_bom(
    spec: dict[str, Any] | None = None,
    hull: HullLines | None = None,
    pearwood_sheets: list[NestedSheet] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Build 100% Part-ID <-> BOM mapping, returning `(parts_catalog, bom_rows, hull_plk, deck_plk)`."""
    data = spec if spec is not None else load_ship_spec()
    hl = hull if hull is not None else HullLines(data)
    bom_rules = load_bom_rules()
    hull_plk = solve_hull_planking(data, hl)
    deck_plk = solve_deck_planking(data, hl)
    sheets = pearwood_sheets if pearwood_sheets is not None else nest_sprint2_pearwood_sheets(data)
    bom_rows = _build_sprint2_bom_rows(data, bom_rules, sheets, hull_plk, deck_plk)

    catalog: list[dict[str, Any]] = []
    # 1. All 1mm pearwood laser-cut parts
    for sh in sheets:
        for pp in sh.parts:
            x0, y0, x1, y1 = bbox_of_points(pp.part.outer_loop)
            catalog.append(
                {
                    "partId": pp.part.part_id,
                    "category": pp.part.category,
                    "source": "pearwood_laser_1mm",
                    "sheetId": sh.sheet_id,
                    "bomItemId": str(pp.part.metadata.get("bomItemId", "BOM-S2-PEAR1")),
                    "widthMm": round(x1 - x0, 3),
                    "heightMm": round(y1 - y0, 3),
                    "thicknessMm": pp.part.thickness_mm,
                }
            )

    # 2. Hull planking, wales, cambered decks & removable cutaway panel
    non_laser_entries = [
        ("PLK-1-GARBOARD", "first_planking", "BOM-S2-PLK1"),
        ("PLK-1-LOWER", "first_planking", "BOM-S2-PLK1"),
        ("PLK-1-UPPER", "first_planking", "BOM-S2-PLK1"),
        ("PLK-2-GARBOARD", "second_planking", "BOM-S2-PLK2"),
        ("PLK-2-LOWER", "second_planking", "BOM-S2-PLK2"),
        ("PLK-2-UPPER", "second_planking", "BOM-S2-PLK2"),
        ("WALE-1", "rubbing_wales", "BOM-S2-WALE"),
        ("WALE-2", "rubbing_wales", "BOM-S2-WALE"),
        ("DK-PLK-LOWER", "deck_planking", "BOM-S2-DECK"),
        ("DK-PLK-MAIN", "deck_planking", "BOM-S2-DECK"),
        ("DK-PLK-FC", "deck_planking", "BOM-S2-DECK"),
        ("DK-PLK-QD", "deck_planking", "BOM-S2-DECK"),
        ("DK-PLK-POOP", "deck_planking", "BOM-S2-DECK"),
        ("DK-CUTAWAY-MAIN", "deck_cutaway", "BOM-S2-DECK"),
        ("STN-TRANSOM-MAIN", "stern_castle", "BOM-S2-OAKTRIM"),
        ("STN-TAFFRAIL", "stern_castle", "BOM-S2-OAKTRIM"),
        ("STN-QGAL-P", "stern_castle", "BOM-S2-OAKTRIM"),
        ("STN-QGAL-S", "stern_castle", "BOM-S2-OAKTRIM"),
        ("STN-LANTERN-PORT", "stern_lanterns", "BOM-S2-LANTERN"),
        ("STN-LANTERN-CENTER", "stern_lanterns", "BOM-S2-LANTERN"),
        ("STN-LANTERN-STBD", "stern_lanterns", "BOM-S2-LANTERN"),
        ("STN-LED-CHANNEL", "stern_lanterns", "BOM-S2-LANTERN"),
        ("ORD-TRUCKS-28", "ordnance_hardware", "BOM-S2-CARHW"),
        ("ORD-BREECHING-28", "ordnance_hardware", "BOM-S2-CARHW"),
        ("ORD-HINGES-28", "ordnance_hardware", "BOM-S2-CARHW"),
        ("FIT-BULWARK-INNER", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-PINRAIL-MAIN", "deck_furniture", "BOM-S2-BRASSFIT"),
        ("FIT-CATHEAD-P", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-CATHEAD-S", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-ANCHOR-P", "deck_fittings_brass", "BOM-S2-BRASSFIT"),
        ("FIT-ANCHOR-S", "deck_fittings_brass", "BOM-S2-BRASSFIT"),
        ("FIT-FIGUREHEAD", "hull_carvings", "BOM-S2-OAKTRIM"),
        ("FIT-HEADRAILS", "hull_carvings", "BOM-S2-OAKTRIM"),
        ("FIT-BELFRY", "deck_fittings_brass", "BOM-S2-BRASSFIT"),
        ("FIT-PUMP-P", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-PUMP-S", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-CAPSTAN", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-HELM", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-BINNACLE", "deck_fittings_brass", "BOM-S2-BRASSFIT"),
        ("FIT-PARTNER-FORE", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-PARTNER-MAIN", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-PARTNER-MIZZEN", "deck_furniture", "BOM-S2-OAKTRIM"),
        ("FIT-RUDDER-PINTLES", "hull_hardware", "BOM-S2-BRASSFIT"),
        ("FIT-CRADLE", "display_cradle", "BOM-S2-CRADLE"),
    ]
    for pid, cat, bom_id in non_laser_entries:
        catalog.append({"partId": pid, "category": cat, "source": "fabricated_or_hardware", "sheetId": None, "bomItemId": bom_id})

    # 3. All 28 individual cannon barrel Part IDs
    lower_ports, upper_ports = get_sprint2_ordnance_ports(data)
    for idx in range(1, len(lower_ports) + 1):
        for side in ("P", "S"):
            catalog.append({"partId": f"ORD-BARREL-L{idx:02d}{side}", "category": "ordnance_barrel", "source": "turned_brass", "sheetId": None, "bomItemId": "BOM-S2-BARREL-L"})
    for idx in range(1, len(upper_ports) + 1):
        for side in ("P", "S"):
            catalog.append({"partId": f"ORD-BARREL-U{idx:02d}{side}", "category": "ordnance_barrel", "source": "turned_brass", "sheetId": None, "bomItemId": "BOM-S2-BARREL-U"})

    return catalog, bom_rows, hull_plk, deck_plk
