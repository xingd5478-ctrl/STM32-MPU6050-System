
#!/usr/bin/env python3
"""MPU6050 数据采集系统 — Python 版上位机

功能: 串口数据接收、实时波形显示、滤波、频谱分析、3D姿态、数据记录
用法: pip install -r requirements.txt && python main.py
"""

import sys
import time
import numpy as np
import pyqtgraph as pg
import serial.tools.list_ports

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QGroupBox, QComboBox, QPushButton, QLabel,
    QTabWidget, QSpinBox, QFormLayout, QMessageBox,
    QLineEdit, QCheckBox,
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

from config import (
    DEFAULT_BUFFER_SIZE, UPDATE_INTERVAL_MS, SPECTRUM_INTERVAL_MS,
    N_FFT, SAMPLE_RATE, CHANNELS_ALL, FILTER_TYPES,
    COLOR_ACCEL, COLOR_ANGLE, COLOR_GYRO, CHANNELS_GYRO,
)
from data_buffer import DataBuffer
from filters import FilterManager
from serial_thread import SerialReaderThread
from recorder import DataRecorder
from analysis.ui.analysis_dialogs import (
    ExportDialog, PlaybackDialog, SpectrogramDialog,
    ModalAnalysisDialog, AllanDialog, FilterCompareDialog,
)

pg.setConfigOptions(antialias=True)


