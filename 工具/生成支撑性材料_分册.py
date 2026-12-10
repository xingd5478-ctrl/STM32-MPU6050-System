# -*- coding: utf-8 -*-
"""生成《项目支撑性材料》分册——按大赛要求把每一项整理成独立 PDF。

要求（支撑性材料的要求.txt）：
  每一点整理成一个 PDF，在桌面建一个文件夹，把这些 PDF 放进去。
  1、核心代码  2、研究报告  3、实验数据（图+表）  4、设计图纸  5、实物照片  6、其他

输出目录：C:\\Users\\xing2\\Desktop\\支撑性材料-行稳致远-20261008
"""
import os
import shutil
import tempfile

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

# ---------------------------------------------------------------- paths
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, '工创', '行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋')
COMP = os.path.join(ROOT, '工创', '信息技术新工科竞赛_作品提交')

SRC_ASSEMBLY = os.path.join(COMP, '01_作品文档', '底稿素材', '03_项目支撑性材料汇编.docx')
REPORT_PDF = os.path.join(D, '研究报告-行稳致远.pdf')
REPORT_DOCX = os.path.join(D, '研究报告-行稳致远.docx')
REPORT_DOCX_FALLBACK = os.path.join(D, '研究报告-行稳致远.backup-20261008.docx')
REDRAW = r'C:\Users\xing2\Desktop\答辩PPT_重画图_20261008'   # 路线甲清洗后重画图

SUB_ASSETS = os.path.join(D, '04_实物与实验素材')          # 上位机截图/图表/实物照片/试验数据
ILL = os.path.join(COMP, '01_作品文档', '插图')             # 作品文档插图
SURVEY_FIG = os.path.join(D, '调研报告图表重制')            # 调研重制图
DEEP = os.path.join(ROOT, '实验', '深度分析', 'outputs')    # 深度分析出图
HW = os.path.join(ROOT, '下位机', 'stm32接线示意图', '硬件原理图')

FW = os.path.join(ROOT, '下位机', 'stm32mpu6050', 'Core', 'Src')
UPPC_PY = os.path.join(ROOT, '上位机', 'python')
UPPC_CS = os.path.join(ROOT, '上位机', 'csharp')
UPPC_ML = os.path.join(ROOT, '上位机', 'matlab')

OUT_DIR = r'C:\Users\xing2\Desktop\新工科提交材料\支撑性材料-行稳致远-20261008'
WORK = os.path.join(ROOT, '工具', '_support_build')

_src = Document(SRC_ASSEMBLY)   # 汇编：设计 / 其他 用表（非口径敏感）


def _patch_backup(doc):
    """备份与 canonical 的唯一差异是 §6.7 闭环数据（备份未同步）。

    按《研究报告-行稳致远.pdf》§6.5/6.7 逐格核对后修正三处，其余表不动。
    """
    for t in doc.tables:
        h = [c.text.strip() for c in t.rows[0].cells]
        if h[:2] == ['指标', '数值']:                       # 表1-1 指标汇总
            for r in t.rows:
                if r.cells[0].text.strip().startswith('闭环'):
                    r.cells[1].text = '1.79~2.35 倍'
        elif h[0] == '参数方案' and 'Pitch KF RMSE' in ''.join(h):   # 表6-5 闭环
            for r in t.rows:
                if r.cells[0].text.strip()[:1] in ('B', 'C'):
                    for j, v in enumerate(['1.2336', '0.5725', '0.4768', '0.2816'], 1):
                        r.cells[j].text = v
        elif h[0] == '验证维度':                             # 汇总表
            for r in t.rows:
                if r.cells[0].text.strip().startswith('闭环'):
                    r.cells[2].text = 'Pitch 1.79×、Roll 2.35×'


def _load_rep():
    """研究报告表源：canonical 优先，缺失时回退到备份并修正 §6.7 陈旧行。"""
    for path, patched in ((REPORT_DOCX, False), (REPORT_DOCX_FALLBACK, True)):
        if not os.path.exists(path):
            continue
        try:
            doc = Document(path)
        except Exception as e:
            print('[警告] 研究报告不可用（%s）：%s' % (os.path.basename(path), e))
            continue
        if patched:
            _patch_backup(doc)
            print('[警告] 研究报告 docx 缺失，改用备份（已修正 §6.7 闭环陈旧行）')
        return doc
    print('[警告] 研究报告 docx 与备份均不可用')
    return None


_rep = _load_rep()   # 研究报告：实验数据用表（路线甲 清洗后口径）


def tb(i):
    t = _src.tables[i]
    return [[c.text.strip() for c in row.cells] for row in t.rows]


def tb_rep(i):
    if _rep is None:
        raise RuntimeError('研究报告 docx 不可用，无法读取表 %d' % i)
    t = _rep.tables[i]
    return [[c.text.strip() for c in row.cells] for row in t.rows]


# 研究报告 docx 缺失时，表6-4「主要成果指标汇总」的回退副本
# （逐格核对自《研究报告-行稳致远.pdf》§1.5 表1-1，路线甲清洗后口径）
_METRICS_FALLBACK = [
    ['指标', '数值', '说明'],
    ['Allan 标定时长', '2 小时', '100 Hz 采样，约 72 万帧静态数据'],
    ['逐轴 R/Q 标定值', '2.20 / 4.34 / 86.4', 'X/Y/Z 三轴，经验默认 100'],
    ['参数映射理论误差', '98.8%', '连续—离散核对（工程近似式仅在 N≈K 时成立）'],
    ['Pitch/Roll RMSE 改善', '1.58~1.69 倍', 'p < 0.001'],
    ['偏航通道样本量', '90 次', '直线 40 + 转弯 40 + 抗干扰 10'],
    ['Pitch/Roll 样本量', '20 次', '各 10 次'],
    ['实验总数', '110 次', '独立实物实验'],
    ['磁力计九轴改善', '约 250 倍', '陀螺漂移 24° → 0.097° 标准差'],
    ['闭环仿真控制改善', '1.79~2.35 倍', 'PID 闭环仿真 KF RMSE'],
    ['代码规模', '约 2.9 万行', 'C / Python / MATLAB / C# 四技术栈'],
]


def metrics_table():
    """表6-4：优先取研究报告「指标」表，docx 缺失时回退到已核对副本。"""
    if _rep is not None:
        for t in _rep.tables:
            head = [c.text.strip() for c in t.rows[0].cells]
            if head[:2] == ['指标', '数值']:
                return [[c.text.strip() for c in row.cells] for row in t.rows]
    return _METRICS_FALLBACK


def drop_last_col(m):
    """删除表格最后一列（如「文件位置」）。"""
    return [row[:-1] for row in m]


def clean_md(m):
    """去掉单元格里残留的 Markdown 星号等标记。"""
    return [[c.replace('**', '') for c in row] for row in m]


def p(*a):
    return os.path.join(*a)


