# DreamShipyard Sprint 3 — Tapered Masts, Standing & Running Rigging, Dual-Mode Black Sails & Master BOM
# 黑曜珍珠号 (1:50) Sprint 3 — 三段渐细桅杆、静索/动索拓扑、双模式黑色亚麻帆与全船总物料清单

## 1. Overview / 总览
- **Ship / 船型**: *Obsidian Pearl* (`1:50`, `LOA=1040mm`, `Hull=760mm`, `Beam=215.0mm`, `Height=840.0mm`, rakes `2.5° / 4.0° / 6.0°`)
- **Tapered Masts & Spars / 三段渐细桅杆与帆桁**: `27` tapered spars (`SPR-*`) derived from off-the-shelf beech/birch dowel stock (`18, 16, 14, 12, 10, 8, 6, 5, 4 mm`; optional `3 mm` for fids) with full 1:1 sanding templates (`diagrams/mast_spar_taper_1to1.svg`).
- **Directed Rigging Topology / 数学验证索具拓扑图**:
  - `246` standing lines (`RIG-ST-*`: shrouds, ratlines, 3-hole deadeye lanyards, gunport-clearing chainplates, bobstays, sail-clearing stays, backstays & yard footropes) + `95` running lines (`RIG-RN-*`: halyards, lifts, braces, sheets, tacks, clewlines & spanker vangs) = **`341` total lines**, `0` dangling ends!
  - `106` wooden 3-hole deadeyes (`DE-5MM` & `DE-3.5MM`) + `92` single/double pulley blocks (`BLK-5MM-*` & `BLK-3.5MM-*`), 100% satisfying `boreMm >= 1.15 × lineDiameterMm`.
  - **68 Belaying Pins / 68根系索栓**: `46` Sprint 2 bulwark pins + `22` Sprint 3 mast fife rail pins (`8` Fore + `8` Main + `6` Mizzen), 100% utilized (`68/68`).
  - **Zero Collisions / 零穿模验证**: `0` standing or running rigging intersections across ALL `14` sails in BOTH `full` and `furled` sail modes, `0` hull sheer grazes, `0` chainplate-vs-gunport/lid hits (cleanly clearing both `GUN-U3` and `GUN-U4`), all topmast deadeyes seated flush atop fighting tops, and positive spanker-boom clearance (`>= 11.8 mm`) over all 3 stern lanterns.
- **Dual-Mode Weathered Charcoal-Black Linen Sails / 双模式风化炭黑亚麻帆 (`14` Sails)**:
  - `10` square sails + `3` stay/jib sails + `1` mizzen spanker (`0.289 m²` net / `0.347 m²` w/ `1.20×` waste).
  - Full 1:1 cutting patterns with `+5.0 mm` hem seam allowance (`diagrams/sail_cutting_patterns_1to1.svg`).
- **Full-Ship Master BOM / 全船总物料清单**:
  - Consolidated across Sprints 1–3 (`965` Part IDs, `11` laser sheets, `33` BOM rows, est. Taobao cost **`¥789.80 RMB`**) -> `../master/MASTER_BOM.csv` & `docs/BUILD_MANUAL.md`.

## 2. Laser-Cut Mast Fittings Sheet (`SHEET-RIG-01`, 300 × 200 × 3.0 mm)
- **File**: `laser/SHEET-RIG-01.dxf` / `.svg` (`28` parts, utilization `35.5%`, `0.12 mm` kerf `+0.06/-0.06 mm`, `>= 3.0 mm` spacing, `100 × 20 mm` calibration box).
- **Contents**: 3 D-shaped fighting tops with lubber's holes, 4 double-hole mast/bowsprit caps, 3 topmast crosstrees, 6 trestletrees, 6 shroud channels with chainplate tick marks, 3 U-shaped mast fife rails (22 pins), and 3 deadeye/ratline alignment jigs.

## 3. Printable 1:1 Templates & Color-Coded Charts
- `diagrams/mast_spar_taper_1to1.svg` — True `1:1` taper lofting templates for all 27 spars
- `diagrams/sail_cutting_patterns_1to1.svg` — True `1:1` cutting patterns for all 14 sails (`+5.0 mm` hem)
- `diagrams/standing_rigging_plan.svg` — Color-coded standing rigging elevation & chainplate inset
- `diagrams/running_rigging_plan.svg` — Color-coded running rigging & numbered 68-pin belaying plan
- `pdf/sprint3_masts_rigging_A4_1to1.pdf` — True `1:1` tiled A4 vector PDF (`SHEET-RIG-01` + 1:1 spar & sail templates)

