#!/usr/bin/env python3
"""
Monte Carlo validation of the ARW→R, RRW→Q engineering mapping.

Generates synthetic gyroscope data with known noise parameters (N_MC=200),
applies Allan variance pipeline, maps to R/Q via engineering formulas,
and compares against true values. Replaces single-sensor "9.9% error"
with statistical distribution across realizations.

Noise model (continuous-time):
  omega_m(t) = b(t) + n(t)          where n(t) has PSD = N^2
  b_dot(t)   = w_b(t)               where w_b(t) has PSD = K^2
  N = 6.021 deg/sqrt(h), K = 6.311 (deg/s)/sqrt(h)
"""

import numpy as np
from pathlib import Path
import sys
import json

FS = 100.0
DT = 1.0 / FS
DURATION_HOURS = 2.0
N_SAMPLES = int(DURATION_HOURS * 3600 * FS)
N_MC = 200

# True noise parameters (matching MPU6050 Z-axis)
N_TRUE_DEG_PER_SQRT_H = 6.021
K_TRUE_DEG_PER_S_SQRT_H = 6.311

# Convert to per-second units for simulation
N_SEC = N_TRUE_DEG_PER_SQRT_H / 60.0        # deg/sqrt(s)
K_SEC = K_TRUE_DEG_PER_S_SQRT_H / 60.0      # deg/s/sqrt(s)


def generate_gyro(seed, n_samples=N_SAMPLES):
    """Generate synthetic gyro data with known ARW + RRW."""
    rng = np.random.RandomState(seed)
    # White noise: discrete sigma = N / sqrt(dt)
    sigma_n = N_SEC / np.sqrt(DT)
    n = rng.randn(n_samples) * sigma_n

    # Random walk bias: db/dt = w_b, discrete sigma_wb = K / sqrt(dt)
    sigma_wb = K_SEC / np.sqrt(DT)
    wb = rng.randn(n_samples) * sigma_wb
    b = np.cumsum(wb) * DT

    gyro_dps = n + b
    return gyro_dps


def allan_var(data, dt, max_m_factor=0.1):
    """Non-overlapping Allan variance."""
    N = len(data)
    max_m = int(N * max_m_factor)
    taus, avars = [], []
    m = 1
    while m <= max_m:
        n_clusters = N // m
        if n_clusters < 2:
            break
        clusters = data[:n_clusters * m].reshape(n_clusters, m)
        means = clusters.mean(axis=1)
        av = 0.5 * np.mean((means[1:] - means[:-1])**2)
        taus.append(m * dt)
        avars.append(av)
        m = max(m + 1, int(m * 1.1))  # denser sampling for better fitting
    return np.array(taus), np.array(avars)


def fit_arw_rrw(taus, avars):
    """Fit ARW (-1/2 slope) and RRW (+1/2 slope) via log-log regression."""
    std = np.sqrt(avars)

    # ARW: fit region tau < 2s
    mask = taus < 2.0
    if mask.sum() < 5:
        mask = taus < 5.0
    if mask.sum() >= 5:
        c = np.polyfit(np.log10(taus[mask]), np.log10(std[mask]), 1)
        # ARW has slope -1/2: log(sigma) = log(N) - 0.5*log(tau)
        # At tau=1s: sigma = N (in deg/sqrt(s))
        N_per_s = 10**np.polyval(c, 0)  # sigma at tau=1s
        N_per_h = N_per_s * 60.0         # convert to deg/sqrt(h)
    else:
        N_per_h = np.nan

    # RRW: fit region tau > 5s
    mask = (taus > 5.0) & (taus < 200.0)
    if mask.sum() < 5:
        mask = taus > 2.0
    if mask.sum() >= 5:
        c = np.polyfit(np.log10(taus[mask]), np.log10(std[mask]), 1)
        # RRW has slope +1/2: log(sigma) = log(K/sqrt(3)) + 0.5*log(tau)
        # sigma(tau) = K * sqrt(tau/3)
        # At tau=3s: sigma = K
        sigma_at_3s = 10**np.polyval(c, np.log10(3))
        K_per_s = sigma_at_3s  # K in deg/s/sqrt(s) at tau=3s
        K_per_h = K_per_s * 60.0  # convert to (deg/s)/sqrt(h)
    else:
        K_per_h = np.nan

    return N_per_h, K_per_h


def eng_map(N_h, K_h, fs=FS):
    """ARW→R, RRW→Q engineering mapping."""
    return N_h**2 / (3600 * fs), K_h**2 / (3600 * fs)


