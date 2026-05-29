function sage_husa_compare()
%% Sage-Husa 自适应卡尔曼滤波 vs 固定Q vs 自适应Q — 对比分析
% 基于实验三(抗干扰恢复)数据
% 2026-05-04

%% ===== 参数设置 =====
dt = 0.01;          % 100Hz采样
R0 = 0.000101;      % Allan方差映射的R
Q0 = 0.000111;      % Allan方差映射的Q
b  = 0.98;          % Sage-Husa遗忘因子
R_min = 1e-6;       % R下界保护
Q_min = 1e-8;       % Q下界保护

% 四组参数
params = struct();
params(1).name = 'A(经验默认 R=0.1 Q=0.001)';
params(1).R = 0.1;      params(1).Q = 0.001;    params(1).adaptive = false;
params(2).name = 'B(Allan固定 R=0.000101 Q=0.000111)';
params(2).R = R0;       params(2).Q = Q0;       params(2).adaptive = false;
params(3).name = 'C(Allan自适应 Q_base=0.000111)';
params(3).R = R0;       params(3).Q = Q0;       params(3).adaptive = true;
params(4).name = 'Sage-Husa (b=0.98)';
params(4).R = R0;       params(4).Q = Q0;       params(4).sage_husa = true;

%% ===== 标量卡尔曼滤波器 (含角度包裹) =====
function [yaw_est, Q_hist, K_hist] = scalar_kalman(gyro_rate, z_obs, dt, R, Q, varargin)
    % 可选参数: 自适应Q / Sage-Husa
    p = inputParser;
    addParameter(p, 'adaptive', false);
    addParameter(p, 'sage_husa', false);
    addParameter(p, 'acc_var', []);  % 自适应Q需要的加速度方差
    addParameter(p, 'b', 0.98);      % Sage-Husa遗忘因子
    parse(p, varargin{:});

    N = length(gyro_rate);
    yaw_est = zeros(1, N);
    Q_hist  = zeros(1, N);
    K_hist  = zeros(1, N);

    x = 0;          % 初始偏航角 (不包裹, 累积值)
    P = 0.1;        % 初始协方差
    Qk = Q;         % 当前Q
    Rk = R;         % 当前R

    for k = 1:N
        % 预测
        x_pred = x + gyro_rate(k) * dt;
        P_pred = P + Qk;

        % 观测残差 (角度包裹到 ±180°)
        innovation = z_obs(k) - x_pred;
        innovation = mod(innovation + 180, 360) - 180;

        % 卡尔曼增益
        K = P_pred / (P_pred + Rk);

        % 更新 (不包裹, 保持累积值)
        x = x_pred + K * innovation;
        P = (1 - K) * P_pred;

        % ---- Sage-Husa 自适应估计 R 和 Q ----
        if p.Results.sage_husa
            d_k = (1 - p.Results.b) / (1 - p.Results.b^k);  % 渐消因子
            % 更新R
            Rk = (1 - d_k) * Rk + d_k * (innovation^2 - P_pred);
            if Rk < R_min, Rk = R_min; end
            % 更新Q
            Qk = (1 - d_k) * Qk + d_k * ((K * innovation)^2);
            if Qk < Q_min, Qk = Q_min; end
        end

        % ---- 自适应Q (基于加速度幅值方差) ----
        if p.Results.adaptive && ~isempty(p.Results.acc_var)
            M_thres = 0.3;
            beta_max = 10;
            acc_var_k = p.Results.acc_var(k);
            if acc_var_k <= M_thres
                Qk = Q;  % 基线值
            else
                ratio = min(1, (acc_var_k - M_thres) / M_thres);
                Qk = Q * (1 + (beta_max - 1) * ratio);
            end
        end

        yaw_est(k) = x;
        Q_hist(k)  = Qk;
        K_hist(k)  = K;
    end
end

%% ===== 加载实验数据 =====
data_dir = '../experiments/data/3/3.(3)/';
files = {'set1_fixed_currentyaw.csv', 'set3_fixed_currentyaw.csv'};
set_labels = {'PARAM_SET=1 (经验默认)', 'PARAM_SET=3 (Allan自适应)'};

all_results = {};

