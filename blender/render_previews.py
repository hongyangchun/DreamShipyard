"""
Headless Cycles showcase renderer & 2x2 annotated contact sheet builder for Sprint 0.

Renders 4 high-resolution (1600x900) museum showcase views using Cycles Metal GPU
(with CPU fallback) + OpenImageDenoise, then generates `renders/sprint0/sprint0_overview_sheet.png`.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys

import bpy

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from build_silhouette import DEFAULT_BLEND_PATH, build_scene
from ship_spec import RENDERS_SPRINT0_DIR

SHOTS = [
    (
        "01_hero_starboard_bow_3q.png",
        "Cam_01_HeroStarboardBow3Q",
        "01 | Hero Starboard Bow 3/4  (1:50 Obsidian Pearl)",
        False,
    ),
    (
        "02_port_stern_quarter_3q.png",
        "Cam_02_PortSternQuarter3Q",
        "02 | Port Stern Castle, Quarter Galleries & 3 Brass Lanterns",
        False,
    ),
    (
        "03_starboard_profile.png",
        "Cam_03_StarboardProfile",
        "03 | Orthographic Starboard Profile  (1040mm LOA / 760mm Hull / 840mm H)",
        False,
    ),
    (
        "04_deck_and_hull_closeup.png",
        "Cam_04_DeckAndHullCloseup",
        "04 | Elevated Deck, 28 Gunports, Helm & Charred-Oak Detail (Lower Sails Brailed)",
        True,
    ),
]


def _configure_cycles(samples: int, res_x: int, res_y: int, device_mode: str = "cpu") -> None:
    """Configure Cycles render engine (CPU default for reliable headless runs; optional Metal GPU)."""
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.02
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6

    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"

    use_gpu = False
    if device_mode == "metal":
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            prefs.compute_device_type = "METAL"
            prefs.get_devices()
            for dev in prefs.devices:
                if dev.type == "METAL":
                    dev.use = True
                    use_gpu = True
                else:
                    dev.use = False
        except Exception:
            use_gpu = False

    scene.cycles.device = "GPU" if use_gpu else "CPU"
    print(f"Cycles render backend: {scene.cycles.device} ({samples} samples, {res_x}x{res_y})", flush=True)


def _set_lower_sails_hidden(hidden: bool) -> None:
    """Temporarily hide lower course sails & jibs during deck detail closeup shot."""
    lower_prefixes = ("Sail_SPR-YARD-F1", "Sail_SPR-YARD-M1", "Sail_SAIL-FORE-STAYSAIL", "Sail_MizzenSpanker")
    for obj in bpy.data.objects:
        if any(obj.name.startswith(p) for p in lower_prefixes):
            obj.hide_render = hidden
            obj.hide_viewport = hidden


def _generate_contact_sheet(output_dir: str) -> str:
    """Stitch the 4 renders into an annotated 2x2 contact sheet using Pillow."""
    sheet_path = os.path.join(output_dir, "sprint0_overview_sheet.png")
    items = [(os.path.join(output_dir, fname), label) for fname, _, label, _ in SHOTS]

    script = r"""
import json, sys
from PIL import Image, ImageDraw, ImageFont

items = json.loads(sys.argv[1])
out_path = sys.argv[2]

cell_w, cell_h = 1280, 720
pad = 28
header_h = 84
caption_h = 44
canvas_w = pad * 3 + cell_w * 2
canvas_h = header_h + pad * 3 + (cell_h + caption_h) * 2

sheet = Image.new("RGB", (canvas_w, canvas_h), (20, 23, 29))
draw = ImageDraw.Draw(sheet)

def load_font(size):
    for p in (
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/SFNS.ttf",
        "/Library/Fonts/Arial.ttf",
    ):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()

font_title = load_font(34)
font_sub = load_font(20)
font_cap = load_font(22)

draw.text((pad, 18), "DreamShipyard — Obsidian Pearl (1:50 Scale) | Sprint 0 Proportion & Silhouette Review", fill=(238, 224, 195), font=font_title)
draw.text((pad, 58), "LOA 1040 mm  |  Hull 760 mm  |  Beam 215 mm  |  Height 840 mm  |  17 Bulkhead Stations  |  28 Dual-Deck Guns  |  3 Brass Stern Lanterns", fill=(168, 178, 192), font=font_sub)

for idx, (img_path, label) in enumerate(items):
    row, col = divmod(idx, 2)
    x = pad + col * (cell_w + pad)
    y = header_h + pad + row * (cell_h + caption_h + pad)
    im = Image.open(img_path).convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
    sheet.paste(im, (x, y))
    draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=(92, 82, 64), width=2)
    draw.rectangle([x, y + cell_h, x + cell_w - 1, y + cell_h + caption_h], fill=(30, 34, 42))
    draw.text((x + 16, y + cell_h + 10), label, fill=(232, 222, 200), font=font_cap)

sheet.save(out_path, "PNG", optimize=True)
print(f"Saved contact sheet: {out_path} ({canvas_w}x{canvas_h})")
"""
    import json

    candidates = [sys.executable, "/usr/bin/python3", "python3"]
    last_err = ""
    for py_bin in candidates:
        res = subprocess.run(
            [py_bin, "-c", script, json.dumps(items), sheet_path],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0:
            print(res.stdout.strip())
            return sheet_path
        last_err = res.stderr.strip()
    raise RuntimeError(f"Failed to generate contact sheet with Pillow: {last_err}")


def render_all_previews(
    output_dir: str = RENDERS_SPRINT0_DIR,
    samples: int = 72,
    res_x: int = 1600,
    res_y: int = 900,
    sail_mode: str = "full",
    device_mode: str = "cpu",
) -> list[str]:
    """Build scene from SSOT, render all 4 showcase views, and build 2x2 contact sheet."""
    os.makedirs(output_dir, exist_ok=True)
    build_scene(sail_mode=sail_mode, save_blend_path=DEFAULT_BLEND_PATH)
    _configure_cycles(samples=samples, res_x=res_x, res_y=res_y, device_mode=device_mode)

    scene = bpy.context.scene
    rendered: list[str] = []
    for fname, cam_name, _, hide_lower in SHOTS:
        cam = bpy.data.objects.get(cam_name)
        if cam is None:
            raise RuntimeError(f"Camera not found: {cam_name}")
        _set_lower_sails_hidden(hide_lower)
        scene.camera = cam
        out_path = os.path.join(output_dir, fname)
        scene.render.filepath = out_path
        print(f"Rendering {fname} using {cam_name} ...", flush=True)
        bpy.ops.render.render(write_still=True)
        rendered.append(out_path)

    _set_lower_sails_hidden(False)
    sheet = _generate_contact_sheet(output_dir)
    rendered.append(sheet)
    return rendered


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render DreamShipyard Sprint 0 showcase views.")
    parser.add_argument("--out-dir", default=RENDERS_SPRINT0_DIR, help="Output directory")
    parser.add_argument("--samples", type=int, default=72, help="Cycles samples per view")
    parser.add_argument("--width", type=int, default=1600, help="Render width")
    parser.add_argument("--height", type=int, default=900, help="Render height")
    parser.add_argument("--sails", choices=("full", "furled"), default="full", help="Sail presentation mode")
    parser.add_argument("--device", choices=("cpu", "metal"), default="cpu", help="Cycles compute backend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    render_all_previews(
        output_dir=args.out_dir,
        samples=args.samples,
        res_x=args.width,
        res_y=args.height,
        sail_mode=args.sails,
        device_mode=args.device,
    )
