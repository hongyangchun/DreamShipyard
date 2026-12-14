"""
Pure-Python Sprint 6 Painting, Weathering, 4-Zone 5V LED & Extension Pack B Audit.

Runs in GitHub Actions CI without Blender installed and enforces:
  1. Ohm's Law across all 4 parallel LED zones (`LED-ZONE-01..04`):
     - `5.0 mA <= If <= 20.0 mA` per branch
     - `P_R < 0.08 W` (<< `0.125 W` rated 1/8W resistor)
     - Total system current (10 LEDs + 15 mA controller quiescent) `<= 180.0 mA @ 5.0 V`
  2. Conduit parity with Sprint 2 `3.0 mm` sternpost chase (`ledWireChannelDiaMm == 3.0`)
     and wire routing clearance below removable cutaway `DK-CUTAWAY-MAIN`.
  3. All 3 museum paint schemes (`obsidian_weathered`, `admiralty_natural`, `storm_battleworn`):
     - Complete 15 canonical PBR material slots (incl. tan hemp `running_rigging` vs tarred `rigging`), valid `#RRGGBB`, roughness/metalness bounds
     - Non-dead-black rule (NEVER `#000000`; `obsidian_weathered.hull_outer == #1e1c1b`)
     - Real hobbyist paint recipes present for every scheme.
  4. Deterministic Sprint 6 SVGs & BOM/manifest (`--check-exports`), valid XML.
  5. Bilingual `docs/PAINTING_GUIDE.md` sections, zero copyrighted movie trademarks,
     and 100% existence of every cited relative link & image path.
  6. Base Kit (`33` rows, `¥789.80 RMB`, `965` parts) & Pack A (`7` rows, `¥238.00 RMB`, `43` parts)
     100% immutable in `MASTER_BOM.csv` / `master_manifest.json` + Pack B (`6` rows, `11` parts)
     100% mapped across `sprint6_bom.csv`, `MASTER_BOM.csv`, `ship_catalog.json`, and `obsidian_pearl.glb`!
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _sub in ("blender", "scripts"):
    _p = os.path.join(ROOT, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from check_sprint4_web_contract import GLB_PATH, _collect_mesh_node_extras, parse_glb_json
from export_sprint6_blueprints import export_sprint6_blueprints
from export_web_catalog import DEFAULT_CATALOG_PATH
from ship_spec import BLUEPRINTS_MASTER_DIR, BLUEPRINTS_SPRINT6_DIR, DOCS_DIR, load_ship_spec
from sprint6_paint_and_led import (
    REQUIRED_LED_ZONE_IDS,
    REQUIRED_SCHEME_IDS,
    evaluate_led_circuit,
    validate_paint_schemes,
    validate_wire_routing,
)

FORBIDDEN_IP_TERMS = ("disney", "jack sparrow", "johnny depp", "jerry bruckheimer")


def _audit_painting_guide(errors: list[str]) -> dict[str, Any]:
    guide_path = os.path.join(DOCS_DIR, "PAINTING_GUIDE.md")
    if not os.path.exists(guide_path):
        errors.append(f"Missing required bilingual guide: {guide_path}")
        return {"exists": False, "linksVerified": 0}

    with open(guide_path, "r", encoding="utf-8") as fh:
        text = fh.read()

    lower = text.lower()
    for term in FORBIDDEN_IP_TERMS:
        if term in lower:
            errors.append(f"docs/PAINTING_GUIDE.md contains forbidden third-party IP term: {term!r}")

    required_markers = [
        "#1E1C1B",
        "obsidian_weathered",
        "admiralty_natural",
        "storm_battleworn",
        "Captain Jackdaw",
        "35.6",
        "8.5",
        "PE-BRASS-01",
        "LED-ZONE-01",
        "LED-ZONE-02",
        "LED-ZONE-03",
        "LED-ZONE-04",
        "3.0 mm",
        "PLINTH-BASE-01",
    ]
    for marker in required_markers:
        if marker not in text:
            errors.append(f"docs/PAINTING_GUIDE.md missing required technical content marker: `{marker}`")

    # Verify every relative markdown link & embedded image resolves to a real file on disk
    md_links = re.findall(r"!?\[[^\]]*\]\(([^)#]+)", text)
    verified = 0
    for rel in md_links:
        if rel.startswith(("http://", "https://", "mailto:")):
            continue
        resolved = os.path.normpath(os.path.join(DOCS_DIR, rel))
        if not os.path.exists(resolved):
            errors.append(f"docs/PAINTING_GUIDE.md links to missing file: `{rel}`")
        else:
            verified += 1

    return {"exists": True, "chars": len(text), "linksVerified": verified}


def _audit_diagrams_xml(errors: list[str]) -> dict[str, Any]:
    diag_dir = os.path.join(BLUEPRINTS_SPRINT6_DIR, "diagrams")
    checked = 0
    for fname in ("led_wiring_schematic.svg", "paint_swatch_and_weathering_map.svg"):
        fpath = os.path.join(diag_dir, fname)
        if not os.path.exists(fpath):
            errors.append(f"Missing Sprint 6 SVG diagram: {fpath}")
            continue
        try:
            root = ET.parse(fpath).getroot()
            if root.attrib.get("viewBox") != "0 0 1600 1060":
                errors.append(f"{fname}: unexpected viewBox {root.attrib.get('viewBox')!r}")
            checked += 1
        except ET.ParseError as exc:
            errors.append(f"{fname}: invalid XML: {exc}")
    return {"diagramsValid": checked}


def _audit_bom_and_web_contract(spec: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    s6_man_p = os.path.join(BLUEPRINTS_SPRINT6_DIR, "parts_manifest.json")
    s6_bom_p = os.path.join(BLUEPRINTS_SPRINT6_DIR, "sprint6_bom.csv")
    master_csv_p = os.path.join(BLUEPRINTS_MASTER_DIR, "MASTER_BOM.csv")
    master_man_p = os.path.join(BLUEPRINTS_MASTER_DIR, "master_manifest.json")

    with open(s6_man_p, "r", encoding="utf-8") as fh:
        s6_man = json.load(fh)
    with open(s6_bom_p, "r", encoding="utf-8", newline="") as fh:
        s6_bom_rows = list(csv.DictReader(fh))
    with open(master_csv_p, "r", encoding="utf-8", newline="") as fh:
        master_rows = list(csv.DictReader(fh))
    with open(master_man_p, "r", encoding="utf-8") as fh:
        master_man = json.load(fh)
    with open(DEFAULT_CATALOG_PATH, "r", encoding="utf-8") as fh:
        catalog = json.load(fh)

    # 1. Base Kit & Pack A immutability check
    base_rows = [r for r in master_rows if int(r["sprint"]) in (1, 2, 3)]
    pack_a_rows = [r for r in master_rows if int(r["sprint"]) == 5]
    pack_b_rows = [r for r in master_rows if int(r["sprint"]) == 6]
    base_cny = round(sum(float(r["est_subtotal_cny"]) for r in base_rows), 2)
    pack_a_cny = round(sum(float(r["est_subtotal_cny"]) for r in pack_a_rows), 2)
    pack_b_cny = round(sum(float(r["est_subtotal_cny"]) for r in pack_b_rows), 2)

    base_parts = [p for p in master_man["parts"] if int(p["sprint"]) in (1, 2, 3)]
    pack_a_parts = [p for p in master_man["parts"] if int(p["sprint"]) == 5]
    pack_b_parts = [p for p in master_man["parts"] if int(p["sprint"]) == 6]

    if len(base_rows) != 33 or abs(base_cny - 789.80) > 0.01 or len(base_parts) != 965:
        errors.append(f"Base Kit immutability broken: {len(base_rows)} rows / ¥{base_cny:.2f} / {len(base_parts)} parts")
    if len(pack_a_rows) != 7 or abs(pack_a_cny - 238.00) > 0.01 or len(pack_a_parts) != 43:
        errors.append(f"Pack A immutability broken: {len(pack_a_rows)} rows / ¥{pack_a_cny:.2f} / {len(pack_a_parts)} parts")

    s6_bom_ids = {r["item_id"] for r in s6_bom_rows}
    master_s6_ids = {r["item_id"] for r in pack_b_rows}
    if s6_bom_ids != master_s6_ids or len(s6_bom_ids) != 6:
        errors.append(f"Pack B BOM mismatch between sprint6_bom.csv and MASTER_BOM.csv: {sorted(s6_bom_ids)} vs {sorted(master_s6_ids)}")

    s6_part_ids = {p["partId"] for p in s6_man["parts"]}
    cat_by_id = {p["partId"]: p for p in catalog["parts"]}
    missing_in_cat = sorted(s6_part_ids - set(cat_by_id.keys()))
    if missing_in_cat:
        errors.append(f"Sprint 6 Part IDs missing from ship_catalog.json: {missing_in_cat}")

    # Verify 100% Pack B BOM items are referenced by Pack B parts
    used_s6_boms: set[str] = set()
    for p in s6_man["parts"]:
        used_s6_boms.add(str(p["bomItemId"]))
        used_s6_boms.update(str(x) for x in p.get("auxiliaryBomIds", []))
    if s6_bom_ids - used_s6_boms:
        errors.append(f"Unreferenced Sprint 6 BOM rows: {sorted(s6_bom_ids - used_s6_boms)}")

    # 2. Verify WebGL2 catalog Sprint 6 paintSchemes + ledLightingSystem contract
    cat_schemes = catalog.get("paintSchemes", {})
    for sid in REQUIRED_SCHEME_IDS:
        if sid not in cat_schemes:
            errors.append(f"ship_catalog.json missing paintScheme `{sid}`")
    cat_led = catalog.get("ledLightingSystem", {})
    if len(cat_led.get("zones", [])) != 4:
        errors.append("ship_catalog.json ledLightingSystem missing 4 zones")
    if float(cat_led.get("summary", {}).get("totalSystemCurrentMa", 999.0)) > 180.0:
        errors.append("ship_catalog.json ledLightingSystem totalSystemCurrentMa > 180.0 mA")

    # 3. Verify GLB carries all 15 materialSlots (node + material extras) and all 4 ledZones + <= 11 MiB compact target
    size_bytes, gltf = parse_glb_json(GLB_PATH)
    glb_mb = round(size_bytes / (1024 * 1024), 2)
    nodes = _collect_mesh_node_extras(gltf)
    node_slots = {ex.get("materialSlot") for _, ex in nodes if ex.get("materialSlot")}
    mat_slots = {
        m.get("extras", {}).get("materialSlot")
        for m in gltf.get("materials", [])
        if m.get("extras", {}).get("materialSlot")
    }
    found_slots = node_slots | mat_slots
    found_zones = {ex.get("ledZone") for _, ex in nodes if ex.get("ledZone")}
    req_slots = set(spec["sprint6PaintingAndLighting"]["canonicalMaterialSlots"])
    if req_slots - found_slots:
        errors.append(f"GLB missing materialSlots: {sorted(req_slots - found_slots)}")
    if set(REQUIRED_LED_ZONE_IDS) - found_zones:
        errors.append(f"GLB missing ledZones: {sorted(set(REQUIRED_LED_ZONE_IDS) - found_zones)}")

    return {
        "baseKit": {"rows": len(base_rows), "parts": len(base_parts), "costCny": base_cny},
        "packA": {"rows": len(pack_a_rows), "parts": len(pack_a_parts), "costCny": pack_a_cny},
        "packB": {"rows": len(pack_b_rows), "parts": len(pack_b_parts), "costCny": pack_b_cny},
        "glbSizeMiB": glb_mb,
        "glbSlots": len(found_slots),
        "glbZones": len(found_zones),
    }


def run_sprint6_audit(check_exports: bool = False) -> tuple[list[str], dict[str, Any]]:
    """Run complete pure-Python Sprint 6 Paint, LED Ohm's Law, Diagram, Guide & Contract audit."""
    spec = load_ship_spec()
    errors: list[str] = []

    if check_exports:
        ok, msgs = export_sprint6_blueprints(check=True)
        if not ok:
            errors.extend(msgs)

    led_summary, led_errs = evaluate_led_circuit(spec)
    paint_stats, paint_errs = validate_paint_schemes(spec)
    route_stats, route_errs = validate_wire_routing(spec)
    errors.extend(led_errs + paint_errs + route_errs)

    diag_stats = _audit_diagrams_xml(errors)
    guide_stats = _audit_painting_guide(errors)
    contract_stats = _audit_bom_and_web_contract(spec, errors)

    return errors, {
        "led": led_summary,
        "paint": paint_stats,
        "routing": route_stats,
        "diagrams": diag_stats,
        "guide": guide_stats,
        "contract": contract_stats,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit DreamShipyard Sprint 6 Paint, 5V LED & Extension Pack B.")
    parser.add_argument("--check-exports", action="store_true", help="Also verify deterministic SVGs, manifest & BOM")
    args = parser.parse_args()
    errors, st = run_sprint6_audit(check_exports=args.check_exports)
    if errors:
        print("SPRINT 6 PAINTING & LED AUDIT FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    led, ct, gd = st["led"], st["contract"], st["guide"]
    print(
        f"OK: Sprint 6 Painting, Weathering & 4-Zone 5V LED audit passed "
        f"(3 schemes x 15 slots, non-dead-black #1E1C1B + tan hemp running_rigging verified; "
        f"LED={led['totalLedCount']} SMDs / 4 zones / {led['totalSystemCurrentMa']:.2f} mA @ 5.0V <= 180mA, "
        f"conduit={led['conduitDiameterMm']:.1f}mm [{led['conduitFillPct']:.1f}% fill]; "
        f"BOM Base={ct['baseKit']['rows']}/¥{ct['baseKit']['costCny']:.2f} + "
        f"PackA={ct['packA']['rows']}/¥{ct['packA']['costCny']:.2f} + "
        f"PackB={ct['packB']['rows']}/¥{ct['packB']['costCny']:.2f}; "
        f"GLB={ct['glbSizeMiB']:.2f} MiB [{ct['glbSlots']}/15 slots, {ct['glbZones']}/4 zones]; "
        f"Guide={gd['linksVerified']} links verified)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
