#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
清洗标定 vs 论文标定 对 Pitch/Roll 滤波结果的影响  (2026-10-06)
================================================================
目的: 若把论文表2 的 B 组参数(R=1.01e-4, Q=1.11e-4, 由被 CRC 坏帧污染的
Z 轴 Allan 得到) 换成"清洗后重算"的 R/Q, Pitch/Roll 的 A/B 对比会怎样?

口径: 与论文实验四一致 —— 单状态、预测含陀螺积分的标量 KF
      (实验/归档/pitch_experiment.py), 数据 实验/实验数据/4/{pitch,roll}/repeated/*.csv。

用法: cd 实验/深度分析 ; PYTHONIOENCODING=utf-8 python 10_clean_vs_paper_filter.py
"""

import os
import sys
import importlib.util
import numpy as np
from scipy import stats

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    'stats8', os.path.join(HERE, '8_pitch_roll_real_stats.py'))
m8 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m8)


def runs(ch):
    folder = os.path.join(m8.DATA4, ch, 'repeated')
    return sorted(os.path.join(folder, f) for f in os.listdir(folder)
                  if f.startswith('run_') and f.endswith('.csv'))


def rmse_set(R, Q):
    out = {'pitch': [], 'roll': []}
    for ch in ('pitch', 'roll'):
        for fp in runs(ch):
            d = m8.load_run(fp)
            ax, ay, az, gx, gy, gz = d[:, 0], d[:, 1], d[:, 2], d[:, 3], d[:, 4], d[:, 5]
            if ch == 'pitch':
                acc = m8.acc_angle_pitch(ax, ay, az)
                gd = gy / m8.GYRO_LSB_PER_DPS
            else:
                acc = m8.acc_angle_roll(ax, ay, az)
                gd = gx / m8.GYRO_LSB_PER_DPS
            est = m8.kf_scalar_1state(gd, acc, R, Q)
            out[ch].append(float(np.sqrt(np.mean((est - acc) ** 2))))
    return out


# 各配置的 (R, Q) 及其 R/Q
CFG = {
    'A 经验默认':        (0.1,       0.001,     100.0),
    'B 论文(污染Z)':     (1.01e-4,   1.11e-4,   0.91),
    'B 清洗Z-自由斜率':  (2.29e-7,   2.67e-9,   85.7),
    'B 清洗Z-模型拟合':  (1.307e-7,  3.10e-10,  421.9),
}

res = {k: rmse_set(R, Q) for k, (R, Q, _) in CFG.items()}
A = res['A 经验默认']

print('=' * 78)
print('Pitch/Roll: 论文 B 组参数 vs 清洗后重算 B 组参数 (配对, n=10)')
print('=' * 78)
print(f"{'配置':<20}{'R/Q':>8}{'Pitch':>9}{'Roll':>9}{'A/Bpit':>9}{'A/Brol':>9}")
print('-' * 78)
for k, (R, Q, rq) in CFG.items():
    pm, rm = np.mean(res[k]['pitch']), np.mean(res[k]['roll'])
    print(f"{k:<20}{rq:>8.1f}{pm:>9.3f}{rm:>9.3f}"
          f"{np.mean(A['pitch'])/pm:>9.2f}{np.mean(A['roll'])/rm:>9.2f}")

print('\n配对 t 检验 (对 A):')
for k in list(CFG)[1:]:
    for ch in ('pitch', 'roll'):
        t, p = stats.ttest_rel(A[ch], res[k][ch])
        print(f"  {k:<20}{ch:<6} ratio={np.mean(A[ch])/np.mean(res[k][ch]):.2f}"
              f"  t={t:6.2f}  p={p:.2e}")
print("\n结论: 只有被污染的 B(R/Q=0.91) 能压低 RMSE(相对加速度计);")
print("      换成清洗后重算的 R/Q(O(10^2)), 改善消失甚至反转。")
