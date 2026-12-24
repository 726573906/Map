# -*- coding: utf-8 -*-
"""Apply the v2 organic watershed layout while preserving the existing asset IDs.

This is intentionally data-first: artists can rerun it after changing the layout
without hand-editing the 39 region records in terrain_config.json.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "Config" / "terrain_config.json"

def _shore_points(center, radius, rotation_deg, count, warp=0.0, phase=0.0):
    """Create a deterministic closed shoreline polygon for UE spline authoring."""
    cx, cy = center
    rx, ry = radius
    rot = math.radians(rotation_deg)
    points = []
    for i in range(count):
        t = 2.0 * math.pi * i / count
        wobble = 1.0 + warp * (0.58 * math.sin(3.0 * t + phase) + 0.32 * math.sin(5.0 * t - phase))
        ex, ey = rx * wobble * math.cos(t), ry * wobble * math.sin(t)
        x = cx + ex * math.cos(rot) - ey * math.sin(rot)
        y = cy + ex * math.sin(rot) + ey * math.cos(rot)
        points.append([round(x, 2), round(y, 2)])
    return points


def _shore_type(water_name, index, count, island_biome=""):
    if island_biome == "B10":
        return "reed_mudflat"
    if island_biome == "B07":
        return "rainforest_rock"
    if island_biome == "B13":
        return "limestone_rock"
    if island_biome == "B04":
        return "shallow_gravel"
    angle = 2.0 * math.pi * index / max(1, count)
    if water_name == "千岛湖":
        if math.sin(angle) > 0.55:
            return "harbor_cove"
        if math.cos(angle) < -0.45:
            return "wetland_mudflat"
        if math.cos(angle) > 0.55:
            return "cliff_rock"
        if math.sin(angle) < -0.55:
            return "outlet_rock"
        return "shallow_gravel"
    if water_name == "火山口湖":
        return "basalt_rock"
    return "granite_shore"


def build_shoreline_design(lakes):
    water_boundaries = []
    island_boundaries = []
    depth_profiles = []
    for lake in lakes:
        count = 64 if lake["name"] == "千岛湖" else 40
        points = _shore_points(lake["center"], lake["radius"], lake["rotationDeg"], count, lake.get("shoreWarp", 0.0), 0.37)
        water_boundaries.append({
            "waterId": lake["name"], "waterName": lake["name"], "closed": True,
            "shoreBufferMeters": 24 if lake["name"] == "千岛湖" else 16,
            "points": [{"seq": i, "x": p[0], "y": p[1], "shoreType": _shore_type(lake["name"], i, count)} for i, p in enumerate(points)],
            "notes": "闭合岸线；进入 UE 后直接转换为 WaterBody/约束 Landscape spline。"
        })
        max_depth = lake["depthMeters"]
        distances = [0, max(4, lake["radius"][0] * .015), max(12, lake["radius"][0] * .05), max(30, lake["radius"][0] * .16), max(80, lake["radius"][0] * .42), max(140, lake["radius"][0] * .78)]
        depth_ratios = [0.0, .03, .12, .34, .72, 1.0]
        depth_profiles.append({"waterId": lake["name"], "surfaceMeters": lake["surfaceMeters"], "profile": [{"seq": i, "distanceFromShoreMeters": round(d, 1), "depthMeters": round(max_depth * r, 2), "slopeClass": "flat" if i < 2 else "shelf" if i < 4 else "deepening"} for i, (d, r) in enumerate(zip(distances, depth_ratios))]})
        for island in lake.get("islands", []):
            icount = 24 if max(island["radius"]) >= 200 else 20
            ipoints = _shore_points(island["center"], island["radius"], island["rotationDeg"], icount, min(.12, lake.get("shoreWarp", 0.0) * 1.5), 0.19)
            island_boundaries.append({
                "lakeId": lake["name"], "islandId": island["name"], "islandName": island["name"], "closed": True,
                "shoreBufferMeters": island.get("shoreMeters", 1.5), "heightMeters": island.get("heightMeters", 12), "biomeId": island.get("biomeId", "B04"),
                "points": [{"seq": i, "x": p[0], "y": p[1], "shoreType": _shore_type(lake["name"], i, icount, island.get("biomeId", ""))} for i, p in enumerate(ipoints)],
                "notes": "闭合岛屿岸线；登陆点和浅滩由 shoreType 与高度字段控制。"
            })
    return {"version": 1, "waterBoundaries": water_boundaries, "islandBoundaries": island_boundaries, "depthProfiles": depth_profiles, "notes": "正式水体几何设计；不再依赖椭圆参数直接生成最终岸线。"}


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

    cfg["version"] = 3
    cfg["title"] = "OpenWorld_16K_CentralCapital 有机流域与中尺度游玩优化方案"
    cfg["world"].update({
        "heightMinMeters": -100.0,
        "heightMaxMeters": 1600.0,
        "elevationClampMin": -80.0,
        "elevationClampMax": 1600.0,
        "terrainModel": "organic_watershed_v3",
        "sampleSpacingMeters": 16384.0 / (8129 - 1),
    })
    cfg["rivers"] = [
        {"name": "River_WestSnow", "role": "main", "widthMeters": 72, "valleyWidthMeters": 360, "depthMeters": 12, "waypoints": [[5350,-5350],[4800,-5600],[4100,-5750],[3300,-5600],[2500,-5250],[1600,-4900],[700,-4550],[-200,-4300],[-1100,-3900],[-2000,-3400],[-2900,-2700],[-3600,-1800],[-4050,-700],[-4250,500],[-4300,1700],[-4450,2900],[-4800,3400]], "surfaceMeters": [720,680,630,580,520,460,400,350,300,250,205,165,130,100,75,55,42]},
        {"name": "River_NorthSnow", "role": "main", "widthMeters": 68, "valleyWidthMeters": 340, "depthMeters": 11, "waypoints": [[5350,-5350],[5100,-4700],[4800,-4000],[4500,-3250],[4700,-2400],[5000,-1500],[4850,-600],[4400,300],[3800,950],[3150,1350],[2500,1500],[1950,1250],[1550,800],[1400,250],[1500,-350],[1200,-950],[700,-1350],[0,-1450],[-700,-1200],[-1200,-650],[-1500,400],[-2100,1300],[-2700,2200],[-3300,3000],[-3900,3500]], "surfaceMeters": [720,680,630,575,520,465,410,355,305,265,230,205,185,168,150,138,126,114,102,90,80,70,61,53,42]},
        {"name": "Tributary_North", "role": "irrigation", "widthMeters": 28, "valleyWidthMeters": 150, "depthMeters": 5, "waypoints": [[3000,-1500],[2650,-900],[2250,-250],[1900,300],[1550,800]], "surfaceMeters": [285,255,225,202,185]},
        {"name": "Tributary_West", "role": "seasonal", "widthMeters": 26, "valleyWidthMeters": 140, "depthMeters": 4.5, "waypoints": [[-1650,-1850],[-2050,-2150],[-2500,-2450],[-2900,-2700]], "surfaceMeters": [260,240,220,205]},
        {"name": "Lake_East_Outlet", "role": "outlet", "widthMeters": 34, "valleyWidthMeters": 190, "depthMeters": 6, "waypoints": [[-4930,6900],[-4750,7250],[-4400,7550],[-3900,7800]], "surfaceMeters": [42,39,36,33]},
    ]
    cfg["lakes"] = [
        {"name": "千岛湖", "center": [-5050, 5000], "radius": [2450, 2150], "surfaceMeters": 42, "depthMeters": 68, "rotationDeg": 5, "shoreWarp": 0.055,
         "lobes": [
             {"name":"北湾","center":[-4500,6250],"radius":[850,520],"rotationDeg":-18},
             {"name":"西南湿地湾","center":[-6500,4050],"radius":[620,760],"rotationDeg":22},
             {"name":"东岸狭湾","center":[-3450,5350],"radius":[520,760],"rotationDeg":-12},
         ],
         "islands": [
             {"name":"王冠岛","center":[-4680,5050],"radius":[270,210],"rotationDeg":12,"heightMeters":24,"shoreMeters":2.5,"biomeId":"B04"},
             {"name":"北门岛","center":[-5200,5800],"radius":[230,165],"rotationDeg":-18,"heightMeters":16,"shoreMeters":2.0,"biomeId":"B04"},
             {"name":"芦洲岛","center":[-5700,6200],"radius":[330,190],"rotationDeg":24,"heightMeters":9,"shoreMeters":1.4,"biomeId":"B10"},
             {"name":"长沙洲","center":[-4250,5900],"radius":[380,125],"rotationDeg":-8,"heightMeters":8,"shoreMeters":1.5,"biomeId":"B10"},
             {"name":"东岸瞭望岛","center":[-3650,5050],"radius":[190,245],"rotationDeg":32,"heightMeters":20,"shoreMeters":2.4,"biomeId":"B04"},
             {"name":"西壁岛","center":[-6400,4700],"radius":[205,280],"rotationDeg":-15,"heightMeters":27,"shoreMeters":3.0,"biomeId":"B07"},
             {"name":"柳影岛","center":[-5200,3860],"radius":[280,180],"rotationDeg":10,"heightMeters":11,"shoreMeters":1.6,"biomeId":"B10"},
             {"name":"双石岛","center":[-4470,4200],"radius":[180,140],"rotationDeg":0,"heightMeters":14,"shoreMeters":1.8,"biomeId":"B04"},
             {"name":"雨林岛","center":[-5900,5350],"radius":[210,175],"rotationDeg":-28,"heightMeters":18,"shoreMeters":2.1,"biomeId":"B07"},
             {"name":"南灯岛","center":[-4700,3500],"radius":[165,120],"rotationDeg":18,"heightMeters":13,"shoreMeters":1.8,"biomeId":"B04"},
             {"name":"灰岩岛","center":[-3900,4500],"radius":[145,190],"rotationDeg":-20,"heightMeters":22,"shoreMeters":2.6,"biomeId":"B13"},
             {"name":"浅滩岛","center":[-5550,4550],"radius":[300,105],"rotationDeg":12,"heightMeters":6,"shoreMeters":1.2,"biomeId":"B10"},
             {"name":"湖心神木岛","center":[-5050,5150],"radius":[110,90],"rotationDeg":0,"heightMeters":32,"shoreMeters":3.2,"biomeId":"B07"},
         ]},
        {"name": "黑松镜湖", "center": [3900, -3150], "radius": [310, 240], "surfaceMeters": 238, "depthMeters": 16, "rotationDeg": -12, "shoreWarp": 0.03},
        {"name": "火山口湖", "center": [-6500, -6100], "radius": [360, 320], "surfaceMeters": 690, "depthMeters": 38, "rotationDeg": 8, "shoreWarp": 0.02},
    ]
    cfg["shorelineDesign"] = build_shoreline_design(cfg["lakes"])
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
        ],
        "settlementTerraces": [
            {"name":"王城建成台地","center":[0,0],"radiusMeters":900,"elevationMeters":72,"reliefMeters":1.8,"strength":0.96,"biomeId":"B00"},
            {"name":"西河港河阶","center":[0,-1450],"radiusMeters":260,"elevationMeters":69,"reliefMeters":1.8,"strength":0.92,"biomeId":"B04"},
            {"name":"绿野农庄缓坡台地","center":[1200,900],"radiusMeters":320,"elevationMeters":66,"reliefMeters":2.0,"strength":0.90,"biomeId":"B01"},
            {"name":"黑松营地林缘台地","center":[3300,-2200],"radiusMeters":180,"elevationMeters":205,"reliefMeters":2.5,"strength":0.88,"biomeId":"B06"},
            {"name":"草甸村缓坡台地","center":[4300,3600],"radiusMeters":260,"elevationMeters":165,"reliefMeters":2.5,"strength":0.90,"biomeId":"B02"},
            {"name":"北湖港避风台地","center":[-2900,3000],"radiusMeters":390,"elevationMeters":49,"reliefMeters":2.5,"strength":0.96,"biomeId":"B04"},
            {"name":"沼泽村泥炭岛","center":[-6100,3900],"radiusMeters":280,"elevationMeters":47,"reliefMeters":2.0,"strength":0.98,"biomeId":"B10"},
            {"name":"高山避难所背风台地","center":[5000,-4500],"radiusMeters":190,"elevationMeters":606,"reliefMeters":3.5,"strength":0.94,"biomeId":"B15"},
            {"name":"灰烬哨站台地","center":[-3900,-2200],"radiusMeters":220,"elevationMeters":118,"reliefMeters":3.0,"strength":0.88,"biomeId":"B13"},
        ]
    }
    cfg["terrainGates"] = [
        {"id":"GATE_Center_NW","name":"黑松山麓门","type":"foothill_pass","center":[2600,-1700],"widthMeters":260,"region":"center,northwest","notes":"农田缓坡收窄为针林河谷"},
        {"id":"GATE_Center_NE","name":"风车岭门","type":"meadow_gate","center":[3100,2500],"widthMeters":320,"region":"center,northeast","notes":"农田进入翠河草甸"},
        {"id":"GATE_Center_SW","name":"红岩门","type":"redrock_gate","center":[-3000,-2050],"widthMeters":260,"region":"center,southwest","notes":"绿环转入火山台地"},
        {"id":"GATE_Center_SE","name":"北湖港门","type":"lake_cove_gate","center":[-2750,3000],"widthMeters":260,"region":"center,southeast","notes":"王城贸易道进入避风港台地"},
        {"id":"GATE_NW_MirrorLake","name":"黑松镜湖门","type":"lake_valley_gate","center":[3900,-3150],"widthMeters":200,"region":"northwest","notes":"旧桥与镜湖第一次完整显现"},
        {"id":"GATE_NW_WindPass","name":"风啸垭口","type":"mountain_saddle","center":[4550,-4200],"widthMeters":160,"region":"northwest","notes":"林线通向冰斗和避难所"},
        {"id":"GATE_NE_Rainforest","name":"雨林石门","type":"forest_gate","center":[6100,5200],"widthMeters":180,"region":"northeast","notes":"草甸收束为冠林"},
        {"id":"GATE_SW_Canyon","name":"赤峡入口","type":"canyon_mouth","center":[-4250,-2750],"widthMeters":220,"region":"southwest","notes":"红岩台地进入峡谷环"},
        {"id":"GATE_SE_Reed","name":"西南芦苇门","type":"wetland_gate","center":[-5650,3350],"widthMeters":220,"region":"southeast","notes":"河谷湿地进入沼泽村"},
        {"id":"GATE_SE_Outlet","name":"东岸溢流门","type":"outlet_gate","center":[-4750,7250],"widthMeters":150,"region":"southeast","notes":"湖盆进入出水瀑布和东部深谷"}
    ]
    cfg["bridgeTunnelSites"] = [
        {"id":"SITE_B01","name":"西王桥","road":"Greenbelt_Loop","type":"bridge","center":[700,-1350],"widthMeters":32,"lengthMeters":32,"assetKey":"SM_Road_Bridge_Stone_32m","notes":"主河稳定河段跨越"},
        {"id":"SITE_B02","name":"北部灌渠桥","road":"Greenbelt_Loop","type":"bridge","center":[1900,300],"widthMeters":24,"lengthMeters":24,"assetKey":"SM_Road_Bridge_Wood_24m","notes":"农田支渠与绿环交叉"},
        {"id":"SITE_B03","name":"镜湖旧桥","road":"Alpine_Pass","type":"bridge","center":[3650,-2700],"widthMeters":24,"lengthMeters":24,"assetKey":"SM_Road_Bridge_Wood_24m","notes":"黑松营地到镜湖的河谷桥"},
        {"id":"SITE_B04","name":"风啸垭口短隧","road":"Alpine_Pass","type":"tunnel","center":[4550,-4200],"widthMeters":4,"lengthMeters":80,"assetKey":"SM_Road_Tunnel_Mouth","notes":"避开林线岩脊，不直切主峰"},
        {"id":"SITE_B05","name":"赤峡天然桥","road":"Canyon_Rim_Loop","type":"rock_bridge","center":[-4700,-3900],"widthMeters":18,"lengthMeters":55,"assetKey":"SM_Rock_Arch_Large","notes":"峡谷环核心构图"},
        {"id":"SITE_B06","name":"灰烬栈桥","road":"Ashland_Scenic","type":"trestle","center":[-5050,-4100],"widthMeters":5,"lengthMeters":70,"assetKey":"SM_Road_Trestle_20m","notes":"跨越火山冲沟"},
        {"id":"SITE_B07","name":"湿地短桥","road":"Lake_Wetland_Link","type":"boardwalk","center":[-5050,3000],"widthMeters":4,"lengthMeters":40,"assetKey":"SM_Road_Boardwalk_8m","notes":"泥炭地与浅水分汊"},
        {"id":"SITE_B08","name":"东岸瀑布栈桥","road":"Lake_East_Cliff","type":"trestle","center":[-4750,7250],"widthMeters":3,"lengthMeters":36,"assetKey":"SM_Road_Trestle_20m","notes":"出水口旁的断崖过渡"}
    ]
    # 山地道路的静态土方处置表。这里不包含运行时逻辑，只为 UE spline
    # 搭建提供“保留、切坡、隧道、栈桥、挡墙”的明确区段边界。
    cfg["roadEarthwork"] = [
        {"id":"EARTH_RNW_01","road":"Royal_Northwest","start":[3150,-2035],"end":[3300,-2200],"method":"short_tunnel_retaining","constructionClass":"main_pass","maxCutMeters":36,"assetKeys":["SM_Road_Tunnel_Mouth","SM_RetainingWall_Short"],"notes":"黑松营地前岩脊，主路不继续压低路基；洞口两侧用短挡墙收口"},
        {"id":"EARTH_ALP_01","road":"Alpine_Pass","start":[4150,-3450],"end":[4550,-4200],"method":"switchback_tunnel","constructionClass":"mountain_trail","maxCutMeters":211,"assetKeys":["SM_Road_Tunnel_Mouth","SM_RetainingWall_Short","SM_RetainingWall_Long"],"notes":"沿等高线增加回头弯；风啸垭口保留80m短隧，禁止直切主峰"},
        {"id":"EARTH_ASH_01","road":"Ashland_Scenic","start":[-4250,-2750],"end":[-6400,-5750],"method":"volcanic_switchback_tunnel","constructionClass":"scenic_secondary","maxCutMeters":322,"assetKeys":["SM_Road_Tunnel_Mouth","SM_Road_Trestle_20m","SM_RetainingWall_Long","SM_Volcanic_Ash_Bank"],"notes":"火山锥体采用三段盘山路、局部短隧和冲沟栈桥；不得用单一长填方跨越火山坡"},
        {"id":"EARTH_CANYON_01","road":"Canyon_Rim_Loop","start":[-5000,-3000],"end":[-3900,-2200],"method":"lower_contour_switchback","constructionClass":"canyon_trail","maxCutMeters":375,"assetKeys":["SM_Road_Trestle_20m","SM_RetainingWall_Long","SM_RedRock_LayeredWall"],"notes":"回环返程改走低位等高线并分段下切；赤峡天然桥只承担核心观景跨越，不承担整段高差"}
    ]
    cfg["tertiaryDrainage"] = [
        {"id":"DRAIN_C01","name":"王城北灌渠","role":"irrigation","widthMeters":8,"depthMeters":1.2,"waypoints":[[3000,-1500],[2600,-800],[2100,0],[1550,800]]},
        {"id":"DRAIN_C02","name":"南门田间渠","role":"farm_ditch","widthMeters":4,"depthMeters":0.8,"waypoints":[[1550,800],[1000,1200],[500,1450],[0,1600]]},
        {"id":"DRAIN_NW01","name":"霜牙雪融沟","role":"snowmelt","widthMeters":12,"depthMeters":2.5,"waypoints":[[5600,-4700],[5200,-4300],[4700,-3600]]},
        {"id":"DRAIN_NW02","name":"主峰冰斗沟","role":"avalanche_chute","widthMeters":16,"depthMeters":3.0,"waypoints":[[6200,-5600],[5800,-5200],[5200,-4700]]},
        {"id":"DRAIN_NE01","name":"翠河草甸支溪","role":"meadow_creek","widthMeters":8,"depthMeters":1.6,"waypoints":[[4800,5000],[4300,4700],[3900,4300],[3500,3600]]},
        {"id":"DRAIN_NE02","name":"冠林林间溪","role":"rainforest_creek","widthMeters":6,"depthMeters":1.4,"waypoints":[[6500,6500],[6000,6000],[5600,5400]]},
        {"id":"DRAIN_SW01","name":"赤峡干涸冲沟","role":"dry_wash","widthMeters":10,"depthMeters":2.0,"waypoints":[[-5000,-3000],[-4700,-3500],[-4300,-3900]]},
        {"id":"DRAIN_SW02","name":"火山雨洪沟","role":"seasonal_wash","widthMeters":14,"depthMeters":2.5,"waypoints":[[-6000,-5200],[-5600,-5000],[-5200,-4700]]},
        {"id":"DRAIN_SE01","name":"北岸三角洲汊流","role":"lake_delta","widthMeters":14,"depthMeters":1.8,"waypoints":[[-3900,3500],[-4300,4000],[-4700,4450],[-4800,4800]]},
        {"id":"DRAIN_SE02","name":"芦苇湿地水道","role":"marsh_channel","widthMeters":10,"depthMeters":1.5,"waypoints":[[-6100,3900],[-5900,4400],[-5700,4800]]},
        {"id":"DRAIN_SE03","name":"湖东溢流浅槽","role":"outlet_channel","widthMeters":16,"depthMeters":2.2,"waypoints":[[-5000,6500],[-4930,6900],[-4750,7250]]}
    ]
    cfg["terrainTransitionBands"] = [
        {"id":"TRANS_C_NW","name":"农田到黑松林带","from":"B01","to":"B06","widthMeters":520,"spine":[[2200,-1200],[3000,-1900],[3900,-3000]],"notes":"林指沿河谷向中央延伸"},
        {"id":"TRANS_C_NE","name":"农田到翠河草甸带","from":"B01","to":"B02","widthMeters":420,"spine":[[1800,1200],[3000,2500],[4300,3300]],"notes":"水渠和风车岭形成过渡"},
        {"id":"TRANS_C_SW","name":"草原到红岩台地带","from":"B11","to":"B16","widthMeters":480,"spine":[[-1800,-1200],[-3000,-2050],[-4300,-2800]],"notes":"干草与碎石坡先于红岩出现"},
        {"id":"TRANS_C_SE","name":"农田到湖岸湿地带","from":"B01","to":"B04","widthMeters":460,"spine":[[-1800,1500],[-2600,2500],[-2900,3000]],"notes":"湿草、柳树和浅排水沟渐进增加"},
        {"id":"TRANS_NW_TREELINE","name":"黑松林线到永冻苔原带","from":"B06","to":"B15","widthMeters":360,"spine":[[4300,-3500],[4700,-4100],[5200,-4600]],"notes":"短云杉和碎石坡形成带状林线"},
        {"id":"TRANS_NE_RAINFOREST","name":"草甸到雨林林指带","from":"B02","to":"B07","widthMeters":520,"spine":[[4800,4300],[5600,5000],[6200,5700]],"notes":"雨林沿沟谷进入丘陵"},
        {"id":"TRANS_SW_VOLCANIC","name":"红岩到火山碎屑带","from":"B16","to":"B14","widthMeters":420,"spine":[[-4800,-3600],[-5600,-4700],[-6200,-5600]],"notes":"红岩层理逐步转为黑色火山砾"},
        {"id":"TRANS_SE_MARSH","name":"湖岸到幽瘴沼泽带","from":"B08","to":"B10","widthMeters":520,"spine":[[-5700,4300],[-6200,3900],[-6500,3500]],"notes":"芦苇、泥炭岛和黑水沟形成湿地边缘"}
    ]
    cfg["terrainGuidance"] = {
        "resolution": 2048,
        "files": ["T_Slope_2K.png","T_Curvature_2K.png","T_Roughness_2K.png","T_Buildable_2K.png","T_Floodplain_2K.png","T_Geology_2K.png"],
        "slopeBuildableMaxDeg": 12,
        "slopeRoadMaxDeg": 18,
        "shoreBufferMeters": 24,
        "riverBufferMeters": 36,
        "notes": "静态地形建设约束图，不替代高度、湿度和温度控制图。"
    }
    cfg["climateV2"] = {"temperatureMinC":-24,"temperatureMaxC":38,"seaLevelBaseC":21.5,"northCoolingC":7.0,"eastWarmingC":1.5,"lapseRateCPerMeter":-0.0062,"moistureEastGain":0.18,"moistureSouthGain":0.10,"riverMoistureGain":0.30,"lakeMoistureGain":0.34}
    cfg["roads"] = [
        {"name":"Royal_Northwest","type":"main","widthMeters":8,"waypoints":[[0,0],[700,-500],[1450,-850],[2200,-1200],[2800,-1650],[3300,-2200]]},
        {"name":"Royal_Northeast","type":"main","widthMeters":8,"waypoints":[[0,0],[900,700],[1850,1350],[2850,2100],[3900,3150],[5050,4300]]},
        {"name":"Royal_Southeast","type":"main","widthMeters":8,"waypoints":[[0,0],[-850,800],[-1750,1500],[-2400,2200],[-2750,2700],[-2900,3000]]},
        {"name":"Royal_Southwest","type":"main","widthMeters":8,"waypoints":[[0,0],[-700,-550],[-1450,-950],[-2200,-1350],[-2850,-1750],[-3450,-2000],[-3900,-2200]]},
        {"name":"Greenbelt_Loop","type":"secondary","widthMeters":5.5,"closed":True,"waypoints":[[2600,0],[2200,1700],[900,2600],[-900,2600],[-2300,1500],[-2700,0],[-2200,-1700],[-700,-2700],[1100,-2500],[2350,-1300],[2600,0]]},
        {"name":"Lake_North_Shore","type":"secondary","widthMeters":5,"waypoints":[[-2900,3000],[-2670,3700],[-2600,4650],[-2750,5550],[-3100,6250],[-3450,6650]]},
        {"name":"Ashland_Scenic","type":"secondary","widthMeters":5,"waypoints":[[-3000,-2050],[-3500,-2450],[-3900,-2200],[-4250,-2750],[-4550,-3400],[-5050,-4100],[-5550,-4750],[-6100,-5350],[-6400,-5750]]},
        {"name":"Alpine_Pass","type":"trail","widthMeters":3.2,"waypoints":[[3300,-2200],[3650,-2700],[3900,-3150],[4150,-3450],[4400,-3800],[4550,-4200],[4750,-4400],[5000,-4500]]},
        {"name":"Meadow_Loop","type":"secondary","widthMeters":4.8,"closed":True,"waypoints":[[3900,3150],[4300,3600],[5050,4300],[5850,4750],[6500,5450],[6250,6350],[5450,6750],[4550,6300],[4000,5400],[3900,4300],[3900,3150]]},
        {"name":"Lake_Wetland_Link","type":"trail","widthMeters":3.8,"waypoints":[[-2900,3000],[-3550,2800],[-4300,2850],[-5050,3000],[-5650,3350],[-6100,3900]]},
        {"name":"Lake_East_Cliff","type":"trail","widthMeters":3.2,"waypoints":[[-3450,6650],[-3850,7050],[-4400,7300],[-4930,6900],[-4750,7250],[-4400,7550]]},
        {"name":"Canyon_Rim_Loop","type":"trail","widthMeters":3.5,"waypoints":[[-3900,-2200],[-4450,-2450],[-5000,-3000],[-5300,-3650],[-5000,-4300],[-4400,-4450],[-3900,-3900],[-3600,-3200],[-3900,-2200]]},
        {"name":"Rainforest_Ridge","type":"trail","widthMeters":3.0,"waypoints":[[5050,4300],[5550,4700],[6100,5200],[6750,5700],[7200,6200]]}
    ]
    cfg["design"] = {
        "coordinate": "X 向北、Y 向东；图像上=北、左=西；中心王城为安全起点",
        "layoutVersion": "organic_watershed_v3",
        "principles": [
            "保留中央王城、四大生态主题和西北雪源汇入东南湖盆的总体风格",
            "矩形象限只作为内容管理范围，地形通过椭圆权重和过渡带自然融合",
            "山脉沿西北—中央北缘连续展开，西南为火山与红岩台地，东南为湖盆与湿地",
            "主河绕开王城核心广场，河岸距城心约 1.0–1.5 km，保留桥梁、码头和农田灌溉玩法",
            "河床按单一最近样条切割，避免节点处重复下切和不合理凹坑",
            "以区域环路、末端支路、山口和湖岸门构成中尺度静态游玩结构",
            "千岛湖使用扰动岸线、复合湖湾和十三座主要岛屿，港湾、湿地岸与断崖岸分区明确",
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
            {"layer": 3, "name": "山川河流", "rivers": ["River_WestSnow", "River_NorthSnow", "Tributary_North", "Tributary_West", "Lake_East_Outlet"], "note": "两条主河同源，绕行王城外围后进入湖盆，东岸溢流河解释湖盆排水"},
            {"layer": 4, "name": "中尺度通行结构", "note": "主路、区域环路、末端步道、桥位、垭口与湖岸门共同组织静态探索"},
        ],
    }
    cfg["staticPois"] = [
        {"id":"POI_G01","name":"王城银冠塔","category":"skyline","scale":"global","center":[180,0],"visibilityMeters":9000,"assetKey":"SM_Capital_Spire","region":"center","notes":"四条王道的共同视线锚点"},
        {"id":"POI_G02","name":"霜牙主峰","category":"peak","scale":"global","center":[6600,-6200],"visibilityMeters":12000,"assetKey":"SM_Rock_Peak_A","region":"northwest","notes":"雪山区远景主峰"},
        {"id":"POI_G03","name":"赤烬火山冠","category":"volcano","scale":"global","center":[-6200,-5850],"visibilityMeters":11000,"assetKey":"SM_Volcano_Cone","region":"southwest","notes":"西南地平线锚点"},
        {"id":"POI_G04","name":"湖心神木","category":"island_landmark","scale":"global","center":[-5050,5150],"visibilityMeters":6500,"assetKey":"SM_AncientTree_Giant","region":"southeast","notes":"千岛湖主航道中心地标"},
        {"id":"POI_G05","name":"翠河冠林","category":"canopy","scale":"global","center":[6500,5900],"visibilityMeters":7000,"assetKey":"SM_Tree_Rain_Canopy_VariantB","region":"northeast","notes":"东北雨林天际线"},
        {"id":"POI_R01","name":"黑松镜湖瞭望台","category":"overlook","scale":"regional","center":[4050,-3300],"visibilityMeters":3200,"assetKey":"SM_Watchtower_Wood","region":"northwest","notes":"高山支路中继点"},
        {"id":"POI_R02","name":"风啸垭口石门","category":"pass","scale":"regional","center":[4550,-4200],"visibilityMeters":2600,"assetKey":"SM_Rock_Arch_Large","region":"northwest","notes":"林线至避难所的自然门"},
        {"id":"POI_R03","name":"冰斗瀑布","category":"waterfall","scale":"regional","center":[5200,-4700],"visibilityMeters":3000,"assetKey":"BP_Waterfall_Large","region":"northwest","notes":"雪源水系起点"},
        {"id":"POI_R04","name":"翠河风车岭","category":"agriculture","scale":"regional","center":[3100,2500],"visibilityMeters":2800,"assetKey":"SM_Windmill","region":"northeast","notes":"王道进入草甸的视线转换"},
        {"id":"POI_R05","name":"雨林石门","category":"pass","scale":"regional","center":[6100,5200],"visibilityMeters":2400,"assetKey":"SM_Rock_Arch_Large","region":"northeast","notes":"草甸至雨林的收束门"},
        {"id":"POI_R06","name":"赤峡天然桥","category":"rock_bridge","scale":"regional","center":[-4700,-3900],"visibilityMeters":3200,"assetKey":"SM_Rock_Arch_Large","region":"southwest","notes":"峡谷环路中心地标"},
        {"id":"POI_R07","name":"火山口旧观测站","category":"ruin","scale":"regional","center":[-6400,-5750],"visibilityMeters":3500,"assetKey":"SM_Watchtower_Stone","region":"southwest","notes":"灰烬景观路终点"},
        {"id":"POI_R08","name":"北湾灯塔","category":"harbor","scale":"regional","center":[-3300,6200],"visibilityMeters":4000,"assetKey":"SM_Lighthouse_Stone","region":"southeast","notes":"北岸与东岸路线分岔"},
        {"id":"POI_R09","name":"东岸溢流瀑布","category":"waterfall","scale":"regional","center":[-4750,7250],"visibilityMeters":3800,"assetKey":"BP_Waterfall_Large","region":"southeast","notes":"千岛湖明确出水口"},
        {"id":"POI_R10","name":"西南芦苇门","category":"wetland_gate","scale":"regional","center":[-5650,3350],"visibilityMeters":1800,"assetKey":"SM_Reed_Bank_Cluster","region":"southeast","notes":"进入沼泽村的景观门"},
        {"id":"POI_L01","name":"西王桥","category":"bridge","scale":"local","center":[700,-1350],"visibilityMeters":1000,"assetKey":"SM_Road_Bridge_Stone_32m","region":"center","notes":"王城与西河港关系节点"},
        {"id":"POI_L02","name":"绿环灌溉水车","category":"watermill","scale":"local","center":[1550,800],"visibilityMeters":900,"assetKey":"SM_Watermill","region":"center","notes":"支流与农田交汇"},
        {"id":"POI_L03","name":"南门果园台地","category":"grove","scale":"local","center":[-1800,1350],"visibilityMeters":800,"assetKey":"SM_Tree_Oak_VariantB","region":"center","notes":"王城至湖港的休息节点"},
        {"id":"POI_L04","name":"黑松旧桥","category":"bridge","scale":"local","center":[3650,-2700],"visibilityMeters":900,"assetKey":"SM_Road_Bridge_Wood_24m","region":"northwest","notes":"镜湖前的河谷跨越"},
        {"id":"POI_L05","name":"林线石冢","category":"cairn","scale":"local","center":[4400,-3800],"visibilityMeters":700,"assetKey":"SM_Cairn_Stack","region":"northwest","notes":"高山路线方向标"},
        {"id":"POI_L06","name":"草甸牧场墙","category":"pasture","scale":"local","center":[4300,3600],"visibilityMeters":900,"assetKey":"SM_Village_Fence","region":"northeast","notes":"聚落外缘构图"},
        {"id":"POI_L07","name":"双柳浅滩","category":"ford","scale":"local","center":[3900,4300],"visibilityMeters":750,"assetKey":"SM_Tree_Willow_VariantB","region":"northeast","notes":"草甸环路浅水节点"},
        {"id":"POI_L08","name":"冠林观景台","category":"overlook","scale":"local","center":[6250,6350],"visibilityMeters":1300,"assetKey":"SM_Overlook_Wood","region":"northeast","notes":"远望王城与湖盆"},
        {"id":"POI_L09","name":"灰烬商旅井","category":"well","scale":"local","center":[-3900,-2200],"visibilityMeters":700,"assetKey":"SM_Well_Stone","region":"southwest","notes":"哨站中心静态节点"},
        {"id":"POI_L10","name":"赤峡回声壁","category":"cliff","scale":"local","center":[-5000,-3000],"visibilityMeters":1400,"assetKey":"SM_Rock_Cliff_Red","region":"southwest","notes":"峡谷环路转折点"},
        {"id":"POI_L11","name":"风蚀石柱群","category":"rock_spires","scale":"local","center":[-5300,-3650],"visibilityMeters":1200,"assetKey":"SM_Rock_Spire_A","region":"southwest","notes":"台地与峡谷过渡"},
        {"id":"POI_L12","name":"北湖港岬角","category":"harbor_gate","scale":"local","center":[-3100,3250],"visibilityMeters":1100,"assetKey":"SM_Rock_Riprap_Small","region":"southeast","notes":"港湾入口轮廓"},
        {"id":"POI_L13","name":"王冠岛石祠","category":"island_shrine","scale":"local","center":[-4680,5050],"visibilityMeters":1400,"assetKey":"SM_Island_Shrine","region":"southeast","notes":"主航道中段构图"},
        {"id":"POI_L14","name":"沼泽栈桥门楼","category":"boardwalk","scale":"local","center":[-6000,3750],"visibilityMeters":800,"assetKey":"SM_Road_Boardwalk_8m","region":"southeast","notes":"村落干燥台地入口"},
        {"id":"POI_L15","name":"芦洲观鸟塔","category":"watchtower","scale":"local","center":[-5700,6200],"visibilityMeters":1000,"assetKey":"SM_Watchtower_Wood","region":"southeast","notes":"低矮湿地岛地标"},
        {"id":"POI_L16","name":"东岸悬崖阶梯","category":"cliff_path","scale":"local","center":[-3850,7050],"visibilityMeters":900,"assetKey":"SM_Cliff_Stairs","region":"southeast","notes":"断崖岸路线收束"},
        {"id":"POI_L17","name":"湖口石碑","category":"milestone","scale":"local","center":[-4400,7550],"visibilityMeters":700,"assetKey":"SM_Road_Milestone","region":"southeast","notes":"湖水流出地图前的方向标"},
    ]
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"optimized {CONFIG}")


if __name__ == "__main__":
    apply()
