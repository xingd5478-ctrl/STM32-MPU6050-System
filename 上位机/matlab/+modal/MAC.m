classdef MAC
    % 模态置信准则 (Modal Assurance Criterion)
    %
    % MAC矩阵评估不同模态振型之间的相关性:
    %   MAC(i,j) = |ψ_i^H * ψ_j|^2 / (|ψ_i^H * ψ_i| * |ψ_j^H * ψ_j|)
    %
    % MAC(i,j) → 0: 两模态正交 (可区分)
    % MAC(i,j) → 1: 两模态高度相关 (可能为同一模态)
    %
    % 使用方法:
    %   mac = modal.MAC(modeShapes);
    %   mac.plot();

    properties
        shapes      % {Nmodes x 1} 振型细胞数组
        matrix      % MAC矩阵 [Nmodes x Nmodes]
        labels      % 模态标签
    end

    methods
        function obj = MAC(shapes, varargin)
            % 构造函数
            % shapes: {Nmodes x 1} 振型细胞数组 或 [Ndof x Nmodes] 矩阵
            p = inputParser;
            addParameter(p, 'Labels', {}, @iscell);
            parse(p, varargin{:});

            if iscell(shapes)
                obj.shapes = shapes;
            else
                % 矩阵转细胞数组
                n_modes = size(shapes, 2);
                obj.shapes = cell(n_modes, 1);
                for i = 1:n_modes
                    obj.shapes{i} = shapes(:, i);
                end
            end

            obj.labels = p.Results.Labels;
            obj.compute();
        end

        function compute(obj)
            n = length(obj.shapes);
            obj.matrix = zeros(n, n);

            for i = 1:n
                vi = obj.shapes{i}(:);
                for j = 1:n
                    vj = obj.shapes{j}(:);
                    num = abs(vi' * vj)^2;
                    den = (vi' * vi) * (vj' * vj);
                    if den > eps
                        obj.matrix(i, j) = num / den;
                    end
                end
            end
        end

        function plot(obj, varargin)
            % 绘制MAC矩阵
            p = inputParser;
            addParameter(p, 'NewFigure', true, @islogical);
            addParameter(p, 'Title', 'MAC 模态置信准则矩阵', @ischar);
            parse(p, varargin{:});

            n = size(obj.matrix, 1);

            if p.Results.NewFigure
                figure('Name', 'MAC矩阵', 'Position', [100 100 600 500]);
            end

            imagesc(obj.matrix);
            colormap(parula);
            colorbar;
            caxis([0 1]);

            % 标注数值
            for i = 1:n
                for j = 1:n
                    text(j, i, sprintf('%.2f', obj.matrix(i,j)), ...
                        'HorizontalAlignment', 'center', ...
                        'FontSize', 10, ...
                        'Color', 'w' * (obj.matrix(i,j) < 0.7) + 'k' * (obj.matrix(i,j) >= 0.7));
                end
            end

            xlabel('模态编号');
            ylabel('模态编号');
            title(p.Results.Title);
            axis equal tight;

            % 标签
            if ~isempty(obj.labels) && length(obj.labels) == n
                set(gca, 'XTick', 1:n, 'XTickLabel', obj.labels, ...
                    'YTick', 1:n, 'YTickLabel', obj.labels);
            else
                set(gca, 'XTick', 1:n, 'YTick', 1:n);
            end

            % 对角线高亮
            hold on;
            plot([0.5 n+0.5], [0.5 n+0.5], 'k--', 'LineWidth', 1);
            hold off;
        end

        function d = diagonalDominance(obj)
            % 计算对角占优比: 对角线值 / 同行最大值(不含对角线)
            n = size(obj.matrix, 1);
            ratios = zeros(n, 1);
            for i = 1:n
                row = obj.matrix(i, :);
                row(i) = 0;  % 排除自身
                max_off = max(row);
                if max_off > eps
                    ratios(i) = obj.matrix(i,i) / max_off;
                else
                    ratios(i) = inf;
                end
            end
            d.mean_ratio = mean(ratios(isfinite(ratios)));
            d.ratios = ratios;
            d.quality = d.mean_ratio > 5;  % 对角占优比 >5 认为识别质量高
        end
    end
end
