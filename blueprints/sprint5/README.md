# DreamShipyard Sprint 5 (Extension Pack A) — 1:50 黑曜船长微雕、12K 树脂船饰、110mm 小艇与 0.3mm 黄铜蚀刻片

## 1. 概述 / Overview
- **定位**: 本扩展包（**Optional Museum Upgrade Pack A**）在保持 Sprints 1–3 基础套件（`33` 项物料、`¥789.80 RMB`、`965` 编号零件）100% 完整兼容的前提下，新增 **43 项** 1:50 博物馆级树脂微雕、船员人物、甲板生活道具、小艇与 `0.30 mm` 黄铜蚀刻片（预估淘宝加工总价 **¥238.00 RMB**）。
- **原创声明 / Original IP**: *Captain Jackdaw（黑曜船长）*、展翼仕女艏雕、巴洛克尾楼海怪卷草浮雕与所有蚀刻纹样均为原创 17–18 世纪航海史风格雕塑，不含任何第三方电影版权标识。

## 2. 淘宝 12K SLA 光固化树脂打印指南 / Taobao 12K MSLA Resin Printing Guide
将 `blueprints/sprint5/stl/` 下全部 **6 份 1:1 毫米级全闭合水密二进制 STL** 发给淘宝 12K/14K 红蜡或高韧深灰光固化代打店铺（推荐 **0.03 mm 层厚**，45° 仰角加细支撑）：

| STL 文件 | 比例实寸 (mm) | 推荐工艺与支撑角度 | 对应 BOM |
| --- | --- | --- | --- |
| `stl/FIG-CAPTAIN-JACKDAW_1to50_36mm.stl` | 身高 `35.6 mm`（鞋底内置 `φ1.0 × 2.5 mm` 铜钉插孔） | 12K 灰树脂 `0.03 mm`；后仰 `45°` 支撑置于鞋底与衣摆背面 | `BOM-S5-RESIN-CAPTAIN` |
| `stl/FIG-MONKEY-COMPANION_1to50.stl` | 坐姿高 `8.5 mm`（落座于 `PROP-BARREL-01` 桶顶） | 与船长同版 12K 打印，底部轻支撑 | `BOM-S5-RESIN-CAPTAIN` |
| `stl/SCULPT-FIGUREHEAD_1to50.stl` | 长 `~56 mm`；内置 **`5.15 mm`** 艏膝卡槽（适配 `5.0 mm` `K-02C` + `0.15 mm` 滑配合） | 45° 斜向打印，支撑避开面庞与羽翼正面 | `BOM-S5-RESIN-FIGUREHEAD` |
| `stl/SCULPT-STERN-RELIEF-SET_1to50.stl` | 9 件实体树脂件（7 组尾楼雕刻：上下双层左右女像柱 4 件 + 海怪卷草额枋 1 件 + 侧廊穹顶/莲瓣垂饰 4 件） | 背面贴底斜置 `35°–45°`，保留浮雕正面极致锐度 | `BOM-S5-RESIN-STERN` |
| `stl/PROP-DECK-LIFE-SET_1to50.stl` | 20 件套：6 橡木朗姆酒桶 + 8 佛兰德盘绳 + 6 三角炮弹架 | 底面抬高 `3 mm` 轻支撑，固化后用 `1000#` 水砂修平底面 | `BOM-S5-RESIN-PROPS` |
| `stl/BOAT-JOLLY-01_1to50_110mm.stl` | `110.0 × 36.0 × 18.0 mm`（壳壁 `>= 1.4 mm`、7 肋骨、4 坐板、4 船桨 + 2 甲板艇座） | 船底朝下抬高 `45°` 倾角，内部免支撑（零破坏肋骨与坐板） | `BOM-S5-RESIN-BOAT` |

### 船长三站位无损插装说明 / Captain 3-Station Pin Mounting
- 在 `FIG-CAPTAIN-JACKDAW` 右靴底 `φ1.0 × 2.5 mm` 预留孔内粘入一段 `φ1.0 mm` 黄铜丝（外露 `2.0 mm`），即可在三个零碰撞船上站位之间随时插拔换景：
  1. **`helm`（默认 · 后甲板舵轮旁）**: `DK-04` (`X=-175.0, Y=+26.0 mm`)，紧邻八辐舵轮与朗姆酒桶上的小猴。
  2. **`bowsprit`（艏楼船首）**: `DK-03` (`X=+296.0, Y=-21.0 mm`)，立于艏斜桅根部远眺前方。
  3. **`maintop`（主桅 D 形桅楼）**: `SPR-TOP-MAIN` (`X=-42.5, Y=0.0, Z=448.25 mm`)，避开满帆主中帆与全部静动索具。

