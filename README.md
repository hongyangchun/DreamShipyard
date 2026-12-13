# DreamShipyard — Obsidian Pearl (1:50)

**博物馆级 1:50（约 1 米）可手工建造古帆船模型工程项目** — 受经典三桅黑色快速海盗盖伦船（*Black Pearl* 轮廓启发）的原创历史风格设计，工程代号 **Obsidian Pearl（黑曜珍珠号）**，不含任何受版权保护的影视商标或徽记。

通过 **Single Source of Truth (SSOT)** 参数化驱动，统一生成：
1. **Blender 5.3 参数化三维数字孪生与 Cycles 博物馆级渲染**
2. **双轨实木造船图纸**：激光切割 DXF/SVG 排版 + 1:1 分页可打印 PDF 蓝图（带船台工装 Building Jig）
3. **17 肋骨双层蒙皮 POB（Plank-on-Bulkhead）工艺体系** 与自动化物料清单（BOM）

![Sprint 0 Overview Contact Sheet](renders/sprint0/sprint0_overview_sheet.png)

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
| **结构体系** | 17 肋骨 `BH-01..BH-17` | POB 双层蒙皮 | 5mm 桦木航模胶合板龙骨/肋骨 + 3mm 椴木船台工装 + 1.5mm/0.6mm 双层蒙皮 |
| **火炮配置** | **28 门双层火炮** | 16 下层 + 12 上层 | 开启式铰链炮窗盖 + 古铜/铸铁炮管 |
| **艉楼特征** | 双层铅格花窗 + 3 盏六角古铜艉灯 | 14° 后倾艉封板 | 悬挑式左右舷廊（Quarter Galleries）与雕花艉栏拱冠 |

---

## Sprint 0 预览成果

- **4 视角总览拼图**：[`renders/sprint0/sprint0_overview_sheet.png`](renders/sprint0/sprint0_overview_sheet.png)
- **01 英雄右舷船首 3/4 视角**：[`renders/sprint0/01_hero_starboard_bow_3q.png`](renders/sprint0/01_hero_starboard_bow_3q.png)
- **02 左舷艉楼与三盏古铜艉灯视角**：[`renders/sprint0/02_port_stern_quarter_3q.png`](renders/sprint0/02_port_stern_quarter_3q.png)
- **03 正交右舷总侧视图**：[`renders/sprint0/03_starboard_profile.png`](renders/sprint0/03_starboard_profile.png)
- **04 甲板细节、28 门炮窗与炭化橡木近景**：[`renders/sprint0/04_deck_and_hull_closeup.png`](renders/sprint0/04_deck_and_hull_closeup.png)
- **SSOT 驱动 2D 船体型线图（Sheer / Half-Breadth / Body Plan）**：[`renders/sprint0/lines_preview.svg`](renders/sprint0/lines_preview.svg)

---

## 仓库目录结构

```text
DreamShipyard/
├── shared/
│   └── ship_spec.json              # 唯一物理真值源 SSOT（全部严格以 mm 表示）
├── specs/
│   └── bom_rules.json              # 板材损耗率、板幅、缆绳径级与五金倍增规则
├── blender/
│   ├── ship_spec.py                # 纯 Python SSOT 加载与坐标换算（严禁导入 bpy）
│   ├── hull_lines.py               # 纯 Python 17 站 PCHIP 船体曲面与型线数学（严禁导入 bpy）
│   ├── export_lines_preview.py     # 纯 Python 2D 三视图型线 SVG 生成器
│   ├── mesh_utils.py               # Blender 网格与扫掠几何工具库
│   ├── materials.py                # Cycles PBR 博物馆级程序化材质（炭化橡木/古铜/黑亚麻帆等）
│   ├── build_hull_macro.py         # 放样船壳、龙骨、艏像、舵、护舷材与 28 门火炮
│   ├── build_stern_and_deck.py     # 艉楼、双层花窗、舷廊、3 盏古铜艉灯、甲板设施与胡桃木展架
│   ├── build_masts_and_sails.py    # 艏斜桅、三桅系统、桅楼、索具与风鼓黑色亚麻帆
│   ├── build_silhouette.py         # Sprint 0 总装配脚本、尺寸校验与影棚四灯四机位
│   └── render_previews.py          # Headless Cycles (Metal GPU) 渲染与 2x2 总览图拼图
├── blueprints/                     # Sprint 1+ 激光切割 DXF/SVG 与 1:1 分页 PDF 图纸
├── renders/sprint0/                # Sprint 0 渲染样图与 2D 型线预览
├── scripts/
│   ├── check_architecture.py       # Python/Blender AST 架构红线检查
│   ├── check_ssot_schema.py        # SSOT 与 BOM 工程合理性校验
│   ├── verify_blender_scene.py     # Headless Blender 几何与主尺度容差校验
│   └── verify_all.sh               # 一键全量校验脚本（支持 --with-blender）
├── tests/python/
│   └── test_ssot_and_hull.py       # SSOT、船体型线数学、炮窗边界与 SVG 确定性单测
└── .github/workflows/ci.yml        # GitHub Actions 持续集成
```

---

## 快速命令

```bash
# 运行全部纯 Python 架构红线、SSOT 校验、单元测试与 2D SVG 一致性检查
./scripts/verify_all.sh

# 连同本地 Blender 5.3 Headless 三维主尺度容差校验一起运行
./scripts/verify_all.sh --with-blender

# 单独重新生成 2D 型线预览 SVG
python3 blender/export_lines_preview.py

# 使用 Blender 5.3 Headless 重建三维模型并渲染 4 视角 + 2x2 总览拼图
/Applications/Blender.app/Contents/MacOS/Blender -b --python blender/render_previews.py
```

---

## 路线图（Sprint 0 – Sprint 4）

- **Sprint 0（当前）**：仓库地基、SSOT 主规范、架构红线、纯 Python 船体型线数学与 2D 型线图、1:50 *Obsidian Pearl* 三维比例轮廓与 Cycles 博物馆级四视角预览。
- **Sprint 1**：龙骨与 17 肋骨激光切割骨架、3mm 船台工装（Building Jig）、卡槽公差自动补偿（0.12mm 切缝 / 0.10mm 配合间隙）与 1:1 DXF/SVG/分页 PDF 蓝图导出。
- **Sprint 2**：船壳双层蒙皮展平排板、甲板精细配件、火炮炮架、艉楼精雕蚀刻片与自动 BOM 清单生成。
- **Sprint 3**：三桅索具动静索全图、帆型裁剪纸样、滑轮/三眼滑车清单与分步组装工艺手册。
- **Sprint 4**：Web 端 Three.js 交互式 3D 数字孪生与分步爆炸图/组装导览。
