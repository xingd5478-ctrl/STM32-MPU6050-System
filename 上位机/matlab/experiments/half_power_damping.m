function [zeta, info] = half_power_damping(data, fs, varargin)
    % 半功率带宽法阻尼比估计（便捷函数）
    %
    % 自动对输入信号做FFT，检测峰值，用半功率带宽法估算各峰值阻尼比
    %
    % 输入:
    %   data: 加速度/位移信号 (N x 1)
    %   fs:   采样率 (Hz)
    % 参数:
    %   'Plot', true      - 是否绘图
    %   'FreqRange', []   - 分析频率范围 [fmin fmax]
    %   'MinPeakDist', 2  - 最小峰值间距 (Hz)
    % 输出:
    %   zeta:  阻尼比数组
    %   info:  详细信息结构体

    p = inputParser;
    addParameter(p, 'Plot', true, @islogical);
    addParameter(p, 'FreqRange', [], @isnumeric);
    addParameter(p, 'MinPeakDist', 2, @isnumeric);
    parse(p, varargin{:});

    % FFT
    N = length(data);
    win = hamming(N);
    data_win = data(:) .* win;
    Y = fft(data_win);
    mag = abs(Y(1:floor(N/2)+1)) / N;
    mag(2:end-1) = 2 * mag(2:end-1);
    f = (0:floor(N/2))' * fs / N;

    % 频率范围
    if ~isempty(p.Results.FreqRange)
        idx = f >= p.Results.FreqRange(1) & f <= p.Results.FreqRange(2);
    else
        idx = true(size(f));
    end

    % 峰值检测
    mag_norm = mag / max(mag(idx));
    min_peak = 0.1;
    [~, locs] = findpeaks(mag_norm .* idx, ...
        'MinPeakHeight', min_peak, ...
        'MinPeakDistance', p.Results.MinPeakDist/(f(2)-f(1)));

    if isempty(locs)
        zeta = [];
        info = struct('freqs', [], 'zeta', [], 'method', 'halfPower');
        warning('未检测到显著峰值');
        return;
    end

    n_peaks = length(locs);
    freqs = f(locs);
    zeta = zeros(n_peaks, 1);

    % 逐峰值估计阻尼
    for i = 1:n_peaks
        [zeta(i), ~] = modal.DampingEstimator.halfPower(f, mag, freqs(i), 'Plot', false);
    end

    info = struct('freqs', freqs, 'zeta', zeta, 'f_axis', f, ...
        'mag_spec', mag, 'method', 'halfPower');

    % 绘图
    if p.Results.Plot
        figure('Name', '半功率带宽法 - 阻尼估计', 'Position', [100 100 900 500]);
        subplot(2,1,1);
        plot(f, mag, 'b-', 'LineWidth', 1.5); hold on;
        plot(freqs, mag(locs), 'ro', 'MarkerSize', 8, 'LineWidth', 2);
        for i = 1:n_peaks
            text(freqs(i), mag(locs(i))*1.1, ...
                sprintf('%.2f Hz\nζ=%.2f%%', freqs(i), zeta(i)*100), ...
                'HorizontalAlignment', 'center', 'FontSize', 9);
        end
        xlabel('频率 (Hz)'); ylabel('幅值');
        title(sprintf('频谱与半功率带宽阻尼估计 (共 %d 个峰值)', n_peaks));
        legend('频谱', '峰值', 'Location', 'best');
        grid on;
        xlim([0 min(fs/2, 100)]);

        subplot(2,1,2);
        bar(freqs, zeta*100, 0.6, 'FaceColor', [0.3 0.6 0.9]);
        xlabel('频率 (Hz)'); ylabel('阻尼比 (%)');
        title('半功率带宽法阻尼比结果');
        grid on;
        for i = 1:n_peaks
            text(freqs(i), zeta(i)*100 + 0.1, ...
                sprintf('%.2f%%', zeta(i)*100), ...
                'HorizontalAlignment', 'center', 'FontSize', 9);
        end
    end
end
