function ui_spectral_analysis()
    %% ui_spectral_analysis  频谱分析 GUI (Python SpectrogramDialog 对应)
    %
    % 功能:
    %   - FFT 幅值谱
    %   - 自动峰值检测
    %   - 频谱图 (Spectrogram)
    %   - Welch 功率谱密度
    %
    % 使用方法:
    %   >> ui_spectral_analysis

    % ── 创建 GUI ──
    fig = figure('Name', '频谱分析', 'NumberTitle', 'off', ...
        'Position', [200 200 1000 650], 'MenuBar', 'none', 'ToolBar', 'figure');

    main_grid = uigridlayout(fig, [2, 1], 'RowHeight', {40, '1x'}, 'Padding', [10 10 10 10]);

    % ── 控制面板 ──
    ctrl = uipanel(main_grid, 'Title', '控制');
    ctrl_grid = uigridlayout(ctrl, [1, 8], 'Padding', [5 5 5 5]);

    btn_load = uibutton(ctrl_grid, 'Text', '加载数据', ...
        'ButtonPushedFcn', @(~,~) loadData());
    btn_fft = uibutton(ctrl_grid, 'Text', 'FFT', ...
        'ButtonPushedFcn', @(~,~) plotFFT());
    btn_spec = uibutton(ctrl_grid, 'Text', '频谱图', ...
        'ButtonPushedFcn', @(~,~) plotSpectrogram());
    btn_welch = uibutton(ctrl_grid, 'Text', 'Welch PSD', ...
        'ButtonPushedFcn', @(~,~) plotWelch());

    lbl_fs = uilabel(ctrl_grid, 'Text', '采样率:');
    edt_fs = uieditfield(ctrl_grid, 'numeric', 'Value', 100, 'Limits', [1, 10000]);

    lbl_nfft = uilabel(ctrl_grid, 'Text', 'NFFT:');
    edt_nfft = uieditfield(ctrl_grid, 'numeric', 'Value', 1024, 'Limits', [32, 65536]);

    % ── 结果显示面板 ──
    res_panel = uipanel(main_grid, 'Title', '结果');
    res_grid = uigridlayout(res_panel, [2, 1], 'RowHeight', {'1x', 100});

    % Tabbed display
    tab_group = uitabgroup(res_grid);
    tab_fft = uitab(tab_group, 'Title', 'FFT 幅值谱');
    ax_fft = uiaxes(tab_fft); grid(ax_fft, 'on'); hold(ax_fft, 'on');
    title(ax_fft, 'FFT 幅值谱'); xlabel(ax_fft, '频率 (Hz)'); ylabel(ax_fft, '幅值');

    tab_spec = uitab(tab_group, 'Title', '频谱图');
    ax_spec = uiaxes(tab_spec); hold(ax_spec, 'on');
    title(ax_spec, '短时傅里叶变换'); xlabel(ax_spec, '时间 (s)'); ylabel(ax_spec, '频率 (Hz)');

    tab_welch = uitab(tab_group, 'Title', 'Welch PSD');
    ax_welch = uiaxes(tab_welch); grid(ax_welch, 'on'); hold(ax_welch, 'on');
    title(ax_welch, 'Welch 功率谱密度'); xlabel(ax_welch, '频率 (Hz)'); ylabel(ax_welch, 'PSD (dB)');

    % 峰值信息
    txt_peaks = uitextarea(res_grid, 'Value', '峰值信息将显示在此处', ...
        'Editable', 'off', 'FontName', 'Consolas');

    % ── 数据状态 ──
    data = [];
    loaded = false;

    % ── 加载数据 ──
    function loadData()
        [file, path] = uigetfile({'*.mat;*.csv', '数据文件 (*.mat, *.csv)'}, '选择数据文件');
        if isequal(file, 0), return; end

        fullpath = fullfile(path, file);
        try
            [~, ~, ext] = fileparts(file);
            if strcmpi(ext, '.mat')
                d = load(fullpath);
                f = fieldnames(d);
                for i = 1:length(f)
                    val = d.(f{i});
                    if isnumeric(val) && ~isscalar(val) && length(val) > 50
                        data = val(:);
                        break;
                    end
                end
            else
                T = readtable(fullpath);
                data = table2array(T(:, 1));
            end
            if ~isempty(data)
                loaded = true;
                txt_peaks.Value = sprintf('已加载: %s\n数据点数: %d\n', file, length(data));
            end
        catch ME
            errordlg(sprintf('加载失败: %s', ME.message));
        end
    end

    % ── FFT ──
    function plotFFT()
        if ~loaded, warndlg('请先加载数据'); return; end
        fs = edt_fs.Value;
        [f, mag] = analysis.Spectral.fft(data, fs);
        peaks = analysis.Spectral.peakDetection(f, mag, 'MinHeight', 0.02);

        cla(ax_fft);
        plot(ax_fft, f, mag, 'b-', 'LineWidth', 1.5);
        if ~isempty(peaks)
            peak_freqs = [peaks.freq];
            peak_mags = [peaks.mag];
            scatter(ax_fft, peak_freqs, peak_mags, 60, 'r', 'filled');
            % 标注
            for i = 1:length(peaks)
                text(ax_fft, peaks(i).freq, peaks(i).mag*1.1, ...
                    sprintf('%.1f Hz', peaks(i).freq), ...
                    'HorizontalAlignment', 'center', 'FontSize', 9);
            end

            info = '检测到峰值:\n';
            for i = 1:length(peaks)
                info = sprintf('%s  %.1f Hz (幅值=%.3f)\n', info, ...
                    peaks(i).freq, peaks(i).mag);
            end
            txt_peaks.Value = info;
        else
            txt_peaks.Value = '未检测到显著峰值';
        end
        legend(ax_fft, 'FFT 幅值谱', '峰值', 'Location', 'best');
    end

    % ── 频谱图 ──
    function plotSpectrogram()
        if ~loaded, warndlg('请先加载数据'); return; end
        fs = edt_fs.Value;
        nfft = edt_nfft.Value;
        nperseg = min(nfft, round(length(data) / 8));

        [f, t, Sxx] = analysis.Spectral.spectrogram(data, fs, ...
            'Nperseg', nperseg, 'Nfft', nfft);

        cla(ax_spec);
        imagesc(ax_spec, t, f, Sxx);
        axis(ax_spec, 'xy');
        colormap(ax_spec, 'jet');
        colorbar(ax_spec);

        info = sprintf('频谱图: %d x %d 点\n频率范围: 0-%.0f Hz\n时间范围: 0-%.1f s', ...
            size(Sxx, 1), size(Sxx, 2), fs/2, t(end));
        txt_peaks.Value = info;
    end

    % ── Welch PSD ──
    function plotWelch()
        if ~loaded, warndlg('请先加载数据'); return; end
        fs = edt_fs.Value;
        [f, psd] = analysis.Spectral.welchPsd(data, fs);

        cla(ax_welch);
        plot(ax_welch, f, psd, 'b-', 'LineWidth', 1.5);
        legend(ax_welch, 'PSD', 'Location', 'best');

        info = sprintf('Welch PSD: %d 个频率点\n频率范围: 0-%.0f Hz', length(f), fs/2);
        txt_peaks.Value = info;
    end

    fprintf('[OK] 频谱分析 GUI 已启动\n');
end
