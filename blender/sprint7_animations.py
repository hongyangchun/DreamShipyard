"""
Pure-Python SSOT Solver & Validator for DreamShipyard Sprint 7 (Extension Pack C):
WebGL2 Living Ship Animations & Moonlight Ocean Mode.

NEVER imports `bpy` or `bmesh`. All dimensional values are strictly in millimeters (`mm`)
matching `shared/ship_spec.json`, with explicit Three.js Y-up (`mm -> m`) conversion helpers
(`Blender (x, y, z) -> Three.js (x, z, -y)`).
"""
from __future__ import annotations

import math
from typing import Any

from hull_lines import HullLines
from ship_spec import deck_z_at_mm
from sprint2_parts import get_sprint2_ordnance_ports
from sprint3_rigging import mast_section_x_mm

FORBIDDEN_IP_TERMS = ("disney", "jack sparrow", "johnny depp", "jerry bruckheimer")


def blender_mm_to_three_m(pt_mm: list[float] | tuple[float, float, float]) -> list[float]:
    """Convert right-handed Blender mm `(x, y, z)` to glTF/Three.js Y-up meters `(x, z, -y)`."""
    x, y, z = float(pt_mm[0]), float(pt_mm[1]), float(pt_mm[2])
    return [round(x * 0.001, 6) + 0.0, round(z * 0.001, 6) + 0.0, round(-y * 0.001, 6) + 0.0]


def compute_rudder_pivot_mm(spec: dict[str, Any]) -> list[float]:
    """Derive exact rudder pintle hinge pivot `(x, y, z)` in mm from SSOT sternpost & pintle heights."""
    x_aft = float(spec["principalDimensionsMm"]["xSternpostAft"])
    # Four brass pintles at Z = 22, 52, 82, 110 mm -> midpoint Z = 66.0 mm on sternpost aft face
    return [round(x_aft, 3), 0.0, 66.0]


def compute_helm_axle_pivot_mm(spec: dict[str, Any], hull: HullLines) -> list[float]:
    """Derive exact spoked helm wheel axle center `(x, y, z)` in mm from Sprint 2 deck furniture SSOT."""
    hlm = spec["sprint2HullAndFittings"]["deckFurnitureMm"]["helmAndBinnacle"]
    wx = float(hlm["xWheelMm"])
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_q = decks[str(hlm["deckId"])]
    wz = deck_z_at_mm(dk_q, wx, 0.0, hull.params_at_x(wx).half_beam_mm) + 0.22
    w_cz = wz + 19.2
    return [round(wx + 4.4, 3), 0.0, round(w_cz, 3)]


def compute_starboard_broadside_guns(spec: dict[str, Any], hull: HullLines) -> list[dict[str, Any]]:
    """Compute ordered starboard battery guns (fore-to-aft ripple) with exact SSOT muzzle coordinates."""
    ordn = spec["decksAndOrdnance"]["ordnance"]
    cs = ordn["cannonSpecMm"]
    lower_ports, upper_ports = get_sprint2_ordnance_ports(spec)
    guns: list[dict[str, Any]] = []

    for tier, ports, prot_key in (
        ("L", lower_ports, "lowerProtrusion"),
        ("U", upper_ports, "upperProtrusion"),
    ):
        protrusion = float(cs[prot_key])
        for idx, gp in enumerate(ports, start=1):
            x_mm = float(gp["xMm"])
            z_mm = float(gp["zMm"])
            y_hull = hull.half_breadth_at(x_mm, z_mm)
            # Starboard is -Y in Blender (+Z in Three.js)
            muzzle_mm = [round(x_mm, 3), round(-(y_hull + protrusion), 3), round(z_mm, 3)]
            tag = f"{tier}{idx:02d}S"
            guns.append({
                "gunTag": tag,
                "tier": tier,
                "barrelNodeName": f"ORD-BARREL-{tag}",
                "carriageNodeName": f"ORD-CAR-{tag}",
                "xMm": round(x_mm, 3),
                "zMm": round(z_mm, 3),
                "muzzlePosMm": muzzle_mm,
                "muzzlePosThreeM": blender_mm_to_three_m(muzzle_mm),
            })

    # Order fore-to-aft (+X -> -X), lower deck slightly ahead of upper deck at equal X for dramatic ripple
    guns.sort(key=lambda g: (-float(g["xMm"]), 0 if g["tier"] == "L" else 1))
    for order_idx, g in enumerate(guns):
        g["rippleIndex"] = order_idx
    return guns


