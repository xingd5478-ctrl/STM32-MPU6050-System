"""
抗干扰恢复实验 — 自动循环 START + 串口记录
每隔 ~10 秒自动发送一次 START 命令
你只需要在每次小车启动后从侧面推一下即可
"""
import serial
import sys
import time
import os
from datetime import datetime

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM12"
BAUD = 115200
NUM_RUNS = 5       # 重复次数
CYCLE_S = 12       # 每次循环间隔(秒)

out_dir = os.path.dirname(os.path.abspath(__file__))
ts = datetime.now().strftime('%Y%m%d_%H%M%S')
out_file = sys.argv[2] if len(sys.argv) > 2 else \
    os.path.join(out_dir, f"disturbance_{ts}.csv")

param_set = "1"
if len(sys.argv) > 3:
    param_set = sys.argv[3]

print(f"=== 抗干扰恢复实验 自动循环 ({NUM_RUNS}次) ===")
print(f"端口: {PORT} @ {BAUD}")
print(f"PARAM_SET = {param_set}")
print(f"输出: {out_file}")
print(f"---")
print(f"脚本会自动发送 START 命令，共 {NUM_RUNS} 次，每次间隔 {CYCLE_S} 秒")
print(f"小车启动直线行驶后(4秒窗口)，你从侧面推一下即可")
print(f"按 Ctrl+C 提前退出")
print(f"===")

ser = serial.Serial(PORT, BAUD, timeout=0.1)
time.sleep(0.5)
ser.reset_input_buffer()

f = open(out_file, 'w', encoding='utf-8')
f.write(f"# 抗干扰恢复实验 — PARAM_SET={param_set}\n")
f.write(f"# 开始时间: {datetime.now().isoformat()}\n")
f.write(f"# 格式: elapsed_sec,type,time_ms,current_yaw,kalman_yaw,acc_angle,gyro_dps,Q,acc_var,...\n\n")
f.flush()

start = time.time()

def send_cmd(cmd):
    ser.write((cmd + '\r\n').encode('utf-8'))
    elapsed = time.time() - start
    print(f"[{elapsed:6.1f}s] >>> {cmd}")
    f.write(f"{elapsed:.3f},>>> {cmd}\n")
    f.flush()

try:
    total_t = CYCLE_S * NUM_RUNS + 5
    next_start = 0.0
    run_count = 0

    while time.time() - start < total_t:
        now = time.time()
        elapsed = now - start

        # 定时发送 START
        if run_count < NUM_RUNS and elapsed >= next_start:
            send_cmd("START")
            run_count += 1
            next_start = elapsed + CYCLE_S
            print(f"--- 第 {run_count}/{NUM_RUNS} 次 ---")

        # 读取串口
        while ser.in_waiting:
            try:
                line = ser.readline().decode('utf-8', errors='replace').rstrip('\r\n')
                if line:
                    print(f"[{elapsed:6.1f}s] {line}")
                    f.write(f"{elapsed:.3f},{line}\n")
                    f.flush()
            except Exception as e:
                print(f"[ERR] {e}")
        time.sleep(0.01)

except KeyboardInterrupt:
    print("\n--- 用户中断 ---")
finally:
    ser.close()
    f.close()
    elapsed = time.time() - start
    print(f"\n=== 完成 ===")
    print(f"记录时长: {elapsed:.0f}秒")
    print(f"保存到: {out_file}")
