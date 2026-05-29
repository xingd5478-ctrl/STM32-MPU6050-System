"""频域分解法 (Frequency Domain Decomposition) 模态参数识别

适用场景:
  - 多通道加速度响应的运行模态分析 (OMA)
  - 多点测量可实现完整振型提取

使用方法:
  fdd = FDD(data, fs)
  fdd.run()
  freqs, shapes, damping = fdd.identify_modes()
  fdd.plot_singular_values()
"""

import numpy as np
from scipy import signal
from .damping import efdd_damping


class FDD:
    """频域分解法模态识别"""

    def __init__(self, data, fs, nfft=2048, overlap=0.667):
        """
        Parameters
        ----------
        data : ndarray (Nch x Nsamples) or list of ndarray
            多通道响应数据，或测点列表（每点为 Nch x Nsamples）
        fs : float
            采样率 (Hz)
        nfft : int
            FFT 点数
        overlap : float
            分段重叠比例 (0~1)
        """
        if isinstance(data, list):
            self.data = [np.asarray(d) for d in data]
            self.n_sets = len(data)
        else:
            self.data = [np.asarray(data)]
            self.n_sets = 1

        self.n_channels = self.data[0].shape[0]
        self.fs = fs
        self.nfft = nfft
        self.overlap = overlap
        self.window = np.hanning(nfft)

        self.Gxx = []       # PSD 矩阵列表 [{n_sets} 每频率 Nch x Nch]
        self.freq = None    # 频率轴
        self.singular_values = None  # [nFreq x nChannels]
        self.mode_freqs = []
        self.mode_shapes = []
        self.mode_damping = []

    def run(self):
        """计算所有数据集的 PSD 矩阵与奇异值分解"""
        self._calculate_psd()
        self._svd_decomposition()

    def identify_modes(self, min_peak_distance=2.0, min_peak_height=0.05,
                       max_modes=8, freq_range=None):
        """识别模态参数

        Parameters
        ----------
        min_peak_distance : float
            最小峰值间距 (Hz)
        min_peak_height : float
            最小峰值高度 (相对最大奇异值, 0~1)
        max_modes : int
            最多识别模态数
        freq_range : tuple, optional
            频率搜索范围 (f_low, f_high)

        Returns
        -------
        freqs : list of float
            固有频率
        shapes : list of 1D array
            振型
        damping : list of float
            阻尼比
        """
        sv1 = self.singular_values[:, 0]
        sv1_norm = sv1 / np.max(sv1)
        f = self.freq

        # 频率范围掩码
        if freq_range is not None:
            mask = (f >= freq_range[0]) & (f <= freq_range[1])
        else:
            mask = np.ones_like(f, dtype=bool)

        # 峰值检测
        masked = sv1_norm.copy()
        masked[~mask] = 0
        df = f[1] - f[0]
        distance = int(min_peak_distance / df)

        peaks, props = signal.find_peaks(masked, height=min_peak_height, distance=distance)

        if not len(peaks):
            self.mode_freqs = []
            self.mode_shapes = []
            self.mode_damping = []
            return [], [], []

        # 按高度排序取前 N 个
        order = np.argsort(props['peak_heights'])[::-1]
        n_modes = min(len(order), max_modes)
        peaks = peaks[order[:n_modes]]

        self.mode_freqs = f[peaks].tolist()
        self.mode_shapes = []
        self.mode_damping = []

        for m in range(n_modes):
            # 多点振型拼接
            mode_shape_set = np.zeros((self.n_channels, self.n_sets))
            for s in range(self.n_sets):
                G = self.Gxx[s]
                U, S, _ = np.linalg.svd(G[:, :, peaks[m]], full_matrices=False)
                mode_shape_set[:, s] = U[:, 0] * np.sqrt(S[0])

            vec = mode_shape_set.ravel()
            vec = vec / (np.max(np.abs(vec)) + 1e-15)
            self.mode_shapes.append(vec)

            # EFDD 阻尼估计
            damping = self._estimate_damping_efdd(peaks[m])
            self.mode_damping.append(damping)

        return self.mode_freqs, self.mode_shapes, self.mode_damping

    def plot_singular_values(self, ax=None, freq_range=None, show_modes=True):
        """绘制奇异值曲线

        Parameters
        ----------
        ax : matplotlib Axes, optional
        freq_range : tuple, optional
        show_modes : bool
        """
        import matplotlib.pyplot as plt

        if ax is None:
            _, ax = plt.subplots(figsize=(10, 5))
            show = True
        else:
            show = False

        f = self.freq
        if freq_range is not None:
            idx = (f >= freq_range[0]) & (f <= freq_range[1])
        else:
            idx = np.ones_like(f, dtype=bool)

        n_sv = min(3, self.singular_values.shape[1])
        colors = ['#2196F3', '#F44336', '#4CAF50']
        labels = ['奇异值 1', '奇异值 2', '奇异值 3']

        for i in range(n_sv):
            ax.semilogy(f[idx], self.singular_values[idx, i],
                        color=colors[i], linewidth=1.5, label=labels[i])

        if show_modes and self.mode_freqs:
            sv1 = self.singular_values[:, 0]
            sv_at_modes = np.interp(self.mode_freqs, f, sv1)
            ax.plot(self.mode_freqs, sv_at_modes, 'ko',
                    markersize=8, markerfacecolor='none', label='识别模态')

            for freq_hz, sv_val in zip(self.mode_freqs, sv_at_modes):
                ax.annotate(f'{freq_hz:.1f} Hz',
                            xy=(freq_hz, sv_val),
                            xytext=(freq_hz, sv_val * 3),
                            ha='center', fontsize=9,
                            arrowprops=dict(arrowstyle='->', color='gray'))

        ax.set_xlabel('频率 (Hz)')
        ax.set_ylabel('奇异值')
        ax.set_title('FDD 频域分解 - 奇异值谱')
        ax.legend()
        ax.grid(True, alpha=0.3)

        if freq_range is not None:
            ax.set_xlim(freq_range)

        if show:
            plt.tight_layout()
            plt.show()
        return ax

    def plot_mode_shapes(self, ax=None, dof_labels=None):
        """绘制识别出的振型

        Parameters
        ----------
        ax : matplotlib Axes, optional
        dof_labels : list of str, optional
        """
        import matplotlib.pyplot as plt

        if not self.mode_shapes:
            return None

        n_modes = len(self.mode_freqs)
        n_plot = min(n_modes, 6)
        n_cols = min(3, n_plot)
        n_rows = (n_plot + n_cols - 1) // n_cols

        if ax is None:
            _, axes = plt.subplots(n_rows, n_cols, figsize=(12, 3 * n_rows))
            axes = np.atleast_1d(axes).ravel()
            show = True
        else:
            axes = np.atleast_1d(ax)
            show = False

        for m in range(n_plot):
            ax_i = axes[m]
            vec = self.mode_shapes[m]
            n_dof = len(vec)
            ax_i.bar(range(1, n_dof + 1), np.real(vec),
                     color='#2196F3', width=0.6)
            ax_i.set_xlabel('自由度')
            ax_i.set_ylabel('归一化幅值')
            ax_i.set_title(f'模态 {m+1}: f={self.mode_freqs[m]:.2f} Hz')
            ax_i.grid(True, alpha=0.3)
            ax_i.set_xlim(0.5, n_dof + 0.5)

            if dof_labels:
                ax_i.set_xticks(range(1, n_dof + 1))
                ax_i.set_xticklabels(dof_labels)

        for m in range(n_plot, len(axes)):
            axes[m].set_visible(False)

        if show:
            plt.suptitle('FDD 识别模态振型 (归一化)')
            plt.tight_layout()
            plt.show()
        return axes

    # ── 内部方法 ──

    def _calculate_psd(self):
        """计算每个数据集的 PSD 矩阵"""
        self.Gxx = []

        for s in range(self.n_sets):
            d = self.data[s]
            nch = d.shape[0]
            n = d.shape[1]
            n_overlap = round(self.nfft * self.overlap)
            step = self.nfft - n_overlap
            n_segments = max(1, (n - n_overlap) // step)

            n_freq = self.nfft // 2 + 1
            G = np.zeros((nch, nch, n_freq), dtype=complex)

            for seg in range(n_segments):
                start = seg * step
                end = start + self.nfft
                segment = d[:, start:end]

                windowed = segment * self.window[np.newaxis, :]
                Y = np.fft.fft(windowed, n=self.nfft, axis=1)
                Y = Y[:, :n_freq]

                for k in range(n_freq):
                    y = Y[:, k]
                    G[:, :, k] += np.outer(y, np.conj(y))

            # 归一化
            win_power = np.sum(self.window**2) / self.nfft
            G = G / (n_segments * self.nfft / (2 * win_power))
            if n_segments > 1:
                G /= n_segments

            self.Gxx.append(G)

        self.freq = np.arange(n_freq) * self.fs / self.nfft

    def _svd_decomposition(self):
        """对每个频率的 PSD 矩阵做 SVD"""
        n_freq = self.Gxx[0].shape[2]
        nch = self.n_channels
        n_save = min(nch, 3)
        self.singular_values = np.zeros((n_freq, n_save))

        for k in range(n_freq):
            if self.n_sets > 1:
                G_avg = np.mean([g[:, :, k] for g in self.Gxx], axis=0)
            else:
                G_avg = self.Gxx[0][:, :, k]

            _, S, _ = np.linalg.svd(G_avg, full_matrices=False)
            sv = S[:n_save]
            self.singular_values[k, :len(sv)] = sv

    def _estimate_damping_efdd(self, peak_idx):
        """EFDD 阻尼估计：SDOF 谱 IFFT → 对数衰减"""
        f0 = self.freq[peak_idx]
        df = self.freq[1] - self.freq[0]
        half_width = round(0.5 / df)

        start = max(0, peak_idx - half_width)
        end = min(len(self.freq), peak_idx + half_width + 1)

        sv_segment = self.singular_values[start:end, 0]
        freq_segment = self.freq[start:end]

        return efdd_damping(sv_segment, freq_segment, f0)
