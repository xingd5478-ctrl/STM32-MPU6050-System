namespace Mpu6050Host.Core.Analysis;

/// <summary>模态置信准则（MAC）：比较两阶振型向量的相关性，值域 [0,1]。</summary>
public static class Mac
{
    /// <summary>MAC(a,b) = (a·b)² / ((a·a)(b·b))，实振型。</summary>
    public static double Compute(double[] a, double[] b)
    {
        double num = 0, da = 0, db = 0;
        for (int i = 0; i < a.Length; i++)
        {
            num += a[i] * b[i];
            da += a[i] * a[i];
            db += b[i] * b[i];
        }
        double den = da * db;
        if (den <= 0) return 0;
        return num * num / den;
    }

    /// <summary>计算一组振型两两之间的 MAC 矩阵。</summary>
    public static double[,] Matrix(double[][] modes)
    {
        int n = modes.Length;
        var mac = new double[n, n];
        for (int i = 0; i < n; i++)
            for (int j = 0; j < n; j++)
                mac[i, j] = Compute(modes[i], modes[j]);
        return mac;
    }
}
