#!/usr/bin/env python3
"""
Adaptive KF Frequency Response Analysis
========================================
Analyzes how beta_max (upper bound on Q) controls the KF's
equivalent cutoff frequency, noise bandwidth, and phase lag.

Key insight: the KF with adaptive Q is equivalent to a
variable-bandwidth low-pass filter. beta_max directly sets
the maximum bandwidth. The ISS stability threshold corresponds
to the point where the KF bandwidth exceeds the signal bandwidth
of physical interest.
"""

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy import signal
import os

plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

import os
_PROJECT = os.path.dirname(os.path.abspath(__file__))
while not os.path.exists(os.path.join(_PROJECT, ".git")):
    _PROJECT = os.path.dirname(_PROJECT)
PROJECT = _PROJECT
OUT = os.path.join(PROJECT, '论文', '深度分析', 'outputs')
os.makedirs(OUT, exist_ok=True)

# 路线甲清洗后口径：Pitch 通道（GY）R/Q = 4.34
R_ALLAN = 2.857e-7
Q_ALLAN = 6.577e-8
DT = 0.01
FS = 100.0


def kf_bode(beta_max, R, Q_base, dt=DT, n_freqs=500):
    """
    Compute equivalent KF frequency response for given beta_max.

    The scalar KF in steady state converges to:
      K_ss = sqrt(beta_max * Q_base) / (sqrt(beta_max * Q_base) + sqrt(R))

    The closed-loop transfer function from measurement z to estimate x_hat:
      G(z) = K_ss / (1 - (1-K_ss) * z^{-1})

    This is a 1st-order IIR low-pass filter with:
      alpha = K_ss (filter coefficient)
      fc = alpha / (2*pi*dt) (approximate cutoff frequency for small alpha)
      3dB bandwidth = fs * alpha / (2*pi) (Hz)

    Returns: dict with frequency response data
    """
    Q_eff = beta_max * Q_base
    K_ss = np.sqrt(Q_eff) / (np.sqrt(Q_eff) + np.sqrt(R))

    # Equivalent 1st-order LPF coefficient
    alpha = K_ss
    fc_hz = alpha / (2 * np.pi * dt)  # Hz, approximate

    # Discrete transfer function: H(z) = alpha / (1 - (1-alpha)*z^{-1})
    b = [alpha]
    a = [1, -(1 - alpha)]

    # Frequency response
    freqs_hz = np.logspace(-2, np.log10(FS/2), n_freqs)
    w, h = signal.freqz(b, a, worN=2*np.pi*freqs_hz/FS)

    # Find -3dB cutoff
    mag_db = 20 * np.log10(np.abs(h) + 1e-15)
    idx_3db = np.argmin(np.abs(mag_db + 3.0))
    fc_3db = freqs_hz[idx_3db] if idx_3db < len(freqs_hz) else fc_hz

    # Noise bandwidth (equivalent rectangular bandwidth)
    # NBW = integral(|H(f)|^2) / |H(0)|^2
    h2 = np.abs(h)**2
    from scipy.integrate import trapezoid
    nbw_hz = trapezoid(h2, freqs_hz) / h2[0] if h2[0] > 1e-15 else fc_3db

    return {
        'beta_max': beta_max, 'K_ss': K_ss, 'alpha': alpha,
        'fc_hz': fc_hz, 'fc_3db': fc_3db, 'nbw_hz': nbw_hz,
        'freqs_hz': freqs_hz, 'mag_db': mag_db, 'phase_deg': np.angle(h, deg=True),
        'b': b, 'a': a,
    }


def compute_step_response(beta_max, R, Q_base, dt=DT, n_steps=200):
    """Step response of equivalent KF filter"""
    Q_eff = beta_max * Q_base
    K_ss = np.sqrt(Q_eff) / (np.sqrt(Q_eff) + np.sqrt(R))
    alpha = K_ss
    b = [alpha]; a = [1, -(1-alpha)]

    # Unit step
    t = np.arange(n_steps) * dt
    u = np.ones(n_steps)
    u[0] = 0  # start at t=0+

    y = signal.lfilter(b, a, u)
    return t, y, alpha


