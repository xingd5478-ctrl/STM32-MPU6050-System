classdef Median < filter.BaseFilter
    % Median  中值滤波

    properties (Access = private)
        windowSize
        buffer
    end

    methods
        function obj = Median(param)
            if nargin < 1, param = 7; end
            obj.windowSize = round(param);
            obj.buffer = [];
        end

        function y = filter(obj, x)
            if length(obj.buffer) < obj.windowSize
                obj.buffer = [obj.buffer, double(x)];
            else
                obj.buffer = [obj.buffer(2:end), double(x)];
            end
            y = median(obj.buffer);
        end

        function reset(obj)
            obj.buffer = [];
        end

        function setParameter(obj, param)
            obj.windowSize = round(param);
            obj.reset();
        end
    end
end
