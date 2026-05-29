"""
抗干扰恢复实验 — 串口数据捕获
用法: python capture_disturbance.py [COM端口] [输出文件]
"""
import serial
import sys
import time
import os
import select
from datetime import datetime

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM12"
BAUD = 115200
out_dir = os.path.dirname(os.path.abspath(__file__))
out_file = sys.argv[2] if len(sys.argv) > 2 else \
    os.path.join(out_dir, f"disturbance_{datetime.now().strftime('%H%M%S')}.csv")

print(f"=== 抗干扰恢复实验 串口捕获 ===")
print(f"端口: {PORT} @ {BAUD}")
print(f"输出: {out_file}")
print("---")
print("发送 'START' 启动小车, 'STOP' 停止")
print("串口数据实时显示，同时保存到文件")
print("按 Ctrl+C 退出")
print("===")

ser = serial.Serial(PORT, BAUD, timeout=0.1)
time.sleep(0.5)
ser.reset_input_buffer()

f = open(out_file, 'w', encoding='utf-8')
f.write("# 抗干扰恢复实验串口日志\n")
f.write(f"# 时间: {datetime.now().isoformat()}\n")
f.write(f"# 端口: {PORT}\n")
f.flush()

try:
    while True:
        # 读取串口
        while ser.in_waiting:
            try:
                line = ser.readline().decode('utf-8', errors='replace').rstrip('\r\n')
                if line:
                    print(line)
                    f.write(line + '\n')
                    f.flush()
            except Exception as e:
                print(f"[ERR] {e}")

        # 检查键盘输入，发送命令到串口
        if sys.stdin in select.select([sys.stdin], [], [], 0.05)[0]:
            cmd = sys.stdin.readline().strip().upper()
            if cmd:
                if cmd == 'EXIT':
                    break
                print(f">>> {cmd}")
                ser.write((cmd + '\r\n').encode('utf-8'))
                time.sleep(0.1)

except KeyboardInterrupt:
    print("\n--- 用户中断 ---")
finally:
    ser.close()
    f.close()
    print(f"数据已保存到: {out_file}")
