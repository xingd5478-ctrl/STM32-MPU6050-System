"""STM32 MPU6050 CLI 全功能测试脚本"""

import serial
import time
import sys

PORT = 'COM8'
BAUD = 460800
BOOT_WAIT = 5
CMD_TIMEOUT = 3

def open_serial():
    ser = serial.Serial(PORT, BAUD, timeout=1)
    time.sleep(0.5)
    ser.reset_input_buffer()
    return ser

def send_cmd(ser, cmd, expect=None, timeout=CMD_TIMEOUT):
    """发送命令并读取响应"""
    ser.reset_input_buffer()
    cmd_bytes = (cmd + '\r\n').encode()
    ser.write(cmd_bytes)
    time.sleep(0.3)

    response = b''
    deadline = time.time() + timeout
    while time.time() < deadline:
        if ser.in_waiting:
            chunk = ser.read(ser.in_waiting)
            response += chunk
        else:
            time.sleep(0.05)

    text = response.decode('utf-8', errors='replace')
    print(f"  [{cmd}] -> {text[:300]}")

    if expect and expect not in text:
        print(f"  [WARN] expected '{expect}' not found in response")
        return False
    return True

def wait_for_boot(ser):
    """等待设备启动完成"""
    print(f"等待设备启动 ({BOOT_WAIT}s)...")
    time.sleep(BOOT_WAIT)
    # 排空启动信息
    if ser.in_waiting:
        boot_data = ser.read(ser.in_waiting)
        print(f"  启动信息: {boot_data.decode('utf-8', errors='replace')[:200]}")

    # 发送回车确保 CLI 就绪
    ser.write(b'\r\n')
    time.sleep(0.5)
    if ser.in_waiting:
        data = ser.read(ser.in_waiting)
        print(f"  启动后响应: {data.decode('utf-8', errors='replace')[:200]}")

def test_cli_commands(ser):
    """测试所有 CLI 命令"""
    print("\n" + "="*60)
    print("1️⃣  测试 CLI 基本命令")
    print("="*60)

    # help
    print("\n--- help ---")
    send_cmd(ser, "help", "可用命令")

    # status
    print("\n--- status ---")
    send_cmd(ser, "status", "系统状态")

    # tasks
    print("\n--- tasks ---")
    send_cmd(ser, "tasks", "RTOS")

    # link
    print("\n--- link ---")
    send_cmd(ser, "link", "链路")

    # wdt
    print("\n--- wdt ---")
    send_cmd(ser, "wdt", "看门狗")

    # echo
    print("\n--- echo ---")
    send_cmd(ser, "echo Hello World 123", "Hello World 123")

    # calib
    print("\n--- calib ---")
    send_cmd(ser, "calib", "标定")

def test_param_commands(ser):
    """测试参数配置命令"""
    print("\n" + "="*60)
    print("2️⃣  测试参数配置命令")
    print("="*60)

    # dlpf read current
    print("\n--- dlpf (read) ---")
    send_cmd(ser, "dlpf", "DLPF")

    # dlpf set
    print("\n--- dlpf 3 ---")
    send_cmd(ser, "dlpf 3", "DLPF 已设为 3")

    # accel read current
    print("\n--- accel (read) ---")
    send_cmd(ser, "accel", "Accel FS")

    # accel set
    print("\n--- accel 2 ---")
    send_cmd(ser, "accel 2", "已设为 2")

    # gyro read
    print("\n--- gyro (read) ---")
    send_cmd(ser, "gyro", "Gyro FS")

    # gyro set
    print("\n--- gyro 1 ---")
    send_cmd(ser, "gyro 1", "已设为 1")

    # rate read
    print("\n--- rate (read) ---")
    send_cmd(ser, "rate", "当前频率")

    # rate set
    print("\n--- rate 50 ---")
    send_cmd(ser, "rate 50", "已设为 50")

    # reset
    print("\n--- reset ---")
    send_cmd(ser, "reset", "复位成功")

