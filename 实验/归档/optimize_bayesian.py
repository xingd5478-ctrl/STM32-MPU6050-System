#!/usr/bin/env python3
"""
Bayesian optimization of (beta_max, M_thres) for the Allan-tuned adaptive KF.

Optimizes the two hyperparameters using Gaussian Process-based Bayesian
optimization (gp_minimize from scikit-optimize), minimizing the average
RMSE across all 20 Pitch/Roll repeated runs.

This replaces the current manual selection (beta_max=10, M_thres=0.3)
with a principled, data-driven approach.

Reference: Shahriari et al. (2016). "Taking the Human Out of the Loop:
A Review of Bayesian Optimization." Proc. IEEE, 104(1), 148-175.
"""

import numpy as np
from pathlib import Path
from collections import deque
import sys
import json
import warnings
warnings.filterwarnings('ignore')

from skopt import gp_minimize
from skopt.space import Real, Integer
from skopt.utils import use_named_args


ACCEL_LSB_PER_G = 16384.0
GYRO_LSB_PER_DPS = 131.0
FS = 100.0
DT = 1.0 / FS

R_OPT = 1.01e-4
Q_OPT = 1.11e-4
ACC_WINDOW_SIZE = 10

# Search space
SPACE = [
    Real(2.0, 200.0, name='beta_max'),           # Q upper bound multiplier
    Real(0.05, 2.0, name='motion_threshold'),     # acceleration variance threshold
]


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


def run_kalman_adaptive_with_params(gyro_dps, acc_angle, acc_mag,
                                     beta_max, motion_threshold):
    """Allan-tuned KF with acceleration-variance-driven adaptive Q."""
    N = len(gyro_dps)
    x = 0.0
    P = 0.1
    est = np.zeros(N)
    Q_hist = np.zeros(N)

    for k in range(N):
        if k >= ACC_WINDOW_SIZE:
            window = acc_mag[k-ACC_WINDOW_SIZE+1:k+1]
            acc_var = np.var(window)
            if acc_var > motion_threshold:
                ratio = min(1.0, (acc_var - motion_threshold) / motion_threshold)
                Q_k = Q_OPT * (1.0 + (beta_max - 1.0) * ratio)
            else:
                Q_k = Q_OPT
        else:
            Q_k = Q_OPT

        x_pred = x + gyro_dps[k] * DT
        P_pred = P + Q_k
        nu = acc_angle[k] - x_pred
        if nu > 180.0:
            nu -= 360.0
        elif nu < -180.0:
            nu += 360.0
        K = P_pred / (P_pred + R_OPT)
        x = x_pred + K * nu
        if x > 180.0:
            x -= 360.0
        elif x < -180.0:
            x += 360.0
        P = (1.0 - K) * P_pred
        est[k] = x
        Q_hist[k] = Q_k

    return est, Q_hist


def load_raw_csv(filepath):
    data = np.loadtxt(filepath, delimiter=',', skiprows=1)
    if data.ndim == 1:
        data = data.reshape(1, -1)
    return {
        'ax': data[:, 0], 'ay': data[:, 1], 'az': data[:, 2],
        'gx': data[:, 3], 'gy': data[:, 4], 'gz': data[:, 5],
    }


def acc_magnitude(ax_raw, ay_raw, az_raw):
    ax_g = ax_raw / ACCEL_LSB_PER_G
    ay_g = ay_raw / ACCEL_LSB_PER_G
    az_g = az_raw / ACCEL_LSB_PER_G
    return np.sqrt(ax_g**2 + ay_g**2 + az_g**2)


def collect_all_runs():
    """Collect all 20 Pitch+Roll repeated runs as precomputed arrays."""
    base = Path(__file__).parent / 'data' / '4'
    runs = []

    for channel, data_dir, gyro_axis, acc_fn in [
        ('pitch', base / 'pitch' / 'repeated', 'gy', compute_pitch_acc),
        ('roll',  base / 'roll'  / 'repeated', 'gx', compute_roll_acc),
    ]:
        for run_id in range(1, 11):
            csv_path = data_dir / f'run_{run_id:02d}.csv'
            if not csv_path.exists():
                continue
            raw = load_raw_csv(csv_path)
            if len(raw['ax']) < 50:
                continue
            acc_angle = acc_fn(raw['ax'], raw['ay'], raw['az'])
            gyro_dps = raw[gyro_axis] / GYRO_LSB_PER_DPS
            acc_mag = acc_magnitude(raw['ax'], raw['ay'], raw['az'])
            runs.append({
                'channel': channel,
                'run_id': run_id,
                'gyro_dps': gyro_dps,
                'acc_angle': acc_angle,
                'acc_mag': acc_mag,
            })

    return runs


