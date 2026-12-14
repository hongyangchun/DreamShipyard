"""
Pure-Python 1:1 Laser-Cut DXF (R12) & SVG Exporter + Manifest/BOM/Guide Generator.

Exports deterministic, kerf-compensated (`+0.06mm` outer / `-0.06mm` inner) 600x400mm
Taobao laser-cutting sheets into `blueprints/sprint1/laser/`, along with:
  - `blueprints/sprint1/parts_manifest.json`
  - `blueprints/sprint1/sprint1_bom.csv`
  - `blueprints/sprint1/README.md` (Chinese + English fabrication guide)

Supports `--check` mode for CI deterministic drift detection.
This module MUST NOT import `bpy` or `bmesh`.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import xml.etree.ElementTree as ET
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from blueprint_nesting import NestedSheet, apply_kerf_to_placed_part, nest_all_sprint1_sheets
from ship_spec import BLUEPRINTS_SPRINT1_DIR, load_bom_rules, load_ship_spec
from skeleton_parts import Point2D, bbox_of_points, polygon_signed_area


def _dxf_polyline(lines: list[str], layer: str, pts: list[Point2D], closed: bool) -> None:
    """Append an R12-compatible POLYLINE + VERTEX + SEQEND entity in millimeters."""
    if len(pts) < 2:
        return
    lines.extend(["0", "POLYLINE", "8", layer, "66", "1", "70", "1" if closed else "0"])
    for x, y in pts:
        lines.extend(["0", "VERTEX", "8", layer, "10", f"{x:.4f}", "20", f"{y:.4f}", "30", "0.0000"])
    lines.extend(["0", "SEQEND", "8", layer])


def _dxf_line(lines: list[str], layer: str, p0: Point2D, p1: Point2D) -> None:
    lines.extend(
        [
            "0", "LINE", "8", layer,
            "10", f"{p0[0]:.4f}", "20", f"{p0[1]:.4f}", "30", "0.0000",
            "11", f"{p1[0]:.4f}", "21", f"{p1[1]:.4f}", "31", "0.0000",
        ]
    )


def _dxf_text(lines: list[str], layer: str, text: str, x: float, y: float, height: float, angle: float = 0.0) -> None:
    safe_txt = text.replace("\n", " ").strip()
    lines.extend(
        [
            "0", "TEXT", "8", layer,
            "10", f"{x:.4f}", "20", f"{y:.4f}", "30", "0.0000",
            "40", f"{height:.3f}",
            "1", safe_txt,
            "50", f"{angle:.2f}",
            "72", "1", "73", "2",
            "11", f"{x:.4f}", "21", f"{y:.4f}", "31", "0.0000",
        ]
    )


def build_sheet_dxf(sheet: NestedSheet, kerf_mm: float) -> str:
    """Serialize one nested 600x400mm sheet to universal ASCII DXF R12 (mm)."""
    lines: list[str] = [
        "0", "SECTION", "2", "HEADER",
        "9", "$ACADVER", "1", "AC1009",
        "9", "$MEASUREMENT", "70", "1",
        "9", "$INSUNITS", "70", "4",
        "9", "$EXTMIN", "10", "0.0000", "20", "0.0000", "30", "0.0000",
        "9", "$EXTMAX", "10", f"{sheet.width_mm:.4f}", "20", f"{sheet.height_mm:.4f}", "30", "0.0000",
        "0", "ENDSEC",
        "0", "SECTION", "2", "TABLES",
        "0", "TABLE", "2", "LAYER", "70", "4",
    ]
    for lyr_name, aci in (("CUT_OUTER", "1"), ("CUT_INNER", "1"), ("ENGRAVE_LINE", "5"), ("ENGRAVE_TEXT", "5")):
        lines.extend(["0", "LAYER", "2", lyr_name, "70", "0", "62", aci, "6", "CONTINUOUS"])
    lines.extend(["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"])

    # Sheet outer frame & calibration box (ENGRAVE_LINE)
    _dxf_polyline(lines, "ENGRAVE_LINE", [(0.0, 0.0), (sheet.width_mm, 0.0), (sheet.width_mm, sheet.height_mm), (0.0, sheet.height_mm)], closed=True)
    cx0, cy0, cx1, cy1 = sheet.calibration_box_mm
    _dxf_polyline(lines, "ENGRAVE_LINE", [(cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)], closed=True)
    # 10mm ruler ticks inside calibration box
    for k in range(1, 10):
        tx = cx0 + k * 10.0
        th = 6.0 if k == 5 else 3.5
        _dxf_line(lines, "ENGRAVE_LINE", (tx, cy0), (tx, cy0 + th))
    _dxf_text(lines, "ENGRAVE_TEXT", "CAL 100.0 x 20.0 mm", 0.5 * (cx0 + cx1), cy0 + 12.5, 4.0)

    header = (
        f"DREAMSHIPYARD OBSIDIAN PEARL 1:50 | {sheet.sheet_id} | {sheet.thickness_mm:.1f}mm {sheet.material} | "
        f"KERF {kerf_mm:.2f}mm | RED=CUT BLUE=ENGRAVE"
    )
    _dxf_text(lines, "ENGRAVE_TEXT", header, 240.0, sheet.height_mm - 16.0, 4.5)

    for pp in sheet.parts:
        outer_k, inners_k = apply_kerf_to_placed_part(pp, kerf_mm)
        _dxf_polyline(lines, "CUT_OUTER", outer_k, closed=True)
        for hole in inners_k:
            _dxf_polyline(lines, "CUT_INNER", hole, closed=True)
        for eline in pp.engrave_sheets:
            _dxf_polyline(lines, "ENGRAVE_LINE", eline, closed=False)
        for lbl in pp.label_sheets:
            _dxf_text(lines, "ENGRAVE_TEXT", lbl.text, lbl.x_mm, lbl.y_mm, lbl.height_mm, lbl.angle_deg)

    lines.extend(["0", "ENDSEC", "0", "EOF"])
    return "\n".join(lines) + "\n"


def _svg_pts(pts: list[Point2D], sheet_h: float) -> str:
    return " ".join(f"{x:.4f},{sheet_h - y:.4f}" for x, y in pts)


def _xml_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def build_sheet_svg(sheet: NestedSheet, kerf_mm: float) -> str:
    """Serialize one nested 600x400mm sheet to true 1:1 millimeter SVG."""
    sw, sh = sheet.width_mm, sheet.height_mm
    cut_outer_els: list[str] = []
    cut_inner_els: list[str] = []
    engrave_line_els: list[str] = []
    engrave_text_els: list[str] = []

    # Sheet boundary & 100x20mm calibration box
    engrave_line_els.append(f'  <rect x="0.0000" y="0.0000" width="{sw:.4f}" height="{sh:.4f}" stroke-dasharray="4,2"/>')
    cx0, cy0, cx1, cy1 = sheet.calibration_box_mm
    cw, ch = cx1 - cx0, cy1 - cy0
    engrave_line_els.append(f'  <rect id="CALIBRATION_BOX" x="{cx0:.4f}" y="{sh - cy1:.4f}" width="{cw:.4f}" height="{ch:.4f}"/>')
    for k in range(1, 10):
        tx = cx0 + k * 10.0
        th = 6.0 if k == 5 else 3.5
        engrave_line_els.append(f'  <line x1="{tx:.4f}" y1="{sh - cy0:.4f}" x2="{tx:.4f}" y2="{sh - (cy0 + th):.4f}"/>')
    engrave_text_els.append(
        f'  <text x="{0.5 * (cx0 + cx1):.4f}" y="{sh - (cy0 + 11.0):.4f}" font-size="4.2" text-anchor="middle">CAL 100.0 x 20.0 mm</text>'
    )

    header = (
        f"DREAMSHIPYARD OBSIDIAN PEARL 1:50 | {sheet.sheet_id} | {sheet.thickness_mm:.1f}mm {sheet.material} | "
        f"KERF {kerf_mm:.2f}mm | RED=CUT BLUE=ENGRAVE"
    )
    engrave_text_els.append(
        f'  <text x="10.0000" y="{sh - (sh - 18.0):.4f}" font-size="4.8" font-weight="bold">{_xml_escape(header)}</text>'
    )

    for pp in sheet.parts:
        outer_k, inners_k = apply_kerf_to_placed_part(pp, kerf_mm)
        cut_outer_els.append(f'  <polygon data-part-id="{pp.part.part_id}" points="{_svg_pts(outer_k, sh)}"/>')
        for idx, hole in enumerate(inners_k):
            cut_inner_els.append(f'  <polygon data-part-id="{pp.part.part_id}" data-hole="{idx}" points="{_svg_pts(hole, sh)}"/>')
        for eline in pp.engrave_sheets:
            if len(eline) >= 2:
                engrave_line_els.append(f'  <polyline data-part-id="{pp.part.part_id}" points="{_svg_pts(eline, sh)}"/>')
        for lbl in pp.label_sheets:
            sx, sy = lbl.x_mm, sh - lbl.y_mm
            rot_svg = -lbl.angle_deg
            tf = f' transform="rotate({rot_svg:.2f} {sx:.4f} {sy:.4f})"' if abs(rot_svg) > 0.01 else ""
            engrave_text_els.append(
                f'  <text x="{sx:.4f}" y="{sy:.4f}" font-size="{lbl.height_mm:.2f}" text-anchor="middle" '
                f'dominant-baseline="central"{tf}>{_xml_escape(lbl.text)}</text>'
            )

    svg_lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{sw:.3f}mm" height="{sh:.3f}mm" viewBox="0 0 {sw:.3f} {sh:.3f}">',
        "<defs><style>text { font-family: Helvetica, Arial, sans-serif; }</style></defs>",
        f'<rect width="{sw:.3f}" height="{sh:.3f}" fill="#FFFFFF"/>',
        '<g id="ENGRAVE_LINE" fill="none" stroke="#0000FF" stroke-width="0.20" stroke-linecap="round" stroke-linejoin="round">',
        *engrave_line_els,
        "</g>",
        '<g id="ENGRAVE_TEXT" fill="#0000FF" stroke="none">',
        *engrave_text_els,
        "</g>",
        '<g id="CUT_INNER" fill="none" stroke="#FF0000" stroke-width="0.22" stroke-linejoin="round">',
        *cut_inner_els,
        "</g>",
        '<g id="CUT_OUTER" fill="none" stroke="#FF0000" stroke-width="0.25" stroke-linejoin="round">',
        *cut_outer_els,
        "</g>",
        "</svg>",
    ]
    svg_text = "\n".join(svg_lines) + "\n"
    ET.fromstring(svg_text)
    return svg_text


def build_parts_manifest(spec: dict[str, Any], sheets: list[NestedSheet]) -> dict[str, Any]:
    """Build deterministic JSON manifest indexing every sheet and Sprint 1 part."""
    fab = spec["sprint1Fabrication"]
    tol = fab["tolerancesMm"]
    sheet_entries = []
    part_entries = []
    for sh in sheets:
        sheet_entries.append(
            {
                "sheetId": sh.sheet_id,
                "thicknessMm": sh.thickness_mm,
                "material": sh.material,
                "widthMm": sh.width_mm,
                "heightMm": sh.height_mm,
                "marginMm": sh.margin_mm,
                "partSpacingMm": sh.part_spacing_mm,
                "partCount": len(sh.parts),
                "utilizationPct": sh.utilization_pct,
                "calibrationBoxMm": list(sh.calibration_box_mm),
                "dxfFile": f"laser/{sh.sheet_id}.dxf",
                "svgFile": f"laser/{sh.sheet_id}.svg",
                "partIds": [pp.part.part_id for pp in sh.parts],
            }
        )
        for pp in sh.parts:
            x0, y0, x1, y1 = bbox_of_points(pp.part.outer_loop)
            part_entries.append(
                {
                    "partId": pp.part.part_id,
                    "category": pp.part.category,
                    "sheetId": sh.sheet_id,
                    "thicknessMm": pp.part.thickness_mm,
                    "material": pp.part.material,
                    "widthMm": round(x1 - x0, 3),
                    "heightMm": round(y1 - y0, 3),
                    "areaMm2": round(abs(polygon_signed_area(pp.part.outer_loop)), 2),
                    "innerCutoutCount": len(pp.part.inner_loops),
                    "rotationDeg": pp.rotation_deg,
                    "sheetBboxMm": [round(v, 3) for v in pp.bbox_mm],
                    "assemblyPlane": pp.part.assembly_plane,
                    "assemblyOffsetMm": pp.part.assembly_offset_mm,
                }
            )
    return {
        "schemaVersion": spec["schemaVersion"],
        "project": spec["meta"]["project"],
        "codename": spec["meta"]["codename"],
        "scale": spec["meta"]["scale"],
        "units": "mm",
        "kerfMm": float(tol["laserKerfMm"]),
        "slotFitClearanceMm": float(tol["slotFitClearanceMm"]),
        "plankingDeductionMm": float(tol["plankingDeductionMm"]),
        "deckTotalDeductionMm": float(tol["deckTotalDeductionMm"]),
        "totalSheets": len(sheets),
        "totalParts": len(part_entries),
        "sheets": sheet_entries,
        "parts": part_entries,
    }


def build_sprint1_bom_csv(spec: dict[str, Any], sheets: list[NestedSheet]) -> str:
    """Build deterministic Sprint 1 fabrication BOM CSV."""
    bom_rules = load_bom_rules()
    waste = float(bom_rules["wasteFactors"]["plywoodLaserCut"])
    s5 = [s for s in sheets if abs(s.thickness_mm - 5.0) < 0.05]
    s3 = [s for s in sheets if abs(s.thickness_mm - 3.0) < 0.05]

    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["item_id", "category", "material", "spec_mm", "net_qty", "recommended_qty_with_spare", "unit", "notes"])
    writer.writerow(
        [
            "BOM-S1-PLY5",
            "structural_skeleton",
            "Baltic Birch Aircraft Plywood (5-ply)",
            "600 x 400 x 5.0",
            len(s5),
            len(s5) + 1,
            "sheets",
            f"Sheets {', '.join(s.sheet_id for s in s5)}; {sum(len(s.parts) for s in s5)} parts (waste factor {waste:.2f})",
        ]
    )
    writer.writerow(
        [
            "BOM-S1-PLY3",
            "jig_and_subdecks",
            "Basswood / Birch Plywood (3-ply)",
            "600 x 400 x 3.0",
            len(s3),
            len(s3) + 1,
            "sheets",
            f"Sheets {', '.join(s.sheet_id for s in s3)}; {sum(len(s.parts) for s in s3)} parts (waste factor {waste:.2f})",
        ]
    )
    writer.writerow(["BOM-S1-PIN3", "scarf_hardware", "Brass or Hardwood Dowel Pin", "dia 3.0 x 16.0", 4, 8, "pcs", "Aligns K-01A + K-01B + K-01D-L/R keel scarf joint"])
    writer.writerow(["BOM-S1-GLUE", "adhesive", "Aliphatic PVA Wood Glue (Titebond II/III)", "237 ml bottle", 1, 1, "bottle", "For birch & basswood POB skeleton and jig assembly"])
    return buf.getvalue()


def build_sprint1_readme(spec: dict[str, Any], sheets: list[NestedSheet]) -> str:
    """Build bilingual Chinese + English Taobao laser-cutting & A4 home-printing guide."""
    tol = spec["sprint1Fabrication"]["tolerancesMm"]
    s5 = [s for s in sheets if abs(s.thickness_mm - 5.0) < 0.05]
    s3 = [s for s in sheets if abs(s.thickness_mm - 3.0) < 0.05]
    total_parts = sum(len(s.parts) for s in sheets)

    rows = "\n".join(
        f"| `{s.sheet_id}` | `{s.thickness_mm:.1f} mm` | `{s.material}` | {len(s.parts)} | {s.utilization_pct:.1f}% | `laser/{s.sheet_id}.dxf` / `.svg` |"
        for s in sheets
    )
    return f"""# DreamShipyard Sprint 1 — 1:1 Manufacturable Blueprints (POB Skeleton & Building Jig)
