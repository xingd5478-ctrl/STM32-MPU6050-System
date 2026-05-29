function demo_modal_analysis()
%% ========== 模态分析演示脚本 ==========
% 展示完整的模态分析流程:
%   1. 生成多自由度系统的仿真振动数据
%   2. 使用FDD识别固有频率和振型
%   3. 估计阻尼比（半功率带宽法 + 对数衰减法）
%   4. MAC矩阵验证模态识别质量
%   5. 3D振型可视化
%
% 使用方法:
%   >> demo_modal_analysis
%
% 注: 此演示使用合成数据，替换为真实MPU6050采集数据即可分析实际结构

clear; close all; clc;
fprintf('===== 模态分析演示 =====\n\n');

%% 1. 生成仿真数据: 三自由度系统响应

fs = 100;                % 采样率 (Hz)
T = 60;                  % 时长 (秒)
t = (0:1/fs:T-1/fs)';    % 时间轴
N = length(t);
fprintf('生成仿真数据: %d 秒 @ %d Hz, %d 点\n', T, fs, N);

% 定义3个自由度的真实模态参数
true_freqs = [5.2, 12.8, 22.5];      % 固有频率 (Hz)
true_damping = [0.015, 0.008, 0.012]; % 阻尼比
true_omegas = 2*pi * true_freqs;       % 角频率 (rad/s)

% 振型矩阵 (3个测点 x 3阶模态)
phi = [
    1.000,  0.800,  0.500;
    0.600, -0.400,  0.900;
    0.300, -0.900, -0.600;
];

% 生成响应: 白噪声激励下的MDOF系统
rng(42);
excitation = randn(N, 1);

% 带通滤波激励 (保留关心频带内的能量)
[b, a] = butter(4, [3 30]/(fs/2), 'bandpass');
excitation = filtfilt(b, a, excitation);

% 模态坐标响应 (Duhamel积分近似)
q = zeros(N, 3);
for m = 1:3
    omega_n = true_omegas(m);
    zeta_m = true_damping(m);
    omega_d = omega_n * sqrt(1 - zeta_m^2);

    % 脉冲响应函数
    h = exp(-zeta_m*omega_n*t) .* sin(omega_d*t) / (omega_d);
    q(:,m) = conv(excitation, h, 'same') * fs;
end

% 物理坐标响应: y = Phi * q
% 3个测点，每点3轴 => 9通道
y = phi * q';  % [3 x N]

% 添加测量噪声
noise_level = 0.05;
y = y + noise_level * std(y, 2) .* randn(size(y));

fprintf('真实模态参数:\n');
for m = 1:3
    fprintf('  模态 %d: f = %.1f Hz, ζ = %.2f%%\n', ...
        m, true_freqs(m), true_damping(m)*100);
end
fprintf('\n');

%% 2. 时间域显示

figure('Name', '仿真响应数据', 'Position', [100 100 1000 500]);
for ch = 1:3
    subplot(3,1,ch);
    plot(t(1:5*fs), y(ch, 1:5*fs), 'b-');
    ylabel(sprintf('测点%d', ch));
    grid on;
    if ch == 1, title('仿真加速度响应 (前5秒)'); end
end
xlabel('时间 (s)');

%% 3. FDD模态识别

fprintf('运行FDD频域分解...\n');
fdd = modal.FDD(y, fs, 'NFFT', 2048, 'Overlap', 0.667);
fdd.run();

% 自动模态识别
[freqs, shapes, damping] = fdd.identifyModes(...
    'MinPeakHeight', 0.08, ...
    'MaxModes', 5, ...
    'FreqRange', [3 28]);

fprintf('\nFDD识别结果:\n');
for m = 1:length(freqs)
    fprintf('  模态 %d: f = %.2f Hz (真实: %.1f), ζ = %.2f%%\n', ...
        m, freqs(m), true_freqs(min(m,end)), damping{m}*100);
end

% 绘制FDD奇异值谱
fdd.plotSingularValues('FreqRange', [0 35]);
fdd.plotModeShapes();

%% 4. 半功率带宽法阻尼估计

fprintf('\n半功率带宽法阻尼估计...\n');
for ch = 1:3
    figure('Name', sprintf('测点 %d - 半功率带宽阻尼', ch));
    [zeta_hp, info_hp] = half_power_damping(y(ch,:)', fs, ...
        'FreqRange', [3 28], 'MinPeakDist', 3);
    if ~isempty(zeta_hp)
        fprintf('  测点%d 识别频率: ', ch);
        fprintf('%.2f ', info_hp.freqs);
        fprintf('\n  阻尼比: ');
        fprintf('%.2f%% ', zeta_hp*100);
        fprintf('\n');
    end
