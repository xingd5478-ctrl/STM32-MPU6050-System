# -*- coding: utf-8 -*-
"""把 03_项目支撑性材料汇编.docx 精简为「封皮 + 目录 + 支撑材料」三部分。

删除「材料说明」整节（Heading1 ~ 其4个子节 ~ 其后空段），
并删掉目录（TOC 域缓存）里对应的 5 条条目。正文第一~七章不动。

用法:
    python 删材料说明.py           # 预演（只打印，不写文件）
    python 删材料说明.py --write   # 实际写入
"""
import io
import os
import shutil
import sys
from datetime import datetime

from docx import Document

BASE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    '工创', '行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋')
DOC = os.path.join(BASE, '03_项目支撑性材料汇编.docx')


def main(write):
    d = Document(DOC)
    ps = d.paragraphs

    # 定位「材料说明」节: 从 Heading1 文本为「材料说明」到「目　　录」之前
    start = next(i for i, p in enumerate(ps) if p.text.strip() == '材料说明')
    end = next(i for i, p in enumerate(ps) if p.text.strip().replace('　', '') == '目录'
               and i > start)
    body_span = list(range(start, end))

    # 节内除段落外还可能夹表格（「二、材料构成」表），按 body 子元素区间一并删除
    body = d.element.body
    children = list(body)
    i0 = children.index(ps[start]._element)
    i1 = children.index(ps[end]._element)
    body_els = [ch for ch in children[i0:i1] if ch.tag.split('}')[-1] in ('p', 'tbl')]
    n_tbl = sum(1 for ch in body_els if ch.tag.split('}')[-1] == 'tbl')

    # 目录域缓存: 文本含「材料说明 / 本汇编的定位 / 材料构成 / 真实性声明 / 阅读导引」
    toc_keys = ('材料说明', '本汇编的定位', '材料构成', '真实性声明', '阅读导引')
    toc_span = [i for i, p in enumerate(ps)
                if p.style.name.startswith('toc') and any(k in p.text for k in toc_keys)]

    print(f'文档: {DOC}')
    print(f'总段数: {len(ps)}')
    print(f'[正文] 删除 P{body_span[0]}..P{body_span[-1]}  共 {len(body_span)} 段 + {n_tbl} 张表')
    for i in body_span:
        print(f'    P{i} [{ps[i].style.name}] {ps[i].text!r}')
    print(f'[目录] 删除 {len(toc_span)} 条: {toc_span}')
    for i in toc_span:
        print(f'    P{i} [{ps[i].style.name}] {ps[i].text!r}')

    if not write:
        print('\n(预演，未写入。加 --write 生效)')
        return

    # 备份
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    bak = os.path.join(BASE, f'03_项目支撑性材料汇编_删材料说明前备份_{stamp}.docx')
    shutil.copy2(DOC, bak)
    print(f'\n备份: {os.path.basename(bak)}')

    # 收集元素后统一删除（正文节的段落+表格，以及目录缓存条目）
    for el in body_els:
        el.getparent().remove(el)
    for i in toc_span:
        el = ps[i]._element
        el.getparent().remove(el)

    d.save(DOC)

    # 复核
    d2 = Document(DOC)
    print(f'写入完成: 段数 {len(ps)} -> {len(d2.paragraphs)}')
    io.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '_删材料说明_复核.txt'),
            'w', encoding='utf-8').write(
        '\n'.join('%d [%s] %s' % (i, p.style.name, p.text)
                  for i, p in enumerate(d2.paragraphs[:40])))


if __name__ == '__main__':
    main('--write' in sys.argv)
