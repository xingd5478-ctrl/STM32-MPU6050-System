/**
  ******************************************************************************
  * @file    main.c
  * @brief   STM32F103C8T6 编码器静态测试 — 手动转弯 + 编码器离线计算真实转角
  *          实验三替代方案: 手动触碰转弯, 编码器作绝对参考, 对比卡尔曼估计
  *
  * 用法:
  *   1. 烧录后打开串口 (115200), 等待陀螺仪校准完成
  *   2. 发送 ZERO → 复位偏航角和编码器参考零位
  *   3. 手动将小车转到目标角度 (手动触碰转弯)
  *   4. 发送 REC → 打印 KALMAN_YAW, ENC_YAW, DIFF
  *   5. 重复步骤 2-4 采集多组数据
  *
  * 编译: make PARAM_SET=n  (n=1~4)
  *   1 — 经验默认参数 (R=0.1, Q=0.001)
  *   2 — Allan 固定优化 (R=0.000101, Q=0.000111)
  *   3 — Allan + 自适应 Q
  *   4 — 纯陀螺仪积分 (无卡尔曼滤波, 基线对照)
  ******************************************************************************
  */

#include "main.h"
#include "w25q64.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#ifndef M_PI
#define M_PI 3.14159265358979323846f
#endif
#include <math.h>

/* ========== 外设句柄 ========== */
I2C_HandleTypeDef   hi2c1;     /* MPU6050 传感器 */
I2C_HandleTypeDef   hi2c2;     /* AT8236 电机驱动板 */
UART_HandleTypeDef  huart1;    /* 调试串口 (115200) */
UART_HandleTypeDef  huart2;    /* 蓝牙 HC-06 (保留) */

/* ========== 卡尔曼滤波参数（四组条件编译） ========== */
#ifndef PARAM_SET
#define PARAM_SET  3
#endif

#if PARAM_SET == 1
#  define R_VAL           0.1f
#  define Q_VAL           0.001f
#  define ADAPTIVE_ENABLE 0
#elif PARAM_SET == 2
#  define R_VAL           0.000101f
#  define Q_VAL           0.000111f
#  define ADAPTIVE_ENABLE 0
#elif PARAM_SET == 3
#  define R_VAL           0.000101f
#  define Q_BASE          0.000111f
#  define ADAPTIVE_ENABLE 1
#elif PARAM_SET == 4
   /* D组: 纯陀螺仪积分 */
#  define R_VAL           0.1f
#  define Q_VAL           0.001f
#  define ADAPTIVE_ENABLE 0
#endif

/* ========== 自适应参数 ========== */
#define Q_SCALE_MAX       10.0f
#define MOTION_THRESHOLD  0.3f
#define ACC_WINDOW_SIZE   10
#define SAMPLE_PERIOD_MS  10      /* 100 Hz */

/* ========== MPU6050 寄存器 ========== */
#define MPU6050_WHO_AM_I     0x75
#define MPU6050_PWR_MGMT_1   0x6B
#define MPU6050_GYRO_CONFIG  0x1B
#define MPU6050_ACCEL_CONFIG 0x1C
#define MPU6050_ACCEL_XOUT_H 0x3B

/* ========== 全局变量 ========== */
static float x_angle = 0.0f;        /* 卡尔曼状态估计 */
static float P_cov   = 0.1f;        /* 卡尔曼协方差 */
static float gyro_yaw = 0.0f;       /* 纯陀螺仪积分偏航角 */
static float gyro_ref = 0.0f;       /* ZERO 时陀螺仪参考值 */
static float acc_buffer[ACC_WINDOW_SIZE] = {0};
static uint8_t buf_idx = 0;
static float gyro_bias_z = 0.0f;
static uint8_t at8236_ok = 0;

/* ========== 编码器转角 ========== */
#define ENC_PLINE    13
#define ENC_PHASE    20
#define WHEEL_DIAM   48
#define WHEEL_BASE_MM 105.0f    /* 左右轮中心距(mm) */
#define MM_PER_PULSE (3.14159265f * WHEEL_DIAM / (ENC_PLINE * ENC_PHASE))
static int32_t  enc_m1_offset = 0, enc_m2_offset = 0;
static uint8_t  enc_initialized = 0;
static float    encoder_yaw = 0.0f;    /* 编码器差速推算的转角(deg) */
static float    kalman_ref = 0.0f;     /* ZERO 时记录的卡尔曼参考值 */

/* ========== MPU6050 数据结构 ========== */
typedef struct {
    int16_t ax, ay, az;
    int16_t gx, gy, gz;
    float   temp;
} MPU6050_Data_t;

static MPU6050_Data_t mpu_data;

/* ========== W25Q64 数据记录 (保留, 用于可选的数据回放) ========== */
#define LOG_ADDR_START  0
#define LOG_RECORD_SIZE 16
#define LOG_MAX_RECORDS (W25Q64_TOTAL_SIZE / LOG_RECORD_SIZE)
static uint32_t log_count = 0;
static uint8_t  logging_enabled = 0;
static uint8_t  w25q_ok = 0;