def main():
    print('=' * 70)
    print('Adaptive KF Frequency Response Analysis')
    print('=' * 70)

    # Sweep beta_max
    betas = [1, 2, 3, 5, 10, 20, 50, 100, 328, 500]
    bode_results = {}
    step_results = {}

    print('\n  beta_max |  K_ss  |  fc_3dB (Hz) |  BW/FS (%) |  Regime')
    print('  ' + '-'*60)
    for beta in betas:
        br = kf_bode(beta, R_ALLAN, Q_ALLAN)
        bode_results[beta] = br
        t_s, y_s, alpha_s = compute_step_response(beta, R_ALLAN, Q_ALLAN)
        step_results[beta] = (t_s, y_s, alpha_s)

        bw_pct = br['nbw_hz'] / FS * 100
        if beta <= 11:
            regime = 'Robust'
        elif beta <= 328:
            regime = 'Adaptive'
        else:
            regime = 'Divergent'
        print(f'  {beta:>8}  | {br["K_ss"]:.4f} |  {br["fc_3db"]:.3f} Hz  |  '
              f'{bw_pct:.1f}%  |  {regime}')

    # ======== FIGURE ========
    fig = plt.figure(figsize=(20, 12))
    gs = fig.add_gridspec(2, 3, hspace=0.35, wspace=0.35)

    # Panel 1: Bode magnitude
    ax = fig.add_subplot(gs[0, 0])
    cmap = plt.cm.RdYlGn_r
    for beta in betas:
        br = bode_results[beta]
        color_idx = np.interp(np.log10(beta), [0, np.log10(500)], [0, 1])
        ax.semilogx(br['freqs_hz'], br['mag_db'], color=cmap(color_idx), lw=1.5,
                   alpha=0.8, label=f'beta={beta}' if beta <= 20 or beta >= 328 else '')
    ax.axhline(-3, color='gray', ls='--', alpha=0.3, lw=0.5)
    ax.set_xlabel('Frequency (Hz)'); ax.set_ylabel('Magnitude (dB)')
    ax.set_title('(a) KF Equivalent Frequency Response (Bode Magnitude)\n'
                 f'beta_max controls bandwidth: 1->{bode_results[1]["fc_3db"]:.3f}Hz, '
                 f'100->{bode_results[100]["fc_3db"]:.2f}Hz')
    ax.legend(fontsize=6, loc='lower left'); ax.grid(True, alpha=0.25)

    # Panel 2: Bode phase
    ax = fig.add_subplot(gs[0, 1])
    for beta in betas:
        br = bode_results[beta]
        color_idx = np.interp(np.log10(beta), [0, np.log10(500)], [0, 1])
        ax.semilogx(br['freqs_hz'], br['phase_deg'], color=cmap(color_idx), lw=1.5, alpha=0.8)
    ax.axhline(-45, color='gray', ls='--', alpha=0.3, lw=0.5)
    ax.set_xlabel('Frequency (Hz)'); ax.set_ylabel('Phase (deg)')
    ax.set_title('(b) KF Equivalent Phase Response\n'
                 'All beta_max values: 1st-order LPF (-90deg max)')
    ax.grid(True, alpha=0.25)

    # Panel 3: fc_3dB vs beta_max
    ax = fig.add_subplot(gs[0, 2])
    beta_dense = np.logspace(0, 3, 200)
    fc_dense = []
    for beta in beta_dense:
        K_ss = np.sqrt(beta*Q_ALLAN) / (np.sqrt(beta*Q_ALLAN) + np.sqrt(R_ALLAN))
        alpha = K_ss
        fc_dense.append(alpha / (2*np.pi*DT))

    ax.semilogx(beta_dense, fc_dense, 'k-', lw=2)
    ax.axvline(11, color='#2ECC71', ls='--', lw=1.5,
              label='beta_crit (Robust/Adaptive) = 11')
    ax.axvline(328, color='#E74C3C', ls='--', lw=1.5,
              label='beta_crit (Adaptive/Divergent) = 328')
    ax.axhline(FS/2, color='gray', ls=':', lw=1, alpha=0.5,
              label=f'Nyquist: {FS/2:.0f} Hz')

    # Mark beta_max=10 (chosen)
    fc_10 = bode_results[10]['fc_3db']
    ax.scatter(10, fc_10, color='#3498DB', s=150, zorder=10, edgecolors='black')
    ax.annotate(f'Chosen: beta=10\nfc={fc_10:.2f}Hz',
               xy=(10, fc_10), xytext=(30, fc_10*2),
               fontsize=9, arrowprops=dict(arrowstyle='->', color='#3498DB'))

    ax.set_xlabel('beta_max'); ax.set_ylabel('3dB Cutoff Frequency (Hz)')
    ax.set_title('(c) Cutoff Frequency vs beta_max\n'
                 f'beta=10 -> fc={fc_10:.2f}Hz, beta=328 -> fc={fc_dense[np.argmin(np.abs(beta_dense-328))]:.1f}Hz')
    ax.legend(fontsize=7); ax.grid(True, alpha=0.25)

    # Panel 4: Noise bandwidth vs beta_max
    ax = fig.add_subplot(gs[1, 0])
    nbw_betas = [1, 3, 5, 10, 20, 50, 100, 328]
    nbw_vals = [bode_results[b]['nbw_hz'] for b in nbw_betas]
    nbw_bw = [bode_results[b]['nbw_hz']/FS*100 for b in nbw_betas]
    colors_nbw = [cmap(np.interp(np.log10(b), [0, np.log10(500)], [0, 1])) for b in nbw_betas]
    ax.bar(range(len(nbw_betas)), nbw_vals, color=colors_nbw, alpha=0.85, edgecolor='gray')
    ax.set_xticks(range(len(nbw_betas)))
    ax.set_xticklabels([f'{b}' for b in nbw_betas])
    ax.set_xlabel('beta_max'); ax.set_ylabel('Noise Bandwidth (Hz)')
    ax.set_title('(d) Equivalent Noise Bandwidth\n'
                 f'beta=1: {nbw_vals[0]:.3f}Hz ({nbw_bw[0]:.1f}% FS) -> '
                 f'beta=328: {nbw_vals[-1]:.1f}Hz ({nbw_bw[-1]:.1f}% FS)')
    ax.grid(True, alpha=0.25, axis='y')

    # Panel 5: Step response
    ax = fig.add_subplot(gs[1, 1])
    for beta in [1, 5, 10, 20, 50, 100]:
        t_s, y_s, _ = step_results[beta]
        color_idx = np.interp(np.log10(beta), [0, np.log10(500)], [0, 1])
        ax.plot(t_s, y_s, color=cmap(color_idx), lw=1.8, alpha=0.85,
               label=f'beta={beta}')
    ax.set_xlabel('Time (s)'); ax.set_ylabel('Step Response')
    ax.set_title('(e) KF Step Response\n'
                 'Higher beta_max -> faster response, less smoothing')
    ax.legend(fontsize=7); ax.grid(True, alpha=0.25)

    # Panel 6: Summary / Phase space
    ax = fig.add_subplot(gs[1, 2])
    ax.axis('off')

    # Compute K_ss and fc for the 3-regime boundaries
    k_ss_11 = bode_results[10]['K_ss']
    fc_11 = bode_results[10]['fc_3db']
    k_ss_328 = bode_results[328]['K_ss']
    fc_328 = bode_results[328]['fc_3db']

    summary = (
        "Adaptive KF: Frequency-Domain Interpretation\n"
        "========================================================\n\n"
        f"KF Equivalent Model: 1st-order IIR LPF\n"
        f"  H(z) = K_ss / (1 - (1-K_ss) * z^-1)\n"
        f"  Steady-state gain K_ss = f(beta_max, R, Q)\n\n"
        f"3-Regime Classification (Frequency Domain):\n"
        f"  Robust   (beta<=11):  fc = {fc_11:.2f} Hz, K_ss = {k_ss_11:.3f}\n"
        f"  Adaptive (11<beta<=328): fc = {fc_11:.2f} – {fc_328:.1f} Hz\n"
        f"  Divergent (beta>328):  fc > {fc_328:.1f} Hz\n\n"
        f"Chosen Parameters (beta_max=10):\n"
        f"  K_ss = {bode_results[10]['K_ss']:.4f}\n"
        f"  fc_3dB = {bode_results[10]['fc_3db']:.3f} Hz\n"
        f"  Noise BW = {bode_results[10]['nbw_hz']:.3f} Hz "
        f"({bode_results[10]['nbw_hz']/FS*100:.2f}% FS)\n\n"
        f"Physical Interpretation:\n"
        f"  beta_max = effective bandwidth control\n"
        f"  ISS collapse (beta>328) = fc exceeds\n"
        f"    Nyquist/2 -> stability lost\n"
        f"  The upper-bound constraint is\n"
        f"    equivalent to a bandwidth limiter\n"
        f"    on the adaptive KF\n\n"
        f"Engineering Guideline:\n"
        f"  Set beta_max so that fc_3dB matches\n"
        f"  the signal-of-interest bandwidth.\n"
        f"  For MPU6050 robot yaw control:\n"
        f"    Signal BW ~0.5–2 Hz\n"
        f"    -> beta_max = 5–10 is appropriate\n"
        f"    (matches ISS robust regime!)"
    )
    ax.text(0.02, 0.95, summary, transform=ax.transAxes,
            fontsize=8.5, fontfamily='monospace', va='top', linespacing=1.2)

    plt.suptitle('Adaptive Kalman Filter: Frequency-Domain Analysis\n'
                 'Upper-Bound Constraint as Equivalent Bandwidth Limiter',
                 fontsize=13, fontweight='bold')
    plt.tight_layout(rect=[0, 0, 1, 0.96])

    fig.savefig(os.path.join(OUT, 'kf_frequency_response.pdf'), dpi=200, bbox_inches='tight')
    fig.savefig(os.path.join(OUT, 'kf_frequency_response.png'), dpi=200, bbox_inches='tight')
    plt.close()
    print(f'\nSaved: kf_frequency_response.pdf/png')

    # LaTeX for paper
    print('\n% === LaTeX snippet for paper ===')
    print(fr"""
The steady-state KF with adaptive $Q$ is equivalent to a first-order
IIR low-pass filter with coefficient $\\alpha = K_{{\\rm ss}}$ and
transfer function $H(z) = \\alpha / (1 - (1-\\alpha)z^{{-1}})$.
The $\\beta_{{\\max}}$ parameter directly controls the filter bandwidth:

\\begin{{itemize}}
\\item $\\beta_{{\\max}} = 1$:  $f_c = {bode_results[1]['fc_3db']:.3f}$ Hz (Robust regime)
\\item $\\beta_{{\\max}} = 10$: $f_c = {bode_results[10]['fc_3db']:.3f}$ Hz (Chosen, this work)
\\item $\\beta_{{\\max}} = 328$: $f_c = {bode_results[328]['fc_3db']:.1f}$ Hz (ISS stability boundary)
\\end{{itemize}}

For the MPU6050-based robot yaw control with signal bandwidth $\\sim 0.5$--$2$ Hz,
$\\beta_{{\\max}} = 10$ places the filter cutoff at ${bode_results[10]['fc_3db']:.2f}$ Hz ---
well within the signal band while rejecting high-frequency noise. The ISS stability
boundary ($\\beta_{{\\max}} = 328$) corresponds to $f_c = {bode_results[328]['fc_3db']:.1f}$ Hz,
where the filter bandwidth approaches Nyquist and the discrete-time approximation
of the continuous KF breaks down.
""")

    print('\nDone.')


if __name__ == '__main__':
    main()
