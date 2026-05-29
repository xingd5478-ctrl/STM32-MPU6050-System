#!/usr/bin/env python3
"""补两个审稿缺口: ① 自适应Q触发验证 ② 互补滤波对比"""
import numpy as np, time, struct, sys

ACCEL_SCALE, GYRO_SCALE, DT = 16384.0, 131.0, 0.01
OUT = "实验/闭环验证结果"

# ============================================================
# GAP 1: 自适应 Q 触发验证 — 猛烈晃动让 Q 放大
# ============================================================
def gap1_adaptive_trigger():
    import serial
    port = sys.argv[1] if len(sys.argv) > 1 else "COM16"
    ser = serial.Serial(port, 460800, timeout=0.1)
    ser.reset_input_buffer()
    time.sleep(1)

    def crc16(d):
        c = 0xFFFF
        for b in d:
            c ^= (b << 8) & 0xFFFF
            for _ in range(8):
                c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
        return c & 0xFFFF

    frames, buf = [], bytearray()
    t0 = time.time()
    print("[GAP1] 猛烈晃动传感器 10 秒! (模拟颠簸路面)")
    for i in range(5, 0, -1):
        print(f"  {i}..."); time.sleep(1)
    print("  [GO] 现在猛晃!")

    while time.time() - t0 < 15:
        c = ser.read(ser.in_waiting or 1)
        if c: buf.extend(c)
        while len(buf) >= 20:
            if struct.unpack('>H', buf[0:2])[0] == 0xAADD:
                f = bytes(buf[:20])
                if crc16(f[:18]) == struct.unpack('<H', f[18:20])[0]:
                    ax, ay, az = struct.unpack('<3h', f[6:12])
                    gx, gy, gz = struct.unpack('<3h', f[12:18])
                    frames.append([time.time()-t0, ax, ay, az, gx, gy, gz])
                    buf = buf[20:]; continue
            buf = buf[1:]
    ser.close()

    if not frames:
        print("[ERR] No data!"); return None

    data = np.array(frames, dtype=np.float64)
    data[:,0] -= data[0,0]
    np.save("实验/shake_data.npy", data)

    ax_g = data[:,1]/ACCEL_SCALE; ay_g = data[:,2]/ACCEL_SCALE; az_g = data[:,3]/ACCEL_SCALE
    gx, gy, gz = data[:,4]/GYRO_SCALE, data[:,5]/GYRO_SCALE, data[:,6]/GYRO_SCALE
    acc_mag = np.sqrt(ax_g**2 + ay_g**2 + az_g**2)
    pitch_acc = np.degrees(np.arctan2(-ax_g, np.sqrt(ay_g**2 + az_g**2)))
    n = len(data)

    # Fixed KF
    class KF:
        def __init__(s, R, Q): s.R, s.Q, s.a, s.P = R, Q, 0.0, 1.0
        def up(s, acc, gyro):
            s.a += gyro*DT; s.P += s.Q
            K = s.P/(s.P+s.R); s.a += K*(acc-s.a); s.P *= 1-K
            return s.a

    # Fixed
    kf_fix = KF(1.01e-4, 1.11e-4)
    p_fix = np.array([kf_fix.up(pitch_acc[i], gy[i]) for i in range(n)])

    # Adaptive
    kf_adp = KF(1.01e-4, 1.11e-4)
    p_adp = np.zeros(n); Q_hist = np.zeros(n)
    buf_var = []
    for i in range(n):
        buf_var.append(acc_mag[i])
        if len(buf_var) > 10: buf_var.pop(0)
        if len(buf_var) == 10:
            v = float(np.var(buf_var))
            if v > 0.3:
                ratio = min(1.0, (v-0.3)/0.3)
                kf_adp.Q = 1.11e-4 * (1.0 + 9.0*ratio)
            else:
                kf_adp.Q = 1.11e-4
        Q_hist[i] = kf_adp.Q
        p_adp[i] = kf_adp.up(pitch_acc[i], gy[i])

    rmse_fix = np.sqrt(np.mean((p_fix - pitch_acc)**2))
    rmse_adp = np.sqrt(np.mean((p_adp - pitch_acc)**2))
    q_trig = np.sum(Q_hist > 1.5e-4) / n * 100
    q_max = np.max(Q_hist) / 1.11e-4

    print(f"\n[GAP1 RESULTS]")
    print(f"  固定KF RMSE: {rmse_fix:.4f}°")
    print(f"  自适应KF RMSE: {rmse_adp:.4f}°")
    print(f"  Q触发比例: {q_trig:.1f}%")
    print(f"  Q最大倍数: {q_max:.1f}x")
    print(f"  改善: {rmse_fix/rmse_adp:.2f}x" if rmse_adp > 1e-9 else "")

    # Plot
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    ts = data[:,0]
    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(10, 8), sharex=True)
    fig.suptitle("Adaptive Q Trigger Validation: Vigorous Shaking", fontsize=14, fontweight='bold')

    ax1.plot(ts, pitch_acc, 'gray', alpha=0.5, lw=0.5, label='Accel Pitch')
    ax1.plot(ts, p_fix, '#e74c3c', lw=1.2, label=f'Fixed KF (RMSE={rmse_fix:.3f})')
    ax1.plot(ts, p_adp, '#3498db', lw=1.2, label=f'Adaptive KF (RMSE={rmse_adp:.3f})')
    ax1.set_ylabel('Pitch (deg)'); ax1.legend(fontsize=8); ax1.grid(alpha=0.3)
    ax1.set_title('Pitch Estimate: Fixed vs Adaptive KF')

    ax2.plot(ts, acc_mag, 'purple', lw=0.8)
    ax2.axhline(1.0, color='k', ls='--', alpha=0.3, label='1g ref')
    ax2.set_ylabel('Accel Mag (g)'); ax2.grid(alpha=0.3)
    ax2.set_title('Acceleration Magnitude (Trigger Source)')

    ax3.plot(ts, Q_hist, '#2ecc71', lw=1.0)
    ax3.axhline(1.11e-4, color='k', ls='--', alpha=0.3, label='Q baseline')
    ax3.set_ylabel('Q'); ax3.set_xlabel('Time (s)'); ax3.grid(alpha=0.3)
    ax3.set_title(f'Adaptive Q (Triggered {q_trig:.0f}%, Max {q_max:.1f}x baseline)')

    plt.tight_layout()
    fig.savefig(f"{OUT}/adaptive_Q_trigger.pdf", dpi=150, bbox_inches='tight')
    plt.close(fig)
    print(f"[SAVE] Figure → {OUT}/adaptive_Q_trigger.pdf")

    return {"rmse_fix": rmse_fix, "rmse_adp": rmse_adp, "q_trig": q_trig, "q_max": q_max}


