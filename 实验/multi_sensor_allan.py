#!/usr/bin/env python3
"""
P0-2: Multi-Sensor (3× MPU6050) Allan Cross-Validation
========================================================
Collects 2h static Allan data from 3 physical MPU6050 chips,
fits Allan coefficients, computes R/Q, and validates
cross-sensor parameter stability.

Usage:
  1. Connect MPU6050 #1 to STM32, run:
     python multi_sensor_allan.py --chip 1 --port COM16 --duration 7200
  2. Swap to MPU6050 #2, run same command with --chip 2
  3. Swap to MPU6050 #3, run same command with --chip 3
  4. Run analysis on all 3:
     python multi_sensor_allan.py --analyze

Output:
  - 3x 2h static CSV files
  - Allan variance curves (3 sensors overlaid)
  - Cross-validation RMSE heatmap
  - LaTeX table comparing ARW/BI/RRW/R/Q across units
"""

import numpy as np
import serial
import time
import os
import sys
import struct
import glob
import argparse
from datetime import datetime
from scipy import optimize

# ── Config ──
BAUD = 460800
FS = 100.0
DT = 0.01
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'multi_sensor_data')
os.makedirs(DATA_DIR, exist_ok=True)

ACCEL_SCALE = 16384.0
GYRO_SCALE = 131.0

FRAME_HEADER = bytes([0xAA, 0xDD])
FRAME_SIZE = 20


# ===================================================================
# Part A: Data Collection
# ===================================================================

def collect_static_data(port_name, chip_id, duration_s=7200):
    """
    Collect static gyro data for Allan variance analysis.
    Sensor must be stationary on optical table.
    duration_s = 7200 (2 hours) for full Allan analysis.
    """
    data = []
    start_time = time.time()

    try:
        with serial.Serial(port_name, BAUD, timeout=0.5) as ser:
            time.sleep(2)  # boot wait
            ser.reset_input_buffer()
            buf = b''
            last_report = start_time

            while time.time() - start_time < duration_s:
                if ser.in_waiting:
                    chunk = ser.read(ser.in_waiting)
                    buf += chunk

                    while len(buf) >= FRAME_SIZE:
                        idx = buf.find(FRAME_HEADER)
                        if idx < 0:
                            buf = buf[-50:]
                            break
                        if idx + FRAME_SIZE <= len(buf):
                            frame = buf[idx:idx+FRAME_SIZE]
                            vals = struct.unpack_from('<hhhhhh', frame, 2)
                            t_elapsed = time.time() - start_time
                            data.append((vals[0], vals[1], vals[2],
                                        vals[3], vals[4], vals[5],
                                        t_elapsed))
                            buf = buf[idx+FRAME_SIZE:]
                        else:
                            break

                # Report every 60s
                now = time.time()
                if now - last_report > 60:
                    elapsed = now - start_time
                    freq = len(data) / elapsed if elapsed > 0 else 0
                    print(f'  [{chip_id}] {elapsed/60:.0f}min / {duration_s/60:.0f}min  '
                          f'{len(data)} frames ({freq:.1f} Hz)')
                    last_report = now

                if ser.in_waiting == 0:
                    time.sleep(0.001)

    except Exception as e:
        print(f'  ERROR: {e}')
        return None

    return np.array(data)


def save_static_data(data, chip_id):
    fname = os.path.join(DATA_DIR, f'chip{chip_id}_static_2h.csv')
    header = 'ax,ay,az,gx,gy,gz,time_s'
    np.savetxt(fname, data, delimiter=',', header=header, comments='',
               fmt='%d,%d,%d,%d,%d,%d,%.6f')
    print(f'  Saved: {fname} ({len(data)} frames)')
    return fname


# ===================================================================
# Part B: Allan Variance Analysis
# ===================================================================

def compute_allan_variance(data, fs=FS):
    """Overlapping Allan variance (octave-spaced tau)."""
    x = np.asarray(data).ravel()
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

    tau = np.array(taus)
    sigma = np.array(sigmas)
    valid = np.isfinite(tau) & np.isfinite(sigma) & (sigma > 1e-16)
    return tau[valid], sigma[valid]


