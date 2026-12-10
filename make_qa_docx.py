# -*- coding: utf-8 -*-
"""生成：① 开题答辩问答准备 ② 陈述稿 A4 两栏单页版（桌面）"""
import os

from docx import Document
from docx.enum.section import WD_SECTION
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

DESK = os.path.join(os.path.expanduser("~"), "Desktop")

# ---------------------------------------------------------------- 问答内容
MUST = [
    ("你的题目为什么和 PPT 上不一样？",
     "之前有的版本封面为排版做过简写，今天这版已用完整题目《基于Allan方差的MEMS陀螺仪噪声分析与自适应卡尔曼滤波在移动机器人姿态控制中的应用》，"
     "以任务书和开题报告为准；课题包含四轮差速平台实物实验。"),
    ("工作量是不是太大，能完成吗？",
     "按“主线保底、拓展取舍”推进。主线是 Allan 标定、Q/R 映射、有界自适应和四轮平台三通道实验；"
     "深度学习、贝叶斯优化、多芯片交叉验证作为拓展，进度紧优先保主线。"),
    ("核心创新点是什么？",
     "三点：逐轴建立 ARW→R、RRW→Q 工程映射；给自适应 Q 加硬上界并用 ISS 给出上界判据；"
     "用三通道实物实验和统一对比界定适用边界。不宣称提出全新算法，重在工程映射、稳定性判据和实验验证。"),
    ("是不是比赛做过的内容？",
     "比赛是前期基础，做过 MPU6050 采集、Allan 初步分析和滤波调试；毕设做系统化增量：逐轴映射、ISS 判据、"
     "三通道实物实验、磁力计九轴融合和多方法统一对比，最终以毕设数据为准。"),
    ("Python 仿真做什么？",
     "生成已知噪声系数和带真值的姿态数据，验证 Allan 程序；同数据对比多种滤波；数值验证 ISS 上界和贝叶斯优化；"
     "给实物实验定初值和边界，最终以实物为准。"),
    ("Allan 只测 2 小时够吗？",
     "2 小时是初步方案，会根据 Allan 曲线拐点延长到 4—8 小时或多批次重复；恒温静止、剔除预热段、去均值、处理野值，"
     "并用 Welch 谱互验证。"),
    ("ARW→R、RRW→Q 依据是什么？",
     "按离散卡尔曼滤波中噪声方差与采样时间的关系逐轴换算，给参数物理整定依据；这是工程映射，不是唯一精确模型，"
     "最终用实验对比经验默认值。"),
    ("自适应 Q 的上界怎么取，ISS 怎么证明？",
     "用加速度幅值滑动方差检测运动强度，在线调整 Q 并设硬上界；把检测误差和模型失配视为有界输入，"
     "导出保守上界和增益裕度推荐值，仿真扫描加实物验证不发散和精度收益。"),
    ("和 Sage-Husa、IAE、模糊自适应对比公平吗？",
     "同数据、同初值、同采样率、同调参预算、同评价指标，用 RMSE、最大误差、漂移和配对 t 检验，报告效应量；"
     "目的是看触发机制和上界宽窄的影响，不追求单方面赢。"),
    ("偏航通道为什么要加磁力计？",
     "加速度计测重力方向，水平面无法观测绕 Z 轴旋转，偏航原理上不可观测，纯陀螺积分会漂移；"
     "磁力计提供航向观测，但要做椭球校准、磁异常检测和动态降权。"),
    ("深度学习对比会不会偏离课题？",
     "是拓展对比，不是核心依赖。用统一数据集和指标，带真值基准和“均值记忆”作弊基线，检验降噪真实性；"
     "进度紧优先主线，深度学习只评估轻量模型可行性。"),
    ("RMSE 降 30% 能保证吗？",
     "是预期目标，不是保证。通过 Allan 映射和有界自适应争取，最终以实测为准；若达不到，会分析原因并给出适用边界，"
     "论文如实报告。"),
]

