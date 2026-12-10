# 论文集成指南

## 产出文件清单

| # | 文件名 | 论文位置 | 说明 |
|---|--------|---------|------|
| 1 | `theory_regime_diagram.pdf` | §2.5 有界性分析 | ISS 三区分类图: Robust/Adaptive/Divergent + 五方法标注 |
| 2 | `theory_iss_gain.pdf` | §2.5 | ISS 增益 γ(β) 曲线 + K\_ss 稳态分析 |
| 3 | `theory_monte_carlo.pdf` | §2.5 附录 | Monte Carlo 验证: 理论 vs 观测 gamma |
| 4 | `upper_bound_continuum.pdf` | §5.3 自适应讨论 | Riccati 稳态解 + 特征值稳定性 + 四方法拟合 + β\_max 热图 |
| 5 | `statistical_depth.pdf` | §4.5 统计检验 | Bootstrap CI + Bayesian 后验 + TOST + 效应量汇总 |
| 6 | `rq_sensitivity.pdf` | §5.1 参数鲁棒性 | R/Q 敏感性扫描: ±30% 仅恶化 11% |
| 7 | `observability_cross_validation.pdf` | §5.2 观测模型边界 | 三通道 OQI + RMSE 改善倍数散点图 |
| 8 | `closed_loop_analysis.pdf` | §4.5 闭环验证 | KF→PID 估计到控制全链路对比 |
| 9 | `multi_sensor_validation.pdf` | §4.6 多传感器验证 (新) | 三颗 MPU6050 Allan 对比 + 交叉验证热图 |
| 10 | `dl_vs_kf_comparison.pdf` | §5.4 深度学习部署 | 137 参数 CNN 偏置估计 vs KF 对比 |

## LaTeX 理论文件

| 文件 | 用途 |
|------|------|
| `theory_section.tex` | §2.5 完整 ISS 理论推导 (Theorem + 3 Corollaries + Proof) |

## 代码资产

| 文件 | 用途 |
|------|------|
| `dl_deployment/micro_bias_cnn.h` | STM32 INT8 CNN 头文件 |
| `dl_deployment/micro_bias_cnn.c` | STM32 INT8 CNN 推理代码 |
| `dl_deployment/micro_bias_cnn.pt` | PyTorch 模型权重 |

## 论文结构（推荐）

```
1. 引言 (1.5 页)                          ← 已有, 加 DL 部署介绍
2. 方法 (3 页)
   2.1 Allan 方差 + R/Q 映射               ← 已有
   2.2 映射精度理论验证 (Monte Carlo)       ← 已有
   2.3 自适应 Q 策略                       ← 已有
   2.4 对比方法 (Sage-Husa/IAE/FL)         ← 已有
   2.5 ISS 稳定性分析 ★NEW★                ← theory_section.tex
       - Theorem 1: ISS with Bounded Q
       - Corollary 1: 三区边界
       - Corollary 2: β_max 最优选择
       - Fig: theory_regime_diagram
3. 实验平台 (0.5 页)                       ← 已有
4. 实验与结果 (4 页)
   4.1 实验一: 偏航通道观测失配             ← 已有
   4.2 实验二: 陀螺积分与批次效应           ← 已有
   4.3 实验三: 自适应 Q 双刃效应            ← 已有
   4.4 实验四: Pitch/Roll 正反面对照        ← 已有
   4.5 统计检验 + 闭环验证 ★NEW★
       - Fig: statistical_depth
       - Fig: closed_loop_analysis
   4.6 三传感器交叉验证 ★NEW★
       - Table: 三颗 ARW/BI/RRW
       - Fig: multi_sensor_validation
5. 讨论 (2 页)
   5.1 R/Q 参数鲁棒性 ★NEW★
       - Fig: rq_sensitivity
   5.2 观测模型正确性量化 ★NEW★
       - Fig: observability_cross_validation
   5.3 上界约束连续谱 → ISS 理论 ★NEW★
       - Fig: upper_bound_continuum
   5.4 深度学习端侧部署 ★NEW★
       - Fig: dl_vs_kf_comparison
   5.5 工程准则 (更新为 5 条)
6. 结论 (0.5 页)
```

## 更新后的工程准则 (5 条, 替代原来的 3 条)

1. **观测模型正确性是前提**: OQI > 0.5 时 Allan 映射有效, OQI < 0.2 时无效
2. **β\_max 须配合紧上界**: β\_crit=10.6 (从 ISS 理论推导), 与实验 β\_max=10 一致
3. **R/Q 映射对 30% 误差鲁棒**: 敏感性分析证明 ±30% 偏差仅引起 11% RMSE 恶化
4. **跨批次对比必须控制零偏变量**: 批次间零偏漂移 >10°, 超过滤波参数影响的 10 倍
5. **三传感器交叉验证**: R/Q 参数跨传感器使用仅 <8% 退化

## 与新内容的 LaTeX 插入点

在 journal_paper.tex 中:

1. 第 73 行 (1 引言末尾) → 加入 DL 部署简述
2. 第 208 行 (有界性分析之后) → 插入 theory_section.tex 全文
3. 第 463 行 (实验四之后) → 插入统计检验 + 闭环验证 + 多传感器节
4. 第 530 行 (讨论段) → 替换为 5.1-5.4 四小节
5. 第 579 行 (结论) → 更新为 5 条准则
