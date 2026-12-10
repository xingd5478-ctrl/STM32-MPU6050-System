# -*- coding: utf-8 -*-
"""Give the pandoc-generated report a proper Chinese Word look."""
import docx
from docx.shared import Pt, Cm, RGBColor
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.enum.text import WD_LINE_SPACING

import sys
PATH = sys.argv[1] if len(sys.argv) > 1 else r'..\文献调研报告.docx'
d = docx.Document(PATH)

def set_fonts(style, ascii_f, ea_f, size=None, bold=None, color=None):
    style.font.name = ascii_f
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = rpr.makeelement(qn('w:rFonts'), {}); rpr.append(rf)
    rf.set(qn('w:ascii'), ascii_f); rf.set(qn('w:hAnsi'), ascii_f)
    rf.set(qn('w:eastAsia'), ea_f)
    if size is not None: style.font.size = size
    if bold is not None: style.font.bold = bold
    if color is not None: style.font.color.rgb = color

S = {s.name: s for s in d.styles}

# Normal / body
set_fonts(S['Normal'], 'Times New Roman', '宋体', Pt(12))
S['Normal'].paragraph_format.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
S['Normal'].paragraph_format.line_spacing = 1.5
S['Normal'].paragraph_format.space_after = Pt(4)

# Body text / compact / block quote
for name in ('Body Text', 'Compact', 'First Paragraph', 'Block Text'):
    if name in S:
        set_fonts(S[name], 'Times New Roman', '宋体', Pt(12))

# Headings
head_specs = {'Title': (Pt(20), '黑体'), 'Heading 1': (Pt(16), '黑体'),
              'Heading 2': (Pt(14), '黑体'), 'Heading 3': (Pt(12.5), '黑体'),
              'Heading 4': (Pt(12), '黑体')}
for h, (sz, ea) in head_specs.items():
    if h in S:
        set_fonts(S[h], 'Times New Roman', ea, sz, bold=True, color=RGBColor(0, 0, 0))
        S[h].paragraph_format.space_before = Pt(10)
        S[h].paragraph_format.space_after = Pt(6)

# code / verbatim
for name in ('Source Code', 'Verbatim Char'):
    if name in S:
        set_fonts(S[name], 'Consolas', 'Consolas', Pt(10))

# force eastAsia font on every run (covers pandoc's direct formatting)
for p in d.paragraphs:
    for r in p.runs:
        rpr = r._element.get_or_add_rPr()
        rf = rpr.find(qn('w:rFonts'))
        if rf is None:
            rf = rpr.makeelement(qn('w:rFonts'), {}); rpr.append(rf)
        if not rf.get(qn('w:eastAsia')):
            rf.set(qn('w:eastAsia'), '宋体')
for t in d.tables:
    for row in t.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.15
                for r in p.runs:
                    r.font.size = Pt(10.5)     # 五号, the usual table size
                    rpr = r._element.get_or_add_rPr()
                    rf = rpr.find(qn('w:rFonts'))
                    if rf is None:
                        rf = rpr.makeelement(qn('w:rFonts'), {}); rpr.append(rf)
                    if not rf.get(qn('w:eastAsia')):
                        rf.set(qn('w:eastAsia'), '宋体')

# tables: pandoc leaves them width-less, so Word squeezes columns and breaks
# short cells like "45 篇（60%）" mid-token. Span the text column and size
# columns to their content instead.
_TBL_ORDER = ['tblStyle','tblpPr','tblOverlap','bidiVisual','tblStyleRowBandSize',
 'tblStyleColBandSize','tblW','jc','tblCellSpacing','tblInd','tblBorders','shd',
 'tblLayout','tblCellMar','tblLook','tblCaption','tblDescription']

def _tbl_set(tblPr, tag, **attrs):
    el = tblPr.find(qn('w:'+tag))
    if el is None:
        el = OxmlElement('w:'+tag); i = _TBL_ORDER.index(tag)
        for child in list(tblPr):
            ct = child.tag.split('}')[-1]
            if ct in _TBL_ORDER and _TBL_ORDER.index(ct) > i:
                child.addprevious(el); break
        else:
            tblPr.append(el)
    for k, v in attrs.items():
        el.set(qn('w:'+k), v)

