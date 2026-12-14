# DreamShipyard Sprint 6 (Extension Pack B) — 博物馆级涂装做旧系统、微雕人物上色与 4 区 5V 烛火暖光 LED 电路

## 1. 概述 / Overview
- **定位**: 本扩展包（**Optional Museum Upgrade Pack B**, `packageTier: upgrade_pack_b`）在保持 Sprints 1–3 基础套件（`33` 行、`¥789.80 RMB`、`965` 零件）与 Sprint 5 扩展包 A（`7` 行、`¥238.00 RMB`、`43` 零件）100% 完整兼容的前提下，新增 **11 项** 涂装与灯光注册零件与 **6 项** 物料（预估总价 **¥242.00 RMB**）。
- **完整工艺手册**: 详见 [`docs/PAINTING_GUIDE.md`](../../docs/PAINTING_GUIDE.md)（包含炭黑做旧/原木本色/风暴战损三套配方、35.6mm 黑曜船长微雕分步上色与 4 区 5V LED 焊接走线教程）。

## 2. 矢量图纸 / Workshop Vector Diagrams
- `diagrams/paint_swatch_and_weathering_map.svg` — 三套博物馆涂装色卡、15 语义材质槽（含焦油静索与原麻动索独立分色）与田宫/郡士/AV 漆完整配方总表。
- `diagrams/led_wiring_schematic.svg` — 5.0V USB-C、磁控干簧管开关、PWM 烛火驱动、4 路并联限流电阻欧姆定律图与船体 3.0mm 艉柱穿线剖面图。

## 3. 4 区 5V 暖光 LED 欧姆定律核验 / 4-Zone 5V LED Electrical Summary

| Zone ID | 区域 / Location | SMD 规格 | 数量 | Vf (V) | 独立电阻 (1/8W) | 单路电流 If (mA) | 电阻功耗 P_R (W) | 分区电流 (mA) |
| --- | --- | :---: | :---: | :---: | :---: | ---: | ---: | ---: |
| `LED-ZONE-01` | 尾楼三盏古铜灯笼 / 3 Stern Brass Lanterns | `0603` 2200K | 3 | 2.0 | `200 Ω` | 15.00 | 0.045 | 45.00 |
| `LED-ZONE-02` | 尾楼双层铅格窗与侧廊 / 2-Tier Stern & Quarter Gallery Windows | `0805` 2700K | 4 | 2.8 | `220 Ω` | 10.00 | 0.022 | 40.00 |
| `LED-ZONE-03` | 后甲板罗经箱暖光灯 / Quarterdeck Compass Binnacle Lamp | `0402` 2200K | 1 | 2.0 | `330 Ω` | 9.09 | 0.027 | 9.09 |
| `LED-ZONE-04` | 可掀底舱下层炮甲板吊灯 / Cutaway Lower Gun-Deck Beam Lanterns | `0805` 2400K | 2 | 2.1 | `220 Ω` | 13.18 | 0.038 | 26.36 |

- **控制板静态电流**: `15.0 mA`；**整船总电流**: **`135.45 mA @ 5.0 V`**（`0.677 W`，远低于 `180.0 mA` 上限）。
- **穿线管校核**: 复用 Sprint 2 `3.0 mm` 艉柱暗管 + `0.15 mm` 漆包线（管腔截面积占用率仅 **`2.88%`**）。

## 4. Extension Pack B 物料预算表 / Sprint 6 Upgrade Pack B BOM

| BOM ID | 材料与规格 | 推荐数量 | 预估单价 (RMB) | 小计 (RMB) |
| --- | --- | :---: | ---: | ---: |
| `BOM-S6-WOOD-STAIN` | Wood Stain, India Ink, Pure Tung Oil, Beeswax & Ultra-Matte Varnish Kit (`3x 100ml stain/ink/oil + 60ml matte varnish`) | 1 kit | ¥48.00 | ¥48.00 |
| `BOM-S6-MINI-PAINTS` | Vallejo Model Color & Tamiya Miniature Acrylics, Primer & Sepia/Black Wash Set (`12x 17ml acrylics + 60ml grey primer + 2 washes`) | 1 set | ¥86.00 | ¥86.00 |
| `BOM-S6-BRUSH-TOOLS` | Sable Miniature Detail Brushes (#000/#0/#2 + Drybrush), Wet Palette & Sanding Sponges (`5 brushes + wet palette + 400#-2000# sponges`) | 1 kit | ¥32.00 | ¥32.00 |
| `BOM-S6-LED-CTRL` | 5V USB-C Breakout + Concealed Magnetic Reed Switch + Candle-Flicker PWM Driver & Magnet (`5.0V USB-C + SS14 diode + reed switch + PWM`) | 1 set | ¥28.00 | ¥28.00 |
| `BOM-S6-LED-SMDS` | Pre-Wired Warm SMD LEDs: 3x 0603 (2200K) + 4x 0805 (2700K) + 1x 0402 (2200K) + 2x 0805 (2400K) (`10 active SMD LEDs (14 pcs w/ 1.4x spare)`) | 14 pcs | ¥1.80 | ¥25.20 |
| `BOM-S6-LED-WIRE-RES` | 1/8W Metal-Film Resistors (200/220/330 Ohm), 0.15mm Enameled Magnet Wire, Shrink Tube & Beam Lanterns (`20x 1/8W resistors + 10m 0.15mm wire + fittings`) | 1 kit | ¥22.80 | ¥22.80 |

**Extension Pack B 预估合计**: **¥242.00 RMB**（基础三阶段 `¥789.80` + Pack A `¥238.00` + Pack B `¥242.00` = **¥1269.80 RMB**）。
