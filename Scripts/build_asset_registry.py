# -*- coding: utf-8 -*-
"""Upgrade the UE asset manifest with v3 road, vegetation, settlement and landmark packages."""
from __future__ import annotations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "Config" / "ue_asset_manifest.json"


def ref(key, category, package, notes, required=True):
    root = {
        "road": "/Game/_World/Roads",
        "vegetation": "/Game/_World/Vegetation",
        "town": "/Game/_World/Towns",
        "water": "/Game/_World/Water",
        "vfx": "/Game/_World/FX",
        "audio": "/Game/_World/Audio",
        "pcg": "/Game/_World/PCG",
        "terrain": "/Game/_World/Terrain",
    }[category]
    return {
        "key": key,
        "category": category,
        "type": "StaticMesh" if key.startswith("SM_") else ("MaterialInstance" if key.startswith("MI_") else ("Texture2D" if key.startswith("T_") else ("DataAsset" if key.startswith("DA_") else "Blueprint"))),
        "package": package,
        "uePath": "",
        "suggestedPath": f"{root}/{key}",
        "placeholderPath": f"/Game/_World/_Placeholder/{key}",
        "status": "pending",
        "required": required,
        "notes": notes,
    }


def apply():
    data = json.loads(PATH.read_text(encoding="utf-8"))
    data["version"] = 3
    data["title"] = "UE 资产路径配置清单 · OpenWorld_16K_CentralCapital v3"
    data["generatedFrom"] = "Config/terrain_config.json v3 + Scripts/build_asset_registry.py"
    data["categoryDirs"].update({
        "town": "/Game/_World/Towns",
        "road": "/Game/_World/Roads",
        "fx": "/Game/_World/FX",
        "audio": "/Game/_World/Audio",
        "pcg": "/Game/_World/PCG",
        "terrain": "/Game/_World/Terrain",
    })
    data["pathPolicy"] = {
        "sourceField": "uePath",
        "fallbackOrder": ["uePath", "suggestedPath", "placeholderPath"],
        "emptyUePathMeans": "use suggestedPath when a real asset exists, otherwise use placeholderPath",
        "neverEdit": ["Config/terrain_config.json assets.*", "Scripts/build_open_world.py hardcoded paths"],
    }

    existing = {a["key"]: a for a in data.get("assets", [])}
    packages = {
        "roads": [
            ref("SM_Road_Cobble_Straight", "road", "main_city", "8m cobble road segment; RVT-ready"),
            ref("SM_Road_Gravel_Straight", "road", "main_gravel", "8m gravel segment for Royal roads"),
            ref("SM_Road_Dirt_Straight", "road", "secondary", "5m dirt segment for farm and forest routes"),
            ref("SM_Road_Bridge_Stone_32m", "road", "bridge", "32m stone bridge for main river crossings"),
            ref("SM_Road_Bridge_Wood_24m", "road", "bridge", "24m wood bridge for grassland tributaries"),
            ref("SM_Road_Boardwalk_8m", "road", "wetland", "modular wetland boardwalk; snap every 8m"),
            ref("SM_Road_Trestle_20m", "road", "cliff", "20m trestle for canyon/mesa gaps"),
            ref("SM_Road_Tunnel_Mouth", "road", "cliff", "tunnel entrance paired with TUNNEL_OR_CUT markers"),
            ref("SM_Road_Guardrail_Wood", "road", "safety", "wood guardrail for river and forest routes"),
            ref("SM_Road_Guardrail_Stone", "road", "safety", "stone guardrail for city approaches"),
            ref("SM_Road_Milestone", "road", "dressing", "500m route marker; left/right variants optional"),
            ref("SM_Road_Signpost", "road", "dressing", "junction sign; text supplied by data table"),
            ref("MI_Road_Rut_Decal", "road", "decals", "road wear decal; reads RVT"),
            ref("MI_Road_Edge_Dust", "road", "decals", "dry road edge blend for arid routes"),
            ref("MI_Road_Boardwalk", "road", "wetland", "boardwalk surface material for wetland paths"),
            ref("NS_Road_Dust", "vfx", "dressing", "dust puff spawned by horse/cart traversal", required=False),
        ],
        "vegetation": [
            ref("SM_Tree_Oak_VariantB", "vegetation", "B01_B03", "second oak silhouette for farmland/foothill breakup"),
            ref("SM_Tree_Spruce_Snow_VariantB", "vegetation", "B05_B15", "short wind-bent spruce for treeline"),
            ref("SM_Tree_Pine_Tall_VariantB", "vegetation", "B06", "leaning pine for forest edge"),
            ref("SM_Tree_Rain_Canopy_VariantB", "vegetation", "B07", "broad canopy variant for three-layer jungle"),
            ref("SM_Tree_Willow_VariantB", "vegetation", "B04_B08", "low willow for shore readability"),
            ref("SM_Grass_Transition_Meadow", "vegetation", "transition", "shared grass for B01/B02/B11 blends"),
            ref("SM_Grass_Transition_Dry", "vegetation", "transition", "shared dry grass for B12/B13/B16 blends"),
            ref("SM_Reed_Bank_Cluster", "vegetation", "water_edge", "clustered reed card; excluded from water spline"),
            ref("SM_Rock_Riprap_Small", "vegetation", "water_edge", "small bank stones for river/lake transition"),
            ref("PCG_Sub_Transition_Blend", "pcg", "transition", "cross-biome density fade graph"),
            ref("PCG_Road_Exclusion", "pcg", "road", "road/water/building exclusion graph"),
        ],
        "towns": [
            ref("SM_Town_Road_8m", "town", "capital", "city street spline module"),
            ref("SM_Town_Plaza_Stone", "town", "capital", "modular square; 20m tile"),
            ref("SM_Town_Market_Stall", "town", "capital", "market stall; 4 color variants recommended"),
            ref("SM_Town_Lamp", "town", "capital", "street lamp with emissive and light socket"),
            ref("SM_Town_Fountain", "town", "capital", "central plaza landmark"),
            ref("SM_Town_Stable", "town", "capital", "stable for horse/vehicle gameplay"),
            ref("SM_Town_Barracks", "town", "capital", "guard barracks / quest hub"),
            ref("SM_Town_Dock_River", "town", "river_port", "river port module; keep 1325m+ from capital center"),
            ref("SM_Town_Well", "town", "village", "village water point"),
            ref("SM_Village_House_A", "town", "village", "farm/grassland house"),
            ref("SM_Village_House_B", "town", "village", "wetland/forest house"),
            ref("SM_Village_Barn", "town", "village", "barn for B01/B02"),
            ref("SM_Village_Fence", "town", "village", "snap fence segment 4m"),
            ref("SM_Lake_Pier", "town", "lake_port", "lake pier module; waterline aligned"),
            ref("SM_Fish_Market", "town", "lake_port", "lake fishing market"),
            ref("SM_Swamp_Hut", "town", "swamp", "raised hut for B10"),
            ref("SM_Forest_Camp", "town", "forest", "B06 camp / save point"),
            ref("SM_Desert_Caravan_Camp", "town", "desert", "B12/B13 caravan camp"),
            ref("SM_Mountain_Shelter", "town", "alpine", "B05/B15 shelter and respawn point"),
        ],
        "landmarks": [
            ref("SM_Volcano_Cone", "water", "landmark", "global volcanic skyline proxy"),
            ref("SM_AncientTree_Giant", "vegetation", "landmark", "global lake-island tree landmark"),
            ref("SM_Rock_Arch_Large", "vegetation", "landmark", "natural pass and canyon gate"),
            ref("BP_Waterfall_Large", "water", "landmark", "large static waterfall composition"),
            ref("SM_Watchtower_Stone", "town", "landmark", "stone observation ruin"),
            ref("SM_Lighthouse_Stone", "town", "landmark", "lake navigation landmark"),
            ref("SM_Watermill", "town", "landmark", "farm irrigation watermill"),
            ref("SM_Overlook_Wood", "town", "landmark", "wooden scenic overlook"),
            ref("SM_Rock_Cliff_Red", "vegetation", "landmark", "red canyon cliff composition"),
            ref("SM_Rock_Spire_A", "vegetation", "landmark", "wind-eroded rock spire cluster"),
            ref("SM_Island_Shrine", "town", "landmark", "small island shrine kit"),
            ref("SM_Cliff_Stairs", "road", "cliff", "modular cliff stair path"),
        ],
        "terrain": [
            ref("T_Slope_2K", "terrain", "guidance", "2048 slope guidance map for road and building filters"),
            ref("T_Curvature_2K", "terrain", "guidance", "terrain curvature map for ridge and valley masks"),
            ref("T_Roughness_2K", "terrain", "guidance", "terrain roughness map for rock and scrub breakup"),
            ref("T_Buildable_2K", "terrain", "guidance", "static construction suitability mask"),
            ref("T_Floodplain_2K", "terrain", "guidance", "flood and saturated ground mask"),
            ref("T_Geology_2K", "terrain", "guidance", "geology class mask for material and rock placement"),
            ref("DA_Terrain_Gates", "terrain", "design_data", "named passes, saddles and regional gates"),
            ref("DA_Bridge_Tunnel_Sites", "terrain", "design_data", "bridge, tunnel, trestle and boardwalk site data"),
            ref("DA_Settlement_Terraces", "terrain", "design_data", "nine settlement buildable terrace definitions"),
            ref("DA_Tertiary_Drainage", "terrain", "design_data", "tertiary creeks, dry washes and wetland channels"),
            ref("DA_Terrain_Transition_Bands", "terrain", "design_data", "biome and geological transition spines"),
            ref("DA_Road_Earthwork_Overrides", "terrain", "design_data", "four mountain-road tunnel, switchback, trestle and retaining-wall treatment segments"),
            ref("DA_Lake_Shorelines", "terrain", "design_data", "closed lake shoreline spline data for three lakes"),
            ref("DA_Island_Shorelines", "terrain", "design_data", "closed shoreline spline data for thirteen islands"),
            ref("DA_Water_Depth_Profiles", "terrain", "design_data", "shore-to-deep-water cross sections for all lakes"),
            ref("SM_RetainingWall_Short", "terrain", "earthwork", "short modular retaining wall for roads and settlement pads"),
            ref("SM_RetainingWall_Long", "terrain", "earthwork", "long retaining wall segment for terraces"),
            ref("SM_River_Culvert_Stone", "terrain", "hydrology", "stone culvert for farmland drainage"),
            ref("SM_River_Culvert_Wood", "terrain", "hydrology", "wood culvert for forest and wetland crossings"),
            ref("SM_Talus_Scree_Large", "terrain", "geology", "large talus fan and scree slope"),
            ref("SM_AlluvialFan_Rock", "terrain", "geology", "alluvial fan rock cluster"),
            ref("SM_Avalanche_Chute", "terrain", "alpine", "avalanche chute static landform"),
            ref("SM_Snowline_RockBand", "terrain", "alpine", "snowline transition rock band"),
            ref("SM_RedRock_LayeredWall", "terrain", "arid", "layered red mesa wall"),
            ref("SM_Basalt_Cliff_Slab", "terrain", "volcanic", "basalt cliff slab for volcano edges"),
            ref("SM_Volcanic_Ash_Bank", "terrain", "volcanic", "ash bank and tephra shelf"),
            ref("SM_River_Gravel_Bar", "terrain", "hydrology", "river gravel bar and delta sediment"),
            ref("SM_Mudflat_Wetland", "terrain", "wetland", "mudflat and peat shoreline tile"),
            ref("SM_Lake_Island_Shore", "terrain", "lake", "modular island shallow shoreline"),
            ref("SM_Lake_Island_Rock", "terrain", "lake", "rocky island shore module"),
            ref("SM_Lake_Cove_Rock", "terrain", "lake", "harbor cove and lake headland rock"),
            ref("SM_DryWash_Channel", "terrain", "arid", "seasonal dry wash channel module"),
            ref("SM_Wetland_Channel_Bank", "terrain", "wetland", "marsh channel bank and peat edge"),
        ],
    }
    data["sceneAssetPackages"] = packages

    # Keep one canonical record per key. Existing user-entered uePath values win.
    merged = dict(existing)
    for package in packages.values():
        for item in package:
            old = merged.get(item["key"])
            if old:
                item["uePath"] = old.get("uePath", "")
                item["status"] = old.get("status", "pending")
            merged[item["key"]] = item
    data["assets"] = sorted(merged.values(), key=lambda x: (x.get("category", ""), x["key"]))
    data["sharedAssets"] = data.get("sharedAssets", [])
    data["summary"].update({"version": 3, "uniqueAssets": len(data["assets"]), "scenePackages": {k: len(v) for k, v in packages.items()}})
    data["usage"] = [
        "所有场景资产使用逻辑 key，不在关卡蓝图中硬编码 /Game 路径",
        "把真实 UE 对象路径填入 assets[].uePath；脚本按 uePath → suggestedPath → placeholderPath 回退",
        "道路/植被/城镇包分别通过 sceneAssetPackages.roads / vegetation / towns 查询",
        "路径变更只修改本文件并运行 Scripts/validate_asset_registry.py",
    ]
    PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"updated {PATH}: {len(data['assets'])} canonical assets")


if __name__ == "__main__":
    apply()
