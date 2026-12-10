namespace Mpu6050Host.Core.Analysis;

/// <summary>诊断结论的严重程度。</summary>
public enum Severity
{
    Ok = 0,
    Info = 1,
    Warning = 2,
    Critical = 3,
}

/// <summary>一条诊断发现：类别 + 级别 + 中文结论。</summary>
public sealed record Finding(string Category, Severity Level, string Message);

/// <summary>一条处置建议：用的滤波器 + 参数 + 依据。</summary>
public sealed record Recommendation(string Filter, string Parameter, string Reason);

/// <summary>智能诊断报告：噪声指标 + 发现 + 建议 + 自然语言小结。</summary>
public sealed record DiagnosisReport(
    string Channel,
    string Unit,
    double SampleRate,
    int SampleCount,
    AllanVariance.Result Allan,
    double Mean,
    double StdDev,
    double PeakToPeak,
    double DriftPerHour,
    double LongestFlatRunFraction,
    IReadOnlyList<Finding> Findings,
    IReadOnlyList<Recommendation> Recommendations,
    string Summary)
{
    public Severity WorstLevel =>
        Findings.Count == 0 ? Severity.Ok : Findings.Max(f => f.Level);
}

/// <summary>
/// 规则式智能诊断引擎：从一段惯性传感器时序数据出发，自动识别噪声水平与常见
/// 异常模式（钳位/卡死、丢帧零值、尖峰、趋势漂移、周期干扰、非平稳），给出分级
/// 结论与可直接落地的滤波参数建议。全部判据均为可复现的定量规则，不依赖外部服务；
/// 需要自然语言润色时由上层（Core.Ai.AiNarrator）另行调用生成式模型。
/// </summary>
public static class Diagnostics
{
    // 判定阈值集中在此，便于评审与复现时核对。
    private const int MinSamples = 100;
    private const int FlatRunLen = 10;      // 连续相同值 ≥ 10 点(0.1 s @100 Hz) 视为卡死/钳位
    private const int ZeroRunLen = 20;      // 连续零值 ≥ 20 点视为丢帧
    private const double SpikeSigma = 8.0;  // 稳健 σ 的 8 倍以外算尖峰
    private const double DriftRatio = 3.0;  // 全段趋势 > 3 倍残差 σ 视为显著漂移
    private const double PeriodicRatio = 10.0;  // 谱峰 > 10 倍谱中位数视为存在周期干扰
    private const double PeriodicRatioCritical = 100.0;
    private const double StationaryRatio = 1.8; // 后半段 σ > 1.8 倍前半段视为非平稳

