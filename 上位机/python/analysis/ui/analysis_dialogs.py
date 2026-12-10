"""分析工具箱 UI 对话框

包含: 数据导出、数据回放、频谱图、模态分析、Allan 方差、滤波对比。
"""

import os
import sys
import numpy as np

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QFileDialog, QComboBox, QSpinBox, QDoubleSpinBox,
    QGroupBox, QFormLayout, QTabWidget, QWidget,
    QMessageBox, QLineEdit, QCheckBox, QTextEdit, QSlider,
)
from PyQt5.QtCore import Qt, QTimer
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qt5agg import NavigationToolbar2QT as NavigationToolbar
import matplotlib.pyplot as plt
# Windows 中文字体支持
plt.rcParams['font.sans-serif'] = ['Microsoft YaHei', 'SimHei', 'DejaVu Sans']
plt.rcParams['axes.unicode_minus'] = False

# ── 导入分析模块 ──
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
from config import CHANNELS_ALL, SAMPLE_RATE
from analysis.spectral import compute_fft, peak_detection, compute_spectrogram, compute_welch_psd
from analysis.allan_variance import run_allan_analysis, detect_bad_frames
from analysis.filter_comparison import run_filter_comparison, plot_comparison_results, print_results_table
from analysis.data_exporter import export_data
from analysis.modal.fdd import FDD
from analysis.modal.mac import MAC
from analysis.modal.damping import half_power_damping, log_dec_damping, batch_compare_damping


# ═══════════════════════════════════════════════════════════════
#  数据导出对话框
# ═══════════════════════════════════════════════════════════════

class ExportDialog(QDialog):
    """数据导出对话框 — 将缓冲区数据导出为 MAT/HDF5"""

    def __init__(self, parent=None, buffer=None, buffer_raw=None):
        super().__init__(parent)
        self.buffer = buffer
        self.buffer_raw = buffer_raw
        self.setWindowTitle("数据导出")
        self.resize(400, 200)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        form = QFormLayout()
        self.fmt_combo = QComboBox()
        self.fmt_combo.addItems(['MAT 文件 (*.mat)', 'HDF5 文件 (*.h5)'])
        form.addRow("导出格式:", self.fmt_combo)

        self.inc_raw = QCheckBox("包含原始数据")
        self.inc_raw.setChecked(True)
        form.addRow(self.inc_raw)

        self.inc_filt = QCheckBox("包含滤波数据")
        self.inc_filt.setChecked(True)
        form.addRow(self.inc_filt)

        layout.addLayout(form)
        layout.addStretch()

        btn_layout = QHBoxLayout()
        self.export_btn = QPushButton("导出")
        self.export_btn.clicked.connect(self._do_export)
        self.cancel_btn = QPushButton("取消")
        self.cancel_btn.clicked.connect(self.reject)
        btn_layout.addStretch()
        btn_layout.addWidget(self.export_btn)
        btn_layout.addWidget(self.cancel_btn)
        layout.addLayout(btn_layout)

    def _do_export(self):
        if self.buffer is None or self.buffer.total_count == 0:
            QMessageBox.warning(self, "提示", "缓冲区无数据，请先采集数据")
            return

        ext = '.mat' if self.fmt_combo.currentIndex() == 0 else '.h5'
        filepath, _ = QFileDialog.getSaveFileName(
            self, "保存数据文件", f"export_data{ext}",
            f"Data files (*{ext})")

        if not filepath:
            return

        t, data_filtered = self.buffer.get_all()
        t_raw, data_raw = self.buffer_raw.get_all() if self.buffer_raw else (t, data_filtered)

        export_data(filepath, t, np.arange(len(t)),
                    data_raw.T, data_filtered.T,
                    metadata={'source': 'MPU6050 Python App'})

        QMessageBox.information(self, "完成", f"数据已导出到:\n{filepath}")
        self.accept()


# ═══════════════════════════════════════════════════════════════
#  数据回放对话框
# ═══════════════════════════════════════════════════════════════

