"""
Headless Cycles Museum Showcase & 12K Resin STL Catalog Renderer for DreamShipyard Sprint 5.

Renders 5 high-resolution (1600x900) visuals into `renders/sprint5/`:
  1. `01_captain_at_helm_closeup.png` — Macro showcase of 1:50 Captain Jackdaw (35.6mm) at the helm with monkey & rum barrels
  2. `02_figurehead_and_stern_sculpts.png` — Side-by-side macro of Baroque Winged-Maiden Figurehead & Stern Castle Relief Suite
  3. `03_jolly_boat_and_deck_props.png` — Close-up of 110mm clinker Jolly Boat on chocks, rum barrels, rope coils & shot garlands
  4. `04_resin_stl_and_pe_catalog.png` — Neutral 12K grey-resin studio render of ALL 6 binary STLs + PE-BRASS-01 brass fret preview
  5. `sprint5_overview_sheet.png` — Clean 2x2 annotated museum presentation board
"""
from __future__ import annotations

import argparse
import json
import os
import struct
import sys
import tempfile

import bmesh
import bpy

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from build_silhouette import _add_area_light, _add_camera, reset_scene
from build_sprint3_rigging import build_sprint3_scene, set_sprint3_sail_mode
from build_sprint5_sculpts import add_sprint5_to_scene, build_sprint5_materials
from hull_lines import HullLines
from mesh_utils import assign_material, ensure_collection, link_object, set_smooth
from render_previews import _configure_cycles
from render_sprint1 import _run_pillow_script
from render_sprint3 import _rasterize_svg_to_png
from ship_spec import BLUEPRINTS_SPRINT5_DIR, RENDERS_SPRINT5_DIR, load_ship_spec, pt_mm_to_m


def _load_binary_stl_object(stl_path: str, name: str, col: bpy.types.Collection, mat: bpy.types.Material) -> bpy.types.Object:
    """Import a binary 1:1 mm STL file directly into Blender (converted to meters) for true-to-file studio rendering."""
    with open(stl_path, "rb") as fh:
        raw = fh.read()
    tri_count = struct.unpack_from("<I", raw, 80)[0]
    bm = bmesh.new()
    vert_map: dict[tuple[float, float, float], bmesh.types.BMVert] = {}

    def get_v(pt_mm: tuple[float, float, float]) -> bmesh.types.BMVert:
        key = (round(pt_mm[0], 4), round(pt_mm[1], 4), round(pt_mm[2], 4))
        v = vert_map.get(key)
        if v is None:
            v = bm.verts.new(pt_mm_to_m(*key))
            vert_map[key] = v
        return v

    off = 84
    for _ in range(tri_count):
        vals = struct.unpack_from("<12fH", raw, off)
        off += 50
        va = get_v((vals[3], vals[4], vals[5]))
        vb = get_v((vals[6], vals[7], vals[8]))
        vc = get_v((vals[9], vals[10], vals[11]))
        if va != vb and vb != vc and vc != va:
            try:
                bm.faces.new((va, vb, vc))
            except ValueError:
                pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    set_smooth(mesh, True)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    link_object(obj, col)
    assign_material(obj, mat)
    return obj


