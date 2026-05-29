"""
实验三数据采集器 — 文件触发模式
我给 command.txt 写入命令 → 脚本通过串口发送 → 捕获结果
"""
import serial
import sys
import time
import os
from datetime import datetime

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM12"
BAUD = 115200
CMD_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "command.txt")
RESULTS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)),
    f"exp3_results_{datetime.now().strftime('%H%M%S')}.csv")

results = []
last_mtime = 0

print(f"=== 实验三 数据采集器 ===")
print(f"端口: {PORT} @ {BAUD} baud")
print(f"命令文件: {CMD_FILE}")
print(f"结果保存: {RESULTS_FILE}")
sys.stdout.flush()

ser = serial.Serial(PORT, BAUD, timeout=0.1)
time.sleep(0.5)
ser.reset_input_buffer()
print("--- 串口已打开 ---")
sys.stdout.flush()

# 清空命令文件
with open(CMD_FILE, 'w') as f:
    f.write('')

try:
    while True:
        # 检查命令文件
        try:
            mtime = os.path.getmtime(CMD_FILE)
            if mtime > last_mtime:
                with open(CMD_FILE, 'r') as f:
                    cmd = f.read().strip()
                if cmd:
                    # 清空文件
                    with open(CMD_FILE, 'w') as f:
                        f.write('')
                    last_mtime = os.path.getmtime(CMD_FILE)

                    if cmd.upper() == 'EXIT':
                        print(f"\n[CMD] EXIT — 退出")
                        break

                    print(f"\n[CMD] >>> {cmd}")
                    sys.stdout.flush()
                    ser.write((cmd + '\r\n').encode('utf-8'))
                    time.sleep(0.2)
        except FileNotFoundError:
            pass

        # 读取串口
        while ser.in_waiting:
            try:
                line = ser.readline().decode('utf-8', errors='replace').strip()
                print(line)
                sys.stdout.flush()

                if line.startswith('G,'):
                    parts = line.split(',')
                    if len(parts) >= 3:
                        ts = datetime.now().strftime('%H:%M:%S')
                        results.append((ts,) + tuple(parts))
                        print(f">>> [CAPTURED] {line}")
                        sys.stdout.flush()
            except:
                pass

        time.sleep(0.05)

except KeyboardInterrupt:
    pass
finally:
    ser.close()
    # 保存结果
    if results:
        with open(RESULTS_FILE, 'w', encoding='utf-8') as f:
            f.write("time,gyro_yaw,kalman_yaw\n")
            for r in results:
                f.write(','.join(r) + '\n')
        print(f"\n=== 采集完成，共 {len(results)} 组，已保存到 {RESULTS_FILE} ===")
        for r in results:
            print(f"  {r[0]}  gyro={r[2]}°  kalman={r[3]}°")
    else:
        print("\n无采集数据")
    sys.stdout.flush()
