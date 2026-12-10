#!/usr/bin/env python3
"""六面标定 · 采集端：按面录制原始加速度，写 CSV。

原理：把传感器依次摆成 6 个姿态（每个轴分别朝上/朝下），静止录 20 s。
     静止时加速度计读到的是重力反作用力，理论上 |a| = 1 g，
     某个面朝上则该轴读数 ≈ +1 g。6 个姿态联立就能解出 scale 与 bias。

用法（Windows）：
    python tools/calib_record.py --port COM3 --all
    python tools/calib_record.py --port COM3 --face +z --seconds 20
    python tools/calib_record.py --port COM3 --all --seconds 15 --out results/calib

输出：
    <out>/summary.csv    每面的均值/标准差（给 calib_fit.py 用）
    <out>/<face>.csv     逐帧原始值，便于事后重算

不需要 ROS。只需要 pyserial（`pip install pyserial`）。
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "src" / "mpu6050_imu"))

from mpu6050_imu.protocol import ACCEL_LSB_PER_G, FrameParser  # noqa: E402

# (名字, 该面朝上时理论加速度 [g], 提示语)
FACES = [
    ("+x", (1.0, 0.0, 0.0), "+X 轴朝上（丝印 X 指向天花板），另两轴水平"),
    ("-x", (-1.0, 0.0, 0.0), "-X 轴朝上（绕 Y 翻 180°）"),
    ("+y", (0.0, 1.0, 0.0), "+Y 轴朝上"),
    ("-y", (0.0, -1.0, 0.0), "-Y 轴朝上（绕 X 翻 180°）"),
    ("+z", (0.0, 0.0, 1.0), "+Z 轴朝上（芯片面朝上，水平放置）"),
    ("-z", (0.0, 0.0, -1.0), "-Z 轴朝上（芯片面朝下，水平放置）"),
]
FACE_MAP = {name: (exp, tip) for name, exp, tip in FACES}

SUMMARY_COLUMNS = [
    "face", "ex_ax", "ex_ay", "ex_az",
    "n", "seconds",
    "mean_ax_g", "mean_ay_g", "mean_az_g",
    "std_ax_g", "std_ay_g", "std_az_g",
]


def _utf8_stdout() -> None:
    """Windows 控制台默认 GBK，打印中文提示会抛 UnicodeEncodeError。"""
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass


def open_serial(port: str, baud: int):
    try:
        import serial  # type: ignore
    except ImportError:
        raise SystemExit("缺少 pyserial：pip install pyserial") from None
    try:
        dev = serial.Serial(port, baud, timeout=0)
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"打不开 {port}: {exc}\n（串口被 C# 上位机占着？先关掉它）") from None
    dev.reset_input_buffer()
    return dev


def record_once(dev, seconds: float) -> list[tuple]:
    """采集 seconds 秒，返回 [(t, seq, ax, ay, az, gx, gy, gz)]，单位为原始 LSB。"""
    parser = FrameParser()
    rows: list[tuple] = []
    t0 = time.monotonic()
    last_report = t0

    while True:
        now = time.monotonic()
        elapsed = now - t0
        if elapsed >= seconds:
            break

        chunk = dev.read(min(dev.in_waiting or 0, 512))
        if chunk:
            for kind, f in parser.feed(chunk):
                if kind != "badd":
                    continue
                rows.append((elapsed, f.seq, f.ax, f.ay, f.az, f.gx, f.gy, f.gz))

        if now - last_report >= 1.0:
            last_report = now
            if rows:
                k = 1.0 / ACCEL_LSB_PER_G
                ax = sum(r[2] for r in rows) / len(rows) * k
                ay = sum(r[3] for r in rows) / len(rows) * k
                az = sum(r[4] for r in rows) / len(rows) * k
                print(f"    {elapsed:5.1f}s  n={len(rows):5d}  "
                      f"a=({ax:+.3f}, {ay:+.3f}, {az:+.3f}) g", flush=True)
            else:
                print(f"    {elapsed:5.1f}s  还没收到帧 —— 检查波特率 460800 / 接线", flush=True)

    return rows


def save_face(rows: list[tuple], path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["t_s", "seq", "ax", "ay", "az", "gx", "gy", "gz"])
        for r in rows:
            w.writerow([f"{r[0]:.4f}", r[1], r[2], r[3], r[4], r[5], r[6], r[7]])


def stats(rows: list[tuple], seconds: float) -> dict:
    k = 1.0 / ACCEL_LSB_PER_G
    ax = [r[2] * k for r in rows]
    ay = [r[3] * k for r in rows]
    az = [r[4] * k for r in rows]
    return {
        "n": len(rows),
        "seconds": round(seconds, 2),
        "mean_ax_g": statistics.fmean(ax),
        "mean_ay_g": statistics.fmean(ay),
        "mean_az_g": statistics.fmean(az),
        "std_ax_g": statistics.pstdev(ax) if len(ax) > 1 else 0.0,
        "std_ay_g": statistics.pstdev(ay) if len(ay) > 1 else 0.0,
        "std_az_g": statistics.pstdev(az) if len(az) > 1 else 0.0,
    }


def simulate_faces(out_dir: Path, truth_k, truth_b, noise_g: float = 0.003, n: int = 2000) -> None:
    """没有硬件时演练全流程：用已知 k/b 造 6 个面的数据，验证拟合能还原。"""
    import random

    rng = random.Random(20261210)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_path = out_dir / "summary.csv"

    with summary_path.open("w", newline="", encoding="utf-8") as sfh:
        writer = csv.DictWriter(sfh, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()

        for name, expected, _tip in FACES:
            rows = []
            for i in range(n):
                vals = []
                for axis in range(3):
                    raw_g = (truth_k[axis] * expected[axis] + truth_b[axis]
                             + rng.gauss(0.0, noise_g))
                    vals.append(int(round(raw_g * ACCEL_LSB_PER_G)))
                rows.append((i / 100.0, i & 0xFF, vals[0], vals[1], vals[2], 0, 0, 0))

            save_face(rows, out_dir / f"{name}.csv")
            st = stats(rows, n / 100.0)
            writer.writerow({
                "face": name,
                "ex_ax": expected[0], "ex_ay": expected[1], "ex_az": expected[2],
                **st,
            })

    print(f"[模拟] 真值 k = {truth_k}，b = {truth_b}")
    print(f"[模拟] 已生成 6 个面 → {summary_path}")
    print("下一步：python tools/calib_fit.py --summary "
          f"{summary_path}")


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()

    ap = argparse.ArgumentParser(description="六面标定采集")
    ap.add_argument("--port", default="COM3", help="串口，例如 COM3 或 /dev/ttyUSB0")
    ap.add_argument("--baud", type=int, default=460800)
    ap.add_argument("--seconds", type=float, default=20.0, help="每个面录多久")
    ap.add_argument("--face", choices=[f[0] for f in FACES], help="只录一个面")
    ap.add_argument("--all", action="store_true", help="依次录 6 个面（交互提示）")
    ap.add_argument("--simulate", action="store_true",
                    help="不接硬件，用已知真值造数据演练全流程")
    ap.add_argument("--out", default=str(HERE.parents[1] / "results" / "calib"))
    args = ap.parse_args(argv)

    out_dir = Path(args.out)

    if args.simulate:
        simulate_faces(out_dir, truth_k=(1.10, 0.95, 1.05), truth_b=(0.010, -0.020, 0.005))
        return 0

    if not args.face and not args.all:
        ap.error("要么 --face +z，要么 --all（没硬件可以先 --simulate）")

    out_dir.mkdir(parents=True, exist_ok=True)

    todo = FACES if args.all else [(args.face, *FACE_MAP[args.face])]
    summary_path = out_dir / "summary.csv"
    write_header = not summary_path.exists()

    dev = open_serial(args.port, args.baud)
    print(f"已连接 {args.port} @ {args.baud}；输出目录 {out_dir}")
    print("提示：每个面都要真正静止——桌子别抖、线别拉、人走开。\n")

    try:
        with summary_path.open("a", newline="", encoding="utf-8") as sfh:
            writer = csv.DictWriter(sfh, fieldnames=SUMMARY_COLUMNS)
            if write_header:
                writer.writeheader()

            for name, expected, tip in todo:
                print(f"[{name}] {tip}")
                if args.all:
                    input("    摆好后按回车开始…")
                rows = record_once(dev, args.seconds)
                if len(rows) < 50:
                    print(f"    只收到 {len(rows)} 帧，跳过（帧太少，检查链路）\n")
                    continue

                save_face(rows, out_dir / f"{name}.csv")
                st = stats(rows, args.seconds)
                writer.writerow({
                    "face": name,
                    "ex_ax": expected[0], "ex_ay": expected[1], "ex_az": expected[2],
                    **st,
                })
                sfh.flush()

                nom = {"+x": ("ax", 0), "-x": ("ax", 0), "+y": ("ay", 1),
                       "-y": ("ay", 1), "+z": ("az", 2), "-z": ("az", 2)}[name][1]
                measured = (st["mean_ax_g"], st["mean_ay_g"], st["mean_az_g"])[nom]
                print(f"    n={st['n']}  {measured:+.4f} g  "
                      f"（理论 {expected[nom]:+.0f} g，偏差 {measured - expected[nom]:+.4f}）")
                print(f"    噪声 σ = ({st['std_ax_g']:.4f}, {st['std_ay_g']:.4f}, "
                      f"{st['std_az_g']:.4f}) g\n")
    finally:
        dev.close()

    print(f"完成。汇总写在 {summary_path}")
    print("下一步：python tools/calib_fit.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
