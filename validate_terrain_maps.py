"""Validate generated terrain maps against the latest layered layout config.

Checks:
1. PNG headers, dimensions, 16-bit grayscale encoding and row filters.
2. Config invariants for the new four-quadrant / two-main-river design.
3. Pixel values at region centers, river waypoints/segments and a world grid
   against a Python reimplementation of Program.cs SamplePixel().
"""

import json
import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "Config" / "terrain_config.json"
OUT = ROOT / "GeneratedTerrainMaps"

cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
world = cfg["world"]
output = cfg["output"]
regions = cfg["regions"]
rivers = cfg["rivers"]
design = cfg["design"]

N = int(world["resolution"])
WORLD = float(world["sizeMeters"])
H_MIN = float(world["heightMinMeters"])
H_MAX = float(world["heightMaxMeters"])
E_MIN = float(world["elevationClampMin"])
E_MAX = float(world["elevationClampMax"])

all_ok = True


def report(ok, label, detail):
    global all_ok
    print(f"{'PASS' if ok else 'FAIL':4} | {label}: {detail}")
    all_ok = all_ok and bool(ok)
    return ok


def clamp01(v):
    return min(1.0, max(0.0, v))


def quantize(v):
    return int(round(clamp01(v) * 65535.0))


def load_png(path: Path):
    raw = path.read_bytes()
    assert raw[:8] == bytes([137, 80, 78, 71, 13, 10, 26, 10]), f"bad PNG signature: {path}"

    pos = 8
    idat = bytearray()
    width = height = bit_depth = color_type = None
    while pos + 12 <= len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        ctype = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + length]
        crc = struct.unpack(">I", raw[pos + 8 + length:pos + 12 + length])[0]
        assert (zlib.crc32(ctype + data) & 0xFFFFFFFF) == crc, f"CRC mismatch in {path.name}: {ctype!r}"
        if ctype == b"IHDR":
            width, height, bit_depth, color_type = struct.unpack(">IIBB", data[:10])
        elif ctype == b"IDAT":
            idat.extend(data)
        elif ctype == b"IEND":
            break
        pos += 12 + length

    assert width == N and height == N, f"{path.name}: {width}x{height}, expected {N}x{N}"
    assert bit_depth == 16 and color_type == 0, f"{path.name}: bitDepth={bit_depth}, colorType={color_type}"

    decoded = zlib.decompress(bytes(idat))
    stride = 1 + N * 2
    assert len(decoded) == stride * N, f"{path.name}: decoded byte count mismatch"
    assert all(decoded[r * stride] == 0 for r in range(N)), f"{path.name}: unexpected PNG row filter"
    return decoded, stride, len(raw)


def xy_to_rc(x, y):
    r = round((WORLD / 2.0 - x) / WORLD * (N - 1))
    c = round((y + WORLD / 2.0) / WORLD * (N - 1))
    return max(0, min(N - 1, r)), max(0, min(N - 1, c))


def pixel_coords(x, y):
    r, c = xy_to_rc(x, y)
    step = WORLD / (N - 1)
    return r, c, WORLD / 2.0 - r * step, -WORLD / 2.0 + c * step


def pixel(decoded, stride, x, y):
    r, c = xy_to_rc(x, y)
    p = r * stride + 1 + c * 2
    return (decoded[p] << 8) | decoded[p + 1]


def is_boundary(region):
    return str(region.get("role", "")).lower() == "boundary"


def build_region_order():
    rest = [r for r in regions if r["id"] != "B11"]
    normal = [r for r in rest if not is_boundary(r) and r["id"] != "B00"]
    boundary = [r for r in rest if is_boundary(r)]
    capital = next((r for r in rest if r["id"] == "B00"), None)
    key = lambda r: max(r["size"][0], r["size"][1])
    normal.sort(key=key, reverse=True)
    boundary.sort(key=key, reverse=True)
    ordered = normal + boundary
    if capital:
        ordered.append(capital)
    return ordered


