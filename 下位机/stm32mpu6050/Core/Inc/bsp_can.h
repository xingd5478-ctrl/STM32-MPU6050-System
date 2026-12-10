#ifndef __BSP_CAN_H
#define __BSP_CAN_H

#include "main.h"
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ========== CAN1 输出模块 (BSP 层) ==========
 *
 * 目标 MCU : STM32F103C8T6 @72MHz (APB1 = PCLK1 = 36MHz)
 * 外设     : CAN1 (bxCAN), 标准帧 (11bit ID), 500 kbit/s, 只发不收
 * 引脚     : PA11/PA12 是 CAN1 的默认引脚, 但本板预留 USB (仓库内有 usbd_cdc_if.c),
 *            因此必须经 AFIO 重映射 2 → PB8 = CAN_RX, PB9 = CAN_TX
 * 收发器   : 板上未焊, 需外部 TJA1050 (5V) 或 SN65HVD230 (3.3V)
 *
 * 命名说明:
 *   本模块对外符号统一 BSP_CAN_ 前缀. bsp_mpu6050.c 用的是 MPU6050_ 前缀
 *   (芯片名即模块名, 不会撞名), 但 "CAN" 是通用词, 裸用 CAN_Init()/CAN_Send()
 *   容易和 HAL 的 HAL_CAN_* 或第三方中间件重名, 所以保留 BSP_ 前缀.
 *
 * 分层约定:
 *   bsp_can.c  只做 "外设初始化 + 8 字节原样收发 + 统计", 不含业务计算;
 *   报文打包函数 (Send*Frame) 的字节布局与 can/mpu6050_imu.dbc 严格一一对应,
 *   改动任何一侧都必须同步另一侧 (工具/can_replay.py --selftest 会交叉校验).
 */

/* ========== 板级宏 (与 board_config.h 同样的集中管理风格) ==========
 * 说明: 本次交付要求 "不改动任何现有文件", 所以 CAN 相关板级宏暂放在本文件;
 *       若后续允许改 board_config.h, 建议整段迁移过去, 保持 "换硬件只改一处".
 */
#define BSP_CAN_RX_PORT         GPIOB
#define BSP_CAN_RX_PIN          GPIO_PIN_8    /* CAN_RX (重映射) */
#define BSP_CAN_TX_PORT         GPIOB
#define BSP_CAN_TX_PIN          GPIO_PIN_9    /* CAN_TX (重映射) */

/* ========== 位时序: 500 kbit/s @ APB1 = 36 MHz ==========
 *
 * SystemClock_Config() 中 APB1CLKDivider = RCC_HCLK_DIV2
 *   → PCLK1 = 72 MHz / 2 = 36 MHz
 *
 *   tq       = Prescaler / f_APB1 = 4 / 36 MHz = 111.11 ns
 *   1 bit    = SyncSeg + BS1 + BS2 = 1 + 15 + 2 = 18 tq
 *   波特率   = f_APB1 / (Prescaler × (1 + BS1 + BS2))
 *            = 36 000 000 / (4 × 18)
 *            = 500 000 bit/s                        ✓
 *   采样点   = (1 + BS1) / (1 + BS1 + BS2) = 16 / 18 = 88.9 %
 *
 * 采样点说明: CiA 301 推荐 87.5 %. 36 MHz / 500 kbit/s = 每 bit 72 个时钟,
 *   能整除的 tq 只有 18(PSC=4)/24(PSC=3)/12(PSC=6)/9(PSC=8)/8(PSC=9)...
 *   对应采样点 88.9 % / 91.7 % / 83.3 % / 88.9 % / 87.5 %(BS1=6,BS2=1 → 8tq)。
 *   本模块取 ST 官方 bxCAN 500k@36MHz 示例的 4/15/2 组合 (88.9 %), 偏差 1.4
 *   个百分点, 在总线长度 < 100 m 的场景完全可用; 若要严格 87.5 % 可改成
 *   Prescaler=9, BS1=6, BS2=1 (同样是 500 kbit/s, 8 tq/bit)。
 */
