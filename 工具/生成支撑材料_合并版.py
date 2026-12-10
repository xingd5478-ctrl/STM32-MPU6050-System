# -*- coding: utf-8 -*-
"""生成《项目支撑性材料》——完整文档合并版（佐证材料集形态）。

思路：把每份材料各自准备成「完整文档」，再合并进同一篇、统一连续页码。
  封皮 → 附件目录（TOC 域）→ 七份材料（每份独立起页）
  · 一、项目调研报告 = 完整 docx 合并（调研报告-行稳致远(1).docx，4.26 万字）
  · 二、项目研究报告 = 完整 docx 合并（研究报告-行稳致远.docx，自撰加长版，自带封皮与目录）
  · 三、试验数据与分析 = 汇编备份真表格 + 真图（无独立文档）
  · 四、期刊论文全文 = 完整 docx 合并（期刊论文 final 双栏版）
  · 五、系统设计图纸 / 六、实物平台照片 / 七、实物影像资料 = 真表格 + 真图

页码：全篇页脚统一 PAGE 域，连续编号。
附件目录：TOC 域按自定义样式 MaterialTitle 取条目，Word 中 F9 生成页码。
"""
import os
import re
from copy import deepcopy

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from docxcompose.composer import Composer

# docxcompose 2.2.0 的 ImageWrapper 缺 python-docx 1.2.0 所需的 scaled_dimensions，
# 导致合并过带图文档后 master 再 add_picture 会报 AttributeError。此处补齐接口。
from docx.image.image import Image as _Image
from docxcompose.image import ImageWrapper as _ImageWrapper

if not hasattr(_ImageWrapper, 'scaled_dimensions'):
    _ImageWrapper.scaled_dimensions = (
        lambda self, width=None, height=None:
        _Image.from_blob(self.blob).scaled_dimensions(width, height))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, '工创', '行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋')
SUB = os.path.join(ROOT, '工创', '信息技术新工科竞赛_作品提交', '01_作品文档')

SRC = os.path.join(D, '03_项目支撑性材料汇编_删材料说明前备份_20261007_151409.docx')
SURVEY_DOC = os.path.join(D, '调研报告-行稳致远(1).docx')
REPORT_DOC = os.path.join(D, '研究报告-行稳致远.docx')
PAPER_DOC = os.path.join(ROOT, '论文', '期刊论文', 'final',
                         'MEMS 陀螺仪 Allan 方差噪声建模与自适应滤波性能边界.docx')
OUT = os.path.join(D, '支撑材料_完整版.docx')

SUB_DIR = os.path.join(D, '04_实物与实验素材')
SURVEY_FIG = os.path.join(D, '调研报告图表重制')
ILL = os.path.join(SUB, '插图')

_src = Document(SRC)


def tbl(idx):
    t = _src.tables[idx]
    return [[c.text.strip() for c in row.cells] for row in t.rows]


def p(*parts):
    return os.path.join(*parts)


