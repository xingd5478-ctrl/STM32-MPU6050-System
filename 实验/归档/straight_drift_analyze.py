"""
直线行走偏移实验 — 数据分析脚本
生成: 偏航距离曲线、轨迹重建、多run对比、统计报告
用法:
  python straight_drift_analyze.py data/straight_drift_PARAM3_8runs_20260504_120000.csv
  python straight_drift_analyze.py data/straight_drift_PARAM3_8runs.csv -o figures/
"""
import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os, sys, argparse
from collections import defaultdict

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

# ========== 命令行 ==========
parser = argparse.ArgumentParser(description="直线行走偏移实验数据分析")
parser.add_argument("csv_file", help="采集的CSV文件路径")
parser.add_argument("--output", "-o", default=None, help="输出目录 (默认与CSV同目录)")
parser.add_argument("--dpi", type=int, default=150)
args = parser.parse_args()

out_dir = args.output or os.path.join(os.path.dirname(os.path.abspath(args.csv_file)), "drift_figures")
os.makedirs(out_dir, exist_ok=True)

# ========== 读取数据 ==========
print(f"读取: {args.csv_file}")
with open(args.csv_file, "r", encoding="utf-8") as fh:
    lines = fh.readlines()

# 提取metadata
meta = {}
data_lines = []
for line in lines:
    line = line.strip()
    if line.startswith("#"):
        parts = line[1:].strip().split(":", 1)
        if len(parts) == 2:
            meta[parts[0].strip()] = parts[1].strip()
    elif line and not line.startswith(">>>"):
        data_lines.append(line)

param_set = meta.get("PARAM_SET", "?")
n_runs = int(meta.get("重复次数", 0))
print(f"PARAM_SET = {param_set}, 计划 {n_runs} runs, 数据行 {len(data_lines)}")

# 解析数据行: elapsed_sec,run,prefix,tick,gyro_yaw,kalman_yaw,acc_angle,gyro_dps,Q,acc_var,at8236,dist,enc_yaw
records = []
for line in data_lines:
    parts = line.split(",")
    if len(parts) < 13:
        continue
    try:
        elapsed = float(parts[0])
        run = int(parts[1])
        prefix = parts[2].strip()
        if prefix not in ('K', 'G'):
            continue
        tick = int(parts[3])
        gyro_yaw = float(parts[4])
        kalman_yaw = float(parts[5])
        acc_angle = float(parts[6])
        gyro_dps = float(parts[7])
        Q_val = float(parts[8])
        acc_var = float(parts[9])
        at8236 = int(parts[10])
        dist_mm = float(parts[11])
        enc_yaw = float(parts[12])
        records.append({
            'elapsed': elapsed, 'run': run, 'prefix': prefix,
            'tick': tick, 'gyro_yaw': gyro_yaw, 'kalman_yaw': kalman_yaw,
            'acc_angle': acc_angle, 'gyro_dps': gyro_dps, 'Q': Q_val,
            'acc_var': acc_var, 'at8236': at8236, 'dist_mm': dist_mm,
            'enc_yaw': enc_yaw
        })
    except (ValueError, IndexError):
        continue

df = pd.DataFrame(records)
if len(df) == 0:
    print("错误: 未解析到有效数据行")
    sys.exit(1)

# 按run分组, 去除每run开头tick=0之前的无效数据
runs = {}
for run_id in sorted(df['run'].unique()):
    sub = df[df['run'] == run_id].copy()
    # 找到第一个tick>0的行作为开始
    valid = sub[sub['tick'] > 0]
    if len(valid) < 20:
        continue
    valid = valid.sort_values('tick')
    valid['t0_s'] = (valid['tick'] - valid['tick'].iloc[0]) / 1000.0
    valid['dist_m'] = valid['dist_mm'] / 1000.0
    runs[run_id] = valid

if len(runs) == 0:
    print("错误: 无有效run (tick>0 且 >=20行)")
    sys.exit(1)

print(f"有效 run 数: {len(runs)}, run IDs: {sorted(runs.keys())}")

# ========== 轨迹重建 ==========
def reconstruct_trajectory(sub):
    """从距离和kalman偏航角重建2D轨迹"""
    dist = sub['dist_mm'].values
    yaw = np.deg2rad(sub['kalman_yaw'].values)
    d_dist = np.diff(dist, prepend=dist[0])
    # 用前后yaw的平均值作为该段的朝向
    yaw_mid = (yaw + np.roll(yaw, -1)) / 2.0
    yaw_mid[-1] = yaw[-1]
    dx = np.cos(yaw_mid) * d_dist
    dy = np.sin(yaw_mid) * d_dist
    x = np.cumsum(dx) / 1000.0  # m
    y = np.cumsum(dy) / 1000.0
    sub = sub.copy()
    sub['traj_x'] = x
    sub['traj_y'] = y
    return sub

