"""串口读取线程 — QThread 实现 (数据记录直接在线程内完成)"""

import time
import numpy as np
import serial
from PyQt5.QtCore import QThread, pyqtSignal

from config import FRAME_SIZE, FRAME_RAW_SIZE, ACK_BYTE
from protocol import parse_frame, parse_raw_frame, quaternion_to_euler, accel_to_mg, gyro_to_dps
from fusion import FusionPipeline


def _try_set_low_latency(port_name: str):
    """尝试将 Windows USB 串口延迟定时器设为 1ms (CH340/CP210x 等)

    默认 16ms 延迟会导致数据成批到达, 降低有效采样率.
    静默失败 (无 ctypes 或非 Windows 时忽略).
    """
    try:
        import ctypes
        from ctypes import wintypes
        handle = ctypes.windll.kernel32.CreateFileW(
            rf"\\.\{port_name}",
            0x80000000 | 0x40000000,  # GENERIC_READ | GENERIC_WRITE
            0, None, 3, 0, None,      # OPEN_EXISTING
        )
        if handle == wintypes.HANDLE(-1).value:
            return
        # COMMTIMEOUTS: ReadIntervalTimeout=1ms, others=0
        buf = (ctypes.c_uint32 * 5)(1, 0, 0, 0, 0)
        ctypes.windll.kernel32.SetCommTimeouts(handle, buf)
        ctypes.windll.kernel32.CloseHandle(handle)
    except Exception:
        pass  # non-Windows or missing ctypes


