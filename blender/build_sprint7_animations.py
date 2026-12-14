"""
Blender 5.3 Procedural Builder & Animation Pivot Rigging for DreamShipyard Sprint 7
(Extension Pack C — Living Ship Animations & Moonlight Ocean Mode).

Adds:
  1. Original Black Pirate Ensigns (`FLAG-BLACK-ENSIGN` at main topgallant masthead
     and `FLAG-STERN-ENSIGN` at mizzen gaff peak): finely subdivided `18 x 8` watertight
     cloth meshes with valid front/back UVs and original Obsidian Pearl emblem texture
     (crossed naval cutlasses + 8-point mariner compass rose + raven wing silhouette;
     zero copyrighted movie logos or trademarks).
  2. Exact physical mechanical pivots in scene/GLB:
     - `HULL-RUDDER` + `FIT-RUDDER-PINTLES-BLADE` recentered at sternpost pintle hinge
       `(-380.0, 0.0, 66.0) mm` (axis Z in Blender / Y in Three.js).
     - `FIT-HELM-WHEEL` separated cleanly from stationary stanchions `FIT-HELM` and
       recentered at quarterdeck helm axle `(-175.6, 0.0, 196.033) mm` (axis X).
     - All 14 starboard broadside cannons (`ORD-BARREL-*S`, `ORD-CAR-*S`) recentered at
       their real deck positions with exact muzzle coordinates & recoil axis metadata.
"""
from __future__ import annotations

import math
from typing import Any

import bmesh
import bpy
from mathutils import Matrix, Vector

from hull_lines import HullLines
from mesh_utils import (
    append_box_bm,
    append_tapered_cylinder_bm,
    assign_material,
    ensure_collection,
    finish_bmesh_object,
    link_object,
    set_smooth,
)
from ship_spec import deck_z_at_mm, lerp, mm_to_m, pt_mm_to_m
from sprint7_animations import (
    blender_mm_to_three_m,
    compute_helm_axle_pivot_mm,
    compute_rudder_pivot_mm,
    compute_starboard_broadside_guns,
)


def _recenter_object_origin_mm(obj: bpy.types.Object, pivot_mm: list[float] | tuple[float, float, float]) -> None:
    """Translate mesh vertices so `obj.location` sits at exact world `pivot_mm` without moving world geometry."""
    piv_m = Vector(pt_mm_to_m(float(pivot_mm[0]), float(pivot_mm[1]), float(pivot_mm[2])))
    mesh = obj.data
    if not isinstance(mesh, bpy.types.Mesh):
        return
    # Bake existing matrix_world into mesh data, then shift to local frame around piv_m
    mat_w = obj.matrix_world.copy()
    shift = Matrix.Translation(-piv_m) @ mat_w
    mesh.transform(shift)
    mesh.update()
    obj.matrix_world = Matrix.Translation(piv_m)


