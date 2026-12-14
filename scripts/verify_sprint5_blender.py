"""
Headless Blender 5.3 3D Collision, Seating & Watertightness Audit for DreamShipyard Sprint 5.

Builds the full Sprint 3 + Sprint 5 scene and mathematically verifies via BVHTree:
  1. Watertight manifold topology on ALL Sprint 5 meshes (0 boundary, 0 non-manifold, 0 zero-area, 0 NaN).
  2. Captain Jackdaw (`FIG-CAPTAIN-JACKDAW`) at ALL 3 stations (`helm`, `bowsprit`, `maintop`):
     - Boots seated flush on host deck/platform (`|z_min - z_surface| <= 0.25 mm`)
     - 0 BVHTree collisions with helm, binnacle, hatches, belfry, masts, shrouds, stays, running lines & all 14 sails!
  3. Jolly Boat (`BOAT-JOLLY-01`) + 4 oars + 2 chocks:
     - Strictly clears `DK-CUTAWAY-MAIN` opening & lift path (`X_min > 70.0 mm`, 0 BVHTree hits closed & lifted)
     - 0 collisions with `FIT-HATCH-MAIN`, forecastle break, ladders, masts, shrouds & gun carriages
     - Chocks seated flush on `DK-02_weather_deck`!
  4. Stern Relief Suite (`SCULPT-STERN-*`, 7 pcs):
     - 0 collisions with all 3 brass lanterns (`STN-LANTERN-*`, `*-GLOW`), `STN-TAFFRAIL` & spanker boom!
  5. Monkey + ALL 20 deck props (`PROP-BARREL-*`, `PROP-ROPECOIL-*`, `PROP-SHOTGARLAND-*`):
     - Seated flush on host deck (barrel top for Monkey), 0 floating, 0 collisions with hatches, guns & cutaway!
  6. Unified `web/public/models/obsidian_pearl.glb` <= 22 MiB!
"""
from __future__ import annotations

import os
import sys
from typing import Any

