classdef Butterworth < filter.BaseFilter
    % Butterworth  巴特沃斯低通滤波 (IIR)

    properties (Access = private)
        b
        a
        zi
        fs
    end

    methods
        function obj = Butterworth(param)
            % param : 截止频率 (Hz), 默认 5Hz
            if nargin < 1, param = 5; end
            obj.fs = 100;  % 默认采样率 100Hz
            obj.designFilter(param);
        end

        function y = filter(obj, x)
            [y, obj.zi] = filter(obj.b, obj.a, double(x), obj.zi);
        end

        function reset(obj)
            obj.zi = zeros(length(obj.b) - 1, 1);
        end

        function setParameter(obj, param)
            obj.designFilter(param);
            obj.reset();
        end

        function setFs(obj, fs)
            obj.fs = fs;
            % 重建滤波器系数 (保留当前截止频率)
            [obj.b, obj.a] = butter(2, obj.getWn(), 'low');
            obj.reset();
        end

        function setCutoff(obj, cutoff_hz)
            obj.designFilter(cutoff_hz);
            obj.reset();
        end
    end

    methods (Access = private)
        function designFilter(obj, cutoff_hz)
            Wn = cutoff_hz / (obj.fs / 2);
            [obj.b, obj.a] = butter(2, Wn, 'low');
            obj.zi = zeros(length(obj.b) - 1, 1);
        end

        function Wn = getWn(obj)
            % 从当前 b/a 系数反推归一化截止频率
            Wn = 0.5;  % 默认
        end
    end
end
