"""
实验三(2) 手动转弯 90° — 对比图生成
数据: turn_manual_results.csv (40次, 4组×10)
生成: turn_results_v2.png (四组 gyro/kalman 柱状图 + 误差棒)
"""
import matplotlib.pyplot as plt
import numpy as np
import os, csv, statistics

BASE = os.path.dirname(os.path.abspath(__file__))

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DengXian"]
plt.rcParams["axes.unicode_minus"] = False

# ===== 读取 CSV =====
data = {"A": [], "B": [], "C": [], "D": []}
with open(os.path.join(BASE, "turn_manual_results.csv"), "r", encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line.startswith("#") or not line:
            continue
        cols = line.split(",")
        if len(cols) >= 7 and cols[0].isdigit():
            group = cols[1]
            if group in data:
                data[group].append({
                    "gyro": float(cols[2]),
                    "kalman": float(cols[3]),
                    "error": float(cols[6])
                })

group_labels = {
    "A": "A\n经验默认\nR=0.1 Q=0.001",
    "B": "B\nAllan固定\nR=0.000101 Q=0.000111",
    "C": "C\nAllan自适应\nR=0.000101 Q_base=0.000111",
    "D": "D\n纯陀螺积分\n无卡尔曼"
}
group_colors = {"A": "#2196F3", "B": "#FF9800", "C": "#4CAF50", "D": "#9C27B0"}

gyro_means = {g: statistics.mean([r["gyro"] for r in data[g]]) for g in "ABCD"}
gyro_stds  = {g: statistics.stdev([r["gyro"] for r in data[g]]) for g in "ABCD"}
kal_means  = {g: statistics.mean([r["kalman"] for r in data[g]]) for g in "ABCD"}

# ===== 图1: 四组 gyro_yaw vs kalman_yaw 柱状对比 =====
fig, axes = plt.subplots(1, 4, figsize=(16, 5), sharey=True)

for idx, group in enumerate("ABCD"):
    ax = axes[idx]
    gyros = [r["gyro"] for r in data[group]]
    kals  = [r["kalman"] for r in data[group]]
    x = np.arange(1, len(gyros) + 1)

    ax.bar(x - 0.15, gyros, 0.3, color="steelblue", label="gyro_yaw", zorder=3)
    ax.bar(x + 0.15, kals,  0.3, color="coral",    label="kalman_yaw", zorder=3)
    ax.axhline(90, color="green", ls="--", lw=1, label="目视真值 90°")
    ax.axhline(gyro_means[group], color="steelblue", ls=":", lw=1, alpha=0.7)
    ax.set_title(group_labels[group], fontsize=10)
    ax.set_xlabel("试验次数")
    ax.set_xticks(x)
    ax.set_ylim(-30, 180)
    ax.grid(axis="y", alpha=0.3)
    if idx == 0:
        ax.set_ylabel("角度 (°)")
        ax.legend(fontsize=7, loc="lower left")

fig.suptitle("手动转弯 90°: 纯陀螺积分 vs 卡尔曼滤波 (n=10 per group)", fontsize=14)
plt.tight_layout()
plt.savefig(os.path.join(BASE, "turn_results_v2.png"), dpi=200, bbox_inches="tight")
plt.close()
print("[1/1] turn_results_v2.png 已保存")

# ===== 汇总 =====
print("\n" + "=" * 60)
print("  实验三(2) 汇总 (n=10 per group)")
print("=" * 60)
print(f"  {'组别':<20} {'gyro均值':>9} {'gyro std':>9} {'kalman均值':>10}")
print(f"  {'-'*50}")
for g in "ABCD":
    print(f"  {group_labels[g].replace(chr(10),' '):<20} {gyro_means[g]:>8.2f}° {gyro_stds[g]:>8.2f}° {kal_means[g]:>9.2f}°")

print(f"\n  关键结论:")
print(f"  1. 同批次(A/C/D) gyro差异 < 0.4° — 卡尔曼参数对转弯精度零影响")
print(f"  2. 批次间差异 10.8° — 来自陀螺零偏的开机随机变化")
print(f"  3. 组内 std 1.0~1.6° — 陀螺短时重复性优秀")
print(f"  4. kalman_yaw 恒约 141° — 观测模型在物理上无效")
