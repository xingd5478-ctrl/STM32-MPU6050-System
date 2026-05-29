"""
抗干扰恢复实验 — 绘图脚本
支持多重复运行，显示均值±标准差，生成论文级图表
"""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import re, os, sys

plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DengXian"]
plt.rcParams["axes.unicode_minus"] = False

out_dir = os.path.dirname(os.path.abspath(__file__))
thesis_fig_dir = os.path.join(out_dir, '..', '..', '..', '..', 'thesis', 'figures')
os.makedirs(thesis_fig_dir, exist_ok=True)

SET_LABELS = {1: 'SET1 (经验默认)', 3: 'SET3 (Allan自适应)'}
SET_COLORS = {1: '#2196F3', 3: '#FF5722'}

def load_runs(fname, max_runs=10):
    """Load yaw data grouped by START commands, return list of runs"""
    with open(fname, 'r', encoding='utf-8') as f:
        lines = [l.strip() for l in f.readlines()]

    start_idxs = [i for i, l in enumerate(lines) if '>>> START' in l]
    runs = []
    for si in start_idxs[:max_runs]:
        chunk = lines[si:si+600]
        times, yaws, gyros, kalman = [], [], [], []
        for l in chunk:
            m = re.match(r'([\d.]+),[KG],(\d+),([-\d.]+),([-\d.]+),([-\d.]+),([-\d.]+)', l)
            if m:
                t = float(m.group(1))
                y = float(m.group(3))
                k = float(m.group(4))
                g = float(m.group(6))
                times.append(t)
                yaws.append(y)
                kalman.append(k)
                gyros.append(g)
        if yaws:
            push_idx = next((i for i, g in enumerate(gyros) if abs(g) > 30), None)
            if push_idx is None:
                push_idx = max(range(10, len(gyros)), key=lambda i: abs(gyros[i]-gyros[i-5]))
            base_yaw = np.mean(yaws[max(0, push_idx-10):push_idx]) if push_idx >= 10 else yaws[0]
            t0 = times[push_idx] if push_idx < len(times) else 0
            runs.append({
                't': np.array(times) - t0,
                'yaw': np.array(yaws) - base_yaw,
                'kalman': np.array(kalman) - base_yaw if len(kalman) == len(times) else None,
                'gyro': np.array(gyros),
                'push_idx': push_idx
            })
    return runs

def interp_to_common_time(runs, dt=0.01, tmax=5.0):
    """Interpolate multiple runs to common time base for mean±std computation"""
    common_t = np.arange(0, tmax, dt)
    interp_yaws = []
    for r in runs:
        # Only use portion up to tmax
        mask = r['t'] <= tmax
        if np.sum(mask) < 10:
            continue
        t_seg = r['t'][mask]
        y_seg = r['yaw'][mask]
        # interp
        y_interp = np.interp(common_t, t_seg, y_seg)
        interp_yaws.append(y_interp)
    if not interp_yaws:
        return common_t, None, None
    arr = np.array(interp_yaws)
    return common_t, np.mean(arr, axis=0), np.std(arr, axis=0)

def compute_recovery_stats(runs, threshold_ratio=0.2):
    """Compute recovery metrics for each run"""
    stats = []
    for r in runs:
        yaw = r['yaw']
        t = r['t']
        gyro = r['gyro']
        # Peak yaw deviation
        peak_idx = np.argmax(np.abs(yaw))
        peak_yaw = yaw[peak_idx]
        peak_gyro = np.max(np.abs(gyro))

        # Recovery time: first crossing below threshold after peak
        threshold = threshold_ratio * np.abs(peak_yaw)
        rec_time = None
        for j in range(peak_idx + 1, len(yaw)):
            if np.abs(yaw[j]) < threshold:
                rec_time = t[j] - t[peak_idx]
                break

        # Final yaw (end of window)
        final_yaw = yaw[-1]

        stats.append({
            'peak_overshoot': np.abs(peak_yaw),
            'recovery_time': rec_time,
            'peak_gyro': peak_gyro,
            'final_yaw': final_yaw,
            'recovered': rec_time is not None
        })
    return stats

