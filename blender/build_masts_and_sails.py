"""
Three-Masted Tall-Ship Rig, Bowsprit, D-Shaped Fighting Tops, Yards, Standing Rigging
with Deadeyes/Lanyards/Chainplates, and Weathered Charcoal-Black Linen Sails builder.
"""
from __future__ import annotations

import math
from typing import Any

import bmesh
import bpy
from mathutils import Vector

from hull_lines import HullLines
from mesh_utils import (
    append_box_bm,
    append_tapered_cylinder_bm,
    append_tube_along_points_bm,
    create_mesh_object,
    ensure_collection,
    finish_bmesh_object,
)
from ship_spec import bowsprit_point_mm, lerp, mast_center_x_mm, mm_to_m, pt_mm_to_m


def _yard_center_x_mm(mast: dict[str, Any], yz_mm: float) -> float:
    """Compute canonical forward-face X coordinate (mm) for a square yard on `mast`."""
    ft_z = float(mast["fightingTop"]["zMm"])
    ct_z = float(mast["crosstreesZMm"])
    if yz_mm < ft_z:
        offset = 9.0
    elif yz_mm < ct_z:
        offset = 11.0
    else:
        offset = 13.0
    return mast_center_x_mm(mast, yz_mm) + offset


def _jib_stay_endpoints_mm(
    bowsprit: dict[str, Any],
    fore_mast: dict[str, Any],
    jib: dict[str, Any],
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Return exact (bowsprit_end_mm, foremast_end_mm) for a jib stay & its attached jib luff."""
    bx, bz = bowsprit_point_mm(bowsprit, float(jib["bowspritT"]))
    hz = float(jib["foreMastZMm"])
    dx_mast = 4.0 if hz < 450.0 else (6.0 if hz < 640.0 else 8.0)
    hx = mast_center_x_mm(fore_mast, hz) + dx_mast
    return ((bx, 0.0, bz + 2.0), (hx, 0.0, hz))


def _append_d_shaped_fighting_top_bm(
    bm: bmesh.types.BMesh,
    fx: float,
    fz: float,
    fw: float,
    fl: float,
    fth: float,
) -> None:
    """Append an authentic flat-shaded D-shaped fighting top with lubber's hole and trestle-trees."""
    hw = 0.5 * fw
    hl = 0.5 * fl
    # Central rectangular lubber's hole sized cleanly around masthead doubling
    lh_x0, lh_x1 = fx - 0.19 * fl, fx + 0.21 * fl
    lh_y = 0.20 * fw
    z_bot = fz - 0.5 * fth
    z_top = fz + 0.5 * fth

    # Build extruded curved D-outline with inner lubber's hole cutout as radial/ring quads
    n_arc = 10
    outer_pts: list[tuple[float, float]] = []
    inner_pts: list[tuple[float, float]] = []

    # 1. Curved semi-elliptical forward rim (from port-mid to stbd-mid around +X bow)
    for k in range(n_arc + 1):
        ang = 0.5 * math.pi - math.pi * (k / n_arc)  # +pi/2 (port) -> 0 (fore) -> -pi/2 (stbd)
        ox = fx + hl * math.cos(ang)
        oy = hw * math.sin(ang)
        outer_pts.append((ox, oy))
        t = k / n_arc
        if t < 0.25:
            ix, iy = lerp(fx, lh_x1, t / 0.25), lh_y
        elif t <= 0.75:
            ix, iy = lh_x1, lerp(lh_y, -lh_y, (t - 0.25) / 0.50)
        else:
            ix, iy = lerp(lh_x1, fx, (t - 0.75) / 0.25), -lh_y
        inner_pts.append((ix, iy))

    # 2. Straight aft-stbd, flat aft edge, and straight aft-port segments closing the D-ring
    aft_outer = [(fx - hl, -hw * 0.94), (fx - hl, 0.0), (fx - hl, hw * 0.94)]
    aft_inner = [(lh_x0, -lh_y), (lh_x0, 0.0), (lh_x0, lh_y)]
    outer_pts.extend(aft_outer)
    inner_pts.extend(aft_inner)

    n_ring = len(outer_pts)
    ob = [bm.verts.new(pt_mm_to_m(x, y, z_bot)) for x, y in outer_pts]
    ot = [bm.verts.new(pt_mm_to_m(x, y, z_top)) for x, y in outer_pts]
    ib = [bm.verts.new(pt_mm_to_m(x, y, z_bot)) for x, y in inner_pts]
    it = [bm.verts.new(pt_mm_to_m(x, y, z_top)) for x, y in inner_pts]

    for i in range(n_ring):
        j = (i + 1) % n_ring
        bm.faces.new((ot[i], ot[j], it[j], it[i]))
        bm.faces.new((ob[i], ib[i], ib[j], ob[j]))
        bm.faces.new((ob[i], ob[j], ot[j], ot[i]))
        bm.faces.new((ib[i], it[i], it[j], ib[j]))

    # Aft protective top rail & side low coaming bars
    append_box_bm(bm, pt_mm_to_m(fx - hl + 1.2, 0.0, z_top + 3.2), (mm_to_m(2.4), mm_to_m(fw * 0.94), mm_to_m(6.2)))
    for sy in (-hw * 0.92, hw * 0.92):
        append_box_bm(bm, pt_mm_to_m(fx - 0.45 * hl, sy, z_top + 2.4), (mm_to_m(hl * 0.92), mm_to_m(2.2), mm_to_m(4.6)))

    # Longitudinal trestle-trees & transverse crosstrees supporting the top underneath
    for sy in (-lh_y - 1.4, lh_y + 1.4):
        append_box_bm(bm, pt_mm_to_m(fx - 1.0, sy, z_bot - 1.8), (mm_to_m(fl * 0.86), mm_to_m(2.6), mm_to_m(3.4)))
    for dx_ct in (-0.22 * fl, 0.22 * fl):
        append_box_bm(bm, pt_mm_to_m(fx + dx_ct, 0.0, z_bot - 1.5), (mm_to_m(2.6), mm_to_m(fw * 0.92), mm_to_m(2.8)))


def _build_bowsprit(
    spec: dict[str, Any],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build stepped bowsprit + jibboom, flat-shaded cap, dolphin striker, and spritsail yards."""
    bs = spec["mastsAndSpars"]["bowsprit"]
    p0 = bowsprit_point_mm(bs, 0.0)
    p_cap = bowsprit_point_mm(bs, 0.54)
    p1 = bowsprit_point_mm(bs, 1.0)

    bm = bmesh.new()
    append_tapered_cylinder_bm(
        bm,
        Vector(pt_mm_to_m(p0[0], 0.0, p0[1])),
        Vector(pt_mm_to_m(p_cap[0], 0.0, p_cap[1])),
        mm_to_m(0.5 * float(bs["baseDiameterMm"])),
        mm_to_m(0.5 * float(bs["capDiameterMm"])),
        segments=14,
    )
    append_tapered_cylinder_bm(
        bm,
        Vector(pt_mm_to_m(p_cap[0] - 18.0, 0.0, p_cap[1] - 4.0)),
        Vector(pt_mm_to_m(p1[0], 0.0, p1[1])),
        mm_to_m(0.45 * float(bs["capDiameterMm"])),
        mm_to_m(0.5 * float(bs["tipDiameterMm"])),
        segments=12,
    )

    ds_x = float(bs["dolphinStrikerXMm"])
    t_ds = (ds_x - p0[0]) / max(1e-6, p1[0] - p0[0])
    ds_z = bowsprit_point_mm(bs, t_ds)[1]
    ds_len = float(bs["dolphinStrikerLengthMm"])
    append_tapered_cylinder_bm(
        bm,
        Vector(pt_mm_to_m(ds_x, 0.0, ds_z)),
        Vector(pt_mm_to_m(ds_x + 5.0, 0.0, ds_z - ds_len)),
        mm_to_m(2.4),
        mm_to_m(1.4),
        segments=8,
    )

    for yd in bs["yards"]:
        yt = float(yd["tAlongSpar"])
        yx, yz = bowsprit_point_mm(bs, yt)
        half_s = 0.5 * float(yd["spanMm"])
        r_mid = mm_to_m(0.5 * float(yd["centerDiameterMm"]))
        r_tip = r_mid * 0.45
        append_tapered_cylinder_bm(
            bm, Vector(pt_mm_to_m(yx, 0.0, yz - 5.0)), Vector(pt_mm_to_m(yx, half_s, yz - 5.0)), r_mid, r_tip, segments=10
        )
        append_tapered_cylinder_bm(
            bm, Vector(pt_mm_to_m(yx, 0.0, yz - 5.0)), Vector(pt_mm_to_m(yx, -half_s, yz - 5.0)), r_mid, r_tip, segments=10
        )

    finish_bmesh_object(bm, "Spar_BowspritAndJibboom", col, mats["Mat_SparWood"], smooth=True)

    # Flat-shaded bowsprit cap block
    bm_cap = bmesh.new()
    append_box_bm(bm_cap, pt_mm_to_m(p_cap[0], 0.0, p_cap[1] + 2.0), (mm_to_m(9.0), mm_to_m(11.0), mm_to_m(16.0)))
    finish_bmesh_object(bm_cap, "Spar_BowspritCap", col, mats["Mat_CharredOakTrim"], smooth=False)


def _build_masts_and_yards(
    spec: dict[str, Any],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    brace_deg: float = 11.0,
) -> None:
    """Build Fore, Main, and Mizzen 3-stage masts, D-shaped fighting tops, yards, and spanker."""
    bm_spars = bmesh.new()
    bm_tops = bmesh.new()
    bm_trucks = bmesh.new()
    brace_rad = math.radians(brace_deg)

    for mast in spec["mastsAndSpars"]["masts"]:
        for idx, sec in enumerate(mast["sections"]):
            z0, z1 = float(sec["zStartMm"]), float(sec["zEndMm"])
            dx_step = idx * 4.2
            x0 = mast_center_x_mm(mast, z0) + dx_step
            x1 = mast_center_x_mm(mast, z1) + dx_step
            append_tapered_cylinder_bm(
                bm_spars,
                Vector(pt_mm_to_m(x0, 0.0, z0)),
                Vector(pt_mm_to_m(x1, 0.0, z1)),
                mm_to_m(0.5 * float(sec["baseDiaMm"])),
                mm_to_m(0.5 * float(sec["tipDiaMm"])),
                segments=14,
            )

        z_top = float(mast["truckZMm"])
        x_top = mast_center_x_mm(mast, z_top) + 8.4
        append_tapered_cylinder_bm(
            bm_trucks,
            Vector(pt_mm_to_m(x_top, 0.0, z_top - 3.0)),
            Vector(pt_mm_to_m(x_top, 0.0, z_top)),
            mm_to_m(3.4),
            mm_to_m(2.2),
            segments=12,
        )

        ft = mast["fightingTop"]
        fz = float(ft["zMm"])
        fx = mast_center_x_mm(mast, fz) + 2.0
        _append_d_shaped_fighting_top_bm(
            bm_tops, fx, fz, float(ft["widthMm"]), float(ft["lengthMm"]), float(ft["thicknessMm"])
        )

        # Flat-shaded topmast crosstrees
        cz = float(mast["crosstreesZMm"])
        cx = mast_center_x_mm(mast, cz) + 6.0
        fw = float(ft["widthMm"])
        for dx_c in (-5.0, 5.0):
            append_box_bm(bm_tops, pt_mm_to_m(cx + dx_c, 0.0, cz), (mm_to_m(2.6), mm_to_m(fw * 0.62), mm_to_m(2.4)))
        for sy_t in (-4.8, 4.8):
            append_box_bm(bm_tops, pt_mm_to_m(cx, sy_t, cz - 1.4), (mm_to_m(16.0), mm_to_m(2.0), mm_to_m(2.2)))

        # Square yards aligned flush to their mast sections
        for yd in mast["yards"]:
            yz = float(yd["zMm"])
            yx = _yard_center_x_mm(mast, yz)
            half_s = 0.5 * float(yd["spanMm"])
            r_mid = mm_to_m(0.5 * float(yd["centerDiaMm"]))
            r_tip = r_mid * 0.44
            dx = half_s * math.sin(brace_rad)
            dy = half_s * math.cos(brace_rad)
            p_mid = Vector(pt_mm_to_m(yx, 0.0, yz))
            p_port = Vector(pt_mm_to_m(yx + dx, dy, yz))
            p_stbd = Vector(pt_mm_to_m(yx - dx, -dy, yz))
            append_tapered_cylinder_bm(bm_spars, p_mid, p_port, r_mid, r_tip, segments=12)
            append_tapered_cylinder_bm(bm_spars, p_mid, p_stbd, r_mid, r_tip, segments=12)

        sp = mast.get("spanker")
        if sp:
            bz0 = float(sp["boomJawsZMm"])
            bx0 = mast_center_x_mm(mast, bz0) - 5.0
            append_tapered_cylinder_bm(
                bm_spars,
                Vector(pt_mm_to_m(bx0, 0.0, bz0)),
                Vector(pt_mm_to_m(float(sp["boomTipXMm"]), 0.0, float(sp["boomTipZMm"]))),
                mm_to_m(0.5 * float(sp["boomDiaMm"])),
                mm_to_m(0.32 * float(sp["boomDiaMm"])),
                segments=12,
            )
            gz0 = float(sp["gaffJawsZMm"])
            gx0 = mast_center_x_mm(mast, gz0) - 5.0
            append_tapered_cylinder_bm(
                bm_spars,
                Vector(pt_mm_to_m(gx0, 0.0, gz0)),
                Vector(pt_mm_to_m(float(sp["gaffPeakXMm"]), 0.0, float(sp["gaffPeakZMm"]))),
                mm_to_m(0.5 * float(sp["gaffDiaMm"])),
                mm_to_m(0.30 * float(sp["gaffDiaMm"])),
                segments=10,
            )

    finish_bmesh_object(bm_spars, "Spars_MastsAndYards", col, mats["Mat_SparWood"], smooth=True)
    finish_bmesh_object(bm_tops, "Spars_FightingTops", col, mats["Mat_CharredOakTrim"], smooth=False)
    finish_bmesh_object(bm_trucks, "Spars_BrassTrucks", col, mats["Mat_AntiqueBrass"], smooth=True)


def _create_billowed_square_sail(
    name: str,
    yx_mm: float,
    yz_mm: float,
    yard_dia_mm: float,
    span_mm: float,
    drop_mm: float,
    belly_ratio: float,
    hem_depth_mm: float,
    brace_rad: float,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    bm_ties: bmesh.types.BMesh,
) -> None:
    """Create a billowed weathered black square sail lashed flush to the yard underside."""
    nu, nv = 16, 12
    half_top = 0.46 * span_mm
    half_bot = 0.50 * span_mm
    belly = max(12.0, drop_mm * belly_ratio)
    r_yard_mid = 0.5 * yard_dia_mm

    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    grid: list[list[int]] = []

    cb, sb = math.cos(brace_rad), math.sin(brace_rad)
    for iv in range(nv):
        v = iv / (nv - 1)
        row: list[int] = []
        hw = lerp(half_top, half_bot, v)
        for iu in range(nu):
            u = iu / (nu - 1)
            s = -1.0 + 2.0 * u
            # Tapered yard radius at span fraction |s| so head hugs the yard with zero air gap
            r_yard_local = r_yard_mid * lerp(1.0, 0.44, abs(s))
            puff = belly * math.sin(math.pi * u) * math.sin(math.pi * (v ** 0.85))
            roach = 10.0 * (1.0 - s * s) * (v ** 2.2)
            tatter = 0.0
            if iv == nv - 1:
                tatter = -hem_depth_mm * (0.45 + 0.55 * abs(math.sin(7.0 * math.pi * u + yz_mm * 0.03)))
            local_y = s * hw
            local_x = puff + 3.0 * v
            x = yx_mm + local_x * cb + local_y * sb
            y = -local_x * sb + local_y * cb
            z = yz_mm - r_yard_local * 0.70 - v * drop_mm + roach + tatter
            row.append(len(verts))
            verts.append(pt_mm_to_m(x, y, z))
        grid.append(row)

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            faces.append((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))

    # Visible roband / jackstay lacing collars binding the sail head cleanly onto the yard
    n_ties = max(5, int(span_mm / 26.0))
    for k in range(n_ties):
        s = -0.92 + 1.84 * (k / max(1, n_ties - 1))
        local_y = s * half_top
        r_loc = r_yard_mid * lerp(1.0, 0.44, abs(s))
        tx = yx_mm + local_y * sb
        ty = local_y * cb
        p0 = Vector(pt_mm_to_m(tx - 0.6 * sb, ty - 0.6 * cb, yz_mm))
        p1 = Vector(pt_mm_to_m(tx + 0.6 * sb, ty + 0.6 * cb, yz_mm))
        append_tapered_cylinder_bm(bm_ties, p0, p1, mm_to_m(r_loc + 0.65), mm_to_m(r_loc + 0.65), segments=8)

    obj = create_mesh_object(name, verts, faces, col, mat, smooth=True)
    mod = obj.modifiers.new(name="ClothThick", type="SOLIDIFY")
    mod.thickness = mm_to_m(0.8)


def _create_triangular_jib(
    name: str,
    stay_bot_mm: tuple[float, float, float],
    stay_top_mm: tuple[float, float, float],
    clew_mm: tuple[float, float, float],
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    bm_ties: bmesh.types.BMesh,
) -> None:
    """Create a billowed triangular jib whose luff hugs the exact stay polyline with hanks."""
    nu, nv = 12, 10
    p_s0 = Vector(stay_bot_mm)
    p_s1 = Vector(stay_top_mm)
    # Tack and head lie directly on the exact stay line segment (zero daylight gap!)
    p_t = p_s0.lerp(p_s1, 0.04)
    p_h = p_s0.lerp(p_s1, 0.94)
    p_c = Vector(clew_mm)

    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    grid: list[list[int]] = []

    for iv in range(nv):
        v = iv / (nv - 1)  # 0 = foot, 1 = head
        row: list[int] = []
        for iu in range(nu):
            u = iu / (nu - 1)  # 0 = luff (exact stay), 1 = leech
            base = (1.0 - v) * p_t.lerp(p_c, u) + v * p_h
            # Zero belly along luff (u=0) so the sail stays pinned directly to the stay
            belly_y = -17.0 * math.sin(math.pi * u) * math.sin(math.pi * v) * (1.0 - 0.35 * v)
            row.append(len(verts))
            verts.append(pt_mm_to_m(base.x, base.y + belly_y, base.z))
        grid.append(row)

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            faces.append((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))

    # Jib hanks gripping the stay along the luff
    stay_dir = (p_h - p_t).normalized()
    for k in range(7):
        tk = 0.08 + 0.84 * (k / 6.0)
        pk = p_t.lerp(p_h, tk)
        p0 = Vector(pt_mm_to_m(*(pk - stay_dir * 0.9)))
        p1 = Vector(pt_mm_to_m(*(pk + stay_dir * 0.9)))
        append_tapered_cylinder_bm(bm_ties, p0, p1, mm_to_m(1.35), mm_to_m(1.35), segments=6)

    obj = create_mesh_object(name, verts, faces, col, mat, smooth=True)
    mod = obj.modifiers.new(name="ClothThick", type="SOLIDIFY")
    mod.thickness = mm_to_m(0.8)


def _create_spanker_sail(
    mast: dict[str, Any],
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    bm_ties: bmesh.types.BMesh,
) -> None:
    """Create the gaff-rigged mizzen spanker sail attached flush to boom, gaff, and mizzenmast."""
    sp = mast["spanker"]
    bz0 = float(sp["boomJawsZMm"])
    gz0 = float(sp["gaffJawsZMm"])
    r_boom = 0.5 * float(sp["boomDiaMm"])
    r_gaff = 0.5 * float(sp["gaffDiaMm"])
    p_tack = Vector((mast_center_x_mm(mast, bz0) - 6.0, 0.0, bz0 + 0.65 * r_boom))
    p_clew = Vector((float(sp["boomTipXMm"]) + 8.0, 0.0, float(sp["boomTipZMm"]) + 0.55 * r_boom))
    p_throat = Vector((mast_center_x_mm(mast, gz0) - 6.0, 0.0, gz0 - 0.65 * r_gaff))
    p_peak = Vector((float(sp["gaffPeakXMm"]) + 4.0, 0.0, float(sp["gaffPeakZMm"]) - 0.55 * r_gaff))

    nu, nv = 12, 10
    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    grid: list[list[int]] = []
    for iv in range(nv):
        v = iv / (nv - 1)
        row: list[int] = []
        p_luff = p_tack.lerp(p_throat, v)
        p_leech = p_clew.lerp(p_peak, v)
        for iu in range(nu):
            u = iu / (nu - 1)
            pt = p_luff.lerp(p_leech, u)
            belly_y = -22.0 * math.sin(math.pi * u) * math.sin(math.pi * v)
            row.append(len(verts))
            verts.append(pt_mm_to_m(pt.x, pt.y + belly_y, pt.z))
        grid.append(row)

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            faces.append((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))

    # Mast hoops along the mizzenmast luff
    for k in range(6):
        zk = lerp(bz0 + 6.0, gz0 - 6.0, k / 5.0)
        xk = mast_center_x_mm(mast, zk)
        append_tapered_cylinder_bm(
            bm_ties,
            Vector(pt_mm_to_m(xk, 0.0, zk - 0.7)),
            Vector(pt_mm_to_m(xk, 0.0, zk + 0.7)),
            mm_to_m(6.4),
            mm_to_m(6.4),
            segments=10,
        )

    obj = create_mesh_object("Sail_MizzenSpanker", verts, faces, col, mat, smooth=True)
    mod = obj.modifiers.new(name="ClothThick", type="SOLIDIFY")
    mod.thickness = mm_to_m(0.8)


def _build_sails(
    spec: dict[str, Any],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    sail_mode: str = "full",
    brace_deg: float = 11.0,
) -> list[tuple[tuple[float, float, float], tuple[float, float, float]]]:
    """Build weathered black linen sails in `full` or `furled` mode; return jib sheet line pairs."""
    sail_cfg = spec["riggingAndSails"]["sails"]
    mat_sail = mats[sail_cfg["materialName"]]
    belly_ratio = float(sail_cfg["squareSailBellyRatio"])
    hem_depth = float(sail_cfg["weatheredHemDepthMm"])
    brace_rad = math.radians(brace_deg)
    jib_sheets: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []

    if sail_mode == "furled":
        bm_furl = bmesh.new()
        cb, sb = math.cos(brace_rad), math.sin(brace_rad)
        for mast in spec["mastsAndSpars"]["masts"]:
            for yd in mast["yards"]:
                if float(yd["sailDropMm"]) <= 0.0:
                    continue
                yz = float(yd["zMm"]) - 0.6 * float(yd["centerDiaMm"])
                yx = _yard_center_x_mm(mast, float(yd["zMm"]))
                half_s = 0.44 * float(yd["spanMm"])
                r_mid = max(4.0, 0.055 * float(yd["sailDropMm"]))
                pts = [pt_mm_to_m(yx + (s * half_s) * sb, (s * half_s) * cb, yz) for s in (-1.0, -0.5, 0.0, 0.5, 1.0)]
                append_tube_along_points_bm(bm_furl, pts, mm_to_m(r_mid * 0.7), mm_to_m(r_mid * 0.7), segments=10)
        finish_bmesh_object(bm_furl, "Sails_FurledBundles", col, mat_sail, smooth=True)
        return jib_sheets

    bm_ties = bmesh.new()
    for mast in spec["mastsAndSpars"]["masts"]:
        for yd in mast["yards"]:
            drop = float(yd["sailDropMm"])
            if drop <= 0.0:
                continue
            yz = float(yd["zMm"])
            yx = _yard_center_x_mm(mast, yz)
            _create_billowed_square_sail(
                f"Sail_{yd['id']}",
                yx,
                yz,
                float(yd["centerDiaMm"]),
                float(yd["spanMm"]),
                drop,
                belly_ratio,
                hem_depth,
                brace_rad,
                col,
                mat_sail,
                bm_ties,
            )
        if mast.get("spanker"):
            _create_spanker_sail(mast, col, mat_sail, bm_ties)

    bs = spec["mastsAndSpars"]["bowsprit"]
    fore_m = spec["mastsAndSpars"]["masts"][0]
    sheet_leads = ((265.0, -56.0, 208.0), (288.0, -44.0, 212.0), (312.0, -32.0, 214.0))
    for idx, jib in enumerate(sail_cfg["jibs"]):
        p_bot, p_top = _jib_stay_endpoints_mm(bs, fore_m, jib)
        foot = float(jib["footLengthMm"])
        clew = (p_bot[0] - foot * 0.86, -12.0, p_bot[2] + foot * 0.24)
        _create_triangular_jib(f"Sail_{jib['id']}", p_bot, p_top, clew, col, mat_sail, bm_ties)
        jib_sheets.append((clew, sheet_leads[min(idx, len(sheet_leads) - 1)]))

    finish_bmesh_object(bm_ties, "Sails_JackstayTiesAndHanks", col, mats["Mat_Rigging"], smooth=False)
    return jib_sheets


def _build_standing_rigging(
    spec: dict[str, Any],
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
    jib_sheets: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
) -> bpy.types.Collection:
    """Build shrouds, deadeyes with lanyards, iron chainplates, ratlines, stays, and jib sheets."""
    col = ensure_collection("Rigging")
    bm = bmesh.new()
    bm_deadeyes = bmesh.new()
    bm_chains = bmesh.new()

    masts = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    bs = spec["mastsAndSpars"]["bowsprit"]

    # 1. Shroud fans, upper & lower deadeyes with lanyards, iron chainplates, and ratlines
    for sg in spec["riggingAndSails"]["shroudGroups"]:
        mast = masts[sg["mastId"]]
        ft_z = float(mast["fightingTop"]["zMm"]) - 2.0
        ft_x = mast_center_x_mm(mast, ft_z) + 2.0
        n_pairs = int(sg["pairsPerSide"])
        x0, x1 = float(sg["channelXStartMm"]), float(sg["channelXEndMm"])
        z_below = float(sg.get("channelZBelowSheerMm", 4.0))
        ch_h = float(sg.get("channelThicknessMm", 3.8))
        ch_w = float(sg.get("channelWidthMm", 13.0))
        rad = mm_to_m(0.55 * float(sg["lineDiaMm"]))
        de_r = 1.9

        for sign in (1.0, -1.0):
            top_pts: list[Vector] = []
            bot_pts: list[Vector] = []
            for k in range(n_pairs):
                t = k / max(1, n_pairs - 1)
                cx = lerp(x0, x1, t)
                p_hull = hull.params_at_x(cx)
                z_ch = p_hull.z_sheer_mm - z_below
                z_de_low = z_ch + 0.5 * ch_h + de_r
                cy = hull.half_breadth_from_params(p_hull, z_ch) + ch_w - 2.4

                p_low = Vector(pt_mm_to_m(cx, sign * cy, z_de_low))
                p_top = Vector(pt_mm_to_m(ft_x + lerp(-7.0, 7.0, t), sign * 6.0, ft_z))
                shroud_dir = (p_top - p_low).normalized()
                p_up = p_low + shroud_dir * mm_to_m(8.8)

                # Lower & upper flat wooden deadeyes oriented perpendicular to Y
                for p_de in (p_low, p_up):
                    append_tapered_cylinder_bm(
                        bm_deadeyes,
                        p_de - Vector((0.0, mm_to_m(0.8), 0.0)),
                        p_de + Vector((0.0, mm_to_m(0.8), 0.0)),
                        mm_to_m(de_r),
                        mm_to_m(de_r),
                        segments=10,
                    )
                # 3 taut hemp lanyards between lower and upper deadeyes
                for dx_l in (-0.85, 0.0, 0.85):
                    off = Vector((mm_to_m(dx_l), 0.0, 0.0))
                    append_tapered_cylinder_bm(bm, p_low + off, p_up + off, mm_to_m(0.24), mm_to_m(0.24), segments=4, cap_ends=False)

                # Main shroud line from upper deadeye to fighting top
                append_tapered_cylinder_bm(bm, p_up, p_top, rad, rad, segments=5, cap_ends=False)
                bot_pts.append(p_up)
                top_pts.append(p_top)

                # Iron chainplate strap descending from lower deadeye along hull side to channel wale
                z_bolt = max(p_hull.z_rabbet_mm + 20.0, z_ch - 18.0)
                y_bolt = hull.half_breadth_from_params(p_hull, z_bolt) + 1.4
                p_ch0 = Vector(pt_mm_to_m(cx, sign * (cy + 0.6), z_de_low))
                p_ch1 = Vector(pt_mm_to_m(cx, sign * (cy + 0.6), z_ch - 0.5 * ch_h))
                p_ch2 = Vector(pt_mm_to_m(cx, sign * y_bolt, z_bolt))
                append_tapered_cylinder_bm(bm_chains, p_ch0, p_ch1, mm_to_m(0.75), mm_to_m(0.75), segments=4)
                append_tapered_cylinder_bm(bm_chains, p_ch1, p_ch2, mm_to_m(0.75), mm_to_m(0.65), segments=4)

            for r_idx in range(1, 14):
                rt = r_idx / 14.5
                p_left = bot_pts[0].lerp(top_pts[0], rt)
                p_right = bot_pts[-1].lerp(top_pts[-1], rt)
                append_tapered_cylinder_bm(bm, p_left, p_right, mm_to_m(0.32), mm_to_m(0.32), segments=4, cap_ends=False)

        # Topmast shrouds from fighting top outer edge to crosstrees
        ct_z = float(mast["crosstreesZMm"])
        ct_x = mast_center_x_mm(mast, ct_z) + 5.0
        fw = 0.45 * float(mast["fightingTop"]["widthMm"])
        for sign in (1.0, -1.0):
            for dx_s in (-8.0, 0.0, 8.0):
                p0 = Vector(pt_mm_to_m(ft_x + dx_s, sign * fw, ft_z + 2.0))
                p1 = Vector(pt_mm_to_m(ct_x + dx_s * 0.4, sign * 3.5, ct_z))
                append_tapered_cylinder_bm(bm, p0, p1, mm_to_m(0.45), mm_to_m(0.45), segments=5, cap_ends=False)

    # 2. Bobstay, martingale, exact jib stays, sail-clearing inter-mast stays & backstays
    fore_m = masts["SPR-MAST-FORE"]
    main_m = masts["SPR-MAST-MAIN"]
    miz_m = masts["SPR-MAST-MIZZEN"]
    bs_mid = bowsprit_point_mm(bs, 0.54)
    bs_tip = bowsprit_point_mm(bs, 0.97)
    ds_x = float(bs["dolphinStrikerXMm"])
    ds_t = (ds_x - float(bs["stepXMm"])) / max(1e-6, float(bs["tipXMm"]) - float(bs["stepXMm"]))
    ds_tip_z = bowsprit_point_mm(bs, ds_t)[1] - float(bs["dolphinStrikerLengthMm"])

    stay_lines: list[tuple[tuple[float, float, float], tuple[float, float, float], float]] = [
        # Bobstay & martingale stays under bowsprit
        ((362.0, 0.0, 128.0), (bs_mid[0], 0.0, bs_mid[1]), 0.85),
        ((372.0, 0.0, 152.0), (ds_x + 5.0, 0.0, ds_tip_z), 0.65),
        ((ds_x + 5.0, 0.0, ds_tip_z), (bs_tip[0], 0.0, bs_tip[1]), 0.55),
        # Main stays anchored on aft face of foremast / below Fore Course (zero square-sail clipping)
        ((mast_center_x_mm(fore_m, 216.0) - 4.0, 0.0, 216.0), (mast_center_x_mm(main_m, 444.0) + 2.0, 0.0, 444.0), 0.92),
        ((mast_center_x_mm(fore_m, 404.0) - 5.0, 0.0, 404.0), (mast_center_x_mm(main_m, 658.0) + 4.0, 0.0, 658.0), 0.68),
        ((mast_center_x_mm(fore_m, 594.0) - 4.0, 0.0, 594.0), (mast_center_x_mm(main_m, 785.0) + 6.0, 0.0, 785.0), 0.52),
        # Mizzen stays anchored on aft face of mainmast / below Main Course (zero square-sail clipping)
        ((mast_center_x_mm(main_m, 220.0) - 5.0, 0.0, 220.0), (mast_center_x_mm(miz_m, 384.0) + 2.0, 0.0, 384.0), 0.74),
        ((mast_center_x_mm(main_m, 444.0) - 5.0, 0.0, 444.0), (mast_center_x_mm(miz_m, 546.0) + 4.0, 0.0, 546.0), 0.58),
        ((mast_center_x_mm(main_m, 656.0) - 5.0, 0.0, 656.0), (mast_center_x_mm(miz_m, 650.0) + 6.0, 0.0, 650.0), 0.48),
    ]

    # Exact bowsprit-to-foremast stays matching each jib sail luff 1:1
    jib_radii = (0.55, 0.70, 0.88)
    for idx, jib in enumerate(spec["riggingAndSails"]["sails"]["jibs"]):
        p_bot, p_top = _jib_stay_endpoints_mm(bs, fore_m, jib)
        stay_lines.append((p_bot, p_top, jib_radii[min(idx, len(jib_radii) - 1)]))

    # Jib sheets leading aft from clews to starboard forecastle rail
    for clew_pt, lead_pt in jib_sheets:
        stay_lines.append((clew_pt, lead_pt, 0.36))

    # Standing backstays port & starboard from upper masts to aft channels
    for mast, ch_x in ((fore_m, 166.0), (main_m, -52.0), (miz_m, -252.0)):
        cz = float(mast["crosstreesZMm"])
        cx = mast_center_x_mm(mast, cz) + 6.0
        p_ch = hull.params_at_x(ch_x)
        sz = p_ch.z_sheer_mm - 4.0
        ch_y = hull.half_breadth_from_params(p_ch, sz) + 10.0
        for sign in (1.0, -1.0):
            stay_lines.append(((ch_x, sign * ch_y, sz), (cx, sign * 4.0, cz), 0.52))

    for p0_mm, p1_mm, r_mm in stay_lines:
        append_tapered_cylinder_bm(
            bm, Vector(pt_mm_to_m(*p0_mm)), Vector(pt_mm_to_m(*p1_mm)), mm_to_m(r_mm), mm_to_m(r_mm), segments=5, cap_ends=False
        )

    finish_bmesh_object(bm, "Rigging_StandingShroudsAndStays", col, mats["Mat_Rigging"], smooth=False)
    finish_bmesh_object(bm_deadeyes, "Rigging_Deadeyes", col, mats["Mat_CharredOakTrim"], smooth=False)
    finish_bmesh_object(bm_chains, "Rigging_Chainplates", col, mats["Mat_CannonMetal"], smooth=False)
    return col


def build_masts_and_sails(
    spec: dict[str, Any],
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
    sail_mode: str = "full",
) -> tuple[bpy.types.Collection, bpy.types.Collection]:
    """Build MastsAndSails and Rigging collections from SSOT."""
    col = ensure_collection("MastsAndSails")
    _build_bowsprit(spec, col, mats)
    _build_masts_and_yards(spec, col, mats)
    jib_sheets = _build_sails(spec, col, mats, sail_mode=sail_mode)
    rig_col = _build_standing_rigging(spec, hull, mats, jib_sheets)
    return (col, rig_col)