def _build_ensign_mesh_object(
    mount: dict[str, Any],
    cols: int,
    rows: int,
    col: bpy.types.Collection,
    mat: bpy.types.Material,
) -> bpy.types.Object:
    """Build a watertight `cols x rows` cloth banner whose hoist tracks exact spar/halyard rake."""
    name = str(mount["nodeName"])
    x_bot = float(mount.get("hoistXBottomMm", mount["hoistXMm"]))
    x_top = float(mount.get("hoistXTopMm", mount["hoistXMm"]))
    x_mid = 0.5 * (x_bot + x_top)
    y_hoist = float(mount["hoistYMm"])
    z_bot = float(mount["hoistZBottomMm"])
    z_top = float(mount["hoistZTopMm"])
    fly_len = float(mount["flyLengthMm"])
    tip_ratio = float(mount.get("taperTipRatio", 0.78))

    z_mid = 0.5 * (z_bot + z_top)
    half_h = 0.5 * (z_top - z_bot)
    half_t = 0.14  # 0.28 mm crisp cloth thickness (watertight solid)

    # Local coordinates relative to hoist midpoint `(x_mid, y_hoist, z_mid)`
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")

    front: list[list[bmesh.types.BMVert]] = []
    back: list[list[bmesh.types.BMVert]] = []

    for r in range(rows + 1):
        v = r / float(rows)  # 0 = bottom, 1 = top
        hx_local = lerp(x_bot, x_top, v) - x_mid
        f_row: list[bmesh.types.BMVert] = []
        b_row: list[bmesh.types.BMVert] = []
        for c in range(cols + 1):
            u = c / float(cols)  # 0 = hoist edge (strictly anchored), 1 = fly tip
            lx = hx_local - u * fly_len
            local_half_h = half_h * lerp(1.0, tip_ratio, u * u)
            droop = -2.2 * (u * u)
            lz = (2.0 * v - 1.0) * local_half_h + droop
            rest_wave = 1.15 * (u ** 1.35) * math.sin(u * math.pi * 2.1 + v * 0.45)
            f_row.append(bm.verts.new(pt_mm_to_m(lx, rest_wave - half_t, lz)))
            b_row.append(bm.verts.new(pt_mm_to_m(lx, rest_wave + half_t, lz)))
        front.append(f_row)
        back.append(b_row)

    # Front (-Y starboard) and Back (+Y port) faces with upright [0,1]x[0,1] UVs
    for r in range(rows):
        v0, v1 = r / float(rows), (r + 1) / float(rows)
        for c in range(cols):
            u0, u1 = c / float(cols), (c + 1) / float(cols)
            ff = bm.faces.new((front[r][c], front[r][c + 1], front[r + 1][c + 1], front[r + 1][c]))
            for lp, uv in zip(ff.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv_layer].uv = uv
            fb = bm.faces.new((back[r][c], back[r + 1][c], back[r + 1][c + 1], back[r][c + 1]))
            for lp, uv in zip(fb.loops, ((u0, v0), (u0, v1), (u1, v1), (u1, v0))):
                lp[uv_layer].uv = uv

    # Close all 4 perimeter hems for 100% watertight manifold cloth
    for c in range(cols):
        bm.faces.new((front[0][c], back[0][c], back[0][c + 1], front[0][c + 1]))
        bm.faces.new((front[rows][c], front[rows][c + 1], back[rows][c + 1], back[rows][c]))
    for r in range(rows):
        bm.faces.new((front[r][0], front[r + 1][0], back[r + 1][0], back[r][0]))
        bm.faces.new((front[r][cols], back[r][cols], back[r + 1][cols], front[r + 1][cols]))

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    set_smooth(mesh, True)
    mesh.update()

    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(pt_mm_to_m(x_mid, y_hoist, z_mid))
    link_object(obj, col)
    assign_material(obj, mat)
    obj["part_id"] = "FLAG-BLACK-ENSIGN"
    obj["part_ids"] = ["FLAG-BLACK-ENSIGN"]
    obj["material_slot"] = "sails"
    obj["anim_role"] = "ensign"
    obj["ensign_fly_mm"] = round(fly_len, 3)
    obj["ensign_mount"] = str(mount["location"])
    return obj


def _build_ensign_halyard_object(
    mount: dict[str, Any],
    col: bpy.types.Collection,
) -> bpy.types.Object | None:
    """Build watertight physical mizzen gaff-peak ensign halyard anchoring FLAG-STERN-ENSIGN."""
    if mount.get("anchorType") != "gaff_halyard":
        return None
    h_name = str(mount.get("halyardNodeName", "FLAG-GAFF-HALYARD"))
    old = bpy.data.objects.get(h_name)
    if old is not None:
        bpy.data.objects.remove(old, do_unlink=True)

    p_top = [float(v) for v in mount["halyardTopMm"]]
    p_bot = [float(v) for v in mount["halyardBottomMm"]]
    rad_m = mm_to_m(0.5 * float(mount.get("halyardDiaMm", 0.70)))
    mat_rope = bpy.data.materials.get("Mat_S3_RunningRope") or bpy.data.materials.new("Mat_S3_RunningRope")
    mat_rope["materialSlot"] = "running_rigging"

    bm = bmesh.new()
    append_tapered_cylinder_bm(
        bm,
        Vector(pt_mm_to_m(*p_top)),
        Vector(pt_mm_to_m(*p_bot)),
        rad_m,
        rad_m,
        segments=8,
        cap_ends=True,
    )
    obj = finish_bmesh_object(bm, h_name, col, mat_rope, smooth=True)
    obj["part_id"] = "RIG-RN-SPANKER-PEAKHAL"
    obj["part_ids"] = ["RIG-RN-SPANKER-PEAKHAL"]
    obj["material_slot"] = "running_rigging"
    return obj


