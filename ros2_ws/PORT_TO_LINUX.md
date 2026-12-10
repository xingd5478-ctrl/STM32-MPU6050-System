# 把 ROS2 这部分搬到 Linux 侧

> 双系统（Windows + Linux）场景下的拷贝与构建清单。
> 只搬 **ROS2 相关的最小集**，别把整个 1.3 GB 仓库搬过去——交叉编译产物和论文素材在 Linux 侧没用。

---

## 一、只需要拷这些

| 路径 | 必/可选 | 为什么 |
|---|---|---|
| `ros2_ws/` | **必须** | ROS2 工作空间本体（源码 ~200 KB） |
| `工具/can_replay.py` | 可选 | 在 Linux 上用 `can-utils` / `python-can` 验 CAN 时用 |
| `下位机/stm32mpu6050/can/mpu6050_imu.dbc` | 可选 | 用 `candump` 对照报文 |

**不用拷**：`下位机/`（固件在 Windows 上用 arm-none-eabi-gcc 编就行）、`上位机/`、`论文/`、`实验/`、`vibe-lab/`、任何 `build*/`、`__pycache__/`、`.pytest_cache/`。

本目录下已生成好一个打包文件，放在桌面：

```
C:\Users\xing2\Desktop\stm32-imu-linux.zip
├── ros2_ws/                    ← 整个工作空间，已剔除 build/install/log/pycache
├── tools/can_replay.py
├── can/mpu6050_imu.dbc
├── can/README.md
└── PORT_TO_LINUX.md            ← 本文件
```

---

## 二、三种拷贝方式

### 方式 A：从 Linux 直接挂载 Windows 分区（最快，不用 U 盘）

重启进 Linux，然后：

```bash
# 1. 找到 Windows 的 NTFS 分区（通常是最大的那个，TYPE 为 ntfs）
lsblk -f

# 2. 挂载（把 nvme0n1p3 换成你上一步看到的实际分区）
sudo mkdir -p /mnt/win
sudo mount -t ntfs3 /dev/nvme0n1p3 /mnt/win
```

> 内核不认 `ntfs3` 就用 `sudo mount -t ntfs-3g /dev/nvme0n1p3 /mnt/win`（需 `sudo apt install ntfs-3g`）。

```bash
# 3. 拷到 home（路径里有中文和空格，必须整体加引号）
cp -r "/mnt/win/Users/xing2/Desktop/STM32-MPU6050-System - 副本/ros2_ws" ~/

# 4. 卸载
sudo umount /mnt/win
```

**挂载报 read-only / 文件系统不干净？** 这是 Windows「快速启动」把分区标成了脏状态：

```bash
sudo ntfsfix /dev/nvme0n1p3        # 清脏标志，重启后可读写
```

根治：Windows 里 `控制面板 → 电源选项 → 选择电源按钮的功能 → 取消勾选「启用快速启动」`，并**彻底关机**（不是重启）后再进 Linux。

> 如果 Windows 盘开了 BitLocker，Linux 侧基本挂不上。这种情况直接用方式 B。

### 方式 B：U 盘（最稳）

1. Windows 里把桌面的 `stm32-imu-linux.zip` 解压到 U 盘
2. Linux 里插上 U 盘，文件管理器直接拷到 `~/`，或：

```bash
lsblk -f                          # 找到 U 盘，一般 /dev/sda1
sudo mkdir -p /mnt/usb
sudo mount /dev/sda1 /mnt/usb
cp -r /mnt/usb/stm32-imu-linux/ros2_ws ~/
sudo umount /mnt/usb
```

> U 盘用 **exFAT** 格式，FAT32 单文件不能超 4 GB 但这里无所谓；**别用 NTFS**，省得再踩一次权限问题。

### 方式 C：Git（顺便变成作品集，推荐长期用）

`ros2_ws` 是独立目录，天然适合单独开一个仓库：

```bash
# Windows 侧（仓库根目录下）
cd ros2_ws
git init && git add . && git commit -m "feat: ROS2 interface for STM32 IMU telemetry"
git remote add origin git@github.com:xingd5478-ctrl/stm32-imu-ros2.git
git push -u origin main
```

```bash
# Linux 侧
git clone git@github.com:xingd5478-ctrl/stm32-imu-ros2.git ~/ros2_ws
```

好处：简历里能直接甩一个 ROS2 仓库链接，而且以后两边同步只差一个 `git pull`。

---

## 三、Linux 侧准备（Ubuntu 22.04 + ROS2 Humble）

