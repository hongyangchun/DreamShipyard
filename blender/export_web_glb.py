"""
Headless Blender 5.3 Unified PBR GLB Exporter for DreamShipyard Sprint 4.

Assembles the complete Sprint 1 (Building Jig + Full 5mm Birch Skeleton) +
Sprint 2 (Double-Planked Hull, Cutaway Decks, Stern & 3 Glowing Brass Lanterns,
28 Dual-Deck Cannons, Deck Fittings, Walnut Cradle) + Sprint 3 (Masts/Spars,
Rigging Hardware, 341 Lines, AND BOTH Full & Furled Sail Collections) into a
single museum-grade glTF 2.0 binary (`web/public/models/obsidian_pearl.glb`).

Every exported mesh node carries validated glTF `extras` (`partId`, `stage`,
`category`, `bomId`, and optional flags) backed by `ship_catalog.json`.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import struct
import sys
import tempfile
import zlib
from typing import Any

import bmesh
import bpy

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from build_skeleton import extrude_part2d_to_object
from build_sprint3_rigging import build_sprint3_scene
from build_sprint5_sculpts import add_sprint5_to_scene
from build_sprint6_lighting import CYCLES_MAT_TO_SLOT, add_sprint6_lighting_to_scene
from build_sprint7_animations import add_sprint7_animations_to_scene
from export_web_catalog import DEFAULT_CATALOG_PATH
from hull_lines import HullLines
from mesh_utils import create_tapered_cylinder, ensure_collection
from ship_spec import PROJECT_DIR, load_ship_spec, mm_to_m, pt_mm_to_m
from skeleton_parts import build_all_sprint1_parts
from sprint6_paint_and_led import hex_to_linear_rgba

DEFAULT_GLB_PATH = os.path.join(PROJECT_DIR, "web", "public", "models", "obsidian_pearl.glb")
MAX_GLB_BYTES = 4 * 1024 * 1024  # Target <= 4.0 MiB raw Meshopt+WebP (<= 0.85 MiB Brotli wire transfer)


def _hash2(ix: int, iy: int, seed: int) -> float:
    n = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((n ^ (n >> 16)) & 0xFFFF) / 65535.0


def _smooth_noise(x: float, y: float, seed: int) -> float:
    ix, iy = int(math.floor(x)), int(math.floor(y))
    fx, fy = x - ix, y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix + 1, iy, seed)
    c = _hash2(ix, iy + 1, seed)
    d = _hash2(ix + 1, iy + 1, seed)
    return a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy


def _write_png_rgba(path: str, width: int, height: int, pixels_01: list[float]) -> None:
    """Write an 8-bit RGBA PNG using pure Python stdlib zlib (top-down row order)."""
    raw = bytearray()
    for y in range(height):
        raw.append(0)  # Filter type 0 (None)
        row_start = (height - 1 - y) * width * 4
        for x in range(width * 4):
            v = pixels_01[row_start + x]
            raw.append(max(0, min(255, int(round(v * 255.0)))))

    def chunk(tag: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(tag + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6)) + chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


def _make_packed_image(name: str, width: int, height: int, pixels: list[float], is_data: bool = False) -> bpy.types.Image:
    old = bpy.data.images.get(name)
    if old is not None:
        bpy.data.images.remove(old)
    with tempfile.TemporaryDirectory() as tmpdir:
        png_path = os.path.join(tmpdir, f"{name}.png")
        _write_png_rgba(png_path, width, height, pixels)
        img = bpy.data.images.load(png_path)
        img.name = name
        img.colorspace_settings.name = "Non-Color" if is_data else "sRGB"
        img.pack()
    return img


def _build_plank_textures(
    prefix: str,
    size: int,
    col_a: tuple[float, float, float],
    col_b: tuple[float, float, float],
    caulk: tuple[float, float, float],
    rows: int,
    cols_butt: int,
    caulk_px: int,
    seed: int,
    bump_strength: float = 0.65,
) -> tuple[bpy.types.Image, bpy.types.Image]:
    """Generate compact tileable wood-plank albedo + tangent-space normal map PNGs."""
    albedo = [0.0] * (size * size * 4)
    heights = [0.5] * (size * size)
    row_h = size / float(rows)
    col_w = size / float(cols_butt)

    for y in range(size):
        row_idx = int(y / row_h)
        y_in_row = y - row_idx * row_h
        is_h_seam = y_in_row < caulk_px
        butt_shift = (row_idx % 4) * (col_w * 0.25)
        for x in range(size):
            sx = (x + butt_shift) % size
            col_idx = int(sx / col_w)
            x_in_col = sx - col_idx * col_w
            is_v_seam = x_in_col < max(1, caulk_px)
            tone = _hash2(col_idx, row_idx, seed + 17)
            grain = (
                0.65 * _smooth_noise(x * 0.045, y * 0.42, seed)
                + 0.35 * _smooth_noise(x * 0.14, y * 1.15, seed + 5)
            )
            idx4 = (y * size + x) * 4
            if is_h_seam or is_v_seam:
                r, g, b = caulk
                h_val = 0.05
            else:
                mix = min(1.0, max(0.0, 0.30 * tone + 0.70 * grain))
                r = col_a[0] + (col_b[0] - col_a[0]) * mix
                g = col_a[1] + (col_b[1] - col_a[1]) * mix
                b = col_a[2] + (col_b[2] - col_a[2]) * mix
                h_val = 0.45 + 0.45 * grain
            albedo[idx4] = r
            albedo[idx4 + 1] = g
            albedo[idx4 + 2] = b
            albedo[idx4 + 3] = 1.0
            heights[y * size + x] = h_val

    normals = [0.0] * (size * size * 4)
    for y in range(size):
        ym, yp = (y - 1) % size, (y + 1) % size
        for x in range(size):
            xm, xp = (x - 1) % size, (x + 1) % size
            dx = (heights[y * size + xp] - heights[y * size + xm]) * bump_strength
            dy = (heights[yp * size + x] - heights[ym * size + x]) * bump_strength
            nx, ny, nz = -dx, -dy, 1.0
            inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
            idx4 = (y * size + x) * 4
            normals[idx4] = 0.5 + 0.5 * nx * inv
            normals[idx4 + 1] = 0.5 + 0.5 * ny * inv
            normals[idx4 + 2] = 0.5 + 0.5 * nz * inv
            normals[idx4 + 3] = 1.0

    img_col = _make_packed_image(f"Tex_{prefix}_Albedo", size, size, albedo, is_data=False)
    img_nrm = _make_packed_image(f"Tex_{prefix}_Normal", size, size, normals, is_data=True)
    return img_col, img_nrm


def _build_sail_textures(size: int = 256) -> tuple[bpy.types.Image, bpy.types.Image]:
    """Generate high-key neutral woven linen sailcloth detail map + normal map for tint-friendly PBR."""
    albedo = [0.0] * (size * size * 4)
    heights = [0.5] * (size * size)
    panel_w = size / 8.0
    for y in range(size):
        wy = math.sin(y * 1.45) * 0.5 + 0.5
        for x in range(size):
            wx = math.sin(x * 1.45) * 0.5 + 0.5
            weave = 0.5 * (wx + wy)
            seam_dist = x % panel_w
            is_seam = seam_dist < 1.8
            weather = _smooth_noise(x * 0.055, y * 0.055, 91)
            base = 0.78 + 0.16 * weather + 0.06 * weave
            if is_seam:
                base *= 0.58
            idx4 = (y * size + x) * 4
            albedo[idx4] = min(1.0, base)
            albedo[idx4 + 1] = min(1.0, base)
            albedo[idx4 + 2] = min(1.0, base)
            albedo[idx4 + 3] = 1.0
            heights[y * size + x] = 0.12 if is_seam else (0.45 + 0.35 * weave + 0.15 * weather)

    normals = [0.0] * (size * size * 4)
    for y in range(size):
        ym, yp = (y - 1) % size, (y + 1) % size
        for x in range(size):
            xm, xp = (x - 1) % size, (x + 1) % size
            dx = (heights[y * size + xp] - heights[y * size + xm]) * 0.55
            dy = (heights[yp * size + x] - heights[ym * size + x]) * 0.55
            inv = 1.0 / math.sqrt(dx * dx + dy * dy + 1.0)
            idx4 = (y * size + x) * 4
            normals[idx4] = 0.5 - 0.5 * dx * inv
            normals[idx4 + 1] = 0.5 - 0.5 * dy * inv
            normals[idx4 + 2] = 0.5 + 0.5 * inv
            normals[idx4 + 3] = 1.0

    return (
        _make_packed_image("Tex_Sail_Albedo", size, size, albedo, is_data=False),
        _make_packed_image("Tex_Sail_Normal", size, size, normals, is_data=True),
    )


def _build_ensign_textures(width: int = 256, height: int = 128) -> tuple[bpy.types.Image, bpy.types.Image]:
    """Generate 100% original Obsidian Pearl ensign texture (crossed cutlasses + compass rose + raven wings)."""
    albedo = [0.0] * (width * height * 4)
    heights = [0.5] * (width * height)

    for py in range(height):
        v = py / float(height - 1)
        wy = math.sin(py * 1.6) * 0.5 + 0.5
        for px in range(width):
            u = px / float(width - 1)
            wx = math.sin(px * 1.6) * 0.5 + 0.5
            weave = 0.5 * (wx + wy)
            weather = _smooth_noise(px * 0.06, py * 0.06, 137)

            # Deep weathered charcoal-linen base (high-contrast silver emblem on dark field)
            cloth = 0.22 + 0.08 * weather + 0.04 * weave
            # Double stitched hem border near perimeter
            edge = min(u, 1.0 - u, v * 0.65, (1.0 - v) * 0.65)
            is_border = 0.025 < edge < 0.040
            if is_border:
                cloth += 0.14

            # Centered emblem coordinates in normalized aspect-corrected space around (0.44, 0.50)
            cx = (u - 0.44) * 2.0
            cy = (v - 0.50) * 1.0
            r = math.hypot(cx, cy)
            ang = math.atan2(cy, cx)

            emblem = 0.0
            # 1. Twin crossed curved naval cutlasses (diagonal X blades + guards)
            for sgn in (-1.0, 1.0):
                # Rotate by +/- 36 deg
                ca, sa = math.cos(sgn * 0.62), math.sin(sgn * 0.62)
                rx = cx * ca - cy * sa
                ry = cx * sa + cy * ca
                # Gentle curved saber arc along rx in [-0.46, +0.46]
                curve = 0.055 * (rx * rx) - 0.012
                blade_w = 0.028 * max(0.0, 1.0 - max(0.0, (rx - 0.15) / 0.34))
                if -0.34 <= rx <= 0.44 and abs(ry - curve) <= blade_w:
                    emblem = max(emblem, 0.94)
                # Curved handguard & grip at rx in [-0.44, -0.30]
                if -0.36 <= rx <= -0.29 and abs(ry) <= 0.085:
                    emblem = max(emblem, 0.96)
                if -0.46 <= rx <= -0.33 and abs(ry) <= 0.022:
                    emblem = max(emblem, 0.90)

            # 2. Central 8-point mariner's compass rose & ring
            if 0.135 <= r <= 0.165:
                emblem = max(emblem, 0.92)
            star_4 = 0.23 * (0.28 + 0.72 * (abs(math.cos(2.0 * ang)) ** 3.2))
            star_diag = 0.17 * (0.28 + 0.72 * (abs(math.sin(2.0 * ang)) ** 3.5))
            if r <= max(star_4, star_diag):
                emblem = max(emblem, 0.98)
            if r <= 0.042:
                emblem = 0.18  # Dark obsidian pearl core inside compass rose!

            # 3. Swept stylized twin raven-wing chevrons flanking the compass rose
            ax = abs(cx)
            if 0.18 <= ax <= 0.56:
                t_w = (ax - 0.18) / 0.38
                wing_top = 0.08 + 0.18 * math.sin(t_w * math.pi * 0.85)
                wing_bot = wing_top - 0.095 * (1.0 - 0.65 * t_w)
                feather = 0.022 * math.sin(t_w * math.pi * 6.0)
                if (wing_bot + feather) <= cy <= wing_top:
                    emblem = max(emblem, 0.88)

            # Blend silver-bone weathered ink with dark linen cloth
            if emblem > 0.5:
                val = emblem * (0.86 + 0.14 * weather)
                h_val = 0.78 + 0.12 * weave
            else:
                val = cloth
                h_val = 0.40 + 0.25 * weave + 0.12 * weather

            idx4 = (py * width + px) * 4
            albedo[idx4] = min(1.0, val * 0.98)
            albedo[idx4 + 1] = min(1.0, val * 0.99)
            albedo[idx4 + 2] = min(1.0, val * 1.02)
            albedo[idx4 + 3] = 1.0
            heights[py * width + px] = h_val

    normals = [0.0] * (width * height * 4)
    for py in range(height):
        ym, yp = max(0, py - 1), min(height - 1, py + 1)
        for px in range(width):
            xm, xp = max(0, px - 1), min(width - 1, px + 1)
            dx = (heights[py * width + xp] - heights[py * width + xm]) * 0.55
            dy = (heights[yp * width + px] - heights[ym * width + px]) * 0.55
            inv = 1.0 / math.sqrt(dx * dx + dy * dy + 1.0)
            idx4 = (py * width + px) * 4
            normals[idx4] = 0.5 - 0.5 * dx * inv
            normals[idx4 + 1] = 0.5 - 0.5 * dy * inv
            normals[idx4 + 2] = 0.5 + 0.5 * inv
            normals[idx4 + 3] = 1.0

    return (
        _make_packed_image("Tex_Ensign_Albedo", width, height, albedo, is_data=False),
        _make_packed_image("Tex_Ensign_Normal", width, height, normals, is_data=True),
    )


def _configure_gltf_pbr_mat(
    mat: bpy.types.Material,
    base_color: tuple[float, float, float, float],
    roughness: float,
    metallic: float = 0.0,
    albedo_img: bpy.types.Image | None = None,
    normal_img: bpy.types.Image | None = None,
    uv_scale: tuple[float, float] = (1.0, 1.0),
    normal_strength: float = 0.55,
    emission_color: tuple[float, float, float, float] | None = None,
    emission_strength: float = 0.0,
    multiply_base_color: bool = False,
) -> None:
    """Rewrite a Blender material into a clean glTF 2.0-native Principled BSDF graph."""
    if mat.node_tree is None:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic

    if emission_color is not None and emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = emission_color
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    vec_out = None
    if albedo_img is not None or normal_img is not None:
        tc = nt.nodes.new("ShaderNodeTexCoord")
        tc.location = (-720, 0)
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.location = (-520, 0)
        mp.inputs["Scale"].default_value = (uv_scale[0], uv_scale[1], 1.0)
        nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])
        vec_out = mp.outputs["Vector"]

    if albedo_img is not None and vec_out is not None:
        tex_c = nt.nodes.new("ShaderNodeTexImage")
        tex_c.location = (-260, 160)
        tex_c.image = albedo_img
        nt.links.new(vec_out, tex_c.inputs["Vector"])
        if multiply_base_color:
            mul = nt.nodes.new("ShaderNodeMix")
            mul.data_type = "RGBA"
            mul.blend_type = "MULTIPLY"
            mul.location = (-20, 160)
            mul.inputs[0].default_value = 1.0
            mul.inputs[7].default_value = base_color
            nt.links.new(tex_c.outputs["Color"], mul.inputs[6])
            nt.links.new(mul.outputs[2], bsdf.inputs["Base Color"])
        else:
            nt.links.new(tex_c.outputs["Color"], bsdf.inputs["Base Color"])

    if normal_img is not None and vec_out is not None:
        tex_n = nt.nodes.new("ShaderNodeTexImage")
        tex_n.location = (-220, -140)
        tex_n.image = normal_img
        nt.links.new(vec_out, tex_n.inputs["Vector"])
        nrm = nt.nodes.new("ShaderNodeNormalMap")
        nrm.location = (20, -140)
        nrm.inputs["Strength"].default_value = normal_strength
        nt.links.new(tex_n.outputs["Color"], nrm.inputs["Color"])
        nt.links.new(nrm.outputs["Normal"], bsdf.inputs["Normal"])


def _convert_all_materials_for_gltf(spec: dict[str, Any]) -> None:
    """Convert procedural Cycles materials into glTF PBR with tint-friendly wood/sail detail maps."""
    # High-key neutral detail maps (caulk seams dark, plank body ~0.78..0.98) so WebGL2 can tint all 3 paint schemes cleanly!
    oak_c, oak_n = _build_plank_textures("CharredOak", 256, (0.76, 0.74, 0.72), (0.98, 0.96, 0.94), (0.28, 0.27, 0.26), rows=14, cols_butt=2, caulk_px=2, seed=11, bump_strength=0.95)
    teak_c, teak_n = _build_plank_textures("TeakDeck", 256, (0.80, 0.78, 0.76), (0.98, 0.96, 0.94), (0.22, 0.20, 0.19), rows=16, cols_butt=2, caulk_px=2, seed=23, bump_strength=0.80)
    birch_c, birch_n = _build_plank_textures("BirchPly", 128, (0.74, 0.59, 0.40), (0.88, 0.75, 0.55), (0.68, 0.54, 0.36), rows=2, cols_butt=1, caulk_px=0, seed=37, bump_strength=0.35)
    bass_c, _ = _build_plank_textures("BassPly", 128, (0.58, 0.44, 0.28), (0.72, 0.57, 0.38), (0.50, 0.38, 0.24), rows=2, cols_butt=1, caulk_px=0, seed=41, bump_strength=0.28)
    edge_c, _ = _build_plank_textures("LaserEdge", 64, (0.28, 0.17, 0.09), (0.52, 0.34, 0.18), (0.16, 0.09, 0.05), rows=6, cols_butt=1, caulk_px=1, seed=53, bump_strength=0.22)
    spar_c, spar_n = _build_plank_textures("SparWood", 128, (0.80, 0.78, 0.76), (0.98, 0.96, 0.94), (0.66, 0.64, 0.62), rows=2, cols_butt=1, caulk_px=0, seed=67, bump_strength=0.35)
    sail_c, sail_n = _build_sail_textures(256)
    ensign_c, ensign_n = _build_ensign_textures(256, 128)

    obs = spec["sprint6PaintingAndLighting"]["paintSchemes"]["obsidian_weathered"]["materialSlots"]
    c_slot = lambda k: hex_to_linear_rgba(str(obs[k]["baseColorHex"]), 1.0)

    presets: dict[str, dict[str, Any]] = {
        "Mat_S2_CharredOakHull": dict(base_color=c_slot("hull_outer"), roughness=0.56, metallic=0.02, albedo_img=oak_c, normal_img=oak_n, uv_scale=(3.5, 4.0), normal_strength=0.72, multiply_base_color=True),
        "Mat_S2_WalnutWale": dict(base_color=c_slot("wales_trim"), roughness=0.44, metallic=0.02, albedo_img=oak_c, normal_img=oak_n, uv_scale=(4.0, 2.0), normal_strength=0.58, multiply_base_color=True),
        "Mat_CharredOak": dict(base_color=c_slot("hull_outer"), roughness=0.56, metallic=0.02, albedo_img=oak_c, normal_img=oak_n, uv_scale=(3.0, 3.0), normal_strength=0.62, multiply_base_color=True),
        "Mat_CharredOakTrim": dict(base_color=c_slot("wales_trim"), roughness=0.44, metallic=0.02, albedo_img=oak_c, normal_img=oak_n, uv_scale=(2.5, 2.5), normal_strength=0.48, multiply_base_color=True),
        "Mat_S2_TeakDeck": dict(base_color=c_slot("deck_planks"), roughness=0.50, albedo_img=teak_c, normal_img=teak_n, uv_scale=(3.5, 16.0), normal_strength=0.68, multiply_base_color=True),
        "Mat_S2_CarriageOak": dict(base_color=c_slot("bulwark_inner"), roughness=0.52, normal_img=spar_n, uv_scale=(3.0, 3.0), normal_strength=0.30),
        "Mat_S2_BeamOak": dict(base_color=c_slot("deck_planks"), roughness=0.50, normal_img=spar_n, uv_scale=(3.0, 3.0), normal_strength=0.30),
        "Mat_S2_InnerBulwark": dict(base_color=c_slot("bulwark_inner"), roughness=0.56),
        "Mat_S2_KeelRudder": dict(base_color=c_slot("keel_rudder"), roughness=0.54, metallic=0.02, albedo_img=oak_c, normal_img=oak_n, uv_scale=(3.0, 3.0), normal_strength=0.62, multiply_base_color=True),
        "Mat_S2_HempRope": dict(base_color=c_slot("running_rigging"), roughness=0.84),
        "Mat_S2_LedConduit": dict(base_color=(0.74, 0.28, 0.06, 1.0), roughness=0.38, emission_color=(0.9, 0.35, 0.08, 1.0), emission_strength=0.35),
        "Mat_Cradle": dict(base_color=c_slot("plinth"), roughness=0.38, metallic=0.02, normal_img=spar_n, uv_scale=(2.0, 2.0), normal_strength=0.25),
        "Mat_BirchFace5mm": dict(base_color=(0.56, 0.42, 0.25, 1.0), roughness=0.48, albedo_img=birch_c, normal_img=birch_n, uv_scale=(2.5, 2.5), normal_strength=0.30),
        "Mat_SubDeckFace3mm": dict(base_color=(0.48, 0.35, 0.20, 1.0), roughness=0.50, albedo_img=birch_c, uv_scale=(2.5, 2.5)),
        "Mat_BasswoodFace3mm": dict(base_color=(0.40, 0.28, 0.16, 1.0), roughness=0.54, albedo_img=bass_c, uv_scale=(2.5, 2.5)),
        "Mat_BirchEdge_YZ": dict(base_color=(0.24, 0.14, 0.07, 1.0), roughness=0.68, albedo_img=edge_c, uv_scale=(4.0, 4.0)),
        "Mat_BirchEdge_XZ": dict(base_color=(0.24, 0.14, 0.07, 1.0), roughness=0.68, albedo_img=edge_c, uv_scale=(4.0, 4.0)),
        "Mat_BasswoodEdge_XY": dict(base_color=(0.20, 0.12, 0.06, 1.0), roughness=0.70, albedo_img=edge_c, uv_scale=(4.0, 4.0)),
        "Mat_BasswoodEdge_YZ": dict(base_color=(0.20, 0.12, 0.06, 1.0), roughness=0.70, albedo_img=edge_c, uv_scale=(4.0, 4.0)),
        "Mat_BasswoodEdge_XZ": dict(base_color=(0.20, 0.12, 0.06, 1.0), roughness=0.70, albedo_img=edge_c, uv_scale=(4.0, 4.0)),
        "Mat_AntiqueBrass": dict(base_color=c_slot("brass_pe"), roughness=0.30, metallic=0.90),
        "Mat_ScarfBrassPin": dict(base_color=(0.78, 0.56, 0.22, 1.0), roughness=0.26, metallic=0.92),
        "Mat_CannonMetal": dict(base_color=c_slot("iron_guns"), roughness=0.38, metallic=0.82),
        "Mat_DarkRecess": dict(base_color=(0.012, 0.011, 0.011, 1.0), roughness=0.92),
        "Mat_LanternGlow": dict(base_color=(1.0, 0.76, 0.36, 1.0), roughness=0.22, emission_color=(1.0, 0.62, 0.19, 1.0), emission_strength=3.6),
        "Mat_GalleryGlow": dict(base_color=(0.98, 0.76, 0.40, 1.0), roughness=0.28, emission_color=(1.0, 0.72, 0.36, 1.0), emission_strength=1.85),
        "Mat_S6_LedZone03": dict(base_color=(1.0, 0.74, 0.34, 1.0), roughness=0.22, emission_color=(1.0, 0.63, 0.21, 1.0), emission_strength=3.4),
        "Mat_S6_LedZone04": dict(base_color=(1.0, 0.76, 0.38, 1.0), roughness=0.22, emission_color=(1.0, 0.67, 0.27, 1.0), emission_strength=3.6),
        "Mat_S3_SparWood": dict(base_color=c_slot("spars"), roughness=0.48, albedo_img=spar_c, normal_img=spar_n, uv_scale=(3.0, 3.0), normal_strength=0.35, multiply_base_color=True),
        "Mat_S3_BlockWood": dict(base_color=c_slot("spars"), roughness=0.50),
        "Mat_S3_StandingRope": dict(base_color=c_slot("rigging"), roughness=0.84),
        "Mat_S3_RunningRope": dict(base_color=c_slot("running_rigging"), roughness=0.84),
        "Mat_S3_BlackIron": dict(base_color=c_slot("iron_guns"), roughness=0.38, metallic=0.84),
        "Mat_S3_BlackLinenSail": dict(base_color=c_slot("sails"), roughness=0.88, albedo_img=sail_c, normal_img=sail_n, uv_scale=(1.0, 1.0), normal_strength=0.58, multiply_base_color=True),
        "Mat_S7_BlackEnsign": dict(base_color=(0.88, 0.90, 0.94, 1.0), roughness=0.84, albedo_img=ensign_c, normal_img=ensign_n, uv_scale=(1.0, 1.0), normal_strength=0.52, multiply_base_color=True),
        "Mat_S5_CapCoat": dict(base_color=c_slot("captain_coat"), roughness=0.72),
        "Mat_S5_CapLeather": dict(base_color=(0.14, 0.078, 0.042, 1.0), roughness=0.46),
        "Mat_S5_CapBandana": dict(base_color=c_slot("captain_accent"), roughness=0.68),
        "Mat_S5_CapShirt": dict(base_color=(0.74, 0.66, 0.54, 1.0), roughness=0.80),
        "Mat_S5_CapSkin": dict(base_color=(0.56, 0.36, 0.24, 1.0), roughness=0.52),
        "Mat_S5_CapHair": dict(base_color=(0.055, 0.038, 0.028, 1.0), roughness=0.68),
        "Mat_S5_MonkeyFur": dict(base_color=(0.24, 0.14, 0.072, 1.0), roughness=0.72),
        "Mat_S5_CarvedEbony": dict(base_color=c_slot("sculpt_relief"), roughness=0.38, metallic=0.24),
        "Mat_S5_BarrelOak": dict(base_color=c_slot("deck_planks"), roughness=0.54, normal_img=spar_n, uv_scale=(3.0, 3.0), normal_strength=0.28),
        "Mat_S5_BoatHull": dict(base_color=c_slot("hull_outer"), roughness=0.48, normal_img=spar_n, uv_scale=(3.0, 3.0), normal_strength=0.32),
        "Mat_S5_BoatTrim": dict(base_color=c_slot("deck_planks"), roughness=0.46),
    }
    led_mat_zone = {
        "Mat_LanternGlow": "LED-ZONE-01",
        "Mat_GalleryGlow": "LED-ZONE-02",
        "Mat_S6_LedZone03": "LED-ZONE-03",
        "Mat_S6_LedZone04": "LED-ZONE-04",
    }
    # Ensure dedicated Mat_S2_KeelRudder material for keel/stem/rudder & Mat_S5_CarvedEbony for S2 figurehead placeholder
    keel_mat = bpy.data.materials.get("Mat_S2_KeelRudder") or bpy.data.materials.new("Mat_S2_KeelRudder")
    for obj_name in ("Hull_KeelAndStem", "Hull_Rudder", "HULL-RUDDER"):
        kobj = bpy.data.objects.get(obj_name)
        if kobj is not None and isinstance(kobj.data, bpy.types.Mesh):
            kobj.data.materials.clear()
            kobj.data.materials.append(keel_mat)
    carved_mat = bpy.data.materials.get("Mat_S5_CarvedEbony")
    fh_obj = bpy.data.objects.get("Hull_Figurehead")
    if carved_mat is not None and fh_obj is not None and isinstance(fh_obj.data, bpy.types.Mesh):
        fh_obj.data.materials.clear()
        fh_obj.data.materials.append(carved_mat)

    for mat in bpy.data.materials:
        cfg = presets.get(mat.name)
        if cfg is not None:
            _configure_gltf_pbr_mat(mat, **cfg)
        if mat.name in CYCLES_MAT_TO_SLOT:
            mat["materialSlot"] = CYCLES_MAT_TO_SLOT[mat.name]
        elif mat.name == "Mat_S7_BlackEnsign":
            mat["materialSlot"] = "sails"
        if mat.name in led_mat_zone:
            mat["ledZone"] = led_mat_zone[mat.name]


def _mat_uses_texture(mat: bpy.types.Material | None) -> bool:
    if mat is None or mat.node_tree is None:
        return False
    return any(n.type == "TEX_IMAGE" and n.image is not None for n in mat.node_tree.nodes)


def _optimize_mesh_for_web_glb(obj: bpy.types.Object, extras: dict[str, Any]) -> None:
    """Optimize UVs and vertex sharing for Meshopt+Brotli without altering physical geometry."""
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh):
        return

    needs_uv = any(_mat_uses_texture(m) for m in mesh.materials) or extras.get("animRole") in ("ensign", "sail")
    if not needs_uv:
        while mesh.uv_layers:
            mesh.uv_layers.remove(mesh.uv_layers[0])
    elif not mesh.uv_layers:
        bm = bmesh.new()
        bm.from_mesh(mesh)
        uv_layer = bm.loops.layers.uv.new("UVMap")
        if bm.verts:
            xs = [v.co.x for v in bm.verts]
            ys = [v.co.y for v in bm.verts]
            zs = [v.co.z for v in bm.verts]
            dx, dy, dz = max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs)
        else:
            dx = dy = dz = 1.0
        is_deck = obj.name.startswith(("DK-", "S1_DK-")) or (dz <= min(dx, dy) * 0.35)
        is_yz_panel = not is_deck and (dx <= min(dy, dz) * 0.35)
        for face in bm.faces:
            for loop in face.loops:
                co = loop.vert.co
                if is_deck:
                    loop[uv_layer].uv = (co.x * 2.5, co.y * 2.5)
                elif is_yz_panel:
                    loop[uv_layer].uv = (co.y * 2.5, co.z * 2.5)
                else:
                    u = (co.x + 0.30 * abs(co.y) * math.tanh(co.x * 6.0)) * 2.5
                    loop[uv_layer].uv = (u, co.z * 2.5)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()

    # Smooth thin rounded cordage & deadeyes; smooth shallow camber (<30 deg) on decks/wales while keeping crisp corners
    if obj.name.startswith(("RIG-", "SAIL-FULL-BOLTROPES", "SAIL-FURLED-GASKETS", "ORD-BREECHING", "FIT-ANCHOR-TACKLE", "DE-DEADEYES")):
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
        mesh.update()
    elif obj.name.startswith(("S1_DK-SUB-", "DK-PLK-", "WALE-")):
        bm = bmesh.new()
        bm.from_mesh(mesh)
        thresh = math.radians(30.0)
        for f in bm.faces:
            f.smooth = True
        for e in bm.edges:
            e.smooth = not (len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()


def _add_sprint1_full_stage_meshes(spec: dict[str, Any], hull: HullLines) -> None:
    """Append Sprint 1 Building Jig (Stage 0) and untrimmed 5mm Birch Skeleton (Stage 1) meshes."""
    mats = {m.name: m for m in bpy.data.materials}
    parts = build_all_sprint1_parts(spec)
    decks_by_id = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    deck_ded = float(spec["sprint1Fabrication"]["tolerancesMm"]["deckTotalDeductionMm"])

    col_jig = ensure_collection("Stage0_BuildingJig")
    col_s1 = ensure_collection("Stage1_FullSkeleton")

    for part in parts:
        col = col_jig if part.category == "jig" else col_s1
        if abs(part.thickness_mm - 5.0) < 0.05:
            m_face = mats["Mat_BirchFace5mm"]
            m_edge = mats["Mat_BirchEdge_YZ"] if part.assembly_plane == "YZ" else mats["Mat_BirchEdge_XZ"]
        elif part.category == "subdeck":
            m_face = mats["Mat_SubDeckFace3mm"]
            m_edge = mats["Mat_BasswoodEdge_XY"]
        else:
            m_face = mats["Mat_BasswoodFace3mm"]
            m_edge = mats.get(f"Mat_BasswoodEdge_{part.assembly_plane}", mats["Mat_BasswoodEdge_XY"])
        obj = extrude_part2d_to_object(part, col, m_face, m_edge, decks_by_id, hull, deck_ded)
        obj.name = f"S1_{part.part_id}"
        obj["part_id"] = part.part_id
        obj["part_ids"] = [part.part_id]
        obj["_is_stage01_source"] = True

    sc = spec["sprint1Fabrication"]["backboneScarfMm"]
    for idx, (px, pz) in enumerate(sc["pinHoleCoordsXZ"], start=1):
        pin = create_tapered_cylinder(
            f"S1_Pin_Scarf_{idx:02d}",
            pt_mm_to_m(float(px), -8.5, float(pz)),
            pt_mm_to_m(float(px), 8.5, float(pz)),
            mm_to_m(1.5),
            mm_to_m(1.5),
            col_s1,
            mats["Mat_ScarfBrassPin"],
            segments=10,
            smooth=True,
        )
        pin["part_id"] = "K-01A"
        pin["part_ids"] = ["K-01A"]
        pin["_is_stage01_source"] = True


def _resolve_object_contract(obj: bpy.types.Object, catalog_by_id: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Map every Blender ship mesh object to canonical glTF extras verified against ship_catalog.json."""
    name = obj.name
    col_names = {c.name for c in obj.users_collection}
    raw_part_id = str(obj.get("part_id", ""))
    raw_related = list(obj.get("part_ids", [])) if "part_ids" in obj else []

    # Override internal Sprint 2 trimmed skeleton ribs/frames to their true Sprint 1 canonical Part IDs!
    skel_rib_map = {
        "Skel_Rib_CutFore": "BH-07",
        "Skel_Rib_CutAft": "BH-10",
        "Skel_Rib_BH-08": "BH-08",
        "Skel_Rib_BH-09": "BH-09",
    }
    if name in skel_rib_map:
        pid = skel_rib_map[name]
    elif name.startswith("Skel_") and name[5:] in catalog_by_id:
        pid = name[5:]
    elif name == "Hull_DoublePlankedShell":
        pid = "PLK-2-UPPER"
    elif name == "STN-WIN-GLASS":
        pid = "STN-WIN-UP"
    elif name == "STN-WIN-MULLIONS":
        pid = "STN-WIN-LO"
    elif name == "SPR-MASTS-AND-YARDS":
        pid = "SPR-MAST-MAIN-LO"
    elif name == "SPR-TOPS-CHANNELS-FIFERAILS":
        pid = "SPR-TOP-MAIN"
    elif name == "SPR-FIFE-PINS-22-AND-TRUCKS":
        pid = "PIN-FIFE-M1"
    elif name.startswith("DE-DEADEYES"):
        pid = "DE-M01P-LO"
    elif name.startswith("BLK-BLOCKS"):
        pid = "BLK-HAL-SPR-YARD-M1"
    elif name == "RIG-STANDING-STAYS":
        pid = "RIG-ST-MAINSTAY"
    elif name == "RIG-STANDING-SHROUDS-RATLINES":
        pid = "RIG-ST-SHROUD-M01P"
    elif name == "RIG-STANDING-FOOTROPES":
        pid = "RIG-ST-FOOTROPE-SPR-YARD-M1-P"
    elif name == "RIG-STANDING-LANYARDS":
        pid = "RIG-ST-LANYARD-M01P"
    elif name == "RIG-RUNNING-ALL":
        pid = "RIG-RN-HAL-SPR-YARD-M1"
    elif name in ("SAIL-FULL-BOLTROPES-AND-TIES", "SAIL-FURLED-GASKETS"):
        pid = "SAIL-M1"
    elif raw_part_id in catalog_by_id:
        pid = raw_part_id
    elif name in catalog_by_id:
        pid = name
    else:
        raise RuntimeError(f"Unmapped Blender mesh object `{name}` (part_id=`{raw_part_id}`)")

    cat_entry = catalog_by_id[pid]
    stage = int(cat_entry["stage"])
    category = str(cat_entry["category"])
    extras: dict[str, Any] = {
        "partId": pid,
        "stage": stage,
        "category": category,
        "bomId": str(cat_entry["bomId"]),
    }

    if "Stage0_BuildingJig" in col_names:
        extras["stage"] = 0
        extras["maxStage"] = 1
        extras["isJig"] = True
    elif "Stage1_FullSkeleton" in col_names:
        extras["stage"] = 1
        extras["maxStage"] = 1
    elif "Sprint2_InternalSkeleton" in col_names:
        extras["stage"] = 2
        extras["category"] = "skeleton"
    elif "DisplayCradle" in col_names or pid == "FIT-CRADLE":
        extras["stage"] = 2
        extras["isDisplayPlinth"] = True
    elif pid == "DK-CUTAWAY-MAIN":
        extras["isCutaway"] = True
    elif "Sprint3_Sails_Full" in col_names:
        extras["stage"] = 7
        extras["category"] = "sails_full"
        extras["sailMode"] = "full"
    elif "Sprint3_Sails_Furled" in col_names:
        extras["stage"] = 7
        extras["category"] = "sails_furled"
        extras["sailMode"] = "furled"
    elif name == "SPR-MAST-IRONWORK":
        extras["stage"] = 5
        extras["category"] = "masts"
    elif name in ("Hull_Figurehead", "Hull_FigureheadBrassEmblem"):
        extras["replacedByUpgradePackA"] = True

    if "Sprint5_MicroSculpts" in col_names or cat_entry.get("isUpgradePackA"):
        extras["isUpgradePackA"] = True
        if pid == "FIG-CAPTAIN-JACKDAW":
            extras["isCaptain"] = True
        if pid == "PE-NAMEPLATE":
            extras["isDisplayPlinth"] = True
        if cat_entry.get("stlRef"):
            extras["stlRef"] = str(cat_entry["stlRef"])
        if cat_entry.get("peRef"):
            extras["peRef"] = str(cat_entry["peRef"])

    if "Sprint6_LedLighting" in col_names or cat_entry.get("isUpgradePackB"):
        extras["isUpgradePackB"] = True

    if "Sprint7_LivingAnimations" in col_names or cat_entry.get("isUpgradePackC"):
        extras["isUpgradePackC"] = True

    # Deterministic Sprint 7 animRole & physical pivot metadata for WebGL2 living ship engine
    _attach_sprint7_anim_extras(obj, extras, col_names)

    # Deterministic Sprint 6 semantic materialSlot & ledZone tags for live WebGL2 switching
    led_zone = _resolve_led_zone(obj)
    if led_zone:
        extras["ledZone"] = led_zone
    mat_slot = _resolve_material_slot(obj, pid, col_names)
    if mat_slot:
        extras["materialSlot"] = mat_slot

    valid_related = sorted({r for r in raw_related if r in catalog_by_id and r != pid})
    if valid_related:
        extras["relatedPartIds"] = valid_related
    return extras


