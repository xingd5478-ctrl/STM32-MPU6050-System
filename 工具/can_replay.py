#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""can_replay.py -- STM32-MPU6050 惯性节点 CAN 报文离线编解码 / 回放 / 自检工具

背景
----
下位机 (STM32F103C8T6 + MPU6050) 通过 CAN1 @ 500 kbit/s、100 Hz 输出 4 个标准帧:

    0x180 IMU_ACCEL   加速度 (int16 原始 LSB, 1/16384 g)
    0x181 IMU_GYRO    角速度 (int16, 0.1 deg/s 定点)
    0x182 IMU_YAW     偏航角组 (yaw / gyro_yaw / mag_heading, 0.1 deg)
    0x183 IMU_STATUS  卡尔曼状态 (kf_gain x1000, flags, 保留字节)

    每帧 byte6 = alive_counter (0..255 循环, 每个 ID 独立)
    每帧 byte7 = crc8 (CRC-8/SAE-J1850, poly=0x1D, init=0xFF, xorout=0xFF),
                 覆盖 byte0..byte6

功能
----
    --selftest        编解码 round-trip 自检 + CRC/定点/alive 校验 +
                      DBC 与固件头文件布局交叉校验 (CI / 无硬件环境用, 退出码 0/1)
    --replay FILE     回放一个 "每行一帧" 的文本日志并解码打印
    --gen N           生成 N 帧正弦运动合成数据 (100 Hz) 写入日志文件
    --channel can0    检测到 python-can 时真实发送 (无则清晰提示并 dry-run)

依赖
----
    仅 Python 标准库. python-can 是可选依赖, 只有 --channel 真实发送时才需要.

用法示例
--------
    python 工具/can_replay.py --selftest
    python 工具/can_replay.py --gen 400 --out can_log.txt
    python 工具/can_replay.py --replay can_log.txt
    python 工具/can_replay.py --replay can_log.txt --channel can0 --bitrate 500000

日志格式 (--replay 接受以下 4 种, 自动识别)
-------------------------------------------
    0x180 11 22 33 44 55 66 77 88         本工具 --gen 生成格式
    180#1122334455667788                  candump -L 的负载部分
    can0 180 [8] 11 22 33 44 55 66 77 88  candump 默认输出
    11 22 33 44 55 66 77 88               纯 8 字节 (需配合 --id 指定 CAN ID)

编码约定
--------
    源码注释/文档字符串用中文, 但所有"打印到终端"的字符串一律用 ASCII:
    Windows 中文控制台默认 cp936, 混合输出容易出现乱码, ASCII 输出在任何
    终端、重定向到文件、粘贴进报告时都不会出问题.

