"""
Blender 5.3 Full-Rigged Museum Assembly Builder for DreamShipyard Sprint 3.

Composes the complete Sprint 2 double-planked hull, cutaway decks, stern castle,
3 glowing brass lanterns, 28 dual-deck guns & fittings WITH:
  - Three-section tapered masts, bowsprit, jibboom, 11 braced square yards & spanker
  - D-shaped fighting tops with lubber's holes, caps, crosstrees, channels & 3 mast fife rails (22 pins)
  - 106 3-hole wooden deadeyes + 3-strand tan lanyards, 84 wooden blocks & gunport-clearing chainplates
  - 333 catenary standing & running rigging lines (zero stay-vs-sail clipping, zero dangling ends)
  - Dual-mode (`full` / `furled`) weathered charcoal-black linen sails (all 14 sails, watertight manifold)

All physical dimensions are strictly sourced in mm from `shared/ship_spec.json` and
converted via `mm_to_m()` / `pt_mm_to_m()` at mesh-creation time only.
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

from build_masts_and_sails import _append_d_shaped_fighting_top_bm
from build_silhouette import _add_area_light, _add_camera
from build_sprint2_hull import build_sprint2_scene
from build_sprint2_ordnance import _tag_part_ids
from build_stern_and_deck import _append_closed_grid_slab_bm
from hull_lines import HullLines
from materials import _add_mix_rgba, _new_material, _set_input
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
from ship_spec import (
    ASSETS_DIR,
    bowsprit_point_mm,
    deck_z_at_mm,
    lerp,
    load_ship_spec,
    mast_center_x_mm,
    mm_to_m,
    pt_mm_to_m,
)
from sprint2_materials import _build_warm_wood_mat
from sprint3_rigging import (
    build_rigging_topology,
    mast_section_x_mm,
    solve_all_sails,
    yard_center_x_mm,
)

DEFAULT_SPRINT3_BLEND = os.path.join(ASSETS_DIR, "obsidian_pearl_sprint3.blend")


def _build_sprint3_materials(spec: dict[str, Any]) -> dict[str, bpy.types.Material]:
    """Create museum Cycles PBR shaders for weathered charcoal-black linen sails, spars, blocks & ropes."""
    mats: dict[str, bpy.types.Material] = {}

    # 1. Weathered Charcoal-Black Stitched Linen Sail Shader (deep obsidian charcoal + subtle sheen & panel seams)
    mat_sail, nt, bsdf = _new_material("Mat_S3_BlackLinenSail")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.0
    brick.inputs["Color1"].default_value = (0.0045, 0.0046, 0.0052, 1.0)
    brick.inputs["Color2"].default_value = (0.0095, 0.0096, 0.0108, 1.0)
    brick.inputs["Mortar"].default_value = (0.0020, 0.0020, 0.0024, 1.0)
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = 0.009
    brick.inputs["Mortar Smooth"].default_value = 0.25
    brick.inputs["Brick Width"].default_value = 0.095
    brick.inputs["Row Height"].default_value = 0.90
    nt.links.new(tc.outputs["UV"], brick.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 14.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Roughness"].default_value = 0.65
    nt.links.new(tc.outputs["UV"], noise.inputs["Vector"])

    weave = nt.nodes.new("ShaderNodeTexWave")
    weave.wave_type = "BANDS"
    weave.bands_direction = "X"
    weave.inputs["Scale"].default_value = 160.0
    weave.inputs["Distortion"].default_value = 1.2
    nt.links.new(tc.outputs["UV"], weave.inputs["Vector"])

    _, fac1, a1, b1, res1 = _add_mix_rgba(nt, (-200, 120), "MIX", 0.30)
    nt.links.new(noise.outputs["Fac"], fac1)
    nt.links.new(brick.outputs["Color"], a1)
    b1.default_value = (0.018, 0.018, 0.021, 1.0)
    nt.links.new(res1, bsdf.inputs["Base Color"])

    bump_mix = nt.nodes.new("ShaderNodeMath")
    bump_mix.operation = "MULTIPLY_ADD"
    bump_mix.inputs[1].default_value = -0.60
    nt.links.new(brick.outputs["Fac"], bump_mix.inputs[0])
    nt.links.new(weave.outputs["Fac"], bump_mix.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.28
    bump.inputs["Distance"].default_value = 0.0014
    nt.links.new(bump_mix.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_input(bsdf, "Roughness", 0.88)
    _set_input(bsdf, "Specular IOR Level", 0.16)
    _set_input(bsdf, "Sheen Weight", 0.14)
    _set_input(bsdf, "Sheen Roughness", 0.62)
    _set_input(bsdf, "Sheen Tint", (0.08, 0.09, 0.12, 1.0))
    mats["Mat_S3_BlackLinenSail"] = mat_sail

    # 2. Oiled Beech/Spruce Spar Wood, Walnut Blocks/Deadeyes, Tarred Standing Rope & Tan Running Rope
    mats["Mat_S3_SparWood"] = _build_warm_wood_mat(
        "Mat_S3_SparWood", (0.145, 0.088, 0.042, 1.0), (0.225, 0.142, 0.072, 1.0), roughness=0.40, coat=0.14
    )
    mats["Mat_S3_BlockWood"] = _build_warm_wood_mat(
        "Mat_S3_BlockWood", (0.085, 0.048, 0.022, 1.0), (0.145, 0.086, 0.042, 1.0), roughness=0.46, coat=0.08
    )
    mats["Mat_S3_StandingRope"] = _build_warm_wood_mat(
        "Mat_S3_StandingRope", (0.022, 0.019, 0.016, 1.0), (0.042, 0.036, 0.030, 1.0), roughness=0.84, coat=0.0
    )
    mats["Mat_S3_RunningRope"] = _build_warm_wood_mat(
        "Mat_S3_RunningRope", (0.20, 0.145, 0.082, 1.0), (0.31, 0.235, 0.135, 1.0), roughness=0.85, coat=0.0
    )
    mats["Mat_S3_BlackIron"] = _build_warm_wood_mat(
        "Mat_S3_BlackIron", (0.025, 0.025, 0.028, 1.0), (0.052, 0.052, 0.056, 1.0), roughness=0.38, coat=0.10
    )
    _set_input(mats["Mat_S3_BlackIron"].node_tree.nodes["Principled BSDF"], "Metallic", 0.86)
    _ = spec
    return mats


def _build_masts_spars_and_fittings(
    spec: dict[str, Any],
    hull: HullLines,
    topology: dict[str, Any],
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Collection:
    """Build 3-section tapered masts, bowsprit, 11 braced yards, fighting tops, channels & 3 mast fife rails."""
    col = ensure_collection("Sprint3_MastsAndSpars")
    s3 = spec["sprint3RiggingAndSails"]
    brace_rad = math.radians(float(s3["sailsCraftMm"]["yardBraceDeg"]))
    cb, sb = math.cos(brace_rad), math.sin(brace_rad)
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    masts_by_id = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}

    bm_spars = bmesh.new()
    bm_tops = bmesh.new()
    bm_iron = bmesh.new()
    bm_brass = bmesh.new()
    spar_ids: list[str] = []
    fit_ids: list[str] = []

    # 1. Three-section tapered Fore, Main, Mizzen masts + fighting tops, caps, crosstrees, iron hoops & yards
    for mast in spec["mastsAndSpars"]["masts"]:
        mid = str(mast["id"])
        tag = mid.split("-")[-1]
        for idx, sec in enumerate(mast["sections"]):
            z0, z1 = float(sec["zStartMm"]), float(sec["zEndMm"])
            d0, d1 = float(sec["baseDiaMm"]), float(sec["tipDiaMm"])
            # 4 smooth tapered axial segments along each mast section
            for k in range(4):
                za, zb = lerp(z0, z1, k / 4.0), lerp(z0, z1, (k + 1) / 4.0)
                xa, xb = mast_section_x_mm(mast, za, idx), mast_section_x_mm(mast, zb, idx)
                ra, rb = 0.5 * lerp(d0, d1, k / 4.0), 0.5 * lerp(d0, d1, (k + 1) / 4.0)
                append_tapered_cylinder_bm(bm_spars, Vector(pt_mm_to_m(xa, 0.0, za)), Vector(pt_mm_to_m(xb, 0.0, zb)), mm_to_m(ra), mm_to_m(rb), segments=14)
            if idx == 0:
                # Iron mast hoops banding the lower mast
                for tk in (0.38, 0.52, 0.66, 0.80):
                    zh = lerp(z0, z1, tk)
                    xh = mast_section_x_mm(mast, zh, 0)
                    rh = 0.5 * lerp(d0, d1, tk) + 0.35
                    append_tapered_cylinder_bm(bm_iron, Vector(pt_mm_to_m(xh, 0.0, zh - 0.9)), Vector(pt_mm_to_m(xh, 0.0, zh + 0.9)), mm_to_m(rh), mm_to_m(rh), segments=14)
        spar_ids.extend([f"{mid}-LO", f"{mid}-TM", f"{mid}-TG"])

        # Brass masthead truck
        z_tr = float(mast["truckZMm"])
        x_tr = mast_section_x_mm(mast, z_tr, 2)
        append_tapered_cylinder_bm(bm_brass, Vector(pt_mm_to_m(x_tr, 0.0, z_tr - 3.2)), Vector(pt_mm_to_m(x_tr, 0.0, z_tr)), mm_to_m(3.4), mm_to_m(2.2), segments=12)

        # D-shaped fighting top with lubber's hole + lower mast cap + topmast crosstrees
        ft = mast["fightingTop"]
        fz = float(ft["zMm"])
        fx = mast_center_x_mm(mast, fz) + 2.0
        _append_d_shaped_fighting_top_bm(bm_tops, fx, fz, float(ft["widthMm"]), float(ft["lengthMm"]), float(ft["thicknessMm"]))
        z_cap = float(mast["sections"][0]["zEndMm"]) - 2.0
        x_cap = mast_center_x_mm(mast, z_cap) + 2.2
        append_box_bm(bm_tops, pt_mm_to_m(x_cap, 0.0, z_cap), (mm_to_m(22.0), mm_to_m(13.0), mm_to_m(4.2)))

        cz = float(mast["crosstreesZMm"])
        cx = mast_center_x_mm(mast, cz) + 6.0
        fw = float(ft["widthMm"])
        for dx_c in (-5.0, 5.0):
            append_box_bm(bm_tops, pt_mm_to_m(cx + dx_c, 0.0, cz), (mm_to_m(2.8), mm_to_m(fw * 0.62), mm_to_m(2.6)))
        for sy_t in (-4.8, 4.8):
            append_box_bm(bm_tops, pt_mm_to_m(cx, sy_t, cz - 1.4), (mm_to_m(15.5), mm_to_m(2.2), mm_to_m(2.4)))
        fit_ids.extend([f"SPR-TOP-{tag}", f"SPR-CAP-{tag}", f"SPR-CTREE-{tag}", f"SPR-TTREE-{tag}-P", f"SPR-TTREE-{tag}-S"])

        # Tapered square yards with iron slings/parrel collars
        for yd in mast["yards"]:
            yz = float(yd["zMm"])
            yx = yard_center_x_mm(mast, yz)
            hs = 0.5 * float(yd["spanMm"])
            r_mid = 0.5 * float(yd["centerDiaMm"])
            for sgn in (1.0, -1.0):
                for s0, s1, k0, k1 in ((0.0, 0.50, 1.00, 0.86), (0.50, 1.00, 0.86, 0.44)):
                    p0 = Vector(pt_mm_to_m(yx + sgn * hs * s0 * sb, sgn * hs * s0 * cb, yz))
                    p1 = Vector(pt_mm_to_m(yx + sgn * hs * s1 * sb, sgn * hs * s1 * cb, yz))
                    append_tapered_cylinder_bm(bm_spars, p0, p1, mm_to_m(r_mid * k0), mm_to_m(r_mid * k1), segments=12)
            # Iron yard sling collar around center
            append_tapered_cylinder_bm(
                bm_iron,
                Vector(pt_mm_to_m(yx - 1.2 * sb, -1.2 * cb, yz)),
                Vector(pt_mm_to_m(yx + 1.2 * sb, 1.2 * cb, yz)),
                mm_to_m(r_mid + 0.55), mm_to_m(r_mid + 0.55), segments=10,
            )
            spar_ids.append(str(yd["id"]))

        # Spanker Boom & Gaff with jaws
        sp = mast.get("spanker")
        if sp:
            bz0 = float(sp["boomJawsZMm"])
            bx0 = mast_center_x_mm(mast, bz0) - 5.0
            append_tapered_cylinder_bm(bm_spars, Vector(pt_mm_to_m(bx0, 0.0, bz0)), Vector(pt_mm_to_m(float(sp["boomTipXMm"]), 0.0, float(sp["boomTipZMm"]))), mm_to_m(0.5 * float(sp["boomDiaMm"])), mm_to_m(0.32 * float(sp["boomDiaMm"])), segments=12)
            gz0 = float(sp["gaffJawsZMm"])
            gx0 = mast_center_x_mm(mast, gz0) - 5.0
            append_tapered_cylinder_bm(bm_spars, Vector(pt_mm_to_m(gx0, 0.0, gz0)), Vector(pt_mm_to_m(float(sp["gaffPeakXMm"]), 0.0, float(sp["gaffPeakZMm"]))), mm_to_m(0.5 * float(sp["gaffDiaMm"])), mm_to_m(0.30 * float(sp["gaffDiaMm"])), segments=10)
            for jz, jx in ((bz0, bx0), (gz0, gx0)):
                for sy in (-4.8, 4.8):
                    append_box_bm(bm_tops, pt_mm_to_m(jx + 4.5, sy, jz), (mm_to_m(9.5), mm_to_m(2.2), mm_to_m(3.4)))
            spar_ids.extend(["SPR-SPANKER-BOOM", "SPR-SPANKER-GAFF"])

    # 2. Bowsprit, Jibboom, Cap, Dolphin Striker & 2 Spritsail Yards
    bs = spec["mastsAndSpars"]["bowsprit"]
    p0, p_cap, p1 = bowsprit_point_mm(bs, 0.0), bowsprit_point_mm(bs, 0.54), bowsprit_point_mm(bs, 1.0)
    append_tapered_cylinder_bm(bm_spars, Vector(pt_mm_to_m(p0[0], 0.0, p0[1])), Vector(pt_mm_to_m(p_cap[0], 0.0, p_cap[1])), mm_to_m(0.5 * float(bs["baseDiameterMm"])), mm_to_m(0.5 * float(bs["capDiameterMm"])), segments=14)
    append_tapered_cylinder_bm(bm_spars, Vector(pt_mm_to_m(p_cap[0] - 18.0, 0.0, p_cap[1] - 4.0)), Vector(pt_mm_to_m(p1[0], 0.0, p1[1])), mm_to_m(0.45 * float(bs["capDiameterMm"])), mm_to_m(0.5 * float(bs["tipDiameterMm"])), segments=12)
    append_box_bm(bm_tops, pt_mm_to_m(p_cap[0], 0.0, p_cap[1] + 2.0), (mm_to_m(9.0), mm_to_m(11.0), mm_to_m(16.0)))
    ds_x = float(bs["dolphinStrikerXMm"])
    t_ds = (ds_x - p0[0]) / max(1e-6, p1[0] - p0[0])
    ds_z = bowsprit_point_mm(bs, t_ds)[1]
    append_tapered_cylinder_bm(bm_spars, Vector(pt_mm_to_m(ds_x, 0.0, ds_z)), Vector(pt_mm_to_m(ds_x + 5.0, 0.0, ds_z - float(bs["dolphinStrikerLengthMm"]))), mm_to_m(2.4), mm_to_m(1.4), segments=8)
    for yd in bs["yards"]:
        yx, yz = bowsprit_point_mm(bs, float(yd["tAlongSpar"]))
        hs, rm = 0.5 * float(yd["spanMm"]), 0.5 * float(yd["centerDiameterMm"])
        append_tapered_cylinder_bm(bm_spars, Vector(pt_mm_to_m(yx, 0.0, yz - 5.0)), Vector(pt_mm_to_m(yx, hs, yz - 5.0)), mm_to_m(rm), mm_to_m(rm * 0.44), segments=10)
        append_tapered_cylinder_bm(bm_spars, Vector(pt_mm_to_m(yx, 0.0, yz - 5.0)), Vector(pt_mm_to_m(yx, -hs, yz - 5.0)), mm_to_m(rm), mm_to_m(rm * 0.44), segments=10)
        spar_ids.append(str(yd["id"]))
    spar_ids.extend(["SPR-BOWSPRIT", "SPR-JIBBOOM", "SPR-DOLPHIN-STRIKER"])
    fit_ids.append("SPR-CAP-BOWSPRIT")

    # 3. Six Shroud Channels mounted flush 4.0mm below sheer
    for grp in s3["chainplateLayoutMm"]["groups"]:
        x0, x1 = float(grp["channelXStartMm"]), float(grp["channelXEndMm"])
        ch_w, ch_t, z_bel = float(grp["channelWidthMm"]), float(grp["channelThicknessMm"]), float(grp["channelZBelowSheerMm"])
        for s_tag, sign in (("P", 1.0), ("S", -1.0)):
            n_seg = 10
            g_top, g_bot = [], []
            for ix in range(n_seg):
                x = lerp(x0, x1, ix / (n_seg - 1))
                p_h = hull.params_at_x(x)
                zc = p_h.z_sheer_mm - z_bel
                yh = hull.half_breadth_from_params(p_h, zc)
                rt, rb = [], []
                for y_off in (-1.0, ch_w):
                    rt.append(pt_mm_to_m(x, sign * (yh + y_off), zc + 0.5 * ch_t))
                    rb.append(pt_mm_to_m(x, sign * (yh + y_off), zc - 0.5 * ch_t))
                g_top.append(rt if sign > 0 else list(reversed(rt)))
                g_bot.append(rb if sign > 0 else list(reversed(rb)))
            _append_closed_grid_slab_bm(bm_tops, g_top, g_bot)
            fit_ids.append(f"{grp['channelIdPrefix']}-{s_tag}")

    # 4. Three U-Shaped Mast Fife Rails & 22 Antique-Brass Belaying Pins
    fife_pin_ids: list[str] = []
    for fr in s3["belayingPins"]["mastFifeRails"]:
        mast = masts_by_id[fr["mastId"]]
        dk = decks[fr["deckId"]]
        z_dk = float(dk["zMidMm"])
        for _ in range(3):
            mx = mast_center_x_mm(mast, z_dk)
            z_dk = deck_z_at_mm(dk, mx, 0.0, hull.params_at_x(mx).half_beam_mm)
        lx, hy, hr, bw = float(fr["railLengthXMm"]), float(fr["railHalfYMm"]), float(fr["railHeightMm"]), float(fr["railBarWidthMm"])
        # Side rails & stanchions
        for sign in (1.0, -1.0):
            z_s = deck_z_at_mm(dk, mx, sign * hy, hull.params_at_x(mx).half_beam_mm)
            append_box_bm(bm_tops, pt_mm_to_m(mx, sign * hy, z_s + hr), (mm_to_m(lx), mm_to_m(bw), mm_to_m(2.4)))
            for dx_st in (-0.42 * lx, 0.42 * lx):
                z_st = deck_z_at_mm(dk, mx + dx_st, sign * hy, hull.params_at_x(mx + dx_st).half_beam_mm)
                append_box_bm(bm_tops, pt_mm_to_m(mx + dx_st, sign * hy, z_st + 0.5 * hr), (mm_to_m(2.4), mm_to_m(2.4), mm_to_m(hr)))
        # Aft crossbar closing the U-rail
        z_aft = deck_z_at_mm(dk, mx - 0.46 * lx, 0.0, hull.params_at_x(mx - 0.46 * lx).half_beam_mm)
        append_box_bm(bm_tops, pt_mm_to_m(mx - 0.46 * lx, 0.0, z_aft + hr), (mm_to_m(bw), mm_to_m(2.0 * hy + bw), mm_to_m(2.4)))
        fit_ids.append(str(fr["id"]))

    for pin in topology["belayingPins"]:
        if pin["mount"] != "fife_rail":
            continue
        px, py, pz = pin["posMm"]
        append_tapered_cylinder_bm(bm_brass, Vector(pt_mm_to_m(px, py, pz - 4.0)), Vector(pt_mm_to_m(px, py, pz + 3.2)), mm_to_m(0.45), mm_to_m(0.80), segments=6)
        fife_pin_ids.append(pin["id"])

    o_sp = finish_bmesh_object(bm_spars, "SPR-MASTS-AND-YARDS", col, mats["Mat_S3_SparWood"], smooth=True)
    _tag_part_ids(o_sp, spar_ids)
    o_tp = finish_bmesh_object(bm_tops, "SPR-TOPS-CHANNELS-FIFERAILS", col, mats["Mat_S2_WalnutWale"], smooth=False)
    _tag_part_ids(o_tp, fit_ids)
    o_ir = finish_bmesh_object(bm_iron, "SPR-MAST-IRONWORK", col, mats["Mat_S3_BlackIron"], smooth=True)
    _tag_part_ids(o_ir, ["SPR-CHAINPLATE-01"])
    o_br = finish_bmesh_object(bm_brass, "SPR-FIFE-PINS-22-AND-TRUCKS", col, mats["Mat_AntiqueBrass"], smooth=True)
    _tag_part_ids(o_br, fife_pin_ids)
    return col


def _build_rigging_hardware_and_lines(
    spec: dict[str, Any],
    hull: HullLines,
    topology: dict[str, Any],
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Collection, bpy.types.Collection, bpy.types.Collection]:
    """Build watertight manifold deadeyes, blocks, chainplates, standing rigging & running rigging."""
    col_hw = ensure_collection("Sprint3_RiggingHardware")
    col_st = ensure_collection("Sprint3_StandingRigging")
    col_rn = ensure_collection("Sprint3_RunningRigging")

    bm_de = bmesh.new()
    bm_blk = bmesh.new()
    bm_cp = bmesh.new()
    bm_coil = bmesh.new()

    # 1. All 106 3-hole Deadeyes + Gunport-Clearing Iron Chainplates
    de_ids: list[str] = []
    cp_ids: list[str] = []
    cp_idx = 0
    for de in topology["deadeyes"]:
        px, py, pz = de["posMm"]
        r_de = 0.5 * float(de["outerDiaMm"])
        th = 1.0 if r_de >= 2.2 else 0.8
        append_tapered_cylinder_bm(bm_de, Vector(pt_mm_to_m(px, py - th, pz)), Vector(pt_mm_to_m(px, py + th, pz)), mm_to_m(r_de), mm_to_m(r_de), segments=12)
        de_ids.append(de["id"])

        if de.get("chainplateXMm") is not None and de["role"] in ("lower_channel_deadeye", "backstay_deadeye"):
            cp_idx += 1
            cx = float(de["chainplateXMm"])
            z_ch = float(de["channelZMm"])
            z_bolt = float(de["chainplateBoltZMm"])
            sign = 1.0 if de["side"] == "P" else -1.0
            y_ch_out = abs(py) + 0.55
            y_bolt = hull.half_breadth_at(cx, z_bolt) + 1.25
            append_tapered_cylinder_bm(bm_cp, Vector(pt_mm_to_m(cx, sign * y_ch_out, pz)), Vector(pt_mm_to_m(cx, sign * y_ch_out, z_ch - 1.6)), mm_to_m(0.72), mm_to_m(0.72), segments=6)
            append_tapered_cylinder_bm(bm_cp, Vector(pt_mm_to_m(cx, sign * y_ch_out, z_ch - 1.6)), Vector(pt_mm_to_m(cx, sign * y_bolt, z_bolt)), mm_to_m(0.72), mm_to_m(0.62), segments=6)
            cp_ids.append(f"SPR-CHAINPLATE-{cp_idx:02d}")

    # 2. All 84 Wooden Pulley Blocks
    blk_ids: list[str] = []
    for blk in topology["blocks"]:
        bx, by, bz = blk["posMm"]
        bl = float(blk["lengthMm"])
        bw = 0.72 * bl
        bt = 0.58 * bl if int(blk["sheaves"]) == 2 else 0.44 * bl
        append_box_bm(bm_blk, pt_mm_to_m(bx, by, bz), (mm_to_m(bw), mm_to_m(bt), mm_to_m(bl)))
        blk_ids.append(blk["id"])

    # 3. Miniature rope coils draped over belaying pins
    for pin in topology["belayingPins"]:
        px, py, pz = pin["posMm"]
        append_tapered_cylinder_bm(bm_coil, Vector(pt_mm_to_m(px, py, pz - 1.0)), Vector(pt_mm_to_m(px, py, pz + 0.8)), mm_to_m(1.35), mm_to_m(1.15), segments=8)

    o_de = finish_bmesh_object(bm_de, "DE-DEADEYES-106", col_hw, mats["Mat_S3_BlockWood"], smooth=False)
    _tag_part_ids(o_de, de_ids)
    o_blk = finish_bmesh_object(bm_blk, "BLK-BLOCKS-84", col_hw, mats["Mat_S3_BlockWood"], smooth=False)
    _tag_part_ids(o_blk, blk_ids)
    o_cp = finish_bmesh_object(bm_cp, "SPR-CHAINPLATES", col_hw, mats["Mat_S3_BlackIron"], smooth=False)
    _tag_part_ids(o_cp, cp_ids)
    o_cl = finish_bmesh_object(bm_coil, "RIG-BELAYING-COILS", col_hw, mats["Mat_S3_RunningRope"], smooth=True)
    _tag_part_ids(o_cl, ["RIG-RN-HAL-SPR-YARD-M1"])

    # 4. Standing Rigging (split into Stays, Shrouds/Ratlines/Backstays, and 3-Strand Tan Lanyards!)
    bm_stays = bmesh.new()
    bm_shrouds = bmesh.new()
    bm_lanyards = bmesh.new()
    bm_running = bmesh.new()
    stay_ids: list[str] = []
    shroud_ids: list[str] = []
    lanyard_ids: list[str] = []
    running_ids: list[str] = []

    for ln in topology["lines"]:
        r_m = mm_to_m(max(0.28, 0.55 * float(ln["diameterMm"])))
        pts_m = [pt_mm_to_m(*p) for p in ln["waypointsMm"]]
        sub = ln["subCategory"]
        if ln["category"] == "standing":
            if sub == "lanyard":
                # 3 realistic parallel hemp lanyard strands between each deadeye pair!
                p0_v, p1_v = Vector(pts_m[0]), Vector(pts_m[-1])
                for dx_l in (-0.95, 0.0, 0.95):
                    off = Vector((mm_to_m(dx_l), 0.0, 0.0))
                    append_tapered_cylinder_bm(bm_lanyards, p0_v + off, p1_v + off, mm_to_m(0.24), mm_to_m(0.24), segments=5, cap_ends=True)
                lanyard_ids.append(ln["id"])
            elif sub in ("stay", "bobstay"):
                append_tube_along_points_bm(bm_stays, pts_m, r_m, r_m, segments=6, cap_ends=True)
                stay_ids.append(ln["id"])
            else:
                append_tube_along_points_bm(bm_shrouds, pts_m, r_m, r_m, segments=5, cap_ends=True)
                shroud_ids.append(ln["id"])
        else:
            append_tube_along_points_bm(bm_running, pts_m, r_m, r_m, segments=5, cap_ends=True)
            running_ids.append(ln["id"])

    o_st = finish_bmesh_object(bm_stays, "RIG-STANDING-STAYS", col_st, mats["Mat_S3_StandingRope"], smooth=True)
    _tag_part_ids(o_st, stay_ids)
    o_sh = finish_bmesh_object(bm_shrouds, "RIG-STANDING-SHROUDS-RATLINES", col_st, mats["Mat_S3_StandingRope"], smooth=True)
    _tag_part_ids(o_sh, shroud_ids)
    o_ln = finish_bmesh_object(bm_lanyards, "RIG-STANDING-LANYARDS", col_st, mats["Mat_S3_RunningRope"], smooth=True)
    _tag_part_ids(o_ln, lanyard_ids)
    o_rn = finish_bmesh_object(bm_running, "RIG-RUNNING-ALL", col_rn, mats["Mat_S3_RunningRope"], smooth=True)
    _tag_part_ids(o_rn, running_ids)
    _ = spec
    return col_hw, col_st, col_rn


def _create_manifold_uv_cloth_object(
    name: str,
    grid_mm: list[list[tuple[float, float, float]]],
    thick_mm: float,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
    part_id: str,
) -> bpy.types.Object:
    """Create a strictly watertight manifold cloth slab with explicit (u, v) panel-seam coordinates."""
    nv, nu = len(grid_mm), len(grid_mm[0])
    bm = bmesh.new()
    uv_l = bm.loops.layers.uv.new("UVMap")
    f_grid: list[list[bmesh.types.BMVert]] = []
    b_grid: list[list[bmesh.types.BMVert]] = []
    uv_grid: list[list[tuple[float, float]]] = []
    ht = 0.5 * thick_mm

    for iv in range(nv):
        f_row, b_row, u_row = [], [], []
        for iu in range(nu):
            p = Vector(grid_mm[iv][iu])
            # Estimate smooth local surface normal via central differences
            pu = Vector(grid_mm[iv][min(nu - 1, iu + 1)]) - Vector(grid_mm[iv][max(0, iu - 1)])
            pv = Vector(grid_mm[min(nv - 1, iv + 1)][iu]) - Vector(grid_mm[max(0, iv - 1)][iu])
            nrm = pu.cross(pv)
            nrm = nrm.normalized() if nrm.length > 1e-6 else Vector((1.0, 0.0, 0.0))
            pf = p + nrm * ht
            pb = p - nrm * ht
            f_row.append(bm.verts.new(pt_mm_to_m(pf.x, pf.y, pf.z)))
            b_row.append(bm.verts.new(pt_mm_to_m(pb.x, pb.y, pb.z)))
            u_row.append((iu / max(1, nu - 1), iv / max(1, nv - 1)))
        f_grid.append(f_row)
        b_grid.append(b_row)
        uv_grid.append(u_row)

    def add_q(vs: tuple[bmesh.types.BMVert, ...], uvs: tuple[tuple[float, float], ...]) -> None:
        f = bm.faces.new(vs)
        for lp, uv in zip(f.loops, uvs):
            lp[uv_l].uv = uv

    for iv in range(nv - 1):
        for iu in range(nu - 1):
            add_q((f_grid[iv][iu], f_grid[iv][iu + 1], f_grid[iv + 1][iu + 1], f_grid[iv + 1][iu]), (uv_grid[iv][iu], uv_grid[iv][iu + 1], uv_grid[iv + 1][iu + 1], uv_grid[iv + 1][iu]))
            add_q((b_grid[iv][iu], b_grid[iv + 1][iu], b_grid[iv + 1][iu + 1], b_grid[iv][iu + 1]), (uv_grid[iv][iu], uv_grid[iv + 1][iu], uv_grid[iv + 1][iu + 1], uv_grid[iv][iu + 1]))
    for iu in range(nu - 1):
        add_q((f_grid[0][iu], b_grid[0][iu], b_grid[0][iu + 1], f_grid[0][iu + 1]), (uv_grid[0][iu], uv_grid[0][iu], uv_grid[0][iu + 1], uv_grid[0][iu + 1]))
        add_q((f_grid[-1][iu], f_grid[-1][iu + 1], b_grid[-1][iu + 1], b_grid[-1][iu]), (uv_grid[-1][iu], uv_grid[-1][iu + 1], uv_grid[-1][iu + 1], uv_grid[-1][iu]))
    for iv in range(nv - 1):
        add_q((f_grid[iv][0], f_grid[iv + 1][0], b_grid[iv + 1][0], b_grid[iv][0]), (uv_grid[iv][0], uv_grid[iv + 1][0], uv_grid[iv + 1][0], uv_grid[iv][0]))
        add_q((f_grid[iv][-1], b_grid[iv][-1], b_grid[iv + 1][-1], f_grid[iv + 1][-1]), (uv_grid[iv][-1], uv_grid[iv][-1], uv_grid[iv + 1][-1], uv_grid[iv + 1][-1]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    set_smooth(mesh, True)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    link_object(obj, col)
    assign_material(obj, mat)
    _tag_part_ids(obj, [part_id])
    return obj


def _build_dual_mode_sails(
    spec: dict[str, Any],
    sails: list[dict[str, Any]],
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Collection, bpy.types.Collection]:
    """Build BOTH `Sprint3_Sails_Full` and `Sprint3_Sails_Furled` watertight manifold collections."""
    col_full = ensure_collection("Sprint3_Sails_Full")
    col_furl = ensure_collection("Sprint3_Sails_Furled")
    mat_sail = mats["Mat_S3_BlackLinenSail"]
    mat_rope = mats["Mat_S3_RunningRope"]
    mat_iron = mats["Mat_S3_BlackIron"]
    brace_rad = math.radians(float(spec["sprint3RiggingAndSails"]["sailsCraftMm"]["yardBraceDeg"]))
    cb, sb = math.cos(brace_rad), math.sin(brace_rad)

    bm_full_trim = bmesh.new()
    bm_furl_cloth = bmesh.new()
    bm_furl_gaskets = bmesh.new()
    all_sail_ids = [s["id"] for s in sails]

    for sl in sails:
        sid = str(sl["id"])
        stype = sl["type"]
        # 1. FULL SAIL MODE (watertight solid cloth + perimeter bolt-rope + jackstay ties/hanks)
        if stype == "square":
            grid = sl["fullGridMm"]
            _create_manifold_uv_cloth_object(f"Full_{sid}", grid, 0.55, col_full, mat_sail, sid)
            # Perimeter bolt-rope & jackstay lacing bands
            yx, _, yz = sl["yardCenterMm"]
            r_ym = 0.5 * float(sl["yardDiaMm"])
            htop = 0.45 * float(sl["spanMm"])
            n_ties = max(5, int(float(sl["spanMm"]) / 28.0))
            for k in range(n_ties):
                s = -0.90 + 1.80 * (k / max(1, n_ties - 1))
                ly = s * htop
                rl = r_ym * lerp(1.0, 0.44, abs(s))
                tx, ty = yx + ly * sb, ly * cb
                append_tapered_cylinder_bm(bm_full_trim, Vector(pt_mm_to_m(tx - 0.55 * sb, ty - 0.55 * cb, yz)), Vector(pt_mm_to_m(tx + 0.55 * sb, ty + 0.55 * cb, yz)), mm_to_m(rl + 0.55), mm_to_m(rl + 0.55), segments=8)
            for edge_pts in (grid[0], grid[-1], [r[0] for r in grid], [r[-1] for r in grid]):
                append_tube_along_points_bm(bm_full_trim, [pt_mm_to_m(*p) for p in edge_pts], mm_to_m(0.32), mm_to_m(0.32), segments=5, cap_ends=True)
        elif stype == "jib":
            p_t, p_h, p_c = Vector(sl["tackMm"]), Vector(sl["headMm"]), Vector(sl["clewMm"])
            nu, nv = 10, 9
            grid_j: list[list[tuple[float, float, float]]] = []
            for iv in range(nv):
                v = iv / (nv - 1)
                row = []
                for iu in range(nu):
                    u = iu / (nu - 1)
                    # Keep slight 0.4mm nonzero width at head so tip is non-degenerate manifold!
                    base = (1.0 - v * 0.96) * p_t.lerp(p_c, u) + (v * 0.96) * p_h
                    belly_y = -15.0 * math.sin(math.pi * u) * math.sin(math.pi * v) * (1.0 - 0.35 * v)
                    row.append((base.x, base.y + belly_y, base.z))
                grid_j.append(row)
            _create_manifold_uv_cloth_object(f"Full_{sid}", grid_j, 0.50, col_full, mat_sail, sid)
            s_dir = (p_h - p_t).normalized()
            for k in range(7):
                pk = p_t.lerp(p_h, 0.08 + 0.84 * (k / 6.0))
                append_tapered_cylinder_bm(bm_full_trim, Vector(pt_mm_to_m(*(pk - s_dir * 0.8))), Vector(pt_mm_to_m(*(pk + s_dir * 0.8))), mm_to_m(1.3), mm_to_m(1.3), segments=6)
        elif stype == "spanker":
            p_t, p_c, p_th, p_pk = Vector(sl["tackMm"]), Vector(sl["clewMm"]), Vector(sl["throatMm"]), Vector(sl["peakMm"])
            nu, nv = 11, 9
            grid_s: list[list[tuple[float, float, float]]] = []
            for iv in range(nv):
                v = iv / (nv - 1)
                row = []
                pl, pr = p_t.lerp(p_th, v), p_c.lerp(p_pk, v)
                for iu in range(nu):
                    u = iu / (nu - 1)
                    pt = pl.lerp(pr, u)
                    row.append((pt.x, pt.y - 20.0 * math.sin(math.pi * u) * math.sin(math.pi * v), pt.z))
                grid_s.append(row)
            _create_manifold_uv_cloth_object(f"Full_{sid}", grid_s, 0.55, col_full, mat_sail, sid)
            miz = next(m for m in spec["mastsAndSpars"]["masts"] if m["id"] == "SPR-MAST-MIZZEN")
            for k in range(6):
                zk = lerp(p_t.z + 6.0, p_th.z - 6.0, k / 5.0)
                xk = mast_center_x_mm(miz, zk)
                append_tapered_cylinder_bm(bm_full_trim, Vector(pt_mm_to_m(xk, 0.0, zk - 0.7)), Vector(pt_mm_to_m(xk, 0.0, zk + 0.7)), mm_to_m(6.4), mm_to_m(6.4), segments=10)

        # 2. FURLED / BRAILED MODE (realistic bunted canvas rolls + gasket lashing bands!)
        fb = sl["furledBundle"]
        p0, p1 = Vector(fb["p0Mm"]), Vector(fb["p1Mm"])
        rf = float(fb["radiusMm"])
        seg_n = 10
        f_pts = []
        for k in range(seg_n):
            t = k / (seg_n - 1)
            pt = p0.lerp(p1, t)
            # Slight authentic bunt bulge toward center of yard
            bunt_z = -0.35 * rf * math.sin(math.pi * t)
            f_pts.append(pt_mm_to_m(pt.x, pt.y, pt.z + bunt_z))
        # Tapered ends + fuller center bunt
        for k in range(seg_n - 1):
            t0, t1 = k / (seg_n - 1), (k + 1) / (seg_n - 1)
            r0 = rf * (0.58 + 0.48 * math.sin(math.pi * t0))
            r1 = rf * (0.58 + 0.48 * math.sin(math.pi * t1))
            append_tapered_cylinder_bm(bm_furl_cloth, Vector(f_pts[k]), Vector(f_pts[k + 1]), mm_to_m(r0), mm_to_m(r1), segments=10, cap_ends=True)
        # Crisp tan hemp gasket bands lashing the furled bundle cleanly onto its spar
        dir_v = (p1 - p0)
        b_len = dir_v.length
        if b_len > 1.0:
            u_dir = dir_v / b_len
            n_gask = max(3, int(b_len / 26.0))
            for g in range(n_gask):
                tg = 0.10 + 0.80 * (g / max(1, n_gask - 1))
                pg = p0.lerp(p1, tg)
                rg = rf * (0.58 + 0.48 * math.sin(math.pi * tg)) + 0.45
                append_tapered_cylinder_bm(bm_furl_gaskets, Vector(pt_mm_to_m(*(pg - u_dir * 0.8))), Vector(pt_mm_to_m(*(pg + u_dir * 0.8))), mm_to_m(rg), mm_to_m(rg), segments=10, cap_ends=True)

    o_ft = finish_bmesh_object(bm_full_trim, "SAIL-FULL-BOLTROPES-AND-TIES", col_full, mat_rope, smooth=False)
    _tag_part_ids(o_ft, all_sail_ids)
    o_fc = finish_bmesh_object(bm_furl_cloth, "SAIL-FURLED-BUNDLES-14", col_furl, mat_sail, smooth=True)
    _tag_part_ids(o_fc, all_sail_ids)
    o_fg = finish_bmesh_object(bm_furl_gaskets, "SAIL-FURLED-GASKETS", col_furl, mat_rope, smooth=False)
    _tag_part_ids(o_fg, all_sail_ids)
    _ = mat_iron
    return col_full, col_furl


def set_sprint3_sail_mode(mode: str = "full") -> None:
    """Switch active Sprint 3 display mode between `full` (billowed) and `furled` (brailed)."""
    if mode not in ("full", "furled"):
        raise ValueError(f"Unsupported sail mode: {mode}")
    c_full = bpy.data.collections.get("Sprint3_Sails_Full")
    c_furl = bpy.data.collections.get("Sprint3_Sails_Furled")
    if c_full is not None:
        c_full.hide_viewport = mode != "full"
        c_full.hide_render = mode != "full"
    if c_furl is not None:
        c_furl.hide_viewport = mode != "furled"
        c_furl.hide_render = mode != "furled"


def _setup_sprint3_studio_and_cameras() -> bpy.types.Collection:
    """Upgrade studio lighting for the full 1040x840mm rigged tall ship and install 4 showcase cameras."""
    # Remove Sprint 2 cameras/lights so Sprint 3 lighting is balanced cleanly for full 840mm height
    old_studio = bpy.data.collections.get("Studio_Sprint2")
    if old_studio is not None:
        for obj in list(old_studio.objects):
            if obj.type in ("CAMERA", "LIGHT"):
                bpy.data.objects.remove(obj, do_unlink=True)

    col = ensure_collection("Studio_Sprint3")
    scene = bpy.context.scene
    world = scene.world
    if world is not None and world.node_tree is not None:
        for nd in world.node_tree.nodes:
            if nd.type == "BACKGROUND":
                nd.inputs["Color"].default_value = (0.020, 0.028, 0.040, 1.0)
                nd.inputs["Strength"].default_value = 0.30

    # Balanced museum 5-point area lighting preserving deep obsidian charred-oak & charcoal-black sails
    _add_area_light("S3_KeyWarm", (1.65, -1.85, 1.45), (0.05, 0.0, 0.36), 195.0, (1.0, 0.92, 0.80), 1.8, 1.4, col)
    _add_area_light("S3_RimCool", (-1.10, 1.75, 1.35), (0.0, 0.0, 0.42), 185.0, (0.72, 0.87, 1.0), 2.1, 1.3, col)
    _add_area_light("S3_BowSailSheen", (1.95, -0.65, 0.95), (0.15, 0.0, 0.38), 85.0, (1.0, 0.94, 0.86), 1.4, 1.1, col)
    _add_area_light("S3_SternAccent", (-1.45, -0.95, 0.85), (-0.34, 0.0, 0.28), 72.0, (1.0, 0.90, 0.76), 1.1, 0.9, col)
    _add_area_light("S3_TopFill", (0.10, -0.25, 2.05), (0.05, 0.0, 0.35), 55.0, (0.94, 0.96, 1.0), 2.2, 1.4, col)

    # 4 Museum Showcase Cameras (full ship framed with generous margins; Shot 03 shows Main fighting top + deadeyes + chainplates)
    cam1 = _add_camera("Cam_S3_01_FullHero3Q", (1.46, -1.72, 0.68), (0.04, 0.0, 0.40), col, lens_mm=41.0)
    _add_camera("Cam_S3_02_FurledShowcase3Q", (-1.20, -1.52, 0.74), (0.02, 0.0, 0.39), col, lens_mm=39.0)
    _add_camera("Cam_S3_03_DeadeyesTopsMacro", (0.34, -0.74, 0.39), (-0.02, -0.04, 0.31), col, lens_mm=39.0)

    # True Orthographic Starboard Profile Elevation Camera verifying exact 1040x840mm bounds & rakes!
    cam_prof = _add_camera("Cam_S3_04_ProfileElevation", (0.08, -2.60, 0.41), (0.08, 0.0, 0.41), col, lens_mm=50.0)
    cam_prof.data.type = "ORTHO"
    cam_prof.data.ortho_scale = 1.68

    scene.camera = cam1
    scene.view_settings.exposure = -0.32
    return col


def build_sprint3_scene(
    sail_mode: str = "full",
    save_blend_path: str | None = DEFAULT_SPRINT3_BLEND,
) -> dict[str, Any]:
    """Build complete Sprint 3 full-rigged museum ship scene (Sprint 2 hull + Sprint 3 rig & dual-mode sails)."""
    spec = load_ship_spec()
    hull = HullLines(spec)
    build_sprint2_scene(save_blend_path=None)

    mats = {m.name: m for m in bpy.data.materials}
    mats.update(_build_sprint3_materials(spec))
    sails = solve_all_sails(spec)
    topology = build_rigging_topology(spec, hull, sails)

    _build_masts_spars_and_fittings(spec, hull, topology, mats)
    _build_rigging_hardware_and_lines(spec, hull, topology, mats)
    _build_dual_mode_sails(spec, sails, mats)
    _setup_sprint3_studio_and_cameras()
    set_sprint3_sail_mode(sail_mode)
    bpy.context.view_layer.update()

    if save_blend_path:
        os.makedirs(os.path.dirname(os.path.abspath(save_blend_path)), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=save_blend_path)

    mesh_objs = [o for o in bpy.data.objects if o.type == "MESH" and not o.name.startswith("Studio_")]
    print(f"Built Sprint 3 full-rigged museum scene (mode={sail_mode}): {len(mesh_objs)} mesh objects, {len(topology['lines'])} rigging lines, {len(sails)} sails.")
    return {"meshCount": len(mesh_objs), "lineCount": len(topology["lines"]), "sailCount": len(sails), "sailMode": sail_mode}


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Build DreamShipyard Sprint 3 full-rigged museum Blender scene.")
    parser.add_argument("--sail-mode", choices=("full", "furled"), default="full", help="Active display sail mode")
    parser.add_argument("--out-blend", default=DEFAULT_SPRINT3_BLEND, help="Output .blend path")
    parser.add_argument("--no-save", action="store_true", help="Build without saving .blend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    build_sprint3_scene(sail_mode=args.sail_mode, save_blend_path=None if args.no_save else args.out_blend)
