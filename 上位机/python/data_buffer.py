"""循环数据缓冲区

9 通道布局: [AX, AY, AZ, Pitch, Roll, Yaw, GX, GY, GZ]
"""

import numpy as np
from config import N_CHANNELS, DEFAULT_BUFFER_SIZE


class DataBuffer:
    """多通道循环缓冲区，支持高效实时绘图"""

    def __init__(self, n_channels: int = N_CHANNELS, capacity: int = DEFAULT_BUFFER_SIZE):
        self.capacity = capacity
        self.n_channels = n_channels
        self.data = np.zeros((n_channels, capacity), dtype=np.float64)
        self.timestamps = np.zeros(capacity, dtype=np.float64)
        self.index = 0
        self.is_full = False
        self.total_count = 0

    def push(self, values: np.ndarray, t: float):
        """写入一组新数据 (n_channels,)"""
        self.data[:, self.index] = values
        self.timestamps[self.index] = t
        self.index += 1
        self.total_count += 1
        if self.index >= self.capacity:
            self.index = 0
            self.is_full = True

    def get_channel(self, ch: int) -> tuple[np.ndarray, np.ndarray]:
        """获取单通道数据 (timestamps, values) 按时间顺序"""
        if not self.is_full:
            n = self.index
            return self.timestamps[:n].copy(), self.data[ch, :n].copy()
        idx = self.index
        t = np.roll(self.timestamps, -idx)
        d = np.roll(self.data[ch], -idx)
        return t, d

    def get_all(self) -> tuple[np.ndarray, np.ndarray]:
        """获取全部数据 (timestamps, data_matrix) 按时间顺序"""
        if not self.is_full:
            n = self.index
            return self.timestamps[:n].copy(), self.data[:, :n].copy()
        idx = self.index
        t = np.roll(self.timestamps, -idx)
        d = np.roll(self.data, -idx, axis=1)
        return t, d

    def get_recent(self, n: int | None = None) -> tuple[np.ndarray, np.ndarray]:
        """获取最近 n 个点 (默认返回全部)"""
        t, d = self.get_all()
        if n is not None and len(t) > n:
            return t[-n:], d[:, -n:]
        return t, d

    def clear(self):
        self.data.fill(0)
        self.timestamps.fill(0)
        self.index = 0
        self.is_full = False
        self.total_count = 0
