"""
Blender 5.3 3D Parametric POB Skeleton & Building Jig Scene Builder (Sprint 1).

Extrudes the EXACT 2D polygons from `blender/skeleton_parts.py` (with all inner
slots, mortises, pin holes, and lightening cutouts via `tessellate_polygon`) into
100% watertight manifold 3D solid meshes at exact physical thicknesses (5.0 mm
Baltic birch plywood, 3.0 mm basswood plywood), applies realistic multi-ply wood
& laser-char edge shaders, adds Sprint 0's ghost hull shell for planking-clearance
verification, and saves `assets/obsidian_pearl_sprint1.blend`.
"""
from __future__ import annotations

import argparse
import os
import sys
from typing import Any

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from build_hull_macro import _build_lofted_hull_shell
from build_silhouette import _add_area_light, _add_camera, reset_scene
from hull_lines import HullLines
from mesh_utils import assign_material, create_tapered_cylinder, ensure_collection, link_object, set_smooth
from ship_spec import ASSETS_DIR, deck_z_at_mm, load_ship_spec, mm_to_m, pt_mm_to_m
from skeleton_parts import Part2D, build_all_sprint1_parts

DEFAULT_SPRINT1_BLEND = os.path.join(ASSETS_DIR, "obsidian_pearl_sprint1.blend")


def _new_bsdf_mat(name: str) -> tuple[bpy.types.Material, bpy.types.NodeTree, bpy.types.ShaderNodeBsdfPrincipled]:
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (220, 0)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat, nt, bsdf


def _make_plywood_face_mat(
    name: str,
    col_light: tuple[float, float, float, float],
    col_dark: tuple[float, float, float, float],
    roughness: float = 0.44,
) -> bpy.types.Material:
    """Create procedural fine-grain Baltic birch or basswood plywood face shader."""
    mat, nt, bsdf = _new_bsdf_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.8, 12.0, 12.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 24.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.62
    noise.inputs["Distortion"].default_value = 1.4
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.clamp_factor = True
    mix.inputs[6].default_value = col_dark
    mix.inputs[7].default_value = col_light
    nt.links.new(noise.outputs["Fac"], mix.inputs[0])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.0008
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Roughness"].default_value = roughness
    return mat


def _make_plywood_edge_mat(
    name: str,
    ply_scale: float,
    base_col: tuple[float, float, float, float],
    bands_dir: str = "X",
) -> bpy.types.Material:
    """Create realistic laser-toasted multi-ply laminated edge shader aligned to sheet thickness."""
    mat, nt, bsdf = _new_bsdf_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = bands_dir
    wave.inputs["Scale"].default_value = ply_scale
    wave.inputs["Distortion"].default_value = 0.25
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

    dark = (base_col[0] * 0.42, base_col[1] * 0.36, base_col[2] * 0.30, 1.0)
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.clamp_factor = True
    mix.inputs[6].default_value = dark
    mix.inputs[7].default_value = base_col
    nt.links.new(wave.outputs["Fac"], mix.inputs[0])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.64
    return mat


