#!/usr/bin/env python3
"""一键复现：按顺序跑完所有论文图表/分析脚本。

用法:
    python reproduce_all.py                # 跑全部
    python reproduce_all.py --only 3_rq_sensitivity.py   # 只跑某一个

说明:
    - 每个脚本独立在 subprocess 里运行，某个失败不会中断其余。
    - 深度学习训练/部署图 (deep_denoise/paper_figures_v3.py) 需单独跑：
      cd 上位机/python && python -m deep_denoise.paper_figures_v3
"""

import subprocess
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent  # 实验/深度分析/

# 论文图表/分析脚本（按 INTEGRATION_GUIDE 顺序；不含改 docx 的一次性工具）
SCRIPTS = [
    "1_upper_bound_continuum.py",
    "2_statistical_depth.py",
    "3_rq_sensitivity.py",
    "4_observability_index.py",
    "5_closed_loop_expansion.py",
    "6_multi_sensor_validation.py",
    "7_cross_sensor_generalization.py",
    "theory_iss_derivation.py",
    "ablation_beta_max.py",
    "bounded_sage_husa_compare.py",
    "gum_uncertainty.py",
    "kf_frequency_response.py",
    "multi_imu_validation.py",
    "multi_sensor_real_analysis.py",
    "ekf_iss_generalization.py",
]


def run(script):
    path = _HERE / script
    if not path.exists():
        print(f"[跳过] {script} 不存在")
        return None
    print(f"\n{'=' * 60}\n[运行] {script}\n{'=' * 60}")
    result = subprocess.run([sys.executable, str(path)], cwd=str(_HERE))
    return result.returncode


def main():
    only = None
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1]

    scripts = [only] if only else SCRIPTS

    ok, failed = [], []
    for s in scripts:
        code = run(s)
        if code == 0:
            ok.append(s)
        elif code is not None:
            failed.append(s)

    print(f"\n{'=' * 60}")
    print(f"完成: {len(ok)} 成功, {len(failed)} 失败")
    if failed:
        print("失败:")
        for f in failed:
            print(f"  - {f}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
