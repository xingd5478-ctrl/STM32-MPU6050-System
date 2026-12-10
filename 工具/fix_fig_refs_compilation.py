# -*- coding: utf-8 -*-
"""补漏：汇编正文里引用旧图号的段落（如「实验照片如图 5-4、图 5-5 所示」）也要顺延 +4。

首次插入脚本只处理了图注段落，漏了正文引用段。这里做一遍通用扫描：
凡「不以 图 5- 开头的正文段落」中出现 图 5-4..5-14，一律 +4。
"""
import os
import re

import docx
from docx.oxml.ns import qn

BASE = r"C:\Users\xing2\Desktop\STM32-MPU6050-System - 副本"
DOCX = os.path.join(BASE, "工创", "行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋",
                    "03_项目支撑性材料汇编.docx")
SHIFT_FROM = 4
SHIFT_TO = 14
DELTA = 4


def main():
    doc = docx.Document(DOCX)
    changed = []
    for i, p in enumerate(doc.paragraphs):
        t = p.text.strip()
        # 图注段本身（图 5-4：硬件原理图…）已经是新号，跳过
        if re.match(r'^图\s*5-\d+', t):
            continue
        if not re.search(r'图\s*5-\d+', t):
            continue
        for r in p.runs:
            m = re.search(r'5-(\d+)', r.text)
            if not m:
                continue
            n = int(m.group(1))
            if not (SHIFT_FROM <= n <= SHIFT_TO):
                continue
            old = r.text
            r.text = re.sub(r'5-(\d+)',
                            lambda mm: '5-%d' % (int(mm.group(1)) + DELTA), old)
            changed.append((i, old.strip(), r.text.strip()))

    if not changed:
        print('无需修改')
        return
    doc.save(DOCX)
    print('正文图号引用顺延 %d 处:' % len(changed))
    for i, o, n in changed:
        print('  para %-4d %-8s -> %s' % (i, o, n))


if __name__ == '__main__':
    main()
