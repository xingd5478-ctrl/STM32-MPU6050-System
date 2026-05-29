"""阻尼比估计算法集

包含三种方法:
  half_power_damping  - 半功率带宽法 (频域)
  log_dec_damping     - 对数衰减法 (时域)
  efdd_damping        - 增强频域分解法 (IFFT + 对数衰减)
  batch_compare       - 批量比较不同方法
"""

import numpy as np
from scipy import signal


def half_power_damping(freq, mag, f0, search_band=(0.5, 2.0)):
    """半功率带宽法估计阻尼比

    Parameters
    ----------
    freq : 1D array
        频率轴 (Hz)
    mag : 1D array
        幅值谱
    f0 : float
        固有频率 (Hz)
    search_band : tuple
        搜索范围倍数 (f_low=f0*band[0], f_high=f0*band[1])

    Returns
    -------
    zeta : float or NaN
        阻尼比
    info : dict
        详细信息 (f1, f2, f_peak, half_power)
    """
    f_low = f0 * search_band[0]
    f_high = f0 * search_band[1]
    idx = (freq >= f_low) & (freq <= f_high)

    if idx.sum() < 5:
        return float('nan'), {'method': 'half_power', 'f1': float('nan'),
                              'f2': float('nan'), 'f_peak': float('nan')}

    f_seg = freq[idx]
    mag_seg = mag[idx]

    peak_idx = np.argmax(mag_seg)
    f_peak = f_seg[peak_idx]
    peak_mag = mag_seg[peak_idx]
    half_power = peak_mag / np.sqrt(2)

    # 左侧半功率点
    left_candidates = np.where(mag_seg[:peak_idx] <= half_power)[0]
    if len(left_candidates):
        li = left_candidates[-1]
        f1 = np.interp(half_power, mag_seg[li:li+2], f_seg[li:li+2])
    else:
        f1 = f_seg[0]

    # 右侧半功率点
    right_candidates = np.where(mag_seg[peak_idx:] <= half_power)[0]
    if len(right_candidates):
        ri = peak_idx + right_candidates[0]
        f2 = np.interp(half_power, mag_seg[ri-1:ri+1], f_seg[ri-1:ri+1])
    else:
        f2 = f_seg[-1]

    zeta = (f2 - f1) / (2 * f_peak)
    if zeta < 0 or zeta > 0.3:
        zeta = float('nan')

    info = {'f1': f1, 'f2': f2, 'f_peak': f_peak,
            'half_power': half_power, 'method': 'half_power'}
    return zeta, info


def log_dec_damping(data, fs, min_peak_height=0.2, freq_band=None):
    """对数衰减法估计阻尼比 (时域)

    Parameters
    ----------
    data : 1D array
        时域信号
    fs : float
        采样率 (Hz)
    min_peak_height : float
        最小峰值高度 (相对最大幅值)
    freq_band : tuple, optional
        带通滤波频率范围 (f_low, f_high) Hz

    Returns
    -------
    zeta : float or NaN
        阻尼比
    info : dict
        详细信息
    """
    signal_data = np.asarray(data).ravel()

    if freq_band is not None:
        b, a = signal.butter(4, [freq_band[0] / (fs / 2), freq_band[1] / (fs / 2)],
                             btype='bandpass')
        signal_data = signal.filtfilt(b, a, signal_data)

    # 峰值检测
    threshold = min_peak_height * np.max(np.abs(signal_data))
    peaks, props = signal.find_peaks(signal_data, height=threshold)

    if len(peaks) < 3:
        return float('nan'), {'method': 'log_dec'}

    pks = props['peak_heights']
    x = np.arange(len(pks), dtype=float)
    y = np.log(pks)
    valid = np.isfinite(y)
    x, y = x[valid], y[valid]
    pks = pks[valid]

    if len(x) < 3:
        return float('nan'), {'method': 'log_dec'}

    p_fit = np.polyfit(x, y, 1)
    delta = -p_fit[0]
    zeta = delta / np.sqrt(4 * np.pi**2 + delta**2)

    info = {
        'peaks': pks,
        'peak_locs': peaks / fs,
        'delta': delta,
        'p_fit': p_fit,
        'method': 'log_dec',
        'envelope': lambda t: np.exp(p_fit[1]) * np.exp(-delta * t),
    }
    return zeta, info


def efdd_damping(sv_segment, freq, f0):
    """EFDD阻尼估计: IFFT → 对数衰减

    Parameters
    ----------
    sv_segment : 1D array
        SDOF奇异值片段
    freq : 1D array
        对应的频率轴
    f0 : float
        固有频率 (Hz)

    Returns
    -------
    zeta : float
        阻尼比
    """
    sv = np.asarray(sv_segment).ravel()
    n = len(sv)
    sv_sym = np.concatenate([sv, sv[-2:0:-1]])
    N = len(sv_sym)

    r = np.real(np.fft.ifft(sv_sym))
    t_half = r[: N // 2]

    threshold = np.max(t_half) * 0.15
    peaks, props = signal.find_peaks(t_half, height=threshold)
    pks = props['peak_heights']

    if len(pks) < 3:
        return 0.005

    x = np.arange(len(pks), dtype=float)
    y = np.log(pks)
    p_fit = np.polyfit(x, y, 1)
    delta = -p_fit[0]
    zeta = delta / np.sqrt(4 * np.pi**2 + delta**2)

    if zeta <= 0 or zeta > 0.2:
        zeta = 0.005
    return zeta


def batch_compare_damping(data, fs, freqs, bandwidth=0.5):
    """批量比较不同方法的阻尼估计结果

    Parameters
    ----------
    data : 1D array
        原始信号
    fs : float
        采样率
    freqs : list of float
        感兴趣的频率列表
    bandwidth : float
        带通滤波半带宽

    Returns
    -------
    results : list of dict
        每个频率的估计结果
    """
    results = []

    # FFT用于半功率法
    n = len(data)
    window = np.hanning(n)
    data_win = np.asarray(data).ravel() * window
    y = np.fft.fft(data_win)
    mag = np.abs(y[: n // 2 + 1]) / n
    mag[1:-1] *= 2
    f_axis = np.arange(n // 2 + 1) * fs / n

    for f0 in freqs:
        # 半功率带宽法
        zeta_hp, _ = half_power_damping(f_axis, mag, f0, search_band=(0.8, 1.2))

        # 带通滤波用于对数衰减
        f_low = max(0.5, f0 - bandwidth)
        f_high = min(fs / 2 - 1, f0 + bandwidth)

        zeta_log, _ = log_dec_damping(data, fs, freq_band=(f_low, f_high))

        zetas = [z for z in (zeta_hp, zeta_log) if np.isfinite(z)]
        avg = np.mean(zetas) if zetas else float('nan')

        results.append({
            'freq_hz': f0,
            'half_power': zeta_hp,
            'log_dec': zeta_log,
            'avg': avg,
        })

    return results
