using System.Text;
using Mpu6050Host.Core.Protocol;

namespace Mpu6050Host.Tests;

public class ProtocolTests
{
    [Fact]
    public void Crc16_KnownVector_MatchesCcitFalse()
    {
        // CRC-16/CCITT-FALSE (poly 0x1021, init 0xFFFF, 无反射, 无异或) 的权威校验值
        var data = Encoding.ASCII.GetBytes("123456789");
        ushort crc = Crc16.Compute(data, 0, data.Length);
        Assert.Equal((ushort)0x29B1, crc);
    }

    [Fact]
    public void ParseRaw6Axis_RoundTrip_ReturnsValues()
    {
        var frame = BuildRawFrame(seq: 0x1234, ax: -100, ay: 200, az: -300, gx: 10, gy: -20, gz: 30);
        var parsed = FrameParser.ParseRaw6Axis(frame);

        Assert.NotNull(parsed);
        var f = parsed!.Value;
        Assert.Equal(0x1234, f.Seq);
        Assert.Equal((short)-100, f.Ax);
        Assert.Equal((short)200, f.Ay);
        Assert.Equal((short)-300, f.Az);
        Assert.Equal((short)10, f.Gx);
        Assert.Equal((short)-20, f.Gy);
        Assert.Equal((short)30, f.Gz);
    }

    [Fact]
    public void ParseRaw6Axis_CorruptedCrc_ReturnsNull()
    {
        var frame = BuildRawFrame(0, 1, 2, 3, 4, 5, 6);
        frame[^1] ^= 0xFF; // 翻转 CRC 高位字节
        Assert.Null(FrameParser.ParseRaw6Axis(frame));
    }

    [Fact]
    public void ParseRaw6Axis_WrongHeader_ReturnsNull()
    {
        var frame = BuildRawFrame(0, 1, 2, 3, 4, 5, 6);
        frame[0] = 0xAA; frame[1] = 0x55; // 改成四元数帧头
        Assert.Null(FrameParser.ParseRaw6Axis(frame));
    }

    [Fact]
    public void QuaternionToEuler_Identity_ReturnsZero()
    {
        var (roll, pitch, yaw) = FrameParser.QuaternionToEuler(1, 0, 0, 0);
        Assert.Equal(0.0, roll, 6);
        Assert.Equal(0.0, pitch, 6);
        Assert.Equal(0.0, yaw, 6);
    }

    [Fact]
    public void ScaleConversions_AreCorrect()
    {
        Assert.Equal(1000.0, FrameParser.AccelToMg(16384), 6);
        Assert.Equal(1.0, FrameParser.GyroToDps(131), 6);
    }

    private static byte[] BuildRawFrame(int seq, short ax, short ay, short az, short gx, short gy, short gz)
    {
        var f = new byte[ProtocolConstants.RawFrameSize];
        f[0] = 0xAA;
        f[1] = 0xDD;
        f[2] = ProtocolConstants.RawPayloadLen;
        f[3] = (byte)(seq & 0xFF);
        f[4] = (byte)((seq >> 8) & 0x7F);
        f[5] = 0;
        WriteInt16Le(f, 6, ax);
        WriteInt16Le(f, 8, ay);
        WriteInt16Le(f, 10, az);
        WriteInt16Le(f, 12, gx);
        WriteInt16Le(f, 14, gy);
        WriteInt16Le(f, 16, gz);
        ushort crc = Crc16.Compute(f, 0, ProtocolConstants.RawPayloadLen);
        f[18] = (byte)(crc & 0xFF);
        f[19] = (byte)(crc >> 8);
        return f;
    }

    private static void WriteInt16Le(byte[] b, int i, short v)
    {
        b[i] = (byte)(v & 0xFF);
        b[i + 1] = (byte)((v >> 8) & 0xFF);
    }
}