MODULES = [
    ("A. 选题与背景", [
        ("为什么选 MPU6050，不选更高精度 IMU？",
         "面向低成本移动机器人场景，MPU6050 有代表性；课题目标是用算法补偿缩小与高端器件差距，不是追求高端硬件。"),
        ("这个课题的工程意义是什么？",
         "把滤波参数从经验试凑变成可标定、可复现，降低调参成本和发散风险，对仓储 AGV、校园配送等低成本场景有参考价值。"),
        ("单通道结论为什么不能推广到三通道？",
         "Pitch/Roll 有重力观测，偏航没有绝对航向观测，可观测性不同；所以要做三通道实验界定边界，不能拿一个通道的结论套全部。"),
    ]),
    ("B. Allan 方差与标定", [
        ("Allan 方差能分离哪些噪声？",
         "主要提取角度随机游走 ARW、零偏不稳定性 BI、速率随机游走 RRW，分别对应不同相关时间的斜率段。"),
        ("2 小时数据 RRW 能辨识出来吗？",
         "RRW 在长相关时间才明显，2 小时可能只覆盖短中段；计划延长采集或多批次，Welch 谱互验证；"
         "若 RRW 不可辨识，采用保守取值并在论文说明不确定性。"),
        ("温度漂移怎么处理？",
         "恒温静止标定、实验前预热、记录温度；温漂作为误差源讨论，必要时做短时零偏在线估计，不展开复杂温控。"),
        ("Allan 曲线拟合不好怎么办？",
         "多批次采集、延长时长、分段拟合给置信区间、Welch 谱互验证；仍不稳定就用保守系数并说明适用条件。"),
    ]),
    ("C. 卡尔曼滤波与映射", [
        ("卡尔曼状态量是什么？",
         "姿态角和陀螺零偏，观测量是加速度计解算的倾角和磁力计航向；Pitch/Roll 可用误差状态卡尔曼，九轴可用 EKF 扩展。"),
        ("Q/R 怎么离散化？",
         "按采样时间 Ts，ARW 对应量测噪声 R，RRW 对应过程噪声 Q，逐轴计算；映射给初值，实验再调整。"),
        ("为什么不用互补滤波或 Madgwick？",
         "互补滤波作为下位机基础解算和对照；卡尔曼能融合噪声统计和零偏估计，便于 Allan 参数映射和自适应 Q 研究。"),
        ("自适应触发误判怎么办？",
         "滑动方差加阈值滞回和上界约束，避免频繁切换；与 IAE、Sage-Husa 对比验证触发合理性。"),
        ("如果效果不如 Sage-Husa 怎么办？",
         "论文如实报告；价值在于给出上界判据和适用边界，找到何时有界自适应更稳、何时 Sage-Husa 更优。"),
    ]),
    ("D. 实物实验", [
        ("四轮差速平台实验怎么做？",
         "直线偏移、90° 转弯、抗干扰恢复、Pitch/Roll 桌面倾斜四组；比较默认参数、Allan 固定、Allan 自适应和纯陀螺积分，"
         "指标 RMSE、最大误差、漂移、恢复时间，配对 t 检验。"),
        ("实物真值从哪来？",
         "仿真有精确真值；实物以相对指标和重复性为主，桌面倾斜用角度基准，航向用磁力计校准后参考或多传感器交叉；"
         "没有绝对真值时看漂移和重复性。"),
        ("磁力计受干扰怎么办？",
         "椭球校准、磁异常检测、限幅和动态降权；干扰严重时退化为六轴，论文说明局限。"),
        ("采样率 100 Hz 够吗？",
         "姿态控制 100 Hz 够用，MPU6050 可配 DLPF；Allan 静态采集可用原始速率或更高采样，注意带宽影响。"),
    ]),
    ("E. 拓展与进度", [
        ("贝叶斯优化和多芯片交叉验证有必要吗？",
         "作为拓展验证参数自动标定和器件差异管理；进度紧可缩减为单芯片加参数敏感性分析，主线不受影响。"),
        ("中期检查前完成什么？",
         "采集平台、Allan 标定、Q/R 映射、滤波器仿真和部分实物实验，中期有数据可展示。"),
        ("最大风险是什么？",
         "Allan 长相关噪声辨识、磁干扰、实物真值和进度；应对是延长采集/多批次、校准降权、仿真真值加相对指标、主线保底拓展取舍。"),
        ("论文重复率和 AI 查重怎么办？",
         "按学校要求重复率 ≤30%、AI 查重 ≤30%；独立写作、规范引用、数据自采、代码图表自制，定稿前自查。"),
    ]),
]

FALLBACK = [
    "“这个问题我目前考虑还不够深入，初步思路是……，后续会补充验证。”",
    "“这部分我会在导师指导下进一步细化，目前先保证主线方案可行。”",
    "“您提的这一点很关键，我记下来，开题后会在方案里补充。”",
]

