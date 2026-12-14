"""
Headless Blender 5.3 3D LED Micro-Hardware & Cycles Paint-Scheme Builder for DreamShipyard Sprint 6.

Builds strictly watertight manifold micro-lantern & emitter geometry driven by
`shared/ship_spec.json` (`sprint6PaintingAndLighting.ledLightingSystem.hardwareMountsMm`):
  - `LED-BINNACLE-HOOD` + `LED-BINNACLE-GLOW` (Zone 3: hooded compass binnacle lamp atop FIT-BINNACLE)
  - `LED-CUTAWAY-LANTERN-01-FRAME` + `LED-CUTAWAY-LANTERN-01` (Zone 4: fore beam lantern under BEAM-02)
  - `LED-CUTAWAY-LANTERN-02-FRAME` + `LED-CUTAWAY-LANTERN-02` (Zone 4: aft beam lantern under BEAM-06)

Also provides `apply_cycles_paint_scheme()` to re-theme the full Cycles material library
to any of the 3 SSOT schemes (`obsidian_weathered`, `admiralty_natural`, `storm_battleworn`)
and configure warm Cycles 4-zone LED point lights for night/dusk renders.
"""
from __future__ import annotations

import math
import os
import sys
from typing import Any

import bmesh
import bpy
from mathutils import Matrix, Vector

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from hull_lines import HullLines
from materials import _build_emissive_glass, _set_input
from mesh_utils import (
    append_box_bm,
    append_tapered_cylinder_bm,
    ensure_collection,
    finish_bmesh_object,
)
from ship_spec import deck_z_at_mm, load_ship_spec, mm_to_m, pt_mm_to_m
from sprint6_paint_and_led import hex_to_linear_rgba


def _tag_s6_obj(
    obj: bpy.types.Object,
    part_id: str,
    material_slot: str | None = None,
    led_zone: str | None = None,
) -> None:
    obj["part_id"] = part_id
    obj["part_ids"] = [part_id]
    obj["is_sprint6_led"] = True
    if material_slot:
        obj["material_slot"] = material_slot
    if led_zone:
        obj["led_zone"] = led_zone


def _ensure_led_materials(spec: dict[str, Any]) -> dict[str, bpy.types.Material]:
    """Ensure warm emissive materials for Zone 3 (binnacle) and Zone 4 (cutaway gun-deck lanterns)."""
    zones = {z["zoneId"]: z for z in spec["sprint6PaintingAndLighting"]["ledLightingSystem"]["zones"]}
    mats: dict[str, bpy.types.Material] = {}
    for zid, mname, strength in (
        ("LED-ZONE-03", "Mat_S6_LedZone03", 5.5),
        ("LED-ZONE-04", "Mat_S6_LedZone04", 6.2),
    ):
        rgba = hex_to_linear_rgba(str(zones[zid]["colorHex"]), 1.0)
        mats[mname] = _build_emissive_glass(mname, rgba, strength)
    mats["Mat_AntiqueBrass"] = bpy.data.materials["Mat_AntiqueBrass"]
    return mats


