"""
Blender 5.3 Procedural Builder for DreamShipyard Sprint 5 (Extension Pack A):
  - `FIG-CAPTAIN-JACKDAW`: 1:50 Pirate Captain (exact 35.6mm height, 1.0x2.5mm brass pin socket, 3 stations)
  - `FIG-MONKEY-COMPANION`: 1:50 Ship's Capuchin Monkey (8.5mm seated on quarterdeck rum barrel)
  - `SCULPT-FIGUREHEAD`: Upgraded Baroque Winged-Maiden Figurehead w/ exact 5.15mm stem knee slot
  - `SCULPT-STERN-*`: Baroque Caryatid Pilasters, Kraken-Crest Frieze & Q-Gallery Cupolas/Finials
  - `PROP-*`: 6 Coopered Oak Rum Barrels, 8 Flat Flemish Rope Coils, 6 Triangular Shot Garlands
  - `BOAT-JOLLY-01`: 110x36x18mm Clinker Ship's Jolly Boat (wall >= 1.4mm, 7 ribs, 4 thwarts, 4 oars, 2 chocks)
  - `PE-NAMEPLATE`: Burnished 0.3mm Brass Plinth Nameplate mounted on walnut display cradle

Every generated mesh is 100% closed watertight manifold with outward normals and positive volume.
"""
from __future__ import annotations

import math
import os
import sys
from typing import Any

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from build_sprint2_ordnance import _tag_part_ids
from build_stern_and_deck import _transom_half_w_at_z, _transom_x_at_z
from hull_lines import HullLines
from materials import _new_material, _set_input
from mesh_utils import (
    append_box_bm,
    append_tube_along_points_bm,
    ensure_collection,
    link_object,
    set_smooth,
)
from ship_spec import deck_z_at_mm, lerp, load_ship_spec, mm_to_m, pt_mm_to_m


def _make_pbr_mat(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float = 0.55,
    metallic: float = 0.0,
    coat: float = 0.0,
) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat, _, bsdf = _new_material(name)
    bsdf.inputs["Base Color"].default_value = color
    _set_input(bsdf, "Roughness", roughness)
    _set_input(bsdf, "Metallic", metallic)
    if coat > 0.0:
        _set_input(bsdf, "Coat Weight", coat)
    return mat


def build_sprint5_materials() -> dict[str, bpy.types.Material]:
    """Build museum PBR materials for Captain Jackdaw, Monkey, Baroque Carvings, Props & Jolly Boat."""
    mats: dict[str, bpy.types.Material] = {m.name: m for m in bpy.data.materials}
    specs = {
        "Mat_S5_CapCoat": ((0.055, 0.062, 0.075, 1.0), 0.72, 0.0, 0.0),
        "Mat_S5_CapLeather": ((0.095, 0.052, 0.026, 1.0), 0.46, 0.0, 0.12),
        "Mat_S5_CapBandana": ((0.36, 0.035, 0.028, 1.0), 0.76, 0.0, 0.0),
        "Mat_S5_CapShirt": ((0.64, 0.56, 0.44, 1.0), 0.80, 0.0, 0.0),
        "Mat_S5_CapSkin": ((0.46, 0.27, 0.17, 1.0), 0.52, 0.0, 0.05),
        "Mat_S5_CapHair": ((0.035, 0.024, 0.018, 1.0), 0.68, 0.0, 0.0),
        "Mat_S5_MonkeyFur": ((0.18, 0.10, 0.048, 1.0), 0.74, 0.0, 0.0),
        "Mat_S5_CarvedEbony": ((0.045, 0.038, 0.032, 1.0), 0.36, 0.04, 0.18),
        "Mat_S5_BarrelOak": ((0.18, 0.105, 0.052, 1.0), 0.56, 0.0, 0.08),
        "Mat_S5_BoatHull": ((0.11, 0.062, 0.032, 1.0), 0.44, 0.0, 0.14),
        "Mat_S5_BoatTrim": ((0.24, 0.145, 0.075, 1.0), 0.46, 0.0, 0.10),
        "Mat_S5_ResinGrey": ((0.18, 0.195, 0.215, 1.0), 0.36, 0.0, 0.18),
    }
    for name, (col, rough, met, coat) in specs.items():
        mats[name] = _make_pbr_mat(name, col, roughness=rough, metallic=met, coat=coat)
    if "Mat_AntiqueBrass" not in mats:
        mats["Mat_AntiqueBrass"] = _make_pbr_mat("Mat_AntiqueBrass", (0.74, 0.52, 0.18, 1.0), roughness=0.26, metallic=0.92)
    if "Mat_CannonMetal" not in mats:
        mats["Mat_CannonMetal"] = _make_pbr_mat("Mat_CannonMetal", (0.06, 0.06, 0.065, 1.0), roughness=0.34, metallic=0.88)
    if "Mat_S2_HempRope" not in mats:
        mats["Mat_S2_HempRope"] = _make_pbr_mat("Mat_S2_HempRope", (0.34, 0.25, 0.14, 1.0), roughness=0.84, metallic=0.0)
    return mats


