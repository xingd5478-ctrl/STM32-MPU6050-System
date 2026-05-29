<p align="center">
  <img src="https://img.shields.io/badge/Platform-STM32F103-03234B?style=flat&logo=stmicroelectronics&logoColor=white" alt="STM32">
  <img src="https://img.shields.io/badge/RTOS-FreeRTOS-4CAF50?style=flat" alt="FreeRTOS">
  <img src="https://img.shields.io/badge/IMU-MPU6050-2196F3?style=flat" alt="MPU6050">
  <img src="https://img.shields.io/badge/Python-3.10+-3776AB?style=flat&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/MATLAB-R2020a+-0076A8?style=flat" alt="MATLAB">
  <img src="https://img.shields.io/badge/Status-110_Experiments-success?style=flat" alt="Experiments">
</p>

<h1 align="center">基于 Allan 方差的 MEMS 陀螺仪噪声建模<br>与自适应卡尔曼滤波</h1>

<p align="center"><strong>从传感器噪声建模 → 卡尔曼滤波参数优化 → 移动机器人实验验证</strong><br>
邢栋 · 天津中德应用技术大学 机械工程学院 · 2026</p>

---

## 项目概述

本项目针对 MEMS 陀螺仪（MPU6050）在实际机器人应用中"参数怎么设"这一核心工程问题，建立了一条完整的技术链路：

```
Allan 方差噪声建模 → R/Q 参数映射 → 自适应策略设计 → 110 次实物实验 → 工程准则
```

**核心发现**：传统方法中 R/Q 比值从 100 被 Allan 方差校正为 **0.91**（理论误差仅 9.9%），自适应卡尔曼滤波在 Pitch/Roll 通道上 RMSE 降低 **2.3–2.7×**（p < 0.001）。

---

## 技术亮点

| 维度 | 成果 |
|:---|:---|
| **噪声建模** | 2 小时静态 Allan 方差采集（72 万帧），标定 ARW = 6.02°/√h，RRW = 6.31 (°/s)/√h |
| **参数映射** | 首次提出 Allan 方差 → Kalman R/Q 的工程映射方法，校正因子 109× |
| **自适应策略** | 上界约束连续谱系：无上界→发散 / 宽松→退化为观测复制 / 紧上界→稳健 |
| **实验验证** | 110 次独立实物实验（偏航 90 次 + Pitch/Roll 20 次） |
| **滤波对比** | 6 种方案同数据 PK：经验默认 / Allan固定 / Allan自适应 / Sage-Husa / IAE / 模糊逻辑 |
| **闭环仿真** | PID 闭环控制仿真，Allan 优化组控制精度提升 3.2–3.5× |

---

## 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                     上位机（Python / MATLAB）              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐│
│  │ 实时波形  │  │ 滤波对比  │  │ 频谱分析  │  │ Allan方差 ││
│  │ PyQt5    │  │ 6方案PK   │  │ FFT/PSD  │  │ 双对数拟合 ││
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘│
├─────────────────────────────────────────────────────────┤
│              UART 460800 baud · CRC16 校验              │
├─────────────────────────────────────────────────────────┤
│                  下位机（STM32F103C8T6）                   │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────┐│
│  │ FreeRTOS  │  │ 100Hz    │  │ 20字节二  │  │ Kalman   ││
│  │ 多任务调度 │  │ I²C 采集  │  │ 进制帧协议 │  │ 自适应滤波 ││
│  └──────────┘  └──────────┘  └──────────┘  └──────────┘│
└─────────────────────────────────────────────────────────┘
```

---

## 目录结构

```
├── 上位机/
│   ├── python/          # PyQt5 上位机（实时波形 + 滤波 + FFT）
│   └── matlab/          # MATLAB 分析工具（Allan 方差 + 蒙特卡洛）
├── 下位机/
│   ├── stm32mpu6050/    # FreeRTOS + 100Hz I²C 采集固件
│   ├── arduino/         # Arduino 备选平台
│   ├── bootloader/      # STM32 串口 Bootloader
│   └── stm32接线示意图/  # 硬件接线图
├── 实验/                # 实验脚本 + 标准流程 + 闭环验证
├── 工具/                # 辅助工具（flash / parse / build）
└── 文档/                # 技术说明文档
```

---

## 硬件配置

| 组件 | 型号 / 参数 |
|:---|:---|
| 主控 | STM32F103C8T6（72 MHz, 64 KB Flash, 20 KB SRAM） |
| 传感器 | MPU6050（6 轴 IMU, I²C 400 kHz, PB6/PB7） |
| 通信 | USART1 (PA9/PA10), 460800 baud, 20 字节二进制帧 + CRC16 |
| 采样率 | 100 Hz（10 ms 定时器中断驱动） |

---

## 快速开始

### 1. 烧录下位机

```bash
cd 下位机/stm32mpu6050
cmake -B build -G Ninja
cmake --build build
python ../../scripts/flash_stm32.py --port COM16
```

### 2. 运行 Python 上位机

```bash
cd 上位机/python
pip install pyqt5 pyqtgraph numpy scipy pyserial
python main_window.py --port COM16 --baud 460800
```

### 3. 运行闭环验证

```bash
cd 实验
python closed_loop_validate.py --port COM16 --duration 35
```

---

## 实验矩阵

| 实验编号 | 内容 | 数据量 | 核心结论 |
|:---|:---|:---:|:---|
| 实验一 | Allan 方差静态采集 | 72 万帧 | Z 轴 ARW=6.02°/√h, RRW=6.31 (°/s)/√h |
| 实验二 | R/Q 参数映射 | — | R/Q: 100 → 0.91（校正 109×） |
| 实验三 | 偏航通道控制 | 90 次 | 偏航瓶颈：加速度计无法感知 Z 轴旋转 |
| 实验四 | Pitch/Roll 验证 | 20 次 | Allan 优化 2.3–2.7× RMSE 提升 |
| 闭环仿真 | PID 闭环 | 35 s | Allan 优化 3.2–3.5× 控制精度提升 |

---

## 关键结论

> **"上界约束连续谱系"**：自适应卡尔曼滤波的性能不是"好"或"坏"，而是一个由协方差上界约束控制的**连续谱**。
> - 无上界 → 滤波器发散
> - 宽松上界 → 退化为观测复制（无滤波效果）
> - **紧致上界** → 稳健滤波，最优性能
>
> 这一发现为工程中"怎么设 R/Q"提供了明确的定量准则。

---

<p align="center"><sub>本项目为大疆创新实习申请作品附件 · DJI Internship Portfolio</sub></p>