# 黑曜珍珠号 (1:50) Sprint 1 — 激光切割图 (DXF/SVG) 与家用 A4 1:1 拼接打印指南

## 1. Overview / 总览
- **Ship / 船型**: *Obsidian Pearl* (`1:50` scale, `LOA = 1040 mm`, `Hull = 760 mm`, `Beam = 215 mm`, `Height = 840 mm`)
- **Total Parts / 零件总数**: `{total_parts}` parts (`{sum(len(s.parts) for s in s5)}` × `5.0 mm` Baltic birch + `{sum(len(s.parts) for s in s3)}` × `3.0 mm` basswood)
- **Total Sheets / 标准板材数**: `{len(sheets)}` sheets of `600 × 400 mm` (`{len(s5)}` × `5.0 mm` + `{len(s3)}` × `3.0 mm`)
- **Planking Allowance / 双层蒙皮内缩**: `2.10 mm` (`1.5 mm` first basswood + `0.6 mm` second charred-oak/walnut)
- **Deck Deduction / 甲板厚度扣除**: `3.50 mm` (`3.0 mm` false sub-deck + `0.5 mm` deck planking)
- **Slot Fit Clearance / 榫槽间隙**: `+0.10 mm` (`5.10 mm` for `5.0 mm` birch; `3.10 mm` for `3.0 mm` basswood)

