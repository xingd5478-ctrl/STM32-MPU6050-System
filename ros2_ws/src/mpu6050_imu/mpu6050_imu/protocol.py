"""MPU6050 STM32 固件通信协议 —— 纯标准库实现，不依赖 ROS。

帧类型（全部小端 LE）:

1) 0xBADD  40B  遥测帧 —— **固件 Task_Comm 实际发送的帧**，本节点的主力解析目标
   off  len  field
    0    2   0xBA 0xDD
    2    1   seq
    3    2   current_yaw   int16  deg*10   (MCU 卡尔曼输出)
    5    2   target_yaw    int16  deg*10
    7    2   motor_left    int16
    9    2   motor_right   int16
   11    2   ax  int16
   13    2   ay  int16
   15    2   az  int16
   17    2   gx  int16
   19    2   gy  int16
   21    2   gz  int16
   23    1   emergency_stop
   24    1   heading_mode
   25    1   last_cmd_id
   26    2   jitter_us*10  uint16
   28    1   missed_cycles uint8
   29    1   version (0x01)
   30    2   gyro_yaw      int16 deg*10  (纯陀螺积分)
   32    2   mag_heading   int16 deg*10  (磁力计航向)
   34    2   kf_gain       uint16 (*1000)
   36    1   kf_updated
   37    1   q_mult*10
   38    2   CRC16 over [0:38]

2) 0xAA55  30B  四元数 + 加速度（旧协议 / Protocol_SendQuatAndAccel）
   0-1 AA 55 | 2 len=24 | 3-4 seq | 5 extra | 6-21 q0..q3 f32 | 22-27 accel i16 | 28-29 CRC

3) 0xAADD  20B  原始六轴（旧协议 / Protocol_SendRaw）
   0-1 AA DD | 2 len=18 | 3-4 seq | 5 extra | 6-11 accel i16 | 12-17 gyro i16 | 18-19 CRC

CRC: CRC16-CCITT, poly=0x1021, init=0xFFFF, 结果小端存放。
"""

from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Tuple

# ==================== 常量 ====================

ACCEL_LSB_PER_G = 16384.0     # ±2 g  → 16384 LSB/g
GYRO_LSB_PER_DPS = 131.0      # ±250 °/s → 131 LSB/(°/s)
GRAVITY = 9.80665             # m/s²

SYNC_BADD: Tuple[int, int] = (0xBA, 0xDD)
SYNC_QUAT: Tuple[int, int] = (0xAA, 0x55)
SYNC_RAW: Tuple[int, int] = (0xAA, 0xDD)

# sync 前缀 -> (帧长, CRC 覆盖字节数, 解析器名)
SYNC_TABLE = {
    SYNC_BADD: (40, 38, "badd"),
    SYNC_QUAT: (30, 28, "quat"),
    SYNC_RAW: (20, 18, "raw"),
}


def crc16_ccitt(data: bytes, init: int = 0xFFFF) -> int:
    """CRC16-CCITT (poly=0x1021, init=0xFFFF)，与固件 data_protocol.c 完全一致。"""
    crc = init
    for byte in data:
        crc ^= (byte << 8) & 0xFFFF
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


# ==================== 帧数据类 ====================


