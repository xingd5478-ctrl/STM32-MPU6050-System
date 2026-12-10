# -*- coding: utf-8 -*-
"""Diagnose the bounded Sage-Husa comparison: thresholds, metric, and trigger."""
import glob
import os
import sys

import numpy as np

ACCEL_SCALE = 16384.0
GYRO_SCALE = 131.0
DT = 0.01
N = 10
M_THRES = 0.3

root = sys.argv[1]


def load(fp):
    d = np.genfromtxt(fp, delimiter=",", names=True, deletechars="", encoding="utf-8")
    ax = d["ax"] / ACCEL_SCALE
    ay = d["ay"] / ACCEL_SCALE
    az = d["az"] / ACCEL_SCALE
    pitch = np.degrees(np.arctan2(-ax, np.sqrt(ay**2 + az**2)))
    roll = np.degrees(np.arctan2(ay, az))
    mag = np.sqrt(ax**2 + ay**2 + az**2)
    return pitch, roll, mag, d["gy"] / GYRO_SCALE, d["gx"] / GYRO_SCALE


for ch in ("pitch", "roll"):
    files = sorted(glob.glob(os.path.join(root, "实验", "实验数据", "4", ch, "repeated", "run_*.csv")))
    if not files:
        print(ch, "no files")
        continue
    print(f"=== {ch}: {len(files)} runs, N={N}, M_thres={M_THRES} ===")
    allvar = []
    for f in files[:3]:
        pitch, roll, mag, gy, gx = load(f)
        n = len(mag)
        vs = [float(np.var(mag[i - N + 1:i + 1])) for i in range(N, n)]
        vs = np.array(vs)
        allvar.append(vs)
        trig = int(np.sum(vs > M_THRES))
        print(f"  {os.path.basename(f)}: len={n}  var median={np.median(vs):.3e} "
              f"p99={np.percentile(vs, 99):.3e} max={vs.max():.3e}  "
              f"windows over M_thres: {trig}/{len(vs)}")
    v = np.concatenate(allvar)
    print(f"  -> overall: max variance {v.max():.3e}, ratio max/M_thres = {v.max()/M_THRES:.3e}")
    print()

# Metric check: an estimator that simply copies the accelerometer scores zero.
pitch, roll, mag, gy, gx = load(sorted(glob.glob(os.path.join(root, "实验", "实验数据", "4", "pitch", "repeated", "run_*.csv")))[0])
print("=== metric check (pitch run_01) ===")
print(f"  rmse(est=acc) = {np.sqrt(np.mean((pitch - pitch)**2)):.6f}  <- identity estimator is 'perfect'")
print(f"  acc angle: std={pitch.std():.3f} deg, range=[{pitch.min():.2f}, {pitch.max():.2f}]")