# ---------------------------------------------------------------- docx helpers
def set_font(run, name='宋体', size=12, bold=False, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    if color is not None:
        run.font.color.rgb = color
    run._element.rPr.rFonts.set(qn('w:eastAsia'), name)


def para(doc, text='', name='宋体', size=12, bold=False, align=None,
         space_after=6, indent=None, color=None):
    pr = doc.add_paragraph()
    if align is not None:
        pr.alignment = align
    pr.paragraph_format.space_after = Pt(space_after)
    if indent:
        pr.paragraph_format.first_line_indent = Pt(indent)
    if text:
        set_font(pr.add_run(text), name, size, bold, color)
    return pr


def head(doc, text, level=1):
    """自建标题：level 1 黑体 16 加粗，level 2 黑体 13 加粗。"""
    pr = doc.add_paragraph()
    pr.paragraph_format.space_before = Pt(6 if level > 1 else 10)
    pr.paragraph_format.space_after = Pt(8 if level == 1 else 6)
    if level == 1:
        set_font(pr.add_run(text), '黑体', 16, True, RGBColor(0, 0, 0))
    else:
        set_font(pr.add_run(text), '黑体', 13, True, RGBColor(0x1F, 0x3B, 0x57))
    return pr


def caption(doc, text):
    pr = doc.add_paragraph()
    pr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pr.paragraph_format.space_after = Pt(10)
    set_font(pr.add_run(text), '宋体', 10.5)


def table(doc, cap, matrix):
    caption(doc, cap)
    rows, cols = len(matrix), len(matrix[0])
    t = doc.add_table(rows=rows, cols=cols)
    t.style = 'Table Grid'
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for i, row in enumerate(matrix):
        for j, val in enumerate(row):
            cell = t.cell(i, j)
            cell.text = ''
            pr = cell.paragraphs[0]
            pr.paragraph_format.space_after = Pt(0)
            set_font(pr.add_run(val), '宋体', 8.5, bold=(i == 0))
    doc.add_paragraph().paragraph_format.space_after = Pt(4)


def fig(doc, path, width_cm=None, cap='', height_cm=None):
    pr = doc.add_paragraph()
    pr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pr.paragraph_format.space_after = Pt(4)
    if height_cm is not None:
        pr.add_run().add_picture(path, height=Cm(height_cm))
    else:
        pr.add_run().add_picture(path, width=Cm(width_cm))
    caption(doc, cap)


def codefile(doc, path, label):
    """插入一个源码文件：文件名小标题 + 等宽代码块（单段落，用软换行）。"""
    pr = doc.add_paragraph()
    pr.paragraph_format.space_before = Pt(8)
    pr.paragraph_format.space_after = Pt(2)
    set_font(pr.add_run('◆ ' + label), '黑体', 10.5, True, RGBColor(0x20, 0x50, 0x70))
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        text = f.read()
    lines = text.replace('\t', '    ').rstrip('\n').split('\n')
    cp = doc.add_paragraph()
    cp.paragraph_format.space_after = Pt(6)
    cp.paragraph_format.line_spacing = 1.0
    r = cp.add_run()
    set_font(r, 'Consolas', 12)
    for i, ln in enumerate(lines):
        if i:
            r.add_break(WD_BREAK.LINE)
        r.add_text(ln)
    for t in cp._p.iter(qn('w:t')):
        t.set(qn('xml:space'), 'preserve')


def codenote(doc, text, tag='讲解'):
    """源码文件前的“讲解”段：小字灰色，区别于代码。"""
    pr = doc.add_paragraph()
    pr.paragraph_format.space_before = Pt(2)
    pr.paragraph_format.space_after = Pt(4)
    pr.paragraph_format.left_indent = Pt(14)
    pr.paragraph_format.right_indent = Pt(14)
    set_font(pr.add_run(tag + '：'), '黑体', 9.5, True, RGBColor(0x8A, 0x4B, 0x08))
    set_font(pr.add_run(text), '宋体', 9.5, color=RGBColor(0x40, 0x40, 0x40))
    return pr


def cover(doc, subtitle):
    for _ in range(4):
        para(doc, '', space_after=0)
    para(doc, '2026 年天津市大学生新工科实践创新大赛', '黑体', 15,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=22)
    para(doc, '行稳致远', '黑体', 30, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
    para(doc, '——基于 MEMS 陀螺仪的移动机器人姿态控制', '黑体', 15,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=34)
    para(doc, '项 目 支 撑 性 材 料', '黑体', 22,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)
    para(doc, subtitle, '黑体', 18, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=48)
    for line in ['高 校 名 称：天津中德应用技术大学',
                 '参 赛 组 别：高端装备与工业互联网组',
                 '项 目 负 责 人：邢栋',
                 '指 导 教 师：张培',
                 '填 报 日 期：2026 年 10 月']:
        para(doc, line, '宋体', 14, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=10)


def footer_pagenum(doc):
    for s in doc.sections:
        s.footer.is_linked_to_previous = False
        pr = s.footer.paragraphs[0]
        pr.text = ''
        pr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = pr.add_run()
        f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
        instr = OxmlElement('w:instrText'); instr.set(qn('xml:space'), 'preserve')
        instr.text = ' PAGE '
        f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'end')
        r._r.append(f1); r._r.append(instr); r._r.append(f2)
        set_font(r, '宋体', 10.5)


def new_doc():
    doc = Document()
    for s in doc.sections:
        s.top_margin = s.bottom_margin = Pt(64)
        s.left_margin = s.right_margin = Pt(72)
    n = doc.styles['Normal']
    n.font.name = '宋体'
    n.font.size = Pt(12)
    n.element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
    return doc


def page_break(doc):
    doc.add_page_break()


# ---------------------------------------------------------------- render deep pdfs
def render_pdf(pdf, png, dpi=190):
    import fitz
    d = fitz.open(pdf)
    pg = d[0]
    pg.get_pixmap(dpi=dpi).save(png)
    d.close()
    return png


# ================================================================ 1 核心代码
def build_code():
    doc = new_doc()
    cover(doc, '支撑性材料（一）：核心代码')
    page_break(doc)

    head(doc, '核心代码说明')
    para(doc, '本册按“精挑细选”原则，节选项目两条核心算法主线的实现源码：'
              '其一为 Allan 方差的陀螺噪声分析与 R/Q 映射标定，'
              '其二为带误差上界约束的自适应卡尔曼滤波姿态解算。',
         indent=24, space_after=6)
    para(doc, '覆盖下位机固件（STM32F103 / C）、上位机算法验证程序（Python）'
              '与算法原型校核（MATLAB）三部分；其余工程文件（系统初始化、任务调度、'
              '通信协议、驱动、界面与单元测试等）随件另附完整源码压缩包提交，一致可复现。',
         indent=24, space_after=6)
    para(doc, '注：C# 工业级上位机为 Python 算法的工程化重构，其 Allan 方差与'
              '自适应滤波基准与下列 Python 实现同源同参，故本册不再重复列印。',
         size=10.5, indent=24, space_after=8, color=RGBColor(0x55, 0x55, 0x55))

    head(doc, '一、下位机固件——姿态融合与有界自适应卡尔曼（STM32F103 / C）', 1)
    para(doc, '100 Hz 定时节拍采集 MPU6050 六轴数据；俯仰/横滚由四元数互补滤波融合，'
              '偏航由带误差上界约束的自适应卡尔曼单独解算。',
         indent=24, space_after=8)
    for label, rel, note in [
            ('sensor_fusion.c（Mahony 四元数互补滤波姿态融合）', 'sensor_fusion.c',
             '以单位四元数为姿态载体，用 Mahony 互补滤波融合陀螺积分与加速度计重力参考：'
             '陀螺提供高频角速度积分、加速度计提供低频重力方向，二者误差的叉积经比例增益 '
             'Kp 与积分增益 Ki 反馈修正角速度，抑制陀螺漂移与积分发散。一阶龙格-库塔更新'
             '四元数并归一化，最终解算 roll/pitch/yaw 欧拉角；Kp=8 决定收敛速度，'
             'Ki=0.005 消除稳态漂移。'),
            ('kalman_yaw.c（偏航通道有界自适应卡尔曼滤波）', 'kalman_yaw.c',
             '偏航以磁航向为观测的一维卡尔曼解算：状态为航向角 θ，预测步由陀螺 z 轴角速度'
             '积分推进，更新步以磁航向修正，并对 0°/360° 环绕做归一化。核心是自适应过程'
             '噪声策略（论文式 5.9）：以 10 点加速度模长滑动方差度量运动强度，运动越剧烈'
             'γ 越大、Q=γ·Q_base 越大，即越信任陀螺、越小信任磁航向；γ 上界 beta_max '
             '即为误差上界约束。')]:
        f = os.path.join(FW, rel)
        if os.path.exists(f):
            codefile(doc, f, label)
            codenote(doc, note)

    head(doc, '二、上位机算法验证——Allan 方差与多滤波方法（Python）', 1)
    para(doc, 'Python 版上位机承担标定数据清洗、Allan 方差噪声系数提取与 R/Q 映射，'
              '并实现多种滤波方法（含自适应卡尔曼）的横向对比。',
         indent=24, space_after=8)
    for label, rel, note in [
            (p('analysis', 'allan_variance.py') + '（Allan 方差分析与 R/Q 映射标定）',
             p('analysis', 'allan_variance.py'),
             '实现 Allan 方差分析全流程：按倍频程分箱计算 Allan 标准差 σ(τ)，再分段提取'
             '三项噪声系数——角度随机游走 ARW（τ=1 s 处读取）、零偏不稳定性 BI（σ 最小值）、'
             '速率随机游走 RRW（长 τ 段）；并由 ARW/RRW 经 R=N²/(3600·fs)、Q=K²/(3600·fs) '
             '映射为卡尔曼的测量/过程噪声。detect_bad_frames 实现本项目关键的数据清洗：'
             '剔除 CRC 校验失败与静态零速下幅值超 5 °/s 的坏帧——正是这一步消除了坏帧'
             '对噪声系数的污染。'),
            ('filters.py（八种滤波方法实现，含自适应卡尔曼）', 'filters.py',
             '以统一接口实现 8 种滤波方法（关闭/移动平均/巴特沃斯/中值/指数加权/互补/'
             '卡尔曼/自适应卡尔曼），便于横向对比。卡尔曼类为角度-零偏二状态模型：定常'
             'Q/R 版由 Allan 标定给定；自适应版按最近 20 帧观测方差估计运动强度，动态'
             '放大过程噪声 Q(1,1)，机动时加快跟踪、静止时抑制噪声。FilterManager 为每'
             '通道维护独立实例，支持多通道与在线切换。')]:
        f = os.path.join(UPPC_PY, rel)
        if os.path.exists(f):
            codefile(doc, f, label)
            codenote(doc, note)

    head(doc, '三、算法原型与数值校核（MATLAB）', 1)
    para(doc, 'MATLAB 侧实现自适应卡尔曼滤波原型，用于与固件、上位机实现互为印证。',
         indent=24, space_after=8)
    for label, rel, note in [
            ('adaptive_kalman_filter.m（自适应卡尔曼滤波原型）', 'adaptive_kalman_filter.m',
             '以矩阵形式实现同一自适应卡尔曼模型（状态 x=[角度; 零偏]，A/H/Q/R 标准形式），'
             '用于数值校核与参数整定；其自适应缩放因子与固件 kalman_yaw.c、Python '
             'AdaptiveKalmanFilter 三处实现同源同参、互为印证，保证跨平台结果一致。')]:
        f = os.path.join(UPPC_ML, rel)
        if os.path.exists(f):
            codefile(doc, f, label)
            codenote(doc, note)

    footer_pagenum(doc)
    return doc, '1_核心代码'


# ================================================================ 3 实验数据
def build_data():
    doc = new_doc()
    cover(doc, '支撑性材料（三）：实验数据（图 + 表）')
    page_break(doc)

    head(doc, '试验方案与数据处理说明')
    para(doc, '本册汇总项目全部实物试验的原始数据、统计结果与图形。试验在团队自建实物平台'
              '上完成，传感器为 MPU6050（六轴），采样率 100 Hz；含 1 组 2 h 静态标定'
              '（约 72 万帧）与 110 次实物实验（直线行走偏航 40 次、90° 转弯 40 次、'
              '抗干扰恢复 10 次、Pitch/Roll 通道验证 20 次）。', indent=24, space_after=6)
    para(doc, '数据处理统一采用「路线甲」清洗口径：先剔除 CRC 校验失败与静态零速下角速度'
              '幅值超 5 °/s 的坏帧，再做 Allan 分析与统计；噪声系数由 Allan 方差分段拟合'
              '提取，并经 ARW/RRW 映射为卡尔曼 R/Q。显著性检验采用 t 检验，p<0.05 视为显著。',
         indent=24, space_after=6)
    para(doc, '下列各表、各图均附「解读」，说明其含义与结论，并注明实验条件，'
              '便于评审对照复核；原始 CSV 与处理脚本一并归档，结果可复现。',
         indent=24, space_after=8)

    head(doc, '一、静态标定与噪声建模', 1)
    para(doc, '由 2 h 静态标定数据提取三轴随机噪声系数，并据以标定卡尔曼滤波的'
              '测量/过程噪声，是后续精度提升的基础。', indent=24, space_after=8)
    for k, (idx, cap, note) in enumerate([
            (5, 'MPU6050 陀螺仪 Allan 方差噪声系数（2 h 静态，100 Hz，CRC 坏帧清洗后）',
             '实验条件：2 h 静态、100 Hz、约 72 万帧原始记录，经 CRC 清洗后剔除 65 帧坏帧'
             '（其中 17 帧 CRC 校验失败）。结论：清洗后三轴 ARW 为 Z 0.287、X 0.356、'
             'Y 0.321 °/√h，处于同一量级（0.29~0.36），说明三轴随机噪声相当——此前'
             '「三轴 ARW 相差约 10 倍」是坏帧污染造成的假象。Z 轴的零偏不稳定性'
             '（1.46×10⁻³ °/s）与速率随机游走（0.031 (°/s)/√h）在三轴中最低，即偏航轴'
             '低频漂移与随机游走最小。ARW 决定测量噪声 R、RRW 决定过程噪声 Q，'
             '本表是后续逐轴 R/Q 标定的直接依据。'),
            (6, '卡尔曼滤波参数对比（经验设定 vs. Allan 逐轴映射）',
             '结论：经验默认取 R=0.1、Q=0.001，即 R/Q=100，对应稳态增益 K≈√(Q/R)≈0.1，'
             '意味着几乎不信任加速度计观测、跟踪迟缓。本项目的 Allan 逐轴映射按各轴实测'
             '噪声分配信任权重：X/Y 轴 R/Q 较低（2.20 / 4.34），更信任观测；Z 轴高达 86.4，'
             '更信任陀螺积分。映射依据为 R/Q=(ARW/RRW)²——如 Z 轴 (0.287/0.031)²≈85.7≈86.4。'),
            (7, '滤波方法对比矩阵（自适应机制与上界约束）',
             '说明：横向对比本项目与六种对比方案（经验默认、Allan 固定、纯陀螺积分、'
             'Sage-Husa、IAE、模糊逻辑）及两种经典滤波（巴特沃斯、互补）的 R/Q 设定、'
             '自适应触发机制与上界约束。本项目 C 方案以加速度方差触发自适应、取 β_max=10 '
             '作为误差上界。注：表中 B/SH/IAE/FL 各组的 R 取 1.01×10⁻⁴，为早期标定的'
             '对照基线，与本项目逐轴清洗后值（见表 3-2）不同，此处仅用于横向比较自适应机制。'),
            (8, '上界约束连续谱系（四种约束强度对比）',
             '结论：同一数据下四种上界强度的对比表明，上界严格程度是支配性设计变量——'
             'Sage-Husa 无上界时 Q 膨胀至约 10⁷ 倍基线而发散；IAE（α_max=100）约 43~51 倍'
             '基线，处于激进追踪区；模糊逻辑（β_max=20）约 5~6 倍基线，属适度自适应；'
             '本项目（β_max=10）稳定在约 1 倍基线，位于稳健区。')], 1):
        table(doc, '表 3-%d　%s' % (k, cap), tb_rep(idx))
        codenote(doc, note, tag='解读')

    head(doc, '二、实物实验', 1)
    para(doc, '110 次实物实验覆盖偏航漂移、转弯、抗干扰恢复与 Pitch/Roll 通道验证；'
              '含正面验证（精度显著提升）与反面验证（观测模型失配时滤波失效）两类结论。',
         indent=24, space_after=8)
    for k, (idx, cap, note) in enumerate([
            (11, '实验矩阵总览（合计 110 次实物实验）',
             '说明：五组实验的样本量、数据规模与核心结论总览。实验一为 2 h 静态标定'
             '（约 72 万帧）；实验二~五为实物实验——直线行走偏航 40 次、90° 转弯 40 次、'
             '抗干扰恢复 10 次、Pitch/Roll 通道验证 20 次，合计 110 次。其中实验五为正面'
             '验证（精度显著提升），实验三为反面验证（观测失配时滤波失效）。'),
            (12, '90° 转弯测量批间一致性（40 次）',
             '反面验证：40 次 90° 转弯分四组（各 10 次）。四组 kalman_yaw 终点均值分别为'
             '141.09 / 141.72 / 141.38 / 141.45°，组间差异 < 1°，未检出统计学显著差异'
             '（p>0.05）。原因是仅以加速度计为观测时，偏航通道在物理上不可观——观测模型'
             '失配，任何滤波方案都无法从观测中辨识航向变化。'),
            (13, '抗干扰恢复实验（Q 触发与漂移改善）',
             '结论：静态 30 s 下有界自适应 KF 的角度标准差为 0.097°，而纯陀螺积分漂移达'
             '24.0°，改善约 250 倍；小角度（±30°）0.28°、大角度（±90°）0.34°。扰动恢复'
             '工况触发 Q 自适应（峰值 4.8 倍基线），扰动去除后迅速收敛至 0.13°。'),
            (14, '观测 RMSE 对比（经验 / Allan / Sage-Husa / IAE / 模糊逻辑）',
             '说明：各方案在 Pitch/Roll 通道的观测 RMSE（KF−加速度计）横向对比。IAE 数值'
             '最低（Pitch 0.042 / Roll 0.037），但它工作在新息协方差匹配的激进追踪区'
             '（Q 峰值约 43~51 倍基线）；该指标在结构上奖励「抄观测」，故须与稳健性权衡。'
             '本项目（B/C 方案，Pitch 0.790 / Roll 1.191）在精度与稳健之间取折中。'),
            (15, 'Pitch/Roll 通道 Kalman RMSE 对比（PID 闭环仿真）',
             '正面验证：PID 闭环仿真下，Allan 优化将 Pitch 的 KF RMSE 由经验默认 2.2095° '
             '降至 1.2336°（改善 1.79 倍）、Roll 由 1.3457° 降至 0.5725°（改善 2.35 倍）；'
             '响应指标同步改善（Pitch 0.6319→0.4768、Roll 0.3954→0.2816）。该闭环改善'
             '大于静态通道（§6.5 的 1.58×/1.69×），因动态下增益不对称被放大——说明估计'
             '精度的提升确实能传导到控制层。'),
            (16, '核心实验结果汇总与显著性检验',
             '总结：六维验证结论——① 噪声建模：Allan 方差可定量刻画陀螺随机噪声，R/Q 由'
             '经验 100 逐轴校正为 2.20 / 4.34 / 86.4（X/Y/Z）；② 映射精度：连续—离散相对'
             '误差 98.8%（工程近似式仅在 N≈K 时成立）；③ 正面验证：Allan 映射使 Pitch/Roll '
             'RMSE 显著降至经验默认的 63% / 59%（p<0.001）；④ 反面验证：观测失配时四组'
             '偏航滤波均收敛至约 141°（p>0.05）；⑤ 上界规律：无上界发散、紧上界稳健；'
             '⑥ 物理层解法：增补磁力计后陀螺漂移由 24° 压至 0.097°（约 250 倍）。')], 5):
        table(doc, '表 3-%d　%s' % (k, cap), tb_rep(idx))
        codenote(doc, note, tag='解读')

    page_break(doc)
    head(doc, '三、实验数据图', 1)
    para(doc, '下列图形与上表一一对应，涵盖 Allan 标定、精度对比、可观测性与闭环验证等。',
         indent=24, space_after=8)
    figs = [
        (p(REDRAW, 'P11_Allan曲线_清洗后正确版.png'), 14,
         'MPU6050 Z 轴 2 h 静态 Allan 标准差曲线及分段拟合（清洗后）',
         'Allan 标准差 σ(τ) 随相关时间 τ 的变化曲线。分段斜率分别对应角度随机游走'
         '（-1/2）、零偏不稳定性（平台）、速率随机游走（+1/2）三类噪声：在 τ=1 s 处'
         '读取 ARW=0.287 °/√h，在 σ 最小处读取 BI=1.46×10⁻³ °/s，由长 τ 段拟合得'
         'RRW=0.031 (°/s)/√h。'),
        (p(REDRAW, 'P11_三轴系数表_清洗后正确版.png'), 13,
         '三轴 Allan 噪声系数（清洗后）',
         '三轴 ARW/BI/RRW 对照（清洗后）。三轴 ARW 处于同一量级（0.287~0.356 °/√h），'
         '偏航轴 Z 的 ARW 与 RRW 最低、噪声最有利。'),
        (p(REDRAW, 'P30_ISS增益曲线_清洗后正确版.png'), 14,
         'ISS 稳定性：滤波增益与误差有界性的三区边界',
         '以输入-状态稳定性（ISS）视角给出滤波增益 γ 随 β 的变化及误差有界的三个区制'
         '边界（γ≤4.39 / 4.39~5.12 / >5.12），上确界 sup γ=1+R/Q=5.34（Pitch），'
         '说明自适应上界约束是误差有界的必要条件。'),
        (p(REDRAW, 'P30_上界谱系图_清洗后正确版.png'), 14,
         '上界约束连续谱系（四方同数据对比）',
         '同一数据下四方案对比（Sage-Husa 无上界 / IAE α=100 / FL β=20 / 本项目 β=10）。'
         'Q 峰值倍率随上界收紧而下降（10⁷→43~51→5~6→约 1 倍），印证「上界严格程度是'
         '支配性设计变量」。'),
        (p(REDRAW, 'P17_PitchRoll_RMSE柱_清洗后正确版.png'), 14,
         'Pitch/Roll 通道 RMSE 对比',
         'Allan 映射后 RMSE 显著低于经验默认（Pitch 1.251→0.790、Roll 2.014→1.191，'
         '即降至 63% / 59%），对应表 3-8。'),
        (p(REDRAW, 'P18_可观测性对照_清洗后正确版.png'), 14,
         '偏航通道可观测性对照',
         '说明仅用加速度计观测时偏航不可观、四组方案均无法辨识航向（对应表 3-6，p>0.05）。'),
        (p(REDRAW, 'P20_闭环_清洗后正确版.png'), 14,
         '滤波—控制闭环验证',
         '滤波—控制闭环仿真：Allan 优化使 Pitch/Roll 控制 RMSE 分别改善 1.79 倍 / 2.35 倍'
         '（对应表 3-9），验证估计精度提升可传导至控制层。'),
        (p(REDRAW, 'P29_跨传感器_清洗后正确版.png'), 14,
         '跨传感器泛化验证',
         '在清洗后真实参数下，MPU6050（ARW 0.287）与高精度 ADIS16488 的噪声差约 2 倍'
         '（污染口径下曾误判为约 40 倍），说明 Allan 映射对不同噪声水平的器件具备'
         '一致适用性。'),
        (p(REDRAW, 'P28_统计深度_清洗后正确版.png'), 13,
         '统计深度与显著性检验',
         'Pitch/Roll 提升的统计检验——配对 t 检验（静态 1.58×/1.69×，'
         'p=8.8×10⁻⁶ / 1.1×10⁻⁵；Wilcoxon p=0.002），确保提升非偶然。'),
        (p(REDRAW, 'P28_GUM不确定度_清洗后正确版.png'), 13,
         'GUM 不确定度评定',
         '按 GUM 方法评定 Allan→R/Q 映射的合成与扩展不确定度：Z 轴取 ARW 0.287 / '
         'RRW 0.031（R/Q=85.7），Type B 相对偏差 ARW +17.4% / RRW +3.3%，给出 k=2 的'
         '扩展不确定度。'),
        (p(REDRAW, 'P27_深度学习对比_清洗后正确版.png'), 13,
         '深度学习去噪方法对比',
         '探索性验证——137 参数微 CNN 先提取零偏再入 KF，与 Allan-KF 精度持平'
         '（Allan-KF 1.044 / 0.896，重训后 bias RMSE 0.085 °/s），表明器件噪声较低时'
         '传统自适应 KF 已接近该任务的精度上限。'),
        (p(REDRAW, 'P26_BO消融热图_清洗后正确版.png'), 13,
         '贝叶斯优化消融实验',
         '探索性验证——贝叶斯优化对滤波参数自动整定的消融实验（β*=198.4，改善 12.55%），'
         '用于评估参数寻优的增益空间。'),
        (p(SURVEY_FIG, '图6_跨芯片RQ对比.png'), 13,
         '跨芯片 R/Q 对比',
         '三片同型号 MPU6050 实测算得 R/Q 为 365.9 / 379.9 / 1642.4（CoV 92.1%），'
         '器件间离散显著——说明逐器件 Allan 标定必要，不能跨器件套用。'),
        (p(SURVEY_FIG, '图5_110次实物实验构成.png'), 13,
         '110 次实物实验构成',
         '110 次实物实验的构成分布：直线行走偏航 40、90° 转弯 40、抗干扰恢复 10、'
         'Pitch/Roll 20，对应表 3-5。'),
        (p(SURVEY_FIG, '图7_偏航30s漂移对比.png'), 13,
         '偏航 30 s 漂移对比',
         '偏航通道卡尔曼与纯陀螺积分的漂移对比——有界自适应 KF 标准差 0.097° 对纯陀螺'
         '积分漂移 24.0°，改善约 250 倍。'),
        (p(SURVEY_FIG, '图8_12种降噪方法RMSE.png'), 14,
         '12 种降噪方法 RMSE 对比',
         '12 种降噪方法的 RMSE 横向对比（含本项目自适应卡尔曼及各对比方案），'
         '用作滤波方法选型的依据。'),
        (p(SURVEY_FIG, '图4_Z轴陀螺Allan偏差.png'), 14,
         'Z 轴陀螺 Allan 偏差曲线',
         'Z 轴 Allan 偏差原始曲线，与图 3-1 互为印证。'),
    ]
    for i, (path, w, cap, note) in enumerate(figs, 1):
        if os.path.exists(path):
            fig(doc, path, w, '图 3-%d　%s' % (i, cap))
            codenote(doc, note, tag='解读')

    para(doc, '原始文件：静态实验_全时段_Allan.csv；回放_俯仰动态实验.csv；'
              '实验/实验数据/（含 110 次实物实验原始记录）。', size=10.5,
         space_after=6, color=RGBColor(0x55, 0x55, 0x55))

    page_break(doc)
    head(doc, '四、理论边界与稳健性', 1)
    para(doc, '除实物实验外，本节从理论—数值两侧补充两项边界结论：'
              'R/Q 灵敏度说明映射误差的容差，等效带宽刻画上界对噪声通带的约束。'
              '综合结论：有界自适应在 ISS 视角下满足误差有界（增益上确界 '
              'sup γ = 1 + R/Q = 5.34，Pitch），且性能对 R/Q 映射误差不敏感'
              '（±30% 内恶化 < 5%）；上界 βmax 同时限定稳定性与带宽，'
              '故「上界的严格程度」是支配性设计变量，而非具体触发机制。',
         indent=24, space_after=8)
    theory = [
        (p(REDRAW, 'P31_RQ灵敏度_清洗后正确版.png'), 13,
         'R/Q 映射鲁棒性：RMSE 对 R/Q 失配的敏感性',
         '以逐轴 Allan 最优 R/Q 为中心扫描 R/Q：在 ±30% 映射误差内 RMSE 恶化仅 '
         '+3.7%（Pitch）/ +5.0%（Roll），而经验默认 R/Q=100 使 RMSE 恶化 1.5× / 1.7×。'
         '说明 Allan→R/Q 映射对参数误差稳健；经验默认并非「差一点」，而是量级性失配。'),
        (p(REDRAW, 'P32_KF带宽_清洗后正确版.png'), 11,
         '上界 βmax 即带宽限幅器：KF 等效截止频率随上界的变化',
         '带界自适应的稳态等效为一阶低通，其上界 βmax 直接决定截止频率：'
         'β=1→6.3 Hz、β=10（本项目）→15.8 Hz、β=100→46.4 Hz（逼近奈奎斯特 50 Hz）。'
         '上界过松（发散区）会把带宽推向奈奎斯特、放大噪声——即上界既是稳定性边界，'
         '也是噪声通带的限幅器，与图 3-3 的 ISS 有界性结论一致。'),
    ]
    for i, (path, w, cap, note) in enumerate(theory, 18):
        if os.path.exists(path):
            fig(doc, path, w, '图 3-%d　%s' % (i, cap))
            codenote(doc, note, tag='解读')

    footer_pagenum(doc)
    return doc, '3_实验数据（图+表）'


# ================================================================ 4 设计图纸
def build_drawings():
    doc = new_doc()
    cover(doc, '支撑性材料（四）：设计图纸')
    page_break(doc)

    head(doc, '设计图纸说明')
    para(doc, '本节给出主控最小系统、电源与指示电路、传感器接口电路三部分硬件原理图。',
         indent=24, space_after=8)

    head(doc, '一、硬件原理图', 1)
    para(doc, '硬件系统由主控最小系统、电源与指示电路、传感器接口电路三部分组成，'
              '原理图如下。', indent=24, space_after=8)
    schema = [
        ('硬件原理图_1_主控最小系统.png', '图 4-1　主控最小系统（STM32F103C8T6）',
         'STM32F103C8T6（LQFP48，72 MHz）最小系统，含 8 MHz 外部晶振（HSE）、'
         '上电/手动复位电路、BOOT0/BOOT1 启动选择，以及 VDD/VDDA 去耦网络与 '
         '2×20 扩展接口（J2/J3），引出全部 GPIO 与电源引脚，便于二次开发与调试。'),
        ('硬件原理图_2_电源与指示电路.png', '图 4-2　电源与指示电路',
         '电源分两路：USB 5 V（经 Micro-USB 供 3.3 V 逻辑，F1 自恢复保险 + D1 防反接）'
         '与 7.4 V 锂电池（电机独立供电），两路共地、单点连接。逻辑供电由 AMS1117-3.3 '
         '线性稳压得到 +3V3；另含电源指示灯与由 PC13 驱动的状态指示灯（低电平点亮）。'),
        ('硬件原理图_3_传感器接口电路.png', '图 4-3　传感器接口电路（MPU6050 / HMC5883L）',
         'MPU6050 与 HMC5883L 集成于 GY-87 组合模块，二者共用 I2C1 总线'
         '（PB6=SCL、PB7=SDA，100 kHz 标准模式，总线上拉 4.7 kΩ）。'
         'MPU6050 的 AD0 接地设定地址 0x68，HMC5883L 固定地址 0x1E，'
         '3.3 V 逻辑可与主控直连；该总线是姿态解算的唯一观测输入。'),
    ]
    for fn, cap, note in schema:
        fp = os.path.join(HW, fn)
        if os.path.exists(fp):
            fig(doc, fp, 15, cap)
            codenote(doc, note, tag='说明')

    footer_pagenum(doc)
    return doc, '4_设计图纸'


# ================================================================ 5 实物照片
def build_photos():
    doc = new_doc()
    cover(doc, '支撑性材料（五）：实物照片')
    page_break(doc)

    head(doc, '实物平台照片说明')
    para(doc, '本册收录团队自建实物平台的实物照片，涵盖整机外形、底盘轮系、'
              '电源与主控布局、电子系统走线四个方面，均为静物实拍，'
              '用以佐证系统硬件的真实可运行性。实物平台为四轮驱动差速小车：'
              '黑色双层多孔亚克力底盘经黄铜铜柱支撑，下层安装四只编码器减速电机'
              '与橡胶车轮，上层承载 7.4 V 锂电池、STM32 主控与 MPU6050 惯性传感器模块，'
              '并经 USB 转 TTL 模块与上位机串口通信。', indent=24, space_after=10)

    shots = [
        (p(SUB_ASSETS, "实物照片", "整机图_横版16x9.jpg"), 13,
         '图 5-1　实物平台整机（俯视全貌）',
         '四轮驱动移动平台俯视全貌：黑色多孔亚克力底盘经金属铜柱叠成双层结构，'
         '上层安置电池与电子系统，下层固定电机与车轮；'
         '多孔板与标准螺孔便于模块扩展与位置调整，是整机的机械基础。'),
        (p(OUT_DIR, "实物图", "9debf6aafd65b1f93dccabcbf133ff21.jpg"), 13,
         '图 5-2　底盘与轮系结构（侧视）',
         '侧视可清晰看到双层底盘与四轮轮系的空间关系：上下层由铜柱连接，'
         '下层安装减速电机与橡胶车轮，上层以白色定位块固定传感器与主控模块，'
         '各模块之间由杜邦线互连、线束集中收拢于一侧，走线规整。'),
        (p(OUT_DIR, "实物图", "dee80f2b120de67672d4bb3089dfad1e.jpg"), 13,
         '图 5-3　上层电源与主控（前视）',
         '前视可见上层承载的 7.4 V（2S）锂电池与主控电路：电池经绑带固定于'
         '多孔亚克力板中央并置于主控之上，其下方为 STM32 主控与传感器模块，'
         '构成移动机器人姿态测量与控制的硬件核心。'),
        (p(OUT_DIR, "实物图", "e3bbcd8d62dc1313053b84a3bebb16d0.jpg"), 13,
         '图 5-4　电子系统布局（俯视）',
         '俯视电子系统布局：7.4 V 锂电池供电，面包板上布置 STM32 最小系统'
         '与 MPU6050 惯性传感器模块，右侧 USB 转 TTL 模块用于与上位机的串口通信；'
         '各模块按设计图纸中的接口与引脚分配连接，可对照图 4-1～图 4-3 的硬件原理图。'),
    ]
    for fp, w, cap, note in shots:
        if os.path.exists(fp):
            fig(doc, fp, w, cap)
            codenote(doc, note, tag='说明')

    footer_pagenum(doc)
    return doc, '5_实物照片'


# ================================================================ 6 其他
def build_other():
    doc = new_doc()
    cover(doc, '支撑性材料（六）：其他材料')
    page_break(doc)

    head(doc, '其他材料说明')
    para(doc, '本节收录反映项目实践过程与成果的其他材料，分五部分，各项均附简要说明，'
              '便于评审快速了解项目的工程实现与产出。', indent=24, space_after=6)

    head(doc, '一、论文与知识产权成果', 1)
    para(doc, '项目成果已形成期刊论文与本科毕业论文各一篇，均围绕 MEMS 陀螺仪的'
              'Allan 方差噪声建模与自适应滤波性能边界展开，如下表。',
         indent=24, space_after=8)
    papers = drop_last_col(tb(23))
    for _row in papers:
        if _row and _row[0].strip().startswith('本科毕业论文'):
            _row[1] = ('基于 Allan 方差的 MEMS 陀螺仪噪声分析与自适应卡尔曼滤波'
                       '在移动机器人姿态控制中的应用')
    table(doc, '表 6-1　论文与成果清单', papers)

    head(doc, '二、软件与代码资产', 1)
    para(doc, '项目以 C / Python / MATLAB / C# 四种技术栈实现，'
              '涵盖下位机固件、三版上位机、实验与分析脚本及工具链，'
              '各模块的技术栈与规模特征如下。', indent=24, space_after=8)
    table(doc, '表 6-2　软件与代码模块清单', drop_last_col(tb(24)))

    page_break(doc)
    head(doc, '三、软件工程化与自动化测试', 1)
    para(doc, 'C# 工业级上位机按工业软件规范实现：MVVM 分层、可替换的串口抽象、'
              '命令行批处理与自动化测试，并以持续集成保证每次提交可构建、可回归。'
              '工程化要素汇总如下。', indent=24, space_after=8)
    table(doc, '表 6-3　C# 上位机工程化要素', [
        ['维度', '实现', '说明'],
        ['架构模式', 'MVVM',
         'ViewModels / Dialogs 与界面分离；Core 承载纯逻辑（Analysis / Filters / Fusion / Protocol / Reporting / Serial）'],
        ['自动化测试', '45 项 xUnit',
         '11 个测试类覆盖协议解析、滤波、Allan、FDD、报告、CLI 与串口线程'],
        ['持续集成', 'GitHub Actions',
         'push / PR 自动构建并运行测试（.github/workflows/dotnet.yml，windows-latest，.NET 10）'],
        ['命令行批处理', '8 个子命令',
         '--allan / --fdd / --filter-compare / --cross-validate / --benchmark / --report / --list / --adaptive-compare，结果导出 JSON / Markdown'],
        ['报告生成', 'Markdown', '一条命令由 CSV 生成含跨设备 Allan 对比的分析报告'],
        ['故障检测', 'FDD', '频域分解的模态识别（Core/Analysis/Fdd.cs）'],
        ['串口抽象', 'ISerialStream', '串口可替换，便于数据回放与单元测试'],
        ['发布方式', '单文件', 'dotnet publish -p:PublishSingleFile=true，免安装运行'],
    ])
    codenote(doc, '上述测试与持续集成保证算法改动可回归——协议解析、滤波、Allan、'
                  'FDD 与报告生成均有单元测试兜底；命令行接口使分析流程可脱离 GUI '
                  '批量化运行，便于结果复现与二次开发。', tag='说明')

    page_break(doc)
    head(doc, '四、主要成果指标汇总', 1)
    para(doc, '项目核心成果指标汇总如下（路线甲清洗后口径），'
              '涵盖 Allan 标定、逐轴 R/Q、映射精度、'
              'Pitch/Roll 与偏航通道验证、九轴改善及代码规模。',
         indent=24, space_after=8)
    table(doc, '表 6-4　主要成果指标汇总（路线甲清洗后口径）', metrics_table())

    codenote(doc, '在噪声建模与参数标定层面：以 2 小时、100 Hz 静态数据（约 72 万帧）'
                  '完成 Allan 方差标定，将陀螺随机噪声分解为角度随机游走（ARW）、'
                  '零偏不稳定性（BI）与速率随机游走（RRW）三项，并据此把滤波参数 '
                  'R/Q 由经验默认的 100 逐轴校正为 2.20 / 4.34 / 86.4（X / Y / Z）。',
             tag='解读')
    codenote(doc, '在状态估计与验证层面：Allan 映射使 Pitch / Roll 通道的卡尔曼滤波 '
                  'RMSE 降至经验默认的 63% / 59%（改善 1.58~1.69 倍，p < 0.001）；'
                  '偏航通道因仅以加速度计为观测、航向不可观，四组滤波方案均无法辨识'
                  '航向变化（组间 p > 0.05），据此定位为观测模型物理失配，'
                  '并给出增补磁力计的物理层解法。', tag='解读')
    codenote(doc, '在方法对比与工程稳健性层面：无上界的 Sage-Husa 自适应在扰动下 Q '
                  '膨胀至约 10⁷ 倍基线并发散，IAE（α_max = 100）与模糊逻辑'
                  '（β_max = 20）分别约为 43~51 倍、5~6 倍基线，本项目有界自适应'
                  '（β_max = 10）稳定在约 1 倍基线，印证「自适应上界严格程度是'
                  '支配性设计变量」。', tag='解读')
    codenote(doc, '在闭环传递层面：增补磁力计的九轴方案将陀螺积分漂移的 24° 压至 '
                  '0.097°（约 250 倍）；闭环 PID 仿真显示估计精度提升可传导至控制层，'
                  'KF RMSE 改善 1.79~2.35 倍，印证技术路线可端到端落地。', tag='解读')

    head(doc, '项目规模与工作量', 2)
    table(doc, '表 6-5　项目规模与工作量', [
        ['维度', '规模 / 数量', '说明'],
        ['实验总数', '110 次', '直线 40 + 转弯 40 + 抗干扰 10 + 姿态 20'],
        ['标定数据量', '约 72 万帧', '2 小时静态采集，100 Hz'],
        ['软件代码', '约 2.9 万行', 'C / Python / MATLAB / C# 四技术栈'],
        ['上位机版本', '3 个', 'PyQt5 / .NET MVVM / App Designer'],
        ['论文成果', '2 篇', '期刊论文 1 + 本科毕业论文 1'],
        ['支撑材料', '6 分册', '代码/报告/数据/图纸/照片/其他'],
    ])

    h7 = head(doc, '五、创新点提炼（一页纸）', 1)
    h7.paragraph_format.page_break_before = True
    para(doc, '本项目围绕「噪声建模—状态估计—姿态控制」主线，形成三项可复现、'
              '有实物测试支撑的创新点，均具备「理论—仿真—实测」三重证据，如下表。',
         indent=24, space_after=8)
    table(doc, '表 6-6　三大创新点', [
        ['创新点', '内涵', '关键证据'],
        ['① 逐器件 Allan→R/Q 映射',
         '以 Allan 方差分解 ARW / BI / RRW，建立 ARW→R、RRW→Q 的逐器件参数映射，'
         '取代缺乏依据的经验 R/Q=100',
         '逐轴 R/Q 由 100 校正为 2.20 / 4.34 / 86.4；三片同型号器件 R/Q 离散 '
         'CoV 92.1%，证明必须逐器件标定'],
        ['② 有界自适应卡尔曼滤波',
         '为自适应过程噪声 Q 设硬上界 βmax，从 ISS 视角保证误差有界；'
         '上界的严格程度、而非具体触发机制，决定性能',
         '无上界 Sage-Husa 在扰动下 Q 膨胀约 10⁷ 倍并发散；本项目 βmax=10 稳定于'
         '约 1 倍基线；增益上确界 sup γ = 1 + R/Q = 5.34'],
        ['③ 可观测性驱动的传感器选型',
         '证明仅用加速度计观测时偏航通道不可观，据此增补磁力计构成九轴互补观测',
         '四组偏航滤波终点均收敛至约 141°（p>0.05）；九轴后陀螺积分漂移由 '
         '24° 压至 0.097°（约 250×）'],
    ])
    head(doc, '相对经验基线的量化收益', 2)
    table(doc, '表 6-7　三项创新相对经验 / 常规做法的量化收益', [
        ['环节', '经验 / 常规做法', '本项目做法', '量化收益'],
        ['噪声参数 R/Q', '经验默认 R/Q = 100（手册取值或试凑）',
         '逐器件 Allan 映射：2.20 / 4.34 / 86.4',
         'Pitch / Roll 的 KF RMSE 降至 63% / 59%（改善 1.58~1.69 倍，p < 0.001）'],
        ['自适应过程噪声上界', '无上界 Sage-Husa（或凭经验截断）',
         'ISS 推导的硬上界 βmax = 10',
         '由约 10⁷ 倍基线的 Q 膨胀发散，收敛至约 1 倍基线的稳定估计'],
        ['偏航通道观测量', '沿用加速度计单观测',
         '经能观性分析增补磁力计，构成九轴互补观测',
         '陀螺积分漂移由 24° 压至 0.097°（约 250 倍）'],
        ['性能验证方式', '单次仿真或定性观察',
         '110 次实物实验 + 组间统计检验',
         '改善具统计显著性（p < 0.001），结果可复现、可回归'],
    ])
    codenote(doc, '小结：三项创新分别落在「噪声建模—状态估计—传感器配置」三个层次，'
                  '共同支撑「先精确建模、再自适应滤波、最后稳定控制」的工程路线。'
                  '上表进一步给出相对经验基线的量化增量：RMSE 降约 37%、'
                  '避免约 10⁷ 倍发散、漂移压制约 250 倍，可见收益并非「好一点」，'
                  '而是量级性的，且均经实物实验端到端验证可落地。', tag='解读')

    footer_pagenum(doc)
    return doc, '6_其他材料'


# ---------------------------------------------------------------- 总说明书
def build_manual():
    doc = new_doc()
    cover(doc, '总说明书')
    page_break(doc)

    head(doc, '一、本说明书与材料体系', 1)
    para(doc, '本说明书是「行稳致远——基于 MEMS 陀螺仪的移动机器人姿态控制」'
              '项目支撑性材料的总导引，用于说明六册材料的构成、阅读顺序'
              '与相互引用关系，便于评审快速定位所需证据。',
         indent=24, space_after=8)
    para(doc, '全部材料围绕「噪声建模—状态估计—姿态控制」这一主线组织，'
              '从理论推导、数值仿真到实物实验构成完整证据链：Allan 方差给出'
              '陀螺随机噪声模型，据此确定滤波参数并设计有界自适应卡尔曼滤波，'
              '最后经移动机器人实物平台端到端验证。', indent=24, space_after=8)

    head(doc, '二、材料总览', 1)
    table(doc, '表 1　六册支撑性材料总览', [
        ['分册', '主题', '页数', '主要内容'],
        ['1_核心代码', '核心源码摘录', '14',
         '下位机固件（STM32F103）、Python 算法验证、MATLAB 数值原型三段核心源码'],
        ['2_研究报告', '技术研究报告', '56',
         '项目概述、系统总体设计、两项关键技术、系统实现、八组实验与结果分析、结论'
         '（含目录与附录）'],
        ['3_实验数据（图+表）', '实验结果册', '15',
         '10 张数据表 + 19 张图表，覆盖静态标定、实物实验、数据图与理论边界'],
        ['4_设计图纸', '硬件原理图', '4',
         '主控最小系统、电源与指示电路、传感器接口电路 3 张原理图（带边框）'],
        ['5_实物照片', '实物影像', '3',
         '实物平台整机、底盘轮系、上层电源主控与电子系统布局共 4 张照片'],
        ['6_其他材料', '补充佐证', '5',
         '成果与代码清单、工程化与测试证据、指标汇总、创新点提炼'],
    ])

    head(doc, '三、阅读导引', 1)
    para(doc, '六册材料相互印证，可按下列建议入口按需查阅。', indent=24, space_after=8)
    table(doc, '表 2　按阅读目的快速导读', [
        ['阅读目的', '建议入口'],
        ['5 分钟了解创新点', '6_其他材料 §五　创新点提炼（一页纸）'],
        ['复核实验结果', '3_实验数据（图+表）　图 3-1~3-19、表 3-1~3-10'],
        ['通读技术全貌', '2_研究报告　一~七章'],
        ['核验源码实现', '1_核心代码；6_其他材料 §二　软件与代码资产'],
        ['核验硬件与实物', '4_设计图纸；5_实物照片'],
        ['了解工程化与测试', '6_其他材料 §三　软件工程化与自动化测试'],
    ])

    head(doc, '四、各分册内容详解', 1)

    head(doc, '1_核心代码（14 页）', 2)
    para(doc, '按「下位机—上位机—原型」三段摘录核心源码，每段前以「讲解」'
              '说明算法的工程取向：', indent=24, space_after=4)
    para(doc, '· 下位机固件（STM32F103 / FreeRTOS）：sensor_fusion.c（Mahony '
              '四元数互补滤波姿态融合）、kalman_yaw.c（偏航通道有界自适应卡尔曼滤波）。',
         indent=24, space_after=4)
    para(doc, '· 上位机算法验证（Python）：analysis/allan_variance.py（Allan 方差'
              '分析与 R/Q 映射标定）、filters.py（八种滤波方法，含自适应卡尔曼）。',
         indent=24, space_after=4)
    para(doc, '· 算法原型与数值校核（MATLAB）：adaptive_kalman_filter.m。',
         indent=24, space_after=8)

    head(doc, '2_研究报告（56 页）', 2)
    para(doc, '项目技术主报告，含目录与附录，共七章：一、项目概述；'
              '二、系统总体设计；三、关键技术（一）：Allan 方差噪声建模与'
              '滤波参数的工程映射；四、关键技术（二）：有界自适应卡尔曼滤波与'
              '上界约束连续谱系；五、系统实现；六、实验与结果分析（八组实验 '
              '6.1~6.10）；七、结论与展望。', indent=24, space_after=8)

    head(doc, '3_实验数据（图+表）（15 页）', 2)
    para(doc, '项目全部实验数据的图表汇编，分四部分：一、静态标定与噪声建模'
              '（表 3-1~3-4）；二、实物实验（表 3-5~3-10，合计 110 次）；'
              '三、实验数据图（图 3-1~3-17）；四、理论边界与稳健性'
              '（图 3-18 R/Q 映射鲁棒性、图 3-19 上界即带宽限幅器）。',
         indent=24, space_after=8)

    head(doc, '4_设计图纸（4 页）', 2)
    para(doc, '硬件原理图（带边框）：图 4-1 主控最小系统、图 4-2 电源与指示电路、'
              '图 4-3 传感器接口电路（MPU6050 / HMC5883L）。', indent=24, space_after=8)

    head(doc, '5_实物照片（3 页）', 2)
    para(doc, '图 5-1 实物平台整机（俯视全貌）、图 5-2 底盘与轮系结构（侧视）、'
              '图 5-3 上层电源与主控（前视）、图 5-4 电子系统布局（俯视）。',
         indent=24, space_after=8)

    head(doc, '6_其他材料（5 页）', 2)
    para(doc, '补充佐证材料，共五部分：一、论文与知识产权成果（表 6-1）；'
              '二、软件与代码资产（表 6-2）；三、软件工程化与自动化测试'
              '（表 6-3）；四、主要成果指标汇总（表 6-4、表 6-5）；'
              '五、创新点提炼（表 6-6、表 6-7）。', indent=24, space_after=8)

    footer_pagenum(doc)
    return doc, '总说明书'


# ---------------------------------------------------------------- export
def export_pdf(docx_path, pdf_path):
    import win32com.client as win32
    app = win32.DispatchEx('Word.Application')
    app.Visible = False
    app.DisplayAlerts = 0
    d = app.Documents.Open(docx_path)
    try:
        for i in range(1, d.StoryRanges.Count + 1):
            try:
                d.StoryRanges(i).Fields.Update()
            except Exception:
                pass
        d.Fields.Update()
        d.Repaginate()
        d.ExportAsFixedFormat(pdf_path, 17)
    finally:
        d.Close(False)
        app.Quit()


def build_all():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(WORK, exist_ok=True)

    builders = [build_code, build_data, build_drawings, build_photos, build_other]
    for b in builders:
        doc, name = b()
        dx = os.path.join(WORK, name + '.docx')
        doc.save(dx)
        px = os.path.join(OUT_DIR, name + '.pdf')
        export_pdf(dx, px)
        print('OK  %s  (%.2f MB)' % (os.path.basename(px),
                                     os.path.getsize(px) / 1e6))

    # 2 研究报告 = 直接复制现成 PDF
    dst = os.path.join(OUT_DIR, '2_研究报告.pdf')
    shutil.copyfile(REPORT_PDF, dst)
    print('OK  2_研究报告.pdf  (%.2f MB)' % (os.path.getsize(dst) / 1e6))
    print('\n全部完成 ->', OUT_DIR)


if __name__ == '__main__':
    build_all()