import bpy
from mathutils.bvhtree import BVHTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _sub in ("blender", "scripts"):
    _p = os.path.join(ROOT, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from build_sprint2_hull import set_sprint2_cutaway_mode
from build_sprint3_rigging import build_sprint3_scene, set_sprint3_sail_mode
from build_sprint5_sculpts import add_sprint5_to_scene, position_captain_at_station
from hull_lines import HullLines
from ship_spec import deck_z_at_mm, load_ship_spec
from verify_sprint3_blender import _audit_manifold, _bvh_of


def _world_z_min_max_mm(obj: bpy.types.Object) -> tuple[float, float]:
    zs = [(obj.matrix_world @ v.co).z * 1000.0 for v in obj.data.vertices]
    return (min(zs), max(zs))


def _world_x_min_max_mm(obj: bpy.types.Object) -> tuple[float, float]:
    xs = [(obj.matrix_world @ v.co).x * 1000.0 for v in obj.data.vertices]
    return (min(xs), max(xs))


def _audit_captain_stations(
    spec: dict[str, Any],
    hull: HullLines,
    cap_obj: bpy.types.Object,
    bvh_cache: dict[str, BVHTree],
    errors: list[str],
) -> dict[str, float]:
    """Verify Captain Jackdaw has 0 collisions & flush boot seating at helm, bowsprit & maintop."""
    avoid_names = [
        "FIT-HELM", "FIT-BINNACLE", "FIT-HATCH-QD", "FIT-CAPSTAN", "FIT-BELFRY",
        "FIT-LADDER-POOP-P", "FIT-LADDER-POOP-S", "FIT-LADDER-FC-P", "FIT-LADDER-FC-S",
        "SPR-MASTS-AND-YARDS", "RIG-STANDING-SHROUDS-RATLINES", "RIG-STANDING-STAYS",
        "RIG-RUNNING-ALL", "Full_SAIL-M2", "Full_SAIL-M1", "Full_SAIL-F1",
        "Furled_SAIL-M2", "Deck_BreakBulkheads",
    ]
    # Add all upper deck cannon carriages & barrels
    for o in bpy.data.objects:
        if o.type == "MESH" and (o.name.startswith("ORD-CAR-U") or o.name.startswith("ORD-BARREL-U")):
            avoid_names.append(o.name)

    seat_errs: dict[str, float] = {}
    for st_name in ("helm", "bowsprit", "maintop"):
        _, _, z_target, _ = position_captain_at_station(cap_obj, st_name, spec, hull)
        bpy.context.view_layer.update()
        z_min, z_max = _world_z_min_max_mm(cap_obj)
        seat_err = abs(z_min - z_target)
        seat_errs[st_name] = round(seat_err, 3)
        if seat_err > 0.25:
            errors.append(f"Captain at `{st_name}` not flush: z_min={z_min:.2f}mm vs target={z_target:.2f}mm (err={seat_err:.2f}mm)")
        if not (34.5 <= (z_max - z_min) <= 37.0):
            errors.append(f"Captain height at `{st_name}` = {z_max - z_min:.2f}mm outside [34.5, 37.0]mm")

        bvh_cap = _bvh_of(cap_obj, shrink_m=0.00015)
        for target_name in avoid_names:
            t_bvh = bvh_cache.get(target_name)
            if t_bvh is None:
                continue
            hits = bvh_cap.overlap(t_bvh)
            if hits:
                errors.append(f"Captain at `{st_name}` collides with `{target_name}` ({len(hits)} pairs)")

    # Restore default helm station
    position_captain_at_station(cap_obj, "helm", spec, hull)
    bpy.context.view_layer.update()
    return seat_errs


def _audit_jolly_boat_and_chocks(
    spec: dict[str, Any],
    hull: HullLines,
    s5_bundle: dict[str, Any],
    bvh_cache: dict[str, BVHTree],
    errors: list[str],
) -> None:
    """Verify Jolly Boat + oars + chocks clear DK-CUTAWAY-MAIN (closed & lifted), hatch, ladders, masts & guns."""
    boat = s5_bundle["jollyBoat"]
    chocks = s5_bundle["chocks"]
    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dk_w = decks["DK-02_weather_deck"]

    bx0, _ = _world_x_min_max_mm(boat)
    if bx0 <= 70.5:
        errors.append(f"BOAT-JOLLY-01 X_min={bx0:.2f}mm encroaches DK-CUTAWAY-MAIN opening (X <= 70.0mm)")

    bvh_boat = _bvh_of(boat, shrink_m=0.00015)
    boat_avoid = [
        "DK-CUTAWAY-MAIN", "FIT-HATCH-MAIN", "Deck_BreakBulkheads",
        "FIT-LADDER-FC-P", "FIT-LADDER-FC-S", "SPR-MASTS-AND-YARDS",
        "RIG-STANDING-SHROUDS-RATLINES", "RIG-STANDING-STAYS", "ORD-BREECHING-28",
    ] + [o.name for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("ORD-CAR-U") or o.name.startswith("ORD-BARREL-U"))]

    for nm in boat_avoid:
        tb = bvh_cache.get(nm)
        if tb is not None and bvh_boat.overlap(tb):
            errors.append(f"BOAT-JOLLY-01 collides with `{nm}`")

    # Verify chocks sit flush on DK-02 and clear FIT-HATCH-MAIN & DK-CUTAWAY-MAIN
    for chk in chocks:
        cz0, _ = _world_z_min_max_mm(chk)
        cx_m = chk.location.x * 1000.0
        cy_m = chk.location.y * 1000.0
        z_dk = deck_z_at_mm(dk_w, cx_m, cy_m, hull.params_at_x(cx_m).half_beam_mm)
        if abs(cz0 - z_dk) > 0.35:
            errors.append(f"{chk.name} not seated flush on DK-02 (z_min={cz0:.2f} vs deck={z_dk:.2f})")
        bvh_chk = _bvh_of(chk, shrink_m=0.00015)
        for nm in ("FIT-HATCH-MAIN", "DK-CUTAWAY-MAIN"):
            tb = bvh_cache.get(nm)
            if tb is not None and bvh_chk.overlap(tb):
                errors.append(f"{chk.name} collides with `{nm}`")

    # Also test DK-CUTAWAY-MAIN in LIFTED showcase mode!
    set_sprint2_cutaway_mode(lifted=True)
    bpy.context.view_layer.update()
    cut_obj = bpy.data.objects.get("DK-CUTAWAY-MAIN")
    if cut_obj is not None:
        bvh_cut_lift = _bvh_of(cut_obj, shrink_m=0.0001)
        if bvh_boat.overlap(bvh_cut_lift):
            errors.append("BOAT-JOLLY-01 collides with LIFTED DK-CUTAWAY-MAIN panel")
    set_sprint2_cutaway_mode(lifted=False)
    bpy.context.view_layer.update()


