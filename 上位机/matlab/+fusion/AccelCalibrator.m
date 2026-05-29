classdef AccelCalibrator < handle
    % AccelCalibrator  加速度偏置校准
    %
    %   累积前 N 帧原始 LSB 值计算偏置。
    %   假设初始静止时 Z 轴为 +1g。

    properties
        n_samples
        done
    end

    properties (Access = private)
        buffer
        bias_
        ACCEL_LSB_PER_G = 16384
    end

    methods
        function obj = AccelCalibrator(n_samples)
            if nargin < 1, n_samples = 100; end
            obj.n_samples = n_samples;
            obj.buffer = [];
            obj.bias_ = [0, 0, 0];
            obj.done = false;
        end

        function result = push(obj, accel_raw)
            if obj.done
                result = true;
                return;
            end
            obj.buffer(end+1, :) = double(accel_raw(:)');
            if size(obj.buffer, 1) >= obj.n_samples
                mean_val = mean(obj.buffer, 1);
                obj.bias_ = mean_val;
                obj.bias_(3) = obj.bias_(3) - obj.ACCEL_LSB_PER_G;  % Z 期望 +1g
                obj.done = true;
                fprintf('[CALIB] Accel bias (raw): [%d %d %d]\n', ...
                    int32(obj.bias_(1)), int32(obj.bias_(2)), int32(obj.bias_(3)));
                result = true;
                return;
            end
            result = false;
        end

        function corrected = apply(obj, accel_raw)
            corrected = double(accel_raw(:)') - obj.bias_;
        end

        function reset(obj)
            obj.buffer = [];
            obj.bias_ = [0, 0, 0];
            obj.done = false;
        end
    end
end
