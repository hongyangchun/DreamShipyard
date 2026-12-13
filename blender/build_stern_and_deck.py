"""
Towering Raked Stern Castle, 3 Antique-Brass Stern Lanterns, Quarter Galleries,
Cambered Decks, Deck Furniture, Anchors, and Museum Display Cradle builder.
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
from ship_spec import deck_z_at_mm, lerp, mm_to_m, pt_mm_to_m


def _transom_x_at_z(stn: dict[str, Any], z_mm: float) -> float:
    """Evaluate raked stern transom longitudinal X (mm) at elevation `z_mm`."""
    z0 = float(stn["transomBaseZMm"])
    z1 = float(stn["transomTopZMm"])
    t = (z_mm - z0) / max(1e-6, z1 - z0)
    return lerp(float(stn["transomBaseXMm"]), float(stn["transomTopXMm"]), t)


def _transom_half_w_at_z(stn: dict[str, Any], z_mm: float) -> float:
    """Evaluate raked stern transom half-width (mm) at elevation `z_mm`."""
    z0 = float(stn["transomBaseZMm"])
    z1 = float(stn["transomTopZMm"])
    t = (z_mm - z0) / max(1e-6, z1 - z0)
    return lerp(float(stn["transomBottomHalfWidthMm"]), float(stn["transomTopHalfWidthMm"]), t)


def _build_stern_castle(
    spec: dict[str, Any],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build raked transom wall, 2-tier leaded gallery windows, quarter galleries, and taffrail."""
    stn = spec["sternCastle"]
    z0 = float(stn["transomBaseZMm"])
    z1 = float(stn["transomTopZMm"])
    rake_rad = math.radians(float(stn["rakeAngleDeg"]))

    # 1. Raked stern transom bulkhead closing aft hull cleanly
    bm_wall = bmesh.new()
    nz_steps = 10
    ny_steps = 8
    grid_aft: list[list[bmesh.types.BMVert]] = []
    grid_fwd: list[list[bmesh.types.BMVert]] = []
    thick = 9.0
    for iz in range(nz_steps):
        tz = iz / (nz_steps - 1)
        z = lerp(z0 - 10.0, z1, tz)
        x_aft = _transom_x_at_z(stn, z)
        hw = _transom_half_w_at_z(stn, z)
        row_a, row_f = [], []
        for iy in range(ny_steps):
            ty = -1.0 + 2.0 * (iy / (ny_steps - 1))
            y = ty * hw
            # Subtle outward stern camber curve (convex aft at centerline)
            x_curve = x_aft - 5.5 * (1.0 - ty * ty)
            row_a.append(bm_wall.verts.new(pt_mm_to_m(x_curve, y, z)))
            row_f.append(bm_wall.verts.new(pt_mm_to_m(x_curve + thick, y, z)))
        grid_aft.append(row_a)
        grid_fwd.append(row_f)

    for iz in range(nz_steps - 1):
        for iy in range(ny_steps - 1):
            bm_wall.faces.new((grid_aft[iz][iy], grid_aft[iz + 1][iy], grid_aft[iz + 1][iy + 1], grid_aft[iz][iy + 1]))
            bm_wall.faces.new((grid_fwd[iz][iy], grid_fwd[iz][iy + 1], grid_fwd[iz + 1][iy + 1], grid_fwd[iz + 1][iy]))
    for iy in range(ny_steps - 1):
        bm_wall.faces.new((grid_aft[-1][iy], grid_fwd[-1][iy], grid_fwd[-1][iy + 1], grid_aft[-1][iy + 1]))
        bm_wall.faces.new((grid_aft[0][iy], grid_aft[0][iy + 1], grid_fwd[0][iy + 1], grid_fwd[0][iy]))
    for iz in range(nz_steps - 1):
        bm_wall.faces.new((grid_aft[iz][0], grid_fwd[iz][0], grid_fwd[iz + 1][0], grid_aft[iz + 1][0]))
        bm_wall.faces.new((grid_aft[iz][-1], grid_aft[iz + 1][-1], grid_fwd[iz + 1][-1], grid_fwd[iz][-1]))

    # Ornate arched taffrail crown along top of stern castle
    arch_pts = []
    for k in range(17):
        ty = -1.0 + 2.0 * (k / 16.0)
        y = ty * (float(stn["transomTopHalfWidthMm"]) + 4.0)
        arch_z = z1 + 11.0 * math.cos(0.5 * math.pi * ty)
        arch_x = _transom_x_at_z(stn, arch_z) - 6.0 * (1.0 - ty * ty)
        arch_pts.append(pt_mm_to_m(arch_x, y, arch_z))
    append_tube_along_points_bm(bm_wall, arch_pts, mm_to_m(4.2), mm_to_m(4.2), segments=10)

    # Molded horizontal stern balcony ledges & carved vertical pilasters
    for z_ledge in (156.0, 198.0, 246.0):
        hw = _transom_half_w_at_z(stn, z_ledge) + 4.5
        ledge_pts = [
            pt_mm_to_m(_transom_x_at_z(stn, z_ledge) - 7.5 * (1.0 - (s / 8.0) ** 2) - 2.5, (s / 8.0) * hw, z_ledge)
            for s in range(-8, 9)
        ]
        append_tube_along_points_bm(bm_wall, ledge_pts, mm_to_m(3.0), mm_to_m(3.0), segments=8)
    finish_bmesh_object(bm_wall, "Stern_RakedTransom", col, mats["Mat_CharredOak"], smooth=True)

    # 2. Two tiers of leaded-glass gallery windows + brass/oak mullions
    bm_glass = bmesh.new()
    bm_mullion = bmesh.new()
    for tier in stn["galleryTiers"]:
        zc = float(tier["zCenterMm"])
        wh = float(tier["windowHeightMm"])
        n_win = int(tier["windowCount"])
        hw = _transom_half_w_at_z(stn, zc) * 0.84
        pane_w = (2.0 * hw) / n_win
        for i in range(n_win):
            yc = -hw + (i + 0.5) * pane_w
            ty = yc / max(1.0, hw)
            xc = _transom_x_at_z(stn, zc) - 6.0 * (1.0 - ty * ty) - 1.2
            # Warm candlelit leaded glass pane
            append_box_bm(
                bm_glass,
                pt_mm_to_m(xc, yc, zc),
                (mm_to_m(2.4), mm_to_m(pane_w * 0.78), mm_to_m(wh)),
                (0.0, -rake_rad, 0.0),
            )
            # Brass gothic vertical & horizontal window muntins
            for dy in (-0.39 * pane_w, 0.0, 0.39 * pane_w):
                append_box_bm(
                    bm_mullion,
                    pt_mm_to_m(xc - 1.2, yc + dy, zc),
                    (mm_to_m(2.0), mm_to_m(1.5), mm_to_m(wh + 3.0)),
                    (0.0, -rake_rad, 0.0),
                )
            for dz in (-0.5 * wh, 0.0, 0.5 * wh):
                append_box_bm(
                    bm_mullion,
                    pt_mm_to_m(xc - 1.2, yc, zc + dz),
                    (mm_to_m(2.2), mm_to_m(pane_w * 0.88), mm_to_m(1.6)),
                    (0.0, -rake_rad, 0.0),
                )

    # 3. Sculpted Curved Quarter Gallery Turrets with ogee cupolas, molded cornices & mullioned windows
    qg = stn["quarterGalleries"]
    x_qg0, x_qg1 = float(qg["xStartMm"]), float(qg["xEndMm"])
    z_qg0, z_qg1 = float(qg["zBottomMm"]), float(qg["zTopMm"])
    cup_h = float(qg["cupolaHeightMm"])

    bm_qg = bmesh.new()
    for sign in (1.0, -1.0):
        xm = 0.5 * (x_qg0 + x_qg1)
        x_rad = 0.48 * abs(x_qg1 - x_qg0)
        y_hull = 53.0
        # Curved bay-window semi-elliptical turret nestled into aft quarter hull
        append_tapered_cylinder_bm(
            bm_qg,
            Vector(pt_mm_to_m(xm + 2.0, sign * (y_hull + 1.0), z_qg0)),
            Vector(pt_mm_to_m(xm - 6.0, sign * (y_hull - 4.0), z_qg1)),
            mm_to_m(x_rad * 0.72),
            mm_to_m(x_rad * 0.62),
            segments=10,
        )
        # Molded horizontal cornice bands wrapping the quarter gallery turret
        for z_band, r_fac in ((z_qg0 + 4.0, 0.78), (0.5 * (z_qg0 + z_qg1), 0.74), (z_qg1 - 2.0, 0.70)):
            tb = (z_band - z_qg0) / max(1.0, z_qg1 - z_qg0)
            xb = lerp(xm + 2.0, xm - 6.0, tb)
            yb = lerp(y_hull + 1.0, y_hull - 4.0, tb)
            append_tapered_cylinder_bm(
                bm_qg,
                Vector(pt_mm_to_m(xb, sign * yb, z_band - 2.2)),
                Vector(pt_mm_to_m(xb, sign * yb, z_band + 2.2)),
                mm_to_m(x_rad * r_fac),
                mm_to_m(x_rad * r_fac),
                segments=10,
            )
        # Sculpted ribbed ogee cupola roof & tapered lower drop finial
        p_cup0 = Vector(pt_mm_to_m(xm - 6.0, sign * (y_hull - 4.0), z_qg1))
        p_cup1 = Vector(pt_mm_to_m(xm - 10.0, sign * (y_hull - 7.0), z_qg1 + cup_h))
        append_tapered_cylinder_bm(bm_qg, p_cup0, p_cup1, mm_to_m(x_rad * 0.62), mm_to_m(3.2), segments=10)
        p_drop0 = Vector(pt_mm_to_m(xm + 2.0, sign * (y_hull + 1.0), z_qg0))
        p_drop1 = Vector(pt_mm_to_m(xm + 10.0, sign * (y_hull - 6.0), z_qg0 - 26.0))
        append_tapered_cylinder_bm(bm_qg, p_drop0, p_drop1, mm_to_m(x_rad * 0.62), mm_to_m(2.5), segments=10)

        # Curved side bay windows (2 tiers x 3 panes) with brass mullions matching stern transom
        for z_w in (188.0, 226.0):
            tw = (z_w - z_qg0) / max(1.0, z_qg1 - z_qg0)
            xc_t = lerp(xm + 2.0, xm - 6.0, tw)
            yc_t = lerp(y_hull + 1.0, y_hull - 4.0, tw)
            rad_t = lerp(x_rad * 0.72, x_rad * 0.62, tw)
            for ang_deg in (-36.0, 0.0, 36.0):
                ang = math.radians(ang_deg)
                wx = xc_t + rad_t * math.sin(ang)
                wy = yc_t + rad_t * math.cos(ang) + 0.5
                yaw = sign * (-ang)
                append_box_bm(
                    bm_glass,
                    pt_mm_to_m(wx, sign * wy, z_w),
                    (mm_to_m(11.5), mm_to_m(2.2), mm_to_m(21.0)),
                    (0.0, 0.0, yaw),
                )
                for dx_m in (-5.6, 0.0, 5.6):
                    append_box_bm(
                        bm_mullion,
                        pt_mm_to_m(wx + dx_m * math.cos(ang), sign * (wy + 1.0), z_w),
                        (mm_to_m(1.5), mm_to_m(1.6), mm_to_m(22.5)),
                        (0.0, 0.0, yaw),
                    )
                for dz_m in (-10.5, 0.0, 10.5):
                    append_box_bm(
                        bm_mullion,
                        pt_mm_to_m(wx, sign * (wy + 1.0), z_w + dz_m),
                        (mm_to_m(12.2), mm_to_m(1.6), mm_to_m(1.5)),
                        (0.0, 0.0, yaw),
                    )

    finish_bmesh_object(bm_qg, "Stern_QuarterGalleries", col, mats["Mat_CharredOakTrim"], smooth=True)
    finish_bmesh_object(bm_glass, "Stern_GalleryWindowsGlow", col, mats["Mat_GalleryGlow"], smooth=False)
    finish_bmesh_object(bm_mullion, "Stern_GalleryBrassMullions", col, mats["Mat_AntiqueBrass"], smooth=False)


