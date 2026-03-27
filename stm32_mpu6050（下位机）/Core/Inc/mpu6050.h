#ifndef __MPU6050_H
#define __MPU6050_H

#include "main.h"

// MPU6050 地址
#define MPU6050_ADDR       0x68 << 1
#define MPU6050_WHO_AM_I   0x75
#define MPU6050_PWR_MGMT_1 0x6B
#define MPU6050_ACCEL_XOUT 0x3B
#define MPU6050_GYRO_XOUT  0x43

// 初始化
HAL_StatusTypeDef MPU6050_Init(void);

// 读取加速度计原始数据（返回int16）
void MPU6050_ReadAccel(int16_t *ax, int16_t *ay, int16_t *az);

// 读取陀螺仪原始数据
void MPU6050_ReadGyro(int16_t *gx, int16_t *gy, int16_t *gz);

#endif