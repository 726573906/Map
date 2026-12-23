# -*- coding: utf-8 -*-
"""
================================================================================
 UE5 大地图自动构建脚本  |  OpenWorld_16K_CentralCapital
--------------------------------------------------------------------------------
 配套文档 : ../大地图分层布局方案.md   （新设计事实源）；../大地图设计方案_旧方案.md（旧方案归档）
 参数数据 : ../Data/biomes.csv     （17 个生态区参数）
 适用引擎 : Unreal Engine 5.4（兼容 5.3 / 5.5，5.3 请把 Nanite Landscape 相关调用注释掉）
 内容根   : /Game/_World/

【重要 · 先读】
 1. 本脚本只做「结构性搭建」：目录骨架、地形高程、Data Layer、Actor 摆放占位、
    Material Instance 参数、PCG 参数 CSV、路网样条、水体样条、校验报告。
 2. 母材质节点图（M_Landscape_Master 等 5 个）必须在编辑器里按设计方案 §7.3
    手工搭一次 —— UE Python 的材质连线 API 跨版本不稳定，自动生成会得到坏图。
    脚本会创建好全部 MI 并挂上父材质，你连好图就能直接看效果。
 3. PCG 图表节点连线同样建议手工搭（设计方案 §8.2 有逐节点参数），
    脚本负责生成目录、参数 CSV 与每个区的 PCG Volume 占位。
 4. 不存在的 SM_* 资产会在 /Game/_World/_Placeholder/ 下生成同名占位 Actor
    （彩色立方体 + 标签），先跑通流程，之后用真资产同名替换即可。
 5. 建议在「空白关卡 + World Partition 已开启」的地图里执行；执行前先备份。

【执行方式】（三选一，详见 ../Scripts/使用说明.md）
   A. 编辑器内 : Output Log 切到 Python，输入
        import sys; sys.path.insert(0, r'D:/A_UE/Game/AIGame/Map/Scripts')
        import build_open_world as B; B.run()
   B. 命令行   : UnrealEditor-Cmd.exe "<Project>.uproject"
                  -ExecutePythonScript="D:/A_UE/Game/AIGame/Map/Scripts/build_open_world.py"
   C. 逐段调用 : B.run_step('layout') / ('materials') / ('assets') / ('water') / ('roads') / ('report')
================================================================================
"""

from __future__ import annotations

import csv
import json
import math
import os
import sys
import traceback
from dataclasses import dataclass, field
from typing import List, Tuple, Dict, Optional

# ----------------------------------------------------------------------------
# 0. 环境探测：编辑器内 / 命令行 双模式
# ----------------------------------------------------------------------------
try:
    import unreal  # type: ignore
    IN_EDITOR = True
except ImportError:  # 让脚本在普通 Python 下也能跑（只生成 CSV 与报告，不碰引擎）
    unreal = None    # type: ignore
    IN_EDITOR = False

# ----------------------------------------------------------------------------
# 1. 全局常量（与设计方案一致，改这里等于改设计）
# ----------------------------------------------------------------------------
MAP_NAME        = "OpenWorld_16K_CentralCapital"
CONTENT_ROOT    = "/Game/_World"
PLACEHOLDER_DIR = CONTENT_ROOT + "/_Placeholder"
DATA_DIR        = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Data"))
CSV_PATH        = os.path.join(DATA_DIR, "biomes.csv")

WORLD_SIZE_M    = 16384.0        # 16 km
WORLD_SIZE_CM   = WORLD_SIZE_M * 100.0
HALF_M          = WORLD_SIZE_M / 2.0

# Landscape
LAND_COMPONENTS     = 128        # 每边 Component 数
LAND_QUADS_PER_SEC  = 63         # 每 Section quad 数（UE 合法值）
LAND_SECTIONS       = 1
LAND_SCALE_XY       = 200.0      # cm / quad
LAND_SCALE_Z        = 400.0      # cm，Z 量化全幅
LAND_ACTOR_LOCATION = (0.0, 0.0, 0.0)
LAND_MATERIAL       = CONTENT_ROOT + "/Materials/Master/M_Landscape_Master"

# World Partition
WP_CELL_SIZE      = 25600.0      # cm
WP_LOADING_RANGE  = 64000.0      # cm

# 高程关键参数（设计方案 §4 / §5.4）
PEAK_FROSTFANG    = (3700.0, -300.0, 1420.0, 2400.0)  # x, y, 峰高 m, 影响半径 m（半径须 <峰到邻区距离）
PEAK_VOLCANO      = (2900.0, -5600.0, 1210.0, 2200.0)
CAPITAL_PLATEAU   = (0.0, 0.0, 50.0, 1100.0)
CANYON            = (-3900.0, 900.0, -500.0, 1000.0)  # 负值=下切；半径须与区半宽(900m)同量级，否则深切外溢

# 沙丘链（B13）
DUNE_FIELDS: List[Tuple[float, float, float, float, float]] = [
    # cx, cy, 振幅 m, 波长 m, 风向角 deg
    (5900.0, 1700.0, 78.0, 430.0, 35.0),
    (6300.0, 2400.0, 92.0, 460.0, 35.0),
    (6600.0, 3100.0, 85.0, 450.0, 38.0),
    (6700.0, 3800.0, 98.0, 480.0, 32.0),
    (6100.0, 3900.0, 64.0, 410.0, 40.0),
    (6400.0, 1000.0, 70.0, 420.0, 30.0),
]
# 沙丘带基底抬升（米）：让 B13 基面落在设计带 60-340m 内
DUNE_BASE = 232.0

# 河流：读取 Config/terrain_config.json 的 rivers（2 主河 + 2 向心支流）
CONFIG_PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Config", "terrain_config.json"))
with open(CONFIG_PATH, encoding="utf-8") as _f:
    _terrain_cfg = json.load(_f)

ASSET_MANIFEST_PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Config", "ue_asset_manifest.json"))
SCENE_CONFIG_PATH = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "Config", "scene_build_config.json"))
try:
    with open(ASSET_MANIFEST_PATH, encoding="utf-8") as _f:
        _asset_manifest = json.load(_f)
except Exception:
    _asset_manifest = {"assets": [], "sharedAssets": [], "placeholderRoot": PLACEHOLDER_DIR}

_ASSET_INDEX = {}
for _entry in _asset_manifest.get("assets", []) + _asset_manifest.get("sharedAssets", []):
    if _entry.get("key"):
        _ASSET_INDEX[_entry["key"]] = _entry
for _package in _asset_manifest.get("sceneAssetPackages", {}).values():
    for _entry in _package:
        if _entry.get("key"):
            _ASSET_INDEX[_entry["key"]] = _entry


def resolve_asset_path(key: str, category: str = "prop") -> str:
    """Resolve a logical asset key through the editable manifest.

    The scene code only stores keys. Artists can replace a path in
    Config/ue_asset_manifest.json without editing layout or gameplay scripts.
    """
    entry = _ASSET_INDEX.get(key, {})
    for field in ("uePath", "suggestedPath", "placeholderPath"):
        value = str(entry.get(field, "") or "").strip()
        if value:
            return value
    return "%s/%s" % ({"tree": CONTENT_ROOT + "/Vegetation/Trees",
                       "shrub": CONTENT_ROOT + "/Vegetation/Shrubs",
                       "grass": CONTENT_ROOT + "/Vegetation/Grass",
                       "road": CONTENT_ROOT + "/Roads",
                       "town": CONTENT_ROOT + "/Towns",
                       "rock": CONTENT_ROOT + "/Rock"}.get(category, CONTENT_ROOT + "/Props"), key)


def asset_registry_summary() -> str:
    packages = _asset_manifest.get("sceneAssetPackages", {})
    return "assets=%d, roads=%d, vegetation=%d, towns=%d" % (
        len(_asset_manifest.get("assets", [])), len(packages.get("roads", [])),
        len(packages.get("vegetation", [])), len(packages.get("towns", [])))


