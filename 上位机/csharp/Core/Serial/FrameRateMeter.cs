using System;

namespace Mpu6050Host.Core.Serial;

/// <summary>
/// 帧率统计器：用一个固定长度的时间窗口滑动统计，窗口内的帧数就是每秒帧数（FPS）。
///
/// 为什么不在界面线程里用“帧数差 / 时间差”算 FPS：串口帧是在后台线程按 100Hz 到达的，
/// 而界面为了绘制只按 30Hz 取用。若在界面回调里算瞬时帧率，界面一卡、回调被攒成一批，
/// 时间差会小到 0.1ms，算出来就是几百上千 FPS，数字乱跳。放在收帧处按真实到达时间统计，
/// 结果与界面刷新快慢无关。
///
/// 本类不做线程同步，约定只在同一个线程（串口读线程）里使用。
/// </summary>
public sealed class FrameRateMeter
{
    private readonly double[] _times;
    private readonly double _windowSeconds;
    private int _start;
    private int _count;

    public FrameRateMeter(int capacity = 1024, double windowSeconds = 1.0)
    {
        if (capacity <= 0) throw new ArgumentOutOfRangeException(nameof(capacity));
        if (windowSeconds <= 0) throw new ArgumentOutOfRangeException(nameof(windowSeconds));
        _times = new double[capacity];
        _windowSeconds = windowSeconds;
    }

    /// <summary>清空统计（重新连接时调用）。</summary>
    public void Reset()
    {
        _start = 0;
        _count = 0;
    }

    /// <summary>记录一帧的到达时刻（单调递增的秒数，通常取 Stopwatch）。</summary>
    public void Add(double t)
    {
        if (_count == _times.Length)
        {
            // 窗口内帧数超过容量：覆盖最旧的一条（容量 1024 足够 1kHz × 1s）
            _times[_start] = t;
            _start = (_start + 1) % _times.Length;
            return;
        }

        _times[(_start + _count) % _times.Length] = t;
        _count++;
    }

    /// <summary>当前 FPS：最近 <c>windowSeconds</c> 秒内收到的帧数。</summary>
    public double GetFps(double now)
    {
        double cutoff = now - _windowSeconds;
        while (_count > 0 && _times[_start] <= cutoff)
        {
            _start = (_start + 1) % _times.Length;
            _count--;
        }
        return _count;
    }
}