def _render_ship_closeup_shots(out_dir: str, tmpdir: str, samples: int, device: str) -> None:
    """Build full Sprint 3 + Sprint 5 ship scene and render Shots 01, 02a/02b & 03."""
    spec = load_ship_spec()
    hull = HullLines(spec)
    build_sprint3_scene(sail_mode="furled", save_blend_path=None)
    add_sprint5_to_scene(spec, hull, captain_station="helm", hide_s2_figurehead_placeholder=True)
    set_sprint3_sail_mode("furled")

    col_cam = ensure_collection("Studio_Sprint5_Cams")
    # Subtle balanced museum macro accent lights (respecting inverse-square law so charred oak stays obsidian!)
    _add_area_light("S5_CapKey", (-0.06, -0.15, 0.32), (-0.172, 0.022, 0.195), 0.75, (1.0, 0.90, 0.76), 0.24, 0.20, col_cam)
    _add_area_light("S5_BoatKey", (0.14, -0.22, 0.34), (0.111, 0.0, 0.165), 1.15, (1.0, 0.92, 0.80), 0.32, 0.26, col_cam)
    _add_area_light("S5_BowSculptKey", (0.58, -0.22, 0.31), (0.440, 0.0, 0.214), 1.35, (1.0, 0.90, 0.76), 0.30, 0.24, col_cam)
    _add_area_light("S5_SternSculptKey", (-0.64, -0.24, 0.28), (-0.40, 0.0, 0.225), 1.85, (1.0, 0.88, 0.72), 0.34, 0.28, col_cam)

    # Shot 01: Captain Jackdaw at Helm + Spoked Wheel + Rum Barrels + Monkey!
    cam01 = _add_camera("Cam_S5_01_CaptainHelm", (-0.095, -0.068, 0.240), (-0.172, 0.022, 0.193), col_cam, lens_mm=56.0)
    # Shot 02a: Upgraded Baroque Winged-Maiden Figurehead cleanly below bowsprit cap (800x900)
    cam02a = _add_camera("Cam_S5_02a_Figurehead", (0.555, -0.140, 0.244), (0.440, 0.002, 0.214), col_cam, lens_mm=50.0)
    # Shot 02b: Baroque Stern Castle Caryatids + Kraken Crest + Q-Gallery Cupolas + 3 Glowing Lanterns (800x900)
    cam02b = _add_camera("Cam_S5_02b_SternReliefs", (-0.665, -0.165, 0.245), (-0.398, 0.0, 0.226), col_cam, lens_mm=50.0)
    # Shot 03: 110mm Clinker Jolly Boat on Chocks + Oars + Barrels + Rope Coils + Shot Garlands (unobstructed!)
    cam03 = _add_camera("Cam_S5_03_JollyBoatProps", (0.048, -0.145, 0.268), (0.112, 0.006, 0.162), col_cam, lens_mm=38.0)

    scene = bpy.context.scene
    scene.view_settings.exposure = -0.34

    # Render 01 & 03 at 1600x900
    _configure_cycles(samples=samples, res_x=1600, res_y=900, device_mode=device)
    for fname, cam in (
        ("01_captain_at_helm_closeup.png", cam01),
        ("03_jolly_boat_and_deck_props.png", cam03),
    ):
        scene.camera = cam
        scene.render.filepath = os.path.join(out_dir, fname)
        print(f"Rendering {fname} ...", flush=True)
        bpy.ops.render.render(write_still=True)

    # Render 02a & 02b at 800x900 and stitch into crisp 1600x900 split showcase
    _configure_cycles(samples=samples, res_x=800, res_y=900, device_mode=device)
    p2a = os.path.join(tmpdir, "s5_02a_fig.png")
    p2b = os.path.join(tmpdir, "s5_02b_stern.png")
    for out_p, cam in ((p2a, cam02a), (p2b, cam02b)):
        scene.camera = cam
        scene.render.filepath = out_p
        print(f"Rendering {os.path.basename(out_p)} ...", flush=True)
        bpy.ops.render.render(write_still=True)

    stitch_02 = r"""
import sys
from PIL import Image, ImageDraw, ImageFont

p_left, p_right, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
im_l = Image.open(p_left).convert("RGB").resize((800, 900), Image.Resampling.LANCZOS)
im_r = Image.open(p_right).convert("RGB").resize((800, 900), Image.Resampling.LANCZOS)
canvas = Image.new("RGB", (1600, 900), (14, 18, 24))
canvas.paste(im_l, (0, 0))
canvas.paste(im_r, (800, 0))
draw = ImageDraw.Draw(canvas)
draw.rectangle([798, 0, 802, 900], fill=(184, 144, 78))

def load_font(sz):
    for fp in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(fp, sz)
        except Exception:
            pass
    return ImageFont.load_default()

draw.rectangle([0, 852, 798, 900], fill=(16, 20, 28))
draw.rectangle([802, 852, 1600, 900], fill=(16, 20, 28))
draw.text((18, 864), "SCULPT-FIGUREHEAD | Baroque Winged-Maiden (4-Tier Wings + 5.15mm Stem Slot)", fill=(240, 220, 182), font=load_font(18))
draw.text((818, 864), "SCULPT-STERN-* | 2-Tier Caryatids, Kraken-Crest Frieze & Fluted Q-Gallery Cupolas", fill=(240, 220, 182), font=load_font(18))
canvas.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path}")
"""
    print(_run_pillow_script(stitch_02, [p2a, p2b, os.path.join(out_dir, "02_figurehead_and_stern_sculpts.png")]))


