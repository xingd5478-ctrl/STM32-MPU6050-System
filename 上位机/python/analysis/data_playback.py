"""数据回放引擎 — 加载 CSV 记录文件并模拟串口数据流

将之前录制的 CSV 文件按原始时间戳回放，发出与 SerialReaderThread
相同格式的数据信号，实现对已记录数据的离线分析和显示。
"""

import csv
import time
import threading
import numpy as np
from collections import OrderedDict

from PyQt5.QtCore import QThread, pyqtSignal, QTimer


class CsvPlaybackWorker(QThread):
    """CSV 数据回放工作线程

    从 CSV 文件读取数据，按原始时间间隔逐帧发出。
    """

    frame_ready = pyqtSignal(object)  # dict 与 SerialReaderThread 格式一致

    def __init__(self, filepath, speed=1.0, loop=False, parent=None):
        super().__init__(parent)
        self.filepath = filepath
        self.speed = speed
        self.loop = loop
        self._running = False
        self._paused = False

    def run(self):
        # 读取 CSV
        rows = self._load_csv()
        if not rows:
            return

        self._running = True
        frame_count = 0
        t0 = rows[0]['time']

        while self._running:
            for i, row in enumerate(rows):
                while self._paused and self._running:
                    self.msleep(50)

                if not self._running:
                    return

                # 计算等待时间
                if i > 0:
                    dt = (row['time'] - rows[i - 1]['time']) / self.speed
                    if dt > 0:
                        self.msleep(int(dt * 1000))

                frame_count += 1
                data = {
                    'seq': int(row['frame']),
                    'q': np.array([0.0, 0.0, 0.0, 0.0]),
                    'ax_mg': row['ax_mg'],
                    'ay_mg': row['ay_mg'],
                    'az_mg': row['az_mg'],
                    'pitch': row['pitch_deg'],
                    'roll': row['roll_deg'],
                    'yaw': row['yaw_deg'],
                    'frame_count': frame_count,
                    'error_count': 0,
                    'dropped': 0,
                }
                self.frame_ready.emit(data)

            if not self.loop:
                break

        self._running = False

    def _load_csv(self):
        """加载 CSV 文件"""
        rows = []
        with open(self.filepath, 'r', newline='') as f:
            reader = csv.DictReader(f)
            for row in reader:
                rows.append({
                    'time': float(row['time']),
                    'frame': int(row['frame']),
                    'ax_mg': float(row['ax_mg']),
                    'ay_mg': float(row['ay_mg']),
                    'az_mg': float(row['az_mg']),
                    'pitch_deg': float(row.get('pitch_filt', row.get('pitch_deg', 0))),
                    'roll_deg': float(row.get('roll_filt', row.get('roll_deg', 0))),
                    'yaw_deg': float(row.get('yaw_filt', row.get('yaw_deg', 0))),
                })
        return rows

    def stop(self):
        self._running = False

    def set_speed(self, speed):
        self.speed = max(0.1, speed)

    def toggle_pause(self):
        self._paused = not self._paused
        return self._paused
