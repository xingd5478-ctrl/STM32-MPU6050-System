#!/usr/bin/env python3
"""Flash STM32 at 9600 baud — more reliable for some bootloaders."""
import serial, time, struct, sys

PORT = 'COM16'
BIN = '下位机/stm32mpu6050/build/Debug/stm32mpu6050.bin'
PAGE = 256

ser = serial.Serial(PORT, 9600, timeout=5, parity=serial.PARITY_EVEN)

# Auto-baud at 9600
ser.write(b'\x7F')
time.sleep(0.3)
ack = ser.read(1)
if ack != b'\x79':
    print(f"No bootloader: {ack.hex() if ack else 'timeout'}")
    sys.exit(1)
print("Bootloader: OK (9600 baud)")

# Write firmware
with open(BIN, 'rb') as f:
    fw = f.read()

ok = 0
total = (len(fw) + PAGE - 1) // PAGE
print(f"Writing {total} pages ({len(fw)} bytes)...")

for p in range(total):
    addr = 0x08000000 + p * PAGE
    chunk = fw[p*PAGE:(p+1)*PAGE].ljust(PAGE, b'\xFF')

    # Write Memory
    ser.write(b'\x31\xCE')
    time.sleep(0.05)
    if ser.read(1) != b'\x79': continue

    # Address
    ab = struct.pack('>I', addr)
    ser.write(ab + bytes([ab[0] ^ ab[1] ^ ab[2] ^ ab[3]]))
    time.sleep(0.05)
    if ser.read(1) != b'\x79': continue

    # Data
    dl = PAGE - 1
    cs = dl
    for b in chunk: cs ^= b
    ser.write(bytes([dl]) + chunk + bytes([cs & 0xFF]))
    time.sleep(0.1)  # longer delay at 9600
    if ser.read(1) == b'\x79': ok += 1

    if p % 20 == 0: print(f"  {p}/{total}", end='\r')

print(f"\nWritten: {ok}/{total}")

# Boot to application
ser.write(b'\x21\xDE')
ser.close()

if ok == total:
    print("SUCCESS! Power cycle board (unplug USB, plug back in).")
else:
    print(f"Partial: {ok}/{total}")