def print_stats_table(set_num, stats):
    """Print formatted stats table"""
    label = SET_LABELS[set_num]
    print(f"\n{'='*60}")
    print(f'  {label} — 各次推动统计')
    print(f"{'='*60}")
    print(f'  {"Run":<6} {"超调量(°)":<12} {"恢复时间(s)":<14} {"峰值角速度":<12} {"最终偏航":<10} {"恢复":<6}')
    print(f'  {"-"*56}')
    for i, s in enumerate(stats):
        rec_str = f'{s["recovery_time"]:.2f}' if s['recovered'] else '未恢复'
        print(f'  {i+1:<6} {s["peak_overshoot"]:<12.1f} {rec_str:<14} {s["peak_gyro"]:<12.1f} {s["final_yaw"]:<10.1f} {"是" if s["recovered"] else "否":<6}')
    print(f'  {"-"*56}')
    overshoots = [s['peak_overshoot'] for s in stats]
    rec_times = [s['recovery_time'] for s in stats if s['recovered']]
    print(f'  超调量: mean={np.mean(overshoots):.1f}°, std={np.std(overshoots):.1f}°')
    if rec_times:
        print(f'  恢复时间(仅恢复组): mean={np.mean(rec_times):.2f}s, std={np.std(rec_times):.2f}s ({len(rec_times)}/{len(stats)})')
    print(f'  峰值角速度: mean={np.mean([s["peak_gyro"] for s in stats]):.1f}°/s')

# ========== Load data ==========
set1_file = os.path.join(out_dir, 'set1_fixed_currentyaw.csv')
set3_file = os.path.join(out_dir, 'set3_fixed_currentyaw.csv')

runs1 = load_runs(set1_file)
runs3 = load_runs(set3_file)

# Filter for valid pushes (yaw deviation > 5 deg)
good1 = [r for r in runs1 if np.max(np.abs(r['yaw'])) > 5]
good3 = [r for r in runs3 if np.max(np.abs(r['yaw'])) > 5]

print(f"\nSET1: {len(runs1)} runs total, {len(good1)} valid pushes")
print(f"SET3: {len(runs3)} runs total, {len(good3)} valid pushes")

# Compute stats
stats1 = compute_recovery_stats(good1)
stats3 = compute_recovery_stats(good3)
print_stats_table(1, stats1)
print_stats_table(3, stats3)

# ========== Figure 1: All runs with mean ± std ==========
fig, axes = plt.subplots(2, 2, figsize=(16, 10))

# Top-left: SET1 all runs
ax = axes[0, 0]
for ri, r in enumerate(good1[:5]):
    ax.plot(r['t'], r['yaw'], color=SET_COLORS[1], alpha=0.3, lw=1, label=f'Run {ri+1}' if ri == 0 else '')
# Mean ± std
common_t, mean1, std1 = interp_to_common_time(good1)
if mean1 is not None:
    ax.plot(common_t, mean1, color=SET_COLORS[1], lw=2.5, label='Mean')
    ax.fill_between(common_t, mean1 - std1, mean1 + std1,
                    color=SET_COLORS[1], alpha=0.15, label='±1σ')
ax.axhline(0, color='gray', linestyle=':', alpha=0.5)
ax.set_xlabel('Time (s)')
ax.set_ylabel('Yaw deviation (°)')
ax.set_title(f'{SET_LABELS[1]} — 各次推动曲线 (n={len(good1)})')
ax.legend(fontsize=8)
ax.grid(True, alpha=0.3)
ax.set_xlim(-0.5, 4.5)

# Top-right: SET3 all runs
ax = axes[0, 1]
for ri, r in enumerate(good3[:5]):
    ax.plot(r['t'], r['yaw'], color=SET_COLORS[3], alpha=0.3, lw=1, label=f'Run {ri+1}' if ri == 0 else '')
common_t, mean3, std3 = interp_to_common_time(good3)
if mean3 is not None:
    ax.plot(common_t, mean3, color=SET_COLORS[3], lw=2.5, label='Mean')
    ax.fill_between(common_t, mean3 - std3, mean3 + std3,
                    color=SET_COLORS[3], alpha=0.15, label='±1σ')
