#!/usr/bin/env python3
"""
Pitch通道卡尔曼滤波对比实验
=============================
通过串口接收stm32mpu6050下位机的原始6轴数据(FRAME_RAW_6AXIS),
离线运行4组卡尔曼滤波 + Sage-Husa, 对比pitch估计性能。

帧格式 (20字节):
  [0-1]: 0xAADD 帧头
  [2]:   负载长度=18
  [3-4]: 序列号(LE, 15bit)
  [5]:   保留
  [6-11]: accel[3] int16 LE (ax, ay, az)
  [12-17]: gyro[3] int16 LE (gx, gy, gz)
  [18-19]: CRC16-CCITT (LE)

MPU6050配置: Accel ±2g (16384 LSB/g), Gyro ±250dps (131 LSB/(dps))
"""

import serial
import struct
import numpy as np
from pathlib import Path
import time
import sys
import matplotlib.pyplot as plt
from collections import deque

# ============ 配置 ============
COM_PORT = "COM11"
BAUDRATE = 460800
ACCEL_LSB_PER_G = 16384.0   # ±2g
GYRO_LSB_PER_DPS = 131.0    # ±250dps
SAMPLE_RATE = 100           # Hz

# Kalman参数组
# A: 经验默认, B: Allan固定优化, C: Allan自适应Q, D: 纯积分
PARAM_GROUPS = {
    'A': {'name': '经验默认',    'R': 0.1,      'Q': 0.001,    'adaptive': False},
    'B': {'name': 'Allan固定',   'R': 0.000101, 'Q': 0.000111, 'adaptive': False},
    'C': {'name': 'Allan自适应', 'R': 0.000101, 'Q': 0.000111, 'adaptive': True},
    'D': {'name': '纯陀螺积分',  'R': 0.1,      'Q': 0.001,    'pure_gyro': True},
}

# 自适应Q参数
Q_SCALE_MAX = 10.0
MOTION_THRESHOLD = 0.3
ACC_WINDOW_SIZE = 10

# Sage-Husa参数
SAGE_B = 0.98


def crc16(data: bytes) -> int:
    """CRC16-CCITT (matches STM32 firmware)"""
    crc = 0xFFFF
    for b in data:
        crc ^= (b << 8)
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x1021
            else:
                crc <<= 1
            crc &= 0xFFFF
    return crc


def parse_frame(buf: bytes):
    """Parse a FRAME_RAW_6AXIS binary frame. Returns (ax, ay, az, gx, gy, gz) or None."""
    if len(buf) < 20:
        return None
    if buf[0] != 0xAA or buf[1] != 0xDD:
        return None

    # Verify CRC over header + payload (bytes 0-17, total 18 bytes)
    expected_crc = struct.unpack('<H', buf[18:20])[0]
    if crc16(buf[:18]) != expected_crc:
        return None

    # Parse int16 LE values
    ax, ay, az = struct.unpack('<hhh', buf[6:12])
    gx, gy, gz = struct.unpack('<hhh', buf[12:18])
    return ax, ay, az, gx, gy, gz


def compute_pitch(ax_raw, ay_raw, az_raw):
    """Pitch from accelerometer (degrees). Range [-90, +90]."""
    ax_g = ax_raw / ACCEL_LSB_PER_G
    ay_g = ay_raw / ACCEL_LSB_PER_G
    az_g = az_raw / ACCEL_LSB_PER_G
    return np.arctan2(-ax_g, np.sqrt(ay_g**2 + az_g**2)) * 180.0 / np.pi


def compute_roll(ax_raw, ay_raw, az_raw):
    """Roll from accelerometer (degrees). Range [-180, +180]."""
    ax_g = ax_raw / ACCEL_LSB_PER_G
    ay_g = ay_raw / ACCEL_LSB_PER_G
    az_g = az_raw / ACCEL_LSB_PER_G
    return np.arctan2(ay_g, az_g) * 180.0 / np.pi


