"""
Pure-Python PDF 1.4 True 1:1 Scale Tiled A4 Vector Blueprint Generator.

Exports deterministic, hand-cut nominal (`kerf = 0.0 mm`) tiled A4 (`210 x 297 mm`,
`10 mm` margin, `15 mm` overlap) vector PDFs directly from nested Sprint 1 sheets:
  - `blueprints/sprint1/pdf/sprint1_skeleton_5mm_A4_1to1.pdf`
  - `blueprints/sprint1/pdf/sprint1_jig_subdecks_3mm_A4_1to1.pdf`

Every page includes:
  - Exact `100.0 mm` horizontal and vertical calibration scale bars
  - Corner overlap registration crosshairs (`+`) & dashed 15mm overlap frame
  - Page grid header (`Sheet X | Row R/2 Col C/4`) and miniature sheet key map
  - Crisp 1:1 vector cut (red) and engrave (blue) paths (`72.0 / 25.4` pt/mm)

Supports `--check` mode for CI deterministic drift detection.
This module MUST NOT import `bpy` or `bmesh`.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from blueprint_nesting import NestedSheet, nest_all_sprint1_sheets
from ship_spec import BLUEPRINTS_SPRINT1_DIR, load_ship_spec
from skeleton_parts import Point2D

PT_PER_MM = 72.0 / 25.4
A4_W_MM = 210.0
A4_H_MM = 297.0
MARGIN_MM = 10.0
OVERLAP_MM = 15.0

# Tile content window inside A4 printable area [10..200] x [10..287] mm
WIN_X0_MM = 10.0
WIN_X1_MM = 190.0  # leaves 10mm right strip for 100mm vertical calibration bar
WIN_Y0_MM = 34.0   # leaves 24mm bottom strip for 100mm horizontal cal bar + key map
WIN_Y1_MM = 274.0  # leaves 13mm top strip for header
WIN_W_MM = WIN_X1_MM - WIN_X0_MM  # 180.0 mm
WIN_H_MM = WIN_Y1_MM - WIN_Y0_MM  # 240.0 mm
STEP_X_MM = WIN_W_MM - OVERLAP_MM  # 165.0 mm
STEP_Y_MM = WIN_H_MM - OVERLAP_MM  # 225.0 mm


def _pt(mm: float) -> float:
    return mm * PT_PER_MM


def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _pdf_text(cmds: list[str], text: str, x_mm: float, y_mm: float, size_pt: float, bold: bool = False, angle_deg: float = 0.0) -> None:
    font = "/F2" if bold else "/F1"
    esc = _pdf_escape(text)
    tx, ty = _pt(x_mm), _pt(y_mm)
    if abs(angle_deg) < 0.01:
        cmds.append(f"BT {font} {size_pt:.2f} Tf 1 0 0 1 {tx:.3f} {ty:.3f} Tm ({esc}) Tj ET")
    else:
        rad = math.radians(angle_deg)
        ca, sa = math.cos(rad), math.sin(rad)
        cmds.append(f"BT {font} {size_pt:.2f} Tf {ca:.5f} {sa:.5f} {-sa:.5f} {ca:.5f} {tx:.3f} {ty:.3f} Tm ({esc}) Tj ET")


def _pdf_polyline(cmds: list[str], pts_mm: list[Point2D], closed: bool) -> None:
    if len(pts_mm) < 2:
        return
    cmds.append(f"{_pt(pts_mm[0][0]):.3f} {_pt(pts_mm[0][1]):.3f} m")
    for x, y in pts_mm[1:]:
        cmds.append(f"{_pt(x):.3f} {_pt(y):.3f} l")
    cmds.append("s" if closed else "S")


def _pdf_crosshair(cmds: list[str], cx_mm: float, cy_mm: float, r_mm: float = 2.6) -> None:
    """Draw a precision registration crosshair (+) inside a small circle."""
    arm = r_mm + 1.4
    cmds.append(f"{_pt(cx_mm - arm):.3f} {_pt(cy_mm):.3f} m {_pt(cx_mm + arm):.3f} {_pt(cy_mm):.3f} l S")
    cmds.append(f"{_pt(cx_mm):.3f} {_pt(cy_mm - arm):.3f} m {_pt(cx_mm):.3f} {_pt(cy_mm + arm):.3f} l S")
    ring = [(cx_mm + r_mm * math.cos(2.0 * math.pi * k / 16.0), cy_mm + r_mm * math.sin(2.0 * math.pi * k / 16.0)) for k in range(16)]
    _pdf_polyline(cmds, ring, closed=True)


def _draw_calibration_bars_and_keymap(
    cmds: list[str],
    sheet: NestedSheet,
    row: int,
    col: int,
    n_rows: int,
    n_cols: int,
) -> None:
    """Draw exact 100.0mm H & V calibration bars and miniature tile assembly key map."""
    # 1. Exact 100.0 mm Horizontal Calibration Bar (bottom-left footer)
    hx0, hy0 = 12.0, 17.5
    hx1 = hx0 + 100.0
    cmds.append("% CAL_H_100MM")
    cmds.append("0.10 0.10 0.10 RG 0.10 0.10 0.10 rg 0.65 w")
    cmds.append(f"{_pt(hx0):.3f} {_pt(hy0):.3f} m {_pt(hx1):.3f} {_pt(hy0):.3f} l S")
    for k in range(11):
        tx = hx0 + k * 10.0
        th = 4.2 if k in (0, 5, 10) else 2.4
        cmds.append(f"{_pt(tx):.3f} {_pt(hy0):.3f} m {_pt(tx):.3f} {_pt(hy0 + th):.3f} l S")
    _pdf_text(cmds, "0", hx0 - 0.8, hy0 - 3.6, 6.5)
    _pdf_text(cmds, "50", hx0 + 48.0, hy0 - 3.6, 6.5)
    _pdf_text(cmds, "100", hx0 + 96.5, hy0 - 3.6, 6.5)
    _pdf_text(cmds, "100.0 mm HORIZONTAL CALIBRATION BAR (1:1 ACTUAL SIZE)", hx0, hy0 + 5.6, 6.8, bold=True)

    # 2. Exact 100.0 mm Vertical Calibration Bar (right margin strip)
    vx0, vy0 = 197.0, 94.0
    vy1 = vy0 + 100.0
    cmds.append("% CAL_V_100MM")
    cmds.append(f"{_pt(vx0):.3f} {_pt(vy0):.3f} m {_pt(vx0):.3f} {_pt(vy1):.3f} l S")
    for k in range(11):
        ty = vy0 + k * 10.0
        tw = 3.5 if k in (0, 5, 10) else 2.0
        cmds.append(f"{_pt(vx0 - tw):.3f} {_pt(ty):.3f} m {_pt(vx0):.3f} {_pt(ty):.3f} l S")
    _pdf_text(cmds, "100.0 mm V-CAL", vx0 + 3.2, vy0 + 26.0, 6.5, bold=True, angle_deg=90.0)

    # 3. Miniature Sheet Assembly Key Map (bottom-right footer)
    kx0, ky0 = 136.0, 12.0
    kw, kh = 52.0, 18.0
    cw, ch = kw / n_cols, kh / n_rows
    cmds.append("0.35 0.35 0.35 RG 0.45 w")
    cmds.append(f"{_pt(kx0):.3f} {_pt(ky0):.3f} {_pt(kw):.3f} {_pt(kh):.3f} re S")
    for r in range(n_rows):
        for c in range(n_cols):
            rx = kx0 + c * cw
            # Row 1 is top row (highest sheet Y), Row n_rows is bottom row
            ry = ky0 + (n_rows - 1 - r) * ch
            if r == row and c == col:
                cmds.append("0.88 0.16 0.16 rg")
                cmds.append(f"{_pt(rx):.3f} {_pt(ry):.3f} {_pt(cw):.3f} {_pt(ch):.3f} re f")
            cmds.append("0.45 0.45 0.45 RG 0.35 w")
            cmds.append(f"{_pt(rx):.3f} {_pt(ry):.3f} {_pt(cw):.3f} {_pt(ch):.3f} re S")
    cmds.append("0.10 0.10 0.10 rg")
    _pdf_text(cmds, f"KEY MAP: {sheet.sheet_id}", kx0, ky0 + kh + 1.5, 6.2, bold=True)


def _render_tile_page_stream(
    sheet: NestedSheet,
    row: int,
    col: int,
    n_rows: int,
    n_cols: int,
    page_num: int,
    total_pages: int,
    center_rotated_labels: bool = False,
) -> str:
    """Build exact PDF 1.4 vector content stream for one A4 tile page."""
    # Map sheet window [sx0..sx0+WIN_W_MM] x [sy0..sy0+WIN_H_MM] onto page [WIN_X0..WIN_X1] x [WIN_Y0..WIN_Y1]
    sx0 = col * STEP_X_MM
    # Row 0 = top half of sheet, Row 1 = bottom half of sheet
    sy0 = (n_rows - 1 - row) * STEP_Y_MM

    def map_pts(pts: list[Point2D]) -> list[Point2D]:
        return [(WIN_X0_MM + (x - sx0), WIN_Y0_MM + (y - sy0)) for x, y in pts]

    cmds: list[str] = ["q", "1 J 1 j"]

    # Header bar
    cmds.append("0.10 0.10 0.10 rg")
    hdr = (
        f"DREAMSHIPYARD OBSIDIAN PEARL 1:50  |  {sheet.sheet_id} ({sheet.thickness_mm:.1f}mm {sheet.material})  |  "
        f"ROW {row + 1}/{n_rows} COL {col + 1}/{n_cols}  |  P.{page_num}/{total_pages}"
    )
    _pdf_text(cmds, hdr, WIN_X0_MM, 282.5, 7.6, bold=True)
    _pdf_text(cmds, "PRINT AT 100% ACTUAL SIZE (NO SCALING) | HAND-CUT NOMINAL (KERF 0.00mm) | RED=CUT  BLUE=ENGRAVE", WIN_X0_MM, 277.2, 6.4)

    # Tile border & 15mm overlap dashed frame + corner crosshairs
    cmds.append("0.55 0.55 0.55 RG 0.45 w")
    cmds.append(f"{_pt(WIN_X0_MM):.3f} {_pt(WIN_Y0_MM):.3f} {_pt(WIN_W_MM):.3f} {_pt(WIN_H_MM):.3f} re S")
    cmds.append("[3 2] 0 d 0.70 0.70 0.70 RG 0.35 w")
    cmds.append(
        f"{_pt(WIN_X0_MM + 0.5 * OVERLAP_MM):.3f} {_pt(WIN_Y0_MM + 0.5 * OVERLAP_MM):.3f} "
        f"{_pt(WIN_W_MM - OVERLAP_MM):.3f} {_pt(WIN_H_MM - OVERLAP_MM):.3f} re S"
    )
    cmds.append("[] 0 d 0.15 0.15 0.15 RG 0.45 w")
    for cx in (WIN_X0_MM + 0.5 * OVERLAP_MM, WIN_X1_MM - 0.5 * OVERLAP_MM):
        for cy in (WIN_Y0_MM + 0.5 * OVERLAP_MM, WIN_Y1_MM - 0.5 * OVERLAP_MM):
            _pdf_crosshair(cmds, cx, cy)

    # Clipped 1:1 vector sheet contents
    cmds.append("q")
    cmds.append(f"{_pt(WIN_X0_MM):.3f} {_pt(WIN_Y0_MM):.3f} {_pt(WIN_W_MM):.3f} {_pt(WIN_H_MM):.3f} re W n")

    # Sheet outer boundary (light dashed blue)
    cmds.append("[4 3] 0 d 0.0 0.25 0.85 RG 0.40 w")
    _pdf_polyline(cmds, map_pts([(0.0, 0.0), (sheet.width_mm, 0.0), (sheet.width_mm, sheet.height_mm), (0.0, sheet.height_mm)]), closed=True)
    cmds.append("[] 0 d")

    # Sheet calibration box (if inside tile)
    cx0, cy0, cx1, cy1 = sheet.calibration_box_mm
    cmds.append("0.0 0.0 1.0 RG 0.45 w")
    _pdf_polyline(cmds, map_pts([(cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)]), closed=True)

    # Engrave lines & labels (blue)
    cmds.append("0.0 0.0 1.0 RG 0.0 0.0 1.0 rg 0.35 w")
    for pp in sheet.parts:
        bb = pp.bbox_mm
        if bb[2] < sx0 - 5.0 or bb[0] > sx0 + WIN_W_MM + 5.0 or bb[3] < sy0 - 5.0 or bb[1] > sy0 + WIN_H_MM + 5.0:
            continue
        for eline in pp.engrave_sheets:
            _pdf_polyline(cmds, map_pts(eline), closed=False)
        for lbl in pp.label_sheets:
            px = WIN_X0_MM + (lbl.x_mm - sx0)
            py = WIN_Y0_MM + (lbl.y_mm - sy0)
            if WIN_X0_MM - 20.0 <= px <= WIN_X1_MM + 20.0 and WIN_Y0_MM - 10.0 <= py <= WIN_Y1_MM + 10.0:
                if center_rotated_labels and abs(lbl.angle_deg) > 1.0:
                    half_w = 0.24 * len(lbl.text) * lbl.height_mm
                    half_h = 0.32 * lbl.height_mm
                    rad_l = math.radians(lbl.angle_deg)
                    ca_l, sa_l = math.cos(rad_l), math.sin(rad_l)
                    tx_l = px - half_w * ca_l + half_h * sa_l
                    ty_l = py - half_w * sa_l - half_h * ca_l
                else:
                    tx_l = px - 0.22 * len(lbl.text) * lbl.height_mm
                    ty_l = py - 0.35 * lbl.height_mm
                _pdf_text(cmds, lbl.text, tx_l, ty_l, lbl.height_mm * PT_PER_MM * 0.85, angle_deg=lbl.angle_deg)

    # Cut contours (red, kerf = 0.0mm nominal!)
    cmds.append("1.0 0.0 0.0 RG 0.55 w")
    for pp in sheet.parts:
        bb = pp.bbox_mm
        if bb[2] < sx0 - 2.0 or bb[0] > sx0 + WIN_W_MM + 2.0 or bb[3] < sy0 - 2.0 or bb[1] > sy0 + WIN_H_MM + 2.0:
            continue
        cmds.append(f"% PART {pp.part.part_id}")
        _pdf_polyline(cmds, map_pts(pp.outer_sheet), closed=True)
        for hole in pp.inner_sheets:
            _pdf_polyline(cmds, map_pts(hole), closed=True)

    cmds.append("Q")  # restore clip
    _draw_calibration_bars_and_keymap(cmds, sheet, row, col, n_rows, n_cols)
    cmds.append("Q")
    return "\n".join(cmds) + "\n"


def _assemble_pdf_document(page_streams: list[str], title: str) -> bytes:
    """Assemble deterministic PDF 1.4 binary bytes from page vector streams."""
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog_id = add_obj(b"")  # placeholder 1
    pages_id = add_obj(b"")    # placeholder 2
    font_reg_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    font_bold_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>")
    info_id = add_obj(
        f"<< /Title ({_pdf_escape(title)}) /Producer (DreamShipyard Sprint1 Pure-Python PDF 1.4) "
        f"/CreationDate (D:20260101000000Z) >>".encode("ascii")
    )

    page_ids: list[int] = []
    w_pt = f"{_pt(A4_W_MM):.4f}"
    h_pt = f"{_pt(A4_H_MM):.4f}"
    for stream_txt in page_streams:
        stream_bytes = stream_txt.encode("ascii", errors="replace")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii") + stream_bytes + b"endstream"
        )
        page_id = add_obj(
            (
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 {w_pt} {h_pt}] "
                f"/Resources << /Font << /F1 {font_reg_id} 0 R /F2 {font_bold_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>"
            ).encode("ascii")
        )
        page_ids.append(page_id)

    kids_str = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids_str}] /Count {len(page_ids)} >>".encode("ascii")

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for idx, obj_body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{idx} 0 obj\n".encode("ascii"))
        out.extend(obj_body)
        out.extend(b"\nendobj\n")

    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objects) + 1}\n".encode("ascii"))
    out.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        (
            f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R /Info {info_id} 0 R >>\n"
            f"startxref\n{xref_pos}\n%%EOF\n"
        ).encode("ascii")
    )
    return bytes(out)


def build_tiled_pdf_bytes(sheets: list[NestedSheet], title: str) -> bytes:
    """Render a list of `600x400mm` sheets into a single true 1:1 tiled A4 PDF byte buffer."""
    n_cols = int(math.ceil((600.0 - OVERLAP_MM) / STEP_X_MM))
    n_rows = int(math.ceil((400.0 - OVERLAP_MM) / STEP_Y_MM))
    total_pages = len(sheets) * n_rows * n_cols
    streams: list[str] = []
    page_num = 1
    for sh in sheets:
        for row in range(n_rows):
            for col in range(n_cols):
                streams.append(_render_tile_page_stream(sh, row, col, n_rows, n_cols, page_num, total_pages))
                page_num += 1
    return _assemble_pdf_document(streams, title)


def build_all_tiled_pdfs(spec: dict[str, Any] | None = None) -> dict[str, bytes]:
    """Generate deterministic map of relative PDF path (under `blueprints/sprint1/`) -> bytes."""
    data = spec if spec is not None else load_ship_spec()
    sheets = nest_all_sprint1_sheets(data)
    s5 = [s for s in sheets if abs(s.thickness_mm - 5.0) < 0.05]
    s3 = [s for s in sheets if abs(s.thickness_mm - 3.0) < 0.05]
    return {
        "pdf/sprint1_skeleton_5mm_A4_1to1.pdf": build_tiled_pdf_bytes(
            s5, "DreamShipyard Obsidian Pearl 1:50 - Sprint 1 5mm Birch Skeleton (1:1 Tiled A4)"
        ),
        "pdf/sprint1_jig_subdecks_3mm_A4_1to1.pdf": build_tiled_pdf_bytes(
            s3, "DreamShipyard Obsidian Pearl 1:50 - Sprint 1 3mm Jig and Sub-Decks (1:1 Tiled A4)"
        ),
    }


def export_tiled_pdfs(out_dir: str = BLUEPRINTS_SPRINT1_DIR, check: bool = False) -> tuple[bool, list[str]]:
    """Write or verify both 1:1 tiled A4 PDFs."""
    pdfs = build_all_tiled_pdfs()
    messages: list[str] = []
    ok = True

    if check:
        for rel_path, expected in sorted(pdfs.items()):
            full_path = os.path.join(out_dir, rel_path)
            if not os.path.exists(full_path):
                ok = False
                messages.append(f"MISSING: {rel_path}")
                continue
            with open(full_path, "rb") as handle:
                actual = handle.read()
            if actual != expected:
                ok = False
                messages.append(f"DRIFT: {rel_path} does not match deterministic SSOT output")
        if ok:
            messages.append(f"OK: Verified {len(pdfs)} deterministic 1:1 tiled A4 PDFs in {out_dir}")
        return ok, messages

    for rel_path, raw in sorted(pdfs.items()):
        full_path = os.path.join(out_dir, rel_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "wb") as handle:
            handle.write(raw)
        messages.append(f"Exported {rel_path} ({len(raw)} bytes)")
    return True, messages


def main() -> int:
    parser = argparse.ArgumentParser(description="Export Sprint 1 true 1:1 tiled A4 PDF blueprints.")
    parser.add_argument("--out-dir", default=BLUEPRINTS_SPRINT1_DIR, help="Output directory")
    parser.add_argument("--check", action="store_true", help="Verify existing PDFs match deterministic SSOT output")
    args = parser.parse_args()

    ok, msgs = export_tiled_pdfs(out_dir=args.out_dir, check=args.check)
    for m in msgs:
        print(m)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
