"""
Headless Blender 3D Verification Script for DreamShipyard Sprint 1 (`--with-blender`).

Builds the Sprint 1 POB skeleton + building jig + ghost hull scene from SSOT and verifies:
  - Every single one of the 48 extruded structural meshes is strictly watertight manifold
    (0 boundary edges, 0 non-manifold edges, 0 zero-area faces, 0 NaN/Inf vertices).
  - Assembled bulkhead max beam equals `beamMax - 2 * plankingDeductionMm` (210.80 mm)
    within +/- 0.5 mm and never pokes outside Sprint 0's outer lofted hull surface.
  - Ghost hull shell is watertight manifold.
"""
from __future__ import annotations

import math
import os
import sys

import bmesh
import bpy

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

    # Verify zero 3D bulkhead vertex pokes outside Sprint 0 outer hull surface (even before fairing bevel)
    bh_col = bpy.data.collections.get("Skeleton_Bulkheads")
    min_3d_clearance = 1e9
    if bh_col:
        for obj in bh_col.objects:
            for v in obj.data.vertices:
                w = obj.matrix_world @ v.co
                x_mm, y_mm, z_mm = w.x * 1000.0, abs(w.y * 1000.0), w.z * 1000.0
                if y_mm > 3.0:
                    y_hull = hull.half_breadth_at(x_mm, z_mm)
                    clr = y_hull - y_mm
                    min_3d_clearance = min(min_3d_clearance, clr)
                    if clr < 0.05:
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
        f"0 boundary, 0 non-manifold, 0 zero-area, 0 NaN, 0 hull poke-through)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
