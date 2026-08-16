using System.Diagnostics;
using Mpu6050Host.Core.Filters;

namespace Mpu6050Host.Core.Analysis;

/// <summary>批量滤波对比（RMSE / SNR），逐样本因果运行。</summary>
public static class FilterComparison
{
    public sealed record Result(string Name, string ParamStr, double Rmse, double Snr, double TimeMs, double[] Filtered);

    private static readonly (string Name, BaseFilter Filter, string ParamStr)[] Configs =
    {
        ("关闭", new NoFilter(), "-"),
        ("移动平均", new MovingAverageFilter(5), "window=5"),
        ("移动平均", new MovingAverageFilter(15), "window=15"),
        ("巴特沃斯低通", new ButterworthFilter(3.0), "cutoff_hz=3"),
        ("巴特沃斯低通", new ButterworthFilter(8.0), "cutoff_hz=8"),
        ("中值滤波", new MedianFilter(5), "window=5"),
        ("中值滤波", new MedianFilter(11), "window=11"),
        ("指数加权平均", new ExponentialFilter(0.3), "alpha=0.3"),
        ("指数加权平均", new ExponentialFilter(0.7), "alpha=0.7"),
        ("互补滤波", new ComplementaryFilter(0.96), "alpha=0.96"),
        ("自适应卡尔曼", new AdaptiveKalmanFilter(), "q=0.001,r=0.5"),
    };

    public static List<Result> Run(double[] data, double fs)
    {
        var results = new List<Result>();
        int n = data.Length;

        foreach (var (name, filter, paramStr) in Configs)
        {
            filter.Reset();
            var filtered = new double[n];
            var sw = Stopwatch.StartNew();
            for (int i = 0; i < n; i++)
                filtered[i] = filter.Filter(data[i]);
            sw.Stop();
            double timeMs = sw.Elapsed.TotalMilliseconds;

            var diff = new double[n];
            double sumDiffSq = 0;
            for (int i = 0; i < n; i++)
            {
                diff[i] = data[i] - filtered[i];
                sumDiffSq += diff[i] * diff[i];
            }
            double rmse = Math.Sqrt(sumDiffSq / n);

            double varData = Variance(data);
            double varDiff = Variance(diff);
            double snr = varDiff <= 1e-15
                ? double.PositiveInfinity
                : 10.0 * Math.Log10(varData / varDiff);

            results.Add(new Result(name, paramStr, rmse, snr, timeMs, filtered));
        }
        return results;
    }

    private static double Variance(double[] a)
    {
        int n = a.Length;
        double mean = 0;
        foreach (double v in a) mean += v;
        mean /= n;
        double sum = 0;
        foreach (double v in a) { double d = v - mean; sum += d * d; }
        return sum / n; // 总体方差 (ddof=0)
    }
}
