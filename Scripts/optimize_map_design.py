# -*- coding: utf-8 -*-
"""Apply the v2 organic watershed layout while preserving the existing asset IDs.

This is intentionally data-first: artists can rerun it after changing the layout
without hand-editing the 39 region records in terrain_config.json.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "Config" / "terrain_config.json"


def region_updates():
    # Occurrences are consumed in the same order as the current config.
    return {
        "B11": [((0, 0), (16384, 16384), 11585)],
        "B01": [((0, 0), (4700, 4700), 3320)],
        "B00": [((0, 0), (1800, 1800), 1272)],
        "B05": [
            ((5350, -5350), (4700, 4700), 3320),
            ((5100, -4100), (1900, 1700), 1300),
            ((6800, -6100), (1700, 1500), 1120),
            ((6000, -5350), (1350, 1200), 900),
            ((7350, -6900), (1150, 1050), 780),
            ((7350, -3850), (1050, 950), 720),
        ],
        "B15": [((4500, -6550), (1500, 1350), 980), ((6900, -4350), (1250, 1150), 840)],
        "B06": [((3950, -3000), (2100, 1900), 1450)],
        "B16": [
            ((-5350, -5250), (4500, 4200), 3100),
            ((-7550, -3900), (1150, 1000), 780),
        ],
        "B14": [((-4100, -4300), (1650, 1550), 1180), ((-6600, -6200), (1450, 1350), 1020), ((-5600, -5350), (1150, 1100), 820)],
        "B09": [((-4250, -5900), (1850, 1500), 1220), ((-7000, -4250), (1450, 1250), 980), ((-7600, -6550), (1150, 1000), 760)],
        "B13": [((-4950, -3500), (1500, 1350), 980)],
        "B12": [((-6500, -3000), (1450, 1250), 980)],
        "B02": [((5350, 5250), (4700, 4500), 3250)],
        "B07": [((4300, 4050), (1900, 1750), 1320), ((6550, 6100), (1700, 1550), 1160), ((-3800, 6250), (1700, 1450), 1080)],
        "B03": [((5750, 5550), (1550, 1400), 1080)],
        "B08": [((-5200, 5000), (4700, 4300), 3200)],
        "B10": [((-6500, 3900), (1750, 1500), 1200)],
        "B04": [((-4050, 3800), (1250, 1100), 850), ((-6100, 3050), (1150, 950), 760)],
    }


def apply():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    updates = region_updates()
    seen = {}
    rotations = {
        "B05": [18, -24, 8, 32, -12, 22], "B15": [-18, 26], "B06": [24],
        "B16": [-16, 12], "B14": [22, -12, 35], "B09": [34, -25, 18],
        "B13": [-18], "B12": [24], "B02": [10], "B07": [26, -18, 14],
        "B03": [30], "B08": [8], "B10": [-22], "B04": [18, -28],
    }
    for region in cfg["regions"]:
        bid = region["id"]
        i = seen.get(bid, 0)
        values = updates.get(bid, [])
        if i < len(values) and region.get("role", "") != "boundary":
            center, size, radius = values[i]
            region["center"] = list(center)
            region["size"] = list(size)
            region["radius"] = radius
            region["rotationDeg"] = rotations.get(bid, [0] * len(values))[i]
            region["blendMeters"] = 420 if bid not in {"B00", "B01", "B08", "B11"} else 300
        seen[bid] = i + 1

    cfg["version"] = 2
    cfg["title"] = "OpenWorld_16K_CentralCapital 有机流域优化方案"
    cfg["world"].update({
        "heightMinMeters": -100.0,
        "heightMaxMeters": 1600.0,
        "elevationClampMin": -80.0,
        "elevationClampMax": 1600.0,
        "terrainModel": "organic_watershed_v2",
        "sampleSpacingMeters": 16384.0 / (8129 - 1),
    })
    cfg["rivers"] = [
        {"name": "River_WestSnow", "role": "main", "widthMeters": 72, "valleyWidthMeters": 360, "depthMeters": 12, "waypoints": [[5350,-5350],[4800,-5600],[4100,-5750],[3300,-5600],[2500,-5250],[1600,-4900],[700,-4550],[-200,-4300],[-1100,-3900],[-2000,-3400],[-2900,-2700],[-3600,-1800],[-4050,-700],[-4250,500],[-4300,1700],[-4450,2900],[-4800,3400]], "surfaceMeters": [720,680,630,580,520,460,400,350,300,250,205,165,130,100,75,55,42]},
        {"name": "River_NorthSnow", "role": "main", "widthMeters": 68, "valleyWidthMeters": 340, "depthMeters": 11, "waypoints": [[5350,-5350],[5100,-4700],[4800,-4000],[4500,-3250],[4700,-2400],[5000,-1500],[4850,-600],[4400,300],[3800,950],[3150,1350],[2500,1500],[1950,1250],[1550,800],[1400,250],[1500,-350],[1200,-950],[700,-1350],[0,-1450],[-700,-1200],[-1200,-650],[-1500,400],[-2100,1300],[-2700,2200],[-3300,3000],[-3900,3500]], "surfaceMeters": [720,680,630,575,520,465,410,355,305,265,230,205,185,168,150,138,126,114,102,90,80,70,61,53,42]},
        {"name": "Tributary_North", "role": "irrigation", "widthMeters": 28, "valleyWidthMeters": 150, "depthMeters": 5, "waypoints": [[3000,-1500],[2650,-900],[2250,-250],[1900,300],[1550,800]], "surfaceMeters": [285,255,225,202,185]},
        {"name": "Tributary_West", "role": "seasonal", "widthMeters": 26, "valleyWidthMeters": 140, "depthMeters": 4.5, "waypoints": [[-1650,-1850],[-2050,-2150],[-2500,-2450],[-2900,-2700]], "surfaceMeters": [260,240,220,205]},
    ]
    cfg["lakes"] = [
        {"name": "千岛湖", "center": [-5050, 5000], "radius": [2450, 2150], "surfaceMeters": 42, "depthMeters": 68},
        {"name": "黑松镜湖", "center": [3900, -3150], "radius": [310, 240], "surfaceMeters": 238, "depthMeters": 16},
        {"name": "火山口湖", "center": [-6500, -6100], "radius": [360, 320], "surfaceMeters": 690, "depthMeters": 38},
    ]
    cfg["terrainFeaturesV2"] = {
        "baseElevationMeters": 94,
        "edgeRiseStartMeters": 7200,
        "edgeRiseMeters": 520,
        "peaks": [
            {"name":"霜牙主峰","center":[6600,-6200],"height":930,"sigma":[820,650],"rotationDeg":-20},
            {"name":"霜牙中峰","center":[5750,-5200],"height":720,"sigma":[980,620],"rotationDeg":24},
            {"name":"霜牙东峰","center":[7150,-4100],"height":610,"sigma":[760,520],"rotationDeg":-8},
            {"name":"针林山麓","center":[4300,-3300],"height":250,"sigma":[1250,900],"rotationDeg":25},
            {"name":"赤烬主火山","center":[-6200,-5850],"height":760,"sigma":[760,720],"rotationDeg":0},
            {"name":"赤烬副火山","center":[-4300,-4300],"height":480,"sigma":[720,640],"rotationDeg":18},
            {"name":"红岩桌山","center":[-5700,-3400],"height":260,"sigma":[1350,780],"rotationDeg":-12},
            {"name":"翠河丘陵","center":[5600,5300],"height":120,"sigma":[1500,1100],"rotationDeg":28}
        ],
        "depressions": [
            {"name":"赤峡主谷","center":[-4300,-5200],"height":-190,"sigma":[1250,420],"rotationDeg":30},
            {"name":"千岛湖盆","center":[-5050,5000],"height":-72,"sigma":[2850,2500],"rotationDeg":5}
        ]
    }
    cfg["climateV2"] = {"temperatureMinC":-24,"temperatureMaxC":38,"seaLevelBaseC":21.5,"northCoolingC":7.0,"eastWarmingC":1.5,"lapseRateCPerMeter":-0.0062,"moistureEastGain":0.18,"moistureSouthGain":0.10,"riverMoistureGain":0.30,"lakeMoistureGain":0.34}
    cfg["roads"] = [
        {"name":"Royal_Northwest","type":"main","widthMeters":8,"waypoints":[[0,0],[700,-500],[1450,-850],[2200,-1200],[2800,-1650],[3300,-2200]]},
        {"name":"Royal_Northeast","type":"main","widthMeters":8,"waypoints":[[0,0],[900,700],[1850,1350],[2850,2100],[3900,3150],[5050,4300]]},
        {"name":"Royal_Southeast","type":"main","widthMeters":8,"waypoints":[[0,0],[-850,800],[-1750,1500],[-2500,2200],[-3000,3000],[-3200,3500]]},
        {"name":"Royal_Southwest","type":"main","widthMeters":8,"waypoints":[[0,0],[-700,-550],[-1450,-950],[-2200,-1350],[-2850,-1750],[-3450,-2000],[-3900,-2200]]},
        {"name":"Greenbelt_Loop","type":"secondary","widthMeters":5.5,"closed":True,"waypoints":[[2600,0],[2200,1700],[900,2600],[-900,2600],[-2300,1500],[-2700,0],[-2200,-1700],[-700,-2700],[1100,-2500],[2350,-1300],[2600,0]]},
        {"name":"Lake_North_Shore","type":"secondary","widthMeters":5,"waypoints":[[-3000,3000],[-2650,3800],[-2600,4700],[-2850,5600],[-3350,6400]]},
        {"name":"Ashland_Scenic","type":"secondary","widthMeters":5,"waypoints":[[-3000,-2300],[-3400,-2600],[-3700,-2900],[-4000,-3200]]}
    ]
    cfg["design"] = {
        "coordinate": "X 向北、Y 向东；图像上=北、左=西；中心王城为安全起点",
        "layoutVersion": "organic_watershed_v2",
        "principles": [
            "保留中央王城、四大生态主题和西北雪源汇入东南湖盆的总体风格",
            "矩形象限只作为内容管理范围，地形通过椭圆权重和过渡带自然融合",
            "山脉沿西北—中央北缘连续展开，西南为火山与红岩台地，东南为湖盆与湿地",
            "主河绕开王城核心广场，河岸距城心约 1.0–1.5 km，保留桥梁、码头和农田灌溉玩法",
            "河床按单一最近样条切割，避免节点处重复下切和不合理凹坑",
        ],
        "center": {"capital": [0, 0], "capitalSize": 1800, "farmlandRingSize": 4700, "riverClearRadius": 1050},
        "quadrants": {
            "northwest": {"center": [5200, -5200], "base": "B05", "contains": ["B05", "B15", "B06"], "role": "雪山源区与针林山麓"},
            "southwest": {"center": [-5200, -5200], "base": "B16", "contains": ["B14", "B09", "B13", "B12"], "role": "火山、台地与峡谷雨影区"},
            "northeast": {"center": [5200, 5200], "base": "B02", "contains": ["B07", "B03"], "role": "草甸、丘陵与雨林过渡区"},
            "southeast": {"center": [-5200, 5000], "base": "B08", "contains": ["B07", "B10", "B04"], "role": "湖盆、沼泽与河谷湿地"},
        },
        "optimization": {
            "transitionMeters": [300, 520],
            "riverDesign": "main channel depth 10–16m; tributary depth 5–9m; monotonic downstream bed profile",
            "temperature": "latitude + elevation lapse + moisture + volcanic heat anomaly",
            "moisture": "east/southeast rainfall gradient + river/lake distance + lowland accumulation - rain shadow",
            "height": "multi-scale fbm base + chained mountain gaussians + volcanic cones + lake basins + nearest-river incision",
        },
        "layers": [
            {"layer": 1, "name": "草坪基底", "terrain": "B11", "note": "全图连续草原底盘，不作为可见硬边界"},
            {"layer": 2, "name": "自然流域与生态过渡", "note": "椭圆区域权重、300–520m 过渡带，避免方块拼接"},
            {"layer": 3, "name": "山川河流", "rivers": ["River_WestSnow", "River_NorthSnow", "Tributary_North", "Tributary_West"], "note": "两条主河同源，绕行王城外围后进入湖盆，支流止于远郊"},
        ],
    }
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"optimized {CONFIG}")


if __name__ == "__main__":
    apply()