/* ========== UART RX 环形缓冲区 (中断模式) ========== */
#define RX_RING_SIZE    64
static volatile uint8_t rx_ring[RX_RING_SIZE];
static volatile uint8_t rx_head = 0;
static volatile uint8_t rx_tail = 0;
static uint8_t rx_it_byte;

static int uart_rx_getc(void)
{
    uint32_t save = __get_PRIMASK();
    __disable_irq();
    if (rx_head != rx_tail) {
        uint8_t c = rx_ring[rx_tail];
        rx_tail = (uint8_t)((rx_tail + 1) % RX_RING_SIZE);
        __set_PRIMASK(save);
        return (int)c;
    }
    __set_PRIMASK(save);
    return -1;
}

void HAL_UART_RxCpltCallback(UART_HandleTypeDef *huart)
{
    if (huart->Instance == USART1) {
        rx_ring[rx_head] = rx_it_byte;
        rx_head = (uint8_t)((rx_head + 1) % RX_RING_SIZE);
        HAL_UART_Receive_IT(huart, &rx_it_byte, 1);
    }
}

/* ========== 函数声明 ========== */
static float kalman_filter(float z_meas, float gyro_rate, float dt,
                           float R, float Q);
static void  read_mpu6050(MPU6050_Data_t *data);
static float compute_acc_angle(int16_t ax, int16_t ay, int16_t az);
static float compute_acc_magnitude(int16_t ax, int16_t ay, int16_t az);
static float compute_acc_variance(void);
static float compute_adaptive_Q(float acc_variance);
static void  calibrate_gyro(void);
static void  motor_set_speed(int16_t m1, int16_t m2,
                             int16_t m3, int16_t m4);
static void  read_encoder_distance(void);
static void  usb_printf(const char *fmt, ...);
static void  log_data(uint32_t tick, float yaw, float gyro);
static void  dump_log(void);
static void  reset_references(void);

/* ========== 标量卡尔曼滤波 ========== */
static float kalman_filter(float z_meas, float gyro_rate, float dt,
                           float R, float Q)
{
    float x_pred = x_angle + gyro_rate * dt;
    float P_pred = P_cov + Q;
    float K_gain = P_pred / (P_pred + R);
    float x_new  = x_pred + K_gain * (z_meas - x_pred);
    float P_new  = (1.0f - K_gain) * P_pred;
    x_angle = x_new;
    P_cov   = P_new;
    return x_angle;
}

/* ========== MPU6050 突发读取 (14 字节) ========== */
static void read_mpu6050(MPU6050_Data_t *data)
{
    uint8_t buf[14];
    HAL_I2C_Mem_Read(&hi2c1, MPU6050_ADDR, MPU6050_ACCEL_XOUT_H,
                     I2C_MEMADD_SIZE_8BIT, buf, 14, 100);
    data->ax   = (int16_t)(buf[0] << 8 | buf[1]);
    data->ay   = (int16_t)(buf[2] << 8 | buf[3]);
    data->az   = (int16_t)(buf[4] << 8 | buf[5]);
    data->temp = (float)(buf[6] << 8 | buf[7]) / 340.0f + 36.53f;
    data->gx   = (int16_t)(buf[8]  << 8 | buf[9]);
    data->gy   = (int16_t)(buf[10] << 8 | buf[11]);
    data->gz   = (int16_t)(buf[12] << 8 | buf[13]);
}

/* ========== 加速度计角度 ========== */
static float compute_acc_angle(int16_t ax, int16_t ay, int16_t az)
{
    (void)az;
    float ax_g = ax / 16384.0f;
    float ay_g = ay / 16384.0f;
    return atan2f(ay_g, ax_g) * 180.0f / M_PI;
}

/* ========== 加速度幅值 ========== */
static float compute_acc_magnitude(int16_t ax, int16_t ay, int16_t az)
{
    float ax_g = ax / 16384.0f;
    float ay_g = ay / 16384.0f;
    float az_g = az / 16384.0f;
    return sqrtf(ax_g * ax_g + ay_g * ay_g + az_g * az_g);
}

/* ========== 加速度幅值滑动方差 ========== */
static float compute_acc_variance(void)
{
    float sum = 0.0f;
    for (uint8_t i = 0; i < ACC_WINDOW_SIZE; i++)
        sum += acc_buffer[i];
    float mean = sum / ACC_WINDOW_SIZE;
    float var = 0.0f;
    for (uint8_t i = 0; i < ACC_WINDOW_SIZE; i++) {
        float diff = acc_buffer[i] - mean;
        var += diff * diff;
    }
    return var / ACC_WINDOW_SIZE;
}

