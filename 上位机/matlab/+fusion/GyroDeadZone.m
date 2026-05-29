classdef GyroDeadZone < handle
    % GyroDeadZone  陀螺死区滤波 (原始 LSB 域)
    %
    %   极小角速度置零，消除静止时的微振动噪声。

    properties (Access = private)
        threshold_lsb
        GYRO_LSB_PER_DPS = 131
    end

    methods
        function obj = GyroDeadZone(threshold_dps, lsb_per_dps)
            if nargin < 1, threshold_dps = 0.1; end
            if nargin < 2, lsb_per_dps = obj.GYRO_LSB_PER_DPS; end
            obj.threshold_lsb = round(threshold_dps * lsb_per_dps);
        end

        function corrected = apply(obj, gyro_lsb)
            corrected = double(gyro_lsb(:)');
            corrected(abs(corrected) <= obj.threshold_lsb) = 0;
        end
    end
end
