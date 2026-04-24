function results = run_all(data, fs)
% run_all  一键 Allan 分析并计算优化 R/Q
%   输入 data：陀螺仪 Z 轴角速度向量（°/s）, fs：采样率 (Hz)
%   输出 results：包含 tau, adev, params, R_opt, Q_opt 的结构体

if nargin < 2
    error('需要输入数据向量和采样率 fs');
end

% Allan 方差分析
[tau, adev, params] = computeAllan(data, fs, true);

% 提取速率随机游走（如果 computeAllan 中没有自动计算）
if ~isfield(params, 'rate_random_walk')
    long_tau_idx = tau > 100;
    if sum(long_tau_idx) > 5
        [~, idx_300] = min(abs(tau - 300));
        K = adev(idx_300) * sqrt(300);  % (°/s)/√h
        params.rate_random_walk = K;
    else
        params.rate_random_walk = NaN;
    end
end

% 计算优化参数
[R_opt, Q_opt] = calc_optimal_RQ(params, fs);

% 组装结果
results.tau = tau;
results.adev = adev;
results.params = params;
results.R_opt = R_opt;
results.Q_opt = Q_opt;

fprintf('\n========== 结果汇总 ==========\n');
fprintf('角度随机游走 N = %.4f  °/√h\n', params.angle_random_walk);
fprintf('零偏不稳定性 B = %.4f  °/s\n', params.bias_instability);
fprintf('速率随机游走 K = %.4f  (°/s)/√h\n', params.rate_random_walk);
fprintf('优化 R = %.4e\n', R_opt);
fprintf('优化 Q = %.4e\n', Q_opt);

% 保存结果
timestamp = datestr(now, 'yyyymmdd_HHMMSS');
save(['allan_results_' timestamp '.mat'], 'results');
fprintf('结果已保存至 allan_results_%s.mat\n', timestamp);
end