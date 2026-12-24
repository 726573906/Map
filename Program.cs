using System.IO.Compression;
using System.Text;
using System.Text.Json;

var configPath = FindConfig();
var jsonOptions = new JsonSerializerOptions { PropertyNameCaseInsensitive = true, ReadCommentHandling = JsonCommentHandling.Skip, AllowTrailingCommas = true };
var cfg = JsonSerializer.Deserialize<TerrainConfig>(File.ReadAllText(configPath), jsonOptions)
          ?? throw new InvalidDataException("无法解析地形配置。");

int size = cfg.World.Resolution;
double world = cfg.World.SizeMeters;
string root = Directory.GetParent(Path.GetDirectoryName(configPath)!)!.FullName;
string outputDir = Path.Combine(root, cfg.Output.Directory);
Directory.CreateDirectory(outputDir);

var baseRegion = cfg.Regions.First(r => r.Id == "B11");
var organicRegions = cfg.Regions.Where(r => r.Id != "B11" && !r.Role.Equals("boundary", StringComparison.OrdinalIgnoreCase))
    .OrderByDescending(r => r.Size[0] * r.Size[1]).ToList();
var riverSegments = BuildRiverSegments(cfg.Rivers);

Console.WriteLine($"Config v{cfg.Version}: {configPath}");
bool previewOnly = args.Contains("--preview-only", StringComparer.OrdinalIgnoreCase);
bool auxOnly = args.Contains("--aux-only", StringComparer.OrdinalIgnoreCase);
if (!previewOnly)
{
    if (!auxOnly) { Console.WriteLine($"Generating {size}x{size} organic watershed maps..."); GenerateControlMaps(); GenerateTerrainGuidanceMaps(); }
    WriteTerrainFieldCsv(); WriteWaterCsv(); WriteShorelineCsv(); WriteRoadCsv(); WriteStaticPoiCsv(); WriteTerrainDesignCsv(); WriteAssetManifest(); WriteReport(); WriteReadme();
}
if (!auxOnly) GeneratePreviews();
if (!auxOnly) GenerateRegionalPreviews();
if (!auxOnly) GenerateRegionalDetailedPreviews();
Console.WriteLine("Done.");

string FindConfig()
{
    string[] candidates = {
        Path.Combine(Directory.GetCurrentDirectory(), "Config", "terrain_config.json"),
        Path.Combine(AppContext.BaseDirectory, "..", "..", "..", "Config", "terrain_config.json")
    };
    foreach (var p in candidates) { string full = Path.GetFullPath(p); if (File.Exists(full)) return full; }
    throw new FileNotFoundException("未找到 Config/terrain_config.json。");
}

void GenerateControlMaps()
{
    var sh = new Stats(); var sm = new Stats(); var st = new Stats();
    using var fh = File.Create(Path.Combine(outputDir, cfg.Output.HeightFile));
    using var fm = File.Create(Path.Combine(outputDir, cfg.Output.MoistureFile));
    using var ft = File.Create(Path.Combine(outputDir, cfg.Output.TemperatureFile));
    using var ph = new Png16Writer(fh, size, size); using var pm = new Png16Writer(fm, size, size); using var pt = new Png16Writer(ft, size, size);
    byte[] rh = new byte[1 + size * 2], rm = new byte[1 + size * 2], rt = new byte[1 + size * 2];
    for (int r = 0; r < size; r++)
    {
        double x = world / 2 - r * world / (size - 1);
        for (int c = 0; c < size; c++)
        {
            double y = -world / 2 + c * world / (size - 1);
            var s = Sample(x, y);
            Put16(rh, c, NormalizeHeight(s.H)); Put16(rm, c, s.M); Put16(rt, c, s.T);
            sh.Add(s.H); sm.Add(s.M); st.Add(s.T);
        }
        ph.WriteRow(rh); pm.WriteRow(rm); pt.WriteRow(rt);
        if (r % 512 == 0) Console.WriteLine($"row {r}/{size}");
    }
    ph.Finish(); pm.Finish(); pt.Finish();
    File.WriteAllText(Path.Combine(outputDir, "T_Heightmap_16K.stats.txt"), sh.ToString());
    File.WriteAllText(Path.Combine(outputDir, "T_Moisture_16K.stats.txt"), sm.ToString());
    File.WriteAllText(Path.Combine(outputDir, "T_Temperature_16K.stats.txt"), st.ToString());
    Console.WriteLine($"Height {sh}\nMoisture {sm}\nTemperature01 {st}");
}

void GenerateTerrainGuidanceMaps()
{
    int n = cfg.TerrainGuidance.Resolution;
    double step = world / (n - 1);
    var slopeStats = new Stats(); var curvatureStats = new Stats(); var roughStats = new Stats();
    var buildStats = new Stats(); var floodStats = new Stats(); var geologyStats = new Stats();
    using var fslope = File.Create(Path.Combine(outputDir, "T_Slope_2K.png"));
    using var fcurve = File.Create(Path.Combine(outputDir, "T_Curvature_2K.png"));
    using var frough = File.Create(Path.Combine(outputDir, "T_Roughness_2K.png"));
    using var fbuild = File.Create(Path.Combine(outputDir, "T_Buildable_2K.png"));
    using var fflood = File.Create(Path.Combine(outputDir, "T_Floodplain_2K.png"));
    using var fgeo = File.Create(Path.Combine(outputDir, "T_Geology_2K.png"));
    using var pslope = new Png16Writer(fslope, n, n); using var pcurve = new Png16Writer(fcurve, n, n);
    using var prough = new Png16Writer(frough, n, n); using var pbuild = new Png16Writer(fbuild, n, n);
    using var pflood = new Png16Writer(fflood, n, n); using var pgeo = new Png16Writer(fgeo, n, n);
    byte[] rs = new byte[1 + n * 2], rc = new byte[1 + n * 2], rr = new byte[1 + n * 2], rb = new byte[1 + n * 2], rf = new byte[1 + n * 2], rg = new byte[1 + n * 2];
    for (int r = 0; r < n; r++)
    {
        double x = world / 2 - r * step;
        for (int c = 0; c < n; c++)
        {
            double y = -world / 2 + c * step;
            var center = Sample(x, y); var west = Sample(x, y - step); var east = Sample(x, y + step); var north = Sample(x + step, y); var south = Sample(x - step, y);
            double dx = (east.H - west.H) / (2 * step), dy = (north.H - south.H) / (2 * step);
            double slopeDeg = Math.Atan(Math.Sqrt(dx * dx + dy * dy)) * 180 / Math.PI;
            double slopeQ = Clamp01(slopeDeg / 60.0);
            double lap = (west.H + east.H + north.H + south.H - 4 * center.H) / (step * step);
            double curvatureQ = Clamp01(.5 + lap * 0.0018);
            double roughQ = Clamp01((Math.Abs(east.H - west.H) + Math.Abs(north.H - south.H)) / 240.0);
            double buildQ = center.Water ? 0 : Clamp01((cfg.TerrainGuidance.SlopeBuildableMaxDeg - slopeDeg) / cfg.TerrainGuidance.SlopeBuildableMaxDeg) * Clamp01((.92 - center.M) / .42);
            double floodQ = center.Water ? 1 : Clamp01((center.M - .70) / .30);
            double geologyQ = GeologyCode(center);
            Put16(rs, c, slopeQ); Put16(rc, c, curvatureQ); Put16(rr, c, roughQ); Put16(rb, c, buildQ); Put16(rf, c, floodQ); Put16(rg, c, geologyQ);
            slopeStats.Add(slopeDeg); curvatureStats.Add(curvatureQ); roughStats.Add(roughQ); buildStats.Add(buildQ); floodStats.Add(floodQ); geologyStats.Add(geologyQ);
        }
        pslope.WriteRow(rs); pcurve.WriteRow(rc); prough.WriteRow(rr); pbuild.WriteRow(rb); pflood.WriteRow(rf); pgeo.WriteRow(rg);
        if (r % 256 == 0) Console.WriteLine($"guidance row {r}/{n}");
    }
    pslope.Finish(); pcurve.Finish(); prough.Finish(); pbuild.Finish(); pflood.Finish(); pgeo.Finish();
    File.WriteAllText(Path.Combine(outputDir, "T_Slope_2K.stats.txt"), slopeStats.ToString());
    File.WriteAllText(Path.Combine(outputDir, "T_Curvature_2K.stats.txt"), curvatureStats.ToString());
    File.WriteAllText(Path.Combine(outputDir, "T_Roughness_2K.stats.txt"), roughStats.ToString());
    File.WriteAllText(Path.Combine(outputDir, "T_Buildable_2K.stats.txt"), buildStats.ToString());
    File.WriteAllText(Path.Combine(outputDir, "T_Floodplain_2K.stats.txt"), floodStats.ToString());
    File.WriteAllText(Path.Combine(outputDir, "T_Geology_2K.stats.txt"), geologyStats.ToString());
}

