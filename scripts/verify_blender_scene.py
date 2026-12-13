"""
Headless Blender verification script for DreamShipyard (`--with-blender`).

Builds the Sprint 0 3D silhouette scene directly from `shared/ship_spec.json` and verifies:
  - Non-empty expected collections
  - Zero NaN/Inf vertices & expected ship object count
  - Overall LOA, hull length, max beam, and overall height within +/-2.5% of SSOT
"""
from __future__ import annotations

import os
import sys

import bpy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(ROOT, "blender")
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

from build_silhouette import build_scene

EXPECTED_COLLECTIONS = ("Hull", "SternAndDeck", "MastsAndSails", "Rigging", "DisplayCradle", "Studio")
TOLERANCE_RATIO = 0.025


def _within_tol(actual: float, expected: float, label: str, errors: list[str]) -> None:
    rel = abs(actual - expected) / max(1e-6, expected)
    if rel > TOLERANCE_RATIO:
        errors.append(
            f"{label}: actual={actual:.2f}mm vs SSOT={expected:.2f}mm (error {rel * 100:.2f}% > {TOLERANCE_RATIO * 100:.1f}%)"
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

    if errors:
        print("BLENDER SCENE VERIFICATION FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("OK: Headless Blender scene verification passed within +/-2.5% SSOT tolerances.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
