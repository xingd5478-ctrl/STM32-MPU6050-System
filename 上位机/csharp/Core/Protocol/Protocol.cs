namespace Mpu6050Host.Core.Protocol;

/// <summary>串口协议常量（与 STM32 固件 / Python 版上位机保持一致）。</summary>
public static class ProtocolConstants
{
    // 帧类型 (uint16, big-endian)
    public const ushort FrameQuatAccel     = 0xAA55; // 30B 四元数+加速度帧
    public const ushort FrameRaw6Axis      = 0xAADD; // 20B 原始 6 轴帧
    public const ushort FrameBaddTelemetry = 0xBADD; // 40B 遥测帧（固件 Task_Comm 实际发送）

    // 帧尺寸
    public const int QuatFrameSize      = 30;
    public const int QuatPayloadLen     = 24;
    public const int RawFrameSize       = 20;
    public const int RawPayloadLen      = 18;   // CRC 覆盖的字节数 (header 6 + data 12)
    public const int BaddFrameSize      = 40;
    public const int BaddCrcLen         = 38;   // CRC 覆盖的字节数 (header 2 + seq 1 + 数据 35)

    // 数据转换比例
    public const double AccelLsbPerG   = 16384.0; // ±2g 量程
    public const double GyroLsbPerDps  = 131.0;   // ±250dps 量程 (FS=0)
    public const double AccelToMg      = 1000.0 / AccelLsbPerG;
    public const double DegToRad       = Math.PI / 180.0;
    public const double RadToDeg       = 180.0 / Math.PI;

    // 通信
    public const int    DefaultBaud    = 460800;
    public const byte   AckByte        = 0xA5;
}

/// <summary>CRC16-CCITT (poly=0x1021, init=0xFFFF)，与 Python 版 crc16() 完全一致。</summary>
public static class Crc16
{
    public static ushort Compute(byte[] data, int offset, int length)
    {
        ushort crc = 0xFFFF;
        int end = offset + length;
        for (int i = offset; i < end; i++)
        {
            crc ^= (ushort)(data[i] << 8);
            for (int b = 0; b < 8; b++)
            {
                if ((crc & 0x8000) != 0)
                    crc = (ushort)((crc << 1) ^ 0x1021);
                else
                    crc = (ushort)(crc << 1);
            }
        }
        return crc;
    }
}

/// <summary>原始 6 轴帧解析结果（0xAADD，20 字节）。</summary>
public readonly record struct Raw6AxisFrame(
    int Seq,
    short Ax, short Ay, short Az,
    short Gx, short Gy, short Gz);

/// <summary>四元数+加速度帧解析结果（0xAA55，30 字节）。</summary>
public readonly record struct QuatAccelFrame(
    int Seq,
    float Q0, float Q1, float Q2, float Q3,
    short Ax, short Ay, short Az);

/// <summary>0xBADD 遥测帧解析结果（40 字节）。当前只取序号与六轴，其余遥测字段未接入 UI。</summary>
public readonly record struct BaddTelemetryFrame(
    int Seq,
    short Ax, short Ay, short Az,
    short Gx, short Gy, short Gz);

public static class FrameParser
{
    /// <summary>从帧头判断帧类型。返回 None 表示不是已知帧头。</summary>
    public static FrameType DetectType(byte b0, byte b1)
    {
        ushort header = (ushort)((b0 << 8) | b1);
        return header switch
        {
            ProtocolConstants.FrameRaw6Axis      => FrameType.Raw6Axis,
            ProtocolConstants.FrameQuatAccel     => FrameType.QuatAccel,
            ProtocolConstants.FrameBaddTelemetry => FrameType.BaddTelemetry,
            _ => FrameType.None,
        };
    }

    /// <summary>解析 20 字节原始 6 轴帧。失败返回 null。</summary>
    public static Raw6AxisFrame? ParseRaw6Axis(byte[] frame)
    {
        if (frame.Length < ProtocolConstants.RawFrameSize) return null;
        if (DetectType(frame[0], frame[1]) != FrameType.Raw6Axis) return null;
        if (frame[2] != ProtocolConstants.RawPayloadLen) return null;
        if (!VerifyCrc(frame, ProtocolConstants.RawPayloadLen)) return null;

        int seq = frame[3] | ((frame[4] & 0x7F) << 8);

        short ax = ReadInt16Le(frame, 6);
        short ay = ReadInt16Le(frame, 8);
        short az = ReadInt16Le(frame, 10);
        short gx = ReadInt16Le(frame, 12);
        short gy = ReadInt16Le(frame, 14);
        short gz = ReadInt16Le(frame, 16);

        return new Raw6AxisFrame(seq, ax, ay, az, gx, gy, gz);
    }

