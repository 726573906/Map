# -*- coding: utf-8 -*-
"""Validate logical asset keys and all v3 static scene construction references."""
from __future__ import annotations
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
manifest = json.loads((ROOT / "Config" / "ue_asset_manifest.json").read_text(encoding="utf-8"))
scene = json.loads((ROOT / "Config" / "scene_build_config.json").read_text(encoding="utf-8"))
terrain = json.loads((ROOT / "Config" / "terrain_config.json").read_text(encoding="utf-8"))
all_ok = True


def check(ok, name, detail):
    global all_ok
    all_ok &= bool(ok)
    print(f"{'PASS' if ok else 'FAIL':4} | {name}: {detail}")


assets = manifest.get("assets", [])
shared = manifest.get("sharedAssets", [])
keys = [a["key"] for a in assets + shared]
index = {a["key"]: a for a in assets + shared}
check(manifest.get("version") == 3, "注册表版本", f"v{manifest.get('version')}")
check(len(keys) == len(set(keys)), "逻辑键唯一", f"{len(keys)} keys")
check(all(str(a.get("suggestedPath", "")).startswith("/Game/") for a in assets + shared), "建议路径", "all paths use /Game root")
check(all(str(a.get("placeholderPath", f"/Game/_World/_Placeholder/{a['key']}")).startswith("/Game/") for a in assets), "占位路径", "all placeholders resolvable")

packages = manifest.get("sceneAssetPackages", {})
check({"roads", "vegetation", "towns", "terrain"}.issubset(packages), "场景资产包", ", ".join(f"{k}:{len(v)}" for k,v in packages.items()))
package_keys = [a["key"] for values in packages.values() for a in values]
check(all(k in index for k in package_keys), "资产包引用", f"{len(package_keys)} package references registered")

terrain_roads = {r["name"] for r in terrain["roads"]}
scene_roads = set(scene["roads"]["profiles"])
check(scene_roads == terrain_roads, "道路配置覆盖", f"{len(scene_roads)}/{len(terrain_roads)} roads")

refs = []
for p in scene["roads"]["profiles"].values():
    refs.extend(p[k] for k in ("surfaceMaterialKey","surfaceMeshKey","structureKey","guardrailKey","milestoneKey","signKey","wearDecalKey"))
for p in scene["vegetation"]["profiles"].values():
    refs.extend(p["treeKeys"] + p["shrubKeys"] + p["groundKeys"] + p["supplementKeys"])
for town in scene["settlements"].values():
    refs.extend(town.get("assetKeys", []) + town.get("wallKeys", []))
    for district in town.get("districts", []): refs.extend(district.get("keys", []))
refs.extend(p.get("assetKey", "") for p in scene.get("staticDesign", {}).get("landmarks", []) if p.get("assetKey"))
refs.extend(s.get("assetKey", "") for s in scene.get("terrainConstruction", {}).get("bridgeTunnelSites", []) if s.get("assetKey"))
for override in scene.get("terrainConstruction", {}).get("roadEarthwork", []):
    refs.extend(override.get("assetKeys", []))
missing = sorted(set(refs) - set(index))
check(not missing, "场景逻辑引用", "all resolved" if not missing else ", ".join(missing))

check(len(scene["vegetation"]["profiles"]) == 16, "生态植被配置", f"{len(scene['vegetation']['profiles'])}/16 biomes")
check(len(scene["settlements"]) == 9, "城镇聚落配置", f"{len(scene['settlements'])} settlements")
check(len(scene.get("terrainConstruction", {}).get("gates", [])) >= 8, "地形通行门", f"{len(scene.get('terrainConstruction', {}).get('gates', []))} gates")
check(len(scene.get("terrainConstruction", {}).get("settlementTerraces", [])) == 9, "聚落建设台地", f"{len(scene.get('terrainConstruction', {}).get('settlementTerraces', []))}/9 terraces")
check(len(scene.get("terrainConstruction", {}).get("roadEarthwork", [])) == 4, "道路土方处置", f"{len(scene.get('terrainConstruction', {}).get('roadEarthwork', []))}/4 mountain segments")
check(len(scene.get("terrainConstruction", {}).get("waterGeometry", {}).get("waterBoundaries", [])) == 3, "湖泊闭合岸线", "3/3 water boundaries")
check(len(scene.get("terrainConstruction", {}).get("waterGeometry", {}).get("islandBoundaries", [])) == 13, "岛屿闭合岸线", "13/13 island boundaries")
check(len(scene.get("terrainConstruction", {}).get("waterGeometry", {}).get("depthProfiles", [])) == 3, "水深断面", "3/3 profiles")
in_bounds = all(abs(v) <= 8192 for t in scene["settlements"].values() for v in t["center"])
check(in_bounds, "聚落坐标", "all centers inside world bounds")

with (ROOT / "Data" / "scene_asset_catalog.csv").open(encoding="utf-8-sig", newline="") as f:
    rows = list(csv.DictReader(f))
check(len(rows) == len(index), "资产目录 CSV", f"{len(rows)} rows")

configured = sum(bool(a.get("uePath")) for a in assets + shared)
pending_required = sum(a.get("required", True) and not a.get("uePath") for a in assets + shared)
print(f"INFO | configured uePath: {configured}/{len(index)}; required entries still using suggested/placeholder: {pending_required}")
print("\nRESULT:", "PASS" if all_ok else "NEEDS_ADJUSTMENT")
raise SystemExit(0 if all_ok else 1)