## 3. 0.30 mm 黄铜蚀刻片下单指南 / 0.30mm Brass Photo-Etch Ordering (`PE-BRASS-01`)
- **图纸文件**: `photo_etch/PE-BRASS-01.dxf`（R12 毫米版）与 `photo_etch/PE-BRASS-01.svg`（1:1 核验图），外框尺寸严格 **`120.0 × 80.0 mm`**。
- **工艺参数**: `0.30 mm` 半硬 H62/C260 黄铜板；**红色图层 `FULL_ETCH` (`#FF0000` / ACI 1)** = 双面蚀穿；**蓝色图层 `HALF_ETCH` (`#0000FF` / ACI 5)** = 单面半蚀刻 `0.15 mm`（浮雕纹路、铆钉、铭牌阴底、0.45 mm 微连接桥与 `100.0 × 10.0 mm` 校准尺）。
- **包含 83 件精密铜饰**: `18` 片六角镂空灯笼花窗格栅 + `3` 顶哥特灯笼顶冠 + `56` 枚百合花炮窗铰链（28 对）+ `1` 块阳文铭牌 (`OBSIDIAN PEARL · 1:50 · 1040mm`) + `4` 组舵叶铜铰链带 + `1` 枚罗盘星舵轮徽章。

## 4. Extension Pack A 物料预算表 / Sprint 5 Upgrade Pack A BOM

| BOM ID | 材料与工艺 | 规格 | 推荐数量 | 预估单价 (RMB) | 小计 (RMB) |
| --- | --- | --- | --- | ---: | ---: |
| `BOM-S5-RESIN-CAPTAIN` | 12K MSLA Grey Resin Print: Captain Jackdaw (35.6mm) + Ship's Monkey (8.5mm) | 0.03mm layer, 2 watertight STLs | 1 set | ¥26.00 | ¥26.00 |
| `BOM-S5-RESIN-FIGUREHEAD` | 12K MSLA Resin Print: Baroque Winged-Maiden Figurehead w/ 5.15mm Stem Slot | L56mm, 5.15mm K-02C slot, 0.03mm layer | 1 pc | ¥28.00 | ¥28.00 |
| `BOM-S5-RESIN-STERN` | 12K MSLA Resin Print: Stern Castle Caryatid Pilasters, Kraken Crest & Q-Gallery Cupolas/Finials | 9 physical resin pieces (7 assemblies), 0.03mm layer | 1 set | ¥38.00 | ¥38.00 |
| `BOM-S5-RESIN-PROPS` | 12K MSLA Resin Print: Deck Life Props Set (6 Rum Barrels, 8 Rope Coils, 6 Shot Garlands) | 20 micro-props, 0.03mm layer | 1 set | ¥28.00 | ¥28.00 |
| `BOM-S5-RESIN-BOAT` | 12K MSLA Resin Print: 1:50 Ship's Jolly Boat (110x36x18mm) + 4 Oars + 2 Deck Chocks | wall >= 1.4mm, 7 ribs, 4 thwarts, 0.03mm layer | 1 set | ¥42.00 | ¥42.00 |
| `BOM-S5-PE-BRASS` | 0.30mm Half-Hard C260 Brass Photo-Etch Fret (PE-BRASS-01, 83 Etched Details) | 120 x 80 x 0.30mm (0.15mm half-etch) | 2 sheets | ¥24.00 | ¥48.00 |
| `BOM-S5-PINS-PAINT` | 1.0mm Brass Mounting Pin Wire + Fine Miniature Primer & Acrylic Paint Set | dia 1.0mm brass rod (200mm) + primer + 6 acrylics | 1 kit | ¥28.00 | ¥28.00 |

**Optional Museum Upgrade Pack A 预估合计**: **¥238.00 RMB**（基础三阶段全船 `¥789.80 RMB` + Upgrade Pack A `¥238.00 RMB` = **¥1027.80 RMB**）。
