"""
90°转弯实验 — 自动采集脚本
每次发送 T90，记录转弯结果，重复 N 次
"""
import serial, sys, time, os
from datetime import datetime

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM12"
PARAM = sys.argv[2] if len(sys.argv) > 2 else "3"
RUNS = int(sys.argv[3]) if len(sys.argv) > 3 else 10

out_dir = os.path.dirname(os.path.abspath(__file__))
ts = datetime.now().strftime("%Y%m%d_%H%M%S")
out_file = os.path.join(out_dir, f"turn_PARAM{PARAM}_{RUNS}runs_{ts}.csv")

print(f"=== 90°转弯实验 PARAM_SET={PARAM} x {RUNS}次 ===")
print(f"输出: {out_file}")
print(f"每次转弯完成后，记录目视真值(90°)")
print("---")

ser = serial.Serial(PORT, 115200, timeout=0.1)
time.sleep(0.5)
ser.reset_input_buffer()

f = open(out_file, "w", encoding="utf-8")
f.write(f"# 90°转弯实验 PARAM_SET={PARAM}\n")
f.write(f"# 开始: {datetime.now().isoformat()}\n")
f.write(f"# run,gyro_yaw,kalman_yaw,enc_yaw,visual_true,error\n\n")
f.flush()

results = []

for run in range(1, RUNS + 1):
    input(f"\n>>> 第{run}/{RUNS}次: 对齐0°线后按回车发送T90...")

    # 发送 STOP + START 确保状态重置
    ser.write(b"STOP\r\n")
    time.sleep(0.3)
    ser.reset_input_buffer()

    # 先 ZERO 归零
    ser.write(b"ZERO\r\n")
    time.sleep(0.3)
    ser.reset_input_buffer()

    # 发送 T90
    ser.write(b"T90\r\n")
    print(f"  已发送 T90, 等待转弯完成...")

    # 等待转弯完成 (约3-5秒)
    gyro_yaw = kalman_yaw = enc_yaw = 0.0
    timeout = time.time() + 10
    while time.time() < timeout:
        line = ser.readline().decode("utf-8", errors="replace").strip()
        if "[LOG] Turn complete" in line:
            # 格式: [LOG] Turn complete (gyro=90.2, kalman=..., enc=...)
            import re
            m = re.search(r"gyro=([-\d.]+).*kalman=([-\d.]+).*enc=([-\d.]+)", line)
            if m:
                gyro_yaw = float(m.group(1))
                kalman_yaw = float(m.group(2))
                enc_yaw = float(m.group(3))
            print(f"  {line}")
            break
        elif line and ("[LOG]" in line or "[ERR]" in line or "[PID]" in line):
            print(f"  {line}")

    # 手动输入目视真值
    visual = input(f"  目视真值 (°): (默认90) ").strip()
    if not visual:
        visual = 90.0
    else:
        visual = float(visual)

    error = gyro_yaw - visual
    results.append((run, gyro_yaw, kalman_yaw, enc_yaw, visual, error))
    f.write(f"{run},{gyro_yaw:.2f},{kalman_yaw:.2f},{enc_yaw:.2f},{visual:.1f},{error:.2f}\n")
    f.flush()
    print(f"  gyro={gyro_yaw:.2f}°  kalman={kalman_yaw:.2f}°  真值={visual:.1f}°  误差={error:.2f}°")

# 汇总
print(f"\n=== PARAM_SET={PARAM} 汇总 ===")
errors = [r[5] for r in results]
print(f"  次数: {len(results)}")
print(f"  误差均值: {sum(errors)/len(errors):.2f}°")
print(f"  误差范围: {min(errors):.2f} ~ {max(errors):.2f}°")
for r in results:
    print(f"  {r[0]:2d}: gyro={r[1]:7.2f}  kalman={r[2]:7.2f}  enc={r[3]:7.2f}  true={r[4]:.0f}  err={r[5]:+.2f}")

f.write(f"\n# 误差均值: {sum(errors)/len(errors):.2f}°\n")
f.write(f"# 误差范围: {min(errors):.2f} ~ {max(errors):.2f}°\n")
f.close()
ser.close()
print(f"\n保存: {out_file}")
