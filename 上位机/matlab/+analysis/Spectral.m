classdef Spectral
    % Spectral  频谱分析工具集
    %
    % 包含: FFT 分析、峰值检测、频谱图 (Spectrogram)、Welch PSD 估计
    %
    % 使用方法:
    %   [f, mag] = analysis.Spectral.fft(data, fs);
    %   peaks = analysis.Spectral.peakDetection(f, mag);
    %   [f, t, Sxx] = analysis.Spectral.spectrogram(data, fs);
    %   [f, psd] = analysis.Spectral.welchPsd(data, fs);

    methods (Static)

        function [freqs, mag] = fft(data, fs, varargin)
            % fft  计算单边幅值谱
            %
            % 参数:
            %   'Window', 'hann'  - 窗函数: 'hann', 'hamming', 'blackman', 'none'
            %   'Detrend', true   - 是否去除直流分量
            %   'Plot', false     - 是否绘图
            p = inputParser;
            addParameter(p, 'Window', 'hann', @ischar);
            addParameter(p, 'Detrend', true, @islogical);
            addParameter(p, 'Plot', false, @islogical);
            parse(p, varargin{:});

            x = double(data(:));
            n = length(x);

            if p.Results.Detrend
                x = x - mean(x);
            end

            % 加窗
            switch p.Results.Window
                case 'hann',     win = hann(n);
                case 'hamming',  win = hamming(n);
                case 'blackman', win = blackman(n);
                otherwise,       win = ones(n, 1);
            end

            x_win = x .* win;
            Y = fft(x_win);
            mag = abs(Y(1:floor(n/2)+1)) / n;
            mag(2:end-1) = 2 * mag(2:end-1);
            freqs = (0:floor(n/2))' * fs / n;

            if p.Results.Plot
                figure('Name', 'FFT 频谱分析');
                plot(freqs, mag, 'b-', 'LineWidth', 1.5);
                xlabel('频率 (Hz)'); ylabel('幅值');
                title('FFT 单边幅值谱');
                grid on; xlim([0 fs/2]);
            end
        end

        function peaks = peakDetection(freqs, mag, varargin)
            % peakDetection  自动峰值检测
            %
            % 参数:
            %   'MinHeight', 0.01      - 最小相对峰值高度
            %   'MinDistHz', 1.0       - 最小峰值间距 (Hz)
            %   'MaxPeaks', 10         - 最多返回峰值数
            % 返回:
            %   peaks : struct 数组，含 .freq .mag 字段
            p = inputParser;
            addParameter(p, 'MinHeight', 0.01, @isnumeric);
            addParameter(p, 'MinDistHz', 1.0, @isnumeric);
            addParameter(p, 'MaxPeaks', 10, @isnumeric);
            parse(p, varargin{:});

            df = freqs(2) - freqs(1);
            min_dist = round(p.Results.MinDistHz / df);
            threshold = p.Results.MinHeight * max(mag);

            [~, locs] = findpeaks(mag, 'MinPeakHeight', threshold, ...
                'MinPeakDistance', max(1, min_dist), 'SortStr', 'descend');

            n_peaks = min(length(locs), p.Results.MaxPeaks);
            if n_peaks == 0
                peaks = struct('freq', {}, 'mag', {});
                return;
            end

            locs = locs(1:n_peaks);
            for i = 1:n_peaks
                peaks(i) = struct('freq', freqs(locs(i)), 'mag', mag(locs(i))); %#ok<AGROW>
            end
        end

        function [f, t, Sxx_db] = spectrogram(data, fs, varargin)
            % spectrogram  计算频谱图 (短时傅里叶变换)
            %
            % 参数:
            %   'Nperseg', 128  - 每段长度
            %   'Noverlap', []  - 重叠点数 (默认 75%)
            %   'Nfft', []      - FFT 点数
            p = inputParser;
            addParameter(p, 'Nperseg', 128, @isnumeric);
            addParameter(p, 'Noverlap', [], @isnumeric);
            addParameter(p, 'Nfft', [], @isnumeric);
            addParameter(p, 'Plot', false, @islogical);
            parse(p, varargin{:});

            x = double(data(:));
            nperseg = p.Results.Nperseg;
            if isempty(p.Results.Noverlap)
                noverlap = round(nperseg * 0.75);
            else
                noverlap = p.Results.Noverlap;
            end
            nfft = p.Results.Nfft;
            if isempty(nfft), nfft = nperseg; end

            [Sxx, f, t] = spectrogram(x, hann(nperseg), noverlap, nfft, fs);
            Sxx_db = 10 * log10(abs(Sxx) + eps);

            if p.Results.Plot
                figure('Name', '频谱图 (Spectrogram)');
                imagesc(t, f, Sxx_db);
                axis xy;
                xlabel('时间 (s)'); ylabel('频率 (Hz)');
                title('短时傅里叶变换频谱图');
                colorbar; colormap jet;
                ylim([0 fs/2]);
            end
        end

        function [f, psd_db] = welchPsd(data, fs, varargin)
            % welchPsd  Welch 法估计功率谱密度
            %
            % 参数:
            %   'Nperseg', []  - 每段长度 (默认 min(256, N/4))
            %   'Noverlap', [] - 重叠点数 (默认 50%)
            p = inputParser;
            addParameter(p, 'Nperseg', [], @isnumeric);
            addParameter(p, 'Noverlap', [], @isnumeric);
            addParameter(p, 'Plot', false, @islogical);
            parse(p, varargin{:});

            x = double(data(:));
            N = length(x);

            if isempty(p.Results.Nperseg)
                nperseg = min(256, floor(N / 4));
            else
                nperseg = p.Results.Nperseg;
            end
            if isempty(p.Results.Noverlap)
                noverlap = round(nperseg / 2);
            else
                noverlap = p.Results.Noverlap;
            end

            [psd, f] = pwelch(x, hann(nperseg), noverlap, [], fs);
            psd_db = 10 * log10(abs(psd) + eps);

            if p.Results.Plot
                figure('Name', 'Welch PSD 估计');
                plot(f, psd_db, 'b-', 'LineWidth', 1.5);
                xlabel('频率 (Hz)'); ylabel('PSD (dB/Hz)');
                title('Welch 法功率谱密度估计');
                grid on; xlim([0 fs/2]);
            end
        end
    end
end
