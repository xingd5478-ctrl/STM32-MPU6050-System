% Compute Allan variance for MPU6050 X, Y, Z gyro axes
% Uses MATLAB's allanvar function for consistency with thesis

% Load static data
[~, datafile] = fileparts(mfilename('fullpath'));
cd(datafile);
datafile = fullfile(datafile, '..', 'data', 'static_2h.csv');
fprintf('Loading %s...\n', datafile);
% Use importdata for better compatibility
raw = importdata(datafile);
if isstruct(raw)
    data_all = raw.data;
    col_names = raw.colheaders;
else
    data_all = raw;
end
fprintf('Loaded %d samples\n', size(data_all,1));

fs = 100;  % Hz

% Find column indices
col_names = {'time','frame','ax_raw','ay_raw','az_raw','gx_raw','gy_raw','gz_raw','ax_g','ay_g','az_g','gx_dps','gy_dps','gz_dps','crc_ok'};
axes_idx = [12, 13, 14];  % gx_dps, gy_dps, gz_dps
axis_labels = {'GX (Roll)', 'GY (Pitch)', 'GZ (Yaw)'};

for ax_idx = 1:3
    col = axes_idx(ax_idx);
    data = data_all(:, col);
    fprintf('\n========== %s ==========\n', axis_labels{ax_idx});

    % Compute Allan variance using MATLAB's allanvar (same as thesis)
    [avar, tau] = allanvar(data, 'octave', fs);
    adev = sqrt(avar);

    % Filter valid points
    valid = isfinite(log10(tau)) & isfinite(log10(adev));
    tau = tau(valid);
    adev = adev(valid);

    logtau = log10(tau);
    logadev = log10(adev);

    % --- ARW (Angle Random Walk): slope -1/2 ---
    [~, idx_1] = min(abs(tau - 1));
    window = 5;
    idx_arw = max(1, idx_1-window):min(length(tau), idx_1+window);
    if length(idx_arw) >= 3
        p_arw = polyfit(logtau(idx_arw), logadev(idx_arw), 1);
        N = 10^p_arw(2);  % deg/s/sqrt(Hz) at tau=1s
        ARW = N * 60;     % convert to deg/sqrt(hour)
        fprintf('ARW = %.4f deg/sqrt(hour)  (slope=%.3f)\n', ARW, p_arw(1));
    else
        ARW = NaN;
        fprintf('ARW: cannot fit\n');
    end

    % --- BI (Bias Instability): minimum of curve ---
    [min_val, min_idx] = min(adev);
    BI = min_val / 0.664;  % deg/s
    fprintf('BI  = %.4f deg/s  (tau=%.0f s)\n', BI, tau(min_idx));

    % --- RRW (Rate Random Walk): slope +1/2 ---
    % Find region with positive slope in long tau
    long_mask = tau > 10;
    if sum(long_mask) >= 5
        tau_long = tau(long_mask);
        adev_long = adev(long_mask);
        logtau_long = log10(tau_long);
        logadev_long = log10(adev_long);
        p_rrw = polyfit(logtau_long, logadev_long, 1);
        if p_rrw(1) > 0.2  % reasonable RRW slope check
            K = 10^p_rrw(2);  % at tau=1s reference
            RRW = K * 60;     % convert to (deg/s)/sqrt(hour)
        else
            % Fallback: use points with most positive slope
            slopes = diff(logadev_long) ./ diff(logtau_long);
            [~, best] = max(slopes);
            local_idx = max(1, best-3):min(length(tau_long), best+3);
            p_rrw = polyfit(logtau_long(local_idx), logadev_long(local_idx), 1);
            K = 10^p_rrw(2);
            RRW = K * 60;
        end
        fprintf('RRW = %.4f (deg/s)/sqrt(hour)  (slope=%.3f)\n', RRW, p_rrw(1));
    else
        RRW = NaN;
        fprintf('RRW: not enough long-tau points\n');
    end

    % --- Compute R and Q ---
    if ~isnan(ARW) && ~isnan(RRW)
        R_opt = ARW^2 / (3600 * fs);
        Q_opt = RRW^2 / (3600 * fs);
        fprintf('R_opt = %.6f  Q_opt = %.6f  R/Q = %.2f\n', R_opt, Q_opt, R_opt/Q_opt);
    end

    % Generate plot
    figure('Position', [100, 100, 800, 500], 'Visible', 'off');
    loglog(tau, adev, 'b-', 'LineWidth', 1.5);
    hold on;

    % Mark ARW region
    if ~isnan(ARW)
        tau_arw_line = [0.1, 10];
        adev_arw_line = (N/60) * tau_arw_line.^(-0.5);  % deg/s
        loglog(tau_arw_line, adev_arw_line, 'r--', 'LineWidth', 1.2);
        text(0.3, adev_arw_line(1)*1.5, sprintf('ARW=%.2f°/√h', ARW), 'Color','r','FontSize',9);
    end

    % Mark BI
    loglog(tau(min_idx), min_val, 'go', 'MarkerSize', 8, 'LineWidth', 1.5);
    text(tau(min_idx)*2, min_val, sprintf('BI=%.1e°/s', BI), 'Color','g','FontSize',9);

    % Mark RRW region
    if ~isnan(RRW)
        tau_rrw_line = [10, 1000];
        adev_rrw_line = (K/60) * tau_rrw_line.^(0.5);
        loglog(tau_rrw_line, adev_rrw_line, 'm--', 'LineWidth', 1.2);
        text(50, adev_rrw_line(end)*0.5, sprintf('RRW=%.2f°/s/√h', RRW), 'Color','m','FontSize',9);
    end

    xlabel('\tau (s)');
    ylabel('\sigma(\tau) (deg/s)');
    title(sprintf('Allan Deviation — %s Gyroscope', axis_labels{ax_idx}));
    grid on;

    fname = sprintf('thesis/figures/allan_%s.pdf', axis_labels{ax_idx});
    saveas(gcf, fname, 'pdf');
    close;
end

fprintf('\nDone.\n');
