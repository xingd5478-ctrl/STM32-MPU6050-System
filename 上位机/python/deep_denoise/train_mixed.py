"""混合训练: 静态 + 动态数据 → 提升动态泛化"""

import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader
import os, sys

from .models import create_model, count_parameters
from .config import TrainConfig as TC
from .dataset import IMUDenoiseDataset, DERIVED_CHANNELS, CHANNEL_MAP, STATIC_COLS


class MixedDataset(torch.utils.data.Dataset):
    """混合静态(目标=0) + 动态(目标=Kalman伪真值)数据"""

    def __init__(self, static_csv, dynamic_csv, channel,
                 window_size=128, stride=64, dynamic_ratio=0.2):
        self.window_size = window_size
        self.channel = channel

        # 加载静态数据
        print("加载静态数据...")
        static_ds = IMUDenoiseDataset(static_csv, channel, window_size, stride)
        self.mean = static_ds.mean
        self.std = static_ds.std
        n_dynamic = int(len(static_ds) * dynamic_ratio)
        n_static = len(static_ds)

        # 加载动态数据
        print(f"加载动态数据...")
        dyn_signal = self._load_dynamic(dynamic_csv, channel)
        dyn_signal = dyn_signal[np.isfinite(dyn_signal)]
        n_dyn_windows = max(0, (len(dyn_signal) - window_size) // stride + 1)

        # 构建静态窗口 (输入=噪声, 目标=0)
        self.data = []
        for i in range(n_static):
            win, target_norm = static_ds[i]
            self.data.append((win, target_norm, "static"))

        # 构建动态窗口 (输入=噪声, 目标=信号本身 — 自编码去噪)
        for i in range(min(n_dynamic, n_dyn_windows)):
            start = i * stride
            win_raw = dyn_signal[start:start + window_size]
            center_val = win_raw[len(win_raw) // 2]
            win_norm = (win_raw - self.mean) / self.std
            target_norm = (center_val - self.mean) / self.std
            self.data.append((
                torch.tensor(win_norm, dtype=torch.float32).unsqueeze(0),
                torch.tensor(target_norm, dtype=torch.float32),
                "dynamic"
            ))

        # 打乱
        np.random.seed(42)
        idx = np.random.permutation(len(self.data))
        self.data = [self.data[i] for i in idx]

        n_s = sum(1 for _, _, t in self.data if t == "static")
        n_d = sum(1 for _, _, t in self.data if t == "dynamic")
        print(f"Mixed dataset: {n_s} static + {n_d} dynamic = {len(self.data)} total")
        print(f"  mean={self.mean:.4f}  std={self.std:.4f}")

    def _load_dynamic(self, csv_path, channel):
        if channel in DERIVED_CHANNELS:
            info = DERIVED_CHANNELS[channel]
            src_idx = [STATIC_COLS.index(c) for c in info["source_cols"]]
            src = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                             usecols=src_idx, dtype=np.float32)
            if src.ndim == 1: src = src.reshape(-1, 1)
            return info["compute"](*[src[:, i] for i in range(len(src_idx))])
        csv_col, scale = CHANNEL_MAP.get(channel, (channel, 1.0))
        col_idx = STATIC_COLS.index(csv_col)
        data = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                          usecols=col_idx, dtype=np.float32) * scale
        return data

    def __len__(self):
        return len(self.data)

    def __getitem__(self, idx):
        win, target, _ = self.data[idx]
        return win, target


