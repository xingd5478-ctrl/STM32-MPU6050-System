"""数据记录器 — CSV 格式 (线程安全)"""

import os
import csv
import threading
from datetime import datetime


class DataRecorder:
    """将实时数据写入 CSV 文件 (线程安全)"""

    def __init__(self, base_dir: str = "recordings"):
        self.base_dir = base_dir
        self.file = None
        self.writer = None
        self.is_recording = False
        self.point_count = 0
        self.filepath = ""
        self._lock = threading.Lock()

    def start(self) -> str:
        """开始记录，返回文件路径"""
        with self._lock:
            os.makedirs(self.base_dir, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.filepath = os.path.join(self.base_dir, f"mpu6050_{ts}.csv")
            self.file = open(self.filepath, 'w', newline='')
            self.writer = csv.writer(self.file)
            self.writer.writerow([
                'time', 'frame',
                'ax_mg', 'ay_mg', 'az_mg',
                'pitch_deg', 'roll_deg', 'yaw_deg',
                'gx_dps', 'gy_dps', 'gz_dps',
                'ax_filt', 'ay_filt', 'az_filt',
                'pitch_filt', 'roll_filt', 'yaw_filt',
                'gx_filt', 'gy_filt', 'gz_filt',
            ])
            self.is_recording = True
            self.point_count = 0
        return self.filepath

    def write(self, t: float, frame: int,
              raw: list[float], filtered: list[float]):
        """写入一行数据 (线程安全)

        raw[0:6]   = [ax_mg, ay_mg, az_mg, pitch, roll, yaw]
        raw[6:9]   = [gx_dps, gy_dps, gz_dps]  (可选, 默认 0)
        filtered 同理
        """
        if not self.is_recording or self.writer is None:
            return

        # 补齐到 9 列
        def _pad9(v):
            v = list(v)
            while len(v) < 9:
                v.append(0.0)
            return v[:9]

        raw9 = _pad9(raw)
        filt9 = _pad9(filtered)
        row = [f"{t:.3f}", frame]
        row += [f"{v:.2f}" for v in raw9]
        row += [f"{v:.2f}" for v in filt9]
        with self._lock:
            if not self.is_recording:
                return
            self.writer.writerow(row)
            self.point_count += 1
            if self.point_count % 100 == 0:
                self.file.flush()

    def stop(self):
        with self._lock:
            if self.file:
                self.file.flush()
                self.file.close()
                self.file = None
                self.writer = None
            self.is_recording = False
        return self.filepath, self.point_count
