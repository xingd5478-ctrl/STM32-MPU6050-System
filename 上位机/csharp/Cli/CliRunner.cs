using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.Json;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Analysis;
using Mpu6050Host.Core.Reporting;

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
