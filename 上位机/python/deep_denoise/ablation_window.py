"""消融实验1: 窗口长度对 LSTM 去噪性能的影响 (gy_dps)"""
import os, sys, json, time
import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader

from .config import TrainConfig as TC
from .dataset import IMUDenoiseDataset
from .models import create_model, count_parameters

CSV_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..",
    "matlab", "experiments", "experiment1_static_2h.csv"))
SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints_deep")
CHANNEL = "gy_dps"
WINDOW_SIZES = [64, 128, 256]
N_REPEATS = 3  # 每个配置重复训练取均值


def train_one(window_size, seed):
    """训练一个 LSTM 模型并返回测试 RMSE"""
    torch.manual_seed(seed)
    np.random.seed(seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    dataset = IMUDenoiseDataset(CSV_PATH, CHANNEL, window_size=window_size, stride=window_size//2)
    n_total = len(dataset)
    n_test = int(n_total * 0.2)
    gap = window_size // (window_size // 2)
    n_train = n_total - n_test - gap

    train_ds = torch.utils.data.Subset(dataset, list(range(0, n_train)))
    test_ds = torch.utils.data.Subset(dataset, list(range(n_train + gap, n_total)))

    train_loader = DataLoader(train_ds, batch_size=TC.batch_size, shuffle=True, drop_last=True)
    test_loader = DataLoader(test_ds, batch_size=TC.batch_size, shuffle=False)

    model = create_model("lstm").to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=TC.lr, weight_decay=TC.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=TC.epochs)
    criterion = nn.MSELoss()

    best_test_loss = float("inf")
    patience = 0

    for epoch in range(TC.epochs):
        model.train()
        for x, y in train_loader:
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad()
            loss = criterion(model(x), y)
            loss.backward()
            optimizer.step()

        model.eval()
        test_loss, n = 0.0, 0
        with torch.no_grad():
            for x, y in test_loader:
                x, y = x.to(device), y.to(device)
                pred = model(x)
                test_loss += criterion(pred, y).item() * x.size(0)
                n += x.size(0)
        test_loss /= n
        scheduler.step()

        if test_loss < best_test_loss:
            best_test_loss = test_loss
            patience = 0
        else:
            patience += 1
            if patience >= TC.patience:
                break

    rmse = np.sqrt(best_test_loss) * dataset.std
    return rmse


def main():
    print("=" * 60)
    print(f"消融实验1: 窗口长度影响  channel={CHANNEL}")
    print(f"  window_sizes = {WINDOW_SIZES}  repeats = {N_REPEATS}")
    print("=" * 60)

    results = {}
    for ws in WINDOW_SIZES:
        rmses = []
        for r in range(N_REPEATS):
            t0 = time.time()
            rmse = train_one(ws, seed=42 + r)
            elapsed = time.time() - t0
            rmses.append(rmse)
            print(f"  ws={ws:3d}  run={r+1}/{N_REPEATS}  RMSE={rmse:.6f}  time={elapsed:.0f}s")

        mean_rmse = np.mean(rmses)
        std_rmse = np.std(rmses, ddof=1) if N_REPEATS > 1 else 0
        results[str(ws)] = {"mean": mean_rmse, "std": std_rmse, "values": rmses}
        print(f"  >>> ws={ws:3d}  RMSE = {mean_rmse:.6f} ± {std_rmse:.6f}")

    print("\n" + "=" * 60)
    print("结论:")
    best_ws = min(results, key=lambda k: results[k]["mean"])
    print(f"  最优窗口长度: {best_ws}")
    for ws, r in sorted(results.items()):
        print(f"  ws={ws:3s}  RMSE = {r['mean']:.6f} ± {r['std']:.6f}")

    out_path = os.path.join(SAVE_DIR, "ablation_window.json")
    json.dump({k: {"mean": v["mean"], "std": v["std"]} for k, v in results.items()},
              open(out_path, "w"), indent=2)
    print(f"  结果保存: {out_path}")
    return results


if __name__ == "__main__":
    main()
