"""
Strict SSOT Schema & Naval Engineering Sanity Validator for DreamShipyard.

Validates `shared/ship_spec.json` and `specs/bom_rules.json` using pure Python,
including automated geometric clearances (spanker boom vs center stern lantern,
shroud channels vs gunports/raised lids, raked masts vs deck break bulkheads,
mast steps above keel rabbet, deck sheer/X bounds, and BOM cordage coverage).
"""
from __future__ import annotations

import math
import os
import sys
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(ROOT, "blender")
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

from hull_lines import HullLines
from ship_spec import deck_z_at_mm, lerp, load_bom_rules, load_ship_spec, mast_center_x_mm


def _validate_decks_and_clearances(spec: dict[str, Any], hull: HullLines, errors: list[str]) -> None:
    """Validate deck bounds, boom-vs-lantern, mast-vs-bulkhead, mast-step, and channel-vs-gunport clearances."""
    pr = spec["principalDimensionsMm"]
    x_aft_ext = float(pr["xAftExtreme"])
    x_stem_fore = float(pr["xStempostFore"])

    decks = spec.get("decksAndOrdnance", {}).get("decks", [])
    decks_by_id = {d["id"]: d for d in decks}
    for dk in decks:
        x0, x1 = float(dk["xStartMm"]), float(dk["xEndMm"])
        if x0 >= x1:
            errors.append(f"Deck {dk['id']} has invalid X span [{x0}, {x1}]")
            continue
        if x0 < x_aft_ext - 0.1 or x1 > x_stem_fore + 0.1:
            errors.append(f"Deck {dk['id']} X span [{x0}, {x1}] exceeds ship bounds [{x_aft_ext}, {x_stem_fore}]")
        for x_s in (x0, 0.5 * (x0 + x1), x1):
            z_dk = deck_z_at_mm(dk, x_s)
            p = hull.params_at_x(x_s)
            if z_dk <= p.z_rabbet_mm:
                errors.append(f"Deck {dk['id']} at X={x_s:.1f}mm (Z={z_dk:.1f}mm) drops below keel rabbet {p.z_rabbet_mm:.1f}mm")
            if dk["id"] != "DK-05_poop_deck" and z_dk >= p.z_sheer_mm + 1.0:
                errors.append(f"Deck {dk['id']} at X={x_s:.1f}mm (Z={z_dk:.1f}mm) exceeds hull sheer {p.z_sheer_mm:.1f}mm")

    # 1. Spanker boom vs center stern lantern vertical clearance (>= 8.0 mm)
    masts = spec["mastsAndSpars"]["masts"]
    mizzen = next((m for m in masts if m.get("spanker")), None)
    center_lan = next((l for l in spec["sternCastle"]["lanterns"] if abs(float(l["yMm"])) < 1e-3), None)
    if mizzen is not None and center_lan is not None:
        sp = mizzen["spanker"]
        bx0 = mast_center_x_mm(mizzen, float(sp["boomJawsZMm"])) - 5.0
        bx1 = float(sp["boomTipXMm"])
        bz0, bz1 = float(sp["boomJawsZMm"]), float(sp["boomTipZMm"])
        lan_x = float(center_lan["xMm"])
        if min(bx0, bx1) <= lan_x <= max(bx0, bx1) and abs(bx1 - bx0) > 1e-6:
            t_b = (lan_x - bx0) / (bx1 - bx0)
            z_boom_bot = lerp(bz0, bz1, t_b) - 0.5 * float(sp["boomDiaMm"])
            z_lan_top = float(center_lan["zBaseMm"]) + float(center_lan["heightMm"])
            margin = z_boom_bot - z_lan_top
            if margin < 8.0:
                errors.append(
                    f"Spanker boom collides/crowds center stern lantern at X={lan_x:.1f}mm: "
                    f"boom bottom Z={z_boom_bot:.2f}mm vs lantern top Z={z_lan_top:.2f}mm (clearance {margin:.2f}mm < 8.0mm)"
                )

    # 2. Mast steps above keel rabbet & raked masts vs deck break bulkheads/balustrades (>= 8.0 mm)
    dk_w = decks_by_id.get("DK-02_weather_deck")
    dk_fc = decks_by_id.get("DK-03_forecastle")
    dk_q = decks_by_id.get("DK-04_quarterdeck")
    dk_p = decks_by_id.get("DK-05_poop_deck")
    break_walls: list[tuple[str, float, float, float]] = []
    if dk_w and dk_fc:
        bx = float(dk_fc["xStartMm"])
        break_walls.append(("forecastle_break", bx, deck_z_at_mm(dk_w, bx), deck_z_at_mm(dk_fc, bx) + 12.0))
    if dk_w and dk_q:
        bx = float(dk_q["xEndMm"])
        break_walls.append(("quarterdeck_break", bx, deck_z_at_mm(dk_w, bx), deck_z_at_mm(dk_q, bx) + 12.0))
    if dk_q and dk_p:
        bx = float(dk_p["xEndMm"])
        break_walls.append(("poop_break", bx, deck_z_at_mm(dk_q, bx), deck_z_at_mm(dk_p, bx) + 12.0))

    for mast in masts:
        step_x = float(mast["stepXMm"])
        step_z = float(mast["stepZMm"])
        z_rab = hull.params_at_x(step_x).z_rabbet_mm
        if step_z < z_rab - 0.05:
            errors.append(f"Mast {mast['id']} stepZMm={step_z:.1f}mm drops below keel rabbet {z_rab:.1f}mm")
        sec0 = mast["sections"][0]
        for b_name, bx, zb, zt in break_walls:
            min_clear = 1e9
            for k in range(11):
                z_test = lerp(zb, zt, k / 10.0)
                mx = mast_center_x_mm(mast, z_test)
                t_sec = (z_test - float(sec0["zStartMm"])) / max(1.0, float(sec0["zEndMm"]) - float(sec0["zStartMm"]))
                r_m = 0.5 * lerp(float(sec0["baseDiaMm"]), float(sec0["tipDiaMm"]), max(0.0, min(1.0, t_sec)))
                clear = abs(mx - bx) - (r_m + 2.5)
                min_clear = min(min_clear, clear)
            if min_clear < 8.0:
                errors.append(
                    f"Mast {mast['id']} clears `{b_name}` (X={bx:.1f}mm) by only {min_clear:.2f}mm (required >= 8.0mm)"
                )

    # 3. Shroud channels vs all overlapping gunport openings & raised hinged lids (>= 2.0 mm Z clearance)
    ordn = spec["decksAndOrdnance"]["ordnance"]
    pw = float(ordn["portSizeMm"]["width"])
    ph = float(ordn["portSizeMm"]["height"])
    all_ports = ordn["lowerDeckPorts"] + ordn["upperDeckPorts"]
    for sg in spec["riggingAndSails"]["shroudGroups"]:
        cx0 = float(sg["channelXStartMm"]) - 4.0
        cx1 = float(sg["channelXEndMm"]) + 4.0
        z_below = float(sg.get("channelZBelowSheerMm", 4.0))
        ch_h = float(sg.get("channelThicknessMm", 3.8))
        for port in all_ports:
            px, pz = float(port["xMm"]), float(port["zMm"])
            if px + 0.5 * pw < cx0 or px - 0.5 * pw > cx1:
                continue
            z_ch_mid = hull.params_at_x(px).z_sheer_mm - z_below
            z_ch_bot = z_ch_mid - 0.5 * ch_h
            # Raised hinged lid top envelope (lid_z + half thickness + 15-deg upward tilt)
            lid_top_z = pz + 0.5 * ph + 2.8 + 1.1 + 0.5 * (ph * 0.90) * math.sin(math.radians(15.0))
            z_clear = z_ch_bot - lid_top_z
            if z_clear < 2.0:
                errors.append(
                    f"Shroud channel for {sg['mastId']} (bottom Z={z_ch_bot:.2f}mm) collides/crowds "
                    f"gunport {port['id']} raised lid (top Z={lid_top_z:.2f}mm, clearance {z_clear:.2f}mm < 2.0mm)"
                )


