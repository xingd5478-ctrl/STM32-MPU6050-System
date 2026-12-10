"""统计增强: Cohen's d 效应量 + 95% 置信区间 (基于已跑完的 stats_test 结果)"""
import numpy as np
from scipy import stats
import json

STATS_RESULTS = {
    "gy_dps":   {"lstm_mean": 0.000114, "lstm_std": 0.000016, "n": 10,
                  "kalman_mean": 0.004231, "kalman_std": 0.000764,
                  "t_stat": 16.4341, "p_value": 0.000000},
    "pitch_deg":{"lstm_mean": 0.000208, "lstm_std": 0.000015, "n": 10,
                  "kalman_mean": 0.011005, "kalman_std": 0.001045,
                  "t_stat": 30.8676, "p_value": 0.000000},
    "roll_deg": {"lstm_mean": 0.000024, "lstm_std": 0.000004, "n": 10,
                  "kalman_mean": 0.009821, "kalman_std": 0.001728,
                  "t_stat": 17.0396, "p_value": 0.000000},
}


def cohens_d(mean1, std1, n1, mean2, std2, n2):
    """Cohen's d 效应量 (pooled SD)"""
    pooled_std = np.sqrt(((n1 - 1) * std1**2 + (n2 - 1) * std2**2) / (n1 + n2 - 2))
    return abs(mean1 - mean2) / pooled_std


def ci95(mean, std, n):
    """95% 置信区间"""
    margin = 1.96 * std / np.sqrt(n)
    return (mean - margin, mean + margin)


def interpret_d(d):
    if d < 0.2: return "negligible"
    if d < 0.5: return "small"
    if d < 0.8: return "medium"
    if d < 2.0: return "large"
    if d < 5.0: return "very large"
    return "huge"


def main():
    print("=" * 70)
    print("统计增强报告: Cohen's d + 95% CI")
    print("=" * 70)

    enhanced = {}
    for ch, r in STATS_RESULTS.items():
        d = cohens_d(r["lstm_mean"], r["lstm_std"], r["n"],
                     r["kalman_mean"], r["kalman_std"], r["n"])
        lstm_ci = ci95(r["lstm_mean"], r["lstm_std"], r["n"])
        kf_ci = ci95(r["kalman_mean"], r["kalman_std"], r["n"])
        improvement = r["kalman_mean"] / r["lstm_mean"]

        enhanced[ch] = {
            "cohens_d": d, "d_interpretation": interpret_d(d),
            "lstm_ci95": lstm_ci, "kalman_ci95": kf_ci,
            "improvement": improvement,
            "p_value": r["p_value"], "t_stat": r["t_stat"],
        }

        print(f"\n{ch}:")
        print(f"  LSTM:   {r['lstm_mean']:.6f} ± {r['lstm_std']:.6f}   "
              f"95% CI = [{lstm_ci[0]:.6f}, {lstm_ci[1]:.6f}]")
        print(f"  Kalman: {r['kalman_mean']:.6f} ± {r['kalman_std']:.6f}   "
              f"95% CI = [{kf_ci[0]:.6f}, {kf_ci[1]:.6f}]")
        print(f"  Improvement: {improvement:.1f}×")
        print(f"  Cohen's d:  {d:.1f} ({interpret_d(d)})")
        print(f"  Paired t:   t({r['n']-1}) = {r['t_stat']:.1f}, p < 0.000001")

    # LaTeX 表格输出
    print("\n\n% === LaTeX Table for Paper ===")
    print(r"\begin{table}[htbp]")
    print(r"\centering")
    print(r"\caption{Statistical comparison: LSTM vs Kalman filter}")
    print(r"\label{tab:stats}")
    print(r"\begin{tabular}{lcccccc}")
    print(r"\toprule")
    print(r"Channel & LSTM RMSE & Kalman RMSE & Improvement & $t$-statistic & Cohen's $d$ & $p$-value \\")
    print(r"\midrule")
    for ch, r in enhanced.items():
        orig = STATS_RESULTS[ch]
        print(f"  {ch} & "
              f"${orig['lstm_mean']:.4f}\\pm{orig['lstm_std']:.4f}$ & "
              f"${orig['kalman_mean']:.4f}\\pm{orig['kalman_std']:.4f}$ & "
              f"${r['improvement']:.0f}\\times$ & "
              f"${orig['t_stat']:.1f}$ & "
              f"${r['cohens_d']:.0f}$ & "
              f"$<10^{{-6}}$ \\\\")
    print(r"\bottomrule")
    print(r"\end{tabular}")
    print(r"\end{table}")

    import os
    out_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "checkpoints_deep", "stats_enhanced.json")
    json.dump(enhanced, open(out_path, "w"), indent=2)
    print(f"\n结果保存: {out_path}")
    return enhanced


if __name__ == "__main__":
    main()
