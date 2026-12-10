"""论文图表 v2 — 对标 Micromachines 已发表论文的视觉质量"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import os

# ====== 全局样式：对标期刊 ======
plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "DejaVu Serif"],
    "font.size": 9,
    "axes.titlesize": 10,
    "axes.labelsize": 9,
    "xtick.labelsize": 8,
    "ytick.labelsize": 8,
    "legend.fontsize": 8,
    "figure.dpi": 300,
    "savefig.dpi": 300,
    "savefig.bbox": "tight",
    "savefig.pad_inches": 0.05,
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "xtick.major.width": 0.6,
    "ytick.major.width": 0.6,
    "xtick.major.size": 3,
    "ytick.major.size": 3,
    "lines.linewidth": 1.2,
    "lines.markersize": 4,
    "grid.alpha": 0.15,
    "grid.linewidth": 0.4,
})

SAVE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints_deep")
os.makedirs(SAVE, exist_ok=True)

# 期刊级配色（ColorBrewer + 定制）
C = {
    "blue":   "#2171B5",
    "red":    "#CB181D",
    "green":  "#238B45",
    "orange": "#D95F02",
    "purple": "#6A51A3",
    "teal":   "#008080",
    "grey":   "#636363",
    "pink":   "#CC79A7",
    "navy":   "#1B2A4A",
    "gold":   "#C59B27",
    "lightblue": "#6BAED6",
    "lightred":  "#FB6A4A",
}

def save(fig, name):
    for fmt in ["pdf", "png"]:
        fig.savefig(os.path.join(SAVE, f"{name}.{fmt}"))
    plt.close(fig)
    print(f"  {name} saved")


# ====== Fig 1: Method Comparison (主图) ======
def fig1():
    methods = ["NoFilter", "MovAvg", "Median", "EMA", "Butter",
               "Compl.", "Kalman", "AdaKF", "CNN", "TCN", "LSTM", "LSTM-P"]
    rmse = [0.0316, 0.0122, 0.0150, 0.0150, 0.0127, 0.0048,
            0.0051, 0.0053, 0.0027, 0.0018, 0.0001, 0.0001]
    snr  = [0, 8.27, 6.48, 6.45, 7.95, 16.43, 15.93, 15.57,
            23.60, 30.24, 51.55, 55.43]
    # Color: classical=blue, fusion=orange, DL=green
    colors = [C["grey"]]*5 + [C["gold"]] + [C["red"]]*2 + [C["green"]]*2 + [C["purple"]]*2

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.2))

    x = np.arange(len(methods))
    # Panel a: RMSE
    bars = ax1.bar(x, rmse, color=colors, edgecolor="white", linewidth=0.3, width=0.7)
    ax1.set_yscale("log")
    ax1.set_ylabel("RMSE (°/s)", fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(methods, rotation=40, ha="right", fontsize=6.5)
    ax1.set_ylim(3e-5, 0.2)
    ax1.grid(axis="y", alpha=0.15)
    # Highlight LSTM
    bars[-2].set_edgecolor(C["navy"]); bars[-2].set_linewidth(1.2)
    ax1.text(10, 0.0001*1.5, "0.0001", ha="center", fontsize=6, color=C["navy"], fontweight="bold")

    # Panel b: SNR
    ax2.bar(x, snr, color=colors, edgecolor="white", linewidth=0.3, width=0.7)
    ax2.set_ylabel("SNR (dB)", fontweight="bold")
    ax2.set_xticks(x)
    ax2.set_xticklabels(methods, rotation=40, ha="right", fontsize=6.5)
    ax2.grid(axis="y", alpha=0.15)
    ax2.axhline(0, color=C["grey"], linewidth=0.5, linestyle=":")

    # Legend
    from matplotlib.patches import Patch
    legend_elements = [
        Patch(facecolor=C["grey"], label="Classical"),
        Patch(facecolor=C["gold"], label="Fusion"),
        Patch(facecolor=C["red"], label="Adaptive"),
        Patch(facecolor=C["green"], label="CNN/TCN"),
        Patch(facecolor=C["purple"], label="LSTM/PINN"),
    ]
    ax1.legend(handles=legend_elements, fontsize=6.5, loc="upper right",
               framealpha=0.9, edgecolor="none")

    fig.suptitle("Figure 1. Denoising performance of 12 methods on the gy_dps channel.",
                 fontweight="bold", fontsize=10, x=0.02, ha="left", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    save(fig, "fig1_v2")


# ====== Fig 2: Cross-Sensor R/Q ======
def fig2():
    sensors = ["MPU6050", "MPU9250", "ICM-20948", "ICM-42688\n-P",
               "BMI160", "ADIS16470", "ADIS16490", "HG4930"]
    arw = [6.02, 3.78, 2.85, 1.72, 2.07, 0.34, 0.09, 0.03]
    rrw = [6.31, 5.79, 2.31, 1.93, 1.45, 0.08, 0.01, 0.003]
    rq  = [0.9, 0.4, 1.5, 0.8, 2.0, 18.1, 81.0, 100.0]
    grade_colors = [C["lightblue"]]*5 + [C["gold"]] + [C["red"]] + [C["navy"]]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.2))
    x = np.arange(len(sensors))

    # Panel a: ARW + RRW dual-axis bar
    w = 0.35
    b1 = ax1.bar(x - w/2, arw, w, color=C["blue"], alpha=0.85, edgecolor="white", linewidth=0.3,
                 label="ARW (°/√h)")
    ax1_t = ax1.twinx()
    b2 = ax1_t.bar(x + w/2, rrw, w, color=C["red"], alpha=0.85, edgecolor="white", linewidth=0.3,
                   label="RRW ((°/s)/√h)")
    ax1.set_xticks(x); ax1.set_xticklabels(sensors, fontsize=6.5, rotation=30, ha="right")
    ax1.set_ylabel("ARW (°/√h)", color=C["blue"], fontweight="bold")
    ax1_t.set_ylabel("RRW ((°/s)/√h)", color=C["red"], fontweight="bold")
    ax1.tick_params(axis="y", labelcolor=C["blue"]); ax1_t.tick_params(axis="y", labelcolor=C["red"])
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax1_t.get_legend_handles_labels()
    ax1.legend(lines1+lines2, labels1+labels2, fontsize=6.5, framealpha=0.9, edgecolor="none")

    # Panel b: R/Q
    ax2.bar(x, rq, color=grade_colors, edgecolor="white", linewidth=0.3, width=0.7)
    ax2.set_yscale("log")
    ax2.set_xticks(x); ax2.set_xticklabels(sensors, fontsize=6.5, rotation=30, ha="right")
    ax2.set_ylabel("R/Q Ratio", fontweight="bold")
    ax2.axhline(0.91, color=C["green"], linewidth=1.2, linestyle="--", alpha=0.7, label="MPU6050: 0.91")
    ax2.axhline(100, color=C["grey"], linewidth=0.8, linestyle=":", alpha=0.5, label="Conventional R/Q=100")
    ax2.legend(fontsize=6.5)
    ax2.grid(axis="y", alpha=0.15)
    from matplotlib.patches import Patch
    leg = [Patch(color=C["lightblue"], label="Consumer"), Patch(color=C["gold"], label="Industrial"),
           Patch(color=C["red"], label="Tactical"), Patch(color=C["navy"], label="Navigation")]
    ax2.legend(handles=leg, fontsize=5.5, loc="lower right", title="IMU Grade", title_fontsize=6,
               framealpha=0.9, edgecolor="none")

    fig.suptitle("Figure 2. Cross-sensor Allan variance analysis across eight IMU grades.",
                 fontweight="bold", fontsize=10, x=0.02, ha="left", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    save(fig, "fig2_v2")


# ====== Fig 3: Statistical Summary ======
def fig3():
    channels = ["gy_dps", "pitch_deg", "roll_deg"]
    lstm_r = [0.000114, 0.000208, 0.000024]
    lstm_e = [0.000016, 0.000015, 0.000004]
    kf_r   = [0.004231, 0.011005, 0.009821]
    kf_e   = [0.000764, 0.001045, 0.001728]
    impr   = [37.1, 52.9, 409.2]
    d_vals = [7.6, 14.6, 8.0]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.0))
    x = np.arange(3); w = 0.32

    # Panel a
    ax1.bar(x-w/2, lstm_r, w, color=C["purple"], alpha=0.85, edgecolor="white", linewidth=0.3, label="LSTM")
    ax1.bar(x+w/2, kf_r, w, color=C["red"], alpha=0.85, edgecolor="white", linewidth=0.3, label="Kalman")
    # Error bars
    ax1.errorbar(x-w/2, lstm_r, yerr=lstm_e, fmt="none", ecolor=C["navy"], capsize=2, linewidth=0.8)
    ax1.errorbar(x+w/2, kf_r, yerr=kf_e, fmt="none", ecolor=C["navy"], capsize=2, linewidth=0.8)
    ax1.set_yscale("log")
    ax1.set_xticks(x); ax1.set_xticklabels(channels, fontsize=8)
    ax1.set_ylabel("RMSE", fontweight="bold")
    ax1.legend(fontsize=7, framealpha=0.9, edgecolor="none")
    ax1.grid(axis="y", alpha=0.15)

    # Panel b
    ax2.bar(x, impr, color=C["green"], alpha=0.7, edgecolor="white", linewidth=0.3, width=0.55, label="Improvement")
    ax2_t = ax2.twinx()
    ax2_t.plot(x, d_vals, "o-", color=C["red"], linewidth=1.8, markersize=7, markerfacecolor="white",
               markeredgewidth=1.5, label="Cohen's d")
    ax2.set_xticks(x); ax2.set_xticklabels(channels, fontsize=8)
    ax2.set_ylabel("Improvement Factor (×)", fontweight="bold")
    ax2_t.set_ylabel("Cohen's d", color=C["red"], fontweight="bold")
    ax2_t.tick_params(axis="y", labelcolor=C["red"])
    ax2_t.axhline(0.8, color=C["grey"], linewidth=0.6, linestyle=":", alpha=0.5)
    ax2_t.text(2.5, 1.0, "Large (d=0.8)", fontsize=5.5, color=C["grey"])
    lines1, labels1 = ax2.get_legend_handles_labels()
    lines2, labels2 = ax2_t.get_legend_handles_labels()
    ax2.legend(lines1+lines2, labels1+labels2, fontsize=7, framealpha=0.9, edgecolor="none")

    fig.suptitle("Figure 3. Statistical significance: LSTM vs. Kalman filter (n = 10, p < 10⁻⁶).",
                 fontweight="bold", fontsize=10, x=0.02, ha="left", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    save(fig, "fig3_v2")


# ====== Fig 4: Ablation ======
def fig4():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.0))

    # Window length
    ws = [64, 128, 256]
    ws_r = [0.000149, 0.000288, 0.000234]
    ws_e = [0.000040, 0.000055, 0.000148]
    ax1.errorbar(ws, ws_r, yerr=ws_e, fmt="o-", color=C["blue"], linewidth=1.5,
                 markersize=8, markerfacecolor="white", markeredgewidth=1.5, capsize=4, capthick=1)
    ax1.fill_between(ws, np.array(ws_r)-np.array(ws_e), np.array(ws_r)+np.array(ws_e),
                     alpha=0.12, color=C["blue"])
    ax1.set_xlabel("Window Size (samples)", fontweight="bold")
    ax1.set_ylabel("RMSE (°/s)", fontweight="bold")
    ax1.set_xticks(ws)
    ax1.grid(alpha=0.15)
    ax1.annotate("Best: ws=64", xy=(64, 0.000149), xytext=(140, 0.00018),
                arrowprops=dict(arrowstyle="->", color=C["red"], lw=1), fontsize=7, color=C["red"])

    # Lambda
    lams = ["0\n(vanilla)", "0.01", "0.05*", "0.1", "0.5", "1.0"]
    lam_r = [0.000264, 0.000210, 0.000141, 0.000344, 0.000821, 0.000087]
    lam_c = [C["blue"], C["lightblue"], C["green"], C["gold"], C["red"], C["purple"]]
    x2 = np.arange(len(lams))
    ax2.bar(x2, lam_r, color=lam_c, edgecolor="white", linewidth=0.3, width=0.65)
    ax2.set_xticks(x2); ax2.set_xticklabels(lams, fontsize=7)
    ax2.set_ylabel("RMSE (°/s)", fontweight="bold")
    ax2.set_xlabel("Physics Constraint Weight λ", fontweight="bold")
    ax2.axhline(0.000264, color=C["grey"], linewidth=0.8, linestyle="--", alpha=0.5)
    ax2.text(0.2, 0.000270, "Vanilla LSTM", fontsize=6, color=C["grey"])
    ax2.grid(axis="y", alpha=0.15)

    fig.suptitle("Figure 4. Ablation studies. (a) Window length sensitivity. (b) Physics constraint weight λ sensitivity.",
                 fontweight="bold", fontsize=10, x=0.02, ha="left", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    save(fig, "fig4_v2")


# ====== Fig 5: CRLB Monte Carlo ======
def fig5():
    # Data from our Monte Carlo run
    N_vals = [50, 100, 200, 500, 1000, 2000, 5000, 10000]
    white_crlb = [0.142, 0.100, 0.071, 0.045, 0.032, 0.022, 0.014, 0.010]
    colored_crlb = [0.062, 0.086, 0.122, 0.191, 0.268, 0.374, 0.572, 0.770]
    measured = [0.139, 0.110, 0.109, 0.146, 0.189, 0.274, 0.416, 0.594]
    penalty = [0.43, 0.86, 1.71, 4.26, 8.45, 16.68, 40.29, 76.78]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.2, 3.0))

    # Panel a: CRLB curves
    ax1.loglog(N_vals, white_crlb, "s-", color=C["blue"], linewidth=1.5, markersize=5,
               markerfacecolor="white", label="CRLB (white noise)")
    ax1.loglog(N_vals, colored_crlb, "^-", color=C["red"], linewidth=1.5, markersize=5,
               markerfacecolor="white", label="CRLB (colored noise)")
    ax1.loglog(N_vals, measured, "o-", color=C["navy"], linewidth=1.8, markersize=6,
               markerfacecolor=C["navy"], label="Monte Carlo (measured)")
    ax1.fill_between(N_vals, white_crlb, colored_crlb, alpha=0.08, color=C["red"])
    ax1.set_xlabel("Sample Count N", fontweight="bold")
    ax1.set_ylabel("Bias Estimation Error (°/s)", fontweight="bold")
    ax1.legend(fontsize=7, framealpha=0.9, edgecolor="none")
    ax1.grid(alpha=0.15, which="both")
    ax1.set_ylim(0.006, 1)
    ax1.annotate("White CRLB underestimates\nby 59× at N=10⁴", xy=(10000, 0.01),
                xytext=(500, 0.02), fontsize=7, color=C["red"],
                arrowprops=dict(arrowstyle="->", color=C["red"], lw=1.2))

    # Panel b: Colored noise penalty
    ax2.semilogx(N_vals, penalty, "o-", color=C["orange"], linewidth=1.8, markersize=6,
                 markerfacecolor="white", markeredgewidth=1.5)
    ax2.fill_between(N_vals, 1, penalty, alpha=0.1, color=C["orange"])
    ax2.set_xlabel("Sample Count N", fontweight="bold")
    ax2.set_ylabel("Colored Noise Penalty (×)", fontweight="bold")
    ax2.axhline(1, color=C["grey"], linewidth=0.6, linestyle=":", alpha=0.5)
    ax2.grid(alpha=0.15)
    # Annotate
    for n, p in zip([1000, 5000, 10000], [8.45, 40.29, 76.78]):
        ax2.annotate(f"{p:.0f}×", (n, p), textcoords="offset points", xytext=(5, 8), fontsize=7)

    fig.suptitle("Figure 5. Monte Carlo validation of the colored-noise CRLB framework.",
                 fontweight="bold", fontsize=10, x=0.02, ha="left", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    save(fig, "fig5_v2")


# ====== Fig 6: Allan Variance Fit ======
def fig6():
    from scipy import optimize
    csv_path = os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "..", "matlab", "experiments", "experiment1_static_2h.csv"))
    data = np.loadtxt(csv_path, delimiter=",", skiprows=1, usecols=13, dtype=np.float32)
    data = data[np.isfinite(data)]
    signal = data - np.mean(data)
    FS = 100.0

    def compute_allan(x):
        x = np.asarray(x).ravel(); n = len(x); max_pow = int(np.floor(np.log2(n)))-1
        taus, sigmas = [], []
        for p in range(1, max_pow+1):
            m = 2**p; nc = n//m
            if nc<2: break
            clusters = x[:nc*m].reshape(nc,m)
            avar = 0.5*np.mean(np.diff(clusters.mean(axis=1))**2)
            taus.append(m/FS); sigmas.append(np.sqrt(avar))
        t = np.array(taus); s = np.array(sigmas)
        v = (t>0)&np.isfinite(s)&(s>1e-20)
        return t[v], s[v]

    tau, sigma = compute_allan(signal)

    def model(t,N,B,K): return np.sqrt(N**2/t + B**2 + K**2*t/3)
    lt, ls = np.log10(tau+1e-30), np.log10(sigma+1e-30)
    short = tau < np.median(tau)*0.3
    N0 = np.clip(10**(np.polyfit(lt[short],ls[short],1)[1]+0.5*np.mean(lt[short])) if short.sum()>=3 else 0.1, 0.001, 2.0)
    B0 = np.clip(np.min(sigma)*0.664, 1e-8, 0.1)
    long = tau > np.median(tau)*3.0
    K0 = np.clip(10**(ls[long][-1]-0.5*lt[long][-1])*np.sqrt(3) if long.sum()>=3 else 0.01, 0.0001, 2.0)
    popt, _ = optimize.curve_fit(model, tau, sigma, p0=[N0,B0,K0], bounds=([1e-6,0,1e-6],[10,1,10]), maxfev=20000)
    N,B,K = popt
    r2 = 1-np.sum((sigma-model(tau,N,B,K))**2)/np.sum((sigma-np.mean(sigma))**2)

    fig, ax = plt.subplots(figsize=(5.5, 3.8))
    tf = np.logspace(np.log10(tau[0]*0.5), np.log10(tau[-1]*2), 300)
    ax.loglog(tau, sigma, "o", color=C["navy"], markersize=3.5, alpha=0.7, markeredgewidth=0, label="Measured Allan deviation")
    ax.loglog(tf, model(tf,N,B,K), "-", color=C["red"], linewidth=1.8, label=f"Fit (R² = {r2:.3f})")
    ax.loglog(tf, model(tf,N,0,0), "--", color=C["blue"], linewidth=1, alpha=0.7, label=f"ARW: {N*60:.1f} °/√h")
    ax.loglog(tf, model(tf,0,B,0), "--", color=C["green"], linewidth=1, alpha=0.7, label=f"BI: {B:.4f} °/s")
    ax.loglog(tf, model(tf,0,0,K), "--", color=C["orange"], linewidth=1, alpha=0.7, label=f"RRW: {K*60:.2f} (°/s)/√h")
    ax.set_xlabel("Cluster Time τ (s)", fontweight="bold")
    ax.set_ylabel("Allan Standard Deviation σ(τ) (°/s)", fontweight="bold")
    ax.legend(fontsize=7.5, framealpha=0.9, edgecolor="none", ncol=2, loc="lower left")
    ax.grid(alpha=0.15, which="both")
    ax.set_ylim(min(sigma)*0.4, max(sigma)*1.8)

    # Inset text
    textstr = f"ARW = {N*60:.1f} °/√h\nRRW = {K*60:.2f} (°/s)/√h\nBI = {B:.4f} °/s\nR/Q = {(N**2/K**2):.2f}" if K>1e-10 else ""
    props = dict(boxstyle="round,pad=0.4", facecolor="white", alpha=0.85, edgecolor=C["grey"], linewidth=0.5)
    ax.text(0.97, 0.5, textstr, transform=ax.transAxes, fontsize=7.5, verticalalignment="top",
            horizontalalignment="right", bbox=props, family="monospace")

    fig.suptitle("Figure 6. Allan variance analysis of MPU6050 Z-axis gyroscope (2 h, 720k frames, 100 Hz).",
                 fontweight="bold", fontsize=10, x=0.02, ha="left", y=0.98)
    plt.tight_layout(rect=[0, 0, 1, 0.93])
    save(fig, "fig6_v2")


def main():
    print("Generating publication-quality figures v2...")
    fig1(); fig2(); fig3(); fig4(); fig5(); fig6()
    print(f"\nDone. All saved to {SAVE}")

if __name__ == "__main__":
    main()
