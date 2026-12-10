"""MC Dropout 不确定性量化 — 模型知道自己何时不可靠"""

import numpy as np
import torch
import torch.nn as nn
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

# 中文字体
_font_cn = fm.FontProperties(fname=fm.findfont("Microsoft YaHei"))
plt.rcParams["font.family"] = _font_cn.get_name()
plt.rcParams["axes.unicode_minus"] = False

from .models import DenoiseLSTM, DenoiseCNN, create_model
from .config import TrainConfig as TC


class MCDropoutPredictor:
    """用 MC Dropout 进行不确定性估计"""

    def __init__(self, checkpoint_path, n_samples=100, device=None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        ckpt = torch.load(checkpoint_path, map_location=self.device,
                          weights_only=False)
        self.model_name = ckpt.get("model_name", "lstm")
        self.mean = ckpt["mean"]
        self.std = ckpt["std"]
        self.n_samples = n_samples
        self.window_size = TC.window_size

        self.model = create_model(self.model_name).to(self.device)
        self.model.load_state_dict(ckpt["state_dict"])
        self._enable_dropout()

    def _enable_dropout(self):
        """强制所有 dropout 在推理时保持激活"""
        for m in self.model.modules():
            if isinstance(m, nn.Dropout):
                m.train()

    @torch.no_grad()
    def predict(self, window):
        """返回 (mean, std) — 物理单位"""
        window_norm = (window - self.mean) / self.std
        x = torch.tensor(window_norm, dtype=torch.float32,
                         device=self.device).unsqueeze(0).unsqueeze(0)

        preds = []
        for _ in range(self.n_samples):
            pred_norm = self.model(x).item()
            preds.append(pred_norm * self.std + self.mean)

        preds = np.array(preds)
        return float(np.mean(preds)), float(np.std(preds))

    @torch.no_grad()
    def analyze_signal(self, signal, step=16):
        """分析整段信号, 返回每个窗口的去噪值+不确定性"""
        n = len(signal)
        results = {"mean": [], "std": [], "signal": [], "idx": []}

        for i in range(0, n - self.window_size, step):
            win = signal[i:i + self.window_size]
            mu, sigma = self.predict(win)
            results["mean"].append(mu)
            results["std"].append(sigma)
            results["signal"].append(float(np.mean(win)))
            results["idx"].append(i + self.window_size // 2)

        for k in results:
            results[k] = np.array(results[k])
        return results


def analyze_uncertainty_vs_motion(checkpoint_path, csv_path, channel,
                                  save_path="./uncertainty_analysis.png"):
    """分析不确定性 vs 运动强度的关系 — 对应论文自适应触发讨论"""
    from .dataset import _col_index, STATIC_COLS

    device = "cuda" if torch.cuda.is_available() else "cpu"
    predictor = MCDropoutPredictor(checkpoint_path, n_samples=50, device=device)

    # 加载数据: 取动态段 (如果 CSV 中有运动)
    print(f"加载 {csv_path} ...")
    try:
        data = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                          usecols=_col_index(channel), dtype=np.float32)
    except (StopIteration, IndexError):
        col_idx = _col_index(channel)
        data = []
        with open(csv_path, "r") as f:
            f.readline()
            for line in f:
                try:
                    data.append(float(line.split(",")[col_idx]))
                except (ValueError, IndexError):
                    continue
        data = np.array(data, dtype=np.float32)

    data = data[np.isfinite(data)]
    max_len = min(len(data), 5000)
    signal = data[len(data)//2 - max_len//2 : len(data)//2 + max_len//2]

    print(f"  分析 {len(signal)} 个样本, {predictor.n_samples} MC 迭代...")
    results = predictor.analyze_signal(signal)

    # 计算逐点运动强度 (信号局部方差)
    motion_strength = np.zeros_like(results["std"])
    w = 20
    for i, idx in enumerate(results["idx"]):
        start = max(0, int(idx) - w)
        end = min(len(signal), int(idx) + w)
        motion_strength[i] = np.std(signal[start:end])

    # 画图
    fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)

    # 1) 原始信号 + 去噪输出 ± 2σ
    ax = axes[0]
    ax.plot(results["idx"], results["signal"], alpha=0.4, color="gray",
            label="原始信号")
    ax.plot(results["idx"], results["mean"], "b-", linewidth=1.2,
            label="去噪输出 (均值)")
    ax.fill_between(results["idx"],
                    results["mean"] - 2 * results["std"],
                    results["mean"] + 2 * results["std"],
                    alpha=0.25, color="blue", label="±2σ 不确定性")
    ax.set_ylabel("陀螺值 (°/s)")
    ax.set_title(f"MC Dropout 不确定性量化 — {channel}")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3)

    # 2) 不确定性 σ
    ax = axes[1]
    ax.fill_between(results["idx"], 0, results["std"], alpha=0.5, color="orange")
    ax.plot(results["idx"], results["std"], "orange", linewidth=1)
    ax.set_ylabel("预测不确定性 σ (°/s)")
    ax.set_title("模型不确定性 (高 → 模型不确定自己的输出)")
    ax.grid(True, alpha=0.3)

    # 阈值线
    sigma_median = np.median(results["std"])
    ax.axhline(sigma_median * 3, color="red", linestyle="--", alpha=0.6,
               label=f"异常阈值 (3×median = {sigma_median*3:.4f})")
    ax.legend(fontsize=8)

    # 3) 运动强度 vs 不确定性 散点图
    ax = axes[2]
    ax.scatter(motion_strength, results["std"], alpha=0.4, s=8, c="purple")
    ax.set_xlabel("局部信号标准差 (运动强度)")
    ax.set_ylabel("模型不确定性 σ")

    # 相关系数
    corr = np.corrcoef(motion_strength, results["std"])[0, 1]
    ax.set_title(f"不确定性 vs 运动强度 (Pearson r = {corr:.3f})")
    ax.grid(True, alpha=0.3)
    # 拟合线
    if len(motion_strength) > 2:
        z = np.polyfit(motion_strength, results["std"], 1)
        x_line = np.linspace(motion_strength.min(), motion_strength.max(), 100)
        ax.plot(x_line, np.polyval(z, x_line), "r--", linewidth=1.5,
                label=f"趋势: σ = {z[0]:.4f}×运动 + {z[1]:.4f}")
        ax.legend(fontsize=8)

    plt.tight_layout()
    plt.savefig(save_path, dpi=150)
    plt.close()
    print(f"不确定性分析图已保存: {save_path}")

    # 关键统计
    high_uncertainty = results["std"] > sigma_median * 3
    print(f"\n  不确定性统计:")
    print(f"    中位数 σ: {sigma_median:.6f} °/s")
    print(f"    高不确定性窗口: {high_uncertainty.sum()}/{len(results['std'])} "
          f"({100*high_uncertainty.sum()/len(results['std']):.1f}%)")
    print(f"    相关性 (运动 vs 不确定性): r = {corr:.3f}")
    if corr > 0.3:
        print(f"    → 运动越剧烈, 模型越不确定 (与自适应 Kalman 的 Q 缩放机制对应)")

    return results, corr


def main():
    import argparse
    parser = argparse.ArgumentParser(description="MC Dropout 不确定性量化")
    parser.add_argument("checkpoint", type=str, help="模型 checkpoint 路径")
    parser.add_argument("--csv", type=str,
                        default="../matlab/experiments/experiment1_static_2h.csv")
    parser.add_argument("--channel", type=str, default="gy_dps")
    parser.add_argument("--save", type=str, default="./uncertainty_analysis.png")
    args = parser.parse_args()

    analyze_uncertainty_vs_motion(args.checkpoint, args.csv, args.channel,
                                  args.save)


if __name__ == "__main__":
    main()
