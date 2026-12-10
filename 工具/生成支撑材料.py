# -*- coding: utf-8 -*-
"""生成《项目支撑性材料》——编号佐证材料集形态（非论文式汇编）。

形态：封皮 → 附件目录（Word TOC 域，F9 自动出页码+点线）→ 一~七份材料，
每份材料独立成篇，内含真表格（取自汇编备份）、真图、真数据与原始文件说明。

素材来源：
  表格  = 03_项目支撑性材料汇编_删材料说明前备份_*.docx
  图片  = 04_实物与实验素材/、调研报告图表重制/、01_作品文档/插图/
"""
import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, '工创', '行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋')
SRC = os.path.join(D, '03_项目支撑性材料汇编_删材料说明前备份_20261007_151409.docx')
OUT = os.path.join(D, '支撑材料_成品.docx')

SUB = os.path.join(D, '04_实物与实验素材')
SURVEY = os.path.join(D, '调研报告图表重制')
ILL = os.path.join(ROOT, '工创', '信息技术新工科竞赛_作品提交', '01_作品文档', '插图')

_src = Document(SRC)


def tbl(idx):
    """提取汇编备份中第 idx 张表的文本矩阵。"""
    t = _src.tables[idx]
    return [[c.text.strip() for c in row.cells] for row in t.rows]


def p(*parts):
    return os.path.join(*parts)


# ── 七份材料的内容编排 ──────────────────────────────────────────
MATERIALS = [
    dict(
        title='一、调研报告',
        intro='围绕 MEMS 陀螺仪噪声辨识与姿态估计，调研 Allan 方差噪声建模、'
              '自适应滤波、基于深度学习的补偿三条技术路线，梳理研究缺口，'
              '并完成器件选型与需求分析。调研报告的完整正文见随附文件。',
        tables=[],
        figs=[
            (p(SURVEY, '图9_文献主题分布.png'), 14, '文献主题分布'),
            (p(SURVEY, '表1_消费级与工业级惯性器件对比.png'), 15, '消费级与工业级惯性器件对比'),
            (p(SURVEY, '图1_中国MEMS_IMU市场规模.png'), 14, '中国 MEMS/IMU 市场规模'),
        ],
        files='调研报告-行稳致远.docx（42 页）；文献调研报告.docx',
    ),
    dict(
        title='二、研究报告',
        intro='完整阐述项目背景与意义、技术路线、理论基础与系统总体设计，'
              '给出下位机固件、上位机平台与算法模块的实现方案及硬件物料清单。',
        tables=[
            (5, '系统五层架构与技术方案'),
            (6, '下位机主要技术特征'),
            (7, '上位机平台三版本'),
            (9, '实验平台硬件配置'),
            (10, '整机物料清单与成本'),
        ],
        figs=[
            (p(ILL, '图2-1_系统总体架构.png'), 15, '系统总体架构'),
            (p(ILL, '图7-1_通信帧结构.png'), 15, '通信帧结构'),
        ],
        files='参赛项目报告（附件 1）.docx；本科毕业论文.pdf',
    ),
    dict(
        title='三、试验数据',
        intro='2 小时静态 Allan 标定（约 72 万帧）与合计 110 次实物实验的原始数据、'
              '统计结果与显著性检验。全部数据由团队在自建实物平台上采集，'
              '原始 CSV 与处理脚本一并归档，可复现。',
        tables=[
            (12, '实验矩阵（合计 110 次实物实验）'),
            (3, 'MPU6050 陀螺仪 Allan 方差噪声系数（2 h 静态，100 Hz，CRC 坏帧清洗后）'),
            (4, '卡尔曼滤波参数对比'),
            (8, '滤波方法对比矩阵'),
            (14, '上界约束连续谱系（四方同数据对比）'),
            (13, '90° 转弯实验结果（40 次测量，单位：度）'),
            (15, 'Pitch/Roll 通道 RMSE 对比（单位：度）'),
            (16, '磁力计九轴 KF 偏航验证结果'),
            (17, 'KF-PID 闭环仿真结果'),
            (18, '核心实验结果汇总'),
        ],
        figs=[
            (p(SURVEY, '图4_Z轴陀螺Allan偏差.png'), 15, 'Z 轴陀螺 Allan 偏差曲线'),
            (p(SURVEY, '图5_110次实物实验构成.png'), 14, '110 次实物实验构成'),
            (p(ILL, '图4-2_obsRMSE四方对比.png'), 15, '四种自适应方案观测 RMSE 对比'),
            (p(SURVEY, '图6_跨芯片RQ对比.png'), 14, '跨芯片 R/Q 对比'),
            (p(SURVEY, '图8_12种降噪方法RMSE.png'), 15, '12 种降噪方法 RMSE 对比'),
        ],
        files='静态实验_全时段_Allan.csv；回放_俯仰动态实验.csv；'
              '实验/实验数据/（含 110 次实物实验）',
    ),
    dict(
        title='四、论文',
        intro='项目成果形成的学术论文与学位论文，核心内容涵盖 Allan 方差噪声分析、'
              '噪声系数到 R/Q 的逐轴工程映射、有上界约束的自适应卡尔曼滤波，'
              '以及「上界约束连续谱系」的发现。',
        tables=[
            (23, '论文成果一览'),
            (24, '代码资产清单'),
        ],
        figs=[],
        files='期刊论文_中文稿.docx；期刊论文_英文稿.pdf；本科毕业论文.pdf',
    ),
    dict(
        title='五、设计图纸',
        intro='系统架构图、硬件接线图、通信帧结构与关键接口定义，'
              '以及机械结构（壳体）设计图纸。',
        tables=[
            (19, '关键接口定义'),
        ],
        figs=[
            (p(ILL, '图7-8_下位机电气接线图.png'), 15, '下位机电气接线图'),
            (p(ILL, '图7-2_接线示意图.png'), 15, '接线示意图'),
        ],
        files='系统架构图；下位机接线示意图；机械结构与壳体图（DXF / PNG）',
    ),
    dict(
        title='六、实物照片',
        intro='实物平台整机、实验环境与实验现场的记录照片。',
        tables=[
            (20, '实物照片清单'),
        ],
        figs=[
            (p(SUB, '实物照片', '整机图_横版16x9.jpg'), 15, '实物平台整机'),
            (p(SUB, '实物照片', '实验环境_横版16x9.jpg'), 15, '实验环境全景'),
            (p(SUB, '实物照片', '实验现场_行驶01.jpg'), 9, '实验现场（行驶中）'),
            (p(SUB, '实物照片', '实验过程_关键帧串图.jpg'), 15, '实验过程关键帧'),
        ],
        files='04_实物与实验素材/实物照片/',
    ),
    dict(
        title='七、实物影像资料',
        intro='实物平台运行与实验过程的现场录像，用于佐证实验的真实开展过程。',
        tables=[
            (21, '实物影像资料清单'),
        ],
        figs=[
            (p(SUB, '实物照片', '实验过程_关键帧串图.jpg'), 15, '实验过程关键帧（视频节选）'),
        ],
        files='作品展示视频.mp4；04_实物与实验素材/实物影像/实物视频_兼容版H264.mp4',
    ),
]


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