def run_kalman_scalar(gyro_rate_dps, acc_angle, dt, R, Q, adaptive=False,
                      acc_mag_history=None):
    """
    Scalar Kalman filter for pitch angle.

    Returns:
        kalman_angle: array of filtered angles
        Q_history: array of Q values used (only meaningful for adaptive)
    """
    N = len(gyro_rate_dps)
    x = 0.0          # state: pitch angle
    P = 0.1          # error covariance
    kalman_angle = np.zeros(N)
    Q_history = np.zeros(N)

    for k in range(N):
        Qk = Q

        if adaptive and acc_mag_history is not None:
            # Compute sliding variance of acceleration magnitude
            start = max(0, k - ACC_WINDOW_SIZE + 1)
            window = acc_mag_history[start:k+1]
            if len(window) >= 2:
                acc_var = np.var(window)
            else:
                acc_var = 0.0

            if acc_var > MOTION_THRESHOLD:
                ratio = min(1.0, (acc_var - MOTION_THRESHOLD) / MOTION_THRESHOLD)
                Qk = Q * (1.0 + (Q_SCALE_MAX - 1.0) * ratio)

        # Prediction: integrate gyro
        x_pred = x + gyro_rate_dps[k] * dt
        P_pred = P + Qk

        # Update: incorporate accelerometer observation
        innovation = acc_angle[k] - x_pred
        # Angle wrapping to [-180, 180]
        if innovation > 180.0:
            innovation -= 360.0
        elif innovation < -180.0:
            innovation += 360.0

        K = P_pred / (P_pred + R)
        x = x_pred + K * innovation

        # Normalize to [-180, 180]
        if x > 180.0:
            x -= 360.0
        elif x < -180.0:
            x += 360.0

        P = (1.0 - K) * P_pred

        kalman_angle[k] = x
        Q_history[k] = Qk

    return kalman_angle, Q_history


def run_pure_gyro(gyro_rate_dps, dt):
    """Pure gyro integration (no Kalman filter)."""
    N = len(gyro_rate_dps)
    angle = np.zeros(N)
    for k in range(1, N):
        angle[k] = angle[k-1] + gyro_rate_dps[k] * dt
    return angle


def run_sage_husa(gyro_rate_dps, acc_angle, dt, R0=0.000101, Q0=0.000111, b=0.98):
    """Sage-Husa adaptive Kalman filter (scalar)."""
    N = len(gyro_rate_dps)
    x = 0.0
    P = 0.1
    R_k = R0
    Q_k = Q0
    kalman_angle = np.zeros(N)
    Q_history = np.zeros(N)
    R_history = np.zeros(N)

    for k in range(N):
        # Prediction
        x_pred = x + gyro_rate_dps[k] * dt
        P_pred = P + Q_k

        # Innovation
        innovation = acc_angle[k] - x_pred
        if innovation > 180.0:
            innovation -= 360.0
        elif innovation < -180.0:
            innovation += 360.0

        # Kalman gain
        K = P_pred / (P_pred + R_k)
        x = x_pred + K * innovation

        if x > 180.0:
            x -= 360.0
        elif x < -180.0:
            x += 360.0

        P = (1.0 - K) * P_pred

        # Sage-Husa online estimation
        d_k = (1.0 - b) / (1.0 - b**(k+1))
        R_k = max(1e-6, (1.0 - d_k) * R_k + d_k * (innovation**2 - P_pred))
        Q_k = max(1e-8, (1.0 - d_k) * Q_k + d_k * ((K * innovation)**2))

        kalman_angle[k] = x
        Q_history[k] = Q_k
        R_history[k] = R_k

    return kalman_angle, Q_history, R_history


