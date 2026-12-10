"""MPU6050 通信协议层：CRC16、帧解析、ACK

支持三种帧：
- 0xBADD 40B 遥测帧 —— 固件 Task_Comm 当前实际发送（含偏航/磁航向/卡尔曼增益）
- 0xAA55 30B 四元数 + 加速度（旧协议）
- 0xAADD 20B 原始六轴（旧协议）
"""

import struct
import numpy as np
from config import (FRAME_QUAT_ACCEL, FRAME_RAW_6AXIS, FRAME_SIZE, FRAME_PAYLOAD_LEN,
                    FRAME_RAW_SIZE, FRAME_RAW_PAYLOAD_LEN, GYRO_SCALE,
                    FRAME_BADD_TELEMETRY, BADD_FRAME_SIZE, BADD_CRC_LEN)


def crc16(data: bytes) -> int:
    """CRC16-CCITT (poly=0x1021, init=0xFFFF)"""
    crc = 0xFFFF
    for byte in data:
        crc ^= (byte << 8) & 0xFFFF
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


def verify_crc(frame: bytes, crc_len: int | None = None) -> bool:
    """CRC 校验

    Parameters
    ----------
    frame : bytes
        完整帧
    crc_len : int or None
        CRC 覆盖的字节数。None 时使用默认值 28 (FRAME_QUAT_ACCEL 30B 帧)
    """
    if crc_len is None:
        crc_len = 28  # 默认用于 FRAME_QUAT_ACCEL
    if len(frame) < crc_len + 2:
        return False
    calc = crc16(frame[:crc_len])
    stored = struct.unpack('<H', frame[crc_len:crc_len + 2])[0]
    return calc == stored


def parse_frame(data: bytes) -> dict | None:
    """解析 30 字节帧 → 四元数 + 加速度

    Returns:
        dict with keys: seq, q (np.ndarray[4]), accel (np.ndarray[3])
        None if invalid frame
    """
    if len(data) < FRAME_SIZE:
        return None

    frame_type = struct.unpack('>H', data[0:2])[0]
    if frame_type != FRAME_QUAT_ACCEL:
        return None

    payload_len = data[2]
    if payload_len != FRAME_PAYLOAD_LEN:
        return None

    if not verify_crc(data):
        return None

    seq = data[3] | ((data[4] & 0x7F) << 8)

    q = struct.unpack('<4f', data[6:22])
    ax, ay, az = struct.unpack('<3h', data[22:28])

    return {
        'seq': seq,
        'q': np.array(q, dtype=np.float32),
        'accel': np.array([ax, ay, az], dtype=np.int16),
    }


def quaternion_to_euler(q: np.ndarray) -> tuple[float, float, float]:
    """四元数 → 欧拉角 (degrees)"""
    q0, q1, q2, q3 = q
    roll = np.degrees(np.arctan2(2.0 * (q0 * q1 + q2 * q3),
                                  1.0 - 2.0 * (q1 * q1 + q2 * q2)))
    pitch = np.degrees(np.arcsin(2.0 * (q0 * q2 - q3 * q1)))
    yaw = np.degrees(np.arctan2(2.0 * (q0 * q3 + q1 * q2),
                                 1.0 - 2.0 * (q2 * q2 + q3 * q3)))
    return roll, pitch, yaw


def accel_to_mg(raw: np.ndarray) -> np.ndarray:
    """加速度原始值 → mg"""
    return raw.astype(np.float64) / 16384.0 * 1000.0


def gyro_to_dps(raw: np.ndarray, lsb_per_dps: float = GYRO_SCALE) -> np.ndarray:
    """陀螺仪原始值 → °/s

    Parameters
    ----------
    raw : np.ndarray
        int16 原始陀螺值 (3 元素)
    lsb_per_dps : float
        量程对应的 LSB/(°/s), 默认 16.384 (±2000dps)

    Returns
    -------
    np.ndarray
        角速度 (°/s)
    """
    return raw.astype(np.float64) / lsb_per_dps


