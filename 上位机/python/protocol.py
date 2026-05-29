"""MPU6050 通信协议层：CRC16、帧解析、ACK"""

import struct
import numpy as np
from config import FRAME_QUAT_ACCEL, FRAME_RAW_6AXIS, FRAME_SIZE, FRAME_PAYLOAD_LEN, FRAME_RAW_SIZE, FRAME_RAW_PAYLOAD_LEN, GYRO_SCALE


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
