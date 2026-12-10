# -*- coding: utf-8 -*-
"""按竞赛通知口径生成《项目支撑性材料》Word 草案。

通知原文：“相关支撑性材料包括但不限于调研报告、研究报告、试验数据、论文、
设计图纸、实物照片、实物影像资料等反映项目实践过程及成果的材料。”

生成：封皮 + 目录 + 七类材料（每类含说明、本册对应章节、原始文件）。
"""
import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, '工创', '行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋',
                   '支撑材料_草案（含实物照片）.docx')

NOTICE = ('根据《市教委关于举办 2026 年天津市大学生新工科实践创新大赛的通知》'
          '第八条“材料报送”，参赛项目“可酌情提交相关支撑性材料”，“相关支撑性材料'
          '包括但不限于调研报告、研究报告、试验数据、论文、设计图纸、实物照片、'
          '实物影像资料等反映项目实践过程及成果的材料”。本册即按上述七类整理，'
          '与《参赛项目报告》配套提交，用于向评审专家佐证项目实践过程的真实性与数据的可靠性。')

SECTIONS = [
    ('一、调研报告',
     '围绕 MEMS 陀螺仪噪声辨识与姿态估计，梳理 Allan 方差噪声建模、自适应滤波、'
     '深度学习补偿三条技术路线，给出研究缺口、器件选型与需求分析。',
     '第二章　调研报告',
     '调研报告-行稳致远.docx（42 页）；文献调研报告.docx',
     []),
    ('二、研究报告',
     '完整阐述项目背景与意义、技术路线、理论基础、系统总体设计及软硬件实现，'
     '并给出噪声系数到滤波参数的工程映射与理论验证。',
     '第一章　项目概况；第三章　研究报告',
     '参赛项目报告（附件 1）.docx；本科毕业论文.pdf',
     []),
    ('三、试验数据',
     '2 小时静态 Allan 标定数据（约 72 万帧）与 110 次实物实验的原始记录、'
     '统计结果及显著性检验。',
     '第四章　试验数据与实验结果',
     '静态实验_全时段_Allan.csv；回放_俯仰动态实验.csv；实验/实验数据/（含 110 次实验）',
     []),
    ('四、论文',
     '项目成果形成的学术论文与学位论文，含 Allan 方差噪声分析、'
     '自适应卡尔曼滤波与上界约束连续谱系等核心内容。',
     '第六章　论文与知识产权成果',
     '期刊论文_中文稿.docx；期刊论文_英文稿.pdf；本科毕业论文.pdf',
     []),
    ('五、设计图纸',
     '系统架构图、硬件接线图、通信帧结构与机械结构（壳体）设计图纸。',
     '第五章　设计图纸与实物资料（5.1–5.4）',
     '系统架构图；下位机接线示意图；机械结构与壳体图（DXF / PNG）',
     []),
    ('六、实物照片',
     '实物平台整机、实验环境与实验现场的记录照片。',
     '第五章　5.5　实物照片',
     '04_实物与实验素材/实物照片/（整机图、实验现场、实验过程关键帧串图）',
     [('整机图_横版16x9.jpg', 15, '实物平台整机'),
      ('实验环境_横版16x9.jpg', 15, '实验环境全景'),
      ('实验现场_行驶01.jpg', 9, '实验现场（行驶中）'),
      ('实验过程_关键帧串图.jpg', 15, '实验过程关键帧')]),
    ('七、实物影像资料',
     '实物平台运行与实验过程的现场录像。',
     '第五章　5.6　实物影像资料',
     '作品展示视频.mp4；实物影像/实物视频_兼容版H264.mp4',
     []),
]

PHOTO_DIR = os.path.join(ROOT, '工创', '行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋',
                         '04_实物与实验素材', '实物照片')


def set_font(run, name='宋体', size=12, bold=False):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run._element.rPr.rFonts.set(qn('w:eastAsia'), name)


def add_para(doc, text, name='宋体', size=12, bold=False, align=None,
             space_after=6, first_indent=None):
    p = doc.add_paragraph()
    if align is not None:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    if first_indent:
        p.paragraph_format.first_line_indent = Pt(first_indent)
    set_font(p.add_run(text), name, size, bold)
    return p


def build():
    doc = Document()
    # 页边距
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Pt(72)
        s.left_margin = s.right_margin = Pt(80)
    normal = doc.styles['Normal']
    normal.font.name = '宋体'
    normal.font.size = Pt(12)
    normal.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')

    # ── 封皮 ──
    for _ in range(3):
        add_para(doc, '', space_after=0)
    add_para(doc, '2026 年天津市大学生新工科实践创新大赛', '黑体', 16,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=24)
    add_para(doc, '行稳致远', '黑体', 30, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    add_para(doc, '——基于 MEMS 陀螺仪的移动机器人姿态控制', '黑体', 16,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=30)
    add_para(doc, '项 目 支 撑 性 材 料', '黑体', 22,
             align=WD_ALIGN_PARAGRAPH.CENTER, space_after=48)
    for line in ['高 校 名 称：天津中德应用技术大学',
                 '参 赛 组 别：高端装备与工业互联网组',
                 '项 目 负 责 人：邢栋',
                 '指 导 教 师：张培',
                 '填 报 日 期：2026 年 10 月']:
        add_para(doc, line, '宋体', 14, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)

    doc.add_page_break()

    # ── 目录 ──
    add_para(doc, '目　　录', '黑体', 18, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=18)
    add_para(doc, '编制说明', '宋体', 12, space_after=4)
    for title, *_ in SECTIONS:
        add_para(doc, title, '宋体', 12, space_after=4)

    doc.add_page_break()

    # ── 编制说明 ──
    add_para(doc, '编制说明', '黑体', 16, space_after=10)
    add_para(doc, NOTICE, '宋体', 12, first_indent=24, space_after=10)
    add_para(doc, '说明：本册按上述七类组织，每类给出内容简介、《项目支撑性材料汇编》'
                  '中的对应章节，以及原始文件路径，便于评审核查与复现。',
             '宋体', 12, first_indent=24)

    doc.add_page_break()

    # ── 七类材料 ──
    fig_no = 0
    for title, desc, chapter, files, images in SECTIONS:
        doc.add_page_break()
        add_para(doc, title, '黑体', 16, space_after=10)
        add_para(doc, desc, '宋体', 12, first_indent=24, space_after=8)
        add_para(doc, f'对应章节：{chapter}', '宋体', 12, space_after=6)
        add_para(doc, f'原始文件：{files}', '宋体', 12, space_after=12)

        for fname, width_cm, cap in images:
            fig_no += 1
            path = os.path.join(PHOTO_DIR, fname)
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(4)
            p.add_run().add_picture(path, width=Cm(width_cm))
            cp = doc.add_paragraph()
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp.paragraph_format.space_after = Pt(14)
            set_font(cp.add_run(f'图 {fig_no}　{cap}'), '宋体', 10.5)

    doc.save(OUT)
    print('已生成:', OUT)


if __name__ == '__main__':
    build()
