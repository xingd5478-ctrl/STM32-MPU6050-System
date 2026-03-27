function [tau, adev, params] = computeAllan(data, fs, plotFlag)
% 计算Allan方差并识别噪声参数
if nargin < 3
    plotFlag = true;
end

[avar, tau] = allanvar(data, 'octave', fs);
adev = sqrt(avar);

% 拟合参数
logtau = log10(tau);
logadev = log10(adev);
valid = isfinite(logtau) & isfinite(logadev);
logtau = logtau(valid);
logadev = logadev(valid);
tau = tau(valid);
adev = adev(valid);

% 识别角度随机游走（斜率-1/2）
[~, idx_1] = min(abs(tau - 1));
window = 5;
idx_arw = max(1, idx_1-window):min(length(tau), idx_1+window);
if length(idx_arw) >= 3
    p = polyfit(logtau(idx_arw), logadev(idx_arw), 1);
    N = 10^p(2);
    params.angle_random_walk = N * 60; % 转换为 °/√h
else
    params.angle_random_walk = NaN;
end

% 零偏不稳定性
[min_val, min_idx] = min(adev);
params.bias_instability = min_val;

if plotFlag
    figure('Name', 'Allan方差');
    loglog(tau, adev, 'b-', 'LineWidth', 2);
    xlabel('\tau (s)'); ylabel('\sigma(\tau)');
    title('Allan方差分析');
    grid on;
    fprintf('角度随机游走: %.3f °/√h\n', params.angle_random_walk);
    fprintf('零偏不稳定性: %.3e °/s\n', params.bias_instability);
end
end