#define BSP_CAN_APB1_HZ         36000000UL
#define BSP_CAN_PRESCALER       4U
#define BSP_CAN_TS1             15U     /* BS1 = 15 tq (HAL 内部写 BTR.BS1 = TS1-1) */
#define BSP_CAN_TS2             2U      /* BS2 = 2 tq  (HAL 内部写 BTR.BS2 = TS2-1) */
#define BSP_CAN_SJW             1U      /* SJW = 1 tq  (BTR.SJW = SJW-1) */
#define BSP_CAN_BITRATE_BPS     500000UL

/* ========== 回环自测开关 ==========
 * BSP_CAN_LOOPBACK = 1 时初始化成内部回环模式: 不接收发器、总线上没有第二个
 * 节点(没有 ACK)也能把帧发出去, 用于验证 "打包 → 发送 → 邮箱释放" 链路.
 * 编译时加 -DBSP_CAN_LOOPBACK=1 即可, 不需要改源码.
 */
#ifndef BSP_CAN_LOOPBACK
#define BSP_CAN_LOOPBACK        0
#endif

/* ========== 发送安全策略 (故障安全) ==========
 * Task_Comm 周期 10 ms, 4 帧必须在周期内发完. bxCAN 只有 3 个发送邮箱,
 * 邮箱满时最多忙等 BSP_CAN_TX_TIMEOUT_MS 毫秒 (默认 1 ms), 超时立即返回
 * HAL_BUSY 并计数, 绝不无限阻塞通信任务 (不影响 100 Hz 遥测节拍).
 */
#define BSP_CAN_TX_TIMEOUT_MS   1U
#define BSP_CAN_TX_MAILBOX_CNT  3U      /* bxCAN 固定 3 个发送邮箱 */
#define BSP_CAN_FAIL_WARN       3U      /* 连续失败 N 次 → link_status = 2 (告警) */
/* 忙等兜底上限: 正常路径靠 HAL_GetTick() 计时, 但如果 SysTick 没跑起来
 * (调度器未启动 / 全局关中断), 计数不会前进, 这里用循环次数硬兜底.
 * 50 000 次轮询 ≈ 数百 µs 量级 (@72MHz), 仍远小于一个 10 ms 通信周期. */
#define BSP_CAN_TX_SPIN_LIMIT   50000UL

/* ========== 报文 ID (标准帧, 11 bit, 0x000~0x7FF) ==========
 *
 *   0x180  IMU_ACCEL    加速度       100 Hz  8B
 *   0x181  IMU_GYRO     角速度       100 Hz  8B
 *   0x182  IMU_YAW      偏航角组     100 Hz  8B
 *   0x183  IMU_STATUS   卡尔曼状态   100 Hz  8B
 *
 * 为什么是 4 帧而不是 3 帧 (重要):
 *   CAN 数据场最多 8 字节, 而 alive_counter(1B) + crc8(1B) 每帧固定占 2B,
 *   留给信号的只有 6B.
 *   原设计把 yaw / gyro_yaw / mag_heading (3×int16 = 6B) 与 kf_gain(2B)、
 *   flags(1B) 放同一帧: 6 + 2 + 1 + 1 + 1 = 11B > 8B, 物理上装不下;
 *   即使 kf_gain 压成 1B 也仍需 6 + 1 + 1 + 1 + 1 = 10B.
 *   因此拆为 0x182 (三个角度) + 0x183 (kf_gain / flags), 所有信号零损失.
 *   总线负载: 4 帧 × 约 130 bit(含位填充/帧开销) × 100 Hz ≈ 52 kbit/s,
 *   约为 500 kbit/s 的 10 %, 余量充足.
 */
