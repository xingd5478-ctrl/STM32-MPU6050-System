# ros2_ws · STM32 IMU 的 ROS2 工作空间

```
ros2_ws/
├── src/
│   ├── mpu6050_imu/           # 功能包（ament_python）
│       ├── mpu6050_imu/
│       │   ├── protocol.py    # 0xBADD/0xAA55/0xAADD 帧解析 + CRC16（纯标准库）
│       │   ├── kinematics.py  # 四元数 / 欧拉角 / 加计解算倾角（纯标准库）
│       │   ├── sources.py     # serial / replay / synthetic 三种数据源
│       │   ├── imu_node.py    # rclpy 节点：字节流 → sensor_msgs/Imu
│       │   └── compare_node.py# MCU 卡尔曼 vs robot_localization EKF 对照
│       ├── launch/            # imu_view / ekf_compare
│       ├── config/            # ekf_raw.yaml / ekf_mag.yaml / *.rviz
│       ├── test/              # 31 个 pytest 用例（不需要 ROS2）
│       └── README.md          # ← 详细说明看这个
│   └── mpu6050_imu_cpp/       # 功能包（ament_cmake，C++ 版）
│       ├── include/…/frame_parser.hpp   # 环形缓冲 + 状态机 + CRC16（零 ROS 依赖）
│       ├── src/imu_node.cpp             # rclcpp 节点 + termios 串口
│       ├── tools/frame_dump.cpp         # 离线解析 CLI（g++ 直接可编）
│       ├── test/test_frame_parser.cpp   # 32 项断言（不需要 ROS）
│       └── README.md                    # 与 Python 版逐字节一致性的验证记录
├── tools/
│   └── plot_yaw_compare.py    # 把两组 EKF 的 CSV 画成对比图
├── results/                   # 真机实测结果（CSV / 对比图 / 可回放原始字节）
└── .gitignore
```

## 三分钟上手

```bash
# 不用装 ROS2 也能验证解析逻辑（Windows / Linux 均可）
cd src/mpu6050_imu && python3 -m pytest test -q

# 装了 ROS2 之后
cd ~/ros2_ws && colcon build --packages-select mpu6050_imu && source install/setup.bash
ros2 launch mpu6050_imu imu_view.launch.py                  # 无硬件，合成信号
ros2 launch mpu6050_imu imu_view.launch.py source:=serial port:=/dev/ttyUSB0
```

## 验证状态（诚实说明）

| 部分 | 状态 |
|---|---|
| `protocol.py` / `kinematics.py` / `sources.py` | ✅ 30 个单元测试全部通过（本机 Python 3.12） |
| `imu_node.py` / launch | ✅ 2026-12-10 在 Ubuntu 24.04 + ROS 2 Jazzy 实跑：无头模式 100 Hz，`/imu/data`、`/imu/data_raw`、`/imu/telemetry`、`/imu/diagnostics` 四路话题正常 |
| `ekf_compare`（合成数据） | ✅ 实跑 30 s：仅陀螺+加计 RMSE ≈ 5.4° 且持续增大；加磁力计 RMSE ≈ 0.19° |
| `ekf_compare`（真机数据） | ✅ 2026-12-10 实跑 60 s：仅陀螺+加计 RMSE ≈ **20.6°**（线性漂移到 35°）；加磁力计 RMSE ≈ **0.07°** |
| 与真实固件的对接 | ✅ STM32F103 + GY-87（MPU6050 + QMC5883L@0x0D）实机验证：100 Hz、CRC 0 错误、录制/回放正常。固件已加冷启动重试与全 0 自愈，冷上电实测通过 |
| RViz 图形界面 | ✅ 2026-12-10 实机验证：RViz 31 fps，Fixed Frame `odom`，IMU 姿态座标轴随板子转动 |

> 建议先跑 `source:=synthetic`，确认 RViz 里有姿态在动，再接真串口——
> 这样出问题能立刻区分是「节点问题」还是「硬件/接线问题」。

## results/ 里的真机数据

| 文件 | 内容 |
|---|---|
| `real_raw.csv` / `real_mag.csv` / `real_compare.png` | 真机连续跑 60 s 的两次对照（raw RMSE 20.65°，mag 0.07°） |
| `replay_raw.csv` / `replay_mag.csv` / `replay_compare.png` | **同一份** 60 s 原始字节分别喂给两组 EKF（raw 20.18°，mag 0.05°） |
| `imu_real_60s.bin` | 固件原始字节流（录制时板子静止），无硬件也能回放 |

```bash
# 无硬件回放真机数据
ros2 launch mpu6050_imu imu_view.launch.py source:=replay replay_path:=$HOME/ros2_ws/results/imu_real_60s.bin

# 用同一份回放数据重跑 A/B（各 60 s）
ros2 launch mpu6050_imu ekf_compare.launch.py source:=replay \
    replay_path:=$HOME/ros2_ws/results/imu_real_60s.bin ekf_config:=ekf_raw.yaml
```
