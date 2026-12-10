#!/usr/bin/env python3
"""
磁力计九轴卡尔曼滤波偏航角闭环验证实验

实验目的:
    验证增加磁力计后，Allan优化R/Q参数在偏航通道的有效性。
    对比:
      - gyro_yaw: 纯陀螺积分 (作为下限基准)
      - kalman_yaw: 九轴KF输出 (磁力计观测 + 陀螺预测)
      - mag_heading: 原始磁力计航向角 (观测值)

实验流程:
    1. 传感器静置于水平面，上电采集30秒，完成KF初始化
    2. 手动绕Z轴旋转传感器：
       a. 0° → 90° → 0° (测试小角度跟踪)
       b. 0° → 180° → 0° (测试大角度跟踪)
       c. 0° → 360° 连续旋转 (测试环绕处理)
       d. 随机晃动 + 静止 (测试抗干扰恢复)
    3. 每组重复10次，保存CSV数据

数据输出 (CSV格式):
    timestamp_ms, kalman_yaw, gyro_yaw, mag_heading, kf_gain,
    q_mult, gz_dps, ax_g, ay_g, az_g, kf_updated
"""

import serial
import struct
import csv
import time
import os
import sys
from datetime import datetime
from pathlib import Path


# ============================================================
#  配置
# ============================================================
SERIAL_PORT = "COM3"       # 根据实际串口号修改
SERIAL_BAUD = 460800
OUTPUT_DIR = Path(__file__).parent / "实验数据" / "mag_kf"


# ============================================================
#  帧解析
# ============================================================
def crc16(data: bytes) -> int:
    """CRC-16-CCITT"""
    crc = 0xFFFF
    for byte in data:
        crc ^= (byte << 8)
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x1021
            else:
                crc <<= 1
        crc &= 0xFFFF
    return crc


def parse_telemetry_v1(buf: bytes) -> dict | None:
    """
    解析扩展遥测帧 (40字节, telemetry version 0x01).

    帧格式:
        [0-1]:   0xBADD
        [2]:     seq
        [3-4]:   kalman_yaw (int16, deg*10)
        [5-6]:   target_yaw  (int16, deg*10)
        [7-8]:   motor_left_pwm (int16)
        [9-10]:  motor_right_pwm (int16)
        [11-12]: ax_raw (int16)
        [13-14]: ay_raw (int16)
        [15-16]: az_raw (int16)
        [17-18]: gx_raw (int16)
        [19-20]: gy_raw (int16)
        [21-22]: gz_raw (int16)
        [23]:    emergency_stop
        [24]:    heading_mode
        [25]:    last_cmd_id
        [26-27]: jitter_us*10 (uint16)
        [28]:    missed_cycles (uint8)
        [29]:    telemetry_version (0x01)
        [30-31]: gyro_yaw (int16, deg*10)
        [32-33]: mag_heading (int16, deg*10)
        [34-35]: kf_gain (uint16, gain*1000)
        [36]:    kf_updated (uint8)
        [37]:    reserved
        [38-39]: CRC16
    """
    if len(buf) < 40:
        return None
    if buf[0] != 0xBA or buf[1] != 0xDD:
        return None
    if buf[29] != 0x01:
        return None

    # Verify CRC
    crc = crc16(buf[:38])
    crc_recv = struct.unpack_from('<H', buf, 38)[0]
    if crc != crc_recv:
        return None

    # Parse fields
    def i16(off): return struct.unpack_from('<h', buf, off)[0]
    def u16(off): return struct.unpack_from('<H', buf, off)[0]

    return {
        'seq': buf[2],
        'kalman_yaw': i16(3) / 10.0,
        'target_yaw': i16(5) / 10.0,
        'motor_l': i16(7),
        'motor_r': i16(9),
        'ax_raw': i16(11),
        'ay_raw': i16(13),
        'az_raw': i16(15),
        'gx_raw': i16(17),
        'gy_raw': i16(19),
        'gz_raw': i16(21),
        'emergency_stop': buf[23],
        'heading_mode': buf[24],
        'last_cmd_id': buf[25],
        'jitter_us': u16(26) / 10.0,
        'missed_cycles': buf[28],
        'gyro_yaw': i16(30) / 10.0,
        'mag_heading': i16(32) / 10.0,
        'kf_gain': u16(34) / 1000.0,
        'kf_updated': buf[36],
        'q_mult': buf[37] / 10.0,
    }