for run_id in runs:
    runs[run_id] = reconstruct_trajectory(runs[run_id])

# ========== 颜色映射 ==========
cmap = plt.cm.viridis
colors = [cmap(i / max(1, len(runs) - 1)) for i in range(len(runs))]
run_colors = {rid: colors[i] for i, rid in enumerate(sorted(runs.keys()))}

# ========== 图1: 偏航角 vs 距离 (核心偏移曲线) ==========
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

ax = axes[0]
for run_id in sorted(runs.keys()):
    sub = runs[run_id]
    ax.plot(sub['dist_m'], sub['kalman_yaw'], color=run_colors[run_id],
            lw=1.2, alpha=0.85, label=f'Run {run_id}')
ax.set_xlabel('Distance (m)')
ax.set_ylabel('Kalman Yaw (deg)')
ax.set_title(f'(a) 偏航角 vs 距离 — PARAM{param_set}')
ax.legend(fontsize=7, ncol=2)
ax.grid(True, alpha=0.3)
ax.axhline(y=0, color='gray', lw=0.5, ls='--')

ax = axes[1]
# 也画 encoder_yaw 对比
for run_id in sorted(runs.keys()):
    sub = runs[run_id]
    ax.plot(sub['dist_m'], sub['enc_yaw'], color=run_colors[run_id],
            lw=1.0, alpha=0.7, ls='--', label=f'Run {run_id} enc')
ax.set_xlabel('Distance (m)')
ax.set_ylabel('Encoder Yaw (deg)')
ax.set_title(f'(b) 编码器偏航角 vs 距离 — PARAM{param_set}')
ax.legend(fontsize=7, ncol=2)
ax.grid(True, alpha=0.3)
ax.axhline(y=0, color='gray', lw=0.5, ls='--')

plt.tight_layout()
fig.savefig(os.path.join(out_dir, '01_yaw_vs_distance.png'), dpi=args.dpi)
plt.close()
print('[OK] 01_yaw_vs_distance.png')

# ========== 图2: 轨迹重建 (x, y) ==========
fig, ax = plt.subplots(figsize=(8, 8))
for run_id in sorted(runs.keys()):
    sub = runs[run_id]
    ax.plot(sub['traj_x'], sub['traj_y'], color=run_colors[run_id],
            lw=1.5, alpha=0.85, label=f'Run {run_id}')

# 理想轨迹 (y=0)
max_x = max(s['traj_x'].max() for s in runs.values())
ax.plot([0, max_x], [0, 0], 'k--', lw=1.0, alpha=0.5, label='Ideal (y=0)')

ax.set_xlabel('X (m)')
ax.set_ylabel('Y (m)')
ax.set_title(f'Trajectory Reconstruction — PARAM{param_set}')
ax.legend(fontsize=7, ncol=2)
ax.grid(True, alpha=0.3)
ax.set_aspect('equal')

# 标注终点偏移
for run_id in sorted(runs.keys()):
    sub = runs[run_id]
    x_end = sub['traj_x'].iloc[-1]
    y_end = sub['traj_y'].iloc[-1]
    ax.plot(x_end, y_end, 'o', color=run_colors[run_id], ms=6)
    ax.annotate(f'R{run_id}', (x_end, y_end), fontsize=7,
                textcoords="offset points", xytext=(5, 5))

plt.tight_layout()
fig.savefig(os.path.join(out_dir, '02_trajectory.png'), dpi=args.dpi)
plt.close()
print('[OK] 02_trajectory.png')

# ========== 图3: 每个run单独子图 — kalman_yaw vs distance ==========
n_runs_actual = len(runs)
ncols = min(4, n_runs_actual)
nrows = int(np.ceil(n_runs_actual / ncols))
fig, axes = plt.subplots(nrows, ncols, figsize=(4 * ncols, 3 * nrows))
if n_runs_actual == 1:
    axes = np.array([[axes]])
elif nrows == 1:
    axes = axes.reshape(1, -1)
