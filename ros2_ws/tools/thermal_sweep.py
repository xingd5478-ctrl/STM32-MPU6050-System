#!/usr/bin/env python3
"""温漂实验：不同温度下静置测零偏，拟合「零偏 - 温度」关系。

为什么不用 MPU6050 自带的温度传感器？
    当前的 0xBADD 遥测帧里没有温度字段——加进去就得改帧长，会同时打破 C# / Python /
    ROS2 三处解析器。所以这里采用「外部温度计 + 人工打点」的方式：
    每个温度点单独录一段，温度由你从温度计/热风枪读数输入。

用法（Windows，接板子）：
    python tools/thermal_sweep.py record --port COM3 --temps 25,35,45,55,65 --seconds 30
    python tools/thermal_sweep.py fit

    # 没硬件时演练
    python tools/thermal_sweep.py fit --summary results/thermal/simulated.csv

输出：
    results/thermal/<T>C.csv            每个温度点的逐帧数据
    results/thermal/thermal_summary.csv 汇总（给 fit 用）
"""

from __future__ import annotations

import argparse
import csv
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / "src" / "mpu6050_imu"))

from calib_record import (  # noqa: E402  复用采集端
    ACCEL_LSB_PER_G,
    _utf8_stdout,
    open_serial,
    record_once,
    save_face,
)
from mpu6050_imu.protocol import GYRO_LSB_PER_DPS  # noqa: E402

COLUMNS = ["temp_c", "n", "seconds",
           "mean_gx", "mean_gy", "mean_gz",
           "std_gx", "std_gy", "std_gz",
           "mean_ax_g", "mean_ay_g", "mean_az_g"]


def summarize(rows: list[tuple], temp_c: float, seconds: float) -> dict:
    gx = [r[5] / GYRO_LSB_PER_DPS for r in rows]
    gy = [r[6] / GYRO_LSB_PER_DPS for r in rows]
    gz = [r[7] / GYRO_LSB_PER_DPS for r in rows]
    ax = [r[2] / ACCEL_LSB_PER_G for r in rows]
    ay = [r[3] / ACCEL_LSB_PER_G for r in rows]
    az = [r[4] / ACCEL_LSB_PER_G for r in rows]

    def mean(v):
        return sum(v) / len(v)

    def sd(v):
        m = mean(v)
        return math.sqrt(sum((x - m) ** 2 for x in v) / len(v))

    return {
        "temp_c": temp_c, "n": len(rows), "seconds": round(seconds, 2),
        "mean_gx": mean(gx), "mean_gy": mean(gy), "mean_gz": mean(gz),
        "std_gx": sd(gx), "std_gy": sd(gy), "std_gz": sd(gz),
        "mean_ax_g": mean(ax), "mean_ay_g": mean(ay), "mean_az_g": mean(az),
    }


def cmd_record(args) -> int:
    temps = [float(t) for t in args.temps.split(",") if t.strip()]
    if len(temps) < 3:
        raise SystemExit("至少给 3 个温度点，2 点没法看出是否线性")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_path = out_dir / "thermal_summary.csv"
    write_header = not summary_path.exists()

    dev = open_serial(args.port, args.baud)
    print(f"已连接 {args.port}；温度点 {temps}；每个点 {args.seconds}s\n")
    print("操作提示：先用热风枪/吹风机缓慢加热，或放进冰箱降温；")
    print("每个温度点要**稳定 1 分钟以上**再录，否则测的是温度变化率不是温漂。\n")

    try:
        with summary_path.open("a", newline="", encoding="utf-8") as sfh:
            writer = csv.DictWriter(sfh, fieldnames=COLUMNS)
            if write_header:
                writer.writeheader()

            for temp in temps:
                input(f"把传感器稳定在 {temp:.0f} °C，稳定后按回车开始录制…")
                rows = record_once(dev, args.seconds)
                if len(rows) < 50:
                    print(f"    只收到 {len(rows)} 帧，跳过\n")
                    continue

                save_face(rows, out_dir / f"{temp:.0f}C.csv")
                st = summarize(rows, temp, args.seconds)
                writer.writerow(st)
                sfh.flush()
                print(f"    {temp:.0f}°C  n={st['n']}  "
                      f"g=({st['mean_gx']:+.3f}, {st['mean_gy']:+.3f}, {st['mean_gz']:+.3f}) °/s  "
                      f"σ={st['std_gx']:.3f}\n")
    finally:
        dev.close()

    print(f"完成 → {summary_path}")
    print("下一步：python tools/thermal_sweep.py fit")
    return 0


