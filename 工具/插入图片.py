# -*- coding: utf-8 -*-
import docx, os, sys
from copy import deepcopy
from docx.text.paragraph import Paragraph
from docx.shared import Emu
from docx.oxml.ns import qn

ROOT = r"C:\Users\xing2\Desktop\STM32-MPU6050-System - 副本"
DEL  = os.path.join(ROOT, r"工创\行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋")
os.chdir(DEL)
d = docx.Document('研究报告-行稳致远.docx')
P = d.paragraphs
W14 = '{http://schemas.microsoft.com/office/word/2010/wordml}'

def strip_ids(el):
    for a in (W14+'paraId', W14+'textId'):
        if a in el.attrib:
            del el.attrib[a]

def insert_figure(anchor_el, tpl_img_el, tpl_cap_el, img_path, caption):
    img_el = deepcopy(tpl_img_el); strip_ids(img_el)
    anchor_el.addnext(img_el)
    ip = Paragraph(img_el, d)
    for r in list(ip.runs):
        r._element.getparent().remove(r._element)
    ip.add_run().add_picture(img_path, width=Emu(5400000))
    cap_el = deepcopy(tpl_cap_el); strip_ids(cap_el)
    img_el.addnext(cap_el)
    cp = Paragraph(cap_el, d)
    runs = list(cp.runs)
    runs[0].text = caption
    for r in runs[1:]:
        r.text = ''

def repl(p, old, new):
    runs = p.runs
    full = u"".join(r.text for r in runs)
    idx = full.find(old)
    if idx < 0:
        return False
    end = idx + len(old)
    offs = []; c = 0
    for r in runs:
        offs.append((c, c + len(r.text))); c += len(r.text)
    si = ei = None
    for k, (a, b) in enumerate(offs):
        if a <= idx < b and si is None: si = k
        if a < end <= b: ei = k
    if si == ei:
        r = runs[si]; a, _ = offs[si]
        r.text = r.text[:idx-a] + new + r.text[end-a:]
    else:
        a0, _ = offs[si]
        runs[si].text = runs[si].text[:idx-a0] + new
        for k in range(si+1, ei):
            runs[k].text = u""
        a1, _ = offs[ei]
        runs[ei].text = runs[ei].text[end-a1:]
    return True

# 锚点与模板（先用元素引用固定，避免索引漂移）
a_13   = P[100]._p          # §1.3 末段
a_25   = P[165]._p          # 图2-6 图题（§2.5 末）
tpl_img = P[164]._p         # 图2-6 图片段模板
tpl_cap = P[165]._p         # 图2-6 图题段模板

img1 = os.path.join(DEL, '三大核心问题一页图.png')
img2 = os.path.join(DEL, r'04_实物与实验素材\上位机截图\07_模态分析.png')

insert_figure(a_25, tpl_img, tpl_cap, img2, u'图 2-7　上位机模态分析（FDD）界面')
insert_figure(a_13, tpl_img, tpl_cap, img1, u'图 1-1　三大核心问题及其证据链')

# §2.5 能力清单补一处（使图2-7 有出处）
ok = repl(P[160], u'FFT/PSD 频谱分析、Allan 方差分析', u'FFT/PSD 频谱分析、模态分析（FDD）、Allan 方差分析')
print('clause edit:', ok)

d.save('研究报告-行稳致远.docx')

# 复核
d2 = docx.Document('研究报告-行稳致远.docx')
imgs = sum(1 for p in d2.paragraphs for _ in p._p.findall('.//'+qn('w:drawing')))
caps = [p.text for p in d2.paragraphs if p.text.strip().startswith('图 ') or p.text.strip().startswith('图1') or p.text.strip().startswith('图2')]
print('段落数:', len(d2.paragraphs))
print('图片段数:', imgs)
for i, p in enumerate(d2.paragraphs):
    if p.text.strip().startswith('图 ') and ('1-1' in p.text or '2-7' in p.text or '2-6' in p.text):
        print(i, repr(p.text))
