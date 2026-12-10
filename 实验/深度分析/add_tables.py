#!/usr/bin/env python3
"""Add three-line tables to journal paper docx."""

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
from docx.enum.table import WD_TABLE_ALIGNMENT
import re

DOC = r'C:\Users\xing2\Desktop\期刊论文.docx'
doc = Document(DOC)

def find_re(doc, pattern, start=0):
    for i, p in enumerate(doc.paragraphs):
        if i >= start and re.search(pattern, p.text):
            return i, p
    return -1, None

def add_three_line_table(doc, after_para_idx, caption, data):
    """Add a three-line table after the specified paragraph."""
    ref = doc.paragraphs[after_para_idx]._element

    # Add caption
    cap = OxmlElement('w:p')
    cp = OxmlElement('w:pPr')
    cs = OxmlElement('w:pStyle'); cs.set(qn('w:val'), 'Body Text')
    cp.append(cs); cap.append(cp)
    cr = OxmlElement('w:r'); ct = OxmlElement('w:t')
    ct.text = caption; ct.set(qn('xml:space'), 'preserve')
    cr.append(ct); cap.append(cr)
    ref.addnext(cap)

    # Create table
    n_rows, n_cols = len(data), len(data[0])
    tbl = doc.add_table(rows=n_rows, cols=n_cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    for i, row in enumerate(data):
        for j, txt in enumerate(row):
            cell = tbl.cell(i, j)
            cell.text = str(txt)
            for p in cell.paragraphs:
                p.alignment = 1
                for run in p.runs:
                    run.font.size = Pt(8)
                    run.font.name = 'Times New Roman'
                    if i == 0:
                        run.font.bold = True

    # Three-line borders
    tblPr = tbl._tbl.tblPr
    if tblPr is None:
        tblPr = OxmlElement('w:tblPr')
        tbl._tbl.insert(0, tblPr)
    for bb in tblPr.findall(qn('w:tblBorders')):
        tblPr.remove(bb)

    borders = OxmlElement('w:tblBorders')
    for bn, sz in [('top', '12'), ('bottom', '12'), ('insideH', '4')]:
        b = OxmlElement(f'w:{bn}')
        b.set(qn('w:val'), 'single')
        b.set(qn('w:sz'), sz)
        b.set(qn('w:space'), '0')
        b.set(qn('w:color'), '000000')
        borders.append(b)
    for bn in ['left', 'right', 'insideV']:
        b = OxmlElement(f'w:{bn}')
        b.set(qn('w:val'), 'none')
        b.set(qn('w:sz'), '0')
        b.set(qn('w:space'), '0')
        b.set(qn('w:color'), 'auto')
        borders.append(b)
    tblPr.append(borders)

    # Move table after caption
    cap.addnext(tbl._tbl)

    # Add blank line after table
    blank = OxmlElement('w:p')
    bp = OxmlElement('w:pPr')
    bs = OxmlElement('w:pStyle'); bs.set(qn('w:val'), 'Body Text')
    bp.append(bs); blank.append(bp)
    tbl._tbl.addnext(blank)

    return tbl

print("=" * 50)
print("Adding three-line tables")

# Table 1: Three-unit Allan comparison (after section 4.6.1)
idx1, _ = find_re(doc, r'4\.6\.1')
if idx1 >= 0:
    print(f"Table 1: after para {idx1}")
    add_three_line_table(doc, idx1,
        '表11 三颗MPU6050 Allan噪声系数与R/Q映射对比',
        [
            ['传感器', 'ARW\n(°/√h)', 'BI\n(10⁻³ °/s)', 'RRW\n((°/s)/√h)', 'R/Q'],
            ['U1', '0.151', '0.00', '0.060', '6.35'],
            ['U2', '0.128', '0.00', '0.060', '4.57'],
            ['U3', '0.122', '0.00', '0.060', '4.14'],
            ['CoV (%)', '9.3', '—', '0.0', '19.0'],
        ])
    print("  OK")
else:
    print("  Section 4.6.1 not found!")

# Table 2: Cross-validation RMSE (after section 4.6.2)
idx2, _ = find_re(doc, r'4\.6\.2')
if idx2 >= 0:
    print(f"Table 2: after para {idx2}")
    add_three_line_table(doc, idx2,
        '表12 三传感器KF交叉验证RMSE（Pitch通道，单位：°）',
        [
            ['测试数据', '自有R/Q RMSE', '跨传感器最差RMSE', '恶化率', '经验R/Q=100恶化率'],
            ['U1', '1.12', '1.06', '+2–7%', '+26%'],
            ['U2', '1.05', '1.11', '+2–6%', '+33%'],
            ['U3', '1.02', '1.10', '+2–8%', '+35%'],
        ])
    print("  OK")
else:
    print("  Section 4.6.2 not found!")

doc.save(DOC)
print(f"\nSaved. Tables: {len(doc.tables)}")
