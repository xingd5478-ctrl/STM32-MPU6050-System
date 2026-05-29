classdef AllanVariance
    % AllanVariance  Allan 方差分析与卡尔曼参数优化
    %
    % 功能:
    %   - 计算 Allan 方差 (倍频程分箱)
    %   - 识别角度随机游走 / 零偏不稳定性 / 速率随机游走
    %   - 优化卡尔曼滤波器 Q/R 参数
    %
    % 使用方法:
    %   result = analysis.AllanVariance.run(data, fs);
    %   % 或分步执行:
    %   [tau, adev] = analysis.AllanVariance.compute(data, fs);
    %   [R, Q] = analysis.AllanVariance.calcOptimalRQ(params, fs);

    methods (Static)

        function result = run(data, fs)
            % run  一键 Allan 分析 (包含 R/Q 优化)
            %
            % 输入:
            %   data : 角速度数据 (°/s) 向量
            %   fs   : 采样率 (Hz)
            % 输出:
            %   result : struct 含 tau, adev, params, R_opt, Q_opt
            [tau, adev, params] = analysis.AllanVariance.compute(data, fs, false);
            [R_opt, Q_opt] = analysis.AllanVariance.calcOptimalRQ(params, fs);

            result = struct('tau', tau, 'adev', adev, ...
                'params', params, 'R_opt', R_opt, 'Q_opt', Q_opt);

            % 打印结果
            fprintf('\n========== Allan 方差分析结果 ==========\n');
            fprintf('角度随机游走 N = %.4f  °/√h\n', params.angle_random_walk);
            fprintf('零偏不稳定性 B = %.4e  °/s\n', params.bias_instability);
            if isfield(params, 'rate_random_walk') && ~isnan(params.rate_random_walk)
                fprintf('速率随机游走 K = %.4e  (°/s)/√h\n', params.rate_random_walk);
            end
            fprintf('优化 R = %.4e\n', R_opt);
            fprintf('优化 Q = %.4e\n', Q_opt);
            fprintf('========================================\n');
        end

        function [tau, adev, params] = compute(data, fs, plot_flag)
            % compute  Allan 方差计算与噪声参数识别
            if nargin < 3, plot_flag = true; end

            [tau, adev] = analysis.AllanVariance.allanVar(data, fs);

            logtau = log10(tau);
            logadev = log10(adev);

            % 角度随机游走 (斜率 -1/2, 在 tau=1s 处)
            [~, idx_1] = min(abs(tau - 1));
            window = 5;
            start_idx = max(1, idx_1 - window);
            end_idx = min(length(tau), idx_1 + window);
            if end_idx - start_idx >= 3
                p = polyfit(logtau(start_idx:end_idx), logadev(start_idx:end_idx), 1);
                N = 10^p(2);
                params.angle_random_walk = N * 60;  % °/√h
            else
                params.angle_random_walk = NaN;
            end

            % 零偏不稳定性 (Allan 曲线最小值)
            [min_val, min_idx] = min(adev);
            params.bias_instability = min_val;

            % 速率随机游走 (斜率 +1/2, 长相关时间)
            long_mask = tau > 100;
            if sum(long_mask) >= 3
                p = polyfit(logtau(long_mask), logadev(long_mask), 1);
                K = 10^p(2) * sqrt(3);
                params.rate_random_walk = K * 60;  % (°/s)/√h
            else
                if length(adev) >= 3
                    [~, idx_300] = min(abs(tau - 300));
                    K = adev(idx_300) * sqrt(tau(idx_300));
                    params.rate_random_walk = K;
                else
                    params.rate_random_walk = NaN;
                end
            end

            if plot_flag
                figure('Name', 'Allan 方差分析');
                loglog(tau, adev, 'b-', 'LineWidth', 2);
                xlabel('\tau (s)'); ylabel('\sigma(\tau)');
                title('Allan 方差分析');
                grid on;
                fprintf('角度随机游走: %.3f °/√h\n', params.angle_random_walk);
                fprintf('零偏不稳定性: %.3e °/s\n', params.bias_instability);
                if isfield(params, 'rate_random_walk') && ~isnan(params.rate_random_walk)
                    fprintf('速率随机游走: %.3e (°/s)/√h\n', params.rate_random_walk);
                end
            end
        end

        function [R_opt, Q_opt] = calcOptimalRQ(params, fs)
            % calcOptimalRQ  根据 Allan 参数计算卡尔曼 R/Q
            %
            % params : struct 含 angle_random_walk (N, °/√h)
            %         可选 rate_random_walk (K, (°/s)/√h)
            % fs     : 采样率 (Hz)
            N = params.angle_random_walk;
            if isfield(params, 'rate_random_walk')
                K = params.rate_random_walk;
            else
                K = NaN;
            end

            dt = 1 / fs;

            % R = 测量噪声协方差
            sigma_meas = (N / 60) * sqrt(dt);
            R_opt = sigma_meas^2;

            % Q = 过程噪声协方差
            if ~isnan(K)
                sigma_q = (K / 60) * sqrt(dt);
                Q_opt = sigma_q^2;
            else
                Q_opt = NaN;
            end
        end

        function [tau, adev] = allanVar(data, fs)
            % allanVar  倍频程分箱 Allan 方差计算
            x = double(data(:));
            n = length(x);
            dt = 1.0 / fs;
            max_pow = floor(log2(n)) - 1;

            taus = [];
            adevs = [];

            for p = 1:max_pow
                m = 2^p;
                n_clusters = floor(n / m);
                if n_clusters < 2, break; end

                clusters = reshape(x(1:n_clusters*m), m, n_clusters)';
                means = mean(clusters, 2);
                avar = 0.5 * mean(diff(means).^2);
                adev_val = sqrt(avar);

                taus(end+1, 1) = m * dt; %#ok<AGROW>
                adevs(end+1, 1) = adev_val; %#ok<AGROW>
            end

            tau = taus;
            adev = adevs;

            % 去除无效值
            valid = isfinite(tau) & isfinite(adev) & tau > 0 & adev > 0;
            tau = tau(valid);
            adev = adev(valid);
        end
    end
end