def _linfit(xs: list[float], ys: list[float]) -> tuple[float, float, float]:
    n = len(xs)
    xm = sum(xs) / n
    ym = sum(ys) / n
    den = sum((x - xm) ** 2 for x in xs)
    if abs(den) < 1e-12:
        return 0.0, ym, 0.0
    k = sum((x - xm) * (y - ym) for x, y in zip(xs, ys)) / den
    b = ym - k * xm
    resid = math.sqrt(sum((y - (k * x + b)) ** 2 for x, y in zip(xs, ys)) / n)
    return k, b, resid


def cmd_fit(args) -> int:
    path = Path(args.summary)
    if not path.exists():
        raise SystemExit(f"找不到 {path}，先跑 record")

    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if len(rows) < 3:
        raise SystemExit(f"只有 {len(rows)} 个温度点，至少 3 个")

    temps = [float(r["temp_c"]) for r in rows]
    print(f"数据源：{path}（{len(rows)} 个温度点：{min(temps):.0f}–{max(temps):.0f} °C）\n")
    print(f"{'轴':<3}{'温漂系数 (°/s/°C)':>20}{'零偏@25°C':>14}{'残差 RMS':>12}")
    print("-" * 51)

    result = {"fitted_from": len(rows), "temp_range": [min(temps), max(temps)], "axes": {}}
    for axis in ("gx", "gy", "gz"):
        ys = [float(r[f"mean_{axis}"]) for r in rows]
        k, b, resid = _linfit(temps, ys)
        b25 = k * 25.0 + b
        result["axes"][axis] = {
            "slope_dps_per_c": round(k, 6),
            "intercept_dps": round(b, 6),
            "bias_at_25c_dps": round(b25, 6),
            "residual_rms_dps": round(resid, 6),
        }
        print(f"{axis.upper():<3}{k:>20.4f}{b25:>13.3f} °/s{resid:>10.4f}")

    # 补偿效果：把每个点按拟合曲线扣掉，看零偏离散度下降多少
    print("-" * 51)
    for axis in ("gx", "gy", "gz"):
        ys = [float(r[f"mean_{axis}"]) for r in rows]
        m = sum(ys) / len(ys)
        raw_sd = math.sqrt(sum((y - m) ** 2 for y in ys) / len(ys))
        cor = [y - (result["axes"][axis]["slope_dps_per_c"] * t
                    + result["axes"][axis]["intercept_dps"]) for t, y in zip(temps, ys)]
        cm = sum(cor) / len(cor)
        cor_sd = math.sqrt(sum((c - cm) ** 2 for c in cor) / len(cor))
        print(f"{axis.upper()} 零偏离散度：{raw_sd:.4f} → {cor_sd:.4f} °/s"
              f"（降 {100 * (1 - cor_sd / raw_sd) if raw_sd > 1e-9 else 0:.1f}%）")

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    import json
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n温漂模型已写入 {out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()

    ap = argparse.ArgumentParser(description="温漂实验：采集与拟合")
    sub = ap.add_subparsers(dest="cmd", required=True)

    rec = sub.add_parser("record", help="按温度点采集")
    rec.add_argument("--port", default="COM3")
    rec.add_argument("--baud", type=int, default=460800)
    rec.add_argument("--temps", default="25,35,45,55,65", help="逗号分隔的温度点")
    rec.add_argument("--seconds", type=float, default=30.0)
    rec.add_argument("--out", default=str(HERE.parents[1] / "results" / "thermal"))
    rec.set_defaults(func=cmd_record)

    fit = sub.add_parser("fit", help="拟合零偏-温度关系")
    fit.add_argument("--summary", default=str(HERE.parents[1] / "results" / "thermal" / "thermal_summary.csv"))
    fit.add_argument("-o", "--output", default=str(HERE.parents[1] / "results" / "thermal" / "thermal_model.json"))
    fit.set_defaults(func=cmd_fit)

    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
