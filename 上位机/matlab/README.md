# MPU6050 数据采集系统 — MATLAB 上位机

## 概述

MATLAB 版上位机是系统的核心分析与可视化平台，提供实时数据采集、信号处理、模态分析等完整工具链。所有算法均经过仿真验证，并可迁移至 Python 版。

---

## 环境要求

- **MATLAB** ≥ R2020a
- **工具箱**：Signal Processing Toolbox、Curve Fitting Toolbox（部分功能）
- **操作系统**：Windows / Linux / macOS

---

## 快速启动

```matlab
cd matlab
run_all              % 运行所有演示脚本
app3                 % 启动 App Designer 上位机界面
demo_modal_analysis  % 运行模态分析演示
```

---

## 文件说明

### 核心应用

| 文件 | 职责 |
|------|------|
| `app3.mlapp` | App Designer 上位机主界面（交互式 GUI） |
| `app3_exported.m` | 导出的 MATLAB 类定义（可与 Git 对比） |

### 数据采集与处理

| 文件 | 职责 |
|------|------|
| `DataBuffer.m` | 多通道循环缓冲区（与 Python 版接口一致） |
| `FilterAlgorithms.m` | 7 种在线滤波算法（Kalman / 互补 / 移动平均 / Butterworth / 中值 / EWMA / 自适应 Kalman） |
| `adaptive_kalman_filter.m` | 自适应卡尔曼滤波器（根据运动方差动态调 Q） |
| `calc_optimal_RQ.m` | Allan 方差驱动的 Kalman R/Q 参数自动优化 |

### 传感器标定

| 文件 | 职责 |
|------|------|
| `computeAllan.m` | Allan 方差分析：ARW / 零偏不稳定性 / RRW 识别 |
| `fft_analysis.m` | FFT 频谱分析 + 峰值自动检测 |

### 模态分析

| 文件 | 职责 |
|------|------|
| `demo_modal_analysis.m` | 模态分析演示脚本（生成仿真数据 → FDD → MAC → 3D 振型） |
| `half_power_damping.m` | 半功率带宽法阻尼比估计 |
| `damping_logdec.m` | 对数衰减法时域阻尼估计 |

### 辅助模块 (`+filter` / `+modal` 包)

| 文件 | 职责 |
|------|------|
| `+filter/BaseFilter.m` | 滤波器基类（策略模式） |
| `+filter/MovingAverage.m` | 移动平均滤波器实现 |
| `+modal/FDD.m` | 频域分解法（FDD）模态识别：Welch PSD → SVD → 峰值搜索 |
| `+modal/DampingEstimator.m` | 阻尼比估计器（半功率带宽 + 对数衰减） |
| `+modal/MAC.m` | 模态置信准则（MAC）矩阵 |
| `+modal/ModeShapeViewer.m` | 3D 模态振型可视化动画 |

### 批量测试

| 文件 | 职责 |
|------|------|
| `run_all.m` | 一键运行所有测试与演示脚本 |
| `run_filter_comparison.m` | 滤波器批量对比（RMSE / SNR 指标） |
| `test_modal_tools.m` | 模态分析工具单元测试 |

---

## 界面说明

App Designer 上位机布局（`app3.mlapp`）：

```
┌──────────────────────────────────────────────────┐
│  串口配置  │  实时波形 (加速度 + 角度)           │
│  滤波配置  ├──────────────────────────────────────┤
│  数据记录  │  频谱分析 / 3D 姿态                  │
│  状态信息  │                                      │
├────────────┴──────────────────────────────────────┤
│                 状态栏                            │
└──────────────────────────────────────────────────┘
```

---

## 通信协议

与 STM32 固件采用 29 字节二进制帧通信：

| 偏移 | 长度 | 内容 | 格式 |
|------|------|------|------|
| 0~1 | 2B | 帧类型 (0xAA55) | uint16 |
| 2 | 1B | 载荷长度 (24) | uint8 |
| 3~4 | 2B | 序列号 | uint15 |
| 5 | 1B | 预留 | uint8 |
| 6~21 | 16B | 四元数 q0~q3 | float32×4 |
| 22~27 | 6B | 加速度 AX~AZ | int16×3 |
| 28~29 | 2B | CRC16-CCITT | uint16 |

---

## 功能详解

### 实时滤波

支持 7 种算法在线切换，参数可调：
- Kalman 滤波（定常模型 + 自适应）
- 互补滤波（α 可调）
- 移动平均 / 中值（窗口可调）
- 巴特沃斯低通（截止频率可调）
- 指数加权平均（α 可调）

### 模态分析流程

1. **频域分解 (FDD)**：Welch 法 PSD → 每频率 SVD → 峰值搜索
2. **阻尼估计**：半功率带宽法 + 对数衰减法对比
3. **模态验证**：MAC 矩阵评估
4. **振型可视化**：3D 插值显示

### Allan 方差分析

- 倍频程分箱 → Allan 标准差曲线
- 自动识别 ARW（斜率-1/2）、零偏不稳定性（谷值）、RRW（斜率+1/2）
- 输出 Kalman 滤波器的 R/Q 推荐值

---

## 开发扩展

### 添加新滤波器

在 `+filter/` 目录下继承 `BaseFilter`：

```matlab
classdef MyFilter < BaseFilter
    methods
        function y = filter(obj, x)
            % 滤波逻辑
        end
        function reset(obj)
            % 重置状态
        end
    end
end
```

然后在 `FilterAlgorithms.m` 中注册即可。

---

**文档版本**：V1.1  
**最后更新**：2026年5月7日  
**适用对象**：需要 MATLAB 上位机进行数据分析的研究者与开发者
