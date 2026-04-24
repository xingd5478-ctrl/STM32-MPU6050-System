classdef (Abstract) BaseFilter < handle
    methods (Abstract)
        % 对单个数据点进行滤波
        y = filter(obj, x)
        % 重置滤波器状态
        reset(obj)
        % 动态修改参数
        setParameter(obj, param)
    end
end