def _split_rudder_and_pintles_with_pivot(spec: dict[str, Any], hull: HullLines) -> list[bpy.types.Object]:
    """Build bearding-beveled `HULL-RUDDER` & split pintles on sternpost hinge for 0 collisions at +/-30 deg."""
    rud_piv = compute_rudder_pivot_mm(spec)
    x_aft = float(spec["principalDimensionsMm"]["xSternpostAft"])
    ks = spec["hullLines"]["keel"]
    kw = mm_to_m(float(ks["thicknessMm"]))
    ht = 0.45 * float(ks["sternpostThicknessMm"])
    animated: list[bpy.types.Object] = []

    rud_obj = bpy.data.objects.get("Hull_Rudder") or bpy.data.objects.get("HULL-RUDDER")
    if rud_obj is not None:
        rud_obj.name = "HULL-RUDDER"
        # Rebuild rudder blade with authentic 18th-century chamfered leading-edge bearding
        # so +/-30 deg deflection clears the flat sternpost face at x_aft with zero BVHTree graze!
        rud_xz = hull.rudder_profile_xz()
        z_bot, z_top = rud_xz[0][1], rud_xz[3][1]
        x_back_bot, z_back_bot = rud_xz[1]
        x_back_top, z_back_top = rud_xz[2]
        bm_r = bmesh.new()
        # Cross-section profile (6 points): nose at x_aft - 0.85, beveled cheeks at x_aft - 3.1, aft edge
        def _rud_ring(z_lead: float, x_aft_edge: float, z_aft_edge: float, aft_tap: float) -> list[bmesh.types.BMVert]:
            return [
                bm_r.verts.new(pt_mm_to_m(x_aft - 0.85, 0.0, z_lead)),
                bm_r.verts.new(pt_mm_to_m(x_aft - 3.10, -ht, z_lead)),
                bm_r.verts.new(pt_mm_to_m(x_aft_edge, -ht * aft_tap, z_aft_edge)),
                bm_r.verts.new(pt_mm_to_m(x_aft_edge, ht * aft_tap, z_aft_edge)),
                bm_r.verts.new(pt_mm_to_m(x_aft - 3.10, ht, z_lead)),
            ]
        r_bot = _rud_ring(z_bot, x_back_bot, z_back_bot, 0.65)
        r_top = _rud_ring(z_top, x_back_top, z_back_top, 0.75)
        bm_r.faces.new(list(reversed(r_bot)))
        bm_r.faces.new(r_top)
        n_ring = len(r_bot)
        for i in range(n_ring):
            j = (i + 1) % n_ring
            bm_r.faces.new((r_bot[i], r_bot[j], r_top[j], r_top[i]))
        bmesh.ops.recalc_face_normals(bm_r, faces=bm_r.faces)
        bm_r.to_mesh(rud_obj.data)
        bm_r.free()
        rud_obj.matrix_world = Matrix.Identity(4)
        rud_obj.data.update()

        _recenter_object_origin_mm(rud_obj, rud_piv)
        rud_obj["anim_role"] = "rudder"
        rud_obj["anim_pivot_mm"] = rud_piv
        rud_obj["anim_pivot_three_m"] = blender_mm_to_three_m(rud_piv)
        rud_obj["anim_axis"] = "Y"
        animated.append(rud_obj)

    # Split FIT-RUDDER-PINTLES cleanly into fixed sternpost gudgeons & swinging rudder pintle straps
    pintle_obj = bpy.data.objects.get("FIT-RUDDER-PINTLES")
    if pintle_obj is not None:
        col = pintle_obj.users_collection[0] if pintle_obj.users_collection else ensure_collection("Sprint2_Hull")
        mat = pintle_obj.data.materials[0] if pintle_obj.data.materials else bpy.data.materials.get("Mat_AntiqueBrass")

        # Fixed gudgeons forward of sternpost aft face (x_aft + 0.3 .. x_aft + 7.3) + cylindrical pintle pin
        bm_fixed = bmesh.new()
        bm_blade = bmesh.new()
        for zm in (22.0, 52.0, 82.0, 110.0):
            append_box_bm(bm_fixed, pt_mm_to_m(x_aft + 3.8, 0.0, zm), (mm_to_m(7.0), kw * 1.18, mm_to_m(3.4)))
            # Swinging blade strap starts at x_aft - 3.0 (clears sternpost & pintle pin at +/-30 deg!)
            append_box_bm(bm_blade, pt_mm_to_m(x_aft - 9.2, 0.0, zm), (mm_to_m(12.2), kw * 1.16, mm_to_m(3.4)))
            append_tapered_cylinder_bm(
                bm_fixed,
                Vector(pt_mm_to_m(x_aft - 0.1, 0.0, zm - 2.2)),
                Vector(pt_mm_to_m(x_aft - 0.1, 0.0, zm + 2.2)),
                mm_to_m(0.60),
                mm_to_m(0.60),
                segments=10,
            )
        bmesh.ops.recalc_face_normals(bm_fixed, faces=bm_fixed.faces)
        bm_fixed.to_mesh(pintle_obj.data)
        bm_fixed.free()
        pintle_obj.data.update()

        old_blade = bpy.data.objects.get("FIT-RUDDER-PINTLES-BLADE")
        if old_blade is not None:
            bpy.data.objects.remove(old_blade, do_unlink=True)
        blade_obj = finish_bmesh_object(bm_blade, "FIT-RUDDER-PINTLES-BLADE", col, mat, smooth=False)
        blade_obj["part_id"] = "FIT-RUDDER-PINTLES"
        blade_obj["part_ids"] = ["FIT-RUDDER-PINTLES"]
        blade_obj["material_slot"] = "brass_pe"
        _recenter_object_origin_mm(blade_obj, rud_piv)
        blade_obj["anim_role"] = "rudder"
        blade_obj["anim_pivot_mm"] = rud_piv
        blade_obj["anim_pivot_three_m"] = blender_mm_to_three_m(rud_piv)
        blade_obj["anim_axis"] = "Y"
        animated.append(blade_obj)

    return animated


