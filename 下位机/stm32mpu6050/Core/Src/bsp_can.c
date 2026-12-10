#include "bsp_can.h"
#include <string.h>

/* ========== CAN1 BSP 实现 ==========
 *
 * 设计要点:
 *   1. 只用 STM32 HAL (stm32f1xx_hal_can) + CMSIS 寄存器读取, 不依赖 RTOS;
 *   2. 只发不收: 不使能任何 CAN 中断, 发送走 "查邮箱空闲 → 有界等待 → 写邮箱";
 *   3. 故障安全: 任何异常都只影响本模块, 不允许阻塞 Task_Comm (上限 1 ms);
 *   4. 统计量风格与 data_protocol.h 的 LinkStats_t 对齐, 方便 Monitor 打印.
 */

/* ========== 模块内部状态 ========== */

/* CAN 句柄只在本文件可见. 以后若增加接收功能, 接收处理也应放在本文件,
 * 对外仍只暴露 API, 保持 BSP 封装 (外部看不到 HAL 句柄). */
static CAN_HandleTypeDef s_hcan;

/* 报文序号: 每个 ID 一个独立的 alive 计数器 */
typedef enum {
    CAN_IDX_ACCEL = 0,
    CAN_IDX_GYRO,
    CAN_IDX_YAW,
    CAN_IDX_STATUS,
    CAN_IDX_COUNT
} can_frame_idx_t;

static uint8_t s_alive[CAN_IDX_COUNT];

/* 0 = 未初始化/不可用, 1 = 已启动 */
static uint8_t s_ready;

/* Bus-Off 边沿标记: 只在"进入 Bus-Off"时计数一次, 避免每帧重复累加 */
static uint8_t s_bus_off_seen;

/* 对外统计快照 (32 位计数, 单写者场景下无需临界区) */
CANStats_t g_can_stats;

/* ========== CRC-8 / SAE-J1850 ==========
 *
 * 参数 (与 can/mpu6050_imu.dbc 注释、工具/can_replay.py 完全一致):
 *   Polynomial = 0x1D  (x^8 + x^4 + x^3 + x^2 + 1)
 *   Initial    = 0xFF
 *   InputRefl  = false (不反射)
 *   OutputRefl = false (不反射)
 *   XorOut     = 0xFF
 *   校验值     : crc8("123456789") = 0x4B
 * 用途: 覆盖每帧前 7 字节 (byte0..byte6), 结果写入 byte7.
 */
static uint8_t can_crc8(const uint8_t *data, uint8_t len)
{
    uint8_t crc = 0xFFu;
    uint8_t i, bit;

    for (i = 0u; i < len; i++) {
        crc ^= data[i];
        for (bit = 0u; bit < 8u; bit++) {
            if ((crc & 0x80u) != 0u) {
                crc = (uint8_t)((uint8_t)(crc << 1) ^ 0x1Du);
            } else {
                crc = (uint8_t)(crc << 1);
            }
        }
    }
    return (uint8_t)(crc ^ 0xFFu);
}

/* ========== 字节打包辅助 (Intel / 小端) ========== */

/* 低字节在前: data[0] = LSB, data[1] = MSB */
static void put_i16_le(uint8_t *p, int16_t v)
{
    p[0] = (uint8_t)((uint16_t)v & 0xFFu);
    p[1] = (uint8_t)(((uint16_t)v >> 8) & 0xFFu);
}

static void put_u16_le(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)(v & 0xFFu);
    p[1] = (uint8_t)((v >> 8) & 0xFFu);
}

/* 饱和到 int16, 避免浮点越界/定点溢出时发生未定义行为 */
static int16_t sat_i16(int32_t v)
{
    if (v > 32767)  return (int16_t)32767;
    if (v < -32768) return (int16_t)-32768;
    return (int16_t)v;
}

/* 四舍五入到最近整数 (C 的整型截断对负数会偏向 0, 这里显式补偿) */
static int32_t round_i32(float v)
{
    return (int32_t)((v >= 0.0f) ? (v + 0.5f) : (v - 0.5f));
}

