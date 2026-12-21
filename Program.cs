using System.IO.Compression;
using System.Text;

const int Size = 8129;
const double World = 16384.0;
const string OutputDir = "GeneratedTerrainMaps";
Directory.CreateDirectory(OutputDir);

Console.WriteLine($"Generating {Size}x{Size} terrain maps...");
GenerateMap("T_Heightmap_16K.png", MapKind.Height);
GenerateMap("T_Moisture_16K.png", MapKind.Moisture);
GenerateMap("T_Temperature_16K.png", MapKind.Temperature);
File.WriteAllText(Path.Combine(OutputDir, "README.txt"), "Generated from 大地图设计方案.md.\r\nResolution: 8129x8129.\r\nHeight: 16-bit grayscale, meters normalized to -150..1500m.\r\nMoisture/Temperature: 16-bit linear grayscale normalized 0..1.\r\nCoordinate mapping: image left=west, right=east, top=north, bottom=south.\r\n");
Console.WriteLine("Done.");

static void GenerateMap(string fileName, MapKind kind)
{
    string path = Path.Combine(OutputDir, fileName);
    var stats = new Stats();
    using var fs = File.Create(path);
    using var bw = new BinaryWriter(fs, Encoding.ASCII, leaveOpen: true);
    Png16.Begin(bw, Size, Size);
    byte[] row = new byte[1 + Size * 2];
    for (int r = 0; r < Size; r++)
    {
        double x = 8192.0 - r * World / (Size - 1); // top=north
        row[0] = 0;
        for (int c = 0; c < Size; c++)
        {
            double y = -8192.0 + c * World / (Size - 1); // left=west
            double h = HeightMeters(x, y);
            double value = kind switch
            {
                MapKind.Height => Clamp01((h + 150.0) / 1650.0),
                MapKind.Moisture => Moisture01(x, y, h),
                _ => Temperature01(x, y, h)
            };
            ushort sample = (ushort)Math.Round(Clamp01(value) * 65535.0);
            int k = 1 + c * 2;
            row[k] = (byte)(sample >> 8);
            row[k + 1] = (byte)sample;
            stats.Add(value);
        }
        Png16.WriteData(bw, row);
        if (r % 512 == 0) Console.WriteLine($"{kind}: row {r}/{Size}");
    }
    Png16.End(bw);
    File.WriteAllText(Path.Combine(OutputDir, Path.GetFileNameWithoutExtension(fileName) + ".stats.txt"), stats.ToString());
    Console.WriteLine($"Saved {path} | {stats}");
}

static double HeightMeters(double x, double y)
{
    double h = 48.0 + 12.0 * Math.Sin(x * 0.0017) * Math.Sin(y * 0.0013);

    // B03 wooded hills: seven broad hills.
    double[,] hills = { { 1250, 500, 95 }, { 1700, 850, 80 }, { 2200, 550, 105 }, { 1450, 1150, 75 }, { 2450, 1050, 90 }, { 1800, 300, 70 }, { 2650, 800, 65 } };
    for (int i = 0; i < hills.GetLength(0); i++)
        h += 125.0 * G(x, y, hills[i, 0], hills[i, 1], hills[i, 2], hills[i, 2]);

    // B05 Frostfang mountains: main peak, secondary peaks and ridge noise.
    h += 1140.0 * G(x, y, 3700, -300, 820, 1060);
    h += 360.0 * G(x, y, 3150, -900, 420, 650);
    h += 310.0 * G(x, y, 4100, 250, 430, 560);
    h += 250.0 * G(x, y, 3000, 250, 360, 500);

    // B09 Red Canyon: elevated plateau cut by a long north-south trench.
    double plateau = G(x, y, -3900, 900, 1550, 700);
    h += 650.0 * plateau;
    double canyon = Math.Exp(-Math.Pow((y - 900.0) / 170.0, 2.0)) * Math.Exp(-Math.Pow((x + 3900.0) / 1750.0, 2.0));
    h -= 390.0 * canyon;

    // B08 lake basin and islands.
    double lake = Ellipse(x, y, -3100, 2900, 1700, 1450);
    h -= 120.0 * lake;
    for (int i = 0; i < 7; i++)
        h += 65.0 * G(x, y, -3900 + i * 250, 2700 + 180 * Math.Sin(i), 120, 110);

    // B10 swamp lowland.
    h -= 22.0 * Ellipse(x, y, -1800, 3700, 1350, 1200);

    // B13 singing sand desert dunes.
    double desert = Ellipse(x, y, 6200, 2600, 2050, 1800);
    h += desert * (52.0 + 48.0 * (0.5 + 0.5 * Math.Sin(y * 0.0045 + x * 0.00055)));
    h += 145.0 * G(x, y, 6650, 2900, 650, 560);
    h += 115.0 * G(x, y, 5850, 2100, 520, 500);

    // B14 Ember volcano and crater.
    double vr = Math.Sqrt(Math.Pow((x - 2900) / 1700.0, 2) + Math.Pow((y + 5600) / 1700.0, 2));
    if (vr < 1.0) h += 1080.0 * Math.Pow(1.0 - vr, 1.55);
    double crater = Ellipse(x, y, 2900, -5600, 430, 430);
    h -= 155.0 * crater;
    h += 95.0 * G(x, y, 2250, -5650, 550, 700);

    // B15 tundra and B16 red-rock mesas.
    h += 45.0 * G(x, y, -5200, -3400, 1550, 1400);
    h += 170.0 * G(x, y, -3600, -5400, 1450, 1300);
    h += 105.0 * G(x, y, -4200, -5000, 430, 500);
    h += 120.0 * G(x, y, -3000, -5850, 500, 420);

    return Math.Clamp(h, -140.0, 1500.0);
}

