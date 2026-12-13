"""
Procedural museum-grade Cycles PBR materials for DreamShipyard (Obsidian Pearl).

Uses explicit RGBA socket indices on Blender 5.3 `ShaderNodeMix` nodes so dark
charred oak, weathered black linen sails, warm teak planking, and burnished antique
brass render with rich wood grain, specular rim separation, and authentic patina.
"""
from __future__ import annotations

from typing import Any

import bpy


def _new_material(name: str) -> tuple[bpy.types.Material, bpy.types.NodeTree, bpy.types.ShaderNodeBsdfPrincipled]:
    """Create or reset a node-based Principled BSDF material."""
    if name in bpy.data.materials:
        mat = bpy.data.materials[name]
    else:
        mat = bpy.data.materials.new(name=name)
    if not mat.use_nodes:
        mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (240, 0)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (540, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return (mat, nt, bsdf)


def _set_input(node: bpy.types.Node, name: str, value: Any) -> None:
    """Safely assign a socket default value if present in Blender 5.3."""
    if name in node.inputs:
        node.inputs[name].default_value = value


def _add_mix_rgba(
    nt: bpy.types.NodeTree,
    location: tuple[float, float],
    blend_type: str = "MIX",
    fac_default: float = 0.5,
    col_a: tuple[float, float, float, float] | None = None,
    col_b: tuple[float, float, float, float] | None = None,
) -> tuple[bpy.types.Node, bpy.types.NodeSocket, bpy.types.NodeSocket, bpy.types.NodeSocket, bpy.types.NodeSocket]:
    """Create a Blender 5.3 RGBA ShaderNodeMix and return (node, fac_in, a_in, b_in, res_out)."""
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = blend_type
    mix.clamp_factor = True
    mix.location = location
    fac_in = mix.inputs[0]
    a_in = mix.inputs[6]
    b_in = mix.inputs[7]
    res_out = mix.outputs[2]
    fac_in.default_value = fac_default
    if col_a is not None:
        a_in.default_value = col_a
    if col_b is not None:
        b_in.default_value = col_b
    return (mix, fac_in, a_in, b_in, res_out)


def _build_charred_oak(
    name: str,
    base_rgba: tuple[float, float, float, float],
    worn_rgba: tuple[float, float, float, float],
    roughness_mid: float,
    plank_scale: float = 42.0,
) -> bpy.types.Material:
    """Create rich weathered charred oak with directional grain, plank seams, and edge highlight."""
    mat, nt, bsdf = _new_material(name)

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-980, 0)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.location = (-780, 0)
    mapping.inputs["Scale"].default_value = (1.6, 15.0, 15.0)
    nt.links.new(tex_coord.outputs["Object"], mapping.inputs["Vector"])

    # Wood grain noise
    grain = nt.nodes.new("ShaderNodeTexNoise")
    grain.location = (-520, 120)
    grain.inputs["Scale"].default_value = 18.0
    grain.inputs["Detail"].default_value = 9.0
    grain.inputs["Roughness"].default_value = 0.65
    grain.inputs["Distortion"].default_value = 1.2
    nt.links.new(mapping.outputs["Vector"], grain.inputs["Vector"])

    # Plank strake bands along Z
    strakes = nt.nodes.new("ShaderNodeTexWave")
    strakes.location = (-520, -140)
    strakes.wave_type = "BANDS"
    strakes.bands_direction = "Z"
    strakes.wave_profile = "SAW"
    strakes.inputs["Scale"].default_value = plank_scale
    strakes.inputs["Distortion"].default_value = 1.4
    strakes.inputs["Detail"].default_value = 3.0
    nt.links.new(tex_coord.outputs["Object"], strakes.inputs["Vector"])

    # Ambient occlusion for carved crevice darkening
    ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
    ao.location = (-520, 340)
    ao.samples = 8
    ao.inputs["Distance"].default_value = 0.025

    _, fac1, _, _, res1 = _add_mix_rgba(nt, (-240, 160), "MIX", 0.5, base_rgba, worn_rgba)
    nt.links.new(grain.outputs["Fac"], fac1)

    _, _, a2, b2, res2 = _add_mix_rgba(nt, (-10, 180), "MULTIPLY", 0.55)
    nt.links.new(res1, a2)
    nt.links.new(ao.outputs["Color"], b2)
    nt.links.new(res2, bsdf.inputs["Base Color"])

    # Roughness variation so rim light catches wood grain & strake bevels
    rough_map = nt.nodes.new("ShaderNodeMapRange")
    rough_map.location = (-160, -40)
    rough_map.inputs["To Min"].default_value = max(0.24, roughness_mid - 0.16)
    rough_map.inputs["To Max"].default_value = min(0.82, roughness_mid + 0.16)
    nt.links.new(grain.outputs["Fac"], rough_map.inputs["Value"])
    nt.links.new(rough_map.outputs["Result"], bsdf.inputs["Roughness"])

    # Combine plank seams + wood grain into subtle bump
    bump_mix = nt.nodes.new("ShaderNodeMath")
    bump_mix.operation = "MULTIPLY_ADD"
    bump_mix.location = (-200, -240)
    bump_mix.inputs[1].default_value = 0.35
    nt.links.new(strakes.outputs["Fac"], bump_mix.inputs[0])
    nt.links.new(grain.outputs["Fac"], bump_mix.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (20, -200)
    bump.inputs["Strength"].default_value = 0.24
    bump.inputs["Distance"].default_value = 0.0022
    nt.links.new(bump_mix.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_input(bsdf, "Coat Weight", 0.16)
    _set_input(bsdf, "Coat Roughness", 0.34)
    return mat


def _build_deck_plank(palette: dict[str, Any]) -> bpy.types.Material:
    """Create warm oiled teak/walnut deck planking with dark tarred caulking seams."""
    mat, nt, bsdf = _new_material("Mat_DeckPlank")
    cfg = palette["Mat_DeckPlank"]

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-860, 0)

    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.location = (-520, 120)
    brick.offset = 0.5
    c1 = tuple(cfg["baseColor"])
    brick.inputs["Color1"].default_value = c1
    brick.inputs["Color2"].default_value = (c1[0] * 0.72, c1[1] * 0.68, c1[2] * 0.64, 1.0)
    brick.inputs["Mortar"].default_value = tuple(cfg["caulkColor"])
    brick.inputs["Scale"].default_value = 14.0
    brick.inputs["Mortar Size"].default_value = 0.025
    brick.inputs["Mortar Smooth"].default_value = 0.15
    brick.inputs["Brick Width"].default_value = 1.4
    brick.inputs["Row Height"].default_value = 0.065
    nt.links.new(tex_coord.outputs["Object"], brick.inputs["Vector"])
    nt.links.new(brick.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (-60, -140)
    bump.inputs["Strength"].default_value = 0.18
    bump.inputs["Distance"].default_value = 0.0015
    nt.links.new(brick.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_input(bsdf, "Roughness", float(cfg["roughness"]))
    _set_input(bsdf, "Coat Weight", 0.18)
    _set_input(bsdf, "Coat Roughness", 0.34)
    return mat


def _build_metal(name: str, cfg: dict[str, Any], patina_spread: float = 0.10) -> bpy.types.Material:
    """Create metallic antique brass or bronze/gunmetal with subtle patina variation."""
    mat, nt, bsdf = _new_material(name)
    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-720, 0)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.location = (-480, 0)
    noise.inputs["Scale"].default_value = 35.0
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])

    base = tuple(cfg["baseColor"])
    dark = (base[0] * 0.60, base[1] * 0.56, base[2] * 0.50, 1.0)
    _, fac, _, _, res = _add_mix_rgba(nt, (-160, 120), "MIX", 0.5, dark, base)
    nt.links.new(noise.outputs["Fac"], fac)
    nt.links.new(res, bsdf.inputs["Base Color"])

    rmap = nt.nodes.new("ShaderNodeMapRange")
    rmap.location = (-160, -80)
    r_mid = float(cfg["roughness"])
    rmap.inputs["To Min"].default_value = max(0.16, r_mid - patina_spread)
    rmap.inputs["To Max"].default_value = min(0.62, r_mid + patina_spread)
    nt.links.new(noise.outputs["Fac"], rmap.inputs["Value"])
    nt.links.new(rmap.outputs["Result"], bsdf.inputs["Roughness"])

    _set_input(bsdf, "Metallic", float(cfg["metallic"]))
    return mat


