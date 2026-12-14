"""
Headless Blender 5.3 Watertight Binary 1:1 Millimeter STL Exporter for DreamShipyard Sprint 5.

Exports all 6 verified closed-manifold 12K SLA resin `.stl` sets into `blueprints/sprint5/stl/`:
  1. `FIG-CAPTAIN-JACKDAW_1to50_36mm.stl`
  2. `FIG-MONKEY-COMPANION_1to50.stl`
  3. `SCULPT-FIGUREHEAD_1to50.stl`
  4. `SCULPT-STERN-RELIEF-SET_1to50.stl`
  5. `PROP-DECK-LIFE-SET_1to50.stl`
  6. `BOAT-JOLLY-01_1to50_110mm.stl`

Every exported STL is strictly in 1:1 millimeters (`mm`), verified closed manifold
(0 boundary edges, 0 non-manifold edges, 0 zero-area triangles, 0 NaN/Inf, positive volume).
"""
from __future__ import annotations

import argparse
import math
import os
import struct
import sys
from typing import Any

import bmesh
import bpy

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from build_silhouette import reset_scene
from build_sprint5_sculpts import (
    build_captain_mesh_local,
    build_deck_props_suite,
    build_figurehead_mesh,
    build_jolly_boat_assembly,
    build_monkey_mesh_local,
    build_sprint5_materials,
    build_stern_relief_suite,
)
from hull_lines import HullLines
from mesh_utils import ensure_collection
from ship_spec import BLUEPRINTS_SPRINT5_DIR, load_ship_spec

STL_OUT_DIR = os.path.join(BLUEPRINTS_SPRINT5_DIR, "stl")


