# -*- coding: utf-8 -*-
"""
生成 STM32-MPU6050 系统硬件原理图 (DXF, AutoCAD 可直接打开)  —— 横版 A4 (297x210)

硬件依据 (来自固件源码):
  MCU      : STM32F103C8T6 (LQFP48, 72MHz, HSE 8MHz)      stm32mpu6050.ioc
  I2C1     : PB6=SCL, PB7=SDA @100kHz                      board_config.h
  USART1   : PA9=TX, PA10=RX @460800bps (外接 FT232RL)     main.c / stm32f1xx_it.c
  SWD      : PA13=SWDIO, PA14=SWCLK                        stm32mpu6050.ioc
  TIM3     : PA6=CH1, PA7=CH2 (电机 PWM)                    motor_control.c
  电机方向  : PB12/PB13(左), PB14/PB15(右)                   motor_control.c
  传感器    : MPU6050 @0x68 + HMC5883L @0x1E (GY-271)       bsp_mpu6050.h / bsp_qmc5883l.h
输出: 4 张横版 A4 工程原理图 (DXF) + PNG/PDF 预览
"""
import os
import ezdxf
from ezdxf.enums import TextEntityAlignment
from ezdxf.colors import RGB

OUT = os.path.dirname(os.path.abspath(__file__))
PROJECT = "行稳致远——基于MEMS陀螺仪的移动机器人姿态控制"

# 设 SCHEMATIC_NO_FRAME=1 时输出"无框版"（不画图框/图签/标题），文件名加后缀 _无框
NO_FRAME = os.environ.get('SCHEMATIC_NO_FRAME') == '1'
SUFFIX = '_无框' if NO_FRAME else ''

# ---- 低饱和真彩色 (避免刺眼; AutoCAD / 预览均可见) ----
C_BLACK   = 0x333333   # 线条 / 图框 / 符号
C_RED     = 0x9C3A3A   # 引脚编号
C_YELLOW  = 0xF2EBD0   # 集成块底色 (淡米黄)
C_GREEN   = 0x2E6B3A   # 功能区标题
C_CYAN    = 0x1F6F78   # 网络名
C_BLUE    = 0x2A3F6F   # 元件位号 / 名称
C_MAGENTA = 0x7A3E7A
C_GRAY    = 0x5B5B5B   # 注释
C_MODFILL = 0xDCE7F2   # 模块底色 (淡蓝灰)

# ---- 页面 (横版 A4) ----
PW, PH = 297.0, 210.0

ALIGN = {
    'left': TextEntityAlignment.LEFT, 'center': TextEntityAlignment.CENTER,
    'right': TextEntityAlignment.RIGHT,
    'bl': TextEntityAlignment.BOTTOM_LEFT, 'bc': TextEntityAlignment.BOTTOM_CENTER,
    'br': TextEntityAlignment.BOTTOM_RIGHT,
    'tl': TextEntityAlignment.TOP_LEFT, 'tc': TextEntityAlignment.TOP_CENTER,
    'tr': TextEntityAlignment.TOP_RIGHT,
    'ml': TextEntityAlignment.MIDDLE_LEFT, 'mc': TextEntityAlignment.MIDDLE_CENTER,
    'mr': TextEntityAlignment.MIDDLE_RIGHT,
}


# ===================== 基础封装 =====================

def new_doc():
    doc = ezdxf.new('R2013', setup=True)
    doc.header['$INSUNITS'] = 4
    doc.styles.add('HZ', font='simhei.ttf')
    layers = [
        ('FRAME', C_BLACK, 'CONTINUOUS', 50),
        ('WIRE', C_BLACK, 'CONTINUOUS', 25),
        ('SYM', C_BLACK, 'CONTINUOUS', 35),
        ('FILL', C_YELLOW, 'CONTINUOUS', 13),
        ('MOD', C_BLUE, 'DASHED', 30),
        ('MODFILL', C_MODFILL, 'CONTINUOUS', 13),
        ('PINNUM', C_RED, 'CONTINUOUS', 13),
        ('NAME', C_BLUE, 'CONTINUOUS', 13),
        ('NET', C_CYAN, 'CONTINUOUS', 13),
        ('FUNC', C_GREEN, 'CONTINUOUS', 20),
        ('NOTE', C_GRAY, 'CONTINUOUS', 13),
        ('TB', C_BLACK, 'CONTINUOUS', 25),
    ]
    for n, c, lt, lw in layers:
        ly = doc.layers.add(n, color=7, linetype=lt, lineweight=lw)
        ly.dxf.true_color = c & 0xFFFFFF
    return doc


def L(msp, x1, y1, x2, y2, layer='WIRE', color=None, lw=None):
    d = {'layer': layer}
    if color is not None:
        d['true_color'] = color & 0xFFFFFF
    if lw is not None:
        d['lineweight'] = lw
    msp.add_line((x1, y1), (x2, y2), dxfattribs=d)


def PL(msp, pts, layer='WIRE', color=None, close=False, lw=None):
    d = {'layer': layer}
    if color is not None:
        d['true_color'] = color & 0xFFFFFF
    if lw is not None:
        d['lineweight'] = lw
    msp.add_lwpolyline(pts, close=close, dxfattribs=d)


def RECT(msp, x, y, w, h, layer='SYM', color=None, lw=None):
    PL(msp, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], layer=layer,
       color=color, close=True, lw=lw)


def FILLRECT(msp, x, y, w, h, color=C_YELLOW, layer='FILL'):
    hh = msp.add_hatch(dxfattribs={'layer': layer})
    hh.set_solid_fill(rgb=RGB((color >> 16) & 255, (color >> 8) & 255, color & 255))
    hh.paths.add_polyline_path([(x, y), (x + w, y), (x + w, y + h), (x, y + h)],
                               is_closed=True)


def CIRC(msp, x, y, r, layer='SYM', color=None, lw=None):
    d = {'layer': layer}
    if color is not None:
        d['true_color'] = color & 0xFFFFFF
    if lw is not None:
        d['lineweight'] = lw
    msp.add_circle((x, y), r, dxfattribs=d)


def DOT(msp, x, y, r=0.5, color=C_BLACK):
    hh = msp.add_hatch(dxfattribs={'layer': 'WIRE'})
    hh.set_solid_fill(rgb=RGB((color >> 16) & 255, (color >> 8) & 255, color & 255))
    hh.paths.add_edge_path().add_arc((x, y), r, 0, 360)


def TXT(msp, x, y, s, h=2.4, layer='NAME', color=None, align='left', rot=0.0):
    d = {'layer': layer, 'style': 'HZ', 'rotation': rot}
    if color is not None:
        d['true_color'] = color & 0xFFFFFF
    t = msp.add_text(s, height=h, dxfattribs=d)
    t.set_placement((x, y), align=ALIGN[align])
    return t


