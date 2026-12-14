"""
Pure-Python Painting, Weathering & 4-Zone 5V LED Electrical Solver for DreamShipyard Sprint 6.

Strictly isolated from `bpy` and `bmesh` so all electrical Ohm's Law validations,
paint scheme audits, wire-routing geometry checks, and Extension Pack B BOM/catalog
builders run cleanly in pure Python CI.
"""
from __future__ import annotations

import math
import os
import re
import sys
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from hull_lines import HullLines
from ship_spec import clamp, deck_z_at_mm, load_bom_rules, load_ship_spec

HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
REQUIRED_SCHEME_IDS = ("obsidian_weathered", "admiralty_natural", "storm_battleworn")
REQUIRED_LED_ZONE_IDS = ("LED-ZONE-01", "LED-ZONE-02", "LED-ZONE-03", "LED-ZONE-04")
REQUIRED_LED_MODES = ("flicker", "steady", "off")


def hex_to_srgb_01(hex_color: str) -> tuple[float, float, float]:
    """Convert `#RRGGBB` string into normalized sRGB `(r, g, b)` floats in `[0.0, 1.0]`."""
    if not isinstance(hex_color, str) or not HEX_COLOR_RE.match(hex_color):
        raise ValueError(f"Invalid hex color: {hex_color!r}")
    r = int(hex_color[1:3], 16) / 255.0
    g = int(hex_color[3:5], 16) / 255.0
    b = int(hex_color[5:7], 16) / 255.0
    return (r, g, b)


def srgb_to_linear_channel(c: float) -> float:
    """Convert one sRGB channel `[0..1]` to linear-light RGB."""
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_to_linear_rgba(hex_color: str, alpha: float = 1.0) -> tuple[float, float, float, float]:
    """Convert `#RRGGBB` sRGB color into Blender linear-light `(r, g, b, a)`."""
    r, g, b = hex_to_srgb_01(hex_color)
    return (srgb_to_linear_channel(r), srgb_to_linear_channel(g), srgb_to_linear_channel(b), alpha)


def relative_luminance_srgb(hex_color: str) -> float:
    """Return WCAG relative linear luminance in `[0.0, 1.0]` for `#RRGGBB`."""
    r, g, b, _ = hex_to_linear_rgba(hex_color)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def evaluate_flicker_factor(
    t_sec: float,
    zone_id: str,
    flicker_cfg: dict[str, Any],
) -> float:
    """Deterministic multi-frequency harmonic candlelight flicker factor matching WebGL2."""
    base = float(flicker_cfg["baseIntensity"])
    amp = float(flicker_cfg["amplitude"])
    lo = float(flicker_cfg["minFactor"])
    hi = float(flicker_cfg["maxFactor"])
    harmonics = [float(f) for f in flicker_cfg["harmonicsHz"]]
    weights = [float(w) for w in flicker_cfg["weights"]]
    phase = float(flicker_cfg.get("zonePhaseOffsetsRad", {}).get(zone_id, 0.0))

    wave = 0.0
    for idx, (freq, weight) in enumerate(zip(harmonics, weights)):
        wave += weight * math.sin(2.0 * math.pi * freq * t_sec + phase + idx * 1.17)
    return clamp(base + amp * wave, lo, hi)


