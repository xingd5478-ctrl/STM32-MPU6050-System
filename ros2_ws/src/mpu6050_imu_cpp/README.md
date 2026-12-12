# mpu6050_imu_cpp · C++ / rclcpp 版本

同一个 40 字节遥测协议，第二套实现：**C++17 解析器 + rclcpp 节点**。

存在的理由很简单——简历上写了 C++，就得有 C++ 的代码。这个包让「C++」从技能栏里的一个词，
变成 `ros2_ws/src/` 里一个能编译、能测试、能和 Python 版逐字节对得上的目录。

---

## 1. 结构

```
mpu6050_imu_cpp/
├── include/mpu6050_imu_cpp/frame_parser.hpp   # 接口（纯 C++17，零 ROS 依赖）
├── src/frame_parser.cpp                       # 环形缓冲 + 状态机 + CRC16
├── src/imu_node.cpp                           # rclcpp 节点：termios 串口 → sensor_msgs/Imu
├── tools/frame_dump.cpp                       # 离线解析 CLI（g++ 直接可编）
├── test/test_frame_parser.cpp                 # 32 项断言，无需 ROS / gtest
├── CMakeLists.txt                             # ament_cmake
└── package.xml
```

**分层意图**：`frame_parser` 是纯算法，不 include 任何 ROS 头文件——所以它能在没有 ROS 的机器上
单独编译、单独测试。这是刻意的：**协议解析不该被中间件绑架**。

---

## 2. 和 Python 版的关系

两套实现，同一个协议，**互为对照**：

| | Python (`mpu6050_imu`) | C++ (`mpu6050_imu_cpp`) |
|---|---|---|
| 解析 | `protocol.py` FrameParser | `frame_parser.cpp` FrameParser |
| 缓冲 | `bytearray` + 切片 | 固定容量**环形缓冲区**（不重新分配） |
| 串口 | pyserial | termios（Linux 系统调用） |
| 节点 | rclpy | rclcpp |
| 用途 | 快速验证、离线分析、教学 | 生产路径、低延迟、可嵌入 |

**它们必须给出完全一致的结果**——否则说明其中一边有 bug。这一点已经用真机数据验证过（见下）。

---

## 3. 验证结果

### 3.1 单元测试：32 项断言全过

```
$ g++ -std=c++17 -O2 -I include src/frame_parser.cpp test/test_frame_parser.cpp -o test_frame_parser
$ ./test_frame_parser
[1] CRC16 标准校验值
[2] 单帧编解码往返
[3] 逐字节喂入（半包）
[4] 一次性喂 3 帧（粘包）
[5] 帧头前有垃圾数据
[6] 中间一帧 CRC 损坏，后续帧仍能解析
[7] 大量垃圾输入不会撑爆缓冲
[8] 加速度模长换算
----------------------------------------
[PASS]  通过 32 项，失败 0 项
```

### 3.2 与 Python 版逐字节一致（真机数据）

对 `ros2_ws/results/imu_real_60s.bin`（248454 字节、6159 帧）分别用两套实现解析，
输出 13 列 CSV 后逐行比对：

```
C++ 行数   : 6160
Python 行数: 6160
结果：完全一致（含表头）✅
```

统计量也一致：

| 指标 | C++ | Python |
|---|---|---|
| frames | 6159 | 6159 |
| crc_errors | 0 | 0 |
| resyncs | 14 | 14 |
| dropped_bytes | 2094 | 2094 |
| \|a\| 均值 | 1.1013 g | 1.1013 g |

### 3.3 rclcpp 节点

用 rclcpp 接口桩做了 `-fsyntax-only` 检查（`-Wall -Wextra`，0 warning）。
**完整编译需要装了 ROS2 的环境**，本机没有，所以只到语法级验证——这一点如实写明。

---

## 4. 怎么编译

### 走 colcon（需要 ROS2）

```bash
cd ~/ros2_ws
colcon build --packages-select mpu6050_imu_cpp
source install/setup.bash
ros2 run mpu6050_imu_cpp imu_node_cpp --ros-args -p source:=synthetic
```

### 不走 ROS（只要有 g++）

```bash
g++ -std=c++17 -O2 -I include src/frame_parser.cpp tools/frame_dump.cpp -o frame_dump
./frame_dump ../../results/imu_real_60s.bin out.csv
```

这条路径在 Windows + MinGW 上也验证过（g++ 15.2.0）。

---

## 5. 参数

| 参数 | 默认 | 说明 |
|---|---|---|
| `source` | `synthetic` | `serial` / `synthetic` |
| `port` | `/dev/ttyUSB0` | 串口设备 |
| `baud` | `460800` | 与固件一致 |
| `frame_id` | `imu_link` | TF 坐标系 |
| `publish_raw` | `true` | 是否发 `/imu/data_raw` |

发布：`/imu/data`（含姿态）、`/imu/data_raw`（仅六轴，给 EKF）。

---

## 6. 面试可以讲的三个点

**1. 为什么解析层不依赖 ROS**
协议解析是纯字节处理，绑到中间件上就没法单测、没法在工具链里复用。所以 `frame_parser`
零 ROS 依赖，节点只是它的一个使用者。

**2. 为什么用环形缓冲而不是 `std::vector` 追加**
100 Hz、每帧 40 字节的稳定流，如果每次 `append` 都可能触发扩容，就会有内存分配抖动和
指针失效风险。固定容量的环形缓冲是 O(1) 写入、零分配、可预测。

**3. 为什么两套实现都要有**
不是重复劳动——是**交叉验证**。6159 帧逐字节一致，比任何单方面的单元测试都更有说服力；
而且一旦哪边改了协议，比对会立刻发现。

---

## 7. 已知限制

- rclcpp 节点只做了语法级验证，**没有在装了 ROS2 的机器上跑过**
- termios 串口是 Linux 专用；Windows 下只能用 `source:=synthetic`
- 时间戳用接收时刻，会把串口/USB 抖动带进来（与 Python 版一致的问题）
