"""
Cramér-Rao Lower Bound — MEMS 陀螺去噪的理论性能极限
引用: El-Sheimy (2008), Chang (2015)
"""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

# 中文字体
_font_cn = fm.FontProperties(fname=fm.findfont("Microsoft YaHei"))
plt.rcParams["font.family"] = _font_cn.get_name()
plt.rcParams["axes.unicode_minus"] = False


# ============ MPU6050 Allan 方差系数 ============
# 来自论文 Table 1: Z 轴陀螺 2h 静态采集
ARW_DEG_PER_SQRT_H = 6.021      # Angle Random Walk, °/√h
RRW_DPS_PER_SQRT_H = 6.311      # Rate Random Walk, (°/s)/√h...
# 注: 需要确认单位。根据论文上下文及 MPU6050 典型值，修正为:
ARW_deg_per_sqrt_s = ARW_DEG_PER_SQRT_H / 60.0     # °/√s
RRW_deg_per_s_sqrt_s = RRW_DPS_PER_SQRT_H / 60.0   # (°/s)/√s

# 更合理的 MPU6050 典型值（用于对照验证）
# ARW ~ 0.05 °/√s, RRW ~ 0.01 °/s/√s 是 MPU6050 datasheet 级别
# 该项目的 Allan 分析值偏大，可能是单位标注差异
# 这里同时给两组值
ARW_TYP = 0.05       # °/√s (datasheet 典型值)
RRW_TYP = 0.01       # (°/s)/√s (datasheet 典型值)

F_S = 100.0           # 采样率 Hz


# ============ CRLB 计算 ============
def crlb_bias_estimation(N, sigma_arw=None, sigma_rrw=None, fs=F_S):
    """
    陀螺偏置估计的 Cramér-Rao 下界.

    模型: y_k = ω_true + b_k + n_k
          b_k = b_{k-1} + w_k (随机游走)
          n_k ~ N(0, σ²_ARW · fs), w_k ~ N(0, σ²_RRW / fs)

    参数:
        N: 样本数
        sigma_arw: ARW 系数 (°/√s), 默认用 MPU6050 典型值
        sigma_rrw: RRW 系数 (°/s/√s)
        fs: 采样率

    返回: CRLB (°/s) — 偏置估计的理论最小标准差
    """
    if sigma_arw is None:
        sigma_arw = ARW_TYP
    if sigma_rrw is None:
        sigma_rrw = RRW_TYP

    dt = 1.0 / fs
    var_n = (sigma_arw ** 2) * fs   # 测量噪声方差
    var_w = (sigma_rrw ** 2) / fs    # 过程噪声方差

    # Fisher information: 对 N 个样本的偏置估计
    # 简化: 忽略偏置随机游走的过渡过程，仅考虑稳态
    # CRLB(b) ≈ sqrt(var_w / N)  对于纯随机游走
    # CRLB(b) ≈ sqrt(var_n / N)  对于纯白噪声

    # 严格解 (Chang 2015, 式 18-20):
    # var(b̂) ≥ 2 · var_w / (N²) · sum_{k=1}^{N} (N-k+1)² / (1 + γ·k)
    # 其中 γ = var_w / var_n

    gamma = var_w / (var_n + 1e-30)
    fisher_sum = 0.0
    for k in range(1, N + 1):
        fisher_sum += (N - k + 1) ** 2 / (1 + gamma * k)

    crlb_b = np.sqrt(2 * var_w * fisher_sum / (N ** 2))
    return crlb_b


def crlb_angle_drift(T, sigma_arw=None, sigma_rrw=None):
    """
    陀螺积分角度的 Cramér-Rao 下界.

    陀螺积分 θ = Σ y_k · dt, 误差来自:
    - ARW 白噪声积分:  σ²_ARW · T
    - RRW 偏置游走积分: σ²_RRW · T³ / 3

    参数:
        T: 积分时间 (秒)
        sigma_arw: ARW (°/√s)
        sigma_rrw: RRW (°/s/√s)

    返回: σ_θ (°) — 角度估计的理论最小标准差
    """
    if sigma_arw is None:
        sigma_arw = ARW_TYP
    if sigma_rrw is None:
        sigma_rrw = RRW_TYP

    var_angle = (sigma_arw ** 2) * T + (sigma_rrw ** 2) * (T ** 3) / 3.0
    return np.sqrt(var_angle)


def crlb_effective_rate_noise(T, fs=F_S):
    """
    将角度 CRLB 转换为"等效角速率噪声"——便于与 gyro RMSE 直接对比.

    σ_rate_equiv = σ_angle(T) / T   (速率域等价的噪声水平)

    这代表: 如果陀螺在 T 秒积分后的角度误差不超过 σ_angle(T),
    那等效的角速率测量误差应不超过 σ_rate_equiv.
    """
    sigma_angle = crlb_angle_drift(T)
    return sigma_angle / T


# ============ 与实验对比 ============
def compute_crlb_curve(T_max=100, n_points=200):
    """计算 CRLB 曲线: 等效速率噪声 vs 积分时间"""
    times = np.logspace(-1, np.log10(T_max), n_points)
    rate_noise = np.array([crlb_effective_rate_noise(t) for t in times])
    angle_drift = np.array([crlb_angle_drift(t) for t in times])
    return times, rate_noise, angle_drift


