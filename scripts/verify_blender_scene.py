"""
Headless Blender verification script for DreamShipyard (`--with-blender`).

Builds the Sprint 0 3D silhouette scene directly from `shared/ship_spec.json` and verifies:
  - Non-empty expected collections
  - Zero NaN/Inf vertices & expected ship object count
  - Overall LOA, hull length, max beam, and overall height within +/-2.5% of SSOT
  - Strict bmesh watertight manifold topology (0 boundary, 0 non-manifold, 0 zero-area faces)
    on primary solid meshes (`Hull_LoftedShell`, `Hull_KeelStemSternpost`, `Stern_RakedTransom`,
    `Stern_QuarterGalleries`).
"""
from __future__ import annotations

import os
import sys

import bmesh
import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(ROOT, "blender")
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

from build_silhouette import build_scene

EXPECTED_COLLECTIONS = ("Hull", "SternAndDeck", "MastsAndSails", "Rigging", "DisplayCradle", "Studio")
PRIMARY_SOLID_MESHES = (
    "Hull_LoftedShell",
    "Hull_KeelStemSternpost",
    "Stern_RakedTransom",
    "Stern_QuarterGalleries",
)
TOLERANCE_RATIO = 0.025


def _within_tol(actual: float, expected: float, label: str, errors: list[str]) -> None:
    rel = abs(actual - expected) / max(1e-6, expected)
    if rel > TOLERANCE_RATIO:
        errors.append(
            f"{label}: actual={actual:.2f}mm vs SSOT={expected:.2f}mm (error {rel * 100:.2f}% > {TOLERANCE_RATIO * 100:.1f}%)"
        )


def _audit_manifold_solid(obj_name: str, errors: list[str]) -> None:
    """Audit a primary solid mesh for zero boundary edges, zero non-manifold edges, and zero-area faces."""
    obj = bpy.data.objects.get(obj_name)
    if obj is None or obj.type != "MESH":
        errors.append(f"Missing primary solid mesh `{obj_name}`")
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    boundary = sum(1 for e in bm.edges if e.is_boundary)
    non_manifold = sum(1 for e in bm.edges if not e.is_manifold)
    zero_area = sum(1 for f in bm.faces if f.calc_area() < 1e-10)
    v_cnt, f_cnt = len(bm.verts), len(bm.faces)
    bm.free()

    print(
        f"  Topology [{obj_name}]: verts={v_cnt}, faces={f_cnt}, "
        f"boundary={boundary}, non_manifold={non_manifold}, zero_area={zero_area}"
    )
    if boundary > 0 or non_manifold > 0 or zero_area > 0:
        errors.append(
            f"`{obj_name}` failed manifold audit: boundary={boundary}, non_manifold={non_manifold}, zero_area={zero_area}"
        )


def main() -> int:
    report = build_scene(sail_mode="full", save_blend_path=None)
    errors: list[str] = []

    for col_name in EXPECTED_COLLECTIONS:
        col = bpy.data.collections.get(col_name)
        if col is None or len(col.objects) == 0:
            errors.append(f"Expected non-empty Blender collection `{col_name}`")

    sb = report["shipBoundsMm"]
    hb = report["hullBoundsMm"]
    exp = report["expectedMm"]

    if sb.get("nanVerts", 0) != 0:
        errors.append(f"Found {sb['nanVerts']} NaN/Inf vertices in ship meshes")
    if sb.get("objCount", 0) < 25:
        errors.append(f"Unexpectedly low ship object count: {sb.get('objCount', 0)} (expected >= 25)")

    _within_tol(sb["lengthMm"], exp["lengthOverall"], "Length Overall (LOA)", errors)
    _within_tol(hb["hullLengthMm"], exp["hullLength"], "Hull Length", errors)
    _within_tol(hb["beamMaxMm"], exp["beamMax"], "Hull Max Beam", errors)
    _within_tol(sb["heightMm"], exp["heightOverall"], "Height Overall", errors)

    print("=== DreamShipyard Primary Solid Mesh Topology Audit ===")
    for mesh_name in PRIMARY_SOLID_MESHES:
        _audit_manifold_solid(mesh_name, errors)

    if errors:
        print("BLENDER SCENE VERIFICATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("OK: Headless Blender scene verification & watertight manifold topology audit passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
