"""
Headless Cycles Museum Showcase Renderer & Rigging Contact Sheet Builder for Sprint 3.

Renders 4 high-resolution (1600x900) Cycles views into `renders/sprint3/`:
  1. `01_full_sail_museum_hero_3q.png` (Full Sail museum hero 3/4 view)
  2. `02_furled_sail_rigging_showcase_3q.png` (Furled / Brailed rigging showcase 3/4 view)
  3. `03_rigging_deadeyes_tops_closeup.png` (Macro close-up of fighting top, deadeyes, lanyards, chainplates & blocks)
  4. `04_full_profile_elevation_check.png` (Orthographic starboard profile checking 1040x840mm bounds, rakes & zero stay clips)
Then generates:
  5. `sprint3_overview_sheet.png` (clean 2x2 annotated museum presentation board)
  6. `sprint3_rigging_sheet_preview.png` (visual contact sheet of SHEET-RIG-01 + taper, sail & rigging plans)
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys

import bpy

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from blueprint_nesting import apply_kerf_to_placed_part
from build_sprint3_rigging import DEFAULT_SPRINT3_BLEND, build_sprint3_scene, set_sprint3_sail_mode
from render_previews import _configure_cycles
from render_sprint1 import _run_pillow_script
from ship_spec import BLUEPRINTS_SPRINT3_DIR, RENDERS_SPRINT3_DIR, load_ship_spec
from sprint3_rigging import build_master_bom_and_manifest, build_sprint3_catalog_and_bom

SPRINT3_SHOTS = [
    (
        "01_full_sail_museum_hero_3q.png",
        "Cam_S3_01_FullHero3Q",
        "01 | Full Sail Museum Hero: 14 Weathered Charcoal-Black Linen Sails, Charred-Oak Hull & 333-Line Rig",
        "full",
    ),
    (
        "02_furled_sail_rigging_showcase_3q.png",
        "Cam_S3_02_FurledShowcase3Q",
        "02 | Furled / Brailed Rigging Showcase: Unobstructed Deck, 28 Guns, Gasketed Bundles & Rigging Spiderweb",
        "furled",
    ),
    (
        "03_rigging_deadeyes_tops_closeup.png",
        "Cam_S3_03_DeadeyesTopsMacro",
        "03 | Rigging Macro: D-Fighting Top, Shrouds/Ratlines, 3-Hole Deadeyes + Lanyards, Blocks & Chainplates (Clear GUN-U3/U4)",
        "furled",
    ),
    (
        "04_full_profile_elevation_check.png",
        "Cam_S3_04_ProfileElevation",
        "04 | Orthographic Profile Check: LOA 1040mm x H 840mm, 2.5°/4.0°/6.0° Rakes, 0 Stay Clips & Boom Clear of Lanterns",
        "full",
    ),
]


def generate_sprint3_overview_sheet(output_dir: str = RENDERS_SPRINT3_DIR) -> str:
    """Stitch the 4 Sprint 3 Cycles renders into a clean 2x2 annotated museum presentation board."""
    spec = load_ship_spec()
    cat, bom, bdl = build_sprint3_catalog_and_bom(spec)
    _, master = build_master_bom_and_manifest(spec, cat, bom)
    topo = bdl["topology"]
    sheet_path = os.path.join(output_dir, "sprint3_overview_sheet.png")
    items = [(os.path.join(output_dir, fname), label) for fname, _, label, _ in SPRINT3_SHOTS]
    subtitle = (
        f"27 Tapered Spars  |  {len(topo['lines'])} Rigging Lines (0 Dangling)  |  "
        f"{len(topo['deadeyes'])} Deadeyes + {len(topo['blocks'])} Blocks  |  68 Belaying Pins (46+22)  |  "
        f"14 Dual-Mode Black Sails  |  Master Kit: {master['summary']['totalParts']} Parts (~¥{master['summary']['estimatedTotalCostCny']:.0f} RMB)"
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
sheet = Image.new("RGB", (canvas_w, canvas_h), (14, 18, 24))
draw = ImageDraw.Draw(sheet)

def load_font(sz):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            pass
    return ImageFont.load_default()

draw.text((pad, 16), "DreamShipyard — Obsidian Pearl (1:50) | Sprint 3 Complete Full-Rigged Tall Ship, Dual-Mode Black Sails & Master Kit", fill=(242, 224, 190), font=load_font(30))
draw.text((pad, 56), subtitle, fill=(166, 186, 206), font=load_font(17))

for idx, (img_path, label) in enumerate(items):
    row, col = divmod(idx, 2)
    x = pad + col * (cell_w + pad)
    y = header_h + pad + row * (cell_h + caption_h + pad)
    im = Image.open(img_path).convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
    sheet.paste(im, (x, y))
    draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=(126, 98, 62), width=2)
    draw.rectangle([x, y + cell_h, x + cell_w - 1, y + cell_h + caption_h], fill=(24, 29, 37))
    draw.text((x + 14, y + cell_h + 10), label, fill=(238, 224, 198), font=load_font(18))

sheet.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path} ({canvas_w}x{canvas_h})")
"""
    print(_run_pillow_script(script, [json.dumps(items), sheet_path, subtitle]))
    return sheet_path


