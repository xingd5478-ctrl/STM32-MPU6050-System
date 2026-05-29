"""
上位机传感器融合模块

移植自 firmware sensor_fusion.c (Madgwick AHRS)，所有算法处理移至 PC 端。
包括：陀螺零偏校准、加速度偏置、死区滤波、EMA 低通、Madgwick 姿态融合。
"""

import numpy as np

# ========== 常量 ==========
ACCEL_LSB_PER_G = 16384.0
GYRO_LSB_PER_DPS = 131.0  # ±250dps 量程 (FS=0)
DEG_TO_RAD = 0.01745329252
RAD_TO_DEG = 57.29577951
Kp = 8.0  # 收敛速度
Ki = 0.005
GYRO_DZ_DPS = 0.1  # 死区 (°/s)
ACCEL_EMA_ALPHA = 0.4


def _normalize(v):
    """向量归一化"""
    norm = np.linalg.norm(v)
    if norm < 1e-6:
        return v
    return v / norm


class GyroCalibrator:
    """陀螺零偏校准：累积前 N 帧计算均值偏置 (原始 LSB 域)"""

    def __init__(self, n_samples=100):
        self.n_samples = n_samples
        self.buffer = []
        self.offset = np.zeros(3, dtype=np.float64)
        self.done = False

    def push(self, gyro_raw):
        """输入原始陀螺值 (3,)，返回 True 表示校准完成"""
        if self.done:
            return True
        self.buffer.append(gyro_raw.astype(np.float64))
        if len(self.buffer) >= self.n_samples:
            self.offset = np.mean(self.buffer, axis=0)
            self.done = True
            # 以 dps 显示方便阅读
            offset_dps = self.offset / GYRO_LSB_PER_DPS
            print(f"[CALIB] Gyro offset (raw) = {self.offset.astype(int)}  "
                  f"≈ ({offset_dps[0]:.2f}, {offset_dps[1]:.2f}, {offset_dps[2]:.2f}) dps")
            return True
        return False

    def apply(self, gyro_raw):
        """应用零偏补偿 (输入输出均在原始 LSB 域)"""
        return gyro_raw - self.offset

    def reset(self):
        self.buffer.clear()
        self.offset.fill(0)
        self.done = False


class AccelCalibrator:
    """加速度偏置校准：累积前 N 帧计算偏置 (原始 LSB 域)"""

    def __init__(self, n_samples=100):
        self.n_samples = n_samples
        self.buffer = []
        self.bias = np.zeros(3, dtype=np.float64)
        self.done = False

    def push(self, accel_raw):
        if self.done:
            return True
        self.buffer.append(accel_raw.astype(np.float64))
        if len(self.buffer) >= self.n_samples:
            mean = np.mean(self.buffer, axis=0)
            self.bias = mean.copy()
            self.bias[2] -= ACCEL_LSB_PER_G  # Z 期望 +1g
            self.done = True
            print(f"[CALIB] Accel bias (raw): ({int(self.bias[0])}, {int(self.bias[1])}, {int(self.bias[2])})")
            return True
        return False

    def apply(self, accel_lsb):
        """应用偏置补偿 (输入输出均在原始 LSB 域)"""
        return accel_lsb - self.bias

    def reset(self):
        self.buffer.clear()
        self.bias.fill(0)
        self.done = False


class GyroDeadZone:
    """陀螺死区滤波 (原始 LSB 域)"""

    def __init__(self, threshold_dps=GYRO_DZ_DPS, lsb_per_dps=GYRO_LSB_PER_DPS):
        self.threshold_lsb = int(threshold_dps * lsb_per_dps)

    def apply(self, gyro_lsb):
        """死区: 极小角速度置零"""
        return np.where(np.abs(gyro_lsb) > self.threshold_lsb, gyro_lsb, 0)


class AccelEMA:
    """加速度 EMA 低通"""

    def __init__(self, alpha=ACCEL_EMA_ALPHA):
        self.alpha = alpha
        self.s = None

    def apply(self, accel_lsb):
        if self.s is None:
            self.s = accel_lsb.astype(np.float64)
        else:
            self.s += self.alpha * (accel_lsb - self.s)
        return self.s

    def reset(self):
        self.s = None