def CROSS(msp, x, y, s=1.1):
    L(msp, x - s, y - s, x + s, y + s, color=C_GRAY)
    L(msp, x - s, y + s, x + s, y - s, color=C_GRAY)


# ===================== 元件符号 =====================

def gnd(msp, x, y, label=None, drop=2.6):
    L(msp, x, y, x, y - drop)
    for i, w in enumerate((3.6, 2.2, 1.0)):
        yy = y - drop - i * 0.95
        L(msp, x - w / 2, yy, x + w / 2, yy)
    if label:
        TXT(msp, x + 3.2, y - drop - 1.2, label, h=2.0, layer='NET', color=C_CYAN, align='ml')


def vcc(msp, x, y, label='+3V3', up=2.6, color=C_RED):
    L(msp, x, y, x, y + up, color=color)
    L(msp, x - 1.6, y + up, x + 1.6, y + up, color=color)
    TXT(msp, x, y + up + 0.6, label, h=2.1, layer='NET', color=color, align='bc')


def resistor(msp, cx, cy, orient='h', Lb=8.0, wb=2.8, ref='', val='', lead=2.0):
    if orient == 'h':
        RECT(msp, cx - Lb / 2, cy - wb / 2, Lb, wb)
        L(msp, cx - Lb / 2 - lead, cy, cx - Lb / 2, cy)
        L(msp, cx + Lb / 2, cy, cx + Lb / 2 + lead, cy)
        if ref:
            TXT(msp, cx, cy + wb / 2 + 0.7, ref, h=2.1, layer='NAME', align='bc')
        if val:
            TXT(msp, cx, cy - wb / 2 - 0.7, val, h=2.1, layer='NAME', align='tc')
        return (cx - Lb / 2 - lead, cy), (cx + Lb / 2 + lead, cy)
    RECT(msp, cx - wb / 2, cy - Lb / 2, wb, Lb)
    L(msp, cx, cy - Lb / 2 - lead, cx, cy - Lb / 2)
    L(msp, cx, cy + Lb / 2, cx, cy + Lb / 2 + lead)
    if ref:
        TXT(msp, cx + wb / 2 + 0.7, cy, ref, h=2.1, layer='NAME', align='ml', rot=90)
    if val:
        TXT(msp, cx - wb / 2 - 0.7, cy, val, h=2.1, layer='NAME', align='mr', rot=90)
    return (cx, cy - Lb / 2 - lead), (cx, cy + Lb / 2 + lead)


def cap(msp, cx, cy, orient='h', gap=1.8, plate=4.6, ref='', val='', pol=False, lead=2.0):
    half = gap / 2
    if orient == 'h':
        L(msp, cx - half, cy - plate / 2, cx - half, cy + plate / 2, lw=45)
        L(msp, cx + half, cy - plate / 2, cx + half, cy + plate / 2, lw=45)
        L(msp, cx - half - lead, cy, cx - half, cy)
        L(msp, cx + half, cy, cx + half + lead, cy)
        if pol:
            TXT(msp, cx - half - 0.8, cy + plate / 2 + 0.2, '+', h=2.4, align='mr')
        if ref:
            TXT(msp, cx, cy + plate / 2 + 0.7, ref, h=2.1, layer='NAME', align='bc')
        if val:
            TXT(msp, cx, cy - plate / 2 - 0.7, val, h=2.1, layer='NAME', align='tc')
        return (cx - half - lead, cy), (cx + half + lead, cy)
    L(msp, cx - plate / 2, cy - half, cx + plate / 2, cy - half, lw=45)
    L(msp, cx - plate / 2, cy + half, cx + plate / 2, cy + half, lw=45)
    L(msp, cx, cy - half - lead, cx, cy - half)
    L(msp, cx, cy + half, cx, cy + half + lead)
    if pol:
        TXT(msp, cx + plate / 2 + 0.6, cy - half - 0.6, '+', h=2.4, align='ml')
    if ref:
        TXT(msp, cx - plate / 2 - 0.6, cy, ref, h=2.1, layer='NAME', align='mr', rot=90)
    if val:
        TXT(msp, cx + plate / 2 + 0.6, cy, val, h=2.1, layer='NAME', align='ml', rot=90)
    return (cx, cy - half - lead), (cx, cy + half + lead)


def led(msp, cx, cy, orient='v', s=2.6, ref='', val='', lead=1.6):
    """竖直: 上端=阳极(A), 下端=阴极(K)"""
    PL(msp, [(cx - s, cy + s), (cx + s, cy + s), (cx, cy - s)], close=True)
    L(msp, cx - s, cy - s, cx + s, cy - s, lw=45)
    L(msp, cx, cy + s, cx, cy + s + lead)
    L(msp, cx, cy - s, cx, cy - s - lead)
    for dx in (0.2, 1.8):
        L(msp, cx + s + 0.3 + dx, cy + 0.4, cx + s + 1.6 + dx, cy + 1.7)
        L(msp, cx + s + 1.6 + dx, cy + 1.7, cx + s + 1.0 + dx, cy + 1.6)
        L(msp, cx + s + 1.6 + dx, cy + 1.7, cx + s + 1.7 + dx, cy + 1.1)
    if ref:
        TXT(msp, cx - s - 0.7, cy, ref, h=2.1, layer='NAME', align='mr', rot=90)
    if val:
        TXT(msp, cx + s + 3.2, cy, val, h=2.1, layer='NAME', align='ml', rot=90)
    return (cx, cy + s + lead), (cx, cy - s - lead)


def diode(msp, cx, cy, orient='h', s=2.6, ref='', val='', lead=1.6):
    if orient == 'h':
        PL(msp, [(cx - s, cy - s), (cx - s, cy + s), (cx + s, cy)], close=True)
        L(msp, cx + s, cy - s, cx + s, cy + s, lw=45)
        L(msp, cx - s - lead, cy, cx - s, cy)
        L(msp, cx + s, cy, cx + s + lead, cy)
        if ref:
            TXT(msp, cx, cy + s + 0.7, ref, h=2.1, layer='NAME', align='bc')
        if val:
            TXT(msp, cx, cy - s - 0.7, val, h=2.1, layer='NAME', align='tc')
        return (cx - s - lead, cy), (cx + s + lead, cy)
    PL(msp, [(cx, cy + s), (cx, cy - s), (cx + s, cy)], close=True)
    L(msp, cx - s, cy - s, cx + s, cy - s, lw=45)
    L(msp, cx, cy + s + lead, cx, cy + s)
    L(msp, cx, cy - s, cx, cy - s - lead)
    return (cx, cy + s + lead), (cx, cy - s - lead)


