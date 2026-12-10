using System.Diagnostics;
using System.Text;
using Mpu6050Host.Core.Fusion;
using Mpu6050Host.Core.Logging;
using Mpu6050Host.Core.Protocol;

namespace Mpu6050Host.Core.Serial;

/// <summary>串口读取状态（用于 GUI 状态栏）。<paramref name="Fps"/> 为最近 1 秒实测帧率。</summary>
public readonly record struct SerialStatus(int FrameCount, int ErrorCount, int Dropped, int Seq, double Fps = 0);

/// <summary>
/// 串口后台读取线程。负责帧同步、融合、丢帧检测、ACK 回传、CLI 命令、数据记录，
/// 每收到一帧就发出 <see cref="FrameReady"/>（事件在后台线程触发，UI 需自行 marshal）。
///
/// 注意：这里**不再按 30Hz 节流**。以前 GUI 事件限流到 30Hz，导致送进 DataBuffer 的只有 30 帧/秒，
/// 而波形/频谱/导出都按 100Hz 采样率来算，频率轴会整体偏小；滤波器的截止频率也会跟着偏。
/// 现在每帧都交给界面（界面绘制仍是 30fps，状态栏文字按 10Hz 刷新，开销可以忽略）。
/// </summary>
public sealed class SerialReaderThread : IDisposable
{
    public event Action<FrameData, SerialStatus>? FrameReady;
    public event Action<string>? ErrorOccurred;
    public event Action<string>? CliResponse;

    private readonly object _writeLock = new();
    private readonly FusionPipeline _fusion = new();
    private readonly Stopwatch _stopwatch = new();
    private readonly FrameRateMeter _fps = new();
    private readonly List<byte> _cliLine = new();
    private readonly Func<string, int, ISerialStream> _portFactory;

    private ISerialStream? _port;
    private CancellationTokenSource? _cts;
    private Task? _task;

    private int _frameCount;
    private int _errorCount;
    private int _lastSeq = -1;
    private int _dropped;
    private double _recordStartTime;
    private int _readPos;

    public SerialReaderThread(Func<string, int, ISerialStream>? portFactory = null)
    {
        _portFactory = portFactory ?? ((name, baud) => new SerialPortStream(name, baud));
    }

    public bool IsRunning { get; private set; }
    public DataRecorder? Recorder { get; set; }

    public void Start(string portName, int baud)
    {
        Stop();
        _frameCount = 0;
        _errorCount = 0;
        _lastSeq = -1;
        _dropped = 0;
        _recordStartTime = 0;
        _readPos = 0;
        _cliLine.Clear();
        _fps.Reset();
        _fusion.Reset();
        _stopwatch.Restart();

        _cts = new CancellationTokenSource();
        var token = _cts.Token;
        _task = Task.Run(() => RunLoop(portName, baud, token), token);
    }

    public void Stop()
    {
        _cts?.Cancel();
        try { _task?.Wait(2000); } catch { /* 忽略取消/超时 */ }
        _task = null;
        _cts?.Dispose();
        _cts = null;
        IsRunning = false;
    }

    public void SendCommand(string cmd)
    {
        lock (_writeLock)
        {
            if (_port is null || !_port.IsOpen) return;
            try
            {
                byte[] data = Encoding.UTF8.GetBytes(cmd + "\r");
                _port.Write(data, 0, data.Length);
            }
            catch (Exception ex)
            {
                ErrorOccurred?.Invoke($"CLI 发送失败: {ex.Message}");
            }
        }
    }

    private void RunLoop(string portName, int baud, CancellationToken token)
    {
        var port = _portFactory(portName, baud);

        try
        {
            port.Open();
            FileLog.Info($"串口已打开 {portName} @ {baud}");
        }
        catch (Exception ex)
        {
            FileLog.Error($"无法打开串口 {portName}: {ex.Message}");
            ErrorOccurred?.Invoke($"无法打开串口: {ex.Message}");
            port.Dispose();
            return;
        }

        lock (_writeLock) { _port = port; }
        IsRunning = true;

        var buffer = new List<byte>(4096);
        var readBuf = new byte[4096];

        while (!token.IsCancellationRequested)
        {
            int n;
            try
            {
                n = port.Read(readBuf, 0, readBuf.Length);
            }
            catch (TimeoutException)
            {
                continue; // 无数据，继续循环
            }
            catch (Exception ex)
            {
                FileLog.Error($"串口读取错误: {ex.Message}");
                ErrorOccurred?.Invoke($"串口错误: {ex.Message}");
                break;
            }

            if (n <= 0) continue;

            buffer.AddRange(readBuf.AsSpan(0, n).ToArray());
            try
            {
                ProcessBuffer(buffer);
            }
            catch (Exception ex)
            {
                // 单帧解析/融合异常不致命：清空缓冲，跳过继续，避免一个坏帧中断整个采集
                FileLog.Error($"帧处理异常（已跳过并继续）: {ex.Message}");
                buffer.Clear();
                _readPos = 0;
            }
        }

        lock (_writeLock) { _port = null; }
        try { port.Close(); } catch { /* 忽略 */ }
        port.Dispose();
        IsRunning = false;
        FileLog.Info("串口已关闭");
    }

