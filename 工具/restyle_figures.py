#!/usr/bin/env python3
"""Regenerate all paper figures with scientific matplotlib style."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from pathlib import Path

# ====== Scientific rcParams ======
plt.rcParams.update({
    'font.family': 'serif',
    'font.serif': ['Times New Roman', 'STIXGeneral', 'DejaVu Serif'],
    'font.size': 10,
    'axes.labelsize': 11,
    'axes.titlesize': 12,
    'legend.fontsize': 8,
    'xtick.labelsize': 9,
    'ytick.labelsize': 9,
    'axes.linewidth': 0.8,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'xtick.direction': 'in',
    'ytick.direction': 'in',
    'xtick.major.size': 3.5,
    'ytick.major.size': 3.5,
    'xtick.major.width': 0.7,
    'ytick.major.width': 0.7,
    'grid.alpha': 0.12,
    'grid.linestyle': '--',
    'lines.linewidth': 1.2,
    'lines.markersize': 4,
    'figure.dpi': 300,
    'savefig.dpi': 300,
    'savefig.bbox': 'tight',
    'savefig.pad_inches': 0.05,
})

# Scientific color palette (Okabe-Ito, colorblind-friendly)
C = {'A': '#0072B2', 'B': '#009E73', 'C': '#F0E442',
     'SH': '#D55E00', 'IAE': '#CC79A7', 'FL': '#56B4E9',
     'accel': '#999999', 'empirical': '#D55E00', 'allan': '#0072B2', 'adaptive': '#009E73'}
LABEL = {'A': 'A: Empirical', 'B': 'B: Allan-Opt', 'C': 'C: Adaptive'}

ACCEL_SCALE, GYRO_SCALE, DT = 16384.0, 131.0, 0.01
BASE = Path(__file__).parent.parent
OUT = BASE / '论文' / 'figures'
DATA = BASE / '实验'

def load_raw(path):
    data = np.load(str(path))
    ts = data[:, 0]
    ax = data[:, 1] / ACCEL_SCALE
    ay = data[:, 2] / ACCEL_SCALE
    az = data[:, 3] / ACCEL_SCALE
    gx = data[:, 4] / GYRO_SCALE
    gy = data[:, 5] / GYRO_SCALE
    gz = data[:, 6] / GYRO_SCALE
    pitch = np.degrees(np.arctan2(-ax, np.sqrt(ay**2 + az**2)))
    roll  = np.degrees(np.arctan2(ay, az))
    mag   = np.sqrt(ax**2 + ay**2 + az**2)
    n = len(ts)
    return ts, ax, ay, az, gx, gy, gz, pitch, roll, mag, n

class KF:
    def __init__(s, R, Q): s.R, s.Q, s.a, s.P = R, Q, 0.0, 1.0
    def up(s, acc, gyro):
        s.a += gyro * DT; s.P += s.Q
        K = s.P / (s.P + s.R); s.a += K * (acc - s.a); s.P *= (1 - K)
        return s.a

# ================================================================
# FIG 1: closed_loop_comparison — 4-panel KF+PID
# ================================================================
def fig_closed_loop():
    ts, ax, ay, az, gx, gy, gz, pitch, roll, mag, n = load_raw(DATA / 'closed_loop_data.npy')

    results = {}
    for name, p_ in [('A', KF(0.1, 0.001)), ('B', KF(1.01e-4, 1.11e-4)),
                     ('C', KF(1.01e-4, 1.11e-4))]:
        pe = np.array([p_.up(pitch[i], gy[i]) for i in range(n)])
        re = np.array([p_.up(roll[i], gx[i]) for i in range(n)])
        results[name] = {'pe': pe, 're': re}

    # PID simulation
    def pid_ctrl(est, acc):
        Kp, Ki, Kd = 2.0, 0.0, 0.5
        integral, prev_err = 0.0, 0.0
        ctrl = np.zeros(n)
        for i in range(n):
            e = -est[i]; integral += e * DT
            d = (e - prev_err) / DT; prev_err = e
            ctrl[i] = Kp*e + Ki*integral + Kd*d
        resp = np.corrcoef(np.abs(ctrl), np.abs(acc))[0, 1]
        return ctrl, resp

    t0, t1 = int(n*0.05), int(n*0.85)
    tp = ts[t0:t1]

    fig, axes = plt.subplots(2, 2, figsize=(13, 9))
    fig.suptitle('KF-PID Closed-Loop Validation', fontweight='bold', fontsize=14)

    for row, ax_name in enumerate(['pitch', 'roll']):
        acc = pitch if ax_name == 'pitch' else roll
        ests = {n: r['pe' if ax_name=='pitch' else 're'] for n, r in results.items()}

        # Left: KF estimate
        ax = axes[row, 0]
        ax.plot(tp, acc[t0:t1], color=C['accel'], alpha=0.5, lw=0.6, label='Accel Obs.')
        for name in ['A', 'B', 'C']:
            ax.plot(tp, ests[name][t0:t1], color=C[name.lower()+'llan' if name=='B' else 'empirical' if name=='A' else 'adaptive'],
                    lw=1.1, label=LABEL[name])
        ax.set_ylabel(f'{ax_name.title()} [$^\\circ$]')
        ax.legend(fontsize=7, frameon=True, fancybox=False, edgecolor='#ddd')
        ax.grid(True); ax.set_title(f'{ax_name.title()}: KF Estimate')

        # Right: PID
        ax = axes[row, 1]
        for name in ['A', 'B', 'C']:
            ctrl, resp = pid_ctrl(ests[name], acc)
            rmse = np.sqrt(np.mean((ests[name] - acc)**2))
            clr = C['empirical'] if name == 'A' else C['allan'] if name == 'B' else C['adaptive']
            ax.plot(tp, ctrl[t0:t1], color=clr, lw=1.0, alpha=0.85,
                    label=f'{LABEL[name]} (rmse={rmse:.3f}$^\\circ$, resp={resp:.3f})')
        ax.set_ylabel('PID Output')
        ax.legend(fontsize=6.5, frameon=True, fancybox=False, edgecolor='#ddd')
        ax.grid(True); ax.set_title(f'{ax_name.title()}: PID Control (setpoint=$0^\\circ$)')

    for row in [0, 1]:
        for col in [0, 1]:
            if col == 0: axes[row, col].set_xlabel('Time [s]')

    plt.tight_layout(); fig.savefig(OUT/'closed_loop_comparison.pdf'); plt.close(fig)
    print('[OK] closed_loop_comparison.pdf')

# ================================================================
# FIG 2: adaptive_Q_trigger
# ================================================================
def fig_adaptive_Q():
    ts, ax, ay, az, gx, gy, gz, pitch, roll, mag, n = load_raw(DATA / 'shake_data.npy')

    kf_fix, kf_adp = KF(1.01e-4, 1.11e-4), KF(1.01e-4, 1.11e-4)
    p_fix = np.array([kf_fix.up(pitch[i], gy[i]) for i in range(n)])

    p_adp, Qh, buf = np.zeros(n), np.zeros(n), []
    for i in range(n):
        buf.append(float(mag[i]))
        if len(buf) > 10: buf.pop(0)
        if len(buf) == 10:
            v = float(np.var(buf))
            kf_adp.Q = 1.11e-4 * (1.0 + 9.0 * min(1.0, max(0, v - 0.3) / 0.3)) if v > 0.3 else 1.11e-4
        Qh[i] = kf_adp.Q; p_adp[i] = kf_adp.up(pitch[i], gy[i])

    rmse_fix = np.sqrt(np.mean((p_fix - pitch)**2))
    rmse_adp = np.sqrt(np.mean((p_adp - pitch)**2))
    q_pct = np.sum(Qh > 1.5e-4) / n * 100
    q_mx = np.max(Qh) / 1.11e-4

    t0, t1 = int(n*0.02), int(n*0.9)
    tp = ts[t0:t1]

    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(9, 7), sharex=True)
    fig.suptitle('Adaptive $Q$ Trigger Validation: Vigorous Shaking', fontweight='bold', fontsize=13)

    ax1.plot(tp, pitch[t0:t1], color=C['accel'], alpha=0.5, lw=0.6, label='Accel Pitch')
    ax1.plot(tp, p_fix[t0:t1], color=C['empirical'], lw=1.2, label=f'Fixed KF (RMSE={rmse_fix:.3f}$^\\circ$)')
    ax1.plot(tp, p_adp[t0:t1], color=C['adaptive'], lw=1.2, label=f'Adaptive KF (RMSE={rmse_adp:.3f}$^\\circ$)')
    ax1.set_ylabel('Pitch [$^\\circ$]'); ax1.legend(fontsize=7, frameon=True, fancybox=False, edgecolor='#ddd')
    ax1.grid(True); ax1.set_title('Pitch Estimate')

    ax2.plot(tp, mag[t0:t1], color='#663399', lw=0.8)
    ax2.axhline(1.0, color='k', ls='--', alpha=0.3, lw=0.8)
    ax2.set_ylabel('Accel. Mag. [g]'); ax2.grid(True)
    ax2.set_title('Acceleration Magnitude (Trigger Source)')

    ax3.plot(tp, Qh[t0:t1], color=C['allan'], lw=1.0)
    ax3.axhline(1.11e-4, color='k', ls='--', alpha=0.3, lw=0.8, label='$Q$ baseline')
    ax3.set_ylabel('$Q$'); ax3.set_xlabel('Time [s]'); ax3.legend(fontsize=7)
    ax3.grid(True)
    ax3.set_title(f'Adaptive $Q$ (Triggered {q_pct:.0f}%, Max. {q_mx:.1f}$\\times$ baseline)')

    plt.tight_layout(); fig.savefig(OUT/'adaptive_Q_trigger.pdf'); plt.close(fig)
    print(f'[OK] adaptive_Q_trigger.pdf (Q triggered {q_pct:.0f}%, max {q_mx:.1f}x)')

# ================================================================
# RUN
# ================================================================
if __name__ == '__main__':
    print('Regenerating figures with scientific style...\n')
    fig_closed_loop()
    fig_adaptive_Q()
    print(f'\n[DONE] Figures saved to {OUT.resolve()}')