def fit_allan_coefficients(tau, sigma):
    """Fit ARW, BI, RRW from Allan std dev curve."""
    if len(tau) < 5:
        return None

    def model(t, N, B, K):
        return np.sqrt(N**2 / t + B**2 + K**2 * t / 3.0)

    # Initial guesses from slope analysis
    log_tau = np.log10(tau + 1e-16)
    log_sig = np.log10(sigma + 1e-16)

    short_mask = tau < np.median(tau) * 0.3
    if short_mask.sum() >= 3:
        p_short = np.polyfit(log_tau[short_mask], log_sig[short_mask], 1)
        N0 = 10.0 ** (p_short[1] + 0.5 * np.mean(log_tau[short_mask]))
        N0 = np.clip(N0, 0.001, 2.0)
    else:
        N0 = 0.05

    B0 = np.clip(np.min(sigma) * 0.664, 1e-8, 0.1)

    long_mask = tau > np.median(tau) * 3.0
    if long_mask.sum() >= 3:
        K0 = 10.0 ** (log_sig[long_mask][-1] - 0.5 * log_tau[long_mask][-1]) * np.sqrt(3.0)
        K0 = np.clip(K0, 0.0001, 2.0)
    else:
        K0 = 0.01

    try:
        popt, _ = optimize.curve_fit(
            model, tau, sigma, p0=[N0, B0, K0],
            bounds=([1e-6, 0, 1e-6], [10, 1, 10]), maxfev=20000)
        N, B, K = popt
        sigma_fit = model(tau, N, B, K)
        r2 = 1.0 - np.sum((sigma - sigma_fit)**2) / np.sum((sigma - np.mean(sigma))**2)
        return {
            'N': N, 'B': B, 'K': K,
            'ARW': N * 60,       # °/√h
            'BI': B,             # °/s
            'RRW': K * 60,       # (°/s)/√h
            'r_squared': r2,
        }
    except Exception:
        return {'ARW': 0, 'BI': 0, 'RRW': 0, 'r_squared': 0, 'error': True}


def compute_rq(allan_coeff, fs=FS):
    """Allan coefficients → Kalman R, Q."""
    N = allan_coeff['N'] if 'N' in allan_coeff else allan_coeff['ARW'] / 60.0
    K = allan_coeff['K'] if 'K' in allan_coeff else allan_coeff['RRW'] / 60.0
    R = N**2 / fs
    Q = K**2 / fs
    return {'R': R, 'Q': Q, 'R/Q': R / Q if Q > 1e-20 else float('inf')}


# ===================================================================
# Part C: Cross-Validation Analysis
# ===================================================================

