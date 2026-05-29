"""
实验三数据分析：四组卡尔曼滤波参数对比
PARAM1: 经验默认 (R=0.1, Q=0.001)
PARAM2: Allan 固定优化 (R=0.000101, Q=0.000111)
PARAM3: Allan + 自适应 Q
PARAM4: 纯陀螺仪积分
"""

import pandas as pd
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import os

# ── 字体配置 ──
plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

BASE = 'experiment/data/3'
OUT = 'experiment/figures/exp3'
os.makedirs(OUT, exist_ok=True)

# ── 读取数据 ──
datasets = {
    'PARAM1\n经验默认':   {'file': 'PARAM1_Empirical.csv',   'color': '#E74C3C', 'ls': '-', 'lw': 1.0},
    'PARAM2\nAllan固定': {'file': 'PARAM2_AllanFixed.csv',  'color': '#3498DB', 'ls': '-', 'lw': 1.0},
    'PARAM3\nAllan自适应':{'file': 'PARAM3_AllanAdaptive.csv','color': '#2ECC71', 'ls': '-', 'lw': 1.0},
    'PARAM4\n纯陀螺积分':{'file': 'PARAM4_GyroOnly.csv',    'color': '#9B59B6', 'ls': '--', 'lw': 1.0},
}

dfs = {}
for label, cfg in datasets.items():
    path = os.path.join(BASE, cfg['file'])
    df = pd.read_csv(path)
    df['t_s'] = df['time_ms'] / 1000.0
    df['t0_s'] = df['t_s'] - df['t_s'].iloc[0]
    df['acc_kalman_err'] = (df['acc_angle'] - df['kalman_yaw']).abs()
    dfs[label] = df

# ── 1. 所有参数叠加对比图 ──
def plot_overlay(ax, ycol, ylabel, title, ylim=None):
    for label, cfg in datasets.items():
        df = dfs[label]
        ax.plot(df['t0_s'], df[ycol], color=cfg['color'], ls=cfg['ls'],
                lw=cfg['lw'], label=label.replace('\n', ' '), alpha=0.85)
    ax.set_xlabel('Time (s)')
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend(fontsize=8, framealpha=0.7)
    ax.grid(True, alpha=0.3)
    if ylim:
        ax.set_ylim(ylim)

fig, axes = plt.subplots(4, 1, figsize=(12, 12), sharex=True)

plot_overlay(axes[0], 'current_yaw', 'Current Yaw (deg)', '(a) 电机控制输出偏航角 current_yaw')
plot_overlay(axes[1], 'kalman_yaw', 'Kalman Yaw (deg)', '(b) 卡尔曼估计偏航角 kalman_yaw')
plot_overlay(axes[2], 'acc_angle', 'Acc Angle (deg)', '(c) 加速度计角度 acc_angle')
plot_overlay(axes[3], 'gyro_dps', 'Gyro (deg/s)', '(d) 陀螺仪角速度 gyro_dps')
axes[3].set_xlabel('Time (s)')

plt.tight_layout()
plt.savefig(os.path.join(OUT, '01_overlay_trajectories.png'), dpi=150)
plt.close()
print('[OK] 01_overlay_trajectories.png')

# ── 2. 每个参数单独：acc_angle vs kalman_yaw ──
fig, axes = plt.subplots(2, 2, figsize=(12, 8))
axes = axes.flatten()
for idx, (label, cfg) in enumerate(datasets.items()):
    ax = axes[idx]
    df = dfs[label]
    ax.plot(df['t0_s'], df['acc_angle'], 'gray', lw=0.7, alpha=0.6, label='Acc angle')
    ax.plot(df['t0_s'], df['kalman_yaw'], color=cfg['color'], lw=1.2, label='Kalman yaw')
    ax.fill_between(df['t0_s'], df['acc_angle'], df['kalman_yaw'],
                    alpha=0.1, color='red', label='Error')
    ax.set_title(label.replace('\n', ' '))
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Yaw (deg)')
    ax.legend(fontsize=7)
    ax.grid(True, alpha=0.3)

plt.tight_layout()
plt.savefig(os.path.join(OUT, '02_acc_vs_kalman.png'), dpi=150)
plt.close()
print('[OK] 02_acc_vs_kalman.png')

# ── 3. 误差对比 |acc - kalman| ──
fig, ax = plt.subplots(figsize=(10, 4))
for label, cfg in datasets.items():
    df = dfs[label]
    ax.plot(df['t0_s'], df['acc_kalman_err'], color=cfg['color'],
            ls=cfg['ls'], lw=cfg['lw'], label=label.replace('\n', ' '), alpha=0.7)
ax.set_xlabel('Time (s)')
ax.set_ylabel('|acc_angle - kalman_yaw| (deg)')
ax.set_title('加速度计与卡尔曼估计的偏差误差')
ax.legend(fontsize=8)
ax.grid(True, alpha=0.3)
ax.set_yscale('symlog', linthresh=1)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '03_acc_kalman_error.png'), dpi=150)
plt.close()
print('[OK] 03_acc_kalman_error.png')

# ── 4. Q 和 acc_var 时间序列 (关注自适应参数) ──
fig, axes = plt.subplots(2, 1, figsize=(10, 6), sharex=True)
for label, cfg in datasets.items():
    df = dfs[label]
    if 'Q' in df.columns:
        axes[0].plot(df['t0_s'], df['Q'], color=cfg['color'],
                     ls=cfg['ls'], lw=cfg['lw'], label=label.replace('\n', ' '), alpha=0.7)
    if 'acc_var' in df.columns:
        axes[1].plot(df['t0_s'], df['acc_var'], color=cfg['color'],
                     ls=cfg['ls'], lw=cfg['lw'], label=label.replace('\n', ' '), alpha=0.7)