def _rasterize_svg_to_png(svg_path: str, png_path: str, width_px: int = 1200) -> bool:
    """Rasterize an SVG cleanly at its exact viewBox aspect ratio into `/tmp` for contact sheet stitching."""
    import xml.etree.ElementTree as ET

    height_px = int(round(width_px * 0.70))
    try:
        vb = ET.parse(svg_path).getroot().attrib.get("viewBox", "")
        parts = [float(x) for x in vb.replace(",", " ").split()]
        if len(parts) == 4 and parts[2] > 0 and parts[3] > 0:
            height_px = max(200, int(round(width_px * (parts[3] / parts[2]))))
    except Exception:
        pass

    chrome_bin = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if os.path.exists(chrome_bin):
        # Wrap SVG in a zero-margin 100%-fit HTML data URL so Chrome scales viewBox to exact window_size
        html_tmp = png_path + ".html"
        with open(svg_path, "r", encoding="utf-8") as sh:
            svg_raw = sh.read()
        html = (
            "<!doctype html><html><body style='margin:0;padding:0;overflow:hidden;background:#f7f3ea;'>"
            f"<div style='width:{width_px}px;height:{height_px}px;'>"
            + svg_raw.replace("<svg ", f"<svg style='width:{width_px}px;height:{height_px}px;display:block;' ", 1)
            + "</div></body></html>"
        )
        with open(html_tmp, "w", encoding="utf-8") as hh:
            hh.write(html)
        try:
            res = subprocess.run(
                [chrome_bin, "--headless=new", "--disable-gpu", f"--screenshot={png_path}", f"--window-size={width_px},{height_px}", "--hide-scrollbars", f"file://{html_tmp}"],
                capture_output=True, text=True, check=False,
            )
            if res.returncode == 0 and os.path.exists(png_path):
                return True
        finally:
            if os.path.exists(html_tmp):
                os.remove(html_tmp)

    for cmd in (
        ["rsvg-convert", "-w", str(width_px), "-o", png_path, svg_path],
        ["magick", "-density", "150", svg_path, "-resize", f"{width_px}x", png_path],
    ):
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if res.returncode == 0 and os.path.exists(png_path):
                return True
        except FileNotFoundError:
            continue
    return False