作者: STM32-MPU6050-System 项目组 (CAN 输出模块配套工具)
"""

import argparse
import math
import re
import sys
from collections import namedtuple
from pathlib import Path

# =============================================================================
# 1. 报文定义 (必须与 Core/Src/bsp_can.c 和 can/mpu6050_imu.dbc 严格一致)
# =============================================================================

CAN_ID_ACCEL = 0x180
CAN_ID_GYRO = 0x181
CAN_ID_YAW = 0x182
CAN_ID_STATUS = 0x183

FRAME_NAMES = {
    CAN_ID_ACCEL: "IMU_ACCEL",
    CAN_ID_GYRO: "IMU_GYRO",
    CAN_ID_YAW: "IMU_YAW",
    CAN_ID_STATUS: "IMU_STATUS",
}

DLC = 8            # 数据场固定 8 字节
OFF_ALIVE = 6      # alive_counter 字节偏移
OFF_CRC = 7        # crc8 字节偏移
CRC_COVER = 7      # crc8 覆盖 byte0..byte6

# CRC-8/SAE-J1850 参数 (与 bsp_can.c 的 can_crc8() 完全一致)
CRC8_POLY = 0x1D
CRC8_INIT = 0xFF
CRC8_XOROUT = 0xFF
CRC8_CHECK = 0x4B          # crc8(b"123456789") 的标准校验值

# 信号表: (名字, 起始字节, 位宽, 是否有符号, 缩放因子, 单位, 类型, 固件头文件宏)
#   类型 kind: "data" = 物理量, "alive" = 帧计数, "crc" = 校验
#   起始字节 * 8 = DBC 里的 Intel 起始位
Signal = namedtuple("Signal", "name off bits signed factor unit kind macro")

SIGNALS = {
    CAN_ID_ACCEL: (
        Signal("ACCEL_AX", 0, 16, True, 1.0 / 16384.0, "g", "data", "BSP_CAN_ACCEL_OFF_AX"),
        Signal("ACCEL_AY", 2, 16, True, 1.0 / 16384.0, "g", "data", "BSP_CAN_ACCEL_OFF_AY"),
        Signal("ACCEL_AZ", 4, 16, True, 1.0 / 16384.0, "g", "data", "BSP_CAN_ACCEL_OFF_AZ"),
        Signal("ACCEL_ALIVE_CNT", 6, 8, False, 1.0, "", "alive", "BSP_CAN_OFF_ALIVE"),
        Signal("ACCEL_CRC8", 7, 8, False, 1.0, "", "crc", "BSP_CAN_OFF_CRC"),
    ),
    CAN_ID_GYRO: (
        Signal("GYRO_GX", 0, 16, True, 0.1, "deg/s", "data", "BSP_CAN_GYRO_OFF_GX"),
        Signal("GYRO_GY", 2, 16, True, 0.1, "deg/s", "data", "BSP_CAN_GYRO_OFF_GY"),
        Signal("GYRO_GZ", 4, 16, True, 0.1, "deg/s", "data", "BSP_CAN_GYRO_OFF_GZ"),
        Signal("GYRO_ALIVE_CNT", 6, 8, False, 1.0, "", "alive", "BSP_CAN_OFF_ALIVE"),
        Signal("GYRO_CRC8", 7, 8, False, 1.0, "", "crc", "BSP_CAN_OFF_CRC"),
    ),
    CAN_ID_YAW: (
        Signal("YAW", 0, 16, True, 0.1, "deg", "data", "BSP_CAN_YAW_OFF_YAW"),
        Signal("GYRO_YAW", 2, 16, True, 0.1, "deg", "data", "BSP_CAN_YAW_OFF_GYRO_YAW"),
        Signal("MAG_HEADING", 4, 16, True, 0.1, "deg", "data", "BSP_CAN_YAW_OFF_MAG_HEADING"),
        Signal("YAW_ALIVE_CNT", 6, 8, False, 1.0, "", "alive", "BSP_CAN_OFF_ALIVE"),
        Signal("YAW_CRC8", 7, 8, False, 1.0, "", "crc", "BSP_CAN_OFF_CRC"),
    ),
    CAN_ID_STATUS: (
        Signal("KF_GAIN", 0, 16, False, 0.001, "", "data", "BSP_CAN_STATUS_OFF_KF_GAIN"),
        Signal("YAW_FLAGS", 2, 8, False, 1.0, "", "data", "BSP_CAN_STATUS_OFF_FLAGS"),
        Signal("STATUS_RSVD", 3, 24, False, 1.0, "", "data", "BSP_CAN_STATUS_OFF_RESERVED"),
        Signal("STATUS_ALIVE_CNT", 6, 8, False, 1.0, "", "alive", "BSP_CAN_OFF_ALIVE"),
        Signal("STATUS_CRC8", 7, 8, False, 1.0, "", "crc", "BSP_CAN_OFF_CRC"),
    ),
}

# 0x183 flags 位定义 -> DBC VAL_ 枚举 (值 = bit0*1 + bit1*2)
FLAG_VALUES = {
    0: "KF_IDLE_MAG_INVALID",
    1: "KF_UPDATED_MAG_INVALID",
    2: "KF_IDLE_MAG_VALID",
    3: "KF_UPDATED_MAG_VALID",
}
FLAG_BIT_KF_UPDATED = 0x01
FLAG_BIT_MAG_VALID = 0x02

# 陀螺仪定点换算常数 (与 bsp_can.h 的 BSP_CAN_GYRO_DPS_X10_MUL/DIV 一致)
GYRO_DPS_X10_MUL = 10
GYRO_DPS_X10_DIV = 131
GYRO_LSB_PER_DPS = 131.0

# 固件头文件里的其它需要在自检中交叉校验的宏
HEADER_EXPECT = {
    "BSP_CAN_DLC": DLC,
    "BSP_CAN_OFF_CRC": OFF_CRC,
    "BSP_CAN_CRC_COVER_LEN": CRC_COVER,
    "BSP_CAN_ID_IMU_ACCEL": CAN_ID_ACCEL,
    "BSP_CAN_ID_IMU_GYRO": CAN_ID_GYRO,
    "BSP_CAN_ID_IMU_YAW": CAN_ID_YAW,
    "BSP_CAN_ID_IMU_STATUS": CAN_ID_STATUS,
    "BSP_CAN_PRESCALER": 4,
    "BSP_CAN_TS1": 15,
    "BSP_CAN_TS2": 2,
    "BSP_CAN_SJW": 1,
}

# 项目内路径 (以本文件位置反推仓库根目录, 避免依赖当前工作目录)
REPO_ROOT = Path(__file__).resolve().parent.parent
DBC_PATH = REPO_ROOT / "下位机" / "stm32mpu6050" / "can" / "mpu6050_imu.dbc"
HEADER_PATH = REPO_ROOT / "下位机" / "stm32mpu6050" / "Core" / "Inc" / "bsp_can.h"


# =============================================================================
# 2. CRC-8 / 定点换算 (与 C 实现逐位等价)
# =============================================================================

def crc8(data):
    """CRC-8/SAE-J1850: poly=0x1D, init=0xFF, xorout=0xFF, 不反射.

    对应 bsp_can.c 中的 static can_crc8().
    """
    crc = CRC8_INIT
    for byte in bytearray(data):
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ CRC8_POLY) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc ^ CRC8_XOROUT


def trunc_div(a, b):
    """C 语言整数除法: 向零截断 (Python 的 // 是向下取整, 负数结果不同)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def gyro_raw_to_dps_x10(raw):
    """陀螺仪原始 LSB -> 0.1 deg/s 定点.

    对应 bsp_can.c 中的 gyro_raw_to_dps_x10():
        dps_x10 = raw * 10 / 131      (整数, 向零截断)
    例: 131 -> 10 (即 1.0 deg/s), -131 -> -10, 32767 -> 2501.
    """
    return trunc_div(raw * GYRO_DPS_X10_MUL, GYRO_DPS_X10_DIV)


def round_half_away(value):
    """四舍五入, 0.5 远离零 (与 C 里 v + 0.5f / v - 0.5f 的写法一致)."""
    if value >= 0.0:
        return int(value + 0.5)
    return int(value - 0.5)


def signal_range(bits, signed):
    """返回该位宽信号可表达的 (最小值, 最大值)."""
    if signed:
        return -(1 << (bits - 1)), (1 << (bits - 1)) - 1
    return 0, (1 << bits) - 1


def to_raw(sig, physical):
    """物理量 -> 原始整数, 带位宽饱和 (对应固件里的 sat_i16 / gain_to_u16)."""
    lo, hi = signal_range(sig.bits, sig.signed)
    if sig.factor:
        raw = round_half_away(physical / sig.factor)
    else:
        raw = int(physical)
    return max(lo, min(hi, raw))


# =============================================================================
# 3. 帧编码 / 解码
# =============================================================================

def encode_frame(can_id, values, alive):
    """按 SIGNALS 布局打包一帧, 自动填 alive_counter 和 crc8.

    values: {信号名: 物理量}, 缺省按 0 处理.
    返回: 8 字节 bytes.
    """
    if can_id not in SIGNALS:
        raise ValueError("unknown CAN ID: 0x%03X" % can_id)
    if not 0 <= alive <= 0xFF:
        raise ValueError("alive_counter out of range 0..255: %d" % alive)

    buf = bytearray(DLC)
    for sig in SIGNALS[can_id]:
        if sig.kind != "data":
            continue
        if sig.bits % 8 != 0:
            raise ValueError("signal %s is not byte aligned (bits=%d)"
                             % (sig.name, sig.bits))
        raw = to_raw(sig, values.get(sig.name, 0.0))
        nbytes = sig.bits // 8
        buf[sig.off:sig.off + nbytes] = int(raw).to_bytes(
            nbytes, "little", signed=sig.signed)

    buf[OFF_ALIVE] = alive & 0xFF
    buf[OFF_CRC] = crc8(buf[:CRC_COVER])
    return bytes(buf)


def decode_frame(can_id, data):
    """解码一帧, 返回 (物理量字典, 元信息字典).

    元信息: crc_ok / crc / alive / raw (各信号原始整数)
    """
    if can_id not in SIGNALS:
        raise ValueError("unknown CAN ID: 0x%03X" % can_id)
    data = bytes(data)
    if len(data) != DLC:
        raise ValueError("payload must be %d bytes, got %d" % (DLC, len(data)))

    out = {}
    raw_map = {}
    for sig in SIGNALS[can_id]:
        if sig.kind != "data":
            continue
        nbytes = sig.bits // 8
        raw = int.from_bytes(data[sig.off:sig.off + nbytes], "little",
                             signed=sig.signed)
        raw_map[sig.name] = raw
        out[sig.name] = raw * sig.factor

    meta = {
        "crc_ok": crc8(data[:CRC_COVER]) == data[OFF_CRC],
        "crc": data[OFF_CRC],
        "alive": data[OFF_ALIVE],
        "raw": raw_map,
    }
    return out, meta


class Encoder(object):
    """带 per-ID alive 计数器的编码器 (语义与固件 BSP_CAN_Send*Frame 一致)."""

    def __init__(self):
        self._alive = {can_id: 0 for can_id in SIGNALS}

    def _next_alive(self, can_id):
        value = self._alive[can_id]
        self._alive[can_id] = (value + 1) & 0xFF
        return value

    def accel(self, ax_g, ay_g, az_g):
        """0x180: 入参为 g, 内部换算成原始 LSB (固件直接透传原始 LSB)."""
        values = {"ACCEL_AX": ax_g, "ACCEL_AY": ay_g, "ACCEL_AZ": az_g}
        return encode_frame(CAN_ID_ACCEL, values, self._next_alive(CAN_ID_ACCEL))

    def gyro(self, gx_dps, gy_dps, gz_dps):
        """0x181: 入参为 deg/s, 内部换算成 0.1 deg/s 定点."""
        values = {"GYRO_GX": gx_dps, "GYRO_GY": gy_dps, "GYRO_GZ": gz_dps}
        return encode_frame(CAN_ID_GYRO, values, self._next_alive(CAN_ID_GYRO))

    def yaw(self, yaw_deg, gyro_yaw_deg, mag_heading_deg):
        """0x182: 三个角度, 单位 deg, 内部换算成 0.1 deg."""
        values = {"YAW": yaw_deg, "GYRO_YAW": gyro_yaw_deg,
                  "MAG_HEADING": mag_heading_deg}
        return encode_frame(CAN_ID_YAW, values, self._next_alive(CAN_ID_YAW))

    def status(self, kf_gain, flags):
        """0x183: kf_gain 0..1, flags 位域."""
        values = {"KF_GAIN": kf_gain, "YAW_FLAGS": float(flags),
                  "STATUS_RSVD": 0.0}
        return encode_frame(CAN_ID_STATUS, values, self._next_alive(CAN_ID_STATUS))


# =============================================================================
# 4. 日志文件解析 (兼容本工具 / candump / candump -L / 裸字节)
# =============================================================================

_HEX_BYTE = re.compile(r"^[0-9A-Fa-f]{2}$")
_CANDUMP_L = re.compile(r"(?:^|\s)([0-9A-Fa-f]{3,8})#([0-9A-Fa-f]*)\s*$")


def parse_log_line(line, default_id=CAN_ID_ACCEL):
    """解析一行日志, 返回 [(can_id, bytes), ...] 或 [] (空行/注释/无法识别).

    兼容格式见文件头说明.
    """
    text = line.strip()
    if not text:
        return []
    if text.startswith("#") or text.startswith("//"):
        return []

    # 格式 2: candump -L, 形如 "can0 180#1122334455667788" 或 "(ts) can0 180#..."
    if "#" in text:
        match = _CANDUMP_L.search(text)
        if match:
            can_id = int(match.group(1), 16)
            payload = bytes.fromhex(match.group(2))
            return [(can_id, payload)]
        # 其它 '#' 视为行尾注释
        text = text.split("#", 1)[0].strip()
        if not text:
            return []

    tokens = text.replace("[", " ").replace("]", " ").split()

    can_id = None
    data = bytearray()
    for token in tokens:
        if token.lower().startswith("0x"):
            if can_id is None:
                can_id = int(token, 16)
                continue
        if _HEX_BYTE.match(token):
            data.append(int(token, 16))
            continue
        if can_id is None and re.fullmatch(r"[0-9A-Fa-f]{3,8}", token):
            # "180" 这类: 3 位以上才当 ID (数据字节固定 2 位十六进制)
            can_id = int(token, 16)
            continue
        # can0 / vcan0 / [8] / 时间戳等一律忽略

    if not data:
        return []
    if can_id is None:
        can_id = default_id
    return [(can_id, bytes(data))]


# =============================================================================
# 5. DBC / 固件头文件 解析 (供 --selftest 交叉校验)
# =============================================================================

_DBC_BO = re.compile(r"^BO_\s+(\d+)\s+(\w+)\s*:\s*(\d+)\s+(\w+)")
_DBC_SG = re.compile(
    r"^\s*SG_\s+(\w+)\s*:\s*(\d+)\|(\d+)@([01])([+-])\s*"
    r"\(\s*([^,]+?)\s*,\s*([^)]+?)\s*\)\s*"
    r"\[\s*([^|]*?)\s*\|\s*([^]]*?)\s*\]\s*"
    r"\"([^\"]*)\"\s*(.*)$")
_DBC_VAL = re.compile(r"^VAL_\s+(\d+)\s+(\w+)\s+(.*?)\s*;")
_DBC_VAL_PAIR = re.compile(r'"([^"]*)"')


def parse_dbc(path):
    """返回 {can_id: {"name":..., "dlc":..., "tx":..., "signals": {名: 属性}}}."""
    messages = {}
    current = None

    text = Path(path).read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        match = _DBC_BO.match(line)
        if match:
            can_id = int(match.group(1))
            current = {
                "name": match.group(2),
                "dlc": int(match.group(3)),
                "tx": match.group(4),
                "signals": {},
            }
            messages[can_id] = current
            continue

        match = _DBC_SG.match(line)
        if match and current is not None:
            current["signals"][match.group(1)] = {
                "start": int(match.group(2)),
                "bits": int(match.group(3)),
                "byte_order": match.group(4),      # "1" = Intel (little endian)
                "sign": match.group(5),            # "+" 无符号 / "-" 有符号
                "factor": float(match.group(6)),
                "offset": float(match.group(7)),
                "minimum": float(match.group(8)),
                "maximum": float(match.group(9)),
                "unit": match.group(10),
                "receivers": match.group(11).strip(),
            }
            continue

        if line.strip() and not line.startswith(" "):
            current = None      # BO_ 之外的顶层语句结束当前报文的信号列表

    return messages


def parse_dbc_val(path):
    """返回 {(can_id, 信号名): {值: 枚举名}}."""
    result = {}
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        match = _DBC_VAL.match(line)
        if not match:
            continue
        can_id = int(match.group(1))
        name = match.group(2)
        tokens = match.group(3).split()
        mapping = {}
        idx = 0
        while idx + 1 < len(tokens):
            try:
                value = int(tokens[idx])
            except ValueError:
                idx += 1
                continue
            label = _DBC_VAL_PAIR.match(tokens[idx + 1])
            if label:
                mapping[value] = label.group(1)
                idx += 2
            else:
                idx += 1
        result[(can_id, name)] = mapping
    return result


_DEF_INT = re.compile(
    r"^#define\s+(BSP_CAN_\w+)\s+\(?\s*(0[xX][0-9A-Fa-f]+|\d+)\s*[uUlL]*\s*\)?"
    r"\s*(?:/\*.*\*/\s*)?$")


def parse_header_defines(path):
    """解析 bsp_can.h 里的整数型 #define, 返回 {宏名: 数值}."""
    defines = {}
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    for line in text.splitlines():
        match = _DEF_INT.match(line.strip())
        if not match:
            continue
        defines[match.group(1)] = int(match.group(2), 0)
    return defines


# =============================================================================
# 6. 解码结果格式化
# =============================================================================

def format_frame(can_id, data, prev_alive=None):
    """把一帧格式化成单行可读文本."""
    values, meta = decode_frame(can_id, data)
    name = FRAME_NAMES.get(can_id, "UNKNOWN")

    if can_id == CAN_ID_ACCEL:
        body = "ax=%+8.4f g  ay=%+8.4f g  az=%+8.4f g" % (
            values["ACCEL_AX"], values["ACCEL_AY"], values["ACCEL_AZ"])
    elif can_id == CAN_ID_GYRO:
        body = "gx=%+8.1f dps  gy=%+8.1f dps  gz=%+8.1f dps" % (
            values["GYRO_GX"], values["GYRO_GY"], values["GYRO_GZ"])
    elif can_id == CAN_ID_YAW:
        body = "yaw=%6.1f deg  gyro_yaw=%6.1f deg  mag=%6.1f deg" % (
            values["YAW"], values["GYRO_YAW"], values["MAG_HEADING"])
    else:
        flags = int(round(values["YAW_FLAGS"]))
        body = "kf_gain=%.3f  flags=%d(%-24s)  rsvd=0x%06X" % (
            values["KF_GAIN"], flags, FLAG_VALUES.get(flags, "?"),
            int(round(values["STATUS_RSVD"])))

    alive = meta["alive"]
    if prev_alive is None:
        step = "   "
    else:
        delta = (alive - prev_alive) & 0xFF
        step = "+%-2d" % delta if delta else "   "

    crc_text = "CRC OK" if meta["crc_ok"] else "CRC BAD(0x%02X)" % meta["crc"]
    hex_text = " ".join("%02X" % b for b in data)
    return "0x%03X %-10s | %s | alive=%3d(%s) | %-14s | %s" % (
        can_id, name, body, alive, step, crc_text, hex_text)


# =============================================================================
# 7. 子命令实现
# =============================================================================

def _selftest_context(quiet=False):
    """在自检里做带 [ OK ] / [FAIL] 标记的断言, 收集失败项.

    quiet=True 时只打印章节标题、失败项和最终结论 (CI 日志更干净).
    """
    failures = []
    checks = [0]

    def check(condition, description):
        checks[0] += 1
        if condition:
            if not quiet:
                print("  [ OK ] %s" % description)
        else:
            print("  [FAIL] %s" % description)
            failures.append(description)
        return bool(condition)

    return check, failures, checks


def cmd_selftest(args):
    """离线自检: 编解码、CRC、定点、alive 及 DBC/头文件布局一致性."""
    print("=" * 78)
    print("can_replay.py --selftest   (no hardware, no python-can required)")
    print("=" * 78)

    check, failures, checks = _selftest_context(getattr(args, "quiet", False))

    # ---- 1. CRC 标准校验值 ----
    print("[1/7] CRC-8/SAE-J1850 parameters and standard check value")
    value = crc8(b"123456789")
    check(value == CRC8_CHECK,
          "crc8('123456789') = 0x%02X (expect 0x%02X)" % (value, CRC8_CHECK))
    check(crc8(b"") == 0x00, "crc8(empty) = 0x00 (init 0xFF, xorout 0xFF)")

    # ---- 2. 4 帧编解码 round-trip ----
    print("[2/7] Encode/decode round-trip for all four frames")
    encoder = Encoder()
    vectors = [
        (CAN_ID_ACCEL, encoder.accel(0.0, 0.5, -1.9999),
         {"ACCEL_AX": 0.0, "ACCEL_AY": 0.5, "ACCEL_AZ": -1.9999}),
        (CAN_ID_GYRO, encoder.gyro(0.0, 12.3, -250.0),
         {"GYRO_GX": 0.0, "GYRO_GY": 12.3, "GYRO_GZ": -250.0}),
        (CAN_ID_YAW, encoder.yaw(359.9, 0.0, 180.0),
         {"YAW": 359.9, "GYRO_YAW": 0.0, "MAG_HEADING": 180.0}),
        (CAN_ID_STATUS, encoder.status(0.125, 3),
         {"KF_GAIN": 0.125, "YAW_FLAGS": 3.0, "STATUS_RSVD": 0.0}),
    ]
    for can_id, data, expected in vectors:
        decoded, _meta = decode_frame(can_id, data)
        worst = 0.0
        for name, want in expected.items():
            sig = next(s for s in SIGNALS[can_id] if s.name == name)
            tolerance = abs(sig.factor) * 0.5 + 1e-9
            error = abs(decoded[name] - want)
            worst = max(worst, error)
            if error > tolerance:
                check(False, "0x%03X %s: decoded %.6f != encoded %.6f (tol %.6g)"
                      % (can_id, name, decoded[name], want, tolerance))
        lsb = max(abs(s.factor) for s in SIGNALS[can_id] if s.kind == "data")
        check(worst <= lsb * 0.5 + 1e-9,
              "0x%03X %-10s round-trip max error %.3g (<= %.3g = 1 LSB)"
              % (can_id, FRAME_NAMES[can_id], worst, lsb * 0.5))

    # 逐字节布局硬校验 (直接把期望的原始值写死, 防止布局漂移)
    gyro_data = Encoder().gyro(12.3, -1.0, 1.0)
    check(gyro_data[0:2] == bytes([0x7B, 0x00]),
          "0x181 gx=+12.3 dps -> raw 123 -> bytes 7B 00 (little endian)")
    check(gyro_data[2:4] == bytes([0xF6, 0xFF]),
          "0x181 gy=-1.0 dps -> raw -10 -> bytes F6 FF (int16 two's complement)")
    check(gyro_data[4:6] == bytes([0x0A, 0x00]),
          "0x181 gz=+1.0 dps -> raw 10 -> bytes 0A 00 (131 LSB = 1 dps)")

    # ---- 3. alive_counter: 独立 + 回绕 ----
    print("[3/7] alive_counter: per-ID independent, wrap 255 -> 0")
    enc = Encoder()
    accel_seq = [enc.accel(0.0, 0.0, 1.0)[OFF_ALIVE] for _ in range(300)]
    check(accel_seq[:5] == [0, 1, 2, 3, 4],
          "0x180 alive starts at 0 and increments: %s" % accel_seq[:5])
    check(accel_seq[255] == 255 and accel_seq[256] == 0,
          "0x180 alive wraps 255 -> 0 (frame 256/257 = %d/%d)"
          % (accel_seq[255], accel_seq[256]))
    gyro_after = enc.gyro(0.0, 0.0, 0.0)[OFF_ALIVE]
    check(gyro_after == 0,
          "0x181 counter independent: still 0 after 300 x 0x180 frames (got %d)"
          % gyro_after)
    check(enc.status(0.1, 0)[OFF_ALIVE] == 0, "0x183 first frame alive = 0")
    check(enc.yaw(0.0, 0.0, 0.0)[OFF_ALIVE] == 0, "0x182 first frame alive = 0")

    # ---- 4. 定点换算 ----
    print("[4/7] Fixed point: accel 1/16384 g, gyro 0.1 dps, angle 0.1 deg, gain x1000")
    gyro_cases = [(0, 0), (1, 0), (65, 4), (131, 10), (-131, -10),
                  (262, 20), (32767, 2501), (-32768, -2501)]
    ok = True
    for raw, expect in gyro_cases:
        got = gyro_raw_to_dps_x10(raw)
        if got != expect:
            ok = False
            check(False, "gyro_raw_to_dps_x10(%d) = %d, expect %d" % (raw, got, expect))
    check(ok, "gyro_raw_to_dps_x10 matches C (raw*10)/131 truncation (8 cases)")
    check(trunc_div(-7, 2) == -3, "trunc_div(-7,2) = -3 (C semantics, not Python //)")

    accel_data = Encoder().accel(1.0, -1.0, 0.0)
    ax_raw = int.from_bytes(accel_data[0:2], "little", signed=True)
    check(ax_raw == 16384, "ax = +1.0 g -> raw 16384")
    check(decode_frame(CAN_ID_ACCEL, accel_data)[0]["ACCEL_AX"] == 1.0,
          "raw 16384 -> +1.0 g (DBC factor 1/16384)")
    check(int.from_bytes(accel_data[2:4], "little", signed=True) == -16384,
          "ay = -1.0 g -> raw -16384")

    status_data = Encoder().status(0.125, 1)
    check(int.from_bytes(status_data[0:2], "little") == 125,
          "kf_gain 0.125 -> uint16 125 (x1000)")
    check(status_data[OFF_ALIVE] == 0, "0x183 alive_counter at byte 6")
    check(status_data[2] == 1, "0x183 flags at byte 2")

    yaw_data = Encoder().yaw(90.0, 45.5, 359.9)
    check(int.from_bytes(yaw_data[0:2], "little", signed=True) == 900,
          "yaw 90.0 deg -> 900 (0.1 deg)")
    check(int.from_bytes(yaw_data[4:6], "little", signed=True) == 3599,
          "mag_heading 359.9 deg -> 3599")

    # ---- 5. CRC 错误注入 ----
    print("[5/7] CRC error injection: all 64 single-bit flips must be detected")
    base = Encoder().accel(0.25, -0.5, 1.0)
    undetected = 0
    for byte_index in range(DLC):
        for bit_index in range(8):
            corrupted = bytearray(base)
            corrupted[byte_index] ^= (1 << bit_index)
            if crc8(bytes(corrupted[:CRC_COVER])) == corrupted[OFF_CRC]:
                undetected += 1
    check(undetected == 0, "undetected single-bit errors = %d (expect 0)" % undetected)
    good = bytearray(base)
    bad = bytearray(base)
    bad[3] ^= 0x01
    check(decode_frame(CAN_ID_ACCEL, good)[1]["crc_ok"], "original frame CRC valid")
    check(not decode_frame(CAN_ID_ACCEL, bad)[1]["crc_ok"], "tampered frame CRC rejected")

    # ---- 6. DBC / 头文件 / 本工具 三方布局一致性 ----
    print("[6/7] Cross-check: DBC vs bsp_can.h vs this tool")
    if not DBC_PATH.exists():
        check(False, "DBC file not found: %s" % DBC_PATH)
    elif not HEADER_PATH.exists():
        check(False, "firmware header not found: %s" % HEADER_PATH)
    else:
        dbc = parse_dbc(DBC_PATH)
        header = parse_header_defines(HEADER_PATH)

        for macro, expect in HEADER_EXPECT.items():
            got = header.get(macro)
            check(got == expect, "bsp_can.h %s = %s (expect %d)"
                  % (macro, "missing" if got is None else got, expect))

        for can_id, sigs in SIGNALS.items():
            message = dbc.get(can_id)
            if not check(message is not None,
                         "DBC has message 0x%03X %s"
                         % (can_id, FRAME_NAMES[can_id])):
                continue
            check(message["dlc"] == DLC, "0x%03X DLC = %d" % (can_id, message["dlc"]))
            check(message["name"] == FRAME_NAMES[can_id],
                  "0x%03X DBC name = %s" % (can_id, message["name"]))

            for sig in sigs:
                entry = message["signals"].get(sig.name)
                if not check(entry is not None,
                             "0x%03X DBC has signal %s" % (can_id, sig.name)):
                    continue
                check(entry["start"] == sig.off * 8,
                      "0x%03X %-18s DBC start bit %d = byte %d (firmware %d)"
                      % (can_id, sig.name, entry["start"], sig.off, sig.off))
                check(entry["bits"] == sig.bits,
                      "0x%03X %-18s width %d" % (can_id, sig.name, entry["bits"]))
                check(entry["byte_order"] == "1",
                      "0x%03X %-18s byte order Intel (@1)" % (can_id, sig.name))
                check((entry["sign"] == "-") == sig.signed,
                      "0x%03X %-18s sign %s" % (can_id, sig.name, entry["sign"]))
                check(abs(entry["factor"] - sig.factor)
                      <= abs(sig.factor) * 1e-9 + 1e-15,
                      "0x%03X %-18s factor %.12g"
                      % (can_id, sig.name, entry["factor"]))
                check(entry["unit"] == sig.unit,
                      "0x%03X %-18s unit '%s'" % (can_id, sig.name, entry["unit"]))
                check(header.get(sig.macro) == sig.off,
                      "0x%03X %-18s header %s = %s (expect %d)"
                      % (can_id, sig.name, sig.macro,
                         header.get(sig.macro), sig.off))

        # 报文周期属性 (属性名按 DBC 惯例)
        dbc_text = DBC_PATH.read_text(encoding="utf-8", errors="replace")
        for can_id in SIGNALS:
            pattern = r'BA_\s+"GenMsgCycleTime"\s+BO_\s+%d\s+100\s*;' % can_id
            check(re.search(pattern, dbc_text) is not None,
                  "0x%03X GenMsgCycleTime = 100 ms" % can_id)

        # ---- 7. VAL_ 枚举 ----
        print("[7/7] VAL_ enum for 0x183 flags")
        values = parse_dbc_val(DBC_PATH)
        mapping = values.get((CAN_ID_STATUS, "YAW_FLAGS"))
        check(mapping is not None, "DBC has VAL_ 387 YAW_FLAGS")
        if mapping is not None:
            for bit_value, label in FLAG_VALUES.items():
                check(mapping.get(bit_value) == label,
                      "VAL_ flags=%d -> %s (DBC: %s)"
                      % (bit_value, label, mapping.get(bit_value)))
        check((FLAG_BIT_KF_UPDATED, FLAG_BIT_MAG_VALID) == (0x01, 0x02),
              "flags bit definition: bit0=kf_updated, bit1=mag_valid")

        # DBC 必须是纯 ASCII (Vector/CANdb++/cantools 的默认编码最稳)
        raw_bytes = DBC_PATH.read_bytes()
        check(all(b < 0x80 for b in raw_bytes), "DBC file is pure ASCII")

    # ---- 汇总 ----
    print("-" * 78)
    if failures:
        print("[FAIL] %d/%d checks failed" % (len(failures), checks[0]))
        for item in failures:
            print("       - %s" % item)
        return 1
    print("[PASS] all %d checks passed" % checks[0])
    return 0


def cmd_gen(args):
    """生成 N 帧正弦运动合成数据 (100 Hz, 4 帧循环)."""
    out_path = Path(args.out)
    encoder = Encoder()
    lines = []
    two_pi = 2.0 * math.pi

    ids = [CAN_ID_ACCEL, CAN_ID_GYRO, CAN_ID_YAW, CAN_ID_STATUS]
    for index in range(args.gen):
        can_id = ids[index % 4]
        cycle = index // 4
        t = cycle / float(args.rate_hz)

        if can_id == CAN_ID_ACCEL:
            ax = 0.30 * math.sin(two_pi * 0.5 * t)
            ay = 0.30 * math.cos(two_pi * 0.5 * t)
            az = 1.00 + 0.05 * math.sin(two_pi * 2.0 * t)
            payload = encoder.accel(ax, ay, az)
        elif can_id == CAN_ID_GYRO:
            gx = 2.0 * math.sin(two_pi * 1.2 * t)
            gy = 1.5 * math.cos(two_pi * 0.8 * t)
            gz = 45.0 * math.sin(two_pi * 0.5 * t)
            payload = encoder.gyro(gx, gy, gz)
        elif can_id == CAN_ID_YAW:
            yaw = 180.0 + 90.0 * math.sin(two_pi * 0.1 * t)
            gyro_yaw = 180.0 + 90.0 * math.sin(two_pi * 0.1 * t + 0.05)
            mag_heading = (yaw + 2.0 * math.sin(two_pi * 0.7 * t)) % 360.0
            payload = encoder.yaw(yaw, gyro_yaw, mag_heading)
        else:
            kf_gain = 0.080 + 0.010 * math.sin(two_pi * 0.2 * t)
            flags = FLAG_BIT_KF_UPDATED | FLAG_BIT_MAG_VALID
            payload = encoder.status(kf_gain, flags)

        lines.append("0x%03X %s" % (can_id, " ".join("%02X" % b for b in payload)))

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("[GEN] wrote %d frames (%.2f s @ %d Hz) -> %s"
          % (args.gen, args.gen / 4.0 / args.rate_hz, args.rate_hz, out_path))

    if args.channel:
        frames = []
        for line in lines:
            head, tail = line.split(None, 1)
            frames.append((int(head, 16), bytes.fromhex(tail.replace(" ", ""))))
        return _send_frames(args, frames)
    return 0


def cmd_replay(args):
    """回放日志文件并逐帧解码打印."""
    path = Path(args.replay)
    if not path.exists():
        print("[ERR] file not found: %s" % path)
        return 1

    frames = []
    bad_lines = 0
    for lineno, line in enumerate(
            path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        parsed = parse_log_line(line, default_id=args.id)
        if not parsed:
            stripped = line.strip()
            if stripped and not stripped.startswith(("#", "//")):
                bad_lines += 1
            continue
        for can_id, data in parsed:
            if len(data) != DLC:
                print("[WARN] line %d: payload length %d != %d, skipped"
                      % (lineno, len(data), DLC))
                bad_lines += 1
                continue
            if can_id not in SIGNALS:
                print("[WARN] line %d: unknown CAN ID 0x%03X, skipped"
                      % (lineno, can_id))
                bad_lines += 1
                continue
            frames.append((can_id, data))

    if not frames:
        print("[ERR] no valid frame parsed (%d unparsable lines)" % bad_lines)
        return 1

    stats = {can_id: {"count": 0, "crc_bad": 0, "alive_jump": 0}
             for can_id in SIGNALS}
    last_alive = {}

    print("-" * 118)
    for can_id, data in frames:
        prev = last_alive.get(can_id)
        print(format_frame(can_id, data, prev))

        info = stats[can_id]
        info["count"] += 1
        if not decode_frame(can_id, data)[1]["crc_ok"]:
            info["crc_bad"] += 1
        if prev is not None:
            delta = (data[OFF_ALIVE] - prev) & 0xFF
            if delta != 1:
                info["alive_jump"] += 1
        last_alive[can_id] = data[OFF_ALIVE]
    print("-" * 118)

    print("Statistics: %d frames decoded, %d lines skipped"
          % (len(frames), bad_lines))
    total_bad = 0
    for can_id, info in stats.items():
        if not info["count"]:
            continue
        total_bad += info["crc_bad"]
        print("  0x%03X %-10s : %5d frames, %d CRC errors, %d alive jumps"
              % (can_id, FRAME_NAMES[can_id], info["count"],
                 info["crc_bad"], info["alive_jump"]))
    print("Result: %s" % ("all frames CRC OK" if total_bad == 0
                          else "%d frames with CRC error!" % total_bad))

    if args.channel:
        return _send_frames(args, frames)
    return 0


def _send_frames(args, frames):
    """可选: 通过 python-can 真实发送 (未安装则清晰提示并 dry-run)."""
    try:
        import can  # noqa: F401  (可选依赖)
    except ImportError:
        print("[WARN] python-can is not installed, cannot transmit.")
        print("       decode/generate results above are still valid.")
        print("       install: python -m pip install python-can")
        print("       falling back to dry-run (exit code 0).")
        return 0

    try:
        bus = can.Bus(interface=args.interface, channel=args.channel,
                      bitrate=args.bitrate)
    except Exception as exc:  # python-can 的异常类型随后端不同, 统一兜底
        print("[WARN] cannot open CAN channel: %s" % exc)
        print("       Linux: sudo ip link set %s up type can bitrate %d"
              % (args.channel, args.bitrate))
        print("       Windows: use --interface pcan|vector|slcan and a valid channel name.")
        print("       falling back to dry-run (exit code 0).")
        return 0

    sent = 0
    try:
        for can_id, data in frames:
            message = can.Message(arbitration_id=can_id, data=data,
                                  is_extended_id=False)
            bus.send(message)
            sent += 1
    except Exception as exc:
        print("[ERR] transmit aborted: %s" % exc)
        return 1
    finally:
        bus.shutdown()

    print("[TX] sent %d frames on %s/%s (%d bit/s)"
          % (sent, args.interface, args.channel, args.bitrate))
    return 0


# =============================================================================
# 8. 命令行入口
# =============================================================================

def build_parser():
    parser = argparse.ArgumentParser(
        description="STM32-MPU6050 CAN frame encoder/decoder, replay and selftest "
                    "tool (standard library only)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""examples:
  python 工具/can_replay.py --selftest
  python 工具/can_replay.py --gen 400 --out can_log.txt
  python 工具/can_replay.py --replay can_log.txt
  python 工具/can_replay.py --replay can_log.txt --channel can0 --bitrate 500000

notes:
  Frame layout is identical to 下位机/stm32mpu6050/can/mpu6050_imu.dbc.
  --selftest cross-checks the DBC, bsp_can.h and this tool, so it can run in CI.""")
    parser.add_argument("--selftest", action="store_true",
                        help="run offline self test (codec/CRC/fixed point/DBC), exit 0 or 1")
    parser.add_argument("-q", "--quiet", action="store_true",
                        help="with --selftest: only print section titles, failures and verdict")
    parser.add_argument("--replay", metavar="FILE",
                        help="replay a log file (one frame per line, candump compatible)")
    parser.add_argument("--gen", type=int, metavar="N",
                        help="generate N synthetic sine-motion frames (100 Hz, 4-frame cycle)")
    parser.add_argument("--out", metavar="FILE", default="can_replay.txt",
                        help="output file for --gen (default: can_replay.txt)")
    parser.add_argument("--id", metavar="ID", type=lambda s: int(s, 0),
                        default=CAN_ID_ACCEL,
                        help="default CAN ID for lines without one (default: 0x180)")
    parser.add_argument("--rate-hz", type=float, default=100.0,
                        help="sample rate used by --gen (default: 100 Hz)")
    parser.add_argument("--channel", metavar="CH", default=None,
                        help="transmit on this CAN channel, e.g. can0 or PCAN_USBBUS1 "
                             "(requires python-can)")
    parser.add_argument("--interface", metavar="IF", default="socketcan",
                        help="python-can backend (default: socketcan; Windows: pcan/vector)")
    parser.add_argument("--bitrate", type=int, default=500000,
                        help="bitrate for --channel (default: 500000)")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.selftest:
        return cmd_selftest(args)
    if args.gen is not None:
        if args.gen <= 0:
            print("[ERR] --gen must be a positive integer")
            return 1
        return cmd_gen(args)
    if args.replay:
        return cmd_replay(args)

    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
