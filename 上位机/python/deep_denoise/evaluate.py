"""深度去噪 vs 8 种经典滤波器 — 对比评估"""

import os
import sys
import time
import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from filters import (NoFilter, MovingAverageFilter, ButterworthFilter,
                     MedianFilter, ExponentialFilter, ComplementaryFilter,
                     KalmanFilter, AdaptiveKalmanFilter)
from .config import TrainConfig as TC
from .dataset import STATIC_TRUE, _col_index, STATIC_COLS
from .models import create_model


# ====== 经典滤波器评估 ======
def eval_classical(signal, true_val, channel):
    """对一段信号用 8 种经典滤波器去噪.
    衡量纯噪声抑制: 先将信号去均值, 目标=0, 比较残留 std."""
    # 去均值, 只衡量噪声 (经典滤波器不做 DC 补偿)
    bias = float(np.mean(signal))
    signal_centered = signal - bias  # 零均值噪声
    target = 0.0

    filters = {
        "NoFilter": NoFilter(),
        "MovingAvg(10)": MovingAverageFilter(10),
        "Median(7)": MedianFilter(7),
        "EMA(0.3)": ExponentialFilter(0.3),
        "Butter(5Hz)": ButterworthFilter(cutoff_hz=5.0),
        "Complementary": ComplementaryFilter(alpha=0.98),
        "Kalman": KalmanFilter(q=0.001, r=0.5),
        "AdaptiveKalman": AdaptiveKalmanFilter(),
    }
    results = {}
    noise_std = float(np.std(signal_centered))
    for name, f in filters.items():
        f.reset()
        filtered = np.array([f.filter(float(x)) for x in signal_centered])
        rmse = np.sqrt(np.mean((filtered - target) ** 2))
        err_var = np.var(filtered - target) + 1e-12
        snr_db = 10 * np.log10(noise_std ** 2 / err_var)
        results[name] = {"RMSE": rmse, "SNR_dB": snr_db, "Time_ms": 0}

    # 测速 (运行 10 次取平均)
    for name, f in filters.items():
        f.reset()
        t0 = time.perf_counter()
        for _ in range(10):
            for x in signal_centered[:1000]:
                f.filter(float(x))
        results[name]["Time_ms"] = (time.perf_counter() - t0) / 10 * 1000

    return results


