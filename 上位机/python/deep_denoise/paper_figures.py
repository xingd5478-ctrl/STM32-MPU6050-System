"""生成论文全部图表，保存到 checkpoints_deep/"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import os

plt.rcParams["font.family"] = "DejaVu Sans"
plt.rcParams["axes.unicode_minus"] = False

SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints_deep")
os.makedirs(SAVE_DIR, exist_ok=True)

# ====== 颜色和标签 ======
METHOD_ORDER = ["NoFilter", "MovingAvg(10)", "Median(7)", "EMA(0.3)",
                "Butter(5Hz)", "Complementary", "Kalman", "AdaptiveKalman",
                "CNN", "TCN", "LSTM", "LSTM-Physics"]
METHOD_LABELS = ["NoFilter", "MovAvg", "Median", "EMA", "Butter",
                 "Compl.", "Kalman", "AdaKF", "CNN", "TCN", "LSTM", "LSTM-P"]
METHOD_RMSE_gy = [0.0316, 0.0122, 0.0150, 0.0150, 0.0127, 0.0048,
                  0.0051, 0.0053, 0.0027, 0.0018, 0.0001, 0.0001]
METHOD_SNR_gy = [0, 8.27, 6.48, 6.45, 7.95, 16.43, 15.93, 15.57,
                 23.60, 30.24, 51.55, 55.43]
METHOD_RMSE_pitch = [0.0999, 0.0322, 0.0453, 0.0424, 0.0336, 0.0092,
                     0.0106, 0.0108, 0.0005, 0.0012, 0.0002, 0.0005]
METHOD_RMSE_roll = [0.1001, 0.0341, 0.0503, 0.0446, 0.0349, 0.0088,
                    0.0093, 0.0097, 0.0001, 0.0013, 0.000024, None]
METHOD_COLORS = ["#95A5A6", "#7F8C8D", "#7F8C8D", "#7F8C8D",
                 "#3498DB", "#F39C12", "#E74C3C", "#E67E22",
                 "#2ECC71", "#1ABC9C", "#9B59B6", "#8E44AD"]

# ====== Fig 1: Method Comparison Gyro ======
def fig1_method_comparison():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    n = len(METHOD_RMSE_gy)
    x = np.arange(n)
    colors = METHOD_COLORS[:n]

    # Bar chart RMSE
    bars = ax1.bar(x, METHOD_RMSE_gy, color=colors, edgecolor="white", linewidth=0.5)
    ax1.set_xticks(x)
    ax1.set_xticklabels(METHOD_LABELS[:n], rotation=45, ha="right", fontsize=7)
    ax1.set_ylabel("RMSE ($^{\circ}$/s)")
    ax1.set_title("(a) Denoising RMSE — gy_dps channel")
    ax1.set_yscale("log")
    ax1.grid(True, alpha=0.3, axis="y")
    for bar, val in zip(bars, METHOD_RMSE_gy):
        ax1.text(bar.get_x() + bar.get_width()/2, val * 1.15, f"{val:.4f}",
                ha="center", fontsize=5, rotation=90, va="bottom")

    # Bar chart SNR
    bars2 = ax2.bar(x, METHOD_SNR_gy, color=colors, edgecolor="white", linewidth=0.5)
    ax2.set_xticks(x)
    ax2.set_xticklabels(METHOD_LABELS[:n], rotation=45, ha="right", fontsize=7)
    ax2.set_ylabel("SNR (dB)")
    ax2.set_title("(b) SNR Improvement — gy_dps channel")
    ax2.grid(True, alpha=0.3, axis="y")
    for bar, val in zip(bars2, METHOD_SNR_gy):
        if val > 0:
            ax2.text(bar.get_x() + bar.get_width()/2, val + 0.5, f"{val:.1f}",
                    ha="center", fontsize=6)

    ax1.axhline(0.0001, color="purple", linestyle="--", alpha=0.5, linewidth=1)
    ax1.text(n-1, 0.0001, "CRLB", fontsize=6, color="purple", va="bottom")

    plt.suptitle("Figure 1. Denoising Performance Comparison: 12 Methods on gy_dps Channel",
                 fontweight="bold", fontsize=11)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(os.path.join(SAVE_DIR, "fig1_method_comparison.pdf"), dpi=200,
                bbox_inches="tight")
    fig.savefig(os.path.join(SAVE_DIR, "fig1_method_comparison.png"), dpi=200,
                bbox_inches="tight")
    plt.close()
    print("Fig 1 saved.")


# ====== Fig 2: Cross-sensor R/Q Spectrum ======
def fig2_cross_sensor():
    sensors = ["MPU\n6050", "MPU\n9250", "ICM\n20948", "ICM\n42688",
               "BMI\n160", "ADIS\n16470", "ADIS\n16490", "HG\n4930"]
    grades = ["Consumer", "Consumer", "Consumer", "Consumer",
              "Consumer", "Industrial", "Tactical", "Navigation"]
    arw = [6.02, 3.78, 2.85, 1.72, 2.07, 0.34, 0.09, 0.03]
    rrw = [6.31, 5.79, 2.31, 1.93, 1.45, 0.08, 0.01, 0.003]
    rq = [0.9, 0.4, 1.5, 0.8, 2.0, 18.1, 81.0, 100.0]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    x = np.arange(len(sensors))
    grade_colors = ["#3498DB"] * 5 + ["#F39C12"] + ["#E74C3C"] + ["#2C3E50"]

    # Panel a: ARW + RRW
    w = 0.35
    bars1 = ax1.bar(x - w/2, arw, w, label="ARW ($^{\circ}/\sqrt{\mathrm{h}}$)",
                    color="#3498DB", alpha=0.8)
    ax1_twin = ax1.twinx()
    bars2 = ax1_twin.bar(x + w/2, rrw, w, label="RRW ($(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$)",
                         color="#E74C3C", alpha=0.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(sensors, fontsize=7)
    ax1.set_ylabel("ARW ($^{\circ}/\sqrt{\mathrm{h}}$)", color="#3498DB")
    ax1_twin.set_ylabel("RRW ($(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$)", color="#E74C3C")
    ax1.set_title("(a) Allan Variance Coefficients Across IMU Grades")
    ax1.tick_params(axis="y", labelcolor="#3498DB")
    ax1_twin.tick_params(axis="y", labelcolor="#E74C3C")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax1_twin.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, fontsize=7, loc="upper right")

    # Panel b: R/Q ratio
    bars3 = ax2.bar(x, rq, color=grade_colors, edgecolor="white", linewidth=0.5)
    ax2.set_xticks(x)
    ax2.set_xticklabels(sensors, fontsize=7)
    ax2.set_ylabel("R/Q Ratio")
    ax2.set_title("(b) Derived R/Q Ratio (Allan → Kalman Mapping)")
    ax2.set_yscale("log")
    ax2.grid(True, alpha=0.3, axis="y")
    ax2.axhline(0.91, color="green", linestyle="--", linewidth=1.5, alpha=0.7,
                label="MPU6050 (this work): 0.91")
    ax2.axhline(100, color="red", linestyle=":", linewidth=1, alpha=0.5,
                label="Conventional R/Q = 100")
    ax2.legend(fontsize=7)
    for bar, val in zip(bars3, rq):
        ax2.text(bar.get_x() + bar.get_width()/2, val * 1.1, f"{val:.1f}",
                ha="center", fontsize=7)

    # Grade legend
    from matplotlib.patches import Patch
    legend_elements = [Patch(facecolor="#3498DB", label="Consumer"),
                       Patch(facecolor="#F39C12", label="Industrial"),
                       Patch(facecolor="#E74C3C", label="Tactical"),
                       Patch(facecolor="#2C3E50", label="Navigation")]
    ax2.legend(handles=legend_elements, fontsize=6, loc="lower right",
               title="IMU Grade", title_fontsize=7)

    plt.suptitle("Figure 2. Cross-Sensor Allan Variance Analysis: 8 IMU Grades",
                 fontweight="bold", fontsize=11)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(os.path.join(SAVE_DIR, "fig2_cross_sensor.pdf"), dpi=200, bbox_inches="tight")
    fig.savefig(os.path.join(SAVE_DIR, "fig2_cross_sensor.png"), dpi=200, bbox_inches="tight")
    plt.close()
    print("Fig 2 saved.")


# ====== Fig 3: CRLB Monte Carlo Validation ======
# (Already exists: crlb_monte_carlo.png — just verify)
def fig3_crlb():
    # Re-run Monte Carlo with publication-quality settings
    from .crlb_monte_carlo import run_monte_carlo_curve
    run_monte_carlo_curve(10000, 200)
    print("Fig 3 (CRLB) saved.")


# ====== Fig 4: Three-channel Statistical Summary ======
def fig4_stats_summary():
    channels = ["gy_dps", "pitch_deg", "roll_deg"]
    lstm_rmse = [0.000114, 0.000208, 0.000024]
    lstm_std = [0.000016, 0.000015, 0.000004]
    kf_rmse = [0.004231, 0.011005, 0.009821]
    kf_std = [0.000764, 0.001045, 0.001728]
    improvement = [37.1, 52.9, 409.2]
    cohens_d = [7.6, 14.6, 8.0]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    x = np.arange(len(channels))
    w = 0.3

    # Panel a: RMSE comparison
    bars_lstm = ax1.bar(x - w/2, lstm_rmse, w,
                        yerr=lstm_std, capsize=3, color="#9B59B6",
                        label="LSTM", edgecolor="white")
    bars_kf = ax1.bar(x + w/2, kf_rmse, w,
                      yerr=kf_std, capsize=3, color="#E74C3C",
                      label="Kalman", edgecolor="white")
    ax1.set_xticks(x)
    ax1.set_xticklabels(channels, fontsize=10)
    ax1.set_ylabel("RMSE (physical units)")
    ax1.set_title("(a) RMSE with 95% CI (n=10 segments)")
    ax1.set_yscale("log")
    ax1.legend(fontsize=9)
    ax1.grid(True, alpha=0.3, axis="y")
    for bar, val in zip(bars_lstm, lstm_rmse):
        ax1.text(bar.get_x() + bar.get_width()/2, val/1.5, f"{val:.6f}",
                ha="center", fontsize=6, rotation=90, va="top", color="white",
                fontweight="bold")
    for bar, val in zip(bars_kf, kf_rmse):
        ax1.text(bar.get_x() + bar.get_width()/2, val/1.5, f"{val:.4f}",
                ha="center", fontsize=6, rotation=90, va="top", color="white",
                fontweight="bold")

    # Panel b: Effect size + improvement
    bars_imp = ax2.bar(x, improvement, color="#2ECC71", alpha=0.7,
                       label="Improvement (×)", edgecolor="white")
    ax2.set_xticks(x)
    ax2.set_xticklabels(channels, fontsize=10)
    ax2.set_ylabel("Improvement Factor (×)")
    ax2.set_title("(b) LSTM vs Kalman: Improvement & Effect Size")
    ax2_twin = ax2.twinx()
    ax2_twin.plot(x, cohens_d, "ro-", linewidth=2, markersize=10,
                  label="Cohen's d")
    ax2_twin.set_ylabel("Cohen's d Effect Size", color="red")
    ax2_twin.axhline(0.8, color="gray", linestyle=":", alpha=0.5,
                     label="Large (d=0.8)")
    ax2_twin.tick_params(axis="y", labelcolor="red")
    for i, (imp, d) in enumerate(zip(improvement, cohens_d)):
        ax2.text(i, imp + 5, f"{imp:.0f}×", ha="center", fontsize=10, fontweight="bold")
        ax2_twin.text(i, d + 0.5, f"d={d:.1f}", ha="center", fontsize=8, color="red")

    lines1, labels1 = ax2.get_legend_handles_labels()
    lines2, labels2 = ax2_twin.get_legend_handles_labels()
    ax2.legend(lines1 + lines2, labels1 + labels2, fontsize=7)

    plt.suptitle("Figure 4. Statistical Significance: LSTM vs Kalman Across Three Channels",
                 fontweight="bold", fontsize=11)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(os.path.join(SAVE_DIR, "fig4_stats_summary.pdf"), dpi=200,
                bbox_inches="tight")
    fig.savefig(os.path.join(SAVE_DIR, "fig4_stats_summary.png"), dpi=200,
                bbox_inches="tight")
    plt.close()
    print("Fig 4 saved.")


# ====== Fig 5: Ablation Studies ======
def fig5_ablation():
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

    # Panel a: Window length
    window_sizes = [64, 128, 256]
    ws_rmse = [0.000149, 0.000288, 0.000234]
    ws_std = [0.000040, 0.000055, 0.000148]
    ax1.errorbar(window_sizes, ws_rmse, yerr=ws_std, fmt="o-", color="#3498DB",
                markersize=10, linewidth=2, capsize=5, capthick=2)
    ax1.set_xlabel("Window Size (samples)")
    ax1.set_ylabel("RMSE ($^{\circ}$/s)")
    ax1.set_title("(a) Window Length Sensitivity")
    ax1.grid(True, alpha=0.3)
    # Mark best
    ax1.annotate("Best: ws=64\nRMSE=0.000149",
                xy=(64, 0.000149), xytext=(100, 0.000120),
                arrowprops=dict(arrowstyle="->", color="red"),
                fontsize=8, color="red")

    # Panel b: Physics constraint lambda
    lambdas = [0, 0.01, 0.05, 0.1, 0.5, 1.0]
    lam_rmse = [0.000264, 0.000210, 0.000141, 0.000344, 0.000821, 0.000087]
    lam_labels = ["0\n(vanilla)", "0.01", "0.05*\n(best)", "0.1", "0.5", "1.0"]
    colors_lam = ["#3498DB", "#2ECC71", "#27AE60", "#F39C12", "#E74C3C", "#9B59B6"]
    ax2.bar(range(len(lambdas)), lam_rmse, color=colors_lam, edgecolor="white")
    ax2.set_xticks(range(len(lambdas)))
    ax2.set_xticklabels(lam_labels, fontsize=8)
    ax2.set_ylabel("RMSE ($^{\circ}$/s)")
    ax2.set_title("(b) Physics Constraint Weight $\lambda$ Sensitivity")
    ax2.grid(True, alpha=0.3, axis="y")
    ax2.axhline(0.000264, color="#3498DB", linestyle="--", alpha=0.5,
                label="Vanilla LSTM baseline")
    ax2.legend(fontsize=7)
    for i, (val, c) in enumerate(zip(lam_rmse, colors_lam)):
        ax2.text(i, val * 1.05, f"{val:.6f}", ha="center", fontsize=7)

    plt.suptitle("Figure 5. Ablation Studies: Window Length and Physics Constraint Weight",
                 fontweight="bold", fontsize=11)
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(os.path.join(SAVE_DIR, "fig5_ablation.pdf"), dpi=200, bbox_inches="tight")
    fig.savefig(os.path.join(SAVE_DIR, "fig5_ablation.png"), dpi=200, bbox_inches="tight")
    plt.close()
    print("Fig 5 saved.")


# ====== Fig 6: CRLB Framework (colored noise) ======
def fig6_crlb_colored():
    from .crlb_colored import analyze_all_channels
    # Try multiple locations for the static CSV
    base = os.path.dirname(os.path.abspath(__file__))
    candidates = [
        os.path.join(base, "..", "..", "matlab", "experiments", "experiment1_static_2h.csv"),
        os.path.join(base, "..", "matlab", "experiments", "experiment1_static_2h.csv"),
        os.path.join(base, "..", "..", "..", "matlab", "experiments", "experiment1_static_2h.csv"),
    ]
    csv_path = None
    for c in candidates:
        if os.path.exists(os.path.normpath(c)):
            csv_path = os.path.normpath(c)
            break
    if csv_path is None:
        print("CSV not found, skipping fig6")
        return
    channels = ["gy_dps", "pitch_deg", "roll_deg"]
    methods_rmse = {
        "gy_dps": {
            "NoFilter": 0.0316, "Kalman": 0.0051, "AdaptiveKalman": 0.0053,
            "CNN": 0.0027, "TCN": 0.0018, "LSTM": 0.0001, "LSTM-Physics": 0.0001,
        },
        "pitch_deg": {
            "NoFilter": 0.0999, "Kalman": 0.0106, "CNN": 0.0005,
            "TCN": 0.0012, "LSTM": 0.0002, "LSTM-Physics": 0.0005,
        },
        "roll_deg": {
            "NoFilter": 0.1001, "Kalman": 0.0093, "CNN": 0.0001,
            "TCN": 0.0013, "LSTM": 0.000024,
        },
    }
    save_path = os.path.join(SAVE_DIR, "fig6_crlb_colored.png")
    analyze_all_channels(csv_path, channels, methods_rmse, save_path=save_path)
    print("Fig 6 saved.")


def main():
    print("Generating paper figures...")
    fig1_method_comparison()
    fig2_cross_sensor()
    fig3_crlb()
    fig4_stats_summary()
    fig5_ablation()
    fig6_crlb_colored()
    print(f"\nAll figures saved to: {SAVE_DIR}")


if __name__ == "__main__":
    main()
