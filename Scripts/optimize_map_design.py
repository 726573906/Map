# -*- coding: utf-8 -*-
"""Apply the v2 organic watershed layout while preserving the existing asset IDs.

This is intentionally data-first: artists can rerun it after changing the layout
without hand-editing the 39 region records in terrain_config.json.
"""
from __future__ import annotations

import json
import math
import copy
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


def build_infill_regions(cfg):
    """Add playable infill regions between the four corner themes and the capital.

    These are deliberately composed from existing biome IDs so the landscape keeps
    a coherent material/vegetation language while gaining new named landforms.
    The records are real terrain regions (not documentation-only), so Program.cs
    will include them in height/moisture/temperature sampling.
    """
    prototypes = {}
    for region in cfg["regions"]:
        if region.get("role") == "boundary":
            continue
        prototypes.setdefault(region["id"], region)

    specs = [
        {"id":"B06", "infillId":"INF_N01", "name":"北境云杉河间地", "center":[3600,-800], "size":[2500,1900], "radius":1450,
         "elevation":[180,430], "moisture":0.62, "temperatureC":8, "rotationDeg":-12, "blendMeters":520,
         "landform":"雪源河谷与低矮云杉丘陵", "role":"infill",
         "function":"连接王城北缘、黑松针林与雪山南麓；作为北向首个中强度探索区。",
         "content":["河间草坡","云杉林带","雪融溪桥","北境牧棚"]},
        {"id":"B15", "infillId":"INF_N02", "name":"寒谷前缘台地", "center":[3600,-3350], "size":[2200,1700], "radius":1250,
         "elevation":[240,580], "moisture":0.57, "temperatureC":2, "rotationDeg":22, "blendMeters":480,
         "landform":"风蚀寒谷、冻土草甸与碎石台阶", "role":"infill",
         "function":"把黑松针林平滑抬升到霜牙雪山，提供镜湖以外的北西向环线。",
         "content":["冻土草甸","风口石列","冰缘小湖","高地避风棚"]},
        {"id":"B03", "infillId":"INF_E01", "name":"东部风车丘陵", "center":[2800,3500], "size":[2400,2000], "radius":1450,
         "elevation":[80,220], "moisture":0.58, "temperatureC":15, "rotationDeg":-18, "blendMeters":460,
         "landform":"风车岭、缓坡农牧地与浅切沟谷", "role":"infill",
         "function":"承接王城农田与翠河草甸，形成舒适的东向骑行和眺望带。",
         "content":["风车高地","牧道坡田","浅沟桥","丘陵驿站"]},
        {"id":"B03", "infillId":"INF_E02", "name":"东岸林海丘陵", "center":[1200,6900], "size":[2300,1700], "radius":1300,
         "elevation":[110,320], "moisture":0.66, "temperatureC":17, "rotationDeg":14, "blendMeters":500,
         "landform":"东缘疏林丘陵与湖盆远景台地", "role":"infill",
         "function":"填补东北草甸和东南湖盆外侧的空白，作为地图东缘的远景收束。",
         "content":["林缘台地","观湖草坡","碎石林道","东缘信标"]},
        {"id":"B11", "infillId":"INF_S01", "name":"南部金穗冲积原", "center":[-3200,800], "size":[2500,1900], "radius":1500,
         "elevation":[70,190], "moisture":0.44, "temperatureC":21, "rotationDeg":8, "blendMeters":480,
         "landform":"干暖冲积扇、金穗草坡与季节性河槽", "role":"infill",
         "function":"在王城、赤烬台地和千岛湖北缘之间提供宽阔可通行的南向缓冲区。",
         "content":["冲积扇草原","季节河槽","石砌牧场","南门驿站"]},
        {"id":"B04", "infillId":"INF_S02", "name":"南岸河口湿地", "center":[-3400,2350], "size":[2200,1500], "radius":1250,
         "elevation":[40,90], "moisture":0.80, "temperatureC":15, "rotationDeg":-10, "blendMeters":440,
         "landform":"河口扇、芦苇浅滩与湖岸湿草地", "role":"infill",
         "function":"把中央农田水系、北湖港和千岛湖西北岸组织成连续的水岸过渡。",
         "content":["河口浅滩","芦苇岛","木栈桥","渔农集市"]},
        {"id":"B12", "infillId":"INF_W01", "name":"西部风蚀砾石盆", "center":[-800,-3500], "size":[2300,1800], "radius":1350,
         "elevation":[150,360], "moisture":0.22, "temperatureC":23, "rotationDeg":-22, "blendMeters":500,
         "landform":"风蚀砾石盆、低矮雅丹与商路缓坡", "role":"infill",
         "function":"填补中央西侧空白，连接红岩台地、赤峡与王城南西道路。",
         "content":["砾石风庭","矮雅丹群","驼队水井","商路驿棚"]},
        {"id":"B09", "infillId":"INF_W02", "name":"赤峡南缘阶地", "center":[-3000,-3700], "size":[2400,1800], "radius":1400,
         "elevation":[140,420], "moisture":0.26, "temperatureC":20, "rotationDeg":18, "blendMeters":460,
         "landform":"红色冲沟阶地、旱溪和峡谷入口坡", "role":"infill",
         "function":"让西南火山和赤峡不直接贴近王城，形成可停留、可观景的中尺度过渡层。",
         "content":["红层阶地","旱溪谷口","天然拱门前庭","峡口营地"]},
    ]

    cfg["regions"] = [r for r in cfg["regions"] if not r.get("infillId")]
    for spec in specs:
        base = copy.deepcopy(prototypes[spec["id"]])
        base.update({k: v for k, v in spec.items() if k not in {"landform", "function", "content"}})
        base["infillDesign"] = {
            "landform": spec["landform"],
            "function": spec["function"],
            "content": spec["content"],
            "connections": [],
        }
        cfg["regions"].append(base)
    return specs


