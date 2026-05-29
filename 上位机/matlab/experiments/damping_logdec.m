function [damping, peaks_info] = damping_logdec(data, fs, varargin)
p = inputParser;
addParameter(p, 'Plot', true, @islogical);
addParameter(p, 'MinPeakHeight', 0.2, @isnumeric);
parse(p, varargin{:});

[pks, locs] = findpeaks(data, 'MinPeakHeight', p.Results.MinPeakHeight * max(data));
if length(pks) < 2
    damping = NaN;
    peaks_info = [];
    return;
end

% 拟合多个峰值
x = (0:length(pks)-1)';
y = log(pks);
p_fit = polyfit(x, y, 1);
delta = -p_fit(1);
damping = delta / sqrt(4*pi^2 + delta^2);

peaks_info.locs = locs / fs;
peaks_info.values = pks;

if p.Results.Plot
    t = (0:length(data)-1)/fs;
    figure('Name', '对数衰减法');
    plot(t, data, 'b-'); hold on;
    plot(peaks_info.locs, peaks_info.values, 'ro');
    envelope = exp(p_fit(2)) * exp(-delta * t);
    plot(t, envelope, 'r--', t, -envelope, 'r--');
    xlabel('时间 (s)'); ylabel('幅值');
    title(sprintf('对数衰减法 (阻尼比 = %.4f)', damping));
    grid on;
end
end