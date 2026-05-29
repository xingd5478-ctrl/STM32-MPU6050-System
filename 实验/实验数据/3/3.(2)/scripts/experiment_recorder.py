"""
实验三数据采集器 — 手动转弯 + 编码器离线计算真实转角
自动捕获 REC 输出并保存到 CSV 文件

使用: python experiment_recorder.py [COM端口]
默认: COM12
"""
import serial
import sys
import time
import threading
from datetime import datetime

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM12"
BAUD = 115200
RESULTS_FILE = f"exp3_results_{datetime.now().strftime('%H%M%S')}.csv"

results = []
running = True

def read_thread(ser):
    global running
    buf = ""
    while running:
        try:
            if ser.in_waiting:
                ch = ser.read(1).decode('utf-8', errors='replace')
                buf += ch
                print(ch, end='', flush=True)
                # 检查是否收到 REC 的 CSV 行
                if ch == '\n':
                    line = buf.strip()
                    if line.startswith('K,'):
                        parts = line.split(',')
                        if len(parts) >= 4:
                            ts = datetime.now().strftime('%H:%M:%S')
                            print(f"\n>>> [CAPTURED] {line}  at {ts}")
                            results.append((ts,) + tuple(parts))
                    buf = ""
            else:
                time.sleep(0.005)
        except serial.SerialException:
            break
        except Exception as e:
            print(f"\n[ERR] {e}")
            buf = ""

def main():
    global running
    print(f"=== 实验三 数据采集器 ===")
    print(f"端口: {PORT} @ {BAUD} baud")
    print(f"结果保存: {RESULTS_FILE}")
    print(f"\n发送 Enter 执行命令, 'q' 退出\n")

    ser = serial.Serial(PORT, BAUD, timeout=0.1)
    time.sleep(0.5)
    ser.reset_input_buffer()

    t = threading.Thread(target=read_thread, args=(ser,), daemon=True)
    t.start()

    time.sleep(1)
    print("\n--- 准备就绪 ---")
    print("操作流程:")
    print("  1. 在此窗口输入 ZERO + Enter → 复位零位")
    print("  2. 手动转小车到目标角度 (~90°)")
    print("  3. 输入 REC + Enter → 记录 KALMAN, ENC, DIFF")
    print("  4. 重复步骤 1-3 采集多组数据")
    print("  5. 输入 q + Enter 退出\n")

    try:
        while running:
            cmd = input(">>> ").strip().upper()
            if cmd == 'Q':
                running = False
                break
            if cmd:
                ser.write((cmd + '\r\n').encode('utf-8'))
                time.sleep(0.1)
    except (KeyboardInterrupt, EOFError):
        running = False
    finally:
        ser.close()
        save_results()

def save_results():
    if not results:
        print("\n无采集数据")
        return
    with open(RESULTS_FILE, 'w', encoding='utf-8') as f:
        f.write("time,kalman_yaw,encoder_yaw,diff\n")
        for ts, k_prefix, kalman, enc, diff in results:
            f.write(f"{ts},{kalman},{enc},{diff}\n")
    print(f"\n=== 采集完成 ===")
    print(f"共 {len(results)} 组数据，已保存到 {RESULTS_FILE}")
    print("\n=== 数据汇总 ===")
    for ts, k_prefix, kalman, enc, diff in results:
        print(f"  {ts}  kalman={kalman}°  enc={enc}°  diff={diff}°")

if __name__ == '__main__':
    main()
