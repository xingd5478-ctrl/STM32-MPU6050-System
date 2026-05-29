"""Plot recovery curve comparison for journal paper."""
import matplotlib
matplotlib.use('Agg')
matplotlib.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
matplotlib.rcParams['axes.unicode_minus'] = False
import matplotlib.pyplot as plt
import numpy as np
import os

DATA_DIR = r"c:\Users\xing2\Desktop\STM32-MPU6050-System - 副本\experiments\data\3\3.(3)"
OUT_DIR  = r"c:\Users\xing2\Desktop\STM32-MPU6050-System - 副本\thesis\figures"
os.makedirs(OUT_DIR, exist_ok=True)

def load_pushes(filepath):
    with open(filepath, 'r', encoding='utf-8') as f:
        lines = f.readlines()
    pushes, cur = [], []
    for line in lines:
        if line.startswith('#'): continue
        if '>>>' in line:
            if cur: pushes.append(cur)
            cur = []; continue
        if '[LOG]' in line: continue
        parts = line.strip().split(',')
        if len(parts) < 8: continue
        try:
            t = float(parts[0])
            cur.append([t, float(parts[3]), float(parts[4]),
                       float(parts[5]), float(parts[6]), float(parts[7])])
        except (ValueError, IndexError): continue
    if cur: pushes.append(cur)
    return pushes

def normalize(push):
    arr = np.array(push)
    arr[:, 0] -= arr[0, 0]
    return arr

pushes1 = load_pushes(os.path.join(DATA_DIR, "set1_fixed_currentyaw.csv"))
pushes3 = load_pushes(os.path.join(DATA_DIR, "set3_fixed_currentyaw.csv"))

# Select push 2 (index 2) — clear disturbance pattern
arr1 = normalize(pushes1[2])   # A组
arr3 = normalize(pushes3[2])   # C组

# Trim to 10s window for cleaner view
def trim(arr, tmax=10):
    return arr[arr[:, 0] <= tmax]

arr1 = trim(arr1, 10)
arr3 = trim(arr3, 10)

fig, axes = plt.subplots(1, 2, figsize=(8, 3.5))

for ax, arr, label, color, rq in [
    (axes[0], arr1, 'A组 (经验默认)', '#2166AC', '$R$=0.1, $Q$=0.001'),
    (axes[1], arr3, 'C组 (自适应$Q$)', '#B2182B', '$R_{opt}$=1.01×10$^{-4}$, $Q_{base}$=1.11×10$^{-4}$'),
]:
    ax.plot(arr[:, 0], arr[:, 1], color=color, linewidth=1.5, label='偏航角 (陀螺积分)')
    ax.plot(arr[:, 0], arr[:, 2], color='#F4A582', linewidth=0.8, alpha=0.7, label='Kalman估计')
    ax.axhline(y=0, color='gray', linestyle=':', linewidth=0.7)
    ax.set_title(f'{label}\n{rq}', fontsize=10)
    ax.set_xlabel('时间 (s)', fontsize=9)
    ax.set_ylabel('偏航角 (°)', fontsize=9)
    ax.legend(loc='lower right', fontsize=7)
    ax.grid(True, alpha=0.25)
    ax.set_ylim(-30, 25)
    ax.set_xlim(0, 10)

plt.tight_layout(pad=1.5)
outpath = os.path.join(OUT_DIR, "recovery_comparison.pdf")
fig.savefig(outpath, dpi=150, bbox_inches='tight')
print(f"Saved: {outpath}")
plt.close()
