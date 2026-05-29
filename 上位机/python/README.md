# MPU6050 数据采集系统 — Python 上位机说明书

## 概述

Python 版上位机是系统的标准 PC 端软件，提供串口数据接收、实时波形显示、滤波处理、频谱分析、3D 姿态可视化和数据记录等功能。免 License、轻量部署，跨平台支持 Windows / Linux / macOS。

## 环境要求

- **Python** ≥ 3.10
- **操作系统**：Windows / Linux / macOS

### 安装依赖

```bash
cd python
pip install -r requirements.txt
```

依赖清单：

| 包 | 用途 |
|------|------|
| PyQt5 | GUI 框架 |
| pyqtgraph | 高性能实时绘图 (基于 OpenGL) |
| pyserial | 串口通信 |
| numpy | 数值计算 |
| scipy | 巴特沃斯滤波器、信号处理、模态分析、时频图 |
| PyOpenGL | 3D 姿态可视化 (可选) |
| matplotlib | 分析工具箱图表 |
| h5py | HDF5 数据导出 (可选) |

## 快速启动

```bash
cd python
python main.py
```

## 界面说明

### 主窗口布局

```
┌────────────┬──────────────────────────────────────────────┐
│  串口配置   │  Tab: 波形 | 频谱 | 3D姿态                  │
│  滤波配置   │                                              │
│  数据记录   │          (实时绘图区域)                      │
│  状态信息   │                                              │
├────────────┴──────────────────────────────────────────────┤
│                    状态栏                                  │
└───────────────────────────────────────────────────────────┘
```

### 左侧面板

#### 串口配置

- **端口**：下拉选择可用串口，点击「刷新」重新扫描
- **波特率**：默认 460800，与 STM32 固件一致
- **CLI 命令**：直接向 MCU 发送 CLI 指令（如 `rate 100`、`dlpf 2`）
- **连接/断开**：切换串口连接状态

#### 滤波配置

- **类型**：下拉选择滤波算法（8 种）
- **参数**：根据算法类型动态调整（窗口大小/截止频率/强度等）
- **重置滤波器**：将所有通道滤波器状态清零

#### 数据记录

- **开始/停止记录**：将实时数据写入 CSV 文件
- 支持定时自动停止（时/分设置 + 倒计时显示）
- CSV 文件保存在 `recordings/` 目录，文件名含时间戳

#### 状态信息

- **帧数**：累计接收有效帧数
- **帧率**：EMA 平滑后的实际传感器帧率（FPS）
- **掉帧**：序列号跳跃检测到的丢帧数
- **错误**：CRC 校验失败 + 通信错误数
- **序列号**：最新帧的 15-bit 序列号
- **滤波**：当前滤波算法名称

## 功能详解

### 1. 串口通信协议

与 STM32 固件一致，采用 **20 字节 FRAME_RAW_6AXIS 二进制帧**：

| 偏移 | 字节 | 内容 | 类型 |
|------|------|------|------|
| 0~1 | 2 | 帧类型 (0xAADD) | uint16 BE |
| 2 | 1 | 有效载荷长度 (18) | uint8 |
| 3~4 | 2 | 15-bit 序列号 | uint16 LE |
| 5 | 1 | 预留 | uint8 |
| 6~7 | 2 | 加速度 AX | int16 LE |
| 8~9 | 2 | 加速度 AY | int16 LE |
| 10~11 | 2 | 加速度 AZ | int16 LE |
| 12~13 | 2 | 陀螺仪 GX | int16 LE |
| 14~15 | 2 | 陀螺仪 GY | int16 LE |
| 16~17 | 2 | 陀螺仪 GZ | int16 LE |
| 18~19 | 2 | CRC16-CCITT | uint16 LE |

处理流程：
1. 查找帧头 `0xAA 0xDD`
2. CRC 校验 bytes 0~17
3. 加速度原始值 → mg (除以 16384 × 1000)
4. 陀螺仪原始值 → °/s
5. 姿态角由 PC 端通过加速度计计算（无需 Madgwick）

### 2. 实时波形显示

- **加速度** (mg)：AX(红)、AY(绿)、AZ(蓝)
- **角度** (°)：Pitch(橙)、Roll(绿)、Yaw(蓝)
- **角速度** (°/s)：GX(红)、GY(绿)、GZ(蓝)
- 滚动时间窗口：最近 10 秒
- 刷新率：~30 FPS

### 3. 滤波算法

| 算法 | 参数 | 说明 |
|------|------|------|
| 关闭 | - | 直通，不处理 |
| 移动平均 | 窗口 (3~50) | 滑动窗口均值，适合静态平滑 |
| 巴特沃斯低通 | 截止频率 (1~12 Hz) | IIR 滤波器，零相位延迟 |
| 中值滤波 | 窗口 (3~21，奇数) | 对脉冲噪声鲁棒 |
| 指数加权平均 | α×100 (1~99) | 递归加权，α 越大响应越快 |
| 互补滤波 | α×100 (90~999) | α 越接近 1 越平滑 |
| 卡尔曼滤波 | Q×1000 (1~100) | 定常噪声模型，2 状态 (角度 + 偏置) |
| 自适应卡尔曼 | 强度 (1~50) | 根据运动方差动态调整 Q 矩阵 |

