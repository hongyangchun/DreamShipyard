"""Pure-Python unit tests for DreamShipyard Sprint 3 masts, rigging topology, dual-mode sails, laser sheet & Master BOM."""
from __future__ import annotations

import csv
import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for sub in ("blender", "scripts"):
    p = os.path.join(ROOT, sub)
    if p not in sys.path:
        sys.path.insert(0, p)

import check_sprint3_rigging_and_bom as s3_audit
import export_sprint3_blueprints as s3_exp
import sprint3_rigging as s3
from hull_lines import HullLines
from ship_spec import BLUEPRINTS_MASTER_DIR, load_ship_spec


class TestSprint3RiggingAndManual(unittest.TestCase):
    """Validate Sprint 3 spar tapers, rigging topology, bore ratios, clearances, SHEET-RIG-01 & Master BOM."""

    def test_spar_taper_tables_and_dowel_stock(self) -> None:
        spec = load_ship_spec()
        spars = s3.solve_spar_taper_tables(spec)
        self.assertEqual(len(spars), 27)
        for sp in spars:
            self.assertGreaterEqual(sp["dowelStockDiaMm"], sp["maxDiaMm"])
            self.assertGreater(sp["lengthMm"], 30.0)
            self.assertGreaterEqual(len(sp["stations"]), 3)

    def test_rigging_topology_zero_dangling_and_68_pins_100pct_used(self) -> None:
        spec = load_ship_spec()
        hull = HullLines(spec)
        sails = s3.solve_all_sails(spec)
        topo = s3.build_rigging_topology(spec, hull, sails)
        self.assertEqual(len(sails), 14)
        self.assertEqual(len(topo["belayingPins"]), 68)
        self.assertEqual(sum(1 for p in topo["belayingPins"] if p["mount"] == "bulwark"), 46)
        self.assertEqual(sum(1 for p in topo["belayingPins"] if p["mount"] == "fife_rail"), 22)
        nodes = topo["nodes"]
        used_pins = set()
        for ln in topo["lines"]:
            self.assertIn(ln["fromNode"], nodes)
            self.assertIn(ln["toNode"], nodes)
            if ln["category"] == "running":
                self.assertTrue(ln["toNode"].startswith("PIN-"))
                used_pins.add(ln["toNode"])
        self.assertEqual(len(used_pins), 68)

    def test_zero_all_rigging_vs_sails_and_chainplate_collisions(self) -> None:
        spec = load_ship_spec()
        hull = HullLines(spec)
        sails = s3.solve_all_sails(spec)
        topo = s3.build_rigging_topology(spec, hull, sails)
        min_full, min_furl, sv = s3.check_stay_vs_sail_clearances(spec, topo, sails)
        self.assertEqual(sv, [], f"Rigging-vs-sail collisions found: {sv}")
        self.assertGreater(min_full, 1.0)
        self.assertGreater(min_furl, 0.5)

        min_cp, cv = s3.check_chainplate_vs_gunport_clearances(spec, hull, topo)
        self.assertEqual(cv, [])
        self.assertGreaterEqual(min_cp, 1.8)

        max_ecc, ev = s3.check_mast_subdeck_and_partner_concentricity(spec, hull)
        self.assertEqual(ev, [])
        self.assertLess(max_ecc, 0.05)

    def test_topmast_deadeyes_seated_flush_atop_fighting_tops(self) -> None:
        spec = load_ship_spec()
        hull = HullLines(spec)
        sails = s3.solve_all_sails(spec)
        topo = s3.build_rigging_topology(spec, hull, sails)
        tm_des = [d for d in topo["deadeyes"] if d["role"] == "topmast_shroud_deadeye"]
        expected_tm = sum(2 * int(g["topmastShroudPairs"]) for g in spec["sprint3RiggingAndSails"]["chainplateLayoutMm"]["groups"])
        self.assertEqual(len(tm_des), expected_tm)
        max_err, errs = s3.check_topmast_deadeye_seating(spec, topo)
        self.assertEqual(errs, [], f"Topmast deadeye seating errors: {errs}")
        self.assertLess(max_err, 0.05)

    def test_all_14_sails_2d_pattern_matches_3d_within_0_05mm(self) -> None:
        spec = load_ship_spec()
        sails = s3.solve_all_sails(spec)
        self.assertEqual(len(sails), 14)
        max_err, errs = s3.check_sail_2d_vs_3d_patterns(sails)
        self.assertEqual(errs, [], f"Sail 2D-vs-3D pattern mismatch: {errs}")
        self.assertLess(max_err, 0.05)

    def test_zero_double_counted_belaying_pins_in_master_bom(self) -> None:
        with open(os.path.join(BLUEPRINTS_MASTER_DIR, "MASTER_BOM.csv"), "r", encoding="utf-8", newline="") as h:
            rows = {r["item_id"]: r for r in csv.DictReader(h)}
        self.assertEqual(int(round(float(rows["BOM-S3-CHAINPLATES"]["net_qty"]))), 46)
        self.assertIn("68 pins", rows["BOM-S2-BRASSFIT"]["spec_mm"])
        with open(os.path.join(BLUEPRINTS_MASTER_DIR, "master_manifest.json"), "r", encoding="utf-8") as h:
            man = json.load(h)
        fife_pins = [p for p in man["parts"] if str(p["partId"]).startswith("PIN-FIFE-")]
        self.assertEqual(len(fife_pins), 22)
        for p in fife_pins:
            self.assertEqual(p["bomItemId"], "BOM-S2-BRASSFIT")

    def test_sheet_rig_01_single_sheet_and_deterministic_exports(self) -> None:
        sheets = s3.nest_sprint3_rigging_sheet()
        self.assertEqual(len(sheets), 1)
        self.assertEqual(sheets[0].sheet_id, "SHEET-RIG-01")
        self.assertEqual(len(sheets[0].parts), 28)

        ok, msgs = s3_exp.export_sprint3_blueprints(check=True)
        self.assertTrue(ok, f"Sprint 3 export drift detected: {msgs}")

    def test_full_sprint3_audit_and_master_bom_passes(self) -> None:
        errors, metrics = s3_audit.run_sprint3_audit()
        self.assertEqual(errors, [], f"Sprint 3 audit failed: {errors}")
        self.assertGreaterEqual(metrics["master"]["totalParts"], 900)
        self.assertGreaterEqual(metrics["master"]["totalCny"], 500.0)
        self.assertLessEqual(metrics["master"]["totalCny"], 900.0)


if __name__ == "__main__":
    unittest.main()
