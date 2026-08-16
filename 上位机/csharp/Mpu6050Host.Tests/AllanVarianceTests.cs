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
        _output.WriteLine($"C# 计算: ARW={result.AngleRandomWalk:F4} °/√h, BI={result.BiasInstability:E3} °/s, R_opt={result.ROpt:E3}");
        _output.WriteLine($"基准值: ARW=6.0844 °/√h, BI=6.497e-3 °/s, R_opt=1.028e-4");

        // 基准值来自 experiment1_static_2h_allan_params.txt
        AssertClose(6.084414, result.AngleRandomWalk, relTol: 0.05);
        AssertClose(6.496770e-03, result.BiasInstability, relTol: 0.10);
        AssertClose(1.028336e-04, result.ROpt, relTol: 0.10);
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