# ============================================================
# GAP 3: 互补滤波对比
# ============================================================
def gap3_mahony_compare():
    """Mahony complementary filter on existing closed-loop data"""
    data = np.load("实验/closed_loop_data.npy")
    ax_g = data[:,1]/ACCEL_SCALE; ay_g = data[:,2]/ACCEL_SCALE; az_g = data[:,3]/ACCEL_SCALE
    gx, gy, gz = data[:,4]/GYRO_SCALE, data[:,5]/GYRO_SCALE, data[:,6]/GYRO_SCALE
    pitch_acc = np.degrees(np.arctan2(-ax_g, np.sqrt(ay_g**2 + az_g**2)))
    roll_acc  = np.degrees(np.arctan2(ay_g, az_g))
    n = len(data)

    # Mahony complementary filter
    def mahony(acc_ang, gyro_rate, alpha=0.98):
        est = np.zeros(n)
        est[0] = acc_ang[0]
        for i in range(1, n):
            est[i] = alpha * (est[i-1] + gyro_rate[i] * DT) + (1 - alpha) * acc_ang[i]
        return est

    p_mah = mahony(pitch_acc, gy, 0.98)
    r_mah = mahony(roll_acc,  gx, 0.98)

    pr = np.sqrt(np.mean((p_mah - pitch_acc)**2))
    rr = np.sqrt(np.mean((r_mah - roll_acc)**2))

    print(f"\n[GAP3 RESULTS] Mahony (alpha=0.98)")
    print(f"  Pitch RMSE: {pr:.4f}°")
    print(f"  Roll  RMSE: {rr:.4f}°")

    return {"pitch_rmse": pr, "roll_rmse": rr}


# ============================================================
if __name__ == "__main__":
    print("=" * 60)
    print("GAP 3: Mahony complementary filter on existing data")
    print("=" * 60)
    m = gap3_mahony_compare()

    print(f"\n{'='*60}")
    print("GAP 1: Adaptive Q trigger — shake the sensor!")
    print(f"{'='*60}")
    g1 = gap1_adaptive_trigger()

    # Summary
    print(f"\n{'='*60}")
    print("SUMMARY: Add to journal paper")
    print(f"{'='*60}")
    print(f"Table 10 add row: Mahony | Pitch {m['pitch_rmse']:.4f} | Roll {m['roll_rmse']:.4f}")
    if g1:
        print(f"Section 5.3 add: Adaptive Q triggered at {g1['q_trig']:.0f}% of samples, Q max {g1['q_max']:.1f}x baseline, RMSE {g1['rmse_fix']/g1['rmse_adp']:.2f}x improvement")
    print(f"Figure: {OUT}/adaptive_Q_trigger.pdf")
