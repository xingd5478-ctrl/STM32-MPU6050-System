import sys
from pathlib import Path

# 让 pytest 能 import 上层 python/ 目录里的模块（protocol、recorder、analysis 等）
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
