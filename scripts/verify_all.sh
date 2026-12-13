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

echo "[1/4] Checking Python/Blender architecture guardrails..."
python3 scripts/check_architecture.py

echo "[2/4] Validating SSOT schema & BOM rules..."
python3 scripts/check_ssot_schema.py

echo "[3/4] Running pure-Python unit test suite..."
python3 -m unittest discover -s tests/python -v

echo "[4/4] Verifying deterministic 2D naval lines preview SVG..."
python3 blender/export_lines_preview.py --check

if [[ "$WITH_BLENDER" -eq 1 ]]; then
  BLENDER_BIN="${BLENDER_BIN:-/Applications/Blender.app/Contents/MacOS/Blender}"
  if [[ ! -x "$BLENDER_BIN" ]]; then
    echo "ERROR: Blender binary not found or not executable at: $BLENDER_BIN" >&2
    exit 1
  fi
  echo "[5/5] Running headless Blender 3D silhouette verification..."
  "$BLENDER_BIN" -b --python scripts/verify_blender_scene.py
fi

echo "ALL CHECKS PASSED."
