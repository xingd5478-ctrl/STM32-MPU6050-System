#!/usr/bin/env python3
"""
Fuzzy Logic Adaptive KF comparison for Pitch/Roll channels.
Implements a 2-input 1-output Mamdani fuzzy inference system to adapt Q,
then compares against existing filters (Empirical, Allan fixed, Allan adaptive,
Sage-Husa, IAE) on all 10 repeated runs per channel.

Fuzzy system design:
  Input 1: normalized innovation |ν| / σ_ν  (3 sets: Low/Medium/High)
  Input 2: normalized innovation change rate |Δν| / σ_Δν  (3 sets: Low/Medium/High)
  Output:  Q scale factor γ  (5 sets: Keep/Small/Medium/Large/Max)

  Rule table (9 rules):
    IF |ν|=L AND |Δν|=L → γ=Keep  (steady state, trust model)
    IF |ν|=L AND |Δν|=M → γ=Small (slight disturbance)
    IF |ν|=L AND |Δν|=H → γ=Medium (quick change but small error)
    IF |ν|=M AND |Δν|=L → γ=Small (moderate error, stable)
    IF |ν|=M AND |Δν|=M → γ=Medium (moderate disturbance)
    IF |ν|=M AND |Δν|=H → γ=Large  (growing disturbance)
    IF |ν|=H AND |Δν|=L → γ=Medium (large steady error)
    IF |ν|=H AND |Δν|=M → γ=Large  (large error, changing)
    IF |ν|=H AND |Δν|=H → γ=Max    (severe disturbance)

  Output scale factors: Keep=1, Small=2, Medium=5, Large=10, Max=20
  Upper bound = 20 (between Allan β_max=10 and IAE α_max=100)
"""

import numpy as np
from pathlib import Path
from collections import deque
import sys


ACCEL_LSB_PER_G = 16384.0
GYRO_LSB_PER_DPS = 131.0
FS = 100.0
DT = 1.0 / FS

PARAMS = {
    'A':  {'name': 'Empirical',   'R': 0.1,      'Q': 0.001,    'type': 'fixed'},
    'B':  {'name': 'Allan fixed', 'R': 1.01e-4,  'Q': 1.11e-4,  'type': 'fixed'},
    'C':  {'name': 'Allan adapt', 'R': 1.01e-4,  'Q': 1.11e-4,  'type': 'adaptive_q'},
    'D':  {'name': 'Pure gyro',   'R': None,     'Q': None,     'type': 'pure_gyro'},
    'SH': {'name': 'Sage-Husa',   'R': 1.01e-4,  'Q': 1.11e-4,  'type': 'sage_husa'},
    'IAE':{'name': 'IAE',         'R': 1.01e-4,  'Q': 1.11e-4,  'type': 'iae'},
    'FL': {'name': 'Fuzzy adapt', 'R': 1.01e-4,  'Q': 1.11e-4,  'type': 'fuzzy'},
}

Q_SCALE_MAX = 10.0
MOTION_THRESHOLD = 0.3
ACC_WINDOW_SIZE = 10
SAGE_B = 0.98
IAE_WINDOW = 10
IAE_Q_MAX = 100.0

# Fuzzy system parameters
FUZZY_Q_MAX = 20.0
FUZZY_INNOV_WINDOW = 10
FUZZY_DINNOV_WINDOW = 5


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
    N = len(gyro_dps)
    est = np.zeros(N)
    for k in range(1, N):
        est[k] = est[k-1] + gyro_dps[k] * DT
    return est, np.zeros(N)


def run_sage_husa(gyro_dps, acc_angle, R0, Q0, b=SAGE_B):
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
    N = len(gyro_dps)
    x = 0.0
    P = 0.1
    Q_k = Q0
    est = np.zeros(N)
    Q_hist = np.zeros(N)
    innovations = deque(maxlen=window)
    for k in range(N):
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
        innovations.append(nu)
        if len(innovations) >= window:
            C_nu = np.var(list(innovations))
            S_k = P_pred + R
            if C_nu > S_k and S_k > 0:
                Q_k = Q0 * min(C_nu / S_k, q_max)
            else:
                Q_k = Q0
        est[k] = x
        Q_hist[k] = Q_k
    return est, Q_hist


