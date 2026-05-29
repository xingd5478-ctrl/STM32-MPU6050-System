"""Pitch/Roll repeated experiment capture (n=10 per channel)."""
import serial, struct, numpy as np, time, csv, os, sys

def crc16(data):
    crc = 0xFFFF
    for b in data:
        crc ^= (b << 8)
        for _ in range(8):
            crc = (crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc

def parse_frame(buf):
    if len(buf) < 20 or buf[0] != 0xAA or buf[1] != 0xDD:
        return None
    if crc16(buf[:18]) != struct.unpack('<H', buf[18:20])[0]:
        return None
    return struct.unpack('<hhhhhh', buf[6:18])

def capture(duration, warmup=1):
    ser = serial.Serial('COM11', 460800, timeout=1.0)
    buf = bytearray()
    time.sleep(warmup)
    if ser.in_waiting:
        ser.read(ser.in_waiting)
    data = {'ax':[], 'ay':[], 'az':[], 'gx':[], 'gy':[], 'gz':[]}
    t0 = time.time()
    while time.time() - t0 < duration:
        if ser.in_waiting:
            buf.extend(ser.read(ser.in_waiting))
        while len(buf) >= 20:
            if buf[0] == 0xAA and buf[1] == 0xDD:
                result = parse_frame(bytes(buf[:20]))
                buf = buf[20:]
                if result:
                    ax, ay, az, gx, gy, gz = result
                    data['ax'].append(ax); data['ay'].append(ay); data['az'].append(az)
                    data['gx'].append(gx); data['gy'].append(gy); data['gz'].append(gz)
                continue
            idx = buf.find(b'\xaa\xdd', 1)
            if idx < 0: buf = buf[-1:]; break
            buf = buf[idx:]
    ser.close()
    return data

channel = sys.argv[1] if len(sys.argv) > 1 else 'pitch'
n_runs = int(sys.argv[2]) if len(sys.argv) > 2 else 10
duration = 15

outdir = f'experiments/data/{channel}/repeated'
os.makedirs(outdir, exist_ok=True)

print(f'=== {channel.upper()} channel: {n_runs} repetitions x {duration}s ===')
print(f'Instructions: flat on desk -> tilt ~30 deg -> hold -> return -> hold')
print(f'Sessions will start with 3s countdown. Ready?')

for run in range(1, n_runs + 1):
    print(f'\n--- Run {run}/{n_runs} ---')
    for i in range(3, 0, -1):
        print(f'  {i}...', end='', flush=True)
        time.sleep(1)
    print(' GO!')

    data = capture(duration, warmup=0.3)
    n_frames = len(data['ax'])

    # Save
    outfile = f'{outdir}/run_{run:02d}.csv'
    with open(outfile, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['ax','ay','az','gx','gy','gz'])
        for i in range(n_frames):
            w.writerow([data['ax'][i], data['ay'][i], data['az'][i],
                       data['gx'][i], data['gy'][i], data['gz'][i]])

    # Quick check: did user tilt?
    if channel == 'pitch':
        angles = np.arctan2(-np.array(data['ax'])/16384,
                   np.sqrt((np.array(data['ay'])/16384)**2 + (np.array(data['az'])/16384)**2)) * 180/np.pi
    else:
        angles = np.arctan2(np.array(data['ay'])/16384, np.array(data['az'])/16384) * 180/np.pi

    angle_range = np.max(angles) - np.min(angles)
    print(f'  Captured {n_frames} frames, angle range: {angle_range:.1f} deg ({np.min(angles):.1f} to {np.max(angles):.1f})')

    if angle_range < 5:
        print(f'  WARNING: Small angle range. Was sensor tilted?')

    time.sleep(1)  # brief pause between runs

print(f'\nAll {n_runs} runs saved to {outdir}/')
