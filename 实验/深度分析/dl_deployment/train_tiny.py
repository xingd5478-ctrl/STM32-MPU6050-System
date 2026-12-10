#!/usr/bin/env python3
"""
Train a micro CNN as a gyro BIAS EXTRACTOR — separating slow bias drift
from fast rotation + noise in a 32-frame (320ms) window.

KEY INSIGHT v2: Instead of predicting the ABSOLUTE bias (which requires
knowing where zero is — and varies per sensor unit), the model learns
to predict the WINDOW-CENTERED BIAS: the slow component of the signal.

Training strategy:
  1. Generate windows with: slow_bias(t) + fast_rotation(t) + arw_noise
  2. Label = slow_bias at window center (ground truth since we generate it)
  3. Mix static (bias only) and dynamic (bias + rotation) windows
  4. The model MUST learn to separate bias from rotation — it cannot
     just output a constant, because the "constant" changes per window.

ARCHITECTURE: 137 parameters, ~450 bytes INT8, ~300 MACs
  Conv1d(1→8,k=3) + ReLU → Conv1d(8→4,k=3) + ReLU → AvgPool → FC(4→1)
"""

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
import os, sys

# tqdm optional
try:
    from tqdm import tqdm
except ImportError:
    def tqdm(it, **kw): return it

import os
_PROJECT = os.path.dirname(os.path.abspath(__file__))
while not os.path.exists(os.path.join(_PROJECT, ".git")):
    _PROJECT = os.path.dirname(_PROJECT)
PROJECT = _PROJECT
OUT = os.path.join(PROJECT, "论文", "深度分析", "dl_deployment")
os.makedirs(OUT, exist_ok=True)

WINDOW, DT = 32, 0.01
EPOCHS, LR, BATCH = 80, 1e-3, 256
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


