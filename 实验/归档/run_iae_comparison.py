#!/usr/bin/env python3
"""
IAE (Innovation-based Adaptive Estimation) batch comparison for Pitch/Roll channels.
Runs IAE alongside existing filters on all 10 repeated runs per channel,
outputs RMSE statistics for journal paper update.

Reference: Mohamed, A.H. and Schwarz, K.P. (1999).
"Adaptive Kalman Filtering for INS/GPS." Journal of Geodesy, 73(4), 193-203.
"""

import numpy as np
from pathlib import Path
from collections import deque
import sys

# ============ Configuration ============
ACCEL_LSB_PER_G = 16384.0   # ±2g
GYRO_LSB_PER_DPS = 131.0    # ±250dps
FS = 100.0
DT = 1.0 / FS

# Filter parameters (matching thesis Table)
PARAMS = {
    'A':  {'name': 'Empirical',   'R': 0.1,      'Q': 0.001,    'type': 'fixed'},
    'B':  {'name': 'Allan fixed', 'R': 1.01e-4,  'Q': 1.11e-4,  'type': 'fixed'},
    'C':  {'name': 'Allan adapt', 'R': 1.01e-4,  'Q': 1.11e-4,  'type': 'adaptive_q'},
    'D':  {'name': 'Pure gyro',   'R': None,     'Q': None,     'type': 'pure_gyro'},
    'SH': {'name': 'Sage-Husa',   'R': 1.01e-4,  'Q': 1.11e-4,  'type': 'sage_husa'},
    'IAE':{'name': 'IAE',         'R': 1.01e-4,  'Q': 1.11e-4,  'type': 'iae'},
}

# Adaptive Q parameters
Q_SCALE_MAX = 10.0
MOTION_THRESHOLD = 0.3
ACC_WINDOW_SIZE = 10

# Sage-Husa
SAGE_B = 0.98

# IAE
IAE_WINDOW = 10
IAE_Q_MAX = 100.0  # loose upper bound (vs. beta_max=10 for Allan adaptive)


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


def run_kalman_fixed(gyro_dps, acc_angle, R, Q):
    """Standard scalar Kalman filter with fixed R, Q."""
    N = len(gyro_dps)
    x = 0.0
    P = 0.1
    est = np.zeros(N)
    Q_hist = np.full(N, Q)

    for k in range(N):
        x_pred = x + gyro_dps[k] * DT
        P_pred = P + Q
        nu = acc_angle[k] - x_pred
        if nu > 180.0:
            nu -= 360.0
        elif nu < -180.0:
            nu += 360.0
        K = P_pred / (P_pred + R)
        x = x_pred + K * nu
        if x > 180.0:
            x -= 360.0
        elif x < -180.0:
            x += 360.0
        P = (1.0 - K) * P_pred
        est[k] = x
    return est, Q_hist


def run_kalman_adaptive(gyro_dps, acc_angle, R, Q_base, acc_mag):
    """Allan-tuned KF with acceleration-variance-driven adaptive Q (beta_max=10)."""
    N = len(gyro_dps)
    x = 0.0
    P = 0.1
    est = np.zeros(N)
    Q_hist = np.zeros(N)

    for k in range(N):
        if k >= ACC_WINDOW_SIZE:
            window = acc_mag[k-ACC_WINDOW_SIZE+1:k+1]
            acc_var = np.var(window)
            if acc_var > MOTION_THRESHOLD:
                ratio = min(1.0, (acc_var - MOTION_THRESHOLD) / MOTION_THRESHOLD)
                Q_k = Q_base * (1.0 + (Q_SCALE_MAX - 1.0) * ratio)
            else:
                Q_k = Q_base
        else:
            Q_k = Q_base

        x_pred = x + gyro_dps[k] * DT
        P_pred = P + Q_k
        nu = acc_angle[k] - x_pred
        if nu > 180.0:
            nu -= 360.0
        elif nu < -180.0:
            nu += 360.0
        K = P_pred / (P_pred + R)
        x = x_pred + K * nu
        if x > 180.0:
            x -= 360.0
        elif x < -180.0:
            x += 360.0
        P = (1.0 - K) * P_pred
        est[k] = x
        Q_hist[k] = Q_k
    return est, Q_hist


