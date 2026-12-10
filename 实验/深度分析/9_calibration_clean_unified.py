#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
统一 Allan 标定表: 主传感器(清洗坏帧) + 三片交叉标定, **单一估计口径**
====================================================================
问题背景 (2026-10-06 复核)
--------------------------
1. 主传感器 2 h 静态数据发表 ARW = GX 0.598 / GY 0.570 / GZ 6.021 °/√h,
   看似"三轴相差约 10 倍"; 三片交叉标定 Z 轴 ARW 仅 0.20~0.30 °/√h。
2. 核查发现: 主传感器 CSV 的 `crc_ok` 列有 17 个坏帧(=0), 陀螺样本可达
   ±232 °/s, 发表分析**未剔除**, 污染了三轴 ARW。
3. 且原主传感器口径(自由斜率拟合)与三片口径(模型拟合)不同, 二者不可混用。

本脚本用 **同一个估计口径**(三片交叉标定所用: 非重叠倍频分箱 Allan +
三参数模型拟合 sqrt(N²/t + B² + K²t/3)) 同时处理:
    (a) 主传感器 2 h 数据, 分别给出 [含坏帧] 与 [清洗坏帧] 两列;
    (b) 三片 30 min 交叉标定数据。
从而得到可直接横向比较的统一 R/Q 表。

用法
----
    cd 实验/深度分析
    PYTHONIOENCODING=utf-8 python 9_calibration_clean_unified.py
"""

import os
import sys
import json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.append(os.path.join(PROJ, '上位机', 'python'))

from cross_chip_validate import compute_allan, fit_allan, rq_from_allan  # noqa: E402

FS = 100.0
GYRO_SCALE = 131.0
SPIKE_LIMIT_DPS = 5.0
MAIN_CSV = os.path.join(PROJ, '实验', '实验数据', '1、2', 'experiment1_static_2h.csv')
CHIP_DIR = os.path.join(PROJ, '实验', '实验数据', 'multi_sensor')
OUT_DIR = os.path.join(HERE, 'outputs')


def fit_rq(signal):
    """用交叉标定同款口径对一段陀螺数据(dps)拟合 ARW/BI/RRW/R/Q。"""
    x = np.asarray(signal, float)
    x = x[np.isfinite(x)]
    x = x - np.mean(x)
    tau, sigma = compute_allan(x)
    coeff = fit_allan(tau, sigma)
    if coeff is None:
        return None
    rq = rq_from_allan(coeff)
    return {**coeff, **rq}


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    print('=' * 84)
    print('统一 Allan 标定表 (单一模型拟合口径): 主传感器含坏帧 vs 清洗 vs 三片')
    print('=' * 84)

    d = np.genfromtxt(MAIN_CSV, delimiter=',', names=True, invalid_raise=False)
    gx, gy, gz = d['gx_dps'], d['gy_dps'], d['gz_dps']
    crc = d['crc_ok'].astype(int)
    bad = (crc < 1) | (np.abs(gx) > SPIKE_LIMIT_DPS) | (np.abs(gy) > SPIKE_LIMIT_DPS) \
        | (np.abs(gz) > SPIKE_LIMIT_DPS)
    keep = ~bad
    print(f'\n主传感器 2h: 总 {len(d)} 帧, 坏帧 {int(bad.sum())}, 保留 {int(keep.sum())}')

    rows = []
    for ax, name in [('gx', 'GX'), ('gy', 'GY'), ('gz', 'GZ')]:
        raw = {'gx': gx, 'gy': gy, 'gz': gz}[ax]
        m_raw = fit_rq(raw)
        m_cln = fit_rq(raw[keep])
        rows.append((name, m_raw, m_cln))

    print(f"\n[主传感器 2h, Z 轴 Allan 拟合]")
    print(f"{'轴':<5}{'状态':<8}{'ARW':>9}{'BI':>12}{'RRW':>9}{'R':>12}{'Q':>12}{'R/Q':>9}")
    print('-' * 76)
    for name, m_raw, m_cln in rows:
        for tag, m in [('含坏帧', m_raw), ('清洗', m_cln)]:
            print(f"{name:<5}{tag:<8}{m['ARW']:>9.3f}{m['BI']:>12.3e}"
                  f"{m['RRW']:>9.3f}{m['R']:>12.3e}{m['Q']:>12.3e}{m['R/Q']:>9.1f}")

    print(f"\n[三片交叉标定 30min, Z 轴]")
    print(f"{'单元':<9}{'ARW':>9}{'BI':>12}{'RRW':>9}{'R':>12}{'Q':>12}{'R/Q':>9}")
    print('-' * 72)
    chips = {}
    for i in (1, 2, 3):
        f = os.path.join(CHIP_DIR, f'unit_{i}_static.csv')
        dd = np.genfromtxt(f, delimiter=',', names=True, invalid_raise=False)
        m = fit_rq(dd['gz_raw'] / GYRO_SCALE)
        chips[f'unit_{i}'] = m
        print(f"unit_{i:<5}{m['ARW']:>9.3f}{m['BI']:>12.3e}{m['RRW']:>9.3f}"
              f"{m['R']:>12.3e}{m['Q']:>12.3e}{m['R/Q']:>9.1f}")

    rq_vals = [chips[u]['R/Q'] for u in chips]
    print(f"\n三片 R/Q 均值={np.mean(rq_vals):.1f}  CoV={np.std(rq_vals, ddof=1)/np.mean(rq_vals)*100:.1f}%")

    out = {
        'main_sensor_2h_model_fit': {
            name: {'with_bad_frames': mr, 'cleaned': mc} for name, mr, mc in rows},
        'cross_chip_30min_z': chips,
    }
    path = os.path.join(OUT_DIR, 'calibration_clean_unified.json')
    with open(path, 'w', encoding='utf-8') as fjs:
        json.dump(out, fjs, ensure_ascii=False, indent=2, default=float)
    print(f'\n结果已保存: {path}')


if __name__ == '__main__':
    main()
