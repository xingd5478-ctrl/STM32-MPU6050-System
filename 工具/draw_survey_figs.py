# -*- coding: utf-8 -*-
"""Generate the survey-report figures in an academic (journal) style.

Every project number comes from the paper's tables (英文版论文.tex) or is
computed live from raw experiment CSVs. Style: serif (Times New Roman + SimSun),
colour-blind-safe Okabe-Ito palette, inward ticks, full box spines, no in-figure
title (captions live in the document), 300 dpi.
"""
import os
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Patch

# ---- academic rcParams -------------------------------------------------------
plt.rcParams.update({
    'font.family': ['Times New Roman', 'SimSun'],
    'axes.linewidth': 0.8,
    'axes.labelsize': 10,
    'xtick.labelsize': 9,
    'ytick.labelsize': 9,
    'xtick.direction': 'in',
    'ytick.direction': 'in',
    'xtick.major.size': 4, 'ytick.major.size': 4,
    'xtick.minor.size': 2, 'ytick.minor.size': 2,
    'xtick.top': True, 'ytick.right': True,
    'legend.frameon': False,
    'legend.fontsize': 8.5,
    'axes.grid': False,
    'figure.dpi': 300,
    'savefig.dpi': 300,
    'savefig.bbox': 'tight',
    'savefig.facecolor': 'white',
    'axes.unicode_minus': False,
})

FP = FontProperties(family=['Times New Roman', 'SimSun'])
FS = FontProperties(family=['Times New Roman', 'SimSun'], style='italic')

# Okabe-Ito colour-blind-safe palette
BLUE, SKY, ORANGE, GREEN, VERM, GREY = (
    '#0072B2', '#56B4E9', '#E69F00', '#009E73', '#D55E00', '#999999')

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'figs')
os.makedirs(OUT, exist_ok=True)


def grid(ax, axis='y'):
    ax.grid(axis=axis, color='#d9d9d9', lw=0.5, ls='-', zorder=0)
    ax.set_axisbelow(True)


def save(fig, name):
    p = os.path.join(OUT, name)
    fig.savefig(p)
    plt.close(fig)
    print(' ->', name)


# ---------------------------------------------------------------- 图1 市场规模
fig, ax = plt.subplots(figsize=(4.4, 3.1))
yrs = ['2025', '2026*']
val = [48.5, 54.0]
bars = ax.bar(yrs, val, width=0.45, color=[BLUE, SKY],
              edgecolor='black', linewidth=0.7, zorder=3)
bars[1].set_hatch('///')
for b, v in zip(bars, val):
    ax.text(b.get_x() + b.get_width() / 2, v + 1.2, '%.1f' % v,
            ha='center', va='bottom', fontproperties=FP, fontsize=9.5)
ax.set_ylim(0, 66)
ax.set_ylabel('规模（亿元）', fontproperties=FP)
ax.set_xlabel('年份', fontproperties=FP)
grid(ax)
ax.text(1.0, 60, '同比 +11%', ha='center', fontproperties=FP, fontsize=8.5, color=VERM)
ax.legend(handles=[Patch(facecolor=BLUE, edgecolor='black', label='实际值'),
                   Patch(facecolor=SKY, edgecolor='black', hatch='///', label='预测值')],
          loc='upper left', handlelength=1.4, prop=FP)
save(fig, 'fig1_market.png')

