using Mpu6050Host.Core.Protocol;

namespace Mpu6050Host.Core.Fusion;

/// <summary>融合后的一帧数据（9 通道，供 GUI 显示与记录）。</summary>
public record struct FrameData
{
    public double AxMg, AyMg, AzMg;
    public double Pitch, Roll, Yaw;
    public double GxDps, GyDps, GzDps;
    public bool HasGyro;
}

/// <summary>陀螺零偏校准：累积前 N 帧计算均值偏置（原始 LSB 域）。</summary>
public sealed class GyroCalibrator
{
    private readonly int _nSamples;
    private readonly List<double[]> _buf = new();
    private readonly double[] _offset = new double[3];
    public bool Done { get; private set; }

    public GyroCalibrator(int nSamples = 100) => _nSamples = nSamples;

    public bool Push(double[] gyroRaw)
    {
        if (Done) return true;
        _buf.Add(new[] { gyroRaw[0], gyroRaw[1], gyroRaw[2] });
        if (_buf.Count >= _nSamples)
        {
            for (int i = 0; i < 3; i++)
            {
                double sum = 0;
                foreach (var s in _buf) sum += s[i];
                _offset[i] = sum / _buf.Count;
            }
            Done = true;
            return true;
        }
        return false;
    }

    public double[] Apply(double[] gyroRaw) => new[]
    {
        gyroRaw[0] - _offset[0],
        gyroRaw[1] - _offset[1],
        gyroRaw[2] - _offset[2],
    };

    public void Reset()
    {
        _buf.Clear();
        Array.Clear(_offset);
        Done = false;
    }
}

/// <summary>加速度偏置校准：累积前 N 帧计算偏置，Z 轴期望 +1g。</summary>
public sealed class AccelCalibrator
{
    private readonly int _nSamples;
    private readonly List<double[]> _buf = new();
    private readonly double[] _bias = new double[3];
    public bool Done { get; private set; }

    public AccelCalibrator(int nSamples = 100) => _nSamples = nSamples;

    public bool Push(double[] accelRaw)
    {
        if (Done) return true;
        _buf.Add(new[] { accelRaw[0], accelRaw[1], accelRaw[2] });
        if (_buf.Count >= _nSamples)
        {
            for (int i = 0; i < 3; i++)
            {
                double sum = 0;
                foreach (var s in _buf) sum += s[i];
                _bias[i] = sum / _buf.Count;
            }
            _bias[2] -= ProtocolConstants.AccelLsbPerG; // Z 期望 +1g
            Done = true;
            return true;
        }
        return false;
    }

    public double[] Apply(double[] accelLsb) => new[]
    {
        accelLsb[0] - _bias[0],
        accelLsb[1] - _bias[1],
        accelLsb[2] - _bias[2],
    };

    public void Reset()
    {
        _buf.Clear();
        Array.Clear(_bias);
        Done = false;
    }
}

/// <summary>陀螺死区滤波（原始 LSB 域）。</summary>
public sealed class GyroDeadZone
{
    private readonly double _thresholdLsb;

    public GyroDeadZone(double thresholdDps = 0.1)
        => _thresholdLsb = thresholdDps * ProtocolConstants.GyroLsbPerDps;

    public double[] Apply(double[] gyroLsb) => new[]
    {
        Math.Abs(gyroLsb[0]) > _thresholdLsb ? gyroLsb[0] : 0,
        Math.Abs(gyroLsb[1]) > _thresholdLsb ? gyroLsb[1] : 0,
        Math.Abs(gyroLsb[2]) > _thresholdLsb ? gyroLsb[2] : 0,
    };
}

/// <summary>加速度 EMA 低通。</summary>
public sealed class AccelEma
{
    private readonly double _alpha;
    private double[]? _s;

    public AccelEma(double alpha = 0.4) => _alpha = alpha;

    public double[] Apply(double[] accelLsb)
    {
        if (_s is null)
        {
            _s = (double[])accelLsb.Clone();
        }
        else
        {
            for (int i = 0; i < 3; i++)
                _s[i] += _alpha * (accelLsb[i] - _s[i]);
        }
        return _s;
    }

    public void Reset() => _s = null;
}

/// <summary>Madgwick AHRS 姿态融合（移植自 sensor_fusion.c / fusion.py）。</summary>
public sealed class MadgwickAhrs
{
    private const double Kp = 8.0;
    private const double Ki = 0.005;

    private double _q0 = 1.0, _q1, _q2, _q3;
    private double _ix, _iy, _iz;

