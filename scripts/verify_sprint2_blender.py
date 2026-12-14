"""
Headless Blender 3D Verification Script for DreamShipyard Sprint 2 (`--with-blender`).

Builds the complete Sprint 2 double-planked hull, cutaway decks, stern castle & lanterns,
28-gun dual-deck ordnance, and deck furniture scene from SSOT and mathematically verifies:
  1. Watertight manifold topology on ALL primary Sprint 2 meshes
     (0 boundary edges, 0 non-manifold edges, 0 zero-area faces, 0 NaN/Inf verts).
  2. Outer double-planked hull dimensions match SSOT (`Hull=760mm`, `MaxBeam=215mm` +/- 1.5%).
  3. ALL 28 gun carriages (`ORD-CAR-*`) seated flush on their exact cambered deck surfaces
     (`|z_wheel_bottom - deck_z| <= 0.40 mm`, zero floating cannons!).
  4. 100% Blender object Part-ID registration against `blueprints/sprint2/parts_manifest.json`.
  5. Strict shrunk-`BVHTree` collision audit (`0.15 mm` inward shrink) proving ZERO unintended
     solid collisions among cannons/carriages, hatches, ladders, capstan, helm, binnacle,
     bilge pumps, belfry, mast partners, cutaway panel/beams, wales, and stern lanterns.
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

from build_sprint2_hull import build_sprint2_scene
from hull_lines import HullLines
from ship_spec import BLUEPRINTS_SPRINT2_DIR, deck_z_at_mm, load_ship_spec

EXPECTED_COLLECTIONS = (
    "Sprint2_InternalSkeleton",
    "Sprint2_HullPlanking",
    "Sprint2_DecksAndCutaway",
    "Sprint2_SternAndLanterns",
    "Sprint2_Ordnance28",
    "Sprint2_DeckFurniture",
    "DisplayCradle",
)
SHRINK_MM = 0.15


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
        errors.append(
            f"`{obj.name}` failed manifold audit: nan={nan_v}, boundary={boundary}, "
            f"non_manifold={non_manifold}, zero_area={zero_area}"
        )
    return vc, fc


def _build_shrunk_bvh(obj: bpy.types.Object, shrink_m: float) -> tuple[BVHTree, tuple[float, float, float, float, float, float]]:
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.transform(obj.matrix_world)
    bm.normal_update()
    for v in bm.verts:
        if v.link_faces:
            ns = Vector((0.0, 0.0, 0.0))
            for f in v.link_faces:
                ns += f.normal
            if ns.length > 1e-8:
                v.co -= ns.normalized() * shrink_m
    bmesh.ops.triangulate(bm, faces=bm.faces)
    xs = [v.co.x for v in bm.verts]
    ys = [v.co.y for v in bm.verts]
    zs = [v.co.z for v in bm.verts]
    bvh = BVHTree.FromBMesh(bm)
    bm.free()
    return bvh, (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def _aabb_overlap(a: tuple[float, float, float, float, float, float], b: tuple[float, float, float, float, float, float]) -> bool:
    return not (a[3] < b[0] or b[3] < a[0] or a[4] < b[1] or b[4] < a[1] or a[5] < b[2] or b[5] < a[2])


def _audit_28_gun_seating(spec: dict, hull: HullLines, errors: list[str]) -> tuple[int, float]:
    """Verify all 28 gun carriages have wheels seated flush on their exact local cambered deck (<= 0.40 mm)."""
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    car_objs = sorted([o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith("ORD-CAR-")], key=lambda o: o.name)
    if len(car_objs) != 28:
        errors.append(f"Expected 28 individual gun carriage meshes (`ORD-CAR-*`), found {len(car_objs)}")

    max_err = 0.0
    for obj in car_objs:
        dk_id = str(obj.get("deck_id", ""))
        dk = decks.get(dk_id)
        if dk is None:
            errors.append(f"{obj.name}: missing valid deck_id custom property")
            continue
        # Evaluate world vertex with lowest Z (lowest wheel contact point)
        world_pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
        min_v = min(world_pts, key=lambda p: p.z)
        x_mm, y_mm, z_min_mm = min_v.x * 1000.0, min_v.y * 1000.0, min_v.z * 1000.0
        z_dk = deck_z_at_mm(dk, x_mm, y_mm, hull.params_at_x(x_mm).half_beam_mm)
        err = abs(z_min_mm - z_dk)
        max_err = max(max_err, err)
        if err > 0.40:
            errors.append(f"{obj.name}: wheel bottom Z={z_min_mm:.2f}mm vs deck Z={z_dk:.2f}mm (error {err:.2f}mm > 0.40mm)")
    return len(car_objs), max_err


def _audit_collisions(errors: list[str]) -> int:
    """Audit unintended solid collisions via shrunk BVHTree across all Sprint 2 fittings, ordnance, cutaway & lanterns."""
    audit_names: list[str] = []
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if obj.type != "MESH":
            continue
        if obj.name.startswith(("ORD-CAR-", "FIT-HATCH-", "FIT-LADDER-", "FIT-PUMP-", "FIT-CAPSTAN", "FIT-HELM", "FIT-BINNACLE", "FIT-BELFRY", "FIT-PARTNER-", "BEAM-", "DK-CUTAWAY-MAIN", "WALE-", "STN-LANTERN-")):
            if not obj.name.endswith("-GLOW") and not obj.name.endswith("-BELL"):
                audit_names.append(obj.name)
    # Also include decks & hull shell to catch sinking fittings or protruding carriages/wales
    for extra in ("DK-PLK-LOWER", "DK-PLK-MAIN", "DK-PLK-FC", "DK-PLK-QD", "DK-PLK-POOP", "Hull_DoublePlankedShell"):
        if bpy.data.objects.get(extra) is not None:
            audit_names.append(extra)

    shrink_m = SHRINK_MM * 0.001
    entries = []
    for name in audit_names:
        obj = bpy.data.objects[name]
        bvh, aabb = _build_shrunk_bvh(obj, shrink_m)
        entries.append((name, bvh, aabb))

    colliding = 0
    for i in range(len(entries)):
        na, ba, aa = entries[i]
        for j in range(i + 1, len(entries)):
            nb, bb, ab = entries[j]
            if not _aabb_overlap(aa, ab):
                continue
            hits = ba.overlap(bb)
            if hits:
                colliding += 1
                errors.append(f"Sprint 2 BVHTree collision ({SHRINK_MM:.2f}mm shrink): `{na}` <-> `{nb}` ({len(hits)} tri pairs)")
    return colliding


def main() -> int:
    spec = load_ship_spec()
    hull = HullLines(spec)
    build_sprint2_scene(save_blend_path=None)
    errors: list[str] = []

    for col_name in EXPECTED_COLLECTIONS:
        col = bpy.data.collections.get(col_name)
        if col is None or len(col.objects) == 0:
            errors.append(f"Expected non-empty Sprint 2 collection `{col_name}`")

    # Load registered Sprint 2 Part IDs from parts_manifest.json
    manifest_path = os.path.join(BLUEPRINTS_SPRINT2_DIR, "parts_manifest.json")
    with open(manifest_path, "r", encoding="utf-8") as handle:
        manifest = json.load(handle)
    registered_ids = {p["partId"] for p in manifest["parts"]}

    # 1. Manifold & Part-ID registration audit across ALL non-studio mesh objects
    total_v, total_f, audited = 0, 0, 0
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if obj.type != "MESH" or obj.name.startswith("Studio_"):
            continue
        vc, fc = _audit_manifold(obj, errors)
        total_v += vc
        total_f += fc
        audited += 1
        pids = list(obj.get("part_ids", []))
        if not pids:
            errors.append(f"Blender mesh `{obj.name}` missing `part_ids` registration tag")
        else:
            for pid in pids:
                if pid not in registered_ids:
                    errors.append(f"Blender mesh `{obj.name}` references unregistered Part ID `{pid}`")

    # 2. Outer hull bounds match SSOT (Hull=760mm, MaxBeam=215mm within +/-1.5%)
    hull_obj = bpy.data.objects.get("Hull_DoublePlankedShell")
    if hull_obj is None:
        errors.append("Missing `Hull_DoublePlankedShell`")
        hull_len_mm, hull_beam_mm = 0.0, 0.0
    else:
        pts = [hull_obj.matrix_world @ v.co for v in hull_obj.data.vertices]
        hull_len_mm = (max(p.x for p in pts) - min(p.x for p in pts)) * 1000.0
        hull_beam_mm = (max(p.y for p in pts) - min(p.y for p in pts)) * 1000.0
        exp_l = float(spec["principalDimensionsMm"]["hullLength"])
        exp_b = float(spec["principalDimensionsMm"]["beamMax"])
        if abs(hull_len_mm - exp_l) / exp_l > 0.015:
            errors.append(f"Hull_DoublePlankedShell length={hull_len_mm:.2f}mm deviates >1.5% from {exp_l}mm")
        if abs(hull_beam_mm - exp_b) / exp_b > 0.015:
            errors.append(f"Hull_DoublePlankedShell maxBeam={hull_beam_mm:.2f}mm deviates >1.5% from {exp_b}mm")

    # 3. All 28 gun carriages seated flush on their decks
    gun_cnt, max_gun_err = _audit_28_gun_seating(spec, hull, errors)

    # 4. Shrunk-BVHTree collision audit
    col_cnt = _audit_collisions(errors)

    if errors:
        print("SPRINT 2 BLENDER VERIFICATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print(
        f"OK: Sprint 2 headless Blender 3D verification passed "
        f"({audited} watertight manifold meshes, {total_v} verts, {total_f} faces; "
        f"Hull={hull_len_mm:.2f}mm, MaxBeam={hull_beam_mm:.2f}mm; "
        f"{gun_cnt}/28 carriages seated flush maxErr={max_gun_err:.3f}mm <= 0.40mm; "
        f"100% Part-IDs registered; {col_cnt} BVHTree collisions at {SHRINK_MM:.2f}mm shrink)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