double GeologyCode(TerrainSample s) => s.Biome switch
{
    "B05" or "B15" => .10,
    "B06" => .18,
    "B14" => .28,
    "B09" or "B16" => .38,
    "B12" or "B13" => .48,
    "B07" => .58,
    "B10" or "B04" or "B08" => .68,
    "B01" => .78,
    "B00" => .86,
    _ => .94
};

TerrainSample Sample(double x, double y)
{
    double macro = Fbm(x / 3300 + 5.1, y / 3300 - 2.7, 4) - .5;
    double detail = Fbm(x / 1050 - 8.4, y / 1050 + 7.2, 4) - .5;
    double h = cfg.TerrainFeaturesV2.BaseElevationMeters + x * .0032 - y * .0012 + macro * 56 + detail * 15;

    string biome = "B11"; double best = 0;
    double biomeM = baseRegion.Moisture, biomeT = baseRegion.TemperatureC;
    foreach (var r in organicRegions)
    {
        double w = RegionWeight(r, x, y);
        if (w <= 0) continue;
        double target = BiomeBase(r.Id);
        double relief = BiomeRelief(r.Id);
        double local = target + (Fbm(x / 1250 + r.Center[0] * .0003, y / 1250 + r.Center[1] * .0003, 3) - .5) * relief;
        h = Lerp(h, local, Math.Min(.78, w * .66));
        double score = w * (1 + 2200000 / Math.Max(2200000, r.Size[0] * r.Size[1]));
        if (score > best) { best = score; biome = r.Id; biomeM = r.Moisture; biomeT = r.TemperatureC; }
    }

    foreach (var f in cfg.TerrainFeaturesV2.Peaks) h += RotatedGaussian(x, y, f);
    foreach (var f in cfg.TerrainFeaturesV2.Depressions) h += RotatedGaussian(x, y, f);
    double edge = Smoothstep(cfg.TerrainFeaturesV2.EdgeRiseStartMeters, world / 2, Math.Max(Math.Abs(x), Math.Abs(y)));
    h += cfg.TerrainFeaturesV2.EdgeRiseMeters * edge * edge;

    double farm = 1 - Smoothstep(1500, 2450, Math.Sqrt(x * x + y * y));
    h = Lerp(h, 64 + 5 * macro, farm * .72);
    double city = 1 - Smoothstep(650, 1050, Math.Sqrt(x * x + y * y));
    h = Lerp(h, 72, city * .94);

    double lakeWet = 0;
    bool isWater = false;
    foreach (var lake in cfg.Lakes)
    {
        double d = LakeDistance(lake, x, y);
        if (d < 1.12)
        {
            double shore = lake.SurfaceMeters + 16 * Smoothstep(1, 1.12, d);
            if (d < 1) shore = lake.SurfaceMeters - lake.DepthMeters * Math.Pow(1 - d, 1.7);
            h = Math.Min(h, shore);
            lakeWet = Math.Max(lakeWet, 1 - Smoothstep(.9, 1.7, d));
            if (d < 1) { biome = "B08"; isWater = true; }
        }
        foreach (var island in lake.Islands)
        {
            double id = EllipseDistance(x, y, island.Center, island.Radius, island.RotationDeg);
            if (id >= 1.08) continue;
            double crown = island.HeightMeters * (1 - Smoothstep(.18, 1, id));
            double target = lake.SurfaceMeters + island.ShoreMeters + crown;
            h = Math.Max(h, target);
            lakeWet = Math.Max(lakeWet, .72 * (1 - Smoothstep(.75, 1.5, id)));
            if (id < 1) { biome = island.BiomeId; isWater = false; }
        }
    }

    double riverWet = 0;
    RiverHit? hit = ClosestRiver(x, y);
    if (hit != null && hit.Distance < hit.Segment.ValleyWidth)
    {
        var q = hit;
        double valleyK = 1 - Smoothstep(q.Segment.Width * .6, q.Segment.ValleyWidth, q.Distance);
        double channelK = 1 - Smoothstep(q.Segment.Width * .45, q.Segment.Width, q.Distance);
        double bankTarget = q.Surface + 4 + 24 * Math.Min(1, q.Distance / q.Segment.ValleyWidth);
        h = Math.Min(h, Lerp(h, bankTarget, valleyK * .88));
        h = Math.Min(h, Lerp(h, q.Surface - q.Segment.Depth, channelK));
        riverWet = Math.Max(channelK, valleyK * .72);
        if (channelK > .55) isWater = true;
    }

    // Construction terraces are part of the static landform, not floating building pads.
    // They are applied after water incision so ports, stilt villages and refuges have
    // explicit dry shelves while retaining a readable shoreline immediately outside.
    foreach (var terrace in cfg.TerrainFeaturesV2.SettlementTerraces)
    {
        double dx = x - terrace.Center[0], dy = y - terrace.Center[1];
        double d = Math.Sqrt(dx * dx + dy * dy);
        if (d >= terrace.RadiusMeters) continue;
        double k = 1 - Smoothstep(terrace.RadiusMeters * .58, terrace.RadiusMeters, d);
        double localTarget = terrace.ElevationMeters + terrace.ReliefMeters * (Fbm(x / 260 + 8.1, y / 260 - 4.7, 2) - .5);
        h = Lerp(h, localTarget, k * terrace.Strength);
        if (k > .28) { isWater = false; biome = terrace.BiomeId; }
    }

    double ctemp = cfg.ClimateV2.SeaLevelBaseC - cfg.ClimateV2.NorthCoolingC * (x / (world / 2))
        + cfg.ClimateV2.EastWarmingC * (y / (world / 2)) + cfg.ClimateV2.LapseRateCPerMeter * Math.Max(0, h - 50);
    ctemp = Lerp(ctemp, biomeT, best * .22);
    double volcanoHeat = Math.Exp(-((x + 6200) * (x + 6200) + (y + 5850) * (y + 5850)) / (2 * 950 * 950));
    ctemp += 8.5 * volcanoHeat + (Fbm(x / 2400 + 4, y / 2400 + 1, 3) - .5) * 1.6;

    double m = .43 + cfg.ClimateV2.MoistureEastGain * y / (world / 2) - cfg.ClimateV2.MoistureSouthGain * x / (world / 2);
    m = Lerp(m, biomeM, best * .36);
    m += cfg.ClimateV2.RiverMoistureGain * riverWet + cfg.ClimateV2.LakeMoistureGain * lakeWet;
    m += (Fbm(x / 2100 + 17, y / 2100 - 11, 3) - .5) * .11 - .18 * volcanoHeat;
    double rainShadow = Math.Exp(-((x + 5000) * (x + 5000) / (2 * 2200 * 2200) + (y + 4600) * (y + 4600) / (2 * 1900 * 1900)));
    m -= .16 * rainShadow + Math.Max(0, h - 850) * .00010;

    return new TerrainSample(Math.Clamp(h, cfg.World.ElevationClampMin, cfg.World.ElevationClampMax), Clamp01(m), Clamp01((ctemp - cfg.ClimateV2.TemperatureMinC) / (cfg.ClimateV2.TemperatureMaxC - cfg.ClimateV2.TemperatureMinC)), biome, isWater);
}

double LakeDistance(LakeConfig lake, double x, double y)
{
    double d = EllipseDistance(x, y, lake.Center, lake.Radius, lake.RotationDeg);
    double angle = Math.Atan2((y - lake.Center[1]) / lake.Radius[1], (x - lake.Center[0]) / lake.Radius[0]);
    double warp = lake.ShoreWarp * (Math.Sin(angle * 3 + .7) * .52 + Math.Sin(angle * 7 - 1.1) * .30 + Math.Sin(angle * 11 + 2.2) * .18);
    d += warp * Smoothstep(.35, 1.25, d);
    foreach (var lobe in lake.Lobes) d = Math.Min(d, EllipseDistance(x, y, lobe.Center, lobe.Radius, lobe.RotationDeg));
    return d;
}

double EllipseDistance(double x, double y, double[] center, double[] radius, double rotationDeg)
{
    double a = -rotationDeg * Math.PI / 180, ca = Math.Cos(a), sa = Math.Sin(a);
    double dx = x - center[0], dy = y - center[1];
    double u = dx * ca - dy * sa, v = dx * sa + dy * ca;
    return Math.Sqrt(u * u / (radius[0] * radius[0]) + v * v / (radius[1] * radius[1]));
}