def crystal(msp, cx, cy, orient='h', ref='', val='', bw=2.2, bh=4.6, lead=2.0):
    if orient == 'h':
        L(msp, cx - bw / 2 - 1.0, cy - bh / 2, cx - bw / 2 - 1.0, cy + bh / 2, lw=45)
        RECT(msp, cx - bw / 2, cy - bh / 2, bw, bh)
        L(msp, cx + bw / 2 + 1.0, cy - bh / 2, cx + bw / 2 + 1.0, cy + bh / 2, lw=45)
        L(msp, cx - bw / 2 - 1.0 - lead, cy, cx - bw / 2 - 1.0, cy)
        L(msp, cx + bw / 2 + 1.0, cy, cx + bw / 2 + 1.0 + lead, cy)
        if ref:
            TXT(msp, cx, cy + bh / 2 + 0.7, ref, h=2.1, layer='NAME', align='bc')
        if val:
            TXT(msp, cx, cy - bh / 2 - 0.7, val, h=2.1, layer='NAME', align='tc')
        return (cx - bw / 2 - 1.0 - lead, cy), (cx + bw / 2 + 1.0 + lead, cy)


def button(msp, cx, cy, orient='h', ref='', val='', lead=2.0, span=6.0):
    if orient == 'h':
        x1, x2 = cx - span / 2, cx + span / 2
        DOT(msp, x1, cy, 0.4)
        DOT(msp, x2, cy, 0.4)
        L(msp, x1, cy + 0.6, x2 - 0.2, cy + 2.4)
        L(msp, x1 - lead, cy, x1, cy)
        L(msp, x2, cy, x2 + lead, cy)
        L(msp, cx - 1.2, cy + 2.4, cx + 1.2, cy + 2.4)
        L(msp, cx, cy + 2.4, cx, cy + 3.4)
        if ref:
            TXT(msp, cx, cy + 3.7, ref, h=2.1, layer='NAME', align='bc')
        if val:
            TXT(msp, cx, cy - 1.2, val, h=2.1, layer='NAME', align='tc')
        return (x1 - lead, cy), (x2 + lead, cy)
    y1, y2 = cy - span / 2, cy + span / 2
    DOT(msp, cx, y1, 0.4)
    DOT(msp, cx, y2, 0.4)
    L(msp, cx + 0.6, y1, cx + 2.4, y2 - 0.2)
    L(msp, cx, y1 - lead, cx, y1)
    L(msp, cx, y2, cx, y2 + lead)
    L(msp, cx + 2.4, cy - 1.2, cx + 2.4, cy + 1.2)
    L(msp, cx + 2.4, cy, cx + 3.4, cy)
    if ref:
        TXT(msp, cx + 3.7, cy, ref, h=2.1, layer='NAME', align='ml', rot=90)
    return (cx, y1 - lead), (cx, y2 + lead)


def ferrite(msp, cx, cy, orient='h', ref='', val='', Lb=5.0, wb=2.6, lead=1.8):
    L(msp, cx - Lb / 2 - lead, cy, cx - Lb / 2, cy)
    RECT(msp, cx - Lb / 2, cy - wb / 2, Lb, wb, lw=45)
    L(msp, cx - Lb / 2 + 0.7, cy - wb / 2, cx - Lb / 2 + 0.7, cy + wb / 2, color=C_GRAY)
    L(msp, cx + Lb / 2, cy, cx + Lb / 2 + lead, cy)
    if ref:
        TXT(msp, cx, cy + wb / 2 + 0.7, ref, h=2.1, layer='NAME', align='bc')
    if val:
        TXT(msp, cx, cy - wb / 2 - 0.7, val, h=2.1, layer='NAME', align='tc')
    return (cx - Lb / 2 - lead, cy), (cx + Lb / 2 + lead, cy)


def jumper(msp, cx, cy, ref='JP'):
    RECT(msp, cx - 4, cy - 3, 8, 6)
    L(msp, cx - 4, cy, cx - 7, cy)
    L(msp, cx + 4, cy, cx + 7, cy)
    TXT(msp, cx, cy, ref, h=1.9, layer='NAME', align='mc')
    return (cx - 7, cy), (cx + 7, cy)


# ===================== 集成块 / 模块 =====================

def ic_block(msp, x, y, w, h, ref, name, left=(), right=(), bottom=(), sub=None,
             stub=4.0, pin_h=2.0, num_h=1.7, ref_h=2.8, name_h=2.4):
    FILLRECT(msp, x, y, w, h, color=C_YELLOW, layer='FILL')
    RECT(msp, x, y, w, h, layer='SYM', lw=50)
    TXT(msp, x + w / 2, y + h + 9.6, ref, h=ref_h, layer='NAME', align='bc', color=C_BLUE)
    TXT(msp, x + w / 2, y + h + 5.4, name, h=name_h, layer='NAME', align='bc', color=C_BLUE)
    if sub:
        TXT(msp, x + w / 2, y + h + 2.0, sub, h=1.9, layer='NOTE', align='bc', color=C_GRAY)
    terms = {}
    for i, (pn, num) in enumerate(left):
        step = h / (len(left) + 1)
        yy = y + h - step * (i + 1)
        L(msp, x - stub, yy, x, yy)
        TXT(msp, x - stub - 0.4, yy + 0.3, str(num), h=num_h, layer='PINNUM', align='br', color=C_RED)
        TXT(msp, x + 1.0, yy, pn, h=pin_h, layer='NAME', align='ml', color=C_BLACK)
        terms[pn] = (x - stub, yy)
    for i, (pn, num) in enumerate(right):
        step = h / (len(right) + 1)
        yy = y + h - step * (i + 1)
        L(msp, x + w, yy, x + w + stub, yy)
        TXT(msp, x + w + stub + 0.4, yy + 0.3, str(num), h=num_h, layer='PINNUM', align='bl', color=C_RED)
        TXT(msp, x + w - 1.0, yy, pn, h=pin_h, layer='NAME', align='mr', color=C_BLACK)
        terms[pn] = (x + w + stub, yy)
    for i, (pn, num) in enumerate(bottom):
        step = w / (len(bottom) + 1)
        xx = x + step * (i + 1)
        L(msp, xx, y - stub, xx, y)
        TXT(msp, xx - 0.4, y - stub - 0.4, str(num), h=num_h, layer='PINNUM', align='tr', color=C_RED)
        TXT(msp, xx, y + 1.0, pn, h=pin_h, layer='NAME', align='bc', color=C_BLACK, rot=90)
        terms[pn] = (xx, y - stub)
    return terms


