from filters import (
    NoFilter, MovingAverageFilter, MedianFilter, ExponentialFilter,
    ComplementaryFilter, KalmanFilter, AdaptiveKalmanFilter,
    create_filter, FilterManager,
)


def test_nofilter_passthrough():
    f = NoFilter()
    assert f.filter(3.14) == 3.14
    assert f.filter(-7.0) == -7.0


def test_moving_average_mean():
    f = MovingAverageFilter(window=2)
    assert f.filter(1.0) == 1.0
    assert f.filter(3.0) == 2.0
    assert f.filter(5.0) == 4.0


def test_median_rejects_impulse():
    f = MedianFilter(window=3)
    f.filter(1.0)
    f.filter(100.0)
    assert f.filter(2.0) == 2.0  # 中值，脉冲被滤除


def test_exponential_blend():
    f = ExponentialFilter(alpha=0.5)
    assert f.filter(10.0) == 10.0
    assert abs(f.filter(20.0) - 15.0) < 1e-9  # 0.5*20 + 0.5*10


def test_complementary_converges():
    f = ComplementaryFilter(alpha=0.9)
    for _ in range(200):
        f.filter(1.0)
    assert abs(f.filter(1.0) - 1.0) < 0.01


def test_kalman_converges_to_constant():
    f = KalmanFilter()
    for _ in range(300):
        f.filter(1.0)
    assert abs(f.filter(1.0) - 1.0) < 0.1


def test_adaptive_kalman_converges_to_constant():
    f = AdaptiveKalmanFilter()
    for _ in range(300):
        f.filter(1.0)
    assert abs(f.filter(1.0) - 1.0) < 0.1


def test_create_filter_types():
    assert isinstance(create_filter("关闭"), NoFilter)
    assert isinstance(create_filter("移动平均"), MovingAverageFilter)
    assert isinstance(create_filter("卡尔曼滤波"), KalmanFilter)
    assert isinstance(create_filter("不存在的"), NoFilter)  # 回退直通


def test_filter_manager_channel_independent():
    mgr = FilterManager("移动平均", n_channels=3)
    mgr.apply(0, 100.0)
    assert mgr.apply(1, 0.0) == 0.0  # 通道 1 独立
    mgr.change_filter("关闭")
    assert mgr.apply(0, 7.0) == 7.0