/* 陀螺仪原始 LSB → 0.1 °/s 定点
 *
 *   dps_x10 = raw / 131 × 10 = raw × 10 / 131
 *   例: raw = +131 → +10 (即 +1.0 °/s)
 *       raw = -131 → -10
 *       raw =  +1  →   0 (0.076 °/s, 小于一个 0.1 °/s 刻度)
 *   ±250 °/s 满量程 → ±2500, 远小于 int16 上限 ±32767 ✓
 *   中间量用 int32: raw 最大 32767, 32767×10 = 327670 已超出 int16.
 */
static int16_t gyro_raw_to_dps_x10(int16_t raw)
{
    int32_t v = ((int32_t)raw * BSP_CAN_GYRO_DPS_X10_MUL) / BSP_CAN_GYRO_DPS_X10_DIV;
    return sat_i16(v);
}

/* 度 → 0.1° 定点 (0..360° → 0..3600) */
static int16_t deg_to_x10(float deg)
{
    return sat_i16(round_i32(deg * BSP_CAN_DEG_X10_SCALE));
}

/* 卡尔曼增益 0.0..1.0 → uint16 ×1000 (0..1000) */
static uint16_t gain_to_u16(float gain)
{
    float scaled = gain * BSP_CAN_KF_GAIN_SCALE;
    int32_t v;

    if (scaled < 0.0f)      scaled = 0.0f;
    if (scaled > 65535.0f)  scaled = 65535.0f;
    v = round_i32(scaled);
    return (uint16_t)v;
}

/* 帧尾: 写 alive_counter 并计算 crc8
 *   - alive 计数器 per-ID 独立, uint8_t 自增天然回绕 (255→0) ✓
 *   - crc 必须在 alive 写完之后计算 (覆盖 byte0..byte6)
 */
static void frame_seal(uint8_t *buf, can_frame_idx_t idx)
{
    buf[BSP_CAN_OFF_ALIVE] = s_alive[idx]++;
    buf[BSP_CAN_OFF_CRC]   = can_crc8(buf, (uint8_t)BSP_CAN_CRC_COVER_LEN);
}

/* ========== 诊断: 读取 bxCAN 错误状态 ========== */
static void can_update_diag(void)
{
    uint32_t esr;

    if (s_hcan.Instance == NULL) {
        return;
    }

    esr = s_hcan.Instance->ESR;     /* 只读寄存器, 无副作用 */
    g_can_stats.last_tec = (uint8_t)((esr & CAN_ESR_TEC) >> CAN_ESR_TEC_Pos);
    g_can_stats.last_rec = (uint8_t)((esr & CAN_ESR_REC) >> CAN_ESR_REC_Pos);

    if ((esr & CAN_ESR_BOFF) != 0u) {
        if (s_bus_off_seen == 0u) {
            s_bus_off_seen = 1u;
            g_can_stats.bus_off_count++;     /* 只在进入 Bus-Off 的边沿计数一次 */
        }
        g_can_stats.link_status = 3u;        /* Bus-Off: 收发器/接线/终端电阻多半有问题 */
    } else {
        s_bus_off_seen = 0u;
    }
}

/* ========== 引脚初始化 (PB8 = CAN_RX, PB9 = CAN_TX) ========== */
static HAL_StatusTypeDef can_gpio_init(void)
{
    GPIO_InitTypeDef gpio = {0};

    /* CAN_RX: 复用输入. 上拉让 "没接收发器" 时 RX 保持隐性(高电平),
     * 避免悬空引脚拾取噪声被当成帧; 接上收发器后其 RXD 为推挽输出, 上拉无影响. */
    gpio.Pin   = BSP_CAN_RX_PIN;
    gpio.Mode  = GPIO_MODE_INPUT;
    gpio.Pull  = GPIO_PULLUP;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(BSP_CAN_RX_PORT, &gpio);

    /* CAN_TX: 复用推挽输出 */
    gpio.Pin   = BSP_CAN_TX_PIN;
    gpio.Mode  = GPIO_MODE_AF_PP;
    gpio.Pull  = GPIO_NOPULL;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(BSP_CAN_TX_PORT, &gpio);

    return HAL_OK;
}

