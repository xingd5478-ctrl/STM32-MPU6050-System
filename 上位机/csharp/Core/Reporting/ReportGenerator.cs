using System.IO;
using System.Text;
using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Core.Reporting;

/// <summary>从分析结果生成 Markdown 报告（供 --report 命令与后续扩展使用）。</summary>
public static class ReportGenerator
{
    public static string BuildHeader(string channel, double fs, DateTime now)
    {
        var sb = new StringBuilder();
        sb.AppendLine("# MEMS 陀螺仪分析报告");
        sb.AppendLine();
        sb.AppendLine($"- 通道: {channel}");
        sb.AppendLine($"- 采样率: {fs} Hz");
        sb.AppendLine($"- 生成时间: {now:yyyy-MM-dd HH:mm:ss}");
        return sb.ToString();
    }

    public static string BuildDeviceSection(string file, AllanVariance.Result allan,
        List<FilterComparison.Result> filters)
    {
        var sb = new StringBuilder();
        sb.AppendLine();
        sb.AppendLine($"## {Path.GetFileName(file)}");
        sb.AppendLine();
        sb.AppendLine("### Allan 方差");
        sb.AppendLine();
        sb.AppendLine("| 参数 | 值 |");
        sb.AppendLine("|------|----|");
        sb.AppendLine($"| 角度随机游走 ARW | {allan.AngleRandomWalk:F4} °/√h |");
        sb.AppendLine($"| 零偏不稳定性 BI | {allan.BiasInstability:E3} °/s |");
        sb.AppendLine($"| 速率随机游走 RRW | {Fmt(allan.RateRandomWalk, "F4")} (°/s)/√h |");
        sb.AppendLine($"| R_opt | {allan.ROpt:E3} |");
        sb.AppendLine($"| Q_opt | {Fmt(allan.QOpt, "E3")} |");
        sb.AppendLine();
        sb.AppendLine("### 滤波对比");
        sb.AppendLine();
        sb.AppendLine("| 滤波器 | 参数 | RMSE | SNR(dB) |");
        sb.AppendLine("|--------|------|------|---------|");
        foreach (var f in filters)
            sb.AppendLine($"| {f.Name} | {f.ParamStr} | {f.Rmse:F4} | {(double.IsInfinity(f.Snr) ? "∞" : f.Snr.ToString("F2"))} |");
        return sb.ToString();
    }

    public static string BuildCrossDevice(string channel, (string File, double Arw)[] devices)
    {
        var sb = new StringBuilder();
        sb.AppendLine();
        sb.AppendLine("## 跨设备对比");
        sb.AppendLine();
        sb.AppendLine("| 设备 | ARW (°/√h) |");
        sb.AppendLine("|------|-----------|");
        foreach (var (file, arw) in devices)
            sb.AppendLine($"| {Path.GetFileName(file)} | {arw:F4} |");
        double mean = devices.Average(d => d.Arw);
        double std = Math.Sqrt(devices.Average(d => (d.Arw - mean) * (d.Arw - mean)));
        sb.AppendLine($"| **均值** | **{mean:F4}** |");
        sb.AppendLine($"| **标准差** | **{std:F4}** |");
        return sb.ToString();
    }

    private static string Fmt(double v, string fmt) => double.IsNaN(v) ? "N/A" : v.ToString(fmt);
}
