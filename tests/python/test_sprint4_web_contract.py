"""Pure-Python unit tests for DreamShipyard Sprint 4 web catalog & GLB contract."""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for rel in ("blender", "scripts"):
    p = os.path.join(ROOT, rel)
    if p not in sys.path:
        sys.path.insert(0, p)

from check_sprint4_web_contract import audit_sprint4_web_contract
from export_web_catalog import build_web_catalog


class TestSprint4WebContract(unittest.TestCase):
    def test_catalog_structure_and_totals(self) -> None:
        cat = build_web_catalog()
        base_parts = [p for p in cat["parts"] if int(p["sprint"]) <= 3]
        pack_a_parts = [p for p in cat["parts"] if p.get("isUpgradePackA")]
        pack_b_parts = [p for p in cat["parts"] if p.get("isUpgradePackB")]
        pack_c_parts = [p for p in cat["parts"] if p.get("isUpgradePackC")]
        base_bom = [b for b in cat["bom"] if int(b["sprint"]) <= 3]
        pack_a_bom = [b for b in cat["bom"] if int(b["sprint"]) == 5]
        pack_b_bom = [b for b in cat["bom"] if int(b["sprint"]) == 6]
        self.assertEqual(len(base_parts), 965)
        self.assertEqual(len(pack_a_parts), 43)
        self.assertEqual(len(pack_b_parts), 11)
        self.assertEqual(len(pack_c_parts), 1)
        self.assertEqual(len(cat["parts"]), 1020)
        self.assertEqual(len(base_bom), 33)
        self.assertEqual(len(pack_a_bom), 7)
        self.assertEqual(len(pack_b_bom), 6)
        self.assertEqual(len(cat["bom"]), 46)
        self.assertEqual(len(cat["stages"]), 8)
        self.assertEqual(len(cat["cameraPresets"]), 7)
        self.assertAlmostEqual(cat["meta"]["summary"]["estimatedTotalCostCny"], 789.8, places=2)
        self.assertEqual(sum(s["partCount"] for s in cat["stages"]), len(cat["parts"]))

        bh08 = next(p for p in cat["parts"] if p["partId"] == "BH-08")
        self.assertEqual(bh08["stage"], 1)
        self.assertEqual(bh08["laserSheet"], "SHEET-5MM-02")
        self.assertEqual(bh08["bomId"], "BOM-S1-PLY5")

        cutaway = next(p for p in cat["parts"] if p["partId"] == "DK-CUTAWAY-MAIN")
        self.assertEqual(cutaway["stage"], 3)
        self.assertEqual(cutaway["category"], "cutaway")

    def test_glb_contract_zero_orphans_and_all_stages(self) -> None:
        errors, stats = audit_sprint4_web_contract()
        self.assertEqual(errors, [], f"Sprint 4 contract errors: {errors}")
        self.assertEqual(stats["stagesCovered"], [0, 1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(stats["sailModes"], ["full", "furled"])
        self.assertTrue(stats["withinTarget18MiB"], f"GLB exceeded 18 MiB: {stats['glbSizeMiB']}")
        self.assertGreaterEqual(stats["meshNodeCount"], 200)


if __name__ == "__main__":
    unittest.main()
