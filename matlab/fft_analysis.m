function [f, mag, peaks] = fft_analysis(data, fs, varargin)
p = inputParser;
addParameter(p, 'Plot', true, @islogical);
addParameter(p, 'MinPeakHeight', 0.05, @isnumeric);
parse(p, varargin{:});

data = data(:) - mean(data);
N = length(data);
Y = fft(data);
P2 = abs(Y/N);
P1 = P2(1:floor(N/2)+1);
P1(2:end-1) = 2*P1(2:end-1);
f = fs * (0:(N/2))' / N;

[peak_mag, peak_idx] = findpeaks(P1, 'MinPeakHeight', p.Results.MinPeakHeight * max(P1));
peaks.freq = f(peak_idx);
peaks.mag = peak_mag;
mag = P1;

if p.Results.Plot
    figure('Name', '频谱分析');
    plot(f, mag, 'b-');
    hold on;
    if ~isempty(peaks.freq)
        plot(peaks.freq, peaks.mag, 'ro', 'MarkerSize', 6);
        legend('频谱', '峰值');
    end
    xlabel('频率 (Hz)'); ylabel('幅值');
    title('FFT频谱分析');
    grid on;
    xlim([0 fs/2]);
end
end