def run_pure_gyro(gyro_dps):
    """Pure gyroscope integration."""
    N = len(gyro_dps)
    est = np.zeros(N)
    for k in range(1, N):
        est[k] = est[k-1] + gyro_dps[k] * DT
    return est, np.zeros(N)


def run_sage_husa(gyro_dps, acc_angle, R0, Q0, b=SAGE_B):
    """Sage-Husa adaptive KF (Q unbounded above)."""
    N = len(gyro_dps)
    x = 0.0
    P = 0.1
    R_k = R0
    Q_k = Q0
    est = np.zeros(N)
    Q_hist = np.zeros(N)
    R_hist = np.zeros(N)

    for k in range(N):
        x_pred = x + gyro_dps[k] * DT
        P_pred = P + Q_k
        nu = acc_angle[k] - x_pred
        if nu > 180.0:
            nu -= 360.0
        elif nu < -180.0:
            nu += 360.0
        K = P_pred / (P_pred + R_k)
        x = x_pred + K * nu
        if x > 180.0:
            x -= 360.0
        elif x < -180.0:
            x += 360.0
        P = (1.0 - K) * P_pred

        d_k = (1.0 - b) / (1.0 - b**(k+1))
        R_k = max(1e-6, (1.0 - d_k) * R_k + d_k * (nu**2 - P_pred))
        Q_k = max(1e-8, (1.0 - d_k) * Q_k + d_k * ((K * nu)**2))

        est[k] = x
        Q_hist[k] = Q_k
        R_hist[k] = R_k
    return est, Q_hist, R_hist


def run_iae(gyro_dps, acc_angle, R, Q0, window=IAE_WINDOW, q_max=IAE_Q_MAX):
    """
    IAE: Innovation-based Adaptive Estimation (Mohamed & Schwarz, 1999).

    Adapts Q by comparing the empirical innovation variance (sliding window)
    against the theoretical innovation covariance. When the empirical variance
    exceeds the theoretical value, Q is scaled up proportionally. A loose
    upper bound (q_max = 100) is applied to prevent unbounded growth while
    still allowing more adaptation range than the Allan beta_max=10.
    """
    N = len(gyro_dps)
    x = 0.0
    P = 0.1
    Q_k = Q0
    est = np.zeros(N)
    Q_hist = np.zeros(N)
    innovations = deque(maxlen=window)

    for k in range(N):
        # Prediction
        x_pred = x + gyro_dps[k] * DT
        P_pred = P + Q_k

        # Update
        nu = acc_angle[k] - x_pred
        if nu > 180.0:
            nu -= 360.0
        elif nu < -180.0:
            nu += 360.0

        K = P_pred / (P_pred + R)
        x = x_pred + K * nu
        if x > 180.0:
            x -= 360.0
        elif x < -180.0:
            x += 360.0
        P = (1.0 - K) * P_pred

        # IAE: update Q for next step based on innovation statistics
        innovations.append(nu)
        if len(innovations) >= window:
            C_nu = np.var(list(innovations))  # empirical innovation variance
            S_k = P_pred + R  # theoretical innovation covariance (scalar)
            if C_nu > S_k and S_k > 0:
                Q_k = Q0 * min(C_nu / S_k, q_max)
            else:
                Q_k = Q0

        est[k] = x
        Q_hist[k] = Q_k

    return est, Q_hist


def load_raw_csv(filepath):
    """Load raw MPU6050 CSV (ax,ay,az,gx,gy,gz in ADC counts)."""
    data = np.loadtxt(filepath, delimiter=',', skiprows=1)
    if data.ndim == 1:
        data = data.reshape(1, -1)
    return {
        'ax': data[:, 0], 'ay': data[:, 1], 'az': data[:, 2],
        'gx': data[:, 3], 'gy': data[:, 4], 'gz': data[:, 5],
    }


