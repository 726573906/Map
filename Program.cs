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
Console.WriteLine($"Generating {size}x{size} layered terrain maps from config...");
Console.WriteLine($"Regions: {cfg.Regions.Count}, Rivers: {cfg.Rivers.Count}");

var baseRegion = cfg.Regions.FirstOrDefault(r => r.Id == "B11")
                 ?? throw new InvalidDataException("配置缺少 B11 草坪基底。");
var regionOrder = BuildRegionOrder(cfg.Regions);
var riverSegments = BuildRiverSegments(cfg.Rivers);

GenerateAll(regionOrder, riverSegments);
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

static List<RegionConfig> BuildRegionOrder(List<RegionConfig> regions)
{
    var rest = regions.Where(r => r.Id != "B11").ToList();
    bool IsBoundary(RegionConfig r) => r.Role.Equals("boundary", StringComparison.OrdinalIgnoreCase);

    var normal = rest.Where(r => !IsBoundary(r) && r.Id != "B00")
                     .OrderByDescending(r => Math.Max(r.Size[0], r.Size[1]))
                     .ToList();
    var boundary = rest.Where(IsBoundary).OrderByDescending(r => Math.Max(r.Size[0], r.Size[1])).ToList();
    var capital = rest.FirstOrDefault(r => r.Id == "B00");

    var ordered = new List<RegionConfig>();
    ordered.AddRange(normal);
    ordered.AddRange(boundary);
    if (capital != null) ordered.Add(capital);
    return ordered;
}

static List<RiverSegment> BuildRiverSegments(List<RiverConfig> rivers)
{
    var segments = new List<RiverSegment>();
    foreach (var river in rivers)
    {
        for (int i = 0; i < river.Waypoints.Count - 1; i++)
        {
            double[] a = river.Waypoints[i];
            double[] b = river.Waypoints[i + 1];
            segments.Add(new RiverSegment(a[0], a[1], b[0], b[1], river.WidthMeters));
        }
    }
    return segments;
}

void GenerateAll(List<RegionConfig> regionOrder, List<RiverSegment> rivers)
{
    var statsH = new Stats();
    var statsM = new Stats();
    var statsT = new Stats();

    using var fh = File.Create(Path.Combine(outputDir, cfg.Output.HeightFile));
    using var fm = File.Create(Path.Combine(outputDir, cfg.Output.MoistureFile));
    using var ft = File.Create(Path.Combine(outputDir, cfg.Output.TemperatureFile));
    using var bwH = new BinaryWriter(fh, Encoding.ASCII, leaveOpen: true);
    using var bwM = new BinaryWriter(fm, Encoding.ASCII, leaveOpen: true);
    using var bwT = new BinaryWriter(ft, Encoding.ASCII, leaveOpen: true);
    var pngH = new Png16Writer(bwH, size, size);
    var pngM = new Png16Writer(bwM, size, size);
    var pngT = new Png16Writer(bwT, size, size);

    byte[] rowH = new byte[1 + size * 2];
    byte[] rowM = new byte[1 + size * 2];
    byte[] rowT = new byte[1 + size * 2];
    rowH[0] = rowM[0] = rowT[0] = 0;

    for (int r = 0; r < size; r++)
    {
        double x = world / 2.0 - r * world / (size - 1);
        for (int c = 0; c < size; c++)
        {
            double y = -world / 2.0 + c * world / (size - 1);
            var (h, m, t) = SamplePixel(x, y, regionOrder, rivers);

            WriteUshort(rowH, c, NormalizeHeight(h));
            WriteUshort(rowM, c, Clamp01(m));
            WriteUshort(rowT, c, t);

            statsH.Add(h);
            statsM.Add(m);
            statsT.Add(t);
        }
        pngH.WriteRow(rowH);
        pngM.WriteRow(rowM);
        pngT.WriteRow(rowT);
        if (r % 512 == 0) Console.WriteLine($"row {r}/{size}");
    }

    pngH.Finish(); pngM.Finish(); pngT.Finish();
    File.WriteAllText(Path.Combine(outputDir, "T_Heightmap_16K.stats.txt"), statsH.ToString());
    File.WriteAllText(Path.Combine(outputDir, "T_Moisture_16K.stats.txt"), statsM.ToString());
    File.WriteAllText(Path.Combine(outputDir, "T_Temperature_16K.stats.txt"), statsT.ToString());
    Console.WriteLine($"Saved {cfg.Output.HeightFile} | {statsH}");
    Console.WriteLine($"Saved {cfg.Output.MoistureFile} | {statsM}");
    Console.WriteLine($"Saved {cfg.Output.TemperatureFile} | {statsT}");
}

