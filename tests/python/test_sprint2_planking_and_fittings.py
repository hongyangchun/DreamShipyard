"""
Pure-Python Unit Test Suite for DreamShipyard Sprint 2:
  - Double hull planking tapers (>= 2.2mm, <= stock width), bow drops & aft stealers
  - 4-butt shift continuity: 100% butts on bulkhead/beam centers (<= 0.05mm) & >= 2 stagger
  - GUN-U3 Sprint 0 P2 polish clearance from mainmast 7th & 8th chainplates
  - 3.0mm stern lantern LED conduit & rubbing wales gunport clearance
  - 1.0mm pearwood laser-cut 300x200mm nesting (0 overlaps, >= 3.0mm gap, +0.06/-0.06 kerf)
  - 100% Part-ID <-> BOM coverage & deterministic blueprint/diagram/PDF regeneration
"""
from __future__ import annotations

import os
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BLENDER_DIR = os.path.join(ROOT, "blender")
SCRIPTS_DIR = os.path.join(ROOT, "scripts")
for _p in (BLENDER_DIR, SCRIPTS_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from check_sprint2_planking_and_bom import run_sprint2_audit
from export_sprint2_blueprints import export_sprint2_blueprints
from ship_spec import BLUEPRINTS_SPRINT2_DIR, lerp, load_ship_spec
from sprint2_parts import (
    build_sprint2_pearwood_parts,
    get_sprint2_ordnance_ports,
    nest_sprint2_pearwood_sheets,
    solve_deck_planking,
    solve_hull_planking,
)


class TestSprint2PlankingAndFittings(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec = load_ship_spec()
        cls.hull_plk = solve_hull_planking(cls.spec)
        cls.deck_plk = solve_deck_planking(cls.spec)
        cls.pearwood_parts = build_sprint2_pearwood_parts(cls.spec)
        cls.pearwood_sheets = nest_sprint2_pearwood_sheets(cls.spec)

    def test_double_hull_planking_taper_and_4butt_shift(self) -> None:
        p1 = self.hull_plk["firstPlanking"]
        p2 = self.hull_plk["secondPlanking"]
        self.assertGreaterEqual(p1["computedMinWidthMm"], 2.2)
        self.assertLessEqual(p1["computedMaxWidthMm"], 5.0)
        self.assertGreaterEqual(p2["computedMinWidthMm"], 2.2)
        self.assertLessEqual(p2["computedMaxWidthMm"], 4.0)
        self.assertEqual(len(p1["stations"]), 17)
        self.assertEqual(len(p2["stations"]), 17)

        station_xs = [float(s["xMm"]) for s in self.spec["hullLines"]["stations"]]
        butts = p2["strakeButts"]
        for i, sb in enumerate(butts):
            for bx in sb["buttXMm"]:
                self.assertLessEqual(min(abs(bx - sx) for sx in station_xs), 0.05)
            if i > 0:
                for a in sb["buttStationIndices"]:
                    for b in butts[i - 1]["buttStationIndices"]:
                        self.assertGreaterEqual(abs(a - b), 2)

    def test_gun_u3_clears_mainmast_7th_and_8th_chainplates(self) -> None:
        _, upper = get_sprint2_ordnance_ports(self.spec)
        u3 = next(p for p in upper if p["id"] == "GUN-U3")
        main_sg = next(g for g in self.spec["riggingAndSails"]["shroudGroups"] if g["mastId"] == "SPR-MAST-MAIN")
        n_p = int(main_sg["pairsPerSide"])
        cp7 = lerp(float(main_sg["channelXStartMm"]), float(main_sg["channelXEndMm"]), 6.0 / (n_p - 1))
        cp8 = lerp(float(main_sg["channelXStartMm"]), float(main_sg["channelXEndMm"]), 7.0 / (n_p - 1))
        lid_aft = float(u3["xMm"]) - 8.5
        self.assertGreater(lid_aft - cp7, 10.0)
        self.assertGreater(lid_aft - cp8, 1.5)

    def test_pearwood_inventory_168_parts_on_300x200_sheets(self) -> None:
        self.assertEqual(len(self.pearwood_parts), 168)
        self.assertEqual(sum(len(s.parts) for s in self.pearwood_sheets), 168)
        for sh in self.pearwood_sheets:
            self.assertAlmostEqual(sh.width_mm, 300.0, places=3)
            self.assertAlmostEqual(sh.height_mm, 200.0, places=3)
            self.assertAlmostEqual(sh.thickness_mm, 1.0, places=3)

    def test_full_sprint2_audit_and_deterministic_exports(self) -> None:
        errors, m = run_sprint2_audit(self.spec, sheets=self.pearwood_sheets)
        self.assertEqual(errors, [], f"Sprint 2 audit errors: {errors}")
        self.assertGreaterEqual(m["pearwood"]["minGapMm"], 3.0)
        self.assertLess(m["blueprints"]["max1to1ErrMm"], 0.05)
        self.assertGreaterEqual(m["bom"]["partCount"], 200)

        ok, msgs = export_sprint2_blueprints(check=True)
        self.assertTrue(ok, f"Sprint 2 blueprint export drift: {msgs}")

        for svg_rel in ("diagrams/hull_planking_map.svg", "diagrams/deck_planking_and_cutaway.svg"):
            ET.parse(os.path.join(BLUEPRINTS_SPRINT2_DIR, svg_rel))


if __name__ == "__main__":
    unittest.main()
