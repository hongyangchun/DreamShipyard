"""
Headless Cycles Showcase Renderer & 1mm Pearwood Sheet Contact Sheet Builder for Sprint 2.

Renders 4 high-resolution (1600x900) Cycles views into `renders/sprint2/`:
  1. `01_planked_hull_hero_3q.png`
  2. `02_stern_castle_lanterns_closeup.png`
  3. `03_deck_cutaway_lower_gundeck.png`
  4. `04_upper_deck_ordnance_fittings.png`
Then generates:
  5. `sprint2_overview_sheet.png` (clean 2x2 annotated presentation board with Sprint 2 metrics)
  6. `sprint2_pearwood_sheets_preview.png` (visual contact sheet of all nested 300x200mm 1mm pearwood sheets)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

import bpy

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from blueprint_nesting import apply_kerf_to_placed_part
from build_sprint2_hull import DEFAULT_SPRINT2_BLEND, build_sprint2_scene, set_sprint2_cutaway_mode
from render_previews import _configure_cycles
from render_sprint1 import _run_pillow_script
from ship_spec import RENDERS_SPRINT2_DIR, load_ship_spec
from sprint2_parts import nest_sprint2_pearwood_sheets, solve_deck_planking, solve_hull_planking

SPRINT2_SHOTS = [
    (
        "01_planked_hull_hero_3q.png",
        "Cam_S2_01_Hero3Q",
        "01 | Double-Planked Charred-Oak Hull, Wales, 28 Gunports, Figurehead & Walnut Cradle",
        False,
    ),
    (
        "02_stern_castle_lanterns_closeup.png",
        "Cam_S2_02_SternMacro",
        "02 | Stern Castle Macro: 2-Tier Glowing Leaded Windows, Quarter Galleries & 3 Hex Brass Lanterns",
        False,
    ),
    (
        "03_deck_cutaway_lower_gundeck.png",
        "Cam_S2_03_Cutaway",
        "03 | Lift-Off Midships Cutaway (DK-CUTAWAY-MAIN): Oak Beams, Birch Frames & Lower Gun Deck Cannons",
        True,
    ),
    (
        "04_upper_deck_ordnance_fittings.png",
        "Cam_S2_04_UpperDeck",
        "04 | Upper Deck Macro: 4-Butt Teak Planking, Stepped Carriages + Breeching Ropes, Helm, Capstan & Hatches",
        False,
    ),
]


def generate_sprint2_overview_sheet(output_dir: str = RENDERS_SPRINT2_DIR) -> str:
    """Stitch the 4 Sprint 2 Cycles renders into an annotated 2x2 museum presentation sheet."""
    spec = load_ship_spec()
    hp = solve_hull_planking(spec)
    dp = solve_deck_planking(spec)
    sheets = nest_sprint2_pearwood_sheets(spec)
    part_cnt = sum(len(s.parts) for s in sheets)

    sheet_path = os.path.join(output_dir, "sprint2_overview_sheet.png")
    items = [(os.path.join(output_dir, fname), label) for fname, _, label, _ in SPRINT2_SHOTS]
    subtitle = (
        f"Double Planking 1.5+0.6mm (4-Butt Shift on BH-01..17)  |  28 Dual-Deck Guns + Carriages  |  "
        f"3 Brass Lanterns + 3mm LED Channel  |  {part_cnt} Pearwood Parts ({len(sheets)}x 300x200mm)  |  "
        f"Deck Teak {dp['netLinearMeters']:.0f}m / Hull {hp['secondPlanking']['netLinearMeters']:.0f}m"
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
sheet = Image.new("RGB", (canvas_w, canvas_h), (16, 20, 26))
draw = ImageDraw.Draw(sheet)

def load_font(sz):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            pass
    return ImageFont.load_default()

draw.text((pad, 16), "DreamShipyard — Obsidian Pearl (1:50) | Sprint 2 Double Planking, Cutaway Decks, Stern Lanterns & 28-Gun Ordnance", fill=(242, 224, 190), font=load_font(31))
draw.text((pad, 56), subtitle, fill=(166, 186, 206), font=load_font(18))

for idx, (img_path, label) in enumerate(items):
    row, col = divmod(idx, 2)
    x = pad + col * (cell_w + pad)
    y = header_h + pad + row * (cell_h + caption_h + pad)
    im = Image.open(img_path).convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
    sheet.paste(im, (x, y))
    draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=(126, 98, 62), width=2)
    draw.rectangle([x, y + cell_h, x + cell_w - 1, y + cell_h + caption_h], fill=(26, 31, 39))
    draw.text((x + 14, y + cell_h + 10), label, fill=(238, 224, 198), font=load_font(19))

sheet.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path} ({canvas_w}x{canvas_h})")
"""
    print(_run_pillow_script(script, [json.dumps(items), sheet_path, subtitle]))
    return sheet_path


