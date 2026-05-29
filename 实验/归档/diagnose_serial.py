"""
快速诊断：读取串口并显示前几个帧的原始数据
直接双击运行或命令行执行均可
"""
import sys, time
sys.path.insert(0, '../python')
from protocol import parse_raw_frame
import serial

print("连接串口 COM11...")
ser = serial.Serial('COM11', 460800, timeout=0.5)
time.sleep(0.2)
ser.reset_input_buffer()
time.sleep(0.1)
ser.reset_input_buffer()

buf = bytearray()
collected = 0
start = time.time()
while time.time() - start < 3:  # 3秒超时
    chunk = ser.read(4096)
    if chunk:
        buf.extend(chunk)
    while len(buf) >= 20:
        if buf[0] != 0xAA or buf[1] != 0xDD:
            buf.pop(0)
            continue
        r = parse_raw_frame(bytes(buf[:20]))
        if r:
            print(f"#{r['seq']:5d}  accel=({r['accel_raw'][0]:6d},{r['accel_raw'][1]:6d},{r['accel_raw'][2]:6d})  "
                  f"gyro=({r['gyro_raw'][0]:6d},{r['gyro_raw'][1]:6d},{r['gyro_raw'][2]:6d})")
            collected += 1
            if collected >= 10:
                break
        buf = buf[20:]
    if collected >= 10:
        break

ser.close()
print(f"\n收到 {collected} 帧")
if collected > 0:
    print("OK — 串口数据正常")
else:
    print("ERROR — 没有收到任何有效帧")
input("\n按回车退出...")