double RegionWeight(RegionConfig r, double x, double y)
{
    double a = -r.RotationDeg * Math.PI / 180, ca = Math.Cos(a), sa = Math.Sin(a);
    double dx = x - r.Center[0], dy = y - r.Center[1];
    double u = dx * ca - dy * sa, v = dx * sa + dy * ca;
    double hx = Math.Max(50, r.Size[0] / 2), hy = Math.Max(50, r.Size[1] / 2);
    double warp = (Fbm(x / 1200 + r.Center[0] * .001, y / 1200 + r.Center[1] * .001, 3) - .5) * .13;
    double d = Math.Sqrt(u * u / (hx * hx) + v * v / (hy * hy)) + warp;
    double blend = Math.Clamp(r.BlendMeters / Math.Max(hx, hy), .04, .30);
    return 1 - Smoothstep(1 - blend, 1 + blend, d);
}

double RotatedGaussian(double x, double y, Feature f)
{
    double a = -f.RotationDeg * Math.PI / 180, ca = Math.Cos(a), sa = Math.Sin(a);
    double dx = x - f.Center[0], dy = y - f.Center[1];
    double u = dx * ca - dy * sa, v = dx * sa + dy * ca;
    return f.Height * Math.Exp(-.5 * (u * u / (f.Sigma[0] * f.Sigma[0]) + v * v / (f.Sigma[1] * f.Sigma[1])));
}

RiverHit? ClosestRiver(double x, double y)
{
    RiverHit? best = null;
    foreach (var s in riverSegments)
    {
        if (x < s.MinX - s.ValleyWidth || x > s.MaxX + s.ValleyWidth || y < s.MinY - s.ValleyWidth || y > s.MaxY + s.ValleyWidth) continue;
        double vx = s.X1 - s.X0, vy = s.Y1 - s.Y0, len2 = vx * vx + vy * vy;
        double t = len2 < 1e-8 ? 0 : Math.Clamp(((x - s.X0) * vx + (y - s.Y0) * vy) / len2, 0, 1);
        double px = s.X0 + vx * t, py = s.Y0 + vy * t, d = Math.Sqrt((x - px) * (x - px) + (y - py) * (y - py));
        if (best == null || d < best.Distance) best = new RiverHit(s, d, Lerp(s.Surface0, s.Surface1, t));
    }
    return best;
}

void GeneratePreviews()
{
    const int n = 1024;
    var samples = new TerrainSample[n * n];
    for (int r = 0; r < n; r++) for (int c = 0; c < n; c++) samples[r * n + c] = Sample(world / 2 - r * world / (n - 1), -world / 2 + c * world / (n - 1));
    byte[] top = new byte[n * n * 3];
    for (int r = 0; r < n; r++) for (int c = 0; c < n; c++)
    {
        var s = samples[r * n + c]; var col = NaturalColor(s); double hl = Hillshade(samples, n, r, c); int p = (r * n + c) * 3;
        top[p] = Tone(col.R, hl); top[p + 1] = Tone(col.G, hl); top[p + 2] = Tone(col.B, hl);
    }
    OverlayPaths(top, n, n);
    Png8Writer.Write(Path.Combine(root, "terrain_layout_topdown.png"), n, n, top);
    Png8Writer.Write(Path.Combine(outputDir, "terrain_preview_topdown.png"), n, n, top);

    const int w = 1600, h = 900, pw = 780, ph = 420;
    byte[] board = new byte[w * h * 3]; for (int i = 0; i < board.Length; i += 3) { board[i] = 15; board[i + 1] = 24; board[i + 2] = 35; }
    DrawPanel(board, w, 12, 12, pw, ph, samples, n, 0); DrawPanel(board, w, 808, 12, pw, ph, samples, n, 1);
    DrawPanel(board, w, 12, 468, pw, ph, samples, n, 2); DrawPanel(board, w, 808, 468, pw, ph, samples, n, 3);
    Png8Writer.Write(Path.Combine(root, "地图预览效果图.png"), w, h, board);
    Console.WriteLine("Saved terrain_layout_topdown.png and 地图预览效果图.png");
}

void GenerateRegionalPreviews()
{
    const int n = 1024;
    var regions = new[]
    {
        ("区域预览_00_中央王城圈.png", -3000d, 3000d, -3000d, 3000d),
        ("区域预览_01_西北霜牙雪域.png", 2200d, 8192d, -8192d, -1700d),
        ("区域预览_02_东北翠河草甸雨林.png", 2200d, 8192d, 1700d, 8192d),
        ("区域预览_03_西南赤烬火山峡谷.png", -8192d, -2200d, -8192d, -1700d),
        ("区域预览_04_东南千岛湖湿地.png", -8192d, -2200d, 1700d, 8192d),
    };
    foreach (var region in regions)
    {
        var samples = new TerrainSample[n * n];
        for (int r = 0; r < n; r++)
        {
            double x = Lerp(region.Item2, region.Item3, 1 - (double)r / (n - 1));
            for (int c = 0; c < n; c++)
            {
                double y = Lerp(region.Item4, region.Item5, (double)c / (n - 1));
                samples[r * n + c] = Sample(x, y);
            }
        }
        byte[] image = new byte[n * n * 3];
        for (int r = 0; r < n; r++) for (int c = 0; c < n; c++)
        {
            var s = samples[r * n + c];
            var col = NaturalColor(s);
            double shade = Hillshade(samples, n, r, c);
            int p = (r * n + c) * 3;
            image[p] = Tone(col.R, shade); image[p + 1] = Tone(col.G, shade); image[p + 2] = Tone(col.B, shade);
        }
        OverlayRegionPaths(image, n, region.Item2, region.Item3, region.Item4, region.Item5);
        Png8Writer.Write(Path.Combine(root, region.Item1), n, n, image);
        Console.WriteLine($"Saved {region.Item1}");
    }
}

void GenerateRegionalDetailedPreviews()
{
    const int n = 512, panelW = 760, panelH = 520, boardW = panelW * 2, boardH = panelH * 2;
    var regions = new[]
    {
        ("区域详细预览_00_中央王城圈.png", -3000d, 3000d, -3000d, 3000d),
        ("区域详细预览_01_西北霜牙雪域.png", 2200d, 8192d, -8192d, -1700d),
        ("区域详细预览_02_东北翠河草甸雨林.png", 2200d, 8192d, 1700d, 8192d),
        ("区域详细预览_03_西南赤烬火山峡谷.png", -8192d, -2200d, -8192d, -1700d),
        ("区域详细预览_04_东南千岛湖湿地.png", -8192d, -2200d, 1700d, 8192d),
    };
    foreach (var region in regions)
    {
        var samples = new TerrainSample[n * n];
        for (int r = 0; r < n; r++) for (int c = 0; c < n; c++)
        {
            double x = Lerp(region.Item2, region.Item3, 1 - (double)r / (n - 1));
            double y = Lerp(region.Item4, region.Item5, (double)c / (n - 1));
            samples[r * n + c] = Sample(x, y);
        }
        byte[] board = new byte[boardW * boardH * 3];
        for (int p = 0; p < board.Length; p += 3) { board[p] = 15; board[p + 1] = 24; board[p + 2] = 35; }
        DrawRegionalDetailedPanel(board, boardW, 0, 0, panelW, panelH, samples, n, 0, region.Item2, region.Item3, region.Item4, region.Item5, true);
        DrawRegionalDetailedPanel(board, boardW, panelW, 0, panelW, panelH, samples, n, 1, region.Item2, region.Item3, region.Item4, region.Item5, false);
        DrawRegionalDetailedPanel(board, boardW, 0, panelH, panelW, panelH, samples, n, 2, region.Item2, region.Item3, region.Item4, region.Item5, false);
        DrawRegionalDetailedPanel(board, boardW, panelW, panelH, panelW, panelH, samples, n, 3, region.Item2, region.Item3, region.Item4, region.Item5, false);
        Png8Writer.Write(Path.Combine(root, region.Item1), boardW, boardH, board);
        Console.WriteLine($"Saved {region.Item1}");
    }
}

void DrawRegionalDetailedPanel(byte[] dst, int dw, int ox, int oy, int pw, int ph, TerrainSample[] src, int n, int mode, double minX, double maxX, double minY, double maxY, bool overlays)
{
    double localMinHeight = src.Min(s => s.H), localMaxHeight = src.Max(s => s.H);
    for (int y = 0; y < ph; y++) for (int x = 0; x < pw; x++)
    {
        int sr = y * n / ph, sc = x * n / pw; var s = src[sr * n + sc]; (byte R, byte G, byte B) col;
        if (mode == 0) { col = NaturalColor(s); double shade = Hillshade(src, n, sr, sc); col = (Tone(col.R, shade), Tone(col.G, shade), Tone(col.B, shade)); }
        else if (mode == 1) { double q = Clamp01((s.H - localMinHeight) / Math.Max(1, localMaxHeight - localMinHeight)); byte v = (byte)(28 + 220 * q); col = ((byte)(v * .92), v, (byte)Math.Min(255, v * 1.05)); }
        else if (mode == 2) col = MoistureColor(s.M); else col = TemperatureColor(s.T);
        int p = ((oy + y) * dw + ox + x) * 3; dst[p] = col.R; dst[p + 1] = col.G; dst[p + 2] = col.B;
    }
    if (overlays) OverlayRegionalDetailedPaths(dst, dw, ox, oy, pw, ph, minX, maxX, minY, maxY);
}

