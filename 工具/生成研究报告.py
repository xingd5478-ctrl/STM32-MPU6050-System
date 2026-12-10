# -*- coding: utf-8 -*-
"""生成《研究报告》独立文档（自带封皮与目录域）。

内容来自 研究报告正文.py 的 CONTENT 列表；表格取自汇编备份真表，
插图取自作品文档 插图/ 目录。
"""
import os
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from 研究报告正文 import CONTENT  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, '工创', '行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋')
SUB = os.path.join(ROOT, '工创', '信息技术新工科竞赛_作品提交', '01_作品文档')
SRC = os.path.join(D, '03_项目支撑性材料汇编_删材料说明前备份_20261007_151409.docx')
ILL = os.path.join(SUB, '插图')
OUT = os.path.join(D, '研究报告-行稳致远.docx')

_src = Document(SRC)


def tbl(idx):
    return [[c.text.strip() for c in row.cells] for row in _src.tables[idx].rows]


def set_font(run, name='宋体', size=12, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    run._element.rPr.rFonts.set(qn('w:eastAsia'), name)


def add_para(doc, text, name='宋体', size=12, bold=False, align=None,
             space_after=6, space_before=0, first_indent=None, line=1.5, color=None):
    par = doc.add_paragraph()
    if align is not None:
        par.alignment = align
    pf = par.paragraph_format
    pf.space_after = Pt(space_after)
    pf.space_before = Pt(space_before)
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = line
    if first_indent:
        pf.first_line_indent = Pt(first_indent)
    set_font(par.add_run(text), name, size, bold, color)
    return par


def add_heading(doc, text, level):
    style = 'Heading %d' % level
    par = doc.add_paragraph(style=style)
    spec = {1: (16, 18, 12), 2: (14, 16, 10), 3: (12, 12, 8)}[level]
    pf = par.paragraph_format
    pf.space_before = Pt(spec[1])
    pf.space_after = Pt(spec[2])
    pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
    pf.line_spacing = 1.4
    set_font(par.add_run(text), '黑体', spec[0], bold=True, color=RGBColor(0, 0, 0))
    return par


def add_caption(doc, text):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_after = Pt(10)
    par.paragraph_format.space_before = Pt(4)
    set_font(par.add_run(text), '宋体', 10.5)


def add_tbl(doc, caption, matrix):
    add_caption(doc, caption)
    rows, cols = len(matrix), len(matrix[0])
    t = doc.add_table(rows=rows, cols=cols)
    t.style = 'Table Grid'
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for i, row in enumerate(matrix):
        for j, val in enumerate(row):
            cell = t.cell(i, j)
            cell.text = ''
            par = cell.paragraphs[0]
            par.paragraph_format.space_after = Pt(0)
            par.alignment = WD_ALIGN_PARAGRAPH.CENTER
            set_font(par.add_run(val), '宋体', 9, bold=(i == 0))
    doc.add_paragraph().paragraph_format.space_after = Pt(6)


def add_fig(doc, path, width_cm, caption):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_after = Pt(4)
    par.add_run().add_picture(path, width=Cm(width_cm))
    add_caption(doc, caption)


def add_toc_field(doc):
    par = doc.add_paragraph()
    run = par.add_run()
    f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
    f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'separate')
    f3 = OxmlElement('w:fldChar'); f3.set(qn('w:fldCharType'), 'end')
    instr = OxmlElement('w:instrText'); instr.set(qn('xml:space'), 'preserve')
    instr.text = 'TOC \\o "1-2" \\h \\z \\u'
    t = OxmlElement('w:t')
    t.text = '（请在 Word 中右键→更新域，或按 F9 生成目录与页码）'
    run._r.append(f1); run._r.append(instr); run._r.append(f2)
    run._r.append(t); run._r.append(f3)


def add_page_footer(section):
    section.footer.is_linked_to_previous = False
    par = section.footer.paragraphs[0]
    par.text = ''
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = par.add_run()
    f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText'); instr.set(qn('xml:space'), 'preserve')
    instr.text = ' PAGE '
    f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'end')
    run._r.append(f1); run._r.append(instr); run._r.append(f2)
    set_font(run, '宋体', 10.5)


def build():
    doc = Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Pt(72)
        s.left_margin = s.right_margin = Pt(80)

    normal = doc.styles['Normal']
    normal.font.name = '宋体'
    normal.font.size = Pt(12)
    normal.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

    # ── 封皮 ──
    for _ in range(3):
        add_para(doc, '', space_after=0, line=1.0)
    add_para(doc, '2026 年天津市大学生新工科实践创新大赛', '黑体', 15,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=22, line=1.0)
    add_para(doc, '行稳致远', '黑体', 32, align=WD_ALIGN_PARAGRAPH.CENTER,
             space_after=6, line=1.0)
    add_para(doc, '——基于 MEMS 陀螺仪的移动机器人姿态控制', '黑体', 15,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=40, line=1.0)
    add_para(doc, '研 究 报 告', '黑体', 24, align=WD_ALIGN_PARAGRAPH.CENTER,
             space_after=48, line=1.0)
    for line in ['高 校 名 称：天津中德应用技术大学',
                 '参 赛 组 别：高端装备与工业互联网组',
                 '项 目 负 责 人：邢栋',
                 '指 导 教 师：张培',
                 '填 报 日 期：2026 年 10 月']:
        add_para(doc, line, '宋体', 14, align=WD_ALIGN_PARAGRAPH.CENTER,
                 space_after=10, line=1.0)

    doc.add_page_break()

    # ── 目录 ──
    add_para(doc, '目 录', '黑体', 18, align=WD_ALIGN_PARAGRAPH.CENTER,
             space_after=16, line=1.0)
    add_toc_field(doc)
    doc.add_page_break()

    # ── 正文 ──
    n_tbl = n_fig = 0
    for block in CONTENT:
        kind = block[0]
        if kind in ('h1', 'h2', 'h3'):
            add_heading(doc, block[1], int(kind[1]))
        elif kind == 'p':
            add_para(doc, block[1], '宋体', 12, first_indent=24,
                     align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        elif kind == 'pn':
            add_para(doc, block[1], '宋体', 12, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        elif kind == 'tbl':
            idx, cap = block[1]
            add_tbl(doc, cap, tbl(idx))
            n_tbl += 1
        elif kind == 'fig':
            rel, w, cap = block[1]
            add_fig(doc, os.path.join(ILL, rel), w, cap)
            n_fig += 1

    for s in doc.sections:
        add_page_footer(s)

    doc.save(OUT)
    chars = sum(len(b[1]) for b in CONTENT if b[0] in ('p', 'pn'))
    chars += sum(len(b[1][1]) for b in CONTENT if b[0] == 'tbl')
    print('已生成: %s' % OUT)
    print('正文块 %d（表 %d、图 %d），正文用字约 %d 字' % (len(CONTENT), n_tbl, n_fig, chars))


if __name__ == '__main__':
    build()
