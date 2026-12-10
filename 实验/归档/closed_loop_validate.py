#!/usr/bin/env python3
"""KF-PID Closed-Loop Validation — record MPU6050 raw data, run 3 KF params, compare PID control."""

import sys, time, struct, argparse, numpy as np
from pathlib import Path
from dataclasses import dataclass

try:
    import serial, serial.tools.list_ports
except ImportError:
    print("[ERR] pip install pyserial")
    sys.exit(1)

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ACCEL_SCALE, GYRO_SCALE = 16384.0, 131.0
DT = 0.01  # 100Hz
PID = (2.0, 0.0, 0.5)  # Kp, Ki, Kd

# B/C use cleaned per-axis Allan values (2026-10-06).
# Pitch channel driven by gyro Y (GY): R=2.857e-7, Q=6.577e-8
# Roll  channel driven by gyro X (GX): R=3.511e-7, Q=1.597e-7
PARAM_SETS = {
    "A_Empirical":  {"R": 0.1,    "Q": 0.001},
    "B_AllanOpt":   {"R_pitch": 2.857e-7, "Q_pitch": 6.577e-8,
                     "R_roll":  3.511e-7, "Q_roll":  1.597e-7},
    "C_Adaptive":   {"R_pitch": 2.857e-7, "Q_pitch": 6.577e-8,
                     "R_roll":  3.511e-7, "Q_roll":  1.597e-7, "beta_max": 10},
}
LABELS = {"A_Empirical": "A:Empirical", "B_AllanOpt": "B:Allan-Opt", "C_Adaptive": "C:Adaptive"}
COLORS = {"A_Empirical": "#e74c3c", "B_AllanOpt": "#2ecc71", "C_Adaptive": "#3498db"}


def crc16(data):
    c = 0xFFFF
    for b in data:
        c ^= (b << 8) & 0xFFFF
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c & 0xFFFF


def record(port, baud, duration):
    ser = serial.Serial(port, baud, timeout=0.1)
    ser.reset_input_buffer()
    frames, buf = [], bytearray()
    t0 = time.time()
    last_rpt = t0
    last_n = 0
    print(f"[REC] Recording {duration}s...")
    while time.time() - t0 < duration:
        c = ser.read(ser.in_waiting or 1)
        if c: buf.extend(c)
        while len(buf) >= 20:
            if struct.unpack('>H', buf[0:2])[0] == 0xAADD:
                f = bytes(buf[:20])
                if crc16(f[:18]) == struct.unpack('<H', f[18:20])[0]:
                    ax, ay, az = struct.unpack('<3h', f[6:12])
                    gx, gy, gz = struct.unpack('<3h', f[12:18])
                    frames.append([time.time()-t0, ax, ay, az, gx, gy, gz])
                    buf = buf[20:]
                    continue
            buf = buf[1:]
        now = time.time()
        if now - last_rpt >= 1.0:
            n = len(frames)
            print(f"  [{n/100:4.0f}s] frames={n:5d}  fps={(n-last_n)/(now-last_rpt):.0f}")
            last_rpt, last_n = now, n
    ser.close()
    if not frames:
        print("[ERR] No frames!"); sys.exit(1)
    data = np.array(frames, dtype=np.float64)
    data[:, 0] -= data[0, 0]
    print(f"[REC] {len(frames)} frames saved.")
    return data


class GyroKF:
    def __init__(self, R, Q):
        self.R, self.Q, self.dt = R, Q, DT
        self.a, self.P = 0.0, 1.0
    def update(self, acc_ang, gyro_rate):
        self.a += gyro_rate * self.dt
        self.P += self.Q
        K = self.P / (self.P + self.R)
        self.a += K * (acc_ang - self.a)
        self.P *= (1.0 - K)
        return self.a


class AdaptiveGyroKF(GyroKF):
    def __init__(self, R, Q_base, beta_max=10):
        super().__init__(R, Q_base)
        self.Qb, self.bm = Q_base, beta_max
        self.buf = []
    def update(self, acc_ang, gyro_rate, acc_mag=0):
        self.buf.append(acc_mag)
        if len(self.buf) > 10: self.buf.pop(0)
        if len(self.buf) == 10:
            v = float(np.var(self.buf))
            self.Q = self.Qb * (1.0 + (self.bm-1)*min(1.0, max(0, v-0.3)/0.3)) if v > 0.3 else self.Qb
        return super().update(acc_ang, gyro_rate)


@dataclass
class PIDState:
    integral: float = 0.0
    prev_err: float = 0.0


def pid_run(s, meas, sp, kp, ki, kd):
    e = sp - meas
    s.integral += e * DT
    d = (e - s.prev_err) / DT
    s.prev_err = e
    return kp*e + ki*s.integral + kd*d


