# -*- coding: utf-8 -*-
"""向《03_项目支撑性材料汇编.docx》§5.2 定点插入 4 张硬件原理图。

规则（见 memory）：禁止重建 docx，只做定点插入 + 先备份。
插入后把所有后续「图 5-N」引用整体顺延 +4（单趟映射，避免二次偏移）。
"""
import copy
import os
import re
import sys

import docx
from docx.shared import Cm, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

BASE = r"C:\Users\xing2\Desktop\STM32-MPU6050-System - 副本"
DOCX = os.path.join(BASE, "工创", "行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋",
                    "03_项目支撑性材料汇编.docx")
FIGDIR = os.path.join(BASE, "下位机", "stm32接线示意图", "硬件原理图")

# (PNG 文件名, 图注)
FIGURES = [
    ("硬件原理图_1_主控最小系统.png", "图 5-4：硬件原理图（1/4）主控最小系统"),
    ("硬件原理图_2_电源与指示电路.png", "图 5-5：硬件原理图（2/4）电源与指示电路"),
    ("硬件原理图_3_传感器接口电路.png", "图 5-6：硬件原理图（3/4）传感器接口电路"),
    ("硬件原理图_4_通信与电机驱动接口.png", "图 5-7：硬件原理图（4/4）通信与电机驱动接口"),
]

ANCHOR_IDX = 350                # 「图 5-3：硬件电路实物（背面）」段落
CAP_TMPL_IDX = 348              # 图注模板段落（含正确字体/字号/居中/段距）
RENUM_IDX = [345, 348, 350, 364, 367, 369, 371, 373, 389, 391, 393, 395, 397, 399, 401]
SHIFT = {n: n + 4 for n in range(4, 15)}   # 图5-4..5-14 -> 5-8..5-18

TEXT_WIDTH_CM = 15.6


def main():
    doc = docx.Document(DOCX)
    ps = doc.paragraphs
    anchor = ps[ANCHOR_IDX]._p

    # ---- 图注模板：只保留第一个 run（携带正确 rPr）----
    cap_tmpl = copy.deepcopy(ps[CAP_TMPL_IDX]._p)
    runs = cap_tmpl.findall(qn('w:r'))
    for r in runs[1:]:
        cap_tmpl.remove(r)
    assert len(cap_tmpl.findall(qn('w:r'))) == 1

    # ---- 生成 8 个新段落（先追加到文末，再搬到锚点后）----
    new_elems = []
    for png, caption in FIGURES:
        path = os.path.join(FIGDIR, png)
        if not os.path.exists(path):
            sys.exit("缺少图片: " + path)

        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.paragraph_format.space_before = Pt(8)
        p_img.paragraph_format.space_after = Pt(2)
        p_img.add_run().add_picture(path, width=Cm(TEXT_WIDTH_CM))

        cap = copy.deepcopy(cap_tmpl)
        t = cap.findall(qn('w:r'))[0].find(qn('w:t'))
        t.text = caption

        new_elems.extend([p_img._p, cap])

    for el in reversed(new_elems):
        anchor.addnext(el)

    # ---- 后续图号顺延 +4（单趟，仅限已识别的图注/正文段落）----
    changed = []
    for i in RENUM_IDX:
        p = ps[i]
        if not re.search(r'图\s*5-\d+', p.text):
            continue
        for r in p.runs:
            if re.search(r'5-\d+', r.text):
                old = r.text
                r.text = re.sub(r'5-(\d+)',
                                lambda m: '5-%d' % SHIFT.get(int(m.group(1)),
                                                            int(m.group(1))), old)
                if r.text != old:
                    changed.append((i, old.strip(), r.text.strip()))

    doc.save(DOCX)
    print('已插入 %d 张原理图 + 图注' % len(FIGURES))
    print('图号顺延共 %d 处:' % len(changed))
    for i, o, n in changed:
        print('  para %-4d %-10s -> %s' % (i, o, n))


if __name__ == '__main__':
    main()
