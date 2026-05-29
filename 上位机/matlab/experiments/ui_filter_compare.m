function ui_filter_compare()
    %% ui_filter_compare  滤波对比分析 GUI (Python FilterCompareDialog 对应)
    %
    % 功能:
    %   - 加载数据 (MAT/CSV)
    %   - 批量测试多种滤波器
    %   - RMSE/SNR 对比
    %   - 可视化结果
    %
    % 使用方法:
    %   >> ui_filter_compare

    % ── 创建 GUI ──
    fig = figure('Name', '滤波对比分析', 'NumberTitle', 'off', ...
        'Position', [200 200 1000 650], 'MenuBar', 'none', 'ToolBar', 'figure');

    main_grid = uigridlayout(fig, [2, 1], 'RowHeight', {40, '1x'}, 'Padding', [10 10 10 10]);

    % ── 控制面板 ──
    ctrl = uipanel(main_grid, 'Title', '控制');
    ctrl_grid = uigridlayout(ctrl, [1, 6], 'Padding', [5 5 5 5]);

    btn_load = uibutton(ctrl_grid, 'Text', '加载数据', ...
        'ButtonPushedFcn', @(~,~) loadData());
    btn_run = uibutton(ctrl_grid, 'Text', '运行对比', ...
        'ButtonPushedFcn', @(~,~) runComparison());
    btn_plot = uibutton(ctrl_grid, 'Text', '绘 图', ...
        'ButtonPushedFcn', @(~,~) plotResults());

    lbl_fs = uilabel(ctrl_grid, 'Text', '采样率:');
    edt_fs = uieditfield(ctrl_grid, 'numeric', 'Value', 100, 'Limits', [1, 10000]);

    % ── 结果显示面板 ──
    res_panel = uipanel(main_grid, 'Title', '对比结果');
    res_grid = uigridlayout(res_panel, [2, 1], 'RowHeight', {'1x', 150});

    ax = uiaxes(res_grid);
    title(ax, '滤波效果对比'); xlabel(ax, '样本点'); ylabel(ax, '幅值');
    grid(ax, 'on'); hold(ax, 'on');

    txt_result = uitextarea(res_grid, 'Value', '就绪 — 请加载数据并运行对比', ...
        'Editable', 'off', 'FontName', 'Consolas');

    % ── 数据状态 ──
    raw_data = [];
    results = [];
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
                        raw_data = val(:);
                        break;
                    end
                end
            else
                T = readtable(fullpath);
                raw_data = table2array(T(:, 1));
            end

            if ~isempty(raw_data) && length(raw_data) > 50
                loaded = true;
                result_str = sprintf('已加载: %s\n数据点数: %d\n', file, length(raw_data));
                n_plot = min(500, length(raw_data));
                plot(ax, 1:n_plot, raw_data(1:n_plot), 'k-', 'LineWidth', 0.8);
                legend(ax, '原始数据', 'Location', 'best');
                txt_result.Value = result_str;
            end
        catch ME
            errordlg(sprintf('加载失败: %s', ME.message));
        end
    end

    % ── 运行对比 ──
    function runComparison()
        if ~loaded || isempty(raw_data)
            warndlg('请先加载数据');
            return;
        end

        fs = edt_fs.Value;
        results = analysis.FilterComparison.run(raw_data, fs);

        % 显示结果表格
        txt = sprintf('%-20s %-10s %-10s %-12s\n', '滤波器', 'RMSE', 'SNR(dB)', '耗时(ms)');
        txt = [txt, sprintf('%s\n', repmat('-', 55, 1))];
        for i = 1:length(results)
            txt = sprintf('%s%-20s %-10.3f %-10.1f %-12.3f\n', txt, ...
                results(i).name, results(i).rmse, results(i).snr, results(i).time_ms);
        end
        txt_result.Value = txt;

        % 画前 3 个最佳滤波器
        cla(ax);
        n_plot = min(500, length(raw_data));
        plot(ax, 1:n_plot, raw_data(1:n_plot), 'k-', 'LineWidth', 0.8);
        colors = lines(min(3, length(results)));
        for i = 1:min(3, length(results))
            plot(ax, 1:n_plot, results(i).filtered(1:n_plot), ...
                '-', 'Color', colors(i, :), 'LineWidth', 1.2);
        end
        leg_text = ['原始'; {results(1:min(3,end)).name}'];
        legend(ax, leg_text, 'Location', 'best');
    end

    % ── 绘图 ──
    function plotResults()
        if isempty(results)
            warndlg('请先运行对比');
            return;
        end
        analysis.FilterComparison.plotResults(raw_data, results, 6);
    end

    fprintf('[OK] 滤波对比 GUI 已启动\n');
end