def _append_lathe_closed_bm(
    bm: bmesh.types.BMesh,
    profile_rz_mm: list[tuple[float, float]],
    center_mm: tuple[float, float, float] = (0.0, 0.0, 0.0),
    segments: int = 16,
    mat_idx: int = 0,
    scale_xy: tuple[float, float] = (1.0, 1.0),
    flute_amp: float = 0.0,
    flute_count: int = 8,
) -> None:
    """Append a strictly closed manifold surface of revolution in mm (converted to m)."""
    cx, cy, cz = center_mm
    rings: list[list[bmesh.types.BMVert]] = []
    for r_mm, z_mm in profile_rz_mm:
        r_eff = max(0.08, r_mm)
        ring: list[bmesh.types.BMVert] = []
        for i in range(segments):
            ang = (2.0 * math.pi * i) / segments
            fl = 1.0 + flute_amp * math.cos(flute_count * ang) if flute_amp != 0.0 else 1.0
            px = cx + r_eff * fl * scale_xy[0] * math.cos(ang)
            py = cy + r_eff * fl * scale_xy[1] * math.sin(ang)
            ring.append(bm.verts.new(pt_mm_to_m(px, py, cz + z_mm)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for i in range(segments):
            inxt = (i + 1) % segments
            f = bm.faces.new((r0[i], r0[inxt], r1[inxt], r1[i]))
            f.material_index = mat_idx
    f_bot = bm.faces.new(list(reversed(rings[0])))
    f_top = bm.faces.new(rings[-1])
    f_bot.material_index = mat_idx
    f_top.material_index = mat_idx


def _append_elliptical_loft_mat(
    bm: bmesh.types.BMesh,
    sections: list[tuple[tuple[float, float, float], float, float, float]],
    segments: int = 14,
    mat_idx: int = 0,
) -> None:
    """Append a closed manifold elliptical loft along 3D stations `(center_mm, rx_mm, ry_mm, tilt_y_deg)`."""
    rings: list[list[bmesh.types.BMVert]] = []
    for (cx, cy, cz), rx, ry, tilt_deg in sections:
        rad = math.radians(tilt_deg)
        ct, st = math.cos(rad), math.sin(rad)
        ring = []
        for s in range(segments):
            ang = 2.0 * math.pi * s / segments
            lx = rx * math.cos(ang)
            ly = ry * math.sin(ang)
            wx = cx + lx * ct
            wz = cz + lx * st
            ring.append(bm.verts.new(pt_mm_to_m(wx, cy + ly, wz)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for s in range(segments):
            sn = (s + 1) % segments
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
    f0 = bm.faces.new(list(reversed(rings[0])))
    f1 = bm.faces.new(rings[-1])
    f0.material_index = mat_idx
    f1.material_index = mat_idx


def _append_sphere_mat(
    bm: bmesh.types.BMesh,
    center_mm: tuple[float, float, float],
    radii_mm: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    subdiv: int = 2,
    mat_idx: int = 0,
) -> None:
    """Append a closed manifold ellipsoid with assigned material slot."""
    pre_faces = set(bm.faces)
    mat = (
        Matrix.Translation(Vector(pt_mm_to_m(*center_mm)))
        @ Euler(tuple(math.radians(a) for a in rot_deg), "XYZ").to_matrix().to_4x4()
        @ Matrix.Diagonal((mm_to_m(radii_mm[0]), mm_to_m(radii_mm[1]), mm_to_m(radii_mm[2]), 1.0))
    )
    bmesh.ops.create_icosphere(bm, subdivisions=subdiv, radius=1.0, matrix=mat)
    for f in bm.faces:
        if f not in pre_faces:
            f.material_index = mat_idx


def _append_tube_mat(
    bm: bmesh.types.BMesh,
    pts_mm: list[tuple[float, float, float]],
    r0_mm: float,
    r1_mm: float,
    segments: int = 10,
    mat_idx: int = 0,
) -> None:
    """Append a closed manifold tube along millimeter points with assigned material slot."""
    pre_faces = set(bm.faces)
    append_tube_along_points_bm(bm, [pt_mm_to_m(*p) for p in pts_mm], mm_to_m(r0_mm), mm_to_m(r1_mm), segments=segments, cap_ends=True)
    for f in bm.faces:
        if f not in pre_faces:
            f.material_index = mat_idx


def _append_box_mat(
    bm: bmesh.types.BMesh,
    center_mm: tuple[float, float, float],
    size_mm: tuple[float, float, float],
    rot_deg: tuple[float, float, float] = (0.0, 0.0, 0.0),
    mat_idx: int = 0,
) -> None:
    pre_faces = set(bm.faces)
    append_box_bm(
        bm,
        pt_mm_to_m(*center_mm),
        (mm_to_m(size_mm[0]), mm_to_m(size_mm[1]), mm_to_m(size_mm[2])),
        tuple(math.radians(a) for a in rot_deg),
    )
    for f in bm.faces:
        if f not in pre_faces:
            f.material_index = mat_idx


def _finalize_multimat_object(
    bm: bmesh.types.BMesh,
    name: str,
    col: bpy.types.Collection,
    materials: list[bpy.types.Material],
    smooth: bool = True,
) -> bpy.types.Object:
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    set_smooth(mesh, smooth)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    link_object(obj, col)
    for m in materials:
        obj.data.materials.append(m)
    return obj


def _append_boot_with_pin_socket_bm(
    bm: bmesh.types.BMesh,
    cx: float,
    cy: float,
    pin_dia_mm: float,
    pin_depth_mm: float,
    mat_idx: int,
) -> None:
    """Build Captain's right boot with an exact manifold 1.0mm dia x 2.5mm deep recessed brass pin socket."""
    r_pin = 0.5 * pin_dia_mm
    n_seg = 16
    # Outer boot sole/ankle rings (z=0 -> 9.6) and inner recessed cylindrical socket (z=0 -> pin_depth)
    outer_profile = [
        (0.0, 2.25, 1.48, 0.55),
        (0.9, 2.35, 1.52, 0.65),
        (2.5, 2.05, 1.42, 0.45),
        (5.5, 1.50, 1.38, 0.05),
        (8.8, 1.72, 1.62, -0.05),
        (10.2, 1.98, 1.86, 0.0),  # turned-down leather buccaneer boot cuff
        (10.6, 1.45, 1.38, 0.0),
    ]
    o_rings: list[list[bmesh.types.BMVert]] = []
    for z_m, rx, ry, x_off in outer_profile:
        ring = []
        for i in range(n_seg):
            ang = 2.0 * math.pi * i / n_seg
            ring.append(bm.verts.new(pt_mm_to_m(cx + x_off + rx * math.cos(ang), cy + ry * math.sin(ang), z_m)))
        o_rings.append(ring)

    # Inner pin socket rings at z=0.0 and z=pin_depth_mm centered cleanly at (cx, cy)
    s_bot = [bm.verts.new(pt_mm_to_m(cx + r_pin * math.cos(2.0 * math.pi * i / n_seg), cy + r_pin * math.sin(2.0 * math.pi * i / n_seg), 0.0)) for i in range(n_seg)]
    s_top = [bm.verts.new(pt_mm_to_m(cx + r_pin * math.cos(2.0 * math.pi * i / n_seg), cy + r_pin * math.sin(2.0 * math.pi * i / n_seg), pin_depth_mm)) for i in range(n_seg)]

    # Side quads of boot exterior
    for k in range(len(o_rings) - 1):
        r0, r1 = o_rings[k], o_rings[k + 1]
        for i in range(n_seg):
            inxt = (i + 1) % n_seg
            f = bm.faces.new((r0[i], r0[inxt], r1[inxt], r1[i]))
            f.material_index = mat_idx
    # Top cap of boot
    ft = bm.faces.new(o_rings[-1])
    ft.material_index = mat_idx

    # Bottom annular ring connecting outer sole (o_rings[0]) to socket mouth (s_bot)
    for i in range(n_seg):
        inxt = (i + 1) % n_seg
        fa = bm.faces.new((o_rings[0][inxt], o_rings[0][i], s_bot[i], s_bot[inxt]))
        fa.material_index = mat_idx
        # Inner socket cylinder wall (inward-facing normal pointing into cavity)
        fw = bm.faces.new((s_bot[inxt], s_bot[i], s_top[i], s_top[inxt]))
        fw.material_index = mat_idx
    # Socket ceiling cap at z = pin_depth_mm (downward-facing normal)
    fc = bm.faces.new(list(reversed(s_top)))
    fc.material_index = mat_idx


def build_captain_mesh_local(spec: dict[str, Any], col: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Build 1:50 Captain Jackdaw (exact standing height 35.6mm, Z in [0.0, 35.6]) in local coordinates."""
    cap = spec["sprint5MicroCarvingAndFigures"]["captain"]
    pin_dia = float(cap["pinSocketDiaMm"])
    pin_dep = float(cap["pinSocketDepthMm"])

    mat_list = [
        mats["Mat_S5_CapCoat"],     # 0: frock coat
        mats["Mat_S5_CapLeather"],  # 1: tricorn, boots, belts
        mats["Mat_S5_CapBandana"],  # 2: crimson bandana & sash
        mats["Mat_S5_CapShirt"],    # 3: linen shirt & breeches
        mats["Mat_S5_CapSkin"],     # 4: face & hands
        mats["Mat_S5_CapHair"],     # 5: dreadlocks & goatee
        mats["Mat_AntiqueBrass"],   # 6: compass, buttons, hilt, beads
        mats["Mat_CannonMetal"],    # 7: cutlass blade & flintlock barrel
    ]
    bm = bmesh.new()

    # 1. Contrapposto boots & legs (Right boot at (-0.8, -1.8) holds exact 1.0x2.5mm brass pin socket!)
    _append_boot_with_pin_socket_bm(bm, -0.8, -1.75, pin_dia, pin_dep, mat_idx=1)
    # Left boot stepped forward/outward (+1.0, +1.75) seated cleanly at Z=0.0 under flaring coat hem
    _append_lathe_closed_bm(
        bm,
        [(1.55, 0.0), (1.65, 0.9), (1.42, 2.5), (1.35, 5.5), (1.62, 8.2), (1.82, 9.2), (1.38, 9.6)],
        center_mm=(1.0, 1.75, 0.0),
        segments=14,
        mat_idx=1,
        scale_xy=(1.38, 0.95),
    )
    # Breeches thighs connecting boots to pelvis (z=9.0 -> 17.8)
    _append_tube_mat(bm, [(-0.7, -1.7, 9.4), (-0.4, -1.45, 13.8), (-0.1, -1.1, 17.8)], 1.48, 1.65, segments=12, mat_idx=3)
    _append_tube_mat(bm, [(0.95, 1.7, 9.0), (0.55, 1.35, 13.6), (0.1, 1.1, 17.8)], 1.45, 1.65, segments=12, mat_idx=3)

    # 2. Flaring tailored knee-length frock coat skirts + waist sash + sword baldric
    _append_elliptical_loft_mat(
        bm,
        [
            ((0.05, 0.0, 9.4), 3.85, 4.65, 0.0),
            ((-0.05, 0.0, 13.5), 3.05, 3.80, 0.0),
            ((0.0, 0.0, 17.6), 2.40, 2.90, 0.0),
            ((0.1, 0.0, 22.0), 2.55, 3.45, 0.0),
            ((0.15, 0.0, 26.2), 2.75, 4.15, 0.0),
            ((0.0, 0.0, 27.9), 1.95, 2.55, 0.0),
        ],
        segments=16,
        mat_idx=0,
    )
    # Open-collar white linen shirt V-front & brass coat buttons
    _append_box_mat(bm, (2.25, 0.0, 23.6), (0.95, 1.65, 6.2), (0.0, -5.0, 0.0), mat_idx=3)
    for bz in (20.2, 22.0, 23.8, 25.4):
        for sy in (-1.25, 1.25):
            _append_sphere_mat(bm, (2.52, sy, bz), (0.28, 0.28, 0.28), subdiv=1, mat_idx=6)
    # Crimson waist sash + draped sash tail + leather sword belt & baldric
    _append_lathe_closed_bm(bm, [(2.55, 17.4), (2.78, 18.4), (2.55, 19.5)], center_mm=(0.0, 0.0, 0.0), segments=16, mat_idx=2, scale_xy=(1.02, 1.22))
    _append_tube_mat(bm, [(0.8, -2.9, 18.0), (0.6, -3.5, 14.5), (0.2, -3.7, 11.2)], 0.72, 0.45, segments=8, mat_idx=2)
    _append_lathe_closed_bm(bm, [(2.62, 16.9), (2.82, 17.5), (2.62, 18.1)], center_mm=(0.0, 0.0, 0.0), segments=16, mat_idx=1, scale_xy=(1.04, 1.24))
    _append_box_mat(bm, (2.78, 0.0, 17.5), (0.45, 1.15, 1.15), (0.0, 0.0, 0.0), mat_idx=6)

    # 3. Right arm raised in a smooth 6-point curved spline holding open antique brass compass (forearm-aligned cuff!)
    _append_tube_mat(
        bm,
        [
            (0.1, -3.5, 25.8),
            (0.65, -4.55, 24.35),
            (1.35, -5.05, 23.05),
            (2.25, -4.85, 23.15),
            (3.15, -4.42, 23.85),
            (4.05, -4.05, 24.55),
        ],
        1.22,
        0.92,
        segments=12,
        mat_idx=0,
    )
    # Turned-back flared coat cuff strictly aligned along the forearm tangent + peeking linen sleeve
    _append_tube_mat(
        bm,
        [(2.68, -4.64, 23.48), (3.18, -4.41, 23.87), (3.72, -4.18, 24.29)],
        1.24,
        1.42,
        segments=12,
        mat_idx=0,
    )
    _append_tube_mat(
        bm,
        [(3.60, -4.23, 24.20), (4.22, -3.96, 24.68)],
        0.88,
        0.78,
        segments=10,
        mat_idx=3,
    )
    _append_sphere_mat(bm, (4.45, -3.88, 24.85), (0.78, 0.68, 0.68), subdiv=2, mat_idx=4)
    # Open antique brass pocket compass in right palm
    _append_lathe_closed_bm(bm, [(1.10, 0.0), (1.15, 0.55), (0.95, 0.72)], center_mm=(5.1, -3.6, 25.3), segments=12, mat_idx=6)
    _append_box_mat(bm, (4.3, -3.6, 26.2), (0.28, 1.85, 1.75), (0.0, -28.0, 0.0), mat_idx=6)

    # 4. Left arm resting swaggeringly on curved steel cutlass hilt + tucked flintlock pistol
    _append_tube_mat(
        bm,
        [
            (0.1, 3.5, 25.8),
            (-0.25, 4.65, 24.0),
            (-0.35, 5.05, 22.1),
            (0.18, 4.72, 20.3),
            (0.85, 4.22, 18.8),
        ],
        1.22,
        0.94,
        segments=12,
        mat_idx=0,
    )
    _append_tube_mat(
        bm,
        [(0.15, 4.74, 20.4), (0.68, 4.35, 19.15)],
        1.22,
        1.36,
        segments=10,
        mat_idx=0,
    )
    _append_sphere_mat(bm, (1.1, 4.0, 18.3), (0.76, 0.68, 0.68), subdiv=2, mat_idx=4)
    # Cutlass basket hilt & curved blade sweeping aft-downward cleanly outside coat
    _append_sphere_mat(bm, (1.1, 4.1, 17.6), (0.95, 0.75, 1.15), subdiv=1, mat_idx=6)
    _append_tube_mat(bm, [(0.6, 4.0, 17.1), (-1.4, 4.4, 13.6), (-3.8, 4.5, 9.6), (-5.8, 4.4, 6.2)], 0.52, 0.22, segments=6, mat_idx=7)
    # Flintlock pistol tucked diagonally into front crimson sash
    _append_tube_mat(bm, [(2.6, 1.1, 18.6), (2.9, -0.5, 16.4), (3.1, -1.8, 14.4)], 0.42, 0.30, segments=8, mat_idx=7)
    _append_tube_mat(bm, [(2.5, 1.2, 18.8), (2.3, 2.3, 19.6)], 0.55, 0.68, segments=8, mat_idx=1)

    # 5. Neck, sculpted head, goatee, crimson bandana + tails, beaded dreadlocks & iconic Tricorn Hat (top exact Z=35.60mm!)
    _append_tube_mat(bm, [(0.0, 0.0, 27.3), (0.15, 0.0, 29.2)], 0.92, 0.85, segments=10, mat_idx=4)
    _append_sphere_mat(bm, (0.25, 0.0, 30.85), (1.85, 1.65, 2.15), subdiv=2, mat_idx=4)
    # Nose bridge & goatee beard
    _append_box_mat(bm, (2.05, 0.0, 30.65), (0.55, 0.42, 0.78), (0.0, -10.0, 0.0), mat_idx=4)
    _append_tube_mat(bm, [(1.65, 0.0, 29.1), (1.80, -0.25, 28.0), (1.75, -0.35, 27.1)], 0.55, 0.24, segments=6, mat_idx=5)
    # Crimson headband + two fluttering bandana tails behind left ear
    _append_lathe_closed_bm(bm, [(1.92, 31.65), (2.05, 32.35), (1.88, 32.95)], center_mm=(0.15, 0.0, 0.0), segments=16, mat_idx=2, scale_xy=(1.06, 0.96))
    _append_tube_mat(bm, [(-1.3, 1.3, 32.0), (-2.6, 2.0, 30.3), (-3.5, 2.5, 28.5)], 0.48, 0.22, segments=6, mat_idx=2)
    _append_tube_mat(bm, [(-1.4, 0.9, 31.8), (-2.8, 1.3, 29.6), (-3.8, 1.5, 27.6)], 0.42, 0.20, segments=6, mat_idx=2)
    # 7 beaded dreadlocks cascading past jaw & shoulders
    for ang_deg in (-145, -120, -95, 95, 120, 145, 175):
        rad = math.radians(ang_deg)
        sx, sy = 1.85 * math.cos(rad), 1.72 * math.sin(rad)
        _append_tube_mat(
            bm,
            [(0.1 + sx, sy, 31.6), (0.0 + 1.18 * sx, 1.18 * sy, 29.2), (-0.2 + 1.28 * sx, 1.28 * sy, 26.8)],
            0.40, 0.26, segments=6, mat_idx=5,
        )
        _append_sphere_mat(bm, (-0.1 + 1.22 * sx, 1.22 * sy, 28.1), (0.36, 0.36, 0.36), subdiv=1, mat_idx=6)

    # Iconic 3-cornered Tricorn Hat: domed crown + upturned 3-lobe cocked brim reaching exact Z = 35.60 mm!
    _append_lathe_closed_bm(
        bm,
        [(2.10, 32.35), (2.25, 33.40), (1.85, 34.65), (1.05, 35.42), (0.35, 35.60)],
        center_mm=(0.05, 0.0, 0.0),
        segments=16,
        mat_idx=1,
        scale_xy=(1.08, 0.98),
    )
    # Three cocked tricorn brim lobes (front point + left/right upturned wings)
    brim_rings: list[list[bmesh.types.BMVert]] = []
    n_br = 24
    for z_off, rad_sc in ((0.0, 0.95), (0.55, 1.0), (1.15, 0.92)):
        ring = []
        for i in range(n_br):
            ang = 2.0 * math.pi * i / n_br
            lobe = 1.0 + 0.34 * math.cos(3.0 * ang)  # 3-cornered tricorn silhouette!
            r_b = 3.25 * lobe * rad_sc
            curl_z = 32.35 + z_off + 1.25 * (0.5 + 0.5 * math.cos(3.0 * ang + math.pi))
            ring.append(bm.verts.new(pt_mm_to_m(0.15 + r_b * math.cos(ang), r_b * math.sin(ang), min(35.55, curl_z))))
        brim_rings.append(ring)
    for k in range(len(brim_rings) - 1):
        r0, r1 = brim_rings[k], brim_rings[k + 1]
        for i in range(n_br):
            inxt = (i + 1) % n_br
            f = bm.faces.new((r0[i], r0[inxt], r1[inxt], r1[i]))
            f.material_index = 1
    f_bb = bm.faces.new(list(reversed(brim_rings[0])))
    f_bt = bm.faces.new(brim_rings[-1])
    f_bb.material_index = 1
    f_bt.material_index = 1

    obj = _finalize_multimat_object(bm, "FIG-CAPTAIN-JACKDAW", col, mat_list, smooth=True)
    _tag_part_ids(obj, ["FIG-CAPTAIN-JACKDAW"])
    return obj


def build_monkey_mesh_local(col: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Build 1:50 mischievous ship's capuchin monkey (exact ~8.5mm seated height, Z in [0.0, 8.5])."""
    mat_list = [mats["Mat_S5_MonkeyFur"], mats["Mat_S5_CapSkin"], mats["Mat_AntiqueBrass"]]
    bm = bmesh.new()

    # Seated crouched torso & haunches resting flush on Z=0.0
    _append_lathe_closed_bm(
        bm,
        [(1.75, 0.0), (2.25, 1.3), (2.05, 3.2), (1.75, 5.0), (1.15, 6.0)],
        center_mm=(0.0, 0.0, 0.0),
        segments=14,
        mat_idx=0,
        scale_xy=(1.12, 0.95),
    )
    # Head, pale capuchin face muzzle & prominent round ears (top at exact Z=8.50mm)
    _append_sphere_mat(bm, (0.75, 0.0, 7.05), (1.50, 1.38, 1.45), subdiv=2, mat_idx=0)
    _append_sphere_mat(bm, (1.85, 0.0, 6.75), (0.82, 0.78, 0.72), subdiv=1, mat_idx=1)
    for sy in (-1.35, 1.35):
        _append_sphere_mat(bm, (0.55, sy, 7.25), (0.42, 0.55, 0.58), subdiv=1, mat_idx=1)
    # Bent crouched hind legs & raised forepaws holding shiny brass doubloon coin
    for sy in (-1.55, 1.55):
        _append_tube_mat(bm, [(0.0, sy, 1.2), (1.8, sy * 1.1, 1.8), (2.2, sy * 0.9, 0.55)], 0.65, 0.52, segments=8, mat_idx=0)
        _append_tube_mat(bm, [(0.6, sy * 0.9, 4.7), (2.1, sy * 0.85, 4.4), (2.5, sy * 0.35, 5.2)], 0.52, 0.42, segments=8, mat_idx=0)
    _append_lathe_closed_bm(bm, [(0.75, 0.0), (0.75, 0.35)], center_mm=(2.8, 0.0, 5.25), segments=12, mat_idx=2)
    # Expressive smooth 10-point S-curled prehensile tail arching organically up behind
    _append_tube_mat(
        bm,
        [
            (-1.35, 0.0, 1.05),
            (-2.25, 0.18, 1.45),
            (-3.05, 0.42, 2.35),
            (-3.55, 0.65, 3.60),
            (-3.62, 0.80, 4.95),
            (-3.28, 0.86, 6.18),
            (-2.62, 0.84, 7.08),
            (-1.88, 0.74, 7.52),
            (-1.32, 0.60, 7.34),
            (-1.12, 0.48, 6.78),
        ],
        0.48,
        0.26,
        segments=10,
        mat_idx=0,
    )

    obj = _finalize_multimat_object(bm, "FIG-MONKEY-COMPANION", col, mat_list, smooth=True)
    _tag_part_ids(obj, ["FIG-MONKEY-COMPANION"])
    return obj


def _append_wing_feather_blade(
    bm: bmesh.types.BMesh,
    sign: float,
    p0_mm: tuple[float, float, float],
    p1_mm: tuple[float, float, float],
    p2_mm: tuple[float, float, float],
    chord0: float,
    chord1: float,
    thick_mm: float,
    mat_idx: int,
) -> None:
    p0, p1, p2 = Vector(p0_mm), Vector(p1_mm), Vector(p2_mm)
    rings: list[list[bmesh.types.BMVert]] = []
    for i in range(9):
        t = i / 8.0
        c = ((1.0 - t) ** 2) * p0 + 2.0 * (1.0 - t) * t * p1 + (t ** 2) * p2
        ch = lerp(chord0, chord1, t ** 0.85)
        th = lerp(thick_mm, 0.95, t)
        prof = [
            (0.0, 0.0, 0.56 * ch),
            (0.0, sign * 0.52 * th, 0.26 * ch),
            (0.0, sign * 0.46 * th, -0.30 * ch),
            (0.0, 0.0, -0.48 * ch),
            (0.0, -sign * 0.46 * th, -0.30 * ch),
            (0.0, -sign * 0.52 * th, 0.26 * ch),
        ]
        rings.append([bm.verts.new(pt_mm_to_m(c.x + dx, c.y + dy, c.z + dz)) for dx, dy, dz in prof])
    for i in range(len(rings) - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(6):
            sn = (s + 1) % 6
            f = bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
            f.material_index = mat_idx
    fb = bm.faces.new(list(reversed(rings[0])))
    ft = bm.faces.new(rings[-1])
    fb.material_index = mat_idx
    ft.material_index = mat_idx


def build_figurehead_mesh(spec: dict[str, Any], col: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Build upgraded baroque Winged-Maiden Figurehead (~56mm span) with exact 5.15mm stem slot & 0 bow collisions."""
    fh = spec["sprint5MicroCarvingAndFigures"]["figurehead"]
    slot_w = float(fh["mountingSlotWidthMm"])  # exact 5.15 mm!
    half_slot = 0.5 * slot_w                   # exact 2.575 mm!
    slot_depth = float(fh["mountingSlotDepthMm"])

    mat_list = [mats["Mat_S5_CarvedEbony"], mats["Mat_AntiqueBrass"]]
    bm = bmesh.new()

    # 1. Exact U-channel stem mounting saddle gripping K-02C (5.0mm + 0.15mm slip = 5.150mm exact!)
    # Positioned strictly in the collision-free prow corridor ahead of Hull_KeelAndStem (X >= 424.8),
    # strictly above RIG-ST-MARTINGALE-BACK (Z >= Z_mart + 2mm) and below RIG-ST-BOBSTAY (Z <= Z_bob - 2mm).
    u_prof_yz = [
        (-5.2, -slot_depth),
        (-half_slot, -slot_depth),
        (-half_slot, 0.0),
        (half_slot, 0.0),
        (half_slot, -slot_depth),
        (5.2, -slot_depth),
        (5.8, 1.8),
        (0.0, 4.6),
        (-5.8, 1.8),
    ]
    x_stations = [
        (425.0, 198.2, 0.86),
        (430.5, 202.0, 0.94),
        (436.0, 205.8, 0.96),
        (441.5, 209.6, 0.88),
    ]
    u_rings: list[list[bmesh.types.BMVert]] = []
    for xs, zs, z_sc in x_stations:
        ring = [bm.verts.new(pt_mm_to_m(xs, yp, zs + zp * z_sc)) for yp, zp in u_prof_yz]
        u_rings.append(ring)
    m_u = len(u_prof_yz)
    for k in range(len(u_rings) - 1):
        r0, r1 = u_rings[k], u_rings[k + 1]
        for i in range(m_u):
            inxt = (i + 1) % m_u
            f = bm.faces.new((r0[i], r0[inxt], r1[inxt], r1[i]))
            f.material_index = 0
    f0 = bm.faces.new(list(reversed(u_rings[0])))
    f1 = bm.faces.new(u_rings[-1])
    f0.material_index = 0
    f1.material_index = 0

    # 2. Flowing fluted baroque gown & sculpted bodice soaring cleanly between bobstay & martingale stays
    _append_elliptical_loft_mat(
        bm,
        [
            ((429.5, 0.0, 202.0), 6.2, 4.8, -36.0),
            ((436.5, 0.0, 207.2), 6.2, 5.2, -38.0),
            ((443.5, 0.0, 213.2), 5.6, 4.9, -35.0),
            ((449.5, 0.0, 219.2), 4.8, 4.2, -28.0),
            ((453.0, 0.0, 223.2), 3.4, 3.1, -18.0),
        ],
        segments=16,
        mat_idx=0,
    )
    # Sculpted gown drapery scroll folds along flanks (deeply overlapped into saddle & bodice)
    for sy in (-1.0, 1.0):
        _append_tube_mat(bm, [(426.5, sy * 3.8, 199.5), (436.0, sy * 4.7, 207.0), (446.0, sy * 4.0, 215.8)], 2.0, 1.25, segments=8, mat_idx=0)
        _append_tube_mat(bm, [(428.5, sy * 3.5, 195.5), (438.5, sy * 4.3, 203.0), (447.5, sy * 3.5, 211.0)], 1.65, 1.0, segments=8, mat_idx=0)

    # 3. Continuous sculpted neck (>= 2.0mm overlap into BOTH bodice & skull!), head, crown & windblown hair
    _append_tube_mat(
        bm,
        [(450.2, 0.0, 220.2), (452.8, 0.0, 223.6), (455.2, 0.0, 227.6)],
        2.35,
        2.05,
        segments=12,
        mat_idx=0,
    )
    _append_sphere_mat(bm, (456.0, 0.0, 229.0), (3.8, 3.4, 4.1), (0.0, -16.0, 0.0), subdiv=2, mat_idx=0)
    _append_lathe_closed_bm(bm, [(3.5, 0.0), (3.7, 1.1), (2.9, 1.8)], center_mm=(455.8, 0.0, 231.8), segments=14, mat_idx=1)
    # Windblown hair tresses rooted deep inside skull & flowing outboard of bobstay (|Y| >= 2.2mm) into upper back/wings!
    for sy in (-1.0, 1.0):
        _append_tube_mat(
            bm,
            [
                (455.2, sy * 1.4, 229.8),
                (450.0, sy * 3.3, 227.5),
                (443.0, sy * 4.6, 222.5),
                (435.5, sy * 5.0, 216.2),
            ],
            2.15,
            1.15,
            segments=8,
            mat_idx=0,
        )
    # Center dorsal hair lock tucked cleanly underneath bobstay into upper shoulders
    _append_tube_mat(
        bm,
        [(454.5, 0.0, 227.6), (449.5, 0.0, 223.2), (444.5, 0.0, 217.5)],
        1.9,
        1.1,
        segments=8,
        mat_idx=0,
    )

    # 4. Four-tier sculpted baroque feathered wings sweeping aft outboard of bobstay/stem & ahead of headrails (X >= 420.5)
    wing_tiers = [
        ((447.0, 3.4, 218.2), (433.0, 12.2, 231.2), (420.5, 14.5, 226.5), 9.6, 2.4, 2.9),
        ((444.5, 3.8, 213.2), (430.5, 13.0, 222.5), (420.5, 13.8, 216.5), 8.6, 2.1, 2.6),
        ((441.5, 3.8, 208.2), (429.0, 11.8, 213.2), (421.0, 11.8, 207.2), 7.5, 1.9, 2.3),
        ((438.0, 3.6, 203.2), (428.0, 9.6, 204.2), (422.5, 9.2, 199.0), 6.2, 1.6, 2.0),
    ]
    for sign in (1.0, -1.0):
        for p0, p1, p2, c0, c1, th in wing_tiers:
            _append_wing_feather_blade(
                bm, sign,
                (p0[0], sign * p0[1], p0[2]),
                (p1[0], sign * p1[1], p1[2]),
                (p2[0], sign * p2[1], p2[2]),
                c0, c1, th, mat_idx=0,
            )
        # Outstretched sculpted arms extending deep (>= 1.8mm overlap) into the antique brass seabird lantern core!
        _append_tube_mat(
            bm,
            [
                (448.2, sign * 3.6, 218.8),
                (453.5, sign * 3.1, 220.6),
                (458.6, sign * 2.0, 222.2),
                (462.5, sign * 0.5, 223.4),
            ],
            1.95,
            1.28,
            segments=8,
            mat_idx=0,
        )

    # 5. Antique brass seabird-lantern emblem held aloft cleanly aft of dolphin striker (X <= 465.6) & below spritsail yard
    _append_lathe_closed_bm(
        bm,
        [(1.7, -2.8), (3.1, -1.0), (3.2, 1.2), (2.0, 2.8), (0.8, 3.9)],
        center_mm=(462.4, 0.0, 223.6),
        segments=8,
        mat_idx=1,
    )
    for sign in (1.0, -1.0):
        _append_wing_feather_blade(
            bm, sign, (462.2, sign * 1.8, 223.8), (458.5, sign * 5.8, 227.0), (454.0, sign * 7.2, 225.4), 3.8, 1.1, 1.4, mat_idx=1
        )

    obj = _finalize_multimat_object(bm, "SCULPT-FIGUREHEAD", col, mat_list, smooth=True)
    _tag_part_ids(obj, ["SCULPT-FIGUREHEAD"])
    return obj


def build_stern_relief_suite(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> list[bpy.types.Object]:
    """Build 7 baroque stern reliefs (2 caryatid pilasters, 1 kraken crest frieze, 2 cupolas, 2 finials)."""
    stn = spec["sternCastle"]
    s5_st = spec["sprint5MicroCarvingAndFigures"]["sternReliefs"]
    z0, z1 = float(stn["transomBaseZMm"]), float(stn["transomTopZMm"])
    rake_deg = float(stn["rakeAngleDeg"])
    mat_list = [mats["Mat_S5_CarvedEbony"], mats["Mat_AntiqueBrass"]]
    objs: list[bpy.types.Object] = []

    def transom_aft_x(y_mm: float, z_mm: float) -> float:
        tz = (z_mm - z0) / max(1.0, z1 - z0)
        hw = max(4.0, _transom_half_w_at_z(hull, z_mm))
        ty = max(-1.0, min(1.0, y_mm / hw))
        return _transom_x_at_z(stn, z_mm) - 4.0 * (1.0 - ty * ty) * (0.25 + 0.75 * tz)

    # 1. Port & Starboard Baroque Two-Tier Caryatid Pilasters (SCULPT-STERN-PILASTER-P/S)
    # Split cleanly around the z=198.0mm mid-balcony ledge and positioned outboard (|Y| >= 37.8mm)
    # so pilasters cleanly flank STN-WIN-MULLIONS (|Y| <= 33.98mm) & STN-WIN-GLASS with 0 hits!
    for pil in s5_st["pilasters"]:
        pid = str(pil["partId"])
        y_ratio = float(pil["yRatio"])
        sgn_y = 1.0 if y_ratio >= 0.0 else -1.0
        bm = bmesh.new()
        for za, zb, is_upper in ((162.0, 194.2, False), (201.8, 241.5, True)):
            pts_spine = []
            for k in range(7):
                zk = lerp(za, zb, k / 6.0)
                yk = sgn_y * max(37.8, abs(y_ratio) * _transom_half_w_at_z(hull, zk))
                xk = transom_aft_x(yk, zk) - 1.9
                pts_spine.append((xk, yk, zk))
            _append_tube_mat(bm, pts_spine, 2.05, 2.40, segments=10, mat_idx=0)
            # Carved caryatid plinth, draped bust & scrolled capital within each gallery tier
            tier_accents = ((0.14, 2.55, 0), (0.68, 2.80, 0), (0.90, 2.65, 1)) if is_upper else ((0.14, 2.50, 0), (0.85, 2.60, 1))
            for f_t, rad_c, mi in tier_accents:
                zf = lerp(za, zb, f_t)
                yf = sgn_y * max(37.8, abs(y_ratio) * _transom_half_w_at_z(hull, zf))
                xf = transom_aft_x(yf, zf) - 2.6
                _append_sphere_mat(bm, (xf, yf, zf), (1.6, rad_c, 2.1), (0.0, -rake_deg, 0.0), subdiv=2, mat_idx=mi)
        ob = _finalize_multimat_object(bm, pid, col, mat_list, smooth=True)
        _tag_part_ids(ob, [pid])
        objs.append(ob)

    # 2. Arched Baroque Taffrail Scroll & Kraken-Crest Frieze (SCULPT-STERN-CREST, cleanly in Z=[250.5, 264.5]!)
    cr = s5_st["crest"]
    zc_mid = 0.5 * (float(cr["zMinMm"]) + float(cr["zMaxMm"]))
    hw_c = float(cr["halfWidthMm"])
    bm_cr = bmesh.new()
    # Curved frieze backing bar following transom camber cleanly below lantern brackets (z >= 266)
    frieze_pts = []
    for k in range(17):
        ty = -1.0 + 2.0 * (k / 16.0)
        yk = ty * hw_c
        zk = zc_mid + 2.4 * math.cos(0.5 * math.pi * ty)
        xk = transom_aft_x(yk, zk) - 1.5
        frieze_pts.append((xk, yk, zk))
    _append_tube_mat(bm_cr, frieze_pts, 2.4, 2.4, segments=10, mat_idx=0)
    # Central Kraken-Crest medallion & 6 symmetrically coiled tentacles / baroque acanthus scrolls
    xc0 = transom_aft_x(0.0, zc_mid + 2.0) - 2.6
    _append_sphere_mat(bm_cr, (xc0, 0.0, zc_mid + 2.4), (2.2, 5.2, 4.8), (0.0, -rake_deg, 0.0), subdiv=2, mat_idx=1)
    _append_sphere_mat(bm_cr, (xc0 - 0.8, 0.0, zc_mid + 4.4), (1.7, 3.3, 2.6), (0.0, -rake_deg, 0.0), subdiv=2, mat_idx=1)
    for sign in (1.0, -1.0):
        for arm_i, z_off, y_span in ((0, 2.8, 28.0), (1, 0.0, 33.5), (2, -2.8, 24.0)):
            t_pts = []
            for k in range(8):
                u = k / 7.0
                yt = sign * lerp(4.2, y_span, u)
                zt = zc_mid + z_off + 2.2 * math.sin(math.pi * u * 1.4) - 1.8 * (u * u)
                zt = max(float(cr["zMinMm"]) + 1.4, min(float(cr["zMaxMm"]) - 1.4, zt))
                xt = transom_aft_x(yt, zt) - 2.4 - 0.6 * math.sin(math.pi * u)
                t_pts.append((xt, yt, zt))
            _append_tube_mat(bm_cr, t_pts, 1.55 - 0.15 * arm_i, 0.72, segments=8, mat_idx=1)
    ob_cr = _finalize_multimat_object(bm_cr, str(cr["partId"]), col, mat_list, smooth=True)
    _tag_part_ids(ob_cr, [str(cr["partId"])])
    objs.append(ob_cr)

    # 3. Quarter Gallery Fluted Baroque Upper Cupolas & Carved Lotus Lower Finials (4 pcs)
    qg = stn["quarterGalleries"]
    xq0, xq1, zq0, zq1 = float(qg["xStartMm"]), float(qg["xEndMm"]), float(qg["zBottomMm"]), float(qg["zTopMm"])
    xm_t, xm_b = 0.5 * (xq0 + xq1) - 7.0, 0.5 * (xq0 + xq1)
    yt_h, yb_h = hull.half_breadth_at(xm_t, zq1), hull.half_breadth_at(xm_b, zq0)
    for orn in s5_st["quarterGalleryOrnaments"]:
        pid, kind, side = str(orn["partId"]), str(orn["kind"]), str(orn["side"])
        sign = 1.0 if side == "P" else -1.0
        bm_q = bmesh.new()
        if kind == "cupola":
            cx, cy, cz = xm_t - 1.2, sign * (yt_h + 7.2), zq1 + 0.5
            _append_lathe_closed_bm(
                bm_q,
                [(8.4, 0.0), (8.8, 3.2), (7.6, 8.2), (5.4, 13.8), (3.0, 17.5), (1.8, 20.5), (0.6, 23.0)],
                center_mm=(cx, cy, cz),
                segments=24,
                mat_idx=0,
                scale_xy=(1.25, 0.88),
                flute_amp=0.10,
                flute_count=8,
            )
            _append_lathe_closed_bm(
                bm_q, [(2.1, 19.8), (2.4, 21.4), (0.7, 23.4)], center_mm=(cx, cy, cz), segments=12, mat_idx=1
            )
        else:
            cx, cy, cz = xm_b + 2.2, sign * (yb_h + 7.2), zq0 - 0.5
            _append_lathe_closed_bm(
                bm_q,
                [(0.7, -22.0), (1.9, -18.5), (3.2, -14.0), (5.8, -8.0), (7.8, -2.5), (8.0, 0.0)],
                center_mm=(cx, cy, cz),
                segments=24,
                mat_idx=0,
                scale_xy=(1.22, 0.86),
                flute_amp=0.12,
                flute_count=8,
            )
            _append_sphere_mat(bm_q, (cx, cy, cz - 20.5), (1.9, 1.9, 2.4), subdiv=2, mat_idx=1)
        ob_q = _finalize_multimat_object(bm_q, pid, col, mat_list, smooth=True)
        _tag_part_ids(ob_q, [pid])
        objs.append(ob_q)

    return objs


def build_deck_props_suite(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[list[bpy.types.Object], dict[str, tuple[float, float, float]]]:
    """Build 6 coopered oak rum barrels, 8 flat Flemish rope coils & 6 triangular cannonball shot garlands."""
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dp = spec["sprint5MicroCarvingAndFigures"]["deckProps"]
    objs: list[bpy.types.Object] = []
    barrel_tops: dict[str, tuple[float, float, float]] = {}

    # 1. Six Coopered Oak Rum Barrels (14.0mm tall, bilge curve, 4 raised iron hoops, bung)
    bs = dp["barrelSpecMm"]
    bh = float(bs["heightMm"])
    rh, rb = 0.5 * float(bs["headDiaMm"]), 0.5 * float(bs["bilgeDiaMm"])
    mat_barrel = [mats["Mat_S5_BarrelOak"], mats["Mat_CannonMetal"]]
    for br in dp["barrels"]:
        pid = str(br["partId"])
        dk = decks[str(br["deckId"])]
        bx, by = float(br["xMm"]), float(br["yMm"])
        bz = deck_z_at_mm(dk, bx, by, hull.params_at_x(bx).half_beam_mm)
        bm = bmesh.new()
        _append_lathe_closed_bm(
            bm,
            [(rh, 0.0), (lerp(rh, rb, 0.65), 0.22 * bh), (rb, 0.50 * bh), (lerp(rh, rb, 0.65), 0.78 * bh), (rh, bh)],
            center_mm=(0.0, 0.0, 0.0),
            segments=16,
            mat_idx=0,
            flute_amp=0.025,
            flute_count=12,
        )
        for z_frac in (0.12, 0.34, 0.66, 0.88):
            r_h = lerp(rh, rb, math.sin(math.pi * z_frac)) + 0.22
            _append_lathe_closed_bm(
                bm,
                [(r_h - 0.15, z_frac * bh - 0.45), (r_h, z_frac * bh - 0.35), (r_h, z_frac * bh + 0.35), (r_h - 0.15, z_frac * bh + 0.45)],
                center_mm=(0.0, 0.0, 0.0),
                segments=16,
                mat_idx=1,
            )
        _append_sphere_mat(bm, (rb + 0.1, 0.0, 0.50 * bh), (0.45, 0.55, 0.55), subdiv=1, mat_idx=0)
        ob = _finalize_multimat_object(bm, pid, col, mat_barrel, smooth=True)
        ob.location = Vector(pt_mm_to_m(bx, by, bz))
        _tag_part_ids(ob, [pid])
        objs.append(ob)
        barrel_tops[pid] = (bx, by, bz + bh)

    # 2. Eight Flat Flemish Hemp Deck Rope Coils (10.6mm dia x 1.6mm thick)
    rc_spec = dp["ropeCoilSpecMm"]
    r_out = 0.5 * float(rc_spec["outerDiaMm"])
    r_rope = 0.5 * float(rc_spec["thicknessMm"])
    turns = int(rc_spec["turns"])
    mat_rope = [mats["Mat_S2_HempRope"]]
    for rc in dp["ropeCoils"]:
        pid = str(rc["partId"])
        dk = decks[str(rc["deckId"])]
        rx, ry = float(rc["xMm"]), float(rc["yMm"])
        rz = deck_z_at_mm(dk, rx, ry, hull.params_at_x(rx).half_beam_mm)
        bm = bmesh.new()
        n_pts = turns * 14
        pts = []
        for k in range(n_pts):
            u = k / max(1, n_pts - 1)
            ang = u * turns * 2.0 * math.pi
            rad = lerp(r_rope * 1.15, r_out - r_rope, u)
            pts.append((rad * math.cos(ang), rad * math.sin(ang), r_rope))
        _append_tube_mat(bm, pts, r_rope, r_rope * 0.96, segments=6, mat_idx=0)
        ob = _finalize_multimat_object(bm, pid, col, mat_rope, smooth=True)
        ob.location = Vector(pt_mm_to_m(rx, ry, rz))
        _tag_part_ids(ob, [pid])
        objs.append(ob)

    # 3. Six Triangular Wooden Shot Garlands holding 6x 3.0mm iron cannonballs
    sg_spec = dp["shotGarlandSpecMm"]
    side = float(sg_spec["sideMm"])
    bh_g = float(sg_spec["baseHeightMm"])
    r_ball = 0.5 * float(sg_spec["ballDiaMm"])
    mat_sg = [mats["Mat_S5_BarrelOak"], mats["Mat_CannonMetal"]]
    for sg in dp["shotGarlands"]:
        pid = str(sg["partId"])
        dk = decks[str(sg["deckId"])]
        gx, gy = float(sg["xMm"]), float(sg["yMm"])
        gz = deck_z_at_mm(dk, gx, gy, hull.params_at_x(gx).half_beam_mm)
        bm = bmesh.new()
        # Closed triangular wooden frame tray (3 rails meeting at vertices)
        h_tri = side * math.sqrt(3.0) * 0.5
        v0 = (-0.5 * side, -h_tri / 3.0)
        v1 = (0.5 * side, -h_tri / 3.0)
        v2 = (0.0, 2.0 * h_tri / 3.0)
        bot_v = [bm.verts.new(pt_mm_to_m(vx, vy, 0.0)) for vx, vy in (v0, v1, v2)]
        top_v = [bm.verts.new(pt_mm_to_m(vx, vy, bh_g)) for vx, vy in (v0, v1, v2)]
        f_b = bm.faces.new(list(reversed(bot_v)))
        f_t = bm.faces.new(top_v)
        f_b.material_index = 0
        f_t.material_index = 0
        for i in range(3):
            inxt = (i + 1) % 3
            fs = bm.faces.new((bot_v[i], bot_v[inxt], top_v[inxt], top_v[i]))
            fs.material_index = 0
        # Six 3.0mm cast-iron cannonballs nested in a 3-2-1 triangle atop the garland
        pitch = 3.25
        y_row0 = -h_tri / 3.0 + 2.35
        ball_xy = [
            (-pitch, y_row0), (0.0, y_row0), (pitch, y_row0),
            (-0.5 * pitch, y_row0 + pitch * 0.866), (0.5 * pitch, y_row0 + pitch * 0.866),
            (0.0, y_row0 + 2.0 * pitch * 0.866),
        ]
        for bx_l, by_l in ball_xy:
            _append_sphere_mat(bm, (bx_l, by_l, bh_g + r_ball * 0.72), (r_ball, r_ball, r_ball), subdiv=2, mat_idx=1)
        ob = _finalize_multimat_object(bm, pid, col, mat_sg, smooth=True)
        ob.location = Vector(pt_mm_to_m(gx, gy, gz))
        ob.rotation_euler = (0.0, 0.0, math.radians(float(sg["yawDeg"])))
        _tag_part_ids(ob, [pid])
        objs.append(ob)

    return objs, barrel_tops


def _jolly_boat_half_beam(u: float, v: float, max_hb: float) -> float:
    """Evaluate Jolly Boat local half-beam (mm) at longitudinal u in [-1, 1] (-1=transom, +1=bow) & vertical v in [0, 1]."""
    if u < 0.0:
        # Fuller aft tapering smoothly into a 0.56*max_hb flat transom
        plan = lerp(1.0, 0.56, (-u) ** 1.65)
    else:
        # Sweeping sharp bow entering smoothly into stempost
        plan = max(0.08, (1.0 - u ** 1.85) ** 0.62)
    # Bilge fullness curve from keel (v=0) to gunwale (v=1) with subtle clinker strake ridges
    bilge = math.sin(0.5 * math.pi * (v ** 0.62))
    clinker = 0.22 * math.sin(v * 6.0 * math.pi) * (0.3 + 0.7 * plan)
    return max(0.85, max_hb * plan * bilge + clinker)


def _jolly_boat_z(u: float, v: float, depth: float) -> float:
    sheer_rise = 2.6 * (u * u) + (1.2 if u > 0.0 else 0.4) * (u * u)
    keel_rocker = 1.6 * max(0.0, u - 0.45) ** 2 + 1.0 * max(0.0, -u - 0.55) ** 2
    return lerp(keel_rocker, depth + sheer_rise, v)


def build_jolly_boat_assembly(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Object, list[bpy.types.Object], list[bpy.types.Object]]:
    """Build 1:50 110x36x18mm clinker Jolly Boat (wall >= 1.4mm, 7 ribs, 4 thwarts, rudder) + 4 oars + 2 chocks."""
    jb = spec["sprint5MicroCarvingAndFigures"]["jollyBoat"]
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk = decks[str(jb["deckId"])]
    loa, beam, depth = float(jb["loaMm"]), float(jb["beamMm"]), float(jb["depthMm"])
    half_l, half_b = 0.5 * loa, 0.5 * beam
    wall = float(jb["minWallMm"])  # >= 1.4 mm!
    mat_boat = [mats["Mat_S5_BoatHull"], mats["Mat_S5_BoatTrim"], mats["Mat_AntiqueBrass"]]

    # 1. Double-walled strictly manifold clinker hull shell (exact LOA=110.0, Beam=36.0, Depth~18mm)
    bm = bmesh.new()
    nx, nv = 29, 9
    us = [lerp(-1.0, 1.0, i / (nx - 1)) for i in range(nx)]
    vs = [j / (nv - 1) for j in range(nv)]

    def make_side(sign: float, inner: bool) -> list[list[bmesh.types.BMVert]]:
        grid = []
        # Reserve 3.0mm aft of transom for the hung rudder so total boat+rudder LOA = exact 110.0 mm!
        hull_half_l = half_l - 1.5
        for u in us:
            x = (u * hull_half_l + 1.5) * (0.945 if inner else 1.0)
            row = []
            for v in vs:
                hb = _jolly_boat_half_beam(u, v, half_b)
                z = _jolly_boat_z(u, v, depth - 2.6)
                if inner:
                    y_eff = max(0.45, hb - wall)
                    z_eff = z + (wall * 1.15 if v < 0.25 else 0.0)
                else:
                    y_eff, z_eff = hb, z
                row.append(bm.verts.new(pt_mm_to_m(x, sign * y_eff, z_eff)))
            grid.append(row)
        return grid

    p_out, s_out = make_side(1.0, False), make_side(-1.0, False)
    p_in, s_in = make_side(1.0, True), make_side(-1.0, True)

    loops = [s_out[i] + list(reversed(s_in[i])) + p_in[i] + list(reversed(p_out[i])) for i in range(nx)]
    ml = len(loops[0])
    for i in range(nx - 1):
        l0, l1 = loops[i], loops[i + 1]
        for k in range(ml):
            kn = (k + 1) % ml
            f = bm.faces.new((l0[k], l1[k], l1[kn], l0[kn]))
            f.material_index = 0 if (k < nv or k >= 3 * nv) else 1
    # Cap aft transom (i=0) & fore stempost (i=nx-1) watertight
    for end_i, flip in ((0, False), (nx - 1, True)):
        for j in range(nv - 1):
            for q in (
                (s_out[end_i][j], s_out[end_i][j + 1], s_in[end_i][j + 1], s_in[end_i][j]),
                (p_out[end_i][j], p_in[end_i][j], p_in[end_i][j + 1], p_out[end_i][j + 1]),
            ):
                f = bm.faces.new(tuple(reversed(q)) if flip else q)
                f.material_index = 0
        qf = (s_out[end_i][0], s_in[end_i][0], p_in[end_i][0], p_out[end_i][0])
        f = bm.faces.new(tuple(reversed(qf)) if flip else qf)
        f.material_index = 0

    # Solid watertight stern transom closure bulkhead & bow stempost apron bridging across Y=0
    # and overlapping BOTH port & starboard hull planking by >= 0.9 mm (eliminating bow cleft & transom void!)
    hull_half_l = half_l - 1.5
    transom_rings: list[list[bmesh.types.BMVert]] = []
    for tx in (-half_l + 2.7, -half_l + 5.8):
        tr_ring: list[bmesh.types.BMVert] = []
        # Walk up starboard edge (-Y), across gunwale, down port edge (+Y) matching transom cross-section
        for v in vs:
            hb_t = max(1.0, _jolly_boat_half_beam(-1.0, v, half_b) - 0.35)
            zt = _jolly_boat_z(-1.0, v, depth - 2.6)
            tr_ring.append(bm.verts.new(pt_mm_to_m(tx, -hb_t, zt)))
        for v in reversed(vs):
            hb_t = max(1.0, _jolly_boat_half_beam(-1.0, v, half_b) - 0.35)
            zt = _jolly_boat_z(-1.0, v, depth - 2.6)
            tr_ring.append(bm.verts.new(pt_mm_to_m(tx, hb_t, zt)))
        transom_rings.append(tr_ring)
    m_tr = len(transom_rings[0])
    for k in range(m_tr):
        kn = (k + 1) % m_tr
        ft = bm.faces.new((transom_rings[0][k], transom_rings[1][k], transom_rings[1][kn], transom_rings[0][kn]))
        ft.material_index = 0
    ft0 = bm.faces.new(list(reversed(transom_rings[0])))
    ft1 = bm.faces.new(transom_rings[1])
    ft0.material_index = 0
    ft1.material_index = 0

    # Solid bow stempost/apron closure bridging across Y=0 from keel to sheer inside X=[+50.2, +54.9]
    stem_rings: list[list[bmesh.types.BMVert]] = []
    for sx in (hull_half_l - 3.3, hull_half_l + 1.45):
        st_ring: list[bmesh.types.BMVert] = []
        for v in vs:
            hb_s = max(1.35, _jolly_boat_half_beam(1.0, v, half_b) + 0.10)
            zs = _jolly_boat_z(1.0, v, depth - 2.6)
            st_ring.append(bm.verts.new(pt_mm_to_m(sx, -hb_s, zs)))
        for v in reversed(vs):
            hb_s = max(1.35, _jolly_boat_half_beam(1.0, v, half_b) + 0.10)
            zs = _jolly_boat_z(1.0, v, depth - 2.6)
            st_ring.append(bm.verts.new(pt_mm_to_m(sx, hb_s, zs)))
        stem_rings.append(st_ring)
    m_st = len(stem_rings[0])
    for k in range(m_st):
        kn = (k + 1) % m_st
        fs = bm.faces.new((stem_rings[0][k], stem_rings[1][k], stem_rings[1][kn], stem_rings[0][kn]))
        fs.material_index = 0
    fs0 = bm.faces.new(list(reversed(stem_rings[0])))
    fs1 = bm.faces.new(stem_rings[1])
    fs0.material_index = 0
    fs1.material_index = 0

    # External keel bar, hung stern rudder overlapping transom & tiller rooted >= 1.8mm deep inside rudder head!
    _append_box_mat(bm, (1.5, 0.0, -0.6), (loa * 0.88, 2.2, 1.8), mat_idx=0)
    _append_box_mat(bm, (-half_l + 1.7, 0.0, 7.6), (3.4, 1.6, 12.2), (0.0, 5.0, 0.0), mat_idx=1)
    _append_tube_mat(
        bm,
        [(-half_l + 2.1, 0.0, 11.4), (-half_l + 3.2, 0.0, 13.4), (-half_l + 12.6, 0.0, 14.5)],
        0.92,
        0.55,
        segments=8,
        mat_idx=1,
    )

    # 7 curved interior ribs + longitudinal floorboards + 4 thwarts (benches) + stern sheets bench
    for rib_i in range(int(jb["ribCount"])):
        ur = lerp(-0.68, 0.68, rib_i / max(1, int(jb["ribCount"]) - 1))
        xr = ur * half_l
        rib_pts = []
        for s_v in (-0.82, -0.50, -0.20, 0.0, 0.20, 0.50, 0.82):
            vv = abs(s_v)
            sgn = -1.0 if s_v < 0 else 1.0
            hb = max(0.5, _jolly_boat_half_beam(ur, vv, half_b) - wall - 0.35)
            zr = _jolly_boat_z(ur, vv, depth - 2.6) + (wall * 1.15 if vv < 0.25 else 0.0)
            rib_pts.append((xr, sgn * hb, zr))
        _append_tube_mat(bm, rib_pts, 0.72, 0.72, segments=6, mat_idx=1)

    for fy in (-4.8, 0.0, 4.8):
        _append_box_mat(bm, (-2.0, fy, 2.45), (62.0, 3.4, 0.9), mat_idx=1)

    for th_u in (-0.52, -0.18, 0.16, 0.48):
        xt = th_u * half_l
        zt = _jolly_boat_z(th_u, 0.68, depth - 2.6)
        w_th = 2.0 * (_jolly_boat_half_beam(th_u, 0.68, half_b) - wall + 0.3)
        _append_box_mat(bm, (xt, 0.0, zt), (6.4, w_th, 1.4), mat_idx=1)
    # Stern sheets bench + bow breasthook seat
    _append_box_mat(bm, (-half_l + 8.5, 0.0, 11.4), (10.5, 19.5, 1.4), mat_idx=1)
    _append_box_mat(bm, (half_l - 10.5, 0.0, 12.6), (10.0, 14.5, 1.4), mat_idx=1)

    boat_obj = _finalize_multimat_object(bm, str(jb["partId"]), col, mat_boat, smooth=True)
    _tag_part_ids(boat_obj, [str(jb["partId"])])

    # Place Jolly Boat cleanly athwartships over FIT-HATCH-MAIN clearing DK-CUTAWAY-MAIN & hatch!
    cx, cy = float(jb["xCenterMm"]), float(jb["yCenterMm"])
    yaw_rad = math.radians(float(jb["yawDeg"]))
    hatch_main = next(h for h in spec["sprint2HullAndFittings"]["deckFurnitureMm"]["hatches"] if h["id"] == "FIT-HATCH-MAIN")
    z_hatch_top = deck_z_at_mm(dk, cx, 0.0, hull.params_at_x(cx).half_beam_mm) + float(hatch_main["coamingHeightMm"])
    z_boat_keel = z_hatch_top + float(jb["keelClearAboveHatchMm"]) + 1.5  # bottom of external keel clears hatch by >= 1.6mm
    boat_obj.location = Vector(pt_mm_to_m(cx, cy, z_boat_keel))
    boat_obj.rotation_euler = (0.0, 0.0, yaw_rad)

    # 2. Four Miniature Oars (`BOAT-OAR-01..04`) resting neatly inside atop the thwarts!
    oar_objs: list[bpy.types.Object] = []
    oar_len = float(jb["oarLengthMm"])
    oar_offsets = [(-6.2, -5.8), (-4.0, -3.6), (4.0, 3.6), (6.2, 5.8)]
    for oid, (oy, dx_o) in zip(jb["oarIds"], oar_offsets):
        bm_o = bmesh.new()
        _append_tube_mat(bm_o, [(-0.5 * oar_len, 0.0, 0.0), (0.28 * oar_len, 0.0, 0.0)], 0.62, 0.78, segments=8, mat_idx=0)
        _append_box_mat(bm_o, (0.39 * oar_len, 0.0, 0.0), (0.24 * oar_len, 2.5, 0.58), mat_idx=0)
        ob_o = _finalize_multimat_object(bm_o, str(oid), col, [mats["Mat_S5_BoatTrim"]], smooth=True)
        # Local boat coords -> world via yaw_rad
        lx, ly, lz = dx_o * 0.5, oy, 12.9
        wx = cx + lx * math.cos(yaw_rad) - ly * math.sin(yaw_rad)
        wy = cy + lx * math.sin(yaw_rad) + ly * math.cos(yaw_rad)
        ob_o.location = Vector(pt_mm_to_m(wx, wy, z_boat_keel + lz))
        ob_o.rotation_euler = (0.0, 0.0, yaw_rad)
        _tag_part_ids(ob_o, [str(oid)])
        oar_objs.append(ob_o)

    # 3. Two Contoured Wooden Deck Chocks (`BOAT-CHOCK-01/02`) seated flush on DK-02 outside FIT-HATCH-MAIN!
    chock_objs: list[bpy.types.Object] = []
    for chk in jb["chocks"]:
        cid = str(chk["partId"])
        u_off = float(chk["localOffsetAlongBoatMm"])
        th_c = float(chk["thicknessMm"])
        u_norm = u_off / half_l
        # Chock world center (since yaw=90deg, local +X along boat maps to world +Y!)
        wx = cx + u_off * math.cos(yaw_rad)
        wy = cy + u_off * math.sin(yaw_rad)
        z_dk_c = deck_z_at_mm(dk, wx, wy, hull.params_at_x(wx).half_beam_mm)
        bm_c = bmesh.new()
        # Contoured cradle profile spanning boat local Y in [-17, +17] with concave upper notch hugging hull bilge
        n_c = 13
        top_pts: list[tuple[float, float]] = []
        bot_pts: list[tuple[float, float]] = []
        for k in range(n_c):
            ty = -1.0 + 2.0 * (k / (n_c - 1))
            y_loc = ty * 15.8
            v_est = min(0.75, abs(ty) * 0.65)
            z_hull_loc = _jolly_boat_z(u_norm, v_est, depth - 2.6) - 0.15
            z_top_w = z_boat_keel + z_hull_loc
            top_pts.append((y_loc, max(z_dk_c + 2.2, z_top_w)))
            bot_pts.append((y_loc, z_dk_c))
        # Build watertight extruded slab in boat local X (thickness th_c) x local Y (width 31.6)
        r_a = [bm_c.verts.new(pt_mm_to_m(-0.5 * th_c, yk, zk - z_dk_c)) for yk, zk in bot_pts + list(reversed(top_pts))]
        r_b = [bm_c.verts.new(pt_mm_to_m(+0.5 * th_c, yk, zk - z_dk_c)) for yk, zk in bot_pts + list(reversed(top_pts))]
        m_c = len(r_a)
        for i in range(m_c):
            inxt = (i + 1) % m_c
            bm_c.faces.new((r_a[i], r_a[inxt], r_b[inxt], r_b[i]))
        bm_c.faces.new(list(reversed(r_a)))
        bm_c.faces.new(r_b)
        ob_c = _finalize_multimat_object(bm_c, cid, col, [mats["Mat_S5_BoatTrim"]], smooth=False)
        ob_c.location = Vector(pt_mm_to_m(wx, wy, z_dk_c))
        ob_c.rotation_euler = (0.0, 0.0, yaw_rad)
        _tag_part_ids(ob_c, [cid])
        chock_objs.append(ob_c)

    return boat_obj, oar_objs, chock_objs


def build_pe_plinth_nameplate(spec: dict[str, Any], col: bpy.types.Collection, mats: dict[str, bpy.types.Material]) -> bpy.types.Object:
    """Build 3D burnished 0.3mm photo-etch brass plinth nameplate (`PE-NAMEPLATE`) on walnut cradle front."""
    pe = spec["sprint5MicroCarvingAndFigures"]["photoEtchBrass"]
    nw, nh = float(pe["nameplateSizeMm"][0]), float(pe["nameplateSizeMm"][1])
    bm = bmesh.new()
    # Seated proudly on the starboard front face of the walnut plinth base (Y = -88.2mm, Z = -39.0mm)
    _append_box_mat(bm, (0.0, -88.4, -39.0), (nw, 0.65, nh), mat_idx=0)
    # Raised perimeter frame bead + 4 corner brass rivets
    for dz in (-0.5 * nh + 0.55, 0.5 * nh - 0.55):
        _append_box_mat(bm, (0.0, -88.85, -39.0 + dz), (nw - 1.0, 0.35, 0.85), mat_idx=0)
    for dx in (-0.5 * nw + 0.55, 0.5 * nw - 0.55):
        _append_box_mat(bm, (dx, -88.85, -39.0), (0.85, 0.35, nh - 1.0), mat_idx=0)
    for dx in (-0.5 * nw + 2.4, 0.5 * nw - 2.4):
        for dz in (-0.5 * nh + 2.4, 0.5 * nh - 2.4):
            _append_sphere_mat(bm, (dx, -89.0, -39.0 + dz), (0.55, 0.35, 0.55), subdiv=1, mat_idx=0)
    obj = _finalize_multimat_object(bm, "PE-NAMEPLATE", col, [mats["Mat_AntiqueBrass"]], smooth=False)
    _tag_part_ids(obj, ["PE-NAMEPLATE", "PE-BRASS-01"])
    return obj


def position_captain_at_station(
    captain_obj: bpy.types.Object,
    station_name: str,
    spec: dict[str, Any],
    hull: HullLines,
) -> tuple[float, float, float, float]:
    """Move `FIG-CAPTAIN-JACKDAW` cleanly onto one of the 3 verified shipboard stations (`helm`, `bowsprit`, `maintop`)."""
    st = spec["sprint5MicroCarvingAndFigures"]["captain"]["stations"][station_name]
    cx, cy = float(st["xMm"]), float(st["yMm"])
    yaw_deg = float(st["yawDeg"])
    if "zMm" in st:
        cz = float(st["zMm"])
    else:
        dk = next(d for d in spec["decksAndOrdnance"]["decks"] if d["id"] == str(st["deckId"]))
        cz = deck_z_at_mm(dk, cx, cy, hull.params_at_x(cx).half_beam_mm)
    captain_obj.location = Vector(pt_mm_to_m(cx, cy, cz))
    captain_obj.rotation_euler = (0.0, 0.0, math.radians(yaw_deg))
    return (cx, cy, cz, yaw_deg)


def add_sprint5_to_scene(
    spec: dict[str, Any] | None = None,
    hull: HullLines | None = None,
    captain_station: str = "helm",
    hide_s2_figurehead_placeholder: bool = False,
) -> dict[str, Any]:
    """Append all Sprint 5 Upgrade Pack A meshes into the active Blender scene."""
    data = spec if spec is not None else load_ship_spec()
    h = hull if hull is not None else HullLines(data)
    mats = build_sprint5_materials()
    col = ensure_collection("Sprint5_MicroSculpts")

    cap_obj = build_captain_mesh_local(data, col, mats)
    cap_pose = position_captain_at_station(cap_obj, captain_station, data, h)

    prop_objs, barrel_tops = build_deck_props_suite(data, h, col, mats)

    mk_cfg = data["sprint5MicroCarvingAndFigures"]["monkey"]
    mk_obj = build_monkey_mesh_local(col, mats)
    host_top = barrel_tops[str(mk_cfg["hostBarrelId"])]
    mk_obj.location = Vector(pt_mm_to_m(*host_top))
    mk_obj.rotation_euler = (0.0, 0.0, math.radians(float(mk_cfg["yawDeg"])))

    fh_obj = build_figurehead_mesh(data, col, mats)
    stern_objs = build_stern_relief_suite(data, h, col, mats)
    boat_obj, oar_objs, chock_objs = build_jolly_boat_assembly(data, h, col, mats)
    np_obj = build_pe_plinth_nameplate(data, col, mats)

    if hide_s2_figurehead_placeholder:
        for nm in ("Hull_Figurehead", "Hull_FigureheadBrassEmblem"):
            old = bpy.data.objects.get(nm)
            if old is not None:
                old.hide_viewport = True
                old.hide_render = True

    bpy.context.view_layer.update()
    all_objs = [cap_obj, mk_obj, fh_obj, *stern_objs, *prop_objs, boat_obj, *oar_objs, *chock_objs, np_obj]
    return {
        "collection": col,
        "objects": all_objs,
        "captain": cap_obj,
        "captainPoseMm": cap_pose,
        "monkey": mk_obj,
        "figurehead": fh_obj,
        "sternReliefs": stern_objs,
        "deckProps": prop_objs,
        "jollyBoat": boat_obj,
        "oars": oar_objs,
        "chocks": chock_objs,
        "nameplate": np_obj,
    }