def _make_ghost_hull_mat() -> bpy.types.Material:
    """Create translucent Fresnel architectural ghost shader for Sprint 0 outer hull shell."""
    mat = bpy.data.materials.get("Mat_GhostHull") or bpy.data.materials.new(name="Mat_GhostHull")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (560, 0)
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.location = (320, 0)
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    transp.location = (40, 100)
    transp.inputs["Color"].default_value = (0.86, 0.94, 0.98, 1.0)

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (40, -140)
    bsdf.inputs["Base Color"].default_value = (0.14, 0.56, 0.78, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.14
    bsdf.inputs["Emission Color"].default_value = (0.10, 0.45, 0.68, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.35

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.location = (-220, 160)
    lw.inputs["Blend"].default_value = 0.28

    math_mul = nt.nodes.new("ShaderNodeMath")
    math_mul.operation = "MULTIPLY"
    math_mul.location = (20, 260)
    math_mul.inputs[1].default_value = 0.52
    nt.links.new(lw.outputs["Fresnel"], math_mul.inputs[0])

    nt.links.new(math_mul.outputs["Value"], mix.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(bsdf.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def _build_sprint1_materials() -> dict[str, bpy.types.Material]:
    """Build Sprint 1 birch/basswood multi-ply wood, brass pin, bench, and ghost-hull materials."""
    mats: dict[str, bpy.types.Material] = {
        "Mat_BirchFace5mm": _make_plywood_face_mat("Mat_BirchFace5mm", (0.64, 0.48, 0.30, 1.0), (0.48, 0.34, 0.19, 1.0), 0.40),
        "Mat_BirchEdge_YZ": _make_plywood_edge_mat("Mat_BirchEdge_YZ", 240.0, (0.28, 0.16, 0.08, 1.0), "X"),
        "Mat_BirchEdge_XZ": _make_plywood_edge_mat("Mat_BirchEdge_XZ", 240.0, (0.28, 0.16, 0.08, 1.0), "Y"),
        "Mat_BasswoodFace3mm": _make_plywood_face_mat("Mat_BasswoodFace3mm", (0.44, 0.31, 0.18, 1.0), (0.31, 0.21, 0.11, 1.0), 0.46),
        "Mat_BasswoodEdge_XY": _make_plywood_edge_mat("Mat_BasswoodEdge_XY", 260.0, (0.22, 0.13, 0.06, 1.0), "Z"),
        "Mat_BasswoodEdge_YZ": _make_plywood_edge_mat("Mat_BasswoodEdge_YZ", 260.0, (0.22, 0.13, 0.06, 1.0), "X"),
        "Mat_BasswoodEdge_XZ": _make_plywood_edge_mat("Mat_BasswoodEdge_XZ", 260.0, (0.22, 0.13, 0.06, 1.0), "Y"),
        "Mat_SubDeckFace3mm": _make_plywood_face_mat("Mat_SubDeckFace3mm", (0.54, 0.38, 0.22, 1.0), (0.39, 0.26, 0.14, 1.0), 0.42),
        "Mat_GhostHull": _make_ghost_hull_mat(),
    }

    brass, _, b_bsdf = _new_bsdf_mat("Mat_ScarfBrassPin")
    b_bsdf.inputs["Base Color"].default_value = (0.76, 0.54, 0.18, 1.0)
    b_bsdf.inputs["Metallic"].default_value = 0.94
    b_bsdf.inputs["Roughness"].default_value = 0.24
    mats["Mat_ScarfBrassPin"] = brass

    bench, _, s_bsdf = _new_bsdf_mat("Mat_WorkshopMat")
    s_bsdf.inputs["Base Color"].default_value = (0.068, 0.082, 0.098, 1.0)
    s_bsdf.inputs["Roughness"].default_value = 0.84
    mats["Mat_WorkshopMat"] = bench
    return mats


def _map_local_to_ship_mm(
    u: float,
    v: float,
    w: float,
    part: Part2D,
) -> tuple[float, float, float]:
    """Map part-local `(u, v)` + thickness offset `w` into ship 3D `(X, Y, Z)` mm (flat for subdecks before camber)."""
    if part.assembly_plane == "XZ":
        return (u, part.assembly_offset_mm + w, v)
    if part.assembly_plane == "YZ":
        return (part.assembly_offset_mm + w, u, v)
    if part.category == "subdeck":
        return (u, v, w)
    return (u, v, part.assembly_offset_mm + w)


def _subdivide_and_camber_subdeck_bm(
    bm: bmesh.types.BMesh,
    part: Part2D,
    decks_by_id: dict[str, dict[str, Any]],
    hull: HullLines,
    deck_ded: float,
) -> None:
    """Bisect a flat watertight sub-deck across Y & X strips, then project exact parabolic deck camber."""
    dk = decks_by_id[part.metadata["deckId"]]
    # Longitudinal slice planes (explicitly including Y=0 crown, offset clear of hatch edges ±20/±26)
    for y_mm in (-74.0, -60.0, -46.0, -32.0, -10.0, 0.0, 10.0, 32.0, 46.0, 60.0, 74.0):
        geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
        bmesh.ops.bisect_plane(
            bm,
            geom=geom,
            dist=1e-6,
            plane_co=(0.0, mm_to_m(y_mm), 0.0),
            plane_no=(0.0, 1.0, 0.0),
            clear_outer=False,
            clear_inner=False,
        )
    x0_m = float(part.metadata["xMinMm"])
    x1_m = float(part.metadata["xMaxMm"])
    avoid_xs: list[tuple[float, float]] = [(float(mh["xMm"]) - float(mh["rxMm"]) - 2.0, float(mh["xMm"]) + float(mh["rxMm"]) + 2.0) for mh in part.metadata.get("mastHoles", [])]
    x_cur = x0_m + 22.0
    while x_cur < x1_m - 12.0:
        if not any(lo <= x_cur <= hi for lo, hi in avoid_xs):
            geom = list(bm.verts) + list(bm.edges) + list(bm.faces)
            bmesh.ops.bisect_plane(
                bm,
                geom=geom,
                dist=1e-6,
                plane_co=(mm_to_m(x_cur), 0.0, 0.0),
                plane_no=(1.0, 0.0, 0.0),
                clear_outer=False,
                clear_inner=False,
            )
        x_cur += 22.0

    bmesh.ops.triangulate(bm, faces=bm.faces)
    bmesh.ops.dissolve_degenerate(bm, dist=1e-4, edges=bm.edges)

    half_t = 0.5 * part.thickness_mm
    for v in bm.verts:
        x_mm = v.co.x * 1000.0
        y_mm = v.co.y * 1000.0
        w_mm = v.co.z * 1000.0  # -half_t on underside, +half_t on topside
        p = hull.params_at_x(x_mm)
        z_bot = deck_z_at_mm(dk, x_mm, y_mm, p.half_beam_mm) - deck_ded + 0.08
        v.co.z = mm_to_m(z_bot + half_t + w_mm)


def _remove_collinear_2d(pts: list[tuple[float, float]], eps: float = 1e-5) -> list[tuple[float, float]]:
    """Remove redundant collinear vertices on straight edges so tessellation produces zero-area-free meshes."""
    cur = list(pts)
    changed = True
    while changed and len(cur) > 3:
        changed = False
        nxt: list[tuple[float, float]] = []
        n = len(cur)
        for i in range(n):
            a = cur[(i - 1) % n]
            b = cur[i]
            c = cur[(i + 1) % n]
            v1x, v1y = b[0] - a[0], b[1] - a[1]
            v2x, v2y = c[0] - b[0], c[1] - b[1]
            l1 = (v1x * v1x + v1y * v1y) ** 0.5
            l2 = (v2x * v2x + v2y * v2y) ** 0.5
            if l1 < eps or l2 < eps:
                changed = True
                continue
            cross = abs(v1x * v2y - v1y * v2x) / (l1 * l2)
            dot = (v1x * v2x + v1y * v2y) / (l1 * l2)
            if cross < 1e-4 and dot > 0.0:
                changed = True
                continue
            nxt.append(b)
        cur = nxt
    return cur


def _tri_area2_2d(pts: list[tuple[float, float]], a: int, b: int, c: int) -> float:
    ax, ay = pts[a]
    bx, by = pts[b]
    cx, cy = pts[c]
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def _fix_degenerate_tris_2d(
    pts: list[tuple[float, float]],
    tris: list[tuple[int, int, int]],
) -> list[tuple[int, int, int]]:
    """Eliminate collinear zero-area ear-clipping triangles by flipping their longest shared diagonal."""
    cur = [tuple(t) for t in tris]
    for _ in range(len(cur) + 4):
        fixed_any = False
        # Build directed-edge -> triangle-index lookup (orient all tris CCW first)
        oriented: list[tuple[int, int, int]] = []
        for a, b, c in cur:
            oriented.append((a, b, c) if _tri_area2_2d(pts, a, b, c) >= 0.0 else (a, c, b))
        cur = oriented

        edge_to_tri: dict[tuple[int, int], int] = {}
        for idx, (a, b, c) in enumerate(cur):
            edge_to_tri[(a, b)] = idx
            edge_to_tri[(b, c)] = idx
            edge_to_tri[(c, a)] = idx

        for idx, (a, b, c) in enumerate(cur):
            if abs(_tri_area2_2d(pts, a, b, c)) > 1e-4:
                continue
            # Longest edge (u, v) spans the collinear middle vertex m
            edges = [((a, b), c), ((b, c), a), ((c, a), b)]
            edges.sort(key=lambda item: (pts[item[0][0]][0] - pts[item[0][1]][0]) ** 2 + (pts[item[0][0]][1] - pts[item[0][1]][1]) ** 2, reverse=True)
            for (u, v), m in edges:
                adj = edge_to_tri.get((v, u))
                if adj is None or adj == idx:
                    continue
                ta, tb, tc = cur[adj]
                d = next(k for k in (ta, tb, tc) if k != u and k != v)
                # Flip diagonal (u, v) -> (m, d)
                cur[idx] = (u, m, d)
                cur[adj] = (m, v, d)
                fixed_any = True
                break
            if fixed_any:
                break
        if not fixed_any:
            break
    return cur


def extrude_part2d_to_object(
    part: Part2D,
    col: bpy.types.Collection,
    mat_face: bpy.types.Material,
    mat_edge: bpy.types.Material,
    decks_by_id: dict[str, dict[str, Any]],
    hull: HullLines,
    deck_ded: float,
) -> bpy.types.Object:
    """Extrude a closed 2D part polygon with arbitrary holes into a strictly watertight 3D mesh."""
    loops_2d: list[list[tuple[float, float]]] = [_remove_collinear_2d(list(part.outer_loop))] + [
        _remove_collinear_2d(list(h)) for h in part.inner_loops
    ]
    poly_vecs = [[Vector((u, v)) for u, v in loop] for loop in loops_2d]
    raw_tris = tessellate_polygon(poly_vecs)
    if not raw_tris:
        raise RuntimeError(f"tessellate_polygon failed for {part.part_id}")

    flat_uv: list[tuple[float, float]] = []
    loop_ranges: list[tuple[int, int]] = []
    for loop in loops_2d:
        start = len(flat_uv)
        flat_uv.extend(loop)
        loop_ranges.append((start, len(loop)))
    tris = _fix_degenerate_tris_2d(flat_uv, raw_tris)

    half_t = 0.5 * part.thickness_mm
    bm = bmesh.new()
    v_bot = [bm.verts.new(pt_mm_to_m(*_map_local_to_ship_mm(u, v, -half_t, part))) for u, v in flat_uv]
    v_top = [bm.verts.new(pt_mm_to_m(*_map_local_to_ship_mm(u, v, +half_t, part))) for u, v in flat_uv]

    cap_faces: list[bmesh.types.BMFace] = []
    for a, b, c in tris:
        try:
            f_top = bm.faces.new((v_top[a], v_top[b], v_top[c]))
            f_top.material_index = 0
            cap_faces.append(f_top)
        except ValueError:
            pass
        try:
            f_bot = bm.faces.new((v_bot[c], v_bot[b], v_bot[a]))
            f_bot.material_index = 0
            cap_faces.append(f_bot)
        except ValueError:
            pass

    for start, count in loop_ranges:
        for i in range(count):
            k0 = start + i
            k1 = start + ((i + 1) % count)
            try:
                f_side = bm.faces.new((v_bot[k0], v_bot[k1], v_top[k1], v_top[k0]))
                f_side.material_index = 1
            except ValueError:
                pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.beautify_fill(bm, faces=cap_faces, method="ANGLE")
    bmesh.ops.dissolve_degenerate(bm, dist=1e-7, edges=bm.edges)
    if part.category == "subdeck" and "deckId" in part.metadata:
        _subdivide_and_camber_subdeck_bm(bm, part, decks_by_id, hull, deck_ded)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(part.part_id)
    bm.to_mesh(mesh)
    bm.free()
    set_smooth(mesh, False)
    mesh.update()

    obj = bpy.data.objects.new(part.part_id, mesh)
    link_object(obj, col)
    obj.data.materials.append(mat_face)
    obj.data.materials.append(mat_edge)
    return obj


def _setup_sprint1_studio_and_cameras(mats: dict[str, bpy.types.Material]) -> bpy.types.Collection:
    """Create bright, crisp craftsman workshop lighting & 4 Sprint 1 showcase cameras."""
    col = ensure_collection("Studio_Sprint1")
    scene = bpy.context.scene

    world = bpy.data.worlds.new("Sprint1_CraftStudioWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.14, 0.16, 0.19, 1.0)
    bg.inputs["Strength"].default_value = 0.65
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Workbench mat flush under jig gate stiffening ribs (Z = -11.0 mm)
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0.0, 0.0, mm_to_m(-11.0)))
    bench = bpy.context.active_object
    bench.name = "Studio_Workbench"
    link_object(bench, col)
    assign_material(bench, mats["Mat_WorkshopMat"])

    # Clean 3-point + soft fill workshop lighting tailored for pale Baltic birch & laser-cut edges
    _add_area_light("S1_KeyLight", (0.95, -1.15, 1.10), (0.0, 0.0, 0.10), 115.0, (1.0, 0.96, 0.90), 1.0, 0.8, col)
    _add_area_light("S1_RimLight", (-0.45, 1.20, 1.05), (0.0, 0.0, 0.12), 95.0, (0.82, 0.91, 1.0), 1.4, 0.65, col)
    _add_area_light("S1_FrontFill", (1.25, 0.65, 0.65), (0.05, 0.0, 0.12), 55.0, (1.0, 0.95, 0.88), 0.9, 0.7, col)
    _add_area_light("S1_TopSoft", (0.0, 0.0, 1.45), (0.0, 0.0, 0.10), 50.0, (0.96, 0.97, 1.0), 1.6, 1.0, col)

    cam1 = _add_camera("Cam_S1_01_HeroInJig", (0.82, -0.82, 0.44), (-0.02, 0.0, 0.09), col, lens_mm=46.0)
    _add_camera("Cam_S1_02_Exploded", (1.06, -1.16, 0.68), (-0.01, 0.0, 0.23), col, lens_mm=38.0)
    _add_camera("Cam_S1_03_InterlockMacro", (0.16, -0.34, 0.21), (-0.032, 0.0, 0.088), col, lens_mm=56.0)
    _add_camera("Cam_S1_04_GhostHull", (0.78, -0.78, 0.36), (-0.01, 0.0, 0.115), col, lens_mm=48.0)
    scene.camera = cam1

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    scene.view_settings.exposure = 0.0
    return col


def set_sprint1_view_mode(exploded: bool = False, show_ghost: bool = False, show_jig: bool = True) -> None:
    """Toggle exploded assembly offsets, ghost hull visibility, and jig visibility cleanly."""
    # Keep BuildingJig seated flat on workbench (Z=0) and lift skeleton layers cleanly above it!
    col_offsets = {
        "BuildingJig": (0.0, 0.0, 0.0),
        "Skeleton_Bulkheads": (0.0, 0.0, 0.220 if exploded else 0.0),
        "Skeleton_SubDecks": (0.0, 0.0, 0.365 if exploded else 0.0),
    }
    for col_name, loc in col_offsets.items():
        col = bpy.data.collections.get(col_name)
        if col:
            for obj in col.objects:
                obj.location = Vector(loc)
                obj.hide_render = False
                obj.hide_viewport = False

    col_bb = bpy.data.collections.get("Skeleton_Backbone")
    if col_bb:
        for obj in col_bb.objects:
            obj.scale = Vector((1.0, 1.0, 1.0))
            if obj.name.startswith("K-02"):
                obj.location = Vector((0.0, 0.0, 0.055 if exploded else 0.0))
            elif obj.name == "K-01D-L":
                obj.location = Vector((0.0, 0.042 if exploded else 0.0, 0.110 if exploded else 0.0))
            elif obj.name == "K-01D-R":
                obj.location = Vector((0.0, -0.042 if exploded else 0.0, 0.110 if exploded else 0.0))
            else:
                obj.location = Vector((0.0, 0.0, 0.110 if exploded else 0.0))

    col_str = bpy.data.collections.get("Skeleton_Stringers")
    if col_str:
        for obj in col_str.objects:
            obj.hide_render = False
            obj.hide_viewport = False
            if not exploded:
                obj.location = Vector((0.0, 0.0, 0.0))
            else:
                sgn = 1.0 if "-P" in obj.name else -1.0
                dz = 0.305 if "STR-UP" in obj.name else 0.255
                obj.location = Vector((0.0, sgn * 0.038, dz))

    col_jig = bpy.data.collections.get("BuildingJig")
    if col_jig:
        for obj in col_jig.objects:
            obj.hide_render = not show_jig
            obj.hide_viewport = not show_jig

    col_ghost = bpy.data.collections.get("GhostHull")
    if col_ghost:
        for obj in col_ghost.objects:
            obj.hide_render = not show_ghost
            obj.hide_viewport = not show_ghost


def build_sprint1_scene(save_blend_path: str | None = DEFAULT_SPRINT1_BLEND) -> dict[str, Any]:
    """Build complete Sprint 1 3D POB skeleton + jig + ghost-hull Blender scene from SSOT."""
    spec = load_ship_spec()
    hull = HullLines(spec)
    parts = build_all_sprint1_parts(spec)
    decks_by_id = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    deck_ded = float(spec["sprint1Fabrication"]["tolerancesMm"]["deckTotalDeductionMm"])

    reset_scene()
    mats = _build_sprint1_materials()

    cols = {
        "backbone": ensure_collection("Skeleton_Backbone"),
        "keel_external": ensure_collection("Skeleton_Backbone"),
        "bulkhead": ensure_collection("Skeleton_Bulkheads"),
        "stringer": ensure_collection("Skeleton_Stringers"),
        "subdeck": ensure_collection("Skeleton_SubDecks"),
        "jig": ensure_collection("BuildingJig"),
    }

    created_names: list[str] = []
    for part in parts:
        col = cols[part.category]
        if abs(part.thickness_mm - 5.0) < 0.05:
            m_face = mats["Mat_BirchFace5mm"]
            m_edge = mats["Mat_BirchEdge_YZ"] if part.assembly_plane == "YZ" else mats["Mat_BirchEdge_XZ"]
        elif part.category == "subdeck":
            m_face = mats["Mat_SubDeckFace3mm"]
            m_edge = mats["Mat_BasswoodEdge_XY"]
        else:
            m_face = mats["Mat_BasswoodFace3mm"]
            m_edge = mats.get(f"Mat_BasswoodEdge_{part.assembly_plane}", mats["Mat_BasswoodEdge_XY"])
        extrude_part2d_to_object(part, col, m_face, m_edge, decks_by_id, hull, deck_ded)
        created_names.append(part.part_id)

    # Four burnished brass alignment pins through K-01D-L/R + K-01A/B scarf joint
    sc = spec["sprint1Fabrication"]["backboneScarfMm"]
    for idx, (px, pz) in enumerate(sc["pinHoleCoordsXZ"], start=1):
        create_tapered_cylinder(
            f"Pin_Scarf_{idx:02d}",
            pt_mm_to_m(float(px), -8.5, float(pz)),
            pt_mm_to_m(float(px), 8.5, float(pz)),
            mm_to_m(1.5),
            mm_to_m(1.5),
            cols["backbone"],
            mats["Mat_ScarfBrassPin"],
            segments=14,
            smooth=True,
        )

    # Translucent Sprint 0 ghost hull shell for Shot 04 planking-allowance proof
    col_ghost = ensure_collection("GhostHull")
    _build_lofted_hull_shell(hull, col_ghost, mats["Mat_GhostHull"])
    set_sprint1_view_mode(exploded=False, show_ghost=False, show_jig=True)

    _setup_sprint1_studio_and_cameras(mats)
    bpy.context.view_layer.update()

    if save_blend_path:
        os.makedirs(os.path.dirname(os.path.abspath(save_blend_path)), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=save_blend_path)

    print(f"Built Sprint 1 3D skeleton scene: {len(created_names)} extruded structural parts + 4 scarf pins + GhostHull.")
    return {"partCount": len(created_names), "partNames": created_names, "blendPath": save_blend_path}


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Build DreamShipyard Sprint 1 3D POB skeleton Blender scene.")
    parser.add_argument("--out-blend", default=DEFAULT_SPRINT1_BLEND, help="Output .blend path")
    parser.add_argument("--no-save", action="store_true", help="Build without saving .blend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    build_sprint1_scene(save_blend_path=None if args.no_save else args.out_blend)
