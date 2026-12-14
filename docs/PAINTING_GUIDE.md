# DreamShipyard — *Obsidian Pearl* (1:50) Museum Painting, Weathering & 5V LED Lighting Guide
# 黑曜珍珠号（1:50）博物馆级涂装做旧、微雕人物上色与 4 区 5V 烛火 LED 实战手册

> **Original IP Statement / 原创声明**：*Obsidian Pearl（黑曜珍珠号）* 与 *Captain Jackdaw（黑曜船长）* 均为原创 17–18 世纪历史风格木质古帆船模型设计，不包含任何受版权保护的影视商标、徽记或人物肖像主张。所有尺寸、材质槽与电路参数均唯一来源于 [`shared/ship_spec.json`](../shared/ship_spec.json)。

![Sprint 6 Museum Paint & LED Overview](../renders/sprint6/sprint6_overview_sheet.png)

---

## 目录 / Table of Contents
1. [核心哲学：如何把一艘「黑船」涂出博物馆木纹质感（绝不用死黑 `#000000`）](#1-core-philosophy--why-never-flat-000000-black)
2. [三大博物馆涂装与做旧方案（含田宫 / Vallejo / 木染配方）](#2-three-museum-paint--weathering-schemes)
3. [1:50 黑曜船长（35.6 mm）与小猴（8.5 mm）12K 树脂微雕分步上色](#3-150-captain-jackdaw-356mm--monkey-85mm-miniature-painting-walkthrough)
4. [巴洛克艏雕、尾楼浮雕与 0.30 mm 黄铜蚀刻片（`PE-BRASS-01`）金属底漆与古铜做旧](#4-baroque-figurehead-stern-reliefs--030mm-brass-pe-patina)
5. [4 区 5V USB-C / 磁控干簧管烛火暖光 LED 电路焊接、穿线与封舱前测试](#5-4-zone-5v-flickering-warm-led-circuit-routing--safety)
6. [参考图纸与 Extension Pack B 预算总览](#6-diagrams--extension-pack-b-bom-summary)

---

## 1. Core Philosophy — Why Never Flat `#000000` Black
## 1. 核心涂装哲学：为什么实木黑船绝不能涂成死黑 `#000000`

初学者制作黑色木质帆船模型最常见的误区，就是直接喷涂高遮盖力的纯黑丙烯或纯黑喷罐（`#000000`）。在 1:50（全长 1040 mm）的展陈尺度下，纯死黑会立刻产生三大灾难：
1. **吞噬木纹与错缝**：双层蒙皮 painstakingly 铺设的 0.6 mm 炭化橡木纹路与 4-Butt 错缝会在纯黑漆膜下完全消失，看起来像廉价注塑塑料玩具。
2. **吞噬体量与轮廓**：干舷内倾（Tumblehome）、护舷厚板（`WALE-1 / WALE-2`）与炮窗倒角失去反光过渡，整船缩成一团暗影。
3. **材质光泽混为一谈**：真实的柏油橡木船壳、风化炭黑亚麻帆、打蜡焦油静索与黑化炮管拥有完全不同的粗糙度（Roughness），必须靠「底色暖灰偏炭 + 干扫边缘 + 分区消光/缎面」拉开层次。

**Our Museum Rule / 博物馆铁律**：
- **Base Tone / 基调**：以暖炭黑 `#1E1C1B`（而非 `#000000`）作为默认炭黑船壳基色，优先用 **1:1 异丙醇稀释印度墨汁（India Ink）** 浸染木孔，让木纹纤维自然吸收深黑而高点保留一丝暖褐。
- **Edge Highlighting / 边缘提亮**：用极干的平笔蘸取 **Vallejo 70.872 Chocolate Brown + 70.995 German Grey**，沿护舷棱角、炮窗框、尾楼线脚做几乎不可察觉的微干扫（Drybrush），在博物馆侧逆光下自然勾出木作锐度。
- **Sheen Separation / 光泽分离**：
  - 亚麻帆布（`sails`）严格保持**极哑光（Roughness 0.88）**；
  - 炭化橡木船壳（`hull_outer`）保持**半哑缎面（Roughness 0.56）**；
  - 梁拱柚木甲板（`deck_planks`）用纯桐油擦拭呈现**温润木蜡光泽（Roughness 0.50）**；
  - 古铜五金与蚀刻片（`brass_pe`）保持**低粗糙度金属高光（Roughness 0.30, Metalness 0.90）**。

---

## 2. Three Museum Paint & Weathering Schemes
## 2. 三大博物馆级涂装与做旧方案

所有 3 套方案的 15 个语义材质槽（独立区分焦油静索 `rigging` 与原色粗麻动索/制退索 `running_rigging`）与色卡均同步收录于 [`paint_swatch_and_weathering_map.svg`](../blueprints/sprint6/diagrams/paint_swatch_and_weathering_map.svg)，并可在 WebGL2 3D 工作台中一键实时切换预览。

![Paint Swatch and Blueprints Sheet](../renders/sprint6/04_paint_and_led_blueprints_sheet.png)

### 方案一：炭黑做旧 · 默认 / Scheme 1: Obsidian Weathered (Default, `obsidian_weathered`)
- **视觉定位**：经典 17–18 世纪炭化橡木墨染黑船，沉稳、饱经风霜，木纹、柚木甲板与古铜灯笼形成极致暖冷对比。
- **分步涂装流程 / Step-by-Step**:
  1. **船体双层蒙皮（`hull_outer`: `#1E1C1B`, `wales_trim`: `#171514`）**：
     - 400# → 800# → 1200# 顺木纹精磨，吹净木粉。
     - 薄刷 2 遍 **India Ink 印度墨汁（1:1 异丙醇稀释）**，使木孔发黑而浅层保留胡桃/橡木暖底；待干后用 `2000#` 打磨海绵极轻抛光高点。
     - 护舷 `WALE-1/2` 与船首尾柱补刷 **Vallejo 70.822 German Camo Black Brown**，随后以 **Vallejo 70.872 Chocolate Brown** 极轻干扫棱角。
     - 喷涂 2 遍薄层 **Vallejo 70.520 Matte Varnish** 定色。
  2. **梁拱柚木甲板（`deck_planks`: `#8C633F`）**：
     - 铺板侧边夹 0.25 mm 黑捻缝线或 4B 铅笔涂黑，打磨平整后擦涂稀 **Raw Umber 木染液**。
     - 用 **Tamiya XF-57 Buff** 顺甲板方向轻干扫模拟海盐冲刷泛白，再全甲板薄刷 **Vallejo 73.200 Sepia Wash**，最后手擦 1 遍**哑光纯桐油**。
  3. **内舷板（`bulwark_inner`: `#4F1D18`）**：历史战舰内舷惯用暗红赭石（Red Ochre），以 **Vallejo 70.982 Cavalry Brown + 70.950 Black (4:1)** 调和薄涂两遍。
  4. **风化炭黑亚麻帆（`sails`: `#2B2D32`）**：将 0.18 mm 细亚麻布浸入稀释炭黑布染 + 浓红茶汤（避免死黑偏蓝），烫平缝制后沿帆边与收帆折痕用 **Vallejo 70.995 German Grey** 微干扫，用 `1:4` 白乳胶水轻喷定型。
  5. **展架（`plinth`: `#3D281A`）**：深胡桃木底座擦涂纯桐油 + 蜂蜡膏，轻抛成低反光缎面。

### 方案二：博物馆原木本色 / Scheme 2: Admiralty Natural Wood (`admiralty_natural`)
![Admiralty Natural Wood Render](../renders/sprint6/01_paint_scheme_admiralty_wood.png)
- **视觉定位**：致敬 18 世纪英国海军部（Navy Board / Admiralty Board）原木展陈船模——**零不透明遮盖漆**，完全以不同珍贵硬木天然色差演绎船体结构。
- **分步涂装流程 / Step-by-Step**:
  1. **梨木船壳（`hull_outer`: `#9B6941`）**：选用瑞士梨木或樱桃木二层蒙皮，打磨至 `1500#`，仅擦涂 2 遍**纯桐油（Pure Tung Oil）**，静置 48 小时固化后用**天然蜂蜡膏（Beeswax Paste）**手工抛光。
  2. **黑胡桃护舷与龙骨（`wales_trim`: `#4A2D1B`, `keel_rudder`: `#5F3B22`）**：黑胡桃木条与外龙骨擦涂熟亚麻仁油（Boiled Linseed Oil），天然呈现深巧克力棕与暖梨木的经典撞色。
  3. **浅色冬青/枫木甲板（`deck_planks`: `#D2B992`）**：铺设冬青木或浅枫木条，仅用 4B 铅笔勾缝，**切勿使用偏黄的桐油**，改涂水性透明封闭底漆 + **Vallejo 70.520 哑光清漆**锁住清亮米白色。
  4. **黄杨木船饰与雕像（`sculpt_relief`: `#C89D58`, `captain_coat`: `#8C633B`）**：将 12K 树脂艏雕、尾楼浮雕与船长涂成「精雕黄杨木（Boxwood）」质感——底色 **Vallejo 70.914 Green Ochre + 70.876 Brown Sand (1:1)**，凹缝用生赭油画颜料（Raw Sienna）点渍洗。
  5. **原浆米白亚麻帆（`sails`: `#DFD4BE`）**：0.18 mm 本色比利时亚麻布在淡洋甘菊/绿茶水中微泡 5 分钟去惨白，低温熨烫即可。

### 方案三：风暴战损 / Scheme 3: Storm & Battleworn (`storm_battleworn`)
![Storm & Battleworn Render](../renders/sprint6/02_paint_scheme_storm_battleworn.png)
- **视觉定位**：北大西洋飓风激战后的湿润柏油战船——低粗糙度雨淋反光、水线白盐霜、炮窗黑硝烟与 2200K 琥珀暖灯形成强烈戏剧张力。
- **分步涂装流程 / Step-by-Step**:
  1. **湿润柏油船壳（`hull_outer`: `#171A1E`, `wales_trim`: `#121518`）**：在炭黑底色上薄喷 **Tamiya XF-69 NATO Black**，沿设计吃水线（`Z = 95.0 mm`）用海绵点拍极淡 **Vallejo 70.992 Neutral Grey + 70.951 White (3:1)** 形成干盐霜；全船高光区垂直拖扫 **Tamiya X-35 Semi-Gloss / AK Wet Effects**，模拟雨水沿舷侧流淌的湿润高光（Roughness 降至 `0.20–0.28`）。
  2. **雨淋潮湿甲板（`deck_planks`: `#5A493B`）**：以深浮木渍洗（**Vallejo 70.871 + 70.995** 稀释 1:5）压暗甲板，在排水槽（Waterways）与货舱围板根部局部点涂半光清漆营造积水反光。
  3. **硝烟炮窗（`bulwark_inner`: `#381614`）**：用 **Tamiya Weathering Master B (Soot)** 在 28 个炮窗上缘向上轻扫熏黑火药烟痕。
  4. **重雨风暴帆与海盐铜绿（`sails`: `#1B1E24`, `brass_pe`: `#8F6C36`）**：帆布下缘雾喷深炭灰模拟海水浸透变沉；古铜五金在深棕渍洗后，于铆钉与灯笼接缝极微点染 **Vallejo 72.135 Verdigris Glaze** 铜绿。

---

## 3. 1:50 Captain Jackdaw (35.6mm) & Monkey (8.5mm) Miniature Painting Walkthrough
## 3. 1:50 黑曜船长（35.6 mm）与小猴（8.5 mm）12K 树脂微雕手涂指南

1:50 人物身高仅 `35.6 mm`（脸部高度不足 `4.5 mm`），**绝对禁止厚涂未稀释的漆料**！请全程使用**湿盘（Wet Palette）**与 **#000 / #0 貂毛尖头细笔**，遵循「薄涂多层、靠明暗对比而非描黑线」原则：

1. **IPA 清洗与去支撑（Prep & Wash）**：
   - 将 12K 光固化树脂件在 99% 异丙醇（IPA）中轻刷 2 分钟并二次紫外固化；用 `1000#` 海绵轻轻修去鞋底与衣摆背面的支撑残点。
   - 检查右靴底预留的 **`φ1.0 × 2.5 mm`** 铜销插孔，用 1.0 mm 手钻轻转清孔，暂插一根 40 mm 长废铜丝作为**涂装握柄**（绝不用手指直接捏住模型上色！）。
2. **灰底补土 + 顶光白（Zenithal Priming）**：
   - 均匀薄喷 **Vallejo 70.601 Grey Surface Primer**；
   - 再从正上方 45° 极轻点喷一层 **Vallejo 70.600 White Primer**（Zenithal 顶光底色），立刻显现衣褶、脏辫、罗盘与靴扣的天然受光结构。
3. **肤色分层（Weathered Sailor Skin）**：
   - 底色：**Vallejo 70.815 Basic Skin Tone + 70.876 Brown Sand (2:1)**（模拟常年海风日晒古铜肤色，加水 1:1 稀释刷 2 遍）。
   - 阴影：**Vallejo 73.200 Sepia Wash + 清水 (1:1)** 轻渍眼窝、鼻翼与手部指缝。
   - 提亮：原肤色加 15% 象牙白（`70.918 Ivory`），用 `#000` 笔尖轻点眉骨、鼻梁、颧骨与手背。
4. **标志性红头巾与脏辫（Crimson Bandana & Dreadlocks）**：
   - 头巾底色 **Vallejo 70.957 Flat Red + 70.982 Cavalry Brown (2:1)**，暗部用深棕红渍洗，折痕高点用纯 `70.957 Flat Red` 提亮。
   - 脏辫发束用 **Vallejo 70.822 German Camo Black Brown**，发辫珠饰用 `#000` 笔尖点涂极细微的铜色与红/蓝骨珠。
5. **风化呢料大衣、白衬衫与皮靴腰带（Frock Coat, Linen Shirt & Leather）**：
   - 大衣（`captain_coat`）：**Vallejo 70.898 Dark Sea Blue + 70.995 German Grey (1:1)**，衣领与袖口翻边混入 20% 浅灰干扫提亮边缘。
   - 亚麻衬衣：**Vallejo 70.918 Ivory** 叠涂极淡 **Sepia Wash** 呈现航海泛黄亚麻质感。
   - 腰带与翻口长靴：**Vallejo 70.871 Leather Brown**，靴筒折痕涂黑棕渍洗，皮带高点用浅棕轻扫。
6. **黄铜罗盘、弯刀护手与 8.5 mm 小猴（Brass Accents & Ship's Monkey）**：
   - 罗盘与佩刀护手先涂深黑底，再点涂 **Vallejo 70.801 Brass**，刀刃用 **70.863 Gunmetal Grey** 拉出一道银灰刃线。
   - `FIG-MONKEY-COMPANION`（8.5 mm）通体薄涂 **Vallejo 70.872 Chocolate Brown**，面部与胸毛点染浅米棕（`70.876`），深棕渍洗后坐装于 `PROP-BARREL-01` 桶顶。
7. **消光定色 + 局部亮光点睛 + φ1.0 mm 黄铜插销装配**：
   - 整尊人物喷涂 2 遍极薄 **AK Ultra Matte / Vallejo 70.520 Matte Varnish** 消除一切塑料反光；
   - 仅在眼睛（可选）与黄铜罗盘表盘上点一微滴**亮光清漆（Gloss Varnish）**增加生命力；
   - 截取 `4.5 mm` 长 `φ1.0 mm` 黄铜丝，蘸微量中稠度 CA 胶插入右靴底 `2.5 mm` 孔中（外露 `2.0 mm`），即可在 **`helm`（舵轮） / `bowsprit`（船首） / `maintop`（主桅楼）** 三站位间自由无损换景！

---

## 4. Baroque Figurehead, Stern Reliefs & 0.30mm Brass PE Patina
## 4. 巴洛克艏雕、尾楼浮雕与 `PE-BRASS-01` 黄铜蚀刻片涂装做旧

1. **巴洛克树脂船饰（`SCULPT-FIGUREHEAD`, `SCULPT-STERN-*`）**：
   - **炭黑做旧方案**：黑灰底漆 → 极薄 **Vallejo 70.822 Black Brown** → 羽翼羽毛与海怪卷草凸起处用极干平笔轻扫 **Vallejo 70.998 Bronze + 70.872 Chocolate Brown (1:2)**，呈现岁月磨亮的乌木包浆古铜质感。
   - **原木本色方案**：遵循第 2 节黄杨木配方（Ochre + Brown Sand + Raw Sienna 渍洗）。
2. **`0.30 mm` C260 黄铜蚀刻片（`PE-BRASS-01`, 83 件）**：
   - **脱脂与金属底漆（CRITICAL）**：蚀刻黄铜表面光滑且易残留手油，必须先用异丙醇擦拭脱脂，再薄喷一层透明 **Tamiya Metal Primer（金属底漆）**，防止后续漆膜或渍洗液剥落。
   - **黑化/古铜旧化**：
     - 56 枚炮窗铰链（`PE-GUNPORT-HINGES`）与 4 组舵叶铰链带可用**黄铜黑化液（Brass Black）**浸泡 30 秒，或喷金属底漆后刷涂 **Vallejo 70.863 Gunmetal + 73.201 Black Wash**。
     - 18 片六角灯笼花窗格栅、3 顶哥特灯笼顶冠与底座铭牌（`PE-NAMEPLATE`）保留原黄铜金色，在半蚀刻（`0.15 mm`）凹槽内刷入 **深黑棕油画渍洗液**，静置 10 分钟后用棉签蘸少量稀释剂轻轻擦亮表面阳文与高点，铭牌文字 **`OBSIDIAN PEARL · 1:50 · 1040mm`** 将立刻呈现出博物馆级铸铜立体感！

---

## 5. 4-Zone 5V Flickering Warm LED Circuit, Routing & Safety
## 5. 4 区 5V 烛火暖光 LED 电路焊接、3.0 mm 穿线与安全核验

![4-Zone Night LED & Cutaway Render](../renders/sprint6/03_led_night_lanterns_and_cutaway.png)

完整电路原理图与船体走线剖面详见 [`led_wiring_schematic.svg`](../blueprints/sprint6/diagrams/led_wiring_schematic.svg)。

### 5.1 供电、隐蔽磁控与欧姆定律安全表 / Power, Reed Switch & Ohm's Law Audit
- **输入供电**：`5.0 V DC` USB-C 母座板（带 `5.1 kΩ` CC1/CC2 下拉电阻兼容所有 Type-C 充电头/充电宝 + `SS14` 肖特基防反接二极管 + `500 mA` 自恢复 PTC 保险丝），隐藏安装于胡桃木展架底座 **`PLINTH-BASE-01`** 底部掏空的 `220 × 90 × 14 mm` 暗腔中，USB-C 母座位于腔体后壁（`X = -110.0, Y = 0.0, Z = -41.0 mm`），底座底面铣出一条 `8.0 mm` 宽隐蔽出线浅槽（`X = -110.0 → -270.0 mm, Z = -42.0 mm`，距 2 mm 植绒垫留有 `4.0 mm` 净空），使电源线平整自展架后缘引出不压底座。
- **隐蔽磁控开关（`LED-SW-MAG`）**：干簧管 / 霍尔磁控触发板紧贴底座正面铭牌 `PE-NAMEPLATE` 内侧安装。日常赏鉴时无需触碰或搬动船体，只需手持附带的 N52 小磁铁在铭牌前方轻挥一下，即可循环切换 **`烛火 Flicker` → `常亮 Steady` → `关闭 Off`**！
- **4 路并联限流电阻表（每颗 LED 独立配 1/8W 金属膜电阻，绝不串联混用！）**：

| Zone ID | 位置 / Location | LED 规格与色温 | 数量 | `Vf` | 独立电阻 (1/8W) | 单路电流 `If` | 电阻功耗 `P_R` | 分区总电流 |
| :--- | :--- | :---: | :---: | :---: | :---: | ---: | ---: | ---: |
| `LED-ZONE-01` | 尾楼 3 盏六角古铜灯笼 | `0603` 暖琥珀 `2200 K` | 3 | `2.0 V` | `200 Ω` | **`15.00 mA`** | `0.045 W` | `45.00 mA` |
| `LED-ZONE-02` | 尾楼双层窗 + 左右侧廊花窗 | `0805` 暖白 `2700 K` | 4 | `2.8 V` | `220 Ω` | **`10.00 mA`** | `0.022 W` | `40.00 mA` |
| `LED-ZONE-03` | 后甲板罗经箱暖光微灯 (`LED-BINNACLE-GLOW`) | `0402` 预焊琥珀 `2200 K` | 1 | `2.0 V` | `330 Ω` | **`9.09 mA`** | `0.027 W` | `9.09 mA` |
| `LED-ZONE-04` | 可掀底舱甲板梁吊灯 (`LED-CUTAWAY-LANTERN-01/02`) | `0805` 暖琥珀 `2400 K` | 2 | `2.1 V` | `220 Ω` | **`13.18 mA`** | `0.038 W` | `26.36 mA` |
| **驱动板** | `LED-DRV-PWM` 烛火 PWM 控制板 | 静态功耗 | — | `5.0 V` | — | — | — | `15.00 mA` |
| **整船总计** | **4 区共 10 颗暖光微 SMD LED** | **5.0 V DC USB-C** | **10** | — | **全员 `< 36%` 额定功率** | **`9.09–15.0 mA`** | **`max 0.045 W`** | **`135.45 mA` (`0.677 W`)** |

> **热安全余量**：所有支路电流严格控制在 `5.0–20.0 mA` 最佳寿命区间，所有 1/8W（`0.125 W`）电阻实测功耗最高仅 `0.045 W`（`< 0.08 W` 红线），长时间连续点亮手感完全无温升，绝对保护木质船体安全！

### 5.2 船体隐蔽走线与零干涉步骤 / Hull Routing & Pre-Closure Bench Test
1. **封船壳前先上电烤机（MANDATORY BENCH TEST）**：
   - 在桌面将 4 区共 10 颗预焊微 SMD、全部 1/8W 限流电阻、`LED-DRV-PWM` 与 `LED-SW-MAG` 按原理图焊通，用 `φ1.0 mm` 热缩管包覆全部裸露焊点。
   - 接入 5V USB-C 电源连续点亮 **15 分钟**，逐一核验磁铁挥动切换 `Flicker / Steady / Off` 灵敏、无闪断、电阻无异常发热。
2. **经实心后展架支柱 (`X = -155.0 mm`) 进入船底并分流至 `3.0 mm` 艉柱暗管（Zone 1 & Zone 2）**：
   - 将底座 `PLINTH-BASE-01` 的主供电汇流束在暗腔内行至后展架实心支柱中心 **`X = -155.0, Y = -14.0 mm`**（避开 `K-01B` 龙骨芯板与下纵骨），垂直钻通后支柱与船底蒙皮（`Z = -34.0 → +26.0 → +92.0 mm`）进入封闭底舱——**全程零悬空、零裸露飞线**！
   - 后段支路在底舱 `Z = 92.0 mm` 穿过 `BH-13..BH-16` 预钻 `φ3.0 mm` 过线孔后伸至 `X = -340.0 mm`，顺着 Sprint 2 预留的 `3.0 mm` 艉柱暗管（`X = -340 → -416 mm, Z = 92 → 274 mm`）上引至 Zone 1（3 盏灯笼）与 Zone 2（4 颗花窗漫射灯，窗后贴 80g 半透明硫酸纸柔光）；8 根 `0.15 mm` 漆包线截面积仅占 `3.0 mm` 管腔的 **`2.9%`**，穿线极顺滑。
3. **垂直罗经立管（Zone 3）与右舷舷侧主干走线（Zone 4，零穿甲板、零穿甲板梁、完全避开可掀舱盖！）**：
   - 在下层炮甲板 `DK-PLK-LOWER` 后缘之外的 **`X = -218.0 mm`** 处分出两路上行支路：
     - **Zone 3 罗经立管**：自 `(-218, -14, 92)` 垂直上行至 `(-218, -14, 166)`，折至 `X = -191.0, Y = 0.0 mm` 后垂直穿过 `DK-04` 副甲板与 `FIT-BINNACLE` 底部 `φ0.8 mm` 微孔（`Z = 174 → 198.6 mm`），将 `0402` 灯珠藏入 `LED-BINNACLE-GLOW` 黄铜罩内；
     - **Zone 4 右舷主干与甲板梁吊灯支路**：自 `(-218, -14, 92)` 在 `DK-PLK-LOWER` 后方垂直升至 **`Z = 140.5 mm`**，外偏至右舷舷墙内侧 **`Y = -68.0 mm`**（严格位于可掀底舱口右缘 `yStbdMm = -64.0 mm` 外侧且高于所有下层炮车顶缘 `138.2 mm`、低于主甲板底面 `141.5 mm`），一路笔直前伸至 `X = +42.0 mm`；分别在 `X = -44.0 mm`（`BEAM-06`）与 `X = +42.0 mm`（`BEAM-02`）处先下绕至 `Z = 130.8 mm` 避开挂肘，再沿固定橡木甲板梁底面水平折入 **`LED-CUTAWAY-LANTERN-02` (`X=-44, Y=-34`)** 与 **`LED-CUTAWAY-LANTERN-01` (`X=+42, Y=-8`)**。**全程经 3D `BVHTree` 射线验证与下层甲板、肋骨、甲板梁、火炮及可掀盖 `DK-CUTAWAY-MAIN` 保持 0 碰撞、0 干涉！**
4. **底座暗腔与出线槽收口**：
   - 确认 4 路汇流线在 `PLINTH-BASE-01` 底部掏空腔内与 `LED-DRV-PWM` / `LED-SW-MAG` 焊牢，USB-C 供电线顺着底面 `8.0 mm` 宽隐蔽出线浅槽自 `X = -110 mm` 延伸至展架后缘 `X = -270 mm`（`Z = -42 mm`），最后整面粘覆 2 mm 黑色植绒防滑垫完美遮蔽。

---

## 6. Diagrams & Extension Pack B BOM Summary
## 6. 配套蓝图与 Extension Pack B 预算总览

- 涂装色卡与材质槽工程图：[`blueprints/sprint6/diagrams/paint_swatch_and_weathering_map.svg`](../blueprints/sprint6/diagrams/paint_swatch_and_weathering_map.svg)
- 4 区 5V LED 电路原理与穿线图：[`blueprints/sprint6/diagrams/led_wiring_schematic.svg`](../blueprints/sprint6/diagrams/led_wiring_schematic.svg)
- Extension Pack B 物料清单：[`blueprints/sprint6/sprint6_bom.csv`](../blueprints/sprint6/sprint6_bom.csv)（6 项核心物料，预估 **¥242.00 RMB**）
- WebGL2 3D 工作台交互实测：![WebGL2 Paint & LED Controls](../renders/sprint6/05_web_paint_and_led_controls.png)