def evaluate_led_circuit(spec: dict[str, Any] | None = None) -> tuple[dict[str, Any], list[str]]:
    """Run strict Ohm's Law, power dissipation & conduit fill calculations across all 4 LED zones."""
    data = spec if spec is not None else load_ship_spec()
    s6 = data.get("sprint6PaintingAndLighting", {})
    led = s6.get("ledLightingSystem", {})
    errors: list[str] = []

    v_supply = float(led.get("supplyVoltageV", 0.0))
    if abs(v_supply - 5.0) > 1e-4:
        errors.append(f"LED supplyVoltageV must be 5.0V, got {v_supply}V")

    i_lo, i_hi = [float(v) for v in led.get("branchCurrentRangeMa", [5.0, 20.0])]
    max_p_r = float(led.get("maxResistorPowerW", 0.08))
    rated_p_r = float(led.get("resistorRatedPowerW", 0.125))
    max_total_ma = float(led.get("maxTotalCurrentMa", 180.0))
    quiescent_ma = float(led.get("controllerQuiescentCurrentMa", 15.0))

    zones_in = led.get("zones", [])
    seen_ids = [str(z.get("zoneId", "")) for z in zones_in]
    if tuple(seen_ids) != REQUIRED_LED_ZONE_IDS:
        errors.append(f"Expected LED zones {REQUIRED_LED_ZONE_IDS}, found {tuple(seen_ids)}")

    zone_reports: list[dict[str, Any]] = []
    total_leds = 0
    total_led_ma = 0.0

    for z in zones_in:
        zid = str(z["zoneId"])
        count = int(z["ledCount"])
        vf = float(z["forwardVoltageV"])
        r_ohm = float(z["resistorOhm"])
        r_rated = float(z.get("resistorRatingW", rated_p_r))
        if count <= 0 or r_ohm <= 0.0 or vf <= 0.0 or vf >= v_supply:
            errors.append(f"{zid}: invalid count={count}, Vf={vf}V, R={r_ohm} Ohm")
            continue

        v_res = v_supply - vf
        i_branch_a = v_res / r_ohm
        i_branch_ma = i_branch_a * 1000.0
        p_res_w = (i_branch_a ** 2) * r_ohm
        zone_ma = i_branch_ma * count
        zone_power_w = v_supply * (zone_ma / 1000.0)

        if not (i_lo <= i_branch_ma <= i_hi):
            errors.append(f"{zid}: branch current {i_branch_ma:.2f} mA outside [{i_lo}, {i_hi}] mA")
        if p_res_w >= max_p_r:
            errors.append(f"{zid}: resistor dissipation {p_res_w:.4f} W >= safety cap {max_p_r:.3f} W")
        if p_res_w >= r_rated * 0.65:
            errors.append(f"{zid}: resistor dissipation {p_res_w:.4f} W lacks thermal derating vs {r_rated} W")

        exp_ma = z.get("expectedBranchCurrentMa")
        if exp_ma is not None and abs(i_branch_ma - float(exp_ma)) > 0.05:
            errors.append(f"{zid}: computed If={i_branch_ma:.2f} mA mismatches SSOT expected {exp_ma} mA")
        exp_pw = z.get("expectedResistorPowerW")
        if exp_pw is not None and abs(p_res_w - float(exp_pw)) > 0.002:
            errors.append(f"{zid}: computed P_R={p_res_w:.4f} W mismatches SSOT expected {exp_pw} W")

        total_leds += count
        total_led_ma += zone_ma
        zone_reports.append({
            "zoneId": zid,
            "labelZh": str(z["labelZh"]),
            "labelEn": str(z["labelEn"]),
            "ledPackage": str(z["ledPackage"]),
            "colorTempK": int(z["colorTempK"]),
            "colorHex": str(z["colorHex"]),
            "ledCount": count,
            "forwardVoltageV": vf,
            "resistorOhm": r_ohm,
            "resistorRatingW": r_rated,
            "branchCurrentMa": round(i_branch_ma, 2),
            "resistorPowerW": round(p_res_w, 4),
            "zoneTotalCurrentMa": round(zone_ma, 2),
            "zonePowerW": round(zone_power_w, 4),
        })

    grand_total_ma = round(total_led_ma + quiescent_ma, 2)
    grand_total_w = round(v_supply * grand_total_ma / 1000.0, 4)
    if grand_total_ma > max_total_ma:
        errors.append(f"Total 5V current {grand_total_ma:.2f} mA exceeds limit {max_total_ma:.1f} mA")

    # Conduit fill check against Sprint 2 3.0mm sternpost chase
    s2_chase = float(data["sprint2HullAndFittings"]["sternAndLanternsMm"]["ledWireChannelDiaMm"])
    conduit_mm = float(led.get("conduitDiameterMm", 0.0))
    wire_mm = float(led.get("magnetWireDiaMm", 0.15))
    if abs(conduit_mm - s2_chase) > 1e-4:
        errors.append(f"Sprint 6 conduitDiameterMm ({conduit_mm}mm) != Sprint 2 ledWireChannelDiaMm ({s2_chase}mm)")

    # Worst-case 2 wires per zone (8 enameled wires, ~0.18mm OD incl. enamel) through 3.0mm chase
    wire_od_mm = wire_mm + 0.03
    wire_count_chase = 2 * len(zone_reports)
    bundle_area_mm2 = wire_count_chase * math.pi * ((0.5 * wire_od_mm) ** 2)
    conduit_area_mm2 = math.pi * ((0.5 * conduit_mm) ** 2)
    fill_pct = (bundle_area_mm2 / max(1e-6, conduit_area_mm2)) * 100.0
    if fill_pct > 25.0:
        errors.append(f"Sternpost conduit fill {fill_pct:.1f}% exceeds 25% easy-pull threshold")

    # Validate LED modes & flicker wave bounds
    modes = led.get("modes", {})
    for req_m in REQUIRED_LED_MODES:
        if req_m not in modes:
            errors.append(f"Missing LED mode `{req_m}` in sprint6PaintingAndLighting.ledLightingSystem.modes")
    if "flicker" in modes:
        fl = modes["flicker"]
        w_sum = sum(float(w) for w in fl.get("weights", []))
        if abs(w_sum - 1.0) > 1e-3:
            errors.append(f"Flicker harmonic weights must sum to 1.0, got {w_sum:.4f}")
        for zid in REQUIRED_LED_ZONE_IDS:
            for k in range(40):
                val = evaluate_flicker_factor(k * 0.13, zid, fl)
                if not (float(fl["minFactor"]) <= val <= float(fl["maxFactor"])):
                    errors.append(f"Flicker factor out of bounds for {zid}: {val}")
                    break

    summary = {
        "supplyVoltageV": v_supply,
        "totalLedCount": total_leds,
        "totalLedCurrentMa": round(total_led_ma, 2),
        "controllerQuiescentCurrentMa": quiescent_ma,
        "totalSystemCurrentMa": grand_total_ma,
        "totalSystemPowerW": grand_total_w,
        "maxAllowedCurrentMa": max_total_ma,
        "conduitDiameterMm": conduit_mm,
        "magnetWireDiaMm": wire_mm,
        "conduitFillPct": round(fill_pct, 2),
        "zones": zone_reports,
    }
    return summary, errors