## 2. Sheet Schedule / 600×400mm 激光切割板材清单

| Sheet ID | Thickness | Material | Parts | Utilization | Files |
| :--- | :---: | :--- | :---: | :---: | :--- |
{rows}

## 3. Track A: Taobao Laser Cutting Instructions / 淘宝激光切割下单说明
1. **Format / 文件格式**: Send `laser/SHEET-*.dxf` (DXF R12, units = **mm**, 1:1) — backup `laser/SHEET-*.svg` is also exact `600.000mm × 400.000mm`.
2. **Color & Layer Rules / 颜色与图层规则 (务必告知客服)**:
   - **Red (`#FF0000` / AutoCAD ACI 1) — `CUT_OUTER`, `CUT_INNER`**: **切穿 (Cut Through)** — cut `CUT_INNER` first, then `CUT_OUTER`.
   - **Blue (`#0000FF` / AutoCAD ACI 5) — `ENGRAVE_LINE`, `ENGRAVE_TEXT`**: **浅雕划线 (Light Score / Vector Engrave, do NOT cut through)** — bulkhead numbers, `WL`, `CL`, fairing bevel guide lines, and calibration box.
3. **Kerf Compensation / 切缝补偿**:
   - Laser DXF/SVG files already include `kerf = {tol["laserKerfMm"]:.2f} mm` compensation (`+0.06 mm` outward on outer contours, `-0.06 mm` inward on internal slots/cutouts). **Ask the shop NOT to add extra kerf offset / 请勿重复开启切缝补偿。**