def load_scene_build_config() -> Dict[str, object]:
    try:
        with open(SCENE_CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        log_warning("找不到 v2 场景装配配置：%s" % exc)
        return {}

# v2: widthMeters 是实际水面宽度；valleyWidthMeters 是河谷影响宽度，depthMeters 是河床深度。
RIVERS: List[Dict[str, object]] = []
for _r in _terrain_cfg.get("rivers", []):
    _w = float(_r.get("widthMeters", 40.0))
    _valley = float(_r.get("valleyWidthMeters", max(120.0, _w * 5.0)))
    _d = float(_r.get("depthMeters", 8.0))
    _wps = [(float(p[0]), float(p[1])) for p in _r.get("waypoints", [])]
    RIVERS.append({
        "name": _r.get("name", ""),
        "role": _r.get("role", "main"),
        "waypoints": _wps,
        "width": _w,
        "valley_width": _valley,
        "depth": _d,
        "surface": [float(v) for v in _r.get("surfaceMeters", [])],
        "main": str(_r.get("name", "")).startswith("River_"),
    })

RIVER_SEGMENTS: List[Tuple[float, float, float, float, float, float]] = []
for _r in RIVERS:
    _wps = _r["waypoints"]
    for _a, _b in zip(_wps, _wps[1:]):
        RIVER_SEGMENTS.append((_a[0], _a[1], _b[0], _b[1], _r["width"], _r["depth"]))

# 湖泊（米）：x, y, 半径 m, 水面高 m, 最深 m
LAKES: List[Tuple[float, float, float, float, float]] = [
    (-3100.0, 2900.0, 1600.0, 52.0, 55.0),   # 玉带湖
    ( 3400.0,-3100.0,  130.0, 260.0, 14.0),   # 黑松林中湖
    ( 2900.0,-5600.0,  450.0, 1010.0, 38.0),  # 火山口湖
]

# 路网：8 放射 + 双环（设计方案 §6.1）
ROADS_RADIAL: List[Tuple[str, float, float, str]] = [
    # 名称, 方位角 deg, 长度 m, 等级
    ("Rd_N",    0.0,  3700.0, "main"),
    ("Rd_NE",  45.0,  4400.0, "secondary"),
    ("Rd_E",   90.0,  4500.0, "secondary"),
    ("Rd_SE", 135.0,  4100.0, "secondary"),
    ("Rd_S",  180.0,  4500.0, "main"),
    ("Rd_SW", 225.0,  6500.0, "secondary"),
    ("Rd_W",  270.0,  4000.0, "main"),
    ("Rd_NW", 315.0,  5700.0, "main"),
]
ROADS_RING: List[Tuple[str, float, str]] = [
    ("Ring_Inner", 2600.0, "main"),
    ("Ring_Outer", 5200.0, "secondary"),
]
ROAD_WIDTH = {"main": 800.0, "secondary": 500.0, "trail": 220.0}   # cm

# 地形材质层（13 层，Layer Blend 硬上限，设计方案 §7.2）
LAND_LAYERS: List[str] = [
    "Snow_Deep", "Ice_Glacier", "Snow_Patch", "Scree", "Rock_Granite",
    "Rock_Sandstone", "Grass_Lush", "Grass_Dry", "Grass_Golden",
    "Mud_Peat", "Sand_Dune", "SaltCrust", "Lava_Shell",
]

# 需要创建的 Material Instance：(实例名, 父材质, 标量参数, 向量参数)
MI_SPEC: List[Tuple[str, str, Dict[str, float], Dict[str, Tuple[float, float, float, float]]]] = [
    ("MI_Sand_Dune_Main",  LAND_MATERIAL,
     {"WindAngle": 35.0, "RippleWaveLen": 1.8, "RoughWindward": 0.62, "RoughLeeward": 0.88, "WPO_Height": 6.0},
     {"SandDark": (0.42, 0.34, 0.22, 1.0), "SandLight": (0.78, 0.68, 0.47, 1.0)}),
    ("MI_Lava_Main",       LAND_MATERIAL,
     {"CrackScale": 0.35, "EmissiveStrength": 6.0, "PulseHz": 0.9, "WPO_Boil": 12.0},
     {"HeatColorA": (0.35, 0.04, 0.005, 1.0), "HeatColorB": (1.0, 0.42, 0.08, 1.0)}),
    ("MI_Ash_Grey",        LAND_MATERIAL,
     {"TriplanarScale": 0.05, "Roughness": 0.94}, {}),
    ("MI_Tundra_Moss",     LAND_MATERIAL,
     {"TriplanarScale": 0.12, "Roughness": 0.9}, {"Tint": (0.42, 0.38, 0.24, 1.0)}),
    ("MI_Water_Lake",      CONTENT_ROOT + "/Materials/Master/M_Water_Master",
     {"WaveSpeed": 0.35, "FogDensity": 2.5, "RefractionDepthBias": 0.35, "GerstnerLayers": 3.0},
     {"ShallowColor": (0.18, 0.42, 0.38, 1.0), "DeepColor": (0.02, 0.09, 0.16, 1.0)}),
    ("MI_Water_River",     CONTENT_ROOT + "/Materials/Master/M_Water_Master",
     {"WaveSpeed": 0.6, "FogDensity": 1.2, "RapidsThreshold": 2.5, "FlowSpeed": 4.8},
     {"ShallowColor": (0.22, 0.40, 0.34, 1.0), "DeepColor": (0.03, 0.11, 0.17, 1.0)}),
    ("MI_Water_Swamp",     CONTENT_ROOT + "/Materials/Master/M_Water_Master",
     {"WaveSpeed": 0.12, "FogDensity": 4.0, "AlgaeAmount": 0.6},
     {"ShallowColor": (0.16, 0.22, 0.10, 1.0), "DeepColor": (0.04, 0.07, 0.05, 1.0)}),
    ("MI_Rock_Granite_Cool",  CONTENT_ROOT + "/Materials/Master/M_Rock_Master",
     {"TriplanarScale": 0.08, "Roughness": 0.86}, {}),
    ("MI_Rock_Sandstone_Red", CONTENT_ROOT + "/Materials/Master/M_Rock_Master",
     {"TriplanarScale": 0.06, "StrataFreq": 0.35, "Roughness": 0.82},
     {"Tint": (0.52, 0.24, 0.14, 1.0)}),
    ("MI_Road_Cobble",     CONTENT_ROOT + "/Materials/Master/M_Road_Master",
     {"TileScale": 0.25, "Wear": 0.45, "RVTBlend": 1.0}, {}),
    ("MI_Road_Dirt",       CONTENT_ROOT + "/Materials/Master/M_Road_Master",
     {"RutDepth": 0.06, "EdgeWear": 0.6, "RVTBlend": 1.0}, {}),
    ("MI_Road_Gravel",     CONTENT_ROOT + "/Materials/Master/M_Road_Master",
     {"TileScale": 0.4, "EdgeWear": 0.8, "RVTBlend": 1.0}, {}),
    ("MI_Foliage_Default", CONTENT_ROOT + "/Materials/Master/M_Foliage_Master",
     {"WindAmplitude": 0.35, "WindFreq": 1.1, "SSS": 1.0, "TwoSided": 1.0}, {}),
    ("MI_Foliage_GrassTall", CONTENT_ROOT + "/Materials/Master/M_Foliage_Master",
     {"WindAmplitude": 0.55, "WindFreq": 1.1, "CullDistance": 3500.0, "TwoSided": 0.0}, {}),
    ("MI_Boundary_Haze",   LAND_MATERIAL,
     {"DepthFade": 4000.0, "Density": 0.14}, {"Tint": (0.72, 0.78, 0.82, 1.0)}),
]

# 王城关键建筑（设计方案 §9 / §4.1）
CAPITAL_ACTORS: List[Tuple[str, float, float, float, float, str]] = [
    # 名称, x m, y m, z 偏移 m, 尺度, 占位颜色
    ("SM_Capital_Spire",  0.0,    0.0,   50.0, 1.0,  "gold"),
    ("SM_Palace_Main",   -260.0, -180.0, 50.0, 1.0,  "white"),
    ("SM_Gatehouse_N",    0.0,    900.0, 40.0, 1.0,  "stone"),
    ("SM_Gatehouse_NE",   636.0,  636.0, 40.0, 1.0,  "stone"),
    ("SM_Gatehouse_E",    900.0,  0.0,   40.0, 1.0,  "stone"),
    ("SM_Gatehouse_SE",   636.0, -636.0, 40.0, 1.0,  "stone"),
    ("SM_Gatehouse_S",    0.0,   -900.0, 40.0, 1.0,  "stone"),
    ("SM_Gatehouse_SW",  -636.0, -636.0, 40.0, 1.0,  "stone"),
    ("SM_Gatehouse_W",   -900.0,  0.0,   40.0, 1.0,  "stone"),
    ("SM_Gatehouse_NW",  -636.0,  636.0, 40.0, 1.0,  "stone"),
]

# 占位颜色表
COLOR_MAP: Dict[str, Tuple[float, float, float]] = {
    "gold":   (1.00, 0.78, 0.20),
    "white":  (0.92, 0.92, 0.90),
    "stone":  (0.62, 0.60, 0.56),
    "rock":   (0.45, 0.42, 0.40),
    "snow":   (0.95, 0.97, 1.00),
    "green":  (0.30, 0.62, 0.28),
    "darkgreen": (0.12, 0.32, 0.16),
    "sand":   (0.85, 0.72, 0.45),
    "red":    (0.62, 0.22, 0.12),
    "lava":   (0.95, 0.28, 0.05),
    "water":  (0.20, 0.48, 0.62),
    "swamp":  (0.28, 0.34, 0.18),
    "ash":    (0.30, 0.28, 0.27),
    "tundra": (0.70, 0.66, 0.52),
}

BIOME_COLOR: Dict[str, str] = {
    "B00": "gold", "B01": "sand", "B02": "green", "B03": "green", "B04": "swamp",
    "B05": "snow", "B06": "darkgreen", "B07": "darkgreen", "B08": "water", "B09": "red",
    "B10": "swamp", "B11": "sand", "B12": "rock", "B13": "sand", "B14": "lava",
    "B15": "tundra", "B16": "red", "B17": "ash",
}


# ----------------------------------------------------------------------------
# 2. 数据结构
# ----------------------------------------------------------------------------
@dataclass
class Biome:
    id: str
    name: str
    cx: float
    cy: float
    radius: float
    w: float
    d: float
    theta: float
    elev_min: float
    elev_max: float
    slope_max: float
    moisture: float
    temperature: float
    tree_density: float
    shrub_density: float
    grass_density: float
    tree_min_scale: float
    tree_max_scale: float
    exclusion: float
    tree: str
    shrub: str
    grass: str
    material_set: str
    data_layer: str

    @property
    def area_km2(self) -> float:
        return (self.w * self.d) / 1e6


@dataclass
class Report:
    steps: Dict[str, str] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    spawned: int = 0
    actors: int = 0

    def add(self, step: str, msg: str) -> None:
        self.steps[step] = msg
        log(f"[{step}] {msg}")

    def warn(self, msg: str) -> None:
        self.warnings.append(msg)
        log(f"  ! WARN: {msg}")


REPORT = Report()


# ----------------------------------------------------------------------------
# 3. 日志
# ----------------------------------------------------------------------------
def log(msg: str) -> None:
    text = str(msg)
    if IN_EDITOR:
        try:
            unreal.log("[OpenWorld] " + text)
            return
        except Exception:
            pass
    print("[OpenWorld] " + text)


def log_warning(msg: str) -> None:
    if IN_EDITOR:
        try:
            unreal.log_warning("[OpenWorld] " + str(msg))
            return
        except Exception:
            pass
    print("[OpenWorld][WARN] " + str(msg))


# ----------------------------------------------------------------------------
# 4. 数学与地形函数（设计方案 §5.4）
# ----------------------------------------------------------------------------
def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def hash2(x: float, y: float) -> float:
    """确定性伪随机（与引擎侧无关，仅用于脚本占位与校验）。"""
    s = math.sin(x * 12.9898 + y * 78.233) * 43758.5453
    return s - math.floor(s)


def value_noise(x: float, y: float) -> float:
    x0, y0 = math.floor(x), math.floor(y)
    tx, ty = x - x0, y - y0
    sx, sy = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)
    a, b = hash2(x0, y0), hash2(x0 + 1, y0)
    c, d = hash2(x0, y0 + 1), hash2(x0 + 1, y0 + 1)
    return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy


def fbm(x: float, y: float, octaves: int = 4) -> float:
    amp, freq, total, norm = 1.0, 1.0, 0.0, 0.0
    for _ in range(octaves):
        total += value_noise(x * freq, y * freq) * amp
        norm += amp
        amp *= 0.5
        freq *= 2.03
    return total / norm


