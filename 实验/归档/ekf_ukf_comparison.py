#!/usr/bin/env python3
"""
EKF and UKF comparison on existing Pitch/Roll data.
Runs Extended Kalman Filter (EKF) and Unscented Kalman Filter (UKF)
on all 20 repeated Pitch/Roll runs with the same Allan-optimized R/Q,
comparing RMSE against the scalar KF used in the main paper.

Key question: Does the nonlinear EKF/UKF provide additional benefit
over the scalar linear KF when the observation model is nonlinear
(theta = atan(-ax/sqrt(ay^2+az^2)))?

The Allan-optimized R/Q is used for all filters to isolate the
effect of filter structure (linear vs nonlinear) from parameter choice.
"""

import numpy as np
from pathlib import Path
from collections import deque
import sys

ACCEL_LSB_PER_G = 16384.0
GYRO_LSB_PER_DPS = 131.0
FS = 100.0
DT = 1.0 / FS

R_OPT = 1.01e-4
Q_OPT = 1.11e-4

# UKF parameters
UKF_ALPHA = 1e-3
UKF_BETA = 2.0
UKF_KAPPA = 0.0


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


def run_scalar_kf(gyro_dps, acc_angle, R, Q):
    """Standard scalar KF (same as paper's Allan fixed)."""
    N = len(gyro_dps)
    x = 0.0
    P = 0.1
    est = np.zeros(N)
    for k in range(N):
        x_pred = x + gyro_dps[k] * DT
        P_pred = P + Q
        nu = acc_angle[k] - x_pred
        if nu > 180.0: nu -= 360.0
        elif nu < -180.0: nu += 360.0
        K = P_pred / (P_pred + R)
        x = x_pred + K * nu
        if x > 180.0: x -= 360.0
        elif x < -180.0: x += 360.0
        P = (1.0 - K) * P_pred
        est[k] = x
    return est


def run_ekf(gyro_dps, acc_angle, R, Q):
    """
    Extended Kalman Filter with state [theta, bias]^T.
    Observation model: z = atan2(...) — treated as direct angle measurement
    with wrapping handled in innovation.
    State transition: theta_k = theta_{k-1} + (gyro - bias)*dt + w_theta
                     bias_k = bias_{k-1} + w_bias
    """
    N = len(gyro_dps)
    x = np.array([0.0, 0.0])  # [theta, gyro_bias]
    P = np.eye(2) * 0.1
    # State transition Jacobian
    F = np.array([[1.0, -DT],
                  [0.0, 1.0]])
    # Observation Jacobian
    H = np.array([[1.0, 0.0]])
    # Process noise: Q_theta from Allan, small Q_bias for slow bias drift
    Q_mat = np.diag([Q, 1e-8])
    R_mat = np.array([[R]])

    est = np.zeros(N)

    for k in range(N):
        # Predict
        omega_corrected = gyro_dps[k] - x[1]
        x_pred = np.array([x[0] + omega_corrected * DT, x[1]])
        P_pred = F @ P @ F.T + Q_mat

        # Update
        nu = acc_angle[k] - x_pred[0]
        if nu > 180.0: nu -= 360.0
        elif nu < -180.0: nu += 360.0

        S = H @ P_pred @ H.T + R_mat
        K_gain = P_pred @ H.T / S[0, 0]

        x = x_pred + K_gain.flatten() * nu
        if x[0] > 180.0: x[0] -= 360.0
        elif x[0] < -180.0: x[0] += 360.0
        P = (np.eye(2) - np.outer(K_gain, H)) @ P_pred
        est[k] = x[0]

    return est


def run_ukf(gyro_dps, acc_angle, R, Q):
    """
    Unscented Kalman Filter with state [theta, bias]^T.
    Uses standard symmetric sigma-point set.
    """
    n = 2  # state dimension
    lam = UKF_ALPHA**2 * (n + UKF_KAPPA) - n
    # Weights
    Wm = np.full(2 * n + 1, 1.0 / (2 * (n + lam)))
    Wc = np.full(2 * n + 1, 1.0 / (2 * (n + lam)))
    Wm[0] = lam / (n + lam)
    Wc[0] = lam / (n + lam) + (1 - UKF_ALPHA**2 + UKF_BETA)

    N = len(gyro_dps)
    x = np.array([0.0, 0.0])
    P = np.eye(2) * 0.1
    Q_mat = np.diag([Q, 1e-8])
    R_mat = np.array([[R]])

    est = np.zeros(N)

    for k in range(N):
        # --- Generate sigma points ---
        L = np.linalg.cholesky((n + lam) * P)
        sigmas = np.zeros((2 * n + 1, n))
        sigmas[0] = x
        for i in range(n):
            sigmas[i + 1] = x + L[:, i]
            sigmas[i + 1 + n] = x - L[:, i]

        # --- Predict: propagate sigma points ---
        sigmas_pred = np.zeros_like(sigmas)
        for i in range(2 * n + 1):
            omega_c = gyro_dps[k] - sigmas[i, 1]
            sigmas_pred[i, 0] = sigmas[i, 0] + omega_c * DT
            sigmas_pred[i, 1] = sigmas[i, 1]

        x_pred = np.sum(Wm[:, None] * sigmas_pred, axis=0)
        P_pred = Q_mat.copy()
        for i in range(2 * n + 1):
            dx = sigmas_pred[i] - x_pred
            P_pred += Wc[i] * np.outer(dx, dx)

        # --- Update: predict observations ---
        Z_pred = sigmas_pred[:, 0]  # observation is theta

        z_mean = np.sum(Wm * Z_pred)
        P_zz = R_mat[0, 0]
        P_xz = np.zeros(n)
        for i in range(2 * n + 1):
            dz = Z_pred[i] - z_mean
            dx = sigmas_pred[i] - x_pred
            P_zz += Wc[i] * dz * dz
            P_xz += Wc[i] * dx * dz

        # Kalman gain
        K_gain = P_xz / P_zz

        nu = acc_angle[k] - z_mean
        if nu > 180.0: nu -= 360.0
        elif nu < -180.0: nu += 360.0

        x = x_pred + K_gain * nu
        if x[0] > 180.0: x[0] -= 360.0
        elif x[0] < -180.0: x[0] += 360.0
        P = P_pred - np.outer(K_gain, K_gain) * P_zz
        est[k] = x[0]

    return est