void OverlayRegionalDetailedPaths(byte[] img, int dw, int ox, int oy, int pw, int ph, double minX, double maxX, double minY, double maxY)
{
    (int X, int Y) ToPanel(double[] p) => (ox + (int)Math.Round((p[1] - minY) / (maxY - minY) * (pw - 1)), oy + (int)Math.Round((maxX - p[0]) / (maxX - minX) * (ph - 1)));
    foreach (var road in cfg.Roads) for (int i = 0; i + 1 < road.Waypoints.Count; i++) DrawLine(img, dw, oy + ph, ToPanel(road.Waypoints[i]), ToPanel(road.Waypoints[i + 1]), road.Type == "trail" ? ((byte)190, (byte)168, (byte)118) : ((byte)224, (byte)198, (byte)135), road.Type == "main" ? 3 : 2);
    foreach (var river in cfg.Rivers) for (int i = 0; i + 1 < river.Waypoints.Count; i++) DrawLine(img, dw, oy + ph, ToPanel(river.Waypoints[i]), ToPanel(river.Waypoints[i + 1]), ((byte)48, (byte)152, (byte)218), river.Role == "main" ? 4 : 2);
    foreach (var poi in cfg.StaticPois)
    {
        var p = ToPanel(poi.Center);
        if (p.X >= ox - 8 && p.X < ox + pw + 8 && p.Y >= oy - 8 && p.Y < oy + ph + 8) DrawDot(img, dw, oy + ph, p, poi.Scale == "global" ? ((byte)244, (byte)211, (byte)92) : ((byte)232, (byte)226, (byte)205), poi.Scale == "global" ? 6 : 4);
    }
}

void OverlayRegionPaths(byte[] img, int n, double minX, double maxX, double minY, double maxY)
{
    (int X, int Y) ToRegionPixel(double[] p) => (
        (int)Math.Round((p[1] - minY) / (maxY - minY) * (n - 1)),
        (int)Math.Round((maxX - p[0]) / (maxX - minX) * (n - 1)));
    foreach (var road in cfg.Roads)
        for (int i = 0; i + 1 < road.Waypoints.Count; i++)
            DrawLine(img, n, n, ToRegionPixel(road.Waypoints[i]), ToRegionPixel(road.Waypoints[i + 1]), road.Type == "trail" ? ((byte)190, (byte)168, (byte)118) : ((byte)224, (byte)198, (byte)135), road.Type == "main" ? 3 : 2);
    foreach (var river in cfg.Rivers)
        for (int i = 0; i + 1 < river.Waypoints.Count; i++)
            DrawLine(img, n, n, ToRegionPixel(river.Waypoints[i]), ToRegionPixel(river.Waypoints[i + 1]), ((byte)48, (byte)152, (byte)218), river.Role == "main" ? 4 : 2);
    foreach (var poi in cfg.StaticPois)
    {
        var p = ToRegionPixel(poi.Center);
        if (p.X >= -8 && p.X <= n + 8 && p.Y >= -8 && p.Y <= n + 8)
            DrawDot(img, n, n, p, poi.Scale == "global" ? ((byte)244, (byte)211, (byte)92) : ((byte)232, (byte)226, (byte)205), poi.Scale == "global" ? 6 : 4);
    }
}

void DrawPanel(byte[] dst, int dw, int ox, int oy, int pw, int ph, TerrainSample[] src, int n, int mode)
{
    for (int y = 0; y < ph; y++) for (int x = 0; x < pw; x++)
    {
        int sr = y * n / ph, sc = x * n / pw; var s = src[sr * n + sc]; (byte R, byte G, byte B) col;
        if (mode == 0) { col = NaturalColor(s); double shade = Hillshade(src, n, sr, sc); col = (Tone(col.R, shade), Tone(col.G, shade), Tone(col.B, shade)); }
        else if (mode == 1) { double q = NormalizeHeight(s.H); byte v = (byte)(28 + 220 * q); col = ((byte)(v * .92), v, (byte)Math.Min(255, v * 1.05)); }
        else if (mode == 2) col = MoistureColor(s.M); else col = TemperatureColor(s.T);
        int p = ((oy + y) * dw + ox + x) * 3; dst[p] = col.R; dst[p + 1] = col.G; dst[p + 2] = col.B;
    }
}

double Hillshade(TerrainSample[] a, int n, int r, int c)
{
    int r0 = Math.Max(0, r - 1), r1 = Math.Min(n - 1, r + 1), c0 = Math.Max(0, c - 1), c1 = Math.Min(n - 1, c + 1);
    double dx = (a[r0 * n + c].H - a[r1 * n + c].H) / 32, dy = (a[r * n + c1].H - a[r * n + c0].H) / 32;
    double nx = -dx, ny = -dy, nz = 1, len = Math.Sqrt(nx * nx + ny * ny + nz * nz); nx /= len; ny /= len; nz /= len;
    return Math.Clamp(.62 + .55 * (nx * -.45 + ny * -.35 + nz * .82), .32, 1.22);
}

void OverlayPaths(byte[] img, int w, int h)
{
    foreach (var road in cfg.Roads) for (int i = 0; i + 1 < road.Waypoints.Count; i++) DrawLine(img, w, h, ToPixel(road.Waypoints[i], w, h), ToPixel(road.Waypoints[i + 1], w, h), road.Type == "trail" ? ((byte)190, (byte)168, (byte)118) : ((byte)224, (byte)198, (byte)135), road.Type == "main" ? 3 : 2);
    foreach (var river in cfg.Rivers) for (int i = 0; i + 1 < river.Waypoints.Count; i++) DrawLine(img, w, h, ToPixel(river.Waypoints[i], w, h), ToPixel(river.Waypoints[i + 1], w, h), (48, 152, 218), river.Role == "main" ? 4 : 2);
    foreach (var poi in cfg.StaticPois) DrawDot(img, w, h, ToPixel(poi.Center, w, h), poi.Scale == "global" ? ((byte)244, (byte)211, (byte)92) : ((byte)232, (byte)226, (byte)205), poi.Scale == "global" ? 5 : 3);
}

(int X, int Y) ToPixel(double[] p, int w, int h) => ((int)Math.Round((p[1] + world / 2) / world * (w - 1)), (int)Math.Round((world / 2 - p[0]) / world * (h - 1)));
void DrawLine(byte[] img, int w, int h, (int X, int Y) a, (int X, int Y) b, (byte R, byte G, byte B) col, int thick)
{
    int dx = Math.Abs(b.X - a.X), sx = a.X < b.X ? 1 : -1, dy = -Math.Abs(b.Y - a.Y), sy = a.Y < b.Y ? 1 : -1, err = dx + dy;
    while (true)
    {
        for (int yy = -thick; yy <= thick; yy++) for (int xx = -thick; xx <= thick; xx++) if (xx * xx + yy * yy <= thick * thick)
        { int x = a.X + xx, y = a.Y + yy; if (x >= 0 && x < w && y >= 0 && y < h) { int p = (y * w + x) * 3; img[p] = col.R; img[p + 1] = col.G; img[p + 2] = col.B; } }
        if (a.X == b.X && a.Y == b.Y) break; int e2 = 2 * err; if (e2 >= dy) { err += dy; a.X += sx; } if (e2 <= dx) { err += dx; a.Y += sy; }
    }
}

void DrawDot(byte[] img, int w, int h, (int X, int Y) p, (byte R, byte G, byte B) col, int radius)
{
    for (int yy=-radius; yy<=radius; yy++) for (int xx=-radius; xx<=radius; xx++) if (xx*xx+yy*yy<=radius*radius)
    { int x=p.X+xx,y=p.Y+yy; if(x>=0&&x<w&&y>=0&&y<h){int q=(y*w+x)*3;img[q]=col.R;img[q+1]=col.G;img[q+2]=col.B;} }
}

