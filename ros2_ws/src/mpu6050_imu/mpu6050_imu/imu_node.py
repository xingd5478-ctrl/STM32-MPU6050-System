"""ROS2 节点：把 STM32 的 0xBADD 遥测帧转成标准 sensor_msgs/Imu。

发布话题
--------
/imu/data_raw   sensor_msgs/Imu  仅六轴，orientation_covariance[0] = -1（给 EKF 用）
/imu/data       sensor_msgs/Imu  六轴 + 姿态（横滚/俯仰由加计解算，偏航来自 MCU 卡尔曼）
/imu/telemetry  std_msgs/Float32MultiArray
                [0] yaw_mcu(deg) [1] yaw_gyro(deg) [2] yaw_mag(deg)
                [3] kf_gain [-]  [4] q_mult [-]     [5] jitter_us
                [6] missed_cycles [7] seq [8] crc_errors
/imu/diagnostics diagnostic_msgs/DiagnosticArray  1 Hz

用法
----
    ros2 run mpu6050_imu imu_node --ros-args -p source:=synthetic
    ros2 run mpu6050_imu imu_node --ros-args -p source:=serial -p port:=/dev/ttyUSB0
    ros2 run mpu6050_imu imu_node --ros-args -p source:=replay -p replay_path:=/tmp/imu.bin
"""

from __future__ import annotations

import collections
import math
import signal
import threading
import time
from typing import Deque, Optional, Tuple

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy

from diagnostic_msgs.msg import DiagnosticArray, DiagnosticStatus, KeyValue
from geometry_msgs.msg import TransformStamped
from sensor_msgs.msg import Imu
from std_msgs.msg import Float32MultiArray, Header
from tf2_ros import TransformBroadcaster

from .kinematics import quat_from_euler, wrap_deg
from .protocol import BaddFrame, FrameParser, ACCEL_LSB_PER_G, GYRO_LSB_PER_DPS, GRAVITY
from .sources import make_source


