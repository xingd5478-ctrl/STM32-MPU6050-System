%% MPU6050 MATLAB 平台 —— 全功能演示
% 展示所有已移植到 MATLAB 的 Python 平台功能
%
% 包含:
%   1. 协议层 (CRC16, 帧解析, 单位转换)
%   2. 融合流水线 (校准 + 滤波 + Madgwick)
%   3. 滤波器 (8种滤波器 + 多通道管理器)
%   4. 频谱分析 (FFT, 峰值检测, 频谱图, Welch PSD)
%   5. Allan 方差分析 (噪声参数 + R/Q 优化)
%   6. 滤波对比 (RMSE/SNR 批量评估)
%   7. 数据导出 (MAT/CSV)
%   8. CSV 数据回放
%   9. 模态分析 (FDD, MAC, 阻尼估计)
%
% 使用方法:
%   >> demo_all_features

function demo_all_features()
    close all; clc;
    fprintf('========================================\n');
    fprintf('  MPU6050 MATLAB 平台 —— 全功能演示\n');
    fprintf('========================================\n\n');

    %% 1. 协议层测试
    fprintf('1️⃣  协议层测试\n');
    fprintf('%s\n', repmat('-', 50, 1));

    % CRC16 测试
    test_data = uint8([0xAA, 0x55, 24, 1, 0, 0]);
    crc = protocol.CRC16.compute(test_data);
    fprintf('  CRC16(0xAA5524180100) = 0x%04X\n', crc);

    % 四元数 → 欧拉角
    q = [0.707, 0.0, 0.707, 0.0];  % 绕 Y 轴 90°
    [roll, pitch, yaw] = protocol.Quaternion.toEuler(q);
    fprintf('  四元数→欧拉角: roll=%.1f°, pitch=%.1f°, yaw=%.1f°\n', roll, pitch, yaw);

    % 单位转换
    [ax, ay, az] = protocol.FrameParser.accelToMg([1000, 2000, 16384]);
    fprintf('  加速度 raw→mg: (%.1f, %.1f, %.1f) mg\n', ax, ay, az);
    g_dps = protocol.FrameParser.gyroToDps([131, 262, 0]);
    fprintf('  陀螺 raw→dps: (%.1f, %.1f, %.1f) °/s\n', g_dps(1), g_dps(2), g_dps(3));

    %% 2. 融合流水线测试
    fprintf('\n2️⃣  融合流水线测试\n');
    fprintf('%s\n', repmat('-', 50, 1));

    pipeline = fusion.FusionPipeline();
    % 模拟120帧校准数据 (默认需100帧)
    fprintf('  校准中 (120 帧)...\n');
    for i = 1:120
        accel_raw = [0, 0, 16384] + randi([-5, 5], 1, 3);  % 静止 Z+1g
        gyro_raw = randi([-3, 3], 1, 3);                     % 近似静止
        result = pipeline.process(accel_raw, gyro_raw, i * 10);
        if result.calibrated
            fprintf('  校准完成! 帧%d\n', i);
        end
    end

    % 模拟运动数据
    fprintf('  融合测试 (旋转运动)...\n');
    for i = 1:10
        accel_raw = [500, 200, 16000] + randi([-20, 20], 1, 3);
        gyro_raw = round([10, -5, 30] + randn(1, 3) * 2);
        result = pipeline.process(accel_raw, gyro_raw, (120 + i) * 10);
        fprintf('  帧%d: roll=%.1f° pitch=%.1f° yaw=%.1f°\n', ...
            i, result.roll, result.pitch, result.yaw);
    end

    %% 3. 滤波器测试
    fprintf('\n3️⃣  滤波器测试\n');
    fprintf('%s\n', repmat('-', 50, 1));

    % 生成测试信号: 正弦 + 噪声
    fs = 100;
    t = (0:199)' / fs;
    clean = 10 * sin(2 * pi * 5 * t);
    noisy = clean + randn(size(t)) * 3;

    % 多通道滤波器管理
    fm = filter.FilterManager('MovingAverage', 3);
    filtered_ma = zeros(size(noisy));
    for i = 1:length(noisy)
        filtered_ma(i) = fm.apply(1, noisy(i));  % MATLAB 1-based 索引
    end
    fprintf('  移动平均滤波: 原始噪声=%.2f, 滤波后=%.2f\n', ...
        std(noisy - clean), std(filtered_ma - clean));

    % 切换为卡尔曼滤波
    fm.changeFilter('Kalman');
    filtered_kf = zeros(size(noisy));
    for i = 1:length(noisy)
        filtered_kf(i) = fm.apply(1, noisy(i));
    end
    fprintf('  卡尔曼滤波: 原始噪声=%.2f, 滤波后=%.2f\n', ...
        std(noisy - clean), std(filtered_kf - clean));

    % 切换为自适应卡尔曼
    fm.changeFilter('AdaptiveKalman');
    filtered_akf = zeros(size(noisy));
    for i = 1:length(noisy)
        filtered_akf(i) = fm.apply(1, noisy(i));
    end
    fprintf('  自适应卡尔曼: 原始噪声=%.2f, 滤波后=%.2f\n', ...
        std(noisy - clean), std(filtered_akf - clean));

    %% 4. 频谱分析
    fprintf('\n4️⃣  频谱分析\n');
    fprintf('%s\n', repmat('-', 50, 1));

    % 生成多频率测试信号
    t2 = (0:999)' / fs;
    signal = 5 * sin(2 * pi * 7.5 * t2) + 3 * sin(2 * pi * 15.3 * t2) + randn(size(t2));
    fprintf('  信号: 7.5Hz + 15.3Hz + 噪声\n');

    % FFT
    [f, mag] = analysis.Spectral.fft(signal, fs);
    peaks = analysis.Spectral.peakDetection(f, mag, 'MinHeight', 0.05);
    fprintf('  FFT 检测到 %d 个峰值:\n', length(peaks));
    for i = 1:length(peaks)
        fprintf('    峰值 %d: %.1f Hz (幅值=%.3f)\n', i, peaks(i).freq, peaks(i).mag);
    end

    % Welch PSD
    [f_psd, psd] = analysis.Spectral.welchPsd(signal, fs);
    fprintf('  Welch PSD: %d 个频率点\n', length(f_psd));

    %% 5. Allan 方差分析
    fprintf('\n5️⃣  Allan 方差分析\n');
    fprintf('%s\n', repmat('-', 50, 1));

    % 生成模拟陀螺数据
    N = 10000;
    dt_allan = 1 / fs;
    T_allan = N * dt_allan;
    t_allan = (0:N-1)' / fs;

    % 角度随机游走 + 零偏不稳定性 + 白噪声
    N_arw = 0.01;  % °/√h
    sigma_white = N_arw / 60 * sqrt(fs);  % 白噪声标准差
    gyro_data = randn(N, 1) * sigma_white;

    % 添加零偏不稳定性 (1/f 噪声, 简化)
    bias_drift = cumsum(randn(N, 1)) * 1e-5;
    gyro_data = gyro_data + bias_drift;

    fprintf('  陀螺数据: %d 点, %.1f s\n', N, T_allan);

    % 运行 Allan 分析
    result = analysis.AllanVariance.run(gyro_data, fs);
    fprintf('  R_opt = %.4e, Q_opt = %.4e\n', result.R_opt, result.Q_opt);

    %% 6. 滤波对比
    fprintf('\n6️⃣  滤波对比测试\n');
    fprintf('%s\n', repmat('-', 50, 1));

    results = analysis.FilterComparison.run(noisy, fs);
    analysis.FilterComparison.printTable(results);

    %% 7. 数据导出测试
    fprintf('\n7️⃣  数据导出测试\n');
    fprintf('%s\n', repmat('-', 50, 1));

    % 导出为 MAT
    test_data = struct('time', t, 'signal', noisy, 'filtered', filtered_kf);
    mat_path = analysis.DataExporter.toMat('test_export.mat', test_data);
    delete(mat_path);  % 清理测试文件
    fprintf('  MAT 导出测试: OK\n');

    % 导出为 CSV
    csv_path = analysis.DataExporter.toCsv('test_export.csv', ...
        t, [noisy, filtered_kf], {'Raw', 'Filtered'});
    delete(csv_path);  % 清理测试文件
    fprintf('  CSV 导出测试: OK\n');

    %% 8. 数据回放测试
    fprintf('\n8️⃣  数据回放测试\n');
    fprintf('%s\n', repmat('-', 50, 1));

    % 创建一个测试 CSV 文件
    test_csv = 'test_playback.csv';
    T_play = table(t, noisy, filtered_kf, 'VariableNames', {'Time', 'Raw', 'Filtered'});
    writetable(T_play, test_csv);

    player = analysis.DataPlayback(test_csv);
    summary = player.getSummary();
    fprintf('  回放加载: %d 行\n', summary.totalRows);

    % 逐行读取测试
    row1 = player.getRow(1);
    if ~isempty(row1)
        fprintf('  首行: Time=%.3f, Raw=%.2f\n', row1.Time, row1.Raw);
    end

    % 清理测试文件
    delete(test_csv);

    %% 9. 模态分析 (FDD)
    fprintf('\n9️⃣  模态分析测试\n');
    fprintf('%s\n', repmat('-', 50, 1));

    % 使用 demo_modal_analysis 的合成数据
    fs_modal = 100;
    T_modal = 60;
    t_modal = (0:1/fs_modal:T_modal-1/fs_modal)';

    % 3 自由度系统
    true_freqs = [5.2, 12.8, 22.5];
    phi = [1.0, 0.8, 0.5; 0.6, -0.4, 0.9; 0.3, -0.9, -0.6];

    excitation = randn(length(t_modal), 1);
    [b, a] = butter(4, [3 30]/(fs_modal/2), 'bandpass');
    excitation = filter(b, a, excitation);

    y = zeros(3, length(t_modal));
    for m = 1:3
        omega_n = 2*pi * true_freqs(m);
        zeta_m = 0.01;
        omega_d = omega_n * sqrt(1 - zeta_m^2);
        h = exp(-zeta_m*omega_n*t_modal) .* sin(omega_d*t_modal) / omega_d;
        q = conv(excitation, h, 'same') * fs_modal;
        y = y + phi(:, m) * q';
    end
    y = y + 0.05 * std(y, 0, 2) .* randn(size(y));

    fprintf('  仿真数据: 3 通道, %.0f s\n', T_modal);

    fdd = modal.FDD(y, fs_modal, 'NFFT', 2048, 'Overlap', 0.667);
    fdd.run();

    [freqs, shapes, damping] = fdd.identifyModes(...
        'MinPeakHeight', 0.08, 'MaxModes', 5, 'FreqRange', [3 28]);

    fprintf('  FDD 识别 %d 阶模态:\n', length(freqs));
    for m = 1:length(freqs)
        fprintf('    模态 %d: f=%.2f Hz, 阻尼=%.2f%%\n', m, freqs(m), damping{m}*100);
    end

    %% 10. Config 常量
    fprintf('\n🔟  Config 配置常量\n');
    fprintf('%s\n', repmat('-', 50, 1));
    fprintf('  默认波特率: %d\n', Config.DEFAULT_BAUD);
    fprintf('  通道数: %d\n', Config.getNChannels());
    fprintf('  采样率: %.0f Hz\n', Config.SAMPLE_RATE);
    ch_names = Config.getChannelNames();
    fprintf('  通道: %s\n', strjoin(ch_names, ', '));

    %% 完成
    fprintf('\n========================================\n');
    fprintf('  ✅ 全功能演示完成!\n');
    fprintf('  所有 Python 平台功能已移植到 MATLAB\n');
    fprintf('========================================\n');
end