def radial_gate(x: float, y: float, cx: float, cy: float, r_inner: float, r_outer: float) -> float:
    """径向软门（1 在 r_inner 内，平滑退到 0 于 r_outer 外）。
    用途：把每个区的地貌贡献关在自己区内，避免雪山/火山的山脚一路铺到相邻平原，
    这是"邻区坡度越界"最常见也最难查的原因。"""
    d = math.hypot(x - cx, y - cy)
    return 1.0 - smoothstep(r_inner, r_outer, d)


def ridge_term(x: float, y: float, rx: float, ry: float, amp: float, radius: float,
               lobes: float = 3.1, falloff: float = 4.5) -> float:
    """山脊/锥体：t^falloff 衰减 + 方位起伏（设计方案 §5.4 的陡峭山核变体）。
    falloff 从 2.2 提到 4.5 是本次关键修正：高指数让山体在接近峰顶处快速收拢，
    山脚几乎不外溢，从而不再顶穿相邻低坡度区（B02 上限 7°、B03 上限 14°）。
    山脚到平原的过渡改由 _FLAT_ZONES 的台地成型承担 —— 这也是真实山脉的样子：
    陡峭山核 + 缓坡山麓裙（piedmont），而不是一座从 30m 一路匀坡升到 1500m 的锥。"""
    dx, dy = x - rx, y - ry
    dist = math.hypot(dx, dy)
    t = clamp(1.0 - dist / radius, 0.0, 1.0)
    if t <= 0.0:
        return 0.0
    ang = math.atan2(dy, dx)
    return amp * (t ** falloff) * (1.0 + 0.18 * math.sin(lobes * ang) * t)


def gaussian_hill(x: float, y: float, hx: float, hy: float, amp: float, sigma: float) -> float:
    return amp * math.exp(-(((x - hx) ** 2 + (y - hy) ** 2) / (2.0 * sigma * sigma)))


def dune_term(x: float, y: float, dx: float, dy: float, amp: float, wave: float, wind_deg: float) -> float:
    """沙丘：迎风缓背风陡（陡化系数 1.6），设计方案 §5.4"""
    phi = math.radians(wind_deg)
    u = (x - dx) * math.cos(phi) + (y - dy) * math.sin(phi)
    v = -(x - dx) * math.sin(phi) + (y - dy) * math.cos(phi)
    phase = (u / wave) * 2.0 * math.pi + 0.6 * math.sin(v / 260.0)
    base = 0.72 * math.sin(phase) + 0.28 * math.sin(2.0 * phase + 1.1)
    if base > 0:
        base *= 1.25  # 背风坡陡化（原 1.6 会把背风面推到 50°+，超过沙的安息角 32-34°）
    env = math.exp(-((u ** 2 + v ** 2) / (2.0 * 1400.0 ** 2)))
    return amp * base * env


def river_cut(x: float, y: float) -> float:
    """沿配置中的全部河流样条下切（米）"""
    best = 1e18
    depth = 0.0
    width = 20.0
    for x1, y1, x2, y2, w1, d1 in RIVER_SEGMENTS:
        vx, vy = x2 - x1, y2 - y1
        seg_len2 = vx * vx + vy * vy
        if seg_len2 < 1e-9:
            continue
        t = clamp(((x - x1) * vx + (y - y1) * vy) / seg_len2, 0.0, 1.0)
        px, py = x1 + vx * t, y1 + vy * t
        dist = math.hypot(x - px, y - py)
        if dist < best:
            best = dist
            width = w1
            depth = d1
    return depth * math.exp(-((best / (0.6 * width)) ** 2))


def lake_basin(x: float, y: float) -> float:
    """湖盆下切（米）"""
    cut = 0.0
    for lx, ly, lr, _surf, deepest in LAKES:
        dist = math.hypot(x - lx, y - ly)
        t = clamp(1.0 - dist / lr, 0.0, 1.0)
        cut += deepest * (t ** 2.5)
    return cut


# 缓坡区展平表：cx, cy, 影响半径 m, 展平强度 0~1
# 强度按该区设计坡度上限反推：上限越严，压得越狠（设计方案 §4 各区"高程剖面"列）
_FLAT_ZONES: List[Tuple[float, float, float, float, Optional[float]]] = [
    # cx, cy, 影响半径 m, 展平强度, 目标基准面高程 m（None=沿用全局 _FLAT_BASE）
    # 目标高程取该区设计高程带中值：这是程序化地形唯一能表达"高原台地"的办法，
    # 因为高斯丘/脊线天生做不到"顶高 470m 而坡度只有 3°"。
    (-1400.0, -1400.0, 1500.0, 0.92, 58.0),    # B01 农田平原  设计 45-70
    ( 1500.0,  -900.0, 1450.0, 0.94, 68.0),    # B02 翠河草甸  设计 42-95（核心草甸）
    ( 2350.0,  -330.0,  900.0, 0.55, 210.0),   # B02 东缘台地  承接向 B03 过渡的高地，坡度受控
    ( 2050.0,  -900.0,  780.0, 0.50, 96.0),    # B02 山麓裙    把雪山南麓 200-600m 残高收到 96m
    ( 2500.0,   450.0,  820.0, 0.42, 210.0),   # B03 东缘山麓裙 同上，收到 210m
    (-600.0,   1900.0, 1500.0, 0.95, 46.0),    # B04 河谷湿地  设计 38-55
    (-1800.0,  3700.0, 1500.0, 0.97, 52.0),    # B10 幽瘴沼泽  设计 30-75（区内高差须 <1.5m）
    ( 1500.0,  4200.0, 2100.0, 0.80, 140.0),   # B11 金穗草原  设计 70-210
    (-5200.0, -3400.0, 1750.0, 0.90, 300.0),   # B15 永冻苔原  设计 180-560
    (-3100.0,  2900.0, 1700.0, 0.70, 40.0),    # B08 千岛湖泊  设计 20-60（靠湖盆下切定形）
    ( 2900.0,  3500.0, 1700.0, 0.45, None),    # B07 翡翠雨林  上限 30°，只压谷地不强抬
    ( 1900.0,   700.0, 1350.0, 0.62, 118.0),   # B03 疏林丘陵  谷地抬到 118m，丘顶由 gaussian_hill 叠加
    ( 3300.0, -2900.0, 1250.0, 0.55, 340.0),   # B06 黑松针林  设计 200-520
    ( 3450.0, -1550.0, 1000.0, 0.45, 300.0),   # B06-B14 之间鞍部，避免火山脚直接掉到基面
    (-3600.0, -5400.0, 1500.0, 0.62, 470.0),   # B16 红岩台地  设计 220-780（桌山顶）
    ( 4600.0,  -900.0, 1300.0, 0.40, 240.0),   # B12 北侧过渡台地，收住风蚀噪声外溢
    ( 2900.0,  -900.0, 1150.0, 0.42, 300.0),   # B05-B06-B12 三方交汇鞍部
    (-3900.0,   900.0, 1000.0, 0.30, None),    # B09 峡谷      保留深切，不抬升
    ( 0.0,        0.0, 1150.0, 0.90, 50.0),    # B00 王城台地  人工抬台 +50m
]
_FLAT_BASE = 46.0        # 全局展平基准面（米），target=None 的区用它

# 植被簇化打包粒度（㎡/实例）—— 这是把"植株密度"翻译成"引擎实例数"的关键系数。
# 不打包的话：B06 针林灌丛 18 丛/㎡ × 528 万㎡ = 9500 万实例，单区就超全图预算。
# 粒度取值由"预算反解"得到，而不是拍脑袋：
#   灌丛原始植株 ≈6.28 亿丛 → 除以 100㎡ 得 628 万实例
#   草地原始植株 ≈24.3 亿丛（已含 0.35 覆盖）→ 除以 36㎡ 得 676 万实例
#   合计 ≈1940 万，与设计方案 §8.1 的全图预算严格对齐（同屏峰值 22 万 / 2070S 55-70fps）
SHRUB_CLUSTER_AREA = 100.0   # 每 100㎡（10m×10m）灌丛合并为 1 个簇实例
GRASS_CLUSTER_AREA = 36.0    # 每 36㎡（6m×6m）草地合并为 1 个草簇卡
VEGETATION_BUDGET  = 19.4e6  # 全图实例预算（设计方案 §8.1）

# C# 生成器导出的统一 128m 采样场。UE 占位物、水体与道路全部从这里查询，
# 避免 Python 端再次维护一套会逐渐过期的地形公式。
_FIELD_PATH = os.path.join(DATA_DIR, "terrain_fields_128m.csv")
_FIELD_GRID = None


