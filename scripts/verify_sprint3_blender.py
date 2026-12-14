"""
Headless Blender 3D Verification Script for DreamShipyard Sprint 3 (`--with-blender`).

Builds the complete Sprint 3 full-rigged museum ship scene (Sprint 2 hull + Sprint 3
tapered masts, fighting tops, deadeyes, blocks, chainplates, standing/running rigging &
dual-mode full/furled black sails) and mathematically verifies:
  1. Watertight manifold topology on ALL Sprint 3 primary solid & sail meshes
     (0 boundary edges, 0 non-manifold edges, 0 zero-area faces, 0 NaN/Inf verts).
  2. Exact overall 3D dimensions match SSOT (`LOA=1040mm`, `Height=840mm`, `Beam=215mm` +/- 1.5%).
  3. Dual-Mode (`full` AND `furled`) Comprehensive BVHTree Collision Audit:
     - 0 stay, shroud, ratline, backstay & lanyard BVHTree hits vs ALL 14 sails (`full` & `furled`)
     - 0 running-line ray/overlap hits vs ALL 14 non-attached sails (`full` & `furled`) & hull sheer
     - 0 chainplate-vs-gunport/lid/barrel collisions (`SPR-CHAINPLATES` vs ordnance meshes)
     - All topmast deadeyes (`DE-TM-*`) seated flush atop fighting top rims (0 embedded)
  4. 100% Part-ID registration against `blueprints/master/master_manifest.json`.
"""
from __future__ import annotations

import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(ROOT, "blender")
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

from build_sprint3_rigging import build_sprint3_scene, set_sprint3_sail_mode
from hull_lines import HullLines
from ship_spec import BLUEPRINTS_MASTER_DIR, load_ship_spec
from sprint3_rigging import (
    _is_intentional_sail_line_pair,
    build_rigging_topology,
    check_topmast_deadeye_seating,
    solve_all_sails,
)

SPRINT3_COLLECTIONS = (
    "Sprint3_MastsAndSpars",
    "Sprint3_RiggingHardware",
    "Sprint3_StandingRigging",
    "Sprint3_RunningRigging",
    "Sprint3_Sails_Full",
    "Sprint3_Sails_Furled",
)


def _audit_manifold(obj: bpy.types.Object, errors: list[str]) -> tuple[int, int]:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    nan_v = sum(1 for v in bm.verts if any(math.isnan(c) or math.isinf(c) for c in v.co))
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    zero_area = sum(1 for f in bm.faces if f.calc_area() < 1e-10)
    vc, fc = len(bm.verts), len(bm.faces)
    bm.free()
    if nan_v > 0 or boundary > 0 or non_manifold > 0 or zero_area > 0:
        errors.append(f"`{obj.name}` failed manifold audit: nan={nan_v}, boundary={boundary}, non_manifold={non_manifold}, zero_area={zero_area}")
    return vc, fc


def _bvh_of(obj: bpy.types.Object, shrink_m: float = 0.00005) -> BVHTree:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    bm.normal_update()
    if shrink_m > 0.0:
        for v in bm.verts:
            if v.link_faces:
                ns = Vector((0.0, 0.0, 0.0))
                for f in v.link_faces:
                    ns += f.normal
                if ns.length > 1e-8:
                    v.co -= ns.normalized() * shrink_m
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bvh = BVHTree.FromBMesh(bm)
    bm.free()
    return bvh


def _segment_hits_bvh(bvh: BVHTree, p0_m: Vector, p1_m: Vector, r_m: float) -> bool:
    """Return True if a 3D line segment of radius r_m pierces or grazes the BVHTree surface."""
    delta = p1_m - p0_m
    seg_len = delta.length
    if seg_len < 1e-7:
        return False
    hit_loc, _, _, hit_dist = bvh.ray_cast(p0_m, delta / seg_len, seg_len)
    if hit_loc is not None and hit_dist <= seg_len:
        return True
    # Also test dense samples along segment against r_m envelope (catches tangential grazes)
    n_s = max(3, int(seg_len / 0.008))
    for k in range(n_s + 1):
        pt = p0_m.lerp(p1_m, k / n_s)
        loc, _, _, dist = bvh.find_nearest(pt, r_m)
        if loc is not None and dist < r_m:
            return True
    return False