def _validate_sprint1_fabrication(spec: dict[str, Any], errors: list[str]) -> None:
    """Validate Sprint 1 fabrication sheet bounds, tolerances, and planking/deck deductions."""
    fab = spec.get("sprint1Fabrication")
    if not isinstance(fab, dict):
        errors.append("Missing `sprint1Fabrication` section in shared/ship_spec.json")
        return

    sheets = fab.get("sheets", {})
    for key, exp_t in (("birch5mm", 5.0), ("basswood3mm", 3.0)):
        sh = sheets.get(key)
        if not isinstance(sh, dict):
            errors.append(f"Missing sprint1Fabrication.sheets.{key}")
            continue
        if abs(float(sh.get("thicknessMm", 0)) - exp_t) > 1e-4:
            errors.append(f"Sheet {key} thicknessMm != {exp_t}")
        w, h, m = float(sh.get("widthMm", 0)), float(sh.get("heightMm", 0)), float(sh.get("borderMarginMm", 0))
        if abs(w - 600.0) > 1e-3 or abs(h - 400.0) > 1e-3 or m < 5.0:
            errors.append(f"Sheet {key} must be 600x400mm with borderMarginMm >= 5mm")
        if abs(float(sh.get("usableWidthMm", 0)) - (w - 2.0 * m)) > 1e-3:
            errors.append(f"Sheet {key} usableWidthMm mismatch")
        if abs(float(sh.get("usableHeightMm", 0)) - (h - 2.0 * m)) > 1e-3:
            errors.append(f"Sheet {key} usableHeightMm mismatch")

    tol = fab.get("tolerancesMm", {})
    if abs(float(tol.get("plankingDeductionMm", 0)) - (float(tol.get("firstPlankingMm", 0)) + float(tol.get("secondPlankingMm", 0)))) > 1e-4:
        errors.append("plankingDeductionMm must equal firstPlankingMm + secondPlankingMm")
    if abs(float(tol.get("deckTotalDeductionMm", 0)) - (float(tol.get("subDeckThicknessMm", 0)) + float(tol.get("deckPlankingThicknessMm", 0)))) > 1e-4:
        errors.append("deckTotalDeductionMm must equal subDeckThicknessMm + deckPlankingThicknessMm")
    if float(tol.get("minWallThicknessMm", 0)) < 4.0:
        errors.append("sprint1Fabrication.tolerancesMm.minWallThicknessMm must be >= 4.0mm")
    if abs(float(tol.get("laserKerfMm", 0)) - float(spec["manufacturing"]["tolerancesMm"]["laserKerf"])) > 1e-4:
        errors.append("sprint1Fabrication.tolerancesMm.laserKerfMm must match manufacturing.tolerancesMm.laserKerf")
    if abs(float(tol.get("slotFitClearanceMm", 0)) - float(spec["manufacturing"]["tolerancesMm"]["slotFitClearance"])) > 1e-4:
        errors.append("sprint1Fabrication.tolerancesMm.slotFitClearanceMm must match manufacturing.tolerancesMm.slotFitClearance")