/* ========== 自适应 Q 值 ========== */
static float compute_adaptive_Q(float acc_variance)
{
#if ADAPTIVE_ENABLE == 0
    (void)acc_variance;
    return Q_VAL;
#else
    if (acc_variance <= MOTION_THRESHOLD)
        return Q_BASE;
    float ratio = (acc_variance - MOTION_THRESHOLD) / MOTION_THRESHOLD;
    if (ratio > 1.0f) ratio = 1.0f;
    return Q_BASE * (1.0f + (Q_SCALE_MAX - 1.0f) * ratio);
#endif
}

/* ========== AT8236 软件 I2C (bit-bang, PB10-SCL, PB11-SDA) ========== */
#define I2C2_SCL_PIN  GPIO_PIN_10
#define I2C2_SDA_PIN  GPIO_PIN_11
#define I2C2_PORT     GPIOB

static void sw_i2c_delay(void) {
    volatile uint32_t i = 4;
    while (i--);
}

static void sw_i2c_scl_low(void)  { HAL_GPIO_WritePin(I2C2_PORT, I2C2_SCL_PIN, GPIO_PIN_RESET); }
static void sw_i2c_scl_high(void) { HAL_GPIO_WritePin(I2C2_PORT, I2C2_SCL_PIN, GPIO_PIN_SET); }
static void sw_i2c_sda_low(void)  { HAL_GPIO_WritePin(I2C2_PORT, I2C2_SDA_PIN, GPIO_PIN_RESET); }
static void sw_i2c_sda_high(void) { HAL_GPIO_WritePin(I2C2_PORT, I2C2_SDA_PIN, GPIO_PIN_SET); }
static uint8_t sw_i2c_read_sda(void) {
    return (uint8_t)HAL_GPIO_ReadPin(I2C2_PORT, I2C2_SDA_PIN);
}

static void sw_i2c_init(void)
{
    GPIO_InitTypeDef gpio = {0};
    __HAL_RCC_GPIOB_CLK_ENABLE();
    gpio.Pin = I2C2_SCL_PIN | I2C2_SDA_PIN;
    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Pull = GPIO_PULLUP;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(I2C2_PORT, &gpio);
    sw_i2c_scl_high();
    sw_i2c_sda_high();
}

static int sw_i2c_start(void)
{
    sw_i2c_sda_high();
    sw_i2c_delay();
    sw_i2c_scl_high();
    sw_i2c_delay();
    sw_i2c_sda_low();
    sw_i2c_delay();
    sw_i2c_scl_low();
    return 1;
}

static void sw_i2c_stop(void)
{
    sw_i2c_scl_low();
    sw_i2c_sda_low();
    sw_i2c_delay();
    sw_i2c_scl_high();
    sw_i2c_delay();
    sw_i2c_sda_high();
    sw_i2c_delay();
}

static int sw_i2c_wait_ack(void)
{
    uint32_t timeout = 50;
    GPIO_InitTypeDef gpio = {0};
    gpio.Pin = I2C2_SDA_PIN;
    gpio.Mode = GPIO_MODE_INPUT;
    gpio.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(I2C2_PORT, &gpio);

    sw_i2c_scl_high();
    sw_i2c_delay();
    while (sw_i2c_read_sda() && timeout--) {
        sw_i2c_delay();
    }
    sw_i2c_scl_low();

    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Pull = GPIO_PULLUP;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(I2C2_PORT, &gpio);

    return (timeout > 0) ? 1 : 0;
}

static void sw_i2c_send_byte(uint8_t data)
{
    for (int i = 0; i < 8; i++) {
        if (data & 0x80)
            sw_i2c_sda_high();
        else
            sw_i2c_sda_low();
        data <<= 1;
        sw_i2c_delay();
        sw_i2c_scl_high();
        sw_i2c_delay();
        sw_i2c_scl_low();
        sw_i2c_delay();
    }
}

static int sw_i2c_write(uint8_t addr, uint8_t reg, uint8_t len, uint8_t *data)
{
    if (!sw_i2c_start()) return 0;
    sw_i2c_send_byte(addr << 1);
    if (!sw_i2c_wait_ack()) { sw_i2c_stop(); return 0; }
    sw_i2c_send_byte(reg);
    if (!sw_i2c_wait_ack()) { sw_i2c_stop(); return 0; }
    for (uint8_t i = 0; i < len; i++) {
        sw_i2c_send_byte(data[i]);
        if (!sw_i2c_wait_ack()) { sw_i2c_stop(); return 0; }
    }
    sw_i2c_stop();
    return 1;
}

static uint8_t sw_i2c_read_byte(uint8_t nack)
{
    uint8_t data = 0;
    GPIO_InitTypeDef gpio = {0};
    gpio.Pin = I2C2_SDA_PIN;
    gpio.Mode = GPIO_MODE_INPUT;
    gpio.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(I2C2_PORT, &gpio);

    for (int i = 0; i < 8; i++) {
        sw_i2c_scl_high();
        sw_i2c_delay();
        data = (data << 1) | sw_i2c_read_sda();
        sw_i2c_scl_low();
        sw_i2c_delay();
    }

    gpio.Mode = GPIO_MODE_OUTPUT_PP;
    gpio.Pull = GPIO_PULLUP;
    gpio.Speed = GPIO_SPEED_FREQ_HIGH;
    HAL_GPIO_Init(I2C2_PORT, &gpio);

    if (nack) sw_i2c_sda_high(); else sw_i2c_sda_low();
    sw_i2c_delay();
    sw_i2c_scl_high();
    sw_i2c_delay();
    sw_i2c_scl_low();
    sw_i2c_delay();

    return data;
}

