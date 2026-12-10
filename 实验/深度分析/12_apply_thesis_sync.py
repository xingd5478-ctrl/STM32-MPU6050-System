#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
毕业论文 document.tex —— 清洗后数值同步（"按事实改"）
=====================================================
背景：主传感器 2h 静态数据含 17 帧 CRC 坏帧（陀螺样本达 ±232°/s），
污染了三轴 ARW，进而污染了 R/Q、§2.6 ISS、§3.6 Q_d、第4章 Pitch/Roll 等。
本脚本把 document.tex 中受污染的数值/结论替换为清洗后（自由斜率估计器）的值：

    轴   ARW      BI        RRW     R          Q          R/Q
    GX  0.356   2.954e-3   0.240   3.511e-7   1.597e-7    2.20
    GY  0.321   2.636e-3   0.154   2.857e-7   6.577e-8    4.34
    GZ  0.287   1.463e-3   0.031   2.293e-7   2.655e-9   86.35

    清洗后 §3.6:  N=8.36e-5, K=8.99e-6 rad/s/sqrtHz, Q_d=2.29e-7 deg^2,
                   Q_approx=2.65e-9 deg^2, 相对误差 98.8%（原 9.9%）
    §2.6:  γ(β)=sqrt(β)(1+sqrt(RQ))/(sqrt(β)+sqrt(RQ)) 一致有界，
           sup γ = 1+sqrt(R/Q); 推论2 应为 ((1-α)/α)^2·R/Q
    第4章:  Pitch A=1.251→B=0.790(1.58x), Roll A=2.014→B=1.191(1.69x)

用法:  python 12_apply_thesis_sync.py            # 预演（不写）
       python 12_apply_thesis_sync.py --write     # 实际写入
