"""IMU 深度去噪模型训练"""

import os
import sys
import torch
import torch.nn as nn
from torch.optim import AdamW
from torch.optim.lr_scheduler import CosineAnnealingLR
from torch.cuda.amp import GradScaler, autocast
import numpy as np
from tqdm import tqdm

from .config import TrainConfig as TC
from .dataset import create_dataloaders, STATIC_TRUE
from .models import create_model, count_parameters


# ---------- 通用训练函数 ----------
def train_one_epoch(model, loader, optimizer, criterion, scaler, device):
    model.train()
    total_loss, n = 0.0, 0
    pbar = tqdm(loader, desc="训练", leave=False)
    for x, y in pbar:
        x, y = x.to(device), y.to(device)
        optimizer.zero_grad()
        if scaler is not None:
            with autocast():
                pred = model(x)
                loss = criterion(pred, y)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
        else:
            pred = model(x)
            loss = criterion(pred, y)
            loss.backward()
            optimizer.step()
        total_loss += loss.item() * x.size(0)
        n += x.size(0)
        pbar.set_postfix(loss=f"{loss.item():.6f}")
    return total_loss / n


@torch.no_grad()
def evaluate(model, loader, criterion, device):
    model.eval()
    total_loss, n = 0.0, 0
    for x, y in tqdm(loader, desc="评估", leave=False):
        x, y = x.to(device), y.to(device)
        pred = model(x)
        total_loss += criterion(pred, y).item() * x.size(0)
        n += x.size(0)
    return total_loss / n


# ---------- 单通道训练 ----------
def train_channel(csv_path, channel, model_name="cnn",
                  save_dir="./checkpoints_deep"):
    # 固定随机种子，保证训练结果可复现（论文 51× 等结论依赖此）
    torch.manual_seed(42)
    np.random.seed(42)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(42)
        torch.backends.cudnn.deterministic = True
        torch.backends.cudnn.benchmark = False

    device = torch.device(TC.device if torch.cuda.is_available() else "cpu")
    print(f"\n{'='*60}")
    print(f"训练 channel={channel}  model={model_name}  device={device}")
    true_val = STATIC_TRUE[channel]
    print(f"  静态真值: {true_val}")
    print(f"{'='*60}")

    train_loader, test_loader, dataset = create_dataloaders(csv_path, channel)
    print(f"  训练样本: {len(train_loader.dataset)}  测试样本: {len(test_loader.dataset)}")
    print(f"  数据统计: mean={dataset.mean:.4f}  std={dataset.std:.4f}")

    model = create_model(model_name).to(device)
    print(f"  参数量: {count_parameters(model):,}")

    criterion = nn.MSELoss()
    optimizer = AdamW(model.parameters(), lr=TC.lr, weight_decay=TC.weight_decay)
    scheduler = CosineAnnealingLR(optimizer, T_max=TC.epochs)
    scaler = GradScaler() if TC.use_amp and device.type == "cuda" else None

    best_loss = float("inf")
    patience_counter = 0

    for epoch in range(TC.epochs):
        train_loss = train_one_epoch(model, train_loader, optimizer,
                                     criterion, scaler, device)
        test_loss = evaluate(model, test_loader, criterion, device)
        # 将归一化 loss 转换为物理单位 RMSE
        test_rmse = np.sqrt(test_loss) * dataset.std
        scheduler.step()

        print(f"Epoch {epoch+1:3d}/{TC.epochs}  "
              f"train_loss={train_loss:.6f}  test_loss={test_loss:.6f}  "
              f"RMSE={test_rmse:.4f}  lr={scheduler.get_last_lr()[0]:.2e}")

        if test_loss < best_loss:
            best_loss = test_loss
            patience_counter = 0
            os.makedirs(save_dir, exist_ok=True)
            ckpt = {
                "model_name": model_name,
                "channel": channel,
                "state_dict": model.state_dict(),
                "mean": dataset.mean,
                "std": dataset.std,
                "test_rmse": test_rmse,
            }
            torch.save(ckpt, os.path.join(save_dir, f"{channel}_{model_name}.pt"))
            print(f"  >>> 保存最佳模型 (RMSE={test_rmse:.4f})")
        else:
            patience_counter += 1
            if patience_counter >= TC.patience:
                print(f"  Early stopping at epoch {epoch+1}")
                break

    return best_loss, dataset.std


# ---------- 主入口 ----------
def main():
    import argparse
    parser = argparse.ArgumentParser(description="IMU 深度去噪训练")
    parser.add_argument("--csv", type=str,
                        default="../matlab/experiments/experiment1_static_2h.csv",
                        help="静态训练 CSV 路径")
    parser.add_argument("--dynamic_csv", type=str, default=None,
                        help="动态泛化测试 CSV 路径 (可选)")
    parser.add_argument("--channel", type=str, default="all",
                        help="通道名称 或 'all'")
    parser.add_argument("--model", type=str, default="cnn",
                        choices=["cnn", "lstm", "tcn"])
    parser.add_argument("--save_dir", type=str, default="./checkpoints_deep")
    args = parser.parse_args()

    channels_to_train = TC.channels if args.channel == "all" else [args.channel]

    results = {}
    for ch in channels_to_train:
        best, std = train_channel(args.csv, ch, args.model, args.save_dir)
        rmse = np.sqrt(best) * std
        results[ch] = rmse
        print(f"  >>> [{ch}] 静态测试 RMSE = {rmse:.4f} (物理单位)")

        # 动态泛化测试
        if args.dynamic_csv and os.path.exists(args.dynamic_csv):
            from .test_dynamic import run_dynamic_test
            ckpt_path = os.path.join(args.save_dir, f"{ch}_{args.model}.pt")
            if os.path.exists(ckpt_path):
                save_fig = os.path.join(args.save_dir, f"dynamic_{ch}_{args.model}.png")
                try:
                    dyn_result = run_dynamic_test(ckpt_path, args.dynamic_csv,
                                                  ch, save_path=save_fig)
                    print(f"  >>> [{ch}] 动态泛化: noise抑制={dyn_result['suppression_lstm']:.1f}x  "
                          f"保真度={dyn_result['fidelity']:.3f}")
                except Exception as e:
                    print(f"  >>> [{ch}] 动态测试跳过: {e}")

    if len(results) > 1:
        print(f"\n{'='*60}")
        print("训练汇总:")
        for ch, rmse in results.items():
            print(f"  {ch:15s}  静态RMSE = {rmse:.4f}")
        print(f"  平均 RMSE = {np.mean(list(results.values())):.4f}")


if __name__ == "__main__":
    main()
