"""7 种滤波算法实现

每个滤波器继承 BaseFilter，实现 filter(x) 和 reset() 接口。
"""

import numpy as np
from collections import deque
from scipy import signal

from config import SAMPLE_RATE


class BaseFilter:
    """滤波器抽象基类"""
    def filter(self, x: float) -> float:
        raise NotImplementedError
    def reset(self):
        raise NotImplementedError


class NoFilter(BaseFilter):
    """关闭滤波——直通"""
    def filter(self, x: float) -> float:
        return x
    def reset(self):
        pass


class MovingAverageFilter(BaseFilter):
    """移动平均滤波"""
    def __init__(self, window: int = 10):
        self.window = window
        self.buffer = deque(maxlen=window)

    def filter(self, x: float) -> float:
        self.buffer.append(x)
        return sum(self.buffer) / len(self.buffer)

    def reset(self):
        self.buffer.clear()


class ButterworthFilter(BaseFilter):
    """巴特沃斯低通滤波 (IIR, 零相位)"""
    def __init__(self, cutoff_hz: float = 5.0, fs: float = SAMPLE_RATE, order: int = 2):
        self.b, self.a = signal.butter(order, cutoff_hz / (fs / 2), btype='low')
        self.zi = np.zeros(len(self.b) - 1)

    def filter(self, x: float) -> float:
        y, self.zi = signal.lfilter(self.b, self.a, [x], zi=self.zi)
        return float(y[0])

    def reset(self):
        self.zi = np.zeros(len(self.b) - 1)

    def set_cutoff(self, cutoff_hz: float, fs: float = SAMPLE_RATE):
        self.b, self.a = signal.butter(2, cutoff_hz / (fs / 2), btype='low')
        self.reset()


class MedianFilter(BaseFilter):
    """中值滤波"""
    def __init__(self, window: int = 7):
        self.window = window
        self.buffer = deque(maxlen=window)

    def filter(self, x: float) -> float:
        self.buffer.append(x)
        return float(np.median(list(self.buffer)))

    def reset(self):
        self.buffer.clear()


class ExponentialFilter(BaseFilter):
    """指数加权移动平均"""
    def __init__(self, alpha: float = 0.3):
        self.alpha = alpha
        self.last = None

    def filter(self, x: float) -> float:
        if self.last is None:
            self.last = x
        else:
            self.last = self.alpha * x + (1.0 - self.alpha) * self.last
        return self.last

    def reset(self):
        self.last = None


class ComplementaryFilter(BaseFilter):
    """互补滤波: angle = α*(angle + gyro*dt) + (1-α)*acc_angle

    注意：此滤波器需要陀螺仪数据，在单通道模式下只能做近似。
    这里简化为 α 越大越信赖陀螺仪(更平滑)，α 越小越信赖加速度计(更快响应)。
    """
    def __init__(self, alpha: float = 0.98):
        self.alpha = alpha
        self.angle = 0.0

    def filter(self, x: float) -> float:
        # 将 x 视为加速度计观测角度
        self.angle = self.alpha * self.angle + (1.0 - self.alpha) * x
        return self.angle

    def reset(self):
        self.angle = 0.0


class KalmanFilter(BaseFilter):
    """一维卡尔曼滤波 (定常 Q/R)"""
    def __init__(self, q: float = 0.001, r: float = 0.5):
        self.Q = q
        self.R = r
        self.x = 0.0  # state: angle
        self.b = 0.0  # state: bias
        self.P = np.eye(2)
        self.dt = 1.0 / SAMPLE_RATE

    def filter(self, x: float) -> float:
        # Predict
        self.P[0, 0] += self.dt * (self.dt * self.P[1, 1] - self.P[0, 1]
                                   - self.P[1, 0] + self.Q)
        self.P[0, 1] -= self.dt * self.P[1, 1]
        self.P[1, 0] -= self.dt * self.P[1, 1]
        self.P[1, 1] += self.Q * self.dt

        # Update
        y = x - self.x
        s = self.P[0, 0] + self.R
        k0 = self.P[0, 0] / s
        k1 = self.P[1, 0] / s

        self.x += k0 * y
        self.b += k1 * y

        P00 = self.P[0, 0]
        P01 = self.P[0, 1]
        self.P[0, 0] -= k0 * P00
        self.P[0, 1] -= k0 * P01
        self.P[1, 0] -= k1 * P00
        self.P[1, 1] -= k1 * P01

        return self.x

    def reset(self):
        self.x = 0.0
        self.b = 0.0
        self.P = np.eye(2)


