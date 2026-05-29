#!/usr/bin/env python3
"""
实验一：MPU6050 陀螺仪静态数据采集与 Allan 方差分析

功能:
  1. 长时间静态数据记录 (CSV + MAT)
  2. Allan 方差计算 → 噪声参数 (ARW, BI, RRW)
  3. 卡尔曼滤波 R/Q 优化
  4. 发布级绘图输出

用法:
  # 记录 2 小时静态数据 (仅原始陀螺, 无融合)
  python run_experiment1.py record --port COM11 --duration 7200 --output data/

  # 分析已记录的 CSV
  python run_experiment1.py analyze --input data/recording_20260430_120000.csv

  # 完整流程: 记录 + 分析
  python run_experiment1.py all --port COM11 --duration 7200 --output data/
"""

import argparse
import csv
import os
import sys
import time
import struct
from datetime import datetime

import numpy as np

# ── 添加项目路径 ──
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'python'))
from config import FRAME_RAW_SIZE, FRAME_RAW_PAYLOAD_LEN, GYRO_SCALE, ACCEL_SCALE, SAMPLE_RATE
from analysis.allan_variance import run_allan_analysis
from analysis.data_exporter import export_mat

# ═══════════════════════════════════════════════════════════════
#  常量
# ═══════════════════════════════════════════════════════════════

RECORDINGS_DIR = os.path.join(os.path.dirname(__file__), 'data')
os.makedirs(RECORDINGS_DIR, exist_ok=True)

# ═══════════════════════════════════════════════════════════════
#  CRC16 (与 MCU/Python 协议一致)
# ═══════════════════════════════════════════════════════════════

def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= (byte << 8) & 0xFFFF
        for _ in range(8):
            if crc & 0x8000:
                crc = ((crc << 1) ^ 0x1021) & 0xFFFF
            else:
                crc = (crc << 1) & 0xFFFF
    return crc


# ═══════════════════════════════════════════════════════════════
#  帧解析
# ═══════════════════════════════════════════════════════════════

def parse_raw_frame(data: bytes):
    """解析 20B 原始 6 轴帧, 返回 (seq, accel_raw, gyro_raw, crc_ok)"""
    if len(data) < FRAME_RAW_SIZE:
        return None
    if data[0] != 0xAA or data[1] != 0xDD:
        return None
    if data[2] != FRAME_RAW_PAYLOAD_LEN:
        return None

    calc = crc16(data[:FRAME_RAW_PAYLOAD_LEN])
    stored = struct.unpack('<H', data[FRAME_RAW_PAYLOAD_LEN:FRAME_RAW_PAYLOAD_LEN + 2])[0]
    crc_ok = (calc == stored)

    seq = data[3] | ((data[4] & 0x7F) << 8)
    ax, ay, az = struct.unpack('<3h', data[6:12])
    gx, gy, gz = struct.unpack('<3h', data[12:18])

    return {
        'seq': seq,
        'accel_raw': np.array([ax, ay, az], dtype=np.int16),
        'gyro_raw': np.array([gx, gy, gz], dtype=np.int16),
        'crc_ok': crc_ok,
    }


# ═══════════════════════════════════════════════════════════════
#  记录器 (直接串口读取, 绕过所有融合处理)
# ═══════════════════════════════════════════════════════════════

