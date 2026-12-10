"""生成论文 Fig X: Allan方差 log-log 拟合图 (Z轴陀螺实测数据)"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy import optimize
import os

FS = 100.0
GYRO_SCALE = 131.0
SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints_deep")

# ---- 加载2小时静态数据 ----
csv_path = os.path.abspath(os.path.join(
    os.path.dirname(__file__), "..", "..", "matlab", "experiments", "experiment1_static_2h.csv"))

print(f"Loading: {csv_path}")
data = np.loadtxt(csv_path, delimiter=",", skiprows=1, usecols=13, dtype=np.float32)  # gz_dps (col 13, 0-indexed)
data = data[np.isfinite(data)]
signal = data - np.mean(data)
print(f"  {len(signal)} frames, std={np.std(signal):.4f} deg/s")


# ---- Allan variance ----
def compute_allan(x, fs=FS):
    x = np.asarray(x).ravel()
    n = len(x)
    max_pow = int(np.floor(np.log2(n))) - 1
    taus, sigmas = [], []
    for p in range(1, max_pow + 1):
        m = 2 ** p
        n_clusters = n // m
        if n_clusters < 2: break
        clusters = x[:n_clusters * m].reshape(n_clusters, m)
        means = clusters.mean(axis=1)
        avar = 0.5 * np.mean(np.diff(means) ** 2)
        taus.append(m / fs)
        sigmas.append(np.sqrt(avar))
    tau = np.array(taus)
    sigma = np.array(sigmas)
    valid = (tau > 0) & np.isfinite(sigma) & (sigma > 1e-20)
    return tau[valid], sigma[valid]

tau, sigma = compute_allan(signal)
print(f"  Allan: {len(tau)} points, tau range [{tau[0]:.3f}, {tau[-1]:.1f}] s")


# ---- Three-component fit ----
def model(t, N, B, K):
    return np.sqrt(N**2 / t + B**2 + K**2 * t / 3.0)

log_tau = np.log10(tau + 1e-30)
log_sig = np.log10(sigma + 1e-30)

# Initial guesses
short = tau < np.median(tau) * 0.3
N0 = 0.1
if short.sum() >= 3:
    p = np.polyfit(log_tau[short], log_sig[short], 1)
    N0 = np.clip(10**(p[1] + 0.5*np.mean(log_tau[short])), 0.001, 2.0)
B0 = np.clip(np.min(sigma) * 0.664, 1e-8, 0.1)
long = tau > np.median(tau) * 3.0
K0 = 0.1
if long.sum() >= 3:
    K0 = np.clip(10**(log_sig[long][-1] - 0.5*log_tau[long][-1]) * np.sqrt(3.0), 0.0001, 2.0)

popt, _ = optimize.curve_fit(model, tau, sigma, p0=[N0, B0, K0],
                              bounds=([1e-6, 0, 1e-6], [10, 1, 10]), maxfev=20000)
N, B, K = popt
sigma_fit = model(tau, N, B, K)
r2 = 1 - np.sum((sigma - sigma_fit)**2) / np.sum((sigma - np.mean(sigma))**2)

print(f"  Fit: N={N:.4f} deg/s^0.5  B={B:.6f} deg/s  K={K:.4f} deg/s^1.5")
print(f"  ARW={N*60:.2f} deg/sqrt(h)  BI={B:.4f} deg/s  RRW={K*60:.2f} deg/s/sqrt(h)")
print(f"  R^2={r2:.4f}")


# ---- Plot ----
fig, ax = plt.subplots(figsize=(8, 5.5))

# Raw Allan deviation
ax.loglog(tau, sigma, "ko", markersize=3, alpha=0.6, label="Measured Allan deviation")

# Three-component fit
tau_fine = np.logspace(np.log10(tau[0]*0.5), np.log10(tau[-1]*2), 300)
sigma_total = model(tau_fine, N, B, K)
ax.loglog(tau_fine, sigma_total, "r-", linewidth=2, label=f"Fit ($R^2={r2:.3f}$)")

# Individual components
sigma_arw = model(tau_fine, N, 0, 0)
sigma_bi = model(tau_fine, 0, B, 0)
sigma_rrw = model(tau_fine, 0, 0, K)
ax.loglog(tau_fine, sigma_arw, "--", color="#3498DB", linewidth=1.2, alpha=0.7,
          label=f"ARW: N={N:.3f} $^{{\\circ}}$/$\sqrt{{\\mathrm{{s}}}}$")
ax.loglog(tau_fine, sigma_bi, "--", color="#2ECC71", linewidth=1.2, alpha=0.7,
          label=f"BI: B={B:.4f} $^{{\\circ}}$/s")
ax.loglog(tau_fine, sigma_rrw, "--", color="#F39C12", linewidth=1.2, alpha=0.7,
          label=f"RRW: K={K:.3f} $^{{\\circ}}$/s$/\sqrt{{\\mathrm{{s}}}}$")

# Annotations
mid_x = 10 ** (0.5 * (np.log10(tau[0]) + np.log10(tau[-1])))
ax.annotate(f"ARW = {N*60:.2f} $^{{\\circ}}$/$\sqrt{{\\mathrm{{h}}}}$",
            xy=(0.5, sigma_arw[np.argmin(np.abs(tau_fine - 0.5))]),
            xytext=(1.5, 0.2), fontsize=9, color="#3498DB",
            arrowprops=dict(arrowstyle="->", color="#3498DB", alpha=0.6))
ax.annotate(f"RRW = {K*60:.2f} $(^{{\\circ}}$/s)$/\sqrt{{\\mathrm{{h}}}}$",
            xy=(50, sigma_rrw[np.argmin(np.abs(tau_fine - 50))]),
            xytext=(3, 0.02), fontsize=9, color="#F39C12",
            arrowprops=dict(arrowstyle="->", color="#F39C12", alpha=0.6))

ax.set_xlabel("Cluster Time $\\tau$ (s)", fontsize=11)
ax.set_ylabel("Allan Standard Deviation $\\sigma_A(\\tau)$ ($^{\\circ}$/s)", fontsize=11)
ax.set_title("Allan Variance Analysis: MPU6050 Z-Axis Gyroscope\n"
             f"2 h Static Acquisition, 100 Hz, {len(signal)} frames",
             fontsize=12, fontweight="bold")
ax.legend(fontsize=8, loc="lower left")
ax.grid(True, alpha=0.3, which="both")
ax.set_xlim(tau[0]*0.5, tau[-1]*2)
ax.set_ylim(min(sigma)*0.3, max(sigma)*2)

plt.tight_layout()
fig.savefig(os.path.join(SAVE_DIR, "fig_allan_fit.pdf"), dpi=200, bbox_inches="tight")
fig.savefig(os.path.join(SAVE_DIR, "fig_allan_fit.png"), dpi=200, bbox_inches="tight")
plt.close()
print(f"\nSaved: fig_allan_fit.pdf / .png")
