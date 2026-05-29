#!/usr/bin/env python3
"""生成答辩PPT — 18页，学术风格深蓝配色"""
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
import os

# === 配色 ===
BLUE_DARK  = RGBColor(0x1B, 0x2A, 0x4A)
BLUE_MID   = RGBColor(0x2C, 0x5F, 0x8A)
BLUE_LIGHT = RGBColor(0x3A, 0x7C, 0xBF)
WHITE      = RGBColor(0xFF, 0xFF, 0xFF)
GRAY_LIGHT = RGBColor(0xF0, 0xF2, 0xF5)
GRAY_TEXT  = RGBColor(0x66, 0x66, 0x66)
ORANGE     = RGBColor(0xE7, 0x4C, 0x3C)
GREEN      = RGBColor(0x27, 0xAE, 0x60)
BLACK      = RGBColor(0x33, 0x33, 0x33)

W = Inches(13.333)  # 16:9
H = Inches(7.5)

prs = Presentation()
prs.slide_width = W
prs.slide_height = H
BLANK_LAYOUT = prs.slide_layouts[6]  # blank


def add_bg(slide, color=BLUE_DARK):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_textbox(slide, left, top, width, height, text, font_size=18,
                color=BLACK, bold=False, alignment=PP_ALIGN.LEFT, font_name='Microsoft YaHei'):
    txBox = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = txBox.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = text
    p.font.size = Pt(font_size)
    p.font.color.rgb = color
    p.font.bold = bold
    p.font.name = font_name
    p.alignment = alignment
    return tf


def add_title_bar(slide, title_text, subtitle_text=None):
    """深蓝标题栏"""
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), W, Inches(1.2))
    shape.fill.solid()
    shape.fill.fore_color.rgb = BLUE_DARK
    shape.line.fill.background()

    add_textbox(slide, 0.8, 0.15, 11.5, 0.7, title_text, font_size=30, color=WHITE, bold=True)

    if subtitle_text:
        add_textbox(slide, 0.8, 0.8, 11.5, 0.4, subtitle_text, font_size=14, color=RGBColor(0xAA, 0xBB, 0xDD))

    # Bottom accent line
    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(1.2), W, Inches(0.04))
    line.fill.solid()
    line.fill.fore_color.rgb = BLUE_LIGHT
    line.line.fill.background()


def add_bullet_frame(slide, left, top, width, height, items, font_size=16, color=BLACK, spacing=1.15):
    """多项目符号文本框"""
    txBox = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = txBox.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.text = item
        p.font.size = Pt(font_size)
        p.font.color.rgb = color
        p.font.name = 'Microsoft YaHei'
        p.space_after = Pt(font_size * 0.6)
        p.level = 0
    return tf


def add_kpi_box(slide, left, top, width, height, number, label, color=BLUE_LIGHT):
    """关键指标框"""
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
    shape.fill.solid()
    shape.fill.fore_color.rgb = GRAY_LIGHT
    shape.line.color.rgb = color
    shape.line.width = Pt(2)

    add_textbox(slide, left + 0.1, top + 0.1, width - 0.2, height * 0.55,
                number, font_size=28, color=color, bold=True, alignment=PP_ALIGN.CENTER)
    add_textbox(slide, left + 0.1, top + height * 0.55, width - 0.2, height * 0.4,
                label, font_size=11, color=GRAY_TEXT, alignment=PP_ALIGN.CENTER)


def add_page_number(slide, num):
    add_textbox(slide, 12.2, 7.0, 0.9, 0.4, str(num), font_size=10, color=GRAY_TEXT, alignment=PP_ALIGN.RIGHT)


def save(path):
    os.makedirs(os.path.dirname(path) or '.', exist_ok=True)
    prs.save(path)
    print(f"[OK] {path}")


# ==================== SLIDE 1: 封面 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_bg(s)
# School name
add_textbox(s, 1, 1.2, 11, 0.6, '天津中德应用技术大学 · 机械工程学院', font_size=18,
            color=RGBColor(0x88, 0xAA, 0xDD), alignment=PP_ALIGN.CENTER)
# Title
add_textbox(s, 1, 2.2, 11, 1.8,
    '基于Allan方差的MEMS陀螺仪噪声建模与\n自适应卡尔曼滤波性能边界及工程准则',
    font_size=34, color=WHITE, bold=True, alignment=PP_ALIGN.CENTER)
# Divider
shape = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(5), Inches(4.3), Inches(3.3), Inches(0.03))
shape.fill.solid(); shape.fill.fore_color.rgb = BLUE_LIGHT; shape.line.fill.background()
# Info
add_textbox(s, 1, 4.7, 11, 1.3,
    '答辩人：邢栋\n学  号：23394010126\n指导教师：张培 副教授',
    font_size=18, color=RGBColor(0xCC, 0xDD, 0xEE), alignment=PP_ALIGN.CENTER)
add_textbox(s, 1, 6.3, 11, 0.5, '2026年5月', font_size=14, color=RGBColor(0x88, 0x99, 0xBB), alignment=PP_ALIGN.CENTER)

