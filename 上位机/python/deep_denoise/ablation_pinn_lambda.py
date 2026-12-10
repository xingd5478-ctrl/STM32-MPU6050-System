"""消融实验2: 物理约束权重 λ 对 LSTM-Physics 的影响 (gy_dps)"""
import os, sys, json, time
import numpy as np
import torch
import torch.nn.functional as F
from torch.utils.data import DataLoader

from .config import TrainConfig as TC
from .dataset import IMUDenoiseDataset, STATIC_TRUE
from .models import DenoiseLSTM, count_parameters
from .physics_informed import GyroPhysicsLoss

CSV_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..",
    "matlab", "experiments", "experiment1_static_2h.csv"))
SAVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "checkpoints_deep")
CHANNEL = "gy_dps"
LAMBDA_VALUES = [0.0, 0.01, 0.05, 0.1, 0.5, 1.0]  # λ=0 即 vanilla LSTM


def train_one(lambda_val):
    """训练一个 LSTM-Physics 模型"""
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    dataset = IMUDenoiseDataset(CSV_PATH, CHANNEL, window_size=TC.window_size, stride=TC.stride)

    n_total = len(dataset)
    n_test = int(n_total * TC.test_split)
    gap = TC.window_size // TC.stride
    n_train = n_total - n_test - gap

    train_ds = torch.utils.data.Subset(dataset, list(range(0, n_train)))
    test_ds = torch.utils.data.Subset(dataset, list(range(n_train + gap, n_total)))
    train_loader = DataLoader(train_ds, batch_size=TC.batch_size, shuffle=True, drop_last=True)
    test_loader = DataLoader(test_ds, batch_size=TC.batch_size, shuffle=False)

    model = DenoiseLSTM().to(device)
    criterion = GyroPhysicsLoss(lambda_phys=lambda_val, lambda_bias=lambda_val * 0.5)
    optimizer = torch.optim.AdamW(model.parameters(), lr=TC.lr, weight_decay=TC.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=TC.epochs)

    best_test_mse = float("inf")
    patience = 0

    for epoch in range(TC.epochs):
        model.train()
        for x, y in train_loader:
            x, y = x.to(device), y.to(device)
            optimizer.zero_grad()
            pred = model(x)
            loss = criterion(pred, y, x.squeeze(1))
            loss.backward()
            optimizer.step()

        model.eval()
        test_mse, n = 0.0, 0
        with torch.no_grad():
            for x, y in test_loader:
                x, y = x.to(device), y.to(device)
                pred = model(x)
                test_mse += F.mse_loss(pred, y).item() * x.size(0)
                n += x.size(0)
        test_mse /= n
        scheduler.step()

        if test_mse < best_test_mse:
            best_test_mse = test_mse
            patience = 0
        else:
            patience += 1
            if patience >= TC.patience:
                break

    rmse = np.sqrt(best_test_mse) * dataset.std
    return rmse


def main():
    print("=" * 60)
    print(f"消融实验2: 物理约束权重影响  channel={CHANNEL}")
    print(f"  λ 值 = {LAMBDA_VALUES}")
    print("=" * 60)

    results = {}
    for lam in LAMBDA_VALUES:
        t0 = time.time()
        rmse = train_one(lam)
        elapsed = time.time() - t0
        results[str(lam)] = rmse
        label = "vanilla LSTM" if lam == 0.0 else f"λ={lam}"
        print(f"  {label:20s}  RMSE={rmse:.6f}  time={elapsed:.0f}s")

    # 最优
    best_lam = min(results, key=results.get)
    vanilla_rmse = results["0.0"]

    print("\n" + "=" * 60)
    print("结论:")
    print(f"  Vanilla LSTM RMSE: {vanilla_rmse:.6f}")
    for lam, rmse in sorted(results.items(), key=lambda x: float(x[0])):
        delta = (vanilla_rmse - rmse) / vanilla_rmse * 100
        label = "vanilla" if float(lam) == 0 else f"λ={lam}"
        print(f"  {label:15s}  RMSE={rmse:.6f}  Δ={delta:+.1f}%")
    print(f"  最优 λ = {best_lam}")

    out_path = os.path.join(SAVE_DIR, "ablation_pinn_lambda.json")
    json.dump(results, open(out_path, "w"), indent=2)
    print(f"  结果保存: {out_path}")
    return results


if __name__ == "__main__":
    main()
