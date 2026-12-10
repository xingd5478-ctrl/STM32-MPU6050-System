using Mpu6050Host.Core.Analysis;
using Xunit.Abstractions;

namespace Mpu6050Host.Tests;

public class AllanVarianceTests
{
    private const double Fs = 100.0;
    private readonly ITestOutputHelper _output;

    public AllanVarianceTests(ITestOutputHelper output) => _output = output;

    [Fact]
    [Trait("Category", "Slow")]
    public void Static2h_GzDps_MatchesBenchmark()
    {
        var csv = TestData.Locate("实验/实验数据/4/static_2h.csv");
        var gz = TestData.LoadColumn(csv, "gz_dps");
        Assert.InRange(gz.Length, 700_000, 800_000);

        var result = AllanVariance.Analyze(gz, Fs);
        _output.WriteLine($"C# 计算: ARW={result.AngleRandomWalk:F4} °/√h, BI={result.BiasInstability:E3} °/s, "
                        + $"RRW={result.RateRandomWalk:F4}, R_opt={result.ROpt:E3}, Q_opt={result.QOpt:E3}");
        _output.WriteLine("基准值: ARW=6.0207 °/√h, BI=2.723e-3 °/s, RRW=6.3112, R_opt=1.01e-4, Q_opt=1.11e-4");

        // 基准值来自 实验/实验数据/1、2/结果.txt（MATLAB allanvar 重叠分箱，
        // 即论文采用的估计器），与本实现同口径。
        AssertClose(6.0207, result.AngleRandomWalk, relTol: 0.05);
        AssertClose(2.723e-03, result.BiasInstability, relTol: 0.10);
        AssertClose(6.3112, result.RateRandomWalk, relTol: 0.05);
        AssertClose(1.01e-04, result.ROpt, relTol: 0.10);
        AssertClose(1.11e-04, result.QOpt, relTol: 0.10);
    }

    [Fact]
    public void Arw_IsStableUnderLowFrequencyDrift()
    {
        // 回归：ARW 曾用「τ=1 附近自由斜率拟合」。倍频程 τ 下 ±5 点跨了 ±32 倍，
        // 窗口末端弯进零偏平台会把斜率拉平甚至翻正，含低频分量的数据上 ARW
        // 可放大两个数量级。斜率钉死 -1/2 后应基本不受影响。
        const int n = 200_000;
        var rng = new Random(7);
        var clean = new double[n];
        for (int i = 0; i < n; i++) clean[i] = rng.NextDouble() - 0.5;

        var drifted = new double[n];
        for (int i = 0; i < n; i++)
            drifted[i] = clean[i] + 0.5 * Math.Sin(2 * Math.PI * i / 50_000.0);

        double a1 = AllanVariance.Analyze(clean, Fs).AngleRandomWalk;
        double a2 = AllanVariance.Analyze(drifted, Fs).AngleRandomWalk;

        Assert.True(double.IsFinite(a1) && a1 > 0, $"无漂移数据 ARW 异常: {a1}");
        Assert.True(Math.Abs(a2 / a1 - 1) < 0.5, $"低频漂移使 ARW 变化过大: {a1:F4} -> {a2:F4}");
    }

    [Fact]
    public void ConstantSignal_AdevIsNearZero()
    {
        var data = new double[4096];
        Array.Fill(data, 1.5);
        var (tau, adev) = AllanVariance.ComputeAllanVariance(data, Fs);

        Assert.NotEmpty(tau);
        Assert.All(adev, x => Assert.True(x < 1e-12, $"期望 ~0，实际 {x}"));
    }

    [Fact]
    public void Tau_IsPowerOfTwoTimesDt()
    {
        var data = new double[8192];
        var rng = new Random(42);
        for (int i = 0; i < data.Length; i++) data[i] = rng.NextDouble();

        var (tau, _) = AllanVariance.ComputeAllanVariance(data, Fs);
        double dt = 1.0 / Fs;

        for (int p = 1, i = 0; i < tau.Length; i++, p++)
            Assert.Equal((1 << p) * dt, tau[i], 12);
    }

    private static void AssertClose(double expected, double actual, double relTol)
    {
        double tol = relTol * Math.Abs(expected);
        Assert.True(Math.Abs(actual - expected) <= tol,
            $"期望 {expected} (±{relTol:P0})，实际 {actual}");
    }
}
