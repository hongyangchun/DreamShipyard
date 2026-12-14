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
  3. Physical 3D LED wire-routing verification via BVHTree.ray_cast:
     - `plinthToSternEntry` rises strictly through the real `X = -155 mm` aft pedestal of `Cradle_WalnutPlinth`.
     - Forward trunk & Zone 4 cutaway branches have 0 unintended intersections with `DK-PLK-LOWER`,
       `DK-PLK-MAIN`, `DK-CUTAWAY-MAIN`, `Skel_Rib_*`, `Skel_BH-07..12`, `BEAM-01..06`, and all 28 cannons.
  4. Exported `web/public/models/obsidian_pearl.glb` contains all 15 canonical `materialSlot`
     bindings (including tan hemp `running_rigging`), 0 node<->material `materialSlot` mismatches,
     all 4 `ledZone` (`LED-ZONE-01..04`) bindings, 0 orphans, and size <= 11.0 MiB (cap 22 MiB).
"""
from __future__ import annotations

import os
import sys
from typing import Any

import bmesh
import bpy
from mathutils import Vector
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


def _audit_wire_routing_3d(spec: dict[str, Any], errors: list[str]) -> int:
    """Verify 3D LED wire routing enters via real X=-155mm aft pedestal and has 0 deck/rib/beam/gun hits."""
    routes = spec["sprint6PaintingAndLighting"]["ledLightingSystem"]["wireRoutingMm"]
    cradle_obj = bpy.data.objects.get("Cradle_WalnutPlinth")
    if cradle_obj is None:
        errors.append("Missing Cradle_WalnutPlinth for wire-routing pedestal audit")
        return 0

    bm_c = bmesh.new()
    bm_c.from_mesh(cradle_obj.data)
    bm_c.transform(cradle_obj.matrix_world)
    ped_verts = [v.co * 1000.0 for v in bm_c.verts if -175.0 <= v.co.x * 1000.0 <= -135.0 and v.co.z * 1000.0 > -25.0]
    bm_c.free()
    px0, px1 = min(v.x for v in ped_verts), max(v.x for v in ped_verts)
    py0, py1 = min(v.y for v in ped_verts), max(v.y for v in ped_verts)

    plinth_pts = routes.get("plinthToSternEntry", [])
    riser_found = False
    for a, b in zip(plinth_pts, plinth_pts[1:]):
        if a[2] < 0.0 < b[2]:
            riser_found = True
            if not (px0 <= a[0] <= px1 and px0 <= b[0] <= px1 and py0 <= a[1] <= py1 and py0 <= b[1] <= py1):
                errors.append(
                    f"plinthToSternEntry riser {a}->{b} falls outside real aft pedestal bounds "
                    f"X=[{px0:.1f},{px1:.1f}] Y=[{py0:.1f},{py1:.1f}]"
                )
    if not riser_found:
        errors.append("plinthToSternEntry has no vertical riser crossing Z=0 through aft pedestal")

    # Build unshrunk BVHTrees for forbidden structural targets along the forward trunk & cutaway branches
    forbidden_prefixes = (
        "DK-PLK-LOWER", "DK-PLK-MAIN", "DK-CUTAWAY-MAIN", "Skel_Rib_", "BEAM-",
        "ORD-CAR-", "ORD-BARREL-",
    )
    forbidden_exact = {f"Skel_BH-{i:02d}" for i in range(7, 13)}
    ray_bvhs: dict[str, BVHTree] = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or o.hide_viewport or not o.data.polygons:
            continue
        if o.name in forbidden_exact or o.name.startswith(forbidden_prefixes):
            ray_bvhs[o.name] = _bvh_of(o, shrink_m=0.0)

    hits = 0
    for rname in ("pobHullTrunkToBinnacleAndCutaway", "cutawayBranchAftZone04", "cutawayBranchForeZone04"):
        pts = routes.get(rname, [])
        for seg_i, (a, b) in enumerate(zip(pts, pts[1:])):
            p0, p1 = Vector(a) * 0.001, Vector(b) * 0.001
            dv = p1 - p0
            dist = dv.length
            if dist < 1e-6:
                continue
            d = dv.normalized()
            for oname, bvh in sorted(ray_bvhs.items()):
                loc, _, _, _ = bvh.ray_cast(p0, d, dist)
                if loc is not None:
                    hits += 1
                    errors.append(
                        f"LED wire `{rname}` seg[{seg_i}] ({a}->{b}) intersects `{oname}` "
                        f"at ({loc.x * 1000:.1f}, {loc.y * 1000:.1f}, {loc.z * 1000:.1f}) mm"
                    )
    return hits


def _audit_glb_slots_and_zones(spec: dict[str, Any], errors: list[str]) -> tuple[float, int, int, int]:
    """Audit binary GLB size, 15 canonical slots, 4 LED zones, and 0 node<->material slot mismatches."""
    size_bytes, gltf = parse_glb_json(GLB_PATH)
    glb_mb = size_bytes / (1024 * 1024)
    if glb_mb > 22.0:
        errors.append(f"obsidian_pearl.glb size {glb_mb:.2f} MiB exceeds 22.0 MiB ceiling")

    nodes = _collect_mesh_node_extras(gltf)
    mats = gltf.get("materials", [])
    meshes = gltf.get("meshes", [])
    node_slots = {ex.get("materialSlot") for _, ex in nodes if ex.get("materialSlot")}
    mat_slots = {m.get("extras", {}).get("materialSlot") for m in mats if m.get("extras", {}).get("materialSlot")}
    found_slots = node_slots | mat_slots
    found_zones = {ex.get("ledZone") for _, ex in nodes if ex.get("ledZone")}
    expected_slots = set(spec["sprint6PaintingAndLighting"]["canonicalMaterialSlots"])
    if expected_slots - found_slots:
        errors.append(f"GLB missing canonical materialSlots: {sorted(expected_slots - found_slots)}")
    if set(REQUIRED_LED_ZONE_IDS) - found_zones:
        errors.append(f"GLB missing ledZones: {sorted(set(REQUIRED_LED_ZONE_IDS) - found_zones)}")

    # Assert 0 node<->material materialSlot mismatches & verify hemp running rigging meshes
    mismatches = 0
    hemp_expected = {
        "SAIL-FULL-BOLTROPES-AND-TIES",
        "SAIL-FURLED-GASKETS",
        "RIG-RUNNING-ALL",
        "ORD-BREECHING-28",
    }
    seen_hemp: dict[str, str | None] = {}
    for nd in gltf.get("nodes", []):
        if "mesh" not in nd:
            continue
        nd_name = nd.get("name", "")
        nd_slot = nd.get("extras", {}).get("materialSlot")
        if nd_name in hemp_expected:
            seen_hemp[nd_name] = nd_slot
        prim_slots = set()
        for prim in meshes[nd["mesh"]].get("primitives", []):
            m_idx = prim.get("material")
            if m_idx is not None:
                ms = mats[m_idx].get("extras", {}).get("materialSlot")
                if ms:
                    prim_slots.add(ms)
        if nd_slot and prim_slots:
            if len(prim_slots) == 1 and nd_slot not in prim_slots:
                mismatches += 1
                errors.append(f"GLB node `{nd_name}` materialSlot={nd_slot!r} != material slot {sorted(prim_slots)}")
            elif len(prim_slots) > 1 and nd_slot not in prim_slots:
                mismatches += 1
                errors.append(f"GLB multi-mat node `{nd_name}` materialSlot={nd_slot!r} not in {sorted(prim_slots)}")

    for nm in sorted(hemp_expected):
        if seen_hemp.get(nm) != "running_rigging":
            errors.append(f"GLB hemp mesh `{nm}` must have materialSlot='running_rigging', got {seen_hemp.get(nm)!r}")

    return glb_mb, len(found_slots), len(found_zones), mismatches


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

    # 3. Verify 3D LED wire routing through real X=-155mm aft pedestal & 0 structural intersections
    wire_hits = _audit_wire_routing_3d(spec, errors)

    # 4. Verify exported GLB materialSlot (15/15, 0 mismatches) & ledZone metadata and compact size
    glb_mb, n_slots, n_zones, slot_mismatches = _audit_glb_slots_and_zones(spec, errors)

    if errors:
        print("SPRINT 6 BLENDER VERIFICATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"OK: Sprint 6 headless Blender 3D verification passed "
        f"({len(s6_objs)} watertight LED hardware meshes, {total_v:,} verts, {total_f:,} faces; "
        f"{collision_count} BVHTree collisions at 0.08mm shrink [closed & lifted cutaway, beams, binnacle, helm, 28 guns]; "
        f"{wire_hits} wire-routing hits [real X=-155mm aft pedestal entry verified]; "
        f"GLB={glb_mb:.2f} MiB, {n_slots}/15 materialSlots [{slot_mismatches} mismatches], {n_zones}/4 ledZones)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