end

%% 5. MAC矩阵验证

fprintf('\n计算MAC矩阵...\n');

% 真实振型 (转置使MAC兼容)
true_shapes = cell(3,1);
for m = 1:3
    true_shapes{m} = phi(:, m) / max(abs(phi(:, m)));
end

% FDD识别振型
identified_shapes = shapes;

% 比较MAC
n_true = length(true_shapes);
n_id = length(identified_shapes);
mac_matrix = zeros(n_true, n_id);

for i = 1:n_true
    vi = true_shapes{i}(:);
    for j = 1:n_id
        vj = identified_shapes{j}(:);
        mac_matrix(i,j) = abs(vi'*vj)^2 / ((vi'*vi)*(vj'*vj));
    end
end

figure('Name', 'MAC: 真实 vs 识别', 'Position', [100 100 500 400]);
imagesc(mac_matrix);
colormap(parula);
colorbar;
caxis([0 1]);
for i = 1:n_true
    for j = 1:n_id
        text(j, i, sprintf('%.3f', mac_matrix(i,j)), ...
            'HorizontalAlignment', 'center', 'FontSize', 11, ...
            'Color', 'w'*(mac_matrix(i,j)<0.5) + 'k'*(mac_matrix(i,j)>=0.5));
    end
end
xlabel('FDD识别模态');
ylabel('真实模态');
title('MAC矩阵: 真实振型 vs FDD识别振型');
axis equal tight;
set(gca, 'XTick', 1:n_id, 'YTick', 1:n_true);

fprintf('\nMAC对角值 (识别质量指标):\n');
for i = 1:min(n_true, n_id)
    fprintf('  模态 %d: MAC = %.3f %s\n', ...
        i, mac_matrix(i,i), ...
        iif(mac_matrix(i,i) > 0.9, '✅ 优秀', ...
        iif(mac_matrix(i,i) > 0.7, '✓ 良好', '⚠ 较差')));
end

%% 6. 3D振型可视化

fprintf('\n生成3D振型动画...\n');

% 构建简支梁模型 (9个节点)
n_nodes = 9;
L = 8;
x = linspace(0, L, n_nodes)';
nodes = [x, zeros(n_nodes, 1), zeros(n_nodes, 1)];
elements = [(1:n_nodes-1)', (2:n_nodes)'];

viewer = modal.ModeShapeViewer(nodes, elements, ...
    'Type', 'Beam', 'ScaleFactor', 0.3, 'FigureTitle', '模态振型动画演示');

% 添加识别的模态 (在梁上插值)
x_query = linspace(0, L, n_nodes)';
x_meas = linspace(0, L, size(y,1))';

for m = 1:min(3, length(freqs))
    % 将识别振型插值到梁节点上
    shape_3dof = real(shapes{m});
    shape_interp = interp1(x_meas, shape_3dof, x_query, 'pchip');
    mode_shape = [shape_interp, zeros(n_nodes, 1), zeros(n_nodes, 1)];
    viewer.addMode(freqs(m), mode_shape, ...
        'Label', sprintf('FDD识别 f=%.2fHz ζ=%.2f%%', freqs(m), damping{m}*100));
end

viewer.show(1);
fprintf('  按 Space 播放/暂停\n');
fprintf('  按 ← → 切换模态\n');
fprintf('  按 +/- 调节变形缩放\n');

%% 7. 汇总报告

fprintf('\n========== 模态分析汇总报告 ==========\n');
fprintf('数据信息: %d 通道, %d 秒, %d Hz\n', size(y,1), T, fs);
fprintf('分析方法: FDD (频域分解)\n');
fprintf('\n识别模态参数:\n');
fprintf('%-8s %-15s %-15s %-15s %-15s\n', ...
    '模态', '频率(Hz)', '阻尼比(%)', '真实频率', 'MAC');
fprintf('%-8s %-15s %-15s %-15s %-15s\n', ...
    '------', '-----------', '-----------', '-----------', '-----------');
for m = 1:min(length(freqs), 3)
    mac_val = mac_matrix(min(m,n_true), min(m,n_id));
    fprintf('%-8d %-15.2f %-15.2f %-15.1f %-15.3f\n', ...
        m, freqs(m), damping{m}*100, true_freqs(min(m,end)), mac_val);
end
fprintf('\n======================================\n');

% 辅助内联函数
function s = iif(cond, t, f)
    if cond, s = t; else, s = f; end
end

fprintf('\n演示完成！\n');