def _render_resin_stl_and_pe_catalog(out_dir: str, tmpdir: str, samples: int, device: str) -> None:
    """Render neutral 12K grey-resin studio showcase of ALL 6 binary STLs + PE-BRASS-01 fret preview."""
    reset_scene()
    mats = build_sprint5_materials()
    col = ensure_collection("Studio_ResinCatalog")

    scene = bpy.context.scene
    world = bpy.data.worlds.new("ResinCatalogWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.042, 0.048, 0.058, 1.0)
    bg.inputs["Strength"].default_value = 0.55
    nt.links.new(bg.outputs["Background"], nt.nodes.new("ShaderNodeOutputWorld").inputs["Surface"])

    # Clean matte neutral dark-slate plinth floor at Z = 0 so 12K grey resin sculpts pop crisply!
    bpy.ops.mesh.primitive_plane_add(size=4.0, location=(0.0, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "ResinStudio_Floor"
    link_object(floor, col)
    mat_fl = bpy.data.materials.new("Mat_ResinFloor")
    bsdf_f = mat_fl.node_tree.nodes["Principled BSDF"]
    bsdf_f.inputs["Base Color"].default_value = (0.026, 0.032, 0.042, 1.0)
    bsdf_f.inputs["Roughness"].default_value = 0.78
    assign_material(floor, mat_fl)

    # Load ALL 6 exported binary STLs directly from disk and arrange neatly on the 12K resin studio board!
    stl_dir = os.path.join(BLUEPRINTS_SPRINT5_DIR, "stl")
    placements = [
        ("FIG-CAPTAIN-JACKDAW_1to50_36mm.stl", (-0.115, -0.055, 0.0), (0.0, 0.0, -0.55), 1.65),
        ("FIG-MONKEY-COMPANION_1to50.stl", (-0.075, -0.068, 0.0), (0.0, 0.0, -0.45), 2.20),
        ("SCULPT-FIGUREHEAD_1to50.stl", (-0.015, 0.045, 0.0), (0.0, 0.0, -0.45), 1.0),
        ("SCULPT-STERN-RELIEF-SET_1to50.stl", (-0.135, 0.035, 0.0), (0.0, 0.0, 0.0), 0.72),
        ("PROP-DECK-LIFE-SET_1to50.stl", (0.055, 0.030, 0.0), (0.0, 0.0, 0.0), 0.95),
        ("BOAT-JOLLY-01_1to50_110mm.stl", (0.040, -0.068, 0.0), (0.0, 0.0, 0.18), 0.95),
    ]
    mat_resin = mats["Mat_S5_ResinGrey"]
    for fname, loc, rot, scale in placements:
        ob = _load_binary_stl_object(os.path.join(stl_dir, fname), f"STL_{fname}", col, mat_resin)
        # Center XY bbox before placing so turntable composition is super balanced
        xs = [v.co.x for v in ob.data.vertices]
        ys = [v.co.y for v in ob.data.vertices]
        zs = [v.co.z for v in ob.data.vertices]
        cx, cy, z0 = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys)), min(zs)
        for v in ob.data.vertices:
            v.co.x -= cx
            v.co.y -= cy
            v.co.z -= z0
        ob.data.update()
        ob.scale = (scale, scale, scale)
        ob.location = loc
        ob.rotation_euler = rot

    _add_area_light("Resin_Key", (0.35, -0.45, 0.52), (0.0, 0.0, 0.02), 18.0, (1.0, 0.96, 0.90), 0.60, 0.50, col)
    _add_area_light("Resin_Rim", (-0.40, 0.45, 0.45), (0.0, 0.0, 0.02), 24.0, (0.76, 0.88, 1.0), 0.75, 0.45, col)
    _add_area_light("Resin_Fill", (-0.30, -0.30, 0.35), (0.0, 0.0, 0.01), 6.0, (0.94, 0.96, 1.0), 0.55, 0.45, col)

    cam_cat = _add_camera("Cam_S5_04_ResinCatalog", (0.005, -0.325, 0.240), (-0.010, -0.008, 0.014), col, lens_mm=46.0)
    scene.camera = cam_cat
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = -0.22

    _configure_cycles(samples=samples, res_x=1040, res_y=900, device_mode=device)
    stl_png = os.path.join(tmpdir, "s5_04_stl_render.png")
    scene.render.filepath = stl_png
    print("Rendering 12K grey-resin STL studio turntable ...", flush=True)
    bpy.ops.render.render(write_still=True)

    # Rasterize PE-BRASS-01.svg and composite into crisp 1600x900 catalog plate
    pe_svg = os.path.join(BLUEPRINTS_SPRINT5_DIR, "photo_etch", "PE-BRASS-01.svg")
    pe_png = os.path.join(tmpdir, "s5_04_pe_brass.png")
    _rasterize_svg_to_png(pe_svg, pe_png, width_px=960)

    total_stl_mib = sum(
        os.path.getsize(os.path.join(stl_dir, fn))
        for fn, *_ in placements
        if os.path.exists(os.path.join(stl_dir, fn))
    ) / (1024 * 1024)

    compose_04 = r"""
import sys
from PIL import Image, ImageDraw, ImageFont

stl_p, pe_p, out_path, mib_txt = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
canvas = Image.new("RGB", (1600, 900), (15, 19, 26))
im_stl = Image.open(stl_p).convert("RGB").resize((1020, 840), Image.Resampling.LANCZOS)
canvas.paste(im_stl, (16, 48))

draw = ImageDraw.Draw(canvas)
def load_font(sz):
    for fp in ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/SFNS.ttf", "/Library/Fonts/Arial.ttf"):
        try:
            return ImageFont.truetype(fp, sz)
        except Exception:
            pass
    return ImageFont.load_default()

draw.text((20, 12), f"DreamShipyard Sprint 5 | 6 Watertight 12K Resin STLs ({mib_txt} MiB, 0 Floating/Non-Manifold) + PE-BRASS-01 (0.30mm Brass)", fill=(242, 222, 184), font=load_font(20))
draw.rectangle([16, 48, 1036, 888], outline=(146, 114, 68), width=2)

# Right panel: PE-BRASS-01 120x80mm preview + STL summary table
rx, rw = 1054, 530
draw.rectangle([rx, 48, rx + rw, 442], fill=(250, 246, 238), outline=(188, 146, 76), width=2)
im_pe = Image.open(pe_p).convert("RGB")
im_pe.thumbnail((rw - 16, 360), Image.Resampling.LANCZOS)
canvas.paste(im_pe, (rx + (rw - im_pe.width) // 2, 56 + (360 - im_pe.height) // 2))
draw.rectangle([rx, 412, rx + rw, 442], fill=(32, 27, 20))
draw.text((rx + 12, 418), "PE-BRASS-01 (120x80x0.30mm) | 83/83 Linked Brass Parts", fill=(242, 212, 144), font=load_font(15))

# Spec card below PE preview
draw.rectangle([rx, 458, rx + rw, 888], fill=(22, 28, 38), outline=(112, 92, 62), width=2)
draw.text((rx + 16, 472), "12K MSLA RESIN PRINT MANIFEST (0.03mm Layer)", fill=(238, 208, 144), font=load_font(17))
rows = [
    ("1. FIG-CAPTAIN-JACKDAW_1to50_36mm.stl", "H35.6mm (1 union) | dia 1.0x2.5mm pin socket"),
    ("2. FIG-MONKEY-COMPANION_1to50.stl", "H8.5mm (1 union) | seats atop PROP-BARREL-01"),
    ("3. SCULPT-FIGUREHEAD_1to50.stl", "L56mm (1 union) | exact 5.15mm K-02C slot"),
    ("4. SCULPT-STERN-RELIEF-SET_1to50.stl", "9 pcs (7 assemblies) | Caryatids, Crest, Cupolas"),
    ("5. PROP-DECK-LIFE-SET_1to50.stl", "20 pcs | 6 Barrels, 8 Coils, 6 Shot Garlands"),
    ("6. BOAT-JOLLY-01_1to50_110mm.stl", "110x36x18mm (7 pcs) | closed hull+rudder, 4 oars"),
    ("7. PE-BRASS-01.dxf / .svg (0.30mm)", "83/83 tabbed to brass runner grid + 100mm ruler"),
]
y_cur = 508
for title, desc in rows:
    draw.text((rx + 16, y_cur), title, fill=(235, 232, 224), font=load_font(14))
    draw.text((rx + 28, y_cur + 19), desc, fill=(154, 174, 198), font=load_font(13))
    y_cur += 51

draw.text((rx + 16, 862), "Optional Upgrade Pack A: 43 Part IDs | Est. ¥238.00 RMB", fill=(236, 198, 120), font=load_font(14))
canvas.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path}")
"""
    print(_run_pillow_script(compose_04, [stl_png, pe_png, os.path.join(out_dir, "04_resin_stl_and_pe_catalog.png"), f"{total_stl_mib:.2f}"]))


def generate_sprint5_overview_sheet(out_dir: str = RENDERS_SPRINT5_DIR) -> str:
    """Stitch the 4 Sprint 5 renders into a clean 2x2 annotated museum presentation board."""
    stl_dir = os.path.join(BLUEPRINTS_SPRINT5_DIR, "stl")
    total_stl_mib = sum(
        os.path.getsize(os.path.join(stl_dir, fn))
        for fn in os.listdir(stl_dir)
        if fn.endswith(".stl")
    ) / (1024 * 1024)
    items = [
        (os.path.join(out_dir, "01_captain_at_helm_closeup.png"), "01 | 1:50 Captain Jackdaw (35.6mm) at Helm Wheel, Rum Barrels & Ship's Monkey"),
        (os.path.join(out_dir, "02_figurehead_and_stern_sculpts.png"), "02 | Baroque Winged-Maiden Figurehead (5.15mm Slot) & Stern Castle Relief Suite"),
        (os.path.join(out_dir, "03_jolly_boat_and_deck_props.png"), "03 | 110mm Clinker Jolly Boat on Chocks (Clears Cutaway), Oars, Coils & Shot Garlands"),
        (os.path.join(out_dir, "04_resin_stl_and_pe_catalog.png"), f"04 | All 6 Watertight 12K Resin STLs ({total_stl_mib:.2f} MiB) & 0.30mm Brass Photo-Etch Fret (83/83 Linked)"),
    ]
    out_path = os.path.join(out_dir, "sprint5_overview_sheet.png")
    subtitle = (
        f"Optional Museum Upgrade Pack A  |  43 Part IDs (Base 965 + 43 = 1,008)  |  "
        f"6 Watertight 12K Resin STLs (0 Floating, 0 Non-Manifold, {total_stl_mib:.2f} MiB)  |  "
        f"PE-BRASS-01 (120x80x0.30mm, 83/83 Linked)  |  Est. +¥238.00 RMB"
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

draw.text((pad, 16), "DreamShipyard — Obsidian Pearl (1:50) | Sprint 5 Extension Pack A: Captain Sculpture, Micro-Carvings, Jolly Boat & Photo-Etch", fill=(242, 224, 190), font=load_font(28))
draw.text((pad, 55), subtitle, fill=(166, 186, 206), font=load_font(17))

for idx, (img_path, label) in enumerate(items):
    row, col = divmod(idx, 2)
    x = pad + col * (cell_w + pad)
    y = header_h + pad + row * (cell_h + caption_h + pad)
    im = Image.open(img_path).convert("RGB").resize((cell_w, cell_h), Image.Resampling.LANCZOS)
    sheet.paste(im, (x, y))
    draw.rectangle([x, y, x + cell_w - 1, y + cell_h - 1], outline=(146, 114, 68), width=2)
    draw.rectangle([x, y + cell_h, x + cell_w - 1, y + cell_h + caption_h], fill=(24, 29, 37))
    draw.text((x + 14, y + cell_h + 10), label, fill=(238, 224, 198), font=load_font(18))

sheet.save(out_path, "PNG", optimize=True)
print(f"Saved {out_path} ({canvas_w}x{canvas_h})")
"""
    print(_run_pillow_script(script, [json.dumps(items), out_path, subtitle]))
    return out_path


def render_sprint5_all(out_dir: str = RENDERS_SPRINT5_DIR, samples: int = 48, device: str = "cpu") -> None:
    os.makedirs(out_dir, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmpdir:
        _render_ship_closeup_shots(out_dir, tmpdir, samples=samples, device=device)
        _render_resin_stl_and_pe_catalog(out_dir, tmpdir, samples=samples, device=device)
    generate_sprint5_overview_sheet(out_dir)


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Render DreamShipyard Sprint 5 Cycles showcases.")
    parser.add_argument("--out-dir", default=RENDERS_SPRINT5_DIR, help="Output directory")
    parser.add_argument("--samples", type=int, default=48, help="Cycles samples")
    parser.add_argument("--device", choices=("cpu", "metal"), default="metal", help="Cycles backend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    render_sprint5_all(out_dir=args.out_dir, samples=args.samples, device=args.device)
