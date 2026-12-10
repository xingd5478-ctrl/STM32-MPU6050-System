# CAN 输出模块（STM32F103C8T6 + MPU6050）

把惯性节点的姿态数据从 UART 搬到 CAN 总线：**CAN1、500 kbit/s、标准帧、100 Hz、4 个报文**，
配套 DBC 与离线回放/自检工具。定位是「汽车电子 / 机器人」岗位的 CAN 关键词落地，
同时保持与原 UART 遥测（`0xBADD` 40 字节帧）完全并存、互不影响。

```
                  ┌──────────────┐   PB9 / CAN_TX   ┌────────────┐  CANH ┌─────────┐
 STM32F103C8T6 ───┤ CAN1 (重映射) ├─────────────────►│ TJA1050 /  │───────┤ 120 Ω   │
   (本工程)       │  PB8 / CAN_RX │◄─────────────────│ SN65HVD230 │  CANL └─────────┘
                  └──────────────┘                  └────────────┘
                                                       双绞线，两端各 120 Ω
```

| 文件 | 作用 |
|---|---|
| `Core/Inc/bsp_can.h` | 板级宏、位时序、报文 ID/字节偏移/定点换算宏、`CANStats_t`、API 声明 |
| `Core/Src/bsp_can.c` | HAL 初始化（时钟/AFIO 重映射/滤波器）、8 字节打包、crc8、alive、故障安全发送 |
| `can/mpu6050_imu.dbc` | 4 个报文的 DBC（Intel、带单位/范围、0x183 flags 用 `VAL_` 枚举） |
| `can/README.md` | 本文件 |
| `工具/can_replay.py` | 纯标准库的编解码 / 回放 / 自检工具，`--selftest` 交叉校验 DBC 与固件布局 |

---

## 1. 硬件接线

### 1.1 MCU 侧引脚

板上**没有** CAN 收发器，必须外接。CAN1 默认引脚是 PA11/PA12，与 USB 冲突，
所以固件里做了 AFIO 重映射 2，实际使用：

| MCU 引脚 | 复用功能 | 方向 | 备注 |
|---|---|---|---|
| **PB8** | CAN_RX | 输入（上拉） | 重映射后；代码里 `GPIO_MODE_INPUT + GPIO_PULLUP` |
| **PB9** | CAN_TX | 复用推挽输出 | 重映射后；`GPIO_MODE_AF_PP` |

> 上拉的意义：没接收发器时 RX 保持隐性（高电平），避免悬空引脚拾取噪声被当成帧。
> 接上收发器后其 RXD 是推挽输出，上拉不影响。

### 1.2 收发器接线

**SN65HVD230（3.3 V，推荐）**，SOIC-8：

| 收发器引脚 | 接到 | 说明 |
|---|---|---|
| 1 `D` | PB9（CAN_TX） | MCU 发 → 总线 |
| 2 `GND` | GND | 必须与 MCU 共地 |
| 3 `VCC` | 3V3 | 3.3 V 器件 |
| 4 `R` | PB8（CAN_RX） | 总线 → MCU 收 |
| 5 `Vref` | 悬空 | 内部参考输出，一般不用 |
| 6 `CANL` | 总线 CAN_L | 双绞线 |
| 7 `CANH` | 总线 CAN_H | 双绞线 |
| 8 `Rs` | GND（或串 10 kΩ 到 GND） | 直接接地 = 高速模式；串电阻降斜率/降 EMI |

**TJA1050（5 V）**，SOIC-8：

| 收发器引脚 | 接到 | 说明 |
|---|---|---|
| 1 `TXD` | PB9（CAN_TX） | 输入阈值 VIH ≥ 2.0 V，3.3 V 推挽可直驱 |
| 2 `GND` | GND | 共地 |
| 3 `VCC` | 5V | 5 V 器件 |
| 4 `RXD` | PB8（CAN_RX） | 输出 5 V 电平；**PB8 在 F103 上是 FT（5 V 容忍）引脚**，可直连 |
| 5 `Vref` | 悬空 | — |
| 6 `CANL` | 总线 CAN_L | 双绞线 |
| 7 `CANH` | 总线 CAN_H | 双绞线 |
| 8 `S` | GND | 低 = 高速模式；拉高 = 静音模式（只听不发） |

