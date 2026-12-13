"""
Pure-Python unit test suite for DreamShipyard Sprint 1:
  - POB interlocking skeleton & building jig parametric geometry
  - Uniform 2.10 mm double-planking deduction & bevel fairing guides
  - Minimum wall thickness >= 4.0 mm & exact half-lap slot mating
  - Polygon-aware 600x400 mm nesting with zero overlap & >= 4.0 mm spacing
  - Kerf compensation math (+0.06 mm outer / -0.06 mm inner)
  - Deterministic DXF, SVG, manifest, BOM CSV, README & 1:1 tiled A4 PDF checks
"""
from __future__ import annotations

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BLENDER_DIR = os.path.join(ROOT, "blender")
SCRIPTS_DIR = os.path.join(ROOT, "scripts")
for p in (BLENDER_DIR, SCRIPTS_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from blueprint_nesting import nest_all_sprint1_sheets
from check_sprint1_manufacturability import run_manufacturability_audit
from export_laser_cut import export_laser_cut
from export_tiled_pdf import export_tiled_pdfs
from ship_spec import BLUEPRINTS_SPRINT1_DIR, load_ship_spec
from skeleton_parts import bbox_of_points, build_all_sprint1_parts, offset_polygon, rect_loop


class TestSprint1SkeletonAndBlueprints(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.spec = load_ship_spec()
        cls.parts = build_all_sprint1_parts(cls.spec)
        cls.by_id = {p.part_id: p for p in cls.parts}
        cls.sheets = nest_all_sprint1_sheets(cls.spec, cls.parts)

    def test_expected_part_inventory_and_usable_sheet_bounds(self) -> None:
        required_ids = {
            "K-01A", "K-01B", "K-01D-L", "K-01D-R",
            "K-02A", "K-02B", "K-02C",
            "DK-SUB-FC", "DK-SUB-MAIN", "DK-SUB-QD", "DK-SUB-POOP",
            "JIG-BASE-A", "JIG-BASE-B",
            "JIG-SPINE-LA", "JIG-SPINE-LB", "JIG-SPINE-RA", "JIG-SPINE-RB",
            "STR-UP-PA", "STR-UP-PB", "STR-UP-SA", "STR-UP-SB",
            "STR-LO-PA", "STR-LO-PB", "STR-LO-SA", "STR-LO-SB",
        }
        required_ids.update(f"BH-{i:02d}" for i in range(1, 18))
        required_ids.update(f"JIG-GATE-{i:02d}" for i in range(1, 7))
        self.assertEqual(set(self.by_id.keys()), required_ids)

        for pt in self.parts:
            x0, y0, x1, y1 = bbox_of_points(pt.outer_loop)
            w, h = x1 - x0, y1 - y0
            fits = (w <= 584.0 and h <= 384.0) or (h <= 584.0 and w <= 384.0)
            self.assertTrue(fits, f"{pt.part_id} ({w:.1f}x{h:.1f}mm) exceeds 584x384mm usable sheet")

    def test_kerf_offset_compensation_math(self) -> None:
        box = rect_loop(0.0, 0.0, 100.0, 20.0)
        outer_k = offset_polygon(box, +0.06)
        inner_k = offset_polygon(box, -0.06)
        ox0, oy0, ox1, oy1 = bbox_of_points(outer_k)
        ix0, iy0, ix1, iy1 = bbox_of_points(inner_k)
        self.assertAlmostEqual(ox1 - ox0, 100.12, places=4)
        self.assertAlmostEqual(oy1 - oy0, 20.12, places=4)
        self.assertAlmostEqual(ix1 - ix0, 99.88, places=4)
        self.assertAlmostEqual(iy1 - iy0, 19.88, places=4)

    def test_bow_and_stern_bulkheads_have_fairing_bevel_guides(self) -> None:
        for sid in ("BH-01", "BH-02", "BH-03", "BH-04", "BH-12", "BH-13", "BH-14", "BH-15", "BH-16", "BH-17"):
            bh = self.by_id[sid]
            self.assertTrue(bh.metadata["hasBevelGuide"], f"{sid} missing engraved bevel guide lines")
            self.assertGreater(bh.metadata["maxBevelDeg"], 10.0, f"{sid} expected >10 deg bevel angle")
        # Midships BH-08 should be nearly perpendicular (minimal bevel)
        self.assertLess(self.by_id["BH-08"].metadata["maxBevelDeg"], 2.0)

    def test_full_manufacturability_audit_passes(self) -> None:
        errors, metrics = run_manufacturability_audit(self.spec)
        self.assertEqual(errors, [], f"Manufacturability audit errors: {errors}")
        self.assertGreaterEqual(metrics["wallAudit"]["minWallMm"], 4.0)
        self.assertGreaterEqual(metrics["nestingAudit"]["minPartGapMm"], 4.0)
        self.assertLess(metrics["blueprintAudit"]["maxBlueprintErrorMm"], 0.05)
        self.assertEqual(metrics["plankingAudit"]["pokeThroughs"], 0)
        self.assertLessEqual(metrics["plankingAudit"]["maxPlankingErrMm"], 0.15)

    def test_deterministic_laser_cut_and_tiled_pdf_exports(self) -> None:
        ok_laser, msgs_laser = export_laser_cut(check=True)
        self.assertTrue(ok_laser, f"Laser export drift: {msgs_laser}")
        ok_pdf, msgs_pdf = export_tiled_pdfs(check=True)
        self.assertTrue(ok_pdf, f"Tiled PDF export drift: {msgs_pdf}")

        manifest_path = os.path.join(BLUEPRINTS_SPRINT1_DIR, "parts_manifest.json")
        with open(manifest_path, "r", encoding="utf-8") as handle:
            manifest = json.load(handle)
        self.assertEqual(manifest["totalParts"], len(self.parts))
        self.assertEqual(manifest["totalSheets"], len(self.sheets))


if __name__ == "__main__":
    unittest.main()
