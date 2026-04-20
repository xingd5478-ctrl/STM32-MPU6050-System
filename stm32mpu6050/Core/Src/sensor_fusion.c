#include "sensor_fusion.h"
#include <math.h>

#define ACCEL_LSB_PER_G     16384.0f
#define GYRO_LSB_PER_DPS    131.0f
#define Kp                  2.0f
#define Ki                  0.005f

static float q0 = 1.0f, q1 = 0.0f, q2 = 0.0f, q3 = 0.0f;
static float integralFBx = 0.0f, integralFBy = 0.0f, integralFBz = 0.0f;

void Fusion_Init(void)
{
    q0 = 1.0f; q1 = 0.0f; q2 = 0.0f; q3 = 0.0f;
    integralFBx = 0.0f; integralFBy = 0.0f; integralFBz = 0.0f;
}

void Fusion_Reset(void)
{
    Fusion_Init();
}

void Fusion_Update(int16_t ax_raw, int16_t ay_raw, int16_t az_raw,
                   int16_t gx_raw, int16_t gy_raw, int16_t gz_raw,
                   float dt,
                   float *q_out, float *roll, float *pitch, float *yaw)
{
    float recipNorm;
    float halfvx, halfvy, halfvz;
    float halfex, halfey, halfez;
    float qa, qb, qc;

    // 转换为物理单位
    float ax = ax_raw / ACCEL_LSB_PER_G;
    float ay = ay_raw / ACCEL_LSB_PER_G;
    float az = az_raw / ACCEL_LSB_PER_G;
    float gx = gx_raw / GYRO_LSB_PER_DPS * 0.0174533f;
    float gy = gy_raw / GYRO_LSB_PER_DPS * 0.0174533f;
    float gz = gz_raw / GYRO_LSB_PER_DPS * 0.0174533f;

    // 加速度向量归一化
    float norm = sqrtf(ax * ax + ay * ay + az * az);
    if (norm < 1e-6f) return;
    recipNorm = 1.0f / norm;
    ax *= recipNorm;
    ay *= recipNorm;
    az *= recipNorm;

    // 根据当前四元数估计重力方向
    halfvx = q1 * q3 - q0 * q2;
    halfvy = q0 * q1 + q2 * q3;
    halfvz = q0 * q0 - 0.5f + q3 * q3;

    // 计算误差（叉积）
    halfex = (ay * halfvz - az * halfvy);
    halfey = (az * halfvx - ax * halfvz);
    halfez = (ax * halfvy - ay * halfvx);

    // 积分误差
    if (Ki > 0.0f) {
        integralFBx += Ki * halfex * dt;
        integralFBy += Ki * halfey * dt;
        integralFBz += Ki * halfez * dt;
        gx += integralFBx;
        gy += integralFBy;
        gz += integralFBz;
    } else {
        integralFBx = 0.0f; integralFBy = 0.0f; integralFBz = 0.0f;
    }

    // 应用比例反馈
    gx += Kp * halfex;
    gy += Kp * halfey;
    gz += Kp * halfez;

    // 一阶龙格库塔更新四元数
    gx *= (0.5f * dt);
    gy *= (0.5f * dt);
    gz *= (0.5f * dt);
    qa = q0; qb = q1; qc = q2;
    q0 += (-qb * gx - qc * gy - q3 * gz);
    q1 += ( qa * gx + qc * gz - q3 * gy);
    q2 += ( qa * gy - qb * gz + q3 * gx);
    q3 += ( qa * gz + qb * gy - qc * gx);

    // 归一化四元数
    norm = sqrtf(q0 * q0 + q1 * q1 + q2 * q2 + q3 * q3);
    if (norm > 1e-6f) {
        recipNorm = 1.0f / norm;
        q0 *= recipNorm;
        q1 *= recipNorm;
        q2 *= recipNorm;
        q3 *= recipNorm;
    }

    // 输出四元数
    if (q_out) {
        q_out[0] = q0;
        q_out[1] = q1;
        q_out[2] = q2;
        q_out[3] = q3;
    }

    // 转换为欧拉角（度）
    if (roll && pitch && yaw) {
        *roll  = atan2f(2.0f * (q0*q1 + q2*q3), 1.0f - 2.0f * (q1*q1 + q2*q2)) * 57.29578f;
        *pitch = asinf(2.0f * (q0*q2 - q3*q1)) * 57.29578f;
        *yaw   = atan2f(2.0f * (q0*q3 + q1*q2), 1.0f - 2.0f * (q2*q2 + q3*q3)) * 57.29578f;
    }
}

void Fusion_GetEuler(float *roll, float *pitch, float *yaw)
{
    if (roll && pitch && yaw) {
        *roll  = atan2f(2.0f * (q0*q1 + q2*q3), 1.0f - 2.0f * (q1*q1 + q2*q2)) * 57.29578f;
        *pitch = asinf(2.0f * (q0*q2 - q3*q1)) * 57.29578f;
        *yaw   = atan2f(2.0f * (q0*q3 + q1*q2), 1.0f - 2.0f * (q2*q2 + q3*q3)) * 57.29578f;
    }
}