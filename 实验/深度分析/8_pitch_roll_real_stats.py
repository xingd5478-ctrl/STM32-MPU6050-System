#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pitch/Roll 通道 真实重复数据统计检验 (配对 t 检验 + Wilcoxon 符号秩检验)
========================================================================
目的
----
复核论文中 Pitch/Roll 通道"A(经验默认 R/Q=100) vs B(Allan 映射 R/Q=0.91)"
的 RMSE 改善倍数 (论文报 2.68x / 2.31x, p<0.001) 是否能在**真实重复采集数据**
上复现。

背景 (2026-10-06 核查)
----------------------
- 论文正文的逐次 RMSE 数组来自 `实验/深度分析/2_statistical_depth.py:178-183`,
  是**手工硬编码**的, 并非从 repeated/*.csv 读出。
- 该文件里 p<0.001 实为 TOST 等价性检验值, 不是 t 检验值。
- 本脚本用仓库自带的两种 KF 口径, 从 `实验/实验数据/4/{pitch,roll}/repeated/`
  的 10 次原始数据**直接复算**, 输出可复现的配对检验结果。

两种滤波口径 (仓库内均存在)
---------------------------
1. SCALAR_1STATE (论文实验四口径 / pitch_experiment.py):
   单状态 [angle], 预测 x_pred = x + gyro*dt, P_pred = P + Q;
   更新角度以加速度计角度为观测。**含陀螺积分**, R/Q 影响显著。
2. MATRIX_2STATE_GYROFREE (analyze_roll_pitch.py 口径):
   二状态 [angle, bias], A=[[1,-dt],[0,1]], H=[1,0], 观测=加速度计角度。
   **不含陀螺积分** (陀螺仅用于 D 组纯积分), R/Q 影响很小。

用法
----
    cd 实验/深度分析
    PYTHONIOENCODING=utf-8 python 8_pitch_roll_real_stats.py

输出
----
- 控制台: 两口径 x 两通道的 A/B 逐次 RMSE 均值、改善倍数、配对 t 检验、Wilcoxon
- `outputs/pitch_roll_real_stats.json`: 机器可读结果
"""

import os
import json
import numpy as np
from scipy import stats

# ===================== 常量 (与仓库 config.py / pitch_experiment.py 一致) =====
FS = 100.0
DT = 1.0 / FS
ACCEL_LSB_PER_G = 16384.0   # ±2g
GYRO_LSB_PER_DPS = 131.0    # ±250 dps

# 四组参数 (与论文表 4 / analyze_roll_pitch.py / pitch_experiment.py 一致)
GROUPS = {
    'A': {'name': 'A 经验默认',  'R': 0.1,      'Q': 0.001},
    'B': {'name': 'B Allan固定', 'R': 1.01e-4,  'Q': 1.11e-4},
}

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA4 = os.path.join(PROJ, '实验', '实验数据', '4')
OUT_DIR = os.path.join(HERE, 'outputs')


# ===================== 数据读取 =====================
def load_run(csv_path):
    """读单次 run 的原始 6 轴 CSV (列为 ax,ay,az,gx,gy,gz)。"""
    arr = np.genfromtxt(csv_path, delimiter=',', skip_header=1)
    if arr.ndim == 1:
        arr = arr.reshape(1, -1)
    return arr  # (N, 6)


def acc_angle_pitch(ax, ay, az):
    return np.degrees(np.arctan2(-ax, np.sqrt(ay**2 + az**2)))


def acc_angle_roll(ax, ay, az):
    return np.degrees(np.arctan2(ay, az))


# ===================== 滤波实现 =====================
def kf_scalar_1state(gyro_dps, acc_deg, R, Q, adaptive=False,
                     acc_mag=None, beta_max=10.0, thr=0.3, win=10):
    """pitch_experiment.py 口径: 单状态, 预测含陀螺积分。"""
    n = len(gyro_dps)
    x = 0.0
    P = 0.1
    out = np.zeros(n)
    for k in range(n):
        Qk = Q
        if adaptive and acc_mag is not None and k >= 1:
            w = acc_mag[max(0, k - win + 1):k + 1]
            v = np.var(w) if len(w) >= 2 else 0.0
            if v > thr:
                Qk = Q * (1.0 + (beta_max - 1.0) * min(1.0, (v - thr) / thr))
        x_pred = x + gyro_dps[k] * DT
        P_pred = P + Qk
        innov = acc_deg[k] - x_pred
        if innov > 180.0:
            innov -= 360.0
        elif innov < -180.0:
            innov += 360.0
        K = P_pred / (P_pred + R)
        x = x_pred + K * innov
        if x > 180.0:
            x -= 360.0
        elif x < -180.0:
            x += 360.0
        P = (1.0 - K) * P_pred
        out[k] = x
    return out


def kf_matrix_2state_gyrofree(acc_deg, R, Q, adaptive=False,
                              acc_mag=None, beta_max=10.0, thr=0.3, win=10):
    """analyze_roll_pitch.py 口径: 二状态 [angle, bias], 不含陀螺积分。"""
    n = len(acc_deg)
    A = np.array([[1.0, -DT], [0.0, 1.0]])
    H = np.array([1.0, 0.0])
    x = np.array([acc_deg[0], 0.0])
    P = np.eye(2) * 0.1
    out = np.zeros(n)
    for k in range(n):
        Qk = Q
        if adaptive and acc_mag is not None and k >= win:
            w = acc_mag[k - win + 1:k + 1]
            v = np.var(w)
            if v > thr:
                Qk = Q * (1.0 + (beta_max - 1.0) * min(1.0, (v - thr) / thr))
        x_pred = A @ x
        P_pred = A @ P @ A.T + np.eye(2) * Qk
        z = acc_deg[k]
        S = P_pred[0, 0] + R
        K = P_pred[:, 0] / S
        x = x_pred + K * (z - x_pred[0])
        P = (np.eye(2) - np.outer(K, H)) @ P_pred
        out[k] = x[0]
    return out


# ===================== 主流程 =====================
def rmse_per_run(channel, method):
    """返回 A、B 两组在 10 次 run 上的 RMSE 数组。"""
    folder = os.path.join(DATA4, channel, 'repeated')
    files = sorted(f for f in os.listdir(folder)
                   if f.startswith('run_') and f.endswith('.csv'))
    rmse = {'A': [], 'B': []}
    for f in files:
        d = load_run(os.path.join(folder, f))
        ax, ay, az, gx, gy, gz = d[:, 0], d[:, 1], d[:, 2], d[:, 3], d[:, 4], d[:, 5]
        if channel == 'pitch':
            acc_deg = acc_angle_pitch(ax, ay, az)
            gyro_dps = gy / GYRO_LSB_PER_DPS
        else:
            acc_deg = acc_angle_roll(ax, ay, az)
            gyro_dps = gx / GYRO_LSB_PER_DPS
        acc_mag = np.sqrt((ax / ACCEL_LSB_PER_G)**2 +
                          (ay / ACCEL_LSB_PER_G)**2 +
                          (az / ACCEL_LSB_PER_G)**2)
        for g, cfg in GROUPS.items():
            if method == 'scalar_1state':
                est = kf_scalar_1state(gyro_dps, acc_deg, cfg['R'], cfg['Q'])
            else:
                est = kf_matrix_2state_gyrofree(acc_deg, cfg['R'], cfg['Q'])
            rmse[g].append(float(np.sqrt(np.mean((est - acc_deg)**2))))
    return {g: np.array(v) for g, v in rmse.items()}, len(files)


def analyze(channel, method):
    rmse, n_run = rmse_per_run(channel, method)
    A, B = rmse['A'], rmse['B']
    ratio = A.mean() / B.mean()
    t_stat, p_t = stats.ttest_rel(A, B)
    try:
        w_stat, p_w = stats.wilcoxon(A, B)
    except ValueError:
        w_stat, p_w = float('nan'), float('nan')
    return {
        'channel': channel,
        'method': method,
        'n_runs': n_run,
        'A_mean': round(float(A.mean()), 4),
        'B_mean': round(float(B.mean()), 4),
        'A_over_B_ratio': round(float(ratio), 4),
        'A_std': round(float(A.std(ddof=1)), 4),
        'B_std': round(float(B.std(ddof=1)), 4),
        'paired_t_stat': round(float(t_stat), 4),
        'paired_t_p': round(float(p_t), 6),
        'wilcoxon_stat': round(float(w_stat), 4) if np.isfinite(w_stat) else None,
        'wilcoxon_p': round(float(p_w), 6) if np.isfinite(p_w) else None,
        'A_runs': [round(float(v), 4) for v in A],
        'B_runs': [round(float(v), 4) for v in B],
    }


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    methods = [
        ('scalar_1state', '标量单状态(含陀螺积分, pitch_experiment 口径)'),
        ('matrix_2state', '矩阵二状态(无陀螺积分, analyze_roll_pitch 口径)'),
    ]
    results = []
    for m_key, m_desc in methods:
        for ch in ['pitch', 'roll']:
            r = analyze(ch, m_key)
            r['method_desc'] = m_desc
            results.append(r)

    print('=' * 78)
    print('Pitch/Roll 真实重复数据: A(R/Q=100) vs B(R/Q=0.91) 配对统计')
    print('数据: 实验/实验数据/4/{pitch,roll}/repeated/run_01..10.csv (各10次)')
    print('=' * 78)
    for m_key, m_desc in methods:
        print(f'\n[口径] {m_desc}')
        print(f"{'通道':<7}{'A均值':>9}{'B均值':>9}{'A/B':>8}"
              f"{'t值':>10}{'t检验p':>12}{'Wilcoxon_p':>12}")
        for ch in ['pitch', 'roll']:
            r = next(x for x in results if x['channel'] == ch and x['method'] == m_key)
            print(f"{ch:<7}{r['A_mean']:>9.3f}{r['B_mean']:>9.3f}"
                  f"{r['A_over_B_ratio']:>8.2f}{r['paired_t_stat']:>10.2f}"
                  f"{r['paired_t_p']:>12.5f}{r['wilcoxon_p']:>12.5f}")

    out = os.path.join(OUT_DIR, 'pitch_roll_real_stats.json')
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f'\n结果已保存: {out}')
    return results


if __name__ == '__main__':
    main()
