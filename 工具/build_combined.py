# -*- coding: utf-8 -*-
"""Merge 调研报告.md + 文献调研报告.docx (as 附录 D) and build the docx."""
import io, re, subprocess, sys
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')

BASE = '调研报告.md'
SURVEY_DOCX = r'..\文献调研报告.docx'
SURVEY_MD = '_survey_src.md'
RAW = '_combined_raw.md'
CLEAN = '_combined_clean.md'
OUT = r'C:\Users\xing2\Desktop\调研报告-行稳致远.docx'

base = io.open(BASE, encoding='utf-8').read()

# convert the literature-survey Word file to markdown, then undo pandoc's
# bracket escaping (\[1\] -> [1]) so the reference list keeps its numbering
subprocess.run(['pandoc', SURVEY_DOCX, '-t', 'gfm', '-o', SURVEY_MD], check=True)
survey = io.open(SURVEY_MD, encoding='utf-8').read()
survey = survey.replace('\\[', '[').replace('\\]', ']')

# ---- prepare the survey: drop its own title lines, demote headings +1, drop rules
sl = survey.split('\n')
assert sl[0].startswith('# 文献调研报告'), sl[0]
body = []
for ln in sl[2:]:
    if ln.strip() == '---':
        continue
    if ln.startswith('#'):
        n = len(ln) - len(ln.lstrip('#'))
        ln = '#' * (n + 1) + ln[n:]
    body.append(ln)
surv = '\n'.join(body).strip('\n')

appendix = (
    '\n\n## 附录 D  文献调研报告（全文）\n\n'
    '> 说明：本附录为项目前期完成的《文献调研报告》全文，涵盖 76 篇核心文献的主题综述、'
    '研究现状小结、研究空白定位与文献—课题支撑关系，供评审参考。本附录不计入正文字数。\n\n'
    '> 副标题：MEMS 陀螺仪 Allan 方差噪声建模、自适应卡尔曼滤波与姿态控制。'
    '文献基础为项目组前期论文参考文献 57 条与期刊论文参考文献 36 条，去重合并约 75 篇。\n\n'
    + surv + '\n')

io.open(RAW, 'w', encoding='utf-8').write(base + appendix)

# ---- pandoc needs a paragraph break before each reference entry, else the 76
# consecutive "[n] ..." lines collapse into one paragraph.
ref_re = re.compile(r'^\[\d+\]\s')
out = []
for ln in io.open(RAW, encoding='utf-8').read().split('\n'):
    if ref_re.match(ln) and out and out[-1].strip() != '':
        out.append('')
    out.append(ln)
io.open(CLEAN, 'w', encoding='utf-8').write('\n'.join(out))

subprocess.run(['pandoc', CLEAN, '-f', 'gfm', '-o', OUT], check=True)
print('built ->', OUT)
