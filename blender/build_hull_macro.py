"""
Macro 3D Hull, Keel, Stem, Sculpted Figurehead, Rudder, Wales, Shroud Channels,
and 28-Gun Ordnance with Stepped Upper-Deck Carriages builder.

Lofts a watertight manifold hull shell directly from `hull_lines.HullLines` (SSOT),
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
from ship_spec import clamp, deck_z_at_mm, lerp, mm_to_m, pt_mm_to_m


def _build_lofted_hull_shell(
    hull: HullLines,
    col: bpy.types.Collection,
    mat_hull: bpy.types.Material,
) -> bpy.types.Object:
    """Loft a watertight manifold double-sided hull shell (0 boundary / 0 non-manifold / 0 zero-area)."""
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
                    # Proportionally taper wall thickness near keel/stem so inner skins never collapse to Y=0
                    t_wall = min(wall_mm, 0.55 * y_mm)
                    y_eff = max(0.55, y_mm - t_wall)
                    floor_lift = 1.8 * max(0.0, 1.0 - j / 3.0)
                    z_eff = z_mm + floor_lift - (0.3 if j == nz - 1 else 0.0)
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

    # Represent each station as a single closed U-wall loop of 4*nz vertices so every longitudinal
    # edge is paired identically across outer/inner skins, gunwale caps, and keel/floor seams.
    loops: list[list[int]] = []
    for i in range(nx):
        loop = (
            s_out[i]
            + list(reversed(s_in[i]))
            + p_in[i]
            + list(reversed(p_out[i]))
        )
        loops.append(loop)

    m_loop = len(loops[0])
    for i in range(nx - 1):
        l0, l1 = loops[i], loops[i + 1]
        for k in range(m_loop):
            kn = (k + 1) % m_loop
            faces.append((l0[k], l1[k], l1[kn], l0[kn]))

    # Cap BOTH aft (i=0) and forward (i=nx-1) U-wall end loops across outer-to-inner wall thickness
    for end_idx, flip in ((0, False), (nx - 1, True)):
        for j in range(nz - 1):
            q_stbd = (s_out[end_idx][j], s_out[end_idx][j + 1], s_in[end_idx][j + 1], s_in[end_idx][j])
            q_port = (p_out[end_idx][j], p_in[end_idx][j], p_in[end_idx][j + 1], p_out[end_idx][j + 1])
            faces.append(tuple(reversed(q_stbd)) if flip else q_stbd)
            faces.append(tuple(reversed(q_port)) if flip else q_port)
        q_floor = (s_out[end_idx][0], s_in[end_idx][0], p_in[end_idx][0], p_out[end_idx][0])
        faces.append(tuple(reversed(q_floor)) if flip else q_floor)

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
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build continuous keel, stern deadwood, curved stempost, knee, and rudder from HullLines."""
    pr = spec["principalDimensionsMm"]
    ks = spec["hullLines"]["keel"]
    x_aft = float(pr["xSternpostAft"])
    half_k = 0.5 * float(ks["thicknessMm"])

    bm = bmesh.new()
    _append_profile_extrusion_bm(bm, hull.keel_backbone_profile_xz(), half_k)
    _append_profile_extrusion_bm(bm, hull.knee_of_head_profile_xz(), half_k * 0.85)
    finish_bmesh_object(bm, "Hull_KeelStemSternpost", col, mats["Mat_CharredOakTrim"], smooth=False)

    # Sculpted rudder blade aft of sternpost derived from HullLines
    bm_rud = bmesh.new()
    half_t = 0.45 * float(ks["sternpostThicknessMm"])
    rud_xz = hull.rudder_profile_xz()
    tapers = (1.0, 0.65, 0.75, 1.0)
    stbd = [bm_rud.verts.new(pt_mm_to_m(x, -half_t * tap, z)) for (x, z), tap in zip(rud_xz, tapers)]
    port = [bm_rud.verts.new(pt_mm_to_m(x, half_t * tap, z)) for (x, z), tap in zip(rud_xz, tapers)]
    bm_rud.faces.new(stbd)
    bm_rud.faces.new(list(reversed(port)))
    for a in range(4):
        b = (a + 1) % 4
        bm_rud.faces.new((stbd[a], port[a], port[b], stbd[b]))
    finish_bmesh_object(bm_rud, "Hull_Rudder", col, mats["Mat_CharredOakTrim"], smooth=False)

    # Four gleaming antique-brass pintle & gudgeon straps across sternpost/rudder joint
    bm_straps = bmesh.new()
    kw = mm_to_m(float(ks["thicknessMm"]))
    for z_mm in (22.0, 52.0, 82.0, 110.0):
        append_box_bm(bm_straps, pt_mm_to_m(x_aft - 4.0, 0.0, z_mm), (mm_to_m(22.0), kw * 1.18, mm_to_m(3.4)))
    finish_bmesh_object(bm_straps, "Hull_RudderBrassPintles", col, mats["Mat_AntiqueBrass"], smooth=False)