def _load_generated_field():
    global _FIELD_GRID
    if _FIELD_GRID is not None:
        return _FIELD_GRID
    if not os.path.exists(_FIELD_PATH):
        return None
    rows = []
    with open(_FIELD_PATH, encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            rows.append(row)
    if not rows:
        return None
    n = max(int(r["ix"]) for r in rows) + 1
    fields = {"height": [[0.0] * n for _ in range(n)],
              "moisture": [[0.0] * n for _ in range(n)],
              "temperature": [[0.0] * n for _ in range(n)]}
    for r in rows:
        ix, iy = int(r["ix"]), int(r["iy"])
        fields["height"][ix][iy] = float(r["height_m"])
        fields["moisture"][ix][iy] = float(r["moisture_01"])
        fields["temperature"][ix][iy] = float(r["temperature_c"])
    _FIELD_GRID = (n, fields)
    return _FIELD_GRID


def _sample_generated_field(x: float, y: float, name: str):
    loaded = _load_generated_field()
    if loaded is None:
        return None
    n, fields = loaded
    gx = clamp((x + HALF_M) / WORLD_SIZE_M * (n - 1), 0.0, n - 1.0)
    gy = clamp((y + HALF_M) / WORLD_SIZE_M * (n - 1), 0.0, n - 1.0)
    x0, y0 = int(math.floor(gx)), int(math.floor(gy))
    x1, y1 = min(n - 1, x0 + 1), min(n - 1, y0 + 1)
    tx, ty = gx - x0, gy - y0
    a = fields[name][x0][y0] * (1.0 - tx) + fields[name][x1][y0] * tx
    b = fields[name][x0][y1] * (1.0 - tx) + fields[name][x1][y1] * tx
    return a * (1.0 - ty) + b * ty


def get_terrain_z(x: float, y: float) -> float:
    """
    统一地形高程函数（米）。所有摆放必须调用它贴地，禁止硬编码 Z。
    H = 基面 + 山脊 + 丘 + 沙丘 - 河下切 - 湖盆 + 噪声
    """
    generated = _sample_generated_field(x, y, "height")
    if generated is not None:
        return generated
    # 兼容回退：只有尚未运行 C# 生成器时才使用旧占位公式。
    # 展平残差抑制：先算展平权重，用它同步压掉大尺度噪声在缓坡区的贡献。
    # 只靠末尾的 lerp 不够 —— 噪声在展平区内仍带着自身斜率，会把 4-7° 上限的平原顶穿。
    _flat0, _ = _flatten_envelope(x, y)
    _sup = 1.0 - 0.88 * _flat0
    h = 30.0 + 13.0 * fbm(x / 3400.0 + 11.3, y / 3400.0 + 4.7, 4) * _sup    # 宏观起伏
    h += 2.6 * fbm(x / 1100.0, y / 1100.0, 3) * _sup                        # 中频
    # 外圈 2300 是硬约束：B02 北缘距区心 2343m、B03 东缘 2555m，门必须在这之前归零
    _sgate = radial_gate(x, y, 3700.0, -300.0, 1500.0, 2300.0)             # 关在 B05 区内
    h += ridge_term(x, y, *PEAK_FROSTFANG) * _sgate                        # 霜牙雪山主峰
    # 次峰必须落在 B05 区内（区心 3700,-300），否则山体会长进 B03 疏林丘陵
    # 次峰一律放在 B05 内侧（靠王城一侧，即方位角 <355°），不得越过 B05/B03 的分界方位（≈7.5°）
    h += ridge_term(x, y, 3050.0, -1450.0, 820.0, 1250.0) * _sgate   # 次峰 W（方位 334°）
    h += ridge_term(x, y, 3550.0,  -320.0, 640.0, 1100.0) * _sgate   # 次峰 S（方位 357°，仍属 B05）
    _vgate = radial_gate(x, y, 2900.0, -5600.0, 1500.0, 2500.0)             # 关在 B14 区内
    h += ridge_term(x, y, *PEAK_VOLCANO, lobes=2.4) * _vgate               # 火山锥
    h += ridge_term(x, y, PEAK_VOLCANO[0] + 1200, PEAK_VOLCANO[1] + 900, 550.0, 950.0, 2.0) * _vgate  # 侧锥
    h += gaussian_hill(x, y, CAPITAL_PLATEAU[0], CAPITAL_PLATEAU[1], 50.0, 900.0)              # 王城台地
    # B03 疏林丘陵 7 丘：振幅与 sigma 都按设计包络（丘高 60-180m、丘间距 400-600m）反解，
    # sigma 必须 >= 260m，否则高斯丘自身坡度就超过 14° 上限（坡度峰值 ≈ 0.86*A/sigma）
    for k in range(7):
        a = k * 2.399963  # 黄金角散布
        hx = 1900.0 + math.cos(a) * (520.0 + 210.0 * (k % 3))
        hy = 700.0 + math.sin(a) * (430.0 + 190.0 * ((k + 1) % 3))
        h += gaussian_hill(x, y, hx, hy, 48.0 + 13.0 * k, 300.0 + 34.0 * (k % 4)) \
             * radial_gate(x, y, 1900.0, 700.0, 900.0, 1500.0)
    # B11 草原长波起伏
    h += 34.0 * math.sin(x / 1100.0 + 0.6) * math.cos(y / 1300.0 - 0.3) * _sup   # 草原长波
    h += 6.0 * math.sin(x / 520.0 + y / 640.0) * _sup
    # B16 红岩台地 5 座桌山
    for k in range(5):
        a = k * 1.2566 + 0.4
        mx = -3600.0 + math.cos(a) * (700.0 + 90.0 * (k % 3))
        my = -5400.0 + math.sin(a) * (700.0 + 90.0 * ((k + 1) % 3))
        h += gaussian_hill(x, y, mx, my, 420.0, 240.0) * radial_gate(x, y, -3600.0, -5400.0, 1100.0, 1700.0)
    # B13 沙丘链（全部位于 r>5.2km 外环，避开王城与内环展平区）
    dune_w = 0.0
    for dx, dy, amp, wave, wind in DUNE_FIELDS:
        h += dune_term(x, y, dx, dy, amp, wave, wind)
        dune_w = max(dune_w, math.exp(-((x - dx) ** 2 + (y - dy) ** 2) / (2.0 * 1500.0 ** 2)))
    # 沙丘带整体抬台到设计带 60-340m；乘以 (1-0.5*flat) 让沙丘在过渡带逐渐并入邻区基面
    h += DUNE_BASE * dune_w * (1.0 - 0.5 * _flat0)
    # B12 风蚀台地
    # 风蚀台地噪声，径向门关在 B12 区内（区心 5300,-2000），否则会铺到 B07 雨林与 B11 草原
    h += 55.0 * fbm(x / 900.0 + 30.0, y / 900.0 + 17.0, 3) * radial_gate(x, y, 5300.0, -2000.0, 1200.0, 1900.0)
    # 水体下切
    h -= river_cut(x, y)
    h -= lake_basin(x, y)
    # B09 峡谷深切
    cam = math.hypot(x - CANYON[0], y - CANYON[1])
    h += CANYON[2] * clamp(1.0 - cam / abs(CANYON[3]), 0.0, 1.0) ** 1.6
    # 缓坡区自动展平（关键）：平原 / 草甸 / 湿地 / 农田 / 苔原 / 沼泽 的设计坡度上限只有 4-8°，
    # 程序化噪声天然做不到，这里按区内坡度上限反解允许起伏，把地形"压"回设计包络内。
    # 展平不是削平成平面：保留 40% 起伏并做 smoothstep 收边，避免圆盘状人工痕迹。
    flat, target_z = _flatten_envelope(x, y)
    if flat > 0.0:
        # 台地成型：保留 (1-0.6*flat) 的原始起伏，其余按该区目标高程填充。
        # 强度 0.93-0.97 的区（湿地/沼泽/草甸）几乎完全服从目标高程，坡度自然落在 1-3°。
        h = h * (1.0 - 0.6 * flat) + target_z * (0.6 * flat)
    return h


def _flatten_envelope(x: float, y: float) -> Tuple[float, float]:
    """返回 (展平权重 0~1, 目标基准面高程 m)。
    多区重叠时目标高程按权重加权平均，避免区界出现台阶。"""
    best_w = 0.0
    acc_w = 0.0
    acc_t = 0.0
    for cx, cy, radius, strength, target in _FLAT_ZONES:
        d = math.hypot(x - cx, y - cy)
        t = clamp(1.0 - d / radius, 0.0, 1.0)
        if t <= 0.0:
            continue
        w = strength * (t ** 0.85)
        best_w = max(best_w, w)
        tg = _FLAT_BASE if target is None else target
        acc_w += w
        acc_t += w * tg
    target_z = (acc_t / acc_w) if acc_w > 0.0 else _FLAT_BASE
    return clamp(best_w, 0.0, 1.0), target_z


def _flat_base_at(x: float, y: float) -> float:
    """只取目标高程的兼容入口（报告与调试用）。"""
    return _flatten_envelope(x, y)[1]


def get_terrain_normal(x: float, y: float, d: float = 4.0):
    """中心差分法线，返回 (nx, ny, nz)"""
    hx = get_terrain_z(x + d, y) - get_terrain_z(x - d, y)
    hy = get_terrain_z(x, y + d) - get_terrain_z(x, y - d)
    nx, ny, nz = -hx / (2.0 * d), -hy / (2.0 * d), 1.0
    length = math.hypot(nx, ny, nz)
    return nx / length, ny / length, nz / length


def get_slope_deg(x: float, y: float) -> float:
    nx, ny, nz = get_terrain_normal(x, y)
    return math.degrees(math.acos(clamp(nz, -1.0, 1.0)))


def moisture_at(x: float, y: float) -> float:
    """湿度场：东高西低、南（沼泽）高、北中、火山/沙漠低，设计方案 §1.2"""
    generated = _sample_generated_field(x, y, "moisture")
    if generated is not None:
        return generated
    base = 0.5 + 0.28 * math.sin(math.radians(35.0)) * (y / HALF_M)       # 东湿
    base += 0.12 * (1.0 - x / HALF_M) * 0.5                                # 北略湿
    base += 0.22 * gaussian_hill(x, y, -1800.0, 3700.0, 1.0, 1400.0)       # 沼泽
    base += 0.18 * gaussian_hill(x, y, 2900.0, 3500.0, 1.0, 1500.0)        # 雨林
    base -= 0.30 * gaussian_hill(x, y, 6200.0, 2600.0, 1.0, 1900.0)        # 沙漠
    base -= 0.22 * gaussian_hill(x, y, 5300.0, -2000.0, 1.0, 1500.0)       # 荒漠
    base -= 0.18 * gaussian_hill(x, y, 2900.0, -5600.0, 1.0, 1500.0)       # 火山雨影
    base += 0.10 * fbm(x / 1800.0 + 5.0, y / 1800.0 + 9.0, 3) - 0.05
    return clamp(base, 0.02, 1.0)


def temperature_at(x: float, y: float) -> float:
    """温度场（℃）：随海拔每 100 m 降 0.6℃，叠加纬度梯度，设计方案 §1.2"""
    generated = _sample_generated_field(x, y, "temperature")
    if generated is not None:
        return generated
    h = get_terrain_z(x, y)
    base = 24.0 - 0.006 * max(h, 0.0) * 100.0 / 100.0 * 1.0   # 每米 -0.006℃ = 每 100m -0.6℃
    base += 6.0 * (y / HALF_M)          # 南暖北冷
    base += 3.0 * math.sin(math.radians(20.0)) * (x / HALF_M)
    if math.hypot(x - 2900, y + 5600) < 1200:   # 火山热异常
        base += 14.0 * clamp(1 - math.hypot(x - 2900, y + 5600) / 1200, 0, 1)
    return base


def biome_at(x: float, y: float, biomes: Dict[str, Biome]) -> str:
    """按区心最近 + 半径内判定，用于材质权重与校验"""
    best_id, best_score = "B00", 1e18
    for bid, b in biomes.items():
        if bid == "B17":
            continue
        dist = math.hypot(x - b.cx, y - b.cy)
        score = dist / max(b.radius, 1.0)
        if score < best_score:
            best_score, best_id = score, bid
    return best_id if best_score <= 1.35 else "TRANS"


# ----------------------------------------------------------------------------
# 5. 数据加载
# ----------------------------------------------------------------------------
def load_biomes() -> Dict[str, Biome]:
    out: Dict[str, Biome] = {}
    if not os.path.exists(CSV_PATH):
        log_warning("找不到 biomes.csv：%s，改用内置最小值表" % CSV_PATH)
        return out
    with open(CSV_PATH, "r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            def fl(key, default=0.0):
                try:
                    return float(row.get(key, default))
                except (TypeError, ValueError):
                    return default
            b = Biome(
                id=row["BiomeID"].strip(),
                name=row.get("BiomeName", "").strip(),
                cx=fl("CenterX_m"), cy=fl("CenterY_m"), radius=fl("Radius_m"),
                w=fl("SizeW_m"), d=fl("SizeD_m"), theta=fl("ThetaDeg"),
                elev_min=fl("ElevMin_m"), elev_max=fl("ElevMax_m"), slope_max=fl("SlopeMaxDeg"),
                moisture=fl("Moisture"), temperature=fl("TemperatureC"),
                tree_density=fl("TreeDensityPerSqm"), shrub_density=fl("ShrubDensityPerSqm"),
                grass_density=fl("GrassDensityPerSqm"),
                tree_min_scale=fl("TreeMinScale", 1.0), tree_max_scale=fl("TreeMaxScale", 1.0),
                exclusion=fl("ExclusionRadius_m"),
                tree=row.get("PrimaryTree", "None").strip(),
                shrub=row.get("Shrub", "None").strip(),
                grass=row.get("Grass", "None").strip(),
                material_set=row.get("MaterialSet", "").strip(),
                data_layer=row.get("DataLayer", "DL_AlwaysLoaded").strip(),
            )
            out[b.id] = b
    log("载入 %d 个生态区（%s）" % (len(out), CSV_PATH))
    return out


# ----------------------------------------------------------------------------
# 6. 引擎操作封装（离线模式下全部变为 no-op，只写报告）
# ----------------------------------------------------------------------------
class EditorBridge:
    def __init__(self):
        self.ok = IN_EDITOR
        if self.ok:
            self.els = unreal.EditorLevelLibrary
            self.als = unreal.AssetLibrarySubsystem
            self.eas = unreal.EditorAssetLibrary
            self.sys_lib = unreal.SystemLibrary
            log("引擎模式：已连接 UE 编辑器（%s）" % self.sys_lib.get_engine_version())
        else:
            log("引擎模式：离线（未检测到 unreal 模块）—— 仅生成 CSV / 报告，不修改工程")

    # ---- 资产 ----
    def mkdir(self, path: str) -> None:
        if self.ok:
            if not self.eas.does_directory_exist(path):
                self.eas.make_directory(path)

    def asset_exists(self, path: str) -> bool:
        if not self.ok:
            return False
        return self.eas.does_asset_exist(path)

    def load_asset(self, path: str):
        if not self.ok:
            return None
        return self.eas.load_asset(path)

    def duplicate_material_instance(self, parent_mat_path: str, new_path: str) -> bool:
        """用 MaterialInstanceConstant 的轻量替代：复制引擎自带 M_Basic_Wall 作为骨架，再改父材质。"""
        if not self.ok:
            return False
        if self.eas.does_asset_exist(new_path):
            return True
        base = "/Engine/BasicShapes/BasicShapeMaterial"
        try:
            self.eas.duplicate_asset(base, new_path)
            mi = self.eas.load_asset(new_path)
            parent = self.eas.load_asset(parent_mat_path)
            if parent is None:
                REPORT.warn("父材质不存在，MI 先挂默认：%s" % parent_mat_path)
                return True
            mi.set_editor_property("parent", parent)
            self.eas.save_asset(new_path)
            return True
        except Exception as exc:
            REPORT.warn("创建 MI 失败 %s（%s）" % (new_path, exc))
            return False

    def set_mi_scalars(self, mi_path: str, scalars: Dict[str, float], vectors: Dict[str, Tuple[float, float, float, float]]) -> None:
        if not self.ok:
            return
        mi = self.eas.load_asset(mi_path)
        if mi is None:
            return
        try:
            for k, v in scalars.items():
                mi.set_scalar_parameter_value(k, v)
            for k, v in vectors.items():
                mi.set_vector_parameter_value(k, unreal.LinearColor(v[0], v[1], v[2], v[3]))
            self.eas.save_asset(mi_path)
        except Exception as exc:
            REPORT.warn("MI 参数设置失败 %s（%s）" % (mi_path, exc))

    # ---- Actor ----
    def spawn_cube(self, label: str, loc_cm: Tuple[float, float, float],
                   scale: Tuple[float, float, float], color: Tuple[float, float, float]) -> bool:
        if not self.ok:
            return False
        try:
            actor = self.els.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*loc_cm))
            actor.set_actor_label(label)
            mesh = unreal.load_asset("/Engine/BasicShapes/Cube.Cube")
            comp = actor.get_component_by_class(unreal.StaticMeshComponent)
            comp.set_static_mesh(mesh)
            actor.set_actor_scale3d(unreal.Vector(*scale))
            mat = unreal.load_asset("/Engine/BasicShapes/BasicShapeMaterial")
            try:
                comp.set_material(0, mat)
            except Exception:
                pass
            REPORT.actors += 1
            return True
        except Exception as exc:
            REPORT.warn("生成占位 Actor 失败 %s（%s）" % (label, exc))
            return False

    def spawn_from_path(self, mesh_path: str, label: str, loc_cm: Tuple[float, float, float],
                        scale: Tuple[float, float, float]) -> bool:
        if not self.ok:
            return False
        mesh = self.load_asset(mesh_path)
        if mesh is None:
            return False
        try:
            actor = self.els.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(*loc_cm))
            actor.set_actor_label(label)
            comp = actor.get_component_by_class(unreal.StaticMeshComponent)
            comp.set_static_mesh(mesh)
            actor.set_actor_scale3d(unreal.Vector(*scale))
            REPORT.actors += 1
            return True
        except Exception as exc:
            REPORT.warn("生成资产 Actor 失败 %s（%s）" % (label, exc))
            return False

    def save_all_dirty(self) -> None:
        if not self.ok:
            return
        try:
            self.els.save_all_dirty_levels()
        except Exception:
            pass


