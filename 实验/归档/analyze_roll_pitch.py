"""
Roll/Pitch 通道卡尔曼滤波对比分析
验证 Allan 方差参数映射在观测模型正确通道的有效性

用法: python analyze_roll_pitch.py <录制的CSV文件路径>

输出: experiments/figures/roll_pitch/ 下的对比图
"""

import sys
import os
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

# ===================== 参数配置 =====================
FS = 100.0          # 采样率 Hz
DT = 1.0 / FS       # 采样间隔

# 四组滤波参数, 与论文表4一致
CONFIGS = {
    'A 经验默认':    {'R': 0.1,      'Q': 0.001,    'adaptive': False, 'color': '#E74C3C', 'ls': '-'},
    'B Allan固定':   {'R': 1.01e-4,  'Q': 1.11e-4,  'adaptive': False, 'color': '#3498DB', 'ls': '-'},
    'C Allan自适应': {'R': 1.01e-4,  'Q': 1.11e-4,  'adaptive': True,  'color': '#2ECC71', 'ls': '-'},
    'D 纯陀螺积分':  {'R': None,     'Q': None,     'adaptive': False, 'color': '#9B59B6', 'ls': '--'},
}

# 自适应参数
BETA_MAX = 10.0
M_THRES = 0.3
WIN_SIZE = 10

# ===================== KF 实现 =====================

def acc_angle_roll(ax_mg, ay_mg, az_mg):
    """加速度计计算 Roll 角 (度) — 使用 mg 单位不影响比值"""
    return np.degrees(np.arctan2(ay_mg, az_mg))

def acc_angle_pitch(ax_mg, ay_mg, az_mg):
    """加速度计计算 Pitch 角 (度)"""
    return np.degrees(np.arctan2(-ax_mg, np.sqrt(ay_mg**2 + az_mg**2)))


def scalar_kf_predict(x, P, A, Q):
    x_pred = A @ x
    P_pred = A @ P @ A.T + Q
    return x_pred, P_pred


def scalar_kf_update(x_pred, P_pred, z, H, R):
    y = z - H @ x_pred               # 新息
    S = H @ P_pred @ H.T + R         # 新息协方差
    K = P_pred @ H.T / S             # 卡尔曼增益 (标量)
    x_upd = x_pred + K * y
    P_upd = (np.eye(2) - np.outer(K, H)) @ P_pred
    return x_upd, P_upd, K


def sliding_variance(signal, win_size):
    """滑动窗口方差 (与论文式4.7一致)"""
    if len(signal) < win_size:
        return np.zeros_like(signal)
    var = np.zeros_like(signal)
    for i in range(len(signal)):
        start = max(0, i - win_size + 1)
        window = signal[start:i+1]
        var[i] = np.var(window)
    return var


def run_kf_group(gyro_dps, acc_angle_deg, acc_magnitude, cfg):
    """
    对标量卡尔曼滤波进行递推

    参数:
        gyro_dps:      陀螺角速度 (deg/s)
        acc_angle_deg: 加速度计计算的角度 (deg) — 观测值
        acc_magnitude: 加速度幅值 (用于自适应Q)
        cfg:           参数配置字典

    返回:
        dict with keys: kf_angle, kf_bias, Q_history, K_history
    """
    n = len(gyro_dps)

    if cfg['Q'] is None:  # D组: 纯陀螺积分
        angle = np.zeros(n)
        for k in range(1, n):
            angle[k] = angle[k-1] + gyro_dps[k] * DT
        return {
            'kf_angle': angle,
            'kf_bias': np.zeros(n),
            'Q_history': np.zeros(n),
            'K_history': np.zeros(n),
        }

    # 初始化
    A = np.array([[1, -DT], [0, 1]])
    H = np.array([[1, 0]])
    R = cfg['R']
    Q_base = cfg['Q']

    x = np.array([acc_angle_deg[0], 0.0])  # [角度, 零偏]
    P = np.eye(2) * 0.1

    angle_est = np.zeros(n)
    bias_est = np.zeros(n)
    Q_history = np.zeros(n)
    K_history = np.zeros(n)

    for k in range(n):
        # 自适应Q
        if cfg['adaptive'] and k >= WIN_SIZE:
            acc_var = np.var(acc_magnitude[k-WIN_SIZE+1:k+1])
            if acc_var <= M_THRES:
                gamma = 1.0
            else:
                gamma = 1.0 + (BETA_MAX - 1.0) * min(
                    1.0, (acc_var - M_THRES) / M_THRES)
        else:
            gamma = 1.0

        Q_k = Q_base * gamma

        # 预测
        x_pred, P_pred = scalar_kf_predict(x, P, A, Q_k)

        # 更新
        z = acc_angle_deg[k]
        x, P, K = scalar_kf_update(x_pred, P_pred, z, H, R)

        angle_est[k] = x[0]
        bias_est[k] = x[1]
        Q_history[k] = Q_k
        K_history[k] = K

    return {
        'kf_angle': angle_est,
        'kf_bias': bias_est,
        'Q_history': Q_history,
        'K_history': K_history,
    }


