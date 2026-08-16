namespace Mpu6050Host.Core;

/// <summary>
/// 多通道循环缓冲区。9 通道布局: [AX, AY, AZ, Pitch, Roll, Yaw, GX, GY, GZ]。
/// </summary>
public sealed class DataBuffer
{
    public const int ChannelCount = 9;
    public const int DefaultCapacity = 6000; // 60s × 100fps

    private readonly int _capacity;
    private readonly double[,] _data;
    private readonly double[] _timestamps;
    private int _index;
    private bool _isFull;

    public int TotalCount { get; private set; }
    public bool IsFull => _isFull;

    public DataBuffer(int capacity = DefaultCapacity)
    {
        _capacity = capacity;
        _data = new double[ChannelCount, capacity];
        _timestamps = new double[capacity];
    }

    public void Push(ReadOnlySpan<double> values, double t)
    {
        for (int ch = 0; ch < ChannelCount; ch++)
            _data[ch, _index] = values[ch];
        _timestamps[_index] = t;
        _index++;
        TotalCount++;
        if (_index >= _capacity)
        {
            _index = 0;
            _isFull = true;
        }
    }

    /// <summary>按时间顺序获取单通道数据。</summary>
    public (double[] T, double[] V) GetChannel(int ch)
    {
        int n = _isFull ? _capacity : _index;
        var t = new double[n];
        var v = new double[n];
        for (int i = 0; i < n; i++)
        {
            int src = (_isFull ? _index : 0) + i;
            if (src >= _capacity) src -= _capacity;
            t[i] = _timestamps[src];
            v[i] = _data[ch, src];
        }
        return (t, v);
    }

    /// <summary>按时间顺序获取全部通道数据（返回 data[channel][i]）。</summary>
    public (double[] T, double[][] Data) GetAll()
    {
        int n = _isFull ? _capacity : _index;
        var t = new double[n];
        var data = new double[ChannelCount][];
        for (int ch = 0; ch < ChannelCount; ch++) data[ch] = new double[n];

        for (int i = 0; i < n; i++)
        {
            int src = (_isFull ? _index : 0) + i;
            if (src >= _capacity) src -= _capacity;
            t[i] = _timestamps[src];
            for (int ch = 0; ch < ChannelCount; ch++)
                data[ch][i] = _data[ch, src];
        }
        return (t, data);
    }

    /// <summary>按时间顺序获取最近 count 个采样点（count 超过总数时返回全部）。</summary>
    public (double[] T, double[][] Data) GetRecent(int count)
    {
        int n = _isFull ? _capacity : _index;
        if (count > n) count = n;
        int start = n - count;

        var t = new double[count];
        var data = new double[ChannelCount][];
        for (int ch = 0; ch < ChannelCount; ch++) data[ch] = new double[count];

        for (int i = 0; i < count; i++)
        {
            int src = (_isFull ? _index : 0) + start + i;
            if (src >= _capacity) src -= _capacity;
            t[i] = _timestamps[src];
            for (int ch = 0; ch < ChannelCount; ch++)
                data[ch][i] = _data[ch, src];
        }
        return (t, data);
    }

    public void Clear()
    {
        Array.Clear(_data);
        Array.Clear(_timestamps);
        _index = 0;
        _isFull = false;
        TotalCount = 0;
    }
}
