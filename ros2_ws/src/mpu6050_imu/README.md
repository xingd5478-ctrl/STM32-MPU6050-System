# mpu6050_imu · ROS2 接口层

把 STM32F103 + MPU6050 固件发出来的 **0xBADD 40 字节遥测帧**，转成 ROS2 标准的
`sensor_msgs/Imu`，并接 `robot_localization` 做 EKF 对照实验。

这一层的作用：让这套硬件在 ROS2 生态里「像一颗正常 IMU 一样被使用」——
Nav2、slam_toolbox、robot_localization 都不需要知道底下是串口还是 CAN。

---

## 1. 依赖

| 依赖 | 说明 |
|---|---|
| ROS 2 Jazzy（本机实测；Humble 及以上亦可） | Ubuntu 24.04 / WSL2 均可 |
| `robot_localization` | `sudo apt install ros-jazzy-robot-localization` |
| `rviz2` | 桌面版自带 |
| `python3-serial` | `sudo apt install python3-serial` |
| `matplotlib` | 只在画对比图时需要：`pip install matplotlib` |

**注意**：本包的核心解析逻辑（`protocol.py` / `kinematics.py`）**只依赖标准库**，
可以在 Windows 上直接跑单元测试，不需要装 ROS2。

---

## 2. 构建

```bash
# 把整个 ros2_ws 目录拷到 Linux 侧（WSL 里不要放在 /mnt/c，编译会非常慢）
mkdir -p ~/ros2_ws && cp -r ros2_ws/src ~/ros2_ws/

cd ~/ros2_ws
colcon build --packages-select mpu6050_imu --symlink-install
source install/setup.bash
```

---

## 3. 运行

### 3.1 没有硬件也能跑（推荐先跑这个）

```bash
ros2 launch mpu6050_imu imu_view.launch.py
```

用合成信号模拟「俯仰/横滚正弦摆动 + 偏航慢转」，RViz 里能直接看到姿态在动。
**这条链路和真实硬件走的是同一段解析代码**，只是数据源换成了 `SyntheticSource`。
合成源故意带了 **0.3 °/s 的陀螺零偏**（真实 MEMS 也有），这样纯陀螺积分的偏航才会漂，
第 5 节的对照实验才能复现。

### 3.2 接真实硬件

```bash
# 先确认串口权限
sudo usermod -aG dialout $USER      # 重新登录生效
# 或者临时：sudo chmod 666 /dev/ttyUSB0

ros2 launch mpu6050_imu imu_view.launch.py source:=serial port:=/dev/ttyUSB0 baud:=460800
```

### 3.3 录一段再回放（做演示视频用）

```bash
# 录制原始字节（不丢帧，可直接回放）
ros2 run mpu6050_imu imu_node --ros-args -p source:=serial -p port:=/dev/ttyUSB0 \
    -p record_path:=/tmp/imu_2min.bin

# 回放
ros2 launch mpu6050_imu imu_view.launch.py source:=replay replay_path:=/tmp/imu_2min.bin
```

回放时可用 `speed:=0.5` 慢放，`speed:=2.0` 快放。

---

## 4. 话题

| 话题 | 类型 | 说明 |
|---|---|---|
| `/imu/data_raw` | `sensor_msgs/Imu` | 只有六轴，`orientation_covariance[0] = -1`（按 REP-145 表示姿态不可用）。给 EKF 用 |
| `/imu/data` | `sensor_msgs/Imu` | 六轴 + 姿态。横滚/俯仰由加计解算，偏航来自 MCU 端卡尔曼（含磁力计） |
| `/imu/telemetry` | `std_msgs/Float32MultiArray` | `[yaw_mcu, yaw_gyro, yaw_mag, kf_gain, q_mult, acq_time_us, missed, seq, crc_err]`（第 6 个是**采集任务耗时**，不是抖动） |
| `/imu/diagnostics` | `diagnostic_msgs/DiagnosticArray` | 1 Hz。帧率、CRC 错、缓冲字节数 |
| `/imu/yaw_compare` | `std_msgs/Float32MultiArray` | 对照节点发：`[yaw_mcu, yaw_ekf, diff, rmse, yaw_gyro, yaw_mag]` |

QoS：`BEST_EFFORT` + `KEEP_LAST(50)`，与常见 IMU 驱动一致（EKF 对此不敏感，但 rosbag 记录更省）。

---

## 5. EKF 对照实验（这个包的「论文级」用途）

```bash
# A 组：只有陀螺 + 加计，没有绝对航向
ros2 launch mpu6050_imu ekf_compare.launch.py ekf_config:=ekf_raw.yaml

# B 组：额外融合磁力计给出的偏航
ros2 launch mpu6050_imu ekf_compare.launch.py ekf_config:=ekf_mag.yaml
```