# ==================== SLIDE 2: 研究背景与核心问题 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '研究背景与核心问题')
add_page_number(s, 2)

add_textbox(s, 0.8, 1.6, 5.5, 0.5, '研究背景', font_size=22, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 0.8, 2.2, 5.5, 2.5, [
    'MEMS陀螺仪噪声 → 积分漂移快速累积',
    '卡尔曼滤波器性能高度依赖 Q/R 参数',
    '制造商不提供噪声指标 → 人工试凑，可复现性差',
    '现有自适应方法缺乏上界约束 → 观测失配时发散',
], font_size=15)

add_textbox(s, 7.0, 1.6, 5.5, 0.5, '核心问题', font_size=22, color=BLUE_DARK, bold=True)
# Question box
shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.0), Inches(2.3), Inches(5.5), Inches(1.5))
shape.fill.solid(); shape.fill.fore_color.rgb = GRAY_LIGHT
shape.line.color.rgb = BLUE_MID; shape.line.width = Pt(2)
add_textbox(s, 7.2, 2.4, 5.1, 1.3,
    '低成本六轴IMU的偏航估计存在一个原理性瓶颈：\n加速度计在水平面无法感知绕Z轴旋转。\n这个瓶颈的边界条件与工程应对准则\n尚未被系统量化。',
    font_size=15, color=BLUE_DARK)

add_textbox(s, 0.8, 5.1, 11.5, 0.5, '本文回答三个问题', font_size=20, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 0.8, 5.6, 11.5, 1.5, [
    '① Allan方差噪声系数能否映射为R/Q，替代经验试凑？',
    '② 自适应Q策略能否改善动态性能？它的安全边界在哪里？',
    '③ 偏航/Pitch/Roll三通道的行为差异能否从可观测性理论和110次实验完整解释？',
], font_size=15)

# ==================== SLIDE 3: 技术路线 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '技术路线总览')
add_page_number(s, 3)

stages = [
    ('1. 离线标定', '2h静态Allan方差\n三轴噪声系数提取\nARW / BI / RRW', BLUE_DARK),
    ('2. 参数映射', 'ARW → R\nRRW → Q\n理论验证 (误差9.9%)', BLUE_MID),
    ('3. 在线自适应', '加速度方差触发\nβmax=10 硬约束\n四方同数据对比', BLUE_LIGHT),
    ('4. 实验验证', '110次实物实验\n三通道正反面对照\n三条工程准则', ORANGE),
]
for i, (title, desc, clr) in enumerate(stages):
    x = 0.8 + i * 3.1
    shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(2.0), Inches(2.8), Inches(3.8))
    shape.fill.solid(); shape.fill.fore_color.rgb = GRAY_LIGHT
    shape.line.color.rgb = clr; shape.line.width = Pt(2)
    add_textbox(s, x + 0.15, 2.2, 2.5, 0.5, title, font_size=18, color=clr, bold=True, alignment=PP_ALIGN.CENTER)
    add_textbox(s, x + 0.15, 2.9, 2.5, 2.5, desc, font_size=14, color=BLACK, alignment=PP_ALIGN.CENTER)
    if i < 3:
        add_textbox(s, x + 2.8, 3.6, 0.3, 0.4, '→', font_size=24, color=BLUE_MID, bold=True)

# Bottom: key metrics
add_kpi_box(s, 0.8, 6.2, 2.2, 0.9, 'R/Q: 100→0.91', '参数映射校正')
add_kpi_box(s, 3.3, 6.2, 2.2, 0.9, '110次实验', '实物验证')
add_kpi_box(s, 5.8, 6.2, 2.2, 0.9, '6种方案', '四方对比')
add_kpi_box(s, 8.3, 6.2, 2.2, 0.9, '3条准则', '工程落地')
add_kpi_box(s, 10.8, 6.2, 2.2, 0.9, '3.25×', '闭环改善', GREEN)

# ==================== SLIDE 4: Allan方差 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, 'Allan方差噪声分析', '2小时静态采集 · 100Hz · Z轴陀螺仪')
add_page_number(s, 4)

add_textbox(s, 0.8, 1.6, 6, 0.5, 'Allan标准差双对数曲线', font_size=18, color=BLUE_DARK, bold=True)
# Placeholder for Allan figure
shape = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(2.2), Inches(5.5), Inches(3.0))
shape.fill.solid(); shape.fill.fore_color.rgb = GRAY_LIGHT
shape.line.color.rgb = BLUE_LIGHT; shape.line.width = Pt(1)
add_textbox(s, 0.8, 3.2, 5.5, 0.8, '  [Allan标准差曲线]\n  论文 Figure 2', font_size=14, color=GRAY_TEXT, alignment=PP_ALIGN.CENTER)

add_textbox(s, 7.0, 1.6, 5.5, 0.5, '三轴噪声系数', font_size=18, color=BLUE_DARK, bold=True)

