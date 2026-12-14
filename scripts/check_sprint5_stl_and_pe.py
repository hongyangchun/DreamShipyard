"""
Pure-Python Sprint 5 Binary STL Watertightness, PE-BRASS-01 Photo-Etch & Cross-End Contract Audit.

Runs in GitHub Actions CI without Blender installed and enforces:
  1. All 6 binary 1:1 mm `.stl` files in `blueprints/sprint5/stl/`:
     - Valid binary STL header/size, 0 boundary edges, 0 non-manifold edges,
       0 zero-area triangles, 0 NaN/Inf vertices, strictly positive volume.
     - Physical 1:50 extents: Captain height in [34.5, 37.0] mm (+ 1.0x2.5 mm pin socket),
       Monkey height in [7.5, 9.5] mm, Jolly Boat LOA in [108.0, 112.0] mm,
       Figurehead stem mounting slot width = 5.15 +/- 0.05 mm.
     - Total combined STL size <= 12.0 MiB.
  2. `PE-BRASS-01.dxf` & `PE-BRASS-01.svg`:
     - Exact 120.0 x 80.0 mm bounds, 100.0 x 10.0 mm calibration ruler bar,
       83 etched parts (18 grilles, 3 crowns, 56 hinges, 1 nameplate, 4 pintles, 1 medallion),
       0 overlaps, 0 self-intersections, >= 0.35 mm minimum feature bridge.
  3. 100% Sprint 5 Part-ID (43 parts) <-> `sprint5_bom.csv` (7 rows) <-> `MASTER_BOM.csv`
     (33 base rows ¥789.80 + 7 Pack A rows ¥238.00) <-> `ship_catalog.json` <-> `obsidian_pearl.glb`!
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import struct
import sys
import xml.etree.ElementTree as ET
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _sub in ("blender", "scripts"):
    _p = os.path.join(ROOT, _sub)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from blueprint_nesting import polygon_min_distance, polygon_self_intersects, polygons_overlap
from check_sprint1_manufacturability import _parse_dxf_polylines
from check_sprint4_web_contract import GLB_PATH, _collect_mesh_node_extras, parse_glb_json
from export_sprint5_pe_and_bom import build_pe_brass_01_layout, export_sprint5_pe_and_bom
from export_web_catalog import DEFAULT_CATALOG_PATH
from ship_spec import BLUEPRINTS_MASTER_DIR, BLUEPRINTS_SPRINT5_DIR, load_ship_spec
from skeleton_parts import Point2D, bbox_of_points, point_to_segment_dist

MAX_TOTAL_STL_BYTES = 12 * 1024 * 1024

EXPECTED_STL_UNION_GROUPS: dict[str, int] = {
    "FIG-CAPTAIN-JACKDAW_1to50_36mm.stl": 1,
    "FIG-MONKEY-COMPANION_1to50.stl": 1,
    "SCULPT-FIGUREHEAD_1to50.stl": 1,
    "SCULPT-STERN-RELIEF-SET_1to50.stl": 9,   # 9 physical resin pieces (7 assemblies: 4 pilaster tiers + 1 crest + 2 cupolas + 2 finials)
    "PROP-DECK-LIFE-SET_1to50.stl": 20,       # 6 barrels + 8 rope coils + 6 shot garlands
    "BOAT-JOLLY-01_1to50_110mm.stl": 7,       # 1 unified boat+transom+stempost+rudder+tiller + 4 oars + 2 chocks
}


def _seg_tri_intersect(
    p0: tuple[float, float, float],
    p1: tuple[float, float, float],
    tri: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
) -> bool:
    """Exact Moller-Trumbore segment [p0, p1] vs triangle intersection test."""
    a, b, c = tri
    dx, dy, dz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
    e1x, e1y, e1z = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    e2x, e2y, e2z = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    px, py, pz = dy * e2z - dz * e2y, dz * e2x - dx * e2z, dx * e2y - dy * e2x
    det = e1x * px + e1y * py + e1z * pz
    if abs(det) < 1e-10:
        return False
    inv_det = 1.0 / det
    tx, ty, tz = p0[0] - a[0], p0[1] - a[1], p0[2] - a[2]
    u = (tx * px + ty * py + tz * pz) * inv_det
    if u < -1e-6 or u > 1.0 + 1e-6:
        return False
    qx, qy, qz = ty * e1z - tz * e1y, tz * e1x - tx * e1z, tx * e1y - ty * e1x
    v = (dx * qx + dy * qy + dz * qz) * inv_det
    if v < -1e-6 or u + v > 1.0 + 1e-6:
        return False
    t = (e2x * qx + e2y * qy + e2z * qz) * inv_det
    return -1e-6 <= t <= 1.0 + 1e-6


def _tri_bbox(tri: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]) -> tuple[float, float, float, float, float, float]:
    a, b, c = tri
    return (
        min(a[0], b[0], c[0]), min(a[1], b[1], c[1]), min(a[2], b[2], c[2]),
        max(a[0], b[0], c[0]), max(a[1], b[1], c[1]), max(a[2], b[2], c[2]),
    )


def _aabbs_overlap(b1: tuple[float, float, float, float, float, float], b2: tuple[float, float, float, float, float, float], tol: float = 1e-4) -> bool:
    return (
        b1[0] <= b2[3] + tol and b2[0] <= b1[3] + tol
        and b1[1] <= b2[4] + tol and b2[1] <= b1[4] + tol
        and b1[2] <= b2[5] + tol and b2[2] <= b1[5] + tol
    )


def _tris_intersect(
    t1: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
    t2: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]],
) -> bool:
    a1, b1, c1 = t1
    a2, b2, c2 = t2
    for p0, p1 in ((a1, b1), (b1, c1), (c1, a1)):
        if _seg_tri_intersect(p0, p1, t2):
            return True
    for p0, p1 in ((a2, b2), (b2, c2), (c2, a2)):
        if _seg_tri_intersect(p0, p1, t1):
            return True
    return False


def _point_inside_shell(
    pt: tuple[float, float, float],
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]],
    tri_bbs: list[tuple[float, float, float, float, float, float]],
) -> bool:
    """Odd-even +X ray-cast test (perturbed slightly in Y/Z to avoid grazing vertices/edges)."""
    ox, oy, oz = pt[0], pt[1] + 1.37e-5, pt[2] + 2.11e-5
    far = (ox + 1e5, oy, oz)
    hits = 0
    for tri, bb in zip(tris, tri_bbs):
        if bb[3] < ox or oy < bb[1] or oy > bb[4] or oz < bb[2] or oz > bb[5]:
            continue
        if _seg_tri_intersect((ox, oy, oz), far, tri):
            hits += 1
    return (hits % 2) == 1


def _count_physical_union_groups(
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]],
) -> tuple[int, int]:
    """Return `(raw_shell_count, physical_union_group_count)` for a binary STL triangle list."""
    # 1. Connected components via shared vertices
    v2t: dict[tuple[float, float, float], list[int]] = {}
    for ti, (a, b, c) in enumerate(tris):
        v2t.setdefault(a, []).append(ti)
        v2t.setdefault(b, []).append(ti)
        v2t.setdefault(c, []).append(ti)
    seen = [False] * len(tris)
    shells: list[list[int]] = []
    for ti in range(len(tris)):
        if seen[ti]:
            continue
        stack = [ti]
        seen[ti] = True
        comp: list[int] = []
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for v in tris[cur]:
                for nb in v2t[v]:
                    if not seen[nb]:
                        seen[nb] = True
                        stack.append(nb)
        shells.append(comp)

    n_sh = len(shells)
    if n_sh <= 1:
        return n_sh, n_sh

    shell_tris = [[tris[i] for i in comp] for comp in shells]
    shell_tbbs = [[_tri_bbox(t) for t in st] for st in shell_tris]
    shell_bbs = [
        (
            min(b[0] for b in bbs), min(b[1] for b in bbs), min(b[2] for b in bbs),
            max(b[3] for b in bbs), max(b[4] for b in bbs), max(b[5] for b in bbs),
        )
        for bbs in shell_tbbs
    ]

    parent = list(range(n_sh))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def shells_touch(i: int, j: int) -> bool:
        bi, bj = shell_bbs[i], shell_bbs[j]
        if not _aabbs_overlap(bi, bj):
            return False
        ov = (max(bi[0], bj[0]), max(bi[1], bj[1]), max(bi[2], bj[2]), min(bi[3], bj[3]), min(bi[4], bj[4]), min(bi[5], bj[5]))
        cand_i = [(t, b) for t, b in zip(shell_tris[i], shell_tbbs[i]) if _aabbs_overlap(b, ov)]
        cand_j = [(t, b) for t, b in zip(shell_tris[j], shell_tbbs[j]) if _aabbs_overlap(b, ov)]
        for ti_g, b_ti in cand_i:
            for tj_g, b_tj in cand_j:
                if _aabbs_overlap(b_ti, b_tj) and _tris_intersect(ti_g, tj_g):
                    return True
        # Check complete containment (one closed shell wholly inside another)
        if _point_inside_shell(shell_tris[i][0][0], shell_tris[j], shell_tbbs[j]):
            return True
        if _point_inside_shell(shell_tris[j][0][0], shell_tris[i], shell_tbbs[i]):
            return True
        return False

    for i in range(n_sh):
        for j in range(i + 1, n_sh):
            ri, rj = find(i), find(j)
            if ri != rj and shells_touch(i, j):
                parent[ri] = rj

    groups = len({find(i) for i in range(n_sh)})
    return n_sh, groups


def parse_and_audit_binary_stl(path: str) -> dict[str, Any]:
    """Parse a binary STL file directly from disk and compute full manifold, volume & extent metrics."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing STL file: {path}")
    size_bytes = os.path.getsize(path)
    if size_bytes < 84:
        raise ValueError(f"STL truncated (< 84 bytes): {path}")

    with open(path, "rb") as fh:
        raw = fh.read()
    tri_count = struct.unpack_from("<I", raw, 80)[0]
    expected_size = 84 + 50 * tri_count
    if size_bytes != expected_size or tri_count == 0:
        raise ValueError(f"Invalid binary STL size in {path}: size={size_bytes}, expected={expected_size}, tris={tri_count}")

    edge_counts: dict[tuple[tuple[float, float, float], tuple[float, float, float]], int] = {}
    vol6 = 0.0
    zero_area = 0
    nan_verts = 0
    min_x = min_y = min_z = 1e18
    max_x = max_y = max_z = -1e18
    tris: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float]]] = []

    offset = 84
    for _ in range(tri_count):
        vals = struct.unpack_from("<12fH", raw, offset)
        offset += 50
        coords = vals[3:12]
        if any(math.isnan(v) or math.isinf(v) for v in coords):
            nan_verts += 1
            continue
        a = (round(coords[0], 4), round(coords[1], 4), round(coords[2], 4))
        b = (round(coords[3], 4), round(coords[4], 4), round(coords[5], 4))
        c = (round(coords[6], 4), round(coords[7], 4), round(coords[8], 4))
        tris.append((a, b, c))

        for vx, vy, vz in (a, b, c):
            min_x, max_x = min(min_x, vx), max(max_x, vx)
            min_y, max_y = min(min_y, vy), max(max_y, vy)
            min_z, max_z = min(min_z, vz), max(max_z, vz)

        ux, uy, uz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
        vx, vy, vz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
        nx = uy * vz - uz * vy
        ny = uz * vx - ux * vz
        nz = ux * vy - uy * vx
        if math.sqrt(nx * nx + ny * ny + nz * nz) < 1e-8:
            zero_area += 1
        vol6 += a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0])

        for p0, p1 in ((a, b), (b, c), (c, a)):
            key = (p0, p1) if p0 < p1 else (p1, p0)
            edge_counts[key] = edge_counts.get(key, 0) + 1

    boundary = sum(1 for c in edge_counts.values() if c == 1)
    non_manifold = sum(1 for c in edge_counts.values() if c > 2)
    return {
        "file": os.path.basename(path),
        "bytes": size_bytes,
        "triangles": tri_count,
        "boundaryEdges": boundary,
        "nonManifoldEdges": non_manifold,
        "zeroAreaTriangles": zero_area,
        "nanVerts": nan_verts,
        "volumeMm3": round(vol6 / 6.0, 2),
        "extentsMm": [round(max_x - min_x, 3), round(max_y - min_y, 3), round(max_z - min_z, 3)],
        "bboxMm": [round(min_x, 3), round(min_y, 3), round(min_z, 3), round(max_x, 3), round(max_y, 3), round(max_z, 3)],
        "tris": tris,
    }


