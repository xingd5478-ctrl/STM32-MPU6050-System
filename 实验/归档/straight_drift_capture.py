"""
直线行走偏移实验 — 数据采集脚本
用法:
  python straight_drift_capture.py COM12 --param 3 --runs 8
  python straight_drift_capture.py COM12 --param 1 --runs 5 -o data/drift/
"""
import serial, sys, time, os, argparse
from datetime import datetime

parser = argparse.ArgumentParser(description="直线行走偏移实验数据采集")
parser.add_argument("port", nargs="?", default="COM12", help="串口号 (默认COM12)")
parser.add_argument("--param", type=int, required=True, choices=[1, 2, 3, 4],
                    help="PARAM_SET (1-4)")
parser.add_argument("--runs", type=int, default=8, help="重复次数 (默认8)")
parser.add_argument("--output", "-o", default=None, help="输出目录 (默认当前目录)")
parser.add_argument("--cycle", type=int, default=8,
                    help="每次实验间隔秒数 (默认8, 快速模式跑完~4s + 间隙)")
parser.add_argument("--baud", type=int, default=115200)

args = parser.parse_args()

out_dir = args.output or os.path.dirname(os.path.abspath(__file__))
os.makedirs(out_dir, exist_ok=True)

ts = datetime.now().strftime("%Y%m%d_%H%M%S")
out_file = os.path.join(out_dir, f"straight_drift_PARAM{args.param}_{args.runs}runs_{ts}.csv")

print(f"=== 直线行走偏移实验 ===")
print(f"PARAM_SET = {args.param}, 重复 {args.runs} 次")
print(f"输出: {out_file}")
print(f"端口: {args.port} @ {args.baud}")
print(f"间隔: {args.cycle}s (小车约4s跑完1.5m)")
print("按 Ctrl+C 提前退出\n")

ser = serial.Serial(args.port, args.baud, timeout=0.1)
time.sleep(0.5)
ser.reset_input_buffer()

f = open(out_file, "w", encoding="utf-8")
f.write(f"# 实验类型: straight_drift\n")
f.write(f"# PARAM_SET: {args.param}\n")
f.write(f"# 重复次数: {args.runs}\n")
f.write(f"# 开始时间: {datetime.now().isoformat()}\n")
f.write(f"# 格式: elapsed_sec,run,raw_line\n\n")
f.flush()

t_start = time.time()
run_count = 0
next_cmd_time = 0.0
current_run = 0

def send_start():
    global run_count, next_cmd_time, current_run
    ser.write(b"START\r\n")
    elapsed = time.time() - t_start
    tag = ">>> START"
    print(f"[{elapsed:6.1f}s] {tag}  (第 {run_count + 1}/{args.runs} 次)")
    f.write(f"{elapsed:.3f},{run_count + 1},{tag}\n")
    f.flush()
    current_run = run_count + 1
    run_count += 1
    next_cmd_time = elapsed + args.cycle

try:
    while run_count < args.runs or (run_count > 0 and time.time() - t_start < next_cmd_time):
        now = time.time()
        elapsed = now - t_start

        # 定时发送 START
        if run_count < args.runs and elapsed >= next_cmd_time:
            send_start()

        # 读取串口
        while ser.in_waiting:
            try:
                line = ser.readline().decode("utf-8", errors="replace").rstrip("\r\n")
                if not line:
                    continue
                elapsed = time.time() - t_start
                # 打印日志行到控制台
                if any(tag in line for tag in ["[LOG]", "[PID]", "[ERR]", "[REC]", "[CMD]"]):
                    print(f"[{elapsed:6.1f}s] {line}")
                f.write(f"{elapsed:.3f},{current_run},{line}\n")
                f.flush()
            except Exception as e:
                print(f"[ERR] {e}")

        time.sleep(0.005)

    # 等待最后的 run 完成
    print("\n等待最后的 run 完成...")
    wait_until = time.time() + 7.0
    while time.time() < wait_until:
        while ser.in_waiting:
            try:
                line = ser.readline().decode("utf-8", errors="replace").rstrip("\r\n")
                if not line:
                    continue
                elapsed = time.time() - t_start
                if any(tag in line for tag in ["[LOG]", "[PID]", "[ERR]"]):
                    print(f"[{elapsed:6.1f}s] {line}")
                f.write(f"{elapsed:.3f},{current_run},{line}\n")
                f.flush()
            except Exception:
                pass
        time.sleep(0.01)

except KeyboardInterrupt:
    print("\n--- 用户中断 ---")
finally:
    ser.write(b"STOP\r\n")
    time.sleep(0.2)
    ser.close()
    f.close()
    elapsed = time.time() - t_start
    print(f"\n=== 完成 ===")
    print(f"完成 {run_count}/{args.runs} 次")
    print(f"记录时长: {elapsed:.0f}s")
    print(f"保存到: {out_file}")