/* ========== 初始化 ========== */
HAL_StatusTypeDef BSP_CAN_Init(void)
{
    CAN_FilterTypeDef filter;
    HAL_StatusTypeDef ret;

    /* 重复初始化: 先停掉正在运行的实例, 避免 HAL_CAN_Init 卡在 INAK 等待 */
    if (s_ready) {
        (void)HAL_CAN_Stop(&s_hcan);
        s_ready = 0u;
    }

    BSP_CAN_ResetStats();
    memset(s_alive, 0, sizeof(s_alive));
    s_bus_off_seen = 0u;

    /* ---- 1. 时钟: CAN1 在 APB1, GPIOB 在 APB2, AFIO 在 APB2 ----
     * 重映射寄存器在 AFIO 里, 不开 AFIO 时钟写 __HAL_AFIO_REMAP_CAN1_x() 无效! */
    __HAL_RCC_CAN1_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_AFIO_CLK_ENABLE();

    /* ---- 2. 引脚重映射: CAN1 → PB8/PB9 (AFIO_MAPR.CAN_REMAP = 10) ----
     * PA11/PA12 是默认引脚, 但本板留给 USB, 不能占用. */
    __HAL_AFIO_REMAP_CAN1_2();
    (void)can_gpio_init();

    /* ---- 3. 外设参数 (位时序推导见 bsp_can.h) ---- */
    s_hcan.Instance = CAN1;

    s_hcan.Init.Prescaler          = BSP_CAN_PRESCALER;
#if BSP_CAN_LOOPBACK
    s_hcan.Init.Mode               = CAN_MODE_LOOPBACK;  /* 无收发器自测: 自己收自己的帧 */
#else
    s_hcan.Init.Mode               = CAN_MODE_NORMAL;
#endif
    s_hcan.Init.SyncJumpWidth      = BSP_CAN_SJW;
    s_hcan.Init.TimeSeg1           = BSP_CAN_TS1;
    s_hcan.Init.TimeSeg2           = BSP_CAN_TS2;
    s_hcan.Init.TimeTriggeredMode  = DISABLE;
    s_hcan.Init.AutoBusOff         = ENABLE;   /* Bus-Off 后硬件自动恢复 (128×11 隐性位) */
    s_hcan.Init.AutoWakeUp         = DISABLE;
    s_hcan.Init.AutoRetransmission = ENABLE;   /* 出错自动重发, 保证帧不静默丢失 */
    s_hcan.Init.ReceiveFifoLocked  = DISABLE;
    s_hcan.Init.TransmitFifoPriority = DISABLE; /* 按邮箱号优先级, 行为确定 */

    ret = HAL_CAN_Init(&s_hcan);
    if (ret != HAL_OK) {
        g_can_stats.link_status = 0u;
        return ret;
    }

    /* ---- 4. 滤波器: 全通过 (本项目只发不收) ----
     * 仍需配置: 不配置任何滤波器时 bxCAN 会把接收 FIFO 锁死并丢弃所有帧,
     * 虽然本项目不接收, 但保持 "可接收" 状态便于示波器/调试时抓帧.
     * 若以后要按 ID 过滤, 把 FilterMaskIdHigh/Low 改成掩码即可:
     *   32 位掩码模式下 STID[10:0] 位于 FilterIdHigh 的 bit 5..15. */
    memset(&filter, 0, sizeof(filter));
    filter.FilterBank           = 0u;
    filter.FilterMode           = CAN_FILTERMODE_IDMASK;
    filter.FilterScale          = CAN_FILTERSCALE_32BIT;
    filter.FilterIdHigh         = 0x0000u;
    filter.FilterIdLow          = 0x0000u;
    filter.FilterMaskIdHigh     = 0x0000u;   /* 掩码全 0 = 全部通过 */
    filter.FilterMaskIdLow      = 0x0000u;
    filter.FilterFIFOAssignment = CAN_FILTER_FIFO0;
    filter.FilterActivation     = ENABLE;    /* 等价于 CAN_FILTER_ENABLE (0x1) */
    filter.SlaveStartFilterBank = 14u;       /* 单 CAN 实例, 该字段无意义, 填默认值 */

    ret = HAL_CAN_ConfigFilter(&s_hcan, &filter);
    if (ret != HAL_OK) {
        g_can_stats.link_status = 0u;
        return ret;
    }

    /* ---- 5. 启动 (进入正常模式, 可以收发) ---- */
    ret = HAL_CAN_Start(&s_hcan);
    if (ret != HAL_OK) {
        g_can_stats.link_status = 0u;
        return ret;
    }

    s_ready = 1u;
    g_can_stats.link_status = 1u;
    return HAL_OK;
}