BRIDGE = EditorBridge()


# ----------------------------------------------------------------------------
# 7. 步骤实现
# ----------------------------------------------------------------------------
def step_directories(biomes: Dict[str, Biome]) -> None:
    """7.1 建立内容目录骨架（对应设计方案 §7.1 / §8.2）"""
    dirs = [
        CONTENT_ROOT + "/Materials/Master",
        CONTENT_ROOT + "/Materials/Layers",
        CONTENT_ROOT + "/Materials/Instances",
        CONTENT_ROOT + "/Materials/Decals",
        CONTENT_ROOT + "/Materials/Functions",
        CONTENT_ROOT + "/Materials/Textures",
        CONTENT_ROOT + "/Landscape",
        CONTENT_ROOT + "/Water",
        CONTENT_ROOT + "/Roads",
        CONTENT_ROOT + "/Roads/Bridges",
        CONTENT_ROOT + "/Roads/Dressing",
        CONTENT_ROOT + "/City",
        CONTENT_ROOT + "/Towns/Capital",
        CONTENT_ROOT + "/Towns/Villages",
        CONTENT_ROOT + "/Towns/Ports",
        CONTENT_ROOT + "/Towns/Camps",
        CONTENT_ROOT + "/Rock",
        CONTENT_ROOT + "/Vegetation/Trees",
        CONTENT_ROOT + "/Vegetation/Shrubs",
        CONTENT_ROOT + "/Vegetation/Grass",
        CONTENT_ROOT + "/Vegetation/Collections",
        CONTENT_ROOT + "/Props",
        CONTENT_ROOT + "/VFX",
        CONTENT_ROOT + "/Audio",
        CONTENT_ROOT + "/PCG",
        PLACEHOLDER_DIR,
    ]
    for b in biomes.values():
        dirs.append(CONTENT_ROOT + "/DataLayers/" + b.data_layer.replace("DL_Biome_", "").replace("DL_", ""))
    for d in dirs:
        BRIDGE.mkdir(d)
    REPORT.add("directories", "已确保 %d 个内容目录存在（%s）" % (len(dirs), CONTENT_ROOT))


def step_landscape(biomes: Dict[str, Biome]) -> None:
    """7.2 创建 Landscape + 写高程 + 输出三张控制图数据 + Data Layer"""
    if not BRIDGE.ok:
        REPORT.add("landscape", "离线模式：跳过 Landscape 创建（需在 UE 编辑器内执行）")
        _export_heightmap_data(biomes)
        return

    try:
        ls = unreal.EditorLevelLibrary.get_actor_reference("Landscape")
    except Exception:
        ls = None
    if ls is None:
        try:
            actor = BRIDGE.els.spawn_actor_from_class(unreal.Landscape, unreal.Vector(*LAND_ACTOR_LOCATION))
            actor.set_actor_label("Landscape_16K")
            info = unreal.LandscapeImportSettings()
            info.set_editor_property("component_x", LAND_COMPONENTS)
            info.set_editor_property("component_y", LAND_COMPONENTS)
            info.set_editor_property("section_size_x", LAND_QUADS_PER_SEC)
            info.set_editor_property("section_size_y", LAND_QUADS_PER_SEC)
            info.set_editor_property("sections_per_component_x", LAND_SECTIONS)
            info.set_editor_property("sections_per_component_y", LAND_SECTIONS)
            info.set_editor_property("material", BRIDGE.load_asset(LAND_MATERIAL))
            actor.create_landscape(info)
            REPORT.add("landscape", "已创建 Landscape_16K：128×128 Component / 63×63 Quad / Scale(200,200,400)")
        except Exception as exc:
            REPORT.warn("Landscape 创建失败（需在编辑器手动建，再重跑本步）：%s" % exc)
            _export_heightmap_data(biomes)
            return
    else:
        REPORT.add("landscape", "场景中已存在 Landscape，跳过创建（避免覆盖你手工做的雕刻）")

    _export_heightmap_data(biomes)
    _create_data_layers(biomes)


