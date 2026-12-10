"""数据源：串口 / 文件回放 / 合成信号 —— 三种都产出「原始字节流」，
交给同一个 FrameParser 解析，保证仿真链路和真实链路走完全相同的代码路径。
"""

from __future__ import annotations

import math
import random
import time

from .protocol import (
    ACCEL_LSB_PER_G,
    GYRO_LSB_PER_DPS,
    encode_badd,
)


class SourceBase:
    """所有数据源统一接口：poll() 返回自上次调用以来可读的字节（可能为空）。"""

    name = "base"

    def open(self) -> None:
        pass

    def poll(self) -> bytes:
        return b""

    def close(self) -> None:
        pass


class SerialSource(SourceBase):
    """真实串口。依赖 pyserial（ROS2 桌面版默认自带）。"""

    name = "serial"

    def __init__(self, port: str, baud: int = 460800, read_size: int = 256) -> None:
        self.port = port
        self.baud = baud
        self.read_size = read_size
        self._ser = None

    def open(self) -> None:
        try:
            import serial  # type: ignore
        except ImportError as exc:  # pragma: no cover - 取决于运行环境
            raise RuntimeError(
                "缺少 pyserial，请执行: sudo apt install python3-serial  或  pip install pyserial"
            ) from exc
        self._ser = serial.Serial(self.port, self.baud, timeout=0)
        self._ser.reset_input_buffer()

    def poll(self) -> bytes:
        if self._ser is None:
            return b""
        waiting = self._ser.in_waiting
        if waiting <= 0:
            return b""
        return self._ser.read(min(waiting, self.read_size))

    def close(self) -> None:
        if self._ser is not None:
            try:
                self._ser.close()
            finally:
                self._ser = None


class ReplaySource(SourceBase):
    """回放 .bin 原始字节文件（imu_node 的 record 模式产出的格式）。

    按 speed 倍速投放：每秒 40 字节/帧 × 100 帧 = 4000 B/s。
    """

    name = "replay"

    def __init__(self, path: str, speed: float = 1.0, bytes_per_second: float = 4000.0) -> None:
        self.path = path
        self.speed = max(1e-3, speed)
        self.bytes_per_second = bytes_per_second
        self._data = b""
        self._pos = 0
        self._t0 = 0.0
        self._loop = True

    def open(self) -> None:
        with open(self.path, "rb") as fh:
            self._data = fh.read()
        if not self._data:
            raise RuntimeError(f"回放文件为空: {self.path}")
        self._pos = 0
        self._t0 = time.monotonic()

    def poll(self) -> bytes:
        if not self._data:
            return b""
        elapsed = time.monotonic() - self._t0
        allowed = int(elapsed * self.bytes_per_second * self.speed)
        if allowed <= self._pos:
            return b""
        end = min(allowed, len(self._data))
        chunk = self._data[self._pos:end]
        self._pos = end
        if self._pos >= len(self._data):
            # 循环回放，方便录制演示视频
            if self._loop:
                self._pos = 0
                self._t0 = time.monotonic()
            else:
                self.close()
        return chunk

    def close(self) -> None:
        self._data = b""