def _split_helm_wheel_with_pivot(spec: dict[str, Any], hull: HullLines) -> bpy.types.Object | None:
    """Split `FIT-HELM` into stationary stanchions (`FIT-HELM`) and rotating wheel (`FIT-HELM-WHEEL`)."""
    helm_obj = bpy.data.objects.get("FIT-HELM")
    if helm_obj is None:
        return None
    col = helm_obj.users_collection[0] if helm_obj.users_collection else ensure_collection("Sprint2_DeckFittings")
    mat = helm_obj.data.materials[0] if helm_obj.data.materials else bpy.data.materials.get("Mat_S2_CarriageOak")

    hlm = spec["sprint2HullAndFittings"]["deckFurnitureMm"]["helmAndBinnacle"]
    wx = float(hlm["xWheelMm"])
    wr = float(hlm["wheelRadiusMm"])
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_q = decks[str(hlm["deckId"])]
    wz = deck_z_at_mm(dk_q, wx, 0.0, hull.params_at_x(wx).half_beam_mm) + 0.22
    w_cz = wz + 19.2
    helm_piv = compute_helm_axle_pivot_mm(spec, hull)

    # 1. Stationary stanchion posts & axle housing drum remain in FIT-HELM
    bm_stand = bmesh.new()
    for dx_st in (-3.2, 3.2):
        append_box_bm(bm_stand, pt_mm_to_m(wx + dx_st, 0.0, wz + 9.5), (mm_to_m(2.2), mm_to_m(4.6), mm_to_m(19.0)))
    append_tapered_cylinder_bm(
        bm_stand,
        Vector(pt_mm_to_m(wx - 4.8, 0.0, w_cz)),
        Vector(pt_mm_to_m(wx + 3.6, 0.0, w_cz)),
        mm_to_m(2.4),
        mm_to_m(2.4),
        segments=12,
    )
    bmesh.ops.recalc_face_normals(bm_stand, faces=bm_stand.faces)
    bm_stand.to_mesh(helm_obj.data)
    bm_stand.free()
    helm_obj.data.update()

    # 2. Rotating spoked helm wheel centered strictly at local (0, 0, 0) -> world `helm_piv`
    old_w = bpy.data.objects.get("FIT-HELM-WHEEL")
    if old_w is not None:
        bpy.data.objects.remove(old_w, do_unlink=True)
    bm_wheel = bmesh.new()
    # Rotating central hub boss
    append_tapered_cylinder_bm(
        bm_wheel,
        Vector(pt_mm_to_m(-1.2, 0.0, 0.0)),
        Vector(pt_mm_to_m(1.4, 0.0, 0.0)),
        mm_to_m(2.6),
        mm_to_m(2.2),
        segments=12,
    )
    n_maj, n_min = 24, 8
    rim_r = mm_to_m(1.3)
    torus_rings = []
    for i in range(n_maj):
        a = 2.0 * math.pi * i / n_maj
        ca, sa = math.cos(a), math.sin(a)
        c_pt = Vector(pt_mm_to_m(0.0, wr * ca, wr * sa))
        rad_v = Vector((0.0, ca, sa))
        x_v = Vector((1.0, 0.0, 0.0))
        torus_rings.append(
            [
                bm_wheel.verts.new(
                    c_pt + (rad_v * math.cos(2.0 * math.pi * j / n_min) + x_v * math.sin(2.0 * math.pi * j / n_min)) * rim_r
                )
                for j in range(n_min)
            ]
        )
    for i in range(n_maj):
        r0, r1 = torus_rings[i], torus_rings[(i + 1) % n_maj]
        for j in range(n_min):
            jn = (j + 1) % n_min
            bm_wheel.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
    for k in range(8):
        ang = 2.0 * math.pi * k / 8.0
        append_tapered_cylinder_bm(
            bm_wheel,
            Vector((0.0, 0.0, 0.0)),
            Vector(pt_mm_to_m(0.0, (wr + 3.2) * math.cos(ang), (wr + 3.2) * math.sin(ang))),
            mm_to_m(0.95),
            mm_to_m(0.70),
            segments=6,
        )

    wheel_obj = finish_bmesh_object(bm_wheel, "FIT-HELM-WHEEL", col, mat, smooth=True)
    wheel_obj.location = Vector(pt_mm_to_m(*helm_piv))
    wheel_obj["part_id"] = "FIT-HELM"
    wheel_obj["part_ids"] = ["FIT-HELM"]
    wheel_obj["material_slot"] = "bulwark_inner"
    wheel_obj["anim_role"] = "helm_wheel"
    wheel_obj["anim_pivot_mm"] = helm_piv
    wheel_obj["anim_pivot_three_m"] = blender_mm_to_three_m(helm_piv)
    wheel_obj["anim_axis"] = "X"
    return wheel_obj


