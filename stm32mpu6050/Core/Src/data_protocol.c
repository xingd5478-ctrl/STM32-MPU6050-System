#include "data_protocol.h"
#include "main.h"
#include <string.h>

extern UART_HandleTypeDef huart1;

uint16_t crc16(uint8_t *data, uint16_t len)
{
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

void Protocol_SendQuatAndAccel(float *q, int16_t *accel)
{
    uint8_t tx_buffer[27];
    tx_buffer[0] = 0xAA;
    tx_buffer[1] = 0x55;
    tx_buffer[2] = 22;

    memcpy(&tx_buffer[3], q, 16);
    memcpy(&tx_buffer[19], accel, 6);

    uint16_t crc = crc16(tx_buffer, 25);
    tx_buffer[25] = (uint8_t)(crc & 0xFF);
    tx_buffer[26] = (uint8_t)((crc >> 8) & 0xFF);

    HAL_UART_Transmit(&huart1, tx_buffer, 27, 100);
}

void Protocol_SendEulerAndAccel(float *euler, int16_t *accel)
{
    uint8_t tx_buffer[23];
    tx_buffer[0] = 0xAA;   // 修正帧头
    tx_buffer[1] = 0x55;
    tx_buffer[2] = 18;

    memcpy(&tx_buffer[3], euler, 12);
    memcpy(&tx_buffer[15], accel, 6);

    uint16_t crc = crc16(tx_buffer, 21);
    tx_buffer[21] = (uint8_t)(crc & 0xFF);
    tx_buffer[22] = (uint8_t)((crc >> 8) & 0xFF);

    HAL_UART_Transmit(&huart1, tx_buffer, 23, 100);
}