# -*- coding: utf-8 -*-
"""Faithful Chinese redraw of Figure A1, matching the original draw.io styling
(square-cornered boxes, sampled palette, same geometry)."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, FancyArrowPatch
from matplotlib.font_manager import FontProperties

YH = FontProperties(fname=r'C:\Windows\Fonts\msyh.ttc')     # regular
YHB = FontProperties(fname=r'C:\Windows\Fonts\msyhbd.ttc')   # bold

# --- sampled palette ---
HW_F, HW_S, HW_T = '#DEEAF4', '#2170B5', '#2170B5'   # hardware
CM_F, CM_S, CM_T = '#FBEFE5', '#D95E03', '#D95E03'   # communication
GR_F, GR_S, GR_T = '#E4F1E8', '#248C45', '#248C45'   # host pc
PU_F, PU_S, PU_T = '#F0EDF6', '#6B52A3', '#6B52A3'   # output
TITLE = '#212121'
ORANGE_ARROW = '#D95E03'

W, H = 1923, 1018
fig = plt.figure(figsize=(W/160, H/160), dpi=160)
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W); ax.set_ylim(0, H); ax.axis('off')

def Y(py):                      # top-down pixel -> matplotlib y
    return H - py

def box(x0, x1, y0, y1, fc, ec, text, fs=12, weight='reg', lw=1.9):
    ax.add_patch(Rectangle((x0, Y(y1)), x1-x0, y1-y0, fc=fc, ec=ec,
                           lw=lw, zorder=2, joinstyle='miter'))
    ax.text((x0+x1)/2, Y((y0+y1)/2), text, ha='center', va='center', fontsize=fs,
            color='#1A1A1A', fontproperties=(YHB if weight=='bold' else YH),
            zorder=3, linespacing=1.45)

def arrow(p0, p1, color=HW_S, lw=1.5):
    ax.add_patch(FancyArrowPatch((p0[0], Y(p0[1])), (p1[0], Y(p1[1])),
        arrowstyle='-|>', mutation_scale=17, color=color, lw=lw,
        zorder=4, shrinkA=0, shrinkB=0))

def layer_label(x, y, s, color, fs=15.5):
    ax.text(x, Y(y), s, ha='left', va='center', fontsize=fs, color=color,
            fontproperties=YHB, zorder=3)

# title
ax.text(W/2, Y(26), '图 A1. 系统架构与实验平台', ha='center', va='center',
        fontsize=17, color=TITLE, fontproperties=YHB, zorder=3)

# ---- hardware layer ----
layer_label(34, 100, '硬件层', HW_T)
box(2,    390,  140, 272, HW_F, HW_S, 'STM32F103C8T6\n72 MHz ARM M3\nFreeRTOS', fs=11.5)
box(491,  878,  140, 272, HW_F, HW_S, 'MPU6050 IMU\n6轴, I2C 400kHz\n100 Hz 采样', fs=12)
box(980,  1367, 140, 272, HW_F, HW_S, '移动机器人\n差速驱动\n直流电机 PWM', fs=12)
arrow((392, 206), (489, 206))
ax.text(440, Y(188), 'I2C', ha='center', va='bottom', fontsize=10.5, color='#333333', fontproperties=YH)

# ---- communication layer ----
layer_label(34, 377, '通信层', CM_T)
box(491, 1388, 416, 527, CM_F, CM_S, 'USART1 @ 460800 baud\n29 字节二进制帧 + CRC16-CCITT', fs=12.5)
arrow((196, 276), (472, 412))    # STM32 -> comm
arrow((1002, 276), (866, 412))   # robot -> comm
arrow((939, 529), (939, 650), color=ORANGE_ARROW)

# ---- host pc layer ----
layer_label(34, 610, '上位机层（Python + MATLAB）', GR_T)
box(3,    389,  713, 908, GR_F, GR_S, '实时波形\nPyQt5', fs=12)
box(449,  836,  713, 908, GR_F, GR_S, 'Allan\n方差分析', fs=12)
box(895,  1282, 713, 908, GR_F, GR_S, 'FFT/PSD\n频谱分析', fs=12)
box(1341, 1728, 713, 908, GR_F, GR_S, '卡尔曼与深度学习\n滤波对比', fs=12)

# ---- output bar (dashed) ----
ax.add_patch(Rectangle((5, Y(1012)), 1912, 76, fc=PU_F, ec=PU_S,
                       lw=1.9, ls=(0, (6, 3)), zorder=2))
ax.text(W/2, Y(974), '输出：R/Q 参数   ·   降噪信号   ·   CRLB 验证   ·   110 次试验数据库',
        ha='center', va='center', fontsize=12.5, color=PU_T, fontproperties=YHB, zorder=3)

out = r'C:\Users\xing2\Desktop\图A1_系统架构与实验平台_中文.png'
fig.savefig(out, dpi=160, facecolor='white')
print('saved', out, W, H)