static int sw_i2c_read(uint8_t addr, uint8_t reg, uint8_t len, uint8_t *buf)
{
    if (!sw_i2c_start()) return 0;
    sw_i2c_send_byte(addr << 1);
    if (!sw_i2c_wait_ack()) { sw_i2c_stop(); return 0; }
    sw_i2c_send_byte(reg);
    if (!sw_i2c_wait_ack()) { sw_i2c_stop(); return 0; }
    sw_i2c_stop();
    if (!sw_i2c_start()) return 0;
    sw_i2c_send_byte(addr << 1 | 1);
    if (!sw_i2c_wait_ack()) { sw_i2c_stop(); return 0; }
    for (uint8_t i = 0; i < len; i++)
        buf[i] = sw_i2c_read_byte(i == len - 1);
    sw_i2c_stop();
    return 1;
}

/* ========== AT8236 电机驱动 — 四路独立 PWM 写（此处保持常关） ========== */
static void motor_set_speed(int16_t m1, int16_t m2,
                            int16_t m3, int16_t m4)
{
    uint8_t data[8];
    #define PWM_CLAMP(x) ((x) > 1500 ? 1500 : ((x) < -1500 ? -1500 : (x)))
    int16_t speeds[4] = { PWM_CLAMP(m1), PWM_CLAMP(m2),
                          PWM_CLAMP(m3), PWM_CLAMP(m4) };
    for (int i = 0; i < 4; i++) {
        data[i*2]   = (speeds[i] >> 8) & 0xFF;
        data[i*2+1] = speeds[i] & 0xFF;
    }
    #undef PWM_CLAMP
    sw_i2c_write(AT8236_I2C_ADDR >> 1, AT8236_REG_PWM, 8, data);
    (void)at8236_ok;
}

/* ========== printf 重定向 (USART1) ========== */
int __io_putchar(int ch)
{
    uint8_t c = (uint8_t)ch;
    HAL_UART_Transmit(&huart1, &c, 1, 10);
    return ch;
}

static void usb_printf(const char *fmt, ...)
{
    char buf[128];
    va_list args;
    va_start(args, fmt);
    int len = vsnprintf(buf, sizeof(buf), fmt, args);
    va_end(args);
    if (len > 0) {
        uint16_t tx_len = (len < (int)sizeof(buf)) ? (uint16_t)len : (uint16_t)(sizeof(buf) - 1);
        HAL_UART_Transmit(&huart1, (uint8_t *)buf, tx_len, 50);
    }
}

/* ========== 陀螺仪零偏校准 ========== */
static void calibrate_gyro(void)
{
    const int warmup_ms = 3000;
    const int samples = 300;
    MPU6050_Data_t d;
    usb_printf("[ENC] Warming up gyro (%d ms)...\r\n", warmup_ms);
    HAL_Delay(warmup_ms);

    for (int attempt = 0; attempt < 3; attempt++) {
        float sum_z = 0.0f;
        usb_printf("[ENC] Calibrating (%d samples, attempt %d)...\r\n", samples, attempt + 1);
        for (int i = 0; i < samples; i++) {
            read_mpu6050(&d);
            sum_z += d.gz;
            HAL_Delay(5);
        }
        gyro_bias_z = sum_z / samples;
        float bias_dps = gyro_bias_z / 131.0f;
        usb_printf("[ENC] Gyro bias Z: %.1f (%.3f dps)\r\n", gyro_bias_z, bias_dps);
        if (fabsf(bias_dps) < 3.0f)
            return;
        usb_printf("[ENC] Bias too large, retrying...\r\n");
    }
    usb_printf("[ENC] WARNING: Gyro bias still large after retries\r\n");
}

/* ========== 编码器距离/转角测量 ========== */
static void read_encoder_distance(void)
{
    uint8_t buf[4];
    if (at8236_ok == 0) {
        encoder_yaw = 0.0f;
        return;
    }
    if (!sw_i2c_read(0x26, 0x20, 4, buf))  return;
    int32_t m1 = ((int32_t)buf[0] << 24) | ((int32_t)buf[1] << 16)
               | ((int32_t)buf[2] << 8)  | (int32_t)buf[3];
    if (!sw_i2c_read(0x26, 0x24, 4, buf))  return;
    int32_t m2 = ((int32_t)buf[0] << 24) | ((int32_t)buf[1] << 16)
               | ((int32_t)buf[2] << 8)  | (int32_t)buf[3];
    if (!enc_initialized) {
        enc_m1_offset = m1; enc_m2_offset = m2;
        enc_initialized = 1;
        encoder_yaw = 0.0f;
        return;
    }
    int32_t left_pulses  = m1 - enc_m1_offset;
    int32_t right_pulses = m2 - enc_m2_offset;
    float d_left  = (float)left_pulses  * MM_PER_PULSE;
    float d_right = (float)right_pulses * MM_PER_PULSE;
    encoder_yaw = (d_right - d_left) / WHEEL_BASE_MM * 180.0f / M_PI;
}

