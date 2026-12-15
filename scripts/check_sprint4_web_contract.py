"""
Cross-End Sprint 4 WebGL2 GLB <-> Catalog <-> Master BOM Contract Guardrail.

Pure Python (NO bpy) so GitHub Actions CI validates the committed GLB binary
and web catalog on every pull request without Blender installed:
  1. GLB header & JSON chunk validity + size <= 22 MiB (target <= 18 MiB).
  2. Zero orphan mesh nodes: every GLB mesh node carries `extras.partId` present
     in `web/public/data/ship_catalog.json` and mapped to a valid `bomId` in
     `blueprints/master/MASTER_BOM.csv` and valid stage `0..7`.
  3. All 8 construction stages `0..7` have real mesh nodes in the GLB.
  4. Both `full` and `furled` sail modes, `DK-CUTAWAY-MAIN`, Building Jig, and
     Display Plinth are present in the GLB.
  5. `web/public/data/ship_catalog.json` matches deterministic SSOT output.
"""
from __future__ import annotations

import csv
import json
import os
import struct
import sys
from typing import Any

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BLENDER_DIR = os.path.join(ROOT, "blender")
if BLENDER_DIR not in sys.path:
    sys.path.insert(0, BLENDER_DIR)

from export_web_catalog import (
    DEFAULT_BOOTSTRAP_PATH,
    DEFAULT_CATALOG_PATH,
    render_bootstrap_json,
    render_catalog_json,
)

GLB_PATH = os.path.join(ROOT, "web", "public", "models", "obsidian_pearl.glb")
BOM_CSV_PATH = os.path.join(ROOT, "blueprints", "master", "MASTER_BOM.csv")
HARD_LIMIT_BYTES = 22 * 1024 * 1024
TARGET_LIMIT_BYTES = 18 * 1024 * 1024


def parse_glb_json(path: str) -> tuple[int, dict[str, Any]]:
    """Parse binary glTF 2.0 header and return `(file_size_bytes, json_chunk_dict)`."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"Missing GLB file: {path}")
    size_bytes = os.path.getsize(path)
    with open(path, "rb") as fh:
        header = fh.read(12)
        if len(header) < 12:
            raise ValueError("GLB file truncated (< 12 bytes)")
        magic, version, total_len = struct.unpack("<4sII", header)
        if magic != b"glTF" or version != 2:
            raise ValueError(f"Invalid GLB header: magic={magic!r}, version={version}")
        if total_len != size_bytes:
            raise ValueError(f"GLB length mismatch: header={total_len}, file={size_bytes}")

        chunk_hdr = fh.read(8)
        if len(chunk_hdr) < 8:
            raise ValueError("GLB missing JSON chunk header")
        chunk_len, chunk_type = struct.unpack("<I4s", chunk_hdr)
        if chunk_type != b"JSON":
            raise ValueError(f"Expected JSON first chunk, got {chunk_type!r}")
        json_bytes = fh.read(chunk_len)
    return size_bytes, json.loads(json_bytes.decode("utf-8"))


def _load_valid_bom_ids() -> set[str]:
    with open(BOM_CSV_PATH, "r", encoding="utf-8", newline="") as fh:
        return {row["item_id"] for row in csv.DictReader(fh)}


def _collect_mesh_node_extras(gltf: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Collect `(node_name, effective_extras)` for every node referencing a mesh."""
    nodes = gltf.get("nodes", [])
    parent_by_idx: dict[int, int] = {}
    for idx, node in enumerate(nodes):
        for child_idx in node.get("children", []):
            parent_by_idx[child_idx] = idx

    mesh_nodes: list[tuple[str, dict[str, Any]]] = []
    for idx, node in enumerate(nodes):
        if "mesh" not in node:
            continue
        extras = dict(node.get("extras") or {})
        cur = idx
        while not extras.get("partId") and cur in parent_by_idx:
            cur = parent_by_idx[cur]
            parent_ex = nodes[cur].get("extras") or {}
            if parent_ex.get("partId"):
                extras = dict(parent_ex)
        mesh_nodes.append((str(node.get("name", f"node_{idx}")), extras))
    return mesh_nodes


