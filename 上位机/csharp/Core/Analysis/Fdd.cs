using MathNet.Numerics;
using MathNet.Numerics.IntegralTransforms;
using MathNet.Numerics.LinearAlgebra;
using MathNet.Numerics.LinearAlgebra.Complex;
using Complex = System.Numerics.Complex;
using MathNetMatrix = MathNet.Numerics.LinearAlgebra.Matrix<System.Numerics.Complex>;
using MathNetVector = MathNet.Numerics.LinearAlgebra.Vector<System.Numerics.Complex>;

namespace Mpu6050Host.Core.Analysis;

/// <summary>频域分解法（FDD）模态识别，忠实还原 Python modal/fdd.py。</summary>
public static class Fdd
{
    public sealed record Mode(double Frequency, double[] Shape, double Damping);
    public sealed record Result(
        double[] Freqs, double[,] SingularValues, Mode[] Modes);

    public static Result Run(double[,] data, double fs, int nfft = 2048, double overlap = 0.667,
        double minPeakHeight = 0.05, int maxModes = 6)
    {
        int nch = data.GetLength(0);
        int n = data.GetLength(1);
        if (nfft > n) nfft = Math.Max(1, n);

        // 逐通道去直流
        var detrend = new double[nch, n];
        for (int ch = 0; ch < nch; ch++)
        {
            double mean = 0;
            for (int i = 0; i < n; i++) mean += data[ch, i];
            mean /= n;
            for (int i = 0; i < n; i++) detrend[ch, i] = data[ch, i] - mean;
        }

        int nOverlap = (int)Math.Round(nfft * overlap);
        int step = nfft - nOverlap;
        int nSegments = Math.Max(1, (n - nOverlap) / step);
        int nFreq = nfft / 2 + 1;

        double[] window = Spectral.Hanning(nfft);
        double winPower = window.Sum(w => w * w) / nfft;

        // PSD 矩阵（复 Hermitian）累加
        var G = new Complex[nFreq][][];
        for (int f = 0; f < nFreq; f++)
        {
            G[f] = new Complex[nch][];
            for (int c = 0; c < nch; c++) G[f][c] = new Complex[nch];
        }

        for (int seg = 0; seg < nSegments; seg++)
        {
            int start = seg * step;
            var Y = new Complex[nch][];
            for (int ch = 0; ch < nch; ch++)
            {
                var complex = new Complex[nfft];
                for (int i = 0; i < nfft; i++)
                    complex[i] = new Complex(detrend[ch, start + i] * window[i], 0.0);
                Fourier.Forward(complex, FourierOptions.Default);
                Y[ch] = complex;
            }
            for (int f = 0; f < nFreq; f++)
                for (int c1 = 0; c1 < nch; c1++)
                    for (int c2 = 0; c2 < nch; c2++)
                        G[f][c1][c2] += Y[c1][f] * Complex.Conjugate(Y[c2][f]);
        }

        // 归一化（复刻 Python 行为）
        double norm = nSegments * nfft / (2.0 * winPower);
        double div = nSegments > 1 ? norm * nSegments : norm;
        for (int f = 0; f < nFreq; f++)
            for (int c1 = 0; c1 < nch; c1++)
                for (int c2 = 0; c2 < nch; c2++)
                    G[f][c1][c2] /= div;

        var freqs = new double[nFreq];
        for (int f = 0; f < nFreq; f++) freqs[f] = (double)f * fs / nfft;

        // 每频率 SVD
        int nSave = Math.Min(nch, 3);
        var singularValues = new double[nFreq, nSave];
        var UMatrices = new MathNetMatrix[nFreq];
        var SVectors = new MathNetVector[nFreq];

        for (int f = 0; f < nFreq; f++)
        {
            var mat = DenseMatrix.Create(nch, nch, (r, c) => G[f][r][c]);
            var svd = mat.Svd();
            UMatrices[f] = svd.U;
            SVectors[f] = svd.S;
            for (int k = 0; k < Math.Min(nSave, svd.S.Count); k++)
                singularValues[f, k] = svd.S[k].Real;
        }

        // 峰值识别（第一奇异值谱）
        var modes = IdentifyModes(freqs, singularValues, UMatrices, SVectors,
            minPeakHeight, maxModes);

        return new Result(freqs, singularValues, modes);
    }

