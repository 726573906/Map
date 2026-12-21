using System.IO.Compression;
using System.Text;
using System.Text.Json;

var configPath = FindConfig();
var options = new JsonSerializerOptions
{
    PropertyNameCaseInsensitive = true,
    ReadCommentHandling = JsonCommentHandling.Skip,
    AllowTrailingCommas = true
};
var cfg = JsonSerializer.Deserialize<TerrainConfig>(File.ReadAllText(configPath), options)
          ?? throw new InvalidDataException("无法解析地形配置。");

int size = cfg.World.Resolution;
double world = cfg.World.SizeMeters;
string projectRoot = Directory.GetParent(Path.GetDirectoryName(configPath)!)!.FullName;
string outputDir = Path.Combine(projectRoot, cfg.Output.Directory);
Directory.CreateDirectory(outputDir);

Console.WriteLine($"Config: {configPath}");
Console.WriteLine($"Generating {size}x{size} terrain maps from config...");

GenerateMap(cfg.Output.HeightFile, MapKind.Height);
GenerateMap(cfg.Output.MoistureFile, MapKind.Moisture);
GenerateMap(cfg.Output.TemperatureFile, MapKind.Temperature);
WriteAssetManifest(Path.Combine(outputDir, cfg.Output.AssetManifestFile));
WriteReadme(Path.Combine(outputDir, cfg.Output.ReadmeFile));
Console.WriteLine("Done.");

static string FindConfig()
{
    string[] candidates =
    {
        Path.Combine(Directory.GetCurrentDirectory(), "Config", "terrain_config.json"),
        Path.Combine(Directory.GetCurrentDirectory(), "Map", "Config", "terrain_config.json"),
        Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "Config", "terrain_config.json")
    };
    foreach (var candidate in candidates)
    {
        string full = Path.GetFullPath(candidate);
        if (File.Exists(full)) return full;
    }
    throw new FileNotFoundException("未找到 Config/terrain_config.json。", candidates[0]);
}

void GenerateMap(string fileName, MapKind kind)
{
    string path = Path.Combine(outputDir, fileName);
    var stats = new Stats();
    using var fs = File.Create(path);
    using var bw = new BinaryWriter(fs, Encoding.ASCII, leaveOpen: true);
    Png16.Begin(bw, size, size);
    byte[] row = new byte[1 + size * 2];

    for (int r = 0; r < size; r++)
    {
        double x = world / 2.0 - r * world / (size - 1); // top=north
        row[0] = 0;
        for (int c = 0; c < size; c++)
        {
            double y = -world / 2.0 + c * world / (size - 1); // left=west
            double h = HeightMeters(x, y, cfg);
            double value = kind switch
            {
                MapKind.Height => Clamp01((h - cfg.World.HeightMinMeters) / (cfg.World.HeightMaxMeters - cfg.World.HeightMinMeters)),
                MapKind.Moisture => Moisture01(x, y, h, cfg),
                _ => Temperature01(x, y, h, cfg)
            };
            ushort sample = (ushort)Math.Round(Clamp01(value) * 65535.0);
            int k = 1 + c * 2;
            row[k] = (byte)(sample >> 8);
            row[k + 1] = (byte)sample;
            stats.Add(value);
        }
        Png16.WriteData(bw, row);
        if (r % 512 == 0) Console.WriteLine($"{kind}: row {r}/{size}");
    }

    Png16.End(bw);
    string statsPath = Path.Combine(outputDir, Path.GetFileNameWithoutExtension(fileName) + ".stats.txt");
    File.WriteAllText(statsPath, stats.ToString());
    Console.WriteLine($"Saved {path} | {stats}");
}

static double HeightMeters(double x, double y, TerrainConfig config)
{
    var w = config.World;
    double h = w.BaseElevation
               + w.BaseRipple.Amplitude * Math.Sin(x * w.BaseRipple.FreqX) * Math.Sin(y * w.BaseRipple.FreqY);
    foreach (var feature in config.HeightFeatures)
        h += FeatureValue(x, y, h, feature);
    return Math.Clamp(h, w.ElevationClampMin, w.ElevationClampMax);
}

static double Moisture01(double x, double y, double h, TerrainConfig config)
{
    var m = config.Moisture;
    double half = config.World.SizeMeters / 2.0;
    double v = m.Base + m.NorthGradient * ((x + half) / config.World.SizeMeters)
                     + m.EastGradient * ((y + half) / config.World.SizeMeters);
    foreach (var noise in m.Noise)
        v += noise.Amplitude * Math.Sin(x * noise.FreqX + y * noise.FreqY);
    foreach (var feature in m.Features)
        v += FeatureValue(x, y, h, feature);
    if (h > m.HeightPenaltyAbove)
        v -= (h - m.HeightPenaltyAbove) * m.HeightPenaltyPerMeter;
    return Clamp01(v);
}

