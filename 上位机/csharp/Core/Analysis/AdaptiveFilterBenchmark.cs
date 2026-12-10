namespace Mpu6050Host.Core.Analysis;

/// <summary>
/// 经典自适应卡尔曼滤波离线对比（固定 / 本文自适应Q / 纯陀螺 / Sage-Husa / IAE / 模糊逻辑）。
/// 忠实还原 Python run_iae_comparison.py / run_fuzzy_comparison.py（四方同数据对比）。
/// 均为 1D 标量 KF：陀螺积分预测 + 加速度角观测，角度 ±180° 环绕。
/// </summary>
public static class AdaptiveFilterBenchmark
{
    private const double Dt = 0.01;
    private const double RAllan = 1.01e-4;
    private const double QAllan = 1.11e-4;

    public sealed record Result(string Name, double Rmse);

    /// <summary>固定参数标量 KF。</summary>
    public static double[] RunFixed(double[] gyro, double[] accAngle, double r, double q)
    {
        int n = gyro.Length;
        double x = 0, P = 0.1;
        var est = new double[n];
        for (int k = 0; k < n; k++)
        {
            double xPred = x + gyro[k] * Dt;
            double pPred = P + q;
            double nu = Wrap(accAngle[k] - xPred);
            double K = pPred / (pPred + r);
            x = Wrap(xPred + K * nu);
            P = (1 - K) * pPred;
            est[k] = x;
        }
        return est;
    }

    /// <summary>本文方法：加速度幅值方差驱动的自适应 Q（β_max 上界）。</summary>
    public static double[] RunAllanAdaptive(double[] gyro, double[] accAngle, double[] accMag,
        double r, double qBase, double scaleMax = 10.0, double threshold = 0.3, int window = 10)
    {
        int n = gyro.Length;
        double x = 0, P = 0.1;
        var est = new double[n];
        for (int k = 0; k < n; k++)
        {
            double qK = qBase;
            if (k >= window)
            {
                double accVar = Variance(accMag, k - window + 1, window);
                if (accVar > threshold)
                {
                    double ratio = Math.Min(1.0, (accVar - threshold) / threshold);
                    qK = qBase * (1.0 + (scaleMax - 1.0) * ratio);
                }
            }
            double xPred = x + gyro[k] * Dt;
            double pPred = P + qK;
            double nu = Wrap(accAngle[k] - xPred);
            double K = pPred / (pPred + r);
            x = Wrap(xPred + K * nu);
            P = (1 - K) * pPred;
            est[k] = x;
        }
        return est;
    }

    /// <summary>纯陀螺积分（下限基准）。</summary>
    public static double[] RunPureGyro(double[] gyro)
    {
        int n = gyro.Length;
        var est = new double[n];
        for (int k = 1; k < n; k++)
            est[k] = est[k - 1] + gyro[k] * Dt;
        return est;
    }

    /// <summary>Sage-Husa 自适应 KF（Q 无上界，含无偏遗忘因子 d_k）。</summary>
    public static double[] RunSageHusa(double[] gyro, double[] accAngle, double r0, double q0, double b = 0.98)
    {
        int n = gyro.Length;
        double x = 0, P = 0.1;
        double rK = r0, qK = q0;
        var est = new double[n];
        for (int k = 0; k < n; k++)
        {
            double xPred = x + gyro[k] * Dt;
            double pPred = P + qK;
            double nu = Wrap(accAngle[k] - xPred);
            double K = pPred / (pPred + rK);
            x = Wrap(xPred + K * nu);
            P = (1 - K) * pPred;

            double dk = (1.0 - b) / (1.0 - Math.Pow(b, k + 1));
            rK = Math.Max(1e-6, (1.0 - dk) * rK + dk * (nu * nu - pPred));
            qK = Math.Max(1e-8, (1.0 - dk) * qK + dk * (K * nu) * (K * nu));
            est[k] = x;
        }
        return est;
    }

    /// <summary>IAE：新息协方差匹配，宽松上界 qMax=100。</summary>
    public static double[] RunIae(double[] gyro, double[] accAngle, double r, double q0,
        int window = 10, double qMax = 100.0)
    {
        int n = gyro.Length;
        double x = 0, P = 0.1;
        double qK = q0;
        var est = new double[n];
        var innovations = new Queue<double>();
        for (int k = 0; k < n; k++)
        {
            double xPred = x + gyro[k] * Dt;
            double pPred = P + qK;
            double nu = Wrap(accAngle[k] - xPred);
            double K = pPred / (pPred + r);
            x = Wrap(xPred + K * nu);
            P = (1 - K) * pPred;

            innovations.Enqueue(nu);
            if (innovations.Count > window) innovations.Dequeue();
            if (innovations.Count >= window)
            {
                double cNu = Variance(innovations);
                double sK = pPred + r;
                if (cNu > sK && sK > 0)
                    qK = q0 * Math.Min(cNu / sK, qMax);
                else
                    qK = q0;
            }
            est[k] = x;
        }
        return est;
    }