/* ========== 发送一帧标准帧 ========== */
HAL_StatusTypeDef BSP_CAN_Send(uint32_t std_id, const uint8_t data[8])
{
    CAN_TxHeaderTypeDef tx_hdr;
    uint8_t payload[BSP_CAN_DLC];
    uint32_t mailbox = 0u;
    uint32_t deadline;
    HAL_StatusTypeDef ret;

    /* ---- 参数/状态检查 (错误只计数, 不返回错误码给调用者以外的副作用) ---- */
    if ((s_ready == 0u) || (data == NULL) || (std_id > BSP_CAN_STD_ID_MAX)) {
        g_can_stats.frames_failed++;
        return HAL_ERROR;
    }

    /* ---- 故障安全: 3 个邮箱都满时, 最多等 BSP_CAN_TX_TIMEOUT_MS (1 ms) ----
     * 正常 500 kbit/s 发一帧 8 字节约 230 µs, 邮箱几乎不会满;
     * 真满了说明总线异常 (无 ACK/Bus-Off), 此时宁可丢帧也不能拖垮通信任务.
     * 双保险: 时间到 或 循环次数超限 都会退出, 即使 SysTick 停摆也不会死等. */
    if (HAL_CAN_GetTxMailboxesFreeLevel(&s_hcan) == 0u) {
        uint32_t spin = 0u;

        g_can_stats.tx_mailbox_full++;
        deadline = HAL_GetTick() + BSP_CAN_TX_TIMEOUT_MS;

        while (HAL_CAN_GetTxMailboxesFreeLevel(&s_hcan) == 0u) {
            spin++;
            /* 用有符号差值比较, 天然处理 HAL_GetTick() 回绕 */
            if (((int32_t)(HAL_GetTick() - deadline) >= 0) ||
                (spin > BSP_CAN_TX_SPIN_LIMIT)) {
                g_can_stats.frames_failed++;
                if (++g_can_stats.consecutive_fail >= BSP_CAN_FAIL_WARN) {
                    g_can_stats.link_status = 2u;
                }
                can_update_diag();
                return HAL_BUSY;
            }
        }
    }

    /* ---- 填发送头: 标准帧 / 数据帧 / 固定 8 字节 ---- */
    memset(&tx_hdr, 0, sizeof(tx_hdr));
    tx_hdr.StdId              = std_id;
    tx_hdr.ExtId              = 0u;
    tx_hdr.IDE                = CAN_ID_STD;
    tx_hdr.RTR                = CAN_RTR_DATA;
    tx_hdr.DLC                = BSP_CAN_DLC;
    tx_hdr.TransmitGlobalTime = DISABLE;

    /* HAL 各版本对 aData 的 const 修饰不一致 (旧版 uint8_t[], 新版 const uint8_t[]),
     * 这里拷到本地非 const 缓冲, 两种签名都不会有 -Wdiscarded-qualifiers 警告. */
    memcpy(payload, data, BSP_CAN_DLC);

    ret = HAL_CAN_AddTxMessage(&s_hcan, &tx_hdr, payload, &mailbox);
    if (ret != HAL_OK) {
        g_can_stats.frames_failed++;
        if (++g_can_stats.consecutive_fail >= BSP_CAN_FAIL_WARN) {
            g_can_stats.link_status = 2u;
        }
        can_update_diag();
        return ret;
    }

    g_can_stats.frames_sent++;
    g_can_stats.consecutive_fail = 0u;
    g_can_stats.link_status = 1u;       /* 先按正常置位; 若仍 Bus-Off, 下面会改回 3 */
    can_update_diag();
    return HAL_OK;
}