"""
import io, sys, os

TEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..',
                   '论文', '本科毕业论文', 'document.tex')
TEX = os.path.abspath(TEX)

s = io.open(TEX, encoding='utf-8').read()
orig_len = len(s)
fails = []

def rep(label, old, new):
    global s
    n = s.count(old)
    if n != 1:
        fails.append((label, n))
        print('!! %-22s matched %d' % (label, n))
        return
    s = s.replace(old, new)
    print('ok %-22s' % label)

# ============ 中文摘要 ============
rep('CNabs-coeff',
r"（Z轴ARW=6.021$^{\circ}/\sqrt{\mathrm{h}}$、RRW=6.311$(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$），建立ARW$\to R$、RRW$\to Q$的工程映射（$R/Q$从100调整至0.91，理论误差9.9\%）。",
r"（剔除CRC校验坏帧后，三轴ARW为0.287--0.356$^{\circ}/\sqrt{\mathrm{h}}$、RRW为0.031--0.240$(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$，三轴量级一致），建立ARW$\to R$、RRW$\to Q$的工程映射（逐轴$R/Q$为2.2、4.3、86.4）。")

rep('CNabs-pitchroll',
r"Pitch/Roll通道证实Allan优化参数提供2.3--2.7$\times$的RMSE提升（$p<0.001$）。",
r"Pitch/Roll通道证实Allan优化参数提供1.6--1.7$\times$的RMSE提升（$p<0.001$）。")

# ============ 英文摘要 ============
rep('ENabs-coeff',
r"A 2-hour static Allan variance test yields MPU6050 Z-axis gyroscope noise coefficients: ARW=6.021$^{\circ}/\sqrt{\mathrm{h}}$, RRW=6.311$(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$. An ARW$\to R$, RRW$\to Q$ engineering mapping is established (theoretical error 9.9\%).",
r"A 2-hour static Allan variance test yields MPU6050 three-axis gyroscope noise coefficients (after removing CRC-corrupt frames): ARW=0.287--0.356$^{\circ}/\sqrt{\mathrm{h}}$, RRW=0.031--0.240$(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$, comparable across axes. An ARW$\to R$, RRW$\to Q$ engineering mapping is established (per-axis $R/Q$ = 2.2/4.3/86.4).")

rep('ENabs-pitchroll',
r"Pitch/roll-channel experiments confirm Allan-optimized parameters provide 2.3--2.7$\times$ RMSE reduction ($p<0.001$).",
r"Pitch/roll-channel experiments confirm Allan-optimized parameters provide 1.6--1.7$\times$ RMSE reduction ($p<0.001$).")

# ============ 第1章 贡献 ============
rep('C1-contrib-axial',
r"三轴分析揭示了X/Y轴噪声约为Z轴1/10的轴间差异特征。通过连续-离散随机过程理论验证了映射的数值精度（相对误差9.9\%）。",
r"剔除CRC校验坏帧后，三轴ARW处于同一量级（0.287--0.356$^{\circ}/\sqrt{\mathrm{h}}$），逐轴映射得到的$R/Q$为2.2、4.3、86.4，取代了缺乏依据的经验值；此前观测到的``Z轴噪声约为X/Y轴10倍''实为Z轴数据被坏帧污染所致的假象。")

rep('C1-contrib-pct',
r"（RMSE降低至经验默认的37--43\%，$p < 0.001$）",
r"（RMSE降低至经验默认的59--63\%，$p < 0.001$）")

# ============ 第2章 表3-1 tab:noise_coeff ============
rep('tab-noise_coeff',
"""        角度随机游走 (ARW) & $-0.48$ & $6.021$ & $^{\\circ}/\\sqrt{\\mathrm{h}}$ \\\\
        零偏不稳定性 (BI)   & $0.02$  & $2.72\\times10^{-3}$  & $^{\\circ}/\\mathrm{s}$ \\\\
        速率随机游走 (RRW) & $0.51$  & $6.311$  & $(^{\\circ}/\\mathrm{s})/\\sqrt{\\mathrm{h}}$ \\\\""",
"""        角度随机游走 (ARW) & $-0.48$ & $0.287$ & $^{\\circ}/\\sqrt{\\mathrm{h}}$ \\\\
        零偏不稳定性 (BI)   & $0.02$  & $1.46\\times10^{-3}$  & $^{\\circ}/\\mathrm{s}$ \\\\
        速率随机游走 (RRW) & $0.51$  & $0.031$  & $(^{\\circ}/\\mathrm{s})/\\sqrt{\\mathrm{h}}$ \\\\""")

# ============ 第2章 三轴表 tab:allan_3axis ============
rep('tab-allan_3axis',
"""        ARW ($^{\\circ}/\\sqrt{\\mathrm{h}}$) & 0.516 & 0.473 & 6.021 \\\\
        BI ($^{\\circ}/\\mathrm{s}$)        & $3.81\\times10^{-4}$ & $4.06\\times10^{-4}$ & $2.72\\times10^{-3}$ \\\\
        RRW ($(^{\\circ}/\\mathrm{s})/\\sqrt{\\mathrm{h}}$) & 0.523 & 0.491 & 6.311 \\\\
        $R_{\\text{opt}}$ (直接映射) & $7.39\\times10^{-7}$ & $6.21\\times10^{-7}$ & $1.01\\times10^{-4}$ \\\\
        $Q_{\\text{opt}}$ (直接映射) & $7.60\\times10^{-7}$ & $6.70\\times10^{-7}$ & $1.11\\times10^{-4}$ \\\\""",
"""        ARW ($^{\\circ}/\\sqrt{\\mathrm{h}}$) & 0.356 & 0.321 & 0.287 \\\\
        BI ($^{\\circ}/\\mathrm{s}$)        & $2.95\\times10^{-3}$ & $2.64\\times10^{-3}$ & $1.46\\times10^{-3}$ \\\\
        RRW ($(^{\\circ}/\\mathrm{s})/\\sqrt{\\mathrm{h}}$) & 0.240 & 0.154 & 0.031 \\\\
        $R_{\\text{opt}}$ (直接映射) & $3.51\\times10^{-7}$ & $2.86\\times10^{-7}$ & $2.29\\times10^{-7}$ \\\\
        $Q_{\\text{opt}}$ (直接映射) & $1.60\\times10^{-7}$ & $6.58\\times10^{-8}$ & $2.66\\times10^{-9}$ \\\\""")

# ============ 第2章 三轴对比段 P272 ============
rep('C2-triaxial-para',
r"    三轴对比揭示了一个重要的芯片级特征：X/Y轴（Roll/Pitch通道）的ARW和RRW系数约为Z轴（偏航通道）的1/10--1/12。这一差异具有物理根源——Z轴陀螺仪的检测质量块在面外运动模式下受到更大的空气阻尼和基底耦合效应。将X/Y轴的噪声系数按式(\ref{eq:rq_map})直接映射，得到的$R$和$Q$值在$10^{-7}$量级，远低于卡尔曼滤波数值稳定的实用范围（通常要求$R, Q \ge 10^{-6}$以避免单精度浮点下溢）。因此，对于低噪声通道，直接映射的参数需设立最小实用约束。本文在Pitch/Roll通道实验中采用Z轴的Allan优化参数作为保守上界（$R=1.01\times10^{-4}, Q=1.11\times10^{-4}$），虽偏离X/Y轴的理论最优值，但保证了滤波器数值稳定性——实验结果表明这一保守选择仍显著优于经验默认值。",
r"    清洗CRC坏帧后，三轴噪声系数处于同一量级：ARW为0.287--0.356$^{\circ}/\sqrt{\mathrm{h}}$，RRW为0.031--0.240$(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$，三轴ARW差异小于25\%。逐轴直接映射得到的$R_{\text{opt}}$（X/Y/Z）为$3.51/2.86/2.29\times10^{-7}$，$Q_{\text{opt}}$为$1.60\times10^{-7}/6.58\times10^{-8}/2.66\times10^{-9}$。三点说明：（1）此前草稿中``X/Y轴噪声约为Z轴1/10''的轴间差异，是Z轴静态数据被17帧CRC坏帧（陀螺样本达$\pm232^{\circ}/\mathrm{s}$）及若干幅值超$\pm5^{\circ}/\mathrm{s}$尖峰污染所致的假象，清洗后该假象消失；（2）三轴$R/Q$差异显著（X 2.2 / Y 4.3 / Z 86.4），反映各轴ARW与RRW的相对构成不同，故参数映射必须逐轴进行，不能以单轴参数外推到全通道；（3）低噪声通道直接映射的$Q$低至$10^{-8}\sim10^{-9}$量级，接近单精度浮点下界，但在采用双精度离线滤波（第4章实验四）时仍可稳定运行，本文对Pitch/Roll通道即采用其各自轴标定的$R/Q$。")

# ============ 第2章 §2.4.3 映射数值 ============
rep('C2-map-NK',
r"$N=6.021\,^{\circ}/\sqrt{\mathrm{h}}$和$K=6.311\,(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$",
r"Z轴$N=0.287\,^{\circ}/\sqrt{\mathrm{h}}$和$K=0.031\,(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$")

rep('C2-rq-value',
r"""            R_{\text{opt}} &= \frac{6.021^2}{3600 \times 100} \approx 0.000101\;(^{\circ 2}) \\
            Q_{\text{opt}} &= \frac{6.311^2}{3600 \times 100} \approx 0.000111\;(^{\circ 2})""",
r"""            R_{\text{opt}} &= \frac{0.287^2}{3600 \times 100} \approx 2.29\times10^{-7}\;(^{\circ 2}) \\
            Q_{\text{opt}} &= \frac{0.031^2}{3600 \times 100} \approx 2.66\times10^{-9}\;(^{\circ 2})""")

rep('C2-param-para',
r"    优化值与常见经验默认值（$R=0.1,\ Q=0.001$）的对比如表~\ref{tab:param_compare}所列。从比值可以看出，经验默认值在$R$上偏高约990倍（即对测量噪声方差的估计过于保守，滤波器过度依赖模型预测、动态响应迟缓），在$Q$上偏高约8倍（即对过程噪声的估计偏保守）。$R/Q$比值从默认的100（$0.1/0.001$）降至约0.91（$0.000101/0.000111$），说明Allan优化参数认为每步滤波中测量值和预测值的不确定度处于同一量级，滤波器在预测和观测之间实现更均衡的信任分配。",
r"    优化值与常见经验默认值（$R=0.1,\ Q=0.001$）的对比如表~\ref{tab:param_compare}所列。以Z轴为例，经验默认值在$R$上偏高约$4.4\times10^{5}$倍、在$Q$上偏高约$3.8\times10^{5}$倍——即经验试凑把传感器的测量噪声与过程噪声都严重高估，滤波器因此过度信任模型预测、动态响应迟缓。Allan优化后$R/Q$约为86（Z轴），与经验默认的100处于同一量级；逐轴看，Pitch/Roll通道标定的$R/Q$为4.34/2.20，比经验默认的100低约20--45倍，说明经验试凑对低噪声通道的测量/过程噪声配比估计偏保守（滤波器增益偏低）。可见基于物理标定的参数与经验试凑在偏航通道量级相当、在Pitch/Roll通道更贴近传感器实际噪声，且前者具有可追溯的物理依据。")

rep('C2-param-table',
r"""        $R$ & $0.1$   & $1.01\times10^{-4}$ & 990 \\
        $Q$ & $0.001$ & $1.11\times10^{-4}$ & 9.01 \\""",
r"""        $R$ & $0.1$   & $2.29\times10^{-7}$ & $4.4\times10^{5}$ \\
        $Q$ & $0.001$ & $2.66\times10^{-9}$ & $3.8\times10^{5}$ \\""")

# ============ 第2章 §2.6 ISS ============
rep('C26-thm-item4',
r"        \item $\lim_{\beta_{\max} \to \infty} \gamma(\beta_{\max}) \to \infty$：无上界时ISS性质丧失。",
r"        \item $\gamma(\beta_{\max})$ 一致有界，上确界为 $\sup\gamma = 1+\sqrt{R/Q_{\text{opt}}}$：即使 $\beta_{\max}\to\infty$，扰动放大仍有限。")

rep('C26-cor1',
r"""    \textbf{推论1（三区边界）。}
    代入MPU6050的Allan标定参数（$R=1.01\times10^{-4}, Q_{\text{opt}}=1.11\times10^{-4}, R/Q=0.91$）：
    \begin{enumerate}
        \item \textbf{稳健区}（$\beta_{\max} \le 11$）：$\gamma < 2.0$。滤波器保持稳定运行，扰动放大最小。实验中$\beta_{\max}=10$对应$\gamma=1.50$，恰好落于此区——解释了110次实物实验中滤波行为的稳定表现。
        \item \textbf{自适应区}（$11 < \beta_{\max} \le 328$）：$2.0 \le \gamma < 20.0$。条件依赖的安全性——在清洁观测数据上RMSE可改善，但在观测被污染时存在退化风险。
        \item \textbf{发散区}（$\beta_{\max} > 328$）：$\gamma \ge 20.0$。实用稳定性丧失——Sage-Husa（无上界）在观测失配时$Q$膨胀至$10^{7}$倍基线即落入此区。
    \end{enumerate}""",
r"""    \textbf{推论1（ISS增益的解析式与有界性）。}
    将式~(\ref{eq:kmax_kmin})代入式~(\ref{eq:iss_gain})展开可得闭式：
    \begin{equation}
        \gamma(\beta_{\max}) = \frac{\sqrt{\beta_{\max}}\,\bigl(1+\sqrt{R/Q_{\text{opt}}}\bigr)}{\sqrt{\beta_{\max}}+\sqrt{R/Q_{\text{opt}}}}
        \label{eq:iss_gain_closed}
    \end{equation}
    $\gamma$ 随 $\beta_{\max}$ 单调递增，但在 $\beta_{\max}\to\infty$ 时趋于有限上确界 $\sup\gamma = 1+\sqrt{R/Q_{\text{opt}}}$。代入清洗后逐轴Allan标定参数（表~\ref{tab:allan_3axis}）：
    \begin{itemize}
        \item \textbf{Z轴（偏航，$R/Q=86.4$）}：$\sup\gamma = 10.3$，实验中 $\beta_{\max}=10$ 对应 $\gamma=2.6$；
        \item \textbf{Y轴（俯仰，$R/Q=4.34$）}：$\sup\gamma = 3.08$，$\beta_{\max}=10$ 对应 $\gamma=1.86$；
        \item \textbf{X轴（横滚，$R/Q=2.20$）}：$\sup\gamma = 2.48$，$\beta_{\max}=10$ 对应 $\gamma=1.69$。
    \end{itemize}
    这里给出一个重要修正：由式~(\ref{eq:iss_gain})定义的ISS增益是一致有界的，其界 $1+\sqrt{R/Q}$ 仅由Allan标定的 $R/Q$ 决定，而不随 $\beta_{\max}$ 无界增长；因此有界约束 $\beta_{\max}$ 的物理价值不在于``防止发散''（$\gamma$ 恒有界、误差系统恒满足ISS），而在于把稳态增益 $K_\infty$ 限制在 $1-\alpha$ 以内，避免滤波器在观测被污染时过度追随无效观测——这正是第~\ref{sec:sage_husa}节四方法对比所揭示的机理。""")

rep('C26-cor2',
r"""    \textbf{推论2（$\beta_{\max}$安全上界的解析式）。}
    给定增益安全裕度$\alpha \in (0,1)$，要求$K_{\infty} \le 1-\alpha$，从Riccati方程解得：
    \begin{equation}
        \boxed{\beta_{\max}^* = \frac{1-\alpha}{\alpha} \cdot \frac{R}{Q_{\text{opt}}}}
        \label{eq:beta_max_formula}
    \end{equation}
    该公式将$\beta_{\max}$的选取归结为两个可量化因素：（1）Allan方差标定的$R/Q$比值——提供传感器的物理噪声先验；（2）用户指定的增益安全裕度$\alpha$——反映应用场景对激进程度的需求。

    代入MPU6050的$R/Q=0.91$：
    \begin{itemize}
        \item 保守设置（$\alpha=0.10$，$K_{\infty} \le 0.90$）：$\beta_{\max}^* = 8.2$ ——与实验采用值$\beta_{\max}=10$在数量级上吻合。
        \item 适中设置（$\alpha=0.05$，$K_{\infty} \le 0.95$）：$\beta_{\max}^* = 17.3$ ——与模糊逻辑自适应FL的$\beta_{\max}=20$接近。
    \end{itemize}""",
r"""    \textbf{推论2（$\beta_{\max}$安全上界的解析式）。}
    给定增益安全裕度$\alpha \in (0,1)$，要求稳态增益$K_{\infty} \le 1-\alpha$。由 $K_\infty = \sqrt{\beta_{\max}Q_{\text{opt}}}/(\sqrt{\beta_{\max}Q_{\text{opt}}}+\sqrt{R})$ 解得：
    \begin{equation}
        \boxed{\beta_{\max}^* = \Bigl(\frac{1-\alpha}{\alpha}\Bigr)^{2} \cdot \frac{R}{Q_{\text{opt}}}}
        \label{eq:beta_max_formula}
    \end{equation}
    该公式将$\beta_{\max}$的选取归结为两个可量化因素：（1）Allan方差标定的$R/Q$比值——提供传感器的物理噪声先验；（2）用户指定的增益安全裕度$\alpha$——反映应用场景对激进程度的需求。

    代入清洗后逐轴标定值（$R/Q$：X 2.20 / Y 4.34 / Z 86.4）：
    \begin{itemize}
        \item 保守设置（$\alpha=0.10$，$K_{\infty} \le 0.90$）：$\beta_{\max}^*$ 为 X 178 / Y 351 / Z 6994；
        \item 适中设置（$\alpha=0.05$，$K_{\infty} \le 0.95$）：$\beta_{\max}^*$ 为 X 794 / Y 1567 / Z 31172。
    \end{itemize}
    可见实验采用的 $\beta_{\max}=10$（对应 $K_\infty\approx0.6$）比式~(\ref{eq:beta_max_formula})给出的安全上界更保守；该式的意义在于给出在给定增益裕度下上界应放宽到何处的解析依据。""")

rep('C26-tail',
r"理论预测与第~\ref{sec:sage_husa}节四方法同数据对比实验的观察在数量级上一致——理论推导的$\beta_{\max}^*(\alpha=0.10)=8.2$与实验中稳健区边界$\beta_{\max}=10$吻合，从Riccati方程和ISS理论两个角度交叉验证了有界约束物理必要性。",
r"需要说明的是，实验采用的 $\beta_{\max}=10$ 并非由该公式下界约束得到，而是比公式上界更保守的选择；这一保守性恰好保证了观测被污染时滤波器不过度追随观测值（见第~\ref{sec:sage_husa}节）。")

# ============ 第3章 §3.6 Q_d ============
rep('C36-N',
r"        \mathbb{E}[n(t)] = 0,\quad \mathbb{E}[n(t)n(\tau)] = N^2\delta(t-\tau),\quad N = 1.751 \times 10^{-3}\ \mathrm{rad/s/\sqrt{Hz}}",
r"        \mathbb{E}[n(t)] = 0,\quad \mathbb{E}[n(t)n(\tau)] = N^2\delta(t-\tau),\quad N = 8.36 \times 10^{-5}\ \mathrm{rad/s/\sqrt{Hz}}")

rep('C36-K',
r"        \mathbb{E}[w_b(t)] = 0,\quad \mathbb{E}[w_b(t)w_b(\tau)] = K^2\delta(t-\tau),\quad K = 1.836 \times 10^{-3}\ \mathrm{rad/s/\sqrt{Hz}}",
r"        \mathbb{E}[w_b(t)] = 0,\quad \mathbb{E}[w_b(t)w_b(\tau)] = K^2\delta(t-\tau),\quad K = 8.99 \times 10^{-6}\ \mathrm{rad/s/\sqrt{Hz}}")

rep('C36-subst',
r"    代入标定值（$N=1.751\times10^{-3}$ rad/s/$\sqrt{\mathrm{Hz}}$，$K=1.836\times10^{-3}$ rad/s/$\sqrt{\mathrm{Hz}}$，$f_s=100$ Hz，$\Delta t=0.01$ s）：",
r"    代入清洗后Z轴标定值（$N=8.36\times10^{-5}$ rad/s/$\sqrt{\mathrm{Hz}}$，$K=8.99\times10^{-6}$ rad/s/$\sqrt{\mathrm{Hz}}$，$f_s=100$ Hz，$\Delta t=0.01$ s）：")

rep('C36-Qarw',
r"        Q_{\mathrm{ARW}} = N^2\Delta t = 3.068\times10^{-8}\ \mathrm{rad^2} = 1.007\times10^{-4}\ \mathrm{deg^2}",
r"        Q_{\mathrm{ARW}} = N^2\Delta t = 6.98\times10^{-11}\ \mathrm{rad^2} = 2.29\times10^{-7}\ \mathrm{deg^2}")

rep('C36-Qrrw',
r"        Q_{\mathrm{RRW}} = K^2\Delta t^3/3 = 1.123\times10^{-12}\ \mathrm{rad^2} = 3.688\times10^{-9}\ \mathrm{deg^2}",
r"        Q_{\mathrm{RRW}} = K^2\Delta t^3/3 = 2.69\times10^{-17}\ \mathrm{rad^2} = 8.85\times10^{-14}\ \mathrm{deg^2}")

rep('C36-Qd',
r"        Q_d = 1.007\times10^{-4}\ \mathrm{deg^2} \quad (\text{ARW贡献99.996\%})",
r"        Q_d = 2.29\times10^{-7}\ \mathrm{deg^2} \quad (\text{ARW贡献} > 99.99\%)")

rep('C36-approx-in',
r"代入$K=6.311$ (°/s)/$\sqrt{\mathrm{h}}$：",
r"代入$K=0.031$ (°/s)/$\sqrt{\mathrm{h}}$：")

rep('C36-approx-val',
r"        Q_{\mathrm{approx}} = \frac{6.311^2}{3600 \times 100} = 1.106\times10^{-4}\ \mathrm{deg^2}",
r"        Q_{\mathrm{approx}} = \frac{0.031^2}{3600 \times 100} = 2.65\times10^{-9}\ \mathrm{deg^2}")

rep('C36-concl',
r"    与理论值$Q_d = 1.007\times10^{-4}$ $\mathrm{deg}^2$的相对误差为9.9\%，在工程可接受范围内。值得指出的是，在100 Hz采样率下，$Q_d$由ARW项绝对主导（占99.996\%），RRW的贡献可忽略不计。工程近似公式虽然在形式上以RRW系数$K$为输入，但其数量级实际上与ARW主导的理论$Q_d$吻合——这是因为$N \approx K$（在数值上仅差约5\%），导致$N^2\Delta t$与$K^2/(3600f_s)$属于同一数量级。",
r"    与理论值$Q_d = 2.29\times10^{-7}$ $\mathrm{deg}^2$的相对误差高达98.8\%，二者不在同一量级。原因在于：$Q_d$由ARW项绝对主导（$N^2\Delta t$，占$99.99\%$以上），而工程近似公式以RRW系数$K$为输入；清洗后Z轴$N/K \approx 9.3$（ARW显著大于RRW，$R/Q=86.4$），故$K^2/(3600f_s)$严重低估了过程噪声。这说明工程近似式~(\ref{eq:rq_map})仅在$N\approx K$时碰巧接近严格值，当ARW与RRW量级分离时会显著偏离。因此在正式参数整定时，应以严格式 $Q_d=N^2\Delta t+K^2\Delta t^3/3$ 为准，第2.5节的工程近似式仅作量级估计。")

rep('C36-R',
r"    本文用陀螺仪ARW映射$R$（$R=0.000101$）是一种保守的工程近似。其效果是使$R/Q \approx 0.91$，滤波器以中等增益追踪加速度计观测值。当观测模型正确时（如姿态估计中的roll/pitch通道），这种低$R$配置有利于快速收敛；但当观测模型错误时（如水平面偏航通道），低$R$反而导致滤波器过度追随无效的观测值。这一双刃剑效应在第四章的实验结果中得到了充分验证。",
r"    本文用陀螺仪ARW映射$R$（Z轴$R=2.29\times10^{-7}$）是一种保守的工程近似。其效果是使$R/Q \approx 86$（Z轴），滤波器以较低增益运行、更信任模型预测。值得注意的是，该配置（$R>Q$、低增益）与经验默认（$R/Q=100$）方向一致，而与此前受污染标定得到的 $R/Q\approx0.91$（高增益、信任观测）恰好相反——污染标定曾给出与真实物理相反的结论。这一效应在第四章的实验结果中得到了充分验证。")

# ============ 第4章 参数组表 tab:param_groups ============
rep('C4-paramgroups',
r"""        B & Allan固定 & $R=1.01{\times}10^{-4}$，$Q=1.11{\times}10^{-4}$ & 无 \\
        C & Allan自适应 & $R=1.01{\times}10^{-4}$，$Q_{\text{base}}=1.11{\times}10^{-4}$ & 在线自适应$Q$（$\beta_{\max}=10$） \\""",
r"""        B & Allan固定 & 逐轴Allan标定：Pitch $2.86{\times}10^{-7}/6.58{\times}10^{-8}$；Roll $3.51{\times}10^{-7}/1.60{\times}10^{-7}$ & 无 \\
        C & Allan自适应 & 同B，自适应$Q$（$\beta_{\max}=10$） & 在线自适应$Q$ \\""")

rep('C4-paramgroups-note',
r"""\end{table}

