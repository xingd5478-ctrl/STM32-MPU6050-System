"""1D-CNN / LSTM / TCN 去噪模型"""

import torch
import torch.nn as nn
import torch.nn.functional as F

from .config import ModelConfig as C


# ==================== 1D-CNN (残差) ====================
class ResBlock1D(nn.Module):
    def __init__(self, dim, kernel_size=5, dropout=0.1):
        super().__init__()
        self.conv1 = nn.Conv1d(dim, dim, kernel_size, padding=kernel_size // 2)
        self.bn1 = nn.BatchNorm1d(dim)
        self.conv2 = nn.Conv1d(dim, dim, kernel_size, padding=kernel_size // 2)
        self.bn2 = nn.BatchNorm1d(dim)
        self.dropout = nn.Dropout(dropout)

    def forward(self, x):
        residual = x
        x = F.gelu(self.bn1(self.conv1(x)))
        x = self.dropout(x)
        x = self.bn2(self.conv2(x))
        return F.gelu(x + residual)


class DenoiseCNN(nn.Module):
    """1D CNN 去噪器: 输入 window → 输出中心点的去噪估计"""

    def __init__(self, in_channels=1, base_dim=64, num_blocks=4,
                 kernel_size=5, dropout=0.1, output_dim=1):
        super().__init__()
        self.stem = nn.Sequential(
            nn.Conv1d(in_channels, base_dim, kernel_size=7, padding=3),
            nn.BatchNorm1d(base_dim),
            nn.GELU(),
        )
        self.blocks = nn.Sequential(*[
            ResBlock1D(base_dim, kernel_size, dropout) for _ in range(num_blocks)
        ])
        self.head = nn.Sequential(
            nn.Conv1d(base_dim, 32, 3, padding=1),
            nn.GELU(),
            nn.AdaptiveAvgPool1d(1),
            nn.Flatten(),
            nn.Linear(32, output_dim),
        )

    def forward(self, x):
        # x: [B, 1, window_size]
        x = self.stem(x)
        x = self.blocks(x)
        return self.head(x).squeeze(-1)


# ==================== LSTM ====================
class DenoiseLSTM(nn.Module):
    """BiLSTM 去噪器"""

    def __init__(self, in_channels=1, hidden=128, num_layers=2,
                 dropout=0.1, output_dim=1):
        super().__init__()
        self.lstm = nn.LSTM(in_channels, hidden, num_layers,
                            batch_first=True, bidirectional=True,
                            dropout=dropout if num_layers > 1 else 0)
        self.head = nn.Sequential(
            nn.Linear(hidden * 2, hidden),
            nn.GELU(),
            nn.Dropout(dropout),
            nn.Linear(hidden, output_dim),
        )

    def forward(self, x):
        # x: [B, 1, window_size] → [B, window_size, 1]
        x = x.transpose(1, 2)
        out, _ = self.lstm(x)
        return self.head(out[:, -1, :]).squeeze(-1)


# ==================== TCN ====================
class TCNBlock(nn.Module):
    def __init__(self, in_dim, out_dim, kernel_size, dilation, dropout=0.1):
        super().__init__()
        self.conv1 = nn.Conv1d(in_dim, out_dim, kernel_size,
                               padding=(kernel_size - 1) * dilation,
                               dilation=dilation)
        self.bn1 = nn.BatchNorm1d(out_dim)
        self.conv2 = nn.Conv1d(out_dim, out_dim, kernel_size,
                               padding=(kernel_size - 1) * dilation,
                               dilation=dilation)
        self.bn2 = nn.BatchNorm1d(out_dim)
        self.dropout = nn.Dropout(dropout)
        self.skip = nn.Conv1d(in_dim, out_dim, 1) if in_dim != out_dim else nn.Identity()

    def forward(self, x):
        residual = self.skip(x)
        # causal padding 裁切: 去掉末尾多余的 padding
        out = F.gelu(self.bn1(self.conv1(x)))
        out = self.dropout(out)
        out = self.bn2(self.conv2(out))
        # 对齐长度
        if out.shape[-1] > residual.shape[-1]:
            out = out[..., :residual.shape[-1]]
        return F.gelu(out + residual)


class DenoiseTCN(nn.Module):
    """Temporal Convolutional Network 去噪器"""

    def __init__(self, in_channels=1, base_dim=64, kernel_size=5,
                 dropout=0.1, output_dim=1):
        super().__init__()
        self.stem = nn.Conv1d(in_channels, base_dim, 1)
        dilations = [1, 2, 4, 8, 16, 32]
        self.blocks = nn.Sequential(*[
            TCNBlock(base_dim, base_dim, kernel_size, d, dropout)
            for d in dilations
        ])
        self.head = nn.Sequential(
            nn.AdaptiveAvgPool1d(1),
            nn.Flatten(),
            nn.Linear(base_dim, output_dim),
        )

    def forward(self, x):
        x = self.stem(x)
        x = self.blocks(x)
        return self.head(x).squeeze(-1)


# ==================== 工厂 ====================
def create_model(model_name="cnn", **kwargs):
    """创建模型实例"""
    models = {
        "cnn": DenoiseCNN,
        "lstm": DenoiseLSTM,
        "tcn": DenoiseTCN,
    }
    cls = models.get(model_name.lower())
    if cls is None:
        raise ValueError(f"Unknown model: {model_name}. Choose from {list(models)}")
    return cls(**kwargs)


def count_parameters(model):
    """统计模型参数量"""
    return sum(p.numel() for p in model.parameters() if p.requires_grad)
