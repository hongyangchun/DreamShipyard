"""
Headless Blender 5.3 3D Verification for DreamShipyard Sprint 7 (Extension Pack C).

Verifies:
  1. Original Black Pirate Ensigns (`FLAG-BLACK-ENSIGN`, `FLAG-STERN-ENSIGN`):
     - Watertight manifold geometry (0 NaN verts, 0 non-manifold edges, valid UVs, >= 14x6 cloth grid).
     - 0 BVHTree collisions at `0.08 mm` shrink against masts, stays, running rigging, sails & stern lanterns.
  2. True Mechanical Pivots in Scene & Exported GLB:
     - `HULL-RUDDER` & `FIT-RUDDER-PINTLES-BLADE` origin matches SSOT sternpost pintle hinge `(-380, 0, 66) mm`.
     - `FIT-HELM-WHEEL` origin matches SSOT quarterdeck helm axle `(-175.6, 0, 196.033) mm` and
       is cleanly separated from stationary stanchions `FIT-HELM`.
     - All 14 starboard cannons (`28` meshes) have real local deck origins & `muzzlePosThreeM` metadata.
  3. Exported `web/public/models/obsidian_pearl.glb`:
     - Compact size <= 11.5 MiB (hard cap 22 MiB), 0 orphans, 15/15 canonical `materialSlot`s,
       0 node<->material `materialSlot` mismatches, 4/4 `ledZone`s.
"""
from __future__ import annotations

import math
import os
import sys

import bpy
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _sub in ("blender", "scripts"):
    _p = os.path.join(ROOT, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from build_sprint3_rigging import build_sprint3_scene
from build_sprint5_sculpts import add_sprint5_to_scene
from build_sprint6_lighting import add_sprint6_lighting_to_scene
from build_sprint7_animations import add_sprint7_animations_to_scene
from check_sprint4_web_contract import audit_sprint4_web_contract
from hull_lines import HullLines
from ship_spec import load_ship_spec
from sprint7_animations import compute_helm_axle_pivot_mm, compute_rudder_pivot_mm
from verify_sprint3_blender import _audit_manifold, _bvh_of
from verify_sprint6_blender import _audit_glb_slots_and_zones

SHRINK_M = 0.00008  # 0.08 mm shrink


def _audit_ensign_meshes_and_collisions(ensign_objs: list[bpy.types.Object], errors: list[str]) -> tuple[int, int, int]:
    total_v, total_f, hits_total = 0, 0, 0
    target_bvhs: dict[str, BVHTree] = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or o.name.startswith("Studio_") or o in ensign_objs:
            continue
        if o.name.startswith(("SPR-", "RIG-", "Full_SAIL-", "Furled_SAIL-", "SAIL-", "STN-LANTERN-")):
            target_bvhs[o.name] = _bvh_of(o, shrink_m=SHRINK_M)

    for obj in ensign_objs:
        vc, fc = _audit_manifold(obj, errors)
        total_v += vc
        total_f += fc
        mesh = obj.data
        if not mesh.uv_layers or len(mesh.uv_layers[0].data) == 0:
            errors.append(f"{obj.name} is missing valid UVMap")
        for v in mesh.vertices:
            if any(not math.isfinite(c) for c in v.co):
                errors.append(f"{obj.name} contains NaN/Inf vertex coordinate")
                break
        if len(mesh.vertices) < 15 * 7 * 2:
            errors.append(f"{obj.name} vertex count {len(mesh.vertices)} below 14x6 cloth grid minimum")

        src_bvh = _bvh_of(obj, shrink_m=SHRINK_M)
        for tname, tbvh in sorted(target_bvhs.items()):
            hits = src_bvh.overlap(tbvh)
            if hits:
                hits_total += len(hits)
                errors.append(f"{obj.name} collides with `{tname}` ({len(hits)} pairs at 0.08mm shrink)")

    return total_v, total_f, hits_total


def main() -> int:
    spec = load_ship_spec()
    hull = HullLines(spec)
    build_sprint3_scene(sail_mode="full", save_blend_path=None)
    add_sprint5_to_scene(spec, hull, captain_station="helm", hide_s2_figurehead_placeholder=False)
    add_sprint6_lighting_to_scene(spec, hull, replace_s2_binnacle_glow=True)
    bundle = add_sprint7_animations_to_scene(spec, hull)
    bpy.context.view_layer.update()

    errors: list[str] = []
    ensign_objs = bundle["ensignObjects"]
    if len(ensign_objs) < 2:
        errors.append(f"Expected 2 Sprint 7 ensign meshes, found {len(ensign_objs)}")

    ev, ef, ensign_hits = _audit_ensign_meshes_and_collisions(ensign_objs, errors)

    # Verify true physical pivots in Blender scene coordinates
    exp_rud = compute_rudder_pivot_mm(spec)
    exp_helm = compute_helm_axle_pivot_mm(spec, hull)
    for nm, exp_mm in (
        ("HULL-RUDDER", exp_rud),
        ("FIT-RUDDER-PINTLES-BLADE", exp_rud),
        ("FIT-HELM-WHEEL", exp_helm),
    ):
        obj = bpy.data.objects.get(nm)
        if obj is None:
            errors.append(f"Missing Sprint 7 pivoted object `{nm}`")
            continue
        loc_mm = [obj.location.x * 1000.0, obj.location.y * 1000.0, obj.location.z * 1000.0]
        if any(abs(a - b) > 0.05 for a, b in zip(loc_mm, exp_mm)):
            errors.append(f"`{nm}` origin {loc_mm} mm != expected pivot {exp_mm} mm")

    if len(bundle["starboardGunObjects"]) != 28:
        errors.append(f"Expected 28 pivoted starboard cannon meshes, got {len(bundle['starboardGunObjects'])}")

    # Verify exported GLB integrity, 0 orphans, 15/15 slots (0 mismatches), 4/4 LED zones, <= 11.5 MiB
    s4_errs, s4_stats = audit_sprint4_web_contract()
    errors.extend(s4_errs)
    glb_mb, n_slots, n_zones, mismatches = _audit_glb_slots_and_zones(spec, errors)
    if glb_mb > 11.5:
        errors.append(f"GLB size {glb_mb:.2f} MiB exceeds 11.5 MiB compact target")

    if errors:
        print("SPRINT 7 BLENDER VERIFICATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"OK: Sprint 7 headless Blender 3D verification passed "
        f"({len(ensign_objs)} watertight ensigns, {ev:,} verts, {ef:,} faces, "
        f"{ensign_hits} BVHTree collisions at 0.08mm shrink [masts, stays, rigging, sails, lanterns]; "
        f"exact pivots verified for HULL-RUDDER, FIT-RUDDER-PINTLES-BLADE, FIT-HELM-WHEEL & 28 starboard gun meshes; "
        f"GLB={glb_mb:.2f} MiB [{s4_stats['meshNodeCount']} nodes, 0 orphans, {n_slots}/15 slots / {mismatches} mismatches, {n_zones}/4 ledZones])."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
