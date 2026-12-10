#ifndef __KALMAN_YAW_H
#define __KALMAN_YAW_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ========== 偏航角卡尔曼滤波器 (标量, 1D) ==========
 *
 * 状态: θ (偏航角, 度)
 * 预测: θ_k = θ_{k-1} + ω_z * Δt + w_k
 * 观测: z_k = ψ_mag (磁力计航向角, 度) + v_k
 *
 * 参数来源:
 *   R_mag: 磁力计测量噪声方差 (度²) — 建议通过磁力计静态Allan方差标定
 *   Q_gyro: 过程噪声方差 (度²) — 由陀螺仪Z轴RRW系数通过Allan方差映射
 *
 * 论文中三组参数方案:
 *   A (经验默认): R=0.1,  Q=0.001
 *   B (Allan固定): R=1.01e-4, Q=1.11e-4
 *   C (Allan自适应): R固定, Q在线自适应 (β_max=10)
 */

typedef struct {
    float theta;        /* 偏航角估计值 (度) */
    float bias;         /* 陀螺零偏估计值 (度/s) — 暂不估计, 设为0 */
    float P;            /* 误差协方差 */
    float Q;            /* 过程噪声协方差 (当前值) */
    float Q_base;       /* 过程噪声协方差基线 (Allan标定值) */
    float R;            /* 测量噪声协方差 */
    float beta_max;     /* 自适应Q最大放大倍数 */
    float acc_threshold;/* 运动强度检测阈值 */
    float dt;           /* 采样周期 (s) */

    /* 自适应Q状态 */
    float acc_var;      /* 加速度幅值滑动方差 */
    float acc_buf[10];  /* 加速度幅值环形缓冲区 */
    uint8_t acc_idx;    /* 缓冲区索引 */
    uint8_t adaptive_enabled; /* 是否启用自适应Q */

    /* 统计 */
    float current_q_mult; /* 当前Q的放大倍数 */
} KalmanYaw_t;

/* ========== API ========== */

/* 初始化滤波器
 *   kf:     滤波器句柄
 *   R:      测量噪声协方差
 *   Q_base: 过程噪声基线
 *   beta_max: 自适应Q上界
 *   dt:     采样周期
 */
void KalmanYaw_Init(KalmanYaw_t *kf, float R, float Q_base,
                    float beta_max, float dt);

/* 设置初始偏航角 */
void KalmanYaw_SetHeading(KalmanYaw_t *kf, float heading);

/* 预测步骤 (由陀螺仪角速度驱动)
 *   gyro_z: Z轴角速度 (度/s, 已减零偏)
 *   返回: 预测后的先验估计
 */
float KalmanYaw_Predict(KalmanYaw_t *kf, float gyro_z);

/* 更新步骤 (由磁力计航向角驱动)
 *   mag_heading: 磁力计计算的航向角 (度)
 *   返回: 更新后的后验估计
 */
float KalmanYaw_Update(KalmanYaw_t *kf, float mag_heading);

/* 自适应Q调整 (基于加速度幅值方差)
 *   acc_magnitude: 三轴加速度二范数 (任意单位, 用于检测运动)
 */
void KalmanYaw_AdaptQ(KalmanYaw_t *kf, float acc_magnitude);

/* 便捷: 一步完成 Predict + AdaptQ + (可选)Update */
float KalmanYaw_Step(KalmanYaw_t *kf, float gyro_z, float mag_heading,
                     int mag_valid, float acc_magnitude);

#ifdef __cplusplus
}
#endif

#endif /* __KALMAN_YAW_H */
