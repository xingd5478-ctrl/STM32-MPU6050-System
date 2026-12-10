"""Chip2 MPU6050 quick test - binary-safe, outputs to file"""
import serial
import time
import sys
import os

PORT = 'COM16'
BAUD = 460800
BOOT_WAIT = 5

# Write results to file to avoid any encoding issues
OUT = os.path.join(os.path.dirname(__file__), 'chip2_test_result.txt')

def log(f, msg):
    f.write(msg + '\n')
    print(msg)

def main():
    with open(OUT, 'w', encoding='utf-8') as f:
        log(f, "=" * 60)
        log(f, "Chip2 MPU6050 Quick Test")
        log(f, f"Port: {PORT} @ {BAUD} baud")
        log(f, "=" * 60)

        # 1. Open serial
        try:
            ser = serial.Serial(PORT, BAUD, timeout=1)
            time.sleep(0.5)
            ser.reset_input_buffer()
            log(f, "[OK] Serial port opened")
        except Exception as e:
            log(f, f"[FAIL] Cannot open {PORT}: {e}")
            sys.exit(1)

        try:
            # 2. Wait for boot, collect boot output
            log(f, f"\n[1] Waiting {BOOT_WAIT}s for device boot...")
            time.sleep(BOOT_WAIT)

            if ser.in_waiting:
                boot_data = ser.read_all()
                hex_str = boot_data.hex()
                log(f, f"    Boot data ({len(boot_data)} bytes): {hex_str[:500]}")
                # Count frame-like patterns
                n_aadd = hex_str.count('aadd')
                n_aa55 = hex_str.count('aa55')
                log(f, f"    Raw frame headers (AADD): {n_aadd}")
                log(f, f"    Quat frame headers (AA55): {n_aa55}")
            else:
                log(f, "    No boot data - device may not be running")

            # 3. Send enter to see if CLI wakes up
            log(f, "\n[2] Trying to wake CLI...")
            ser.reset_input_buffer()
            ser.write(b'\r\n')
            time.sleep(0.8)
            if ser.in_waiting:
                data = ser.read_all()
                hex_str = data.hex()
                log(f, f"    Response ({len(data)} bytes): {hex_str[:300]}")
            else:
                log(f, "    No response to enter")

            # 4. Try status command
            for cmd in ['help', 'status', 'link', 'tasks']:
                log(f, f"\n[3] Sending '{cmd}'...")
                ser.reset_input_buffer()
                ser.write((cmd + '\r\n').encode())
                time.sleep(0.8)
                if ser.in_waiting:
                    data = ser.read_all()
                    hex_str = data.hex()
                    log(f, f"    ({len(data)}B) hex: {hex_str[:400]}")
                    # Check if it looks like text
                    try:
                        text = data.decode('ascii')
                        log(f, f"    >>> TEXT: {text[:400]}")
                    except:
                        log(f, "    >>> Binary data (not ASCII CLI)")
                        # Count frames
                        n_aadd = hex_str.count('aadd')
                        n_aa55 = hex_str.count('aa55')
                        if n_aadd or n_aa55:
                            log(f, f"    Frames: AADD={n_aadd}, AA55={n_aa55}")
                else:
                    log(f, "    No response")

            # 5. Try to collect 255 data frames at current sample rate
            # First, try to slow down sampling
            log(f, "\n[4] Setting rate to 25Hz...")
            ser.write(b'rate 25\r\n')
            time.sleep(0.8)
            if ser.in_waiting:
                data = ser.read_all()
                log(f, f"    Response ({len(data)}B): {data.hex()[:200]}")

            # Collect data for 5 seconds
            log(f, "\n[5] Collecting 5s of data...")
            ser.reset_input_buffer()
            collected = b''
            deadline = time.time() + 5
            while time.time() < deadline:
                if ser.in_waiting:
                    collected += ser.read(ser.in_waiting)
            log(f, f"    Collected {len(collected)} bytes")

            # Parse frames
            raw_idx = 0
            quat_idx = 0
            pos = 0
            while pos < len(collected) - 1:
                if collected[pos] == 0xAA:
                    if collected[pos+1] == 0xDD:
                        raw_idx += 1
                        pos += 20  # skip frame
                    elif collected[pos+1] == 0x55:
                        quat_idx += 1
                        pos += 30  # skip frame
                    else:
                        pos += 1
                else:
                    pos += 1

            log(f, f"    Raw frames (0xAADD): {raw_idx}")
            log(f, f"    Quat frames (0xAA55): {quat_idx}")

            # 6. Final status
            log(f, "\n[6] Final status check...")
            ser.write(b'status\r\n')
            time.sleep(0.8)
            if ser.in_waiting:
                data = ser.read_all()
                try:
                    text = data.decode('ascii')
                    log(f, f"    {text[:500]}")
                except:
                    log(f, f"    (binary) {data.hex()[:400]}")

            # Summary
            log(f, "\n" + "=" * 60)
            total_frames = raw_idx + quat_idx
            if total_frames > 0:
                log(f, f"[PASS] Chip2 MPU6050 streaming OK - {total_frames} frames in 5s")
                if raw_idx > 0:
                    log(f, f"       Raw 6-axis frames: {raw_idx}")
                if quat_idx > 0:
                    log(f, f"       Quaternion frames: {quat_idx}")
            else:
                log(f, "[CHECK] No frames received - verify I2C wiring (PB6/PB7)")
            log(f, "=" * 60)

        except Exception as e:
            log(f, f"\n[ERROR] Test failed: {e}")
        finally:
            ser.close()
            log(f, "Serial closed.")
            log(f, f"\nFull log saved to: {OUT}")

if __name__ == '__main__':
    main()