4. **Material Spec / 推荐板材**:
   - `SHEET-5MM-01..{len(s5):02d}`: **5.0 mm 航空椴木/桦木多层板 (5.0 mm Baltic Birch Aircraft Plywood, 600×400mm)** — actual thickness `4.9–5.0 mm`.
   - `SHEET-3MM-01..{len(s3):02d}`: **3.0 mm 椴木三合板 (3.0 mm Basswood Plywood, 600×400mm)** — actual thickness `2.9–3.0 mm`.
5. **QC Verification / 收货验收**:
   - Measure the top-right engraved **`CAL 100.0 x 20.0 mm`** calibration box with digital calipers (`100.0 ± 0.2 mm`) and test-fit `K-01A` + `K-01B` + `BH-08` dry before gluing.

## 4. Track B: Home Printer 1:1 Tiled A4 PDF / 家用打印机 A4 1:1 拼接图纸
- `pdf/sprint1_skeleton_5mm_A4_1to1.pdf` (`5.0 mm` birch skeleton parts, `kerf = 0.0 mm` hand-cut nominal)
- `pdf/sprint1_jig_subdecks_3mm_A4_1to1.pdf` (`3.0 mm` basswood jig & sub-decks, `kerf = 0.0 mm` hand-cut nominal)
- **Print Settings / 打印设置**: **Actual Size / 实际大小 (100% Scale)**, **Auto-Rotate OFF**, **Fit to Page OFF**.
- **Calibration / 尺寸校准**: Before cutting, measure BOTH the horizontal and vertical **`100.0 mm`** scale bars on page 1 with a metal ruler (error must be `< 0.3 mm`). Align adjacent pages using the corner **`(+)`** overlap registration crosshairs (`15.0 mm` overlap).