/* ========== W25Q64 记录数据 ========== */
static void log_data(uint32_t tick, float yaw, float gyro)
{
    if (!w25q_ok) return;
    if (log_count >= LOG_MAX_RECORDS) return;

    uint8_t rec[LOG_RECORD_SIZE];
    uint32_t u_tick  = tick;
    int16_t  s_yaw   = (int16_t)(yaw * 100.0f);
    int16_t  s_gyro  = (int16_t)(gyro * 100.0f);

    rec[0]  = (u_tick >> 24) & 0xFF;
    rec[1]  = (u_tick >> 16) & 0xFF;
    rec[2]  = (u_tick >> 8)  & 0xFF;
    rec[3]  = u_tick & 0xFF;
    rec[4]  = (s_yaw >> 8) & 0xFF;
    rec[5]  = s_yaw & 0xFF;
    rec[6]  = (s_gyro >> 8) & 0xFF;
    rec[7]  = s_gyro & 0xFF;
    rec[8]  = PARAM_SET;
    for (int i = 9; i < LOG_RECORD_SIZE; i++)
        rec[i] = 0;

    uint32_t addr = LOG_ADDR_START + log_count * LOG_RECORD_SIZE;
    W25Q64_Write(addr, rec, LOG_RECORD_SIZE);
    log_count++;
}

/* ========== 导出 W25Q64 数据到串口 ========== */
static void dump_log(void)
{
    if (!w25q_ok) {
        usb_printf("[LOG] W25Q64 not available\r\n");
        return;
    }
    uint8_t rec[LOG_RECORD_SIZE];
    uint32_t count = 0;
    uint32_t max_addr = LOG_ADDR_START + LOG_MAX_RECORDS * LOG_RECORD_SIZE;
    for (uint32_t addr = LOG_ADDR_START; addr < max_addr; addr += LOG_RECORD_SIZE) {
        W25Q64_Read(addr, rec, LOG_RECORD_SIZE);
        if (rec[0] == 0xFF && rec[1] == 0xFF && rec[2] == 0xFF && rec[3] == 0xFF)
            break;
        count++;
    }
    usb_printf("[LOG] Found %lu records in flash\r\n", (unsigned long)count);
    for (uint32_t i = 0; i < count; i++) {
        W25Q64_Read(LOG_ADDR_START + i * LOG_RECORD_SIZE, rec, LOG_RECORD_SIZE);
        uint32_t tick = ((uint32_t)rec[0] << 24) | ((uint32_t)rec[1] << 16)
                      | ((uint32_t)rec[2] << 8)  | rec[3];
        float yaw   = (int16_t)((rec[4] << 8) | rec[5]) / 100.0f;
        float gyro  = (int16_t)((rec[6] << 8) | rec[7]) / 100.0f;
        usb_printf("L,%lu,%.2f,%.2f\r\n",
                   (unsigned long)tick, yaw, gyro);
    }
    usb_printf("[LOG] Dump complete (%lu records)\r\n", (unsigned long)count);
}

/* ========== 复位所有参考零位 ========== */
static void reset_references(void)
{
    kalman_ref = x_angle;   /* 记录当前卡尔曼角度作为参考零位 */
    gyro_ref   = gyro_yaw;  /* 记录当前陀螺仪积分作为参考零位 */
    P_cov   = 0.1f;
    enc_initialized = 0;
    buf_idx = 0;
    for (uint8_t i = 0; i < ACC_WINDOW_SIZE; i++)
        acc_buffer[i] = 1.0f;
    usb_printf("[ENC] References zeroed\r\n");
}

