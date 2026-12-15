"""
Deterministic Pure-Python Web Catalog Builder for DreamShipyard Sprint 4.

Synthesizes `web/public/data/ship_catalog.json` strictly from:
  - `shared/ship_spec.json` (SSOT dimensions & engineering parameters)
  - `blueprints/master/master_manifest.json` (all 965 canonical Part IDs)
  - `blueprints/master/MASTER_BOM.csv` (all 33 BOM rows, ¥789.80 RMB)
  - `blueprints/sprint1..3/parts_manifest.json` (laser sheets, specs & areas)

NEVER imports `bpy` or `bmesh`. Supports `--check` for CI determinism audits.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

from hull_lines import HullLines
from ship_spec import PROJECT_DIR, deck_z_at_mm, load_ship_spec
from sprint6_paint_and_led import evaluate_led_circuit
from sprint7_animations import build_sprint7_catalog_payload

DEFAULT_CATALOG_PATH = os.path.join(PROJECT_DIR, "web", "public", "data", "ship_catalog.json")
DEFAULT_BOOTSTRAP_PATH = os.path.join(PROJECT_DIR, "web", "public", "data", "ship_bootstrap.json")

STAGES_DEF: list[dict[str, Any]] = [
    {
        "stage": 0,
        "id": "stage-0",
        "titleZh": "Stage 0 · 3mm 船台定位胎架",
        "titleEn": "Stage 0 · 3mm Building Jig",
        "subtitleZh": "防扭曲基准船台与 6 道定位门框",
        "subtitleEn": "Anti-twist keel spine & 6 station alignment gates",
        "descriptionZh": "拼装 3mm 椴木胶合板船台底板、双脊轨与 6 道隔框定位门框，确保龙骨与 17 道肋骨绝对垂直无扭曲。",
        "descriptionEn": "Assemble the 3mm basswood jig base, twin spine rails, and 6 alignment gates to lock keel & bulkhead squareness.",
        "cameraPreset": "jig",
        "buildManualChapter": "docs/BUILD_MANUAL_ZH.md#stage-0",
    },
    {
        "stage": 1,
        "id": "stage-1",
        "titleZh": "Stage 1 · 5mm 桦木龙骨与 17 道隔框",
        "titleEn": "Stage 1 · 5mm Birch Skeleton & Sub-Decks",
        "subtitleZh": "企口嵌接主龙骨、17 肋骨、8 道纵骨与 4 副甲板",
        "subtitleEn": "Scarf-keyed backbone, 17 bulkheads, 8 stringers & 4 sub-decks",
        "descriptionZh": "以 4 枚 3mm 黄铜定位销锁紧 K-01A/B 嵌接龙骨，依次插入 BH-01..17 隔框、上下纵骨与 3mm 梁拱副甲板。",
        "descriptionEn": "Pin the K-01A/B scarfed false keel with four 3mm dowels, interlock BH-01..17 bulkheads, stringers, and 3mm sub-decks.",
        "cameraPreset": "jig",
        "buildManualChapter": "docs/BUILD_MANUAL_ZH.md#stage-1",
    },
    {
        "stage": 2,
        "id": "stage-2",
        "titleZh": "Stage 2 · 双层船壳蒙板与护舷厚板",
        "titleEn": "Stage 2 · Double Hull Planking & Wales",
        "subtitleZh": "1.5mm 椴木初层 + 0.6mm 炭化橡木复层 + 护舷 + 艏雕",
        "subtitleEn": "1.5mm limewood 1st + 0.6mm charred-oak 2nd planking, wales & figurehead",
        "descriptionZh": "削磨肋骨倒角后铺设双层船壳蒙皮（4-Butt 错缝规则），加装 WALE-1/2 护舷、舵叶黄铜铰链与展翼艏雕，并移入胡桃木展架。",
        "descriptionEn": "Fair bulkhead bevels, lay double hull planking (4-butt shift), mount rubbing wales, rudder pintles, figurehead, and seat on walnut plinth.",
        "cameraPreset": "hero",
        "buildManualChapter": "docs/BUILD_MANUAL_ZH.md#stage-2",
    },
    {
        "stage": 3,
        "id": "stage-3",
        "titleZh": "Stage 3 · 梁拱错缝甲板、可掀底舱与尾楼三灯笼",
        "titleEn": "Stage 3 · Cambered Decks, Cutaway & Stern Lanterns",
        "subtitleZh": "5 层柚木甲板、6 道橡木甲板梁、L 型可掀剖面与尾楼花窗",
        "subtitleEn": "5 teak decks, 6 cambered beams, lift-off cutaway & 3 brass lanterns",
        "descriptionZh": "铺设 3.5mm 柚木甲板与 0.25mm 黑捻缝，制作可掀开的 BH-07..BH-10 中段底舱剖面，并安装后倾 14° 尾楼、双层铅格窗与 3 盏六角古铜灯笼。",
        "descriptionEn": "Plank all 5 cambered decks with black caulking, fit the removable BH-07..10 cutaway bay, and finish the raked stern transom & 3 glowing brass lanterns.",
        "cameraPreset": "cutaway",
        "buildManualChapter": "docs/BUILD_MANUAL_ZH.md#stage-3",
    },
    {
        "stage": 4,
        "id": "stage-4",
        "titleZh": "Stage 4 · 28 门双层火炮与黄铜甲板舾装",
        "titleEn": "Stage 4 · 28 Dual-Deck Cannons & Deck Fittings",
        "subtitleZh": "16 门下层 24 磅炮 + 12 门上层 12 磅炮 + 舵轮绞盘锚具",
        "subtitleEn": "16 lower 24-pdr & 12 upper 12-pdr guns, capstan, helm, belfry & anchors",
        "descriptionZh": "组装 28 门阶梯梨木炮车与黑铜炮管（含制退粗麻索与开启炮窗盖），并安装内舷板、货舱格栅、梯道、绞盘、舵轮罗经箱、舰钟与双锚。",
        "descriptionEn": "Rig all 28 stepped cannon carriages, turned brass barrels, breeching ropes, gunports, hatches, ladders, capstan, helm, binnacle, belfry & anchors.",
        "cameraPreset": "deck",
        "buildManualChapter": "docs/BUILD_MANUAL_ZH.md#stage-4",
    },
    {
        "stage": 5,
        "id": "stage-5",
        "titleZh": "Stage 5 · 三段锥度桅杆、D 形桅楼与帆桁",
        "titleEn": "Stage 5 · Tapered Masts, Fighting Tops & Yards",
        "subtitleZh": "27 根锥度榉木圆棒、3 座 D 形桅楼、6 支索台与 3 桅拴绳架",
        "subtitleEn": "27 tapered spars, 3 D-tops, 6 shroud channels & 3 mast fife rails",
        "descriptionZh": "按 1:1 锥度模板打磨前/主/后三桅、艏斜桅与 15 根帆桁，装配 SHEET-RIG-01 激光切割 D 形桅楼、桅帽、横桁与舷侧支索台。",
        "descriptionEn": "Taper all 27 beechwood masts & yards to 1:1 profiles and fit laser-cut SHEET-RIG-01 D-shaped fighting tops, caps, channels & fife rails.",
        "cameraPreset": "rigging",
        "buildManualChapter": "docs/BUILD_MANUAL_ZH.md#stage-5",
    },
    {
        "stage": 6,
        "id": "stage-6",
        "titleZh": "Stage 6 · 341 条动静索具与滑车拴绳系统",
        "titleEn": "Stage 6 · 341 Standing/Running Lines & Hardware",
        "subtitleZh": "106 三眼滑车、92 滑车、46 避炮窗铁链板与 68 拴绳钉",
        "subtitleEn": "106 deadeyes, 92 blocks, 46 chainplates & 68 brass belaying pins",
        "descriptionZh": "先黑后棕依次架设 246 条焦油静索（支索、侧支索、三股系索与脚踏绳）与 95 条本色动索（提帆索、转帆索、帆脚索），全部归位至 68 枚拴绳钉。",
        "descriptionEn": "Rig 246 tarred standing lines (stays, shrouds, lanyards, ratlines) then 95 tan running lines through 106 deadeyes, 92 blocks & 68 belaying pins.",
        "cameraPreset": "rigging",
        "buildManualChapter": "docs/BUILD_MANUAL_ZH.md#stage-6",
    },
    {
        "stage": 7,
        "id": "stage-7",
        "titleZh": "Stage 7 · 14 面风化炭黑亚麻帆全装",
        "titleEn": "Stage 7 · 14 Weathered Charcoal-Black Linen Sails",
        "subtitleZh": "10 面横帆 + 3 面三角前帆 + 1 面后桅纵帆（支持满帆/半收帆）",
        "subtitleEn": "10 square sails, 3 jibs & 1 spanker (Full / Furled / Bare Poles)",
        "descriptionZh": "按 1:1 帆型纸样缝制 14 面炭黑亚麻帆（含 +5mm 卷边与 0.5mm 帆边索），支持满帆鼓风展示或捆扎半收帆展示，完成博物馆级整船落成。",
        "descriptionEn": "Stitch all 14 charcoal-black linen sails (+5mm hem & 0.5mm bolt-ropes) and switch live between Full Sail, Furled, and Bare Poles showcase modes.",
        "cameraPreset": "hero",
        "buildManualChapter": "docs/BUILD_MANUAL_ZH.md#stage-7",
    },
]

CAMERA_PRESETS: dict[str, dict[str, Any]] = {
    "hero": {
        "id": "hero",
        "key": "1",
        "labelZh": "整船主视角",
        "labelEn": "Hero",
        "position": [1.18, 0.56, 1.50],
        "target": [0.06, 0.35, 0.0],
        "fov": 38,
        "ortho": False,
    },
    "stern": {
        "id": "stern",
        "key": "2",
        "labelZh": "尾楼三灯笼",
        "labelEn": "Stern",
        "position": [-0.88, 0.29, 0.42],
        "target": [-0.36, 0.21, 0.0],
        "fov": 36,
        "ortho": False,
    },
    "cutaway": {
        "id": "cutaway",
        "key": "3",
        "labelZh": "底舱剖面",
        "labelEn": "Cutaway",
        "position": [0.16, 0.54, 0.68],
        "target": [0.01, 0.19, -0.01],
        "fov": 38,
        "ortho": False,
    },
    "deck": {
        "id": "deck",
        "key": "4",
        "labelZh": "甲板火炮",
        "labelEn": "Ordnance",
        "position": [-0.26, 0.44, 0.50],
        "target": [-0.03, 0.17, 0.0],
        "fov": 38,
        "ortho": False,
    },
    "rigging": {
        "id": "rigging",
        "key": "5",
        "labelZh": "桅楼索具",
        "labelEn": "Rigging",
        "position": [0.46, 0.46, 0.78],
        "target": [-0.02, 0.38, 0.0],
        "fov": 38,
        "ortho": False,
    },
    "profile": {
        "id": "profile",
        "key": "6",
        "labelZh": "正交侧视",
        "labelEn": "Profile",
        "position": [0.06, 0.38, 2.25],
        "target": [0.06, 0.38, 0.0],
        "fov": 26,
        "ortho": True,
    },
    "jig": {
        "id": "jig",
        "key": "7",
        "labelZh": "船台骨架",
        "labelEn": "Jig",
        "position": [0.76, 0.40, 0.78],
        "target": [-0.01, 0.10, 0.0],
        "fov": 38,
        "ortho": False,
    },
}


def _load_bom_rows() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    csv_path = os.path.join(PROJECT_DIR, "blueprints", "master", "MASTER_BOM.csv")
    rows: list[dict[str, Any]] = []
    by_id: dict[str, dict[str, Any]] = {}
    with open(csv_path, "r", encoding="utf-8", newline="") as fh:
        for raw in csv.DictReader(fh):
            entry = {
                "bomId": raw["item_id"],
                "sprint": int(raw["sprint"]),
                "category": raw["category"],
                "material": raw["material"],
                "specMm": raw["spec_mm"],
                "netQty": raw["net_qty"],
                "recommendedQtyWithSpare": raw["recommended_qty_with_spare"],
                "unit": raw["unit"],
                "estUnitCny": round(float(raw["est_unit_cny"]), 2),
                "estSubtotalCny": round(float(raw["est_subtotal_cny"]), 2),
                "packageTier": "upgrade_pack_b" if int(raw["sprint"]) == 6 else ("upgrade_pack_a" if int(raw["sprint"]) == 5 else "base"),
                "notes": raw["notes"],
            }
            rows.append(entry)
            by_id[entry["bomId"]] = entry
    return rows, by_id


def _load_sprint_manifests() -> dict[str, dict[str, Any]]:
    details: dict[str, dict[str, Any]] = {}
    for sprint in (1, 2, 3, 5, 6):
        path = os.path.join(PROJECT_DIR, "blueprints", f"sprint{sprint}", "parts_manifest.json")
        if not os.path.exists(path):
            continue
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        for p in data.get("parts", []):
            rec = dict(p)
            rec["_sprint"] = sprint
            details[p["partId"]] = rec
    return details


def _classify_stage_and_category(part_id: str, raw_cat: str) -> tuple[int, str]:
    if raw_cat == "jig":
        return 0, "jig"
    if raw_cat in ("backbone", "keel_external", "bulkhead", "stringer", "subdeck"):
        return 1, "skeleton"
    if raw_cat in ("first_planking", "second_planking", "rubbing_wales", "hull_carvings", "hull_hardware", "display_cradle", "sculpt_figurehead"):
        return 2, "planking"
    if raw_cat == "deck_cutaway":
        return 3, "cutaway"
    if raw_cat in ("deck_planking", "deck_beams"):
        return 3, "deck"
    if raw_cat in ("stern_castle", "stern_windows", "stern_lanterns", "sculpt_stern_relief"):
        return 3, "stern"
    if raw_cat in ("ordnance_barrel", "ordnance_carriage", "ordnance_gunport", "ordnance_hardware"):
        return 4, "ordnance"
    if raw_cat in ("deck_hatches", "deck_ladders", "deck_furniture", "deck_fittings_brass", "figure_captain", "figure_companion", "prop_deck_life", "boat_jolly"):
        return 4, "fittings"
    if raw_cat == "photo_etch_brass":
        return (2 if part_id in ("PE-NAMEPLATE", "PE-RUDDER-PINTLES") else (3 if part_id == "PE-LANTERN-GRILLES" else 4)), "fittings"
    if raw_cat in ("led_control", "led_zone", "led_hardware", "paint_finish"):
        if part_id == "LED-BINNACLE-GLOW" or part_id == "LED-ZONE-03":
            return 4, "fittings"
        if part_id in ("LED-SW-MAG", "LED-DRV-PWM", "FINISH-WOOD-SCHEME"):
            return 2, "fittings"
        if part_id == "FINISH-MINI-ACRYLIC":
            return 4, "fittings"
        return 3, "stern" if part_id in ("LED-ZONE-01", "LED-ZONE-02") else "deck"
    if raw_cat in (
        "mast_lower", "mast_upper", "bowsprit", "bowsprit_upper", "square_yard",
        "spritsail_yard", "spanker_spar", "fighting_top", "mast_cap", "crosstree",
        "trestletree", "shroud_channel", "fife_rail", "rigging_jig", "finish",
    ):
        return 5, "masts"
    if raw_cat in ("rigging_standing", "rigging_running", "deadeye", "block", "chainplate", "belaying_pin_fife"):
        return 6, "rigging"
    if raw_cat in ("sail_square", "sail_jib", "sail_spanker"):
        return 7, "sails_full"
    raise ValueError(f"Unclassified part {part_id} (category={raw_cat})")


def _material_bilingual(bom_id: str, detail: dict[str, Any]) -> tuple[str, str, str]:
    table: dict[str, tuple[str, str, str]] = {
        "BOM-S1-PLY5": ("5.0mm 航空级桦木五层胶合板", "5.0mm Baltic Birch 5-Ply", "5.0 mm 板厚"),
        "BOM-S1-PLY3": ("3.0mm 椴木/桦木三层胶合板", "3.0mm Basswood/Birch 3-Ply", "3.0 mm 板厚"),
        "BOM-S1-PIN3": ("φ3.0mm 实心黄铜/硬木定位销", "dia 3.0mm Brass/Hardwood Pin", "φ3.0 × 16.0 mm"),
        "BOM-S1-GLUE": ("木工白乳胶 (Titebond II/III)", "Aliphatic PVA Wood Glue", "237 ml"),
        "BOM-S2-PEAR1": ("1.0mm 瑞士梨木激光精雕薄板", "1.0mm Swiss Pearwood Laser Sheet", "1.0 mm 板厚"),
        "BOM-S2-PLK1": ("1.5×5.0mm 椴木初层蒙皮木条", "1.5×5.0mm Limewood 1st Planking Strip", "1.5 × 5.0 mm"),
        "BOM-S2-PLK2": ("0.6×4.0mm 炭化橡木/黑胡桃木皮条", "0.6×4.0mm Charred-Oak/Walnut Veneer", "0.6 × 4.0 mm"),
        "BOM-S2-WALE": ("1.2×4.5mm 乌黑炭化橡木护舷材", "1.2×4.5mm Ebonized Oak Rubbing Wale", "1.2 × 4.5 mm"),
        "BOM-S2-DECK": ("0.5×3.5mm 做旧柚木甲板条 + 黑捻缝", "0.5×3.5mm Weathered Teak Deck Strip", "0.5 × 3.5 mm"),
        "BOM-S2-OAKTRIM": ("炭化橡木/梨木实木雕件坯料", "Carved Charred-Oak / Pearwood Timber", "2.0–8.0 mm 实木"),
        "BOM-S2-LANTERN": ("镂空六角做旧古铜灯笼 + 3mm 暖白微LED", "Pierced Antique-Brass Lantern + 3mm LED", "H32–38 mm / φ3mm 线道"),
        "BOM-S2-BARREL-L": ("CNC 车削黑化黄铜 24 磅下层炮管", "Turned Blackened-Brass 24-pdr Barrel", "L44.0 × φ7.6/4.8 mm"),
        "BOM-S2-BARREL-U": ("CNC 车削黑化黄铜 12 磅上层炮管", "Turned Blackened-Brass 12-pdr Barrel", "L38.0 × φ6.6/4.2 mm"),
        "BOM-S2-CARHW": ("车削炮车轮、黄铜铰链与粗麻制退索", "Turned Truck Wheels, Hinges & Hemp Cord", "φ6.4/4.0 mm + φ1.0 mm 索"),
        "BOM-S2-BRASSFIT": ("做旧古铜舾装五金件", "Burnished Antique-Brass Ship Fittings", "1:50 精铸古铜"),
        "BOM-S2-CRADLE": ("缎面深胡桃木博物馆展架与铜铭牌", "Satin Dark Walnut Display Plinth & Plate", "540 × 175 × 64 mm"),
        "BOM-S3-SHEET-RIG": ("3.0mm 桦木/椴木索具激光板", "3.0mm Birch/Basswood Rigging Sheet", "3.0 mm 板厚"),
        "BOM-S3-DOWELS-LOWER": ("烘干榉木主桅圆棒料", "Kiln-Dried Beechwood Heavy Mast Dowel", "φ14–18 × 500 mm"),
        "BOM-S3-DOWELS-SPARS": ("烘干榉木/桦木帆桁圆棒料", "Kiln-Dried Beech/Birch Spar Dowel", "φ4–12 × 500 mm"),
        "BOM-S3-DEADEYES-5MM": ("5.0mm 胡桃木/黄杨木三眼滑车", "5.0mm Walnut/Boxwood 3-Hole Deadeye", "φ5.0 × 2.2 mm (孔φ0.70)"),
        "BOM-S3-DEADEYES-3.5MM": ("3.5mm 胡桃木/黄杨木三眼滑车", "3.5mm Walnut/Boxwood 3-Hole Deadeye", "φ3.5 × 1.7 mm (孔φ0.45)"),
        "BOM-S3-BLOCKS-5MM": ("5.0mm 实木单/双轮滑车", "5.0mm Boxwood Single/Double Block", "5.0 × 3.6 mm (孔φ1.10)"),
        "BOM-S3-BLOCKS-3.5MM": ("3.5mm 实木单/双轮滑车", "3.5mm Boxwood Single/Double Block", "3.5 × 2.6 mm (孔φ0.75)"),
        "BOM-S3-CHAINPLATES": ("0.5mm 蚀刻黑化黄铜链板与桅箍", "0.5mm Etched Blackened-Brass Chainplate", "0.5 mm 蚀刻铜"),
        "BOM-S3-SAILCLOTH": ("0.18mm 细密风化炭黑亚麻帆布", "0.18mm Fine-Weave Charcoal-Black Linen", "0.18 mm 帆布 (+5mm 卷边)"),
        "BOM-S3-FINISH": ("炭化橡木乌黑木染、哑光桐油与蜂蜡套装", "Charred-Oak Dye, Matte Tung Oil & Wax", "100ml + 100ml + 蜡块"),
        "BOM-S5-RESIN-CAPTAIN": ("12K 光固化高韧灰树脂微雕 (0.03mm 层厚)", "12K MSLA Grey Resin Micro-Sculpt (0.03mm)", "H35.6 mm + H8.5 mm"),
        "BOM-S5-RESIN-FIGUREHEAD": ("12K 光固化高韧灰树脂艏雕 (0.03mm 层厚)", "12K MSLA Resin Baroque Figurehead (0.03mm)", "L56 mm · 5.15mm 艏膝槽"),
        "BOM-S5-RESIN-STERN": ("12K 光固化高韧灰树脂尾楼浮雕七件套", "12K MSLA Resin Stern Relief Suite (7 pcs)", "0.03 mm 层厚精雕"),
        "BOM-S5-RESIN-PROPS": ("12K 光固化树脂甲板生活微雕二十件套", "12K MSLA Resin Deck Life Props (20 pcs)", "酒桶/盘绳/炮弹架"),
        "BOM-S5-RESIN-BOAT": ("12K 光固化树脂 1:50 小艇与船桨艇座套", "12K MSLA Resin 1:50 Jolly Boat + Oars & Chocks", "110 × 36 × 18 mm (壁>=1.4mm)"),
        "BOM-S5-PE-BRASS": ("0.30mm 半硬 C260 黄铜双面蚀刻片 (PE-BRASS-01)", "0.30mm C260 Brass Photo-Etch Fret (PE-BRASS-01)", "120 × 80 × 0.30 mm (83件)"),
        "BOM-S5-PINS-PAINT": ("φ1.0mm 黄铜插销丝与微雕水补土丙烯漆", "dia 1.0mm Brass Pin Wire & Miniature Acrylics", "φ1.0mm 铜丝 + 丙烯涂装"),
        "BOM-S6-WOOD-STAIN": ("木染液、印度墨汁、纯桐油、蜂蜡与消光清漆套装", "Wood Stain, India Ink, Tung Oil & Matte Varnish Kit", "3×100ml + 60ml 消光"),
        "BOM-S6-MINI-PAINTS": ("Vallejo/田宫微雕丙烯漆、水补土与旧化渍洗套装", "Vallejo/Tamiya Miniature Acrylics, Primer & Washes", "12色丙烯 + 60ml 补土"),
        "BOM-S6-BRUSH-TOOLS": ("貂毛微雕细笔 (#000/#0/#2/干扫)、湿盘与打磨海绵", "Sable Detail Brushes (#000-#2), Wet Palette & Sponges", "5支画笔 + 400#-2000#"),
        "BOM-S6-LED-CTRL": ("5V USB-C 供电板、底座隐藏磁控干簧管与烛火 PWM 驱动", "5V USB-C Breakout + Magnetic Reed Switch + Flicker PWM", "5.0V DC / N52 磁控"),
        "BOM-S6-LED-SMDS": ("4 区预焊暖光微贴片 LED (0603/0805/0402 · 2200K–2700K)", "Pre-Wired 4-Zone Warm SMD LEDs (2200K–2700K)", "10灯并联 (含备用14颗)"),
        "BOM-S6-LED-WIRE-RES": ("1/8W 精密限流电阻 (200/220/330Ω)、0.15mm 漆包线与灯具", "1/8W Resistors, 0.15mm Enameled Wire & Micro-Lanterns", "φ0.15mm 漆包线 + 电阻"),
    }
    if bom_id in table:
        m_zh, m_en, size_str = table[bom_id]
    elif bom_id.startswith("BOM-S3-CORD-"):
        dia = bom_id.replace("BOM-S3-CORD-", "")
        m_zh = f"φ{dia}mm 打蜡涤纶/麻质模型缆绳"
        m_en = f"dia {dia}mm Waxed Scale Rigging Rope"
        size_str = f"φ{dia} mm"
    else:
        m_zh, m_en, size_str = ("船模定制材", "Custom Ship Model Stock", "1:50")

    if "sizeSpecMm" in detail:
        size_str = str(detail["sizeSpecMm"])
    elif "dowelStockDiaMm" in detail and "lengthMm" in detail:
        size_str = f"φ{detail['dowelStockDiaMm']} × L{detail['lengthMm']} mm"
    elif "diameterMm" in detail and "lengthMm" in detail:
        size_str = f"φ{detail['diameterMm']} × L{detail['lengthMm']} mm"
    elif "cutAreaMm2" in detail:
        size_str = f"0.18 mm · 裁剪面积 {round(float(detail['cutAreaMm2']) / 100.0, 1)} cm²"
    elif "widthMm" in detail and "heightMm" in detail and "thicknessMm" in detail:
        size_str = f"{round(float(detail['widthMm']), 1)} × {round(float(detail['heightMm']), 1)} × {detail['thicknessMm']} mm"
    return m_zh, m_en, size_str


def _refs_for_part(sprint: int, raw_cat: str, sheet_id: str | None) -> tuple[str, str]:
    if sprint == 1:
        if sheet_id and sheet_id.startswith("SHEET-5MM"):
            return ("blueprints/sprint1/pdf/sprint1_skeleton_5mm_A4_1to1.pdf", f"blueprints/sprint1/laser/{sheet_id}.svg")
        if sheet_id and sheet_id.startswith("SHEET-3MM"):
            return ("blueprints/sprint1/pdf/sprint1_jig_subdecks_3mm_A4_1to1.pdf", f"blueprints/sprint1/laser/{sheet_id}.svg")
        return ("blueprints/sprint1/pdf/sprint1_skeleton_5mm_A4_1to1.pdf", "renders/sprint0/lines_preview.svg")
    if sprint == 2:
        pdf = "blueprints/sprint2/pdf/sprint2_details_1mm_A4_1to1.pdf"
        if sheet_id:
            return (pdf, f"blueprints/sprint2/laser/{sheet_id}.svg")
        if raw_cat in ("first_planking", "second_planking", "rubbing_wales", "hull_carvings", "hull_hardware"):
            return (pdf, "blueprints/sprint2/diagrams/hull_planking_map.svg")
        return (pdf, "blueprints/sprint2/diagrams/deck_planking_and_cutaway.svg")
    if sprint == 5:
        if raw_cat == "photo_etch_brass":
            return ("blueprints/sprint5/photo_etch/PE-BRASS-01.dxf", "blueprints/sprint5/photo_etch/PE-BRASS-01.svg")
        return ("blueprints/sprint5/README.md", "blueprints/sprint5/photo_etch/PE-BRASS-01.svg")
    if sprint == 6:
        if raw_cat == "paint_finish":
            return ("docs/PAINTING_GUIDE.md", "blueprints/sprint6/diagrams/paint_swatch_and_weathering_map.svg")
        return ("docs/PAINTING_GUIDE.md", "blueprints/sprint6/diagrams/led_wiring_schematic.svg")
    pdf3 = "blueprints/sprint3/pdf/sprint3_masts_rigging_A4_1to1.pdf"
    if sheet_id:
        return (pdf3, f"blueprints/sprint3/laser/{sheet_id}.svg")
    if raw_cat in ("sail_square", "sail_jib", "sail_spanker"):
        return (pdf3, "blueprints/sprint3/diagrams/sail_cutting_patterns_1to1.svg")
    if raw_cat == "rigging_running" or raw_cat == "block":
        return (pdf3, "blueprints/sprint3/diagrams/running_rigging_plan.svg")
    if raw_cat in ("rigging_standing", "deadeye", "chainplate", "belaying_pin_fife"):
        return (pdf3, "blueprints/sprint3/diagrams/standing_rigging_plan.svg")
    return (pdf3, "blueprints/sprint3/diagrams/mast_spar_taper_1to1.svg")


def _human_names_and_tips(part_id: str, raw_cat: str, detail: dict[str, Any]) -> tuple[str, str, str, str]:
    side_zh = "左舷" if part_id.endswith(("P", "-PL", "-PR", "-PA", "-PB", "-L")) else ("右舷" if part_id.endswith(("S", "-SL", "-SR", "-SA", "-SB", "-R")) else "")
    side_en = "Port " if side_zh == "左舷" else ("Starboard " if side_zh == "右舷" else "")

    if raw_cat == "jig":
        if "BASE" in part_id:
            return (f"船台定位底板 {part_id}", f"Building Jig Base {part_id}", "保持平整桌面放置，拼装脊轨前先干装测试 0.10mm 卡槽顺滑度。", "Keep flat on workbench; dry-fit spine slots (+0.10mm clearance) before gluing.")
        if "SPINE" in part_id:
            return (f"船台龙骨夹持脊轨 {part_id}", f"Jig Keel Spine Rail {part_id}", "双脊轨夹持 5mm 龙骨中心线，使用直角尺校核垂直度。", "Clamps the 5mm false keel on centerline; verify 90° squareness with a try-square.")
        return (f"船台肋骨校准门框 {part_id}", f"Jig Alignment Gate {part_id}", "门框与船体外壳留有 3.0mm 间隙，用于锁定肋骨垂直与居中。", "3.0mm hull clearance built-in; locks station bulkheads plumb and centered.")
    if raw_cat == "backbone":
        return (f"5mm 互锁主龙骨 {part_id}", f"5mm Interlocking Backbone {part_id}", "先插入 4 枚 φ3.0mm 定位销对准 K-01A/B 与两侧加强颊板 K-01D-L/R，再涂 Titebond 压紧。", "Align K-01A/B + K-01D-L/R with four 3.0mm dowel pins before clamping with PVA glue.")
    if raw_cat == "keel_external":
        return (f"5mm 外龙骨/艏艉柱 {part_id}", f"5mm External Keel/Stem/Sternpost {part_id}", "待初层蒙皮前用槽口定位粘接，保持 2.1mm 蒙皮企口线清晰。", "Bond to backbone centerline keeping the 2.1mm planking rabbet crisp.")
    if raw_cat == "bulkhead":
        x_off = detail.get("assemblyOffsetMm", 0.0)
        return (f"5mm 肋骨隔框 {part_id} (X={x_off:+.0f}mm)", f"5mm Bulkhead Frame {part_id} (X={x_off:+.0f}mm)", "卡槽已预留 +0.10mm 配合间隙（含 0.12mm 激光切缝补偿）；蒙皮前按流线削磨外缘倒角。", "Slot pre-compensated (+0.10mm fit / 0.12mm kerf); fair outer bevels smoothly before planking.")
    if raw_cat == "stringer":
        return (f"5mm 纵向加强桁材 {part_id}", f"5mm Longitudinal Stringer {part_id}", "与全部肋骨槽口同步咬合，彻底锁死纵向扭曲变形。", "Interlocks across station notches to eliminate longitudinal hull twist.")
    if raw_cat == "subdeck":
        return (f"3mm 梁拱副甲板 {part_id}", f"3mm Cambered Sub-Deck {part_id}", "按肋骨顶拱弧线加夹具贴合粘接，为上层 0.5mm 柚木条预留准确标高。", "Clamp firmly over cambered bulkhead crowns to establish true sheer & deck camber.")
    if raw_cat in ("first_planking", "second_planking"):
        layer_zh = "初层 1.5mm 椴木蒙皮" if raw_cat == "first_planking" else "复层 0.6mm 炭化橡木蒙皮"
        layer_en = "1st Layer 1.5mm Limewood Planking" if raw_cat == "first_planking" else "2nd Layer 0.6mm Charred-Oak Planking"
        tip_zh = "严格按 4-Butt 错缝规则将板端对接落在 BH-01..17 肋骨中心，左右舷交替铺设防船体弯扭；条宽不小于 2.2mm。"
        tip_en = "Land every plank butt squarely on BH-01..17 frames using the 4-butt shift rule; alternate port/stbd strakes."
        return (f"{layer_zh} · {part_id}", f"{layer_en} · {part_id}", tip_zh, tip_en)
    if raw_cat == "rubbing_wales":
        return (f"凸出护舷厚板 {part_id}", f"Chamfered Rubbing Wale {part_id}", "紧贴二层蒙皮外侧按舷弧安装，与所有下层炮窗槛保持 >= 4.0mm 安全净空。", "Mount proud on 2nd planking along sheer curve; maintains >= 4.0mm clearance below gunport sills.")
    if raw_cat == "deck_planking":
        return (f"错缝柚木甲板铺板 {part_id}", f"Cambered Teak Deck Planking {part_id}", "沿船首尾方向铺设 3.5mm 柚木条，板侧涂黑或夹 0.25mm 黑捻缝线，4-Butt 错缝收口。", "Lay 3.5mm teak strips fore-and-aft with 0.25mm black caulking and 4-butt staggered joints.")
    if raw_cat == "deck_cutaway":
        return (f"可掀中段底舱剖面 {part_id}", f"Removable Midships Cutaway {part_id}", "覆盖 BH-07 至 BH-10 的 L 型舱口（+0.45mm 间隙），内置 2mm 止口企口与黄铜提环，可随时揭开赏析底舱炮位。", "Removable L-shaped BH-07..10 deck panel (+0.45mm fit) resting on a 2mm rabbet ledge to reveal lower gun deck.")
    if raw_cat == "deck_beams":
        return (f"底舱梁拱橡木甲板梁 {part_id}", f"Cambered Oak Deck Beam {part_id}", "安装于可掀剖面舱口下方，与两侧挂肘齐平对齐，避开主桅套筒与炮车行程。", "Seat beneath the cutaway bay with hanging knees flush to birch frames, clear of gun carriages.")
    if raw_cat == "stern_lanterns":
        return (f"尾楼古铜灯笼/LED线道 {part_id}", f"Stern Brass Lantern / LED Conduit {part_id}", "沿艉柱内置 φ3.0mm 隐蔽穿线管将暖白微 LED 引至底舱电源仓，三盏六角灯笼与艉栏保持净空。", "Route 3.0mm micro-LED leads down the internal sternpost conduit; clear taffrail crown cleanly.")
    if raw_cat in ("stern_castle", "stern_windows"):
        return (f"尾楼建筑与双层花窗 {part_id}", f"Stern Transom & Gallery Window {part_id}", "后倾 14° 贴合艉封板，1.0mm 梨木窗格衬以暖黄磨砂片，外饰古铜窗棂。", "Set at 14° aft transom rake; glaze 1.0mm pearwood window frames with warm frosted backing.")
    if raw_cat == "ordnance_barrel":
        cal = "下层 24 磅重炮" if "-L" in part_id else "上层 12 磅舰炮"
        cal_en = "Lower 24-pdr" if "-L" in part_id else "Upper 12-pdr"
        return (f"{cal}黑铜炮管 {part_id}", f"{cal_en} Blackened Brass Barrel {part_id}", "耳轴落入阶梯炮车开口凹槽，注意 GUN-U3 已精调至 X=+24.5mm 以避开主桅第 7/8 链板。", "Seat trunnions in open cheek cradles; GUN-U3 sits at X=+24.5mm clear of mainmast 7th/8th chainplates.")
    if raw_cat in ("ordnance_carriage", "ordnance_gunport", "ordnance_hardware"):
        return (f"双层舰炮炮车/炮窗组件 {part_id}", f"Naval Gun Carriage / Port {part_id}", "1.0mm 梨木炮车颊板先干装校核轮轴水平，φ1.0mm 粗麻制退索绕过炮尾钮系于舷墙眼环。", "Dry-fit 1.0mm pearwood cheeks so all 4 trucks sit level on cambered deck; route hemp breeching rope behind cascabel.")
    if raw_cat in ("deck_hatches", "deck_ladders", "deck_furniture", "deck_fittings_brass", "hull_carvings", "hull_hardware", "display_cradle"):
        zh_map = {
            "FIT-CRADLE": ("缎面深胡桃木博物馆展架", "Satin Walnut Museum Display Cradle"),
            "FIT-FIGUREHEAD": ("展翼仕女船首雕像与鎏金纹饰", "Sculpted Winged-Maiden Figurehead"),
            "FIT-HEADRAILS": ("船首镂空栅格与舷弧艏饰栏", "Beakhead Grating & Headrails"),
            "FIT-RUDDER-PINTLES": ("舵叶古铜铰链带 (4组)", "Antique-Brass Rudder Pintles (4x)"),
            "FIT-CAPSTAN": ("后甲板八角齿轮绞盘", "Quarterdeck Octagonal Capstan"),
            "FIT-HELM": ("八辐实木舵轮与支架", "8-Spoke Ship's Helm Wheel"),
            "FIT-BINNACLE": ("罗经仪木柜与暖光罗盘灯", "Compass Binnacle & Warm Lamp"),
            "FIT-BELFRY": ("艏楼舰钟亭与古铜舰钟", "Forecastle Belfry & Brass Bell"),
            "FIT-BULWARK-INNER": ("内舷红木护板与阶梯隔舱栏杆", "Inner Bulwark Paneling & Balustrades"),
            "FIT-PINRAIL-MAIN": ("舷墙拴绳架与 46 枚古铜拴绳钉", "Bulwark Pinrails & 46 Brass Belaying Pins"),
        }
        if part_id in zh_map:
            n_zh, n_en = zh_map[part_id]
        elif part_id.startswith("FIT-HATCH"):
            n_zh, n_en = (f"甲板格栅货舱口 {part_id}", f"Deck Grating Hatch {part_id}")
        elif part_id.startswith("FIT-LADDER"):
            n_zh, n_en = (f"甲板阶梯扶手 {part_id}", f"Companionway Ladder {part_id}")
        elif part_id.startswith("FIT-PUMP"):
            n_zh, n_en = (f"{side_zh}榆木舱底抽水泵 {part_id}", f"{side_en}Elm-Tree Bilge Pump {part_id}")
        elif part_id.startswith("FIT-PARTNER"):
            n_zh, n_en = (f"八角桅孔护圈 {part_id}", f"Octagonal Mast Partner Collar {part_id}")
        elif part_id.startswith("FIT-CATHEAD"):
            n_zh, n_en = (f"{side_zh}吊锚架 {part_id}", f"{side_en}Bow Cathead {part_id}")
        elif part_id.startswith("FIT-ANCHOR"):
            n_zh, n_en = (f"{side_zh}大铁锚与吊锚滑车 {part_id}", f"{side_en}Bower Anchor & Tackle {part_id}")
        else:
            n_zh, n_en = (f"甲板舾装件 {part_id}", f"Deck Fitting {part_id}")
        return (n_zh, n_en, "贴合甲板梁拱弧度修磨底缘后用微量中稠度快干胶定位，黄铜件先做哑光保护。", "Sand base to match local deck camber before bonding; seal antique brass fittings with matte coat.")
    if raw_cat in ("mast_lower", "mast_upper", "bowsprit", "bowsprit_upper", "square_yard", "spritsail_yard", "spanker_spar"):
        return (f"锥度实木桅杆/帆桁 {part_id}", f"Tapered Beechwood Spar {part_id}", "对照 1:1 锥度图用台钻夹持圆棒逐段砂纸打磨，保持同轴度误差 < 0.05mm 后薄涂哑光桐油。", "Chuck dowel in drill and sand to 1:1 taper profile (<0.05mm concentricity), then rub with matte tung oil.")
    if raw_cat == "finish":
        return (f"博物馆涂装做旧套装 {part_id}", f"Museum Patina Finishing Kit {part_id}", "先涂乌黑炭化橡木染液凸显木纹层次，再薄擦哑光桐油定色，最后用蜂蜡捋顺全部索具防起毛。", "Apply charred-oak stain to accent wood grain, seal with matte tung oil, and wax rigging cordage with beeswax.")
    if raw_cat in ("fighting_top", "mast_cap", "crosstree", "trestletree", "shroud_channel", "fife_rail", "rigging_jig"):
        return (f"3mm 激光桅楼/索具木件 {part_id}", f"3mm Laser-Cut Rigging Assembly {part_id}", "取自 SHEET-RIG-01，D 形桅楼与桅帽需先干装校核后倾角与同心度；拴绳架预留 φ0.9mm 铜钉孔。", "Cut from SHEET-RIG-01; dry-fit mast rake & alignment before gluing; pre-drill 0.9mm belaying pin holes.")
    if raw_cat in ("deadeye", "block", "chainplate", "belaying_pin_fife"):
        return (f"索具滑车/链板/拴绳钉 {part_id}", f"Rigging Hardware {part_id}", "滑车孔径均满足 >= 1.15× 穿绳直径，所有铁链板避让炮窗 >= 1.8mm；绑扎前用蜂蜡捋顺线毛。", "Block/deadeye bore >= 1.15x rope dia; chainplates clear gunports >= 1.8mm; beeswax lines before reeving.")
    if raw_cat in ("rigging_standing", "rigging_running"):
        r_zh = "焦油黑色静索" if raw_cat == "rigging_standing" else "本色粗麻动索"
        r_en = "Tarred Standing Rigging Line" if raw_cat == "rigging_standing" else "Tan Hemp Running Rigging Line"
        return (f"{r_zh} {part_id}", f"{r_en} {part_id}", "先装黑色静索校直三桅受力平衡，再穿本色动索归位拴绳钉；保持与满/半收帆 >= 1.5mm 净空。", "Rig black standing lines first to equalize mast tension, then reeve tan running lines to belaying pins.")
    if raw_cat in ("figure_captain", "figure_companion", "sculpt_figurehead", "sculpt_stern_relief", "prop_deck_life", "boat_jolly", "photo_etch_brass"):
        return _sprint5_names_and_tips(part_id, raw_cat, side_zh, side_en)
    if raw_cat in ("led_control", "led_zone", "led_hardware", "paint_finish"):
        return _sprint6_names_and_tips(part_id, raw_cat)
    return (f"风化炭黑亚麻帆 {part_id}", f"Weathered Charcoal-Black Sail {part_id}", "按 1:1 纸样裁剪含 +5.0mm 卷边，沿帆缘缝制 0.5mm 帆边索；支持满帆鼓风或绳带捆扎半收帆展示。", "Cut to 1:1 pattern (+5.0mm hem), stitch 0.5mm bolt-rope; display either billowed full or lashed furled.")


def _sprint5_names_and_tips(part_id: str, raw_cat: str, side_zh: str, side_en: str) -> tuple[str, str, str, str]:
    if raw_cat == "figure_captain":
        return (
            "1:50 黑曜船长微雕 (35.6mm · 舵轮/船首/桅楼三站位)",
            "1:50 Captain Jackdaw Sculpture (35.6mm · 3 Stations)",
            "12K 树脂 0.03mm 层厚后仰 45° 打印；右靴底预留 φ1.0×2.5mm 黄铜插孔，可无损插装于舵轮/艏楼/主桅楼三站位。",
            "Print in 12K resin (0.03mm layer, 45° tilt); right boot has a 1.0x2.5mm brass pin socket for helm/bowsprit/maintop stations.",
        )
    if raw_cat == "figure_companion":
        return (
            "1:50 船长随行小猴微雕 (8.5mm)",
            "1:50 Ship's Capuchin Monkey (8.5mm)",
            "与船长同版 12K 光固化打印，底面轻修后落座于后甲板 PROP-BARREL-01 朗姆酒桶顶面。",
            "Print alongside Captain in 12K resin (0.03mm); seats flush atop quarterdeck rum barrel PROP-BARREL-01.",
        )
    if raw_cat == "sculpt_figurehead":
        return (
            "巴洛克展翼仕女艏雕 (12K 树脂升级件 · 5.15mm 艏膝槽)",
            "Baroque Winged-Maiden Figurehead (12K Resin · 5.15mm Slot)",
            "内置精确 5.15mm 艏膝卡槽（适配 5.0mm K-02C + 0.15mm 滑配合），45° 仰角打印，正面羽翼与面庞免支撑。",
            "Features exact 5.15mm stem slot (5.0mm K-02C + 0.15mm clearance); print at 45° keeping wings & face support-free.",
        )
    if raw_cat == "sculpt_stern_relief":
        m_map = {
            "SCULPT-STERN-CREST": ("巴洛克尾楼海怪卷草额枋", "Baroque Stern Kraken-Crest Frieze"),
            "SCULPT-STERN-PILASTER-P": ("左舷尾楼巴洛克女像柱", "Port Stern Caryatid Pilaster"),
            "SCULPT-STERN-PILASTER-S": ("右舷尾楼巴洛克女像柱", "Starboard Stern Caryatid Pilaster"),
            "SCULPT-QGAL-CUPOLA-P": ("左舷侧廊瓜棱巴洛克穹顶", "Port Quarter-Gallery Fluted Cupola"),
            "SCULPT-QGAL-CUPOLA-S": ("右舷侧廊瓜棱巴洛克穹顶", "Starboard Quarter-Gallery Fluted Cupola"),
            "SCULPT-QGAL-FINIAL-P": ("左舷侧廊莲瓣垂饰", "Port Quarter-Gallery Lotus Finial"),
            "SCULPT-QGAL-FINIAL-S": ("右舷侧廊莲瓣垂饰", "Starboard Quarter-Gallery Lotus Finial"),
        }
        nz, ne = m_map.get(part_id, (f"尾楼巴洛克浮雕 {part_id}", f"Baroque Stern Relief {part_id}"))
        return (nz, ne, "12K 树脂背面斜置 40° 打印；干装校核尾楼 3 盏古铜灯笼与后桅帆桁零碰撞后用慢干胶贴合。", "Print back-down at 40° in 12K resin; dry-fit clear of all 3 brass stern lanterns & spanker boom before bonding.")
    if raw_cat == "prop_deck_life":
        if part_id.startswith("PROP-BARREL"):
            return (f"1:50 橡木铁箍朗姆酒桶 {part_id}", f"1:50 Coopered Oak Rum Barrel {part_id}", "12K 树脂 0.03mm 打印，橡木棕底色配黑色铁箍干扫，平贴甲板铺板。", "Print in 12K resin; paint weathered oak staves & blackened iron hoops, seat flush on deck planks.")
        if part_id.startswith("PROP-ROPECOIL"):
            return (f"1:50 佛兰德盘绳 {part_id}", f"1:50 Flemish Deck Rope Coil {part_id}", "平贴于舷墙拴绳架正下方甲板，麻绳本色干扫浅棕阴影。", "Seat flush on deck directly beneath bulwark belaying pinrails; dry-brush tan hemp highlights.")
        return (f"1:50 三角炮弹架 (6枚3mm铁弹) {part_id}", f"1:50 Triangular Shot Garland (6x 3mm Shot) {part_id}", "平贴货舱围板与甲板边缘，木框涂旧橡木色、铁弹涂枪铁金属黑。", "Seat flush beside hatch coamings; paint oak frame & blackened gunmetal iron shot.")
    if raw_cat == "boat_jolly":
        if part_id == "BOAT-JOLLY-01":
            return ("1:50 舰载小艇 (110×36×18mm · 7肋4坐板)", "1:50 Ship's Jolly Boat (110x36x18mm · 7 Ribs)", "壳壁 >= 1.4mm 防变形，船底朝下 45° 仰角打印（内部零支撑），横向坐落于主货舱双木艇座，完全避让可掀底舱。", "Wall >= 1.4mm for SLA durability; print keel-down at 45° (support-free interior), seats atop chocks clear of cutaway.")
        if part_id.startswith("BOAT-OAR"):
            return (f"1:50 舰载小艇木桨 {part_id}", f"1:50 Jolly Boat Miniature Oar {part_id}", "与小艇同版 12K 树脂打印，平置收拢于小艇内部坐板上。", "Printed on Jolly Boat resin plate; stows neatly lengthwise atop the interior thwarts.")
        return (f"1:50 小艇弧形甲板艇座 {part_id}", f"1:50 Contoured Jolly Boat Chock {part_id}", "紧贴主货舱两侧甲板梁拱粘接，上方凹弧承托小艇船底并避让货舱格栅。", "Bond flush to weather deck flanking FIT-HATCH-MAIN; concave saddle cradles Jolly Boat clear of hatch.")
    pe_map = {
        "PE-BRASS-01": ("0.3mm 黄铜蚀刻片整版 (120×80mm · 83件)", "0.3mm Brass Photo-Etch Fret (120x80mm · 83 pcs)"),
        "PE-NAMEPLATE": ("0.3mm 阳文蚀刻黄铜底座铭牌", "0.3mm Photo-Etch Brass Plinth Nameplate"),
        "PE-LANTERN-GRILLES": ("0.3mm 蚀刻六角灯笼花窗格栅 (18片+3冠)", "0.3mm Etched Lantern Window Grilles (18+3 Crowns)"),
        "PE-GUNPORT-HINGES": ("0.3mm 蚀刻百合花炮窗铰链 (56枚/28对)", "0.3mm Etched Gunport Strap Hinges (56 pcs / 28 pairs)"),
        "PE-RUDDER-PINTLES": ("0.3mm 蚀刻舵叶黄铜铰链带 (4组)", "0.3mm Etched Rudder Pintle Straps (4 sets)"),
        "PE-HELM-MEDALLION": ("0.3mm 蚀刻罗盘星舵轮中心徽章", "0.3mm Etched Helm Hub Medallion"),
    }
    nz, ne = pe_map.get(part_id, (f"0.3mm 黄铜蚀刻饰件 {part_id}", f"0.3mm Photo-Etch Brass {part_id}"))
    return (nz, ne, "采用 0.30mm 半硬 C260 黄铜双面蚀刻（红=全蚀穿、蓝=0.15mm半蚀刻），用蚀刻剪剪断 0.45mm 微连接桥后用微量快干胶贴装。", "0.30mm half-hard C260 brass (RED=full etch, BLUE=0.15mm half-etch); snip 0.45mm micro-tabs flush and bond with CA.")


def _sprint6_names_and_tips(part_id: str, raw_cat: str) -> tuple[str, str, str, str]:
    s6_map = {
        "LED-SW-MAG": ("底座隐藏磁控干簧管开关 (PLINTH-BASE-01)", "Concealed Magnetic Reed Switch (PLINTH-BASE-01)", "藏于胡桃木底座铭牌后方暗腔内，轻挥 N52 磁铁即可无接触切换 烛火/常亮/关闭。", "Mounts inside PLINTH-BASE-01 cavity behind PE-NAMEPLATE; wave magnet to cycle Flicker/Steady/Off."),
        "LED-DRV-PWM": ("5V USB-C 烛火 PWM 驱动模块", "5V USB-C Candle-Flicker PWM Driver", "5.0V USB-C 供电含反接保护与 500mA 自恢复保险，4 区并联总电流 135.45mA，封船壳前务必通电连测 15 分钟。", "5.0V USB-C with polarity diode & 500mA PTC; total 4-zone draw 135.45 mA. Bench-test 15 min before closing hull."),
        "LED-ZONE-01": ("LED 一区：尾楼三盏古铜灯笼 (3×0603 2200K)", "LED Zone 1: 3 Stern Brass Lanterns (3x 0603 2200K)", "每灯独立串联 200Ω 1/8W 电阻（If=15.0mA，PR=0.045W），经 3.0mm 艉柱暗管下穿至底座电源腔。", "3x 0603 2200K LEDs with individual 200 Ohm 1/8W resistors (15.0 mA, 0.045 W) routed via 3.0mm sternpost chase."),
        "LED-ZONE-02": ("LED 二区：尾楼双层与侧廊花窗 (4×0805 2700K)", "LED Zone 2: Stern & Quarter Galleries (4x 0805 2700K)", "每灯独立串联 220Ω 1/8W 电阻（If=10.0mA，PR=0.022W），后方加贴半透明描图纸柔和漫射。", "4x 0805 2700K LEDs with individual 220 Ohm 1/8W resistors (10.0 mA, 0.022 W) diffused behind frosted tracing paper."),
        "LED-ZONE-03": ("LED 三区：后甲板罗经箱暖光灯 (1×0402 2200K)", "LED Zone 3: Compass Binnacle Lamp (1x 0402 2200K)", "独立 330Ω 1/8W 电阻（If=9.09mA，PR=0.027W），0.15mm 漆包线沿罗经柜底部微孔垂直引下。", "1x 0402 2200K pre-wired LED with 330 Ohm 1/8W resistor (9.09 mA, 0.027 W); drop 0.15mm wire straight through deck."),
        "LED-ZONE-04": ("LED 四区：可掀底舱炮甲板吊灯 (2×0805 2400K)", "LED Zone 4: Cutaway Lower Gun-Deck Lanterns (2x 0805)", "每灯独立 220Ω 1/8W 电阻（If=13.18mA，PR=0.038W），走线紧贴固定甲板梁 BEAM-02/06，完全避开可掀舱盖。", "2x 0805 2400K LEDs with individual 220 Ohm 1/8W resistors (13.18 mA, 0.038 W) routed under BEAM-02/06 clear of cutaway."),
        "LED-BINNACLE-GLOW": ("罗经箱黄铜罩微灯具 (LED-ZONE-03)", "Brass-Hooded Binnacle Lamp (LED-ZONE-03)", "坐落于 FIT-BINNACLE 顶部，开口朝向舵轮，内置 0402 2200K 暖琥珀微灯珠。", "Seats atop FIT-BINNACLE facing the helm wheel, housing the 0402 2200K warm-amber LED emitter."),
        "LED-CUTAWAY-LANTERN-01": ("底舱前部甲板梁吊灯 (BEAM-02 下方)", "Fore Gun-Deck Beam Lantern (Under BEAM-02)", "悬吊于固定橡木甲板梁 BEAM-02 正下方，掀开 DK-CUTAWAY-MAIN 时从顶部暖光照亮下层 24 磅火炮。", "Hangs beneath fixed oak beam BEAM-02 clear of DK-CUTAWAY-MAIN travel to illuminate lower 24-pdr cannons."),
        "LED-CUTAWAY-LANTERN-02": ("底舱后部甲板梁吊灯 (BEAM-06 下方)", "Aft Gun-Deck Beam Lantern (Under BEAM-06)", "悬吊于固定橡木甲板梁 BEAM-06 下方，与前吊灯配合照亮整个 L 型底舱剖面。", "Hangs beneath fixed oak beam BEAM-06 to illuminate the aft wing of the L-shaped lower gun-deck cutaway."),
        "FINISH-WOOD-SCHEME": ("三套博物馆木作涂装与做旧系统", "3-Scheme Museum Wood Stain & Weathering System", "炭黑做旧用稀释印度墨汁保留实木纹路（忌死黑 #000000），原木本色用纯桐油+蜂蜡，风暴战损叠加湿润光泽与盐霜。", "Charred-oak India ink keeps grain alive (never flat #000000); Admiralty uses tung oil + wax; Storm adds wet sheen & salt spray."),
        "FINISH-MINI-ACRYLIC": ("1:50 黑曜船长与巴洛克浮雕手涂丙烯套装", "1:50 Captain Jackdaw & Relief Acrylic Paint Set", "12K 树脂件经 IPA 清洗后喷灰补土与顶光白底，湿盘薄涂肤色、红头巾与风化大衣，最后喷超消光清漆。", "Wash 12K resin in IPA, zenithal-prime, glaze thin acrylic layers on wet palette, seal ultra-matte with gloss eyes/brass."),
    }
    if part_id in s6_map:
        return s6_map[part_id]
    return (f"Extension Pack B 涂装/灯光件 {part_id}", f"Extension Pack B Paint/LED {part_id}", "参见 docs/PAINTING_GUIDE.md。", "See docs/PAINTING_GUIDE.md.")


def _explode_vector_for_part(part_id: str, stage: int, raw_cat: str, detail: dict[str, Any]) -> list[float]:
    """Compute Three.js Y-up explode displacement [dx, dy, dz] in meters."""
    if raw_cat == "jig":
        return [0.0, -0.13, 0.0]
    if raw_cat == "display_cradle":
        return [0.0, -0.10, 0.0]
    if raw_cat == "keel_external":
        return [0.0, -0.07, 0.0]
    if raw_cat == "backbone":
        if part_id == "K-01D-L":
            return [0.0, -0.04, -0.05]
        if part_id == "K-01D-R":
            return [0.0, -0.04, 0.05]
        return [0.0, -0.04, 0.0]
    if raw_cat == "bulkhead":
        x_mm = float(detail.get("assemblyOffsetMm", 0.0))
        return [round((x_mm / 380.0) * 0.06, 4), 0.015, 0.0]
    if raw_cat == "stringer":
        sgn = -1.0 if "-P" in part_id else 1.0
        dy = 0.055 if "STR-UP" in part_id else 0.03
        return [0.0, dy, round(sgn * 0.055, 4)]
    if raw_cat == "subdeck":
        return [0.0, 0.075, 0.0]
    if raw_cat in ("first_planking", "second_planking"):
        return [0.0, -0.015, 0.0]
    if raw_cat == "rubbing_wales":
        return [0.0, 0.0, 0.0]
    if raw_cat == "hull_carvings" or raw_cat == "sculpt_figurehead":
        return [0.11, 0.02, 0.0]
    if raw_cat == "sculpt_stern_relief":
        return [-0.12, 0.075, 0.0]
    if raw_cat in ("figure_captain", "figure_companion", "prop_deck_life", "boat_jolly"):
        return [0.0, 0.145, 0.0]
    if raw_cat == "photo_etch_brass":
        return [0.0, -0.10, 0.02] if part_id == "PE-NAMEPLATE" else [0.0, 0.12, 0.0]
    if raw_cat in ("led_control", "led_zone", "led_hardware", "paint_finish"):
        return [0.0, 0.08, 0.0] if part_id.startswith("LED-CUTAWAY") else [0.0, 0.12, 0.0]
    if raw_cat == "hull_hardware":
        return [-0.09, 0.0, 0.0]
    if raw_cat == "deck_beams":
        return [0.0, 0.065, 0.0]
    if raw_cat == "deck_cutaway":
        return [0.0, 0.165, -0.035]
    if raw_cat == "deck_planking":
        if "LOWER" in part_id:
            return [0.0, 0.04, 0.0]
        if "FC" in part_id:
            return [0.06, 0.12, 0.0]
        if "QD" in part_id:
            return [-0.05, 0.12, 0.0]
        if "POOP" in part_id:
            return [-0.09, 0.155, 0.0]
        return [0.0, 0.095, 0.0]
    if raw_cat in ("stern_castle", "stern_windows", "stern_lanterns"):
        if "QGAL-P" in part_id or "QGP" in part_id:
            return [-0.09, 0.06, -0.055]
        if "QGAL-S" in part_id or "QGS" in part_id:
            return [-0.09, 0.06, 0.055]
        if raw_cat == "stern_lanterns":
            return [-0.14, 0.115, 0.0]
        return [-0.11, 0.07, 0.0]
    if stage == 4:
        if raw_cat in ("ordnance_barrel", "ordnance_carriage"):
            is_port = "P" in part_id.split("-")[2] if len(part_id.split("-")) >= 3 else False
            sgn = -1.0 if is_port else 1.0
            dy = 0.065 if "-L" in part_id else 0.125
            return [0.0, dy, round(sgn * 0.075, 4)]
        if part_id.startswith("FIT-ANCHOR") or part_id.startswith("FIT-CATHEAD"):
            sgn = -1.0 if part_id.endswith("P") else 1.0
            return [0.08, 0.05, round(sgn * 0.07, 4)]
        return [0.0, 0.135, 0.0]
    if stage == 5:
        if "BOWSPRIT" in part_id or "JIBBOOM" in part_id or "DOLPHIN" in part_id or "SPRITSAIL" in part_id:
            return [0.14, 0.11, 0.0]
        return [0.0, 0.185, 0.0]
    if stage == 6:
        return [0.0, 0.215, 0.0]
    return [0.04, 0.245, 0.0]


def build_web_catalog() -> dict[str, Any]:
    """Assemble the complete deterministic Sprint 4 web catalog dictionary."""
    spec = load_ship_spec()
    master_path = os.path.join(PROJECT_DIR, "blueprints", "master", "master_manifest.json")
    with open(master_path, "r", encoding="utf-8") as fh:
        master = json.load(fh)

    bom_rows, bom_by_id = _load_bom_rows()
    sprint_details = _load_sprint_manifests()

    stage_counts: dict[int, int] = {i: 0 for i in range(8)}
    parts_out: list[dict[str, Any]] = []

    for mp in sorted(master["parts"], key=lambda item: item["partId"]):
        pid = mp["partId"]
        sprint = int(mp["sprint"])
        raw_cat = str(mp["category"])
        bom_id = str(mp["bomItemId"])
        if bom_id not in bom_by_id:
            raise ValueError(f"Part {pid} references unknown BOM ID {bom_id}")
        detail = sprint_details.get(pid, {})
        stage, category = _classify_stage_and_category(pid, raw_cat)
        stage_counts[stage] += 1

        sheet_id = detail.get("sheetId") or None
        mat_zh, mat_en, size_str = _material_bilingual(bom_id, detail)
        pdf_ref, diag_ref = _refs_for_part(sprint, raw_cat, sheet_id)
        name_zh, name_en, tip_zh, tip_en = _human_names_and_tips(pid, raw_cat, detail)
        bom_entry = bom_by_id[bom_id]

        parts_out.append({
            "partId": pid,
            "nameZh": name_zh,
            "nameEn": name_en,
            "sprint": sprint,
            "stage": stage,
            "category": category,
            "rawCategory": raw_cat,
            "isUpgradePackA": sprint == 5,
            "isUpgradePackB": sprint == 6,
            "isUpgradePackC": False,
            "packageTier": "upgrade_pack_b" if sprint == 6 else ("upgrade_pack_a" if sprint == 5 else "base"),
            "materialZh": mat_zh,
            "materialEn": mat_en,
            "thicknessOrSize": size_str,
            "laserSheet": sheet_id,
            "stlRef": detail.get("stlRef"),
            "peRef": detail.get("peRef"),
            "peDxfRef": detail.get("peDxfRef"),
            "pdfRef": pdf_ref,
            "diagramRef": diag_ref,
            "bomId": bom_id,
            "bomRow": {
                "netQty": bom_entry["netQty"],
                "recommendedQtyWithSpare": bom_entry["recommendedQtyWithSpare"],
                "unit": bom_entry["unit"],
                "estUnitCny": bom_entry["estUnitCny"],
                "estSubtotalCny": bom_entry["estSubtotalCny"],
            },
            "explodeVector": _explode_vector_for_part(pid, stage, raw_cat, detail),
            "craftTipZh": tip_zh,
            "craftTipEn": tip_en,
        })

    # Sprint 7 Extension Pack C: Original Black Pirate Ensign cut from existing BOM-S3-SAILCLOTH offcuts (¥0 extra)
    if "sprint7LivingAnimations" in spec and "BOM-S3-SAILCLOTH" in bom_by_id:
        ens_bom = bom_by_id["BOM-S3-SAILCLOTH"]
        stage_counts[7] += 1
        parts_out.append({
            "partId": "FLAG-BLACK-ENSIGN",
            "nameZh": "原创黑曜海盗战旗 (主桅顶+后桅斜桁 · 0.18mm 炭黑亚麻)",
            "nameEn": "Original Obsidian Pearl Black Ensign (Main Truck & Gaff Peak)",
            "sprint": 7,
            "stage": 7,
            "category": "sails_full",
            "rawCategory": "flag_ensign",
            "isUpgradePackA": False,
            "isUpgradePackB": False,
            "isUpgradePackC": True,
            "packageTier": "upgrade_pack_c",
            "materialZh": "0.18mm 细密风化炭黑亚麻帆布余料 (BOM-S3-SAILCLOTH · ¥0 额外耗材)",
            "materialEn": "0.18mm Charcoal-Black Linen Offcut (BOM-S3-SAILCLOTH · ¥0 Extra)",
            "thicknessOrSize": "96×36mm 主桅战旗 + 54×28mm 尾桁战旗",
            "laserSheet": None,
            "stlRef": None,
            "peRef": None,
            "peDxfRef": None,
            "pdfRef": "blueprints/sprint3/pdf/sprint3_masts_rigging_A4_1to1.pdf",
            "diagramRef": "blueprints/sprint3/diagrams/sail_cutting_patterns_1to1.svg",
            "bomId": "BOM-S3-SAILCLOTH",
            "bomRow": {
                "netQty": ens_bom["netQty"],
                "recommendedQtyWithSpare": ens_bom["recommendedQtyWithSpare"],
                "unit": ens_bom["unit"],
                "estUnitCny": ens_bom["estUnitCny"],
                "estSubtotalCny": ens_bom["estSubtotalCny"],
            },
            "explodeVector": [0.0, 0.275, 0.0],
            "craftTipZh": "利用炭黑亚麻帆布裁剪余料制作，双面手绘原创交叉弯刀与罗盘渡鸦纹章，以 1:4 稀释白乳胶定型微风波浪轮廓。",
            "craftTipEn": "Cut from existing charcoal-linen sailcloth offcuts (zero extra BOM cost); paint the original crossed-cutlass compass crest and shape waves with 1:4 PVA.",
        })
        parts_out.sort(key=lambda item: item["partId"])

    stages_out = []
    for st in STAGES_DEF:
        entry = dict(st)
        entry["partCount"] = stage_counts[st["stage"]]
        stages_out.append(entry)

    # Compute exact Three.js Y-up Captain Jackdaw station transforms directly from SSOT!
    hull = HullLines(spec)
    decks_by_id = {d["id"]: d for d in spec["decksAndOrdnance"]["decks"]}
    captain_stations: dict[str, dict[str, Any]] = {}
    s5_cap = spec.get("sprint5MicroCarvingAndFigures", {}).get("captain", {})
    for st_key, st_cfg in s5_cap.get("stations", {}).items():
        sx, sy = float(st_cfg["xMm"]), float(st_cfg["yMm"])
        if "zMm" in st_cfg:
            sz = float(st_cfg["zMm"])
        else:
            dk = decks_by_id[str(st_cfg["deckId"])]
            sz = deck_z_at_mm(dk, sx, sy, hull.params_at_x(sx).half_beam_mm)
        captain_stations[st_key] = {
            "id": st_key,
            "labelZh": str(st_cfg["labelZh"]),
            "labelEn": str(st_cfg["labelEn"]),
            "posMm": [round(sx, 3), round(sy, 3), round(sz, 3)],
            "posThreeM": [round(sx * 0.001, 6), round(sz * 0.001, 6), round(-sy * 0.001, 6)],
            "yawDeg": float(st_cfg["yawDeg"]),
        }

    s6_spec = spec.get("sprint6PaintingAndLighting", {})
    led_summary, _ = evaluate_led_circuit(spec) if s6_spec else ({}, [])
    s7_payload = build_sprint7_catalog_payload(spec, hull) if "sprint7LivingAnimations" in spec else {}

    pr = spec["principalDimensionsMm"]
    return {
        "schemaVersion": "1.0.0",
        "meta": {
            "project": spec["meta"]["project"],
            "codename": spec["meta"]["codename"],
            "scale": spec["meta"]["scale"],
            "units": "mm",
            "dimensionsMm": {
                "lengthOverall": pr["lengthOverall"],
                "hullLength": pr["hullLength"],
                "beamMax": pr["beamMax"],
                "heightOverall": pr["heightOverall"],
                "draft": pr["draft"],
            },
            "summary": master["summary"],
            "captainStations": captain_stations,
        },
        "paintSchemes": s6_spec.get("paintSchemes", {}),
        "defaultPaintScheme": s6_spec.get("defaultScheme", "obsidian_weathered"),
        "canonicalMaterialSlots": s6_spec.get("canonicalMaterialSlots", []),
        "ledLightingSystem": {
            **s6_spec.get("ledLightingSystem", {}),
            "summary": led_summary,
        },
        "sprint7LivingAnimations": s7_payload,
        "stages": stages_out,
        "cameraPresets": CAMERA_PRESETS,
        "bom": bom_rows,
        "parts": parts_out,
    }


def build_web_bootstrap(catalog: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build compact first-frame bootstrap payload without heavy 1,020-part inspector catalog or fabrication manuals."""
    cat = build_web_catalog() if catalog is None else catalog

    compact_schemes: dict[str, Any] = {}
    for sid, sch in cat.get("paintSchemes", {}).items():
        compact_schemes[sid] = {
            "id": sch.get("id", sid),
            "emissiveScale": sch.get("emissiveScale", 1.0),
            "sceneMood": sch.get("sceneMood", {}),
            "materialSlots": {
                slot_name: {
                    "baseColorHex": m["baseColorHex"],
                    "roughness": m["roughness"],
                    "metalness": m["metalness"],
                    "envMapIntensity": m["envMapIntensity"],
                }
                for slot_name, m in sch.get("materialSlots", {}).items()
            },
        }

    led_src = cat.get("ledLightingSystem", {})
    compact_led = {
        "modes": led_src.get("modes", {}),
        "zones": [
            {
                "zoneId": z["zoneId"],
                "colorHex": z.get("colorHex", "#ffaa44"),
                "lightPosThreeM": z.get("lightPosThreeM"),
                "basePointLightIntensity": z.get("basePointLightIntensity", 0.5),
                "pointLightDistanceM": z.get("pointLightDistanceM", 0.45),
            }
            for z in led_src.get("zones", [])
        ],
    }

    s7_src = cat.get("sprint7LivingAnimations", {})
    compact_s7 = {
        "waterlineYThreeM": s7_src.get("waterlineYThreeM", 0.095),
        "windSimulation": s7_src.get("windSimulation", {}),
        "helmRudderLinkage": s7_src.get("helmRudderLinkage", {}),
        "sailTransition": s7_src.get("sailTransition", {}),
        "broadsideSalute": s7_src.get("broadsideSalute", {}),
        "stageDropAssembly": s7_src.get("stageDropAssembly", {}),
        "captainLivingMotion": s7_src.get("captainLivingMotion", {}),
        "stageEnvironmentModes": s7_src.get("stageEnvironmentModes", {}),
        "starboardGuns": [
            {
                "gunTag": g["gunTag"],
                "muzzlePosThreeM": g["muzzlePosThreeM"],
                "rippleIndex": g["rippleIndex"],
            }
            for g in s7_src.get("starboardGuns", [])
        ],
    }

    compact_stages = [
        {
            "stage": st["stage"],
            "id": st["id"],
            "titleZh": st["titleZh"],
            "titleEn": st["titleEn"],
            "descriptionZh": st["descriptionZh"],
            "descriptionEn": st["descriptionEn"],
            "cameraPreset": st["cameraPreset"],
            "partCount": st["partCount"],
        }
        for st in cat.get("stages", [])
    ]

    meta_src = cat.get("meta", {})
    compact_stations = {
        st_id: {"posThreeM": st_val["posThreeM"], "yawDeg": st_val["yawDeg"]}
        for st_id, st_val in meta_src.get("captainStations", {}).items()
    }

    return {
        "schemaVersion": cat["schemaVersion"],
        "meta": {
            "project": meta_src.get("project"),
            "codename": meta_src.get("codename"),
            "scale": meta_src.get("scale"),
            "units": meta_src.get("units", "mm"),
            "dimensionsMm": meta_src.get("dimensionsMm", {}),
            "captainStations": compact_stations,
            "summary": {
                "estimatedTotalCostCny": meta_src.get("summary", {}).get("estimatedTotalCostCny", 789.8),
            },
        },
        "paintSchemes": compact_schemes,
        "defaultPaintScheme": cat["defaultPaintScheme"],
        "canonicalMaterialSlots": cat["canonicalMaterialSlots"],
        "ledLightingSystem": compact_led,
        "sprint7LivingAnimations": compact_s7,
        "stages": compact_stages,
        "cameraPresets": cat["cameraPresets"],
        "summary": {
            "partsCount": len(cat["parts"]),
            "bomCount": len(cat["bom"]),
            "estimatedTotalCostCny": meta_src.get("summary", {}).get("estimatedTotalCostCny", 789.8),
        },
    }