def add_h1(doc, text):
    par = doc.add_paragraph(style='Heading 1')
    par.paragraph_format.space_before = Pt(6)
    par.paragraph_format.space_after = Pt(14)
    set_font(par.add_run(text), '黑体', 16, bold=True, color=RGBColor(0, 0, 0))
    return par


def add_caption(doc, text):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_after = Pt(14)
    set_font(par.add_run(text), '宋体', 10.5)


def add_tbl(doc, caption, matrix, no):
    add_caption(doc, '表 %d　%s' % (no, caption))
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


def add_fig(doc, path, width_cm, caption, no):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_after = Pt(4)
    par.add_run().add_picture(path, width=Cm(width_cm))
    add_caption(doc, '图 %d　%s' % (no, caption))


def add_toc_field(doc):
    par = doc.add_paragraph()
    run = par.add_run()
    f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
    f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'separate')
    f3 = OxmlElement('w:fldChar'); f3.set(qn('w:fldCharType'), 'end')
    instr = OxmlElement('w:instrText'); instr.set(qn('xml:space'), 'preserve')
    instr.text = 'TOC \\o "1-1" \\h \\z \\u'
    t = OxmlElement('w:t'); t.text = '（请在 Word 中右键→更新域，或按 F9 生成目录与页码）'
    run._r.append(f1); run._r.append(instr); run._r.append(f2)
    run._r.append(t); run._r.append(f3)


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

    # ── 七份材料 ──
    tn = fn = 0
    for m in MATERIALS:
        doc.add_page_break()
        add_h1(doc, m['title'])
        add_para(doc, m['intro'], '宋体', 12, first_indent=24, space_after=10)
        for idx, cap in m['tables']:
            tn += 1
            add_tbl(doc, cap, tbl(idx), tn)
        for path, w, cap in m['figs']:
            fn += 1
            add_fig(doc, path, w, cap, fn)
        add_para(doc, '原始文件：' + m['files'], '宋体', 11, space_after=6)

    doc.save(OUT)
    print('已生成: %s' % OUT)
    print('表 %d 张，图 %d 张，材料 %d 份' % (tn, fn, len(MATERIALS)))


if __name__ == '__main__':
    build()