# ===================== 主分析 =====================

def analyze_channel(name, gyro_dps, acc_angle, acc_mag, t, out_dir):
    """
    对一个通道 (roll 或 pitch) 跑全部四组KF并出图
    """
    print(f"\n{'='*60}")
    print(f"  分析通道: {name}")
    print(f"{'='*60}")

    results = {}
    metrics = {}

    for label, cfg in CONFIGS.items():
        res = run_kf_group(gyro_dps, acc_angle, acc_mag, cfg)
        results[label] = res

        rmse = np.sqrt(np.mean((res['kf_angle'] - acc_angle) ** 2))
        err_abs = np.abs(res['kf_angle'] - acc_angle)
        metrics[label] = {
            'RMSE': rmse,
            'MAE': np.mean(err_abs),
            'MaxErr': np.max(err_abs),
            'Std': np.std(res['kf_angle']),
        }
        print(f"  {label:<16}  RMSE={rmse:.3f}°  MAE={metrics[label]['MAE']:.3f}°  "
              f"MaxErr={metrics[label]['MaxErr']:.2f}°")

    # ── 图1: 角度时间序列对比 ──
    fig, axes = plt.subplots(2, 1, figsize=(12, 6), sharex=True)

    for label, cfg in CONFIGS.items():
        axes[0].plot(t, results[label]['kf_angle'], color=cfg['color'],
                     ls=cfg['ls'], lw=1.0, label=label, alpha=0.8)
    axes[0].plot(t, acc_angle, 'gray', lw=0.6, alpha=0.4, label='加速度计角度')
    axes[0].set_ylabel(f'{name} 角度 (°)')
    axes[0].set_title(f'{name} 通道: 四组KF估计值 vs 加速度计观测')
    axes[0].legend(fontsize=7, ncol=5, loc='upper right')
    axes[0].grid(True, alpha=0.3)

    for label, cfg in CONFIGS.items():
        err = np.abs(results[label]['kf_angle'] - acc_angle)
        axes[1].plot(t, err, color=cfg['color'], ls=cfg['ls'],
                     lw=0.8, label=label, alpha=0.7)
    axes[1].set_ylabel('|KF - Acc| (°)')
    axes[1].set_xlabel('时间 (s)')
    axes[1].set_title('估计误差绝对值')
    axes[1].legend(fontsize=7, ncol=5)
    axes[1].grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, f'{name}_timeseries.png'), dpi=150)
    plt.close()
    print(f"  [图] {name}_timeseries.png")

    # ── 图2: 误差分布直方图 ──
    fig, axes = plt.subplots(1, 4, figsize=(12, 3.5), sharey=True)
    for idx, (label, cfg) in enumerate(CONFIGS.items()):
        err = results[label]['kf_angle'] - acc_angle
        axes[idx].hist(err, bins=50, color=cfg['color'], alpha=0.7, edgecolor='white')
        axes[idx].axvline(0, color='black', ls='--', lw=0.5)
        axes[idx].set_title(label, fontsize=9)
        axes[idx].set_xlabel('误差 (°)')
        if idx == 0:
            axes[idx].set_ylabel('频次')
        axes[idx].grid(True, alpha=0.3)
    plt.suptitle(f'{name} 通道: 估计误差分布 (KF - Acc)', fontsize=10)
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, f'{name}_error_dist.png'), dpi=150)
    plt.close()
    print(f"  [图] {name}_error_dist.png")

    # ── 图3: RMSE/MAE 柱状图 ──
    fig, ax = plt.subplots(figsize=(8, 3.5))
    labels_short = ['A\n经验默认', 'B\nAllan固定', 'C\nAllan自适应', 'D\n纯积分']
    x = np.arange(4)
    width = 0.35
    rmse_vals = [metrics[l]['RMSE'] for l in CONFIGS]
    mae_vals = [metrics[l]['MAE'] for l in CONFIGS]
    colors = [c['color'] for c in CONFIGS.values()]

    bars1 = ax.bar(x - width/2, rmse_vals, width, label='RMSE',
                   color=colors, alpha=0.8, edgecolor='gray', lw=0.5)
    bars2 = ax.bar(x + width/2, mae_vals, width, label='MAE',
                   color=colors, alpha=0.35, edgecolor='gray', lw=0.5, hatch='//')

    for bar, v in zip(bars1, rmse_vals):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height(),
                f'{v:.3f}', ha='center', va='bottom', fontsize=7)
    for bar, v in zip(bars2, mae_vals):
        ax.text(bar.get_x() + bar.get_width()/2, bar.get_height(),
                f'{v:.3f}', ha='center', va='bottom', fontsize=7)

    ax.set_xticks(x)
    ax.set_xticklabels(labels_short, fontsize=8)
    ax.set_ylabel('误差 (°)')
    ax.set_title(f'{name} 通道: 四组参数估计精度对比')
    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.3, axis='y')
    plt.tight_layout()
    plt.savefig(os.path.join(out_dir, f'{name}_metrics_bar.png'), dpi=150)
    plt.close()
    print(f"  [图] {name}_metrics_bar.png")

    # ── 图4: C组自适应Q与加速度方差联动 (如果有自适应) ──
    res_c = results['C Allan自适应']
    if np.max(res_c['Q_history']) > np.min(res_c['Q_history']) * 1.1:
        fig, axes = plt.subplots(3, 1, figsize=(10, 5.5), sharex=True)
        axes[0].plot(t, res_c['kf_angle'], color='#2ECC71', lw=1.0, label='C 自适应KF')
        axes[0].plot(t, acc_angle, 'gray', lw=0.5, alpha=0.5, label='Acc观测')
        axes[0].set_ylabel('角度 (°)')
        axes[0].legend(fontsize=7)
        axes[0].grid(True, alpha=0.3)

        axes[1].plot(t, res_c['Q_history'], color='#E67E22', lw=0.8)
        axes[1].axhline(CONFIGS['B Allan固定']['Q'], color='gray', ls='--', lw=0.5, label='Allan基线Q')
        axes[1].set_ylabel('过程噪声 Q')
        axes[1].legend(fontsize=7)
        axes[1].grid(True, alpha=0.3)

        acc_var = sliding_variance(acc_mag, WIN_SIZE)
        axes[2].plot(t, acc_var, color='#8E44AD', lw=0.8)
        axes[2].axhline(M_THRES, color='red', ls='--', lw=0.5, label=f'阈值={M_THRES}')
        axes[2].set_ylabel('加速度方差')
        axes[2].set_xlabel('时间 (s)')
        axes[2].legend(fontsize=7)
        axes[2].grid(True, alpha=0.3)

        plt.suptitle(f'{name} 通道: 自适应Q与加速度方差联动', fontsize=10)
        plt.tight_layout()
        plt.savefig(os.path.join(out_dir, f'{name}_Q_accvar.png'), dpi=150)
        plt.close()
        print(f"  [图] {name}_Q_accvar.png")

    return results, metrics