```bash
# 1. ROS2 Humble（官方脚本，二选一）
sudo apt install software-properties-common curl
sudo add-apt-repository universe
sudo curl -sSL https://raw.githubusercontent.com/ros/rosdistro/master/ros.key \
     -o /usr/share/keyrings/ros-archive-keyring.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/ros-archive-keyring.gpg] \
http://packages.ros.org/ros2/ubuntu $(. /etc/os-release && echo $UBUNTU_CODENAME) main" \
     | sudo tee /etc/apt/sources.list.d/ros2.list > /dev/null
sudo apt update && sudo apt install ros-humble-desktop

# 2. 编译工具与本包依赖
sudo apt install python3-colcon-common-extensions python3-rosdep python3-serial \
                 ros-humble-robot-localization
sudo rosdep init && rosdep update        # 若已 init 过会报错，忽略即可

# 3. 环境变量（写进 ~/.bashrc 免得每次 source）
echo "source /opt/ros/humble/setup.bash" >> ~/.bashrc
```

> 如果是 Ubuntu 24.04，把上面所有 `humble` 换成 `jazzy`。本包没有用到 Humble 独有 API，两个版本都能编。

---

## 四、构建与验证（按顺序，别跳步）

```bash
cd ~/ros2_ws

# 0. 先确认纯 Python 部分没问题（不需要 ROS2 环境）
cd src/mpu6050_imu && python3 -m pytest test -q && cd ~/ros2_ws
#   期望：28 passed

# 1. 编译
colcon build --packages-select mpu6050_imu --symlink-install
source install/setup.bash

# 2. 无硬件先跑通（最关键的一步）
ros2 launch mpu6050_imu imu_view.launch.py
#   期望：RViz 打开，IMU 姿态箭头随俯仰/横滚摆动

# 3. 确认话题都在
ros2 topic list | grep imu
ros2 topic hz /imu/data          # 期望约 100 Hz

# 4. 接真串口（板子插上之后）
ls /dev/ttyUSB* /dev/ttyACM*
sudo usermod -aG dialout $USER   # 然后注销重登
ros2 launch mpu6050_imu imu_view.launch.py source:=serial port:=/dev/ttyUSB0 baud:=460800

# 5. EKF 对照实验
ros2 launch mpu6050_imu ekf_compare.launch.py ekf_config:=ekf_raw.yaml
# Ctrl-C 后再跑 ekf_mag.yaml，比较两次打印的 RMSE
```

---

## 五、双系统特有的坑

| 坑 | 症状 | 处理 |
|---|---|---|
| Windows 快速启动 | NTFS 挂载 read-only | `sudo ntfsfix` 或关快速启动 + 彻底关机 |
| BitLocker | 分区挂不上 / 显示为 BitLocker | 改用 U 盘 |
| 路径带中文和空格 | `cp`/`colcon` 报路径不存在 | **整体加引号**；`ros2_ws` 内部本身全是 ASCII |
| 跨文件系统编译 | 在 `/mnt/win` 下直接 `colcon build` 极慢且可能失败 | 一定先 `cp` 到 `~/` 再编 |
| 带了 `__pycache__` | 版本不一致时 import 报奇怪的错 | 打包时已剔除；自己拷的话 `--exclude '__pycache__'` |
| CRLF 换行 | 一般无影响（Python 通用换行），但 `.sh` 会 `bad interpreter` | 本包没有 shell 脚本；已把 `setup.cfg`/`.gitignore` 统一成 LF |
| 两套系统的时钟差 8 小时 | 编译时间戳乱、`git` 提交时间怪异 | `timedatectl set-local-rtc 0`（让 Linux 用 UTC 写硬件时钟） |
| ROS2 版本不匹配 | `package.xml` 依赖找不到 | 确认 `source /opt/ros/<你装的版本>/setup.bash` |

---

## 六、验收清单

拷过去之后，按这个顺序打勾，任何一项不过就先解决它再往下：

- [ ] `python3 -m pytest test -q` → `28 passed`
- [ ] `colcon build` 无 error（warning 可以接受）
- [ ] `ros2 launch ... imu_view.launch.py` 能起，RViz 里姿态在动
- [ ] `ros2 topic hz /imu/data` 约 100 Hz
- [ ] `ros2 topic echo /imu/telemetry --once` 能看到 9 个数字
- [ ] `ekf_compare.launch.py` 能同时起 ekf_node 和 compare_node
- [ ] Ctrl-C 后生成 `yaw_compare.csv`

---

## 七、两边怎么保持同步

改代码只在**一边**改，别两边各改一份。建议：

- **ROS2 相关改动 → 在 Linux 侧改**，改完 `git push`，Windows 侧 `git pull`；
- **固件改动 → 在 Windows 侧改**（有 arm-none-eabi-gcc 和 Keil 环境），编译验证后再提交；
- 如果暂时不想用 Git，就用 U 盘，但每次拷之前先确认哪边是"最新版"，别覆盖掉。

> 最省事的做法：给 `ros2_ws` 单独开一个 GitHub 仓库（方式 C）。它体积极小，而且顺便成了你简历上的一个作品链接。
