# -*- coding: utf-8 -*-
"""Prepend a cover page + auto-updating TOC to the styled report."""
import sys, io
import docx
from docx.shared import Pt, Cm
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.enum.text import WD_ALIGN_PARAGRAPH as AL

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
PATH = sys.argv[1]
d = docx.Document(PATH)
CENTER = AL.CENTER
body = d.element.body
first = body[0]                       # first real paragraph; keep as anchor

# Chinese convention: indent every body paragraph by 2 characters (24pt @ 12pt)
for _p in list(d.paragraphs):
    if _p.style.name in ('Normal', 'Body Text', 'First Paragraph', 'Compact'):
        _p.paragraph_format.first_line_indent = Pt(24)

# figures: scale to fit text width (14.5 cm) and cap height (9.5 cm)
MAXW, MAXH = Cm(14.5), Cm(9.5)
for _shp in d.inline_shapes:
    _w, _h = _shp.width, _shp.height
    _sc = min(MAXW / _w, MAXH / _h)
    _shp.width = int(_w * _sc)
    _shp.height = int(_h * _sc)
for _p in d.paragraphs:
    _is_img = _p._p.findall('.//' + qn('w:drawing'))
    if _is_img or _p.text.strip().startswith('图 '):
        _p.alignment = CENTER
        _p.paragraph_format.first_line_indent = Pt(0)
        if _p.text.strip().startswith('图 '):
            _p.paragraph_format.space_before = Pt(4)
            _p.paragraph_format.space_after = Pt(10)
            for _r in _p.runs:
                _r.font.size = Pt(10.5)


def para(text, size, ea='黑体', ascii_f='Times New Roman', bold=False,
         align=CENTER, before=0, after=0):
    p = d.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(before); pf.space_after = Pt(after)
    pf.line_spacing = 1.5
    r = p.add_run(text)
    r.font.size = Pt(size); r.font.bold = bold; r.font.name = ascii_f
    rPr = r._element.get_or_add_rPr()
    rf = rPr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts'); rPr.insert(0, rf)
    rf.set(qn('w:ascii'), ascii_f); rf.set(qn('w:hAnsi'), ascii_f)
    rf.set(qn('w:eastAsia'), ea)
    return p


def pagebreak():
    p = d.add_paragraph()
    br = OxmlElement('w:br'); br.set(qn('w:type'), 'page')
    p.add_run()._element.append(br)
    return p


def toc_field():
    p = d.add_paragraph()
    r1 = p.add_run()
    b = OxmlElement('w:fldChar'); b.set(qn('w:fldCharType'), 'begin'); r1._element.append(b)
    it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve')
    it.text = ' TOC \\o "1-3" \\h \\z \\u '; r1._element.append(it)
    s = OxmlElement('w:fldChar'); s.set(qn('w:fldCharType'), 'separate'); r1._element.append(s)
    r2 = p.add_run('（在 Word 中全选后按 F9 更新目录）')
    r2.font.size = Pt(10.5)
    r3 = p.add_run()
    e = OxmlElement('w:fldChar'); e.set(qn('w:fldCharType'), 'end'); r3._element.append(e)
    return p


# ---- cover ----
cover = [
    para('2026 天津市大学生新工科实践创新大赛', 16, before=60, after=10),
    para('调 研 报 告', 34, bold=True, before=60, after=10),
    para('——关于 MEMS 惯性传感器与移动机器人姿态控制', 15, before=10, after=0),
    para('产业现状及校企需求的调研报告', 15, before=0, after=0),
]
for line in ['项目名称：行稳致远——基于 MEMS 陀螺仪的移动机器人姿态控制',
             '参赛组别：高端装备与工业互联网组',
             '项目团队：行稳致远项目团队',
             '指导教师：张培（教授）',
             '所在学校：天津中德应用技术大学',
             '完成日期：2026 年 10 月']:
    cover.append(para(line, 13, ea='宋体', align=AL.LEFT, before=0, after=6))
cover.insert(4, para('', 12, before=180, after=0))       # vertical spacer

for p in cover:
    first.addprevious(p._p)
first.addprevious(pagebreak()._p)

# ---- TOC ----
toc = [para('目  录', 20, bold=True, before=0, after=20), toc_field()]
for p in toc:
    first.addprevious(p._p)
first.addprevious(pagebreak()._p)

# ---- page numbers in footer (skip cover) ----
for sec in d.sections:
    sec.different_first_page_header_footer = True
    fp = sec.footer.paragraphs[0]
    fp.alignment = CENTER
    r1 = fp.add_run()
    b = OxmlElement('w:fldChar'); b.set(qn('w:fldCharType'), 'begin'); r1._element.append(b)
    it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = ' PAGE '
    r1._element.append(it)
    e = OxmlElement('w:fldChar'); e.set(qn('w:fldCharType'), 'end'); r1._element.append(e)

uf = d.settings.element.find(qn('w:updateFields'))
if uf is None:
    uf = OxmlElement('w:updateFields'); d.settings.element.append(uf)
uf.set(qn('w:val'), 'true')

d.save(PATH)
print('cover+toc added ->', PATH, '| paragraphs:', len(d.paragraphs))