class RawRecorder:
    """直接串口记录器 — 仅记录原始数据, 不执行任何处理"""

    def __init__(self, port, baud=460800):
        self.port = port
        self.baud = baud
        self._ser = None

    def record(self, duration_s, output_path, callback=None):
        """
        记录静态数据

        Parameters
        ----------
        duration_s : float
            记录时长 (秒)
        output_path : str
            CSV 输出路径
        callback : callable, optional
            进度回调 callback(elapsed, frame_count, fps)
        """
        import serial
        self._ser = serial.Serial(self.port, self.baud, timeout=0.01)

        # 设置低延迟
        try:
            import ctypes
            handle = ctypes.windll.kernel32.CreateFileW(
                rf"\.\{self.port}", 0x80000000 | 0x40000000, 0, None, 3, 0, None)
            if handle not in (-1, ctypes.c_uint32(-1).value):
                buf = (ctypes.c_uint32 * 5)(1, 0, 0, 0, 0)
                ctypes.windll.kernel32.SetCommTimeouts(handle, buf)
                ctypes.windll.kernel32.CloseHandle(handle)
        except Exception:
            pass

        # 清空缓冲区
        self._ser.reset_input_buffer()
        time.sleep(0.2)
        self._ser.reset_input_buffer()

        buf = bytearray()
        frames = []
        start = time.monotonic()
        last_log = 0
        last_callback = 0
        seq_errors = 0
        last_seq = -1

        os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
        with open(output_path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow([
                'time', 'frame', 'ax_raw', 'ay_raw', 'az_raw',
                'gx_raw', 'gy_raw', 'gz_raw',
                'ax_g', 'ay_g', 'az_g',
                'gx_dps', 'gy_dps', 'gz_dps',
                'crc_ok',
            ])

            while True:
                elapsed = time.monotonic() - start
                if elapsed >= duration_s:
                    break

                # 读取数据
                if self._ser.in_waiting:
                    chunk = self._ser.read(min(self._ser.in_waiting, 4096))
                    buf.extend(chunk)

                # 解析
                while True:
                    if len(buf) < FRAME_RAW_SIZE:
                        break
                    if buf[0] != 0xAA or buf[1] != 0xDD:
                        buf.pop(0)
                        continue
                    if len(buf) < FRAME_RAW_SIZE:
                        break

                    frame_data = bytes(buf[:FRAME_RAW_SIZE])
                    result = parse_raw_frame(frame_data)
                    if result is None:
                        buf = buf[FRAME_RAW_SIZE:]
                        continue

                    buf = buf[FRAME_RAW_SIZE:]
                    t = time.monotonic() - start

                    # 丢帧检测
                    if last_seq >= 0:
                        expected = (last_seq + 1) & 0x7FFF
                        if result['seq'] != expected:
                            seq_errors += 1
                    last_seq = result['seq']

                    # 单位转换
                    accel_g = result['accel_raw'].astype(np.float64) / ACCEL_SCALE
                    gyro_dps = result['gyro_raw'].astype(np.float64) / GYRO_SCALE

                    writer.writerow([
                        f"{t:.6f}",
                        result['seq'],
                        int(result['accel_raw'][0]), int(result['accel_raw'][1]), int(result['accel_raw'][2]),
                        int(result['gyro_raw'][0]), int(result['gyro_raw'][1]), int(result['gyro_raw'][2]),
                        f"{accel_g[0]:.6f}", f"{accel_g[1]:.6f}", f"{accel_g[2]:.6f}",
                        f"{gyro_dps[0]:.4f}", f"{gyro_dps[1]:.4f}", f"{gyro_dps[2]:.4f}",
                        int(result['crc_ok']),
                    ])
                    frames.append(result)

                # 进度输出
                now = time.monotonic()
                if now - last_log >= 5.0:
                    fps = len(frames) / (now - start) if (now - start) > 0 else 0
                    progress = elapsed / duration_s * 100
                    print(f"  [{elapsed:.0f}s/{duration_s:.0f}s] {progress:.0f}%  "
                          f"{len(frames)} frames, {fps:.1f} FPS, "
                          f"seq_err={seq_errors}", end='\r')
                    last_log = now

                if callback and now - last_callback >= 1.0:
                    callback(elapsed, len(frames), len(frames) / max(elapsed, 0.1))
                    last_callback = now

                time.sleep(0.001)

        elapsed_total = time.monotonic() - start
        print(f"\n  [Done] {len(frames)} frames in {elapsed_total:.0f}s, "
              f"{len(frames)/elapsed_total:.1f} FPS, seq_err={seq_errors}")

        self._ser.close()
        return frames, elapsed_total


# ═══════════════════════════════════════════════════════════════
#  Allan 方差分析与绘图
# ═══════════════════════════════════════════════════════════════

def analyze_csv(csv_path, fs=SAMPLE_RATE, gyro_channel='gz_dps', output_dir=None):
    """
    分析 CSV 记录数据, 计算 Allan 方差并提取噪声参数

    Parameters
    ----------
    csv_path : str
        CSV 文件路径
    fs : float
        采样率 (Hz)
    gyro_channel : str
        要分析的陀螺通道列名 ('gx_dps', 'gy_dps', 'gz_dps')
    output_dir : str or None
        结果输出目录 (None = 与 CSV 同目录)

    Returns
    -------
    results : dict
        分析结果
    """
    # 通道列索引
    header_map = {
        'time': 0, 'frame': 1, 'ax_raw': 2, 'ay_raw': 3, 'az_raw': 4,
        'gx_raw': 5, 'gy_raw': 6, 'gz_raw': 7,
        'ax_g': 8, 'ay_g': 9, 'az_g': 10,
        'gx_dps': 11, 'gy_dps': 12, 'gz_dps': 13, 'crc_ok': 14,
    }
    col = header_map.get(gyro_channel)
    if col is None:
        raise ValueError(f"未知通道: {gyro_channel}, 可选: {list(header_map.keys())}")

    # 读取 CSV
    print(f"  Loading CSV: {csv_path}")
    data = []
    crc_ok_count = 0
    n_rows = 0
    with open(csv_path, 'r') as f:
        reader = csv.reader(f)
        header = next(reader)
        for row in reader:
            if len(row) <= col:
                continue
            try:
                val = float(row[col])
                data.append(val)
                if len(row) > header_map['crc_ok'] and row[header_map['crc_ok']] == '1':
                    crc_ok_count += 1
                n_rows += 1
            except (ValueError, IndexError):
                continue

    data = np.array(data)
    ts = np.arange(len(data)) / fs

    print(f"  Total frames: {n_rows}")
    print(f"  CRC OK: {crc_ok_count}/{n_rows}")
    print(f"  Channel '{gyro_channel}': {len(data)} samples")
    print(f"  Mean: {np.mean(data):.4f} dps")
    print(f"  Std: {np.std(data):.4f} dps")
    print(f"  Duration: {len(data)/fs:.0f}s ({len(data)/fs/3600:.2f}h)")

    # 去除均值 (Allan 方差分析需要零均值)
    data_detrend = data - np.mean(data)

    # Allan 方差分析
    print(f"\n  Computing Allan variance...")
    results = run_allan_analysis(data_detrend, fs)
    tau = results['tau']
    adev = results['adev']
    params = results['params']
    R_opt = results['R_opt']
    Q_opt = results['Q_opt']

    # 打印结果
    print(f"\n  {'='*50}")
    print(f"  Allan Variance Results — {gyro_channel}")
    print(f"  {'='*50}")
    print(f"  ARW (angle random walk):       {params.get('angle_random_walk', float('nan')):.4f} deg/sqrt(h)")
    print(f"  BI  (bias instability):        {params.get('bias_instability', float('nan')):.6e} deg/s")
    if np.isfinite(params.get('rate_random_walk', float('nan'))):
        print(f"  RRW (rate random walk):        {params['rate_random_walk']:.6e} (deg/s)/sqrt(h)")
    if np.isfinite(R_opt):
        print(f"  R_opt (measurement noise):     {R_opt:.4e}")
    if np.isfinite(Q_opt):
        print(f"  Q_opt (process noise):         {Q_opt:.4e}")
    print(f"  {'='*50}")

    # 输出目录
    if output_dir is None:
        output_dir = os.path.dirname(csv_path)
    os.makedirs(output_dir, exist_ok=True)
    base = os.path.splitext(os.path.basename(csv_path))[0]

    # 导出 MAT
    mat_path = os.path.join(output_dir, f"{base}_allan.mat")
    mat_data = {
        'tau': tau,
        'adev': adev,
        'raw_data': data_detrend,
        'fs': fs,
        'angle_random_walk': params.get('angle_random_walk', float('nan')),
        'bias_instability': params.get('bias_instability', float('nan')),
        'rate_random_walk': params.get('rate_random_walk', float('nan')),
        'R_opt': R_opt,
        'Q_opt': Q_opt,
        'channel': gyro_channel,
        'analysis_date': datetime.now().isoformat(),
    }
    export_mat(mat_path, mat_data)
    print(f"  MAT saved: {mat_path}")

    # 绘图
    _plot_allan(tau, adev, params, gyro_channel, output_dir, base)

    # 保存详细结果的文本文件
    txt_path = os.path.join(output_dir, f"{base}_allan_params.txt")
    with open(txt_path, 'w') as f:
        f.write(f"Allan Variance Analysis Results\n")
        f.write(f"File: {csv_path}\n")
        f.write(f"Channel: {gyro_channel}\n")
        f.write(f"Sample Rate: {fs} Hz\n")
        f.write(f"Date: {datetime.now().isoformat()}\n")
        f.write(f"{'='*50}\n")
        f.write(f"ARW:  {params.get('angle_random_walk', float('nan')):.6f} °/√h\n")
        f.write(f"BI:   {params.get('bias_instability', float('nan')):.6e} °/s\n")
        if np.isfinite(params.get('rate_random_walk', float('nan'))):
            f.write(f"RRW:  {params['rate_random_walk']:.6e} (°/s)/√h\n")
        if np.isfinite(R_opt):
            f.write(f"R_opt: {R_opt:.6e}\n")
        if np.isfinite(Q_opt):
            f.write(f"Q_opt: {Q_opt:.6e}\n")
        f.write(f"{'='*50}\n")
        f.write(f"Raw data points: {len(data_detrend)}\n")
        f.write(f"Duration: {len(data_detrend)/fs:.0f}s ({len(data_detrend)/fs/3600:.2f}h)\n")
    print(f"  Parameters saved: {txt_path}")

    return results


def _plot_allan(tau, adev, params, channel_name, output_dir, base):
    """绘制 Allan 标准差曲线 (发布级)"""
    try:
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
        plt.rcParams['axes.unicode_minus'] = False

        fig, ax = plt.subplots(figsize=(10, 7))

        # 主曲线
        ax.loglog(tau, adev, 'b-', linewidth=2, label='Allan 标准差')

        # 标注噪声区域
        min_idx = np.argmin(adev)
        tau_min = tau[min_idx]
        adev_min = adev[min_idx]

        # ARW 区域 (斜率 -1/2): tau=1s 附近
        idx_1s = np.argmin(np.abs(tau - 1))
        arw_val = params.get('angle_random_walk', float('nan'))
        if np.isfinite(arw_val):
            # 绘制 -1/2 斜率参考线
            tau_arw = tau[max(0, idx_1s - 5):min(len(tau), idx_1s + 5)]
            if len(tau_arw) >= 3:
                adev_arw = adev[max(0, idx_1s - 5):min(len(tau), idx_1s + 5)]
                ax.loglog(tau_arw, adev_arw, 'r-', linewidth=3, alpha=0.7, label=f'ARW = {arw_val:.3f} °/√h')

        # BI 区域 (最小值)
        if np.isfinite(params.get('bias_instability', float('nan'))):
            bi_val = params['bias_instability']
            ax.axhline(y=bi_val, color='g', linestyle='--', linewidth=1.5, alpha=0.7,
                       label=f'BI = {bi_val:.2e} °/s (τ={tau_min:.0f}s)')
            ax.axvline(x=tau_min, color='g', linestyle=':', linewidth=1, alpha=0.5)

        # RRW 区域 (斜率 +1/2)
        if np.isfinite(params.get('rate_random_walk', float('nan'))):
            rrw_val = params['rate_random_walk']
            long_mask = tau > 100
            if long_mask.sum() > 3:
                tau_rrw = tau[long_mask]
                adev_rrw = adev[long_mask]
                ax.loglog(tau_rrw, adev_rrw, 'm-', linewidth=3, alpha=0.7,
                          label=f'RRW = {rrw_val:.2e} (°/s)/√h')

        # 网格与标注
        ax.set_xlabel('Cluster Time (s)', fontsize=13)
        ax.set_ylabel('Allan Deviation', fontsize=13)
        ax.set_title(f'Allan Variance Analysis — {channel_name}', fontsize=14, fontweight='bold')
        ax.grid(True, alpha=0.3, which='both')
        ax.legend(fontsize=11, loc='best')

        # 文本框显示参数
        txt_lines = []
        if np.isfinite(arw_val):
            txt_lines.append(f'ARW = {arw_val:.4f} °/√h')
        if np.isfinite(params.get('bias_instability', float('nan'))):
            txt_lines.append(f'BI  = {params["bias_instability"]:.2e} °/s')
        if np.isfinite(params.get('rate_random_walk', float('nan'))):
            txt_lines.append(f'RRW = {params["rate_random_walk"]:.2e} (°/s)/√h')
        if txt_lines:
            ax.text(0.97, 0.03, '\n'.join(txt_lines), transform=ax.transAxes,
                    fontsize=10, verticalalignment='bottom', horizontalalignment='right',
                    bbox=dict(boxstyle='round,pad=0.5', facecolor='wheat', alpha=0.8))

        fig.tight_layout()

        # 保存
        png_path = os.path.join(output_dir, f"{base}_allan.png")
        fig.savefig(png_path, dpi=200, bbox_inches='tight')
        print(f"  Plot saved: {png_path}")

        pdf_path = os.path.join(output_dir, f"{base}_allan.pdf")
        fig.savefig(pdf_path, bbox_inches='tight')
        print(f"  Vector figure saved: {pdf_path}")

        plt.close(fig)
    except ImportError:
        print("  [WARN] matplotlib not installed, skipping plot")


# ═══════════════════════════════════════════════════════════════
#  CLI
# ═══════════════════════════════════════════════════════════════

def cmd_record(args):
    """Record static data"""
    port = args.port
    duration = args.duration
    output = args.output

    if not output:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output = os.path.join(RECORDINGS_DIR, f"experiment1_{ts}.csv")

    print(f"  Port: {port}")
    print(f"  Duration: {duration}s ({duration/3600:.2f}h)")
    print(f"  Output: {output}")
    print(f"  Sample rate: {SAMPLE_RATE} Hz")
    print()

    recorder = RawRecorder(port)
    frames, elapsed = recorder.record(duration, output)

    print(f"\n  Recording complete!")
    print(f"  Frames: {len(frames)}")
    print(f"  Duration: {elapsed:.0f}s")
    print(f"  Avg FPS: {len(frames)/elapsed:.1f}")
    print(f"  Saved: {output}")
    print()
    print(f"  Next: python run_experiment1.py analyze --input \"{output}\"")

    # also save MAT
    mat_path = output.replace('.csv', '.mat')
    n = len(frames)
    if n > 0:
        gyro_data = np.array([f['gyro_raw'].astype(np.float64) / GYRO_SCALE for f in frames])
        accel_data = np.array([f['accel_raw'].astype(np.float64) / ACCEL_SCALE for f in frames])
        mat_dict = {
            'time': np.arange(n) / SAMPLE_RATE,
            'frame': np.array([f['seq'] for f in frames]),
            'gyro_raw': np.array([f['gyro_raw'] for f in frames]),
            'accel_raw': np.array([f['accel_raw'] for f in frames]),
            'gyro_dps': gyro_data,
            'accel_g': accel_data,
            'fs': SAMPLE_RATE,
            'crc_ok': np.array([f['crc_ok'] for f in frames], dtype=bool),
        }
        export_mat(mat_path, mat_dict)
        print(f"  MAT: {mat_path}")


def cmd_analyze(args):
    """分析已记录的数据"""
    csv_path = args.input
    if not os.path.exists(csv_path):
        print(f"[ERROR] 文件不存在: {csv_path}")
        sys.exit(1)

    channel = args.channel
    output_dir = args.output or os.path.dirname(csv_path)

    print(f"  Input: {csv_path}")
    print(f"  Channel: {channel}")
    print()

    results = analyze_csv(csv_path, fs=SAMPLE_RATE, gyro_channel=channel, output_dir=output_dir)


def cmd_all(args):
    """Full pipeline: record + analyze"""
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = args.output or os.path.join(RECORDINGS_DIR, f"experiment1_{ts}.csv")

    # 记录
    args.output = output
    cmd_record(args)

    # 分析
    print(f"\n{'='*60}")
    print(f"  开始 Allan 方差分析")
    print(f"{'='*60}\n")
    analyze_csv(output, fs=SAMPLE_RATE, gyro_channel=args.channel)


def main():
    parser = argparse.ArgumentParser(
        description="Experiment 1: MPU6050 static gyro capture and Allan variance analysis",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    sub = parser.add_subparsers(dest='cmd', help='Available commands')

    # record
    p_record = sub.add_parser('record', help='Record static gyro data')
    p_record.add_argument('--port', '-p', default='COM11', help='Serial port')
    p_record.add_argument('--duration', '-d', type=float, default=7200,
                          help='Recording duration in seconds (default: 7200 = 2h)')
    p_record.add_argument('--output', '-o', default='', help='CSV output path')

    # analyze
    p_analyze = sub.add_parser('analyze', help='Allan variance analysis on CSV')
    p_analyze.add_argument('--input', '-i', required=True, help='CSV input path')
    p_analyze.add_argument('--channel', '-c', default='gz_dps',
                           choices=['gx_dps', 'gy_dps', 'gz_dps'],
                           help='Gyro channel (default: gz_dps)')
    p_analyze.add_argument('--output', '-o', default='', help='Output directory')

    # all
    p_all = sub.add_parser('all', help='Record + analyze full pipeline')
    p_all.add_argument('--port', '-p', default='COM11', help='Serial port')
    p_all.add_argument('--duration', '-d', type=float, default=7200,
                       help='Recording duration in seconds')
    p_all.add_argument('--channel', '-c', default='gz_dps',
                       choices=['gx_dps', 'gy_dps', 'gz_dps'],
                       help='Gyro channel (default: gz_dps)')
    p_all.add_argument('--output', '-o', default='', help='Output directory')

    args = parser.parse_args()
    if args.cmd is None:
        parser.print_help()
        return

    print(f"{'='*60}")
    print(f"  Experiment 1: Static Gyro Data Capture & Allan Variance Analysis")
    print(f"  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"{'='*60}\n")

    if args.cmd == 'record':
        cmd_record(args)
    elif args.cmd == 'analyze':
        cmd_analyze(args)
    elif args.cmd == 'all':
        cmd_all(args)


if __name__ == '__main__':
    main()
