#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

WITH_BLENDER=0
for arg in "$@"; do
  case "$arg" in
    --with-blender) WITH_BLENDER=1 ;;
    *)
      echo "Unknown option: $arg" >&2
      echo "Usage: ./scripts/verify_all.sh [--with-blender]" >&2
      exit 2
      ;;
  esac
done

echo "[1/14] Checking Python/Blender architecture guardrails..."
python3 scripts/check_architecture.py

echo "[2/14] Validating SSOT schema & BOM rules..."
python3 scripts/check_ssot_schema.py

echo "[3/14] Running Sprint 1 manufacturability, 2D assembly, 1:1 dimensional & deterministic DXF/SVG/PDF audit..."
python3 scripts/check_sprint1_manufacturability.py --check-exports

echo "[4/14] Running Sprint 2 planking continuity, 100% Part-ID/BOM & 1mm pearwood blueprint audit..."
python3 scripts/check_sprint2_planking_and_bom.py --check-exports

echo "[5/14] Running Sprint 3 rigging topology, bore matching, SHEET-RIG-01, Master BOM & Build Manual audit..."
python3 scripts/check_sprint3_rigging_and_bom.py --check-exports

echo "[6/14] Running Sprint 4 deterministic web catalog & cross-end GLB <-> BOM contract audit..."
python3 blender/export_web_catalog.py --check
python3 scripts/check_sprint4_web_contract.py

echo "[7/14] Running Sprint 5 binary STL watertightness, PE-BRASS-01 photo-etch & Upgrade Pack A audit..."
python3 scripts/check_sprint5_stl_and_pe.py --check-exports

echo "[8/14] Running Sprint 6 Painting, Weathering, 4-Zone 5V LED Ohm's Law & Upgrade Pack B audit..."
python3 scripts/check_sprint6_paint_and_led.py --check-exports

echo "[9/14] Running Sprint 7 Living Ship Animations, Pivots, Moonlight Ocean & BOM immutability audit..."
python3 scripts/check_sprint7_animations.py

echo "[10/14] Running Cloudflare Workers demo deployment, MP4 faststart & README link audit..."
python3 scripts/check_demo_deployment.py

echo "[11/14] Running pure-Python unit test suite (Sprint 0 + Sprint 1..7)..."
python3 -m unittest discover -s tests/python -v

echo "[12/14] Verifying deterministic Sprint 0 2D naval lines preview SVG..."
python3 blender/export_lines_preview.py --check

echo "[13/14] Running Web Living Blueprint & Worker HTTP 206 unit tests (web/tests)..."
(cd web && npm test)

echo "[14/14] Building Web Living Blueprint production bundle (Vite) & auditing dist performance budgets..."
(cd web && npm run build)
python3 scripts/check_demo_deployment.py --check-dist

if [[ "$WITH_BLENDER" -eq 1 ]]; then
  BLENDER_BIN="${BLENDER_BIN:-/Applications/Blender.app/Contents/MacOS/Blender}"
  if [[ ! -x "$BLENDER_BIN" ]]; then
    echo "ERROR: Blender binary not found or not executable at: $BLENDER_BIN" >&2
    exit 1
  fi
  echo "[15/22] Running headless Blender Sprint 0 3D silhouette verification..."
  "$BLENDER_BIN" -b --python scripts/verify_blender_scene.py
  echo "[16/22] Running headless Blender Sprint 1 3D manifold & BVHTree collision verification..."
  "$BLENDER_BIN" -b --python scripts/verify_sprint1_blender.py
  echo "[17/22] Running headless Blender Sprint 2 3D manifold, gun-seating & BVHTree collision verification..."
  "$BLENDER_BIN" -b --python scripts/verify_sprint2_blender.py
  echo "[18/22] Running headless Blender Sprint 3 3D manifold, dual-mode sails & rigging collision verification..."
  "$BLENDER_BIN" -b --python scripts/verify_sprint3_blender.py
  echo "[19/22] Running headless Blender Sprint 4 unified PBR GLB export verification..."
  "$BLENDER_BIN" -b --python blender/export_web_glb.py -- --verify
  echo "[20/22] Running headless Blender Sprint 5 3D manifold, Captain 3-station, Jolly Boat & prop collision verification..."
  "$BLENDER_BIN" -b --python scripts/verify_sprint5_blender.py
  echo "[21/22] Running headless Blender Sprint 6 3D LED micro-hardware manifold, BVHTree & GLB slot/zone verification..."
  "$BLENDER_BIN" -b --python scripts/verify_sprint6_blender.py
  echo "[22/22] Running headless Blender Sprint 7 original ensign BVHTree, true animation pivots & GLB verification..."
  "$BLENDER_BIN" -b --python scripts/verify_sprint7_blender.py
fi

echo "ALL CHECKS PASSED."