### 1.3 终端电阻

- CAN 是差分总线，**只在物理总线的两个最远端各放一个 120 Ω**（CANH–CANL 之间）。
- 两个节点时：总阻抗 60 Ω，用万用表断电测 CANH–CANL 应约 60 Ω。
- **不要每个节点都焊 120 Ω**（3 个节点就变 40 Ω，反射/幅度都不对）。
- 本板卡没有终端电阻；桌面单节点自测时，USB-CAN 分析仪一般自带可切换的 120 Ω。

### 1.4 上电顺序 / 保护

- 收发器和 MCU 共地是必须的，否则差分共模电压漂移会随机出错误帧。
- TJA1050 的 `TXD` 上电默认浮空，可能被拉低而占据总线（dominant），
  建议 TXD 加 10 kΩ 上拉到 VCC（多数模块已自带）。
- 总线走线尽量短、双绞（CANH/CANL 绞在一起），不要与电机 PWM 线并排长距离走。

---

## 2. 为什么必须重映射到 PB8/PB9

STM32F103 的 CAN1 默认引脚是 **PA11 = CAN_RX、PA12 = CAN_TX**，而这两个引脚同时是
**USB_DM / USB_DP**。本仓库带了 USB CDC 相关源码（`Core/Src/usbd_cdc_if.c`、
`usbd_conf.c`、`usbd_desc.c`），PA11/PA12 必须留给 USB，不能给 CAN 用。

F103 的 AFIO 提供 3 组 CAN 重映射（`AFIO_MAPR.CAN_REMAP`）：

| 值 | 引脚 | 本工程 |
|---|---|---|
| `00` | PA11 / PA12 | ✗ 与 USB 冲突 |
| `10` | **PB8 / PB9** | ✓ 采用 |
| `11` | PD0 / PD1 | ✗ 48 脚封装无 PD0/PD1 |

代码对应：

```c
__HAL_RCC_AFIO_CLK_ENABLE();   /* 重映射寄存器在 AFIO，必须先开时钟 */
__HAL_AFIO_REMAP_CAN1_2();     /* CAN_REMAP = 10 → PB8 = CAN_RX, PB9 = CAN_TX */
```

> 坑：不开 AFIO 时钟就写 `AFIO->MAPR`，写入会被忽略，现象是「初始化全 OK 但总线没波形」。

---

## 3. 波特率推导（500 kbit/s）

时钟前提：`SystemClock_Config()` 里 `APB1CLKDivider = RCC_HCLK_DIV2`，
所以 **PCLK1 = 72 MHz / 2 = 36 MHz**（CAN1 挂在 APB1）。

```
tq        = Prescaler / f_APB1 = 4 / 36 MHz = 111.11 ns
1 bit     = SyncSeg(1) + BS1(15) + BS2(2) = 18 tq
波特率    = f_APB1 / (Prescaler × (1 + BS1 + BS2))
          = 36 000 000 / (4 × 18)
          = 500 000 bit/s                       ✓
采样点    = (1 + BS1) / (1 + BS1 + BS2) = 16 / 18 = 88.9 %
```

对应 HAL 参数（`bsp_can.h` 里都是宏）：

```c
hcan.Init.Prescaler     = 4;    /* BSP_CAN_PRESCALER */
hcan.Init.TimeSeg1      = 15;   /* BSP_CAN_TS1 → BTR.BS1 = 15-1 */
hcan.Init.TimeSeg2      = 2;    /* BSP_CAN_TS2 → BTR.BS2 = 2-1  */
hcan.Init.SyncJumpWidth = 1;    /* BSP_CAN_SJW → BTR.SJW = 1-1  */
```

**关于 88.9 % 采样点**：CiA 301 推荐 87.5 %。36 MHz / 500 kbit/s = 每 bit 72 个时钟，
能整除的 tq 只有 18（PSC=4，88.9 %）、24（PSC=3，91.7 %）、12（PSC=6，83.3 %）、
9（PSC=8，88.9 %）、8（PSC=9，87.5 %）…… 本模块取 ST 官方 bxCAN 500k@36MHz 示例的
`4/15/2`，偏差 1.4 个百分点，总线长度 < 100 m 时完全可用。
若要严格 87.5 %：`Prescaler=9, BS1=6, BS2=1`（同样 500 kbit/s，8 tq/bit）。

