#ifndef __BSP_MPU6050_H
#define __BSP_MPU6050_H

#include "main.h"

#define MPU6050_ADDR       0x68 << 1
#define MPU6050_WHO_AM_I   0x75
#define MPU6050_PWR_MGMT_1 0x6B
#define MPU6050_ACCEL_XOUT 0x3B
#define MPU6050_GYRO_XOUT  0x43

HAL_StatusTypeDef MPU6050_Init(void);
void MPU6050_ReadAccel(int16_t *ax, int16_t *ay, int16_t *az);
void MPU6050_ReadGyro(int16_t *gx, int16_t *gy, int16_t *gz);

#endif