def parse_badd_frame(data: bytes) -> dict | None:
    """解析 40 字节 0xBADD 遥测帧（固件 Task_Comm 实际发送）

    Frame layout (all little-endian, see app_tasks.c Task_Comm):
        [0-1]  0xBA 0xDD     [2]   seq
        [3-4]  current_yaw   (int16, 0.1°)     [5-6]  target_yaw  (int16, 0.1°)
        [7-8]  motor_left    (int16)           [9-10] motor_right (int16)
        [11-12] ax  [13-14] ay  [15-16] az     (int16 raw LSB)
        [17-18] gx  [19-20] gy  [21-22] gz     (int16 raw LSB)
        [23]   emergency_stop  [24] heading_mode  [25] last_cmd_id
        [26-27] jitter*10 (uint16)  [28] missed_cycles  [29] ver=0x01
        [30-31] gyro_yaw (0.1°)  [32-33] mag_heading (0.1°)
        [34-35] kf_gain  (uint16, ×1000)  [36] kf_updated  [37] q_mult*10
        [38-39] CRC16

    Returns:
        dict 或 None（长度/帧头/CRC 不匹配）
    """
    if len(data) < BADD_FRAME_SIZE:
        return None
    if data[0] != 0xBA or data[1] != 0xDD:
        return None
    if not verify_crc(data, BADD_CRC_LEN):
        return None

    def i16(off: int) -> int:
        return struct.unpack_from('<h', data, off)[0]

    def u16(off: int) -> int:
        return struct.unpack_from('<H', data, off)[0]

    return {
        'type': 'badd',
        'seq': data[2],
        # 角度：0.1° 定点 → 度
        'yaw': i16(3) / 10.0,
        'target_yaw': i16(5) / 10.0,
        'motor_left': i16(7),
        'motor_right': i16(9),
        # 原始值（未换算）
        'accel_raw': np.array([i16(11), i16(13), i16(15)], dtype=np.int16),
        'gyro_raw': np.array([i16(17), i16(19), i16(21)], dtype=np.int16),
        # 状态位
        'emergency_stop': data[23],
        'heading_mode': data[24],
        'last_cmd_id': data[25],
        # 注意：这个字段历史名叫 jitter，实际是「采集任务耗时」——
        # 固件用 DWT 包住整段采集任务（两颗传感器 @100 kHz I2C ≈ 2.4 ms），×10 后塞进帧里。
        # 恒定不变是正常的，I2C 传输时间由时钟决定。
        'acq_time_us': u16(26) / 10.0,
        'jitter_us': u16(26) / 10.0,   # 兼容旧代码的别名，语义见上
        'missed_cycles': data[28],
        'version': data[29],
        # 扩展字段：三路偏航 + 卡尔曼状态
        'gyro_yaw': i16(30) / 10.0,
        'mag_heading': i16(32) / 10.0,
        'kf_gain': u16(34) / 1000.0,
        'kf_updated': data[36],
        'q_mult': data[37] / 10.0,
    }


def parse_raw_frame(data: bytes) -> dict | None:
    """解析 20 字节原始 6 轴帧 → 加速度 + 陀螺仪原始值

    Frame layout: [header 6B][accel 3xint16 = 6B][gyro 3xint16 = 6B][CRC16 2B] = 20B
    Header: type(2B) + len(1B) + seq(2B) + extra(1B)
    Returns:
        dict with keys: seq, accel_raw (ndarray[3]), gyro_raw (ndarray[3])
        None if invalid frame
    """
    if len(data) < FRAME_RAW_SIZE:
        return None

    frame_type = struct.unpack('>H', data[0:2])[0]
    if frame_type != FRAME_RAW_6AXIS:
        return None

    payload_len = data[2]
    if payload_len != FRAME_RAW_PAYLOAD_LEN:
        return None

    if not verify_crc(data, FRAME_RAW_PAYLOAD_LEN):
        return None

    seq = data[3] | ((data[4] & 0x7F) << 8)

    # 加速度: bytes 6-11 (3 x int16)
    ax, ay, az = struct.unpack('<3h', data[6:12])
    # 陀螺仪: bytes 12-17 (3 x int16)
    gx, gy, gz = struct.unpack('<3h', data[12:18])

    return {
        'seq': seq,
        'accel_raw': np.array([ax, ay, az], dtype=np.int16),
        'gyro_raw': np.array([gx, gy, gz], dtype=np.int16),
    }