    public (double Roll, double Pitch, double Yaw) Update(double[] accelLsb, double[] gyroLsb, double dt)
    {
        double ax = accelLsb[0] / ProtocolConstants.AccelLsbPerG;
        double ay = accelLsb[1] / ProtocolConstants.AccelLsbPerG;
        double az = accelLsb[2] / ProtocolConstants.AccelLsbPerG;
        double gx = gyroLsb[0] / ProtocolConstants.GyroLsbPerDps * ProtocolConstants.DegToRad;
        double gy = gyroLsb[1] / ProtocolConstants.GyroLsbPerDps * ProtocolConstants.DegToRad;
        double gz = gyroLsb[2] / ProtocolConstants.GyroLsbPerDps * ProtocolConstants.DegToRad;

        double norm = Math.Sqrt(ax * ax + ay * ay + az * az);
        if (norm < 1e-6)
            return GetEuler();
        double recip = 1.0 / norm;
        ax *= recip; ay *= recip; az *= recip;

        double q0 = _q0, q1 = _q1, q2 = _q2, q3 = _q3;

        // 估计重力方向
        double halfvx = q1 * q3 - q0 * q2;
        double halfvy = q0 * q1 + q2 * q3;
        double halfvz = q0 * q0 - 0.5 + q3 * q3;

        // 误差（叉积）
        double halfex = ay * halfvz - az * halfvy;
        double halfey = az * halfvx - ax * halfvz;
        double halfez = ax * halfvy - ay * halfvx;

        // 积分误差
        _ix += Ki * halfex * dt;
        _iy += Ki * halfey * dt;
        _iz += Ki * halfez * dt;
        gx += _ix; gy += _iy; gz += _iz;

        // 比例反馈
        gx += Kp * halfex;
        gy += Kp * halfey;
        gz += Kp * halfez;

        // 一阶龙格库塔
        gx *= 0.5 * dt; gy *= 0.5 * dt; gz *= 0.5 * dt;
        double qa = q0, qb = q1, qc = q2;
        q0 += -qb * gx - qc * gy - q3 * gz;
        q1 += qa * gx + qc * gz - q3 * gy;
        q2 += qa * gy - qb * gz + q3 * gx;
        q3 += qa * gz + qb * gy - qc * gx;

        // 归一化
        norm = Math.Sqrt(q0 * q0 + q1 * q1 + q2 * q2 + q3 * q3);
        if (norm > 1e-6)
        {
            recip = 1.0 / norm;
            _q0 = q0 * recip; _q1 = q1 * recip; _q2 = q2 * recip; _q3 = q3 * recip;
        }

        return GetEuler();
    }

    public (double Roll, double Pitch, double Yaw) GetEuler()
        => FrameParser.QuaternionToEuler(_q0, _q1, _q2, _q3);

    public void Reset()
    {
        _q0 = 1.0; _q1 = 0; _q2 = 0; _q3 = 0;
        _ix = _iy = _iz = 0;
    }
}

/// <summary>完整融合流水线：校准 → 死区 → EMA → Madgwick。</summary>
public sealed class FusionPipeline
{
    private readonly GyroCalibrator _gyroCalib = new();
    private readonly AccelCalibrator _accelCalib = new();
    private readonly GyroDeadZone _gyroDz = new();
    private readonly AccelEma _accelEma = new();
    private readonly MadgwickAhrs _madgwick = new();

    private long _lastTickMs;
    private bool _initialized;

    public bool Calibrated => _gyroCalib.Done && _accelCalib.Done;

    public FrameData Process(short[] accelRaw, short[] gyroRaw, long timestampMs)
    {
        double[] accel = { accelRaw[0], accelRaw[1], accelRaw[2] };
        double[] gyro = { gyroRaw[0], gyroRaw[1], gyroRaw[2] };

        double axMg = accel[0] * ProtocolConstants.AccelToMg;
        double ayMg = accel[1] * ProtocolConstants.AccelToMg;
        double azMg = accel[2] * ProtocolConstants.AccelToMg;

        // 校准阶段：累积样本，返回零角度但不中断数据流
        bool gyroCalibrating = !_gyroCalib.Push(gyro);
        bool accelCalibrating = !_accelCalib.Push(accel);
        if (gyroCalibrating || accelCalibrating)
        {
            return new FrameData
            {
                AxMg = axMg, AyMg = ayMg, AzMg = azMg,
                GxDps = gyro[0] / ProtocolConstants.GyroLsbPerDps,
                GyDps = gyro[1] / ProtocolConstants.GyroLsbPerDps,
                GzDps = gyro[2] / ProtocolConstants.GyroLsbPerDps,
                HasGyro = true,
            };
        }

        double[] gyroCalib = _gyroCalib.Apply(gyro);
        double[] accelBias = _accelCalib.Apply(accel);
        double[] gyroDz = _gyroDz.Apply(gyroCalib);
        double[] accelFiltered = _accelEma.Apply(accelBias);

        // DT 计算
        double dt;
        if (!_initialized)
        {
            _lastTickMs = timestampMs;
            _initialized = true;
            dt = 0.01;
        }
        else
        {
            dt = (timestampMs - _lastTickMs) / 1000.0;
            if (dt <= 0.0 || dt > 0.1) dt = 0.01;
            _lastTickMs = timestampMs;
        }

        _madgwick.Update(accelFiltered, gyroDz, dt);
        var (roll, pitch, yaw) = _madgwick.GetEuler();

        return new FrameData
        {
            AxMg = axMg, AyMg = ayMg, AzMg = azMg,
            Pitch = pitch, Roll = roll, Yaw = yaw,
            GxDps = gyroDz[0] / ProtocolConstants.GyroLsbPerDps,
            GyDps = gyroDz[1] / ProtocolConstants.GyroLsbPerDps,
            GzDps = gyroDz[2] / ProtocolConstants.GyroLsbPerDps,
            HasGyro = true,
        };
    }

    public void Reset()
    {
        _gyroCalib.Reset();
        _accelCalib.Reset();
        _accelEma.Reset();
        _madgwick.Reset();
        _lastTickMs = 0;
        _initialized = false;
    }
}
