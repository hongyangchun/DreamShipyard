"""
Blender 5.3 3D High-Detail Double-Planked Hull, Cambered Cutaway Decks,
Stern Castle & 3 Pierced Brass Lanterns, 28-Gun Ordnance & Fittings Scene Builder (Sprint 2).

Reuses the actual Sprint 1 Baltic birch skeleton internally underneath the planking
and visible inside the removable midships deck cutaway (`DK-CUTAWAY-MAIN`).
All meshes are watertight manifold and every object is tagged with registered Sprint 2 Part IDs.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from typing import Any

import bmesh
import bpy
from mathutils import Vector

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from build_hull_macro import _append_profile_extrusion_bm, _build_headrails_and_figurehead
from build_silhouette import _add_area_light, _add_camera, reset_scene
from build_skeleton import extrude_part2d_to_object
from build_sprint2_ordnance import _tag_part_ids, build_sprint2_deck_furniture, build_sprint2_ordnance
from build_stern_and_deck import _append_closed_grid_slab_bm, _build_display_cradle, _transom_half_w_at_z, _transom_x_at_z
from hull_lines import HullLines
from mesh_utils import (
    append_box_bm,
    append_tapered_cylinder_bm,
    append_tube_along_points_bm,
    assign_material,
    ensure_collection,
    finish_bmesh_object,
    link_object,
    set_smooth,
)
from ship_spec import ASSETS_DIR, deck_z_at_mm, lerp, load_ship_spec, mm_to_m, pt_mm_to_m
from skeleton_parts import Part2D, build_all_sprint1_parts, ensure_ccw
from sprint2_materials import build_sprint2_materials

DEFAULT_SPRINT2_BLEND = os.path.join(ASSETS_DIR, "obsidian_pearl_sprint2.blend")


def _trim_bulkhead_for_sprint2(part: Part2D, decks_by_id: dict[str, dict[str, Any]], hull: HullLines, is_cutaway: bool) -> Part2D:
    """Trim temporary Sprint 1 bulwark horns cleanly below deck level; open cutaway stations below DK-01."""
    x_mm = float(part.metadata["stationXMm"])
    p = hull.params_at_x(x_mm)
    dk_lo = decks_by_id["DK-01_lower_gundeck"]
    z_cap = (deck_z_at_mm(dk_lo, x_mm, 0.0, p.half_beam_mm) - 3.8) if is_cutaway else (float(part.metadata["zDeckCenterBotMm"]) - 0.6)
    # Build clean closed outer contour clipped below z_cap
    stbd = [(y, z) for y, z in part.metadata["hullOuterCurveSampled"] if z < z_cap - 0.5]
    if len(stbd) < 3:
        return part
    y_top = stbd[-1][0]
    stbd.append((y_top, z_cap))
    ks = part.metadata["keelSlot"]
    half_sw = 0.5 * float(ks["widthMm"])
    z_sp = min(float(ks["zTopMm"]), z_cap - 5.0)
    port = [(-y, z) for y, z in reversed(stbd)]
    slot = [(-half_sw, stbd[0][1]), (-half_sw, z_sp), (half_sw, z_sp), (half_sw, stbd[0][1])]
    outer = ensure_ccw(stbd + [(-y_top, z_cap)] + port + slot)
    # Keep inner cutouts strictly below z_cap - 4.0mm
    inners = [h for h in part.inner_loops if max(pt[1] for pt in h) < z_cap - 4.5]
    return Part2D(
        part_id=part.part_id,
        category=part.category,
        thickness_mm=part.thickness_mm,
        material=part.material,
        outer_loop=outer,
        inner_loops=inners,
        assembly_plane=part.assembly_plane,
        assembly_offset_mm=part.assembly_offset_mm,
        metadata=part.metadata,
    )


def _build_internal_sprint1_skeleton(
    spec: dict[str, Any],
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Collection:
    """Reuse actual Sprint 1 Baltic birch keel spine, lower stringers & bulkheads inside Sprint 2 hull."""
    col = ensure_collection("Sprint2_InternalSkeleton")
    parts = build_all_sprint1_parts(spec)
    decks_by_id = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    deck_ded = float(spec["sprint1Fabrication"]["tolerancesMm"]["deckTotalDeductionMm"])
    cutaway_bhs = {"BH-07", "BH-08", "BH-09", "BH-10"}
    lower_deck_bhs = {f"BH-{i:02d}" for i in range(4, 14)}

    for part in parts:
        if part.category in ("jig", "subdeck", "keel_external"):
            continue
        if part.part_id.startswith("STR-UP"):
            continue
        use_part = part
        if part.category == "bulkhead":
            use_part = _trim_bulkhead_for_sprint2(part, decks_by_id, hull, is_cutaway=(part.part_id in lower_deck_bhs))
        elif part.part_id in ("K-01A", "K-01B"):
            # Clip false keel spine cleanly below lower gun deck in midships & below bow beakhead grating
            dk_lo = decks_by_id["DK-01_lower_gundeck"]
            clipped = []
            for x, z in part.outer_loop:
                if -220.0 <= x <= 220.0:
                    z = min(z, deck_z_at_mm(dk_lo, x, 0.0, 90.0) - 4.0)
                elif x > 340.0:
                    z = min(z, 196.0)
                clipped.append((x, z))
            inners = [h for h in part.inner_loops if max(pt[1] for pt in h) < 102.0]
            use_part = Part2D(
                part_id=part.part_id,
                category=part.category,
                thickness_mm=part.thickness_mm,
                material=part.material,
                outer_loop=ensure_ccw(clipped),
                inner_loops=inners,
                assembly_plane=part.assembly_plane,
                assembly_offset_mm=part.assembly_offset_mm,
                metadata=part.metadata,
            )

        m_face = mats["Mat_BirchFace5mm"]
        m_edge = mats["Mat_BirchEdge_YZ"] if use_part.assembly_plane == "YZ" else mats["Mat_BirchEdge_XZ"]
        obj = extrude_part2d_to_object(use_part, col, m_face, m_edge, decks_by_id, hull, deck_ded)
        obj.name = f"Skel_{part.part_id}"
        _tag_part_ids(obj, ["PLK-1-LOWER"])

    # Visible Sprint 1 5mm Baltic birch cutaway bulkhead frames & knees inside BH-07..BH-10 bay (clear of cannons & ropes!)
    dk_lo = decks_by_id["DK-01_lower_gundeck"]
    dk_w = decks_by_id["DK-02_weather_deck"]
    # 1. Fore & aft cutaway bay birch frame bulkheads (X=+67.5 & X=-51.5) with wide central passage arch
    for tag, x_fr, y_lo_f, y_hi_f in (
        ("Skel_Rib_CutFore", 67.2, -62.5, 62.5),
        ("Skel_Rib_CutAft", -51.2, -62.5, -18.5),
    ):
        p = hull.params_at_x(x_fr)
        bm_f = bmesh.new()
        z_bot = deck_z_at_mm(dk_lo, x_fr, 40.0, p.half_beam_mm) + 0.35
        z_top = deck_z_at_mm(dk_w, x_fr, 62.5, p.half_beam_mm) - 3.6
        if tag == "Skel_Rib_CutFore":
            for yc in (-53.5, 53.5):
                append_box_bm(bm_f, pt_mm_to_m(x_fr, yc, 0.5 * (z_bot + z_top)), (mm_to_m(5.0), mm_to_m(16.0), mm_to_m(z_top - z_bot)))
            append_box_bm(bm_f, pt_mm_to_m(x_fr, 0.0, z_top - 3.6), (mm_to_m(5.0), mm_to_m(91.0), mm_to_m(7.2)))
        else:
            append_box_bm(bm_f, pt_mm_to_m(x_fr, 0.5 * (y_lo_f + y_hi_f), 0.5 * (z_bot + z_top)), (mm_to_m(5.0), mm_to_m(y_hi_f - y_lo_f - 1.5), mm_to_m(z_top - z_bot)))
        ob_f = finish_bmesh_object(bm_f, tag, col, mats["Mat_BirchFace5mm"], smooth=False)
        _tag_part_ids(ob_f, ["PLK-1-LOWER"])

    # 2. Midships BH-08 (X=+30) & BH-09 (X=-14) birch cutaway wall ribs & knees (strictly clear of GUN-L4/L5 at |Y|>=68)
    for tag, x_st, ys_ribs in (
        ("Skel_Rib_BH-08", 30.0, (-60.5, 60.5)),
        ("Skel_Rib_BH-09", -14.0, (-60.5, -21.5)),
    ):
        p = hull.params_at_x(x_st)
        bm_r = bmesh.new()
        for yr in ys_ribs:
            zb = deck_z_at_mm(dk_lo, x_st, yr, p.half_beam_mm) + 0.35
            zt = deck_z_at_mm(dk_w, x_st, yr, p.half_beam_mm) - 4.0
            append_box_bm(bm_r, pt_mm_to_m(x_st, yr, 0.5 * (zb + zt)), (mm_to_m(5.0), mm_to_m(6.4), mm_to_m(zt - zb)))
            # Lower floor knee gusset resting cleanly on DK-01
            inward = 1.0 if yr < 0 else -1.0
            append_box_bm(bm_r, pt_mm_to_m(x_st, yr + inward * 6.0, zb + 3.2), (mm_to_m(5.0), mm_to_m(5.4), mm_to_m(6.4)))
        ob_r = finish_bmesh_object(bm_r, tag, col, mats["Mat_BirchFace5mm"], smooth=False)
        _tag_part_ids(ob_r, ["PLK-1-LOWER"])
    _ = cutaway_bhs
    return col


def _build_uv_planked_hull_shell(
    hull: HullLines,
    col: bpy.types.Collection,
    mat_hull: bpy.types.Material,
) -> bpy.types.Object:
    """Build watertight manifold double-planked hull shell with explicit along-strake UVs."""
    grid = hull.loft_grid(num_x=84, num_z=36)
    nx, nz = len(grid), len(grid[0])
    wall_mm = 2.02  # fits cleanly outside Sprint 1 bulkheads (-2.10mm) with 0.08mm glue clearance

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    def add_side(sign: float, inner: bool) -> list[list[bmesh.types.BMVert]]:
        vgrid: list[list[bmesh.types.BMVert]] = []
        for i in range(nx):
            col_v: list[bmesh.types.BMVert] = []
            for j in range(nz):
                x_mm, y_mm, z_mm = grid[i][j]
                if inner:
                    t_w = min(wall_mm, 0.50 * y_mm)
                    y_eff = max(0.55, y_mm - t_w)
                    z_eff = z_mm + 1.4 * max(0.0, 1.0 - j / 3.0) - (0.2 if j == nz - 1 else 0.0)
                else:
                    y_eff, z_eff = y_mm, z_mm
                col_v.append(bm.verts.new(pt_mm_to_m(x_mm, sign * y_eff, z_eff)))
            vgrid.append(col_v)
        return vgrid

    p_out, s_out = add_side(1.0, False), add_side(-1.0, False)
    p_in, s_in = add_side(1.0, True), add_side(-1.0, True)

    loops: list[list[bmesh.types.BMVert]] = []
    v_coords: list[float] = []
    for j in range(nz):
        v_coords.append(j / max(1, nz - 1))
    loop_vs = v_coords + list(reversed(v_coords)) + v_coords + list(reversed(v_coords))
    for i in range(nx):
        loops.append(s_out[i] + list(reversed(s_in[i])) + p_in[i] + list(reversed(p_out[i])))

    m_loop = len(loops[0])
    for i in range(nx - 1):
        l0, l1 = loops[i], loops[i + 1]
        u0 = (grid[i][0][0] + 380.0) / 1000.0
        u1 = (grid[i + 1][0][0] + 380.0) / 1000.0
        for k in range(m_loop):
            kn = (k + 1) % m_loop
            f = bm.faces.new((l0[k], l1[k], l1[kn], l0[kn]))
            v0, v1 = loop_vs[k], loop_vs[kn]
            uv_pts = ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
            for lp, uv in zip(f.loops, uv_pts):
                lp[uv_layer].uv = uv

    for end_idx, flip in ((0, False), (nx - 1, True)):
        u_end = (grid[end_idx][0][0] + 380.0) / 1000.0
        for j in range(nz - 1):
            for quad in (
                (s_out[end_idx][j], s_out[end_idx][j + 1], s_in[end_idx][j + 1], s_in[end_idx][j]),
                (p_out[end_idx][j], p_in[end_idx][j], p_in[end_idx][j + 1], p_out[end_idx][j + 1]),
            ):
                f = bm.faces.new(tuple(reversed(quad)) if flip else quad)
                for lp in f.loops:
                    lp[uv_layer].uv = (u_end, j / max(1, nz - 1))
        qf = (s_out[end_idx][0], s_in[end_idx][0], p_in[end_idx][0], p_out[end_idx][0])
        f = bm.faces.new(tuple(reversed(qf)) if flip else qf)
        for lp in f.loops:
            lp[uv_layer].uv = (u_end, 0.0)

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("Hull_DoublePlankedShell")
    bm.to_mesh(mesh)
    bm.free()
    set_smooth(mesh, True)
    mesh.update()
    obj = bpy.data.objects.new("Hull_DoublePlankedShell", mesh)
    link_object(obj, col)
    assign_material(obj, mat_hull)
    _tag_part_ids(obj, ["PLK-2-GARBOARD", "PLK-2-LOWER", "PLK-2-UPPER", "PLK-1-GARBOARD", "PLK-1-LOWER", "PLK-1-UPPER"])
    return obj


def _build_wales_keel_rudder_and_figurehead(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build proud chamfered rubbing wales (WALE-1/2), external keel/stem, rudder, pintles & figurehead."""
    pr = spec["principalDimensionsMm"]
    ks = spec["hullLines"]["keel"]
    x_aft, x_fore = float(pr["xSternpostAft"]), float(pr["xStempostFore"])
    half_k = 0.5 * float(ks["thicknessMm"])

    # 1. Rubbing Wales WALE-1 & WALE-2 (flush-embedded chamfered beams tapering cleanly into stem/sternpost)
    for wale in spec["sprint2HullAndFittings"]["doubleHullPlankingMm"]["rubbingWales"]:
        bm_w = bmesh.new()
        uv_l = bm_w.loops.layers.uv.new("UVMap")
        t_mm, w_mm = float(wale["thicknessMm"]), float(wale["widthMm"])
        z_mid, sf = float(wale["zMidMm"]), float(wale["sheerFactor"])
        for sign in (1.0, -1.0):
            rings: list[list[bmesh.types.BMVert]] = []
            n_w = 72
            xs_w = [lerp(x_aft + 5.0, 336.0, i / (n_w - 1)) for i in range(n_w)]
            for idx_w, x in enumerate(xs_w):
                p = hull.params_at_x(x)
                zc = z_mid + sf * (p.z_sheer_mm - 178.0)
                yh = max(
                    hull.half_breadth_from_params(p, zc - 0.5 * w_mm),
                    hull.half_breadth_from_params(p, zc),
                    hull.half_breadth_from_params(p, zc + 0.5 * w_mm),
                )
                dydx = abs(hull.half_breadth_at(min(x + 2.0, x_fore), zc) - hull.half_breadth_at(max(x - 2.0, x_aft), zc)) / 4.0
                # Fair both aft sternpost seating & bow nose smoothly into the hull planking
                fade_aft = min(1.0, idx_w / 4.0)
                fade_bow = min(1.0, (n_w - 1 - idx_w) / 6.0)
                t_eff = lerp(0.28, t_mm, min(fade_aft, fade_bow))
                off_y = -0.15 + 0.45 * dydx
                prof = [
                    (off_y, -0.50 * w_mm),
                    (off_y + t_eff * 0.72 + 0.15, -0.50 * w_mm),
                    (off_y + t_eff + 0.15, -0.32 * w_mm),
                    (off_y + t_eff + 0.15, +0.32 * w_mm),
                    (off_y + t_eff * 0.72 + 0.15, +0.50 * w_mm),
                    (off_y, +0.50 * w_mm),
                ]
                ring = [bm_w.verts.new(pt_mm_to_m(x, sign * (yh + dy), zc + dz)) for dy, dz in prof]
                rings.append(ring)
            for i in range(len(rings) - 1):
                r0, r1 = rings[i], rings[i + 1]
                u0, u1 = (xs_w[i] + 380.0) / 1000.0, (xs_w[i + 1] + 380.0) / 1000.0
                for s in range(6):
                    sn = (s + 1) % 6
                    f = bm_w.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
                    for lp, uv in zip(f.loops, ((u0, s / 6.0), (u0, sn / 6.0), (u1, sn / 6.0), (u1, s / 6.0))):
                        lp[uv_l].uv = uv
            f_aft = bm_w.faces.new(list(reversed(rings[0])))
            f_fore = bm_w.faces.new(rings[-1])
            for f_cap, u_cap in ((f_aft, 0.04), (f_fore, 0.72)):
                for lp in f_cap.loops:
                    lp[uv_l].uv = (u_cap, 0.50)
        obj_w = finish_bmesh_object(bm_w, str(wale["id"]), col, mats["Mat_S2_WalnutWale"], smooth=False)
        _tag_part_ids(obj_w, [str(wale["id"])])

    # 2. External Keel, Stempost & Knee of the Head + Tapered Rudder + Brass Pintles
    bm_k = bmesh.new()
    _append_profile_extrusion_bm(bm_k, hull.keel_backbone_profile_xz(), half_k)
    _append_profile_extrusion_bm(bm_k, hull.knee_of_head_profile_xz(), half_k * 0.85)
    obj_k = finish_bmesh_object(bm_k, "Hull_KeelAndStem", col, mats["Mat_CharredOakTrim"], smooth=False)
    _tag_part_ids(obj_k, ["PLK-2-GARBOARD"])

    bm_r = bmesh.new()
    ht = 0.45 * float(ks["sternpostThicknessMm"])
    rud_xz = hull.rudder_profile_xz()
    stbd = [bm_r.verts.new(pt_mm_to_m(x, -ht * tap, z)) for (x, z), tap in zip(rud_xz, (1.0, 0.65, 0.75, 1.0))]
    port = [bm_r.verts.new(pt_mm_to_m(x, ht * tap, z)) for (x, z), tap in zip(rud_xz, (1.0, 0.65, 0.75, 1.0))]
    bm_r.faces.new(stbd)
    bm_r.faces.new(list(reversed(port)))
    for a in range(4):
        b = (a + 1) % 4
        bm_r.faces.new((stbd[a], port[a], port[b], stbd[b]))
    obj_r = finish_bmesh_object(bm_r, "Hull_Rudder", col, mats["Mat_CharredOakTrim"], smooth=False)
    _tag_part_ids(obj_r, ["PLK-2-LOWER"])

    bm_p = bmesh.new()
    kw = mm_to_m(float(ks["thicknessMm"]))
    for zm in (22.0, 52.0, 82.0, 110.0):
        append_box_bm(bm_p, pt_mm_to_m(x_aft - 4.0, 0.0, zm), (mm_to_m(22.0), kw * 1.18, mm_to_m(3.4)))
    obj_p = finish_bmesh_object(bm_p, "FIT-RUDDER-PINTLES", col, mats["Mat_AntiqueBrass"], smooth=False)
    _tag_part_ids(obj_p, ["FIT-RUDDER-PINTLES"])

    # 3. Sculpted Winged-Maiden Figurehead, Gilded Trailboards & Beakhead Headrails (reuse Sprint 0 sculpted curves)
    _build_headrails_and_figurehead(hull, col, mats)
    for nm, pid in (
        ("Hull_BeakheadAndHeadrails", "FIT-HEADRAILS"),
        ("Hull_BeakheadGrating", "FIT-HEADRAILS"),
        ("Hull_Figurehead", "FIT-FIGUREHEAD"),
        ("Hull_FigureheadBrassEmblem", "FIT-FIGUREHEAD"),
    ):
        ob = bpy.data.objects.get(nm)
        if ob is not None:
            _tag_part_ids(ob, [pid])