def main():
    print("=" * 70)
    print("Monte Carlo: Allan→KF Mapping Validation")
    print(f"True ARW={N_TRUE_DEG_PER_SQRT_H} deg/sqrt(h), "
          f"RRW={K_TRUE_DEG_PER_S_SQRT_H} (deg/s)/sqrt(h)")
    print(f"Duration={DURATION_HOURS}h, {N_SAMPLES} samples@{FS}Hz, {N_MC} runs")
    print("=" * 70)

    R_true, Q_true = eng_map(N_TRUE_DEG_PER_SQRT_H, K_TRUE_DEG_PER_S_SQRT_H)

    results = {'N': [], 'K': [], 'R': [], 'Q': [], 'RQ': []}
    for mc in range(N_MC):
        gyro = generate_gyro(mc)
        taus, av = allan_var(gyro, DT)
        N_h, K_h = fit_arw_rrw(taus, av)

        if np.isnan(N_h) or np.isnan(K_h) or N_h < 0.1 or K_h < 0.1:
            continue

        R_est, Q_est = eng_map(N_h, K_h)
        results['N'].append(N_h)
        results['K'].append(K_h)
        results['R'].append(R_est)
        results['Q'].append(Q_est)
        results['RQ'].append(R_est / Q_est)

        if (mc + 1) % 20 == 0:
            R_err = (R_est - R_true) / R_true * 100
            Q_err = (Q_est - Q_true) / Q_true * 100
            print(f"  MC#{mc+1:3d}: N={N_h:5.2f} K={K_h:5.2f} "
                  f"R={R_est:.4e} Q={Q_est:.4e} R_err={R_err:+.1f}% Q_err={Q_err:+.1f}%")

    valid = len(results['N'])
    print(f"\n{'='*70}")
    print(f"RESULTS: {valid}/{N_MC} valid runs")
    print(f"{'='*70}")

    for name, true, arr in [
        ('ARW (deg/sqrt(h))', N_TRUE_DEG_PER_SQRT_H, results['N']),
        ('RRW (deg/s)/sqrt(h)', K_TRUE_DEG_PER_S_SQRT_H, results['K']),
        ('R', R_true, results['R']),
        ('Q', Q_true, results['Q']),
    ]:
        m = np.mean(arr); s = np.std(arr, ddof=1); err = (m - true) / true * 100
        ci_l, ci_h = np.percentile(arr, [2.5, 97.5])
        print(f"  {name:<22}: true={true:.4e}  est={m:.4e}±{s:.4e}  "
              f"bias={err:+.1f}%  95%CI=[{ci_l:.4e}, {ci_h:.4e}]")

    # Error distributions
    R_errs = (np.array(results['R']) - R_true) / R_true * 100
    Q_errs = (np.array(results['Q']) - Q_true) / Q_true * 100
    RQ_errs = (np.array(results['RQ']) - R_true/Q_true) / (R_true/Q_true) * 100

    print(f"\n  R  error: mean={np.mean(R_errs):+.1f}%  median={np.median(R_errs):+.1f}%  "
          f"RMSE={np.sqrt(np.mean(R_errs**2)):.1f}%  SD={np.std(R_errs,ddof=1):.1f}%")
    print(f"  Q  error: mean={np.mean(Q_errs):+.1f}%  median={np.median(Q_errs):+.1f}%  "
          f"RMSE={np.sqrt(np.mean(Q_errs**2)):.1f}%  SD={np.std(Q_errs,ddof=1):.1f}%")
    print(f"  R/Q error: mean={np.mean(RQ_errs):+.1f}%  median={np.median(RQ_errs):+.1f}%  "
          f"RMSE={np.sqrt(np.mean(RQ_errs**2)):.1f}%  SD={np.std(RQ_errs,ddof=1):.1f}%")

    # Save
    out = {
        'true_ARW_deg_per_sqrt_h': N_TRUE_DEG_PER_SQRT_H,
        'true_RRW_deg_per_s_sqrt_h': K_TRUE_DEG_PER_S_SQRT_H,
        'true_R': float(R_true), 'true_Q': float(Q_true),
        'true_RQ': float(R_true / Q_true),
        'n_valid': valid, 'n_total': N_MC,
        'ARW_mean': float(np.mean(results['N'])),
        'ARW_std': float(np.std(results['N'], ddof=1)),
        'RRW_mean': float(np.mean(results['K'])),
        'RRW_std': float(np.std(results['K'], ddof=1)),
        'R_error_mean_pct': float(np.mean(R_errs)),
        'R_error_rmse_pct': float(np.sqrt(np.mean(R_errs**2))),
        'Q_error_mean_pct': float(np.mean(Q_errs)),
        'Q_error_rmse_pct': float(np.sqrt(np.mean(Q_errs**2))),
        'RQ_error_mean_pct': float(np.mean(RQ_errs)),
        'single_sensor_error_9_9_pct': 9.9,
        'single_sensor_within_distribution': abs(9.9 - abs(np.mean(RQ_errs))) < np.std(RQ_errs, ddof=1),
    }
    p = Path(__file__).parent / 'data' / 'monte_carlo_results.json'
    with open(p, 'w') as f:
        json.dump(out, f, indent=2)
    print(f"\n  Saved to: {p}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