class MicroBiasCNN(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv1 = nn.Conv1d(1, 8, 3, padding=1, bias=True)
        self.conv2 = nn.Conv1d(8, 4, 3, padding=1, bias=True)
        self.fc = nn.Linear(4, 1, bias=True)

    def forward(self, x):
        x = F.relu(self.conv1(x))
        x = F.relu(self.conv2(x))
        x = F.adaptive_avg_pool1d(x, 1).squeeze(-1)
        return self.fc(x).squeeze(-1)


def generate_training_data(n_samples=40000):
    """
    Generate MIXED data: each window contains bias + optional rotation + noise.
    The label is the TRUE bias at the window center (known because we generate it).

    This forces the model to learn SEPARATION of bias from rotation,
    which generalizes to any sensor unit regardless of its absolute bias level.
    """
    np.random.seed(42)

    # MPU6050 X/Y axis noise (3x cleaner than Z, from paper data)
    arw_dps_per_sqrt_hz = 0.6   # X/Y ARW ≈ Z/10
    arw_std = arw_dps_per_sqrt_hz * np.sqrt(100)  # std at 100Hz

    windows, labels = [], []

    for _ in range(n_samples):
        # ----- Generate slow bias drift (Brownian motion) -----
        bias_drift_std = np.sqrt(DT) * 0.05  # ≈ 0.005 dps/sqrt(s)
        bias_walk = np.cumsum(np.random.randn(WINDOW + 100) * bias_drift_std)
        bias_walk += np.random.uniform(-2, 2)  # random offset
        bias = bias_walk[50:50 + WINDOW]  # take middle segment

        # ----- Generate fast rotation (random triangular pulses) -----
        rotation = np.zeros(WINDOW)
        n_pulses = np.random.randint(0, 4)  # 0-3 pulses per window
        for _ in range(n_pulses):
            dur = np.random.randint(4, 12)
            pos = np.random.randint(1, WINDOW - dur - 1)
            amp = np.random.choice([10, 20, 40, 80, 150])
            sign = np.random.choice([-1, 1])
            t = np.linspace(0, np.pi, dur)
            rotation[pos:pos + dur] += sign * amp * np.sin(t)

        # ----- ARW noise -----
        noise = np.random.randn(WINDOW) * arw_std

        # ----- Gyro signal = bias + rotation + noise -----
        gyro = bias + rotation + noise
        windows.append(gyro)
        # Label = bias at center of window (true slow component)
        labels.append(bias[WINDOW // 2])

    return np.array(windows, dtype=np.float32), np.array(labels, dtype=np.float32)


def add_real_static_data(windows, labels):
    """Mix in real MPU6050 static data windows."""
    csv_path = os.path.join(PROJECT, "实验", "实验数据", "1、2",
                            "experiment1_static_2h.csv")
    try:
        data = np.genfromtxt(csv_path, delimiter=',', names=True, encoding='utf-8')
        gx = data['gx_dps']  # X-axis gyro
        gy = data['gy_dps']  # Y-axis gyro
        gz = data['gz_dps']  # Z-axis gyro
        print(f"  Real data: {len(gx)} frames per axis")
    except:
        print("  Real data not available, using fully synthetic")
        return windows, labels

    real_w, real_l = [], []
    for arr in [gx, gy, gz]:
        arr = arr[np.isfinite(arr)]
        n = len(arr)
        # Bias label = 500-frame centered trimmed mean (~5 seconds of averaging)
        stride = n // 4000
        for idx in range(0, n - WINDOW, stride):
            win = arr[idx:idx + WINDOW]
            lo = max(0, idx - 250)
            hi = min(n, idx + WINDOW + 250)
            # Robust bias: trim extremes, take mean
            ctx = arr[lo:hi]
            ctx_sorted = np.sort(ctx)
            trim_n = len(ctx_sorted) // 5
            bias = np.mean(ctx_sorted[trim_n:-trim_n]) if trim_n > 0 else np.mean(ctx)
            real_w.append(win)
            real_l.append(bias)
        print(f"    Real: {len(real_w)} windows")

    if len(real_w) > 0:
        real_w = np.array(real_w, dtype=np.float32)
        real_l = np.array(real_l, dtype=np.float32)
        # Downsample to match synthetic
        if len(real_w) > 15000:
            idx = np.random.choice(len(real_w), 15000, replace=False)
            real_w, real_l = real_w[idx], real_l[idx]
        windows = np.concatenate([windows, real_w])
        labels = np.concatenate([labels, real_l])

    return windows, labels


def main():
    print("=" * 60)
    print("Micro CNN Bias Extractor — Training (v2)")
    print("=" * 60)

    # 1. Generate data
    print("\n[1] Generating training data...")
    windows, labels = generate_training_data(35000)
    windows, labels = add_real_static_data(windows, labels)
    print(f"  Total: {len(windows)} (window, bias_label) pairs")

    # 2. Normalize (zero-mean, unit-variance on INPUT)
    win_mean = float(np.mean(windows))
    win_std = float(np.std(windows)) + 1e-8

    # Normalize inputs
    x_norm = (windows - win_mean) / win_std
    # Normalize labels (same transform — the bias is in the same space as input)
    y_norm = (labels - win_mean) / win_std

    # 3. Train/test split
    n_test = int(0.2 * len(windows))
    x_train = torch.tensor(x_norm[:-n_test], dtype=torch.float32).unsqueeze(1)
    y_train = torch.tensor(y_norm[:-n_test], dtype=torch.float32)
    x_test = torch.tensor(x_norm[-n_test:], dtype=torch.float32).unsqueeze(1)
    y_test = torch.tensor(y_norm[-n_test:], dtype=torch.float32)

    train_ds = torch.utils.data.TensorDataset(x_train, y_train)
    test_ds = torch.utils.data.TensorDataset(x_test, y_test)
    train_loader = torch.utils.data.DataLoader(train_ds, batch_size=BATCH, shuffle=True, drop_last=True)
    test_loader = torch.utils.data.DataLoader(test_ds, batch_size=BATCH)

    print(f"  Train: {len(x_train)}  Test: {len(x_test)}")
    print(f"  Norm: mean={win_mean:.4f}  std={win_std:.4f}")

    # 4. Model
    model = MicroBiasCNN().to(DEVICE)
    n_params = sum(p.numel() for p in model.parameters())
    print(f"\n[2] Model: {n_params} parameters on {DEVICE}")

    # 5. Train
    criterion = nn.MSELoss()
    optimizer = AdamW(model.parameters(), lr=LR, weight_decay=1e-5)
    scheduler = CosineAnnealingLR(optimizer, T_max=EPOCHS)

    best_loss = float("inf")
    best_state = None
    patience, patience_limit = 0, 15

    print(f"\n[3] Training ({EPOCHS} epochs)...")
    for epoch in range(EPOCHS):
        model.train()
        train_loss, n = 0.0, 0
        for x, y in train_loader:
            x, y = x.to(DEVICE), y.to(DEVICE)
            optimizer.zero_grad()
            loss = criterion(model(x), y)
            loss.backward()
            optimizer.step()
            train_loss += loss.item() * x.size(0)
            n += x.size(0)
        train_loss /= n
        scheduler.step()

        model.eval()
        test_loss, test_n = 0.0, 0
        with torch.no_grad():
            for x, y in test_loader:
                x, y = x.to(DEVICE), y.to(DEVICE)
                test_loss += criterion(model(x), y).item() * x.size(0)
                test_n += x.size(0)
        test_loss /= test_n
        test_rmse = np.sqrt(test_loss) * win_std

        improved = test_loss < best_loss
        if improved:
            best_loss = test_loss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            patience = 0
        else:
            patience += 1

        if epoch % 5 == 0 or improved:
            star = " *" if improved else ""
            print(f"  Epoch {epoch+1:3d}  test_rmse={test_rmse:.4f} dps{star}")

        if patience >= patience_limit:
            print(f"  Early stop at epoch {epoch+1}")
            break

    # 6. Save
    model.load_state_dict(best_state)
    final_rmse = np.sqrt(best_loss) * win_std
    ckpt = {
        "state_dict": best_state,
        "win_size": WINDOW,
        "data_mean": win_mean,
        "data_std": win_std,
        "test_rmse_dps": final_rmse,
        "n_params": n_params,
    }
    ckpt_path = os.path.join(OUT, "micro_bias_cnn.pt")
    torch.save(ckpt, ckpt_path)
    print(f"\n[4] Saved: {ckpt_path}")
    print(f"  Final bias RMSE (test): {final_rmse:.4f} dps")
    print(f"  Parameters: {n_params}")
    print(f"  Memory (INT8): ~{n_params + 13} bytes weights + biases")
    print("\nDone.")


if __name__ == "__main__":
    main()