def _validate_sprint2_hull_and_fittings(spec: dict[str, Any], hull: HullLines, errors: list[str]) -> None:
    """Validate Sprint 2 double planking, cutaway, LED wire channel, pearwood sheet, and GUN-U3 polish."""
    s2 = spec.get("sprint2HullAndFittings")
    if not isinstance(s2, dict):
        errors.append("Missing `sprint2HullAndFittings` section in shared/ship_spec.json")
        return

    pw = s2.get("pearwoodSheet1mm", {})
    if abs(float(pw.get("widthMm", 0)) - 300.0) > 1e-3 or abs(float(pw.get("heightMm", 0)) - 200.0) > 1e-3:
        errors.append("sprint2HullAndFittings.pearwoodSheet1mm must be 300.0 x 200.0 mm")
    if abs(float(pw.get("thicknessMm", 0)) - 1.0) > 1e-4:
        errors.append("sprint2HullAndFittings.pearwoodSheet1mm.thicknessMm must be 1.0 mm")
    if float(pw.get("borderMarginMm", 0)) < 5.0 or float(pw.get("partSpacingMm", 0)) < 3.0:
        errors.append("sprint2HullAndFittings.pearwoodSheet1mm requires margin >= 5mm and spacing >= 3mm")
    if abs(float(pw.get("laserKerfMm", 0)) - float(spec["manufacturing"]["tolerancesMm"]["laserKerf"])) > 1e-4:
        errors.append("sprint2HullAndFittings.pearwoodSheet1mm.laserKerfMm must match manufacturing.tolerancesMm.laserKerf")

    plk = s2.get("doubleHullPlankingMm", {})
    p1 = plk.get("firstPlanking", {})
    p2 = plk.get("secondPlanking", {})
    t1, t2 = float(p1.get("thicknessMm", 0)), float(p2.get("thicknessMm", 0))
    ded = float(spec["sprint1Fabrication"]["tolerancesMm"]["plankingDeductionMm"])
    if abs((t1 + t2) - ded) > 1e-4:
        errors.append(f"Sprint 2 first({t1})+second({t2}) planking thickness != Sprint 1 deduction {ded}mm")
    if float(p1.get("minWidthMm", 0)) < 2.2 or float(p2.get("minWidthMm", 0)) < 2.2:
        errors.append("Sprint 2 hull planking minWidthMm must be >= 2.2mm")
    if abs(float(p1.get("innerOffsetMm", 0)) + ded) > 1e-4 or abs(float(p2.get("outerOffsetMm", 1))) > 1e-4:
        errors.append("Sprint 2 planking offsets must span [-2.10mm, 0.00mm] cleanly")

    # Verify rubbing wales clear every lower gunport sill
    ordn = spec["decksAndOrdnance"]["ordnance"]
    port_h = float(ordn["portSizeMm"]["height"])
    for wale in plk.get("rubbingWales", []):
        w_half = 0.5 * float(wale["widthMm"])
        z_mid = float(wale["zMidMm"])
        sf = float(wale["sheerFactor"])
        min_clr = float(wale.get("minGunportSillClearanceMm", 4.0))
        for gp in ordn["lowerDeckPorts"]:
            px, pz = float(gp["xMm"]), float(gp["zMm"])
            z_sheer = hull.params_at_x(px).z_sheer_mm
            z_wale_top = z_mid + sf * (z_sheer - 178.0) + w_half
            z_sill_bot = pz - 0.5 * port_h - 2.0
            if z_sill_bot - z_wale_top < min_clr:
                errors.append(
                    f"Rubbing wale {wale['id']} (top Z={z_wale_top:.2f}mm) crowds {gp['id']} sill "
                    f"(bot Z={z_sill_bot:.2f}mm, clearance {z_sill_bot - z_wale_top:.2f}mm < {min_clr}mm)"
                )

    # Verify removable cutaway strictly inside [BH-10, BH-07]
    st_by_id = {s["id"]: float(s["xMm"]) for s in spec["hullLines"]["stations"]}
    cut = s2.get("camberedDecksAndCutawayMm", {}).get("removableCutaway", {})
    if float(cut.get("xMinMm", -999)) <= st_by_id["BH-10"] or float(cut.get("xMaxMm", 999)) >= st_by_id["BH-07"]:
        errors.append("DK-CUTAWAY-MAIN X span must lie cleanly between BH-10 and BH-07")

    # Verify 3.0mm stern LED wire channel
    led = s2.get("sternAndLanternsMm", {})
    if abs(float(led.get("ledWireChannelDiaMm", 0)) - 3.0) > 1e-4:
        errors.append("sternAndLanternsMm.ledWireChannelDiaMm must be exactly 3.0mm")
    route = led.get("ledWireRoutePointsXZ", [])
    if len(route) < 4 or any(route[i][1] <= route[i + 1][1] for i in range(len(route) - 1)):
        errors.append("sternAndLanternsMm.ledWireRoutePointsXZ must descend monotonically from taffrail into hull")

    # Verify Sprint 0 P2 Polish: GUN-U3 unified in SSOT and clears mainmast 7th (and 8th) chainplate cleanly
    u3 = s2.get("ordnanceRefinementMm", {}).get("gunU3ChainplatePolish", {})
    u3_primary = next((p for p in ordn["upperDeckPorts"] if p["id"] == u3.get("portId", "GUN-U3")), None)
    if u3_primary is None or abs(float(u3_primary["xMm"]) - float(u3.get("sprint2RefinedXMm", -999))) > 1e-3:
        errors.append("SSOT split-brain: decksAndOrdnance.ordnance.upperDeckPorts[GUN-U3].xMm must match sprint2RefinedXMm")
    main_sg = next((g for g in spec["riggingAndSails"]["shroudGroups"] if g["mastId"] == "SPR-MAST-MAIN"), None)
    if main_sg is not None:
        n_p = int(main_sg["pairsPerSide"])
        x0, x1 = float(main_sg["channelXStartMm"]), float(main_sg["channelXEndMm"])
        cp7_x = lerp(x0, x1, 6.0 / (n_p - 1))
        cp8_x = lerp(x0, x1, 7.0 / (n_p - 1))
        u3_x = float(u3_primary["xMm"]) if u3_primary is not None else float(u3.get("sprint2RefinedXMm", 0.0))
        lid_hw = float(u3.get("lidHalfWidthMm", 8.5))
        clr7 = (u3_x - lid_hw) - cp7_x
        clr8 = (u3_x - lid_hw) - cp8_x
        if clr7 < float(u3.get("minClearanceFrom7thChainplateMm", 10.0)):
            errors.append(f"GUN-U3 lid aft edge clears mainmast 7th chainplate by only {clr7:.2f}mm")
        if clr8 < float(u3.get("minClearanceFrom8thChainplateMm", 1.5)):
            errors.append(f"GUN-U3 lid aft edge clears mainmast 8th chainplate by only {clr8:.2f}mm")