# ============================================================
#  串口同步与数据采集
# ============================================================
def find_sync(ser: serial.Serial, timeout: float = 5.0) -> bool:
    """查找帧头 0xBADD 实现字节同步."""
    t0 = time.time()
    buf = b''
    while time.time() - t0 < timeout:
        byte = ser.read(1)
        if not byte:
            continue
        buf += byte
        # 查找帧头
        idx = buf.find(b'\xBA\xDD')
        if idx >= 0 and len(buf) >= idx + 40:
            # 把剩余的放回缓冲区 (通过 ser.reset_input_buffer 重新处理)
            # 简化: 找到帧头后返回成功
            return True
    return False


def collect_experiment(ser: serial.Serial, duration_s: float,
                       label: str) -> list[dict]:
    """
    采集一段时间的数据。

    返回: list of parsed telemetry dicts
    """
    print(f"  [{label}] 采集 {duration_s:.0f}s ...", end=" ", flush=True)
    data = []
    t0 = time.time()
    buf = b''

    while time.time() - t0 < duration_s:
        # Read available bytes
        try:
            chunk = ser.read(ser.in_waiting or 1)
        except serial.SerialTimeoutError:
            continue
        if not chunk:
            continue

        buf += chunk

        # Parse frames
        while len(buf) >= 40:
            # Find frame start
            idx = buf.find(b'\xBA\xDD')
            if idx < 0:
                buf = buf[-2:]  # Keep last 2 bytes (might be start of frame)
                break
            if idx > 0:
                buf = buf[idx:]  # Discard bytes before frame start
            if len(buf) < 40:
                break

            frame = parse_telemetry_v1(buf[:40])
            if frame:
                frame['elapsed_s'] = time.time() - t0
                data.append(frame)
                buf = buf[40:]
            else:
                buf = buf[2:]  # Skip the spurious 0xBA, try next

    print(f"{len(data)} 帧")
    return data


# ============================================================
#  数据分析与统计
# ============================================================
def analyze_run(data: list[dict], label: str) -> dict:
    """
    对单次实验数据进行分析。

    计算:
        - kalman_yaw vs gyro_yaw 的RMSE (相对于 mag_heading 作为参考)
        - kalman_yaw vs mag_heading 的RMSE
        - gyro_yaw vs mag_heading 的RMSE (用于对比)
        - KF增益统计
        - Q放大倍数统计
    """
    if len(data) < 10:
        return {'error': 'insufficient data', 'n': len(data)}

    import numpy as np

    kalman = np.array([d['kalman_yaw'] for d in data])
    gyro = np.array([d['gyro_yaw'] for d in data])
    mag = np.array([d['mag_heading'] for d in data])
    gain = np.array([d['kf_gain'] for d in data])
    q_mult = np.array([d['q_mult'] for d in data]) if 'q_mult' in data[0] else None
    kf_upd = np.array([d['kf_updated'] for d in data])

    # KF updated frames only
    mask_upd = kf_upd == 1

    results = {
        'label': label,
        'n_total': len(data),
        'n_kf_updated': int(np.sum(mask_upd)),
        'kf_update_rate': float(np.mean(mask_upd)),
        # RMSE: KF vs Mag (滤波后的误差)
        'rmse_kf_vs_mag': float(np.sqrt(np.mean((kalman[mask_upd] - mag[mask_upd])**2))),
        # RMSE: Gyro vs Mag (纯积分误差)
        'rmse_gyro_vs_mag': float(np.sqrt(np.mean((gyro - mag)**2))),
        # 改善倍数
        'improvement_x': 0.0,
        # KF 统计
        'kf_gain_mean': float(np.mean(gain[mask_upd])),
        'kf_gain_std': float(np.std(gain[mask_upd])),
    }
    if results['rmse_kf_vs_mag'] > 0:
        results['improvement_x'] = results['rmse_gyro_vs_mag'] / results['rmse_kf_vs_mag']

    return results