def build_directional_regions(cfg):
    """Add terrain-only regions on the cardinal north/east/south/west axes.

    The old design defines strong directional semantics. These instances occupy
    the remaining axial gaps without introducing new biome IDs, so repeated
    terrain types remain visually consistent and easy to stream in UE.
    """
    prototypes = {}
    for region in cfg["regions"]:
        if region.get("role") == "boundary":
            continue
        prototypes.setdefault(region["id"], region)

    specs = [
        {"id":"B15", "directionId":"DIR_N01", "direction":"north", "name":"北中冰川台原", "center":[6500,0], "size":[2400,1800], "radius":1450,
         "elevation":[360,820], "moisture":0.58, "temperatureC":-3, "rotationDeg":8, "blendMeters":520,
         "landform":"冰川退缩台原、冻土浅谷与雪源汇水坡", "function":"填补北部中央轴线，连接西北霜牙雪山与东北草甸北缘。",
         "content":["冰川台原","冻土浅谷","雪源汇水坡","风蚀岩脊"], "connections":["northwest","northeast","INF_N01"]},
        {"id":"B05", "directionId":"DIR_N02", "direction":"north", "name":"北部雪线峡口", "center":[5200,1300], "size":[1900,1400], "radius":1120,
         "elevation":[420,1080], "moisture":0.56, "temperatureC":-1, "rotationDeg":-18, "blendMeters":480,
         "landform":"雪线峡口、冰蚀岩壁与高山鞍部", "function":"将北部冰川台原导向霜牙雪山，同时为东北方向保留可通行山口。",
         "content":["雪线峡口","冰蚀岩壁","高山鞍部","雪崩沟槽"], "connections":["DIR_N01","northwest","northeast"]},
        {"id":"B15", "directionId":"DIR_N03", "direction":"north", "name":"北东寒草台", "center":[6600,2600], "size":[2000,1600], "radius":1250,
         "elevation":[260,620], "moisture":0.58, "temperatureC":1, "rotationDeg":20, "blendMeters":500,
         "landform":"寒草台地、碎石扇和低矮冻原洼地", "function":"让北部寒冷主题缓慢过渡到东北草甸，而不是在边界处突然换色。",
         "content":["寒草台地","碎石扇","冻原洼地","低矮云杉群"], "connections":["DIR_N01","northeast","INF_E02"]},
        {"id":"B03", "directionId":"DIR_E01", "direction":"east", "name":"东中云雾丘陵", "center":[500,6500], "size":[2100,1800], "radius":1320,
         "elevation":[120,340], "moisture":0.72, "temperatureC":19, "rotationDeg":-12, "blendMeters":520,
         "landform":"云雾丘陵、湿润林谷与东向缓坡", "function":"填补东北草甸和东南湖盆之间的东部中央空白。",
         "content":["云雾丘陵","湿润林谷","观湖坡地","碎石溪床"], "connections":["northeast","southeast","INF_E02"]},
        {"id":"B07", "directionId":"DIR_E02", "direction":"east", "name":"东部雨林台地", "center":[1800,7700], "size":[1600,1000], "radius":920,
         "elevation":[160,450], "moisture":0.88, "temperatureC":24, "rotationDeg":10, "blendMeters":460,
         "landform":"高湿雨林台地、深切林沟与边缘瀑沟", "function":"延伸东北雨林主题到东部边缘，形成高湿生态的第二个独立实例。",
         "content":["雨林台地","深切林沟","边缘瀑沟","巨叶林冠"], "connections":["northeast","DIR_E01","east_boundary"]},
        {"id":"B04", "directionId":"DIR_E03", "direction":"east", "name":"东南湖盆外缘坡", "center":[-1800,6500], "size":[2100,1600], "radius":1250,
         "elevation":[50,160], "moisture":0.80, "temperatureC":17, "rotationDeg":-18, "blendMeters":440,
         "landform":"湖盆外缘坡、湿草浅沟与低矮林岛", "function":"把千岛湖东侧岸线与东部丘陵连接成可步行的低地外缘。",
         "content":["湖盆外缘坡","湿草浅沟","低矮林岛","湖风台地"], "connections":["southeast","DIR_E01","INF_S02"]},
        {"id":"B11", "directionId":"DIR_S01", "direction":"south", "name":"南中风蚀草原", "center":[-6200,0], "size":[2500,1800], "radius":1480,
         "elevation":[80,230], "moisture":0.38, "temperatureC":23, "rotationDeg":4, "blendMeters":500,
         "landform":"风蚀草原、季节性浅槽与干暖冲积地", "function":"填补西南红岩区与东南湖盆之间的南部中央轴线。",
         "content":["风蚀草原","季节浅槽","干暖冲积地","稀疏金合欢林"], "connections":["southwest","southeast","INF_S01"]},
        {"id":"B12", "directionId":"DIR_S02", "direction":"south", "name":"南西砾石台地", "center":[-7000,-1900], "size":[1900,1500], "radius":1150,
         "elevation":[180,420], "moisture":0.18, "temperatureC":25, "rotationDeg":-20, "blendMeters":460,
         "landform":"高温砾石台地、干涸河槽与风蚀崖肩", "function":"将西南红岩台地延伸到南侧边缘，提供第二片可重复使用的荒漠地貌。",
         "content":["砾石台地","干涸河槽","风蚀崖肩","荒漠灌丛"], "connections":["southwest","DIR_S01","west_boundary"]},
        {"id":"B11", "directionId":"DIR_S03", "direction":"south", "name":"南东河谷旱地", "center":[-6900,1900], "size":[1900,1400], "radius":1100,
         "elevation":[60,180], "moisture":0.55, "temperatureC":21, "rotationDeg":12, "blendMeters":460,
         "landform":"低位河谷旱地、芦草洼地与湖风冲积扇", "function":"在南部风蚀草原与千岛湖湿地之间保留一条干湿渐变带。",
         "content":["低位河谷","芦草洼地","湖风冲积扇","季节性浅滩"], "connections":["DIR_S01","southeast","INF_S02"]},
        {"id":"B16", "directionId":"DIR_W01", "direction":"west", "name":"西中断层高地", "center":[600,-6500], "size":[2300,1900], "radius":1380,
         "elevation":[260,720], "moisture":0.22, "temperatureC":21, "rotationDeg":10, "blendMeters":500,
         "landform":"断层高地、阶状红岩和西向峡沟", "function":"填补西部中央轴线，承接西北寒地与西南红岩/火山主题。",
         "content":["断层高地","阶状红岩","西向峡沟","风化岩柱"], "connections":["northwest","southwest","INF_W01"]},
        {"id":"B14", "directionId":"DIR_W02", "direction":"west", "name":"西南火山荒原", "center":[-1900,-7300], "size":[1700,1300], "radius":980,
         "elevation":[300,1000], "moisture":0.14, "temperatureC":24, "rotationDeg":-18, "blendMeters":460,
         "landform":"火山荒原、黑色火山砾坡和旧熔岩台阶", "function":"把焦土火山主题推向西部边缘，形成第二个可独立识别的火山地形单元。",
         "content":["火山荒原","火山砾坡","旧熔岩台阶","灰烬洼地"], "connections":["southwest","DIR_W01","west_boundary"]},
        {"id":"B06", "directionId":"DIR_W03", "direction":"west", "name":"西北黑松台地", "center":[2200,-6900], "size":[1900,1400], "radius":1080,
         "elevation":[220,520], "moisture":0.55, "temperatureC":7, "rotationDeg":22, "blendMeters":500,
         "landform":"黑松台地、冷风林缘和浅峡谷", "function":"在西北雪山和西中断层高地之间增加一片可重复的针林高地。",
         "content":["黑松台地","冷风林缘","浅峡谷","苔原草坡"], "connections":["northwest","DIR_W01","INF_N02"]},
    ]

    cfg["regions"] = [r for r in cfg["regions"] if not r.get("directionId")]
    for spec in specs:
        base = copy.deepcopy(prototypes[spec["id"]])
        base.update({k: v for k, v in spec.items() if k not in {"landform", "function", "content", "connections"}})
        base["directionalDesign"] = {
            "direction": spec["direction"], "landform": spec["landform"],
            "function": spec["function"], "content": spec["content"],
            "connections": spec["connections"],
        }
        cfg["regions"].append(base)
    return specs


