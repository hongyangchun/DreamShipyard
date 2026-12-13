"""
Pure-Python unit test suite for DreamShipyard Sprint 0 SSOT, Hull Math (including C1
continuity & fair garboard), Engineering Clearances, BOM Coverage, and SVG Lines Plan.
"""
from __future__ import annotations

import math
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
from ship_spec import deck_z_at_mm, lerp, load_bom_rules, load_ship_spec, mast_center_x_mm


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

    def test_c1_vertical_tangent_at_z_max_beam_all_stations(self) -> None:
        """Verify true C1 vertical tangent (dy/dz = 0) at z_max_beam_mm across all 17 stations."""
        dz = 0.05
        for st in self.spec["hullLines"]["stations"]:
            x = float(st["xMm"])
            p = self.hull.params_at_x(x)
            z_max = max(p.z_rabbet_mm + 4.0, min(p.z_max_beam_mm, p.z_sheer_mm - 6.0))
            y_at = self.hull.half_breadth_from_params(p, z_max)
            y_below = self.hull.half_breadth_from_params(p, z_max - dz)
            y_above = self.hull.half_breadth_from_params(p, z_max + dz)
            slope_below = (y_at - y_below) / dz
            slope_above = (y_above - y_at) / dz
            self.assertLess(abs(slope_below), 0.015, f"{st['id']} slope_below={slope_below}")
            self.assertLess(abs(slope_above), 0.015, f"{st['id']} slope_above={slope_above}")
            self.assertLess(abs(slope_below - slope_above), 0.015, f"{st['id']} C1 jump at z_max_beam")

    def test_section_profiles_watertight_fair_garboard_and_tumblehome(self) -> None:
        for st in self.spec["hullLines"]["stations"]:
            x = float(st["xMm"])
            prof = self.hull.section_profile(x, num_samples=28)
            self.assertGreaterEqual(len(prof), 28)
            # First point closes cleanly on centerline (Y=0) and rises smoothly (no flat rabbet shelf)
            self.assertEqual(prof[0][0], 0.0)
            self.assertLess(prof[0][1], prof[1][1], f"{st['id']} should have no horizontal rabbet shelf")
            for y, _ in prof:
                self.assertGreaterEqual(y, 0.0)
            for idx in range(len(prof) - 1):
                self.assertLessEqual(prof[idx][1], prof[idx + 1][1] + 1e-6)
            max_y = max(y for y, _ in prof)
            self.assertLessEqual(prof[-1][0], max_y + 0.05)

    def test_aft_transom_unified_and_centralized_keel_profiles(self) -> None:
        stn = self.spec["sternCastle"]
        p_aft = self.hull.params_at_x(self.hull.x_stern_aft)
        self.assertAlmostEqual(p_aft.half_beam_mm, float(stn["transomBottomHalfWidthMm"]), places=4)
        self.assertAlmostEqual(p_aft.gunwale_half_beam_mm, float(stn["transomTopHalfWidthMm"]), places=4)
        backbone = self.hull.keel_backbone_profile_xz()
        self.assertGreaterEqual(len(backbone), 14)
        self.assertAlmostEqual(min(x for x, _ in backbone), self.hull.x_stern_aft, places=4)
        self.assertAlmostEqual(max(x for x, _ in backbone), self.hull.x_stem_fore, places=4)
        self.assertEqual(len(self.hull.rudder_profile_xz()), 4)

    def test_loft_grid_closure_and_bounds(self) -> None:
        grid = self.hull.loft_grid(num_x=64, num_z=24)
        self.assertEqual(len(grid), 64)
        self.assertEqual(len(grid[0]), 24)
        pr = self.spec["principalDimensionsMm"]
        self.assertAlmostEqual(grid[0][0][0], float(pr["xSternpostAft"]), places=4)
        self.assertAlmostEqual(grid[-1][0][0], float(pr["xStempostFore"]), places=4)
        bow_max_y = max(pt[1] for pt in grid[-1])
        self.assertLess(bow_max_y, 5.0)

    def test_gunports_inside_hull_sheer_and_clear_of_shroud_channels(self) -> None:
        ordn = self.spec["decksAndOrdnance"]["ordnance"]
        wl_z = float(self.spec["principalDimensionsMm"]["draft"])
        pw = float(ordn["portSizeMm"]["width"])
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

        for sg in self.spec["riggingAndSails"]["shroudGroups"]:
            cx0 = float(sg["channelXStartMm"]) - 4.0
            cx1 = float(sg["channelXEndMm"]) + 4.0
            z_below = float(sg.get("channelZBelowSheerMm", 4.0))
            ch_h = float(sg.get("channelThicknessMm", 3.8))
            for port in ordn["lowerDeckPorts"] + ordn["upperDeckPorts"]:
                px, pz = float(port["xMm"]), float(port["zMm"])
                if px + 0.5 * pw < cx0 or px - 0.5 * pw > cx1:
                    continue
                z_ch_bot = self.hull.params_at_x(px).z_sheer_mm - z_below - 0.5 * ch_h
                lid_top = pz + 0.5 * ph + 2.8 + 1.1 + 0.5 * (ph * 0.90) * math.sin(math.radians(15.0))
                self.assertGreaterEqual(z_ch_bot - lid_top, 2.0)

    def test_spanker_boom_clears_center_stern_lantern(self) -> None:
        mizzen = next(m for m in self.spec["mastsAndSpars"]["masts"] if m.get("spanker"))
        center_lan = next(l for l in self.spec["sternCastle"]["lanterns"] if abs(float(l["yMm"])) < 1e-3)
        sp = mizzen["spanker"]
        bx0 = mast_center_x_mm(mizzen, float(sp["boomJawsZMm"])) - 5.0
        bx1 = float(sp["boomTipXMm"])
        t_b = (float(center_lan["xMm"]) - bx0) / (bx1 - bx0)
        z_boom_bot = lerp(float(sp["boomJawsZMm"]), float(sp["boomTipZMm"]), t_b) - 0.5 * float(sp["boomDiaMm"])
        z_lan_top = float(center_lan["zBaseMm"]) + float(center_lan["heightMm"])
        self.assertGreaterEqual(z_boom_bot - z_lan_top, 8.0)

    def test_masts_clear_deck_break_bulkheads_and_bom_covers_cordage(self) -> None:
        decks = {d["id"]: d for d in self.spec["decksAndOrdnance"]["decks"]}
        break_xs = (
            float(decks["DK-03_forecastle"]["xStartMm"]),
            float(decks["DK-04_quarterdeck"]["xEndMm"]),
            float(decks["DK-05_poop_deck"]["xEndMm"]),
        )
        for mast in self.spec["mastsAndSpars"]["masts"]:
            sec0 = mast["sections"][0]
            for bx in break_xs:
                for z_t in (160.0, 190.0, 225.0, 235.0):
                    mx = mast_center_x_mm(mast, z_t)
                    r_m = 0.5 * float(sec0["baseDiaMm"])
                    self.assertGreaterEqual(abs(mx - bx) - (r_m + 2.5), 8.0)

        bom_dias = {round(float(d), 3) for d in load_bom_rules()["riggingLineDiametersMm"]}
        for sg in self.spec["riggingAndSails"]["shroudGroups"]:
            self.assertIn(round(float(sg["lineDiaMm"]), 3), bom_dias)
        for stay in self.spec["riggingAndSails"]["stays"]:
            self.assertIn(round(float(stay["lineDiaMm"]), 3), bom_dias)

    def test_mast_aft_rake_and_overall_height(self) -> None:
        masts = self.spec["mastsAndSpars"]["masts"]
        self.assertEqual(len(masts), 3)
        for mast in masts:
            x_bot = mast_center_x_mm(mast, float(mast["stepZMm"]))
            x_top = mast_center_x_mm(mast, float(mast["truckZMm"]))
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