    public static DiagnosisReport Run(double[] data, double fs, string channel, string unit = "")
    {
        var findings = new List<Finding>();
        var recommendations = new List<Recommendation>();
        if (data.Length < MinSamples)
        {
            return new DiagnosisReport(channel, unit, fs, data.Length,
                default, double.NaN, double.NaN, double.NaN, double.NaN, double.NaN,
                new[] { new Finding("数据量", Severity.Warning, $"有效样本仅 {data.Length} 点，不足以做统计分析（建议 ≥ {MinSamples}）") },
                Array.Empty<Recommendation>(),
                $"样本量不足（{data.Length} 点），无法给出可靠诊断。");
        }

        double mean = Mean(data);
        double median = Median(data);
        double sigma = StdDev(data, mean);
        double mad = MedianAbsDeviation(data, median);
        double robustSigma = 1.4826 * mad;
        double p2p = Max(data) - Min(data);

        var allan = AllanVariance.Analyze(data, fs);

        // ── 1. 卡死 / 钳位（连续相同值） ──
        int longestFlat = LongestFlatRun(data, out int flatRuns);
        double flatFrac = (double)longestFlat / data.Length;
        if (longestFlat >= FlatRunLen)
        {
            var lvl = longestFlat >= FlatRunLen * 5 ? Severity.Warning : Severity.Info;
            findings.Add(new Finding("卡死/钳位", lvl,
                $"检测到 {flatRuns} 段连续相同值，最长 {longestFlat} 点（{longestFlat / fs:F2} s）。"
                + "可能是量程饱和或数据链路卡住。"));
        }

        // ── 2. 丢帧 / 零值段 ──
        int zeroRun = LongestZeroRun(data, out int zeroRuns);
        if (zeroRun >= ZeroRunLen)
        {
            findings.Add(new Finding("丢帧/零值", Severity.Critical,
                $"检测到 {zeroRuns} 段连续零值，最长 {zeroRun} 点（{zeroRun / fs:F2} s），疑似采样中断或字段缺失。"));
            recommendations.Add(new Recommendation("数据链路检查", "核对接线与协议字段",
                "连续零值通常不是噪声问题，先排除采集环节"));
        }

        // ── 3. 尖峰离群点 ──
        if (robustSigma > 0)
        {
            int spikes = CountSpikes(data, median, robustSigma, SpikeSigma, out double maxDev);
            double spikeFrac = (double)spikes / data.Length;
            if (spikes > 0 && spikeFrac < 0.02)
            {
                var lvl = maxDev > 20 * robustSigma ? Severity.Warning : Severity.Info;
                findings.Add(new Finding("尖峰/离群", lvl,
                    $"检测到 {spikes} 个离群点（{spikeFrac:P2}），最大偏离中位数 {maxDev:F3}{Unit(unit)}"
                    + $"（约 {maxDev / robustSigma:F1}σ）。"));
                recommendations.Add(new Recommendation("中值滤波", "窗口 5",
                    "中值滤波对孤立尖峰不敏感，且不引入相位滞后"));
            }
        }

        // ── 4. 趋势漂移 ──
        double driftPerHour = double.NaN;
        if (data.Length >= MinSamples)
        {
            var (slope, residSigma) = LinearTrend(data);
            double totalDrift = slope * (data.Length - 1);
            driftPerHour = slope * fs * 3600.0;
            if (residSigma > 0 && Math.Abs(totalDrift) > DriftRatio * residSigma)
            {
                findings.Add(new Finding("趋势漂移", Severity.Warning,
                    $"全段存在显著趋势：折算漂移约 {driftPerHour:F2}{Unit(unit)}/h"
                    + $"（{Math.Abs(totalDrift):F3}{Unit(unit)} / {data.Length / fs:F0}s）。"));
                recommendations.Add(new Recommendation("自适应卡尔曼", "强度 10",
                    "缓慢漂移需在线跟踪；长期方案应重新做零偏标定"));
            }
        }

        // ── 5. 周期干扰（频域） ──
        if (data.Length >= 256)
        {
            var (freqs, mag) = Spectral.ComputeFft(data, fs);
            // 只看 0.5 Hz 以上的频段，低频段属漂移范畴
            int lo = FirstFreqIndex(freqs, 0.5);
            int peakIdx = ArgMaxRange(mag, lo, mag.Length);
            double floorMag = MedianRange(mag, lo, mag.Length);
            if (floorMag > 0 && peakIdx > 0)
            {
                double ratio = mag[peakIdx] / floorMag;
                if (ratio >= PeriodicRatio)
                {
                    double fpk = freqs[peakIdx];
                    var lvl = ratio >= PeriodicRatioCritical ? Severity.Warning : Severity.Info;
                    findings.Add(new Finding("周期干扰", lvl,
                        $"频谱在 {fpk:F2} Hz 存在显著峰（高于本底 {20 * Math.Log10(ratio):F0} dB），"
                        + "疑似电机/电气或机械周期分量。"));
                    recommendations.Add(new Recommendation("巴特沃斯低通",
                        $"截止 {Math.Max(1.0, fpk / 2):0.#} Hz",
                        $"低通截止置于 {fpk:F2} Hz 干扰的一半以下"));
                }
            }
        }

        // ── 6. 非平稳（前后半段噪声对比） ──
        int half = data.Length / 2;
        double s1 = StdDev(data[..half], Mean(data[..half]));
        double s2 = StdDev(data[half..], Mean(data[half..]));
        if (s1 > 0 && s2 / s1 >= StationaryRatio)
        {
            findings.Add(new Finding("非平稳", Severity.Warning,
                $"后半段标准差为前半段 {s2 / s1:F2} 倍，噪声随时间增大，可能是温漂或机械松动。"));
        }

        // ── 7. 噪声水平（Allan） ──
        double arw = allan.AngleRandomWalk;
        if (!double.IsNaN(arw))
        {
            findings.Add(new Finding("噪声水平", Severity.Info,
                $"角度随机游走 ARW = {arw:F4} °/√h，零偏不稳定性 BI = {allan.BiasInstability:E3} °/s"
                + (double.IsNaN(allan.RateRandomWalk) ? "。" : $"，速率随机游走 RRW = {allan.RateRandomWalk:F3}。")));
        }

        if (recommendations.Count == 0)
        {
            recommendations.Add(new Recommendation("移动平均", "窗口 10",
                "未发现明显异常，数据平稳，轻量平滑即可"));
        }

        // 白噪声主导时给出卡尔曼建议
        bool hasSpikeOrPeriodic = findings.Any(f => f.Category is "尖峰/离群" or "周期干扰");
        if (!hasSpikeOrPeriodic && !double.IsNaN(allan.QOpt))
        {
            double qMilli = allan.QOpt * 1000.0;
            recommendations.Add(new Recommendation("卡尔曼滤波", $"Q×1000={Math.Round(qMilli, 4)}",
                $"Q 取 Allan 标定值 {allan.QOpt:E3}，R 固定为量测方差"));
        }

        var summary = BuildSummary(channel, unit, fs, data.Length, mean, sigma, p2p,
            driftPerHour, allan, findings);

        return new DiagnosisReport(channel, unit, fs, data.Length, allan,
            mean, sigma, p2p, driftPerHour, flatFrac, findings, recommendations, summary);
    }

