# STM32 MPU6050 固件 — 下位机

## 概述

基于 STM32F103C8T6 + FreeRTOS 的传感器数据采集固件。采用 4 任务流水线架构：**采集 → 通信** + 监控 + CLI，通过队列解耦各环节。MCU 端仅负责原始数据采集与传输，所有算法处理（滤波、姿态融合、频谱分析）由 PC 上位机完成。

## 快速开始

### 构建

```bash
cd stm32mpu6050
cmake -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build

# 带 Bootloader 偏移构建（应用起始 0x08002000）
cmake -B build -DBOOTLOADER=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build

# 虚拟数据测试模式（无需 MPU6050 硬件，测试 UART 吞吐量）
cmake -B build -DTEST_DUMMY_DATA=ON -DCMAKE_BUILD_TYPE=Release
cmake --build build
```

### 烧录

```bash
st-flash write build/stm32mpu6050.bin 0x08000000
# 若使用 Bootloader 分区
st-flash write build/stm32mpu6050.bin 0x08002000
```

## 系统架构

### 任务流水线

```
┌──────────┐   RawSensorData_t   ┌──────────┐
│ Acquire  │─────── Queue ──────→│  Comm    │
│ (PRIO:4) │     (g_rawDataQ)    │ (PRIO:2) │
└──────────┘                     └─────┬────┘
      │                                │ USART1 TX (460800 baud)
      │                                │ 20 字节 FRAME_RAW_6AXIS
      │                         ┌──────┴─────┐
      │                         │  PC 上位机  │
      │                         │ (滤波/融合  │
      │                         │  频谱/记录) │
      │                         └────────────┘
      │                         ┌──────────┐
      ├─────────────────────────│ Monitor  │
      │                         │ (1Hz)    │
      │                         └──────────┘
      │                         ┌──────────┐
      └─────────────────────────│   CLI    │
                                │ (UART)   │
                                └──────────┘
```

### 健壮性设计

- **硬件 IWDG**：空闲任务喂狗，超时约 16 秒
- **应用看门狗 (TaskWDT)**：每个任务周期性签到，3 次容错
- **UART TX 互斥锁**：防止多任务并发发送
- **I2C 错误恢复**：连续 3 次通信失败自动重新初始化 MPU6050
- **Flash 配置持久化**：Magic + Version + CRC 验证，无效则自动恢复默认值
- **DWT 微秒级性能追踪**：记录每帧采集/通信耗时

## 文件说明

### 核心模块 (`Core/Src/` + `Core/Inc/`)

| 文件 | 职责 |
|------|------|
| `main.c` | 系统初始化、时钟配置 (HSE 8MHz × 9 = 72MHz)、外设初始化、启动调度器 |
| `bsp_mpu6050.c / .h` | MPU6050 驱动：I2C 读写、寄存器封装、量程/DLPF/采样率配置、自检 |
| `data_protocol.c / .h` | 自定义二进制帧协议：CRC16-CCITT、序列号、多种帧类型 |
| `cli_shell.c / .h` | CLI 交互：17 条命令（status/tasks/link/dlpf/accel/gyro/rate/wdt/calib/reset 等） |
| `system_config.c / .h` | Flash 持久化配置存储：加载/保存/校验/默认值 |
| `flash_config.c / .h` | Flash 底层擦写操作（页擦除、字节写入） |
| `task_watchdog.c / .h` | 应用级任务监控：注册、签到、超时检测、故障回调 |
| `tasks/app_tasks.c / .h` | 任务实现：Acquire/Comm/Monitor + 队列/信号量/互斥锁创建 |

### 配置文件

| 文件 | 职责 |
|------|------|
| `board_config.h` | 硬件抽象：板级引脚映射、I2C 速度、UART 宏定义 |
| `FreeRTOSConfig.h` | FreeRTOS 内核配置：堆大小、优先级、钩子函数 |
| `system_config.h` | 系统配置结构定义与默认值 |
| `STM32F103XX_FLASH.ld` | 标准链接脚本（无 Bootloader, 起始 0x08000000） |
| `STM32F103XX_FLASH_APP.ld` | 带偏移链接脚本（APP 起始 0x08002000） |
| `CMakeLists.txt` | CMake 构建系统配置 |

## CLI 命令列表

| 命令 | 功能 |
|------|------|
| `help` | 帮助信息 |
| `status` | 系统状态概览（帧数、运行时间、内存、传感器状态） |
| `tasks` | FreeRTOS 任务运行时统计（堆栈余量、WDT 状态） |
| `link` | 通信链路质量（发送帧数、ACK 率、丢帧统计） |
| `dlpf <0-6>` | 设置 DLPF 带宽 (0:260Hz ~ 6:5Hz) |
| `accel <0-3>` | 设置加速度量程 (0:±2g ~ 3:±16g) |
| `gyro <0-3>` | 设置陀螺量程 (0:±250°/s ~ 3:±2000°/s) |
| `rate <10-200>` | 设置采集频率 (Hz) |
| `save` | 保存当前配置到 Flash |
| `load` | 从 Flash 加载配置 |
| `defaults` | 恢复出厂默认配置 |
| `wdt` | 应用看门狗状态查询 |
| `calib` | 触发陀螺零偏校准 |
| `reset` | 软件复位 MCU |
| `echo <msg>` | 回显测试 |
| `led <0/1>` | 板载 LED 开关 |
| `ping` | 连接测试 |

## 通信协议

自定义二进制帧，CRC16-CCITT (poly=0x1021, init=0xFFFF) 校验。

**主要帧类型**：`FRAME_RAW_6AXIS` (0xAADD) — 20 字节原始 6 轴数据帧：

| 偏移 | 字节 | 内容 |
|------|------|------|
| 0~1 | 2 | 帧类型 (0xAADD) |
| 2 | 1 | 有效载荷长度 (18) |
| 3~4 | 2 | 15-bit 序列号 |
| 5 | 1 | 预留 |
| 6~11 | 6 | 加速度 AX/AY/AZ (int16 × 3) |
| 12~17 | 6 | 陀螺仪 GX/GY/GZ (int16 × 3) |
| 18~19 | 2 | CRC16-CCITT |

## 运行时可调参数

通过 CLI 命令动态修改，支持 Flash 持久化：

| 参数 | 范围 | 默认值 |
|------|------|--------|
| DLPF 带宽 | 0~6 | 2 (94Hz) |
| 加速度量程 | 0~3 | 0 (±2g) |
| 陀螺量程 | 0~3 | 0 (±250°/s) |
| 采集频率 | 10~200 Hz | 100 Hz |

## 常见问题

### Q: 传感器初始化失败？

A: 检查 I2C 接线（SCL PB6, SDA PB7），确认 MPU6050 地址正确 (0x68)。固件会进入诊断模式继续运行并输出告警。

### Q: 如何修改采样率？

A: 通过串口 CLI 输入 `rate <频率>`，或修改 `system_config.h` 中 `SYSCFG_DEFAULT_RATE_HZ` 后重新编译。

### Q: 任务栈溢出怎么办？

A: Monitor 任务每 5 秒输出各任务堆栈余量。在 `app_tasks.h` 中增大对应任务的 `STACK_xxx` 值。

### Q: 波特率不匹配？

A: 当前固件默认 460800。如需修改，在 `main.c` 的 `MX_USART1_UART_Init()` 中修改 `huart1.Init.BaudRate`。

---

**文档版本**：V2.0  
**最后更新**：2026年5月7日  
**适用对象**：需要理解或修改下位机固件的开发者
