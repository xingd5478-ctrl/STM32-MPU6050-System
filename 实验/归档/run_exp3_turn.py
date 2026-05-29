#!/usr/bin/env python3
"""
实验三：90° 原地转弯实验 — 综合运行脚本

支持单次采集分析，或连续测试多组 PARAM 参数对比。

用法:
  # 单次采集 (默认 PARAM=3, 90°):
  python run_exp3_turn.py --port COM11

  # 指定角度和参数组:
  python run_exp3_turn.py --port COM11 --angle 90 --param 3

  # 仅分析已有 CSV:
  python run_exp3_turn.py --analyze data/xxx.csv

  # 连续测试多组参数对比:
  python run_exp3_turn.py --port COM11 --all-params
"""

import argparse
import os
import sys
import time
from datetime import datetime

import numpy as np

# ── 导入 capture_turn 中的 capture 和 analyze ──
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'data', '3', '3.(2)'))
from capture_turn import capture, analyze


# 输出目录
OUTPUT_BASE = os.path.join(os.path.dirname(__file__), 'data', '3', '3.(2)', 'results')
os.makedirs(OUTPUT_BASE, exist_ok=True)


def print_banner(title):
    width = 55
    print()
    print('=' * width)
    print(f'  {title}')
    print(f'  {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
    print('=' * width)


def run_single(port, angle, param, output_dir):
    """运行单次转弯实验"""
    # 提醒用户确认固件的 PARAM_SET
    print()
    print(f"  ⚠ 请确保 STM32 已烧录 PARAM_SET={param} 的固件!")
    print(f"     修改 PID/Core/Src/main.c 中 #define PARAM_SET  {param}")
    print(f"     然后重新编译烧录")
    print()
    input("  准备好后按回车继续...")

    print_banner(f'90° 转弯实验 — PARAM={param}  {angle:+.0f}°')
    csv_path = capture(port, angle, output_dir)
    if not csv_path:
        print("[ERROR] 采集失败!")
        return None

    results = analyze(csv_path, output_dir)
    return results


def run_all_params(port, angles, output_dir):
    """连续测试全部 4 组 PARAM 参数（需每次重新烧录固件）"""
    all_results = {}

    for param in [1, 2, 3, 4]:
        print()
        print('=' * 60)
        print(f'  [PARAM={param}]', end=' ')
        names = {1: '经验默认', 2: 'Allan固定', 3: 'Allan自适应', 4: '纯陀螺仪'}
        print(f'({names.get(param, "未知")})')
        print('=' * 60)
        print()

        for angle in angles:
            param_dir = os.path.join(output_dir, f'PARAM{param}')
            os.makedirs(param_dir, exist_ok=True)
            r = run_single(port, angle, param, param_dir)
            if r:
                key = f'PARAM{param}_{angle:+.0f}'
                all_results[key] = r

        if param < 4:
            print()
            input(f"  PARAM={param} 完成。请修改固件 PARAM_SET={param+1} 并重新烧录，然后按回车继续...")

    # ── 多参数对比图 ──
    if all_results:
        plot_comparison(all_results, output_dir)

    return all_results


def plot_comparison(results, output_dir):
    """绘制多参数对比图"""
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    plt.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'DejaVu Sans']
    plt.rcParams['axes.unicode_minus'] = False

    labels = list(results.keys())
    kf_yaws = [r['kalman_yaw'] for r in results.values()]
    enc_yaws = [r['encoder_yaw'] for r in results.values()]
    steady_errs = [r['steady_error'] for r in results.values()]
    durations = [r['duration_s'] for r in results.values()]

    x = np.arange(len(labels))
    w = 0.3

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))

    # 左图: 最终偏航角对比
    ax1.bar(x - w/2, kf_yaws, w, label='Kalman yaw', color='steelblue')
    ax1.bar(x + w/2, enc_yaws, w, label='Encoder yaw', color='coral')
    ax1.axhline(y=90, color='gray', ls='--', alpha=0.4, label='Target 90°')
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8)
    ax1.set_ylabel('Final Yaw (deg)')
    ax1.set_title('最终偏航角对比')
    ax1.legend(fontsize=8)
    ax1.grid(True, alpha=0.3)

    # 右图: 稳态误差
    ax2.bar(x, steady_errs, w * 1.5, color='salmon')
    for i, v in enumerate(steady_errs):
        ax2.text(i, v + 0.5, f'{v:.2f}°', ha='center', fontsize=9)
    ax2.set_xticks(x)
    ax2.set_xticklabels(labels, fontsize=8)
    ax2.set_ylabel('Steady Error (deg)')
    ax2.set_title('稳态追踪误差对比')
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    out = os.path.join(output_dir, 'comparison_all_params.png')
    fig.savefig(out, dpi=150)
    plt.close(fig)
    print(f"\n  对比图: {out}")


def main():
    parser = argparse.ArgumentParser(
        description='实验三: 90° 原地转弯实验',
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument('--port', '-p', default='COM11', help='串口号')
    parser.add_argument('--angle', '-a', type=float, default=90, help='转弯角度')
    parser.add_argument('--param', type=int, default=3, choices=[1, 2, 3, 4],
                        help='固件 PARAM_SET 编号 (需对应烧录)')
    parser.add_argument('--all-params', action='store_true',
                        help='连续测试全部 4 组参数 (每次需重新烧录)')
    parser.add_argument('--analyze', '-i', default='', help='分析已有 CSV')
    parser.add_argument('--output', '-o', default=OUTPUT_BASE, help='输出目录')
    args = parser.parse_args()

    os.makedirs(args.output, exist_ok=True)

    if args.analyze:
        if not os.path.exists(args.analyze):
            print(f"[ERROR] 文件不存在: {args.analyze}")
            sys.exit(1)
        results = analyze(args.analyze, args.output)
        return

    if args.all_params:
        run_all_params(args.port, [args.angle], args.output)
    else:
        run_single(args.port, args.angle, args.param, args.output)


if __name__ == '__main__':
    main()