class SerialReader:
    """Read and parse binary frames from serial port."""

    def __init__(self, port, baudrate):
        self.port = port
        self.baudrate = baudrate
        self.ser = None
        self.buf = bytearray()

    def open(self):
        self.ser = serial.Serial(self.port, self.baudrate, timeout=1.0)
        self.buf = bytearray()

    def close(self):
        if self.ser:
            self.ser.close()

    def read_frame(self, timeout=2.0):
        """
        Read one valid FRAME_RAW_6AXIS. Returns parsed data or None on timeout.
        """
        deadline = time.time() + timeout
        while time.time() < deadline:
            # Read available bytes
            if self.ser.in_waiting:
                chunk = self.ser.read(self.ser.in_waiting)
                self.buf.extend(chunk)

            # Search for frame header 0xAADD
            while len(self.buf) >= 20:
                # Find header
                idx = self.buf.find(b'\xAA\xDD')
                if idx < 0:
                    # No header found, keep last byte (it might be AA)
                    if self.buf[-1] == 0xAA:
                        self.buf = self.buf[-1:]
                    else:
                        self.buf = bytearray()
                    break

                if idx > 0:
                    # Discard bytes before header
                    self.buf = self.buf[idx:]

                if len(self.buf) < 20:
                    break

                # Try to parse
                result = parse_frame(self.buf[:20])
                self.buf = self.buf[20:]
                if result is not None:
                    return result

            time.sleep(0.001)

        return None


def capture_data(duration_sec=30):
    """Capture raw data from serial for given duration."""
    print(f"[*] Opening {COM_PORT} at {BAUDRATE} bps...")
    reader = SerialReader(COM_PORT, BAUDRATE)
    reader.open()
    print("[*] Connected. Capturing data...")

    data = {
        't': [], 'ax': [], 'ay': [], 'az': [],
        'gx': [], 'gy': [], 'gz': [],
        'pitch_acc': [], 'roll_acc': [],
    }

    start_time = time.time()
    last_print = start_time
    frame_count = 0

    try:
        while time.time() - start_time < duration_sec:
            frame = reader.read_frame(timeout=0.5)
            if frame is None:
                continue

            ax, ay, az, gx, gy, gz = frame
            elapsed = time.time() - start_time

            data['t'].append(elapsed)
            data['ax'].append(ax)
            data['ay'].append(ay)
            data['az'].append(az)
            data['gx'].append(gx)
            data['gy'].append(gy)
            data['gz'].append(gz)
            data['pitch_acc'].append(compute_pitch(ax, ay, az))
            data['roll_acc'].append(compute_roll(ax, ay, az))

            frame_count += 1
            if time.time() - last_print > 2.0:
                pitch = data['pitch_acc'][-1]
                print(f"  [{elapsed:.0f}s] frames={frame_count} "
                      f"pitch={pitch:.1f}°")
                last_print = time.time()

    except KeyboardInterrupt:
        print("\n[*] Capture interrupted by user.")
    finally:
        reader.close()

    print(f"[*] Captured {frame_count} frames in {time.time()-start_time:.1f}s "
          f"({frame_count/(time.time()-start_time):.1f} Hz effective)")

    # Convert to numpy arrays
    for key in data:
        data[key] = np.array(data[key])

    return data


def run_all_filters(data):
    """Run all Kalman filter variants on captured data."""
    dt = 1.0 / SAMPLE_RATE
    N = len(data['t'])

    # Gyro rate in dps: use Y-axis for pitch
    gyro_rate_dps = data['gy'] / GYRO_LSB_PER_DPS  # deg/s

    # Accelerometer pitch angle (observation)
    acc_angle = data['pitch_acc']  # degrees

    # Acceleration magnitude for adaptive Q
    acc_mag = np.sqrt(
        (data['ax']/ACCEL_LSB_PER_G)**2 +
        (data['ay']/ACCEL_LSB_PER_G)**2 +
        (data['az']/ACCEL_LSB_PER_G)**2
    )

    results = {}

    for key, cfg in PARAM_GROUPS.items():
        print(f"[*] Running filter {key} ({cfg['name']})...")

        if cfg.get('pure_gyro'):
            pitch_est = run_pure_gyro(gyro_rate_dps, dt)
            Q_hist = np.zeros(N)
        elif cfg.get('adaptive'):
            pitch_est, Q_hist = run_kalman_scalar(
                gyro_rate_dps, acc_angle, dt,
                R=cfg['R'], Q=cfg['Q'], adaptive=True,
                acc_mag_history=acc_mag
            )
        else:
            pitch_est, Q_hist = run_kalman_scalar(
                gyro_rate_dps, acc_angle, dt,
                R=cfg['R'], Q=cfg['Q'], adaptive=False
            )

        # Compute metrics
        rmse_vs_acc = np.sqrt(np.mean((pitch_est - acc_angle)**2))

        results[key] = {
            'name': cfg['name'],
            'pitch_est': pitch_est,
            'Q_hist': Q_hist,
            'rmse_vs_acc': rmse_vs_acc,
        }

    # Sage-Husa
    print("[*] Running Sage-Husa adaptive filter...")
    sh_pitch, sh_Q, sh_R = run_sage_husa(gyro_rate_dps, acc_angle, dt)
    sh_rmse = np.sqrt(np.mean((sh_pitch - acc_angle)**2))
    results['SH'] = {
        'name': 'Sage-Husa',
        'pitch_est': sh_pitch,
        'Q_hist': sh_Q,
        'R_hist': sh_R,
        'rmse_vs_acc': sh_rmse,
    }

    return results


