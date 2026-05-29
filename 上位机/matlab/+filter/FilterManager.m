classdef FilterManager < handle
    % FilterManager  多通道滤波器管理器 (每个通道独立实例)
    %
    % 使用方法:
    %   fm = filter.FilterManager('NoFilter', 6);
    %   y = fm.apply(0, x);       % 对通道0滤波
    %   fm.changeFilter('Kalman');
    %   fm.resetAll();

    properties (Access = private)
        filter_name
        filters
    end

    methods
        function obj = FilterManager(filter_name, n_channels)
            if nargin < 2, n_channels = 6; end
            obj.filter_name = filter_name;
            obj.filters = cell(n_channels, 1);
            for i = 1:n_channels
                obj.filters{i} = filter.FilterManager.createFilter(filter_name);
            end
        end

        function y = apply(obj, ch, x)
            y = obj.filters{ch}.filter(x);
        end

        function resetAll(obj)
            for i = 1:length(obj.filters)
                obj.filters{i}.reset();
            end
        end

        function changeFilter(obj, filter_name)
            obj.filter_name = filter_name;
            n = length(obj.filters);
            for i = 1:n
                obj.filters{i} = filter.FilterManager.createFilter(filter_name);
            end
        end

        function name = getFilterName(obj)
            name = obj.filter_name;
        end
    end

    methods (Static)
        function f = createFilter(name)
            switch name
                case {'关闭', 'NoFilter'}
                    f = filter.NoFilter();
                case {'移动平均', 'MovingAverage'}
                    f = filter.MovingAverage(10);
                case {'巴特沃斯低通', 'Butterworth'}
                    f = filter.Butterworth(5);
                case {'中值滤波', 'Median'}
                    f = filter.Median(7);
                case {'指数加权平均', 'Exponential'}
                    f = filter.Exponential(0.3);
                case {'互补滤波', 'Complementary'}
                    f = filter.Complementary(0.98);
                case {'卡尔曼滤波', 'Kalman'}
                    f = filter.Kalman(0.001, 0.5);
                case {'自适应卡尔曼', 'AdaptiveKalman'}
                    f = filter.AdaptiveKalman(10);
                otherwise
                    f = filter.NoFilter();
            end
        end
    end
end