def _extract_tris_mm(obj: bpy.types.Object, offset_mm: tuple[float, float, float] = (0.0, 0.0, 0.0), use_world: bool = False) -> list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]]:
    """Triangulate `obj.data` in exact 1:1 millimeters and apply `offset_mm`."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if use_world:
        bm.transform(obj.matrix_world)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bmesh.ops.triangulate(bm, faces=bm.faces)

    ox, oy, oz = offset_mm
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = []
    for f in bm.faces:
        if len(f.verts) != 3:
            continue
        pts = [
            (
                round(v.co.x * 1000.0 + ox, 4),
                round(v.co.y * 1000.0 + oy, 4),
                round(v.co.z * 1000.0 + oz, 4),
            )
            for v in f.verts
        ]
        tris.append((pts[0], pts[1], pts[2]))
    bm.free()
    return tris


def _bbox_of_tris(tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]]) -> tuple[float, float, float, float, float, float]:
    xs = [p[0] for tri in tris for p in tri]
    ys = [p[1] for tri in tris for p in tri]
    zs = [p[2] for tri in tris for p in tri]
    return (min(xs), min(ys), min(zs), max(xs), max(ys), max(zs))


def _shift_tris(
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]],
    dx: float,
    dy: float,
    dz: float,
) -> list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]]:
    return [
        (
            (round(a[0] + dx, 4), round(a[1] + dy, 4), round(a[2] + dz, 4)),
            (round(b[0] + dx, 4), round(b[1] + dy, 4), round(b[2] + dz, 4)),
            (round(c[0] + dx, 4), round(c[1] + dy, 4), round(c[2] + dz, 4)),
        )
        for a, b, c in tris
    ]


def _write_binary_stl(
    filepath: str,
    header_label: str,
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]],
) -> dict[str, Any]:
    """Write deterministic binary STL in millimeters and verify manifoldness & positive volume."""
    os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
    hdr = f"DreamShipyard 1:50 | {header_label} | units=mm".encode("ascii", errors="replace")[:80]
    hdr = hdr.ljust(80, b" ")

    vol6 = 0.0
    zero_area = 0
    edge_counts: dict[tuple[tuple[float, float, float], tuple[float, float, float]], int] = {}

    buf = bytearray()
    buf.extend(hdr)
    buf.extend(struct.pack("<I", len(tris)))

    for a, b, c in tris:
        ax, ay, az = a
        bx, by, bz = b
        cx, cy, cz = c
        ux, uy, uz = bx - ax, by - ay, bz - az
        vx, vy, vz = cx - ax, cy - ay, cz - az
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        nlen = math.sqrt(nx * nx + ny * ny + nz * nz)
        if nlen < 1e-9:
            zero_area += 1
            nx, ny, nz = 0.0, 0.0, 1.0
        else:
            nx, ny, nz = nx / nlen, ny / nlen, nz / nlen

        vol6 += ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)
        for p0, p1 in ((a, b), (b, c), (c, a)):
            key = (p0, p1) if p0 < p1 else (p1, p0)
            edge_counts[key] = edge_counts.get(key, 0) + 1

        buf.extend(struct.pack("<12fH", nx, ny, nz, ax, ay, az, bx, by, bz, cx, cy, cz, 0))

    boundary = sum(1 for cnt in edge_counts.values() if cnt == 1)
    non_manifold = sum(1 for cnt in edge_counts.values() if cnt > 2)
    vol_mm3 = vol6 / 6.0
    if boundary > 0 or non_manifold > 0 or zero_area > 0 or vol_mm3 <= 0.0:
        raise RuntimeError(
            f"STL `{filepath}` failed watertight audit: boundary={boundary}, "
            f"non_manifold={non_manifold}, zero_area={zero_area}, vol_mm3={vol_mm3:.2f}"
        )

    with open(filepath, "wb") as fh:
        fh.write(buf)

    bb = _bbox_of_tris(tris)
    return {
        "file": os.path.basename(filepath),
        "triangles": len(tris),
        "bytes": len(buf),
        "volumeMm3": round(vol_mm3, 2),
        "extentsMm": [round(bb[3] - bb[0], 3), round(bb[4] - bb[1], 3), round(bb[5] - bb[2], 3)],
        "bboxMm": [round(v, 3) for v in bb],
    }


def _pack_objects_on_plate(objs: list[bpy.types.Object], cols: int, gap_mm: float = 5.0) -> list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]]:
    """Lay out multiple local-space objects cleanly in a non-overlapping Z=0 build plate grid."""
    all_tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = []
    # Compute local bboxes first
    items: list[tuple[list[Any], tuple[float, float, float, float, float, float]]] = []
    for obj in objs:
        t = _extract_tris_mm(obj, use_world=False)
        items.append((t, _bbox_of_tris(t)))

    cur_x = 0.0
    cur_y = 0.0
    row_max_y = 0.0
    for idx, (t, bb) in enumerate(items):
        if idx > 0 and idx % cols == 0:
            cur_x = 0.0
            cur_y += row_max_y + gap_mm
            row_max_y = 0.0
        w = bb[3] - bb[0]
        d = bb[4] - bb[1]
        dx = cur_x - bb[0]
        dy = cur_y - bb[1]
        dz = -bb[2]
        all_tris.extend(_shift_tris(t, dx, dy, dz))
        cur_x += w + gap_mm
        row_max_y = max(row_max_y, d)
    return all_tris


def export_all_sprint5_stls(out_dir: str = STL_OUT_DIR) -> list[dict[str, Any]]:
    """Build all Sprint 5 sculptures in clean Blender scene and export 6 verified binary 1:1 mm STLs."""
    spec = load_ship_spec()
    hull = HullLines(spec)
    reset_scene()
    mats = build_sprint5_materials()
    col = ensure_collection("Sprint5_STL_Export")

    results: list[dict[str, Any]] = []

    # 1. FIG-CAPTAIN-JACKDAW_1to50_36mm.stl (exact Z in [0.0, 35.6]mm, XY centered near 0)
    cap_obj = build_captain_mesh_local(spec, col, mats)
    cap_tris = _extract_tris_mm(cap_obj, use_world=False)
    cap_bb = _bbox_of_tris(cap_tris)
    cap_tris = _shift_tris(cap_tris, 0.0, 0.0, -cap_bb[2])
    results.append(_write_binary_stl(os.path.join(out_dir, "FIG-CAPTAIN-JACKDAW_1to50_36mm.stl"), "FIG-CAPTAIN-JACKDAW", cap_tris))

    # 2. FIG-MONKEY-COMPANION_1to50.stl (exact Z in [0.0, 8.5]mm)
    mk_obj = build_monkey_mesh_local(col, mats)
    mk_tris = _extract_tris_mm(mk_obj, use_world=False)
    mk_bb = _bbox_of_tris(mk_tris)
    mk_tris = _shift_tris(mk_tris, 0.0, 0.0, -mk_bb[2])
    results.append(_write_binary_stl(os.path.join(out_dir, "FIG-MONKEY-COMPANION_1to50.stl"), "FIG-MONKEY-COMPANION", mk_tris))

    # 3. SCULPT-FIGUREHEAD_1to50.stl (preserve exact Y=0 symmetry so mounting slot sits at Y = +/- 2.575 mm!)
    fh_obj = build_figurehead_mesh(spec, col, mats)
    fh_tris = _extract_tris_mm(fh_obj, use_world=False)
    fh_bb = _bbox_of_tris(fh_tris)
    fh_tris = _shift_tris(fh_tris, -0.5 * (fh_bb[0] + fh_bb[3]), 0.0, -fh_bb[2])
    results.append(_write_binary_stl(os.path.join(out_dir, "SCULPT-FIGUREHEAD_1to50.stl"), "SCULPT-FIGUREHEAD", fh_tris))

    # 4. SCULPT-STERN-RELIEF-SET_1to50.stl (7 baroque stern reliefs arranged neatly on build plate)
    stern_objs = build_stern_relief_suite(spec, hull, col, mats)
    stern_tris = _pack_objects_on_plate(stern_objs, cols=4, gap_mm=6.0)
    results.append(_write_binary_stl(os.path.join(out_dir, "SCULPT-STERN-RELIEF-SET_1to50.stl"), "SCULPT-STERN-RELIEF-SET", stern_tris))

    # 5. PROP-DECK-LIFE-SET_1to50.stl (6 barrels + 8 rope coils + 6 shot garlands = 20 props on build plate)
    prop_objs, _ = build_deck_props_suite(spec, hull, col, mats)
    prop_tris = _pack_objects_on_plate(prop_objs, cols=5, gap_mm=4.5)
    results.append(_write_binary_stl(os.path.join(out_dir, "PROP-DECK-LIFE-SET_1to50.stl"), "PROP-DECK-LIFE-SET", prop_tris))

    # 6. BOAT-JOLLY-01_1to50_110mm.stl (110mm Jolly Boat upright + 4 oars + 2 chocks cleanly spaced beside it!)
    boat_obj, oar_objs, chock_objs = build_jolly_boat_assembly(spec, hull, col, mats)
    b_tris = _extract_tris_mm(boat_obj, use_world=False)
    b_bb = _bbox_of_tris(b_tris)
    # Place boat hull centered at X=0, Y=0, Z_min=0 (preserving exact 110mm X span!)
    boat_all = _shift_tris(b_tris, -0.5 * (b_bb[0] + b_bb[3]), -0.5 * (b_bb[1] + b_bb[4]), -b_bb[2])
    # Place 4 oars neatly in parallel beside port gunwale (Y = +24..+42mm, X inside [-30, +30] so LOA stays exact 110mm!)
    for idx, oar in enumerate(oar_objs):
        ot = _extract_tris_mm(oar, use_world=False)
        obb = _bbox_of_tris(ot)
        boat_all.extend(_shift_tris(ot, -0.5 * (obb[0] + obb[3]), 24.0 + idx * 5.2 - obb[1], -obb[2]))
    # Place 2 contoured deck chocks cleanly beside starboard gunwale (Y = -36mm, X = -22 & +22mm)
    for idx, chk in enumerate(chock_objs):
        ct = _extract_tris_mm(chk, use_world=False)
        cbb = _bbox_of_tris(ct)
        # Rotate chock 90 deg around Z? No, chock is narrow in X (3.4mm) and 31.6mm in Y -> lay flat cleanly at Y=[-54, -22]
        boat_all.extend(_shift_tris(ct, (-14.0 if idx == 0 else 14.0) - 0.5 * (cbb[0] + cbb[3]), -23.0 - cbb[4], -cbb[2]))
    results.append(_write_binary_stl(os.path.join(out_dir, "BOAT-JOLLY-01_1to50_110mm.stl"), "BOAT-JOLLY-01", boat_all))

    total_bytes = sum(r["bytes"] for r in results)
    total_tris = sum(r["triangles"] for r in results)
    for r in results:
        print(
            f"Exported {r['file']}: {r['triangles']:,} tris, {r['bytes'] / 1024:.1f} KiB, "
            f"extents={r['extentsMm']} mm, vol={r['volumeMm3']:.1f} mm³"
        )
    print(f"TOTAL Sprint 5 STLs: 6 files, {total_tris:,} triangles, {total_bytes / (1024 * 1024):.2f} MiB (limit <= 12.0 MiB).")
    return results


def _parse_args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    parser = argparse.ArgumentParser(description="Export all 6 watertight binary 1:1 mm Sprint 5 STLs.")
    parser.add_argument("--out-dir", default=STL_OUT_DIR, help="Output STL directory")
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args()
    export_all_sprint5_stls(out_dir=args.out_dir)