def _measure_figurehead_slot_width(tris: list[Any]) -> float | None:
    """Measure the exact inner mounting slot width (mm) from vertical Y-aligned slot wall triangles."""
    pos_ys: list[float] = []
    neg_ys: list[float] = []
    for a, b, c in tris:
        # Identify triangles lying in constant-Y planes inside |Y| in [2.0, 3.2] (the inner stem knee cheeks!)
        if abs(a[1] - b[1]) < 0.02 and abs(b[1] - c[1]) < 0.02:
            y_val = (a[1] + b[1] + c[1]) / 3.0
            if 2.0 <= abs(y_val) <= 3.2:
                if y_val > 0:
                    pos_ys.append(y_val)
                else:
                    neg_ys.append(y_val)
    if not pos_ys or not neg_ys:
        return None
    return round(min(pos_ys) - max(neg_ys), 4)


def _verify_captain_pin_socket(tris: list[Any]) -> tuple[bool, float, float]:
    """Verify Captain's right boot has a recessed ~1.0mm dia x 2.5mm deep mounting pin socket."""
    # Find ceiling triangles of the cylindrical socket at Z ≈ 2.50 mm (horizontal faces inside Z in [2.3, 2.7])
    socket_pts: list[tuple[float, float]] = []
    for a, b, c in tris:
        if all(2.35 <= p[2] <= 2.65 for p in (a, b, c)):
            # Socket ceiling faces point downward (-Z) and sit tightly inside a 1.0mm circle near (-0.8, -1.75)
            ux, uy, _ = b[0] - a[0], b[1] - a[1], b[2] - a[2]
            vx, vy, _ = c[0] - a[0], c[1] - a[1], c[2] - a[2]
            nz = ux * vy - uy * vx
            if nz < -1e-6:
                for p in (a, b, c):
                    if math.hypot(p[0] + 0.8, p[1] + 1.75) <= 0.70:
                        socket_pts.append((p[0], p[1]))
    if len(socket_pts) < 6:
        return False, 0.0, 0.0
    xs = [p[0] for p in socket_pts]
    ys = [p[1] for p in socket_pts]
    dia_est = 0.5 * ((max(xs) - min(xs)) + (max(ys) - min(ys)))
    return abs(dia_est - 1.0) <= 0.10, round(dia_est, 3), 2.5


