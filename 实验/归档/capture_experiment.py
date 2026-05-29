"""
统一实验数据采集脚本
支持: 直线行走 / 90°转弯 / 抗干扰恢复
用法:
  python capture_experiment.py straight COM12 --param 1 --runs 8
  python capture_experiment.py turn COM12 --param 2 --target 90 --runs 10
  python capture_experiment.py disturb COM12 --param 3 --runs 10
"""
import serial, sys, time, os, argparse
from datetime import datetime

# ========== 命令行解析 ==========
parser = argparse.ArgumentParser(description="移动机器人实验数据采集")
parser.add_argument("mode", choices=["straight", "turn", "disturb"],
                    help="实验类型: straight=直线行走, turn=转弯, disturb=抗干扰")
parser.add_argument("port", nargs="?", default="COM12", help="串口号 (默认COM12)")
parser.add_argument("--param", type=int, required=True, choices=[1, 2, 3, 4],
                    help="PARAM_SET (1-4)")
parser.add_argument("--runs", type=int, default=5, help="重复次数 (默认5)")
parser.add_argument("--target", type=float, default=90.0,
                    help="转弯目标角度 (默认90°)")
parser.add_argument("--output", "-o", default=None,
                    help="输出目录 (默认当前目录)")
parser.add_argument("--cycle", type=int, default=12,
                    help="每次实验循环间隔秒数 (默认12)")
parser.add_argument("--baud", type=int, default=115200)

args = parser.parse_args()

# ========== 初始化 ==========
out_dir = args.output or os.path.dirname(os.path.abspath(__file__))
os.makedirs(out_dir, exist_ok=True)

ts = datetime.now().strftime("%Y%m%d_%H%M%S")
mode_prefix = {"straight": "straight", "turn": "turn", "disturb": "disturb"}
prefix = mode_prefix[args.mode]
out_file = os.path.join(out_dir, f"{prefix}_PARAM{args.param}_{args.runs}runs_{ts}.csv")

print(f"=== {args.mode} 实验 ===")
print(f"PARAM_SET = {args.param}, 重复 {args.runs} 次")
print(f"输出: {out_file}")
print(f"端口: {args.port} @ {args.baud}")
if args.mode == "turn":
    print(f"转弯目标: {args.target}°")
print("---")

# ========== 串口连接 ==========
ser = serial.Serial(args.port, args.baud, timeout=0.1)
time.sleep(0.5)
ser.reset_input_buffer()

# ========== CSV 文件头 ==========
f = open(out_file, "w", encoding="utf-8")
f.write(f"# 实验类型: {args.mode}\n")
f.write(f"# PARAM_SET: {args.param}\n")
f.write(f"# 重复次数: {args.runs}\n")
f.write(f"# 开始时间: {datetime.now().isoformat()}\n")
f.write(f"# 格式: elapsed_sec,raw_line\n\n")
f.flush()

t_start = time.time()
run_count = 0
next_cmd_time = 0.0
cmd_pending = False

def send_cmd(cmd):
    """发送命令到小车，同时记录到CSV"""
    global cmd_pending
    ser.write((cmd + "\r\n").encode("utf-8"))
    elapsed = time.time() - t_start
    tag = ">>> " + cmd
    print(f"[{elapsed:6.1f}s] {tag}")
    f.write(f"{elapsed:.3f},{tag}\n")
    f.flush()
    if cmd == "START":
        cmd_pending = False

# ========== 按模式配置 ==========
if args.mode == "straight":
    # 直线行走: 发送 START, 小车自动行驶直到停车
    total_time = args.cycle * args.runs + 10
    cmd_interval = args.cycle
elif args.mode == "disturb":
    # 抗干扰: 先 START, 行驶中推一下, 等待恢复, 再 STOP
    total_time = args.cycle * args.runs + 10
    cmd_interval = args.cycle
elif args.mode == "turn":
    # 转弯: 发送 T<angle>, 手动记录真值
    total_time = args.cycle * args.runs + 10
    cmd_interval = args.cycle

print(f"预计总时长: {total_time:.0f}秒")
print(f"循环间隔: {cmd_interval}秒")
if args.mode == "disturb":
    print("每次START后，等小车行驶1-2秒，从侧面推一下")
if args.mode == "turn":
    print("每次转弯完成后，目视对齐并记录真值")
print("按 Ctrl+C 提前退出\n")

# ========== 主循环 ==========
try:
    while time.time() - t_start < total_time:
        now = time.time()
        elapsed = now - t_start

        # 定时发送命令
        if run_count < args.runs and elapsed >= next_cmd_time and not cmd_pending:
            if args.mode == "turn":
                send_cmd(f"T{args.target:.0f}")
            else:
                send_cmd("START")
                if args.mode == "straight":
                    # 直线行驶后自动STOP (由固件超时处理)
                    pass
            run_count += 1
            next_cmd_time = elapsed + cmd_interval
            if not cmd_pending:
                print(f"--- 第 {run_count}/{args.runs} 次 ---")

        # 读取串口
        while ser.in_waiting:
            try:
                line = ser.readline().decode("utf-8", errors="replace").rstrip("\r\n")
                if line:
                    elapsed = time.time() - t_start
                    if "[LOG]" in line or "[PID]" in line or "[ERR]" in line:
                        print(f"[{elapsed:6.1f}s] {line}")
                    f.write(f"{elapsed:.3f},{line}\n")
                    f.flush()
            except Exception as e:
                print(f"[ERR] {e}")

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
    print(f"记录时长: {elapsed:.0f}秒")
    print(f"保存到: {out_file}")