## 4. Sprint 3 Bill of Materials / Sprint 3 物料清单

| BOM ID | Material / 材质 | Spec (mm) | Net Qty | Order Qty (w/ Spare) |
| :--- | :--- | :--- | :---: | :---: |
| `BOM-S3-SHEET-RIG` | Baltic Birch / Basswood Plywood (3.0mm) | `300 x 200 x 3.0` | 1 | **2 sheets** |
| `BOM-S3-DOWELS-LOWER` | Kiln-Dried Beechwood Dowel Rods (Lower Masts & Bowsprit) | `dia 18, 16, 14 x 500mm` | 5 | **7 rods** |
| `BOM-S3-DOWELS-SPARS` | Kiln-Dried Beech/Birch Dowel Rods (Topmasts, Yards, Boom & Gaff) | `dia 12, 10, 8, 6, 5, 4 x 500mm (opt. 3mm fids)` | 14 | **16 rods** |
| `BOM-S3-CORD-1.4` | Waxed Polyester/Hemp Scale Rigging Rope (dia 1.4 mm) | `dia 1.4 mm x 10m spool` | 0.75 | **1 spools(10m)** |
| `BOM-S3-CORD-1.2` | Waxed Polyester/Hemp Scale Rigging Rope (dia 1.2 mm) | `dia 1.2 mm x 10m spool` | 7.48 | **1 spools(10m)** |
| `BOM-S3-CORD-1.0` | Waxed Polyester/Hemp Scale Rigging Rope (dia 1.0 mm) | `dia 1.0 mm x 10m spool` | 1.08 | **1 spools(10m)** |
| `BOM-S3-CORD-0.9` | Waxed Polyester/Hemp Scale Rigging Rope (dia 0.9 mm) | `dia 0.9 mm x 10m spool` | 1.55 | **1 spools(10m)** |
| `BOM-S3-CORD-0.8` | Waxed Polyester/Hemp Scale Rigging Rope (dia 0.8 mm) | `dia 0.8 mm x 10m spool` | 6.89 | **1 spools(10m)** |
| `BOM-S3-CORD-0.5` | Waxed Polyester/Hemp Scale Rigging Rope (dia 0.5 mm) | `dia 0.5 mm x 10m spool` | 25.7 | **4 spools(10m)** |
| `BOM-S3-CORD-0.25` | Waxed Polyester/Hemp Scale Rigging Rope (dia 0.25 mm) | `dia 0.25 mm x 10m spool` | 31.59 | **4 spools(10m)** |
| `BOM-S3-DEADEYES-5MM` | 3-Hole Walnut/Boxwood Deadeyes (5.0 mm, bore 0.70 mm) | `dia 5.0 x 2.2 (bore 0.70)` | 80 | **92 pcs** |
| `BOM-S3-DEADEYES-3.5MM` | 3-Hole Walnut/Boxwood Deadeyes (3.5 mm, bore 0.45 mm) | `dia 3.5 x 1.7 (bore 0.45)` | 26 | **30 pcs** |
| `BOM-S3-BLOCKS-5MM` | Walnut/Boxwood Single & Double Pulley Blocks (5.0 mm, bore 1.10 mm) | `5.0 x 3.6 (bore 1.10)` | 26 | **30 pcs** |
| `BOM-S3-BLOCKS-3.5MM` | Walnut/Boxwood Single & Double Pulley Blocks (3.5 mm, bore 0.75 mm) | `3.5 x 2.6 (bore 0.75)` | 66 | **76 pcs** |
| `BOM-S3-CHAINPLATES` | Blackened Brass Chainplates, Mast Hoops, Eyebolts & Yard Slings | `0.5mm etched/wire (chainplates, hoops & slings)` | 46 | **53 pcs** |
| `BOM-S3-SAILCLOTH` | Fine-Weave Weathered Charcoal-Black Linen / Cotton Batiste + Black Thread | `0.18mm thick, 1000 x 600mm sheet` | 0.289 | **0.347 m2** |
| `BOM-S3-FINISH` | Charred-Oak Ebony Wood Dye, Matte Tung Oil, Beeswax & Medium CA Glue | `100ml stain + 100ml oil + wax block` | 1 | **1 kit** |
