namespace Mpu6050Host.Core.Analysis;

/// <summary>Allan 方差分析（IEEE 重叠分箱）与 R/Q 优化。</summary>
public static class AllanVariance
{
    public readonly record struct Result(
        double[] Tau, double[] Adev,
        double AngleRandomWalk, double BiasInstability, double RateRandomWalk,
        double ROpt, double QOpt);

    /// <summary>
    /// IEEE 重叠 Allan 方差。τ = 2^p·dt，p = 1..floor(log2 n)-1。
    /// 只有间隔恰好为 m 的两个窗才构成一对，故长相关时间仍有 O(n) 对可用；
    /// 非重叠分箱在 τ→n/2 处只剩 2 个簇，估计量方差会爆炸。
    /// </summary>
    public static (double[] Tau, double[] Adev) ComputeAllanVariance(double[] data, double fs)
    {
        int n = data.Length;
        double dt = 1.0 / fs;
        int maxPow = (int)Math.Floor(Math.Log2(n)) - 1;

        // 累积和：长度为 m 的窗和 θ_k = cs[k+m] - cs[k]
        var cs = new double[n + 1];
        for (int i = 0; i < n; i++) cs[i + 1] = cs[i] + data[i];

        var tau = new List<double>();
        var adev = new List<double>();

        for (int p = 1; p <= maxPow; p++)
        {
            int m = 1 << p;
            int nPairs = n - 2 * m + 1;
            if (nPairs < 4) break;   // 少于 4 对时估计量本身已不可信

            double sum = 0;
            for (int k = 0; k < nPairs; k++)
            {
                double d = (cs[k + 2 * m] - cs[k + m]) - (cs[k + m] - cs[k]);
                sum += d * d;
            }
            double avar = 0.5 * (sum / nPairs) / ((double)m * m);

            tau.Add(m * dt);
            adev.Add(Math.Sqrt(avar));
        }
        return (tau.ToArray(), adev.ToArray());
    }

    public static Result Analyze(double[] data, double fs)
    {
        var (tau, adev) = ComputeAllanVariance(data, fs);

        var logTau = tau.Select(Math.Log10).ToArray();
        var logAdev = adev.Select(Math.Log10).ToArray();

        // 零偏不稳定性：adev 全局最小值
        int minIdx = ArgMin(adev);
        double bias = adev[minIdx];

        // ARW：白噪声段的理论斜率固定为 -1/2，只拟合幅度后外推到 τ=1 s。
        // 斜率不放开，是因为窗口末端总会弯进零偏平台；自由拟合会把斜率拉平
        // （实测在含动态分量的数据上能翻正），截距随之放大几十倍。
        // 窗口取零偏平台之前的下降段，并限制在 τ∈[0.25, 4] s：下界跳过
        // 量化噪声上翘段，上界保证窗口不被平台段拖偏。
        double arw = double.NaN;
        int lo = 0, hi = minIdx;
        while (lo < hi && tau[lo] < 0.25) lo++;
        while (hi > lo && tau[hi] > 4.0) hi--;
        int nFit = hi - lo + 1;
        if (nFit >= 3)
        {
            // log10(adev) = log10(N) - 0.5·log10(τ)  ⇒  log10(N) = mean(log10(adev) + 0.5·log10(τ))
            double acc = 0;
            for (int i = lo; i <= hi; i++) acc += logAdev[i] + 0.5 * logTau[i];
            double n10 = Math.Pow(10.0, acc / nFit);
            arw = n10 * 60.0; // °/√h
        }

        // RRW：τ>100 s 段自由 log-log 拟合，取 τ=1 s 处截距。
        // IEEE Std 952: σ_RRW(τ) ≈ K·√(τ/3)，故 K = σ_line(1)·√3（° /√(采样周期)）。
        double rrw = double.NaN;
        var longIdx = Enumerable.Range(0, tau.Length).Where(i => tau[i] > 100.0).ToArray();
        if (longIdx.Length >= 3)
        {
            var (_, intercept) = LinearFit(
                longIdx.Select(i => logTau[i]).ToArray(),
                longIdx.Select(i => logAdev[i]).ToArray());
            rrw = Math.Pow(10.0, intercept) * Math.Sqrt(3.0) * 60.0; // °/√h
        }
        else if (tau.Length >= 3)
        {
            // 长 τ 点不足，退化为在 τ≈300 s 处直接取值
            int idx300 = ArgMinAbs(tau, 300.0);
            rrw = adev[idx300] * Math.Sqrt(tau[idx300]);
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