def mod_block(msp, x, y, w, h, ref, name, left=(), right=(), sub=None, stub=4.0,
              ref_h=2.8, name_h=2.4):
    FILLRECT(msp, x, y, w, h, color=C_MODFILL, layer='MODFILL')
    RECT(msp, x, y, w, h, layer='MOD', color=C_BLUE, lw=30)
    TXT(msp, x + w / 2, y + h + 9.6, ref, h=ref_h, layer='MOD', align='bc', color=C_BLUE)
    TXT(msp, x + w / 2, y + h + 5.4, name, h=name_h, layer='MOD', align='bc', color=C_BLUE)
    if sub:
        TXT(msp, x + w / 2, y + h + 2.0, sub, h=1.9, layer='NOTE', align='bc', color=C_GRAY)
    terms = {}
    for side, pins in (('L', left), ('R', right)):
        if not pins:
            continue
        step = (h - 4) / (len(pins) + 1)
        for i, pn in enumerate(pins):
            yy = y + h - 2 - step * (i + 1)
            if side == 'L':
                L(msp, x - stub, yy, x, yy)
                TXT(msp, x + 1.0, yy, pn, h=2.0, layer='NAME', align='ml', color=C_BLACK)
                terms[pn] = (x - stub, yy)
            else:
                L(msp, x + w, yy, x + w + stub, yy)
                TXT(msp, x + w - 1.0, yy, pn, h=2.0, layer='NAME', align='mr', color=C_BLACK)
                terms[pn] = (x + w + stub, yy)
    return terms


def func(msp, cx, y, s, h=2.9):
    TXT(msp, cx, y, s, h=h, layer='FUNC', color=C_GREEN, align='bc')


def note(msp, x, y, s, h=1.9, align='left', color=C_GRAY):
    TXT(msp, x, y, s, h=h, layer='NOTE', align=align, color=color)


# ===================== 图框 / 标题栏 =====================

def title_block(msp, no, subtitle):
    """GB/T 10609.1 简化标题栏 (电气图 A4, 120×40, 右下角)

    结构: 名称及代号区 / 签字区 / 其他区
    列宽 15/25/10/15/20/15/20 (=120), 外框粗实线, 内分隔细实线
    """
    BX, BY, BW, BH = 167, 10, 120, 40          # 167..287, 10..50
    C = C_BLACK
    RECT(msp, BX, BY, BW, BH, layer='TB', lw=50)
    # 横分隔: 相对 14 / 28  ->  绝对 24 / 38
    y1, y2 = BY + 14, BY + 28
    L(msp, BX, y1, BX + BW, y1, layer='TB', lw=18)
    L(msp, BX, y2, BX + BW, y2, layer='TB', lw=18)
    # 竖分隔 (按跨度分别绘制)
    L(msp, BX + 20, y1, BX + 20, y2, layer='TB', lw=18)          # 187 仅签字行
    L(msp, BX + 45, BY, BX + 45, y2, layer='TB', lw=18)          # 212 下部两行
    L(msp, BX + 65, BY, BX + 65, y2, layer='TB', lw=18)          # 232 下部两行
    L(msp, BX + 85, y1, BX + 85, y2, layer='TB', lw=18)          # 252 仅签字行
    L(msp, BX + 100, BY, BX + 100, BY + BH, layer='TB', lw=18)   # 267 通高

    def tc(x, y, s, h=2.3):
        TXT(msp, x, y, s, h=h, layer='TB', color=C, align='ml')

    # ---- 名称及代号区 (上栏) ----
    TXT(msp, BX + 50, BY + 35.0, '硬件原理图  ·  %s' % subtitle, h=3.0,
        layer='TB', color=C, align='mc')
    TXT(msp, BX + 50, BY + 30.2, '%d / 4    行稳致远 — MEMS 姿态控制系统' % no, h=2.1,
        layer='TB', color=C_GRAY, align='mc')
    tc(BX + 101.5, BY + 34.5, '图号', h=1.9)
    tc(BX + 101.5, BY + 29.8, 'HW-SCH-%02d' % no, h=2.3)

    # ---- 签字区 (中栏) ----
    yy = (y1 + y2) / 2 - 0.9
    tc(BX + 1.5, yy, '设计', h=2.0); tc(BX + 10, yy, '邢栋', h=2.2)
    tc(BX + 21.5, yy, '审核', h=2.0)
    tc(BX + 46.5, yy, '批准', h=2.0)
    tc(BX + 66.5, yy, '标准化', h=1.9)
    tc(BX + 86.5, yy, '比例', h=1.9); tc(BX + 93, yy, '1:1', h=2.2)
    tc(BX + 101.5, yy + 2.6, '共 4 张', h=1.8)
    tc(BX + 101.5, yy - 3.2, '第 %d 张' % no, h=1.8)

    # ---- 其他区 (下栏) ----
    yy = (BY + y1) / 2 - 0.9
    tc(BX + 1.5, yy, '天津中德应用技术大学', h=2.2)
    tc(BX + 46.5, yy, '日期', h=2.0)
    tc(BX + 66.5, yy, '2026-10-07', h=2.1)
    tc(BX + 101.5, yy, '单位: mm', h=1.7)


def frame(msp, no, subtitle):
    if NO_FRAME:
        return
    X0, Y0, X1, Y1 = 5, 5, PW - 5, PH - 5
    IX0, IY0, IX1, IY1 = 20, 10, PW - 10, PH - 10
    RECT(msp, X0, Y0, X1 - X0, Y1 - Y0, layer='FRAME', lw=70)
    RECT(msp, IX0, IY0, IX1 - IX0, IY1 - IY0, layer='FRAME', lw=70)

    rows = 'ABCD'
    ys = [IY0 + (IY1 - IY0) * i / 4 for i in range(5)]
    for i in range(4):
        yc = (ys[i] + ys[i + 1]) / 2
        TXT(msp, (X0 + IX0) / 2, yc, rows[i], h=2.8, layer='FRAME', align='mc')
        TXT(msp, (X1 + IX1) / 2, yc, rows[i], h=2.8, layer='FRAME', align='mc')
    for yv in ys[1:4]:
        L(msp, X0, yv, IX0, yv, layer='FRAME', lw=25)
        L(msp, IX1, yv, X1, yv, layer='FRAME', lw=25)
    cols = 8
    xs = [IX0 + (IX1 - IX0) * i / cols for i in range(cols + 1)]
    for i in range(cols):
        xc = (xs[i] + xs[i + 1]) / 2
        TXT(msp, xc, (Y0 + IY0) / 2, str(i + 1), h=2.8, layer='FRAME', align='mc')
        TXT(msp, xc, (Y1 + IY1) / 2, str(i + 1), h=2.8, layer='FRAME', align='mc')
    for xv in xs[1:cols]:
        L(msp, xv, Y0, xv, IY0, layer='FRAME', lw=25)
        L(msp, xv, IY1, xv, Y1, layer='FRAME', lw=25)

    TXT(msp, PW / 2, 194.5, PROJECT, h=3.0, layer='TB', align='mc')
    TXT(msp, PW / 2, 187.0, '硬件原理图', h=5.4, layer='TB', align='mc')
    TXT(msp, PW / 2, 180.5, '（%d/4） %s' % (no, subtitle), h=3.0, layer='TB', align='mc')
    L(msp, IX0, 176.5, IX1, 176.5, layer='FRAME', lw=45)

    title_block(msp, no, subtitle)