@dataclass
class BaddFrame:
    """40 字节 0xBADD 遥测帧。"""

    seq: int
    current_yaw_d10: int
    target_yaw_d10: int
    motor_left: int
    motor_right: int
    ax: int
    ay: int
    az: int
    gx: int
    gy: int
    gz: int
    emergency_stop: int
    heading_mode: int
    last_cmd_id: int
    jitter_x10: int
    missed_cycles: int
    version: int
    gyro_yaw_d10: int
    mag_heading_d10: int
    kf_gain_x1000: int
    kf_updated: int
    q_mult_x10: int

    # ---- 物理量 ----
    @property
    def accel_g(self) -> Tuple[float, float, float]:
        return (self.ax / ACCEL_LSB_PER_G,
                self.ay / ACCEL_LSB_PER_G,
                self.az / ACCEL_LSB_PER_G)

    @property
    def accel_mps2(self) -> Tuple[float, float, float]:
        ax, ay, az = self.accel_g
        return (ax * GRAVITY, ay * GRAVITY, az * GRAVITY)

    @property
    def gyro_dps(self) -> Tuple[float, float, float]:
        return (self.gx / GYRO_LSB_PER_DPS,
                self.gy / GYRO_LSB_PER_DPS,
                self.gz / GYRO_LSB_PER_DPS)

    @property
    def gyro_rps(self) -> Tuple[float, float, float]:
        k = math.pi / 180.0
        gx, gy, gz = self.gyro_dps
        return (gx * k, gy * k, gz * k)

    @property
    def yaw_deg(self) -> float:
        return self.current_yaw_d10 / 10.0

    @property
    def gyro_yaw_deg(self) -> float:
        return self.gyro_yaw_d10 / 10.0

    @property
    def mag_heading_deg(self) -> float:
        return self.mag_heading_d10 / 10.0

    @property
    def kf_gain(self) -> float:
        return self.kf_gain_x1000 / 1000.0

    @property
    def q_mult(self) -> float:
        return self.q_mult_x10 / 10.0

    @property
    def jitter_us(self) -> float:
        """历史字段名。**实际含义是采集任务耗时，不是抖动。**

        固件 app_tasks.c：`t_acq_meas = DWT_ToUS(...)` 包住整段采集任务
        （两颗传感器 @100 kHz I2C 约 2.4 ms），再 ×10 塞进帧的 [26:28]。
        恒定不抖是正常的——I2C 传输时间由时钟决定。
        """
        return self.jitter_x10 / 10.0

    @property
    def acq_time_us(self) -> float:
        """采集任务耗时（µs）。与 jitter_us 同源，保留正确命名的别名。"""
        return self.jitter_x10 / 10.0


@dataclass
class QuatAccelFrame:
    """30 字节 0xAA55 四元数 + 加速度帧（旧协议）。"""

    seq: int
    q: Tuple[float, float, float, float]
    ax: int
    ay: int
    az: int

    @property
    def accel_g(self) -> Tuple[float, float, float]:
        return (self.ax / ACCEL_LSB_PER_G,
                self.ay / ACCEL_LSB_PER_G,
                self.az / ACCEL_LSB_PER_G)


@dataclass
class Raw6AxisFrame:
    """20 字节 0xAADD 原始六轴帧（旧协议）。"""

    seq: int
    ax: int
    ay: int
    az: int
    gx: int
    gy: int
    gz: int

    @property
    def accel_g(self) -> Tuple[float, float, float]:
        return (self.ax / ACCEL_LSB_PER_G,
                self.ay / ACCEL_LSB_PER_G,
                self.az / ACCEL_LSB_PER_G)

    @property
    def gyro_dps(self) -> Tuple[float, float, float]:
        return (self.gx / GYRO_LSB_PER_DPS,
                self.gy / GYRO_LSB_PER_DPS,
                self.gz / GYRO_LSB_PER_DPS)


Frame = Tuple[str, object]  # ("badd" | "quat" | "raw", 对应数据类)


# ==================== 解码 ====================

def parse_badd(frame: bytes) -> Optional[BaddFrame]:
    """解析 40 字节 0xBADD 帧（不校验 CRC，校验由 FrameParser 负责）。"""
    if len(frame) < 40:
        return None

    def i16(off: int) -> int:
        return struct.unpack_from("<h", frame, off)[0]

    def u16(off: int) -> int:
        return struct.unpack_from("<H", frame, off)[0]

    return BaddFrame(
        seq=frame[2],
        current_yaw_d10=i16(3),
        target_yaw_d10=i16(5),
        motor_left=i16(7),
        motor_right=i16(9),
        ax=i16(11), ay=i16(13), az=i16(15),
        gx=i16(17), gy=i16(19), gz=i16(21),
        emergency_stop=frame[23],
        heading_mode=frame[24],
        last_cmd_id=frame[25],
        jitter_x10=u16(26),
        missed_cycles=frame[28],
        version=frame[29],
        gyro_yaw_d10=i16(30),
        mag_heading_d10=i16(32),
        kf_gain_x1000=u16(34),
        kf_updated=frame[36],
        q_mult_x10=frame[37],
    )