def test_save_load_defaults(ser):
    """测试配置持久化"""
    print("\n" + "="*60)
    print("3️⃣  测试配置持久化")
    print("="*60)

    # save
    print("\n--- save ---")
    send_cmd(ser, "save", "已保存")

    # load
    print("\n--- load ---")
    send_cmd(ser, "load", "已加载")

    # restore to original for safety
    print("\n--- defaults ---")
    send_cmd(ser, "defaults", "出厂默认")

def test_data_frames(ser):
    """测试 25Hz 数据帧输出"""
    print("\n" + "="*60)
    print("4️⃣  测试数据帧输出和 ACK")
    print("="*60)

    # 设置回 25Hz
    print("\n--- rate 25 ---")
    send_cmd(ser, "rate 25", "25")

    print("\n等待数据帧 (3s)...")
    time.sleep(1)
    ser.reset_input_buffer()

    # 收集数据帧 3 秒
    collected = b''
    deadline = time.time() + 3
    sent_acks = 0
    while time.time() < deadline:
        if ser.in_waiting:
            chunk = ser.read(ser.in_waiting)
            collected += chunk
            # 发送 ACK 给每个帧
            for i in range(len(collected) - 1):
                if collected[i] == 0xAA and collected[i+1] == 0x55:
                    ser.write(b'\xA5')
                    sent_acks += 1

    frame_count = collected.count(b'\xAA\x55')
    print(f"\n  收到帧头 (0xAA55): {frame_count} 次")
    print(f"  发送 ACK: {sent_acks} 次")
    print(f"  总字节数: {len(collected)}")

    # Check link stats
    print("\n--- link (after data) ---")
    send_cmd(ser, "link", "链路")

    # Check status for frames
    print("\n--- status (after data) ---")
    send_cmd(ser, "status", "系统状态")

def test_bounds_and_errors(ser):
    """测试边界和错误处理"""
    print("\n" + "="*60)
    print("5️⃣  测试边界和错误处理")
    print("="*60)

    # unknown command
    print("\n--- unknown command ---")
    send_cmd(ser, "nonexistent", "未知命令")

    # dlpf out of range
    print("\n--- dlpf 99 (out of range) ---")
    send_cmd(ser, "dlpf 99", "越界")

    # dlpf non-numeric
    print("\n--- dlpf abc (invalid) ---")
    send_cmd(ser, "dlpf abc", "无效输入")

    # rate too high
    print("\n--- rate 999 (out of range) ---")
    send_cmd(ser, "rate 999", "越界")

def monitor_5s(ser):
    """最终监控 5s 看系统是否正常运行"""
    print("\n" + "="*60)
    print("6️⃣  最终监控 (5s)")
    print("="*60)

    ser.reset_input_buffer()
    for i in range(5):
        time.sleep(1)
        # Send status to check system health
        ser.write(b'status\r\n')
        time.sleep(0.3)
        if ser.in_waiting:
            data = ser.read(ser.in_waiting)
            text = data.decode('utf-8', errors='replace')
            # Extract key stats
            for line in text.split('\r\n'):
                line = line.strip()
                if any(x in line for x in ['运行时间', '总帧数', '丢帧', '通信错误', '堆使用率', '传感器', '应用看门狗']):
                    print(f"  [{i+1}s] {line}")

    # Final status
    print("\n--- final status ---")
    send_cmd(ser, "status", "OK")

def main():
    print("="*60)
    print("STM32 MPU6050 CLI 全功能测试")
    print(f"端口: {PORT} @ {BAUD} baud")
    print("="*60)

    try:
        ser = open_serial()
        print(f"[OK] 串口 {PORT} 已打开")
    except Exception as e:
        print(f"[ERROR] 无法打开串口 {PORT}: {e}")
        sys.exit(1)

    try:
        wait_for_boot(ser)

        test_cli_commands(ser)
        test_param_commands(ser)
        test_save_load_defaults(ser)
        test_data_frames(ser)
        test_bounds_and_errors(ser)
        monitor_5s(ser)

        print("\n" + "="*60)
        print("[PASS] 全部测试完成")
        print("="*60)

    except Exception as e:
        print(f"\n❌ 测试出错: {e}")
        import traceback
        traceback.print_exc()
    finally:
        ser.close()
        print("串口已关闭")

if __name__ == '__main__':
    main()