## 5. Assembly Order / 推荐组装顺序
1. Dry-fit and glue the **3mm Building Jig** (`JIG-BASE-A/B` -> `JIG-SPINE-LA/LB/RA/RB` -> `JIG-GATE-01..06`).
2. Assemble the **5mm False Keel** (`K-01A` + `K-01B`) on a flat glass/granite surface using the interlocking scarf key, pin with four `3mm` dowels, and glue doublers `K-01D-L/R`.
3. Glue external keel/stem/sternpost (`K-02A`, `K-02B`, `K-02C`) onto the false keel registration tabs, then lock the backbone plumb at `Z = 0` inside the building jig.
4. Slide bulkheads `BH-01..BH-17` into their numbered half-lap slots (check squareness against `JIG-GATE-01..06`), thread lower bilge stringers `STR-LO-*`, and drop upper deck girders `STR-UP-*` into the top half-lap slots.
5. Glue the 3mm false sub-decks (`DK-SUB-FC`, `DK-SUB-MAIN`, `DK-SUB-QD`, `DK-SUB-POOP`) flush onto the cambered bulkhead shoulders, then sand bow/stern bulkheads to the engraved **BEV** fairing bevel lines before Sprint 2 planking!
"""


def build_all_laser_outputs(spec: dict[str, Any] | None = None) -> dict[str, str]:
    """Generate in-memory map of relative path (under `blueprints/sprint1/`) -> exact UTF-8 text."""
    data = spec if spec is not None else load_ship_spec()
    kerf = float(data["sprint1Fabrication"]["tolerancesMm"]["laserKerfMm"])
    sheets = nest_all_sprint1_sheets(data)

    outputs: dict[str, str] = {}
    for sh in sheets:
        outputs[f"laser/{sh.sheet_id}.dxf"] = build_sheet_dxf(sh, kerf)
        outputs[f"laser/{sh.sheet_id}.svg"] = build_sheet_svg(sh, kerf)
    manifest = build_parts_manifest(data, sheets)
    outputs["parts_manifest.json"] = json.dumps(manifest, indent=2) + "\n"
    outputs["sprint1_bom.csv"] = build_sprint1_bom_csv(data, sheets)
    outputs["README.md"] = build_sprint1_readme(data, sheets)
    return outputs


def export_laser_cut(out_dir: str = BLUEPRINTS_SPRINT1_DIR, check: bool = False) -> tuple[bool, list[str]]:
    """Write or verify all Sprint 1 laser-cut DXF/SVG sheets, manifest, BOM CSV, and README."""
    outputs = build_all_laser_outputs()
    messages: list[str] = []
    ok = True

    if check:
        for rel_path, expected in sorted(outputs.items()):
            full_path = os.path.join(out_dir, rel_path)
            if not os.path.exists(full_path):
                ok = False
                messages.append(f"MISSING: {rel_path}")
                continue
            with open(full_path, "r", encoding="utf-8") as handle:
                actual = handle.read()
            if actual != expected:
                ok = False
                messages.append(f"DRIFT: {rel_path} does not match deterministic SSOT output")
        if ok:
            messages.append(f"OK: Verified {len(outputs)} deterministic laser-cut artifacts in {out_dir}")
        return ok, messages

    for rel_path, content in sorted(outputs.items()):
        full_path = os.path.join(out_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "w", encoding="utf-8") as handle:
            handle.write(content)
    messages.append(f"Exported {len(outputs)} laser-cut blueprint files to {out_dir}")
    return True, messages


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Sprint 1 1:1 laser-cut DXF/SVG sheets and manifest.")
    parser.add_argument("--out-dir", default=BLUEPRINTS_SPRINT1_DIR, help="Output directory")
    parser.add_argument("--check", action="store_true", help="Verify existing exports match deterministic SSOT output")
    args = parser.parse_args()

    ok, msgs = export_laser_cut(out_dir=args.out_dir, check=args.check)
    for m in msgs:
        print(m)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