for f_idx = 1:length(files)
    fname = fullfile(data_dir, files{f_idx});
    fprintf('\n===== 加载 %s =====\n', set_labels{f_idx});

    % 读取CSV
    fid = fopen(fname, 'r');
    raw = textscan(fid, '%s', 'Delimiter', '\n');
    fclose(fid);
    lines = raw{1};

    % 按START分段
    start_idx = find(contains(lines, '>>> START'));
    n_runs = length(start_idx);
    fprintf('共 %d 次推动\n', n_runs);

    run_results = {};
    for run = 1:n_runs
        % 提取本次数据
        if run < n_runs
            seg = lines(start_idx(run):start_idx(run+1)-1);
        else
            seg = lines(start_idx(run):end);
        end

        % 解析CSV行
        gyro_dps = []; acc_angle = []; current_yaw = []; kalman_yaw = []; acc_var = [];
        for i = 2:length(seg)  % 跳过START行
            parts = strsplit(seg{i}, ',');
            if length(parts) >= 8 && (strcmp(parts{2}, 'K') || strcmp(parts{2}, 'G'))
                gyro_dps(end+1)   = str2double(parts{7});    % gyro_dps
                acc_angle(end+1)  = str2double(parts{5});    % acc_angle (column 5)
                current_yaw(end+1)= str2double(parts{3});    % current_yaw
                kalman_yaw(end+1) = str2double(parts{4});    % kalman_yaw
                if length(parts) >= 9
                    acc_var(end+1) = str2double(parts{9});   % acc_var
                end
            end
        end

        if length(gyro_dps) < 50, continue; end  % 太短跳过

        % 以current_yaw为参考 (纯陀螺积分 = 真值近似)
        yaw_ref = current_yaw;
        t_vec = (0:length(gyro_dps)-1) * dt;

        % ===== 运行四个卡尔曼滤波器 =====
        est = cell(4, 1);
        Qh  = cell(4, 1);
        for p = 1:4
            prm = params(p);
            if prm.sage_husa
                [est{p}, Qh{p}] = scalar_kalman(gyro_dps, acc_angle, dt, prm.R, prm.Q, ...
                    'sage_husa', true, 'b', b);
            elseif prm.adaptive
                [est{p}, Qh{p}] = scalar_kalman(gyro_dps, acc_angle, dt, prm.R, prm.Q, ...
                    'adaptive', true, 'acc_var', acc_var);
            else
                [est{p}, Qh{p}] = scalar_kalman(gyro_dps, acc_angle, dt, prm.R, prm.Q);
            end
        end

        % ===== 计算指标 =====
        metrics = zeros(4, 4);  % [obs_RMSE, ref_RMSE, Q_mean, Q_range]
        for p = 1:4
            % RMSE vs observation (acc_angle): 衡量滤波器对观测的跟踪能力
            obs_err = est{p} - acc_angle;
            metrics(p, 1) = sqrt(mean(obs_err.^2));
            % RMSE vs gyro reference: 衡量偏航角估计质量
            ref_err = est{p} - yaw_ref;
            metrics(p, 2) = sqrt(mean(ref_err.^2));
            % Q statistics
            metrics(p, 3) = mean(Qh{p});
            metrics(p, 4) = max(Qh{p}) - min(Qh{p});
        end

        run_results{run} = struct('t', t_vec, 'yaw_ref', yaw_ref, ...
            'acc_angle', acc_angle, 'gyro_dps', gyro_dps, ...
            'est', {est}, 'Qh', {Qh}, 'metrics', metrics);

        fprintf('  Run %d: %d samples, obsRMSE: A=%.1f B=%.1f C=%.1f SH=%.1f\n', ...
            run, length(gyro_dps), metrics(1,1), metrics(2,1), metrics(3,1), metrics(4,1));
    end

    all_results{f_idx} = run_results;

    % ===== 选择代表性一次画图 =====
    if ~isempty(run_results)
        best_run = 1;
        rr = run_results{best_run};

        figure('Position', [100, 100, 1400, 800]);

        % 子图1: 四组估计值 vs 参考值
        subplot(2,3,1);
        plot(rr.t, rr.yaw_ref, 'k-', 'LineWidth', 2, 'DisplayName', 'gyro ref');
        hold on;
        colors = {'b', 'g', 'r', 'm'};
        for p = 1:4
            plot(rr.t, rr.est{p}, colors{p}, 'LineWidth', 1.5, ...
                'DisplayName', params(p).name);
        end
        xlabel('Time (s)'); ylabel('Yaw (°)'); title([set_labels{f_idx} ' — Yaw Estimate']);
        legend('Location', 'best'); grid on;

        % 子图2: 估计误差 vs 观测 (acc_angle)
        subplot(2,3,2);
        for p = 1:4
            plot(rr.t, rr.est{p} - rr.acc_angle, colors{p}, 'LineWidth', 1.5, ...
                'DisplayName', [params(p).name sprintf(' obsRMSE=%.1f', rr.metrics(p,1))]);
            hold on;
        end
        xlabel('Time (s)'); ylabel('Est - Obs (°)'); title('Estimation vs Observation (acc angle)');
        legend('Location', 'best'); grid on;

        % 子图3: Q值历程
        subplot(2,3,3);
        for p = [3, 4]  % 只看自适应Q和Sage-Husa的Q变化
            semilogy(rr.t, rr.Qh{p}, colors{p}, 'LineWidth', 1.5, ...
                'DisplayName', params(p).name);
            hold on;
        end
        yline(Q0, 'k--', 'Q baseline');
        xlabel('Time (s)'); ylabel('Q'); title('Q Adaptation History');
        legend('Location', 'best'); grid on;

        % 子图4: 加速度计观测 vs gyro参考
        subplot(2,3,4);
        plot(rr.t, rr.yaw_ref, 'k-', 'LineWidth', 1.5, 'DisplayName', 'gyro ref');
        hold on;
        plot(rr.t, rr.acc_angle, 'r.', 'MarkerSize', 2, 'DisplayName', 'acc angle (obs)');
        xlabel('Time (s)'); ylabel('Yaw (°)'); title('Accelerometer Observation');
        legend; grid on;

        % 子图5: 陀螺角速度
        subplot(2,3,5);
        plot(rr.t, rr.gyro_dps, 'b-', 'LineWidth', 1);
        xlabel('Time (s)'); ylabel('Gyro (°/s)'); title('Gyro Z Angular Rate');
        grid on;

        % 子图6: obsRMSE柱状图
        subplot(2,3,6);
        rmse_vals = [rr.metrics(:,1)'];
        bar(rmse_vals, 'FaceColor', [0.6 0.6 0.6]);
        set(gca, 'XTickLabel', {'A(经验)', 'B(Allan)', 'C(自适应)', 'Sage-Husa'});
        ylabel('obsRMSE (°)'); title('RMSE vs Observation (acc angle)');
        grid on;
        for i = 1:4
            text(i, rmse_vals(i)+1, sprintf('%.1f', rmse_vals(i)), ...
                'HorizontalAlignment', 'center', 'FontSize', 9);
        end

        sgtitle(set_labels{f_idx});

        % 保存
        [~, base] = fileparts(files{f_idx});
        saveas(gcf, fullfile(data_dir, [base '_sage_husa_compare.png']));
        fprintf('  图表已保存\n');
    end
end

%% ===== 汇总统计 =====
fprintf('\n========== 汇总对比 (obsRMSE = RMSE vs acc_angle观测) ==========\n');
fprintf('%-30s %8s %8s %8s %8s\n', '配置', 'A(经验)', 'B(Allan)', 'C(自适应)', 'Sage-Husa');
fprintf('%s\n', repmat('-', 1, 70));

for f_idx = 1:length(all_results)
    rr = all_results{f_idx};
    if isempty(rr), continue; end

    all_obs_rmse = zeros(4, length(rr));
    all_ref_rmse = zeros(4, length(rr));
    all_q_mean   = zeros(4, length(rr));
    for run = 1:length(rr)
        all_obs_rmse(:, run) = rr{run}.metrics(:, 1);
        all_ref_rmse(:, run) = rr{run}.metrics(:, 2);
        all_q_mean(:, run)   = rr{run}.metrics(:, 3);
    end
    mean_obs = mean(all_obs_rmse, 2);
    mean_ref = mean(all_ref_rmse, 2);
    mean_q   = mean(all_q_mean, 2);

    fprintf('%-30s', set_labels{f_idx});
    fprintf(' %8.1f %8.1f %8.1f %8.1f\n', mean_obs(1), mean_obs(2), mean_obs(3), mean_obs(4));
    fprintf('  refRMSE(vs gyro):           ');
    fprintf(' %8.0f %8.0f %8.0f %8.0f\n', mean_ref(1), mean_ref(2), mean_ref(3), mean_ref(4));
    fprintf('  Q均值:                      ');
    fprintf(' %8.5f %8.5f %8.5f %8.5f\n', mean_q(1), mean_q(2), mean_q(3), mean_q(4));
end

fprintf('\n=== 分析完成 ===\n');
end