def analyze_channel(channel, data_dir, gyro_axis, accel_angle_func):
    """
    Run all filters on 10 repeated runs for one channel.

    channel: 'pitch' or 'roll'
    data_dir: Path to repeated/ directory
    gyro_axis: 'gy' for pitch, 'gx' for roll
    accel_angle_func: compute_pitch_acc or compute_roll_acc

    Returns: dict of {filter_key: {'rmse': [10 values], 'q_mean': [10 values]}}
    """
    results = {key: {'rmse': [], 'q_mean': []} for key in PARAMS}

    for run_id in range(1, 11):
        csv_path = data_dir / f'run_{run_id:02d}.csv'
        if not csv_path.exists():
            print(f"  WARNING: {csv_path} not found, skipping")
            continue

        raw = load_raw_csv(csv_path)
        N = len(raw['ax'])
        if N < 50:
            print(f"  WARNING: {csv_path} has only {N} points, skipping")
            continue

        # Compute observation and prediction signals
        acc_angle = accel_angle_func(raw['ax'], raw['ay'], raw['az'])
        gyro_dps = raw[gyro_axis] / GYRO_LSB_PER_DPS
        acc_mag = acc_magnitude(raw['ax'], raw['ay'], raw['az'])

        # Run each filter
        for key, cfg in PARAMS.items():
            if cfg['type'] == 'fixed':
                est, Q_hist = run_kalman_fixed(gyro_dps, acc_angle, cfg['R'], cfg['Q'])
            elif cfg['type'] == 'adaptive_q':
                est, Q_hist = run_kalman_adaptive(gyro_dps, acc_angle, cfg['R'], cfg['Q'], acc_mag)
            elif cfg['type'] == 'pure_gyro':
                est, Q_hist = run_pure_gyro(gyro_dps)
            elif cfg['type'] == 'sage_husa':
                est, Q_hist, _ = run_sage_husa(gyro_dps, acc_angle, cfg['R'], cfg['Q'])
            elif cfg['type'] == 'iae':
                est, Q_hist = run_iae(gyro_dps, acc_angle, cfg['R'], cfg['Q'])
            else:
                continue

            rmse = np.sqrt(np.mean((est - acc_angle)**2))
            results[key]['rmse'].append(rmse)
            results[key]['q_mean'].append(np.mean(Q_hist))

    # Compute statistics
    stats = {}
    for key in PARAMS:
        r = results[key]['rmse']
        if len(r) > 0:
            stats[key] = {
                'rmse_mean': np.mean(r),
                'rmse_std': np.std(r, ddof=1),
                'q_mean_mean': np.mean(results[key]['q_mean']),
            }
        else:
            stats[key] = {'rmse_mean': np.nan, 'rmse_std': np.nan, 'q_mean_mean': np.nan}

    return stats


