classdef DataExporter
    % DataExporter  数据导出模块 — MAT / CSV 格式
    %
    % 使用方法:
    %   analysis.DataExporter.toMat(filepath, data_dict);
    %   analysis.DataExporter.toCsv(filepath, timestamps, raw_data, filtered_data);

    methods (Static)
        function filepath = toMat(filepath, data_dict)
            % toMat  导出为 MAT 文件
            if nargin < 2, data_dict = struct(); end
            [p, name, ~] = fileparts(filepath);
            if isempty(p), p = pwd; end
            if isempty(name)
                name = ['export_' datestr(now, 'yyyymmdd_HHMMSS')];
            end
            filepath = fullfile(p, [name, '.mat']);

            save(filepath, '-struct', 'data_dict');
            fprintf('数据已导出: %s\n', filepath);
        end

        function filepath = toCsv(filepath, timestamps, data_matrix, column_names)
            % toCsv  导出为 CSV 文件
            %
            % timestamps  : 时间戳向量 [Nx1]
            % data_matrix : 数据矩阵 [NxM]
            % column_names: 列名称 cell {1xM}
            [p, name, ~] = fileparts(filepath);
            if isempty(p), p = pwd; end
            if isempty(name)
                name = ['export_' datestr(now, 'yyyymmdd_HHMMSS')];
            end
            filepath = fullfile(p, [name, '.csv']);

            T = array2table([timestamps(:), data_matrix], 'VariableNames', ...
                [{'Time'}, column_names(:)']);
            writetable(T, filepath);
            fprintf('数据已导出: %s\n', filepath);
        end

        function exportData(filepath, time_stamps, frame_numbers, ...
                raw_data, filtered_data, channel_names, metadata)
            % exportData  统一数据导出接口
            %
            % time_stamps   : 时间戳 [Nx1]
            % frame_numbers : 帧序号 [Nx1]
            % raw_data      : 原始数据 [NxM]
            % filtered_data : 滤波数据 [NxM]
            % channel_names : 通道名称 {1xM}
            % metadata      : 元数据 struct (可选)
            if nargin < 6
                channel_names = {'ax_mg','ay_mg','az_mg','pitch_deg','roll_deg','yaw_deg', ...
                    'gx_dps','gy_dps','gz_dps'};
            end
            if nargin < 7, metadata = struct(); end

            data_dict = struct();
            data_dict.time = time_stamps(:);
            data_dict.frame = frame_numbers(:);
            data_dict.raw = raw_data;
            data_dict.filtered = filtered_data;

            % 逐通道命名
            n_ch = min(size(raw_data, 2), length(channel_names));
            for i = 1:n_ch
                data_dict.(['raw_' channel_names{i}]) = raw_data(:, i);
                data_dict.(['filt_' channel_names{i}]) = filtered_data(:, i);
            end

            if ~isempty(fieldnames(metadata))
                data_dict.metadata = metadata;
            end

            [~, ~, ext] = fileparts(filepath);
            if strcmpi(ext, '.csv')
                % CSV 导出
                all_data = [time_stamps(:), frame_numbers(:), raw_data, filtered_data];
                all_names = [{'Time', 'Frame'}, ...
                    strcat('raw_', channel_names), ...
                    strcat('filt_', channel_names)];
                analysis.DataExporter.toCsv(filepath, all_data, all_names);
            else
                % MAT 导出 (默认)
                analysis.DataExporter.toMat(filepath, data_dict);
            end
        end
    end
end