# Table
tb_data = [
    ['轴', 'ARW (°/√h)', 'RRW ((°/s)/√h)', '特征'],
    ['Z (偏航)', '6.021', '6.311', '基准轴'],
    ['X (Roll)', '~0.6', '~0.6', '≈Z轴1/10'],
    ['Y (Pitch)', '~0.6', '~0.6', '≈Z轴1/10'],
]
table = s.shapes.add_table(len(tb_data), len(tb_data[0]), Inches(7.0), Inches(2.3), Inches(5.5), Inches(2.0)).table
for r, row in enumerate(tb_data):
    for c, val in enumerate(row):
        cell = table.cell(r, c)
        cell.text = val
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        for p in cell.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.name = 'Microsoft YaHei'
            p.alignment = PP_ALIGN.CENTER
            if r == 0:
                p.font.bold = True; p.font.color.rgb = WHITE
                cell.fill.solid(); cell.fill.fore_color.rgb = BLUE_DARK
            elif r == 1:
                p.font.color.rgb = ORANGE; p.font.bold = True
            else:
                p.font.color.rgb = BLACK

# Z-axis detail
add_textbox(s, 7.0, 4.6, 5.5, 2.2,
    '▎Z轴详细参数\n\n'
    '  ARW = 6.021 °/√h\n'
    '  BI  = 2.72×10⁻³ °/s\n'
    '  RRW = 6.311 (°/s)/√h\n\n'
    '▎关键发现\n'
    '  X/Y轴噪声 ≈ Z轴的 1/10\n'
    '  芯片级物理差异：面外运动模式阻尼更大',
    font_size=13, color=BLACK)

# ==================== SLIDE 5: R/Q映射 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, 'R/Q参数映射', 'Allan方差噪声系数 → 卡尔曼滤波参数')
add_page_number(s, 5)

add_textbox(s, 0.8, 1.6, 5.5, 0.5, '工程映射公式', font_size=20, color=BLUE_DARK, bold=True)

# Formula boxes
for i, (label, formula, result) in enumerate([
    ('R_opt', 'N² / (3600 · f_s)', '1.01×10⁻⁴'),
    ('Q_opt', 'K² / (3600 · f_s)', '1.11×10⁻⁴'),
]):
    shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(2.2 + i*1.6), Inches(5.5), Inches(1.3))
    shape.fill.solid(); shape.fill.fore_color.rgb = GRAY_LIGHT
    shape.line.color.rgb = BLUE_MID; shape.line.width = Pt(1)
    add_textbox(s, 1.0, 2.3 + i*1.6, 5.0, 1.1,
        f'{label} = {formula} = {result}', font_size=22, color=BLUE_DARK, bold=True, alignment=PP_ALIGN.CENTER)

add_textbox(s, 7.0, 1.6, 5.5, 0.5, '映射效果', font_size=20, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 7.0, 2.2, 5.5, 2.0, [
    'R/Q: 100 → 0.91',
    '信任分配：从"几乎不信观测"到"均衡"',
    '经验默认R比实际噪声高 ~1000倍',
], font_size=15)

add_textbox(s, 7.0, 4.4, 5.5, 0.5, '理论验证（连续-离散随机过程）', font_size=18, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 7.0, 5.0, 5.5, 2.0, [
    '理论 Q_d = N²Δt + K²Δt³/3 = 1.007×10⁻⁴ deg²',
    '工程 Q_opt = 1.106×10⁻⁴ deg²',
    '相对误差：9.9%  —— 工程可用',
    '200次蒙特卡洛验证：R偏差+38%, Q偏差+7%',
    '→ 映射有偏但量级正确 (10⁻⁴)，足以校正 R/Q',
], font_size=14)

# ==================== SLIDE 6: 自适应Q ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '在线自适应Q策略设计')
add_page_number(s, 6)

add_textbox(s, 0.8, 1.6, 5.5, 0.5, '设计思路', font_size=20, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 0.8, 2.2, 5.5, 1.5, [
    'R 固定 — 传感器固有噪声，静态标定后短时间内恒定',
    'Q 按需放大 — 模型失配程度由加速度幅值方差检测',
    '仅放大 Q 而不动 R：扰动时让滤波器更快追踪观测',
], font_size=15)

add_textbox(s, 0.8, 3.8, 5.5, 0.5, '自适应机制', font_size=18, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 0.8, 4.4, 5.5, 2.5, [
    '触发量：σ²_acc = var(|a_xyz|) — 10点滑动窗口 (0.1s)',
    '缩放因子：γ = 1+(βmax-1)·min(1, (σ²-M_thres)/M_thres)',
    '在线 Q：Q_k = γ · Q_opt',
    'βmax = 10（手工）→ 贝叶斯优化发现 200（存在过拟合风险）',
    'M_thres = 0.3（正常行驶方差~0.08 的 3.75x）',
], font_size=14)

