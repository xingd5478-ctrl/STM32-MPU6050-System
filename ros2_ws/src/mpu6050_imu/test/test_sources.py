"""数据源测试：合成源与回放源都必须产出可被 FrameParser 解析的字节流。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mpu6050_imu.protocol import FrameParser, encode_badd  # noqa: E402
from mpu6050_imu.sources import ReplaySource, SyntheticSource, make_source  # noqa: E402


def _collect(source, seconds: float = 0.35, max_frames: int = 40):
    parser = FrameParser()
    frames = []
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and len(frames) < max_frames:
        frames.extend(parser.feed(source.poll()))
        time.sleep(0.005)
    return frames


def test_synthetic_source_produces_valid_frames():
    src = SyntheticSource(rate_hz=100.0, seed=1)
    src.open()
    try:
        frames = _collect(src, seconds=0.4, max_frames=20)
    finally:
        src.close()

    assert len(frames) >= 5, "合成源 0.4 s 内至少应产出 5 帧"
    assert all(kind == "badd" for kind, _ in frames)

    for _, f in frames:
        ax, ay, az = f.accel_g
        norm = (ax * ax + ay * ay + az * az) ** 0.5
        assert 0.9 < norm < 1.1, f"加速度模长应接近 1 g，实际 {norm:.3f}"


def test_synthetic_source_seq_increments():
    src = SyntheticSource(rate_hz=100.0, seed=2)
    src.open()
    try:
        frames = _collect(src, seconds=0.2, max_frames=10)
    finally:
        src.close()
    seqs = [f.seq for _, f in frames]
    expected = [(seqs[0] + i) & 0xFF for i in range(len(seqs))]
    assert seqs == expected


def test_replay_source_roundtrip(tmp_path):
    payload = b"".join(encode_badd(seq=i, az=16384) for i in range(6))
    path = tmp_path / "imu.bin"
    path.write_bytes(payload)

    src = ReplaySource(str(path), speed=8.0)
    src.open()
    try:
        frames = _collect(src, seconds=0.6, max_frames=10)
    finally:
        src.close()

    assert [f.seq for _, f in frames][:6] == [0, 1, 2, 3, 4, 5]


def test_make_source_rejects_unknown_kind():
    with pytest.raises(ValueError):
        make_source("carrier-pigeon")


def test_synthetic_time_does_not_wrap_with_8bit_seq(monkeypatch):
    """帧序号是 8 位、会绕回；合成运动的时间不能跟着绕回，否则姿态每 2.56 s 重置。"""
    import mpu6050_imu.sources as sources

    clock = [1000.0]
    monkeypatch.setattr(sources.time, "monotonic", lambda: clock[0])

    src = SyntheticSource(rate_hz=100.0, noise=0.0, gyro_bias_dps=0.0)
    src.open()
    parser = FrameParser()
    frames = []
    for _ in range(60):                 # 每次推进 0.05 s → 5 帧，共约 300 帧
        clock[0] += 0.05
        frames.extend(parser.feed(src.poll()))
    src.close()

    assert len(frames) >= 257
    frame_after_wrap = frames[256][1]   # 此刻 seq 已绕回 0，但 t≈2.56 s
    assert frame_after_wrap.seq == 0
    assert abs(frame_after_wrap.yaw_deg) > 4.0


def test_synthetic_applies_gyro_bias():
    src = SyntheticSource(rate_hz=100.0, noise=0.0, gyro_bias_dps=0.3)
    frame = FrameParser().feed(src._make_frame(0.0))[0][1]
    # t=0 时真实偏航角速度为 45*0.08=3.6 °/s，再加上 0.3 °/s 零偏
    assert frame.gyro_dps[2] == pytest.approx(3.9, abs=0.05)