def train_mixed(static_csv, dynamic_csv, channel,
                save_dir="./checkpoints_deep", epochs=30):
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"\n{'='*60}")
    print(f"混合训练: {channel}  device={device}")
    print(f"{'='*60}")

    dataset = MixedDataset(static_csv, dynamic_csv, channel,
                           window_size=TC.window_size, stride=TC.stride)
    # 时序分割: 训练用全部静态 + 前80%动态, 测试用后20%动态
    # 边界留 gap 避免窗口重叠泄漏
    static_indices = [i for i, (_, _, t) in enumerate(dataset.data) if t == "static"]
    dynamic_indices = [i for i, (_, _, t) in enumerate(dataset.data) if t == "dynamic"]
    n_dyn_test = max(1, int(len(dynamic_indices) * 0.2))
    gap = max(1, dataset.window_size // TC.stride)
    test_indices = dynamic_indices[-n_dyn_test:]  # 最后20%的动态窗口
    train_indices = static_indices + dynamic_indices[:-n_dyn_test - gap]
    train_ds = torch.utils.data.Subset(dataset, train_indices)
    test_ds = torch.utils.data.Subset(dataset, test_indices)

    train_loader = DataLoader(train_ds, batch_size=TC.batch_size, shuffle=True,
                              num_workers=TC.num_workers, pin_memory=True, drop_last=True)
    test_loader = DataLoader(test_ds, batch_size=TC.batch_size, shuffle=False,
                             num_workers=TC.num_workers, pin_memory=True)

    model = create_model("lstm").to(device)
    print(f"LSTM params: {count_parameters(model):,}")

    optimizer = torch.optim.AdamW(model.parameters(), lr=TC.lr, weight_decay=TC.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=epochs)
    scaler = torch.amp.GradScaler('cuda') if device.type == "cuda" else None

    best_loss = float("inf")
    patience_counter = 0

    for epoch in range(epochs):
        model.train()
        total_loss, n = 0.0, 0
        for x, y in train_loader:
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad()
            if scaler is not None:
                with torch.amp.autocast('cuda'):
                    pred = model(x)
                    loss = F.mse_loss(pred, y)
                scaler.scale(loss).backward()
                scaler.step(optimizer)
                scaler.update()
            else:
                pred = model(x)
                loss = F.mse_loss(pred, y)
                loss.backward()
                optimizer.step()
            total_loss += loss.item() * x.size(0)
            n += x.size(0)

        train_loss = total_loss / n
        scheduler.step()

        # test
        model.eval()
        test_loss, test_n = 0.0, 0
        with torch.no_grad():
            for x, y in test_loader:
                x, y = x.to(device), y.to(device)
                pred = model(x)
                test_loss += F.mse_loss(pred, y).item() * x.size(0)
                test_n += x.size(0)
        test_loss /= test_n
        test_rmse = np.sqrt(test_loss) * dataset.std

        print(f"Epoch {epoch+1:3d}/{epochs}  train_loss={train_loss:.6f}  "
              f"test_loss={test_loss:.6f}  RMSE={test_rmse:.6f}  "
              f"lr={scheduler.get_last_lr()[0]:.2e}")

        if test_loss < best_loss:
            best_loss = test_loss
            patience_counter = 0
            os.makedirs(save_dir, exist_ok=True)
            ckpt = {
                "model_name": "lstm",
                "channel": f"{channel}_mixed",
                "state_dict": model.state_dict(),
                "mean": dataset.mean,
                "std": dataset.std,
                "test_rmse": test_rmse,
            }
            fname = f"{channel}_lstm_mixed.pt"
            torch.save(ckpt, os.path.join(save_dir, fname))
            print(f"  >>> Saved: {fname} (RMSE={test_rmse:.6f})")
        else:
            patience_counter += 1
            if patience_counter >= TC.patience:
                print(f"  Early stopping")
                break

    return test_rmse


def main():
    import argparse
    parser = argparse.ArgumentParser(description="混合训练")
    parser.add_argument("--static_csv", type=str,
                        default="../matlab/experiments/experiment1_static_2h.csv")
    parser.add_argument("--dynamic_csv", type=str,
                        default="./recordings/mpu6050_20260519_223935.csv")
    parser.add_argument("--channel", type=str, default="pitch_deg")
    parser.add_argument("--save_dir", type=str, default="./checkpoints_deep")
    parser.add_argument("--epochs", type=int, default=30)
    args = parser.parse_args()

    train_mixed(args.static_csv, args.dynamic_csv, args.channel,
                args.save_dir, args.epochs)


if __name__ == "__main__":
    main()
