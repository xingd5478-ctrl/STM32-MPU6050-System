#!/usr/bin/env python3
"""六面标定 · 拟合端：由 summary.csv 解出三轴 scale 与 bias。

模型（逐轴独立）：
    测得的加速度 = k · 真实加速度 + b
用 6 个姿态联立做最小二乘（每轴 6 个点：两个 ±1 g，四个 0 g），
得到 k（无量纲 scale）与 b（单位 g 的零偏）。

用法：
    python tools/calib_fit.py                          # 读 results/calib/summary.csv
    python tools/calib_fit.py --summary other.csv -o calib.json
    python tools/calib_fit.py --apply results/imu_real_60s.bin    # 拿标定结果检查实机数据

输出：
    calib.json   给后续脚本/固件用的标定系数
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "src" / "mpu6050_imu"))

from mpu6050_imu.protocol import ACCEL_LSB_PER_G, FrameParser  # noqa: E402

AXES = ("x", "y", "z")


def _utf8_stdout() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass


def load_summary(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    if len(rows) < 6:
        raise SystemExit(f"{path} 只有 {len(rows)} 行，六个面必须都录到")
    return rows


def lsq_line(points: list[tuple[float, float]]) -> tuple[float, float, float]:
    """拟合 m = k·t + b，返回 (k, b, 残差 RMS)。"""
    n = len(points)
    tm = sum(p[0] for p in points) / n
    mm = sum(p[1] for p in points) / n
    den = sum((p[0] - tm) ** 2 for p in points)
    if abs(den) < 1e-12:
        raise SystemExit("某个轴的真实加速度全为 0，检查 summary.csv 的 ex_* 列")
    k = sum((p[0] - tm) * (p[1] - mm) for p in points) / den
    b = mm - k * tm
    resid = math.sqrt(sum((p[1] - (k * p[0] + b)) ** 2 for p in points) / n)
    return k, b, resid


def fit(rows: list[dict]) -> dict:
    result: dict = {"axes": {}, "fitted_from": len(rows), "faces": [r["face"] for r in rows]}
    for idx, axis in enumerate(AXES):
        pts = [(float(r[f"ex_a{axis}"]), float(r[f"mean_a{axis}_g"])) for r in rows]
        k, b, resid = lsq_line(pts)
        result["axes"][axis] = {
            "scale": round(k, 6),
            "bias_g": round(b, 8),
            "scale_error_pct": round((k - 1.0) * 100.0, 3),
            "bias_mg": round(b * 1000.0, 3),
            "residual_rms_mg": round(resid * 1000.0, 4),
        }
    return result


def norm_before_after(rows: list[dict], calib: dict) -> tuple[list[float], list[float]]:
    before, after = [], []
    for r in rows:
        raw = [float(r[f"mean_a{a}_g"]) for a in AXES]
        cor = [(raw[i] - calib["axes"][AXES[i]]["bias_g"]) / calib["axes"][AXES[i]]["scale"]
               for i in range(3)]
        before.append(math.sqrt(sum(v * v for v in raw)))
        after.append(math.sqrt(sum(v * v for v in cor)))
    return before, after


def apply_to_bin(path: Path, calib: dict) -> None:
    data = path.read_bytes()
    parser = FrameParser()
    frames = [f for kind, f in parser.feed(data) if kind == "badd"]
    if not frames:
        raise SystemExit(f"{path} 里没解析到 0xBADD 帧")

    before, after = [], []
    for f in frames:
        raw = f.accel_g
        cor = tuple((raw[i] - calib["axes"][AXES[i]]["bias_g"]) / calib["axes"][AXES[i]]["scale"]
                    for i in range(3))
        before.append(math.sqrt(sum(v * v for v in raw)))
        after.append(math.sqrt(sum(v * v for v in cor)))

    def describe(v: list[float]) -> str:
        m = sum(v) / len(v)
        sd = math.sqrt(sum((x - m) ** 2 for x in v) / len(v))
        return f"mean {m:.4f} g  σ {sd * 1000:5.2f} mg  [{min(v):.4f}, {max(v):.4f}]"

    print(f"\n把标定系数套回实机数据：{path.name}（{len(frames)} 帧）")
    print(f"  标定前 |a| : {describe(before)}")
    print(f"  标定后 |a| : {describe(after)}")
    print(f"  模长误差 : {abs(sum(before) / len(before) - 1) * 100:.2f}%  →  "
          f"{abs(sum(after) / len(after) - 1) * 100:.2f}%")


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()

    ap = argparse.ArgumentParser(description="六面标定拟合")
    ap.add_argument("--summary", default=str(HERE.parents[1] / "results" / "calib" / "summary.csv"))
    ap.add_argument("-o", "--output", default=str(HERE.parents[1] / "results" / "calib" / "calib.json"))
    ap.add_argument("--apply", help="把结果套到一段 0xBADD 录制（.bin）上做前后对比")
    args = ap.parse_args(argv)

    summary_path = Path(args.summary)
    if not summary_path.exists():
        raise SystemExit(f"找不到 {summary_path}，先跑 tools/calib_record.py --all")

    rows = load_summary(summary_path)
    calib = fit(rows)

    print(f"数据源：{summary_path}（{len(rows)} 个面）\n")
    print(f"{'轴':<3}{'scale k':>11}{'scale 误差':>12}{'bias':>12}{'残差 RMS':>11}")
    print("-" * 52)
    for axis in AXES:
        v = calib["axes"][axis]
        print(f"{axis.upper():<3}{v['scale']:>11.6f}{v['scale_error_pct']:>11.2f}%"
              f"{v['bias_mg']:>10.2f} mg{v['residual_rms_mg']:>9.3f} mg")

    before, after = norm_before_after(rows, calib)
    print("-" * 52)
    print(f"|a| 标定前 均值 {sum(before) / len(before):.4f} g")
    print(f"|a| 标定后 均值 {sum(after) / len(after):.4f} g")

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(calib, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n系数已写入 {out}")

    if args.apply:
        apply_to_bin(Path(args.apply), calib)

    worst = max(abs(v["scale_error_pct"]) for v in calib["axes"].values())
    if worst > 15.0:
        print(f"\n注意：最大 scale 误差 {worst:.1f}%，超出 MPU6050 标称 ±3% 很多，"
              "先确认六个面是不是真的摆正了、有没有贴着铁磁物体。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