void WriteWaterCsv()
{
    var sb = new StringBuilder("# v2 water splines: x_m,y_m,surface_z_m,bed_z_m,width_m,valley_width_m,depth_m\n");
    foreach (var r in cfg.Rivers) { sb.AppendLine($"# River: {r.Name} ({r.Role})"); for (int i = 0; i < r.Waypoints.Count; i++) sb.AppendLine(string.Join(',', r.Waypoints[i][0].ToString("F1"), r.Waypoints[i][1].ToString("F1"), r.SurfaceMeters[i].ToString("F1"), (r.SurfaceMeters[i] - r.DepthMeters).ToString("F1"), r.WidthMeters.ToString("F1"), r.ValleyWidthMeters.ToString("F1"), r.DepthMeters.ToString("F1"))); }
    sb.AppendLine("# Lakes: name,x_m,y_m,radius_x_m,radius_y_m,surface_z_m,depth_m,rotation_deg,shore_warp");
    foreach (var l in cfg.Lakes)
    {
        sb.AppendLine($"{l.Name},{l.Center[0]:F1},{l.Center[1]:F1},{l.Radius[0]:F1},{l.Radius[1]:F1},{l.SurfaceMeters:F1},{l.DepthMeters:F1},{l.RotationDeg:F1},{l.ShoreWarp:F3}");
        foreach (var island in l.Islands) sb.AppendLine($"# Island,{l.Name},{island.Name},{island.Center[0]:F1},{island.Center[1]:F1},{island.Radius[0]:F1},{island.Radius[1]:F1},{island.HeightMeters:F1},{island.BiomeId}");
        foreach (var lobe in l.Lobes) sb.AppendLine($"# ShoreLobe,{l.Name},{lobe.Name},{lobe.Center[0]:F1},{lobe.Center[1]:F1},{lobe.Radius[0]:F1},{lobe.Radius[1]:F1},{lobe.RotationDeg:F1}");
    }
    File.WriteAllText(Path.Combine(root, "Data", "water_splines.csv"), sb.ToString(), Encoding.UTF8);
}

void WriteShorelineCsv()
{
    var shore = new StringBuilder("WaterID,WaterName,Closed,Seq,X_m,Y_m,ShoreType,Buffer_m,Notes\n");
    foreach (var w in cfg.ShorelineDesign.WaterBoundaries)
        foreach (var p in w.Points)
            shore.AppendLine(string.Join(',', Csv(w.WaterId), Csv(w.WaterName), w.Closed, p.Seq, p.X.ToString("F2"), p.Y.ToString("F2"), Csv(p.ShoreType), w.ShoreBufferMeters.ToString("F1"), Csv(w.Notes)));
    File.WriteAllText(Path.Combine(root, "Data", "lake_shoreline_splines.csv"), shore.ToString(), Encoding.UTF8);

    var islands = new StringBuilder("LakeID,IslandID,IslandName,Closed,Seq,X_m,Y_m,ShoreType,Buffer_m,Height_m,BiomeID,Notes\n");
    foreach (var island in cfg.ShorelineDesign.IslandBoundaries)
        foreach (var p in island.Points)
            islands.AppendLine(string.Join(',', Csv(island.LakeId), Csv(island.IslandId), Csv(island.IslandName), island.Closed, p.Seq, p.X.ToString("F2"), p.Y.ToString("F2"), Csv(p.ShoreType), island.ShoreBufferMeters.ToString("F1"), island.HeightMeters.ToString("F1"), Csv(island.BiomeId), Csv(island.Notes)));
    File.WriteAllText(Path.Combine(root, "Data", "island_shoreline_splines.csv"), islands.ToString(), Encoding.UTF8);

    var depths = new StringBuilder("WaterID,Surface_m,Seq,DistanceFromShore_m,Depth_m,SlopeClass\n");
    foreach (var profile in cfg.ShorelineDesign.DepthProfiles)
        foreach (var p in profile.Profile)
            depths.AppendLine(string.Join(',', Csv(profile.WaterId), profile.SurfaceMeters.ToString("F1"), p.Seq, p.DistanceFromShoreMeters.ToString("F1"), p.DepthMeters.ToString("F2"), Csv(p.SlopeClass)));
    File.WriteAllText(Path.Combine(root, "Data", "water_depth_profiles.csv"), depths.ToString(), Encoding.UTF8);
}
void WriteStaticPoiCsv()
{
    var sb = new StringBuilder("PoiID,Name,Category,Scale,CenterX_m,CenterY_m,VisibilityMeters,AssetKey,Region,Notes\n");
    foreach (var p in cfg.StaticPois) sb.AppendLine(string.Join(',', Csv(p.Id), Csv(p.Name), Csv(p.Category), Csv(p.Scale), p.Center[0].ToString("F1"), p.Center[1].ToString("F1"), p.VisibilityMeters.ToString("F0"), Csv(p.AssetKey), Csv(p.Region), Csv(p.Notes)));
    File.WriteAllText(Path.Combine(root, "Data", "static_poi_layout.csv"), sb.ToString(), Encoding.UTF8);
}

void WriteTerrainDesignCsv()
{
    var gates = new StringBuilder("GateID,Name,Type,CenterX_m,CenterY_m,Width_m,Region,Notes\n");
    foreach (var g in cfg.TerrainGates) gates.AppendLine(string.Join(',', Csv(g.Id), Csv(g.Name), Csv(g.Type), g.Center[0].ToString("F1"), g.Center[1].ToString("F1"), g.WidthMeters.ToString("F1"), Csv(g.Region), Csv(g.Notes)));
    File.WriteAllText(Path.Combine(root, "Data", "terrain_gates.csv"), gates.ToString(), Encoding.UTF8);

    var sites = new StringBuilder("SiteID,Name,RoadID,Type,CenterX_m,CenterY_m,Width_m,Length_m,AssetKey,Notes\n");
    foreach (var s in cfg.BridgeTunnelSites) sites.AppendLine(string.Join(',', Csv(s.Id), Csv(s.Name), Csv(s.Road), Csv(s.Type), s.Center[0].ToString("F1"), s.Center[1].ToString("F1"), s.WidthMeters.ToString("F1"), s.LengthMeters.ToString("F1"), Csv(s.AssetKey), Csv(s.Notes)));
    File.WriteAllText(Path.Combine(root, "Data", "bridge_tunnel_sites.csv"), sites.ToString(), Encoding.UTF8);

    var drainage = new StringBuilder("DrainageID,Name,Role,Width_m,Depth_m,Seq,X_m,Y_m\n");
    foreach (var d in cfg.TertiaryDrainage) for (int i = 0; i < d.Waypoints.Count; i++) drainage.AppendLine(string.Join(',', Csv(d.Id), Csv(d.Name), Csv(d.Role), d.WidthMeters.ToString("F1"), d.DepthMeters.ToString("F1"), i, d.Waypoints[i][0].ToString("F1"), d.Waypoints[i][1].ToString("F1")));
    File.WriteAllText(Path.Combine(root, "Data", "tertiary_drainage.csv"), drainage.ToString(), Encoding.UTF8);

    var transitions = new StringBuilder("TransitionID,Name,FromBiome,ToBiome,Width_m,Seq,X_m,Y_m,Notes\n");
    foreach (var t in cfg.TerrainTransitionBands) for (int i = 0; i < t.Spine.Count; i++) transitions.AppendLine(string.Join(',', Csv(t.Id), Csv(t.Name), Csv(t.From), Csv(t.To), t.WidthMeters.ToString("F1"), i, t.Spine[i][0].ToString("F1"), t.Spine[i][1].ToString("F1"), Csv(t.Notes)));
    File.WriteAllText(Path.Combine(root, "Data", "terrain_transition_bands.csv"), transitions.ToString(), Encoding.UTF8);

    var terraces = new StringBuilder("TerraceID,Name,CenterX_m,CenterY_m,Radius_m,Elevation_m,Relief_m,Strength,BiomeID\n");
    foreach (var t in cfg.TerrainFeaturesV2.SettlementTerraces) terraces.AppendLine(string.Join(',', Csv(t.Name), Csv(t.Name), t.Center[0].ToString("F1"), t.Center[1].ToString("F1"), t.RadiusMeters.ToString("F1"), t.ElevationMeters.ToString("F1"), t.ReliefMeters.ToString("F1"), t.Strength.ToString("F2"), Csv(t.BiomeId)));
    File.WriteAllText(Path.Combine(root, "Data", "settlement_terraces.csv"), terraces.ToString(), Encoding.UTF8);

    var earthwork = new StringBuilder("OverrideID,RoadID,StartX_m,StartY_m,EndX_m,EndY_m,Method,ConstructionClass,MaxCut_m,AssetKeys,Notes\n");
    foreach (var e in cfg.RoadEarthwork) earthwork.AppendLine(string.Join(',', Csv(e.Id), Csv(e.Road), e.Start[0].ToString("F1"), e.Start[1].ToString("F1"), e.End[0].ToString("F1"), e.End[1].ToString("F1"), Csv(e.Method), Csv(e.ConstructionClass), e.MaxCutMeters.ToString("F1"), Csv(string.Join('|', e.AssetKeys)), Csv(e.Notes)));
    File.WriteAllText(Path.Combine(root, "Data", "road_earthwork_overrides.csv"), earthwork.ToString(), Encoding.UTF8);
}

