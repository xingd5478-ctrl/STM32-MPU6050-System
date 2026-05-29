classdef Config
    % Config  系统配置常量
    %
    % 使用: Config.DEFAULT_BAUD, Config.CHANNELS_ALL 等

    properties (Constant)
        % ====== 串口配置 ======
        DEFAULT_BAUD = 460800
        DEFAULT_TIMEOUT = 0.005

        % ====== 协议常量 ======
        FRAME_QUAT_ACCEL = hex2dec('AA55')
        FRAME_RAW_6AXIS  = hex2dec('AADD')
        FRAME_SIZE       = 30
        FRAME_RAW_SIZE   = 20

        % ====== 数据转换 ======
        ACCEL_SCALE  = 16384.0   % ±2g 量程 LSB/g
        ACCEL_TO_MG  = 1000.0 / 16384.0  % raw → mg
        GYRO_SCALE   = 131.0     % ±250dps 量程 LSB/(°/s)

        % ====== 通道名称 ======
        CHANNELS_ACCEL = {'AX', 'AY', 'AZ'}
        CHANNELS_ANGLE = {'Pitch', 'Roll', 'Yaw'}
        CHANNELS_GYRO  = {'GX', 'GY', 'GZ'}

        % ====== 显示参数 ======
        DEFAULT_BUFFER_SIZE = 6000   % 60s × 100fps
        UPDATE_INTERVAL_MS  = 33     % ~30 FPS
        SPECTRUM_INTERVAL_MS = 300   % 0.3s
        N_FFT  = 512
        SAMPLE_RATE = 100.0  % Hz

        % ====== 滤波类型 ======
        FILTER_TYPES = {
            '关闭'
            '移动平均'
            '巴特沃斯低通'
            '中值滤波'
            '指数加权平均'
            '互补滤波'
            '卡尔曼滤波'
            '自适应卡尔曼'
        }

        % ====== 显示颜色 ======
        COLOR_ACCEL = {[1 0.2 0.2], [0.2 0.7 0.2], [0.2 0.5 1]}  % R, G, B
        COLOR_ANGLE = {[1 0.4 0.2], [0.2 1 0.2], [0.2 0.5 1]}    % orange, green, blue
        COLOR_GYRO  = {[1 0.2 1], [1 0.7 0], [0 0.8 0.8]}        % magenta, orange, cyan
    end

    methods (Static)
        function names = getChannelNames()
            names = [Config.CHANNELS_ACCEL, Config.CHANNELS_ANGLE, Config.CHANNELS_GYRO];
        end

        function n = getNChannels()
            n = length(Config.getChannelNames());
        end
    end
end
