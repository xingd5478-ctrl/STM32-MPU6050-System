classdef NoFilter < filter.BaseFilter
    % NoFilter  关闭滤波——直通

    methods
        function y = filter(obj, x) %#ok<INUSD>
            y = x;
        end

        function reset(obj) %#ok<MANU>
        end

        function setParameter(obj, param) %#ok<INUSD>
        end
    end
end
