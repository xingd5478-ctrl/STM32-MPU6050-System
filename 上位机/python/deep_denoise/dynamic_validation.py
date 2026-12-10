"""动态仿真验证: LSTM 是在去噪还是记忆常数？

核心逻辑:
1. 合成已知 ground truth 的动态运动信号 (正弦/阶跃/扫频)
2. 叠加实测 Allan 方差噪声参数 (ARW=6.02°/√h, RRW=6.31 (°/s)/√h)
3. 训练 LSTM → 与 Kalman (Allan-R/Q vs 经验R/Q=100) 对比
4. 引入 "MeanBaseline" 对照组 — 如果 LSTM 只是在记均值, 它不会比 MeanBaseline 好
5. 多噪声等级泛化测试 — 模拟不同质量等级的 MEMS 传感器

产出: 可直接放入论文的图表
"""

import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from pathlib import Path

import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.utils.data import DataLoader

# ---- 尝试使用中文字体 ----
try:
    _font_cn = fm.FontProperties(fname=fm.findfont("Microsoft YaHei"))
except Exception:
    _font_cn = None

# ---- 路径设置 ----
HERE = Path(os.path.dirname(os.path.abspath(__file__)))
SAVE_DIR = HERE / "checkpoints_deep" / "dynamic_validation"
SAVE_DIR.mkdir(parents=True, exist_ok=True)

# ====================================================================
# 第一节: 噪声参数 (来自 MPU6050 实测 Allan 方差)
# ====================================================================
# Z 轴陀螺: ARW = 6.02 °/√h → 0.1004 °/√s, RRW = 6.31 (°/s)/√h → 0.1052 (°/s)/√s
ARW_DEG_PER_SQRT_S = 6.021 / 60.0       # 0.10035
RRW_DPS_PER_SQRT_S = 6.311 / 60.0       # 0.10518
FS = 100.0                                # 采样率 Hz
DT = 1.0 / FS

# "好传感器" 和 "差传感器" 的参数 (用于泛化测试)
NOISE_LEVELS = {
    "MPU6050 (实测)":     (0.1004, 0.1052),   # 你的实测值
    "Tactical (战术级)":  (0.0100, 0.0105),   # 好 10×
    "Consumer (消费级)":  (0.3000, 0.3000),   # 差 3×
    "Industrial (工业级)": (0.0300, 0.0300),  # 好 3×
}
COLORS_NOISE = {
    "MPU6050 (实测)":     "#2196F3",
    "Tactical (战术级)":  "#4CAF50",
    "Consumer (消费级)":  "#FF5722",
    "Industrial (工业级)": "#FF9800",
}

# Kalman 参数
R_Q_EMPIRICAL = 100.0       # 传统经验值
R_Q_ALLAN = 0.91            # Allan 方差推导值


# ====================================================================
# 第二节: 运动轨迹生成器
# ====================================================================

def generate_ground_truth(n_samples, profile="multi_sine", seed=42):
    """生成已知 ground truth 的动态角速度轨迹 (°/s)"""
    rng = np.random.RandomState(seed)
    t = np.arange(n_samples) * DT

    if profile == "static":
        return np.zeros(n_samples), t

    elif profile == "sine_0.1hz":
        # 低频正弦 — 模拟缓慢转向
        return 5.0 * np.sin(2 * np.pi * 0.1 * t), t

    elif profile == "sine_1hz":
        # 高频正弦 — 模拟振动
        return 3.0 * np.sin(2 * np.pi * 1.0 * t), t

    elif profile == "step":
        # 阶跃 — 模拟急转弯
        gt = np.zeros(n_samples)
        step_point = n_samples // 3
        gt[step_point:] = 10.0
        gt[2 * step_point:] = -5.0
        return gt, t

    elif profile == "chirp":
        # 扫频 0.01 → 5 Hz — 测试全频带响应
        freq = 0.01 + 4.99 * t / (n_samples * DT)
        return 5.0 * np.sin(2 * np.pi * freq * t), t

    elif profile == "multi_sine":
        # 多频叠加 — 最接近真实运动
        gt = (3.0 * np.sin(2 * np.pi * 0.2 * t) +
              2.0 * np.sin(2 * np.pi * 0.7 * t + 1.0) +
              1.5 * np.sin(2 * np.pi * 2.0 * t + 2.0))
        return gt, t

    elif profile == "random_walk":
        # 随机游走轨迹 — 模拟自由运动
        steps = rng.randn(n_samples) * 0.1
        gt = np.cumsum(steps)
        gt = gt * 5.0 / np.std(gt)  # 缩放到 5°/s RMS
        return gt, t

    elif profile == "robot":
        # 模拟机器人运动: 静止 → 加速 → 匀速 → 减速 → 转弯 → 静止
        gt = np.zeros(n_samples)
        phases = [
            (0.00, 0.05, 0.0, 5.0),     # 加速段
            (0.05, 0.20, 5.0, 5.0),     # 匀速段
            (0.20, 0.25, 5.0, -3.0),    # 减速+反向
            (0.25, 0.40, -3.0, -3.0),   # 反向匀速
            (0.40, 0.45, -3.0, 0.0),    # 停止
            (0.45, 0.55, 0.0, 0.0),     # 静止
            (0.55, 0.60, 0.0, 8.0),     # 快速转弯
            (0.60, 0.70, 8.0, 8.0),     # 转弯保持
            (0.70, 0.75, 8.0, 0.0),     # 转弯结束
            (0.75, 1.00, 0.0, 0.0),     # 静止
        ]
        for start_frac, end_frac, v_start, v_end in phases:
            i0 = int(start_frac * n_samples)
            i1 = int(end_frac * n_samples)
            if i1 > i0:
                gt[i0:i1] = np.linspace(v_start, v_end, i1 - i0)
        return gt, t

    else:
        raise ValueError(f"Unknown profile: {profile}")


