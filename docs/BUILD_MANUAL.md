# DreamShipyard *Obsidian Pearl* (1:50) — Complete Bilingual Illustrated Workshop Build Manual
# 梦想船厂《黑曜珍珠号》(1:50) — 全套双语图文手工制作说明书

> **Scale / 比例**: `1:50` | **LOA / 总长**: `1040.0 mm` | **Hull / 船体长**: `760.0 mm` | **Max Beam / 最大型宽**: `215.0 mm` | **Height / 总高**: `840.0 mm`
> **Method / 工艺**: Plank-on-Bulkhead (POB) Double-Planked Museum Model (`17` Bulkheads, `28` Guns, `3` Brass Stern Lanterns, `14` Weathered Charcoal-Black Linen Sails, `68` Belaying Pins, `341` Rigging Lines)
> **Master SSOT / 单一权威数据源**: `shared/ship_spec.json` & `specs/bom_rules.json`
> **Master Full-Ship BOM / 全船总物料清单**: `blueprints/master/MASTER_BOM.csv` (`965` registered Part IDs, `11` laser sheets, `33` BOM rows, estimated Taobao DIY budget **`¥789.80 RMB`**)

![Sprint 3 Full Sail Museum Hero](../renders/sprint3/01_full_sail_museum_hero_3q.png)

---

## Quick Blueprint & Render Index / 图纸与渲染总览索引

| Phase / 阶段 | Laser Cut DXF/SVG (Track A) | Printable 1:1 A4 PDF & Diagrams (Track B) | Reference Renders / 视觉参考 |
| :--- | :--- | :--- | :--- |
| **Sprint 0 (Lines)** | — | `renders/sprint0/lines_preview.svg` | `renders/sprint0/sprint0_overview_sheet.png` |
| **Sprint 1 (Skeleton & Jig)** | `blueprints/sprint1/laser/SHEET-5MM-01.dxf`..`SHEET-5MM-04.dxf`, `blueprints/sprint1/laser/SHEET-3MM-01.dxf`..`SHEET-3MM-03.dxf` | `blueprints/sprint1/pdf/sprint1_skeleton_5mm_A4_1to1.pdf`, `blueprints/sprint1/pdf/sprint1_jig_subdecks_3mm_A4_1to1.pdf` | `renders/sprint1/sprint1_overview_sheet.png`, `renders/sprint1/laser_sheets_preview.png` |
| **Sprint 2 (Hull, Decks, 28 Guns)** | `blueprints/sprint2/laser/SHEET-1MM-01.dxf`..`SHEET-1MM-03.dxf` | `blueprints/sprint2/pdf/sprint2_details_1mm_A4_1to1.pdf`, `blueprints/sprint2/diagrams/hull_planking_map.svg`, `blueprints/sprint2/diagrams/deck_planking_and_cutaway.svg` | `renders/sprint2/sprint2_overview_sheet.png`, `renders/sprint2/sprint2_pearwood_sheets_preview.png` |
| **Sprint 3 (Masts, Rigging, Sails)** | `blueprints/sprint3/laser/SHEET-RIG-01.dxf` / `blueprints/sprint3/laser/SHEET-RIG-01.svg` | `blueprints/sprint3/pdf/sprint3_masts_rigging_A4_1to1.pdf`, `blueprints/sprint3/diagrams/mast_spar_taper_1to1.svg`, `blueprints/sprint3/diagrams/sail_cutting_patterns_1to1.svg`, `blueprints/sprint3/diagrams/standing_rigging_plan.svg`, `blueprints/sprint3/diagrams/running_rigging_plan.svg` | `renders/sprint3/01_full_sail_museum_hero_3q.png`, `renders/sprint3/02_furled_sail_rigging_showcase_3q.png`, `renders/sprint3/03_rigging_deadeyes_tops_closeup.png`, `renders/sprint3/04_full_profile_elevation_check.png`, `renders/sprint3/sprint3_overview_sheet.png`, `renders/sprint3/sprint3_rigging_sheet_preview.png` |
| **Master BOM** | `blueprints/master/MASTER_BOM.csv` | `blueprints/master/master_manifest.json` | `blueprints/sprint1/README.md`, `blueprints/sprint2/README.md`, `blueprints/sprint3/README.md` |

---

## Stage 0: Workshop Preparation, Master Shopping List & 100.0 mm Calibration
## 第0阶段：工作台准备、淘宝采购总表与 100.0 mm 比例校准

