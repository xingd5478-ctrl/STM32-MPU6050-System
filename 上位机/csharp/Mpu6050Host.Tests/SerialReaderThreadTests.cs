using Mpu6050Host.Core.Fusion;
using Mpu6050Host.Core.Protocol;
using Mpu6050Host.Core.Serial;

namespace Mpu6050Host.Tests;

/// <summary>串口解析路径测试：用假串口流注入合成帧，验证无需真实硬件即可测解析逻辑。</summary>
public class SerialReaderThreadTests
{
    private sealed class FakeSerialStream : ISerialStream
    {
        private readonly Queue<byte> _rx = new();
        public List<byte> Written { get; } = new();
        public bool IsOpen { get; private set; }

        public void Open() => IsOpen = true;
        public void Close() => IsOpen = false;
        public void Dispose() => Close();

        public void Feed(byte[] bytes)
        {
            lock (_rx)
            {
                foreach (var b in bytes) _rx.Enqueue(b);
            }
        }

        public int Read(byte[] buffer, int offset, int count)
        {
            lock (_rx)
            {
                if (_rx.Count == 0) throw new TimeoutException();
                int n = 0;
                while (_rx.Count > 0 && n < count)
                {
                    buffer[offset + n] = _rx.Dequeue();
                    n++;
                }
                return n;
            }
        }

        public void Write(byte[] buffer, int offset, int count)
        {
            for (int i = 0; i < count; i++) Written.Add(buffer[offset + i]);
        }
    }

    [Fact]
    public void ParsesQuatFrame_FromFakeStream()
    {
        var fake = new FakeSerialStream();
        var thread = new SerialReaderThread((name, baud) => fake);
        FrameData? received = null;
        var evt = new ManualResetEventSlim(false);
        thread.FrameReady += (fd, _) => { received = fd; evt.Set(); };

        thread.Start("COM1", 460800);
        Thread.Sleep(50); // 等后台线程把串口打开，确保 ACK 能回写
        fake.Feed(BuildQuatFrame(seq: 0x42, q0: 1, q1: 0, q2: 0, q3: 0, ax: 100, ay: 200, az: 300));

        Assert.True(evt.Wait(TimeSpan.FromSeconds(3)), "未收到 FrameReady 事件");
        Assert.NotNull(received);
        // 恒等四元数 → 欧拉角近似 0
        Assert.Equal(0.0, received!.Value.Pitch, 2);
        Assert.Equal(0.0, received.Value.Roll, 2);
        Assert.Equal(0.0, received.Value.Yaw, 2);
        // ACK 回传
        Assert.Contains(ProtocolConstants.AckByte, fake.Written);

        thread.Stop();
    }

    [Fact]
    public void EveryFrameRaisesEvent_NoGuiThrottle()
    {
        // 界面以前把 FrameReady 限流到 30Hz，导致 100Hz 的数据只有 30 帧/秒进缓冲，
        // 帧率和 FFT 频率轴都不对。这里锁住“每帧都要上报”这一行为。
        var fake = new FakeSerialStream();
        var thread = new SerialReaderThread((name, baud) => fake);
        int count = 0;
        var got3 = new ManualResetEventSlim(false);
        thread.FrameReady += (_, _) =>
        {
            if (Interlocked.Increment(ref count) >= 3) got3.Set();
        };

        thread.Start("COM1", 460800);
        Thread.Sleep(50);
        for (int seq = 0; seq < 3; seq++)
            fake.Feed(BuildQuatFrame(seq, q0: 1, q1: 0, q2: 0, q3: 0, ax: 100, ay: 200, az: 300));

        Assert.True(got3.Wait(TimeSpan.FromSeconds(3)), $"3 帧应触发 3 次 FrameReady，实际 {count}");
        Assert.True(count >= 3);

        thread.Stop();
    }

    [Fact]
    public void ParsesBaddTelemetryFrame_FromFakeStream()
    {
        var fake = new FakeSerialStream();
        var thread = new SerialReaderThread((name, baud) => fake);
        FrameData? received = null;
        SerialStatus status = default;
        var evt = new ManualResetEventSlim(false);
        thread.FrameReady += (fd, st) => { received = fd; status = st; evt.Set(); };

        thread.Start("COM1", 460800);
        Thread.Sleep(50);
        fake.Feed(BuildBaddFrame(seq: 7, ax: 16384, ay: 0, az: 0, gx: 131, gy: 0, gz: 0));

        Assert.True(evt.Wait(TimeSpan.FromSeconds(3)), "未收到 FrameReady 事件（0xBADD 帧未被识别）");
        Assert.NotNull(received);
        Assert.True(received!.Value.HasGyro);
        Assert.Equal(1000.0, received.Value.AxMg, 3);   // 16384 LSB = 1 g
        Assert.Equal(1, status.FrameCount);
        Assert.Equal(7, status.Seq);

        thread.Stop();
    }

    private static byte[] BuildBaddFrame(int seq, short ax, short ay, short az,
        short gx, short gy, short gz)
    {
        var f = new byte[ProtocolConstants.BaddFrameSize];
        f[0] = 0xBA;
        f[1] = 0xDD;
        f[2] = (byte)seq;
        WriteInt16Le(f, 11, ax);
        WriteInt16Le(f, 13, ay);
        WriteInt16Le(f, 15, az);
        WriteInt16Le(f, 17, gx);
        WriteInt16Le(f, 19, gy);
        WriteInt16Le(f, 21, gz);
        ushort crc = Crc16.Compute(f, 0, ProtocolConstants.BaddCrcLen);
        f[38] = (byte)(crc & 0xFF);
        f[39] = (byte)(crc >> 8);
        return f;
    }

    private static byte[] BuildQuatFrame(int seq, float q0, float q1, float q2, float q3,
        short ax, short ay, short az)
    {
        var f = new byte[ProtocolConstants.QuatFrameSize];
        f[0] = 0xAA;
        f[1] = 0x55;
        f[2] = ProtocolConstants.QuatPayloadLen;
        f[3] = (byte)(seq & 0xFF);
        f[4] = (byte)((seq >> 8) & 0x7F);
        f[5] = 0;
        BitConverter.GetBytes(q0).CopyTo(f, 6);
        BitConverter.GetBytes(q1).CopyTo(f, 10);
        BitConverter.GetBytes(q2).CopyTo(f, 14);
        BitConverter.GetBytes(q3).CopyTo(f, 18);
        WriteInt16Le(f, 22, ax);
        WriteInt16Le(f, 24, ay);
        WriteInt16Le(f, 26, az);
        ushort crc = Crc16.Compute(f, 0, 28);
        f[28] = (byte)(crc & 0xFF);
        f[29] = (byte)(crc >> 8);
        return f;
    }

    private static void WriteInt16Le(byte[] b, int i, short v)
    {
        b[i] = (byte)(v & 0xFF);
        b[i + 1] = (byte)((v >> 8) & 0xFF);
    }
}
