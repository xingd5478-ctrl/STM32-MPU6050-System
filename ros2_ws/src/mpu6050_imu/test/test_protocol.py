"""协议层单元测试 —— 不依赖 ROS，可在任何 Python 3.10+ 上运行。

    pytest ros2_ws/src/mpu6050_imu/test -q
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mpu6050_imu.protocol import (  # noqa: E402
    BaddFrame,
    FrameParser,
    QuatAccelFrame,
    Raw6AxisFrame,
    crc16_ccitt,
    encode_badd,
    parse_badd,
)


# ---------------------------------------------------------------- CRC

def test_crc16_check_value():
    """CRC-16/CCITT-FALSE 的标准校验值：'123456789' -> 0x29B1。"""
    assert crc16_ccitt(b"123456789") == 0x29B1


def test_crc16_empty_returns_init():
    assert crc16_ccitt(b"") == 0xFFFF


# ---------------------------------------------------------------- 0xBADD

def test_badd_roundtrip_all_fields():
    frame = encode_badd(
        seq=0x5A,
        current_yaw_d10=-1234,
        target_yaw_d10=900,
        motor_left=-120,
        motor_right=120,
        ax=100, ay=-200, az=16384,
        gx=-11, gy=22, gz=-33,
        emergency_stop=1,
        heading_mode=1,
        last_cmd_id=7,
        jitter_x10=1234,
        missed_cycles=3,
        gyro_yaw_d10=-1200,
        mag_heading_d10=450,
        kf_gain_x1000=612,
        kf_updated=1,
        q_mult_x10=42,
    )
    assert len(frame) == 40
    parsed = parse_badd(frame)
    assert isinstance(parsed, BaddFrame)
    assert parsed.seq == 0x5A
    assert parsed.current_yaw_d10 == -1234
    assert parsed.target_yaw_d10 == 900
    assert parsed.motor_left == -120
    assert parsed.motor_right == 120
    assert (parsed.ax, parsed.ay, parsed.az) == (100, -200, 16384)
    assert (parsed.gx, parsed.gy, parsed.gz) == (-11, 22, -33)
    assert parsed.emergency_stop == 1
    assert parsed.heading_mode == 1
    assert parsed.last_cmd_id == 7
    assert parsed.jitter_x10 == 1234
    assert parsed.missed_cycles == 3
    assert parsed.version == 0x01
    assert parsed.gyro_yaw_d10 == -1200
    assert parsed.mag_heading_d10 == 450
    assert parsed.kf_gain_x1000 == 612
    assert parsed.kf_updated == 1
    assert parsed.q_mult_x10 == 42


def test_badd_crc_bytes_are_little_endian():
    frame = encode_badd(az=16384)
    stored = frame[38] | (frame[39] << 8)
    assert stored == crc16_ccitt(frame[:38])


def test_badd_unit_conversion():
    frame = encode_badd(ax=16384, ay=-16384, az=0, gx=131, gy=-131, gz=0,
                        current_yaw_d10=905, kf_gain_x1000=250)
    f = parse_badd(frame)
    assert f.accel_g == pytest.approx((1.0, -1.0, 0.0))
    assert f.gyro_dps == pytest.approx((1.0, -1.0, 0.0))
    assert f.yaw_deg == pytest.approx(90.5)
    assert f.kf_gain == pytest.approx(0.25)


# ---------------------------------------------------------------- 流式解析

def test_parser_handles_fragmented_frames():
    """逐字节喂入也不能丢帧（串口最常见的半包场景）。"""
    parser = FrameParser()
    payload = b"".join(encode_badd(seq=i, az=16384) for i in range(5))
    got = []
    for byte in payload:
        got.extend(parser.feed(bytes([byte])))
    assert [f.seq for _, f in got] == [0, 1, 2, 3, 4]
    assert parser.stats.crc_errors == 0


def test_parser_handles_sticky_frames():
    """粘包：一次 feed 送 3 帧。"""
    parser = FrameParser()
    payload = b"".join(encode_badd(seq=i) for i in (10, 11, 12))
    frames = parser.feed(payload)
    assert len(frames) == 3
    assert [f.seq for _, f in frames] == [10, 11, 12]


def test_parser_resyncs_after_garbage():
    parser = FrameParser()
    payload = b"\x00\x11\x22garbage" + encode_badd(seq=42, az=16384)
    frames = parser.feed(payload)
    assert len(frames) == 1
    assert frames[0][1].seq == 42
    assert parser.stats.dropped_bytes > 0


def test_parser_drops_corrupted_frame_and_recovers():
    """中间一帧 CRC 被打坏，后续帧必须照常解析出来。"""
    good1 = encode_badd(seq=1)
    bad = bytearray(encode_badd(seq=2))
    bad[5] ^= 0xFF                      # 破坏载荷，CRC 不再匹配
    good3 = encode_badd(seq=3)

    parser = FrameParser()
    frames = parser.feed(good1 + bytes(bad) + good3)
    assert [f.seq for _, f in frames] == [1, 3]
    assert parser.stats.crc_errors >= 1


def test_parser_handles_large_single_batch():
    """回归测试：一次 feed 整段文件（约 80 KB / 2000 帧）不能只解析出最后一小段。

    早期版本的溢出保护会把 >max_buffer 的输入从头截断，导致整文件回放只出 ~1 s 数据。
    """
    n = 2000
    payload = b"".join(encode_badd(seq=i & 0xFF, az=16384) for i in range(n))
    assert len(payload) > 4096 * 10

    parser = FrameParser()
    frames = parser.feed(payload)

    assert len(frames) == n
    assert parser.stats.dropped_bytes == 0
    assert parser.stats.crc_errors == 0
    assert [f.seq for _, f in frames[:3]] == [0, 1, 2]


def test_parser_buffer_does_not_grow_forever():
    parser = FrameParser(max_buffer=256)
    for _ in range(100):
        parser.feed(b"\x01" * 64)
    assert parser.buffered <= 256


# ---------------------------------------------------------------- 旧协议帧

def _legacy_quat_frame(seq: int = 7) -> bytes:
    buf = bytearray(30)
    buf[0], buf[1] = 0xAA, 0x55
    buf[2] = 24
    buf[3] = seq & 0xFF
    buf[4] = (seq >> 8) & 0x7F
    struct.pack_into("<4f", buf, 6, 0.0, 0.0, 0.7071, 0.7071)
    struct.pack_into("<3h", buf, 22, 100, 200, 16384)
    struct.pack_into("<H", buf, 28, crc16_ccitt(bytes(buf[:28])))
    return bytes(buf)


def _legacy_raw_frame(seq: int = 9) -> bytes:
    buf = bytearray(20)
    buf[0], buf[1] = 0xAA, 0xDD
    buf[2] = 18
    buf[3] = seq & 0xFF
    buf[4] = (seq >> 8) & 0x7F
    struct.pack_into("<3h", buf, 6, 10, 20, 30)
    struct.pack_into("<3h", buf, 12, -10, -20, -30)
    struct.pack_into("<H", buf, 18, crc16_ccitt(bytes(buf[:18])))
    return bytes(buf)


def test_legacy_quat_frame():
    parser = FrameParser()
    frames = parser.feed(_legacy_quat_frame())
    assert len(frames) == 1
    kind, f = frames[0]
    assert kind == "quat"
    assert isinstance(f, QuatAccelFrame)
    assert f.q == pytest.approx((0.0, 0.0, 0.7071, 0.7071), abs=1e-4)
    assert (f.ax, f.ay, f.az) == (100, 200, 16384)


def test_legacy_raw_frame():
    parser = FrameParser()
    frames = parser.feed(_legacy_raw_frame())
    assert len(frames) == 1
    kind, f = frames[0]
    assert kind == "raw"
    assert isinstance(f, Raw6AxisFrame)
    assert (f.ax, f.ay, f.az) == (10, 20, 30)
    assert (f.gx, f.gy, f.gz) == (-10, -20, -30)


def test_mixed_legacy_and_badd_stream():
    parser = FrameParser()
    stream = _legacy_quat_frame() + encode_badd(seq=77) + _legacy_raw_frame()
    frames = parser.feed(stream)
    assert [k for k, _ in frames] == ["quat", "badd", "raw"]