def evaluate_helm_wheel_deg(rudder_angle_deg: float, linkage: dict[str, Any]) -> tuple[float, float]:
    """Clamp rudder angle to `[-max, +max]` and compute coupled helm wheel rotation in degrees."""
    max_rud = float(linkage.get("maxRudderAngleDeg", 30.0))
    ratio = float(linkage.get("gearRatio", 15.0))
    clamped = max(-max_rud, min(max_rud, float(rudder_angle_deg)))
    return clamped, clamped * ratio


def evaluate_cannon_recoil_mm(elapsed_sec: float, salute_cfg: dict[str, Any]) -> float:
    """Evaluate single-gun recoil displacement in mm (0 at t<=0, peak recoilDistanceMm, exact 0.0 at rest)."""
    t = float(elapsed_sec)
    if t <= 0.0:
        return 0.0
    t_out = float(salute_cfg.get("recoilOutSec", 0.14))
    t_ret = float(salute_cfg.get("recoilReturnSec", 0.65))
    dist = float(salute_cfg.get("recoilDistanceMm", 10.5))
    if t >= t_out + t_ret:
        return 0.0
    if t < t_out:
        u = t / max(1e-6, t_out)
        return dist * (1.0 - (1.0 - u) ** 3)
    u = (t - t_out) / max(1e-6, t_ret)
    # Smooth cubic ease-in-out return to exact 0.000 mm
    ease = 3.0 * u * u - 2.0 * u * u * u
    return dist * (1.0 - ease)


def evaluate_stage_drop_offset_mm(progress_01: float, drop_cfg: dict[str, Any]) -> float:
    """Evaluate vertical drop-in offset in mm (`dropHeightMm` at t<=0, damped settle, exact 0.0 at t>=1)."""
    p = float(progress_01)
    h = float(drop_cfg.get("dropHeightMm", 75.0))
    if p <= 0.0:
        return h
    if p >= 1.0:
        return 0.0
    zeta = float(drop_cfg.get("dampingRatio", 0.78))
    omega = float(drop_cfg.get("springOmega", 14.0))
    envelope = math.exp(-zeta * omega * p)
    wd = omega * math.sqrt(max(0.05, 1.0 - zeta * zeta))
    osc = math.cos(wd * p) + (zeta / math.sqrt(max(0.05, 1.0 - zeta * zeta))) * math.sin(wd * p)
    # Smoothly fade residual at p -> 1 so endpoint is exact 0.000 mm
    tail = max(0.0, 1.0 - p)
    return h * envelope * osc * (tail * tail * (3.0 - 2.0 * tail) + (1.0 - tail) * (1.0 - p))