def analyze_all_chips(chip_files):
    """Analyze all 3 chips and output comparison."""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
    plt.rcParams['axes.unicode_minus'] = False

    chip_results = {}
    colors = ['#E74C3C', '#3498DB', '#2ECC71']

    for chip_id, fname in chip_files.items():
        print(f'\nAnalyzing Chip {chip_id}...')
        try:
            data = np.genfromtxt(fname, delimiter=',', names=True,
                                deletechars='', encoding='utf-8')
        except Exception as e:
            print(f'  Error loading {fname}: {e}')
            continue

        # Use Z-axis gyro
        gz_raw = data['gz']
        gz_dps = gz_raw / GYRO_SCALE
        gz_dps = gz_dps[np.isfinite(gz_dps)]
        gz_dps = gz_dps - np.mean(gz_dps)

        print(f'  {len(gz_dps)} frames, std={np.std(gz_dps):.4f} °/s')

        tau, sigma = compute_allan_variance(gz_dps)
        if len(tau) < 5:
            print(f'  Too few Allan points')
            continue

        coeff = fit_allan_coefficients(tau, sigma)
        if coeff is None or coeff.get('error'):
            print(f'  Allan fit failed')
            continue

        rq = compute_rq(coeff)
        chip_results[chip_id] = {
            'tau': tau, 'sigma': sigma, 'allan': coeff, 'rq': rq,
            'gz': gz_dps
        }

        print(f'  ARW={coeff["ARW"]:.3f} °/√h  BI={coeff["BI"]:.4f} °/s  '
              f'RRW={coeff["RRW"]:.3f} (°/s)/√h')
        print(f'  R={rq["R"]:.4e}  Q={rq["Q"]:.4e}  R/Q={rq["R/Q"]:.3f}')
        print(f'  R²={coeff["r_squared"]:.4f}')

    if len(chip_results) < 2:
        print('Need at least 2 chips for comparison.')
        return chip_results

    # Cross-validation
    print(f'\n{"="*60}')
    print('Cross-Sensor R/Q Parameter Stability')
    print(f'{"="*60}')

    # Compute cross-validation heatmap
    chip_ids = sorted(chip_results.keys())
    n = len(chip_ids)
    matrix = np.eye(n)
    for i, ci in enumerate(chip_ids):
        for j, cj in enumerate(chip_ids):
            if i == j:
                matrix[i, j] = chip_results[ci]['rq']['R/Q']
            else:
                # Measure R/Q ratio deviation
                rqi = chip_results[ci]['rq']['R/Q']
                rqj = chip_results[cj]['rq']['R/Q']
                matrix[i, j] = abs(rqi - rqj) / rqi * 100  # % deviation

    print('\n  R/Q Deviation Matrix (%):')
    print(f'  {"":>12s}', end='')
    for cj in chip_ids:
        print(f'  Chip{cj:>8s}', end='')
    print()
    for i, ci in enumerate(chip_ids):
        print(f'  Chip{ci:>8s}  ', end='')
        for j in range(n):
            print(f'  {matrix[i,j]:8.2f}', end='')
        print()

    # FIGURE
    fig, axes = plt.subplots(2, 2, figsize=(14, 11))

    # Panel 1: Allan variance overlay
    ax1 = axes[0, 0]
    for idx, chip_id in enumerate(chip_ids):
        res = chip_results[chip_id]
        ax1.loglog(res['tau'], res['sigma'], '.-', color=colors[idx],
                  markersize=3, lw=1.5, alpha=0.8,
                  label=f'Chip {chip_id}')
        # Fit curve
        a = res['allan']
        if 'N' in a:
            tau_fine = np.logspace(np.log10(res['tau'][0]),
                                   np.log10(res['tau'][-1]), 200)
            sigma_fit = np.sqrt(a['N']**2 / tau_fine + a['B']**2 +
                               a['K']**2 * tau_fine / 3.0)
            ax1.loglog(tau_fine, sigma_fit, '--', color=colors[idx],
                      lw=1, alpha=0.5)
    ax1.set_xlabel('Cluster time τ (s)')
    ax1.set_ylabel('Allan std dev σ(τ) (°/s)')
    ax1.set_title('Allan Variance: 3 MPU6050 Units')
    ax1.legend(fontsize=9)
    ax1.grid(True, alpha=0.25, which='both')

    # Panel 2: ARW/BI/RRW bar chart
    ax2 = axes[0, 1]
    metrics = ['ARW\n(°/√h)', 'BI×100\n(°/s)', 'RRW\n((°/s)/√h)']
    x = np.arange(3)
    width = 0.2
    for i, chip_id in enumerate(chip_ids):
        a = chip_results[chip_id]['allan']
        vals = [a['ARW'], a['BI']*100, a['RRW']]
        bars = ax2.bar(x + i*width - width, vals, width, color=colors[i],
                      alpha=0.85, label=f'Chip {chip_id}')
        for bar, val in zip(bars, vals):
            ax2.text(bar.get_x() + bar.get_width()/2, bar.get_height()+0.02,
                    f'{val:.2f}', ha='center', fontsize=7, rotation=90, va='bottom')
    ax2.set_xticks(x)
    ax2.set_xticklabels(metrics)
    ax2.set_title('Noise Coefficients: Cross-Chip Comparison')
    ax2.legend(fontsize=8)
    ax2.grid(True, alpha=0.25, axis='y')

    # Panel 3: R/Q stability
    ax3 = axes[1, 0]
    rqs = [chip_results[ci]['rq']['R/Q'] for ci in chip_ids]
    rq_mean = np.mean(rqs)
    ax3.bar([f'Chip {ci}' for ci in chip_ids], rqs,
            color=colors[:len(chip_ids)], alpha=0.85, edgecolor='gray')
    ax3.axhline(rq_mean, color='gray', ls='--', lw=1.5, alpha=0.5,
               label=f'Mean R/Q = {rq_mean:.3f}')
    # ±30% zone
    ax3.axhspan(rq_mean*0.7, rq_mean*1.3, alpha=0.08, color='green',
               label='±30% robust zone')
    ax3.set_ylabel('R/Q Ratio')
    ax3.set_title(f'R/Q Parameter Stability\n'
                  f'CoV = {np.std(rqs)/np.mean(rqs)*100:.1f}%')
    ax3.legend(fontsize=8)
    ax3.grid(True, alpha=0.25, axis='y')

    # Panel 4: Cross-validation heatmap
    ax4 = axes[1, 1]
    im = ax4.imshow(matrix, cmap='RdYlGn_r', aspect='auto')
    ax4.set_xticks(range(n))
    ax4.set_xticklabels([f'Chip {ci}' for ci in chip_ids])
    ax4.set_yticks(range(n))
    ax4.set_yticklabels([f'Chip {ci}' for ci in chip_ids])
    ax4.set_title('Cross-Chip R/Q Deviation (%)\n'
                  f'Max deviation: {matrix.max():.1f}%')
    for i in range(n):
        for j in range(n):
            ax4.text(j, i, f'{matrix[i,j]:.1f}%', ha='center', va='center',
                    fontsize=11, fontweight='bold',
                    color='white' if i != j else 'black')
    plt.colorbar(im, ax=ax4, label='R/Q Deviation (%)', shrink=0.8)

    plt.suptitle('Three-Unit MPU6050 Cross-Validation\n'
                 'Allan Variance → R/Q Mapping → Parameter Stability',
                 fontsize=13, fontweight='bold')
    plt.tight_layout(rect=[0, 0, 1, 0.95])

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          'multi_sensor_data')
    fig.savefig(os.path.join(out_dir, 'multi_sensor_allan.pdf'), dpi=200,
               bbox_inches='tight')
    fig.savefig(os.path.join(out_dir, 'multi_sensor_allan.png'), dpi=200,
               bbox_inches='tight')
    plt.close()
    print(f'\nSaved: multi_sensor_allan.pdf/png')

    # LaTeX table
    print('\n% === LaTeX Table: Three-Unit Comparison ===')
    print(r'\begin{table}[htbp]')
    print(r'\centering')
    print(r'\caption{Three-unit MPU6050 Allan variance and R/Q comparison}')
    print(r'\label{tab:three_unit}')
    print(r'\small')
    print(r'\begin{tabular}{lcccc}')
    print(r'\toprule')
    print(r'Unit & ARW ($^{\circ}/\sqrt{\mathrm{h}}$) & '
          r'BI ($10^{-3}$ $^{\circ}$/s) & '
          r'RRW ($(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$) & R/Q \\')
    print(r'\midrule')
    for chip_id in chip_ids:
        a = chip_results[chip_id]['allan']
        r = chip_results[chip_id]['rq']
        print(f'  Chip {chip_id} & {a["ARW"]:.3f} & {a["BI"]*1000:.2f} & '
              f'{a["RRW"]:.3f} & {r["R/Q"]:.3f} \\\\')
    arws = [chip_results[ci]['allan']['ARW'] for ci in chip_ids]
    rrws = [chip_results[ci]['allan']['RRW'] for ci in chip_ids]
    print(r'\midrule')
    print(f'  CoV (\\%) & {np.std(arws)/np.mean(arws)*100:.1f} & — & '
          f'{np.std(rrws)/np.mean(rrws)*100:.1f} & '
          f'{np.std(rqs)/np.mean(rqs)*100:.1f} \\\\')
    print(r'\bottomrule')
    print(r'\end{tabular}')
    print(r'\end{table}')

    return chip_results