    /// <summary>解析 30 字节四元数+加速度帧。失败返回 null。</summary>
    public static QuatAccelFrame? ParseQuatAccel(byte[] frame)
    {
        if (frame.Length < ProtocolConstants.QuatFrameSize) return null;
        if (DetectType(frame[0], frame[1]) != FrameType.QuatAccel) return null;
        if (frame[2] != ProtocolConstants.QuatPayloadLen) return null;
        if (!VerifyCrc(frame, 28)) return null;

        int seq = frame[3] | ((frame[4] & 0x7F) << 8);

        float q0 = ReadFloatLe(frame, 6);
        float q1 = ReadFloatLe(frame, 10);
        float q2 = ReadFloatLe(frame, 14);
        float q3 = ReadFloatLe(frame, 18);
        short ax = ReadInt16Le(frame, 22);
        short ay = ReadInt16Le(frame, 24);
        short az = ReadInt16Le(frame, 26);

        return new QuatAccelFrame(seq, q0, q1, q2, q3, ax, ay, az);
    }

    /// <summary>解析 40 字节 0xBADD 遥测帧（帧头 BA DD，CRC16 over 0..37）。失败返回 null。</summary>
    /// <remarks>
    /// 固件 app_tasks.c Task_Comm 的实际布局（本机只取六轴与序号）：
    ///   [2] seq(1B)          [3] yaw*10        [5] target_yaw*10
    ///   [7] motor_left       [9] motor_right
    ///   [11] ax  [13] ay  [15] az  [17] gx  [19] gy  [21] gz
    ///   [23] 急停  [24] heading_mode  [25] last_cmd_id  [26] jitter*10
    ///   [28] missed_cycles   [29] ver=0x01   [30-37] 扩展 KF/磁力计字段  [38-39] CRC16
    /// </remarks>
    public static BaddTelemetryFrame? ParseBaddTelemetry(byte[] frame)
    {
        if (frame.Length < ProtocolConstants.BaddFrameSize) return null;
        if (DetectType(frame[0], frame[1]) != FrameType.BaddTelemetry) return null;
        if (!VerifyCrc(frame, ProtocolConstants.BaddCrcLen)) return null;

        int seq = frame[2];

        short ax = ReadInt16Le(frame, 11);
        short ay = ReadInt16Le(frame, 13);
        short az = ReadInt16Le(frame, 15);
        short gx = ReadInt16Le(frame, 17);
        short gy = ReadInt16Le(frame, 19);
        short gz = ReadInt16Le(frame, 21);

        return new BaddTelemetryFrame(seq, ax, ay, az, gx, gy, gz);
    }

    /// <summary>四元数 → 欧拉角（度）。与 Python 版 quaternion_to_euler / Madgwick.get_euler 一致。</summary>
    public static (double Roll, double Pitch, double Yaw) QuaternionToEuler(
        double q0, double q1, double q2, double q3)
    {
        double roll = Math.Atan2(2.0 * (q0 * q1 + q2 * q3), 1.0 - 2.0 * (q1 * q1 + q2 * q2)) * ProtocolConstants.RadToDeg;
        double pitch = Math.Asin(2.0 * (q0 * q2 - q3 * q1)) * ProtocolConstants.RadToDeg;
        double yaw = Math.Atan2(2.0 * (q0 * q3 + q1 * q2), 1.0 - 2.0 * (q2 * q2 + q3 * q3)) * ProtocolConstants.RadToDeg;
        return (roll, pitch, yaw);
    }

    public static double AccelToMg(short raw) => raw * ProtocolConstants.AccelToMg;
    public static double GyroToDps(short raw) => raw / ProtocolConstants.GyroLsbPerDps;

    private static bool VerifyCrc(byte[] frame, int crcLen)
    {
        ushort calc = Crc16.Compute(frame, 0, crcLen);
        ushort stored = (ushort)(frame[crcLen] | (frame[crcLen + 1] << 8));
        return calc == stored;
    }

    private static short ReadInt16Le(byte[] b, int i) => (short)(b[i] | (b[i + 1] << 8));

    private static float ReadFloatLe(byte[] b, int i) => BitConverter.ToSingle(b, i);
}

public enum FrameType
{
    None,
    Raw6Axis,
    QuatAccel,
    BaddTelemetry,
}
