#!/usr/bin/env python3
"""
Multi-objective Bayesian Optimization for Pareto front of beta_max.

Two objectives:
  1. Clean RMSE: average RMSE on original (clean) Pitch/Roll data
  2. Contaminated RMSE: average RMSE on artificially contaminated data
     (Gaussian noise added to accelerometer observations to simulate
      motion-induced contamination, as observed in Experiment 3)

This reveals the fundamental trade-off:
  - High beta_max → lower clean RMSE but higher contaminated RMSE
  - Low beta_max → higher clean RMSE but lower contaminated RMSE

The Pareto front quantifies the "RMSE optimality vs robustness" trade-off.
"""

import numpy as np
from pathlib import Path
import sys
import json
import warnings
warnings.filterwarnings('ignore')

from skopt import gp_minimize
from skopt.space import Real
from skopt.utils import use_named_args

ACCEL_LSB_PER_G = 16384.0
GYRO_LSB_PER_DPS = 131.0
FS = 100.0
DT = 1.0 / FS
R_OPT = 1.01e-4
Q_OPT = 1.11e-4
SPACE = [Real(2.0, 200.0, name='beta_max')]

# Contamination: add Gaussian noise to acc_angle (simulates motion disturbance)
CONTAMINATION_STD = 5.0  # degrees


def compute_pitch_acc(ax_raw, ay_raw, az_raw):
    ax_g = ax_raw / ACCEL_LSB_PER_G
    ay_g = ay_raw / ACCEL_LSB_PER_G
    az_g = az_raw / ACCEL_LSB_PER_G
    return np.arctan2(-ax_g, np.sqrt(ay_g**2 + az_g**2)) * 180.0 / np.pi


def compute_roll_acc(ax_raw, ay_raw, az_raw):
    ax_g = ax_raw / ACCEL_LSB_PER_G
    ay_g = ay_raw / ACCEL_LSB_PER_G
    az_g = az_raw / ACCEL_LSB_PER_G
    return np.arctan2(ay_g, az_g) * 180.0 / np.pi


def acc_magnitude(ax_raw, ay_raw, az_raw):
    ax_g = ax_raw / ACCEL_LSB_PER_G
    ay_g = ay_raw / ACCEL_LSB_PER_G
    az_g = az_raw / ACCEL_LSB_PER_G
    return np.sqrt(ax_g**2 + ay_g**2 + az_g**2)


def run_adaptive_kf(gyro_dps, acc_angle, acc_mag, beta_max):
    """Same as paper's Allan adaptive KF."""
    N = len(gyro_dps)
    x = 0.0
    P = 0.1
    est = np.zeros(N)
    for k in range(N):
        if k >= 10:
            acc_var = np.var(acc_mag[k-9:k+1])
            if acc_var > 0.3:
                ratio = min(1.0, (acc_var - 0.3) / 0.3)
                Q_k = Q_OPT * (1.0 + (beta_max - 1.0) * ratio)
            else:
                Q_k = Q_OPT
        else:
            Q_k = Q_OPT
        x_pred = x + gyro_dps[k] * DT
        P_pred = P + Q_k
        nu = acc_angle[k] - x_pred
        if nu > 180.0: nu -= 360.0
        elif nu < -180.0: nu += 360.0
        K = P_pred / (P_pred + R_OPT)
        x = x_pred + K * nu
        if x > 180.0: x -= 360.0
        elif x < -180.0: x += 360.0
        P = (1.0 - K) * P_pred
        est[k] = x
    return est


def load_raw_csv(filepath):
    data = np.loadtxt(filepath, delimiter=',', skiprows=1)
    if data.ndim == 1:
        data = data.reshape(1, -1)
    return {
        'ax': data[:, 0], 'ay': data[:, 1], 'az': data[:, 2],
        'gx': data[:, 3], 'gy': data[:, 4], 'gz': data[:, 5],
    }


def collect_runs():
    base = Path(__file__).parent / 'data' / '4'
    runs = []
    for channel, data_dir, gyro_axis, acc_fn in [
        ('pitch', base / 'pitch' / 'repeated', 'gy', compute_pitch_acc),
        ('roll',  base / 'roll'  / 'repeated', 'gx', compute_roll_acc),
    ]:
        for run_id in range(1, 11):
            csv_path = data_dir / f'run_{run_id:02d}.csv'
            raw = load_raw_csv(csv_path)
            if len(raw['ax']) < 50:
                continue
            runs.append({
                'gyro_dps': raw[gyro_axis] / GYRO_LSB_PER_DPS,
                'acc_angle': acc_fn(raw['ax'], raw['ay'], raw['az']),
                'acc_mag': acc_magnitude(raw['ax'], raw['ay'], raw['az']),
            })
    return runs