#define BSP_CAN_ID_IMU_ACCEL    0x180U
#define BSP_CAN_ID_IMU_GYRO     0x181U
#define BSP_CAN_ID_IMU_YAW      0x182U
#define BSP_CAN_ID_IMU_STATUS   0x183U
#define BSP_CAN_STD_ID_MAX      0x7FFU

/* ========== 载荷布局 (全部 Intel / 小端; 多字节信号低字节在前) ==========
 *
 * 0x180 IMU_ACCEL (8B)
 *   [0-1] ax             int16   1 LSB = 1/16384 g   (±2g 原始 LSB 原样透传)
 *   [2-3] ay             int16
 *   [4-5] az             int16
 *   [6]   alive_counter  uint8   每个 ID 独立, 0..255 循环
 *   [7]   crc8           uint8   CRC-8/SAE-J1850, 覆盖 byte0..byte6
 *
 * 0x181 IMU_GYRO (8B)
 *   [0-1] gx             int16   0.1 °/s 定点 (原始 LSB × 10 ÷ 131)
 *   [2-3] gy             int16
 *   [4-5] gz             int16
 *   [6]   alive_counter  uint8
 *   [7]   crc8           uint8
 *
 * 0x182 IMU_YAW (8B)
 *   [0-1] yaw            int16   0.1 ° (卡尔曼融合输出, 0..360°)
 *   [2-3] gyro_yaw       int16   0.1 ° (纯陀螺积分)
 *   [4-5] mag_heading    int16   0.1 ° (磁力计航向)
 *   [6]   alive_counter  uint8
 *   [7]   crc8           uint8
 *
 * 0x183 IMU_STATUS (8B)
 *   [0-1] kf_gain        uint16  ×1000 (0..1000 对应 0.000..1.000)
 *   [2]   flags          uint8   bit0 = kf_updated, bit1 = mag_valid
 *   [3-5] reserved       uint8[3] 固定写 0 (留给后续扩展, 主机侧忽略)
 *   [6]   alive_counter  uint8
 *   [7]   crc8           uint8
 *
 * 约定: 所有帧的最后两字节固定为 [alive_counter, crc8], 便于主机侧统一校验.
 */
#define BSP_CAN_DLC                 8U
#define BSP_CAN_OFF_ALIVE           6U
#define BSP_CAN_OFF_CRC             7U
#define BSP_CAN_CRC_COVER_LEN       7U      /* crc8 覆盖前 7 字节 (byte0..byte6) */

#define BSP_CAN_ACCEL_OFF_AX        0U
#define BSP_CAN_ACCEL_OFF_AY        2U
#define BSP_CAN_ACCEL_OFF_AZ        4U

#define BSP_CAN_GYRO_OFF_GX         0U
#define BSP_CAN_GYRO_OFF_GY         2U
#define BSP_CAN_GYRO_OFF_GZ         4U

#define BSP_CAN_YAW_OFF_YAW         0U
#define BSP_CAN_YAW_OFF_GYRO_YAW    2U
#define BSP_CAN_YAW_OFF_MAG_HEADING 4U

#define BSP_CAN_STATUS_OFF_KF_GAIN  0U
#define BSP_CAN_STATUS_OFF_FLAGS    2U
#define BSP_CAN_STATUS_OFF_RESERVED 3U      /* 连续 3 字节 (3/4/5) 保留 */

/* ========== 定点换算系数 ========== */
#define BSP_CAN_ACCEL_LSB_PER_G     16384.0f   /* ±2g 量程: 16384 LSB/g */
#define BSP_CAN_GYRO_LSB_PER_DPS    131.0f     /* ±250°/s 量程: 131 LSB/(°/s) */
#define BSP_CAN_GYRO_DPS_X10_MUL    10         /* dps_x10 = raw × 10 / 131 */
#define BSP_CAN_GYRO_DPS_X10_DIV    131
#define BSP_CAN_DEG_X10_SCALE       10.0f      /* 0.1° 定点 */
#define BSP_CAN_KF_GAIN_SCALE       1000.0f    /* kf_gain × 1000, 取值 0..1000 */

