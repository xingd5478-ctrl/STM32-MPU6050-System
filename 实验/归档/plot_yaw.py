#!/usr/bin/env python3
"""
绘制 Yaw 实验数据 — 从 capture_yaw.py 采集的 CSV 文件画图

用法:
  python plot_yaw.py yaw_capture_xxx.csv
  python plot_yaw.py yaw_capture_xxx.csv --save paper_fig.png

输出:
  - 偏航角 vs 时间曲线 (所有组的对比叠加)
  - 可选: 保存为 PNG (用于论文插图)
"""

import sys
import argparse
import numpy as np
import matplotlib.pyplot as plt


def load_data(path):
    """加载 CSV, 返回 {group: {t, yaw, ...}}"""
    groups = {}
    with open(path, "r") as f:
        for line in f:
            line = line.strip()
            if line.startswith("#") or not line:
                continue
            parts = line.split(",")
            if len(parts) < 3:
                continue

            prefix = parts[0]  # K 或 D
            t_ms = float(parts[1])
            yaw = float(parts[2])
            t_s = t_ms / 1000.0  # 转换为秒

            if prefix not in groups:
                groups[prefix] = {"t": [], "yaw": []}

            groups[prefix]["t"].append(t_s)
            groups[prefix]["yaw"].append(yaw)

    # 每个组的 t 归零 (从第一个点开始)
    for g in groups.values():
        t_arr = np.array(g["t"])
        t0 = t_arr[0]
        g["t"] = t_arr - t0
        g["yaw"] = np.array(g["yaw"])

    return groups


def main():
    parser = argparse.ArgumentParser(description="绘制 yaw 实验数据")
    parser.add_argument("csv", help="CSV 文件路径 (由 capture_yaw.py 生成)")
    parser.add_argument("--save", help="保存到文件 (如 paper_fig.png)")
    parser.add_argument("--title", default="偏航角时间序列", help="图表标题")
    args = parser.parse_args()

    data = load_data(args.csv)
    if not data:
        print("错误: 未找到有效数据")
        sys.exit(1)

    # 配色和标签
    style = {
        "K": {"label": "KF 组", "color": "#2196F3", "ls": "-"},
        "D": {"label": "纯积分组", "color": "#F44336", "ls": "--"},
    }

    fig, ax = plt.subplots(figsize=(10, 4.5))

    for prefix, g in sorted(data.items()):
        s = style.get(prefix, {"label": prefix, "color": "#888", "ls": "-"})
        ax.plot(g["t"], g["yaw"], color=s["color"], ls=s["ls"],
                lw=1.5, label=s["label"])

    ax.set_xlabel("时间 (s)")
    ax.set_ylabel("偏航角 (°)")
    ax.set_title(args.title)
    ax.legend()
    ax.grid(True, alpha=0.3)
    fig.tight_layout()

    if args.save:
        plt.savefig(args.save, dpi=200)
        print(f"已保存: {args.save}")
    else:
        plt.show()


if __name__ == "__main__":
    main()