def generate_rigging_sheet_preview(output_dir: str = RENDERS_SPRINT3_DIR) -> str:
    """Generate a 2x2 visual contact sheet of SHEET-RIG-01 laser layout + Standing/Running/Taper diagrams."""
    spec = load_ship_spec()
    kerf = float(spec["sprint3RiggingAndSails"]["riggingSheet3mm"]["laserKerfMm"])
    _, _, bdl = build_sprint3_catalog_and_bom(spec)
    sh = bdl["sheets"][0]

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
    sheet_payload = {
        "id": sh.sheet_id,
        "w": sh.width_mm,
        "h": sh.height_mm,
        "margin": sh.margin_mm,
        "util": sh.utilization_pct,
        "cal": list(sh.calibration_box_mm),
        "parts": parts_data,
    }

    tmp_json = "/tmp/dreamshipyard_sprint3_sheet_preview.json"
    with open(tmp_json, "w", encoding="utf-8") as h:
        json.dump(sheet_payload, h)

    # Rasterize the 3 key technical SVG blueprints into /tmp for high-clarity contact sheet inclusion
    diag_dir = os.path.join(BLUEPRINTS_SPRINT3_DIR, "diagrams")
    svg_panels = [
        ("standing", os.path.join(diag_dir, "standing_rigging_plan.svg"), "/tmp/ds_s3_standing.png", "Standing Rigging & Gunport-Clearing Chainplate Plan"),
        ("running", os.path.join(diag_dir, "running_rigging_plan.svg"), "/tmp/ds_s3_running.png", "Running Rigging & Complete 68-Pin Belaying Map"),
        ("taper", os.path.join(diag_dir, "mast_spar_taper_1to1.svg"), "/tmp/ds_s3_taper.png", "True 1:1 Tapered Mast, Bowsprit & Yard Lofting Chart"),
    ]
    panel_files: list[list[str]] = []
    for _, svg_p, png_p, title in svg_panels:
        if os.path.exists(svg_p) and _rasterize_svg_to_png(svg_p, png_p, width_px=1200):
            panel_files.append([png_p, title])

    out_path = os.path.join(output_dir, "sprint3_rigging_sheet_preview.png")
    script = r"""
import json, sys
from PIL import Image, ImageDraw, ImageFont

with open(sys.argv[1], "r", encoding="utf-8") as h:
    sh = json.load(h)
panels = json.loads(sys.argv[2])
out_path = sys.argv[3]

cell_w, cell_h = 1160, 774
pad, header_h, cap_h = 26, 86, 42
canvas_w = pad * 3 + cell_w * 2
canvas_h = header_h + pad * 3 + (cell_h + cap_h) * 2
img = Image.new("RGB", (canvas_w, canvas_h), (16, 20, 26))
draw = ImageDraw.Draw(img)

def load_font(sz):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(p, sz)
        except Exception:
            pass
    return ImageFont.load_default()

draw.text((pad, 16), "DreamShipyard Sprint 3 — SHEET-RIG-01 (3.0mm Laser Mast Fittings) & Technical Rigging/Taper Blueprints", fill=(242, 224, 190), font=load_font(29))
draw.text((pad, 54), f"SHEET-RIG-01: 300×200×3.0mm ({len(sh['parts'])} parts, {sh['util']:.1f}% util, 0.12mm kerf)  |  True 1:1 Taper & Sail Templates  |  68-Pin Belaying Chart", fill=(164, 186, 206), font=load_font(17))

# Cell (0,0): Crisp high-res vector render of SHEET-RIG-01
ox, oy = pad, header_h + pad
scale = min(cell_w / sh["w"], cell_h / sh["h"])
bg = (252, 246, 236)
draw.rectangle([ox, oy, ox + cell_w, oy + cell_h], fill=bg, outline=(36, 76, 180), width=2)
def to_px(pt):
    return (ox + pt[0] * scale, oy + (sh["h"] - pt[1]) * scale)

cx0, cy0, cx1, cy1 = sh["cal"]
p_tl, p_br = to_px((cx0, cy1)), to_px((cx1, cy0))
draw.rectangle([p_tl[0], p_tl[1], p_br[0], p_br[1]], outline=(0, 58, 220), width=2)
draw.text((p_tl[0] + 18, p_tl[1] + 20), "CAL 100.0 x 20.0 mm", fill=(0, 58, 220), font=load_font(15))

font_lbl = load_font(11)
for pt in sh["parts"]:
    outer = [to_px(p) for p in pt["outer"]]
    draw.polygon(outer, fill=(235, 208, 174), outline=(215, 22, 22))
    draw.line(outer + [outer[0]], fill=(215, 22, 22), width=2)
    for hole in pt["inners"]:
        hp = [to_px(p) for p in hole]
        draw.polygon(hp, fill=bg, outline=(215, 22, 22))
        draw.line(hp + [hp[0]], fill=(215, 22, 22), width=2)
    for el in pt["engraves"]:
        if len(el) >= 2:
            draw.line([to_px(p) for p in el], fill=(20, 70, 212), width=1)
    if pt["labels"]:
        lb = pt["labels"][0]
        lx, ly = to_px((lb["x"], lb["y"]))
        draw.text((lx - 22, ly - 6), lb["t"][:13], fill=(15, 52, 190), font=font_lbl)

draw.rectangle([ox, oy + cell_h, ox + cell_w, oy + cell_h + cap_h], fill=(24, 29, 37))
draw.text((ox + 12, oy + cell_h + 10), f"SHEET-RIG-01  |  3.0mm Plywood (300×200mm)  |  {len(sh['parts'])} Fittings (Tops, Caps, Crosstrees, Channels, Fife Rails & Jigs)", fill=(238, 224, 198), font=load_font(17))

# Cells (0,1), (1,0), (1,1): Rasterized technical SVG plans
for idx, (png_p, title) in enumerate(panels[:3], start=1):
    r, c = divmod(idx, 2)
    x = pad + c * (cell_w + pad)
    y = header_h + pad + r * (cell_h + cap_h + pad)
    draw.rectangle([x, y, x + cell_w, y + cell_h], fill=(247, 243, 234), outline=(126, 98, 62), width=2)
    im = Image.open(png_p).convert("RGB")
    im.thumbnail((cell_w - 8, cell_h - 8), Image.Resampling.LANCZOS)
    img.paste(im, (x + (cell_w - im.width) // 2, y + (cell_h - im.height) // 2))
    draw.rectangle([x, y + cell_h, x + cell_w, y + cell_h + cap_h], fill=(24, 29, 37))
    draw.text((x + 12, y + cell_h + 10), title, fill=(238, 224, 198), font=load_font(18))

img.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path} ({canvas_w}x{canvas_h})")
"""
    try:
        print(_run_pillow_script(script, [tmp_json, json.dumps(panel_files), out_path]))
    finally:
        for p in [tmp_json] + [x[2] for x in svg_panels]:
            if os.path.exists(p):
                os.remove(p)
    return out_path