class SyntheticSource(SourceBase):
    """合成运动：绕 z 轴慢转 + 俯仰/横滚正弦摆动，100 Hz 输出 0xBADD 帧。

    没有硬件也能把整条链路（解析 → Imu → EKF → RViz）跑通并录屏。
    """

    name = "synthetic"

    def __init__(self, rate_hz: float = 100.0, noise: float = 1.0, seed: int = 0,
                 gyro_bias_dps: float = 0.3) -> None:
        self.rate_hz = rate_hz
        self.noise = noise
        # 真实 MEMS 陀螺都有零偏；没有它，纯陀螺积分的偏航不会漂，
        # 「raw 漂、mag 锚」的对照就演不出来。
        self.gyro_bias_dps = gyro_bias_dps
        self._rng = random.Random(seed)
        self._seq = 0
        self._t = 0.0
        self._t0 = 0.0
        self._next_t = 0.0

    def open(self) -> None:
        self._t0 = time.monotonic()
        self._next_t = self._t0
        self._t = 0.0

    def poll(self) -> bytes:
        if self._t0 == 0.0:
            self.open()
        now = time.monotonic()
        period = 1.0 / self.rate_hz
        out = bytearray()
        # 一次最多补 10 帧，防止系统卡顿后爆量
        for _ in range(10):
            if now < self._next_t:
                break
            out += self._make_frame(self._t)
            # 时间必须单调递增：用 seq/rate 会在 256 帧后绕回，姿态被重置
            self._t += period
            self._seq = (self._seq + 1) & 0xFF
            self._next_t += period
        if now - self._next_t > 1.0:      # 落后太多就重新对齐
            self._next_t = now
        return bytes(out)

    def _make_frame(self, t: float) -> bytes:
        # 真实姿态（度）
        pitch_deg = 10.0 * math.sin(0.6 * t)
        roll_deg = 6.0 * math.sin(0.9 * t + 0.7)
        yaw_true = 45.0 * math.sin(0.08 * t)

        # 数值微分得到角速度
        dt = 1e-3
        pitch2 = 10.0 * math.sin(0.6 * (t + dt))
        roll2 = 6.0 * math.sin(0.9 * (t + dt) + 0.7)
        yaw2 = 45.0 * math.sin(0.08 * (t + dt))
        gx_dps = (roll2 - roll_deg) / dt
        gy_dps = (pitch2 - pitch_deg) / dt
        gz_dps = (yaw2 - yaw_true) / dt

        # 重力在机体系的投影（单位 g）: 比力 = R^T · [0,0,1]
        # 与 kinematics.tilt_from_accel 的正演一致
        r = math.radians(roll_deg)
        p = math.radians(pitch_deg)
        ax_g = -math.sin(p)
        ay_g = math.sin(r) * math.cos(p)
        az_g = math.cos(r) * math.cos(p)

        n = self.noise
        ax = int(round((ax_g + self._rng.gauss(0, 0.002 * n)) * ACCEL_LSB_PER_G))
        ay = int(round((ay_g + self._rng.gauss(0, 0.002 * n)) * ACCEL_LSB_PER_G))
        az = int(round((az_g + self._rng.gauss(0, 0.002 * n)) * ACCEL_LSB_PER_G))
        gx = int(round((gx_dps + self._rng.gauss(0, 0.1 * n)) * GYRO_LSB_PER_DPS))
        gy = int(round((gy_dps + self._rng.gauss(0, 0.1 * n)) * GYRO_LSB_PER_DPS))
        gz = int(round((gz_dps + self.gyro_bias_dps + self._rng.gauss(0, 0.1 * n))
                       * GYRO_LSB_PER_DPS))

        # 模拟 MCU 端卡尔曼：偏航收敛到真值，带一点滞后与噪声
        yaw_kf = yaw_true + 0.8 * math.sin(0.5 * t) + self._rng.gauss(0, 0.15)
        gyro_yaw = yaw_true + 3.0 * math.sin(0.02 * t)      # 纯积分的缓慢漂移

        return encode_badd(
            seq=self._seq,
            current_yaw_d10=int(round(yaw_kf * 10)),
            target_yaw_d10=0,
            motor_left=0,
            motor_right=0,
            ax=ax, ay=ay, az=az,
            gx=gx, gy=gy, gz=gz,
            emergency_stop=0,
            heading_mode=1,
            last_cmd_id=0,
            jitter_x10=int(abs(self._rng.gauss(120, 20))),
            missed_cycles=0,
            gyro_yaw_d10=int(round(gyro_yaw * 10)),
            mag_heading_d10=int(round((yaw_true + self._rng.gauss(0, 1.2)) * 10)),
            kf_gain_x1000=int(abs(200 + 60 * math.sin(0.3 * t))),
            kf_updated=1,
            q_mult_x10=int(10 + 4 * math.sin(0.4 * t)),
        )

    def close(self) -> None:
        self._t0 = 0.0


def make_source(kind: str, **kwargs) -> SourceBase:
    """工厂：source 参数 → 数据源实例。"""
    kind = (kind or "synthetic").lower()
    if kind == "serial":
        return SerialSource(kwargs.get("port", "/dev/ttyUSB0"),
                            int(kwargs.get("baud", 460800)))
    if kind == "replay":
        return ReplaySource(kwargs["path"], float(kwargs.get("speed", 1.0)))
    if kind == "synthetic":
        return SyntheticSource(float(kwargs.get("rate", 100.0)),
                               float(kwargs.get("noise", 1.0)))
    raise ValueError(f"未知数据源: {kind}（可选 serial / replay / synthetic）")