def _validate_sprint3_rigging_and_sails(spec: dict[str, Any], errors: list[str]) -> None:
    """Validate Sprint 3 rigging sheet, hardware bore matching, 68-pin split, and stay corridors."""
    s3 = spec.get("sprint3RiggingAndSails")
    if not isinstance(s3, dict):
        errors.append("Missing `sprint3RiggingAndSails` section in shared/ship_spec.json")
        return

    sh = s3.get("riggingSheet3mm", {})
    if abs(float(sh.get("widthMm", 0)) - 300.0) > 1e-3 or abs(float(sh.get("heightMm", 0)) - 200.0) > 1e-3:
        errors.append("sprint3RiggingAndSails.riggingSheet3mm must be 300.0 x 200.0 mm")
    if abs(float(sh.get("thicknessMm", 0)) - 3.0) > 1e-4:
        errors.append("sprint3RiggingAndSails.riggingSheet3mm.thicknessMm must be 3.0 mm")
    if float(sh.get("partSpacingMm", 0)) < 3.0 or float(sh.get("minBridgeMm", 0)) < 1.5:
        errors.append("sprint3RiggingAndSails.riggingSheet3mm requires partSpacingMm >= 3.0 and minBridgeMm >= 1.5")

    bp = s3.get("belayingPins", {})
    bul_cnt = sum(2 * int(r["pinsPerSide"]) for r in bp.get("bulwarkPinrails", []))
    fife_cnt = sum(int(r["pinCount"]) for r in bp.get("mastFifeRails", []))
    if bul_cnt != 46 or fife_cnt != 22 or (bul_cnt + fife_cnt) != int(bp.get("totalBaseCount", 0)):
        errors.append(f"Belaying pin split mismatch: bulwark={bul_cnt} (exp 46), fife={fife_cnt} (exp 22)")

    hw = s3.get("hardwareLibraryMm", {})
    ratio = float(hw.get("minBoreToLineRatio", 1.15))
    for did, d in hw.get("deadeyes", {}).items():
        if float(d["boreMm"]) < float(d["lanyardDiaMm"]) * ratio - 1e-6:
            errors.append(f"Deadeye {did} bore {d['boreMm']}mm < {ratio}x lanyard {d['lanyardDiaMm']}mm")
    for bid, b in hw.get("blocks", {}).items():
        if float(b["boreMm"]) < float(b["maxLineDiaMm"]) * ratio - 1e-6:
            errors.append(f"Block {bid} bore {b['boreMm']}mm < {ratio}x maxLine {b['maxLineDiaMm']}mm")


