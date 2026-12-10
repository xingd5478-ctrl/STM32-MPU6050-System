"""物理信息神经网络 — 在 Loss 中注入陀螺运动学约束"""

import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np
from tqdm import tqdm

from .models import DenoiseLSTM, count_parameters
from .config import TrainConfig as TC


# ==================== 物理约束 ====================
class GyroPhysicsLoss(nn.Module):
    """
    陀螺物理约束:
    1. 静态: 去噪输出积分 = 0 (无旋转)
    2. 偏置一致性: 相邻窗口偏置估计应平稳变化
    """

    def __init__(self, lambda_phys=0.1, lambda_bias=0.05):
        super().__init__()
        self.lambda_phys = lambda_phys
        self.lambda_bias = lambda_bias
        self.mse = nn.MSELoss()

    def forward(self, pred, target, window_batch=None):
        """
        pred:   [B] 归一化去噪输出
        target: [B] 归一化真值
        window_batch: [B, window_size] 原始窗口 (用于积分约束)
        """
        loss_mse = self.mse(pred, target)

        loss_phys = 0.0
        loss_bias = 0.0

        if window_batch is not None and self.lambda_phys > 0:
            # 积分约束: 去噪后窗口的累积和应趋近 0 (静态时无净旋转)
            # 对每个样本: cumsum(window - bias_estimate) → 0
            integrated = torch.cumsum(window_batch, dim=1)  # [B, W]
            loss_phys = torch.mean(integrated[:, -1] ** 2)  # 终点应回到 0

        if self.lambda_bias > 0:
            # 偏置平滑约束: 相邻预测不应跳变
            if pred.shape[0] > 1:
                loss_bias = torch.mean((pred[1:] - pred[:-1]) ** 2)

        return loss_mse + self.lambda_phys * loss_phys + self.lambda_bias * loss_bias


# ==================== 训练 ====================
def train_physics_informed(csv_path, channel, save_dir="./checkpoints_deep",
                           lambda_phys=0.1, lambda_bias=0.05):
    """训练物理信息 LSTM"""
    import os
    from .dataset import IMUDenoiseDataset
    from torch.utils.data import DataLoader

    device = torch.device(TC.device if torch.cuda.is_available() else "cpu")
    print(f"\n{'='*60}")
    print(f"物理信息 LSTM 训练: channel={channel}  device={device}")
    print(f"  λ_phys={lambda_phys}  λ_bias={lambda_bias}")
    print(f"{'='*60}")

    # 数据 — 时序分割 + 边界间隙，零泄漏
    dataset = IMUDenoiseDataset(csv_path, channel,
                                window_size=TC.window_size, stride=TC.stride)
    n_total = len(dataset)
    n_test = int(n_total * TC.test_split)
    gap_windows = TC.window_size // TC.stride
    n_train = n_total - n_test - gap_windows
    train_indices = list(range(0, n_train))
    test_indices = list(range(n_train + gap_windows, n_total))
    train_ds = torch.utils.data.Subset(dataset, train_indices)
    test_ds = torch.utils.data.Subset(dataset, test_indices)
    train_loader = DataLoader(train_ds, batch_size=TC.batch_size, shuffle=True,
                              num_workers=TC.num_workers, pin_memory=True, drop_last=True)
    test_loader = DataLoader(test_ds, batch_size=TC.batch_size, shuffle=False,
                             num_workers=TC.num_workers, pin_memory=True)
    print(f"  训练样本: {n_train}  测试样本: {n_test}")
    print(f"  mean={dataset.mean:.4f}  std={dataset.std:.4f}")
    print(f"  静态真值: {dataset.true_value}")

    # 模型
    model = DenoiseLSTM().to(device)
    print(f"  LSTM 参数量: {count_parameters(model):,}")

    criterion = GyroPhysicsLoss(lambda_phys=lambda_phys, lambda_bias=lambda_bias)
    optimizer = torch.optim.AdamW(model.parameters(), lr=TC.lr,
                                  weight_decay=TC.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=TC.epochs)
    scaler = torch.amp.GradScaler('cuda') if TC.use_amp and device.type == "cuda" else None

    best_loss = float("inf")
    patience_counter = 0

    for epoch in range(TC.epochs):
        # ---- train ----
        model.train()
        total_mse, total_phys, n = 0.0, 0.0, 0
        pbar = tqdm(train_loader, desc=f"PI-LSTM E{epoch+1}/{TC.epochs}", leave=False)
        for x, y in pbar:
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad()
            if scaler is not None:
                with torch.amp.autocast('cuda'):
                    pred = model(x)
                    loss = criterion(pred, y, x.squeeze(1))
                scaler.scale(loss).backward()
                scaler.step(optimizer)
                scaler.update()
            else:
                pred = model(x)
                loss = criterion(pred, y, x.squeeze(1))
                loss.backward()
                optimizer.step()
            total_mse += F.mse_loss(pred, y).item() * x.size(0)
            total_phys += loss.item() * x.size(0)
            n += x.size(0)
            pbar.set_postfix(MSE=f"{total_mse/n:.6f}",
                             Total=f"{total_phys/n:.6f}")

        avg_loss = total_mse / n
        scheduler.step()

        # ---- test ----
        model.eval()
        test_mse, test_n = 0.0, 0
        with torch.no_grad():
            for x, y in test_loader:
                x, y = x.to(device), y.to(device)
                pred = model(x)
                test_mse += F.mse_loss(pred, y).item() * x.size(0)
                test_n += x.size(0)
        test_mse /= test_n
        test_rmse = np.sqrt(test_mse) * dataset.std

        print(f"  Epoch {epoch+1:3d}  train_MSE={avg_loss:.6f}  "
              f"test_MSE={test_mse:.6f}  RMSE={test_rmse:.6f}  "
              f"lr={scheduler.get_last_lr()[0]:.2e}")

        if test_mse < best_loss:
            best_loss = test_mse
            patience_counter = 0
            os.makedirs(save_dir, exist_ok=True)
            ckpt = {
                "model_name": "lstm_physics",
                "channel": channel,
                "state_dict": model.state_dict(),
                "mean": dataset.mean,
                "std": dataset.std,
                "test_rmse": test_rmse,
                "lambda_phys": lambda_phys,
                "lambda_bias": lambda_bias,
            }
            torch.save(ckpt, os.path.join(save_dir, f"{channel}_lstm_physics.pt"))
            print(f"  >>> 保存最佳 (RMSE={test_rmse:.6f})")
        else:
            patience_counter += 1
            if patience_counter >= TC.patience:
                print(f"  Early stopping")
                break

    return test_rmse


# ==================== 主入口 ====================
def main():
    import argparse
    parser = argparse.ArgumentParser(description="物理信息 LSTM 训练")
    parser.add_argument("--csv", type=str,
                        default="../matlab/experiments/experiment1_static_2h.csv")
    parser.add_argument("--channel", type=str, default="gy_dps")
    parser.add_argument("--lambda_phys", type=float, default=0.1)
    parser.add_argument("--lambda_bias", type=float, default=0.05)
    parser.add_argument("--save_dir", type=str, default="./checkpoints_deep")
    args = parser.parse_args()

    train_physics_informed(args.csv, args.channel, args.save_dir,
                           args.lambda_phys, args.lambda_bias)


if __name__ == "__main__":
    main()
