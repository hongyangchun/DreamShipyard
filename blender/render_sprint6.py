"""
Headless Cycles Showcase & Blueprint Sheet Renderer for DreamShipyard Sprint 6 (Extension Pack B).

Produces 5 Cycles/composited visuals in `renders/sprint6/` (plus `05_web_paint_and_led_controls.png`
captured from the live WebGL2 workbench in Orca embedded browser):
  1. `01_paint_scheme_admiralty_wood.png` — Cycles 3/4 museum hero in Admiralty Natural Wood
  2. `02_paint_scheme_storm_battleworn.png` — Cycles dramatic 3/4 in Storm & Battleworn (wet sheen + warm lanterns)
  3. `03_led_night_lanterns_and_cutaway.png` — Cycles dusk/night 4-zone LED showcase w/ lifted cutaway deck
  4. `04_paint_and_led_blueprints_sheet.png` — High-res composite of rasterized Paint Swatch + LED Schematic SVGs
  5. `sprint6_overview_sheet.png` — Executive 4-panel comparison (Obsidian vs Admiralty vs Storm + Night 4-Zone LED)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile

import bpy

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from build_silhouette import _add_area_light, _add_camera
from build_sprint2_hull import set_sprint2_cutaway_mode
from build_sprint3_rigging import build_sprint3_scene, set_sprint3_sail_mode
from build_sprint5_sculpts import add_sprint5_to_scene
from build_sprint6_lighting import add_sprint6_lighting_to_scene, apply_cycles_paint_scheme
from hull_lines import HullLines
from mesh_utils import ensure_collection, link_object
from render_previews import _configure_cycles
from render_sprint1 import _run_pillow_script
from render_sprint3 import _rasterize_svg_to_png
from ship_spec import BLUEPRINTS_SPRINT6_DIR, RENDERS_SPRINT6_DIR, load_ship_spec, pt_mm_to_m


def _add_point_light(
    name: str,
    loc_m: tuple[float, float, float],
    energy: float,
    color: tuple[float, float, float],
    radius_m: float,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    ldata = bpy.data.lights.new(name=name, type="POINT")
    ldata.energy = energy
    ldata.color = color
    ldata.shadow_soft_size = radius_m
    obj = bpy.data.objects.new(name=name, object_data=ldata)
    obj.location = loc_m
    link_object(obj, col)
    return obj


def _set_world_color(rgba: tuple[float, float, float, float], strength: float) -> None:
    scene = bpy.context.scene
    if scene.world is None:
        scene.world = bpy.data.worlds.new("Sprint6World")
    nt = scene.world.node_tree
    for n in nt.nodes:
        if n.type == "BACKGROUND":
            n.inputs["Color"].default_value = rgba
            n.inputs["Strength"].default_value = strength


def _build_base_s6_scene(sail_mode: str = "full") -> tuple[dict, HullLines, bpy.types.Collection]:
    spec = load_ship_spec()
    hull = HullLines(spec)
    build_sprint3_scene(sail_mode=sail_mode, save_blend_path=None)
    add_sprint5_to_scene(spec, hull, captain_station="helm", hide_s2_figurehead_placeholder=True)
    add_sprint6_lighting_to_scene(spec, hull, replace_s2_binnacle_glow=True)
    set_sprint3_sail_mode(sail_mode)
    col = ensure_collection("Studio_Sprint6")
    return spec, hull, col


def _render_three_paint_schemes(out_dir: str, tmpdir: str, samples: int, device: str) -> str:
    """Render matching 3/4 hero views for Admiralty Natural, Storm Battleworn, and Obsidian reference."""
    spec, _, col = _build_base_s6_scene(sail_mode="full")
    cam_hero = _add_camera("Cam_S6_Hero3Q", (1.28, -1.46, 0.58), (0.04, 0.0, 0.37), col, lens_mm=39.0)
    scene = bpy.context.scene
    scene.camera = cam_hero
    _configure_cycles(samples=samples, res_x=1600, res_y=900, device_mode=device)

    # 0. Matching Obsidian Weathered hero into tmpdir for crisp 4-panel comparison sheet
    obs_tmp = os.path.join(tmpdir, "s6_00_obsidian_hero.png")
    apply_cycles_paint_scheme(spec, "obsidian_weathered", led_intensity_scale=1.15)
    _set_world_color((0.032, 0.042, 0.058, 1.0), 0.72)
    scene.view_settings.exposure = -0.18
    scene.render.filepath = obs_tmp
    print("Rendering Obsidian Weathered comparison reference ...", flush=True)
    bpy.ops.render.render(write_still=True)

    # 1. Shot 01: Admiralty Natural Wood (warm sunlit gallery museum lighting)
    apply_cycles_paint_scheme(spec, "admiralty_natural", led_intensity_scale=0.85)
    _set_world_color((0.085, 0.080, 0.072, 1.0), 0.95)
    adm_key = _add_area_light("S6_AdmWarmKey", (1.45, -1.65, 1.25), (0.05, 0.0, 0.28), 32.0, (1.0, 0.94, 0.84), 1.4, 1.1, col)
    scene.view_settings.exposure = -0.22
    scene.render.filepath = os.path.join(out_dir, "01_paint_scheme_admiralty_wood.png")
    print("Rendering 01_paint_scheme_admiralty_wood.png ...", flush=True)
    bpy.ops.render.render(write_still=True)
    bpy.data.objects.remove(adm_key, do_unlink=True)

    # 2. Shot 02: Storm & Battleworn (cool Atlantic squall rim + wet specular + boosted warm amber lanterns)
    apply_cycles_paint_scheme(spec, "storm_battleworn", led_intensity_scale=2.2)
    _set_world_color((0.014, 0.024, 0.044, 1.0), 0.48)
    for o in bpy.data.objects:
        if o.type == "LIGHT" and not o.name.startswith("S6_"):
            o.data.energy *= 0.45
    _add_area_light("S6_StormMoonRim", (-1.35, 1.50, 1.15), (0.0, 0.0, 0.30), 68.0, (0.58, 0.78, 1.0), 1.6, 1.0, col)
    _add_area_light("S6_StormWetKey", (1.25, -1.35, 0.92), (0.08, 0.0, 0.24), 26.0, (0.76, 0.86, 1.0), 1.2, 0.9, col)
    _add_point_light("S6_StormSternGlow", pt_mm_to_m(-438.0, -18.0, 290.0), 4.8, (1.0, 0.56, 0.16), 0.028, col)
    _add_point_light("S6_StormGalGlow", pt_mm_to_m(-390.0, -76.0, 206.0), 2.8, (1.0, 0.64, 0.22), 0.032, col)
    scene.view_settings.exposure = -0.10
    scene.render.filepath = os.path.join(out_dir, "02_paint_scheme_storm_battleworn.png")
    print("Rendering 02_paint_scheme_storm_battleworn.png ...", flush=True)
    bpy.ops.render.render(write_still=True)
    return obs_tmp


def _render_night_4zone_led_cutaway(out_dir: str, samples: int, device: str) -> None:
    """Render Shot 03: Dusk/night 4-zone warm LED showcase with cutaway deck lifted revealing glowing cannons."""
    spec, _, col = _build_base_s6_scene(sail_mode="furled")
    apply_cycles_paint_scheme(spec, "obsidian_weathered", led_intensity_scale=2.8)
    set_sprint2_cutaway_mode(lifted=True)

    # Dim default museum lights to atmospheric twilight so all 4 warm 2200K-2700K LED zones dominate!
    _set_world_color((0.008, 0.014, 0.028, 1.0), 0.26)
    for o in bpy.data.objects:
        if o.type == "LIGHT" and not o.name.startswith("S6_"):
            o.data.energy *= 0.18

    # Subtle cool moonlight rim to keep obsidian planking & rigging silhouette razor-crisp
    _add_area_light("S6_NightMoonRim", (0.55, 1.25, 1.05), (-0.15, 0.0, 0.22), 28.0, (0.55, 0.74, 1.0), 1.4, 0.9, col)
    _add_area_light("S6_NightSoftFill", (-0.85, -1.10, 0.85), (-0.16, 0.0, 0.18), 5.5, (0.68, 0.78, 0.95), 1.1, 0.8, col)

    # Real Cycles warm PointLights at ALL 4 SSOT LED Zones (Zone 1..4)!
    # Zone 1: 3 Stern Lanterns (2200K warm amber)
    _add_point_light("S6_LED_Z1_Center", pt_mm_to_m(-434.0, 0.0, 298.0), 3.6, (1.0, 0.56, 0.14), 0.016, col)
    _add_point_light("S6_LED_Z1_Port", pt_mm_to_m(-428.0, 28.0, 288.0), 2.4, (1.0, 0.56, 0.14), 0.014, col)
    _add_point_light("S6_LED_Z1_Stbd", pt_mm_to_m(-428.0, -28.0, 288.0), 2.4, (1.0, 0.56, 0.14), 0.014, col)
    # Zone 2: Stern & Quarter Gallery Windows (2700K warm white)
    _add_point_light("S6_LED_Z2_Transom", pt_mm_to_m(-412.0, -14.0, 206.0), 3.0, (1.0, 0.68, 0.28), 0.026, col)
    _add_point_light("S6_LED_Z2_QGalS", pt_mm_to_m(-348.0, -76.0, 208.0), 2.2, (1.0, 0.68, 0.28), 0.022, col)
    # Zone 3: Compass Binnacle Lamp (2200K warm amber illuminating Captain Jackdaw & Helm!)
    _add_point_light("S6_LED_Z3_Binnacle", pt_mm_to_m(-186.0, -2.0, 201.0), 1.35, (1.0, 0.58, 0.16), 0.010, col)
    # Zone 4: 2 Cutaway Lower Gun-Deck Beam Lanterns (2400K illuminating lower 24-pdr cannons!)
    _add_point_light("S6_LED_Z4_Fore", pt_mm_to_m(42.0, -8.0, 130.0), 2.8, (1.0, 0.62, 0.20), 0.014, col)
    _add_point_light("S6_LED_Z4_Aft", pt_mm_to_m(-44.0, -34.0, 129.0), 2.8, (1.0, 0.62, 0.20), 0.014, col)

    # Elevated aft-starboard 3/4 view framing ALL 4 glowing LED zones + lifted cutaway in one shot!
    cam_night = _add_camera("Cam_S6_Night4Zone", (-0.58, -0.56, 0.45), (-0.17, -0.02, 0.18), col, lens_mm=36.0)
    scene = bpy.context.scene
    scene.camera = cam_night
    scene.view_settings.exposure = -0.06
    _configure_cycles(samples=samples, res_x=1600, res_y=900, device_mode=device)
    scene.render.filepath = os.path.join(out_dir, "03_led_night_lanterns_and_cutaway.png")
    print("Rendering 03_led_night_lanterns_and_cutaway.png ...", flush=True)
    bpy.ops.render.render(write_still=True)


def generate_blueprints_composite_sheet(out_dir: str = RENDERS_SPRINT6_DIR) -> str:
    """Rasterize both Sprint 6 SVGs cleanly and compose `04_paint_and_led_blueprints_sheet.png` (1600x900)."""
    os.makedirs(out_dir, exist_ok=True)
    diag_dir = os.path.join(BLUEPRINTS_SPRINT6_DIR, "diagrams")
    paint_svg = os.path.join(diag_dir, "paint_swatch_and_weathering_map.svg")
    led_svg = os.path.join(diag_dir, "led_wiring_schematic.svg")

    with tempfile.TemporaryDirectory() as tmpdir:
        p_png = os.path.join(tmpdir, "paint_swatch.png")
        l_png = os.path.join(tmpdir, "led_wiring.png")
        if not _rasterize_svg_to_png(paint_svg, p_png, width_px=1600):
            raise RuntimeError(f"Failed to rasterize {paint_svg}")
        if not _rasterize_svg_to_png(led_svg, l_png, width_px=1600):
            raise RuntimeError(f"Failed to rasterize {led_svg}")

        out_path = os.path.join(out_dir, "04_paint_and_led_blueprints_sheet.png")
        compose = r"""