def apply_infill_content(cfg, specs):
    """Populate the new regions with static roads, landmarks and buildable shelves."""
    roads = [
        {"name":"Infill_North_Ring","type":"secondary","widthMeters":5.5,"closed":True,"waypoints":[[1800,-900],[2700,-1250],[3600,-800],[4200,-1500],[4550,-2450],[3900,-3150],[2900,-3000],[2200,-2200],[1800,-900]]},
        {"name":"Infill_East_Arc","type":"secondary","widthMeters":5.0,"closed":True,"waypoints":[[1800,1700],[2800,2450],[3500,3500],[3100,4550],[2100,5250],[1200,5000],[950,3900],[1200,2700],[1800,1700]]},
        {"name":"Infill_South_Trade","type":"secondary","widthMeters":5.5,"waypoints":[[-900,1800],[-1700,1500],[-2500,1100],[-3200,800],[-3600,-50],[-3000,-900],[-2200,-1500],[-1200,-1700]]},
        {"name":"Infill_West_Trade","type":"secondary","widthMeters":5.0,"waypoints":[[-900,-900],[-1500,-1800],[-2100,-2600],[-3000,-3300],[-3900,-3500],[-4300,-3000],[-3500,-2400],[-2200,-1900],[-900,-900]]},
        {"name":"Infill_Wetland_Link","type":"trail","widthMeters":3.5,"waypoints":[[-2550,2200],[-3100,2350],[-3400,2350],[-4050,2850],[-4700,3500]]},
        {"name":"Infill_East_Ridge","type":"trail","widthMeters":3.5,"waypoints":[[2500,4700],[1700,5350],[1200,6200],[1200,6900]]},
    ]
    existing_roads = {r["name"] for r in cfg.get("roads", [])}
    cfg["roads"] = cfg.get("roads", []) + [r for r in roads if r["name"] not in existing_roads]

    gates = [
        {"id":"GATE_INF_N01","name":"北境云杉门","type":"foothill_pass","center":[2200,-1100],"widthMeters":220,"region":"center,infill_north","notes":"王城北缘进入云杉河间地"},
        {"id":"GATE_INF_N02","name":"寒谷风口","type":"cold_valley_gate","center":[4050,-3000],"widthMeters":180,"region":"infill_north,northwest","notes":"寒谷前缘台地与镜湖山道交界"},
        {"id":"GATE_INF_E01","name":"风车岭门","type":"rolling_hill_gate","center":[2500,3000],"widthMeters":240,"region":"center,infill_east","notes":"农田进入东部风车丘陵"},
        {"id":"GATE_INF_E02","name":"东缘林海门","type":"forest_ridge_gate","center":[1300,5800],"widthMeters":200,"region":"infill_east,northeast","notes":"丘陵向东缘林海收束"},
        {"id":"GATE_INF_S01","name":"南部冲积门","type":"alluvial_gate","center":[-2200,900],"widthMeters":260,"region":"center,infill_south","notes":"王城南缘进入冲积原"},
        {"id":"GATE_INF_S02","name":"河口芦门","type":"wetland_gate","center":[-3300,2300],"widthMeters":190,"region":"infill_south,southeast","notes":"冲积原转为南岸河口湿地"},
        {"id":"GATE_INF_W01","name":"砾石盆门","type":"arid_basin_gate","center":[-1300,-2200],"widthMeters":230,"region":"center,infill_west","notes":"中央草原进入西部风蚀砾石盆"},
        {"id":"GATE_INF_W02","name":"赤峡阶地门","type":"canyon_terrace_gate","center":[-3000,-2900],"widthMeters":180,"region":"infill_west,southwest","notes":"砾石盆向赤峡南缘阶地抬升"},
    ]
    existing_gate_ids = {g["id"] for g in cfg.get("terrainGates", [])}
    cfg["terrainGates"] = cfg.get("terrainGates", []) + [g for g in gates if g["id"] not in existing_gate_ids]

    terraces = [
        {"name":"北境云杉驿站台地","center":[2700,-1200],"radiusMeters":220,"elevationMeters":218,"reliefMeters":3.0,"strength":0.90,"biomeId":"B06"},
        {"name":"东部风车丘陵台地","center":[2850,3500],"radiusMeters":260,"elevationMeters":145,"reliefMeters":3.0,"strength":0.90,"biomeId":"B03"},
        {"name":"南部冲积驿站台地","center":[-2800,850],"radiusMeters":250,"elevationMeters":112,"reliefMeters":2.5,"strength":0.90,"biomeId":"B11"},
        {"name":"西部商路台地","center":[-1450,-3100],"radiusMeters":210,"elevationMeters":215,"reliefMeters":3.0,"strength":0.88,"biomeId":"B12"},
    ]
    tf = cfg.setdefault("terrainFeaturesV2", {})
    new_peaks = [
        {"name":"INF_N01云杉河间脊","center":[3550,-850],"height":82,"sigma":[900,520],"rotationDeg":-15},
        {"name":"INF_E01风车岭","center":[2850,3500],"height":54,"sigma":[900,650],"rotationDeg":-18},
        {"name":"INF_E02东缘林海脊","center":[1200,6900],"height":70,"sigma":[850,500],"rotationDeg":14},
        {"name":"INF_S01南部冲积扇","center":[-3200,800],"height":34,"sigma":[950,620],"rotationDeg":8},
        {"name":"INF_W01砾石盆雅丹脊","center":[-800,-3500],"height":42,"sigma":[850,460],"rotationDeg":-22},
        {"name":"INF_W02赤峡南缘阶地脊","center":[-3000,-3700],"height":65,"sigma":[900,480],"rotationDeg":18},
    ]
    new_depressions = [
        {"name":"INF_N01雪融浅槽","center":[3600,-800],"height":-24,"sigma":[950,180],"rotationDeg":-12},
        {"name":"INF_E01风车岭浅沟","center":[2800,3500],"height":-18,"sigma":[850,140],"rotationDeg":-18},
        {"name":"INF_S02河口湿地洼地","center":[-3400,2350],"height":-20,"sigma":[900,520],"rotationDeg":-10},
        {"name":"INF_W01季洪沟","center":[-800,-3500],"height":-16,"sigma":[1000,150],"rotationDeg":-22},
    ]
    old_features = {f.get("name") for f in tf.get("peaks", []) + tf.get("depressions", [])}
    tf["peaks"] = tf.get("peaks", []) + [f for f in new_peaks if f["name"] not in old_features]
    tf["depressions"] = tf.get("depressions", []) + [f for f in new_depressions if f["name"] not in old_features]
    old_terraces = {t["name"] for t in tf.get("settlementTerraces", [])}
    tf["settlementTerraces"] = tf.get("settlementTerraces", []) + [t for t in terraces if t["name"] not in old_terraces]

    channels = [
        {"id":"DRAIN_INF_N01","name":"云杉河间溪","role":"snowmelt","widthMeters":9,"depthMeters":1.8,"waypoints":[[4200,-1200],[3600,-900],[3000,-700],[2400,-900]]},
        {"id":"DRAIN_INF_E01","name":"风车岭浅沟","role":"meadow_creek","widthMeters":7,"depthMeters":1.2,"waypoints":[[3100,4550],[2800,4000],[2500,3500],[2200,2800]]},
        {"id":"DRAIN_INF_S01","name":"南部冲积槽","role":"seasonal_wash","widthMeters":12,"depthMeters":1.8,"waypoints":[[-1200,1700],[-1900,1250],[-2600,900],[-3200,700]]},
        {"id":"DRAIN_INF_S02","name":"河口芦汊","role":"lake_delta","widthMeters":11,"depthMeters":1.4,"waypoints":[[-3000,2400],[-3500,2700],[-4050,3150],[-4500,3700]]},
        {"id":"DRAIN_INF_W01","name":"砾石盆季洪沟","role":"dry_wash","widthMeters":10,"depthMeters":2.0,"waypoints":[[-900,-1800],[-1500,-2300],[-2200,-2800],[-3000,-3200]]},
    ]
    old_channels = {d["id"] for d in cfg.get("tertiaryDrainage", [])}
    cfg["tertiaryDrainage"] = cfg.get("tertiaryDrainage", []) + [d for d in channels if d["id"] not in old_channels]

    bands = [
        {"id":"TRANS_INF_N01","name":"王城到云杉河间带","from":"B01","to":"B06","widthMeters":560,"spine":[[1400,-500],[2200,-900],[3200,-900],[3900,-1500]],"notes":"农田逐步转为云杉河谷和冷湿草坡"},
        {"id":"TRANS_INF_N02","name":"黑松到寒谷前缘带","from":"B06","to":"B15","widthMeters":480,"spine":[[3500,-2600],[3800,-3200],[4200,-3700]],"notes":"针林变稀、碎石和冻土草甸增加"},
        {"id":"TRANS_INF_E01","name":"农田到风车丘陵带","from":"B01","to":"B03","widthMeters":500,"spine":[[1700,1900],[2500,2700],[3000,3600]],"notes":"田埂抬高为牧道和风车岭"},
        {"id":"TRANS_INF_E02","name":"草甸到东缘林海带","from":"B02","to":"B03","widthMeters":520,"spine":[[2500,4700],[1800,5600],[1200,6700]],"notes":"草甸风景逐步被疏林丘陵收束"},
        {"id":"TRANS_INF_S01","name":"中央到南部冲积带","from":"B11","to":"B11","widthMeters":620,"spine":[[-1000,300],[-2000,650],[-3000,850]],"notes":"同一草原基底通过冲积扇微地形增强南向层次"},
        {"id":"TRANS_INF_S02","name":"冲积原到河口湿地带","from":"B11","to":"B04","widthMeters":460,"spine":[[-2600,1500],[-3200,2200],[-3900,3000]],"notes":"季节性河槽、芦苇和湿草逐步增加"},
        {"id":"TRANS_INF_W01","name":"草原到风蚀砾石盆带","from":"B11","to":"B12","widthMeters":520,"spine":[[-900,-800],[-1400,-2000],[-1800,-3000]],"notes":"草坡变稀、砾石露头和风蚀纹理出现"},
        {"id":"TRANS_INF_W02","name":"砾石盆到赤峡阶地带","from":"B12","to":"B09","widthMeters":480,"spine":[[-2100,-3000],[-2800,-3400],[-3500,-3500]],"notes":"盆地缓坡抬升为红层冲沟和峡口阶地"},
    ]
    old_bands = {b["id"] for b in cfg.get("terrainTransitionBands", [])}
    cfg["terrainTransitionBands"] = cfg.get("terrainTransitionBands", []) + [b for b in bands if b["id"] not in old_bands]

    poi = [
        {"id":"POI_INF_N01","name":"云杉河间桥","category":"bridge","scale":"regional","center":[3300,-850],"visibilityMeters":1300,"assetKey":"SM_Road_Bridge_Wood_24m","region":"infill_north","notes":"北境新环线的水系识别点"},
        {"id":"POI_INF_N02","name":"寒谷风蚀门","category":"rock_gate","scale":"regional","center":[4050,-3350],"visibilityMeters":1600,"assetKey":"SM_Rock_Arch_Large","region":"infill_north","notes":"寒谷前缘的远景门廊"},
        {"id":"POI_INF_E01","name":"风车岭主台","category":"overlook","scale":"regional","center":[2850,3500],"visibilityMeters":1800,"assetKey":"SM_Overlook_Wood","region":"infill_east","notes":"眺望王城、草甸与雨林边缘"},
        {"id":"POI_INF_E02","name":"东缘信标林","category":"beacon","scale":"regional","center":[1200,6900],"visibilityMeters":1500,"assetKey":"SM_Watchtower_Wood","region":"infill_east","notes":"地图东缘林海的收束地标"},
        {"id":"POI_INF_S01","name":"南部冲积石桥","category":"bridge","scale":"regional","center":[-2800,900],"visibilityMeters":1200,"assetKey":"SM_Road_Bridge_Stone_32m","region":"infill_south","notes":"南向商路和季节河槽交点"},
        {"id":"POI_INF_S02","name":"芦汊观水台","category":"wetland_overlook","scale":"regional","center":[-3600,2700],"visibilityMeters":1200,"assetKey":"SM_Watchtower_Wood","region":"infill_south","notes":"河口湿地与北湖港的水面构图点"},
        {"id":"POI_INF_W01","name":"风蚀砾石环","category":"rock_spires","scale":"regional","center":[-1500,-3000],"visibilityMeters":1400,"assetKey":"SM_Rock_Spire_A","region":"infill_west","notes":"西部空白带的地貌识别核心"},
        {"id":"POI_INF_W02","name":"赤峡南缘拱门","category":"natural_arch","scale":"regional","center":[-3100,-3600],"visibilityMeters":1600,"assetKey":"SM_Arch_Natural","region":"infill_west","notes":"连接砾石盆与赤峡的中尺度地标"},
    ]
    old_pois = {p["id"] for p in cfg.get("staticPois", [])}
    cfg["staticPois"] = cfg.get("staticPois", []) + [p for p in poi if p["id"] not in old_pois]

    cfg["infillDesign"]["routes"] = roads
    cfg["infillDesign"]["gates"] = gates
    cfg["infillDesign"]["settlementTerraces"] = terraces
    cfg["infillDesign"]["drainage"] = channels
    cfg["infillDesign"]["transitionBands"] = bands
    cfg["infillDesign"]["landmarks"] = poi


