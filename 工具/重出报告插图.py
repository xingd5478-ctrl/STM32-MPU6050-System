# -*- coding: utf-8 -*-
"""按报告自身口径重出三张插图（2026-10-08）
1) 图4-1  ISS 增益与三区边界（Pitch 清洗值 R/Q=4.34, sup γ = 1+R/Q = 5.34）
2) 图6-1  OQI 三通道正反面对照（§6.6 OQI + §6.5 清洗后 RMSE 改善）
3) 图6-3  闭环仿真传递（表6-5 清洗后口径）
"""
import os, numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei"]
plt.rcParams["axes.unicode_minus"] = False

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "重新出图")
os.makedirs(OUT, exist_ok=True)

# ---------------- 图4-1：ISS 增益与三区边界 ----------------
RQ = 4.34                     # Pitch 通道逐轴标定 R/Q
SUP = 1.0 + RQ                # 上确界 5.34

def gamma(b):
    b = np.asarray(b, dtype=float)
    return (1.0 + RQ) * b / (b + RQ)

fig, ax = plt.subplots(figsize=(9.2, 5.6))
b = np.logspace(0, 3.2, 600)
ax.semilogx(b, gamma(b), color="#1f3b73", lw=2.6, zorder=4)
ax.axhline(SUP, color="#8a8a8a", ls="--", lw=1.4, zorder=3)

ax.axvspan(b[0], 20, color="#2ecc71", alpha=0.10, zorder=1)
ax.axvspan(20, 100, color="#f0b429", alpha=0.12, zorder=1)
ax.axvspan(100, b[-1], color="#e74c3c", alpha=0.09, zorder=1)

ax.text(3.0, 1.35, "稳健区  β_max ≤ 20", color="#1e8449", fontsize=13, ha="center", fontweight="bold")
ax.text(46, 1.35, "过渡区  20 < β_max ≤ 100", color="#b9770e", fontsize=13, ha="center", fontweight="bold")
ax.text(360, 1.35, "饱和区  β_max > 100", color="#b03a2e", fontsize=13, ha="center", fontweight="bold")

pts = [(10, "#1e8449", (-36, -4), "right"),
       (20, "#1e8449", (-30, 10), "right"),
       (100, "#b9770e", (-8, -34), "center"),
       (180, "#b03a2e", (12, 18), "left")]
for xb, c, off, ha in pts:
    yb = float(gamma(xb))
    ax.scatter([xb], [yb], s=95, color=c, zorder=6, edgecolors="black", lw=0.8)
    ax.annotate(f"β_max={xb:g}\nγ={yb:.2f}", (xb, yb), textcoords="offset points",
                xytext=off, fontsize=10.5, color=c, ha=ha, fontweight="bold")

ax.text(1.15, SUP + 0.06, "上确界  sup γ = 5.34", color="#555555", fontsize=11.5, va="bottom")
ax.set_xlabel("上界 β_max（对数轴）", fontsize=12)
ax.set_ylabel("ISS 增益 γ(β_max)", fontsize=12)
ax.set_title("有界自适应 Q 的 ISS 增益与三区边界（Pitch，R/Q = 4.34）", fontsize=13.5, fontweight="bold")
ax.set_ylim(1.2, 5.8)
ax.set_xlim(1, 1e3)
ax.grid(True, which="both", alpha=0.22)
fig.tight_layout()
fig.savefig(os.path.join(OUT, "图4-1_ISS增益与三区边界.png"), dpi=200, bbox_inches="tight")
plt.close(fig)
print("saved 图4-1")

# ---------------- 图6-1：OQI 三通道正反面对照 ----------------
ch = ["Yaw", "Roll", "Pitch"]
oqi = {"Yaw": 0.018, "Roll": 0.720, "Pitch": 0.958}          # §6.6 实测
gain = {"Yaw": 1.00, "Roll": 1.69, "Pitch": 1.58}            # §6.5 清洗后改善
col = {"Yaw": "#e74c3c", "Roll": "#2ecc71", "Pitch": "#3498db"}
mk = {"Yaw": "X", "Roll": "s", "Pitch": "o"}

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.6, 5.2))

ax1.axhspan(0.6, 1.05, color="#e74c3c", alpha=0.06)
ax1.axhspan(1.2, 2.4, color="#2ecc71", alpha=0.07)
ax1.axhline(1.0, color="gray", ls="--", lw=1)
ax1.axvline(0.5, color="orange", ls=":", lw=1.6)
for c in ch:
    ax1.scatter(oqi[c], gain[c], s=260, color=col[c], marker=mk[c],
                edgecolors="black", lw=1.1, zorder=5,
                label=f"{c}：OQI={oqi[c]:.3f}，增益 {gain[c]:.2f}×")
