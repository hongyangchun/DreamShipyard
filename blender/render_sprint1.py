"""
Headless Cycles Showcase Renderer & Laser-Sheet Contact Sheet Builder for Sprint 1.

Renders 4 high-resolution (1600x900) views of the 3D POB skeleton, building jig,
interlocking scarf/half-lap macro, and ghost-hull planking-clearance overlay, then
generates:
  - `renders/sprint1/sprint1_overview_sheet.png` (annotated 2x2 showcase sheet)
  - `renders/sprint1/laser_sheets_preview.png` (visual contact sheet of all 600x400mm sheets)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from typing import Any

import bpy

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from blueprint_nesting import apply_kerf_to_placed_part, nest_all_sprint1_sheets
from build_skeleton import DEFAULT_SPRINT1_BLEND, build_sprint1_scene, set_sprint1_view_mode
from render_previews import _configure_cycles
from ship_spec import RENDERS_SPRINT1_DIR, load_ship_spec

SPRINT1_SHOTS = [
    (
        "01_skeleton_in_jig_hero_3q.png",
        "Cam_S1_01_HeroInJig",
        "01 | Assembled POB Skeleton Locked Plumb in 3mm Building Jig",
        False,
        False,
        True,
    ),
    (
        "02_skeleton_exploded_assembly.png",
        "Cam_S1_02_Exploded",
        "02 | Exploded Assembly: Jig -> External Keel -> Scarfed Spine -> 17 Bulkheads -> Stringers -> Sub-Decks",
        True,
        False,
        True,
    ),
    (
        "03_bulkhead_interlock_closeup.png",
        "Cam_S1_03_InterlockMacro",
        "03 | Macro: Half-Lap Bulkhead Slots, K-01A/B Scarf Key + Brass-Pinned Doublers & Mainmast Mortise",
        False,
        False,
        False,
    ),
    (
        "04_skeleton_inside_ghost_hull.png",
        "Cam_S1_04_GhostHull",
        "04 | Translucent Sprint 0 Ghost Hull Proof: Uniform 2.10 mm Double-Planking Allowance (0 Poke-Through)",
        False,
        True,
        False,
    ),
]


def _run_pillow_script(script: str, args: list[str]) -> str:
    """Execute a small Pillow drawing script using the first Python interpreter with PIL."""
    last_err = ""
    for py_bin in ("/usr/bin/python3", sys.executable, "python3"):
        res = subprocess.run([py_bin, "-c", script, *args], capture_output=True, text=True)
        if res.returncode == 0:
            return res.stdout.strip()
        last_err = res.stderr.strip()
    raise RuntimeError(f"Failed to run Pillow script: {last_err}")


def generate_overview_sheet(output_dir: str, sheet_count: int, part_count: int) -> str:
    """Stitch the 4 Sprint 1 Cycles renders into an annotated 2x2 overview sheet."""
    sheet_path = os.path.join(output_dir, "sprint1_overview_sheet.png")
    items = [(os.path.join(output_dir, fname), label) for fname, _, label, *_ in SPRINT1_SHOTS]
    subtitle = (
        f"{part_count} Laser-Cut Parts  |  {sheet_count} × (600×400mm) Sheets  |  "
        f"2.10mm Planking Deduction  |  0.12mm Kerf Comp  |  +0.10mm Slot Fit  |  >=4.0mm Min Wall"
    )
    script = r"""
import json, sys
from PIL import Image, ImageDraw, ImageFont

items = json.loads(sys.argv[1])
out_path = sys.argv[2]
subtitle = sys.argv[3]

cell_w, cell_h = 1280, 720
pad, header_h, caption_h = 28, 86, 44
canvas_w = pad * 3 + cell_w * 2
canvas_h = header_h + pad * 3 + (cell_h + caption_h) * 2
sheet = Image.new("RGB", (canvas_w, canvas_h), (18, 22, 28))
draw = ImageDraw.Draw(sheet)

def load_font(sz):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            pass
    return ImageFont.load_default()

draw.text((pad, 16), "DreamShipyard — Obsidian Pearl (1:50) | Sprint 1 POB Structural Skeleton & Building Jig", fill=(242, 226, 196), font=load_font(34))
draw.text((pad, 56), subtitle, fill=(162, 184, 204), font=load_font(20))

for idx, (img_path, label) in enumerate(items):
    row, col = divmod(idx, 2)
    x = pad + col * (cell_w + pad)
    y = header_h + pad + row * (cell_h + caption_h + pad)
    im = Image.open(img_path).convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
    sheet.paste(im, (x, y))
    draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=(112, 92, 66), width=2)
    draw.rectangle([x, y + cell_h, x + cell_w - 1, y + cell_h + caption_h], fill=(28, 33, 41))
    draw.text((x + 14, y + cell_h + 10), label, fill=(236, 224, 202), font=load_font(20))

