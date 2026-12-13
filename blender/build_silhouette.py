"""
Master Blender 5.3 scene builder for DreamShipyard Sprint 0 (1:50 Obsidian Pearl).

Assembles the deterministic 3D silhouette from `shared/ship_spec.json`, sets up
museum-grade studio lighting and 4 showcase cameras, prints exact SSOT-vs-3D
dimension verification in mm, and saves `assets/obsidian_pearl_sprint0.blend`.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from typing import Any

import bpy
from mathutils import Vector

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from build_hull_macro import build_hull_macro
from build_masts_and_sails import build_masts_and_sails
from build_stern_and_deck import build_stern_and_deck
from hull_lines import HullLines
from materials import build_materials
from mesh_utils import assign_material, ensure_collection, link_object
from ship_spec import ASSETS_DIR, load_ship_spec, mm_to_m

DEFAULT_BLEND_PATH = os.path.join(ASSETS_DIR, "obsidian_pearl_sprint0.blend")
SHIP_COLLECTIONS = ("Hull", "SternAndDeck", "MastsAndSails", "Rigging")


def reset_scene() -> None:
    """Reset Blender to a clean empty scene configured in metric millimeters."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    scene.unit_settings.length_unit = "MILLIMETERS"


def _add_area_light(
    name: str,
    location_m: tuple[float, float, float],
    target_m: tuple[float, float, float],
    energy: float,
    color: tuple[float, float, float],
    size_x: float,
    size_y: float,
    col: bpy.types.Collection,
) -> bpy.types.Object:
    """Create a rectangular area light aimed accurately at `target_m`."""
    ldata = bpy.data.lights.new(name=name, type="AREA")
    ldata.shape = "RECTANGLE"
    ldata.size = size_x
    ldata.size_y = size_y
    ldata.energy = energy
    ldata.color = color
    lobj = bpy.data.objects.new(name=name, object_data=ldata)
    lobj.location = Vector(location_m)
    direction = Vector(target_m) - lobj.location
    lobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    link_object(lobj, col)
    return lobj


def _add_camera(
    name: str,
    location_m: tuple[float, float, float],
    target_m: tuple[float, float, float],
    col: bpy.types.Collection,
    lens_mm: float = 50.0,
    ortho_scale: float | None = None,
) -> bpy.types.Object:
    """Create a camera aimed accurately at `target_m`."""
    cdata = bpy.data.cameras.new(name=name)
    if ortho_scale is not None:
        cdata.type = "ORTHO"
        cdata.ortho_scale = ortho_scale
    else:
        cdata.type = "PERSP"
        cdata.lens = lens_mm
    cdata.clip_start = 0.01
    cdata.clip_end = 50.0
    cobj = bpy.data.objects.new(name=name, object_data=cdata)
    cobj.location = Vector(location_m)
    direction = Vector(target_m) - cobj.location
    cobj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    link_object(cobj, col)
    return cobj


def _setup_studio_and_cameras(mats: dict[str, bpy.types.Material]) -> bpy.types.Collection:
    """Create museum showcase studio floor, 4-point sculptural lighting, world, and 4 cameras."""
    col = ensure_collection("Studio")
    scene = bpy.context.scene

    # Refined museum gallery studio ambient (slate-mist backdrop so black oak & black sails pop!)
    world = bpy.data.worlds.new("DreamShipyard_StudioWorld")
    scene.world = world
    nt = world.node_tree
    nt.nodes.clear()
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.20, 0.23, 0.275, 1.0)
    bg.inputs["Strength"].default_value = 0.72
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Large seamless matte slate gallery pedestal surface directly beneath plinth (Z = -48 mm)
    bpy.ops.mesh.primitive_plane_add(size=28.0, location=(0.0, 0.0, mm_to_m(-48.0)))
    floor = bpy.context.active_object
    floor.name = "Studio_GalleryFloor"
    link_object(floor, col)
    assign_material(floor, mats["Mat_StudioBackdrop"])

    # Balanced 4-point museum rim-light rig calibrated for an obsidian-black 1.0 m ship model
    _add_area_light(
        "Light_KeyStarboard",
        (1.45, -1.65, 1.30),
        (0.05, 0.0, 0.30),
        energy=90.0,
        color=(1.0, 0.94, 0.85),
        size_x=1.2,
        size_y=0.9,
        col=col,
    )
    _add_area_light(
        "Light_RimCoolOverhead",
        (0.15, 1.55, 1.55),
        (0.0, 0.0, 0.38),
        energy=185.0,
        color=(0.76, 0.88, 1.0),
        size_x=1.9,
        size_y=0.7,
        col=col,
    )
    _add_area_light(
        "Light_SternWarmAccent",
        (-1.45, 0.95, 0.95),
        (-0.34, 0.0, 0.25),
        energy=85.0,
        color=(1.0, 0.89, 0.74),
        size_x=0.95,
        size_y=0.85,
        col=col,
    )
    _add_area_light(
        "Light_LowBilgeFill",
        (0.55, -1.45, 0.12),
        (0.0, 0.0, 0.15),
        energy=38.0,
        color=(0.86, 0.92, 1.0),
        size_x=1.4,
        size_y=0.5,
        col=col,
    )

    # 4 Showcase Cameras with generous full-ship framing (zero mast or plinth clipping)
    cam_hero = _add_camera(
        "Cam_01_HeroStarboardBow3Q",
        (1.52, -1.66, 0.62),
        (0.04, 0.0, 0.38),
        col,
        lens_mm=44.0,
    )
    _add_camera(
        "Cam_02_PortSternQuarter3Q",
        (-1.06, 0.86, 0.44),
        (-0.22, 0.0, 0.27),
        col,
        lens_mm=50.0,
    )
    _add_camera(
        "Cam_03_StarboardProfile",
        (0.07, -2.50, 0.41),
        (0.07, 0.0, 0.41),
        col,
        ortho_scale=1.68,
    )
    _add_camera(
        "Cam_04_DeckAndHullCloseup",
        (0.46, -0.56, 0.46),
        (-0.06, 0.0, 0.19),
        col,
        lens_mm=48.0,
    )
    scene.camera = cam_hero

    # AgX filmic color management
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    scene.view_settings.exposure = 0.05
    return col


