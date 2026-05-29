#!/usr/bin/env python3
"""
90度转弯实验 — 数据采集与分析
PARAM=3 Allan自适应 + 编码器实测转角对比

用法:
  # 采集数据 (先接好串口)
  python capture_turn.py --port COM15 --angle 90

  # 分析已有 CSV
  python capture_turn.py --analyze data/xxxx.csv

数据输出:
  列: type,time_ms,current_yaw,kalman_yaw,acc_angle,gyro_dps,Q,acc_var,at8236_ok,distance_mm,encoder_yaw
"""

import argparse
import csv
import os
import sys
import time
from datetime import datetime

try:
    import serial
except ImportError:
    print("[ERROR] pyserial not installed. Run: pip install pyserial")
    sys.exit(1)

import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False


# ═══════════════════════════════════════════════════════════════
#  采集
# ═══════════════════════════════════════════════════════════════

def capture(port, angle=90, output_dir='.'):
    """连接串口, 发送转弯命令, 采集数据直到转弯完成"""
    print(f"  连接 {port} ...")
    ser = serial.Serial(port, 115200, timeout=0.1, parity=serial.PARITY_NONE)
    time.sleep(1)
    ser.reset_input_buffer()

    # 等待板子启动信息
    start = time.time()
    while time.time() - start < 5:
        line = ser.readline().decode('utf-8', errors='replace').strip()
        if line:
            print(f"  < {line}")
        if 'Awaiting command' in line:
            break

    # 发送转弯命令
    cmd = f"T {angle}\r\n"
    print(f"  > {cmd.strip()}")
    ser.write(cmd.encode())
    time.sleep(0.1)

    # 记录数据
    csv_lines = []
    data_start = None
    turn_complete = False

    print("\n  记录中... (Ctrl+C 可提前停止)")
    print("  " + "-" * 60)

    try:
        while True:
            raw = ser.readline()
            if not raw:
                continue
            line = raw.decode('utf-8', errors='replace').strip()
            if not line:
                continue

            # 检查转弯完成
            if 'Turn complete' in line:
                print(f"  < {line}")
                turn_complete = True
                # 还继续接收一小会稳态数据
                continue
            if turn_complete:
                # 再读 0.5 秒稳态数据
                time.sleep(0.5)
                break

            # 记录 CSV 行 (以 K 或 G 开头)
            if line.startswith('K') or line.startswith('G'):
                csv_lines.append(line)
                if data_start is None:
                    data_start = datetime.now()

    except KeyboardInterrupt:
        print("\n  手动停止")
    finally:
        ser.close()

    if not csv_lines:
        print("[ERROR] 没有采集到数据!")
        return None

    # 保存 CSV
    ts = datetime.now().strftime('%Y%m%d_%H%M%S')
    csv_name = f'turn{angle:+.0f}_PARAM3_{ts}.csv'
    csv_path = os.path.join(output_dir, csv_name)
    header = 'type,time_ms,current_yaw,kalman_yaw,acc_angle,gyro_dps,Q,acc_var,at8236_ok,distance_mm,encoder_yaw'
    with open(csv_path, 'w', newline='') as f:
        f.write(header + '\n')
        for line in csv_lines:
            f.write(line + '\n')

    print(f"\n  保存: {csv_path} ({len(csv_lines)} 条)")
    return csv_path


# ═══════════════════════════════════════════════════════════════
#  分析 & 绘图
# ═══════════════════════════════════════════════════════════════