# ===================== 图纸 1: 主控最小系统 =====================

def sheet1(doc):
    msp = doc.modelspace()
    frame(msp, 1, '主控最小系统')

    ux, uy, uw, uh = 118, 78, 74, 78
    left = [('VBAT', '1'), ('PC13', '2'), ('PC14', '3'), ('PC15', '4'),
            ('PD0/OSC_IN', '5'), ('PD1/OSC_OUT', '6'), ('NRST', '7'), ('BOOT0', '44')]
    right = [('PA9', '30'), ('PA10', '31'), ('PA13', '34'), ('PA14', '37'),
             ('PB6', '42'), ('PB7', '43'), ('PA6', '16'), ('PA7', '17')]
    bottom = [('VDD', '24/36/48'), ('VSS', '23/35/47'), ('VDDA', '9'), ('VSSA', '8')]
    T = ic_block(msp, ux, uy, uw, uh, 'U1', 'STM32F103C8T6', left, right, bottom,
                 sub='72MHz · HSE 8MHz · LQFP48')

    lmap = {'VBAT': None, 'PC13': 'LED_STAT', 'PC14': None, 'PC15': None,
            'PD0/OSC_IN': 'OSC_IN', 'PD1/OSC_OUT': 'OSC_OUT',
            'NRST': 'NRST', 'BOOT0': 'BOOT0'}
    for pn, net in lmap.items():
        x, y = T[pn]
        if net is None:
            L(msp, x, y, x - 3.5, y)
            CROSS(msp, x - 3.5, y)
        else:
            L(msp, x, y, x - 9, y)
            TXT(msp, x - 9.8, y, net, h=2.1, layer='NET', align='mr', color=C_CYAN)

    rmap = [('PA9', 'USART1_TX'), ('PA10', 'USART1_RX'), ('PA13', 'SWDIO'),
            ('PA14', 'SWCLK'), ('PB6', 'I2C1_SCL'), ('PB7', 'I2C1_SDA'),
            ('PA6', 'MOT_PWMA'), ('PA7', 'MOT_PWMB')]
    for pn, net in rmap:
        x, y = T[pn]
        L(msp, x, y, x + 9, y)
        TXT(msp, x + 9.8, y, net, h=2.1, layer='NET', align='ml', color=C_CYAN)

    for pn, net in [('VDD', '+3V3'), ('VSS', 'GND'), ('VDDA', '+3V3'), ('VSSA', 'GND')]:
        x, y = T[pn]
        L(msp, x, y, x, y - 8)
        TXT(msp, x, y - 9.6, net, h=2.1, layer='NET', align='tc', color=C_CYAN)

    # ---- 8MHz 晶振电路 (左上) ----
    func(msp, 62, 150, '8MHz 晶振电路')
    L(msp, 34, 130, 92, 130)
    a, b = crystal(msp, 63, 130, 'h', ref='X1', val='8MHz')
    DOT(msp, 43, 130)
    t1, t2 = cap(msp, 43, 122, 'v', ref='C1', val='22pF')
    L(msp, t2[0], t2[1], 43, 130)
    gnd(msp, t1[0], t1[1])
    DOT(msp, 83, 130)
    t1, t2 = cap(msp, 83, 122, 'v', ref='C2', val='22pF')
    L(msp, t2[0], t2[1], 83, 130)
    gnd(msp, t1[0], t1[1])
    TXT(msp, 34, 131.5, 'OSC_IN', h=2.1, layer='NET', align='bl', color=C_CYAN)
    TXT(msp, 92, 131.5, 'OSC_OUT', h=2.1, layer='NET', align='br', color=C_CYAN)

    # ---- 复位电路 (左下) ----
    func(msp, 62, 100, '复位电路')
    L(msp, 34, 80, 74, 80)
    TXT(msp, 34, 81.5, 'NRST', h=2.1, layer='NET', align='bl', color=C_CYAN)
    DOT(msp, 44, 80)
    r1, r2 = resistor(msp, 44, 88, 'v', ref='R2', val='10k')
    L(msp, r2[0], r2[1], 44, 90)
    vcc(msp, 44, 90, '+3V3')
    L(msp, r1[0], r1[1], 44, 80)
    DOT(msp, 54, 80)
    c1a, c1b = cap(msp, 54, 72, 'v', ref='C3', val='100nF')
    L(msp, c1b[0], c1b[1], 54, 80)
    gnd(msp, c1a[0], c1a[1])
    sa, sb = button(msp, 66, 80, 'h', ref='SW1', val='RESET')
    L(msp, sb[0], sb[1], 74, 80)
    L(msp, sa[0], sa[1], 58, 80)
    DOT(msp, 58, 80)
    L(msp, 58, 80, 58, 74)
    gnd(msp, 58, 74)

    # ---- 启动选择 (右上) ----
    func(msp, 254, 150, '启动选择')
    L(msp, 228, 130, 246, 130)
    TXT(msp, 228, 131.5, 'BOOT0', h=2.1, layer='NET', align='bl', color=C_CYAN)
    DOT(msp, 238, 130)
    r1, r2 = resistor(msp, 238, 122, 'v', ref='R3', val='10k')
    L(msp, r2[0], r2[1], 238, 130)
    gnd(msp, r1[0], r1[1])
    L(msp, 246, 130, 264, 130)
    ja, jb = jumper(msp, 268, 130, 'JP1')
    L(msp, ja[0], ja[1], 264, 130)
    L(msp, jb[0], jb[1], 275, 130)
    L(msp, 275, 130, 275, 138)
    vcc(msp, 275, 138, '+3V3')

    # ---- 去耦电容 (右下) ----
    func(msp, 254, 100, 'VDD 去耦网络')
    L(msp, 228, 88, 280, 88)
    vcc(msp, 228, 88, '+3V3')
    L(msp, 228, 66, 280, 66)
    gnd(msp, 228, 66)
    names = [('C4', '100nF'), ('C5', '100nF'), ('C6', '100nF'), ('C7', '10uF')]
    for i, (rf, vl) in enumerate(names):
        xx = 242 + i * 12
        cta, ctb = cap(msp, xx, 77, 'v', ref=rf, val=vl, pol=(vl == '10uF'))
        L(msp, ctb[0], ctb[1], xx, 88)
        DOT(msp, xx, 88)
        L(msp, cta[0], cta[1], xx, 66)
        DOT(msp, xx, 66)

    # ---- 扩展接口 ----
    mod_block(msp, 64, 32, 100, 16, 'J2/J3', '扩展排针 2×20',
              sub='引出全部 GPIO / +3V3 / +5V / GND, 供调试与二次开发')
    note(msp, 64, 26, '注: 上电默认从 Flash 启动 (BOOT0=0, 经 R3 下拉)', h=1.9)


