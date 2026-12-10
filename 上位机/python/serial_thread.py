"""串口读取线程 — QThread 实现 (数据记录直接在线程内完成)"""

import time
import numpy as np
import serial
from PyQt5.QtCore import QThread, pyqtSignal

from config import FRAME_SIZE, FRAME_RAW_SIZE, BADD_FRAME_SIZE, ACK_BYTE
from protocol import (parse_frame, parse_raw_frame, parse_badd_frame,
                      quaternion_to_euler, accel_to_mg, gyro_to_dps)
from fusion import FusionPipeline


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
        self._last_header = None
        self._dropped = 0
        self._recorder = None  # DataRecorder 引用 (由主线程设置)
        self._record_start_time = 0.0  # 记录起始时间
        self._last_signal_time = 0.0  # 上次发送 GUI 信号的时间
        self._fusion = FusionPipeline()  # 上位机融合流水线 (校准+滤波+Madgwick)

    def run(self):
        self._running = True
        try:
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

    def _channels_from_fusion(self, accel_raw, gyro_raw):
        """把一帧原始六轴喂进融合流水线，输出 9 通道列表与是否含陀螺。

        返回 raw = [ax_mg, ay_mg, az_mg, pitch, roll, yaw, gx_dps, gy_dps, gz_dps]
        """
        fusion_result = self._fusion.process(
            accel_raw, gyro_raw,
            int(time.time() * 1000)  # PC 时间戳代替 MCU 时间戳
        )

        accel_mg = fusion_result.get('accel_mg', np.zeros(3))
        if isinstance(accel_mg, np.ndarray):
            ax_mg = [float(accel_mg[0]), float(accel_mg[1]), float(accel_mg[2])]
        else:
            ax_mg = [0.0, 0.0, 0.0]

        pitch = float(fusion_result.get('pitch', 0.0))
        roll = float(fusion_result.get('roll', 0.0))
        yaw = float(fusion_result.get('yaw', 0.0))

        gyro_dps = fusion_result.get('gyro_dps', np.zeros(3))
        if isinstance(gyro_dps, np.ndarray):
            g = [float(gyro_dps[0]), float(gyro_dps[1]), float(gyro_dps[2])]
        else:
            g = [0.0, 0.0, 0.0]

        return ax_mg + [pitch, roll, yaw] + g

    def _process_buffer(self):
        """缓冲区帧同步与解析 — 每帧使用独立时间戳

        支持三种帧类型:
        - 0xAA55 (FRAME_QUAT_ACCEL, 30B): 四元数+加速度 → 欧拉角
        - 0xAADD (FRAME_RAW_6AXIS,  20B): 原始6轴 → 角速度 (°/s)
        - 0xBADD (FRAME_BADD_TELEMETRY, 40B): 固件当前实际发送的遥测帧
        """
        while len(self._buffer) >= 2:
            header = (self._buffer[0], self._buffer[1])

            # 判断帧类型并获取帧长
            if header == (0xAA, 0x55):
                frame_len = FRAME_SIZE
            elif header == (0xAA, 0xDD):
                frame_len = FRAME_RAW_SIZE
            elif header == (0xBA, 0xDD):
                frame_len = BADD_FRAME_SIZE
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

            mcu_extra = None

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

            elif header == (0xBA, 0xDD):
                # ── 0xBADD 遥测帧：固件 Task_Comm 实际发送 ──
                result = parse_badd_frame(frame)
                if result is None:
                    self._buffer = self._buffer[frame_len:]
                    self._error_count += 1
                    continue

                # 加速度/陀螺走同一条融合流水线（校准 → 死区 → Madgwick 出 roll/pitch）
                raw = self._channels_from_fusion(result['accel_raw'], result['gyro_raw'])
                # 偏航以 MCU 端卡尔曼为准（已融合磁力计），不用上位机 Madgwick 的偏航
                raw[5] = float(result['yaw'])
                has_gyro = True
                mcu_extra = {
                    'mag_heading': result['mag_heading'],
                    'gyro_yaw': result['gyro_yaw'],
                    'kf_gain': result['kf_gain'],
                    'kf_updated': result['kf_updated'],
                    'emergency_stop': result['emergency_stop'],
                    'missed_cycles': result['missed_cycles'],
                }

            else:
                result = parse_raw_frame(frame)
                if result is None:
                    self._buffer = self._buffer[frame_len:]
                    self._error_count += 1
                    continue

                # 上位机融合流水线: 校准 → 滤波 → Madgwick → 欧拉角
                raw = self._channels_from_fusion(result['accel_raw'], result['gyro_raw'])
                has_gyro = True

            self._buffer = self._buffer[frame_len:]

            self._frame_count += 1

            # 丢帧检测（0xBADD 是 8 位序号，旧协议是 15 位；换帧类型时重置基准）
            mask = 0xFF if header == (0xBA, 0xDD) else 0x7FFF
            if header == self._last_header and self._last_seq >= 0:
                expected = (self._last_seq + 1) & mask
                if result['seq'] != expected:
                    self._dropped += 1
            self._last_header = header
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
                if mcu_extra is not None:
                    data['mcu_extra'] = mcu_extra
                self.frame_ready.emit(data)

    def stop(self):
        self._running = False
        self.wait(200)  # 读超时 1ms，线程应在 200ms 内退出，避免卡 UI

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
