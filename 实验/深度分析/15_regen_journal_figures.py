#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
重出期刊论文的三张内嵌图（2026-10-06），供定点替换 docx 内 media 用。

背景：期刊论文 §2.1 表1 已改为"三轴 + CRC 清洗后"，§4.5 的 B 组 RMSE 已改为
0.790/1.191，但内嵌的三张静态图仍是清洗前数据：
  - 图2 (word/media/image2.png)  : 单 Z 轴，ARW=6.084（污染值）
  - 图5 (word/media/image5.png)  : 三通道 RMSE，"B: Allan (R/Q=0.91)"，B=0.467/0.873
  - 图6 (word/media/image6.png)  : R/Q 比值，B=0.9，参考线 "Allan optimal R/Q=0.91"

本脚本按 docx 内原图的画幅比例重出：
  image2 aspect 1.4686 / image5 1.5770 / image6 1.8530（PIL 白边补齐到精确比例，避免拉伸）

输出：论文/期刊论文/final/journal_figs_regen/{fig2,fig5,fig6}.png
用法：
    cd 实验/深度分析
    PYTHONIOENCODING=utf-8 python 15_regen_journal_figures.py
"""

import os
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, '..', '..'))
MAIN_CSV = os.path.join(PROJ, '实验', '实验数据', '1、2', 'experiment1_static_2h.csv')
OUT = os.path.join(PROJ, '论文', '期刊论文', 'final', 'journal_figs_regen')
os.makedirs(OUT, exist_ok=True)

FS = 100.0
SPIKE_LIMIT_DPS = 5.0

# 清洗后逐轴（自由斜率）标定值
R_Q = {'Pitch': 4.34, 'Roll': 2.20}


def allan_overlap(x, fs):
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


def load_clean_3axis():
    d = np.genfromtxt(MAIN_CSV, delimiter=',', names=True, invalid_raise=False)
    gx, gy, gz = d['gx_dps'], d['gy_dps'], d['gz_dps']
    crc = d['crc_ok'].astype(int)
    bad = (crc < 1) | (np.abs(gx) > SPIKE_LIMIT_DPS) | (np.abs(gy) > SPIKE_LIMIT_DPS) \
        | (np.abs(gz) > SPIKE_LIMIT_DPS)
    keep = ~bad
    print(f'2h: 总 {len(d)} 帧, 坏帧 {int(bad.sum())}, 保留 {int(keep.sum())}')
    return gx[keep], gy[keep], gz[keep]


def pad_to_aspect(path, target_ratio):
    """白边补齐到精确宽高比，避免 docx 内被拉伸。"""
    im = Image.open(path).convert('RGB')
    w, h = im.size
    cur = w / h
    if cur < target_ratio:      # 太窄 -> 两侧补
        new_w = int(round(h * target_ratio))
        canvas = Image.new('RGB', (new_w, h), 'white')
        canvas.paste(im, ((new_w - w) // 2, 0))
    else:                        # 太高 -> 上下补
        new_h = int(round(w / target_ratio))
        canvas = Image.new('RGB', (w, new_h), 'white')
        canvas.paste(im, (0, (new_h - h) // 2))
    canvas.save(path)
    print(f'  padded {os.path.basename(path)} -> {canvas.size} (ratio={canvas.size[0]/canvas.size[1]:.4f})')


# ── 图2：三轴 Allan 标准差曲线（清洗后）+ ARW(-1/2)/BI(0) 分段拟合 ─────
def fig2():
    gx, gy, gz = load_clean_3axis()
    fig, ax = plt.subplots(figsize=(8.8, 6.0))
    series = [('GX (Roll)', gx, '#3498DB'), ('GY (Pitch)', gy, '#2ECC71'),
              ('GZ (Yaw)', gz, '#E74C3C')]
    for name, x, c in series:
        tau, adev = allan_overlap(x - np.mean(x), FS)
        ax.loglog(tau, adev, color=c, lw=1.8, marker='o', ms=2.5,
                  markeredgecolor='none', label=name)
        # -1/2 段（ARW）: 过 τ=1 的斜率 -1/2 直线
        tt = np.array([tau.min(), 1.0, tau.max()])
        a0 = np.interp(1.0, tau, adev)
        ax.loglog(tt, a0 * tt ** -0.5, color=c, ls='--', lw=1.0, alpha=0.55)
        # 0 段（BI）: 最小值处的水平线
        ax.loglog(tau, np.full_like(tau, adev.min()), color=c, ls=':', lw=1.0,
                  alpha=0.55)
    ax.text(0.12, 3.2e-2, r'$-1/2$ (ARW)', fontsize=9, alpha=0.75)
    ax.text(60, 8.5e-4, r'$0$ (BI)', fontsize=9, alpha=0.75)
    ax.set_xlabel(r'Cluster Time $\tau$ (s)', fontsize=11)
    ax.set_ylabel(r'Allan Deviation $\sigma(\tau)$  ($^{\circ}$/s)', fontsize=11)
    ax.set_title('Allan Variance Analysis: MPU6050 Three-Axis Gyroscope (CRC-cleaned)',
                 fontsize=12)
    ax.grid(True, which='both', alpha=0.25)
    ax.legend(fontsize=9)
    fig.tight_layout()
    p = os.path.join(OUT, 'fig2.png')
    fig.savefig(p, dpi=200)
    plt.close(fig)
    pad_to_aspect(p, 1.4686)


# ── 图5：三通道 RMSE 交叉验证（清洗后逐轴 B）─────────────────────────
def fig5():
    channels = ['Yaw\n(obs. model\nINCORRECT)', 'Pitch\n(obs. model\nCORRECT)',
                'Roll\n(obs. model\nCORRECT)']
    A = [13.1, 1.251, 2.014]
    B = [2.3, 0.790, 1.191]        # 清洗后逐轴 Allan 固定
    SH = [2.4, 0.698, 1.299]
    IAE = [2.3, 0.042, 0.037]
    x = np.arange(len(channels))
    w = 0.2
    fig, ax = plt.subplots(figsize=(9.2, 5.84))
    ax.bar(x - 1.5 * w, A, w, label='A: Empirical (R/Q=100)', color='#3498DB')
    ax.bar(x - 0.5 * w, B, w, label='B: Allan fixed (逐轴 R/Q)', color='#F39C12')
    ax.bar(x + 0.5 * w, SH, w, label='SH: Sage-Husa (unbounded)', color='#2ECC71')
    ax.bar(x + 1.5 * w, IAE, w, label='IAE: Innov-based (max=100)', color='#E74C3C')
    ax.set_yscale('log')
    ax.set_ylabel('RMSE vs Accelerometer Observation (deg)', fontsize=11)
    ax.set_title('Three-Channel Cross-Validation: Kalman Filter RMSE Comparison', fontsize=12)
    ax.set_xticks(x)
    ax.set_xticklabels(channels, fontsize=9)
    ax.legend(fontsize=8, ncol=2, loc='upper right')
    ax.grid(True, alpha=0.25, axis='y', which='both')
    for xi, vals in zip(x, zip(A, B, SH, IAE)):
        for off, v in zip([-1.5 * w, -0.5 * w, 0.5 * w, 1.5 * w], vals):
            ax.text(xi + off, v * 1.06, f'{v:g}', ha='center', va='bottom',
                    fontsize=8, rotation=90)
    fig.tight_layout()
    p = os.path.join(OUT, 'fig5.png')
    fig.savefig(p, dpi=200)
    plt.close(fig)
    pad_to_aspect(p, 1.5770)


# ── 图6：各方案 R/Q 比值（清洗后逐轴）──────────────────────────────
def fig6():
    labels = ['A: Empirical\n(default)', 'B: Allan\n(Pitch)', 'B: Allan\n(Roll)',
              'Allan β=10\n(Pitch)', 'Allan β=10\n(Roll)', 'Sage-Husa\n(Pitch)',
              'Sage-Husa\n(Roll)', 'Sage-Husa\n(Yaw)', 'IAE\n(Pitch)', 'IAE\n(Roll)']
    vals = [100.0, 4.34, 2.20, 4.34, 2.20, 3.6, 18.4, 9.0e-5, 2.1e-2, 1.8e-2]
    colors = ['#3498DB', '#F39C12', '#F39C12', '#8E44AD', '#8E44AD',
              '#2ECC71', '#2ECC71', '#2ECC71', '#E74C3C', '#E74C3C']
    fig, ax = plt.subplots(figsize=(11.1, 6.0))
    bars = ax.bar(range(len(vals)), vals, color=colors, alpha=0.9)
    ax.set_yscale('log')
    ax.axhline(4.34, color='#F39C12', ls='--', lw=1.2, alpha=0.7,
               label='Allan optimal R/Q (Pitch 4.34)')
    ax.axhline(2.20, color='#8E44AD', ls=':', lw=1.2, alpha=0.7,
               label='Allan optimal R/Q (Roll 2.20)')
    ax.set_ylabel('R/Q Ratio', fontsize=11)
    ax.set_title('R/Q Ratio Across Kalman Filter Configurations (All Three Channels)',
                 fontsize=12)
    ax.set_xticks(range(len(labels)))
    ax.set_xticklabels(labels, fontsize=7.5)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v * 1.18, f'{v:.3g}',
                ha='center', va='bottom', fontsize=7.5)
    ax.legend(fontsize=8, loc='upper right')
    ax.grid(True, alpha=0.25, axis='y', which='both')
    fig.tight_layout()
    p = os.path.join(OUT, 'fig6.png')
    fig.savefig(p, dpi=200)
    plt.close(fig)
    pad_to_aspect(p, 1.8530)


if __name__ == '__main__':
    print('图2 ...'); fig2()
    print('图6 ...'); fig6()
    print('图5 ...'); fig5()
    print(f'\n输出目录: {OUT}')