(double H, double M, double T) SamplePixel(
    double x,
    double y,
    List<RegionConfig> regionOrder,
    List<RiverSegment> rivers)
{
    RegionConfig? picked = null;
    foreach (var region in regionOrder)
    {
        if (Contains(region, x, y)) picked = region;
    }
    var src = picked ?? baseRegion;

    double minH = src.Elevation.Length > 0 ? src.Elevation[0] : 50;
    double maxH = src.Elevation.Length > 1 ? src.Elevation[1] : minH + 20;
    double span = Math.Max(1.0, maxH - minH);
    double h = (minH + maxH) / 2.0
               + 0.16 * span * Math.Sin(x * 0.0031) * Math.Cos(y * 0.0027);

    double m = src.Moisture + 0.04 * Math.Sin(x * 0.0021 + y * 0.0014);
    double wet = 0.0;

    foreach (var seg in rivers)
    {
        if (x < seg.MinX - seg.Width || x > seg.MaxX + seg.Width ||
            y < seg.MinY - seg.Width || y > seg.MaxY + seg.Width) continue;
        double d = DistanceToSegment(x, y, seg);
        double influence = seg.Width * 3.0;
        if (d < influence)
        {
            double k = 1.0 - d / influence;
            h -= 55.0 * k;
            wet = Math.Max(wet, 0.30 * k);
        }
    }

    m += wet;
    double tempC = src.TemperatureC
                   - 0.006 * (h - 50.0)
                   + 0.8 * Math.Sin(x * 0.0012 - y * 0.0011);
    double t = Clamp01((tempC + 20.0) / 55.0);

    return (
        Math.Clamp(h, cfg.World.ElevationClampMin, cfg.World.ElevationClampMax),
        Clamp01(m),
        t
    );
}

static bool Contains(RegionConfig r, double x, double y)
{
    if (r.Size.Length < 2) return false;
    double hx = r.Size[0] / 2.0;
    double hy = r.Size[1] / 2.0;
    return Math.Abs(x - r.Center[0]) <= hx && Math.Abs(y - r.Center[1]) <= hy;
}

static double DistanceToSegment(double x, double y, RiverSegment s)
{
    double dx = s.X1 - s.X0;
    double dy = s.Y1 - s.Y0;
    double len2 = dx * dx + dy * dy;
    if (len2 == 0) return Math.Sqrt(Math.Pow(x - s.X0, 2) + Math.Pow(y - s.Y0, 2));
    double t = Math.Clamp(((x - s.X0) * dx + (y - s.Y0) * dy) / len2, 0.0, 1.0);
    double px = s.X0 + t * dx;
    double py = s.Y0 + t * dy;
    return Math.Sqrt(Math.Pow(x - px, 2) + Math.Pow(y - py, 2));
}

double NormalizeHeight(double h) =>
    Clamp01((h - cfg.World.HeightMinMeters) / (cfg.World.HeightMaxMeters - cfg.World.HeightMinMeters));

static void WriteUshort(byte[] row, int column, double value01)
{
    ushort sample = (ushort)Math.Round(Clamp01(value01) * 65535.0);
    int k = 1 + column * 2;
    row[k] = (byte)(sample >> 8);
    row[k + 1] = (byte)sample;
}

static double Clamp01(double v) => Math.Clamp(v, 0.0, 1.0);

