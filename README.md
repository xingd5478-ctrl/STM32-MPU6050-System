# STM32 九轴惯性系统 · MEMS 标定与多源融合

STM32F103C8T6 + MPU6050 + QMC5883L/HMC5883L 的九轴姿态系统。
从传感器选型、PCB、FreeRTOS 固件、自定义帧协议，到 Allan 方差标定、
有界自适应卡尔曼滤波，再一路接到 ROS2 与 CAN 总线。

> 关键词：MEMS 惯性器件 / Allan 方差 / 自适应卡尔曼 / 多源融合 / ROS2 / CAN

---

## 三个数字

| 指标 | 结果 |
|---|---|
| 采集链路 | 100 Hz，单次 72 万帧；真机 60 s 实测 **CRC 错误 0、丢帧 0** |
| 姿态精度 | 俯仰/横滚 RMSE **1.251°/2.014° → 0.790°/1.191°**（改善 1.58×/1.69×） |
| EKF 对照 | 同一段真机数据，仅陀螺+加计偏航 RMSE **20.65°**；融合磁力计后 **0.071°**（**291×**） |

---

## 系统链路

```
MPU6050 ─┐                        ┌─ C# 上位机（63 项测试，主用）
         ├─ I2C1 (PB6/PB7) ─ STM32F103C8T6 ─┼─ ROS2 (sensor_msgs/Imu → robot_localization)
QMC5883L ┘   100 kHz            FreeRTOS   └─ CAN1 (PB8/PB9, 500 kbit/s, DBC)
                                   │
                        0xBADD 40B 帧 / CRC16 / 100 Hz / 460800 bps
```

---

## 目录导航

| 目录 | 内容 |
|---|---|
| `下位机/` | STM32 固件：FreeRTOS 五任务、帧协议、Bootloader、CAN 输出、单元测试 |
| `下位机/stm32mpu6050/can/` | CAN 报文设计与 DBC（0x180~0x183） |
| `上位机/` | C# WPF 上位机（主力）、MATLAB、Python 三套 |
| `ros2_ws/` | ROS2 功能包：遥测帧 → `sensor_msgs/Imu` → EKF 对照实验 |
| `实验/` | 实验数据、闭环验证、深度分析脚本 |
| `图纸/` | A3 电气图 4 张（DWG/DXF/PDF/PNG） |
| `软著/` | 软件著作权申请材料 |
| `文档/` | 系统说明书、原理、未来展望 |
| `00-索引/` | 项目总览与目录规范（**从这里开始看**） |
| `vibe-lab` | 浏览器端可视化工具集（MIT）—— 独立仓库 [xingd5478-ctrl/vibe-lab](https://github.com/xingd5478-ctrl/vibe-lab)，[在线站点](https://xingd5478-ctrl.github.io/vibe-lab/) |

---

## 快速开始

### 固件（Windows / Linux 均可）

```bash
cd 下位机/stm32mpu6050
cmake --preset Release
cmake --build --preset Release        # 产物: build/Release/stm32mpu6050.{elf,hex,bin}
```

当前占用：RAM 76%、FLASH 75%（含 CAN 模块）。

### C# 上位机（主力，Windows）

```bash
dotnet build 上位机/csharp/Mpu6050Host.csproj
dotnet test  上位机/csharp/Mpu6050Host.Tests/Mpu6050Host.Tests.csproj
```

### ROS2（Linux / WSL）

```bash
cd ~/ros2_ws
colcon build --packages-select mpu6050_imu --symlink-install
source install/setup.bash
ros2 launch mpu6050_imu imu_view.launch.py            # 无硬件也行，用合成信号
ros2 launch mpu6050_imu imu_view.launch.py source:=serial port:=/dev/ttyUSB0
```

详见 [ros2_ws/README.md](ros2_ws/README.md)；真机实验记录见
[ros2_ws/results/ANALYSIS.md](ros2_ws/results/ANALYSIS.md)。

### CAN（需要外接收发器）

见 [下位机/stm32mpu6050/can/README.md](下位机/stm32mpu6050/can/README.md)。
PC 侧解码/回放：`python 工具/can_replay.py --selftest`（221 项自检，无需硬件）。

---

## 通信协议（0xBADD，40 字节，小端）

| 偏移 | 长度 | 字段 |
|---|---|---|
| 0–1 | 2 | 帧头 `0xBA 0xDD` |
| 2 | 1 | 序号 |
| 3–4 / 5–6 | 2+2 | 卡尔曼偏航 / 目标偏航（0.1°） |
| 7–10 | 4 | 左右电机 PWM |
| 11–22 | 12 | 加速度 / 角速度 原始值（int16） |
| 23–25 | 3 | 急停 / 方向模式 / 指令回显 |
| 26–29 | 4 | 采集耗时 / 丢步计数 / 版本 |
| 30–37 | 8 | 陀螺偏航 / 磁航向 / 卡尔曼增益 / 标志 |
| 38–39 | 2 | CRC16-CCITT（poly 0x1021, init 0xFFFF） |

Python 侧解析实现：[`ros2_ws/src/mpu6050_imu/mpu6050_imu/protocol.py`](ros2_ws/src/mpu6050_imu/mpu6050_imu/protocol.py)
（纯标准库，31 个单元测试覆盖半包/粘包/帧头错位/CRC 损坏恢复）。

---

## 论文与软著

- **期刊论文（第一作者，Submitted）**
  *When Does Allan-Variance Calibration Help? Observability-Bounded Performance of Adaptive Kalman Filtering for Low-Cost MEMS Gyroscopes.*
  核心结论：偏航失效源于重力轴不可观测，而非调参失误；给出有界自适应 Q 的闭式安全界。
- **软件著作权**：申请材料见 `软著/`。

---

## 已知限制

- CAN 模块已完成编译链接与 221 项离线自检，**尚未在真实总线上验证**（缺收发器）。
- 六面标定与温度漂移补偿**尚未完成**：真机数据显示加速度模长偏高 10.1%、陀螺 X 轴零偏 −4.52 °/s。
- ROS2 节点的真机链路已验证，但 `colcon build` 与 RViz 仅在 Linux 侧运行。

---

## License

MIT（`vibe-lab/` 子项目同样为 MIT）。