class AdaptiveKalmanFilter(BaseFilter):
    """自适应卡尔曼滤波 — 根据运动强度动态调整 Q(1,1)"""
    def __init__(self, q_angle: float = 0.001, q_bias: float = 0.003,
                 r_measure: float = 0.5, motion_window: int = 20,
                 motion_threshold: float = 0.5, scale_max: float = 10.0):
        self.Q_angle = q_angle
        self.Q_bias = q_bias
        self.R_measure = r_measure
        self.motion_window = motion_window
        self.motion_threshold = motion_threshold
        self.scale_max = scale_max
        self.dt = 1.0 / SAMPLE_RATE

        self.x = 0.0  # angle
        self.b = 0.0  # bias
        self.P = np.eye(2)
        self.motion_buf = deque(maxlen=motion_window)

    def _motion_scale(self) -> float:
        """根据最近观测值的方差计算自适应缩放因子"""
        if len(self.motion_buf) < self.motion_window:
            return 1.0
        variance = float(np.var(list(self.motion_buf)))
        if variance <= self.motion_threshold:
            return 1.0
        ratio = min(1.0, (variance - self.motion_threshold) / self.motion_threshold)
        return 1.0 + (self.scale_max - 1.0) * ratio

    def filter(self, x: float) -> float:
        self.motion_buf.append(x)
        scale = self._motion_scale()
        Q = self.Q_angle * scale

        # Predict
        self.P[0, 0] += self.dt * (self.dt * self.P[1, 1] - self.P[0, 1]
                                   - self.P[1, 0] + Q)
        self.P[0, 1] -= self.dt * self.P[1, 1]
        self.P[1, 0] -= self.dt * self.P[1, 1]
        self.P[1, 1] += self.Q_bias * self.dt

        # Update
        y = x - self.x
        s = self.P[0, 0] + self.R_measure
        k0 = self.P[0, 0] / s
        k1 = self.P[1, 0] / s

        self.x += k0 * y
        self.b += k1 * y

        P00 = self.P[0, 0]
        P01 = self.P[0, 1]
        self.P[0, 0] -= k0 * P00
        self.P[0, 1] -= k0 * P01
        self.P[1, 0] -= k1 * P00
        self.P[1, 1] -= k1 * P01

        return self.x

    def reset(self):
        self.x = 0.0
        self.b = 0.0
        self.P = np.eye(2)
        self.motion_buf.clear()


# ==== 滤波器工厂 ====

FILTER_REGISTRY = {
    '关闭': NoFilter,
    '移动平均': lambda: MovingAverageFilter(window=10),
    '巴特沃斯低通': lambda: ButterworthFilter(cutoff_hz=5.0),
    '中值滤波': lambda: MedianFilter(window=7),
    '指数加权平均': lambda: ExponentialFilter(alpha=0.3),
    '互补滤波': lambda: ComplementaryFilter(alpha=0.98),
    '卡尔曼滤波': lambda: KalmanFilter(q=0.001, r=0.5),
    '自适应卡尔曼': lambda: AdaptiveKalmanFilter(),
}


def create_filter(name: str) -> BaseFilter:
    """根据名称创建滤波器实例"""
    maker = FILTER_REGISTRY.get(name)
    if maker is None:
        return NoFilter()
    return maker()


class FilterManager:
    """多通道滤波器管理器（每个通道独立实例）"""

    def __init__(self, filter_name: str, n_channels: int):
        self.filter_name = filter_name
        self.filters = [create_filter(filter_name) for _ in range(n_channels)]

    def apply(self, ch: int, x: float) -> float:
        return self.filters[ch].filter(x)

    def reset_all(self):
        for f in self.filters:
            f.reset()

    def change_filter(self, filter_name: str):
        self.filter_name = filter_name
        self.filters = [create_filter(filter_name) for _ in range(len(self.filters))]
