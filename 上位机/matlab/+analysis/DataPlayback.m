classdef DataPlayback < handle
    % DataPlayback  CSV 数据回放引擎
    %
    %   加载 CSV 记录文件并按原始时间戳回放数据
    %
    % 使用方法:
    %   player = analysis.DataPlayback('recordings/mpu6050_20240101_120000.csv');
    %   player.setSpeed(2.0);
    %   player.play();           % 完整回放
    %   player.playCallback(@(row) disp(row.ax_mg));
    %   player.pause(); player.resume(); player.stop();

    properties (SetAccess = private)
        filepath
        data            % 表数据
        speed = 1.0
        isPlaying = false
        isPaused = false
        currentIndex = 1
        totalRows = 0
    end

    properties (Access = private)
        timerObj
        lastTime
        callbackFcn
    end

    methods
        function obj = DataPlayback(filepath)
            % DataPlayback  构造函数
            if nargin >= 1
                obj.load(filepath);
            end
        end

        function load(obj, filepath)
            % load  加载 CSV 文件
            obj.filepath = filepath;
            obj.data = readtable(filepath);
            obj.totalRows = height(obj.data);
            obj.currentIndex = 1;
            fprintf('已加载 %d 行数据: %s\n', obj.totalRows, filepath);
        end

        function setSpeed(obj, speed)
            obj.speed = max(0.1, speed);
        end

        function row = getRow(obj, index)
            % getRow  获取指定行数据 (返回 struct)
            if index < 1 || index > obj.totalRows
                row = [];
                return;
            end
            t = obj.data(index, :);
            names = t.Properties.VariableNames;
            vals = table2array(t);
            row = struct();
            for i = 1:length(names)
                row.(matlab.lang.makeValidName(names{i})) = vals(i);
            end
            row.index = index;
            row.total = obj.totalRows;
        end

        function play(obj)
            % play  开始回放 (一次性)
            if obj.isPlaying, return; end
            if obj.totalRows == 0
                warning('无数据，请先加载 CSV 文件');
                return;
            end

            obj.isPlaying = true;
            obj.isPaused = false;
            obj.currentIndex = 1;

            fprintf('回放开始: %s (%.1fx)\n', obj.filepath, obj.speed);

            tic;
            while obj.isPlaying && obj.currentIndex <= obj.totalRows
                if obj.isPaused
                    pause(0.05);
                    continue;
                end

                row = obj.getRow(obj.currentIndex);

                % 计算等待时间
                if obj.currentIndex > 1 && isfield(row, 'Time')
                    prev_row = obj.getRow(obj.currentIndex - 1);
                    if isfield(prev_row, 'Time')
                        dt = (row.Time - prev_row.Time) / obj.speed;
                        if dt > 0.001
                            pause(dt);
                        end
                    end
                end

                % 回调
                if ~isempty(obj.callbackFcn)
                    obj.callbackFcn(row);
                end

                obj.currentIndex = obj.currentIndex + 1;
            end

            obj.isPlaying = false;
            fprintf('回放完成: %d 帧\n', obj.totalRows);
        end

        function playCallback(obj, fcn)
            % playCallback  设置回调函数
            % fcn : 函数句柄，接收 struct 参数
            obj.callbackFcn = fcn;
        end

        function pause(obj)
            obj.isPaused = true;
        end

        function resume(obj)
            obj.isPaused = false;
        end

        function stop(obj)
            obj.isPlaying = false;
            obj.isPaused = false;
        end

        function data_summary = getSummary(obj)
            % getSummary  返回数据摘要
            if obj.totalRows == 0
                data_summary = [];
                return;
            end
            t = obj.data;
            data_summary = struct();
            data_summary.totalRows = obj.totalRows;
            vars = t.Properties.VariableNames;
            numeric_vars = vars(cellfun(@(v) isnumeric(t.(v)), vars));
            for i = 1:min(5, length(numeric_vars))
                v = numeric_vars{i};
                vals = t.(v);
                data_summary.(v) = struct('min', min(vals), 'max', max(vals), ...
                    'mean', mean(vals), 'std', std(vals));
            end
        end
    end
end