add_textbox(s, 7.0, 1.6, 5.5, 0.5, '核心约束：βmax 硬上界', font_size=20, color=ORANGE, bold=True)
shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.0), Inches(2.3), Inches(5.5), Inches(2.8))
shape.fill.solid(); shape.fill.fore_color.rgb = RGBColor(0xFD, 0xED, 0xEC)
shape.line.color.rgb = ORANGE; shape.line.width = Pt(2)
add_textbox(s, 7.3, 2.5, 5.0, 2.5,
    '为什么要硬约束？\n\n'
    '  Sage-Husa（无上界）：Q膨胀至 10⁷ 倍基线\n'
    '  IAE（αmax=100）：Q放大43-51倍 → 退化为观测复制\n'
    '  βmax=10（本文）：Q稳定于 1.2×10⁻⁴\n\n'
    '→ 上界约束严格程度连续决定滤波行为',
    font_size=14, color=BLACK)

add_textbox(s, 7.0, 5.5, 5.5, 1.5,
    '有界性分析：Q_k ∈ [Q_opt, βmax·Q_opt]\n→ P_k, K_k 均为有界序列\n→ βmax约束是滤波数值稳定性的充分条件',
    font_size=13, color=GRAY_TEXT)

# ==================== SLIDE 7: 六种滤波方案 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '六种滤波方案对比矩阵')
add_page_number(s, 7)

tb = [
    ['方案', 'R', 'Q', '自适应机制', '上界约束'],
    ['A 经验默认', '0.1', '0.001', '无', '—'],
    ['B Allan固定', '1.01×10⁻⁴', '1.11×10⁻⁴', '无', '—'],
    ['C Allan自适应', '1.01×10⁻⁴', '自适应', '加速度方差触发', 'βmax=10'],
    ['D 纯陀螺积分', '—', '—', '无滤波', '—'],
    ['SH Sage-Husa', '在线估计', '在线估计', '新息递推 (b=0.98)', '无上界 ↓'],
    ['IAE', '1.01×10⁻⁴', '自适应', '新息协方差匹配', 'αmax=100'],
    ['FL 模糊逻辑', '1.01×10⁻⁴', '自适应', '新息+Δ新息模糊推理', 'βmax=20'],
]
table = s.shapes.add_table(len(tb), len(tb[0]), Inches(0.8), Inches(1.8), Inches(11.5), Inches(4.8)).table
for r, row in enumerate(tb):
    for c, val in enumerate(row):
        cell = table.cell(r, c)
        cell.text = val
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        for p in cell.text_frame.paragraphs:
            p.font.size = Pt(13)
            p.font.name = 'Microsoft YaHei'
            p.alignment = PP_ALIGN.CENTER
            if r == 0:
                p.font.bold = True; p.font.color.rgb = WHITE
                cell.fill.solid(); cell.fill.fore_color.rgb = BLUE_DARK
            elif r == 5:  # SH
                p.font.color.rgb = ORANGE; p.font.bold = True
            elif r == 7:  # FL
                p.font.color.rgb = GREEN; p.font.bold = True

# Highlight boxes
add_textbox(s, 0.8, 6.9, 11.5, 0.4,
    '● 上界约束严格程度递增：SH(无) < IAE(100) < FL(20) < Allan自适应(10)    |    ● 触发机制：加速度方差(C) vs 新息(SH/IAE/FL)',
    font_size=11, color=GRAY_TEXT, alignment=PP_ALIGN.CENTER)

# ==================== SLIDE 8: 实验平台 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '实验平台')
add_page_number(s, 8)

add_textbox(s, 0.8, 1.6, 5.5, 0.5, '硬件配置', font_size=20, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 0.8, 2.2, 5.5, 4.0, [
    '主控：STM32F103C8T6 (72MHz, 20KB SRAM)',
    '传感器：MPU6050 (I2C, 100Hz)',
    '电机驱动：AT8236 四路编码器驱动',
    '底盘：四轮差速 (亚博智能铝合金底盘)',
    '电源：7.4V 2000mAh 锂电池',
], font_size=16)

add_textbox(s, 7.0, 1.6, 5.5, 0.5, '软件工具链', font_size=20, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 7.0, 2.2, 5.5, 4.0, [
    '固件：FreeRTOS + STM32 HAL + CMake',
    '上位机采集：Python + PyQt5 + pyserial',
    '数据分析：MATLAB (Allan/滤波/统计)',
    '论文：XeLaTeX + ctexbook',
    'PID：Kp=2.0, Ki=0.0, Kd=0.5（全组固定）',
], font_size=16)

# KPIs
add_kpi_box(s, 0.8, 6.3, 2.2, 0.9, '110 次', '独立实物实验')
add_kpi_box(s, 3.2, 6.3, 2.2, 0.9, '90 + 20', '偏航 + Pitch/Roll')
add_kpi_box(s, 5.6, 6.3, 2.2, 0.9, '4 组', '偏航通道对比')
add_kpi_box(s, 8.0, 6.3, 2.2, 0.9, '6 种', '滤波方案')
add_kpi_box(s, 10.4, 6.3, 2.2, 0.9, '100 Hz', '采样率')