def _append_elliptical_loft_bm(
    bm: bmesh.types.BMesh,
    sections_mm: list[tuple[tuple[float, float, float], float, float, float]],
    segments: int = 12,
) -> None:
    """Loft a smooth closed elliptical solid through `(center_mm, rx_mm, ry_mm, pitch_deg)` rings."""
    rings: list[list[bmesh.types.BMVert]] = []
    for (cx, cy, cz), rx, ry, pitch_deg in sections_mm:
        prad = math.radians(pitch_deg)
        cp, sp = math.cos(prad), math.sin(prad)
        ring: list[bmesh.types.BMVert] = []
        for s in range(segments):
            ang = (2.0 * math.pi * s) / segments
            lx = rx * math.cos(ang)
            ly = ry * math.sin(ang)
            wx = cx + lx * cp
            wy = cy + ly
            wz = cz + lx * sp
            ring.append(bm.verts.new(pt_mm_to_m(wx, wy, wz)))
        rings.append(ring)
    for k in range(len(rings) - 1):
        r0, r1 = rings[k], rings[k + 1]
        for s in range(segments):
            sn = (s + 1) % segments
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def _append_sculpted_wing_blade_bm(
    bm: bmesh.types.BMesh,
    sign: float,
    root_mm: tuple[float, float, float],
    mid_mm: tuple[float, float, float],
    tip_mm: tuple[float, float, float],
    chord_root: float,
    chord_tip: float,
    thick_mm: float,
) -> None:
    """Sculpt a curved tapered airfoil-like feathered wing blade into `bm`."""
    n_span = 7
    rings: list[list[bmesh.types.BMVert]] = []
    p0, p1, p2 = Vector(root_mm), Vector(mid_mm), Vector(tip_mm)
    for i in range(n_span):
        t = i / (n_span - 1)
        # Quadratic Bezier spine for sweeping curved wing silhouette
        c = ((1.0 - t) ** 2) * p0 + 2.0 * (1.0 - t) * t * p1 + (t ** 2) * p2
        ch = lerp(chord_root, chord_tip, t ** 0.85)
        th = lerp(thick_mm, 0.7, t)
        # Diamond-oval 6-vert airfoil cross-section in (X, Y, Z)
        profile = [
            (0.0, 0.0, 0.55 * ch),
            (0.0, sign * 0.5 * th, 0.25 * ch),
            (0.0, sign * 0.45 * th, -0.30 * ch),
            (0.0, 0.0, -0.48 * ch),
            (0.0, -sign * 0.45 * th, -0.30 * ch),
            (0.0, -sign * 0.5 * th, 0.25 * ch),
        ]
        rings.append([bm.verts.new(pt_mm_to_m(c.x + dx, c.y + dy, c.z + dz)) for dx, dy, dz in profile])
    for i in range(n_span - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(6):
            sn = (s + 1) % 6
            bm.faces.new((r0[s], r0[sn], r1[sn], r1[s]))
    bm.faces.new(list(reversed(rings[0])))
    bm.faces.new(rings[-1])


def _build_headrails_and_figurehead(
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build sweeping beakhead headrails, trailboards, grating, and sculpted Winged-Maiden figurehead."""
    bm_rails = bmesh.new()
    bm_grate = bmesh.new()
    bm_emblem = bmesh.new()

    for sign in (1.0, -1.0):
        upper_pts = [
            pt_mm_to_m(320.0, sign * (hull.half_breadth_at(320.0, 212.0) + 1.5), 212.0),
            pt_mm_to_m(352.0, sign * 25.5, 206.0),
            pt_mm_to_m(382.0, sign * 15.5, 208.0),
            pt_mm_to_m(406.0, sign * 7.8, 218.0),
            pt_mm_to_m(418.0, sign * 3.8, 224.0),
        ]
        lower_pts = [
            pt_mm_to_m(328.0, sign * (hull.half_breadth_at(328.0, 184.0) + 1.5), 184.0),
            pt_mm_to_m(358.0, sign * 19.5, 182.0),
            pt_mm_to_m(388.0, sign * 11.0, 190.0),
            pt_mm_to_m(410.0, sign * 4.8, 204.0),
        ]
        append_tube_along_points_bm(bm_rails, upper_pts, mm_to_m(2.4), mm_to_m(1.8), segments=8)
        append_tube_along_points_bm(bm_rails, lower_pts, mm_to_m(2.1), mm_to_m(1.6), segments=8)
        for k in (1, 2, 3):
            append_tapered_cylinder_bm(
                bm_rails, Vector(lower_pts[k]), Vector(upper_pts[k]), mm_to_m(1.4), mm_to_m(1.3), segments=6
            )
        # Carved gilded trailboard scroll along knee cheek
        scroll_pts = [
            pt_mm_to_m(360.0, sign * 12.0, 174.0),
            pt_mm_to_m(380.0, sign * 7.2, 182.0),
            pt_mm_to_m(398.0, sign * 5.0, 196.0),
            pt_mm_to_m(412.0, sign * 4.0, 210.0),
        ]
        append_tube_along_points_bm(bm_emblem, scroll_pts, mm_to_m(1.3), mm_to_m(0.9), segments=6)

    for x_mm in range(364, 408, 7):
        half_w = lerp(18.0, 7.0, clamp((x_mm - 364.0) / 44.0, 0.0, 1.0))
        append_box_bm(bm_grate, pt_mm_to_m(float(x_mm), 0.0, 202.0), (mm_to_m(3.0), mm_to_m(2.0 * half_w), mm_to_m(2.2)))
    finish_bmesh_object(bm_rails, "Hull_BeakheadAndHeadrails", col, mats["Mat_CharredOakTrim"], smooth=True)
    finish_bmesh_object(bm_grate, "Hull_BeakheadGrating", col, mats["Mat_CharredOakTrim"], smooth=False)

    # Sculpted Winged-Maiden / Sea-Bird Figurehead with flowing draped torso & layered carved wings
    bm_fig = bmesh.new()
    drapery_sections = [
        ((406.0, 0.0, 196.0), 9.5, 4.2, -32.0),
        ((418.0, 0.0, 208.0), 8.2, 5.4, -36.0),
        ((430.0, 0.0, 222.0), 6.8, 5.8, -40.0),
        ((440.0, 0.0, 236.0), 6.2, 5.2, -34.0),
        ((446.0, 0.0, 246.0), 4.6, 3.8, -22.0),
    ]
    _append_elliptical_loft_bm(bm_fig, drapery_sections, segments=12)

    # Sculpted head & sweeping carved hair crest
    bmesh.ops.create_icosphere(
        bm_fig, subdivisions=2, radius=mm_to_m(4.6), matrix=Matrix.Translation(Vector(pt_mm_to_m(449.5, 0.0, 253.0)))
    )
    hair_pts = [
        pt_mm_to_m(449.0, 0.0, 256.5),
        pt_mm_to_m(441.0, 0.0, 255.0),
        pt_mm_to_m(431.0, 0.0, 249.0),
        pt_mm_to_m(422.0, 0.0, 240.0),
    ]
    append_tube_along_points_bm(bm_fig, hair_pts, mm_to_m(3.8), mm_to_m(1.3), segments=8)

    # Graceful tiered feathered wing-foil blades arching aft over beakhead
    for sign in (1.0, -1.0):
        _append_sculpted_wing_blade_bm(
            bm_fig, sign, (437.0, sign * 4.5, 240.0), (416.0, sign * 12.5, 254.0), (392.0, sign * 14.0, 247.0), 11.0, 2.4, 3.2
        )
        _append_sculpted_wing_blade_bm(
            bm_fig, sign, (435.0, sign * 4.8, 234.0), (412.0, sign * 13.5, 244.0), (388.0, sign * 13.0, 234.0), 9.5, 2.0, 2.8
        )
        _append_sculpted_wing_blade_bm(
            bm_fig, sign, (432.0, sign * 4.5, 227.0), (411.0, sign * 11.5, 232.0), (394.0, sign * 10.5, 222.0), 7.8, 1.8, 2.4
        )
        # Outstretched twin sculpted arms cradling brass emblem
        arm_pts = [
            pt_mm_to_m(439.0, sign * 4.5, 241.0),
            pt_mm_to_m(451.0, sign * 3.4, 247.0),
            pt_mm_to_m(461.0, sign * 1.8, 250.5),
        ]
        append_tube_along_points_bm(bm_fig, arm_pts, mm_to_m(2.2), mm_to_m(1.4), segments=8)
    finish_bmesh_object(bm_fig, "Hull_Figurehead", col, mats["Mat_CharredOakTrim"], smooth=True)

    # Burnished brass sea-orb emblem & slender crown diadem held proudly by figurehead
    bmesh.ops.create_icosphere(
        bm_emblem, subdivisions=2, radius=mm_to_m(3.4), matrix=Matrix.Translation(Vector(pt_mm_to_m(464.0, 0.0, 251.5)))
    )
    finish_bmesh_object(bm_emblem, "Hull_FigureheadBrassEmblem", col, mats["Mat_AntiqueBrass"], smooth=True)


def _build_wales_rails_and_channels(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build smooth longitudinal wales/cap-rails and flat-shaded timber shroud channels."""
    pr = spec["principalDimensionsMm"]
    wl_z = float(pr["draft"])
    x_aft = float(pr["xSternpostAft"]) + 4.0
    x_fore = float(pr["xStempostFore"]) - 10.0

    bm_smooth = bmesh.new()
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
            append_tube_along_points_bm(bm_smooth, pts, mm_to_m(0.45 * h_mm), mm_to_m(0.40 * h_mm), segments=8)

    for sign in (1.0, -1.0):
        rail_pts = []
        for i in range(52):
            x = lerp(x_aft - 2.0, x_fore + 4.0, i / 51.0)
            p = hull.params_at_x(x)
            y = max(2.0, p.gunwale_half_beam_mm - 1.5)
            rail_pts.append(pt_mm_to_m(x, sign * y, p.z_sheer_mm + 1.5))
        append_tube_along_points_bm(bm_smooth, rail_pts, mm_to_m(3.2), mm_to_m(2.8), segments=8)

    finish_bmesh_object(bm_smooth, "Hull_WalesAndRails", col, mats["Mat_CharredOakTrim"], smooth=True)

    # Flat-shaded timber shroud chainwales (channels) positioned cleanly above raised gunport lids
    bm_ch = bmesh.new()
    for sg in spec["riggingAndSails"]["shroudGroups"]:
        x0 = float(sg["channelXStartMm"])
        x1 = float(sg["channelXEndMm"])
        xm = 0.5 * (x0 + x1)
        z_below = float(sg.get("channelZBelowSheerMm", 4.0))
        ch_h = float(sg.get("channelThicknessMm", 3.8))
        ch_w = float(sg.get("channelWidthMm", 13.0))
        z0 = hull.params_at_x(x0).z_sheer_mm - z_below
        z1 = hull.params_at_x(x1).z_sheer_mm - z_below
        zm = 0.5 * (z0 + z1)
        pitch = -math.atan2(z1 - z0, x1 - x0)
        y_hull = hull.half_breadth_at(xm, zm)
        ch_len = abs(x1 - x0) + 8.0
        for sign in (1.0, -1.0):
            append_box_bm(
                bm_ch,
                pt_mm_to_m(xm, sign * (y_hull + 0.44 * ch_w), zm),
                (mm_to_m(ch_len), mm_to_m(ch_w), mm_to_m(ch_h)),
                (0.0, pitch, 0.0),
            )
            # Three crisp supporting knees underneath each channel
            for frac in (0.15, 0.50, 0.85):
                xk = lerp(x0, x1, frac)
                zk = lerp(z0, z1, frac) - 0.5 * ch_h - 2.4
                yk = hull.half_breadth_at(xk, zk) + 0.28 * ch_w
                append_box_bm(
                    bm_ch,
                    pt_mm_to_m(xk, sign * yk, zk),
                    (mm_to_m(2.4), mm_to_m(0.55 * ch_w), mm_to_m(4.8)),
                )

    finish_bmesh_object(bm_ch, "Hull_ShroudChannels", col, mats["Mat_CharredOakTrim"], smooth=False)


def _append_naval_gun_carriage_bm(
    bm_car: bmesh.types.BMesh,
    bm_metal: bmesh.types.BMesh,
    x_mm: float,
    y_front: float,
    y_rear: float,
    z_deck: float,
    z_barrel: float,
    sign: float,
) -> None:
    """Append a stepped wooden naval truck gun carriage seated flush on `z_deck`."""
    car_len = max(14.0, y_front - y_rear)
    y_mid = 0.5 * (y_front + y_rear)
    wheel_r = 2.1
    z_axle = z_deck + wheel_r
    cheek_h = max(4.2, (z_barrel + 0.4) - (z_axle + 0.6))

    # Fore & aft wooden axletrees + 4 flat truck wheels touching z_deck
    for y_ax in (y_front - 3.6, y_rear + 3.6):
        append_box_bm(
            bm_car,
            pt_mm_to_m(x_mm, sign * y_ax, z_axle),
            (mm_to_m(11.6), mm_to_m(2.8), mm_to_m(2.4)),
        )
        for dx_w in (-5.0, 5.0):
            p0 = Vector(pt_mm_to_m(x_mm + dx_w - 0.9, sign * y_ax, z_axle))
            p1 = Vector(pt_mm_to_m(x_mm + dx_w + 0.9, sign * y_ax, z_axle))
            append_tapered_cylinder_bm(bm_car, p0, p1, mm_to_m(wheel_r), mm_to_m(wheel_r), segments=10)

    # Carriage bed plate & elevation quoin supporting the breech
    append_box_bm(
        bm_car,
        pt_mm_to_m(x_mm, sign * y_mid, z_axle + 1.8),
        (mm_to_m(6.4), mm_to_m(car_len * 0.86), mm_to_m(1.8)),
    )
    append_box_bm(
        bm_car,
        pt_mm_to_m(x_mm, sign * (y_rear + 4.5), max(z_axle + 3.0, z_barrel - 3.6)),
        (mm_to_m(4.8), mm_to_m(5.5), mm_to_m(2.2)),
    )

    # Twin 3-step wooden carriage cheeks flanking the barrel
    step_specs = (
        (y_front - 0.25 * car_len, 0.50 * car_len, cheek_h),
        (y_front - 0.65 * car_len, 0.30 * car_len, cheek_h * 0.78),
        (y_rear + 0.12 * car_len, 0.24 * car_len, cheek_h * 0.56),
    )
    for dx_c in (-3.4, 3.4):
        for yc, ly, hz in step_specs:
            append_box_bm(
                bm_car,
                pt_mm_to_m(x_mm + dx_c, sign * yc, z_axle + 0.8 + 0.5 * hz),
                (mm_to_m(1.8), mm_to_m(ly), mm_to_m(hz)),
            )

    # Gunmetal trunnions resting in front cheek notches + rear cascabel knob
    y_trun = y_front - 0.25 * car_len
    append_tapered_cylinder_bm(
        bm_metal,
        Vector(pt_mm_to_m(x_mm - 4.6, sign * y_trun, z_barrel - 0.4)),
        Vector(pt_mm_to_m(x_mm + 4.6, sign * y_trun, z_barrel - 0.4)),
        mm_to_m(1.1),
        mm_to_m(1.1),
        segments=8,
    )
    bmesh.ops.create_icosphere(
        bm_metal,
        subdivisions=1,
        radius=mm_to_m(1.6),
        matrix=Matrix.Translation(Vector(pt_mm_to_m(x_mm, sign * (y_rear + 0.4), z_barrel - 0.2))),
    )


def _build_gunports_and_cannons(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build 28 dual-deck gunports, hinged lids, barrels, and stepped upper-deck gun carriages."""
    ordn = spec["decksAndOrdnance"]["ordnance"]
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_weather = decks["DK-02_weather_deck"]
    dk_quarter = decks["DK-04_quarterdeck"]
    qdeck_x_end = float(dk_quarter["xEndMm"])
    pw = float(ordn["portSizeMm"]["width"])
    ph = float(ordn["portSizeMm"]["height"])
    cs = ordn["cannonSpecMm"]

    bm_recess = bmesh.new()
    bm_lids = bmesh.new()
    bm_cannons = bmesh.new()
    bm_hinges = bmesh.new()
    bm_carriages = bmesh.new()

    groups = [
        (False, ordn["lowerDeckPorts"], float(cs["lowerBarrelLength"]), float(cs["lowerBreechDiameter"]), float(cs["lowerMuzzleDiameter"]), float(cs["lowerProtrusion"])),
        (True, ordn["upperDeckPorts"], float(cs["upperBarrelLength"]), float(cs["upperBreechDiameter"]), float(cs["upperMuzzleDiameter"]), float(cs["upperProtrusion"])),
    ]

    for is_upper, ports, b_len, d_breech, d_muzzle, prot in groups:
        for port in ports:
            x_mm = float(port["xMm"])
            z_mm = float(port["zMm"])
            y_hull = hull.half_breadth_at(x_mm, z_mm)
            dk = dk_quarter if x_mm < qdeck_x_end else dk_weather
            for sign in (1.0, -1.0):
                append_box_bm(bm_recess, pt_mm_to_m(x_mm, sign * (y_hull - 1.2), z_mm), (mm_to_m(pw), mm_to_m(6.0), mm_to_m(ph)))
                frame_t = 2.0
                for dz_s in (-0.5 * ph - 0.5 * frame_t, 0.5 * ph + 0.5 * frame_t):
                    append_box_bm(
                        bm_lids,
                        pt_mm_to_m(x_mm, sign * (y_hull + 0.8), z_mm + dz_s),
                        (mm_to_m(pw + 2.0 * frame_t), mm_to_m(3.0), mm_to_m(frame_t)),
                    )
                lid_y = y_hull + 0.55 * ph
                lid_z = z_mm + 0.5 * ph + 2.8
                lid_tilt = sign * math.radians(15.0)
                append_box_bm(
                    bm_lids,
                    pt_mm_to_m(x_mm, sign * lid_y, lid_z),
                    (mm_to_m(pw + 1.0), mm_to_m(ph * 0.90), mm_to_m(2.2)),
                    (lid_tilt, 0.0, 0.0),
                )
                for dx_h in (-0.28 * pw, 0.28 * pw):
                    append_box_bm(
                        bm_hinges,
                        pt_mm_to_m(x_mm + dx_h, sign * (y_hull + 0.42 * ph), lid_z + 1.3),
                        (mm_to_m(1.8), mm_to_m(ph * 0.62), mm_to_m(0.9)),
                        (lid_tilt, 0.0, 0.0),
                    )

                y_out = y_hull + prot
                y_in = y_out - b_len
                z_bar_in = z_mm - 0.9
                z_bar_out = z_mm - 0.4
                append_tapered_cylinder_bm(
                    bm_cannons,
                    Vector(pt_mm_to_m(x_mm, sign * y_in, z_bar_in)),
                    Vector(pt_mm_to_m(x_mm, sign * y_out, z_bar_out)),
                    mm_to_m(0.5 * d_breech),
                    mm_to_m(0.5 * d_muzzle),
                    segments=12,
                )
                append_tapered_cylinder_bm(
                    bm_cannons,
                    Vector(pt_mm_to_m(x_mm, sign * (y_out - 3.0), z_bar_out - 0.05)),
                    Vector(pt_mm_to_m(x_mm, sign * (y_out - 0.4), z_bar_out)),
                    mm_to_m(0.60 * d_muzzle),
                    mm_to_m(0.62 * d_muzzle),
                    segments=12,
                )

                if is_upper:
                    y_front = y_hull - 4.0
                    y_rear = y_in - 1.2
                    y_mid = 0.5 * (y_front + y_rear)
                    hb_deck = max(8.0, hull.half_breadth_at(x_mm, deck_z_at_mm(dk, x_mm, 0.0, 90.0)) - 3.8)
                    z_dk = deck_z_at_mm(dk, x_mm, sign * y_mid, hb_deck)
                    _append_naval_gun_carriage_bm(bm_carriages, bm_cannons, x_mm, y_front, y_rear, z_dk, z_bar_in, sign)

    finish_bmesh_object(bm_recess, "Hull_GunportRecesses", col, mats["Mat_DarkRecess"], smooth=False)
    finish_bmesh_object(bm_lids, "Hull_GunportLids", col, mats["Mat_CharredOakTrim"], smooth=False)
    finish_bmesh_object(bm_hinges, "Hull_GunportBrassHinges", col, mats["Mat_AntiqueBrass"], smooth=False)
    finish_bmesh_object(bm_carriages, "Hull_UpperGunCarriages", col, mats["Mat_SparWood"], smooth=False)
    finish_bmesh_object(bm_cannons, "Hull_Cannons28", col, mats["Mat_CannonMetal"], smooth=True)


def build_hull_macro(spec: dict[str, Any], hull: HullLines, mats: dict[str, bpy.types.Material]) -> bpy.types.Collection:
    """Build the complete macro hull collection from SSOT."""
    col = ensure_collection("Hull")
    _build_lofted_hull_shell(hull, col, mats["Mat_CharredOak"])
    _build_keel_stem_rudder(spec, hull, col, mats)
    _build_headrails_and_figurehead(hull, col, mats)
    _build_wales_rails_and_channels(spec, hull, col, mats)
    _build_gunports_and_cannons(spec, hull, col, mats)
    return col
