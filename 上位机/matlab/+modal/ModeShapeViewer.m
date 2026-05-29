classdef ModeShapeViewer < handle
    % 3D振型可视化与动画
    %
    % 基于节点坐标和单元连接，以动画形式展示结构模态振型
    %
    % 使用方法:
    %   viewer = modal.ModeShapeViewer(nodes, elements, 'Beam');
    %   viewer.addMode(freq, modeShape, 'Label', '1阶弯曲');
    %   viewer.show(1);  % 动画显示第1阶模态

    properties
        nodes              % 节点坐标 [Nnode x 3]
        elements           % 单元连接 [Nelem x 2] (起始节点, 终止节点)
        elementType = 'Beam'  % 单元类型
        modes = struct([])    % 模态信息: freq, shape, label
        currentMode = 0       % 当前显示的模态索引
        animationSpeed = 1.0  % 动画速度倍率
        scaleFactor = 1.0     % 振型变形缩放因子
    end

    properties (Access = private)
        figHandle            % 图形窗口句柄
        axisHandle           % 坐标轴句柄
        undeformedLine       % 未变形结构线条
        deformedLine         % 变形结构线条
        nodeMarkers          % 节点标记
        animTimer            % 动画定时器
        animAngle = 0        % 当前动画相位角
        colorUndeformed = [0.5 0.5 0.5]  % 未变形颜色
        colorDeformed = [0.85 0.33 0.10] % 变形颜色
        freqLabel            % 频率显示标签
        modeLabel            % 模态阶次标签
        timeLabel            % 时间标签
        isPlaying = false    % 动画是否播放中
        slider              % 速度滑块
    end

    methods
        function obj = ModeShapeViewer(nodes, elements, varargin)
            % 构造函数
            %   nodes:    [Nnode x 3] 节点坐标
            %   elements: [Nelem x 2] 单元连接（节点索引，从1开始）
            p = inputParser;
            addParameter(p, 'Type', 'Beam', @ischar);
            addParameter(p, 'FigureTitle', '3D 模态振型', @ischar);
            addParameter(p, 'ScaleFactor', 0.3, @isnumeric);
            addParameter(p, 'Visible', true, @islogical);
            parse(p, varargin{:});

            obj.nodes = nodes;
            obj.elements = elements;
            obj.elementType = p.Results.Type;
            obj.scaleFactor = p.Results.ScaleFactor;
            obj.modes = struct('freq', {}, 'shape', {}, 'label', {});

            if p.Results.Visible
                obj.createFigure(p.Results.FigureTitle);
            end
        end

        function addMode(obj, freq, modeShape, varargin)
            % 添加一阶模态
            %   freq:      固有频率 (Hz)
            %   modeShape: [Nnode*3 x 1] 或 [Nnode x 3] 位移振型
            %              对于[Nnode x 3], 每行是(x,y,z)位移
            p = inputParser;
            addParameter(p, 'Label', sprintf('%.2f Hz', freq), @ischar);
            parse(p, varargin{:});

            n = length(obj.modes) + 1;
            obj.modes(n).freq = freq;
            obj.modes(n).label = p.Results.Label;

            % 统一为 [Nnode*3 x 1] 列向量
            if numel(modeShape) == size(obj.nodes, 1) * 3
                obj.modes(n).shape = modeShape(:);
            elseif size(modeShape, 2) == 3
                obj.modes(n).shape = modeShape(:);
            else
                error('振型维度不匹配: 节点数 %d, 振型长度 %d', ...
                    size(obj.nodes,1), numel(modeShape));
            end

            % 归一化
            obj.modes(n).shape = obj.modes(n).shape / max(abs(obj.modes(n).shape));
        end

        function setScale(obj, scale)
            % 设置振型变形缩放因子
            obj.scaleFactor = max(0.01, scale);
            if obj.currentMode > 0
                obj.updateVisualization();
            end
        end

        function show(obj, modeIdx)
            % 显示并动画播放指定模态
            if modeIdx < 1 || modeIdx > length(obj.modes)
                warning('模态索引超出范围 (1-%d)', length(obj.modes));
                return;
            end

            obj.currentMode = modeIdx;
            obj.animAngle = 0;

            if isempty(obj.figHandle) || ~isvalid(obj.figHandle)
                obj.createFigure('3D 模态振型');
            end

            figure(obj.figHandle);
            obj.updateVisualization();
            obj.startAnimation();
        end

        function play(obj)
            % 继续播放动画
            if ~obj.isPlaying && ~isempty(obj.animTimer) && isvalid(obj.animTimer)
                start(obj.animTimer);
                obj.isPlaying = true;
            end
        end

        function pause(obj)
            % 暂停动画
            if obj.isPlaying && ~isempty(obj.animTimer) && isvalid(obj.animTimer)
                stop(obj.animTimer);
                obj.isPlaying = false;
            end
        end

        function togglePlay(obj)
            if obj.isPlaying
                obj.pause();
            else
                obj.play();
            end
        end

        function delete(obj)
            % 清理资源
            obj.stopAnimation();
            if ~isempty(obj.figHandle) && isvalid(obj.figHandle)
                delete(obj.figHandle);
            end
        end

        function exportGIF(obj, filename, modeIdx, varargin)
            % 导出GIF动画
            p = inputParser;
            addParameter(p, 'Duration', 3, @isnumeric);
            addParameter(p, 'FPS', 20, @isnumeric);
            parse(p, varargin{:});

            if nargin < 3 || isempty(modeIdx)
                modeIdx = obj.currentMode;
            end
            if modeIdx < 1
                warning('请先选择一阶模态');
                return;
            end

            obj.currentMode = modeIdx;
            obj.animAngle = 0;

            fig = figure('Position', [100 100 800 600], 'Visible', 'on');
            ax = axes(fig);
            obj.setupAxes(ax);

            n_frames = round(p.Results.Duration * p.Results.FPS);
            angle_step = 2*pi / n_frames;

            for frame = 1:n_frames
                obj.animAngle = (frame-1) * angle_step;
                obj.drawFrame(ax, modeIdx);

                [im, map] = rgb2ind(frame2im(getframe(fig)), 256);
                if frame == 1
                    imwrite(im, map, filename, 'gif', ...
                        'LoopCount', Inf, 'DelayTime', 1/p.Results.FPS);
                else
                    imwrite(im, map, filename, 'gif', ...
                        'WriteMode', 'append', 'DelayTime', 1/p.Results.FPS);
                end
            end

            close(fig);
            fprintf('GIF已导出: %s\n', filename);
        end
    end

    methods (Access = private)
        function createFigure(obj, titleStr)
            % 创建主窗口
            obj.figHandle = figure('Name', titleStr, ...
                'NumberTitle', 'off', ...
                'Position', [100 100 900 650], ...
                'CloseRequestFcn', @(~,~) obj.closeFigure(), ...
                'KeyPressFcn', @(~,e) obj.keyCallback(e));

            % 主坐标轴
            obj.axisHandle = axes('Parent', obj.figHandle, ...
                'Position', [0.08 0.12 0.85 0.82]);
            obj.setupAxes(obj.axisHandle);

            % 控制面板
            obj.createControls();
        end

        function setupAxes(obj, ax)
            axes(ax);
            cla(ax);
            hold(ax, 'on');
            grid(ax, 'on');
            axis(ax, 'equal');
            xlabel(ax, 'X'); ylabel(ax, 'Y'); zlabel(ax, 'Z');
            title(ax, '结构模态振型', 'FontSize', 14);

            % 计算结构包围盒
            bbox = [min(obj.nodes); max(obj.nodes)];
            center = mean(bbox, 1);
            range_val = max(diff(bbox)) / 2 + 0.5;
            xlim(ax, center(1) + [-range_val range_val]);
            ylim(ax, center(2) + [-range_val range_val]);
            zlim(ax, center(3) + [-range_val range_val]);

            view(ax, 3);
            rotate3d(ax, 'on');
        end

        function createControls(obj)
            % 创建UI控制

            % 模态选择下拉
            n = length(obj.modes);
            if n > 0
                modeLabels = arrayfun(@(m) sprintf('模态 %d: %s', ...
                    find(obj.modes == m), m.label), obj.modes, ...
                    'UniformOutput', true);
                % 构建下拉选项
                modeLabels = cell(n, 1);
                for i = 1:n
                    modeLabels{i} = sprintf('阶次 %d: %s (%.2f Hz)', ...
                        i, obj.modes(i).label, obj.modes(i).freq);
                end

                uicontrol('Parent', obj.figHandle, 'Style', 'text', ...
                    'String', '模态:', ...
                    'Position', [20 15 50 20], 'HorizontalAlignment', 'right');

                obj.slider = uicontrol('Parent', obj.figHandle, 'Style', 'popupmenu', ...
                    'String', modeLabels, ...
                    'Value', min(obj.currentMode, 1), ...
                    'Position', [75 15 250 22], ...
                    'Callback', @(~,~) obj.modeSelectionChanged());
            end

            % 缩放滑块
            uicontrol('Parent', obj.figHandle, 'Style', 'text', ...
                'String', '变形缩放:', ...
                'Position', [340 15 70 20], 'HorizontalAlignment', 'right');

            uicontrol('Parent', obj.figHandle, 'Style', 'slider', ...
                'Min', 0.05, 'Max', 2.0, 'Value', obj.scaleFactor, ...
                'Position', [415 15 120 20], ...
                'Callback', @(~,e) obj.sliderCallback(e));

            % 播放/暂停按钮
            obj.slider(1) = uicontrol('Parent', obj.figHandle, 'Style', 'pushbutton', ...
                'String', '▶ 播放', ...
                'Position', [550 15 70 25], ...
                'Callback', @(~,~) obj.togglePlay());

            % 速度控制
            uicontrol('Parent', obj.figHandle, 'Style', 'text', ...
                'String', '速度:', ...
                'Position', [635 15 40 20], 'HorizontalAlignment', 'right');

            uicontrol('Parent', obj.figHandle, 'Style', 'popupmenu', ...
                'String', {'0.25x', '0.5x', '1x', '2x', '4x'}, ...
                'Value', 3, ...
                'Position', [680 15 70 22], ...
                'Callback', @(~,e) obj.speedCallback(e));

            % 信息标签
            obj.freqLabel = annotation(obj.figHandle, 'textbox', ...
                [0.08 0.93 0.3 0.05], 'String', '', ...
                'EdgeColor', 'none', 'FontSize', 12, 'FontWeight', 'bold');

            obj.timeLabel = annotation(obj.figHandle, 'textbox', ...
                [0.08 0.88 0.3 0.05], 'String', '', ...
                'EdgeColor', 'none', 'FontSize', 10);
        end

        function modeSelectionChanged(obj)
            val = get(obj.slider(1), 'Value');
            if val >= 1 && val <= length(obj.modes)
                obj.animAngle = 0;
                obj.show(val);
            end
        end

        function sliderCallback(obj, src)
            obj.setScale(get(src, 'Value'));
        end

        function speedCallback(obj, src)
            vals = [0.25 0.5 1 2 4];
            idx = get(src, 'Value');
            obj.animationSpeed = vals(min(idx, length(vals)));

            % 重启定时器
            if obj.isPlaying
                obj.stopAnimation();
                obj.startAnimation();
            end
        end

        function keyCallback(obj, event)
            switch event.Key
                case 'space'
                    obj.togglePlay();
                case 'add'  % 数字键盘+
                    obj.setScale(obj.scaleFactor * 1.2);
                case 'subtract'  % 数字键盘-
                    obj.setScale(obj.scaleFactor / 1.2);
                case 'rightarrow'
                    next = obj.currentMode + 1;
                    if next <= length(obj.modes)
                        obj.show(next);
                    end
                case 'leftarrow'
                    prev = obj.currentMode - 1;
                    if prev >= 1
                        obj.show(prev);
                    end
            end
        end

        function updateVisualization(obj)
            % 更新显示
            modeIdx = obj.currentMode;
            if modeIdx < 1 || modeIdx > length(obj.modes)
                return;
            end

            obj.drawFrame(obj.axisHandle, modeIdx);

            % 更新标签
            m = obj.modes(modeIdx);
            set(obj.freqLabel, 'String', ...
                sprintf('模态 %d:  f = %.2f Hz  [%s]', ...
                modeIdx, m.freq, m.label));
        end

        function drawFrame(obj, ax, modeIdx)
            if modeIdx < 1 || modeIdx > length(obj.modes)
                return;
            end

            mode = obj.modes(modeIdx);
            shape_mat = reshape(mode.shape, [], 3);
            scale = obj.scaleFactor * max(1, max(abs(obj.nodes(:))));
            u = obj.animAngle;
            fac = scale * sin(u);

            % 变形后节点坐标
            deformed = obj.nodes + fac * shape_mat;

            % 清理旧图形
            delete(findobj(ax, 'Tag', 'deformed'));
            delete(findobj(ax, 'Tag', 'undeformed'));
            delete(findobj(ax, 'Tag', 'nodes'));
            delete(findobj(ax, 'Tag', 'legend'));

            % 未变形结构（灰色虚线）
            for i = 1:size(obj.elements, 1)
                n1 = obj.elements(i, 1);
                n2 = obj.elements(i, 2);
                plot3(ax, obj.nodes([n1 n2], 1), obj.nodes([n1 n2], 2), ...
                    obj.nodes([n1 n2], 3), '--', 'Color', [0.6 0.6 0.6], ...
                    'LineWidth', 1, 'Tag', 'undeformed');
            end

            % 未变形节点（灰色圈）
            plot3(ax, obj.nodes(:,1), obj.nodes(:,2), obj.nodes(:,3), ...
                'o', 'Color', [0.5 0.5 0.5], 'MarkerSize', 6, ...
                'MarkerFaceColor', [0.8 0.8 0.8], 'Tag', 'nodes');

            % 变形结构（彩色实线，颜色随变形大小变化）
            for i = 1:size(obj.elements, 1)
                n1 = obj.elements(i, 1);
                n2 = obj.elements(i, 2);
                % 变形位移幅度
                d1 = norm(shape_mat(n1,:));
                d2 = norm(shape_mat(n2,:));
                % 颜色映射: 蓝色(小) → 红(大)
                c1 = [d1*2, 0.4, 1-d1*2];
                c2 = [d2*2, 0.4, 1-d2*2];
                c1 = min(max(c1, 0), 1);
                c2 = min(max(c2, 0), 1);
                c_avg = (c1 + c2) / 2;

                plot3(ax, deformed([n1 n2], 1), deformed([n1 n2], 2), ...
                    deformed([n1 n2], 3), '-', 'Color', c_avg, ...
                    'LineWidth', 2.5, 'Tag', 'deformed');
            end

            % 变形节点（彩色）
            scatter3(ax, deformed(:,1), deformed(:,2), deformed(:,3), ...
                40, abs(shape_mat), 'filled', 'Tag', 'deformed');

            % 时间标签
            if ~isempty(obj.timeLabel) && isvalid(obj.timeLabel)
                set(obj.timeLabel, 'String', ...
                    sprintf('t = %.3f s  |  视角: 3D | 缩放: %.2f', ...
                    u/(2*pi)*obj.animationSpeed, obj.scaleFactor));
            end

            drawnow limitrate;
        end

        function startAnimation(obj)
            obj.stopAnimation();
            dt = 0.05;  % 20 FPS
            obj.animTimer = timer('ExecutionMode', 'fixedRate', ...
                'Period', dt, ...
                'TimerFcn', @(~,~) obj.animationStep(dt));
            start(obj.animTimer);
            obj.isPlaying = true;
        end

        function stopAnimation(obj)
            if ~isempty(obj.animTimer) && isvalid(obj.animTimer)
                stop(obj.animTimer);
                delete(obj.animTimer);
            end
            obj.animTimer = [];
            obj.isPlaying = false;
        end

        function animationStep(obj, dt)
            if ~isvalid(obj.figHandle) || ~isvalid(obj.axisHandle)
                obj.stopAnimation();
                return;
            end

            obj.animAngle = obj.animAngle + 2*pi * dt * obj.animationSpeed;
            if obj.animAngle > 2*pi
                obj.animAngle = obj.animAngle - 2*pi;
            end

            if obj.currentMode > 0
                obj.drawFrame(obj.axisHandle, obj.currentMode);
            end
        end

        function closeFigure(obj)
            obj.stopAnimation();
            if ~isempty(obj.figHandle) && isvalid(obj.figHandle)
                delete(obj.figHandle);
            end
            obj.figHandle = [];
            obj.axisHandle = [];
        end
    end

    methods (Static)
        function viewer = demoBeam()
            % 创建简支梁演示
            n_nodes = 9;
            L = 8;
            x = linspace(0, L, n_nodes)';
            nodes = [x, zeros(n_nodes, 1), zeros(n_nodes, 1)];
            elements = [(1:n_nodes-1)', (2:n_nodes)'];

            viewer = modal.ModeShapeViewer(nodes, elements, 'Type', 'Beam');

            % 1阶弯曲
            shape1 = sin(pi * x / L);
            mode1 = [shape1, zeros(n_nodes, 1), zeros(n_nodes, 1)];
            viewer.addMode(12.5, mode1, 'Label', '1阶弯曲');

            % 2阶弯曲
            shape2 = sin(2*pi * x / L);
            mode2 = [shape2, zeros(n_nodes, 1), zeros(n_nodes, 1)];
            viewer.addMode(35.2, mode2, 'Label', '2阶弯曲');

            % 3阶弯曲
            shape3 = sin(3*pi * x / L);
            mode3 = [shape3, zeros(n_nodes, 1), zeros(n_nodes, 1)];
            viewer.addMode(68.7, mode3, 'Label', '3阶弯曲');

            viewer.setScale(0.4);
            viewer.show(1);
        end

        function viewer = demoPlate()
            % 创建平板演示
            [X, Z] = meshgrid(0:4, 0:4);
            nodes = [X(:), zeros(size(X(:))), Z(:)];
            % 四边形单元（分成两个三角形）
            elements = [];
            for i = 1:4
                for j = 1:4
                    n1 = (i-1)*5 + j;
                    n2 = (i-1)*5 + j + 1;
                    n3 = i*5 + j;
                    n4 = i*5 + j + 1;
                    elements = [elements; n1 n2 n3; n2 n4 n3];
                end
            end

            viewer = modal.ModeShapeViewer(nodes, elements, 'Type', 'Plate');

            % 简单振型示例
            xc = nodes(:,1) / 4;
            zc = nodes(:,3) / 4;
            shape1 = sin(pi*xc) .* sin(pi*zc);
            viewer.addMode(23.0, [shape1 zeros(size(shape1)) shape1*0.5], 'Label', '(1,1) 模态');

            shape2 = sin(2*pi*xc) .* sin(pi*zc);
            viewer.addMode(56.2, [shape2 zeros(size(shape2)) shape2*0.3], 'Label', '(2,1) 模态');

            viewer.setScale(0.3);
            viewer.show(1);
        end
    end
end