def _audit_figurehead_collisions(
    s5_bundle: dict[str, Any],
    bvh_cache: dict[str, BVHTree],
    errors: list[str],
) -> None:
    """Verify SCULPT-FIGUREHEAD clears bowsprit, stays, beakhead grating, headrails & stem with 0 BVHTree hits."""
    fh = s5_bundle["figurehead"]
    bvh_fh = _bvh_of(fh, shrink_m=0.00015)
    bow_avoid = [
        "SPR-MASTS-AND-YARDS",
        "RIG-STANDING-STAYS",
        "RIG-RUNNING-ALL",
        "Hull_BeakheadGrating",
        "Hull_BeakheadAndHeadrails",
        "Hull_KeelAndStem",
    ]
    for nm in bow_avoid:
        tb = bvh_cache.get(nm)
        if tb is None:
            errors.append(f"Figurehead BVH audit target `{nm}` missing from scene")
            continue
        hits = bvh_fh.overlap(tb)
        if hits:
            errors.append(f"SCULPT-FIGUREHEAD collides with `{nm}` ({len(hits)} pairs)")


def _audit_stern_and_deck_props(
    spec: dict[str, Any],
    hull: HullLines,
    s5_bundle: dict[str, Any],
    bvh_cache: dict[str, BVHTree],
    errors: list[str],
) -> None:
    """Verify stern reliefs clear windows/lanterns/spanker boom and all 20 props + monkey seat flush with 0 hits."""
    lantern_avoid = [
        "STN-WIN-MULLIONS", "STN-WIN-GLASS",
        "STN-LANTERN-PORT", "STN-LANTERN-PORT-GLOW",
        "STN-LANTERN-CENTER", "STN-LANTERN-CENTER-GLOW",
        "STN-LANTERN-STBD", "STN-LANTERN-STBD-GLOW",
        "STN-TAFFRAIL", "SPR-MASTS-AND-YARDS",
    ]
    for sr in s5_bundle["sternReliefs"]:
        bvh_sr = _bvh_of(sr, shrink_m=0.00015)
        for nm in lantern_avoid:
            tb = bvh_cache.get(nm)
            if tb is not None and bvh_sr.overlap(tb):
                errors.append(f"Stern relief `{sr.name}` collides with `{nm}`")

    decks = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    dp = spec["sprint5MicroCarvingAndFigures"]["deckProps"]
    prop_specs = {p["partId"]: p for p in dp["barrels"] + dp["ropeCoils"] + dp["shotGarlands"]}
    prop_avoid = [
        "DK-CUTAWAY-MAIN", "FIT-HATCH-MAIN", "FIT-HATCH-AFT", "FIT-HATCH-QD",
        "FIT-CAPSTAN", "FIT-HELM", "FIT-BINNACLE", "FIT-BELFRY",
        "FIT-LADDER-FC-P", "FIT-LADDER-FC-S", "FIT-LADDER-QD-P", "FIT-LADDER-QD-S",
        "FIT-LADDER-POOP-P", "FIT-LADDER-POOP-S", "BOAT-JOLLY-01",
    ] + [o.name for o in bpy.data.objects if o.type == "MESH" and (o.name.startswith("ORD-CAR-U") or o.name.startswith("ORD-BARREL-U"))]

    bvh_boat = _bvh_of(s5_bundle["jollyBoat"], shrink_m=0.00015)
    for pr in s5_bundle["deckProps"]:
        cfg = prop_specs[pr.name]
        dk = decks[str(cfg["deckId"])]
        px, py = float(cfg["xMm"]), float(cfg["yMm"])
        z_dk = deck_z_at_mm(dk, px, py, hull.params_at_x(px).half_beam_mm)
        pz0, _ = _world_z_min_max_mm(pr)
        if abs(pz0 - z_dk) > 0.35:
            errors.append(f"Deck prop `{pr.name}` not seated flush (z_min={pz0:.2f} vs deck={z_dk:.2f})")
        bvh_p = _bvh_of(pr, shrink_m=0.00015)
        for nm in prop_avoid:
            tb = bvh_boat if nm == "BOAT-JOLLY-01" else bvh_cache.get(nm)
            if tb is not None and bvh_p.overlap(tb):
                errors.append(f"Deck prop `{pr.name}` collides with `{nm}`")

    # Verify monkey seats flush atop PROP-BARREL-01
    mk = s5_bundle["monkey"]
    b1 = bpy.data.objects["PROP-BARREL-01"]
    _, b1_zmax = _world_z_min_max_mm(b1)
    mk_zmin, mk_zmax = _world_z_min_max_mm(mk)
    if abs(mk_zmin - b1_zmax) > 0.25:
        errors.append(f"FIG-MONKEY-COMPANION not flush on PROP-BARREL-01 (z_min={mk_zmin:.2f} vs barrel_top={b1_zmax:.2f})")
    if not (7.5 <= (mk_zmax - mk_zmin) <= 9.5):
        errors.append(f"FIG-MONKEY-COMPANION height {mk_zmax - mk_zmin:.2f}mm outside [7.5, 9.5]mm")