for _t in d.tables:
    _tbl_set(_t._tbl.tblPr, 'tblW', type='pct', w='5000')

sec_width = Cm(21.0) - Cm(3.0) - Cm(3.0)

def _disp(s):
    return sum(2 if ('⺀' <= ch <= '鿿' or '＀' <= ch <= '￯' or ch == '≥') else 1
               for ch in s)

for _t in d.tables:
    _rows = _t.rows
    if not _rows:
        continue
    _n = max(len(r.cells) for r in _rows)
    _w = [1] * _n
    for _r in _rows:
        for _j, _c in enumerate(_r.cells):
            if _j < _n:
                _w[_j] = max(_w[_j], max((_disp(p.text) for p in _c.paragraphs), default=0))
    _usable = int((sec_width) / 635)          # EMU -> twips
    _tot = sum(_w) or 1
    _cols = [max(int(_usable * _w[_j] / _tot), 900) for _j in range(_n)]
    _scale = _usable / sum(_cols)
    _cols = [int(c * _scale) for c in _cols]

    _tbl_set(_t._tbl.tblPr, 'tblLayout', type='fixed')
    _grid = _t._tbl.find(qn('w:tblGrid'))
    if _grid is None:
        _grid = OxmlElement('w:tblGrid'); _t._tbl.tblPr.addnext(_grid)
    for _gc in list(_grid):
        _grid.remove(_gc)
    for _c in _cols:
        _gc = OxmlElement('w:gridCol'); _gc.set(qn('w:w'), str(_c)); _grid.append(_gc)
    for _r in _rows:
        for _j, _cell in enumerate(_r.cells):
            if _j >= _n:
                continue
            _tcPr = _cell._tc.get_or_add_tcPr()
            _tcW = _tcPr.find(qn('w:tcW'))
            if _tcW is None:
                _tcW = OxmlElement('w:tcW'); _tcPr.insert(0, _tcW)
            _tcW.set(qn('w:type'), 'dxa'); _tcW.set(qn('w:w'), str(_cols[_j]))

# ---- CJK typography fix ----
# pandoc tags the East Asian language as en-US, so Word applied Western
# line-breaking to Chinese (only breaking at spaces). Force zh-CN + kinsoku.
ORDER = ['pStyle','keepNext','keepLines','pageBreakBefore','framePr','widowControl','numPr',
 'suppressLineNumbers','pBdr','shd','tabs','suppressAutoHyphens','kinsoku','wordWrap',
 'overflowPunct','topLinePunct','autoSpaceDE','autoSpaceDN','bidi','adjustRightInd','snapToGrid',
 'spacing','ind','contextualSpacing','mirrorIndents','suppressOverlap','jc','textDirection',
 'textAlignment','textboxTightWrap','outlineLvl','divId','cnfStyle','rPr','sectPr','pPrChange']

def set_flag(pPr, tag, val):
    el = pPr.find(qn('w:'+tag))
    if el is None:
        el = OxmlElement('w:'+tag)
        i = ORDER.index(tag)
        for child in list(pPr):
            ct = child.tag.split('}')[-1]
            if ct in ORDER and ORDER.index(ct) > i:
                child.addprevious(el); break
        else:
            pPr.append(el)
    el.set(qn('w:val'), val)

# docDefaults: mark East Asian language as Simplified Chinese
dd = d.styles.element.find(qn('w:docDefaults'))
lang = dd.find(qn('w:rPrDefault') + '/' + qn('w:rPr') + '/' + qn('w:lang'))
if lang is None:
    rpr = dd.find(qn('w:rPrDefault') + '/' + qn('w:rPr'))
    lang = OxmlElement('w:lang'); rpr.append(lang)
lang.set(qn('w:val'), 'en-US')
lang.set(qn('w:eastAsia'), 'zh-CN')