# ==================== SLIDE 9: 偏航通道实验 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '实验一~三：偏航通道（90次实验）')
add_page_number(s, 9)

# 3 experiment boxes
exps = [
    ('实验一：直线行走\n(n=10×4组=40次)', '四组终点漂移 ≈5°\n组间差异 <1° (p>0.05)\n\nPID反馈量为纯陀螺积分\n→ R/Q差异不进入控制环路', GREEN),
    ('实验二：90°转弯\n(n=10×4组=40次)', '同批次A/C/D组仅差 0.41°\n\n四组kalman_yaw均收敛至~141°\n（传感器倾斜方向，非航向）\n\n跨批次B组差异 10.84°\n→ 零偏批次变异 > 滤波参数差异', ORANGE),
    ('实验三：抗干扰恢复\n(n=5×2组=10次)', 'PID响应无显著差异\n\nSage-Husa：Q → 10⁷×基线\n  （无上界 → 发散）\nβmax=10：Q → 1.2×10⁻⁴\n  （紧上界 → 稳健）', BLUE_MID),
]
for i, (title, desc, clr) in enumerate(exps):
    x = 0.8 + i * 4.1
    shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(1.8), Inches(3.8), Inches(5.0))
    shape.fill.solid(); shape.fill.fore_color.rgb = GRAY_LIGHT
    shape.line.color.rgb = clr; shape.line.width = Pt(2)
    add_textbox(s, x + 0.2, 1.9, 3.4, 0.6, title, font_size=16, color=clr, bold=True, alignment=PP_ALIGN.CENTER)
    add_textbox(s, x + 0.2, 2.7, 3.4, 3.8, desc, font_size=13, color=BLACK)

add_textbox(s, 0.8, 6.9, 11.5, 0.4,
    '核心发现：在本实验的滤波-控制解耦架构下，滤波参数差异不传导至PID控制响应。偏航通道的性能瓶颈不在参数，而在观测模型的原理性失配。',
    font_size=12, color=GRAY_TEXT, alignment=PP_ALIGN.CENTER)

# ==================== SLIDE 10: 上界约束连续谱系 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '核心发现：上界约束连续谱系', '四方同数据对比 — Sage-Husa / IAE / FL / Allan自适应')
add_page_number(s, 10)

zones = [
    ('Sage-Husa\n无上界', 'Q → 10⁷×基线', '发散区', ORANGE, 0.8),
    ('IAE\nαmax=100', 'Q → 43-51×基线', '激进追踪区', RGBColor(0xF3, 0x9C, 0x12), 3.8),
    ('FL\nβmax=20', 'Q → 5-6×基线', '适度自适应区', RGBColor(0x2E, 0xCC, 0x71), 6.8),
    ('Allan自适应\nβmax=10', 'Q → 1×基线', '稳健区', GREEN, 9.8),
]
for title, q_val, zone, clr, x in zones:
    shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(2.0), Inches(2.6), Inches(3.2))
    shape.fill.solid(); shape.fill.fore_color.rgb = GRAY_LIGHT
    shape.line.color.rgb = clr; shape.line.width = Pt(3)
    add_textbox(s, x + 0.1, 2.2, 2.4, 0.7, title, font_size=16, color=clr, bold=True, alignment=PP_ALIGN.CENTER)
    add_textbox(s, x + 0.1, 3.0, 2.4, 0.5, q_val, font_size=14, color=BLACK, alignment=PP_ALIGN.CENTER)
    add_textbox(s, x + 0.1, 3.6, 2.4, 0.5, zone, font_size=18, color=clr, bold=True, alignment=PP_ALIGN.CENTER)

# Arrow connectors between zones
for x in [3.5, 6.5, 9.5]:
    add_textbox(s, x - 0.1, 3.3, 0.4, 0.4, '→', font_size=24, color=GRAY_TEXT, bold=True)

# Bottom conclusion
shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(5.5), Inches(11.5), Inches(1.5))
shape.fill.solid(); shape.fill.fore_color.rgb = RGBColor(0xE8, 0xF0, 0xF8)
shape.line.color.rgb = BLUE_MID; shape.line.width = Pt(2)
add_textbox(s, 1.0, 5.7, 11.0, 1.2,
    '核心结论：上界约束的严格程度 — 而非触发机制的具体形式 — 是决定自适应滤波行为的支配性设计变量。\n\n'
    '触发机制可分离效应：IAE和FL同为"新息触发"，仅因上界不同（100 vs 20）呈现截然不同的行为。',
    font_size=14, color=BLUE_DARK, bold=True, alignment=PP_ALIGN.CENTER)

# ==================== SLIDE 11: Pitch/Roll验证 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '实验四：Pitch/Roll通道验证（20次实验）', '6种滤波方案 · 静态桌面平台 · 各10次重复')
add_page_number(s, 11)

