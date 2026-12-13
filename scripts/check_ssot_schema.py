"""
Strict SSOT Schema & Naval Engineering Sanity Validator for DreamShipyard.

Validates `shared/ship_spec.json` and `specs/bom_rules.json` using pure Python.
"""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(ROOT, "blender")
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

from hull_lines import HullLines
from ship_spec import load_bom_rules, load_ship_spec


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

    # Manufacturing & tolerances
    mfg = spec.get("manufacturing", {})
    lumber = mfg.get("lumberLibraryMm", {})
    for key, item in lumber.items():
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

    # 17 strictly monotonic bulkhead stations BH-01..BH-17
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

    # Ordnance: 24..32 guns total, all ports within hull sheer and above waterline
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

    # Stern castle & 3 lanterns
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

    # 3 masts + bowsprit, max mast top == heightOverall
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

    return errors


def validate_bom_rules() -> list[str]:
    """Validate `specs/bom_rules.json` integrity."""
    errors: list[str] = []
    bom = load_bom_rules()
    for name, factor in bom.get("wasteFactors", {}).items():
        if not (1.0 < float(factor) <= 1.5):
            errors.append(f"BOM waste factor `{name}`={factor} outside (1.0, 1.5]")
    for name, sheet in bom.get("lumberSheetsMm", {}).items():
        if float(sheet.get("widthMm", 0)) <= 0 or float(sheet.get("heightMm", 0)) <= 0:
            errors.append(f"BOM sheet `{name}` has non-positive dimensions")
    dias = bom.get("riggingLineDiametersMm", [])
    if len(dias) < 3 or any(float(d) <= 0 for d in dias):
        errors.append("BOM riggingLineDiametersMm must contain >= 3 positive line diameters")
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
        f"{spec['decksAndOrdnance']['ordnance']['totalGuns']} guns, 3 lanterns)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
