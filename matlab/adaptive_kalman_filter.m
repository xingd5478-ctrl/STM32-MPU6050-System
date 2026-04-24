function [filtered, state] = adaptive_kalman_filter(raw, dt, state, acc_buffer)
if isempty(fieldnames(state))
    % ====== 初始化部分 ======
    state.A = [1 -dt; 0 1];
    state.H = [1 0];
    state.Q_base = diag([0.001, 0.0001]); % 需根据Allan方差调整
    state.R = 0.1;                        % 需根据静止方差调整
    state.x = [raw; 0];
    state.P = eye(2) * 0.1;
    state.win_size = size(acc_buffer,2);
    state.motion_threshold = 0.5;
    state.Q_scale_min = 1;
    % ----- 修改：从传入的state中读取 scale_max，如果没有则用默认值 10 -----
    if isfield(state, 'scale_max')
        state.Q_scale_max = state.scale_max;
    else
        state.Q_scale_max = 10;
    end
else
    % ====== 非初始化时，也更新 Q_scale_max（使滑块调节实时生效） ======
    if isfield(state, 'scale_max')
        state.Q_scale_max = state.scale_max;
    end
    % 注意：不要覆盖原有的其他状态（如x, P等）
end

% 运动强度估计
if ~isempty(acc_buffer)
    acc_mag = sqrt(sum(acc_buffer.^2, 1));
    motion = var(acc_mag);
else
    motion = 0;
end

scale = state.Q_scale_min;
if motion > state.motion_threshold
    scale = state.Q_scale_min + (state.Q_scale_max - state.Q_scale_min) * ...
            min(1, (motion - state.motion_threshold) / state.motion_threshold);
end
Q = state.Q_base;
Q(1,1) = Q(1,1) * scale;

% 卡尔曼滤波
x_pred = state.A * state.x;
P_pred = state.A * state.P * state.A' + Q;
K = P_pred * state.H' / (state.H * P_pred * state.H' + state.R);
state.x = x_pred + K * (raw - state.H * x_pred);
state.P = (eye(2) - K * state.H) * P_pred;

filtered = state.x(1);
end