/* ========== 0x183 flags 位定义 ========== */
#define BSP_CAN_STATUS_FLAG_KF_UPDATED  0x01U   /* 本周期磁力计更新了卡尔曼滤波 */
#define BSP_CAN_STATUS_FLAG_MAG_VALID   0x02U   /* 本周期磁力计数据有效(非全零) */
#define BSP_CAN_STATUS_FLAG_MASK        0x03U

/* ========== 链路统计 (风格参照 data_protocol.h 的 LinkStats_t) ========== */
typedef struct {
    uint32_t frames_sent;        /* 成功写入发送邮箱的帧数 */
    uint32_t frames_failed;      /* 发送失败帧数 (总线关闭/未初始化/参数错误/超时) */
    uint32_t tx_mailbox_full;    /* 邮箱满而进入有界等待的次数 */
    uint32_t bus_off_count;      /* 检测到 Bus-Off 状态的次数 */
    uint32_t consecutive_fail;   /* 连续失败次数 (成功一帧即清零) */
    uint8_t  link_status;        /* 0=未初始化, 1=正常, 2=告警(连续失败), 3=Bus-Off */
    uint8_t  last_tec;           /* 最近一次读到的发送错误计数 TEC (0..255) */
    uint8_t  last_rec;           /* 最近一次读到的接收错误计数 REC (0..255) */
} CANStats_t;

extern CANStats_t g_can_stats;

/* ========== API ========== */

/* 初始化 CAN1: 时钟 + AFIO 重映射 + PB8/PB9 + 位时序 + 滤波器 + 启动
 * 返回: HAL_OK 成功; 其余失败 (可用 BSP_CAN_IsReady() 判断是否可用)
 * 注: 需要先由 HAL_Init()/SystemClock_Config() 把 PCLK1 配成 36 MHz.
 */
HAL_StatusTypeDef BSP_CAN_Init(void);

/* 发送一帧标准数据帧 (8 字节, 小端由调用者保证)
 * std_id: 11 位标准 ID (0x000~0x7FF)
 * data:   8 字节载荷
 * 返回: HAL_OK 成功进入邮箱; HAL_BUSY 邮箱满且 1 ms 内未腾出; HAL_ERROR 参数/状态错误
 * 时间: 正常情况微秒级; 最坏 BSP_CAN_TX_TIMEOUT_MS (1 ms), 绝不长时间阻塞
 */
HAL_StatusTypeDef BSP_CAN_Send(uint32_t std_id, const uint8_t data[8]);

/* 按 .dbc 定义打包并发送 0x180 / 0x181 / 0x182+0x183
 * 入参均为 "物理量/原始量", 换算在函数内部完成:
 *   Accel: MPU6050 ±2g 原始 LSB 原样发送 (DBC factor = 1/16384 g)
 *   Gyro : 原始 LSB → 0.1 °/s 定点 (raw × 10 / 131, 见 .c 内推导)
 *   Yaw  : 度 → 0.1 ° 定点; kf_gain → ×1000 的 uint16
 */
HAL_StatusTypeDef BSP_CAN_SendAccelFrame(int16_t ax_raw, int16_t ay_raw, int16_t az_raw);
HAL_StatusTypeDef BSP_CAN_SendGyroFrame(int16_t gx_raw, int16_t gy_raw, int16_t gz_raw);
HAL_StatusTypeDef BSP_CAN_SendYawFrame(float yaw_deg, float gyro_yaw_deg,
                                       float mag_heading_deg, float kf_gain,
                                       uint8_t flags);

/* 统计接口: 拷贝一份快照 (可传 NULL 忽略) */
void BSP_CAN_GetStats(CANStats_t *out);
void BSP_CAN_ResetStats(void);

/* 1 = 初始化成功且外设已启动; 0 = 不可用 */
uint8_t BSP_CAN_IsReady(void);

#ifdef __cplusplus
}
#endif

#endif /* __BSP_CAN_H */