def set_font(run, name='宋体', size=12, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    run._element.rPr.rFonts.set(qn('w:eastAsia'), name)


def add_para(doc, text, name='宋体', size=12, bold=False, align=None,
             space_after=6, first_indent=None, color=None):
    par = doc.add_paragraph()
    if align is not None:
        par.alignment = align
    par.paragraph_format.space_after = Pt(space_after)
    if first_indent:
        par.paragraph_format.first_line_indent = Pt(first_indent)
    set_font(par.add_run(text), name, size, bold, color)
    return par


def add_caption(doc, text):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_after = Pt(10)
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
            set_font(par.add_run(val), '宋体', 9, bold=(i == 0))
    doc.add_paragraph().paragraph_format.space_after = Pt(6)


def add_fig(doc, path, width_cm, caption):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_after = Pt(4)
    par.add_run().add_picture(path, width=Cm(width_cm))
    add_caption(doc, caption)


def add_material_title(doc, text):
    doc.add_page_break()
    par = doc.add_paragraph(style='MaterialTitle')
    par.paragraph_format.space_before = Pt(0)
    par.paragraph_format.space_after = Pt(14)
    set_font(par.add_run(text), '黑体', 16, bold=True, color=RGBColor(0, 0, 0))
    return par


def place_bookmark(doc, start_text, end_text, name, bid):
    """在全部合并完成后，按段落文字定位并放置一个跨包裹式书签。

    必须在所有 composer.append 之后调用：docxcompose 的 renumber_bookmarks()
    会把 bookmarkStart / bookmarkEnd 的 id 各自独立顺序重排，跨包裹式书签
    （start 与 end 之间还夹着别的书签）会被错配，故不能边合并边插。
    """
    kids = list(doc.element.body)

    def text_of(ch):
        return ''.join(n.text or '' for n in ch.iter(qn('w:t'))).strip()

    i0 = i1 = None
    for i, ch in enumerate(kids):
        if not ch.tag.endswith('}p'):
            continue
        t = text_of(ch)
        if t == start_text and i0 is None:
            i0 = i
        elif t == end_text and i0 is not None:
            i1 = i
            break
    if i0 is None or i1 is None:
        return False
    s = OxmlElement('w:bookmarkStart')
    s.set(qn('w:id'), str(bid))
    s.set(qn('w:name'), name)
    e = OxmlElement('w:bookmarkEnd')
    e.set(qn('w:id'), str(bid))
    kids[i0].addnext(s)
    kids[i1].addprevious(e)
    return True


def scope_tocs(doc, bookmarks):
    """把合并进来的每份材料自有目录域限制到对应书签范围，避免互相吸走标题。

    文档顺序中出现的第 n 个 `\\o "1-2"` 目录域，对应 bookmarks 列表第 n 项。
    """
    tocs = [it for it in doc.element.body.iter(qn('w:instrText'))
            if it.text and 'TOC' in it.text and '\\o "1-2"' in it.text]
    for it, bm in zip(tocs, bookmarks):
        it.text = ' TOC \\b %s \\t "MatH2,1,MatH3,2" \\h \\z ' % bm
    return len(tocs)


def _put_outline(pPr, level):
    """在 pPr 中写入大纲级别（按 schema 次序插到 rPr/sectPr 之前）。"""
    ol = pPr.find(qn('w:outlineLvl'))
    if ol is None:
        ol = OxmlElement('w:outlineLvl')
        ref = None
        for tag in ('w:divId', 'w:cnfStyle', 'w:rPr', 'w:sectPr', 'w:pPrChange'):
            ref = pPr.find(qn(tag))
            if ref is not None:
                break
        if ref is not None:
            ref.addprevious(ol)
        else:
            pPr.append(ol)
    ol.set(qn('w:val'), str(level))


def _set_outline(p, level):
    _put_outline(p._p.get_or_add_pPr(), level)


def _pstyle(p):
    """返回 (样式 id, 直接大纲级别)，都没有则为 (None, None)。"""
    pPr = p._p.find(qn('w:pPr'))
    sid = direct = None
    if pPr is not None:
        ps = pPr.find(qn('w:pStyle'))
        if ps is not None:
            sid = ps.get(qn('w:val'))
        e = pPr.find(qn('w:outlineLvl'))
        if e is not None:
            direct = int(e.get(qn('w:val')))
    return sid, direct


def apply_navigation(doc):
    """把 7 份材料标题建成导航第 1 级，其余各级标题整体下沉一级。

    内置标题样式（name 为 “heading N”）会被 Word 保存时强制恢复标准大纲级别，
    故先把 HeadingN 改名为非内置样名 MatH{N+1} 并下沉一级，引用段落一并改指；
    只有这样大纲级别才能在 Word 往返后留存（材料标题用自定义样式同理）。
    期刊论文（材料四）内部标题未挂样式，按字号 12 pt 认一级、加粗且形如
    “2.1 …” 认二级，就地赋级；不改视觉、不动排版。
    """
    _put_outline(doc.styles['MaterialTitle'].element.get_or_add_pPr(), 0)

    remap = {}
    for n in range(1, 9):
        old, new = 'Heading%d' % n, 'MatH%d' % (n + 1)
        for s in doc.styles:
            if s.style_id == old:
                el = s.element
                el.set(qn('w:styleId'), new)
                el.find(qn('w:name')).set(qn('w:val'), new)
                _put_outline(el.get_or_add_pPr(), n)
                remap[old] = new
                break

    # 其余样式对旧样名的引用（link/basedOn/next）一并改指，避免悬空
    for s in doc.styles:
        for tag in ('w:link', 'w:basedOn', 'w:next'):
            e = s.element.find(qn(tag))
            if e is not None and e.get(qn('w:val')) in remap:
                e.set(qn('w:val'), remap[e.get(qn('w:val'))])

    renamed = 0
    for p in doc.element.body.iter(qn('w:p')):
        pPr = p.find(qn('w:pPr'))
        if pPr is None:
            continue
        ps = pPr.find(qn('w:pStyle'))
        if ps is not None and ps.get(qn('w:val')) in remap:
            ps.set(qn('w:val'), remap[ps.get(qn('w:val'))])
            renamed += 1

    paras = doc.paragraphs
    mt_at = [i for i, p in enumerate(paras) if _pstyle(p)[0] == 'MaterialTitle']

    paper = 0
    if len(mt_at) == 7:
        lo, hi = mt_at[3], mt_at[4]
        for p in paras[lo + 1:hi]:
            t = p.text.strip()
            if not t or t.startswith(('表', '图')):
                continue
            runs = [r for r in p.runs if r.text.strip()]
            if not runs:
                continue
            sz = runs[0].font.size.pt if runs[0].font.size else None
            allb = all(bool(r.bold) for r in runs)
            if sz == 12.0 and len(t) <= 30 and '。' not in t:
                _set_outline(p, 1)
                paper += 1
            elif (allb and re.match(r'^\d+\.\d+[^、]', t)
                  and len(t) <= 42 and '。' not in t):
                _set_outline(p, 2)
                paper += 1
    return renamed, paper


def add_toc_field(doc):
    par = doc.add_paragraph()
    run = par.add_run()
    f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
    f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'separate')
    f3 = OxmlElement('w:fldChar'); f3.set(qn('w:fldCharType'), 'end')
    instr = OxmlElement('w:instrText'); instr.set(qn('xml:space'), 'preserve')
    instr.text = 'TOC \\t "MaterialTitle,1" \\h \\z'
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