ax.axhline(0, color='gray', linestyle=':', alpha=0.5)
ax.set_xlabel('Time (s)')
ax.set_ylabel('Yaw deviation (°)')
ax.set_title(f'{SET_LABELS[3]} — 各次推动曲线 (n={len(good3)})')
ax.legend(fontsize=8)
ax.grid(True, alpha=0.3)
ax.set_xlim(-0.5, 4.5)

# Bottom-left: Mean comparison
ax = axes[1, 0]
if mean1 is not None:
    ax.plot(common_t, mean1, color=SET_COLORS[1], lw=2.5, label=f'{SET_LABELS[1]} mean')
    ax.fill_between(common_t, mean1 - std1, mean1 + std1,
                    color=SET_COLORS[1], alpha=0.15)
if mean3 is not None:
    ax.plot(common_t, mean3, color=SET_COLORS[3], lw=2.5, label=f'{SET_LABELS[3]} mean')
    ax.fill_between(common_t, mean3 - std3, mean3 + std3,
                    color=SET_COLORS[3], alpha=0.15)
ax.axhline(0, color='gray', linestyle=':', alpha=0.5)
ax.set_xlabel('Time (s)')
ax.set_ylabel('Yaw deviation (°)')
ax.set_title('两组参数均值±标准差对比')
ax.legend(fontsize=9)
ax.grid(True, alpha=0.3)
ax.set_xlim(-0.5, 4.5)

# Bottom-right: Metrics bar chart
ax = axes[1, 1]
metrics_names = ['Overshoot (°)', 'Peak gyro (°/s)']
set1_vals = [
    np.mean([s['peak_overshoot'] for s in stats1]),
    np.mean([s['peak_gyro'] for s in stats1])
]
set3_vals = [
    np.mean([s['peak_overshoot'] for s in stats3]),
    np.mean([s['peak_gyro'] for s in stats3])
]
set1_stds = [
    np.std([s['peak_overshoot'] for s in stats1]),
    np.std([s['peak_gyro'] for s in stats1])
]
set3_stds = [
    np.std([s['peak_overshoot'] for s in stats3]),
    np.std([s['peak_gyro'] for s in stats3])
]

x = np.arange(len(metrics_names))
width = 0.35
bars1 = ax.bar(x - width/2, set1_vals, width, yerr=set1_stds,
               color=SET_COLORS[1], alpha=0.8, capsize=4, label=SET_LABELS[1])
bars3 = ax.bar(x + width/2, set3_vals, width, yerr=set3_stds,
               color=SET_COLORS[3], alpha=0.8, capsize=4, label=SET_LABELS[3])
ax.set_xticks(x)
ax.set_xticklabels(metrics_names)
ax.set_title('两组参数关键指标对比')
ax.legend(fontsize=9)
ax.grid(True, alpha=0.3, axis='y')
for bar in bars1:
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height(),
            f'{bar.get_height():.1f}', ha='center', va='bottom', fontsize=8)
for bar in bars3:
    ax.text(bar.get_x() + bar.get_width()/2, bar.get_height(),
            f'{bar.get_height():.1f}', ha='center', va='bottom', fontsize=8)

plt.suptitle('抗干扰恢复实验 — 多重复统计分析', fontsize=14, y=1.01)
plt.tight_layout()
fig.savefig(os.path.join(out_dir, 'disturbance_recovery.png'), dpi=200, bbox_inches='tight')
fig.savefig(os.path.join(thesis_fig_dir, 'disturbance_recovery.png'), dpi=200, bbox_inches='tight')
print(f"\nSaved: disturbance_recovery.png")

# ========== Figure 2: Detailed single-run analysis ==========
fig, axes = plt.subplots(1, 2, figsize=(14, 5))

# Pick the best recovery run from each set for detailed view
def find_best_recovery(stats, runs):
    best_idx = None
    best_time = float('inf')
    for i, s in enumerate(stats):
        if s['recovered'] and s['recovery_time'] < best_time:
            best_time = s['recovery_time']
            best_idx = i
    return runs[best_idx] if best_idx is not None else runs[0]