def apply_directional_content(cfg, specs):
    """Add static terrain construction data for the 12 cardinal-axis regions.

    This intentionally avoids settlements and runtime gameplay.  The records are
    construction guides for the heightfield, drainage pass, transition masks and
    a small number of long-range terrain landmarks.
    """
    tf = cfg.setdefault("terrainFeaturesV2", {})
    peaks = [
        {"name":"DIR_N01冰川肩脊","center":[6500,0],"height":150,"sigma":[900,420],"rotationDeg":8},
        {"name":"DIR_N02雪线鞍部脊","center":[5200,1300],"height":190,"sigma":[700,360],"rotationDeg":-18},
        {"name":"DIR_N03寒草台脊","center":[6600,2600],"height":72,"sigma":[760,420],"rotationDeg":20},
        {"name":"DIR_E01云雾丘陵脊","center":[500,6500],"height":58,"sigma":[820,520],"rotationDeg":-12},
        {"name":"DIR_E02雨林台地肩","center":[1800,7700],"height":110,"sigma":[620,300],"rotationDeg":10},
        {"name":"DIR_E03湖盆外缘坡","center":[-1800,6500],"height":42,"sigma":[900,480],"rotationDeg":-18},
        {"name":"DIR_S01南中风蚀脊","center":[-6200,0],"height":48,"sigma":[920,380],"rotationDeg":4},
        {"name":"DIR_S02南西砾石台肩","center":[-7000,-1900],"height":96,"sigma":[700,330],"rotationDeg":-20},
        {"name":"DIR_S03南东河谷台肩","center":[-6900,1900],"height":30,"sigma":[740,360],"rotationDeg":12},
        {"name":"DIR_W01断层高地脊","center":[600,-6500],"height":150,"sigma":[860,420],"rotationDeg":10},
        {"name":"DIR_W02旧熔岩台阶","center":[-1900,-7300],"height":190,"sigma":[620,320],"rotationDeg":-18},
        {"name":"DIR_W03黑松冷风脊","center":[2200,-6900],"height":76,"sigma":[720,400],"rotationDeg":22},
    ]
    depressions = [
        {"name":"DIR_N01冰川融水浅谷","center":[6500,-150],"height":-42,"sigma":[1100,180],"rotationDeg":8},
        {"name":"DIR_N02雪线崩积槽","center":[5200,1450],"height":-36,"sigma":[760,150],"rotationDeg":-18},
        {"name":"DIR_N03冻原洼地","center":[6600,2600],"height":-22,"sigma":[820,360],"rotationDeg":20},
        {"name":"DIR_E01云雾湿沟","center":[500,6500],"height":-20,"sigma":[900,170],"rotationDeg":-12},
        {"name":"DIR_E02雨林瀑沟","center":[1800,7700],"height":-55,"sigma":[560,130],"rotationDeg":10},
        {"name":"DIR_E03湖盆浅槽","center":[-1800,6500],"height":-18,"sigma":[900,220],"rotationDeg":-18},
        {"name":"DIR_S01风蚀浅槽","center":[-6200,0],"height":-24,"sigma":[1050,170],"rotationDeg":4},
        {"name":"DIR_S02干涸河槽","center":[-7000,-1900],"height":-30,"sigma":[760,140],"rotationDeg":-20},
        {"name":"DIR_S03低位河谷","center":[-6900,1900],"height":-26,"sigma":[820,210],"rotationDeg":12},
        {"name":"DIR_W01断层峡沟","center":[600,-6500],"height":-60,"sigma":[900,160],"rotationDeg":10},
        {"name":"DIR_W02熔岩排水槽","center":[-1900,-7300],"height":-44,"sigma":[650,150],"rotationDeg":-18},
        {"name":"DIR_W03黑松浅峡谷","center":[2200,-6900],"height":-28,"sigma":[760,180],"rotationDeg":22},
    ]
    old_feature_names = {f.get("name") for f in tf.get("peaks", []) + tf.get("depressions", [])}
    tf["peaks"] = tf.get("peaks", []) + [f for f in peaks if f["name"] not in old_feature_names]
    tf["depressions"] = tf.get("depressions", []) + [f for f in depressions if f["name"] not in old_feature_names]

    drainage = [
        {"id":"DRAIN_DIR_N01","name":"冰川台原融水沟","role":"glacial_melt","widthMeters":14,"depthMeters":2.8,"waypoints":[[7200,-450],[6600,-200],[6000,0],[5450,250]]},
        {"id":"DRAIN_DIR_N02","name":"雪线崩积溪","role":"snowmelt","widthMeters":10,"depthMeters":2.2,"waypoints":[[5700,1000],[5350,1250],[5050,1550],[4700,1900]]},
        {"id":"DRAIN_DIR_N03","name":"寒草洼地溪","role":"tundra_drain","widthMeters":8,"depthMeters":1.5,"waypoints":[[7000,2250],[6650,2600],[6250,2850],[5900,3000]]},
        {"id":"DRAIN_DIR_E01","name":"云雾丘陵湿沟","role":"forest_creek","widthMeters":9,"depthMeters":1.8,"waypoints":[[1000,5700],[650,6200],[500,6500],[300,7000]]},
        {"id":"DRAIN_DIR_E02","name":"雨林台地瀑沟","role":"waterfall_gully","widthMeters":12,"depthMeters":3.2,"waypoints":[[2050,7150],[1900,7500],[1800,7700],[2050,8050]]},
        {"id":"DRAIN_DIR_E03","name":"湖盆外缘浅沟","role":"lake_margin","widthMeters":8,"depthMeters":1.3,"waypoints":[[-900,6500],[-1450,6550],[-1800,6500],[-2350,6400]]},
        {"id":"DRAIN_DIR_S01","name":"南中季节冲槽","role":"seasonal_wash","widthMeters":12,"depthMeters":1.9,"waypoints":[[-5200,500],[-5800,250],[-6200,0],[-6900,-250]]},
        {"id":"DRAIN_DIR_S02","name":"南西干涸河槽","role":"dry_wash","widthMeters":11,"depthMeters":2.4,"waypoints":[[-7550,-2250],[-7100,-2050],[-6700,-1900],[-6300,-1650]]},
        {"id":"DRAIN_DIR_S03","name":"南东低位分汊","role":"alluvial_drain","widthMeters":10,"depthMeters":1.6,"waypoints":[[-7350,1750],[-7000,1900],[-6650,2100],[-6200,2450]]},
        {"id":"DRAIN_DIR_W01","name":"断层高地峡沟","role":"fault_gully","widthMeters":13,"depthMeters":3.0,"waypoints":[[1450,-6700],[900,-6600],[600,-6500],[0,-6350]]},
        {"id":"DRAIN_DIR_W02","name":"熔岩台阶排水沟","role":"lava_runoff","widthMeters":9,"depthMeters":2.0,"waypoints":[[-2350,-7700],[-2050,-7450],[-1900,-7300],[-1600,-6900]]},
        {"id":"DRAIN_DIR_W03","name":"黑松浅峡溪","role":"pine_valley","widthMeters":8,"depthMeters":1.6,"waypoints":[[2800,-7350],[2450,-7100],[2200,-6900],[1750,-6650]]},
    ]
    old_drainage = {d.get("id") for d in cfg.get("tertiaryDrainage", [])}
    cfg["tertiaryDrainage"] = cfg.get("tertiaryDrainage", []) + [d for d in drainage if d["id"] not in old_drainage]

    gates = [
        {"id":"GATE_DIR_N01","name":"北中冰川门","type":"glacial_saddle","center":[6100,0],"widthMeters":170,"region":"DIR_N01","notes":"北轴线从草甸进入冰川台原的低鞍部"},
        {"id":"GATE_DIR_N02","name":"雪线峡口北门","type":"snowline_pass","center":[5200,1300],"widthMeters":150,"region":"DIR_N02","notes":"雪线峡口中保留一条可施工山口"},
        {"id":"GATE_DIR_N03","name":"寒草台缺口","type":"tundra_gap","center":[6500,2350],"widthMeters":190,"region":"DIR_N03","notes":"冻原洼地向东北草甸的缓坡出口"},
        {"id":"GATE_DIR_E01","name":"云雾丘陵口","type":"mist_hill_gate","center":[500,5900],"widthMeters":220,"region":"DIR_E01","notes":"草甸向东部湿润丘陵的开口"},
        {"id":"GATE_DIR_E02","name":"雨林台地瀑口","type":"rainforest_terrace_gate","center":[1800,7200],"widthMeters":160,"region":"DIR_E02","notes":"台地瀑沟外侧的安全绕行口"},
        {"id":"GATE_DIR_E03","name":"湖盆外缘门","type":"lake_basin_gate","center":[-1800,6050],"widthMeters":210,"region":"DIR_E03","notes":"东部丘陵落入湖盆外缘坡的过渡门"},
        {"id":"GATE_DIR_S01","name":"南中风蚀口","type":"wind_erosion_gate","center":[-6200,-650],"widthMeters":210,"region":"DIR_S01","notes":"南部中央轴线的宽谷入口"},
        {"id":"GATE_DIR_S02","name":"砾石台肩口","type":"gravel_terrace_gate","center":[-6900,-1450],"widthMeters":150,"region":"DIR_S02","notes":"荒漠台肩与南中草原之间的低坡口"},
        {"id":"GATE_DIR_S03","name":"河谷旱地口","type":"dry_valley_gate","center":[-6900,1250],"widthMeters":210,"region":"DIR_S03","notes":"低位河谷向千岛湖湿地的自然落差口"},
        {"id":"GATE_DIR_W01","name":"断层高地口","type":"fault_gate","center":[950,-6500],"widthMeters":160,"region":"DIR_W01","notes":"西轴线进入断层地貌的收窄口"},
        {"id":"GATE_DIR_W02","name":"熔岩台阶口","type":"lava_step_gate","center":[-1900,-6800],"widthMeters":140,"region":"DIR_W02","notes":"旧熔岩台阶与西南火山荒原的连接口"},
        {"id":"GATE_DIR_W03","name":"黑松浅峡口","type":"pine_valley_gate","center":[2200,-6500],"widthMeters":180,"region":"DIR_W03","notes":"黑松台地向西北雪山的冷湿过渡口"},
    ]
    old_gate_ids = {g.get("id") for g in cfg.get("terrainGates", [])}
    cfg["terrainGates"] = cfg.get("terrainGates", []) + [g for g in gates if g["id"] not in old_gate_ids]

    bands = [
        {"id":"TRANS_DIR_N01","name":"北轴冰川台原渐变带","from":"B02","to":"B15","widthMeters":620,"spine":[[5000,0],[5800,0],[6500,0]],"notes":"草甸逐步抬升为冰川台原，颜色先变冷后变亮"},
        {"id":"TRANS_DIR_N02","name":"雪线峡口碎石带","from":"B15","to":"B05","widthMeters":520,"spine":[[5600,700],[5300,1200],[5000,1800]],"notes":"冻结草坡、碎石扇与雪线岩壁叠层"},
        {"id":"TRANS_DIR_N03","name":"寒草台到东北草甸带","from":"B15","to":"B02","widthMeters":560,"spine":[[6900,2400],[6600,2700],[6200,3000]],"notes":"寒草与低矮云杉渐变到东北草甸"},
        {"id":"TRANS_DIR_E01","name":"东中云雾林沟带","from":"B02","to":"B03","widthMeters":580,"spine":[[800,5400],[500,6200],[500,7000]],"notes":"湿度提高，浅沟与疏林增加，避免硬切边界"},
        {"id":"TRANS_DIR_E02","name":"雨林台地瀑沟带","from":"B07","to":"B03","widthMeters":480,"spine":[[1550,7100],[1800,7600],[2050,8000]],"notes":"雨林冠层沿深沟向台地边缘收束"},
        {"id":"TRANS_DIR_E03","name":"湖盆外缘湿草带","from":"B03","to":"B04","widthMeters":500,"spine":[[-1000,6200],[-1600,6500],[-2300,6600]],"notes":"丘陵林缘下降为湿草浅沟和湖风坡"},
        {"id":"TRANS_DIR_S01","name":"南中风蚀草原带","from":"B11","to":"B11","widthMeters":640,"spine":[[-5000,350],[-6100,0],[-7200,-250]],"notes":"同一草原基底用风蚀纹理和浅槽拉开南轴层次"},
        {"id":"TRANS_DIR_S02","name":"南西砾石台肩带","from":"B12","to":"B16","widthMeters":520,"spine":[[-6500,-1200],[-7000,-1900],[-7500,-2500]],"notes":"砾石盆逐步抬成红岩台肩，控制裸岩比例"},
        {"id":"TRANS_DIR_S03","name":"河谷旱地到湖湿地带","from":"B11","to":"B04","widthMeters":500,"spine":[[-7400,1600],[-6900,1900],[-6200,2450]],"notes":"干暖河谷保留芦草洼地，向湖岸湿地连续过渡"},
        {"id":"TRANS_DIR_W01","name":"断层高地灾变带","from":"B16","to":"B12","widthMeters":580,"spine":[[1200,-6000],[600,-6500],[-100,-7000]],"notes":"红岩台地出现断层台阶与宽峡沟，不形成整片不可走岩墙"},
        {"id":"TRANS_DIR_W02","name":"熔岩荒原旧流带","from":"B14","to":"B16","widthMeters":500,"spine":[[-1300,-6800],[-1900,-7300],[-2500,-7800]],"notes":"黑色熔岩台阶逐步接入红岩与焦土火山"},
        {"id":"TRANS_DIR_W03","name":"黑松冷风林缘带","from":"B06","to":"B16","widthMeters":540,"spine":[[2600,-6400],[2200,-6900],[1700,-7400]],"notes":"针林逐步稀疏并显露冷色砾石和浅峡谷"},
    ]
    old_band_ids = {b.get("id") for b in cfg.get("terrainTransitionBands", [])}
    cfg["terrainTransitionBands"] = cfg.get("terrainTransitionBands", []) + [b for b in bands if b["id"] not in old_band_ids]

    poi = [
        {"id":"POI_DIR_N01","name":"冰川台原观景脊","category":"overlook","scale":"regional","center":[6500,0],"visibilityMeters":2200,"assetKey":"SM_Overlook_Wood","region":"DIR_N01","notes":"北轴线的冰川台原远景锚点"},
        {"id":"POI_DIR_N02","name":"雪线峡口石柱","category":"cairn","scale":"regional","center":[5200,1300],"visibilityMeters":1800,"assetKey":"SM_Cairn_Stack","region":"DIR_N02","notes":"雪线山口方向标与比例参照"},
        {"id":"POI_DIR_N03","name":"寒草台冻原石环","category":"rock_spires","scale":"regional","center":[6600,2600],"visibilityMeters":1500,"assetKey":"SM_Rock_Spire_A","region":"DIR_N03","notes":"寒草台地的低矮地貌识别点"},
        {"id":"POI_DIR_E01","name":"云雾丘陵观水台","category":"overlook","scale":"regional","center":[500,6500],"visibilityMeters":1800,"assetKey":"SM_Overlook_Wood","region":"DIR_E01","notes":"同时看到草甸、雨林和湖盆外缘"},
        {"id":"POI_DIR_E02","name":"雨林台地瀑口","category":"waterfall","scale":"regional","center":[1800,7700],"visibilityMeters":1700,"assetKey":"BP_Waterfall_Large","region":"DIR_E02","notes":"东部高湿台地的垂向构图核心"},
        {"id":"POI_DIR_E03","name":"湖盆外缘林岛","category":"rock_outcrop","scale":"regional","center":[-1800,6500],"visibilityMeters":1300,"assetKey":"SM_Rock_Riprap_Small","region":"DIR_E03","notes":"湖风坡上的低矮林岛与碎石露头"},
        {"id":"POI_DIR_S01","name":"南中风蚀石柱","category":"rock_spires","scale":"regional","center":[-6200,0],"visibilityMeters":1900,"assetKey":"SM_Rock_Spire_A","region":"DIR_S01","notes":"南轴线开阔草原中的风蚀垂直地标"},
        {"id":"POI_DIR_S02","name":"砾石台肩拱门","category":"natural_arch","scale":"regional","center":[-7000,-1900],"visibilityMeters":1800,"assetKey":"SM_Arch_Natural","region":"DIR_S02","notes":"荒漠台肩进入西南红岩区的门廊"},
        {"id":"POI_DIR_S03","name":"南东河谷浅滩桥","category":"bridge","scale":"regional","center":[-6900,1900],"visibilityMeters":1500,"assetKey":"SM_Road_Bridge_Wood_24m","region":"DIR_S03","notes":"低位河谷水文连续性的静态标志"},
        {"id":"POI_DIR_W01","name":"断层高地红壁","category":"cliff","scale":"regional","center":[600,-6500],"visibilityMeters":2200,"assetKey":"SM_Rock_Cliff_Red","region":"DIR_W01","notes":"西轴线的红岩断层远景"},
        {"id":"POI_DIR_W02","name":"旧熔岩台阶门","category":"lava_terrace","scale":"regional","center":[-1900,-7300],"visibilityMeters":1900,"assetKey":"SM_Rock_Cliff_Red","region":"DIR_W02","notes":"重复使用火山地形语言但保持独立轮廓"},
        {"id":"POI_DIR_W03","name":"黑松浅峡石冢","category":"cairn","scale":"regional","center":[2200,-6900],"visibilityMeters":1500,"assetKey":"SM_Cairn_Stack","region":"DIR_W03","notes":"针林高地与西侧断层地貌的冷色连接点"},
    ]
    old_poi_ids = {p.get("id") for p in cfg.get("staticPois", [])}
    cfg["staticPois"] = cfg.get("staticPois", []) + [p for p in poi if p["id"] not in old_poi_ids]

    terraces = [
        {"name":"北中冰川观景台地","center":[6500,0],"radiusMeters":180,"elevationMeters":610,"reliefMeters":2.5,"strength":0.86,"biomeId":"B15"},
        {"name":"东中云雾林缘台地","center":[500,6500],"radiusMeters":210,"elevationMeters":230,"reliefMeters":2.5,"strength":0.86,"biomeId":"B03"},
        {"name":"东部雨林瀑口台地","center":[1800,7700],"radiusMeters":170,"elevationMeters":330,"reliefMeters":2.8,"strength":0.84,"biomeId":"B07"},
        {"name":"南中风蚀观景台地","center":[-6200,0],"radiusMeters":190,"elevationMeters":170,"reliefMeters":2.2,"strength":0.84,"biomeId":"B11"},
        {"name":"西中断层红壁台地","center":[600,-6500],"radiusMeters":200,"elevationMeters":540,"reliefMeters":3.0,"strength":0.82,"biomeId":"B16"},
        {"name":"西南熔岩阶台","center":[-1900,-7300],"radiusMeters":160,"elevationMeters":650,"reliefMeters":3.2,"strength":0.80,"biomeId":"B14"},
    ]
    old_terrace_names = {t.get("name") for t in tf.get("settlementTerraces", [])}
    tf["settlementTerraces"] = tf.get("settlementTerraces", []) + [t for t in terraces if t["name"] not in old_terrace_names]

    cfg["directionalDesign"] = {
        "version": 1,
        "purpose": "依据旧方案北/东/南/西方位语义填充四条轴线空白地形，仅用于静态地图建设。",
        "designRule": "重复使用既有 B01-B16 地形资产，通过高程、湿度、温度、脊线、浅槽、过渡带与静态地貌节点形成不同形状和游玩节奏。",
        "regions": specs,
        "drainage": drainage,
        "transitionBands": bands,
        "gates": gates,
        "landmarks": poi,
        "terrainTerraces": terraces,
    }


def apply():
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    infill_specs = build_infill_regions(cfg)
    directional_specs = build_directional_regions(cfg)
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
    cfg["infillDesign"] = {
        "version": 1,
        "purpose": "填充四大角落区域与中央王城之间的空白地带，形成连续可游玩的中尺度地形层。",
        "designRule": "优先复用既有 biome ID 与材质语言；通过中心、尺度、高程、湿度、道路和静态节点产生新的区域体验。",
        "regions": infill_specs,
        "coverage": "north, northeast, east, south, southeast, west and southwest interstitial bands",
    }
    cfg["directionalDesign"] = {
        "version": 1,
        "purpose": "依据旧方案北/东/南/西方位语义填充四条轴线空白地形，仅用于静态地图建设。",
        "designRule": "重复使用既有 B01-B16 地形资产，通过高程、湿度、温度、脊线、浅槽、过渡带与静态地貌节点形成不同形状和游玩节奏。",
        "regions": directional_specs,
    }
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
    apply_infill_content(cfg, infill_specs)
    apply_directional_content(cfg, directional_specs)
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"optimized {CONFIG}")


if __name__ == "__main__":
    apply()