每个通道有独立的滤波器实例，互不干扰。

### 4. 频谱分析

- **分析通道**：AX/AY/AZ/Pitch/Roll/Yaw/GX/GY/GZ，9 通道可选
- **FFT 参数**：512 点 Hanning 窗，100 Hz 采样率
- **显示**：幅值谱 (dB)
- **峰值自动标注**：前 5 个主要峰值，显示频率和幅值
- **更新率**：~3 Hz

### 5. 3D 姿态可视化

使用 PyOpenGL 渲染：
- **彩色立方体**：6 面不同颜色，便于识别朝向
- **坐标轴**：RGB = XYZ，长度 1.8 单位
- **旋转交互**：鼠标拖拽旋转视角，滚轮缩放
- **更新率**：10 Hz

### 6. 数据记录

- **格式**：CSV (逗号分隔文本)
- **存储路径**：`recordings/mpu6050_YYYYMMDD_HHMMSS.csv`
- 每 100 行自动 flush，防止丢数据

## 分析工具箱

通过菜单栏 **分析(A)** 可访问所有离线分析工具：

| 工具 | 功能 |
|------|------|
| 数据导出 | MAT / HDF5 格式导出 |
| 数据回放 | 加载 CSV 按原始时序回放 (0.25x~4x) |
| 时频图 (Spectrogram) | STFT + Welch PSD 功率谱密度 |
| 模态分析 (FDD) | 频域分解法：固有频率、振型、阻尼比 |
| 阻尼估计 | 半功率带宽法 + 对数衰减法对比 |
| Allan 方差 | ARW/偏置不稳定性/RRW 识别，卡尔曼 R/Q 优化 |
| 滤波对比 | 10 种滤波器批量对比 (RMSE/SNR) |

## 文件说明

| 文件 | 职责 |
|------|------|
| `main.py` | 主窗口 GUI (~800 行)：布局、信号连接、定时器 |
| `config.py` | 协议常量、通道名、颜色、显示参数 |
| `protocol.py` | CRC16-CCITT、20 字节帧解析、四元数→欧拉角 |
| `data_buffer.py` | 多通道循环缓冲区 |
| `filters.py` | 8 种滤波器 + 滤波器工厂 + FilterManager |
| `serial_thread.py` | QThread 后台串口读取与帧解析 |
| `recorder.py` | CSV 数据记录器 |
| `analysis/spectral.py` | FFT、峰值检测、频谱图 (STFT)、Welch PSD |
| `analysis/allan_variance.py` | Allan 方差、ARW/偏置不稳定性/RRW、R/Q 优化 |
| `analysis/filter_comparison.py` | 批量滤波对比 (RMSE/SNR) |
| `analysis/data_exporter.py` | MAT / HDF5 数据导出 |
| `analysis/data_playback.py` | CSV 回放工作线程 |
| `analysis/modal/fdd.py` | 频域分解法 (FDD) 模态识别 |
| `analysis/modal/mac.py` | 模态置信准则 (MAC) 矩阵 |
| `analysis/modal/damping.py` | 半功率带宽 / 对数衰减 / EFDD 阻尼估计 |
| `analysis/modal/viewer.py` | 3D 模态振型动画 |
| `analysis/ui/analysis_dialogs.py` | 分析工具箱 UI 对话框 |
| `requirements.txt` | Python 依赖清单 |

## 开发扩展

### 添加新滤波器

在 `filters.py` 中继承 `BaseFilter`，实现 `filter(x) -> float` 和 `reset()`：

```python
class MyFilter(BaseFilter):
    def filter(self, x):
        return x
    def reset(self):
        pass
```

然后在 `FILTER_REGISTRY` 字典和 `_on_filter_change` 的 `param_cfg` 中添加条目。

### 修改帧格式

编辑 `config.py` 中的协议常量和 `protocol.py` 中的帧解析函数。确保 CRC16 算法与 STM32 固件一致 (CRC16-CCITT, poly=0x1021, init=0xFFFF)。

## 常见问题

### Q: 串口列表为空？

A: 检查 USB 转串口驱动是否安装 (CH340/CP210x)，或手动点击「刷新」。

### Q: 连接后无数据显示？

A: 检查 STM32 固件是否正常运行，波特率是否匹配 (460800)，串口号是否正确。

### Q: 3D 姿态不显示？

A: 需要安装 PyOpenGL：`pip install PyOpenGL`。部分系统可能需要额外安装 OpenGL 运行时库。

### Q: 数据记录文件在哪？

A: 在 `python/recordings/` 目录下，文件名格式 `mpu6050_YYYYMMDD_HHMMSS.csv`。

---

**文档版本**：V2.0  
**最后更新**：2026年5月7日  
**适用对象**：Python 上位机的使用者与开发者
