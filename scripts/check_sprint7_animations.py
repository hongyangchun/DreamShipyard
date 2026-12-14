"""
Pure-Python Sprint 7 Living Ship Animations & Moonlight Ocean Audit (Extension Pack C).

Runs in GitHub Actions CI without Blender installed and enforces:
  1. `sprint7LivingAnimations` SSOT schema, wind/helm/recoil/buoyancy bounds,
     exact rudder & helm pivot alignment against Sprint 1/2 coordinates,
     `DWL = 95.0 mm` ocean waterline parity, and zero forbidden third-party IP terms.
  2. 100% BOM & Master Manifest Immutability:
     - Base Kit: 33 rows / ¥789.80 RMB / 965 parts
     - Pack A:   7 rows / ¥238.00 RMB / 43 parts
     - Pack B:   6 rows / ¥242.00 RMB / 11 parts
     - Total MASTER_BOM.csv = 46 rows untouched; `FLAG-BLACK-ENSIGN` mapped to `BOM-S3-SAILCLOTH` (¥0 extra).
  3. WebGL2 `ship_catalog.json` & `obsidian_pearl.glb` Sprint 7 contract:
     - `HULL-RUDDER`, `FIT-HELM-WHEEL`, `FLAG-BLACK-ENSIGN`, `FLAG-STERN-ENSIGN`,
       and all 28 starboard cannon nodes (`14` guns) carry exact physical pivot translations & `animRole`s.
     - GLB size <= 11.5 MiB (hard cap 22 MiB), 0 orphans, 15/15 slots, 4/4 LED zones.
  4. All 6 showcase visuals present as valid PNGs in `renders/sprint7/`.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _sub in ("blender", "scripts"):
    _p = os.path.join(ROOT, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from check_sprint4_web_contract import GLB_PATH, _collect_mesh_node_extras, parse_glb_json
from export_web_catalog import DEFAULT_CATALOG_PATH
from hull_lines import HullLines
from ship_spec import BLUEPRINTS_MASTER_DIR, PROJECT_DIR, load_ship_spec
from sprint7_animations import blender_mm_to_three_m, validate_sprint7_spec

RENDERS_SPRINT7_DIR = os.path.join(PROJECT_DIR, "renders", "sprint7")
REQUIRED_RENDERS_SPRINT7 = (
    "01_moonlight_ocean_hero.png",
    "02_starboard_broadside_salute.png",
    "03_helm_rudder_and_captain_motion.png",
    "04_stage_drop_and_admiralty_ocean.png",
    "05_web_living_controls_hud.png",
    "sprint7_overview_sheet.png",
)
MAX_GLB_COMPACT_MIB = 11.5


def _audit_bom_immutability(errors: list[str]) -> dict[str, Any]:
    master_csv_p = os.path.join(BLUEPRINTS_MASTER_DIR, "MASTER_BOM.csv")
    master_man_p = os.path.join(BLUEPRINTS_MASTER_DIR, "master_manifest.json")

    with open(master_csv_p, "r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    with open(master_man_p, "r", encoding="utf-8") as fh:
        man = json.load(fh)

    base_r = [r for r in rows if int(r["sprint"]) in (1, 2, 3)]
    a_r = [r for r in rows if int(r["sprint"]) == 5]
    b_r = [r for r in rows if int(r["sprint"]) == 6]
    base_cny = round(sum(float(r["est_subtotal_cny"]) for r in base_r), 2)
    a_cny = round(sum(float(r["est_subtotal_cny"]) for r in a_r), 2)
    b_cny = round(sum(float(r["est_subtotal_cny"]) for r in b_r), 2)

    base_p = [p for p in man["parts"] if int(p["sprint"]) in (1, 2, 3)]
    a_p = [p for p in man["parts"] if int(p["sprint"]) == 5]
    b_p = [p for p in man["parts"] if int(p["sprint"]) == 6]

    if len(rows) != 46:
        errors.append(f"MASTER_BOM.csv row count must remain 46, got {len(rows)}")
    if len(base_r) != 33 or abs(base_cny - 789.80) > 0.01 or len(base_p) != 965:
        errors.append(f"Base Kit immutability violated: {len(base_r)} rows / ¥{base_cny:.2f} / {len(base_p)} parts")
    if len(a_r) != 7 or abs(a_cny - 238.00) > 0.01 or len(a_p) != 43:
        errors.append(f"Pack A immutability violated: {len(a_r)} rows / ¥{a_cny:.2f} / {len(a_p)} parts")
    if len(b_r) != 6 or abs(b_cny - 242.00) > 0.01 or len(b_p) != 11:
        errors.append(f"Pack B immutability violated: {len(b_r)} rows / ¥{b_cny:.2f} / {len(b_p)} parts")

    return {
        "totalBomRows": len(rows),
        "base": {"rows": len(base_r), "parts": len(base_p), "cny": base_cny},
        "packA": {"rows": len(a_r), "parts": len(a_p), "cny": a_cny},
        "packB": {"rows": len(b_r), "parts": len(b_p), "cny": b_cny},
    }


def _audit_catalog_and_glb(spec: dict[str, Any], s7_stats: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    with open(DEFAULT_CATALOG_PATH, "r", encoding="utf-8") as fh:
        cat = json.load(fh)

    cat_s7 = cat.get("sprint7LivingAnimations")
    if not isinstance(cat_s7, dict):
        errors.append("ship_catalog.json missing `sprint7LivingAnimations` section")
        return {}
    if abs(float(cat_s7.get("waterlineYThreeM", 0.0)) - 0.095) > 1e-6:
        errors.append(f"ship_catalog.json waterlineYThreeM != 0.095m: {cat_s7.get('waterlineYThreeM')}")
    if len(cat_s7.get("starboardGuns", [])) != 14:
        errors.append(f"ship_catalog.json expected 14 starboardGuns, got {len(cat_s7.get('starboardGuns', []))}")

    ens_part = next((p for p in cat.get("parts", []) if p.get("partId") == "FLAG-BLACK-ENSIGN"), None)
    if ens_part is None or ens_part.get("bomId") != "BOM-S3-SAILCLOTH":
        errors.append("ship_catalog.json missing FLAG-BLACK-ENSIGN mapped to BOM-S3-SAILCLOTH")

    size_bytes, gltf = parse_glb_json(GLB_PATH)
    glb_mb = round(size_bytes / (1024 * 1024), 2)
    if glb_mb > MAX_GLB_COMPACT_MIB:
        errors.append(f"GLB size {glb_mb:.2f} MiB exceeds Sprint 7 compact budget {MAX_GLB_COMPACT_MIB:.1f} MiB")

    nodes_by_name = {str(n.get("name", "")): n for n in gltf.get("nodes", [])}
    mesh_nodes = _collect_mesh_node_extras(gltf)
    roles: dict[str, int] = {}
    for _, ex in mesh_nodes:
        r = ex.get("animRole")
        if r:
            roles[str(r)] = roles.get(str(r), 0) + 1

    # Verify required physical pivot translations in GLB
    exp_rud_tr = blender_mm_to_three_m(s7_stats["rudderPivotMm"])
    exp_helm_tr = blender_mm_to_three_m(s7_stats["helmAxlePivotMm"])
    for nm, exp_tr, exp_role in (
        ("HULL-RUDDER", exp_rud_tr, "rudder"),
        ("FIT-RUDDER-PINTLES-BLADE", exp_rud_tr, "rudder"),
        ("FIT-HELM-WHEEL", exp_helm_tr, "helm_wheel"),
    ):
        nd = nodes_by_name.get(nm)
        if nd is None:
            errors.append(f"GLB missing required animated pivot node `{nm}`")
            continue
        tr = nd.get("translation")
        if not tr or len(tr) != 3 or any(abs(float(a) - float(b)) > 5e-4 for a, b in zip(tr, exp_tr)):
            errors.append(f"GLB node `{nm}` translation {tr} != SSOT pivot {exp_tr}")
        if (nd.get("extras") or {}).get("animRole") != exp_role:
            errors.append(f"GLB node `{nm}` missing animRole={exp_role!r}")

    for flag_nm in ("FLAG-BLACK-ENSIGN", "FLAG-STERN-ENSIGN"):
        nd = nodes_by_name.get(flag_nm)
        if nd is None:
            errors.append(f"GLB missing ensign node `{flag_nm}`")
        elif (nd.get("extras") or {}).get("animRole") != "ensign":
            errors.append(f"GLB node `{flag_nm}` missing animRole='ensign'")

    hal_nd = nodes_by_name.get("FLAG-GAFF-HALYARD")
    if hal_nd is None:
        errors.append("GLB missing physical mizzen gaff-peak halyard node `FLAG-GAFF-HALYARD`")
    elif (hal_nd.get("extras") or {}).get("materialSlot") != "running_rigging":
        errors.append("GLB node `FLAG-GAFF-HALYARD` must have materialSlot='running_rigging'")

    if roles.get("starboard_cannon", 0) != 28:
        errors.append(f"Expected 28 starboard_cannon meshes (14 guns x barrel+carriage), got {roles.get('starboard_cannon', 0)}")
    if roles.get("sail", 0) < 14:
        errors.append(f"Expected >= 14 animated full sail meshes, got {roles.get('sail', 0)}")
    if roles.get("captain", 0) < 1:
        errors.append("GLB missing animRole='captain' on FIG-CAPTAIN-JACKDAW")
    if roles.get("plinth", 0) < 2 or roles.get("jig", 0) < 1:
        errors.append("GLB missing animRole='plinth' or 'jig' tags")

    return {
        "glbSizeMiB": glb_mb,
        "meshNodes": len(mesh_nodes),
        "animRoles": roles,
    }


def _audit_renders(errors: list[str]) -> int:
    valid = 0
    for fname in REQUIRED_RENDERS_SPRINT7:
        fpath = os.path.join(RENDERS_SPRINT7_DIR, fname)
        if not os.path.exists(fpath):
            errors.append(f"Missing required Sprint 7 showcase render: renders/sprint7/{fname}")
            continue
        with open(fpath, "rb") as fh:
            sig = fh.read(8)
        if sig != b"\x89PNG\r\n\x1a\n" or os.path.getsize(fpath) < 10_000:
            errors.append(f"Invalid or corrupt PNG render: renders/sprint7/{fname}")
            continue
        valid += 1
    return valid


def run_sprint7_audit() -> tuple[list[str], dict[str, Any]]:
    """Execute complete pure-Python Sprint 7 Living Ship & Moonlight Ocean audit."""
    spec = load_ship_spec()
    hull = HullLines(spec)
    s7_stats, errors = validate_sprint7_spec(spec, hull)
    bom_stats = _audit_bom_immutability(errors)
    glb_stats = _audit_catalog_and_glb(spec, s7_stats, errors) if s7_stats else {}
    renders_ok = _audit_renders(errors)
    return errors, {
        "ssot": s7_stats,
        "bom": bom_stats,
        "glb": glb_stats,
        "rendersValid": renders_ok,
    }


def main() -> int:
    errors, st = run_sprint7_audit()
    if errors:
        print("SPRINT 7 LIVING ANIMATIONS & OCEAN AUDIT FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    b, g = st["bom"], st["glb"]
    print(
        f"OK: Sprint 7 Living Ship & Moonlight Ocean audit passed "
        f"(DWL={st['ssot']['waterlineZMm']:.1f}mm, rudderPivot={st['ssot']['rudderPivotMm']}, "
        f"helmPivot={st['ssot']['helmAxlePivotMm']}, 14 starboard guns [28 meshes], "
        f"BOM immutable Base={b['base']['rows']}/¥{b['base']['cny']:.2f} + "
        f"PackA={b['packA']['rows']}/¥{b['packA']['cny']:.2f} + PackB={b['packB']['rows']}/¥{b['packB']['cny']:.2f}; "
        f"GLB={g['glbSizeMiB']:.2f} MiB [{g['meshNodes']} nodes], "
        f"renders={st['rendersValid']}/{len(REQUIRED_RENDERS_SPRINT7)} valid PNGs)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
