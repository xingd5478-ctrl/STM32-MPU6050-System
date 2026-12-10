"""对照节点：MCU 端卡尔曼偏航 vs 上位机 robot_localization EKF 偏航。

做两件事：
1. 实时发布 /imu/yaw_compare（Float32MultiArray），方便用 rqt_plot 看两条曲线；
2. 退出时把整段数据写成 CSV，可直接画进论文/报告。

字段顺序（/imu/yaw_compare）:
    [0] yaw_mcu(deg)  [1] yaw_ekf(deg)  [2] diff(deg, mcu-ekf)
    [3] rmse(deg)     [4] yaw_gyro(deg) [5] yaw_mag(deg)

用法:
    ros2 run mpu6050_imu compare_node --ros-args -p csv_path:=/tmp/yaw_compare.csv
"""

from __future__ import annotations

import csv
import math
import signal
import time
from typing import List, Optional, Tuple

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, HistoryPolicy

from nav_msgs.msg import Odometry
from sensor_msgs.msg import Imu
from std_msgs.msg import Float32MultiArray

from .kinematics import euler_from_quat, yaw_error_deg


class YawCompareNode(Node):
    def __init__(self) -> None:
        super().__init__("yaw_compare_node")

        self.declare_parameter("csv_path", "")
        self.declare_parameter("report_period", 5.0)
        self.declare_parameter("align_initial", True)
        self.declare_parameter("align_samples", 100)
        self.csv_path = str(self.get_parameter("csv_path").value)
        self.align_initial = bool(self.get_parameter("align_initial").value)
        self.align_samples = int(self.get_parameter("align_samples").value)

        # 安装角误差会带来一个恒定偏移，先估出来再减掉，否则 RMSE 没意义
        self._offset: Optional[float] = None
        self._offset_buf: List[float] = []

        self.yaw_mcu: Optional[float] = None
        self.yaw_ekf: Optional[float] = None
        self.yaw_gyro: Optional[float] = None
        self.yaw_mag: Optional[float] = None

        self.samples: List[Tuple[float, float, float, float]] = []  # t, mcu, ekf, diff

        sensor_qos = QoSProfile(depth=50,
                                reliability=ReliabilityPolicy.BEST_EFFORT,
                                history=HistoryPolicy.KEEP_LAST)
        self.create_subscription(Imu, "imu/data", self._on_imu, sensor_qos)
        self.create_subscription(Odometry, "odometry/filtered", self._on_odom, 50)
        self.create_subscription(Float32MultiArray, "imu/telemetry", self._on_tlm, sensor_qos)

        self.pub = self.create_publisher(Float32MultiArray, "imu/yaw_compare", 50)
        self.create_timer(1.0 / 50.0, self._tick)
        self.create_timer(float(self.get_parameter("report_period").value), self._report)

        self._t0 = time.monotonic()
        self.get_logger().info("对照节点已启动：等待 /imu/data 与 /odometry/filtered")

    # ---------------- callbacks ----------------
    def _on_imu(self, msg: Imu) -> None:
        q = (msg.orientation.x, msg.orientation.y, msg.orientation.z, msg.orientation.w)
        _, _, yaw = euler_from_quat(q)
        self.yaw_mcu = math.degrees(yaw)

    def _on_odom(self, msg: Odometry) -> None:
        q = msg.pose.pose.orientation
        _, _, yaw = euler_from_quat((q.x, q.y, q.z, q.w))
        self.yaw_ekf = math.degrees(yaw)

    def _on_tlm(self, msg: Float32MultiArray) -> None:
        if len(msg.data) >= 3:
            self.yaw_mcu = float(msg.data[0]) if self.yaw_mcu is None else self.yaw_mcu
            self.yaw_gyro = float(msg.data[1])
            self.yaw_mag = float(msg.data[2])

    # ---------------- timers ----------------
    def _tick(self) -> None:
        if self.yaw_mcu is None or self.yaw_ekf is None:
            return
        raw_diff = yaw_error_deg(self.yaw_mcu, self.yaw_ekf)

        if self.align_initial and self._offset is None:
            self._offset_buf.append(raw_diff)
            if len(self._offset_buf) >= max(4, self.align_samples):
                self._offset = sum(self._offset_buf) / len(self._offset_buf)
                self._offset_buf.clear()
                self.get_logger().info(
                    f"初始安装角偏差已对齐: {self._offset:+.3f}°（改用相对偏差做 RMSE）")
            else:
                return          # 对齐窗口内先不输出

        diff = raw_diff if self._offset is None else yaw_error_deg(raw_diff, self._offset)

        t = time.monotonic() - self._t0
        self.samples.append((t, self.yaw_mcu, self.yaw_ekf, diff))

        self.pub.publish(Float32MultiArray(data=[
            float(self.yaw_mcu),
            float(self.yaw_ekf),
            float(diff),
            float(self._rmse()),
            float(self.yaw_gyro if self.yaw_gyro is not None else math.nan),
            float(self.yaw_mag if self.yaw_mag is not None else math.nan),
        ]))

    def _rmse(self) -> float:
        if not self.samples:
            return float("nan")
        acc = sum(s[3] * s[3] for s in self.samples)
        return math.sqrt(acc / len(self.samples))

    def _report(self) -> None:
        if len(self.samples) < 10:
            self.get_logger().warn("样本不足，检查 /imu/data 与 /odometry/filtered 是否在发")
            return
        diffs = [s[3] for s in self.samples]
        mean = sum(diffs) / len(diffs)
        mx = max(abs(d) for d in diffs)
        self.get_logger().info(
            f"样本 {len(diffs):5d} | RMSE {self._rmse():7.3f}° | 均值偏差 {mean:+7.3f}° | 最大偏差 {mx:7.3f}°")

    # ---------------- shutdown ----------------
    def dump_csv(self) -> None:
        if not self.csv_path:
            self.get_logger().info("未指定 csv_path，跳过落盘")
            return
        if not self.samples:
            self.get_logger().warn("没有样本可写")
            return
        with open(self.csv_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(["t_s", "yaw_mcu_deg", "yaw_ekf_deg", "diff_deg"])
            writer.writerows(self.samples)
        self.get_logger().info(f"已写入 {len(self.samples)} 行 → {self.csv_path}（RMSE={self._rmse():.3f}°）")


def main(argv: Optional[list] = None) -> int:
    rclpy.init(args=argv)
    node = None
    try:
        node = YawCompareNode()
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node is not None:
            # 收尾期间再来的 Ctrl-C 会打断 CSV 写入，只留半份文件
            try:
                signal.signal(signal.SIGINT, signal.SIG_IGN)
            except ValueError:
                pass
            node.dump_csv()
            node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