运行 60 s 后 `Ctrl-C`，`compare_node` 会把两条曲线写成 `yaw_compare.csv`。
实测参考值：合成数据 30 s → raw ≈ 5.4°、mag ≈ 0.19°；
**真机（GY-87，60 s）→ raw ≈ 20.6°（线性漂移到 35°）、mag ≈ 0.07°**。终端打印：

```
样本  3006 | RMSE  20.646° | 均值偏差 +17.293° | 最大偏差  34.063°
样本  3021 | RMSE   0.071° | 均值偏差  +0.000° | 最大偏差   0.306°
```

把两次的 CSV 叠成一张图：

```bash
cd ~/ros2_ws
python3 tools/plot_yaw_compare.py raw.csv mag.csv -o compare.png
# 或自定义图例：raw.csv:仅陀螺 mag.csv:+磁力计
```

**预期结果**：

| 配置 | 现象 | 原因 |
|---|---|---|
| `ekf_raw.yaml` | 偏差随时间单调增大 | 偏航没有任何绝对观测，纯陀螺积分，零偏必然累积 |
| `ekf_mag.yaml` | 偏差稳定在 ±1° 内 | 磁力计提供绝对航向，把积分漂移锚住了 |

两组 RMSE 的差值，就是「加一颗磁力计值多少」的定量证据——
和论文里「偏航失效源于重力轴不可观测，而非调参失误」是同一个结论的不同呈现方式。

> 安装角误差会带来一个恒定偏移，`compare_node` 默认用前 100 个样本估计并减掉
> （`align_initial:=true`）。要保留原始偏差就设 `align_initial:=false`。

---

## 6. 单元测试

```bash
# 不需要 ROS2，Windows / Linux 都能跑
cd src/mpu6050_imu
python3 -m pytest test -q
```

覆盖：CRC 标准校验值、40 字节帧逐字段编解码、半包/粘包/帧头错位/CRC 被打坏的恢复、
旧协议 0xAA55 / 0xAADD 兼容、欧拉角↔四元数往返、加计解算倾角、合成源与回放源。

---

## 7. 常见问题

| 现象 | 原因 |
|---|---|
| `crc_errors` 一直涨，`frames` 为 0 | 波特率不对（必须 **460800**），或接了别的设备 |
| `frames` 涨但 RViz 不动 | Fixed Frame 设成了 `odom` 但没有 TF；`imu_view` 里应该是 `imu_link` |
| 偏航一直缓慢转 | 正常。磁力计没标定/受干扰时偏航就是会漂，见第 5 节 |
| 上电后数据全 0 / `yaw_mag=0` | 旧固件只在启动时检测磁力计，CLI 的 `reset` 只重启 MPU6050，需按 RESET/重上电。**2026-12-10 起固件已加开机重试 + 连续 1 s 全 0 自愈**，正常上电即可；GY-87 实测为 QMC5883L（I2C 0x0D） |
| `Permission denied: '/dev/ttyUSB0'` | 没加 `dialout` 组 |
| `colcon build` 卡在 `/mnt/c` | WSL 跨文件系统 IO 慢，把代码拷到 `~/ros2_ws` |

---

## 8. 几个设计取舍（面试会被问）

**为什么发布两条话题 `/imu/data` 和 `/imu/data_raw`？**
这是 ROS 的通行做法（参考 `imu_filter_madgwick`）：`data_raw` 不带姿态，交给融合节点自己算；
`data` 带姿态，给不需要自己融合的消费者（RViz、可视化、快速验证）用。
两条分开，消费者各取所需，不会互相绑架。

**为什么姿态里偏航直接用 MCU 的，而横滚/俯仰用加计重算？**
固件只输出标量偏航（`current_yaw`），没有完整四元数；横滚/俯仰在静态/准静态下由重力方向
算已经足够准，而偏航靠重力是**不可观测**的——这正是必须用磁力计的原因。
所以这里的分工不是偷懒，是照着物理可观测性来的。

**时间戳为什么用接收时刻而不是设备时刻？**
固件帧里没有微秒级时间戳（只有 8 位序号和采集耗时统计）。用接收时刻会引入串口/USB 抖动，
所以节点同时把 `acq_time_us` 发到 `/imu/telemetry`，方便评估这条链路的实时性。
（注意：这个字段在固件里叫 `jitter`，实测恒定 2412 µs，实际含义是**一次采集任务的耗时**，
不是抖动——详见 `results/ANALYSIS.md`。）
要做严格的多传感器时间同步，下一步应该让固件在帧里加 32 位 tick（TIM2 计数）。
