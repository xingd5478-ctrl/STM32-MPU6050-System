classdef DataBuffer < handle
    properties (Access = private)
        maxPoints = 5000
        accX_raw, accY_raw, accZ_raw, pitch_raw, roll_raw, yaw_raw
        accX_filt, accY_filt, accZ_filt, pitch_filt, roll_filt, yaw_filt
        timeStamps
        writeIdx = 1
        count = 0
    end
    
    methods
        function obj = DataBuffer(maxPoints)
            if nargin > 0, obj.maxPoints = maxPoints; end
            obj.accX_raw = zeros(1, obj.maxPoints);
            obj.accY_raw = zeros(1, obj.maxPoints);
            obj.accZ_raw = zeros(1, obj.maxPoints);
            obj.pitch_raw = zeros(1, obj.maxPoints);
            obj.roll_raw = zeros(1, obj.maxPoints);
            obj.yaw_raw = zeros(1, obj.maxPoints);
            obj.accX_filt = zeros(1, obj.maxPoints);
            obj.accY_filt = zeros(1, obj.maxPoints);
            obj.accZ_filt = zeros(1, obj.maxPoints);
            obj.pitch_filt = zeros(1, obj.maxPoints);
            obj.roll_filt = zeros(1, obj.maxPoints);
            obj.yaw_filt = zeros(1, obj.maxPoints);
            obj.timeStamps = zeros(1, obj.maxPoints);
        end
        
        function push(obj, ax_raw, ay_raw, az_raw, p_raw, r_raw, y_raw, ...
                        ax_filt, ay_filt, az_filt, p_filt, r_filt, y_filt, t)
            obj.writeIdx = mod(obj.writeIdx, obj.maxPoints) + 1;
            obj.accX_raw(obj.writeIdx) = ax_raw;
            obj.accY_raw(obj.writeIdx) = ay_raw;
            obj.accZ_raw(obj.writeIdx) = az_raw;
            obj.pitch_raw(obj.writeIdx) = p_raw;
            obj.roll_raw(obj.writeIdx) = r_raw;
            obj.yaw_raw(obj.writeIdx) = y_raw;
            obj.accX_filt(obj.writeIdx) = ax_filt;
            obj.accY_filt(obj.writeIdx) = ay_filt;
            obj.accZ_filt(obj.writeIdx) = az_filt;
            obj.pitch_filt(obj.writeIdx) = p_filt;
            obj.roll_filt(obj.writeIdx) = r_filt;
            obj.yaw_filt(obj.writeIdx) = y_filt;
            obj.timeStamps(obj.writeIdx) = t;
            obj.count = min(obj.count + 1, obj.maxPoints);
        end
        
        function [data, t] = getRecentData(obj, n)
            if nargin < 2, n = obj.count; end
            n = min(n, obj.count);
            idx = mod((obj.writeIdx - n + 1 : obj.writeIdx) - 1, obj.maxPoints) + 1;
            data.accX_raw = obj.accX_raw(idx);
            data.accY_raw = obj.accY_raw(idx);
            data.accZ_raw = obj.accZ_raw(idx);
            data.pitch_raw = obj.pitch_raw(idx);
            data.roll_raw = obj.roll_raw(idx);
            data.yaw_raw = obj.yaw_raw(idx);
            data.accX_filt = obj.accX_filt(idx);
            data.accY_filt = obj.accY_filt(idx);
            data.accZ_filt = obj.accZ_filt(idx);
            data.pitch_filt = obj.pitch_filt(idx);
            data.roll_filt = obj.roll_filt(idx);
            data.yaw_filt = obj.yaw_filt(idx);
            t = obj.timeStamps(idx);
        end
        
        function c = getCount(obj)
            c = obj.count;
        end
    end
end