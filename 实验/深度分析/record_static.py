#!/usr/bin/env python3
"""
Record 30 minutes of static MPU6050 data for Allan variance analysis.

Usage:
    python record_static.py COM16 unit_1_static.csv
    python record_static.py COM16 unit_2_static.csv
    python record_static.py COM16 unit_3_static.csv

This script:
  1. Connects to the STM32 at 460800 baud
  2. Parses 0xBADD telemetry frames (32 bytes)
  3. Extracts raw 6-axis sensor data
  4. Saves as CSV for Allan variance analysis
  5. Shows progress bar and periodic stats
"""

import serial, time, struct, sys, os

FRAME_MAGIC = 0xBADD
FRAME_SIZE = 32
CRC_LEN = 30  # CRC over bytes 0-29

def crc16(data):
    crc = 0xFFFF
    for b in data:
        crc ^= (b << 8) & 0xFFFF
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc & 0xFFFF

def record(port_name, output_file, duration_min=30):
    print(f"Recording {duration_min} minutes to {output_file}")

    ser = serial.Serial(port_name, 460800, timeout=2)
    ser.reset_input_buffer()

    f = open(output_file, 'w', encoding='utf-8')
    f.write("time_ms,ax_raw,ay_raw,az_raw,gx_raw,gy_raw,gz_raw\n")

    t0 = time.time()
    duration_s = duration_min * 60
    frame_count = 0
    buf = bytearray()
    last_report = t0
    last_frames = 0

    print(f"\n  Recording... (will run for {duration_min} min)")
    print(f"  Keep sensor STATIONARY on a flat surface!")
    print()

    while time.time() - t0 < duration_s:
        if ser.in_waiting:
            buf.extend(ser.read(ser.in_waiting))

        # Parse frames
        while len(buf) >= FRAME_SIZE:
            if buf[0] == 0xBA and buf[1] == 0xDD:
                frame = bytes(buf[:FRAME_SIZE])
                if crc16(frame[:CRC_LEN]) == struct.unpack('<H', frame[CRC_LEN:FRAME_SIZE])[0]:
                    # Extract raw sensor data
                    ax = struct.unpack('<h', frame[11:13])[0]
                    ay = struct.unpack('<h', frame[13:15])[0]
                    az = struct.unpack('<h', frame[15:17])[0]
                    gx = struct.unpack('<h', frame[17:19])[0]
                    gy = struct.unpack('<h', frame[19:21])[0]
                    gz = struct.unpack('<h', frame[21:23])[0]
                    elapsed_ms = int((time.time() - t0) * 1000)
                    f.write(f"{elapsed_ms},{ax},{ay},{az},{gx},{gy},{gz}\n")
                    frame_count += 1
                    buf = buf[FRAME_SIZE:]
                    continue
            buf.pop(0)

        # Progress report every 10 seconds
        now = time.time()
        if now - last_report >= 10:
            fps = (frame_count - last_frames) / (now - last_report)
            elapsed = now - t0
            remaining = duration_s - elapsed
            pct = elapsed / duration_s * 100
            print(f"  [{elapsed/60:5.1f}/{duration_min} min] "
                  f"{frame_count:6d} frames  {fps:5.0f} fps  "
                  f"{pct:3.0f}%  {remaining/60:3.0f} min remaining")
            last_report = now
            last_frames = frame_count

    f.close()
    ser.close()

    elapsed = time.time() - t0
    print(f"\nDone! {frame_count} frames in {elapsed/60:.1f} min ({frame_count/elapsed:.0f} fps avg)")
    print(f"Saved to: {output_file}")
    print(f"\nNEXT: Swap to next MPU6050 unit and run:")
    next_unit = int(output_file.split('_')[1].split('.')[0]) + 1
    print(f"  python record_static.py {port_name} unit_{next_unit}_static.csv")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        print("Example: python record_static.py COM16 unit_1_static.csv")
        sys.exit(1)

    port = sys.argv[1]
    outfile = sys.argv[2] if len(sys.argv) > 2 else "unit_1_static.csv"
    duration = int(sys.argv[3]) if len(sys.argv) > 3 else 30

    record(port, outfile, duration)
