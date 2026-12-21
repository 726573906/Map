import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).parent / "GeneratedTerrainMaps"
N = 8129
WORLD = 16384.0


def load_png(path: Path):
    raw = path.read_bytes()
    assert raw[:8] == bytes([137, 80, 78, 71, 13, 10, 26, 10]), f"bad PNG signature: {path}"
    pos = 8
    chunks = []
    idat = bytearray()
    width = height = bit_depth = color_type = None
    while pos < len(raw):
        length = struct.unpack(">I", raw[pos:pos + 4])[0]
        ctype = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            width, height, bit_depth, color_type = struct.unpack(">IIBB", data[:10])
        elif ctype == b"IDAT":
            idat.extend(data)
        elif ctype == b"IEND":
            break
    assert width == N and height == N, f"{path.name}: {width}x{height}, expected {N}x{N}"
    assert bit_depth == 16 and color_type == 0, f"{path.name}: bitDepth={bit_depth}, colorType={color_type}"
    decoded = zlib.decompress(bytes(idat))
    stride = 1 + N * 2
    assert len(decoded) == stride * N, f"{path.name}: decoded byte count mismatch"
    return raw, decoded, stride


def xy_to_rc(x, y):
    r = round((8192.0 - x) / WORLD * (N - 1))
    c = round((y + 8192.0) / WORLD * (N - 1))
    return max(0, min(N - 1, r)), max(0, min(N - 1, c))


def value(decoded, stride, x, y):
    r, c = xy_to_rc(x, y)
    p = r * stride + 1 + c * 2
    return (decoded[p] * 256 + decoded[p + 1]) / 65535.0


def region(decoded, stride, x0, x1, y0, y1, step=64):
    vals = []
    for x in range(int(x0), int(x1) + 1, step):
        for y in range(int(y0), int(y1) + 1, step):
            vals.append(value(decoded, stride, x, y))
    return min(vals), max(vals), sum(vals) / len(vals)


def meters(v):
    return -150.0 + 1650.0 * v


def report(ok, label, detail):
    print(f"{'PASS' if ok else 'FAIL':4} | {label}: {detail}")
    return ok


files = {}
all_ok = True
for name in ("T_Heightmap_16K.png", "T_Moisture_16K.png", "T_Temperature_16K.png"):
    p = ROOT / name
    raw, decoded, stride = load_png(p)
    files[name] = (decoded, stride)
    all_ok &= report(True, name, f"{len(raw):,} bytes, 8129x8129, 16-bit grayscale, decoded OK")

h, hs = files["T_Heightmap_16K.png"]
m, ms = files["T_Moisture_16K.png"]
t, ts = files["T_Temperature_16K.png"]

# Sample and range checks.
def hreg(x0, x1, y0, y1, step=64):
    a, b, c = region(h, hs, x0, x1, y0, y1, step)
    return meters(a), meters(b), meters(c)

def mreg(x0, x1, y0, y1, step=64):
    return region(m, ms, x0, x1, y0, y1, step)

def treg(x0, x1, y0, y1, step=64):
    return region(t, ts, x0, x1, y0, y1, step)

full_h = hreg(-8192, 8192, -8192, 8192, 128)
all_ok &= report(full_h[0] >= -140 and full_h[1] <= 1500, "全图高程范围", f"{full_h[0]:.1f}～{full_h[1]:.1f} m")

b05 = hreg(2500, 5000, -1800, 1000)
all_ok &= report(b05[1] >= 1300, "B05 霜牙雪山", f"区域抽样最高 {b05[1]:.1f} m，目标主峰约 1480 m")
b14 = hreg(1500, 4500, -7000, -4200)
all_ok &= report(b14[1] >= 950, "B14 焦土火山", f"区域抽样最高 {b14[1]:.1f} m，目标约 1150 m")
b09 = hreg(-5600, -2200, 300, 1500)
all_ok &= report(b09[0] < 250 and b09[1] > 450, "B09 赤峡峡谷", f"区域抽样 {b09[0]:.1f}～{b09[1]:.1f} m，存在谷底/谷缘高差")
b10 = hreg(-2600, -1000, 2900, 4500)
all_ok &= report(b10[1] - b10[0] < 180, "B10 幽瘴沼泽", f"区域抽样 {b10[0]:.1f}～{b10[1]:.1f} m，高差 {b10[1]-b10[0]:.1f} m")
b13 = hreg(4300, 8000, 1000, 4300)
all_ok &= report(b13[1] - b13[0] > 80, "B13 鸣沙沙漠", f"区域抽样 {b13[0]:.1f}～{b13[1]:.1f} m，沙丘起伏 {b13[1]-b13[0]:.1f} m")

mb10 = mreg(-2600, -1000, 2900, 4500)
mb13 = mreg(4300, 8000, 1000, 4300)
mb07 = mreg(1500, 4300, 2200, 5000)
mb08 = mreg(-4800, -1500, 1700, 4300)
all_ok &= report(mb10[2] > mb13[2] + 0.18, "湿度：沼泽高于沙漠", f"B10 mean={mb10[2]:.3f}, B13 mean={mb13[2]:.3f}")
all_ok &= report(mb07[2] > 0.55, "湿度：雨林偏湿", f"B07 mean={mb07[2]:.3f}")
all_ok &= report(mb13[2] < 0.55, "湿度：沙漠偏干", f"B13 mean={mb13[2]:.3f}")
all_ok &= report(mb08[2] > mb13[2], "湿度：湖泊高于沙漠", f"B08 mean={mb08[2]:.3f}, B13 mean={mb13[2]:.3f}")

tb05 = treg(2500, 5000, -1800, 1000)
tb13 = treg(4300, 8000, 1000, 4300)
tb14 = treg(1500, 4500, -7000, -4200)
tb15 = treg(-7000, -3500, -5000, -2000)
tb11 = treg(0, 3500, 3000, 5600)
all_ok &= report(tb05[2] < tb13[2] - 0.12, "温度：雪山低于沙漠", f"B05 mean={tb05[2]:.3f}, B13 mean={tb13[2]:.3f}")
all_ok &= report(tb14[2] > tb05[2], "温度：火山高于雪山", f"B14 mean={tb14[2]:.3f}, B05 mean={tb05[2]:.3f}")
all_ok &= report(tb15[2] < tb11[2], "温度：苔原低于草原", f"B15 mean={tb15[2]:.3f}, B11 mean={tb11[2]:.3f}")

print("\nRESULT:", "PASS" if all_ok else "NEEDS_ADJUSTMENT")
raise SystemExit(0 if all_ok else 1)