def compute_collection_bounds_mm(collection_names: tuple[str, ...]) -> dict[str, float]:
    """Compute world-space bounding box across all mesh objects in `collection_names` (in mm)."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    xs, ys, zs = [], [], []
    obj_count = 0
    nan_verts = 0

    for col_name in collection_names:
        col = bpy.data.collections.get(col_name)
        if col is None:
            continue
        for obj in col.objects:
            if obj.type != "MESH":
                continue
            obj_count += 1
            eval_obj = obj.evaluated_get(depsgraph)
            mesh = eval_obj.to_mesh()
            mat_w = eval_obj.matrix_world
            for v in mesh.vertices:
                w = mat_w @ v.co
                if any(math.isnan(c) or math.isinf(c) for c in (w.x, w.y, w.z)):
                    nan_verts += 1
                else:
                    xs.append(w.x * 1000.0)
                    ys.append(w.y * 1000.0)
                    zs.append(w.z * 1000.0)
            eval_obj.to_mesh_clear()

    if not xs:
        return {"objCount": 0, "nanVerts": nan_verts}
    return {
        "objCount": obj_count,
        "nanVerts": nan_verts,
        "xMinMm": min(xs),
        "xMaxMm": max(xs),
        "yMinMm": min(ys),
        "yMaxMm": max(ys),
        "zMinMm": min(zs),
        "zMaxMm": max(zs),
        "lengthMm": max(xs) - min(xs),
        "widthMm": max(ys) - min(ys),
        "heightMm": max(zs) - min(zs),
    }


def compute_hull_shell_bounds_mm() -> dict[str, float]:
    """Compute exact bounding box of the primary lofted hull shell (in mm)."""
    obj = bpy.data.objects.get("Hull_LoftedShell")
    if obj is None or obj.type != "MESH":
        return {}
    mat_w = obj.matrix_world
    coords = [mat_w @ v.co for v in obj.data.vertices]
    xs = [c.x * 1000.0 for c in coords]
    ys = [c.y * 1000.0 for c in coords]
    zs = [c.z * 1000.0 for c in coords]
    return {
        "hullLengthMm": max(xs) - min(xs),
        "beamMaxMm": max(ys) - min(ys),
        "sheerMaxMm": max(zs),
        "xMinMm": min(xs),
        "xMaxMm": max(xs),
    }


def build_scene(sail_mode: str | None = None, save_blend_path: str | None = DEFAULT_BLEND_PATH) -> dict[str, Any]:
    """Build complete Sprint 0 Blender scene from SSOT and return verification metrics."""
    spec = load_ship_spec()
    hull = HullLines(spec)
    mode = sail_mode or str(spec["riggingAndSails"]["defaultSailMode"])

    reset_scene()
    mats = build_materials(spec)
    build_hull_macro(spec, hull, mats)
    build_stern_and_deck(spec, hull, mats)
    build_masts_and_sails(spec, hull, mats, sail_mode=mode)
    _setup_studio_and_cameras(mats)

    bpy.context.view_layer.update()
    ship_bounds = compute_collection_bounds_mm(SHIP_COLLECTIONS)
    hull_bounds = compute_hull_shell_bounds_mm()

    if save_blend_path:
        os.makedirs(os.path.dirname(os.path.abspath(save_blend_path)), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=save_blend_path)

    pr = spec["principalDimensionsMm"]
    report = {
        "sailMode": mode,
        "shipBoundsMm": ship_bounds,
        "hullBoundsMm": hull_bounds,
        "expectedMm": {
            "lengthOverall": float(pr["lengthOverall"]),
            "hullLength": float(pr["hullLength"]),
            "beamMax": float(pr["beamMax"]),
            "heightOverall": float(pr["heightOverall"]),
        },
        "blendPath": save_blend_path,
    }
    print("=== DreamShipyard Sprint 0 Dimension Verification (mm) ===")
    print(f"  LOA (overall):   {ship_bounds['lengthMm']:.2f} mm  (SSOT: {pr['lengthOverall']:.1f} mm)")
    print(f"  Hull length:     {hull_bounds['hullLengthMm']:.2f} mm  (SSOT: {pr['hullLength']:.1f} mm)")
    print(f"  Hull max beam:   {hull_bounds['beamMaxMm']:.2f} mm  (SSOT: {pr['beamMax']:.1f} mm)")
    print(f"  Height overall:  {ship_bounds['heightMm']:.2f} mm  (SSOT: {pr['heightOverall']:.1f} mm)")
    print(f"  Ship objects:    {ship_bounds['objCount']}, NaN verts: {ship_bounds['nanVerts']}")
    return report


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Build DreamShipyard Sprint 0 Blender silhouette scene.")
    parser.add_argument("--sails", choices=("full", "furled"), default=None, help="Sail presentation mode")
    parser.add_argument("--out-blend", default=DEFAULT_BLEND_PATH, help="Output .blend path")
    parser.add_argument("--no-save", action="store_true", help="Build without saving .blend")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    build_scene(sail_mode=args.sails, save_blend_path=None if args.no_save else args.out_blend)