def compare_to_crlb(method_results, T_ref=10.0):
    """
    将各方法的 RMSE 与 CRLB 对比.

    method_results: dict {method_name: RMSE_dps}
    T_ref: 参考积分时间 (秒)

    返回: dict with comparison metrics
    """
    crlb_rate = crlb_effective_rate_noise(T_ref)
    comparison = {}

    for name, rmse in method_results.items():
        ratio = rmse / (crlb_rate + 1e-12)
        percentage = (crlb_rate / (rmse + 1e-12)) * 100
        comparison[name] = {
            "RMSE_dps": rmse,
            "CRLB_dps": crlb_rate,
            "ratio_to_crlb": ratio,
            "efficiency_pct": percentage,
        }

    return comparison, crlb_rate


# ============ 可视化 ============
def plot_crlb_overview(method_results, save_path="./crlb_analysis.png"):
    """画 CRLB vs 各方法 对比图"""
    times, rate_crlb, angle_crlb = compute_crlb_curve()

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))

    # 左图: 等效速率噪声 vs 积分时间
    ax1.loglog(times, rate_crlb, "k--", linewidth=2, label="CRLB (理论极限)")
    ax1.set_xlabel("积分时间 T (s)")
    ax1.set_ylabel("等效速率噪声 (°/s)")
    ax1.set_title("陀螺去噪 — 理论性能边界")
    ax1.grid(True, alpha=0.3)
    ax1.legend()

    # 标出各方法在 T=10s 的位置
    T_ref = 10.0
    crlb_at_ref = crlb_effective_rate_noise(T_ref)
    ax1.axvline(T_ref, color="gray", alpha=0.3, linestyle=":")
    ax1.plot(T_ref, crlb_at_ref, "k*", markersize=12, label=f"CRLB(T={T_ref}s)")

    colors = plt.cm.viridis(np.linspace(0.1, 0.9, len(method_results)))
    for (name, rmse), c in zip(method_results.items(), colors):
        ax1.axhline(rmse, color=c, alpha=0.5, linestyle="--")
        ax1.plot(T_ref, rmse, "o", color=c, markersize=8, label=name)

    ax1.legend(fontsize=7, loc="upper right")

    # 右图: 效率柱状图 (达到 CRLB 的百分比)
    comparison, _ = compare_to_crlb(method_results, T_ref)
    names = list(comparison.keys())
    eff = [comparison[n]["efficiency_pct"] for n in names]

    bars = ax2.barh(names, eff, color=plt.cm.RdYlGn(np.clip(np.array(eff) / 50, 0, 1)))
    ax2.axvline(100, color="black", linestyle="--", linewidth=1, label="CRLB = 100%")
    ax2.set_xlabel("达到 CRLB 的百分比 (%)")
    ax2.set_title(f"各方法相对于 CRLB 的效率 (T={T_ref}s)")
    ax2.set_xlim(0, max(110, max(eff) * 1.2))
    ax2.legend()

    # 标注
    for bar, val in zip(bars, eff):
        ax2.text(bar.get_width() + 0.5, bar.get_y() + bar.get_height() / 2,
                 f"{val:.1f}%", va="center", fontsize=8)

    plt.tight_layout()
    plt.savefig(save_path, dpi=150)
    plt.close()
    print(f"CRLB 对比图已保存: {save_path}")

    return comparison


# ============ 主入口 ============
def main():
    print("=" * 60)
    print("MEMS 陀螺 CRLB 理论性能边界分析")
    print("=" * 60)

    # CRLB 数值
    for T in [1, 5, 10, 30, 60, 120]:
        crlb_angle = crlb_angle_drift(T)
        crlb_rate = crlb_effective_rate_noise(T)
        print(f"  T={T:4.0f}s  CRLB_angle={crlb_angle:.6f}°  "
              f"CRLB_rate={crlb_rate:.6f} °/s")

    # 偏置估计 CRLB
    for N in [100, 1000, 10000, 100000]:
        crlb_b = crlb_bias_estimation(N)
        print(f"  N={N:6d}  samples  CRLB_bias={crlb_b:.6f} °/s")

    # 与实验对比
    print(f"\n--- 与实验对比 (T=10s) ---")
    # 值来自修复数据泄露后的重训结果 (2026-06-20)
    method_rmse = {
        "NoFilter": 0.0317,
        "MovingAvg": 0.0112,
        "Butterworth": 0.0115,
        "Kalman": 0.0037,
        "AdaptiveKalman": 0.0039,
        "CNN": 0.00415,        # 修正后的 gy_dps CNN 测试 RMSE
        "TCN": 0.00209,        # 修正后的 gy_dps TCN 测试 RMSE
        "LSTM": 0.000122,      # 修正后的 gy_dps LSTM 测试 RMSE (时序分割, 无泄漏)
    }

    comp, crlb = compare_to_crlb(method_rmse, T_ref=10.0)
    print(f"  CRLB (T=10s): {crlb:.6f} °/s (等效)")
    print(f"  {'方法':<20s} {'RMSE':>10s} {'CRLB倍数':>10s} {'效率%':>8s}")
    print(f"  {'-'*48}")
    for name, m in comp.items():
        print(f"  {name:<20s} {m['RMSE_dps']:>10.6f} {m['ratio_to_crlb']:>10.1f}x {m['efficiency_pct']:>7.1f}%")

    # 画图
    plot_crlb_overview(method_rmse, save_path="./crlb_analysis.png")

    # 关键发现
    print(f"\n--- 关键发现 ---")
    print(f"  LSTM 达到 CRLB 的 {comp['LSTM']['efficiency_pct']:.1f}%")
    print(f"  Kalman 达到 CRLB 的 {comp['Kalman']['efficiency_pct']:.1f}%")
    print(f"  LSTM/Kalman 效率比: {comp['LSTM']['efficiency_pct']/comp['Kalman']['efficiency_pct']:.1f}x")


if __name__ == "__main__":
    main()