def analyze(csv_path, output_dir='.'):
    """分析 CSV 数据, 绘制卡尔曼 vs 编码器对比图"""
    import pandas as pd

    df = pd.read_csv(csv_path)
    base = os.path.splitext(os.path.basename(csv_path))[0]

    # 时间归一化
    df['t_s'] = df['time_ms'] / 1000.0
    df['t0'] = df['t_s'] - df['t_s'].iloc[0]

    print(f"\n  分析: {os.path.basename(csv_path)}")
    print(f"  样本数: {len(df)}")
    print(f"  时长: {df['t0'].iloc[-1]:.2f}s")

    # 关键指标
    final_kf = df['kalman_yaw'].iloc[-1]
    final_enc = df['encoder_yaw'].iloc[-1]
    err = (df['kalman_yaw'] - df['encoder_yaw']).abs()
    print(f"  卡尔曼最终偏航: {final_kf:.2f}°")
    print(f"  编码器最终偏航: {final_enc:.2f}°")
    print(f"  稳态误差 (绝对值): {err.iloc[-5:].mean():.2f}°")

    # ── 图1: 卡尔曼 vs 编码器 ──
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.plot(df['t0'], df['kalman_yaw'], 'b-', lw=1.5, label='Kalman yaw (kalman滤波)')
    ax.plot(df['t0'], df['encoder_yaw'], 'r--', lw=1.5, label='Encoder yaw (编码器实测)')
    ax.axhline(y=final_kf, color='b', ls=':', alpha=0.4)
    ax.axhline(y=90, color='gray', ls='--', alpha=0.3, label='Target 90°')
    ax.fill_between(df['t0'], df['kalman_yaw'], df['encoder_yaw'], alpha=0.1, color='gray')
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Yaw (deg)')
    ax.set_title(f'90° 转弯 — 卡尔曼滤波 vs 编码器实测 (PARAM=3)')
    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    p1 = os.path.join(output_dir, f'{base}_kalman_vs_encoder.png')
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    print(f"  图1: {p1}")

    # ── 图2: 追踪误差 ──
    fig, ax = plt.subplots(figsize=(11, 3.5))
    ax.plot(df['t0'], err, 'gray', lw=1.0, label='|Kalman - Encoder|')
    ax.axhline(y=err.iloc[-10:].mean(), color='r', ls='--', alpha=0.5,
               label=f'稳态误差 = {err.iloc[-10:].mean():.2f}°')
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Error (deg)')
    ax.set_title(f'追踪误差随时间变化')
    ax.legend(fontsize=9)
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    p2 = os.path.join(output_dir, f'{base}_tracking_error.png')
    fig.savefig(p2, dpi=150)
    plt.close(fig)
    print(f"  图2: {p2}")

    # ── 图3: 角速度 ──
    fig, ax = plt.subplots(figsize=(11, 3))
    ax.plot(df['t0'], df['gyro_dps'], 'g-', lw=0.8, alpha=0.7)
    ax.set_xlabel('Time (s)')
    ax.set_ylabel('Gyro Z (deg/s)')
    ax.set_title(f'陀螺仪角速度')
    ax.grid(True, alpha=0.3)
    plt.tight_layout()
    p3 = os.path.join(output_dir, f'{base}_gyro_rate.png')
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    print(f"  图3: {p3}")

    return {
        'samples': len(df),
        'duration_s': df['t0'].iloc[-1],
        'kalman_yaw': final_kf,
        'encoder_yaw': final_enc,
        'steady_error': err.iloc[-10:].mean(),
        'max_error': err.max(),
        'csv': csv_path,
    }


# ═══════════════════════════════════════════════════════════════
#  CLI
# ═══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description='90° 转弯实验: 卡尔曼 vs 编码器数据采集与分析',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('--port', '-p', default='COM15', help='串口号 (默认 COM15)')
    parser.add_argument('--angle', '-a', type=float, default=90, help='转弯角度 (默认 90)')
    parser.add_argument('--analyze', '-i', default='', help='分析已有 CSV (代替采集)')
    parser.add_argument('--output', '-o', default='.', help='输出目录')
    args = parser.parse_args()

    os.makedirs(args.output, exist_ok=True)

    if args.analyze:
        if not os.path.exists(args.analyze):
            print(f"[ERROR] 文件不存在: {args.analyze}")
            sys.exit(1)
        results = analyze(args.analyze, args.output)
    else:
        print(f"{'='*55}")
        print(f"  90°转弯实验 — PARAM=3 Allan自适应")
        print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"{'='*55}\n")
        csv_path = capture(args.port, args.angle, args.output)
        if csv_path:
            results = analyze(csv_path, args.output)

    if results:
        print(f"\n{'='*55}")
        print(f"  实验结果摘要")
        print(f"{'='*55}")
        print(f"  样本数:    {results['samples']}")
        print(f"  时长:      {results['duration_s']:.2f}s")
        print(f"  卡尔曼偏航: {results['kalman_yaw']:.2f}°")
        print(f"  编码器偏航: {results['encoder_yaw']:.2f}°")
        print(f"  稳态误差:  {results['steady_error']:.2f}°")
        print(f"  最大误差:  {results['max_error']:.2f}°")
        print(f"{'='*55}\n")


if __name__ == '__main__':
    main()
