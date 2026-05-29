function [R_opt, Q_opt] = calc_optimal_RQ(params, fs)
% calc_optimal_RQ  根据 Allan 方差参数计算卡尔曼滤波的 R 和 Q
%   [R_opt, Q_opt] = calc_optimal_RQ(params, fs)
%   输入：
%       params : 结构体，至少包含 angle_random_walk 和 rate_random_walk 字段
%       fs     : 采样率 (Hz)
%   输出：
%       R_opt  : 测量噪声协方差
%       Q_opt  : 过程噪声协方差（角度状态）
%
%   注意：若 rate_random_walk 为 NaN，则 Q_opt 返回 NaN。

if nargin < 2
    error('请提供 params 和采样率 fs');
end

N = params.angle_random_walk;   % °/√h
K = params.rate_random_walk;    % (°/s)/√h

if isnan(N)
    error('angle_random_walk 缺失，无法计算 R');
end

dt = 1 / fs;

% 测量噪声协方差 R (单位：角度^2)
% N 单位为 °/√h，需转换为 °：
%   (1) √h → √s 除以 60（即 √3600 ）
%   (2) 乘以 √(dt) 将功率谱密度转为离散采样方差
%   (3) 合并为：sigma_meas = N * sqrt(dt) / 60
%   注：除以 60 来源于 √(1h/1s) = √3600 = 60
sigma_meas = (N / 60) * sqrt(dt);
R_opt = sigma_meas^2;

% 过程噪声协方差 Q (角度状态，单位：角度^2)
if ~isnan(K)
    sigma_q = (K / 60) * sqrt(dt);
    Q_opt = sigma_q^2;
else
    Q_opt = NaN;
end

fprintf('优化后的 R = %.4e\n', R_opt);
fprintf('优化后的 Q = %.4e\n', Q_opt);
end