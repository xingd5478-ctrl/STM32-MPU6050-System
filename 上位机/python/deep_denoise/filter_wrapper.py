"""将 PyTorch 去噪模型包装为 BaseFilter 接口，无缝接入 GUI"""

import sys
import os
import numpy as np
import torch
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from filters import BaseFilter

from .config import TrainConfig
from .models import create_model


class DeepFilter(BaseFilter):
    """
    深度去噪滤波器 — 实现 BaseFilter 接口.
    用法与 KalmanFilter / ButterworthFilter 完全一致:

        df = DeepFilter("checkpoints/gy_dps_cnn.pt")
        clean = df.filter(noisy_value)
        df.reset()
    """

    def __init__(self, checkpoint_path, device=None):
        super().__init__()
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        ckpt = torch.load(checkpoint_path, map_location=self.device, weights_only=False)
        self.model_name = ckpt["model_name"]
        self.channel = ckpt["channel"]
        self.mean = ckpt["mean"]
        self.std = ckpt["std"]

        self.model = create_model(self.model_name).to(self.device)
        self.model.load_state_dict(ckpt["state_dict"])
        self.model.eval()

        self.window_size = TrainConfig.window_size
        self.buffer = deque(maxlen=self.window_size)
        self._counter = 0  # 用于决定输出与窗口中心对齐

    def reset(self):
        self.buffer.clear()
        self._counter = 0

    def filter(self, x):
        """单值输入 → 单值输出"""
        val = float(x)
        self.buffer.append(val)
        self._counter += 1

        if len(self.buffer) < self.window_size:
            return val  # 缓冲区未满，原值返回

        # 准备输入张量
        window = np.array(self.buffer, dtype=np.float32)
        window_norm = (window - self.mean) / self.std
        inp = torch.tensor(window_norm, dtype=torch.float32,
                           device=self.device).unsqueeze(0).unsqueeze(0)

        with torch.no_grad():
            pred_norm = self.model(inp).item()

        return pred_norm * self.std + self.mean