def analyze(data, out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    ts = data[:, 0]
    ax_g, ay_g, az_g = data[:, 1]/ACCEL_SCALE, data[:, 2]/ACCEL_SCALE, data[:, 3]/ACCEL_SCALE
    gx, gy, gz = data[:, 4]/GYRO_SCALE, data[:, 5]/GYRO_SCALE, data[:, 6]/GYRO_SCALE

    acc_pitch = np.degrees(np.arctan2(-ax_g, np.sqrt(ay_g**2+az_g**2)))
    acc_roll  = np.degrees(np.arctan2(ay_g, az_g))
    acc_mag   = np.sqrt(ax_g**2 + ay_g**2 + az_g**2)
    n = len(ts)

    res = {}
    print(f"\n[KF] Pitch std={np.std(acc_pitch):.2f}deg  Roll std={np.std(acc_roll):.2f}deg")
    if np.std(acc_pitch) < 2 and np.std(acc_roll) < 2:
        print("[WARN] Sensor was nearly stationary. Re-run with tilting!")

    # Filter
    for name, p in PARAM_SETS.items():
        if name == "A_Empirical":
            Rp, Qp = p["R"], p["Q"]
            Rr, Qr = p["R"], p["Q"]
        else:
            Rp, Qp = p["R_pitch"], p["Q_pitch"]
            Rr, Qr = p["R_roll"], p["Q_roll"]
        if name == "C_Adaptive":
            kf_p = AdaptiveGyroKF(Rp, Qp, p["beta_max"])
            kf_r = AdaptiveGyroKF(Rr, Qr, p["beta_max"])
        else:
            kf_p = GyroKF(Rp, Qp)
            kf_r = GyroKF(Rr, Qr)
        pe = np.zeros(n); re = np.zeros(n)
        for i in range(1, n):
            if name == "C_Adaptive":
                pe[i] = kf_p.update(acc_pitch[i], gy[i], acc_mag[i])
                re[i] = kf_r.update(acc_roll[i],  gx[i], acc_mag[i])
            else:
                pe[i] = kf_p.update(acc_pitch[i], gy[i])
                re[i] = kf_r.update(acc_roll[i],  gx[i])
        res[name] = {"pe": pe, "re": re}
        pr = np.sqrt(np.mean((pe-acc_pitch)**2))
        rr = np.sqrt(np.mean((re-acc_roll)**2))
        print(f"  {name:14s}  Pitch KF RMSE={pr:.4f}deg  Roll KF RMSE={rr:.4f}deg")

    # PID
    Kp, Ki, Kd = PID
    pid_res = {}
    for name in res:
        for ax_name, est, acc in [("pitch", res[name]["pe"], acc_pitch), ("roll", res[name]["re"], acc_roll)]:
            ps = PIDState()
            ctrl = np.array([pid_run(ps, est[i], 0, Kp, Ki, Kd) for i in range(n)])
            resp = np.corrcoef(np.abs(ctrl), np.abs(acc))[0, 1]
            if np.isnan(resp): resp = 0.0
            pid_res[f"{name}_{ax_name}"] = {"ctrl": ctrl, "kf_rmse": np.sqrt(np.mean((est-acc)**2)), "resp": resp}

    # Table
    print(f"\n{'='*75}")
    print(f"{'Param Set':<14} {'Pitch KF RMSE':>14} {'Roll KF RMSE':>14} {'Pitch Resp':>11} {'Roll Resp':>11}")
    print(f"{'-'*75}")
    for name in PARAM_SETS:
        pr = pid_res[f"{name}_pitch"]["kf_rmse"]
        rr = pid_res[f"{name}_roll"]["kf_rmse"]
        pp = pid_res[f"{name}_pitch"]["resp"]
        rp = pid_res[f"{name}_roll"]["resp"]
        print(f"{name:<14} {pr:14.4f} {rr:14.4f} {pp:11.4f} {rp:11.4f}")
    a_p = pid_res["A_Empirical_pitch"]["kf_rmse"]
    b_p = pid_res["B_AllanOpt_pitch"]["kf_rmse"]
    a_r = pid_res["A_Empirical_roll"]["kf_rmse"]
    b_r = pid_res["B_AllanOpt_roll"]["kf_rmse"]
    print(f"\nAllan vs Empirical: Pitch {a_p/b_p:.2f}x  Roll {a_r/b_r:.2f}x")

    # Save table
    with open(out/"closed_loop_table.md", 'w') as f:
        f.write("# KF-PID Closed-Loop Results\n\n")
        f.write("| Param | Pitch KF RMSE | Roll KF RMSE | Pitch Resp | Roll Resp |\n")
        f.write("|---|---|---|---|---|\n")
        for name in PARAM_SETS:
            f.write(f"| {name} | {pid_res[f'{name}_pitch']['kf_rmse']:.4f} | {pid_res[f'{name}_roll']['kf_rmse']:.4f} | {pid_res[f'{name}_pitch']['resp']:.4f} | {pid_res[f'{name}_roll']['resp']:.4f} |\n")
        f.write(f"\n**Improvement**: Allan vs Empirical — Pitch {a_p/b_p:.2f}x, Roll {a_r/b_r:.2f}x\n")

    # Plot
    t0, t1 = max(0, int(n*0.05)), min(n, int(n*0.85))
    tp = ts[t0:t1]

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle("KF-PID Closed-Loop Validation", fontsize=14, fontweight='bold')

    for row, ax_name in enumerate(["pitch", "roll"]):
        acc = acc_pitch if ax_name == "pitch" else acc_roll
        ylbl = f"{ax_name.title()} (deg)"

        # KF estimate
        ax = axes[row, 0]
        ax.plot(tp, acc[t0:t1], 'gray', alpha=0.4, lw=0.5, label='Accel Obs')
        for name in PARAM_SETS:
            est = res[name]["pe"] if ax_name == "pitch" else res[name]["re"]
            ax.plot(tp, est[t0:t1], COLORS[name], lw=1.2, label=LABELS[name])
        ax.set_ylabel(ylbl); ax.legend(fontsize=8); ax.grid(alpha=0.3)
        ax.set_title(f'{ax_name.title()}: KF Estimate')

        # PID output
        ax = axes[row, 1]
        for name in PARAM_SETS:
            key = f"{name}_{ax_name}"
            ax.plot(tp, pid_res[key]["ctrl"][t0:t1], COLORS[name], lw=1.0, alpha=0.8,
                    label=f'{LABELS[name]} (rmse={pid_res[key]["kf_rmse"]:.3f}, resp={pid_res[key]["resp"]:.3f})')
        ax.set_ylabel('PID Out'); ax.legend(fontsize=7); ax.grid(alpha=0.3)
        ax.set_title(f'{ax_name.title()}: PID Control (setpoint=0)')

    plt.tight_layout()
    fig.savefig(out/"closed_loop_comparison.pdf", dpi=150, bbox_inches='tight')
    plt.close(fig)

    # Overview
    fig2, axes2 = plt.subplots(3, 1, figsize=(14, 10), sharex=True)
    fig2.suptitle("Closed-Loop Data Overview", fontsize=14, fontweight='bold')
    axes2[0].plot(ts, acc_pitch, 'gray', alpha=0.5, lw=0.5, label='Pitch'); axes2[0].plot(ts, acc_roll, 'orange', alpha=0.5, lw=0.5, label='Roll')
    axes2[0].set_ylabel('deg'); axes2[0].legend(); axes2[0].grid(alpha=0.3); axes2[0].set_title('Accel Angles')
    axes2[1].plot(ts, gx, label='GX', alpha=0.7, lw=0.6); axes2[1].plot(ts, gy, label='GY', alpha=0.7, lw=0.6); axes2[1].plot(ts, gz, label='GZ', alpha=0.7, lw=0.6)
    axes2[1].set_ylabel('deg/s'); axes2[1].legend(); axes2[1].grid(alpha=0.3); axes2[1].set_title('Gyro')
    axes2[2].plot(ts, acc_mag, 'purple', lw=0.6); axes2[2].axhline(1.0, color='k', ls='--', alpha=0.3)
    axes2[2].set_ylabel('g'); axes2[2].set_xlabel('Time (s)'); axes2[2].grid(alpha=0.3); axes2[2].set_title('Accel Magnitude')
    plt.tight_layout()
    fig2.savefig(out/"closed_loop_overview.pdf", dpi=150, bbox_inches='tight')
    plt.close(fig2)

    print(f"\n[DONE] Results saved to {out}/")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", "-p", default="COM16")
    p.add_argument("--duration", "-d", type=int, default=30)
    p.add_argument("--output", "-o", default="experiments/closed_loop_data.npy")
    p.add_argument("--result-dir", "-r", default="experiments/closed_loop_results")
    p.add_argument("--analyze-only", "-a", default=None)
    args = p.parse_args()

    if args.analyze_only:
        data = np.load(args.analyze_only)
    else:
        print(f"\n{'#'*55}")
        print(f"#  KF-PID Closed-Loop Experiment")
        print(f"#  Port: {args.port}  Duration: {args.duration}s")
        print(f"{'#'*55}")
        print(f"\n[Protocol]")
        print(f"  1. Hold sensor level for 5s")
        print(f"  2. Tilt PITCH (Y-axis) 5x: quick tilt 20-40deg, hold 2s, return")
        print(f"  3. Tilt ROLL  (X-axis) 5x: quick tilt 20-40deg, hold 2s, return")
        print(f"  4. Hold still until end")
        print(f"\n  Starting in 5s...")
        for i in range(5, 0, -1):
            print(f"  {i}..."); time.sleep(1)
        print(f"  [GO] Tilt the sensor now!")
        data = record(args.port, 460800, args.duration)
        np.save(args.output, data)

    analyze(data, args.result_dir)


if __name__ == "__main__":
    main()