    private static Mode[] IdentifyModes(double[] freqs, double[,] sv, MathNetMatrix[] U, MathNetVector[] S,
        double minPeakHeight, int maxModes)
    {
        int nFreq = freqs.Length;
        double[] sv1 = new double[nFreq];
        double max = 0;
        for (int f = 0; f < nFreq; f++) { sv1[f] = sv[f, 0]; if (sv1[f] > max) max = sv1[f]; }
        if (max <= 0) return Array.Empty<Mode>();

        for (int f = 0; f < nFreq; f++) sv1[f] /= max;

        // 简单峰值检测（局部极大 + 高度阈值 + 最小距离）
        double df = freqs.Length > 1 ? freqs[1] - freqs[0] : 1;
        int minDist = Math.Max(1, (int)(2.0 / df));
        var peaks = new List<int>();
        for (int f = 1; f < nFreq - 1; f++)
        {
            if (sv1[f] > sv1[f - 1] && sv1[f] > sv1[f + 1] && sv1[f] >= minPeakHeight)
            {
                if (peaks.Count == 0 || f - peaks[^1] >= minDist)
                    peaks.Add(f);
            }
        }
        // 按峰高降序
        peaks.Sort((a, b) => sv1[b].CompareTo(sv1[a]));
        if (peaks.Count > maxModes) peaks = peaks.Take(maxModes).ToList();
        peaks.Sort();

        var modes = new List<Mode>();
        foreach (int f in peaks)
        {
            int nch = U[f].RowCount;
            var vec = new Complex[nch];
            double s0 = S[f][0].Real;
            for (int r = 0; r < nch; r++)
                vec[r] = U[f][r, 0] * Math.Sqrt(s0);

            double vecMax = 0;
            foreach (var v in vec) vecMax = Math.Max(vecMax, v.Magnitude);
            var shape = new double[nch];
            for (int r = 0; r < nch; r++)
                shape[r] = (vec[r] / (vecMax + 1e-15)).Real;

            double damping = EstimateDampingEfdd(sv, freqs, f);
            modes.Add(new Mode(freqs[f], shape, damping));
        }
        return modes.ToArray();
    }

    private static double EstimateDampingEfdd(double[,] sv, double[] freqs, int peakIdx)
    {
        double df = freqs.Length > 1 ? freqs[1] - freqs[0] : 1;
        int halfWidth = (int)Math.Round(0.5 / df);
        int start = Math.Max(0, peakIdx - halfWidth);
        int end = Math.Min(freqs.Length, peakIdx + halfWidth + 1);

        int len = end - start;
        if (len < 3) return 0.005;

        var svSeg = new double[len];
        for (int i = 0; i < len; i++) svSeg[i] = sv[start + i, 0];

        // 对称延拓 → IFFT → 自由衰减
        int symLen = 2 * len - 2;
        var sym = new Complex[symLen];
        for (int i = 0; i < len; i++) sym[i] = new Complex(svSeg[i], 0);
        for (int i = 1; i < len - 1; i++) sym[len - 1 + i] = new Complex(svSeg[len - 1 - i], 0);

        Fourier.Inverse(sym, FourierOptions.Default);
        int halfLen = symLen / 2;
        var tHalf = new double[halfLen];
        for (int i = 0; i < halfLen; i++) tHalf[i] = sym[i].Real;

        double max = 0;
        foreach (double v in tHalf) max = Math.Max(max, v);
        if (max <= 0) return 0.005;
        double threshold = max * 0.15;

        var pks = new List<double>();
        for (int i = 1; i < halfLen - 1; i++)
            if (tHalf[i] > tHalf[i - 1] && tHalf[i] > tHalf[i + 1] && tHalf[i] >= threshold)
                pks.Add(tHalf[i]);

        if (pks.Count < 3) return 0.005;

        var x = new double[pks.Count];
        var y = new double[pks.Count];
        for (int i = 0; i < pks.Count; i++)
        {
            x[i] = i;
            y[i] = Math.Log(pks[i]);
        }
        var (slope, _) = AllanVariance.LinearFit(x, y);
        double delta = -slope;
        double zeta = delta / Math.Sqrt(4 * Math.PI * Math.PI + delta * delta);

        if (zeta <= 0 || zeta > 0.2) return 0.005;
        return zeta;
    }
}
