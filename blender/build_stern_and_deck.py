"""
Towering Raked Stern Castle, 3 Antique-Brass Stern Lanterns, Hull-Contoured Quarter
Galleries, Cambered Decks with Mast Partner Collars, Deck Furniture, Anchors, and
Hull-Contoured Museum Display Cradle builder.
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
from ship_spec import deck_z_at_mm, lerp, mast_center_x_mm, mm_to_m, pt_mm_to_m


def _transom_x_at_z(stn: dict[str, Any], z_mm: float) -> float:
    """Evaluate raked stern transom longitudinal X (mm) at elevation `z_mm`."""
    z0 = float(stn["transomBaseZMm"])
    z1 = float(stn["transomTopZMm"])
    t = (z_mm - z0) / max(1e-6, z1 - z0)
    return lerp(float(stn["transomBaseXMm"]), float(stn["transomTopXMm"]), t)


def _transom_half_w_at_z(hull: HullLines, z_mm: float) -> float:
    """Evaluate flush aft hull/transom half-width (mm) directly from `HullLines` at `xSternpostAft`."""
    return max(3.6, hull.half_breadth_at(hull.x_stern_aft, z_mm))


def _append_closed_grid_slab_bm(
    bm: bmesh.types.BMesh,
    grid_a: list[list[tuple[float, float, float]]],
    grid_b: list[list[tuple[float, float, float]]],
) -> None:
    """Create a watertight manifold solid connecting two matching (nu x nv) grids in meters."""
    nu = len(grid_a)
    nv = len(grid_a[0])
    va = [[bm.verts.new(pt) for pt in row] for row in grid_a]
    vb = [[bm.verts.new(pt) for pt in row] for row in grid_b]

    for i in range(nu - 1):
        for j in range(nv - 1):
            bm.faces.new((va[i][j], va[i + 1][j], va[i + 1][j + 1], va[i][j + 1]))
            bm.faces.new((vb[i][j], vb[i][j + 1], vb[i + 1][j + 1], vb[i + 1][j]))
    for j in range(nv - 1):
        bm.faces.new((va[-1][j], vb[-1][j], vb[-1][j + 1], va[-1][j + 1]))
        bm.faces.new((va[0][j], va[0][j + 1], vb[0][j + 1], vb[0][j]))
    for i in range(nu - 1):
        bm.faces.new((va[i][0], vb[i][0], vb[i + 1][0], va[i + 1][0]))
        bm.faces.new((va[i][-1], va[i + 1][-1], vb[i + 1][-1], vb[i][-1]))


def _build_stern_castle(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build flush raked transom wall, 2-tier leaded gallery windows, and contoured quarter galleries."""
    stn = spec["sternCastle"]
    z0 = float(stn["transomBaseZMm"])
    z1 = float(stn["transomTopZMm"])
    rake_rad = math.radians(float(stn["rakeAngleDeg"]))
    x_fwd_base = hull.x_stern_aft + 5.0

    # 1. Flush raked stern counter & transom closing seamlessly into Hull_LoftedShell (0/0/0 manifold)
    bm_wall = bmesh.new()
    nz_steps = 12
    ny_steps = 10
    grid_aft: list[list[tuple[float, float, float]]] = []
    grid_fwd: list[list[tuple[float, float, float]]] = []
    for iz in range(nz_steps):
        tz = iz / (nz_steps - 1)
        z = lerp(z0, z1, tz)
        x_aft = _transom_x_at_z(stn, z)
        hw_hull = _transom_half_w_at_z(hull, z)
        hw_aft = max(3.6, hw_hull * lerp(1.0, 0.98, tz))
        hw_fwd = max(3.4, hull.half_breadth_at(x_fwd_base, z) - 0.6)
        row_a, row_f = [], []
        for iy in range(ny_steps):
            ty = -1.0 + 2.0 * (iy / (ny_steps - 1))
            # Subtle convex stern camber along centerline
            x_curve = x_aft - 4.2 * (1.0 - ty * ty) * (0.25 + 0.75 * tz)
            row_a.append(pt_mm_to_m(x_curve, ty * hw_aft, z))
            row_f.append(pt_mm_to_m(x_fwd_base, ty * hw_fwd, z))
        grid_aft.append(row_a)
        grid_fwd.append(row_f)
    _append_closed_grid_slab_bm(bm_wall, grid_aft, grid_fwd)

    # Ornate arched taffrail crown along top of stern castle
    hw_top = _transom_half_w_at_z(hull, z1)
    arch_pts = []
    for k in range(17):
        ty = -1.0 + 2.0 * (k / 16.0)
        y = ty * (hw_top + 2.8)
        arch_z = z1 + 10.0 * math.cos(0.5 * math.pi * ty)
        arch_x = _transom_x_at_z(stn, arch_z) - 4.6 * (1.0 - ty * ty)
        arch_pts.append(pt_mm_to_m(arch_x, y, arch_z))
    append_tube_along_points_bm(bm_wall, arch_pts, mm_to_m(3.8), mm_to_m(3.8), segments=10)

    # Molded horizontal stern balcony ledges flush with transom curvature
    for z_ledge in (158.0, 198.0, 246.0):
        hw_l = _transom_half_w_at_z(hull, z_ledge) + 2.8
        tz_l = (z_ledge - z0) / max(1.0, z1 - z0)
        ledge_pts = [
            pt_mm_to_m(
                _transom_x_at_z(stn, z_ledge) - 4.8 * (1.0 - (s / 8.0) ** 2) * (0.25 + 0.75 * tz_l) - 1.8,
                (s / 8.0) * hw_l,
                z_ledge,
            )
            for s in range(-8, 9)
        ]
        append_tube_along_points_bm(bm_wall, ledge_pts, mm_to_m(2.6), mm_to_m(2.6), segments=8)
    finish_bmesh_object(bm_wall, "Stern_RakedTransom", col, mats["Mat_CharredOak"], smooth=True)

    # 2. Two tiers of leaded-glass stern gallery windows + brass mullions
    bm_glass = bmesh.new()
    bm_mullion = bmesh.new()
    for tier in stn["galleryTiers"]:
        zc = float(tier["zCenterMm"])
        wh = float(tier["windowHeightMm"])
        n_win = int(tier["windowCount"])
        tz_c = (zc - z0) / max(1.0, z1 - z0)
        hw = _transom_half_w_at_z(hull, zc) * 0.80
        pane_w = (2.0 * hw) / n_win
        for i in range(n_win):
            yc = -hw + (i + 0.5) * pane_w
            ty = yc / max(1.0, hw)
            xc = _transom_x_at_z(stn, zc) - 4.4 * (1.0 - ty * ty) * (0.25 + 0.75 * tz_c) - 1.1
            append_box_bm(
                bm_glass,
                pt_mm_to_m(xc, yc, zc),
                (mm_to_m(2.2), mm_to_m(pane_w * 0.78), mm_to_m(wh)),
                (0.0, -rake_rad, 0.0),
            )
            for dy in (-0.39 * pane_w, 0.0, 0.39 * pane_w):
                append_box_bm(
                    bm_mullion,
                    pt_mm_to_m(xc - 1.1, yc + dy, zc),
                    (mm_to_m(1.8), mm_to_m(1.4), mm_to_m(wh + 2.6)),
                    (0.0, -rake_rad, 0.0),
                )
            for dz in (-0.5 * wh, 0.0, 0.5 * wh):
                append_box_bm(
                    bm_mullion,
                    pt_mm_to_m(xc - 1.1, yc, zc + dz),
                    (mm_to_m(2.0), mm_to_m(pane_w * 0.88), mm_to_m(1.5)),
                    (0.0, -rake_rad, 0.0),
                )

    # 3. Hull-Contoured Quarter Galleries querying exact hull.half_breadth_at(x, z)
    qg = stn["quarterGalleries"]
    x_qg0, x_qg1 = float(qg["xStartMm"]), float(qg["xEndMm"])
    z_qg0, z_qg1 = float(qg["zBottomMm"]), float(qg["zTopMm"])
    prot_max = float(qg["outboardProtrusionMm"])
    cup_h = float(qg["cupolaHeightMm"])

    bm_qg = bmesh.new()
    nx_qg, nz_qg = 10, 9
    for sign in (1.0, -1.0):
        out_g: list[list[tuple[float, float, float]]] = []
        in_g: list[list[tuple[float, float, float]]] = []
        for iz in range(nz_qg):
            tz = iz / (nz_qg - 1)
            z = lerp(z_qg0, z_qg1, tz)
            # Subtle aft rake matching stern castle
            x_shift = -7.0 * tz
            row_o, row_i = [], []
            for ix in range(nx_qg):
                tx = ix / (nx_qg - 1)
                x = lerp(x_qg0, x_qg1, tx) + x_shift
                y_hull = hull.half_breadth_at(min(x, hull.x_stem_fore), z)
                bay = prot_max * math.sin(math.pi * tx) * (1.0 - 0.14 * tz)
                y_out = y_hull + 0.6 + bay
                y_in = max(2.0, y_hull - 3.6)
                row_o.append(pt_mm_to_m(x, sign * y_out, z))
                row_i.append(pt_mm_to_m(x, sign * y_in, z))
            out_g.append(row_o)
            in_g.append(row_i)
        if sign > 0:
            _append_closed_grid_slab_bm(bm_qg, out_g, in_g)
        else:
            _append_closed_grid_slab_bm(bm_qg, in_g, out_g)

        # Sculpted closed cupola roof & tapered lower drop finial aligned to hull surface
        xm_top = 0.5 * (x_qg0 + x_qg1) - 7.0
        xm_bot = 0.5 * (x_qg0 + x_qg1)
        y_top_h = hull.half_breadth_at(xm_top, z_qg1)
        y_bot_h = hull.half_breadth_at(xm_bot, z_qg0)
        append_tapered_cylinder_bm(
            bm_qg,
            Vector(pt_mm_to_m(xm_top, sign * (y_top_h + 2.5), z_qg1 - 1.0)),
            Vector(pt_mm_to_m(xm_top - 4.0, sign * (y_top_h - 1.5), z_qg1 + cup_h)),
            mm_to_m(15.5),
            mm_to_m(2.8),
            segments=10,
        )
        append_tapered_cylinder_bm(
            bm_qg,
            Vector(pt_mm_to_m(xm_bot, sign * (y_bot_h + 2.5), z_qg0 + 1.0)),
            Vector(pt_mm_to_m(xm_bot + 7.0, sign * (y_bot_h - 3.0), z_qg0 - 24.0)),
            mm_to_m(15.0),
            mm_to_m(2.2),
            segments=10,
        )

        # 2 tiers x 3 curved side bay windows + brass mullions sitting flush on the contoured bay
        for z_w in (188.0, 224.0):
            tw = (z_w - z_qg0) / max(1.0, z_qg1 - z_qg0)
            x_sh = -7.0 * tw
            for tx_w in (0.28, 0.50, 0.72):
                wx = lerp(x_qg0, x_qg1, tx_w) + x_sh
                y_h = hull.half_breadth_at(wx, z_w)
                bay_w = prot_max * math.sin(math.pi * tx_w) * (1.0 - 0.14 * tw)
                wy = y_h + bay_w + 0.9
                # Tangent yaw along curved bay face
                dy_dx = (
                    (hull.half_breadth_at(wx + 2.0, z_w) - hull.half_breadth_at(wx - 2.0, z_w)) / 4.0
                    + prot_max * (math.pi / max(1.0, x_qg1 - x_qg0)) * math.cos(math.pi * tx_w) * (1.0 - 0.14 * tw)
                )
                yaw = sign * math.atan(dy_dx)
                append_box_bm(
                    bm_glass,
                    pt_mm_to_m(wx, sign * wy, z_w),
                    (mm_to_m(11.0), mm_to_m(2.0), mm_to_m(19.5)),
                    (0.0, 0.0, yaw),
                )
                for dx_m in (-5.2, 0.0, 5.2):
                    append_box_bm(
                        bm_mullion,
                        pt_mm_to_m(wx + dx_m * math.cos(yaw), sign * (wy + 0.9), z_w),
                        (mm_to_m(1.4), mm_to_m(1.5), mm_to_m(21.0)),
                        (0.0, 0.0, yaw),
                    )
                for dz_m in (-9.8, 0.0, 9.8):
                    append_box_bm(
                        bm_mullion,
                        pt_mm_to_m(wx, sign * (wy + 0.9), z_w + dz_m),
                        (mm_to_m(11.6), mm_to_m(1.5), mm_to_m(1.4)),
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

        bracket_pts = [
            pt_mm_to_m(lx + 15.0, ly, zb - 10.0),
            pt_mm_to_m(lx + 7.0, ly, zb - 7.0),
            pt_mm_to_m(lx, ly, zb - 2.0),
        ]
        append_tube_along_points_bm(bm_brass, bracket_pts, mm_to_m(2.2), mm_to_m(1.8), segments=8)

        append_tapered_cylinder_bm(
            bm_brass,
            Vector(pt_mm_to_m(lx, ly, zb - 3.0)),
            Vector(pt_mm_to_m(lx, ly, zb + 0.16 * h)),
            mm_to_m(0.55 * r),
            mm_to_m(0.92 * r),
            segments=sides,
        )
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
        for s in range(sides):
            ang = (2.0 * math.pi * s) / sides
            p0 = Vector(pt_mm_to_m(lx + 0.88 * r * math.cos(ang), ly + 0.88 * r * math.sin(ang), z_gl0))
            p1 = Vector(pt_mm_to_m(lx + 1.04 * r * math.cos(ang), ly + 1.04 * r * math.sin(ang), z_gl1))
            append_tapered_cylinder_bm(bm_brass, p0, p1, mm_to_m(0.85), mm_to_m(0.95), segments=6)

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
    """Build cambered teak decks, SSOT-aligned break bulkheads, and raised mast partner collars."""
    decks_by_id = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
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

    # Break bulkheads & balustrades derived directly from SSOT deck edges
    bm_breaks = bmesh.new()
    dk_w = decks_by_id["DK-02_weather_deck"]
    dk_fc = decks_by_id["DK-03_forecastle"]
    dk_q = decks_by_id["DK-04_quarterdeck"]
    dk_p = decks_by_id["DK-05_poop_deck"]
    breaks = [
        (float(dk_fc["xStartMm"]), deck_z_at_mm(dk_w, float(dk_fc["xStartMm"])), deck_z_at_mm(dk_fc, float(dk_fc["xStartMm"]))),
        (float(dk_q["xEndMm"]), deck_z_at_mm(dk_w, float(dk_q["xEndMm"])), deck_z_at_mm(dk_q, float(dk_q["xEndMm"]))),
        (float(dk_p["xEndMm"]), deck_z_at_mm(dk_q, float(dk_p["xEndMm"])), deck_z_at_mm(dk_p, float(dk_p["xEndMm"]))),
    ]
    for bx, zb, zt in breaks:
        hb = max(12.0, hull.half_breadth_at(bx, 0.5 * (zb + zt)) - 4.0)
        append_box_bm(bm_breaks, pt_mm_to_m(bx, 0.0, 0.5 * (zb + zt)), (mm_to_m(5.0), mm_to_m(2.0 * hb), mm_to_m(zt - zb + 2.0)))
        append_box_bm(bm_breaks, pt_mm_to_m(bx, 0.0, zt + 10.5), (mm_to_m(3.4), mm_to_m(2.0 * hb), mm_to_m(2.6)))
        for k in range(-5, 6):
            append_box_bm(bm_breaks, pt_mm_to_m(bx, k * (hb / 5.5), zt + 5.2), (mm_to_m(2.2), mm_to_m(2.2), mm_to_m(10.5)))
    finish_bmesh_object(bm_breaks, "Deck_BreakBulkheadsAndRails", col, mats["Mat_CharredOakTrim"], smooth=False)

    # Raised wooden mast partner collars / coamings at every top-deck mast penetration
    bm_partners = bmesh.new()
    mast_deck_map = {
        "SPR-MAST-FORE": dk_fc,
        "SPR-MAST-MAIN": dk_w,
        "SPR-MAST-MIZZEN": dk_q,
    }
    for mast in spec["mastsAndSpars"]["masts"]:
        dk = mast_deck_map[mast["id"]]
        sec0 = mast["sections"][0]
        # Iterative exact penetration point on cambered deck
        z_dk = float(dk["zMidMm"])
        for _ in range(3):
            mx = mast_center_x_mm(mast, z_dk)
            z_dk = deck_z_at_mm(dk, mx)
        t_sec = (z_dk - float(sec0["zStartMm"])) / max(1.0, float(sec0["zEndMm"]) - float(sec0["zStartMm"]))
        r_mast = 0.5 * lerp(float(sec0["baseDiaMm"]), float(sec0["tipDiaMm"]), t_sec)
        # Octagonal partner coaming plinth + tapered mast wedge coat collar
        append_tapered_cylinder_bm(
            bm_partners,
            Vector(pt_mm_to_m(mx, 0.0, z_dk - 1.5)),
            Vector(pt_mm_to_m(mx, 0.0, z_dk + 3.2)),
            mm_to_m(r_mast + 5.2),
            mm_to_m(r_mast + 4.4),
            segments=8,
        )
        append_tapered_cylinder_bm(
            bm_partners,
            Vector(pt_mm_to_m(mx, 0.0, z_dk + 3.0)),
            Vector(pt_mm_to_m(mx, 0.0, z_dk + 7.2)),
            mm_to_m(r_mast + 3.0),
            mm_to_m(r_mast + 1.0),
            segments=8,
        )
        # Compact deck bitts posts flanking aft side of mast partner
        for sy in (-(r_mast + 7.5), r_mast + 7.5):
            append_box_bm(
                bm_partners,
                pt_mm_to_m(mx - r_mast - 4.0, sy, z_dk + 5.0),
                (mm_to_m(2.8), mm_to_m(2.8), mm_to_m(11.0)),
            )
        append_box_bm(
            bm_partners,
            pt_mm_to_m(mx - r_mast - 4.0, 0.0, z_dk + 8.5),
            (mm_to_m(3.0), mm_to_m(2.0 * (r_mast + 9.0)), mm_to_m(2.4)),
        )
    finish_bmesh_object(bm_partners, "Deck_MastPartners", col, mats["Mat_CharredOakTrim"], smooth=False)


def _build_deck_furniture_and_anchors(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build flat-shaded hatches/belfry/catheads, smooth turned capstan/helm wheel, and bower anchors."""
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_w = decks["DK-02_weather_deck"]
    dk_fc = decks["DK-03_forecastle"]
    dk_q = decks["DK-04_quarterdeck"]

    bm_flat = bmesh.new()
    bm_smooth = bmesh.new()
    bm_brass = bmesh.new()
    bm_iron = bmesh.new()

    # Main & fore cargo hatch coamings + crisp slatted gratings (flat-shaded)
    for hx, h_len, h_wid in ((92.0, 56.0, 44.0), (-42.0, 40.0, 36.0)):
        hz = deck_z_at_mm(dk_w, hx)
        append_box_bm(bm_flat, pt_mm_to_m(hx, 0.0, hz + 2.8), (mm_to_m(h_len), mm_to_m(h_wid), mm_to_m(5.6)))
        for s in range(-3, 4):
            append_box_bm(
                bm_flat,
                pt_mm_to_m(hx + s * (h_len / 7.5), 0.0, hz + 6.0),
                (mm_to_m(2.0), mm_to_m(h_wid - 6.0), mm_to_m(1.5)),
            )
        for sy in (-0.28 * h_wid, 0.0, 0.28 * h_wid):
            append_box_bm(
                bm_flat,
                pt_mm_to_m(hx, sy, hz + 5.7),
                (mm_to_m(h_len - 6.0), mm_to_m(1.8), mm_to_m(1.2)),
            )

    # Turned timber capstan on forward quarterdeck (smooth)
    cx = -128.0
    cz = deck_z_at_mm(dk_q, cx)
    append_tapered_cylinder_bm(bm_smooth, Vector(pt_mm_to_m(cx, 0.0, cz)), Vector(pt_mm_to_m(cx, 0.0, cz + 18.0)), mm_to_m(10.0), mm_to_m(7.2), segments=12)
    append_tapered_cylinder_bm(bm_smooth, Vector(pt_mm_to_m(cx, 0.0, cz + 18.0)), Vector(pt_mm_to_m(cx, 0.0, cz + 23.0)), mm_to_m(10.5), mm_to_m(9.5), segments=12)

    # Ship's Helm Wheel & Binnacle on Quarterdeck (X = -182)
    wx = -182.0
    wz = deck_z_at_mm(dk_q, wx)
    append_box_bm(bm_flat, pt_mm_to_m(wx - 4.0, 0.0, wz + 11.0), (mm_to_m(14.0), mm_to_m(10.0), mm_to_m(22.0)))
    wheel_r = 14.5
    wheel_cz = wz + 22.0
    ring_pts = [
        pt_mm_to_m(wx + 5.0, wheel_r * math.cos(2.0 * math.pi * k / 16.0), wheel_cz + wheel_r * math.sin(2.0 * math.pi * k / 16.0))
        for k in range(17)
    ]
    append_tube_along_points_bm(bm_smooth, ring_pts, mm_to_m(1.5), mm_to_m(1.5), segments=8, cap_ends=False)
    for k in range(8):
        ang = (2.0 * math.pi * k) / 8.0
        p_out = Vector(pt_mm_to_m(wx + 5.0, (wheel_r + 3.2) * math.cos(ang), wheel_cz + (wheel_r + 3.2) * math.sin(ang)))
        append_tapered_cylinder_bm(bm_smooth, Vector(pt_mm_to_m(wx + 5.0, 0.0, wheel_cz)), p_out, mm_to_m(1.1), mm_to_m(0.8), segments=6)
    bmesh.ops.create_icosphere(bm_brass, subdivisions=2, radius=mm_to_m(2.6), matrix=Matrix.Translation(Vector(pt_mm_to_m(wx + 5.5, 0.0, wheel_cz))))

    # Ship's belfry & gleaming brass bell placed cleanly forward of forecastle break rail (X = 186)
    bx_belfry = float(dk_fc["xStartMm"]) + 11.0
    bz = deck_z_at_mm(dk_fc, bx_belfry)
    for sy in (-7.0, 7.0):
        append_box_bm(bm_flat, pt_mm_to_m(bx_belfry, sy, bz + 8.5), (mm_to_m(2.8), mm_to_m(2.8), mm_to_m(17.0)))
    append_box_bm(bm_flat, pt_mm_to_m(bx_belfry, 0.0, bz + 17.8), (mm_to_m(7.6), mm_to_m(19.5), mm_to_m(2.4)))
    append_box_bm(bm_flat, pt_mm_to_m(bx_belfry, 0.0, bz + 19.6), (mm_to_m(5.0), mm_to_m(16.0), mm_to_m(2.0)))
    append_tapered_cylinder_bm(bm_brass, Vector(pt_mm_to_m(bx_belfry, 0.0, bz + 15.8)), Vector(pt_mm_to_m(bx_belfry, 0.0, bz + 9.8)), mm_to_m(1.8), mm_to_m(4.2), segments=10)

    # Catheads & Forged Bower Anchors lashed port & starboard at bow
    for sign in (1.0, -1.0):
        y_bow = hull.half_breadth_at(310.0, 210.0)
        cat_p0 = Vector(pt_mm_to_m(305.0, sign * (y_bow - 6.0), 210.0))
        cat_p1 = Vector(pt_mm_to_m(326.0, sign * (y_bow + 22.0), 214.0))
        append_tapered_cylinder_bm(bm_flat, cat_p0, cat_p1, mm_to_m(3.4), mm_to_m(3.0), segments=4)

        ax, ay, az = 315.0, sign * (y_bow + 10.5), 192.0
        append_tapered_cylinder_bm(
            bm_iron,
            Vector(pt_mm_to_m(ax + 6.0, ay, az + 14.0)),
            Vector(pt_mm_to_m(ax - 16.0, ay, az - 24.0)),
            mm_to_m(1.6),
            mm_to_m(2.2),
            segments=8,
        )
        append_box_bm(
            bm_flat,
            pt_mm_to_m(ax + 5.0, ay, az + 12.0),
            (mm_to_m(3.6), mm_to_m(32.0), mm_to_m(3.8)),
            (0.0, math.radians(24.0), 0.0),
        )
        arm_pts = [
            pt_mm_to_m(ax - 3.0, ay, az - 14.0),
            pt_mm_to_m(ax - 12.0, ay, az - 23.0),
            pt_mm_to_m(ax - 16.0, ay, az - 24.0),
            pt_mm_to_m(ax - 24.0, ay, az - 19.0),
            pt_mm_to_m(ax - 29.0, ay, az - 9.0),
        ]
        append_tube_along_points_bm(bm_iron, arm_pts, mm_to_m(1.8), mm_to_m(1.8), segments=6)

    finish_bmesh_object(bm_flat, "Deck_FurnitureFlat", col, mats["Mat_CharredOakTrim"], smooth=False)
    finish_bmesh_object(bm_smooth, "Deck_FurnitureSmooth", col, mats["Mat_CharredOakTrim"], smooth=True)
    finish_bmesh_object(bm_brass, "Deck_BrassFittings", col, mats["Mat_AntiqueBrass"], smooth=True)
    finish_bmesh_object(bm_iron, "Deck_BowerAnchors", col, mats["Mat_CannonMetal"], smooth=True)


def _build_display_cradle(
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Collection:
    """Build museum dark-walnut plinth & hull-contoured cradles seated outside the hull/keel."""
    col = ensure_collection("DisplayCradle")
    bm = bmesh.new()
    # Stepped beveled plinth sitting cleanly below Z = 0.0 (ship keel rests at Z = 0.0)
    append_box_bm(bm, pt_mm_to_m(0.0, 0.0, -40.0), (mm_to_m(540.0), mm_to_m(175.0), mm_to_m(16.0)))
    append_box_bm(bm, pt_mm_to_m(0.0, 0.0, -29.0), (mm_to_m(512.0), mm_to_m(152.0), mm_to_m(8.0)))

    half_k = hull.keel_half_thick
    for cx in (-155.0, 155.0):
        # Center keel pedestal stopping cleanly at Z = -0.2mm (zero keel interpenetration)
        append_box_bm(bm, pt_mm_to_m(cx, 0.0, -12.6), (mm_to_m(14.0), mm_to_m(26.0), mm_to_m(24.8)))
        # Flanking contoured bilge support arms seated strictly outside hull.half_breadth_at(cx, z)
        p_st = hull.params_at_x(cx)
        for sign in (1.0, -1.0):
            # Keel cheek cleat outside keel face (half_k + 0.6mm clearance)
            append_box_bm(
                bm,
                pt_mm_to_m(cx, sign * (half_k + 3.2), 4.0),
                (mm_to_m(12.0), mm_to_m(5.0), mm_to_m(9.0)),
            )
            arm_pts: list[tuple[float, float, float]] = [
                pt_mm_to_m(cx, sign * (half_k + 8.0), -25.0),
                pt_mm_to_m(cx, sign * (half_k + 12.0), 4.0),
            ]
            pad_r = 4.2
            for z_s in (p_st.z_rabbet_mm + 4.0, p_st.z_rabbet_mm + 14.0, p_st.z_rabbet_mm + 26.0):
                y_surf = hull.half_breadth_at(cx, z_s)
                dy_dz = (hull.half_breadth_at(cx, z_s + 1.5) - hull.half_breadth_at(cx, z_s - 1.5)) / 3.0
                # Outward normal in (+Y, Z) plane is proportional to (1, -dy_dz)
                norm = math.hypot(1.0, dy_dz)
                ny_out = 1.0 / norm
                nz_out = -dy_dz / norm
                off = pad_r + 0.8
                arm_pts.append(pt_mm_to_m(cx, sign * (y_surf + off * ny_out), z_s + off * nz_out))
            append_tube_along_points_bm(bm, arm_pts, mm_to_m(4.8), mm_to_m(pad_r), segments=8)

    finish_bmesh_object(bm, "Cradle_WalnutPlinth", col, mats["Mat_Cradle"], smooth=False)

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
    _build_stern_castle(spec, hull, col, mats)
    _build_three_stern_lanterns(spec, col, mats)
    _build_cambered_decks(spec, hull, col, mats)
    _build_deck_furniture_and_anchors(spec, hull, col, mats)
    cradle_col = _build_display_cradle(hull, mats)
    return (col, cradle_col)
