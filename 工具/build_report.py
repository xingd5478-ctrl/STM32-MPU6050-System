# -*- coding: utf-8 -*-
"""Preprocess the markdown (one reference entry per paragraph), run pandoc,
then hand off to the styling script."""
import re, io, subprocess, sys

SRC = r'..\文献调研报告.md'
TMP = r'_report_clean.md'
OUT = sys.argv[1] if len(sys.argv) > 1 else r'..\文献调研报告.docx'

raw = io.open(SRC, encoding='utf-8').read().splitlines()
out = []
ref_re = re.compile(r'^\[\d+\]\s')
for ln in raw:
    if ref_re.match(ln) and out and out[-1].strip() != '':
        out.append('')          # force a paragraph break before each reference entry
    out.append(ln)
io.open(TMP, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
print('preprocessed ->', TMP, len(out), 'lines')

subprocess.run(['pandoc', TMP, '-f', 'gfm', '-o', OUT], check=True)
print('pandoc ok ->', OUT)