void WriteAssetManifest(string path)
{
    var sb = new StringBuilder();
    sb.AppendLine("BiomeID,BiomeName,CenterX_m,CenterY_m,SizeX_m,SizeY_m,Role,ElevMin_m,ElevMax_m,MaterialSet,DataLayer,PrimaryTree,Shrub,Grass,Meshes");
    foreach (var region in cfg.Regions)
    {
        string meshes = string.Join("|", region.Assets.Meshes);
        sb.AppendLine(string.Join(",",
            Csv(region.Id), Csv(region.Name),
            Csv(region.Center[0].ToString("F1")), Csv(region.Center[1].ToString("F1")),
            Csv(region.Size[0].ToString("F1")), Csv(region.Size[1].ToString("F1")),
            Csv(string.IsNullOrEmpty(region.Role) ? "normal" : region.Role),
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
    sb.AppendLine($"Generated from Config/terrain_config.json (version {cfg.Version}) using layered square layout.");
    sb.AppendLine($"Resolution: {size}x{size}.");
    sb.AppendLine($"Height: 16-bit grayscale, meters normalized to {cfg.World.HeightMinMeters:F0}..{cfg.World.HeightMaxMeters:F0}m.");
    sb.AppendLine("Moisture/Temperature: 16-bit linear grayscale normalized 0..1.");
    sb.AppendLine("Coordinate mapping: image left=west, right=east, top=north, bottom=south.");
    sb.AppendLine($"Regions: {cfg.Regions.Count}, Rivers: {cfg.Rivers.Count}.");
    sb.AppendLine($"Asset manifest: {cfg.Output.AssetManifestFile}.");
    File.WriteAllText(path, sb.ToString());
}

sealed class TerrainConfig
{
    public int Version { get; set; }
    public WorldConfig World { get; set; } = new();
    public OutputConfig Output { get; set; } = new();
    public List<RegionConfig> Regions { get; set; } = new();
    public List<RiverConfig> Rivers { get; set; } = new();
}

sealed class WorldConfig
{
    public double SizeMeters { get; set; }
    public int Resolution { get; set; }
    public double HeightMinMeters { get; set; }
    public double HeightMaxMeters { get; set; }
    public double ElevationClampMin { get; set; }
    public double ElevationClampMax { get; set; }
    public int PcgSeed { get; set; }
    public string Coordinate { get; set; } = "";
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
    public string Role { get; set; } = "";
    public string BoundaryRole { get; set; } = "";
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

sealed class RiverConfig
{
    public string Name { get; set; } = "";
    public List<double[]> Waypoints { get; set; } = new();
    public double WidthMeters { get; set; }
}

sealed class RiverSegment
{
    public double X0 { get; }
    public double Y0 { get; }
    public double X1 { get; }
    public double Y1 { get; }
    public double Width { get; }
    public double MinX { get; }
    public double MaxX { get; }
    public double MinY { get; }
    public double MaxY { get; }

    public RiverSegment(double x0, double y0, double x1, double y1, double width)
    {
        X0 = x0; Y0 = y0; X1 = x1; Y1 = y1; Width = width;
        MinX = Math.Min(x0, x1); MaxX = Math.Max(x0, x1);
        MinY = Math.Min(y0, y1); MaxY = Math.Max(y0, y1);
    }
}

sealed class Stats
{
    public double Min = double.MaxValue, Max = double.MinValue, Sum;
    public long Count;
    public void Add(double v) { Min = Math.Min(Min, v); Max = Math.Max(Max, v); Sum += v; Count++; }
    public override string ToString() => $"min={Min:F6}, max={Max:F6}, mean={Sum / Count:F6}, samples={Count}";
}

sealed class Png16Writer
{
    static readonly uint[] Table = BuildTable();
    readonly BinaryWriter _w;
    readonly MemoryStream _compressed = new();
    readonly ZLibStream _zlib;

    public Png16Writer(BinaryWriter w, int width, int height)
    {
        _w = w;
        _w.Write(new byte[] { 137, 80, 78, 71, 13, 10, 26, 10 });
        byte[] ihdr = new byte[13];
        WriteBE(ihdr, 0, (uint)width); WriteBE(ihdr, 4, (uint)height);
        ihdr[8] = 16; ihdr[9] = 0; ihdr[10] = 0; ihdr[11] = 0; ihdr[12] = 0;
        Chunk("IHDR", ihdr);
        _zlib = new ZLibStream(_compressed, CompressionLevel.Optimal, leaveOpen: true);
    }

    public void WriteRow(byte[] row) => _zlib.Write(row, 0, row.Length);

    public void Finish()
    {
        _zlib.Dispose();
        Chunk("IDAT", _compressed.ToArray());
        _compressed.Dispose();
        Chunk("IEND", Array.Empty<byte>());
    }

    void Chunk(string type, byte[] data)
    {
        _w.Write(ToBE((uint)data.Length));
        byte[] t = Encoding.ASCII.GetBytes(type);
        _w.Write(t);
        _w.Write(data);
        byte[] crcIn = new byte[t.Length + data.Length];
        Buffer.BlockCopy(t, 0, crcIn, 0, t.Length);
        Buffer.BlockCopy(data, 0, crcIn, t.Length, data.Length);
        _w.Write(ToBE(Crc(crcIn)));
    }

    static uint Crc(byte[] bytes) { uint c = 0xffffffff; foreach (byte b in bytes) c = Table[(c ^ b) & 0xff] ^ (c >> 8); return c ^ 0xffffffff; }
    static uint[] BuildTable() { var t = new uint[256]; for (uint n = 0; n < 256; n++) { uint c = n; for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xedb88320 ^ (c >> 1) : c >> 1; t[n] = c; } return t; }
    static byte[] ToBE(uint v) { var b = new byte[4]; WriteBE(b, 0, v); return b; }
    static void WriteBE(byte[] b, int o, uint v) { b[o] = (byte)(v >> 24); b[o + 1] = (byte)(v >> 16); b[o + 2] = (byte)(v >> 8); b[o + 3] = (byte)v; }
}