def _attach_sprint7_anim_extras(obj: bpy.types.Object, extras: dict[str, Any], col_names: set[str]) -> None:
    """Attach explicit Sprint 7 `animRole` and physical pivot metadata to glTF node extras."""
    explicit_role = str(obj.get("anim_role", "") or "")
    if explicit_role:
        extras["animRole"] = explicit_role
    elif "Sprint3_Sails_Full" in col_names and obj.name.startswith("Full_SAIL-"):
        extras["animRole"] = "sail"
    elif extras.get("isCaptain"):
        extras["animRole"] = "captain"
    elif extras.get("isDisplayPlinth"):
        extras["animRole"] = "plinth"
    elif extras.get("isJig"):
        extras["animRole"] = "jig"

    if "anim_pivot_mm" in obj:
        extras["animPivotMm"] = [round(float(v), 3) for v in obj["anim_pivot_mm"]]
    if "anim_pivot_three_m" in obj:
        extras["animPivotThreeM"] = [round(float(v), 6) for v in obj["anim_pivot_three_m"]]
    if "anim_axis" in obj:
        extras["animAxis"] = str(obj["anim_axis"])
    if "gun_tag" in obj:
        extras["gunTag"] = str(obj["gun_tag"])
        extras["gunTier"] = str(obj.get("gun_tier", ""))
        extras["gunRippleIndex"] = int(obj.get("gun_ripple_index", 0))
    if "muzzle_pos_three_m" in obj:
        extras["muzzlePosThreeM"] = [round(float(v), 6) for v in obj["muzzle_pos_three_m"]]
    if "ensign_fly_mm" in obj:
        extras["ensignFlyMm"] = round(float(obj["ensign_fly_mm"]), 3)
        extras["ensignMount"] = str(obj.get("ensign_mount", ""))