/* ========== 主函数 ========== */
int main(void)
{
    HAL_Init();
    SystemClock_Config();
    MX_GPIO_Init();
    MX_I2C1_Init();
    MX_I2C2_Init();
    MX_USART1_UART_Init();
    MX_USART2_UART_Init();

    usb_printf("\r\n[ENC] 编码器静态测试 — 手动转弯 + 编码器离线计算真实转角\r\n");
    usb_printf("[ENC] PARAM_SET = %d\r\n", PARAM_SET);

    /* ---- MPU6050 初始化 ---- */
    {
        uint8_t whoami = 0;
        HAL_I2C_Mem_Read(&hi2c1, MPU6050_ADDR, MPU6050_WHO_AM_I,
                         I2C_MEMADD_SIZE_8BIT, &whoami, 1, 100);
        if (whoami != 0x68) {
            usb_printf("[ERR] MPU6050 not found (0x%02X)\r\n", whoami);
            Error_Handler();
        }
        uint8_t val = 0x00;
        HAL_I2C_Mem_Write(&hi2c1, MPU6050_ADDR, MPU6050_PWR_MGMT_1,
                          I2C_MEMADD_SIZE_8BIT, &val, 1, 100);
        HAL_I2C_Mem_Write(&hi2c1, MPU6050_ADDR, MPU6050_GYRO_CONFIG,
                          I2C_MEMADD_SIZE_8BIT, &val, 1, 100);
        HAL_I2C_Mem_Write(&hi2c1, MPU6050_ADDR, MPU6050_ACCEL_CONFIG,
                          I2C_MEMADD_SIZE_8BIT, &val, 1, 100);
        usb_printf("[ENC] MPU6050 OK\r\n");
    }

    calibrate_gyro();

    /* ---- AT8236 驱动板检测与初始化 (软件 I2C) ---- */
    HAL_I2C_MspDeInit(&hi2c2);
    sw_i2c_init();
    HAL_Delay(5);
    {
        uint8_t test_ok = 0;
        if (sw_i2c_start()) {
            sw_i2c_send_byte(0x26 << 1);
            test_ok = sw_i2c_wait_ack();
            sw_i2c_stop();
        }
        if (test_ok) {
            usb_printf("[ENC] AT8236 driver board detected (0x26)\r\n");
            at8236_ok = 1;
            uint8_t cfg_motor_type[] = {0, 2};
            uint8_t cfg_phase[]      = {0, 20};
            uint8_t cfg_pline[]      = {0, 13};
            float wd = 48.00f;
            uint8_t cfg_wheel[4];
            memcpy(cfg_wheel, &wd, 4);
            uint8_t cfg_deadzone[]   = {0x06, 0x40};
            sw_i2c_write(0x26, 0x01, 2, cfg_motor_type); HAL_Delay(10);
            sw_i2c_write(0x26, 0x04, 2, cfg_phase);      HAL_Delay(10);
            sw_i2c_write(0x26, 0x03, 2, cfg_pline);      HAL_Delay(10);
            sw_i2c_write(0x26, 0x05, 4, cfg_wheel);      HAL_Delay(10);
            sw_i2c_write(0x26, 0x02, 2, cfg_deadzone);   HAL_Delay(10);
            usb_printf("[ENC] Motor configured (310/20:1/48mm)\r\n");
        } else {
            usb_printf("[WARN] AT8236 not found — encoders unavailable\r\n");
        }
    }

    /* ---- W25Q64 SPI Flash Init ---- */
    w25q_ok = W25Q64_Init();
    if (w25q_ok) {
        usb_printf("[W25Q] Init OK\r\n");
        uint8_t tx[8] = {0xA5, 0x5A, 0x00, 0xFF, 0x12, 0x34, 0x56, 0x78};
        uint8_t rx[8] = {0};
        W25Q64_Write(W25Q64_TOTAL_SIZE - 256, tx, 8);
        W25Q64_Read(W25Q64_TOTAL_SIZE - 256, rx, 8);
        if (memcmp(tx, rx, 8) == 0)
            usb_printf("[W25Q] R/W test PASS\r\n");
        else
            usb_printf("[W25Q] R/W test FAIL\r\n");
    } else {
        usb_printf("[W25Q] Init FAIL\r\n");
    }

    for (uint8_t i = 0; i < ACC_WINDOW_SIZE; i++)
        acc_buffer[i] = 1.0f;

    usb_printf("[ENC] Ready — send ZERO to reset, manually turn, then REC to compare\r\n");

    uint32_t last_tick = HAL_GetTick();
    uint32_t last_status = HAL_GetTick();

    /* ========== 主循环 (100 Hz) ========== */
    while (1) {
        uint32_t now = HAL_GetTick();
        if (now - last_tick < SAMPLE_PERIOD_MS)
            continue;

        float dt = (now - last_tick) / 1000.0f;
        if (dt > 0.02f) dt = 0.01f;
        last_tick = now;

        /* 步骤 1: 读取 MPU6050 */
        read_mpu6050(&mpu_data);

        /* 步骤 2-4: 加速度计 + 滑动窗口 + 自适应 Q */
        float acc_angle = compute_acc_angle(mpu_data.ax, mpu_data.ay, mpu_data.az);
        float acc_mag = compute_acc_magnitude(mpu_data.ax, mpu_data.ay, mpu_data.az);
        acc_buffer[buf_idx] = acc_mag;
        buf_idx = (buf_idx + 1) % ACC_WINDOW_SIZE;
        float acc_var = compute_acc_variance();
        float Q_adaptive = compute_adaptive_Q(acc_var);

        /* 步骤 5: 卡尔曼滤波角度估计 */
        float gyro_z_dps = (mpu_data.gz - gyro_bias_z) / 131.0f;
        float kalman_yaw = kalman_filter(acc_angle, gyro_z_dps, dt,
                                         R_VAL, Q_adaptive);
        gyro_yaw += gyro_z_dps * dt;

        /* 步骤 6: 读取编码器 */
        read_encoder_distance();

        /* 步骤 7: 电机保持关闭 */
        motor_set_speed(0, 0, 0, 0);

        /* 步骤 8: 可选的 W25Q64 记录 */
        if (logging_enabled)
            log_data(now, kalman_yaw, gyro_z_dps);

        /* 步骤 9: 1Hz 状态提示 */
        if (now - last_status >= 1000) {
            last_status = now;
            float dg = gyro_yaw - gyro_ref;
            float dk = x_angle - kalman_ref;
            usb_printf("> gyro=%+.1f kalman=%+.1f\r\n", (double)dg, (double)dk);
        }

        /* 步骤 10: 串口命令处理 */
        {
            static uint8_t cmd_buf[32];
            static uint8_t cmd_idx = 0;
            int ch;
            while ((ch = uart_rx_getc()) >= 0) {
                if (ch == '\r' || ch == '\n') {
                    cmd_buf[cmd_idx] = '\0';

                    if (strcmp((char *)cmd_buf, "REC") == 0) {
                        /* 核心输出: GYRO_YAW (纯陀螺仪积分), ENC_YAW, KALMAN_DELTA
                         * 均相对于上次 ZERO 时刻的参考值 */
                        float delta_kalman = x_angle - kalman_ref;
                        float delta_gyro   = gyro_yaw - gyro_ref;
                        usb_printf("G,%.2f,%.2f\r\n",
                                   (double)delta_gyro,
                                   (double)delta_kalman);
                    } else if (strcmp((char *)cmd_buf, "ZERO") == 0) {
                        reset_references();
                    } else if (strcmp((char *)cmd_buf, "DUMP") == 0) {
                        dump_log();
                    } else if (strcmp((char *)cmd_buf, "LOG") == 0) {
                        logging_enabled = 1;
                        log_count = 0;
                        usb_printf("[ENC] Logging enabled\r\n");
                    } else if (strcmp((char *)cmd_buf, "STOPLOG") == 0) {
                        logging_enabled = 0;
                        usb_printf("[ENC] Logging stopped (%lu records)\r\n",
                                   (unsigned long)log_count);
                    } else if (strcmp((char *)cmd_buf, "ENC") == 0) {
                        uint8_t eb[4];
                        int r1 = sw_i2c_read(0x26, 0x01, 2, eb);
                        usb_printf("[ENC] cfg_0x01 read=%d val=0x%02x,0x%02x\r\n",
                                   r1, eb[0], eb[1]);
                        int r2 = sw_i2c_read(0x26, 0x20, 4, eb);
                        int32_t m1 = r2 ? ((int32_t)eb[0]<<24|(int32_t)eb[1]<<16|(int32_t)eb[2]<<8|eb[3]) : -1;
                        int r3 = sw_i2c_read(0x26, 0x24, 4, eb);
                        int32_t m2 = r3 ? ((int32_t)eb[0]<<24|(int32_t)eb[1]<<16|(int32_t)eb[2]<<8|eb[3]) : -1;
                        usb_printf("[ENC] M1=%ld  M2=%ld\r\n", (long)m1, (long)m2);
                    } else if (strcmp((char *)cmd_buf, "ERASE") == 0) {
                        W25Q64_EraseSector(LOG_ADDR_START);
                        log_count = 0;
                        usb_printf("[LOG] First sector erased\r\n");
                    } else if (strcmp((char *)cmd_buf, "ERASEALL") == 0) {
                        usb_printf("[LOG] Erasing entire chip (15-30s)...\r\n");
                        W25Q64_EraseChip();
                        log_count = 0;
                        usb_printf("[LOG] Chip erased\r\n");
                    } else if (strcmp((char *)cmd_buf, "TEST") == 0) {
                        /* 编码器诊断: 短暂驱动电机 → 检查计数 */
                        usb_printf("[TEST] Driving motors at PWM=300 for 500ms...\r\n");
                        motor_set_speed(300, 300, 300, 300);
                        HAL_Delay(500);
                        motor_set_speed(0, 0, 0, 0);
                        uint8_t eb[8];
                        if (sw_i2c_read(0x26, 0x20, 4, eb)) {
                            int32_t m1 = ((int32_t)eb[0]<<24|(int32_t)eb[1]<<16
                                         |(int32_t)eb[2]<<8|eb[3]);
                            if (sw_i2c_read(0x26, 0x24, 4, eb)) {
                                int32_t m2 = ((int32_t)eb[0]<<24|(int32_t)eb[1]<<16
                                             |(int32_t)eb[2]<<8|eb[3]);
                                usb_printf("[TEST] After pulse M1=%ld M2=%ld\r\n",
                                           (long)m1, (long)m2);
                            }
                        }
                    } else if (cmd_idx > 0) {
                        usb_printf("[CMD] Unknown: %s\r\n", cmd_buf);
                    }
                    cmd_idx = 0;
                } else if (ch >= ' ' && cmd_idx < sizeof(cmd_buf) - 1) {
                    cmd_buf[cmd_idx++] = ch;
                }
            }
        }
    }
}

