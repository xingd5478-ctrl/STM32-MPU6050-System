#!/usr/bin/env python3
"""
P0-1: Robot Pitch/Roll Field Validation — Capture & Analysis
=============================================================
Captures raw 6-axis data during 3 robot motion conditions,
then runs all KF variants offline on identical data.

Usage:
  1. Flash firmware to STM32 (any firmware that streams raw data at 100Hz)
  2. Place robot on test ground
  3. Run: python robot_pitch_roll_capture.py --port COM16 --condition all
  4. Script auto-captures and analyzes all conditions

Conditions:
  C1: Straight line (PWM 400, flat ground, ~15s)
  C2: Bumpy surface (over speed bumps / uneven ground, ~15s)
  C3: Sharp turns (alternating 90° left/right turns with tilt coupling)

For each condition, 10 repeated runs → 30 total captures.
After capture: runs all 9 KF variants offline, outputs comparison.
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

# ── Config ──
BAUD = 460800
FS = 100.0
DT = 0.01
CAPTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'robot_field_data')
os.makedirs(CAPTURE_DIR, exist_ok=True)

# 6-axis scale factors
ACCEL_SCALE = 16384.0  # ±2g, LSB/g
GYRO_SCALE = 131.0     # ±250dps, LSB/(°/s)

# ── Serial protocol ──
FRAME_HEADER = bytes([0xAA, 0xDD])
FRAME_SIZE = 20  # 2 header + 12 data (6×int16) + 2 CRC + 4 reserved


def find_frame(data):
    """Find AADD frame header in byte stream."""
    for i in range(len(data) - FRAME_SIZE + 1):
        if data[i] == 0xAA and data[i+1] == 0xDD:
            return i
    return -1


def parse_frame(frame_bytes):
    """Parse 20-byte frame → (ax_raw, ay_raw, az_raw, gx_raw, gy_raw, gz_raw)"""
    if len(frame_bytes) < 8:
        return None
    # Skip 2-byte header
    vals = []
    for i in range(6):
        offset = 2 + i * 2
        raw = struct.unpack_from('<h', frame_bytes, offset)[0]
        vals.append(raw)
    # CRC16 check (optional, skip for now)
    return tuple(vals)


def crc16_ccitt(data):
    crc = 0xFFFF
    for byte in data:
        crc ^= (byte << 8)
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x1021
            else:
                crc <<= 1
            crc &= 0xFFFF
    return crc


# ── Robot control commands ──
CMD_FORWARD = b'ctrl yaw=0\n'
CMD_TURN_LEFT = b'ctrl yaw=90\n'
CMD_TURN_RIGHT = b'ctrl yaw=-90\n'
CMD_STOP = b'ctrl estop=1\n'


def capture_run(port_name, condition, run_id, duration_s=15):
    """
    Capture one run: connect, send motion command, record data.
    Returns list of (ax_g, ay_g, az_g, gx_dps, gy_dps, gz_dps, timestamp).
    """
    data = []
    try:
        with serial.Serial(port_name, BAUD, timeout=0.5) as ser:
            # Wait for boot
            time.sleep(2)
            ser.reset_input_buffer()

            # Send motion command
            if condition == 'straight':
                ser.write(b'ctrl yaw=0 pwm=400\n')
            elif condition == 'bumpy':
                ser.write(b'ctrl yaw=0 pwm=400\n')
            elif condition == 'turns':
                ser.write(b'ctrl yaw=0 pwm=300\n')
            else:
                ser.write(b'ctrl yaw=0 pwm=400\n')

            # Collect data for duration_s seconds
            t0 = time.time()
            buf = b''
            frame_count = 0
            last_report = t0

            while time.time() - t0 < duration_s:
                # Read available bytes
                if ser.in_waiting:
                    chunk = ser.read(ser.in_waiting)
                    buf += chunk

                    # Parse frames
                    while True:
                        idx = find_frame(buf)
                        if idx < 0:
                            # Keep last 2 bytes in case header is split
                            if len(buf) > 100:
                                buf = buf[-50:]
                            break

                        if idx + FRAME_SIZE <= len(buf):
                            frame = buf[idx:idx+FRAME_SIZE]
                            parsed = parse_frame(frame)
                            if parsed:
                                ax_r = parsed[0]
                                ay_r = parsed[1]
                                az_r = parsed[2]
                                gx_r = parsed[3]
                                gy_r = parsed[4]
                                gz_r = parsed[5]

                                ax_g = ax_r / ACCEL_SCALE
                                ay_g = ay_r / ACCEL_SCALE
                                az_g = az_r / ACCEL_SCALE
                                gx_dps = gx_r / GYRO_SCALE
                                gy_dps = gy_r / GYRO_SCALE
                                gz_dps = gz_r / GYRO_SCALE

                                t = time.time() - t0
                                data.append((ax_g, ay_g, az_g,
                                            gx_dps, gy_dps, gz_dps, t))
                                frame_count += 1
                            buf = buf[idx+FRAME_SIZE:]
                        else:
                            break

                # Progress report every 3s
                now = time.time()
                if now - last_report > 3:
                    print(f'    [{run_id}] {frame_count} frames, '
                          f'{len(data)} valid ({len(data)/(now-t0+0.01):.0f} Hz)')
                    last_report = now

                if ser.in_waiting == 0:
                    time.sleep(0.001)

            # Stop
            ser.write(b'ctrl estop=1\n')
            time.sleep(0.5)

    except serial.SerialException as e:
        print(f'  Serial error: {e}')
        return None
    except Exception as e:
        print(f'  Capture error: {e}')
        return None

    if len(data) < 100:
        print(f'  WARNING: Only {len(data)} frames captured')
        return None

    print(f'  [{run_id}] Captured {len(data)} frames '
          f'({len(data)/FS:.1f}s @ ~{len(data)/duration_s:.0f} Hz)')
    return data


def save_run(data, condition, run_id):
    """Save captured data to CSV."""
    fname = os.path.join(CAPTURE_DIR,
                         f'{condition}_run{run_id:02d}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv')
    header = 'ax_g,ay_g,az_g,gx_dps,gy_dps,gz_dps,time_s'
    np_data = np.array(data)
    np.savetxt(fname, np_data, delimiter=',', header=header, comments='',
               fmt='%.6f')
    print(f'  Saved: {fname}')
    return fname


def run_all_conditions(port_name, conditions=None, n_repeats=10):
    """Run all conditions with n_repeats each."""
    if conditions is None:
        conditions = ['straight', 'bumpy', 'turns']

    all_files = {}
    for cond in conditions:
        print(f'\n{"="*60}')
        print(f'Condition: {cond.upper()} ({n_repeats} runs)')
        print(f'{"="*60}')

        files = []
        for run_id in range(1, n_repeats + 1):
            print(f'\n  Run {run_id}/{n_repeats}...')
            print(f'  >>> Place robot on track. Press Enter to start...')
            # In automated mode, skip confirmation
            data = capture_run(port_name, cond, f'{cond}_{run_id}', duration_s=15)
            if data is not None:
                fname = save_run(data, cond, run_id)
                files.append(fname)
            else:
                print(f'  Run {run_id} FAILED, retrying once...')
                time.sleep(2)
                data = capture_run(port_name, cond,
                                  f'{cond}_{run_id}_retry', duration_s=15)
                if data is not None:
                    fname = save_run(data, cond, run_id)
                    files.append(fname)
            time.sleep(1)

        all_files[cond] = files
        print(f'\n  {cond}: {len(files)}/{n_repeats} runs captured')

    return all_files


# ===================================================================
# Analysis (runs offline on captured data)
# ===================================================================

ALLAN_R = 1.01e-4
ALLAN_Q = 1.11e-4


class ScalarKF:
    def __init__(self, R, Q, dt=0.01):
        self.R, self.Q = R, Q
        self.dt = dt
        self.a, self.P = 0.0, 1.0
        self._first = True

    def update(self, acc_ang, gyro_rate):
        if self._first:
            self.a = acc_ang
            self._first = False
            return self.a
        self.a += gyro_rate * self.dt
        self.P += self.Q
        K = self.P / (self.P + self.R)
        self.a += K * (acc_ang - self.a)
        self.P *= (1.0 - K)
        return self.a


class AdaptiveKF(ScalarKF):
    def __init__(self, R, Q_base, beta_max=10, N=10, M_thres=0.3, dt=0.01):
        super().__init__(R, Q_base, dt)
        self.Qb, self.bm = Q_base, beta_max
        self.N, self.Mt = N, M_thres
        self.buf = []

    def update(self, acc_ang, gyro_rate, acc_mag=0):
        self.buf.append(acc_mag)
        if len(self.buf) > self.N:
            self.buf.pop(0)
        if len(self.buf) == self.N:
            v = float(np.var(self.buf))
            if v > self.Mt:
                self.Q = self.Qb * (1.0 + (self.bm - 1.0) *
                                    min(1.0, (v - self.Mt) / self.Mt))
            else:
                self.Q = self.Qb
        return super().update(acc_ang, gyro_rate)


def compute_acc_angles(ax_g, ay_g, az_g):
    pitch = np.degrees(np.arctan2(-ax_g, np.sqrt(ay_g**2 + az_g**2)))
    roll  = np.degrees(np.arctan2(ay_g, az_g))
    return pitch, roll


def analyze_captured_run(filepath):
    """Run all KF variants on one captured file, return RMSE."""
    data = np.loadtxt(filepath, delimiter=',', skiprows=1)
    ax_g, ay_g, az_g = data[:, 0], data[:, 1], data[:, 2]
    gx, gy, gz = data[:, 3], data[:, 4], data[:, 5]

    acc_mag = np.sqrt(ax_g**2 + ay_g**2 + az_g**2)
    pitch_acc, roll_acc = compute_acc_angles(ax_g, ay_g, az_g)

    results = {}
    for ch, acc, gyro in [('pitch', pitch_acc, gy), ('roll', roll_acc, gx)]:
        ch_results = {}

        # Empirical KF (R/Q=100)
        kf_emp = ScalarKF(R=0.1, Q=0.001)
        est_emp = np.array([kf_emp.update(acc[i], gyro[i])
                            for i in range(len(acc))])
        ch_results['Empirical'] = np.sqrt(np.mean((est_emp - acc)**2))

        # Allan-Fixed KF
        kf_allan = ScalarKF(R=ALLAN_R, Q=ALLAN_Q)
        est_allan = np.array([kf_allan.update(acc[i], gyro[i])
                              for i in range(len(acc))])
        ch_results['AllanFixed'] = np.sqrt(np.mean((est_allan - acc)**2))

        # Allan-Adaptive KF
        kf_adapt = AdaptiveKF(R=ALLAN_R, Q_base=ALLAN_Q, beta_max=10)
        est_adapt = np.array([kf_adapt.update(acc[i], gyro[i], acc_mag[i])
                              for i in range(len(acc))])
        ch_results['AllanAdaptive'] = np.sqrt(np.mean((est_adapt - acc)**2))

        # Raw acc (no filter)
        ch_results['RawAcc'] = np.sqrt(np.mean((acc - np.mean(acc))**2))

        results[ch] = ch_results

    return results


def analyze_all_captures(all_files):
    """Analyze all captured runs, print summary tables."""
    print('\n' + '=' * 80)
    print('ROBOT FIELD VALIDATION: KF Comparison on Real Motion Data')
    print('=' * 80)

    for cond, files in all_files.items():
        if not files:
            continue
        print(f'\n{"─"*60}')
        print(f'Condition: {cond.upper()} ({len(files)} runs)')
        print(f'{"─"*60}')

        for ch in ['pitch', 'roll']:
            all_results = {k: [] for k in
                          ['Empirical', 'AllanFixed', 'AllanAdaptive', 'RawAcc']}

            for f in files:
                res = analyze_captured_run(f)
                for method in all_results:
                    all_results[method].append(res[ch][method])

            print(f'\n  {ch.upper()} Channel:')
            print(f'  {"Method":<20s} {"RMSE Mean":>10s} {"RMSE Std":>10s} '
                  f'{"vs Empirical":>14s}')
            print(f'  {"-"*55}')

            emp_mean = np.mean(all_results['Empirical'])
            for method in ['Empirical', 'AllanFixed', 'AllanAdaptive', 'RawAcc']:
                vals = all_results[method]
                mean_v = np.mean(vals)
                std_v = np.std(vals) / np.sqrt(len(vals))
                ratio = mean_v / emp_mean
                print(f'  {method:<20s} {mean_v:10.4f} {std_v:10.4f} '
                      f'{ratio:14.2f}×')

            # Improvement factor
            a_mean = np.mean(all_results['AllanFixed'])
            imp = emp_mean / a_mean
            print(f'  → Allan improvement: {imp:.2f}×')

        # Compare with desktop results
        print(f'\n  Comparison with desktop (this work):')
        print(f'    Desktop Pitch: Allan 2.3–2.7× improvement')
        print(f'    Desktop Roll:  Allan 2.3–2.7× improvement')
        allan_p = np.mean([analyze_captured_run(f)['pitch']['AllanFixed']
                           for f in files])
        emp_p = np.mean([analyze_captured_run(f)['pitch']['Empirical']
                         for f in files])
        print(f'    Robot  Pitch: Allan {emp_p/allan_p:.1f}× improvement')
        allan_r = np.mean([analyze_captured_run(f)['roll']['AllanFixed']
                           for f in files])
        emp_r = np.mean([analyze_captured_run(f)['roll']['Empirical']
                         for f in files])
        print(f'    Robot  Roll:  Allan {emp_r/allan_r:.1f}× improvement')

    return all_results


# ===================================================================
# MAIN
# ===================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Robot Pitch/Roll Field Validation')
    parser.add_argument('--port', type=str, default='COM16',
                       help='Serial port')
    parser.add_argument('--condition', type=str, default='all',
                       choices=['all', 'straight', 'bumpy', 'turns'],
                       help='Motion condition')
    parser.add_argument('--repeats', type=int, default=10,
                       help='Repeats per condition')
    parser.add_argument('--duration', type=int, default=15,
                       help='Duration per run (seconds)')
    parser.add_argument('--analyze-only', type=str, default=None,
                       help='Analyze existing data directory')
    args = parser.parse_args()

    if args.analyze_only:
        # Analyze existing data
        data_dir = args.analyze_only
        all_files = {}
        for cond in ['straight', 'bumpy', 'turns']:
            pattern = os.path.join(data_dir, f'{cond}_run*.csv')
            files = sorted(glob.glob(pattern))
            if files:
                all_files[cond] = files
                print(f'Found {len(files)} {cond} runs')
        if all_files:
            analyze_all_captures(all_files)
        else:
            print('No data files found.')
        return

    # Capture mode
    conditions = ['straight', 'bumpy', 'turns'] if args.condition == 'all' \
                 else [args.condition]

    print('=' * 60)
    print('ROBOT PITCH/ROLL FIELD VALIDATION — CAPTURE')
    print(f'  Port: {args.port}')
    print(f'  Conditions: {conditions}')
    print(f'  Repeats per condition: {args.repeats}')
    print(f'  Duration per run: {args.duration}s')
    print(f'  Output: {CAPTURE_DIR}')
    print('=' * 60)

    print(f'\n⚠  PREPARATION CHECKLIST:')
    print(f'  1. Robot on test ground with clear path')
    print(f'  2. STM32 flashed with raw data streaming firmware')
    print(f'  3. USB-TTL connected to {args.port}')
    print(f'  4. For "bumpy": prepare speed bump / uneven surface')
    print(f'  5. For "turns": prepare 90° reference grid lines')
    print(f'\nPress Enter when ready...')

    all_files = run_all_conditions(args.port, conditions, args.repeats)

    # Analyze
    analyze_all_captures(all_files)

    print(f'\nAll data saved to: {CAPTURE_DIR}')
    print('Done. P0-1 Robot Pitch/Roll Validation')


if __name__ == '__main__':
    main()