/* ========== 0x180 IMU_ACCEL: 加速度原始值 (1 LSB = 1/16384 g) ==========
 * 这里不做浮点换算: 原始 LSB 直接透传, 换算全部交给 DBC 的 factor,
 * 这样最省 CPU 且无量化损失 (±2g 量程由 MPU6050 的 ACCEL_CONFIG 保证).
 */
HAL_StatusTypeDef BSP_CAN_SendAccelFrame(int16_t ax_raw, int16_t ay_raw, int16_t az_raw)
{
    uint8_t buf[BSP_CAN_DLC];

    memset(buf, 0, sizeof(buf));
    put_i16_le(&buf[BSP_CAN_ACCEL_OFF_AX], ax_raw);
    put_i16_le(&buf[BSP_CAN_ACCEL_OFF_AY], ay_raw);
    put_i16_le(&buf[BSP_CAN_ACCEL_OFF_AZ], az_raw);
    frame_seal(buf, CAN_IDX_ACCEL);

    return BSP_CAN_Send(BSP_CAN_ID_IMU_ACCEL, buf);
}

/* ========== 0x181 IMU_GYRO: 角速度 0.1 °/s 定点 ==========
 * raw(±250°/s, 131 LSB/(°/s)) → dps_x10 = raw × 10 / 131
 * 例: raw = 131 → 10 → 主机按 factor = 0.1 解码得 1.0 °/s
 */
HAL_StatusTypeDef BSP_CAN_SendGyroFrame(int16_t gx_raw, int16_t gy_raw, int16_t gz_raw)
{
    uint8_t buf[BSP_CAN_DLC];

    memset(buf, 0, sizeof(buf));
    put_i16_le(&buf[BSP_CAN_GYRO_OFF_GX], gyro_raw_to_dps_x10(gx_raw));
    put_i16_le(&buf[BSP_CAN_GYRO_OFF_GY], gyro_raw_to_dps_x10(gy_raw));
    put_i16_le(&buf[BSP_CAN_GYRO_OFF_GZ], gyro_raw_to_dps_x10(gz_raw));
    frame_seal(buf, CAN_IDX_GYRO);

    return BSP_CAN_Send(BSP_CAN_ID_IMU_GYRO, buf);
}

/* ========== 0x182 IMU_YAW + 0x183 IMU_STATUS ==========
 * 角度: 度 → 0.1° 定点; kf_gain: 0..1 → uint16 ×1000; flags 见 bsp_can.h.
 * 两帧一起发, 保证同一控制周期的数据同拍 (同一个 alive 计数进度).
 */
