"""姿态数学工具 —— 纯标准库，无 numpy / 无 ROS 依赖。

坐标系约定（与 ROS REP-103 / robot_localization 一致）:
    x 前, y 左, z 上；右手系。
    静止时加速度计读到的是「比力」，重力反作用在 +z 方向:
        ax ≈ 0, ay ≈ 0, az ≈ +1 g
    欧拉角用 ZYX（先偏航 yaw，再俯仰 pitch，最后横滚 roll）。
"""

from __future__ import annotations

import math
from typing import Tuple

Quat = Tuple[float, float, float, float]  # (x, y, z, w)


def wrap_pi(angle: float) -> float:
    """把角度归一化到 (-pi, pi]。"""
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def wrap_deg(angle: float) -> float:
    """把角度归一化到 (-180, 180]。"""
    return (angle + 180.0) % 360.0 - 180.0


def quat_from_euler(roll: float, pitch: float, yaw: float) -> Quat:
    """欧拉角(rad, ZYX) → 四元数 (x, y, z, w)。"""
    cr, sr = math.cos(roll * 0.5), math.sin(roll * 0.5)
    cp, sp = math.cos(pitch * 0.5), math.sin(pitch * 0.5)
    cy, sy = math.cos(yaw * 0.5), math.sin(yaw * 0.5)

    x = sr * cp * cy - cr * sp * sy
    y = cr * sp * cy + sr * cp * sy
    z = cr * cp * sy - sr * sp * cy
    w = cr * cp * cy + sr * sp * sy
    return (x, y, z, w)


def euler_from_quat(q: Quat) -> Tuple[float, float, float]:
    """四元数 → 欧拉角(rad, ZYX) = (roll, pitch, yaw)。"""
    x, y, z, w = q
    sinr_cosp = 2.0 * (w * x + y * z)
    cosr_cosp = 1.0 - 2.0 * (x * x + y * y)
    roll = math.atan2(sinr_cosp, cosr_cosp)

    sinp = 2.0 * (w * y - z * x)
    sinp = max(-1.0, min(1.0, sinp))
    pitch = math.asin(sinp)

    siny_cosp = 2.0 * (w * z + x * y)
    cosy_cosp = 1.0 - 2.0 * (y * y + z * z)
    yaw = math.atan2(siny_cosp, cosy_cosp)
    return (roll, pitch, yaw)


def quat_normalize(q: Quat) -> Quat:
    n = math.sqrt(sum(c * c for c in q))
    if n < 1e-12:
        return (0.0, 0.0, 0.0, 1.0)
    return (q[0] / n, q[1] / n, q[2] / n, q[3] / n)


def tilt_from_accel(ax: float, ay: float, az: float) -> Tuple[float, float]:
    """由静止/准静止加速度求横滚、俯仰（rad）。

    输入单位为任意比例（g 或 m/s² 均可，只要三轴同比例）。
    加速度模长偏离 1 g 太多时说明在动，调用方应自行门限。
    """
    roll = math.atan2(ay, az)
    pitch = math.atan2(-ax, math.sqrt(ay * ay + az * az))
    return (roll, pitch)


def accel_norm_g(ax_g: float, ay_g: float, az_g: float) -> float:
    """加速度模长（单位 g），用于运动强度检测。"""
    return math.sqrt(ax_g * ax_g + ay_g * ay_g + az_g * az_g)


def yaw_error_deg(a_deg: float, b_deg: float) -> float:
    """两个航向角的差（度），结果落在 (-180, 180]。"""
    return wrap_deg(a_deg - b_deg)
