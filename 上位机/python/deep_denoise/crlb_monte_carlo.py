"""Monte Carlo 验证 CRLB 双界框架 — 为论文提供理论可靠性证据

验证逻辑:
1. 合成已知 ARW+RRW 参数的陀螺数据 (真实参数已知)
2. 从 N 个样本估计偏置, 测量 RMSE
3. 比较: 白噪声 CRLB < 真实 RMSE ≤ 有色噪声 CRLB
4. 证明"有色噪声 CRLB 更准确"
"""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

_font_cn = fm.FontProperties(fname=fm.findfont("Microsoft YaHei"))
plt.rcParams["font.family"] = _font_cn.get_name()
plt.rcParams["axes.unicode_minus"] = False

# 使用 MPU6050 实测 Allan 系数
ARW_DEG_PER_SQRT_S = 6.021 / 60.0      # 0.1004 °/√s
RRW_DPS_PER_SQRT_S = 6.311 / 60.0      # 0.1052 (°/s)/√s
FS = 100.0


def generate_synthetic_gyro(n_samples, arw, rrw, fs=FS):
    """合成含 ARW + RRW 的陀螺数据"""
    dt = 1.0 / fs
    var_n = arw ** 2 * fs          # 白噪声方差
    var_w = rrw ** 2 / fs           # 随机游走步方差

    # 白噪声
    n_k = np.random.randn(n_samples) * np.sqrt(var_n)
    # 随机游走 (偏置漂移)
    w_k = np.random.randn(n_samples) * np.sqrt(var_w)
    b_k = np.cumsum(w_k)

    return n_k + b_k  # 测量 = 白噪声 + 随机游走偏置, 真实信号 = 0 (静态)


def compute_biascrlb_white(n_samples, arw, fs=FS):
    """白噪声假设下的偏置估计 CRLB"""
    var_n = arw ** 2 * fs
    return np.sqrt(var_n / n_samples)


def compute_biascrlb_colored(n_samples, arw, rrw, fs=FS):
    """有色噪声 (ARW+RRW) 下的偏置估计 CRLB — Chang 2015"""
    dt = 1.0 / fs
    var_n = arw ** 2 * fs
    var_w = rrw ** 2 / fs
    gamma = var_w / (var_n + 1e-30)

    fisher_sum = 0.0
    for k in range(1, n_samples + 1):
        fisher_sum += (n_samples - k + 1) ** 2 / (1 + gamma * k)

    return np.sqrt(2 * var_w * fisher_sum / (n_samples ** 2))


def run_monte_carlo(n_samples=1000, n_trials=500, fs=FS):
    """蒙特卡洛验证"""
    arw = ARW_DEG_PER_SQRT_S
    rrw = RRW_DPS_PER_SQRT_S

    print(f"\n{'='*60}")
    print(f"蒙特卡洛 CRLB 验证  N={n_samples}  trials={n_trials}")
    print(f"  ARW = {arw:.4f} °/√s    RRW = {rrw:.4f} (°/s)/√s")
    print(f"{'='*60}")

    estimates = np.zeros(n_trials)
    for i in range(n_trials):
        signal = generate_synthetic_gyro(n_samples, arw, rrw, fs)
        estimates[i] = np.mean(signal)  # 样本均值 = 偏置估计

    measured_rmse = np.std(estimates, ddof=1)

    crlb_white = compute_biascrlb_white(n_samples, arw, fs)
    crlb_colored = compute_biascrlb_colored(n_samples, arw, rrw, fs)

    print(f"  CRLB (白噪声假设): {crlb_white:.6f} °/s")
    print(f"  CRLB (有色修正):   {crlb_colored:.6f} °/s")
    print(f"  实测 RMSE:         {measured_rmse:.6f} °/s")
    print(f"  实测/白噪声 CRLB:  {measured_rmse/crlb_white:.2f}×")
    print(f"  实测/有色 CRLB:    {measured_rmse/crlb_colored:.2f}×")
    print(f"  有色噪声代价:      {crlb_colored/crlb_white:.2f}×")

    if measured_rmse >= crlb_white and measured_rmse <= crlb_colored * 1.1:
        print(f"  验证通过: 白噪声 CRLB ≤ 实测 RMSE ≤ 有色修正 CRLB")
    else:
        print(f"  注意偏差")

    return measured_rmse, crlb_white, crlb_colored