for idx, run_id in enumerate(sorted(runs.keys())):
    r = idx // ncols
    c = idx % ncols
    ax = axes[r][c]
    sub = runs[run_id]
    ax.plot(sub['dist_m'], sub['kalman_yaw'], color='#3498DB', lw=1.5, label='Kalman yaw')
    ax.plot(sub['dist_m'], sub['enc_yaw'], color='#E74C3C', lw=1.0, ls='--', alpha=0.7, label='Enc yaw')
    ax.set_xlabel('Distance (m)')
    ax.set_ylabel('Yaw (deg)')
    ax.set_title(f'Run {run_id}')
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=7)
    ax.axhline(y=0, color='gray', lw=0.5, ls=':')
# 隐藏多余子图
for idx in range(n_runs_actual, nrows * ncols):
    r = idx // ncols
    c = idx % ncols
    axes[r][c].set_visible(False)
plt.tight_layout()
fig.savefig(os.path.join(out_dir, '03_per_run_yaw.png'), dpi=args.dpi)
plt.close()
print('[OK] 03_per_run_yaw.png')

# ========== 图4: 角速度时间序列 ==========
fig, ax = plt.subplots(figsize=(12, 4))
for run_id in sorted(runs.keys()):
    sub = runs[run_id]
    ax.plot(sub['t0_s'], sub['gyro_dps'], color=run_colors[run_id],
            lw=0.8, alpha=0.7, label=f'Run {run_id}')
ax.set_xlabel('Time (s)')
ax.set_ylabel('Gyro Z (deg/s)')
ax.set_title(f'Gyro Angular Velocity — PARAM{param_set}')
ax.legend(fontsize=7, ncol=2)
ax.grid(True, alpha=0.3)
ax.axhline(y=0, color='gray', lw=0.5, ls='--')
plt.tight_layout()
fig.savefig(os.path.join(out_dir, '04_gyro_timeseries.png'), dpi=args.dpi)
plt.close()
print('[OK] 04_gyro_timeseries.png')

# ========== 图5: 多run叠加对比 (kalman_yaw + 均值±1sigma) ==========
# 对齐到公共距离轴 (0 ~ 1.5m)
common_dist = np.linspace(0, 1.5, 150)
interp_yaws = []
for run_id in sorted(runs.keys()):
    sub = runs[run_id]
    dist = sub['dist_m'].values
    yaw = sub['kalman_yaw'].values
    # 去重 (按距离)
    _, unique_idx = np.unique(dist, return_index=True)
    unique_idx = np.sort(unique_idx)
    if len(unique_idx) < 5:
        continue
    yaw_interp = np.interp(common_dist, dist[unique_idx], yaw[unique_idx],
                           left=np.nan, right=np.nan)
    interp_yaws.append(yaw_interp)

if interp_yaws:
    interp_yaws = np.array(interp_yaws)
    mean_yaw = np.nanmean(interp_yaws, axis=0)
    std_yaw = np.nanstd(interp_yaws, axis=0)

    fig, ax = plt.subplots(figsize=(10, 5))
    for i, run_id in enumerate(sorted(runs.keys())):
        if i < len(interp_yaws):
            ax.plot(common_dist, interp_yaws[i], color=run_colors[run_id],
                    lw=0.6, alpha=0.5)
    ax.plot(common_dist, mean_yaw, 'k-', lw=2.0, label='Mean')
    ax.fill_between(common_dist, mean_yaw - std_yaw, mean_yaw + std_yaw,
                    alpha=0.2, color='gray', label='±1σ')
    ax.set_xlabel('Distance (m)')
    ax.set_ylabel('Kalman Yaw (deg)')
    ax.set_title(f'Multi-Run Overlay — PARAM{param_set} ({len(interp_yaws)} runs)')
    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.3)
    ax.axhline(y=0, color='gray', lw=0.5, ls='--')
    plt.tight_layout()
    fig.savefig(os.path.join(out_dir, '05_multirun_overlay.png'), dpi=args.dpi)
    plt.close()
    print('[OK] 05_multirun_overlay.png')

# ========== 统计指标 ==========
print(f"\n{'='*70}")
print(f"  直线行走偏移实验 — 统计报告 (PARAM{param_set})")
print(f"{'='*70}")

