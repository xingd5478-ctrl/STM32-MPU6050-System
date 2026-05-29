classdef Kalman < filter.BaseFilter
    % Kalman  一维卡尔曼滤波 (定常 Q/R)
    %
    % 使用方法:
    %   kf = filter.Kalman(0.001, 0.5);  % Q=0.001, R=0.5
    %   y = kf.filter(x);

    properties (Access = private)
        Q           % 过程噪声方差
        R           % 测量噪声方差
        x           % 状态: 角度
        b           % 状态: 偏置
        P           % 协方差矩阵 [2x2]
        dt          % 采样间隔
    end

    methods
        function obj = Kalman(Q, R)
            if nargin < 1, Q = 0.001; end
            if nargin < 2, R = 0.5; end
            obj.Q = Q;
            obj.R = R;
            obj.x = 0;
            obj.b = 0;
            obj.P = eye(2);
            obj.dt = 0.01;  % 默认 100Hz
        end

        function y = filter(obj, x)
            x = double(x);

            % Predict
            obj.P(1,1) = obj.P(1,1) + obj.dt * (obj.dt * obj.P(2,2) - obj.P(1,2) - obj.P(2,1) + obj.Q);
            obj.P(1,2) = obj.P(1,2) - obj.dt * obj.P(2,2);
            obj.P(2,1) = obj.P(2,1) - obj.dt * obj.P(2,2);
            obj.P(2,2) = obj.P(2,2) + obj.Q * obj.dt;

            % Update
            y_res = x - obj.x;
            s = obj.P(1,1) + obj.R;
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
        end

        function setParameter(obj, param)
            obj.Q = param;
            obj.reset();
        end

        function setQ(obj, q)
            obj.Q = q;
        end

        function setR(obj, r)
            obj.R = r;
        end
    end
end
