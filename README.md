# DreamShipyard — Obsidian Pearl (1:50)

> **[🚀 在线体验 3D「活体蓝图」工作台 · Live 3D Demo (`ship.qiaclass.com`)](https://ship.qiaclass.com)** · **[🎬 观看 60 秒 1080p 宣传片 · Watch Showcase Film](https://ship.qiaclass.com/?watch=promo)** · **[↓ 1080p MP4 直链](https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4)**

[![DreamShipyard 60s Showcase Film](renders/promo_video_poster.png)](https://ship.qiaclass.com/?watch=promo)

*60 秒 1080p 原创宣传片（含原创 6/8 拍航海交响配乐）：0–30s 全角度 3D 博物馆实拍巡礼 → 30–45s 实木激光蓝图与 WebGL2 掀舱剖面/爆炸装配 → 45–60s 月夜微浪出海与右舷 14 门礼炮齐射。点击海报即刻在剧场模式观看，或直接打开 [1080p MP4](https://ship.qiaclass.com/media/obsidian-pearl-promo-v5.mp4)。*

**博物馆级 1:50（约 1 米）可手工建造古帆船模型工程项目** — 受经典三桅黑色快速海盗盖伦船（*Black Pearl* 轮廓启发）的原创历史风格设计，工程代号 **Obsidian Pearl（黑曜珍珠号）**，不含任何受版权保护的影视商标或徽记。

通过 **Single Source of Truth (SSOT)** 参数化驱动，统一生成：
1. **Blender 5.3 参数化三维数字孪生与 Cycles 博物馆级渲染**（Sprint 0–3 全部实木骨架、双层蒙皮、28 门双层火炮、尾楼三灯笼、341 条动静索与双态炭黑亚麻帆）
2. **双轨实木造船图纸**：11 张激光切割 DXF/SVG 排版 + A4 1:1 分页可打印 PDF 蓝图（带 3mm 船台胎架 Building Jig）+ 全船 965 零件 Master BOM（33 行，预估 **¥789.80 RMB**）与中文建造手册
3. **WebGL2 Three.js 交互式「活体蓝图」3D 工作台 (`web/`)**：8 阶段建造时间轴（支持落位动画）、月夜微浪出海模式（DWL `95.0 mm` Gerstner 海浪与船体浮态）、鼓风满帆与原创黑曜战旗、15:1 舵轮—舵叶机械联动、14 门右舷齐射礼炮、3 套涂装与 4 区 5V 烛火 LED 实时切换、满帆/半收帆/无帆切换、可掀底舱剖面、三轴剖切面、爆炸装配视图与点击即查全船 1,020 零件（965 基础件 + 43 Pack A + 11 Pack B + 1 Pack C 原创黑曜战旗）活体蓝图卡片

![Sprint 7 Living Ship & Moonlight Ocean Overview](renders/sprint7/sprint7_overview_sheet.png)

---

## 在线体验与快速启动 WebGL2 3D「活体蓝图」工作台

- **在线演示站点**：[`https://ship.qiaclass.com`](https://ship.qiaclass.com)（Cloudflare Workers 全球边缘托管，支持手机/桌面自适应与 HTTP 206 流式 1080p 宣传片剧场 [`?watch=promo`](https://ship.qiaclass.com/?watch=promo)）

### 本地 Vite 开发预览

```bash
cd web
npm install
npm run dev
```

### Cloudflare Workers 本地运行与部署（`cf` CLI · `ship.qiaclass.com`）

`web/cloudflare.config.ts` 与 `web/worker.js` 通过全局 Cloudflare 官方 [`cf` CLI](https://developers.cloudflare.com/cf/) 统一管理静态资产托管、`/media/*` HTTP `206 Partial Content` 字节流拖拽与全量 Logs/Traces 可观测性（零额外 `web/package.json` 依赖）：

```bash
cd web
cf dev                  # 在本地 Workers 运行时启动（含 /media/* HTTP 206 流式校验）
cf build                # 生成生产构建与 Cloudflare Build Output
cf deploy --dry-run     # 部署前预检（不改动线上）
cf deploy               # 发布至 https://ship.qiaclass.com
```

打开终端提示的本地地址（Vite 默认 `http://127.0.0.1:5173`）即可在浏览器中交互浏览：
- **内置 60 秒宣传片剧场（`▶ 宣传片` / `?watch=promo`）**：打开剧场模式时自动暂停 Three.js 渲染循环以保证 1080p 流畅解码，关闭后无缝恢复 60 FPS 3D 交互。
- **8 阶段建造时间轴（Stage 0 → Stage 7）**：从 3mm 船台胎架、5mm 桦木互锁骨架、双层炭化橡木蒙皮、梁拱柚木甲板与尾楼三灯笼、28 门双层火炮与黄铜舾装，一路拼装至三桅锥度桅杆、341 条动静索与 14 面风化炭黑亚麻帆。
- **点击任意 3D 部件**：高亮定位并弹出「活体蓝图检视器」，直连零件编号、激光板号（`SHEET-*`）、A4 1:1 分页 PDF、矢量工程图、Master BOM 采购行与木工/索具工艺要点。
- **快捷交互**：`1–7` 切换 7 个博物馆机位 · `P` 切换 3 套涂装方案 · `L` 切换 4 区 5V 暖光 LED · `F` 平滑切换满帆/半收帆/无帆 · `C` 掀开/盖回底舱甲板 · `B` 触发 14 门右舷齐射礼炮 · `R` 重置视角 · `Space` 播放 8 阶段落位建造演播。

---

## 核心主尺度（1:50 比例，单位 `mm`）

所有尺寸唯一来源于 [`shared/ship_spec.json`](shared/ship_spec.json)：

| 参数 | 1:50 模型尺寸 | 对应实船尺度 | 说明 |
| :--- | :---: | :---: | :--- |
| **总长 LOA** | **1040.0 mm** | 52.0 m | 船首斜桅端 (`X=+600`) 至后桅主帆桁端 (`X=-440`) |
| **船体长 Hull Length** | **760.0 mm** | 38.0 m | 艏柱前缘 (`X=+380`) 至艉柱后缘 (`X=-380`) |
| **最大船宽 Beam Max** | **215.0 mm** | 10.75 m | 船舯 `BH-08 / BH-09` 最大型宽，带经典干舷内倾（Tumblehome） |
| **总高 Height Overall** | **840.0 mm** | 42.0 m | 龙骨底基线 (`Z=0`) 至主桅顶帽 (`Z=840`) |
| **设计吃水 Draft (LWL)** | **95.0 mm** | 4.75 m | 清晰低于下层炮窗线，流畅快船线型 |
| **全船物料规模** | **965 零件 · 11 激光板** | 33 项 BOM | 预估材料总成本 **¥789.80 RMB**（[`MASTER_BOM.csv`](blueprints/master/MASTER_BOM.csv)） |
| **火炮与艉楼** | **28 门双层火炮** | 16 下层 + 12 上层 | 开启式铰链炮窗盖 + 14° 后倾双层铅格窗艉楼与 3 盏微 LED 古铜艉灯 |
| **索具与帆装** | **341 条动静索 · 14 面帆** | 106 三眼 + 92 滑车 | 68 枚拴绳钉 + 46 避炮窗铁链板，支持满帆/半收帆双态展示 |

---

## 全周期交付成果（Sprint 0 – Sprint 7 · Base Kit + Extension Packs A, B, C）

- **Sprint 0（轮廓与型线基石）**：SSOT 主规范、17 站 PCHIP 船体数学、2D 型线图 [`lines_preview.svg`](renders/sprint0/lines_preview.svg) 与 Cycles 四视角预览 [`sprint0_overview_sheet.png`](renders/sprint0/sprint0_overview_sheet.png)。
- **Sprint 1（POB 骨架与船台胎架）**：48 个 5mm 桦木 / 3mm 椴木零件、7 张激光板（`SHEET-5MM-01..04`, `SHEET-3MM-01..03`）、0.12mm 切缝 + 0.10mm 卡槽配合补偿与 A4 1:1 分页 PDF（[`blueprints/sprint1/`](blueprints/sprint1/)）。
- **Sprint 2（双层蒙皮、火炮与尾楼）**：240 个注册零件、3 张 1mm 瑞士梨木激光板（`SHEET-1MM-01..03`）、4-Butt 错缝蒙皮与甲板图、可掀 `DK-CUTAWAY-MAIN` 底舱剖面、28 门双层火炮与 3 盏微 LED 古铜灯笼（[`blueprints/sprint2/`](blueprints/sprint2/)）。
- **Sprint 3（三桅索具、双态帆与总装手册）**：677 个注册零件、1 张 3mm 索具激光板（`SHEET-RIG-01`）、27 根锥度桅杆/帆桁、106 三眼滑车、92 滑车、341 条零穿模动静索、14 面双态炭黑亚麻帆、全船 [`MASTER_BOM.csv`](blueprints/master/MASTER_BOM.csv) 与中文建造手册 [`docs/BUILD_MANUAL.md`](docs/BUILD_MANUAL.md)。
- **Sprint 4（WebGL2 3D「活体蓝图」工作台）**：统一 PBR GLB 导出管线（`blender/export_web_glb.py`）、确定性零件目录生成器（`blender/export_web_catalog.py`）、Three.js WebGL2 交互工作台（[`web/`](web/)）、跨端 GLB ↔ BOM 契约守卫与实测浏览器 E2E 渲染图集（[`renders/sprint4/`](renders/sprint4/)）。
- **Sprint 5（Extension Pack A — 1:50 黑曜船长微雕、12K 树脂船饰与 0.3mm 黄铜蚀刻片）**：43 项升级零件（`+¥238.00 RMB`）、6 份水密 12K 光固化二进制 STL（`1.28 MiB`）、`120×80×0.30 mm` `PE-BRASS-01` 黄铜蚀刻片（83 件）与三站位船长交互切换（[`blueprints/sprint5/`](blueprints/sprint5/)）。
- **Sprint 6（Extension Pack B — 博物馆涂装做旧系统、微雕人物上色与 4 区 5V 烛火暖光 LED 电路）**：
  - **3 套博物馆级涂装方案（15 语义材质槽，独立保留原麻动索/制退索与焦油静索分色）**：`炭黑做旧（默认 #1E1C1B 非死黑）` / `博物馆原木本色（梨木/胡桃/冬青/黄杨）` / `风暴战损（湿润柏油与盐霜）`，WebGL2 实时切换并完整保留木纹与亚麻帆缝线。
  - **4 区 5V USB-C / 隐蔽磁控干簧管烛火 LED 电路**：`10` 颗暖光微 SMD（`2200K–2700K`，独立 `1/8W` 限流电阻，总电流 **`135.45 mA @ 5.0 V`** `<< 180 mA`，最高电阻功耗 `0.045 W`），复用 Sprint 2 `3.0 mm` 艉柱暗管且零干涉可掀底舱。
  - **双语涂装与电路实战手册**：[`docs/PAINTING_GUIDE.md`](docs/PAINTING_GUIDE.md) · [`paint_swatch_and_weathering_map.svg`](blueprints/sprint6/diagrams/paint_swatch_and_weathering_map.svg) · [`led_wiring_schematic.svg`](blueprints/sprint6/diagrams/led_wiring_schematic.svg) · [`sprint6_bom.csv`](blueprints/sprint6/sprint6_bom.csv)（6 项物料，预估 **`+¥242.00 RMB`**）。

![Sprint 6 Paint Schemes & 4-Zone 5V LED Overview](renders/sprint6/sprint6_overview_sheet.png)
![Sprint 6 WebGL2 Paint & LED Controls](renders/sprint6/05_web_paint_and_led_controls.png)
- **Sprint 7（Extension Pack C — WebGL2 活船动效引擎与月夜微浪出海模式）**：
  - **一键「胡桃木展台 ↔ 月夜出海」场景模式**：自动隐藏胡桃木底座与 3mm 胎架，激活精准对齐设计水线 **`DWL = 95.0 mm`** 的 4 阶 Gerstner GLSL 实时月夜海浪、星空天球、满月银光倒影、船首尾白浪尾流、限制在 SSOT 物理边界内（纵摇 `<= 2.2°` / 横摇 `<= 3.2°` / 垂荡 `<= 6.5 mm`）的船体浮态摇曳，并增强 4 区 5V 暖光 LED 的海面反光对比。
  - **原创黑曜海盗战旗 (`FLAG-BLACK-ENSIGN`) 与风力布料动效**：主桅顶帽与后桅斜桁双战旗（`18×8` 水密细分网格，交叉弯刀 + 八向罗盘渡鸦原创纹章，复用现有 `BOM-S3-SAILCLOTH` 帆布余料，`¥0` 额外 BOM 成本），配合 `0–28 kt` 实时海风驱动全部 14 面满帆与战旗波动及 `1.6s` 平滑收放帆过渡。
  - **真实机械枢轴联动与右舷 14 门礼炮齐射 (`B`)**：`HULL-RUDDER`（倒角前缘，±30° 零干涉）绕艉柱铰链轴与 `FIT-HELM-WHEEL` 绕水平舵轴（`±450°`，精确 `15:1` / `2.5` 圈锁止比）同步联动；右舷 14 门火炮按 `95 ms` 错峰连锁击发（`10.5 mm` 零穿模真实后坐力并精确归零、暖金炮口焰与顺风黑火药硝烟）；黑曜船长呼吸微动严格锚定右靴 `1.0 mm` 插销零位移；8 阶段落位建造动画与零重叠双语 HUD（`60 FPS`）。

![Sprint 7 Moonlight Ocean Hero](renders/sprint7/01_moonlight_ocean_hero.png)
![Sprint 7 Starboard Broadside Salute](renders/sprint7/02_starboard_broadside_salute.png)
![Sprint 7 WebGL2 Living Ship Controls HUD](renders/sprint7/05_web_living_controls_hud.png)

---

## 仓库目录结构

```text
DreamShipyard/
├── shared/ship_spec.json           # 唯一物理真值源 SSOT（严格 mm）
├── specs/bom_rules.json            # 板材损耗率、缆绳径级与五金倍增规则
├── blender/                        # 纯 Python 型线/蓝图生成器 + Blender 5.3 三维装配与 GLB 导出
├── blueprints/                     # Sprint 1..6 激光切割 DXF/SVG、12K STL、PE 蚀刻、涂装/LED 图纸与 Master BOM
├── docs/                           # 中文造船手册 (BUILD_MANUAL.md) 与双语涂装/LED 手册 (PAINTING_GUIDE.md)
├── web/                            # Three.js WebGL2 交互式活体蓝图工作台 + Cloudflare Workers (cf CLI)
│   ├── cloudflare.config.ts        # Cloudflare Workers 配置 (ship.qiaclass.com + Logs/Traces)
│   ├── worker.js                   # /media/* HTTP 206 流式分片与安全响应头 Worker
│   ├── public/media/               # 1080p faststart 宣传片 MP4 与 OG 海报
│   ├── public/models/obsidian_pearl.glb
│   ├── public/data/ship_catalog.json
│   ├── src/                        # state/, scene/, ui/, styles.css, main.js
│   └── tests/                      # workbench.test.js + mediaRangeWorker.test.js
├── renders/sprint0..7/             # 各阶段 Cycles 与浏览器 WebGL2 验收图集
├── scripts/                        # 架构红线、SSOT、各 Sprint 工艺与跨端 GLB 契约校验脚本
├── tests/python/                   # 纯 Python 单元测试套件（Sprint 0..7）
└── .github/workflows/ci.yml        # GitHub Actions Python + Node 22 + Vite CI
```

---

## 验证与重建命令

```bash
# 运行全部纯 Python 校验 + 跨端 GLB/BOM 契约 + Node 单测 + Vite 生产构建
./scripts/verify_all.sh

# 连同本地 Blender 5.3 Headless 全周期（Sprint 0–7）三维校验与 GLB 导出验证一起运行
./scripts/verify_all.sh --with-blender

# 重新生成 Web 目录 JSON 与统一 PBR GLB
python3 blender/export_web_catalog.py
/Applications/Blender.app/Contents/MacOS/Blender -b --python blender/export_web_glb.py
```