### 0.1 Master Shopping Summary (`blueprints/master/MASTER_BOM.csv`) / 全船采购清单摘要
1. **Laser-Cut Sheets (`11` sheets total / 共11张激光板材)**:
   - `4` sheets (`5` w/ spare) `600 × 400 × 5.0 mm` Baltic Birch Aircraft Plywood (`SHEET-5MM-01`..`SHEET-5MM-04`) -> Keel spine (`K-01A`, `K-01B`), `17` bulkheads (`BH-01`..`BH-17`), and longitudinal stringers (`STR-UP-PA`..`STR-LO-SB`).
   - `3` sheets (`4` w/ spare) `600 × 400 × 3.0 mm` Basswood/Birch Plywood (`SHEET-3MM-01`..`SHEET-3MM-03`) -> Interlocking building jig (`JIG-BASE-A`, `JIG-BASE-B`, gates) & 4 false sub-decks (`DK-SUB-FC`, `DK-SUB-MAIN`, `DK-SUB-QD`, `DK-SUB-POOP`).
   - `3` sheets (`4` w/ spare) `300 × 200 × 1.0 mm` Swiss Pearwood (`SHEET-1MM-01`..`SHEET-1MM-03`) -> `168` precision parts (28 stepped gun carriage cheeks `ORD-CHK-L01P-A`, stern gallery mullions `STN-WIN-UP`, 6 cutaway deck beams `BEAM-01`..`BEAM-06`, hatches `FIT-HATCH-MAIN`, ladders).
   - `1` sheet (`2` w/ spare) `300 × 200 × 3.0 mm` Birch/Basswood (`SHEET-RIG-01`) -> `28` mast & rigging fittings (3 D-shaped fighting tops `SPR-TOP-FORE`, `SPR-TOP-MAIN`, `SPR-TOP-MIZZEN`, 4 mast caps `SPR-CAP-MAIN`, 3 crosstrees `SPR-CTREE-MAIN`, 6 trestletrees `SPR-TTREE-FORE-P`..`SPR-TTREE-MIZZEN-S`, 6 shroud channels `SPR-CHAN-MAIN-S`, 3 U-shaped mast fife rails `SPR-FIFE-FORE`, `SPR-FIFE-MAIN`, `SPR-FIFE-MIZZEN`, and 3 rigging alignment jigs `SPR-JIG-DE-5MM`).
2. **Planking Strips & Dowels / 蒙皮木条与桅杆圆棒**:
   - First hull planking: `88` strips `1000 × 5.0 × 1.5 mm` basswood/limewood (`PLK-1-LOWER`).
   - Second hull planking: `109` strips `1000 × 4.0 × 0.6 mm` charred-oak/walnut veneer (`PLK-2-LOWER`) + `4` rubbing wale strips `1000 × 4.5 × 1.2 mm` (`WALE-1`, `WALE-2`).
   - Cambered decks: `90` strips `1000 × 3.5 × 0.5 mm` weathered teak + black caulk thread (`DK-PLK-MAIN`).
   - Masts & spars: Kiln-dried beech/birch dowel rods (`18, 16, 14 mm` for lower masts/bowsprit + `12, 10, 8, 6, 5, 4 mm` for topmasts, yards, boom & gaff; optional `3 mm` dowel for mast fids).
3. **Ordnance, Hardware, Cordage & Sailcloth / 舰炮、索具五金、缆绳与黑帆布**:
   - `16` lower 24-pdr barrels (`ORD-BARREL-L01P`) + `12` upper 12-pdr barrels + `68` antique-brass belaying pins (`46` bulwark + `22` mast fife rails, billed once in `BOM-S2-BRASSFIT`) + `3` hexagonal pierced brass stern lanterns (`STN-LANTERN-PORT`, `STN-LANTERN-CENTER`, `STN-LANTERN-STBD`) + `3V` warm-white micro-LED kit.
   - `106` 3-hole wooden deadeyes (`DE-5MM` & `DE-3.5MM`, order `92 + 30` w/ spares), `92` wooden single/double pulley blocks (`BLK-5MM-*` & `BLK-3.5MM-*`, order `30 + 76` w/ spares), and waxed rigging cordage in all 7 SSOT diameters (`1.4, 1.2, 1.0, 0.9, 0.8, 0.5, 0.25 mm`, `1.25×` waste factor).
   - Fine-weave weathered charcoal-black linen (`0.18 mm`, `1000 × 600 mm`, covers all 14 sails with `+5.0 mm` hem allowance).

