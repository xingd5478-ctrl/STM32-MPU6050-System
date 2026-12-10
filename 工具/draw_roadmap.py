# -*- coding: utf-8 -*-
"""Draw the project technical roadmap and emit BOTH:
   - 技术路线图.png    (matplotlib render, ready to insert)
   - 技术路线图.drawio (editable, open at https://app.diagrams.net/)
Both come from the one LAYOUT spec below, in the same draw.io coordinate space.
"""
import io
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch, Polygon, Rectangle
from matplotlib.font_manager import FontProperties

# ---------------------------------------------------------------- palette
GREEN_F, GREEN_S = '#d5e8d4', '#82b366'
TITLE_F, TITLE_S = '#b9e0a5', '#82b366'
WHITE_F, BOX_S = '#ffffff', '#82b366'
BLUE_F, BLUE_S = '#dae8fc', '#6c8ebf'
DASH = '#666666'
INK = '#1a1a1a'
GREEN_TXT = '#2d6a4f'
HEAD_FONT = '#111111'

# ---------------------------------------------------------------- canvas
W, H = 1900, 1540
LX, LW = 40, 210
CX, CW = 286, 1240
RX, RW = 1562, 298
INNER_X, INNER_W = CX + 16, CW - 32
SUB_W, SUB_GAP = 390, 18
SUB_X = [INNER_X + i * (SUB_W + SUB_GAP) for i in range(3)]
GY0, GH, GAP = 120, 232, 26
STEP = GH + GAP
SUB_Y, SUB_H = 54, 168          # relative to group top
TITLE_OFF, TITLE_H = 8, 38
HEAD_Y, HEAD_H = 34, 54
BOT_Y, BOT_H = 1410, 88

BOXES = []      # (kind, x, y, w, h, text)
EDGES = []      # (x1, y1, x2, y2, color)


def gtop(i):
    return GY0 + i * STEP


# ---------------------------------------------------------------- content
HEADERS = [('研究框架', LX, LW), ('研究内容', CX, CW), ('研究方法', RX, RW)]
CHEVRONS = ['提出问题', '分析问题', '解决问题', '验证问题', '拓展展望']

GROUPS = [
    ('研究对象与问题提出', [
        ('研究对象', ['MPU6050 低成本六轴 MEMS IMU', 'STM32F103C8T6 + FreeRTOS 平台', '移动机器人差速驱动姿态控制']),
        ('核心痛点', ['随机噪声大、零偏随时间漂移', '厂商不提供噪声指标，Q/R 靠试凑', '自适应滤波易发散、缺稳定性保证']),
        ('研究目标', ['建立“噪声系数 → 滤波参数”映射', '设计有界自适应滤波并证明稳定性', '实物闭环验证并给出工程准则']),
    ]),
    ('误差机理与 Allan 方差建模', [
        ('误差源机理', ['量化噪声 (QN)', '角度随机游走 (ARW)', '零偏不稳定性 (BI)', '速率随机游走 (RRW)、速率斜坡']),
        ('Allan 方差标定', ['τ–σ(τ) 双对数曲线拟合', '按斜率分离各噪声成分', '提取 ARW / BI / RRW 系数', '评估拟合置信区间']),
        ('噪声 → 参数映射', ['ARW → 量测噪声 R', 'RRW → 过程噪声 Q', '映射理论误差 9.9%', '为滤波器提供参数初值']),
    ]),
    ('自适应卡尔曼滤波设计与稳定性分析', [
        ('自适应 Q 上界约束', ['Sage-Husa 无上界 → 发散', 'IAE 法 α_max = 100', '模糊自适应 β_max = 20', '本文方法 β_max = 10（紧上界）']),
        ('噪声估计机制', ['新息突变约束抑制野值', '可信度度量评估估计可靠性', '同数据四方对比实验']),
        ('稳定性分析', ['输入到状态稳定 (ISS) 有界性', '协方差正定性与收敛性', '揭示上界约束的连续谱系']),
    ]),
    ('系统实现与实物闭环验证', [
        ('嵌入式平台', ['STM32F103 + MPU6050 硬件', 'FreeRTOS 多任务实时调度', '29 字节二进制帧 + CRC16 @460800']),
        ('实物闭环实验', ['PID 姿态闭环控制', '110 次独立实物实验', '显著性检验验证方法改进']),
        ('多传感器交叉', ['三芯片交叉，R/Q 变异 92.1%', '磁力计辅助偏航解算', '漂移 24°/30s → 0.097°']),
    ]),
    ('深度学习降噪基准与拓展', [
        ('深度学习基准', ['CNN / LSTM / TCN / PINN-LSTM', '与 8 种经典滤波同数据集对比', '共 12 种方法横向基准']),
        ('降噪真实性', ['均值记忆“作弊基线”甄别', '7 种合成轨迹泛化验证', '实测下 LSTM 反超 Kalman']),
        ('参数自动整定', ['贝叶斯优化搜索 β_max, M_thres', '20 组重复实验 RMSE 改善 14.9%', '揭示精度–鲁棒性 Pareto 权衡']),
    ]),
]