def contains(region, x, y):
    size = region.get("size", [])
    if len(size) < 2:
        return False
    return (abs(x - region["center"][0]) <= size[0] / 2.0
            and abs(y - region["center"][1]) <= size[1] / 2.0)


def build_segments():
    segments = []
    for river in rivers:
        wps = river["waypoints"]
        for a, b in zip(wps, wps[1:]):
            segments.append({
                "name": river["name"],
                "x0": float(a[0]), "y0": float(a[1]),
                "x1": float(b[0]), "y1": float(b[1]),
                "width": float(river["widthMeters"]),
                "minx": min(float(a[0]), float(b[0])),
                "maxx": max(float(a[0]), float(b[0])),
                "miny": min(float(a[1]), float(b[1])),
                "maxy": max(float(a[1]), float(b[1])),
            })
    return segments


def distance_to_segment(x, y, s):
    dx = s["x1"] - s["x0"]
    dy = s["y1"] - s["y0"]
    len2 = dx * dx + dy * dy
    if len2 == 0:
        return math.hypot(x - s["x0"], y - s["y0"])
    t = clamp01(((x - s["x0"]) * dx + (y - s["y0"]) * dy) / len2)
    return math.hypot(x - (s["x0"] + t * dx), y - (s["y0"] + t * dy))


base_region = next(r for r in regions if r["id"] == "B11")
region_order = build_region_order()
segments = build_segments()


def expected(x, y):
    picked = None
    for region in region_order:
        if contains(region, x, y):
            picked = region
    src = picked or base_region

    min_h, max_h = src["elevation"][0], src["elevation"][1]
    span = max(1.0, max_h - min_h)
    h = (min_h + max_h) / 2.0 + 0.16 * span * math.sin(x * 0.0031) * math.cos(y * 0.0027)
    m = src["moisture"] + 0.04 * math.sin(x * 0.0021 + y * 0.0014)
    wet = 0.0

    for s in segments:
        if (x < s["minx"] - s["width"] or x > s["maxx"] + s["width"]
                or y < s["miny"] - s["width"] or y > s["maxy"] + s["width"]):
            continue
        d = distance_to_segment(x, y, s)
        influence = s["width"] * 3.0
        if d < influence:
            k = 1.0 - d / influence
            h -= 55.0 * k
            wet = max(wet, 0.30 * k)

    m += wet
    temp_c = src["temperatureC"] - 0.006 * (h - 50.0) + 0.8 * math.sin(x * 0.0012 - y * 0.0011)
    t = clamp01((temp_c + 20.0) / 55.0)
    h = min(max(h, E_MIN), E_MAX)
    h_norm = clamp01((h - H_MIN) / (H_MAX - H_MIN))
    return quantize(h_norm), quantize(m), quantize(t)


# --- PNG format checks -------------------------------------------------------
maps = {}
for key, name in (
    ("h", output["heightFile"]),
    ("m", output["moistureFile"]),
    ("t", output["temperatureFile"]),
):
    path = OUT / name
    decoded, stride, size = load_png(path)
    maps[key] = (decoded, stride)
    report(True, name, f"{size:,} bytes, {N}x{N}, 16-bit grayscale, CRC/filter OK")

h, hs = maps["h"]
m, ms = maps["m"]
t, ts = maps["t"]

# --- Config invariants for the current design --------------------------------
report(len(regions) == 39, "区域实例数量", f"{len(regions)} 个（目标 39）")
report(len(rivers) == 4, "河流数量", f"{len(rivers)} 条（2 主河 + 2 向心支流）")
river_names = {r["name"] for r in rivers}
expected_names = {"River_WestSnow", "River_NorthSnow", "Tributary_North", "Tributary_West"}
report(river_names == expected_names, "河流命名", ", ".join(sorted(river_names)))

main = [r for r in rivers if r["name"] in ("River_WestSnow", "River_NorthSnow")]
report(len(main) == 2 and main[0]["waypoints"][0] == main[1]["waypoints"][0],
       "两条主河同源", f"共同起点 {main[0]['waypoints'][0] if main else 'N/A'}")
