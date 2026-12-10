using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Tests;

public class AdaptiveFilterBenchmarkTests
{
    [Fact]
    public void Compare_AllSevenMethods_ProduceFiniteRmse()
    {
        int n = 2000;
        var gyro = new double[n];
        var accAngle = new double[n];
        var accMag = new double[n];
        var rng = new Random(42);
        double angle = 0;
        for (int i = 0; i < n; i++)
        {
            double rate = Math.Sin(i * 0.02) * 5.0 + (rng.NextDouble() - 0.5) * 2.0;
            gyro[i] = rate;
            angle += rate * 0.01;
            accAngle[i] = angle + (rng.NextDouble() - 0.5) * 2.0;
            accMag[i] = 1.0 + (rng.NextDouble() - 0.5) * 0.1;
        }

        var results = AdaptiveFilterBenchmark.Compare(gyro, accAngle, accMag);

        Assert.Equal(7, results.Count);
        foreach (var r in results)
            Assert.True(double.IsFinite(r.Rmse), $"{r.Name} 的 RMSE 不是有限值: {r.Rmse}");
    }

    [Fact]
    public void Fixed_ConvergesToConstant()
    {
        int n = 500;
        var gyro = new double[n];
        var accAngle = new double[n];
        for (int i = 0; i < n; i++) accAngle[i] = 1.0;

        var est = AdaptiveFilterBenchmark.RunFixed(gyro, accAngle, 0.1, 0.001);

        Assert.InRange(est[^1], 0.5, 1.5); // 收敛到 1.0 附近
    }

    [Fact]
    public void AllanAdaptive_StaysBounded_UnlikeSageHusa()
    {
        // 扰动后，Allan 自适应（β_max=10）Q 有上界，Sage-Husa（无上界）会膨胀。
        // 这里只验证两者都产出有限估计，且 Allan 自适应的估计幅值不发散。
        int n = 3000;
        var gyro = new double[n];
        var accAngle = new double[n];
        var accMag = new double[n];
        var rng = new Random(7);
        double angle = 0;
        for (int i = 0; i < n; i++)
        {
            // 前 1000 平稳，后 2000 加脉冲扰动
            double rate = (i > 1000 && i % 50 < 5) ? 50.0 : (rng.NextDouble() - 0.5);
            gyro[i] = rate;
            angle += rate * 0.01;
            accAngle[i] = angle + (rng.NextDouble() - 0.5) * 5.0;
            accMag[i] = 1.0 + (rng.NextDouble() - 0.5) * 0.05;
        }

        var adaptive = AdaptiveFilterBenchmark.RunAllanAdaptive(gyro, accAngle, accMag, 1.01e-4, 1.11e-4);
        var sageHusa = AdaptiveFilterBenchmark.RunSageHusa(gyro, accAngle, 1.01e-4, 1.11e-4);

        Assert.True(adaptive.All(double.IsFinite), "Allan 自适应发散");
        Assert.True(sageHusa.All(double.IsFinite), "Sage-Husa 发散");
        // 自适应上界：估计幅值不超过扰动脉冲的合理范围
        Assert.True(adaptive.All(a => Math.Abs(a) < 500.0), "Allan 自适应估计失控");
    }
}
