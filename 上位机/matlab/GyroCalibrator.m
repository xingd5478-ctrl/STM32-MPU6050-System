classdef GyroCalibrator < handle
    % GyroCalibrator  陀螺零偏校准
    %
    %   累积前 N 帧原始 LSB 值计算均值偏置。
    %   输入和输出均在原始 int16 LSB 域。

    properties
        n_samples  % 校准需要的样本数
        done       % 校准是否完成
    end

    properties (Access = private)
        buffer     % 累积样本缓冲
        offset_    % 计算的偏置 (raw LSB)
    end

    methods
        function obj = GyroCalibrator(n_samples)
            if nargin < 1, n_samples = 100; end
            obj.n_samples = n_samples;
            obj.buffer = [];
            obj.offset_ = [0, 0, 0];
            obj.done = false;
        end

        function result = push(obj, gyro_raw)
            % push  输入一帧原始陀螺值，返回是否校准完成
            % gyro_raw : [gx, gy, gz] int16 原始值 (3 元素向量)
            if obj.done
                result = true;
                return;
            end
            obj.buffer(end+1, :) = double(gyro_raw(:)');
            if size(obj.buffer, 1) >= obj.n_samples
                obj.offset_ = mean(obj.buffer, 1);
                obj.done = true;
                offset_dps = obj.offset_ / 131.0;  % LSB → dps
                fprintf('[CALIB] Gyro offset (raw) = [%d %d %d] ≈ (%.2f, %.2f, %.2f) dps\n', ...
                    int32(obj.offset_(1)), int32(obj.offset_(2)), int32(obj.offset_(3)), ...
                    offset_dps(1), offset_dps(2), offset_dps(3));
                result = true;
                return;
            end
            result = false;
        end

        function corrected = apply(obj, gyro_raw)
            % apply  应用零偏补偿
            % gyro_raw : [gx, gy, gz] int16 原始值
            % corrected: 补偿后的值 (double)
            corrected = double(gyro_raw(:)') - obj.offset_;
        end

        function reset(obj)
            obj.buffer = [];
            obj.offset_ = [0, 0, 0];
            obj.done = false;
        end
    end
end