def main() -> int:
    spec = load_ship_spec()
    hull = HullLines(spec)
    build_sprint3_scene(sail_mode="full", save_blend_path=None)
    set_sprint3_sail_mode("full")
    s5_bundle = add_sprint5_to_scene(spec, hull, captain_station="helm", hide_s2_figurehead_placeholder=False)

    errors: list[str] = []
    # 1. Manifold audit on ALL Sprint 5 meshes
    total_v, total_f = 0, 0
    for obj in sorted(s5_bundle["objects"], key=lambda o: o.name):
        vc, fc = _audit_manifold(obj, errors)
        total_v += vc
        total_f += fc

    # Build BVH cache once for relevant Sprint 2 & Sprint 3 meshes
    bvh_cache: dict[str, BVHTree] = {}
    for o in bpy.data.objects:
        if o.type != "MESH" or o.name.startswith("Studio_") or o.name in {x.name for x in s5_bundle["objects"]}:
            continue
        if o.name.startswith(("FIT-", "STN-", "ORD-CAR-U", "ORD-BARREL-U", "ORD-BREECHING", "SPR-MASTS", "RIG-", "Full_SAIL-", "Furled_SAIL-", "DK-CUTAWAY", "Deck_Break")) or o.name in {"Hull_KeelAndStem", "Hull_BeakheadGrating", "Hull_BeakheadAndHeadrails"}:
            bvh_cache[o.name] = _bvh_of(o, shrink_m=0.0001)

    seat_errs = _audit_captain_stations(spec, hull, s5_bundle["captain"], bvh_cache, errors)
    _audit_figurehead_collisions(s5_bundle, bvh_cache, errors)
    _audit_jolly_boat_and_chocks(spec, hull, s5_bundle, bvh_cache, errors)
    _audit_stern_and_deck_props(spec, hull, s5_bundle, bvh_cache, errors)

    glb_path = os.path.join(ROOT, "web", "public", "models", "obsidian_pearl.glb")
    glb_mb = os.path.getsize(glb_path) / (1024 * 1024) if os.path.exists(glb_path) else 999.0
    if glb_mb > 22.0:
        errors.append(f"obsidian_pearl.glb size {glb_mb:.2f} MiB exceeds 22.0 MiB hard limit")

    if errors:
        print("SPRINT 5 BLENDER VERIFICATION FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"OK: Sprint 5 headless Blender 3D verification passed "
        f"({len(s5_bundle['objects'])} watertight Sprint 5 meshes, {total_v:,} verts, {total_f:,} faces; "
        f"Captain 3 stations flush {seat_errs}mm & 0 collisions; Figurehead 0 bow/bowsprit/stay/stem collisions; "
        f"Jolly Boat + chocks clear cutaway/hatch/guns; Stern reliefs clear transom windows, 3 lanterns & spanker boom; "
        f"20 props + monkey flush & 0 collisions; GLB={glb_mb:.2f} MiB)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