# ---------------------------------------------------------------- 图2 Allan曲线
CSV = r'C:\Users\xing2\Desktop\STM32-MPU6050-System - 副本\工创\提交材料\04_实物与实验素材\试验数据\静态实验_全时段_Allan.csv'
gz = np.loadtxt(CSV, delimiter=',', skiprows=1, usecols=9)      # gz_dps
print('allan samples:', gz.size)
fs = 100.0
dt = 1.0 / fs
N = gz.size
csum = np.concatenate(([0.0], np.cumsum(gz)))
ms = np.unique(np.round(np.logspace(0, np.log10(N // 4), 60)).astype(int))
tau, adev = [], []
for m in ms:
    n = N // m * m
    seg = csum[m:n + 1:m] - csum[0:n - m + 1:m]         # sums of each block
    mean = seg / m                                       # block averages
    d = np.diff(mean)
    if d.size < 2:
        continue
    var = np.sum(d * d) / (2.0 * d.size)
    tau.append(m * dt)
    adev.append(np.sqrt(var))
tau, adev = np.array(tau), np.array(adev)
print('tau %.3f..%.1f s, adev %.2e..%.2e' % (tau[0], tau[-1], adev[0], adev[-1]))

fig, ax = plt.subplots(figsize=(4.6, 3.4))
i0 = 2
ax.loglog(tau[:12], adev[i0] * (tau[:12] / tau[i0]) ** -0.5, ls='--', color=SKY,
          lw=0.9, label='斜率 −1/2（ARW）')
ax.loglog(tau[-12:], adev[-6] * (tau[-12:] / tau[-6]) ** 0.5, ls='--', color=ORANGE,
          lw=0.9, label='斜率 +1/2（RRW）')
ax.loglog(tau, adev, '-o', color=BLUE, ms=2.6, lw=1.1, mfc=BLUE, mec=BLUE, zorder=3)
ax.set_xlabel('相关时间 τ（s）', fontproperties=FP)
ax.set_ylabel('Allan 偏差 σ(τ)（°/s）', fontproperties=FP)
ax.grid(True, which='major', color='#d9d9d9', lw=0.5)
ax.set_axisbelow(True)
ax.legend(loc='lower left', handlelength=2.0, prop=FP)
save(fig, 'fig2_allan.png')

# ---------------------------------------------------------------- 图3 三芯片 R/Q
fig, ax = plt.subplots(figsize=(4.2, 3.1))
chips = ['芯片 1', '芯片 2', '芯片 3']
rq = [365.9, 379.9, 1642.4]
bars = ax.bar(chips, rq, width=0.45, color=[BLUE, BLUE, VERM],
              edgecolor='black', linewidth=0.7, zorder=3)
for b, v in zip(bars, rq):
    ax.text(b.get_x() + b.get_width() / 2, v + 40, '%.1f' % v,
            ha='center', va='bottom', fontproperties=FP, fontsize=9)
ax.set_ylim(0, 1950)
ax.set_ylabel('R/Q', fontproperties=FP)
ax.set_xlabel('芯片编号', fontproperties=FP)
grid(ax)
ax.annotate('变异系数 CoV = 92.1%', xy=(2, 1642), xytext=(0.15, 1350),
            fontproperties=FP, fontsize=8.5, color=VERM,
            arrowprops=dict(arrowstyle='->', color=VERM, lw=0.9))
save(fig, 'fig3_crosschip.png')

# ---------------------------------------------------------------- 图4 偏航漂移
fig, ax = plt.subplots(figsize=(4.0, 3.1))
labs = ['纯陀螺积分', '九轴融合']
vv = [24.0, 0.097]
bars = ax.bar(labs, vv, width=0.42, color=[GREY, GREEN],
              edgecolor='black', linewidth=0.7, zorder=3)
for b, v in zip(bars, vv):
    ax.text(b.get_x() + b.get_width() / 2, v * 1.3, '%.3f°' % v,
            ha='center', va='bottom', fontproperties=FP, fontsize=9)
ax.set_yscale('log')
ax.set_ylim(0.03, 80)
ax.set_ylabel('30 s 漂移标准差（°）', fontproperties=FP)
ax.set_xlabel('解算方式', fontproperties=FP)
grid(ax)
ax.annotate('改善约 250×', xy=(1, 0.097), xytext=(0.32, 0.22),
            fontproperties=FP, fontsize=8.5, color=GREEN,
            arrowprops=dict(arrowstyle='->', color=GREEN, lw=0.9))
save(fig, 'fig4_yaw.png')

# ---------------------------------------------------------------- 图5 实验构成饼图
fig, ax = plt.subplots(figsize=(3.8, 3.2))
sizes = [90, 20]
labels = ['偏航通道\n90 次', 'Pitch/Roll 通道\n20 次']
wedges, _, autot = ax.pie(
    sizes, labels=labels, colors=[BLUE, ORANGE], autopct='%1.1f%%',
    startangle=90, counterclock=False,
    textprops={'fontproperties': FP, 'fontsize': 9},
    wedgeprops={'edgecolor': 'white', 'linewidth': 1.0}, labeldistance=1.12,
    pctdistance=0.66)
for t in autot:
    t.set_fontproperties(FP); t.set_fontsize(9); t.set_color('white')
ax.set_aspect('equal')
save(fig, 'fig5_experiments.png')

# ---------------------------------------------------------------- 图6 12方法RMSE
methods = ['无滤波', '滑动平均', '中值', '指数平滑', '巴特沃斯', '互补融合',
           '卡尔曼', '自适应卡尔曼', 'CNN', 'TCN', 'LSTM', 'LSTM-物理']
rmse = [0.0316, 0.0122, 0.0150, 0.0150, 0.0127, 0.0048,
        0.0051, 0.0053, 0.0027, 0.0018, 0.0001, 0.0001]
cols = [GREY] + [BLUE] * 7 + [ORANGE] * 4
fig, ax = plt.subplots(figsize=(5.0, 3.8))
ypos = np.arange(len(methods))[::-1]
ax.barh(ypos, rmse, color=cols, height=0.62, edgecolor='black', linewidth=0.5, zorder=3)
ax.set_yticks(ypos); ax.set_yticklabels(methods, fontproperties=FP, fontsize=8.5)
ax.set_xscale('log'); ax.set_xlim(5e-5, 0.12)
for y, v in zip(ypos, rmse):
    ax.text(v * 1.18, y, '%g' % v, va='center', fontproperties=FP, fontsize=7.5)
grid(ax, axis='x')
ax.set_xlabel('RMSE（°/s）', fontproperties=FP)
ax.legend(handles=[Patch(facecolor=GREY, edgecolor='black', label='无滤波基线'),
                   Patch(facecolor=BLUE, edgecolor='black', label='经典滤波'),
                   Patch(facecolor=ORANGE, edgecolor='black', label='深度学习')],
          loc='lower right', handlelength=1.4, prop=FP)
save(fig, 'fig6_methods.png')

# ---------------------------------------------------------------- 图7 文献主题分布
themes = ['A 传感器与惯导基础', 'B Allan 方差建模', 'C 卡尔曼滤波基础',
          'D 自适应/鲁棒滤波', 'E 姿态估计与融合', 'F 深度学习降噪',
          'G 稳定性与收敛理论', 'H 参数自动整定', 'I 标准与器件资料']
cnt = [6, 10, 7, 12, 13, 21, 2, 2, 2]
order = np.argsort(cnt)
themes = [themes[i] for i in order]
cnt = [cnt[i] for i in order]
cols = [VERM if c <= 2 else (ORANGE if c >= 20 else BLUE) for c in cnt]
fig, ax = plt.subplots(figsize=(5.2, 3.4))
y = np.arange(len(themes))
ax.barh(y, cnt, color=cols, height=0.66, edgecolor='black', linewidth=0.5, zorder=3)
ax.set_yticks(y); ax.set_yticklabels(themes, fontproperties=FP, fontsize=8.5)
ax.set_xlim(0, 24)
for yi, c in zip(y, cnt):
    ax.text(c + 0.35, yi, '%d' % c, va='center', fontproperties=FP, fontsize=8)
grid(ax, axis='x')
ax.set_xlabel('文献篇数', fontproperties=FP)
ax.legend(handles=[Patch(facecolor=BLUE, edgecolor='black', label='常规主题'),
                   Patch(facecolor=ORANGE, edgecolor='black', label='研究热点'),
                   Patch(facecolor=VERM, edgecolor='black', label='理论洼地')],
          loc='lower right', handlelength=1.4, prop=FP)
save(fig, 'fig7_theme.png')

print('done ->', OUT)