stats = {}
for run_id in sorted(runs.keys()):
    sub = runs[run_id]
    dist = sub['dist_m'].values
    yaw = sub['kalman_yaw'].values
    traj_y = sub['traj_y'].values

    # 线性拟合 yaw vs distance → 漂移率 (deg/m)
    mask = dist < 1.4  # 排除末尾减速段
    if mask.sum() > 10:
        coeffs = np.polyfit(dist[mask], yaw[mask], 1)
        drift_rate = coeffs[0]  # deg/m
    else:
        drift_rate = np.nan

    stats[run_id] = {
        'duration_s': sub['t0_s'].iloc[-1],
        'distance_m': dist[-1],
        'final_yaw_deg': yaw[-1],
        'max_abs_yaw_deg': np.abs(yaw).max(),
        'yaw_range_deg': yaw.max() - yaw.min(),
        'drift_rate_deg_per_m': drift_rate,
        'lateral_dev_mm': traj_y[-1] * 1000,  # mm
        'max_lateral_dev_mm': np.abs(traj_y).max() * 1000,
        'mean_gyro_dps': sub['gyro_dps'].mean(),
        'std_gyro_dps': sub['gyro_dps'].std(),
    }

# 打印表格
header = f"{'Run':>4} {'时长s':>7} {'距离m':>7} {'终偏航°':>9} {'漂移率°/m':>10} {'侧偏mm':>8} {'最大侧偏mm':>10} {'max|yaw|°':>10}"
print(header)
print("-" * len(header))
for run_id in sorted(stats.keys()):
    s = stats[run_id]
    print(f"{run_id:4d} {s['duration_s']:7.2f} {s['distance_m']:7.3f} "
          f"{s['final_yaw_deg']:9.2f} {s['drift_rate_deg_per_m']:10.2f} "
          f"{s['lateral_dev_mm']:8.0f} {s['max_lateral_dev_mm']:10.0f} "
          f"{s['max_abs_yaw_deg']:10.2f}")

# 汇总
drift_rates = [s['drift_rate_deg_per_m'] for s in stats.values() if not np.isnan(s['drift_rate_deg_per_m'])]
final_yaws = [s['final_yaw_deg'] for s in stats.values()]
lateral_devs = [s['lateral_dev_mm'] for s in stats.values()]

print(f"\n{'─'*70}")
print(f"  汇总统计 ({len(stats)} runs)")
print(f"{'─'*70}")
if drift_rates:
    print(f"  漂移率 (deg/m):  均值={np.mean(drift_rates):.2f}, 标准差={np.std(drift_rates):.2f}, "
          f"范围=[{np.min(drift_rates):.2f}, {np.max(drift_rates):.2f}]")
print(f"  终点偏航 (deg):   均值={np.mean(final_yaws):.2f}, 标准差={np.std(final_yaws):.2f}, "
      f"范围=[{np.min(final_yaws):.2f}, {np.max(final_yaws):.2f}]")
print(f"  侧向偏移 (mm):    均值={np.mean(lateral_devs):.0f}, 标准差={np.std(lateral_devs):.0f}, "
      f"范围=[{np.min(lateral_devs):.0f}, {np.max(lateral_devs):.0f}]")

# ========== 图6: 统计指标柱状图 ==========
metric_groups = [
    ('final_yaw_deg', 'Final Yaw (deg)'),
    ('drift_rate_deg_per_m', 'Drift Rate (deg/m)'),
    ('lateral_dev_mm', 'Lateral Deviation (mm)'),
    ('max_abs_yaw_deg', 'Max |Yaw| (deg)'),
]
fig, axes = plt.subplots(1, 4, figsize=(16, 4))
run_labels = [f'R{rid}' for rid in sorted(stats.keys())]
for i, (key, title) in enumerate(metric_groups):
    ax = axes[i]
    vals = [stats[rid][key] for rid in sorted(stats.keys())]
    bars = ax.bar(run_labels, vals, color=[run_colors[rid] for rid in sorted(stats.keys())],
                  alpha=0.85, edgecolor='gray', lw=0.5)
    ax.set_title(title, fontsize=10)
    ax.tick_params(axis='x', labelsize=8)
    ax.grid(True, alpha=0.3, axis='y')
    # 标注数值
    for bar, v in zip(bars, vals):
        va = 'bottom' if v >= 0 else 'top'
        offset = 0.02 * (max(vals) - min(vals)) if max(vals) != min(vals) else 0.1
        ax.text(bar.get_x() + bar.get_width() / 2,
                v + offset if v >= 0 else v - offset,
                f'{v:.1f}', ha='center', va=va, fontsize=7)

plt.tight_layout()
fig.savefig(os.path.join(out_dir, '06_metrics_bar.png'), dpi=args.dpi)
plt.close()
print('[OK] 06_metrics_bar.png')

print(f"\n所有图表已保存至: {out_dir}/")
