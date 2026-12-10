"""姿态数学测试。"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mpu6050_imu.kinematics import (  # noqa: E402
    accel_norm_g,
    euler_from_quat,
    quat_from_euler,
    quat_normalize,
    tilt_from_accel,
    wrap_deg,
    yaw_error_deg,
)


@pytest.mark.parametrize("rpy_deg", [
    (0.0, 0.0, 0.0),
    (10.0, -20.0, 30.0),
    (-45.0, 15.0, -170.0),
    (5.0, 85.0, 90.0),      # 接近万向节锁，仍应稳定
])
def test_euler_quat_roundtrip(rpy_deg):
    roll, pitch, yaw = (math.radians(a) for a in rpy_deg)
    q = quat_from_euler(roll, pitch, yaw)
    r2, p2, y2 = euler_from_quat(q)
    assert math.degrees(r2) == pytest.approx(rpy_deg[0], abs=1e-6)
    assert math.degrees(p2) == pytest.approx(rpy_deg[1], abs=1e-6)
    assert math.degrees(y2) == pytest.approx(rpy_deg[2], abs=1e-6)


def test_quat_is_unit_norm():
    q = quat_from_euler(0.3, -0.7, 1.1)
    assert sum(c * c for c in q) == pytest.approx(1.0, abs=1e-12)


def test_quat_normalize():
    q = quat_normalize((0.0, 0.0, 0.0, 2.0))
    assert q == pytest.approx((0.0, 0.0, 0.0, 1.0))


def test_tilt_at_rest_is_zero():
    roll, pitch = tilt_from_accel(0.0, 0.0, 1.0)
    assert roll == pytest.approx(0.0, abs=1e-9)
    assert pitch == pytest.approx(0.0, abs=1e-9)


def test_tilt_recovers_known_angles():
    """给定 roll=20°, pitch=-10°，正演加计读数（比力 = R^T·[0,0,1]g）应能解回来。"""
    roll_true, pitch_true = math.radians(20.0), math.radians(-10.0)
    ax = -math.sin(pitch_true)
    ay = math.sin(roll_true) * math.cos(pitch_true)
    az = math.cos(roll_true) * math.cos(pitch_true)

    roll, pitch = tilt_from_accel(ax, ay, az)
    assert math.degrees(roll) == pytest.approx(20.0, abs=1e-6)
    assert math.degrees(pitch) == pytest.approx(-10.0, abs=1e-6)


def test_accel_norm_rest_is_one_g():
    assert accel_norm_g(0.0, 0.0, 1.0) == pytest.approx(1.0)


def test_wrap_deg():
    assert wrap_deg(190.0) == pytest.approx(-170.0)
    assert wrap_deg(-190.0) == pytest.approx(170.0)
    assert wrap_deg(0.0) == pytest.approx(0.0)


def test_yaw_error_crosses_wrap():
    """170° 与 -170° 实际只差 20°，不能算成 340°。"""
    assert yaw_error_deg(170.0, -170.0) == pytest.approx(-20.0)
    assert yaw_error_deg(-170.0, 170.0) == pytest.approx(20.0)
