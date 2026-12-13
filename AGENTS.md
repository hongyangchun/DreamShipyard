# AGENTS.md — DreamShipyard Engineering Rules & Guardrails

## 1. Single Source of Truth (SSOT)
- `shared/ship_spec.json` is the **sole authoritative source** of all physical ship geometry, bulkhead stations, deck heights, ordnance coordinates, stern castle geometry, mast/spar dimensions, tolerances, and PBR palette.
- `specs/bom_rules.json` is the authoritative source of lumber sheet sizes, planking waste factors, rigging cordage diameters, and hardware multipliers.
- **Physical Unit Convention (NEVER BREAK)**:
  - Every dimensional quantity in `shared/ship_spec.json`, `specs/bom_rules.json`, `blender/ship_spec.py`, `blender/hull_lines.py`, and `blender/export_lines_preview.py` is strictly in **millimeters (`mm`)**.
  - Blender scene builders convert `mm -> m` via `mm_to_m()` / `pt_mm_to_m()` (`0.001`) at mesh-creation time only. Never hardcode magic meter numbers when an SSOT millimeter value exists.
- **Coordinate System Convention**:
  - Right-handed Cartesian: `+X` forward (bow/bowsprit), `+Y` port (`-Y` starboard), `+Z` up from external keel baseline `Z = 0.0 mm`.
  - Midships origin `X = 0.0 mm`: sternpost aft face at `X = -380.0 mm`, stempost forward face at `X = +380.0 mm`.

## 2. Module Isolation & Architecture Guardrails
- **Pure-Python Isolation**: `blender/ship_spec.py`, `blender/hull_lines.py`, and `blender/export_lines_preview.py` MUST NEVER import `bpy` or `bmesh`. All unit tests and CI checks run without Blender installed.
- **Canonical Ownership**: `PROJECT_DIR` in `blender/*.py` is defined once in `blender/ship_spec.py`.
- **Function Size Limit**: Every Python function in `blender/*.py` and `scripts/*.py` MUST be `<= 220` lines.
- **Clean Imports & DAG**: Zero syntax errors, zero circular imports in `blender/*.py`, and zero unused top-level imports (unless explicitly annotated `# noqa`).
- **Original IP Rule**: *Obsidian Pearl* is an original historically-informed 17th–18th century black fast galleon design. Do not include copyrighted movie logos, trademarks, or proprietary brand assets.

## 3. Mandatory Verification Commands
Before committing or pushing any change:
```bash
# Fast pure-Python guardrails + SSOT schema + unit tests + deterministic SVG check
./scripts/verify_all.sh

# Full verification including headless Blender 5.3 3D dimension & mesh checks
./scripts/verify_all.sh --with-blender
```

When regenerating Sprint 0 previews after geometry/material/lighting changes:
```bash
python3 blender/export_lines_preview.py
/Applications/Blender.app/Contents/MacOS/Blender -b --python blender/render_previews.py
```
Always visually inspect every rendered PNG in `renders/sprint0/` before committing.

## 4. Git Hygiene
- Work on feature branches; never push directly to `main`.
- Keep binary `.blend` files out of git (`assets/*.blend` is gitignored); commit only reproducible Python builders, SSOT JSON, tests, docs, and approved preview renders/SVGs.