HAL_StatusTypeDef BSP_CAN_SendYawFrame(float yaw_deg, float gyro_yaw_deg,
                                       float mag_heading_deg, float kf_gain,
                                       uint8_t flags)
{
    uint8_t yaw_buf[BSP_CAN_DLC];
    uint8_t st_buf[BSP_CAN_DLC];
    HAL_StatusTypeDef ret_yaw;
    HAL_StatusTypeDef ret_st;

    /* ---- 0x182 IMU_YAW ---- */
    memset(yaw_buf, 0, sizeof(yaw_buf));
    put_i16_le(&yaw_buf[BSP_CAN_YAW_OFF_YAW],          deg_to_x10(yaw_deg));
    put_i16_le(&yaw_buf[BSP_CAN_YAW_OFF_GYRO_YAW],     deg_to_x10(gyro_yaw_deg));
    put_i16_le(&yaw_buf[BSP_CAN_YAW_OFF_MAG_HEADING],  deg_to_x10(mag_heading_deg));
    frame_seal(yaw_buf, CAN_IDX_YAW);
    ret_yaw = BSP_CAN_Send(BSP_CAN_ID_IMU_YAW, yaw_buf);

    /* ---- 0x183 IMU_STATUS ---- */
    memset(st_buf, 0, sizeof(st_buf));
    put_u16_le(&st_buf[BSP_CAN_STATUS_OFF_KF_GAIN], gain_to_u16(kf_gain));
    st_buf[BSP_CAN_STATUS_OFF_FLAGS] = (uint8_t)(flags & BSP_CAN_STATUS_FLAG_MASK);
    /* byte3..5 保留, memset 已置 0 */
    frame_seal(st_buf, CAN_IDX_STATUS);
    ret_st = BSP_CAN_Send(BSP_CAN_ID_IMU_STATUS, st_buf);

    if (ret_yaw != HAL_OK) return ret_yaw;
    return ret_st;
}

/* ========== 统计接口 ========== */
void BSP_CAN_GetStats(CANStats_t *out)
{
    if (out != NULL) {
        *out = g_can_stats;
    }
}

void BSP_CAN_ResetStats(void)
{
    memset(&g_can_stats, 0, sizeof(g_can_stats));
}

uint8_t BSP_CAN_IsReady(void)
{
    return s_ready;
}

/* ========== 中断说明 (接接收功能前必读) ==========
 *
 * 本项目 "只发不收", 因此本文件不实现任何 CAN 中断服务函数, 也没有调用
 * HAL_CAN_ActivateNotification(); 发送走查询邮箱 + 轮询 ESR 的方式,
 * 不占用中断向量.
 *
 * 【坑】STM32F103 的 CAN1 与 USB 共用中断向量:
 *     CAN1_TX_IRQn   == USB_HP_CAN1_TX_IRQn   (向量 19)
 *     CAN1_RX0_IRQn  == USB_LP_CAN1_RX0_IRQn  (向量 20)
 *   仓库里 Core/Src/stm32f1xx_it.c 已经存在一个空的
 *   USB_LP_CAN1_RX0_IRQHandler(), 且 Core/Src/usbd_conf.c 在 USB 初始化时
 *   会 HAL_NVIC_EnableIRQ(USB_LP_CAN1_RX0_IRQn).
 *   一旦启用 CAN RX0 中断, 同一个 ISR 必须同时判两个来源, 例如:
 *       if (CAN1->RF0R & CAN_RF0R_FMP0) { ... 处理 CAN ... }
 *       if (USB 相关中断标志)           { HAL_PCD_IRQHandler(&hpcd_USB_FS); }
 *   否则插 USB 线时会误入 CAN 分支 (或反之), 出现丢帧/异常.
 *
 *   更省事的方案: 接收滤波器挂 FIFO1, 用 CAN1_RX1_IRQn (向量 21, 不与 USB
 *   共享) 做接收中断; 这样 USB 与 CAN 互不干扰. 改动点:
 *       filter.FilterFIFOAssignment = CAN_FILTER_FIFO1;
 *       HAL_NVIC_SetPriority(CAN1_RX1_IRQn, ...); HAL_NVIC_EnableIRQ(CAN1_RX1_IRQn);
 *       HAL_CAN_ActivateNotification(&s_hcan, CAN_IT_RX_FIFO1_MSG_PENDING);
 *   并在 stm32f1xx_it.c 里补 CAN1_RX1_IRQHandler() { HAL_CAN_IRQHandler(&s_hcan); }
 *   (该文件属于现有文件, 本次交付未改动).
 */
