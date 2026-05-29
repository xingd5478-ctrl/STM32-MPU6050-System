classdef DampingEstimator
    % 阻尼比估计算法集
    %
    % 包含三种常用阻尼估计方法:
    %   halfPower   - 半功率带宽法 (频域)
    %   logDec      - 对数衰减法 (时域)
    %   efdd        - 增强频域分解法

    methods (Static)

        function [zeta, info] = halfPower(freq, mag, f0, varargin)
            % 半功率带宽法估计阻尼比
            %   freq: 频率轴 (Hz)
            %   mag:  幅值谱
            %   f0:   固有频率 (Hz)
            %   zeta: 阻尼比
            %
            % 原理: zeta = (f2 - f1) / (2 * f0)
            %   其中 f1, f2 是幅值降为峰值 1/sqrt(2) 处的频率

            p = inputParser;
            addParameter(p, 'Plot', false, @islogical);
            addParameter(p, 'SearchBand', [0.5, 2], @isnumeric);
            parse(p, varargin{:});

            % 确定搜索范围
            f_low = f0 * p.Results.SearchBand(1);
            f_high = f0 * p.Results.SearchBand(2);
            idx = freq >= f_low & freq <= f_high;

            if sum(idx) < 5
                zeta = NaN;
                info = struct('f1', NaN, 'f2', NaN, 'method', 'halfPower');
                return;
            end

            f_seg = freq(idx);
            mag_seg = mag(idx);

            % 峰值和半功率水平
            [peak_mag, peak_idx] = max(mag_seg);
            f_peak = f_seg(peak_idx);
            half_power = peak_mag / sqrt(2);

            % 找半功率点（从峰值向两边搜索）
            % 左侧
            left_idx = find(mag_seg(1:peak_idx) <= half_power, 1, 'last');
            if isempty(left_idx)
                left_idx = 1;
            end
            % 线性插值
            if left_idx < peak_idx
                f1 = interp1(mag_seg(left_idx:left_idx+1), ...
                    f_seg(left_idx:left_idx+1), half_power);
            else
                f1 = f_seg(left_idx);
            end

            % 右侧
            right_idx = find(mag_seg(peak_idx:end) <= half_power, 1, 'first');
            if isempty(right_idx)
                right_idx = length(mag_seg);
            else
                right_idx = peak_idx + right_idx - 1;
            end
            if right_idx > peak_idx
                f2 = interp1(mag_seg(right_idx-1:right_idx), ...
                    f_seg(right_idx-1:right_idx), half_power);
            else
                f2 = f_seg(right_idx);
            end

            % 半功率带宽法
            zeta = (f2 - f1) / (2 * f_peak);
            if zeta < 0 || zeta > 0.3
                zeta = NaN;
            end

            info = struct('f1', f1, 'f2', f2, 'f_peak', f_peak, ...
                'half_power', half_power, 'method', 'halfPower');

            % 绘图
            if p.Results.Plot
                figure('Name', '半功率带宽法');
                plot(f_seg, mag_seg, 'b-', 'LineWidth', 1.5); hold on;
                plot(f_peak, peak_mag, 'ro', 'MarkerSize', 8, 'LineWidth', 2);
                yline(half_power, 'r--', 'LineWidth', 1);
                plot([f1 f2], [half_power half_power], 'gs-', ...
                    'MarkerSize', 8, 'LineWidth', 2);
                xline(f1, 'g:', f1); xline(f2, 'g:', f2);
                legend('频谱', '峰值', '半功率线', '半功率带宽', ...
                    'Location', 'best');
                xlabel('频率 (Hz)'); ylabel('幅值');
                title(sprintf('半功率带宽法: zeta = %.4f (%.2f%%)', zeta, zeta*100));
                grid on;
            end
        end

        function [zeta, info] = logDec(data, fs, varargin)
            % 对数衰减法估计阻尼比（时域）
            p = inputParser;
            addParameter(p, 'Plot', true, @islogical);
            addParameter(p, 'MinPeakHeight', 0.2, @isnumeric);
            addParameter(p, 'FreqBand', [], @isnumeric);
            parse(p, varargin{:});

            signal = data(:);
            if ~isempty(p.Results.FreqBand)
                % 带通滤波
                [b, a] = butter(4, p.Results.FreqBand/(fs/2), 'bandpass');
                signal = filtfilt(b, a, signal);
            end

            [pks, locs] = findpeaks(signal, ...
                'MinPeakHeight', p.Results.MinPeakHeight * max(abs(signal)));

            if length(pks) < 3
                zeta = NaN;
                info = struct('method', 'logDec');
                return;
            end

            % 拟合对数衰减
            x = (0:length(pks)-1)';
            y = log(pks);
            valid = isfinite(y);
            x = x(valid); y = y(valid); pks = pks(valid);
            if length(x) < 3
                zeta = NaN;
                info = struct('method', 'logDec');
                return;
            end

            p_fit = polyfit(x, y, 1);
            delta = -p_fit(1);
            zeta = delta / sqrt(4*pi^2 + delta^2);

            info = struct('peaks', pks, 'peakLocs', locs/fs, ...
                'delta', delta, 'p_fit', p_fit, 'method', 'logDec');

            if p.Results.Plot
                t = (0:length(signal)-1)/fs;
                envelope = exp(p_fit(2)) * exp(-delta * t);
                figure('Name', '对数衰减法');
                plot(t, signal, 'b-'); hold on;
                plot(info.peakLocs, info.peaks, 'ro', 'MarkerSize', 6);
                plot(t, envelope, 'r--', t, -envelope, 'r--', 'LineWidth', 1.5);
                xlabel('时间 (s)'); ylabel('幅值');
                title(sprintf('对数衰减法: zeta = %.4f (%.2f%%)', zeta, zeta*100));
                legend('信号', '峰值', '包络线');
                grid on;
            end
        end

        function zeta = efdd(sv_segment, freq, f0)
            % EFDD阻尼估计
            %   sv_segment: SDOF奇异值片段
            %   freq: 对应的频率轴
            %   f0: 固有频率 (Hz)

            % 对称化
            sv = sv_segment(:);
            n = length(sv);
            sv_sym = [sv; flipud(sv(2:end-1))];
            N = length(sv_sym);

            % IFFT to 自相关函数
            r = real(ifft(sv_sym));
            t_half = r(1:floor(N/2));

            % 峰值检测
            [pks, ~] = findpeaks(t_half, 'MinPeakHeight', max(t_half)*0.15);
            if length(pks) < 3
                zeta = 0.005;
                return;
            end

            x = (0:length(pks)-1)';
            dt = 1/(2*(freq(2)-freq(1))*N);
            y = log(pks);
            p_fit = polyfit(x, y, 1);
            delta = -p_fit(1);
            zeta = delta / sqrt(4*pi^2 + delta^2);

            if zeta <= 0 || zeta > 0.2
                zeta = 0.005;
            end
        end

        function result = batchCompare(data, fs, freqs, varargin)
            % 批量比较不同方法的阻尼估计结果
            %   data:  原始信号 (N x 1)
            %   fs:    采样率
            %   freqs: 感兴趣的频率列表
            p = inputParser;
            addParameter(p, 'Bandwidth', 0.5, @isnumeric);  % 带通滤波半带宽
            addParameter(p, 'Plot', true, @islogical);
            parse(p, varargin{:});

            n_freqs = length(freqs);
            result = table();
            result.Freq_Hz = freqs(:);
            result.HalfPower = NaN(n_freqs, 1);
            result.LogDec = NaN(n_freqs, 1);
            result.AvgDamping = NaN(n_freqs, 1);

            % FFT用于半功率法
            N = length(data);
            win = hamming(N);
            data_win = data(:) .* win;
            Y = fft(data_win);
            mag = abs(Y(1:floor(N/2)+1)) / N;
            mag(2:end-1) = 2 * mag(2:end-1);
            f_axis = (0:floor(N/2))' * fs / N;

            for i = 1:n_freqs
                f0 = freqs(i);

                % 1. 半功率带宽法
                [zeta_hp, info_hp] = modal.DampingEstimator.halfPower(f_axis, mag, f0, ...
                    'Plot', false, 'SearchBand', [0.8 1.2]);
                result.HalfPower(i) = zeta_hp;

                % 带通滤波用于对数衰减
                f_low = max(0.5, f0 - p.Results.Bandwidth);
                f_high = min(fs/2-1, f0 + p.Results.Bandwidth);

                % 2. 对数衰减法
                [zeta_log, ~] = modal.DampingEstimator.logDec(data, fs, ...
                    'Plot', false, 'FreqBand', [f_low f_high]);
                result.LogDec(i) = zeta_log;

                % 平均
                zetas = [zeta_hp, zeta_log];
                zetas = zetas(isfinite(zetas));
                if ~isempty(zetas)
                    result.AvgDamping(i) = mean(zetas);
                end
            end

            if p.Results.Plot
                figure('Name', '阻尼估计对比');
                bar(result.Freq_Hz, [result.HalfPower, result.LogDec], 0.7);
                xlabel('频率 (Hz)'); ylabel('阻尼比');
                title('不同方法阻尼估计对比');
                legend('半功率带宽法', '对数衰减法', 'Location', 'best');
                grid on;
                disp(result);
            end
        end
    end
end