void WriteTerrainFieldCsv()
{
    const int grid = 129;
    var sb = new StringBuilder("ix,iy,x_m,y_m,height_m,moisture_01,temperature_c,biome_id\n");
    for (int ix = 0; ix < grid; ix++) for (int iy = 0; iy < grid; iy++)
    {
        double x = -world / 2 + ix * world / (grid - 1), y = -world / 2 + iy * world / (grid - 1); var s = Sample(x, y);
        double tc = cfg.ClimateV2.TemperatureMinC + s.T * (cfg.ClimateV2.TemperatureMaxC - cfg.ClimateV2.TemperatureMinC);
        sb.AppendLine($"{ix},{iy},{x:F1},{y:F1},{s.H:F3},{s.M:F5},{tc:F3},{s.Biome}");
    }
    File.WriteAllText(Path.Combine(root, "Data", "terrain_fields_128m.csv"), sb.ToString(), Encoding.UTF8);
}

void WriteRoadCsv()
{
    var sb = new StringBuilder("RoadID,Type,Width_m,Seq,X_m,Y_m,TerrainZ_m,RoadZ_m,SlopePct,Earthwork_m,Action\n");
    foreach (var road in cfg.Roads)
    {
        var points = new List<(double x, double y, double terrain)>();
        for (int i = 0; i + 1 < road.Waypoints.Count; i++)
        {
            double[] a = road.Waypoints[i], b = road.Waypoints[i + 1]; double len = Math.Sqrt(Math.Pow(b[0] - a[0], 2) + Math.Pow(b[1] - a[1], 2)); int count = Math.Max(1, (int)Math.Ceiling(len / 80));
            for (int k = i == 0 ? 0 : 1; k <= count; k++)
            {
                double t = (double)k / count, x = Lerp(a[0], b[0], t), y = Lerp(a[1], b[1], t);
                points.Add((x, y, Sample(x, y).H + .35));
            }
        }
        double grade = road.Type == "main" ? .08 : road.Type == "trail" ? .18 : .12;
        double[] profile = points.Select(p => p.terrain).ToArray();
        // Alternating forward/backward passes preserve both endpoints as far as possible while
        // enforcing a construction-ready longitudinal grade through local cuts, fills and bridges.
        for (int pass = 0; pass < 4; pass++)
        {
            for (int i = 1; i < points.Count; i++)
            {
                double ds = Math.Max(1, Math.Sqrt(Math.Pow(points[i].x - points[i - 1].x, 2) + Math.Pow(points[i].y - points[i - 1].y, 2)));
                profile[i] = Math.Clamp(profile[i], profile[i - 1] - grade * ds, profile[i - 1] + grade * ds);
            }
            for (int i = points.Count - 2; i >= 0; i--)
            {
                double ds = Math.Max(1, Math.Sqrt(Math.Pow(points[i + 1].x - points[i].x, 2) + Math.Pow(points[i + 1].y - points[i].y, 2)));
                profile[i] = Math.Clamp(profile[i], profile[i + 1] - grade * ds, profile[i + 1] + grade * ds);
            }
        }
        for (int i = 0; i < points.Count; i++)
        {
            double slope = 0;
            if (i > 0) { double ds = Math.Max(1, Math.Sqrt(Math.Pow(points[i].x - points[i - 1].x, 2) + Math.Pow(points[i].y - points[i - 1].y, 2))); slope = (profile[i] - profile[i - 1]) / ds * 100; }
            double earth = profile[i] - points[i].terrain, ae = Math.Abs(earth);
            string action = ae <= 1.5 ? "KEEP" : ae <= 8 ? (earth > 0 ? "FILL" : "CUT") : earth > 0 ? "BRIDGE_OR_FILL" : "TUNNEL_OR_CUT";
            sb.AppendLine($"{road.Name},{road.Type},{road.WidthMeters:F1},{i},{points[i].x:F1},{points[i].y:F1},{points[i].terrain:F1},{profile[i]:F1},{slope:F2},{earth:F1},{action}");
        }
    }
    File.WriteAllText(Path.Combine(root, "Data", "road_paths.csv"), sb.ToString(), Encoding.UTF8);
}

void WriteAssetManifest()
{
    var sb = new StringBuilder("BiomeID,BiomeName,CenterX_m,CenterY_m,SizeX_m,SizeY_m,Blend_m,Role,ElevMin_m,ElevMax_m,MaterialSet,DataLayer,PrimaryTree,Shrub,Grass,Meshes\n");
    foreach (var r in cfg.Regions) sb.AppendLine(string.Join(',', Csv(r.Id), Csv(r.Name), r.Center[0].ToString("F1"), r.Center[1].ToString("F1"), r.Size[0].ToString("F1"), r.Size[1].ToString("F1"), r.BlendMeters.ToString("F1"), Csv(string.IsNullOrEmpty(r.Role) ? "normal" : r.Role), r.Elevation[0].ToString("F1"), r.Elevation[1].ToString("F1"), Csv(r.Assets.MaterialSet), Csv(r.Assets.DataLayer), Csv(r.Assets.Tree), Csv(r.Assets.Shrub), Csv(r.Assets.Grass), Csv(string.Join('|', r.Assets.Meshes))));
    File.WriteAllText(Path.Combine(outputDir, cfg.Output.AssetManifestFile), sb.ToString(), Encoding.UTF8);
}

void WriteReport()
{
    var sb = new StringBuilder(); sb.AppendLine("大地图设计校验报告 | organic_watershed_v3"); sb.AppendLine($"配置 v{cfg.Version} | 世界 {world / 1000:F3} km × {world / 1000:F3} km | 区域 {cfg.Regions.Count} | 河流 {cfg.Rivers.Count} | 道路 {cfg.Roads.Count} | 静态POI {cfg.StaticPois.Count} | 湖岛 {cfg.Lakes.Sum(l=>l.Islands.Count)}");
    sb.AppendLine("\n【河流纵坡】"); foreach (var r in cfg.Rivers) sb.AppendLine($"{r.Name,-22} {r.SurfaceMeters[0],6:F0}m → {r.SurfaceMeters[^1],6:F0}m | 单调下降: {r.SurfaceMeters.Zip(r.SurfaceMeters.Skip(1)).All(p => p.First > p.Second)} | 宽 {r.WidthMeters:F0}m / 河谷 {r.ValleyWidthMeters:F0}m");
    sb.AppendLine("\n【关键点采样】"); foreach (var p in new[] { ("王城",0d,0d), ("雪山源区",6600d,-6200d), ("东北草甸",5200d,5000d), ("西南火山",-6200d,-5850d), ("千岛湖深水",-5050d,5000d), ("北湖港台地",-2900d,3000d), ("沼泽村台地",-6100d,3900d), ("高山避难所",5000d,-4500d) }) { var s=Sample(p.Item2,p.Item3); sb.AppendLine($"{p.Item1,-10} H={s.H,7:F1}m  M={s.M:F3}  T01={s.T:F3}  Biome={s.Biome}  Water={s.Water}"); }
    sb.AppendLine("\n【说明】控制图、预览、水系 Z、道路 Z 均由 Program.cs 的同一 Sample() 函数生成；旧版 biomes.csv 只保留为 UE 资产/PCG 参数兼容数据，不再驱动地形。"); File.WriteAllText(Path.Combine(root, "Data", "build_report.txt"), sb.ToString(), Encoding.UTF8);
}

void WriteReadme() => File.WriteAllText(Path.Combine(outputDir, cfg.Output.ReadmeFile), $"Generated from Config/terrain_config.json v{cfg.Version} using organic_watershed_v3.\nResolution: {size}x{size}, 16-bit linear grayscale.\nHeight normalization: {cfg.World.HeightMinMeters:F0}..{cfg.World.HeightMaxMeters:F0} m.\nCoordinate: image top=north (+X), right=east (+Y).\nGuidance maps: T_Slope_2K, T_Curvature_2K, T_Roughness_2K, T_Buildable_2K, T_Floodplain_2K, T_Geology_2K.\nDesign CSVs: terrain_gates, bridge_tunnel_sites, road_earthwork_overrides, settlement_terraces, tertiary_drainage, terrain_transition_bands, lake_shoreline_splines, island_shoreline_splines, water_depth_profiles.\nPreviews: terrain_preview_topdown.png, root 地图预览效果图.png, five regional previews, and five regional detailed four-layer previews in the project root.\n", Encoding.UTF8);
List<RiverSegment> BuildRiverSegments(List<RiverConfig> rivers) { var list = new List<RiverSegment>(); foreach (var r in rivers) for (int i = 0; i + 1 < r.Waypoints.Count; i++) list.Add(new RiverSegment(r, i)); return list; }

