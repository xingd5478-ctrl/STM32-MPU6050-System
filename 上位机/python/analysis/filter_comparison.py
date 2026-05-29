"""批处理对比不同滤波算法 (RMSE/SNR)

加载原始数据，使用多种滤波器配置处理，计算 RMSE 和 SNR 指标，绘制对比结果。
"""

import numpy as np
import time
import sys
import os

# 将 python 目录加入路径以便导入 filters
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from filters import (
    NoFilter, MovingAverageFilter, ButterworthFilter,
    MedianFilter, ExponentialFilter, ComplementaryFilter,
    KalmanFilter, AdaptiveKalmanFilter,
)


FILTER_CONFIGS = [
    ('关闭', {}),
    ('移动平均', {'window': 5}),
    ('移动平均', {'window': 15}),
    ('巴特沃斯低通', {'cutoff_hz': 3.0}),
    ('巴特沃斯低通', {'cutoff_hz': 8.0}),
    ('中值滤波', {'window': 5}),
    ('中值滤波', {'window': 11}),
    ('指数加权平均', {'alpha': 0.3}),
    ('指数加权平均', {'alpha': 0.7}),
    ('互补滤波', {'alpha': 0.96}),
    ('自适应卡尔曼', {'q_angle': 0.001, 'q_bias': 0.003, 'r_measure': 0.5}),
]


def _create_filter(name, params):
    """根据名称和参数创建滤波器"""
    if name == '关闭':
        return NoFilter()
    elif name == '移动平均':
        return MovingAverageFilter(window=params.get('window', 10))
    elif name == '巴特沃斯低通':
        return ButterworthFilter(cutoff_hz=params.get('cutoff_hz', 5.0))
    elif name == '中值滤波':
        return MedianFilter(window=params.get('window', 7))
    elif name == '指数加权平均':
        return ExponentialFilter(alpha=params.get('alpha', 0.3))
    elif name == '互补滤波':
        return ComplementaryFilter(alpha=params.get('alpha', 0.98))
    elif name == '卡尔曼滤波':
        return KalmanFilter(q=params.get('q', 0.001), r=params.get('r', 0.5))
    elif name == '自适应卡尔曼':
        return AdaptiveKalmanFilter(**params)
    return NoFilter()


def run_filter_comparison(data, fs=25.0, filter_configs=None):
    """批量对比多种滤波器配置

    Parameters
    ----------
    data : 1D array
        原始信号
    fs : float
        采样率 (Hz)
    filter_configs : list of (name, params_dict), optional
        滤波器配置列表，默认使用 FILTER_CONFIGS

    Returns
    -------
    results : list of dict
        每项包含 name, params, rmse, snr, time_ms, filtered_data
    """
    if filter_configs is None:
        filter_configs = FILTER_CONFIGS

    data = np.asarray(data).ravel()
    results = []

    for name, params in filter_configs:
        filt = _create_filter(name, params)
        filtered = np.zeros_like(data)

        t0 = time.perf_counter()
        for i in range(len(data)):
            filtered[i] = filt.filter(data[i])
        elapsed = (time.perf_counter() - t0) * 1000  # ms

        # 计算指标
        diff = data - filtered
        rmse = float(np.sqrt(np.mean(diff**2)))
        var_data = np.var(data)
        var_diff = np.var(diff)
        snr = float(10 * np.log10(var_data / var_diff)) if var_diff > 1e-15 else float('inf')

        param_str = ', '.join(f'{k}={v}' for k, v in params.items()) if params else '-'
        results.append({
            'name': name,
            'params': params,
            'param_str': param_str,
            'rmse': rmse,
            'snr': snr,
            'time_ms': elapsed,
            'filtered': filtered,
        })

    return results


def plot_comparison_results(data, results, max_plot=5, title='滤波效果对比'):
    """绘制滤波对比结果

    Parameters
    ----------
    data : 1D array
        原始信号
    results : list of dict
        run_filter_comparison 的返回结果
    max_plot : int
        最多绘制多少个滤波器
    title : str
    """
    import matplotlib.pyplot as plt

    # 按 SNR 排序
    sorted_results = sorted(results, key=lambda r: r['snr'] if np.isfinite(r['snr']) else -1,
                            reverse=True)
    top = sorted_results[:max_plot]
    n = len(top)
    cols = min(2, n)
    rows = (n + cols - 1) // cols

    fig, axes = plt.subplots(rows, cols, figsize=(14, 3 * rows))
    axes = np.atleast_1d(axes).ravel()
    fig.suptitle(title, fontsize=14)

    plot_len = min(500, len(data))

    for i, r in enumerate(top):
        ax = axes[i]
        ax.plot(data[:plot_len], 'k-', linewidth=0.8, alpha=0.6, label='原始')
        ax.plot(r['filtered'][:plot_len], 'r-', linewidth=1.2, label='滤波')
        ax.set_title(f"{r['name']} ({r['param_str']})\nRMSE={r['rmse']:.2f}, SNR={r['snr']:.1f}dB")
        ax.legend(fontsize=8)
        ax.grid(True, alpha=0.3)

    for i in range(n, len(axes)):
        axes[i].set_visible(False)

    plt.tight_layout()
    plt.show()


def print_results_table(results):
    """打印对比结果表格"""
    print(f"{'滤波器名称':<20} {'参数':<20} {'RMSE':<10} {'SNR(dB)':<12} {'耗时(ms)':<10}")
    print('-' * 72)
    for r in results:
        print(f"{r['name']:<20} {r['param_str']:<20} {r['rmse']:<10.3f} "
              f"{r['snr']:<12.1f} {r['time_ms']:<10.3f}")
