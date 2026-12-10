import numpy as np

from data_buffer import DataBuffer


def test_push_and_get_recent():
    buf = DataBuffer(n_channels=9, capacity=100)
    for i in range(50):
        buf.push(np.full(9, i, dtype=float), i)

    t, d = buf.get_recent(10)

    assert len(t) == 10
    assert t[0] == 40.0
    assert d[0][-1] == 49.0  # 最后一帧的通道 0 值


def test_wrap_around():
    buf = DataBuffer(n_channels=9, capacity=8)
    for i in range(12):  # 触发环形回绕
        buf.push(np.full(9, i, dtype=float), i)

    t, d = buf.get_recent(4)

    assert len(t) == 4
    assert t[0] == 8.0
    assert d[0][-1] == 11.0