double BiomeBase(string id) => id switch { "B00"=>72,"B01"=>62,"B02"=>94,"B03"=>145,"B04"=>48,"B05"=>310,"B06"=>215,"B07"=>135,"B08"=>48,"B09"=>235,"B10"=>43,"B12"=>210,"B13"=>105,"B14"=>260,"B15"=>270,"B16"=>305,_=>96 };
double BiomeRelief(string id) => id switch { "B00"=>2,"B01"=>10,"B02"=>38,"B03"=>105,"B04"=>14,"B05"=>180,"B06"=>120,"B07"=>135,"B08"=>18,"B09"=>160,"B10"=>12,"B12"=>120,"B13"=>82,"B14"=>170,"B15"=>70,"B16"=>150,_=>60 };
(byte R,byte G,byte B) NaturalColor(TerrainSample s)
{
    if (s.Water) return (44, 126, 177);
    double wet = Smoothstep(.22, .78, s.M), dry = 1 - wet;
    double r = Lerp(174, 62, wet), g = Lerp(146, 132, wet), b = Lerp(82, 72, wet);
    if (s.Biome is "B14") { r = Lerp(r, 145, .24); g = Lerp(g, 78, .24); b = Lerp(b, 52, .24); }
    double rock = Smoothstep(420, 920, s.H), snow = Smoothstep(600, 1050, s.H) * (1 - Smoothstep(.52, .70, s.T));
    r = Lerp(r, 133, rock * .36); g = Lerp(g, 128, rock * .36); b = Lerp(b, 121, rock * .36);
    r = Lerp(r, 225, snow); g = Lerp(g, 234, snow); b = Lerp(b, 237, snow);
    return ((byte)Math.Clamp(r,0,255),(byte)Math.Clamp(g,0,255),(byte)Math.Clamp(b,0,255));
}
(byte R,byte G,byte B) MoistureColor(double q) => ((byte)(34 + 25 * q), (byte)(48 + 155 * q), (byte)(65 + 175 * q));
(byte R,byte G,byte B) TemperatureColor(double q) { q=Clamp01(q); return q<.5 ? ((byte)(35+260*q),(byte)(95+210*q),(byte)(190-100*q)) : ((byte)(165+180*(q-.5)),(byte)(200-300*(q-.5)),(byte)(140-220*(q-.5))); }
byte Tone(byte v,double s)=>(byte)Math.Clamp(v*s,0,255);
double NormalizeHeight(double h)=>Clamp01((h-cfg.World.HeightMinMeters)/(cfg.World.HeightMaxMeters-cfg.World.HeightMinMeters));
static double Lerp(double a,double b,double t)=>a+(b-a)*t; static double Clamp01(double x)=>Math.Clamp(x,0,1);
static double Smoothstep(double a,double b,double x) { double t=Clamp01((x-a)/(b-a)); return t*t*(3-2*t); }
static double Hash(double x,double y) { double s=Math.Sin(x*127.1+y*311.7)*43758.5453123; return s-Math.Floor(s); }
static double Noise(double x,double y) { double ix=Math.Floor(x),iy=Math.Floor(y),fx=x-ix,fy=y-iy; double ux=fx*fx*(3-2*fx),uy=fy*fy*(3-2*fy); double a=Hash(ix,iy),b=Hash(ix+1,iy),c=Hash(ix,iy+1),d=Hash(ix+1,iy+1); return Lerp(Lerp(a,b,ux),Lerp(c,d,ux),uy); }
static double Fbm(double x,double y,int oct) { double sum=0,amp=.5,norm=0; for(int i=0;i<oct;i++){sum+=Noise(x,y)*amp;norm+=amp;x=x*2.03+17.1;y=y*2.03-9.2;amp*=.5;}return sum/norm; }
static void Put16(byte[] row,int c,double q){ushort v=(ushort)Math.Round(Clamp01(q)*65535);int p=1+c*2;row[p]=(byte)(v>>8);row[p+1]=(byte)v;}
static string Csv(string s)=>s.Contains(',')||s.Contains('"')?"\""+s.Replace("\"","\"\"")+"\"":s;

