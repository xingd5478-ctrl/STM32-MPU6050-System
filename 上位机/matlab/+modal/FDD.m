classdef FDD < handle
    % 频域分解法 (Frequency Domain Decomposition) 模态参数识别
    %
    % 适用场景：
    %   - 多通道加速度响应的运行模态分析 (OMA)
    %   - 单MPU6050测量(3轴)可用来增强频率识别
    %   - 多点测量(参考点法)可提取完整振型
    %
    % 使用方法:
    %   fdd = modal.FDD(data, fs);
    %   fdd.run();
    %   fdd.plotSingularValues();
    %   [frf, mode_shapes] = fdd.identifyModes();
    %
    % 输入 data: [Nch x Nsamples] 或 {Nset细胞数组}, 每set为 [Nch x Nsamples]
    %       每个set代表一个测点位置（用于多点拼接振型）

    properties
        data                % 原始数据 {Nset x 1} 细胞数组
        fs                  % 采样率 (Hz)
        nSets               % 测量组数
        nChannels           % 每组的通道数
    end

    properties (SetAccess = private)
        Gxx                 % PSD矩阵细胞数组 {nSets x nFreq}
        freq                % 频率轴 (Hz)
        singularValues      % 奇异值曲线 [nFreq x nChannels]
        modeFreqs           % 识别的固有频率 (Hz)
        modeShapes          % 识别的振型 {Nmodes x 1}
        modeDamping         % 识别的阻尼比 {Nmodes x 1}
        svPlotHandle        % 奇异值图句柄
    end

    properties (Access = private)
        nfft = 2048
        overlap = 0.667
        window = []
    end

    methods
        function obj = FDD(data, fs, varargin)
            % 构造函数
            % data: [Nch x Nsamples] 或 {Nset x 1} 细胞数组
            % fs: 采样率
            p = inputParser;
            addParameter(p, 'NFFT', 2048, @isnumeric);
            addParameter(p, 'Overlap', 0.667, @isnumeric);
            parse(p, varargin{:});

            if iscell(data)
                obj.data = data(:);
                obj.nSets = length(data);
            else
                obj.data = {data};
                obj.nSets = 1;
            end
            obj.nChannels = size(obj.data{1}, 1);
            obj.fs = fs;
            obj.nfft = p.Results.NFFT;
            obj.overlap = p.Results.Overlap;
            obj.window = hamming(obj.nfft);
        end

        function run(obj)
            % 计算所有数据集的PSD矩阵与奇异值分解
            obj.calculatePSD();
            obj.svdDecomposition();
        end

        function [freqs, shapes, damping] = identifyModes(obj, varargin)
            % 识别模态参数
            p = inputParser;
            addParameter(p, 'MinPeakDistance', 2, @isnumeric);
            addParameter(p, 'MinPeakHeight', 0, @isnumeric);
            addParameter(p, 'MaxModes', 8, @isnumeric);
            addParameter(p, 'FreqRange', [], @isnumeric);
            parse(p, varargin{:});

            opts = p.Results;

            % 用第一奇异值做峰值检测
            sv1 = obj.singularValues(:, 1);
            sv1_norm = sv1 / max(sv1);

            % 频率范围滤波
            f = obj.freq;
            if ~isempty(opts.FreqRange)
                idx_range = f >= opts.FreqRange(1) & f <= opts.FreqRange(2);
            else
                idx_range = true(size(f));
            end

            % 自适应峰值高度阈值
            if opts.MinPeakHeight <= 0
                opts.MinPeakHeight = 0.05;  % 默认取5%
            end

            [~, locs] = findpeaks(sv1_norm .* idx_range, ...
                'MinPeakHeight', opts.MinPeakHeight, ...
                'MinPeakDistance', opts.MinPeakDistance / (f(2)-f(1)), ...
                'SortStr', 'descend');

            if isempty(locs)
                warning('FDD:未检测到显著峰值，尝试降低 MinPeakHeight');
                obj.modeFreqs = [];
                obj.modeShapes = {};
                obj.modeDamping = {};
                freqs = [];
                shapes = {};
                damping = {};
                return;
            end

            % 取前 N 个
            n_modes = min(length(locs), opts.MaxModes);
            locs = locs(1:n_modes);
            obj.modeFreqs = f(locs);
            obj.modeShapes = cell(n_modes, 1);
            obj.modeDamping = cell(n_modes, 1);

            % ====== 多点振型拼接 ======
            for m = 1:n_modes
                mode_shape_set = zeros(obj.nChannels, obj.nSets);
                for s = 1:obj.nSets
                    G = obj.Gxx{s};
                    [U, S, ~] = svd(G(:, :, locs(m)));
                    mode_shape_set(:, s) = U(:, 1) * sqrt(S(1,1));
                end
                % 归一化（以最大分量为参考）
                vec = mode_shape_set(:);
                vec = vec / max(abs(vec));
                obj.modeShapes{m} = vec;

                % EFDD阻尼估计
                obj.modeDamping{m} = obj.estimateDampingEFDD(m);
            end

            freqs = obj.modeFreqs;
            shapes = obj.modeShapes;
            damping = obj.modeDamping;
        end

        function plotSingularValues(obj, varargin)
            % 绘制奇异值曲线
            p = inputParser;
            addParameter(p, 'FreqRange', [], @isnumeric);
            addParameter(p, 'ShowModes', true, @islogical);
            addParameter(p, 'NewFigure', true, @islogical);
            parse(p, varargin{:});
            opts = p.Results;

            if opts.NewFigure
                figure('Name', 'FDD 奇异值谱', 'Position', [100 100 900 500]);
            else
                clf;
            end

            % 确定频率范围
            f = obj.freq;
            if ~isempty(opts.FreqRange)
                idx = f >= opts.FreqRange(1) & f <= opts.FreqRange(2);
            else
                idx = true(size(f));
            end

            % 绘制前三阶奇异值
            n_sv = min(3, size(obj.singularValues, 2));
            colors = {'b', 'r', 'g'};
            for i = 1:n_sv
                semilogy(f(idx), obj.singularValues(idx, i), colors{i}, ...
                    'LineWidth', 1.5, 'DisplayName', sprintf('奇异值 %d', i));
                hold on;
            end

            % 标注模态
            if opts.ShowModes && ~isempty(obj.modeFreqs)
                sv1_at_modes = interp1(f, obj.singularValues(:,1), obj.modeFreqs);
                plot(obj.modeFreqs, sv1_at_modes, 'ko', ...
                    'MarkerSize', 8, 'LineWidth', 2, ...
                    'DisplayName', '识别模态');
                for i = 1:length(obj.modeFreqs)
                    text(obj.modeFreqs(i), sv1_at_modes(i)*1.5, ...
                        sprintf('%.2f Hz', obj.modeFreqs(i)), ...
                        'HorizontalAlignment', 'center', 'FontSize', 10);
                end
            end

            grid on;
            xlabel('频率 (Hz)');
            ylabel('奇异值');
            title('FDD 频域分解 - 奇异值谱');
            legend('Location', 'best');
            if ~isempty(opts.FreqRange)
                xlim(opts.FreqRange);
            end
            obj.svPlotHandle = gcf;
        end

        function plotModeShapes(obj, varargin)
            % 绘制识别出的振型（1D模态变形图）
            p = inputParser;
            addParameter(p, 'DOFLabels', {}, @iscell);
            parse(p, varargin{:});

            if isempty(obj.modeShapes)
                fprintf('尚无识别模态，请先运行 identifyModes()\n');
                return;
            end

            n_modes = length(obj.modeFreqs);
            n_plot = min(n_modes, 6);
            n_cols = min(3, n_plot);
            n_rows = ceil(n_plot / n_cols);

            figure('Name', '模态振型 (归一化)', 'Position', [100 100 1200 400*n_rows]);

            for m = 1:n_plot
                subplot(n_rows, n_cols, m);
                vec = obj.modeShapes{m};
                n_dof = length(vec);
                bar(1:n_dof, real(vec), 'FaceColor', [0.3 0.5 0.8]);
                xlabel('自由度');
                ylabel('归一化幅值');
                title(sprintf('模态 %d: f = %.2f Hz, 阻尼 = %.2f%%', ...
                    m, obj.modeFreqs(m), obj.modeDamping{m}*100));
                grid on;
                xlim([0 n_dof+1]);
                if ~isempty(p.Results.DOFLabels)
                    set(gca, 'XTick', 1:n_dof, 'XTickLabel', p.Results.DOFLabels);
                end
            end
            sgtitle('FDD 识别模态振型');
        end
    end

    methods (Access = private)
        function calculatePSD(obj)
            % 计算每个数据集的PSD矩阵
            obj.Gxx = cell(obj.nSets, 1);

            for s = 1:obj.nSets
                d = obj.data{s};
                Nch = size(d, 1);
                N = size(d, 2);
                n_overlap = round(obj.nfft * obj.overlap);
                n_segments = floor((N - n_overlap) / (obj.nfft - n_overlap));

                % PSD矩阵: [Nch x Nch x nFreq] 累加器
                nFreq = obj.nfft/2 + 1;
                G = zeros(Nch, Nch, nFreq);

                for seg = 1:n_segments
                    idx_start = (seg-1)*(obj.nfft - n_overlap) + 1;
                    idx_end = idx_start + obj.nfft - 1;
                    segment = d(:, idx_start:idx_end);

                    % 加窗
                    windowed = segment .* obj.window';

                    % FFT
                    Y = fft(windowed, obj.nfft, 2);
                    Y = Y(:, 1:nFreq);

                    % PSD贡献
                    for k = 1:nFreq
                        y = Y(:, k);
                        G(:, :, k) = G(:, :, k) + (y * y');
                    end
                end

                % 归一化
                G = G / (n_segments * obj.nfft / (2 * sum(obj.window.^2)/obj.nfft));
                n_avg = n_segments;
                if n_avg > 1
                    G = G / n_avg;
                end

                obj.Gxx{s} = G;
            end

            % 频率轴
            obj.freq = (0:nFreq-1)' * obj.fs / obj.nfft;
        end

        function svdDecomposition(obj)
            % 对每个频率的PSD矩阵做SVD
            nFreq = size(obj.Gxx{1}, 3);
            Nch = obj.nChannels;
            obj.singularValues = zeros(nFreq, min(Nch, 3));

            for k = 1:nFreq
                % 如果有多数据集，平均PSD矩阵用于SVD
                if obj.nSets > 1
                    G_avg = zeros(Nch, Nch);
                    for s = 1:obj.nSets
                        G_avg = G_avg + obj.Gxx{s}(:, :, k);
                    end
                    G_avg = G_avg / obj.nSets;
                else
                    G_avg = obj.Gxx{1}(:, :, k);
                end

                [~, S, ~] = svd(G_avg);
                sv = diag(S);
                n_save = min(length(sv), size(obj.singularValues, 2));
                obj.singularValues(k, 1:n_save) = sv(1:n_save);
            end
        end

        function damping_ratio = estimateDampingEFDD(obj, mode_idx)
            % EFDD阻尼估计: 对奇异值峰值附近做IFFT → 对数衰减
            f0 = obj.modeFreqs(mode_idx);
            df = obj.freq(2) - obj.freq(1);
            n_doff = round(0.5 / df);  % ±0.5Hz窗口

            % 找到峰值索引
            [~, peak_idx] = min(abs(obj.freq - f0));

            % 截取SDOF区域
            idx_start = max(1, peak_idx - n_doff);
            idx_end = min(length(obj.freq), peak_idx + n_doff);
            idx_range = idx_start:idx_end;

            % 提取SDOF谱 (第一奇异值)
            sv_segment = obj.singularValues(idx_range, 1);

            % 对称化（共轭对称）
            n_seg = length(sv_segment);
            sv_symmetric = [sv_segment; flipud(sv_segment(2:end-1))];
            N_ifft = length(sv_symmetric);

            % IFFT到时间域
            auto_corr = real(ifft(sv_symmetric));

            % 取正半轴
            t_half = auto_corr(1:floor(N_ifft/2));

            % 对数衰减法估计阻尼
            [pks, ~] = findpeaks(t_half, 'MinPeakHeight', max(t_half)*0.1);
            if length(pks) < 3
                damping_ratio = 0.01;  % 默认1%
                return;
            end

            x = (0:length(pks)-1)';
            y = log(pks);
            p_fit = polyfit(x, y, 1);
            delta = -p_fit(1);
            damping_ratio = delta / sqrt(4*pi^2 + delta^2);

            if damping_ratio < 0 || damping_ratio > 0.2
                damping_ratio = 0.01;
            end
        end
    end
end