sheet.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path} ({canvas_w}x{canvas_h})")
"""
    print(_run_pillow_script(script, [json.dumps(items), sheet_path, subtitle]))
    return sheet_path


def generate_laser_sheets_preview(output_dir: str = RENDERS_SPRINT1_DIR) -> str:
    """Rasterize all nested 600x400mm laser sheets into a crisp inspection contact sheet PNG."""
    spec = load_ship_spec()
    kerf = float(spec["sprint1Fabrication"]["tolerancesMm"]["laserKerfMm"])
    sheets = nest_all_sprint1_sheets(spec)
    payload: list[dict[str, Any]] = []
    for sh in sheets:
        parts_data = []
        for pp in sh.parts:
            outer_k, inners_k = apply_kerf_to_placed_part(pp, kerf)
            parts_data.append(
                {
                    "id": pp.part.part_id,
                    "outer": outer_k,
                    "inners": inners_k,
                    "engraves": pp.engrave_sheets,
                    "labels": [{"t": lb.text, "x": lb.x_mm, "y": lb.y_mm, "h": lb.height_mm, "a": lb.angle_deg} for lb in pp.label_sheets],
                }
            )
        payload.append(
            {
                "id": sh.sheet_id,
                "thick": sh.thickness_mm,
                "mat": sh.material,
                "w": sh.width_mm,
                "h": sh.height_mm,
                "util": sh.utilization_pct,
                "cal": list(sh.calibration_box_mm),
                "parts": parts_data,
            }
        )

    out_path = os.path.join(output_dir, "laser_sheets_preview.png")
    data_tmp = os.path.join("/tmp", "dreamshipyard_sprint1_sheets_preview.json")
    with open(data_tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)

    script = r"""
import json, math, sys
from PIL import Image, ImageDraw, ImageFont

with open(sys.argv[1], "r", encoding="utf-8") as h:
    sheets = json.load(h)
out_path = sys.argv[2]

cols = 2
rows = int(math.ceil(len(sheets) / cols))
scale = 1.85  # px per mm -> 1110 x 740 per 600x400 sheet
cell_w, cell_h = int(600 * scale), int(400 * scale)
pad, header_h, cap_h = 28, 86, 38
canvas_w = pad * (cols + 1) + cols * cell_w
canvas_h = header_h + pad * (rows + 1) + rows * (cell_h + cap_h)

img = Image.new("RGB", (canvas_w, canvas_h), (20, 24, 30))
draw = ImageDraw.Draw(img)

def load_font(sz):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            pass
    return ImageFont.load_default()

draw.text((pad, 16), f"DreamShipyard Sprint 1 — Taobao 600×400mm Laser-Cut Sheet Layouts ({len(sheets)} Sheets)", fill=(242, 226, 196), font=load_font(32))
draw.text((pad, 54), "RED = Cut Through (CUT_OUTER +0.06mm / CUT_INNER -0.06mm)   |   BLUE = Vector Score / Engrave   |   Top-Right = 100×20mm Calibration Box", fill=(160, 184, 206), font=load_font(19))

font_cap = load_font(19)
font_lbl = load_font(11)
font_cal = load_font(12)

for idx, sh in enumerate(sheets):
    r, c = divmod(idx, cols)
    ox = pad + c * (cell_w + pad)
    oy = header_h + pad + r * (cell_h + cap_h + pad)
    # Sheet background (warm paper/birch tint)
    bg_col = (252, 248, 240) if sh["thick"] > 4.0 else (246, 244, 236)
    draw.rectangle([ox, oy, ox + cell_w, oy + cell_h], fill=bg_col, outline=(40, 80, 180), width=2)
    # 8mm margin dashed border proxy
    m = int(8.0 * scale)
    draw.rectangle([ox + m, oy + m, ox + cell_w - m, oy + cell_h - m], outline=(195, 205, 225), width=1)

    def to_px(pt):
        return (ox + pt[0] * scale, oy + (sh["h"] - pt[1]) * scale)

    # Calibration box
    cx0, cy0, cx1, cy1 = sh["cal"]
    p_tl = to_px((cx0, cy1))
    p_br = to_px((cx1, cy0))
    draw.rectangle([p_tl[0], p_tl[1], p_br[0], p_br[1]], outline=(0, 60, 220), width=2)
    draw.text((p_tl[0] + 10, p_tl[1] + 6), "CAL 100×20mm", fill=(0, 60, 220), font=font_cal)

    for pt in sh["parts"]:
        outer = [to_px(p) for p in pt["outer"]]
        fill_p = (242, 224, 194) if sh["thick"] > 4.0 else (228, 214, 188)
        draw.polygon(outer, fill=fill_p, outline=(220, 25, 25))
        draw.line(outer + [outer[0]], fill=(220, 25, 25), width=2)
        for hole in pt["inners"]:
            hp = [to_px(p) for p in hole]
            draw.polygon(hp, fill=bg_col, outline=(220, 25, 25))
            draw.line(hp + [hp[0]], fill=(220, 25, 25), width=2)
        for el in pt["engraves"]:
            if len(el) >= 2:
                ep = [to_px(p) for p in el]
                draw.line(ep, fill=(20, 75, 215), width=1)
        if pt["labels"]:
            lb = pt["labels"][0]
            lx, ly = to_px((lb["x"], lb["y"]))
            ang = float(lb.get("a", 0.0))
            txt = pt["id"]
            if abs(ang) < 1.0:
                draw.text((lx - 20, ly - 6), txt, fill=(15, 55, 195), font=font_lbl)
            else:
                bbox = font_lbl.getbbox(txt)
                tw, th = max(1, bbox[2] - bbox[0] + 4), max(1, bbox[3] - bbox[1] + 4)
                stamp = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
                ImageDraw.Draw(stamp).text((2, 1), txt, fill=(15, 55, 195, 255), font=font_lbl)
                rot_s = stamp.rotate(ang, expand=True, resample=Image.Resampling.BICUBIC)
                img.paste(rot_s, (int(lx - rot_s.width * 0.5), int(ly - rot_s.height * 0.5)), rot_s)

    draw.rectangle([ox, oy + cell_h, ox + cell_w, oy + cell_h + cap_h], fill=(28, 33, 41))
    cap = f"{sh['id']}  |  {sh['thick']:.1f}mm {sh['mat']}  |  {len(sh['parts'])} parts  |  Utilization: {sh['util']:.1f}%"
    draw.text((ox + 12, oy + cell_h + 8), cap, fill=(236, 224, 202), font=font_cap)

