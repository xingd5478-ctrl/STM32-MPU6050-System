"""mpu6050_imu —— STM32 + MPU6050 惯性数据流的 ROS2 接口层。"""

from .protocol import (
    ACCEL_LSB_PER_G,
    GRAVITY,
    GYRO_LSB_PER_DPS,
    BaddFrame,
    FrameParser,
    QuatAccelFrame,
    Raw6AxisFrame,
    crc16_ccitt,
    encode_badd,
)

__all__ = [
    "ACCEL_LSB_PER_G",
    "GRAVITY",
    "GYRO_LSB_PER_DPS",
    "BaddFrame",
    "FrameParser",
    "QuatAccelFrame",
    "Raw6AxisFrame",
    "crc16_ccitt",
    "encode_badd",
]

__version__ = "0.1.0"