    private void ProcessBuffer(List<byte> buffer)
    {
        while (buffer.Count - _readPos >= 2)
        {
            int idx = _readPos;
            FrameType type = FrameParser.DetectType(buffer[idx], buffer[idx + 1]);

            if (type == FrameType.None)
            {
                // 非帧数据：收集 CLI 文本行
                byte c = buffer[idx];
                _readPos++;
                if ((c >= 32 && c < 127) || c == 13 || c == 10)
                {
                    if (c == 13 || c == 10)
                    {
                        if (_cliLine.Count > 0)
                        {
                            string line = Encoding.UTF8.GetString(_cliLine.ToArray());
                            _cliLine.Clear();
                            CliResponse?.Invoke(line);
                        }
                    }
                    else
                    {
                        _cliLine.Add(c);
                    }
                }
                continue;
            }

            int frameLen = type switch
            {
                FrameType.Raw6Axis      => ProtocolConstants.RawFrameSize,
                FrameType.BaddTelemetry => ProtocolConstants.BaddFrameSize,
                _                       => ProtocolConstants.QuatFrameSize,
            };
            if (buffer.Count - _readPos < frameLen) break;

            var frame = new byte[frameLen];
            buffer.CopyTo(_readPos, frame, 0, frameLen);
            _readPos += frameLen;

            switch (type)
            {
                case FrameType.QuatAccel:     HandleQuatFrame(frame); break;
                case FrameType.BaddTelemetry: HandleBaddFrame(frame); break;
                default:                      HandleRawFrame(frame); break;
            }
        }

        // 惰性压缩：已消费前缀过长时回收，避免 List 头部堆积（O(n) 从每帧摊薄到极低频）
        if (_readPos > 4096)
        {
            buffer.RemoveRange(0, _readPos);
            _readPos = 0;
        }
    }

    private void HandleQuatFrame(byte[] frame)
    {
        var qf = FrameParser.ParseQuatAccel(frame);
        if (qf is null)
        {
            _errorCount++;
            return;
        }
        var f = qf.Value;
        var (roll, pitch, yaw) = FrameParser.QuaternionToEuler(f.Q0, f.Q1, f.Q2, f.Q3);
        var fd = new FrameData
        {
            AxMg = FrameParser.AccelToMg(f.Ax),
            AyMg = FrameParser.AccelToMg(f.Ay),
            AzMg = FrameParser.AccelToMg(f.Az),
            Pitch = pitch,
            Roll = roll,
            Yaw = yaw,
            HasGyro = false,
        };
        HandleFrame(f.Seq, fd);
    }

    private void HandleRawFrame(byte[] frame)
    {
        var rf = FrameParser.ParseRaw6Axis(frame);
        if (rf is null)
        {
            _errorCount++;
            return;
        }
        var f = rf.Value;
        short[] accel = { f.Ax, f.Ay, f.Az };
        short[] gyro = { f.Gx, f.Gy, f.Gz };
        var fd = _fusion.Process(accel, gyro, _stopwatch.ElapsedMilliseconds);
        HandleFrame(f.Seq, fd);
    }

    private void HandleBaddFrame(byte[] frame)
    {
        var bf = FrameParser.ParseBaddTelemetry(frame);
        if (bf is null)
        {
            _errorCount++;
            return;
        }
        var f = bf.Value;
        short[] accel = { f.Ax, f.Ay, f.Az };
        short[] gyro = { f.Gx, f.Gy, f.Gz };
        var fd = _fusion.Process(accel, gyro, _stopwatch.ElapsedMilliseconds);
        // 遥测帧序号为 8 位（0..255 回绕），丢帧检测掩码相应取 0xFF
        HandleFrame(f.Seq, fd, seqMask: 0xFF);
    }

    private void HandleFrame(int seq, FrameData fd, int seqMask = 0x7FFF)
    {
        _frameCount++;
        double now = _stopwatch.Elapsed.TotalSeconds;
        _fps.Add(now);

        // 丢帧检测（按帧类型的序列号位宽回绕：标准帧 15-bit，遥测帧 8-bit）
        if (_lastSeq >= 0)
        {
            int expected = (_lastSeq + 1) & seqMask;
            if (seq != expected) _dropped++;
        }
        _lastSeq = seq;

        // ACK 回传
        lock (_writeLock)
        {
            try { _port?.Write(new[] { ProtocolConstants.AckByte }, 0, 1); }
            catch { /* 忽略 ACK 失败 */ }
        }

        // 数据记录（100Hz 全帧，与 GUI 节流无关）
        if (Recorder is { IsRecording: true })
        {
            if (_recordStartTime <= 0) _recordStartTime = now;
            double t = now - _recordStartTime;
            var raw9 = new double[]
            {
                fd.AxMg, fd.AyMg, fd.AzMg,
                fd.Pitch, fd.Roll, fd.Yaw,
                fd.GxDps, fd.GyDps, fd.GzDps,
            };
            Recorder.Write(t, seq, raw9, raw9);
        }

        // 每帧都交给界面：DataBuffer / 滤波器都按真实采样率工作，帧率也在这里实测
        FrameReady?.Invoke(fd, new SerialStatus(_frameCount, _errorCount, _dropped, seq, _fps.GetFps(now)));
    }

    public void Dispose() => Stop();
}
