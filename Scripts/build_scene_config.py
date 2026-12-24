# -*- coding: utf-8 -*-
"""Generate machine-readable v3 static road, vegetation, landmark and settlement config."""
from __future__ import annotations
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "Config" / "scene_build_config.json"
CATALOG = ROOT / "Data" / "scene_asset_catalog.csv"
ROAD_CSV = ROOT / "Data" / "road_asset_profiles.csv"
VEG_CSV = ROOT / "Data" / "vegetation_profiles.csv"
TOWN_CSV = ROOT / "Data" / "settlement_layout.csv"
INFILL_CSV = ROOT / "Data" / "infill_region_design.csv"
DIRECTIONAL_CSV = ROOT / "Data" / "directional_region_design.csv"


def build():
    terrain = json.loads((ROOT / "Config" / "terrain_config.json").read_text(encoding="utf-8"))
    registry = json.loads((ROOT / "Config" / "ue_asset_manifest.json").read_text(encoding="utf-8"))
    index = {a["key"]: a for a in registry.get("assets", []) + registry.get("sharedAssets", [])}
    pcg = {}
    with (ROOT / "Data" / "pcg_biome_params.csv").open(encoding="utf-8-sig") as f:
        rows = [line for line in f if not line.startswith("#")]
    for r in csv.DictReader(rows):
        pcg[r["BiomeID"]] = r

    road_defaults = {
        "main": {"shoulderMeters": 1.25, "maxGradePct": 8, "speedMetersPerSec": 12, "treeExclusionMeters": 11, "grassExclusionMeters": 3.5},
        "secondary": {"shoulderMeters": .75, "maxGradePct": 12, "speedMetersPerSec": 8, "treeExclusionMeters": 8, "grassExclusionMeters": 2.5},
        "trail": {"shoulderMeters": .35, "maxGradePct": 18, "speedMetersPerSec": 4.5, "treeExclusionMeters": 4.5, "grassExclusionMeters": 1.5},
    }
    surfaces = {
        "Royal_Northwest": ("MI_Road_Gravel", "SM_Road_Gravel_Straight", "SM_Road_Bridge_Wood_24m", "forest approach; use wood guardrails"),
        "Royal_Northeast": ("MI_Road_Gravel", "SM_Road_Gravel_Straight", "SM_Road_Bridge_Stone_32m", "meadow ceremonial route"),
        "Royal_Southeast": ("MI_Road_Cobble", "SM_Road_Cobble_Straight", "SM_Road_Bridge_Stone_32m", "capital-to-lake trade road"),
        "Royal_Southwest": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Trestle_20m", "dry plateau caravan road"),
        "Greenbelt_Loop": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Bridge_Wood_24m", "early-game farm loop"),
        "Lake_North_Shore": ("MI_Road_Gravel", "SM_Road_Gravel_Straight", "SM_Road_Boardwalk_8m", "shore route; boardwalk below moisture .78 threshold"),
        "Ashland_Scenic": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Trestle_20m", "optional high-risk overlook"),
        "Alpine_Pass": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Trestle_20m", "mountain trail; switchbacks and cairns"),
        "Meadow_Loop": ("MI_Road_Gravel", "SM_Road_Gravel_Straight", "SM_Road_Bridge_Wood_24m", "meadow and rainforest edge loop"),
        "Lake_Wetland_Link": ("MI_Road_Boardwalk", "SM_Road_Boardwalk_8m", "SM_Road_Boardwalk_8m", "wetland boardwalk to raised stilt village"),
        "Lake_East_Cliff": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Trestle_20m", "lake east cliff and outlet trail"),
        "Canyon_Rim_Loop": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Trestle_20m", "red canyon rim trail"),
        "Rainforest_Ridge": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Bridge_Wood_24m", "rainforest ridge overlook trail"),
        "Infill_North_Ring": ("MI_Road_Gravel", "SM_Road_Gravel_Straight", "SM_Road_Bridge_Wood_24m", "north watershed infill loop"),
        "Infill_East_Arc": ("MI_Road_Gravel", "SM_Road_Gravel_Straight", "SM_Road_Bridge_Wood_24m", "east windmill hill loop"),
        "Infill_South_Trade": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Bridge_Stone_32m", "south alluvial trade route"),
        "Infill_West_Trade": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Trestle_20m", "west gravel basin trade route"),
        "Infill_Wetland_Link": ("MI_Road_Boardwalk", "SM_Road_Boardwalk_8m", "SM_Road_Boardwalk_8m", "delta wetland foot link"),
        "Infill_East_Ridge": ("MI_Road_Dirt", "SM_Road_Dirt_Straight", "SM_Road_Trestle_20m", "east ridge trail"),
    }
    road_profiles = {}
    for road in terrain["roads"]:
        material, mesh, structure, note = surfaces[road["name"]]
        d = dict(road_defaults[road["type"]])
        d.update({
            "roadType": road["type"], "widthMeters": road["widthMeters"], "closed": road.get("closed", False),
            "pathSource": "Data/road_paths.csv", "surfaceMaterialKey": material, "surfaceMeshKey": mesh,
            "structureKey": structure, "guardrailKey": "SM_Road_Guardrail_Stone" if "Southeast" in road["name"] else "SM_Road_Guardrail_Wood",
            "milestoneKey": "SM_Road_Milestone", "signKey": "SM_Road_Signpost", "wearDecalKey": "MI_Road_Rut_Decal",
            "milestoneSpacingMeters": 500, "signAtJunctions": True, "rvtBlend": True, "notes": note,
        })
        road_profiles[road["name"]] = d

    biome_names = {}
    biome_assets = {}
    for region in terrain["regions"]:
        bid = region["id"]
        if bid in biome_names or bid == "B00":
            continue
        biome_names[bid] = region["name"]
        biome_assets[bid] = region["assets"]
    supplement = {
        "B01": ["SM_Grass_Transition_Meadow", "SM_Tree_Oak_VariantB"],
        "B02": ["SM_Grass_Transition_Meadow", "SM_Tree_Willow_VariantB"],
        "B03": ["SM_Tree_Oak_VariantB", "SM_Grass_Transition_Meadow"],
        "B04": ["SM_Tree_Willow_VariantB", "SM_Reed_Bank_Cluster", "SM_Rock_Riprap_Small"],
        "B05": ["SM_Tree_Spruce_Snow_VariantB"], "B06": ["SM_Tree_Pine_Tall_VariantB"],
        "B07": ["SM_Tree_Rain_Canopy_VariantB"],
        "B08": ["SM_Tree_Willow_VariantB", "SM_Reed_Bank_Cluster", "SM_Rock_Riprap_Small"],
        "B09": ["SM_Grass_Transition_Dry"], "B10": ["SM_Reed_Bank_Cluster"],
        "B11": ["SM_Grass_Transition_Meadow"], "B12": ["SM_Grass_Transition_Dry"],
        "B13": ["SM_Grass_Transition_Dry"], "B14": [], "B15": ["SM_Tree_Spruce_Snow_VariantB"],
        "B16": ["SM_Grass_Transition_Dry"],
    }
    vegetation = {}
    for bid, name in biome_names.items():
        row = pcg.get(bid, {})
        assets = biome_assets[bid]
        vegetation[bid] = {
            "name": name,
            "pcgGraph": row.get("PCGGraph", "PCG_Biome_Main"),
            "treeKeys": [] if assets.get("tree") in (None, "None") else [assets.get("tree")],
            "shrubKeys": [] if assets.get("shrub") in (None, "None") else [assets.get("shrub")],
            "groundKeys": [] if assets.get("grass") in (None, "None") else [assets.get("grass")],
            "supplementKeys": supplement.get(bid, []),
            "treeDensityPerSqm": float(row.get("PointDensity", 0) or 0),
            "treeMinDistanceMeters": float(row.get("MinDistance_m", 1.6) or 1.6),
            "scaleRange": [float(row.get("MinScale", 1) or 1), float(row.get("MaxScale", 1) or 1)],
            "maxSlopeDegrees": float(row.get("SlopeFilterMaxDeg", 30) or 30),
            "endCullCm": float(row.get("EndCullCm", 6000) or 6000),
            "roadExclusionMeters": max(6, float(row.get("ExclusionRadius_m", 8) or 8)),
            "buildingExclusionMeters": 14, "riverBankExclusionMeters": 4 if bid in ("B04", "B08", "B10") else 9,
            "clusterAreaSqm": {"shrub": 100, "grass": 36}, "seed": 20261121,
        }

    settlements = {
        "Capital": {"type": "capital", "center": [0,0], "radiusMeters": 900, "dataLayer": "DL_Biome_Capital", "populationBudget": 120,
            "districts": [
                {"name":"Royal","center":[280,0],"radius":280,"keys":["SM_Palace_Main","SM_Capital_Spire","SM_Town_Barracks"]},
                {"name":"Market","center":[0,160],"radius":260,"keys":["SM_Town_Plaza_Stone","SM_Town_Market_Stall","SM_Town_Fountain","SM_Shop_A","SM_Shop_B","SM_Shop_C"]},
                {"name":"Residential","center":[-180,260],"radius":340,"keys":["SM_House_T1","SM_House_T2","SM_House_T3","SM_House_T4","SM_Town_Lamp"]},
                {"name":"CraftAndStable","center":[-220,-260],"radius":260,"keys":["SM_Town_Stable","SM_Town_Well","SM_Town_Road_8m"]},
            ], "wallKeys":["SM_Wall_Seg_20m","SM_Gatehouse"], "roadProfile":"Royal_Southeast"},
        "WestRiverPort": {"type":"river_port","center":[0,-1450],"radiusMeters":260,"dataLayer":"DL_Town_RiverPort","populationBudget":24,"assetKeys":["SM_Town_Dock_River","SM_Dock_Wood","SM_Town_Market_Stall","SM_Village_House_B"],"roadProfile":"Greenbelt_Loop"},
        "GreenfieldFarm": {"type":"farm_village","center":[1200,900],"radiusMeters":320,"dataLayer":"DL_Town_Farm","populationBudget":28,"assetKeys":["SM_Farmhouse","SM_Village_House_A","SM_Village_Barn","SM_Windmill","SM_Village_Fence","SM_Town_Well"],"roadProfile":"Greenbelt_Loop"},
        "BlackpineCamp": {"type":"forest_camp","center":[3300,-2200],"radiusMeters":180,"dataLayer":"DL_Town_ForestCamp","populationBudget":12,"assetKeys":["SM_Forest_Camp","SM_Mountain_Shelter","SM_Town_Well"],"roadProfile":"Royal_Northwest"},
        "MeadowHamlet": {"type":"meadow_village","center":[4300,3600],"radiusMeters":260,"dataLayer":"DL_Town_Meadow","populationBudget":20,"assetKeys":["SM_Village_House_A","SM_Village_Barn","SM_Barn_Open","SM_Town_Well"],"roadProfile":"Royal_Northeast"},
        "NorthLakePort": {"type":"lake_port","center":[-2900,3000],"radiusMeters":300,"dataLayer":"DL_Town_LakePort","populationBudget":30,"assetKeys":["SM_Lake_Pier","SM_Fish_Market","SM_Dock_Stone","SM_Net_Rack","SM_Village_House_B"],"roadProfile":"Royal_Southeast"},
        "SwampStiltVillage": {"type":"swamp_village","center":[-6100,3900],"radiusMeters":220,"dataLayer":"DL_Town_Swamp","populationBudget":14,"assetKeys":["SM_Swamp_Hut","SM_Road_Boardwalk_8m","SM_FishHut"],"roadProfile":"Lake_Wetland_Link"},
        "AshlandOutpost": {"type":"plateau_outpost","center":[-3900,-2200],"radiusMeters":180,"dataLayer":"DL_Town_Ashland","populationBudget":10,"assetKeys":["SM_Desert_Caravan_Camp","SM_Watchtower_Wood","SM_Well_Stone"],"roadProfile":"Royal_Southwest"},
        "AlpineRefuge": {"type":"alpine_refuge","center":[5000,-4500],"radiusMeters":140,"dataLayer":"DL_Town_Alpine","populationBudget":6,"assetKeys":["SM_Mountain_Shelter","SM_Cairn_Stack"],"roadProfile":"Alpine_Pass"},
        "NorthSpruceWaystation": {"type":"foothill_village","center":[2700,-1200],"radiusMeters":220,"dataLayer":"DL_Town_InfillNorth","populationBudget":14,"assetKeys":["SM_Village_House_A","SM_Village_Barn","SM_Tree_Pine_Tall","SM_Town_Well","SM_Road_Signpost"],"roadProfile":"Infill_North_Ring"},
        "EastWindmillHamlet": {"type":"hill_village","center":[2850,3500],"radiusMeters":260,"dataLayer":"DL_Town_InfillEast","populationBudget":18,"assetKeys":["SM_Farmhouse","SM_Windmill","SM_Village_Fence","SM_Village_House_A","SM_Town_Well"],"roadProfile":"Infill_East_Arc"},
        "SouthDeltaMarket": {"type":"river_village","center":[-2800,850],"radiusMeters":250,"dataLayer":"DL_Town_InfillSouth","populationBudget":18,"assetKeys":["SM_Village_House_B","SM_Town_Dock_River","SM_Town_Market_Stall","SM_Road_Bridge_Stone_32m","SM_Town_Well"],"roadProfile":"Infill_South_Trade"},
        "WestStonewayCamp": {"type":"caravan_waystation","center":[-1450,-3100],"radiusMeters":210,"dataLayer":"DL_Town_InfillWest","populationBudget":12,"assetKeys":["SM_Desert_Caravan_Camp","SM_Well_Stone","SM_Watchtower_Wood","SM_Village_House_B","SM_Road_Milestone"],"roadProfile":"Infill_West_Trade"},
    }

    config = {
        "version": 3, "title": "OpenWorld v3 static scene construction config", "assetRegistry": "Config/ue_asset_manifest.json",
        "assetResolutionOrder": ["uePath", "suggestedPath", "placeholderPath"],
        "dataSources": {
            "terrain":"Config/terrain_config.json", "roads":"Data/road_paths.csv", "water":"Data/water_splines.csv",
            "staticPois":"Data/static_poi_layout.csv", "terrainGates":"Data/terrain_gates.csv", "bridgeTunnelSites":"Data/bridge_tunnel_sites.csv",
            "settlementTerraces":"Data/settlement_terraces.csv", "tertiaryDrainage":"Data/tertiary_drainage.csv",
            "transitionBands":"Data/terrain_transition_bands.csv", "roadEarthwork":"Data/road_earthwork_overrides.csv", "lakeShorelines":"Data/lake_shoreline_splines.csv", "islandShorelines":"Data/island_shoreline_splines.csv", "waterDepthProfiles":"Data/water_depth_profiles.csv", "pcg":"Data/pcg_biome_params.csv"
            ,"infillRegions":"Data/infill_region_design.csv"
            ,"directionalRegions":"Data/directional_region_design.csv"
        },
        "roads": {"profiles": road_profiles, "global": {"rvtBlend": True, "nanite": True, "collision":"BlockAll", "navmesh":True, "cutFillWarningMeters":8}},
        "vegetation": {"profiles": vegetation, "global": {"transitionGraphKey":"PCG_Sub_Transition_Blend", "exclusionGraphKey":"PCG_Road_Exclusion", "useHISM":True, "alignLandscapeComponent":True}},
        "settlements": settlements,
        "terrainGuidance": terrain.get("terrainGuidance", {}),
        "terrainConstruction": {
            "gates": terrain.get("terrainGates", []),
            "bridgeTunnelSites": terrain.get("bridgeTunnelSites", []),
            "roadEarthwork": terrain.get("roadEarthwork", []),
            "waterGeometry": terrain.get("shorelineDesign", {}),
            "tertiaryDrainage": terrain.get("tertiaryDrainage", []),
            "transitionBands": terrain.get("terrainTransitionBands", []),
            "settlementTerraces": terrain.get("terrainFeaturesV2", {}).get("settlementTerraces", []),
            "infillDesign": terrain.get("infillDesign", {}),
            "notes": "静态地形建设约束与几何设计数据；不包含运行时行为。",
        },
        "staticDesign": {
            "landmarks": terrain.get("staticPois", []),
            "regionalDesignDocuments": {
                "overview": "五大区域独立设计总览_v3.md",
                "center": "区域设计_00_中央王城圈_v3.md",
                "northwest": "区域设计_01_西北霜牙雪域_v3.md",
                "northeast": "区域设计_02_东北翠河草甸雨林_v3.md",
                "southwest": "区域设计_03_西南赤烬火山峡谷_v3.md",
                "southeast": "区域设计_04_东南千岛湖湿地_v3.md",
            },
            "overallDesignImage": "整体地图构建预览_v5.png",
            "notes": "静态地图构图数据；不包含任务、战斗或 NPC 行为。",
            "infillRegions": terrain.get("infillDesign", {}),
            "directionalRegions": terrain.get("directionalDesign", {}),
        },
    }
    OUT.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    with CATALOG.open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["key","category","type","package","required","status","uePath","suggestedPath","placeholderPath","notes"]
        w = csv.DictWriter(f, fields); w.writeheader()
        for a in sorted(index.values(), key=lambda x: (x.get("category", ""), x["key"])):
            w.writerow({k: a.get(k, "") for k in fields})
    with ROAD_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["RoadID","Type","Width_m","MaxGradePct","SurfaceMaterialKey","SurfaceMeshKey","StructureKey","GuardrailKey","TreeExclusion_m","GrassExclusion_m","Notes"]
        w = csv.DictWriter(f, fields); w.writeheader()
        for name, p in road_profiles.items():
            w.writerow({"RoadID":name,"Type":p["roadType"],"Width_m":p["widthMeters"],"MaxGradePct":p["maxGradePct"],"SurfaceMaterialKey":p["surfaceMaterialKey"],"SurfaceMeshKey":p["surfaceMeshKey"],"StructureKey":p["structureKey"],"GuardrailKey":p["guardrailKey"],"TreeExclusion_m":p["treeExclusionMeters"],"GrassExclusion_m":p["grassExclusionMeters"],"Notes":p["notes"]})
    with VEG_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["BiomeID","BiomeName","PCGGraph","TreeKeys","ShrubKeys","GroundKeys","SupplementKeys","TreeDensityPerSqm","MinDistance_m","MinScale","MaxScale","MaxSlopeDeg","EndCullCm","RoadExclusion_m","BuildingExclusion_m","RiverBankExclusion_m","Seed"]
        w = csv.DictWriter(f, fields); w.writeheader()
        for bid, p in vegetation.items():
            w.writerow({"BiomeID":bid,"BiomeName":p["name"],"PCGGraph":p["pcgGraph"],"TreeKeys":"|".join(p["treeKeys"]),"ShrubKeys":"|".join(p["shrubKeys"]),"GroundKeys":"|".join(p["groundKeys"]),"SupplementKeys":"|".join(p["supplementKeys"]),"TreeDensityPerSqm":p["treeDensityPerSqm"],"MinDistance_m":p["treeMinDistanceMeters"],"MinScale":p["scaleRange"][0],"MaxScale":p["scaleRange"][1],"MaxSlopeDeg":p["maxSlopeDegrees"],"EndCullCm":p["endCullCm"],"RoadExclusion_m":p["roadExclusionMeters"],"BuildingExclusion_m":p["buildingExclusionMeters"],"RiverBankExclusion_m":p["riverBankExclusionMeters"],"Seed":p["seed"]})
    with TOWN_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["SettlementID","Type","CenterX_m","CenterY_m","Radius_m","PopulationBudget","DataLayer","RoadProfile","AssetKeys"]
        w = csv.DictWriter(f, fields); w.writeheader()
        for sid, p in settlements.items():
            town_keys = list(p.get("assetKeys", [])) + list(p.get("wallKeys", []))
            for district in p.get("districts", []): town_keys.extend(district.get("keys", []))
            w.writerow({"SettlementID":sid,"Type":p["type"],"CenterX_m":p["center"][0],"CenterY_m":p["center"][1],"Radius_m":p["radiusMeters"],"PopulationBudget":p["populationBudget"],"DataLayer":p["dataLayer"],"RoadProfile":p["roadProfile"],"AssetKeys":"|".join(dict.fromkeys(town_keys))})
    with INFILL_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["InfillID","BiomeID","Name","CenterX_m","CenterY_m","SizeX_m","SizeY_m","Radius_m","ElevationMin_m","ElevationMax_m","Moisture","TemperatureC","RotationDeg","Blend_m","Landform","Function","Content"]
        w = csv.DictWriter(f, fields); w.writeheader()
        for r in terrain.get("infillDesign", {}).get("regions", []):
            w.writerow({"InfillID":r.get("infillId",""),"BiomeID":r.get("id",""),"Name":r.get("name",""),"CenterX_m":r.get("center",[0,0])[0],"CenterY_m":r.get("center",[0,0])[1],"SizeX_m":r.get("size",[0,0])[0],"SizeY_m":r.get("size",[0,0])[1],"Radius_m":r.get("radius",0),"ElevationMin_m":r.get("elevation",[0,0])[0],"ElevationMax_m":r.get("elevation",[0,0])[1],"Moisture":r.get("moisture",0),"TemperatureC":r.get("temperatureC",0),"RotationDeg":r.get("rotationDeg",0),"Blend_m":r.get("blendMeters",0),"Landform":r.get("landform", ""),"Function":r.get("function", ""),"Content":"|".join(r.get("content", []))})
    with DIRECTIONAL_CSV.open("w", encoding="utf-8-sig", newline="") as f:
        fields = ["DirectionID","Direction","BiomeID","Name","CenterX_m","CenterY_m","SizeX_m","SizeY_m","Radius_m","ElevationMin_m","ElevationMax_m","Moisture","TemperatureC","RotationDeg","Blend_m","Landform","Function","Content","Connections"]
        w = csv.DictWriter(f, fields); w.writeheader()
        for r in terrain.get("directionalDesign", {}).get("regions", []):
            w.writerow({"DirectionID":r.get("directionId",""),"Direction":r.get("direction",""),"BiomeID":r.get("id",""),"Name":r.get("name",""),"CenterX_m":r.get("center",[0,0])[0],"CenterY_m":r.get("center",[0,0])[1],"SizeX_m":r.get("size",[0,0])[0],"SizeY_m":r.get("size",[0,0])[1],"Radius_m":r.get("radius",0),"ElevationMin_m":r.get("elevation",[0,0])[0],"ElevationMax_m":r.get("elevation",[0,0])[1],"Moisture":r.get("moisture",0),"TemperatureC":r.get("temperatureC",0),"RotationDeg":r.get("rotationDeg",0),"Blend_m":r.get("blendMeters",0),"Landform":r.get("landform", ""),"Function":r.get("function", ""),"Content":"|".join(r.get("content", [])),"Connections":"|".join(r.get("connections", []))})
    print(f"wrote {OUT}, asset/road/vegetation/settlement CSVs")


if __name__ == "__main__":
    build()
