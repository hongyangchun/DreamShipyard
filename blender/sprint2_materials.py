"""
Sprint 2 Museum-Grade Cycles PBR Shaders (UV Along-Strake Wood Grain, Teak Decks,
Carriage Pearwood/Oak, Hemp Breeching Rope, Antique Brass, Glowing Leaded Glass).

Uses explicit UV coordinates on hull strakes, wales, and deck planks so wood grain
and 4-butt plank seams flow strictly along every plank (NEVER sideways cross-grain).
"""
from __future__ import annotations

from typing import Any

import bpy

from build_skeleton import _build_sprint1_materials
from materials import _add_mix_rgba, _new_material, _set_input, build_materials


def _build_uv_strake_charred_oak(
    name: str,
    base_rgba: tuple[float, float, float, float],
    worn_rgba: tuple[float, float, float, float],
    roughness_mid: float,
    plank_rows_scale: float = 1.0,
) -> bpy.types.Material:
    """UV-driven along-strake charred-oak shader: grain stretches along U (fore-aft), strake seams along V."""
    mat, nt, bsdf = _new_material(name)

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1040, 0)

    # Stretch wood fibers strongly along U (longitudinal plank run), fine across V
    mp_grain = nt.nodes.new("ShaderNodeMapping")
    mp_grain.location = (-820, 180)
    mp_grain.inputs["Scale"].default_value = (14.0, 110.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp_grain.inputs["Vector"])

    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.location = (-580, 180)
    grain.inputs["Scale"].default_value = 3.2
    grain.inputs["Detail"].default_value = 9.0
    grain.inputs["Roughness"].default_value = 0.62
    grain.inputs["Distortion"].default_value = 0.85
    nt.links.new(mp_grain.outputs["Vector"], grain.inputs["Vector"])

    # Staggered 4-butt plank seams + subtle per-plank tone shift strictly aligned to UV (U=length, V=strakes)
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-580, -140)
    brick.offset = 0.5
    brick.offset_frequency = 2
    brick.inputs["Color1"].default_value = base_rgba
    brick.inputs["Color2"].default_value = worn_rgba
    brick.inputs["Mortar"].default_value = (0.004, 0.0035, 0.003, 1.0)
    brick.inputs["Scale"].default_value = plank_rows_scale
    brick.inputs["Mortar Size"].default_value = 0.016
    brick.inputs["Mortar Smooth"].default_value = 0.25
    brick.inputs["Brick Width"].default_value = 0.24
    brick.inputs["Row Height"].default_value = 0.018
    nt.links.new(tc.outputs["UV"], brick.inputs["Vector"])

    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (-560, 380)
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.022

    # Blend grain into plank tone
    _, fac1, a1, b1, res1 = _add_mix_rgba(nt, (-280, 120), "MIX", 0.42)
    nt.links.new(grain.outputs["Fac"], fac1)
    nt.links.new(brick.outputs["Color"], a1)
    b1.default_value = worn_rgba

    _, _, a2, b2, res2 = _add_mix_rgba(nt, (-20, 160), "MULTIPLY", 0.55)
    nt.links.new(res1, a2)
    nt.links.new(ao.outputs["Color"], b2)
    nt.links.new(res2, bsdf.inputs["Base Color"])

    rmap = nt.nodes.new("ShaderNodeMapRange")
    rmap.location = (-160, -40)
    rmap.inputs["To Min"].default_value = max(0.22, roughness_mid - 0.14)
    rmap.inputs["To Max"].default_value = min(0.76, roughness_mid + 0.14)
    nt.links.new(grain.outputs["Fac"], rmap.inputs["Value"])
    nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

    # Combine plank caulk groove + fine longitudinal wood fiber bump
    b_mix = nt.nodes.new("ShaderNodeMath")
    b_mix.operation = "MULTIPLY_ADD"
    b_mix.location = (-220, -240)
    b_mix.inputs[1].default_value = -0.65
    nt.links.new(brick.outputs["Fac"], b_mix.inputs[0])
    nt.links.new(grain.outputs["Fac"], b_mix.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (20, -200)
    bump.inputs["Strength"].default_value = 0.22
    bump.inputs["Distance"].default_value = 0.0014
    nt.links.new(b_mix.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_input(bsdf, "Coat Weight", 0.08)
    _set_input(bsdf, "Coat Roughness", 0.36)
    return mat


def _build_uv_teak_deck(palette: dict[str, Any]) -> bpy.types.Material:
    """UV-driven staggered-butt weathered teak deck planking (3.5mm strip + 0.25mm black caulk)."""
    mat, nt, bsdf = _new_material("Mat_S2_TeakDeck")
    cfg = palette["Mat_DeckPlank"]
    c1 = (0.105, 0.064, 0.034, 1.0)
    c2 = (0.142, 0.088, 0.048, 1.0)
    caulk = tuple(cfg["caulkColor"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-1040, 0)

    # Brick texture in meter UV space: Row Height = 0.00375m (3.5+0.25mm), Brick Width = 0.176m (4-station bays)
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-600, 120)
    brick.offset = 0.5
    brick.offset_frequency = 2
    brick.inputs["Color1"].default_value = c1
    brick.inputs["Color2"].default_value = c2
    brick.inputs["Mortar"].default_value = caulk
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = 0.00032
    brick.inputs["Mortar Smooth"].default_value = 0.12
    brick.inputs["Brick Width"].default_value = 0.176
    brick.inputs["Row Height"].default_value = 0.00375
    nt.links.new(tc.outputs["UV"], brick.inputs["Vector"])

    # Fine longitudinal teak grain stretched strictly along U (fore-aft)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.location = (-820, -160)
    mp.inputs["Scale"].default_value = (12.0, 260.0, 1.0)
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.location = (-580, -160)
    grain.inputs["Scale"].default_value = 3.5
    grain.inputs["Detail"].default_value = 8.0
    grain.inputs["Distortion"].default_value = 0.6
    nt.links.new(mp.outputs["Vector"], grain.inputs["Vector"])

    _, _, a1, b1, res1 = _add_mix_rgba(nt, (-260, 120), "MULTIPLY", 0.28)
    nt.links.new(brick.outputs["Color"], a1)
    nt.links.new(grain.outputs["Color"], b1)
    nt.links.new(res1, bsdf.inputs["Base Color"])

    b_sub = nt.nodes.new("ShaderNodeMath")
    b_sub.operation = "MULTIPLY_ADD"
    b_sub.location = (-240, -180)
    b_sub.inputs[1].default_value = -0.85
    nt.links.new(brick.outputs["Fac"], b_sub.inputs[0])
    nt.links.new(grain.outputs["Fac"], b_sub.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (0, -160)
    bump.inputs["Strength"].default_value = 0.20
    bump.inputs["Distance"].default_value = 0.0010
    nt.links.new(b_sub.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_input(bsdf, "Roughness", 0.42)
    _set_input(bsdf, "Coat Weight", 0.16)
    _set_input(bsdf, "Coat Roughness", 0.34)
    return mat


def _build_warm_wood_mat(
    name: str,
    col_a: tuple[float, float, float, float],
    col_b: tuple[float, float, float, float],
    roughness: float = 0.42,
    coat: float = 0.14,
) -> bpy.types.Material:
    """Build warm pearwood / oiled carriage-oak wood shader for carriages, beams, hatches & ladders."""
    mat, nt, bsdf = _new_material(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (4.0, 22.0, 22.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 28.0
    noise.inputs["Detail"].default_value = 8.0
    noise.inputs["Distortion"].default_value = 1.1
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    _, fac, _, _, res = _add_mix_rgba(nt, (-140, 100), "MIX", 0.5, col_a, col_b)
    nt.links.new(noise.outputs["Fac"], fac)
    nt.links.new(res, bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.10
    bump.inputs["Distance"].default_value = 0.0008
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_input(bsdf, "Roughness", roughness)
    _set_input(bsdf, "Coat Weight", coat)
    _set_input(bsdf, "Coat Roughness", 0.32)
    return mat


def build_sprint2_materials(spec: dict[str, Any]) -> dict[str, bpy.types.Material]:
    """Build complete Sprint 2 material library (reusing Sprint 0 brass/metal + Sprint 1 birch shaders)."""
    mats = build_materials(spec)
    mats.update(_build_sprint1_materials())
    pal = spec["materialsPalette"]
    oak = pal["Mat_CharredOak"]
    trim = pal["Mat_CharredOakTrim"]

    # Deep museum obsidian charred-oak hull with crisp specular wood grain & strake seams
    mats["Mat_S2_CharredOakHull"] = _build_uv_strake_charred_oak(
        "Mat_S2_CharredOakHull",
        (0.0085, 0.0075, 0.0070, 1.0),
        (0.026, 0.021, 0.017, 1.0),
        0.48,
        plank_rows_scale=1.0,
    )
    mats["Mat_S2_WalnutWale"] = _build_uv_strake_charred_oak(
        "Mat_S2_WalnutWale",
        (0.006, 0.0055, 0.005, 1.0),
        (0.020, 0.016, 0.012, 1.0),
        0.34,
        plank_rows_scale=0.5,
    )
    mats["Mat_S2_TeakDeck"] = _build_uv_teak_deck(pal)
    mats["Mat_S2_CarriageOak"] = _build_warm_wood_mat(
        "Mat_S2_CarriageOak", (0.105, 0.042, 0.016, 1.0), (0.185, 0.082, 0.034, 1.0), roughness=0.40, coat=0.14
    )
    mats["Mat_S2_BeamOak"] = _build_warm_wood_mat(
        "Mat_S2_BeamOak", (0.095, 0.052, 0.022, 1.0), (0.165, 0.092, 0.042, 1.0), roughness=0.46, coat=0.08
    )
    mats["Mat_S2_InnerBulwark"] = _build_warm_wood_mat(
        "Mat_S2_InnerBulwark", (0.034, 0.006, 0.004, 1.0), (0.068, 0.012, 0.008, 1.0), roughness=0.48, coat=0.06
    )
    mats["Mat_S2_HempRope"] = _build_warm_wood_mat(
        "Mat_S2_HempRope", (0.22, 0.16, 0.085, 1.0), (0.34, 0.26, 0.15, 1.0), roughness=0.86, coat=0.0
    )
    mats["Mat_S2_LedConduit"] = _build_warm_wood_mat(
        "Mat_S2_LedConduit", (0.65, 0.22, 0.04, 1.0), (0.82, 0.32, 0.08, 1.0), roughness=0.36, coat=0.18
    )
    # Deepen cradle & studio floor for dramatic obsidian-and-brass museum contrast
    _set_input(mats["Mat_Cradle"].node_tree.nodes["Principled BSDF"], "Base Color", (0.042, 0.022, 0.011, 1.0))
    _set_input(mats["Mat_StudioBackdrop"].node_tree.nodes["Principled BSDF"], "Base Color", (0.032, 0.038, 0.048, 1.0))
    _ = oak, trim
    return mats