DONT = [
    "不要说“保证完成 110 次实验、12 种方法全部做完”。",
    "不要说“比赛已经做完了，毕设直接写论文”。",
    "不要说“Allan 方差很简单，2 小时肯定够”。",
    "不要说“我的方法一定比 Sage-Husa 好”。",
    "不要说“深度学习是核心”。",
    "不要和老师争“这个不重要”。",
]

# ---------------------------------------------------------------- 陈述稿（两栏）
SHORT = [
    ("封面", "各位老师好，我是机械电子工程 23 机电工程 1 班的邢栋，指导教师张培老师。题目是《基于Allan方差的MEMS陀螺仪噪声分析与自适应卡尔曼滤波在移动机器人姿态控制中的应用》；"
            "之前有的版本封面做过简写，今天这版用完整题目。"),
    ("2 背景", "MPU6050 这类六轴 IMU 便宜、体积小，是低成本移动机器人姿态估计的主流；但角速度必须积分才得到角度，"
              "零偏和噪声不断累积，航向误差近似线性发散。卡尔曼滤波是常用手段，可 Q、R 长期靠经验试凑——"
              "厂商只给零偏和噪声的粗略指标，不给 ARW、RRW 系数，参数不可复现。本课题的目标是让 Q/R 可标定、可追溯："
              "用 2 小时静态数据的 Allan 方差分离噪声，按 ARW→R、RRW→Q 逐轴映射，再给自适应 Q 加硬上界、用 ISS 给出解析式。"),
    ("3–4 现状", "国外 Allan 方差已是 IEEE 标准方法，El-Sheimy 等给出由噪声系数推算参数的思路，Sage-Husa 族与强跟踪做在线整定；"
                "国内杨松涛、王洪志、李文华等做噪声表征与补偿。产业上国产器件已在中低端替代，算法层面国内外基本同步。"),
    ("5 缺口", "三条路线已成型，但留三个缺口：噪声系数到 R/Q 的映射缺失、自适应 Q 的紧上界没有判据、实物平台的适用边界未界定。"
              "核心问题就是：参数怎么定、边界在哪里。"),
    ("6 思考", "三点认识：噪声是可定价的信息；滤波参数是信任的分配，Q/R 决定信模型还是信观测；好看的指标不等于正确的方法。"
              "所以顺序是：先改善观测，再改算法，最后调参数。"),
    ("7 内容", "研究内容五层：采集平台、Allan 标定与映射、有界自适应滤波、三通道实物实验、拓展与准则。"
              "五层互为输入：标定给参数，参数驱动算法，算法由实验检验。"),
    ("8 路线", "技术路线是闭环：Allan 标定拿到 ARW、BI、RRW；逐轴映射出 R/Q；设计有界自适应并用 ISS 证明；"
              "四组对比实验配配对 t 检验；最后做磁力计、12 种方法、贝叶斯与多芯片验证。"),
    ("9 方案", "系统三层：数据源层 STM32 加 MPU6050 与 GY-87 磁力计；链路层 USART1，460800 波特，20 字节原始帧加 CRC16；"
              "应用层做监测、回放与滤波对比。"),
    ("10 条件", "现有条件：硬件齐全，软件有 Keil、Python、MATLAB，已完成静态采集与 Allan 初步分析，具备三通道实验条件。"),
    ("11 成果", "成果对任务书四条：论文 1 套，RMSE 目标降 30% 以上；采集与 Allan 程序 1 套；滤波程序 1 套；实验系统 1 套。"
               "进度 12 月开题、1 到 3 月主攻、4 月中期、6 月答辩，推进原则是主线保底、拓展取舍。"),
    ("12–13", "参考文献 23 篇，外文满足要求。汇报完毕，请各位老师批评指正，谢谢！"),
]


def set_columns(section, num=2, space=400):
    sect_pr = section._sectPr
    cols = sect_pr.find(qn("w:cols"))
    if cols is None:
        cols = OxmlElement("w:cols")
        sect_pr.append(cols)
    cols.set(qn("w:num"), str(num))
    cols.set(qn("w:space"), str(space))
    cols.set(qn("w:equalWidth"), "1")


