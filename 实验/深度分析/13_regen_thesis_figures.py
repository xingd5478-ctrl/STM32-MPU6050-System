#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
重出毕业论文里被 CRC 坏帧污染的内嵌图 (2026-10-06)。

背景: 主传感器 2h 静态 CSV 的 Z 轴被 17 个 crc_ok=0 坏帧污染, 发表时的
Allan 曲线图 2 (allan.pdf) 显示 ARW≈6.02; 清洗后 Z 轴 ARW≈0.287。本脚本
用清洗后的数据重出该曲线, 直接写入 论文/figures/allan.pdf。

清洗规则与全仓库统一: 剔除 crc_ok<1 或任一轴 |gyro|>5 °/s。

用法:
    cd 实验/深度分析
    PYTHONIOENCODING=utf-8 python 13_regen_thesis_figures.py
"""

import os
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, '..', '..'))
FIG_DIR = os.path.join(PROJ, '论文', 'figures')
MAIN_CSV = os.path.join(PROJ, '实验', '实验数据', '1、2', 'experiment1_static_2h.csv')

FS = 100.0
SPIKE_LIMIT_DPS = 5.0


def allan_overlap(x, fs):
    """IEEE Std 952 重叠 Allan 标准差, tau = 2**p / fs, m <= N//2。"""
    n = len(x)
    cs = np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)])
    taus, adevs = [], []
    p = 0
    while True:
        m = 2 ** p
        if m > n // 2:
            break
        k = np.arange(0, n - m + 1)
        theta = (cs[k + m] - cs[k]) / m
        d = theta[m:] - theta[:-m]
        taus.append(m / fs)
        adevs.append(np.sqrt(0.5 * np.mean(d ** 2)))
        p += 1
    return np.array(taus), np.array(adevs)


def load_clean():
    d = np.genfromtxt(MAIN_CSV, delimiter=',', names=True, invalid_raise=False)
    gx, gy, gz = d['gx_dps'], d['gy_dps'], d['gz_dps']
    crc = d['crc_ok'].astype(int)
    bad = (crc < 1) | (np.abs(gx) > SPIKE_LIMIT_DPS) | (np.abs(gy) > SPIKE_LIMIT_DPS) \
        | (np.abs(gz) > SPIKE_LIMIT_DPS)
    keep = ~bad
    print(f'主传感器 2h: 总 {len(d)} 帧, 坏帧 {int(bad.sum())}, 保留 {int(keep.sum())}')
    return gx[keep], gy[keep], gz[keep]


def main():
    gx, gy, gz = load_clean()

    fig, ax = plt.subplots(figsize=(8, 6))
    series = [('GX (Roll)', gx, '#3498DB'), ('GY (Pitch)', gy, '#2ECC71'),
              ('GZ (Yaw)', gz, '#E74C3C')]
    for name, x, c in series:
        tau, adev = allan_overlap(x - np.mean(x), FS)
        ax.loglog(tau, adev, color=c, lw=1.6, label=name)

    # 典型斜率参考线
    tau, adev_z = allan_overlap(gz - np.mean(gz), FS)
    t0, a0 = 1.0, np.interp(1.0, tau, adev_z)
    tt = np.array([0.1, 1.0, 10.0, 100.0, 1000.0])
    ax.loglog(tt, a0 * tt ** -0.5, 'k--', lw=0.8, alpha=0.5)
    ax.loglog(tt, a0 * tt ** 0.5, 'k:', lw=0.8, alpha=0.5)
    ax.text(0.12, a0 * 0.12 ** -0.5 * 1.3, r'$-1/2$ (ARW)', fontsize=8, alpha=0.7)
    ax.text(120, a0 * 120 ** 0.5 * 0.5, r'$+1/2$ (RRW)', fontsize=8, alpha=0.7)

    ax.set_xlabel(r'$\tau$ (s)', fontsize=11)
    ax.set_ylabel(r'Allan 标准差 $\sigma(\tau)$  ($^{\circ}$/s)', fontsize=11)
    ax.set_title('MPU6050 三轴陀螺仪 Allan 标准差曲线（清洗后）', fontsize=11)
    ax.grid(True, which='both', alpha=0.25)
    ax.legend(fontsize=9)
    fig.tight_layout()
    out = os.path.join(FIG_DIR, 'allan.pdf')
    fig.savefig(out, dpi=200, bbox_inches='tight')
    fig.savefig(out.replace('.pdf', '.png'), dpi=200, bbox_inches='tight')
    print(f'Saved: {out}')
    plt.close(fig)

    regen_three_channel()
    regen_rq_ratio()