def main():
    if len(sys.argv) < 2:
        print("用法: python analyze_roll_pitch.py <录制的CSV文件>")
        print("示例: python analyze_roll_pitch.py ../recordings/mpu6050_20260505_143000.csv")
        sys.exit(1)

    csv_path = sys.argv[1]
    if not os.path.exists(csv_path):
        print(f"文件不存在: {csv_path}")
        sys.exit(1)

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           'figures', 'roll_pitch')
    os.makedirs(out_dir, exist_ok=True)

    # ── 读数据 ──
    print(f"读取: {csv_path}")
    data = np.genfromtxt(csv_path, delimiter=',', skip_header=1, names=True,
                         encoding='utf-8', invalid_raise=False)

    t = data['time'] - data['time'][0]
    roll_deg = data['roll_deg']
    pitch_deg = data['pitch_deg']
    gx_dps = data['gx_dps']
    gy_dps = data['gy_dps']
    ax_mg = data['ax_mg']
    ay_mg = data['ay_mg']
    az_mg = data['az_mg']

    # 加速度幅值 (用于自适应Q)
    acc_mag = np.sqrt(ax_mg**2 + ay_mg**2 + az_mg**2)

    # 加速度计角度 (观测值)
    acc_roll = acc_angle_roll(ax_mg, ay_mg, az_mg)
    acc_pitch = acc_angle_pitch(ax_mg, ay_mg, az_mg)

    print(f"  数据点数: {len(t)}, 时长: {t[-1]:.1f}s, 采样率约 {len(t)/t[-1]:.0f}Hz")

    # ── 分别分析 Roll 和 Pitch ──
    results_roll, metrics_roll = analyze_channel(
        'Roll', gx_dps, acc_roll, acc_mag, t, out_dir)
    results_pitch, metrics_pitch = analyze_channel(
        'Pitch', gy_dps, acc_pitch, acc_mag, t, out_dir)

    # ── 汇总表 ──
    print(f"\n{'='*70}")
    print(f"{'通道':<8} {'参数组':<16} {'RMSE(°)':>10} {'MAE(°)':>10} {'MaxErr(°)':>10}")
    print(f"{'-'*70}")
    for ch_name, met in [('Roll', metrics_roll), ('Pitch', metrics_pitch)]:
        for label in CONFIGS:
            m = met[label]
            print(f"{ch_name:<8} {label:<16} {m['RMSE']:>10.3f} {m['MAE']:>10.3f} {m['MaxErr']:>10.2f}")
    print(f"{'='*70}")

    # ── 保存数值结果 ──
    np.savez(os.path.join(out_dir, 'metrics.npz'),
             roll_metrics=dict(metrics_roll),
             pitch_metrics=dict(metrics_pitch))

    print(f"\n全部图表已保存至: {out_dir}")
    print("主要图表:")
    for ch in ['Roll', 'Pitch']:
        print(f"  {ch}: timeseries.png, error_dist.png, metrics_bar.png")


if __name__ == '__main__':
    main()