class SerialReaderThread(QThread):
    """串口数据读取与帧解析线程

    关键优化:
    - CSV 记录直接在此线程完成, 不受 Qt 主线程瓶颈影响
    - 每帧使用独立 time.time() 确保 CSV 时间戳精确
    - 主动设置 Windows USB 延迟定时器为 1ms
    - 串口读循环无 msleep, 依赖 timeout 自然阻塞
    - GUI 信号按 30Hz 上限节流, 避免事件队列无限堆积
    """

    frame_ready = pyqtSignal(object)  # dict 已解析帧 (仅用于 GUI 显示)
    error_occurred = pyqtSignal(str)
    cli_response = pyqtSignal(str)  # CLI 文本响应
    connected = pyqtSignal()
    disconnected = pyqtSignal()

    def __init__(self, port: str, baud: int = 460800, parent=None):
        super().__init__(parent)
        self.port = port
        self.baud = baud
        self._running = False
        self._ser = None
        self._buffer = bytearray()
        self._cli_line = bytearray()  # CLI 文本行缓冲
        self._frame_count = 0
        self._error_count = 0
        self._last_seq = -1
        self._dropped = 0
        self._recorder = None  # DataRecorder 引用 (由主线程设置)
        self._record_start_time = 0.0  # 记录起始时间
        self._last_signal_time = 0.0  # 上次发送 GUI 信号的时间
        self._fusion = FusionPipeline()  # 上位机融合流水线 (校准+滤波+Madgwick)

    def run(self):
        self._running = True
        try:
            # 尝试降低 USB 串口延迟 (Windows)
            _try_set_low_latency(self.port)

            self._ser = serial.Serial(
                port=self.port,
                baudrate=self.baud,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=0.001,  # 1ms 超时 — 100fps 下每 10ms 一帧, 需尽快响应 ACK
            )
            self._ser.reset_input_buffer()
            self.connected.emit()
        except serial.SerialException as e:
            self.error_occurred.emit(f"无法打开串口: {e}")
            return

        while self._running:
            try:
                # 批量读取: 一次取尽可能多的数据, 减少 Python 函数调用次数
                # 100fps × 30B = 3000B/s, 大缓冲区确保不丢数据
                chunk = self._ser.read(4096)
                if chunk:
                    self._buffer.extend(chunk)
                    self._process_buffer()
                # 无数据时 read() 等待 timeout(2ms) 后返回空 bytes
            except serial.SerialException as e:
                self.error_occurred.emit(f"串口错误: {e}")
                break
            except Exception as e:
                import traceback
                traceback.print_exc()
                self.error_occurred.emit(f"数据解析异常: {e}")
                self._buffer.clear()
                # 不中断循环, 继续接收后续数据

        try:
            if self._ser and self._ser.is_open:
                self._ser.close()
        except Exception:
            pass
        self.disconnected.emit()

    def _process_buffer(self):
        """缓冲区帧同步与解析 — 每帧使用独立时间戳

        支持两种帧类型:
        - 0xAA55 (FRAME_QUAT_ACCEL, 30B): 四元数+加速度 → 欧拉角
        - 0xAADD (FRAME_RAW_6AXIS,  20B): 原始6轴 → 角速度 (°/s)
        """
        while len(self._buffer) >= 2:
            header = (self._buffer[0], self._buffer[1])

            # 判断帧类型并获取帧长
            if header == (0xAA, 0x55):
                frame_len = FRAME_SIZE
            elif header == (0xAA, 0xDD):
                frame_len = FRAME_RAW_SIZE
            else:
                # 非帧数据：尝试收集 CLI 文本行
                c = self._buffer.pop(0)
                if 32 <= c < 127 or c in (13, 10):
                    if c in (13, 10):
                        if self._cli_line:
                            line = self._cli_line.decode('utf-8', errors='replace')
                            self.cli_response.emit(line)
                            self._cli_line = bytearray()
                    else:
                        self._cli_line.append(c)
                continue

            if len(self._buffer) < frame_len:
                break

            frame = bytes(self._buffer[:frame_len])

            if header == (0xAA, 0x55):
                result = parse_frame(frame)
                if result is None:
                    self._buffer = self._buffer[frame_len:]
                    self._error_count += 1
                    continue
                roll, pitch, yaw = quaternion_to_euler(result['q'])
                ax_mg, ay_mg, az_mg = accel_to_mg(result['accel'])
                raw = [float(ax_mg), float(ay_mg), float(az_mg),
                       float(pitch), float(roll), float(yaw),
                       0.0, 0.0, 0.0]  # 无陀螺数据
                has_gyro = False
            else:
                result = parse_raw_frame(frame)
                if result is None:
                    self._buffer = self._buffer[frame_len:]
                    self._error_count += 1
                    continue

                # 上位机融合流水线: 校准 → 滤波 → Madgwick → 欧拉角
                if self._frame_count < 5:
                    print(f"[DEBUG] frame #{result['seq']} accel={result['accel_raw']} gyro={result['gyro_raw']}")
                fusion_result = self._fusion.process(
                    result['accel_raw'], result['gyro_raw'],
                    int(time.time() * 1000)  # PC 时间戳代替 MCU 时间戳
                )

                # 从融合结果获取数据
                ax_mg = fusion_result.get('accel_mg', 0.0)
                # 确保是 3 元素
                if isinstance(ax_mg, np.ndarray):
                    ax_mg_list = [float(ax_mg[0]), float(ax_mg[1]), float(ax_mg[2])]
                else:
                    ax_mg_list = [0.0, 0.0, 0.0]

                pitch = float(fusion_result.get('pitch', 0.0))
                roll = float(fusion_result.get('roll', 0.0))
                yaw = float(fusion_result.get('yaw', 0.0))

                # 使用融合流水线输出的已校准+死区陀螺 dps
                gyro_dps = fusion_result.get('gyro_dps', np.zeros(3))
                if isinstance(gyro_dps, np.ndarray):
                    gx_dps = float(gyro_dps[0])
                    gy_dps = float(gyro_dps[1])
                    gz_dps = float(gyro_dps[2])
                else:
                    gx_dps = gy_dps = gz_dps = 0.0

                raw = ax_mg_list + [pitch, roll, yaw, gx_dps, gy_dps, gz_dps]
                has_gyro = True

            self._buffer = self._buffer[frame_len:]

            self._frame_count += 1

            # 丢帧检测
            if self._last_seq >= 0:
                expected = (self._last_seq + 1) & 0x7FFF
                if result['seq'] != expected:
                    self._dropped += 1
            self._last_seq = result['seq']

            # 回传 ACK
            try:
                self._ser.write(bytes([ACK_BYTE]))
            except Exception:
                pass

            # ── 每帧独立时间戳 (确保 CSV 时间精确) ──
            frame_now = time.time()

            # ── 数据记录: 在此线程直接写入 CSV (全部帧, 100Hz) ──
            if self._recorder and self._recorder.is_recording:
                if self._record_start_time <= 0:
                    self._record_start_time = frame_now
                t = frame_now - self._record_start_time
                self._recorder.write(t, result['seq'], raw, raw)

            # ── GUI 信号: 最多 30Hz 节流 ──
            if frame_now - self._last_signal_time >= (1.0 / 30.0):
                self._last_signal_time = frame_now
                data = {
                    'seq': result['seq'],
                    'ax_mg': raw[0],
                    'ay_mg': raw[1],
                    'az_mg': raw[2],
                    'pitch': raw[3],
                    'roll': raw[4],
                    'yaw': raw[5],
                    'gx_dps': raw[6],
                    'gy_dps': raw[7],
                    'gz_dps': raw[8],
                    'has_gyro': has_gyro,
                    'frame_count': self._frame_count,
                    'error_count': self._error_count,
                    'dropped': self._dropped,
                }
                self.frame_ready.emit(data)

    def stop(self):
        self._running = False
        self.wait(2000)

    def set_recorder(self, recorder):
        """设置 DataRecorder 引用 (由主线程调用)"""
        self._recorder = recorder

    def send_command(self, cmd: str):
        """发送 CLI 命令到 MCU（通过同一个串口）"""
        if self._ser and self._ser.is_open:
            try:
                self._ser.write((cmd + '\r').encode())
            except Exception as e:
                self.error_occurred.emit(f"CLI 发送失败: {e}")
