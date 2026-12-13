"""
Three-Masted Tall-Ship Rig, Bowsprit, Yards, Standing Rigging, and Weathered
Charcoal-Black Linen Sails builder (supports `full` and `furled` sail modes).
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


def _build_bowsprit(
    spec: dict[str, Any],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build stepped bowsprit + jibboom, bowsprit cap, dolphin striker, and spritsail yards."""
    bs = spec["mastsAndSpars"]["bowsprit"]
    p0 = bowsprit_point_mm(bs, 0.0)
    p_cap = bowsprit_point_mm(bs, 0.54)
    p1 = bowsprit_point_mm(bs, 1.0)

    bm = bmesh.new()
    # Main bowsprit spar & overlapping jibboom extending to exact tipXMm (+600mm)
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
    # Bowsprit cap block
    append_box_bm(bm, pt_mm_to_m(p_cap[0], 0.0, p_cap[1] + 2.0), (mm_to_m(9.0), mm_to_m(11.0), mm_to_m(16.0)))

    # Dolphin striker (martingale boom) under bowsprit cap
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

    # Spritsail & spritsail-topsail crossyards slung beneath bowsprit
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


def _build_masts_and_yards(
    spec: dict[str, Any],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    brace_deg: float = 11.0,
) -> None:
    """Build Fore, Main, and Mizzen 3-stage masts, fighting tops, crosstrees, yards, and spanker."""
    bm_spars = bmesh.new()
    bm_tops = bmesh.new()
    bm_trucks = bmesh.new()
    brace_rad = math.radians(brace_deg)

    for mast in spec["mastsAndSpars"]["masts"]:
        # 3 overlapping mast sections (lower, topmast, topgallant/royal)
        for idx, sec in enumerate(mast["sections"]):
            z0, z1 = float(sec["zStartMm"]), float(sec["zEndMm"])
            # Subtle forward step on upper sections like authentic fid/doubling joints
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

        # Brass masthead truck cap at exact truckZMm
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

        # Fighting top (crow's nest) with D-shaped platform, coaming rail & trestletrees
        ft = mast["fightingTop"]
        fz = float(ft["zMm"])
        fx = mast_center_x_mm(mast, fz) + 2.0
        fw, fl, fth = float(ft["widthMm"]), float(ft["lengthMm"]), float(ft["thicknessMm"])
        append_box_bm(bm_tops, pt_mm_to_m(fx, 0.0, fz), (mm_to_m(fl), mm_to_m(fw), mm_to_m(fth)))
        # Fighting top aft & side low guard rim
        append_box_bm(bm_tops, pt_mm_to_m(fx - 0.48 * fl, 0.0, fz + 4.5), (mm_to_m(2.6), mm_to_m(fw), mm_to_m(7.0)))
        for sy in (-0.48 * fw, 0.48 * fw):
            append_box_bm(bm_tops, pt_mm_to_m(fx, sy, fz + 3.5), (mm_to_m(fl), mm_to_m(2.4), mm_to_m(5.0)))

        # Topmast crosstrees
        cz = float(mast["crosstreesZMm"])
        cx = mast_center_x_mm(mast, cz) + 6.0
        for dx_c in (-5.0, 5.0):
            append_box_bm(bm_tops, pt_mm_to_m(cx + dx_c, 0.0, cz), (mm_to_m(2.6), mm_to_m(fw * 0.62), mm_to_m(2.4)))

        # Square yards (slightly braced for dynamic 3D gallery poise)
        for yd in mast["yards"]:
            yz = float(yd["zMm"])
            yx = mast_center_x_mm(mast, yz) + 9.0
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

        # Spanker Boom & Gaff on Mizzenmast (reaches exact aft LOA at X = -440 mm)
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
    span_mm: float,
    drop_mm: float,
    belly_ratio: float,
    hem_depth_mm: float,
    brace_rad: float,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> None:
    """Create a naturally billowed weathered charcoal-black square sail with roach & weathered hem."""
    nu, nv = 16, 12
    half_top = 0.47 * span_mm
    half_bot = 0.51 * span_mm
    belly = max(12.0, drop_mm * belly_ratio)

    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    grid: list[list[int]] = []

    cb, sb = math.cos(brace_rad), math.sin(brace_rad)
    for iv in range(nv):
        v = iv / (nv - 1)  # 0 = head (yard), 1 = foot
        row: list[int] = []
        hw = lerp(half_top, half_bot, v)
        for iu in range(nu):
            u = iu / (nu - 1)  # 0..1 starboard to port
            s = -1.0 + 2.0 * u
            # Graceful wind belly billowing forward (+X local)
            puff = belly * math.sin(math.pi * u) * math.sin(math.pi * (v ** 0.85))
            # Classic upward arched roach at foot + subtle weathered tatter scallop
            roach = 10.0 * (1.0 - s * s) * (v ** 2.2)
            tatter = 0.0
            if iv == nv - 1:
                tatter = -hem_depth_mm * (0.45 + 0.55 * abs(math.sin(7.0 * math.pi * u + yz_mm * 0.03)))
            local_y = s * hw
            local_x = puff + 4.0 * v
            x = yx_mm + local_x * cb + local_y * sb
            y = -local_x * sb + local_y * cb
            z = yz_mm - 4.0 - v * drop_mm + roach + tatter
            row.append(len(verts))
            verts.append(pt_mm_to_m(x, y, z))
        grid.append(row)

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            faces.append((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))

    obj = create_mesh_object(name, verts, faces, col, mat, smooth=True)
    # Give cloth subtle physical thickness so Cycles back-face shading & rim light look natural
    mod = obj.modifiers.new(name="ClothThick", type="SOLIDIFY")
    mod.thickness = mm_to_m(0.8)