def main():
    print("=" * 70)
    print("Multi-Objective Pareto Analysis of beta_max")
    print("=" * 70)

    runs = collect_runs()
    print(f"\n[1/3] Loaded {len(runs)} runs")

    # Generate contaminated versions
    rng = np.random.RandomState(42)
    runs_contaminated = []
    for r in runs:
        rc = r.copy()
        noise = rng.randn(len(r['acc_angle'])) * CONTAMINATION_STD
        rc['acc_angle'] = r['acc_angle'] + noise
        runs_contaminated.append(rc)
    print(f"  Generated {len(runs_contaminated)} contaminated runs "
          f"(additive Gaussian noise, sigma={CONTAMINATION_STD} deg)")

    # --- Evaluate Pareto front by sweeping beta_max ---
    print(f"\n[2/3] Sweeping beta_max from 2 to 200...")
    betas = np.unique(np.round(np.logspace(np.log10(2), np.log10(200), 30))).astype(int)

    pareto_clean = []
    pareto_contaminated = []

    for beta in betas:
        rmse_clean_all = []
        rmse_cont_all = []
        for r, rc in zip(runs, runs_contaminated):
            est_c = run_adaptive_kf(r['gyro_dps'], r['acc_angle'], r['acc_mag'], beta)
            est_d = run_adaptive_kf(rc['gyro_dps'], rc['acc_angle'], rc['acc_mag'], beta)
            rmse_clean_all.append(np.sqrt(np.mean((est_c - r['acc_angle'])**2)))
            rmse_cont_all.append(np.sqrt(np.mean((est_d - rc['acc_angle'])**2)))
        pareto_clean.append(np.mean(rmse_clean_all))
        pareto_contaminated.append(np.mean(rmse_cont_all))

    # Find Pareto-optimal points (non-dominated)
    print(f"\n[3/3] Identifying Pareto-optimal beta_max values...")
    pareto_front = []
    for i, beta in enumerate(betas):
        dominated = False
        for j in range(len(betas)):
            if (pareto_clean[j] <= pareto_clean[i] and
                pareto_contaminated[j] <= pareto_contaminated[i] and
                (pareto_clean[j] < pareto_clean[i] or
                 pareto_contaminated[j] < pareto_contaminated[i])):
                dominated = True
                break
        if not dominated:
            pareto_front.append({
                'beta_max': int(beta),
                'clean_rmse': float(pareto_clean[i]),
                'contaminated_rmse': float(pareto_contaminated[i]),
            })

    # Print results
    print(f"\n{'='*70}")
    print(f"PARETO FRONT ({len(pareto_front)} non-dominated points)")
    print(f"{'='*70}")
    print(f"{'beta_max':<12} {'Clean RMSE':>14} {'Contam RMSE':>14} {'Contam/Clean':>14}")
    print("-" * 56)
    for pt in pareto_front:
        ratio = pt['contaminated_rmse'] / pt['clean_rmse']
        print(f"  {pt['beta_max']:<10} {pt['clean_rmse']:12.4f}   {pt['contaminated_rmse']:12.4f}   {ratio:12.2f}x")

    # Reference: manual selection (beta=10)
    ri10 = betas.tolist().index(10) if 10 in betas else None
    if ri10 is not None:
        print(f"\n  Manual selection (beta_max=10):")
        print(f"    Clean RMSE = {pareto_clean[ri10]:.4f} deg")
        print(f"    Contam RMSE = {pareto_contaminated[ri10]:.4f} deg")

    # Best for contaminated scenario
    best_contam_idx = np.argmin(pareto_contaminated)
    print(f"\n  Best for contaminated (beta_max={betas[best_contam_idx]}):")
    print(f"    Clean RMSE = {pareto_clean[best_contam_idx]:.4f} deg")
    print(f"    Contam RMSE = {pareto_contaminated[best_contam_idx]:.4f} deg")

    # Save
    output = {
        'pareto_front': pareto_front,
        'all_betas': [int(b) for b in betas],
        'all_clean_rmse': [float(v) for v in pareto_clean],
        'all_contaminated_rmse': [float(v) for v in pareto_contaminated],
        'contamination_std': CONTAMINATION_STD,
        'reference_beta10': {
            'clean_rmse': float(pareto_clean[ri10]) if ri10 else None,
            'contaminated_rmse': float(pareto_contaminated[ri10]) if ri10 else None,
        } if ri10 else None,
    }
    out_path = Path(__file__).parent / 'data' / 'pareto_results.json'
    with open(out_path, 'w') as f:
        json.dump(output, f, indent=2)
    print(f"\n  Results saved to: {out_path}")

    return 0


if __name__ == '__main__':
    sys.exit(main())