    // ───────────────────────── 小结文本 ─────────────────────────

    private static string BuildSummary(string channel, string unit, double fs, int n,
        double mean, double sigma, double p2p, double driftPerHour,
        AllanVariance.Result allan, List<Finding> findings)
    {
        var sb = new System.Text.StringBuilder();
        int info = findings.Count(f => f.Level == Severity.Info);
        int warn = findings.Count(f => f.Level == Severity.Warning);
        int crit = findings.Count(f => f.Level == Severity.Critical);
        string grade = crit > 0 ? "需处理" : warn > 0 ? "需关注" : info > 0 ? "基本正常" : "正常";

        sb.AppendLine($"通道 {channel}：共 {n} 点 @ {fs:0} Hz，{n / fs:F1} s。整体评估：{grade}。");
        sb.AppendLine($"基本统计：均值 {mean:F4}{Unit(unit)}，标准差 {sigma:F4}{Unit(unit)}，峰峰值 {p2p:F4}{Unit(unit)}。");
        if (!double.IsNaN(driftPerHour))
            sb.AppendLine($"漂移趋势：约 {driftPerHour:F3}{Unit(unit)}/h。");

        if (crit > 0)
            sb.Append($"存在 {crit} 项严重问题（")
              .Append(string.Join("、", findings.Where(f => f.Level == Severity.Critical).Select(f => f.Category)))
              .AppendLine("），建议先排除采集链路再谈滤波。");
        else if (warn > 0)
            sb.Append("存在 ").Append(warn).Append(" 项需关注：")
              .Append(string.Join("、", findings.Where(f => f.Level == Severity.Warning).Select(f => f.Category)))
              .AppendLine("。");
        else if (info > 0)
            sb.Append("未发现严重异常，有 ").Append(info).Append(" 项提示项（")
              .Append(string.Join("、", findings.Where(f => f.Level == Severity.Info).Select(f => f.Category)))
              .AppendLine("），可按建议做轻度处理。");
        else
            sb.AppendLine("未发现显著异常，数据质量良好，可直接进入常规滤波与解算。");

        return sb.ToString().TrimEnd();
    }

    // ───────────────────────── 统计工具 ─────────────────────────

    private static string Unit(string u) => string.IsNullOrEmpty(u) ? "" : u;

    private static double Mean(double[] a)
    {
        double s = 0;
        foreach (double v in a) s += v;
        return s / a.Length;
    }

