namespace Mpu6050Host.Core.Filters;

/// <summary>滤波器抽象基类。每个通道拥有独立实例。</summary>
public abstract class BaseFilter
{
    public abstract double Filter(double x);
    public abstract void Reset();
}

/// <summary>关闭滤波 —— 直通。</summary>
public sealed class NoFilter : BaseFilter
{
    public override double Filter(double x) => x;
    public override void Reset() { }
}

/// <summary>移动平均滤波。</summary>
public sealed class MovingAverageFilter : BaseFilter
{
    private readonly Queue<double> _buf = new();
    private double _sum;
    private int _window;

    public MovingAverageFilter(int window = 10) => _window = Math.Max(1, window);

    public override double Filter(double x)
    {
        _buf.Enqueue(x);
        _sum += x;
        while (_buf.Count > _window)
            _sum -= _buf.Dequeue();
        return _sum / _buf.Count;
    }

    public void SetWindow(int window)
    {
        _window = Math.Max(1, window);
        while (_buf.Count > _window)
            _sum -= _buf.Dequeue();
    }

    public override void Reset() { _buf.Clear(); _sum = 0; }
}

/// <summary>巴特沃斯低通滤波（2 阶 IIR，转置直接 II 型，与 scipy lfilter 行为一致）。</summary>
public sealed class ButterworthFilter : BaseFilter
{
    private double _b0, _b1, _b2, _a1, _a2;
    private double _z1, _z2;

    public ButterworthFilter(double cutoffHz = 5.0, double fs = 100.0)
    {
        Design(cutoffHz, fs);
    }

    private void Design(double cutoffHz, double fs)
    {
        // 双线性变换 + 预畸变：ω = tan(π·fc/fs)
        double w = Math.Tan(Math.PI * cutoffHz / fs);
        double den = 1.0 + Math.Sqrt(2.0) * w + w * w;
        _b0 = w * w / den;
        _b1 = 2.0 * w * w / den;
        _b2 = w * w / den;
        _a1 = 2.0 * (w * w - 1.0) / den;
        _a2 = (1.0 - Math.Sqrt(2.0) * w + w * w) / den;
        _z1 = _z2 = 0.0;
    }

    public override double Filter(double x)
    {
        double y = _b0 * x + _z1;
        _z1 = _b1 * x - _a1 * y + _z2;
        _z2 = _b2 * x - _a2 * y;
        return y;
    }

    public void SetCutoff(double cutoffHz, double fs = 100.0) => Design(cutoffHz, fs);

    public override void Reset() => _z1 = _z2 = 0.0;
}

/// <summary>中值滤波（对脉冲噪声鲁棒）。</summary>
public sealed class MedianFilter : BaseFilter
{
    private readonly List<double> _buf = new();
    private int _window;

    public MedianFilter(int window = 7) => _window = Math.Max(1, window);

    public override double Filter(double x)
    {
        _buf.Add(x);
        while (_buf.Count > _window)
            _buf.RemoveAt(0);
        var sorted = new List<double>(_buf);
        sorted.Sort();
        int n = sorted.Count;
        int mid = n / 2;
        return (n % 2 == 1) ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2.0;
    }

    public void SetWindow(int window)
    {
        _window = Math.Max(1, window);
        while (_buf.Count > _window)
            _buf.RemoveAt(0);
    }

    public override void Reset() => _buf.Clear();
}

/// <summary>指数加权移动平均（一阶低通，α 越大响应越快）。</summary>
public sealed class ExponentialFilter : BaseFilter
{
    private double _alpha;
    private double? _last;

    public ExponentialFilter(double alpha = 0.3) => _alpha = alpha;

    public override double Filter(double x)
    {
        _last = _last is null ? x : _alpha * x + (1.0 - _alpha) * _last.Value;
        return _last.Value;
    }

    public void SetAlpha(double alpha) => _alpha = alpha;

    public override void Reset() => _last = null;
}

/// <summary>互补滤波（一阶递推）。</summary>
public sealed class ComplementaryFilter : BaseFilter
{
    private double _alpha;
    private double _angle;

    public ComplementaryFilter(double alpha = 0.98) => _alpha = alpha;

    public override double Filter(double x)
    {
        _angle = _alpha * _angle + (1.0 - _alpha) * x;
        return _angle;
    }

    public void SetAlpha(double alpha) => _alpha = alpha;

    public override void Reset() => _angle = 0.0;
}

/// <summary>一维定常卡尔曼滤波（2 状态：角度 + 偏置）。</summary>
public sealed class KalmanFilter : BaseFilter
{
    private const double Dt = 0.01; // 100Hz

    private double _q;
    private double _r;
    private double _x;  // 角度
    private double _b;  // 偏置
    private double _p00 = 1.0, _p01, _p10, _p11 = 1.0;

    public KalmanFilter(double q = 0.001, double r = 0.5)
    {
        _q = q; _r = r;
    }

