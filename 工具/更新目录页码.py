# -*- coding: utf-8 -*-
"""用独立 Word 进程更新域（附件目录页码），并另存 PDF 供预览。

用 DispatchEx 起独立实例，避免影响用户已打开的 Word 会话；结束只关本实例。
"""
import io
import os

import pythoncom
import win32com.client

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, '工创', '行稳致远-基于MEMS陀螺仪的移动机器人姿态控制-邢栋')
DOCX = os.path.join(D, '支撑材料_完整版.docx')
PDF = os.path.join(D, '支撑材料_完整版.pdf')
HERE = os.path.dirname(os.path.abspath(__file__))

WD_STAT_PAGES = 2
WD_EXPORT_PDF = 17

buf = io.StringIO()
pythoncom.CoInitialize()
word = None
doc = None
try:
    word = win32com.client.DispatchEx('Word.Application')
    word.Visible = False
    word.DisplayAlerts = 0
    doc = word.Documents.Open(DOCX, ConfirmConversions=False, ReadOnly=False)
    buf.write('已打开，段落域数=%d，TOC 数=%d\n'
              % (doc.Fields.Count, doc.TablesOfContents.Count))
    doc.Fields.Update()
    for i in range(1, doc.TablesOfContents.Count + 1):
        doc.TablesOfContents(i).Update()
    doc.Repaginate()
    pages = doc.ComputeStatistics(WD_STAT_PAGES)
    buf.write('更新后总页数=%d\n' % pages)
    # TOC 缓存文本
    for i in range(1, doc.TablesOfContents.Count + 1):
        buf.write('--- TOC %d ---\n%s\n' % (i, doc.TablesOfContents(i).Range.Text[:2500]))
    doc.Save()
    buf.write('已保存 docx\n')
    doc.ExportAsFixedFormat(PDF, WD_EXPORT_PDF)
    buf.write('已导出 PDF: %s (%.2f MB)\n'
              % (PDF, os.path.getsize(PDF) / 1024 / 1024))
except Exception as e:
    buf.write('ERROR %r\n' % e)
finally:
    try:
        if doc is not None:
            doc.Close(SaveChanges=0)
    except Exception:
        pass
    try:
        if word is not None:
            word.Quit()
    except Exception:
        pass
    pythoncom.CoUninitialize()

io.open(os.path.join(HERE, '_word_update_toc.txt'), 'w', encoding='utf-8').write(buf.getvalue())
print('ok')
