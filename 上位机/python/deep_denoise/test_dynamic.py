"""动态数据泛化测试 — LSTM 在真实机器人运动数据上的去噪表现"""

import numpy as np
import torch
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
import os, sys

_font_cn = fm.FontProperties(fname=fm.findfont("Microsoft YaHei"))
plt.rcParams["font.family"] = _font_cn.get_name()
plt.rcParams["axes.unicode_minus"] = False

from .models import create_model
from .config import TrainConfig as TC

# filters 在上层目录 (非 package, 用绝对导入)
_parent = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
if _parent not in sys.path:
    sys.path.insert(0, _parent)
from filters import KalmanFilter


def load_dynamic_csv(csv_path, channel):
    """加载动态 CSV, 自动识别列"""
    with open(csv_path, "r") as f:
        header = f.readline().strip().split(",")

    col_names = [h.strip() for h in header]
    if channel in col_names:
        col_idx = col_names.index(channel)
    else:
        raise ValueError(f"列 {channel} 不在 {col_names}")

    data = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                      usecols=col_idx, dtype=np.float32)
    return data[np.isfinite(data)]


def apply_lstm_denoise(model, signal, mean, std, device, window_size=128):
    """滑动窗口 LSTM 去噪"""
    model.eval()
    signal_norm = (signal - mean) / std
    n = len(signal)
    output = np.full(n, np.nan, dtype=np.float32)

    @torch.no_grad()
    def _run():
        batch_size = 256
        wins, indices = [], []
        for i in range(n - window_size + 1):
            wins.append(signal_norm[i:i + window_size])
            indices.append(i + window_size // 2)
            if len(wins) >= batch_size or i == n - window_size:
                x = torch.tensor(np.stack(wins), dtype=torch.float32,
                                 device=device).unsqueeze(1)
                preds = model(x).cpu().numpy()
                for j, idx in enumerate(indices):
                    output[idx] = preds[j] * std + mean
                wins, indices = [], []

    _run()
    return output


def run_dynamic_test(checkpoint_path, csv_path, channel,
                     save_path="./dynamic_test.png"):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    ckpt = torch.load(checkpoint_path, map_location=device, weights_only=False)
    model_name = ckpt.get("model_name", "lstm")

    # 加载模型
    model = create_model(model_name).to(device)
    model.load_state_dict(ckpt["state_dict"])
    model_mean = ckpt["mean"]
    model_std = ckpt["std"]
    print(f"模型: {model_name} | channel={ckpt['channel']} | dev={device}")
    print(f"  训练集: mean={model_mean:.4f} std={model_std:.4f}")

    # 加载动态数据
    signal = load_dynamic_csv(csv_path, channel)
    print(f"  动态信号: {len(signal)} 帧, mean={np.mean(signal):.4f}, std={np.std(signal):.4f}")

    # LSTM 去噪
    print("  LSTM 去噪中...")
    lstm_out = apply_lstm_denoise(model, signal, model_mean, model_std, device)
    valid = ~np.isnan(lstm_out)

    # Kalman 对照
    kf = KalmanFilter(q=0.001, r=0.5)
    kf.reset()
    kf_out = np.array([kf.filter(float(x)) for x in signal])

    # 噪声抑制评估
    signal_valid = signal[valid]
    lstm_valid = lstm_out[valid]
    kf_valid = kf_out[valid]

    # 高频残差 (去噪输出 vs 原始信号 → 被滤掉的噪声)
    residual_lstm = signal_valid - lstm_valid
    residual_kf = signal_valid - kf_valid

    noise_std_raw = float(np.std(signal))
    noise_std_lstm = float(np.std(residual_lstm))
    noise_std_kf = float(np.std(residual_kf))

    # 信号保真度: 去噪后的趋势应与原始信号一致
    # 用低频分量做保真度评估
    from scipy.ndimage import uniform_filter1d
    trend_raw = uniform_filter1d(signal, size=50)
    trend_lstm = uniform_filter1d(lstm_out[~np.isnan(lstm_out)], size=50)

    # 只在有效区域对比
    min_len = min(len(trend_raw), len(trend_lstm))
    fidelity_corr = np.corrcoef(trend_raw[:min_len], trend_lstm[:min_len])[0, 1]

    print(f"\n  动态去噪结果:")
    print(f"    原始噪声 std:      {noise_std_raw:.4f}")
    print(f"    Kalman 残留噪声:   {noise_std_kf:.4f}  ({noise_std_raw/noise_std_kf:.1f}x 抑制)")
    print(f"    LSTM 残留噪声:     {noise_std_lstm:.4f}  ({noise_std_raw/noise_std_lstm:.1f}x 抑制)")
    print(f"    信号保真度 (corr): {fidelity_corr:.4f} (1.0 = 完美保真)")

    # 画图 - 对齐长度
    fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)

    t = np.arange(len(signal)) / 100.0
    t_kf = np.arange(len(kf_out)) / 100.0
    t_lstm = t[valid]

    # 图1: 原始 vs LSTM vs Kalman
    ax = axes[0]
    ax.plot(t, signal, alpha=0.3, color="gray", linewidth=0.5, label="Raw")
    ax.plot(t_lstm, lstm_valid, "b-", linewidth=1.2, label="LSTM denoised")
    ax.plot(t_kf, kf_out, "r--", linewidth=1.0, alpha=0.7, label="Kalman denoised")
    ax.set_ylabel(f"{channel}")
    ax.set_title(f"Dynamic Denoising — {channel}")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    # 图2: 噪声残差 (对齐长度)
    ax = axes[1]
    min_len = min(len(t_lstm), len(t_kf))
    ax.plot(t_lstm[:min_len], residual_lstm[:min_len], "b-", alpha=0.6, linewidth=0.5, label="LSTM residual")
    ax.plot(t_kf[:min_len], residual_kf[:min_len], "r-", alpha=0.4, linewidth=0.5, label="Kalman residual")
    ax.axhline(0, color="k", linewidth=0.5)
    ax.set_ylabel("Residual noise")
    ax.set_title(f"Noise residual: LSTM std={noise_std_lstm:.4f}  Kalman std={noise_std_kf:.4f}")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    # 图3: 噪声抑制比 vs 帧
    window = 100
    lstm_local_std = np.array([np.std(residual_lstm[max(0,i-window):i+window])
                                for i in range(0, len(residual_lstm), 10)])
    kf_local_std = np.array([np.std(residual_kf[max(0,i-window):i+window])
                              for i in range(0, len(residual_kf), 10)])
    t_local_lstm = t_lstm[::10][:len(lstm_local_std)]
    t_local_kf = t_kf[::10][:len(kf_local_std)]

    ax = axes[2]
    ax.semilogy(t_local_lstm, lstm_local_std, "b-", linewidth=1, label="LSTM local noise")
    ax.semilogy(t_local_kf, kf_local_std, "r-", linewidth=1, alpha=0.7, label="Kalman local noise")
    ax.set_xlabel("Time (s)")
    ax.set_ylabel("Local noise std (log)")
    ax.set_title(f"Per-segment noise level | Fidelity r={fidelity_corr:.3f}")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(save_path, dpi=150)
    plt.close()
    print(f"  图表已保存: {save_path}")

    return {
        "noise_raw": noise_std_raw,
        "noise_kf": noise_std_kf,
        "noise_lstm": noise_std_lstm,
        "suppression_kf": noise_std_raw / noise_std_kf,
        "suppression_lstm": noise_std_raw / noise_std_lstm,
        "fidelity": fidelity_corr,
    }


def main():
    import argparse
    parser = argparse.ArgumentParser(description="动态数据泛化测试")
    parser.add_argument("checkpoint", type=str)
    parser.add_argument("--csv", type=str,
                        default="../recordings/mpu6050_20260519_223935.csv")
    parser.add_argument("--channel", type=str, default="pitch_deg")
    parser.add_argument("--save", type=str, default="./dynamic_test.png")
    args = parser.parse_args()

    run_dynamic_test(args.checkpoint, args.csv, args.channel, args.save)


if __name__ == "__main__":
    main()