# RMSE table
tb = [
    ['通道', 'A(经验)', 'B(Allan固定)', 'SH(Sage-Husa)', 'IAE', 'FL(模糊)'],
    ['Pitch', '1.251', '0.467 ↓2.68×', '0.698 ↑50%', '0.042*', '0.325 ↓30%'],
    ['Roll', '2.014', '0.873 ↓2.31×', '1.299 ↑49%', '0.037*', '0.693 ↓21%'],
]
table = s.shapes.add_table(len(tb), len(tb[0]), Inches(0.8), Inches(1.8), Inches(11.5), Inches(1.5)).table
for r, row in enumerate(tb):
    for c, val in enumerate(row):
        cell = table.cell(r, c)
        cell.text = val
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        for p in cell.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.name = 'Microsoft YaHei'
            p.alignment = PP_ALIGN.CENTER
            if r == 0:
                p.font.bold = True; p.font.color.rgb = WHITE
                cell.fill.solid(); cell.fill.fore_color.rgb = BLUE_DARK

add_textbox(s, 0.8, 3.5, 11.5, 0.3, '* IAE的极低RMSE来自"激进追踪"：Q放大43-51倍 → 增益趋近于1 → 滤波退化为观测复制', font_size=11, color=GRAY_TEXT)

# Key findings
add_textbox(s, 0.8, 4.1, 5.5, 0.5, '关键发现', font_size=18, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 0.8, 4.7, 5.5, 2.5, [
    'Allan固定 vs 经验默认：Pitch 2.68×, Roll 2.31× (p<0.001)',
    'FL vs Allan固定：Pitch +30%, Roll +21% (p<0.001)',
    'Sage-Husa恶化50%/49% → R和Q同步膨胀',
    '标量KF vs EKF/UKF：差异 <0.6%，工程可忽略',
], font_size=14)

add_textbox(s, 7.0, 4.1, 5.5, 0.5, '闭环仿真补充验证', font_size=18, color=GREEN, bold=True)
add_bullet_frame(s, 7.0, 4.7, 5.5, 2.5, [
    '动态倾斜桌面 + PID闭环仿真',
    'Pitch：2.21° → 0.68° (3.25×)',
    'Roll：1.35° → 0.39° (3.46×)',
    '→ Allan优化在动态条件下优势不减反增',
    '→ 经验默认因增益过低，跟踪迟滞被动态放大',
], font_size=14)

# ==================== SLIDE 12: 三通道正反面对照 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '三通道正反面对照：界定适用边界')
add_page_number(s, 12)

# Left: Positive
shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(1.8), Inches(5.5), Inches(4.5))
shape.fill.solid(); shape.fill.fore_color.rgb = RGBColor(0xE8, 0xF8, 0xEE)
shape.line.color.rgb = GREEN; shape.line.width = Pt(2)
add_textbox(s, 1.0, 1.9, 5.0, 0.5, '✅ 正面验证：Pitch/Roll', font_size=20, color=GREEN, bold=True)
add_bullet_frame(s, 1.0, 2.5, 5.0, 3.5, [
    '观测模型物理正确：重力矢量投影',
    'Allan优化 R/Q=0.91 有效',
    'RMSE：2.3-2.7× 改善 (p<0.001)',
    '闭环仿真：3.2-3.5× 改善',
    '模糊逻辑：额外 21-30% 改善',
    '',
    '→ Allan参数映射在正确观测通道上稳健有效',
], font_size=14, color=BLACK)

# Right: Negative
shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.0), Inches(1.8), Inches(5.5), Inches(4.5))
shape.fill.solid(); shape.fill.fore_color.rgb = RGBColor(0xFD, 0xED, 0xEC)
shape.line.color.rgb = ORANGE; shape.line.width = Pt(2)
add_textbox(s, 7.2, 1.9, 5.0, 0.5, '❌ 反面验证：Yaw（偏航）', font_size=20, color=ORANGE, bold=True)
add_bullet_frame(s, 7.2, 2.5, 5.0, 3.5, [
    '观测模型原理性失配',
    'atan2(ay, ax) 在水平面与ψ无关',
    '所有滤波方案均无效 (p>0.05)',
    'kalman_yaw → ~141° (传感器倾斜方向)',
    '跨批次零偏变异 (>10°) 掩盖参数差异',
    '',
    '→ 性能瓶颈在物理层，不在算法层',
], font_size=14, color=BLACK)

# Bottom: Box with insight
shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(6.5), Inches(11.5), Inches(0.8))
shape.fill.solid(); shape.fill.fore_color.rgb = BLUE_DARK
shape.line.fill.background()
add_textbox(s, 1.0, 6.55, 11.0, 0.7,
    '核心启示：在传感器配置层面解决观测模型正确性问题（引入磁力计），比在算法层面反复调整滤波参数更为根本。',
    font_size=16, color=WHITE, bold=True, alignment=PP_ALIGN.CENTER)

# ==================== SLIDE 13: 贝叶斯优化 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '贝叶斯优化超参数标定', 'GP代理模型 · Expected Improvement · 50轮评估')
add_page_number(s, 13)

