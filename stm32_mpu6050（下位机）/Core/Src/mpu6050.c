#include "mpu6050.h"
#include "i2c.h"

extern I2C_HandleTypeDef hi2c1;

HAL_StatusTypeDef MPU6050_Init(void)
{
    uint8_t data = 0x00;
    // 唤醒MPU6050 (退出睡眠模式)
    data = 0x00;
    if (HAL_I2C_Mem_Write(&hi2c1, MPU6050_ADDR, MPU6050_PWR_MGMT_1, I2C_MEMADD_SIZE_8BIT, &data, 1, 100) != HAL_OK)
        return HAL_ERROR;
    HAL_Delay(10);
    // 配置加速度计量程为±2g (默认)，无需修改
    // 配置陀螺仪量程为±250°/s (默认)
    return HAL_OK;
}

void MPU6050_ReadAccel(int16_t *ax, int16_t *ay, int16_t *az)
{
    uint8_t buf[6];
    HAL_I2C_Mem_Read(&hi2c1, MPU6050_ADDR, MPU6050_ACCEL_XOUT, I2C_MEMADD_SIZE_8BIT, buf, 6, 100);
    *ax = (int16_t)((buf[0] << 8) | buf[1]);
    *ay = (int16_t)((buf[2] << 8) | buf[3]);
    *az = (int16_t)((buf[4] << 8) | buf[5]);
}

void MPU6050_ReadGyro(int16_t *gx, int16_t *gy, int16_t *gz)
{
    uint8_t buf[6];
    HAL_I2C_Mem_Read(&hi2c1, MPU6050_ADDR, MPU6050_GYRO_XOUT, I2C_MEMADD_SIZE_8BIT, buf, 6, 100);
    *gx = (int16_t)((buf[0] << 8) | buf[1]);
    *gy = (int16_t)((buf[2] << 8) | buf[3]);
    *gz = (int16_t)((buf[4] << 8) | buf[5]);
}