def validate_paint_schemes(spec: dict[str, Any] | None = None) -> tuple[dict[str, Any], list[str]]:
    """Validate all 3 museum paint schemes, 15 canonical PBR slots, non-dead-black rule & recipes."""
    data = spec if spec is not None else load_ship_spec()
    s6 = data.get("sprint6PaintingAndLighting", {})
    canonical_slots = list(s6.get("canonicalMaterialSlots", []))
    schemes = s6.get("paintSchemes", {})
    errors: list[str] = []

    if len(canonical_slots) != 15:
        errors.append(f"Expected 15 canonical material slots, found {len(canonical_slots)}")
    if s6.get("defaultScheme") != "obsidian_weathered":
        errors.append(f"Expected defaultScheme='obsidian_weathered', got {s6.get('defaultScheme')!r}")

    stats: dict[str, Any] = {"schemes": {}}
    for sid in REQUIRED_SCHEME_IDS:
        sc = schemes.get(sid)
        if not isinstance(sc, dict):
            errors.append(f"Missing paint scheme `{sid}`")
            continue
        slots = sc.get("materialSlots", {})
        missing = [k for k in canonical_slots if k not in slots]
        if missing:
            errors.append(f"Scheme `{sid}` missing material slots: {missing}")

        min_lum = 1.0
        for slot_name, cfg in slots.items():
            hx = str(cfg.get("baseColorHex", ""))
            if not HEX_COLOR_RE.match(hx):
                errors.append(f"Scheme `{sid}` slot `{slot_name}` invalid hex: {hx!r}")
                continue
            if hx.lower() == "#000000":
                errors.append(f"Scheme `{sid}` slot `{slot_name}` violates non-dead-black rule (#000000 forbidden)")
            lum = relative_luminance_srgb(hx)
            min_lum = min(min_lum, lum)
            if lum < 0.004:
                errors.append(f"Scheme `{sid}` slot `{slot_name}` ({hx}) luminance {lum:.4f} too dark (< 0.004)")

            rough = float(cfg.get("roughness", -1.0))
            metal = float(cfg.get("metalness", -1.0))
            if not (0.05 <= rough <= 0.98):
                errors.append(f"Scheme `{sid}` slot `{slot_name}` roughness {rough} outside [0.05, 0.98]")
            if not (0.0 <= metal <= 1.0):
                errors.append(f"Scheme `{sid}` slot `{slot_name}` metalness {metal} outside [0.0, 1.0]")

        if sid == "obsidian_weathered" and "hull_outer" in slots:
            if str(slots["hull_outer"]["baseColorHex"]).lower() != "#1e1c1b":
                errors.append(f"obsidian_weathered.hull_outer must be rich charcoal-ebony #1e1c1b, got {slots['hull_outer']['baseColorHex']}")

        if "rigging" in slots and "running_rigging" in slots:
            st_lum = relative_luminance_srgb(slots["rigging"]["baseColorHex"])
            rn_lum = relative_luminance_srgb(slots["running_rigging"]["baseColorHex"])
            if rn_lum <= st_lum * 2.0:
                errors.append(
                    f"Scheme `{sid}` running_rigging ({slots['running_rigging']['baseColorHex']}) must visibly contrast "
                    f"against tarred standing rigging ({slots['rigging']['baseColorHex']})"
                )

        recipes = sc.get("recipes", [])
        if len(recipes) < 4:
            errors.append(f"Scheme `{sid}` requires >= 4 hobbyist paint recipes, found {len(recipes)}")
        stats["schemes"][sid] = {
            "slotCount": len(slots),
            "recipeCount": len(recipes),
            "minLuminance": round(min_lum, 4),
            "hullHex": slots.get("hull_outer", {}).get("baseColorHex"),
            "hullRoughness": slots.get("hull_outer", {}).get("roughness"),
        }

    # Verify visual differentiation across the 3 schemes
    if all(sid in schemes for sid in REQUIRED_SCHEME_IDS):
        obs_lum = relative_luminance_srgb(schemes["obsidian_weathered"]["materialSlots"]["hull_outer"]["baseColorHex"])
        adm_lum = relative_luminance_srgb(schemes["admiralty_natural"]["materialSlots"]["hull_outer"]["baseColorHex"])
        obs_r = float(schemes["obsidian_weathered"]["materialSlots"]["hull_outer"]["roughness"])
        stm_r = float(schemes["storm_battleworn"]["materialSlots"]["hull_outer"]["roughness"])
        if adm_lum <= obs_lum * 4.0:
            errors.append("Admiralty Natural Wood hull must be substantially lighter than Obsidian Weathered hull")
        if stm_r >= obs_r - 0.15:
            errors.append("Storm & Battleworn wet hull must have noticeably lower roughness (rain sheen) than Obsidian Weathered")

    return stats, errors


