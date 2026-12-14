"""Pure-Python unit tests for DreamShipyard Sprint 7 Living Ship Animations & Moonlight Ocean."""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for rel in ("blender", "scripts"):
    p = os.path.join(ROOT, rel)
    if p not in sys.path:
        sys.path.insert(0, p)

from check_sprint7_animations import run_sprint7_audit
from hull_lines import HullLines
from ship_spec import load_ship_spec
from sprint7_animations import (
    compute_helm_axle_pivot_mm,
    compute_rudder_pivot_mm,
    compute_starboard_broadside_guns,
    evaluate_cannon_recoil_mm,
    evaluate_helm_wheel_deg,
    evaluate_stage_drop_offset_mm,
    validate_sprint7_spec,
)


class TestSprint7LivingAnimationsAndOcean(unittest.TestCase):
    def test_ssot_schema_pivots_and_dwl_alignment(self) -> None:
        spec = load_ship_spec()
        hull = HullLines(spec)
        stats, errors = validate_sprint7_spec(spec, hull)
        self.assertEqual(errors, [], f"Sprint 7 SSOT validation errors: {errors}")
        self.assertEqual(stats["rudderPivotMm"], compute_rudder_pivot_mm(spec))
        self.assertEqual(stats["helmAxlePivotMm"], compute_helm_axle_pivot_mm(spec, hull))
        self.assertEqual(stats["waterlineZMm"], 95.0)
        self.assertEqual(stats["starboardGunCount"], 14)

        guns = compute_starboard_broadside_guns(spec, hull)
        self.assertEqual(len(guns), 14)
        # All starboard guns must sit on -Y in Blender (+Z in Three.js)
        for g in guns:
            self.assertLess(g["muzzlePosMm"][1], -50.0)
            self.assertGreater(g["muzzlePosThreeM"][2], 0.05)

    def test_helm_rudder_gear_ratio_and_recoil_drop_exact_zero_rest(self) -> None:
        spec = load_ship_spec()
        s7 = spec["sprint7LivingAnimations"]

        rud, whl = evaluate_helm_wheel_deg(30.0, s7["helmRudderLinkage"])
        self.assertEqual(rud, 30.0)
        self.assertEqual(whl, 450.0)
        rud_c, whl_c = evaluate_helm_wheel_deg(-90.0, s7["helmRudderLinkage"])
        self.assertEqual(rud_c, -30.0)
        self.assertEqual(whl_c, -450.0)

        salute = s7["broadsideSalute"]
        self.assertEqual(evaluate_cannon_recoil_mm(0.0, salute), 0.0)
        self.assertAlmostEqual(evaluate_cannon_recoil_mm(salute["recoilOutSec"], salute), 14.0, places=5)
        self.assertEqual(evaluate_cannon_recoil_mm(salute["recoilOutSec"] + salute["recoilReturnSec"], salute), 0.0)

        drop = s7["stageDropAssembly"]
        self.assertAlmostEqual(evaluate_stage_drop_offset_mm(0.0, drop), 75.0, places=5)
        self.assertEqual(evaluate_stage_drop_offset_mm(1.0, drop), 0.0)

    def test_full_sprint7_audit_and_bom_immutability(self) -> None:
        errors, st = run_sprint7_audit()
        self.assertEqual(errors, [], f"Sprint 7 audit errors: {errors}")
        self.assertEqual(st["bom"]["totalBomRows"], 46)
        self.assertEqual(st["bom"]["base"], {"rows": 33, "parts": 965, "cny": 789.8})
        self.assertEqual(st["bom"]["packA"], {"rows": 7, "parts": 43, "cny": 238.0})
        self.assertEqual(st["bom"]["packB"], {"rows": 6, "parts": 11, "cny": 242.0})
        self.assertEqual(st["rendersValid"], 6)
        self.assertLessEqual(st["glb"]["glbSizeMiB"], 11.5)


if __name__ == "__main__":
    unittest.main()
