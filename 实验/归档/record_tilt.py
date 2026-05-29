"""
Roll/Pitch 倾斜实验 — 数据录制脚本
用法: python record_tilt.py COM端口号
按 Ctrl+C 停止录制
"""

import sys
import os
import time
import struct
import csv
import numpy as np

# 复用 python/ 下的协议和融合模块
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'python'))
from protocol import parse_raw_frame, crc16
from config import FRAME_RAW_6AXIS, FRAME_RAW_SIZE, FRAME_RAW_PAYLOAD_LEN, ACCEL_TO_MG
from fusion import FusionPipeline

import serial


def main():
    if len(sys.argv) < 2:
        print("用法: python record_tilt.py COM端口号")
        print("示例: python record_tilt.py COM14")
        sys.exit(1)

    port = sys.argv[1]
    baud = 460800

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'tilt')
    os.makedirs(out_dir, exist_ok=True)
    ts = time.strftime("%Y%m%d_%H%M%S")
    csv_path = os.path.join(out_dir, f"tilt_{ts}.csv")

    print(f"串口: {port} @ {baud}")
    print(f"输出: {csv_path}")

    # 连接串口
    ser = serial.Serial(port, baud, timeout=0.05)
    time.sleep(0.5)
    ser.reset_input_buffer()

    # 初始化融合流水线 (校准 + Madgwick)
    fusion = FusionPipeline()

    f = open(csv_path, 'w', newline='', encoding='utf-8')
    writer = csv.writer(f)
    writer.writerow([
        'time', 'frame',
        'ax_mg', 'ay_mg', 'az_mg',
        'pitch_deg', 'roll_deg', 'yaw_deg',
        'ax_filt', 'ay_filt', 'az_filt',
        'pitch_filt', 'roll_filt', 'yaw_filt',
        'gx_dps', 'gy_dps', 'gz_dps',
    ])

    t_start = time.time()
    frame_count = 0
    error_count = 0
    buf = b''

    print()
    print("=" * 55)
    print("  录制中 — 请按以下顺序倾斜 MPU6050 板子:")
    print("=" * 55)
    print()
    print("  【静态部分 — 缓慢倾斜，每步保持 ~15秒】")
    print("    1. 水平静置")
    print("    2. Roll → +30°")
    print("    3. Roll → +60°")
    print("    4. Roll → -30°")
    print("    5. 回到水平")
    print("    6. Pitch → +30°")
    print("    7. Pitch → +60°")
    print("    8. Pitch → -30°")
    print("    9. 回到水平")
    print()
    print("  【动态部分 — 快速但不暴力，重复5次】")
    print("   10. Roll:   0°→+45°→0° (×5)")
    print("   11. Pitch:  0°→+45°→0° (×5)")
    print()
    print("  完成后按 Ctrl+C 停止")
    print("-" * 55)

    last_report = time.time()
    pitch = roll = yaw = 0.0
    gx_dps = gy_dps = gz_dps = 0.0
    ax_mg = ay_mg = az_mg = 0.0

    try:
        while True:
            raw_bytes = ser.read(ser.in_waiting or 1)
            if raw_bytes:
                buf += raw_bytes
                while len(buf) >= FRAME_RAW_SIZE:
                    # 搜索帧头 0xAA 0xDD
                    idx = buf.find(b'\xaa\xdd')
                    if idx == -1:
                        idx = buf.find(b'\xdd\xaa')
                    if idx == -1:
                        buf = buf[-FRAME_RAW_SIZE:]
                        break
                    if idx > 0:
                        buf = buf[idx:]

                    if len(buf) < FRAME_RAW_SIZE:
                        break

                    frame = parse_raw_frame(bytes(buf[:FRAME_RAW_SIZE]))
                    if frame is not None:
                        frame_count += 1
                        # 运行 Madgwick 融合
                        result = fusion.process(
                            frame['accel_raw'], frame['gyro_raw'],
                            int(time.time() * 1000)
                        )
                        ax = result.get('accel_mg', np.zeros(3))
                        if isinstance(ax, np.ndarray) and len(ax) >= 3:
                            ax_mg, ay_mg, az_mg = float(ax[0]), float(ax[1]), float(ax[2])
                        pitch = float(result.get('pitch', 0))
                        roll = float(result.get('roll', 0))
                        yaw = float(result.get('yaw', 0))
                        gyro = result.get('gyro_dps', np.zeros(3))
                        if isinstance(gyro, np.ndarray) and len(gyro) >= 3:
                            gx_dps, gy_dps, gz_dps = float(gyro[0]), float(gyro[1]), float(gyro[2])

                        elapsed = time.time() - t_start
                        writer.writerow([
                            f"{elapsed:.3f}", frame_count,
                            f"{ax_mg:.2f}", f"{ay_mg:.2f}", f"{az_mg:.2f}",
                            f"{pitch:.2f}", f"{roll:.2f}", f"{yaw:.2f}",
                            "0", "0", "0", "0", "0", "0",
                            f"{gx_dps:.2f}", f"{gy_dps:.2f}", f"{gz_dps:.2f}",
                        ])
                        buf = buf[FRAME_RAW_SIZE:]
                    else:
                        error_count += 1
                        buf = buf[2:]

            # 每5秒报告状态
            now = time.time()
            if now - last_report > 5.0:
                elapsed = now - t_start
                fps = frame_count / elapsed if elapsed > 0 else 0
                print(f"  [{elapsed:5.0f}s] 帧数={frame_count}  "
                      f"速率={fps:.0f}fps  校验失败={error_count}  "
                      f"Roll={roll:6.1f}°  Pitch={pitch:6.1f}°")
                last_report = now

            time.sleep(0.001)

    except KeyboardInterrupt:
        print("\n--- 用户中断 ---")
    finally:
        ser.close()
        f.flush()
        f.close()
        elapsed = time.time() - t_start
        print(f"\n录制完成!")
        print(f"  时长: {elapsed:.0f}s")
        print(f"  总帧数: {frame_count}")
        print(f"  平均帧率: {frame_count/elapsed:.0f} fps")
        print(f"  校验失败: {error_count}")
        print(f"  保存到: {csv_path}")
        print(f"\n下一步: python analyze_roll_pitch.py {csv_path}")


if __name__ == '__main__':
    main()