def _resolve_led_zone(obj: bpy.types.Object) -> str | None:
    """Resolve canonical Sprint 6 LED zone ID (`LED-ZONE-01..04`) for emissive lighting meshes."""
    explicit = str(obj.get("led_zone", "") or "")
    if explicit:
        return explicit
    nm = obj.name
    if nm in ("STN-LANTERN-PORT-GLOW", "STN-LANTERN-CENTER-GLOW", "STN-LANTERN-STBD-GLOW"):
        return "LED-ZONE-01"
    if nm == "STN-WIN-GLASS":
        return "LED-ZONE-02"
    if nm in ("LED-BINNACLE-GLOW", "FIT-BINNACLE-GLOW"):
        return "LED-ZONE-03"
    if nm in ("LED-CUTAWAY-LANTERN-01", "LED-CUTAWAY-LANTERN-02"):
        return "LED-ZONE-04"
    return None


def _resolve_material_slot(obj: bpy.types.Object, pid: str, col_names: set[str]) -> str | None:
    """Resolve canonical Sprint 6 semantic material slot (15 SSOT slots) deterministically."""
    if col_names & {"Stage0_BuildingJig", "Stage1_FullSkeleton", "Sprint2_InternalSkeleton"}:
        return None
    explicit = str(obj.get("material_slot", "") or "")
    if explicit:
        return explicit
    nm = obj.name
    if nm in ("Hull_KeelAndStem", "Hull_Rudder", "HULL-RUDDER"):
        return "keel_rudder"
    if nm in ("FIT-RUDDER-PINTLES-BLADE",):
        return "brass_pe"
    if nm in ("FIT-HELM-WHEEL",):
        return "bulwark_inner"
    if nm in ("FLAG-BLACK-ENSIGN", "FLAG-STERN-ENSIGN"):
        return "sails"
    if nm == "FLAG-GAFF-HALYARD":
        return "running_rigging"
    if nm == "FIG-CAPTAIN-JACKDAW" or pid == "FIG-CAPTAIN-JACKDAW":
        return "captain_coat"
    if nm == "FIG-MONKEY-COMPANION" or pid == "FIG-MONKEY-COMPANION":
        return None
    if nm in ("FIT-CRADLE", "PE-NAMEPLATE"):
        return "brass_pe" if nm == "PE-NAMEPLATE" else "plinth"
    if nm.startswith(("SCULPT-", "Hull_Figurehead")) and "Brass" not in nm:
        return "sculpt_relief"
    # Running hemp cordage (running lines, lanyards, belaying coils, boltropes/gaskets, breeching, anchor tackle, deck coils)
    if nm in (
        "SAIL-FULL-BOLTROPES-AND-TIES",
        "SAIL-FURLED-GASKETS",
        "RIG-RUNNING-ALL",
        "RIG-STANDING-LANYARDS",
        "RIG-BELAYING-COILS",
        "ORD-BREECHING-28",
        "FIT-ANCHOR-TACKLE-P",
        "FIT-ANCHOR-TACKLE-S",
    ) or nm.startswith("PROP-ROPECOIL-"):
        return "running_rigging"
    if nm.startswith(("Full_SAIL-", "Furled_SAIL-", "SAIL-")):
        return "sails"
    if nm.startswith("RIG-"):
        return "rigging"
    if nm.startswith(("ORD-BARREL-", "FIT-ANCHOR-")) and "TACKLE" not in nm:
        return "iron_guns"
    if nm.startswith("ORD-CAR-"):
        return "bulwark_inner"
    # Fall back to primary Blender material mapping
    if obj.data and hasattr(obj.data, "materials") and obj.data.materials:
        mat0 = obj.data.materials[0]
        if mat0 is not None and mat0.name in CYCLES_MAT_TO_SLOT:
            return CYCLES_MAT_TO_SLOT[mat0.name]
    return None