static double Moisture01(double x, double y, double h)
{
    double north = (x + 8192.0) / 16384.0;
    double east = (y + 8192.0) / 16384.0;
    double m = 0.28 + 0.20 * north + 0.22 * east;
    m += 0.04 * Math.Sin(x * 0.0021 + y * 0.0014) + 0.03 * Math.Sin(y * 0.006);
    m += 0.45 * Ellipse(x, y, -1800, 3700, 1350, 1200);
    m += 0.30 * Ellipse(x, y, 2900, 3500, 1800, 1700);
    m += 0.28 * Ellipse(x, y, -3100, 2900, 1750, 1500);
    m += 0.15 * Math.Exp(-Math.Pow((y - 900.0) / 500.0, 2.0)) * Math.Exp(-Math.Pow((x + 1200.0) / 4200.0, 2.0));
    m += 0.10 * Math.Exp(-Math.Pow((y + 300.0) / 900.0, 2.0)) * Math.Exp(-Math.Pow((x - 2900.0) / 3000.0, 2.0));
    m -= 0.42 * Ellipse(x, y, 6200, 2600, 2200, 1950);
    m -= 0.30 * Ellipse(x, y, 5300, -2000, 1700, 1550);
    m -= 0.18 * Ellipse(x, y, 2900, -5600, 1750, 1750);
    m -= Math.Max(0, h - 850.0) * 0.00012;
    return Clamp01(m);
}

static double Temperature01(double x, double y, double h)
{
    double tempC = 24.0 - 0.0025 * x + 0.00040 * y - 0.007 * (h - 50.0);
    // Regional climate corrections keep the snow mountain and tundra cold,
    // while the desert and volcano remain visibly hot in the control map.
    tempC -= 12.0 * G(x, y, 3700, -300, 1500, 1700);
    tempC -= 25.0 * G(x, y, -5200, -3400, 1800, 1500);
    tempC += 7.0 * G(x, y, 6200, 2600, 2200, 1900);
    tempC += 9.0 * G(x, y, 2900, -5600, 1800, 1800);
    tempC += 1.2 * Math.Sin(x * 0.0012 - y * 0.0011);
    return Clamp01((tempC + 20.0) / 55.0);
}

static double G(double x, double y, double cx, double cy, double sx, double sy) => Math.Exp(-0.5 * (Math.Pow((x - cx) / sx, 2) + Math.Pow((y - cy) / sy, 2)));
static double Ellipse(double x, double y, double cx, double cy, double sx, double sy) => Math.Exp(-0.5 * (Math.Pow((x - cx) / sx, 2) + Math.Pow((y - cy) / sy, 2)));
static double Clamp01(double v) => Math.Clamp(v, 0.0, 1.0);

sealed class Stats
{
    public double Min = double.MaxValue, Max = double.MinValue, Sum;
    public long Count;
    public void Add(double v) { Min = Math.Min(Min, v); Max = Math.Max(Max, v); Sum += v; Count++; }
    public override string ToString() => $"min={Min:F6}, max={Max:F6}, mean={Sum / Count:F6}, samples={Count}";
}

static class Png16
{
    static readonly uint[] Table = BuildTable();
    static MemoryStream? Compressed;
    static ZLibStream? Zlib;
    public static void Begin(BinaryWriter w, int width, int height)
    {
        w.Write(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 });
        byte[] ihdr = new byte[13];
        WriteBE(ihdr, 0, (uint)width); WriteBE(ihdr, 4, (uint)height);
        ihdr[8] = 16; ihdr[9] = 0; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
        Chunk(w, "IHDR", ihdr);
        Compressed = new MemoryStream();
        Zlib = new ZLibStream(Compressed, CompressionLevel.Optimal, leaveOpen: true);
    }
    public static void WriteData(BinaryWriter w, byte[] row)
    {
        Zlib!.Write(row, 0, row.Length);
    }
    public static void End(BinaryWriter w)
    {
        Zlib!.Dispose();
        Chunk(w, "IDAT", Compressed!.ToArray());
        Compressed.Dispose(); Compressed = null; Zlib = null;
        Chunk(w, "IEND", Array.Empty<byte>());
    }
    static void Chunk(BinaryWriter w, string type, byte[] data)
    {
        w.Write(ToBE((uint)data.Length));
        byte[] t = Encoding.ASCII.GetBytes(type); w.Write(t); w.Write(data);
        byte[] crcIn = new byte[t.Length + data.Length]; Buffer.BlockCopy(t, 0, crcIn, 0, t.Length); Buffer.BlockCopy(data, 0, crcIn, t.Length, data.Length);
        w.Write(ToBE(Crc(crcIn)));
    }
    static uint Crc(byte[] bytes) { uint c = 0xffffffff; foreach (byte b in bytes) c = Table[(c ^ b) & 0xff] ^ (c >> 8); return c ^ 0xffffffff; }
    static uint[] BuildTable() { var t = new uint[256]; for (uint n = 0; n < 256; n++) { uint c = n; for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xedb88320 ^ (c >> 1) : c >> 1; t[n] = c; } return t; }
    static byte[] ToBE(uint v) { var b = new byte[4]; WriteBE(b, 0, v); return b; }
    static void WriteBE(byte[] b, int o, uint v) { b[o] = (byte)(v >> 24); b[o + 1] = (byte)(v >> 16); b[o + 2] = (byte)(v >> 8); b[o + 3] = (byte)v; }
}

enum MapKind { Height, Moisture, Temperature }