    public override double Filter(double x)
    {
        // Predict
        _p00 += Dt * (Dt * _p11 - _p01 - _p10 + _q);
        _p01 -= Dt * _p11;
        _p10 -= Dt * _p11;
        _p11 += _q * Dt;

        // Update
        double y = x - _x;
        double s = _p00 + _r;
        double k0 = _p00 / s;
        double k1 = _p10 / s;

        _x += k0 * y;
        _b += k1 * y;

        double p00 = _p00, p01 = _p01;
        _p00 -= k0 * p00;
        _p01 -= k0 * p01;
        _p10 -= k1 * p00;
        _p11 -= k1 * p01;

        return _x;
    }

    public void SetQ(double q) => _q = q;

    public override void Reset()
    {
        _x = 0; _b = 0;
        _p00 = 1.0; _p01 = 0; _p10 = 0; _p11 = 1.0;
    }
}

/// <summary>自适应卡尔曼滤波 —— 根据运动强度动态调整 Q。</summary>
public sealed class AdaptiveKalmanFilter : BaseFilter
{
    private const double Dt = 0.01;

    private readonly double _qAngle = 0.001;
    private readonly double _qBias = 0.003;
    private readonly double _rMeasure = 0.5;
    private readonly int _motionWindow = 20;
    private readonly double _motionThreshold = 0.5;
    private double _scaleMax;

    private double _x, _b;
    private double _p00 = 1.0, _p01, _p10, _p11 = 1.0;
    private readonly Queue<double> _motionBuf = new();

    public AdaptiveKalmanFilter(double scaleMax = 10.0) => _scaleMax = scaleMax;

    private double MotionScale()
    {
        if (_motionBuf.Count < _motionWindow) return 1.0;
        double mean = 0, meanSq = 0;
        foreach (double v in _motionBuf) { mean += v; meanSq += v * v; }
        int n = _motionBuf.Count;
        mean /= n; meanSq /= n;
        double variance = meanSq - mean * mean;
        if (variance <= _motionThreshold) return 1.0;
        double ratio = Math.Min(1.0, (variance - _motionThreshold) / _motionThreshold);
        return 1.0 + (_scaleMax - 1.0) * ratio;
    }

    public override double Filter(double x)
    {
        _motionBuf.Enqueue(x);
        while (_motionBuf.Count > _motionWindow) _motionBuf.Dequeue();

        double scale = MotionScale();
        double q = _qAngle * scale;

        // Predict
        _p00 += Dt * (Dt * _p11 - _p01 - _p10 + q);
        _p01 -= Dt * _p11;
        _p10 -= Dt * _p11;
        _p11 += _qBias * Dt;

        // Update
        double y = x - _x;
        double s = _p00 + _rMeasure;
        double k0 = _p00 / s;
        double k1 = _p10 / s;

        _x += k0 * y;
        _b += k1 * y;

        double p00 = _p00, p01 = _p01;
        _p00 -= k0 * p00;
        _p01 -= k0 * p01;
        _p10 -= k1 * p00;
        _p11 -= k1 * p01;

        return _x;
    }

    public void SetScaleMax(double scaleMax) => _scaleMax = scaleMax;

    public override void Reset()
    {
        _x = 0; _b = 0;
        _p00 = 1.0; _p01 = 0; _p10 = 0; _p11 = 1.0;
        _motionBuf.Clear();
    }
}

/// <summary>滤波器注册表（名称顺序与 Python 版 FILTER_TYPES 一致）。</summary>
public static class FilterRegistry
{
    public static readonly string[] Names =
    {
        "关闭", "移动平均", "巴特沃斯低通", "中值滤波",
        "指数加权平均", "互补滤波", "自适应卡尔曼", "卡尔曼滤波",
    };

    public static BaseFilter Create(string name) => name switch
    {
        "移动平均" => new MovingAverageFilter(10),
        "巴特沃斯低通" => new ButterworthFilter(5.0),
        "中值滤波" => new MedianFilter(7),
        "指数加权平均" => new ExponentialFilter(0.3),
        "互补滤波" => new ComplementaryFilter(0.98),
        "卡尔曼滤波" => new KalmanFilter(0.001, 0.5),
        "自适应卡尔曼" => new AdaptiveKalmanFilter(10.0),
        _ => new NoFilter(),
    };
}

/// <summary>多通道滤波器管理器（每通道独立实例）。</summary>
public sealed class FilterManager
{
    private BaseFilter[] _filters;

    public string FilterName { get; private set; }
    public IReadOnlyList<BaseFilter> Filters => _filters;

    public FilterManager(string filterName, int channelCount)
    {
        FilterName = filterName;
        _filters = new BaseFilter[channelCount];
        for (int i = 0; i < channelCount; i++)
            _filters[i] = FilterRegistry.Create(filterName);
    }

    public double Apply(int channel, double x) => _filters[channel].Filter(x);

    public void ResetAll()
    {
        foreach (var f in _filters) f.Reset();
    }

    public void ChangeFilter(string filterName)
    {
        FilterName = filterName;
        for (int i = 0; i < _filters.Length; i++)
            _filters[i] = FilterRegistry.Create(filterName);
    }
}
