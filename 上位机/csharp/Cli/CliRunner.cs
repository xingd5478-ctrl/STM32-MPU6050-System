using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Threading;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Analysis;
using Mpu6050Host.Core.Reporting;
using Mpu6050Host.Dialogs;

namespace Mpu6050Host.Cli;

/// <summary>命令行批处理入口：让分析算法脱离 GUI 运行，结果导出 JSON。</summary>
public static class CliRunner
{
    [DllImport("kernel32.dll")]
    private static extern bool AttachConsole(int processId);

    public static int Run(string[] args)
    {
        if (args.Length == 0) return 0;
        AttachConsole(-1); // 从终端运行时挂到父控制台，让 stdout 可见

        string cmd = args[0].ToLowerInvariant();
        try
        {
            return cmd switch
            {
                "--allan" => RunAllan(args[1..]),
                "--fdd" => RunFdd(args[1..]),
                "--filter-compare" => RunFilterCompare(args[1..]),
                "--benchmark" => RunBenchmark(args[1..]),
                "--cross-validate" => RunCrossValidate(args[1..]),
                "--report" => RunReport(args[1..]),
                "--list" => RunList(args[1..]),
                "--adaptive-compare" => RunAdaptiveCompare(args[1..]),
                "--diagnose" => RunDiagnose(args[1..]),
                "--shot" => RunShot(args[1..]),
                "--shotseq" => RunShotSeq(args[1..]),
                "--help" or "-h" => PrintHelp(),
                _ => Unknown(cmd),
            };
        }
        catch (Exception ex)
        {
            Console.Error.WriteLine($"[错误] {ex.Message}");
            return 1;
        }
    }

    // ── Allan 方差 ──
    private static int RunAllan(string[] args)
    {
        string? file = Positional(args);
        string channel = GetArg(args, "--channel") ?? "gz_dps";
        double fs = GetArg(args, "--fs") is { } f && double.TryParse(f, out var fsVal) ? fsVal : 100.0;
        string? output = GetArg(args, "--output");

        var data = CsvReader.LoadColumn(file ?? throw new ArgumentException("缺少 CSV 路径"), channel);
        var r = AllanVariance.Analyze(data, fs);

        var result = new Dictionary<string, object?>
        {
            ["command"] = "allan",
            ["file"] = file,
            ["channel"] = channel,
            ["fs"] = fs,
            ["n"] = data.Length,
            ["angle_random_walk_deg_per_sqrt_h"] = J(r.AngleRandomWalk),
            ["bias_instability_deg_per_s"] = J(r.BiasInstability),
            ["rate_random_walk"] = J(r.RateRandomWalk),
            ["r_opt"] = J(r.ROpt),
            ["q_opt"] = J(r.QOpt),
        };

        Console.WriteLine($"ARW = {r.AngleRandomWalk:F4} °/√h, BI = {r.BiasInstability:E3} °/s, R_opt = {r.ROpt:E3}");
        SaveJson(output, result);
        return 0;
    }

    // ── FDD 模态识别 ──
    private static int RunFdd(string[] args)
    {
        string? file = Positional(args);
        string channelsArg = GetArg(args, "--channels") ?? "ax_g,ay_g,az_g";
        double fs = GetArg(args, "--fs") is { } f && double.TryParse(f, out var fsVal) ? fsVal : 100.0;
        int nfft = GetArg(args, "--nfft") is { } n && int.TryParse(n, out var nVal) ? nVal : 2048;
        string? output = GetArg(args, "--output");

        var channels = channelsArg.Split(',', StringSplitOptions.TrimEntries);
        var data = CsvReader.LoadColumns(file ?? throw new ArgumentException("缺少 CSV 路径"), channels);
        var r = Fdd.Run(data, fs, nfft);

        var modes = r.Modes.Select(m => new Dictionary<string, object?>
        {
            ["frequency_hz"] = m.Frequency,
            ["damping"] = J(m.Damping),
            ["mode_shape"] = m.Shape,
        }).ToArray();

        var result = new Dictionary<string, object?>
        {
            ["command"] = "fdd",
            ["file"] = file,
            ["channels"] = channels,
            ["fs"] = fs,
            ["nfft"] = nfft,
            ["n_modes"] = modes.Length,
            ["modes"] = modes,
        };

        Console.WriteLine($"识别到 {modes.Length} 阶模态");
        foreach (var m in r.Modes)
            Console.WriteLine($"  {m.Frequency:F2} Hz  (阻尼 {m.Damping:F4})");
        SaveJson(output, result);
        return 0;
    }