def generate_pearwood_sheets_preview(output_dir: str = RENDERS_SPRINT2_DIR) -> str:
    """Render a crisp visual inspection contact sheet of all nested 300x200mm 1mm pearwood sheets."""
    spec = load_ship_spec()
    kerf = float(spec["sprint2HullAndFittings"]["pearwoodSheet1mm"]["laserKerfMm"])
    sheets = nest_sprint2_pearwood_sheets(spec)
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
                    "labels": [{"t": lb.text, "x": lb.x_mm, "y": lb.y_mm, "a": lb.angle_deg} for lb in pp.label_sheets],
                }
            )
        payload.append(
            {
                "id": sh.sheet_id,
                "w": sh.width_mm,
                "h": sh.height_mm,
                "margin": sh.margin_mm,
                "util": sh.utilization_pct,
                "cal": list(sh.calibration_box_mm),
                "parts": parts_data,
            }
        )

    out_path = os.path.join(output_dir, "sprint2_pearwood_sheets_preview.png")
    data_tmp = "/tmp/dreamshipyard_sprint2_pearwood_preview.json"
    with open(data_tmp, "w", encoding="utf-8") as handle:
        json.dump(payload, handle)

    script = r"""
import json, math, sys
from PIL import Image, ImageDraw, ImageFont

with open(sys.argv[1], "r", encoding="utf-8") as h:
    sheets = json.load(h)
out_path = sys.argv[2]

cols = min(2, len(sheets))
rows = int(math.ceil(len(sheets) / cols))
scale = 3.6  # px per mm -> 1080 x 720 per 300x200mm pearwood sheet
cell_w, cell_h = int(300 * scale), int(200 * scale)
pad, header_h, cap_h = 28, 86, 40
canvas_w = pad * (cols + 1) + cols * cell_w
canvas_h = header_h + pad * (rows + 1) + rows * (cell_h + cap_h)

img = Image.new("RGB", (canvas_w, canvas_h), (18, 22, 28))
draw = ImageDraw.Draw(img)

def load_font(sz):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            pass
    return ImageFont.load_default()

total_p = sum(len(s["parts"]) for s in sheets)
draw.text((pad, 16), f"DreamShipyard Sprint 2 — 1.0mm Swiss Pearwood 300×200mm Laser-Cut Detail Sheets ({len(sheets)} Sheets, {total_p} Parts)", fill=(242, 224, 190), font=load_font(29))
draw.text((pad, 54), "RED = Cut Through (+0.06mm outer / -0.06mm inner kerf)  |  BLUE = Vector Score / Labels  |  >= 3.0mm Spacing  |  100×20mm Calibration Box", fill=(164, 186, 206), font=load_font(18))

font_cap = load_font(19)
font_cal = load_font(14)
font_lbl = load_font(10)

for idx, sh in enumerate(sheets):
    r, c = divmod(idx, cols)
    ox = pad + c * (cell_w + pad)
    oy = header_h + pad + r * (cell_h + cap_h + pad)
    bg_col = (252, 245, 234)
    draw.rectangle([ox, oy, ox + cell_w, oy + cell_h], fill=bg_col, outline=(36, 76, 180), width=2)
    m = int(sh["margin"] * scale)
    draw.rectangle([ox + m, oy + m, ox + cell_w - m, oy + cell_h - m], outline=(196, 208, 226), width=1)

    def to_px(pt):
        return (ox + pt[0] * scale, oy + (sh["h"] - pt[1]) * scale)

    cx0, cy0, cx1, cy1 = sh["cal"]
    p_tl, p_br = to_px((cx0, cy1)), to_px((cx1, cy0))
    draw.rectangle([p_tl[0], p_tl[1], p_br[0], p_br[1]], outline=(0, 58, 220), width=2)
    draw.text((p_tl[0] + 18, p_tl[1] + 22), "CAL 100.0 x 20.0 mm", fill=(0, 58, 220), font=font_cal)

    for pt in sh["parts"]:
        outer = [to_px(p) for p in pt["outer"]]
        draw.polygon(outer, fill=(238, 206, 172), outline=(215, 22, 22))
        draw.line(outer + [outer[0]], fill=(215, 22, 22), width=2)
        for hole in pt["inners"]:
            hp = [to_px(p) for p in hole]
            draw.polygon(hp, fill=bg_col, outline=(215, 22, 22))
            draw.line(hp + [hp[0]], fill=(215, 22, 22), width=2)
        for el in pt["engraves"]:
            if len(el) >= 2:
                draw.line([to_px(p) for p in el], fill=(22, 72, 212), width=1)
        if pt["labels"]:
            lb = pt["labels"][0]
            lx, ly = to_px((lb["x"], lb["y"]))
            ang = float(lb.get("a", 0.0))
            txt = lb["t"][:14]
            bbox = font_lbl.getbbox(txt)
            tw, th = max(1, bbox[2] - bbox[0] + 4), max(1, bbox[3] - bbox[1] + 4)
            if abs(ang) < 1.0:
                draw.text((lx - tw * 0.5, ly - th * 0.5), txt, fill=(15, 52, 190), font=font_lbl)
            else:
                stamp = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
                ImageDraw.Draw(stamp).text((2, 1), txt, fill=(15, 52, 190, 255), font=font_lbl)
                rot_s = stamp.rotate(ang, expand=True, resample=Image.Resampling.BICUBIC)
                img.paste(rot_s, (int(lx - rot_s.width * 0.5), int(ly - rot_s.height * 0.5)), rot_s)

    draw.rectangle([ox, oy + cell_h, ox + cell_w, oy + cell_h + cap_h], fill=(26, 31, 39))
    cap = f"{sh['id']}  |  1.0mm Swiss Pearwood (300×200mm)  |  {len(sh['parts'])} parts  |  Utilization: {sh['util']:.1f}%"
    draw.text((ox + 12, oy + cell_h + 9), cap, fill=(238, 224, 198), font=font_cap)

img.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path} ({canvas_w}x{canvas_h})")
"""
    try:
        print(_run_pillow_script(script, [data_tmp, out_path]))
    finally:
        if os.path.exists(data_tmp):
            os.remove(data_tmp)
    return out_path


