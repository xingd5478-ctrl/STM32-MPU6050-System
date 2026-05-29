classdef FilterComparison
    % FilterComparison  批处理对比不同滤波算法 (RMSE/SNR)
    %
    % 使用方法:
    %   results = analysis.FilterComparison.run(data, fs);
    %   analysis.FilterComparison.plotResults(data, results);
    %
    % 自动测试多种滤波器配置，计算 RMSE 和 SNR 指标。

    properties (Constant)
        FILTER_CONFIGS = {
            'NoFilter',         struct();
            'MovingAverage',    struct('param', 5);
            'MovingAverage',    struct('param', 15);
            'Butterworth',      struct('param', 3);
            'Butterworth',      struct('param', 8);
            'Median',           struct('param', 5);
            'Median',           struct('param', 11);
            'Exponential',      struct('param', 0.3);
            'Exponential',      struct('param', 0.7);
            'Complementary',    struct('param', 0.96);
            'AdaptiveKalman',   struct('param', 10);
        }
    end

    methods (Static)
        function results = run(data, fs, filter_configs)
            % run  批量对比多种滤波器配置
            %
            % 输入:
            %   data           : 原始信号向量
            %   fs             : 采样率 (Hz)
            %   filter_configs : 可选, {Nx2} cell {name, params}
            % 输出:
            %   results : struct 数组，含 name, params, rmse, snr, time_ms, filtered

            if nargin < 3
                filter_configs = analysis.FilterComparison.FILTER_CONFIGS;
            end
            if nargin < 2
                fs = 100;
            end

            data = double(data(:));
            n_configs = size(filter_configs, 1);
            results = struct('name', cell(n_configs, 1), ...
                'params', cell(n_configs, 1), ...
                'rmse', cell(n_configs, 1), ...
                'snr', cell(n_configs, 1), ...
                'time_ms', cell(n_configs, 1), ...
                'filtered', cell(n_configs, 1));

            for i = 1:n_configs
                name = filter_configs{i, 1};
                params = filter_configs{i, 2};

                filt = filter.FilterManager.createFilter(name);
                % 如有自定义参数，设参数
                if isfield(params, 'param')
                    filt.setParameter(params.param);
                end

                filtered = zeros(size(data));
                tic;
                for k = 1:length(data)
                    filtered(k) = filt.filter(data(k));
                end
                elapsed = toc * 1000;  % ms

                diff_val = data - filtered;
                rmse = sqrt(mean(diff_val.^2));
                var_data = var(data);
                var_diff = var(diff_val);
                if var_diff > 1e-15
                    snr = 10 * log10(var_data / var_diff);
                else
                    snr = Inf;
                end

                results(i).name = name;
                results(i).params = params;
                results(i).rmse = rmse;
                results(i).snr = snr;
                results(i).time_ms = elapsed;
                results(i).filtered = filtered;

                fprintf('%s: RMSE=%.3f, SNR=%.1f dB, 耗时=%.1f ms\n', ...
                    name, rmse, snr, elapsed);
            end

            % 按 SNR 排序
            [~, idx] = sort([results.snr], 'descend');
            results = results(idx);
        end

        function plotResults(data, results, max_plot)
            % plotResults  绘制滤波对比结果
            if nargin < 3, max_plot = 5; end

            n = min(length(results), max_plot);
            n_cols = min(2, n);
            n_rows = ceil(n / n_cols);

            figure('Name', '滤波效果对比', 'Position', [100 100 1200 300*n_rows]);
            plot_len = min(500, length(data));

            for i = 1:n
                subplot(n_rows, n_cols, i);
                plot(1:plot_len, data(1:plot_len), 'k-', 'LineWidth', 0.8); hold on;
                plot(1:plot_len, results(i).filtered(1:plot_len), 'r-', 'LineWidth', 1.2);
                if isstruct(results(i).params) && isfield(results(i).params, 'param')
                    param_str = num2str(results(i).params.param);
                else
                    param_str = '-';
                end
                title(sprintf('%s (p=%s)\nRMSE=%.2f, SNR=%.1fdB', ...
                    results(i).name, param_str, results(i).rmse, results(i).snr));
                legend('原始', '滤波', 'Location', 'best');
                grid on;
            end
            sgtitle('滤波效果对比（前500点）');
        end

        function printTable(results)
            % printTable  打印对比结果表格
            fprintf('\n%-20s %-10s %-10s %-12s\n', ...
                '滤波器名称', 'RMSE', 'SNR(dB)', '耗时(ms)');
            fprintf('%s\n', repmat('-', 55, 1));
            for i = 1:length(results)
                fprintf('%-20s %-10.3f %-10.1f %-12.3f\n', ...
                    results(i).name, results(i).rmse, results(i).snr, results(i).time_ms);
            end
        end
    end
end