def _validate_sprint5_micro_carving(spec: dict[str, Any], errors: list[str]) -> None:
    """Validate Sprint 5 1:50 captain, micro-sculpts, Jolly Boat & 0.3mm brass photo-etch SSOT section."""
    s5 = spec.get("sprint5MicroCarvingAndFigures")
    if not isinstance(s5, dict):
        errors.append("Missing `sprint5MicroCarvingAndFigures` section in shared/ship_spec.json")
        return

    cap = s5.get("captain", {})
    h_mm = float(cap.get("standingHeightMm", 0.0))
    if not (34.5 <= h_mm <= 37.0):
        errors.append(f"Sprint 5 captain standingHeightMm={h_mm} outside [34.5, 37.0]mm")
    if abs(float(cap.get("pinSocketDiaMm", 0.0)) - 1.0) > 1e-4 or abs(float(cap.get("pinSocketDepthMm", 0.0)) - 2.5) > 1e-4:
        errors.append("Sprint 5 captain mounting pin socket must be 1.0mm dia x 2.5mm deep")
    for st_name in ("helm", "bowsprit", "maintop"):
        if st_name not in cap.get("stations", {}):
            errors.append(f"Sprint 5 captain missing station `{st_name}`")

    fh = s5.get("figurehead", {})
    slot_w = float(fh.get("mountingSlotWidthMm", 0.0))
    if abs(slot_w - 5.15) > 0.05:
        errors.append(f"Sprint 5 figurehead mountingSlotWidthMm={slot_w} != 5.15 +/- 0.05mm")

    jb = s5.get("jollyBoat", {})
    if not (108.0 <= float(jb.get("loaMm", 0.0)) <= 112.0):
        errors.append(f"Sprint 5 Jolly Boat loaMm={jb.get('loaMm')} outside [108, 112]mm")
    if float(jb.get("minWallMm", 0.0)) < 1.2:
        errors.append("Sprint 5 Jolly Boat minWallMm must be >= 1.2mm for 12K SLA resin durability")
    if int(jb.get("ribCount", 0)) < 7 or int(jb.get("thwartCount", 0)) < 4 or len(jb.get("oarIds", [])) != 4:
        errors.append("Sprint 5 Jolly Boat requires >= 7 ribs, >= 4 thwarts, and 4 oars")

    pe = s5.get("photoEtchBrass", {})
    if abs(float(pe.get("widthMm", 0.0)) - 120.0) > 1e-3 or abs(float(pe.get("heightMm", 0.0)) - 80.0) > 1e-3:
        errors.append("Sprint 5 PE-BRASS-01 sheet must be exactly 120.0 x 80.0 mm")
    if abs(float(pe.get("thicknessMm", 0.0)) - 0.30) > 1e-4 or abs(float(pe.get("halfEtchDepthMm", 0.0)) - 0.15) > 1e-4:
        errors.append("Sprint 5 PE-BRASS-01 thickness/half-etch must be 0.30 / 0.15 mm")
    cnts = pe.get("counts", {})
    for k, exp in (("lanternGrilles", 18), ("lanternCrowns", 3), ("gunportHinges", 56), ("nameplates", 1), ("rudderPintles", 4), ("helmMedallions", 1)):
        if int(cnts.get(k, 0)) != exp:
            errors.append(f"Sprint 5 PE-BRASS-01 counts.{k} must equal {exp}, got {cnts.get(k)}")