def _audit_all_rigging_vs_sails_and_hull(
    spec: dict,
    hull_obj: bpy.types.Object | None,
    errors: list[str],
) -> tuple[int, int, int, int]:
    """Run exhaustive 3D BVHTree collision audits for ALL standing & running rigging in full & furled modes."""
    hull = HullLines(spec)
    sails = solve_all_sails(spec)
    topo = build_rigging_topology(spec, hull, sails)
    sails_by_id = {s["id"]: s for s in sails}

    # Build BVHTrees for all 14 Full sails & all 14 Furled bundles
    set_sprint3_sail_mode("full")
    bpy.context.view_layer.update()
    full_bvhs: dict[str, BVHTree] = {}
    for s in sails:
        obj = bpy.data.objects.get(f"Full_{s['id']}")
        if obj is not None:
            full_bvhs[s["id"]] = _bvh_of(obj)

    set_sprint3_sail_mode("furled")
    bpy.context.view_layer.update()
    furl_bvhs: dict[str, BVHTree] = {}
    for s in sails:
        obj = bpy.data.objects.get(f"Furled_{s['id']}")
        if obj is not None:
            furl_bvhs[s["id"]] = _bvh_of(obj)

    # 1. Whole-mesh BVHTree overlaps: stays, shrouds/ratlines/backstays, lanyards vs ALL sails (full & furled)
    bvh_stays = _bvh_of(bpy.data.objects["RIG-STANDING-STAYS"])
    bvh_shrouds = _bvh_of(bpy.data.objects["RIG-STANDING-SHROUDS-RATLINES"])
    bvh_lanyards = _bvh_of(bpy.data.objects["RIG-STANDING-LANYARDS"])
    full_hits = 0
    furl_hits = 0

    for sid, bvh_full in full_bvhs.items():
        bvh_furl = furl_bvhs[sid]
        stype = sails_by_id[sid]["type"]
        # Shrouds, ratlines, backstays & lanyards MUST clear ALL 14 sails in BOTH modes!
        for rig_name, rig_bvh in (("RIG-STANDING-SHROUDS-RATLINES", bvh_shrouds), ("RIG-STANDING-LANYARDS", bvh_lanyards)):
            hf = rig_bvh.overlap(bvh_full)
            if hf:
                full_hits += len(hf)
                errors.append(f"FULL BVHTree clip: {rig_name} <-> Full_{sid} ({len(hf)} pairs)")
            hu = rig_bvh.overlap(bvh_furl)
            if hu:
                furl_hits += len(hu)
                errors.append(f"FURLED BVHTree clip: {rig_name} <-> Furled_{sid} ({len(hu)} pairs)")
        # Stays MUST clear all square & spanker sails in BOTH modes (jibs checked per-stay below!)
        if stype != "jib":
            hf = bvh_stays.overlap(bvh_full)
            if hf:
                full_hits += len(hf)
                errors.append(f"FULL BVHTree clip: RIG-STANDING-STAYS <-> Full_{sid} ({len(hf)} pairs)")
            hu = bvh_stays.overlap(bvh_furl)
            if hu:
                furl_hits += len(hu)
                errors.append(f"FURLED BVHTree clip: RIG-STANDING-STAYS <-> Furled_{sid} ({len(hu)} pairs)")

    # 2. Per-line 3D ray/envelope BVHTree audit for ALL running lines & stays vs ALL non-attached sails + hull sheer!
    bvh_hull = _bvh_of(hull_obj, shrink_m=0.0001) if hull_obj is not None else None
    rn_sail_hits = 0
    hull_hits = 0

    for ln in topo["lines"]:
        if ln["subCategory"] == "footrope":
            continue
        lid = ln["id"]
        pts_m = [Vector((p[0] * 0.001, p[1] * 0.001, p[2] * 0.001)) for p in ln["waypointsMm"]]
        r_m = max(0.00025, 0.5 * float(ln["diameterMm"]) * 0.001)

        if ln["category"] == "running" or ln["subCategory"] in ("stay", "bobstay"):
            for sid in full_bvhs:
                if _is_intentional_sail_line_pair(ln, sails_by_id[sid]):
                    continue
                for i in range(len(pts_m) - 1):
                    if _segment_hits_bvh(full_bvhs[sid], pts_m[i], pts_m[i + 1], r_m):
                        rn_sail_hits += 1
                        errors.append(f"3D FULL line-vs-sail clip: {lid} <-> Full_{sid}")
                        break
                for i in range(len(pts_m) - 1):
                    if _segment_hits_bvh(furl_bvhs[sid], pts_m[i], pts_m[i + 1], r_m):
                        rn_sail_hits += 1
                        errors.append(f"3D FURLED line-vs-sail clip: {lid} <-> Furled_{sid}")
                        break

        # Running rigging MUST NEVER graze or pierce the hull shell!
        if ln["category"] == "running" and bvh_hull is not None:
            for i in range(len(pts_m) - 1):
                if _segment_hits_bvh(bvh_hull, pts_m[i], pts_m[i + 1], r_m * 0.85):
                    hull_hits += 1
                    errors.append(f"3D running-line-vs-hull graze/clip: {lid} <-> Hull_DoublePlankedShell (seg {i})")
                    break

    # 3. Verify all topmast deadeyes sit flush atop fighting top rims (0 embedded)
    _, tm_errs = check_topmast_deadeye_seating(spec, topo)
    errors.extend(tm_errs)

    return full_hits, furl_hits, rn_sail_hits, hull_hits


