#!/usr/bin/env python3
"""把 compare_node 产出的多份 yaw_compare.csv 叠加成一张偏差对比图。

用法：
    python3 tools/plot_yaw_compare.py raw.csv mag.csv -o compare.png
    python3 tools/plot_yaw_compare.py raw.csv:仅陀螺 mag.csv:+磁力计 -o compare.png

冒号后面是图例名，省略则用文件名。只依赖 matplotlib（不需要 pandas）。
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import sys


def load(path: str) -> tuple[list[float], list[float]]:
    t: list[float] = []
    err: list[float] = []
    with open(path, newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            try:
                t.append(float(row["t_s"]))
                err.append(float(row["diff_deg"]))
            except (KeyError, ValueError, TypeError):
                continue
    return t, err


def rmse(values: list[float]) -> float:
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else float("nan")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="叠加多份 yaw_compare CSV")
    ap.add_argument("csv", nargs="+", help="CSV 路径，可写成 路径:图例名")
    ap.add_argument("-o", "--output", default="compare.png")
    ap.add_argument("--title", default="Yaw error: MCU KF vs robot_localization EKF")
    ap.add_argument("--dpi", type=int, default=200)
    args = ap.parse_args(argv)

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib import font_manager
    except ImportError:
        print("缺少 matplotlib：pip install matplotlib", file=sys.stderr)
        return 2

    # 图例可能是中文；机器上装了 CJK 字体就自动用上，没有则退回默认
    installed = {f.name for f in font_manager.fontManager.ttflist}
    for candidate in ("Noto Sans CJK SC", "WenQuanYi Micro Hei", "AR PL UMing CN"):
        if candidate in installed:
            matplotlib.rcParams["font.sans-serif"] = [candidate, "DejaVu Sans"]
            matplotlib.rcParams["axes.unicode_minus"] = False
            break

    fig, ax = plt.subplots(figsize=(9, 4.5))
    plotted = 0
    for spec in args.csv:
        path, _, name = spec.partition(":")
        name = name or os.path.splitext(os.path.basename(path))[0]
        try:
            t, err = load(path)
        except OSError as exc:
            print(f"跳过 {path}: {exc}", file=sys.stderr)
            continue
        if not t:
            print(f"跳过 {path}: 没有数据", file=sys.stderr)
            continue
        ax.plot(t, err, linewidth=1.2, label=f"{name}   RMSE {rmse(err):.2f}°")
        plotted += 1

    if plotted == 0:
        print("没有可绘制的 CSV", file=sys.stderr)
        return 1

    ax.axhline(0.0, color="0.5", linewidth=0.8, linestyle="--")
    ax.set_xlabel("t / s")
    ax.set_ylabel("yaw error / deg")
    ax.set_title(args.title)
    ax.grid(alpha=0.3)
    ax.legend(loc="best", framealpha=0.9)
    fig.tight_layout()
    fig.savefig(args.output, dpi=args.dpi)
    print(f"已写入 {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