---

## 4. 报文定义（与 `mpu6050_imu.dbc` 严格一致）

### 4.1 为什么是 4 个报文

CAN 数据场最多 8 字节，而每帧尾部固定 `alive_counter(1B) + crc8(1B)` = 2 字节，
**留给信号的只有 6 字节**。

原设计想把 `yaw / gyro_yaw / mag_heading`（3×int16 = 6B）和 `kf_gain(2B)`、`flags(1B)`
放进同一个 0x182：

```
6B(角度) + 2B(kf_gain) + 1B(flags) + 1B(alive) + 1B(crc) = 11B > 8B   ✗
即使 kf_gain 压成 1B：6 + 1 + 1 + 1 + 1 = 10B > 8B                     ✗
```

物理上装不下，所以拆成 **0x182（三个角度）+ 0x183（kf_gain / flags）**，
所有信号零损失。总线负载：4 帧 × 约 130 bit（含位填充与帧开销）× 100 Hz ≈ 52 kbit/s，
约为 500 kbit/s 的 **10 %**，余量充足。

### 4.2 报文总览

| CAN ID | 名称 | 周期 | DLC | 内容 |
|---|---|---|---|---|
| `0x180` | `IMU_ACCEL` | 100 ms | 8 | ax / ay / az（int16 原始 LSB，1 LSB = 1/16384 g） |
| `0x181` | `IMU_GYRO` | 100 ms | 8 | gx / gy / gz（int16，0.1 °/s 定点） |
| `0x182` | `IMU_YAW` | 100 ms | 8 | yaw / gyro_yaw / mag_heading（int16，0.1 °） |
| `0x183` | `IMU_STATUS` | 100 ms | 8 | kf_gain（uint16 ×1000）、flags、保留、alive、crc |

### 4.3 字节布局（全部 Intel / 小端，多字节低字节在前）

**`0x180 IMU_ACCEL`**

| 字节 | 信号 | 类型 | 缩放 | 单位 | 说明 |
|---|---|---|---|---|---|
| 0–1 | `ACCEL_AX` | int16 | 1/16384 | g | ±2 g 量程原始 LSB，固件原样透传 |
| 2–3 | `ACCEL_AY` | int16 | 1/16384 | g | |
| 4–5 | `ACCEL_AZ` | int16 | 1/16384 | g | 静止时应约 +16384（1 g） |
| 6 | `ACCEL_ALIVE_CNT` | uint8 | 1 | — | 每帧 +1，255→0 |
| 7 | `ACCEL_CRC8` | uint8 | 1 | — | CRC-8/SAE-J1850，覆盖 byte0..6 |

**`0x181 IMU_GYRO`**

| 字节 | 信号 | 类型 | 缩放 | 单位 | 说明 |
|---|---|---|---|---|---|
| 0–1 | `GYRO_GX` | int16 | 0.1 | °/s | 原始 LSB×10÷131 |
| 2–3 | `GYRO_GY` | int16 | 0.1 | °/s | |
| 4–5 | `GYRO_GZ` | int16 | 0.1 | °/s | |
| 6 | `GYRO_ALIVE_CNT` | uint8 | 1 | — | |
| 7 | `GYRO_CRC8` | uint8 | 1 | — | |

**`0x182 IMU_YAW`**

| 字节 | 信号 | 类型 | 缩放 | 单位 | 说明 |
|---|---|---|---|---|---|
| 0–1 | `YAW` | int16 | 0.1 | ° | 卡尔曼融合偏航角，0..360° |
| 2–3 | `GYRO_YAW` | int16 | 0.1 | ° | 纯陀螺积分（对照基线） |
| 4–5 | `MAG_HEADING` | int16 | 0.1 | ° | 磁力计航向（融合前） |
| 6 | `YAW_ALIVE_CNT` | uint8 | 1 | — | |
| 7 | `YAW_CRC8` | uint8 | 1 | — | |

**`0x183 IMU_STATUS`**

