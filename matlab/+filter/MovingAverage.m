classdef MovingAverage < filter.BaseFilter
    properties (Access = private)
        windowSize
        buffer
        idx
    end
    
    methods
        function obj = MovingAverage(param)
            obj.windowSize = round(param);
            obj.buffer = zeros(1, obj.windowSize);
            obj.idx = 1;
        end
        
        function y = filter(obj, x)
            obj.buffer(obj.idx) = x;
            obj.idx = mod(obj.idx, obj.windowSize) + 1;
            y = mean(obj.buffer);
        end
        
        function reset(obj)
            obj.buffer(:) = 0;
            obj.idx = 1;
        end
        
        function setParameter(obj, param)
            obj.windowSize = round(param);
            obj.reset();
        end
    end
end