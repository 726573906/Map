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
            {"name":"北湖港避风台地","center":[-2900,3000],"radiusMeters":390,"elevationMeters":49,"reliefMeters":2.5,"strength":0.96,"biomeId":"B04"},
            {"name":"沼泽村泥炭岛","center":[-6100,3900],"radiusMeters":280,"elevationMeters":47,"reliefMeters":2.0,"strength":0.98,"biomeId":"B10"},
            {"name":"高山避难所背风台地","center":[5000,-4500],"radiusMeters":190,"elevationMeters":606,"reliefMeters":3.5,"strength":0.94,"biomeId":"B15"},
            {"name":"灰烬哨站台地","center":[-3900,-2200],"radiusMeters":220,"elevationMeters":118,"reliefMeters":3.0,"strength":0.88,"biomeId":"B13"},
        ]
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