img.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path} ({canvas_w}x{canvas_h})")
"""
    try:
        print(_run_pillow_script(script, [data_tmp, out_path]))
    finally:
        if os.path.exists(data_tmp):
            os.remove(data_tmp)
    return out_path


def render_sprint1_all(
    output_dir: str = RENDERS_SPRINT1_DIR,
    samples: int = 64,
    res_x: int = 1600,
    res_y: int = 900,
    device_mode: str = "cpu",
) -> list[str]:
    """Build Sprint 1 scene, render all 4 Cycles views, and generate overview & laser sheet contact sheets."""
    os.makedirs(output_dir, exist_ok=True)
    report = build_sprint1_scene(save_blend_path=DEFAULT_SPRINT1_BLEND)
    _configure_cycles(samples=samples, res_x=res_x, res_y=res_y, device_mode=device_mode)
    scene = bpy.context.scene

    rendered: list[str] = []
    for fname, cam_name, _, exploded, show_ghost, show_jig in SPRINT1_SHOTS:
        cam = bpy.data.objects.get(cam_name)
        if cam is None:
            raise RuntimeError(f"Camera not found: {cam_name}")
        set_sprint1_view_mode(exploded=exploded, show_ghost=show_ghost, show_jig=show_jig)
        if cam_name == "Cam_S1_03_InterlockMacro":
            # Expose K-01A/B T-key scarf joint, brass pins, mainmast mortise & mid-engagement half-lap slots!
            col_dk = bpy.data.collections.get("Skeleton_SubDecks")
            if col_dk:
                for obj in col_dk.objects:
                    obj.hide_render = True
            for hide_name in ("STR-LO-SA", "STR-LO-SB", "STR-UP-SA", "STR-UP-SB"):
                so = bpy.data.objects.get(hide_name)
                if so is not None:
                    so.hide_render = True
            for lift_name, dz in (("BH-09", 0.042), ("BH-10", 0.032)):
                bo = bpy.data.objects.get(lift_name)
                if bo is not None:
                    bo.location = (0.0, 0.0, dz)
            doubler_r = bpy.data.objects.get("K-01D-R")
            if doubler_r is not None:
                doubler_r.location = (0.0, -0.014, 0.0)
            # Extend brass alignment pins cleanly through the slightly pulled-out starboard doubler
            for idx in range(1, 5):
                pin = bpy.data.objects.get(f"Pin_Scarf_{idx:02d}")
                if pin is not None:
                    pin.location = (0.0, -0.008, 0.0)
                    pin.scale = (1.0, 1.95, 1.0)
        scene.camera = cam
        out_path = os.path.join(output_dir, fname)
        scene.render.filepath = out_path
        print(f"Rendering {fname} using {cam_name} ...", flush=True)
        bpy.ops.render.render(write_still=True)
        rendered.append(out_path)

    set_sprint1_view_mode(exploded=False, show_ghost=False, show_jig=True)
    sheets = nest_all_sprint1_sheets()
    rendered.append(generate_overview_sheet(output_dir, len(sheets), int(report["partCount"])))
    rendered.append(generate_laser_sheets_preview(output_dir))
    return rendered


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render DreamShipyard Sprint 1 showcase views.")
    parser.add_argument("--out-dir", default=RENDERS_SPRINT1_DIR, help="Output directory")
    parser.add_argument("--samples", type=int, default=64, help="Cycles samples per view")
    parser.add_argument("--width", type=int, default=1600, help="Render width")
    parser.add_argument("--height", type=int, default=900, help="Render height")
    parser.add_argument("--device", choices=("cpu", "metal"), default="cpu", help="Cycles compute backend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    render_sprint1_all(
        output_dir=args.out_dir,
        samples=args.samples,
        res_x=args.width,
        res_y=args.height,
        device_mode=args.device,
    )