# pandoc's docDefaults point at theme fonts; when East Asian text resolves to
# the Latin theme font Word mis-measures CJK and breaks lines far too early
# (half-empty lines + lone punctuation). Pin the fonts explicitly.
_rpr = dd.find(qn('w:rPrDefault') + '/' + qn('w:rPr'))
_rf = _rpr.find(qn('w:rFonts'))
if _rf is None:
    _rf = OxmlElement('w:rFonts'); _rpr.insert(0, _rf)
for _a in ('w:asciiTheme', 'w:hAnsiTheme', 'w:cstheme', 'w:eastAsiaTheme'):
    if _rf.get(qn(_a)) is not None:
        del _rf.attrib[qn(_a)]
_rf.set(qn('w:ascii'), 'Times New Roman'); _rf.set(qn('w:hAnsi'), 'Times New Roman')
_rf.set(qn('w:cs'), 'Times New Roman');     _rf.set(qn('w:eastAsia'), '宋体')

# same flags at document level so tables / headings inherit them too
_pppd = dd.find(qn('w:pPrDefault'))
if _pppd is None:
    _pppd = OxmlElement('w:pPrDefault'); dd.append(_pppd)
_pp = _pppd.find(qn('w:pPr'))
if _pp is None:
    _pp = OxmlElement('w:pPr'); _pppd.append(_pp)
for _t, _v in (('kinsoku', '1'), ('wordWrap', '0'), ('overflowPunct', '1'),
               ('topLinePunct', '0'), ('autoSpaceDE', '1'), ('autoSpaceDN', '1')):
    set_flag(_pp, _t, _v)

# kinsoku / East Asian line-breaking on the Normal style
norm_pPr = S['Normal'].element.get_or_add_pPr()
set_flag(norm_pPr, 'kinsoku', '1')
set_flag(norm_pPr, 'wordWrap', '0')
set_flag(norm_pPr, 'overflowPunct', '1')
set_flag(norm_pPr, 'topLinePunct', '0')
set_flag(norm_pPr, 'autoSpaceDE', '1')
set_flag(norm_pPr, 'autoSpaceDN', '1')

# and directly on table-cell paragraphs (the Table style does not inherit Normal)
for _t in d.tables:
    for _row in _t.rows:
        for _cell in _row.cells:
            for _p in _cell.paragraphs:
                _pPr = _p._p.get_or_add_pPr()
                for _tg, _v in (('kinsoku', '1'), ('wordWrap', '0'), ('overflowPunct', '1'),
                                ('topLinePunct', '0'), ('autoSpaceDE', '1'), ('autoSpaceDN', '1')):
                    set_flag(_pPr, _tg, _v)

# left-align body text (Word's CJK justification breaks lines badly here)
from docx.enum.text import WD_ALIGN_PARAGRAPH
for name in ('Normal', 'Body Text', 'First Paragraph', 'Compact', 'Block Text'):
    if name in S:
        S[name].paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
for p in d.paragraphs:
    if p.style.name in ('Normal', 'Body Text', 'First Paragraph', 'Compact', 'Block Text'):
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT

# bibliography entries: hanging indent
import re
n_ref = 0
for p in d.paragraphs:
    if re.match(r'^\[\d+\]\s', p.text):
        pf = p.paragraph_format
        pf.left_indent = Cm(0.9)
        pf.first_line_indent = Cm(-0.9)
        pf.space_after = Pt(3)
        pf.line_spacing = 1.25
        n_ref += 1
print('reference paragraphs:', n_ref)

# page setup: A4 + 2.5cm margins
for sec in d.sections:
    sec.page_width = Cm(21.0); sec.page_height = Cm(29.7)
    sec.top_margin = Cm(2.54); sec.bottom_margin = Cm(2.54)
    sec.left_margin = Cm(3.0); sec.right_margin = Cm(3.0)

d.save(PATH)
print('styled', PATH, 'paragraphs', len(d.paragraphs), 'tables', len(d.tables))