| 字节 | 信号 | 类型 | 缩放 | 单位 | 说明 |
|---|---|---|---|---|---|
| 0–1 | `KF_GAIN` | uint16 | 0.001 | — | K = P/(P+R)，0..1000 对应 0..1 |
| 2 | `YAW_FLAGS` | uint8 | 1 | — | bit0 = `kf_updated`，bit1 = `mag_valid` |
| 3–5 | `STATUS_RSVD` | uint24 | 1 | — | 保留，固件写 0，接收方忽略 |
| 6 | `STATUS_ALIVE_CNT` | uint8 | 1 | — | |
| 7 | `STATUS_CRC8` | uint8 | 1 | — | |

`YAW_FLAGS` 的 `VAL_` 枚举（DBC 里已定义）：

| 值 | 含义 |
|---|---|
| 0 `KF_IDLE_MAG_INVALID` | 磁力计无效、本周期未更新 KF |
| 1 `KF_UPDATED_MAG_INVALID` | 本周期更新了（实际不会出现，保留） |
| 2 `KF_IDLE_MAG_VALID` | 磁力计有效但本周期未更新 |
| 3 `KF_UPDATED_MAG_VALID` | 磁力计有效且本周期更新了 KF |

### 4.4 定点换算（固件里怎么算的）

**陀螺仪 0.1 °/s**（`bsp_can.c: gyro_raw_to_dps_x10`）：

```c
dps_x10 = raw_lsb * 10 / 131;   /* 131 LSB = 1 °/s @ ±250 dps */
```

- `raw = +131` → `+10` → 主机按 factor 0.1 解码 = **+1.0 °/s**
- `raw = -131` → `-10` → **-1.0 °/s**
- C 的整数除法**向零截断**，Python 的 `//` 是向下取整，所以 `工具/can_replay.py`
  里专门实现了 `trunc_div()` 来对齐（`--selftest` 会验证这一点）。
- 中间量用 `int32`：`32767 × 10 = 327670` 已超 `int16`，直接乘会溢出。

**加速度**：原始 LSB 直接透传，换算交给 DBC 的 factor（`1/16384 = 0.00006103515625`），
CPU 零开销、无量化损失。

**角度**：`deg × 10` 四舍五入（负数减 0.5），3600 远小于 `int16` 上限。

**kf_gain**：`gain × 1000`，0..1000 对应 0.000..1.000。

---

## 5. crc8 算法

每帧尾部 `byte7` 是 CRC-8/SAE-J1850 风格的校验，覆盖 `byte0..byte6`（7 字节）：

| 参数 | 值 |
|---|---|
| Polynomial | `0x1D`（x⁸ + x⁴ + x³ + x² + 1） |
| Initial value | `0xFF` |
| Input reflected | No |
| Output reflected | No |
| XorOut | `0xFF` |
| 校验值 | `crc8("123456789") = 0x4B` |

C 实现（`bsp_can.c` 里的 `static can_crc8()`）：

```c
static uint8_t can_crc8(const uint8_t *data, uint8_t len)
{
    uint8_t crc = 0xFFu;
    for (uint8_t i = 0u; i < len; i++) {
        crc ^= data[i];
        for (uint8_t b = 0u; b < 8u; b++) {
            crc = (crc & 0x80u) ? (uint8_t)((crc << 1) ^ 0x1Du)
                                : (uint8_t)(crc << 1);
        }
    }
    return (uint8_t)(crc ^ 0xFFu);
}
```

Python 侧 `工具/can_replay.py` 的 `crc8()` 是逐位等价的实现，
`--selftest` 用标准校验值 `0x4B` + 64 个单比特错误注入来验证。

> 注：`crc8` 与 UART 遥测用的 `crc16`（`data_protocol.c`）是两套独立校验，
> CAN 帧不复用 `crc16`——CAN 每帧只有 8 字节，8 位 CRC 足够且是行业惯例（AUTOSAR E2E Profile 1 就是用 SAE-J1850）。

---

## 6. alive_counter 与丢帧检测

- 每个 CAN ID **独立**一个 `uint8_t` 计数器，每发一帧 +1，`255 → 0` 自然回绕。
- 主机侧收到帧后比较相邻两帧：`(cur - prev) & 0xFF` 应为 **1**；
  - `0`：重复帧（重发）；
  - `2..N`：丢了 N-1 帧；
  - 突然跳很大：节点重启（计数器归零）。
