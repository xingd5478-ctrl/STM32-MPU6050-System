#!/usr/bin/env python3
"""Insert Table 11 and 12 matching EXACT existing style."""
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, Emu
from docx.enum.table import WD_TABLE_ALIGNMENT
import re

DOC = r'C:\Users\xing2\Desktop\期刊论文.docx'
doc = Document(DOC)

def make_run(para, text, font_ea='宋体', font_ascii='Times New Roman',
             size_pt=None, bold=False):
    """Add a run with proper font settings."""
    run = para.add_run(text)
    rPr = run._element.get_or_add_rPr()
    rFonts = OxmlElement('w:rFonts')
    rFonts.set(qn('w:eastAsia'), font_ea)
    rFonts.set(qn('w:ascii'), font_ascii)
    rFonts.set(qn('w:hAnsi'), font_ascii)
    rPr.insert(0, rFonts)
    if size_pt:
        sz = OxmlElement('w:sz')
        sz.set(qn('w:val'), str(int(size_pt * 2)))
        rPr.append(sz)
        szCs = OxmlElement('w:szCs')
        szCs.set(qn('w:val'), str(int(size_pt * 2)))
        rPr.append(szCs)
    if bold:
        b = OxmlElement('w:b')
        rPr.append(b)
    return run

def insert_three_line_table(doc, after_idx, caption_cn, caption_en, header_cn, header_en, data_rows):
    """
    Insert a 三线表 after paragraph `after_idx`.
    header_cn: list of Chinese header strings
    header_en: list of English header strings
    data_rows: list of lists of cell values
    """
    ref = doc.paragraphs[after_idx]._element
    n_cols = len(header_cn)

    # ---- Caption ----
    for cap_text, cap_font in [(caption_cn, '宋体'), (caption_en, 'Times New Roman')]:
        cap = OxmlElement('w:p')
        cp = OxmlElement('w:pPr')
        cs = OxmlElement('w:pStyle'); cs.set(qn('w:val'), 'Normal')
        cp.append(cs)
        # center
        jc = OxmlElement('w:jc'); jc.set(qn('w:val'), 'center')
        cp.append(jc)
        cap.append(cp)
        cr = OxmlElement('w:r')
        crPr = OxmlElement('w:rPr')
        crFonts = OxmlElement('w:rFonts')
        crFonts.set(qn('w:eastAsia'), cap_font)
        crFonts.set(qn('w:ascii'), 'Times New Roman')
        crFonts.set(qn('w:hAnsi'), 'Times New Roman')
        crPr.append(crFonts)
        crSz = OxmlElement('w:sz'); crSz.set(qn('w:val'), '18')  # 9pt
        crPr.append(crSz)
        cr.append(crPr)
        ct = OxmlElement('w:t')
        ct.text = cap_text; ct.set(qn('xml:space'), 'preserve')
        cr.append(ct); cap.append(cr)
        ref.addnext(cap)
        ref = cap

    # ---- Table ----
    n_rows = 2 + len(data_rows)  # 2 header rows + data
    tbl = doc.add_table(rows=n_rows, cols=n_cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Set table width
    tblPr = tbl._tbl.tblPr
    tblW = OxmlElement('w:tblW')
    tblW.set(qn('w:w'), '5000'); tblW.set(qn('w:type'), 'pct')
    tblPr.append(tblW)

    # Row 0: Chinese header (宋体 7pt bold, bottom border sz=6)
    for j, txt in enumerate(header_cn):
        cell = tbl.cell(0, j)
        cell.text = ''
        p = cell.paragraphs[0]
        p.alignment = 1  # center
        pf = p.paragraph_format
        pf.space_before = Pt(2)
        pf.space_after = Pt(2)
        pf.line_spacing = 1.1
        make_run(p, txt, font_ea='宋体', font_ascii='Times New Roman', size_pt=7, bold=True)
        # Bottom border
        tcPr = cell._tc.get_or_add_tcPr()
        tcB = OxmlElement('w:tcBorders')
        bb = OxmlElement('w:bottom')
        bb.set(qn('w:val'), 'single'); bb.set(qn('w:sz'), '6')
        bb.set(qn('w:space'), '0'); bb.set(qn('w:color'), '000000')
        tcB.append(bb); tcPr.append(tcB)

    # Row 1: English header (Times New Roman 7pt bold, bottom border sz=6)
    for j, txt in enumerate(header_en):
        cell = tbl.cell(1, j)
        cell.text = ''
        p = cell.paragraphs[0]
        p.alignment = 1
        pf = p.paragraph_format
        pf.space_before = Pt(2)
        pf.space_after = Pt(2)
        pf.line_spacing = 1.1
        make_run(p, txt, font_ea='宋体', font_ascii='Times New Roman', size_pt=7, bold=True)
        tcPr = cell._tc.get_or_add_tcPr()
        tcB = OxmlElement('w:tcBorders')
        bb = OxmlElement('w:bottom')
        bb.set(qn('w:val'), 'single'); bb.set(qn('w:sz'), '6')
        bb.set(qn('w:space'), '0'); bb.set(qn('w:color'), '000000')
        tcB.append(bb); tcPr.append(tcB)

    # Data rows
    for i, row_data in enumerate(data_rows):
        row_idx = i + 2
        for j, txt in enumerate(row_data):
            cell = tbl.cell(row_idx, j)
            cell.text = ''
            p = cell.paragraphs[0]
            p.alignment = 1
            pf = p.paragraph_format
            pf.space_before = Pt(2)
            pf.space_after = Pt(2)
            pf.line_spacing = 1.1
            # Numbers -> Times New Roman, Chinese -> 宋体
            is_number = txt.replace('.','').replace('+','').replace('~','').replace('%','').replace('—','').replace(' ','').isdigit() or txt in ['—']
            ea = '宋体'
            asc = 'Times New Roman' if is_number else '宋体'
            make_run(p, txt, font_ea=ea, font_ascii=asc, size_pt=None, bold=False)

    # Table borders: top sz=12, bottom sz=12
    tblB = OxmlElement('w:tblBorders')
    for bn, sz in [('top', '12'), ('bottom', '12')]:
        b = OxmlElement(f'w:{bn}')
        b.set(qn('w:val'), 'single'); b.set(qn('w:sz'), sz)
        b.set(qn('w:space'), '0'); b.set(qn('w:color'), '000000')
        tblB.append(b)
    for bn in ['left', 'right', 'insideH', 'insideV']:
        b = OxmlElement(f'w:{bn}')
        b.set(qn('w:val'), 'none'); b.set(qn('w:sz'), '0')
        b.set(qn('w:space'), '0'); b.set(qn('w:color'), 'auto')
        tblB.append(b)
    tblPr.append(tblB)

    # Move table after last caption
    ref.addnext(tbl._tbl)

    # Blank line after
    blank = OxmlElement('w:p')
    tbl._tbl.addnext(blank)

    return tbl

# ============================================================
# Find insertion points
# ============================================================
def find_re(doc, pattern, start=0):
    for i, p in enumerate(doc.paragraphs):
        if i >= start and re.search(pattern, p.text):
            return i, p
    return -1, None

# ---- Table 11: after §4.6.1 ----
idx1, _ = find_re(doc, r'4\.6\.1')
if idx1 >= 0:
    print(f"Table 11 at para {idx1}")
    insert_three_line_table(doc, idx1,
        '表11  三颗MPU6050 Allan方差噪声系数与R/Q映射对比',
        'Table 11  Allan variance noise coefficients and R/Q mapping of three MPU6050 units.',
        ['传感器', 'ARW / (°·√h⁻¹)', 'BI / (10⁻³ °·s⁻¹)', 'RRW / (°·s⁻¹·√h⁻¹)', 'R/Q'],
        ['Unit', 'ARW', 'BI', 'RRW', 'R/Q'],
        [
            ['U1', '0.151', '0.00', '0.060', '6.35'],
            ['U2', '0.128', '0.00', '0.060', '4.57'],
            ['U3', '0.122', '0.00', '0.060', '4.14'],
            ['CoV / %', '9.3', '—', '0.0', '19.0'],
        ])
    print("  OK")
else:
    print("  Section 4.6.1 not found!")

# ---- Table 12: after §4.6.2 ----
idx2, _ = find_re(doc, r'4\.6\.2')
if idx2 >= 0:
    print(f"Table 12 at para {idx2}")
    insert_three_line_table(doc, idx2,
        '表12  三传感器KF交叉验证RMSE（Pitch通道）',
        'Table 12  Cross-unit KF validation RMSE on Pitch channel.',
        ['传感器', '自有R/Q RMSE / °', '跨传感器最差RMSE / °', '恶化率 / %', '经验R/Q=100恶化率 / %'],
        ['Unit', 'Own R/Q RMSE', 'Cross-unit worst RMSE', 'Degradation', 'Empirical R/Q=100 deg.'],
        [
            ['U1', '1.12', '1.06', '+2~7', '+26'],
            ['U2', '1.05', '1.11', '+2~6', '+33'],
            ['U3', '1.02', '1.10', '+2~8', '+35'],
        ])
    print("  OK")
else:
    print("  Section 4.6.2 not found!")

doc.save(DOC)
print(f"\nSaved. Total tables: {len(doc.tables)}")