def _triangular_mf(x, a, b, c):
    """Triangular membership function."""
    if x <= a or x >= c:
        return 0.0
    if a < x <= b:
        return (x - a) / (b - a)
    return (c - x) / (c - b)


def _fuzzy_inference(norm_innov, norm_dinnov):
    """Mamdani fuzzy inference. Returns Q scale factor γ."""

    # --- Fuzzification: |ν| ---
    innov_L = _triangular_mf(norm_innov, -1.0, 0.0, 1.0)
    innov_M = _triangular_mf(norm_innov, 0.5, 1.5, 2.5)
    innov_H = _triangular_mf(norm_innov, 2.0, 3.0, 10.0)  # right-open

    # --- Fuzzification: |Δν| ---
    dinnov_L = _triangular_mf(norm_dinnov, -1.0, 0.0, 1.0)
    dinnov_M = _triangular_mf(norm_dinnov, 0.5, 1.5, 2.5)
    dinnov_H = _triangular_mf(norm_dinnov, 2.0, 3.0, 10.0)

    # Output singleton values (centroids for defuzzification)
    gamma_vals = {
        'Keep':  1.0,
        'Small': 2.0,
        'Medium': 5.0,
        'Large': 10.0,
        'Max':   20.0,
    }

    # Rule firing strengths (min operator)
    rules = []

    # IF |ν|=L
    mu = min(innov_L, dinnov_L)
    rules.append((mu, gamma_vals['Keep']))    # L,L → Keep
    mu = min(innov_L, dinnov_M)
    rules.append((mu, gamma_vals['Small']))   # L,M → Small
    mu = min(innov_L, dinnov_H)
    rules.append((mu, gamma_vals['Medium']))  # L,H → Medium

    # IF |ν|=M
    mu = min(innov_M, dinnov_L)
    rules.append((mu, gamma_vals['Small']))   # M,L → Small
    mu = min(innov_M, dinnov_M)
    rules.append((mu, gamma_vals['Medium']))  # M,M → Medium
    mu = min(innov_M, dinnov_H)
    rules.append((mu, gamma_vals['Large']))   # M,H → Large

    # IF |ν|=H
    mu = min(innov_H, dinnov_L)
    rules.append((mu, gamma_vals['Medium']))  # H,L → Medium
    mu = min(innov_H, dinnov_M)
    rules.append((mu, gamma_vals['Large']))   # H,M → Large
    mu = min(innov_H, dinnov_H)
    rules.append((mu, gamma_vals['Max']))     # H,H → Max

    # Defuzzification: weighted average (simplified centroid)
    numerator = sum(mu * g for mu, g in rules)
    denominator = sum(mu for mu, _ in rules)
    if denominator < 1e-10:
        return 1.0
    gamma = numerator / denominator
    return np.clip(gamma, 1.0, FUZZY_Q_MAX)


def run_fuzzy_adaptive(gyro_dps, acc_angle, R, Q0,
                       innov_window=FUZZY_INNOV_WINDOW,
                       dinnov_window=FUZZY_DINNOV_WINDOW):
    """
    Fuzzy-logic adaptive KF.
    Adapts Q based on innovation magnitude and innovation change rate
    through a Mamdani fuzzy inference system with output bound = 20.
    """
    N = len(gyro_dps)
    x = 0.0
    P = 0.1
    Q_k = Q0
    est = np.zeros(N)
    Q_hist = np.zeros(N)
    innovations = deque(maxlen=innov_window)
    prev_nu = None

    # Running statistics for normalization (warm-up period of 50 samples)
    nu_buffer = deque(maxlen=50)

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

        # --- Fuzzy adaptation for NEXT step ---
        nu_buffer.append(abs(nu))

        if k >= 50 and prev_nu is not None:
            dnu = abs(abs(nu) - abs(prev_nu))

            # Normalize using running statistics
            nu_std = np.std(list(nu_buffer)) if len(nu_buffer) > 1 else 1e-6
            norm_innov = abs(nu) / (nu_std + 1e-10)

            # For Δν, use a simple reference (expected variation ~ nu_std/√window)
            dnu_ref = nu_std / np.sqrt(dinnov_window) + 1e-10
            norm_dinnov = dnu / dnu_ref

            gamma = _fuzzy_inference(norm_innov, norm_dinnov)
            Q_k = Q0 * gamma
        else:
            Q_k = Q0

        prev_nu = nu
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