    private static double StdDev(double[] a, double mean)
    {
        if (a.Length < 2) return 0;
        double s = 0;
        foreach (double v in a) { double d = v - mean; s += d * d; }
        return Math.Sqrt(s / (a.Length - 1));
    }

    private static double Min(double[] a)
    {
        double m = a[0];
        foreach (double v in a) if (v < m) m = v;
        return m;
    }

    private static double Max(double[] a)
    {
        double m = a[0];
        foreach (double v in a) if (v > m) m = v;
        return m;
    }

    private static double Median(double[] a)
    {
        var c = (double[])a.Clone();
        Array.Sort(c);
        int n = c.Length;
        return n % 2 == 1 ? c[n / 2] : 0.5 * (c[n / 2 - 1] + c[n / 2]);
    }

    private static double MedianAbsDeviation(double[] a, double median)
    {
        var dev = new double[a.Length];
        for (int i = 0; i < a.Length; i++) dev[i] = Math.Abs(a[i] - median);
        return Median(dev);
    }

    private static double MedianRange(double[] a, int lo, int hi)
    {
        var c = new double[hi - lo];
        Array.Copy(a, lo, c, 0, hi - lo);
        Array.Sort(c);
        int n = c.Length;
        return n % 2 == 1 ? c[n / 2] : 0.5 * (c[n / 2 - 1] + c[n / 2]);
    }

    private static int ArgMaxRange(double[] a, int lo, int hi)
    {
        int idx = lo;
        for (int i = lo + 1; i < hi; i++) if (a[i] > a[idx]) idx = i;
        return idx;
    }

    private static int FirstFreqIndex(double[] freqs, double f)
    {
        for (int i = 0; i < freqs.Length; i++) if (freqs[i] >= f) return i;
        return freqs.Length - 1;
    }

    /// <summary>最长连续相同值段（钳位/卡死）。</summary>
    private static int LongestFlatRun(double[] a, out int runCount)
    {
        int longest = 1, cur = 1, runs = 0;
        for (int i = 1; i < a.Length; i++)
        {
            if (a[i] == a[i - 1]) { cur++; }
            else { if (cur >= FlatRunLen) runs++; if (cur > longest) longest = cur; cur = 1; }
        }
        if (cur >= FlatRunLen) runs++;
        if (cur > longest) longest = cur;
        runCount = runs;
        return longest;
    }

    /// <summary>最长连续零值段。</summary>
    private static int LongestZeroRun(double[] a, out int runCount)
    {
        int longest = 0, cur = 0, runs = 0;
        foreach (double v in a)
        {
            if (v == 0.0) { cur++; }
            else { if (cur >= ZeroRunLen) runs++; if (cur > longest) longest = cur; cur = 0; }
        }
        if (cur >= ZeroRunLen) runs++;
        if (cur > longest) longest = cur;
        runCount = runs;
        return longest;
    }

    private static int CountSpikes(double[] a, double median, double robustSigma, double k, out double maxDev)
    {
        int count = 0;
        maxDev = 0;
        double thr = k * robustSigma;
        foreach (double v in a)
        {
            double d = Math.Abs(v - median);
            if (d > thr)
            {
                count++;
                if (d > maxDev) maxDev = d;
            }
        }
        return count;
    }

    /// <summary>最小二乘线性趋势，返回 (斜率[单位/点], 残差标准差)。</summary>
    private static (double Slope, double ResidSigma) LinearTrend(double[] a)
    {
        int n = a.Length;
        double sx = 0, sy = 0, sxx = 0, sxy = 0;
        for (int i = 0; i < n; i++)
        {
            sx += i; sy += a[i]; sxx += (double)i * i; sxy += (double)i * a[i];
        }
        double den = n * sxx - sx * sx;
        double slope = Math.Abs(den) < 1e-12 ? 0 : (n * sxy - sx * sy) / den;
        double intercept = (sy - slope * sx) / n;
        double ss = 0;
        for (int i = 0; i < n; i++) { double r = a[i] - (intercept + slope * i); ss += r * r; }
        return (slope, Math.Sqrt(ss / Math.Max(1, n - 2)));
    }
}
