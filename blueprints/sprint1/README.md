# DreamShipyard Sprint 1 — 1:1 Manufacturable Blueprints (POB Skeleton & Building Jig)
# 黑曜珍珠号 (1:50) Sprint 1 — 激光切割图 (DXF/SVG) 与家用 A4 1:1 拼接打印指南

## 1. Overview / 总览
- **Ship / 船型**: *Obsidian Pearl* (`1:50` scale, `LOA = 1040 mm`, `Hull = 760 mm`, `Beam = 215 mm`, `Height = 840 mm`)
- **Total Parts / 零件总数**: `48` parts (`32` × `5.0 mm` Baltic birch + `16` × `3.0 mm` basswood)
- **Total Sheets / 标准板材数**: `7` sheets of `600 × 400 mm` (`4` × `5.0 mm` + `3` × `3.0 mm`)
- **Planking Allowance / 双层蒙皮内缩**: `2.10 mm` (`1.5 mm` first basswood + `0.6 mm` second charred-oak/walnut)
- **Deck Deduction / 甲板厚度扣除**: `3.50 mm` (`3.0 mm` false sub-deck + `0.5 mm` deck planking)
- **Slot Fit Clearance / 榫槽间隙**: `+0.10 mm` (`5.10 mm` for `5.0 mm` birch; `3.10 mm` for `3.0 mm` basswood)

## 2. Sheet Schedule / 600×400mm 激光切割板材清单

| Sheet ID | Thickness | Material | Parts | Utilization | Files |
| :--- | :---: | :--- | :---: | :---: | :--- |
| `SHEET-5MM-01` | `5.0 mm` | `birch_aircraft_plywood` | 8 | 58.0% | `laser/SHEET-5MM-01.dxf` / `.svg` |
| `SHEET-5MM-02` | `5.0 mm` | `birch_aircraft_plywood` | 6 | 52.1% | `laser/SHEET-5MM-02.dxf` / `.svg` |
| `SHEET-5MM-03` | `5.0 mm` | `birch_aircraft_plywood` | 7 | 51.1% | `laser/SHEET-5MM-03.dxf` / `.svg` |
| `SHEET-5MM-04` | `5.0 mm` | `birch_aircraft_plywood` | 11 | 37.2% | `laser/SHEET-5MM-04.dxf` / `.svg` |
| `SHEET-3MM-01` | `3.0 mm` | `basswood_plywood` | 7 | 65.5% | `laser/SHEET-3MM-01.dxf` / `.svg` |
| `SHEET-3MM-02` | `3.0 mm` | `basswood_plywood` | 2 | 54.2% | `laser/SHEET-3MM-02.dxf` / `.svg` |
| `SHEET-3MM-03` | `3.0 mm` | `basswood_plywood` | 7 | 42.3% | `laser/SHEET-3MM-03.dxf` / `.svg` |

## 3. Track A: Taobao Laser Cutting Instructions / 淘宝激光切割下单说明
1. **Format / 文件格式**: Send `laser/SHEET-*.dxf` (DXF R12, units = **mm**, 1:1) — backup `laser/SHEET-*.svg` is also exact `600.000mm × 400.000mm`.
2. **Color & Layer Rules / 颜色与图层规则 (务必告知客服)**:
   - **Red (`#FF0000` / AutoCAD ACI 1) — `CUT_OUTER`, `CUT_INNER`**: **切穿 (Cut Through)** — cut `CUT_INNER` first, then `CUT_OUTER`.
   - **Blue (`#0000FF` / AutoCAD ACI 5) — `ENGRAVE_LINE`, `ENGRAVE_TEXT`**: **浅雕划线 (Light Score / Vector Engrave, do NOT cut through)** — bulkhead numbers, `WL`, `CL`, fairing bevel guide lines, and calibration box.
3. **Kerf Compensation / 切缝补偿**:
   - Laser DXF/SVG files already include `kerf = 0.12 mm` compensation (`+0.06 mm` outward on outer contours, `-0.06 mm` inward on internal slots/cutouts). **Ask the shop NOT to add extra kerf offset / 请勿重复开启切缝补偿。**
4. **Material Spec / 推荐板材**:
   - `SHEET-5MM-01..04`: **5.0 mm 航空椴木/桦木多层板 (5.0 mm Baltic Birch Aircraft Plywood, 600×400mm)** — actual thickness `4.9–5.0 mm`.
   - `SHEET-3MM-01..03`: **3.0 mm 椴木三合板 (3.0 mm Basswood Plywood, 600×400mm)** — actual thickness `2.9–3.0 mm`.
5. **QC Verification / 收货验收**:
   - Measure the top-right engraved **`CAL 100.0 x 20.0 mm`** calibration box with digital calipers (`100.0 ± 0.2 mm`) and test-fit `K-01A` + `K-01B` + `BH-08` dry before gluing.

## 4. Track B: Home Printer 1:1 Tiled A4 PDF / 家用打印机 A4 1:1 拼接图纸
- `pdf/sprint1_skeleton_5mm_A4_1to1.pdf` (`5.0 mm` birch skeleton parts, `kerf = 0.0 mm` hand-cut nominal)
- `pdf/sprint1_jig_subdecks_3mm_A4_1to1.pdf` (`3.0 mm` basswood jig & sub-decks, `kerf = 0.0 mm` hand-cut nominal)
- **Print Settings / 打印设置**: **Actual Size / 实际大小 (100% Scale)**, **Auto-Rotate OFF**, **Fit to Page OFF**.
- **Calibration / 尺寸校准**: Before cutting, measure BOTH the horizontal and vertical **`100.0 mm`** scale bars on page 1 with a metal ruler (error must be `< 0.3 mm`). Align adjacent pages using the corner **`(+)`** overlap registration crosshairs (`15.0 mm` overlap).

## 5. Assembly Order / 推荐组装顺序
1. Dry-fit and glue the **3mm Building Jig** (`JIG-BASE-A/B` -> `JIG-SPINE-LA/LB/RA/RB` -> `JIG-GATE-01..06`).
2. Assemble the **5mm False Keel** (`K-01A` + `K-01B`) on a flat glass/granite surface using the interlocking scarf key, pin with four `3mm` dowels, and glue doublers `K-01D-L/R`.
3. Glue external keel/stem/sternpost (`K-02A`, `K-02B`, `K-02C`) onto the false keel registration tabs, then lock the backbone plumb at `Z = 0` inside the building jig.
4. Slide bulkheads `BH-01..BH-17` into their numbered half-lap slots (check squareness against `JIG-GATE-01..06`), thread lower bilge stringers `STR-LO-*`, and drop upper deck girders `STR-UP-*` into the top half-lap slots.
5. Glue the 3mm false sub-decks (`DK-SUB-FC`, `DK-SUB-MAIN`, `DK-SUB-QD`, `DK-SUB-POOP`) flush onto the cambered bulkhead shoulders, then sand bow/stern bulkheads to the engraved **BEV** fairing bevel lines before Sprint 2 planking!
