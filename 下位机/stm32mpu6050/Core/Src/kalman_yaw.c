#include "kalman_yaw.h"
#include <math.h>
#include <string.h>

/* ========== 初始化 ========== */

void KalmanYaw_Init(KalmanYaw_t *kf, float R, float Q_base,
                    float beta_max, float dt)
{
    memset(kf, 0, sizeof(KalmanYaw_t));
    kf->theta = 0.0f;
    kf->bias = 0.0f;
    kf->P = 1.0f;           /* 初始不确定性 */
    kf->Q = Q_base;
    kf->Q_base = Q_base;
    kf->R = R;
    kf->beta_max = beta_max;
    kf->acc_threshold = 0.3f;
    kf->dt = dt;
    kf->adaptive_enabled = (beta_max > 1.0f) ? 1 : 0;
    kf->current_q_mult = 1.0f;

    memset(kf->acc_buf, 0, sizeof(kf->acc_buf));
    kf->acc_idx = 0;
    kf->acc_var = 0.0f;
}

void KalmanYaw_SetHeading(KalmanYaw_t *kf, float heading)
{
    kf->theta = heading;
    kf->P = kf->R;  /* 重置信任度为观测噪声水平 */
}

/* ========== 预测步骤 ========== */

float KalmanYaw_Predict(KalmanYaw_t *kf, float gyro_z)
{
    /* 状态预测: θ_k = θ_{k-1} + (ω_z - bias) * Δt */
    float gyro_corrected = gyro_z - kf->bias;
    kf->theta += gyro_corrected * kf->dt;

    /* 误差协方差预测: P = P + Q */
    kf->P += kf->Q;

    return kf->theta;
}

/* ========== 更新步骤 ========== */

float KalmanYaw_Update(KalmanYaw_t *kf, float mag_heading)
{
    /* 处理角度环绕 (0°↔360°) */
    float innovation = mag_heading - kf->theta;
    while (innovation > 180.0f)  innovation -= 360.0f;
    while (innovation < -180.0f) innovation += 360.0f;

    /* 卡尔曼增益: K = P / (P + R) */
    float K = kf->P / (kf->P + kf->R);

    /* 状态更新: θ = θ + K * (z - θ) */
    kf->theta += K * innovation;

    /* 角度归一化 */
    while (kf->theta > 360.0f)  kf->theta -= 360.0f;
    while (kf->theta < 0.0f)    kf->theta += 360.0f;

    /* 误差协方差更新: P = (1 - K) * P */
    kf->P = (1.0f - K) * kf->P;

    return kf->theta;
}

/* ========== 自适应Q策略 ========== */

void KalmanYaw_AdaptQ(KalmanYaw_t *kf, float acc_magnitude)
{
    if (!kf->adaptive_enabled) return;

    /* 更新环形缓冲区 */
    kf->acc_buf[kf->acc_idx] = acc_magnitude;
    kf->acc_idx = (kf->acc_idx + 1) % 10;

    /* 计算滑动方差 */
    float mean = 0.0f;
    for (int i = 0; i < 10; i++) {
        mean += kf->acc_buf[i];
    }
    mean /= 10.0f;

    float var = 0.0f;
    for (int i = 0; i < 10; i++) {
        float diff = kf->acc_buf[i] - mean;
        var += diff * diff;
    }
    var /= 10.0f;
    kf->acc_var = var;

    /* 计算缩放因子 γ (论文式5.9) */
    float gamma = 1.0f;
    if (var > kf->acc_threshold) {
        float ratio = (var - kf->acc_threshold) / kf->acc_threshold;
        if (ratio > 1.0f) ratio = 1.0f;
        gamma = 1.0f + (kf->beta_max - 1.0f) * ratio;
    }

    kf->Q = gamma * kf->Q_base;
    kf->current_q_mult = gamma;
}

/* ========== 便捷一步更新 ========== */

float KalmanYaw_Step(KalmanYaw_t *kf, float gyro_z, float mag_heading,
                     int mag_valid, float acc_magnitude)
{
    KalmanYaw_Predict(kf, gyro_z);
    KalmanYaw_AdaptQ(kf, acc_magnitude);

    if (mag_valid) {
        KalmanYaw_Update(kf, mag_heading);
    }

    return kf->theta;
}