def analyze_channel(channel, data_dir, gyro_axis, accel_angle_func):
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

        acc_angle = accel_angle_func(raw['ax'], raw['ay'], raw['az'])
        gyro_dps = raw[gyro_axis] / GYRO_LSB_PER_DPS
        acc_mag = acc_magnitude(raw['ax'], raw['ay'], raw['az'])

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
            elif cfg['type'] == 'fuzzy':
                est, Q_hist = run_fuzzy_adaptive(gyro_dps, acc_angle, cfg['R'], cfg['Q'])
            else:
                continue

            rmse = np.sqrt(np.mean((est - acc_angle)**2))
            results[key]['rmse'].append(rmse)
            results[key]['q_mean'].append(np.mean(Q_hist))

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
    base = Path(__file__).parent / 'data' / '4'

    print("=" * 70)
    print("Fuzzy Logic Adaptive KF Batch Comparison")
    print("Pitch & Roll Channels (n=10 each)")
    print("=" * 70)

    pitch_dir = base / 'pitch' / 'repeated'
    print(f"\n--- Pitch Channel ---")
    print(f"Data dir: {pitch_dir}")
    pitch_stats = analyze_channel('pitch', pitch_dir, 'gy', compute_pitch_acc)

    roll_dir = base / 'roll' / 'repeated'
    print(f"\n--- Roll Channel ---")
    print(f"Data dir: {roll_dir}")
    roll_stats = analyze_channel('roll', roll_dir, 'gx', compute_roll_acc)

    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY: RMSE (mean ± std, n=10)")
    print("=" * 70)
    print(f"{'Filter':<6} {'Name':<16} {'Pitch RMSE':>16} {'Roll RMSE':>16}")
    print("-" * 60)
    for key in ['A', 'B', 'C', 'D', 'SH', 'IAE', 'FL']:
        ps = pitch_stats[key]
        rs = roll_stats[key]
        print(f"  {key:<4} {PARAMS[key]['name']:<16} "
              f"{ps['rmse_mean']:.4f}±{ps['rmse_std']:.4f}   "
              f"{rs['rmse_mean']:.4f}±{rs['rmse_std']:.4f}")

    print(f"\n{'Filter':<6} {'Name':<16} {'Pitch Q mean':>16} {'Roll Q mean':>16}")
    print("-" * 60)
    for key in ['A', 'B', 'C', 'SH', 'IAE', 'FL']:
        ps = pitch_stats[key]
        rs = roll_stats[key]
        print(f"  {key:<4} {PARAMS[key]['name']:<16} "
              f"{ps['q_mean_mean']:.6e}   {rs['q_mean_mean']:.6e}")

    # Key comparison
    print("\n" + "=" * 70)
    print("KEY COMPARISON (for journal paper tables)")
    print("=" * 70)
    print(f"Pitch RMSE:  A(Emp)={pitch_stats['A']['rmse_mean']:.3f}  "
          f"B(Allan)={pitch_stats['B']['rmse_mean']:.3f}  "
          f"C(Adapt)={pitch_stats['C']['rmse_mean']:.3f}  "
          f"SH={pitch_stats['SH']['rmse_mean']:.3f}  "
          f"IAE={pitch_stats['IAE']['rmse_mean']:.3f}  "
          f"FL={pitch_stats['FL']['rmse_mean']:.3f}")
    print(f"Roll RMSE:   A(Emp)={roll_stats['A']['rmse_mean']:.3f}  "
          f"B(Allan)={roll_stats['B']['rmse_mean']:.3f}  "
          f"C(Adapt)={roll_stats['C']['rmse_mean']:.3f}  "
          f"SH={roll_stats['SH']['rmse_mean']:.3f}  "
          f"IAE={roll_stats['IAE']['rmse_mean']:.3f}  "
          f"FL={roll_stats['FL']['rmse_mean']:.3f}")

    # Pitch improvement ratios vs A
    print(f"\nPitch improvement vs A:  "
          f"B={pitch_stats['A']['rmse_mean']/pitch_stats['B']['rmse_mean']:.2f}x  "
          f"SH={pitch_stats['A']['rmse_mean']/pitch_stats['SH']['rmse_mean']:.2f}x  "
          f"IAE={pitch_stats['A']['rmse_mean']/pitch_stats['IAE']['rmse_mean']:.2f}x  "
          f"FL={pitch_stats['A']['rmse_mean']/pitch_stats['FL']['rmse_mean']:.2f}x")
    print(f"Roll improvement vs A:   "
          f"B={roll_stats['A']['rmse_mean']/roll_stats['B']['rmse_mean']:.2f}x  "
          f"SH={roll_stats['A']['rmse_mean']/roll_stats['SH']['rmse_mean']:.2f}x  "
          f"IAE={roll_stats['A']['rmse_mean']/roll_stats['IAE']['rmse_mean']:.2f}x  "
          f"FL={roll_stats['A']['rmse_mean']/roll_stats['FL']['rmse_mean']:.2f}x")

    # Q behavior
    print(f"\nPitch Q mean:  C={pitch_stats['C']['q_mean_mean']:.6e}  "
          f"SH={pitch_stats['SH']['q_mean_mean']:.6e}  "
          f"IAE={pitch_stats['IAE']['q_mean_mean']:.6e}  "
          f"FL={pitch_stats['FL']['q_mean_mean']:.6e}")
    print(f"Roll Q mean:   C={roll_stats['C']['q_mean_mean']:.6e}  "
          f"SH={roll_stats['SH']['q_mean_mean']:.6e}  "
          f"IAE={roll_stats['IAE']['q_mean_mean']:.6e}  "
          f"FL={roll_stats['FL']['q_mean_mean']:.6e}")

    # Paired t-test
    from scipy import stats as sp_stats
    print("\n" + "=" * 70)
    print("PAIRED T-TEST (A vs B vs FL)")
    print("=" * 70)

    for ch_name, ch_dir, gyro_ax, acc_fn in [
        ('Pitch', pitch_dir, 'gy', compute_pitch_acc),
        ('Roll', roll_dir, 'gx', compute_roll_acc)
    ]:
        rmse_by_filter = {'A': [], 'B': [], 'FL': []}
        for run_id in range(1, 11):
            csv_path = ch_dir / f'run_{run_id:02d}.csv'
            raw = load_raw_csv(csv_path)
            acc_angle = acc_fn(raw['ax'], raw['ay'], raw['az'])
            gyro_dps = raw[gyro_ax] / GYRO_LSB_PER_DPS
            acc_mag = acc_magnitude(raw['ax'], raw['ay'], raw['az'])

            est_a, _ = run_kalman_fixed(gyro_dps, acc_angle, PARAMS['A']['R'], PARAMS['A']['Q'])
            est_b, _ = run_kalman_fixed(gyro_dps, acc_angle, PARAMS['B']['R'], PARAMS['B']['Q'])
            est_fl, _ = run_fuzzy_adaptive(gyro_dps, acc_angle, PARAMS['FL']['R'], PARAMS['FL']['Q'])

            rmse_by_filter['A'].append(np.sqrt(np.mean((est_a - acc_angle)**2)))
            rmse_by_filter['B'].append(np.sqrt(np.mean((est_b - acc_angle)**2)))
            rmse_by_filter['FL'].append(np.sqrt(np.mean((est_fl - acc_angle)**2)))

        for pair in [('A', 'B'), ('A', 'FL'), ('B', 'FL')]:
            t_stat, p_val = sp_stats.ttest_rel(
                rmse_by_filter[pair[0]], rmse_by_filter[pair[1]])
            sig = '***' if p_val < 0.001 else '**' if p_val < 0.01 else '*' if p_val < 0.05 else 'ns'
            print(f"  {ch_name} {pair[0]}-vs-{pair[1]}: "
                  f"t={t_stat:.2f} p={p_val:.6f} {sig}")

    return 0


if __name__ == '__main__':
    sys.exit(main())