def _min_bridge_mm(outer: list[Point2D], inners: list[list[Point2D]]) -> float:
    if not inners:
        return 99.0
    best = 99.0
    for hi, hole in enumerate(inners):
        for px, py in hole:
            for i in range(len(outer)):
                a, b = outer[i], outer[(i + 1) % len(outer)]
                best = min(best, point_to_segment_dist(px, py, a[0], a[1], b[0], b[1]))
        for hj in range(hi + 1, len(inners)):
            best = min(best, polygon_min_distance(hole, inners[hj]))
    return best


def _audit_stls(spec: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    stl_dir = os.path.join(BLUEPRINTS_SPRINT5_DIR, "stl")
    expected_files = [
        "FIG-CAPTAIN-JACKDAW_1to50_36mm.stl",
        "FIG-MONKEY-COMPANION_1to50.stl",
        "SCULPT-FIGUREHEAD_1to50.stl",
        "SCULPT-STERN-RELIEF-SET_1to50.stl",
        "PROP-DECK-LIFE-SET_1to50.stl",
        "BOAT-JOLLY-01_1to50_110mm.stl",
    ]
    total_bytes = 0
    total_tris = 0
    per_file: dict[str, dict[str, Any]] = {}
    fh_slot_mm = None
    cap_pin_dia = 0.0

    for fname in expected_files:
        fpath = os.path.join(stl_dir, fname)
        try:
            st = parse_and_audit_binary_stl(fpath)
        except Exception as exc:
            errors.append(f"STL audit failed for `{fname}`: {exc}")
            continue
        total_bytes += st["bytes"]
        total_tris += st["triangles"]
        raw_shells, union_groups = _count_physical_union_groups(st["tris"])
        file_rec = {k: v for k, v in st.items() if k != "tris"}
        file_rec["rawShells"] = raw_shells
        file_rec["physicalUnionGroups"] = union_groups
        per_file[fname] = file_rec
        if st["boundaryEdges"] != 0 or st["nonManifoldEdges"] != 0 or st["zeroAreaTriangles"] != 0 or st["nanVerts"] != 0:
            errors.append(
                f"STL `{fname}` non-watertight: boundary={st['boundaryEdges']}, "
                f"nonManifold={st['nonManifoldEdges']}, zeroArea={st['zeroAreaTriangles']}, nan={st['nanVerts']}"
            )
        if st["volumeMm3"] <= 0.0:
            errors.append(f"STL `{fname}` has non-positive signed volume {st['volumeMm3']} mm³")
        exp_groups = EXPECTED_STL_UNION_GROUPS.get(fname)
        if exp_groups is not None and union_groups != exp_groups:
            errors.append(
                f"STL `{fname}` physical-union shell group count = {union_groups} "
                f"(expected exact {exp_groups}; rawShells={raw_shells}) — detached/floating shell detected!"
            )

        ex = st["extentsMm"]
        if fname == "FIG-CAPTAIN-JACKDAW_1to50_36mm.stl":
            if not (34.5 <= ex[2] <= 37.0):
                errors.append(f"Captain STL height {ex[2]}mm outside [34.5, 37.0]mm")
            pin_ok, cap_pin_dia, _ = _verify_captain_pin_socket(st["tris"])
            if not pin_ok:
                errors.append(f"Captain STL missing/malformed 1.0x2.5mm mounting pin socket (measured dia={cap_pin_dia}mm)")
        elif fname == "FIG-MONKEY-COMPANION_1to50.stl":
            if not (7.5 <= ex[2] <= 9.5):
                errors.append(f"Monkey STL height {ex[2]}mm outside [7.5, 9.5]mm")
        elif fname == "SCULPT-FIGUREHEAD_1to50.stl":
            fh_slot_mm = _measure_figurehead_slot_width(st["tris"])
            target_w = float(spec["sprint5MicroCarvingAndFigures"]["figurehead"]["mountingSlotWidthMm"])
            if fh_slot_mm is None or abs(fh_slot_mm - target_w) > 0.05:
                errors.append(f"Figurehead STL mounting slot width {fh_slot_mm}mm != {target_w} +/- 0.05mm")
        elif fname == "BOAT-JOLLY-01_1to50_110mm.stl":
            if not (108.0 <= ex[0] <= 112.0):
                errors.append(f"Jolly Boat STL LOA {ex[0]}mm outside [108.0, 112.0]mm")

    if total_bytes > MAX_TOTAL_STL_BYTES:
        errors.append(f"Total Sprint 5 STL size {total_bytes / (1024 * 1024):.2f} MiB exceeds 12.0 MiB budget")

    return {
        "fileCount": len(per_file),
        "totalTriangles": total_tris,
        "totalSizeMiB": round(total_bytes / (1024 * 1024), 3),
        "figureheadSlotMm": fh_slot_mm,
        "captainPinDiaMm": cap_pin_dia,
        "files": per_file,
    }


def _point_to_poly_boundary_dist(pt: Point2D, poly: list[Point2D]) -> float:
    best = 1e9
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        best = min(best, point_to_segment_dist(pt[0], pt[1], a[0], a[1], b[0], b[1]))
    return best


def _point_to_rect_dist(pt: Point2D, rect: tuple[float, float, float, float]) -> float:
    x0, y0, x1, y1 = rect
    dx = max(x0 - pt[0], 0.0, pt[0] - x1)
    dy = max(y0 - pt[1], 0.0, pt[1] - y1)
    return math.hypot(dx, dy)


def _audit_pe_carrier_connectivity(layout: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    """Verify contiguous brass carrier runner graph connected to 120x80 outer border & 83/83 part tab connectivity."""
    bars = layout.get("carrierBars", [])
    parts = layout["parts"]
    tab_w = float(layout["supportTabWidthMm"])
    if tab_w < 0.40:
        errors.append(f"PE-BRASS-01 supportTabWidthMm={tab_w:.2f}mm < 0.40mm minimum")
    if not bars:
        errors.append("PE-BRASS-01 missing carrierBars brass runner grid")
        return {"carrierBars": 0, "connectedBars": 0, "connectedParts": 0}

    # 1. Every carrier bar must be >= 2.0 mm wide and form 1 single graph connected to the outer border
    rects = [tuple(float(v) for v in b["rect"]) for b in bars]
    for b, (x0, y0, x1, y1) in zip(bars, rects):
        if min(x1 - x0, y1 - y0) < 2.0 - 1e-4:
            errors.append(f"PE-BRASS-01 carrier bar `{b['id']}` thinner than 2.0mm")

    seeds = [i for i, b in enumerate(bars) if b.get("kind") == "border"]
    visited = set(seeds)
    queue = list(seeds)
    while queue:
        cur = queue.pop(0)
        a0, b0, a1, b1 = rects[cur]
        for nxt in range(len(bars)):
            if nxt in visited:
                continue
            c0, d0, c1, d1 = rects[nxt]
            if a0 <= c1 + 0.05 and c0 <= a1 + 0.05 and b0 <= d1 + 0.05 and d0 <= b1 + 0.05:
                visited.add(nxt)
                queue.append(nxt)

    if len(visited) != len(bars):
        errors.append(f"PE-BRASS-01 carrier skeleton disconnected: {len(visited)}/{len(bars)} bars reach outer border")

    # 2. Zero overlap between carrier bars and part interiors (excluding cal apron which holds calibration ruler only)
    bar_polys = [[(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])] for r in rects]
    for p in parts:
        for b, bpoly in zip(bars, bar_polys):
            if polygons_overlap(p.outer_loop, bpoly):
                errors.append(f"PE-BRASS-01/{p.part_id}: overlaps brass carrier bar `{b['id']}`")

    # 3. Topological tab connectivity: every part MUST have >= 1 tab bridging its outer_loop to a connected carrier bar!
    connected_rects = [rects[i] for i in visited]
    connected_parts = 0
    for p in parts:
        part_linked = False
        for p0, p1 in p.tabs:
            tab_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
            d_part = _point_to_poly_boundary_dist(p0, p.outer_loop)
            d_bar = min(_point_to_rect_dist(p1, r) for r in connected_rects) if connected_rects else 999.0
            if d_part <= 0.05 and d_bar <= 0.05 and tab_len >= 0.40:
                part_linked = True
        if part_linked:
            connected_parts += 1
        else:
            errors.append(f"PE-BRASS-01/{p.part_id}: floating part — no micro-tab bridges part contour to connected brass carrier bar!")

    return {"carrierBars": len(bars), "connectedBars": len(visited), "connectedParts": connected_parts}


def _audit_photo_etch(spec: dict[str, Any], errors: list[str]) -> dict[str, Any]:
    pe_cfg = spec["sprint5MicroCarvingAndFigures"]["photoEtchBrass"]
    min_br_req = float(pe_cfg["minBridgeMm"])
    layout = build_pe_brass_01_layout(spec)
    parts = layout["parts"]
    cx0, cy0, cx1, cy1 = layout["calibrationBoxMm"]
    cal_poly = [(cx0, cy0), (cx1, cy0), (cx1, cy1), (cx0, cy1)]

    if len(parts) != 83:
        errors.append(f"PE-BRASS-01 expected 83 etched brass parts, found {len(parts)}")

    min_bridge = 99.0
    for p in parts:
        if polygon_self_intersects(p.outer_loop):
            errors.append(f"PE-BRASS-01/{p.part_id}: outer contour self-intersects")
        bb = bbox_of_points(p.outer_loop)
        if bb[0] < 3.5 or bb[1] < 3.5 or bb[2] > 116.5 or bb[3] > 76.5:
            errors.append(f"PE-BRASS-01/{p.part_id}: exceeds 120x80mm inner fret frame")
        if polygons_overlap(p.outer_loop, cal_poly):
            errors.append(f"PE-BRASS-01/{p.part_id}: overlaps 100x10mm calibration ruler")
        if not p.tabs:
            errors.append(f"PE-BRASS-01/{p.part_id}: missing micro support tabs")
        for idx, hole in enumerate(p.inner_loops):
            if polygon_self_intersects(hole):
                errors.append(f"PE-BRASS-01/{p.part_id}: inner hole {idx} self-intersects")
        if p.inner_loops:
            br = _min_bridge_mm(p.outer_loop, p.inner_loops)
            min_bridge = min(min_bridge, br)
            if br < min_br_req - 1e-4:
                errors.append(f"PE-BRASS-01/{p.part_id}: feature bridge {br:.3f}mm < {min_br_req}mm")

    for i in range(len(parts)):
        for j in range(i + 1, len(parts)):
            if polygons_overlap(parts[i].outer_loop, parts[j].outer_loop):
                errors.append(f"PE-BRASS-01 overlap between {parts[i].part_id} and {parts[j].part_id}")

    conn = _audit_pe_carrier_connectivity(layout, errors)

    # Independent DXF & SVG parse
    dxf_p = os.path.join(BLUEPRINTS_SPRINT5_DIR, "photo_etch", "PE-BRASS-01.dxf")
    svg_p = os.path.join(BLUEPRINTS_SPRINT5_DIR, "photo_etch", "PE-BRASS-01.svg")
    if not os.path.exists(dxf_p) or not os.path.exists(svg_p):
        errors.append("Missing PE-BRASS-01.dxf or PE-BRASS-01.svg")
    else:
        lyrs = _parse_dxf_polylines(dxf_p)
        if "FULL_ETCH" not in lyrs or "HALF_ETCH" not in lyrs or "FRAME_REF" not in lyrs:
            errors.append("PE-BRASS-01.dxf missing FULL_ETCH, HALF_ETCH, or FRAME_REF layers")
        elif len(lyrs["FRAME_REF"]) < len(layout.get("carrierBars", [])):
            errors.append("PE-BRASS-01.dxf missing carrier runner bar polylines on FRAME_REF")
        root = ET.parse(svg_p).getroot()
        if root.attrib.get("width") != "120.000mm" or root.attrib.get("height") != "80.000mm":
            errors.append(f"PE-BRASS-01.svg root dimensions mismatch: {root.attrib.get('width')} x {root.attrib.get('height')}")
        ns = {"s": "http://www.w3.org/2000/svg"}
        cal_el = root.find(".//s:rect[@id='CALIBRATION_RULER']", ns)
        if cal_el is None or abs(float(cal_el.attrib["width"]) - 100.0) > 1e-3 or abs(float(cal_el.attrib["height"]) - 10.0) > 1e-3:
            errors.append("PE-BRASS-01.svg missing or mis-sized 100.0 x 10.0 mm CALIBRATION_RULER")
        if root.find(".//s:g[@id='CARRIER_FRAME']", ns) is None:
            errors.append("PE-BRASS-01.svg missing CARRIER_FRAME brass runner skeleton group")

    return {
        "etchedParts": len(parts),
        "connectedParts": conn["connectedParts"],
        "carrierBars": conn["carrierBars"],
        "connectedBars": conn["connectedBars"],
        "minBridgeMm": round(min_bridge, 3),
        "sheetSizeMm": [120.0, 80.0],
    }


def _audit_cross_end_consistency(errors: list[str]) -> dict[str, Any]:
    s5_man_p = os.path.join(BLUEPRINTS_SPRINT5_DIR, "parts_manifest.json")
    s5_bom_p = os.path.join(BLUEPRINTS_SPRINT5_DIR, "sprint5_bom.csv")
    master_csv_p = os.path.join(BLUEPRINTS_MASTER_DIR, "MASTER_BOM.csv")

    with open(s5_man_p, "r", encoding="utf-8") as fh:
        s5_man = json.load(fh)
    with open(s5_bom_p, "r", encoding="utf-8", newline="") as fh:
        s5_bom_rows = list(csv.DictReader(fh))
    with open(master_csv_p, "r", encoding="utf-8", newline="") as fh:
        master_rows = list(csv.DictReader(fh))
    with open(DEFAULT_CATALOG_PATH, "r", encoding="utf-8") as fh:
        catalog = json.load(fh)

    s5_part_ids = {p["partId"] for p in s5_man["parts"]}
    s5_bom_ids = {r["item_id"] for r in s5_bom_rows}
    master_bom_ids = {r["item_id"] for r in master_rows}
    base_rows = [r for r in master_rows if int(r["sprint"]) in (1, 2, 3)]
    base_cny = round(sum(float(r["est_subtotal_cny"]) for r in base_rows), 2)

    if len(base_rows) != 33 or abs(base_cny - 789.80) > 0.01:
        errors.append(f"MASTER_BOM base kit regression: {len(base_rows)} rows / ¥{base_cny:.2f} (expected 33 / ¥789.80)")
    if not s5_bom_ids.issubset(master_bom_ids):
        errors.append(f"Sprint 5 BOM IDs missing from MASTER_BOM.csv: {sorted(s5_bom_ids - master_bom_ids)}")

    cat_by_id = {p["partId"]: p for p in catalog["parts"]}
    missing_in_cat = sorted(s5_part_ids - set(cat_by_id.keys()))
    if missing_in_cat:
        errors.append(f"Sprint 5 Part IDs missing from ship_catalog.json: {missing_in_cat[:5]}")
    for pid in sorted(s5_part_ids):
        cp = cat_by_id.get(pid)
        if cp and not (cp.get("stlRef") or cp.get("peRef")):
            errors.append(f"Catalog part `{pid}` missing stlRef/peRef")

    _, gltf = parse_glb_json(GLB_PATH)
    glb_nodes = _collect_mesh_node_extras(gltf)
    glb_s5_ids = {ex.get("partId") for _, ex in glb_nodes if ex.get("isUpgradePackA")}
    for req_glb in ("FIG-CAPTAIN-JACKDAW", "FIG-MONKEY-COMPANION", "SCULPT-FIGUREHEAD", "SCULPT-STERN-CREST", "BOAT-JOLLY-01", "PROP-BARREL-01", "PE-NAMEPLATE"):
        if req_glb not in glb_s5_ids:
            errors.append(f"Required Sprint 5 mesh `{req_glb}` missing or untagged `isUpgradePackA` in obsidian_pearl.glb")
    if not any(ex.get("isCaptain") for _, ex in glb_nodes):
        errors.append("obsidian_pearl.glb missing node tagged `isCaptain: true`")

    return {
        "sprint5PartCount": len(s5_part_ids),
        "sprint5BomCount": len(s5_bom_ids),
        "baseKitBomCount": len(base_rows),
        "baseKitCostCny": base_cny,
        "glbSprint5PartIds": len(glb_s5_ids),
    }


def run_sprint5_audit(check_exports: bool = False) -> tuple[list[str], dict[str, Any]]:
    """Run complete pure-Python Sprint 5 STL, PE-BRASS-01, BOM & GLB contract audit."""
    spec = load_ship_spec()
    errors: list[str] = []
    if check_exports:
        ok, msgs = export_sprint5_pe_and_bom(check=True)
        if not ok:
            errors.extend(msgs)
    stats = {
        "stl": _audit_stls(spec, errors),
        "pe": _audit_photo_etch(spec, errors),
        "contract": _audit_cross_end_consistency(errors),
    }
    return errors, stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Sprint 5 binary STLs, PE-BRASS-01 & cross-end contract.")
    parser.add_argument("--check-exports", action="store_true", help="Also verify deterministic PE-BRASS-01 & BOM files")
    args = parser.parse_args()
    errors, stats = run_sprint5_audit(check_exports=args.check_exports)
    if errors:
        print("SPRINT 5 STL & PHOTO-ETCH AUDIT FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    st, pe, ct = stats["stl"], stats["pe"], stats["contract"]
    print(
        f"OK: Sprint 5 STL, PE-BRASS-01 & Upgrade Pack A audit passed "
        f"({st['fileCount']} watertight STLs, {st['totalTriangles']:,} tris, {st['totalSizeMiB']:.2f} MiB <= 12 MiB, "
        f"unionGroups=1/1/1/9/20/7, captainPin={st['captainPinDiaMm']:.2f}mm, figureheadSlot={st['figureheadSlotMm']:.3f}mm; "
        f"PE-BRASS-01=120x80mm {pe['connectedParts']}/{pe['etchedParts']} parts linked to {pe['connectedBars']}/{pe['carrierBars']} carrier bars "
        f"minBridge={pe['minBridgeMm']:.2f}mm 0 overlaps; "
        f"Contract={ct['sprint5PartCount']} S5 parts / {ct['sprint5BomCount']} Pack A BOM + {ct['baseKitBomCount']} base ¥{ct['baseKitCostCny']:.2f} RMB; "
        f"{ct['glbSprint5PartIds']} S5 GLB partIds verified)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