class MadgwickAHRS:
    """Madgwick 姿态融合 (移植自 sensor_fusion.c)"""

    def __init__(self, kp=Kp, ki=Ki):
        self.q = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float64)
        self.integral = np.zeros(3, dtype=np.float64)
        self.Kp = kp
        self.Ki = ki

    def update(self, accel_lsb, gyro_lsb, dt):
        """
        更新姿态

        Parameters
        ----------
        accel_lsb : ndarray (3,)
            加速度原始值 (LSB)
        gyro_lsb : ndarray (3,)
            陀螺原始值 (LSB)
        dt : float
            采样间隔 (秒)

        Returns
        -------
        q : ndarray (4,)
            更新后的四元数
        """
        # 转换为物理单位
        ax = float(accel_lsb[0]) / ACCEL_LSB_PER_G
        ay = float(accel_lsb[1]) / ACCEL_LSB_PER_G
        az = float(accel_lsb[2]) / ACCEL_LSB_PER_G
        gx = float(gyro_lsb[0]) / GYRO_LSB_PER_DPS * DEG_TO_RAD
        gy = float(gyro_lsb[1]) / GYRO_LSB_PER_DPS * DEG_TO_RAD
        gz = float(gyro_lsb[2]) / GYRO_LSB_PER_DPS * DEG_TO_RAD

        # 加速度归一化
        accel_norm = np.sqrt(ax * ax + ay * ay + az * az)
        if accel_norm < 1e-6:
            return self._output()
        recip = 1.0 / accel_norm
        ax *= recip
        ay *= recip
        az *= recip

        q0, q1, q2, q3 = self.q

        # 估计重力方向 (从当前四元数)
        halfvx = q1 * q3 - q0 * q2
        halfvy = q0 * q1 + q2 * q3
        halfvz = q0 * q0 - 0.5 + q3 * q3

        # 误差 (叉积)
        halfex = ay * halfvz - az * halfvy
        halfey = az * halfvx - ax * halfvz
        halfez = ax * halfvy - ay * halfvx

        # 积分误差
        if self.Ki > 0.0:
            self.integral[0] += self.Ki * halfex * dt
            self.integral[1] += self.Ki * halfey * dt
            self.integral[2] += self.Ki * halfez * dt
            gx += self.integral[0]
            gy += self.integral[1]
            gz += self.integral[2]
        else:
            self.integral.fill(0)

        # 比例反馈
        gx += self.Kp * halfex
        gy += self.Kp * halfey
        gz += self.Kp * halfez

        # 一阶龙格库塔
        gx *= 0.5 * dt
        gy *= 0.5 * dt
        gz *= 0.5 * dt
        qa, qb, qc = q0, q1, q2
        q0 += (-qb * gx - qc * gy - q3 * gz)
        q1 += (qa * gx + qc * gz - q3 * gy)
        q2 += (qa * gy - qb * gz + q3 * gx)
        q3 += (qa * gz + qb * gy - qc * gx)

        # 归一化
        norm = np.sqrt(q0 * q0 + q1 * q1 + q2 * q2 + q3 * q3)
        if norm > 1e-6:
            recip = 1.0 / norm
            self.q = np.array([q0 * recip, q1 * recip, q2 * recip, q3 * recip])

        return self._output()

    def _output(self):
        return self.q.copy()

    def get_euler(self):
        """从当前四元数计算欧拉角 (度)"""
        q0, q1, q2, q3 = self.q
        roll = np.arctan2(2.0 * (q0 * q1 + q2 * q3),
                          1.0 - 2.0 * (q1 * q1 + q2 * q2)) * RAD_TO_DEG
        pitch = np.arcsin(2.0 * (q0 * q2 - q3 * q1)) * RAD_TO_DEG
        yaw = np.arctan2(2.0 * (q0 * q3 + q1 * q2),
                         1.0 - 2.0 * (q2 * q2 + q3 * q3)) * RAD_TO_DEG
        return roll, pitch, yaw

    def reset(self):
        self.q = np.array([1.0, 0.0, 0.0, 0.0])
        self.integral.fill(0)