METHODS = [
    ['文献调研与分析', '需求分解与指标定义', '误差机理归纳'],
    ['Allan 方差双对数拟合', 'ARW / RRW 系数提取', '功率谱分析 (PSD)', 'CRLB 理论下界'],
    ['卡尔曼滤波族', '(Sage-Husa · IAE · 模糊)', '新息序列辨识', 'ISS / Lyapunov 稳定性理论'],
    ['FreeRTOS 实时调度', 'I2C 驱动 · 串口 CRC16 协议', 'PID 参数整定', 't 检验显著性分析'],
    ['深度学习 (PyTorch)', 'CNN · LSTM · TCN · PINN', '贝叶斯优化', '交叉验证与作弊基线对照'],
]

BOTTOM = '研究结论：ARW→R / RRW→Q 工程映射  +  自适应 Q 紧上界准则  +  实物闭环验证  →  低成本 MEMS 陀螺姿态解算完整技术链路'

# ---------------------------------------------------------------- build spec
for i, (title, subs) in enumerate(GROUPS):
    y = gtop(i)
    BOXES.append(('dash', CX, y, CW, GH, ''))
    BOXES.append(('title', CX + 10, y + TITLE_OFF, CW - 20, TITLE_H, title))
    for j, (sh, lines) in enumerate(subs):
        BOXES.append(('sub', SUB_X[j], y + SUB_Y, SUB_W, SUB_H, (sh, lines)))
    BOXES.append(('chev', LX, y + 40, LW, 190, CHEVRONS[i]))
    BOXES.append(('method', RX, y + SUB_Y, RW, SUB_H, METHODS[i]))
    EDGES.append((LX + LW + 4, y + SUB_Y + SUB_H / 2, CX - 10, y + SUB_Y + SUB_H / 2, GREEN_S))
    EDGES.append((CX + CW + 4, y + SUB_Y + SUB_H / 2, RX - 10, y + SUB_Y + SUB_H / 2, BLUE_S))
    if i:
        EDGES.append((LX + LW / 2 + 8, gtop(i - 1) + 40 + 190, LX + LW / 2 + 8, y + 40, GREEN_S))

BOXES.append(('bottom', CX, BOT_Y, CW, BOT_H, BOTTOM))
EDGES.append((CX + CW / 2, gtop(4) + GH, CX + CW / 2, BOT_Y - 2, GREEN_S))

# ================================================================ PNG render
FS = lambda px: px * 72.0 / 100.0          # px -> pt at dpi 100
reg = FontProperties(fname=r'C:\Windows\Fonts\msyh.ttc')
bold = FontProperties(fname=r'C:\Windows\Fonts\msyhbd.ttc')

fig = plt.figure(figsize=(W / 100.0, H / 100.0), dpi=100)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_xlim(0, W)
ax.set_ylim(H, 0)
ax.axis('off')
ax.add_patch(Rectangle((0, 0), W, H, fc='white', ec='none', zorder=0))


def box(x, y, w, h, fc, ec, lw=2.0, dashed=False, r=8, z=2):
    p = FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=%d' % r,
                       fc=fc, ec=ec, lw=lw, zorder=z,
                       linestyle=(0, (7, 4)) if dashed else 'solid')
    ax.add_patch(p)


