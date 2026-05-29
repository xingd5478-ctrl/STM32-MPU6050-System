"""
实验三数据分析：四组卡尔曼滤波参数对比 (最终版)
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

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

BASE = 'experiment/data/3'
OUT = 'experiment/figures/exp3'
os.makedirs(OUT, exist_ok=True)

datasets = {
    '1 经验默认':      {'file': 'PARAM1_Empirical.csv',   'color': '#E74C3C', 'ls': '-',  'lw': 1.0},
    '2 Allan固定':     {'file': 'PARAM2_AllanFixed.csv',  'color': '#3498DB', 'ls': '-',  'lw': 1.0},
    '3 Allan自适应':   {'file': 'PARAM3_AllanAdaptive.csv','color': '#2ECC71', 'ls': '-',  'lw': 1.0},
    '4 纯陀螺积分':    {'file': 'PARAM4_GyroOnly.csv',    'color': '#9B59B6', 'ls': '--', 'lw': 1.0},
}

dfs = {}
for label, cfg in datasets.items():
    df = pd.read_csv(os.path.join(BASE, cfg['file']))
    df['t_s'] = df['time_ms'] / 1000.0
    df['t0_s'] = df['t_s'] - df['t_s'].iloc[0]
    df['acc_kalman_err'] = (df['acc_angle'] - df['kalman_yaw']).abs()
    dfs[label] = df

# ── Helper ──
def psetup(ax, ylabel, title):
    ax.set_xlabel('Time (s)')
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend(fontsize=7, framealpha=0.7)
    ax.grid(True, alpha=0.3)

# ── 1. Overlay all trajectories ──
fig, axes = plt.subplots(4, 1, figsize=(11, 10), sharex=True)
plots = [
    ('current_yaw', 'Current Yaw (deg)', '(a) 电机控制输出偏航角'),
    ('kalman_yaw',   'Kalman Yaw (deg)', '(b) 卡尔曼估计偏航角'),
    ('acc_angle',    'Acc Angle (deg)',  '(c) 加速度计角度'),
    ('gyro_dps',     'Gyro (deg/s)',     '(d) 陀螺仪角速度'),
]
for ax, (ycol, ylbl, title) in zip(axes, plots):
    for label, cfg in datasets.items():
        df = dfs[label]
        ax.plot(df['t0_s'], df[ycol], color=cfg['color'], ls=cfg['ls'],
                lw=cfg['lw'], label=label, alpha=0.8)
    psetup(ax, ylbl, title)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '01_overlay_trajectories.png'), dpi=150)
plt.close()
print('[1/6] 01_overlay_trajectories.png')

# ── 2. acc vs kalman per set ──
fig, axes = plt.subplots(2, 2, figsize=(12, 7))
axes = axes.flatten()
for idx, (label, cfg) in enumerate(datasets.items()):
    ax = axes[idx]
    df = dfs[label]
    ax.plot(df['t0_s'], df['acc_angle'],  'gray', lw=0.7, alpha=0.5, label='加速度计角度')
    ax.plot(df['t0_s'], df['kalman_yaw'], color=cfg['color'], lw=1.3, label='卡尔曼估计')
    ax.fill_between(df['t0_s'], df['acc_angle'], df['kalman_yaw'], alpha=0.08, color='red')
    ax.set_title(f'PARAM{label}', fontsize=10)
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Yaw (deg)')
    ax.legend(fontsize=7)
    ax.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '02_acc_vs_kalman.png'), dpi=150)
plt.close()
print('[2/6] 02_acc_vs_kalman.png')

# ── 3. Error |acc-kalman| ──
fig, ax = plt.subplots(figsize=(10, 3.5))
for label, cfg in datasets.items():
    df = dfs[label]
    ax.plot(df['t0_s'], df['acc_kalman_err'], color=cfg['color'],
            ls=cfg['ls'], lw=cfg['lw'], label=label, alpha=0.7)
ax.set_xlabel('Time (s)')
ax.set_ylabel('|acc - kalman| (deg)')
ax.set_title('追踪误差：|加速度计角度 - 卡尔曼估计|')
ax.legend(fontsize=8)
ax.grid(True, alpha=0.3)
ax.set_yscale('symlog', linthresh=5)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '03_acc_kalman_error.png'), dpi=150)
plt.close()
print('[3/6] 03_acc_kalman_error.png')

# ── 4. Q and acc_var ──
fig, axes = plt.subplots(2, 1, figsize=(10, 5), sharex=True)
for label, cfg in datasets.items():
    df = dfs[label]
    if 'Q' in df.columns:
        axes[0].plot(df['t0_s'], df['Q'], color=cfg['color'],
                     ls=cfg['ls'], lw=cfg['lw'], label=label, alpha=0.7)
    if 'acc_var' in df.columns:
        axes[1].plot(df['t0_s'], df['acc_var'], color=cfg['color'],
                     ls=cfg['ls'], lw=cfg['lw'], label=label, alpha=0.7)
axes[0].set_ylabel('Q (过程噪声方差)')
axes[0].set_title('卡尔曼滤波参数 Q 与 acc_var 随时间变化')
axes[0].legend(fontsize=7)
axes[0].grid(True, alpha=0.3)
axes[1].set_ylabel('acc_var (加速度方差)')
axes[1].set_xlabel('Time (s)')
axes[1].legend(fontsize=7)
axes[1].grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '04_Q_accvar.png'), dpi=150)
plt.close()
print('[4/6] 04_Q_accvar.png')

# ── 5. Metrics bar chart ──
metrics = {}
for label in datasets:
    df = dfs[label]
    m = {}
    m['Duration (s)'] = df['t0_s'].iloc[-1]
    m['Samples'] = len(df)
    m['Mean |err| (deg)'] = df['acc_kalman_err'].mean()
    m['RMSE (deg)'] = np.sqrt((df['acc_kalman_err']**2).mean())
    m['Max |gyro| (deg/s)'] = df['gyro_dps'].abs().max()
    m['Final yaw (deg)'] = df['current_yaw'].iloc[-1]
    m['Yaw range (deg)'] = df['current_yaw'].max() - df['current_yaw'].min()
    metrics[label] = m

metric_names_plot = [
    ('Duration (s)', '运行时长 (s)'),
    ('Mean |err| (deg)', '平均|误差| (deg)'),
    ('RMSE (deg)', 'RMSE (deg)'),
    ('Max |gyro| (deg/s)', '最大|角速度| (deg/s)'),
]
fig, axes = plt.subplots(1, len(metric_names_plot), figsize=(14, 4))
for i, (key, display_name) in enumerate(metric_names_plot):
    ax = axes[i]
    names = []
    vals = []
    colors = []
    for label, cfg in datasets.items():
        names.append(f'PARAM{label}')
        vals.append(metrics[label][key])
        colors.append(cfg['color'])
    bars = ax.bar(names, vals, color=colors, alpha=0.8, edgecolor='gray', lw=0.5)
    ax.set_title(display_name, fontsize=9)
    ax.tick_params(axis='x', rotation=15, labelsize=8)
    for bar, v in zip(bars, vals):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height(),
                f'{v:.2f}', ha='center', va='bottom', fontsize=7)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '05_metrics_bar.png'), dpi=150)
plt.close()
print('[5/6] 05_metrics_bar.png')

# ── 6. Kalman vs Gyro drift ──
fig, ax = plt.subplots(figsize=(10, 3.5))
df3 = dfs['3 Allan自适应']
df4 = dfs['4 纯陀螺积分']
ax.plot(df3['t0_s'], df3['kalman_yaw'], color='#2ECC71', lw=1.2, label='PARAM3 卡尔曼(自适应)')
ax.plot(df4['t0_s'], df4['kalman_yaw'], color='#9B59B6', lw=1.2, ls='--', label='PARAM4 纯陀螺积分')
ax.axhline(y=df3['kalman_yaw'].iloc[-1], color='#2ECC71', ls=':', alpha=0.4)
ax.axhline(y=df4['kalman_yaw'].iloc[-1], color='#9B59B6', ls=':', alpha=0.4)
ax.set_xlabel('Time (s)')
ax.set_ylabel('Kalman Yaw (deg)')
ax.set_title('卡尔曼滤波 vs 纯陀螺仪积分：长期漂移对比')
ax.legend(fontsize=9)
ax.grid(True, alpha=0.3)
plt.tight_layout()
plt.savefig(os.path.join(OUT, '06_kalman_vs_gyro_drift.png'), dpi=150)
plt.close()
print('[6/6] 06_kalman_vs_gyro_drift.png')

# ── Summary table ──
print('\n'+'='*70)
print(f'{"参数组":<20} {"时长(s)":>7} {"样本数":>8} {"平均|误差|":>9} {"RMSE":>8} {"最大角速度":>8} {"最终偏航":>8}')
print('-'*70)
for label in ['1 经验默认', '2 Allan固定', '3 Allan自适应', '4 纯陀螺积分']:
    m = metrics[label]
    print(f'PARAM{label:<16} {m["Duration (s)"]:>7.2f} {m["Samples"]:>8} {m["Mean |err| (deg)"]:>9.2f} {m["RMSE (deg)"]:>8.2f} {m["Max |gyro| (deg/s)"]:>8.2f} {m["Final yaw (deg)"]:>8.2f}')
print('-'*70)