class PlaybackDialog(QDialog):
    """数据回放对话框 — 加载 CSV 文件回放"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("数据回放")
        self.resize(500, 300)
        self.playback_thread = None
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # 文件选择
        file_group = QGroupBox("回放文件")
        file_layout = QHBoxLayout(file_group)
        self.path_label = QLabel("未选择文件")
        self.browse_btn = QPushButton("浏览...")
        self.browse_btn.clicked.connect(self._browse)
        file_layout.addWidget(self.path_label, 1)
        file_layout.addWidget(self.browse_btn)
        layout.addWidget(file_group)

        # 控制
        ctrl_group = QGroupBox("控制")
        ctrl_layout = QHBoxLayout(ctrl_group)
        self.play_btn = QPushButton("▶ 播放")
        self.play_btn.clicked.connect(self._toggle_playback)
        self.play_btn.setEnabled(False)
        self.speed_combo = QComboBox()
        self.speed_combo.addItems(['0.25x', '0.5x', '1x', '2x', '4x'])
        self.speed_combo.setCurrentText('1x')
        ctrl_layout.addWidget(self.play_btn)
        ctrl_layout.addWidget(QLabel("速度:"))
        ctrl_layout.addWidget(self.speed_combo)
        ctrl_layout.addStretch()
        layout.addWidget(ctrl_group)

        # 状态
        self.status_text = QTextEdit()
        self.status_text.setReadOnly(True)
        self.status_text.setMaximumHeight(80)
        self.status_text.setText("就绪 — 请选择一个 CSV 记录文件")
        layout.addWidget(self.status_text)

        self.filepath = ""

    def _browse(self):
        filepath, _ = QFileDialog.getOpenFileName(
            self, "选择 CSV 文件", "recordings", "CSV files (*.csv)")
        if filepath:
            self.filepath = filepath
            self.path_label.setText(os.path.basename(filepath))
            self.play_btn.setEnabled(True)
            self.status_text.setText(f"已加载: {filepath}")

    def _toggle_playback(self):
        if self.playback_thread and self.playback_thread.isRunning():
            self.playback_thread.stop()
            self.play_btn.setText("▶ 播放")
            self.status_text.setText("回放已停止")
        else:
            if not os.path.exists(self.filepath):
                QMessageBox.warning(self, "错误", f"文件不存在: {self.filepath}")
                return
            from analysis.data_playback import CsvPlaybackWorker
            speed = float(self.speed_combo.currentText().replace('x', ''))
            self.playback_thread = CsvPlaybackWorker(self.filepath, speed=speed)
            self.playback_thread.frame_ready.connect(self._on_frame)
            self.playback_thread.start()
            self.play_btn.setText("⏹ 停止")
            self.status_text.setText(f"回放中: {os.path.basename(self.filepath)} ({speed}x)")

    def _on_frame(self, data):
        self.status_text.setText(
            f"回放中 | 帧: {data['frame_count']} | "
            f"AX={data['ax_mg']:.1f} Pitch={data['pitch']:.1f}°"
        )

    def closeEvent(self, event):
        if self.playback_thread and self.playback_thread.isRunning():
            self.playback_thread.stop()
        super().closeEvent(event)


# ═══════════════════════════════════════════════════════════════
#  频谱图对话框 (Spectrogram)
# ═══════════════════════════════════════════════════════════════

class SpectrogramDialog(QDialog):
    """时频图分析对话框 — 短时傅里叶变换"""

    def __init__(self, parent=None, buffer=None):
        super().__init__(parent)
        self.buffer = buffer
        self.setWindowTitle("时频图分析 (Spectrogram)")
        self.resize(900, 600)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # 参数
        ctrl_layout = QHBoxLayout()
        ctrl_layout.addWidget(QLabel("通道:"))
        self.ch_combo = QComboBox()
        self.ch_combo.addItems(CHANNELS_ALL)
        ctrl_layout.addWidget(self.ch_combo)

        ctrl_layout.addWidget(QLabel("NFFT:"))
        self.nfft_spin = QSpinBox()
        self.nfft_spin.setRange(32, 1024)
        self.nfft_spin.setValue(128)
        self.nfft_spin.setSingleStep(32)
        ctrl_layout.addWidget(self.nfft_spin)

        self.analyze_btn = QPushButton("分析")
        self.analyze_btn.clicked.connect(self._analyze)
        ctrl_layout.addWidget(self.analyze_btn)
        ctrl_layout.addStretch()
        layout.addLayout(ctrl_layout)

        # Matplotlib 画布
        self.fig, (self.ax_spec, self.ax_psd) = plt.subplots(
            2, 1, figsize=(8, 5), gridspec_kw={'height_ratios': [2, 1]})
        self.canvas = FigureCanvas(self.fig)
        toolbar = NavigationToolbar(self.canvas, self)
        layout.addWidget(toolbar)
        layout.addWidget(self.canvas, 1)

    def _analyze(self):
        if self.buffer is None or self.buffer.total_count == 0:
            QMessageBox.warning(self, "提示", "缓冲区无数据")
            return

        ch = self.ch_combo.currentIndex()
        t, data = self.buffer.get_channel(ch)
        if len(data) < 128:
            QMessageBox.warning(self, "提示", f"数据不足 ({len(data)} 点)，至少需要 128 点")
            return

        nfft = self.nfft_spin.value()
        fs = SAMPLE_RATE

        try:
            self.ax_spec.cla()
            self.ax_psd.cla()

            # 频谱图
            f, t_spec, Sxx = compute_spectrogram(data, fs, nperseg=nfft)
            print(f"[spectrogram] data={len(data)}, f={f.shape}, t={t_spec.shape}, Sxx={Sxx.shape}, range=[{Sxx.min():.1f}, {Sxx.max():.1f}] dB")

            im = self.ax_spec.pcolormesh(t_spec, f, Sxx, shading='gouraud', cmap='viridis')
            self.ax_spec.set_ylabel('频率 (Hz)')
            self.ax_spec.set_xlabel('时间 (s)')
            self.ax_spec.set_title(f'Spectrogram — {CHANNELS_ALL[ch]}')
            self.fig.colorbar(im, ax=self.ax_spec, label='dB')

            # PSD
            f_psd, psd = compute_welch_psd(data, fs, nperseg=nfft * 2)
            print(f"[spectrogram] PSD: f={f_psd.shape}, range=[{psd.min():.1f}, {psd.max():.1f}] dB")

            self.ax_psd.semilogy(f_psd, 10 ** (psd / 10) if psd[0] < 0 else psd, 'b-')
            self.ax_psd.set_xlabel('频率 (Hz)')
            self.ax_psd.set_ylabel('PSD')
            self.ax_psd.set_title('功率谱密度 (Welch 法)')
            self.ax_psd.grid(True, alpha=0.3)

            self.fig.tight_layout()
            self.canvas.draw()
            print("[spectrogram] draw OK")
        except Exception as e:
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "分析错误", f"频谱图计算失败:\n{e}")


# ═══════════════════════════════════════════════════════════════
#  模态分析对话框 (FDD + MAC + 阻尼)
# ═══════════════════════════════════════════════════════════════

class ModalAnalysisDialog(QDialog):
    """模态分析对话框 — FDD + MAC + 阻尼估计"""

    def __init__(self, parent=None, buffer=None):
        super().__init__(parent)
        self.buffer = buffer
        self.setWindowTitle("模态分析")
        self.resize(1000, 700)
        self.fdd = None
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        # 参数
        ctrl_layout = QHBoxLayout()
        ctrl_layout.addWidget(QLabel("NFFT:"))
        self.nfft_spin = QSpinBox()
        self.nfft_spin.setRange(256, 4096)
        self.nfft_spin.setValue(2048)
        ctrl_layout.addWidget(self.nfft_spin)

        ctrl_layout.addWidget(QLabel("峰值阈值:"))
        self.threshold_spin = QDoubleSpinBox()
        self.threshold_spin.setRange(0.01, 0.5)
        self.threshold_spin.setValue(0.05)
        self.threshold_spin.setSingleStep(0.01)
        ctrl_layout.addWidget(self.threshold_spin)

        self.analyze_btn = QPushButton("运行 FDD")
        self.analyze_btn.clicked.connect(self._run_fdd)
        ctrl_layout.addWidget(self.analyze_btn)
        ctrl_layout.addStretch()
        layout.addLayout(ctrl_layout)

        # Tab: 奇异值 / 振型 / MAC / 阻尼
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        for title in ['奇异值谱', '模态振型', 'MAC 矩阵', '阻尼估计']:
            tab = QWidget()
            tab_layout = QVBoxLayout(tab)

            if title == '阻尼估计':
                # 阻尼估计专属控制面板
                ctrl = QHBoxLayout()
                ctrl.addWidget(QLabel("分析通道:"))
                self.damping_ch_combo = QComboBox()
                self.damping_ch_combo.addItems(CHANNELS_ALL)
                ctrl.addWidget(self.damping_ch_combo)
                self.damping_run_btn = QPushButton("运行阻尼分析")
                self.damping_run_btn.clicked.connect(self._run_damping)
                ctrl.addWidget(self.damping_run_btn)
                ctrl.addStretch()
                tab_layout.addLayout(ctrl)

            fig, ax = plt.subplots(figsize=(8, 4))
            canvas = FigureCanvas(fig)
            toolbar = NavigationToolbar(canvas, tab)
            tab_layout.addWidget(toolbar)
            tab_layout.addWidget(canvas, 1)
            setattr(self, f'fig_{title[:2]}', fig)
            setattr(self, f'ax_{title[:2]}', ax)
            setattr(self, f'canvas_{title[:2]}', canvas)
            self.tabs.addTab(tab, title)

        # 结果文本
        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setMaximumHeight(80)
        layout.addWidget(self.result_text)

    def _run_fdd(self):
        if self.buffer is None or self.buffer.total_count == 0:
            QMessageBox.warning(self, "提示", "缓冲区无数据")
            return

        t, data = self.buffer.get_all()
        nfft = self.nfft_spin.value()
        threshold = self.threshold_spin.value()

        # 去直流：IMU 数据有重力偏置和零偏，不处理会淹没振动峰值
        data_detrend = data - data.mean(axis=1, keepdims=True)

        # 使用所有 6 通道做 FDD
        try:
            self.fdd = FDD(data_detrend, fs=SAMPLE_RATE, nfft=nfft, overlap=0.667)
            self.fdd.run()
            freqs, shapes, damping = self.fdd.identify_modes(
                min_peak_height=threshold, max_modes=6)

            # 奇异值谱
            ax = self.ax_奇异
            ax.cla()
            self.fdd.plot_singular_values(ax=ax, show_modes=True)
            self.fig_奇异.tight_layout()
            self.canvas_奇异.draw()

            # 振型
            ax = self.ax_模态
            ax.cla()
            self.fdd.plot_mode_shapes(ax=ax)
            self.fig_模态.tight_layout()
            self.canvas_模态.draw()

            # MAC
            if shapes:
                mac = MAC(shapes)
                ax = self.ax_MAC
                ax.cla()
                mac.plot(ax=ax)
                self.fig_MAC.tight_layout()
                self.canvas_MAC.draw()

            # 结果文本
            if freqs:
                lines = ['FDD 模态识别结果:']
                for i, (f, d) in enumerate(zip(freqs, damping)):
                    lines.append(f'  模态 {i+1}: f={f:.2f} Hz, 阻尼={d*100:.2f}%')
                self.result_text.setText('\n'.join(lines))
            else:
                self.result_text.setText('未检测到显著模态，请降低峰值阈值或检查数据')

            # 阻尼估计（使用阻尼 tab 中选定的通道）
            dampling_ch = getattr(self, 'damping_ch_combo', None)
            ch = dampling_ch.currentIndex() if dampling_ch else 0
            ax = self.ax_阻尼
            ax.cla()
            self._plot_damping(ax, data_detrend, freqs, channel=ch)
            self.fig_阻尼.tight_layout()
            self.canvas_阻尼.draw()

        except Exception as e:
            QMessageBox.critical(self, "FDD 错误", f"模态分析失败:\n{e}")
            import traceback
            traceback.print_exc()

    def _run_damping(self):
        """独立运行阻尼估计（不需要先运行 FDD）"""
        if self.buffer is None or self.buffer.total_count == 0:
            QMessageBox.warning(self, "提示", "缓冲区无数据，请先采集数据")
            return

        t, data = self.buffer.get_all()
        if data.shape[1] < 256:
            QMessageBox.warning(self, "提示", f"数据不足 ({data.shape[1]} 点)，至少需要 256 点")
            return

        channel = self.damping_ch_combo.currentIndex()
        nfft = self.nfft_spin.value()

        try:
            # 去直流：IMU 数据有重力偏置和零偏
            data_detrend = data - data.mean(axis=1, keepdims=True)

            # 如果 FDD 还没跑，先跑 FDD
            if self.fdd is None:
                self.fdd = FDD(data_detrend, fs=SAMPLE_RATE, nfft=nfft, overlap=0.667)
                self.fdd.run()
                _, shapes, _ = self.fdd.identify_modes(
                    min_peak_height=self.threshold_spin.value(), max_modes=6)

                # 更新奇异值谱
                ax = self.ax_奇异
                ax.cla()
                self.fdd.plot_singular_values(ax=ax, show_modes=True)
                self.fig_奇异.tight_layout()
                self.canvas_奇异.draw()

            freqs = self.fdd.mode_freqs
            if not freqs:
                QMessageBox.warning(self, "提示",
                    "FDD 未检测到显著模态，请检查数据或降低峰值阈值")
                return

            ax = self.ax_阻尼
            ax.cla()
            self._plot_damping(ax, data_detrend, freqs, channel=channel)
            self.fig_阻尼.tight_layout()
            self.canvas_阻尼.draw()

            info = f"通道 {CHANNELS_ALL[channel]}: 检测到 {len(freqs)} 个模态"
            self.result_text.setText(info)

        except Exception as e:
            QMessageBox.critical(self, "阻尼分析错误", f"阻尼估计失败:\n{e}")
            import traceback
            traceback.print_exc()

    def _plot_damping(self, ax, data, freqs, channel=0):
        """在单个图上画阻尼估计"""
        if not freqs:
            ax.text(0.5, 0.5, '无模态数据\n请先点击"运行 FDD"识别模态', ha='center', va='center',
                    transform=ax.transAxes, fontsize=12, color='gray')
            return

        if data.shape[0] <= channel:
            ax.text(0.5, 0.5, f'通道 {channel} 无效', ha='center', va='center',
                    transform=ax.transAxes)
            return

        sig = data[channel]
        if np.var(sig) < 1e-10:
            ax.text(0.5, 0.5, f'通道 {CHANNELS_ALL[channel]} 信号无效（方差过小）',
                    ha='center', va='center', transform=ax.transAxes)
            return

        results = batch_compare_damping(sig, SAMPLE_RATE, freqs)
        f_vals = [r['freq_hz'] for r in results]

        hp = [r['half_power'] if np.isfinite(r['half_power']) else 0 for r in results]
        ld = [r['log_dec'] if np.isfinite(r['log_dec']) else 0 for r in results]

        x = np.arange(len(f_vals))
        w = 0.35
        ax.bar(x - w / 2, hp, w, label='半功率带宽', color='#2196F3', alpha=0.8)
        ax.bar(x + w / 2, ld, w, label='对数衰减', color='#F44336', alpha=0.8)
        ax.set_xticks(x)
        ax.set_xticklabels([f'{f:.1f}' for f in f_vals])
        ax.set_xlabel('频率 (Hz)')
        ax.set_ylabel('阻尼比')
        ax.set_title(f'阻尼估计对比 — {CHANNELS_ALL[channel]}')
        ax.legend()
        ax.grid(True, alpha=0.3)


# ═══════════════════════════════════════════════════════════════
#  Allan 方差对话框
# ═══════════════════════════════════════════════════════════════

class AllanDialog(QDialog):
    """Allan 方差分析对话框 (支持实时缓冲区和 CSV 文件两种数据源)"""

    # CSV 文件通道列名 → 索引映射 (旧 17 列记录文件的回退方案)
    CSV_CHANNEL_MAP = {
        'AX': 2, 'AY': 3, 'AZ': 4,
        'Pitch': 5, 'Roll': 6, 'Yaw': 7,
        'GX': 14, 'GY': 15, 'GZ': 16,
    }

    # 通道 → 候选列名 (按优先级); 优先按表头名解析, 兼容实验导出与记录文件两种格式
    CHANNEL_SOURCES = {
        'AX': ('ax_mg', 'ax_g', 'ax_raw'),
        'AY': ('ay_mg', 'ay_g', 'ay_raw'),
        'AZ': ('az_mg', 'az_g', 'az_raw'),
        'Pitch': ('pitch_deg', 'pitch_filt'),
        'Roll': ('roll_deg', 'roll_filt'),
        'Yaw': ('yaw_deg', 'yaw_filt'),
        'GX': ('gx_dps', 'gx_filt', 'gx_raw'),
        'GY': ('gy_dps', 'gy_filt', 'gy_raw'),
        'GZ': ('gz_dps', 'gz_filt', 'gz_raw'),
    }
    GYRO_SOURCES = ('gx_dps', 'gy_dps', 'gz_dps')

    def __init__(self, parent=None, buffer=None):
        super().__init__(parent)
        self.buffer = buffer
        self.csv_data = None  # CSV 加载数据
        self.csv_header = []
        self.csv_good_mask = None  # 坏帧剔除掩码 (None 表示未剔除)
        self.csv_dropped = 0
        self.csv_fs = SAMPLE_RATE
        self.setWindowTitle("Allan 方差分析")
        self.resize(900, 600)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        ctrl_layout = QHBoxLayout()
        ctrl_layout.addWidget(QLabel("通道:"))

        # 通道选择: 实时缓冲区和 CSV 共用一个通道列表
        self.ch_combo = QComboBox()
        self.ch_combo.addItems(CHANNELS_ALL)
        ctrl_layout.addWidget(self.ch_combo)

        self.csv_fs_label = QLabel("采样率(Hz):")
        ctrl_layout.addWidget(self.csv_fs_label)
        self.csv_fs_spin = QSpinBox()
        self.csv_fs_spin.setRange(1, 1000)
        self.csv_fs_spin.setValue(int(SAMPLE_RATE))
        self.csv_fs_spin.setEnabled(False)
        ctrl_layout.addWidget(self.csv_fs_spin)

        self.load_csv_btn = QPushButton("从 CSV 加载")
        self.load_csv_btn.clicked.connect(self._load_csv)
        ctrl_layout.addWidget(self.load_csv_btn)

        self.analyze_btn = QPushButton("运行 Allan 分析")
        self.analyze_btn.clicked.connect(self._analyze)
        ctrl_layout.addWidget(self.analyze_btn)
        ctrl_layout.addStretch()
        layout.addLayout(ctrl_layout)

        # 数据源提示
        self.source_label = QLabel("数据源: 实时缓冲区")
        self.source_label.setStyleSheet("color: #888; font-style: italic;")
        layout.addWidget(self.source_label)

        # 绘图
        self.fig, (self.ax_allan, self.ax_info) = plt.subplots(
            2, 1, figsize=(8, 5), gridspec_kw={'height_ratios': [3, 1]})
        self.canvas = FigureCanvas(self.fig)
        toolbar = NavigationToolbar(self.canvas, self)
        layout.addWidget(toolbar)
        layout.addWidget(self.canvas, 1)

        self.ax_info.axis('off')

    def _load_csv(self):
        """从 CSV 文件加载数据"""
        path, _ = QFileDialog.getOpenFileName(
            self, "选择 CSV 数据文件", "recordings",
            "CSV 文件 (*.csv);;所有文件 (*.*)")
        if not path:
            return

        try:
            import csv
            rows = []
            with open(path, 'r') as f:
                reader = csv.reader(f)
                header = next(reader, None)
                if header is None:
                    QMessageBox.warning(self, "错误", "空 CSV 文件")
                    return

                # 自动检测列数
                n_cols = len(header)
                for row in reader:
                    if len(row) >= n_cols:
                        rows.append([float(v) if v else 0.0 for v in row])

            if len(rows) < 100:
                QMessageBox.warning(self, "错误", f"CSV 数据不足 ({len(rows)} 行)")
                return

            self.csv_data = np.array(rows)
            self.csv_header = [h.strip() for h in header]
            self.csv_fs = self.csv_fs_spin.value()
            self._build_good_mask()

            drop_txt = f"，已剔除 {self.csv_dropped} 坏帧" if self.csv_dropped else ""
            self.source_label.setText(
                f"数据源: {path} ({self.csv_data.shape[0]} 点 @ {self.csv_fs} Hz{drop_txt})")
            self.csv_fs_spin.setEnabled(True)

            QMessageBox.information(self, "加载完成",
                f"成功加载 {len(rows)} 帧 (剔除坏帧 {self.csv_dropped} 个)\n"
                f"列数: {n_cols}\n时间范围: "
                f"{rows[0][0]:.1f}s ~ {rows[-1][0]:.1f}s")

            # 自动切换到陀螺通道 (GZ 优先, 否则退到 Yaw)
            if self._resolve_column('GZ', n_cols) is not None:
                self.ch_combo.setCurrentText('GZ')
            else:
                self.ch_combo.setCurrentText('Yaw')

        except Exception as e:
            QMessageBox.critical(self, "加载失败", f"读取 CSV 出错:\n{e}")
            import traceback
            traceback.print_exc()

    def _build_good_mask(self):
        """按 crc_ok + 陀螺静态尖峰构建保留掩码

        仅当 CSV 含 crc_ok 列 (实验导出的静态标定文件) 时启用;
        普通记录文件无 crc_ok, 不剔除 (动态数据中 >5 °/s 属正常机动).
        """
        self.csv_good_mask = None
        self.csv_dropped = 0
        if 'crc_ok' not in self.csv_header:
            return

        n = self.csv_data.shape[0]
        crc = self.csv_data[:, self.csv_header.index('crc_ok')]
        gyro_cols = [self.csv_header.index(c) for c in self.GYRO_SOURCES
                     if c in self.csv_header]
        gyro = self.csv_data[:, gyro_cols] if gyro_cols else None
        good = detect_bad_frames(crc=crc, gyro=gyro)
        self.csv_good_mask = good
        self.csv_dropped = int(n - good.sum())

    def _resolve_column(self, ch_name, n_cols):
        """解析通道对应的列索引: 优先按表头名, 回退到固定索引映射"""
        for name in self.CHANNEL_SOURCES.get(ch_name, ()):
            if name in self.csv_header:
                return self.csv_header.index(name)

        if n_cols >= 17:
            col = self.CSV_CHANNEL_MAP.get(ch_name)
        else:
            col = {'AX': 2, 'AY': 3, 'AZ': 4,
                   'Pitch': 5, 'Roll': 6, 'Yaw': 7}.get(ch_name)
        if col is not None and col < n_cols:
            return col
        return None

    def _get_csv_channel_data(self, ch_name):
        """从 CSV 数据中提取指定通道的数据 (已剔除坏帧)"""
        if self.csv_data is None or len(self.csv_data) == 0:
            return None

        n_cols = self.csv_data.shape[1]
        col = self._resolve_column(ch_name, n_cols)
        if col is None:
            QMessageBox.warning(self, "警告",
                f"CSV 文件无通道 '{ch_name}' (共 {n_cols} 列)")
            return None

        data = self.csv_data[:, col]
        if self.csv_good_mask is not None:
            data = data[self.csv_good_mask]
        return data

    def _analyze(self):
        ch_name = self.ch_combo.currentText()
        ch_idx = self.ch_combo.currentIndex()

        # 确定数据源
        if self.csv_data is not None:
            data = self._get_csv_channel_data(ch_name)
            if data is None:
                return
            fs = self.csv_fs
            source_name = "CSV"
        elif self.buffer is not None and self.buffer.total_count > 0:
            t, data = self.buffer.get_channel(ch_idx)
            fs = SAMPLE_RATE
            source_name = "缓冲区"
        else:
            QMessageBox.warning(self, "提示",
                "无数据可用。请连接串口采集数据, 或从 CSV 文件加载。")
            return

        if len(data) < 100:
            QMessageBox.warning(self, "提示", f"数据不足 ({len(data)} 点)")
            return

        self.ax_allan.cla()
        self.ax_info.cla()
        self.ax_info.axis('off')

        # Allan 分析
        results = run_allan_analysis(data, fs)
        tau = results['tau']
        adev = results['adev']
        params = results['params']

        # 绘图
        self.ax_allan.loglog(tau, adev, 'b-', linewidth=2, label='Allan 标准差')
        self.ax_allan.set_xlabel('相关时间 τ (s)')
        self.ax_allan.set_ylabel('Allan 标准差 σ(τ)')
        self.ax_allan.set_title(f'Allan 方差分析 — {ch_name} ({source_name})')
        self.ax_allan.grid(True, alpha=0.3)
        self.ax_allan.legend()

        # 标注关键参数
        info_lines = [
            f"角度随机游走 (ARW): {params.get('angle_random_walk', 'N/A'):.4f} °/√h"
            if np.isfinite(params.get('angle_random_walk', float('nan')))
            else "角度随机游走: 无法估计",
            f"零偏不稳定性: {params.get('bias_instability', 'N/A'):.6f} °/s",
        ]
        if np.isfinite(params.get('rate_random_walk', float('nan'))):
            info_lines.append(
                f"速率随机游走 (RRW): {params['rate_random_walk']:.6f} (°/s)/√h")
            info_lines.append(f"优化 R = {results['R_opt']:.4e}, Q = {results['Q_opt']:.4e}")

        self.ax_info.text(0.05, 0.5, '\n'.join(info_lines), fontsize=10,
                          verticalalignment='center',
                          bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.3))

        self.fig.tight_layout()
        self.canvas.draw()


# ═══════════════════════════════════════════════════════════════
#  滤波对比对话框
# ═══════════════════════════════════════════════════════════════

class FilterCompareDialog(QDialog):
    """滤波算法批量对比对话框"""

    def __init__(self, parent=None, buffer=None):
        super().__init__(parent)
        self.buffer = buffer
        self.buffer_raw = None
        self.setWindowTitle("滤波算法对比")
        self.resize(1000, 700)
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)

        ctrl_layout = QHBoxLayout()
        ctrl_layout.addWidget(QLabel("测试通道:"))
        self.ch_combo = QComboBox()
        self.ch_combo.addItems(CHANNELS_ALL)
        ctrl_layout.addWidget(self.ch_combo)

        self.run_btn = QPushButton("运行对比")
        self.run_btn.clicked.connect(self._run_comparison)
        ctrl_layout.addWidget(self.run_btn)
        ctrl_layout.addStretch()
        layout.addLayout(ctrl_layout)

        # 绘图
        self.fig, self.ax = plt.subplots(figsize=(10, 5))
        self.canvas = FigureCanvas(self.fig)
        toolbar = NavigationToolbar(self.canvas, self)
        layout.addWidget(toolbar)
        layout.addWidget(self.canvas, 1)

        # 结果表格
        self.result_text = QTextEdit()
        self.result_text.setReadOnly(True)
        self.result_text.setMaximumHeight(200)
        layout.addWidget(self.result_text)

    def _run_comparison(self):
        if self.buffer is None or self.buffer.total_count == 0:
            QMessageBox.warning(self, "提示", "缓冲区无数据")
            return

        ch = self.ch_combo.currentIndex()
        t, data = self.buffer.get_channel(ch)
        if len(data) < 10:
            QMessageBox.warning(self, "提示", "数据不足")
            return

        self.run_btn.setEnabled(False)
        self.run_btn.setText("运行中...")

        try:
            results = run_filter_comparison(data[:5000], fs=SAMPLE_RATE)
            from analysis.filter_comparison import FILTER_CONFIGS

            # 绘图
            self.ax.cla()
            sorted_results = sorted(results, key=lambda r: r['snr'] if np.isfinite(r['snr']) else -1,
                                    reverse=True)

            plot_n = min(5, len(results))
            colors = plt.cm.viridis(np.linspace(0.2, 0.9, plot_n))
            plot_len = min(500, len(data))

            self.ax.plot(data[:plot_len], 'k-', linewidth=1, alpha=0.5, label='原始')

            for i in range(plot_n):
                self.ax.plot(sorted_results[i]['filtered'][:plot_len],
                            color=colors[i], linewidth=1.2,
                            label=f"{sorted_results[i]['name']} (SNR={sorted_results[i]['snr']:.1f}dB)")

            self.ax.set_xlabel('采样点')
            self.ax.set_ylabel('幅值')
            self.ax.set_title(f'滤波算法对比 — {CHANNELS_ALL[ch]}')
            self.ax.legend(fontsize=8)
            self.ax.grid(True, alpha=0.3)
            self.fig.tight_layout()
            self.canvas.draw()

            # 结果表格
            lines = [f"{'滤波器':<18} {'参数':<15} {'RMSE':<10} {'SNR(dB)':<12} {'耗时(ms)':<10}"]
            lines.append('-' * 65)
            for r in sorted_results:
                lines.append(f"{r['name']:<18} {r['param_str']:<15} "
                           f"{r['rmse']:<10.3f} {r['snr']:<12.1f} {r['time_ms']:<10.3f}")
            self.result_text.setText('\n'.join(lines))

        except Exception as e:
            QMessageBox.critical(self, "错误", f"滤波对比失败:\n{e}")
            import traceback
            traceback.print_exc()
        finally:
            self.run_btn.setEnabled(True)
            self.run_btn.setText("运行对比")