def validate_ship_spec() -> list[str]:
    """Validate `shared/ship_spec.json` schema and naval engineering invariants."""
    errors: list[str] = []
    spec = load_ship_spec()

    meta = spec.get("meta", {})
    if meta.get("scale") != "1:50" or meta.get("scaleDenominator") != 50:
        errors.append(f"Expected 1:50 scale metadata, got {meta.get('scale')} / {meta.get('scaleDenominator')}")
    if meta.get("units") != "mm":
        errors.append(f"SSOT units must be 'mm', got {meta.get('units')}")

    pr = spec.get("principalDimensionsMm", {})
    loa = float(pr.get("lengthOverall", 0))
    hull_len = float(pr.get("hullLength", 0))
    beam = float(pr.get("beamMax", 0))
    height = float(pr.get("heightOverall", 0))
    draft = float(pr.get("draft", 0))

    if not (950.0 <= loa <= 1100.0):
        errors.append(f"lengthOverall={loa}mm outside 1:50 target window [950, 1100]mm")
    if abs((float(pr["xForeExtreme"]) - float(pr["xAftExtreme"])) - loa) > 0.01:
        errors.append("xForeExtreme - xAftExtreme does not match lengthOverall")
    if abs((float(pr["xStempostFore"]) - float(pr["xSternpostAft"])) - hull_len) > 0.01:
        errors.append("xStempostFore - xSternpostAft does not match hullLength")
    if not (150.0 <= beam <= 280.0):
        errors.append(f"beamMax={beam}mm out of realistic 1:50 galleon range")
    if not (700.0 <= height <= 950.0):
        errors.append(f"heightOverall={height}mm out of realistic 1:50 tall-ship range")
    if not (60.0 <= draft <= 140.0):
        errors.append(f"draft={draft}mm out of realistic range")

    mfg = spec.get("manufacturing", {})
    for key, item in mfg.get("lumberLibraryMm", {}).items():
        if float(item.get("thickness", 0)) <= 0.0:
            errors.append(f"Lumber `{key}` must have positive thickness")
    tol = mfg.get("tolerancesMm", {})
    if not (0.05 <= float(tol.get("laserKerf", 0)) <= 0.30):
        errors.append("laserKerf tolerance out of realistic [0.05, 0.30]mm range")
    if not (0.02 <= float(tol.get("slotFitClearance", 0)) <= 0.30):
        errors.append("slotFitClearance out of realistic [0.02, 0.30]mm range")
    if float(tol.get("minSlotWallThickness", 0)) < 3.0:
        errors.append("minSlotWallThickness must be >= 3.0mm for structural plywood integrity")
    if not (0.0 < float(tol.get("blueprintMaxError", 0)) <= 0.10):
        errors.append("blueprintMaxError must be in (0, 0.10]mm")

    stations = spec.get("hullLines", {}).get("stations", [])
    if len(stations) != 17:
        errors.append(f"Expected exactly 17 bulkhead stations, found {len(stations)}")
    else:
        expected_ids = [f"BH-{i:02d}" for i in range(1, 18)]
        actual_ids = [s.get("id") for s in stations]
        if actual_ids != expected_ids:
            errors.append(f"Station IDs mismatch: expected BH-01..BH-17, got {actual_ids}")
        xs = [float(s["xMm"]) for s in stations]
        strictly_dec = all(xs[i] > xs[i + 1] for i in range(len(xs) - 1))
        strictly_inc = all(xs[i] < xs[i + 1] for i in range(len(xs) - 1))
        if not (strictly_dec or strictly_inc):
            errors.append("Station xMm values must be strictly monotonic")
        max_hb = max(float(s["halfBeamMm"]) for s in stations)
        if abs(2.0 * max_hb - beam) > 0.2:
            errors.append(f"Max station full beam ({2.0 * max_hb:.2f}mm) != beamMax ({beam:.2f}mm)")
        for st in stations:
            if not (float(st["zKeelMm"]) <= float(st["zRabbetMm"]) < float(st["zMaxBeamMm"]) < float(st["zSheerMm"])):
                errors.append(f"Station {st['id']} has invalid vertical ordering")
            if float(st["gunwaleHalfBeamMm"]) > float(st["halfBeamMm"]) + 0.01:
                errors.append(f"Station {st['id']} gunwaleHalfBeamMm exceeds halfBeamMm")

    ordn = spec.get("decksAndOrdnance", {}).get("ordnance", {})
    lower_ports = ordn.get("lowerDeckPorts", [])
    upper_ports = ordn.get("upperDeckPorts", [])
    total_guns = int(ordn.get("totalGuns", 0))
    computed_guns = 2 * (len(lower_ports) + len(upper_ports))
    if not (24 <= total_guns <= 32):
        errors.append(f"totalGuns={total_guns} outside target range [24, 32]")
    if total_guns != computed_guns:
        errors.append(f"totalGuns={total_guns} != 2 * (lower + upper) = {computed_guns}")

    hull = HullLines(spec)
    port_h = float(ordn["portSizeMm"]["height"])
    for port in lower_ports + upper_ports:
        px, pz = float(port["xMm"]), float(port["zMm"])
        p = hull.params_at_x(px)
        if pz - 0.5 * port_h <= draft + 2.0:
            errors.append(f"Gunport {port['id']} too close to or below waterline Z={draft}mm")
        if pz + 0.5 * port_h >= p.z_sheer_mm - 2.0:
            errors.append(f"Gunport {port['id']} clips or exceeds hull sheer Z={p.z_sheer_mm:.1f}mm")

    lanterns = spec.get("sternCastle", {}).get("lanterns", [])
    if len(lanterns) != 3:
        errors.append(f"Expected 3 stern lanterns, found {len(lanterns)}")
    else:
        center = [l for l in lanterns if abs(float(l["yMm"])) < 1e-3]
        flanks = [l for l in lanterns if abs(float(l["yMm"])) >= 1e-3]
        if len(center) != 1 or len(flanks) != 2:
            errors.append("Stern lanterns must consist of 1 centerline + 2 flanking lanterns")
        elif any(float(center[0]["heightMm"]) <= float(f["heightMm"]) for f in flanks):
            errors.append("Center stern lantern must be taller than flanking pair")

    spars = spec.get("mastsAndSpars", {})
    masts = spars.get("masts", [])
    if "bowsprit" not in spars:
        errors.append("Missing bowsprit specification")
    if len(masts) != 3:
        errors.append(f"Expected 3 masts (Fore, Main, Mizzen), found {len(masts)}")
    else:
        max_truck = max(float(m["truckZMm"]) for m in masts)
        if abs(max_truck - height) > 0.1:
            errors.append(f"Max mast truckZMm ({max_truck}mm) != heightOverall ({height}mm)")
        if abs(float(spars["bowsprit"]["tipXMm"]) - float(pr["xForeExtreme"])) > 0.1:
            errors.append("Bowsprit tipXMm must match xForeExtreme")

    _validate_decks_and_clearances(spec, hull, errors)
    _validate_sprint1_fabrication(spec, errors)
    _validate_sprint2_hull_and_fittings(spec, hull, errors)
    _validate_sprint3_rigging_and_sails(spec, errors)
    _validate_sprint5_micro_carving(spec, errors)
    _validate_sprint6_painting_and_led(spec, errors)
    _validate_sprint7_living_animations(spec, hull, errors)
    return errors