# ===================== 图纸 2: 电源与指示电路 =====================

def sheet2(doc):
    msp = doc.modelspace()
    frame(msp, 2, '电源与指示电路')

    # ---- USB 输入 ----
    UB = mod_block(msp, 30, 118, 48, 40, 'J4', 'Micro-USB 供电口',
                   right=['VBUS', 'D-', 'D+', 'GND'])
    for k in ('D-', 'D+'):
        x, y = UB[k]
        L(msp, x, y, x + 4, y)
        CROSS(msp, x + 5.2, y)
    xv, yv = UB['VBUS']
    L(msp, xv, yv, 92, yv)
    f1a, f1b = ferrite(msp, 98, yv, 'h', ref='F1', val='500mA')
    L(msp, f1a[0], f1a[1], 92, yv)
    d1a, d1b = diode(msp, 118, yv, 'h', ref='D1', val='SS34')
    L(msp, d1b[0], d1b[1], 128, yv)
    DOT(msp, 128, yv)
    L(msp, 128, yv, 128, 156)
    L(msp, 128, 156, 280, 156)
    vcc(msp, 132, 156, '+5V')
    gx, gy = UB['GND']
    L(msp, gx, gy, gx + 6, gy)
    gnd(msp, gx + 6, gy)
    note(msp, 30, 112, 'USB 5V → F1 自恢复保险 + D1 防反接 → +5V 母线', h=1.9)

    # ---- AMS1117-3.3 ----
    TU = ic_block(msp, 150, 118, 52, 32, 'U2', 'AMS1117-3.3',
                  left=[('VI', '3'), ('GND', '1')], right=[('VO', '2')],
                  sub='LDO 3.3V / 800mA')
    L(msp, 150, 130, TU['VI'][0], 130)
    L(msp, 150, 130, 150, 156)
    DOT(msp, 150, 156)
    gnd(msp, TU['GND'][0], TU['GND'][1])
    ca, cb = cap(msp, 138, 130, 'v', ref='C8', val='10uF', pol=True)
    L(msp, cb[0], cb[1], 138, 130)
    DOT(msp, 138, 130)
    gnd(msp, ca[0], ca[1])
    ca, cb = cap(msp, 128, 130, 'v', ref='C9', val='100nF')
    L(msp, cb[0], cb[1], 128, 130)
    DOT(msp, 128, 130)
    gnd(msp, ca[0], ca[1])

    xo, yo = TU['VO']
    L(msp, xo, yo, 216, yo)
    DOT(msp, 216, yo)
    L(msp, 216, yo, 216, 104)
    L(msp, 216, 104, 280, 104)
    vcc(msp, 220, 104, '+3V3')
    ca, cb = cap(msp, 228, yo, 'v', ref='C10', val='10uF', pol=True)
    L(msp, cb[0], cb[1], 228, yo)
    DOT(msp, 228, yo)
    gnd(msp, ca[0], ca[1])
    ca, cb = cap(msp, 238, yo, 'v', ref='C11', val='100nF')
    L(msp, cb[0], cb[1], 238, yo)
    DOT(msp, 238, yo)
    gnd(msp, ca[0], ca[1])
    func(msp, 176, 168, '电源转换电路及滤波')

    # ---- 电源指示灯 ----
    func(msp, 100, 104, '电源指示灯')
    vcc(msp, 100, 88, '+3V3')
    r1, r2 = resistor(msp, 100, 82, 'v', ref='R4', val='1k')
    L(msp, r2[0], r2[1], 100, 88)
    la, lk = led(msp, 100, 74, 'v', ref='D2', val='PWR')
    L(msp, la[0], la[1], r1[0], r1[1])
    gnd(msp, lk[0], lk[1])

    # ---- 状态指示灯 (PC13) ----
    func(msp, 158, 104, '状态指示灯')
    vcc(msp, 150, 88, '+3V3')
    r1, r2 = resistor(msp, 150, 82, 'v', ref='R5', val='1k')
    L(msp, r2[0], r2[1], 150, 88)
    la, lk = led(msp, 150, 74, 'v', ref='D3', val='STAT')
    L(msp, la[0], la[1], r1[0], r1[1])
    L(msp, lk[0], lk[1], 150, 66)
    L(msp, 150, 66, 172, 66)
    TXT(msp, 172.8, 66, 'LED_STAT (PC13, 低电平点亮)', h=2.0, layer='NET', align='ml', color=C_CYAN)

    # ---- 电机电源 ----
    func(msp, 56, 104, '电机供电 (独立电源)')
    RECT(msp, 60, 60, 10, 26)
    L(msp, 65, 86, 65, 92)
    L(msp, 65, 60, 65, 54)
    TXT(msp, 56, 88, '+', h=3.0, align='mr')
    TXT(msp, 56, 64, '-', h=3.0, align='mr')
    TXT(msp, 65, 49, 'BT1  7.4V 锂电池', h=2.2, layer='NAME', align='tc')
    L(msp, 65, 92, 65, 96)
    L(msp, 65, 96, 100, 96)
    sa, sb = button(msp, 108, 96, 'h', ref='SW2', val='PWR')
    L(msp, sb[0], sb[1], 122, 96)
    L(msp, 122, 96, 122, 104)
    TXT(msp, 123.5, 100, 'VM (至电机驱动)', h=2.1, layer='NET', align='ml', color=C_CYAN)
    gnd(msp, 65, 54)
    note(msp, 30, 40, '① 逻辑电源 (+3V3/+5V) 与电机电源 (VM) 相互隔离, 共地 (GND 单点汇接);', h=1.9)
    note(msp, 30, 35.5, '② 电机启停瞬间电流大, BT1 端并联大容量电解电容 (见图纸四 C14/C15) 抑制母线跌落。', h=1.9)


# ===================== 图纸 3: 传感器接口电路 =====================