def audit_sprint4_web_contract() -> tuple[list[str], dict[str, Any]]:
    """Run all Sprint 4 GLB/Catalog/BOM contract checks and return `(errors, stats)`."""
    errors: list[str] = []
    bom_ids = _load_valid_bom_ids()

    # 1. Catalog determinism & schema checks
    if not os.path.exists(DEFAULT_CATALOG_PATH):
        return [f"Missing catalog file: {DEFAULT_CATALOG_PATH}"], {}
    with open(DEFAULT_CATALOG_PATH, "r", encoding="utf-8") as fh:
        existing_catalog_txt = fh.read()
    expected_catalog_txt = render_catalog_json()
    if existing_catalog_txt != expected_catalog_txt:
        errors.append("web/public/data/ship_catalog.json is out of sync with export_web_catalog.py")
    if not os.path.exists(DEFAULT_BOOTSTRAP_PATH):
        errors.append(f"Missing bootstrap file: {DEFAULT_BOOTSTRAP_PATH}")
    else:
        with open(DEFAULT_BOOTSTRAP_PATH, "r", encoding="utf-8") as fh:
            if fh.read() != render_bootstrap_json():
                errors.append("web/public/data/ship_bootstrap.json is out of sync with export_web_catalog.py")

    catalog = json.loads(existing_catalog_txt)
    parts_by_id = {p["partId"]: p for p in catalog.get("parts", [])}
    base_parts = [p for p in catalog.get("parts", []) if int(p.get("sprint", 0)) <= 3]
    base_bom = [b for b in catalog.get("bom", []) if int(b.get("sprint", 0)) <= 3]
    if len(base_parts) != 965:
        errors.append(f"Expected 965 base catalog parts, found {len(base_parts)}")
    if len(base_bom) != 33:
        errors.append(f"Expected 33 base BOM rows in catalog, found {len(base_bom)}")
    if len(catalog.get("stages", [])) != 8:
        errors.append(f"Expected 8 stages in catalog, found {len(catalog.get('stages', []))}")

    # 2. Parse GLB and verify size + node extras
    try:
        size_bytes, gltf = parse_glb_json(GLB_PATH)
    except Exception as exc:
        return errors + [f"GLB parse failure: {exc}"], {}

    if size_bytes > HARD_LIMIT_BYTES:
        errors.append(f"GLB size {size_bytes / (1024 * 1024):.2f} MiB exceeds 22 MiB hard cap")

    mesh_nodes = _collect_mesh_node_extras(gltf)
    if not mesh_nodes:
        errors.append("GLB contains zero mesh nodes")

    stages_seen: set[int] = set()
    sail_modes_seen: set[str] = set()
    has_cutaway = False
    has_jig = False
    has_plinth = False
    orphan_nodes: list[str] = []

    for node_name, extras in mesh_nodes:
        pid = extras.get("partId")
        if not pid or pid not in parts_by_id:
            orphan_nodes.append(f"{node_name} (partId={pid!r})")
            continue
        stage = extras.get("stage")
        if not isinstance(stage, int) or not (0 <= stage <= 7):
            errors.append(f"Node {node_name} has invalid stage {stage!r}")
        else:
            stages_seen.add(stage)

        bom_id = extras.get("bomId")
        if bom_id not in bom_ids:
            errors.append(f"Node {node_name} references unknown bomId {bom_id!r}")

        for rel_id in extras.get("relatedPartIds", []):
            if rel_id not in parts_by_id:
                errors.append(f"Node {node_name} references unknown relatedPartId {rel_id!r}")

        if extras.get("sailMode"):
            sail_modes_seen.add(str(extras["sailMode"]))
        if pid == "DK-CUTAWAY-MAIN" and extras.get("isCutaway"):
            has_cutaway = True
        if extras.get("isJig"):
            has_jig = True
        if extras.get("isDisplayPlinth"):
            has_plinth = True

    if orphan_nodes:
        errors.append(f"Found {len(orphan_nodes)} orphan GLB mesh nodes: {orphan_nodes[:5]}")

    missing_stages = sorted(set(range(8)) - stages_seen)
    if missing_stages:
        errors.append(f"GLB missing mesh coverage for stages: {missing_stages}")
    for req_mode in ("full", "furled"):
        if req_mode not in sail_modes_seen:
            errors.append(f"GLB missing required sailMode `{req_mode}`")
    if not has_cutaway:
        errors.append("GLB missing `DK-CUTAWAY-MAIN` node with `isCutaway: true`")
    if not has_jig:
        errors.append("GLB missing Building Jig nodes with `isJig: true`")
    if not has_plinth:
        errors.append("GLB missing Display Plinth node with `isDisplayPlinth: true`")

    stats = {
        "glbSizeMiB": round(size_bytes / (1024 * 1024), 2),
        "withinTarget18MiB": size_bytes <= TARGET_LIMIT_BYTES,
        "meshNodeCount": len(mesh_nodes),
        "catalogPartCount": len(parts_by_id),
        "bomRowCount": len(catalog.get("bom", [])),
        "stagesCovered": sorted(stages_seen),
        "sailModes": sorted(sail_modes_seen),
    }
    return errors, stats


def main() -> int:
    errors, stats = audit_sprint4_web_contract()
    if errors:
        print("SPRINT 4 WEB CONTRACT AUDIT FAILED:")
        for err in errors:
            print(f"  - {err}")
        return 1
    print(
        f"OK: Sprint 4 Web Contract passed "
        f"(GLB {stats['glbSizeMiB']:.2f} MiB, {stats['meshNodeCount']} mesh nodes, 0 orphans, "
        f"stages 0..7 covered, sailModes={stats['sailModes']}, "
        f"{stats['catalogPartCount']} catalog parts, {stats['bomRowCount']} BOM rows)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
