#!/usr/bin/env python3
"""
串口采集脚本 — 录制 MCU 100Hz yaw 数据并保存为 CSV

用法:
  python capture_yaw.py COM3           # 默认 115200, 保存到 auto_named.csv
  python capture_yaw.py COM3 -b 115200 -o experiment1.csv
  python capture_yaw.py COM3 -t 30     # 采集 30 秒后自动停止

输出 CSV 格式:
  K组(1/2/3):  K,time_ms,yaw_deg,acc_angle_deg,gyro_dps,Q_value,acc_var
  D组(4):      D,time_ms,yaw_deg,gyro_dps,acc_angle_deg
"""

import sys
import time
import argparse
import serial
import serial.tools.list_ports


def list_ports():
    ports = serial.tools.list_ports.comports()
    for p in ports:
        print(f"  {p.device} — {p.description}")


def main():
    parser = argparse.ArgumentParser(description="采集 MCU yaw 串口数据")
    parser.add_argument("port", nargs="?", help="串口号, 如 COM3")
    parser.add_argument("-b", "--baud", type=int, default=115200, help="波特率 (默认 115200)")
    parser.add_argument("-o", "--output", help="输出 CSV 文件路径")
    parser.add_argument("-t", "--time", type=int, default=0, help="采集时长(秒), 默认持续到 Ctrl+C")
    parser.add_argument("--list", action="store_true", help="列出可用串口")
    args = parser.parse_args()

    if args.list:
        list_ports()
        return

    if not args.port:
        print("请指定串口号, 或用 --list 查看可用串口")
        sys.exit(1)

    # 输出文件
    out_path = args.output or f"yaw_capture_{int(time.time())}.csv"
    header = "# group,time_ms,yaw,acc_angle,gyro_dps,Q,acc_var\n"

    # 打开串口
    ser = serial.Serial(args.port, args.baud, timeout=0.1)
    print(f"已连接 {args.port} @ {args.baud}")
    print(f"保存到 {out_path}")
    print("按 Ctrl+C 停止...")

    start_time = time.time()
    line_count = 0

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header)
        try:
            while True:
                # 检查超时
                if args.time > 0 and (time.time() - start_time) > args.time:
                    print(f"\n采集结束: 到达 {args.time}s")
                    break

                raw = ser.readline()
                try:
                    line = raw.decode("utf-8").strip()
                except UnicodeDecodeError:
                    continue

                if not line:
                    continue

                # 只保留 K 和 D 前缀的数据行
                if line.startswith("K,") or line.startswith("D,"):
                    f.write(line + "\n")
                    line_count += 1
                    if line_count % 1000 == 0:
                        print(f"  已采集 {line_count} 行...")

        except KeyboardInterrupt:
            print("\n用户中断")
        finally:
            elapsed = time.time() - start_time
            rate = line_count / elapsed if elapsed > 0 else 0
            print(f"共采集 {line_count} 行, {elapsed:.1f}s, 平均 {rate:.0f} Hz")
            ser.close()


if __name__ == "__main__":
    main()