add_textbox(s, 0.8, 1.6, 5.5, 0.5, '优化设置与结果', font_size=20, color=BLUE_DARK, bold=True)
add_bullet_frame(s, 0.8, 2.2, 5.5, 2.5, [
    '搜索空间：βmax∈[2,200], M_thres∈[0.05,2.0]',
    '目标函数：20个Pitch/Roll重复实验平均RMSE',
    '最优值：βmax*=200, M_thres*=0.05',
    'RMSE改善：14.9% (0.670°→0.570°)',
    '→ 优化器将βmax推向搜索空间上限',
], font_size=15)

add_textbox(s, 7.0, 1.6, 5.5, 0.5, '方向性偏差：核心洞察', font_size=20, color=ORANGE, bold=True)
shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(7.0), Inches(2.3), Inches(5.5), Inches(3.5))
shape.fill.solid(); shape.fill.fore_color.rgb = RGBColor(0xFD, 0xED, 0xEC)
shape.line.color.rgb = ORANGE; shape.line.width = Pt(2)
add_textbox(s, 7.3, 2.5, 5.0, 3.2,
    '为什么βmax*=200？\n\n'
    '  在清洁Pitch/Roll观测数据上：\n'
    '  更大βmax → 更高增益 → 更快追踪 → 更低RMSE\n\n'
    '但忽略了工程约束：\n'
    '  观测被运动加速度污染时\n'
    '  高βmax → 积极追踪错误信息\n'
    '  （实验三已揭示此代价）\n\n'
    '→ βmax选取本质上是\n'
    '  RMSE最优性 vs 抗污染鲁棒性\n'
    '  的Pareto多目标权衡',
    font_size=13, color=BLACK)

add_textbox(s, 0.8, 5.2, 5.5, 2.0,
    'Pareto扫描验证\n\n'
    '  βmax=2-200 扫描（30点）\n'
    '  准静态数据：βmax对RMSE无显著影响\n'
    '  （自适应极少触发，属低敏感参数）\n'
    '→ βmax敏感性是工况依赖的\n'
    '  预实验须覆盖目标工况动态范围',
    font_size=13, color=GRAY_TEXT)

# ==================== SLIDE 14: 三条工程准则 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '三条工程准则')
add_page_number(s, 14)

criteria = [
    ('准则一', 'Allan方差参数映射\n适用于观测模型物理正确的通道',
     '✓ 观测正确 → 映射替代试凑 (Pitch/Roll 2.3-2.7×)\n✗ 观测失配 → 优先引入磁力计, 不继续调参',
     BLUE_MID),
    ('准则二', '自适应Q须配合紧上界约束\n上界严格程度连续决定滤波行为',
     '无上界→发散 | 宽松→激进追踪\n中等→适度自适应 | 紧→稳健\n上界取值需目标工况预实验标定',
     ORANGE),
    ('准则三', '跨批次对比实验\n必须控制陀螺零偏批次变量',
     '零偏批次变异 (>10°) >> 滤波参数差异 (<1°)\n不控制批次变量的对比实验\n结论可能被零偏漂移完全混淆',
     GREEN),
]
for i, (label, title, desc, clr) in enumerate(criteria):
    x = 0.8 + i * 4.1
    shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(1.8), Inches(3.8), Inches(5.0))
    shape.fill.solid(); shape.fill.fore_color.rgb = GRAY_LIGHT
    shape.line.color.rgb = clr; shape.line.width = Pt(2)
    add_textbox(s, x + 0.2, 1.9, 3.4, 0.5, label, font_size=20, color=clr, bold=True)
    add_textbox(s, x + 0.2, 2.5, 3.4, 1.2, title, font_size=15, color=BLUE_DARK, bold=True)
    add_textbox(s, x + 0.2, 4.0, 3.4, 2.5, desc, font_size=13, color=BLACK)

add_textbox(s, 0.8, 6.9, 11.5, 0.4,
    '递进决策框架：① 判断观测模型是否物理正确 → ② 若是，Allan映射+βmax约束 → ③ 控制批次变量保证对比有效性',
    font_size=12, color=GRAY_TEXT, alignment=PP_ALIGN.CENTER)

# ==================== SLIDE 15: 核心结论 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '核心结论')
add_page_number(s, 15)

conclusions = [
    ('1', 'Allan方差参数映射有效', 'Pitch/Roll通道 2.3-2.7× RMSE改善 (p<0.001)\n闭环仿真 3.2-3.5× 改善', BLUE_DARK),
    ('2', '上界约束连续谱系', '四方对比揭示"无上界→发散、宽松→激进追踪、\n中等→适度自适应、紧→稳健"的四区制规律', BLUE_MID),
    ('3', '触发机制可分离效应', '上界约束严格程度是比触发机制\n更支配性的设计变量', BLUE_LIGHT),
    ('4', '偏航通道性能边界', '观测模型原理性失配 → 所有滤波方案均无效\n→ 应先引入磁力计，不在算法层调参', ORANGE),
    ('5', '贝叶斯优化适用边界', '在清洁数据上倾向高βmax(200)\n需配合工况约束做多目标权衡', GREEN),
]
for i, (num, title, desc, clr) in enumerate(conclusions):
    y = 1.6 + i * 1.12
    shape = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.8), Inches(y), Inches(11.5), Inches(1.0))
    shape.fill.solid(); shape.fill.fore_color.rgb = GRAY_LIGHT
    shape.line.color.rgb = clr; shape.line.width = Pt(1)
    add_textbox(s, 1.0, y + 0.05, 0.5, 0.5, num, font_size=24, color=clr, bold=True, alignment=PP_ALIGN.CENTER)
    add_textbox(s, 1.6, y + 0.02, 3.5, 0.4, title, font_size=16, color=clr, bold=True)
    add_textbox(s, 1.6, y + 0.45, 10.5, 0.5, desc, font_size=12, color=BLACK)

