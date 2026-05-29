function run_filter_comparison()
% 批处理对比不同滤波算法
% 使用方法：在命令窗口输入 run_filter_comparison

%% 1. 加载原始数据
[filename, pathname] = uigetfile('*.mat', '选择包含原始数据的 MAT 文件');
if isequal(filename,0), return; end
load(fullfile(pathname, filename));

% 提取原始加速度或角度数据（这里以 X 轴加速度为例）
if isfield(exportData, 'MPU6050_Data')
    data_struct = exportData.MPU6050_Data;
    if isfield(data_struct, 'AccX')
        raw_data = data_struct.AccX(1:min(5000,end));
    else
        error('数据中未找到 AccX 字段');
    end
else
    error('文件格式不符合预期');
end

% 获取采样率
if isfield(data_struct, 'metadata') && isfield(data_struct.metadata, 'sampleRate_Hz')
    fs = data_struct.metadata.sampleRate_Hz;
else
    fs = 100;
    fprintf('未找到采样率，使用默认 100 Hz\n');
end

% 检查陀螺仪数据
has_gyro = false;
gyro_data = [];
if isfield(data_struct, 'GyroX')
    gyro_data = data_struct.GyroX(1:min(5000,end));
    has_gyro = true;
    fprintf('已检测到陀螺仪数据，将用于互补滤波测试\n');
else
    fprintf('未检测到陀螺仪数据，互补滤波将跳过\n');
end

%% 2. 定义要测试的滤波器列表
% 注：互补滤波和自适应卡尔曼需要陀螺仪角速度/加速度缓冲区等额外输入，
% 在单通道加速度对比场景下无法正确运行，故此处仅对比可直接处理一维数据的滤波器。
filters = {
    '移动平均滤波', 5;
    '移动平均滤波', 15;
    '巴特沃斯低通滤波', 5;
    '巴特沃斯低通滤波', 10;
    '中值滤波', 5;
    '中值滤波', 11;
    '指数加权移动平均', 30;
    '指数加权移动平均', 70;
};

%% 3. 创建结果表格
results = table();
results.Filter = cell(size(filters,1),1);
results.Parameter = zeros(size(filters,1),1);
results.RMSE = zeros(size(filters,1),1);
results.SNR_dB = zeros(size(filters,1),1);
results.Time_ms = zeros(size(filters,1),1);
results.Status = cell(size(filters,1),1);  % 新增状态列，标记是否成功

%% 4. 循环测试
fprintf('开始测试 %d 种滤波器配置...\n', size(filters,1));
for i = 1:size(filters,1)
    filter_name = filters{i,1};
    param = filters{i,2};
    fprintf('正在测试: %s, 参数=%.1f ...', filter_name, param);
    
    % 初始化状态
    state = struct();
    filtered = zeros(size(raw_data));
    tic;
    success = true;
    for k = 1:length(raw_data)
        if has_gyro
            gyro_rate = gyro_data(k);
        else
            gyro_rate = [];
        end
        try
            [filtered(k), state] = apply_filter_generic(raw_data(k), filter_name, param, state, fs, gyro_rate);
        catch ME
            warning('滤波器 %s 测试失败: %s', filter_name, ME.message);
            success = false;
            break;
        end
    end
    elapsed = toc * 1000;
    
    if success
        % 计算指标
        diff = raw_data - filtered;
        rmse = sqrt(mean(diff.^2));
        snr = 10*log10(var(raw_data) / var(diff));
        results.RMSE(i) = rmse;
        results.SNR_dB(i) = snr;
        results.Time_ms(i) = elapsed;
        results.Status{i} = '成功';
        fprintf(' RMSE=%.2f, SNR=%.1f dB, 耗时=%.1f ms\n', rmse, snr, elapsed);
    else
        results.RMSE(i) = NaN;
        results.SNR_dB(i) = NaN;
        results.Time_ms(i) = NaN;
        results.Status{i} = '失败（缺少数据）';
        fprintf(' 跳过（缺少必要数据）\n');
    end
    results.Filter{i} = filter_name;
    results.Parameter(i) = param;
end

%% 5. 显示结果表格
disp(results);

%% 6. 保存结果
[~, name, ~] = fileparts(filename);
save_filename = sprintf('filter_comparison_%s.mat', name);
save(save_filename, 'results');
fprintf('结果已保存至 %s\n', save_filename);

%% 7. 画图对比（只画成功的滤波器）
success_idx = find(strcmp(results.Status, '成功'));
n_plot = min(5, length(success_idx));
if n_plot > 0
    figure('Name','滤波效果对比');
    for i = 1:n_plot
        idx = success_idx(i);
        subplot(ceil(n_plot/2), 2, i);
        plot(raw_data(1:500), 'k'); hold on;
        % 重新计算该滤波器输出
        state = struct();
        filtered = zeros(size(raw_data));
        for k = 1:length(raw_data)
            gyro_rate = [];
            if has_gyro, gyro_rate = gyro_data(k); end
            [filtered(k), state] = apply_filter_generic(raw_data(k), results.Filter{idx}, results.Parameter(idx), state, fs, gyro_rate);
        end
        plot(filtered(1:500), 'r');
        title(sprintf('%s (%.1f)', results.Filter{idx}, results.Parameter(idx)));
        legend('原始', '滤波');
    end
    sgtitle('滤波效果对比（前500点）');
else
    fprintf('没有成功测试的滤波器，跳过绘图\n');
end
end

%% 辅助函数（已修改）
function [filtered, new_state] = apply_filter_generic(raw, filter_name, param, state, fs, gyro_rate)
    switch filter_name
        case '移动平均滤波'
            [filtered, new_state] = FilterAlgorithms.movingAverage(raw, param, state);
        case '巴特沃斯低通滤波'
            [filtered, new_state] = FilterAlgorithms.butterworthLPF(raw, param, state, fs);
        case '中值滤波'
            [filtered, new_state] = FilterAlgorithms.medianFilter(raw, param, state);
        case '指数加权移动平均'
            alpha = param / 100;
            [filtered, new_state] = FilterAlgorithms.ewmaFilter(raw, alpha, state);
        case '互补滤波'
            if isempty(gyro_rate) || gyro_rate == 0
                warning('互补滤波需要角速度数据，当前未提供，将使用原始值');
                filtered = raw;
                new_state = state;
            else
                dt = 1 / fs;
                % 注意：这里假设 raw 已经是加速度计算出的角度（单位度）。如果 raw 是加速度值，请先转换。
                [filtered, new_state] = FilterAlgorithms.complementaryFilter(raw, gyro_rate, dt, param/100, state);
            end
        case '自适应卡尔曼滤波'
            warning('自适应卡尔曼滤波需要加速度缓冲区，当前未提供，将使用原始值');
            filtered = raw;
            new_state = state;
        otherwise
            filtered = raw;
            new_state = state;
    end
end
