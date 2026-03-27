#include "protocol.h"
#include "usart.h"
#include "tim.h"

extern UART_HandleTypeDef huart1;
extern TIM_HandleTypeDef htim2;

// 全局变量：当前采样率（Hz）
volatile uint16_t g_sampling_rate = 25;

// 发送数据缓冲区
static uint8_t tx_buffer[21];

// CRC16计算（可选，此处忽略）
static uint16_t crc16(uint8_t *data, uint16_t len) {
    uint16_t crc = 0xFFFF;
    for (uint16_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (uint8_t j = 0; j < 8; j++) {
            if (crc & 0x8000)
                crc = (crc << 1) ^ 0x1021;
            else
                crc <<= 1;
        }
    }
    return crc;
}

// 发送传感器数据（在主循环或定时器中断中调用）
void SendSensorData(void)
{
    extern int16_t accel_x_mg, accel_y_mg, accel_z_mg;
    extern int16_t pitch_deg10, roll_deg10, yaw_deg10;

    // 构建帧头
    tx_buffer[0] = 0xAA;
    tx_buffer[1] = 0x55;
    tx_buffer[2] = 0x10; // 数据长度 = 16字节

    // 数据部分：16字节
    // 加速度 X (int16, 小端)
    tx_buffer[3] = (uint8_t)(accel_x_mg & 0xFF);
    tx_buffer[4] = (uint8_t)((accel_x_mg >> 8) & 0xFF);
    // Y
    tx_buffer[5] = (uint8_t)(accel_y_mg & 0xFF);
    tx_buffer[6] = (uint8_t)((accel_y_mg >> 8) & 0xFF);
    // Z
    tx_buffer[7] = (uint8_t)(accel_z_mg & 0xFF);
    tx_buffer[8] = (uint8_t)((accel_z_mg >> 8) & 0xFF);
    // Pitch
    tx_buffer[9] = (uint8_t)(pitch_deg10 & 0xFF);
    tx_buffer[10] = (uint8_t)((pitch_deg10 >> 8) & 0xFF);
    // Roll
    tx_buffer[11] = (uint8_t)(roll_deg10 & 0xFF);
    tx_buffer[12] = (uint8_t)((roll_deg10 >> 8) & 0xFF);
    // Yaw
    tx_buffer[13] = (uint8_t)(yaw_deg10 & 0xFF);
    tx_buffer[14] = (uint8_t)((yaw_deg10 >> 8) & 0xFF);
    // 剩余4字节填充0
    tx_buffer[15] = 0;
    tx_buffer[16] = 0;
    tx_buffer[17] = 0;
    tx_buffer[18] = 0;

    // CRC16（最后2字节，可计算也可直接填0，上位机不校验）
    uint16_t crc = crc16(tx_buffer, 19); // 计算前19字节的CRC
    tx_buffer[19] = (uint8_t)(crc & 0xFF);
    tx_buffer[20] = (uint8_t)((crc >> 8) & 0xFF);

    // 发送（阻塞或DMA，此处使用阻塞发送，注意在中断中可能耗时）
    HAL_UART_Transmit(&huart1, tx_buffer, 21, 100);
}

// 设置采样率（Hz），重新配置定时器
void SetSamplingRate(uint16_t rate_hz)
{
    if (rate_hz < 1) rate_hz = 1;
    if (rate_hz > 200) rate_hz = 200;
    g_sampling_rate = rate_hz;

    // 定时器频率 = 72MHz / Prescaler / (Counter Period)
    // 此处我们使用TIM2，预分频器设为7200-1，得到10kHz计数频率，则自动重载值 = 10000 / rate_hz
    uint16_t prescaler = 7200 - 1; // 10kHz
    uint32_t period = 10000 / rate_hz; // 计数值
    if (period < 1) period = 1;
    if (period > 0xFFFF) period = 0xFFFF;

    __HAL_TIM_SET_PRESCALER(&htim2, prescaler);
    __HAL_TIM_SET_AUTORELOAD(&htim2, period - 1);
    // 重新启动定时器
    HAL_TIM_Base_Stop_IT(&htim2);
    HAL_TIM_Base_Start_IT(&htim2);
}

// 解析命令（格式："SxxxL\r\n"）
void ParseCommand(uint8_t *buffer, uint16_t len)
{
    // 简单处理：查找'S'和'L'之间的数字
    for (uint16_t i = 0; i < len; i++) {
        if (buffer[i] == 'S') {
            uint16_t rate = 0;
            i++;
            while (i < len && buffer[i] >= '0' && buffer[i] <= '9') {
                rate = rate * 10 + (buffer[i] - '0');
                i++;
            }
            if (i < len && buffer[i] == 'L') {
                SetSamplingRate(rate);
            }
            break;
        }
    }
}