import sys
from PIL import Image, ImageDraw, ImageFont

p_png, l_png, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
canvas = Image.new("RGB", (1600, 900), (16, 20, 28))
draw = ImageDraw.Draw(canvas)

def load_font(sz):
    for fp in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(fp, sz)
        except Exception:
            pass
    return ImageFont.load_default()

draw.text((22, 14), "DreamShipyard Sprint 6 (Extension Pack B) | Museum Paint Swatch Matrix & 4-Zone 5V LED Schematic Blueprints", fill=(242, 224, 186), font=load_font(22))
draw.text((22, 46), "Left: blueprints/sprint6/diagrams/paint_swatch_and_weathering_map.svg (3 Schemes x 14 Slots)   |   Right: blueprints/sprint6/diagrams/led_wiring_schematic.svg (135.45 mA @ 5.0V)", fill=(166, 186, 208), font=load_font(14))

for idx, (src, title) in enumerate([(p_png, "Paint Swatch & Weathering Recipe Map (Obsidian / Admiralty / Storm)"), (l_png, "4-Zone 5V USB-C / Magnetic Reed Switch LED Circuit & Hull Conduit Plan")]):
    x0 = 20 + idx * 790
    y0 = 78
    pw, ph = 770, 770
    draw.rectangle([x0, y0, x0 + pw, y0 + ph], fill=(245, 239, 226), outline=(176, 140, 82), width=2)
    im = Image.open(src).convert("RGB")
    im.thumbnail((pw - 12, ph - 12), Image.Resampling.LANCZOS)
    canvas.paste(im, (x0 + (pw - im.width) // 2, y0 + (ph - im.height) // 2))
    draw.rectangle([x0, y0 + ph, x0 + pw, y0 + ph + 36], fill=(24, 30, 40))
    draw.text((x0 + 12, y0 + ph + 9), title, fill=(238, 222, 192), font=load_font(15))

canvas.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path}")
"""
        print(_run_pillow_script(compose, [p_png, l_png, out_path]))
        return out_path


def generate_sprint6_overview_sheet(obs_hero_path: str, out_dir: str = RENDERS_SPRINT6_DIR) -> str:
    """Stitch the 4-panel executive comparison sheet (Obsidian vs Admiralty vs Storm + Night 4-Zone LED)."""
    items = [
        (obs_hero_path, "01 | Obsidian Weathered (Default): Charred-Oak & India Ink (#1E1C1B), Weathered Teak & Charcoal Sails"),
        (os.path.join(out_dir, "01_paint_scheme_admiralty_wood.png"), "02 | Admiralty Natural Wood: Oiled Pearwood Hull, Dark Walnut Wales, Pale Holly Deck & Cream Linen Sails"),
        (os.path.join(out_dir, "02_paint_scheme_storm_battleworn.png"), "03 | Storm & Battleworn: Wet Tarred Rain Sheen (R=0.20–0.28), Salt Waterline & High-Contrast Lanterns"),
        (os.path.join(out_dir, "03_led_night_lanterns_and_cutaway.png"), "04 | 4-Zone 5V Warm LED Night Cutaway: 3 Stern Lanterns, 2-Tier Galleries, Binnacle & Gun-Deck Lamps (135.45mA)"),
    ]
    out_path = os.path.join(out_dir, "sprint6_overview_sheet.png")
    subtitle = (
        "Optional Museum Upgrade Pack B  |  3 Museum Paint Schemes (14 Canonical PBR Slots)  |  "
        "4-Zone 5V USB-C / Magnetic Reed Flicker LED Circuit (10 SMDs, 135.45 mA <= 180 mA, Max 0.045 W/Resistor)  |  Est. +¥242.00 RMB"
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
    for fp in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(fp, sz)
        except Exception:
            pass
    return ImageFont.load_default()

draw.text((pad, 16), "DreamShipyard — Obsidian Pearl (1:50) | Sprint 6 Extension Pack B: Painting & Weathering System + 4-Zone 5V Warm LEDs", fill=(242, 224, 190), font=load_font(28))
draw.text((pad, 55), subtitle, fill=(166, 186, 206), font=load_font(16))

for idx, (img_path, label) in enumerate(items):
    row, col = divmod(idx, 2)
    x = pad + col * (cell_w + pad)
    y = header_h + pad + row * (cell_h + caption_h + pad)
    im = Image.open(img_path).convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
    sheet.paste(im, (x, y))
    draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=(146, 114, 68), width=2)
    draw.rectangle([x, y + cell_h, x + cell_w - 1, y + cell_h + caption_h], fill=(24, 29, 37))
    draw.text((x + 14, y + cell_h + 10), label, fill=(238, 224, 198), font=load_font(17))

sheet.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path} ({canvas_w}x{canvas_h})")
"""
    print(_run_pillow_script(script, [json.dumps(items), out_path, subtitle]))
    return out_path


def render_sprint6_all(out_dir: str = RENDERS_SPRINT6_DIR, samples: int = 48, device: str = "metal") -> None:
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        obs_tmp = _render_three_paint_schemes(out_dir, tmpdir, samples=samples, device=device)
        _render_night_4zone_led_cutaway(out_dir, samples=samples, device=device)
        generate_blueprints_composite_sheet(out_dir)
        generate_sprint6_overview_sheet(obs_tmp, out_dir)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render DreamShipyard Sprint 6 Cycles showcases.")
    parser.add_argument("--out-dir", default=RENDERS_SPRINT6_DIR, help="Output directory")
    parser.add_argument("--samples", type=int, default=48, help="Cycles samples")
    parser.add_argument("--device", choices=("cpu", "metal"), default="metal", help="Cycles backend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    render_sprint6_all(out_dir=args.out_dir, samples=args.samples, device=args.device)