def parse_quat_accel(frame: bytes) -> Optional[QuatAccelFrame]:
    if len(frame) < 30:
        return None
    q0, q1, q2, q3 = struct.unpack_from("<4f", frame, 6)
    ax, ay, az = struct.unpack_from("<3h", frame, 22)
    seq = frame[3] | ((frame[4] & 0x7F) << 8)
    return QuatAccelFrame(seq=seq, q=(q0, q1, q2, q3), ax=ax, ay=ay, az=az)


def parse_raw6(frame: bytes) -> Optional[Raw6AxisFrame]:
    if len(frame) < 20:
        return None
    ax, ay, az = struct.unpack_from("<3h", frame, 6)
    gx, gy, gz = struct.unpack_from("<3h", frame, 12)
    seq = frame[3] | ((frame[4] & 0x7F) << 8)
    return Raw6AxisFrame(seq=seq, ax=ax, ay=ay, az=az, gx=gx, gy=gy, gz=gz)


_PARSERS = {"badd": parse_badd, "quat": parse_quat_accel, "raw": parse_raw6}


# ==================== 编码（合成数据 / 单元测试用） ====================


def encode_badd(
    *,
    seq: int = 0,
    current_yaw_d10: int = 0,
    target_yaw_d10: int = 0,
    motor_left: int = 0,
    motor_right: int = 0,
    ax: int = 0, ay: int = 0, az: int = 16384,
    gx: int = 0, gy: int = 0, gz: int = 0,
    emergency_stop: int = 0,
    heading_mode: int = 0,
    last_cmd_id: int = 0,
    jitter_x10: int = 0,
    missed_cycles: int = 0,
    gyro_yaw_d10: int = 0,
    mag_heading_d10: int = 0,
    kf_gain_x1000: int = 500,
    kf_updated: int = 1,
    q_mult_x10: int = 10,
) -> bytes:
    """按固件 Task_Comm 的布局编码一帧 40B 遥测（含正确 CRC），用于仿真与测试。"""
    buf = bytearray(40)
    buf[0] = 0xBA
    buf[1] = 0xDD
    buf[2] = seq & 0xFF
    struct.pack_into("<h", buf, 3, current_yaw_d10)
    struct.pack_into("<h", buf, 5, target_yaw_d10)
    struct.pack_into("<h", buf, 7, motor_left)
    struct.pack_into("<h", buf, 9, motor_right)
    struct.pack_into("<h", buf, 11, ax)
    struct.pack_into("<h", buf, 13, ay)
    struct.pack_into("<h", buf, 15, az)
    struct.pack_into("<h", buf, 17, gx)
    struct.pack_into("<h", buf, 19, gy)
    struct.pack_into("<h", buf, 21, gz)
    buf[23] = emergency_stop & 0xFF
    buf[24] = heading_mode & 0xFF
    buf[25] = last_cmd_id & 0xFF
    struct.pack_into("<H", buf, 26, jitter_x10)
    buf[28] = missed_cycles & 0xFF
    buf[29] = 0x01
    struct.pack_into("<h", buf, 30, gyro_yaw_d10)
    struct.pack_into("<h", buf, 32, mag_heading_d10)
    struct.pack_into("<H", buf, 34, kf_gain_x1000)
    buf[36] = kf_updated & 0xFF
    buf[37] = q_mult_x10 & 0xFF
    struct.pack_into("<H", buf, 38, crc16_ccitt(bytes(buf[:38])))
    return bytes(buf)


# ==================== 流式解析器 ====================


