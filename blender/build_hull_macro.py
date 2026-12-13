"""
Macro 3D Hull, Keel, Stem, Figurehead, Rudder, Wales, and 28-Gun Ordnance builder.

Lofts the smooth continuous hull shell directly from `hull_lines.HullLines` (SSOT),
ensuring exact 760.0 mm hull length and 215.0 mm max beam at 1:50 scale.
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
    append_tube_along_points_bm,
    create_mesh_object,
    ensure_collection,
    finish_bmesh_object,
)
from ship_spec import clamp, lerp, mm_to_m, pt_mm_to_m


def _build_lofted_hull_shell(
    hull: HullLines,
    col: bpy.types.Collection,
    mat_hull: bpy.types.Material,
) -> bpy.types.Object:
    """Loft a smooth double-sided solid hull shell (port + starboard) from HullLines."""
    grid = hull.loft_grid(num_x=76, num_z=28)
    nx = len(grid)
    nz = len(grid[0])
    wall_mm = 4.2

    verts: list[tuple[float, float, float]] = []
    faces: list[tuple[int, ...]] = []

    def add_side(sign: float, inner: bool) -> list[list[int]]:
        idx_grid: list[list[int]] = []
        for i in range(nx):
            col_idx: list[int] = []
            for j in range(nz):
                x_mm, y_mm, z_mm = grid[i][j]
                if inner:
                    y_eff = max(0.0, y_mm - wall_mm)
                    z_eff = z_mm - (0.3 if j == nz - 1 else 0.0)
                else:
                    y_eff = y_mm
                    z_eff = z_mm
                col_idx.append(len(verts))
                verts.append(pt_mm_to_m(x_mm, sign * y_eff, z_eff))
            idx_grid.append(col_idx)
        return idx_grid

    p_out = add_side(1.0, False)
    s_out = add_side(-1.0, False)
    p_in = add_side(1.0, True)
    s_in = add_side(-1.0, True)

    # Outer & inner side skins
    for i in range(nx - 1):
        for j in range(nz - 1):
            faces.append((p_out[i][j], p_out[i + 1][j], p_out[i + 1][j + 1], p_out[i][j + 1]))
            faces.append((s_out[i][j], s_out[i][j + 1], s_out[i + 1][j + 1], s_out[i + 1][j]))
            faces.append((p_in[i][j], p_in[i][j + 1], p_in[i + 1][j + 1], p_in[i + 1][j]))
            faces.append((s_in[i][j], s_in[i + 1][j], s_in[i + 1][j + 1], s_in[i][j + 1]))

    # Gunwale top cap connecting outer to inner bulwark
    for i in range(nx - 1):
        faces.append((p_out[i][-1], p_out[i + 1][-1], p_in[i + 1][-1], p_in[i][-1]))
        faces.append((s_out[i][-1], s_in[i][-1], s_in[i + 1][-1], s_out[i + 1][-1]))

    # Bottom keel-rabbet seam closure (port outer to stbd outer)
    for i in range(nx - 1):
        faces.append((s_out[i][0], s_out[i + 1][0], p_out[i + 1][0], p_out[i][0]))
        faces.append((p_in[i][0], p_in[i + 1][0], s_in[i + 1][0], s_in[i][0]))

    # Close forward cutwater edge (i = nx - 1) and aft transom edge (i = 0)
    for j in range(nz - 1):
        faces.append((s_out[-1][j], p_out[-1][j], p_out[-1][j + 1], s_out[-1][j + 1]))
        faces.append((p_out[0][j], s_out[0][j], s_out[0][j + 1], p_out[0][j + 1]))

    return create_mesh_object("Hull_LoftedShell", verts, faces, col, mat_hull, smooth=True)


def _append_profile_extrusion_bm(
    bm: bmesh.types.BMesh,
    xz_poly_mm: list[tuple[float, float]],
    half_thick_mm: float,
) -> None:
    """Extrude a planar (x_mm, z_mm) polygon symmetrically along +/-Y into `bm`."""
    stbd = [bm.verts.new(pt_mm_to_m(x, -half_thick_mm, z)) for x, z in xz_poly_mm]
    port = [bm.verts.new(pt_mm_to_m(x, half_thick_mm, z)) for x, z in xz_poly_mm]
    bm.faces.new(stbd)
    bm.faces.new(list(reversed(port)))
    n = len(xz_poly_mm)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((stbd[i], port[i], port[j], stbd[j]))


def _build_keel_stem_rudder(
    spec: dict[str, Any],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build continuous keel, solid stern deadwood skeg, smooth curved stempost, knee, and rudder."""
    pr = spec["principalDimensionsMm"]
    ks = spec["hullLines"]["keel"]
    x_aft = float(pr["xSternpostAft"])
    x_fore = float(pr["xStempostFore"])
    half_k = 0.5 * float(ks["thicknessMm"])

    # Single continuous extruded backbone (keel + stern deadwood + sternpost + smooth curved stempost)
    bm = bmesh.new()
    backbone_xz = [
        (x_aft, 0.0),
        (268.0, 0.0),
        (304.0, 12.0),
        (334.0, 42.0),
        (358.0, 88.0),
        (372.0, 144.0),
        (x_fore, 182.0),
        (x_fore, 222.0),
        (366.0, 222.0),
        (356.0, 162.0),
        (336.0, 96.0),
        (304.0, 44.0),
        (258.0, 22.0),
        (-220.0, 24.0),
        (-275.0, 42.0),
        (-318.0, 66.0),
        (-352.0, 98.0),
        (x_aft + 8.0, 144.0),
        (x_aft, 144.0),
    ]
    _append_profile_extrusion_bm(bm, backbone_xz, half_k)

    # Graceful curved Knee of the Head (cutwater prow projecting smoothly to figurehead pedestal)
    knee_xz = [
        (356.0, 114.0),
        (382.0, 142.0),
        (406.0, 174.0),
        (424.0, 206.0),
        (414.0, 218.0),
        (394.0, 198.0),
        (376.0, 186.0),
        (366.0, 166.0),
    ]
    _append_profile_extrusion_bm(bm, knee_xz, half_k * 0.85)
    finish_bmesh_object(bm, "Hull_KeelStemSternpost", col, mats["Mat_CharredOakTrim"], smooth=False)

    # Sculpted rudder blade aft of sternpost
    bm_rud = bmesh.new()
    rh = float(ks["rudderHeightMm"])
    c_bot = float(ks["rudderChordBottomMm"])
    c_top = float(ks["rudderChordTopMm"])
    half_t = 0.45 * float(ks["sternpostThicknessMm"])
    r_verts = [
        pt_mm_to_m(x_aft - 1.5, -half_t, 5.0),
        pt_mm_to_m(x_aft - c_bot, -half_t * 0.65, 8.0),
        pt_mm_to_m(x_aft - c_top, -half_t * 0.75, 5.0 + rh),
        pt_mm_to_m(x_aft - 1.5, -half_t, 10.0 + rh),
        pt_mm_to_m(x_aft - 1.5, half_t, 5.0),
        pt_mm_to_m(x_aft - c_bot, half_t * 0.65, 8.0),
        pt_mm_to_m(x_aft - c_top, half_t * 0.75, 5.0 + rh),
        pt_mm_to_m(x_aft - 1.5, half_t, 10.0 + rh),
    ]
    bv = [bm_rud.verts.new(v) for v in r_verts]
    bm_rud.faces.new((bv[0], bv[1], bv[2], bv[3]))
    bm_rud.faces.new((bv[7], bv[6], bv[5], bv[4]))
    for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
        bm_rud.faces.new((bv[a], bv[a + 4], bv[b + 4], bv[b]))
    finish_bmesh_object(bm_rud, "Hull_Rudder", col, mats["Mat_CharredOakTrim"], smooth=False)

    # Four gleaming antique-brass pintle & gudgeon straps across sternpost/rudder joint
    bm_straps = bmesh.new()
    kw = mm_to_m(float(ks["thicknessMm"]))
    for z_mm in (22.0, 52.0, 82.0, 110.0):
        append_box_bm(bm_straps, pt_mm_to_m(x_aft - 4.0, 0.0, z_mm), (mm_to_m(22.0), kw * 1.18, mm_to_m(3.4)))
    finish_bmesh_object(bm_straps, "Hull_RudderBrassPintles", col, mats["Mat_AntiqueBrass"], smooth=False)