def add_mems_noise(ground_truth, arw, rrw, fs=FS, seed=None):
    """叠加 MEMS 陀螺噪声: 白噪声(ARW) + 随机游走漂移(RRW)

    Parameters
    ----------
    ground_truth : ndarray
        真实角速度 (°/s)
    arw : float
        角度随机游走系数 (°/√s)  — ARW_deg_per_sqrt_h / 60
    rrw : float
        速率随机游走系数 ((°/s)/√s) — RRW_dps_per_sqrt_h / 60
    fs : float
        采样率 (Hz)

    Returns
    -------
    noisy : ndarray
        含噪测量值
    """
    n = len(ground_truth)
    rng = np.random.RandomState(seed)

    # 白噪声 (ARW → 速率白噪声)
    var_white = arw ** 2 * fs        # 离散时间白噪声方差
    white = rng.randn(n) * np.sqrt(var_white)

    # 随机游走漂移 (RRW → 偏置缓慢漂移)
    var_rw = rrw ** 2 / fs           # 每步随机游走增量方差
    rw_steps = rng.randn(n) * np.sqrt(var_rw)
    bias_drift = np.cumsum(rw_steps)

    noisy = ground_truth + white + bias_drift
    return noisy, white, bias_drift


# ====================================================================
# 第三节: Kalman 滤波器 (一维偏置估计)
# ====================================================================

class GyroKalmanFilter:
    """一维陀螺偏置估计 Kalman 滤波器

    状态模型: x_{k+1} = x_k + w_k  (偏置 = 随机游走)
    测量模型: y_k = signal_k = true_rate + x_k + n_k
              → 去均值后: y_k = x_k + n_k  (true_rate 已知, n_k 为 ARW)
    """

    def __init__(self, R, Q, initial_bias=0.0):
        self.R = R
        self.Q = Q
        self.x = initial_bias
        self.P = 1.0

    def update(self, measurement, true_rate=0.0):
        """输入: measurement = true_rate + bias + noise
           通过减去 true_rate 得到 bias 的测量
        """
        # 预测
        self.P += self.Q
        # 更新
        y = measurement - true_rate
        K = self.P / (self.P + self.R + 1e-12)
        self.x += K * (y - self.x)
        self.P *= (1.0 - K)
        return self.x  # 返回当前偏置估计

    def filter_signal(self, noisy_signal, ground_truth):
        """对整个信号滤波, 返回去噪后的信号"""
        n = len(noisy_signal)
        filtered = np.zeros(n)
        for i in range(n):
            bias_est = self.update(noisy_signal[i], ground_truth[i])
            filtered[i] = noisy_signal[i] - bias_est
        return filtered


def compute_kalman_RQ(arw, rrw, fs=FS):
    """Allan 方差 → Kalman R/Q 映射"""
    R = arw ** 2 * fs
    Q = rrw ** 2 / fs
    return R, Q


# ====================================================================
# 第四节: 滑动窗口数据集 (适配动态 ground truth)
# ====================================================================

