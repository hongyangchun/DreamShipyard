"""
Headless Blender 3D Verification Script for DreamShipyard Sprint 1 (`--with-blender`).

Builds the Sprint 1 POB skeleton + building jig + ghost hull scene from SSOT and verifies:
  1. Strict watertight manifold topology across all 48 extruded structural meshes + GhostHull
     (0 boundary edges, 0 non-manifold edges, 0 zero-area faces, 0 NaN/Inf vertices).
  2. Strict 3D shrunk-`BVHTree` collision audit (`0.15 mm` inward normal shrink) across all
     48 assembled Sprint 1 solid parts -> MUST report strictly ZERO colliding pairs.
  3. Assembled bulkhead max beam equals `beamMax - 2 * plankingDeductionMm` (210.80 mm)
     within +/- 0.5 mm and zero 3D bulkhead vertices poke outside Sprint 0's outer hull.
"""
from __future__ import annotations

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

from build_skeleton import build_sprint1_scene
from hull_lines import HullLines
from ship_spec import load_ship_spec

EXPECTED_COLLECTIONS = (
    "Skeleton_Backbone",
    "Skeleton_Bulkheads",
    "Skeleton_Stringers",
    "Skeleton_SubDecks",
    "BuildingJig",
    "GhostHull",
)
SHRINK_MM = 0.15


def _audit_manifold(obj: bpy.types.Object, errors: list[str]) -> tuple[int, int]:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    nan_v = sum(1 for v in bm.verts if any(math.isnan(c) or math.isinf(c) for c in v.co))
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    zero_area = sum(1 for f in bm.faces if f.calc_area() < 1e-10)
    v_cnt, f_cnt = len(bm.verts), len(bm.faces)
    bm.free()

    if nan_v > 0 or boundary > 0 or non_manifold > 0 or zero_area > 0:
        errors.append(
            f"`{obj.name}` failed manifold audit: nan={nan_v}, boundary={boundary}, "
            f"non_manifold={non_manifold}, zero_area={zero_area}"
        )
    return v_cnt, f_cnt


def _build_shrunk_bvh(obj: bpy.types.Object, shrink_m: float) -> tuple[BVHTree, tuple[float, float, float, float, float, float]]:
    """Build world-space `BVHTree` with faces shrunk inward by `shrink_m` along vertex normals."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    bm.normal_update()
    # Move each vertex inward along its averaged incident face normal (clamped to avoid inversion)
    for v in bm.verts:
        if v.link_faces:
            n_sum = Vector((0.0, 0.0, 0.0))
            for f in v.link_faces:
                n_sum += f.normal
            if n_sum.length > 1e-8:
                v.co -= n_sum.normalized() * shrink_m
    bmesh.ops.triangulate(bm, faces=bm.faces)
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    aabb = (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))
    bvh = BVHTree.FromBMesh(bm)
    bm.free()
    return bvh, aabb


def _aabb_overlap(a: tuple[float, float, float, float, float, float], b: tuple[float, float, float, float, float, float]) -> bool:
    return not (a[3] < b[0] or b[3] < a[0] or a[4] < b[1] or b[4] < a[1] or a[5] < b[2] or b[5] < a[2])


def _audit_3d_bvhtree_collisions(part_names: list[str], errors: list[str]) -> int:
    """Audit all assembled Sprint 1 solid parts for > 0.15 mm 3D penetration via shrunk BVHTree."""
    shrink_m = SHRINK_MM * 0.001
    entries: list[tuple[str, BVHTree, tuple[float, float, float, float, float, float]]] = []
    for name in part_names:
        obj = bpy.data.objects.get(name)
        if obj is not None and obj.type == "MESH":
            bvh, aabb = _build_shrunk_bvh(obj, shrink_m)
            entries.append((name, bvh, aabb))

    colliding_pairs: list[tuple[str, str, int]] = []
    n = len(entries)
    for i in range(n):
        na, ba, aa = entries[i]
        for j in range(i + 1, n):
            nb, bb, ab = entries[j]
            if not _aabb_overlap(aa, ab):
                continue
            hits = ba.overlap(bb)
            if hits:
                colliding_pairs.append((na, nb, len(hits)))

    for na, nb, hit_cnt in colliding_pairs:
        errors.append(f"3D BVHTree collision ({SHRINK_MM:.2f}mm shrink): `{na}` <-> `{nb}` ({hit_cnt} overlapping tri pairs)")
    return len(colliding_pairs)


def main() -> int:
    spec = load_ship_spec()
    hull = HullLines(spec)
    report = build_sprint1_scene(save_blend_path=None)
    errors: list[str] = []

    for col_name in EXPECTED_COLLECTIONS:
        col = bpy.data.collections.get(col_name)
        if col is None or len(col.objects) == 0:
            errors.append(f"Expected non-empty Sprint 1 collection `{col_name}`")

    total_verts = 0
    total_faces = 0
    audited = 0
    for name in report["partNames"] + ["Hull_LoftedShell"]:
        obj = bpy.data.objects.get(name)
        if obj is None or obj.type != "MESH":
            errors.append(f"Missing expected Sprint 1 mesh `{name}`")
            continue
        vc, fc = _audit_manifold(obj, errors)
        total_verts += vc
        total_faces += fc
        audited += 1

    # Strict 3D shrunk-BVHTree solid collision audit across all 48 assembled structural parts
    collision_count = _audit_3d_bvhtree_collisions(report["partNames"], errors)

    # Verify BH-08 max 3D beam matches exact beamMax - 2 * plankingDeductionMm = 210.80 mm
    bh8 = bpy.data.objects.get("BH-08")
    if bh8 is not None:
        ys = [(bh8.matrix_world @ v.co).y * 1000.0 for v in bh8.data.vertices]
        actual_beam = max(ys) - min(ys)
        exp_beam = float(spec["principalDimensionsMm"]["beamMax"]) - 2.0 * float(
            spec["sprint1Fabrication"]["tolerancesMm"]["plankingDeductionMm"]
        )
        if abs(actual_beam - exp_beam) > 0.5:
            errors.append(f"3D BH-08 beam={actual_beam:.2f}mm != expected {exp_beam:.2f}mm")

    # Verify zero 3D bulkhead vertex pokes outside Sprint 0 outer hull surface
    bh_col = bpy.data.collections.get("Skeleton_Bulkheads")
    if bh_col:
        for obj in bh_col.objects:
            for v in obj.data.vertices:
                w = obj.matrix_world @ v.co
                x_mm, y_mm, z_mm = w.x * 1000.0, abs(w.y * 1000.0), w.z * 1000.0
                if y_mm > 3.0:
                    y_hull = hull.half_breadth_at(x_mm, z_mm)
                    if y_hull - y_mm < 0.05:
                        errors.append(
                            f"3D {obj.name} vertex ({x_mm:.1f},{y_mm:.1f},{z_mm:.1f}) pokes outside hull ({y_hull:.1f})"
                        )
                        break

    if errors:
        print("SPRINT 1 BLENDER VERIFICATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(
        f"OK: Sprint 1 headless Blender 3D verification passed "
        f"({audited} watertight manifold meshes, {total_verts} verts, {total_faces} faces; "
        f"0 boundary, 0 non-manifold, 0 zero-area, 0 NaN, 0 hull poke-through, "
        f"{collision_count} BVHTree collisions at {SHRINK_MM:.2f}mm shrink)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