def main():
    base = Path(__file__).parent / 'data'

    print("=" * 70)
    print("IAE Batch Comparison: Pitch & Roll Channels (n=10 each)")
    print("=" * 70)

    # Pitch channel
    pitch_dir = base / 'pitch' / 'repeated'
    print(f"\n--- Pitch Channel ---")
    print(f"Data dir: {pitch_dir}")
    pitch_stats = analyze_channel('pitch', pitch_dir, 'gy', compute_pitch_acc)

    # Roll channel
    roll_dir = base / 'roll' / 'repeated'
    print(f"\n--- Roll Channel ---")
    print(f"Data dir: {roll_dir}")
    roll_stats = analyze_channel('roll', roll_dir, 'gx', compute_roll_acc)

    # Print summary
    print("\n" + "=" * 70)
    print("SUMMARY: RMSE vs Accelerometer Observation (mean ± std, n=10)")
    print("=" * 70)
    print(f"{'Filter':<6} {'Name':<16} {'Pitch RMSE':>16} {'Roll RMSE':>16}")
    print("-" * 60)
    for key in ['A', 'B', 'C', 'D', 'SH', 'IAE']:
        ps = pitch_stats[key]
        rs = roll_stats[key]
        print(f"  {key:<4} {PARAMS[key]['name']:<16} "
              f"{ps['rmse_mean']:.4f}±{ps['rmse_std']:.4f}   "
              f"{rs['rmse_mean']:.4f}±{rs['rmse_std']:.4f}")

    print(f"\n{'Filter':<6} {'Name':<16} {'Pitch Q mean':>16} {'Roll Q mean':>16}")
    print("-" * 60)
    for key in ['A', 'B', 'C', 'SH', 'IAE']:
        ps = pitch_stats[key]
        rs = roll_stats[key]
        print(f"  {key:<4} {PARAMS[key]['name']:<16} "
              f"{ps['q_mean_mean']:.6e}   {rs['q_mean_mean']:.6e}")

    # Key comparison for journal paper
    print("\n" + "=" * 70)
    print("KEY COMPARISON (for journal paper tables)")
    print("=" * 70)
    print(f"Pitch RMSE:  A(Empirical)={pitch_stats['A']['rmse_mean']:.3f}  "
          f"B(Allan fixed)={pitch_stats['B']['rmse_mean']:.3f}  "
          f"SH(Sage-Husa)={pitch_stats['SH']['rmse_mean']:.3f}  "
          f"IAE={pitch_stats['IAE']['rmse_mean']:.3f}")
    print(f"Roll RMSE:   A(Empirical)={roll_stats['A']['rmse_mean']:.3f}  "
          f"B(Allan fixed)={roll_stats['B']['rmse_mean']:.3f}  "
          f"SH(Sage-Husa)={roll_stats['SH']['rmse_mean']:.3f}  "
          f"IAE={roll_stats['IAE']['rmse_mean']:.3f}")

    # Pitch improvement ratios
    print(f"\nPitch improvement vs A:  B={pitch_stats['A']['rmse_mean']/pitch_stats['B']['rmse_mean']:.2f}x  "
          f"SH={pitch_stats['A']['rmse_mean']/pitch_stats['SH']['rmse_mean']:.2f}x  "
          f"IAE={pitch_stats['A']['rmse_mean']/pitch_stats['IAE']['rmse_mean']:.2f}x")
    print(f"Roll improvement vs A:   B={roll_stats['A']['rmse_mean']/roll_stats['B']['rmse_mean']:.2f}x  "
          f"SH={roll_stats['A']['rmse_mean']/roll_stats['SH']['rmse_mean']:.2f}x  "
          f"IAE={roll_stats['A']['rmse_mean']/roll_stats['IAE']['rmse_mean']:.2f}x")

    # Q behavior
    print(f"\nPitch Q mean:  C(Allan adapt)={pitch_stats['C']['q_mean_mean']:.6e}  "
          f"SH(Sage-Husa)={pitch_stats['SH']['q_mean_mean']:.6e}  "
          f"IAE={pitch_stats['IAE']['q_mean_mean']:.6e}")
    print(f"Roll Q mean:   C(Allan adapt)={roll_stats['C']['q_mean_mean']:.6e}  "
          f"SH(Sage-Husa)={roll_stats['SH']['q_mean_mean']:.6e}  "
          f"IAE={roll_stats['IAE']['q_mean_mean']:.6e}")

    # Paired t-test: A vs B for pitch
    # (We need the individual scores, not just means)
    # Let's recompute the full data
    print("\n" + "=" * 70)
    print("PAIRED T-TEST (A vs B)")
    print("=" * 70)
    from scipy import stats as sp_stats

    for ch_name, ch_dir, gyro_ax, acc_fn in [
        ('Pitch', pitch_dir, 'gy', compute_pitch_acc),
        ('Roll', roll_dir, 'gx', compute_roll_acc)
    ]:
        a_rmse = []
        b_rmse = []
        for run_id in range(1, 11):
            csv_path = ch_dir / f'run_{run_id:02d}.csv'
            raw = load_raw_csv(csv_path)
            acc_angle = acc_fn(raw['ax'], raw['ay'], raw['az'])
            gyro_dps = raw[gyro_ax] / GYRO_LSB_PER_DPS

            est_a, _ = run_kalman_fixed(gyro_dps, acc_angle, PARAMS['A']['R'], PARAMS['A']['Q'])
            est_b, _ = run_kalman_fixed(gyro_dps, acc_angle, PARAMS['B']['R'], PARAMS['B']['Q'])
            a_rmse.append(np.sqrt(np.mean((est_a - acc_angle)**2)))
            b_rmse.append(np.sqrt(np.mean((est_b - acc_angle)**2)))

        t_stat, p_val = sp_stats.ttest_rel(a_rmse, b_rmse)
        print(f"{ch_name}: A mean={np.mean(a_rmse):.4f}  B mean={np.mean(b_rmse):.4f}  "
              f"t={t_stat:.2f}  p={p_val:.6f}  {'***' if p_val < 0.001 else '**' if p_val < 0.01 else '*' if p_val < 0.05 else 'ns'}")

    return 0


if __name__ == '__main__':
    sys.exit(main())
