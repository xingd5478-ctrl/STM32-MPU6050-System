classdef Exponential < filter.BaseFilter
    % Exponential  指数加权移动平均 (EWMA)

    properties (Access = private)
        alpha
        last
    end

    methods
        function obj = Exponential(param)
            % param : alpha (0~1), 默认 0.3
            if nargin < 1, param = 0.3; end
            obj.alpha = param;
            obj.last = [];
        end

        function y = filter(obj, x)
            if isempty(obj.last)
                obj.last = double(x);
            else
                obj.last = obj.alpha * double(x) + (1 - obj.alpha) * obj.last;
            end
            y = obj.last;
        end

        function reset(obj)
            obj.last = [];
        end

        function setParameter(obj, param)
            obj.alpha = param;
            obj.reset();
        end
    end
end
