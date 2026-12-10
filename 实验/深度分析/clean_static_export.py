#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""导出清洗后的 2h 静态 CSV，供上位机智能诊断出图使用。

清洗口径与 9_calibration_clean_unified.py 完全一致：
    bad = (crc_ok < 1) | (|gx_dps| > 5) | (|gy_dps| > 5) | (|gz_dps| > 5)
输出保留原表头与列序，只删行。
"""

import os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(PROJ, '实验', '实验数据', '1、2', 'experiment1_static_2h.csv')
OUT = os.path.join(PROJ, '工创', '信息技术新工科竞赛_作品提交', '04_试验数据',
                   '试验数据', '静态实验_2h_清洗后.csv')
SPIKE_LIMIT_DPS = 5.0

with open(SRC, 'r', encoding='utf-8') as f:
    header = f.readline().rstrip('\n')

d = np.genfromtxt(SRC, delimiter=',', names=True, invalid_raise=False)
gx, gy, gz = d['gx_dps'], d['gy_dps'], d['gz_dps']
crc = d['crc_ok'].astype(int)
bad = (crc < 1) | (np.abs(gx) > SPIKE_LIMIT_DPS) | (np.abs(gy) > SPIKE_LIMIT_DPS) \
    | (np.abs(gz) > SPIKE_LIMIT_DPS)
keep = ~bad

os.makedirs(os.path.dirname(OUT), exist_ok=True)
with open(SRC, 'r', encoding='utf-8') as fin, open(OUT, 'w', encoding='utf-8', newline='') as fout:
    fin.readline()
    fout.write(header + '\n')
    for i, line in enumerate(fin):
        if keep[i]:
            fout.write(line)

print(f'总帧 {len(d)}，坏帧 {int(bad.sum())}，保留 {int(keep.sum())}')
print(f'已写出: {OUT}')