    // ── 滤波对比 ──
    private static int RunFilterCompare(string[] args)
    {
        string? file = Positional(args);
        string channel = GetArg(args, "--channel") ?? "gz_dps";
        double fs = GetArg(args, "--fs") is { } f && double.TryParse(f, out var fsVal) ? fsVal : 100.0;
        string? output = GetArg(args, "--output");

        var data = CsvReader.LoadColumn(file ?? throw new ArgumentException("缺少 CSV 路径"), channel);
        var results = FilterComparison.Run(data, fs);

        var rows = results.Select(x => new Dictionary<string, object?>
        {
            ["name"] = x.Name,
            ["param"] = x.ParamStr,
            ["rmse"] = x.Rmse,
            ["snr_db"] = double.IsInfinity(x.Snr) ? null : x.Snr,
            ["time_ms"] = x.TimeMs,
        }).ToArray();

        Console.WriteLine($"{"滤波器",-12} {"参数",-12} {"RMSE",-12} {"SNR(dB)",-10}");
        foreach (var x in results)
            Console.WriteLine($"{x.Name,-12} {x.ParamStr,-12} {x.Rmse,-12:F4} {(double.IsInfinity(x.Snr) ? "∞" : x.Snr.ToString("F2")),-10}");

        var result = new Dictionary<string, object?>
        {
            ["command"] = "filter-compare",
            ["file"] = file,
            ["channel"] = channel,
            ["fs"] = fs,
            ["results"] = rows,
        };
        SaveJson(output, result);
        return 0;
    }

    // ── 性能基准 ──
    private static int RunBenchmark(string[] args)
    {
        string? file = Positional(args);
        string channel = GetArg(args, "--channel") ?? "gz_dps";
        double fs = GetArg(args, "--fs") is { } f && double.TryParse(f, out var fsVal) ? fsVal : 100.0;
        string? output = GetArg(args, "--output");

        var data = CsvReader.LoadColumn(file ?? throw new ArgumentException("缺少 CSV 路径"), channel);

        var sw = Stopwatch.StartNew();
        var allan = AllanVariance.Analyze(data, fs);
        sw.Stop();
        double allanMs = sw.Elapsed.TotalMilliseconds;

        var data3 = CsvReader.LoadColumns(file!, "ax_g", "ay_g", "az_g");
        sw.Restart();
        var fdd = Fdd.Run(data3, fs);
        sw.Stop();
        double fddMs = sw.Elapsed.TotalMilliseconds;

        Console.WriteLine($"Allan: {allanMs:F1} ms ({data.Length} 点)");
        Console.WriteLine($"FDD:   {fddMs:F1} ms");

        var result = new Dictionary<string, object?>
        {
            ["command"] = "benchmark",
            ["file"] = file,
            ["n"] = data.Length,
            ["allan_ms"] = allanMs,
            ["fdd_ms"] = fddMs,
            ["allan_arw"] = J(allan.AngleRandomWalk),
            ["fdd_n_modes"] = fdd.Modes.Length,
        };
        SaveJson(output, result);
        return 0;
    }

    // ── 跨传感器验证 ──
    private static int RunCrossValidate(string[] args)
    {
        var files = Positionals(args);
        if (files.Length == 0) throw new ArgumentException("缺少 CSV 路径（可传多个）");
        string channel = GetArg(args, "--channel") ?? "gz_dps";
        double fs = GetArg(args, "--fs") is { } f && double.TryParse(f, out var fsVal) ? fsVal : 100.0;
        string? output = GetArg(args, "--output");

        var summary = CrossSensorValidation.Run(files, channel, fs);

        var sensors = summary.Sensors.Select(s => new Dictionary<string, object?>
        {
            ["file"] = s.File,
            ["arw"] = J(s.Arw),
            ["bias_instability"] = J(s.BiasInstability),
            ["r_opt"] = J(s.ROpt),
        }).ToArray();

        var result = new Dictionary<string, object?>
        {
            ["command"] = "cross-validate",
            ["channel"] = channel,
            ["fs"] = fs,
            ["n_sensors"] = sensors.Length,
            ["arw_mean"] = J(summary.ArwMean),
            ["arw_std"] = J(summary.ArwStd),
            ["sensors"] = sensors,
        };

        Console.WriteLine($"ARW 均值 = {summary.ArwMean:F4} °/√h, 标准差 = {summary.ArwStd:F4} °/√h");
        foreach (var s in summary.Sensors)
            Console.WriteLine($"  {Path.GetFileName(s.File)}: ARW={s.Arw:F4}");
        SaveJson(output, result);
        return 0;
    }