static double Temperature01(double x, double y, double h, TerrainConfig config)
{
    var t = config.Temperature;
    double tempC = t.BaseC
                   + t.NorthGradientPerMeter * x
                   + t.EastGradientPerMeter * y
                   + t.LapseRatePerMeter * (h - t.ReferenceElevation);
    foreach (var feature in t.Regional)
        tempC += FeatureValue(x, y, h, feature);
    foreach (var noise in t.Noise)
        tempC += noise.Amplitude * Math.Sin(x * noise.FreqX + y * noise.FreqY);
    double span = t.NormalizeMaxC - t.NormalizeMinC;
    return Clamp01((tempC - t.NormalizeMinC) / span);
}

static double FeatureValue(double x, double y, double h, FeatureConfig f)
{
    return f.Type switch
    {
        "gaussian" => f.Amplitude * Gaussian(x, y, f),
        "expBand" => f.Amplitude * ExpBand(x, y, f),
        "dunes" => Gaussian(x, y, f) * (f.Base + f.Amplitude * (0.5 + 0.5 * Math.Sin(y * f.FreqY + x * f.FreqX))),
        "volcano" => Volcano(x, y, f),
        _ => 0.0
    };
}

static double Gaussian(double x, double y, FeatureConfig f)
{
    if (f.Sx == 0 || f.Sy == 0) return 0;
    return Math.Exp(-0.5 * (Pow2((x - f.Cx) / f.Sx) + Pow2((y - f.Cy) / f.Sy)));
}

static double ExpBand(double x, double y, FeatureConfig f)
{
    if (f.Sx == 0 || f.Sy == 0) return 0;
    return Math.Exp(-Pow2((y - f.Cy) / f.Sy)) * Math.Exp(-Pow2((x - f.Cx) / f.Sx));
}

static double Volcano(double x, double y, FeatureConfig f)
{
    if (f.Radius == 0) return 0;
    double vr = Math.Sqrt(Pow2((x - f.Cx) / f.Radius) + Pow2((y - f.Cy) / f.Radius));
    return vr < 1.0 ? f.Amplitude * Math.Pow(1.0 - vr, f.Power) : 0.0;
}

static double Pow2(double v) => v * v;
static double Clamp01(double v) => Math.Clamp(v, 0.0, 1.0);

void WriteAssetManifest(string path)
{
    var sb = new StringBuilder();
    sb.AppendLine("BiomeID,BiomeName,CenterX_m,CenterY_m,ElevMin_m,ElevMax_m,MaterialSet,DataLayer,PrimaryTree,Shrub,Grass,Meshes");
    foreach (var region in cfg.Regions)
    {
        string meshes = string.Join("|", region.Assets.Meshes);
        sb.AppendLine(string.Join(',',
            Csv(region.Id), Csv(region.Name),
            Csv(region.Center[0].ToString("F1")), Csv(region.Center[1].ToString("F1")),
            Csv(region.Elevation[0].ToString("F1")), Csv(region.Elevation[1].ToString("F1")),
            Csv(region.Assets.MaterialSet), Csv(region.Assets.DataLayer),
            Csv(region.Assets.Tree), Csv(region.Assets.Shrub), Csv(region.Assets.Grass), Csv(meshes)));
    }
    File.WriteAllText(path, sb.ToString(), Encoding.UTF8);
    Console.WriteLine($"Saved {path} | {cfg.Regions.Count} regions");
}

static string Csv(string value) => value.Contains(',') || value.Contains('"')
    ? "\"" + value.Replace("\"", "\"\"") + "\""
    : value;

void WriteReadme(string path)
{
    var sb = new StringBuilder();
    sb.AppendLine($"Generated from Config/terrain_config.json (version {cfg.Version}).");
    sb.AppendLine($"Resolution: {size}x{size}.");
    sb.AppendLine($"Height: 16-bit grayscale, meters normalized to {cfg.World.HeightMinMeters:F0}..{cfg.World.HeightMaxMeters:F0}m.");
    sb.AppendLine("Moisture/Temperature: 16-bit linear grayscale normalized 0..1.");
    sb.AppendLine("Coordinate mapping: image left=west, right=east, top=north, bottom=south.");
    sb.AppendLine($"Asset manifest: {cfg.Output.AssetManifestFile} ({cfg.Regions.Count} regions).");
    File.WriteAllText(path, sb.ToString());
}

sealed class TerrainConfig
{
    public int Version { get; set; }
    public WorldConfig World { get; set; } = new();
    public OutputConfig Output { get; set; } = new();
    public List<RegionConfig> Regions { get; set; } = new();
    public List<FeatureConfig> HeightFeatures { get; set; } = new();
    public MoistureConfig Moisture { get; set; } = new();
    public TemperatureConfig Temperature { get; set; } = new();
}

