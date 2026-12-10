#!/usr/bin/env python3
"""Delete old tables 11-12, recreate matching existing 三线表 style."""
from docx import Document
from docx.oxml import OxmlElement
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.enum.table import WD_TABLE_ALIGNMENT
import re

DOC = r'C:\Users\xing2\Desktop\期刊论文.docx'
doc = Document(DOC)

# Delete last 2 tables (my additions)
n = len(doc.tables)
print(f"Tables before: {n}")
for _ in range(2):
    tbl = doc.tables[-1]
    tbl._tbl.getparent().remove(tbl._tbl)
print(f"Tables after: {len(doc.tables)}")

def find_re(doc, pattern, start=0):
    for i, p in enumerate(doc.paragraphs):
        if i >= start and re.search(pattern, p.text):
            return i, p
    return -1, None

def add_table_match_style(doc, after_idx, caption, data):
    """Add a 三线表 matching existing style: 宋体 7pt, top/bottom heavy, header-bottom thin."""
    ref = doc.paragraphs[after_idx]._element

    # --- Caption ---
    cap = OxmlElement('w:p')
    cp = OxmlElement('w:pPr')
    cs = OxmlElement('w:pStyle'); cs.set(qn('w:val'), 'Body Text')
    cp.append(cs); cap.append(cp)
    cr = OxmlElement('w:r')
    crPr = OxmlElement('w:rPr')
    crFonts = OxmlElement('w:rFonts')
    crFonts.set(qn('w:eastAsia'), '宋体')
    crFonts.set(qn('w:ascii'), 'Times New Roman')
    crPr.append(crFonts)
    crSz = OxmlElement('w:sz'); crSz.set(qn('w:val'), '20')  # 10pt
    crPr.append(crSz)
    cr.append(crPr)
    ct = OxmlElement('w:t')
    ct.text = caption; ct.set(qn('xml:space'), 'preserve')
    cr.append(ct); cap.append(cr)
    ref.addnext(cap)

    # --- Table ---
    n_rows, n_cols = len(data), len(data[0])
    tbl = doc.add_table(rows=n_rows, cols=n_cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    for i, row in enumerate(data):
        for j, txt in enumerate(row):
            cell = tbl.cell(i, j)
            # Clear default empty paragraph
            cell.paragraphs[0].clear()
            run = cell.paragraphs[0].add_run(str(txt))
            run.font.size = Pt(7)
            # Set east-Asia font
            rPr = run._element.get_or_add_rPr()
            rFonts = OxmlElement('w:rFonts')
            rFonts.set(qn('w:eastAsia'), '宋体')
            rFonts.set(qn('w:ascii'), 'Times New Roman')
            rFonts.set(qn('w:hAnsi'), 'Times New Roman')
            rPr.insert(0, rFonts)
            if i == 0:
                run.font.bold = True
            cell.paragraphs[0].alignment = 1  # center

    # --- Table borders: top(12) + bottom(12) ---
    tblPr = tbl._tbl.tblPr
    if tblPr is None:
        tblPr = OxmlElement('w:tblPr')
        tbl._tbl.insert(0, tblPr)
    for old_b in tblPr.findall(qn('w:tblBorders')):
        tblPr.remove(old_b)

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

    # --- Header row bottom border (sz=6 thin line) ---
    for j in range(n_cols):
        cell = tbl.cell(0, j)
        tcPr = cell._tc.get_or_add_tcPr()
        for old_tcb in tcPr.findall(qn('w:tcBorders')):
            tcPr.remove(old_tcb)
        tcB = OxmlElement('w:tcBorders')
        b_bot = OxmlElement('w:bottom')
        b_bot.set(qn('w:val'), 'single'); b_bot.set(qn('w:sz'), '6')
        b_bot.set(qn('w:space'), '0'); b_bot.set(qn('w:color'), '000000')
        tcB.append(b_bot)
        tcPr.append(tcB)

    # Move table after caption
    cap.addnext(tbl._tbl)

    # Blank line after table
    blank = OxmlElement('w:p')
    cap.addnext(blank)  # will be before table, fix:
    tbl._tbl.addnext(OxmlElement('w:p'))

    return tbl

# ---- Re-create Table 1 (after §4.6.1) ----
idx, _ = find_re(doc, r'4\.6\.1')
if idx >= 0:
    print(f"Table 1 at para {idx}")
    add_table_match_style(doc, idx,
        '表11  三颗MPU6050 Allan噪声系数与R/Q映射对比',
        [
            ['传感器', 'ARW / (°·√h⁻¹)', 'BI / (10⁻³ °·s⁻¹)', 'RRW / (°·s⁻¹·√h⁻¹)', 'R/Q'],
            ['U1', '0.151', '0.00', '0.060', '6.35'],
            ['U2', '0.128', '0.00', '0.060', '4.57'],
            ['U3', '0.122', '0.00', '0.060', '4.14'],
            ['CoV / %', '9.3', '—', '0.0', '19.0'],
        ])

idx2, _ = find_re(doc, r'4\.6\.2')
if idx2 >= 0:
    print(f"Table 2 at para {idx2}")
    add_table_match_style(doc, idx2,
        '表12  三传感器KF交叉验证RMSE（Pitch通道）',
        [
            ['测试数据', '自有R/Q RMSE / °', '跨传感器最差RMSE / °', '恶化率 / %', '经验R/Q=100恶化率 / %'],
            ['U1', '1.12', '1.06', '+2~7', '+26'],
            ['U2', '1.05', '1.11', '+2~6', '+33'],
            ['U3', '1.02', '1.10', '+2~8', '+35'],
        ])

doc.save(DOC)
print(f"Done. Tables: {len(doc.tables)}")