class FusionPipeline:
    """完整的融合流水线：校准 → 滤波 → 姿态融合

    支持两种模式:
      - raw_only=False (默认): 执行完整校准+滤波+Madgwick 融合
      - raw_only=True:       直通模式, 仅做单位转换, 用于 Alllan 方差等需要原始数据的实验
    """

    def __init__(self, raw_only=False):
        self.raw_only = raw_only
        self.gyro_calib = GyroCalibrator()
        self.accel_calib = AccelCalibrator()
        self.gyro_dz = GyroDeadZone()
        self.accel_ema = AccelEMA()
        self.madgwick = MadgwickAHRS()
        self.last_tick = 0
        self.initialized = False

    def process(self, accel_raw, gyro_raw, timestamp_ms):
        """
        处理一帧原始数据

        Parameters
        ----------
        accel_raw : ndarray (3,)
            加速度原始值 (int16)
        gyro_raw : ndarray (3,)
            陀螺原始值 (int16)
        timestamp_ms : int
            时间戳 (ms, 使用 PC 时间)

        Returns
        -------
        dict with keys:
            q, roll, pitch, yaw      — 姿态 (raw_only=True 时 q=[1,0,0,0], 角度=0)
            accel_mg                  — 加速度 (mg)
            gyro_dps                  — 角速度 (°/s, 已校准+死区)
            accel_raw, gyro_raw       — 原始 LSB 值 (未处理)
            gyro_raw_dps              — 原始 dps 值 (仅单位转换, 无校准)
            calibrated                 — bool, 是否已完成校准
        """
        # 单位转换 (原始 LSB → 物理单位)
        ax_mg = accel_raw.astype(np.float64) / ACCEL_LSB_PER_G * 1000.0

        if self.raw_only:
            # ═══ 直通模式: 仅做单位转换, 不执行任何校准/滤波/融合 ═══
            gx_dps = gyro_raw.astype(np.float64) / GYRO_LSB_PER_DPS
            return {
                'q': np.array([1.0, 0.0, 0.0, 0.0]),
                'roll': 0.0, 'pitch': 0.0, 'yaw': 0.0,
                'accel_mg': ax_mg,
                'gyro_dps': gx_dps,
                'accel_raw': accel_raw.copy(),
                'gyro_raw': gyro_raw.copy(),
                'gyro_raw_dps': gx_dps.copy(),
                'calibrated': True,
            }

        # ═══ 正常模式: 执行完整校准+滤波+融合 ═══

        # 校准阶段: 累积样本
        gyro_calibrating = not self.gyro_calib.push(gyro_raw)
        accel_calibrating = not self.accel_calib.push(accel_raw)
        if gyro_calibrating or accel_calibrating:
            # 校准中，返回零角度但不中断数据流
            return {
                'q': np.array([1.0, 0.0, 0.0, 0.0]),
                'roll': 0.0, 'pitch': 0.0, 'yaw': 0.0,
                'accel_mg': ax_mg,
                'gyro_dps': gyro_raw.astype(np.float64) / GYRO_LSB_PER_DPS,
                'accel_raw': accel_raw.copy(),
                'gyro_raw': gyro_raw.copy(),
                'gyro_raw_dps': gyro_raw.astype(np.float64) / GYRO_LSB_PER_DPS,
                'calibrated': False,
            }

        # ── 应用零偏补偿 (原始 LSB 域) ──
        gyro_calib = self.gyro_calib.apply(gyro_raw)   # 校准后陀螺 (raw LSB)
        accel_bias = self.accel_calib.apply(accel_raw)  # 校准后加速度 (raw LSB)

        # ── 陀螺死区 (原始 LSB 域) ──
        gyro_dz = self.gyro_dz.apply(gyro_calib)        # 死区在已校准数据上

        # ── 加速度 EMA 低通 (原始 LSB 域) ──
        accel_filtered = self.accel_ema.apply(accel_bias)

        # ── DT 计算 ──
        if not self.initialized:
            self.last_tick = timestamp_ms
            self.initialized = True
            dt = 0.01
        else:
            dt = (timestamp_ms - self.last_tick) / 1000.0
            if dt <= 0.0 or dt > 0.1:
                dt = 0.01
            self.last_tick = timestamp_ms

        # ── 姿态融合 (Madgwick 接收原始 LSB, 内部做单位转换) ──
        q = self.madgwick.update(accel_filtered, gyro_dz, dt)
        roll, pitch, yaw = self.madgwick.get_euler()

        # ── 输出单位转换 ──
        gx_dps = gyro_dz.astype(np.float64) / GYRO_LSB_PER_DPS

        return {
            'q': q,
            'roll': roll,
            'pitch': pitch,
            'yaw': yaw,
            'accel_mg': ax_mg,
            'gyro_dps': gx_dps,
            'accel_raw': accel_raw.copy(),
            'gyro_raw': gyro_raw.copy(),
            'gyro_raw_dps': gyro_raw.astype(np.float64) / GYRO_LSB_PER_DPS,
            'calibrated': True,
        }

    def reset(self):
        self.gyro_calib.reset()
        self.accel_calib.reset()
        self.gyro_dz = GyroDeadZone()
        self.accel_ema.reset()
        self.madgwick.reset()
        self.last_tick = 0
        self.initialized = False