    /// <summary>模糊逻辑自适应 KF（Mamdani，输出上界 20）。</summary>
    public static double[] RunFuzzy(double[] gyro, double[] accAngle, double r, double q0,
        int innovWindow = 10, int dinnovWindow = 5)
    {
        int n = gyro.Length;
        double x = 0, P = 0.1;
        double qK = q0;
        var est = new double[n];
        var innovations = new Queue<double>();
        var nuBuffer = new Queue<double>();
        double? prevNu = null;

        for (int k = 0; k < n; k++)
        {
            double xPred = x + gyro[k] * Dt;
            double pPred = P + qK;
            double nu = Wrap(accAngle[k] - xPred);
            double K = pPred / (pPred + r);
            x = Wrap(xPred + K * nu);
            P = (1 - K) * pPred;

            nuBuffer.Enqueue(Math.Abs(nu));
            if (nuBuffer.Count > 50) nuBuffer.Dequeue();

            if (k >= 50 && prevNu is not null)
            {
                double dnu = Math.Abs(Math.Abs(nu) - Math.Abs(prevNu.Value));
                double nuStd = nuBuffer.Count > 1 ? Std(nuBuffer) : 1e-6;
                double normInnov = Math.Abs(nu) / (nuStd + 1e-10);
                double dnuRef = nuStd / Math.Sqrt(dinnovWindow) + 1e-10;
                double normDinnov = dnu / dnuRef;
                double gamma = FuzzyInference(normInnov, normDinnov);
                qK = q0 * gamma;
            }
            else
            {
                qK = q0;
            }

            prevNu = nu;
            est[k] = x;
        }
        return est;
    }

    /// <summary>四方对比 + 三个基准，返回 RMSE（相对加速度角观测）与 Q 均值。</summary>
    public static List<Result> Compare(double[] gyro, double[] accAngle, double[] accMag)
    {
        var results = new List<Result>
        {
            Add("Empirical", RunFixed(gyro, accAngle, 0.1, 0.001), accAngle),
            Add("Allan-Fixed", RunFixed(gyro, accAngle, RAllan, QAllan), accAngle),
            Add("Allan-Adaptive", RunAllanAdaptive(gyro, accAngle, accMag, RAllan, QAllan), accAngle),
            Add("Pure-Gyro", RunPureGyro(gyro), accAngle),
            Add("Sage-Husa", RunSageHusa(gyro, accAngle, RAllan, QAllan), accAngle),
            Add("IAE", RunIae(gyro, accAngle, RAllan, QAllan), accAngle),
            Add("Fuzzy", RunFuzzy(gyro, accAngle, RAllan, QAllan), accAngle),
        };
        return results;
    }

    private static Result Add(string name, double[] est, double[] accAngle)
    {
        double rmse = Math.Sqrt(est.Select((e, i) => (e - accAngle[i]) * (e - accAngle[i])).Average());
        return new Result(name, rmse);
    }

    private static double Wrap(double a) => a > 180.0 ? a - 360.0 : (a < -180.0 ? a + 360.0 : a);

    private static double Variance(double[] a, int start, int count)
    {
        double mean = 0;
        for (int i = start; i < start + count; i++) mean += a[i];
        mean /= count;
        double sum = 0;
        for (int i = start; i < start + count; i++) { double d = a[i] - mean; sum += d * d; }
        return sum / count;
    }

    private static double Variance(IEnumerable<double> xs)
    {
        var arr = xs.ToArray();
        double mean = arr.Average();
        return arr.Average(v => (v - mean) * (v - mean));
    }

    private static double Std(IEnumerable<double> xs)
    {
        var arr = xs.ToArray();
        double mean = arr.Average();
        return Math.Sqrt(arr.Average(v => (v - mean) * (v - mean)));
    }

    private static double TriangularMf(double x, double a, double b, double c)
    {
        if (x <= a || x >= c) return 0.0;
        if (a < x && x <= b) return (x - a) / (b - a);
        return (c - x) / (c - b);
    }

    private static double FuzzyInference(double normInnov, double normDinnov)
    {
        double innovL = TriangularMf(normInnov, -1.0, 0.0, 1.0);
        double innovM = TriangularMf(normInnov, 0.5, 1.5, 2.5);
        double innovH = TriangularMf(normInnov, 2.0, 3.0, 10.0);
        double dL = TriangularMf(normDinnov, -1.0, 0.0, 1.0);
        double dM = TriangularMf(normDinnov, 0.5, 1.5, 2.5);
        double dH = TriangularMf(normDinnov, 2.0, 3.0, 10.0);

        var rules = new (double Mu, double Gamma)[]
        {
            (Math.Min(innovL, dL), 1.0),  (Math.Min(innovL, dM), 2.0),  (Math.Min(innovL, dH), 5.0),
            (Math.Min(innovM, dL), 2.0),  (Math.Min(innovM, dM), 5.0),  (Math.Min(innovM, dH), 10.0),
            (Math.Min(innovH, dL), 5.0),  (Math.Min(innovH, dM), 10.0), (Math.Min(innovH, dH), 20.0),
        };

        double num = rules.Sum(r => r.Mu * r.Gamma);
        double den = rules.Sum(r => r.Mu);
        if (den < 1e-10) return 1.0;
        double gamma = num / den;
        return Math.Clamp(gamma, 1.0, 20.0);
    }
}