- 100 Hz 下，1 秒内计数器应增长约 100。若长期不动 → 节点卡死或总线断开。
- `工具/can_replay.py --replay` 会自动统计每个 ID 的 alive 跳变次数。

---

## 7. 总线上怎么观察

### 7.1 Linux（can-utils）

```bash
# 1. 配置并启用（500 kbit/s；重启后需重新执行）
sudo ip link set can0 type can bitrate 500000 restart-ms 100
sudo ip link set can0 up

# 2. 确认状态（state ERROR-ACTIVE、bitrate 500000 才对）
ip -details link show can0

# 3. 实时看帧
candump can0                 # 十六进制
candump -td can0             # 带相对时间戳
candump can0,180:187         # 只看 0x180~0x187（按需改掩码）

# 4. 存日志 / 回放
candump -L can0 > can_log.txt        # -L: 180#1122334455667788 形式
canplayer -I can_log.txt             # 按原时间戳重放
cansend can0 180#00003313004000EE    # 手工发一帧

# 5. 2 秒内收到多少帧（4 帧 × 100 Hz × 2 s ≈ 800）
timeout 2 candump can0 | wc -l
```

用 `cantools` 按 DBC 解码（可选依赖，不是本仓库工具的运行前提）：

```bash
pip install cantools
python - <<'PY'
import cantools
db = cantools.database.load_file("下位机/stm32mpu6050/can/mpu6050_imu.dbc")
msg = db.get_message_by_frame_id(0x182)
print(msg.decode(bytes([0x0A,0x00, 0x14,0x00, 0x1E,0x00, 0x07, 0x00]),
                 decode_choices=True))   # {'YAW': 1.0, 'GYRO_YAW': 2.0, ...}
PY
```

### 7.2 Windows（PCAN-View）

1. 装 PEAK 驱动 + PCAN-View，插入 PCAN-USB。
2. `Connect` 里选硬件通道；`Bit rate` 选 **500 kBit/s**；
   若要核对采样点，可 `Custom` 里填 `Prescaler=4, TSEG1=15, TSEG2=2, SJW=1`（88.9 %）。
3. 终端电阻：分析仪有的型号固定 120 Ω，有的是跳线/软件开关，按你的型号确认
   （整条总线两头加起来应为 60 Ω）。
4. `Receive` 面板可加 ID 过滤：`0x180`~`0x183`，就能看到 4 个报文各 10 ms 一帧。
5. 符号解码：较新的 PCAN-View（6.x）可在 `Symbol file` 里直接选 `.dbc`；
   老版本只认 `.sym`，没有 DBC 选项时用 7.3 的工具离线解码。
6. `Trace` 里把 `Data` 展开成字节，对照第 4 节的字节表人工核对即可。

### 7.3 本仓库工具（无需硬件 / 无需第三方库）

```bash
python 工具/can_replay.py --selftest                          # 自检，CI 用，退出码 0/1（221 项）
python 工具/can_replay.py --selftest -q                       # 同上，只打章节标题+结论
python 工具/can_replay.py --gen 400 --out can_log.txt         # 生成 400 帧正弦数据
python 工具/can_replay.py --replay can_log.txt                # 解码打印 + 统计
python 工具/can_replay.py --replay can_log.txt --channel can0 --bitrate 500000
                                                              # 有 python-can 才真发，否则 dry-run
```

`--replay` 兼容 4 种日志格式：本工具生成的 `0x180 XX XX ...`、`candump -L` 的
`180#...`、`candump` 默认的 `can0 180 [8] XX ...`、以及纯 8 字节（配 `--id`）。

---

## 8. 接入固件（4 处改动 + 1 个前置条件）

> 本次交付**只新增文件，没有改动任何现有文件**。下面是要你手动做的集成。

### 8.1 前置条件：仓库缺 HAL 的 CAN 驱动（必须先补）

本仓库的 `Drivers/STM32F1xx_HAL_Driver/` 里**没有** `stm32f1xx_hal_can.c/h`，
`stm32f1xx_hal_conf.h` 里 `HAL_CAN_MODULE_ENABLED` 也是注释掉的。
`bsp_can.c` 用的是标准 HAL CAN API，所以必须先补齐。用 STM32CubeF1 固件包
（V1.8.7 自带 HAL **1.1.10**，与仓库内其余 HAL 文件版本号一致，见
`stm32f1xx_hal.c` 的 `__STM32F1xx_HAL_VERSION_SUB2`）：