# ==================== SLIDE 16: 创新点 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '创新点')
add_page_number(s, 16)

innovations = [
    ('01', 'Allan方差→R/Q工程映射', '将传感器噪声系数系统映射为滤波器参数，连续-离散理论验证误差9.9%，替代传统经验试凑法', BLUE_DARK),
    ('02', '上界约束连续谱系', '四方同数据对比（Sage-Husa/IAE/FL/自适应Q），首次揭示上界严格程度连续决定滤波行为的规律', BLUE_MID),
    ('03', '触发机制与有界约束的可分离效应', '同为"新息触发"的IAE和FL因上界不同（100 vs 20）呈现截然不同的行为 — 支配变量是上界而非触发源', BLUE_LIGHT),
    ('04', '三通道正反面对照', '110次实验从正反两面界定方法适用边界 — 观测模型物理正确性是Allan参数映射的前提', ORANGE),
    ('05', '贝叶斯优化Pareto权衡', '揭示数据驱动优化在清洁数据上的方向性偏差 — βmax选取是RMSE最优性vs抗污染鲁棒性的多目标权衡', GREEN),
]
for i, (num, title, desc, clr) in enumerate(innovations):
    y = 1.8 + i * 1.1
    add_textbox(s, 0.8, y, 0.6, 0.5, num, font_size=28, color=clr, bold=True, alignment=PP_ALIGN.CENTER)
    add_textbox(s, 1.5, y, 4.0, 0.4, title, font_size=18, color=clr, bold=True)
    add_textbox(s, 1.5, y + 0.45, 11.0, 0.5, desc, font_size=13, color=BLACK)

# ==================== SLIDE 17: 不足与展望 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_title_bar(s, '不足与展望')
add_page_number(s, 17)

add_textbox(s, 0.8, 1.6, 5.5, 0.5, '不足之处', font_size=20, color=ORANGE, bold=True)
add_bullet_frame(s, 0.8, 2.2, 5.5, 4.0, [
    '加速度方差触发是启发式的，缺乏最优性理论保证\n（但在STM32F103算力约束下是合理工程权衡）',
    '贝叶斯优化在清洁数据上存在方向性偏差\n需多工况数据集上的Pareto前沿标定',
    'Pitch/Roll闭环验证仍为桌面仿真\n需移动机器人平台上的实物闭环验证',
    '缺少九轴融合（磁力计）的真值对比',
], font_size=14)

add_textbox(s, 7.0, 1.6, 5.5, 0.5, '未来工作', font_size=20, color=GREEN, bold=True)
add_bullet_frame(s, 7.0, 2.2, 5.5, 4.0, [
    '引入QMC5883L磁力计，构建九轴融合系统\n在完整三维姿态空间验证Allan参数映射',
    '滤波-控制闭环实物验证\n将卡尔曼滤波输出接入PID反馈链路',
    '多工况（含观测污染）贝叶斯优化\n构建RMSE vs鲁棒性Pareto前沿',
    '在STM32F4/H7上部署模糊逻辑自适应\n和轻量级在线学习方法',
], font_size=14)

# ==================== SLIDE 18: 致谢 ====================
s = prs.slides.add_slide(BLANK_LAYOUT)
add_bg(s)
add_textbox(s, 1, 2.0, 11, 1.0, '致  谢', font_size=48, color=WHITE, bold=True, alignment=PP_ALIGN.CENTER)

shape = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(5), Inches(3.2), Inches(3.3), Inches(0.03))
shape.fill.solid(); shape.fill.fore_color.rgb = BLUE_LIGHT; shape.line.fill.background()

add_textbox(s, 1, 3.8, 11, 1.5,
    '指导教师：张培 副教授\n\n'
    '天津中德应用技术大学 · 机械工程学院',
    font_size=20, color=RGBColor(0xCC, 0xDD, 0xEE), alignment=PP_ALIGN.CENTER)

add_textbox(s, 1, 5.8, 11, 1.0,
    '感谢各位评审老师！\n欢迎提问与指正',
    font_size=18, color=RGBColor(0x88, 0x99, 0xBB), alignment=PP_ALIGN.CENTER)

add_page_number(s, 18)

# ==================== SAVE ====================
save('答辩PPT.pptx')