class MainWindow(QMainWindow):
    """主窗口 — 串口配置 + 实时波形 + 频谱 + 3D姿态"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("MPU6050 数据采集系统 - Python 版")
        self.resize(1200, 720)

        # ── 核心数据 ──
        self.buffer = DataBuffer(9, DEFAULT_BUFFER_SIZE)
        self.buffer_raw = DataBuffer(9, DEFAULT_BUFFER_SIZE)
        self.filter_mgr = FilterManager('关闭', 6)  # 滤波只在 6 个传感器通道
        self.recorder = DataRecorder()
        self.serial_thread = None

        self.start_time = time.time()
        self.frame_count = 0
        self.error_count = 0
        self.dropped = 0
        self.current_raw = [0.0] * 9
        self.current_filt = [0.0] * 9
        self.recording = False
        self.rec_end_time = None
        self._fps_times = []
        self._fps_value = 0.0
        self._last_fps_frame = 0       # 用于真实帧率计算
        self._last_fps_time = 0.0

        # FFT 状态
        self.fft_channel = 0
        self._fft_dirty = False

        # ── 构建 UI ──
        self._build_ui()
        self._setup_timers()
        self._build_menu()

    # ═══════════════════════════════════════════════
    #  UI 构建
    # ═══════════════════════════════════════════════

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setSpacing(4)

        # ── 左侧面板 ──
        left = QWidget()
        left.setFixedWidth(260)
        left_layout = QVBoxLayout(left)
        left_layout.setSpacing(6)

        self._build_serial_panel(left_layout)
        self._build_filter_panel(left_layout)
        self._build_recording_panel(left_layout)
        self._build_status_panel(left_layout)
        left_layout.addStretch()

        # ── 右侧 Tab ──
        self.tab_widget = QTabWidget()
        self._build_waveform_tab()
        self._build_spectrum_tab()
        self._build_attitude_tab()

        main_layout.addWidget(left)
        main_layout.addWidget(self.tab_widget, 1)

        self.statusBar().showMessage("就绪 — 请连接串口")
        self._refresh_ports()

    def _build_serial_panel(self, parent):
        grp = QGroupBox("串口配置")
        fm = QFormLayout(grp)
        port_row = QHBoxLayout()
        self.port_combo = QComboBox()
        self.port_combo.setMinimumWidth(120)
        port_row.addWidget(self.port_combo)
        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.clicked.connect(self._refresh_ports)
        port_row.addWidget(self.refresh_btn)
        fm.addRow("端口:", port_row)

        self.baud_combo = QComboBox()
        for b in ['9600', '19200', '38400', '57600', '115200', '230400', '460800', '921600']:
            self.baud_combo.addItem(b)
        self.baud_combo.setCurrentText('460800')
        fm.addRow("波特率:", self.baud_combo)

        self.connect_btn = QPushButton("连接")
        self.connect_btn.clicked.connect(self._toggle_serial)
        self.connect_btn.setMinimumHeight(32)
        fm.addRow(self.connect_btn)

        # CLI 命令输入
        cli_row = QHBoxLayout()
        self.cli_input = QLineEdit()
        self.cli_input.setPlaceholderText("MCU 命令 (如 dlpf 2)")
        self.cli_input.returnPressed.connect(self._send_cli)
        self.cli_input.setEnabled(False)
        self.cli_send_btn = QPushButton("发送")
        self.cli_send_btn.clicked.connect(self._send_cli)
        self.cli_send_btn.setEnabled(False)
        cli_row.addWidget(self.cli_input, 1)
        cli_row.addWidget(self.cli_send_btn)
        fm.addRow("CLI:", cli_row)

        self.cli_status = QLabel("")
        self.cli_status.setStyleSheet("font-family: 'Consolas', monospace; font-size: 11px; color: #888;")
        fm.addRow(self.cli_status)

        parent.addWidget(grp)

    def _build_filter_panel(self, parent):
        grp = QGroupBox("滤波配置")
        fm = QFormLayout(grp)

        self.filter_combo = QComboBox()
        self.filter_combo.addItems(FILTER_TYPES)
        self.filter_combo.currentTextChanged.connect(self._on_filter_change)
        fm.addRow("类型:", self.filter_combo)

        self.param_label = QLabel("窗口:")
        self.param_spin = QSpinBox()
        self.param_spin.setRange(1, 100)
        self.param_spin.setValue(10)
        self.param_spin.valueChanged.connect(self._on_filter_param_change)
        fm.addRow(self.param_label, self.param_spin)

        self.reset_filter_btn = QPushButton("重置滤波器")
        self.reset_filter_btn.clicked.connect(lambda: self.filter_mgr.reset_all())
        fm.addRow(self.reset_filter_btn)

        parent.addWidget(grp)

    def _build_recording_panel(self, parent):
        grp = QGroupBox("数据记录")
        layout = QVBoxLayout(grp)

        self.rec_btn = QPushButton("开始记录")
        self.rec_btn.clicked.connect(self._toggle_recording)
        self.rec_btn.setEnabled(False)
        layout.addWidget(self.rec_btn)

        self.rec_label = QLabel("未记录")
        layout.addWidget(self.rec_label)

        # ── 定时自动停止 ──
        timer_row = QHBoxLayout()
        self.rec_timer_check = QCheckBox("定时停止")
        timer_row.addWidget(self.rec_timer_check)
        self.rec_hours_spin = QSpinBox()
        self.rec_hours_spin.setRange(0, 24)
        self.rec_hours_spin.setValue(3)
        self.rec_hours_spin.setSuffix(" 时")
        self.rec_hours_spin.setEnabled(False)
        timer_row.addWidget(self.rec_hours_spin)
        self.rec_mins_spin = QSpinBox()
        self.rec_mins_spin.setRange(0, 59)
        self.rec_mins_spin.setValue(0)
        self.rec_mins_spin.setSuffix(" 分")
        self.rec_mins_spin.setEnabled(False)
        timer_row.addWidget(self.rec_mins_spin)
        layout.addLayout(timer_row)

        self.rec_timer_check.toggled.connect(self.rec_hours_spin.setEnabled)
        self.rec_timer_check.toggled.connect(self.rec_mins_spin.setEnabled)

        self.rec_countdown = QLabel("")
        self.rec_countdown.setStyleSheet("font-family: 'Consolas', monospace; font-size: 13px; color: #ff8800; font-weight: bold;")
        self.rec_countdown.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.rec_countdown)

        parent.addWidget(grp)

    def _build_status_panel(self, parent):
        grp = QGroupBox("状态信息")
        layout = QVBoxLayout(grp)
        self.status_labels = {}
        for key in ['帧数', '帧率', '掉帧', '错误', '序列号']:
            w = QLabel(f"{key}: 0")
            w.setStyleSheet("font-family: 'Consolas', monospace; font-size: 12px;")
            layout.addWidget(w)
            self.status_labels[key] = w

        self.status_filter = QLabel("滤波: 关闭")
        self.status_filter.setStyleSheet("font-family: 'Consolas', monospace; font-size: 12px;")
        layout.addWidget(self.status_filter)

        parent.addWidget(grp)

    # ── Tab: 波形 ──

    def _build_waveform_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        # 加速度
        self.accel_plot = pg.PlotWidget(title="加速度 (mg)")
        self.accel_plot.setLabel('left', '加速度', units='mg')
        self.accel_plot.setLabel('bottom', '时间', units='s')
        self.accel_plot.showGrid(x=True, y=True, alpha=0.3)
        self.accel_plot.addLegend(offset=(-1, 1))
        self.accel_curves = []
        for name, color in zip(['AX', 'AY', 'AZ'], COLOR_ACCEL):
            c = self.accel_plot.plot(pen=pg.mkPen(color, width=1.5), name=name)
            self.accel_curves.append(c)
        layout.addWidget(self.accel_plot, stretch=1)

        # 角度
        self.angle_plot = pg.PlotWidget(title="角度 (°)")
        self.angle_plot.setLabel('left', '角度', units='deg')
        self.angle_plot.setLabel('bottom', '时间', units='s')
        self.angle_plot.showGrid(x=True, y=True, alpha=0.3)
        self.angle_plot.addLegend(offset=(-1, 1))
        self.angle_curves = []
        for name, color in zip(['Pitch', 'Roll', 'Yaw'], COLOR_ANGLE):
            c = self.angle_plot.plot(pen=pg.mkPen(color, width=1.5), name=name)
            self.angle_curves.append(c)
        layout.addWidget(self.angle_plot, stretch=1)

        # 陀螺仪
        self.gyro_plot = pg.PlotWidget(title="角速度 (°/s)")
        self.gyro_plot.setLabel('left', '角速度', units='dps')
        self.gyro_plot.setLabel('bottom', '时间', units='s')
        self.gyro_plot.showGrid(x=True, y=True, alpha=0.3)
        self.gyro_plot.addLegend(offset=(-1, 1))
        self.gyro_curves = []
        for name, color in zip(CHANNELS_GYRO, COLOR_GYRO):
            c = self.gyro_plot.plot(pen=pg.mkPen(color, width=1.5), name=name)
            self.gyro_curves.append(c)
        layout.addWidget(self.gyro_plot, stretch=1)

        self.tab_widget.addTab(tab, "波形")

    # ── Tab: 频谱 ──

    def _build_spectrum_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)

        top = QHBoxLayout()
        top.addWidget(QLabel("分析通道:"))
        self.fft_ch_combo = QComboBox()
        self.fft_ch_combo.addItems(CHANNELS_ALL)
        self.fft_ch_combo.currentIndexChanged.connect(
            lambda i: setattr(self, 'fft_channel', i))
        top.addWidget(self.fft_ch_combo)
        top.addStretch()
        layout.addLayout(top)

        self.spec_plot = pg.PlotWidget(title="频谱分析")
        self.spec_plot.setLabel('left', '幅值', units='dB')
        self.spec_plot.setLabel('bottom', '频率', units='Hz')
        self.spec_plot.showGrid(x=True, y=True, alpha=0.3)
        self.spec_curve = self.spec_plot.plot(pen=pg.mkPen('#ff8800', width=2))
        self.spec_peaks = pg.ScatterPlotItem(symbol='o', brush='r', size=8)
        self.spec_plot.addItem(self.spec_peaks)

        self.spec_info = QLabel("")
        layout.addWidget(self.spec_info)
        layout.addWidget(self.spec_plot, stretch=1)

        self.tab_widget.addTab(tab, "频谱")

    # ── Tab: 3D 姿态 ──

    def _build_attitude_tab(self):
        try:
            import pyqtgraph.opengl as gl
            self.gl = gl
            self.attitude_view = gl.GLViewWidget()
            self.attitude_view.setCameraPosition(distance=4, elevation=30, azimuth=45)
            self.attitude_view.setBackgroundColor('k')

            self._build_cube()
            self._build_axes()

            self.tab_widget.addTab(self.attitude_view, "3D姿态")
        except ImportError:
            label = QLabel("需要 PyOpenGL:\n  pip install PyOpenGL")
            label.setAlignment(Qt.AlignCenter)
            self.tab_widget.addTab(label, "3D姿态")
        except Exception as e:
            label = QLabel(f"3D 初始化失败: {e}")
            label.setAlignment(Qt.AlignCenter)
            self.tab_widget.addTab(label, "3D姿态")

    def _build_cube(self):
        s = 0.8
        verts = np.array([
            [-s, -s, -s], [s, -s, -s], [s, s, -s], [-s, s, -s],
            [-s, -s, s],  [s, -s, s],  [s, s, s],  [-s, s, s],
        ])
        faces = np.array([
            [0, 1, 2], [0, 2, 3],  # back
            [4, 5, 6], [4, 6, 7],  # front
            [0, 1, 5], [0, 5, 4],  # bottom
            [3, 2, 6], [3, 6, 7],  # top
            [0, 3, 7], [0, 7, 4],  # left
            [1, 2, 6], [1, 6, 5],  # right
        ])
        face_colors = np.array([
            [0.2, 0.2, 0.8, 0.85],  # back  blue
            [0.8, 0.2, 0.2, 0.85],  # front red
            [0.2, 0.8, 0.2, 0.85],  # bottom green
            [0.8, 0.8, 0.2, 0.85],  # top yellow
            [0.8, 0.2, 0.8, 0.85],  # left purple
            [0.2, 0.8, 0.8, 0.85],  # right cyan
        ])
        colors = np.repeat(face_colors, 2, axis=0)

        self.cube_mesh = self.gl.GLMeshItem(
            vertexes=verts, faces=faces, faceColors=colors,
            smooth=False, shader='shaded', glOptions='opaque',
        )
        self.attitude_view.addItem(self.cube_mesh)

    def _build_axes(self):
        """坐标轴 (RGB = XYZ)"""
        L = 1.8
        for color, axis in [('r', 0), ('g', 1), ('b', 2)]:
            pts = np.zeros((2, 3))
            pts[1, axis] = L
            line = self.gl.GLLinePlotItem(
                pos=pts, color=pg.glColor(color), width=3,
            )
            self.attitude_view.addItem(line)

    # ═══════════════════════════════════════════════
    #  串口
    # ═══════════════════════════════════════════════

    def _refresh_ports(self):
        self.port_combo.clear()
        try:
            ports = list(serial.tools.list_ports.comports())
            for p in ports:
                label = f"{p.device} — {p.description}" if p.description else p.device
                self.port_combo.addItem(p.device, label)
            if not ports:
                self.port_combo.addItem("无可用串口")
        except Exception:
            self.port_combo.addItem("扫描失败")

    def _toggle_serial(self):
        if self.serial_thread and self.serial_thread.isRunning():
            self._disconnect()
        else:
            self._connect()

    def _connect(self):
        port = self.port_combo.currentText()
        if port in ("无可用串口", "扫描失败", ""):
            QMessageBox.warning(self, "错误", "请选择有效串口")
            return
        baud = int(self.baud_combo.currentText())

        # ── 清空旧状态 ──
        self.buffer.clear()
        self.buffer_raw.clear()
        self.filter_mgr.reset_all()
        self.frame_count = 0
        self.error_count = 0
        self.dropped = 0
        self._fps_times = []
        self._fps_value = 0.0
        self._last_fps_frame = 0
        self._last_fps_time = 0.0
        self.current_raw = [0.0] * 9
        self.current_filt = [0.0] * 9
        self._fft_dirty = False
        self.start_time = time.time()

        self.serial_thread = SerialReaderThread(port, baud)
        self.serial_thread.set_recorder(self.recorder)
        self.serial_thread.frame_ready.connect(self._on_frame)
        self.serial_thread.error_occurred.connect(self._on_serial_error)
        self.serial_thread.cli_response.connect(self._on_cli_response)
        self.serial_thread.start()

        self.connect_btn.setText("断开")
        self.connect_btn.setStyleSheet("background-color: #ff5555; color: white; font-weight: bold;")
        self.rec_btn.setEnabled(True)
        self.cli_input.setEnabled(True)
        self.cli_send_btn.setEnabled(True)
        self.cli_input.setFocus()
        self.statusBar().showMessage(f"已连接: {port} @ {baud}")

    def _disconnect(self):
        if self.recording:
            self._toggle_recording()
        if self.serial_thread:
            self.serial_thread.stop()
            self.serial_thread = None
        self.connect_btn.setText("连接")
        self.connect_btn.setStyleSheet("")
        self.rec_btn.setEnabled(False)
        self.cli_input.setEnabled(False)
        self.cli_send_btn.setEnabled(False)
        self.cli_input.setText("")
        self.cli_status.setText("")
        self.statusBar().showMessage("已断开")

    def _on_serial_error(self, msg):
        self.statusBar().showMessage(f"错误: {msg}")
        self._disconnect()

    def _send_cli(self):
        """发送 CLI 命令到 MCU"""
        cmd = self.cli_input.text().strip()
        if not cmd or not self.serial_thread:
            return
        self.serial_thread.send_command(cmd)
        self.cli_status.setText(f"> {cmd}")
        self.cli_input.clear()

    def _on_cli_response(self, line):
        """显示 CLI 响应文本"""
        self.cli_status.setText(line.strip())

    # ═══════════════════════════════════════════════
    #  数据处理
    # ═══════════════════════════════════════════════

    def _on_frame(self, data):
        """新帧到达 (主线程, Qt 自动队列, 约 30Hz)"""
        self.frame_count = data['frame_count']
        self.error_count = data['error_count']
        self.dropped = data['dropped']

        # FPS 统计: 用真实帧计数差计算, EMA 平滑 (不受 GUI 30Hz 节流影响)
        now = time.time()
        if self._last_fps_time > 0:
            dt = now - self._last_fps_time
            df = self.frame_count - self._last_fps_frame
            instant_fps = df / dt if dt > 0 else 0
            self._fps_value = 0.9 * self._fps_value + 0.1 * instant_fps  # EMA 平滑
        else:
            self._fps_value = 0
        self._last_fps_time = now
        self._last_fps_frame = self.frame_count

        # 原始值 (9 通道: ax, ay, az, pitch, roll, yaw, gx, gy, gz)
        self.current_raw = [
            data['ax_mg'], data['ay_mg'], data['az_mg'],
            data['pitch'], data['roll'], data['yaw'],
            data.get('gx_dps', 0.0),
            data.get('gy_dps', 0.0),
            data.get('gz_dps', 0.0),
        ]

        # 滤波 (前 6 通道)
        for i in range(6):
            self.current_filt[i] = self.filter_mgr.apply(i, self.current_raw[i])
        # 陀螺通道 (7-9) 直通
        self.current_filt[6] = self.current_raw[6]
        self.current_filt[7] = self.current_raw[7]
        self.current_filt[8] = self.current_raw[8]

        # 入缓冲
        t = now - self.start_time
        self.buffer.push(np.array(self.current_filt), t)
        self.buffer_raw.push(np.array(self.current_raw), t)

        # 更新状态 (显示真实传感器帧率, 而非 GUI 节流后的信号频率)
        self.status_labels['帧数'].setText(f"帧数: {self.frame_count}")
        self.status_labels['帧率'].setText(f"帧率: {self._fps_value:.0f} FPS")
        self.status_labels['掉帧'].setText(f"掉帧: {self.dropped}")
        self.status_labels['错误'].setText(f"错误: {self.error_count}")
        self.status_labels['序列号'].setText(f"序列号: {data['seq']}")

        self._fft_dirty = True

    # ═══════════════════════════════════════════════
    #  定时器更新
    # ═══════════════════════════════════════════════

    def _update_plots(self):
        """更新波形 (30 FPS)"""
        t, d = self.buffer.get_recent()
        if len(t) < 2:
            return

        for i in range(3):
            self.accel_curves[i].setData(t, d[i])
        for i in range(3):
            self.angle_curves[i].setData(t, d[3 + i])
        for i in range(3):
            self.gyro_curves[i].setData(t, d[6 + i])

        # 滚动窗口: 显示最近 10 秒
        x_max = t[-1]
        x_min = max(t[0], x_max - 10.0)
        self.accel_plot.setXRange(x_min, x_max)
        self.angle_plot.setXRange(x_min, x_max)
        self.gyro_plot.setXRange(x_min, x_max)

    def _update_spectrum(self):
        """更新频谱 (~3 Hz)"""
        if not self._fft_dirty:
            return
        self._fft_dirty = False

        try:
            _, d = self.buffer.get_channel(self.fft_channel)
            if len(d) < N_FFT:
                self.spec_info.setText(f"频谱待采集 ({len(d)}/{N_FFT} 点)")
                return

            window = np.hanning(N_FFT)
            data_seg = d[-N_FFT:] * window
            fft = np.fft.rfft(data_seg)
            mag = np.abs(fft) / N_FFT
            freqs = np.fft.rfftfreq(N_FFT, d=1.0 / SAMPLE_RATE)

            self.spec_curve.setData(freqs, 20 * np.log10(mag + 1e-10))

            # 峰值检测
            peaks = []
            for i in range(2, len(mag) - 1):
                if mag[i] > mag[i - 1] and mag[i] > mag[i + 1]:
                    if mag[i] > 0.01:
                        peaks.append((freqs[i], 20 * np.log10(mag[i] + 1e-10)))

            if peaks:
                peaks.sort(key=lambda x: x[1], reverse=True)
                top5 = peaks[:5]
                px, py = zip(*top5)
                self.spec_peaks.setData(pos=np.column_stack((px, py)))
                info = "  |  ".join([f"{f:.1f}Hz ({a:.0f}dB)" for f, a in top5])
                self.spec_info.setText(f"峰值: {info}")
            else:
                self.spec_peaks.setData(pos=np.empty((0, 2)))
                self.spec_info.setText("频谱已就绪")
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.spec_info.setText(f"频谱错误: {e}")

    def _update_attitude(self):
        """更新 3D 姿态 (10 Hz)"""
        if not hasattr(self, 'cube_mesh'):
            return

        raw = self.current_filt
        roll = np.radians(raw[4])
        pitch = np.radians(raw[3])
        yaw = np.radians(raw[5])

        Rx = np.array([
            [1, 0, 0],
            [0, np.cos(roll), -np.sin(roll)],
            [0, np.sin(roll), np.cos(roll)],
        ])
        Ry = np.array([
            [np.cos(pitch), 0, np.sin(pitch)],
            [0, 1, 0],
            [-np.sin(pitch), 0, np.cos(pitch)],
        ])
        Rz = np.array([
            [np.cos(yaw), -np.sin(yaw), 0],
            [np.sin(yaw), np.cos(yaw), 0],
            [0, 0, 1],
        ])
        R = Rz @ Ry @ Rx

        T = np.eye(4)
        T[:3, :3] = R
        self.cube_mesh.setTransform(T)

    # ═══════════════════════════════════════════════
    #  滤波控制
    # ═══════════════════════════════════════════════

    def _on_filter_change(self, name):
        self.filter_mgr.change_filter(name)
        self.status_filter.setText(f"滤波: {name}")

        param_cfg = {
            '关闭':          ('-', 0, 0, 0),
            '移动平均':      ('窗口:', 10, 3, 50),
            '巴特沃斯低通':  ('截止(Hz):', 5, 1, 12),
            '中值滤波':      ('窗口:', 7, 3, 21),
            '指数加权平均':  ('α×100:', 30, 1, 99),
            '互补滤波':      ('α×100:', 98, 90, 999),
            '卡尔曼滤波':    ('Q×1000:', 1, 1, 100),
            '自适应卡尔曼':  ('强度:', 10, 1, 50),
        }
        label, val, vmin, vmax = param_cfg.get(name, ('参数:', 10, 1, 100))
        self.param_label.setText(label)
        self.param_spin.setRange(vmin, vmax)
        self.param_spin.setValue(val)

    def _on_filter_param_change(self, value):
        name = self.filter_combo.currentText()
        for f in self.filter_mgr.filters:
            if name == '移动平均':
                f.buffer = type(f.buffer)(maxlen=value)
            elif name == '巴特沃斯低通':
                f.set_cutoff(float(value))
            elif name == '中值滤波':
                f.buffer = type(f.buffer)(maxlen=value if value % 2 else value + 1)
            elif name == '指数加权平均':
                f.alpha = value / 100.0
            elif name == '互补滤波':
                f.alpha = value / 100.0
            elif name == '卡尔曼滤波':
                f.Q = value / 1000.0
            elif name == '自适应卡尔曼':
                f.scale_max = float(value)

    # ═══════════════════════════════════════════════
    #  记录
    # ═══════════════════════════════════════════════

    def _toggle_recording(self):
        if not self.recording:
            path = self.recorder.start()
            self.recording = True

            # 清零串口线程内的起始时间 (下一帧到达时自动设为实际时间)
            if self.serial_thread:
                self.serial_thread._record_start_time = 0.0

            # 设置自动停止时间
            if self.rec_timer_check.isChecked():
                total_sec = self.rec_hours_spin.value() * 3600 + self.rec_mins_spin.value() * 60
                self.rec_end_time = time.time() + total_sec
            else:
                self.rec_end_time = None

            self.rec_btn.setText("停止记录")
            self.rec_btn.setStyleSheet("background-color: #ff5555; color: white;")
            self.statusBar().showMessage(f"记录开始: {path}")
        else:
            self._stop_recording(manual=True)

    def _stop_recording(self, manual=False):
        """停止记录，manual=False 表示定时自动触发"""
        path, count = self.recorder.stop()
        self.recording = False
        self.rec_end_time = None
        self.rec_countdown.setText("")
        self.rec_btn.setText("开始记录")
        self.rec_btn.setStyleSheet("")
        self.rec_label.setText(f"已保存: {count} 点")
        if manual:
            self.statusBar().showMessage(f"记录完成: {path} ({count} 点)")
        else:
            self.statusBar().showMessage(f"⏰ 定时结束: {path} ({count} 点)")
            QMessageBox.information(self, "记录完成",
                f"定时记录已自动停止\n\n保存路径: {path}\n总点数: {count}")

    def _check_recording_timer(self):
        """每秒检查一次：倒计时更新 + 超时自动停止 + 记录状态刷新"""
        # 刷新记录状态（显示来自串口线程的实际记录点数）
        if self.recording and self.recorder.is_recording:
            self.rec_label.setText(f"记录中: {self.recorder.point_count} 点")

        if not self.recording or self.rec_end_time is None:
            return
        remain = int(self.rec_end_time - time.time())
        if remain <= 0:
            self._stop_recording(manual=False)
            return
        h, r = divmod(remain, 3600)
        m, s = divmod(r, 60)
        self.rec_countdown.setText(f"⏱ 剩余 {h:02d}:{m:02d}:{s:02d}")

    # ═══════════════════════════════════════════════
    #  生命周期
    # ═══════════════════════════════════════════════

    def _setup_timers(self):
        self.plot_timer = QTimer()
        self.plot_timer.timeout.connect(self._update_plots)
        self.plot_timer.start(UPDATE_INTERVAL_MS)

        self.spectrum_timer = QTimer()
        self.spectrum_timer.timeout.connect(self._update_spectrum)
        self.spectrum_timer.start(SPECTRUM_INTERVAL_MS)

        self.attitude_timer = QTimer()
        self.attitude_timer.timeout.connect(self._update_attitude)
        self.attitude_timer.start(100)

        # 记录倒计时检查 (1 秒间隔)
        self.rec_check_timer = QTimer()
        self.rec_check_timer.timeout.connect(self._check_recording_timer)
        self.rec_check_timer.start(1000)

    # ═══════════════════════════════════════════════
    #  分析工具菜单
    # ═══════════════════════════════════════════════

    def _build_menu(self):
        menu = self.menuBar().addMenu("分析(&A)")

        actions = [
            ("数据导出(&E)...", self._open_export, 'Ctrl+E'),
            ("数据回放(&P)...", self._open_playback, 'Ctrl+P'),
            None,  # separator
            ("时频图(&S)...", self._open_spectrogram, 'Ctrl+Shift+S'),
            ("模态分析(&M)...", self._open_modal, 'Ctrl+M'),
            ("阻尼估计(&D)...", self._open_damping, None),
            None,
            ("Allan 方差(&V)...", self._open_allan, 'Ctrl+Shift+V'),
            ("滤波对比(&C)...", self._open_filter_compare, None),
        ]

        for item in actions:
            if item is None:
                menu.addSeparator()
            else:
                label, handler, shortcut = item
                act = menu.addAction(label, handler)
                if shortcut:
                    act.setShortcut(shortcut)

    def _open_export(self):
        dlg = ExportDialog(self, self.buffer, self.buffer_raw)
        dlg.exec_()

    def _open_playback(self):
        dlg = PlaybackDialog(self)
        dlg.exec_()

    def _open_spectrogram(self):
        dlg = SpectrogramDialog(self, self.buffer)
        dlg.exec_()

    def _open_modal(self):
        dlg = ModalAnalysisDialog(self, self.buffer)
        dlg.exec_()

    def _open_damping(self):
        """打开阻尼估计（复用模态分析对话框）"""
        dlg = ModalAnalysisDialog(self, self.buffer)
        dlg.tabs.setCurrentIndex(3)  # 切换到阻尼估计 tab
        dlg.exec_()

    def _open_allan(self):
        dlg = AllanDialog(self, self.buffer)
        dlg.exec_()

    def _open_filter_compare(self):
        dlg = FilterCompareDialog(self, self.buffer)
        dlg.exec_()

    def closeEvent(self, event):
        self.plot_timer.stop()
        self.spectrum_timer.stop()
        self.attitude_timer.stop()
        self.rec_check_timer.stop()
        if self.recording:
            self.recorder.stop()
        if self.serial_thread:
            self.serial_thread.stop()
        super().closeEvent(event)


def main():
    app = pg.mkQApp()
    app.setFont(QFont('Microsoft YaHei', 9))
    app.setApplicationName("MPU6050 Data Acquisition")
    win = MainWindow()
    win.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
