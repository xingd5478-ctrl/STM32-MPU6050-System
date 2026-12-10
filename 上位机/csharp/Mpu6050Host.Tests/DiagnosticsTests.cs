using Mpu6050Host.Core.Analysis;
using Xunit;
using Xunit.Abstractions;

namespace Mpu6050Host.Tests;

public class DiagnosticsTests
{
    private const double Fs = 100.0;
    private readonly ITestOutputHelper _output;

    public DiagnosticsTests(ITestOutputHelper output) => _output = output;

    private static bool Has(DiagnosisReport r, string category)
        => r.Findings.Any(f => f.Category == category);

    private static double Gaussian(Random rng)
    {
        double u1 = 1.0 - rng.NextDouble();
        double u2 = 1.0 - rng.NextDouble();
        return Math.Sqrt(-2.0 * Math.Log(u1)) * Math.Cos(2.0 * Math.PI * u2);
    }

    [Fact]
    public void CleanSignal_NoCriticalFindings()
    {
        const int n = 20_000;
        var rng = new Random(1);
        var data = new double[n];
        for (int i = 0; i < n; i++) data[i] = Gaussian(rng) * 0.1;

        var r = Diagnostics.Run(data, Fs, "GZ", "°/s");
        _output.WriteLine(r.Summary);
        Assert.NotEqual(Severity.Critical, r.WorstLevel);
        Assert.NotEmpty(r.Recommendations);
        Assert.False(string.IsNullOrWhiteSpace(r.Summary));
    }

    [Fact]
    public void ClippedSignal_FlagsClamp()
    {
        const int n = 20_000;
        var data = new double[n];
        for (int i = 0; i < n; i++)
            data[i] = Math.Clamp(2.0 * Math.Sin(2 * Math.PI * i / 200.0), -1.0, 1.0);

        var r = Diagnostics.Run(data, Fs, "GX", "°/s");
        Assert.True(Has(r, "卡死/钳位"), "应识别出钳位导致的连续相同值");
    }

    [Fact]
    public void ZeroRun_FlagsDropout_Critical()
    {
        const int n = 5_000;
        var rng = new Random(2);
        var data = new double[n];
        for (int i = 0; i < n; i++) data[i] = Gaussian(rng) * 0.1;
        for (int i = 1_000; i < 1_200; i++) data[i] = 0.0;   // 200 点丢帧

        var r = Diagnostics.Run(data, Fs, "AY", "mg");
        Assert.True(Has(r, "丢帧/零值"));
        Assert.Equal(Severity.Critical, r.WorstLevel);
        Assert.Contains(r.Recommendations, x => x.Filter.Contains("链路"));
    }

    [Fact]
    public void Spikes_FlagOutliers()
    {
        const int n = 20_000;
        var rng = new Random(3);
        var data = new double[n];
        for (int i = 0; i < n; i++) data[i] = Gaussian(rng) * 0.1;
        foreach (int i in new[] { 500, 3000, 7777, 12000, 19000 }) data[i] = 50.0;

        var r = Diagnostics.Run(data, Fs, "GX", "°/s");
        Assert.True(Has(r, "尖峰/离群"));
        Assert.Contains(r.Recommendations, x => x.Filter.Contains("中值"));
    }

    [Fact]
    public void Drift_FlagsTrend()
    {
        const int n = 20_000;
        var rng = new Random(4);
        var data = new double[n];
        for (int i = 0; i < n; i++) data[i] = 0.001 * i + Gaussian(rng) * 0.01;

        var r = Diagnostics.Run(data, Fs, "AZ", "mg");
        Assert.True(Has(r, "趋势漂移"), "缓变斜坡应被识别为趋势漂移");
        Assert.True(r.DriftPerHour > 0);
    }

    [Fact]
    public void SineInterference_FlagsPeriodic()
    {
        const int n = 20_000;
        var rng = new Random(5);
        var data = new double[n];
        for (int i = 0; i < n; i++)
            data[i] = Math.Sin(2 * Math.PI * 5.0 * i / Fs) + Gaussian(rng) * 0.05;

        var r = Diagnostics.Run(data, Fs, "GZ", "°/s");
        Assert.True(Has(r, "周期干扰"), "强正弦分量应被识别为周期干扰");
        Assert.Contains(r.Recommendations, x => x.Filter.Contains("巴特沃斯"));
    }

    [Fact]
    public void InsufficientSamples_ReportsWarning()
    {
        var r = Diagnostics.Run(new double[50], Fs, "GX", "°/s");
        Assert.Equal(Severity.Warning, r.WorstLevel);
        Assert.Contains("样本量不足", r.Summary);
    }
}