def _append_cambered_deck_slab_bm(
    bm: bmesh.types.BMesh,
    uv_layer: Any,
    dk: dict[str, Any],
    hull: HullLines,
    x0: float,
    x1: float,
    y_lo_fn: Any,
    y_hi_fn: Any,
    thick_mm: float = 3.0,
    nx: int = 16,
    ny: int = 10,
) -> None:
    """Append a strictly watertight cambered deck slab with along-plank UV coordinates `(x/1000, y/1000)`."""
    top_g: list[list[bmesh.types.BMVert]] = []
    bot_g: list[list[bmesh.types.BMVert]] = []
    uv_g: list[list[tuple[float, float]]] = []
    for ix in range(nx):
        x = lerp(x0, x1, ix / max(1, nx - 1))
        hb_hull = hull.params_at_x(x).half_beam_mm
        ylo, yhi = y_lo_fn(x), y_hi_fn(x)
        if yhi <= ylo + 0.5:
            yhi = ylo + 0.5
        t_row, b_row, u_row = [], [], []
        for iy in range(ny):
            y = lerp(ylo, yhi, iy / max(1, ny - 1))
            z_top = deck_z_at_mm(dk, x, y, hb_hull)
            t_row.append(bm.verts.new(pt_mm_to_m(x, y, z_top)))
            b_row.append(bm.verts.new(pt_mm_to_m(x, y, z_top - thick_mm)))
            u_row.append(((x + 380.0) / 1000.0, y / 1000.0))
        top_g.append(t_row)
        bot_g.append(b_row)
        uv_g.append(u_row)

    def add_quad(vs: tuple[bmesh.types.BMVert, ...], uvs: tuple[tuple[float, float], ...]) -> None:
        f = bm.faces.new(vs)
        for lp, uv in zip(f.loops, uvs):
            lp[uv_layer].uv = uv

    for i in range(nx - 1):
        for j in range(ny - 1):
            add_quad((top_g[i][j], top_g[i + 1][j], top_g[i + 1][j + 1], top_g[i][j + 1]), (uv_g[i][j], uv_g[i + 1][j], uv_g[i + 1][j + 1], uv_g[i][j + 1]))
            add_quad((bot_g[i][j], bot_g[i][j + 1], bot_g[i + 1][j + 1], bot_g[i + 1][j]), (uv_g[i][j], uv_g[i][j + 1], uv_g[i + 1][j + 1], uv_g[i + 1][j]))
    for j in range(ny - 1):
        add_quad((top_g[-1][j], bot_g[-1][j], bot_g[-1][j + 1], top_g[-1][j + 1]), (uv_g[-1][j], uv_g[-1][j], uv_g[-1][j + 1], uv_g[-1][j + 1]))
        add_quad((top_g[0][j], top_g[0][j + 1], bot_g[0][j + 1], bot_g[0][j]), (uv_g[0][j], uv_g[0][j + 1], uv_g[0][j + 1], uv_g[0][j]))
    for i in range(nx - 1):
        add_quad((top_g[i][0], bot_g[i][0], bot_g[i + 1][0], top_g[i + 1][0]), (uv_g[i][0], uv_g[i][0], uv_g[i + 1][0], uv_g[i + 1][0]))
        add_quad((top_g[i][-1], top_g[i + 1][-1], bot_g[i + 1][-1], bot_g[i][-1]), (uv_g[i][-1], uv_g[i + 1][-1], uv_g[i + 1][-1], uv_g[i][-1]))