@use_named_args(SPACE)
def objective(beta_max, motion_threshold):
    """
    Objective function for Bayesian optimization.
    Returns average RMSE across all 20 runs.
    """
    runs = objective._runs
    total_rmse = 0.0
    n_valid = 0

    for run in runs:
        est, _ = run_kalman_adaptive_with_params(
            run['gyro_dps'], run['acc_angle'], run['acc_mag'],
            beta_max, motion_threshold)
        rmse = np.sqrt(np.mean((est - run['acc_angle'])**2))
        # Penalize excessive Q inflation beyond the RMSE
        total_rmse += rmse
        n_valid += 1

    return total_rmse / n_valid if n_valid > 0 else 1e9


def main():
    print("=" * 70)
    print("Bayesian Optimization of Adaptive KF Hyperparameters")
    print("=" * 70)

    # Load all data
    print("\n[1/3] Loading 20 Pitch/Roll repeated runs...")
    runs = collect_all_runs()
    print(f"  Loaded {len(runs)} runs ({sum(1 for r in runs if r['channel']=='pitch')} pitch + "
          f"{sum(1 for r in runs if r['channel']=='roll')} roll)")

    # Compute baseline RMSE with current manual parameters
    print("\n[2/3] Baseline RMSE (manual: beta_max=10, M_thres=0.3)...")
    baseline_rmse_total = 0.0
    for run in runs:
        est, _ = run_kalman_adaptive_with_params(
            run['gyro_dps'], run['acc_angle'], run['acc_mag'],
            beta_max=10.0, motion_threshold=0.3)
        baseline_rmse_total += np.sqrt(np.mean((est - run['acc_angle'])**2))
    baseline_rmse = baseline_rmse_total / len(runs)
    print(f"  Baseline average RMSE: {baseline_rmse:.6f} deg")

    # Attach data to objective function
    objective._runs = runs

    # Run Bayesian optimization
    print("\n[3/3] Running Bayesian optimization (gp_minimize, 50 iterations)...")
    result = gp_minimize(
        objective,
        SPACE,
        n_calls=50,
        n_initial_points=10,
        random_state=42,
        noise=1e-6,
        verbose=False,
    )

    beta_opt, mthres_opt = result.x
    best_rmse = result.fun

    print(f"\n{'='*70}")
    print(f"OPTIMIZATION RESULTS")
    print(f"{'='*70}")
    print(f"  Optimal beta_max:        {beta_opt:.2f}")
    print(f"  Optimal M_threshold:     {mthres_opt:.4f}")
    print(f"  Best average RMSE:       {best_rmse:.6f} deg")
    print(f"  Baseline RMSE (10,0.3):  {baseline_rmse:.6f} deg")
    print(f"  Improvement:             {(1 - best_rmse/baseline_rmse)*100:.2f}%")

    # Run a more detailed evaluation with optimal params
    print(f"\n{'='*70}")
    print(f"DETAILED BREAKDOWN WITH OPTIMAL PARAMETERS")
    print(f"{'='*70}")
    pitch_rmse = []
    roll_rmse = []
    for run in runs:
        est, _ = run_kalman_adaptive_with_params(
            run['gyro_dps'], run['acc_angle'], run['acc_mag'],
            beta_opt, mthres_opt)
        rmse = np.sqrt(np.mean((est - run['acc_angle'])**2))
        if run['channel'] == 'pitch':
            pitch_rmse.append(rmse)
        else:
            roll_rmse.append(rmse)

    print(f"  Pitch RMSE: {np.mean(pitch_rmse):.4f} ± {np.std(pitch_rmse, ddof=1):.4f} deg (n={len(pitch_rmse)})")
    print(f"  Roll RMSE:  {np.mean(roll_rmse):.4f} ± {np.std(roll_rmse, ddof=1):.4f} deg (n={len(roll_rmse)})")

    # Recommendation
    print(f"\n{'='*70}")
    print(f"RECOMMENDATION")
    print(f"{'='*70}")
    if abs(beta_opt - 10.0) < 3 and abs(mthres_opt - 0.3) < 0.1:
        print(f"  Optimal params are close to manual choices.")
        print(f"  The manual selection (beta_max=10, M_thres=0.3) is near-optimal.")
    else:
        print(f"  Replace manual (10, 0.3) with optimized ({beta_opt:.1f}, {mthres_opt:.3f}).")

    # Save result
    output = {
        'beta_max_opt': float(beta_opt),
        'motion_threshold_opt': float(mthres_opt),
        'best_rmse': float(best_rmse),
        'baseline_rmse': float(baseline_rmse),
        'improvement_pct': float((1 - best_rmse/baseline_rmse)*100),
        'pitch_rmse_mean': float(np.mean(pitch_rmse)),
        'pitch_rmse_std': float(np.std(pitch_rmse, ddof=1)),
        'roll_rmse_mean': float(np.mean(roll_rmse)),
        'roll_rmse_std': float(np.std(roll_rmse, ddof=1)),
        'n_calls': int(len(result.func_vals)),
        'all_func_vals': [float(v) for v in result.func_vals],
    }
    output_path = Path(__file__).parent / 'data' / 'bayesian_opt_results.json'
    with open(output_path, 'w') as f:
        json.dump(output, f, indent=2)
    print(f"\n  Results saved to: {output_path}")

    return 0


if __name__ == '__main__':
    sys.exit(main())
