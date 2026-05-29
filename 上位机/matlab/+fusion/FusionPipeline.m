classdef FusionPipeline < handle
    % FusionPipeline  完整的融合流水线：校准 → 滤波 → 姿态融合
    %
    %   支持两种模式:
    %     raw_only=false (默认): 执行完整校准+滤波+Madgwick 融合
    %     raw_only=true:        直通模式, 仅做单位转换 (用于 Allan 方差等实验)
    %
    % 使用方法:
    %   pipeline = fusion.FusionPipeline();
    %   result = pipeline.process(accel_raw, gyro_raw, timestamp_ms);
    %   result 包含: q, roll, pitch, yaw, accel_mg, gyro_dps, calibrated

    properties (Access = private)
        raw_only
        gyro_calib
        accel_calib
        gyro_dz
        accel_ema
        madgwick
        last_tick = 0
        initialized = false
    end

    methods
        function obj = FusionPipeline(raw_only)
            if nargin < 1, raw_only = false; end
            obj.raw_only = raw_only;
            obj.gyro_calib = fusion.GyroCalibrator();
            obj.accel_calib = fusion.AccelCalibrator();
            obj.gyro_dz = fusion.GyroDeadZone();
            obj.accel_ema = fusion.AccelEMA();
            obj.madgwick = fusion.MadgwickAHRS();
        end

        function result = process(obj, accel_raw, gyro_raw, timestamp_ms)
            % process  处理一帧原始数据
            %
            % 输入:
            %   accel_raw   : [ax, ay, az] int16 加速度原始值
            %   gyro_raw    : [gx, gy, gz] int16 陀螺原始值
            %   timestamp_ms: 时间戳 (ms)
            % 输出:
            %   result : struct 包含 q, roll, pitch, yaw, accel_mg, gyro_dps,
            %                   accel_raw, gyro_raw, gyro_raw_dps, calibrated

            % 单位转换 (原始 LSB → 物理单位)
            ACCEL_LSB_PER_G = 16384;
            GYRO_LSB_PER_DPS = 131;
            ax_mg = double(accel_raw(:)') / ACCEL_LSB_PER_G * 1000.0;

            if obj.raw_only
                % ═══ 直通模式 ═══
                gx_dps = double(gyro_raw(:)') / GYRO_LSB_PER_DPS;
                result = struct('q', [1,0,0,0], 'roll',0, 'pitch',0, 'yaw',0, ...
                    'accel_mg', ax_mg, 'gyro_dps', gx_dps, ...
                    'accel_raw', double(accel_raw), 'gyro_raw', double(gyro_raw), ...
                    'gyro_raw_dps', gx_dps, 'calibrated', true);
                return;
            end

            % ═══ 校准阶段 ═══
            gyro_calibrating = ~obj.gyro_calib.push(gyro_raw);
            accel_calibrating = ~obj.accel_calib.push(accel_raw);

            if gyro_calibrating || accel_calibrating
                result = struct('q', [1,0,0,0], 'roll',0, 'pitch',0, 'yaw',0, ...
                    'accel_mg', ax_mg, ...
                    'gyro_dps', double(gyro_raw(:)') / GYRO_LSB_PER_DPS, ...
                    'accel_raw', double(accel_raw), 'gyro_raw', double(gyro_raw), ...
                    'gyro_raw_dps', double(gyro_raw(:)') / GYRO_LSB_PER_DPS, ...
                    'calibrated', false);
                return;
            end

            % ── 应用零偏补偿 (LSB 域) ──
            gyro_calib = obj.gyro_calib.apply(gyro_raw);
            accel_bias = obj.accel_calib.apply(accel_raw);

            % ── 陀螺死区 ──
            gyro_dz = obj.gyro_dz.apply(gyro_calib);

            % ── 加速度 EMA ──
            accel_filt = obj.accel_ema.apply(accel_bias);

            % ── DT 计算 ──
            if ~obj.initialized
                obj.last_tick = timestamp_ms;
                obj.initialized = true;
                dt = 0.01;
            else
                dt = (timestamp_ms - obj.last_tick) / 1000.0;
                if dt <= 0 || dt > 0.1
                    dt = 0.01;
                end
                obj.last_tick = timestamp_ms;
            end

            % ── 姿态融合 ──
            q = obj.madgwick.update(accel_filt, gyro_dz, dt);
            [roll, pitch, yaw] = obj.madgwick.getEuler();

            % ── 输出 ──
            gx_dps = gyro_dz / GYRO_LSB_PER_DPS;

            result = struct('q', q, 'roll', roll, 'pitch', pitch, 'yaw', yaw, ...
                'accel_mg', ax_mg, 'gyro_dps', gx_dps, ...
                'accel_raw', double(accel_raw), 'gyro_raw', double(gyro_raw), ...
                'gyro_raw_dps', double(gyro_raw(:)') / GYRO_LSB_PER_DPS, ...
                'calibrated', true);
        end

        function done = isCalibrated(obj)
            done = obj.gyro_calib.done && obj.accel_calib.done;
        end

        function reset(obj)
            obj.gyro_calib.reset();
            obj.accel_calib.reset();
            obj.gyro_dz = fusion.GyroDeadZone();
            obj.accel_ema.reset();
            obj.madgwick.reset();
            obj.last_tick = 0;
            obj.initialized = false;
        end
    end
end
