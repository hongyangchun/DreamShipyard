"""
Sprint 2 3D Builder for Full 28-Gun Dual-Deck Naval Ordnance, Stepped Wooden Carriages
with Open Trunnion Cradles, Curved Hemp Breeching Ropes, Inner Bulwarks, Flush Cambered
Deck Furniture, Brass Fittings & Cathead-Lashed Bower Anchors.

All dimensional quantities are sourced in mm from `shared/ship_spec.json` and converted
via `mm_to_m()` / `pt_mm_to_m()` at mesh-creation time only.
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
    ensure_collection,
    finish_bmesh_object,
)
from ship_spec import deck_z_at_mm, lerp, mast_center_x_mm, mm_to_m, pt_mm_to_m
from sprint2_parts import get_sprint2_ordnance_ports


def _tag_part_ids(obj: bpy.types.Object, part_ids: list[str]) -> None:
    """Attach canonical Sprint 2 Part IDs to a Blender object for 100% BOM/manifest auditing."""
    obj["part_id"] = part_ids[0]
    obj["part_ids"] = part_ids


def _build_single_carriage_and_barrel(
    gun_tag: str,
    tier: str,
    x_mm: float,
    z_port: float,
    sign: float,
    dk: dict[str, Any],
    hull: HullLines,
    car_cfg: dict[str, Any],
    barrel_spec: tuple[float, float, float, float],
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
    bm_rope: bmesh.types.BMesh,
    bm_recess: bmesh.types.BMesh,
    bm_port: bmesh.types.BMesh,
    bm_lid: bmesh.types.BMesh,
    bm_hinge: bmesh.types.BMesh,
    port_w: float,
    port_h: float,
) -> dict[str, Any]:
    """Build one stepped carriage with true open trunnion cradle, barrel, breeching rope, port & lid."""
    b_len, d_breech, d_muzzle, prot = barrel_spec
    y_hull = hull.half_breadth_at(x_mm, z_port)
    c_len = float(car_cfg["lengthMm"])
    c_wid = float(car_cfg["widthMm"])
    w_r = float(car_cfg["wheelRadiusMm"])
    rope_r = 0.5 * float(car_cfg["breechingRopeDiaMm"])

    # Carriage front sits cleanly inside inner bulwark; barrel spans [y_in, y_out]
    y_front = y_hull - 5.5
    y_rear = y_front - c_len
    y_mid = 0.5 * (y_front + y_rear)
    y_out = y_hull + prot
    y_in = y_out - b_len
    z_in = z_port - 0.35
    z_out = z_port + 0.05
    y_trun = y_front - 0.24 * c_len
    r_trun = 0.90 if tier == "L" else 0.78
    t_trun = (y_trun - y_in) / max(1.0, b_len)
    z_tr = lerp(z_in, z_out, t_trun) - 0.20

    # Local deck height evaluator following exact sheer + camber
    z_seat = 0.12

    def dk_z(xx: float, y_abs: float) -> float:
        return deck_z_at_mm(dk, xx, sign * y_abs, hull.params_at_x(xx).half_beam_mm)

    def car_pt(dx_l: float, y_abs: float, dz_above_deck: float) -> tuple[float, float, float]:
        xx = x_mm + dx_l
        return pt_mm_to_m(xx, sign * y_abs, dk_z(xx, y_abs) + z_seat + dz_above_deck)

    z_dk_f = dk_z(x_mm, y_front - 3.6)
    z_dk_r = dk_z(x_mm, y_rear + 3.6)
    z_dk_mid = 0.5 * (z_dk_f + z_dk_r)
    z_dk_tr = dk_z(x_mm, y_trun)

    # Compute exact barrel underside clearance above local deck so axles/stool/quoin NEVER touch barrel
    dz_bar_bot_r = (z_in - 0.54 * d_breech) - (z_dk_r + z_seat)
    dz_bar_bot_f = (lerp(z_in, z_out, (y_front - y_in) / max(1.0, b_len)) - 0.44 * d_breech) - (z_dk_f + z_seat)
    dz_trun_rel = z_tr - (z_dk_tr + z_seat)

    bm_car = bmesh.new()
    # 1. Fore & aft wooden axletrees + 4 flat truck wheels seated flush on exact cambered deck
    ax_h = min(2.0 if tier == "L" else 1.4, max(1.0, dz_bar_bot_r - w_r - 0.4))
    ax_w = c_wid - 0.6
    half_wx = 0.5 * (c_wid - 1.8)
    for y_ax in (y_front - 3.6, y_rear + 3.6):
        append_box_bm(bm_car, car_pt(0.0, y_ax, w_r), (mm_to_m(ax_w), mm_to_m(2.2), mm_to_m(ax_h)))
        for sx_w in (-half_wx, half_wx):
            p0 = Vector(car_pt(sx_w - 0.80, y_ax, w_r))
            p1 = Vector(car_pt(sx_w + 0.80, y_ax, w_r))
            append_tapered_cylinder_bm(bm_car, p0, p1, mm_to_m(w_r), mm_to_m(w_r), segments=12)

    # 2. Carriage bed plate, front bolster & elevation quoin strictly below barrel underside (>= 0.25mm gap)
    z_ax_top = w_r + 0.5 * ax_h
    bed_top = min(z_ax_top + (1.6 if tier == "L" else 0.9), dz_bar_bot_r - 0.45)
    bed_h = max(0.7, bed_top - z_ax_top)
    bed_w = max(3.6, d_breech - 0.8)
    append_box_bm(bm_car, car_pt(0.0, y_mid, z_ax_top + 0.5 * bed_h), (mm_to_m(bed_w), mm_to_m(c_len * 0.78), mm_to_m(bed_h)))

    tr_top = min(dz_trun_rel - r_trun - 0.8, dz_bar_bot_f - 0.30)
    if tr_top > bed_top + 0.6:
        th = tr_top - bed_top
        append_box_bm(bm_car, car_pt(0.0, y_front - 2.2, bed_top + 0.5 * th), (mm_to_m(bed_w), mm_to_m(1.8), mm_to_m(th)))

    quoin_top = dz_bar_bot_r - 0.25
    if quoin_top > bed_top + 0.5:
        qh = min(2.4, quoin_top - bed_top)
        append_box_bm(bm_car, car_pt(0.0, y_rear + 4.5, quoin_top - 0.5 * qh), (mm_to_m(3.8), mm_to_m(4.4), mm_to_m(qh)))

    # 3. Twin 3-step cheeks placed strictly outboard of widest breech ring with OPEN trunnion cradles!
    cheek_t = 1.5
    half_cx = 0.54 * d_breech + 0.45 + 0.5 * cheek_t
    z_cheek_base = z_ax_top
    z_notch_floor = max(z_cheek_base + 1.2, dz_trun_rel - r_trun - 0.11)
    z_lip_top = dz_trun_rel + r_trun + 0.45
    notch_half_y = r_trun + 0.32
    y_n_fore = y_trun + notch_half_y
    y_n_aft = y_trun - notch_half_y
    y_s1 = y_front - 0.54 * c_len
    y_s2 = y_front - 0.78 * c_len

    # Four non-overlapping cheek blocks per side matching `_stepped_carriage_cheek_loop` silhouette
    cheek_blocks = [
        (0.5 * (y_front + y_n_fore), max(1.2, y_front - y_n_fore), z_lip_top, False),
        (y_trun, 2.0 * notch_half_y, z_notch_floor, True),
        (0.5 * (y_n_aft + y_s1), max(1.2, y_n_aft - y_s1), max(z_notch_floor + 0.6, z_lip_top - 0.4), False),
        (0.5 * (y_s1 + y_s2), max(1.2, y_s1 - y_s2), z_cheek_base + 0.76 * (z_lip_top - z_cheek_base), False),
        (0.5 * (y_s2 + y_rear), max(1.2, y_s2 - y_rear), z_cheek_base + 0.56 * (z_lip_top - z_cheek_base), False),
    ]
    for dx_c in (-half_cx, half_cx):
        for yc, ly, z_top_b, is_cradle in cheek_blocks:
            if is_cradle:
                # Keep cradle top strictly at exact z_tr - r_trun - 0.11mm regardless of steep aft sheer!
                z_b_abs = dk_z(x_mm + dx_c, yc) + z_seat + z_cheek_base
                z_t_abs = z_tr - r_trun - 0.11
                hz = max(0.8, z_t_abs - z_b_abs)
                append_box_bm(bm_car, pt_mm_to_m(x_mm + dx_c, sign * yc, z_b_abs + 0.5 * hz), (mm_to_m(cheek_t), mm_to_m(ly), mm_to_m(hz)))
            else:
                hz = max(1.0, z_top_b - z_cheek_base)
                append_box_bm(bm_car, car_pt(dx_c, yc, z_cheek_base + 0.5 * hz), (mm_to_m(cheek_t), mm_to_m(ly), mm_to_m(hz)))

    car_obj = finish_bmesh_object(bm_car, f"ORD-CAR-{gun_tag}", col, mats["Mat_S2_CarriageOak"], smooth=False)
    _tag_part_ids(car_obj, [f"ORD-CHK-{gun_tag}-A", f"ORD-CHK-{gun_tag}-B", f"ORD-TRN-{gun_tag}", "ORD-TRUCKS-28"])
    car_obj["deck_id"] = dk["id"]
    car_obj["expected_deck_z_mm"] = round(z_dk_mid, 3)

    # 4. Turned multi-stage cannon barrel with trunnions resting cleanly in open cheek cradles (0.11mm contact)
    bm_bar = bmesh.new()
    profile = [
        (0.00, 0.20 * d_breech),
        (0.05, 0.34 * d_breech),
        (0.09, 0.22 * d_breech),
        (0.11, 0.52 * d_breech),
        (0.36, 0.47 * d_breech),
        (0.38, 0.43 * d_breech),
        (0.68, 0.38 * d_breech),
        (0.90, 0.46 * d_muzzle),
        (0.95, 0.64 * d_muzzle),
        (1.00, 0.52 * d_muzzle),
    ]
    for k in range(len(profile) - 1):
        t0, r0 = profile[k]
        t1, r1 = profile[k + 1]
        p0 = Vector(pt_mm_to_m(x_mm, sign * lerp(y_in, y_out, t0), lerp(z_in, z_out, t0)))
        p1 = Vector(pt_mm_to_m(x_mm, sign * lerp(y_in, y_out, t1), lerp(z_in, z_out, t1)))
        append_tapered_cylinder_bm(bm_bar, p0, p1, mm_to_m(r0), mm_to_m(r1), segments=14)
    append_tapered_cylinder_bm(
        bm_bar,
        Vector(pt_mm_to_m(x_mm - (half_cx + 0.85), sign * y_trun, z_tr)),
        Vector(pt_mm_to_m(x_mm + (half_cx + 0.85), sign * y_trun, z_tr)),
        mm_to_m(r_trun),
        mm_to_m(r_trun),
        segments=10,
    )
    bar_obj = finish_bmesh_object(bm_bar, f"ORD-BARREL-{gun_tag}", col, mats["Mat_CannonMetal"], smooth=True)
    _tag_part_ids(bar_obj, [f"ORD-BARREL-{gun_tag}"])
    bar_obj["trunnion_z_bot_mm"] = round(z_tr - r_trun, 3)
    bar_obj["cradle_z_top_mm"] = round(z_dk_tr + z_seat + z_notch_floor, 3)

    # 5. Curved hemp breeching rope routed cleanly OUTBOARD of wheels/cheeks & behind cascabel (0 carriage hits!)
    y_bul_in = y_hull - 3.6
    dx_out = max(half_wx + 0.85, half_cx + 0.5 * cheek_t) + rope_r + 1.5
    y_turn = min(y_rear - 1.8, y_in - 1.2)
    y_loop = min(y_rear - 3.0, y_in - 2.6)
    z_ring = z_port - 1.0
    z_side = max(z_dk_r + w_r + 1.8, z_in - 1.5)
    rope_pts = [
        pt_mm_to_m(x_mm - dx_out, sign * y_bul_in, z_ring),
        pt_mm_to_m(x_mm - dx_out, sign * y_mid, lerp(z_ring, z_side, 0.55)),
        pt_mm_to_m(x_mm - dx_out, sign * y_turn, z_side),
        pt_mm_to_m(x_mm - 0.55 * dx_out, sign * y_loop, z_in - 0.3),
        pt_mm_to_m(x_mm, sign * (y_loop - 0.5), z_in - 0.2),
        pt_mm_to_m(x_mm + 0.55 * dx_out, sign * y_loop, z_in - 0.3),
        pt_mm_to_m(x_mm + dx_out, sign * y_turn, z_side),
        pt_mm_to_m(x_mm + dx_out, sign * y_mid, lerp(z_ring, z_side, 0.55)),
        pt_mm_to_m(x_mm + dx_out, sign * y_bul_in, z_ring),
    ]
    append_tube_along_points_bm(bm_rope, rope_pts, mm_to_m(rope_r), mm_to_m(rope_r), segments=6)
    for dx_r in (-dx_out, dx_out):
        append_box_bm(bm_hinge, pt_mm_to_m(x_mm + dx_r, sign * (y_bul_in + 0.4), z_ring), (mm_to_m(1.4), mm_to_m(1.2), mm_to_m(1.4)))

    # 6. Dark gunport recess opening + coaming lining frame, open hinged lid & brass hinges
    append_box_bm(bm_recess, pt_mm_to_m(x_mm, sign * (y_hull + 0.35), z_port), (mm_to_m(port_w), mm_to_m(1.4), mm_to_m(port_h)))
    ft = 2.0
    for dz_s in (-0.5 * port_h - 0.5 * ft, 0.5 * port_h + 0.5 * ft):
        append_box_bm(bm_port, pt_mm_to_m(x_mm, sign * (y_hull + 0.8), z_port + dz_s), (mm_to_m(port_w + 2.0 * ft), mm_to_m(2.4), mm_to_m(ft)))
    for dx_j in (-0.5 * port_w - 0.5 * ft, 0.5 * port_w + 0.5 * ft):
        append_box_bm(bm_port, pt_mm_to_m(x_mm + dx_j, sign * (y_hull + 0.8), z_port), (mm_to_m(ft), mm_to_m(2.4), mm_to_m(port_h)))

    lid_y = y_hull + 0.55 * port_h + 0.8
    lid_z = z_port + 0.5 * port_h + 2.8
    lid_tilt = sign * math.radians(15.0)
    append_box_bm(
        bm_lid,
        pt_mm_to_m(x_mm, sign * lid_y, lid_z),
        (mm_to_m(port_w + 0.4), mm_to_m(port_h * 0.88), mm_to_m(1.8)),
        (lid_tilt, 0.0, 0.0),
    )
    for dx_h in (-0.28 * port_w, 0.28 * port_w):
        append_box_bm(
            bm_hinge,
            pt_mm_to_m(x_mm + dx_h, sign * (y_hull + 0.46 * port_h + 0.6), lid_z + 1.25),
            (mm_to_m(1.6), mm_to_m(port_h * 0.60), mm_to_m(0.75)),
            (lid_tilt, 0.0, 0.0),
        )

    return {"gunTag": gun_tag, "tier": tier, "xMm": x_mm, "zDeckMm": round(z_dk_mid, 3)}


def build_sprint2_ordnance(
    spec: dict[str, Any],
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
) -> tuple[bpy.types.Collection, list[dict[str, Any]]]:
    """Build all 28 dual-deck cannons, stepped carriages, breeching ropes, gunports & brass hinges."""
    col = ensure_collection("Sprint2_Ordnance28")
    ordn = spec["decksAndOrdnance"]["ordnance"]
    cs = ordn["cannonSpecMm"]
    pw, ph = float(ordn["portSizeMm"]["width"]), float(ordn["portSizeMm"]["height"])
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_lo = decks["DK-01_lower_gundeck"]
    dk_w = decks["DK-02_weather_deck"]
    dk_q = decks["DK-04_quarterdeck"]
    q_x_end = float(dk_q["xEndMm"])
    ordn_ref = spec["sprint2HullAndFittings"]["ordnanceRefinementMm"]
    lower_ports, upper_ports = get_sprint2_ordnance_ports(spec)

    bm_rope = bmesh.new()
    bm_recess = bmesh.new()
    bm_port = bmesh.new()
    bm_lid = bmesh.new()
    bm_hinge = bmesh.new()
    port_ids: list[str] = []
    lid_ids: list[str] = []
    gun_records: list[dict[str, Any]] = []

    groups = [
        ("L", lower_ports, ordn_ref["lowerCarriageMm"], (float(cs["lowerBarrelLength"]), float(cs["lowerBreechDiameter"]), float(cs["lowerMuzzleDiameter"]), float(cs["lowerProtrusion"]))),
        ("U", upper_ports, ordn_ref["upperCarriageMm"], (float(cs["upperBarrelLength"]), float(cs["upperBreechDiameter"]), float(cs["upperMuzzleDiameter"]), float(cs["upperProtrusion"]))),
    ]
    for tier, ports, car_cfg, bspec in groups:
        for idx, gp in enumerate(ports, start=1):
            x_mm, z_port = float(gp["xMm"]), float(gp["zMm"])
            dk = dk_lo if tier == "L" else (dk_q if x_mm < q_x_end else dk_w)
            for side, sign in (("P", 1.0), ("S", -1.0)):
                tag = f"{tier}{idx:02d}{side}"
                rec = _build_single_carriage_and_barrel(
                    tag, tier, x_mm, z_port, sign, dk, hull, car_cfg, bspec, col, mats,
                    bm_rope, bm_recess, bm_port, bm_lid, bm_hinge, pw, ph,
                )
                gun_records.append(rec)
                port_ids.append(f"ORD-PORT-{tag}")
                lid_ids.append(f"ORD-LID-{tag}")

    obj_rope = finish_bmesh_object(bm_rope, "ORD-BREECHING-28", col, mats["Mat_S2_HempRope"], smooth=True)
    _tag_part_ids(obj_rope, ["ORD-BREECHING-28"])
    obj_rec = finish_bmesh_object(bm_recess, "ORD-PORT-RECESS-28", col, mats["Mat_DarkRecess"], smooth=False)
    _tag_part_ids(obj_rec, port_ids)
    obj_port = finish_bmesh_object(bm_port, "ORD-PORT-FRAMES-28", col, mats["Mat_S2_WalnutWale"], smooth=False)
    _tag_part_ids(obj_port, port_ids)
    obj_lid = finish_bmesh_object(bm_lid, "ORD-LIDS-28", col, mats["Mat_S2_WalnutWale"], smooth=False)
    _tag_part_ids(obj_lid, lid_ids)
    obj_hinge = finish_bmesh_object(bm_hinge, "ORD-HINGES-28", col, mats["Mat_AntiqueBrass"], smooth=False)
    _tag_part_ids(obj_hinge, ["ORD-HINGES-28"])
    return col, gun_records


def _build_inner_bulwarks_and_pinrails(
    spec: dict[str, Any],
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build inner bulwark paneling, timberheads, and 46-pin bulwark pinrails (22 more on Sprint 3 fife rails)."""
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_w = decks["DK-02_weather_deck"]
    bm_bul = bmesh.new()
    bm_pin = bmesh.new()

    timber_xs = [142.0, 86.0, 42.0, -18.0, -76.0, -144.0, -198.0]
    for sign in (1.0, -1.0):
        rail_pts = []
        for i in range(48):
            x = lerp(-365.0, 350.0, i / 47.0)
            p = hull.params_at_x(x)
            rail_pts.append(pt_mm_to_m(x, sign * max(3.0, p.gunwale_half_beam_mm - 1.4), p.z_sheer_mm + 1.4))
        append_tube_along_points_bm(bm_bul, rail_pts, mm_to_m(2.4), mm_to_m(2.2), segments=8)

        for tx in timber_xs:
            p = hull.params_at_x(tx)
            z_dk = deck_z_at_mm(dk_w, tx, sign * (p.gunwale_half_beam_mm - 6.0), p.half_beam_mm)
            z_top = p.z_sheer_mm - 2.0
            h_th = max(8.0, z_top - z_dk - 1.0)
            y_th = min(hull.half_breadth_at(tx, z_dk), hull.half_breadth_at(tx, z_top)) - 5.6
            append_box_bm(bm_bul, pt_mm_to_m(tx, sign * y_th, z_dk + 0.4 + 0.5 * h_th), (mm_to_m(2.4), mm_to_m(2.2), mm_to_m(h_th)))

        for rx0, rx1, n_pins in ((68.0, 100.0, 7), (-36.0, 12.0, 10), (-158.0, -130.0, 6)):
            xm = 0.5 * (rx0 + rx1)
            p = hull.params_at_x(xm)
            zr = p.z_sheer_mm - 5.5
            yr = hull.half_breadth_at(xm, zr) - 5.4
            append_box_bm(bm_bul, pt_mm_to_m(xm, sign * yr, zr), (mm_to_m(rx1 - rx0), mm_to_m(3.4), mm_to_m(2.0)))
            for k in range(n_pins):
                px = lerp(rx0 + 2.5, rx1 - 2.5, k / max(1, n_pins - 1))
                append_tapered_cylinder_bm(
                    bm_pin,
                    Vector(pt_mm_to_m(px, sign * yr, zr - 2.6)),
                    Vector(pt_mm_to_m(px, sign * yr, zr + 4.2)),
                    mm_to_m(0.45),
                    mm_to_m(0.75),
                    segments=6,
                )

    obj_bul = finish_bmesh_object(bm_bul, "FIT-BULWARK-INNER", col, mats["Mat_S2_InnerBulwark"], smooth=False)
    _tag_part_ids(obj_bul, ["FIT-BULWARK-INNER"])
    obj_pin = finish_bmesh_object(bm_pin, "FIT-PINRAIL-MAIN", col, mats["Mat_AntiqueBrass"], smooth=True)
    _tag_part_ids(obj_pin, ["FIT-PINRAIL-MAIN"])