main_dist = min(distance_to_segment(0.0, 0.0, s) for s in segments if s["name"].startswith("River_"))
report(main_dist <= 1.0, "主河仍经过中心", f"主河距中心最近 {main_dist:.1f} m")

branches = [r for r in rivers if r["name"].startswith("Tributary_")]
branch_dist = min(distance_to_segment(0.0, 0.0, s) for s in segments if s["name"].startswith("Tributary_"))
report(branch_dist > 900.0, "向心支流未到达中心",
       f"支流距中心最近 {branch_dist:.1f} m（王城半宽 900 m）")
report(all(wp != [0, 0] for r in branches for wp in r["waypoints"]),
       "支流无中心途经点", "两条支流均不经过 (0, 0)")

sw = design["quadrants"]["southwest"]
sw_cx, sw_cy = sw["center"]
sw_hx, sw_hy = sw["size"][0] / 2.0, sw["size"][1] / 2.0
sw_wps = [wp for r in rivers for wp in r["waypoints"]
          if abs(wp[0] - sw_cx) <= sw_hx and abs(wp[1] - sw_cy) <= sw_hy]
report(len(sw_wps) == 1, "左下山土区途经点", f"{len(sw_wps)} 个：{sw_wps}")

se = design["quadrants"]["southeast"]
se_cx, se_cy = se["center"]
se_hx, se_hy = se["size"][0] / 2.0, se["size"][1] / 2.0
lake_hits = []
for s in segments:
    for i in range(1, 20):
        u = i / 20.0
        x = s["x0"] + (s["x1"] - s["x0"]) * u
        y = s["y0"] + (s["y1"] - s["y0"]) * u
        if abs(x - se_cx) < se_hx and abs(y - se_cy) < se_hy:
            lake_hits.append((s["name"], round(x, 1), round(y, 1)))
report(not lake_hits, "千岛湖内部无河流", f"侵入采样点 {len(lake_hits)} 个")

boundaries = [r for r in regions if is_boundary(r)]
report(len(boundaries) == 8, "边界山体带", f"{len(boundaries)} 条，覆盖四象限外侧")

note = design["layers"][2]["note"]
report("小幅度蜿蜒" in note and "向中心支流" in note and "不到达中心" in note and "湖区内部无河流" in note,
       "河流设计说明", note)

# --- Pixel-level regeneration comparison -------------------------------------
points = []
for region in regions:
    points.append((f"{region['id']} center", region["center"][0], region["center"][1]))
for river in rivers:
    wps = river["waypoints"]
    for i, wp in enumerate(wps):
        points.append((f"{river['name']} wp{i}", wp[0], wp[1]))
    for i, (a, b) in enumerate(zip(wps, wps[1:])):
        points.append((f"{river['name']} seg{i} mid",
                       (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0))
for name, q in design["quadrants"].items():
    if "center" in q:
        points.append((f"quadrant {name}", q["center"][0], q["center"][1]))
for i in range(33):
    for j in range(33):
        x = -WORLD / 2.0 + i * WORLD / 32.0
        y = -WORLD / 2.0 + j * WORLD / 32.0
        points.append((f"grid[{i},{j}]", x, y))

failures = []
for label, x, y in points:
    _, _, px, py = pixel_coords(x, y)
    eh, em, et = expected(px, py)
    actual = (pixel(h, hs, px, py), pixel(m, ms, px, py), pixel(t, ts, px, py))
    wanted = (eh, em, et)
    if any(abs(a - b) > 2 for a, b in zip(actual, wanted)):
        failures.append((label, px, py, actual, wanted))

report(not failures, "像素复算一致性",
       f"{len(points) - len(failures)}/{len(points)} 个采样点通过（容差 2 LSB）")
for label, x, y, actual, wanted in failures[:10]:
    print(f"  FAIL DETAIL | {label} @ ({x:.1f}, {y:.1f}): actual={actual}, expected={wanted}")

print("\nRESULT:", "PASS" if all_ok else "NEEDS_ADJUSTMENT")
raise SystemExit(0 if all_ok else 1)
