classdef FrameParser
    % FrameParser  帧解析器
    %
    % 支持两种帧类型:
    %   FRAME_QUAT_ACCEL (0xAA55, 30B): 四元数 + 加速度
    %   FRAME_RAW_6AXIS  (0xAADD, 20B): 原始6轴 (加速度 + 陀螺仪)
    %
    % 使用方法:
    %   result = protocol.FrameParser.parse(frame_bytes);
    %   % 返回 struct 或 [] (若解析失败)

    properties (Constant)
        FRAME_QUAT_ACCEL = uint16(hex2dec('AA55'))
        FRAME_RAW_6AXIS  = uint16(hex2dec('AADD'))
        FRAME_SIZE       = 30
        FRAME_RAW_SIZE   = 20
        ACCEL_SCALE      = 16384.0
        GYRO_SCALE       = 131.0
    end

    methods (Static)
        function result = parse(frame)
            % parse  解析一帧数据
            % frame : uint8 数组
            % 返回 struct 或 [] (无效帧)

            if length(frame) < 2
                result = [];
                return;
            end

            frame_type = typecast(frame(1:2), 'uint16');
            frame_type = swapbytes(frame_type(1));

            switch frame_type
                case protocol.FrameParser.FRAME_QUAT_ACCEL
                    result = protocol.FrameParser.parseQuatAccel(frame);
                case protocol.FrameParser.FRAME_RAW_6AXIS
                    result = protocol.FrameParser.parseRaw6Axis(frame);
                otherwise
                    result = [];
            end
        end

        function result = parseQuatAccel(frame)
            % parseQuatAccel  解析 30B 四元数+加速度帧
            if length(frame) < protocol.FrameParser.FRAME_SIZE
                result = []; return;
            end

            payload_len = double(frame(3));
            if payload_len ~= 24
                result = []; return;
            end

            % CRC 校验
            if ~protocol.CRC16.verify(frame, 28)
                result = []; return;
            end

            % 序号
            seq = double(frame(4)) + bitshift(double(bitand(frame(5), 127)), 8);

            % 四元数 (4 x float32, little-endian)
            q = typecast(frame(7:22), 'single');  % bytes 6:21 → 0-based: 6:22

            % 加速度 (3 x int16, little-endian)
            accel_raw = typecast(frame(23:28), 'int16');

            result = struct('type', 'quat_accel', 'seq', seq, ...
                'q', double(q), ...
                'accel_raw', double(accel_raw));
        end

        function result = parseRaw6Axis(frame)
            % parseRaw6Axis  解析 20B 原始6轴帧
            if length(frame) < protocol.FrameParser.FRAME_RAW_SIZE
                result = []; return;
            end

            payload_len = double(frame(3));
            if payload_len ~= 18
                result = []; return;
            end

            % CRC 校验
            if ~protocol.CRC16.verify(frame, 18)
                result = []; return;
            end

            % 序号
            seq = double(frame(4)) + bitshift(double(bitand(frame(5), 127)), 8);

            % 加速度 (3 x int16, bytes 6:11)
            accel_raw = typecast(frame(7:12), 'int16');
            % 陀螺仪 (3 x int16, bytes 12:17)
            gyro_raw = typecast(frame(13:18), 'int16');

            result = struct('type', 'raw_6axis', 'seq', seq, ...
                'accel_raw', double(accel_raw), ...
                'gyro_raw', double(gyro_raw));
        end

        function [ax_mg, ay_mg, az_mg] = accelToMg(raw)
            % accelToMg  加速度原始值 → mg
            mg = double(raw) / protocol.FrameParser.ACCEL_SCALE * 1000.0;
            ax_mg = mg(1); ay_mg = mg(2); az_mg = mg(3);
        end

        function dps = gyroToDps(raw)
            % gyroToDps  陀螺原始值 → °/s
            dps = double(raw) / protocol.FrameParser.GYRO_SCALE;
        end
    end
end
