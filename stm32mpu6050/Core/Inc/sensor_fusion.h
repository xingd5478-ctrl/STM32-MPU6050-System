#ifndef __SENSOR_FUSION_H
#define __SENSOR_FUSION_H

#include <stdint.h>

void Fusion_Init(void);
void Fusion_Update(int16_t ax, int16_t ay, int16_t az,
                   int16_t gx, int16_t gy, int16_t gz,
                   float dt,
                   float *q, float *roll, float *pitch, float *yaw);

// 注意：该函数返回的是最近一次 Fusion_Update 后的角度值，不会主动更新
void Fusion_GetEuler(float *roll, float *pitch, float *yaw);
void Fusion_Reset(void);

#endif