def sheet3(doc):
    msp = doc.modelspace()
    frame(msp, 3, '传感器接口电路')

    # ---- I2C 总线 ----
    func(msp, 160, 172, 'I2C1 总线拓扑  (PB6/PB7, 100kHz 标准模式)')
    L(msp, 40, 162, 280, 162)
    L(msp, 40, 150, 280, 150)
    TXT(msp, 40, 163.5, 'I2C1_SCL', h=2.2, layer='NET', align='bl', color=C_CYAN)
    TXT(msp, 280, 163.5, 'I2C1_SCL', h=2.2, layer='NET', align='br', color=C_CYAN)
    TXT(msp, 40, 148.5, 'I2C1_SDA', h=2.2, layer='NET', align='tl', color=C_CYAN)
    TXT(msp, 280, 148.5, 'I2C1_SDA', h=2.2, layer='NET', align='tr', color=C_CYAN)
    vcc(msp, 52, 168, '+3V3')
    r1, r2 = resistor(msp, 52, 166, 'v', ref='R6', val='4.7k')
    L(msp, r2[0], r2[1], 52, 168)
    L(msp, r1[0], r1[1], 52, 162)
    DOT(msp, 52, 162)
    vcc(msp, 68, 168, '+3V3')
    r1, r2 = resistor(msp, 68, 166, 'v', ref='R7', val='4.7k')
    L(msp, r2[0], r2[1], 68, 168)
    L(msp, r1[0], r1[1], 68, 150)
    DOT(msp, 68, 150)

    # ---- MPU6050 ----
    MP = mod_block(msp, 64, 78, 68, 56, 'U3', 'MPU6050  (GY-521 模块)',
                   left=['VCC', 'GND', 'SCL', 'SDA'], right=['XDA', 'XCL', 'AD0', 'INT'],
                   sub='三轴陀螺 + 三轴加速度')
    lx, ly = MP['VCC']
    L(msp, lx, ly, lx - 10, ly)
    vcc(msp, lx - 10, ly, '+3V3')
    lx, ly = MP['GND']
    L(msp, lx, ly, lx - 14, ly)
    gnd(msp, lx - 14, ly)
    lx, ly = MP['SCL']
    L(msp, lx, ly, lx - 22, ly)
    TXT(msp, lx - 22.8, ly, 'I2C1_SCL', h=2.0, layer='NET', align='mr', color=C_CYAN)
    lx, ly = MP['SDA']
    L(msp, lx, ly, lx - 22, ly)
    TXT(msp, lx - 22.8, ly, 'I2C1_SDA', h=2.0, layer='NET', align='mr', color=C_CYAN)
    for k in ('XDA', 'XCL'):
        x, y = MP[k]
        L(msp, x, y, x + 4, y)
        CROSS(msp, x + 5.2, y)
    x, y = MP['AD0']
    L(msp, x, y, x + 8, y)
    L(msp, x + 8, y, x + 8, y - 8)
    gnd(msp, x + 8, y - 8)
    TXT(msp, x + 9.5, y, 'AD0=0 → 0x68', h=1.9, layer='NET', align='ml', color=C_CYAN)
    x, y = MP['INT']
    L(msp, x, y, x + 8, y)
    TXT(msp, x + 8.8, y, 'MPU_INT (可选)', h=1.9, layer='NET', align='ml', color=C_CYAN)

    # ---- HMC5883L ----
    HM = mod_block(msp, 204, 78, 60, 56, 'U4', 'HMC5883L  (GY-271 模块)',
                   left=['VCC', 'GND', 'SCL', 'SDA'], right=['DRDY'],
                   sub='三轴磁力计  I2C 0x1E')
    lx, ly = HM['VCC']
    L(msp, lx, ly, lx - 10, ly)
    vcc(msp, lx - 10, ly, '+3V3')
    lx, ly = HM['GND']
    L(msp, lx, ly, lx - 14, ly)
    gnd(msp, lx - 14, ly)
    lx, ly = HM['SCL']
    L(msp, lx, ly, lx - 14, ly)
    TXT(msp, lx - 14.8, ly, 'I2C1_SCL', h=2.0, layer='NET', align='mr', color=C_CYAN)
    lx, ly = HM['SDA']
    L(msp, lx, ly, lx - 14, ly)
    TXT(msp, lx - 14.8, ly, 'I2C1_SDA', h=2.0, layer='NET', align='mr', color=C_CYAN)
    x, y = HM['DRDY']
    L(msp, x, y, x + 8, y)
    TXT(msp, x + 8.8, y, 'MAG_DRDY', h=1.9, layer='NET', align='ml', color=C_CYAN)

    note(msp, 30, 62, '① 两颗传感器共用 I2C1 总线 (PB6=SCL / PB7=SDA), 总线上拉 4.7kΩ ×2 (R6/R7);', h=1.9)
    note(msp, 30, 57.5, '② MPU6050 固件使能 I2C 旁路模式 (BYPASS_EN, INT_PIN_CFG=0x02), 便于扩展从机;', h=1.9)
    note(msp, 30, 53, '③ GY-521 / GY-271 模块板载 3.3V LDO 与上拉, VCC 接 +3V3 (亦可接 +5V);', h=1.9)
    note(msp, 30, 48.5, '④ SCL/SDA 并行走线且尽量短; 100kHz 标准模式 (F103 硬件 I2C 400kHz 突发读有数据损坏风险)。', h=1.9)


# ===================== 图纸 4: 通信与电机驱动接口 =====================

