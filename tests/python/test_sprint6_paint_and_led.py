"""Pure-Python unit tests for DreamShipyard Sprint 6 Painting, Weathering & 4-Zone 5V LED Pack B."""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for _sub in ("blender", "scripts"):
    _p = os.path.join(ROOT, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

import check_sprint6_paint_and_led as s6_audit
import export_sprint6_blueprints as s6_exp
import sprint6_paint_and_led as s6
from ship_spec import load_ship_spec


class TestSprint6PaintingAndLed(unittest.TestCase):
    """Validate Sprint 6 Ohm's Law calculations, flicker waveform bounds, 3 schemes, BOM & SVGs."""

    def test_ohms_law_4_zones_and_total_current_budget(self) -> None:
        summary, errors = s6.evaluate_led_circuit()
        self.assertEqual(errors, [], f"LED Ohm's Law errors: {errors}")
        self.assertEqual(summary["supplyVoltageV"], 5.0)
        self.assertEqual(summary["totalLedCount"], 10)
        self.assertLessEqual(summary["totalSystemCurrentMa"], 180.0)
        self.assertAlmostEqual(summary["totalSystemCurrentMa"], 135.45, delta=0.05)
        self.assertEqual(summary["conduitDiameterMm"], 3.0)
        self.assertLess(summary["conduitFillPct"], 10.0)

        by_id = {z["zoneId"]: z for z in summary["zones"]}
        self.assertAlmostEqual(by_id["LED-ZONE-01"]["branchCurrentMa"], 15.0, places=2)
        self.assertAlmostEqual(by_id["LED-ZONE-01"]["resistorPowerW"], 0.045, places=3)
        self.assertAlmostEqual(by_id["LED-ZONE-02"]["branchCurrentMa"], 10.0, places=2)
        self.assertAlmostEqual(by_id["LED-ZONE-02"]["resistorPowerW"], 0.022, places=3)
        self.assertAlmostEqual(by_id["LED-ZONE-03"]["branchCurrentMa"], 9.09, places=2)
        self.assertAlmostEqual(by_id["LED-ZONE-03"]["resistorPowerW"], 0.0273, places=3)
        self.assertAlmostEqual(by_id["LED-ZONE-04"]["branchCurrentMa"], 13.18, places=2)
        self.assertAlmostEqual(by_id["LED-ZONE-04"]["resistorPowerW"], 0.0382, places=3)

        for z in summary["zones"]:
            self.assertGreaterEqual(z["branchCurrentMa"], 5.0)
            self.assertLessEqual(z["branchCurrentMa"], 20.0)
            self.assertLess(z["resistorPowerW"], 0.08)

    def test_flicker_wave_bounds_and_determinism(self) -> None:
        spec = load_ship_spec()
        fl = spec["sprint6PaintingAndLighting"]["ledLightingSystem"]["modes"]["flicker"]
        for zid in s6.REQUIRED_LED_ZONE_IDS:
            v1 = s6.evaluate_flicker_factor(1.234, zid, fl)
            v2 = s6.evaluate_flicker_factor(1.234, zid, fl)
            self.assertEqual(v1, v2)
            for k in range(100):
                val = s6.evaluate_flicker_factor(k * 0.07, zid, fl)
                self.assertGreaterEqual(val, float(fl["minFactor"]))
                self.assertLessEqual(val, float(fl["maxFactor"]))

    def test_three_paint_schemes_non_dead_black_and_differentiation(self) -> None:
        stats, errors = s6.validate_paint_schemes()
        self.assertEqual(errors, [], f"Paint scheme errors: {errors}")
        self.assertEqual(set(stats["schemes"].keys()), set(s6.REQUIRED_SCHEME_IDS))
        for sid in s6.REQUIRED_SCHEME_IDS:
            self.assertEqual(stats["schemes"][sid]["slotCount"], 15)
        self.assertEqual(stats["schemes"]["obsidian_weathered"]["hullHex"].lower(), "#1e1c1b")
        self.assertLess(
            stats["schemes"]["storm_battleworn"]["hullRoughness"],
            stats["schemes"]["obsidian_weathered"]["hullRoughness"],
        )

    def test_wire_routing_and_deterministic_svg_exports(self) -> None:
        route_stats, route_errs = s6.validate_wire_routing()
        self.assertEqual(route_errs, [], f"Wire routing errors: {route_errs}")
        self.assertEqual(route_stats["routeCount"], 6)
        self.assertGreater(route_stats["totalWireRunMm"], 600.0)

        ok, msgs = s6_exp.export_sprint6_blueprints(check=True)
        self.assertTrue(ok, f"Sprint 6 export drift detected: {msgs}")

    def test_full_sprint6_audit_and_base_pack_a_immutability(self) -> None:
        errors, stats = s6_audit.run_sprint6_audit(check_exports=True)
        # Note: if renders/sprint6/05_web_paint_and_led_controls.png is present, zero errors
        self.assertEqual(errors, [], f"Sprint 6 audit failed: {errors}")
        self.assertEqual(stats["contract"]["baseKit"]["rows"], 33)
        self.assertEqual(stats["contract"]["baseKit"]["parts"], 965)
        self.assertAlmostEqual(stats["contract"]["baseKit"]["costCny"], 789.80, places=2)
        self.assertEqual(stats["contract"]["packA"]["rows"], 7)
        self.assertEqual(stats["contract"]["packA"]["parts"], 43)
        self.assertAlmostEqual(stats["contract"]["packA"]["costCny"], 238.00, places=2)
        self.assertEqual(stats["contract"]["packB"]["rows"], 6)
        self.assertEqual(stats["contract"]["packB"]["parts"], 11)
        self.assertAlmostEqual(stats["contract"]["packB"]["costCny"], 242.00, places=2)


if __name__ == "__main__":
    unittest.main()
