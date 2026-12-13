"""
Pure-Python unit test suite for DreamShipyard Sprint 0 SSOT, Hull Math, and SVG Lines Plan.
"""
from __future__ import annotations

import os
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BLENDER_DIR = os.path.join(ROOT, "blender")
SCRIPTS_DIR = os.path.join(ROOT, "scripts")
for p in (BLENDER_DIR, SCRIPTS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from check_ssot_schema import validate_bom_rules, validate_ship_spec
from export_lines_preview import build_lines_svg
from hull_lines import HullLines
from ship_spec import deck_z_at_mm, load_ship_spec, mast_center_x_mm


class TestSsotAndHullLines(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = load_ship_spec()
        self.hull = HullLines(self.spec)

    def test_ssot_and_bom_schema_pass(self) -> None:
        self.assertEqual(validate_ship_spec(), [])
        self.assertEqual(validate_bom_rules(), [])

    def test_exact_17_monotonic_stations(self) -> None:
        stations = self.spec["hullLines"]["stations"]
        self.assertEqual(len(stations), 17)
        xs = [float(s["xMm"]) for s in stations]
        self.assertTrue(all(xs[i] > xs[i + 1] for i in range(len(xs) - 1)))

    def test_max_beam_matches_ssot(self) -> None:
        beam_eval = self.hull.max_beam_mm()
        beam_ssot = float(self.spec["principalDimensionsMm"]["beamMax"])
        self.assertAlmostEqual(beam_eval, beam_ssot, delta=0.25)

    def test_section_profiles_watertight_and_tumblehome(self) -> None:
        for st in self.spec["hullLines"]["stations"]:
            x = float(st["xMm"])
            prof = self.hull.section_profile(x, num_samples=28)
            self.assertGreaterEqual(len(prof), 28)
            # First point closes cleanly on centerline (Y=0)
            self.assertEqual(prof[0][0], 0.0)
            # All half-breadths non-negative and Z monotonically non-decreasing
            for y, _ in prof:
                self.assertGreaterEqual(y, 0.0)
            for idx in range(len(prof) - 1):
                self.assertLessEqual(prof[idx][1], prof[idx + 1][1] + 1e-6)
            # Gunwale width does not exceed max half-beam (authentic tumblehome)
            max_y = max(y for y, _ in prof)
            self.assertLessEqual(prof[-1][0], max_y + 0.05)

    def test_loft_grid_closure_and_bounds(self) -> None:
        grid = self.hull.loft_grid(num_x=64, num_z=24)
        self.assertEqual(len(grid), 64)
        self.assertEqual(len(grid[0]), 24)
        pr = self.spec["principalDimensionsMm"]
        self.assertAlmostEqual(grid[0][0][0], float(pr["xSternpostAft"]), places=4)
        self.assertAlmostEqual(grid[-1][0][0], float(pr["xStempostFore"]), places=4)
        # Bow cutwater closes sharply near keel half-thickness
        bow_max_y = max(pt[1] for pt in grid[-1])
        self.assertLess(bow_max_y, 5.0)

    def test_gunports_inside_hull_sheer_and_above_waterline(self) -> None:
        ordn = self.spec["decksAndOrdnance"]["ordnance"]
        wl_z = float(self.spec["principalDimensionsMm"]["draft"])
        ph = float(ordn["portSizeMm"]["height"])
        decks = {d["id"]: d for d in self.spec["decksAndOrdnance"]["decks"]}
        dk_low = decks["DK-01_lower_gundeck"]

        for port in ordn["lowerDeckPorts"]:
            px, pz = float(port["xMm"]), float(port["zMm"])
            p = self.hull.params_at_x(px)
            self.assertGreater(pz - 0.5 * ph, wl_z)
            self.assertGreater(pz - 0.5 * ph, deck_z_at_mm(dk_low, px) - 2.0)
            self.assertLess(pz + 0.5 * ph, p.z_sheer_mm - 5.0)

        for port in ordn["upperDeckPorts"]:
            px, pz = float(port["xMm"]), float(port["zMm"])
            p = self.hull.params_at_x(px)
            self.assertGreater(pz - 0.5 * ph, wl_z + 40.0)
            self.assertLess(pz + 0.5 * ph, p.z_sheer_mm - 3.0)

    def test_mast_aft_rake_and_overall_height(self) -> None:
        masts = self.spec["mastsAndSpars"]["masts"]
        self.assertEqual(len(masts), 3)
        for mast in masts:
            x_bot = mast_center_x_mm(mast, float(mast["stepZMm"]))
            x_top = mast_center_x_mm(mast, float(mast["truckZMm"]))
            # Positive aft rake shifts top aft (-X) relative to step
            self.assertLess(x_top, x_bot)
        self.assertAlmostEqual(
            max(float(m["truckZMm"]) for m in masts),
            float(self.spec["principalDimensionsMm"]["heightOverall"]),
            places=2,
        )

    def test_svg_lines_preview_deterministic_and_valid_xml(self) -> None:
        svg1 = build_lines_svg(self.spec)
        svg2 = build_lines_svg(self.spec)
        self.assertEqual(svg1, svg2)
        root = ET.fromstring(svg1)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("OBSIDIAN PEARL", svg1)
        self.assertIn("1040.0 mm", svg1)


if __name__ == "__main__":
    unittest.main()
