classdef Complementary < filter.BaseFilter
    % Complementary  互补滤波 (简化版，用于单通道)
    %
    %   angle = α * prev + (1-α) * measured
    %   注意：此简化版本假设 x 是加速度计观测角度

    properties (Access = private)
        alpha
        angle
    end

    methods
        function obj = Complementary(param)
            % param : alpha (0~1), 默认 0.98
            if nargin < 1, param = 0.98; end
            obj.alpha = param;
            obj.angle = 0;
        end

        function y = filter(obj, x)
            obj.angle = obj.alpha * obj.angle + (1 - obj.alpha) * double(x);
            y = obj.angle;
        end

        function reset(obj)
            obj.angle = 0;
        end

        function setParameter(obj, param)
            obj.alpha = param;
            obj.reset();
        end
    end
end