def _validate_sprint7_living_animations(spec: dict[str, Any], hull: HullLines, errors: list[str]) -> None:
    """Validate Sprint 7 Living Ship Animations & Moonlight Ocean SSOT section."""
    from sprint7_animations import validate_sprint7_spec

    _, s7_errs = validate_sprint7_spec(spec, hull)
    errors.extend(s7_errs)


def _validate_sprint6_painting_and_led(spec: dict[str, Any], errors: list[str]) -> None:
    """Validate Sprint 6 3 paint schemes (14 canonical slots) & 4-zone 5V LED electrical SSOT section."""
    s6 = spec.get("sprint6PaintingAndLighting")
    if not isinstance(s6, dict):
        errors.append("Missing `sprint6PaintingAndLighting` section in shared/ship_spec.json")
        return
    from sprint6_paint_and_led import evaluate_led_circuit, validate_paint_schemes, validate_wire_routing

    _, led_errs = evaluate_led_circuit(spec)
    _, paint_errs = validate_paint_schemes(spec)
    _, route_errs = validate_wire_routing(spec)
    errors.extend(led_errs + paint_errs + route_errs)


def validate_bom_rules() -> list[str]:
    """Validate `specs/bom_rules.json` integrity and complete SSOT rigging line-diameter coverage."""
    errors: list[str] = []
    bom = load_bom_rules()
    spec = load_ship_spec()

    for name, factor in bom.get("wasteFactors", {}).items():
        if not (1.0 < float(factor) <= 1.5):
            errors.append(f"BOM waste factor `{name}`={factor} outside (1.0, 1.5]")
    for name, sheet in bom.get("lumberSheetsMm", {}).items():
        if float(sheet.get("widthMm", 0)) <= 0 or float(sheet.get("heightMm", 0)) <= 0:
            errors.append(f"BOM sheet `{name}` has non-positive dimensions")

    dias = [round(float(d), 3) for d in bom.get("riggingLineDiametersMm", [])]
    if len(dias) < 3 or any(d <= 0 for d in dias):
        errors.append("BOM riggingLineDiametersMm must contain >= 3 positive line diameters")

    bom_set = set(dias)
    rig = spec.get("riggingAndSails", {})
    for sg in rig.get("shroudGroups", []):
        d = round(float(sg["lineDiaMm"]), 3)
        if d not in bom_set:
            errors.append(f"Shroud group {sg['mastId']} lineDiaMm={d}mm missing from bom_rules.json riggingLineDiametersMm")
    for stay in rig.get("stays", []):
        d = round(float(stay["lineDiaMm"]), 3)
        if d not in bom_set:
            errors.append(f"Stay {stay['id']} lineDiaMm={d}mm missing from bom_rules.json riggingLineDiametersMm")
    return errors


def main() -> int:
    errors = validate_ship_spec() + validate_bom_rules()
    if errors:
        print("SSOT SCHEMA VALIDATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1
    spec = load_ship_spec()
    pr = spec["principalDimensionsMm"]
    print(
        f"OK: SSOT schema & BOM rules validated "
        f"(1:50 Obsidian Pearl | LOA={pr['lengthOverall']}mm, Hull={pr['hullLength']}mm, "
        f"Beam={pr['beamMax']}mm, H={pr['heightOverall']}mm, 17 stations, "
        f"{spec['decksAndOrdnance']['ordnance']['totalGuns']} guns, 3 lanterns, all clearances green)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
