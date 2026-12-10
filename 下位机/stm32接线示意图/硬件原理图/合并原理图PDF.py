# -*- coding: utf-8 -*-
"""把 4 张硬件原理图 PNG 源图合并为一个 A4 横向 PDF, 每页页脚标注页码。

直接用 PNG 源图插入页面 (不拼接单页 pdf, 也不重新渲染), 每页一张、按比例缩放至 A4。
输出: 硬件原理图_合集.pdf
"""
import os
import fitz  # PyMuPDF

OUT = os.path.dirname(os.path.abspath(__file__))
NAMES = ['1_主控最小系统', '2_电源与指示电路', '3_传感器接口电路', '4_通信与电机驱动接口']
DST = os.path.join(OUT, '硬件原理图_合集.pdf')

W, H = 842.0, 595.0                 # A4 横向 (pt): 297 x 210 mm
FONT, SIZE = 'china-s', 8


def main():
    doc = fitz.open()
    total = len(NAMES)
    for i, nm in enumerate(NAMES, 1):
        page = doc.new_page(width=W, height=H)
        page.insert_image(page.rect, filename=os.path.join(OUT, '硬件原理图_%s.png' % nm),
                          keep_proportion=True)
        txt = '第 %d 页 / 共 %d 页' % (i, total)
        tw = fitz.Font(FONT).text_length(txt, fontsize=SIZE)
        page.insert_text(((W - tw) / 2, H - 6), txt, fontname=FONT, fontsize=SIZE,
                         color=(0.4, 0.4, 0.4))
    doc.save(DST, deflate=True)
    doc.close()
    print('合并 ->', DST)


if __name__ == '__main__':
    main()