其中，A组代表目前工程中常见的经验试凑做法""",
r"""\end{table}

\noindent\footnotesize 注：实验一至三（偏航通道）部署于下位机时，B/C组采用当时标定的Z轴Allan参数（$R=1.01{\times}10^{-4}$，$Q=1.11{\times}10^{-4}$，对应本文清洗前的标定结果）；实验四（Pitch/Roll）为离线处理，采用清洗后逐轴标定参数（Pitch用Y轴$2.86{\times}10^{-7}/6.58{\times}10^{-8}$，Roll用X轴$3.51{\times}10^{-7}/1.60{\times}10^{-7}$）。实验一至三的结论（PID反馈为纯陀螺积分、偏航观测模型失配）不依赖$R/Q$的具体取值。\normalsize

其中，A组代表目前工程中常见的经验试凑做法""")

# ============ 第4章 实验四离线参数段 P842 ============
rep('C4-842',
r"""两组通道采用与偏航通道相同的Allan优化参数（$R_{\text{opt}}=1.01\times10^{-4}$，$Q_{\text{opt}}=1.11\times10^{-4}$）作为保守上界——第2章的三轴Allan方差分析表明X/Y轴噪声约为Z轴的1/10，直接映射得到的$R$值极小（$\sim10^{-7}$量级），在实际滤波中可能引起数值不稳定。""",
r"""两组通道分别采用各自轴的清洗后Allan标定参数——Pitch通道用Y轴（$R=2.86\times10^{-7}$，$Q=6.58\times10^{-8}$，$R/Q=4.34$），Roll通道用X轴（$R=3.51\times10^{-7}$，$Q=1.60\times10^{-7}$，$R/Q=2.20$）。第2章剔除CRC坏帧后的三轴Allan方差分析表明三轴噪声处于同一量级，逐轴映射得到的$R$在$10^{-7}$量级、$Q$在$10^{-9}\sim10^{-7}$量级；虽接近单精度浮点下界，但在离线双精度滤波（本实验）中可稳定运行。""")

# ============ 第4章 汇总表 tab:summary ============
rep('C4-summary-pitch',
r"        Pitch RMSE($^\circ$) & 1.251 & 0.467 & 0.467 & 14.31 & 0.698 & 0.042 & 0.325 \\",
r"        Pitch RMSE($^\circ$) & 1.251 & 0.790 & 0.790 & 14.31 & 0.698 & 0.042 & 0.325 & 13.52 \\")

rep('C4-summary-roll',
r"        Roll RMSE($^\circ$) & 2.014 & 0.873 & 0.873 & 43.37 & 1.299 & 0.037 & 0.693 \\",
r"        Roll RMSE($^\circ$) & 2.014 & 1.191 & 1.191 & 43.37 & 1.299 & 0.037 & 0.693 & 42.18 \\")

# ============ 第4章 t 检验表 tab:ttest ============
rep('C4-ttest-pitch',
r"        Pitch通道 & A vs B & $-$9.46 & 0.0000 & 2.99 & 高度显著 \\",
r"        Pitch通道 & A vs B & $-$8.97 & 0.0000 & 2.84 & 高度显著 \\")

rep('C4-ttest-roll',
r"        Roll通道 & A vs B & $-$7.85 & 0.0000 & 2.48 & 高度显著 \\",
r"        Roll通道 & A vs B & $-$8.74 & 0.0000 & 2.76 & 高度显著 \\")

# ============ 第4章 三通道交叉验证 P1025 ============
rep('C4-1025a',
r"Pitch和Roll通道Allan固定方案的RMSE分别为0.467$^\circ$和0.873$^\circ$，经验默认方案分别为1.251$^\circ$和2.014$^\circ$，提升幅度分别为2.68$\times$和2.31$\times$。",
r"Pitch和Roll通道Allan固定方案的RMSE分别为0.790$^\circ$和1.191$^\circ$，经验默认方案分别为1.251$^\circ$和2.014$^\circ$，提升幅度分别为1.58$\times$和1.69$\times$。")

rep('C4-1025b',
r"观测模型正确时，Allan优化的$R/Q\approx0.91$使RMSE降低至经验默认的37--43\%",
r"观测模型正确时，Allan优化的逐轴$R/Q$（Pitch 4.34、Roll 2.20）使RMSE降低至经验默认的59--63\%")

# ============ 第4章 互补滤波对比 P1041 ============
rep('C4-1041',
r"RMSE（0.467$^\circ$、0.873$^\circ$）优于典型互补滤波器",
r"RMSE（0.790$^\circ$、1.191$^\circ$）优于典型互补滤波器")

# ============ 第4章 核心结论 P1058 ============
rep('C4-1058',
r"在Pitch通道，Allan固定优化（B组）的RMSE为0.467$^\circ$，仅为经验默认（A组，1.251$^\circ$）的37\%，提升2.68$\times$（$p < 0.001$）。Roll通道结果一致：RMSE从2.014$^\circ$降至0.873$^\circ$，提升2.31$\times$（$p < 0.001$）。",
r"在Pitch通道，Allan固定优化（B组）的RMSE为0.790$^\circ$，为经验默认（A组，1.251$^\circ$）的63\%，提升1.58$\times$（$p < 0.001$）。Roll通道结果一致：RMSE从2.014$^\circ$降至1.191$^\circ$，提升1.69$\times$（$p < 0.001$）。")

rep('C4-1060',
r"在观测模型正确的Pitch和Roll通道，Allan优化的$R/Q$可提供2.3--2.7$\times$的RMSE提升",
r"在观测模型正确的Pitch和Roll通道，Allan优化的逐轴$R/Q$可提供1.6--1.7$\times$的RMSE提升")

# ============ 第4章 准则一 P1064 ============
rep('C4-1064',
r"Allan优化的$R/Q\approx0.91$使RMSE降低至经验默认的37--43\%（Pitch: 0.467$^\circ$ vs 1.251$^\circ$；Roll: 0.873$^\circ$ vs 2.014$^\circ$）",
r"Allan优化的逐轴$R/Q$（Pitch 4.34、Roll 2.20）使RMSE降低至经验默认的59--63\%（Pitch: 0.790$^\circ$ vs 1.251$^\circ$；Roll: 1.191$^\circ$ vs 2.014$^\circ$）")

# ============ 第4章 五准则扩展 P1187/P1189 ============
rep('C4-1187',
r"Pitch/Roll通道Allan优化$R/Q\approx0.91$使RMSE降低至37--43\%（$p<0.001$）",
r"Pitch/Roll通道Allan优化逐轴$R/Q$使RMSE降低至59--63\%（$p<0.001$）")

rep('C4-1189',
r"式(\ref{eq:beta_max_formula})给出了$\beta_{\max}$安全上界的解析公式——$\beta_{\max}^* = \frac{1-\alpha}{\alpha} \cdot R/Q_{\text{opt}}$，仅依赖Allan方差标定的$R/Q$值和用户指定的增益安全裕度$\alpha$。对于MPU6050（$R/Q=0.91$），$\alpha=0.10$（保守）得$\beta_{\max}^*=8.2$，与实验中$\beta_{\max}=10$的稳健表现一致。",
r"式(\ref{eq:beta_max_formula})给出了$\beta_{\max}$安全上界的解析公式——$\beta_{\max}^* = (\frac{1-\alpha}{\alpha})^{2} \cdot R/Q_{\text{opt}}$，仅依赖Allan方差标定的$R/Q$值和用户指定的增益安全裕度$\alpha$。对于MPU6050的Pitch通道（$R/Q=4.34$），$\alpha=0.10$（保守）得$\beta_{\max}^*=351$——远高于实验采用的$\beta_{\max}=10$，说明实验取值是比理论安全上界更保守的选择。")

# ============ 第4章 研究不足 P1442 ============
rep('C4-1442',
r"X/Y轴噪声极小导致直接映射的$R$值低于实际可用范围（约$10^{-7}$量级），需建立基于通道噪声量级的最小实用参数约束准则，解决低噪声通道数值不稳定问题。",
r"清洗坏帧后三轴噪声处于同一量级（ARW 0.287--0.356），逐轴直接映射的$R$为$2.29\sim3.51\times10^{-7}$、$Q$低至$10^{-9}$量级，接近单精度浮点下界，需建立低噪声通道的最小实用参数约束准则以保证数值稳定。")

# ============ 第5章 动态仿真输入 P1350 ============
rep('C5-1350',
r"基于MPU6050实测Allan方差噪声参数（ARW=6.02\,$^{\circ}/\sqrt{\mathrm{h}}$，RRW=6.31\,$(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$）生成合成陀螺噪声",
r"基于MPU6050实测Allan方差噪声参数（本文清洗前发布的Z轴系数：ARW=6.02\,$^{\circ}/\sqrt{\mathrm{h}}$，RRW=6.31\,$(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$；清洗后为ARW=0.287、RRW=0.031，见第2章）生成合成陀螺噪声")

rep('C5-1350b',
r"使用Allan推导$R/Q=0.91$的卡尔曼滤波器作为强基线",
r"使用Allan推导参数的卡尔曼滤波器作为强基线")

rep('C5-1358',
r"Allan推导$R/Q=0.91$的Kalman滤波器在合成ARW+RRW高斯噪声上实现最低RMSE（1.00\,$^{\circ}$/s），经验$R/Q=100$的Kalman略逊（1.03\,$^{\circ}$/s）。这一正一反两个事实在同一数据集上同时验证了Allan$\to R/Q$映射公式的正确性。",
r"Allan推导参数的Kalman滤波器在合成ARW+RRW高斯噪声上实现最低RMSE（1.00\,$^{\circ}$/s），经验$R/Q=100$的Kalman与之相当（1.03\,$^{\circ}$/s）。这一事实验证了Allan$\to R/Q$映射在噪声模型正确时的有效性。需说明：本节仿真的合成噪声基于本文清洗前发布的Z轴系数生成，其绝对RMSE幅值与噪声幅值成正比；清洗后Z轴系数（ARW=0.287、RRW=0.031）对应的绝对RMSE等比缩小，但Kalman在噪声模型正确时保持最优这一结论由噪声的统计形式而非幅值决定，故不受影响。")

# ============ 第5章 跨传感器表 P1397 ============
rep('C5-1397',
r"MPU6050 & 消费 & 6.02 & 6.31 & 0.91 \\",
r"MPU6050$^{\dagger}$ & 消费 & 0.287 & 0.031 & 86.4 \\")

rep('C5-1397-note',
r"跨传感器对比揭示了两个关键发现：（1）ARW和RRW分别跨201$\times$和2103$\times$范围，$R/Q$从消费级的0.43--2.05变化至导航级的100——验证了通用固定$R/Q$值（如经验主义100）仅在高精度传感器上成立，对消费级MEMS必须逐型号标定；",
r"\noindent\footnotesize $^{\dagger}$ 本表MPU6050行为本文实测（CRC坏帧清洗后）；其余传感器为厂商数据手册典型值，仅作量级对比。\normalsize" "\n\n"
r"跨传感器对比揭示了两个关键发现：（1）ARW和RRW分别跨约200$\times$和2000$\times$范围，$R/Q$从消费级的0.43--86.4、经工业级18.1、战术级81.0变化至导航级的100，跨度极大——验证了通用固定$R/Q$值（如经验主义100）并不能适用于全部传感器，对消费级MEMS必须逐型号标定；")

# ============ 第6章 总结 ============
rep('C6-1427',
r"提取了MPU6050三轴陀螺仪的固有噪声系数（Z轴ARW=6.021~$^{\circ}/\sqrt{\mathrm{h}}$，RRW=6.311~$(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$），揭示了X/Y轴噪声约为Z轴1/10的轴间差异。建立了ARW$\to R$和RRW$\to Q$的工程映射（$R/Q$从100调整至0.91），连续-离散理论验证误差9.9\%。",
r"提取了MPU6050三轴陀螺仪的固有噪声系数（剔除CRC坏帧后三轴ARW=0.287--0.356~$^{\circ}/\sqrt{\mathrm{h}}$、RRW=0.031--0.240~$(^{\circ}/\mathrm{s})/\sqrt{\mathrm{h}}$，三轴量级一致；此前观测到的``Z轴噪声约为X/Y轴10倍''实为坏帧污染假象）。建立了ARW$\to R$和RRW$\to Q$的逐轴工程映射（$R/Q$为2.2、4.3、86.4），并指出严格过程噪声$Q_d=N^2\Delta t+K^2\Delta t^3/3$与仅取RRW的工程近似式在ARW与RRW量级分离时存在显著差异。")

rep('C6-1429',
r"推导了三区分类边界（推论1：稳健区$\beta_{\max}\le11$、自适应区$\beta_{\max}\in(11,328]$、发散区$\beta_{\max}>328$）和$\beta_{\max}$安全上界的解析公式（推论2：$\beta_{\max}^* = \frac{1-\alpha}{\alpha} \cdot R/Q_{\text{opt}}$）。理论预测（保守$\alpha=0.10$得$\beta_{\max}^*=8.2$，与实验$\beta_{\max}=10$一致）与四方法同数据对比实验的观察在数量级上吻合。",
r"推导了ISS增益的闭式解$\gamma(\beta_{\max})=\sqrt{\beta_{\max}}(1+\sqrt{R/Q})/(\sqrt{\beta_{\max}}+\sqrt{R/Q})$及其一致上确界$\sup\gamma=1+\sqrt{R/Q_{\text{opt}}}$，并据此给出$\beta_{\max}$安全上界的解析公式（推论2：$\beta_{\max}^* = (\frac{1-\alpha}{\alpha})^{2} \cdot R/Q_{\text{opt}}$）。该式表明实验采用的$\beta_{\max}=10$远低于理论安全上界（Pitch通道$\alpha=0.10$时为351），是更为保守的取值。")

rep('C6-1431',
r"Allan优化$R/Q$提供2.3--2.7$\times$ RMSE提升（$p < 0.001$）。滤波-控制闭环仿真验证表明，Allan优化参数在动态倾斜场景中的KF估计精度提升3.2--3.5$\times$。",
r"Allan优化逐轴$R/Q$提供1.6--1.7$\times$ RMSE提升（$p < 0.001$）。")

print('\nFAILS:', fails)
if '--write' in sys.argv and not fails:
    io.open(TEX, 'w', encoding='utf-8').write(s)
    print('WROTE %s (len %d -> %d)' % (TEX, orig_len, len(s)))
else:
    print('dry-run / has-fails: no write')