def _cleanup_and_tag_scene(catalog_by_id: dict[str, dict[str, Any]]) -> dict[str, int]:
    """Strip studio/helper objects, unhide both sail modes, generate UVs, and write glTF extras."""
    for col_name in ("Sprint3_Sails_Full", "Sprint3_Sails_Furled"):
        col = bpy.data.collections.get(col_name)
        if col is not None:
            col.hide_viewport = False
            col.hide_render = False

    for obj in list(bpy.data.objects):
        if obj.type != "MESH" or obj.name.startswith("Studio_") or obj.name == "GhostHull":
            bpy.data.objects.remove(obj, do_unlink=True)

    mesh_count = 0
    tri_count = 0
    for obj in sorted(bpy.data.objects, key=lambda o: o.name):
        if obj.type != "MESH":
            continue
        obj.hide_viewport = False
        obj.hide_render = False

        extras = _resolve_object_contract(obj, catalog_by_id)
        _optimize_mesh_for_web_glb(obj, extras)
        for key in list(obj.keys()):
            if key != "_RNA_UI":
                del obj[key]
        for k, v in extras.items():
            obj[k] = v

        mesh_count += 1
        obj.data.calc_loop_triangles()
        tri_count += len(obj.data.loop_triangles)

    return {"meshCount": mesh_count, "triangleCount": tri_count}