def render_catalog_json(catalog: dict[str, Any] | None = None) -> str:
    cat = build_web_catalog() if catalog is None else catalog
    return json.dumps(cat, ensure_ascii=False, separators=(",", ":")) + "\n"


def render_bootstrap_json(catalog: dict[str, Any] | None = None) -> str:
    return json.dumps(build_web_bootstrap(catalog), ensure_ascii=False, separators=(",", ":")) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate or verify web/public/data/ship_catalog.json & ship_bootstrap.json.")
    parser.add_argument("--out", default=DEFAULT_CATALOG_PATH, help="Output catalog JSON path")
    parser.add_argument("--bootstrap-out", default=DEFAULT_BOOTSTRAP_PATH, help="Output bootstrap JSON path")
    parser.add_argument("--check", action="store_true", help="Verify existing catalog & bootstrap match deterministic output")
    args = parser.parse_args(argv)

    catalog = build_web_catalog()
    rendered = render_catalog_json(catalog)
    rendered_boot = render_bootstrap_json(catalog)
    if args.check:
        for path, expected, label in (
            (args.out, rendered, "ship_catalog.json"),
            (args.bootstrap_out, rendered_boot, "ship_bootstrap.json"),
        ):
            if not os.path.exists(path):
                print(f"ERROR: Missing {label} file: {path}", file=sys.stderr)
                return 1
            with open(path, "r", encoding="utf-8") as fh:
                existing = fh.read()
            if existing != expected:
                print(f"ERROR: {path} is out of sync with SSOT/Master manifests. Re-run blender/export_web_catalog.py.", file=sys.stderr)
                return 1
        print(
            f"OK: ship_catalog.json ({len(rendered.encode('utf-8')):,} B) & "
            f"ship_bootstrap.json ({len(rendered_boot.encode('utf-8')):,} B) deterministic check passed "
            f"({len(catalog['parts'])} parts, {len(catalog['bom'])} BOM rows, 8 stages)."
        )
        return 0

    for path, content in ((args.out, rendered), (args.bootstrap_out, rendered_boot)):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(content)
    print(
        f"Wrote {args.out} ({len(rendered.encode('utf-8')):,} B) and {args.bootstrap_out} "
        f"({len(rendered_boot.encode('utf-8')):,} B) — {len(catalog['parts'])} parts, "
        f"{len(catalog['bom'])} BOM rows, ¥{catalog['meta']['summary']['estimatedTotalCostCny']:.2f} RMB."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