# ============================================================
#  主实验流程
# ============================================================
def run_experiments(port: str, baud: int = SERIAL_BAUD):
    """执行完整实验流程."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    print(f"打开串口 {port} @ {baud} ...")
    ser = serial.Serial(port, baud, timeout=0.1)
    ser.reset_input_buffer()
    time.sleep(1.0)

    # 验证同步
    print("同步帧头 ...", end=" ")
    if not find_sync(ser):
        print("FAILED: 未检测到遥测帧, 检查串口连接")
        ser.close()
        return
    print("OK")

    # ========== 实验一: 静态基准 (30s) ==========
    print("\n=== 实验一: 静态基准 ===")
    static_data = collect_experiment(ser, 30.0, "static_baseline")
    save_csv(static_data, OUTPUT_DIR / f"{timestamp}_static.csv")

    # ========== 实验二: 小角度 (±30°) 倾斜 ==========
    for i in range(10):
        input(f"\n=== 实验二-{i+1}/10: 小角度30°倾斜 ===\n"
              f"  将传感器绕Z轴旋转约30°后回到原位.\n"
              f"  准备好后按 Enter 开始采集 (10s)...")
        data = collect_experiment(ser, 10.0, f"small_angle_{i+1}")
        save_csv(data, OUTPUT_DIR / f"{timestamp}_small_30deg_{i+1:02d}.csv")

    # ========== 实验三: 大角度 (±90°) 旋转 ==========
    for i in range(10):
        input(f"\n=== 实验三-{i+1}/10: 大角度90°旋转 ===\n"
              f"  将传感器绕Z轴旋转约90°.\n"
              f"  准备好后按 Enter 开始采集 (15s)...")
        data = collect_experiment(ser, 15.0, f"large_angle_{i+1}")
        save_csv(data, OUTPUT_DIR / f"{timestamp}_large_90deg_{i+1:02d}.csv")

    # ========== 实验四: 抗干扰恢复 ==========
    for i in range(10):
        input(f"\n=== 实验四-{i+1}/10: 抗干扰恢复 ===\n"
              f"  快速随机晃动传感器, 然后放回静止.\n"
              f"  准备好后按 Enter 开始采集 (20s)...")
        data = collect_experiment(ser, 20.0, f"disturbance_{i+1}")
        save_csv(data, OUTPUT_DIR / f"{timestamp}_disturbance_{i+1:02d}.csv")

    ser.close()
    print(f"\n\n实验完成! 数据保存在: {OUTPUT_DIR}")
    print(f"时间戳: {timestamp}")


def save_csv(data: list[dict], filepath: Path):
    """保存数据为CSV."""
    if not data:
        print(f"  [WARN] 无数据, 跳过保存 {filepath.name}")
        return

    fieldnames = ['elapsed_s', 'kalman_yaw', 'gyro_yaw', 'mag_heading',
                  'kf_gain', 'q_mult', 'kf_updated',
                  'gz_raw', 'ax_raw', 'ay_raw', 'az_raw',
                  'seq', 'motor_l', 'motor_r', 'jitter_us', 'missed_cycles']

    with open(filepath, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(data)
    print(f"  -> {filepath.name} ({len(data)} 帧)")


# ============================================================
#  快速验证模式 (桌面采集, 不需要交互)
# ============================================================
def quick_capture(port: str, duration: float = 30.0, baud: int = SERIAL_BAUD):
    """
    快速采集模式: 连续采集指定时间, 保存单个CSV文件.

    用法: python mag_kf_experiment.py --quick
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    print(f"快速采集模式: {duration}s @ {port}")
    ser = serial.Serial(port, baud, timeout=0.1)
    ser.reset_input_buffer()
    time.sleep(1.0)

    if not find_sync(ser):
        print("同步失败, 检查连接")
        ser.close()
        return

    print("开始采集...")
    data = collect_experiment(ser, duration, "quick_capture")
    save_csv(data, OUTPUT_DIR / f"{timestamp}_quick.csv")

    # 快速统计
    if data:
        result = analyze_run(data, "quick")
        print(f"\n快速统计:")
        print(f"  帧数: {result['n_total']}")
        print(f"  KF更新率: {result['kf_update_rate']:.1%}")
        print(f"  KF vs Mag RMSE: {result['rmse_kf_vs_mag']:.2f}°")
        print(f"  Gyro vs Mag RMSE: {result['rmse_gyro_vs_mag']:.2f}°")
        if result['improvement_x'] > 0:
            print(f"  KF 改善: {result['improvement_x']:.1f}x")
        print(f"  KF 增益均值: {result['kf_gain_mean']:.3f}")

    ser.close()
    return data


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='磁力计九轴KF偏航闭环实验')
    parser.add_argument('--port', default=SERIAL_PORT, help=f'串口号 (默认: {SERIAL_PORT})')
    parser.add_argument('--baud', type=int, default=SERIAL_BAUD, help='波特率')
    parser.add_argument('--quick', action='store_true', help='快速采集模式 (非交互)')
    parser.add_argument('--duration', type=float, default=30.0, help='快速采集时长 (秒)')
    parser.add_argument('--analyze', type=str, help='分析已有的CSV文件或目录')
    args = parser.parse_args()

    if args.analyze:
        analyze_csv_dir(Path(args.analyze))
    elif args.quick:
        quick_capture(args.port, args.duration, args.baud)
    else:
        run_experiments(args.port, args.baud)
