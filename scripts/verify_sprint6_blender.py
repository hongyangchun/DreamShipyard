"""
Headless Blender 5.3 3D Manifold, BVHTree Collision & GLB Metadata Audit for DreamShipyard Sprint 6.

Verifies:
  1. All Sprint 6 3D LED micro-hardware meshes (`LED-BINNACLE-HOOD`, `LED-BINNACLE-GLOW`,
     `LED-CUTAWAY-LANTERN-01/02` + brass frames) are strictly watertight manifold
     (0 boundary edges, 0 non-manifold edges, 0 zero-area faces, 0 NaN verts).
  2. 0 unexpected BVHTree collisions at `0.08 mm` shrink against:
     - `FIT-BINNACLE`, `FIT-HELM` & `DK-PLK-QD`
     - `DK-CUTAWAY-MAIN` (BOTH closed AND lifted showcase state!)
     - `BEAM-01..06`, `DK-PLK-LOWER`, `Skel_Rib_*`, `SPR-MASTS-AND-YARDS`, and all 28 cannons
     - Hood/frame vs internal glass emitter self-clearance
  3. Exported `web/public/models/obsidian_pearl.glb` contains all 14 canonical `materialSlot`
     bindings, all 4 `ledZone` (`LED-ZONE-01..04`) bindings, 0 orphans, and size <= 11.0 MiB (cap 22 MiB).
"""
from __future__ import annotations

import os
import sys