class Mpu6050ImuNode(Node):
    def __init__(self) -> None:
        super().__init__("mpu6050_imu_node")

        # ---------- 参数 ----------
        self.declare_parameter("source", "synthetic")
        self.declare_parameter("port", "/dev/ttyUSB0")
        self.declare_parameter("baud", 460800)
        self.declare_parameter("replay_path", "")
        self.declare_parameter("speed", 1.0)
        self.declare_parameter("rate", 100.0)
        self.declare_parameter("frame_id", "imu_link")
        self.declare_parameter("publish_raw", True)
        self.declare_parameter("publish_telemetry", True)
        self.declare_parameter("record_path", "")
        self.declare_parameter("publish_tf", False)
        self.declare_parameter("tf_parent_frame", "odom")
        self.declare_parameter("accel_noise", 0.002)      # g
        self.declare_parameter("gyro_noise", 0.02)        # deg/s
        self.declare_parameter("yaw_noise", 1.0)          # deg
        self.declare_parameter("tilt_noise", 1.0)         # deg

        gp = self.get_parameter
        self.frame_id = str(gp("frame_id").value)
        self.publish_tf = bool(gp("publish_tf").value)
        self.tf_parent_frame = str(gp("tf_parent_frame").value)
        self.accel_noise = float(gp("accel_noise").value)
        self.gyro_noise = float(gp("gyro_noise").value)
        self.yaw_noise = float(gp("yaw_noise").value)
        self.tilt_noise = float(gp("tilt_noise").value)
        self.record_path = str(gp("record_path").value)

        # ---------- QoS ----------
        qos = QoSProfile(depth=50,
                         reliability=ReliabilityPolicy.BEST_EFFORT,
                         history=HistoryPolicy.KEEP_LAST)

        self.pub_data = self.create_publisher(Imu, "imu/data", qos)
        self.pub_raw = self.create_publisher(Imu, "imu/data_raw", qos)
        self.pub_tlm = self.create_publisher(Float32MultiArray, "imu/telemetry", qos)
        self.pub_diag = self.create_publisher(DiagnosticArray, "imu/diagnostics", 10)

        self._tf_broadcaster = TransformBroadcaster(self) if self.publish_tf else None

        # ---------- 数据源 ----------
        kind = str(gp("source").value)
        kwargs = {
            "port": str(gp("port").value),
            "baud": int(gp("baud").value),
            "path": str(gp("replay_path").value),
            "speed": float(gp("speed").value),
            "rate": float(gp("rate").value),
        }
        if kind == "replay" and not kwargs["path"]:
            raise RuntimeError("source:=replay 时必须给 replay_path")

        self.source = make_source(kind, **kwargs)
        self.source.open()
        self.get_logger().info(f"数据源: {self.source.name}")

        self.parser = FrameParser()
        self._lock = threading.Lock()
        self._frames: Deque[BaddFrame] = collections.deque(maxlen=4096)
        self._bytes_in = 0

        self._record_fh = None
        if self.record_path:
            self._record_fh = open(self.record_path, "wb")
            self.get_logger().info(f"原始字节将记录到 {self.record_path}")

        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._io_loop, name="imu_io", daemon=True)
        self._thread.start()

        # ---------- 定时器 ----------
        self.create_timer(0.005, self._drain_and_publish)     # 200 Hz
        self.create_timer(1.0, self._publish_diagnostics)

        self._published = 0
        self._rate_window: Deque[Tuple[float, int]] = collections.deque(maxlen=20)

    # ------------------------------------------------------------------
    # I/O 线程：只做「读字节 → 解析」，不碰 ROS 发布，避免阻塞 executor
    # ------------------------------------------------------------------
    def _io_loop(self) -> None:
        while not self._stop.is_set():
            try:
                chunk = self.source.poll()
            except Exception as exc:                     # noqa: BLE001
                self.get_logger().error(f"读取失败: {exc}")
                time.sleep(0.5)
                continue
            if not chunk:
                time.sleep(0.001)
                continue
            self._bytes_in += len(chunk)
            if self._record_fh is not None:
                self._record_fh.write(chunk)

            for kind, frame in self.parser.feed(chunk):
                if kind != "badd":
                    continue                             # 旧协议帧暂不发布
                with self._lock:
                    self._frames.append(frame)

    # ------------------------------------------------------------------
    # 定时器：把队列里的帧发出去
    # ------------------------------------------------------------------
    def _drain_and_publish(self) -> None:
        with self._lock:
            local = list(self._frames)
            self._frames.clear()
        if not local:
            return

        stamp = self.get_clock().now().to_msg()
        for frame in local:
            self._publish_frame(frame, stamp)
            self._published += 1

    def _publish_frame(self, f: BaddFrame, stamp) -> None:
        ax_g, ay_g, az_g = f.accel_g
        gx, gy, gz = f.gyro_rps

        msg = Imu()
        msg.header.stamp = stamp
        msg.header.frame_id = self.frame_id

        msg.linear_acceleration.x = ax_g * GRAVITY
        msg.linear_acceleration.y = ay_g * GRAVITY
        msg.linear_acceleration.z = az_g * GRAVITY
        msg.angular_velocity.x = gx
        msg.angular_velocity.y = gy
        msg.angular_velocity.z = gz

        # 加计噪声 → (m/s²)²；陀螺噪声 → (rad/s)²
        a_var = (self.accel_noise * GRAVITY) ** 2
        g_var = math.radians(self.gyro_noise) ** 2

        # ---- raw：不提供姿态，按 REP-145 规定置 -1 ----
        msg.orientation_covariance = [
            -1.0, 0.0, 0.0,
             0.0, 0.0, 0.0,
             0.0, 0.0, 0.0,
        ]
        msg.angular_velocity_covariance = [g_var, 0.0, 0.0,
                                           0.0, g_var, 0.0,
                                           0.0, 0.0, g_var]
        msg.linear_acceleration_covariance = [a_var, 0.0, 0.0,
                                              0.0, a_var, 0.0,
                                              0.0, 0.0, a_var]
        if self.get_parameter("publish_raw").value:
            self.pub_raw.publish(msg)

        # ---- data：姿态 = 加计解算的 roll/pitch + MCU 卡尔曼的 yaw ----
        roll = math.atan2(ay_g, az_g)
        pitch = math.atan2(-ax_g, math.sqrt(ay_g * ay_g + az_g * az_g))
        yaw = math.radians(wrap_deg(f.yaw_deg))
        qx, qy, qz, qw = quat_from_euler(roll, pitch, yaw)

        msg.orientation.x = qx
        msg.orientation.y = qy
        msg.orientation.z = qz
        msg.orientation.w = qw

        tilt_var = math.radians(self.tilt_noise) ** 2
        yaw_var = math.radians(self.yaw_noise) ** 2
        msg.orientation_covariance = [tilt_var, 0.0, 0.0,
                                      0.0, tilt_var, 0.0,
                                      0.0, 0.0, yaw_var]
        self.pub_data.publish(msg)

        if self._tf_broadcaster is not None:
            tf = TransformStamped()
            tf.header.stamp = stamp
            tf.header.frame_id = self.tf_parent_frame
            tf.child_frame_id = self.frame_id
            tf.transform.rotation.x = qx
            tf.transform.rotation.y = qy
            tf.transform.rotation.z = qz
            tf.transform.rotation.w = qw
            self._tf_broadcaster.sendTransform(tf)

        if self.get_parameter("publish_telemetry").value:
            self.pub_tlm.publish(Float32MultiArray(data=[
                float(f.yaw_deg),
                float(f.gyro_yaw_deg),
                float(f.mag_heading_deg),
                float(f.kf_gain),
                float(f.q_mult),
                float(f.jitter_us),
                float(f.missed_cycles),
                float(f.seq),
                float(self.parser.stats.crc_errors),
            ]))

    # ------------------------------------------------------------------
    def _publish_diagnostics(self) -> None:
        now = time.monotonic()
        self._rate_window.append((now, self._published))
        rate = 0.0
        if len(self._rate_window) >= 2:
            t0, n0 = self._rate_window[0]
            dt = now - t0
            if dt > 1e-6:
                rate = (self._published - n0) / dt

        stats = self.parser.stats
        status = DiagnosticStatus()
        status.name = "mpu6050_imu"
        status.hardware_id = "STM32F103C8T6"
        status.values = [
            KeyValue(key="source", value=self.source.name),
            KeyValue(key="frames", value=str(stats.frames)),
            KeyValue(key="rate_hz", value=f"{rate:.1f}"),
            KeyValue(key="crc_errors", value=str(stats.crc_errors)),
            KeyValue(key="resyncs", value=str(stats.resyncs)),
            KeyValue(key="buffered_bytes", value=str(self.parser.buffered)),
            KeyValue(key="bytes_in", value=str(self._bytes_in)),
        ]
        healthy = stats.frames > 0 and stats.crc_errors <= max(3, stats.frames // 100)
        status.level = DiagnosticStatus.OK if healthy else DiagnosticStatus.WARN
        status.message = "ok" if healthy else "链路异常：检查波特率/接线"

        header = Header(stamp=self.get_clock().now().to_msg(), frame_id=self.frame_id)
        self.pub_diag.publish(DiagnosticArray(header=header, status=[status]))

    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=1.0)
        try:
            self.source.close()
        except Exception:                                # noqa: BLE001
            pass
        if self._record_fh is not None:
            self._record_fh.close()
        self.get_logger().info(
            f"退出：发布 {self._published} 帧，解析统计 {self.parser.stats.as_dict()}")


def main(argv: Optional[list] = None) -> int:
    rclpy.init(args=argv)
    node = None
    try:
        node = Mpu6050ImuNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            signal.signal(signal.SIGINT, signal.SIG_IGN)
        except ValueError:
            pass
        if node is not None:
            node.shutdown()
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
