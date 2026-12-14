# DreamShipyard Sprint 2 — Double Planking, Cutaway Decks, Stern Castle, 28-Gun Ordnance & 1mm Pearwood Blueprints
# 黑曜珍珠号 (1:50) Sprint 2 — 双层蒙皮、可拆甲板剖面、船尾楼提灯、28门舰炮与 1mm 梨木激光切割图指南

## 1. Overview / 总览
- **Ship / 船型**: *Obsidian Pearl* (`1:50`, `LOA=1040mm`, `Hull=760mm`, `Beam=215.0mm`, `17` stations `BH-01..BH-17`, `28` dual-deck guns, `3` brass stern lanterns)
- **Double Hull Planking / 双层船壳蒙皮**:
  - **1st Planking / 第一层蒙皮**: `1.5 × 5.0 mm` basswood (`-2.10 mm` -> `-0.60 mm`), `75.88 m` net (`88` strips of `1000 mm`, min taper `3.75 mm`).
  - **2nd Planking / 第二层蒙皮**: `0.6 × 4.0 mm` charred-oak/walnut veneer (`-0.60 mm` -> exact `0.00 mm` SSOT `215.0 mm` beam), `94.07 m` net (`109` strips of `1000 mm`, min taper `3.00 mm`, **4-butt shift**, 100% butts strictly on `BH-01..BH-17`, `>= 2`-station stagger).
  - **Rubbing Wales / 护舷材**: `WALE-1` & `WALE-2` (`1.2 × 4.5 mm` proud chamfered charred oak, cleanly clear of every gunport sill).
- **Cambered Decks & Removable Cutaway / 弧面甲板与可拆中段剖面**:
  - `0.5 × 3.5 mm` weathered teak (`0.25 mm` black caulk, `5.5 mm` king plank), `79.96 m` net (`90` strips).
  - **`DK-CUTAWAY-MAIN`** (`BH-07..BH-10`): Lift-off deck panel seated on 6 cambered oak beams (`BEAM-01..06`), exposing the fully planked Lower Gun Deck (`DK-01`) and internal 24-pdr cannons!
- **Stern Castle & 3 Brass Lanterns LED Routing / 船尾楼与3盏黄铜提灯 LED 走线**:
  - Two-tier recessed leaded-glass gallery windows (`STN-WIN-*`), contoured quarter galleries (`STN-QGAL-P/S`), 3 pierced hexagonal brass lanterns (`STN-LANTERN-*`), and a **`3.0 mm` internal warm-LED wire channel (`STN-LED-CHANNEL`)** routed cleanly from the taffrail (`Z=274mm`) through the sternpost into the lower hull cavity (`Z=92mm`).
- **28-Gun Dual-Deck Ordnance / 28门双层舰炮**:
  - `16` lower-deck 24-pdr + `12` upper-deck 12-pdr cannons with stepped 1mm pearwood carriages, 4 trucks, elevation quoins, curved hemp breeching ropes, gunport frames & brass-hinged lids.
  - **Belaying Pin Allocation / 系索栓分配 (`68` base total)**: `46` antique-brass belaying pins mount on Sprint 2 bulwark pinrails (`(7 + 10 + 6) × 2`); `22` pins reserve for Sprint 3 mast fife rails.
  - **Sprint 0 P2 Polish**: Upper-deck `GUN-U3` unified at `X = +24.5 mm` in SSOT (lid aft edge `+16.0 mm`), clearing Sprint 3's mainmast 7th chainplate (`+4.57 mm`) by `11.43 mm` and 8th chainplate (`+14.0 mm`) by `2.00 mm` (note: trim `BH-08` temporary bulwark horn flush with `DK-02` per standard POB practice).

## 2. 1.0 mm Pearwood Laser-Cut Sheets (300 × 200 mm) / 1mm 梨木激光切割板材清单

| Sheet ID | Thickness | Material | Parts | Utilization | Files |
| :--- | :---: | :--- | :---: | :---: | :--- |
| `SHEET-1MM-01` | `1.0 mm` | `Swiss Pearwood` | 30 | 45.6% | `laser/SHEET-1MM-01.dxf` / `.svg` |
| `SHEET-1MM-02` | `1.0 mm` | `Swiss Pearwood` | 94 | 43.4% | `laser/SHEET-1MM-02.dxf` / `.svg` |
| `SHEET-1MM-03` | `1.0 mm` | `Swiss Pearwood` | 44 | 7.0% | `laser/SHEET-1MM-03.dxf` / `.svg` |