/* ========== 系统时钟配置 (HSE 8MHz -> PLL -> 72MHz) ========== */
void SystemClock_Config(void)
{
    RCC_OscInitTypeDef RCC_OscInitStruct = {0};
    RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};

    RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSE;
    RCC_OscInitStruct.HSEState = RCC_HSE_ON;
    RCC_OscInitStruct.HSEPredivValue = RCC_HSE_PREDIV_DIV1;
    RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;
    RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSE;
    RCC_OscInitStruct.PLL.PLLMUL = RCC_PLL_MUL9;
    if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK) {
        RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;
        RCC_OscInitStruct.HSEState = RCC_HSE_OFF;
        RCC_OscInitStruct.HSIState = RCC_HSI_ON;
        RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_HSI_DIV2;
        RCC_OscInitStruct.PLL.PLLMUL = RCC_PLL_MUL16;
        if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)
            Error_Handler();
    }

    RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK | RCC_CLOCKTYPE_SYSCLK
                                | RCC_CLOCKTYPE_PCLK1 | RCC_CLOCKTYPE_PCLK2;
    RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_PLLCLK;
    RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV1;
    RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV2;
    RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV1;
    if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_2) != HAL_OK)
        Error_Handler();
}

/* ========== GPIO 初始化 ========== */
void MX_GPIO_Init(void)
{
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();

    GPIO_InitTypeDef GPIO_InitStruct = {0};
    GPIO_InitStruct.Pin = GPIO_PIN_13;
    GPIO_InitStruct.Mode = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStruct.Pull = GPIO_NOPULL;
    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;
    HAL_GPIO_Init(GPIOC, &GPIO_InitStruct);
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_SET);
}

