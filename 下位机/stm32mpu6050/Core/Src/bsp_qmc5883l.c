#include "bsp_qmc5883l.h"
#include <math.h>
#include <string.h>

/* ========== 内部 I2C 辅助函数 ========== */

static HAL_StatusTypeDef Mag_WriteReg(QMC5883L_Handle_t *dev,
                                       uint8_t reg, uint8_t val)
{
    return HAL_I2C_Mem_Write(dev->i2c, dev->address, reg,
                              I2C_MEMADD_SIZE_8BIT, &val, 1, 10);
}

static HAL_StatusTypeDef Mag_ReadRegs(QMC5883L_Handle_t *dev,
                                       uint8_t reg, uint8_t *buf, uint8_t len)
{
    return HAL_I2C_Mem_Read(dev->i2c, dev->address, reg,
                             I2C_MEMADD_SIZE_8BIT, buf, len, 10);
}

/* ========== 自动检测芯片类型 ========== */

HAL_StatusTypeDef Mag_AutoDetect(QMC5883L_Handle_t *dev)
{
    uint8_t id[3];
    HAL_StatusTypeDef status;

    if (!dev || !dev->i2c) return HAL_ERROR;

    /* 先尝试 HMC5883L (地址 0x1E) */
    dev->address = HMC5883L_ADDR;
    status = Mag_ReadRegs(dev, HMC5883L_ID_A, id, 3);
    if (status == HAL_OK && id[0] == 0x48 && id[1] == 0x34 && id[2] == 0x33) {
        /* HMC5883L 检测到 */
        dev->chip_type = MAG_CHIP_HMC5883L;

        /* 配置 Config A: 8-average, 75Hz ODR, normal measurement */
        status = Mag_WriteReg(dev, HMC5883L_CONFIG_A, 0x78);
        if (status != HAL_OK) return status;

        /* 配置 Config B: ±1.3 Ga (gain=1090 LSB/Gauss) */
        status = Mag_WriteReg(dev, HMC5883L_CONFIG_B, 0x20);
        if (status != HAL_OK) return status;

        /* 配置 Mode: continuous measurement */
        status = Mag_WriteReg(dev, HMC5883L_MODE, 0x00);
        if (status != HAL_OK) return status;

        dev->lsb_per_gauss = 1090.0f;  /* ±1.3Ga range */
        dev->hard_iron_x = 0;
        dev->hard_iron_y = 0;
        dev->hard_iron_z = 0;

        HAL_Delay(6);  /* 等待首次测量完成 */
        return HAL_OK;
    }

    /* 再尝试 QMC5883L (地址 0x0D) */
    dev->address = QMC5883L_ADDR;
    status = Mag_ReadRegs(dev, QMC5883L_CHIP_ID, id, 1);
    if (status == HAL_OK && id[0] == QMC5883L_CHIP_ID_VALUE) {
        dev->chip_type = MAG_CHIP_QMC5883L;

        /* 软复位 */
        Mag_WriteReg(dev, QMC5883L_CTRL2, 0x80);
        HAL_Delay(10);

        /* CTRL1: 连续模式, 200Hz ODR, ±8G, OSR 512 */
        status = Mag_WriteReg(dev, QMC5883L_CTRL1, 0x1D);
        if (status != HAL_OK) return status;

        /* CTRL2: 默认 */
        HAL_Delay(5);

        dev->lsb_per_gauss = 3000.0f;  /* ±8G range */
        dev->hard_iron_x = 0;
        dev->hard_iron_y = 0;
        dev->hard_iron_z = 0;

        return HAL_OK;
    }

    /* 两种芯片都未检测到 */
    dev->chip_type = MAG_CHIP_NONE;
    dev->address = 0;
    return HAL_ERROR;
}

/* ========== 读取磁力计数据 ========== */

HAL_StatusTypeDef Mag_Read(QMC5883L_Handle_t *dev,
                            int16_t *mx, int16_t *my, int16_t *mz)
{
    uint8_t buf[6];
    HAL_StatusTypeDef status;

    if (dev->chip_type == MAG_CHIP_HMC5883L) {
        /* HMC5883L: 数据寄存器顺序为 X, Z, Y */
        status = Mag_ReadRegs(dev, HMC5883L_DATA_X_MSB, buf, 6);
        if (status != HAL_OK) return status;

        *mx = (int16_t)((uint16_t)buf[0] << 8 | buf[1]);
        *mz = (int16_t)((uint16_t)buf[2] << 8 | buf[3]);
        *my = (int16_t)((uint16_t)buf[4] << 8 | buf[5]);
    } else if (dev->chip_type == MAG_CHIP_QMC5883L) {
        /* QMC5883L: 数据寄存器顺序为 X, Y, Z (LSB first) */
        status = Mag_ReadRegs(dev, QMC5883L_DATA_X_LSB, buf, 6);
        if (status != HAL_OK) return status;

        *mx = (int16_t)((uint16_t)buf[1] << 8 | buf[0]);
        *my = (int16_t)((uint16_t)buf[3] << 8 | buf[2]);
        *mz = (int16_t)((uint16_t)buf[5] << 8 | buf[4]);
    } else {
        *mx = *my = *mz = 0;
        return HAL_ERROR;
    }

    return HAL_OK;
}

HAL_StatusTypeDef Mag_ReadCalibrated(QMC5883L_Handle_t *dev,
                                      int16_t *mx, int16_t *my, int16_t *mz)
{
    HAL_StatusTypeDef status;

    status = Mag_Read(dev, mx, my, mz);
    if (status != HAL_OK) return status;

    *mx -= dev->hard_iron_x;
    *my -= dev->hard_iron_y;
    *mz -= dev->hard_iron_z;

    return HAL_OK;
}

/* ========== 硬铁补偿 ========== */

void Mag_SetHardIron(QMC5883L_Handle_t *dev,
                     int16_t offset_x, int16_t offset_y, int16_t offset_z)
{
    dev->hard_iron_x = offset_x;
    dev->hard_iron_y = offset_y;
    dev->hard_iron_z = offset_z;
}

/* ========== 航向角计算 ========== */

float Mag_ComputeHeading(int16_t mx, int16_t my)
{
    float heading = atan2f((float)my, (float)mx);
    heading *= 180.0f / 3.14159265358979323846f;
    if (heading < 0.0f) heading += 360.0f;
    return heading;
}

/* ========== 芯片类型名称 ========== */

const char* Mag_ChipName(QMC5883L_Handle_t *dev)
{
    switch (dev->chip_type) {
    case MAG_CHIP_HMC5883L: return "HMC5883L";
    case MAG_CHIP_QMC5883L: return "QMC5883L";
    default: return "NONE";
    }
}