class SyntheticGyroDataset(torch.utils.data.Dataset):
    """合成陀螺数据: (noisy_window, clean_target) 样本对

    clean_target = 窗口中心位置的 ground truth 值 (不再是常数 0!)
    """

    def __init__(self, noisy, ground_truth, window_size=128, stride=64):
        self.noisy = np.asarray(noisy, dtype=np.float32)
        self.gt = np.asarray(ground_truth, dtype=np.float32)
        self.window_size = window_size
        self.stride = stride

        # 全局统计 (用于输入归一化)
        self.mean = float(np.mean(self.noisy))
        self.std = float(np.std(self.noisy)) + 1e-8

        # 构建窗口索引
        n_windows = max(0, (len(noisy) - window_size) // stride + 1)
        self.indices = list(range(n_windows))

    def __len__(self):
        return len(self.indices)

    def __getitem__(self, idx):
        i = self.indices[idx]
        start = i * self.stride
        end = start + self.window_size
        center = start + self.window_size // 2

        window = self.noisy[start:end]
        target = self.gt[center]  # 窗口中心的真实值 (动态!)

        # 归一化
        window_norm = (window - self.mean) / self.std
        target_norm = (target - self.mean) / self.std

        x = torch.tensor(window_norm, dtype=torch.float32).unsqueeze(0)  # [1, W]
        y = torch.tensor(target_norm, dtype=torch.float32)
        return x, y

    def denormalize(self, val):
        return val * self.std + self.mean


def create_synthetic_loaders(noisy, gt, window_size=128, stride=64,
                              batch_size=128, test_split=0.2, gap_ratio=0.05):
    """创建训练/测试 DataLoader — 严格时序分割"""
    dataset = SyntheticGyroDataset(noisy, gt, window_size, stride)
    n_total = len(dataset)
    n_test = int(n_total * test_split)
    n_gap = max(1, int(n_total * gap_ratio))
    n_train = n_total - n_test - n_gap

    if n_train < 10:
        raise RuntimeError(f"训练窗口数={n_train} 过少, 请增加 duration 或减小 stride")

    # 自适应 batch size: batch 不超过训练集的一半
    actual_batch = min(batch_size, max(8, n_train // 4))

    train_ds = torch.utils.data.Subset(dataset, list(range(n_train)))
    test_ds = torch.utils.data.Subset(dataset, list(range(n_train + n_gap, n_total)))

    train_loader = DataLoader(train_ds, batch_size=actual_batch, shuffle=True, drop_last=True)
    test_loader = DataLoader(test_ds, batch_size=actual_batch, shuffle=False)
    return train_loader, test_loader, dataset


# ====================================================================
# 第五节: 模型训练 (复用现有架构)
# ====================================================================

def train_lstm(train_loader, test_loader, device, epochs=100, lr=1e-3, patience=15):
    """训练 BiLSTM 去噪模型"""
    # 使用项目现有的 LSTM 架构
    sys.path.insert(0, str(HERE.parent))
    from deep_denoise.models import DenoiseLSTM

    model = DenoiseLSTM(in_channels=1, hidden=128, num_layers=2, dropout=0.1)
    model.to(device)

    criterion = nn.MSELoss()
    optimizer = AdamW(model.parameters(), lr=lr, weight_decay=1e-4)
    scheduler = CosineAnnealingLR(optimizer, T_max=epochs)

    best_loss = float("inf")
    patience_cnt = 0
    n_batches = len(train_loader)
    log_interval = max(1, epochs // 10)

    for epoch in range(epochs):
        model.train()
        train_loss = 0.0
        for x, y in train_loader:
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad()
            pred = model(x)
            loss = criterion(pred, y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            train_loss += loss.item() * x.size(0)
        train_loss /= max(1, len(train_loader.dataset))

        model.eval()
        test_loss = 0.0
        with torch.no_grad():
            for x, y in test_loader:
                x, y = x.to(device), y.to(device)
                pred = model(x)
                test_loss += criterion(pred, y).item() * x.size(0)
        test_loss /= max(1, len(test_loader.dataset))

        scheduler.step()

        if (epoch + 1) % log_interval == 0 or epoch == 0:
            print(f"  Epoch {epoch+1:3d}/{epochs}  train_loss={train_loss:.6f}  "
                  f"test_loss={test_loss:.6f}  lr={scheduler.get_last_lr()[0]:.2e}")

        if test_loss < best_loss:
            best_loss = test_loss
            patience_cnt = 0
            best_state = {k: v.cpu().clone() for k, v in model.state_dict().items()}
        else:
            patience_cnt += 1
            if patience_cnt >= patience:
                print(f"  Early stopping at epoch {epoch+1}")
                break

    model.load_state_dict(best_state)
    return model, np.sqrt(best_loss)


# ====================================================================
# 第六节: 评估方法
# ====================================================================

def predict_lstm(model, noisy, dataset, device, window_size=128):
    """用 LSTM 对整个信号做滑动窗口预测"""
    model.eval()
    n = len(noisy)
    predictions = np.full(n, np.nan)
    noisy_norm = (noisy - dataset.mean) / dataset.std

    with torch.no_grad():
        for i in range(n - window_size + 1):
            win = noisy_norm[i:i + window_size]
            x = torch.tensor(win, dtype=torch.float32, device=device).unsqueeze(0).unsqueeze(0)
            pred_norm = model(x).item()
            predictions[i + window_size // 2] = pred_norm * dataset.std + dataset.mean

    valid = ~np.isnan(predictions)
    return predictions, valid


def compute_metrics(prediction, ground_truth, valid_mask, noisy=None):
    """计算去噪性能指标"""
    pred = prediction[valid_mask]
    gt = ground_truth[valid_mask]

    error = pred - gt
    rmse = np.sqrt(np.mean(error ** 2))
    mae = np.mean(np.abs(error))

    if noisy is not None:
        noisy_valid = noisy[valid_mask]
        noise_rmse = np.sqrt(np.mean((noisy_valid - gt) ** 2))
        snr_in = 10 * np.log10(np.var(gt) / (np.var(noisy_valid - gt) + 1e-12))
        snr_out = 10 * np.log10(np.var(gt) / (np.var(error) + 1e-12))
        snr_gain = snr_out - snr_in
    else:
        noise_rmse = None
        snr_in = snr_out = snr_gain = None

    return {
        "RMSE": rmse,
        "MAE": mae,
        "Noise_RMSE": noise_rmse,
        "SNR_in_dB": snr_in,
        "SNR_out_dB": snr_out,
        "SNR_gain_dB": snr_gain,
    }


class MeanBaseline:
    """"记忆均值" 对照组 — LSTM 必须显著优于它才能证明真正在去噪

    一个总是输出训练数据均值的模型。如果 LSTM 不显著优于它,
    说明 LSTM 只是在"记忆全局均值"而非在真正去噪。
    与 LSTM 不同, MeanBaseline 不需要窗口上下文, 所以全信号输出 (无边 NaN)。
    """
    def __init__(self):
        self.train_mean = 0.0

    def fit(self, noisy_train, gt_train):
        self.train_mean = float(np.mean(noisy_train))

    def predict(self, noisy, window_size=128):
        n = len(noisy)
        return np.full(n, self.train_mean, dtype=np.float64)


# ====================================================================
# 第七节: 主实验 — 单运动轨迹的完整对比
# ====================================================================

def run_single_experiment(profile="multi_sine", duration_sec=600, noise_label="MPU6050 (实测)"):
    """在一条合成轨迹上对比 LSTM vs Kalman vs MeanBaseline"""
    arw, rrw = NOISE_LEVELS[noise_label]
    n_samples = int(duration_sec * FS)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    print(f"\n{'='*60}")
    print(f"动态仿真: profile={profile}  duration={duration_sec}s  noise={noise_label}")
    print(f"  ARW={arw:.4f} °/√s  RRW={rrw:.4f} (°/s)/√s")
    print(f"{'='*60}")

    # 1. 生成数据
    gt, t = generate_ground_truth(n_samples, profile)
    noisy, white, bias = add_mems_noise(gt, arw, rrw, seed=42)

    # 2. 训练 LSTM (stride=16 增加训练窗口密度)
    train_loader, test_loader, dataset = create_synthetic_loaders(
        noisy, gt, window_size=128, stride=16, batch_size=128)
    print(f"  训练样本: {len(train_loader.dataset)}  测试样本: {len(test_loader.dataset)}")
    model, best_rmse_norm = train_lstm(train_loader, test_loader, device,
                                        epochs=50, lr=1e-3, patience=10)
    print(f"  最佳归一化 RMSE: {best_rmse_norm:.6f}  物理 RMSE ≈ {best_rmse_norm * dataset.std:.4f} °/s")

    # 3. 预测
    lstm_pred, valid = predict_lstm(model, noisy, dataset, device, window_size=128)

    # 4. Kalman 滤波 (Allan-R/Q 和 经验-R/Q)
    R, Q = compute_kalman_RQ(arw, rrw)
    R_emp, Q_emp = compute_kalman_RQ(arw, rrw)  # 经验: 故意用错 R
    R_emp = R_emp * (R_Q_EMPIRICAL / R_Q_ALLAN)  # R × 109

    kf_allan = GyroKalmanFilter(R, Q)
    kf_allan_pred = kf_allan.filter_signal(noisy, gt)

    kf_emp = GyroKalmanFilter(R_emp, Q_emp)
    kf_emp_pred = kf_emp.filter_signal(noisy, gt)

    # 5. MeanBaseline
    # 在训练段上计算均值
    split_idx = int(n_samples * 0.8)
    mb = MeanBaseline()
    mb.fit(noisy[:split_idx], gt[:split_idx])
    mb_pred = mb.predict(noisy)

    # 6. 评估 (在测试段上)
    test_start = split_idx + int(n_samples * 0.05)  # gap
    test_slice = slice(test_start, n_samples)
    valid_test = valid.copy()
    valid_test[:test_start] = False

    results = {}
    results["LSTM"] = compute_metrics(lstm_pred, gt, valid_test, noisy)
    results["Kalman (Allan-R/Q)"] = compute_metrics(kf_allan_pred, gt, valid_test, noisy)
    results["Kalman (Empirical R/Q=100)"] = compute_metrics(kf_emp_pred, gt, valid_test, noisy)
    results["MeanBaseline (cheat)"] = compute_metrics(mb_pred, gt, valid_test, noisy)
    results["NoFilter"] = compute_metrics(noisy, gt, valid_test, noisy)

    # 打印
    print(f"\n{'─'*70}")
    print(f"{'Method':<30s} {'RMSE':>8s} {'SNR_gain':>8s}")
    print(f"{'─'*70}")
    for name, m in results.items():
        snr = f"{m['SNR_gain_dB']:+.1f} dB" if m['SNR_gain_dB'] is not None else "N/A"
        print(f"{name:<30s} {m['RMSE']:>8.4f} {snr:>8s}")
    print(f"{'─'*70}")

    # 7. 如果 LSTM 不比 MeanBaseline 好很多, 则存在"记忆常数"嫌疑
    lstm_rmse = results["LSTM"]["RMSE"]
    mb_rmse = results["MeanBaseline (cheat)"]["RMSE"]
    improvement_over_cheat = mb_rmse / (lstm_rmse + 1e-12)
    if improvement_over_cheat > 2.0:
        print(f"\n  >>> LSTM vs MeanBaseline: {improvement_over_cheat:.1f}× 改进 → LSTM 确实在去噪!")
    else:
        print(f"\n  >>> 警告: LSTM vs MeanBaseline 仅 {improvement_over_cheat:.1f}× → 可能只是记均值!")

    return {
        "profile": profile,
        "noise_label": noise_label,
        "results": results,
        "data": {
            "t": t, "gt": gt, "noisy": noisy,
            "lstm_pred": lstm_pred, "kf_allan_pred": kf_allan_pred,
            "kf_emp_pred": kf_emp_pred, "mb_pred": mb_pred,
            "valid": valid_test,
        },
        "model": model,
        "dataset": dataset,
    }


# ====================================================================
# 第八节: 多噪声等级泛化实验
# ====================================================================

def run_noise_level_sweep(profile="multi_sine", duration_sec=300):
    """在多个噪声等级上测试 LSTM vs Kalman 的泛化能力"""
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"\n{'='*60}")
    print(f"噪声等级扫参: profile={profile}  duration={duration_sec}s")
    print(f"{'='*60}")

    all_results = {}
    for noise_label, (arw, rrw) in NOISE_LEVELS.items():
        exp = run_single_experiment(profile, duration_sec, noise_label)
        all_results[noise_label] = exp["results"]
        torch.cuda.empty_cache()

    return all_results


# ====================================================================
# 第九节: 多种运动轨迹实验
# ====================================================================

def run_profile_sweep(noise_label="MPU6050 (实测)", duration_sec=300):
    """在多种运动轨迹上测试泛化能力"""
    profiles = ["static", "sine_0.1hz", "sine_1hz", "step", "chirp", "multi_sine", "robot"]
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"\n{'='*60}")
    print(f"运动轨迹扫参: noise={noise_label}  duration={duration_sec}s")
    print(f"{'='*60}")

    all_results = {}
    for profile in profiles:
        exp = run_single_experiment(profile, duration_sec, noise_label)
        all_results[profile] = exp["results"]
        torch.cuda.empty_cache()

    return all_results


# ====================================================================
# 第十节: 可视化 — 论文级图表
# ====================================================================

def plot_time_domain_comparison(exp_data, save_name="fig_dynamic_timeseries"):
    """时域对比图: 真值 vs 含噪 vs LSTM vs Kalman"""
    data = exp_data["data"]
    # 取一段有代表性的区间 (含动态特征)
    t = data["t"]
    gt = data["gt"]
    noisy = data["noisy"]
    lstm = data["lstm_pred"]
    kf = data["kf_allan_pred"]
    valid = data["valid"]

    # 取测试段的前 500 点 (5 秒)
    valid_idx = np.where(valid)[0]
    if len(valid_idx) < 500:
        start = valid_idx[0]
        end = valid_idx[-1]
    else:
        start = valid_idx[0]
        end = min(start + 500, valid_idx[-1])
    sl = slice(start, end)
    t_plot = t[sl] - t[start]

    fig, axes = plt.subplots(2, 1, figsize=(10, 6), sharex=True,
                              gridspec_kw={"height_ratios": [3, 1]})

    ax1 = axes[0]
    ax1.plot(t_plot, gt[sl], "k-", linewidth=1.5, alpha=0.7, label="Ground Truth")
    ax1.plot(t_plot, noisy[sl], color="gray", linewidth=0.5, alpha=0.5, label="Noisy")
    ax1.plot(t_plot, kf[sl], color="#FF9800", linewidth=1.2, label="Kalman (Allan-R/Q)")
    ax1.plot(t_plot, lstm[sl], color="#2196F3", linewidth=1.2, label="LSTM")

    valid_sl = valid[sl]
    ax1.fill_between(t_plot, -99, 99, where=~valid_sl,
                      color="red", alpha=0.05, label="NaN region")
    ax1.set_ylabel("Angular Rate (°/s)")
    ax1.legend(loc="upper right", fontsize=7, ncol=2)
    ax1.grid(True, alpha=0.3)

    # 误差图
    ax2 = axes[1]
    ax2.plot(t_plot, (kf[sl] - gt[sl])[valid_sl], color="#FF9800", linewidth=0.8, label="Kalman Error")
    ax2.plot(t_plot, (lstm[sl] - gt[sl])[valid_sl], color="#2196F3", linewidth=0.8, label="LSTM Error")
    ax2.axhline(0, color="black", linewidth=0.5, linestyle="--")
    ax2.set_xlabel("Time (s)")
    ax2.set_ylabel("Error (°/s)")
    ax2.legend(loc="upper right", fontsize=7, ncol=2)
    ax2.grid(True, alpha=0.3)

    plt.tight_layout()
    path = SAVE_DIR / f"{save_name}.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  图已保存: {path}")
    return str(path)


def plot_noise_sweep_summary(all_results, save_name="fig_noise_sweep"):
    """多噪声等级对比柱状图"""
    noise_labels = list(all_results.keys())
    methods = ["NoFilter", "Kalman (Empirical R/Q=100)", "Kalman (Allan-R/Q)", "LSTM"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

    x = np.arange(len(noise_labels))
    width = 0.2
    colors = ["gray", "#FF5722", "#FF9800", "#2196F3"]

    # RMSE 柱状图
    for i, method in enumerate(methods):
        rmses = [all_results[nl][method]["RMSE"] for nl in noise_labels]
        bars = ax1.bar(x + i * width, rmses, width, label=method, color=colors[i], alpha=0.85)
        # 在 LSTM 柱上标数值
        if method == "LSTM":
            for j, (bar, rmse) in enumerate(zip(bars, rmses)):
                ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height(),
                         f"{rmse:.4f}", ha="center", va="bottom", fontsize=7)

    ax1.set_xticks(x + width * 1.5)
    ax1.set_xticklabels(noise_labels, fontsize=8)
    ax1.set_ylabel("RMSE (°/s)")
    ax1.set_title("Denoising Performance Across Noise Levels")
    ax1.legend(fontsize=7)
    ax1.grid(True, alpha=0.3, axis="y")

    # SNR 增益柱状图
    for i, method in enumerate(["Kalman (Empirical R/Q=100)", "Kalman (Allan-R/Q)", "LSTM"]):
        gains = [all_results[nl][method]["SNR_gain_dB"] for nl in noise_labels]
        ax2.bar(x[i] + i * width, gains, width, label=method, color=colors[i + 1], alpha=0.85)

    ax2.set_xticks(x)
    ax2.set_xticklabels(noise_labels, fontsize=8)
    ax2.set_ylabel("SNR Gain (dB)")
    ax2.set_title("SNR Improvement over NoFilter")
    ax2.legend(fontsize=7)
    ax2.grid(True, alpha=0.3, axis="y")

    plt.tight_layout()
    path = SAVE_DIR / f"{save_name}.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  图已保存: {path}")
    return str(path)


def plot_cheat_detection(profile_results, save_name="fig_cheat_detection"):
    """"作弊检测" 图: LSTM vs MeanBaseline 在不同轨迹上的对比

    如果 LSTM 和 MeanBaseline 差不多 → 记均值
    如果 LSTM 远好于 MeanBaseline → 真正去噪
    """
    profiles = list(profile_results.keys())
    lstm_rmse = [profile_results[p]["LSTM"]["RMSE"] for p in profiles]
    mb_rmse = [profile_results[p]["MeanBaseline (cheat)"]["RMSE"] for p in profiles]
    kf_rmse = [profile_results[p]["Kalman (Allan-R/Q)"]["RMSE"] for p in profiles]

    x = np.arange(len(profiles))
    width = 0.25

    fig, ax = plt.subplots(figsize=(10, 5))
    bars1 = ax.bar(x - width, lstm_rmse, width, label="LSTM", color="#2196F3", alpha=0.85)
    bars2 = ax.bar(x, kf_rmse, width, label="Kalman (Allan-R/Q)", color="#FF9800", alpha=0.85)
    bars3 = ax.bar(x + width, mb_rmse, width, label="MeanBaseline (memorizes mean)",
                   color="#F44336", alpha=0.7, hatch="//")

    # 标注 LSTM vs MeanBaseline 的改进倍数
    for i, (l, m) in enumerate(zip(lstm_rmse, mb_rmse)):
        ratio = m / (l + 1e-12)
        color = "#4CAF50" if ratio > 2 else "#F44336"
        ax.annotate(f"{ratio:.1f}×", (x[i] - width, l),
                    textcoords="offset points", xytext=(0, 8),
                    fontsize=8, ha="center", color=color, fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels(profiles, fontsize=8, rotation=15)
    ax.set_ylabel("RMSE (°/s)")
    ax.set_title("Cheat Detection: LSTM vs Mean-Memorization Baseline\n"
                 "(>2× improvement over MeanBaseline → genuine denoising)")
    ax.legend(fontsize=8)
    ax.grid(True, alpha=0.3, axis="y")

    plt.tight_layout()
    path = SAVE_DIR / f"{save_name}.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  图已保存: {path}")
    return str(path)


def plot_kalman_vs_lstm_scatter(exp_data, save_name="fig_kalman_vs_lstm"):
    """LSTM vs Kalman 散点图: 每个测试点的预测误差对比"""
    data = exp_data["data"]
    gt = data["gt"]
    lstm = data["lstm_pred"]
    kf = data["kf_allan_pred"]
    valid = data["valid"]

    lstm_err = (lstm - gt)[valid]
    kf_err = (kf - gt)[valid]

    # 下采样以避免散点过密
    step = max(1, len(lstm_err) // 2000)
    lstm_err_ds = lstm_err[::step]
    kf_err_ds = kf_err[::step]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4.5))

    # 散点图
    lim = max(np.abs(lstm_err_ds).max(), np.abs(kf_err_ds).max()) * 1.1
    ax1.scatter(kf_err_ds, lstm_err_ds, c="steelblue", alpha=0.4, s=8, edgecolors="none")
    ax1.plot([-lim, lim], [-lim, lim], "r--", linewidth=1, label="Equal error line")
    ax1.set_xlabel("Kalman Error (°/s)")
    ax1.set_ylabel("LSTM Error (°/s)")
    ax1.set_title("Error Comparison: LSTM vs Kalman\n(each point = one window)")
    ax1.set_xlim(-lim, lim)
    ax1.set_ylim(-lim, lim)
    ax1.legend(fontsize=7)
    ax1.grid(True, alpha=0.3)
    # 标注 LSTM 更好的点占比
    better_pct = 100 * np.mean(np.abs(lstm_err_ds) < np.abs(kf_err_ds))
    ax1.text(0.95, 0.05, f"LSTM better: {better_pct:.1f}%",
             transform=ax1.transAxes, ha="right", fontsize=9,
             bbox=dict(boxstyle="round", facecolor="wheat", alpha=0.5))

    # 误差分布直方图
    bins = np.linspace(-lim, lim, 60)
    ax2.hist(kf_err_ds, bins, alpha=0.5, label="Kalman", color="#FF9800", density=True)
    ax2.hist(lstm_err_ds, bins, alpha=0.5, label="LSTM", color="#2196F3", density=True)
    ax2.axvline(0, color="black", linewidth=0.5, linestyle="--")
    ax2.set_xlabel("Error (°/s)")
    ax2.set_ylabel("Density")
    ax2.set_title("Error Distribution")
    ax2.legend(fontsize=8)

    # 标注标准差
    from matplotlib.patches import FancyBboxPatch
    ax2.text(0.95, 0.90, f"Kalman σ={np.std(kf_err_ds):.3f}\nLSTM σ={np.std(lstm_err_ds):.3f}",
             transform=ax2.transAxes, ha="right", va="top", fontsize=8,
             bbox=dict(boxstyle="round", facecolor="white", alpha=0.7))

    plt.tight_layout()
    path = SAVE_DIR / f"{save_name}.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    plt.close(fig)
    print(f"  图已保存: {path}")
    return str(path)


# ====================================================================
# 第十一节: 生成论文用 LaTeX 表格
# ====================================================================

def generate_latex_table(results_dict, caption="Dynamic Simulation Results",
                          label="tab:dynamic_sim"):
    """将实验结果格式化为 LaTeX 表格"""
    lines = []
    lines.append("\\begin{table}[t]")
    lines.append("\\caption{" + caption + "}")
    lines.append("\\label{" + label + "}")
    lines.append("\\centering")
    lines.append("\\small")
    lines.append("\\begin{tabular}{lrrr}")
    lines.append("\\toprule")
    lines.append("\\textbf{Method} & \\textbf{RMSE (°/s)} & \\textbf{SNR Gain (dB)} & \\textbf{vs NoFilter} \\\\")
    lines.append("\\midrule")

    baseline_rmse = results_dict["NoFilter"]["RMSE"]
    for name in ["NoFilter", "Kalman (Empirical R/Q=100)", "Kalman (Allan-R/Q)",
                  "MeanBaseline (cheat)", "LSTM"]:
        if name not in results_dict:
            continue
        m = results_dict[name]
        rmse = m["RMSE"]
        snr = m.get("SNR_gain_dB", 0)
        ratio = baseline_rmse / (rmse + 1e-12)
        name_bold = f"\\textbf{{{name}}}" if name == "LSTM" else name
        lines.append(f"  {name_bold} & {rmse:.4f} & {snr:+.1f} & {ratio:.1f}$\\times$ \\\\")

    lines.append("\\bottomrule")
    lines.append("\\end{tabular}")
    lines.append("\\end{table}")
    return "\n".join(lines)


# ====================================================================
# 第十二节: 主入口
# ====================================================================

def main():
    import argparse
    parser = argparse.ArgumentParser(description="动态仿真验证 LSTM 去噪能力")
    parser.add_argument("--mode", type=str, default="full",
                        choices=["single", "noise_sweep", "profile_sweep", "full", "quick"],
                        help="运行模式")
    parser.add_argument("--profile", type=str, default="multi_sine",
                        help="运动轨迹类型")
    parser.add_argument("--duration", type=int, default=600,
                        help="信号时长 (秒)")
    parser.add_argument("--noise", type=str, default="MPU6050 (实测)",
                        help="噪声等级标签")
    args = parser.parse_args()

    print("=" * 60)
    print("动态仿真验证 — LSTM 去噪能力评估")
    print("=" * 60)
    print(f"  模式: {args.mode}")
    print(f"  Device: {'CUDA' if torch.cuda.is_available() else 'CPU'}")
    print(f"  保存目录: {SAVE_DIR}")

    if args.mode == "single" or args.mode == "quick":
        exp = run_single_experiment(args.profile, args.duration, args.noise)
        plot_time_domain_comparison(exp, f"dynamic_{args.profile}")
        plot_kalman_vs_lstm_scatter(exp, f"scatter_{args.profile}")
        # 打印 LaTeX 表格
        print("\n" + generate_latex_table(exp["results"],
              caption=f"Dynamic Simulation Results ({args.profile}, {args.noise})"))

    elif args.mode == "noise_sweep":
        results = run_noise_level_sweep(args.profile, args.duration)
        plot_noise_sweep_summary(results)

    elif args.mode == "profile_sweep":
        results = run_profile_sweep(args.noise, args.duration)
        plot_cheat_detection(results)

    elif args.mode == "full":
        # 完整流程: 单条轨迹 + 噪声扫参 + 轨迹扫参
        print("\n" + "=" * 60)
        print("Phase 1/3: 单轨迹详细分析")
        print("=" * 60)
        exp = run_single_experiment("multi_sine", 600, "MPU6050 (实测)")
        plot_time_domain_comparison(exp, "dynamic_multisine")
        plot_kalman_vs_lstm_scatter(exp, "scatter_multisine")
        print("\n" + generate_latex_table(exp["results"]))

        print("\n" + "=" * 60)
        print("Phase 2/3: 多噪声等级泛化")
        print("=" * 60)
        noise_results = run_noise_level_sweep("multi_sine", 300)
        plot_noise_sweep_summary(noise_results)

        print("\n" + "=" * 60)
        print("Phase 3/3: 多运动轨迹泛化 + 作弊检测")
        print("=" * 60)
        profile_results = run_profile_sweep("MPU6050 (实测)", 300)
        plot_cheat_detection(profile_results)

    print(f"\n所有结果已保存至: {SAVE_DIR}")


if __name__ == "__main__":
    main()
