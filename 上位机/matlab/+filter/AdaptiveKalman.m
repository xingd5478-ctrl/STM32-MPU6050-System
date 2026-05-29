classdef AdaptiveKalman < filter.BaseFilter
    % AdaptiveKalman  自适应卡尔曼滤波
    %
    %   根据运动强度动态调整 Q(1,1)。

    properties (Access = private)
        Q_angle
        Q_bias
        R_measure
        motion_window
        motion_threshold
        scale_max
        dt

        x       % 角度
        b       % 偏置
        P       % 协方差 [2x2]
        motion_buf   % 运动强度缓冲
    end

    methods
        function obj = AdaptiveKalman(param)
            % param : scale_max (运动强度缩放上限), 默认 10
            if nargin < 1, param = 10; end
            obj.Q_angle = 0.001;
            obj.Q_bias = 0.003;
            obj.R_measure = 0.5;
            obj.motion_window = 20;
            obj.motion_threshold = 0.5;
            obj.scale_max = param;
            obj.dt = 0.01;
            obj.x = 0;
            obj.b = 0;
            obj.P = eye(2);
            obj.motion_buf = zeros(1, 0);
        end

        function y = filter(obj, x)
            x = double(x);

            % 更新运动缓冲
            obj.motion_buf = [obj.motion_buf, x];
            if length(obj.motion_buf) > obj.motion_window
                obj.motion_buf = obj.motion_buf(2:end);
            end

            % 自适应缩放
            scale = obj.motionScale();

            Q = obj.Q_angle * scale;

            % Predict
            obj.P(1,1) = obj.P(1,1) + obj.dt * (obj.dt * obj.P(2,2) - obj.P(1,2) - obj.P(2,1) + Q);
            obj.P(1,2) = obj.P(1,2) - obj.dt * obj.P(2,2);
            obj.P(2,1) = obj.P(2,1) - obj.dt * obj.P(2,2);
            obj.P(2,2) = obj.P(2,2) + obj.Q_bias * obj.dt;

            % Update
            y_res = x - obj.x;
            s = obj.P(1,1) + obj.R_measure;
            k0 = obj.P(1,1) / s;
            k1 = obj.P(2,1) / s;

            obj.x = obj.x + k0 * y_res;
            obj.b = obj.b + k1 * y_res;

            P00 = obj.P(1,1);
            P01 = obj.P(1,2);
            obj.P(1,1) = obj.P(1,1) - k0 * P00;
            obj.P(1,2) = obj.P(1,2) - k0 * P01;
            obj.P(2,1) = obj.P(2,1) - k1 * P00;
            obj.P(2,2) = obj.P(2,2) - k1 * P01;

            y = obj.x;
        end

        function reset(obj)
            obj.x = 0;
            obj.b = 0;
            obj.P = eye(2);
            obj.motion_buf = zeros(1, 0);
        end

        function setParameter(obj, param)
            obj.scale_max = param;
            obj.reset();
        end
    end

    methods (Access = private)
        function s = motionScale(obj)
            if length(obj.motion_buf) < obj.motion_window
                s = 1.0;
                return;
            end
            variance = var(obj.motion_buf);
            if variance <= obj.motion_threshold
                s = 1.0;
                return;
            end
            ratio = min(1.0, (variance - obj.motion_threshold) / obj.motion_threshold);
            s = 1.0 + (obj.scale_max - 1.0) * ratio;
        end
    end
end