### 0.2 Essential Tools & Mandatory `100.0 mm` Calibration Gate / 必备工具与 100.0 mm 比例校准铁律
- **Tools / 工具**: Hobby knife (#11 blades), jeweler's fret saw, plank bender (electric or soaking jig), mini hand drill (`0.5–3.0 mm` bits), cordless drill (for sanding tapered dowels), sanding blocks (`120 / 240 / 400` grit), needle files, tweezers, small C-clamps & rubber bands, PVA wood glue (Titebond II), medium CA glue, matte tung oil, ebony wood dye, and beeswax block.
- **Laser Cutting Rule (Track A / 淘宝激光切割)**: Send DXF R12 files directly (`RED = Cut Through`, `BLUE = Vector Score/Engrave`). All DXF files are **already pre-compensated for `0.12 mm` kerf (`+0.06 mm` outer / `-0.06 mm` inner)** — explicitly tell the vendor **NOT to apply extra kerf compensation (切勿重复开启切缝补偿)**! Measure the engraved `100.0 × 20.0 mm` calibration box on arrival (`tolerance <= 0.15 mm`).
- **Home Printing Rule (Track B / 家用 A4 打印)**: Print all PDFs at **`100% Actual Size / 无缩放`**. Immediately verify BOTH the horizontal and vertical **`100.0 mm` calibration bars** on page 1 with a steel ruler (`tolerance <= 0.10 mm`) before taping overlap crosshairs `(+)`.

---

## Stage 1: Building Jig & Baltic Birch Skeleton Assembly
## 第1阶段：船台夹具与 5mm 桦木龙骨骨架组装

![Sprint 1 Skeleton in Building Jig](../renders/sprint1/01_skeleton_in_jig_hero_3q.png)

1. **Assemble the Interlocking Building Jig / 拼装船台夹具 (`3.0 mm` Basswood)**:
   - Dry-fit `JIG-BASE-A` and `JIG-BASE-B` on a dead-flat workbench, lock the bottom cross-lap spine rails, and insert the 6 alignment cradle gates (`BH-02`, `BH-05`, `BH-08`, `BH-11`, `BH-14`, `BH-16`). Glue square using a machinist's square.
2. **Join the Scarfed False Keel Spine / 拼接龙骨主梁 (`5.0 mm` Birch)**:
   - Mate forward keel `K-01A` and aft keel `K-01B` at the dovetail scarf joint (`X = -36.0 mm`). Sandwich with twin cheek doublers `K-01D-L` and `K-01D-R`, insert `4× Ø3.0 mm` alignment dowel pins through the pre-cut pin holes, and clamp flat overnight.
   - Verify the 3 raked mast-step mortises (`Fore 2.5°`, `Main 4.0°`, `Mizzen 6.0°`) sit cleanly above the keel rabbet.
3. **Seat All 17 Bulkheads & Longitudinal Stringers / 安装17道肋骨与纵桁**:
   - Dry-fit `BH-01` through `BH-17` into the `5.10 mm` keel slots (leaving `0.10 mm` glue clearance). Verify laser-engraved waterlines (`WL`) align in a dead-straight plane.
   - Slide the scarfed upper hull-clamp stringers (`STR-UP-PA`, `STR-UP-PB`, `STR-UP-SA`, `STR-UP-SB`) and lower bilge stringers (`STR-LO-PA`..`STR-LO-SB`) into bulkhead mortises to lock the skeleton torsionally rigid.
4. **Mount False Sub-Decks / 安装3mm底层副甲板**:
   - Glue `DK-SUB-FC`, `DK-SUB-MAIN`, `DK-SUB-QD`, and `DK-SUB-POOP` onto the cambered bulkhead saddles. Confirm each elliptical raked mast hole clears a test dowel cleanly at both top and bottom faces.

---

## Stage 2: Hull Fairing Bevels & Double Planking (4-Butt Shift)
## 第2阶段：船体顺滑倒角与双层蒙皮（四接缝错位法则）

![Sprint 2 Planking & Hull Hero](../renders/sprint2/01_planked_hull_hero_3q.png)

1. **Fair Bow & Stern Bulkhead Bevels / 顺滑打磨首尾肋骨斜面**:
   - Follow the laser-engraved fairing bevel guide curves on `BH-01`..`BH-05` (bow) and `BH-12`..`BH-17` (stern). Sand with a long flexible sanding batten spanning at least 3 bulkheads so every planking strip seats flush across the full `5.0 mm` bulkhead edge with zero kinks.
   - **Important POB Step / 关键步骤**: Once the outer hull planking reaches sheer level, trim the temporary Sprint 1 bulwark horns on `BH-04`..`BH-13` flush with `DK-02_weather_deck` (especially `BH-08` near `GUN-U3`) so upper-deck cannons and inner bulwarks seat cleanly.
2. **First Planking Layer (`1.5 × 5.0 mm` Basswood / 第一层椴木蒙皮)**:
   - Reference `blueprints/sprint2/diagrams/hull_planking_map.svg` for exact station girths (`BH-01`..`BH-17`).
   - Lay garboard strake (`PLK-1-GARBOARD`) tight into the keel rabbet first, then alternate port and starboard belts (`46` midships strakes/side, `4` bow drop strakes at `BH-01`..`BH-02`, `5` aft stealers at `BH-12`..`BH-17`). Never taper any strip below `2.2 mm` (actual minimum `3.75 mm`).
   - Fill minor gaps with wood filler and sand smooth to a fair surface (`-0.60 mm` inside final SSOT hull lines).
3. **Second Planking Layer (`0.6 × 4.0 mm` Charred-Oak Veneer / 第二层炭化橡木饰面蒙皮)**:
   - Follow the **4-butt shift rule** on `blueprints/sprint2/diagrams/hull_planking_map.svg`: **100% of plank butt joints MUST land directly on bulkhead centers `BH-01`..`BH-17`** with `>= 2` station stagger between adjacent strakes (`57` strakes/side, minimum width `3.00 mm`).
   - Glue proud chamfered rubbing wales **`WALE-1`** and **`WALE-2`** (`1.2 × 4.5 mm`) along the lower hull belt, fairing both bow and sternpost ends cleanly into the hull planking (`>= 4.0 mm` clearance below every lower gunport sill).

---

## Stage 3: Cambered Teak Decking, Removable Cutaway & 3V Stern LED Wiring
## 第3阶段：弧面柚木甲板、可拆中段剖面与船尾3V提灯走线

![Sprint 2 Cutaway & Lower Gun Deck](../renders/sprint2/03_deck_cutaway_lower_gundeck.png)

1. **Lower Gun Deck (`DK-PLK-LOWER`) & Removable Cutaway Bay (`DK-CUTAWAY-MAIN`)**:
   - Reference `blueprints/sprint2/diagrams/deck_planking_and_cutaway.svg`.
   - Plank `DK-PLK-LOWER` first (`0.5 × 3.5 mm` weathered teak with `0.25 mm` black caulk thread between planks and `5.5 mm` central king plank, 4-butt staggered over bulkhead stations).
   - Install the 16 lower-deck cannons (`Stage 4`) **before** closing the upper weather deck!
   - Glue the 6 laser-cut cambered oak deck beams (`BEAM-01`..`BEAM-06` from `SHEET-1MM-01`) across the midships cutaway opening (`BH-07`..`BH-10`, `X ∈ [-54.0, +70.0] mm`). Assemble the lift-off cutaway panel **`DK-CUTAWAY-MAIN`** inside `DK-CUTAWAY-FRAME` with recessed brass lifting rings so it lifts smoothly off the beams to showcase the birch ribs and lower-deck artillery.
2. **Upper Weather, Forecastle, Quarter & Poop Decks / 上层露天甲板铺装**:
   - Plank `DK-PLK-MAIN`, `DK-PLK-FC`, `DK-PLK-QD`, and `DK-PLK-POOP` with `0.5 × 3.5 mm` teak strips, break bulkheads, balustrades, and raised octagonal mast partner collars (`FIT-PARTNER-FORE`, `FIT-PARTNER-MAIN`, `FIT-PARTNER-MIZZEN`).
3. **Stern Castle & `3.0 mm` Warm-LED Conduit / 船尾楼与3mm提灯暗线通道**:
   - Assemble raked transom `STN-TRANSOM-MAIN` (`11.3°` rake), recessed 2-tier leaded gallery windows (`STN-WIN-LO`, `STN-WIN-UP`), contoured quarter galleries (`STN-QGAL-P`, `STN-QGAL-S`), and arched taffrail `STN-TAFFRAIL`.
   - Route insulated `3.0 mm` twin micro-LED leads through **`STN-LED-CHANNEL`** from the 3 pierced hexagonal brass stern lanterns (`STN-LANTERN-PORT`, `STN-LANTERN-CENTER`, `STN-LANTERN-STBD` at `Z = 274..280 mm`) down through the sternpost into the lower hull `3V` coin/AAA battery bay (`Z = 92 mm`). Test illumination before sealing the poop deck!

---

## Stage 4: 28 Dual-Deck Cannons, Carriages & Deck Furniture
## 第4阶段：28门双层舰炮、阶梯炮车与甲板舾装件

![Sprint 2 Upper Deck Ordnance & Fittings](../renders/sprint2/04_upper_deck_ordnance_fittings.png)

1. **Cut & Frame All 28 Gunports / 开凿并镶框28个炮门**:
   - Cut `16` lower-deck ports (`GUN-L1`..`GUN-L8` P/S, `16 × 15 mm`) and `12` upper-deck ports (`GUN-U1`..`GUN-U6` P/S).
   - **Critical Alignment Check (`GUN-U3` Polish)**: Verify `GUN-U3` is centered at **`X = +24.5 mm`** (refined from Sprint 0 so its raised lid clears Mainmast chainplates cleanly by `>= 20.5 mm`, while all 46 chainplates across all 3 channels clear every gunport/lid by `>= 2.0 mm`). Line all 28 openings with `1.0 mm` pearwood frames (`ORD-PORT-L01P`..`ORD-PORT-U06S`) and fit brass-hinged open lids (`ORD-LID-L01P`..`ORD-LID-U06S`).
2. **Assemble 28 Stepped Naval Carriages & Breeching Ropes / 组装28座阶梯炮车与制退索**:
   - Pop `56` stepped carriage cheeks (`ORD-CHK-L01P-A/B`..`ORD-CHK-U06S-A/B`) and transoms from `SHEET-1MM-01`..`SHEET-1MM-03`. Assemble with wooden axles, `112` turned truck wheels, and elevation quoins.
   - Seat all 28 blackened-brass barrels (`ORD-BARREL-L01P`..`ORD-BARREL-U06S`) cleanly into their open trunnion cradles, glue all 4 wheels flush onto the cambered decks, and rig curved `1.1 / 0.9 mm` hemp breeching ropes (`ORD-BREECHING-28`) cleanly outboard of the carriage cheeks to bulwark ringbolts.
3. **Install Deck Furniture & Sprint 2 Bulwark Pinrails / 安装甲板舾装与46根舷墙系索栓**:
   - Bed grated hatches (`FIT-HATCH-MAIN`, `FIT-HATCH-AFT`, `FIT-HATCH-QD`), 6 companionway ladders (`FIT-LADDER-FC-PL`..`FIT-LADDER-POOP-SR`), twin elm-tree bilge pumps (`FIT-PUMP-P`, `FIT-PUMP-S`), octagonal capstan (`FIT-CAPSTAN`), spoked helm wheel (`FIT-HELM`), glowing compass binnacle (`FIT-BINNACLE`), forecastle belfry & brass bell (`FIT-BELFRY`), catheads (`FIT-CATHEAD-P`, `FIT-CATHEAD-S`), and bower anchors (`FIT-ANCHOR-P`, `FIT-ANCHOR-S`).
   - Glue inner bulwark pinrails (`FIT-PINRAIL-MAIN`) and seat the first **`46` antique-brass belaying pins** (`PIN-BUL-FP1`..`PIN-BUL-ZS6`). Reserve the remaining **`22` pins** for Stage 5's mast fife rails (`46 + 22 = 68` total).

---

## Stage 5: Sanding Three-Section Tapered Masts, Spars & Laser-Cut Fighting Tops (`SHEET-RIG-01`)
## 第5阶段：打磨三段渐细桅杆、帆桁与安装激光切割桅楼 (`SHEET-RIG-01`)

![Sprint 3 Laser Sheet & Rigging Overview](../renders/sprint3/sprint3_rigging_sheet_preview.png)

1. **Sand Exact Naval Tapers from Dowel Stock / 按 1:1 放样图打磨渐细桅杆与帆桁**:
   - Print `blueprints/sprint3/diagrams/mast_spar_taper_1to1.svg` (or `blueprints/sprint3/pdf/sprint3_masts_rigging_A4_1to1.pdf`) at `100%` scale.
   - Chuck each beech/birch dowel (`18 / 16 / 14 / 12 / 10 / 8 / 6 / 5 / 4 mm`) into a slow variable-speed drill and wrap `150 -> 240 -> 400` grit sandpaper strips around the spinning dowel, checking diameters at all 5 taper stations against the 1:1 chart with calipers:
     - **Lower Masts**: `SPR-MAST-FORE-LO` (`15.0 -> 11.8 mm`, `16 mm` dowel), `SPR-MAST-MAIN-LO` (`17.0 -> 13.5 mm`, `18 mm` dowel), `SPR-MAST-MIZZEN-LO` (`13.0 -> 10.0 mm`, `14 mm` dowel). File square masthead tenons at the top to key tightly into the mast caps.
     - **Topmasts & Topgallants**: `SPR-MAST-FORE-TM`, `SPR-MAST-MAIN-TM`, `SPR-MAST-MIZZEN-TM` and `SPR-MAST-FORE-TG`, `SPR-MAST-MAIN-TG`, `SPR-MAST-MIZZEN-TG` topped with brass mast trucks.
     - **Bowsprit Assembly**: `SPR-BOWSPRIT` (`14.0 -> 9.5 mm`, steeved at `22.4°`), `SPR-JIBBOOM` (`8.55 -> 4.2 mm`), `SPR-DOLPHIN-STRIKER`, and spritsail yards `SPR-YARD-SPRITSAIL` & `SPR-YARD-SPRITTOP`.
     - **11 Square Yards & Spanker**: Taper symmetrically from center slings to `44%` diameter at yardarms (`SPR-YARD-F1`..`SPR-YARD-F4`, `SPR-YARD-M1`..`SPR-YARD-M4`, `SPR-YARD-Z1`..`SPR-YARD-Z3`), plus `SPR-SPANKER-BOOM` and `SPR-SPANKER-GAFF` with semicircular wooden mast jaws.
2. **Assemble Laser-Cut Mast Fittings (`SHEET-RIG-01`, `3.0 mm` Plywood)**:
   - Release all 28 parts from `blueprints/sprint3/laser/SHEET-RIG-01.dxf`:
     - Glue pairs of trestletrees (`SPR-TTREE-FORE-P`, `SPR-TTREE-MAIN-P`, `SPR-TTREE-MIZZEN-P` & starboard mates) onto the lower mast hounds, seat the D-shaped fighting tops (`SPR-TOP-FORE`, `SPR-TOP-MAIN`, `SPR-TOP-MIZZEN`) horizontally (compensating for the `2.5° / 4.0° / 6.0°` aft rake!), and lock the topmasts forward of the lower mastheads through the double-holed mast caps (`SPR-CAP-FORE`, `SPR-CAP-MAIN`, `SPR-CAP-MIZZEN`, `SPR-CAP-BOWSPRIT`).
     - Fit H-frame topmast crosstrees (`SPR-CTREE-FORE`, `SPR-CTREE-MAIN`, `SPR-CTREE-MIZZEN`) at the topmast hounds.
   - **Step Masts & Mount Mast Fife Rails / 立桅与安装桅根系索架**:
     - Dry-fit all 3 raked lower masts concentrically through the Sprint 2 partner collars (`FIT-PARTNER-*`) and Sprint 1 sub-deck holes down into the false-keel mortises. Sight from dead ahead and dead astern to confirm dead-vertical centerline alignment (`Y = 0.0 mm`) and exact aft rakes (`2.5° / 4.0° / 6.0°`) before gluing!
     - Drill `1.2 mm` holes on the engraved crosshairs of the 3 U-shaped mast fife rails (`SPR-FIFE-FORE`, `SPR-FIFE-MAIN`, `SPR-FIFE-MIZZEN`), mount them cleanly around each mast partner (Main fife rail clears `DK-CUTAWAY-MAIN` and `FIT-PUMP-P/S`), and press in the **`22` remaining brass belaying pins** (`PIN-FIFE-F1`..`PIN-FIFE-F8`, `PIN-FIFE-M1`..`PIN-FIFE-M8`, `PIN-FIFE-Z1`..`PIN-FIFE-Z6`).

---

## Stage 6: Standing Rigging, 3-Hole Deadeyes, Lanyards & Ratlines
## 第6阶段：静索架设、三孔滑轮(Deadeyes)、张紧索与软梯(Ratlines)

![Sprint 3 Deadeyes, Tops & Chainplates Closeup](../renders/sprint3/03_rigging_deadeyes_tops_closeup.png)

> **Golden Rule of Rigging Order / 索具施工黄金法则**: Always rig **inside-out and bottom-to-top** (Bowsprit bobstays -> Lower Shrouds -> Lower Stays -> Ratlines -> Topmast Shrouds -> Topstays -> Backstays -> Running Rigging & Sails) so your hands never fight outer lines! Draw every thread across a beeswax block before rigging to eliminate fuzzy fibers.

1. **Mount Shroud Channels & Gunport-Clearing Chainplates / 安装桅链板与避炮门铁链条**:
   - Glue the 6 laser-cut shroud channels (`SPR-CHAN-FORE-P/S`, `SPR-CHAN-MAIN-P/S`, `SPR-CHAN-MIZZEN-P/S`) flush `4.0 mm` below sheer.
   - Follow `blueprints/sprint3/diagrams/standing_rigging_plan.svg` (Inset 2) and the laser-engraved channel ticks when pinning the lower `5.0 mm` 3-hole deadeyes (`DE-F01P-LO`..`DE-Z05S-LO`) and blackened-brass chainplates (`SPR-CHAINPLATE-01`..):
     - **Main Channel Straddle Check**: Chainplate #2 (`X = -60.5 mm`) and #3 (`X = -39.0 mm`) cleanly straddle `GUN-U4` (`X = -50.0 mm`), and #8 (`X = -4.5 mm`) sits cleanly aft of `GUN-U3` (`X = +24.5 mm`, `20.5 mm` clearance) — **zero gunport or lid interference across all 46 chainplates (`>= 2.0 mm` min clearance)!**
2. **Seize Lower Shrouds & Reeve Lanyards / 绑扎下桅侧支索与穿绕张紧索**:
   - Loop `1.2 mm` tarred black shrouds (Fore/Main) and `0.9 mm` (Mizzen) in pairs over the mastheads (`RIG-ST-SHROUD-M01S`..).
   - Use the laser-cut alignment jig **`SPR-JIG-DE-5MM`** (`8.8 mm` exact center-to-center spacing) to hold each upper deadeye (`DE-M01S-UP`) in a crisp horizontal line above its lower deadeye (`DE-M01S-LO`), seize the shroud around the upper deadeye, then reeve `0.5 mm` tan hemp lanyard (`RIG-ST-LANYARD-M01S`, `bore = 0.70 mm = 1.40×` line dia) cleanly through all 3 holes!
3. **Tie Ratlines / 编织桅梯横索**:
   - Tape a printed `9.5 mm` spacing grid (or hold `SPR-JIG-RATLINE`) behind each shroud fan and tie `0.25 mm` tarred black ratlines (`RIG-ST-RAT-MS-01`..`14`) using clove hitches with a tiny drop of diluted PVA on each knot.
4. **Rig Bobstays, Fore Stays, Inter-Mast Stays & Backstays / 架设首斜桅拉索与零穿帆桅间支索**:
   - Rig heavy `1.4 / 1.0 / 0.8 mm` bobstay and martingale stays (`RIG-ST-BOBSTAY`, `RIG-ST-MARTINGALE-BACK`, `RIG-ST-MARTINGALE-FORE`) under the bowsprit and dolphin striker first to counterbalance the foremast pull.
   - Rig ALL 4 fore stays (`RIG-ST-FORESTAY` at `Z=399`, `RIG-ST-FORETOPSTAY` at `Z=529`, `RIG-ST-FORETOPGALSTAY` at `Z=638`, `RIG-ST-FLYINGJIBSTAY` at `Z=728`) and ALL 7 inter-mast stays (`RIG-ST-MAINSTAY`, `RIG-ST-MAINTOPSTAY`, `RIG-ST-MAINTOPGALSTAY`, `RIG-ST-MAINROYALSTAY`, `RIG-ST-MIZZENSTAY`, `RIG-ST-MIZZENTOPSTAY`, `RIG-ST-MIZZENROYALSTAY`) strictly to the exact collar heights in `blueprints/sprint3/diagrams/standing_rigging_plan.svg`. Every standing AND running rigging line clears ALL `14` sails cleanly in BOTH `full` and `furled` modes (**`0` sail clips!**).
   - Finish with topmast shrouds (`3.5 mm` deadeyes `DE-TM-M1S` seated flush atop the fighting top rims with `SPR-JIG-DE-3.5MM` & `0.25 mm` lanyards), crosstree standing backstays (`0.8 mm`), and yard footropes (`0.25 mm`).

---

## Stage 7: Running Rigging, Dual-Mode Black Linen Sails & 68 Belaying Pins
## 第7阶段：动索滑轮组、双模式黑色亚麻帆缝制与68根系索栓收缆

![Sprint 3 Furled Sail Rigging Showcase](../renders/sprint3/02_furled_sail_rigging_showcase_3q.png)

### 7.1 Choose Your Display Mode: Full Sail vs. Furled (Brailed) / 展示模式选择：满帆 vs 收帆
- **Mode A — Full Weathered Charcoal-Black Sails (`full`)**: Dramatic museum silhouette showcasing all `14` billowed weathered charcoal-black linen sails (`SAIL-F1`..`SAIL-F4`, `SAIL-M1`..`SAIL-M4`, `SAIL-Z2`, `SAIL-Z3`, `SAIL-FORE-STAYSAIL`, `SAIL-OUTER-JIB`, `SAIL-FLYING-JIB`, `SAIL-SPANKER`).
- **Mode B — Furled / Brailed Rigging Showcase (`furled`)**: Sails neatly folded, bunted, and lashed with gasket bands tightly under each yard and along the spanker boom (`renders/sprint3/02_furled_sail_rigging_showcase_3q.png`), leaving the entire deck, `28` guns, cutaway, fighting tops, `92` wooden blocks, and `341`-line rigging spiderweb 100% unobstructed!

### 7.2 Sewing & Bending the 14 Black Linen Sails / 缝制与挂装14面炭黑亚麻帆
1. Print `blueprints/sprint3/diagrams/sail_cutting_patterns_1to1.svg` (or `blueprints/sprint3/pdf/sprint3_masts_rigging_A4_1to1.pdf`) at `100%` scale.
2. Trace each of the 14 sails onto fine-weave charcoal-black linen along the **dashed `+5.0 mm` outer hem cut line**, fold and press a crisp `5.0 mm` perimeter hem (sealed lightly with diluted PVA to prevent fraying), machine- or hand-stitch vertical cloth panel lines every `18.0 mm`, add reef-point rows, and whip a `0.5 mm` bolt-rope tightly around all edges (forming small cringle eyes at the corners).
3. **Full Mode Billowing Trick / 满帆鼓风定型秘诀**: Mist each completed sail with diluted white glue (`1:4` PVA:water) and drape over a gently curved foam cylinder until dry so the sail holds a permanent, lifelike wind-filled belly!
4. Bend the 10 square sails flush under their yards with jackstay robands (zero daylight gap), clip the 3 jibs (`SAIL-FORE-STAYSAIL`, `SAIL-OUTER-JIB`, `SAIL-FLYING-JIB`) directly to their fore stays with wire/thread hanks, and lace `SAIL-SPANKER` along the mizzen mast hoops, gaff, and boom (confirming the spanker boom clears the center stern lantern `STN-LANTERN-CENTER` by `>= 11.8 mm` (`~12–13 mm`)!).

### 7.3 Running Rigging & 68-Pin Belaying Chart / 动索穿绕与68根系索栓分布图
- Follow `blueprints/sprint3/diagrams/running_rigging_plan.svg` step by step, pre-strop all `92` wooden pulley blocks (`BLK-5MM-S/D` bore `1.10 mm` for `0.5–0.8 mm` lines, `BLK-3.5MM-S/D` bore `0.75 mm` for `0.25–0.5 mm` lines — every block satisfies `boreMm >= 1.15 × lineDia`):
  1. **Halyards & Clewlines (`RIG-RN-HAL-SPR-YARD-M1`..)** -> Hoist yards, jibs (distributed across both port & starboard fore fife pins), and square-sail clewlines through masthead blocks (`BLK-HAL-SPR-YARD-M1`) and belay to all **`22` Mast Fife Rail pins** (`PIN-FIFE-F1`..`PIN-FIFE-Z6`, pins `#47–#68`).
  2. **Yard Lifts (`RIG-RN-LIFT-SPR-YARD-M1-S`..)** -> Level every yardarm symmetrically through masthead lift blocks to own-mast bulwark pinrails (`PIN-BUL-FP1`..`PIN-BUL-ZS6`).
  3. **Yard Braces (`RIG-RN-BRACE-SPR-YARD-M1-S`..)** -> Brace all 11 square yards uniformly at **`3.0°`** to catch the quartering breeze while preserving crisp positive clearance from every shroud and backstay, leading through adjacent-mast brace blocks to bulwark pinrails.
  4. **Sheets, Tacks, Jib Sheets & Spanker Vangs (`RIG-RN-SHEET-SAIL-M1-S`, `RIG-RN-SPANKER-VANG-S`)** -> Lead sail clews and gaff vangs cleanly over caprail fairleads (zero hull sheer grazing) to their numbered bulwark pins (`#1–#46`). Finish every belayed pin with a realistic pre-coiled miniature rope hank draped neatly over the pin head!

---

## Stage 8: Charred-Oak Museum Patina & Walnut Display Plinth Mounting
## 第8阶段：炭化橡木博物馆旧化包浆与黑胡桃展台安装

![Sprint 3 Full Profile Elevation Verification](../renders/sprint3/04_full_profile_elevation_check.png)

1. **Charred-Oak Obsidian Patina (`SPR-PATINA-KIT`) / 炭化橡木博物馆包浆工艺**:
   - Apply two thin coats of alcohol-based ebony/charcoal wood dye over the outer walnut hull planking (`PLK-2-LOWER`), rubbing wales (`WALE-1`, `WALE-2`), stern castle, and fighting tops.
   - Lightly dry-brush raised edges, gunport frames, and timber relief with `400`-grit steel wool / warm umber oil so subtle weathered wood grain gleams softly along every strake — **avoid glossy black paint**, which hides woodwork!
   - Rub all tapered spars (`SPR-*`) and cambered teak decks (`DK-PLK-MAIN`) with matte tung/Danish oil and buff gently with a cotton cloth for a rich museum satin sheen.
   - Lightly antique the brass stern lanterns, bell, and 68 belaying pins with warm burnt-umber wash in recesses while keeping highlights burnished.
2. **Final Profile Geometry Check / 完工侧视尺寸终检**:
   - Compare against `renders/sprint3/04_full_profile_elevation_check.png`:
     - Overall length (spanker boom tip to flying jibboom tip): **`1040.0 mm`** (`±1.5%`).
     - Overall height (keel baseline `Z = 0` to Mainmast brass truck): **`840.0 mm`** (`±1.5%`).
     - Mast rakes: Fore **`2.5°`**, Main **`4.0°`**, Mizzen **`6.0°`**; Bowsprit steeve **`22.4°`**.
     - Spanker boom clears `STN-LANTERN-CENTER` top cleanly; zero stay-vs-sail clipping; zero chainplate-vs-gunport interference.
3. **Museum Display Plinth Mounting (`FIT-CRADLE`) / 博物馆实木底座装台**:
   - Seat the finished *Obsidian Pearl* into the dark-walnut contoured display cradle (`FIT-CRADLE`, `540 × 175 × 64 mm`), connect the hidden `3V` battery switch under the plinth base for the 3 glowing stern lanterns, and affix the engraved antique-brass nameplate.
   - Congratulations — your 1:50 museum-grade *Obsidian Pearl* tall ship is complete! / 恭喜！您的 1:50 博物馆级《黑曜珍珠号》古帆船圆满竣工！
