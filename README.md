# DreamShipyard — Obsidian Pearl (1:50)

> **1:50 可手工建造博物馆级黑色疾速帆船（*Obsidian Pearl · 黑曜珍珠号*）—— 实体造船全套图纸 + 60 FPS WebGL2 3D 交互“活图纸”**

**[🌊 在线 3D 交互体验](https://ship.qiaclass.com)** · **[🎬 观看 60 秒 1080p 宣传片](https://ship.qiaclass.com/?watch=promo)**（[1080p MP4 直链](https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4)）· **[🪞 备用演示镜像](https://dreamshipyard.hongyangchun.workers.dev)**

[![DreamShipyard 60s Showcase Film](renders/promo_video_poster.png)](https://ship.qiaclass.com/?watch=promo)

*60 秒 1080p 原创宣传片（含原创 6/8 拍航海交响配乐）：全角度 3D 博物馆巡礼 → 实木激光蓝图与掀舱剖面/爆炸装配 → 月夜微浪出海与右舷 14 门礼炮齐射。点击海报即刻进入剧场模式播放。*

一艘受 17–18 世纪经典三桅黑色快速盖伦船启发的**原创历史风格设计**：双层 28 门舰炮、341 条零穿模动静索具、14 面风化黑帆与可掀开的底舱剖面，既是一套可以直接下单加工、亲手拼装上桌的实体帆船模型，也是一台在浏览器里 60 FPS 运行、参数与实物严格一致的 WebGL2 三维「活图纸」工作台。全部几何、工艺与物料唯一来源于 [`shared/ship_spec.json`](shared/ship_spec.json) 单一真值源（严格毫米制），不含任何受版权保护的影视商标或徽记。

---

## 1. 核心参数一览（1:50 实船规格）

| 参数 | 1:50 模型尺寸 | 对应实船尺度 | 说明 |
| :--- | :---: | :---: | :--- |
| **全长 LOA** | **1040 mm** | 52.0 m | 船首斜桅端至后桅主帆桁端 |
| **船体主长** | **760 mm** | 38.0 m | 艏柱前缘至艉柱后缘，流畅快船线型 |
| **最大型宽** | **215 mm** | 10.75 m | 带经典干舷内倾（Tumblehome） |
| **总高** | **840 mm** | 42.0 m | 龙骨底基线至主桅顶帽 |
| **设计水线** | **95 mm** | 4.75 m | 清晰低于下层炮窗线 |
| **舰炮** | **28 门双层火炮** | 16 下层 + 12 上层 | 开启式铰链炮窗盖 + 14° 后倾双层铅格窗艉楼与 3 盏古铜艉灯 |
| **索具与帆装** | **341 条动静索 · 14 面风化黑帆** | 106 三眼 + 92 滑车 | 68 枚拴绳钉 + 46 避炮窗铁链板，支持满帆/半收帆/无帆三态 |
| **物料规模** | **1,020 个零件 · 46 项物料清单** | 11 张激光板 | 全船 [`MASTER_BOM.csv`](blueprints/master/MASTER_BOM.csv) 带参考预算 |

---

## 2. 视觉画廊（精选代表成品图）

**月夜微浪出海 · 满帆夜航**

![Moonlight Ocean Hero](renders/sprint7/01_moonlight_ocean_hero.png)

**右舷 14 门礼炮齐射**

![Starboard Broadside Salute](renders/sprint7/02_starboard_broadside_salute.png)

**满帆博物馆展台全景**

![Full Sail Museum Hero](renders/sprint3/01_full_sail_museum_hero_3q.png)

**黑曜船长掌舵特写（35.6 mm 树脂微雕）**

![Captain at Helm Closeup](renders/sprint5/01_captain_at_helm_closeup.png)

**夜间艉楼烛火灯光与可掀底舱剖面**

![LED Night Lanterns and Cutaway](renders/sprint6/03_led_night_lanterns_and_cutaway.png)

**海军部原木本色涂装方案**

![Paint Scheme Admiralty Wood](renders/sprint6/01_paint_scheme_admiralty_wood.png)

---

## 3. WebGL2 3D 交互「活图纸」工作台

打开 [`ship.qiaclass.com`](https://ship.qiaclass.com)（或[备用镜像](https://dreamshipyard.hongyangchun.workers.dev)）即可在手机/桌面浏览器中获得与实物零件严格对应的 3D 建造工作台：

- **8 阶段落位建造演示**：从 3 mm 船台胎架、5 mm 桦木互锁骨架、双层蒙皮、甲板与艉楼、28 门火炮，一路拼装至三桅锥度桅杆、341 条动静索与 14 面黑帆，支持 `Space` 一键自动演播。
- **帆装三态平滑切换**：满帆 / 半收帆 / 无帆，配合 0–28 kt 实时海风布料波动与 1.6 s 过渡。
- **中段底舱一键掀开**：`DK-CUTAWAY-MAIN` 可拆卸底舱甲板，露出下层火炮甲板全貌。
- **X/Y/Z 三轴剖切与爆炸装配**：任意轴向剖切面 + 分阶段爆炸视图，看清每一层结构。
- **3 套博物馆涂装实时切换**：炭黑做旧 / 海军部原木本色 / 风暴战损，完整保留木纹与亚麻帆缝线。
- **4 分区 5V 烛火 LED 模拟**：与实船电路同参数的呼吸/常亮/熄灭三模式预览。
- **黑曜船长 3 站位切换**：后甲板舵轮 / 船首斜桅 / 主桅桅楼瞭望，1:50 精确钉位。
- **舵轮–舵叶 15:1 机械联动**：舵轮 ±450°（2.5 圈锁止）与 ±30° 舵叶真实枢轴同步。
- **右舷 14 门礼炮齐射**：95 ms 错峰连锁击发，真实后坐力、炮口焰与黑火药硝烟。
- **一键「胡桃木展台 ↔ 月夜微浪出海」**：Gerstner 月夜海浪与船体浮态摇曳（纵摇 ≤ 2.2° / 横摇 ≤ 3.2° / 垂荡 ≤ 6.5 mm）。
- **60 秒宣传片剧场**：`?watch=promo` 自动暂停渲染循环保证 1080p 流畅解码，关闭后无缝恢复 60 FPS。
- **活体蓝图检视器**：点击任意零件弹出卡片，直连零件编号、激光板号、A4 分页、矢量图纸与 BOM 采购行。

![Web Living Controls HUD](renders/sprint7/05_web_living_controls_hud.png)

### 快捷键速查表

| 按键 | 功能 |
| :---: | :--- |
| `1` – `7` | 切换 7 个博物馆机位 |
| `Space` | 播放 / 暂停 8 阶段落位建造演示 |
| `P` | 切换 3 套博物馆涂装方案 |
| `L` | 切换 4 分区 5V 烛火 LED（呼吸/常亮/熄灭） |
| `F` | 切换满帆 / 半收帆 / 无帆 |
| `C` | 掀开 / 盖回中段底舱甲板 |
| `B` | 右舷 14 门礼炮齐射 |
| `R` | 重置工作台视角 |

---

## 4. 实体手工造船资料包（可直接加工落地）

### 4.1 激光切割 1:1 排板（淘宝/图文店直接下单）

- [骨架与船台激光切割 DXF/SVG](blueprints/sprint1/laser/)：5 mm 桦木骨架 4 张 + 3 mm 椴木胎架/副甲板 3 张，含 0.12 mm 切缝补偿、0.10 mm 卡槽配合与零件编号刻线。
- [1 mm 梨木蒙皮与细节 DXF/SVG](blueprints/sprint2/laser/)：3 张瑞士梨木板，168 件精密蒙皮与舾装零件。
- [3 mm 索具板 DXF/SVG](blueprints/sprint3/laser/)：`SHEET-RIG-01` 索具桅顶/桅杆定位板与工装。

### 4.2 家用打印 1:1 A4 蓝图（无激光机也能造）

- [5 mm 骨架 A4 1:1 PDF](blueprints/sprint1/pdf/)、[1 mm 蒙皮细节 A4 1:1 PDF](blueprints/sprint2/pdf/)、[桅杆索具 A4 1:1 PDF](blueprints/sprint3/pdf/)——全船共 **100 页** 1:1 A4 拼接蓝图，每份首页带横竖 **`100.0 mm` 校准尺**（钢尺核对 ≤ 0.10 mm 误差后再拼接）。
- 全流程图文教程见中英双语建造手册 [`docs/BUILD_MANUAL.md`](docs/BUILD_MANUAL.md)。

### 4.3 12K 树脂微雕与 0.30 mm 黄铜蚀刻（光洁度升级）

- [12K 树脂微雕 STL](blueprints/sprint5/stl/)：6 套 100% 闭合水密模型——35.6 mm 黑曜船长 + 8.5 mm 小猴、展翼巴洛克船首像、尾楼浮雕群（9 件/7 组件）、20 件甲板道具、110 mm 船尾小艇，0.03 mm 层厚直出。
- [0.30 mm 黄铜蚀刻片 DXF/SVG](blueprints/sprint5/photo_etch/)：`PE-BRASS-01` 全桥接 83 件——18 灯笼格栅、3 皇冠、56 铰链、展台浮雕铭牌、舵铰链与舵轮铜芯。

### 4.4 涂装配方与 5V 灯光电路

- [涂装旧化配方色板图](blueprints/sprint6/diagrams/paint_swatch_and_weathering_map.svg)：3 套博物馆涂装（炭黑做旧 / 海军部原木本色 / 风暴战损）的分区色板与旧化路线图。
- [涂装与 LED 电路图纸](blueprints/sprint6/diagrams/led_wiring_schematic.svg)：4 分区 10 颗暖光 SMD（2200K–2700K）的 5V USB-C/磁控呼吸接线与实船走线图，总电流 **`135.45 mA @ 5V`**，复用艉柱 3.0 mm 暗管且零干涉可掀底舱。
- 双语涂装与电路实战手册：[`docs/PAINTING_GUIDE.md`](docs/PAINTING_GUIDE.md)。

### 4.5 物料清单与参考预算

[`blueprints/master/MASTER_BOM.csv`](blueprints/master/MASTER_BOM.csv) 按建造顺序列出全部 46 项物料（含备件率与单价），三档参考预算：

| 套件档位 | 内容 | 参考预算 |
| :--- | :--- | :---: |
| **基础实木造船套件** | 骨架/蒙皮/甲板/火炮/索具/帆装全套实木与五金，965 件注册零件 | **¥789.80** |
| **树脂微雕与黄铜蚀刻升级包** | 6 套 12K 树脂微雕 STL + 83 件黄铜蚀刻片，43 件注册零件 | **+¥238.00** |
| **涂装与 5V 灯光升级包** | 涂装旧化材料、微雕上色与 4 分区 5V LED 全套电路，11 件注册零件（含备件） | **+¥242.00** |

三档全收合计约 **¥1,269.80**；另有一面原创黑曜战旗可用帆布余料裁制，**¥0** 额外物料开销。965 + 43 + 11 + 1 = **1,020 件**，与网页 3D「活图纸」交互零件目录逐件对应——即得一艘约 1 米长、可点亮、可亲手拼装的完整博物馆级黑帆船。

---

## 5. 本地运行、部署与自动化校验

### 5.1 本地启动 Web「活图纸」

```bash
cd web
npm install
npm run dev
```

打开终端提示的本地地址（Vite 默认 `http://127.0.0.1:5173`）即可交互浏览。

### 5.2 Cloudflare Workers 部署（`ship.qiaclass.com`）

`web/cloudflare.config.ts` 与 `web/worker.js` 通过 Cloudflare 官方 [`cf` CLI](https://developers.cloudflare.com/cf/) 统一管理静态资产托管、`/media/*` HTTP `206` 流式宣传片与 Logs/Traces 可观测性：

```bash
cd web
cf dev                  # 本地 Workers 运行时（含 /media/* HTTP 206 流式校验）
cf build                # 生产构建
cf deploy --dry-run     # 部署前预检
cf deploy               # 发布至 https://ship.qiaclass.com
```

### 5.3 一键自动化校验

```bash
# 纯 Python 架构红线 + SSOT/工艺/契约校验 + 单元测试 + Web 测试 + Vite 生产构建（14 项）
./scripts/verify_all.sh

# 连同本地 Blender 5.3 Headless 三维网格与装配校验一起运行
./scripts/verify_all.sh --with-blender

# 重新生成 Web 零件目录 JSON 与统一 PBR GLB
python3 blender/export_web_catalog.py
/Applications/Blender.app/Contents/MacOS/Blender -b --python blender/export_web_glb.py
```

### 5.4 顶层目录导航

```text
DreamShipyard/
├── shared/ship_spec.json     # 唯一物理真值源 SSOT（几何/工艺/物料，严格 mm）
├── specs/bom_rules.json      # 板材损耗率、缆绳径级与五金倍增规则
├── blender/                  # 纯 Python 型线与蓝图生成器 + Blender 5.3 三维装配与 PBR GLB 导出
├── blueprints/               # 激光切割 DXF/SVG、A4 1:1 PDF、12K STL、黄铜蚀刻、涂装/LED 图纸与 Master BOM
├── docs/                     # 中英双语建造手册 (BUILD_MANUAL.md) 与双语涂装/灯光手册 (PAINTING_GUIDE.md)
├── web/                      # Three.js WebGL2 交互工作台 + Cloudflare Workers (cf CLI) 与 1080p 宣传片
├── renders/                  # Cycles 博物馆渲染图集与浏览器 WebGL2 实测图集
├── scripts/                  # SSOT/工艺/跨端契约校验脚本与一键 verify_all.sh
├── tests/python/             # 纯 Python 单元测试套件
└── .github/workflows/ci.yml  # GitHub Actions（Python + Node 22 + Vite）
```

---

## 6. 版权与开源声明

- **原创设计**：*Obsidian Pearl / 黑曜珍珠号* 与 *Captain Jackdaw / 黑曜船长*（含小猴、船首像与黑曜战旗）均为 DreamShipyard 原创的历史风格虚构设计与角色，不含任何第三方电影、影视公司或商业商标元素。
- **开源共享**：仓库内的图纸、源代码与文档欢迎自由学习、打印与手工建造分享；请保留原作者署名，未经许可请勿整体商用。
- **单一真值源**：所有尺寸与工艺参数以 [`shared/ship_spec.json`](shared/ship_spec.json) 与 [`specs/bom_rules.json`](specs/bom_rules.json) 为唯一权威来源，任何修改请同步通过 `./scripts/verify_all.sh` 校验。