def plot_results(data, results, save_dir=None):
    """Plot pitch estimation results."""
    t = data['t']
    fig, axes = plt.subplots(3, 1, figsize=(14, 12), sharex=True)

    # Panel 1: Pitch estimates (all filters vs accelerometer)
    ax = axes[0]
    ax.plot(t, data['pitch_acc'], 'gray', alpha=0.5, linewidth=0.5,
            label='Accel pitch (observation)')
    colors = {'A': '#1f77b4', 'B': '#ff7f0e', 'C': '#2ca02c', 'D': '#d62728'}
    for key in ['A', 'B', 'C', 'D']:
        res = results[key]
        ax.plot(t, res['pitch_est'], colors[key], linewidth=1.2,
                label=f"{key} ({res['name']})")
    # Sage-Husa
    ax.plot(t, results['SH']['pitch_est'], '#9467bd', linewidth=1.2,
            label='SH (Sage-Husa)')
    ax.set_ylabel('Pitch angle (°)')
    ax.legend(loc='best', fontsize=8, ncol=3)
    ax.set_title('Pitch estimation: Kalman filter variants vs accelerometer observation')
    ax.grid(True, alpha=0.3)

    # Panel 2: Zoom on convergence (first 200 samples)
    ax = axes[1]
    n_zoom = min(200, len(t))
    ax.plot(t[:n_zoom], data['pitch_acc'][:n_zoom], 'gray', alpha=0.5,
            linewidth=0.5, label='Accel pitch')
    for key in ['A', 'B', 'C', 'D']:
        res = results[key]
        ax.plot(t[:n_zoom], res['pitch_est'][:n_zoom], colors[key],
                linewidth=1.5, label=f"{key} ({res['name']})")
    ax.plot(t[:n_zoom], results['SH']['pitch_est'][:n_zoom], '#9467bd',
            linewidth=1.5, label='SH (Sage-Husa)')
    ax.set_ylabel('Pitch angle (°)')
    ax.set_title('Startup convergence (first ~2s)')
    ax.legend(loc='best', fontsize=8, ncol=3)
    ax.grid(True, alpha=0.3)

    # Panel 3: Q value evolution
    ax = axes[2]
    ax.plot(t, results['B']['Q_hist'], colors['B'], linewidth=0.8,
            label='B (Allan fixed Q)')
    ax.plot(t, results['C']['Q_hist'], colors['C'], linewidth=1.0,
            label='C (Allan adaptive Q)')
    ax.plot(t, results['SH']['Q_hist'], '#9467bd', linewidth=0.8,
            label='SH (Sage-Husa Q)')
    ax.set_ylabel('Q value')
    ax.set_xlabel('Time (s)')
    ax.set_title('Process noise covariance Q: online estimation comparison')
    ax.legend(loc='best', fontsize=8)
    ax.grid(True, alpha=0.3)
    ax.set_yscale('log')

    plt.tight_layout()

    if save_dir:
        fig.savefig(Path(save_dir) / 'pitch_comparison.png', dpi=150,
                    bbox_inches='tight')
        print(f"[*] Plot saved to {save_dir}/pitch_comparison.png")

    plt.show()