def build_sprint2_deck_furniture(
    spec: dict[str, Any],
    hull: HullLines,
    mats: dict[str, bpy.types.Material],
) -> bpy.types.Collection:
    """Build flush cambered hatches, ladders, pumps, capstan, helm+binnacle, belfry, partners, catheads & anchors."""
    col = ensure_collection("Sprint2_DeckFurniture")
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    furn = spec["sprint2HullAndFittings"]["deckFurnitureMm"]
    _build_inner_bulwarks_and_pinrails(spec, hull, col, mats)

    # 1. Three crisp flat-shaded cargo hatch coamings bedded flush into cambered decks (0 floating corners!)
    for ht in furn["hatches"]:
        dk = decks[ht["deckId"]]
        hx, hy = float(ht["xCenterMm"]), float(ht["yCenterMm"])
        hl, hw, hh = float(ht["lengthMm"]), float(ht["widthMm"]), float(ht["coamingHeightMm"])
        z_ref = deck_z_at_mm(dk, hx, hy, hull.params_at_x(hx).half_beam_mm)
        z_bot = min(
            deck_z_at_mm(dk, hx + sx_t, hy + sy_t, hull.params_at_x(hx + sx_t).half_beam_mm)
            for sx_t in (-0.5 * hl, 0.0, 0.5 * hl)
            for sy_t in (-0.5 * hw, 0.0, 0.5 * hw)
        ) - 0.55
        z_top = z_ref + hh
        h_skirt = z_top - z_bot
        z_mid_wall = 0.5 * (z_bot + z_top)
        bm_h = bmesh.new()
        wall = 3.0
        for sy in (-0.5 * hw + 0.5 * wall, 0.5 * hw - 0.5 * wall):
            append_box_bm(bm_h, pt_mm_to_m(hx, hy + sy, z_mid_wall), (mm_to_m(hl), mm_to_m(wall), mm_to_m(h_skirt)))
        for sx in (-0.5 * hl + 0.5 * wall, 0.5 * hl - 0.5 * wall):
            append_box_bm(bm_h, pt_mm_to_m(hx + sx, hy, z_mid_wall), (mm_to_m(wall), mm_to_m(hw - 2.0 * wall), mm_to_m(h_skirt)))
        n_bars = max(5, int(hl / 5.5))
        for k in range(n_bars):
            bx = lerp(hx - 0.5 * hl + wall + 2.0, hx + 0.5 * hl - wall - 2.0, k / max(1, n_bars - 1))
            append_box_bm(bm_h, pt_mm_to_m(bx, hy, z_top - 0.9), (mm_to_m(1.5), mm_to_m(hw - 2.0 * wall - 0.6), mm_to_m(1.4)))
        n_cross = max(3, int(hw / 8.0))
        for k in range(n_cross):
            by = lerp(hy - 0.5 * hw + wall + 3.0, hy + 0.5 * hw - wall - 3.0, k / max(1, n_cross - 1))
            append_box_bm(bm_h, pt_mm_to_m(hx, by, z_top - 1.4), (mm_to_m(hl - 2.0 * wall - 0.6), mm_to_m(1.4), mm_to_m(1.1)))
        obj_h = finish_bmesh_object(bm_h, str(ht["id"]), col, mats["Mat_S2_CarriageOak"], smooth=False)
        _tag_part_ids(obj_h, [str(ht["id"])])

    # 2. Six companionway ladders connecting weather -> forecastle/quarterdeck -> poop
    for lad in furn["ladders"]:
        dk_f, dk_t = decks[lad["fromDeckId"]], decks[lad["toDeckId"]]
        xf, xh, lw, n_st = float(lad["xFootMm"]), float(lad["xHeadMm"]), float(lad["widthMm"]), int(lad["steps"])
        for s_tag, ym in zip(("P", "S"), lad["yOffsetsMm"]):
            ym_f = float(ym)
            zf = deck_z_at_mm(dk_f, xf, ym_f, hull.params_at_x(xf).half_beam_mm) + 0.25
            zt = deck_z_at_mm(dk_t, xh, ym_f, hull.params_at_x(xh).half_beam_mm) - 0.5
            bm_l = bmesh.new()
            for dy in (-0.5 * lw, 0.5 * lw):
                append_tapered_cylinder_bm(bm_l, Vector(pt_mm_to_m(xf, ym_f + dy, zf + 1.0)), Vector(pt_mm_to_m(xh, ym_f + dy, zt)), mm_to_m(1.1), mm_to_m(1.1), segments=4)
                append_tapered_cylinder_bm(bm_l, Vector(pt_mm_to_m(xf, ym_f + dy, zf + 11.0)), Vector(pt_mm_to_m(xh, ym_f + dy, zt + 10.0)), mm_to_m(0.75), mm_to_m(0.75), segments=6)
                append_tapered_cylinder_bm(bm_l, Vector(pt_mm_to_m(xf, ym_f + dy, zf + 1.0)), Vector(pt_mm_to_m(xf, ym_f + dy, zf + 11.0)), mm_to_m(0.75), mm_to_m(0.75), segments=6)
            for k in range(1, n_st + 1):
                t = k / (n_st + 1)
                append_box_bm(bm_l, pt_mm_to_m(lerp(xf, xh, t), ym_f, lerp(zf, zt, t)), (mm_to_m(2.8), mm_to_m(lw - 1.2), mm_to_m(1.0)))
            obj_l = finish_bmesh_object(bm_l, f"{lad['id']}-{s_tag}", col, mats["Mat_S2_BeamOak"], smooth=False)
            _tag_part_ids(obj_l, [f"{lad['id']}-{s_tag}L", f"{lad['id']}-{s_tag}R"])

    # 3. Twin Elm-Tree Bilge Pumps (FIT-PUMP-P/S)
    bp = furn["bilgePumps"]
    dk_w = decks["DK-02_weather_deck"]
    for s_tag, ym in zip(("P", "S"), bp["yOffsetsMm"]):
        px, py = float(bp["xMm"]), float(ym)
        pz = deck_z_at_mm(dk_w, px, py, hull.params_at_x(px).half_beam_mm) + 0.22
        bm_p = bmesh.new()
        append_tapered_cylinder_bm(bm_p, Vector(pt_mm_to_m(px, py, pz)), Vector(pt_mm_to_m(px, py, pz + float(bp["heightMm"]))), mm_to_m(float(bp["radiusMm"])), mm_to_m(float(bp["radiusMm"]) * 0.85), segments=8)
        append_box_bm(bm_p, pt_mm_to_m(px - 3.6, py, pz + 10.5), (mm_to_m(5.0), mm_to_m(1.8), mm_to_m(1.6)))
        append_tapered_cylinder_bm(bm_p, Vector(pt_mm_to_m(px + 2.0, py, pz + 13.0)), Vector(pt_mm_to_m(px + 9.0, py, pz + 18.0)), mm_to_m(0.65), mm_to_m(0.55), segments=6)
        obj_p = finish_bmesh_object(bm_p, f"FIT-PUMP-{s_tag}", col, mats["Mat_S2_BeamOak"], smooth=False)
        _tag_part_ids(obj_p, [f"FIT-PUMP-{s_tag}"])

    # 4. Octagonal Geared Capstan with Skirt Bedded Flush on Cambered Quarterdeck (0 floating perimeter!)
    cap = furn["capstan"]
    dk_q = decks[cap["deckId"]]
    cx, cy = float(cap["xMm"]), float(cap["yMm"])
    cz_ref = deck_z_at_mm(dk_q, cx, cy, hull.params_at_x(cx).half_beam_mm)
    cz_bot = min(
        deck_z_at_mm(dk_q, cx + dx_c, cy + dy_c, hull.params_at_x(cx + dx_c).half_beam_mm)
        for dx_c in (-11.0, 0.0, 11.0)
        for dy_c in (-11.0, 0.0, 11.0)
    ) - 0.55
    bm_cap = bmesh.new()
    append_tapered_cylinder_bm(bm_cap, Vector(pt_mm_to_m(cx, cy, cz_bot)), Vector(pt_mm_to_m(cx, cy, cz_ref + 2.6)), mm_to_m(10.8), mm_to_m(9.8), segments=8)
    append_tapered_cylinder_bm(bm_cap, Vector(pt_mm_to_m(cx, cy, cz_ref + 2.6)), Vector(pt_mm_to_m(cx, cy, cz_ref + 17.7)), mm_to_m(8.2), mm_to_m(6.4), segments=8)
    append_tapered_cylinder_bm(bm_cap, Vector(pt_mm_to_m(cx, cy, cz_ref + 17.7)), Vector(pt_mm_to_m(cx, cy, cz_ref + 22.7)), mm_to_m(9.6), mm_to_m(8.8), segments=8)
    for k in range(4):
        ang = math.radians(45.0 + k * 90.0)
        p0 = Vector(pt_mm_to_m(cx + 8.6 * math.cos(ang), cy + 8.6 * math.sin(ang), cz_ref + 20.0))
        p1 = Vector(pt_mm_to_m(cx + 18.0 * math.cos(ang), cy + 18.0 * math.sin(ang), cz_ref + 20.0))
        append_tapered_cylinder_bm(bm_cap, p0, p1, mm_to_m(0.95), mm_to_m(0.75), segments=6)
    obj_cap = finish_bmesh_object(bm_cap, "FIT-CAPSTAN", col, mats["Mat_S2_CarriageOak"], smooth=False)
    _tag_part_ids(obj_cap, ["FIT-CAPSTAN"])

    # 5. Spoked Ship's Helm Wheel & Glowing Brass Compass Binnacle (FIT-HELM, FIT-BINNACLE)
    hlm = furn["helmAndBinnacle"]
    wx, bx = float(hlm["xWheelMm"]), float(hlm["xBinnacleMm"])
    wr = float(hlm["wheelRadiusMm"])
    wz = deck_z_at_mm(dk_q, wx, 0.0, hull.params_at_x(wx).half_beam_mm) + 0.22
    bz_bin = deck_z_at_mm(dk_q, bx, 0.0, hull.params_at_x(bx).half_beam_mm) + 0.22
    bm_helm = bmesh.new()
    for dx_st in (-3.2, 3.2):
        append_box_bm(bm_helm, pt_mm_to_m(wx + dx_st, 0.0, wz + 9.5), (mm_to_m(2.2), mm_to_m(4.6), mm_to_m(19.0)))
    append_tapered_cylinder_bm(bm_helm, Vector(pt_mm_to_m(wx - 4.8, 0.0, wz + 19.2)), Vector(pt_mm_to_m(wx + 5.6, 0.0, wz + 19.2)), mm_to_m(2.4), mm_to_m(2.4), segments=10)
    w_cz = wz + 19.2
    n_maj, n_min = 24, 8
    rim_r = mm_to_m(1.3)
    torus_rings = []
    for i in range(n_maj):
        a = 2.0 * math.pi * i / n_maj
        ca, sa = math.cos(a), math.sin(a)
        c_pt = Vector(pt_mm_to_m(wx + 4.4, wr * ca, w_cz + wr * sa))
        rad_v = Vector((0.0, ca, sa))
        x_v = Vector((1.0, 0.0, 0.0))
        torus_rings.append([bm_helm.verts.new(c_pt + (rad_v * math.cos(2.0 * math.pi * j / n_min) + x_v * math.sin(2.0 * math.pi * j / n_min)) * rim_r) for j in range(n_min)])
    for i in range(n_maj):
        r0, r1 = torus_rings[i], torus_rings[(i + 1) % n_maj]
        for j in range(n_min):
            jn = (j + 1) % n_min
            bm_helm.faces.new((r0[j], r0[jn], r1[jn], r1[j]))
    for k in range(8):
        ang = 2.0 * math.pi * k / 8.0
        append_tapered_cylinder_bm(bm_helm, Vector(pt_mm_to_m(wx + 4.4, 0.0, w_cz)), Vector(pt_mm_to_m(wx + 4.4, (wr + 3.2) * math.cos(ang), w_cz + (wr + 3.2) * math.sin(ang))), mm_to_m(0.95), mm_to_m(0.70), segments=6)
    obj_helm = finish_bmesh_object(bm_helm, "FIT-HELM", col, mats["Mat_S2_CarriageOak"], smooth=True)
    _tag_part_ids(obj_helm, ["FIT-HELM"])

    bm_bin = bmesh.new()
    append_box_bm(bm_bin, pt_mm_to_m(bx, 0.0, bz_bin + 9.5), (mm_to_m(8.8), mm_to_m(10.0), mm_to_m(19.0)))
    obj_bin = finish_bmesh_object(bm_bin, "FIT-BINNACLE", col, mats["Mat_S2_WalnutWale"], smooth=False)
    _tag_part_ids(obj_bin, ["FIT-BINNACLE"])
    bm_bg = bmesh.new()
    bmesh.ops.create_icosphere(bm_bg, subdivisions=2, radius=mm_to_m(2.6), matrix=Matrix.Translation(Vector(pt_mm_to_m(bx + 2.8, 0.0, bz_bin + 19.2))))
    obj_bg = finish_bmesh_object(bm_bg, "FIT-BINNACLE-GLOW", col, mats["Mat_LanternGlow"], smooth=True)
    _tag_part_ids(obj_bg, ["FIT-BINNACLE"])

    # 6. Forecastle Belfry & Gleaming Antique-Brass Bell (FIT-BELFRY)
    bf = furn["belfry"]
    dk_fc = decks[bf["deckId"]]
    bfx = float(bf["xMm"])
    bfz = deck_z_at_mm(dk_fc, bfx, 0.0, hull.params_at_x(bfx).half_beam_mm) + 0.22
    bm_bf = bmesh.new()
    for sy in (-6.8, 6.8):
        append_box_bm(bm_bf, pt_mm_to_m(bfx, sy, bfz + 8.5), (mm_to_m(2.4), mm_to_m(2.4), mm_to_m(17.0)))
    append_box_bm(bm_bf, pt_mm_to_m(bfx, 0.0, bfz + 17.6), (mm_to_m(6.4), mm_to_m(18.5), mm_to_m(2.2)))
    append_box_bm(bm_bf, pt_mm_to_m(bfx, 0.0, bfz + 19.4), (mm_to_m(4.4), mm_to_m(14.8), mm_to_m(1.8)))
    obj_bf = finish_bmesh_object(bm_bf, "FIT-BELFRY", col, mats["Mat_S2_WalnutWale"], smooth=False)
    _tag_part_ids(obj_bf, ["FIT-BELFRY"])
    bm_bell = bmesh.new()
    append_tapered_cylinder_bm(bm_bell, Vector(pt_mm_to_m(bfx, 0.0, bfz + 15.8)), Vector(pt_mm_to_m(bfx, 0.0, bfz + 10.0)), mm_to_m(1.6), mm_to_m(3.9), segments=12)
    obj_bell = finish_bmesh_object(bm_bell, "FIT-BELFRY-BELL", col, mats["Mat_AntiqueBrass"], smooth=True)
    _tag_part_ids(obj_bell, ["FIT-BELFRY"])

    # 7. Three Raised Octagonal Mast Partner Collars Ready for Sprint 3 Masts
    mast_map = [
        ("SPR-MAST-FORE", "FIT-PARTNER-FORE", dk_fc),
        ("SPR-MAST-MAIN", "FIT-PARTNER-MAIN", dk_w),
        ("SPR-MAST-MIZZEN", "FIT-PARTNER-MIZZEN", dk_q),
    ]
    masts_by_id = {m["id"]: m for m in spec["mastsAndSpars"]["masts"]}
    for mid, pid, dk in mast_map:
        mast = masts_by_id[mid]
        sec0 = mast["sections"][0]
        z_dk = float(dk["zMidMm"])
        for _ in range(3):
            mx = mast_center_x_mm(mast, z_dk)
            z_dk = deck_z_at_mm(dk, mx, 0.0, hull.params_at_x(mx).half_beam_mm)
        t_s = (z_dk - float(sec0["zStartMm"])) / max(1.0, float(sec0["zEndMm"]) - float(sec0["zStartMm"]))
        r_m = 0.5 * lerp(float(sec0["baseDiaMm"]), float(sec0["tipDiaMm"]), t_s)
        z_dk_max = max(
            deck_z_at_mm(dk, mx + dx_m, 0.0, hull.params_at_x(mx + dx_m).half_beam_mm)
            for dx_m in (-(r_m + 5.0), 0.0, r_m + 5.0)
        )
        bm_mp = bmesh.new()
        append_tapered_cylinder_bm(bm_mp, Vector(pt_mm_to_m(mx, 0.0, z_dk_max + 0.22)), Vector(pt_mm_to_m(mx, 0.0, z_dk_max + 3.8)), mm_to_m(r_m + 4.8), mm_to_m(r_m + 4.0), segments=8)
        append_tapered_cylinder_bm(bm_mp, Vector(pt_mm_to_m(mx, 0.0, z_dk_max + 3.8)), Vector(pt_mm_to_m(mx, 0.0, z_dk_max + 6.8)), mm_to_m(r_m + 2.6), mm_to_m(r_m + 1.2), segments=8)
        obj_mp = finish_bmesh_object(bm_mp, pid, col, mats["Mat_S2_WalnutWale"], smooth=False)
        _tag_part_ids(obj_mp, [pid])

    _build_catheads_and_anchors(hull, col, mats)
    return col