best1 = find_best_recovery(stats1, good1)
best3 = find_best_recovery(stats3, good3)

for idx, (ax, r, set_num, color) in enumerate([
    (axes[0], best1, 1, SET_COLORS[1]),
    (axes[1], best3, 3, SET_COLORS[3])
]):
    ax.plot(r['t'], r['yaw'], color=color, lw=2.5, label='current_yaw')
    if r['kalman'] is not None:
        ax.plot(r['t'], r['kalman'], '--', color=color, alpha=0.5, lw=1.5, label='kalman_yaw')

    # Mark push moment
    ax.axvline(x=0, color='orange', linestyle='--', alpha=0.6, label='Push')

    # Compute and show recovery
    peak_idx = np.argmax(np.abs(r['yaw']))
    thr = 0.2 * np.abs(r['yaw'][peak_idx])
    rec_t = None
    for j in range(peak_idx + 1, len(r['yaw'])):
        if np.abs(r['yaw'][j]) < thr:
            rec_t = r['t'][j] - r['t'][peak_idx]
            break
    if rec_t:
        ax.axvline(x=r['t'][peak_idx] + rec_t, color='green', linestyle=':', alpha=0.7,
                   label=f'Recovery t={rec_t:.2f}s')

    # Show kalman tracking error
    if r['kalman'] is not None:
        k_err = np.abs(r['kalman'] - r['yaw'])
        ax_twin = ax.twinx()
        ax_twin.plot(r['t'], k_err, color='purple', lw=1, alpha=0.5, linestyle=':', label='|kal-error|')
        ax_twin.set_ylabel('|kalman - yaw| (°)', color='purple', fontsize=9)
        ax_twin.tick_params(axis='y', labelcolor='purple')

    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Yaw deviation (°)')
    ax.set_title(f'{SET_LABELS[set_num]} — 单次恢复详细曲线')
    ax.legend(fontsize=8, loc='upper left')
    ax.grid(True, alpha=0.3)
    ax.set_xlim(-0.5, 4.5)

plt.tight_layout()
fig.savefig(os.path.join(out_dir, 'disturbance_detail.png'), dpi=200)
fig.savefig(os.path.join(thesis_fig_dir, 'disturbance_detail.png'), dpi=200)
print(f"Saved: disturbance_detail.png")

# ========== Print summary table for thesis ==========
print(f"\n{'='*60}")
print('  论文用汇总表')
print(f"{'='*60}")
print(f'  {"指标":<25} {"SET1 (经验默认)":<20} {"SET3 (Allan自适应)":<20}')
print(f'  {"-"*60}')
avg_os1 = np.mean([s['peak_overshoot'] for s in stats1])
std_os1 = np.std([s['peak_overshoot'] for s in stats1])
avg_os3 = np.mean([s['peak_overshoot'] for s in stats3])
std_os3 = np.std([s['peak_overshoot'] for s in stats3])
rec_times1 = [s['recovery_time'] for s in stats1 if s['recovered']]
rec_times3 = [s['recovery_time'] for s in stats3 if s['recovered']]
avg_rec1 = np.mean(rec_times1) if rec_times1 else float('nan')
avg_rec3 = np.mean(rec_times3) if rec_times3 else float('nan')
std_rec1 = np.std(rec_times1) if rec_times1 else float('nan')
std_rec3 = np.std(rec_times3) if rec_times3 else float('nan')

print(f'  {"超调量均值 (°)":<25} {avg_os1:<20.1f} {avg_os3:<20.1f}')
print(f'  {"超调量标准差 (°)":<25} {std_os1:<20.1f} {std_os3:<20.1f}')
print(f'  {"恢复时间均值 (s)":<25} {avg_rec1:<20.2f} {avg_rec3:<20.2f}')
print(f'  {"恢复比例":<25} {f"{len(rec_times1)}/5":<20} {f"{len(rec_times3)}/5":<20}')
print(f'  {"峰值角速度均值 (°/s)":<25} {np.mean([s["peak_gyro"] for s in stats1]):<20.1f} {np.mean([s["peak_gyro"] for s in stats3]):<20.1f}')

plt.close('all')
print("\nDone")
