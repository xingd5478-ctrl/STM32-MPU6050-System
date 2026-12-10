"""系统配置常量"""

# ====== 串口配置 ======
DEFAULT_BAUD = 460800
DEFAULT_TIMEOUT = 0.005  # 5ms 超时 — 100fps 下每帧 10ms, 需快速响应
ACK_BYTE = 0xA5

# ====== 协议常量 ======
FRAME_QUAT_ACCEL = 0xAA55
FRAME_SIZE = 30
FRAME_PAYLOAD_LEN = 24
FRAME_CRC_BYTES = 2
FRAME_DATA_START = 6  # q0 starts at byte 6 (header + seq = 6 bytes)

# 原始 6 轴帧 (FRAME_RAW_6AXIS)
FRAME_RAW_6AXIS = 0xAADD
FRAME_RAW_SIZE = 20             # header 6 + accel 6 + gyro 6 + crc 2 = 20
FRAME_RAW_PAYLOAD_LEN = 18      # bytes before CRC (header 6+accel 6+gyro 6 = 18)
FRAME_RAW_DATA_START = 6        # accel starts at byte 6

# 0xBADD 遥测帧 —— 固件 Task_Comm 当前实际发送的帧（40B，CRC 覆盖 0..37）
# 布局见 下位机/stm32mpu6050/Core/Src/tasks/app_tasks.c 第 334~354 行注释
FRAME_BADD_TELEMETRY = 0xBADD
BADD_FRAME_SIZE = 40
BADD_CRC_LEN = 38               # CRC16 覆盖前 38 字节

# ====== 数据转换 ======
ACCEL_SCALE = 16384.0  # ±2g 量程对应的 LSB/g
ACCEL_TO_MG = 1000.0 / ACCEL_SCALE  # raw → mg
GYRO_SCALE = 131.0    # ±250dps 量程对应的 LSB/(°/s) (MCU 配置为 MPU6050_GYRO_FS_250DPS)
DEG_TO_10TH = 10.0  # degree → 0.1° units

# ====== 显示通道 ======
CHANNELS_ACCEL = ['AX', 'AY', 'AZ']
CHANNELS_ANGLE = ['Pitch', 'Roll', 'Yaw']
CHANNELS_GYRO = ['GX', 'GY', 'GZ']
CHANNELS_ALL = CHANNELS_ACCEL + CHANNELS_ANGLE + CHANNELS_GYRO  # 9 通道
N_CHANNELS = len(CHANNELS_ALL)

# ====== 显示颜色 ======
COLOR_ACCEL = ['#ff4444', '#44bb44', '#4488ff']  # R, G, B for accel
COLOR_ANGLE = ['#ff6644', '#44ff44', '#4488ff']  # orange, green, blue for angle
COLOR_GYRO = ['#ff44ff', '#ffaa00', '#00cccc']   # magenta, orange, cyan for gyro
COLOR_FILTERED = ['#ffffff', '#ffffff', '#ffffff', '#ffffff', '#ffffff', '#ffffff',
                  '#ffffff', '#ffffff', '#ffffff']  # white for all filtered channels

# ====== 波形显示 ======
DEFAULT_BUFFER_SIZE = 6000  # 60s × 100fps = 6000 样本
UPDATE_INTERVAL_MS = 33  # ~30 FPS
SPECTRUM_INTERVAL_MS = 300  # 0.3s
N_FFT = 512
SAMPLE_RATE = 100.0  # Hz (100fps)

# ====== 滤波器参数范围 ======
FILTER_TYPES = [
    '关闭',           # 0
    '移动平均',        # 1
    '巴特沃斯低通',    # 2
    '中值滤波',        # 3
    '指数加权平均',    # 4
    '互补滤波',        # 5
    '自适应卡尔曼',    # 6
    '卡尔曼滤波',      # 7
]