def _build_headrails_and_figurehead(
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build sweeping beakhead headrails, bow grating, and stylized Winged-Angel figurehead."""
    bm_rails = bmesh.new()
    for sign in (1.0, -1.0):
        # Upper & lower sweeping headrails curving gracefully from bow cheek to figurehead scroll
        upper_pts = [
            pt_mm_to_m(320.0, sign * (hull.half_breadth_at(320.0, 212.0) + 1.5), 212.0),
            pt_mm_to_m(352.0, sign * 26.0, 206.0),
            pt_mm_to_m(382.0, sign * 16.0, 208.0),
            pt_mm_to_m(406.0, sign * 8.0, 218.0),
            pt_mm_to_m(418.0, sign * 4.0, 224.0),
        ]
        lower_pts = [
            pt_mm_to_m(328.0, sign * (hull.half_breadth_at(328.0, 184.0) + 1.5), 184.0),
            pt_mm_to_m(358.0, sign * 20.0, 182.0),
            pt_mm_to_m(388.0, sign * 11.5, 190.0),
            pt_mm_to_m(410.0, sign * 5.0, 204.0),
        ]
        append_tube_along_points_bm(bm_rails, upper_pts, mm_to_m(2.4), mm_to_m(1.8), segments=8)
        append_tube_along_points_bm(bm_rails, lower_pts, mm_to_m(2.1), mm_to_m(1.6), segments=8)
        # Headrail stanchion timbers
        for k in (1, 2, 3):
            append_tapered_cylinder_bm(
                bm_rails, Vector(lower_pts[k]), Vector(upper_pts[k]), mm_to_m(1.4), mm_to_m(1.4), segments=6
            )

    # Beakhead grating deck between stemhead and figurehead
    for x_mm in range(364, 408, 7):
        half_w = lerp(18.0, 7.0, clamp((x_mm - 364.0) / 44.0, 0.0, 1.0))
        append_box_bm(bm_rails, pt_mm_to_m(float(x_mm), 0.0, 202.0), (mm_to_m(3.0), mm_to_m(2.0 * half_w), mm_to_m(2.2)))
    finish_bmesh_object(bm_rails, "Hull_BeakheadAndHeadrails", col, mats["Mat_CharredOakTrim"], smooth=True)

    # Sculpted Winged-Angel Figurehead (original dramatic silhouette at prow tip)
    bm_fig = bmesh.new()
    torso_pts = [
        pt_mm_to_m(410.0, 0.0, 198.0),
        pt_mm_to_m(424.0, 0.0, 214.0),
        pt_mm_to_m(436.0, 0.0, 232.0),
        pt_mm_to_m(444.0, 0.0, 246.0),
    ]
    append_tube_along_points_bm(bm_fig, torso_pts, mm_to_m(8.0), mm_to_m(4.8), segments=12)
    bmesh.ops.create_icosphere(
        bm_fig, subdivisions=2, radius=mm_to_m(5.2), matrix=Matrix.Translation(Vector(pt_mm_to_m(447.0, 0.0, 254.0)))
    )
    # Swept-back layered feathered wings arching gracefully back over beakhead
    for sign in (1.0, -1.0):
        for layer, (dz, dy, reach) in enumerate(((16.0, 14.0, 38.0), (5.0, 16.0, 42.0), (-6.0, 12.0, 34.0))):
            w_pts = [
                pt_mm_to_m(435.0, sign * 4.0, 234.0 + dz * 0.2),
                pt_mm_to_m(420.0, sign * (dy * 0.85), 242.0 + dz * 0.7),
                pt_mm_to_m(435.0 - reach, sign * dy, 236.0 + dz),
            ]
            r0 = mm_to_m(4.0 - 0.5 * layer)
            append_tube_along_points_bm(bm_fig, w_pts, r0, mm_to_m(1.2), segments=8)
    arm_pts = [
        pt_mm_to_m(437.0, 0.0, 240.0),
        pt_mm_to_m(452.0, 0.0, 248.0),
        pt_mm_to_m(463.0, 0.0, 251.0),
    ]
    append_tube_along_points_bm(bm_fig, arm_pts, mm_to_m(2.5), mm_to_m(1.6), segments=8)
    finish_bmesh_object(bm_fig, "Hull_Figurehead", col, mats["Mat_CharredOakTrim"], smooth=True)

    # Burnished brass winged-emblem & crown held proudly by figurehead
    bm_emblem = bmesh.new()
    bmesh.ops.create_icosphere(
        bm_emblem, subdivisions=2, radius=mm_to_m(3.8), matrix=Matrix.Translation(Vector(pt_mm_to_m(466.0, 0.0, 253.0)))
    )
    finish_bmesh_object(bm_emblem, "Hull_FigureheadBrassEmblem", col, mats["Mat_AntiqueBrass"], smooth=True)


def _build_wales_rails_and_channels(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build longitudinal hull wales, molded gunwale cap rails, and shroud channels."""
    pr = spec["principalDimensionsMm"]
    wl_z = float(pr["draft"])
    x_aft = float(pr["xSternpostAft"]) + 4.0
    x_fore = float(pr["xStempostFore"]) - 10.0

    bm = bmesh.new()
    # Continuous protruding wales following sheer curvature
    for wale in spec["hullLines"]["wales"]:
        z_off = float(wale["zOffsetFromWaterlineMm"])
        h_mm = float(wale["heightMm"])
        prot = float(wale["protrusionMm"])
        for sign in (1.0, -1.0):
            pts = []
            for i in range(44):
                x = lerp(x_aft, x_fore, i / 43.0)
                p = hull.params_at_x(x)
                sheer_lift = (p.z_sheer_mm - 178.0) * 0.48
                z = clamp(wl_z + z_off + sheer_lift, p.z_rabbet_mm + 8.0, p.z_sheer_mm - 6.0)
                y = hull.half_breadth_from_params(p, z) + prot * 0.55
                pts.append(pt_mm_to_m(x, sign * y, z))
            append_tube_along_points_bm(bm, pts, mm_to_m(0.45 * h_mm), mm_to_m(0.40 * h_mm), segments=8)

    # Molded gunwale cap rails along sheer line
    for sign in (1.0, -1.0):
        rail_pts = []
        for i in range(52):
            x = lerp(x_aft - 2.0, x_fore + 4.0, i / 51.0)
            p = hull.params_at_x(x)
            y = max(2.0, p.gunwale_half_beam_mm - 1.5)
            rail_pts.append(pt_mm_to_m(x, sign * y, p.z_sheer_mm + 1.5))
        append_tube_along_points_bm(bm, rail_pts, mm_to_m(3.2), mm_to_m(2.8), segments=8)

    # Outboard shroud chainwales (channels) for Fore, Main, and Mizzen masts
    for sg in spec["riggingAndSails"]["shroudGroups"]:
        x0 = float(sg["channelXStartMm"])
        x1 = float(sg["channelXEndMm"])
        xm = 0.5 * (x0 + x1)
        p = hull.params_at_x(xm)
        z_ch = p.z_sheer_mm - 14.0
        y_hull = hull.half_breadth_from_params(p, z_ch)
        ch_w = 13.0
        for sign in (1.0, -1.0):
            append_box_bm(
                bm,
                pt_mm_to_m(xm, sign * (y_hull + 0.45 * ch_w), z_ch),
                (mm_to_m(abs(x1 - x0) + 8.0), mm_to_m(ch_w), mm_to_m(4.2)),
            )

    finish_bmesh_object(bm, "Hull_WalesRailsChannels", col, mats["Mat_CharredOakTrim"], smooth=True)


def _build_gunports_and_cannons(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build 28 dual-deck gunports (recesses, raised hinged lids, and tapered cannon barrels)."""
    ordn = spec["decksAndOrdnance"]["ordnance"]
    pw = float(ordn["portSizeMm"]["width"])
    ph = float(ordn["portSizeMm"]["height"])
    cs = ordn["cannonSpecMm"]

    bm_recess = bmesh.new()
    bm_lids = bmesh.new()
    bm_cannons = bmesh.new()
    bm_hinges = bmesh.new()

    groups = [
        (
            ordn["lowerDeckPorts"],
            float(cs["lowerBarrelLength"]),
            float(cs["lowerBreechDiameter"]),
            float(cs["lowerMuzzleDiameter"]),
            float(cs["lowerProtrusion"]),
        ),
        (
            ordn["upperDeckPorts"],
            float(cs["upperBarrelLength"]),
            float(cs["upperBreechDiameter"]),
            float(cs["upperMuzzleDiameter"]),
            float(cs["upperProtrusion"]),
        ),
    ]

    for ports, b_len, d_breech, d_muzzle, prot in groups:
        for port in ports:
            x_mm = float(port["xMm"])
            z_mm = float(port["zMm"])
            y_hull = hull.half_breadth_at(x_mm, z_mm)
            for sign in (1.0, -1.0):
                # Dark port recess backing + proud timber frame
                append_box_bm(
                    bm_recess,
                    pt_mm_to_m(x_mm, sign * (y_hull - 1.2), z_mm),
                    (mm_to_m(pw), mm_to_m(6.0), mm_to_m(ph)),
                )
                # Port framing trim around opening
                frame_t = 2.0
                for dz_s in (-0.5 * ph - 0.5 * frame_t, 0.5 * ph + 0.5 * frame_t):
                    append_box_bm(
                        bm_lids,
                        pt_mm_to_m(x_mm, sign * (y_hull + 0.8), z_mm + dz_s),
                        (mm_to_m(pw + 2.0 * frame_t), mm_to_m(3.0), mm_to_m(frame_t)),
                    )
                # Open hinged gunport lid swung upward (~100 deg open)
                lid_y = y_hull + 0.55 * ph
                lid_z = z_mm + 0.5 * ph + 3.2
                lid_tilt = sign * math.radians(16.0)
                append_box_bm(
                    bm_lids,
                    pt_mm_to_m(x_mm, sign * lid_y, lid_z),
                    (mm_to_m(pw + 1.0), mm_to_m(ph * 0.92), mm_to_m(2.4)),
                    (lid_tilt, 0.0, 0.0),
                )
                # Twin brass strap hinges on top of each port lid
                for dx_h in (-0.28 * pw, 0.28 * pw):
                    append_box_bm(
                        bm_hinges,
                        pt_mm_to_m(x_mm + dx_h, sign * (y_hull + 0.42 * ph), lid_z + 1.4),
                        (mm_to_m(1.8), mm_to_m(ph * 0.65), mm_to_m(0.9)),
                        (lid_tilt, 0.0, 0.0),
                    )

                # Turned cannon barrel protruding through gunport
                y_out = y_hull + prot
                y_in = y_out - b_len
                p_breech = Vector(pt_mm_to_m(x_mm, sign * y_in, z_mm - 1.0))
                p_muzzle = Vector(pt_mm_to_m(x_mm, sign * y_out, z_mm - 0.5))
                append_tapered_cylinder_bm(
                    bm_cannons, p_breech, p_muzzle, mm_to_m(0.5 * d_breech), mm_to_m(0.5 * d_muzzle), segments=12
                )
                # Flared muzzle astragal ring
                p_ring0 = Vector(pt_mm_to_m(x_mm, sign * (y_out - 3.0), z_mm - 0.55))
                p_ring1 = Vector(pt_mm_to_m(x_mm, sign * (y_out - 0.4), z_mm - 0.5))
                append_tapered_cylinder_bm(
                    bm_cannons, p_ring0, p_ring1, mm_to_m(0.60 * d_muzzle), mm_to_m(0.62 * d_muzzle), segments=12
                )

    finish_bmesh_object(bm_recess, "Hull_GunportRecesses", col, mats["Mat_DarkRecess"], smooth=False)
    finish_bmesh_object(bm_lids, "Hull_GunportLids", col, mats["Mat_CharredOakTrim"], smooth=False)
    finish_bmesh_object(bm_hinges, "Hull_GunportBrassHinges", col, mats["Mat_AntiqueBrass"], smooth=False)
    finish_bmesh_object(bm_cannons, "Hull_Cannons28", col, mats["Mat_CannonMetal"], smooth=True)


def build_hull_macro(spec: dict[str, Any], hull: HullLines, mats: dict[str, bpy.types.Material]) -> bpy.types.Collection:
    """Build the complete macro hull collection from SSOT."""
    col = ensure_collection("Hull")
    _build_lofted_hull_shell(hull, col, mats["Mat_CharredOak"])
    _build_keel_stem_rudder(spec, col, mats)
    _build_headrails_and_figurehead(hull, col, mats)
    _build_wales_rails_and_channels(spec, hull, col, mats)
    _build_gunports_and_cannons(spec, hull, col, mats)
    return col