def _create_triangular_jib(
    name: str,
    tack_mm: tuple[float, float, float],
    head_mm: tuple[float, float, float],
    clew_mm: tuple[float, float, float],
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> None:
    """Create a billowed triangular jib/staysail stretched between bowsprit and foremast."""
    nu, nv = 12, 10
    p_t = Vector(tack_mm)
    p_h = Vector(head_mm)
    p_c = Vector(clew_mm)

    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []
    grid: list[list[int]] = []

    for iv in range(nv):
        v = iv / (nv - 1)  # 0 = foot, 1 = head
        row: list[int] = []
        for iu in range(nu):
            u = iu / (nu - 1)  # 0 = luff (stay), 1 = leech
            base = (1.0 - v) * p_t.lerp(p_c, u) + v * p_h
            # Wind belly curving cleanly to starboard (-Y)
            belly_y = -18.0 * math.sin(math.pi * u) * math.sin(math.pi * v) * (1.0 - 0.35 * v)
            pt = (base.x, base.y + belly_y, base.z)
            row.append(len(verts))
            verts.append(pt_mm_to_m(pt[0], pt[1], pt[2]))
        grid.append(row)

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            faces.append((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))

    obj = create_mesh_object(name, verts, faces, col, mat, smooth=True)
    mod = obj.modifiers.new(name="ClothThick", type="SOLIDIFY")
    mod.thickness = mm_to_m(0.8)


def _create_spanker_sail(
    mast: dict[str, Any],
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> None:
    """Create the dramatic gaff-rigged mizzen spanker sail."""
    sp = mast["spanker"]
    bz0 = float(sp["boomJawsZMm"])
    gz0 = float(sp["gaffJawsZMm"])
    p_tack = Vector((mast_center_x_mm(mast, bz0) - 8.0, 0.0, bz0 + 4.0))
    p_clew = Vector((float(sp["boomTipXMm"]) + 8.0, 0.0, float(sp["boomTipZMm"]) + 4.0))
    p_throat = Vector((mast_center_x_mm(mast, gz0) - 8.0, 0.0, gz0 - 3.0))
    p_peak = Vector((float(sp["gaffPeakXMm"]) + 4.0, 0.0, float(sp["gaffPeakZMm"]) - 3.0))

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
            belly_y = -24.0 * math.sin(math.pi * u) * math.sin(math.pi * v)
            row.append(len(verts))
            verts.append(pt_mm_to_m(pt.x, pt.y + belly_y, pt.z))
        grid.append(row)

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            faces.append((grid[iv][iu], grid[iv][iu + 1], grid[iv + 1][iu + 1], grid[iv + 1][iu]))

    obj = create_mesh_object("Sail_MizzenSpanker", verts, faces, col, mat, smooth=True)
    mod = obj.modifiers.new(name="ClothThick", type="SOLIDIFY")
    mod.thickness = mm_to_m(0.8)


def _build_sails(
    spec: dict[str, Any],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    sail_mode: str = "full",
    brace_deg: float = 11.0,
) -> None:
    """Build weathered black linen sails in either `full` (billowed) or `furled` mode."""
    sail_cfg = spec["riggingAndSails"]["sails"]
    mat_sail = mats[sail_cfg["materialName"]]
    belly_ratio = float(sail_cfg["squareSailBellyRatio"])
    hem_depth = float(sail_cfg["weatheredHemDepthMm"])
    brace_rad = math.radians(brace_deg)

    if sail_mode == "furled":
        bm_furl = bmesh.new()
        cb, sb = math.cos(brace_rad), math.sin(brace_rad)
        for mast in spec["mastsAndSpars"]["masts"]:
            for yd in mast["yards"]:
                if float(yd["sailDropMm"]) <= 0.0:
                    continue
                yz = float(yd["zMm"]) - 5.0
                yx = mast_center_x_mm(mast, yz) + 10.0
                half_s = 0.44 * float(yd["spanMm"])
                r_mid = max(4.0, 0.055 * float(yd["sailDropMm"]))
                pts = [
                    pt_mm_to_m(yx + (s * half_s) * sb, (s * half_s) * cb, yz)
                    for s in (-1.0, -0.5, 0.0, 0.5, 1.0)
                ]
                append_tube_along_points_bm(bm_furl, pts, mm_to_m(r_mid * 0.7), mm_to_m(r_mid * 0.7), segments=10)
        finish_bmesh_object(bm_furl, "Sails_FurledBundles", col, mat_sail, smooth=True)
        return

    # Full billowed battle-sail presentation
    for mast in spec["mastsAndSpars"]["masts"]:
        for yd in mast["yards"]:
            drop = float(yd["sailDropMm"])
            if drop <= 0.0:
                continue
            yz = float(yd["zMm"])
            yx = mast_center_x_mm(mast, yz) + 10.0
            _create_billowed_square_sail(
                f"Sail_{yd['id']}",
                yx,
                yz,
                float(yd["spanMm"]),
                drop,
                belly_ratio,
                hem_depth,
                brace_rad,
                col,
                mat_sail,
            )
        if mast.get("spanker"):
            _create_spanker_sail(mast, col, mat_sail)

    # Three triangular jibs along the bowsprit stays
    bs = spec["mastsAndSpars"]["bowsprit"]
    fore_m = spec["mastsAndSpars"]["masts"][0]
    for jib in sail_cfg["jibs"]:
        tx, tz = bowsprit_point_mm(bs, float(jib["bowspritT"]))
        hz = float(jib["foreMastZMm"])
        hx = mast_center_x_mm(fore_m, hz) + 6.0
        foot = float(jib["footLengthMm"])
        clew = (tx - foot * 0.88, -10.0, tz + foot * 0.25)
        _create_triangular_jib(f"Sail_{jib['id']}", (tx, 0.0, tz + 4.0), (hx, 0.0, hz), clew, col, mat_sail)


def _build_standing_rigging(
    spec: dict[str, Any],
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Collection:
    """Build shrouds with ratlines, bobstay, forestays, inter-mast stays, and backstays."""
    col = ensure_collection("Rigging")
    bm = bmesh.new()

    masts = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    bs = spec["mastsAndSpars"]["bowsprit"]

    # 1. Shroud fans & ratlines for Fore, Main, and Mizzen masts
    for sg in spec["riggingAndSails"]["shroudGroups"]:
        mast = masts[sg["mastId"]]
        ft_z = float(mast["fightingTop"]["zMm"]) - 2.0
        ft_x = mast_center_x_mm(mast, ft_z) + 2.0
        n_pairs = int(sg["pairsPerSide"])
        x0, x1 = float(sg["channelXStartMm"]), float(sg["channelXEndMm"])
        rad = mm_to_m(0.55 * float(sg["lineDiaMm"]))

        for sign in (1.0, -1.0):
            top_pts: list[Vector] = []
            bot_pts: list[Vector] = []
            for k in range(n_pairs):
                t = k / max(1, n_pairs - 1)
                cx = lerp(x0, x1, t)
                p_hull = hull.params_at_x(cx)
                cz = p_hull.z_sheer_mm - 12.0
                cy = hull.half_breadth_from_params(p_hull, cz) + 9.5
                p_bot = Vector(pt_mm_to_m(cx, sign * cy, cz))
                p_top = Vector(pt_mm_to_m(ft_x + lerp(-7.0, 7.0, t), sign * 6.0, ft_z))
                append_tapered_cylinder_bm(bm, p_bot, p_top, rad, rad, segments=5, cap_ends=False)
                bot_pts.append(p_bot)
                top_pts.append(p_top)

            # Horizontal ratline rungs climbing each shroud fan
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

    # 2. Bobstay, martingale, forestays, inter-mast stays & stern backstays
    fore_m = masts["SPR-MAST-FORE"]
    main_m = masts["SPR-MAST-MAIN"]
    miz_m = masts["SPR-MAST-MIZZEN"]
    bs_mid = bowsprit_point_mm(bs, 0.54)
    bs_out = bowsprit_point_mm(bs, 0.78)
    bs_tip = bowsprit_point_mm(bs, 0.98)
    ds_x = float(bs["dolphinStrikerXMm"])
    ds_t = (ds_x - float(bs["stepXMm"])) / max(1e-6, float(bs["tipXMm"]) - float(bs["stepXMm"]))
    ds_tip_z = bowsprit_point_mm(bs, ds_t)[1] - float(bs["dolphinStrikerLengthMm"])

    stay_lines = [
        # Bobstay & martingale stay under bowsprit
        ((362.0, 0.0, 128.0), (bs_mid[0], 0.0, bs_mid[1]), 0.85),
        ((372.0, 0.0, 152.0), (ds_x + 5.0, 0.0, ds_tip_z), 0.65),
        ((ds_x + 5.0, 0.0, ds_tip_z), (bs_tip[0], 0.0, bs_tip[1]), 0.55),
        # Forestays & jib stays
        ((bs_mid[0], 0.0, bs_mid[1]), (mast_center_x_mm(fore_m, 415.0) + 4.0, 0.0, 415.0), 0.90),
        ((bs_out[0], 0.0, bs_out[1]), (mast_center_x_mm(fore_m, 598.0) + 6.0, 0.0, 598.0), 0.70),
        ((bs_tip[0], 0.0, bs_tip[1]), (mast_center_x_mm(fore_m, 710.0) + 8.0, 0.0, 710.0), 0.55),
        # Main stays to foremast
        ((mast_center_x_mm(fore_m, 235.0), 0.0, 235.0), (mast_center_x_mm(main_m, 452.0) + 4.0, 0.0, 452.0), 0.95),
        ((mast_center_x_mm(fore_m, 420.0) + 4.0, 0.0, 420.0), (mast_center_x_mm(main_m, 660.0) + 6.0, 0.0, 660.0), 0.70),
        ((mast_center_x_mm(fore_m, 608.0) + 6.0, 0.0, 608.0), (mast_center_x_mm(main_m, 785.0) + 8.0, 0.0, 785.0), 0.55),
        # Mizzen stays to mainmast
        ((mast_center_x_mm(main_m, 255.0), 0.0, 255.0), (mast_center_x_mm(miz_m, 390.0) + 4.0, 0.0, 390.0), 0.75),
        ((mast_center_x_mm(main_m, 458.0) + 4.0, 0.0, 458.0), (mast_center_x_mm(miz_m, 548.0) + 6.0, 0.0, 548.0), 0.60),
        ((mast_center_x_mm(main_m, 668.0) + 6.0, 0.0, 668.0), (mast_center_x_mm(miz_m, 650.0) + 8.0, 0.0, 650.0), 0.50),
    ]
    # Standing backstays port & starboard from upper masts to aft channels
    for mast, ch_x, ch_y in (
        (fore_m, 155.0, 96.0),
        (main_m, -65.0, 94.0),
        (miz_m, -278.0, 66.0),
    ):
        cz = float(mast["crosstreesZMm"])
        cx = mast_center_x_mm(mast, cz) + 6.0
        sz = hull.params_at_x(ch_x).z_sheer_mm - 12.0
        for sign in (1.0, -1.0):
            stay_lines.append(((ch_x, sign * ch_y, sz), (cx, sign * 4.0, cz), 0.55))

    for p0_mm, p1_mm, r_mm in stay_lines:
        append_tapered_cylinder_bm(
            bm, Vector(pt_mm_to_m(*p0_mm)), Vector(pt_mm_to_m(*p1_mm)), mm_to_m(r_mm), mm_to_m(r_mm), segments=5, cap_ends=False
        )

    finish_bmesh_object(bm, "Rigging_StandingShroudsAndStays", col, mats["Mat_Rigging"], smooth=False)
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
    _build_sails(spec, col, mats, sail_mode=sail_mode)
    rig_col = _build_standing_rigging(spec, hull, mats)
    return (col, rig_col)
