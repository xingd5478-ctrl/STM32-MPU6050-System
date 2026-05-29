%% 
classdef app3_exported < matlab.apps.AppBase

    % Properties that correspond to app components
    properties (Access = public)
        UIFigure               matlab.ui.Figure
        dataRecording          matlab.ui.container.Menu
        startRecording         matlab.ui.container.Menu
        stopRecording          matlab.ui.container.Menu
        exportToMAT            matlab.ui.container.Menu
        exportToCSV            matlab.ui.container.Menu
        exportToHDF5           matlab.ui.container.Menu
        openRecordingSettings  matlab.ui.container.Menu
        showDataRecordHelp     matlab.ui.container.Menu
        Menu                   matlab.ui.container.Menu
        Menu_3                 matlab.ui.container.Menu
        Menu_4                 matlab.ui.container.Menu
        Menu_5                 matlab.ui.container.Menu
        Menu_6                 matlab.ui.container.Menu
        Menu_7                 matlab.ui.container.Menu
        Menu_8                 matlab.ui.container.Menu
        Menu_9                 matlab.ui.container.Menu
        Menu_9a                matlab.ui.container.Menu
        Menu_9b                matlab.ui.container.Menu
        Menu_9c                matlab.ui.container.Menu
        Menu_9d                matlab.ui.container.Menu
        Menu_10                matlab.ui.container.Menu
        Menu_11                matlab.ui.container.Menu
        Menu_12                matlab.ui.container.Menu
        Menu_3D                matlab.ui.container.Menu
        ResetAttitudeButton    matlab.ui.control.Button
        CalibrateButton        matlab.ui.control.Button
        FilterTypeDropDown_3   matlab.ui.control.DropDown
        Label_13               matlab.ui.control.Label
        FilterTypeDropDown_2   matlab.ui.control.DropDown
        Label_12               matlab.ui.control.Label
        HzEditField            matlab.ui.control.NumericEditField
        HzEditFieldLabel       matlab.ui.control.Label
        FilterStrengthsSlider  matlab.ui.control.Slider
        HzLabel                matlab.ui.control.Label
        FilterTypeDropDown     matlab.ui.control.DropDown
        Label_10               matlab.ui.control.Label
        SerialParity           matlab.ui.control.DropDown
        DropDown_4Label        matlab.ui.control.Label
        SerialPortNums         matlab.ui.control.DropDown
        Label_7                matlab.ui.control.Label
        SerialStopBit          matlab.ui.control.DropDown
        DropDown_3Label        matlab.ui.control.Label
        SerialDataWidth        matlab.ui.control.DropDown
        Label_6                matlab.ui.control.Label
        SerialBaud             matlab.ui.control.DropDown
        DropDown_2Label        matlab.ui.control.Label
        SerialState            matlab.ui.control.Lamp
        Label_5                matlab.ui.control.Label
        SerialSwitch           matlab.ui.control.Switch
        Label_4                matlab.ui.control.Label
        Label_11               matlab.ui.control.Label
        Button                 matlab.ui.control.Button
        Label_9                matlab.ui.control.Label
        Label_8                matlab.ui.control.Label
        Label_Project          matlab.ui.control.Label
        UIAxes                 matlab.ui.control.UIAxes
        UIAxes_yaw             matlab.ui.control.UIAxes
        UIAxes_roll            matlab.ui.control.UIAxes
        UIAxes_pitch           matlab.ui.control.UIAxes
        UIAxes_accz            matlab.ui.control.UIAxes
        UIAxes_accy            matlab.ui.control.UIAxes
        UIAxes_accx            matlab.ui.control.UIAxes
    end

    
    properties (Access = private)
        accel_offset_x = 0          % X轴加速度偏移 (mg)
        accel_offset_y = 0          % Y轴加速度偏移 (mg)
        accel_offset_z = 0          % Z轴加速度偏移 (mg)
        calibration_samples = 100   % 校准采集点数 (100Hz下1秒完成)
        accBuffer = zeros(3, 50)    % 加速度缓冲区（用于静止检测, 100Hz下0.5s窗口）
        accBufferIdx = 1
        
        pitch_zero = 0      % 俯仰角归零基准
        roll_zero  = 0      % 横滚角归零基准
        yaw_zero   = 0      % 航向角归零基准
        
        timer3D          % 定时器对象，用于更新3D姿态
        fig3D           % 3D图形窗口句柄
        patch3D         % 立方体图形对象
        originalVertices3D % 原始顶点坐标
        spectrumDataCount   double = 0
        
        % --- 原有属性 ---
        performanceTimer
        SerialObject
        test_counter = 0
        num = 400

        accx, accy, accz, pitch, roll, yaw
        accx_filtered, accy_filtered, accz_filtered, pitch_filtered, roll_filtered, yaw_filtered
        accx_raw, accy_raw, accz_raw     % 原始加速度值（未校准）
        
        plot_handle_accx, plot_handle_accy, plot_handle_accz
        plot_handle_pitch, plot_handle_roll, plot_handle_yaw
        plot_handle_accx_raw, plot_handle_accy_raw, plot_handle_accz_raw
        plot_handle_pitch_raw, plot_handle_roll_raw, plot_handle_yaw_raw

        gyr_x, gyr_y, gyr_z

        isRecording            logical    = false
        recordStartTime        datetime
        recordedData           struct
        recordCounter          double     = 0
        maxRecordPoints        double     = 10000
        recordFilePrefix       char       = 'MPU6050_'
        recordSettings         struct
        dataCache              struct
        cacheIndex             double     = 0
        cacheSize              double     = 1000
        lastDataTime           datetime
        dataRate               double     = 0

        filterStateAccX, filterStateAccY, filterStateAccZ
        filterStatePitch, filterStateRoll, filterStateYaw
        filterType = '关闭'
        filterStrength = 10
        sampleRate = 100
        lastSampleTime = datetime('now')
        sampleCount = 0

        filterStateKFAdaptive_pitch, filterStateKFAdaptive_roll, filterStateKFAdaptive_yaw
        filterEngine        % 插件式滤波引擎对象

        % --- 新增属性（来自 app.m）---
        warningShown        logical = false
        spectrogramFigHandle
        preprocessOptions   struct
        modalResult         struct = struct('freqs', [], 'shapes', {{}}, 'damping', {{}}, 'fdd', [], 'fs', 0)
        brushHandle
        selectedIndices
        fullData            struct
        displayMode         char = 'recent'
        isPlayback          logical = false
        playbackData        struct
        playbackIndex       double = 1
        recordStopTimer
        peakText
        spectrumBuffer
        spectrumBufferIdx
        spectrumChannel
        lastSpectrumUpdate
        spectrumPlotHandle
        lastAnalyzedSegment
        triggerStopFlag     logical = false
        dataBuffer          % 数据缓冲区对象
        plotTimer           % 绘图定时器
        startTime           % 记录起始时间（用于时间戳）

        % --- 新增：上位机融合流水线 (移植自 Python fusion.py) ---
        madgwick            % MadgwickAHRS 对象
        gyroCalibrator      % GyroCalibrator 对象
        gyroCalibrated      logical = false   % 陀螺校准完成
        frameCount          double = 0        % 已处理帧数
        calibrationDone     logical = false   % 全部校准完成
    end
    
    methods (Static, Access = private)
        function crc = crc16(data)
            crc = uint16(hex2dec('FFFF'));
            poly = uint16(hex2dec('1021'));
            for i = 1:length(data)
                crc = bitxor(crc, bitshift(uint16(data(i)), 8));
                for j = 1:8
                    if bitand(crc, 0x8000)
                        crc = bitxor(bitshift(crc, 1), poly);
                    else
                        crc = bitshift(crc, 1);
                    end
                end
            end
        end
    end
    % ========== 私有方法：核心功能实现 ==========
    methods (Access = private)
        function updateSampleRate(app)
            currentTime = datetime('now');
            if isempty(app.lastSampleTime)
                app.lastSampleTime = currentTime;
                app.sampleCount = 0;
                return;
            end
            app.sampleCount = app.sampleCount + 1;
            if app.sampleCount >= 10
                timeDiff = seconds(currentTime - app.lastSampleTime);
                if timeDiff > 0
                    app.sampleRate = app.sampleCount / timeDiff;
                    app.sampleCount = 0;
                    app.lastSampleTime = currentTime;
                    fprintf('估计采样率: %.1f Hz\n', app.sampleRate);
                end
            end
        end

        function filteredValue = applyFilter(app, flag, rawValue)
            if strcmp(app.filterType, '关闭')
                filteredValue = rawValue;
                return;
            end
            try
                switch flag
                    case 'X', state = app.filterStateAccX;
                    case 'Y', state = app.filterStateAccY;
                    case 'Z', state = app.filterStateAccZ;
                    case 'p', state = app.filterStatePitch;
                    case 'r', state = app.filterStateRoll;
                    case 'y', state = app.filterStateYaw;
                    otherwise, filteredValue = rawValue; return;
                end
                switch app.filterType
                    case '移动平均滤波'
                        windowSize = round(app.filterStrength);
                        if windowSize < 2, windowSize = 2; end
                        if isempty(fieldnames(state))
                            state.buffer = rawValue * ones(1, windowSize);
                            state.sum = rawValue * windowSize;
                        end
                        state.sum = state.sum - state.buffer(1) + rawValue;
                        state.buffer = [state.buffer(2:end), rawValue];
                        filteredValue = state.sum / windowSize;
                    case '巴特沃斯低通滤波'
                        cutoffFreq = app.filterStrength;
                        if isempty(fieldnames(state))
                            Fs = max(app.sampleRate, 1);
                            Wn = cutoffFreq / (Fs/2);
                            [state.b, state.a] = butter(2, Wn, 'low');
                            state.x = zeros(1,3);
                            state.y = zeros(1,3);
                        end
                        state.x = [rawValue, state.x(1:2)];
                        filteredValue = state.b(1)*state.x(1) + state.b(2)*state.x(2) + state.b(3)*state.x(3) ...
                            - state.a(2)*state.y(1) - state.a(3)*state.y(2);
                        state.y = [filteredValue, state.y(1:2)];
                    case '中值滤波'
                        windowSize = round(app.filterStrength);
                        if windowSize < 3, windowSize = 3; elseif windowSize > 21, windowSize = 21; end
                        if isempty(fieldnames(state)), state.buffer = rawValue * ones(1, windowSize); end
                        state.buffer = [state.buffer(2:end), rawValue];
                        if windowSize <= 7
                            sortedBuffer = sort(state.buffer);
                            filteredValue = sortedBuffer(ceil(windowSize/2));
                        else
                            filteredValue = median(state.buffer);
                        end
                    case '指数加权移动平均'
                        alpha = app.filterStrength / 100;
                        alpha = max(0.01, min(0.99, alpha));
                        if isempty(fieldnames(state)), state.previous = rawValue; end
                        filteredValue = alpha * rawValue + (1-alpha) * state.previous;
                        state.previous = filteredValue;
                    case '互补滤波'
                        alpha = app.filterStrength / 100;
                        alpha = max(0.01, min(0.99, alpha));
                        if isempty(fieldnames(state))
                            state.angle = rawValue;
                            state.previousValue = rawValue;
                            state.previousTime = tic;
                        end
                        dt = toc(state.previousTime);
                        state.previousTime = tic;
                        gyroRate = (rawValue - state.previousValue) / max(dt, 0.001);
                        filteredValue = alpha * rawValue + (1-alpha) * (state.angle + gyroRate * dt);
                        state.angle = filteredValue;
                        state.previousValue = rawValue;
                    case '自适应卡尔曼滤波'
                        dt = 1 / app.sampleRate;
                        switch flag
                            case 'p'
                                state = app.filterStateKFAdaptive_pitch;
                                state.scale_max = app.filterStrength;
                                [filteredValue, newState] = adaptive_kalman_filter(rawValue, dt, state, app.accBuffer);
                                app.filterStateKFAdaptive_pitch = newState;
                            case 'r'
                                state = app.filterStateKFAdaptive_roll;
                                state.scale_max = app.filterStrength;
                                [filteredValue, newState] = adaptive_kalman_filter(rawValue, dt, state, app.accBuffer);
                                app.filterStateKFAdaptive_roll = newState;
                            case 'y'
                                state = app.filterStateKFAdaptive_yaw;
                                state.scale_max = app.filterStrength;
                                [filteredValue, newState] = adaptive_kalman_filter(rawValue, dt, state, app.accBuffer);
                                app.filterStateKFAdaptive_yaw = newState;
                            otherwise, filteredValue = rawValue;
                        end
                    otherwise, filteredValue = rawValue;
                end
                switch flag
                    case 'X', app.filterStateAccX = state;
                    case 'Y', app.filterStateAccY = state;
                    case 'Z', app.filterStateAccZ = state;
                    case 'p', app.filterStatePitch = state;
                    case 'r', app.filterStateRoll = state;
                    case 'y', app.filterStateYaw = state;
                end
            catch
                filteredValue = rawValue;
            end
        end
        function initializeCharts(app)
            fprintf('正在初始化图表系统...\n');
            app.num = 3000;  % 100Hz下30秒数据显示

            % 确保所有数据数组为 double 类型
            app.accx = double(zeros(1, app.num));
            app.accy = double(zeros(1, app.num));
            app.accz = double(zeros(1, app.num));
            app.pitch = double(zeros(1, app.num));
            app.roll = double(zeros(1, app.num));
            app.yaw = double(zeros(1, app.num));
            app.accx_raw = double(zeros(1, app.num));
            app.accy_raw = double(zeros(1, app.num));
            app.accz_raw = double(zeros(1, app.num));
            app.accx_filtered = double(zeros(1, app.num));
            app.accy_filtered = double(zeros(1, app.num));
            app.accz_filtered = double(zeros(1, app.num));
            app.pitch_filtered = double(zeros(1, app.num));
            app.roll_filtered = double(zeros(1, app.num));
            app.yaw_filtered = double(zeros(1, app.num));

            % 创建各坐标轴上的线条对象
            createLineObject(app, app.UIAxes_accx, 'X轴加速度 (mg)', [-2500 2500], 'r');
            createLineObject(app, app.UIAxes_accy, 'Y轴加速度 (mg)', [-2500 2500], 'g');
            createLineObject(app, app.UIAxes_accz, 'Z轴加速度 (mg)', [-3500 1500], 'b');
            createLineObject(app, app.UIAxes_pitch, '俯仰角 Pitch (°)', [-360 360], 'm');
            createLineObject(app, app.UIAxes_roll, '横滚角 Roll (°)', [-360 360], 'c');
            createLineObject(app, app.UIAxes_yaw, '航向角 Yaw (°)', [-360 360], 'y');

            fprintf('图表系统初始化完成\n');



            function createLineObject(app, ax, titleText, ylimRange, color)
                cla(ax);
                title(ax, titleText);
                xlabel(ax, '时间（s）', 'FontSize', 10, 'FontWeight', 'bold');
                switch titleText
                    case {'X轴加速度 (mg)','Y轴加速度 (mg)','Z轴加速度 (mg)'}
                        ylabel(ax, 'mm/s²', 'FontSize', 10, 'FontWeight', 'bold');
                    case {'俯仰角 Pitch (°)','横滚角 Roll (°)','航向角 Yaw (°)'}
                        ylabel(ax, '角度 (°)', 'FontSize', 10, 'FontWeight', 'bold');
                end
                grid(ax, 'on');
                xlim(ax, [1 app.num]);
                ylim(ax, ylimRange);
                ax.XLimMode = 'manual';
                ax.YLimMode = 'manual';
                ax.XGrid = 'on';
                ax.YGrid = 'on';
                ax.XMinorGrid = 'off';
                ax.YMinorGrid = 'off';

                x_data = 1:app.num;
                y_data = zeros(1, app.num);
                switch titleText
                    case 'X轴加速度 (mg)'
                        app.plot_handle_accx = line(ax, x_data, y_data, 'Color', color, 'LineWidth', 1.5, 'LineStyle', '-');
                        app.plot_handle_accx_raw = line(ax, x_data, y_data, 'Color', [0.3 0.3 0.3], 'LineWidth', 1.5, 'LineStyle', ':', 'Visible', 'off');
                    case 'Y轴加速度 (mg)'
                        app.plot_handle_accy = line(ax, x_data, y_data, 'Color', color, 'LineWidth', 1.5, 'LineStyle', '-');
                        app.plot_handle_accy_raw = line(ax, x_data, y_data, 'Color', [0.3 0.3 0.3], 'LineWidth', 1.5, 'LineStyle', ':', 'Visible', 'off');
                    case 'Z轴加速度 (mg)'
                        app.plot_handle_accz = line(ax, x_data, y_data, 'Color', color, 'LineWidth', 1.5, 'LineStyle', '-');
                        app.plot_handle_accz_raw = line(ax, x_data, y_data, 'Color', [0.3 0.3 0.3], 'LineWidth', 1.5, 'LineStyle', ':', 'Visible', 'off');
                    case '俯仰角 Pitch (°)'
                        app.plot_handle_pitch = line(ax, x_data, y_data, 'Color', color, 'LineWidth', 1.5, 'LineStyle', '-');
                        app.plot_handle_pitch_raw = line(ax, x_data, y_data, 'Color', [0.3 0.3 0.3], 'LineWidth', 1.5, 'LineStyle', ':', 'Visible', 'off');
                    case '横滚角 Roll (°)'
                        app.plot_handle_roll = line(ax, x_data, y_data, 'Color', color, 'LineWidth', 1.5, 'LineStyle', '-');
                        app.plot_handle_roll_raw = line(ax, x_data, y_data, 'Color', [0.3 0.3 0.3], 'LineWidth', 1.5, 'LineStyle', ':', 'Visible', 'off');
                    case '航向角 Yaw (°)'
                        app.plot_handle_yaw = line(ax, x_data, y_data, 'Color', color, 'LineWidth', 1.5, 'LineStyle', '-');
                        app.plot_handle_yaw_raw = line(ax, x_data, y_data, 'Color', [0.3 0.3 0.3], 'LineWidth', 1.5, 'LineStyle', ':', 'Visible', 'off');
                end
                ax.NextPlot = 'replacechildren';
            end
        end

        function serial_refresh(app)
            value = app.SerialSwitch.Value;
            if strcmp(value, '打开')
                try
                    com_list = serialportlist("all");
                    if isempty(com_list)
                        error('没有检测到可用串口！请连接设备。');
                    end
                    app.SerialPortNums.Items = com_list;
                    selected_port = app.SerialPortNums.Value;
                    if ~ismember(selected_port, com_list)
                        selected_port = com_list{1};
                        app.SerialPortNums.Value = selected_port;
                        fprintf('自动选择串口: %s\n', selected_port);
                    end
                    available_list = serialportlist("available");
                    if ~ismember(selected_port, available_list)
                        fprintf('警告: 串口 %s 可能被其他程序占用\n', selected_port);
                        answer = questdlg(sprintf('串口 %s 可能被其他程序占用，是否继续？', selected_port), ...
                            '串口警告', '继续', '取消', '取消');
                        if strcmp(answer, '取消')
                            error('用户取消操作');
                        end
                    end
                    if ~isempty(app.SerialObject) && isvalid(app.SerialObject)
                        delete(app.SerialObject);
                        pause(0.2);
                    end
                    baud_rate = str2double(app.SerialBaud.Value);
                    if isnan(baud_rate) || baud_rate <= 0
                        baud_rate = 9600;
                        fprintf('使用默认波特率: 9600\n');
                    end
                    app.SerialObject = serialport(selected_port, baud_rate, ...
                        'DataBits', str2double(app.SerialDataWidth.Value), ...
                        'StopBits', str2double(app.SerialStopBit.Value), ...
                        'Parity', char(app.SerialParity.Value));
                    configureTerminator(app.SerialObject, "CR/LF");
                    app.SerialObject.Timeout = 5;
                    flush(app.SerialObject);
                    configureCallback(app.SerialObject, "byte", 30, @(src,event) app.readSerialData(src,event));  % 100Hz: 触发≈100次/秒
                    app.SerialState.Color = [0 1 0];
                    app.test_counter = 0;

                    % 初始化上位机融合流水线
                    app.madgwick = MadgwickAHRS();
                    app.gyroCalibrator = GyroCalibrator(100);
                    app.gyroCalibrated = false;
                    app.calibrationDone = false;
                    app.frameCount = 0;
                    if isempty(app.startTime)
                        app.startTime = datetime('now');
                    end
                    msg = sprintf(['串口连接成功！\n\n串口: %s\n波特率: %d\n状态: 已连接'], selected_port, baud_rate);
                    uialert(app.UIFigure, msg, '连接成功', 'Icon', 'success');
                    fprintf('✓ 串口 %s 已成功打开，等待数据...\n', selected_port);
                    pause(1.5);
                    
                catch ME
                    app.SerialState.Color = [0.5 0.5 0.5];
                    app.SerialSwitch.Value = '关闭';
                    fprintf('❌ 串口打开失败: %s\n', ME.message);
                    errordlg(ME.message, '串口连接失败');
                end
            elseif strcmp(value, '关闭')
                % >>> 新增：先停止绘图定时器，防止它访问即将删除的串口 <<<
                if ~isempty(app.plotTimer) && isvalid(app.plotTimer)
                    stop(app.plotTimer);
                    delete(app.plotTimer);
                    app.plotTimer = [];
                end
                try
                    if ~isempty(app.SerialObject) && isvalid(app.SerialObject)
                        configureCallback(app.SerialObject, "off");
                        if app.SerialObject.NumBytesAvailable > 0
                            try
                                leftover = read(app.SerialObject, app.SerialObject.NumBytesAvailable, 'char');
                                fprintf('清理缓冲区数据: %d bytes\n', length(leftover));
                            catch, end
                        end
                        delete(app.SerialObject);
                        fprintf('✓ 串口已关闭\n');
                    end
                    app.SerialState.Color = [0.5 0.5 0.5];
                catch ME
                    fprintf('串口关闭时出错: %s\n', ME.message);
                    app.SerialState.Color = [0.5 0.5 0.5];
                end
            end
            drawnow;
        end
        % ========== 数据记录核心方法 ==========
        function initializeDataRecord(app)
            fprintf('正在创建数据记录结构...\n');
            try
                if app.maxRecordPoints <= 0 || ~isnumeric(app.maxRecordPoints)
                    app.maxRecordPoints = 10000;
                elseif app.maxRecordPoints > 1000000
                    app.maxRecordPoints = 1000000;
                end
                if app.cacheSize <= 0 || ~isnumeric(app.cacheSize)
                    app.cacheSize = 2000;  % 适配100Hz
                elseif app.cacheSize > app.maxRecordPoints
                    app.cacheSize = min(2000, app.maxRecordPoints);
                elseif app.cacheSize > 50000
                    app.cacheSize = 50000;   % 100Hz下支持大缓存
                end
                if isempty(app.recordFilePrefix) || ~ischar(app.recordFilePrefix)
                    app.recordFilePrefix = 'MPU6050_';
                end
                if ~isstruct(app.recordSettings) || isempty(fieldnames(app.recordSettings))
                    app.recordSettings = struct('autoSaveInterval', 0, 'targetSampleRate', 25, ...
                        'lastSaveTime', datetime('now'), 'lastModified', datetime('now'), ...
                        'version', '1.0', 'description', 'MPU6050数据记录设置', ...
                        'filterSettings', struct('filterType', app.filterType, 'filterStrength', app.filterStrength));
                end
                app.recordedData = struct();
                app.dataCache = struct();
                app.cacheIndex = 0;
                app.recordCounter = 0;
                dataFields = {
                    'Time', 'double'; 'DataType', 'cell'; 'Value', 'double';
                    'AccX', 'double'; 'AccY', 'double'; 'AccZ', 'double';
                    'AccX_Filtered', 'double'; 'AccY_Filtered', 'double'; 'AccZ_Filtered', 'double';
                    'Pitch', 'double'; 'Roll', 'double'; 'Yaw', 'double';
                    'Pitch_Filtered', 'double'; 'Roll_Filtered', 'double'; 'Yaw_Filtered', 'double';
                    'GyroX', 'double'; 'GyroY', 'double'; 'GyroZ', 'double';
                    'GyroX_Filtered', 'double'; 'GyroY_Filtered', 'double'; 'GyroZ_Filtered', 'double'};
                for i = 1:size(dataFields,1)
                    fieldName = dataFields{i,1};
                    fieldType = dataFields{i,2};
                    if strcmp(fieldType, 'double')
                        app.recordedData.(fieldName) = zeros(app.maxRecordPoints, 1);
                        app.dataCache.(fieldName) = zeros(app.cacheSize, 1);
                    else
                        app.recordedData.(fieldName) = cell(app.maxRecordPoints, 1);
                        app.dataCache.(fieldName) = cell(app.cacheSize, 1);
                    end
                end
                app.recordedData.metadata = struct(...
                    'version', '3.1', ...
                    'creationTime', datetime('now'), ...
                    'sensorType', 'MPU6050', ...
                    'dataFormat', '二进制帧 (0xAA 0x55 + 16字节数据 + CRC)', ...
                    'sampleRate_Hz', app.sampleRate, ...
                    'filterType', app.filterType, ...
                    'filterStrength', app.filterStrength, ...
                    'serialSettings', struct(...
                    'port', app.SerialPortNums.Value, ...
                    'baud', app.SerialBaud.Value, ...
                    'dataBits', app.SerialDataWidth.Value, ...
                    'stopBits', app.SerialStopBit.Value, ...
                    'parity', app.SerialParity.Value), ...
                    'notes', '', ...   % 可留空，方便实验后手动填写
                    'software', 'MPU6050_DataLogger_v3.1');
                fprintf('✓ 数据记录结构创建成功\n');
            catch ME
                fprintf('❌ 数据记录结构创建失败: %s\n', ME.message);
            end
        end
        
        function autoSaveBackup(app)
            if app.recordCounter == 0, return; end
            try
                if app.cacheIndex > 0, app.flushDataCache(); end
                backupData = struct();
                backupData.MPU6050_Backup = app.recordedData;
                backupData.BackupInfo = struct('BackupTime', datetime('now'), 'DataPoints', app.recordCounter, ...
                    'OriginalStartTime', app.recordStartTime, 'IsAutoSave', true);
                timestamp = datestr(datetime('now'), 'yyyy-mm-dd_HH-MM-SS');
                backupFilename = sprintf('%sBackup_%s.mat', app.recordFilePrefix, timestamp);
                backupDir = fullfile(pwd, 'backups');
                if ~exist(backupDir, 'dir'), mkdir(backupDir); end
                backupPath = fullfile(backupDir, backupFilename);
                save(backupPath, 'backupData', '-v7.3');
                app.recordSettings.lastSaveTime = datetime('now');
                fprintf('✓ 自动备份已保存: %s\n', backupFilename);
            catch ME
                fprintf('自动备份失败: %s\n', ME.message);
            end
        end

        function flushDataCache(app)
            if app.cacheIndex == 0, return; end
            try
                startIdx = app.recordCounter - app.cacheIndex + 1;
                endIdx = app.recordCounter;
                fieldNames = fieldnames(app.dataCache);
                for i = 1:length(fieldNames)
                    fieldName = fieldNames{i};
                    if iscell(app.dataCache.(fieldName))
                        for j = 1:app.cacheIndex
                            app.recordedData.(fieldName){startIdx + j - 1} = app.dataCache.(fieldName){j};
                        end
                    else
                        app.recordedData.(fieldName)(startIdx:endIdx) = app.dataCache.(fieldName)(1:app.cacheIndex);
                    end
                end
                app.cacheIndex = 0;
                for i = 1:length(fieldNames)
                    fieldName = fieldNames{i};
                    if isnumeric(app.dataCache.(fieldName))
                        app.dataCache.(fieldName) = zeros(app.cacheSize, 1);
                    else
                        app.dataCache.(fieldName) = cell(app.cacheSize, 1);
                    end
                end
                fprintf('缓存已刷新到主存储，当前记录点数: %d\n', app.recordCounter);
            catch ME
                fprintf('缓存刷新失败: %s\n', ME.message);
            end
        end
        function updateRecordDisplay(app)
            persistent lastUpdateTime
            if isempty(lastUpdateTime), lastUpdateTime = datetime('now'); end
            if seconds(datetime('now') - lastUpdateTime) < 1, return; end
            lastUpdateTime = datetime('now');
            fprintf('已记录 %d 点数据\n', app.recordCounter);
        end
        function dataSize = getRecordedDataSize(app)
            dataSize = 0;
            if app.recordCounter > 0
                bytesPerPoint = 8 * 10;
                dataSize = app.recordCounter * bytesPerPoint / 1024;
            end
        end

        function fileSize = getFileSize(~, filepath)
            fileInfo = dir(filepath);
            if ~isempty(fileInfo)
                fileSize = fileInfo.bytes / 1024;
            else
                fileSize = 0;
            end
        end

       function recordDataPoint(app, flag, value)
            if ~app.isRecording, return; end
            if app.recordCounter >= app.maxRecordPoints
                fprintf('已达到最大记录点数 %d，停止记录\n', app.maxRecordPoints);
                app.isRecording = false;
                app.startRecording.Enable = 'on';
                app.stopRecording.Enable = 'off';
                app.flushDataCache();
                uialert(app.UIFigure, sprintf('已达到最大记录点数 %d，已自动停止记录', app.maxRecordPoints), '记录已满', 'Icon', 'warning');
                return;
            end
            if isempty(flag) || ~ischar(flag) || length(flag) ~= 1 || isnan(value) || ~isnumeric(value)
                return;
            end
            try
                filteredValue = app.applyFilter(flag, value);
            catch
                filteredValue = value;
            end
            currentTime = seconds(datetime('now') - app.recordStartTime);
            app.cacheIndex = app.cacheIndex + 1;
            try
                app.dataCache.Time(app.cacheIndex) = currentTime;
                app.dataCache.DataType{app.cacheIndex} = flag;
                app.dataCache.Value(app.cacheIndex) = value;
                switch flag
                    case 'X'
                        app.dataCache.AccX(app.cacheIndex) = value;
                        app.dataCache.AccX_Filtered(app.cacheIndex) = filteredValue;
                    case 'Y'
                        app.dataCache.AccY(app.cacheIndex) = value;
                        app.dataCache.AccY_Filtered(app.cacheIndex) = filteredValue;
                    case 'Z'
                        app.dataCache.AccZ(app.cacheIndex) = value;
                        app.dataCache.AccZ_Filtered(app.cacheIndex) = filteredValue;
                    case 'p'
                        app.dataCache.Pitch(app.cacheIndex) = value;
                        app.dataCache.Pitch_Filtered(app.cacheIndex) = filteredValue;
                    case 'r'
                        app.dataCache.Roll(app.cacheIndex) = value;
                        app.dataCache.Roll_Filtered(app.cacheIndex) = filteredValue;
                    case 'y'
                        app.dataCache.Yaw(app.cacheIndex) = value;
                        app.dataCache.Yaw_Filtered(app.cacheIndex) = filteredValue;
                end
                app.recordCounter = app.recordCounter + 1;
                if mod(app.recordCounter, 100) == 0
                    app.updateRecordDisplay();
                end
                if app.cacheIndex >= app.cacheSize
                    app.flushDataCache();
                    if app.recordSettings.autoSaveInterval > 0
                        currentTime = datetime('now');
                        lastSaveTime = app.recordSettings.lastSaveTime;
                        if seconds(currentTime - lastSaveTime) >= app.recordSettings.autoSaveInterval
                            app.autoSaveBackup();
                        end
                    end
                end
            catch ME
                fprintf('❌ 数据记录错误: %s\n', ME.message);
                if app.cacheIndex > 0
                    app.cacheIndex = app.cacheIndex - 1;
                end
                if contains(ME.message, '索引超出矩阵维度')
                    app.isRecording = false;
                    app.startRecording.Enable = 'on';
                    app.stopRecording.Enable = 'off';
                end
            end
        end
        function recordFullDataPoint(app, ax, ay, az, pitch, roll, yaw, gx, gy, gz)
            if nargin < 10, gx = 0; gy = 0; gz = 0; end
            if ~app.isRecording
                return;
            end
            if app.recordCounter >= app.maxRecordPoints
                fprintf('已达到最大记录点数 %d，停止记录\n', app.maxRecordPoints);
                app.isRecording = false;
                app.startRecording.Enable = 'on';
                app.stopRecording.Enable = 'off';
                app.flushDataCache();
                uialert(app.UIFigure, sprintf('已达到最大记录点数 %d，已自动停止记录', app.maxRecordPoints), '记录已满', 'Icon', 'warning');
                return;
            end
            currentTime = seconds(datetime('now') - app.recordStartTime);
            app.cacheIndex = app.cacheIndex + 1;
            try
                app.dataCache.Time(app.cacheIndex) = currentTime;
                app.dataCache.AccX(app.cacheIndex) = ax;
                app.dataCache.AccY(app.cacheIndex) = ay;
                app.dataCache.AccZ(app.cacheIndex) = az;
                app.dataCache.Pitch(app.cacheIndex) = pitch;
                app.dataCache.Roll(app.cacheIndex) = roll;
                app.dataCache.Yaw(app.cacheIndex) = yaw;
                % 如果需要滤波后的值，可以在调用时传入滤波后的值，或在这里计算
                app.dataCache.AccX_Filtered(app.cacheIndex) = ax;
                app.dataCache.AccY_Filtered(app.cacheIndex) = ay;
                app.dataCache.AccZ_Filtered(app.cacheIndex) = az;
                app.dataCache.Pitch_Filtered(app.cacheIndex) = pitch;
                app.dataCache.Roll_Filtered(app.cacheIndex) = roll;
                app.dataCache.Yaw_Filtered(app.cacheIndex) = yaw;

                % 陀螺数据
                app.dataCache.GyroX(app.cacheIndex) = gx;
                app.dataCache.GyroY(app.cacheIndex) = gy;
                app.dataCache.GyroZ(app.cacheIndex) = gz;
                app.dataCache.GyroX_Filtered(app.cacheIndex) = gx;
                app.dataCache.GyroY_Filtered(app.cacheIndex) = gy;
                app.dataCache.GyroZ_Filtered(app.cacheIndex) = gz;

                app.recordCounter = app.recordCounter + 1;
                if mod(app.recordCounter, 100) == 0
                    app.updateRecordDisplay();
                end
                if app.cacheIndex >= app.cacheSize
                    app.flushDataCache();
                    if app.recordSettings.autoSaveInterval > 0
                        currentTime = datetime('now');
                        lastSaveTime = app.recordSettings.lastSaveTime;
                        if seconds(currentTime - lastSaveTime) >= app.recordSettings.autoSaveInterval
                            app.autoSaveBackup();
                        end
                    end
                end
            catch ME
                fprintf('❌ 数据记录错误: %s\n', ME.message);
                if app.cacheIndex > 0
                    app.cacheIndex = app.cacheIndex - 1;
                end
                if contains(ME.message, '索引超出矩阵维度')
                    app.isRecording = false;
                    app.startRecording.Enable = 'on';
                    app.stopRecording.Enable = 'off';
                end
            end
        end

        function readSerialData(app, src, ~)
            persistent buffer frame_count last_frame_time
            if isempty(buffer)
                buffer = [];
                frame_count = 0;
                last_frame_time = [];
            end
            try
                if src.NumBytesAvailable == 0
                    return;
                end
                data = read(src, src.NumBytesAvailable, 'uint8');
                buffer = [buffer; data(:)];

                while length(buffer) >= 2
                    % 检测帧类型
                    if buffer(1) == 0xAA && buffer(2) == 0x55
                        FRAME_LEN = 30;
                        PAYLOAD_LEN = 24;
                        CRC_LEN = 28;
                        is_raw = false;
                    elseif buffer(1) == 0xAA && buffer(2) == 0xDD
                        FRAME_LEN = 20;
                        PAYLOAD_LEN = 18;
                        CRC_LEN = 18;
                        is_raw = true;
                    else
                        % 非帧数据：丢弃
                        buffer(1) = [];
                        continue;
                    end

                    if length(buffer) < FRAME_LEN
                        break;
                    end

                    frameBytes = buffer(1:FRAME_LEN);
                    buffer = buffer(FRAME_LEN+1:end);

                    dataLen = frameBytes(3);
                    if dataLen ~= PAYLOAD_LEN
                        continue;
                    end

                    % CRC 校验
                    crc_calc = double(app.crc16(frameBytes(1:CRC_LEN)'));
                    crc_stored = double(typecast(uint8(frameBytes(CRC_LEN+1:CRC_LEN+2)), 'uint16'));
                    if crc_calc ~= crc_stored
                        continue;
                    end

                    % 回传 ACK
                    write(src, uint8(0xA5), 'uint8');

                    if is_raw
                        % ═══ 0xAADD: 原始6轴帧 ═══
                        % 解析加速度 (int16, 小端, bytes 6-11)
                        ax_raw = double(typecast(uint8(frameBytes(7:8)), 'int16'));
                        ay_raw = double(typecast(uint8(frameBytes(9:10)), 'int16'));
                        az_raw = double(typecast(uint8(frameBytes(11:12)), 'int16'));
                        % 解析陀螺 (int16, 小端, bytes 12-17)
                        gx_raw = double(typecast(uint8(frameBytes(13:14)), 'int16'));
                        gy_raw = double(typecast(uint8(frameBytes(15:16)), 'int16'));
                        gz_raw = double(typecast(uint8(frameBytes(17:18)), 'int16'));

                        accel_raw = [ax_raw, ay_raw, az_raw];
                        gyro_raw  = [gx_raw, gy_raw, gz_raw];

                        % ── 校准阶段 ──
                        if ~app.calibrationDone
                            gyro_calibrating = ~app.gyroCalibrator.push(gyro_raw);
                            if ~gyro_calibrating && ~app.gyroCalibrated
                                app.gyroCalibrated = true;
                                fprintf('[CALIB] 陀螺校准完成，开始姿态融合\n');
                            end
                            app.calibrationDone = app.gyroCalibrated;
                        end

                        % ── 应用校准 ──
                        if app.gyroCalibrated
                            gyro_cal = app.gyroCalibrator.apply(gyro_raw);
                        else
                            gyro_cal = double(gyro_raw);
                        end

                        % ── Madgwick 姿态融合 ──
                        if isempty(app.madgwick)
                            app.madgwick = MadgwickAHRS();
                        end
                        % DT: 帧间间隔, 根据实际时间计算
                        if frame_count == 0
                            dt = 0.01;    % 首帧用默认值
                        else
                            dt = seconds(datetime('now') - last_frame_time);
                            dt = max(0.001, min(0.1, dt));  % 限幅 1ms~100ms
                        end
                        last_frame_time = datetime('now');
                        app.madgwick.update(accel_raw, gyro_cal, dt);
                        [roll, pitch, yaw] = app.madgwick.getEuler();

                        % NaN 保护
                        if isnan(roll), roll = 0; end
                        if isnan(pitch), pitch = 0; end
                        if isnan(yaw), yaw = 0; end

                        % 加速度转换 mg
                        ax_mg = ax_raw / 16384.0 * 1000;
                        ay_mg = ay_raw / 16384.0 * 1000;
                        az_mg = az_raw / 16384.0 * 1000;

                        % 陀螺转换 dps (用于记录和显示)
                        gx_dps = gx_raw / 131.0;
                        gy_dps = gy_raw / 131.0;
                        gz_dps = gz_raw / 131.0;

                        gx_cal_dps = gyro_cal(1) / 131.0;  % 校准后的 dps
                        gy_cal_dps = gyro_cal(2) / 131.0;
                        gz_cal_dps = gyro_cal(3) / 131.0;

                    else
                        % ═══ 0xAA55: 四元数帧 (向后兼容) ═══
                        q0 = double(typecast(uint8(frameBytes(7:10)), 'single'));
                        q1 = double(typecast(uint8(frameBytes(11:14)), 'single'));
                        q2 = double(typecast(uint8(frameBytes(15:18)), 'single'));
                        q3 = double(typecast(uint8(frameBytes(19:22)), 'single'));

                        ax_raw = double(typecast(uint8(frameBytes(23:24)), 'int16'));
                        ay_raw = double(typecast(uint8(frameBytes(25:26)), 'int16'));
                        az_raw = double(typecast(uint8(frameBytes(27:28)), 'int16'));

                        sin_pitch = max(-1, min(1, 2.*(q0.*q2 - q3.*q1)));
                        roll  = atan2d(2.*(q0.*q1 + q2.*q3), 1 - 2.*(q1.*q1 + q2.*q2));
                        pitch = asind(sin_pitch);
                        yaw   = atan2d(2.*(q0.*q3 + q1.*q2), 1 - 2.*(q2.*q2 + q3.*q3));
                        if isnan(roll) || isnan(pitch) || isnan(yaw)
                            persistent nan_warn_count
                            if isempty(nan_warn_count), nan_warn_count = 0; end
                            nan_warn_count = nan_warn_count + 1;
                            if nan_warn_count <= 3
                                fprintf('[WARN] 角度计算出现 NaN (累计%d次), 已替换为0\n', nan_warn_count);
                            end
                            if isnan(roll),  roll = 0;  end
                            if isnan(pitch), pitch = 0; end
                            if isnan(yaw),   yaw = 0;   end
                        end
                        ax_mg = ax_raw / 16384.0 * 1000;
                        ay_mg = ay_raw / 16384.0 * 1000;
                        az_mg = az_raw / 16384.0 * 1000;

                        gx_dps = 0; gy_dps = 0; gz_dps = 0;
                        gx_cal_dps = 0; gy_cal_dps = 0; gz_cal_dps = 0;
                    end

                    % === 逐点滤波 ===
                    ax_filt = applyFilterWrapper(app, 'X', ax_mg);
                    ay_filt = applyFilterWrapper(app, 'Y', ay_mg);
                    az_filt = applyFilterWrapper(app, 'Z', az_mg);
                    pitch_filt = applyFilterWrapper(app, 'p', pitch);
                    roll_filt  = applyFilterWrapper(app, 'r', roll);
                    yaw_filt   = applyFilterWrapper(app, 'y', yaw);

                    % 存入缓冲区（含陀螺）
                    t = seconds(datetime('now') - app.startTime);
                    app.dataBuffer.push(ax_mg, ay_mg, az_mg, pitch, roll, yaw, ...
                                        ax_filt, ay_filt, az_filt, pitch_filt, roll_filt, yaw_filt, t, ...
                                        gx_cal_dps, gy_cal_dps, gz_cal_dps, ...
                                        gx_cal_dps, gy_cal_dps, gz_cal_dps);

                    frame_count = frame_count + 1;
                    app.frameCount = frame_count;
                    if mod(frame_count, 50) == 0
                        fprintf('[状态] 已接收 %d 帧 | Roll=%.1f  Pitch=%.1f  Yaw=%.1f | Acc=(%.0f,%.0f,%.0f)mg | Gyr=(%.2f,%.2f,%.2f)dps\n', ...
                            frame_count, roll, pitch, yaw, ax_mg, ay_mg, az_mg, gx_cal_dps, gy_cal_dps, gz_cal_dps);
                    end

                    % 记录功能
                    if app.isRecording
                        app.recordFullDataPoint(ax_mg, ay_mg, az_mg, pitch, roll, yaw, ...
                            gx_cal_dps, gy_cal_dps, gz_cal_dps);
                    end
                end
            catch ME
                fprintf('[错误] readSerialData: %s\n', ME.message);
            end
        end

        function filtVal = applyFilterWrapper(app, flag, rawVal)
            if strcmp(app.filterType, '关闭')
                filtVal = rawVal;
            else
                % 直接调用内部已有的 applyFilter 方法
                filtVal = app.applyFilter(flag, rawVal);
            end
        end
        function plotTimerCallback(app, ~, ~)
            try
                if isvalid(app) && isvalid(app.UIFigure)
                    app.updatePlots();
                end
            catch ME
                % 出错时只打印，不停止定时器
                fprintf('[DBG] 定时器回调错误: %s (行%d)\n', ME.message, ME.stack(1).line);
            end
        end

               function updatePlots(app)
    % 安全获取数据点数
    count = app.dataBuffer.getCount();
    if isempty(count) || ~isnumeric(count) || count <= 0
        return;
    end
    n = min(app.num, count);
    if n < 2  % 至少需要两个点才能画线和设置xlim
        return;
    end
    
    [data, ~] = app.dataBuffer.getRecentData(n);
    
    % 检查数据结构完整
    requiredFields = {'accX_raw','accY_raw','accZ_raw', ...
                      'pitch_raw','roll_raw','yaw_raw', ...
                      'accX_filt','accY_filt','accZ_filt', ...
                      'pitch_filt','roll_filt','yaw_filt'};
    for f = 1:numel(requiredFields)
        if ~isfield(data, requiredFields{f}) || isempty(data.(requiredFields{f}))
            return;
        end
    end
    
    % 提取数据并转为行向量
    app.accx = double(data.accX_raw(:)');
    app.accy = double(data.accY_raw(:)');
    app.accz = double(data.accZ_raw(:)');
    app.pitch = double(data.pitch_raw(:)');
    app.roll  = double(data.roll_raw(:)');
    app.yaw   = double(data.yaw_raw(:)');
    
    app.accx_filtered = double(data.accX_filt(:)');
    app.accy_filtered = double(data.accY_filt(:)');
    app.accz_filtered = double(data.accZ_filt(:)');
    app.pitch_filtered = double(data.pitch_filt(:)');
    app.roll_filtered  = double(data.roll_filt(:)');
    app.yaw_filtered   = double(data.yaw_filt(:)');
    
    xdata = 1:n;
    if length(xdata) < 2 || any(~isfinite(xdata)) || xdata(1) >= xdata(end)
        return;
    end
    
    % ---- 统一设置 xlim（所有 axes 共享相同范围） ----
    try
        set([app.UIAxes_accx, app.UIAxes_accy, app.UIAxes_accz, ...
             app.UIAxes_pitch, app.UIAxes_roll, app.UIAxes_yaw], ...
            'XLim', [xdata(1), xdata(end)]);
    catch ME
        % fprintf('设置xlim时出错: %s\n', ME.message);
    end
    
    % ---- 更新曲线 ----
    try
        set(app.plot_handle_accx, 'XData', xdata, 'YData', app.accx_filtered);
        set(app.plot_handle_accy, 'XData', xdata, 'YData', app.accy_filtered);
        set(app.plot_handle_accz, 'XData', xdata, 'YData', app.accz_filtered);
        set(app.plot_handle_pitch, 'XData', xdata, 'YData', app.pitch_filtered);
        set(app.plot_handle_roll,  'XData', xdata, 'YData', app.roll_filtered);
        set(app.plot_handle_yaw,   'XData', xdata, 'YData', app.yaw_filtered);
    catch ME
        fprintf('更新绘图数据时出错: %s\n', ME.message);
    end

    % ---- 自动 Y 轴缩放（加速度通道） ----
    try
        for ax = [app.UIAxes_accx, app.UIAxes_accy, app.UIAxes_accz]
            ydata = get(ax, 'Children');
            if ~isempty(ydata)
                yvals = ydata(1).YData;
                yvals = yvals(isfinite(yvals));
                if length(yvals) > 5
                    ymin = min(yvals); ymax = max(yvals);
                    yr = max(ymax - ymin, 10);
                    new_ylim = [ymin - yr*0.15, ymax + yr*0.15];
                    cur_ylim = get(ax, 'YLim');
                    if new_ylim(1) < cur_ylim(1) || new_ylim(2) > cur_ylim(2)
                        set(ax, 'YLim', new_ylim);
                    end
                end
            end
        end
    catch
    end

    % ---- 自动 Y 轴缩放（角度通道，适应当前数据范围） ----
    try
        angle_ylim_factor = 1.5;  % 留 50% 余量
        for ax = [app.UIAxes_pitch, app.UIAxes_roll, app.UIAxes_yaw]
            ydata = get(ax, 'Children');
            if ~isempty(ydata)
                yvals = ydata(1).YData;
                yvals = yvals(isfinite(yvals));
                if length(yvals) > 5
                    ymin = min(yvals);
                    ymax = max(yvals);
                    yrange = max(abs(ymax - ymin), 0.5);
                    ymid = (ymax + ymin) / 2;
                    new_ylim = ymid + [-1, 1] * yrange * angle_ylim_factor;
                    % 平滑过渡: 只在新范围 >= 当前范围 80% 时更新（防止抖动）
                    cur_ylim = get(ax, 'YLim');
                    if new_ylim(1) < cur_ylim(1) || new_ylim(2) > cur_ylim(2)
                        set(ax, 'YLim', new_ylim);
                    end
                end
            end
        end
    catch
        % 自动缩放失败不影响主流程
    end
    
    % 原始数据线（滤波对比）
    if ~strcmp(app.filterType, '关闭')
        try
            set(app.plot_handle_accx_raw, 'XData', xdata, 'YData', app.accx, 'Visible', 'on');
            set(app.plot_handle_accy_raw, 'XData', xdata, 'YData', app.accy, 'Visible', 'on');
            set(app.plot_handle_accz_raw, 'XData', xdata, 'YData', app.accz, 'Visible', 'on');
            set(app.plot_handle_pitch_raw,'XData', xdata, 'YData', app.pitch,'Visible', 'on');
            set(app.plot_handle_roll_raw, 'XData', xdata, 'YData', app.roll, 'Visible', 'on');
            set(app.plot_handle_yaw_raw,  'XData', xdata, 'YData', app.yaw,  'Visible', 'on');
        catch
        end
    else
        set(app.plot_handle_accx_raw, 'Visible', 'off');
        set(app.plot_handle_accy_raw, 'Visible', 'off');
        set(app.plot_handle_accz_raw, 'Visible', 'off');
        set(app.plot_handle_pitch_raw, 'Visible', 'off');
        set(app.plot_handle_roll_raw, 'Visible', 'off');
        set(app.plot_handle_yaw_raw, 'Visible', 'off');
    end
    
    % ===== 更新频谱缓冲区（最关键恢复部分）=====
    % 根据当前选择的通道，取最新一个滤波后的值
    switch app.spectrumChannel
        case 'X', sig = app.accx_filtered;
        case 'Y', sig = app.accy_filtered;
        case 'Z', sig = app.accz_filtered;
        case 'p', sig = app.pitch_filtered;
        case 'r', sig = app.roll_filtered;
        case 'y', sig = app.yaw_filtered;
        otherwise, sig = app.accx_filtered;
    end
    if ~isempty(sig) && numel(sig) >= 1
        newVal = sig(end);
        app.spectrumBuffer(app.spectrumBufferIdx) = newVal;
        app.spectrumBufferIdx = app.spectrumBufferIdx + 1;
        if app.spectrumBufferIdx > length(app.spectrumBuffer)
            app.spectrumBufferIdx = 1;
        end
        if app.spectrumDataCount < length(app.spectrumBuffer)
            app.spectrumDataCount = app.spectrumDataCount + 1;
        end
    end
    % =========================================
    
    drawnow limitrate;
    
    % 频谱定时更新（每0.3秒）
    if seconds(datetime('now') - app.lastSpectrumUpdate) > 0.3
        updateSpectrum(app);
        app.lastSpectrumUpdate = datetime('now');
    end
end        

        
            
        % ========== 新增私有方法（来自 app.m） ==========

        function setTriggerStopFlag(app)
            app.triggerStopFlag = true;
        end
        function show3DVisualization(app, ~)
            % 如果窗口已存在且有效，则将其前置并返回
            if ~isempty(app.fig3D) && ishandle(app.fig3D)
                figure(app.fig3D);
                return;
            end

            % 创建新窗口
            app.fig3D = figure('Name', '3D 姿态可视化', 'NumberTitle', 'off', ...
                'Position', [500 300 500 500], 'CloseRequestFcn', @(src,evt) close3DFigure(app, src));

            % 定义立方体顶点（边长0.8，中心在原点）
            v = [-0.4 -0.4 -0.4;
                0.4 -0.4 -0.4;
                0.4  0.4 -0.4;
                -0.4  0.4 -0.4;
                -0.4 -0.4  0.4;
                0.4 -0.4  0.4;
                0.4  0.4  0.4;
                -0.4  0.4  0.4];
            f = [1 2 3 4; 5 6 7 8; 1 2 6 5; 2 3 7 6; 3 4 8 7; 4 1 5 8];

            % 创建坐标轴
            ax = axes(app.fig3D);
            view(3);
            grid on;
            axis equal;
            xlabel('X');
            ylabel('Y');
            zlabel('Z');
            xlim([-0.8 0.8]);
            ylim([-0.8 0.8]);
            zlim([-0.8 0.8]);
            title('实时姿态 (滚转-俯仰-偏航)');

            % 创建立方体
            app.patch3D = patch(ax, 'Faces', f, 'Vertices', v, ...
                'FaceColor', 'blue', 'FaceAlpha', 0.6, 'EdgeColor', 'black', 'LineWidth', 1.5);
            app.originalVertices3D = v;

            % 可选：添加坐标系辅助线
            hold(ax, 'on');
            plot3(ax, [0 0.6], [0 0], [0 0], 'r', 'LineWidth', 2);  % X轴
            plot3(ax, [0 0], [0 0.6], [0 0], 'g', 'LineWidth', 2);  % Y轴
            plot3(ax, [0 0], [0 0], [0 0.6], 'b', 'LineWidth', 2);  % Z轴
            hold(ax, 'off');
            % 在函数末尾（创建立方体并添加辅助线之后）添加
            % 启动定时器
            % 停止并删除已有定时器（避免残留）
            if ~isempty(app.timer3D) && isvalid(app.timer3D)
                stop(app.timer3D);
                delete(app.timer3D);
                app.timer3D = [];
            end

            % 创建新定时器
            app.timer3D = timer('ExecutionMode', 'fixedRate', ...
                'Period', 0.1, ...
                'TimerFcn', @(src,evt) update3DTimerCallback(app));
            start(app.timer3D);
            fprintf('3D定时器已启动\n');
        end
        function update3DTimerCallback(app)
            % 如果3D窗口不存在，直接返回
            if isempty(app.fig3D) || ~ishandle(app.fig3D) || isempty(app.patch3D) || ~isvalid(app.patch3D)
                return;
            end

            % 获取最新滤波后角度（单位：度，缓冲区已存为度）
            pitch_deg = app.pitch_filtered(1);
            roll_deg  = app.roll_filtered(1);
            yaw_deg   = app.yaw_filtered(1);

            % 调试输出（可选）
            fprintf('3D角度: P=%.1f, R=%.1f, Y=%.1f\n', pitch_deg, roll_deg, yaw_deg);

            % 检查角度有效性（必须是有限数值）
            if any(~isfinite([pitch_deg, roll_deg, yaw_deg]))
                fprintf('警告：角度包含无效值，跳过本次更新\n');
                return;
            end

            % 转换为弧度
            yaw_rad   = yaw_deg   * pi / 180;
            pitch_rad = pitch_deg * pi / 180;
            roll_rad  = roll_deg  * pi / 180;

            % 旋转矩阵（ZYX顺序）
            Rx = [1 0 0; 0 cos(roll_rad) -sin(roll_rad); 0 sin(roll_rad) cos(roll_rad)];
            Ry = [cos(pitch_rad) 0 sin(pitch_rad); 0 1 0; -sin(pitch_rad) 0 cos(pitch_rad)];
            Rz = [cos(yaw_rad) -sin(yaw_rad) 0; sin(yaw_rad) cos(yaw_rad) 0; 0 0 1];
            R = Rz * Ry * Rx;

            % 检查矩阵有效性
            if any(~isfinite(R(:)))
                fprintf('警告：旋转矩阵包含无效值，跳过本次更新\n');
                return;
            end

            % 检查原始顶点是否有效
            if isempty(app.originalVertices3D)
                fprintf('警告：originalVertices3D 为空，跳过本次更新\n');
                return;
            end
            if ~isnumeric(app.originalVertices3D)
                fprintf('警告：originalVertices3D 不是数值类型\n');
                return;
            end

            % 旋转顶点
            v_rot = app.originalVertices3D * R';

            % 检查旋转后顶点的有效性
            if isempty(v_rot)
                fprintf('警告：旋转后顶点为空，跳过本次更新\n');
                return;
            end
            if ~isnumeric(v_rot)
                fprintf('警告：旋转后顶点不是数值类型\n');
                return;
            end
            if any(~isfinite(v_rot(:)))
                fprintf('警告：旋转后顶点包含无效值，跳过本次更新\n');
                return;
            end
            if size(v_rot, 2) ~= 3
                fprintf('警告：旋转后顶点维度错误，应为 N×3，实际为 %d×%d，跳过本次更新\n', size(v_rot,1), size(v_rot,2));
                return;
            end

            % 确保顶点矩阵是双精度（MATLAB 的 set 属性需要）
            v_rot = double(v_rot);

            % 更新立方体
            try
                set(app.patch3D, 'Vertices', v_rot);
                drawnow;   % 强制刷新
            catch ME
                fprintf('更新3D立方体时出错: %s\n', ME.message);
                % 输出 v_rot 的部分信息帮助诊断
                fprintf('v_rot 类型: %s, 大小: %d×%d, 第一个元素: %g\n', ...
                    class(v_rot), size(v_rot,1), size(v_rot,2), v_rot(1,1));
            end
        end
        function close3DFigure(app, fig)
            % 停止并删除定时器
            if ~isempty(app.timer3D) && isvalid(app.timer3D)
                stop(app.timer3D);
                delete(app.timer3D);
                app.timer3D = [];
            end
            delete(fig);
            app.fig3D = [];
            app.patch3D = [];
            app.originalVertices3D = [];
        end
        function testPeak(app, ~)
            fs = app.sampleRate;
            t = 0:1/fs:10;
            data = sin(2*pi*5*t) + 0.1*randn(size(t));
            N = length(data);
            win = hann(N);
            data_win = data(:)' .* win';
            fftData = fft(data_win);
            fftData = fftData(1:floor(N/2)+1);
            f = (0:length(fftData)-1) * fs / N;
            mag = abs(fftData) / N;
            mag(2:end-1) = 2 * mag(2:end-1);
            yData = 20 * log10(mag + eps);
            maxFreq = min(50, fs/2);
            idx = f <= maxFreq;
            f_display = f(idx);
            y_display = yData(idx);
            set(app.spectrumPlotHandle, 'XData', f_display, 'YData', y_display);
            ylabel(app.UIAxes, '幅值 (dB)');
            ylim(app.UIAxes, 'auto');
            delete(findobj(app.UIAxes, 'Tag', 'peakMarker'));
            [pks, locs] = findpeaks(y_display, 'MinPeakHeight', max(y_display)-10, 'MinPeakDistance', 5);
            if isempty(pks)
                [maxVal, idxMax] = max(y_display);
                pks = maxVal;
                locs = idxMax;
            end
            nPeaks = min(3, length(pks));
            for i = 1:nPeaks
                fn = f_display(locs(i));
                amp = pks(i);
                line(app.UIAxes, fn, amp, 'Marker', 'o', 'Color', 'r', 'MarkerSize', 6, 'LineWidth', 2, 'Tag', 'peakMarker');
                text(app.UIAxes, fn, amp+2, sprintf(' %.1f Hz', fn), 'FontSize', 8, 'Color', 'r', 'Tag', 'peakMarker');
                amp_half = amp - 3;
                idx_left = find(y_display(1:locs(i)) <= amp_half + 0.5, 1, 'last');
                idx_right = find(y_display(locs(i):end) <= amp_half + 0.5, 1, 'first') + locs(i) - 1;
                if ~isempty(idx_left) && ~isempty(idx_right)
                    f1 = f_display(idx_left);
                    f2 = f_display(idx_right);
                    zeta = (f2 - f1) / (2 * fn);
                    if zeta > 0 && zeta < 0.5
                        text(app.UIAxes, fn, amp-5, sprintf('ζ=%.3f', zeta), 'FontSize', 8, 'Color', 'b', 'Tag', 'peakMarker');
                    end
                end
            end
            drawnow;
            fprintf('测试峰值完成，应在 5Hz 附近看到红色圆点标注\n');
        end

        function showSpectrogram(app, ~)
            if app.isPlayback && ~isempty(app.lastAnalyzedSegment)
                startIdx = app.lastAnalyzedSegment(1);
                endIdx = app.lastAnalyzedSegment(2);
                switch app.spectrumChannel
                    case 'X', data = app.fullData.AccX(startIdx:endIdx);
                    case 'Y', data = app.fullData.AccY(startIdx:endIdx);
                    case 'Z', data = app.fullData.AccZ(startIdx:endIdx);
                    case 'p', data = app.fullData.Pitch(startIdx:endIdx);
                    case 'r', data = app.fullData.Roll(startIdx:endIdx);
                    case 'y', data = app.fullData.Yaw(startIdx:endIdx);
                    otherwise, data = app.fullData.AccX(startIdx:endIdx);
                end
                data = data(:)';
                fprintf('使用最近分析数据段：索引 %d~%d，共 %d 点\n', startIdx, endIdx, length(data));
            else
                switch app.spectrumChannel
                    case 'X', data = app.accx;
                    case 'Y', data = app.accy;
                    case 'Z', data = app.accz;
                    case 'p', data = app.pitch;
                    case 'r', data = app.roll;
                    case 'y', data = app.yaw;
                    otherwise, data = app.accx;
                end
                data = data(:)';
                fprintf('使用当前缓冲区数据，共 %d 点\n', length(data));
            end
            if length(data) < 128
                uialert(app.UIFigure, '数据点不足 128，无法绘制时频图', '数据不足');
                return;
            end
            dlg = uifigure('Name', '时频图设置', 'Position', [500 400 280 150], 'Resize', 'off', 'WindowStyle', 'modal');
            grid = uigridlayout(dlg, [3,2], 'RowHeight', {30,30,40}, 'ColumnWidth', {100,130});
            uilabel(grid, 'Text', '窗口长度 (samples):', 'HorizontalAlignment', 'right');
            winLenEdit = uieditfield(grid, 'numeric', 'Value', 256, 'Limits', [64, 1024]);
            winLenEdit.Layout.Row = 1; winLenEdit.Layout.Column = 2;
            uilabel(grid, 'Text', '重叠率 (%):', 'HorizontalAlignment', 'right');
            overlapEdit = uieditfield(grid, 'numeric', 'Value', 75, 'Limits', [0, 99]);
            overlapEdit.Layout.Row = 2; overlapEdit.Layout.Column = 2;
            buttonPanel = uigridlayout(grid, [1,2], 'Padding', [5 5 5 5]);
            okBtn = uibutton(buttonPanel, 'push', 'Text', '确定', 'BackgroundColor', [0.3 0.65 0.3], 'FontColor', 'white');
            cancelBtn = uibutton(buttonPanel, 'push', 'Text', '取消', 'BackgroundColor', [0.8 0.3 0.3], 'FontColor', 'white');
            buttonPanel.Layout.Row = 3; buttonPanel.Layout.Column = [1 2];
            okBtn.ButtonPushedFcn = @(btn,event) onSpectrogramOK(app, dlg, data, round(winLenEdit.Value), round(overlapEdit.Value));
            cancelBtn.ButtonPushedFcn = @(btn,event) delete(dlg);
        end

        function onSpectrogramOK(app, dlg, data, windowLen, overlapPercent)
            delete(dlg);

            % 确保窗口长度不超过数据长度
            if windowLen > length(data)
                fprintf('警告：窗口长度 %d 超过数据长度 %d，将自动调整为数据长度\n', windowLen, length(data));
                windowLen = length(data);
                % 调整重叠率，确保不超过窗口长度-1
                overlapPercent = min(overlapPercent, 100 * (windowLen - 1) / windowLen);
            end

            noverlap = round(windowLen * overlapPercent / 100);
            fs = app.sampleRate;
            fig = figure('Name', sprintf('时频图 - 通道: %s', app.FilterTypeDropDown_2.Value), ...
                'NumberTitle', 'off', 'CloseRequestFcn', @(src,evt) onCloseSpectrogram(app, src));
            spectrogram(data, windowLen, noverlap, windowLen, fs, 'yaxis');
            title(sprintf('时频图 (窗口长度=%d, 重叠率=%d%%)', windowLen, round(overlapPercent)));
            xlabel('时间 (s)');
            ylabel('频率 (Hz)');
            colorbar;
            colormap(jet);
            app.spectrogramFigHandle = fig;
        end
        % 如果仍然无法关闭，可以尝试在命令窗口手动关闭：close(findobj('Name','时频图*'))。
        function onCloseSpectrogram(app, fig)
            try
                % 先删除图形，再置空句柄
                if ishandle(fig)
                    delete(fig);
                end
            catch ME
                % 忽略删除错误，避免阻塞关闭操作
                fprintf('关闭时频图窗口时出错: %s\n', ME.message);
            end
            % 无论是否成功删除，都清空句柄
            app.spectrogramFigHandle = [];
        end

        % ========== 模态分析工具箱 ==========

        function modalFDD(app, ~)
            % FDD频域分解模态识别 (增强版)
            try
                % 检查数据
                [data_3ch, fs] = app.getModalData();
                if isempty(data_3ch)
                    uialert(app.UIFigure, ...
                        '未找到有效数据。请先记录或加载数据 (至少3轴加速度)。', ...
                        '数据不足', 'Icon', 'warning');
                    return;
                end

                fprintf('\n========== FDD 模态参数识别 ==========\n');
                fprintf('数据: %d 通道 x %d 点, %.1f Hz\n', size(data_3ch,1), size(data_3ch,2), fs);

                % 创建FDD对象并运行
                fdd = modal.FDD(data_3ch, fs, 'NFFT', 2048, 'Overlap', 0.667);
                fdd.run();

                % 自动识别模态
                [freqs, shapes, damping] = fdd.identifyModes(...
                    'MinPeakHeight', 0.05, 'MaxModes', 6, ...
                    'FreqRange', [1 fs/4]);

                % 显示结果
                if isempty(freqs)
                    uialert(app.UIFigure, 'FDD未检测到明显模态峰值，请检查数据质量。', ...
                        '未识别模态', 'Icon', 'warning');
                    return;
                end

                n_modes = length(freqs);
                fprintf('识别到 %d 阶模态:\n', n_modes);
                for i = 1:n_modes
                    fprintf('  模态 %d: f = %.2f Hz, ζ = %.2f%%\n', ...
                        i, freqs(i), damping{i}*100);
                end

                % 绘图：奇异值谱
                fdd.plotSingularValues('FreqRange', [1 fs/4]);

                % 绘图：振型
                fdd.plotModeShapes('DOFLabels', {'AccX', 'AccY', 'AccZ'});

                % 结果表格
                data = table((1:n_modes)', freqs, cellfun(@(x) x*100, damping), ...
                    'VariableNames', {'阶次', '频率_Hz', '阻尼比_percent'});
                fig = figure('Name', '模态参数识别 (FDD)', 'NumberTitle', 'off', ...
                    'Position', [500 300 500 300]);
                uit = uitable(fig, 'Data', table2cell(data), ...
                    'ColumnName', {'阶次', '频率 (Hz)', '阻尼比 (%)'}, ...
                    'Position', [20 20 460 260], 'RowName', 'numbered');
                title(fig, sprintf('FDD模态识别 (通道: %s)', app.FilterTypeDropDown_2.Value));

                % 存储到app供其他功能使用
                app.modalResult.freqs = freqs;
                app.modalResult.shapes = shapes;
                app.modalResult.damping = damping;
                app.modalResult.fdd = fdd;
                app.modalResult.fs = fs;

                fprintf('========================================\n');

            catch ME
                uialert(app.UIFigure, ['FDD分析出错: ' ME.message], '错误');
                fprintf('FDD错误: %s\n', ME.message);
                rethrow(ME);
            end
        end

        function modalHalfPower(app, ~)
            % 半功率带宽法阻尼估计
            try
                % 获取当前选择通道的数据
                channel = app.FilterTypeDropDown_2.Value;
                [data_3ch, fs] = app.getModalData();
                if isempty(data_3ch)
                    uialert(app.UIFigure, '请先加载数据', '数据不足');
                    return;
                end

                ch_map = containers.Map({'X', 'Y', 'Z'}, [1, 2, 3]);
                if isKey(ch_map, channel)
                    ch_idx = ch_map(channel);
                    signal = data_3ch(ch_idx, :);
                else
                    signal = data_3ch(1, :);
                end

                half_power_damping(signal(:), fs, ...
                    'FreqRange', [1 fs/4], 'MinPeakDist', 2);

            catch ME
                uialert(app.UIFigure, ['半功率分析出错: ' ME.message], '错误');
            end
        end

        function modalModeShape(app, ~)
            % 3D振型可视化
            try
                if isempty(app.modalResult) || isempty(app.modalResult.freqs)
                    uialert(app.UIFigure, ...
                        '请先运行"FDD模态识别"识别出模态参数。', ...
                        '无模态数据', 'Icon', 'warning');
                    return;
                end

                freqs = app.modalResult.freqs;
                shapes = app.modalResult.shapes;
                n_modes = length(freqs);

                % 构建梁模型 (9节点)
                n_nodes = 9;
                L = 8;
                x = linspace(0, L, n_nodes)';
                nodes = [x, zeros(n_nodes,1), zeros(n_nodes,1)];
                elements = [(1:n_nodes-1)', (2:n_nodes)'];

                % 将3DOF振型插值到梁节点
                x_query = linspace(0, L, n_nodes)';
                x_meas = linspace(0, L, 3)';

                viewer = modal.ModeShapeViewer(nodes, elements, ...
                    'Type', 'Beam', 'ScaleFactor', 0.3, ...
                    'FigureTitle', sprintf('模态振型 - %s', app.FilterTypeDropDown_2.Value));

                for m = 1:n_modes
                    shape_3dof = real(shapes{m});
                    % 插值到梁节点
                    shape_interp = interp1(x_meas, shape_3dof, x_query, 'pchip');
                    mode_shape = [shape_interp, zeros(n_nodes,1), zeros(n_nodes,1)];
                    viewer.addMode(freqs(m), mode_shape, ...
                        'Label', sprintf('FDD: %.2f Hz, ζ=%.1f%%', ...
                        freqs(m), app.modalResult.damping{m}*100));
                end

                viewer.show(1);

            catch ME
                uialert(app.UIFigure, ['振型可视化出错: ' ME.message], '错误');
            end
        end

        function modalMAC(app, ~)
            % MAC矩阵验证
            try
                if isempty(app.modalResult) || isempty(app.modalResult.shapes)
                    uialert(app.UIFigure, '请先运行FDD模态识别', '无数据');
                    return;
                end

                shapes = app.modalResult.shapes;
                if length(shapes) < 2
                    uialert(app.UIFigure, '至少需要2阶模态才能计算MAC矩阵', '模态不足');
                    return;
                end

                mac = modal.MAC(shapes);
                mac.plot('Title', ...
                    sprintf('MAC矩阵 (%d阶模态)', length(shapes)));

                % 对角占优分析
                d = mac.diagonalDominance();
                fprintf('\nMAC对角占优分析:\n');
                fprintf('  平均对角/非对角比: %.1f\n', d.mean_ratio);
                if d.quality
                    fprintf('  模态识别质量: ✅ 优秀 (对角占优)\n');
                else
                    fprintf('  模态识别质量: ⚠ 注意模态间相关性较高\n');
                end

            catch ME
                uialert(app.UIFigure, ['MAC分析出错: ' ME.message], '错误');
            end
        end

        function [data_3ch, fs] = getModalData(app)
            % 获取三轴加速度数据 (统一接口)
            data_3ch = []; fs = app.sampleRate;

            if isfield(app, 'fullData') && ~isempty(app.fullData) && ...
                    isfield(app.fullData, 'AccX') && length(app.fullData.AccX) > 100
                % 从已记录数据获取
                L = min(10000, length(app.fullData.AccX));
                data_3ch = [
                    app.fullData.AccX(1:L);
                    app.fullData.AccY(1:L);
                    app.fullData.AccZ(1:L)
                ];
            elseif ~isempty(app.accx)
                % 从实时缓冲区获取
                L = min(5000, length(app.accx));
                data_3ch = [
                    app.accx(1:L);
                    app.accy(1:L);
                    app.accz(1:L)
                ];
            end
        end
        
        function showPreprocessDialog(app, ~)
            nyquist = app.sampleRate / 2;
            lowVal = app.preprocessOptions.bandpassLow;
            highVal = app.preprocessOptions.bandpassHigh;
            if lowVal > nyquist, lowVal = nyquist - 0.1; end
            if highVal > nyquist, highVal = nyquist - 0.1; end
            if lowVal >= highVal, highVal = lowVal + 1; if highVal > nyquist, highVal = nyquist; lowVal = highVal - 1; end; end
            if lowVal < 0.1, lowVal = 0.1; end
            if highVal < lowVal + 0.1, highVal = lowVal + 0.1; end
            app.preprocessOptions.bandpassLow = lowVal;
            app.preprocessOptions.bandpassHigh = highVal;
            dlg = uifigure('Name', '预处理设置', 'Position', [500 400 350 200], 'Resize', 'off', 'WindowStyle', 'modal');
            grid = uigridlayout(dlg, [4,5], 'RowHeight', {30,30,30,40}, 'ColumnWidth', {100,60,60,60,60});
            detrendCB = uicheckbox(grid, 'Text', '去趋势', 'Value', app.preprocessOptions.detrend);
            detrendCB.Layout.Row = 1; detrendCB.Layout.Column = 1;
            demeanCB = uicheckbox(grid, 'Text', '去均值', 'Value', app.preprocessOptions.demean);
            demeanCB.Layout.Row = 2; demeanCB.Layout.Column = 1;
            bandpassCB = uicheckbox(grid, 'Text', '带通滤波 (Hz)', 'Value', app.preprocessOptions.bandpassEnable);
            bandpassCB.Layout.Row = 3; bandpassCB.Layout.Column = 1;
            lowLabel = uilabel(grid, 'Text', '下限'); lowLabel.Layout.Row = 3; lowLabel.Layout.Column = 2;
            lowEdit = uieditfield(grid, 'numeric', 'Value', lowVal, 'Limits', [0.1, nyquist]);
            lowEdit.Layout.Row = 3; lowEdit.Layout.Column = 3;
            highLabel = uilabel(grid, 'Text', '上限'); highLabel.Layout.Row = 3; highLabel.Layout.Column = 4;
            highEdit = uieditfield(grid, 'numeric', 'Value', highVal, 'Limits', [0.1, nyquist]);
            highEdit.Layout.Row = 3; highEdit.Layout.Column = 5;
            okBtn = uibutton(grid, 'push', 'Text', '确定', 'BackgroundColor', [0.3 0.65 0.3], 'FontColor', 'white');
            okBtn.Layout.Row = 4; okBtn.Layout.Column = [1 5];
            okBtn.ButtonPushedFcn = @(btn,event) onPreprocessOK(app, dlg, detrendCB.Value, demeanCB.Value, bandpassCB.Value, lowEdit.Value, highEdit.Value);
        end
        
        function onPreprocessOK(app, dlg, detrend, demean, bandpassEnable, low, high)
            nyquist = app.sampleRate / 2;
            low = max(0.1, min(low, nyquist - 0.1));
            high = max(low + 0.1, min(high, nyquist));
            app.preprocessOptions.detrend = detrend;
            app.preprocessOptions.demean = demean;
            app.preprocessOptions.bandpassEnable = bandpassEnable;
            app.preprocessOptions.bandpassLow = low;
            app.preprocessOptions.bandpassHigh = high;
            delete(dlg);
            uialert(app.UIFigure, '预处理设置已保存', '成功', 'Icon', 'success');
        end

        function analyzeSelectedDataDialog(app, ~)
            if ~app.isPlayback || isempty(app.fullData)
                uialert(app.UIFigure, '没有加载数据或不在回放模式', '提示');
                return;
            end
            N = length(app.fullData.AccX);
            dlg = uifigure('Name', '分析数据段', 'Position', [500 400 300 180], 'Resize', 'off', 'WindowStyle', 'modal');
            grid = uigridlayout(dlg, [3,2], 'RowHeight', {30,30,40}, 'ColumnWidth', {80,150});
            uilabel(grid, 'Text', '起点索引:', 'HorizontalAlignment', 'right');
            startEdit = uieditfield(grid, 'numeric', 'Value', 1, 'Limits', [1 N]);
            uilabel(grid, 'Text', '终点索引:', 'HorizontalAlignment', 'right');
            endEdit = uieditfield(grid, 'numeric', 'Value', N, 'Limits', [1 N]);
            buttonPanel = uigridlayout(grid, [1,2], 'Padding', [5 5 5 5]);
            okBtn = uibutton(buttonPanel, 'push', 'Text', '确定', 'BackgroundColor', [0.3 0.65 0.3], 'FontColor', 'white');
            cancelBtn = uibutton(buttonPanel, 'push', 'Text', '取消', 'BackgroundColor', [0.8 0.3 0.3], 'FontColor', 'white');
            startEdit.Layout.Row = 1; startEdit.Layout.Column = 2;
            endEdit.Layout.Row = 2; endEdit.Layout.Column = 2;
            buttonPanel.Layout.Row = 3; buttonPanel.Layout.Column = [1 2];
            okBtn.ButtonPushedFcn = @(btn,event) onAnalyzeOK(app, dlg, round(startEdit.Value), round(endEdit.Value));
            cancelBtn.ButtonPushedFcn = @(btn,event) delete(dlg);
        end

         function onAnalyzeOK(app, dlg, startIdx, endIdx)
            N = length(app.fullData.AccX);
            startIdx = max(1, min(N, startIdx));
            endIdx   = max(1, min(N, endIdx));
            if startIdx > endIdx, [startIdx, endIdx] = deal(endIdx, startIdx); end
            numPoints = endIdx - startIdx + 1;
            if numPoints < 64
                uialert(app.UIFigure, sprintf('选中的数据点太少（仅 %d 点），请选择至少 64 个连续点', numPoints), '数据不足');
                delete(dlg); return;
            end
            switch app.spectrumChannel
                case 'X', data = app.fullData.AccX(startIdx:endIdx);
                case 'Y', data = app.fullData.AccY(startIdx:endIdx);
                case 'Z', data = app.fullData.AccZ(startIdx:endIdx);
                case 'p', data = app.fullData.Pitch(startIdx:endIdx);
                case 'r', data = app.fullData.Roll(startIdx:endIdx);
                case 'y', data = app.fullData.Yaw(startIdx:endIdx);
                otherwise, data = app.fullData.AccX(startIdx:endIdx);
            end
            data = data(:)';
            if app.preprocessOptions.detrend, data = detrend(data); end
            if app.preprocessOptions.demean, data = data - mean(data); end
            if app.preprocessOptions.bandpassEnable
                fs = app.sampleRate;
                lowFreq = app.preprocessOptions.bandpassLow;
                highFreq = app.preprocessOptions.bandpassHigh;
                if lowFreq > 0 && highFreq > lowFreq && highFreq < fs/2
                    [b, a] = butter(4, [lowFreq, highFreq] / (fs/2), 'bandpass');
                    data = filtfilt(b, a, data);
                else
                    uialert(app.UIFigure, '带通滤波参数无效，请检查频率范围', '警告');
                end
            end
            bufLen = length(app.spectrumBuffer);
            if length(data) >= bufLen
                app.spectrumBuffer = data(1:bufLen);
            else
                app.spectrumBuffer = [data, zeros(1, bufLen - length(data))];
            end
            app.spectrumBufferIdx = 1;
            updateSpectrum(app);
            uialert(app.UIFigure, sprintf('成功分析数据段：索引 %d ~ %d，共 %d 点', startIdx, endIdx, numPoints), ...
                '分析完成', 'Icon', 'success');
            fprintf('已分析数据段：索引 %d ~ %d，共 %d 点\n', startIdx, endIdx, numPoints);
            app.lastAnalyzedSegment = [startIdx, endIdx];
            delete(dlg);
         end

         function loadDataMenuSelected(app, ~)
             [filename, pathname] = uigetfile({'*.mat','MATLAB数据文件 (*.mat)'}, '选择数据文件');
             if isequal(filename,0), return; end
             fullpath = fullfile(pathname, filename);
             try
                 loaded = load(fullpath);
                 if isfield(loaded, 'exportData') && isfield(loaded.exportData, 'MPU6050_Data')
                     recData = loaded.exportData.MPU6050_Data;
                 elseif isfield(loaded, 'MPU6050_Data')
                     recData = loaded.MPU6050_Data;
                 else
                     error('文件格式不匹配，未找到传感器数据');
                 end
                 if ~isfield(recData, 'AccX') || ~isfield(recData, 'AccY')
                     error('数据缺少加速度字段');
                 end

                 % ========== 关键修复1：强制转为行向量 ==========
                 recData.AccX  = recData.AccX(:)';   % 变为行向量
                 recData.AccY  = recData.AccY(:)';
                 recData.AccZ  = recData.AccZ(:)';
                 recData.Pitch = recData.Pitch(:)';
                 recData.Roll  = recData.Roll(:)';
                 recData.Yaw   = recData.Yaw(:)';

                 app.playbackData = recData;
                 app.isPlayback = true;

                 if isfield(loaded, 'SampleRate')
                     app.sampleRate = loaded.SampleRate;
                     app.HzEditField.Value = app.sampleRate;
                     fprintf('从文件中读取采样率: %.1f Hz\n', app.sampleRate);
                 else
                     fprintf('文件中未包含采样率，使用当前采样率: %.1f Hz\n', app.sampleRate);
                 end

                 N = length(recData.AccX);
                 app.fullData = struct();
                 app.fullData.AccX = recData.AccX;
                 app.fullData.AccY = recData.AccY;
                 app.fullData.AccZ = recData.AccZ;
                 app.fullData.Pitch = recData.Pitch;
                 app.fullData.Roll = recData.Roll;
                 app.fullData.Yaw = recData.Yaw;
                 app.displayMode = 'recent';

                 % ========== 关键修复2：统一截取或补齐，不再额外转置 ==========
                 if N >= app.num
                     app.accx = recData.AccX(end-app.num+1:end);
                     app.accy = recData.AccY(end-app.num+1:end);
                     app.accz = recData.AccZ(end-app.num+1:end);
                     app.pitch = recData.Pitch(end-app.num+1:end);
                     app.roll  = recData.Roll(end-app.num+1:end);
                     app.yaw   = recData.Yaw(end-app.num+1:end);
                 else
                     % 补齐时，直接将行向量与零行向量水平拼接
                     app.accx = [recData.AccX, zeros(1, app.num - N)];
                     app.accy = [recData.AccY, zeros(1, app.num - N)];
                     app.accz = [recData.AccZ, zeros(1, app.num - N)];
                     app.pitch = [recData.Pitch, zeros(1, app.num - N)];
                     app.roll  = [recData.Roll, zeros(1, app.num - N)];
                     app.yaw   = [recData.Yaw, zeros(1, app.num - N)];
                 end

                 % 初始化滤波后数据（空，后续会重新计算）
                 app.accx_filtered = zeros(1, app.num);
                 app.accy_filtered = zeros(1, app.num);
                 app.accz_filtered = zeros(1, app.num);
                 app.pitch_filtered = zeros(1, app.num);
                 app.roll_filtered = zeros(1, app.num);
                 app.yaw_filtered = zeros(1, app.num);

                 % 更新图形
                 set(app.plot_handle_accx, 'YData', app.accx);
                 set(app.plot_handle_accy, 'YData', app.accy);
                 set(app.plot_handle_accz, 'YData', app.accz);
                 set(app.plot_handle_pitch, 'YData', app.pitch);
                 set(app.plot_handle_roll, 'YData', app.roll);
                 set(app.plot_handle_yaw, 'YData', app.yaw);

                 % 隐藏原始数据线（因为没有原始滤波对比）
                 set(app.plot_handle_accx_raw, 'Visible', 'off');
                 set(app.plot_handle_accy_raw, 'Visible', 'off');
                 set(app.plot_handle_accz_raw, 'Visible', 'off');
                 set(app.plot_handle_pitch_raw, 'Visible', 'off');
                 set(app.plot_handle_roll_raw, 'Visible', 'off');
                 set(app.plot_handle_yaw_raw, 'Visible', 'off');

                 title(app.UIAxes_accx, sprintf('X轴加速度 (加载: %s)', filename));

                 % 更新频谱图缓冲区（取当前显示数据）
                 switch app.spectrumChannel
                     case 'X', fullData = app.accx;
                     case 'Y', fullData = app.accy;
                     case 'Z', fullData = app.accz;
                     case 'p', fullData = app.pitch;
                     case 'r', fullData = app.roll;
                     case 'y', fullData = app.yaw;
                     otherwise, fullData = app.accx;
                 end
                 fullData = fullData(:)';  % 确保行向量
                 bufLen = length(app.spectrumBuffer);
                 if length(fullData) >= bufLen
                     app.spectrumBuffer = fullData(1:bufLen);
                 else
                     app.spectrumBuffer = [fullData, zeros(1, bufLen - length(fullData))];
                 end
                 app.spectrumBufferIdx = 1;
                 updateSpectrum(app);

                 fprintf('数据加载完成，共 %d 点，频谱图已更新\n', N);
                 brush(app.UIAxes_accx, 'on');
                 app.brushHandle = brush(app.UIAxes_accx);
                 fprintf('已启用数据选择功能（brush），请在 X 轴加速度图上用鼠标拖拽选择数据段\n');
                 uialert(app.UIFigure, sprintf('数据加载成功，共 %d 点', N), '成功');

             catch ME
                 uialert(app.UIFigure, ['加载失败: ' ME.message], '错误');
             end
         end

         function SpectrumChannelChanged(app, event)
             value = app.FilterTypeDropDown_2.Value;
             switch value
                 case 'X轴加速度'
                     app.spectrumChannel = 'X';
                 case 'Y轴加速度'
                     app.spectrumChannel = 'Y';
                 case 'Z轴加速度'
                     app.spectrumChannel = 'Z';
                 case '俯仰角'
                     app.spectrumChannel = 'p';
                 case '横滚角'
                     app.spectrumChannel = 'r';
                 case '航向角'
                     app.spectrumChannel = 'y';
             end
             % 添加调试打印
             fprintf('切换到通道: %s, 对应spectrumChannel=%s\n', value, app.spectrumChannel);

             app.spectrumBuffer(:) = 0;
             app.spectrumBufferIdx = 1;
             fprintf('频谱分析通道已切换至: %s\n', value);
         end

         function updateSpectrum(app)
             if app.spectrumDataCount < 64
                 return;
             end
             fprintf('updateSpectrum called, spectrumDataCount=%d\n', app.spectrumDataCount);
             try
                 buffer = app.spectrumBuffer;
                 if nnz(buffer) < 64, return; end

                 % 重组循环缓冲区为线性顺序
                 if app.spectrumBufferIdx > 1
                     data = [buffer(app.spectrumBufferIdx:end), buffer(1:app.spectrumBufferIdx-1)];
                 else
                     data = buffer;
                 end

                 % 预处理：去趋势、去均值、加窗
                 data = detrend(data);
                 data = data - mean(data);
                 N = length(data);
                 win = hann(N);
                 data = data .* win;

                 % FFT 计算幅值谱或功率谱密度
                 fftData = fft(data);
                 fftData = fftData(1:floor(N/2)+1);
                 mag = abs(fftData) / N;
                 mag(2:end-1) = 2 * mag(2:end-1);
                 fs = app.sampleRate;
                 f = (0:length(fftData)-1) * fs / N;

                 switch app.FilterTypeDropDown_3.Value
                     case '幅值谱(dB) '
                         yData = 20 * log10(mag + eps);
                         yLabel = '幅值 (dB)';
                     case '功率谱密度（dB/Hz）'
                         psd = (abs(fftData).^2) / (N * fs);
                         psd(2:end-1) = 2 * psd(2:end-1);
                         yData = 10 * log10(psd + eps);
                         yLabel = '功率谱密度 (dB/Hz)';
                     otherwise
                         return;
                 end

                 % 显示 0~50 Hz 范围
                 maxFreq = min(50, fs/2);
                 idx = f <= maxFreq;
                 f_display = f(idx);
                 y_display = yData(idx);

                 % 更新频谱图
                 set(app.spectrumPlotHandle, 'XData', f_display, 'YData', y_display);
                 xticks(app.UIAxes, 0:10:50);
                 xlabel(app.UIAxes, '频率 (Hz)');
                 ylabel(app.UIAxes, yLabel);

                 % 调整坐标轴范围
                 if ~isempty(y_display) && all(isfinite(y_display))
                     ylim(app.UIAxes, [min(y_display)-5, max(y_display)+5]);
                 else
                     ylim(app.UIAxes, 'auto');
                 end

                 % 删除旧的峰值标记
                 delete(findobj(app.UIAxes, 'Tag', 'peakMarker'));

                 % 寻找峰值（简单峰检测）
                 pks = [];
                 locs = [];
                 for i = 2:length(y_display)-1
                     if y_display(i) > y_display(i-1) && y_display(i) > y_display(i+1) && ...
                             y_display(i) > max(y_display)*0.01
                         pks = [pks, y_display(i)];
                         locs = [locs, i];
                     end
                 end
                 if length(pks) > 3
                     [~, idxSorted] = sort(pks, 'descend');
                     pks = pks(idxSorted(1:3));
                     locs = locs(idxSorted(1:3));
                 end

                 % 绘制峰值标记及阻尼比
                 for i = 1:length(pks)
                     fn = f_display(locs(i));
                     if fn < 1, continue; end
                     amp_peak = pks(i);
                     line(app.UIAxes, fn, amp_peak, 'Marker', 'o', 'Color', 'r', ...
                         'MarkerSize', 6, 'LineWidth', 2, 'Tag', 'peakMarker');
                     text(app.UIAxes, fn, amp_peak+2, sprintf(' %.1f Hz', fn), ...
                         'FontSize', 8, 'Color', 'r', 'Tag', 'peakMarker');

                     % 半功率带宽法估计阻尼比（-3dB 带宽）
                     amp_half = amp_peak - 3;
                     idx_left = find(y_display(1:locs(i)) <= amp_half + 0.5, 1, 'last');
                     idx_right = find(y_display(locs(i):end) <= amp_half + 0.5, 1, 'first') + locs(i) - 1;
                     if ~isempty(idx_left) && ~isempty(idx_right) && idx_left > 0 && idx_right <= length(f_display)
                         f1 = f_display(idx_left);
                         f2 = f_display(idx_right);
                         zeta = (f2 - f1) / (2 * fn);
                         if zeta > 0 && zeta < 0.5
                             text(app.UIAxes, fn, amp_peak-5, sprintf('ζ=%.3f', zeta), ...
                                 'FontSize', 8, 'Color', 'b', 'Tag', 'peakMarker');
                         end
                     end
                 end

                 drawnow;
                 fprintf('频谱图更新完成\n');

             catch ME
                 fprintf('updateSpectrum 错误: %s\n', ME.message);
                 fprintf('错误位置:\n');
                 for k = 1:length(ME.stack)
                     fprintf('  文件: %s, 行: %d, 函数: %s\n', ME.stack(k).file, ME.stack(k).line, ME.stack(k).name);
                 end
             end
         end
         function generateReport(app, ~)
             saveFolder = uigetdir(pwd, '选择报告保存文件夹');
             if isequal(saveFolder, 0), return; end
             timestamp = datestr(now, 'yyyy-mm-dd_HH-MM-SS');
             reportFolder = fullfile(saveFolder, sprintf('MPU6050_Report_%s', timestamp));
             mkdir(reportFolder);
             axesList = {app.UIAxes_accx, app.UIAxes_accy, app.UIAxes_accz, ...
                 app.UIAxes_pitch, app.UIAxes_roll, app.UIAxes_yaw};
             axesNames = {'X轴加速度', 'Y轴加速度', 'Z轴加速度', '俯仰角', '横滚角', '航向角'};
             enNames = {'X_acc', 'Y_acc', 'Z_acc', 'Pitch', 'Roll', 'Yaw'};
             fprintf('开始保存波形图截图...\n');
             for i = 1:length(axesList)
                 try
                     ax = axesList{i};
                     if isempty(ax.Children), continue; end
                     filename = fullfile(reportFolder, sprintf('%s.png', enNames{i}));
                     exportgraphics(ax, filename, 'Resolution', 150);
                     fprintf('  已保存 %s 截图: %s.png\n', axesNames{i}, enNames{i});
                 catch ME
                     warning('无法保存 %s 截图: %s', axesNames{i}, ME.message);
                 end
             end
             fprintf('保存频谱图截图...\n');
             try
                 if ~isempty(app.UIAxes.Children)
                     filename = fullfile(reportFolder, 'spectrum.png');
                     exportgraphics(app.UIAxes, filename, 'Resolution', 150);
                     fprintf('  已保存频谱图截图\n');
                 end
             catch ME, warning(ME.identifier, '%s', ME.message); end
             fprintf('保存时频图截图...\n');
             hasSpectrogram = false;
             if ~isempty(app.spectrogramFigHandle) && isvalid(app.spectrogramFigHandle)
                 try
                     filename = fullfile(reportFolder, 'spectrogram.png');
                     exportgraphics(app.spectrogramFigHandle, filename, 'Resolution', 150);
                     fprintf('  已保存时频图截图\n');
                     hasSpectrogram = true;
                 catch ME, warning(ME.identifier, '无法保存时频图截图: %s', ME.message); end
             else
                 fprintf('  时频图窗口未打开，跳过\n');
             end
             if ~isempty(app.accx)
                 T = table((1:app.num)' / app.sampleRate, app.accx', app.accy', app.accz', ...
                     app.pitch', app.roll', app.yaw', ...
                     'VariableNames', {'Time_s', 'AccX_mg', 'AccY_mg', 'AccZ_mg', ...
                     'Pitch_deg', 'Roll_deg', 'Yaw_deg'});
                 csvFile = fullfile(reportFolder, '当前波形数据.csv');
                 writetable(T, csvFile);
                 fprintf('已导出当前波形数据到 CSV\n');
             end
             csvFullFile = '';
             if app.isPlayback && ~isempty(app.fullData)
                 N = length(app.fullData.AccX);
                 T_full = table((1:N)' / app.sampleRate, app.fullData.AccX', app.fullData.AccY', app.fullData.AccZ', ...
                     app.fullData.Pitch', app.fullData.Roll', app.fullData.Yaw', ...
                     'VariableNames', {'Time_s', 'AccX_mg', 'AccY_mg', 'AccZ_mg', ...
                     'Pitch_deg', 'Roll_deg', 'Yaw_deg'});
                 csvFullFile = fullfile(reportFolder, '全量数据.csv');
                 writetable(T_full, csvFullFile);
                 fprintf('已导出全量数据到 CSV\n');
             end
             peakTexts = findobj(app.UIAxes, 'Tag', 'peakMarker');
             freqList = []; dampList = [];
             for i = 1:length(peakTexts)
                 str = peakTexts(i).String;
                 freqMatch = regexp(str, '([\d\.]+)\s*Hz', 'tokens');
                 if ~isempty(freqMatch), freqList = [freqList, str2double(freqMatch{1}{1})]; end
                 dampMatch = regexp(str, 'ζ=([\d\.]+)', 'tokens');
                 if ~isempty(dampMatch), dampList = [dampList, str2double(dampMatch{1}{1})]; end
             end
             params = struct();
             params.sampleRate_Hz = app.sampleRate;
             params.filterType = app.filterType;
             params.filterStrength = app.filterStrength;
             params.analysisChannel = app.FilterTypeDropDown_2.Value;
             params.spectrumType = app.FilterTypeDropDown_3.Value;
             if ~isempty(app.lastAnalyzedSegment)
                 params.segmentStart = app.lastAnalyzedSegment(1);
                 params.segmentEnd = app.lastAnalyzedSegment(2);
             else
                 params.segmentStart = '未分析';
                 params.segmentEnd = '未分析';
             end
             params.peakFreqs = freqList;
             params.dampingRatios = dampList;
             htmlFile = fullfile(reportFolder, 'report.html');
             fid = fopen(htmlFile, 'w');
             fprintf(fid, '<html><head><meta charset="UTF-8"><title>MPU6050 分析报告</title></head><body>\n');
             fprintf(fid, '<h1>MPU6050 分析报告</h1>\n');
             fprintf(fid, '<p>生成时间: %s</p>\n', datestr(now));
             fprintf(fid, '<h2>参数设置</h2>\n<ul>\n');
             fprintf(fid, '<li>采样率: %.1f Hz</li>\n', params.sampleRate_Hz);
             fprintf(fid, '<li>滤波类型: %s</li>\n', params.filterType);
             fprintf(fid, '<li>滤波强度: %.1f</li>\n', params.filterStrength);
             fprintf(fid, '<li>分析通道: %s</li>\n', params.analysisChannel);
             fprintf(fid, '<li>频谱显示类型: %s</li>\n', params.spectrumType);
             fprintf(fid, '<li>最近分析数据段: %s ~ %s</li>\n', num2str(params.segmentStart), num2str(params.segmentEnd));
             if ~isempty(params.peakFreqs)
                 fprintf(fid, '<li>峰值频率 (Hz): %s</li>\n', num2str(params.peakFreqs));
             else
                 fprintf(fid, '<li>峰值频率: 未检测到</li>\n');
             end
             if ~isempty(params.dampingRatios)
                 fprintf(fid, '<li>阻尼比: %s</li>\n', num2str(params.dampingRatios));
             else
                 fprintf(fid, '<li>阻尼比: 未计算</li>\n');
             end
             fprintf(fid, '</ul>\n<h2>波形图</h2>\n');
             for i = 1:length(axesNames)
                 fprintf(fid, '<h3>%s</h3>\n<img src="%s.png" style="max-width:800px; height:auto;"><br>\n', axesNames{i}, enNames{i});
             end
             fprintf(fid, '<h2>频谱图</h2>\n<img src="spectrum.png" style="max-width:800px; height:auto;"><br>\n');
             if hasSpectrogram
                 fprintf(fid, '<h2>时频图</h2>\n<img src="spectrogram.png" style="max-width:800px; height:auto;"><br>\n');
             end
             fprintf(fid, '<h2>数据文件</h2>\n<p><a href="当前波形数据.csv">当前波形数据 (CSV)</a></p>\n');
             if ~isempty(csvFullFile) && exist(csvFullFile, 'file')
                 fprintf(fid, '<p><a href="全量数据.csv">全量数据 (CSV)</a></p>\n');
             end
             fprintf(fid, '</body></html>');
             fclose(fid);
             uialert(app.UIFigure, sprintf('报告已生成并保存至:\n%s', reportFolder), '报告生成成功', 'Icon', 'success');
             fprintf('报告生成完成，文件夹：%s\n', reportFolder);
         end

         % ========== 菜单回调 ==========
         function startRecordingMenuSelected(app, ~)
             if isempty(app.SerialObject) || ~isvalid(app.SerialObject)
                 uialert(app.UIFigure, '请先打开串口连接！', '错误', 'Icon', 'error');
                 app.SerialSwitch.Value = '关闭';
                 return;
             end
             if app.isRecording
                 uialert(app.UIFigure, '已经在记录数据！', '提示', 'Icon', 'info');
                 return;
             end
             app.recordCounter = 0;
             app.cacheIndex = 0;
             app.recordStartTime = datetime('now');
             app.initializeDataRecord();
             app.isRecording = true;
             app.startRecording.Enable = 'off';
             app.stopRecording.Enable = 'on';
             app.warningShown = false;
             startMsg = sprintf(['开始记录数据\n开始时间: %s\n最大记录点数: %d\n文件前缀: %s'], ...
                 datestr(app.recordStartTime, 'yyyy-mm-dd HH:MM:SS'), app.maxRecordPoints, app.recordFilePrefix);
             uialert(app.UIFigure, startMsg, '开始记录', 'Icon', 'success');
             fprintf('=== 开始数据记录 ===\n');
         end

         function stopRecordingMenuSelected(app, ~)
             if ~isempty(app.recordStopTimer) && isvalid(app.recordStopTimer)
                 stop(app.recordStopTimer);
                 delete(app.recordStopTimer);
                 
             end
             if ~app.isRecording
                 uialert(app.UIFigure, '当前没有在记录数据！', '提示', 'Icon', 'info');
                 return;
             end
             app.flushDataCache();
             if app.recordCounter > 0
                 fieldNames = fieldnames(app.recordedData);
                 for i = 1:length(fieldNames)
                     fieldName = fieldNames{i};
                     if size(app.recordedData.(fieldName), 1) > app.recordCounter
                         app.recordedData.(fieldName) = app.recordedData.(fieldName)(1:app.recordCounter, :);
                     end
                 end
             end
             recordDuration = seconds(datetime('now') - app.recordStartTime);
             avgFrequency = 0;
             if recordDuration > 0
                 avgFrequency = app.recordCounter / recordDuration;
             end
             app.isRecording = false;
             app.startRecording.Enable = 'on';
             app.stopRecording.Enable = 'off';
             statsMsg = sprintf(['记录已停止\n\n记录点数: %d\n持续时间: %.1f秒\n平均频率: %.1fHz\n数据大小: %.2fKB'], ...
                 app.recordCounter, recordDuration, avgFrequency, app.getRecordedDataSize());
             uialert(app.UIFigure, statsMsg, '记录统计', 'Icon', 'info');
         end

         function exportToMATMenuSelected(app, ~)
             if app.recordCounter == 0
                 uialert(app.UIFigure, '没有可导出的数据！', '错误', 'Icon', 'error');
                 return;
             end
             if app.isRecording, app.stopRecordingMenuSelected([]); end
             exportData = struct();
             exportData.MPU6050_Data = app.recordedData;
             exportData.RecordInfo = struct('StartTime', app.recordStartTime, 'DataPoints', app.recordCounter, ...
                 'MaxPoints', app.maxRecordPoints, 'ExportTime', datetime('now'));
             exportData.SampleRate = app.sampleRate;
             defaultFilename = sprintf('%sData_%s.mat', app.recordFilePrefix, datestr(app.recordStartTime, 'yyyy-mm-dd_HH-MM-SS'));
             [filename, filepath] = uiputfile({'*.mat', 'MATLAB数据文件 (*.mat)'}, '保存为MAT文件', defaultFilename);
             if isequal(filename, 0) || isequal(filepath, 0), return; end
             fullpath = fullfile(filepath, filename);
             try
                 save(fullpath, 'exportData', '-v7.3');
                 uialert(app.UIFigure, sprintf('数据导出成功！\n文件: %s', filename), '导出成功', 'Icon', 'success');
             catch ME
                 errordlg(['导出失败: ' ME.message], '导出错误');
             end
         end

         function exportToCSVMenuSelected(app, ~)
             if app.recordCounter == 0
                 uialert(app.UIFigure, '没有可导出的数据！', '错误', 'Icon', 'error');
                 return;
             end
             if app.isRecording, app.stopRecordingMenuSelected([]); end
             timeCol = app.recordedData.Time(1:app.recordCounter);
             dataTable = table(timeCol, ...
                 app.recordedData.AccX(1:app.recordCounter), ...
                 app.recordedData.AccY(1:app.recordCounter), ...
                 app.recordedData.AccZ(1:app.recordCounter), ...
                 app.recordedData.Pitch(1:app.recordCounter), ...
                 app.recordedData.Roll(1:app.recordCounter), ...
                 app.recordedData.Yaw(1:app.recordCounter), ...
                 app.recordedData.GyroX(1:app.recordCounter), ...
                 app.recordedData.GyroY(1:app.recordCounter), ...
                 app.recordedData.GyroZ(1:app.recordCounter), ...
                 'VariableNames', {'Time_s','Acceleration_X','Acceleration_Y','Acceleration_Z', ...
                 'Pitch_deg','Roll_deg','Yaw_deg', ...
                 'GyroX_dps','GyroY_dps','GyroZ_dps'});
             defaultFilename = sprintf('%sData_%s.csv', app.recordFilePrefix, datestr(app.recordStartTime, 'yyyy-mm-dd_HH-MM-SS'));
             [filename, filepath] = uiputfile({'*.csv','CSV文件 (*.csv)';'*.txt','文本文件 (*.txt)'}, '保存为CSV文件', defaultFilename);
             if isequal(filename, 0) || isequal(filepath, 0), return; end
             fullpath = fullfile(filepath, filename);
             try
                 fileID = fopen(fullpath, 'w');
                 fprintf(fileID, '# MPU6050 传感器数据记录\n');
                 fprintf(fileID, '# 记录开始时间: %s\n', datestr(app.recordStartTime));
                 fprintf(fileID, '# 数据点数: %d\n', app.recordCounter);
                 fprintf(fileID, '# 列说明: 时间(s), X加速度, Y加速度, Z加速度, 俯仰角(°), 横滚角(°), 航向角(°), GyrX(dps), GyrY(dps), GyrZ(dps)\n');
                 fclose(fileID);
                 writetable(dataTable, fullpath, 'WriteMode', 'append');
                 uialert(app.UIFigure, sprintf('CSV文件导出成功！\n文件: %s', filename), '导出成功', 'Icon', 'success');
             catch ME
                 errordlg(['CSV导出失败: ' ME.message], '导出错误');
             end
         end

         function exportToHDF5MenuSelected(app, ~)
             if app.recordCounter == 0
                 uialert(app.UIFigure, '没有可导出的数据！', '错误', 'Icon', 'error');
                 return;
             end
             if app.isRecording
                 app.stopRecordingMenuSelected([]);  % 先停止记录，确保数据完整
             end
             % 强制刷新缓存（确保所有数据写入 recordedData）
             app.flushDataCache();

             % 获取有效数据长度
             N = app.recordCounter;
             fprintf('准备导出 HDF5，数据点数: %d\n', N);
             if N == 0
                 uialert(app.UIFigure, '没有数据可导出！', '错误', 'Icon', 'error');
                 return;
             end

             % 从 recordedData 中提取数据（注意 recordedData 可能已经截断为 N 行）
             time = app.recordedData.Time(1:N);
             accX = app.recordedData.AccX(1:N);
             accY = app.recordedData.AccY(1:N);
             accZ = app.recordedData.AccZ(1:N);
             pitch = app.recordedData.Pitch(1:N);
             roll = app.recordedData.Roll(1:N);
             yaw = app.recordedData.Yaw(1:N);

             % 准备文件名
             defaultFilename = sprintf('%sData_%s.h5', app.recordFilePrefix, datestr(app.recordStartTime, 'yyyy-mm-dd_HH-MM-SS'));
             [filename, filepath] = uiputfile({'*.h5', 'HDF5文件 (*.h5)'}, '保存为HDF5文件', defaultFilename);
             if isequal(filename,0) || isequal(filepath,0), return; end
             fullpath = fullfile(filepath, filename);

             % 创建 HDF5 文件
             try
                 if exist(fullpath, 'file')
                     delete(fullpath);
                 end

                 % 创建数据集
                 h5create(fullpath, '/time', size(time));
                 h5write(fullpath, '/time', time);
                 h5create(fullpath, '/acc_x', size(accX));
                 h5write(fullpath, '/acc_x', accX);
                 h5create(fullpath, '/acc_y', size(accY));
                 h5write(fullpath, '/acc_y', accY);
                 h5create(fullpath, '/acc_z', size(accZ));
                 h5write(fullpath, '/acc_z', accZ);
                 h5create(fullpath, '/pitch', size(pitch));
                 h5write(fullpath, '/pitch', pitch);
                 h5create(fullpath, '/roll', size(roll));
                 h5write(fullpath, '/roll', roll);
                 h5create(fullpath, '/yaw', size(yaw));
                 h5write(fullpath, '/yaw', yaw);

                 % 写入元数据属性
                 if isfield(app.recordedData, 'metadata')
                     meta = app.recordedData.metadata;
                     h5writeatt(fullpath, '/', 'version', meta.version);
                     h5writeatt(fullpath, '/', 'creationTime', char(meta.creationTime));
                     if isfield(meta, 'sampleRate_Hz')
                         h5writeatt(fullpath, '/', 'sampleRate_Hz', meta.sampleRate_Hz);
                     end
                     if isfield(meta, 'filterType')
                         h5writeatt(fullpath, '/', 'filterType', meta.filterType);
                     end
                     if isfield(meta, 'filterStrength')
                         h5writeatt(fullpath, '/', 'filterStrength', meta.filterStrength);
                     end
                     if isfield(meta, 'serialSettings') && isstruct(meta.serialSettings)
                         h5writeatt(fullpath, '/', 'serialPort', meta.serialSettings.port);
                         h5writeatt(fullpath, '/', 'serialBaud', meta.serialSettings.baud);
                         h5writeatt(fullpath, '/', 'serialDataBits', meta.serialSettings.dataBits);
                         h5writeatt(fullpath, '/', 'serialStopBits', meta.serialSettings.stopBits);
                         h5writeatt(fullpath, '/', 'serialParity', meta.serialSettings.parity);
                     end
                     if isfield(meta, 'software')
                         h5writeatt(fullpath, '/', 'software', meta.software);
                     end
                     if isfield(meta, 'notes')
                         h5writeatt(fullpath, '/', 'notes', meta.notes);
                     end
                 end

                 uialert(app.UIFigure, sprintf('HDF5文件导出成功！\n文件: %s\n数据点数: %d', filename, N), '导出成功', 'Icon', 'success');
             catch ME
                 errordlg(['HDF5导出失败: ' ME.message], '导出错误');
             end
         end

         function openRecordingSettingsMenuSelected(app, ~)
             dlg = uifigure('Name', '记录设置', 'Position', [100 100 400 320], 'Resize', 'off', 'WindowStyle', 'modal');
             grid = uigridlayout(dlg);
             grid.RowHeight = {30,30,30,30,30,30,60};
             grid.ColumnWidth = {120,200};
             grid.Padding = [20 20 20 20];
             maxPointsLabel = uilabel(grid); maxPointsLabel.Text = '最大记录点数:'; maxPointsLabel.HorizontalAlignment = 'right';
             maxPointsLabel.Layout.Row = 1; maxPointsLabel.Layout.Column = 1;
             maxPointsEdit = uieditfield(grid, 'numeric'); maxPointsEdit.Value = app.maxRecordPoints; maxPointsEdit.Limits = [100 1000000];
             maxPointsEdit.Layout.Row = 1; maxPointsEdit.Layout.Column = 2;
             prefixLabel = uilabel(grid); prefixLabel.Text = '文件前缀:'; prefixLabel.HorizontalAlignment = 'right';
             prefixLabel.Layout.Row = 2; prefixLabel.Layout.Column = 1;
             prefixEdit = uieditfield(grid); prefixEdit.Value = app.recordFilePrefix;
             prefixEdit.Layout.Row = 2; prefixEdit.Layout.Column = 2;
             cacheLabel = uilabel(grid); cacheLabel.Text = '缓存大小:'; cacheLabel.HorizontalAlignment = 'right';
             cacheLabel.Layout.Row = 3; cacheLabel.Layout.Column = 1;
             cacheEdit = uieditfield(grid, 'numeric'); cacheEdit.Value = app.cacheSize; cacheEdit.Limits = [100 50000];
             cacheEdit.Layout.Row = 3; cacheEdit.Layout.Column = 2;
             autoSaveLabel = uilabel(grid); autoSaveLabel.Text = '自动保存间隔(秒):'; autoSaveLabel.HorizontalAlignment = 'right';
             autoSaveLabel.Layout.Row = 4; autoSaveLabel.Layout.Column = 1;
             autoSaveEdit = uieditfield(grid, 'numeric'); autoSaveEdit.Value = 0; autoSaveEdit.Limits = [0 3600];
             autoSaveEdit.Layout.Row = 4; autoSaveEdit.Layout.Column = 2;
             sampleRateLabel = uilabel(grid); sampleRateLabel.Text = '目标采样率(Hz):'; sampleRateLabel.HorizontalAlignment = 'right';
             sampleRateLabel.Layout.Row = 5; sampleRateLabel.Layout.Column = 1;
             sampleRateEdit = uieditfield(grid, 'numeric'); sampleRateEdit.Value = 100; sampleRateEdit.Limits = [1 200];
             sampleRateEdit.Layout.Row = 5; sampleRateEdit.Layout.Column = 2;
             noteLabel = uilabel(grid); noteLabel.Text = '备注：设置将在下次记录时生效'; noteLabel.FontAngle = 'italic'; noteLabel.FontColor = [0.5 0.5 0.5];
             noteLabel.Layout.Row = 6; noteLabel.Layout.Column = [1 2];
             buttonGrid = uigridlayout(grid); buttonGrid.Layout.Row = 7; buttonGrid.Layout.Column = [1 2];
             buttonGrid.RowHeight = {40}; buttonGrid.ColumnWidth = {'1x','1x'};
             okButton = uibutton(buttonGrid, 'push'); okButton.Text = '确定'; okButton.BackgroundColor = [0.3 0.65 0.3]; okButton.FontColor = [1 1 1];
             okButton.Layout.Row = 1; okButton.Layout.Column = 1;
             okButton.ButtonPushedFcn = @(btn,event) onSettingsOK(app, dlg, maxPointsEdit.Value, prefixEdit.Value, cacheEdit.Value, autoSaveEdit.Value, sampleRateEdit.Value);
             cancelButton = uibutton(buttonGrid, 'push'); cancelButton.Text = '取消'; cancelButton.BackgroundColor = [0.8 0.3 0.3]; cancelButton.FontColor = [1 1 1];
             cancelButton.Layout.Row = 1; cancelButton.Layout.Column = 2;
             cancelButton.ButtonPushedFcn = @(btn,event) delete(dlg);
         end

         function onSettingsOK(app, dlg, maxPoints, prefix, cacheSize, autoSave, sampleRate)
             try
                 if maxPoints < 100 || maxPoints > 1000000, error('最大记录点数必须在100-1000000之间'); end
                 if cacheSize < 100 || cacheSize > 50000, error('缓存大小必须在100-50000之间'); end
                 if autoSave < 0 || autoSave > 3600, error('自动保存间隔必须在0-3600秒之间'); end
                 if sampleRate < 1 || sampleRate > 200, error('采样率必须在1-200Hz之间'); end
                 wasRecording = app.isRecording;
                 if wasRecording
                     answer = questdlg('正在记录中，修改设置将停止当前记录。是否继续？', '确认', '是', '否', '否');
                     if strcmp(answer, '否'), return; end
                     app.stopRecordingMenuSelected([]);
                 end
                 app.maxRecordPoints = maxPoints;
                 app.recordFilePrefix = prefix;
                 app.cacheSize = cacheSize;
                 app.recordSettings = struct('autoSaveInterval', autoSave, 'targetSampleRate', sampleRate, ...
                     'lastSaveTime', datetime('now'), 'lastModified', datetime('now'));
                 app.initializeDataRecord();
                 delete(dlg);
                 msg = sprintf('记录设置已成功更新！\n最大记录点数：%d\n文件前缀：%s\n缓存大小：%d\n自动保存间隔：%d秒\n目标采样率：%dHz', ...
                     maxPoints, prefix, cacheSize, autoSave, sampleRate);
                 uialert(app.UIFigure, msg, '设置成功', 'Icon', 'success');
                 if wasRecording
                     uialert(app.UIFigure, '设置已更新。请重新开始记录以应用新设置。', '记录已停止', 'Icon', 'info');
                 end
             catch ME
                 errordlg(['设置错误: ' ME.message], '输入错误');
                 return;
             end
         end

         function showDataRecordHelpMenuSelected(app, ~)
             helpText = {
                 'MPU6050上位机 - 数据记录功能使用说明';
                 '========================================';
                 '';
                 '1. 开始记录';
                 '   - 确保串口已正确打开';
                 '   - 点击"数据记录" → "开始记录"';
                 '   - 状态灯变绿表示正在记录';
                 '';
                 '2. 停止记录';
                 '   - 点击"数据记录" → "停止记录"';
                 '   - 系统会显示本次记录的统计信息';
                 '';
                 '3. 数据导出';
                 '   - MAT格式：保存完整数据结构，适合MATLAB分析';
                 '   - CSV格式：保存为表格，适合Excel或其他软件';
                 '';
                 '4. 记录设置';
                 '   - 最大记录点数：控制内存使用';
                 '   - 文件前缀：自定义保存文件名';
                 '   - 缓存大小：影响记录性能';
                 '';
                 '5. 注意事项';
                 '   - 记录前请确保串口稳定连接';
                 '   - 大文件导出可能需要较长时间';
                 '   - 建议定期保存数据，避免数据丢失';
                 };
             helpFig = uifigure('Name', '数据记录帮助', 'Position', [100 100 500 400]);
             uitextarea(helpFig, 'Position', [10 10 480 380], 'Value', helpText, 'Editable', 'off', 'FontSize', 11);
         end

         % ========== 回放控制回调 ==========
         function exitPlayback(app, ~)
             if ~app.isPlayback
                 uialert(app.UIFigure, '当前未处于回放模式', '提示');
                 return;
             end
             app.isPlayback = false;
             app.fullData = struct();
             app.num = 400;
             app.accx = zeros(1, app.num);
             app.accy = zeros(1, app.num);
             app.accz = zeros(1, app.num);
             app.pitch = zeros(1, app.num);
             app.roll = zeros(1, app.num);
             app.yaw = zeros(1, app.num);
             app.accx_filtered = zeros(1, app.num);
             app.accy_filtered = zeros(1, app.num);
             app.accz_filtered = zeros(1, app.num);
             app.pitch_filtered = zeros(1, app.num);
             app.roll_filtered = zeros(1, app.num);
             app.yaw_filtered = zeros(1, app.num);
             set(app.plot_handle_accx, 'XData', 1:app.num, 'YData', app.accx);
             set(app.plot_handle_accy, 'XData', 1:app.num, 'YData', app.accy);
             set(app.plot_handle_accz, 'XData', 1:app.num, 'YData', app.accz);
             set(app.plot_handle_pitch, 'XData', 1:app.num, 'YData', app.pitch);
             set(app.plot_handle_roll, 'XData', 1:app.num, 'YData', app.roll);
             set(app.plot_handle_yaw, 'XData', 1:app.num, 'YData', app.yaw);
             set([app.UIAxes_accx, app.UIAxes_accy, app.UIAxes_accz, ...
                  app.UIAxes_pitch, app.UIAxes_roll, app.UIAxes_yaw], ...
                 'XLim', [1 app.num]);
             set(app.plot_handle_accx_raw, 'Visible', 'off');
             set(app.plot_handle_accy_raw, 'Visible', 'off');
             set(app.plot_handle_accz_raw, 'Visible', 'off');
             set(app.plot_handle_pitch_raw, 'Visible', 'off');
             set(app.plot_handle_roll_raw, 'Visible', 'off');
             set(app.plot_handle_yaw_raw, 'Visible', 'off');
             if ~isempty(app.brushHandle) && isvalid(app.brushHandle)
                 brush(app.UIAxes_accx, 'off');
                 app.brushHandle = [];
             end
             app.displayMode = 'recent';
             app.spectrumBuffer(:) = 0;
             app.spectrumBufferIdx = 1;
             title(app.UIAxes_accx, 'X轴加速度');
             fprintf('已退出回放模式，等待实时数据\n');
         end

         function showFullData(app, ~)
             if ~app.isPlayback || isempty(app.fullData)
                 uialert(app.UIFigure, '没有加载数据或不在回放模式', '提示');
                 return;
             end
             N = length(app.fullData.AccX);
             set(app.plot_handle_accx, 'XData', 1:N, 'YData', app.fullData.AccX);
             set(app.plot_handle_accy, 'XData', 1:N, 'YData', app.fullData.AccY);
             set(app.plot_handle_accz, 'XData', 1:N, 'YData', app.fullData.AccZ);
             set(app.plot_handle_pitch, 'XData', 1:N, 'YData', app.fullData.Pitch);
             set(app.plot_handle_roll, 'XData', 1:N, 'YData', app.fullData.Roll);
             set(app.plot_handle_yaw, 'XData', 1:N, 'YData', app.fullData.Yaw);
             set([app.UIAxes_accx, app.UIAxes_accy, app.UIAxes_accz, ...
                  app.UIAxes_pitch, app.UIAxes_roll, app.UIAxes_yaw], ...
                 'XLim', [1 N]);
             app.displayMode = 'full';
             fprintf('已显示全部数据，共 %d 点\n', N);
         end

         function [flag, value, success] = parseSingleData(app, data)
             success = false;
             flag = '';
             value = 0;
             try
                 flag = data(1);
                 valid_flags = ['X', 'Y', 'Z', 'p', 'r', 'y'];
                 if ~ismember(flag, valid_flags)
                     return;
                 end
                 if data(end) == 'L'
                     num_str = data(2:end-1);
                 else
                     num_str = data(2:end);
                 end
                 value = str2double(num_str);
                 if isnan(value)
                     return;
                 end
                 success = true;
             catch
             end
         end

         function parseMultipleData(app, combined_data)
             pattern = '([XYZpry])(-?\d+\.?\d*)L?';
             tokens = regexp(combined_data, pattern, 'tokens');
             if ~isempty(tokens)
                 for i = 1:length(tokens)
                     flag = tokens{i}{1};
                     value_str = tokens{i}{2};
                     value = str2double(value_str);
                     if ~isnan(value)
                         app.simplePlot(flag, value);
                     end
                 end
             end
         end
    end
    methods (Access = private)
        function simplePlot(app, flag, value)
            % 确保输入数值有效
            if ~isnumeric(value) || isempty(value) || ~isfinite(value)
                return;
            end

            % ========== 存储原始值（未校准）==========
            switch flag
                case 'X'
                    app.accx_raw = [value, app.accx_raw(1:end-1)];
                case 'Y'
                    app.accy_raw = [value, app.accy_raw(1:end-1)];
                case 'Z'
                    app.accz_raw = [value, app.accz_raw(1:end-1)];
                otherwise
                    % 角度不存储原始值（或可根据需要扩展）
            end

            % ========== 加速度零偏校准与Z轴显示修正 ==========
            switch flag
                case 'X'
                    value = value - app.accel_offset_x;
                case 'Y'
                    value = value - app.accel_offset_y;
                case 'Z'
                    value = value - app.accel_offset_z;
                    % 将修正后的Z值再减去1000，使静止水平时显示-1000 mg
                    value = value - 1000;
                otherwise
                    % 角度等其他数据不处理
            end

            try
                if isempty(flag) || length(flag) ~= 1
                    return;
                end

                % 滤波处理（使用修正后的value）
                filteredValue = value;
                if ~strcmp(app.filterType, '关闭')
                    filteredValue = app.applyFilter(flag, value);
                end

                % 根据 flag 选择图形对象和坐标轴
                switch flag
                    case 'X'
                        app.accx = [value, app.accx(1:end-1)];
                        app.accx_filtered = [filteredValue, app.accx_filtered(1:end-1)];
                        ax = app.UIAxes_accx;
                        color = [1 0 0];
                        if strcmp(app.filterType, '关闭')
                            title_text = sprintf('X轴加速度: %.0f mg', value);
                        else
                            title_text = sprintf('X轴加速度: %.0f mg (滤波: %.0f mg)', value, filteredValue);
                        end
                        mainLine = app.plot_handle_accx;
                        rawLine = app.plot_handle_accx_raw;
                    case 'Y'
                        app.accy = [value, app.accy(1:end-1)];
                        app.accy_filtered = [filteredValue, app.accy_filtered(1:end-1)];
                        ax = app.UIAxes_accy;
                        color = [0 1 0];
                        if strcmp(app.filterType, '关闭')
                            title_text = sprintf('Y轴加速度: %.0f mg', value);
                        else
                            title_text = sprintf('Y轴加速度: %.0f mg (滤波: %.0f mg)', value, filteredValue);
                        end
                        mainLine = app.plot_handle_accy;
                        rawLine = app.plot_handle_accy_raw;
                    case 'Z'
                        app.accz = [value, app.accz(1:end-1)];
                        app.accz_filtered = [filteredValue, app.accz_filtered(1:end-1)];
                        ax = app.UIAxes_accz;
                        color = [0 0 1];
                        if strcmp(app.filterType, '关闭')
                            title_text = sprintf('Z轴加速度: %.0f mg', value);
                        else
                            title_text = sprintf('Z轴加速度: %.0f mg (滤波: %.0f mg)', value, filteredValue);
                        end
                        mainLine = app.plot_handle_accz;
                        rawLine = app.plot_handle_accz_raw;
                    case 'p'
                        app.pitch = [value, app.pitch(1:end-1)];
                        app.pitch_filtered = [filteredValue, app.pitch_filtered(1:end-1)];
                        ax = app.UIAxes_pitch;
                        color = [1 0 1];
                        angle_val = value / 10;            % value 是 0.1° 单位，转为度
                        filtered_angle = filteredValue / 10; % 转为度
                        if strcmp(app.filterType, '关闭')
                            title_text = sprintf('俯仰角: %.1f°', angle_val);
                        else
                            title_text = sprintf('俯仰角: %.1f° (滤波: %.1f°)', angle_val, filtered_angle);
                        end
                        mainLine = app.plot_handle_pitch;
                        rawLine = app.plot_handle_pitch_raw;
                    case 'r'
                        app.roll = [value, app.roll(1:end-1)];
                        app.roll_filtered = [filteredValue, app.roll_filtered(1:end-1)];
                        ax = app.UIAxes_roll;
                        color = [0 1 1];
                        angle_val = value / 10;
                        filtered_angle = filteredValue / 10;
                        if strcmp(app.filterType, '关闭')
                            title_text = sprintf('横滚角: %.1f°', angle_val);
                        else
                            title_text = sprintf('横滚角: %.1f° (滤波: %.1f°)', angle_val, filtered_angle);
                        end
                        mainLine = app.plot_handle_roll;
                        rawLine = app.plot_handle_roll_raw;
                    case 'y'
                        app.yaw = [value, app.yaw(1:end-1)];
                        app.yaw_filtered = [filteredValue, app.yaw_filtered(1:end-1)];
                        ax = app.UIAxes_yaw;
                        color = [1 1 0];
                        angle_val = value / 10;
                        filtered_angle = filteredValue / 10;
                        if strcmp(app.filterType, '关闭')
                            title_text = sprintf('航向角: %.1f°', angle_val);
                        else
                            title_text = sprintf('航向角: %.1f° (滤波: %.1f°)', angle_val, filtered_angle);
                        end
                        mainLine = app.plot_handle_yaw;
                        rawLine = app.plot_handle_yaw_raw;
                    otherwise
                        return;
                end

                % ----- 更新主线条数据（不删除重建）-----
                xdata = 1:app.num;

                % 获取滤波后数据
                ydata = filteredData();
                ydata = double(ydata(:)');
                if length(ydata) ~= app.num
                    ydata = ydata(1:min(length(ydata), app.num));
                    if length(ydata) < app.num
                        ydata = [ydata, zeros(1, app.num - length(ydata))];
                    end
                end
                ydata(isnan(ydata) | isinf(ydata)) = 0;

                % 检查主线条句柄是否有效
                if isempty(mainLine) || ~isvalid(mainLine)
                    mainLine = plot(ax, xdata, ydata, 'Color', color, 'LineWidth', 1.5);
                else
                    set(mainLine, 'YData', ydata);
                end

                % 更新 app 中的句柄
                switch flag
                    case 'X', app.plot_handle_accx = mainLine;
                    case 'Y', app.plot_handle_accy = mainLine;
                    case 'Z', app.plot_handle_accz = mainLine;
                    case 'p', app.plot_handle_pitch = mainLine;
                    case 'r', app.plot_handle_roll = mainLine;
                    case 'y', app.plot_handle_yaw = mainLine;
                end

                % ----- 处理原始数据线条（如果启用滤波）-----
                if ~strcmp(app.filterType, '关闭')
                    ydata_raw = rawData();
                    ydata_raw = double(ydata_raw(:)');
                    if length(ydata_raw) ~= app.num
                        ydata_raw = ydata_raw(1:min(length(ydata_raw), app.num));
                        if length(ydata_raw) < app.num
                            ydata_raw = [ydata_raw, zeros(1, app.num - length(ydata_raw))];
                        end
                    end
                    ydata_raw(isnan(ydata_raw) | isinf(ydata_raw)) = 0;

                    if isempty(rawLine) || ~isvalid(rawLine)
                        newRawLine = plot(ax, xdata, ydata_raw, 'Color', [0.3 0.3 0.3], ...
                            'LineWidth', 1.5, 'LineStyle', ':');
                        newRawLine.Visible = 'on';
                        rawLine = newRawLine;
                    else
                        set(rawLine, 'YData', ydata_raw, 'Visible', 'on');
                    end

                    switch flag
                        case 'X', app.plot_handle_accx_raw = rawLine;
                        case 'Y', app.plot_handle_accy_raw = rawLine;
                        case 'Z', app.plot_handle_accz_raw = rawLine;
                        case 'p', app.plot_handle_pitch_raw = rawLine;
                        case 'r', app.plot_handle_roll_raw = rawLine;
                        case 'y', app.plot_handle_yaw_raw = rawLine;
                    end
                else
                    if ~isempty(rawLine) && isvalid(rawLine)
                        set(rawLine, 'Visible', 'off');
                    end
                end

                % ----- 标题更新（每10次）-----
                persistent titleUpdateCounter
                if isempty(titleUpdateCounter), titleUpdateCounter = 0; end
                titleUpdateCounter = titleUpdateCounter + 1;
                if mod(titleUpdateCounter, 10) == 0
                    title(ax, title_text);
                end

                % ----- 频谱数据累积 -----
                if flag == app.spectrumChannel
                    app.spectrumBuffer(app.spectrumBufferIdx) = value;
                    app.spectrumBufferIdx = app.spectrumBufferIdx + 1;
                    if app.spectrumBufferIdx > length(app.spectrumBuffer)
                        app.spectrumBufferIdx = 1;
                    end
                    if app.spectrumDataCount < length(app.spectrumBuffer)
                        app.spectrumDataCount = app.spectrumDataCount + 1;
                    end
                end

                % ----- 性能控制 -----
                persistent refreshInfo
                if isempty(refreshInfo)
                    refreshInfo.lastRefreshTime = tic;
                    refreshInfo.frameCount = 0;
                    refreshInfo.targetFPS = 30;
                    refreshInfo.frameInterval = 1 / refreshInfo.targetFPS;
                end
                refreshInfo.frameCount = refreshInfo.frameCount + 1;
                if toc(refreshInfo.lastRefreshTime) >= refreshInfo.frameInterval
                    drawnow limitrate nocallbacks;
                    refreshInfo.lastRefreshTime = tic;
                    if mod(refreshInfo.frameCount, 100) == 0
                        actualFPS = 100 / toc(refreshInfo.lastRefreshTime);
                        fprintf('绘图性能: %.1f FPS (目标: %.1f FPS)\n', actualFPS, refreshInfo.targetFPS);
                    end
                end

                % ----- 频谱更新（每0.3秒）-----
                if seconds(datetime('now') - app.lastSpectrumUpdate) > 0.3
                    updateSpectrum(app);
                    app.lastSpectrumUpdate = datetime('now');
                end

                % ----- 停止记录触发标志 -----
                if app.triggerStopFlag
                    app.stopRecordingMenuSelected([]);
                    app.triggerStopFlag = false;
                end

            catch ME
                fprintf('simplePlot 错误: %s\n', ME.message);
                fprintf('错误位置: %s (行号: %d)\n', ME.stack(1).name, ME.stack(1).line);
            end

            % ----- 辅助函数（必须放在函数末尾）-----
            function y = filteredData()
                switch flag
                    case 'X', y = app.accx_filtered;
                    case 'Y', y = app.accy_filtered;
                    case 'Z', y = app.accz_filtered;
                    case 'p', y = app.pitch_filtered;
                    case 'r', y = app.roll_filtered;
                    case 'y', y = app.yaw_filtered;
                    otherwise, y = [];
                end
                if isempty(y)
                    y = zeros(1, app.num);
                else
                    y = y(:)';
                    y(isnan(y) | isinf(y)) = 0;
                end
            end

            function y = rawData()
                switch flag
                    case 'X', y = app.accx;
                    case 'Y', y = app.accy;
                    case 'Z', y = app.accz;
                    case 'p', y = app.pitch;
                    case 'r', y = app.roll;
                    case 'y', y = app.yaw;
                    otherwise, y = [];
                end
                if isempty(y)
                    y = zeros(1, app.num);
                else
                    y = y(:)';
                    y(isnan(y) | isinf(y)) = 0;
                end
            end
        end
    end

    % Callbacks that handle component events
    methods (Access = private)

        % Code that executes after component creation
        function startupFcn(app)
            % 清除所有残留定时器（自动清理环境）
            allTimers = timerfindall;
            if ~isempty(allTimers)
                stop(allTimers);
                delete(allTimers);
            end
            app.Menu_3D.Visible = 'off';  % 隐藏菜单
            warning('off', 'MATLAB:handle_graphics:exceptions:SceneNode');
            app.performanceTimer = tic;
            com_list = serialportlist("all");
            app.SerialPortNums.Items = com_list;
            app.SerialBaud.Value = '460800';
            app.SerialStopBit.Value = '1';
            app.SerialParity.Value = "none";
            app.SerialSwitch.Value = '关闭';
            app.SerialState.Color = [0.5, 0.5, 0.5];
            app.num = 400;
            app.warningShown = false;
            app.accx = zeros(1, app.num);
            app.accy = zeros(1, app.num);
            app.accz = zeros(1, app.num);
            app.accx_raw = zeros(1, app.num);
            app.accy_raw = zeros(1, app.num);
            app.accz_raw = zeros(1, app.num);
            app.pitch = zeros(1, app.num);
            app.roll = zeros(1, app.num);
            app.yaw = zeros(1, app.num);
            app.accx_filtered = zeros(1, app.num);
            app.accy_filtered = zeros(1, app.num);
            app.accz_filtered = zeros(1, app.num);
            app.pitch_filtered = zeros(1, app.num);
            app.roll_filtered = zeros(1, app.num);
            app.yaw_filtered = zeros(1, app.num);
            app.plot_handle_accx = [];
            app.plot_handle_accy = [];
            app.plot_handle_accz = [];
            app.plot_handle_pitch = [];
            app.plot_handle_roll = [];
            app.plot_handle_yaw = [];
            app.plot_handle_accx_raw = [];
            app.plot_handle_accy_raw = [];
            app.plot_handle_accz_raw = [];
            app.plot_handle_pitch_raw = [];
            app.plot_handle_roll_raw = [];
            app.plot_handle_yaw_raw = [];
            app.recordStopTimer = [];
            app.brushHandle = [];
            app.lastAnalyzedSegment = [];
            app.spectrogramFigHandle = [];
            app.fig3D = [];
            app.patch3D = [];
            app.originalVertices3D = [];
            app.triggerStopFlag = false;
            app.isRecording = false;
            app.recordCounter = 0;
            app.maxRecordPoints = 100000;
            app.recordFilePrefix = 'MPU6050_';
            app.cacheSize = 2000;  % 适配100Hz高速采集
            app.pitch_zero = 0;
            app.roll_zero = 0;
            app.yaw_zero = 0;
            app.filterType = '关闭';
            app.filterStrength = 10;
            app.sampleRate = 100;
            app.filterStateAccX = struct();
            app.filterStateAccY = struct();
            app.filterStateAccZ = struct();
            app.filterStatePitch = struct();
            app.filterStateRoll = struct();
            app.filterStateYaw = struct();
            app.filterStateKFAdaptive_pitch = struct();
            app.filterStateKFAdaptive_roll = struct();
            app.filterStateKFAdaptive_yaw = struct();
            app.accBuffer = zeros(3, 20);
            app.accBufferIdx = 1;
            % 创建3D更新定时器（不启动，由菜单控制）
            app.timer3D = timer('ExecutionMode', 'fixedRate', ...
                'Period', 0.1, ...                 % 0.1秒更新一次，10Hz足够流畅
                'TimerFcn', @(src,evt) update3DTimerCallback(app));
            app.preprocessOptions = struct('detrend', false, 'demean', false, ...
                'bandpassEnable', false, 'bandpassLow', 5, 'bandpassHigh', 30);
            app.startRecording.MenuSelectedFcn = createCallbackFcn(app, @startRecordingMenuSelected, true);
            app.stopRecording.MenuSelectedFcn = createCallbackFcn(app, @stopRecordingMenuSelected, true);
            app.exportToMAT.MenuSelectedFcn = createCallbackFcn(app, @exportToMATMenuSelected, true);
            app.exportToCSV.MenuSelectedFcn = createCallbackFcn(app, @exportToCSVMenuSelected, true);
            app.exportToHDF5.MenuSelectedFcn = createCallbackFcn(app, @exportToHDF5MenuSelected, true);
            app.openRecordingSettings.MenuSelectedFcn = createCallbackFcn(app, @openRecordingSettingsMenuSelected, true);
            app.showDataRecordHelp.MenuSelectedFcn = createCallbackFcn(app, @showDataRecordHelpMenuSelected, true);
            app.Menu_3D.MenuSelectedFcn = createCallbackFcn(app, @show3DVisualization, true);
            app.Menu_3.MenuSelectedFcn = createCallbackFcn(app, @loadDataMenuSelected, true);
            app.Menu_5.MenuSelectedFcn = createCallbackFcn(app, @showFullData, true);
            app.Menu_6.MenuSelectedFcn = createCallbackFcn(app, @exitPlayback, true);
            app.Menu_7.MenuSelectedFcn = createCallbackFcn(app, @analyzeSelectedDataDialog, true);
            app.Menu_8.MenuSelectedFcn = createCallbackFcn(app, @showPreprocessDialog, true);
            % Menu_9 is a submenu, callbacks set in menu creation
            app.Menu_10.MenuSelectedFcn = createCallbackFcn(app, @testPeak, true);
            app.Menu_11.MenuSelectedFcn = createCallbackFcn(app, @showSpectrogram, true);
            app.Menu_12.MenuSelectedFcn = createCallbackFcn(app, @generateReport, true);
            app.stopRecording.Enable = 'off';
            app.initializeCharts();
            app.spectrumBuffer = zeros(1, 512);
            app.spectrumBufferIdx = 1;
            app.spectrumChannel = 'X';
            app.lastSpectrumUpdate = datetime('now');
            app.spectrumPlotHandle = line(app.UIAxes, NaN, NaN, 'Color', [0 0.4470 0.7410], 'LineWidth', 1.5);
            xlabel(app.UIAxes, '频率 (Hz)', 'FontSize', 10);
            ylabel(app.UIAxes, '幅值 (dB)', 'FontSize', 10);
            title(app.UIAxes, '实时频谱', 'FontSize', 12);
            grid(app.UIAxes, 'on');
            app.FilterTypeDropDown_2.ValueChangedFcn = createCallbackFcn(app, @SpectrumChannelChanged, true);
            app.Button.ButtonPushedFcn = createCallbackFcn(app, @ButtonPushed, true);
            assignin('base', 'hApp', app);
            fprintf('MPU6050上位机初始化完成\n');
            % === 新增：初始化数据缓冲区和绘图定时器 ===
            app.dataBuffer = DataBuffer(10000);  % 100Hz下100秒缓冲
            app.startTime = datetime('now');
            
            app.plotTimer = timer('ExecutionMode', 'fixedRate', ...
                'Period', 0.033, ...  % ~30 FPS 刷新率
                'TimerFcn', @app.plotTimerCallback);
            start(app.plotTimer);
        end

        % Value changed function: SerialSwitch
        function SerialSwitchValueChanged(app, event)
            app.serial_refresh();
        end

        % Value changed function: FilterTypeDropDown
        function FilterTypeDropDownValueChanged(app, event)

            value = app.FilterTypeDropDown.Value;
            app.filterType = value;

            value = app.FilterTypeDropDown.Value;
            app.filterType = value;

            % === 插件式滤波：根据选择实例化对应的滤波器对象 ===
            switch value
                case '移动平均滤波'
                    app.filterEngine = filter.MovingAverage(app.filterStrength);
                case '巴特沃斯低通滤波'
                    app.filterEngine = [];   % 暂时未实现插件化，沿用旧逻辑
                case '中值滤波'
                    app.filterEngine = [];
                case '指数加权移动平均'
                    app.filterEngine = [];
                case '互补滤波'
                    app.filterEngine = [];
                case '自适应卡尔曼滤波'
                    app.filterEngine = [];
                case '关闭'
                    app.filterEngine = [];
                otherwise
                    app.filterEngine = [];
            end
            % ===================================================

            % 以下为原有的滑块范围和标签更新逻辑，保持不变
            switch value
                case '移动平均滤波', app.HzLabel.Text = '窗口大小'; app.FilterStrengthsSlider.Limits = [1 100]; app.FilterStrengthsSlider.Value = 10;
                case '巴特沃斯低通滤波', app.HzLabel.Text = '截止频率(Hz)'; app.FilterStrengthsSlider.Limits = [0.1 25]; app.FilterStrengthsSlider.Value = 5;
                case '中值滤波', app.HzLabel.Text = '窗口大小'; app.FilterStrengthsSlider.Limits = [3 31]; app.FilterStrengthsSlider.Value = 5;
                case '指数加权移动平均', app.HzLabel.Text = '平滑系数(0-100)'; app.FilterStrengthsSlider.Limits = [1 100]; app.FilterStrengthsSlider.Value = 30;
                case '互补滤波', app.HzLabel.Text = '融合系数(0-100)'; app.FilterStrengthsSlider.Limits = [1 100]; app.FilterStrengthsSlider.Value = 98;
                case '关闭', app.HzLabel.Text = '滤波强度/Hz';
            end
            app.resetFilterStates();
            fprintf('滤波类型已切换为: %s\n', value);
        end

    
        % Value changed function: FilterStrengthsSlider
        function FilterStrengthsSliderValueChanged(app, event)
            value = app.FilterStrengthsSlider.Value;
            app.filterStrength = value;
            switch app.filterType
                case '移动平均滤波', fprintf('移动平均窗口大小: %d\n', round(value));
                case '巴特沃斯低通滤波', fprintf('截止频率: %.1f Hz\n', value);
                case '中值滤波', fprintf('中值滤波窗口大小: %d\n', round(value));
                case '指数加权移动平均', fprintf('平滑系数: %.1f\n', value/100);
                case '互补滤波', fprintf('融合系数: %.1f\n', value/100);
            end
        end

        function resetFilterStates(app)
            app.filterStateAccX = struct();
            app.filterStateAccY = struct();
            app.filterStateAccZ = struct();
            app.filterStatePitch = struct();
            app.filterStateRoll = struct();
            app.filterStateYaw = struct();
            if ~isempty(app.accx)
                app.accx_filtered = zeros(1, app.num);
                app.accy_filtered = zeros(1, app.num);
                app.accz_filtered = zeros(1, app.num);
                app.pitch_filtered = zeros(1, app.num);
                app.roll_filtered = zeros(1, app.num);
                app.yaw_filtered = zeros(1, app.num);
            end
            fprintf('滤波状态已重置\n');
        end

        % Button pushed function: Button
        function ButtonPushed(app, event)
            newFreq = app.HzEditField.Value;
            if isempty(app.SerialObject) || ~isvalid(app.SerialObject)
                uialert(app.UIFigure, '请先打开串口！', '错误');
                return;
            end
            cmd = sprintf('S%dL\r\n', round(newFreq));
            try
                writeline(app.SerialObject, cmd);
                app.sampleRate = newFreq;          % 更新内部采样率
                fprintf('已发送采样率命令: %s', cmd);

                % === 新增：清空频谱缓冲，强制重新计算 ===
                app.spectrumBuffer(:) = 0;          % 清空缓冲区
                app.spectrumBufferIdx = 1;
                app.spectrumDataCount = 0;
                updateSpectrum(app);                % 立即刷新频谱图
            catch ME
                uialert(app.UIFigure, ['发送失败: ' ME.message], '错误');
            end
        end

        % Button pushed function: ResetAttitudeButton
        function ResetAttitudeButtonPushed(app, event)
            % 检查是否有有效角度数据
            if isempty(app.pitch) || isempty(app.roll) || isempty(app.yaw)
                return;
            end

            % 获取当前最新角度值（单位：0.1°）
            current_pitch_tenth = app.pitch(1);
            current_roll_tenth  = app.roll(1);
            current_yaw_tenth   = app.yaw(1);

            % 转换为度数用于显示和基准
            current_pitch_deg = current_pitch_tenth / 10;
            current_roll_deg  = current_roll_tenth  / 10;
            current_yaw_deg   = current_yaw_tenth   / 10;

            % 记录归零基准（度数）
            app.pitch_zero = current_pitch_deg;
            app.roll_zero  = current_roll_deg;
            app.yaw_zero   = current_yaw_deg;

            % 更新原始角度数组（减去 0.1° 单位的当前值）
            app.pitch = app.pitch - current_pitch_tenth;
            app.roll  = app.roll  - current_roll_tenth;
            app.yaw   = app.yaw   - current_yaw_tenth;

            % 同时更新滤波后的角度（如果存在）
            if ~isempty(app.pitch_filtered)
                app.pitch_filtered = app.pitch_filtered - current_pitch_tenth;
                app.roll_filtered  = app.roll_filtered  - current_roll_tenth;
                app.yaw_filtered   = app.yaw_filtered   - current_yaw_tenth;
            end

            % 更新图形线条
            set(app.plot_handle_pitch, 'YData', app.pitch);
            set(app.plot_handle_roll,  'YData', app.roll);
            set(app.plot_handle_yaw,   'YData', app.yaw);

            if ~strcmp(app.filterType, '关闭')
                set(app.plot_handle_pitch_raw, 'YData', app.pitch);
                set(app.plot_handle_roll_raw,  'YData', app.roll);
                set(app.plot_handle_yaw_raw,   'YData', app.yaw);
            end

            % 调整坐标轴 Y 范围，使全部数据可见（添加适当边距）
            if ~isempty(app.pitch)
                ylim(app.UIAxes_pitch, [min(app.pitch)-10, max(app.pitch)+10]);
            end
            if ~isempty(app.roll)
                ylim(app.UIAxes_roll,  [min(app.roll)-10,  max(app.roll)+10]);
            end
            if ~isempty(app.yaw)
                ylim(app.UIAxes_yaw,   [min(app.yaw)-10,   max(app.yaw)+10]);
            end

            % 更新标题，显示归零基准（度数）
            title(app.UIAxes_pitch, sprintf('俯仰角 (已归零, 基准=%.1f°)', current_pitch_deg));
            title(app.UIAxes_roll,  sprintf('横滚角 (已归零, 基准=%.1f°)', current_roll_deg));
            title(app.UIAxes_yaw,   sprintf('航向角 (已归零, 基准=%.1f°)', current_yaw_deg));

            uialert(app.UIFigure, '姿态已归零，当前角度均设为0°', '姿态归零', 'Icon', 'success');
            fprintf('姿态归零: 俯仰=%.1f°, 横滚=%.1f°, 航向=%.1f°\n', current_pitch_deg, current_roll_deg, current_yaw_deg);
        end

        % Button pushed function: CalibrateButton
        function CalibrateButtonPushed(app, event)
            % 确保串口已打开
            if isempty(app.SerialObject) || ~isvalid(app.SerialObject)
                uialert(app.UIFigure, '请先打开串口并确保传感器静止！', '错误');
                return;
            end

            uialert(app.UIFigure, '正在采集校准数据，请保持传感器静止...', '校准中', 'Icon', 'info');

            % 采集原始数据（使用未校准的原始数组）
            samples_x = zeros(1, app.calibration_samples);
            samples_y = zeros(1, app.calibration_samples);
            samples_z = zeros(1, app.calibration_samples);
            for i = 1:app.calibration_samples
                pause(0.04);                     % 等待新数据（假设25Hz采样率）
                samples_x(i) = app.accx_raw(1);  % 取原始值
                samples_y(i) = app.accy_raw(1);
                samples_z(i) = app.accz_raw(1);
            end

            % 计算偏移量
            app.accel_offset_x = mean(samples_x);
            app.accel_offset_y = mean(samples_y);
            app.accel_offset_z = mean(samples_z);

            % 显示结果
            msg = sprintf('校准完成\nX偏移: %.1f mg\nY偏移: %.1f mg\nZ偏移: %.1f mg', ...
                app.accel_offset_x, app.accel_offset_y, app.accel_offset_z);
            uialert(app.UIFigure, msg, '校准成功', 'Icon', 'success');
            fprintf('校准值: X=%.2f, Y=%.2f, Z=%.2f\n', app.accel_offset_x, app.accel_offset_y, app.accel_offset_z);
        end

        % Close request function: UIFigure
        function UIFigureCloseRequest(app, event)
            if ~isempty(app.plotTimer) && isvalid(app.plotTimer)
                stop(app.plotTimer);
                delete(app.plotTimer);
            end
            if ~isempty(app.timer3D) && isvalid(app.timer3D)
                stop(app.timer3D);
                delete(app.timer3D);
            end
            delete(app.UIFigure);
        end
    end

    % Component initialization
    methods (Access = private)

        % Create UIFigure and components
        function createComponents(app)

            % Create UIFigure and hide until all components are created
            app.UIFigure = uifigure('Visible', 'off');
            app.UIFigure.Position = [100 100 1035 933];
            app.UIFigure.Name = 'MATLAB App';
            app.UIFigure.CloseRequestFcn = createCallbackFcn(app, @UIFigureCloseRequest, true);
            app.UIFigure.ThemeChangedFcn = createCallbackFcn(app, @UIFigureCloseRequest, true);

            % Create dataRecording
            app.dataRecording = uimenu(app.UIFigure);
            app.dataRecording.Text = '数据记录';

            % Create startRecording
            app.startRecording = uimenu(app.dataRecording);
            app.startRecording.Text = '开始记录';

            % Create stopRecording
            app.stopRecording = uimenu(app.dataRecording);
            app.stopRecording.Text = '停止记录';

            % Create exportToMAT
            app.exportToMAT = uimenu(app.dataRecording);
            app.exportToMAT.Text = '导出到MAT文件';

            % Create exportToCSV
            app.exportToCSV = uimenu(app.dataRecording);
            app.exportToCSV.Text = '导出到CSV文件';

            % Create exportToHDF5
            app.exportToHDF5 = uimenu(app.dataRecording);
            app.exportToHDF5.Text = '导出到HDF5文件';

            % Create openRecordingSettings
            app.openRecordingSettings = uimenu(app.dataRecording);
            app.openRecordingSettings.Text = '记录设置';

            % Create showDataRecordHelp
            app.showDataRecordHelp = uimenu(app.dataRecording);
            app.showDataRecordHelp.Text = '数据记录帮助';

            % Create Menu
            app.Menu = uimenu(app.UIFigure);
            app.Menu.Text = '分析工具';

            % Create Menu_3
            app.Menu_3 = uimenu(app.Menu);
            app.Menu_3.Text = '加载数据文件（导入）';

            % Create Menu_4
            app.Menu_4 = uimenu(app.Menu);
            app.Menu_4.Text = '回放控制';

            % Create Menu_5
            app.Menu_5 = uimenu(app.Menu_4);
            app.Menu_5.Text = '显示全部数据';

            % Create Menu_6
            app.Menu_6 = uimenu(app.Menu_4);
            app.Menu_6.Text = '退出回放';

            % Create Menu_7
            app.Menu_7 = uimenu(app.Menu_4);
            app.Menu_7.Text = '分析选中段';

            % Create Menu_8
            app.Menu_8 = uimenu(app.Menu);
            app.Menu_8.Text = '预处理设置';

            % Create Menu_9 (模态分析子菜单)
            app.Menu_9 = uimenu(app.Menu);
            app.Menu_9.Text = '模态分析';

            app.Menu_9a = uimenu(app.Menu_9);
            app.Menu_9a.Text = 'FDD 模态识别';
            app.Menu_9a.MenuSelectedFcn = createCallbackFcn(app, @modalFDD, true);

            app.Menu_9b = uimenu(app.Menu_9);
            app.Menu_9b.Text = '半功率带宽阻尼';
            app.Menu_9b.MenuSelectedFcn = createCallbackFcn(app, @modalHalfPower, true);

            app.Menu_9c = uimenu(app.Menu_9);
            app.Menu_9c.Text = '3D振型可视化';
            app.Menu_9c.MenuSelectedFcn = createCallbackFcn(app, @modalModeShape, true);

            app.Menu_9d = uimenu(app.Menu_9);
            app.Menu_9d.Text = 'MAC矩阵验证';
            app.Menu_9d.MenuSelectedFcn = createCallbackFcn(app, @modalMAC, true);

            % Create Menu_10
            app.Menu_10 = uimenu(app.Menu);
            app.Menu_10.Text = '测试峰值';

            % Create Menu_11
            app.Menu_11 = uimenu(app.Menu);
            app.Menu_11.Text = '时频图';

            % Create Menu_12
            app.Menu_12 = uimenu(app.Menu);
            app.Menu_12.Text = '生成报告';

            % Create Menu_3D
            app.Menu_3D = uimenu(app.UIFigure);
            app.Menu_3D.Text = '3D姿态可视化';

            % Create UIAxes_accx
            app.UIAxes_accx = uiaxes(app.UIFigure);
            title(app.UIAxes_accx, 'X轴加速度')
            ylabel(app.UIAxes_accx, 'Y')
            zlabel(app.UIAxes_accx, 'Z')
            app.UIAxes_accx.XLim = [0 400];
            app.UIAxes_accx.YLim = [-2500 2500];
            colormap(app.UIAxes_accx, 'autumn')
            app.UIAxes_accx.Position = [272 698 745 145];

            % Create UIAxes_accy
            app.UIAxes_accy = uiaxes(app.UIFigure);
            title(app.UIAxes_accy, 'Y轴加速度')
            ylabel(app.UIAxes_accy, 'Y')
            zlabel(app.UIAxes_accy, 'Z')
            app.UIAxes_accy.XLim = [0 400];
            app.UIAxes_accy.YLim = [-2500 2500];
            colormap(app.UIAxes_accy, 'autumn')
            app.UIAxes_accy.Position = [272 546 745 145];

            % Create UIAxes_accz
            app.UIAxes_accz = uiaxes(app.UIFigure);
            title(app.UIAxes_accz, 'Z轴加速度')
            xlabel(app.UIAxes_accz, 't')
            ylabel(app.UIAxes_accz, 'Y')
            zlabel(app.UIAxes_accz, 'Z')
            app.UIAxes_accz.XLim = [0 400];
            app.UIAxes_accz.YLim = [-3500 1500];
            colormap(app.UIAxes_accz, 'autumn')
            app.UIAxes_accz.Position = [272 400 746 145];

            % Create UIAxes_pitch
            app.UIAxes_pitch = uiaxes(app.UIFigure);
            title(app.UIAxes_pitch, '俯仰角 pitch')
            ylabel(app.UIAxes_pitch, 'Y')
            zlabel(app.UIAxes_pitch, 'Z')
            app.UIAxes_pitch.XLim = [0 400];
            app.UIAxes_pitch.YLim = [-360 360];
            colormap(app.UIAxes_pitch, 'autumn')
            app.UIAxes_pitch.Position = [352 271 665 130];

            % Create UIAxes_roll
            app.UIAxes_roll = uiaxes(app.UIFigure);
            title(app.UIAxes_roll, '横滚角 roll')
            ylabel(app.UIAxes_roll, 'Y')
            zlabel(app.UIAxes_roll, 'Z')
            app.UIAxes_roll.XLim = [0 400];
            app.UIAxes_roll.YLim = [-360 360];
            colormap(app.UIAxes_roll, 'autumn')
            app.UIAxes_roll.Position = [352 139 666 133];

            % Create UIAxes_yaw
            app.UIAxes_yaw = uiaxes(app.UIFigure);
            title(app.UIAxes_yaw, '航向角 yaw')
            xlabel(app.UIAxes_yaw, 't')
            ylabel(app.UIAxes_yaw, 'Y')
            zlabel(app.UIAxes_yaw, 'Z')
            app.UIAxes_yaw.XLim = [0 400];
            app.UIAxes_yaw.YLim = [-360 360];
            colormap(app.UIAxes_yaw, 'autumn')
            app.UIAxes_yaw.Position = [352 14 665 126];

            % Create UIAxes
            app.UIAxes = uiaxes(app.UIFigure);
            title(app.UIAxes, '实时频谱')
            xlabel(app.UIAxes, '频率 (Hz)')
            ylabel(app.UIAxes, '幅值 (dB）')
            zlabel(app.UIAxes, 'Z')
            app.UIAxes.XLim = [0 50];
            app.UIAxes.XGrid = 'on';
            app.UIAxes.YGrid = 'on';
            app.UIAxes.Position = [11 45 312 185];

            % Create Label_Project
            app.Label_Project = uilabel(app.UIFigure);
            app.Label_Project.FontSize = 36;
            app.Label_Project.Position = [381 874 276 47];
            app.Label_Project.Text = 'MPU6050上位机';

            % Create Label_8
            app.Label_8 = uilabel(app.UIFigure);
            app.Label_8.FontSize = 24;
            app.Label_8.Position = [111 864 101 31];
            app.Label_8.Text = '串口配置';

            % Create Label_9
            app.Label_9 = uilabel(app.UIFigure);
            app.Label_9.FontSize = 24;
            app.Label_9.Position = [116 516 101 31];
            app.Label_9.Text = '滤波控制';

            % Create Button
            app.Button = uibutton(app.UIFigure, 'push');
            app.Button.ButtonPushedFcn = createCallbackFcn(app, @ButtonPushed, true);
            app.Button.Position = [212 480 54 22];
            app.Button.Text = '应用';

            % Create Label_11
            app.Label_11 = uilabel(app.UIFigure);
            app.Label_11.FontSize = 24;
            app.Label_11.Position = [116 330 101 31];
            app.Label_11.Text = '频谱分析';

            % Create Label_4
            app.Label_4 = uilabel(app.UIFigure);
            app.Label_4.HorizontalAlignment = 'center';
            app.Label_4.Position = [116 599 17 22];
            app.Label_4.Text = '';

            % Create SerialSwitch
            app.SerialSwitch = uiswitch(app.UIFigure, 'slider');
            app.SerialSwitch.Items = {'关闭', '打开'};
            app.SerialSwitch.ValueChangedFcn = createCallbackFcn(app, @SerialSwitchValueChanged, true);
            app.SerialSwitch.Position = [105 600 45 20];
            app.SerialSwitch.Value = '关闭';

            % Create Label_5
            app.Label_5 = uilabel(app.UIFigure);
            app.Label_5.HorizontalAlignment = 'right';
            app.Label_5.Position = [188 599 25 22];
            app.Label_5.Text = '';

            % Create SerialState
            app.SerialState = uilamp(app.UIFigure);
            app.SerialState.Position = [208 600 20 20];
            app.SerialState.Color = [0.149 0.149 0.149];

            % Create DropDown_2Label
            app.DropDown_2Label = uilabel(app.UIFigure);
            app.DropDown_2Label.HorizontalAlignment = 'center';
            app.DropDown_2Label.FontSize = 16;
            app.DropDown_2Label.Position = [75 767 53 22];
            app.DropDown_2Label.Text = '波特率';

            % Create SerialBaud
            app.SerialBaud = uidropdown(app.UIFigure);
            app.SerialBaud.Items = {'2400', '4800', '9600', '19200', '38400', '57600', '115200', '128000', '460800', '921600'};
            app.SerialBaud.Position = [136 766 100 25];
            app.SerialBaud.Value = '460800';

            % Create Label_6
            app.Label_6 = uilabel(app.UIFigure);
            app.Label_6.HorizontalAlignment = 'center';
            app.Label_6.FontSize = 16;
            app.Label_6.Position = [75 725 53 22];
            app.Label_6.Text = '数据位';

            % Create SerialDataWidth
            app.SerialDataWidth = uidropdown(app.UIFigure);
            app.SerialDataWidth.Items = {'5', '6', '7', '8'};
            app.SerialDataWidth.Position = [136 724 100 25];
            app.SerialDataWidth.Value = '8';

            % Create DropDown_3Label
            app.DropDown_3Label = uilabel(app.UIFigure);
            app.DropDown_3Label.HorizontalAlignment = 'center';
            app.DropDown_3Label.FontSize = 16;
            app.DropDown_3Label.Position = [75 684 53 22];
            app.DropDown_3Label.Text = '停止位';

            % Create SerialStopBit
            app.SerialStopBit = uidropdown(app.UIFigure);
            app.SerialStopBit.Items = {'1', '1.5', '2'};
            app.SerialStopBit.Position = [136 682 100 25];
            app.SerialStopBit.Value = '1';

            % Create Label_7
            app.Label_7 = uilabel(app.UIFigure);
            app.Label_7.HorizontalAlignment = 'center';
            app.Label_7.FontSize = 16;
            app.Label_7.Position = [75 807 53 22];
            app.Label_7.Text = '串口号';

            % Create SerialPortNums
            app.SerialPortNums = uidropdown(app.UIFigure);
            app.SerialPortNums.Position = [136 805 100 25];

            % Create DropDown_4Label
            app.DropDown_4Label = uilabel(app.UIFigure);
            app.DropDown_4Label.HorizontalAlignment = 'center';
            app.DropDown_4Label.FontSize = 16;
            app.DropDown_4Label.Position = [75 639 53 22];
            app.DropDown_4Label.Text = '校验位';

            % Create SerialParity
            app.SerialParity = uidropdown(app.UIFigure);
            app.SerialParity.Items = {'none', 'odd', 'even'};
            app.SerialParity.Position = [136 637 100 25];
            app.SerialParity.Value = 'none';

            % Create Label_10
            app.Label_10 = uilabel(app.UIFigure);
            app.Label_10.HorizontalAlignment = 'right';
            app.Label_10.Position = [38 440 89 22];
            app.Label_10.Text = '滤波算法选择器';

            % Create FilterTypeDropDown
            app.FilterTypeDropDown = uidropdown(app.UIFigure);
            app.FilterTypeDropDown.Items = {'关闭', '移动平均滤波', '巴特沃斯低通滤波', '互补滤波', '中值滤波', '指数加权移动平均', '自适应卡尔曼滤波'};
            app.FilterTypeDropDown.ValueChangedFcn = createCallbackFcn(app, @FilterTypeDropDownValueChanged, true);
            app.FilterTypeDropDown.Position = [142 440 139 22];
            app.FilterTypeDropDown.Value = '关闭';

            % Create HzLabel
            app.HzLabel = uilabel(app.UIFigure);
            app.HzLabel.HorizontalAlignment = 'right';
            app.HzLabel.Position = [40 398 71 22];
            app.HzLabel.Text = '滤波强度/Hz';

            % Create FilterStrengthsSlider
            app.FilterStrengthsSlider = uislider(app.UIFigure);
            app.FilterStrengthsSlider.ValueChangedFcn = createCallbackFcn(app, @FilterStrengthsSliderValueChanged, true);
            app.FilterStrengthsSlider.Position = [133 407 150 3];

            % Create HzEditFieldLabel
            app.HzEditFieldLabel = uilabel(app.UIFigure);
            app.HzEditFieldLabel.HorizontalAlignment = 'right';
            app.HzEditFieldLabel.Position = [49 480 59 22];
            app.HzEditFieldLabel.Text = '采样率/Hz';

            % Create HzEditField
            app.HzEditField = uieditfield(app.UIFigure, 'numeric');
            app.HzEditField.Position = [137 479 63 23];
            app.HzEditField.Value = 100;
            app.HzEditField.Limits = [1 200];

            % Create Label_12
            app.Label_12 = uilabel(app.UIFigure);
            app.Label_12.HorizontalAlignment = 'right';
            app.Label_12.Position = [49 291 53 22];
            app.Label_12.Text = '分析通道';

            % Create FilterTypeDropDown_2
            app.FilterTypeDropDown_2 = uidropdown(app.UIFigure);
            app.FilterTypeDropDown_2.Items = {'X轴加速度', 'Y轴加速度', 'Z轴加速度', '俯仰角', '横滚角', '航向角'};
            app.FilterTypeDropDown_2.Position = [132 291 89 22];
            app.FilterTypeDropDown_2.Value = 'X轴加速度';

            % Create Label_13
            app.Label_13 = uilabel(app.UIFigure);
            app.Label_13.HorizontalAlignment = 'right';
            app.Label_13.Position = [49 250 53 22];
            app.Label_13.Text = '显示类型';

            % Create FilterTypeDropDown_3
            app.FilterTypeDropDown_3 = uidropdown(app.UIFigure);
            app.FilterTypeDropDown_3.Items = {'幅值谱(dB) ', '功率谱密度（dB/Hz）'};
            app.FilterTypeDropDown_3.Position = [133 250 113 22];
            app.FilterTypeDropDown_3.Value = '幅值谱(dB) ';

            % Create CalibrateButton
            app.CalibrateButton = uibutton(app.UIFigure, 'push');
            app.CalibrateButton.ButtonPushedFcn = createCallbackFcn(app, @CalibrateButtonPushed, true);
            app.CalibrateButton.Position = [50 559 84 22];
            app.CalibrateButton.Text = '校准加速度';

            % Create ResetAttitudeButton
            app.ResetAttitudeButton = uibutton(app.UIFigure, 'push');
            app.ResetAttitudeButton.ButtonPushedFcn = createCallbackFcn(app, @ResetAttitudeButtonPushed, true);
            app.ResetAttitudeButton.Position = [162 559 84 22];
            app.ResetAttitudeButton.Text = '姿态归零';

            % Show the figure after all components are created
            app.UIFigure.Visible = 'on';
        end
    end

    % App creation and deletion
    methods (Access = public)

        % Construct app
        function app = app3_exported

            % Create UIFigure and components
            createComponents(app)

            % Register the app with App Designer
            registerApp(app, app.UIFigure)

            % Execute the startup function
            runStartupFcn(app, @startupFcn)

            if nargout == 0
                clear app
            end
        end

        % Code that executes before app deletion
        function delete(app)

            % Delete UIFigure when app is deleted
            delete(app.UIFigure)
        end
    end
end