"""Validate v2 organic-watershed terrain outputs and gameplay invariants."""
from __future__ import annotations

import csv
import json
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "Config" / "terrain_config.json").read_text(encoding="utf-8"))
OUT = ROOT / CFG["output"]["directory"]
N = int(CFG["world"]["resolution"])
ok_all = True


def check(ok, label, detail):
    global ok_all
    ok_all = ok_all and bool(ok)
    print(f"{'PASS' if ok else 'FAIL':4} | {label}: {detail}")


def png_info(path: Path):
    raw = path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat = 8, bytearray()
    width = height = depth = color = None
    while pos + 12 <= len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        kind = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            width, height, depth, color = struct.unpack(">IIBB", data[:10])
        elif kind == b"IDAT":
            idat.extend(data)
        elif kind == b"IEND":
            break
        pos += 12 + length
    decoded = zlib.decompress(idat)
    return width, height, depth, color, decoded


for name in (CFG["output"]["heightFile"], CFG["output"]["moistureFile"], CFG["output"]["temperatureFile"]):
    w, h, depth, color, raw = png_info(OUT / name)
    stride = 1 + N * 2
    check((w, h, depth, color) == (N, N, 16, 0), name, f"{w}x{h}, {depth}-bit grayscale")
    check(len(raw) == stride * N and all(raw[r * stride] == 0 for r in range(N)), name + " filters", "decoded size and row filters valid")

check(CFG["version"] == 2 and CFG["world"].get("terrainModel") == "organic_watershed_v2", "配置版本", f"v{CFG['version']} organic_watershed_v2")
check(len(CFG["regions"]) == 39, "区域实例", f"{len(CFG['regions'])} / 39")
check(len(CFG["rivers"]) == 4, "水系数量", f"{len(CFG['rivers'])} / 4")
check(len(CFG["roads"]) == 7, "景观道路", f"{len(CFG['roads'])} / 7")

main = [r for r in CFG["rivers"] if r["role"] == "main"]
check(len(main) == 2 and main[0]["waypoints"][0] == main[1]["waypoints"][0], "主河同源", str(main[0]["waypoints"][0]))
for river in CFG["rivers"]:
    surfaces = river["surfaceMeters"]
    descending = len(surfaces) == len(river["waypoints"]) and all(a > b for a, b in zip(surfaces, surfaces[1:]))
    check(descending, river["name"] + " 纵坡", f"{surfaces[0]:.0f}m -> {surfaces[-1]:.0f}m")
    check(river["valleyWidthMeters"] > river["widthMeters"] * 3, river["name"] + " 河谷", f"water {river['widthMeters']}m / valley {river['valleyWidthMeters']}m")


def dist_seg(px, py, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    q = max(0.0, min(1.0, ((px - a[0]) * vx + (py - a[1]) * vy) / max(vx * vx + vy * vy, 1e-9)))
    return math.hypot(px - (a[0] + vx * q), py - (a[1] + vy * q))


city_clear = min(dist_seg(0, 0, a, b) for r in CFG["rivers"] for a, b in zip(r["waypoints"], r["waypoints"][1:]))
check(city_clear >= CFG["design"]["center"]["riverClearRadius"], "王城河流净距", f"{city_clear:.1f}m")

main_lake = CFG["lakes"][0]
for river in main:
    mouth = river["waypoints"][-1]
    q = math.hypot((mouth[0] - main_lake["center"][0]) / main_lake["radius"][0], (mouth[1] - main_lake["center"][1]) / main_lake["radius"][1])
    check(q <= 1.08, river["name"] + " 入湖", f"normalized radius {q:.3f}")

with (ROOT / "Data" / "terrain_fields_128m.csv").open(encoding="utf-8-sig", newline="") as f:
    fields = list(csv.DictReader(f))
check(len(fields) == 129 * 129, "统一采样场", f"{len(fields)} rows")
heights = [float(r["height_m"]) for r in fields]
moisture = [float(r["moisture_01"]) for r in fields]
temps = [float(r["temperature_c"]) for r in fields]
check(min(heights) < 0 and max(heights) > 1300, "高程动态范围", f"{min(heights):.1f}..{max(heights):.1f}m")
check(min(moisture) >= 0 and max(moisture) <= 1, "湿度范围", f"{min(moisture):.3f}..{max(moisture):.3f}")
check(min(temps) > -24 and max(temps) < 38, "温度范围", f"{min(temps):.1f}..{max(temps):.1f}C")

with (ROOT / "Data" / "road_paths.csv").open(encoding="utf-8-sig", newline="") as f:
    road_rows = list(csv.DictReader(f))
check(len(road_rows) > 300, "道路采样", f"{len(road_rows)} points")
main_grade = max(abs(float(r["SlopePct"])) for r in road_rows if r["Type"] == "main")
secondary_grade = max(abs(float(r["SlopePct"])) for r in road_rows if r["Type"] == "secondary")
check(main_grade <= 8.01 and secondary_grade <= 12.01, "道路纵坡", f"main {main_grade:.2f}% / secondary {secondary_grade:.2f}%")
earthwork = sum(r["Action"] != "KEEP" for r in road_rows)
check(earthwork < len(road_rows) * .08, "道路工程点", f"{earthwork}/{len(road_rows)} points require cut/tunnel treatment")
check((ROOT / "terrain_layout_topdown.png").exists() and (ROOT / "地图预览效果图.png").exists(), "预览图", "topdown + four-panel preview")

print("\nRESULT:", "PASS" if ok_all else "NEEDS_ADJUSTMENT")
raise SystemExit(0 if ok_all else 1)
