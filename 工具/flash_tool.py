#!/usr/bin/env python3
"""
MPU6050 Bootloader Flash Tool

Usage:
    python flash_tool.py <firmware.bin> [COM port]

Example:
    python flash_tool.py ../build_app/stm32mpu6050.bin COM3
    python flash_tool.py ../build_app/stm32mpu6050.bin /dev/ttyUSB0
"""

import sys
import struct
import time
import binascii

try:
    import serial
except ImportError:
    print("ERROR: pyserial not installed. Run: pip install pyserial")
    sys.exit(1)

# Protocol constants
PKT_CONNECT  = 0x43  # 'C'
PKT_READY    = 0x52  # 'R'
PKT_START    = 0x53  # 'S'
PKT_ACK      = 0x41  # 'A'
PKT_NAK      = 0x4E  # 'N'
PKT_DONE     = 0x44  # 'D'
PKT_SUCCESS  = 0x4F  # 'O'
PKT_FAIL     = 0x46  # 'F'

DATA_SIZE    = 256
BAUDRATE     = 115200
TIMEOUT      = 10   # seconds


def crc16(data: bytes) -> int:
    """CRC16-CCITT (同固件实现)"""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            if crc & 0x8000:
                crc = (crc << 1) ^ 0x1021
            else:
                crc <<= 1
        crc &= 0xFFFF
    return crc


def read_byte(port: serial.Serial, timeout_s: float = TIMEOUT) -> int:
    """读取一个字节, 超时返回 -1"""
    data = port.read(1)
    if len(data) == 0:
        return -1
    return data[0]


def wait_for(port: serial.Serial, expected: int, desc: str = "") -> bool:
    """等待特定字节"""
    timeout_end = time.time() + TIMEOUT
    while time.time() < timeout_end:
        b = read_byte(port)
        if b == expected:
            return True
        if b == PKT_NAK:
            print(f"  [NAK] {desc}")
            return False
        if b == PKT_FAIL:
            print(f"  [FAIL] {desc}")
            return False
    print(f"  [TIMEOUT] waiting for {desc} (expected 0x{expected:02X})")
    return False


def flash_firmware(port_name: str, firmware_path: str, baud: int = BAUDRATE):
    """烧录固件"""
    # 读取固件
    with open(firmware_path, "rb") as f:
        firmware = f.read()

    fw_size = len(firmware)
    fw_crc = crc16(firmware)

    print(f"Firmware: {firmware_path}")
    print(f"  Size: {fw_size} bytes ({fw_size / 1024:.1f} KB)")
    print(f"  CRC:  0x{fw_crc:04X}")
    print(f"  Port: {port_name} @ {baud} baud")
    print()

    # 打开串口
    port = serial.Serial(port_name, baud, timeout=2)
    port.flushInput()
    port.flushOutput()

    print("Connecting to bootloader...")
    # 发送连接请求
    for attempt in range(8):
        port.write(bytes([PKT_CONNECT]))
        time.sleep(0.05)
        b = read_byte(port, 0.3)
        if b == PKT_READY:
            print("  Connected!")
            break
    else:
        print("  FAILED: No response from bootloader")
        port.close()
        return 1

    # 发送开始命令
    print("Sending firmware info...")
    hdr = struct.pack("<IH", fw_size, fw_crc)
    port.write(bytes([PKT_START]) + hdr)

    if not wait_for(port, PKT_ACK, "size/CRC ACK"):
        port.close()
        return 1
    print("  Size accepted.")

    if not wait_for(port, PKT_ACK, "erase complete"):
        port.close()
        return 1
    print("  Flash erased.")

    # 发送数据
    print(f"Sending firmware ({fw_size} bytes in chunks of {DATA_SIZE})...")
    sent = 0
    pkt_count = 0
    start_time = time.time()

    while sent < fw_size:
        chunk = firmware[sent:sent + DATA_SIZE]
        port.write(chunk)
        sent += len(chunk)
        pkt_count += 1

        # 每 16 包 (4KB) 等待 ACK
        if pkt_count % 16 == 0:
            if not wait_for(port, PKT_ACK, f"data @ {sent}/{fw_size}"):
                print(f"  FAILED at byte {sent}")
                port.close()
                return 1
            elapsed = time.time() - start_time
            speed = sent / elapsed / 1024 if elapsed > 0 else 0
            progress = sent * 100 / fw_size
            print(f"  Progress: {progress:.0f}% ({sent}/{fw_size} bytes, {speed:.0f} KB/s)")

    # 发送完成信号
    print("  All data sent. Waiting for verification...")

    # 等待最终 ACK (CRC 开始前)
    port.write(bytes([PKT_DONE]))

    result = read_byte(port, 5)
    if result == PKT_SUCCESS:
        print("\n=== UPDATE SUCCESSFUL! ===")
        print("Firmware flashed and verified.")
        port.close()
        return 0
    elif result == PKT_FAIL:
        print("\n=== UPDATE FAILED: CRC mismatch or flash error ===")
        port.close()
        return 1
    else:
        print(f"\n=== UNKNOWN RESPONSE: 0x{result:02X} ===")
        port.close()
        return 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    fw_path = sys.argv[1]
    port_name = sys.argv[2] if len(sys.argv) > 2 else "COM3"

    sys.exit(flash_firmware(port_name, fw_path))
