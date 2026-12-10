#!/usr/bin/env python3
"""
Insert Table 11 & 12 matching EXACT original style:
- Table style: "Table" with tblLook firstRow=1
- Header: light blue fill #D9E2F3, 宋体, bottom border sz=6
- Data: Compact style, Times New Roman (num) / 宋体 (cn)
- Table borders: top sz=12, bottom sz=12, no verticals
- Spacing: before=40, after=40, line=264 (1.1x)
"""
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.enum.table import WD_TABLE_ALIGNMENT
import re

DOC = r'C:\Users\xing2\Desktop\期刊论文.docx'
doc = Document(DOC)

# ---- Helpers ----
def cell_run(cell, text, ea='宋体', asc='Times New Roman', bold=False):
    """Clear cell, add one run with proper fonts, Compact style, center."""
    # Clear
    for p in cell.paragraphs:
        for r in p.runs:
            r._element.getparent().remove(r._element)
    p = cell.paragraphs[0]
    # Compact paragraph style
    pPr = p._element.get_or_add_pPr()
    pStyle = OxmlElement('w:pStyle')
    pStyle.set(qn('w:val'), 'Compact')
    pPr.insert(0, pStyle)
    # Spacing
    spacing = OxmlElement('w:spacing')
    spacing.set(qn('w:before'), '40')
    spacing.set(qn('w:after'), '40')
    spacing.set(qn('w:line'), '264')
    spacing.set(qn('w:lineRule'), 'auto')
    pPr.append(spacing)
    # Center
    jc = OxmlElement('w:jc')
    jc.set(qn('w:val'), 'center')
    pPr.append(jc)
    # Run
    run = p.add_run(text)
    rPr = run._element.get_or_add_rPr()
    rFonts = OxmlElement('w:rFonts')
    rFonts.set(qn('w:eastAsia'), ea)
    rFonts.set(qn('w:ascii'), asc)
    rFonts.set(qn('w:hAnsi'), asc)
    rPr.insert(0, rFonts)
    if bold:
        b = OxmlElement('w:b'); rPr.append(b)
    return run

def set_header_fill(cell):
    """Set cell background to light blue D9E2F3."""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), 'D9E2F3')
    tcPr.append(shd)

def set_header_bottom_border(cell):
    """Set bottom border sz=6 on header cell."""
    tcPr = cell._tc.get_or_add_tcPr()
    tcB = OxmlElement('w:tcBorders')
    bb = OxmlElement('w:bottom')
    bb.set(qn('w:val'), 'single')
    bb.set(qn('w:sz'), '6')
    bb.set(qn('w:space'), '0')
    bb.set(qn('w:color'), '000000')
    tcB.append(bb)
    tcPr.append(tcB)