def _build_binnacle_lamp(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> list[bpy.types.Object]:
    """Build watertight hooded brass compass binnacle lamp + 0402 amber emitter cleanly atop FIT-BINNACLE."""
    cfg = spec["sprint6PaintingAndLighting"]["ledLightingSystem"]["hardwareMountsMm"]["binnacleLamp"]
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_q = decks["DK-04_quarterdeck"]

    bx = float(cfg["xMm"])
    by = float(cfg["yMm"])
    bz_deck = deck_z_at_mm(dk_q, bx, by, hull.params_at_x(bx).half_beam_mm)
    # FIT-BINNACLE top sits at bz_deck + 0.22 + 19.0
    z_base = bz_deck + 0.22 + 19.0 + float(cfg["zBaseOffsetAboveBinnacleTopMm"])
    hw = float(cfg["hoodWidthMm"])
    hd = float(cfg["hoodDepthMm"])
    hh = float(cfg["hoodHeightMm"])
    r_em = float(cfg["emitterRadiusMm"])

    # Brass hood housing: base plinth + left/right cheek walls + aft wall + pitched brass roof + vent chimney
    bm_hood = bmesh.new()
    wall_t = 0.75
    append_box_bm(bm_hood, pt_mm_to_m(bx, by, z_base + 0.40), (mm_to_m(hd), mm_to_m(hw), mm_to_m(0.80)))
    append_box_bm(bm_hood, pt_mm_to_m(bx - 0.5 * hd + 0.5 * wall_t, by, z_base + 0.5 * hh), (mm_to_m(wall_t), mm_to_m(hw), mm_to_m(hh - 0.6)))
    for sy in (-1.0, 1.0):
        append_box_bm(
            bm_hood,
            pt_mm_to_m(bx, by + sy * (0.5 * hw - 0.5 * wall_t), z_base + 0.5 * hh),
            (mm_to_m(hd), mm_to_m(wall_t), mm_to_m(hh - 0.6)),
        )
    append_box_bm(bm_hood, pt_mm_to_m(bx, by, z_base + hh - 0.35), (mm_to_m(hd + 0.6), mm_to_m(hw + 0.6), mm_to_m(0.85)))
    append_tapered_cylinder_bm(
        bm_hood,
        Vector(pt_mm_to_m(bx, by, z_base + hh)),
        Vector(pt_mm_to_m(bx, by, z_base + hh + 1.5)),
        mm_to_m(1.15),
        mm_to_m(0.85),
        segments=8,
    )
    obj_hood = finish_bmesh_object(bm_hood, "LED-BINNACLE-HOOD", col, mats["Mat_AntiqueBrass"], smooth=False)
    _tag_s6_obj(obj_hood, "LED-BINNACLE-GLOW", material_slot="brass_pe")

    # Warm 0402 amber glass emitter bulb tucked inside hood opening facing helm (+X), clear of hood walls
    bm_glow = bmesh.new()
    em_x = bx + 0.55
    em_z = z_base + 0.52 * hh
    bmesh.ops.create_icosphere(
        bm_glow,
        subdivisions=2,
        radius=mm_to_m(min(r_em, 1.45)),
        matrix=Matrix.Translation(Vector(pt_mm_to_m(em_x, by, em_z))),
    )
    obj_glow = finish_bmesh_object(bm_glow, "LED-BINNACLE-GLOW", col, mats["Mat_S6_LedZone03"], smooth=True)
    _tag_s6_obj(obj_glow, "LED-BINNACLE-GLOW", led_zone="LED-ZONE-03")
    return [obj_hood, obj_glow]


def _build_cutaway_beam_lantern(
    cfg: dict[str, Any],
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> list[bpy.types.Object]:
    """Build one watertight hanging brass beam lantern + 0805 warm-amber emitter under a fixed oak deck beam."""
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_w = decks["DK-02_weather_deck"]
    cut = spec["sprint2HullAndFittings"]["camberedDecksAndCutawayMm"]["removableCutaway"]
    beam_d = float(cut["beamDepthMm"])

    pid = str(cfg["partId"])
    lx = float(cfg["xMm"])
    ly = float(cfg["yMm"])
    gap = float(cfg["gapBelowBeamMm"])
    h = float(cfg["heightMm"])
    r = float(cfg["radiusMm"])

    hb = hull.params_at_x(lx).half_beam_mm
    z_beam_bot = deck_z_at_mm(dk_w, lx, ly, hb) - 3.6 - beam_d
    z_top = z_beam_bot - gap
    z_cap_bot = z_top - 2.2
    z_cup_top = z_top - h + 1.4
    z_bot = z_top - h

    # Brass frame: suspension stem, conical cap, 6 corner ribs, bottom base cup
    bm_frame = bmesh.new()
    append_tapered_cylinder_bm(bm_frame, Vector(pt_mm_to_m(lx, ly, z_top)), Vector(pt_mm_to_m(lx, ly, z_top - 0.9)), mm_to_m(0.55), mm_to_m(0.55), segments=8)
    append_tapered_cylinder_bm(bm_frame, Vector(pt_mm_to_m(lx, ly, z_top - 0.7)), Vector(pt_mm_to_m(lx, ly, z_cap_bot)), mm_to_m(0.95), mm_to_m(r * 1.08), segments=6)
    append_tapered_cylinder_bm(bm_frame, Vector(pt_mm_to_m(lx, ly, z_cup_top)), Vector(pt_mm_to_m(lx, ly, z_bot)), mm_to_m(r * 0.92), mm_to_m(r * 0.55), segments=6)
    for k in range(6):
        ang = 2.0 * math.pi * k / 6.0
        ca, sa = math.cos(ang), math.sin(ang)
        p0 = Vector(pt_mm_to_m(lx + r * 0.96 * ca, ly + r * 0.96 * sa, z_cap_bot + 0.1))
        p1 = Vector(pt_mm_to_m(lx + r * 0.86 * ca, ly + r * 0.86 * sa, z_cup_top - 0.1))
        append_tapered_cylinder_bm(bm_frame, p0, p1, mm_to_m(0.28), mm_to_m(0.26), segments=6)
    obj_frame = finish_bmesh_object(bm_frame, f"{pid}-FRAME", col, mats["Mat_AntiqueBrass"], smooth=False)
    _tag_s6_obj(obj_frame, pid, material_slot="brass_pe")

    # Warm 2400K glowing core inside ribs with crisp clearance
    bm_core = bmesh.new()
    append_tapered_cylinder_bm(
        bm_core,
        Vector(pt_mm_to_m(lx, ly, z_cap_bot - 0.18)),
        Vector(pt_mm_to_m(lx, ly, z_cup_top + 0.18)),
        mm_to_m(r * 0.66),
        mm_to_m(r * 0.58),
        segments=6,
    )
    obj_core = finish_bmesh_object(bm_core, pid, col, mats["Mat_S6_LedZone04"], smooth=False)
    _tag_s6_obj(obj_core, pid, led_zone="LED-ZONE-04")
    return [obj_frame, obj_core]


def add_sprint6_lighting_to_scene(
    spec: dict[str, Any] | None = None,
    hull: HullLines | None = None,
    replace_s2_binnacle_glow: bool = True,
) -> dict[str, Any]:
    """Append watertight Sprint 6 Zone 3 & Zone 4 micro-lantern meshes into the active Blender scene."""
    data = spec if spec is not None else load_ship_spec()
    hull_obj = hull if hull is not None else HullLines(data)
    col = ensure_collection("Sprint6_LedLighting")
    mats = _ensure_led_materials(data)

    if replace_s2_binnacle_glow:
        old_bg = bpy.data.objects.get("FIT-BINNACLE-GLOW")
        if old_bg is not None:
            bpy.data.objects.remove(old_bg, do_unlink=True)

    objs: list[bpy.types.Object] = []
    binnacle_objs = _build_binnacle_lamp(data, hull_obj, col, mats)
    objs.extend(binnacle_objs)

    lantern_objs: list[bpy.types.Object] = []
    mounts = data["sprint6PaintingAndLighting"]["ledLightingSystem"]["hardwareMountsMm"]["cutawayLanterns"]
    for cfg in mounts:
        pair = _build_cutaway_beam_lantern(cfg, data, hull_obj, col, mats)
        lantern_objs.extend(pair)
        objs.extend(pair)

    return {
        "collection": col,
        "objects": objs,
        "binnacleObjects": binnacle_objs,
        "cutawayLanternObjects": lantern_objs,
    }


def _recolor_material_slot_cycles(
    mat: bpy.types.Material,
    slot_cfg: dict[str, Any],
    grain_contrast: float = 0.22,
) -> None:
    """Update an existing Cycles procedural material node tree cleanly to match a Sprint 6 SSOT paint slot."""
    if not mat.use_nodes or mat.node_tree is None:
        return
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None:
        return

    base_lin = hex_to_linear_rgba(str(slot_cfg["baseColorHex"]), 1.0)
    hi_lin = tuple(min(1.0, c * (1.0 + grain_contrast) + 0.008) for c in base_lin[:3]) + (1.0,)
    lo_lin = tuple(max(0.0, c * (1.0 - grain_contrast)) for c in base_lin[:3]) + (1.0,)
    rough = float(slot_cfg["roughness"])
    metal = float(slot_cfg["metalness"])
    coat_w = float(slot_cfg.get("coatWeight", 0.08))
    coat_r = float(slot_cfg.get("coatRoughness", 0.30))

    # Update procedural Brick / Mix color sockets if present while preserving grain/bump/AO links!
    for node in nt.nodes:
        if node.type == "TEX_BRICK":
            node.inputs["Color1"].default_value = lo_lin
            node.inputs["Color2"].default_value = hi_lin
        elif node.type == "MIX" and getattr(node, "data_type", None) == "RGBA" and node.blend_type == "MIX":
            if not node.inputs[6].is_linked:
                node.inputs[6].default_value = base_lin
            if not node.inputs[7].is_linked:
                node.inputs[7].default_value = hi_lin
        elif node.type == "MAP_RANGE" and any(lk.to_socket.name == "Roughness" for lk in node.outputs[0].links):
            node.inputs["To Min"].default_value = max(0.08, rough - 0.10)
            node.inputs["To Max"].default_value = min(0.96, rough + 0.10)

    if not bsdf.inputs["Base Color"].is_linked:
        bsdf.inputs["Base Color"].default_value = base_lin
    if not bsdf.inputs["Roughness"].is_linked:
        bsdf.inputs["Roughness"].default_value = rough
    _set_input(bsdf, "Metallic", metal)
    _set_input(bsdf, "Coat Weight", coat_w)
    _set_input(bsdf, "Coat Roughness", coat_r)


CYCLES_MAT_TO_SLOT: dict[str, str] = {
    "Mat_S2_CharredOakHull": "hull_outer",
    "Mat_CharredOak": "hull_outer",
    "Mat_S2_KeelRudder": "keel_rudder",
    "Mat_S2_WalnutWale": "wales_trim",
    "Mat_CharredOakTrim": "wales_trim",
    "Mat_S2_TeakDeck": "deck_planks",
    "Mat_DeckPlank": "deck_planks",
    "Mat_S2_BeamOak": "deck_planks",
    "Mat_S2_CarriageOak": "bulwark_inner",
    "Mat_S2_InnerBulwark": "bulwark_inner",
    "Mat_S5_CarvedEbony": "sculpt_relief",
    "Mat_AntiqueBrass": "brass_pe",
    "Mat_S3_BlackLinenSail": "sails",
    "Mat_BlackSail": "sails",
    "Mat_S3_SparWood": "spars",
    "Mat_SparWood": "spars",
    "Mat_S3_BlockWood": "spars",
    "Mat_S3_StandingRope": "rigging",
    "Mat_S3_RunningRope": "running_rigging",
    "Mat_S2_HempRope": "running_rigging",
    "Mat_Rigging": "rigging",
    "Mat_CannonMetal": "iron_guns",
    "Mat_S3_BlackIron": "iron_guns",
    "Mat_Cradle": "plinth",
    "Mat_S5_CapCoat": "captain_coat",
    "Mat_S5_CapBandana": "captain_accent",
    "Mat_S5_BoatHull": "hull_outer",
    "Mat_S5_BoatTrim": "deck_planks",
    "Mat_S5_BarrelOak": "deck_planks",
}


def apply_cycles_paint_scheme(
    spec: dict[str, Any],
    scheme_id: str,
    led_intensity_scale: float = 1.0,
) -> None:
    """Apply one of the 3 SSOT paint schemes across all Blender Cycles materials in-place."""
    scheme = spec["sprint6PaintingAndLighting"]["paintSchemes"][scheme_id]
    slots = scheme["materialSlots"]
    em_scale = float(scheme.get("emissiveScale", 1.0)) * led_intensity_scale

    for mname, slot_key in CYCLES_MAT_TO_SLOT.items():
        mat = bpy.data.materials.get(mname)
        if mat is not None and slot_key in slots:
            contrast = 0.14 if slot_key == "sails" else 0.24
            _recolor_material_slot_cycles(mat, slots[slot_key], grain_contrast=contrast)

    # For Admiralty Natural Wood, turn Captain's leather/shirt/skin/hair into golden carved boxwood too!
    if scheme_id == "admiralty_natural":
        boxwood = slots["sculpt_relief"]
        for mname in ("Mat_S5_CapLeather", "Mat_S5_CapShirt", "Mat_S5_CapSkin", "Mat_S5_CapHair", "Mat_S5_MonkeyFur"):
            mat = bpy.data.materials.get(mname)
            if mat is not None:
                _recolor_material_slot_cycles(mat, boxwood, grain_contrast=0.14)

    # Scale emissive LED materials cleanly
    for mname, base_str in (
        ("Mat_LanternGlow", 9.5),
        ("Mat_GalleryGlow", 4.8),
        ("Mat_S6_LedZone03", 7.5),
        ("Mat_S6_LedZone04", 8.5),
    ):
        mat = bpy.data.materials.get(mname)
        if mat is not None and mat.use_nodes and mat.node_tree is not None:
            bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is not None:
                _set_input(bsdf, "Emission Strength", base_str * em_scale)