sealed class WorldConfig
{
    public double SizeMeters { get; set; }
    public int Resolution { get; set; }
    public double HeightMinMeters { get; set; }
    public double HeightMaxMeters { get; set; }
    public double ElevationClampMin { get; set; }
    public double ElevationClampMax { get; set; }
    public double BaseElevation { get; set; }
    public RippleConfig BaseRipple { get; set; } = new();
    public int PcgSeed { get; set; }
    public string Coordinate { get; set; } = "";
}

sealed class RippleConfig
{
    public double Amplitude { get; set; }
    public double FreqX { get; set; }
    public double FreqY { get; set; }
}

sealed class OutputConfig
{
    public string Directory { get; set; } = "GeneratedTerrainMaps";
    public string HeightFile { get; set; } = "";
    public string MoistureFile { get; set; } = "";
    public string TemperatureFile { get; set; } = "";
    public string AssetManifestFile { get; set; } = "";
    public string ReadmeFile { get; set; } = "";
}

sealed class RegionConfig
{
    public string Id { get; set; } = "";
    public string Name { get; set; } = "";
    public double[] Center { get; set; } = new double[2];
    public double Radius { get; set; }
    public double[] Size { get; set; } = new double[2];
    public double RotationDeg { get; set; }
    public double[] Elevation { get; set; } = new double[2];
    public double SlopeMaxDeg { get; set; }
    public double Moisture { get; set; }
    public double TemperatureC { get; set; }
    public double TreeDensityPerSqm { get; set; }
    public double ShrubDensityPerSqm { get; set; }
    public double GrassDensityPerSqm { get; set; }
    public double[] TreeScale { get; set; } = new double[2];
    public double ExclusionRadius { get; set; }
    public RegionAssets Assets { get; set; } = new();
}

sealed class RegionAssets
{
    public string MaterialSet { get; set; } = "";
    public string DataLayer { get; set; } = "";
    public string Tree { get; set; } = "";
    public string Shrub { get; set; } = "";
    public string Grass { get; set; } = "";
    public List<string> Meshes { get; set; } = new();
}

sealed class FeatureConfig
{
    public string Type { get; set; } = "";
    public string Region { get; set; } = "";
    public double Cx { get; set; }
    public double Cy { get; set; }
    public double Sx { get; set; }
    public double Sy { get; set; }
    public double Amplitude { get; set; }
    public double Radius { get; set; }
    public double Power { get; set; }
    public double Base { get; set; }
    public double FreqX { get; set; }
    public double FreqY { get; set; }
}

sealed class NoiseConfig
{
    public double Amplitude { get; set; }
    public double FreqX { get; set; }
    public double FreqY { get; set; }
}

sealed class MoistureConfig
{
    public double Base { get; set; }
    public double NorthGradient { get; set; }
    public double EastGradient { get; set; }
    public List<NoiseConfig> Noise { get; set; } = new();
    public List<FeatureConfig> Features { get; set; } = new();
    public double HeightPenaltyAbove { get; set; }
    public double HeightPenaltyPerMeter { get; set; }
}

sealed class TemperatureConfig
{
    public double BaseC { get; set; }
    public double NorthGradientPerMeter { get; set; }
    public double EastGradientPerMeter { get; set; }
    public double LapseRatePerMeter { get; set; }
    public double ReferenceElevation { get; set; }
    public List<FeatureConfig> Regional { get; set; } = new();
    public List<NoiseConfig> Noise { get; set; } = new();
    public double NormalizeMinC { get; set; }
    public double NormalizeMaxC { get; set; }
}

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
        byte[] crcIn = new byte[t.Length + data.Length];
        Buffer.BlockCopy(t, 0, crcIn, 0, t.Length);
        Buffer.BlockCopy(data, 0, crcIn, t.Length, data.Length);
        w.Write(ToBE(Crc(crcIn)));
    }

    static uint Crc(byte[] bytes) { uint c = 0xffffffff; foreach (byte b in bytes) c = Table[(c ^ b) & 0xff] ^ (c >> 8); return c ^ 0xffffffff; }
    static uint[] BuildTable() { var t = new uint[256]; for (uint n = 0; n < 256; n++) { uint c = n; for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xedb88320 ^ (c >> 1) : c >> 1; t[n] = c; } return t; }
    static byte[] ToBE(uint v) { var b = new byte[4]; WriteBE(b, 0, v); return b; }
    static void WriteBE(byte[] b, int o, uint v) { b[o] = (byte)(v >> 24); b[o + 1] = (byte)(v >> 16); b[o + 2] = (byte)(v >> 8); b[o + 3] = (byte)v; }
}

enum MapKind { Height, Moisture, Temperature }
