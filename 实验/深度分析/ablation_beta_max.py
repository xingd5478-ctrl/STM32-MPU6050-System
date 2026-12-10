#!/usr/bin/env python3
"""
Parameter Ablation: β_max × N × M_thres Grid Sweep
====================================================
On real Pitch/Roll 10× repeated runs, sweep all 3 adaptive
parameters to prove β_max=10, N=10, M_thres=0.3 is a broad
robust optimum — not overfitting.

Outputs:
  1. RMSE(β_max, M_thres) heatmap at optimal N
  2. RMSE(β_max, N) heatmap at optimal M_thres
  3. Q trigger frequency histogram per condition
  4. LaTeX table for paper
"""

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
import os, glob

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

import os
_PROJECT = os.path.dirname(os.path.abspath(__file__))
while not os.path.exists(os.path.join(_PROJECT, ".git")):
    _PROJECT = os.path.dirname(_PROJECT)
PROJECT = _PROJECT
OUT = os.path.join(PROJECT, '论文', '深度分析', 'outputs')
os.makedirs(OUT, exist_ok=True)

ACCEL_SCALE = 16384.0
GYRO_SCALE = 131.0
DT = 0.01
ALLAN_R = 1.01e-4
ALLAN_Q = 1.11e-4

# Grid
BETA_MAX_VALS  = [1, 2, 3, 5, 7, 10, 15, 20, 30, 50, 100]
N_VALS         = [5, 10, 20, 50]
M_THRES_VALS   = [0.1, 0.2, 0.3, 0.5, 0.8, 1.0, 1.5, 2.0]


def load_raw_run(filepath):
    data = np.genfromtxt(filepath, delimiter=',', names=True,
                         deletechars='', encoding='utf-8')
    ax_g = data['ax'] / ACCEL_SCALE
    ay_g = data['ay'] / ACCEL_SCALE
    az_g = data['az'] / ACCEL_SCALE
    gx = data['gx'] / GYRO_SCALE
    gy = data['gy'] / GYRO_SCALE
    gz = data['gz'] / GYRO_SCALE
    pitch_acc = np.degrees(np.arctan2(-ax_g, np.sqrt(ay_g**2 + az_g**2)))
    roll_acc  = np.degrees(np.arctan2(ay_g, az_g))
    acc_mag   = np.sqrt(ax_g**2 + ay_g**2 + az_g**2)
    return {'pitch_acc': pitch_acc, 'roll_acc': roll_acc,
            'gx': gx, 'gy': gy, 'gz': gz, 'acc_mag': acc_mag}


def run_adaptive_kf(run, channel, beta_max, N, M_thres):
    acc = run[f'{channel}_acc']
    gyro = run['gy'] if channel == 'pitch' else run['gx']
    acc_mag = run['acc_mag']

    a, P = 0.0, 1.0
    R = ALLAN_R
    Q_base = ALLAN_Q
    n = len(acc)
    est = np.zeros(n)
    Q_vals = np.zeros(n)
    trigger_count = 0

    for i in range(n):
        if i == 0:
            a = acc[i]
        else:
            a += gyro[i] * DT
            # Sliding window acc_mag variance
            if i >= N:
                buf = acc_mag[i-N+1:i+1]
                acc_var = float(np.var(buf))
            else:
                acc_var = 0.0

            if acc_var > M_thres:
                gamma = 1.0 + (beta_max - 1.0) * min(
                    1.0, (acc_var - M_thres) / M_thres)
                trigger_count += 1
            else:
                gamma = 1.0

            Q = gamma * Q_base
            Q_vals[i] = gamma
            P += Q
            K = P / (P + R)
            a += K * (acc[i] - a)
            P *= (1.0 - K)
        est[i] = a

    rmse = np.sqrt(np.mean((est - acc)**2))
    trigger_pct = 100.0 * trigger_count / max(n, 1)
    return rmse, trigger_pct, Q_vals


def load_all_runs(channel):
    base = os.path.join(PROJECT, f'实验/实验数据/4/{channel}/repeated')
    files = sorted(glob.glob(os.path.join(base, 'run_*.csv')))
    runs = []
    for f in files:
        try:
            runs.append(load_raw_run(f))
        except Exception as e:
            print(f'  Skip {f}: {e}')
    return runs