def regen_three_channel():
    """三通道 KF RMSE 交叉验证 (清洗后 B 组; Yaw 与 SH/IAE 为部署期数值)。"""
    channels = ['Yaw\n(obs. model\nINCORRECT)', 'Pitch\n(obs. model\nCORRECT)',
                'Roll\n(obs. model\nCORRECT)']
    # Yaw: 部署期 SET1 (硬件); Pitch/Roll: 清洗后逐轴 Allan
    A = [13.1, 1.251, 2.014]
    B = [2.3, 0.790, 1.191]
    SH = [2.4, 0.698, 1.299]
    IAE = [2.3, 0.042, 0.037]

    x = np.arange(len(channels))
    w = 0.2
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.bar(x - 1.5 * w, A, w, label='A: Empirical (R/Q=100)', color='#3498DB')
    ax.bar(x - 0.5 * w, B, w, label='B: Allan fixed (逐轴 R/Q)', color='#F39C12')
    ax.bar(x + 0.5 * w, SH, w, label='SH: Sage-Husa (unbounded, 部署期)', color='#2ECC71')
    ax.bar(x + 1.5 * w, IAE, w, label='IAE: Innov-based (max=100, 部署期)', color='#E74C3C')
    ax.set_yscale('log')
    ax.set_ylabel('RMSE vs Accelerometer Observation (deg)', fontsize=11)
    ax.set_title('Three-Channel Cross-Validation: Kalman Filter RMSE Comparison', fontsize=12)
    ax.set_xticks(x)
    ax.set_xticklabels(channels, fontsize=9)
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.25, axis='y', which='both')
    for xi, vals in zip(x, zip(A, B, SH, IAE)):
        for off, v in zip([-1.5 * w, -0.5 * w, 0.5 * w, 1.5 * w], vals):
            ax.text(xi + off, v * 1.05, f'{v:g}', ha='center', va='bottom', fontsize=7)
    fig.tight_layout()
    out = os.path.join(FIG_DIR, 'three_channel_rmse.pdf')
    fig.savefig(out, dpi=200, bbox_inches='tight')
    fig.savefig(out.replace('.pdf', '.png'), dpi=200, bbox_inches='tight')
    print(f'Saved: {out}')
    plt.close(fig)


def regen_rq_ratio():
    """各方案 R/Q 对比: B/自适应用清洗后逐轴值; SH/IAE 为部署期分析值。"""
    labels = ['A: Empirical\n(default)', 'B: Allan\n(Pitch)', 'B: Allan\n(Roll)',
              'Allan β=10\n(Pitch)', 'Allan β=10\n(Roll)', 'Sage-Husa\n(Pitch)',
              'Sage-Husa\n(Roll)', 'Sage-Husa\n(Yaw)', 'IAE\n(Pitch)', 'IAE\n(Roll)']
    vals = [100.0, 4.34, 2.20, 4.34, 2.20, 3.6, 18.4, 9.0e-5, 2.1e-2, 1.8e-2]
    colors = ['#3498DB', '#F39C12', '#F39C12', '#8E44AD', '#8E44AD',
              '#2ECC71', '#2ECC71', '#2ECC71', '#E74C3C', '#E74C3C']
    fig, ax = plt.subplots(figsize=(11, 6))
    bars = ax.bar(range(len(vals)), vals, color=colors, alpha=0.9)
    ax.set_yscale('log')
    ax.axhline(4.34, color='#F39C12', ls='--', lw=1.2, alpha=0.7,
               label='Allan optimal R/Q (Pitch 4.34)')
    ax.axhline(2.20, color='#8E44AD', ls=':', lw=1.2, alpha=0.7,
               label='Allan optimal R/Q (Roll 2.20)')
    ax.set_ylabel('R/Q Ratio', fontsize=11)
    ax.set_title('R/Q Ratio Across Kalman Filter Configurations', fontsize=12)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=7.5)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v * 1.15, f'{v:.3g}',
                ha='center', va='bottom', fontsize=7)
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.25, axis='y', which='both')
    fig.tight_layout()
    out = os.path.join(FIG_DIR, 'rq_ratio_comparison.pdf')
    fig.savefig(out, dpi=200, bbox_inches='tight')
    fig.savefig(out.replace('.pdf', '.png'), dpi=200, bbox_inches='tight')
    print(f'Saved: {out}')
    plt.close(fig)


if __name__ == '__main__':
    main()