for kind, x, y, w, h, val in BOXES:
    if kind == 'dash':
        box(x, y, w, h, 'none', DASH, 1.6, dashed=True, r=10, z=1)
    elif kind == 'title':
        box(x, y, w, h, TITLE_F, TITLE_S, 1.8, r=6)
        ax.text(x + w / 2, y + h / 2, val, ha='center', va='center',
                fontproperties=bold, fontsize=FS(17), color=HEAD_FONT, zorder=3)
    elif kind == 'chev':
        k = w * 0.20
        pts = [(x, y), (x + w - k, y), (x + w, y + h / 2),
               (x + w - k, y + h), (x, y + h)]
        ax.add_patch(Polygon(pts, closed=True, fc=GREEN_F, ec=GREEN_S, lw=2.0, zorder=2))
        ax.text(x + (w - k) / 2 + 2, y + h / 2, val, ha='center', va='center',
                fontproperties=bold, fontsize=FS(17), color=HEAD_FONT, zorder=3)
    elif kind == 'sub':
        sh, lines = val
        box(x, y, w, h, WHITE_F, BOX_S, 1.6, r=6)
        ax.text(x + 14, y + 24, sh, ha='left', va='center',
                fontproperties=bold, fontsize=FS(14), color=GREEN_TXT, zorder=3)
        ax.plot([x + 10, x + w - 10], [y + 40, y + 40], color=BOX_S, lw=1.0, zorder=3)
        for n, ln in enumerate(lines):
            ax.text(x + 16, y + 62 + n * 26, '· ' + ln, ha='left', va='center',
                    fontproperties=reg, fontsize=FS(12.5), color=INK, zorder=3)
    elif kind == 'method':
        box(x, y, w, h, BLUE_F, BLUE_S, 1.8, r=6)
        for n, ln in enumerate(val):
            ax.text(x + w / 2, y + 30 + n * 30, ln, ha='center', va='center',
                    fontproperties=reg, fontsize=FS(12.5), color=INK, zorder=3)
    elif kind == 'bottom':
        box(x, y, w, h, GREEN_F, GREEN_S, 2.0, r=8)
        ax.text(x + w / 2, y + h / 2, val, ha='center', va='center',
                fontproperties=bold, fontsize=FS(16), color=HEAD_FONT, zorder=3)

for hx, x, w in HEADERS:
    ax.text(x + w / 2, HEAD_Y + HEAD_H / 2, hx, ha='center', va='center',
            fontproperties=bold, fontsize=FS(22), color=HEAD_FONT)
    ax.plot([x + w * 0.18, x + w * 0.82], [HEAD_Y + HEAD_H + 4, HEAD_Y + HEAD_H + 4],
            color=DASH, lw=1.6)

for x1, y1, x2, y2, col in EDGES:
    ax.annotate('', xy=(x2, y2), xytext=(x1, y1),
                arrowprops=dict(arrowstyle='-|>', color=col, lw=2.0,
                                mutation_scale=16, shrinkA=0, shrinkB=0), zorder=1)

PNG = r'C:\Users\xing2\Desktop\技术路线图.png'
fig.savefig(PNG, dpi=100, facecolor='white')
plt.close(fig)
print('png ->', PNG)

# ================================================================ .drawio XML
FONT = 'Microsoft YaHei'