def _build_black_sail(palette: dict[str, Any]) -> bpy.types.Material:
    """Create weathered charcoal-black woven linen sails with soft rim sheen & vertical seams."""
    mat, nt, bsdf = _new_material("Mat_BlackSail")
    cfg = palette["Mat_BlackSail"]

    tex_coord = nt.nodes.new("ShaderNodeTexCoord")
    tex_coord.location = (-900, 0)

    weather = nt.nodes.new("ShaderNodeTexNoise")
    weather.location = (-560, 160)
    weather.inputs["Scale"].default_value = 8.5
    weather.inputs["Detail"].default_value = 7.0
    weather.inputs["Roughness"].default_value = 0.62
    nt.links.new(tex_coord.outputs["Object"], weather.inputs["Vector"])

    seams = nt.nodes.new("ShaderNodeTexWave")
    seams.location = (-560, -80)
    seams.wave_type = "BANDS"
    seams.bands_direction = "Y"
    seams.inputs["Scale"].default_value = 24.0
    seams.inputs["Distortion"].default_value = 0.4
    nt.links.new(tex_coord.outputs["Object"], seams.inputs["Vector"])

    weave = nt.nodes.new("ShaderNodeTexNoise")
    weave.location = (-560, -280)
    weave.inputs["Scale"].default_value = 260.0
    weave.inputs["Detail"].default_value = 4.0
    nt.links.new(tex_coord.outputs["Object"], weave.inputs["Vector"])

    base = tuple(cfg["baseColor"])
    faded = (base[0] * 1.45, base[1] * 1.42, base[2] * 1.40, 1.0)
    _, fac, _, _, res = _add_mix_rgba(nt, (-200, 140), "MIX", 0.5, base, faded)
    nt.links.new(weather.outputs["Fac"], fac)
    nt.links.new(res, bsdf.inputs["Base Color"])

    bump_sum = nt.nodes.new("ShaderNodeMath")
    bump_sum.operation = "MULTIPLY_ADD"
    bump_sum.location = (-220, -180)
    bump_sum.inputs[1].default_value = 0.45
    nt.links.new(seams.outputs["Fac"], bump_sum.inputs[0])
    nt.links.new(weave.outputs["Fac"], bump_sum.inputs[2])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (0, -160)
    bump.inputs["Strength"].default_value = 0.28
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(bump_sum.outputs["Value"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    _set_input(bsdf, "Roughness", float(cfg["roughness"]))
    _set_input(bsdf, "Sheen Weight", 0.10)
    _set_input(bsdf, "Sheen Roughness", 0.58)
    _set_input(bsdf, "Sheen Tint", tuple(cfg["sheenColor"]))
    return mat


def _build_emissive_glass(name: str, color: tuple[float, float, float, float], strength: float) -> bpy.types.Material:
    """Create warm glowing lantern or stern gallery window glass."""
    mat, _, bsdf = _new_material(name)
    _set_input(bsdf, "Base Color", color)
    _set_input(bsdf, "Roughness", 0.14)
    _set_input(bsdf, "Emission Color", color)
    _set_input(bsdf, "Emission Strength", strength)
    return mat


def _build_simple_pbr(
    name: str,
    color: tuple[float, float, float, float],
    roughness: float,
    coat: float = 0.0,
    coat_roughness: float = 0.18,
) -> bpy.types.Material:
    """Create a clean solid PBR material."""
    mat, _, bsdf = _new_material(name)
    _set_input(bsdf, "Base Color", color)
    _set_input(bsdf, "Roughness", roughness)
    if coat > 0.0:
        _set_input(bsdf, "Coat Weight", coat)
        _set_input(bsdf, "Coat Roughness", coat_roughness)
    return mat


def build_materials(spec: dict[str, Any]) -> dict[str, bpy.types.Material]:
    """Build and return the complete dictionary of museum-grade materials from SSOT."""
    pal = spec["materialsPalette"]
    mats: dict[str, bpy.types.Material] = {}

    oak = pal["Mat_CharredOak"]
    mats["Mat_CharredOak"] = _build_charred_oak(
        "Mat_CharredOak",
        tuple(oak["baseColor"]),
        tuple(oak["wornEdgeColor"]),
        float(oak["roughness"]),
        plank_scale=44.0,
    )

    trim = pal["Mat_CharredOakTrim"]
    mats["Mat_CharredOakTrim"] = _build_charred_oak(
        "Mat_CharredOakTrim",
        tuple(trim["baseColor"]),
        tuple(trim["wornEdgeColor"]),
        float(trim["roughness"]),
        plank_scale=24.0,
    )

    # Dark charred-walnut spars (subtle warm contrast against charcoal sails)
    mats["Mat_SparWood"] = _build_charred_oak(
        "Mat_SparWood",
        (0.028, 0.020, 0.014, 1.0),
        (0.064, 0.046, 0.032, 1.0),
        0.46,
        plank_scale=12.0,
    )

    mats["Mat_DeckPlank"] = _build_deck_plank(pal)
    mats["Mat_AntiqueBrass"] = _build_metal("Mat_AntiqueBrass", pal["Mat_AntiqueBrass"], patina_spread=0.10)
    mats["Mat_CannonMetal"] = _build_metal("Mat_CannonMetal", pal["Mat_CannonMetal"], patina_spread=0.09)
    mats["Mat_BlackSail"] = _build_black_sail(pal)

    rig = pal["Mat_Rigging"]
    mats["Mat_Rigging"] = _build_simple_pbr("Mat_Rigging", tuple(rig["baseColor"]), float(rig["roughness"]))

    lan = pal["Mat_LanternGlow"]
    mats["Mat_LanternGlow"] = _build_emissive_glass(
        "Mat_LanternGlow",
        tuple(lan["baseColor"]),
        float(lan["emissionStrength"]),
    )
    mats["Mat_GalleryGlow"] = _build_emissive_glass(
        "Mat_GalleryGlow",
        (1.0, 0.64, 0.24, 1.0),
        3.6,
    )

    cradle = pal["Mat_Cradle"]
    mats["Mat_Cradle"] = _build_simple_pbr(
        "Mat_Cradle",
        tuple(cradle["baseColor"]),
        float(cradle["roughness"]),
        coat=0.14,
        coat_roughness=0.28,
    )
    mats["Mat_DarkRecess"] = _build_simple_pbr("Mat_DarkRecess", (0.006, 0.005, 0.005, 1.0), 0.92)
    mats["Mat_StudioBackdrop"] = _build_simple_pbr("Mat_StudioBackdrop", (0.095, 0.110, 0.130, 1.0), 0.88)
    return mats
