#ifndef __BSP_QMC5883L_H
#define __BSP_QMC5883L_H

#include "main.h"
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ========== 支持的芯片类型 ========== */
typedef enum {
    MAG_CHIP_NONE = 0,
    MAG_CHIP_QMC5883L,   /* I2C 0x0D, 标准 QMC5883L */
    MAG_CHIP_HMC5883L,   /* I2C 0x1E, HMC5883L (GY-271 模块常见) */
} MagChipType_t;

/* ========== HMC5883L 寄存器 ========== */
#define HMC5883L_ADDR           0x1E << 1
#define HMC5883L_CONFIG_A       0x00
#define HMC5883L_CONFIG_B       0x01
#define HMC5883L_MODE           0x02
#define HMC5883L_DATA_X_MSB     0x03
#define HMC5883L_DATA_X_LSB     0x04
#define HMC5883L_DATA_Z_MSB     0x05
#define HMC5883L_DATA_Z_LSB     0x06
#define HMC5883L_DATA_Y_MSB     0x07
#define HMC5883L_DATA_Y_LSB     0x08
#define HMC5883L_STATUS         0x09
#define HMC5883L_ID_A           0x0A
#define HMC5883L_ID_B           0x0B
#define HMC5883L_ID_C           0x0C

/* ========== QMC5883L 寄存器 ========== */
#define QMC5883L_ADDR_7BIT      0x0D
#define QMC5883L_ADDR           (QMC5883L_ADDR_7BIT << 1)
#define QMC5883L_DATA_X_LSB     0x00
#define QMC5883L_DATA_X_MSB     0x01
#define QMC5883L_DATA_Y_LSB     0x02
#define QMC5883L_DATA_Y_MSB     0x03
#define QMC5883L_DATA_Z_LSB     0x04
#define QMC5883L_DATA_Z_MSB     0x05
#define QMC5883L_STATUS         0x06
#define QMC5883L_TEMP_LSB       0x07
#define QMC5883L_TEMP_MSB       0x08
#define QMC5883L_CTRL1          0x09
#define QMC5883L_CTRL2          0x0A
#define QMC5883L_SET_RESET      0x0B
#define QMC5883L_CHIP_ID        0x0D
#define QMC5883L_CHIP_ID_VALUE  0xFF

/* ========== 统一设备句柄 ========== */
typedef struct {
    I2C_HandleTypeDef  *i2c;
    uint8_t             address;         /* 7-bit左对齐 I2C 地址 */
    MagChipType_t       chip_type;

    /* 硬铁补偿 (LSB) */
    int16_t             hard_iron_x;
    int16_t             hard_iron_y;
    int16_t             hard_iron_z;

    /* 灵敏度 (LSB/Gauss) */
    float               lsb_per_gauss;
} QMC5883L_Handle_t;

/* ========== API ========== */

/* 自动检测并初始化磁力计 (先尝试 HMC5883L, 再尝试 QMC5883L) */
HAL_StatusTypeDef Mag_AutoDetect(QMC5883L_Handle_t *dev);

/* 读取三轴磁力计 (自动处理 HMC/QMC 寄存器差异) */
HAL_StatusTypeDef Mag_Read(QMC5883L_Handle_t *dev,
                           int16_t *mx, int16_t *my, int16_t *mz);

/* 读取经硬铁补偿后的磁力计值 */
HAL_StatusTypeDef Mag_ReadCalibrated(QMC5883L_Handle_t *dev,
                                      int16_t *mx, int16_t *my, int16_t *mz);

/* 设置硬铁补偿值 */
void Mag_SetHardIron(QMC5883L_Handle_t *dev,
                     int16_t offset_x, int16_t offset_y, int16_t offset_z);

/* 计算航向角 (度, 0-360) */
float Mag_ComputeHeading(int16_t mx, int16_t my);

/* 获取芯片类型名称 */
const char* Mag_ChipName(QMC5883L_Handle_t *dev);

/* 向后兼容的别名 */
#define QMC5883L_Init(dev)          Mag_AutoDetect(dev)
#define QMC5883L_ReadMag(dev, x,y,z) Mag_Read(dev, x, y, z)
#define QMC5883L_ReadMagCalibrated(dev, x,y,z) Mag_ReadCalibrated(dev, x, y, z)
#define QMC5883L_SetHardIron(dev, ox,oy,oz) Mag_SetHardIron(dev, ox, oy, oz)
#define QMC5883L_ComputeHeading(mx, my) Mag_ComputeHeading(mx, my)

#ifdef __cplusplus
}
#endif

#endif /* __BSP_QMC5883L_H */