def _build_three_stern_lanterns(
    spec: dict[str, Any],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build the 3 iconic hexagonal antique-brass stern lanterns with warm candlelit cores."""
    bm_brass = bmesh.new()
    bm_glow = bmesh.new()

    for lan in spec["sternCastle"]["lanterns"]:
        lx = float(lan["xMm"])
        ly = float(lan["yMm"])
        zb = float(lan["zBaseMm"])
        h = float(lan["heightMm"])
        r = float(lan["radiusMm"])
        sides = int(lan["sides"])

        # Curved wrought-brass mounting bracket into taffrail
        bracket_pts = [
            pt_mm_to_m(lx + 15.0, ly, zb - 10.0),
            pt_mm_to_m(lx + 7.0, ly, zb - 7.0),
            pt_mm_to_m(lx, ly, zb - 2.0),
        ]
        append_tube_along_points_bm(bm_brass, bracket_pts, mm_to_m(2.2), mm_to_m(1.8), segments=8)

        # Hexagonal stepped brass base pedestal
        append_tapered_cylinder_bm(
            bm_brass,
            Vector(pt_mm_to_m(lx, ly, zb - 3.0)),
            Vector(pt_mm_to_m(lx, ly, zb + 0.16 * h)),
            mm_to_m(0.55 * r),
            mm_to_m(0.92 * r),
            segments=sides,
        )
        # Warm glowing hexagonal glass chamber
        z_gl0 = zb + 0.16 * h
        z_gl1 = zb + 0.70 * h
        append_tapered_cylinder_bm(
            bm_glow,
            Vector(pt_mm_to_m(lx, ly, z_gl0)),
            Vector(pt_mm_to_m(lx, ly, z_gl1)),
            mm_to_m(0.78 * r),
            mm_to_m(0.95 * r),
            segments=sides,
        )
        # 6 corner vertical brass frame ribs around glass panes
        for s in range(sides):
            ang = (2.0 * math.pi * s) / sides
            p0 = Vector(pt_mm_to_m(lx + 0.88 * r * math.cos(ang), ly + 0.88 * r * math.sin(ang), z_gl0))
            p1 = Vector(pt_mm_to_m(lx + 1.04 * r * math.cos(ang), ly + 1.04 * r * math.sin(ang), z_gl1))
            append_tapered_cylinder_bm(bm_brass, p0, p1, mm_to_m(0.85), mm_to_m(0.95), segments=6)

        # Domed hexagonal cupola roof & finial spire
        z_cap = zb + 0.88 * h
        append_tapered_cylinder_bm(
            bm_brass,
            Vector(pt_mm_to_m(lx, ly, z_gl1)),
            Vector(pt_mm_to_m(lx, ly, z_cap)),
            mm_to_m(1.12 * r),
            mm_to_m(0.45 * r),
            segments=sides,
        )
        append_tapered_cylinder_bm(
            bm_brass,
            Vector(pt_mm_to_m(lx, ly, z_cap)),
            Vector(pt_mm_to_m(lx, ly, zb + h)),
            mm_to_m(0.32 * r),
            mm_to_m(0.4),
            segments=sides,
        )

    finish_bmesh_object(bm_brass, "Stern_LanternsBrassFrames", col, mats["Mat_AntiqueBrass"], smooth=False)
    finish_bmesh_object(bm_glow, "Stern_LanternsAmberGlow", col, mats["Mat_LanternGlow"], smooth=False)


def _build_cambered_decks(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build cambered teak weather, forecastle, quarterdeck, and poop decks + break bulkheads."""
    visible_decks = [d for d in spec["decksAndOrdnance"]["decks"] if d["id"] != "DK-01_lower_gundeck"]
    nx = 26
    ny = 12
    inset_mm = 3.8

    for dk in visible_decks:
        x0, x1 = float(dk["xStartMm"]), float(dk["xEndMm"])
        verts: list[tuple[float, float, float]] = []
        faces: list[tuple[int, ...]] = []
        grid: list[list[int]] = []
        for ix in range(nx):
            x = lerp(x0, x1, ix / (nx - 1))
            z_center = deck_z_at_mm(dk, x, 0.0, 90.0)
            hb = max(4.0, hull.half_breadth_at(x, z_center) - inset_mm)
            row: list[int] = []
            for iy in range(ny):
                ty = -1.0 + 2.0 * (iy / (ny - 1))
                y = ty * hb
                z = deck_z_at_mm(dk, x, y, hb)
                row.append(len(verts))
                verts.append(pt_mm_to_m(x, y, z))
            grid.append(row)
        for ix in range(nx - 1):
            for iy in range(ny - 1):
                faces.append((grid[ix][iy], grid[ix + 1][iy], grid[ix + 1][iy + 1], grid[ix][iy + 1]))
        create_mesh_object(f"Deck_{dk['id']}", verts, faces, col, mats["Mat_DeckPlank"], smooth=True)

    # Transverse decorative break bulkheads & stair railings at Forecastle, Quarterdeck, Poop breaks
    bm_breaks = bmesh.new()
    breaks = [
        (175.0, 152.0, 182.0),
        (-85.0, 150.0, 174.0),
        (-225.0, 186.0, 222.0),
    ]
    for bx, zb, zt in breaks:
        hb = max(12.0, hull.half_breadth_at(bx, 0.5 * (zb + zt)) - 4.0)
        append_box_bm(bm_breaks, pt_mm_to_m(bx, 0.0, 0.5 * (zb + zt)), (mm_to_m(5.0), mm_to_m(2.0 * hb), mm_to_m(zt - zb)))
        # Top balustrade handrail across deck break
        append_box_bm(bm_breaks, pt_mm_to_m(bx, 0.0, zt + 11.0), (mm_to_m(3.5), mm_to_m(2.0 * hb), mm_to_m(2.8)))
        for k in range(-5, 6):
            append_box_bm(bm_breaks, pt_mm_to_m(bx, k * (hb / 5.5), zt + 5.5), (mm_to_m(2.2), mm_to_m(2.2), mm_to_m(11.0)))
    finish_bmesh_object(bm_breaks, "Deck_BreakBulkheadsAndRails", col, mats["Mat_CharredOakTrim"], smooth=False)


def _build_deck_furniture_and_anchors(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build cargo hatch gratings, ship's helm wheel, capstan, catheads, and bower anchors."""
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_w = decks["DK-02_weather_deck"]
    dk_q = decks["DK-04_quarterdeck"]

    bm_wood = bmesh.new()
    bm_brass = bmesh.new()
    bm_iron = bmesh.new()

    # Main & fore cargo hatch coamings + slatted gratings on waist weather deck
    for hx, h_len, h_wid in ((92.0, 56.0, 46.0), (-42.0, 42.0, 38.0)):
        hz = deck_z_at_mm(dk_w, hx)
        append_box_bm(bm_wood, pt_mm_to_m(hx, 0.0, hz + 3.0), (mm_to_m(h_len), mm_to_m(h_wid), mm_to_m(6.0)))
        for s in range(-3, 4):
            append_box_bm(
                bm_wood,
                pt_mm_to_m(hx + s * (h_len / 7.5), 0.0, hz + 6.4),
                (mm_to_m(2.0), mm_to_m(h_wid - 6.0), mm_to_m(1.6)),
            )

    # Timber capstan on forward quarterdeck
    cx = -128.0
    cz = deck_z_at_mm(dk_q, cx)
    append_tapered_cylinder_bm(bm_wood, Vector(pt_mm_to_m(cx, 0.0, cz)), Vector(pt_mm_to_m(cx, 0.0, cz + 18.0)), mm_to_m(10.0), mm_to_m(7.2), segments=10)
    append_tapered_cylinder_bm(bm_wood, Vector(pt_mm_to_m(cx, 0.0, cz + 18.0)), Vector(pt_mm_to_m(cx, 0.0, cz + 23.0)), mm_to_m(10.5), mm_to_m(9.5), segments=10)

    # Iconic Ship's Helm Wheel & Binnacle on Quarterdeck (X = -200)
    wx = -182.0
    wz = deck_z_at_mm(dk_q, wx)
    # Helm pedestal & drum
    append_box_bm(bm_wood, pt_mm_to_m(wx - 4.0, 0.0, wz + 11.0), (mm_to_m(14.0), mm_to_m(10.0), mm_to_m(22.0)))
    # Wheel rim (12-segment octagon ring) + 8 spokes + brass hub
    wheel_r = 14.5
    wheel_cz = wz + 22.0
    ring_pts = [
        pt_mm_to_m(wx + 5.0, wheel_r * math.cos(2.0 * math.pi * k / 16.0), wheel_cz + wheel_r * math.sin(2.0 * math.pi * k / 16.0))
        for k in range(17)
    ]
    append_tube_along_points_bm(bm_wood, ring_pts, mm_to_m(1.5), mm_to_m(1.5), segments=8, cap_ends=False)
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        p_out = Vector(pt_mm_to_m(wx + 5.0, (wheel_r + 3.2) * math.cos(ang), wheel_cz + (wheel_r + 3.2) * math.sin(ang)))
        append_tapered_cylinder_bm(bm_wood, Vector(pt_mm_to_m(wx + 5.0, 0.0, wheel_cz)), p_out, mm_to_m(1.1), mm_to_m(0.8), segments=6)
    bmesh.ops.create_icosphere(bm_brass, subdivisions=2, radius=mm_to_m(2.6), matrix=Matrix.Translation(Vector(pt_mm_to_m(wx + 5.5, 0.0, wheel_cz))))

    # Ship's belfry & gleaming brass bell at forecastle break (X = +172)
    bz = deck_z_at_mm(decks["DK-03_forecastle"], 176.0)
    for sy in (-7.0, 7.0):
        append_box_bm(bm_wood, pt_mm_to_m(176.0, sy, bz + 9.0), (mm_to_m(3.0), mm_to_m(3.0), mm_to_m(18.0)))
    append_box_bm(bm_wood, pt_mm_to_m(176.0, 0.0, bz + 19.0), (mm_to_m(7.0), mm_to_m(20.0), mm_to_m(3.2)))
    append_tapered_cylinder_bm(bm_brass, Vector(pt_mm_to_m(176.0, 0.0, bz + 16.0)), Vector(pt_mm_to_m(176.0, 0.0, bz + 10.0)), mm_to_m(1.8), mm_to_m(4.2), segments=10)

    # Catheads & Forged Bower Anchors lashed port & starboard at bow
    for sign in (1.0, -1.0):
        y_bow = hull.half_breadth_at(310.0, 210.0)
        cat_p0 = Vector(pt_mm_to_m(305.0, sign * (y_bow - 6.0), 210.0))
        cat_p1 = Vector(pt_mm_to_m(326.0, sign * (y_bow + 22.0), 214.0))
        append_tapered_cylinder_bm(bm_wood, cat_p0, cat_p1, mm_to_m(3.4), mm_to_m(3.0), segments=6)

        # Forged iron anchor hanging cleanly along bow cheek
        ax, ay, az = 315.0, sign * (y_bow + 10.5), 192.0
        # Anchor shank
        append_tapered_cylinder_bm(
            bm_iron,
            Vector(pt_mm_to_m(ax + 6.0, ay, az + 14.0)),
            Vector(pt_mm_to_m(ax - 16.0, ay, az - 24.0)),
            mm_to_m(1.6),
            mm_to_m(2.2),
            segments=8,
        )
        # Wooden anchor stock perpendicular to shank
        append_box_bm(
            bm_wood,
            pt_mm_to_m(ax + 5.0, ay, az + 12.0),
            (mm_to_m(3.6), mm_to_m(32.0), mm_to_m(3.8)),
            (0.0, math.radians(24.0), 0.0),
        )
        # Curved iron anchor arms & flukes
        arm_pts = [
            pt_mm_to_m(ax - 3.0, ay, az - 14.0),
            pt_mm_to_m(ax - 12.0, ay, az - 23.0),
            pt_mm_to_m(ax - 16.0, ay, az - 24.0),
            pt_mm_to_m(ax - 24.0, ay, az - 19.0),
            pt_mm_to_m(ax - 29.0, ay, az - 9.0),
        ]
        append_tube_along_points_bm(bm_iron, arm_pts, mm_to_m(1.8), mm_to_m(1.8), segments=6)

    finish_bmesh_object(bm_wood, "Deck_FurnitureAndCatheads", col, mats["Mat_CharredOakTrim"], smooth=True)
    finish_bmesh_object(bm_brass, "Deck_BrassFittings", col, mats["Mat_AntiqueBrass"], smooth=True)
    finish_bmesh_object(bm_iron, "Deck_BowerAnchors", col, mats["Mat_CannonMetal"], smooth=True)


def _build_display_cradle(
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Collection:
    """Build museum dark-walnut plinth & contoured hull cradles in separate DisplayCradle collection."""
    col = ensure_collection("DisplayCradle")
    bm = bmesh.new()
    # Stepped beveled plinth sitting cleanly below Z = 0.0 (so ship keel rests at exact Z = 0.0)
    append_box_bm(bm, pt_mm_to_m(0.0, 0.0, -40.0), (mm_to_m(540.0), mm_to_m(175.0), mm_to_m(16.0)))
    append_box_bm(bm, pt_mm_to_m(0.0, 0.0, -29.0), (mm_to_m(512.0), mm_to_m(152.0), mm_to_m(8.0)))

    # Two contoured wooden hull cradle stanchions gripping keel at X = +160 and X = -160
    for cx in (-155.0, 155.0):
        # Center keel pedestal up to Z = 0.0
        append_box_bm(bm, pt_mm_to_m(cx, 0.0, -12.5), (mm_to_m(14.0), mm_to_m(26.0), mm_to_m(25.0)))
        # Flanking bilge support arms curving gently under bilge
        for sign in (1.0, -1.0):
            y_bilge = hull.half_breadth_at(cx, 32.0) * 0.72
            arm = [
                pt_mm_to_m(cx, sign * 6.0, -6.0),
                pt_mm_to_m(cx, sign * (0.55 * y_bilge), 8.0),
                pt_mm_to_m(cx, sign * y_bilge, 26.0),
            ]
            append_tube_along_points_bm(bm, arm, mm_to_m(5.5), mm_to_m(4.0), segments=8)

    finish_bmesh_object(bm, "Cradle_WalnutPlinth", col, mats["Mat_Cradle"], smooth=False)

    # Gleaming brass museum nameplate on starboard front of plinth
    bm_plate = bmesh.new()
    append_box_bm(bm_plate, pt_mm_to_m(0.0, -88.5, -39.5), (mm_to_m(145.0), mm_to_m(2.5), mm_to_m(11.0)))
    append_box_bm(bm_plate, pt_mm_to_m(0.0, 88.5, -39.5), (mm_to_m(145.0), mm_to_m(2.5), mm_to_m(11.0)))
    finish_bmesh_object(bm_plate, "Cradle_BrassNameplate", col, mats["Mat_AntiqueBrass"], smooth=False)
    return col


def build_stern_and_deck(
    spec: dict[str, Any],
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Collection, bpy.types.Collection]:
    """Build the SternAndDeck and DisplayCradle collections from SSOT."""
    col = ensure_collection("SternAndDeck")
    _build_stern_castle(spec, col, mats)
    _build_three_stern_lanterns(spec, col, mats)
    _build_cambered_decks(spec, hull, col, mats)
    _build_deck_furniture_and_anchors(spec, hull, col, mats)
    cradle_col = _build_display_cradle(hull, mats)
    return (col, cradle_col)
