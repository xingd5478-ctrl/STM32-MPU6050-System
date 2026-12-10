"""批量训练所有模型 + 所有通道，结果写入 train_all_results.json"""

import json
import os
import time

from .train import train_channel
from .config import TrainConfig as TC


def main():
    models = ["cnn", "lstm", "tcn"]
    save_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints_deep")
    os.makedirs(save_dir, exist_ok=True)

    # 重训的通道列表（跳过派生通道，它们由静态CSV自动计算）
    channels = ["gx_dps", "gy_dps", "gz_dps", "pitch_deg", "roll_deg"]

    csv_path = os.path.abspath(os.path.join(
        os.path.dirname(__file__), "..", "..", "matlab", "experiments", "experiment1_static_2h.csv"))

    results = {}
    t_total = time.time()

    for model in models:
        print(f"\n{'#' * 70}")
        print(f"# 批量训练: model={model}  channels={channels}")
        print(f"{'#' * 70}")
        for ch in channels:
            t0 = time.time()
            try:
                best_loss, std = train_channel(csv_path, ch, model, save_dir)
                rmse = float(best_loss) ** 0.5 * std
            except Exception as e:
                rmse = None
                print(f"  !!! [{ch}] 失败: {e}")
            elapsed = time.time() - t0
            key = f"{ch}_{model}"
            results[key] = {"rmse": rmse, "time_s": elapsed}
            print(f"  [{ch:12s} {model:5s}] RMSE={rmse:.6f}  time={elapsed:.0f}s")

    # 总结
    print(f"\n{'=' * 70}")
    print(f"训练完成, 总耗时 {time.time() - t_total:.0f}s")
    print(f"{'=' * 70}")
    for key, r in sorted(results.items()):
        rmse_str = f"{r['rmse']:.6f}" if r['rmse'] is not None else "FAILED"
        print(f"  {key:20s}  RMSE={rmse_str:>10s}  {r['time_s']:.0f}s")

    out_path = os.path.join(save_dir, "train_all_results.json")
    with open(out_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\n结果保存: {out_path}")
    return results


if __name__ == "__main__":
    main()
