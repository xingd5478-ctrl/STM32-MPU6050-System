"""增强频谱分析工具

提供 FFT 分析、峰值检测、频谱图 (Spectrogram)、PSD 估计等功能。
"""

import numpy as np
from scipy import signal


def compute_fft(data, fs=25.0, window='hann', detrend=True):
    """计算单边幅值谱

    Parameters
    ----------
    data : 1D array
        输入时域信号
    fs : float
        采样率 (Hz)
    window : str
        窗函数类型 ('hann', 'hamming', 'blackman', 'none')
    detrend : bool
        是否去除直流分量

    Returns
    -------
    freqs : 1D array
        频率轴 (Hz)
    mag : 1D array
        幅值谱
    """
    x = np.asarray(data).ravel()
    n = len(x)

    if detrend:
        x = x - np.mean(x)

    if window == 'hann':
        win = np.hanning(n)
    elif window == 'hamming':
        win = np.hamming(n)
    elif window == 'blackman':
        win = np.blackman(n)
    else:
        win = np.ones(n)

    x_win = x * win
    y = np.fft.fft(x_win)
    mag = np.abs(y[: n // 2 + 1]) / n
    mag[1:-1] *= 2  # 补偿双边能量
    freqs = np.arange(n // 2 + 1) * fs / n
    return freqs, mag


def peak_detection(freqs, mag, min_height=0.01, min_distance_hz=1.0, max_peaks=10):
    """自动峰值检测

    Parameters
    ----------
    freqs : 1D array
        频率轴
    mag : 1D array
        幅值谱
    min_height : float
        最小峰值高度 (相对最大幅值)
    min_distance_hz : float
        最小峰值间距 (Hz)
    max_peaks : int
        最多返回的峰值数

    Returns
    -------
    list of (freq, mag) tuples
        检测到的峰值 (按幅值降序)
    """
    df = freqs[1] - freqs[0]
    min_dist = int(min_distance_hz / df)
    threshold = min_height * np.max(mag)

    peaks, props = signal.find_peaks(mag, height=threshold, distance=min_dist)

    if not len(peaks):
        return []

    heights = props['peak_heights']
    order = np.argsort(heights)[::-1]
    top = order[:max_peaks]

    return [(freqs[peaks[i]], heights[i]) for i in top]


def compute_spectrogram(data, fs=25.0, nperseg=128, noverlap=None, nfft=None):
    """计算频谱图 (短时傅里叶变换)

    Parameters
    ----------
    data : 1D array
        输入信号
    fs : float
        采样率 (Hz)
    nperseg : int
        每段长度
    noverlap : int, optional
        重叠点数，默认 75%
    nfft : int, optional
        FFT 点数，默认等于 nperseg

    Returns
    -------
    f : 1D array
        频率轴
    t : 1D array
        时间轴
    Sxx : 2D array
        频谱图 (dB)
    """
    if noverlap is None:
        noverlap = nperseg * 3 // 4

    f, t, Sxx = signal.spectrogram(
        np.asarray(data).ravel(),
        fs=fs,
        window='hann',
        nperseg=nperseg,
        noverlap=noverlap,
        nfft=nfft,
        detrend='constant',
        scaling='density',
    )
    # 转换为 dB
    Sxx_db = 10 * np.log10(Sxx + 1e-15)
    return f, t, Sxx_db


def compute_welch_psd(data, fs=25.0, nperseg=None, noverlap=None):
    """Welch 法估计功率谱密度

    Parameters
    ----------
    data : 1D array
        输入信号
    fs : float
        采样率
    nperseg : int, optional
        每段长度
    noverlap : int, optional
        重叠点数

    Returns
    -------
    freqs : 1D array
        频率轴
    psd : 1D array
        功率谱密度 (dB)
    """
    if nperseg is None:
        nperseg = min(256, len(data) // 4)
    if noverlap is None:
        noverlap = nperseg // 2

    f, Pxx = signal.welch(
        np.asarray(data).ravel(),
        fs=fs,
        window='hann',
        nperseg=nperseg,
        noverlap=noverlap,
        detrend='constant',
        scaling='density',
    )
    Pxx_db = 10 * np.log10(Pxx + 1e-15)
    return f, Pxx_db