/* ========== I2C1 初始化 (MPU6050, 100 kHz) ========== */
void MX_I2C1_Init(void)
{
    hi2c1.Instance = I2C1;
    hi2c1.Init.ClockSpeed = 100000;
    hi2c1.Init.DutyCycle = I2C_DUTYCYCLE_2;
    hi2c1.Init.OwnAddress1 = 0;
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    hi2c1.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    hi2c1.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    hi2c1.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
    if (HAL_I2C_Init(&hi2c1) != HAL_OK)
        Error_Handler();
}

/* ========== I2C2 初始化 (AT8236, 100 kHz) ========== */
void MX_I2C2_Init(void)
{
    hi2c2.Instance = I2C2;
    hi2c2.Init.ClockSpeed = 100000;
    hi2c2.Init.DutyCycle = I2C_DUTYCYCLE_2;
    hi2c2.Init.OwnAddress1 = 0;
    hi2c2.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    hi2c2.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;
    hi2c2.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;
    hi2c2.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;
    if (HAL_I2C_Init(&hi2c2) != HAL_OK)
        Error_Handler();
}

/* ========== USART1 初始化 (115200 bps) ========== */
void MX_USART1_UART_Init(void)
{
    huart1.Instance = USART1;
    huart1.Init.BaudRate = 115200;
    huart1.Init.WordLength = UART_WORDLENGTH_8B;
    huart1.Init.StopBits = UART_STOPBITS_1;
    huart1.Init.Parity = UART_PARITY_NONE;
    huart1.Init.Mode = UART_MODE_TX_RX;
    huart1.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart1.Init.OverSampling = UART_OVERSAMPLING_16;
    if (HAL_UART_Init(&huart1) != HAL_OK)
        Error_Handler();
    HAL_UART_Receive_IT(&huart1, &rx_it_byte, 1);
}

/* ========== 蓝牙 USART2 初始化 (HC-06, 9600 baud) ========== */
void MX_USART2_UART_Init(void)
{
    huart2.Instance = USART2;
    huart2.Init.BaudRate = 9600;
    huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1;
    huart2.Init.Parity = UART_PARITY_NONE;
    huart2.Init.Mode = UART_MODE_TX_RX;
    huart2.Init.HwFlowCtl = UART_HWCONTROL_NONE;
    huart2.Init.OverSampling = UART_OVERSAMPLING_16;
    if (HAL_UART_Init(&huart2) != HAL_OK)
        Error_Handler();
}

/* ========== 错误处理 ========== */
void Error_Handler(void)
{
    __disable_irq();
    HAL_GPIO_WritePin(GPIOC, GPIO_PIN_13, GPIO_PIN_RESET);
    while (1) {
        HAL_GPIO_TogglePin(GPIOC, GPIO_PIN_13);
        for (volatile uint32_t i = 0; i < 500000; i++);
    }
}

#ifdef USE_FULL_ASSERT
void assert_failed(uint8_t *file, uint32_t line)
{
    usb_printf("[ASSERT] %s:%lu\r\n", file, line);
}
#endif