def validate_wire_routing(spec: dict[str, Any] | None = None) -> tuple[dict[str, Any], list[str]]:
    """Verify LED wire polylines enter via real X=-155mm aft pedestal, match Sprint 2 chase & clear cutaway."""
    data = spec if spec is not None else load_ship_spec()
    hull = HullLines(data)
    decks = {d["id"]: d for d in data["decksAndOrdnance"]["decks"]}
    dk_w = decks["DK-02_weather_deck"]
    led = data["sprint6PaintingAndLighting"]["ledLightingSystem"]
    routes = led.get("wireRoutingMm", {})
    errors: list[str] = []

    required_routes = (
        "plinthToSternEntry",
        "sternChaseToLanterns",
        "binnacleBranchZone03",
        "pobHullTrunkToBinnacleAndCutaway",
        "cutawayBranchAftZone04",
        "cutawayBranchForeZone04",
    )
    for rk in required_routes:
        if len(routes.get(rk, [])) < 2:
            errors.append(f"Missing or incomplete LED wire route `{rk}`")

    s2_pts = data["sprint2HullAndFittings"]["sternAndLanternsMm"]["ledWireRoutePointsXZ"]
    s6_chase = routes.get("sternChaseToLanterns", [])
    s6_xz = [[float(p[0]), float(p[2])] for p in s6_chase]
    if s6_xz != list(reversed([[float(p[0]), float(p[1])] for p in s2_pts])):
        errors.append("sternChaseToLanterns waypoints must align strictly with Sprint 2 ledWireRoutePointsXZ")

    # Verify plinthToSternEntry rises through real aft cradle pedestal (X in [-162, -148], |Y| <= 50)
    plinth_pts = routes.get("plinthToSternEntry", [])
    pedestal_riser_ok = False
    for a, b in zip(plinth_pts, plinth_pts[1:]):
        if float(a[2]) < 0.0 and float(b[2]) > 0.0:
            if -162.0 <= float(a[0]) <= -148.0 and -162.0 <= float(b[0]) <= -148.0 and abs(float(a[1])) <= 50.0:
                pedestal_riser_ok = True
            else:
                errors.append(f"plinthToSternEntry crosses Z=0 outside real X=-155mm aft pedestal: {a} -> {b}")
    if not pedestal_riser_ok:
        errors.append("plinthToSternEntry must include a vertical riser through the real X=-155mm aft cradle pedestal")

    # Verify under-plinth USB-C recessed cable exit groove connects pocket to plinth aft exterior (-270mm)
    groove = led.get("plinthCavityMm", {}).get("usbCCableExitGrooveMm", {})
    if float(groove.get("xStartMm", 0.0)) != -110.0 or float(groove.get("xEndMm", 0.0)) != -270.0:
        errors.append("plinthCavityMm.usbCCableExitGrooveMm must connect pocket aft wall (-110mm) to plinth aft face (-270mm)")

    # Verify POB trunk stays inside hull envelope and cleanly outboard/below DK-CUTAWAY-MAIN lid
    cut = data["sprint2HullAndFittings"]["camberedDecksAndCutawayMm"]["removableCutaway"]
    cx0, cx1 = float(cut["xMinMm"]), float(cut["xMaxMm"])
    y_stbd_cut = float(cut["yStbdMm"])
    trunk = routes.get("pobHullTrunkToBinnacleAndCutaway", [])
    total_len_mm = 0.0
    for route_pts in routes.values():
        for a, b in zip(route_pts, route_pts[1:]):
            total_len_mm += math.dist(a, b)

    for idx, pt in enumerate(trunk):
        px, py, pz = float(pt[0]), float(pt[1]), float(pt[2])
        hb = hull.half_breadth_at(px, pz)
        if abs(py) > hb - 3.0:
            errors.append(f"pobHullTrunk point[{idx}] ({px},{py},{pz}) approaches/exits hull half-breadth {hb:.1f}mm")
        if cx0 <= px <= cx1:
            if py > y_stbd_cut - 2.0:
                errors.append(f"pobHullTrunk point[{idx}] Y={py:.1f}mm encroaches cutaway opening (yStbdMm={y_stbd_cut:.1f}mm)")
            z_dk = deck_z_at_mm(dk_w, px, py, hull.params_at_x(px).half_beam_mm)
            if pz > z_dk - 4.0:
                errors.append(f"pobHullTrunk point[{idx}] Z={pz:.1f}mm encroaches removable cutaway lid (deck Z={z_dk:.1f}mm)")

    return {"totalWireRunMm": round(total_len_mm, 1), "routeCount": len(routes)}, errors


