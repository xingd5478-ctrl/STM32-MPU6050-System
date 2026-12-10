"""3 芯片交叉验证 — Allan 系数稳定性分析
应对审稿人"仅单芯片"质疑: 证明方法的跨个体可迁移性
"""

import numpy as np
from scipy import optimize
import os

FS = 100.0
GYRO_SCALE = 131.0

DATA_DIR = r"C:\Users\xing2\Desktop\STM32-MPU6050-System - 副本\实验\实验数据\multi_sensor"


def compute_allan(signal, fs=FS):
    x = np.asarray(signal).ravel()
    n = len(x)
    max_pow = int(np.floor(np.log2(n))) - 1
    taus, sigmas = [], []
    for p in range(1, max_pow + 1):
        m = 2 ** p
        n_clusters = n // m
        if n_clusters < 2:
            break
        clusters = x[:n_clusters * m].reshape(n_clusters, m)
        means = clusters.mean(axis=1)
        avar = 0.5 * np.mean(np.diff(means) ** 2)
        taus.append(m / fs)
        sigmas.append(np.sqrt(avar))
    tau, sigma = np.array(taus), np.array(sigmas)
    valid = np.isfinite(tau) & np.isfinite(sigma) & (sigma > 1e-16)
    return tau[valid], sigma[valid]


def fit_allan(tau, sigma):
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
        K0 = np.clip(10.0 ** (log_sig[long_mask][-1] - 0.5 * log_tau[long_mask][-1]) * np.sqrt(3.0), 0.0001, 2.0)

    try:
        popt, _ = optimize.curve_fit(model, tau, sigma, p0=[N0, B0, K0],
                                      bounds=([1e-6, 0, 1e-6], [10, 1, 10]), maxfev=20000)
        N, B, K = popt
        sigma_fit = model(tau, N, B, K)
        r2 = 1.0 - np.sum((sigma - sigma_fit)**2) / np.sum((sigma - np.mean(sigma))**2)
        return {'N': N, 'B': B, 'K': K, 'ARW': N*60, 'BI': B, 'RRW': K*60, 'r2': r2}
    except:
        return None


def rq_from_allan(coeff, fs=FS):
    N, K = coeff['N'], coeff['K']
    R = N**2 / fs
    Q = K**2 / fs
    return {'R': R, 'Q': Q, 'R/Q': R/Q if Q > 1e-20 else float('inf')}


def main():
    print("=" * 60)
    print("3 芯片交叉验证 — MPU6050 Allan 系数稳定性")
    print("=" * 60)

    results = {}
    for unit_id in [1, 2, 3]:
        fname = os.path.join(DATA_DIR, f"unit_{unit_id}_static.csv")
        print(f"\nChip {unit_id}: loading {os.path.basename(fname)}...")
        try:
            data = np.genfromtxt(fname, delimiter=',', names=True, deletechars='',
                                 encoding='utf-8')
            # 检查列名
            field_names = data.dtype.names
            if 'gz_raw' in field_names:
                gz_raw = data['gz_raw']
            elif 'gz' in field_names:
                gz_raw = data['gz']
            else:
                gz_raw = data[field_names[-1]]  # last column
        except Exception:
            data = np.loadtxt(fname, delimiter=',', skiprows=1)
            if data.ndim == 1:
                data = data.reshape(1, -1)
            gz_raw = data[:, -1]  # last column
        gz_dps = gz_raw / GYRO_SCALE

        gz_dps = gz_dps[np.isfinite(gz_dps)]
        gz_dps = gz_dps - np.mean(gz_dps)
        print(f"  {len(gz_dps)} frames, std={np.std(gz_dps):.4f} °/s")

        tau, sigma = compute_allan(gz_dps)
        coeff = fit_allan(tau, sigma)
        if coeff is None:
            print(f"  Allan fit FAILED")
            continue
        rq = rq_from_allan(coeff)

        results[unit_id] = {**coeff, **rq, 'n_frames': len(gz_dps)}
        print(f"  ARW={coeff['ARW']:.3f} °/√h  BI={coeff['BI']:.4f} °/s  RRW={coeff['RRW']:.3f} (°/s)/√h")
        print(f"  R={rq['R']:.4e}  Q={rq['Q']:.4e}  R/Q={rq['R/Q']:.3f}  R²={coeff['r2']:.3f}")

    if len(results) < 2:
        print("Need >=2 valid results")
        return

    # 汇总统计
    print(f"\n{'='*60}")
    print("交叉验证汇总")
    print(f"{'='*60}")
    print(f"{'参数':<20s} {'Chip1':>10s} {'Chip2':>10s} {'Chip3':>10s} {'Mean±Std':>18s} {'CoV%':>8s}")
    print("-" * 70)

    for param, label in [('ARW', 'ARW (°/√h)'), ('BI', 'BI (°/s)'),
                          ('RRW', 'RRW ((°/s)/√h)'), ('R/Q', 'R/Q ratio')]:
        vals = [results[u][param] for u in sorted(results)]
        mean_v, std_v = np.mean(vals), np.std(vals, ddof=1)
        cov = std_v / mean_v * 100 if mean_v > 0 else 0
        val_strs = " ".join(f"{v:>10.3f}" for v in vals)
        print(f"{label:<20s} {val_strs}  {mean_v:>8.3f}±{std_v:>6.3f}  {cov:>6.1f}%")

    print(f"\n结论:")
    arw_cov = np.std([results[u]['ARW'] for u in sorted(results)]) / np.mean([results[u]['ARW'] for u in sorted(results)]) * 100
    rq_cov = np.std([results[u]['R/Q'] for u in sorted(results)]) / np.mean([results[u]['R/Q'] for u in sorted(results)]) * 100
    print(f"  ARW 跨芯片变异系数: {arw_cov:.1f}%")
    print(f"  R/Q 跨芯片变异系数: {rq_cov:.1f}%")
    if rq_cov < 30:
        print(f"  → R/Q 参数跨芯片稳定性良好 (CoV < 30%)")
    else:
        print(f"  → 建议按个体标定 R/Q")

    return results


if __name__ == "__main__":
    main()