def main():
    print('=' * 70)
    print('Ablation Study: β_max × N × M_thres Grid Sweep')
    print('=' * 70)

    # Load data
    pitch_runs = load_all_runs('pitch')
    roll_runs  = load_all_runs('roll')
    print(f'\nLoaded {len(pitch_runs)} pitch runs, {len(roll_runs)} roll runs')

    if not pitch_runs and not roll_runs:
        print('ERROR: No data. Aborting.')
        return

    # Sweep
    results = {}  # (beta_max, N, M_thres, channel) → (rmse_mean, rmse_std, trigger_pct)

    total = len(BETA_MAX_VALS) * len(N_VALS) * len(M_THRES_VALS) * 2
    cnt = 0
    for beta in BETA_MAX_VALS:
        for N in N_VALS:
            for M in M_THRES_VALS:
                for ch, runs in [('pitch', pitch_runs), ('roll', roll_runs)]:
                    if not runs:
                        continue
                    rmses, triggers = [], []
                    for run in runs:
                        rmse, trig, _ = run_adaptive_kf(run, ch, beta, N, M)
                        rmses.append(rmse)
                        triggers.append(trig)
                    results[(beta, N, M, ch)] = (
                        np.mean(rmses), np.std(rmses) / np.sqrt(len(rmses)),
                        np.mean(triggers)
                    )
                    cnt += 1
        print(f'  Progress: {cnt}/{total} ({100*cnt//total}%)')

    # ── Baseline: AllanFixed (beta_max=1, no adapt) ──
    for ch, runs in [('pitch', pitch_runs), ('roll', roll_runs)]:
        if not runs:
            continue
        rmses = []
        for run in runs:
            rmse, _, _ = run_adaptive_kf(run, ch, 1, 10, 0.3)
            rmses.append(rmse)
        results[(1, 10, 0.3, ch)] = (np.mean(rmses),
            np.std(rmses)/np.sqrt(len(rmses)), 0.0)

    # ── Find optimum and robust region ──
    print('\n--- Optimal Parameters ---')
    for ch in ['pitch', 'roll']:
        ch_keys = [(b,n,m) for b in BETA_MAX_VALS
                   for n in N_VALS for m in M_THRES_VALS]
        best = min(ch_keys, key=lambda k: results[(k[0],k[1],k[2],ch)][0])
        base_rmse = results[(1, 10, 0.3, ch)][0]
        best_rmse = results[(best[0], best[1], best[2], ch)][0]
        chosen_rmse = results[(10, 10, 0.3, ch)][0]
        print(f'  {ch}: best β_max={best[0]}, N={best[1]}, M_thres={best[2]:.1f}  '
              f'RMSE={best_rmse:.4f}°')
        print(f'       chosen (10,10,0.3): RMSE={chosen_rmse:.4f}° '
              f'({(chosen_rmse/best_rmse-1)*100:+.1f}% vs optimum)')
        print(f'       AllanFixed baseline: RMSE={base_rmse:.4f}°')

    # ============================================================
    # FIGURE 1: RMSE Heatmaps (β_max × M_thres at optimal N)
    # ============================================================
    fig, axes = plt.subplots(2, 3, figsize=(20, 12))

    for row, (ch, runs) in enumerate([('pitch', pitch_runs), ('roll', roll_runs)]):
        if not runs:
            continue

        # Find optimal N for this channel
        best_for_ch = {}
        for N in N_VALS:
            for beta in BETA_MAX_VALS:
                for M in M_THRES_VALS:
                    key = (beta, N, M, ch)
                    if key in results:
                        best_for_ch[key] = results[key][0]
        overall_best = min(best_for_ch, key=best_for_ch.get)
        best_N = overall_best[1]

        # Panel 1: RMSE(β_max, M_thres) at best N
        ax = axes[row, 0]
        z = np.zeros((len(M_THRES_VALS), len(BETA_MAX_VALS)))
        for j, M in enumerate(M_THRES_VALS):
            for i, beta in enumerate(BETA_MAX_VALS):
                key = (beta, best_N, M, ch)
                if key in results:
                    z[j, i] = results[key][0]
                else:
                    z[j, i] = np.nan

        im = ax.pcolormesh(BETA_MAX_VALS, M_THRES_VALS, z,
                           cmap='RdYlGn_r', shading='auto')
        ax.axvline(10, color='#3498DB', ls='--', lw=2, alpha=0.7,
                   label='Chosen β_max=10')
        ax.axhline(0.3, color='#E74C3C', ls='--', lw=2, alpha=0.7,
                   label='Chosen M_thres=0.3')
        # Mark optimum
        ch_keys = [(b, best_N, m) for b in BETA_MAX_VALS for m in M_THRES_VALS]
        opt = min(ch_keys, key=lambda k: results[(k[0],k[1],k[2],ch)][0])
        ax.scatter(opt[0], opt[2], marker='*', s=200, color='black',
                   zorder=10, edgecolors='white', linewidths=1)
        ax.set_xscale('log')
        ax.set_xlabel('β_max')
        ax.set_ylabel('M_thres (g²)')
        ax.set_title(f'{ch.upper()} RMSE vs β_max & M_thres\n(N={best_N}, {len(runs)} runs per point)')
        ax.legend(fontsize=7, loc='upper left')
        plt.colorbar(im, ax=ax, label='RMSE (°)', shrink=0.8)

        # Panel 2: RMSE(β_max, N) at optimal M_thres
        ax = axes[row, 1]
        best_M = opt[2]
        z2 = np.zeros((len(N_VALS), len(BETA_MAX_VALS)))
        for j, N in enumerate(N_VALS):
            for i, beta in enumerate(BETA_MAX_VALS):
                key = (beta, N, best_M, ch)
                if key in results:
                    z2[j, i] = results[key][0]
                else:
                    z2[j, i] = np.nan

        im2 = ax.pcolormesh(BETA_MAX_VALS, N_VALS, z2,
                            cmap='RdYlGn_r', shading='auto')
        ax.axvline(10, color='#3498DB', ls='--', lw=2, alpha=0.7,
                   label='Chosen β_max=10')
        ax.axhline(10, color='#2ECC71', ls='--', lw=2, alpha=0.7,
                   label='Chosen N=10')
        opt_n = min(ch_keys, key=lambda k: results[(k[0],k[1],k[2],ch)][0])
        ax.scatter(opt_n[0], opt_n[1], marker='*', s=200, color='black',
                   zorder=10, edgecolors='white', linewidths=1)
        ax.set_xscale('log')
        ax.set_xlabel('β_max')
        ax.set_ylabel('Window size N')
        ax.set_title(f'{ch.upper()} RMSE vs β_max & N\n(M_thres={best_M:.1f}, {len(runs)} runs per point)')
        ax.legend(fontsize=7, loc='upper left')
        plt.colorbar(im2, ax=ax, label='RMSE (°)', shrink=0.8)

        # Panel 3: RMSE degradation within ±30% of chosen params
        ax = axes[row, 2]
        chosen_key = (10, 10, 0.3, ch)
        chosen_rmse_val = results[chosen_key][0] if chosen_key in results else None
        if chosen_rmse_val is None:
            chosen_rmse_val = results.get((10, 10, 0.2, ch), [np.nan])[0]

        # RMSE ratios for all parameter combos relative to chosen
        ratios = []
        labels = []
        for beta in [5, 10, 15, 20, 50]:
            for N in [5, 10, 20, 50]:
                for M in [0.1, 0.3, 0.5, 1.0]:
                    key = (beta, N, M, ch)
                    if key in results and results[key][0] > 0.001:
                        ratio = results[key][0] / results[(1, 10, 0.3, ch)][0]
                        ratios.append(ratio)
                        labels.append(f'β={beta},N={N},M={M}')

        sorted_idx = np.argsort(ratios)
        ratios_sorted = [ratios[i] for i in sorted_idx]
        labels_sorted = [labels[i] for i in sorted_idx]
        colors = ['#27AE60' if r < 1.05 else '#F39C12' if r < 1.15
                  else '#E74C3C' for r in ratios_sorted]
        y = range(len(ratios_sorted))
        ax.barh(y, ratios_sorted, color=colors, alpha=0.8, height=0.8)
        ax.axvline(1.0, color='gray', ls='-', alpha=0.5, lw=1)
        ax.axvline(1.05, color='#27AE60', ls=':', alpha=0.5)
        ax.set_xlabel('RMSE Ratio (vs AllanFixed baseline)')
        ax.set_yticks(y)
        ax.set_yticklabels(labels_sorted, fontsize=5.5)
        ax.set_title(f'{ch.upper()} RMSE Ratio: All Combos\n(<1.05 = robust green)')
        ax.grid(True, alpha=0.2, axis='x')

    plt.suptitle('Parameter Ablation: β_max × N × M_thres Grid Sweep on Real Pitch/Roll Data\n'
                 f'10 repeated runs per channel · Chosen params (β=10, N=10, M=0.3) marked',
                 fontsize=13, fontweight='bold')
    plt.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(os.path.join(OUT, 'ablation_heatmap.pdf'), dpi=200, bbox_inches='tight')
    fig.savefig(os.path.join(OUT, 'ablation_heatmap.png'), dpi=200, bbox_inches='tight')
    plt.close()
    print(f'\nSaved: ablation_heatmap.pdf/png')

    # ============================================================
    # FIGURE 2: Q Trigger Statistics per Condition
    # ============================================================
    fig2, axes2 = plt.subplots(1, 2, figsize=(16, 5.5))

    for idx, (ch, runs) in enumerate([('pitch', pitch_runs), ('roll', roll_runs)]):
        ax = axes2[idx]
        if not runs:
            continue

        # Use a representative run
        run = runs[len(runs)//2]

        # Static (no motion) → should trigger 0%
        _, _, Q_static = run_adaptive_kf(run, ch, 10, 10, 0.3)

        # Compute trigger% for all β_max at fixed N=10, M=0.3
        betas_show = [1, 3, 5, 10, 20, 50, 100]
        trigger_data = {}
        for beta in betas_show:
            _, trig, _ = run_adaptive_kf(run, ch, beta, 10, 0.3)
            trigger_data[beta] = trig

        bars = ax.bar(range(len(betas_show)),
                      [trigger_data[b] for b in betas_show],
                      color=plt.cm.RdYlGn([min(1.0, t/30.0) for t in
                                           [trigger_data[b] for b in betas_show]]),
                      alpha=0.85, edgecolor='gray')
        for bar, beta in zip(bars, betas_show):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + 0.3,
                    f'{trigger_data[beta]:.1f}%', ha='center', fontsize=7)

        ax.set_xticks(range(len(betas_show)))
        ax.set_xticklabels([f'β={b}' for b in betas_show])
        ax.set_xlabel('β_max')
        ax.set_ylabel('Q Trigger % (N=10, M_thres=0.3)')
        ax.set_title(f'{ch.upper()}: Q Amplification Frequency')
        ax.grid(True, alpha=0.25, axis='y')

    plt.suptitle('Adaptive Q Trigger Statistics: How Often Does Q Get Amplified?\n'
                 'Reasonable trigger rate = 3~10% for real robot data',
                 fontsize=12, fontweight='bold')
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    fig2.savefig(os.path.join(OUT, 'ablation_trigger.pdf'), dpi=200, bbox_inches='tight')
    fig2.savefig(os.path.join(OUT, 'ablation_trigger.png'), dpi=200, bbox_inches='tight')
    plt.close()
    print('Saved: ablation_trigger.pdf/png')

    # ============================================================
    # LaTeX Table
    # ============================================================
    print('\n% === LaTeX Ablation Table ===')
    print(r'\begin{table}[htbp]')
    print(r'\centering')
    print(r'\caption{Parameter ablation: RMSE sensitivity to $\beta_{\max}$, $N$, and $M_{\mathrm{thres}}$}')
    print(r'\label{tab:ablation}')
    print(r'\small')
    print(r'\begin{tabular}{ccccc}')
    print(r'\toprule')
    print(r'$\beta_{\max}$ & $N$ & $M_{\mathrm{thres}}$ & Pitch RMSE ($^\circ$) & Roll RMSE ($^\circ$) \\')
    print(r'\midrule')

    configs = [
        (1, 10, 0.3, 'AllanFixed baseline'),
        (5, 10, 0.3, 'Conservative adaptive'),
        (10, 10, 0.3, 'Chosen (this work)'),
        (20, 10, 0.3, 'Moderate adaptive'),
        (50, 10, 0.3, 'Aggressive adaptive'),
        (100, 10, 0.3, 'IAE-level adaptive'),
        (10, 5, 0.3, 'Shorter window'),
        (10, 20, 0.3, 'Longer window'),
        (10, 10, 0.1, 'Lower threshold'),
        (10, 10, 0.5, 'Higher threshold'),
    ]
    for beta, N, M, label in configs:
        p_val = results.get((beta, N, M, 'pitch'), (np.nan, 0, 0))[0]
        r_val = results.get((beta, N, M, 'roll'), (np.nan, 0, 0))[0]
        print(f'  ${beta}$ & ${N}$ & ${M:.1f}$ & '
              f'${p_val:.4f}$ & ${r_val:.4f}$ \\\\  % {label}')

    print(r'\bottomrule')
    print(r'\end{tabular}')
    print(r'\end{table}')

    print('\nDone. ablation_beta_max')


if __name__ == '__main__':
    main()