def esc(s):
    return (s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;'))


cells = []
cid = [0]


def nid():
    cid[0] += 1
    return 'c%d' % cid[0]


def vertex(x, y, w, h, style, value):
    i = nid()
    cells.append('<mxCell id="%s" value="%s" style="%s" vertex="1" parent="1">'
                 '<mxGeometry x="%g" y="%g" width="%g" height="%g" as="geometry"/></mxCell>'
                 % (i, esc(value), style, x, y, w, h))


def edge(x1, y1, x2, y2, col):
    i = nid()
    st = ('endArrow=block;html=1;rounded=0;strokeColor=%s;fillColor=%s;'
          'strokeWidth=2;endFill=1;' % (col, col))
    cells.append('<mxCell id="%s" style="%s" edge="1" parent="1">'
                 '<mxGeometry relative="1" as="geometry">'
                 '<mxPoint x="%g" y="%g" as="sourcePoint"/>'
                 '<mxPoint x="%g" y="%g" as="targetPoint"/>'
                 '</mxGeometry></mxCell>' % (i, st, x1, y1, x2, y2))


for hx, x, w in HEADERS:
    vertex(x, HEAD_Y, w, HEAD_H,
           'text;html=1;strokeColor=none;fillColor=none;align=center;verticalAlign=middle;'
           'fontStyle=1;fontSize=22;fontColor=%s;fontFamily=%s;' % (HEAD_FONT, FONT), hx)

for kind, x, y, w, h, val in BOXES:
    if kind == 'dash':
        vertex(x, y, w, h, 'rounded=1;arcSize=6;html=1;fillColor=none;strokeColor=%s;'
               'dashed=1;dashPattern=8 5;strokeWidth=2;' % DASH, '')
    elif kind == 'title':
        vertex(x, y, w, h, 'rounded=1;arcSize=16;html=1;fillColor=%s;strokeColor=%s;'
               'fontStyle=1;fontSize=17;fontColor=%s;fontFamily=%s;' % (TITLE_F, TITLE_S, HEAD_FONT, FONT),
               val)
    elif kind == 'chev':
        vertex(x, y, w, h, 'shape=step;perimeter=stepPerimeter;whiteSpace=wrap;html=1;'
               'fixedSize=1;size=0.2;fillColor=%s;strokeColor=%s;fontStyle=1;fontSize=17;'
               'fontColor=%s;fontFamily=%s;' % (GREEN_F, GREEN_S, HEAD_FONT, FONT), val)
    elif kind == 'sub':
        sh, lines = val
        body = '<b>%s</b><br>%s' % (esc(sh), '<br>'.join('· ' + esc(l) for l in lines))
        vertex(x, y, w, h, 'rounded=1;arcSize=12;html=1;fillColor=%s;strokeColor=%s;'
               'align=left;verticalAlign=top;spacingLeft=10;spacingTop=6;spacingRight=8;'
               'fontSize=12.5;fontColor=%s;fontFamily=%s;lineHeight=135;' % (WHITE_F, BOX_S, INK, FONT),
               body)
    elif kind == 'method':
        vertex(x, y, w, h, 'rounded=1;arcSize=12;html=1;fillColor=%s;strokeColor=%s;'
               'align=center;verticalAlign=middle;fontSize=12.5;fontColor=%s;'
               'fontFamily=%s;lineHeight=150;' % (BLUE_F, BLUE_S, INK, FONT),
               '<br>'.join(esc(l) for l in val))
    elif kind == 'bottom':
        vertex(x, y, w, h, 'rounded=1;arcSize=16;html=1;fillColor=%s;strokeColor=%s;'
               'fontStyle=1;fontSize=16;fontColor=%s;fontFamily=%s;'
               % (GREEN_F, GREEN_S, HEAD_FONT, FONT), val)

for x1, y1, x2, y2, col in EDGES:
    edge(x1, y1, x2, y2, col)

xml = ('<mxfile host="app.diagrams.net" type="device">\n'
       '  <diagram id="roadmap" name="技术路线图">\n'
       '    <mxGraphModel dx="1422" dy="800" grid="0" gridSize="10" guides="1" tooltips="1" '
       'connect="1" arrows="1" fold="1" page="1" pageScale="1" pageWidth="%d" pageHeight="%d" '
       'math="0" shadow="0">\n'
       '      <root>\n'
       '        <mxCell id="0"/>\n'
       '        <mxCell id="1" parent="0"/>\n'
       '        %s\n'
       '      </root>\n'
       '    </mxGraphModel>\n'
       '  </diagram>\n'
       '</mxfile>\n') % (W, H, '\n        '.join(cells))

DRAWIO = r'C:\Users\xing2\Desktop\技术路线图.drawio'
io.open(DRAWIO, 'w', encoding='utf-8').write(xml)
print('drawio ->', DRAWIO, '| cells:', len(cells))