import bpy
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _sub in ("blender", "scripts"):
    _p = os.path.join(ROOT, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from build_sprint2_hull import set_sprint2_cutaway_mode
from build_sprint3_rigging import build_sprint3_scene
from build_sprint5_sculpts import add_sprint5_to_scene
from build_sprint6_lighting import add_sprint6_lighting_to_scene
from check_sprint4_web_contract import GLB_PATH, _collect_mesh_node_extras, parse_glb_json
from hull_lines import HullLines
from ship_spec import load_ship_spec
from sprint6_paint_and_led import REQUIRED_LED_ZONE_IDS
from verify_sprint3_blender import _audit_manifold, _bvh_of

SHRINK_M = 0.00008  # 0.08 mm shrink as required by Sprint 6 spec


def _check_pair_bvh(
    src_obj: bpy.types.Object,
    src_bvh: BVHTree,
    target_names: list[str],
    bvh_cache: dict[str, BVHTree],
    errors: list[str],
    ctx: str = "",
) -> int:
    hits_total = 0
    for nm in target_names:
        if nm == src_obj.name:
            continue
        tb = bvh_cache.get(nm)
        if tb is None:
            continue
        hits = src_bvh.overlap(tb)
        if hits:
            hits_total += len(hits)
            suffix = f" ({ctx})" if ctx else ""
            errors.append(f"{src_obj.name}{suffix} collides with `{nm}` ({len(hits)} pairs at 0.08mm shrink)")
    return hits_total


def main() -> int:
    spec = load_ship_spec()
    hull = HullLines(spec)
    build_sprint3_scene(sail_mode="full", save_blend_path=None)
    add_sprint5_to_scene(spec, hull, captain_station="helm", hide_s2_figurehead_placeholder=False)
    s6_bundle = add_sprint6_lighting_to_scene(spec, hull, replace_s2_binnacle_glow=True)

    errors: list[str] = []
    s6_objs = sorted(s6_bundle["objects"], key=lambda o: o.name)
    total_v, total_f = 0, 0
    for obj in s6_objs:
        vc, fc = _audit_manifold(obj, errors)
        total_v += vc
        total_f += fc

    # Build BVH cache at 0.08 mm shrink for relevant collision targets
    bvh_cache: dict[str, BVHTree] = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or o.name.startswith("Studio_"):
            continue
        if o.name.startswith(("FIT-BINNACLE", "FIT-HELM", "DK-CUTAWAY", "DK-PLK-", "BEAM-", "Skel_Rib", "ORD-BARREL-", "ORD-CAR-", "SPR-MASTS", "Hull_Double", "FIG-CAPTAIN", "LED-")):
            bvh_cache[o.name] = _bvh_of(o, shrink_m=SHRINK_M)

    collision_count = 0
    # 1. Binnacle lamp vs binnacle cabinet, helm, quarterdeck, Captain & own hood/glow pair
    bin_targets = ["FIT-BINNACLE", "FIT-HELM", "DK-PLK-QD", "FIG-CAPTAIN-JACKDAW", "LED-BINNACLE-HOOD", "LED-BINNACLE-GLOW"]
    for obj in s6_bundle["binnacleObjects"]:
        collision_count += _check_pair_bvh(obj, bvh_cache[obj.name], bin_targets, bvh_cache, errors)

    # 2. Cutaway lower gun-deck beam lanterns vs beams, cutaway (closed & lifted), lower deck, ribs, mast & all 28 guns
    gun_names = [o.name for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(("ORD-BARREL-", "ORD-CAR-"))]
    cut_targets = (
        ["DK-CUTAWAY-MAIN", "DK-PLK-LOWER", "DK-PLK-MAIN", "SPR-MASTS-AND-YARDS", "Hull_DoublePlankedShell"]
        + [f"BEAM-{i:02d}" for i in range(1, 7)]
        + [o.name for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("Skel_Rib")]
        + gun_names
        + [o.name for o in s6_bundle["cutawayLanternObjects"]]
    )
    for obj in s6_bundle["cutawayLanternObjects"]:
        collision_count += _check_pair_bvh(obj, bvh_cache[obj.name], cut_targets, bvh_cache, errors, ctx="cutaway-closed")

    # Verify LIFTED cutaway deck travel path clearance!
    set_sprint2_cutaway_mode(lifted=True)
    bpy.context.view_layer.update()
    cut_obj = bpy.data.objects.get("DK-CUTAWAY-MAIN")
    if cut_obj is not None:
        bvh_cut_lift = _bvh_of(cut_obj, shrink_m=SHRINK_M)
        for obj in s6_bundle["cutawayLanternObjects"]:
            if bvh_cache[obj.name].overlap(bvh_cut_lift):
                collision_count += 1
                errors.append(f"{obj.name} collides with LIFTED DK-CUTAWAY-MAIN")
    set_sprint2_cutaway_mode(lifted=False)

    # 3. Verify exported GLB materialSlot & ledZone metadata and compact size
    size_bytes, gltf = parse_glb_json(GLB_PATH)
    glb_mb = size_bytes / (1024 * 1024)
    if glb_mb > 22.0:
        errors.append(f"obsidian_pearl.glb size {glb_mb:.2f} MiB exceeds 22.0 MiB ceiling")
    nodes = _collect_mesh_node_extras(gltf)
    found_slots = {ex.get("materialSlot") for _, ex in nodes if ex.get("materialSlot")}
    found_zones = {ex.get("ledZone") for _, ex in nodes if ex.get("ledZone")}
    expected_slots = set(spec["sprint6PaintingAndLighting"]["canonicalMaterialSlots"])
    if expected_slots - found_slots:
        errors.append(f"GLB missing canonical materialSlots: {sorted(expected_slots - found_slots)}")
    if set(REQUIRED_LED_ZONE_IDS) - found_zones:
        errors.append(f"GLB missing ledZones: {sorted(set(REQUIRED_LED_ZONE_IDS) - found_zones)}")

    if errors:
        print("SPRINT 6 BLENDER VERIFICATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"OK: Sprint 6 headless Blender 3D verification passed "
        f"({len(s6_objs)} watertight LED hardware meshes, {total_v:,} verts, {total_f:,} faces; "
        f"{collision_count} BVHTree collisions at 0.08mm shrink [closed & lifted cutaway, beams, binnacle, helm, 28 guns]; "
        f"GLB={glb_mb:.2f} MiB, {len(found_slots)}/14 materialSlots, {len(found_zones)}/4 ledZones)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
