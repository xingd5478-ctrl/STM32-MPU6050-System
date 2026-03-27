#ifndef __PROTOCOL_H
#define __PROTOCOL_H

#include "main.h"

// 发送数据包（由定时器中断调用）
void SendSensorData(void);

// 解析串口命令（在USART中断中调用）
void ParseCommand(uint8_t *buffer, uint16_t len);

// 设置采样周期（由命令解析后调用）
void SetSamplingRate(uint16_t rate_hz);

#endif