def validate_sprint7_spec(spec: dict[str, Any], hull: HullLines | None = None) -> tuple[dict[str, Any], list[str]]:
    """Validate `sprint7LivingAnimations` SSOT schema, physical pivots, DWL alignment & bounds."""
    errors: list[str] = []
    s7 = spec.get("sprint7LivingAnimations")
    if not isinstance(s7, dict):
        return {}, ["Missing `sprint7LivingAnimations` section in shared/ship_spec.json"]

    hull = hull or HullLines(spec)
    raw_text = str(s7).lower()
    for term in FORBIDDEN_IP_TERMS:
        if term in raw_text:
            errors.append(f"sprint7LivingAnimations contains forbidden third-party IP term: {term!r}")

    # 1. Wind simulation & original black ensign
    wind = s7.get("windSimulation", {})
    w_min = float(wind.get("minKnots", -1.0))
    w_def = float(wind.get("defaultKnots", -1.0))
    w_max = float(wind.get("maxKnots", -1.0))
    if not (w_min == 0.0 and w_min < w_def < w_max and abs(w_def - 12.0) < 1e-6 and abs(w_max - 28.0) < 1e-6):
        errors.append(f"windSimulation knots invalid: min={w_min}, default={w_def}, max={w_max} (expected 0/12/28)")

    ens = wind.get("ensign", {})
    if ens.get("partId") != "FLAG-BLACK-ENSIGN":
        errors.append(f"ensign.partId must be 'FLAG-BLACK-ENSIGN', got {ens.get('partId')!r}")
    if ens.get("bomId") != "BOM-S3-SAILCLOTH" or abs(float(ens.get("extraCostCny", 1.0))) > 1e-6:
        errors.append("ensign must map to BOM-S3-SAILCLOTH with extraCostCny=0.0")
    if int(ens.get("gridCols", 0)) < 14 or int(ens.get("gridRows", 0)) < 6:
        errors.append(f"ensign cloth subdivision must be >= 14x6, got {ens.get('gridCols')}x{ens.get('gridRows')}")
    if ens.get("materialSlot") != "sails":
        errors.append(f"ensign materialSlot must be 'sails', got {ens.get('materialSlot')!r}")

    # Verify main masthead mount sits aft of main topgallant truck without exceeding 840mm height
    masts = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    main_m = masts["SPR-MAST-MAIN"]
    x_truck = mast_section_x_mm(main_m, float(main_m["truckZMm"]), 2)
    mounts = ens.get("mounts", [])
    if not mounts:
        errors.append("ensign.mounts must define at least one masthead/gaff mount")
    else:
        m0 = mounts[0]
        if float(m0.get("hoistXTopMm", m0["hoistXMm"])) >= x_truck - 1.5:
            errors.append(f"Main ensign hoistXTopMm={m0.get('hoistXTopMm')} too close to main truck X={x_truck:.2f}")
        if float(m0["hoistZTopMm"]) > float(spec["principalDimensionsMm"]["heightOverall"]):
            errors.append("Main ensign hoistZTopMm exceeds principalDimensionsMm.heightOverall")

    # 2. Helm <-> Rudder mechanical linkage & exact SSOT pivots
    hlm = s7.get("helmRudderLinkage", {})
    max_rud = float(hlm.get("maxRudderAngleDeg", 0.0))
    turns = float(hlm.get("wheelTurnsLockToLock", 0.0))
    ratio = float(hlm.get("gearRatio", 0.0))
    expected_ratio = (0.5 * turns * 360.0) / max(1e-6, max_rud)
    if abs(max_rud - 30.0) > 1e-6 or abs(turns - 2.5) > 1e-6 or abs(ratio - 15.0) > 1e-6 or abs(ratio - expected_ratio) > 1e-6:
        errors.append(f"helmRudderLinkage gear ratio mismatch: maxRud={max_rud}, turns={turns}, ratio={ratio}")

    exp_rud_piv = compute_rudder_pivot_mm(spec)
    act_rud_piv = [float(v) for v in hlm.get("rudderPivotMm", [0, 0, 0])]
    if any(abs(a - b) > 0.05 for a, b in zip(exp_rud_piv, act_rud_piv)):
        errors.append(f"rudderPivotMm {act_rud_piv} != computed sternpost pintle axis {exp_rud_piv}")

    exp_helm_piv = compute_helm_axle_pivot_mm(spec, hull)
    act_helm_piv = [float(v) for v in hlm.get("helmAxlePivotMm", [0, 0, 0])]
    if any(abs(a - b) > 0.05 for a, b in zip(exp_helm_piv, act_helm_piv)):
        errors.append(f"helmAxlePivotMm {act_helm_piv} != computed helm axle {exp_helm_piv}")

    # 3. Sail transition, broadside salute, stage drop, captain anchor
    st = s7.get("sailTransition", {})
    if abs(float(st.get("durationSec", 0.0)) - 1.6) > 1e-6:
        errors.append(f"sailTransition.durationSec must be 1.6s, got {st.get('durationSec')}")

    bs = s7.get("broadsideSalute", {})
    if int(bs.get("gunCount", 0)) != 14:
        errors.append(f"broadsideSalute.gunCount must be 14 starboard guns, got {bs.get('gunCount')}")
    rec_mm = float(bs.get("recoilDistanceMm", 0.0))
    if not (8.0 <= rec_mm <= 11.0):
        errors.append(f"broadsideSalute.recoilDistanceMm must be in collision-free [8.0, 11.0]mm range, got {rec_mm}")
    if int(bs.get("rippleDelayMs", 0)) != 95:
        errors.append(f"broadsideSalute.rippleDelayMs must be 95ms, got {bs.get('rippleDelayMs')}")

    sd = s7.get("stageDropAssembly", {})
    if abs(float(sd.get("dropHeightMm", 0.0)) - 75.0) > 1e-6 or abs(float(sd.get("durationSec", 0.0)) - 0.55) > 1e-6:
        errors.append("stageDropAssembly must specify dropHeightMm=75.0 and durationSec=0.55")

    cap = s7.get("captainLivingMotion", {})
    if abs(float(cap.get("pinSocketDiaMm", 0.0)) - 1.0) > 1e-6 or abs(float(cap.get("maxBootLiftMm", 1.0))) > 1e-6:
        errors.append("captainLivingMotion must anchor at 1.0mm boot pin with maxBootLiftMm=0.0")

    # 4. Stage environment modes & exact DWL = 95.0 mm alignment
    env = s7.get("stageEnvironmentModes", {})
    dwl = float(spec["principalDimensionsMm"]["draft"])
    if abs(float(env.get("designedWaterlineMm", 0.0)) - dwl) > 1e-6:
        errors.append(f"stageEnvironmentModes.designedWaterlineMm != SSOT draft ({dwl}mm)")
    modes = env.get("modes", {})
    if "plinth" not in modes or "ocean" not in modes:
        errors.append("stageEnvironmentModes.modes must define both `plinth` and `ocean`")
    else:
        oc = modes["ocean"]
        if abs(float(oc.get("waterlineZMm", 0.0)) - dwl) > 1e-6:
            errors.append(f"ocean.waterlineZMm != SSOT DWL {dwl}mm")
        if float(oc.get("pitchMaxDeg", 99.0)) > 2.2 + 1e-6:
            errors.append("ocean.pitchMaxDeg exceeds 2.2 deg SSOT cap")
        if float(oc.get("rollMaxDeg", 99.0)) > 3.2 + 1e-6:
            errors.append("ocean.rollMaxDeg exceeds 3.2 deg SSOT cap")
        if float(oc.get("heaveMaxMm", 99.0)) > 6.5 + 1e-6:
            errors.append("ocean.heaveMaxMm exceeds 6.5 mm SSOT cap")
        if len(oc.get("gerstnerWaves", [])) < 3:
            errors.append("ocean.gerstnerWaves requires >= 3 superposed wave components")

    guns = compute_starboard_broadside_guns(spec, hull)
    return {
        "rudderPivotMm": exp_rud_piv,
        "helmAxlePivotMm": exp_helm_piv,
        "starboardGunCount": len(guns),
        "waterlineZMm": dwl,
        "ensignMountCount": len(mounts),
    }, errors


def build_sprint7_catalog_payload(spec: dict[str, Any], hull: HullLines) -> dict[str, Any]:
    """Build deterministic Sprint 7 animation & ocean payload for `ship_catalog.json`."""
    s7 = spec["sprint7LivingAnimations"]
    rud_piv = compute_rudder_pivot_mm(spec)
    helm_piv = compute_helm_axle_pivot_mm(spec, hull)
    guns = compute_starboard_broadside_guns(spec, hull)
    dwl_mm = float(spec["principalDimensionsMm"]["draft"])

    return {
        **s7,
        "waterlineYThreeM": round(dwl_mm * 0.001, 6),
        "rudderPivotThreeM": blender_mm_to_three_m(rud_piv),
        "helmAxlePivotThreeM": blender_mm_to_three_m(helm_piv),
        "starboardGuns": guns,
    }