def render_sprint2_all(
    output_dir: str = RENDERS_SPRINT2_DIR,
    samples: int = 64,
    res_x: int = 1600,
    res_y: int = 900,
    device_mode: str = "cpu",
) -> list[str]:
    """Build Sprint 2 scene, render all 4 Cycles views, and generate overview & pearwood contact sheets."""
    os.makedirs(output_dir, exist_ok=True)
    build_sprint2_scene(save_blend_path=DEFAULT_SPRINT2_BLEND)
    _configure_cycles(samples=samples, res_x=res_x, res_y=res_y, device_mode=device_mode)
    scene = bpy.context.scene

    rendered: list[str] = []
    for fname, cam_name, _, cutaway_lifted in SPRINT2_SHOTS:
        cam = bpy.data.objects.get(cam_name)
        if cam is None:
            raise RuntimeError(f"Camera not found: {cam_name}")
        set_sprint2_cutaway_mode(lifted=cutaway_lifted)
        scene.camera = cam
        out_path = os.path.join(output_dir, fname)
        scene.render.filepath = out_path
        print(f"Rendering {fname} using {cam_name} (cutaway_lifted={cutaway_lifted}) ...", flush=True)
        bpy.ops.render.render(write_still=True)
        rendered.append(out_path)

    set_sprint2_cutaway_mode(lifted=False)
    rendered.append(generate_sprint2_overview_sheet(output_dir))
    rendered.append(generate_pearwood_sheets_preview(output_dir))
    return rendered


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render DreamShipyard Sprint 2 Cycles showcase views.")
    parser.add_argument("--out-dir", default=RENDERS_SPRINT2_DIR, help="Output directory")
    parser.add_argument("--samples", type=int, default=64, help="Cycles samples per view")
    parser.add_argument("--width", type=int, default=1600, help="Render width")
    parser.add_argument("--height", type=int, default=900, help="Render height")
    parser.add_argument("--device", choices=("cpu", "metal"), default="cpu", help="Cycles compute backend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    render_sprint2_all(
        output_dir=args.out_dir,
        samples=args.samples,
        res_x=args.width,
        res_y=args.height,
        device_mode=args.device,
    )