# ===================================================================
# MAIN
# ===================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Multi-Sensor MPU6050 Allan Cross-Validation')
    parser.add_argument('--chip', type=int, default=0,
                       help='Chip ID to collect (1, 2, or 3)')
    parser.add_argument('--port', type=str, default='COM16',
                       help='Serial port')
    parser.add_argument('--duration', type=int, default=7200,
                       help='Collection duration (s), default 7200=2h')
    parser.add_argument('--analyze', action='store_true',
                       help='Analyze all collected data')
    args = parser.parse_args()

    if args.analyze:
        # Find all collected data files
        files = sorted(glob.glob(os.path.join(DATA_DIR, 'chip*_static_2h.csv')))
        chip_files = {}
        for f in files:
            basename = os.path.basename(f)
            chip_id = int(basename.split('_')[0].replace('chip', ''))
            chip_files[chip_id] = f

        if len(chip_files) < 1:
            print(f'No data files found in {DATA_DIR}')
            print('Run collection first:')
            print('  python multi_sensor_allan.py --chip 1 --port COM16')
            print('  python multi_sensor_allan.py --chip 2 --port COM16')
            print('  python multi_sensor_allan.py --chip 3 --port COM16')
            return

        print(f'Found {len(chip_files)} chip data files:')
        for chip_id, f in chip_files.items():
            print(f'  Chip {chip_id}: {f}')

        analyze_all_chips(chip_files)
        return

    if args.chip < 1 or args.chip > 3:
        print('Specify --chip 1, 2, or 3')
        parser.print_help()
        return

    # Collection mode
    print('=' * 60)
    print(f'P0-2: Multi-Sensor Data Collection — Chip {args.chip}')
    print(f'  Port: {args.port}')
    print(f'  Duration: {args.duration}s ({args.duration/3600:.1f}h)')
    print(f'  Output: {DATA_DIR}')
    print('=' * 60)

    print(f'\n⚠  PREPARATION:')
    print(f'  1. Connect MPU6050 chip #{args.chip} to STM32')
    print(f'  2. Place sensor on optical table (stationary)')
    print(f'  3. USB-TTL connected to {args.port}')
    print(f'  4. No vibration, stable temperature')
    print(f'\nPress Enter to start {args.duration/3600:.1f}h collection...')

    data = collect_static_data(args.port, args.chip, args.duration)

    if data is not None and len(data) > 1000:
        fname = save_static_data(data, args.chip)
        print(f'\nChip {args.chip} data saved: {fname}')
        print(f'Total frames: {len(data)}')
        print(f'Actual duration: {data[-1,6]/3600:.2f}h')
        print(f'\nNext: Swap to next chip and run same command.')
    else:
        print(f'\nCollection FAILED for Chip {args.chip}.')


if __name__ == '__main__':
    main()
