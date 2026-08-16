namespace Mpu6050Host.Core.Analysis;

/// <summary>Allan 方差分析（非重叠分箱）与 R/Q 优化，忠实还原 Python allan_variance.py。</summary>
public static class AllanVariance
{
    public readonly record struct Result(
        double[] Tau, double[] Adev,
        double AngleRandomWalk, double BiasInstability, double RateRandomWalk,
        double ROpt, double QOpt);

    /// <summary>非重叠 Allan 方差。τ = 2^p·dt，p = 1..floor(log2 n)-1。</summary>
    public static (double[] Tau, double[] Adev) ComputeAllanVariance(double[] data, double fs)
    {
        int n = data.Length;
        double dt = 1.0 / fs;
        int maxPow = (int)Math.Floor(Math.Log2(n)) - 1;

        var tau = new List<double>();
        var adev = new List<double>();

        for (int p = 1; p <= maxPow; p++)
        {
            int m = 1 << p;
            int nClusters = n / m;
            if (nClusters < 2) break;

            var means = new double[nClusters];
            for (int c = 0; c < nClusters; c++)
            {
                double sum = 0;
                int baseIdx = c * m;
                for (int j = 0; j < m; j++) sum += data[baseIdx + j];
                means[c] = sum / m;
            }

            double sumDiff = 0;
            for (int c = 0; c < nClusters - 1; c++)
            {
                double d = means[c + 1] - means[c];
                sumDiff += d * d;
            }
            double avar = 0.5 * (sumDiff / (nClusters - 1));

            tau.Add(m * dt);
            adev.Add(Math.Sqrt(avar));
        }
        return (tau.ToArray(), adev.ToArray());
    }

    public static Result Analyze(double[] data, double fs)
    {
        var (tau, adev) = ComputeAllanVariance(data, fs);
        int len = tau.Length;

        var logTau = tau.Select(Math.Log10).ToArray();
        var logAdev = adev.Select(Math.Log10).ToArray();

        // ARW：τ=1 附近自由线性拟合，读截距（即 τ=1 处 adev），N = 10^b
        double arw = double.NaN;
        int idx1 = ArgMinAbs(tau, 1.0);
        int start = Math.Max(0, idx1 - 5);
        int end = Math.Min(len, idx1 + 6);
        if (end - start >= 3)
        {
            var (slope, intercept) = LinearFit(
                logTau.Skip(start).Take(end - start).ToArray(),
                logAdev.Skip(start).Take(end - start).ToArray());
            double n10 = Math.Pow(10.0, intercept);
            arw = n10 * 60.0; // °/√h
        }

        // 零偏不稳定性：adev 全局最小值
        int minIdx = ArgMin(adev);
        double bias = adev[minIdx];

        // RRW：adev(τ≈300)·√300
        double rrw = double.NaN;
        int longCount = tau.Count(t => t > 100.0);
        if (longCount > 5)
        {
            int idx300 = ArgMinAbs(tau, 300.0);
            rrw = adev[idx300] * Math.Sqrt(300.0);
        }

        // R/Q 优化
        double dt = 1.0 / fs;
        double sigmaMeas = (arw / 60.0) * Math.Sqrt(dt);
        double rOpt = sigmaMeas * sigmaMeas;
        double qOpt = double.NaN;
        if (!double.IsNaN(rrw))
        {
            double sigmaQ = (rrw / 60.0) * Math.Sqrt(dt);
            qOpt = sigmaQ * sigmaQ;
        }

        return new Result(tau, adev, arw, bias, rrw, rOpt, qOpt);
    }

    internal static (double Slope, double Intercept) LinearFit(double[] x, double[] y)
    {
        int n = x.Length;
        double sx = 0, sy = 0, sxx = 0, sxy = 0;
        for (int i = 0; i < n; i++)
        {
            sx += x[i]; sy += y[i];
            sxx += x[i] * x[i]; sxy += x[i] * y[i];
        }
        double den = n * sxx - sx * sx;
        if (Math.Abs(den) < 1e-15) return (0, 0);
        double slope = (n * sxy - sx * sy) / den;
        double intercept = (sy - slope * sx) / n;
        return (slope, intercept);
    }

    private static int ArgMin(double[] a)
    {
        int idx = 0;
        for (int i = 1; i < a.Length; i++)
            if (a[i] < a[idx]) idx = i;
        return idx;
    }

    private static int ArgMinAbs(double[] a, double target)
    {
        int idx = 0;
        double best = Math.Abs(a[0] - target);
        for (int i = 1; i < a.Length; i++)
        {
            double d = Math.Abs(a[i] - target);
            if (d < best) { best = d; idx = i; }
        }
        return idx;
    }
}