@dataclass
class ParserStats:
    frames: int = 0
    crc_errors: int = 0
    resyncs: int = 0
    dropped_bytes: int = 0
    unknown_frames: int = 0
    by_type: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "frames": self.frames,
            "crc_errors": self.crc_errors,
            "resyncs": self.resyncs,
            "dropped_bytes": self.dropped_bytes,
            "by_type": dict(self.by_type),
        }


class FrameParser:
    """增量式帧解析：把串口字节流切成帧。

    对半包、粘包、CRC 错、帧头错位都做处理；CRC 错时只丢 1 字节重新找同步，
    避免整段数据被丢弃。
    """

    def __init__(self, max_buffer: int = 4096) -> None:
        self._buf = bytearray()
        self._max_buffer = max_buffer
        self.stats = ParserStats()

    def reset(self) -> None:
        self._buf.clear()

    @property
    def buffered(self) -> int:
        return len(self._buf)

    #: 单次内部处理的切片大小。整文件回放（几百 KB）时按块喂，避免一次性把
    #: 缓冲撑爆 —— 早期版本直接 extend 全量数据，超过 max_buffer 的溢出保护会
    #: 把整块输入的前 99% 当垃圾丢掉，只解析出最后 4 KB（~1 s）。
    _CHUNK = 1024

    def feed(self, data: bytes) -> List[Frame]:
        out: List[Frame] = []
        if not data:
            return out

        # 按 _CHUNK 切片逐段解析：内存占用有界，且对大块输入（文件回放）正确
        for start in range(0, len(data), self._CHUNK):
            self._buf.extend(data[start:start + self._CHUNK])
            self._drain(out)

        # 病态输入兜底：正常路径走完 _drain 后残留一定 < 40 字节，这里几乎不会触发
        if len(self._buf) > self._max_buffer:
            overflow = len(self._buf) - self._max_buffer
            del self._buf[:overflow]
            self.stats.dropped_bytes += overflow
        return out

    def _drain(self, out: List[Frame]) -> None:
        """把缓冲里所有能凑成完整帧的数据取出来，追加到 out。"""
        while True:
            if len(self._buf) < 2:
                break

            sync = self._find_sync()
            if sync is None:
                # 没有帧头：只保留最后 1 字节（可能是 0xBA/0xAA 的前半）
                drop = len(self._buf) - 1
                self.stats.dropped_bytes += drop
                del self._buf[:drop]
                break
            if sync > 0:
                self.stats.dropped_bytes += sync
                self.stats.resyncs += 1
                del self._buf[:sync]
                if len(self._buf) < 2:
                    break

            head = (self._buf[0], self._buf[1])
            size, crc_len, kind = SYNC_TABLE[head]

            if len(self._buf) < size:
                break  # 半包，等更多数据

            candidate = bytes(self._buf[:size])
            calc = crc16_ccitt(candidate[:crc_len])
            stored = candidate[crc_len] | (candidate[crc_len + 1] << 8)
            if calc != stored:
                self.stats.crc_errors += 1
                del self._buf[:1]   # 只丢 1 字节，重新找同步
                continue

            parsed = _PARSERS[kind](candidate)
            del self._buf[:size]
            if parsed is None:
                self.stats.unknown_frames += 1
                continue

            self.stats.frames += 1
            self.stats.by_type[kind] = self.stats.by_type.get(kind, 0) + 1
            out.append((kind, parsed))

    def _find_sync(self) -> Optional[int]:
        """返回第一个可用帧头的下标；找不到返回 None。"""
        buf = self._buf
        n = len(buf)
        for i in range(n - 1):
            if (buf[i], buf[i + 1]) in SYNC_TABLE:
                return i
        return None


def iter_frames(chunks: Iterable[bytes]) -> Iterable[Frame]:
    """便捷：把字节块序列变成帧序列。"""
    parser = FrameParser()
    for chunk in chunks:
        for frame in parser.feed(chunk):
            yield frame
