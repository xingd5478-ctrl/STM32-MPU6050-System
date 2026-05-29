function ui_allan_analysis()
    %% ui_allan_analysis  Allan 方差分析 GUI (Python AllanDialog 对应)
    %
    % 功能:
    %   - 加载数据文件 (MAT/CSV)
    %   - 计算 Allan 方差
    %   - 识别噪声参数 (ARW, BI, RRW)
    %   - 优化卡尔曼 R/Q 参数
    %   - 导出结果
    %
    % 使用方法:
    %   >> ui_allan_analysis

    % ── 创建 GUI ──
    fig = figure('Name', 'Allan 方差分析', 'NumberTitle', 'off', ...
        'Position', [200 200 900 600], 'MenuBar', 'none', ...
        'ToolBar', 'figure');

    % 主面板
    main_layout = uigridlayout(fig, [2, 1], 'RowHeight', {40, '1x'}, 'Padding', [10 10 10 10]);

    % ── 控制面板 ──
    control_panel = uipanel(main_layout, 'Title', '控制面板');
    ctrl_grid = uigridlayout(control_panel, [1, 8], 'Padding', [5 5 5 5]);

    btn_load = uibutton(ctrl_grid, 'Text', '加载数据', ...
        'ButtonPushedFcn', @(~,~) loadData());
    btn_run = uibutton(ctrl_grid, 'Text', '运行分析', ...
        'ButtonPushedFcn', @(~,~) runAnalysis());
    btn_plot = uibutton(ctrl_grid, 'Text', '绘 图', ...
        'ButtonPushedFcn', @(~,~) plotResults());
    btn_export = uibutton(ctrl_grid, 'Text', '导出结果', ...
        'ButtonPushedFcn', @(~,~) exportResults());

    lbl_fs = uilabel(ctrl_grid, 'Text', '采样率(Hz):');
    edt_fs = uieditfield(ctrl_grid, 'numeric', 'Value', 100, ...
        'Limits', [1 10000]);

    lbl_ch = uilabel(ctrl_grid, 'Text', '通道:');
    edt_ch = uieditfield(ctrl_grid, 'text', 'Value', 'GyroZ');

    % ── 结果显示面板 ──
    result_panel = uipanel(main_layout, 'Title', '分析结果');
    res_grid = uigridlayout(result_panel, [2, 1], 'RowHeight', {'1x', 120});

    % 图表
    ax = uiaxes(res_grid);
    title(ax, 'Allan 方差'); xlabel(ax, '\tau (s)'); ylabel(ax, '\sigma(\tau)');
    set(ax, 'XScale', 'log', 'YScale', 'log'); grid(ax, 'on'); hold(ax, 'on');

    % 结果文本
    txt_result = uitextarea(res_grid, 'Value', '就绪 — 请加载数据并运行分析', ...
        'Editable', 'off', 'FontName', 'Consolas');

    % ── 数据状态 ──
    data = [];
    result = [];
    loaded = false;

    % ── 加载数据 ──
    function loadData()
        [file, path] = uigetfile({'*.mat;*.csv', '数据文件 (*.mat, *.csv)'}, '选择数据文件');
        if isequal(file, 0), return; end

        fullpath = fullfile(path, file);
        [~, ~, ext] = fileparts(file);

        try
            if strcmpi(ext, '.mat')
                loaded_data = load(fullpath);
                % 自动识别陀螺数据字段
                fields = fieldnames(loaded_data);
                found = false;
                for i = 1:length(fields)
                    f = fields{i};
                    if contains(lower(f), {'gyro', 'gz', 'omega', 'ang'})
                        val = loaded_data.(f);
                        if isnumeric(val) && ~isscalar(val)
                            data = val(:);
                            found = true;
                            break;
                        end
                    end
                end
                if ~found
                    % 取第一个数值向量
                    for i = 1:length(fields)
                        val = loaded_data.(f);
                        if isnumeric(val) && ~isscalar(val)
                            data = val(:);
                            found = true;
                            break;
                        end
                    end
                end
            else
                T = readtable(fullpath);
                data = table2array(T(:, 1));
            end

            if ~isempty(data) && length(data) > 100
                loaded = true;
                txt_result.Value = sprintf('已加载: %s\n数据点数: %d\n', file, length(data));
            else
                errordlg('数据不足 (需要 >100 点)');
            end
        catch ME
            errordlg(sprintf('加载失败: %s', ME.message));
        end
    end

    % ── 运行分析 ──
    function runAnalysis()
        if ~loaded || isempty(data)
            warndlg('请先加载数据');
            return;
        end

        fs = edt_fs.Value;
        result = analysis.AllanVariance.run(data, fs);

        % 更新文本结果
        txt = sprintf('噪声参数分析结果:\n');
        txt = sprintf('%s  角度随机游走 N = %.4f  °/√h\n', txt, result.params.angle_random_walk);
        txt = sprintf('%s  零偏不稳定性 B = %.4e  °/s\n', txt, result.params.bias_instability);
        if isfield(result.params, 'rate_random_walk') && ~isnan(result.params.rate_random_walk)
            txt = sprintf('%s  速率随机游走 K = %.4e  (°/s)/√h\n', txt, result.params.rate_random_walk);
        end
        txt = sprintf('%s\n优化卡尔曼参数:\n', txt);
        txt = sprintf('%s  R (测量噪声) = %.4e\n', txt, result.R_opt);
        txt = sprintf('%s  Q (过程噪声) = %.4e\n', txt, result.Q_opt);
        txt_result.Value = txt;

        % 绘图
        loglog(ax, result.tau, result.adev, 'b-', 'LineWidth', 2);
        legend(ax, 'Allan 标准差', 'Location', 'best');
        txt_result.Value = [txt_result.Value; sprintf('\n分析完成!')];
    end

    % ── 绘图 ──
    function plotResults()
        if isempty(result)
            warndlg('请先运行分析');
            return;
        end
        figure('Name', 'Allan 方差分析');
        loglog(result.tau, result.adev, 'b-', 'LineWidth', 2);
        xlabel('\tau (s)'); ylabel('\sigma(\tau)');
        title('Allan 方差分析'); grid on;
        legend('Allan 标准差', 'Location', 'best');
    end

    % ── 导出结果 ──
    function exportResults()
        if isempty(result)
            warndlg('无结果可导出');
            return;
        end
        [file, path] = uiputfile('*.mat', '保存分析结果', 'allan_results.mat');
        if isequal(file, 0), return; end
        save(fullfile(path, file), '-struct', 'result');
        msgbox(sprintf('结果已保存: %s', fullfile(path, file)));
    end

    fprintf('[OK] Allan 方差分析 GUI 已启动\n');
end
