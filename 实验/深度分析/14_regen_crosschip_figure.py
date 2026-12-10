#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
重出 §4.8 三芯片交叉验证图 (2026-10-06)。

问题: 正文 §4.8 引用的 cross_sensor_generalization.pdf 实为第5章的合成两传感器
(MPU6050 vs ADIS16488) 研究, 与本节"三芯片交叉验证"内容不符; 仓库里唯一的候选
multi_sensor_validation.pdf (孤儿图, 无引用) 由 6_multi_sensor_validation.py 生成,
其 Allan 拟合(重叠 Allan + 宽松 clamp)与本仓库权威脚本 cross_chip_validate.py
(非重叠 dyadic Allan + 三项模型拟合)不一致, 得到 R/Q≈6, 与正文表
(R/Q=365.9/379.9/1642.4, CoV=92.1%) 矛盾。

本脚本采用与 cross_chip_validate.py 完全相同的方法从同一批 30 min 三芯片 CSV
重出该图, 使图与表一致。数据源: 实验/实验数据/multi_sensor/unit_{1,2,3}_static.csv

用法:
    cd 实验/深度分析
    PYTHONIOENCODING=utf-8 python 14_regen_crosschip_figure.py
"""

import os
import numpy as np
from scipy import optimize
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

FS = 100.0
GYRO_SCALE = 131.0
HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_DIR = os.path.join(PROJ, '实验', '实验数据', 'multi_sensor')
FIG_DIR = os.path.join(PROJ, '论文', 'figures')

UNITS = {
    1: {'label': 'Chip 1', 'color': '#E74C3C'},
    2: {'label': 'Chip 2', 'color': '#3498DB'},
    3: {'label': 'Chip 3', 'color': '#2ECC71'},
}


def compute_allan(signal, fs=FS):
    """非重叠 dyadic Allan 标准差 (与 cross_chip_validate.py 一致)。"""
    x = np.asarray(signal).ravel()
    n = len(x)
    max_pow = int(np.floor(np.log2(n))) - 1
    taus, sigmas = [], []
    for p in range(1, max_pow + 1):
        m = 2 ** p
        n_clusters = n // m
        if n_clusters < 2:
            break
        means = x[:n_clusters * m].reshape(n_clusters, m).mean(axis=1)
        avar = 0.5 * np.mean(np.diff(means) ** 2)
        taus.append(m / fs)
        sigmas.append(np.sqrt(avar))
    tau, sigma = np.array(taus), np.array(sigmas)
    valid = np.isfinite(tau) & np.isfinite(sigma) & (sigma > 1e-16)
    return tau[valid], sigma[valid]


def fit_allan(tau, sigma):
    """三项 Allan 模型拟合, 返回 ARW/BI/RRW (与 cross_chip_validate.py 一致)。"""
    def model(t, N, B, K):
        return np.sqrt(N**2 / t + B**2 + K**2 * t / 3.0)

    log_tau, log_sig = np.log10(tau + 1e-16), np.log10(sigma + 1e-16)
    short_mask = tau < np.median(tau) * 0.3
    N0 = 0.05
    if short_mask.sum() >= 3:
        p_short = np.polyfit(log_tau[short_mask], log_sig[short_mask], 1)
        N0 = np.clip(10.0 ** (p_short[1] + 0.5 * np.mean(log_tau[short_mask])), 0.001, 2.0)
    B0 = np.clip(np.min(sigma) * 0.664, 1e-8, 0.1)
    long_mask = tau > np.median(tau) * 3.0
    K0 = 0.01
    if long_mask.sum() >= 3:
        K0 = np.clip(10.0 ** (log_sig[long_mask][-1] - 0.5 * log_tau[long_mask][-1]) * np.sqrt(3.0),
                     0.0001, 2.0)
    popt, _ = optimize.curve_fit(model, tau, sigma, p0=[N0, B0, K0],
                                 bounds=([1e-6, 0, 1e-6], [10, 1, 10]), maxfev=20000)
    N, B, K = popt
    sigma_fit = model(tau, N, B, K)
    r2 = 1.0 - np.sum((sigma - sigma_fit)**2) / np.sum((sigma - np.mean(sigma))**2)
    R, Q = N**2 / FS, K**2 / FS
    return {'tau': tau, 'sigma': sigma, 'N': N, 'B': B, 'K': K,
            'ARW': N * 60, 'BI': B, 'RRW': K * 60, 'R': R, 'Q': Q,
            'RQ': R / Q if Q > 1e-20 else float('inf'), 'r2': r2}


def load_unit(uid):
    fname = os.path.join(DATA_DIR, f'unit_{uid}_static.csv')
    data = np.genfromtxt(fname, delimiter=',', names=True, deletechars='', encoding='utf-8')
    gz = data['gz_raw'] / GYRO_SCALE
    gz = gz[np.isfinite(gz)]
    gz = gz - np.mean(gz)
    return gz


def main():
    res = {}
    for uid in UNITS:
        gz = load_unit(uid)
        tau, sigma = compute_allan(gz)
        res[uid] = fit_allan(tau, sigma)
        print(f"Chip {uid}: {len(gz)} frames  ARW={res[uid]['ARW']:.3f}  "
              f"RRW={res[uid]['RRW']:.3f}  R/Q={res[uid]['RQ']:.1f}  R2={res[uid]['r2']:.3f}")

    rqs = np.array([res[u]['RQ'] for u in UNITS])
    cov = rqs.std(ddof=1) / rqs.mean() * 100
    print(f"R/Q CoV = {cov:.1f}%")

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    fig.suptitle('Three-Chip MPU6050 Cross-Validation (Z-axis gyro, 30 min)',
                 fontsize=13, fontweight='bold')

    # Panel A: Allan deviation curves
    ax = axes[0]
    for uid in UNITS:
        r = res[uid]
        ax.loglog(r['tau'], r['sigma'], color=UNITS[uid]['color'], lw=1.6,
                  label=f"{UNITS[uid]['label']}  (ARW={r['ARW']:.3f})")
    t0 = res[1]['tau']
    a0 = np.interp(1.0, t0, res[1]['sigma'])
    tt = np.array([t0.min(), t0.max()])
    ax.loglog(tt, a0 * tt ** -0.5, 'k--', lw=0.8, alpha=0.5)
    ax.text(0.02, a0 * 0.02 ** -0.5 * 1.5, r'$-1/2$ (ARW)', fontsize=8, alpha=0.7)
    ax.set_xlabel(r'$\tau$ (s)', fontsize=10)
    ax.set_ylabel(r'Allan $\sigma(\tau)$  ($^{\circ}$/s)', fontsize=10)
    ax.set_title('(a) Allan Deviation', fontsize=11)
    ax.legend(fontsize=8)
    ax.grid(True, which='both', alpha=0.25)

    # Panel B: noise coefficients
    ax = axes[1]
    x = np.arange(len(UNITS))
    w = 0.35
    arw = [res[u]['ARW'] for u in UNITS]
    rrw = [res[u]['RRW'] for u in UNITS]
    ax.bar(x - w / 2, arw, w, label='ARW ($^{\\circ}/\\sqrt{h}$)', color='#3498DB')
    ax.bar(x + w / 2, rrw, w, label='RRW ($(^{\\circ}/s)/\\sqrt{h}$)', color='#E67E22')
    for xi, (a, k) in enumerate(zip(arw, rrw)):
        ax.text(xi - w / 2, a * 1.03, f'{a:.3f}', ha='center', va='bottom', fontsize=8)
        ax.text(xi + w / 2, k * 1.03, f'{k:.3f}', ha='center', va='bottom', fontsize=8)
    ax.set_xticks(x)
    ax.set_xticklabels([UNITS[u]['label'] for u in UNITS], fontsize=9)
    ax.set_ylabel('Noise coefficient', fontsize=10)
    ax.set_title(f'(b) Noise Coefficients  (ARW CoV={np.std(arw, ddof=1)/np.mean(arw)*100:.1f}%)',
                 fontsize=11)
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.25, axis='y')

    # Panel C: R/Q with robust band
    ax = axes[2]
    mean_rq = rqs.mean()
    bars = ax.bar(x, rqs, 0.55,
                  color=[UNITS[u]['color'] for u in UNITS], alpha=0.9)
    ax.axhspan(mean_rq * 0.7, mean_rq * 1.3, color='gray', alpha=0.18,
               label='$\\pm$30%% robust band (mean %.0f)' % mean_rq)
    ax.axhline(mean_rq, color='k', ls='--', lw=1.0, alpha=0.6)
    for b, v in zip(bars, rqs):
        ax.text(b.get_x() + b.get_width() / 2, v * 1.05, f'{v:.1f}',
                ha='center', va='bottom', fontsize=9)
    ax.set_yscale('log')
    ax.set_xticks(x)
    ax.set_xticklabels([UNITS[u]['label'] for u in UNITS], fontsize=9)
    ax.set_ylabel('$R/Q$ ratio', fontsize=10)
    ax.set_title(f'(c) $R/Q$ Spread  (CoV={cov:.1f}%  $\\Rightarrow$ per-device calibration)',
                 fontsize=11)
    ax.legend(fontsize=8, loc='upper left')
    ax.grid(True, which='both', alpha=0.25, axis='y')

    fig.tight_layout(rect=[0, 0, 1, 0.95])
    for ext in ('pdf', 'png'):
        out = os.path.join(FIG_DIR, f'multi_sensor_validation.{ext}')
        fig.savefig(out, dpi=200, bbox_inches='tight')
        print(f'Saved: {out}')
    plt.close(fig)


if __name__ == '__main__':
    main()