def _build_catheads_and_anchors(
    hull: HullLines,
    col: bpy.types.Collection,
    mats: dict[str, bpy.types.Material],
) -> None:
    """Build catheads with sheaves and outboard bow anchors suspended by hemp catting tackles."""
    for s_tag, sign in (("P", 1.0), ("S", -1.0)):
        y_bow = hull.half_breadth_at(310.0, 210.0)
        cat_tip = (326.0, sign * (y_bow + 22.5), 214.0)
        bm_cat = bmesh.new()
        append_tapered_cylinder_bm(bm_cat, Vector(pt_mm_to_m(305.0, sign * (y_bow + 0.5), 210.0)), Vector(pt_mm_to_m(*cat_tip)), mm_to_m(3.2), mm_to_m(2.8), segments=4)
        obj_cat = finish_bmesh_object(bm_cat, f"FIT-CATHEAD-{s_tag}", col, mats["Mat_S2_WalnutWale"], smooth=False)
        _tag_part_ids(obj_cat, [f"FIT-CATHEAD-{s_tag}"])

        ax = 320.0
        ay_abs = max(hull.half_breadth_at(295.0, 180.0), hull.half_breadth_at(315.0, 195.0)) + 10.5
        ay = sign * ay_abs
        az = 188.0
        ring_pt = (ax + 4.0, ay, az + 17.5)
        bm_anc = bmesh.new()
        append_tapered_cylinder_bm(bm_anc, Vector(pt_mm_to_m(*ring_pt)), Vector(pt_mm_to_m(ax - 8.0, ay, az - 18.0)), mm_to_m(1.5), mm_to_m(2.0), segments=8)
        append_box_bm(
            bm_anc,
            pt_mm_to_m(ax + 3.0, ay, az + 14.5),
            (mm_to_m(26.0), mm_to_m(3.4), mm_to_m(3.6)),
            (0.0, math.radians(18.0), sign * math.radians(-28.0)),
        )
        arm_pts = [
            pt_mm_to_m(ax + 4.0, ay, az - 8.0),
            pt_mm_to_m(ax - 4.0, ay, az - 17.0),
            pt_mm_to_m(ax - 8.0, ay, az - 18.0),
            pt_mm_to_m(ax - 15.0, ay, az - 13.0),
            pt_mm_to_m(ax - 19.0, ay, az - 3.0),
        ]
        append_tube_along_points_bm(bm_anc, arm_pts, mm_to_m(1.65), mm_to_m(1.65), segments=6)
        obj_anc = finish_bmesh_object(bm_anc, f"FIT-ANCHOR-{s_tag}", col, mats["Mat_CannonMetal"], smooth=True)
        _tag_part_ids(obj_anc, [f"FIT-ANCHOR-{s_tag}"])

        bm_tack = bmesh.new()
        cat_sheave = (324.5, sign * (y_bow + 20.5), 212.5)
        for dx_t in (-0.9, 0.9):
            append_tapered_cylinder_bm(
                bm_tack,
                Vector(pt_mm_to_m(ring_pt[0] + dx_t, ring_pt[1], ring_pt[2] - 0.5)),
                Vector(pt_mm_to_m(cat_sheave[0] + dx_t, cat_sheave[1], cat_sheave[2] + 0.5)),
                mm_to_m(0.65),
                mm_to_m(0.65),
                segments=6,
            )
        obj_tack = finish_bmesh_object(bm_tack, f"FIT-ANCHOR-TACKLE-{s_tag}", col, mats["Mat_S2_HempRope"], smooth=True)
        _tag_part_ids(obj_tack, [f"FIT-ANCHOR-{s_tag}"])
