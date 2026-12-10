#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""清洗口径下的贝叶斯优化超参数标定 (GP 代理 + EI 采集)。

动机: 备用页 1 右侧卡片引用的 BO 结果 (beta*=200, M*=0.05, 0.670->0.570, 14.9%)
来自清洗前的旧口径 (Z 轴池化 R/Q=0.91), 与同页消融热力图 (清洗后逐轴 R/Q)
不同尺度, 图文口径冲突。本脚本用与 ablation_beta_max.py 完全相同的
KF 与数据 (实验四 pitch/roll repeated), 仅把 R/Q 换成清洗后逐轴标定值
(Pitch=GY: 2.857e-7/6.577e-8, Roll=GX: 3.511e-7/1.597e-7), 重跑 BO。

搜索空间与卡片一致: beta_max in [2, 200], M_thres in [0.05, 2.0], 50 轮评估。
目标: 两通道 RMSE 均值 (越小越好); 基线 = AllanFixed (beta_max=1, 无自适应)。

用法:
    cd 实验/深度分析
    PYTHONIOENCODING=utf-8 python 15_bayesian_opt_clean.py
"""

import os
import json
import importlib.util
import numpy as np
from scipy.stats import norm
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import Matern, WhiteKernel, ConstantKernel

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.abspath(os.path.join(HERE, '..', '..'))
DATA_OUT = os.path.join(PROJECT, '实验', '实验数据', 'bayesian_opt_clean_results.json')
FIG_OUT = os.path.join(PROJECT, '论文', '深度分析', 'outputs', 'bo_convergence_clean.png')

# 清洗后逐轴 Allan 标定 (与 12_apply_thesis_sync.py 的定稿表一致)
RQ = {'pitch': (2.857e-7, 6.577e-8), 'roll': (3.511e-7, 1.597e-7)}
N_FIXED = 10
SEED = 42
N_INIT = 10
N_ITER = 40          # 合计 50 轮评估
BETA_RANGE = (2.0, 200.0)
M_RANGE = (0.05, 2.0)


def _load_module():
    path = os.path.join(HERE, 'ablation_beta_max.py')
    spec = importlib.util.spec_from_file_location('ablation_mod', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A = _load_module()
RUNS = {ch: A.load_all_runs(ch) for ch in ('pitch', 'roll')}


def channel_rmse(ch, beta_max, M_thres):
    """单通道在给定超参下的平均 RMSE (跨 10 次重复)。"""
    R, Q = RQ[ch]
    A.ALLAN_R, A.ALLAN_Q = R, Q          # run_adaptive_kf 内部读取模块级常量
    vals = [A.run_adaptive_kf(r, ch, beta_max, N_FIXED, M_thres)[0]
            for r in RUNS[ch]]
    return float(np.mean(vals))


_cache = {}


def objective_log(x):
    """x = [log10(beta_max), log10(M_thres)] -> 两通道 RMSE 均值。"""
    key = (round(x[0], 6), round(x[1], 6))
    if key in _cache:
        return _cache[key]
    beta_max = float(np.clip(10.0 ** x[0], *BETA_RANGE))
    M_thres = float(np.clip(10.0 ** x[1], *M_RANGE))
    vals = [channel_rmse(ch, beta_max, M_thres) for ch in ('pitch', 'roll')]
    y = float(np.mean(vals))
    _cache[key] = y
    return y


def expected_improvement(X, gp, y_best, xi=0.01):
    mu, sigma = gp.predict(X, return_std=True)
    sigma = np.maximum(sigma, 1e-9)
    imp = y_best - mu - xi
    z = imp / sigma
    return imp * norm.cdf(z) + sigma * norm.pdf(z)


def main():
    rng = np.random.default_rng(SEED)
    lo = np.array([np.log10(BETA_RANGE[0]), np.log10(M_RANGE[0])])
    hi = np.array([np.log10(BETA_RANGE[1]), np.log10(M_RANGE[1])])

    X = lo + (hi - lo) * rng.random((N_INIT, 2))
    y = np.array([objective_log(x) for x in X])

    kernel = (ConstantKernel(1.0, (1e-3, 1e3))
              * Matern(length_scale=[0.5, 0.5], nu=2.5)
              + WhiteKernel(1e-4, (1e-8, 1e-1)))
    best_trace = []
    for it in range(N_ITER):
        gp = GaussianProcessRegressor(kernel=kernel, normalize_y=True,
                                      n_restarts_optimizer=4, random_state=SEED)
        gp.fit(X, y)
        cand = lo + (hi - lo) * rng.random((2048, 2))
        ei = expected_improvement(cand, gp, y.min())
        x_next = cand[int(np.argmax(ei))]
        y_next = objective_log(x_next)
        X = np.vstack([X, x_next])
        y = np.append(y, y_next)
        best_trace.append(float(y.min()))
        print('  iter %2d/%d  EI 选点 beta=%6.1f M=%.3f -> RMSE=%.4f  '
              '(best %.4f)' % (it + 1, N_ITER,
                               10 ** x_next[0], 10 ** x_next[1], y_next, y.min()))

    i_best = int(np.argmin(y))
    beta_opt = float(np.clip(10 ** X[i_best][0], *BETA_RANGE))
    M_opt = float(np.clip(10 ** X[i_best][1], *M_RANGE))
    best_rmse = float(y[i_best])

    pitch_opt = channel_rmse('pitch', beta_opt, M_opt)
    roll_opt = channel_rmse('roll', beta_opt, M_opt)
    base_pitch = channel_rmse('pitch', 1.0, 0.3)
    base_roll = channel_rmse('roll', 1.0, 0.3)
    baseline_rmse = float(np.mean([base_pitch, base_roll]))
    improvement = (baseline_rmse - best_rmse) / baseline_rmse * 100.0

    res = {
        'rq_used': {k: list(v) for k, v in RQ.items()},
        'search_space': {'beta_max': list(BETA_RANGE), 'M_thres': list(M_RANGE),
                         'N_fixed': N_FIXED, 'n_calls': N_INIT + N_ITER},
        'beta_max_opt': beta_opt,
        'motion_threshold_opt': M_opt,
        'best_rmse': best_rmse,
        'baseline_rmse': baseline_rmse,
        'improvement_pct': improvement,
        'pitch_rmse_mean': pitch_opt,
        'roll_rmse_mean': roll_opt,
        'baseline_pitch_rmse': base_pitch,
        'baseline_roll_rmse': base_roll,
        'n_calls': N_INIT + N_ITER,
        'best_so_far': best_trace,
        'all_y': [float(v) for v in y],
        'all_x_beta': [float(10 ** v) for v in X[:, 0]],
        'all_x_m': [float(10 ** v) for v in X[:, 1]],
    }

    os.makedirs(os.path.dirname(DATA_OUT), exist_ok=True)
    with open(DATA_OUT, 'w', encoding='utf-8') as f:
        json.dump(res, f, ensure_ascii=False, indent=2)

    print('\n--- Optimal (cleaned R/Q) ---')
    print('  beta_max* = %.1f   M_thres* = %.3f' % (beta_opt, M_opt))
    print('  best RMSE  = %.4f deg  (pitch %.4f / roll %.4f)'
          % (best_rmse, pitch_opt, roll_opt))
    print('  baseline   = %.4f deg  (pitch %.4f / roll %.4f)'
          % (baseline_rmse, base_pitch, base_roll))
    print('  improvement= %.2f%%' % improvement)
    print('  saved ->', DATA_OUT)

    # 收敛曲线 (可选产物, 供后续换图用)
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False
        fig, ax = plt.subplots(figsize=(7.2, 4.2))
        ax.plot(np.arange(1, len(best_trace) + 1), best_trace, '-o', ms=3,
                color='#2E86DE')
        ax.axhline(baseline_rmse, color='#E74C3C', ls='--', lw=1.2,
                   label='AllanFixed baseline %.3f°' % baseline_rmse)
        ax.set_xlabel('BO evaluation (after init design)')
        ax.set_ylabel('Best mean RMSE (°)')
        ax.set_title('Bayesian Optimization (GP+EI) — cleaned per-axis R/Q')
        ax.legend()
        ax.grid(alpha=0.25)
        os.makedirs(os.path.dirname(FIG_OUT), exist_ok=True)
        fig.tight_layout()
        fig.savefig(FIG_OUT, dpi=200)
        print('  saved ->', FIG_OUT)
    except Exception as e:
        print('  (convergence figure skipped:', e, ')')


if __name__ == '__main__':
    main()