def print_summary(results):
    """Print summary statistics."""
    print("\n" + "=" * 70)
    print("Pitch Kalman Filter Comparison Summary")
    print("=" * 70)
    print(f"{'Filter':<6} {'Name':<16} {'RMSE vs Accel (°)':<18}")
    print("-" * 45)
    for key in ['A', 'B', 'C', 'D', 'SH']:
        res = results[key]
        print(f"  {key:<4} {res['name']:<16} {res['rmse_vs_acc']:<18.3f}")

    # Q statistics
    print(f"\n{'Filter':<6} {'Q mean':<14} {'Q max':<14} {'Q min':<14}")
    print("-" * 50)
    for key in ['A', 'B', 'C', 'SH']:
        q = results[key]['Q_hist']
        print(f"  {key:<4} {np.mean(q):<14.6f} {np.max(q):<14.6f} {np.min(q):<14.6f}")

    if 'R_hist' in results['SH']:
        r = results['SH']['R_hist']
        print(f"\nSage-Husa R: mean={np.mean(r):.6f} max={np.max(r):.6f} min={np.min(r):.6f}")


def save_csv(data, results, save_dir):
    """Save captured data and filter results to CSV."""
    path = Path(save_dir)
    path.mkdir(parents=True, exist_ok=True)

    # Build CSV rows
    header = ['t', 'ax', 'ay', 'az', 'gx', 'gy', 'gz',
              'pitch_acc', 'roll_acc',
              'kf_A_pitch', 'kf_B_pitch', 'kf_C_pitch', 'kf_D_pitch',
              'kf_SH_pitch', 'Q_C', 'Q_SH', 'R_SH']

    N = len(data['t'])
    rows = []
    for i in range(N):
        row = [
            data['t'][i],
            data['ax'][i], data['ay'][i], data['az'][i],
            data['gx'][i], data['gy'][i], data['gz'][i],
            data['pitch_acc'][i], data['roll_acc'][i],
            results['A']['pitch_est'][i],
            results['B']['pitch_est'][i],
            results['C']['pitch_est'][i],
            results['D']['pitch_est'][i],
            results['SH']['pitch_est'][i],
            results['C']['Q_hist'][i],
            results['SH']['Q_hist'][i],
            results['SH']['R_hist'][i] if 'R_hist' in results['SH'] else 0,
        ]
        rows.append(row)

    import csv
    csv_path = path / 'pitch_experiment_data.csv'
    with open(csv_path, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)

    print(f"[*] Data saved to {csv_path}")


def main():
    import argparse
    parser = argparse.ArgumentParser(description='Pitch Kalman filter experiment')
    parser.add_argument('--duration', type=int, default=30,
                        help='Capture duration in seconds (default: 30)')
    parser.add_argument('--no-plot', action='store_true',
                        help='Disable interactive plots')
    parser.add_argument('--csv-only', type=str, default=None,
                        help='Process existing CSV instead of capturing')
    parser.add_argument('--save', type=str, default='experiments/data/pitch',
                        help='Output directory')
    args = parser.parse_args()

    if args.csv_only:
        print(f"[*] Loading data from {args.csv_only}")
        import pandas as pd
        df = pd.read_csv(args.csv_only)
        data = {col: df[col].to_numpy() for col in df.columns}
    else:
        print("=" * 60)
        print("Pitch Kalman Filter Experiment")
        print("=" * 60)
        print(f"\nExperiment protocol:")
        print(f"  1. Sensor flat on desk → pitch ≈ 0°")
        print(f"  2. After 3s, tilt sensor to ~30° pitch")
        print(f"  3. Hold for ~5s")
        print(f"  4. Return to ~0°")
        print(f"  5. Repeat 2-3 more times")
        print(f"\nStarting {args.duration}s capture in 2 seconds...")
        time.sleep(2)

        data = capture_data(duration_sec=args.duration)

    if len(data['t']) < 50:
        print("[ERROR] Too few data points. Check serial connection.")
        return 1

    print(f"\n[*] Running Kalman filters on {len(data['t'])} data points...")
    results = run_all_filters(data)

    print_summary(results)

    save_dir = args.save
    save_csv(data, results, save_dir)

    if not args.no_plot:
        import matplotlib
        matplotlib.use('TkAgg')
        plot_results(data, results, save_dir)

    print("\n[*] Experiment complete.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
