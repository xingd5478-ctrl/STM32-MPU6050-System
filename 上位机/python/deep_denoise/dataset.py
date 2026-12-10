"""IMU 去噪数据集 — 从 CSV 加载、滑动窗口切分、归一化"""

import os
import numpy as np
import torch
from torch.utils.data import Dataset, DataLoader

from .config import TrainConfig


# 各通道的静态真值 (静止水平放置时)
STATIC_TRUE = {
    "gx_dps": 0.0, "gy_dps": 0.0, "gz_dps": 0.0,
    "ax_mg": 0.0, "ay_mg": 0.0, "az_mg": 1000.0,  # +1g = 1000 mg
    "pitch_deg": 0.0, "roll_deg": 0.0, "yaw_deg": 0.0,
}

# 需要从其他列推导的通道
DERIVED_CHANNELS = {
    "pitch_deg": {
        "source_cols": ["ax_g", "ay_g", "az_g"],
        "compute": lambda ax, ay, az: np.degrees(np.arctan2(ay, np.sqrt(ax**2 + az**2))),
    },
    "roll_deg": {
        "source_cols": ["ax_g", "ay_g", "az_g"],
        "compute": lambda ax, ay, az: np.degrees(np.arctan2(-ax, az)),
    },
}

# 静态 CSV 列名映射 (experiment1_static_2h.csv)
STATIC_COLS = ["time", "frame", "ax_raw", "ay_raw", "az_raw",
               "gx_raw", "gy_raw", "gz_raw",
               "ax_g", "ay_g", "az_g",
               "gx_dps", "gy_dps", "gz_dps", "crc_ok"]

# channel → (csv_column, scale_factor) 映射
CHANNEL_MAP = {
    "gx_dps": ("gx_dps", 1.0),
    "gy_dps": ("gy_dps", 1.0),
    "gz_dps": ("gz_dps", 1.0),
    "ax_mg":  ("ax_g", 1000.0),   # g → mg
    "ay_mg":  ("ay_g", 1000.0),
    "az_mg":  ("az_g", 1000.0),
    # pitch/roll/yaw 不在静态 CSV 中, 需要通过计算获取
}


def _col_index(col_name):
    """返回 channel 在静态 CSV 中的列索引"""
    csv_col, _ = CHANNEL_MAP.get(col_name, (col_name, 1.0))
    idx = STATIC_COLS.index(csv_col)
    return idx


class IMUDenoiseDataset(Dataset):
    """
    从静态 CSV 构建 (noisy_window, clean_value) 样本对.
    noisy_window: [window_size] — 带噪原始传感器值
    clean_value: scalar — 已知的静态真值 (gyro=0, accel=±1g 等)
    """

    def __init__(self, csv_path, channel, window_size=128, stride=64):
        self.channel = channel
        self.window_size = window_size
        self.true_value = STATIC_TRUE[channel]
        _, self.scale = CHANNEL_MAP.get(channel, (channel, 1.0))

        # 读取 CSV
        print(f"  加载 {os.path.basename(csv_path)} → channel={channel} ...")

        if channel in DERIVED_CHANNELS:
            # 推导通道: 从源列计算
            data = self._load_derived(csv_path, channel)
            self.scale = 1.0  # 推导值已是物理单位
        else:
            try:
                data = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                                  usecols=_col_index(channel), dtype=np.float32)
            except (StopIteration, IndexError):
                data = self._load_large_csv(csv_path)
            # 缩放 (e.g. g → mg: ×1000)
            data = data * self.scale

        # 剔除 NaN / Inf 和明显异常值
        data = data[np.isfinite(data)]
        if channel.startswith("g"):  # 陀螺仪: 静态值应在 ±250 dps 内
            data = np.clip(data, -250, 250)
        elif channel.startswith("a"):  # 加速度: ±4g 内
            data = np.clip(data, -4000, 4000)
        else:  # 角度: ±180°
            data = np.clip(data, -180, 180)

        # 全局统计用于输入归一化
        self.mean = float(np.mean(data))
        self.std = float(np.std(data)) + 1e-8

        # 构建滑动窗口
        n_windows = max(0, (len(data) - window_size) // stride + 1)
        self.windows = np.zeros((n_windows, window_size), dtype=np.float32)
        for i in range(n_windows):
            start = i * stride
            self.windows[i] = data[start:start + window_size]

    def _load_large_csv(self, csv_path):
        """分段读取大 CSV 文件"""
        col_idx = _col_index(self.channel)
        chunks = []
        chunk_size = 500_000
        with open(csv_path, "r") as f:
            f.readline()  # skip header
            while True:
                lines = [f.readline() for _ in range(chunk_size)]
                lines = [l for l in lines if l]
                if not lines:
                    break
                for line in lines:
                    try:
                        chunks.append(float(line.split(",")[col_idx]))
                    except (ValueError, IndexError):
                        continue
        return np.array(chunks, dtype=np.float32)

    def _load_derived(self, csv_path, channel):
        """从原始列计算推导通道 (e.g. ax_g,ay_g,az_g → pitch_deg)"""
        info = DERIVED_CHANNELS[channel]
        src_indices = [STATIC_COLS.index(c) for c in info["source_cols"]]
        compute_fn = info["compute"]

        # 加载源列
        src_data = np.loadtxt(csv_path, delimiter=",", skiprows=1,
                              usecols=src_indices, dtype=np.float32)
        if src_data.ndim == 1:
            src_data = src_data.reshape(-1, 1)
        cols = [src_data[:, i] for i in range(len(src_indices))]
        return compute_fn(*cols)

    def __len__(self):
        return len(self.windows)

    def __getitem__(self, idx):
        window = self.windows[idx]
        # 归一化输入
        window_norm = (window - self.mean) / self.std
        # 归一化真值
        target_norm = (self.true_value - self.mean) / self.std
        return (torch.tensor(window_norm, dtype=torch.float32).unsqueeze(0),
                torch.tensor(target_norm, dtype=torch.float32))

    def denormalize(self, val):
        """将归一化值还原到物理单位"""
        return val * self.std + self.mean


def create_dataloaders(csv_path, channel):
    """返回 train/test dataloader — 按时间轴切分, 避免数据泄露"""
    dataset = IMUDenoiseDataset(csv_path, channel,
                                window_size=TrainConfig.window_size,
                                stride=TrainConfig.stride)
    # 时序分割: 前80%时间用于训练, 后20%时间用于测试
    # 窗口按时间顺序排列, 绝不随机打乱 train/test 边界
    # 边界插入 gap_windows 个窗口的间隙，保证零数据重叠
    n_total = len(dataset)
    n_test = int(n_total * TrainConfig.test_split)
    gap_windows = dataset.window_size // TrainConfig.stride  # 确保 train/test 无数据重叠
    n_train = n_total - n_test - gap_windows
    train_indices = list(range(0, n_train))
    test_indices = list(range(n_train + gap_windows, n_total))
    train_ds = torch.utils.data.Subset(dataset, train_indices)
    test_ds = torch.utils.data.Subset(dataset, test_indices)
    train_loader = DataLoader(train_ds, batch_size=TrainConfig.batch_size,
                              shuffle=True, num_workers=TrainConfig.num_workers,
                              pin_memory=True, drop_last=True)
    test_loader = DataLoader(test_ds, batch_size=TrainConfig.batch_size,
                             shuffle=False, num_workers=TrainConfig.num_workers,
                             pin_memory=True)
    return train_loader, test_loader, dataset