    // ── 报告生成 ──
    private static int RunReport(string[] args)
    {
        var files = Positionals(args);
        if (files.Length == 0) throw new ArgumentException("缺少 CSV 路径（可传多个）");
        string channel = GetArg(args, "--channel") ?? "gz_dps";
        double fs = GetArg(args, "--fs") is { } f && double.TryParse(f, out var fsVal) ? fsVal : 100.0;
        string output = GetArg(args, "--output") ?? "report.md";

        var sb = new StringBuilder();
        sb.AppendLine(ReportGenerator.BuildHeader(channel, fs, DateTime.Now));

        var devices = new List<(string File, double Arw)>();
        foreach (var file in files)
        {
            var data = CsvReader.LoadColumn(file, channel);
            var allan = AllanVariance.Analyze(data, fs);
            var filters = FilterComparison.Run(data, fs);
            sb.AppendLine(ReportGenerator.BuildDeviceSection(file, allan, filters));
            devices.Add((file, allan.AngleRandomWalk));
        }

        if (files.Length > 1)
            sb.AppendLine(ReportGenerator.BuildCrossDevice(channel, devices.ToArray()));

        File.WriteAllText(output, sb.ToString());
        Console.WriteLine($"报告已生成: {output}");
        return 0;
    }

    // ── 数据管理（记录文件索引） ──
    private static int RunList(string[] args)
    {
        string dir = Positional(args) ?? "recordings";
        if (!Directory.Exists(dir))
        {
            Console.Error.WriteLine($"目录不存在: {dir}");
            return 1;
        }

        var entries = RecordingIndex.ScanDirectory(dir);
        Console.WriteLine($"{"文件",-40} {"大小",-10} {"行数",-10}");
        foreach (var e in entries)
            Console.WriteLine($"{Path.GetFileName(e.File),-40} {e.Bytes / 1024.0,8:F1}KB {e.Rows,8}");
        Console.WriteLine($"共 {entries.Count} 个文件");
        return 0;
    }