def export_unified_glb(out_glb: str = DEFAULT_GLB_PATH) -> dict[str, Any]:
    """Build complete Sprint 1+2+3 scene, convert materials for glTF 2.0, and export GLB."""
    with open(DEFAULT_CATALOG_PATH, "r", encoding="utf-8") as fh:
        catalog = json.load(fh)
    catalog_by_id = {p["partId"]: p for p in catalog["parts"]}

    spec = load_ship_spec()
    hull = HullLines(spec)
    build_sprint3_scene(sail_mode="full", save_blend_path=None)
    _add_sprint1_full_stage_meshes(spec, hull)
    add_sprint5_to_scene(spec, hull, captain_station="helm", hide_s2_figurehead_placeholder=False)
    add_sprint6_lighting_to_scene(spec, hull, replace_s2_binnacle_glow=True)
    add_sprint7_animations_to_scene(spec, hull)
    _convert_all_materials_for_gltf(spec)
    stats = _cleanup_and_tag_scene(catalog_by_id)

    os.makedirs(os.path.dirname(os.path.abspath(out_glb)), exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=out_glb,
        export_format="GLB",
        export_yup=True,
        export_extras=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials="EXPORT",
        export_image_format="WEBP",
        export_image_quality=86,
        export_meshopt_compression_enable=True,
        export_meshopt_extension="EXT_meshopt_compression",
        export_cameras=False,
        export_lights=False,
        export_animations=False,
    )

    size_bytes = os.path.getsize(out_glb)
    size_mb = size_bytes / (1024 * 1024)
    if size_bytes > MAX_GLB_BYTES:
        raise RuntimeError(f"Exported GLB {size_mb:.2f} MiB exceeds target budget {MAX_GLB_BYTES / (1024 * 1024):.1f} MiB")

    # Quick GLB header sanity check
    with open(out_glb, "rb") as fh:
        magic, version, length = struct.unpack("<4sII", fh.read(12))
    if magic != b"glTF" or version != 2 or length != size_bytes:
        raise RuntimeError(f"Corrupt GLB header: magic={magic!r}, version={version}, length={length}")

    print(
        f"Exported {out_glb}: {size_mb:.2f} MiB ({stats['meshCount']} mesh nodes, "
        f"{stats['triangleCount']:,} triangles, glTF v{version})."
    )
    return {"glbPath": out_glb, "sizeBytes": size_bytes, **stats}


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Export DreamShipyard unified Sprint 4 WebGL2 GLB.")
    parser.add_argument("--out", default=DEFAULT_GLB_PATH, help="Output .glb path")
    parser.add_argument("--verify", action="store_true", help="Export to temp path or overwrite and verify bounds")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    if args.verify:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp_glb = os.path.join(tmpdir, "obsidian_pearl_verify.glb")
            export_unified_glb(out_glb=tmp_glb)
    else:
        export_unified_glb(out_glb=args.out)
