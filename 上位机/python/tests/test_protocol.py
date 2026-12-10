import struct

import numpy as np

from protocol import crc16, parse_raw_frame, quaternion_to_euler
from config import FRAME_RAW_SIZE, FRAME_RAW_PAYLOAD_LEN, FRAME_RAW_6AXIS


def test_crc16_known_vector():
    # CRC-16/CCITT-FALSE 的权威校验值："123456789" -> 0x29B1
    assert crc16(b"123456789") == 0x29B1


def test_quaternion_identity_returns_zero():
    q = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
    roll, pitch, yaw = quaternion_to_euler(q)
    assert abs(roll) < 1e-6
    assert abs(pitch) < 1e-6
    assert abs(yaw) < 1e-6


def test_parse_raw_frame_roundtrip():
    frame = _build_raw_frame(seq=0x1234, ax=-100, ay=200, az=-300, gx=10, gy=-20, gz=30)
    result = parse_raw_frame(frame)
    assert result is not None
    assert result["seq"] == 0x1234
    assert result["accel_raw"].tolist() == [-100, 200, -300]
    assert result["gyro_raw"].tolist() == [10, -20, 30]


def test_parse_raw_frame_bad_crc_returns_none():
    frame = bytearray(_build_raw_frame(0, 1, 2, 3, 4, 5, 6))
    frame[-1] ^= 0xFF  # 翻转 CRC 高位
    assert parse_raw_frame(bytes(frame)) is None


def _build_raw_frame(seq, ax, ay, az, gx, gy, gz):
    f = bytearray(FRAME_RAW_SIZE)
    struct.pack_into(">H", f, 0, FRAME_RAW_6AXIS)
    f[2] = FRAME_RAW_PAYLOAD_LEN
    f[3] = seq & 0xFF
    f[4] = (seq >> 8) & 0x7F
    f[5] = 0
    struct.pack_into("<3h", f, 6, ax, ay, az)
    struct.pack_into("<3h", f, 12, gx, gy, gz)
    crc = crc16(bytes(f[:FRAME_RAW_PAYLOAD_LEN]))
    struct.pack_into("<H", f, FRAME_RAW_PAYLOAD_LEN, crc)
    return bytes(f)