def _build_cambered_decks_and_cutaway(
    spec: dict[str, Any],
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Collection:
    """Build all 5 UV-planked cambered decks, L-shaped cutaway bay, lift-off panel & 6 cambered beams."""
    col = ensure_collection("Sprint2_DecksAndCutaway")
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    cut = spec["sprint2HullAndFittings"]["camberedDecksAndCutawayMm"]["removableCutaway"]
    inset = 4.2

    def half_w(dk: dict[str, Any], x: float) -> float:
        return max(8.0, hull.half_breadth_at(x, deck_z_at_mm(dk, x)) - inset)

    # 1. Lower Gun Deck (DK-01), Forecastle (DK-03), Quarterdeck (DK-04), Poop Deck (DK-05)
    for pid, dk_id, x0_ov, x1_ov in (
        ("DK-PLK-LOWER", "DK-01_lower_gundeck", -212.0, 218.0),
        ("DK-PLK-FC", "DK-03_forecastle", 176.0, 342.0),
        ("DK-PLK-QD", "DK-04_quarterdeck", -243.5, -85.5),
        ("DK-PLK-POOP", "DK-05_poop_deck", -398.0, -244.5),
    ):
        dk = decks[dk_id]
        bm = bmesh.new()
        uv_l = bm.loops.layers.uv.new("UVMap")
        _append_cambered_deck_slab_bm(bm, uv_l, dk, hull, x0_ov, x1_ov, lambda x, d=dk: -half_w(d, x), lambda x, d=dk: half_w(d, x), thick_mm=3.0, nx=24, ny=12)
        obj = finish_bmesh_object(bm, pid, col, mats["Mat_S2_TeakDeck"], smooth=False)
        _tag_part_ids(obj, [pid])

    # 2. Main Weather Deck (DK-02) partitioned cleanly around the L-shaped cutaway bay opening!
    dk_w = decks["DK-02_weather_deck"]
    cx0, cx1 = float(cut["xMinMm"]), float(cut["xMaxMm"])
    cys, cypf, cynp, cxsp = float(cut["yStbdMm"]), float(cut["yPortForeMm"]), float(cut["yNotchPortMm"]), float(cut["xNotchSplitMm"])
    bm_m = bmesh.new()
    uv_m = bm_m.loops.layers.uv.new("UVMap")
    # 5 disjoint watertight cambered slabs surrounding the exact L-shaped cutaway opening
    _append_cambered_deck_slab_bm(bm_m, uv_m, dk_w, hull, cx1 + 0.3, 174.0, lambda x: -half_w(dk_w, x), lambda x: half_w(dk_w, x), 3.0, 14, 12)
    _append_cambered_deck_slab_bm(bm_m, uv_m, dk_w, hull, -84.0, cx0 - 0.3, lambda x: -half_w(dk_w, x), lambda x: half_w(dk_w, x), 3.0, 8, 12)
    _append_cambered_deck_slab_bm(bm_m, uv_m, dk_w, hull, cx0 - 0.1, cx1 + 0.1, lambda x: -half_w(dk_w, x), lambda x: cys - 0.3, 3.0, 14, 6)
    _append_cambered_deck_slab_bm(bm_m, uv_m, dk_w, hull, cxsp + 0.3, cx1 + 0.1, lambda x: cypf + 0.3, lambda x: half_w(dk_w, x), 3.0, 10, 6)
    _append_cambered_deck_slab_bm(bm_m, uv_m, dk_w, hull, cx0 - 0.1, cxsp - 0.3, lambda x: cynp + 0.3, lambda x: half_w(dk_w, x), 3.0, 12, 10)
    obj_m = finish_bmesh_object(bm_m, "DK-PLK-MAIN", col, mats["Mat_S2_TeakDeck"], smooth=False)
    _tag_part_ids(obj_m, ["DK-PLK-MAIN"])

    # 3. Removable Lift-Off Cutaway Panel (DK-CUTAWAY-MAIN) seated cleanly inside the L-bay (+0.45mm clearance)
    bm_cut = bmesh.new()
    uv_c = bm_cut.loops.layers.uv.new("UVMap")
    gap = 0.45
    _append_cambered_deck_slab_bm(bm_cut, uv_c, dk_w, hull, cxsp + gap, cx1 - gap, lambda x: cys + gap, lambda x: cypf - gap, 2.8, 12, 12)
    _append_cambered_deck_slab_bm(bm_cut, uv_c, dk_w, hull, cx0 + gap, cxsp - gap, lambda x: cys + gap, lambda x: cynp - gap, 2.8, 12, 8)
    # Recessed brass lifting rings flush atop lift-off panel
    for rx, ry in ((44.0, 0.0), (-20.0, -40.0)):
        rz = deck_z_at_mm(dk_w, rx, ry, hull.params_at_x(rx).half_beam_mm) + 0.6
        append_box_bm(bm_cut, pt_mm_to_m(rx, ry, rz), (mm_to_m(4.2), mm_to_m(4.2), mm_to_m(0.8)))
    obj_cut = finish_bmesh_object(bm_cut, str(cut["partId"]), col, mats["Mat_S2_TeakDeck"], smooth=False)
    _tag_part_ids(obj_cut, [str(cut["partId"]), str(cut["framePartId"])])

    # 4. Six Cambered Oak Deck Beams (BEAM-01..06), Carlings & Hanging Knees strictly under cutaway panel!
    beam_w = float(cut["beamWidthMm"])
    beam_d = float(cut["beamDepthMm"])
    for idx, bx in enumerate(cut["deckBeamXMm"], start=1):
        bx_f = float(bx)
        y_a = cys + 0.8
        y_b = (cypf - 0.8) if bx_f >= cxsp else (cynp - 0.8)
        bm_b = bmesh.new()
        ny_b = 14
        hb_h = hull.params_at_x(bx_f).half_beam_mm
        g_top, g_bot = [], []
        for dx_e in (-0.5 * beam_w, 0.5 * beam_w):
            rt, rb = [], []
            for k in range(ny_b):
                yk = lerp(y_a, y_b, k / (ny_b - 1))
                zt = deck_z_at_mm(dk_w, bx_f + dx_e, yk, hb_h) - 3.6
                rt.append(pt_mm_to_m(bx_f + dx_e, yk, zt))
                rb.append(pt_mm_to_m(bx_f + dx_e, yk, zt - beam_d))
            g_top.append(rt)
            g_bot.append(rb)
        _append_closed_grid_slab_bm(bm_b, g_top, g_bot)
        # Hanging knees at beam ends
        for ye in (y_a + 1.8, y_b - 1.8):
            zk = deck_z_at_mm(dk_w, bx_f, ye, hb_h) - 3.6 - beam_d - 2.6
            append_box_bm(bm_b, pt_mm_to_m(bx_f, ye, zk), (mm_to_m(beam_w * 0.85), mm_to_m(3.4), mm_to_m(4.8)))
        obj_b = finish_bmesh_object(bm_b, f"BEAM-{idx:02d}", col, mats["Mat_S2_BeamOak"], smooth=False)
        _tag_part_ids(obj_b, [f"BEAM-{idx:02d}"])

    # 5. Break Bulkheads & Carved Balustrades (forecastle, quarterdeck, poop)
    bm_br = bmesh.new()
    dk_fc, dk_q, dk_p = decks["DK-03_forecastle"], decks["DK-04_quarterdeck"], decks["DK-05_poop_deck"]
    for bx, zb, zt in (
        (175.0, deck_z_at_mm(dk_w, 175.0), deck_z_at_mm(dk_fc, 175.0)),
        (-85.0, deck_z_at_mm(dk_w, -85.0), deck_z_at_mm(dk_q, -85.0)),
        (-244.0, deck_z_at_mm(dk_q, -244.0), deck_z_at_mm(dk_p, -244.0)),
    ):
        hb = max(12.0, min(hull.half_breadth_at(bx, zb), hull.half_breadth_at(bx, zt + 10.0)) - 5.4)
        append_box_bm(bm_br, pt_mm_to_m(bx, 0.0, 0.5 * (zb + zt)), (mm_to_m(3.6), mm_to_m(2.0 * hb), mm_to_m(zt - zb)))
        append_box_bm(bm_br, pt_mm_to_m(bx, 0.0, zt + 9.5), (mm_to_m(2.8), mm_to_m(2.0 * hb), mm_to_m(2.0)))
        for k in range(-5, 6):
            append_box_bm(bm_br, pt_mm_to_m(bx, k * (hb / 5.5), zt + 4.8), (mm_to_m(1.8), mm_to_m(1.8), mm_to_m(9.2)))
    obj_br = finish_bmesh_object(bm_br, "Deck_BreakBulkheads", col, mats["Mat_S2_WalnutWale"], smooth=False)
    _tag_part_ids(obj_br, ["FIT-BULWARK-INNER"])
    return col


def _build_stern_castle_lanterns_and_led(
    spec: dict[str, Any],
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Collection:
    """Build raked transom, 2-tier recessed leaded windows, quarter galleries, 3 pierced brass lanterns & 3mm LED conduit."""
    col = ensure_collection("Sprint2_SternAndLanterns")
    stn = spec["sternCastle"]
    led = spec["sprint2HullAndFittings"]["sternAndLanternsMm"]
    z0, z1 = float(stn["transomBaseZMm"]), float(stn["transomTopZMm"])
    rake_rad = math.radians(float(stn["rakeAngleDeg"]))
    x_fwd_base = hull.x_stern_aft + 4.0

    # 1. Flush raked stern transom wall + carved pilasters & molded balcony ledges
    bm_tr = bmesh.new()
    nz_s, ny_s = 12, 10
    ga, gf = [], []
    for iz in range(nz_s):
        tz = iz / (nz_s - 1)
        z = lerp(z0, z1, tz)
        x_a = _transom_x_at_z(stn, z)
        hw_a = max(3.6, _transom_half_w_at_z(hull, z) * lerp(1.0, 0.98, tz))
        hw_f = max(3.4, hull.half_breadth_at(x_fwd_base, z) - 0.8)
        ra, rf = [], []
        for iy in range(ny_s):
            ty = -1.0 + 2.0 * (iy / (ny_s - 1))
            xc = x_a - 4.0 * (1.0 - ty * ty) * (0.25 + 0.75 * tz)
            ra.append(pt_mm_to_m(xc, ty * hw_a, z))
            rf.append(pt_mm_to_m(x_fwd_base, ty * hw_f, z))
        ga.append(ra)
        gf.append(rf)
    _append_closed_grid_slab_bm(bm_tr, ga, gf)
    obj_tr = finish_bmesh_object(bm_tr, "STN-TRANSOM-MAIN", col, mats["Mat_CharredOak"], smooth=True)
    _tag_part_ids(obj_tr, ["STN-TRANSOM-MAIN"])

    # Ornate arched taffrail crown seated forward atop transom top clear of all 3 lanterns (+0 glass hit!)
    bm_taf = bmesh.new()
    hw_top = _transom_half_w_at_z(hull, z1)
    arch_pts = []
    for k in range(17):
        ty = -1.0 + 2.0 * (k / 16.0)
        az = z1 + 4.2 * math.cos(0.5 * math.pi * ty)
        ax = _transom_x_at_z(stn, z1) + 4.2 - 1.4 * (1.0 - ty * ty)
        arch_pts.append(pt_mm_to_m(ax, ty * (hw_top + 2.2), az))
    append_tube_along_points_bm(bm_taf, arch_pts, mm_to_m(2.4), mm_to_m(2.4), segments=10)
    for zl in (156.0, 198.0, 246.0):
        hwl = _transom_half_w_at_z(hull, zl) + 2.6
        tzl = (zl - z0) / max(1.0, z1 - z0)
        lpts = [pt_mm_to_m(_transom_x_at_z(stn, zl) - 4.6 * (1.0 - (s / 8.0) ** 2) * (0.25 + 0.75 * tzl) - 2.0, (s / 8.0) * hwl, zl) for s in range(-8, 9)]
        append_tube_along_points_bm(bm_taf, lpts, mm_to_m(2.4), mm_to_m(2.4), segments=8)
    obj_taf = finish_bmesh_object(bm_taf, "STN-TAFFRAIL", col, mats["Mat_S2_WalnutWale"], smooth=True)
    _tag_part_ids(obj_taf, ["STN-TAFFRAIL"])

    # 2. Two-tier recessed leaded-glass stern windows + delicate antique-brass mullions & pilasters
    bm_gl = bmesh.new()
    bm_mul = bmesh.new()
    for tier in stn["galleryTiers"]:
        zc, wh, nw = float(tier["zCenterMm"]), float(tier["windowHeightMm"]), int(tier["windowCount"])
        tzc = (zc - z0) / max(1.0, z1 - z0)
        hw = _transom_half_w_at_z(hull, zc) * 0.78
        pw = (2.0 * hw) / nw
        for i in range(nw):
            yc = -hw + (i + 0.5) * pw
            ty = yc / max(1.0, hw)
            xc = _transom_x_at_z(stn, zc) - 4.2 * (1.0 - ty * ty) * (0.25 + 0.75 * tzc) - 1.2
            append_box_bm(bm_gl, pt_mm_to_m(xc, yc, zc), (mm_to_m(1.8), mm_to_m(pw * 0.74), mm_to_m(wh - 1.0)), (0.0, -rake_rad, 0.0))
            for dy in (-0.38 * pw, 0.0, 0.38 * pw):
                append_box_bm(bm_mul, pt_mm_to_m(xc - 1.2, yc + dy, zc), (mm_to_m(1.4), mm_to_m(1.1), mm_to_m(wh + 2.2)), (0.0, -rake_rad, 0.0))
            for dz in (-0.5 * wh, -0.16 * wh, 0.16 * wh, 0.5 * wh):
                append_box_bm(bm_mul, pt_mm_to_m(xc - 1.2, yc, zc + dz), (mm_to_m(1.5), mm_to_m(pw * 0.84), mm_to_m(1.0)), (0.0, -rake_rad, 0.0))

    # 3. Hull-contoured Port & Starboard Quarter Galleries with upper/lower carved cupolas & bay windows
    qg = stn["quarterGalleries"]
    xq0, xq1, zq0, zq1 = float(qg["xStartMm"]), float(qg["xEndMm"]), float(qg["zBottomMm"]), float(qg["zTopMm"])
    pmax, cup_h = float(qg["outboardProtrusionMm"]), float(qg["cupolaHeightMm"])
    for s_tag, sign in (("P", 1.0), ("S", -1.0)):
        bm_q = bmesh.new()
        og, ig = [], []
        for iz in range(9):
            tz = iz / 8.0
            z = lerp(zq0, zq1, tz)
            xsh = -7.0 * tz
            ro, ri = [], []
            for ix in range(10):
                tx = ix / 9.0
                x = lerp(xq0, xq1, tx) + xsh
                yh = hull.half_breadth_at(min(x, hull.x_stem_fore), z)
                bay = pmax * math.sin(math.pi * tx) * (1.0 - 0.14 * tz)
                ro.append(pt_mm_to_m(x, sign * (yh + 0.8 + bay), z))
                ri.append(pt_mm_to_m(x, sign * (yh + 0.45), z))
            og.append(ro)
            ig.append(ri)
        _append_closed_grid_slab_bm(bm_q, og if sign > 0 else ig, ig if sign > 0 else og)
        xm_t, xm_b = 0.5 * (xq0 + xq1) - 7.0, 0.5 * (xq0 + xq1)
        yt_h, yb_h = hull.half_breadth_at(xm_t, zq1), hull.half_breadth_at(xm_b, zq0)
        append_tapered_cylinder_bm(bm_q, Vector(pt_mm_to_m(xm_t, sign * (yt_h + 8.5), zq1 + 0.2)), Vector(pt_mm_to_m(xm_t - 4.0, sign * (yt_h + 3.5), zq1 + cup_h)), mm_to_m(7.6), mm_to_m(2.2), segments=10)
        append_tapered_cylinder_bm(bm_q, Vector(pt_mm_to_m(xm_b, sign * (yb_h + 8.5), zq0 - 0.2)), Vector(pt_mm_to_m(xm_b + 7.0, sign * (yb_h + 3.2), zq0 - 22.0)), mm_to_m(7.6), mm_to_m(1.8), segments=10)
        obj_q = finish_bmesh_object(bm_q, f"STN-QGAL-{s_tag}", col, mats["Mat_S2_WalnutWale"], smooth=False)
        # Smooth only the curved outboard hull-bay side quads so top/bottom rims stay crisp with zero pillowing
        for poly in obj_q.data.polygons:
            if abs(poly.normal.z) < 0.55 and abs(poly.normal.y) > 0.35:
                poly.use_smooth = True
        obj_q.data.update()
        _tag_part_ids(obj_q, [f"STN-QGAL-{s_tag}"])

        for zw in (188.0, 224.0):
            tw = (zw - zq0) / max(1.0, zq1 - zq0)
            for txw in (0.28, 0.50, 0.72):
                wx = lerp(xq0, xq1, txw) - 7.0 * tw
                yh = hull.half_breadth_at(wx, zw)
                wy = yh + pmax * math.sin(math.pi * txw) * (1.0 - 0.14 * tw) + 1.4
                dy_dx = (hull.half_breadth_at(wx + 2.0, zw) - hull.half_breadth_at(wx - 2.0, zw)) / 4.0 + pmax * (math.pi / max(1.0, xq1 - xq0)) * math.cos(math.pi * txw) * (1.0 - 0.14 * tw)
                yaw = sign * math.atan(dy_dx)
                append_box_bm(bm_gl, pt_mm_to_m(wx, sign * wy, zw), (mm_to_m(10.6), mm_to_m(1.6), mm_to_m(19.0)), (0.0, 0.0, yaw))
                for dxm in (-5.0, 0.0, 5.0):
                    append_box_bm(bm_mul, pt_mm_to_m(wx + dxm * math.cos(yaw), sign * (wy + 0.9), zw), (mm_to_m(1.2), mm_to_m(1.2), mm_to_m(20.4)), (0.0, 0.0, yaw))
                for dzm in (-9.6, 0.0, 9.6):
                    append_box_bm(bm_mul, pt_mm_to_m(wx, sign * (wy + 0.9), zw + dzm), (mm_to_m(11.2), mm_to_m(1.2), mm_to_m(1.2)), (0.0, 0.0, yaw))

    obj_gl = finish_bmesh_object(bm_gl, "STN-WIN-GLASS", col, mats["Mat_GalleryGlow"], smooth=False)
    _tag_part_ids(obj_gl, ["STN-WIN-LO", "STN-WIN-UP", "STN-WIN-QGP-LO", "STN-WIN-QGP-UP", "STN-WIN-QGS-LO", "STN-WIN-QGS-UP"])
    obj_mul = finish_bmesh_object(bm_mul, "STN-WIN-MULLIONS", col, mats["Mat_AntiqueBrass"], smooth=False)
    _tag_part_ids(obj_mul, ["STN-WIN-LO", "STN-WIN-UP", "STN-WIN-QGP-LO", "STN-WIN-QGP-UP", "STN-WIN-QGS-LO", "STN-WIN-QGS-UP"])

    # 4. Three Pierced Hexagonal Antique-Brass Stern Lanterns seated cleanly aft/clear of STN-TAFFRAIL (0 hits!)
    for lan in stn["lanterns"]:
        lid = str(lan["id"])
        lx, ly, zb, h, r, sides = float(lan["xMm"]), float(lan["yMm"]), float(lan["zBaseMm"]), float(lan["heightMm"]), float(lan["radiusMm"]), int(lan["sides"])
        # Shift flanking brackets cleanly 2.5mm aft so all 3 lantern housings & glass clear STN-TAFFRAIL cleanly
        lx_m = lx - (2.5 if abs(ly) > 1.0 else 1.5)
        bm_lb, bm_lg = bmesh.new(), bmesh.new()
        append_tube_along_points_bm(
            bm_lb,
            [pt_mm_to_m(lx_m + 10.5, ly, zb - 8.0), pt_mm_to_m(lx_m + 4.5, ly, zb - 6.0), pt_mm_to_m(lx_m, ly, zb - 1.5)],
            mm_to_m(1.8),
            mm_to_m(1.4),
            segments=8,
        )
        append_tapered_cylinder_bm(bm_lb, Vector(pt_mm_to_m(lx_m, ly, zb - 1.8)), Vector(pt_mm_to_m(lx_m, ly, zb + 0.16 * h)), mm_to_m(0.55 * r), mm_to_m(0.95 * r), segments=sides)
        zg0, zg1, zcap = zb + 0.16 * h, zb + 0.72 * h, zb + 0.89 * h
        append_tapered_cylinder_bm(bm_lg, Vector(pt_mm_to_m(lx_m, ly, zg0 + 0.3)), Vector(pt_mm_to_m(lx_m, ly, zg1 - 0.3)), mm_to_m(0.76 * r), mm_to_m(0.92 * r), segments=sides)
        for s in range(sides):
            ang = 2.0 * math.pi * s / sides
            append_tapered_cylinder_bm(bm_lb, Vector(pt_mm_to_m(lx_m + 0.90 * r * math.cos(ang), ly + 0.90 * r * math.sin(ang), zg0)), Vector(pt_mm_to_m(lx_m + 1.06 * r * math.cos(ang), ly + 1.06 * r * math.sin(ang), zg1)), mm_to_m(0.85), mm_to_m(0.95), segments=6)
        append_tapered_cylinder_bm(bm_lb, Vector(pt_mm_to_m(lx_m, ly, zg1)), Vector(pt_mm_to_m(lx_m, ly, zcap)), mm_to_m(1.16 * r), mm_to_m(0.45 * r), segments=sides)
        append_tapered_cylinder_bm(bm_lb, Vector(pt_mm_to_m(lx_m, ly, zcap)), Vector(pt_mm_to_m(lx_m, ly, zb + h)), mm_to_m(0.32 * r), mm_to_m(0.45), segments=sides)
        ob_b = finish_bmesh_object(bm_lb, lid, col, mats["Mat_AntiqueBrass"], smooth=False)
        ob_g = finish_bmesh_object(bm_lg, f"{lid}-GLOW", col, mats["Mat_LanternGlow"], smooth=False)
        _tag_part_ids(ob_b, [lid])
        _tag_part_ids(ob_g, [lid])

    # 5. Internal 3.0mm Warm-LED Wire Channel Conduit routed through taffrail/sternpost into hull cavity
    bm_led = bmesh.new()
    route_m = [pt_mm_to_m(float(px), 0.0, float(pz)) for px, pz in led["ledWireRoutePointsXZ"]]
    append_tube_along_points_bm(bm_led, route_m, mm_to_m(1.5), mm_to_m(1.5), segments=10, cap_ends=True)
    obj_led = finish_bmesh_object(bm_led, "STN-LED-CHANNEL", col, mats["Mat_S2_LedConduit"], smooth=True)
    _tag_part_ids(obj_led, ["STN-LED-CHANNEL"])
    return col


def _setup_sprint2_studio_and_cameras(mats: dict[str, bpy.types.Material]) -> bpy.types.Collection:
    """Create dramatic museum Cycles lighting, interior cutaway warm fill, and 4 showcase cameras."""
    col = ensure_collection("Studio_Sprint2")
    scene = bpy.context.scene
    world = bpy.data.worlds.new("Sprint2_MuseumWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.022, 0.028, 0.038, 1.0)
    bg.inputs["Strength"].default_value = 0.34
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Matte museum cyclorama studio floor seated flush under walnut cradle (Z = -48.0 mm)
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(0.0, 0.0, mm_to_m(-48.0)))
    floor = bpy.context.active_object
    floor.name = "Studio_Floor"
    link_object(floor, col)
    assign_material(floor, mats["Mat_StudioBackdrop"])

    # Sculpted museum 3-point lighting tailored for deep charred-oak grain & burnished brass
    _add_area_light("S2_KeyWarm", (0.95, -1.05, 0.95), (0.0, 0.0, 0.14), 120.0, (1.0, 0.92, 0.80), 1.0, 0.70, col)
    _add_area_light("S2_RimCool", (-0.55, 1.15, 0.90), (-0.05, 0.0, 0.16), 110.0, (0.72, 0.86, 1.0), 1.3, 0.55, col)
    _add_area_light("S2_BowFill", (1.25, -0.35, 0.55), (0.18, 0.0, 0.14), 48.0, (1.0, 0.94, 0.85), 0.80, 0.60, col)
    _add_area_light("S2_SternAccent", (-1.15, -0.65, 0.58), (-0.38, 0.0, 0.21), 58.0, (1.0, 0.91, 0.78), 0.70, 0.60, col)
    _add_area_light("S2_TopSoft", (0.0, -0.15, 1.35), (0.0, 0.0, 0.14), 40.0, (0.94, 0.96, 1.0), 1.4, 0.85, col)

    # Balanced warm interior lantern glow centered cleanly between birch cutaway frames (zero blowout!)
    for l_name, lx, ly, lz, energy in (
        ("S2_LowerDeckGlowA", 48.0, 2.0, 136.0, 0.36),
        ("S2_LowerDeckGlowB", -32.0, -24.0, 136.0, 0.30),
    ):
        ldata = bpy.data.lights.new(l_name, type="POINT")
        ldata.energy = energy
        ldata.color = (1.0, 0.80, 0.48)
        ldata.shadow_soft_size = 0.035
        lobj = bpy.data.objects.new(l_name, ldata)
        lobj.location = pt_mm_to_m(lx, ly, lz)
        link_object(lobj, col)

    # 4 Museum Showcase Cameras
    cam1 = _add_camera("Cam_S2_01_Hero3Q", (0.86, -0.82, 0.36), (0.02, 0.0, 0.12), col, lens_mm=48.0)
    _add_camera("Cam_S2_02_SternMacro", (-0.90, -0.45, 0.25), (-0.37, 0.0, 0.205), col, lens_mm=48.0)
    _add_camera("Cam_S2_03_Cutaway", (0.03, -0.45, 0.47), (0.01, 0.02, 0.175), col, lens_mm=37.0)
    _add_camera("Cam_S2_04_UpperDeck", (-0.28, -0.44, 0.42), (-0.06, 0.0, 0.17), col, lens_mm=48.0)
    scene.camera = cam1

    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    scene.view_settings.exposure = -0.25
    return col


def set_sprint2_cutaway_mode(lifted: bool = False) -> None:
    """Toggle lift-off position of `DK-CUTAWAY-MAIN` cleanly above the port gunwale clear of upper guns."""
    spec = load_ship_spec()
    cut_cfg = spec["sprint2HullAndFittings"]["camberedDecksAndCutawayMm"]["removableCutaway"]
    panel = bpy.data.objects.get(str(cut_cfg["partId"]))
    if panel is not None:
        if lifted:
            # Float cleanly above the port gunwale fully inside Shot 03 frame with zero upper-gun occlusion!
            panel.location = Vector((mm_to_m(0.0), mm_to_m(20.0), mm_to_m(float(cut_cfg["liftShowcaseZMm"]) + 8.0)))
            panel.rotation_euler = (math.radians(-6.0), 0.0, 0.0)
        else:
            panel.location = Vector((0.0, 0.0, 0.0))
            panel.rotation_euler = (0.0, 0.0, 0.0)


def build_sprint2_scene(save_blend_path: str | None = DEFAULT_SPRINT2_BLEND) -> dict[str, Any]:
    """Build complete Sprint 2 3D double-planked hull, cutaway decks, stern lanterns & 28-gun scene."""
    spec = load_ship_spec()
    hull = HullLines(spec)
    reset_scene()
    mats = build_sprint2_materials(spec)

    _build_internal_sprint1_skeleton(spec, hull, mats)
    col_hull = ensure_collection("Sprint2_HullPlanking")
    _build_uv_planked_hull_shell(hull, col_hull, mats["Mat_S2_CharredOakHull"])
    _build_wales_keel_rudder_and_figurehead(spec, hull, col_hull, mats)
    _build_cambered_decks_and_cutaway(spec, hull, mats)
    _build_stern_castle_lanterns_and_led(spec, hull, mats)
    _, gun_records = build_sprint2_ordnance(spec, hull, mats)
    build_sprint2_deck_furniture(spec, hull, mats)

    col_cradle = _build_display_cradle(hull, mats)
    for ob in col_cradle.objects:
        _tag_part_ids(ob, ["FIT-CRADLE"])

    _setup_sprint2_studio_and_cameras(mats)
    set_sprint2_cutaway_mode(lifted=False)
    bpy.context.view_layer.update()

    if save_blend_path:
        os.makedirs(os.path.dirname(os.path.abspath(save_blend_path)), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=save_blend_path)

    mesh_objs = [o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("Studio_")]
    print(f"Built Sprint 2 3D scene: {len(mesh_objs)} mesh objects, {len(gun_records)} rigged dual-deck guns.")
    return {"meshCount": len(mesh_objs), "gunCount": len(gun_records), "blendPath": save_blend_path}


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Build DreamShipyard Sprint 2 3D hull & ordnance Blender scene.")
    parser.add_argument("--out-blend", default=DEFAULT_SPRINT2_BLEND, help="Output .blend path")
    parser.add_argument("--no-save", action="store_true", help="Build without saving .blend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    build_sprint2_scene(save_blend_path=None if args.no_save else args.out_blend)
