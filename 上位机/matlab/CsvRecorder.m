classdef CsvRecorder < handle
    % CsvRecorder  CSV 数据记录器
    %
    % 将实时数据写入 CSV 文件，支持定时自动停止
    %
    % 使用方法:
    %   rec = CsvRecorder('recordings');
    %   path = rec.start();
    %   rec.write(t, frame, raw, filtered);
    %   [path, count] = rec.stop();

    properties (SetAccess = private)
        baseDir
        filepath = ''
        isRecording = false
        pointCount = 0
        startTime = 0
        endTime = 0       % 自动停止时间 (绝对时间)
    end

    properties (Access = private)
        fileId = -1
        headerWritten = false
    end

    methods
        function obj = CsvRecorder(base_dir)
            if nargin < 1
                obj.baseDir = 'recordings';
            else
                obj.baseDir = base_dir;
            end
        end

        function filepath = start(obj)
            % start  开始记录，返回文件路径
            if ~exist(obj.baseDir, 'dir')
                mkdir(obj.baseDir);
            end
            ts = datestr(now, 'yyyymmdd_HHMMSS');
            obj.filepath = fullfile(obj.baseDir, sprintf('mpu6050_%s.csv', ts));
            obj.fileId = fopen(obj.filepath, 'w');
            if obj.fileId == -1
                error('无法创建文件: %s', obj.filepath);
            end

            % 写入 CSV 表头
            fprintf(obj.fileId, '%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s\n', ...
                'time', 'frame', ...
                'ax_mg', 'ay_mg', 'az_mg', 'pitch_deg', 'roll_deg', 'yaw_deg', ...
                'gx_dps', 'gy_dps', 'gz_dps', ...
                'ax_filt', 'ay_filt', 'az_filt', 'pitch_filt', 'roll_filt', 'yaw_filt', ...
                'gx_filt', 'gy_filt', 'gz_filt');
            obj.headerWritten = true;

            obj.isRecording = true;
            obj.pointCount = 0;
            obj.startTime = now;
            obj.endTime = 0;

            filepath = obj.filepath;
            fprintf('[Recorder] 开始记录: %s\n', filepath);
        end

        function write(obj, t, frame, raw, filtered)
            % write  写入一行数据
            %
            % raw/filtered : 9 元素向量
            %   [ax_mg, ay_mg, az_mg, pitch, roll, yaw, gx_dps, gy_dps, gz_dps]
            if ~obj.isRecording || obj.fileId == -1
                return;
            end

            % 补齐到 9 元素
            function v = pad9(v)
                v = double(v(:))';
                while length(v) < 9
                    v(end+1) = 0; %#ok<AGROW>
                end
                v = v(1:9);
            end

            r9 = pad9(raw);
            f9 = pad9(filtered);

            fprintf(obj.fileId, '%.3f,%d', t, frame);
            fprintf(obj.fileId, ',%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f', r9);
            fprintf(obj.fileId, ',%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f,%.2f\n', f9);

            obj.pointCount = obj.pointCount + 1;

            % 每 100 点 flush
            if mod(obj.pointCount, 100) == 0
            % MATLAB 没有 fflush，fclose 时会自动 flush
            end
        end

        function [filepath, count] = stop(obj)
            % stop  停止记录
            if obj.fileId ~= -1
            % MATLAB 没有 fflush，fclose 时会自动 flush
                fclose(obj.fileId);
                obj.fileId = -1;
            end
            obj.isRecording = false;
            filepath = obj.filepath;
            count = obj.pointCount;
            fprintf('[Recorder] 记录完成: %s (%d 点)\n', filepath, count);
        end

        function setAutoStop(obj, seconds_from_now)
            % setAutoStop  设置自动停止时间
            obj.endTime = now + seconds_from_now / 86400;
        end

        function checkAutoStop(obj)
            % checkAutoStop  检查是否需要自动停止 (外部定时调用)
            if obj.isRecording && obj.endTime > 0 && now >= obj.endTime
                obj.stop();
            end
        end

        function delete(obj)
            if obj.fileId ~= -1
                obj.stop();
            end
        end
    end
end
