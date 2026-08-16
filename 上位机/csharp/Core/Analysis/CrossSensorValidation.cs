using Mpu6050Host.Core;

namespace Mpu6050Host.Core.Analysis;

/// <summary>跨传感器泛化验证：对多个传感器/批次的静态数据跑 Allan，比较 ARW 一致性。</summary>
public static class CrossSensorValidation
{
    public sealed record SensorResult(string File, double Arw, double BiasInstability, double ROpt);

    public sealed record Summary(SensorResult[] Sensors, double ArwMean, double ArwStd);

    public static Summary Run(string[] files, string channel, double fs)
    {
        var results = new SensorResult[files.Length];
        for (int i = 0; i < files.Length; i++)
        {
            var data = CsvReader.LoadColumn(files[i], channel);
            var r = AllanVariance.Analyze(data, fs);
            results[i] = new SensorResult(files[i], r.AngleRandomWalk, r.BiasInstability, r.ROpt);
        }

        double mean = results.Average(x => x.Arw);
        double std = Math.Sqrt(results.Average(x => (x.Arw - mean) * (x.Arw - mean)));
        return new Summary(results, mean, std);
    }
}