def build_sprint6_catalog_and_bom(
    spec: dict[str, Any] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return `(sprint6_parts_list, sprint6_bom_rows)` for Extension Pack B from SSOT & bom_rules.json."""
    data = spec if spec is not None else load_ship_spec()
    bom_rules = load_bom_rules()
    prices = {k: float(v) for k, v in bom_rules.get("taobaoEstimatedUnitPricesCny", {}).items()}
    led_summary, _ = evaluate_led_circuit(data)

    diag_led = "blueprints/sprint6/diagrams/led_wiring_schematic.svg"
    diag_paint = "blueprints/sprint6/diagrams/paint_swatch_and_weathering_map.svg"
    guide_ref = "docs/PAINTING_GUIDE.md"

    parts: list[dict[str, Any]] = [
        {
            "partId": "LED-SW-MAG",
            "category": "led_control",
            "bomItemId": "BOM-S6-LED-CTRL",
            "auxiliaryBomIds": [],
            "diagramRef": diag_led,
            "guideRef": guide_ref,
            "sizeSpecMm": "Concealed magnetic reed/Hall switch in PLINTH-BASE-01 behind PE-NAMEPLATE",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "LED-DRV-PWM",
            "category": "led_control",
            "bomItemId": "BOM-S6-LED-CTRL",
            "auxiliaryBomIds": [],
            "diagramRef": diag_led,
            "guideRef": guide_ref,
            "sizeSpecMm": f"5.0V USB-C + 4-ch candle-flicker PWM driver ({led_summary['totalSystemCurrentMa']:.2f} mA total)",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "LED-ZONE-01",
            "category": "led_zone",
            "bomItemId": "BOM-S6-LED-SMDS",
            "auxiliaryBomIds": ["BOM-S6-LED-WIRE-RES"],
            "diagramRef": diag_led,
            "guideRef": guide_ref,
            "sizeSpecMm": "3x 0603 2200K warm-amber SMD + 3x 200 Ohm 1/8W (If=15.0mA, PR=0.045W)",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "LED-ZONE-02",
            "category": "led_zone",
            "bomItemId": "BOM-S6-LED-SMDS",
            "auxiliaryBomIds": ["BOM-S6-LED-WIRE-RES"],
            "diagramRef": diag_led,
            "guideRef": guide_ref,
            "sizeSpecMm": "4x 0805 2700K warm-white SMD + 4x 220 Ohm 1/8W (If=10.0mA, PR=0.022W)",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "LED-ZONE-03",
            "category": "led_zone",
            "bomItemId": "BOM-S6-LED-SMDS",
            "auxiliaryBomIds": ["BOM-S6-LED-WIRE-RES"],
            "diagramRef": diag_led,
            "guideRef": guide_ref,
            "sizeSpecMm": "1x 0402 2200K pre-wired amber SMD + 330 Ohm 1/8W (If=9.09mA, PR=0.027W)",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "LED-ZONE-04",
            "category": "led_zone",
            "bomItemId": "BOM-S6-LED-SMDS",
            "auxiliaryBomIds": ["BOM-S6-LED-WIRE-RES"],
            "diagramRef": diag_led,
            "guideRef": guide_ref,
            "sizeSpecMm": "2x 0805 2400K warm-amber SMD + 2x 220 Ohm 1/8W (If=13.18mA, PR=0.038W)",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "LED-BINNACLE-GLOW",
            "category": "led_hardware",
            "bomItemId": "BOM-S6-LED-WIRE-RES",
            "auxiliaryBomIds": [],
            "diagramRef": diag_led,
            "guideRef": guide_ref,
            "sizeSpecMm": "5.4 x 5.2 x 5.4 mm brass-hooded compass binnacle lamp housing + 0402 emitter",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "LED-CUTAWAY-LANTERN-01",
            "category": "led_hardware",
            "bomItemId": "BOM-S6-LED-WIRE-RES",
            "auxiliaryBomIds": [],
            "diagramRef": diag_led,
            "guideRef": guide_ref,
            "sizeSpecMm": "dia 5.6 x H8.8 mm fore lower gun-deck beam hanging lantern under BEAM-02",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "LED-CUTAWAY-LANTERN-02",
            "category": "led_hardware",
            "bomItemId": "BOM-S6-LED-WIRE-RES",
            "auxiliaryBomIds": [],
            "diagramRef": diag_led,
            "guideRef": guide_ref,
            "sizeSpecMm": "dia 5.6 x H8.8 mm aft lower gun-deck beam hanging lantern under BEAM-06",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "FINISH-WOOD-SCHEME",
            "category": "paint_finish",
            "bomItemId": "BOM-S6-WOOD-STAIN",
            "auxiliaryBomIds": ["BOM-S6-BRUSH-TOOLS"],
            "diagramRef": diag_paint,
            "guideRef": guide_ref,
            "sizeSpecMm": "3-scheme museum wood stain, India ink, tung oil & matte varnish system",
            "packageTier": "upgrade_pack_b",
        },
        {
            "partId": "FINISH-MINI-ACRYLIC",
            "category": "paint_finish",
            "bomItemId": "BOM-S6-MINI-PAINTS",
            "auxiliaryBomIds": ["BOM-S6-BRUSH-TOOLS"],
            "diagramRef": diag_paint,
            "guideRef": guide_ref,
            "sizeSpecMm": "1:50 Captain Jackdaw (35.6mm), Monkey & Baroque relief acrylic & wash set",
            "packageTier": "upgrade_pack_b",
        },
    ]

    raw_bom = [
        (
            "BOM-S6-WOOD-STAIN",
            "upgrade_pack_b_finish",
            "Wood Stain, India Ink, Pure Tung Oil, Beeswax & Ultra-Matte Varnish Kit",
            "3x 100ml stain/ink/oil + 60ml matte varnish",
            1,
            1,
            "kit",
            "[Optional Upgrade Pack B] Supports all 3 hull/deck/sail schemes (Obsidian / Admiralty / Storm)",
        ),
        (
            "BOM-S6-MINI-PAINTS",
            "upgrade_pack_b_paint",
            "Vallejo Model Color & Tamiya Miniature Acrylics, Primer & Sepia/Black Wash Set",
            "12x 17ml acrylics + 60ml grey primer + 2 washes",
            1,
            1,
            "set",
            "[Optional Upgrade Pack B] Hand-painting 35.6mm Captain Jackdaw, 8.5mm Monkey, Baroque reliefs & brass patina",
        ),
        (
            "BOM-S6-BRUSH-TOOLS",
            "upgrade_pack_b_tools",
            "Sable Miniature Detail Brushes (#000/#0/#2 + Drybrush), Wet Palette & Sanding Sponges",
            "5 brushes + wet palette + 400#-2000# sponges",
            1,
            1,
            "kit",
            "[Optional Upgrade Pack B] Precision glazing, wood-grain drybrushing & resin prep consumables",
        ),
        (
            "BOM-S6-LED-CTRL",
            "upgrade_pack_b_led",
            "5V USB-C Breakout + Concealed Magnetic Reed Switch + Candle-Flicker PWM Driver & Magnet",
            "5.0V USB-C + SS14 diode + reed switch + PWM",
            1,
            1,
            "set",
            "[Optional Upgrade Pack B] Installs inside PLINTH-BASE-01 cavity; wave magnet by PE-NAMEPLATE to cycle Flicker/Steady/Off",
        ),
        (
            "BOM-S6-LED-SMDS",
            "upgrade_pack_b_led",
            "Pre-Wired Warm SMD LEDs: 3x 0603 (2200K) + 4x 0805 (2700K) + 1x 0402 (2200K) + 2x 0805 (2400K)",
            "10 active SMD LEDs (14 pcs w/ 1.4x spare)",
            10,
            14,
            "pcs",
            "[Optional Upgrade Pack B] Parallel 4-zone warm candlelight array (135.45 mA total @ 5.0V <= 180 mA)",
        ),
        (
            "BOM-S6-LED-WIRE-RES",
            "upgrade_pack_b_led",
            "1/8W Metal-Film Resistors (200/220/330 Ohm), 0.15mm Enameled Magnet Wire, Shrink Tube & Beam Lanterns",
            "20x 1/8W resistors + 10m 0.15mm wire + fittings",
            1,
            1,
            "kit",
            "[Optional Upgrade Pack B] Routes through Sprint 2 3.0mm sternpost chase & POB skeleton clear of cutaway lid",
        ),
    ]

    bom_rows: list[dict[str, Any]] = []
    for iid, cat, mat, sp_mm, net_q, rec_q, unit, note in raw_bom:
        u_cny = prices.get(iid, 25.0)
        sub_cny = round(float(rec_q) * u_cny, 2)
        bom_rows.append({
            "sprint": 6,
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
