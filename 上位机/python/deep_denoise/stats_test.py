"""统计显著性检验 — 配对 t 检验: LSTM vs Kalman"""

import numpy as np
import torch
from scipy import stats
import os, sys, time

from .models import create_model
from .config import TrainConfig as TC
from .dataset import DERIVED_CHANNELS, CHANNEL_MAP, STATIC_COLS

_parent = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
if _parent not in sys.path:
    sys.path.insert(0, _parent)
from filters import KalmanFilter


def load_segments(csv_path, channel, n_segments=10, seg_len=1000):
    """从 CSV 加载 n 段不重叠的测试数据"""
    if channel in DERIVED_CHANNELS:
        info = DERIVED_CHANNELS[channel]
        src_idx = [STATIC_COLS.index(c) for c in info["source_cols"]]
        src = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                         usecols=src_idx, dtype=np.float32)
        if src.ndim == 1: src = src.reshape(-1, 1)
        data = info["compute"](*[src[:, i] for i in range(len(src_idx))])
    else:
        csv_col, scale = CHANNEL_MAP.get(channel, (channel, 1.0))
        col_idx = STATIC_COLS.index(csv_col)
        data = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                          usecols=col_idx, dtype=np.float32) * scale
    data = data[np.isfinite(data)]

    # 从后20%测试段取 n 段 — 与时序分割对齐
    split_idx = int(len(data) * 0.8)
    available = len(data) - split_idx - seg_len
    if available < seg_len * n_segments:
        n_segments = max(1, available // seg_len)
    spacing = available // n_segments if n_segments > 1 else 0
    segments = []
    for i in range(n_segments):
        s = split_idx + i * spacing
        segments.append(data[s:s + seg_len])
    return segments


def apply_lstm_windowed(model, signal, mean, std, device, window_size=128):
    """滑动窗口 LSTM 去噪"""
    model.eval()
    signal_norm = (signal - mean) / std
    n = len(signal)
    output = np.full(n, np.nan, dtype=np.float32)

    @torch.no_grad()
    def _run():
        batch, wins, indices = 256, [], []
        for i in range(n - window_size + 1):
            wins.append(signal_norm[i:i + window_size])
            indices.append(i + window_size // 2)
            if len(wins) >= batch or i == n - window_size:
                x = torch.tensor(np.stack(wins), dtype=torch.float32,
                                 device=device).unsqueeze(1)
                preds = model(x).cpu().numpy()
                for j, idx in enumerate(indices):
                    output[idx] = preds[j] * std + mean
                wins, indices = [], []
    _run()
    return output


def run_significance_test(checkpoint_path, csv_path, channel,
                          n_segments=10, seg_len=1000):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    ckpt = torch.load(checkpoint_path, map_location=device, weights_only=False)
    test_rmse_ckpt = ckpt["test_rmse"]

    model = create_model(ckpt.get("model_name", "lstm")).to(device)
    model.load_state_dict(ckpt["state_dict"])
    dataset_mean = ckpt["mean"]
    dataset_std = ckpt["std"]
    true_val = 0.0  # static truth

    print(f"\n{'='*60}")
    print(f"Statistical Significance Test: {channel}")
    print(f"{'='*60}")
    print(f"Model: {ckpt.get('model_name','lstm')} | CKPT RMSE={test_rmse_ckpt:.6f}")
    print(f"Data: {n_segments} segments x {seg_len} frames")

    segments = load_segments(csv_path, channel, n_segments, seg_len)
    print(f"Loaded {len(segments)} segments, length={len(segments[0])}")

    lstm_rmse_list = []
    kalman_rmse_list = []

    for i, seg in enumerate(segments):
        # LSTM
        lstm_out = apply_lstm_windowed(model, seg, dataset_mean, dataset_std, device)
        valid = ~np.isnan(lstm_out)
        lstm_rmse = np.sqrt(np.mean((lstm_out[valid] - true_val) ** 2))
        lstm_rmse_list.append(lstm_rmse)

        # Kalman
        kf = KalmanFilter()
        kf.reset()
        kf_out = np.array([kf.filter(float(x)) for x in (seg - np.mean(seg))])
        kalman_rmse = np.sqrt(np.mean((kf_out - 0.0) ** 2))
        kalman_rmse_list.append(kalman_rmse)

        print(f"  Seg{i+1:2d}:  LSTM={lstm_rmse:.6f}  Kalman={kalman_rmse:.6f}  "
              f"ratio={kalman_rmse/lstm_rmse:.1f}x")

    lstm_rmse_arr = np.array(lstm_rmse_list)
    kalman_rmse_arr = np.array(kalman_rmse_list)

    # 配对 t 检验
    t_stat, p_value = stats.ttest_rel(kalman_rmse_arr, lstm_rmse_arr)

    print(f"\n--- Results ---")
    print(f"LSTM:    mean={np.mean(lstm_rmse_arr):.6f} +/- {np.std(lstm_rmse_arr):.6f}")
    print(f"Kalman:  mean={np.mean(kalman_rmse_arr):.6f} +/- {np.std(kalman_rmse_arr):.6f}")
    print(f"Improvement: {np.mean(kalman_rmse_arr)/np.mean(lstm_rmse_arr):.1f}x")
    print(f"Paired t-test: t={t_stat:.4f}, p={p_value:.6f}")
    if p_value < 0.001:
        print(f">>> 高度显著 (p<0.001) — LSTM 优于 Kalman 在统计上显著")
    elif p_value < 0.01:
        print(f">> 显著 (p<0.01)")
    elif p_value < 0.05:
        print(f"> 边缘显著 (p<0.05)")
    else:
        print(f"不显著 (p>{0.05})")

    return {
        "channel": channel,
        "lstm_mean": float(np.mean(lstm_rmse_arr)),
        "lstm_std": float(np.std(lstm_rmse_arr)),
        "kalman_mean": float(np.mean(kalman_rmse_arr)),
        "kalman_std": float(np.std(kalman_rmse_arr)),
        "improvement": float(np.mean(kalman_rmse_arr) / np.mean(lstm_rmse_arr)),
        "t_stat": float(t_stat),
        "p_value": float(p_value),
        "significant": p_value < 0.05,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser(description="显著性检验")
    parser.add_argument("checkpoint", type=str)
    parser.add_argument("--csv", type=str,
                        default="../matlab/experiments/experiment1_static_2h.csv")
    parser.add_argument("--channel", type=str, default="pitch_deg")
    parser.add_argument("--n_segments", type=int, default=10)
    args = parser.parse_args()

    run_significance_test(args.checkpoint, args.csv, args.channel, args.n_segments)


if __name__ == "__main__":
    main()
