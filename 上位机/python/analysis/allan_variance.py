"""Allan 方差分析与卡尔曼参数优化

功能:
  - 计算 Allan 方差 (基于 Octave 分箱)
  - 识别角度随机游走 (ARW) / 零偏不稳定性 / 速率随机游走 (RRW)
  - 优化卡尔曼滤波器 Q/R 参数
"""

import numpy as np


def allan_variance(data, fs, octave=True):
    """计算 Allan 方差

    Parameters
    ----------
    data : 1D array
        角速度或加速度数据
    fs : float
        采样率 (Hz)
    octave : bool
        使用倍频程分箱 (True) 或均匀分箱 (False)

    Returns
    -------
    tau : 1D array
        相关时间 (s)
    adev : 1D array
        Allan 标准差
    """
    x = np.asarray(data).ravel()
    n = len(x)
    dt = 1.0 / fs
    max_pow = int(np.floor(np.log2(n))) - 1

    taus = []
    adevs = []

    for p in range(1, max_pow + 1):
        m = 2**p  # 分箱大小
        n_clusters = n // m
        if n_clusters < 2:
            break

        # 计算每个簇的平均值
        clusters = x[:n_clusters * m].reshape(n_clusters, m)
        means = clusters.mean(axis=1)

        # Allan 方差: 0.5 * E[(y_{k+1} - y_k)^2]
        avar = 0.5 * np.mean(np.diff(means)**2)
        adev = np.sqrt(avar)

        taus.append(m * dt)
        adevs.append(adev)

        if not octave:
            # 对所有 m 值计算（密集）
            break  # octave 模式更常用

    tau = np.array(taus)
    adev = np.array(adevs)

    # 去除无效值
    valid = np.isfinite(tau) & np.isfinite(adev)
    return tau[valid], adev[valid]


def compute_allan(data, fs, plot_flag=False):
    """Allan 方差分析主函数

    计算 Allan 方差并识别噪声参数

    Parameters
    ----------
    data : 1D array
        陀螺仪或加速度数据
    fs : float
        采样率 (Hz)
    plot_flag : bool
        是否绘制结果

    Returns
    -------
    tau : 1D array
        相关时间 (s)
    adev : 1D array
        Allan 标准差
    params : dict
        噪声参数
    """
    tau, adev = allan_variance(data, fs)

    logtau = np.log10(tau)
    logadev = np.log10(adev)

    params = {}

    # 角度随机游走 (斜率 -1/2, 在 tau=1s 处读取)
    idx_1 = np.argmin(np.abs(tau - 1))
    window = 5
    start = max(0, idx_1 - window)
    end = min(len(tau), idx_1 + window + 1)
    if end - start >= 3:
        p = np.polyfit(logtau[start:end], logadev[start:end], 1)
        N = 10**p[1]  # 在 tau=1 处的值
        params['angle_random_walk'] = N * 60  # °/√h (或 mg/√h)
    else:
        params['angle_random_walk'] = float('nan')

    # 零偏不稳定性 (Allan 曲线最小值)
    min_idx = np.argmin(adev)
    params['bias_instability'] = adev[min_idx]

    # 速率随机游走 (斜率 +1/2, 在长 tau 处)
    long_tau = tau > 100
    if long_tau.sum() > 5:
        idx_300 = np.argmin(np.abs(tau - 300))
        K = adev[idx_300] * np.sqrt(300)  # (°/s)/√h
        params['rate_random_walk'] = K
    else:
        params['rate_random_walk'] = float('nan')

    return tau, adev, params


def calc_optimal_rq(params, fs):
    """根据 Allan 方差参数计算卡尔曼滤波的 R 和 Q

    Parameters
    ----------
    params : dict
        必须包含 'angle_random_walk' (N, °/√h)
        可选包含 'rate_random_walk' (K, (°/s)/√h)
    fs : float
        采样率 (Hz)

    Returns
    -------
    R_opt : float
        测量噪声协方差
    Q_opt : float
        过程噪声协方差 (角度状态)
    """
    N = params.get('angle_random_walk')
    K = params.get('rate_random_walk', float('nan'))

    dt = 1.0 / fs

    # 测量噪声协方差 R
    sigma_meas = (N / 60) * np.sqrt(dt)
    R_opt = sigma_meas**2

    # 过程噪声协方差 Q
    if np.isfinite(K):
        sigma_q = (K / 60) * np.sqrt(dt)
        Q_opt = sigma_q**2
    else:
        Q_opt = float('nan')

    return R_opt, Q_opt


def run_allan_analysis(data, fs):
    """一键 Allan 分析 (包含速率随机游走 + R/Q 优化)

    Parameters
    ----------
    data : 1D array
        角速度数据 (°/s)
    fs : float
        采样率 (Hz)

    Returns
    -------
    results : dict
        包含 tau, adev, params, R_opt, Q_opt
    """
    tau, adev, params = compute_allan(data, fs)

    R_opt, Q_opt = calc_optimal_rq(params, fs)

    return {
        'tau': tau,
        'adev': adev,
        'params': params,
        'R_opt': R_opt,
        'Q_opt': Q_opt,
    }