    // ── 自适应滤波四方对比 ──
    private static int RunAdaptiveCompare(string[] args)
    {
        string? file = Positional(args);
        if (file is null) throw new ArgumentException("缺少 CSV 路径");
        string? output = GetArg(args, "--output");

        var ax = CsvReader.LoadColumn(file, "ax_g");
        var ay = CsvReader.LoadColumn(file, "ay_g");
        var az = CsvReader.LoadColumn(file, "az_g");
        var gx = CsvReader.LoadColumn(file, "gx_dps");
        var gy = CsvReader.LoadColumn(file, "gy_dps");

        int n = ax.Length;
        var pitch = new double[n];
        var roll = new double[n];
        var accMag = new double[n];
        for (int i = 0; i < n; i++)
        {
            pitch[i] = Math.Atan2(-ax[i], Math.Sqrt(ay[i] * ay[i] + az[i] * az[i])) * 180.0 / Math.PI;
            roll[i] = Math.Atan2(ay[i], az[i]) * 180.0 / Math.PI;
            accMag[i] = Math.Sqrt(ax[i] * ax[i] + ay[i] * ay[i] + az[i] * az[i]);
        }

        var pitchResults = AdaptiveFilterBenchmark.Compare(gy, pitch, accMag);
        var rollResults = AdaptiveFilterBenchmark.Compare(gx, roll, accMag);

        Console.WriteLine($"{"方法",-16} {"Pitch RMSE",-12} {"Roll RMSE",-12}");
        foreach (var (p, r) in pitchResults.Zip(rollResults))
            Console.WriteLine($"{p.Name,-16} {p.Rmse,-12:F4} {r.Rmse,-12:F4}");

        if (output is not null)
        {
            var result = new Dictionary<string, object?>
            {
                ["command"] = "adaptive-compare",
                ["file"] = file,
                ["pitch"] = pitchResults.ToDictionary(x => x.Name, x => x.Rmse),
                ["roll"] = rollResults.ToDictionary(x => x.Name, x => x.Rmse),
            };
            File.WriteAllText(output, JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented = true }));
            Console.WriteLine($"已写入: {output}");
        }
        return 0;
    }

    // ── 智能诊断 ──
    private static int RunDiagnose(string[] args)
    {
        string? file = Positional(args);
        string channel = GetArg(args, "--channel") ?? "gz_dps";
        double fs = GetArg(args, "--fs") is { } f && double.TryParse(f, out var fsVal) ? fsVal : 100.0;
        string? output = GetArg(args, "--output");

        var data = CsvReader.LoadColumn(file ?? throw new ArgumentException("缺少 CSV 路径"), channel);
        var r = Diagnostics.Run(data, fs, channel, ChannelUnit(channel));

        Console.WriteLine($"=== 智能诊断: {channel} ({data.Length} 点 @ {fs:0} Hz) ===");
        foreach (var finding in r.Findings)
            Console.WriteLine($"  [{LevelTag(finding.Level)}] {finding.Category}: {finding.Message}");
        Console.WriteLine("处置建议:");
        foreach (var rec in r.Recommendations)
            Console.WriteLine($"  · {rec.Filter}  {rec.Parameter}  —— {rec.Reason}");
        Console.WriteLine("小结:");
        Console.WriteLine(r.Summary);

        if (output is not null)
        {
            var result = new Dictionary<string, object?>
            {
                ["command"] = "diagnose",
                ["file"] = file,
                ["channel"] = channel,
                ["fs"] = fs,
                ["n"] = data.Length,
                ["worst_level"] = r.WorstLevel.ToString(),
                ["arw"] = J(r.Allan.AngleRandomWalk),
                ["bias_instability"] = J(r.Allan.BiasInstability),
                ["rrw"] = J(r.Allan.RateRandomWalk),
                ["drift_per_hour"] = J(r.DriftPerHour),
                ["findings"] = r.Findings.Select(x => new Dictionary<string, object?>
                {
                    ["category"] = x.Category,
                    ["level"] = x.Level.ToString(),
                    ["message"] = x.Message,
                }).ToArray(),
                ["recommendations"] = r.Recommendations.Select(x => new Dictionary<string, object?>
                {
                    ["filter"] = x.Filter,
                    ["parameter"] = x.Parameter,
                    ["reason"] = x.Reason,
                }).ToArray(),
                ["summary"] = r.Summary,
            };
            var json = JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented = true });
            File.WriteAllText(output, json);
            Console.WriteLine($"已写入: {output}");
        }
        return r.WorstLevel == Severity.Critical ? 3 : 0;
    }

    private static string ChannelUnit(string channel) => channel switch
    {
        var c when c.StartsWith("g") => "°/s",
        var c when c.StartsWith("a") => "mg",
        _ => "",
    };

    private static string LevelTag(Severity s) => s switch
    {
        Severity.Critical => "严重",
        Severity.Warning => "警告",
        Severity.Info => "提示",
        _ => "正常",
    };

    // ── 从 CSV 流式装载 9 通道缓冲区（列名解析，兼容 ax_mg/ax_g 两种量纲） ──
    private static DataBuffer LoadBufferFromCsv(string path, int maxRows = 0)
    {
        using var r = new StreamReader(path);
        var header = (r.ReadLine() ?? throw new InvalidDataException("CSV 为空")).Split(',');
        int Col(params string[] names)
        {
            foreach (var n in names) { int i = Array.IndexOf(header, n); if (i >= 0) return i; }
            return -1;
        }
        int cax = Col("ax_mg", "ax_g", "ax"), cay = Col("ay_mg", "ay_g", "ay"), caz = Col("az_mg", "az_g", "az");
        int cp = Col("pitch_deg", "pitch"), cr = Col("roll_deg", "roll"), cy = Col("yaw_deg", "yaw");
        int cgx = Col("gx_dps", "gx"), cgy = Col("gy_dps", "gy"), cgz = Col("gz_dps", "gz");
        int ct = Col("time", "t");
        // 仅当加速度列以 g 计（_g 且非 _mg）时换算成 mg；裸列量纲未知，按原值处理
        double accelScale = Col("ax_mg") >= 0 ? 1.0 : (Col("ax_g") >= 0 ? 1000.0 : 1.0);
        if (cgx < 0 && cax < 0) throw new InvalidDataException("CSV 缺少可识别的数据列");

        var rows = new List<double[]>(maxRows > 0 ? maxRows : 100_000);
        while (r.ReadLine() is { } line)
        {
            var parts = line.Split(',');
            if (parts.Length < header.Length) continue;
            var vals = new double[DataBuffer.ChannelCount + 1];
            vals[0] = cax >= 0 ? Parse(parts, cax) * accelScale : 0;
            vals[1] = cay >= 0 ? Parse(parts, cay) * accelScale : 0;
            vals[2] = caz >= 0 ? Parse(parts, caz) * accelScale : 0;
            vals[3] = cp >= 0 ? Parse(parts, cp) : 0;
            vals[4] = cr >= 0 ? Parse(parts, cr) : 0;
            vals[5] = cy >= 0 ? Parse(parts, cy) : 0;
            vals[6] = cgx >= 0 ? Parse(parts, cgx) : 0;
            vals[7] = cgy >= 0 ? Parse(parts, cgy) : 0;
            vals[8] = cgz >= 0 ? Parse(parts, cgz) : 0;
            vals[9] = ct >= 0 ? Parse(parts, ct) : rows.Count / 100.0;
            rows.Add(vals);
            if (maxRows > 0 && rows.Count >= maxRows) break;
        }

        var buf = new DataBuffer(Math.Max(rows.Count, 1));
        var frame = new double[DataBuffer.ChannelCount];
        foreach (var row in rows)
        {
            Array.Copy(row, frame, DataBuffer.ChannelCount);
            buf.Push(frame, row[DataBuffer.ChannelCount]);
        }
        return buf;
    }

    private static double Parse(string[] parts, int col) =>
        col >= 0 && col < parts.Length &&
        double.TryParse(parts[col], NumberStyles.Float, CultureInfo.InvariantCulture, out var v) ? v : 0.0;

    // ── 界面出图（离屏渲染，供文档/答辩材料使用） ──
    private static int RunShot(string[] args)
    {
        var pos = Positionals(args);
        if (pos.Length < 3)
            throw new ArgumentException("用法: --shot <view> <csv|none> <out.png> [--channel GZ] [--frames N] [--width W] [--height H]");
        string view = pos[0].ToLowerInvariant();
        string csv = pos[1];
        string outPng = pos[2];
        string channel = GetArg(args, "--channel") ?? "GZ";
        int frames = GetArg(args, "--frames") is { } fr && int.TryParse(fr, out var fv) ? fv : 0;
        int width = GetArg(args, "--width") is { } w && int.TryParse(w, out var wv) ? wv : 0;
        int height = GetArg(args, "--height") is { } h && int.TryParse(h, out var hv) ? hv : 0;
        bool hasData = !csv.Equals("none", StringComparison.OrdinalIgnoreCase);
        DataBuffer Buf() => hasData ? LoadBufferFromCsv(csv, frames) : new DataBuffer();

        switch (view)
        {
            case "allan":
            {
                var d = new AllanDialog(Buf());
                d.SelectChannel(channel);
                d.RunAnalysis();
                RenderToPng(d, outPng, width > 0 ? width : 900, height > 0 ? height : 620);
                break;
            }
            case "spectrogram":
            {
                var d = new SpectrogramDialog(Buf());
                d.SelectChannel(channel);
                d.RunAnalysis();
                RenderToPng(d, outPng, width > 0 ? width : 900, height > 0 ? height : 650);
                break;
            }
            case "filter":
            {
                var d = new FilterCompareDialog(Buf());
                d.SelectChannel(channel);
                PumpUntil(() => d.RunForShot());
                RenderToPng(d, outPng, width > 0 ? width : 1000, height > 0 ? height : 700);
                break;
            }
            case "modal":
            {
                var d = new ModalAnalysisDialog(Buf());
                int nfft = GetArg(args, "--nfft") is { } nf && int.TryParse(nf, out var nv) ? nv : 1024;
                double th = GetArg(args, "--threshold") is { } tv &&
                    double.TryParse(tv, NumberStyles.Float, CultureInfo.InvariantCulture, out var tvv) ? tvv : 0.05;
                d.Configure(nfft, th);
                PumpUntil(() => d.RunForShot());
                RenderToPng(d, outPng, width > 0 ? width : 1150, height > 0 ? height : 700);
                break;
            }
            case "diagnostics":
            {
                var (header, data) = CsvReader.LoadMatrix(csv);
                var d = new DiagnosticsDialog(new DataBuffer());
                d.SetCsvData(header, data);
                d.SelectChannel(channel);
                d.RunDiagnosis();
                RenderToPng(d, outPng, width > 0 ? width : 940, height > 0 ? height : 640);
                break;
            }
            case "export":
            {
                var d = new ExportDialog(Buf(), Buf());
                RenderToPng(d, outPng, width > 0 ? width : 420, height > 0 ? height : 210);
                break;
            }
            case "playback":
            {
                var d = new PlaybackDialog(Buf(), Buf());
                d.SetShotState("回放_俯仰动态实验.csv",
                    "回放中 1x\n已回放 2150 / 4001 帧 (53.7%)\n当前 pitch=12.66°  roll=-0.90°  yaw=0.00°",
                    playing: true);
                RenderToPng(d, outPng, width > 0 ? width : 500, height > 0 ? height : 340);
                break;
            }
            case "main":
            {
                var mw = new MainWindow();
                if (hasData)
                {
                    var buf = LoadBufferFromCsv(csv, frames);
                    var (t, data) = buf.GetAll();
                    var series = new double[t.Length][];
                    for (int i = 0; i < t.Length; i++)
                    {
                        var fr9 = new double[DataBuffer.ChannelCount];
                        for (int c = 0; c < DataBuffer.ChannelCount; c++) fr9[c] = data[c][i];
                        series[i] = fr9;
                    }
                    mw.LoadReplayForShot(series);
                }
                mw.RefreshForShot();
                RenderToPng(mw, outPng, width > 0 ? width : 1200, height > 0 ? height : 720);
                break;
            }
            default:
                throw new ArgumentException($"未知视图 '{view}'（可选 allan/spectrogram/filter/modal/export/playback/main）");
        }

        Console.WriteLine($"已导出 {view} 图: {outPng}");
        return 0;
    }

    // ── 界面序列出图（演示动画：逐帧渲染主界面 -> PNG 序列） ──
    private static int RunShotSeq(string[] args)
    {
        var pos = Positionals(args);
        if (pos.Length < 3)
            throw new ArgumentException("用法: --shotseq main <csv> <outdir> [--from a] [--to b] [--step s] [--hold n] [--tab wave|spec|attitude] [--size WxH]");
        string view = pos[0].ToLowerInvariant();
        if (view != "main") throw new ArgumentException("--shotseq 目前仅支持 view=main");
        string csv = pos[1];
        string outdir = pos[2];
        Directory.CreateDirectory(outdir);

        int from = GetArg(args, "--from") is { } fs && int.TryParse(fs, out var fv) ? fv : 0;
        int step = GetArg(args, "--step") is { } ss && int.TryParse(ss, out var sv) ? sv : 10;
        int hold = GetArg(args, "--hold") is { } hs && int.TryParse(hs, out var hv) ? hv : 1;
        int to = GetArg(args, "--to") is { } ts && int.TryParse(ts, out var tv) ? tv : int.MaxValue;
        string tab = GetArg(args, "--tab") ?? "wave";
        int width = 1920, height = 1080;
        if (GetArg(args, "--size") is { } sz)
        {
            var p = sz.Split('x', 'X');
            if (p.Length == 2) { int.TryParse(p[0], out width); int.TryParse(p[1], out height); }
        }
        if (step < 1) step = 1;
        if (hold < 1) hold = 1;

        var buf = LoadBufferFromCsv(csv, 0);
        var (t, data) = buf.GetAll();
        int n = t.Length;
        if (n == 0) throw new InvalidDataException("CSV 无有效数据");
        int tabIndex = tab is "attitude" or "3d" ? 2 : tab is "spec" or "spectrum" ? 1 : 0;

        var mw = new MainWindow();
        mw.SelectTabForShot(tabIndex);
        if (tabIndex == 2) mw.SetShotCameraForShot();

        int fed = 0, outi = 0;
        int start = Math.Min(from, n - 1);
        int end = Math.Min(to, n);
        for (int k = start; k < end; k += step)
        {
            while (fed <= k && fed < n)
            {
                var raw9 = new double[DataBuffer.ChannelCount];
                for (int c = 0; c < DataBuffer.ChannelCount; c++) raw9[c] = data[c][fed];
                mw.FeedOneForShot(raw9);
                fed++;
            }
            if (tabIndex == 2) mw.RefreshAttitudeForShot();
            else if (tabIndex == 1) mw.RefreshSpectrumForShot();
            else mw.RefreshWaveForShot();
            for (int h = 0; h < hold; h++)
            {
                RenderToPng(mw, Path.Combine(outdir, $"f_{outi:00000}.png"), width, height);
                outi++;
            }
        }
        Console.WriteLine($"已导出序列 {outi} 帧 -> {outdir}");
        return 0;
    }

    /// <summary>在 UI 线程上等待一个 async 分析任务完成：压入消息帧直到任务结束。</summary>
    private static void PumpUntil(Func<Task> action)
    {
        var task = action();
        if (task.IsCompleted) return;
        var frame = new DispatcherFrame();
        task.ContinueWith(_ => frame.Continue = false, TaskScheduler.FromCurrentSynchronizationContext());
        Dispatcher.PushFrame(frame);
        task.GetAwaiter().GetResult(); // 传播异常
    }

    private static void RenderToPng(Window win, string path, int width, int height)
    {
        var root = (FrameworkElement)win.Content;
        root.Measure(new Size(width, height));
        root.Arrange(new Rect(0, 0, width, height));
        root.UpdateLayout();

        var rtb = new RenderTargetBitmap(width, height, 96, 96, PixelFormats.Pbgra32);
        // 先铺白底：窗口未 Show 时内容根元素自身的透明区域不会被绘制，
        // 直接渲染会得到透明白/黑底，故先渲染一层白色矩形垫底。
        var bg = new DrawingVisual();
        using (var dc = bg.RenderOpen())
            dc.DrawRectangle(Brushes.White, null, new Rect(0, 0, width, height));
        rtb.Render(bg);
        rtb.Render(root);
        OverlayCharts(root, rtb);

        var enc = new PngBitmapEncoder();
        enc.Frames.Add(BitmapFrame.Create(rtb));
        using var fs = File.Create(path);
        enc.Save(fs);
    }

    /// <summary>ScottPlot 的 WpfPlot 在离屏 RenderTargetBitmap 下不绘制自身图像，
    /// 故逐个让 Plot 自行渲染成 PNG，再按其在根元素中的位置贴回位图。</summary>
    private static void OverlayCharts(FrameworkElement root, RenderTargetBitmap rtb)
    {
        foreach (var wp in FindVisuals<ScottPlot.WPF.WpfPlot>(root))
        {
            double pw = wp.ActualWidth, ph = wp.ActualHeight;
            if (pw < 8 || ph < 8) continue;
            int w = (int)Math.Round(pw), h = (int)Math.Round(ph);
            string tmp = Path.Combine(Path.GetTempPath(), $"sp_{Guid.NewGuid():N}.png");
            try
            {
                wp.Plot.SavePng(tmp, w, h);
                var bmp = new BitmapImage();
                using (var ms = File.OpenRead(tmp))
                {
                    bmp.BeginInit();
                    bmp.CacheOption = BitmapCacheOption.OnLoad;
                    bmp.StreamSource = ms;
                    bmp.EndInit();
                    bmp.Freeze();
                }
                var pos = wp.TransformToAncestor(root).Transform(new Point(0, 0));
                var dv = new DrawingVisual();
                using (var dc = dv.RenderOpen())
                    dc.DrawImage(bmp, new Rect(pos.X, pos.Y, pw, ph));
                rtb.Render(dv);
            }
            finally { try { File.Delete(tmp); } catch { /* 临时文件清理失败不影响出图 */ } }
        }
    }

    private static IEnumerable<T> FindVisuals<T>(DependencyObject root) where T : DependencyObject
    {
        int n = VisualTreeHelper.GetChildrenCount(root);
        for (int i = 0; i < n; i++)
        {
            var child = VisualTreeHelper.GetChild(root, i);
            if (child is T t) yield return t;
            foreach (var d in FindVisuals<T>(child)) yield return d;
        }
    }

    // ── 帮助 ──
    private static int PrintHelp()
    {
        Console.WriteLine("MPU6050 上位机 — 命令行批处理");
        Console.WriteLine("用法: Mpu6050Host.exe <命令> [选项]");
        Console.WriteLine();
        Console.WriteLine("命令:");
        Console.WriteLine("  --allan <csv>          Allan 方差分析 (默认 --channel gz_dps --fs 100)");
        Console.WriteLine("  --fdd <csv>            FDD 模态识别 (默认 --channels ax_g,ay_g,az_g)");
        Console.WriteLine("  --filter-compare <csv> 批量滤波对比 (RMSE/SNR)");
        Console.WriteLine("  --cross-validate <csv...> 跨传感器 Allan 一致性验证");
        Console.WriteLine("  --benchmark <csv>   Allan/FDD 性能计时");
        Console.WriteLine("  --report <csv...>   生成 Markdown 分析报告（多文件含跨设备对比）");
        Console.WriteLine("  --list [目录]       列出记录文件元数据（默认 recordings/）");
        Console.WriteLine("  --adaptive-compare <csv>  四方自适应滤波对比（Sage-Husa/IAE/模糊/本文）");
        Console.WriteLine("  --diagnose <csv>      智能诊断：噪声水平 + 异常模式 + 滤波参数建议");
        Console.WriteLine("  --shot <view> <csv|none> <png>  离屏渲染界面图，供文档/答辩材料使用");
        Console.WriteLine("       view = main/playback/allan/spectrogram/modal/filter/export/diagnostics");
        Console.WriteLine("       （可选 --channel/--nfft/--threshold/--frames/--width/--height）");
        Console.WriteLine("  --shotseq main <csv> <outdir>  主界面序列帧（演示动画）");
        Console.WriteLine("       （可选 --from/--to/--step/--hold/--tab wave|spec|attitude/--size WxH）");
        Console.WriteLine();
        Console.WriteLine("通用选项:");
        Console.WriteLine("  --channel <名>  单通道列名 (allan / filter-compare)");
        Console.WriteLine("  --channels <a,b,c>  多通道列名 (fdd)");
        Console.WriteLine("  --fs <Hz>       采样率");
        Console.WriteLine("  --nfft <N>      FFT 点数 (fdd)");
        Console.WriteLine("  --output <文件> 结果 JSON 路径");
        return 0;
    }

    private static int Unknown(string cmd)
    {
        Console.Error.WriteLine($"未知命令: {cmd}（--help 查看用法）");
        return 2;
    }

    // ── 工具 ──
    private static string? Positional(string[] args)
    {
        foreach (var a in args)
            if (!a.StartsWith("--")) return a;
        return null;
    }

    private static string[] Positionals(string[] args)
        => args.Where(a => !a.StartsWith("--")).ToArray();

    private static string? GetArg(string[] args, string key)
    {
        for (int i = 0; i < args.Length - 1; i++)
            if (args[i] == key) return args[i + 1];
        return null;
    }

    private static object? J(double v) => double.IsNaN(v) ? null : v;

    private static void SaveJson(string? output, object data)
    {
        var json = JsonSerializer.Serialize(data, new JsonSerializerOptions { WriteIndented = true });
        if (string.IsNullOrEmpty(output))
        {
            Console.WriteLine(json);
        }
        else
        {
            File.WriteAllText(output, json);
            Console.WriteLine($"已写入: {output}");
        }
    }
}