def render_sprint3_all(
    output_dir: str = RENDERS_SPRINT3_DIR,
    samples: int = 64,
    res_x: int = 1600,
    res_y: int = 900,
    device_mode: str = "cpu",
) -> list[str]:
    """Build Sprint 3 full-rigged scene, render all 4 Cycles views, and generate overview & sheet boards."""
    os.makedirs(output_dir, exist_ok=True)
    build_sprint3_scene(sail_mode="full", save_blend_path=DEFAULT_SPRINT3_BLEND)
    _configure_cycles(samples=samples, res_x=res_x, res_y=res_y, device_mode=device_mode)
    scene = bpy.context.scene

    rendered: list[str] = []
    for fname, cam_name, _, sail_mode in SPRINT3_SHOTS:
        cam = bpy.data.objects.get(cam_name)
        if cam is None:
            raise RuntimeError(f"Camera not found: {cam_name}")
        set_sprint3_sail_mode(sail_mode)
        scene.camera = cam
        out_path = os.path.join(output_dir, fname)
        scene.render.filepath = out_path
        print(f"Rendering {fname} using {cam_name} (sail_mode={sail_mode}) ...", flush=True)
        bpy.ops.render.render(write_still=True)
        rendered.append(out_path)

    set_sprint3_sail_mode("full")
    rendered.append(generate_sprint3_overview_sheet(output_dir))
    rendered.append(generate_rigging_sheet_preview(output_dir))
    return rendered


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render DreamShipyard Sprint 3 Cycles museum showcase views.")
    parser.add_argument("--out-dir", default=RENDERS_SPRINT3_DIR, help="Output directory")
    parser.add_argument("--samples", type=int, default=64, help="Cycles samples per view")
    parser.add_argument("--width", type=int, default=1600, help="Render width")
    parser.add_argument("--height", type=int, default=900, help="Render height")
    parser.add_argument("--device", choices=("cpu", "metal"), default="cpu", help="Cycles compute backend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    render_sprint3_all(
        output_dir=args.out_dir,
        samples=args.samples,
        res_x=args.width,
        res_y=args.height,
        device_mode=args.device,
    )
