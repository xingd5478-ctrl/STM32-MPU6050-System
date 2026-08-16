using MathNet.Numerics;
using MathNet.Numerics.IntegralTransforms;
using System.Numerics;

namespace Mpu6050Host.Core.Analysis;

/// <summary>频谱分析工具（FFT / 窗函数），与 Python spectral.py 保持一致。</summary>
public static class Spectral
{
    /// <summary>对称 Hann 窗：w[i] = 0.5*(1 - cos(2πi/(n-1)))。</summary>
    public static double[] Hanning(int n)
    {
        var w = new double[n];
        for (int i = 0; i < n; i++)
            w[i] = 0.5 * (1.0 - Math.Cos(2.0 * Math.PI * i / (n - 1)));
        return w;
    }

    /// <summary>
    /// 单边幅值谱（对应 compute_fft）。
    /// 返回 (freqs, mag)：freqs 长度 n/2+1，mag 为 |FFT|/n 且 [1:-1] 翻倍。
    /// </summary>
    public static (double[] Freqs, double[] Mag) ComputeFft(double[] data, double fs, bool detrend = true)
    {
        int n = data.Length;
        var x = new double[n];
        double mean = detrend ? Mean(data) : 0.0;
        for (int i = 0; i < n; i++) x[i] = data[i] - mean;

        double[] w = Hanning(n);
        var complex = new System.Numerics.Complex[n];
        for (int i = 0; i < n; i++)
            complex[i] = new System.Numerics.Complex(x[i] * w[i], 0.0);

        Fourier.Forward(complex, FourierOptions.Default);

        int half = n / 2 + 1;
        var freqs = new double[half];
        var mag = new double[half];
        for (int k = 0; k < half; k++)
        {
            freqs[k] = (double)k * fs / n;
            mag[k] = complex[k].Magnitude / n;
        }
        // 双边补偿：索引 1..half-2 翻倍（DC 与 Nyquist 不翻倍）
        for (int k = 1; k < half - 1; k++)
            mag[k] *= 2.0;

        return (freqs, mag);
    }

    public static double Mean(double[] a)
    {
        double sum = 0;
        foreach (double v in a) sum += v;
        return sum / a.Length;
    }

    /// <summary>STFT 频谱图（对应 compute_spectrogram）。返回 (freqs, times, SxxDb[nSeg,nFreq])。</summary>
    public static (double[] Freqs, double[] Times, double[,] SxxDb) ComputeSpectrogram(
        double[] data, double fs, int nperseg = 128)
    {
        if (nperseg > data.Length) nperseg = Math.Max(1, data.Length);
        int noverlap = nperseg * 3 / 4;
        int nfft = nperseg;
        int step = nperseg - noverlap;
        int nSegments = Math.Max(1, (data.Length - noverlap) / step);
        int nFreq = nfft / 2 + 1;

        double[] w = Hanning(nperseg);
        double s1 = 0;
        foreach (double wi in w) s1 += wi * wi;

        var sxxDb = new double[nSegments, nFreq];
        var times = new double[nSegments];

        for (int seg = 0; seg < nSegments; seg++)
        {
            int start = seg * step;
            double segMean = 0;
            for (int i = 0; i < nperseg; i++) segMean += data[start + i];
            segMean /= nperseg;

            var complex = new Complex[nfft];
            for (int i = 0; i < nperseg; i++)
                complex[i] = new Complex((data[start + i] - segMean) * w[i], 0.0);
            for (int i = nperseg; i < nfft; i++)
                complex[i] = Complex.Zero;

            Fourier.Forward(complex, FourierOptions.Default);

            for (int k = 0; k < nFreq; k++)
            {
                double m = complex[k].Magnitude;
                double psd = m * m / (fs * s1);
                if (k > 0) psd *= 2.0;                          // 单边化
                if (nfft % 2 == 0 && k == nfft / 2) psd /= 2.0; // Nyquist 净因子 1
                sxxDb[seg, k] = 10.0 * Math.Log10(psd + 1e-15);
            }
            times[seg] = (start + nperseg / 2.0) / fs;
        }

        var freqs = new double[nFreq];
        for (int k = 0; k < nFreq; k++) freqs[k] = (double)k * fs / nfft;

        return (freqs, times, sxxDb);
    }

    /// <summary>Welch PSD（对应 compute_welch_psd）。返回 (freqs, PxxDb)。</summary>
    public static (double[] Freqs, double[] PxxDb) ComputeWelchPsd(
        double[] data, double fs, int? nperseg = null, int? noverlap = null)
    {
        int np = nperseg ?? Math.Min(256, data.Length / 4);
        if (np > data.Length) np = Math.Max(1, data.Length);
        int no = noverlap ?? np / 2;
        int nfft = np;
        int step = np - no;
        int nSegments = Math.Max(1, (data.Length - no) / step);
        int nFreq = nfft / 2 + 1;

        double[] w = Hanning(np);
        double s1 = 0;
        foreach (double wi in w) s1 += wi * wi;

        var accum = new double[nFreq];

        for (int seg = 0; seg < nSegments; seg++)
        {
            int start = seg * step;
            double segMean = 0;
            for (int i = 0; i < np; i++) segMean += data[start + i];
            segMean /= np;

            var complex = new Complex[nfft];
            for (int i = 0; i < np; i++)
                complex[i] = new Complex((data[start + i] - segMean) * w[i], 0.0);
            for (int i = np; i < nfft; i++)
                complex[i] = Complex.Zero;

            Fourier.Forward(complex, FourierOptions.Default);

            for (int k = 0; k < nFreq; k++)
            {
                double m = complex[k].Magnitude;
                double psd = m * m / (fs * s1);
                if (k > 0) psd *= 2.0;
                if (nfft % 2 == 0 && k == nfft / 2) psd /= 2.0;
                accum[k] += psd;
            }
        }

        var freqs = new double[nFreq];
        var pxxDb = new double[nFreq];
        for (int k = 0; k < nFreq; k++)
        {
            freqs[k] = (double)k * fs / nfft;
            pxxDb[k] = 10.0 * Math.Log10(accum[k] / nSegments + 1e-15);
        }
        return (freqs, pxxDb);
    }
}