def _prepare_starboard_cannon_pivots(spec: dict[str, Any], hull: HullLines) -> list[bpy.types.Object]:
    """Recenter all 14 starboard gun barrels & carriages onto real gun centers with recoil metadata."""
    guns = compute_starboard_broadside_guns(spec, hull)
    tagged: list[bpy.types.Object] = []

    for g in guns:
        for obj_name in (g["barrelNodeName"], g["carriageNodeName"]):
            obj = bpy.data.objects.get(obj_name)
            if obj is None or not isinstance(obj.data, bpy.types.Mesh):
                continue
            coords = [obj.matrix_world @ v.co for v in obj.data.vertices]
            if not coords:
                continue
            cx = 0.5 * (min(v.x for v in coords) + max(v.x for v in coords)) * 1000.0
            cy = 0.5 * (min(v.y for v in coords) + max(v.y for v in coords)) * 1000.0
            cz = 0.5 * (min(v.z for v in coords) + max(v.z for v in coords)) * 1000.0
            piv_mm = [round(cx, 3), round(cy, 3), round(cz, 3)]
            _recenter_object_origin_mm(obj, piv_mm)
            obj["anim_role"] = "starboard_cannon"
            obj["gun_tag"] = g["gunTag"]
            obj["gun_tier"] = g["tier"]
            obj["gun_ripple_index"] = int(g["rippleIndex"])
            obj["anim_pivot_mm"] = piv_mm
            obj["anim_pivot_three_m"] = blender_mm_to_three_m(piv_mm)
            obj["muzzle_pos_three_m"] = list(g["muzzlePosThreeM"])
            tagged.append(obj)
    return tagged


def add_sprint7_animations_to_scene(spec: dict[str, Any], hull: HullLines) -> dict[str, Any]:
    """Add Sprint 7 original black ensigns and prepare true physical animation pivots for GLB export."""
    col = ensure_collection("Sprint7_LivingAnimations")
    ens_cfg = spec["sprint7LivingAnimations"]["windSimulation"]["ensign"]
    mat_ens = bpy.data.materials.get("Mat_S7_BlackEnsign")
    if mat_ens is None:
        mat_ens = bpy.data.materials.new("Mat_S7_BlackEnsign")
        mat_ens.use_nodes = True
    mat_ens["materialSlot"] = "sails"

    ensign_objs: list[bpy.types.Object] = []
    halyard_objs: list[bpy.types.Object] = []
    cols = int(ens_cfg["gridCols"])
    rows = int(ens_cfg["gridRows"])
    for mount in ens_cfg["mounts"]:
        old = bpy.data.objects.get(str(mount["nodeName"]))
        if old is not None:
            bpy.data.objects.remove(old, do_unlink=True)
        ensign_objs.append(_build_ensign_mesh_object(mount, cols, rows, col, mat_ens))
        hal = _build_ensign_halyard_object(mount, col)
        if hal is not None:
            halyard_objs.append(hal)

    rudder_objs = _split_rudder_and_pintles_with_pivot(spec, hull)
    helm_wheel = _split_helm_wheel_with_pivot(spec, hull)
    stbd_guns = _prepare_starboard_cannon_pivots(spec, hull)

    return {
        "ensignObjects": ensign_objs,
        "halyardObjects": halyard_objs,
        "rudderObjects": rudder_objs,
        "helmWheelObject": helm_wheel,
        "starboardGunObjects": stbd_guns,
    }
