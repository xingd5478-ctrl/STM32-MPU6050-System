# -*- coding: utf-8 -*-
"""把期刊论文里的连续—离散映射误差 9.9% 同步为 98.8%。

只换 word/document.xml，其余部件原样保留。三处：
  §1 主要工作  「相对误差 9.9%」      （普通 run）
  §2.2 理论验证「相对误差 9.9%」      （OMML 内嵌）
  §6 结论      「核对偏差 9.9%」      （普通 run）
不触碰 §2.2 的「R/Q 偏高 29.9%」与三芯片表里的「379.9」。
"""
import os
import shutil
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAPER = os.path.join(ROOT, '论文', '期刊论文', 'final',
                     'MEMS 陀螺仪 Allan 方差噪声建模与自适应滤波性能边界.docx')
BAK_DIR = os.path.join(ROOT, '归档', '旧备份', '期刊论文')
BAK = os.path.join(BAK_DIR, 'MEMS_映射误差同步前备份_20261007.docx')

RUN_OLD = '<w:t xml:space="preserve"> 9.9%</w:t>'
RUN_NEW = '<w:t xml:space="preserve"> 98.8%</w:t>'
OMML_OLD = '<m:t>9.9%</m:t>'
OMML_NEW = '<m:t>98.8%</m:t>'


def main():
    if not os.path.exists(BAK):
        os.makedirs(BAK_DIR, exist_ok=True)
        shutil.copy2(PAPER, BAK)
        print('已备份 -> %s' % BAK)

    zin = zipfile.ZipFile(PAPER)
    xml = zin.read('word/document.xml').decode('utf-8')

    n_run = xml.count(RUN_OLD)
    n_omml = xml.count(OMML_OLD)
    assert n_run == 2, '普通 run 命中 %d 处（应为 2）' % n_run
    assert n_omml == 1, 'OMML 命中 %d 处（应为 1）' % n_omml

    xml = xml.replace(RUN_OLD, RUN_NEW).replace(OMML_OLD, OMML_NEW)
    assert '9.9%' not in xml.replace('29.9%', '').replace('379.9', ''),\
        '仍有未处理的 9.9%'

    tmp = PAPER + '.tmp'
    with zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == 'word/document.xml':
                data = xml.encode('utf-8')
            zout.writestr(item, data)
    zin.close()
    os.replace(tmp, PAPER)

    chk = zipfile.ZipFile(PAPER)
    out = chk.read('word/document.xml').decode('utf-8')
    print('普通 run 替换 %d 处，OMML 替换 %d 处' % (n_run, n_omml))
    print('校验：9.9%% 余 %d（应全为 29.9%%），98.8%% 计 %d'
          % (out.count('9.9'), out.count('98.8')))
    print('testzip:', chk.testzip(), '| 部件数:', len(chk.namelist()))


if __name__ == '__main__':
    main()