## 3. Track A: Taobao Laser Cutting Rules / 淘宝激光切割下单说明
1. Send `laser/SHEET-1MM-01..03.dxf` (DXF R12, units = **mm**, exact `300.0 × 200.0 mm`).
2. **Red (`#FF0000` / ACI 1 — `CUT_OUTER`, `CUT_INNER`)**: **切穿 (Cut Through)** — cut `CUT_INNER` first.
3. **Blue (`#0000FF` / ACI 5 — `ENGRAVE_LINE`, `ENGRAVE_TEXT`)**: **浅雕划线 (Light Vector Score / Engrave)**.
4. **Kerf / 切缝补偿**: Pre-compensated at `0.12 mm` (`+0.06 mm` outer / `-0.06 mm` inner). **请告知客服不要重复开启切缝补偿！**
5. **Recommended Material / 推荐板材**: **1.0 mm 进口瑞士梨木薄板 (Swiss Pearwood 300×200×1.0mm)** — tight grain ideal for 28 gun carriages, window mullions, and cutaway beams.

## 4. Track B: Home Printer 1:1 Tiled A4 PDF & Workshop Diagrams / 家用 A4 1:1 图纸与工艺图
- `pdf/sprint2_details_1mm_A4_1to1.pdf` (`kerf = 0.0 mm` hand-cut nominal, `100.0 mm` H/V calibration bars, `(+)` overlap crosshairs)
- `diagrams/hull_planking_map.svg` (strake belts, per-station taper schedule `BH-01..17`, bow drops, aft stealers & 4-butt shift chart)
- `diagrams/deck_planking_and_cutaway.svg` (all 5 decks, removable midships cutaway framing & `3.0 mm` stern lantern LED conduit)

## 5. Complete Sprint 2 Bill of Materials (100% Part-ID Mapped) / 完整物料清单

| BOM ID | Material / 材质 | Spec (mm) | Net Qty | Order Qty (w/ Spare) |
| :--- | :--- | :--- | :---: | :---: |
| `BOM-S2-PEAR1` | Swiss Pearwood Sheet (1.0mm) | `300 x 200 x 1.0` | 3 | **4 sheets** |
| `BOM-S2-PLK1` | Basswood / Limewood Planking Strip | `1000 x 5.0 x 1.5` | 76 | **88 strips** |
| `BOM-S2-PLK2` | Charred-Oak / Dark Walnut Veneer Strip | `1000 x 4.0 x 0.6` | 95 | **109 strips** |
| `BOM-S2-WALE` | Ebonized Charred-Oak Armor Strip | `1000 x 4.5 x 1.2` | 4 | **4 strips** |
| `BOM-S2-DECK` | Weathered Teak / Maple Deck Strip + Black Caulk Thread | `1000 x 3.5 x 0.5` | 80 | **90 strips** |
| `BOM-S2-OAKTRIM` | Carved Charred-Oak / Pearwood Timber Stock | `assorted 2.0-8.0mm billets` | 8 | **10 billets** |
| `BOM-S2-LANTERN` | Pierced Hexagonal Antique-Brass Lantern Kit + 3mm Warm-White Micro-LED Wire | `1x H38mm + 2x H32mm + 3.0mm wire harness` | 3 | **3 assemblies** |
| `BOM-S2-BARREL-L` | CNC-Turned Blackened Brass Naval Cannon Barrel (Lower 24-pdr) | `L44.0 x breech dia 7.6 x muzzle 4.8` | 16 | **18 pcs** |
| `BOM-S2-BARREL-U` | CNC-Turned Blackened Brass Naval Cannon Barrel (Upper 12-pdr) | `L38.0 x breech dia 6.6 x muzzle 4.2` | 12 | **13 pcs** |
| `BOM-S2-CARHW` | Turned Carriage Truck Wheels (112), Brass Ringbolts, Hinges & Hemp Breeching Rope | `dia 6.4/4.0mm wheels + 1.0mm hemp cord (5m)` | 28 | **30 gun-sets** |
| `BOM-S2-BRASSFIT` | Burnished Antique-Brass Ship Fittings (Belaying Pins, Bell, Rudder Pintles, Anchors, Binnacle) | `68 pins (46 bulwark + 22 Sprint 3 fife rails) + bell + 4 pintles + 2 anchors + helm/compass` | 80 | **93 pcs** |
| `BOM-S2-CRADLE` | Satin Dark Walnut Museum Display Plinth & Engraved Brass Nameplate | `540 x 175 x 64mm plinth + 145 x 11mm brass plates` | 1 | **1 set** |