def run_monte_carlo_curve(max_n=10000, n_trials=200):
    """对不同的 N 值做蒙特卡洛, 画 CRLB vs RMSE 曲线"""
    n_values = [50, 100, 200, 500, 1000, 2000, 5000, 10000]
    measured = []
    white_crlb = []
    colored_crlb = []

    for n in n_values:
        print(f"  N={n}...")
        rmse, w, c = run_monte_carlo(n, n_trials)
        measured.append(rmse)
        white_crlb.append(w)
        colored_crlb.append(c)

    # 画图
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5.5))

    n_arr = np.array(n_values)

    # 左图: CRLB vs RMSE 曲线
    ax1.loglog(n_arr, white_crlb, "b--", linewidth=2, label="CRLB (white noise assumption)")
    ax1.loglog(n_arr, colored_crlb, "r--", linewidth=2, label="CRLB (Allan-informed, colored)")
    ax1.loglog(n_arr, measured, "ko-", markersize=6, linewidth=1.5, label="Monte Carlo (measured RMSE)")
    ax1.fill_between(n_arr, white_crlb, colored_crlb, alpha=0.1, color="red")
    ax1.set_xlabel("Sample count N")
    ax1.set_ylabel("Bias estimation error (°/s)")
    ax1.set_title("CRLB Validation: White vs Allan-Informed\n"
                  f"ARW={ARW_DEG_PER_SQRT_S:.3f} °/√s  RRW={RRW_DPS_PER_SQRT_S:.3f} (°/s)/√s")
    ax1.legend(fontsize=8)
    ax1.grid(True, alpha=0.3, which="both")

    # 标注实测值位置
    for n, w, c, m in zip(n_values, white_crlb, colored_crlb, measured):
        if n in [1000, 10000]:
            ax1.annotate(f"{m/c:.1f}×\ncolored\nCRLB", (n, m),
                        textcoords="offset points", xytext=(15, -5),
                        fontsize=7, color="red")

    # 右图: 有色噪声代价因子 vs N
    ax2.semilogx(n_arr, np.array(colored_crlb) / np.array(white_crlb),
                 "ro-", linewidth=2, markersize=7)
    ax2.set_xlabel("Sample count N")
    ax2.set_ylabel("Colored noise penalty (colored CRLB / white CRLB)")
    ax2.set_title("The Cost of Ignoring Non-White Noise\n"
                  "(penalty grows with N — long memory matters)")
    ax2.axhline(1.0, color="gray", linestyle=":", alpha=0.5)
    ax2.grid(True, alpha=0.3)

    for n, p in zip(n_values, np.array(colored_crlb) / np.array(white_crlb)):
        ax2.annotate(f"{p:.1f}×", (n, p), textcoords="offset points",
                    xytext=(0, 10), fontsize=7, ha="center")

    plt.tight_layout()
    import os
    save_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                             "checkpoints_deep", "crlb_monte_carlo.png")
    fig.savefig(save_path, dpi=200, bbox_inches="tight")
    plt.close()
    print(f"\n图已保存: {save_path}")

    return n_values, measured, white_crlb, colored_crlb


def main():
    # 单点验证
    run_monte_carlo(1000, 500)

    # 多点曲线
    print("\n" + "="*60)
    print("多点蒙特卡洛验证 (200 trials per N)")
    print("="*60)
    run_monte_carlo_curve(10000, 200)


if __name__ == "__main__":
    main()