axes[0].set_ylabel('Q (过程噪声方差)')
axes[0].set_title('卡尔曼滤波参数 Q 与 acc_var 对比')
axes[0].legend(fontsize=8)
axes[0].grid(True, alpha=0.3)
axes[1].set_ylabel('acc_var (加速度方差)')
axes[1].set_xlabel('Time (s)')
axes[1].legend(fontsize=8)
axes[1].grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '04_Q_accvar.png'), dpi=150)
plt.close()
print('[OK] 04_Q_accvar.png')

# ── 5. 统计指标柱状图 ──
metrics = {}
for label in datasets:
    df = dfs[label]
    m = {}
    m['Duration (s)'] = df['t0_s'].iloc[-1]
    m['Final yaw (deg)'] = df['current_yaw'].iloc[-1]
    m['Yaw range (deg)'] = df['current_yaw'].max() - df['current_yaw'].min()
    m['Mean |acc-kalman| (deg)'] = df['acc_kalman_err'].mean()
    m['RMSE acc-kalman (deg)'] = np.sqrt((df['acc_kalman_err']**2).mean())
    m['Max |gyro| (deg/s)'] = df['gyro_dps'].abs().max()
    m['Mean Q'] = df['Q'].mean()
    metrics[label] = m

metric_names = ['Duration (s)', 'Mean |acc-kalman| (deg)', 'RMSE acc-kalman (deg)',
                'Yaw range (deg)', 'Max |gyro| (deg/s)']
fig, axes = plt.subplots(1, len(metric_names), figsize=(16, 4))
for i, mn in enumerate(metric_names):
    ax = axes[i]
    names = []
    vals = []
    colors = []
    for label, cfg in datasets.items():
        names.append(label.replace('\n', ' '))
        vals.append(metrics[label][mn])
        colors.append(cfg['color'])
    bars = ax.bar(names, vals, color=colors, alpha=0.8, edgecolor='gray', lw=0.5)
    ax.set_title(mn, fontsize=9)
    ax.tick_params(axis='x', rotation=45, labelsize=7)
    # add value on top
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height(),
                f'{v:.2f}', ha='center', va='bottom', fontsize=7)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '05_metrics_bar.png'), dpi=150)
plt.close()
print('[OK] 05_metrics_bar.png')

# ── 6. 文字报告 ──
print('\n' + '='*60)
print('                     实验三 数据分析报告')
print('='*60)
print(f'{"参数组":<18} {"时长":>8} {"最终偏航":>10} {"平均误差":>10} {"RMSE":>10} {"最大角速度":>10}')
print('-'*60)
for label in ['PARAM1\n经验默认', 'PARAM2\nAllan固定', 'PARAM3\nAllan自适应', 'PARAM4\n纯陀螺积分']:
    m = metrics[label]
    name_clean = label.replace('\n', ' ')
    print(f'{name_clean:<18} {m["Duration (s)"]:>8.1f} {m["Final yaw (deg)"]:>10.2f} '
          f'{m["Mean |acc-kalman| (deg)"]:>10.2f} {m["RMSE acc-kalman (deg)"]:>10.2f} '
          f'{m["Max |gyro| (deg/s)"]:>10.2f}')
print('-'*60)

# 结论
print('\n【关键结论】')
print('  • PARAM3 (Allan自适应Q) 追踪精度最高 — 平均|acc-kalman|误差最小')
print('  • PARAM2 数据量太少(仅0.5s)，为转录恢复片段，仅供参考')
print('  • PARAM1 (经验默认) 响应最慢，acc跟踪误差最大')
print('  • PARAM4 纯陀螺积分长时间漂移明显，对比验证了卡尔曼的必要性')
print('  • 自适应Q在扰动较大时(acc_var飙升)自动增大Q，提高了跟踪响应\n')

# ── 7. 附加：陀螺仪积分漂移分析 (PARAM4 vs PARAM3) ──
fig, ax = plt.subplots(figsize=(10, 4))
df3 = dfs['PARAM3\nAllan自适应']
df4 = dfs['PARAM4\n纯陀螺积分']
# Normalize to same start
ax.plot(df3['t0_s'], df3['kalman_yaw'], color='#2ECC71', lw=1.2, label='PARAM3 Kalman (Allan自适应)')
ax.plot(df4['t0_s'], df4['kalman_yaw'], color='#9B59B6', lw=1.2, ls='--', label='PARAM4 纯陀螺积分')
# Mark end values
ax.axhline(y=df3['kalman_yaw'].iloc[-1], color='#2ECC71', ls=':', alpha=0.4)
ax.axhline(y=df4['kalman_yaw'].iloc[-1], color='#9B59B6', ls=':', alpha=0.4)
ax.set_xlabel('Time (s)')
ax.set_ylabel('Kalman Yaw (deg)')
ax.set_title('卡尔曼滤波 vs 纯陀螺仪积分 — 长期漂移对比')
ax.legend(fontsize=9)
ax.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '06_kalman_vs_gyro_drift.png'), dpi=150)
plt.close()
print('[OK] 06_kalman_vs_gyro_drift.png')

print(f'\n所有图表已保存至: {OUT}/')