def load_raw_csv(filepath):
    data = np.loadtxt(filepath, delimiter=',', skiprows=1)
    if data.ndim == 1:
        data = data.reshape(1, -1)
    return {
        'ax': data[:, 0], 'ay': data[:, 1], 'az': data[:, 2],
        'gx': data[:, 3], 'gy': data[:, 4], 'gz': data[:, 5],
    }


def main():
    base = Path(__file__).parent / 'data' / '4'

    print("=" * 70)
    print("EKF / UKF / Scalar KF Comparison on Pitch & Roll")
    print("All filters use Allan-optimized R=1.01e-4, Q=1.11e-4")
    print("=" * 70)

    all_results = {'pitch': {'KF': [], 'EKF': [], 'UKF': []},
                   'roll':  {'KF': [], 'EKF': [], 'UKF': []}}

    for channel, data_dir, gyro_axis, acc_fn in [
        ('pitch', base / 'pitch' / 'repeated', 'gy', compute_pitch_acc),
        ('roll',  base / 'roll'  / 'repeated', 'gx', compute_roll_acc),
    ]:
        print(f"\n--- {channel.upper()} Channel ---")
        for run_id in range(1, 11):
            csv_path = data_dir / f'run_{run_id:02d}.csv'
            raw = load_raw_csv(csv_path)
            acc_angle = acc_fn(raw['ax'], raw['ay'], raw['az'])
            gyro_dps = raw[gyro_axis] / GYRO_LSB_PER_DPS

            est_kf  = run_scalar_kf(gyro_dps, acc_angle, R_OPT, Q_OPT)
            est_ekf = run_ekf(gyro_dps, acc_angle, R_OPT, Q_OPT)
            est_ukf = run_ukf(gyro_dps, acc_angle, R_OPT, Q_OPT)

            rmse_kf  = np.sqrt(np.mean((est_kf  - acc_angle)**2))
            rmse_ekf = np.sqrt(np.mean((est_ekf - acc_angle)**2))
            rmse_ukf = np.sqrt(np.mean((est_ukf - acc_angle)**2))

            all_results[channel]['KF'].append(rmse_kf)
            all_results[channel]['EKF'].append(rmse_ekf)
            all_results[channel]['UKF'].append(rmse_ukf)

            print(f"  run_{run_id:02d}: KF={rmse_kf:.4f}  EKF={rmse_ekf:.4f}  UKF={rmse_ukf:.4f}")

    # Summary
    print("\n" + "=" * 70)
    print("SUMMARY: RMSE (mean ± std, n=10)")
    print("=" * 70)
    print(f"{'Filter':<8} {'Pitch RMSE':>18} {'Roll RMSE':>18}")
    print("-" * 48)
    for filt in ['KF', 'EKF', 'UKF']:
        p = all_results['pitch'][filt]
        r = all_results['roll'][filt]
        print(f"  {filt:<6} {np.mean(p):.4f} ± {np.std(p, ddof=1):.4f}   "
              f"{np.mean(r):.4f} ± {np.std(r, ddof=1):.4f}")

    # Improvement ratios vs KF
    print(f"\n{'Filter':<8} {'Pitch vs KF':>18} {'Roll vs KF':>18}")
    print("-" * 48)
    kf_p = np.mean(all_results['pitch']['KF'])
    kf_r = np.mean(all_results['roll']['KF'])
    for filt in ['EKF', 'UKF']:
        p = np.mean(all_results['pitch'][filt])
        r = np.mean(all_results['roll'][filt])
        print(f"  {filt:<6} {p/kf_p:.4f} ({(1-p/kf_p)*100:+.1f}%)   "
              f"{r/kf_r:.4f} ({(1-r/kf_r)*100:+.1f}%)")

    # Paired t-test
    from scipy import stats
    print("\n" + "=" * 70)
    print("PAIRED T-TEST: KF vs EKF / KF vs UKF")
    print("=" * 70)
    for ch in ['pitch', 'roll']:
        kf = all_results[ch]['KF']
        for filt in ['EKF', 'UKF']:
            t, p = stats.ttest_rel(kf, all_results[ch][filt])
            sig = '***' if p < 0.001 else '**' if p < 0.01 else '*' if p < 0.05 else 'ns'
            print(f"  {ch.upper()} KF vs {filt}: t={t:.2f} p={p:.6f} {sig}")

    return 0


if __name__ == '__main__':
    sys.exit(main())