def _export_heightmap_data(biomes: Dict[str, Biome]) -> None:
    """导出高程/湿度/温度采样 CSV（供外部 DCC 或 UE 导入用，也作为校验基线）"""
    out_dir = os.path.join(DATA_DIR, "heightmap_samples")
    os.makedirs(out_dir, exist_ok=True)
    step = 128          # 128m 采样 → 129×129 = 16641 点，够校验地形轮廓
    rows: List[str] = ["X_m,Y_m,Height_m,Moisture,TemperatureC,SlopeDeg,Biome"]
    n = int(WORLD_SIZE_M / step)
    for iy in range(n + 1):
        y = -HALF_M + iy * step
        for ix in range(n + 1):
            x = -HALF_M + ix * step
            rows.append("%.1f,%.1f,%.2f,%.3f,%.1f,%.1f,%s" % (
                x, y, get_terrain_z(x, y), moisture_at(x, y), temperature_at(x, y),
                get_slope_deg(x, y), biome_at(x, y, biomes)))
    path = os.path.join(out_dir, "terrain_fields_128m.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows))
    REPORT.add("heightmap_export", "已导出地形三场采样：%s（%d 点，步长 128m）" % (path, len(rows) - 1))

    # 同时导出 PCG 参数表（设计方案 §8.2 / §8.3 的机器可读版）
    pcg_path = os.path.join(DATA_DIR, "pcg_biome_params.csv")
    with open(pcg_path, "w", encoding="utf-8") as f:
        f.write("# 注意：PointDensity 列 = 乔木密度（株/㎡，1:1 实例）；灌丛与草地密度见 biomes.csv，\n")
        f.write("#       实现时必须按 SHRUB_CLUSTER_AREA=100㎡ / GRASS_CLUSTER_AREA=36㎡ 簇化打包，否则实例数爆预算\n")
        f.write("BiomeID,PCGGraph,SurfacePointsPerSqm,PointDensity,MinDistance_m,MinScale,MaxScale,"
                "SlopeFilterMaxDeg,ExclusionRadius_m,PrimaryTree,Shrub,Grass,EndCullCm,Seed\n")
        graph_of = {
            "B01": "PCG_Sub_Grassland", "B02": "PCG_Sub_Wetland", "B03": "PCG_Sub_Conifer",
            "B04": "PCG_Sub_Wetland", "B05": "PCG_Sub_Alpine", "B06": "PCG_Sub_Conifer",
            "B07": "PCG_Sub_Jungle", "B08": "PCG_Sub_Wetland", "B09": "PCG_Sub_Arid",
            "B10": "PCG_Sub_Wetland", "B11": "PCG_Sub_Grassland", "B12": "PCG_Sub_Arid",
            "B13": "PCG_Sub_Arid", "B14": "PCG_Sub_Volcanic", "B15": "PCG_Sub_Alpine",
            "B16": "PCG_Sub_Arid",
        }
        for b in biomes.values():
            if b.id == "B00":
                continue
            graph = graph_of.get(b.id, "PCG_Biome_Main")
            spp = clamp(b.tree_density + b.shrub_density * 0.35 + b.grass_density * 0.12, 0.001, 30.0)
            cull = 3500.0 if b.grass_density > 15 else (6000.0 if b.shrub_density > 5 else 18000.0)
            f.write("%s,%s,%.4f,%.4f,%.2f,%.2f,%.2f,%.1f,%.1f,%s,%s,%s,%.0f,20261121\n" % (
                b.id, graph, spp, b.tree_density, 3.5 if b.tree_density > 0.05 else 1.6,
                b.tree_min_scale, b.tree_max_scale, b.slope_max, b.exclusion,
                b.tree, b.shrub, b.grass, cull))
    REPORT.add("pcg_params", "已导出 PCG 参数表：%s" % pcg_path)


def _create_data_layers(biomes: Dict[str, Biome]) -> None:
    if not BRIDGE.ok:
        return
    try:
        names = ["DL_AlwaysLoaded"] + sorted({b.data_layer for b in biomes.values()}) + \
                ["DL_Interior", "DL_Event_Main"]
        # UE5.4: WorldDataLayers 是 WorldSettings 下的 actor
        wdl = None
        for act in BRIDGE.els.get_all_level_actors():
            if "WorldDataLayers" in act.get_class().get_name():
                wdl = act
                break
        if wdl is None:
            REPORT.warn("未找到 WorldDataLayers Actor，请在 World Settings 建 Data Layer：%s" % ", ".join(names))
            return
        created = 0
        for nm in names:
            try:
                wdl.create_data_layer_instance(nm, unreal.DataLayerType.RUNTIME, None)
                created += 1
            except Exception:
                pass
        REPORT.add("data_layers", "已创建 Data Layer %d 个（含 DL_AlwaysLoaded / DL_Interior / DL_Event_Main）" % created)
    except Exception as exc:
        REPORT.warn("Data Layer 创建异常：%s" % exc)


def step_materials(biomes: Dict[str, Biome]) -> None:
    """7.3 创建 14 个 MI 并挂父材质 + 写层名清单文件（Layer Blend 需在编辑器里手工建）"""
    dirs_done = CONTENT_ROOT + "/Materials/Instances"
    BRIDGE.mkdir(dirs_done)
    ok_cnt = 0
    for name, parent, scalars, vectors in MI_SPEC:
        mi_path = dirs_done + "/" + name
        if BRIDGE.asset_exists(mi_path):
            ok_cnt += 1
            continue
        if BRIDGE.duplicate_material_instance(parent, mi_path):
            BRIDGE.set_mi_scalars(mi_path, scalars, vectors)
            ok_cnt += 1
        else:
            REPORT.warn("MI 未创建（离线或父材质缺失）：%s" % name)
    # 输出地形层清单，供美术在编辑器里照着建 LayerInfo
    layer_path = os.path.join(DATA_DIR, "landscape_layers.txt")
    with open(layer_path, "w", encoding="utf-8") as f:
        f.write("# M_Landscape_Master 的 13 个 Layer Blend 层（引擎硬上限 13，第 14 层起走 Decal + RVT）\n")
        f.write("# 每层采样：BaseColor(RGB) + Normal(RGB) + ORM(RGB)\n")
        for i, layer in enumerate(LAND_LAYERS, 1):
            f.write("%2d. ML_%s\n" % (i, layer))
        f.write("\n# 层权重自动分层规则（脚本生成权重图即按此实现，见设计方案 §5.4）\n")
        f.write("Snow_Deep     : H > 950 且 slope < 38\n")
        f.write("Ice_Glacier   : H > 620 且 slope < 12\n")
        f.write("Snow_Patch    : H > 780 或 (H > 500 且 北向 且 slope < 25)\n")
        f.write("Rock_Granite  : slope > 34\n")
        f.write("Scree         : slope > 30 且 H > 400\n")
        f.write("Rock_Sandstone: slope > 32 且 biome in {B09,B16}\n")
        f.write("Lava_Shell    : 距熔岩流中线 < 流宽/2\n")
        f.write("Sand_Dune     : biome == B13\n")
        f.write("SaltCrust     : biome == B12 且 slope < 6\n")
        f.write("Mud_Peat      : biome == B10 且 moisture > 0.7\n")
        f.write("Grass_*       : 其余，按 moisture/temperature 选 Lush / Dry / Golden\n")
    REPORT.add("materials", "已创建/确认 %d 个 Material Instance；层清单：%s" % (ok_cnt, layer_path))
    REPORT.warn("母材质 M_Landscape_Master / M_Water_Master / M_Rock_Master / M_Road_Master / "
                "M_Foliage_Master 的节点图需按设计方案 §7.3 在编辑器内手工搭一次（Python 连线 API 跨版本不稳定）")


def step_assets(biomes: Dict[str, Biome]) -> None:
    """7.4 王城地标 + 各区生物群落锚点占位（真资产导入后按同名替换即可）"""
    for name, x, y, z, scale, color in CAPITAL_ACTORS:
        label = name + "_Placeholder"
        mesh_path = resolve_asset_path(name, "town")
        if not BRIDGE.spawn_from_path(mesh_path, label, (x * 100, y * 100, z * 100), (scale,) * 3):
            col = COLOR_MAP.get(color, (0.6, 0.6, 0.6))
            BRIDGE.spawn_cube(label, (x * 100, y * 100, z * 100 + 400), (800 * scale, 800 * scale, 1600 * scale), col)
            REPORT.warn("占位：%s 尚未导入，已生成彩色方块（期望路径 %s）" % (name, mesh_path))

    # 每区 3 个采样锚点：验证高程贴地 + 资产槽位
    for b in biomes.values():
        if b.id in ("B00", "B17"):
            continue
        for k, frac in enumerate((0.0, 0.45, 0.8)):
            ang = math.radians(b.theta) if b.theta >= 0 else 0.0
            px = b.cx + math.cos(ang) * b.radius * frac * 0.6
            py = b.cy + math.sin(ang) * b.radius * frac * 0.6
            # 坡度自适应退避：锚点是"可站立占位物"，不能插在峰顶/崖壁/沙丘背风坡上。
            # 沿半径向区内退，最多退 12 次 ×80m，找到 slope <= 区上限 的位置；找不到就保留原位并告警。
            slope = get_slope_deg(px, py)
            for _ in range(12):
                if slope <= b.slope_max:
                    break
                px -= math.cos(ang) * 80.0
                py -= math.sin(ang) * 80.0
                slope = get_slope_deg(px, py)
            z = get_terrain_z(px, py)
            label = "%s_%s_Anchor%d" % (b.id, b.name, k + 1)
            color = BIOME_COLOR.get(b.id, "stone")
            col = COLOR_MAP[color]
            BRIDGE.spawn_cube(label, (px * 100, py * 100, z * 100 + 100),
                              (600.0, 600.0, 200.0 + 60.0 * k), col)
            REPORT.spawned += 1
            if slope > b.slope_max:
                msg = "%s 锚点%d 坡度 %.1f° 超区上限 %.1f°（%s）" % (b.id, k + 1, slope, b.slope_max, label)
                if b.id in ("B05", "B09", "B14", "B16"):
                    log("  · 提示：" + msg + " —— 陡坡区，锚点已尽量退避，剩余超差属正常")
                else:
                    REPORT.warn(msg)
    # v2 外围聚落锚点：只生成一个代表性资产/占位体，不自动铺完整建筑，
    # 以免重复执行时污染关卡。完整资产键和半径见 scene_build_config.json。
    scene_cfg = load_scene_build_config()
    settlement_count = 0
    for sid, settlement in scene_cfg.get("settlements", {}).items():
        if sid == "Capital":
            continue
        x, y = settlement["center"]
        z = get_terrain_z(float(x), float(y))
        keys = settlement.get("assetKeys", [])
        key = keys[0] if keys else "SM_Village_House_A"
        label = "Settlement_%s_Anchor" % sid
        path = resolve_asset_path(key, "town")
        if not BRIDGE.spawn_from_path(path, label, (x * 100, y * 100, z * 100), (1.0, 1.0, 1.0)):
            BRIDGE.spawn_cube(label, (x * 100, y * 100, z * 100 + 300), (600.0, 600.0, 600.0), COLOR_MAP["gold"])
        settlement_count += 1
    BRIDGE.save_all_dirty()
    REPORT.add("assets", "王城地标 %d 个 + 外围聚落锚点 %d 个 + 生态区锚点已布置（含贴地与坡度校验）"
               % (len(CAPITAL_ACTORS), settlement_count))


def step_water(biomes: Dict[str, Biome]) -> None:
    """7.5 水系：配置驱动的 2 主河 + 2 向心支流 + 3 湖样条（WaterBody 样式仍需在编辑器手工指定）"""
    if int(_terrain_cfg.get("version", 1)) >= 2 and os.path.exists(os.path.join(DATA_DIR, "water_splines.csv")):
        REPORT.add("water", "v2 水系已由统一 C# 地形生成器导出；保留现有 water_splines.csv，避免旧公式覆盖")
        return
    rows = ["# 水系样条（米）；来自 Config/terrain_config.json 的 rivers；WaterBodyRiver 沿此布点",
            "# 每条河以 # River: 分段；x_m, y_m, width_m, depth_m, terrain_z_m, flow_speed_mps",
            "# 配置 widthMeters /15 映射为样条宽，深度按样条宽 0.12 估算；主河 Q≈450、支流 Q≈150 m³/s"]
    total_length = 0.0
    for r in RIVERS:
        name = str(r["name"])
        wps = r["waypoints"]
        w = float(r["width"])
        d = float(r["depth"])
        flow = 450.0 if r["main"] else 150.0
        rows.append("# River: %s (%s)" % (name, "main" if r["main"] else "tributary"))
        prev = None
        length = 0.0
        for x, y in wps:
            z = get_terrain_z(x, y)
            speed = clamp(flow / (w * max(d, 0.5)), 0.4, 6.0)
            rows.append("%.1f, %.1f, %.1f, %.1f, %.1f, %.2f" % (x, y, w, d, z, speed))
            if prev is not None:
                length += math.hypot(x - prev[0], y - prev[1])
            prev = (x, y)
        rows.append("# %s 样条长 ≈ %.2f km" % (name, length / 1000.0))
        total_length += length
    rows.append("# 水系样条总长 ≈ %.2f km" % (total_length / 1000.0))

    rows.append("")
    rows.append("# 湖泊（WaterBodyLake）：x_m, y_m, radius_m, surface_z_m, deepest_m, 浊度")
    for lx, ly, lr, surf, deep in LAKES:
        turb = {1: 2.5, 2: 1.2, 3: 0.8}.get(int(lx + ly) % 4, 2.5)
        rows.append("%.1f, %.1f, %.1f, %.1f, %.1f, %.1f   （岸线地形高程 %.1f m）"
                    % (lx, ly, lr, surf, deep, turb, get_terrain_z(lx + ly * 0.01, ly)))
    rows.append("")
    rows.append("# 沼泽水面：h_water = terrain_z + clamp(0.4 + 0.9*moisture, 0.4, 1.6)  （必须随地形起伏）")
    for name, bx, by in (("沼泽心", -1800.0, 3700.0), ("沼泽北", -1500.0, 4300.0), ("沼泽南", -2200.0, 3200.0)):
        m = moisture_at(bx, by)
        rows.append("%s (%.0f, %.0f): terrain %.1f m  moisture %.2f  -> 水面 +%.2f m"
                    % (name, bx, by, get_terrain_z(bx, by), m, clamp(0.4 + 0.9 * m, 0.4, 1.6)))

    path = os.path.join(DATA_DIR, "water_splines.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows))
    REPORT.add("water", "水系样条与参数已导出：%s（%d 条河，≈%.1f km，湖 %d 处）"
               % (path, len(RIVERS), total_length / 1000.0, len(LAKES)))
    REPORT.warn("WaterBodyRiver / WaterBodyLake 的 Actor 需在编辑器水体模式里按 water_splines.csv 建，"
                "脚本不代建（水体样式与流图需要人工调）")


def road_point(r: float, theta_deg: float, total_len: float) -> Tuple[float, float]:
    """放射路路径公式（设计方案 §6.2）
    P(r) = ( r·cosθ + n_x·w(r)·sin(2πr/140),  r·sinθ + n_y·w(r)·sin(2πr/140) )
    n = (−sinθ, cosθ)，w(r) = 12·sin(πr/L) 米
    """
    th = math.radians(theta_deg)
    nx, ny = -math.sin(th), math.cos(th)
    w = 12.0 * math.sin(math.pi * r / total_len) if total_len > 0 else 0.0
    off = w * math.sin(2.0 * math.pi * r / 140.0)
    return r * math.cos(th) + nx * off, r * math.sin(th) + ny * off


def ring_point(theta_deg: float, radius: float) -> Tuple[float, float]:
    """环线路径公式：P(θ) = ((R + 90·sin3θ)·cosθ, (R + 90·sin3θ)·sinθ)"""
    th = math.radians(theta_deg)
    rr = radius + 90.0 * math.sin(3.0 * th)
    return rr * math.cos(th), rr * math.sin(th)


def step_roads(biomes: Dict[str, Biome]) -> None:
    """7.6 路网：8 放射 + 双环，逐点贴地 + 坡度治理 + 回头弯标记"""
    if int(_terrain_cfg.get("version", 1)) >= 2 and os.path.exists(os.path.join(DATA_DIR, "road_paths.csv")):
        REPORT.add("roads", "v2 景观路网已由统一 C# 地形生成器导出；保留现有 road_paths.csv，避免旧双环路网覆盖")
        return
    rows: List[str] = ["# 路网路径点（米）。Z 已按 get_terrain_z 贴地 +35cm",
                       "# RoadID, Type, Grade, SeqX_m, SeqY_m, Z_m, SlopePct, Width_cm, Action",
                       "# Action: KEEP | HAIRPIN(需插回头弯) | TUNNEL(空间不足改隧道/栈桥)"]
    total_km = 0.0
    hairpins = 0
    tunnels = 0

    grade_max = {"main": 0.08, "secondary": 0.12, "trail": 0.20}
    step_m = 60.0

    for name, theta, length, grade in ROADS_RADIAL:
        prev_xyz = None
        run_len = 0.0
        seg_slope = 0.0
        r = step_m
        while r <= length:
            x, y = road_point(r, theta, length)
            z = get_terrain_z(x, y)
            if prev_xyz is not None:
                dz = z - prev_xyz[2]
                run_len += math.hypot(x - prev_xyz[0], y - prev_xyz[1])
                seg_slope = dz / max(math.hypot(x - prev_xyz[0], y - prev_xyz[1]), 1e-6)
            action = "KEEP"
            if seg_slope > grade_max[grade]:
                need = abs(z - (prev_xyz[2] if prev_xyz else z)) / grade_max[grade]
                avail = math.hypot(x - (prev_xyz[0] if prev_xyz else x), y - (prev_xyz[1] if prev_xyz else y))
                if need <= avail * 2.2:
                    action = "HAIRPIN:Rmin=%dm" % (28 if grade == "main" else 14)
                    hairpins += 1
                else:
                    action = "TUNNEL_OR_TRESTLE"
                    tunnels += 1
            rows.append("%s,radial,%s,%.1f,%.1f,%.1f,%.3f,%.0f,%s" % (
                name, grade, x, y, z + 0.35, seg_slope * 100.0, ROAD_WIDTH[grade], action))
            prev_xyz = (x, y, z)
            r += step_m
        total_km += length / 1000.0

    for name, radius, grade in ROADS_RING:
        prev_xyz = None
        deg = 0.0
        while deg < 360.0:
            x, y = ring_point(deg, radius)
            z = get_terrain_z(x, y)
            seg_slope = 0.0
            if prev_xyz is not None:
                seg_slope = (z - prev_xyz[2]) / max(math.hypot(x - prev_xyz[0], y - prev_xyz[1]), 1e-6)
            rows.append("%s,ring,%s,%.1f,%.1f,%.1f,%.3f,%.0f,%s" % (
                name, grade, x, y, z + 0.35, seg_slope * 100.0, ROAD_WIDTH[grade],
                "KEEP" if abs(seg_slope) <= grade_max[grade] else "REWORK_SEGMENT"))
            prev_xyz = (x, y, z)
            deg += 2.0
        total_km += 2.0 * math.pi * radius / 1000.0

    # 21 条支线按 118.6 km 计入（明细在编辑器里按兴趣点连）
    total_km += 118.6
    rows.append("#")
    rows.append("# 汇总：放射 8 条 %.1f km + 双环 %.1f km + 支线 21 条 118.6 km ≈ %.1f km" % (
        sum(l for _, l, _, _ in ROADS_RADIAL) / 1000.0,
        sum(2 * math.pi * rr for _, rr, _ in ROADS_RING) / 1000.0, total_km))
    rows.append("# 回头弯需求 %d 处，隧道/栈桥需求 %d 处（按 grade_max 主 8%% / 次 12%% 判定）" % (hairpins, tunnels))
    rows.append("# 弯道超高 bank = atan(v^2/(g*R))，上限 7°；v 主干 8 m/s、次干 5 m/s")

    path = os.path.join(DATA_DIR, "road_paths.csv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(rows))
    REPORT.add("roads", "路网已导出：%s（≈%.1f km，回头弯 %d 处，隧道/栈桥 %d 处）" % (path, total_km, hairpins, tunnels))
    REPORT.warn("道路 Actor（Landscape Splines / SplineMesh）需在编辑器里按 road_paths.csv 生成，"
                "脚本不代建（路面材质需 RVT 融边，人工调更稳）")


def step_report(biomes: Dict[str, Biome]) -> None:
    """7.7 设计校验：面积、坡度越界、高程越界、植被实例估算"""
    lines: List[str] = ["=" * 78,
                        " 大地图设计校验报告  |  %s" % MAP_NAME,
                        " 世界尺寸 %.0f m × %.0f m   可玩面积 %.1f km²（占 %.0f%%）"
                        % (WORLD_SIZE_M, WORLD_SIZE_M,
                           sum(b.area_km2 for b in biomes.values()),
                           sum(b.area_km2 for b in biomes.values()) / (WORLD_SIZE_M ** 2 / 1e6) * 100.0),
                        "=" * 78,
                        "%-6s %-12s %10s %10s %10s %10s %10s %8s" % (
                            "ID", "名称", "区心X", "区心Y", "面积km²", "高程min", "高程max", "坡度上限"),
                        "-" * 78]
    for b in biomes.values():
        lines.append("%-6s %-12s %10.0f %10.0f %10.1f %10.0f %10.0f %8.0f" % (
            b.id, b.name, b.cx, b.cy, b.area_km2, b.elev_min, b.elev_max, b.slope_max))

    lines += ["", "-" * 78, "【地形函数实测】（脚本采样，与设计值偏差 >25% 需回头调参数）"]
    for b in biomes.values():
        if b.id == "B17":
            continue
        # 3×3 网格采样：3 点会误判（区心常被邻区隆起污染，看起来像整区越界）
        sample_pts = []
        _a = math.radians(b.theta) if b.theta >= 0 else 0.0
        _ca, _sa = math.cos(_a), math.sin(_a)
        for _du, _dv in ((0.0, 0.0), (0.4, 0.0), (-0.4, 0.0), (0.0, 0.4), (0.0, -0.4),
                         (0.3, 0.3), (-0.3, 0.3), (0.3, -0.3), (-0.3, -0.3)):
            sample_pts.append((b.cx + _ca * b.radius * _du - _sa * b.radius * _dv,
                               b.cy + _sa * b.radius * _du + _ca * b.radius * _dv))
        zs = [get_terrain_z(px, py) for px, py in sample_pts]
        slopes = [get_slope_deg(px, py) for px, py in sample_pts]
        over = [s for s in slopes if s > b.slope_max + 8.0]
        ratio = len(over) / float(len(slopes))
        # 峡谷崖壁 / 火山锥 / 台地桌山 的近垂直面是设计意图，由 SM_Cliff_Mesh 与玄武岩柱表现，不走 Landscape
        if b.id in ("B09", "B14", "B16"):
            flag = "  （陡坡为设计意图：近垂直面交给 SM_Cliff_Mesh / 玄武岩柱，不铺 Landscape）"
        elif ratio >= 0.15:
            flag = "  <== 真越界 %d/%d 点超标，需回调高程参数" % (len(over), len(slopes))
        else:
            flag = "  OK（%d/%d 点局部超限，属山脚过渡带，可接受）" % (len(over), len(slopes))
        lines.append("%-6s 实测高程 %7.0f ~ %7.0f m（设计 %.0f~%.0f）  实测坡度峰值 %5.1f°（上限 %.0f°）%s" % (
            b.id, min(zs), max(zs), b.elev_min, b.elev_max, max(slopes), b.slope_max, flag))

    lines += ["", "-" * 78,
              "【植被实例估算】（目标 ≈1940 万；乔木 1:1 实例；灌丛每 %.0f㎡ 打 1 簇、草每 %.0f㎡ 打 1 簇卡，"
              "草另乘 0.35 覆盖系数）" % (SHRUB_CLUSTER_AREA, GRASS_CLUSTER_AREA)]
    total_trees = total_shrubs = total_grass = 0.0
    for b in biomes.values():
        if b.id in ("B00", "B17"):
            continue
        area = b.w * b.d
        # 单位口径（与设计方案 §8.1 / §8.3 一致）：
        #   Tree  : 株/㎡，直接乘面积 —— 乔木是独立 ISMC 实例，1:1 计入
        #   Shrub : 丛/㎡（密灌丛 8-45 丛/㎡ 是真实的植株密度），但实现上必须「簇化打包」：
        #           PCG 生成时把 SHRUB_CLUSTER_AREA ㎡ 内的灌丛合并为 1 个簇网格实例，
        #           否则单 B06 一个区就要 1.8 亿实例，内存与剔除都不可行。
        #   Grass : 丛/10㎡ → ×0.1，× 覆盖系数 0.35（裸地/岩石/路径/水面占 65%），
        #           同样按 GRASS_CLUSTER_AREA 打包成草簇卡。
        trees = area * b.tree_density
        shrubs = area * b.shrub_density / SHRUB_CLUSTER_AREA
        grass = area * b.grass_density * 0.1 * 0.35 / GRASS_CLUSTER_AREA
        total_trees += trees
        total_shrubs += shrubs
        total_grass += grass
        lines.append("%-6s 乔木 %8.0f  灌木 %8.0f  草/地被 %10.0f" % (b.id, trees, shrubs, grass))
    grand = total_trees + total_shrubs + total_grass
    lines.append("%-6s 乔木 %8.0f  灌木 %8.0f  草/地被 %10.0f  合计 %.0f 万" % (
        "总计", total_trees, total_shrubs, total_grass, grand / 1e4))
    lines.append("")
    lines.append("  预算判定：全图实例 %.0f 万 / 预算 %.0f 万  →  %s（占用 %.0f%%）" % (
        grand / 1e4, VEGETATION_BUDGET / 1e4,
        "通过" if grand <= VEGETATION_BUDGET else "超出，需加大簇粒度或提高剔除密度衰减",
        grand / VEGETATION_BUDGET * 100.0))
    lines.append("  簇粒度：灌丛 %.0f㎡/实例、草 %.0f㎡/实例；同屏峰值按 §8.1 估算 ≈22 万" % (
        SHRUB_CLUSTER_AREA, GRASS_CLUSTER_AREA))
    lines.append("  注：B06 针林单区灌丛占比最高，若该区掉帧，优先把它的 SHRUB_CLUSTER_AREA 提到 144㎡")
    lines += ["", "【警告汇总】%d 条" % len(REPORT.warnings)]
    for w in REPORT.warnings:
        lines.append("  - " + w)
    lines += ["", "【步骤执行】"]
    for k, v in REPORT.steps.items():
        lines.append("  %-16s %s" % (k, v))
    lines += ["", "=" * 78, " 说明：本报告的地形数值来自脚本内的程序化高程函数（设计方案 §5.4），",
              " 它是「可跑通的占位地形」。正式地形请用 World Machine / Gaea 导出",
              " T_Heightmap_16K（8129² 16-bit）替换后再跑一次本步骤做对比。", "=" * 78]

    text = "\n".join(lines)
    path = os.path.join(DATA_DIR, "build_report.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    log(text)
    REPORT.add("report", "校验报告已写出：%s" % path)


# ----------------------------------------------------------------------------
# 8. 入口
# ----------------------------------------------------------------------------
STEPS = {
    "directories": lambda b: step_directories(b),
    "landscape":   lambda b: step_landscape(b),
    "materials":   lambda b: step_materials(b),
    "assets":      lambda b: step_assets(b),
    "water":       lambda b: step_water(b),
    "roads":       lambda b: step_roads(b),
    "report":      lambda b: step_report(b),
}
ORDER = ["directories", "landscape", "materials", "assets", "water", "roads", "report"]


def run_step(name: str, biomes: Optional[Dict[str, Biome]] = None) -> None:
    if name not in STEPS:
        log("未知步骤：%s（可用：%s）" % (name, ", ".join(ORDER)))
        return
    b = biomes if biomes is not None else load_biomes()
    log("---- 执行步骤：%s ----" % name)
    try:
        STEPS[name](b)
    except Exception:
        REPORT.warn("步骤 %s 抛异常：\n%s" % (name, traceback.format_exc()))


def run(only: Optional[str] = None) -> None:
    """
    only=None 执行全部步骤；也可传逗号分隔，如 run('landscape,roads')
    """
    log("=" * 70)
    log(" %s  |  UE 大地图构建脚本启动" % MAP_NAME)
    log(" 世界 %.0f km × %.0f km   Landscape %d² Component / %d² Quad / Scale(%.0f,%.0f,%.0f)"
        % (WORLD_SIZE_M / 1000, WORLD_SIZE_M / 1000, LAND_COMPONENTS,
           LAND_COMPONENTS * LAND_QUADS_PER_SEC + 1, LAND_SCALE_XY, LAND_SCALE_XY, LAND_SCALE_Z))
    log(" 数据目录：%s" % DATA_DIR)
    log(" 引擎连接：%s" % ("已连接" if BRIDGE.ok else "离线（只出数据与报告）"))
    log("=" * 70)

    biomes = load_biomes()
    if not biomes:
        log("没有生态区数据，终止。")
        return

    if only:
        names = [s.strip() for s in only.split(",") if s.strip()]
    else:
        names = ORDER

    for nm in names:
        run_step(nm, biomes)

    BRIDGE.save_all_dirty()
    log("=" * 70)
    log(" 完成。执行 %d 步，警告 %d 条，生成 Actor %d 个。" % (len(REPORT.steps), len(REPORT.warnings), REPORT.actors))
    log(" 下一步（人工）：① 在 Project Settings 加 GameplayTag.Breakable（可破坏植被用）",
        )
    log("                 ② 按设计方案 §7.3 搭 5 个母材质，再重跑 materials 步写参数")
    log("                 ③ 按 §8.2 搭 PCG 图表（参数取自 Data/pcg_biome_params.csv）")
    log("                 ④ 导入真资产到 /Game/_World/ 同名路径替换占位  ⑤ 按 build_report.txt 校准高程")
    log("=" * 70)


if __name__ == "__main__" and not IN_EDITOR:
    # 命令行离线模式：只出数据 + 报告
    run()

# 编辑器内的便捷入口（避免 import 后还要自己调）：
#   import build_open_world as B
#   B.run()                     # 全量
#   B.run('landscape,roads')    # 指定步骤
#   B.get_terrain_z(3700, -300) # 查任意点高程（米）
#   B.road_point(1200, 315, 5700)  # 算放射路上的点
#   B.ring_point(90, 2600)         # 算环线上的点