def promote_final_section(doc):
    """把文档正文级 sectPr 下沉复制到最后一个段落的 pPr 中。

    docxcompose 合并时会跳过被并入文档的正文级 sectPr，导致其末节页面设置
    （例如论文的双栏排版）丢失。把 sectPr 复制进末段 pPr 后，它会随该段落
    一并被并入，末节属性得以保留。
    """
    body = doc.element.body
    sect = body.find(qn('w:sectPr'))
    if sect is None:
        return False
    last_p = None
    for ch in body:
        if ch.tag == qn('w:p'):
            last_p = ch
    if last_p is None:
        return False
    last_p.get_or_add_pPr().append(deepcopy(sect))
    return True


def build():
    doc = Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Pt(72)
        s.left_margin = s.right_margin = Pt(80)

    normal = doc.styles['Normal']
    normal.font.name = '宋体'
    normal.font.size = Pt(12)
    normal.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

    mt = doc.styles.add_style('MaterialTitle', WD_STYLE_TYPE.PARAGRAPH)
    mt.base_style = doc.styles['Normal']
    mt.font.name = '黑体'
    mt.font.size = Pt(16)
    mt.font.bold = True
    mt.element.rPr.rFonts.set(qn('w:eastAsia'), '黑体')

    # ── 封皮 ──
    for _ in range(4):
        add_para(doc, '', space_after=0)
    add_para(doc, '2026 年天津市大学生新工科实践创新大赛', '黑体', 16,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=24)
    add_para(doc, '行稳致远', '黑体', 30, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    add_para(doc, '——基于 MEMS 陀螺仪的移动机器人姿态控制', '黑体', 16,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=36)
    add_para(doc, '项 目 支 撑 性 材 料', '黑体', 22,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=54)
    for line in ['高 校 名 称：天津中德应用技术大学',
                 '参 赛 组 别：高端装备与工业互联网组',
                 '项 目 负 责 人：邢栋',
                 '指 导 教 师：张培',
                 '填 报 日 期：2026 年 10 月']:
        add_para(doc, line, '宋体', 14, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)

    doc.add_page_break()

    # ── 附件目录 ──
    add_para(doc, '附 件 目 录', '黑体', 18, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18)
    add_toc_field(doc)

    composer = Composer(doc)

    # ── 一、调研报告（完整文档）──
    add_material_title(doc, '一、项目调研报告')
    composer.append(Document(SURVEY_DOC))

    # ── 二、研究报告（完整文档，自撰加长版）──
    add_material_title(doc, '二、项目研究报告')
    composer.append(Document(REPORT_DOC))

    # ── 三、试验数据（真表格 + 真图）──
    add_material_title(doc, '三、试验数据与分析')
    add_para(doc, '2 小时静态 Allan 标定（约 72 万帧）与合计 110 次实物实验的原始数据、'
                  '统计结果与显著性检验，全部由团队在自建实物平台上采集，原始 CSV 与'
                  '处理脚本一并归档，可复现。', '宋体', 12, first_indent=24, space_after=10)
    for k, (idx, cap) in enumerate([
            (12, '实验矩阵（合计 110 次实物实验）'),
            (3, 'MPU6050 陀螺仪 Allan 方差噪声系数（2 h 静态，100 Hz，CRC 坏帧清洗后）'),
            (4, '卡尔曼滤波参数对比'),
            (8, '滤波方法对比矩阵'),
            (14, '上界约束连续谱系（四方同数据对比）'),
            (13, '90° 转弯实验结果（40 次测量，单位：度）'),
            (15, 'Pitch/Roll 通道 RMSE 对比（单位：度）'),
            (16, '磁力计九轴 KF 偏航验证结果'),
            (17, 'KF-PID 闭环仿真结果'),
            (18, '核心实验结果汇总')], 1):
        add_tbl(doc, '表 3-%d　%s' % (k, cap), tbl(idx))
    for k, (path, w, cap) in enumerate([
            (p(SURVEY_FIG, '图4_Z轴陀螺Allan偏差.png'), 15, 'Z 轴陀螺 Allan 偏差曲线'),
            (p(SURVEY_FIG, '图5_110次实物实验构成.png'), 14, '110 次实物实验构成'),
            (p(ILL, '图4-2_obsRMSE四方对比.png'), 15, '四种自适应方案观测 RMSE 对比'),
            (p(SURVEY_FIG, '图6_跨芯片RQ对比.png'), 14, '跨芯片 R/Q 对比'),
            (p(SURVEY_FIG, '图8_12种降噪方法RMSE.png'), 15, '12 种降噪方法 RMSE 对比')], 1):
        add_fig(doc, path, w, '图 3-%d　%s' % (k, cap))
    add_para(doc, '原始文件：静态实验_全时段_Allan.csv；回放_俯仰动态实验.csv；'
                  '实验/实验数据/（含 110 次实物实验）', '宋体', 11, space_after=6)

    # ── 四、论文（完整文档，双栏排版）──
    add_material_title(doc, '四、期刊论文全文')
    paper = Document(PAPER_DOC)
    promote_final_section(paper)
    composer.append(paper)

    # ── 五、设计图纸 ──
    add_material_title(doc, '五、系统设计图纸')
    add_para(doc, '系统架构图、硬件接线图、通信帧结构与关键接口定义，'
                  '以及机械结构（壳体）设计图纸。', '宋体', 12, first_indent=24, space_after=10)
    add_tbl(doc, '表 5-1　关键接口定义', tbl(19))
    add_fig(doc, p(ILL, '图7-8_下位机电气接线图.png'), 15, '图 5-1　下位机电气接线图')
    add_fig(doc, p(ILL, '图7-2_接线示意图.png'), 15, '图 5-2　接线示意图')

    # ── 六、实物照片 ──
    add_material_title(doc, '六、实物平台照片')
    add_para(doc, '实物平台整机、实验环境与实验现场的记录照片。', '宋体', 12,
             first_indent=24, space_after=10)
    add_tbl(doc, '表 6-1　实物照片清单', tbl(20))
    add_fig(doc, p(SUB_DIR, '实物照片', '整机图_横版16x9.jpg'), 15, '图 6-1　实物平台整机')
    add_fig(doc, p(SUB_DIR, '实物照片', '实验环境_横版16x9.jpg'), 15, '图 6-2　实验环境全景')
    add_fig(doc, p(SUB_DIR, '实物照片', '实验现场_行驶01.jpg'), 9, '图 6-3　实验现场（行驶中）')
    add_fig(doc, p(SUB_DIR, '实物照片', '实验过程_关键帧串图.jpg'), 15, '图 6-4　实验过程关键帧')

    # ── 七、实物影像资料 ──
    add_material_title(doc, '七、实物影像资料')
    add_para(doc, '实物平台运行与实验过程的现场录像（视频文件随件提交，'
                  '此处列出影像清单与关键帧节选）。', '宋体', 12, first_indent=24, space_after=10)
    add_tbl(doc, '表 7-1　实物影像资料清单', tbl(21))
    add_fig(doc, p(SUB_DIR, '实物照片', '实验过程_关键帧串图.jpg'), 15,
            '图 7-1　实验过程关键帧（视频节选）')

    # ── 统一页脚页码 ──
    for s in doc.sections:
        add_page_footer(s)

    placed1 = place_bookmark(doc, '一、项目调研报告', '二、项目研究报告', 'MatSurvey', 9001)
    placed2 = place_bookmark(doc, '二、项目研究报告', '三、试验数据与分析', 'MatReport', 9002)
    scoped = scope_tocs(doc, ['MatSurvey', 'MatReport'])
    demoted, paper = apply_navigation(doc)
    doc.save(OUT)
    print('已生成: %s（书签=%s/%s，自有目录域重新限定 %d 处，标题下沉 %d，论文标题赋级 %d）'
          % (OUT, placed1, placed2, scoped, demoted, paper))


if __name__ == '__main__':
    build()