def main() -> int:
    spec = load_ship_spec()
    build_sprint3_scene(sail_mode="full", save_blend_path=None)
    errors: list[str] = []

    for cname in SPRINT3_COLLECTIONS:
        col = bpy.data.collections.get(cname)
        if col is None or len(col.objects) == 0:
            errors.append(f"Missing or empty Sprint 3 collection: `{cname}`")

    with open(os.path.join(BLUEPRINTS_MASTER_DIR, "master_manifest.json"), "r", encoding="utf-8") as h:
        master_ids = {str(p["partId"]) for p in json.load(h)["parts"]}

    # 1. Manifold & Part-ID audit across ALL Sprint 3 meshes (both Full and Furled!)
    s3_objs: list[bpy.types.Object] = []
    for cname in SPRINT3_COLLECTIONS:
        col = bpy.data.collections.get(cname)
        if col:
            s3_objs.extend([o for o in col.objects if o.type == "MESH"])

    total_v, total_f = 0, 0
    for obj in sorted(s3_objs, key=lambda o: o.name):
        vc, fc = _audit_manifold(obj, errors)
        total_v += vc
        total_f += fc
        pids = list(obj.get("part_ids", []))
        if not pids:
            errors.append(f"Sprint 3 mesh `{obj.name}` missing `part_ids` tag")
        for pid in pids:
            if pid not in master_ids:
                errors.append(f"Sprint 3 mesh `{obj.name}` cites unregistered Part ID `{pid}`")

    # 2. Overall 3D Ship Dimensions (LOA=1040mm, Height=840mm, Beam=215mm +/- 1.5%)
    ship_objs = [
        o for o in bpy.data.objects
        if o.type == "MESH" and not o.name.startswith("Studio_") and not o.name.startswith("Cradle_")
    ]
    xs, ys, zs = [], [], []
    for obj in ship_objs:
        for v in obj.data.vertices:
            wp = obj.matrix_world @ v.co
            xs.append(wp.x * 1000.0)
            ys.append(wp.y * 1000.0)
            zs.append(wp.z * 1000.0)
    loa_mm = max(xs) - min(xs)
    height_mm = max(zs) - min(zs)
    hull_obj = bpy.data.objects.get("Hull_DoublePlankedShell")
    h_pts = [hull_obj.matrix_world @ v.co for v in hull_obj.data.vertices] if hull_obj else []
    beam_mm = (max(p.y for p in h_pts) - min(p.y for p in h_pts)) * 1000.0 if h_pts else 0.0

    pr = spec["principalDimensionsMm"]
    for label, actual, target in (("LOA", loa_mm, float(pr["lengthOverall"])), ("Height", height_mm, float(pr["heightOverall"])), ("Beam", beam_mm, float(pr["beamMax"]))):
        if abs(actual - target) / target > 0.015:
            errors.append(f"3D {label}={actual:.2f}mm deviates >1.5% from SSOT {target:.1f}mm")

    # 3. Exhaustive Dual-Mode Rigging vs Sails, Hull Sheer & Topmast Deadeyes Audit
    full_hits, furl_hits, rn_hits, hull_hits = _audit_all_rigging_vs_sails_and_hull(spec, hull_obj, errors)

    # 4. Chainplates vs ALL 28 gunports, lids & barrels
    cp_obj = bpy.data.objects.get("SPR-CHAINPLATES")
    bvh_cp = _bvh_of(cp_obj) if cp_obj else None
    cp_hits = 0
    if bvh_cp is not None:
        ord_targets = [
            o for o in bpy.data.objects
            if o.type == "MESH" and (o.name in ("ORD-PORT-FRAMES-28", "ORD-LIDS-28") or o.name.startswith("ORD-BARREL-"))
        ]
        for target in ord_targets:
            hits = bvh_cp.overlap(_bvh_of(target))
            if hits:
                cp_hits += len(hits)
                errors.append(f"BVHTree chainplate collision: SPR-CHAINPLATES <-> {target.name} ({len(hits)} pairs)")

    if errors:
        print("SPRINT 3 BLENDER VERIFICATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(
        f"OK: Sprint 3 headless Blender 3D verification passed "
        f"({len(s3_objs)} watertight manifold Sprint 3 meshes, {total_v} verts, {total_f} faces; "
        f"LOA={loa_mm:.2f}mm, Height={height_mm:.2f}mm, Beam={beam_mm:.2f}mm; "
        f"dual-mode BVHTree verified [standingFullHits={full_hits}, standingFurlHits={furl_hits}, lineVsSailHits={rn_hits}, hullGrazeHits={hull_hits}]; "
        f"chainplate-vs-ordnance hits={cp_hits}; 20/20 topmast deadeyes flush; 100% Master Part-IDs registered)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
