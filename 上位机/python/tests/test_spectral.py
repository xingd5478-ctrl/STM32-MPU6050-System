import numpy as np

from analysis.spectral import compute_fft, peak_detection


def test_compute_fft_finds_sine_peak():
    fs = 100.0
    t = np.arange(0, 1.0, 1.0 / fs)
    data = np.sin(2 * np.pi * 10.0 * t)  # 10 Hz 正弦
    freqs, mag = compute_fft(data, fs=fs, window="hann")

    idx = int(np.argmax(mag))
    assert abs(freqs[idx] - 10.0) < 1.0  # 峰值在 10 Hz


def test_peak_detection_finds_dominant_peak():
    fs = 100.0
    t = np.arange(0, 1.0, 1.0 / fs)
    data = np.sin(2 * np.pi * 5.0 * t)
    freqs, mag = compute_fft(data, fs=fs, window="hann")

    peaks = peak_detection(freqs, mag, min_height=0.1, min_distance_hz=1.0)

    assert len(peaks) >= 1
    assert abs(peaks[0][0] - 5.0) < 1.0  # 最高峰在 5 Hz


def test_compute_fft_detrend_removes_dc():
    fs = 100.0
    t = np.arange(0, 1.0, 1.0 / fs)
    data = 10.0 + np.sin(2 * np.pi * 10.0 * t)  # 带直流偏置
    freqs, mag = compute_fft(data, fs=fs, window="hann")

    # 去直流后，0 Hz 附近幅值应很小
    assert mag[0] < 0.01