def build_qa(path):
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "微软雅黑"
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    s = doc.sections[0]
    s.left_margin = s.right_margin = Cm(1.9)
    s.top_margin = s.bottom_margin = Cm(1.7)

    p = doc.add_paragraph()
    r = p.add_run("开题答辩问答准备")
    r.font.size = Pt(19)
    r.font.bold = True
    p = doc.add_paragraph()
    r = p.add_run("邢栋 · 23 机电工程（本）1 班 · 23394010126 · 指导教师 张培")
    r.font.size = Pt(9.5)
    r.font.color.rgb = RGBColor(0x59, 0x59, 0x59)
    p = doc.add_paragraph()
    r = p.add_run("用法：优先背第一节的 12 问；第二节了解即可，被问到能接上。每答按“结论 → 依据 → 边界 → 后续”说，不要背全文，一题控制在 30–45 秒。")
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x80, 0x80, 0x80)

    def head(text, size=13):
        q = doc.add_paragraph()
        q.paragraph_format.space_before = Pt(10)
        q.paragraph_format.space_after = Pt(2)
        rr = q.add_run(text)
        rr.font.size = Pt(size)
        rr.font.bold = True
        rr.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)

    def qa(i, q, a, size=10):
        p1 = doc.add_paragraph()
        p1.paragraph_format.space_after = Pt(1)
        r1 = p1.add_run("Q%d  %s" % (i, q))
        r1.font.size = Pt(size + 0.5)
        r1.font.bold = True
        p2 = doc.add_paragraph()
        p2.paragraph_format.left_indent = Pt(16)
        p2.paragraph_format.space_after = Pt(5)
        p2.paragraph_format.line_spacing = 1.3
        r2 = p2.add_run("答：" + a)
        r2.font.size = Pt(size)

    head("一、必背 12 问")
    for i, (q, a) in enumerate(MUST, 1):
        qa(i, q, a)

    head("二、分模块追问（了解即可）")
    n = 13
    for mod, items in MODULES:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(1)
        rr = p.add_run(mod)
        rr.font.size = Pt(10.5)
        rr.font.bold = True
        rr.font.color.rgb = RGBColor(0x33, 0x33, 0x33)
        for q, a in items:
            qa(n, q, a, size=9.5)
            n += 1

    head("三、被问住时的兜底三句")
    for t in FALLBACK:
        p = doc.add_paragraph(t, style="List Bullet")
        for r in p.runs:
            r.font.size = Pt(10)

    head("四、答辩时不要说的话")
    for t in DONT:
        p = doc.add_paragraph(t, style="List Bullet")
        for r in p.runs:
            r.font.size = Pt(10)

    head("五、一句话总结")
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.35
    r = p.add_run("必背 12 问，分模块了解 20 问；回答先结论、再依据、说边界、留后续；"
                  "工作量统一说“主线保底、拓展取舍”；不会就承认并给初步思路。")
    r.font.size = Pt(10.5)
    r.font.bold = True

    doc.save(path)
    print("saved:", os.path.basename(path))


def build_sheet(path):
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "微软雅黑"
    st.font.size = Pt(9)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
    s = doc.sections[0]
    s.left_margin = s.right_margin = Cm(1.4)
    s.top_margin = s.bottom_margin = Cm(1.2)
    set_columns(s, 2, 360)

    total = sum(len(t) for _, t in SHORT)
    p = doc.add_paragraph()
    r = p.add_run("答辩陈述稿 · 两栏单页（约 %d 字 / %d 分 %02d 秒）"
                  % (total, int(total / 250.0), int(round((total / 250.0 % 1) * 60))))
    r.font.size = Pt(13)
    r.font.bold = True
    p.paragraph_format.space_after = Pt(4)

    for label, text in SHORT:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(0)
        rr = p.add_run("【%s】" % label)
        rr.font.size = Pt(8.5)
        rr.font.bold = True
        rr.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
        q = doc.add_paragraph()
        q.paragraph_format.left_indent = Pt(8)
        q.paragraph_format.space_after = Pt(2)
        q.paragraph_format.line_spacing = 1.18
        q.add_run(text).font.size = Pt(9)

    doc.save(path)
    print("saved:", os.path.basename(path))


def main():
    build_qa(os.path.join(DESK, "开题答辩问答准备-邢栋.docx"))
    build_sheet(os.path.join(DESK, "开题答辩陈述稿-邢栋（4分半·两栏单页）.docx"))


if __name__ == "__main__":
    main()
