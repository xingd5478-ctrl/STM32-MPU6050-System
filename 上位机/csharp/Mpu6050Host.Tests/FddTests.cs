using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Tests;

public class FddTests
{
    [Fact]
    public void ConstantSignal_NoModes()
    {
        var data = new double[2, 1024]; // 全零 → 去直流后无信号
        var result = Fdd.Run(data, 100.0, nfft: 512);
        Assert.Empty(result.Modes);
    }

    [Fact]
    public void SingleTone_DetectsFrequency()
    {
        const double fs = 100.0;
        const double f0 = 5.0;
        const int n = 4096;
        var data = new double[2, n];
        for (int i = 0; i < n; i++)
        {
            double s = Math.Sin(2 * Math.PI * f0 * i / fs);
            data[0, i] = s;
            data[1, i] = 3.0 * s; // 同频，3 倍幅值
        }

        var result = Fdd.Run(data, fs, nfft: 2048);

        Assert.NotEmpty(result.Modes);
        Assert.Contains(result.Modes, m => Math.Abs(m.Frequency - f0) < 0.5);
    }

    [Fact]
    public void Result_DimensionsMatchInput()
    {
        var data = new double[2, 2048];
        var rng = new Random(1);
        for (int ch = 0; ch < 2; ch++)
            for (int i = 0; i < 2048; i++)
                data[ch, i] = rng.NextDouble();

        int nfft = 1024;
        var result = Fdd.Run(data, 100.0, nfft: nfft);

        Assert.Equal(nfft / 2 + 1, result.Freqs.Length);
        Assert.Equal(nfft / 2 + 1, result.SingularValues.GetLength(0));
        Assert.Equal(2, result.SingularValues.GetLength(1)); // min(nch=2, 3)
    }
}
