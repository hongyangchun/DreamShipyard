"""Pure-Python unit tests for DreamShipyard Sprint 5 STLs, PE-BRASS-01 photo-etch & Upgrade Pack A."""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _sub in ("blender", "scripts"):
    _p = os.path.join(ROOT, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import check_sprint5_stl_and_pe as s5_audit
import export_sprint5_pe_and_bom as s5_exp


class TestSprint5SculptsAndPhotoEtch(unittest.TestCase):
    """Validate Sprint 5 watertight binary STLs, PE-BRASS-01 brass fret & Master BOM integration."""

    def test_pe_brass_01_deterministic_exports_and_83_parts(self) -> None:
        layout = s5_exp.build_pe_brass_01_layout()
        self.assertEqual(layout["widthMm"], 120.0)
        self.assertEqual(layout["heightMm"], 80.0)
        self.assertEqual(len(layout["parts"]), 83)
        ok, msgs = s5_exp.export_sprint5_pe_and_bom(check=True)
        self.assertTrue(ok, f"Sprint 5 PE/BOM export drift detected: {msgs}")

    def test_all_6_binary_stls_watertight_and_exact_scale(self) -> None:
        errors, stats = s5_audit.run_sprint5_audit(check_exports=True)
        self.assertEqual(errors, [], f"Sprint 5 audit failed: {errors}")

        stl = stats["stl"]
        self.assertEqual(stl["fileCount"], 6)
        self.assertLessEqual(stl["totalSizeMiB"], 12.0)
        self.assertAlmostEqual(stl["figureheadSlotMm"], 5.15, delta=0.05)
        self.assertAlmostEqual(stl["captainPinDiaMm"], 1.0, delta=0.10)

        cap_h = stl["files"]["FIG-CAPTAIN-JACKDAW_1to50_36mm.stl"]["extentsMm"][2]
        self.assertGreaterEqual(cap_h, 34.5)
        self.assertLessEqual(cap_h, 37.0)

        boat_loa = stl["files"]["BOAT-JOLLY-01_1to50_110mm.stl"]["extentsMm"][0]
        self.assertGreaterEqual(boat_loa, 108.0)
        self.assertLessEqual(boat_loa, 112.0)

        for fname, exp_groups in s5_audit.EXPECTED_STL_UNION_GROUPS.items():
            self.assertEqual(
                stl["files"][fname]["physicalUnionGroups"],
                exp_groups,
                f"{fname} physical-union shell group mismatch",
            )

    def test_pe_brass_bridges_and_base_kit_bom_preservation(self) -> None:
        errors, stats = s5_audit.run_sprint5_audit(check_exports=False)
        self.assertEqual(errors, [])
        self.assertGreaterEqual(stats["pe"]["minBridgeMm"], 0.35)
        self.assertEqual(stats["pe"]["connectedParts"], 83)
        self.assertEqual(stats["pe"]["connectedBars"], stats["pe"]["carrierBars"])
        self.assertEqual(stats["contract"]["baseKitBomCount"], 33)
        self.assertAlmostEqual(stats["contract"]["baseKitCostCny"], 789.80, places=2)
        self.assertEqual(stats["contract"]["sprint5PartCount"], 43)
        self.assertEqual(stats["contract"]["sprint5BomCount"], 7)


if __name__ == "__main__":
    unittest.main()