def sheet4(doc):
    msp = doc.modelspace()
    frame(msp, 4, '通信与电机驱动接口')

    # ---- 上位机 / 串口 (顶部通信行) ----
    mod_block(msp, 28, 140, 44, 24, 'PC', '上位机',
              right=['USB'], sub='Python / C# 数据处理与可视化')
    L(msp, 76, 152, 98, 152)
    TXT(msp, 86, 153.5, 'USB', h=1.9, layer='NET', align='bc', color=C_CYAN)
    FT = mod_block(msp, 98, 136, 62, 28, 'U5', 'FT232RL  USB-TTL',
                   right=['TXD', 'RXD', 'VCC', 'GND'], sub='外置 USB 转串口')
    for pk, net in [('TXD', 'USART1_RX (PA10)'), ('RXD', 'USART1_TX (PA9)')]:
        x, y = FT[pk]
        L(msp, x, y, x + 12, y)
        TXT(msp, x + 12.8, y, net, h=2.0, layer='NET', align='ml', color=C_CYAN)
    x, y = FT['VCC']
    L(msp, x, y, x + 6, y)
    vcc(msp, x + 6, y, '+3V3')
    x, y = FT['GND']
    L(msp, x, y, x + 6, y)
    gnd(msp, x + 6, y)
    note(msp, 128, 131.5, '串口参数: 460800 bps, 8N1, 无硬件流控', h=1.9)
    note(msp, 28, 40, '注: 固件未使用 USB CDC, 而采用外置 FT232RL 转接 (见 stm32f1xx_it.c)', h=1.9)

    # ---- SWD 下载口 ----
    SW = mod_block(msp, 194, 136, 60, 28, 'J1', 'SWD 下载调试口',
                   right=['3V3', 'SWDIO', 'SWCLK', 'GND'], sub='接 ST-Link V2')
    x, y = SW['3V3']
    L(msp, x, y, x + 10, y)
    vcc(msp, x + 10, y, '+3V3')
    for pk, net in [('SWDIO', 'SWDIO (PA13)'), ('SWCLK', 'SWCLK (PA14)')]:
        x, y = SW[pk]
        L(msp, x, y, x + 10, y)
        TXT(msp, x + 10.8, y, net, h=2.0, layer='NET', align='ml', color=C_CYAN)
    x, y = SW['GND']
    L(msp, x, y, x + 10, y)
    gnd(msp, x + 10, y)

    # ---- TB6612 电机驱动 ----
    TB = mod_block(msp, 42, 62, 84, 72, 'U6', 'TB6612FNG',
                   left=['VCC', 'GND', 'STBY', 'PWMA', 'AIN1', 'AIN2',
                         'PWMB', 'BIN1', 'BIN2', 'VM'],
                   right=['AO1', 'AO2', 'BO1', 'BO2'],
                   sub='双路电机驱动')
    nets_l = {'PWMA': 'PA6/PWMA', 'AIN1': 'PB12', 'AIN2': 'PB13',
              'PWMB': 'PA7/PWMB', 'BIN1': 'PB14', 'BIN2': 'PB15'}
    for k, v in nets_l.items():
        x, y = TB[k]
        L(msp, x, y, x - 8, y)
        TXT(msp, x - 8.8, y, v, h=1.9, layer='NET', align='mr', color=C_CYAN)
    xv, yv = TB['VCC']
    L(msp, xv, yv, xv - 10, yv)
    vcc(msp, xv - 10, yv, '+3V3')
    xs, ys = TB['STBY']
    L(msp, xs, ys, xs - 10, ys)
    L(msp, xs - 10, ys, xs - 10, yv)
    DOT(msp, xs - 10, yv)
    xg, yg = TB['GND']
    L(msp, xg, yg, xg - 16, yg)
    gnd(msp, xg - 16, yg)
    x, y = TB['VM']
    L(msp, x, y, x - 8, y)
    TXT(msp, x - 8.8, y, 'VM 7.4V', h=1.9, layer='NET', align='mr', color=C_CYAN)

    # 电机 (固件将 M1/M2 视为左轮, M3/M4 视为右轮, 同侧并联)
    def motor(x, yc, ref, name, r=10.0):
        """直流电动机 (GB/T 4728 / IEC 60617): 圆圈 + 圈内 M + 直流限定符号 '—'

        标准中无“减速电机”专用符号, 减速机构属机械件, 故以直流电动机符号表示,
        “减速”由下方功能区标题注明。引线端子位于圆圈左侧 (±6)。
        """
        cx = x + 8 + r
        dy, dx = 6.0, (r * r - 36.0) ** 0.5
        L(msp, x, yc + dy, cx - dx, yc + dy)
        L(msp, x, yc - dy, cx - dx, yc - dy)
        CIRC(msp, cx, yc, r, lw=40)
        TXT(msp, cx, yc + 1.2, 'M', h=5.8, layer='SYM', align='mc', color=C_BLACK)
        L(msp, cx - 4.0, yc - 6.0, cx + 4.0, yc - 6.0, lw=32)   # “—” 直流限定符号
        TXT(msp, cx + r + 3.0, yc + 1.2, ref, h=2.2, layer='NAME', align='ml', color=C_BLUE)
        TXT(msp, cx + r + 3.0, yc - 3.8, name, h=2.0, layer='NAME', align='ml', color=C_BLUE)

    a1, a2 = TB['AO1'], TB['AO2']
    L(msp, a1[0], a1[1], 138, a1[1])
    L(msp, 138, a1[1], 138, 118)
    L(msp, 138, 118, 152, 118)
    L(msp, a2[0], a2[1], 132, a2[1])
    L(msp, 132, a2[1], 132, 106)
    L(msp, 132, 106, 152, 106)
    motor(152, 112, 'M1 / M2', '左轮')
    func(msp, 172, 94.5, '直流减速电机')

    b1, b2 = TB['BO1'], TB['BO2']
    L(msp, b1[0], b1[1], 144, b1[1])
    L(msp, 144, b1[1], 144, 82)
    L(msp, 144, 82, 152, 82)
    L(msp, b2[0], b2[1], 138, b2[1])
    L(msp, 138, b2[1], 138, 70)
    L(msp, 138, 70, 152, 70)
    motor(152, 76, 'M3 / M4', '右轮')

    ca, cb = cap(msp, 232, 116, 'v', ref='C14', val='100nF')
    vcc(msp, 232, 122, '+3V3')
    L(msp, cb[0], cb[1], 232, 122)
    gnd(msp, ca[0], ca[1])
    ca, cb = cap(msp, 246, 116, 'v', ref='C15', val='100uF', pol=True)
    L(msp, cb[0], cb[1], 246, 122)
    L(msp, 246, 122, 232, 122)
    DOT(msp, 232, 122)
    gnd(msp, ca[0], ca[1])
    TXT(msp, 262, 120, 'VCC 去耦', h=2.0, layer='NAME', align='ml')
    TXT(msp, 262, 115, 'VM 储能', h=2.0, layer='NAME', align='ml')

    note(msp, 28, 50, '① 固件将 M1/M2 视为左轮、M3/M4 视为右轮, 差速转向 (control_task.c 运动学);', h=1.9)
    note(msp, 28, 45.5, '② TIM3 产生 10kHz PWM (PA6/PA7), 方向由 PB12~PB15 决定; TB6612FNG 双路驱动 (1.2A/路), 3.3V 逻辑可直驱。', h=1.9)


# ===================== 渲染 =====================

def render_preview(dxf_path, png_path, pdf_path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from ezdxf.addons.drawing import RenderContext, Frontend
    from ezdxf.addons.drawing.matplotlib import MatplotlibBackend

    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()
    fig = plt.figure(figsize=(PW / 25.4, PH / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()
    ctx = RenderContext(doc)
    ctx.set_current_layout(msp)
    out = MatplotlibBackend(ax)
    out.set_background('#FFFFFF')
    Frontend(ctx, out).draw_layout(msp, finalize=True)
    fig.savefig(png_path, dpi=260, facecolor='white')
    fig.savefig(pdf_path, facecolor='white')
    plt.close(fig)


def main():
    builders = [sheet1, sheet2, sheet3, sheet4]
    names = ['1_主控最小系统', '2_电源与指示电路', '3_传感器接口电路', '4_通信与电机驱动接口']
    made = []
    for fn, nm in zip(builders, names):
        doc = new_doc()
        fn(doc)
        dxf = os.path.join(OUT, '硬件原理图_%s%s.dxf' % (nm, SUFFIX))
        doc.saveas(dxf)
        made.append((dxf, nm))
        print('DXF  ->', dxf)
    for dxf, nm in made:
        png = os.path.join(OUT, '硬件原理图_%s%s.png' % (nm, SUFFIX))
        pdf = os.path.join(OUT, '硬件原理图_%s%s.pdf' % (nm, SUFFIX))
        try:
            render_preview(dxf, png, pdf)
            print('预览 ->', png)
        except Exception as e:
            print('渲染失败:', nm, e)
    print('完成，共 %d 张' % len(made))


if __name__ == '__main__':
    main()