record TerrainSample(double H,double M,double T,string Biome,bool Water); record RiverHit(RiverSegment Segment,double Distance,double Surface);
sealed class TerrainConfig { public int Version{get;set;} public WorldConfig World{get;set;}=new(); public OutputConfig Output{get;set;}=new(); public List<RegionConfig> Regions{get;set;}=new(); public List<RiverConfig> Rivers{get;set;}=new(); public List<LakeConfig> Lakes{get;set;}=new(); public TerrainFeatures TerrainFeaturesV2{get;set;}=new(); public ClimateConfig ClimateV2{get;set;}=new(); public List<RoadConfig> Roads{get;set;}=new(); public List<StaticPoiConfig> StaticPois{get;set;}=new(); public List<TerrainGateConfig> TerrainGates{get;set;}=new(); public List<BridgeTunnelSiteConfig> BridgeTunnelSites{get;set;}=new(); public List<RoadEarthworkConfig> RoadEarthwork{get;set;}=new(); public ShorelineDesignConfig ShorelineDesign{get;set;}=new(); public List<DrainageConfig> TertiaryDrainage{get;set;}=new(); public List<TransitionBandConfig> TerrainTransitionBands{get;set;}=new(); public TerrainGuidanceConfig TerrainGuidance{get;set;}=new(); }
sealed class WorldConfig { public double SizeMeters{get;set;} public int Resolution{get;set;} public double HeightMinMeters{get;set;} public double HeightMaxMeters{get;set;} public double ElevationClampMin{get;set;} public double ElevationClampMax{get;set;} }
sealed class OutputConfig { public string Directory{get;set;}="GeneratedTerrainMaps"; public string HeightFile{get;set;}="T_Heightmap_16K.png"; public string MoistureFile{get;set;}="T_Moisture_16K.png"; public string TemperatureFile{get;set;}="T_Temperature_16K.png"; public string AssetManifestFile{get;set;}="terrain_assets_manifest.csv"; public string ReadmeFile{get;set;}="README.txt"; }
sealed class RegionConfig { public string Id{get;set;}=""; public string Name{get;set;}=""; public double[] Center{get;set;}=[0,0]; public double[] Size{get;set;}=[1,1]; public double RotationDeg{get;set;} public double BlendMeters{get;set;}=360; public double[] Elevation{get;set;}=[0,0]; public double Moisture{get;set;}=.5; public double TemperatureC{get;set;}=18; public string Role{get;set;}=""; public RegionAssets Assets{get;set;}=new(); }
sealed class RegionAssets { public string MaterialSet{get;set;}=""; public string DataLayer{get;set;}=""; public string Tree{get;set;}=""; public string Shrub{get;set;}=""; public string Grass{get;set;}=""; public List<string> Meshes{get;set;}=new(); }
sealed class RiverConfig { public string Name{get;set;}=""; public string Role{get;set;}=""; public List<double[]> Waypoints{get;set;}=new(); public List<double> SurfaceMeters{get;set;}=new(); public double WidthMeters{get;set;} public double ValleyWidthMeters{get;set;} public double DepthMeters{get;set;} }
sealed class RiverSegment { public double X0,Y0,X1,Y1,Surface0,Surface1,Width,ValleyWidth,Depth,MinX,MaxX,MinY,MaxY; public RiverSegment(RiverConfig r,int i){X0=r.Waypoints[i][0];Y0=r.Waypoints[i][1];X1=r.Waypoints[i+1][0];Y1=r.Waypoints[i+1][1];Surface0=r.SurfaceMeters[i];Surface1=r.SurfaceMeters[i+1];Width=r.WidthMeters;ValleyWidth=r.ValleyWidthMeters;Depth=r.DepthMeters;MinX=Math.Min(X0,X1);MaxX=Math.Max(X0,X1);MinY=Math.Min(Y0,Y1);MaxY=Math.Max(Y0,Y1);} }
sealed class LakeConfig { public string Name{get;set;}=""; public double[] Center{get;set;}=[0,0]; public double[] Radius{get;set;}=[1,1]; public double SurfaceMeters{get;set;} public double DepthMeters{get;set;} public double RotationDeg{get;set;} public double ShoreWarp{get;set;} public List<LakeLobe> Lobes{get;set;}=new(); public List<LakeIsland> Islands{get;set;}=new(); }
sealed class LakeLobe { public string Name{get;set;}=""; public double[] Center{get;set;}=[0,0]; public double[] Radius{get;set;}=[1,1]; public double RotationDeg{get;set;} }
sealed class LakeIsland { public string Name{get;set;}=""; public double[] Center{get;set;}=[0,0]; public double[] Radius{get;set;}=[1,1]; public double RotationDeg{get;set;} public double HeightMeters{get;set;}=12; public double ShoreMeters{get;set;}=1.5; public string BiomeId{get;set;}="B04"; }
sealed class TerrainFeatures { public double BaseElevationMeters{get;set;}=94; public double EdgeRiseStartMeters{get;set;}=7200; public double EdgeRiseMeters{get;set;}=520; public List<Feature> Peaks{get;set;}=new(); public List<Feature> Depressions{get;set;}=new(); public List<SettlementTerrace> SettlementTerraces{get;set;}=new(); }
sealed class SettlementTerrace { public string Name{get;set;}=""; public double[] Center{get;set;}=[0,0]; public double RadiusMeters{get;set;}=100; public double ElevationMeters{get;set;} public double ReliefMeters{get;set;}=2; public double Strength{get;set;}=.95; public string BiomeId{get;set;}="B01"; }
sealed class Feature { public string Name{get;set;}=""; public double[] Center{get;set;}=[0,0]; public double Height{get;set;} public double[] Sigma{get;set;}=[1,1]; public double RotationDeg{get;set;} }
sealed class ClimateConfig { public double TemperatureMinC{get;set;}=-24; public double TemperatureMaxC{get;set;}=38; public double SeaLevelBaseC{get;set;}=21.5; public double NorthCoolingC{get;set;}=7; public double EastWarmingC{get;set;}=1.5; public double LapseRateCPerMeter{get;set;}=-.0062; public double MoistureEastGain{get;set;}=.18; public double MoistureSouthGain{get;set;}=.10; public double RiverMoistureGain{get;set;}=.30; public double LakeMoistureGain{get;set;}=.34; }
sealed class RoadConfig { public string Name{get;set;}=""; public string Type{get;set;}=""; public double WidthMeters{get;set;} public bool Closed{get;set;} public List<double[]> Waypoints{get;set;}=new(); }
sealed class StaticPoiConfig { public string Id{get;set;}=""; public string Name{get;set;}=""; public string Category{get;set;}=""; public string Scale{get;set;}="local"; public double[] Center{get;set;}=[0,0]; public double VisibilityMeters{get;set;}=800; public string AssetKey{get;set;}=""; public string Region{get;set;}=""; public string Notes{get;set;}=""; }
sealed class TerrainGateConfig { public string Id{get;set;}=""; public string Name{get;set;}=""; public string Type{get;set;}=""; public double[] Center{get;set;}=[0,0]; public double WidthMeters{get;set;} public string Region{get;set;}=""; public string Notes{get;set;}=""; }
sealed class BridgeTunnelSiteConfig { public string Id{get;set;}=""; public string Name{get;set;}=""; public string Road{get;set;}=""; public string Type{get;set;}=""; public double[] Center{get;set;}=[0,0]; public double WidthMeters{get;set;} public double LengthMeters{get;set;} public string AssetKey{get;set;}=""; public string Notes{get;set;}=""; }
sealed class RoadEarthworkConfig { public string Id{get;set;}=""; public string Road{get;set;}=""; public double[] Start{get;set;}=[0,0]; public double[] End{get;set;}=[0,0]; public string Method{get;set;}=""; public string ConstructionClass{get;set;}=""; public double MaxCutMeters{get;set;} public List<string> AssetKeys{get;set;}=new(); public string Notes{get;set;}=""; }
sealed class ShorelineDesignConfig { public int Version{get;set;}=1; public List<WaterBoundaryConfig> WaterBoundaries{get;set;}=new(); public List<IslandBoundaryConfig> IslandBoundaries{get;set;}=new(); public List<DepthProfileConfig> DepthProfiles{get;set;}=new(); public string Notes{get;set;}=""; }
sealed class ShorePointConfig { public int Seq{get;set;} public double X{get;set;} public double Y{get;set;} public string ShoreType{get;set;}=""; }
sealed class WaterBoundaryConfig { public string WaterId{get;set;}=""; public string WaterName{get;set;}=""; public bool Closed{get;set;} public double ShoreBufferMeters{get;set;} public List<ShorePointConfig> Points{get;set;}=new(); public string Notes{get;set;}=""; }
sealed class IslandBoundaryConfig { public string LakeId{get;set;}=""; public string IslandId{get;set;}=""; public string IslandName{get;set;}=""; public bool Closed{get;set;} public double ShoreBufferMeters{get;set;} public double HeightMeters{get;set;} public string BiomeId{get;set;}=""; public List<ShorePointConfig> Points{get;set;}=new(); public string Notes{get;set;}=""; }
sealed class DepthProfileConfig { public string WaterId{get;set;}=""; public double SurfaceMeters{get;set;} public List<DepthSampleConfig> Profile{get;set;}=new(); }
sealed class DepthSampleConfig { public int Seq{get;set;} public double DistanceFromShoreMeters{get;set;} public double DepthMeters{get;set;} public string SlopeClass{get;set;}=""; }sealed class DrainageConfig { public string Id{get;set;}=""; public string Name{get;set;}=""; public string Role{get;set;}=""; public double WidthMeters{get;set;} public double DepthMeters{get;set;} public List<double[]> Waypoints{get;set;}=new(); }
sealed class TransitionBandConfig { public string Id{get;set;}=""; public string Name{get;set;}=""; public string From{get;set;}=""; public string To{get;set;}=""; public double WidthMeters{get;set;} public List<double[]> Spine{get;set;}=new(); public string Notes{get;set;}=""; }
sealed class TerrainGuidanceConfig { public int Resolution{get;set;}=2048; public List<string> Files{get;set;}=new(); public double SlopeBuildableMaxDeg{get;set;}=12; public double SlopeRoadMaxDeg{get;set;}=18; public double ShoreBufferMeters{get;set;}=24; public double RiverBufferMeters{get;set;}=36; public string Notes{get;set;}=""; }
sealed class Stats { double min=double.MaxValue,max=double.MinValue,sum;long count;public void Add(double v){min=Math.Min(min,v);max=Math.Max(max,v);sum+=v;count++;}public override string ToString()=>$"min={min:F6}, max={max:F6}, mean={sum/count:F6}, samples={count}"; }

sealed class Png16Writer : IDisposable
{
    static readonly uint[] Table=BuildTable(); readonly Stream stream; readonly MemoryStream compressed=new(); readonly ZLibStream z;
    public Png16Writer(Stream s,int w,int h){stream=s;stream.Write(new byte[]{137,80,78,71,13,10,26,10});byte[] b=new byte[13];BE(b,0,(uint)w);BE(b,4,(uint)h);b[8]=16;Chunk("IHDR",b);z=new ZLibStream(compressed,CompressionLevel.Optimal,true);}
    public void WriteRow(byte[] row)=>z.Write(row); public void Finish(){z.Dispose();Chunk("IDAT",compressed.ToArray());Chunk("IEND",Array.Empty<byte>());} public void Dispose(){z.Dispose();compressed.Dispose();}
    void Chunk(string t,byte[] data){byte[] len=new byte[4];BE(len,0,(uint)data.Length);stream.Write(len);byte[] tb=Encoding.ASCII.GetBytes(t);stream.Write(tb);stream.Write(data);byte[] both=new byte[tb.Length+data.Length];tb.CopyTo(both,0);data.CopyTo(both,tb.Length);byte[] crc=new byte[4];BE(crc,0,Crc(both));stream.Write(crc);} static uint Crc(byte[] b){uint c=0xffffffff;foreach(byte x in b)c=Table[(c^x)&255]^(c>>8);return c^0xffffffff;}static uint[] BuildTable(){var t=new uint[256];for(uint n=0;n<256;n++){uint c=n;for(int k=0;k<8;k++)c=(c&1)!=0?0xedb88320^(c>>1):c>>1;t[n]=c;}return t;}public static void BE(byte[] b,int o,uint v){b[o]=(byte)(v>>24);b[o+1]=(byte)(v>>16);b[o+2]=(byte)(v>>8);b[o+3]=(byte)v;}
}

static class Png8Writer
{
    public static void Write(string path,int w,int h,byte[] rgb){using var fs=File.Create(path);fs.Write(new byte[]{137,80,78,71,13,10,26,10});byte[] hdr=new byte[13];Png16Writer.BE(hdr,0,(uint)w);Png16Writer.BE(hdr,4,(uint)h);hdr[8]=8;hdr[9]=2;Chunk(fs,"IHDR",hdr);using var raw=new MemoryStream();using(var z=new ZLibStream(raw,CompressionLevel.Optimal,true)){byte[] filter={0};for(int y=0;y<h;y++){z.Write(filter);z.Write(rgb,y*w*3,w*3);}}Chunk(fs,"IDAT",raw.ToArray());Chunk(fs,"IEND",Array.Empty<byte>());}
    static void Chunk(Stream s,string type,byte[] data){byte[] len=new byte[4];Png16Writer.BE(len,0,(uint)data.Length);s.Write(len);byte[] t=Encoding.ASCII.GetBytes(type);s.Write(t);s.Write(data);uint crc=0xffffffff;foreach(byte b in t.Concat(data)){crc^=b;for(int k=0;k<8;k++)crc=(crc&1)!=0?0xedb88320^(crc>>1):crc>>1;}crc^=0xffffffff;byte[] cb=new byte[4];Png16Writer.BE(cb,0,crc);s.Write(cb);}
}
