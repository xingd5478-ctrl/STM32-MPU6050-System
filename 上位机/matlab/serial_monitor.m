function serial_monitor(com_port, baud_rate)
    %% serial_monitor  MPU6050 串口实时数据监控 (MATLAB 版)
    %
    % 集成 Python 主程序的所有核心功能:
    %   - 串口连接与帧解析
    %   - 融合流水线 (校准 + Madgwick)
    %   - 实时滤波 (8种滤波器可选)
    %   - 实时波形显示 (加速度/角度/陀螺)
    %   - 频谱分析 (FFT + 峰值检测)
    %   - CSV 数据记录
    %   - CLI 命令发送
    %
    % 使用方法:
    %   serial_monitor           % 使用默认参数
    %   serial_monitor('COM8')   % 指定串口
    %   serial_monitor('COM8', 460800)  % 指定串口和波特率
    %
    % 注意: 需要 Instrument Control Toolbox

    % ── 参数 ──
    if nargin < 1, com_port = 'COM8'; end
    if nargin < 2, baud_rate = 460800; end

    FS = 100;           % 期望采样率 (Hz)
    BUFFER_SIZE = 6000; % 显示缓冲区大小
    PLOT_WINDOW = 10;   % 显示时间窗口 (秒)

    % ── 状态变量 ──
    running = false;
    buffer = zeros(9, BUFFER_SIZE);
    buffer_idx = 1;
    buffer_count = 0;
    frame_count = 0;
    error_count = 0;
    dropped = 0;
    last_seq = -1;
    start_time = now;

    % ── 对象 ──
    pipeline = fusion.FusionPipeline();
    filter_mgr = filter.FilterManager('关闭', 6);  % 6 个传感器通道
    recorder = [];

    % ── 创建图形 ──
    fig = figure('Name', sprintf('MPU6050 串口监控 - %s @ %d', com_port, baud_rate), ...
        'NumberTitle', 'off', 'Position', [50 50 1200 700], ...
        'KeyPressFcn', @keyCallback, ...
        'CloseRequestFcn', @(~,~) cleanup());

    % 波形显示
    subplot(3,2,1); h_ax = gca; title('加速度 (mg)'); hold on; grid on;
    h_accel(1) = plot(h_ax, nan, 'r-', 'DisplayName', 'AX');
    h_accel(2) = plot(h_ax, nan, 'g-', 'DisplayName', 'AY');
    h_accel(3) = plot(h_ax, nan, 'b-', 'DisplayName', 'AZ');
    legend(h_ax, 'Location', 'northwest'); ylabel('mg');

    subplot(3,2,3); h_ar = gca; title('角度 (°)'); hold on; grid on;
    h_angle(1) = plot(h_ar, nan, 'r-', 'DisplayName', 'Pitch');
    h_angle(2) = plot(h_ar, nan, 'g-', 'DisplayName', 'Roll');
    h_angle(3) = plot(h_ar, nan, 'b-', 'DisplayName', 'Yaw');
    legend(h_ar, 'Location', 'northwest'); ylabel('°');

    subplot(3,2,5); h_gr = gca; title('角速度 (°/s)'); hold on; grid on;
    h_gyro(1) = plot(h_gr, nan, 'm-', 'DisplayName', 'GX');
    h_gyro(2) = plot(h_gr, nan, 'c-', 'DisplayName', 'GY');
    h_gyro(3) = plot(h_gr, nan, 'y-', 'DisplayName', 'GZ');
    legend(h_gr, 'Location', 'northwest'); ylabel('°/s'); xlabel('时间 (s)');

    % 频谱
    subplot(3,2,2); h_spec = gca; title('频谱分析'); hold on; grid on;
    h_spec_curve = plot(h_spec, nan, 'r-', 'LineWidth', 1.5);
    xlabel('频率 (Hz)'); ylabel('幅值 (dB)');

    % 状态信息
    subplot(3,2,4); axis off;
    h_status = text(0, 0.5, '', 'FontName', 'Consolas', 'FontSize', 11);
    set(gca, 'XLim', [0 1], 'YLim', [0 1]);

    % 控制面板 (用 uicontrol)
    subplot(3,2,6); axis off;
    delete(findall(fig, 'Type', 'uicontrol'));

    % 滤波器选择
    uicontrol('Style', 'text', 'String', '滤波:', 'Position', [20 20 40 20]);
    h_filter = uicontrol('Style', 'popupmenu', ...
        'String', Config.FILTER_TYPES, 'Value', 1, ...
        'Position', [60 20 120 22], ...
        'Callback', @(~,~) changeFilter());

    % 记录按钮
    h_rec = uicontrol('Style', 'pushbutton', 'String', '开始记录', ...
        'Position', [200 20 80 25], ...
        'Callback', @(~,~) toggleRecording());

    % CLI 输入
    uicontrol('Style', 'text', 'String', 'CLI:', 'Position', [300 20 30 20]);
    h_cli = uicontrol('Style', 'edit', 'String', '', ...
        'Position', [330 20 100 22], ...
        'Callback', @(~,~) sendCommand());

    h_cli_send = uicontrol('Style', 'pushbutton', 'String', '发送', ...
        'Position', [435 20 50 25], ...
        'Callback', @(~,~) sendCommand());

    % ── 定时器 ──
    plot_timer = timer('ExecutionMode', 'fixedRate', 'Period', 0.033, ...  % ~30 FPS
        'TimerFcn', @(~,~) updatePlots());

    status_timer = timer('ExecutionMode', 'fixedRate', 'Period', 1.0, ...
        'TimerFcn', @(~,~) updateStatus());

    % ── 串口 ──
    try
        s = serialport(com_port, baud_rate, 'Timeout', 0.001);
        configureTerminator(s, "LF");
        flush(s);
        running = true;
        fprintf('[OK] 串口 %s @ %d 已连接\n', com_port, baud_rate);
    catch ME
        errordlg(sprintf('无法打开串口 %s: %s', com_port, ME.message));
        return;
    end

    % ── 数据读取回调 ──
    configureCallback(s, "byte", 30, @(~,~) onDataReceived());

    % 缓冲区
    read_buffer = [];

    % ── 数据接收回调 ──
    function onDataReceived()
        if ~running, return; end
        try
            n = s.NumBytesAvailable;
            if n == 0, return; end
            chunk = read(s, n, 'uint8');
            read_buffer = [read_buffer; chunk(:)];

            while length(read_buffer) >= 2
                % 检测帧头
                if read_buffer(1) == 0xAA && read_buffer(2) == 0x55
                    frame_len = 30;
                elseif read_buffer(1) == 0xAA && read_buffer(2) == 0xDD
                    frame_len = 20;
                else
                    read_buffer(1) = [];
                    continue;
                end

                if length(read_buffer) < frame_len, break; end

                frame_bytes = read_buffer(1:frame_len);
                read_buffer(1:frame_len) = [];

                % 解析帧
                result = protocol.FrameParser.parse(frame_bytes);
                if isempty(result)
                    error_count = error_count + 1;
                    continue;
                end

                % 丢帧检测
                if last_seq >= 0
                    expected = mod(last_seq + 1, 32768);
                    if result.seq ~= expected
                        dropped = dropped + 1;
                    end
                end
                last_seq = result.seq;

                % 处理不同帧类型
                switch result.type
                    case 'quat_accel'
                        [roll, pitch, yaw] = protocol.Quaternion.toEuler(result.q);
                        [ax_mg, ay_mg, az_mg] = protocol.FrameParser.accelToMg(result.accel_raw);
                        raw = [ax_mg, ay_mg, az_mg, pitch, roll, yaw, 0, 0, 0];
                        has_gyro = false;

                    case 'raw_6axis'
                        fusion_result = pipeline.process(result.accel_raw, result.gyro_raw, ...
                            round((now - start_time) * 86400 * 1000));
                        pitch = fusion_result.pitch;
                        roll = fusion_result.roll;
                        yaw = fusion_result.yaw;
                        ax_mg = fusion_result.accel_mg;
                        gyro_dps = fusion_result.gyro_dps;
                        raw = [ax_mg(1), ax_mg(2), ax_mg(3), pitch, roll, yaw, ...
                               gyro_dps(1), gyro_dps(2), gyro_dps(3)];
                        has_gyro = true;
                    otherwise
                        continue;
                end

                frame_count = frame_count + 1;

                % ── 滤波 ──
                filtered = zeros(1, 9);
                for ch = 1:6
                    filtered(ch) = filter_mgr.apply(ch, raw(ch));
                end
                filtered(7:9) = raw(7:9);  % 陀螺直通

                % ── 入缓冲 ──
                t = (now - start_time) * 86400;
                buffer(:, buffer_idx) = filtered(:);
                buffer_idx = mod(buffer_idx, BUFFER_SIZE) + 1;
                buffer_count = min(buffer_count + 1, BUFFER_SIZE);

                % ── 记录 ──
                if ~isempty(recorder) && recorder.isRecording
                    recorder.write(t, result.seq, raw, filtered);
                end

                % ── 回传 ACK ──
                try
                    write(s, uint8(0xA5), 'uint8');
                catch
                end
            end
        catch ME
            fprintf('[错误] 数据接收: %s\n', ME.message);
        end
    end

    % ── 更新波形 ──
    function updatePlots()
        if buffer_count < 2, return; end

        n = min(buffer_count, BUFFER_SIZE);
        if buffer_count < BUFFER_SIZE
            data = buffer(:, 1:buffer_count);
            t_all = (0:buffer_count-1) * (1/FS);
        else
            idx = mod((buffer_idx - n:buffer_idx - 1) - 1, BUFFER_SIZE) + 1;
            data = buffer(:, idx);
            t_all = (0:n-1) * (1/FS);
        end

        t_disp = t_all - t_all(end);  % 相对时间

        % ── 加速度 ──
        for i = 1:3
            set(h_accel(i), 'XData', t_disp, 'YData', data(i, :));
        end
        xlim(h_ax, [-PLOT_WINDOW, 0]);
        autoYLim(h_ax, data(1:3, :), 0.15);

        % ── 角度 ──
        for i = 1:3
            set(h_angle(i), 'XData', t_disp, 'YData', data(3+i, :));
        end
        xlim(h_ar, [-PLOT_WINDOW, 0]);
        autoYLim(h_ar, data(4:6, :), 0.15);

        % ── 陀螺 ──
        for i = 1:3
            set(h_gyro(i), 'XData', t_disp, 'YData', data(6+i, :));
        end
        xlim(h_gr, [-PLOT_WINDOW, 0]);
        autoYLim(h_gr, data(7:9, :), 0.2);

        drawnow limitrate;
    end

    % ── 自适应 Y 轴缩放 ──
    function autoYLim(ax, chan_data, margin)
        yvals = chan_data(:);
        yvals = yvals(isfinite(yvals));
        if length(yvals) < 2, return; end
        ymin = min(yvals); ymax = max(yvals);
        yr = ymax - ymin;
        if yr < 0.01, yr = 1; end  % 防止平坦信号时范围过小
        pad = yr * margin;
        new_ylim = [ymin - pad, ymax + pad];
        cur = get(ax, 'YLim');
        % 仅在范围显著变化时更新，避免抖动
        if new_ylim(1) < cur(1) * 0.85 || new_ylim(2) > cur(2) * 1.15
            set(ax, 'YLim', new_ylim);
        end
    end

    % ── 更新状态 ──
    function updateStatus()
        if ~running, return; end
        elapsed = (now - start_time) * 86400;
        fps = frame_count / elapsed;

        calib_str = '完成';
        if ~isempty(pipeline) && isa(pipeline, 'fusion.FusionPipeline') ...
           && ~pipeline.isCalibrated()
            calib_str = '校准中';
        end

        filter_name = Config.FILTER_TYPES{h_filter.Value};
        drop_rate = 0;
        if frame_count > 100
            drop_rate = dropped / frame_count * 100;
        end
        throughput = frame_count * 30;  % ~30B/帧 估计
        status_str = sprintf([ ...
            '状态: 已连接 (%.0f s)\n', ...
            '帧数: %d  |  帧率: %.0f FPS  |  丢帧率: %.1f%%\n', ...
            '速率: %.1f KB/s  |  掉帧: %d  |  错误: %d\n', ...
            '滤波: %s  |  校准: %s'], ...
            elapsed, frame_count, fps, drop_rate, ...
            throughput/1024, dropped, error_count, ...
            filter_name, calib_str);

        if ~isempty(recorder) && recorder.isRecording
            status_str = sprintf('%s\n\n记录中: %d 点', status_str, recorder.pointCount);
        end

        set(h_status, 'String', status_str);
    end

    % ── 切换滤波器 ──
    function changeFilter()
        names = Config.FILTER_TYPES;
        filter_mgr.changeFilter(names{h_filter.Value});
        fprintf('[CMD] 滤波切换: %s\n', names{h_filter.Value});
    end

    % ── 记录控制 ──
    function toggleRecording()
        if isempty(recorder) || ~recorder.isRecording
            recorder = CsvRecorder('recordings');
            path = recorder.start();
            set(h_rec, 'String', '停止记录', 'BackgroundColor', [1 0.5 0.5]);
            fprintf('[REC] 开始记录: %s\n', path);
        else
            [path, count] = recorder.stop();
            set(h_rec, 'String', '开始记录', 'BackgroundColor', [0.9 0.9 0.9]);
            fprintf('[REC] 停止记录: %s (%d 点)\n', path, count);
        end
    end

    % ── CLI 命令 ──
    function sendCommand()
        cmd = get(h_cli, 'String');
        if isempty(cmd), return; end
        try
            write(s, [cmd, newline], 'char');
            fprintf('[CLI] > %s\n', cmd);
            set(h_cli, 'String', '');
            pause(0.3);
            total_resp = '';
            for retry = 1:5
                if s.NumBytesAvailable > 0
                    total_resp = [total_resp, read(s, s.NumBytesAvailable, 'char')];
                end
                pause(0.1);
            end
            if ~isempty(total_resp)
                fprintf('[CLI] < %s\n', strtrim(total_resp));
            end
        catch ME
            fprintf('[CLI] 发送失败: %s\n', ME.message);
        end
    end

    % ── 键盘快捷键 ──
    function keyCallback(~, event)
        switch event.Key
            case 'r'
                toggleRecording();
        end
    end

    % ── 清理 ──
    function cleanup()
        fprintf('\n[关闭] 清理资源...\n');
        running = false;
        stop(plot_timer); delete(plot_timer);
        stop(status_timer); delete(status_timer);
        try
            if ~isempty(recorder) && recorder.isRecording
                recorder.stop();
            end
            if exist('s', 'var')
                delete(s);
            end
        catch
        end
        fprintf('[关闭] 完成\n');
        delete(fig);
    end

    % ── 启动定时器 ──
    start(plot_timer);
    start(status_timer);
    fprintf('[OK] 实时监控已启动\n');
    fprintf('  快捷键: R=开始/停止记录\n');
    fprintf('  关闭窗口即可断开串口\n');
end