# ====== 深度模型评估 ======
def eval_deep(model, signal, true_val, dataset_mean, dataset_std, device):
    """用深度模型去噪信号，返回 RMSE/SNR/推理时间"""
    model.eval()
    window_size = TC.window_size
    signal_norm = (signal - dataset_mean) / dataset_std
    filtered = np.full(len(signal), np.nan, dtype=np.float32)

    @torch.no_grad()
    def _run():
        for i in range(len(signal) - window_size + 1):
            win = signal_norm[i:i + window_size]
            x = torch.tensor(win, dtype=torch.float32, device=device).unsqueeze(0).unsqueeze(0)
            pred_norm = model(x).item()
            filtered[i + window_size // 2] = pred_norm * dataset_std + dataset_mean

    _run()
    valid = ~np.isnan(filtered)
    if valid.sum() == 0:
        return {"RMSE": float("inf"), "SNR_dB": 0, "Time_ms": 0}

    filtered_valid = filtered[valid]

    t0 = time.perf_counter()
    for _ in range(10):
        for i in range(min(1000, len(signal) - window_size)):
            win = signal_norm[i:i + window_size]
            x = torch.tensor(win, dtype=torch.float32, device=device).unsqueeze(0).unsqueeze(0)
            _ = model(x)
    elapsed = (time.perf_counter() - t0) / 10 * 1000

    # 与静态真值比较
    error = filtered_valid - true_val
    rmse = np.sqrt(np.mean(error ** 2))
    noise_var = np.var(signal[valid])
    snr_db = 10 * np.log10(noise_var / (np.var(error) + 1e-12))
    return {"RMSE": rmse, "SNR_dB": snr_db, "Time_ms": elapsed}


# ====== 主对比流程 ======
def run_comparison(csv_path, channel, checkpoint_dir="./checkpoints_deep"):
    """对指定通道，比较经典滤波器和深度模型"""
    device = torch.device(TC.device if torch.cuda.is_available() else "cpu")
    true_val = STATIC_TRUE[channel]
    print(f"\n{'='*60}")
    print(f"通道: {channel}  静态真值: {true_val}")
    print(f"{'='*60}")

    # 加载测试信号 (取中间 10 秒)
    print("加载测试信号...")
    from .dataset import DERIVED_CHANNELS, CHANNEL_MAP
    if channel in DERIVED_CHANNELS:
        info = DERIVED_CHANNELS[channel]
        src_idx = [STATIC_COLS.index(c) for c in info["source_cols"]]
        src = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                         usecols=src_idx, dtype=np.float32)
        if src.ndim == 1:
            src = src.reshape(-1, 1)
        data = info["compute"](*[src[:, i] for i in range(len(src_idx))])
    else:
        csv_col, scale = CHANNEL_MAP.get(channel, (channel, 1.0))
        col_idx = STATIC_COLS.index(csv_col)
        try:
            data = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                              usecols=col_idx, dtype=np.float32)
        except (StopIteration, IndexError):
            data = []
            with open(csv_path, "r") as f:
                f.readline()
                for line in f:
                    try:
                        data.append(float(line.split(",")[col_idx]))
                    except (ValueError, IndexError):
                        continue
            data = np.array(data, dtype=np.float32)
        data = data * scale
        data = data[np.isfinite(data)]

    data = data[np.isfinite(data)]
    # 从后20%测试段取数据 — 与时序分割的训练/测试边界对齐
    split_idx = int(len(data) * 0.8)
    test_start = split_idx + (len(data) - split_idx) // 3  # 测试段中间
    test_end = min(test_start + 1000, len(data))
    if test_end - test_start < 500:
        test_start, test_end = split_idx, min(split_idx + 1000, len(data))
    test_signal = data[test_start:test_end]  # 测试段 10 秒 @ 100Hz

    results = {}

    # 经典滤波器
    print("评估经典滤波器...")
    results.update({f"[经典] {k}": v for k, v in eval_classical(test_signal, true_val, channel).items()})

    # 深度模型 (标准 + 物理信息)
    deep_models = [
        ("cnn", "cnn", "CNN"),
        ("lstm", "lstm", "LSTM"),
        ("tcn", "tcn", "TCN"),
        ("lstm_physics", "lstm", "LSTM-Physics"),
    ]
    for ckpt_name, model_type, label in deep_models:
        ckpt_path = os.path.join(checkpoint_dir, f"{channel}_{ckpt_name}.pt")
        if not os.path.exists(ckpt_path):
            print(f"  跳过 {label}: 未找到 {ckpt_path}")
            continue
        print(f"评估深度模型: {label}...")
        ckpt = torch.load(ckpt_path, map_location=device, weights_only=False)
        model = create_model(model_type).to(device)
        model.load_state_dict(ckpt["state_dict"])
        rmse_dict = eval_deep(model, test_signal, true_val, ckpt["mean"], ckpt["std"], device)
        results[f"[Deep] {label}"] = rmse_dict

    # 打印表格
    print(f"\n{'─'*60}")
    print(f"{'方法':<28s} {'RMSE':>10s} {'SNR(dB)':>10s} {'Time(ms)':>10s}")
    print(f"{'─'*60}")
    for name, metrics in results.items():
        print(f"{name:<28s} {metrics['RMSE']:>10.4f} {metrics['SNR_dB']:>10.2f} {metrics['Time_ms']:>10.2f}")
    print(f"{'─'*60}")

    return results


def main():
    import argparse
    parser = argparse.ArgumentParser(description="深度去噪 vs 经典滤波器对比")
    parser.add_argument("--csv", type=str,
                        default="../matlab/experiments/experiment1_static_2h.csv")
    parser.add_argument("--channel", type=str, default="gy_dps")
    parser.add_argument("--checkpoint_dir", type=str,
                        default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints_deep"))
    args = parser.parse_args()

    run_comparison(args.csv, args.channel, args.checkpoint_dir)


if __name__ == "__main__":
    main()