def insert_table(doc, after_idx, cap_cn, cap_en, header_cn, data_rows):
    ref = doc.paragraphs[after_idx]._element
    n_cols = len(header_cn)

    # ---- Captions (matching doc default, no special style needed) ----
    for cap_text in [cap_cn, cap_en]:
        cap = OxmlElement('w:p')
        cp = OxmlElement('w:pPr')
        cs = OxmlElement('w:pStyle'); cs.set(qn('w:val'), 'Normal')
        cp.append(cs)
        jc = OxmlElement('w:jc'); jc.set(qn('w:val'), 'center')
        cp.append(jc)
        cap.append(cp)
        cr = OxmlElement('w:r')
        crPr = OxmlElement('w:rPr')
        crFonts = OxmlElement('w:rFonts')
        crFonts.set(qn('w:eastAsia'), '宋体')
        crFonts.set(qn('w:ascii'), 'Times New Roman')
        crFonts.set(qn('w:hAnsi'), 'Times New Roman')
        crPr.append(crFonts)
        crSz = OxmlElement('w:sz'); crSz.set(qn('w:val'), '18')
        crPr.append(crSz)
        cr.append(crPr)
        ct = OxmlElement('w:t')
        ct.text = cap_text; ct.set(qn('xml:space'), 'preserve')
        cr.append(ct); cap.append(cr)
        ref.addnext(cap)
        ref = cap

    # ---- Table ----
    n_rows = len(data_rows) + 1  # 1 header row + data rows
    tbl = doc.add_table(rows=n_rows, cols=n_cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    # Table style + tblLook
    tblPr = tbl._tbl.tblPr
    tblStyle = OxmlElement('w:tblStyle')
    tblStyle.set(qn('w:val'), 'Table')
    tblPr.append(tblStyle)
    tblW = OxmlElement('w:tblW')
    tblW.set(qn('w:w'), '5000'); tblW.set(qn('w:type'), 'pct')
    tblPr.append(tblW)
    jcTbl = OxmlElement('w:jc')
    jcTbl.set(qn('w:val'), 'center')
    tblPr.append(jcTbl)
    tblLook = OxmlElement('w:tblLook')
    tblLook.set(qn('w:val'), '0020')
    tblLook.set(qn('w:firstRow'), '1')
    tblLook.set(qn('w:lastRow'), '0')
    tblLook.set(qn('w:firstColumn'), '0')
    tblLook.set(qn('w:lastColumn'), '0')
    tblLook.set(qn('w:noHBand'), '0')
    tblLook.set(qn('w:noVBand'), '0')
    tblPr.append(tblLook)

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

    # ---- Header row (row 0) ----
    for j, txt in enumerate(header_cn):
        cell = tbl.cell(0, j)
        cell_run(cell, txt, ea='宋体', asc='宋体', bold=True)
        set_header_fill(cell)
        set_header_bottom_border(cell)

    # ---- Data rows ----
    for i, row_data in enumerate(data_rows):
        for j, txt in enumerate(row_data):
            cell = tbl.cell(i + 1, j)
            is_num = txt.replace('.','').replace('+','').replace('~','').replace('%','').replace('—','').replace(' ','').isdigit() or txt == '—'
            asc = 'Times New Roman' if is_num else 'Times New Roman'
            ea = '宋体'
            cell_run(cell, txt, ea=ea, asc=asc, bold=False)

    # Move table after last caption
    ref.addnext(tbl._tbl)
    # Blank line after
    blank = OxmlElement('w:p')
    tbl._tbl.addnext(blank)

    return tbl

# ================================================================
def find_re(doc, pattern, start=0):
    for i, p in enumerate(doc.paragraphs):
        if i >= start and re.search(pattern, p.text):
            return i, p
    return -1, None

# Delete old Table 11/12 captions first (if any)
to_del = []
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if re.match(r'(表|Table)\s*1[12]\s', t):
        to_del.append(i)
        print(f'  Will delete: [{i}] {t[:60]}')
for idx in reversed(to_del):
    doc.paragraphs[idx]._element.getparent().remove(doc.paragraphs[idx]._element)
# Also delete last 2 tables if present
while len(doc.tables) > 11:
    tbl = doc.tables[-1]
    tbl._tbl.getparent().remove(tbl._tbl)
print(f'After cleanup: {len(doc.tables)} tables')

# ---- Insert ----
idx1, _ = find_re(doc, r'4\.6\.1')
idx2, _ = find_re(doc, r'4\.6\.2')
if idx1 >= 0:
    insert_table(doc, idx1,
        '表11  三颗MPU6050 Allan方差噪声系数与R/Q映射对比',
        'Table 11  Allan variance noise coefficients and R/Q mapping of three MPU6050 units.',
        ['传感器', 'ARW / (°·√h⁻¹)', 'BI / (10⁻³ °·s⁻¹)', 'RRW / (°·s⁻¹·√h⁻¹)', 'R/Q'],
        [
            ['U1', '0.151', '0.00', '0.060', '6.35'],
            ['U2', '0.128', '0.00', '0.060', '4.57'],
            ['U3', '0.122', '0.00', '0.060', '4.14'],
            ['CoV / %', '9.3', '—', '0.0', '19.0'],
        ])
    print("  Table 11: OK")
if idx2 >= 0:
    insert_table(doc, idx2,
        '表12  三传感器KF交叉验证RMSE（Pitch通道）',
        'Table 12  Cross-unit KF validation RMSE on Pitch channel.',
        ['传感器', '自有R/Q RMSE / °', '跨传感器最差RMSE / °', '恶化率 / %', '经验R/Q=100恶化率 / %'],
        [
            ['U1', '1.12', '1.06', '+2~7', '+26'],
            ['U2', '1.05', '1.11', '+2~6', '+33'],
            ['U3', '1.02', '1.10', '+2~8', '+35'],
        ])
    print("  Table 12: OK")

doc.save(DOC)
print(f"\nSaved. {len(doc.tables)} tables total.")