1. 复制 `stm32f1xx_hal_can.c` → `Drivers/STM32F1xx_HAL_Driver/Src/`
2. 复制 `stm32f1xx_hal_can.h` → `Drivers/STM32F1xx_HAL_Driver/Inc/`
3. `Core/Inc/stm32f1xx_hal_conf.h` 第 39 行：`/*#define HAL_CAN_MODULE_ENABLED   */` → `#define HAL_CAN_MODULE_ENABLED`
4. `cmake/stm32cubemx/CMakeLists.txt` 的 `STM32_Drivers_Src` 里加一行
   `${CMAKE_CURRENT_SOURCE_DIR}/../../Drivers/STM32F1xx_HAL_Driver/Src/stm32f1xx_hal_can.c`

### 8.2 `CMakeLists.txt`：加入 `bsp_can.c`

第 51~67 行的 `APP_SRC` 列表里，在 `bsp_mpu6050.c` 后面加一行：

```cmake
set(APP_SRC
    Core/Src/bsp_mpu6050.c
    Core/Src/bsp_can.c          # ← 新增
    Core/Src/bsp_qmc5883l.c
    ...
)
```

### 8.3 `main.c`：初始化

在文件头部包含头文件，并在 `MX_GPIO_Init(); MX_I2C1_Init();` 之后初始化 CAN
（`BSP_CAN_Init()` 内部会自己开 GPIOB/AFIO/CAN 时钟，不依赖 CubeMX 的 `MX_CAN_Init`）：

```c
#include "bsp_can.h"                                   /* 靠近第 4 行其他 bsp 头文件 */

    MX_GPIO_Init();
    MX_I2C1_Init();
    BSP_CAN_Init();                                    /* ← 新增，第 38 行之后 */
    MX_TIM2_Init();
    MX_USART1_UART_Init();
```

建议在启动横幅里打印一句结果（可选）：

```c
    if (BSP_CAN_IsReady()) {
        uint8_t ok[] = "[INFO] CAN1 500kbps PB8/PB9 OK\r\n";
        HAL_UART_Transmit(&huart1, ok, sizeof(ok) - 1, 100);
    }
```

### 8.4 `app_tasks.c`：在 `Task_Comm` 里发帧

在 `HAL_UART_Transmit(&CONSOLE_UART, tx_buf, 40, 100);` 所在 `if` 块结束之后、
`t_com_meas = ...` 之前插入（`raw`、`g_kf_yaw_state` 都在该作用域内）：

```c
        /* ---- CAN 输出（100 Hz，4 帧）---- */
        if (BSP_CAN_IsReady()) {
            uint8_t mag_valid = (raw.mx != 0 || raw.my != 0) ? 1u : 0u;
            uint8_t can_flags = (uint8_t)((g_kf_yaw_state.kf_updated ?
                                           BSP_CAN_STATUS_FLAG_KF_UPDATED : 0u) |
                                          (mag_valid ?
                                           BSP_CAN_STATUS_FLAG_MAG_VALID : 0u));

            (void)BSP_CAN_SendAccelFrame(raw.ax, raw.ay, raw.az);
            (void)BSP_CAN_SendGyroFrame(raw.gx, raw.gy, raw.gz);
            (void)BSP_CAN_SendYawFrame(g_kf_yaw_state.kalman_yaw,
                                       g_kf_yaw_state.gyro_yaw,
                                       g_kf_yaw_state.mag_heading,
                                       g_kf_yaw_state.kf_gain,
                                       can_flags);
        }
```

> 发送是「查邮箱空闲 → 最多等 1 ms → 失败计数返回」，**不会**拖慢 100 Hz 遥测节拍。
> 若不想改 `app_tasks.c`，也可以把这段放进 `Task_Monitor`，但那就只有 0.2 Hz，没有意义。

### 8.5 可选的编译开关

```cmake
# CMakeLists.txt 第 17 行附近，与 TEST_DUMMY_DATA 并列
option(ENABLE_CAN "Enable CAN1 output on PB8/PB9 (needs HAL CAN driver)" OFF)
```

