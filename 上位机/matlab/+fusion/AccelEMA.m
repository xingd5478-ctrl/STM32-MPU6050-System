classdef AccelEMA < handle
    % AccelEMA  加速度 EMA 低通滤波 (原始 LSB 域)

    properties (Access = private)
        alpha
        s
    end

    methods
        function obj = AccelEMA(alpha)
            if nargin < 1, alpha = 0.4; end
            obj.alpha = alpha;
            obj.s = [];
        end

        function filtered = apply(obj, accel_lsb)
            if isempty(obj.s)
                obj.s = double(accel_lsb(:)');
            else
                obj.s = obj.s + obj.alpha * (double(accel_lsb(:)') - obj.s);
            end
            filtered = obj.s;
        end

        function reset(obj)
            obj.s = [];
        end
    end
end