ax1.annotate("偏航：水平面无重力投影\nOQI≈0，映射无效", xy=(oqi["Yaw"], gain["Yaw"]),
             xytext=(0.16, 1.62), fontsize=9.5, color="#b03a2e",
             arrowprops=dict(arrowstyle="->", color="#b03a2e", alpha=0.7))
ax1.annotate("俯仰/横滚：重力投影可靠\nOQI≈0.7~1.0，映射有效", xy=(oqi["Pitch"], gain["Pitch"]),
             xytext=(0.36, 1.95), fontsize=9.5, color="#1f6fb2",
             arrowprops=dict(arrowstyle="->", color="#1f6fb2", alpha=0.7))
ax1.set_xlim(-0.05, 1.05); ax1.set_ylim(0.7, 2.4)
ax1.set_xlabel("观测质量指数 OQI", fontsize=11.5)
ax1.set_ylabel("RMSE 改善倍数（经验默认 / Allan）", fontsize=11.5)
ax1.set_title("观测质量决定 Allan 映射是否有效\n（三通道正反面对照）", fontsize=12, fontweight="bold")
ax1.legend(fontsize=9, loc="upper left")
ax1.grid(True, alpha=0.25)

x = np.arange(2); w = 0.35
emp = [1.251, 2.014]; allan = [0.790, 1.191]                 # §6.5 表6-4 清洗后
ax2.bar(x - w/2, emp, w, color="#e67e22", alpha=0.85, label="A 经验默认")
ax2.bar(x + w/2, allan, w, color="#27ae60", alpha=0.85, label="B Allan 固定")
for xi, (a, bb) in enumerate(zip(emp, allan)):
    ax2.text(xi - w/2, a + 0.05, f"{a:.3f}", ha="center", fontsize=10, fontweight="bold")
    ax2.text(xi + w/2, bb + 0.05, f"{bb:.3f}", ha="center", fontsize=10, fontweight="bold")
    ax2.text(xi, max(a, bb) + 0.28, f"{a/bb:.2f}×", ha="center", fontsize=11.5,
             fontweight="bold", color="#1f6fb2")
ax2.set_xticks(x); ax2.set_xticklabels(["Pitch", "Roll"], fontsize=11.5)
ax2.set_ylabel("姿态角 RMSE (°)", fontsize=11.5)
ax2.set_ylim(0, 2.6)
ax2.set_title("Pitch/Roll 通道：Allan 固定 vs 经验默认\n（RMSE，n=10）", fontsize=12, fontweight="bold")
ax2.legend(fontsize=10)
ax2.grid(True, axis="y", alpha=0.25)

fig.tight_layout()
fig.savefig(os.path.join(OUT, "图6-1_OQI正反面对照.png"), dpi=200, bbox_inches="tight")
plt.close(fig)
print("saved 图6-1")

# ---------------- 图6-3：闭环仿真传递 ----------------
label = ["A 经验默认", "B Allan 优化", "C 自适应"]
colors = ["#e74c3c", "#2ecc71", "#3498db"]
pitch = [2.2095, 1.2336, 1.2336]
roll = [1.3457, 0.5725, 0.5725]

fig, axes = plt.subplots(1, 2, figsize=(12.2, 5.0))
for axx, vals, name in [(axes[0], pitch, "Pitch"), (axes[1], roll, "Roll")]:
    bars = axx.bar(np.arange(3), vals, 0.62, color=colors, alpha=0.88,
                   edgecolor="gray", lw=0.6)
    for bb, v in zip(bars, vals):
        axx.text(bb.get_x() + bb.get_width()/2, v + 0.03, f"{v:.4f}",
                 ha="center", fontsize=10.5, fontweight="bold")
    axx.annotate("", xy=(1, vals[1] + 0.20), xytext=(0, vals[0] + 0.20),
                 arrowprops=dict(arrowstyle="->", color="#1f6fb2", lw=1.8))
    axx.text(0.5, max(vals) + 0.34, f"改善 {vals[0]/vals[1]:.2f}×",
             ha="center", fontsize=12, fontweight="bold", color="#1f6fb2")
    axx.set_xticks(np.arange(3)); axx.set_xticklabels(label, fontsize=10.5)
    axx.set_ylabel("KF 姿态角 RMSE (°)", fontsize=11.5)
    axx.set_ylim(0, max(vals) * 1.35)
    axx.set_title(f"{name} 通道", fontsize=12.5, fontweight="bold")
    axx.grid(True, axis="y", alpha=0.25)
fig.suptitle("PID 闭环仿真：估计精度提升传导到控制层（KF-PID 全链路）",
             fontsize=13.5, fontweight="bold")
fig.tight_layout(rect=[0, 0, 1, 0.94])
fig.savefig(os.path.join(OUT, "图6-3_闭环仿真传递.png"), dpi=200, bbox_inches="tight")
plt.close(fig)
print("saved 图6-3")
print("OUT =", OUT)