然后分两处用（CMake 的 target 必须已存在，所以 `list(APPEND)` 在
`add_executable` 之前、`target_compile_definitions` 在之后）：

```cmake
# 第 67 行：APP_SRC 列表结束之后、add_executable 之前
if(ENABLE_CAN)
    list(APPEND APP_SRC Core/Src/bsp_can.c)
endif()

add_executable(${CMAKE_PROJECT_NAME} ...)

# 第 96 行：已有的 target_compile_definitions 块里追加
if(ENABLE_CAN)
    target_compile_definitions(${CMAKE_PROJECT_NAME} PRIVATE ENABLE_CAN=1)
endif()
```

`app_tasks.c` 的调用段用 `#if ENABLE_CAN` 包起来，就能一键开关。
（本次交付没有改这些现有文件，以上是需要你合并的 diff。）

---

## 9. 调试与故障排查

| 现象 | 可能原因 | 处理 |
|---|---|---|
| 一帧都发不出去，`frames_failed` 一直涨 | 总线上没有第二个节点回 ACK，TEC 涨到 255 → Bus-Off | 接分析仪/第二个节点；或先用 `-DBSP_CAN_LOOPBACK=1` 自测 |
| `g_can_stats.link_status == 3` | Bus-Off（接线/终端电阻/波特率不匹配） | 已开 `AutoBusOff`，硬件会自动恢复；仍反复则查物理层 |
| `last_tec` 缓慢增长 | 偶发错误帧：CANH/CANL 接反、少一根地线、终端电阻缺失 | 断电测 CANH–CANL 应约 60 Ω |
| `candump` 什么都没有 | 分析仪没 up、波特率不是 500k、ID 过滤写错 | `ip -details link show can0` 看 state/bitrate |
| 抓到帧但数据明显不对 | DBC 与固件不同步、字节序理解反了 | 跑 `python 工具/can_replay.py --selftest`（会交叉校验 DBC/固件/工具三方） |
| 帧间隔抖动大 | `Task_Comm` 被 UART 阻塞（40 B @ 460800 ≈ 0.9 ms） | 正常；如需更稳可把 CAN 发送放到 `Task_Acquire` 末尾 |
| `USART1` 与 CAN 抢中断 | 未发生：CAN 没有用任何中断 | 见下一节 |

### 9.1 关于中断（重要坑）

`stm32f1xx_it.c` 里现有的 `USB_LP_CAN1_RX0_IRQHandler()` 是**空的**，而 F103 的
CAN1 与 USB 共用中断向量：

```
CAN1_TX_IRQn  == USB_HP_CAN1_TX_IRQn   (vector 19)
CAN1_RX0_IRQn == USB_LP_CAN1_RX0_IRQn  (vector 20)
```

`usbd_conf.c` 在 USB 初始化时还会 `HAL_NVIC_EnableIRQ(USB_LP_CAN1_RX0_IRQn)`。
所以**本项目只发不收、不使能任何 CAN 中断**，两者互不干扰。
以后要加接收，优先把滤波器挂 **FIFO1** 并用 `CAN1_RX1_IRQn`（vector 21，**不与 USB 共享**），
比改那个共用 ISR 干净得多（`bsp_can.c` 文件末尾有完整说明）。

---

## 10. 已知限制

- **只发不收**：没有接收中断、没有 UDS/网络管理；需要接收时按 9.1 的方案扩展。
- **经典 CAN 2.0B**：F103 的 bxCAN 不支持 CAN FD，DLC 最大 8。
- **无时间戳**：`alive_counter` 只能表达丢帧，不能表达绝对时间；需要时同步主机时钟或用分析仪时间戳。
- **4 帧而非 3 帧**：见 4.1 的字节预算推导（不是实现偷懒，是 8 字节装不下）。
- **无总线关闭诊断上报**：Bus-Off 只在 `g_can_stats` 里计数，没有单独的故障帧；
  如需整车级诊断可加 `0x7DF`/`0x18DAF1xx` 之类的诊断 ID。
- **依赖外部收发器**：板上没焊，必须外接；没接时 RX 被上拉成隐性，不会误触发错误帧。
