# 3 分钟演示视频 · 分镜与命令

> 目的：让面试官在 180 秒内看到「这块硬件 + 这套代码 + 这个结论」。
> 全部镜头**不需要硬件**，用 `source:=synthetic` 就能录完；等板子回来了再补一段真机的。

---

## 一、录制前准备

三个终端（或一个 tmux 窗口切三格）：

```bash
# 终端 1：核心节点
ros2 launch mpu6050_imu imu_view.launch.py

# 终端 2：把关键指标画成曲线（kf_gain、偏航三路对比）
rqt_plot /imu/telemetry/data[0] /imu/telemetry/data[1] /imu/telemetry/data[2]

# 终端 3：帧率与 CRC 健康度
ros2 topic hz /imu/data
```

录屏工具：Windows 用 Win+G / OBS；Linux 用 `peek` 或 `obs`。
分辨率 1920×1080，RViz 背景保持深色（配置里已经是 `30;30;34`）。

**先跑 10 秒再开始讲**，让曲线有内容。

> 画面运动用 `source:=synthetic` 最稳。`results/imu_real_60s.bin` 是真机静止数据，
> 只适合证明链路/回放；要录带动作的真机片段，插板子后跑：
> `ros2 run mpu6050_imu imu_node --ros-args -p source:=serial -p port:=/dev/ttyUSB0 -p record_path:=$HOME/ros2_ws/results/imu_motion.bin`（录 60 s 后 Ctrl-C）

---

## 二、分镜

### 0:00–0:20　一句话说清做了什么

画面：一张架构图（用 `开题报告/04-素材/图片素材/arch_src.drawio` 导出的图）。

口播：
> "这是我做的九轴惯性系统。STM32F103 采集 MPU6050 和磁力计，100 Hz 通过自定义帧协议
> 发给上位机，帧头 0xBADD、40 字节、CRC16 校验。这套代码现在接了 ROS2，
> 这颗传感器在系统里就是一颗标准 IMU。"

### 0:20–1:10　实时姿态 + 指标

画面：RViz 里 IMU 姿态箭头随俯仰/横滚摆动；右侧 `rqt_plot` 三路偏航曲线。

口播：
> "左边是 RViz 里的姿态，右边三条线分别是 MCU 卡尔曼输出的偏航、纯陀螺积分的偏航、
> 磁力计算出来的航向。可以看到陀螺积分那条在缓慢漂，磁力计那条被锚住——
> 卡尔曼做的事就是在这两者之间做加权。"

**停留 20 秒以上**，让观众看到漂移。

### 1:10–2:20　EKF 对照实验（这是全场的技术核心）

画面：切到另一个终端，跑 `ekf_compare.launch.py`，先 `ekf_raw.yaml` 再 `ekf_mag.yaml`。

```bash
ros2 launch mpu6050_imu ekf_compare.launch.py ekf_config:=ekf_raw.yaml
# Ctrl-C 后
ros2 launch mpu6050_imu ekf_compare.launch.py ekf_config:=ekf_mag.yaml
```

口播：
> "同一份数据，我喂给 robot_localization 的 EKF 两次。
> 第一次只给陀螺和加计——偏航偏差随时间单调增大，因为没有绝对航向观测，
> 重力轴不可观测，任何滤波器都锚不住。
> 第二次把磁力计的偏航也融合进去——偏差稳在 ±1 度以内。
> 这两组 RMSE 的差值，就是'加一颗磁力计值多少'的定量答案。"

画面：把两次的 `yaw_compare.csv` 用 matplotlib 画在一张图上叠放。
如果不方便现场重跑两分钟，可以直接展示已生成的 `results/replay_compare.png`
（同一份真机数据：raw RMSE 20.18°，mag 0.05°）。脚本见下方「附录」。

### 2:20–3:00　代码与验证

画面：VS Code 里滚过 `protocol.py` 的帧表注释 + 终端跑测试。

```bash
cd src/mpu6050_imu && python3 -m pytest test -q
# 30 passed
```

口播：
> "解析层是纯标准库，30 个单元测试覆盖了半包、粘包、帧头错位、CRC 被打坏的恢复，
> 以及旧协议的兼容。这一层不依赖 ROS，所以在没有 ROS 的机器上也能验证。
> 下一步我在做 CAN 输出，同一份数据能直接进车载总线。"

**结尾停 2 秒**，别急着关。

---

## 三、附录：把两组 CSV 画成一张图

脚本已经放在仓库里（只依赖 matplotlib，不需要 pandas）：

```bash
cd ~/ros2_ws
# 直接复现已生成的真机对比图
python3 tools/plot_yaw_compare.py results/replay_raw.csv:仅陀螺+加计 results/replay_mag.csv:+磁力计 -o results/replay_compare.png
```

图例里会自动带上 RMSE；不写冒号后的名字就直接用文件名。
本机实测参考值：合成数据 30 s → raw RMSE ≈ 5.4°、mag ≈ 0.19°；
**真机 GY-87 60 s → raw ≈ 20.6°（漂移到 35°）、mag ≈ 0.07°**。
视频里优先用真机那组，数字更有冲击力。

---

## 四、录制检查清单

- [ ] 视频开头 10 秒内出现「STM32 / 100 Hz / CRC16 / ROS2」四个词
- [ ] 至少有一处「问题 → 定位 → 解决」的叙事（偏航不可观测）
- [ ] 有具体数字（0.79°、1.58×、±1°、30 个测试）
- [ ] 没有出现「大概」「应该是」这类词
- [ ] 时长 ≤ 3:30，文件 < 100 MB，上传 B 站设为「仅通过链接访问」
- [ ] 简历和 GitHub README 首屏都放这个链接
