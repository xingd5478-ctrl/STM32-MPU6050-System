/**
  ******************************************************************************
  * @file    main.h
  * @brief   Header for main.c — PID 姿态控制 (亚博智能底盘 + AT8236)
  ******************************************************************************
  */
#ifndef __MAIN_H
#define __MAIN_H

#ifdef __cplusplus
extern "C" {
#endif

#include "stm32f1xx_hal.h"

/* ========== 外设句柄全局声明 ========== */
extern I2C_HandleTypeDef   hi2c1;   /* MPU6050 传感器 */
extern I2C_HandleTypeDef   hi2c2;   /* AT8236 电机驱动板 (取决于实际接线) */
extern UART_HandleTypeDef  huart1;  /* 调试串口 (USB, 115200) */
extern UART_HandleTypeDef  huart2;  /* 蓝牙 HC-06 (9600) */

/* ========== 函数声明 ========== */
void SystemClock_Config(void);
void Error_Handler(void);
void MX_GPIO_Init(void);
void MX_I2C1_Init(void);
void MX_I2C2_Init(void);
void MX_USART1_UART_Init(void);
void MX_USART2_UART_Init(void);

/* ========== 传感器地址 ========== */
#define MPU6050_ADDR    (0x68 << 1)

/* ========== AT8236 电机驱动板 (I2C) ========== */
/* I2C 地址和寄存器映射根据厂家固件定义 (地址 0x26, MEM 方式写入) */
#define AT8236_I2C_ADDR      (0x26 << 1)   /* 驱动板 I2C 7-bit 地址 0x26 */
#define AT8236_REG_PWM       0x07          /* PWM 控制寄存器 */
/* control_pwm(m1,m2,m3,m4): 每个电机 2 字节有符号 (大端), 范围 -1500~1500 */
/* 四轮差速底盘接线: M1=左前, M2=右前, M3=左后, M4=右后 */

#ifdef __cplusplus
}
#endif

#endif /* __MAIN_H */
