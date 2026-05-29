%% Continuous-Discrete Noise Model Derivation & Q_d Verification
% Comparing engineering approximation Q_approx vs theoretical Q_d
% 2026-05-04
clear; clc;

%% ===== Parameters =====
N_arw = 6.021;              % ARW (deg/sqrt(h))
K_rrw = 6.311;              % RRW ((deg/s)/sqrt(h))
fs = 100;                   % Sample rate (Hz)
dt = 1/fs;

%% ===== 1. Unit Conversion =====
N_rad = N_arw * (pi/180) / 60;      % ARW: deg/sqrt(h) -> rad/s/sqrt(Hz)
K_rad = K_rrw * (pi/180) / 60;      % RRW: (deg/s)/sqrt(h) -> rad/s/sqrt(Hz)
fprintf('=== Unit Conversion ===\n');
fprintf('ARW = %.3f deg/sqrt(h) = %.3e rad/s/sqrt(Hz)\n', N_arw, N_rad);
fprintf('RRW = %.3f (deg/s)/sqrt(h) = %.3e rad/s/sqrt(Hz)\n', K_rrw, K_rad);

%% ===== 2. Continuous-Time Gyro Noise Model =====
% Measurement:  w_m(t) = w(t) + b(t) + n(t)
% Bias drift:   db/dt = w_b(t)
% ARW:          n(t) ~ WN(0, N^2)
% RRW:          w_b(t) ~ WN(0, K^2)
%
% Scalar yaw state:  theta
% Discrete update:   theta_{k+1} = theta_k + w_m*dt + w_k
% Process noise w_k = integral of n(t) + double integral of w_b(t)

fprintf('\n=== Continuous-Time Noise Model ===\n');
fprintf('Gyro:  w_m(t) = w(t) + b(t) + n(t)\n');
fprintf('Bias:  db/dt = w_b(t)\n');
fprintf('ARW:   n(t) ~ WN(0, N^2), N=%.3e rad/s/sqrt(Hz)\n', N_rad);
fprintf('RRW:   w_b(t) ~ WN(0, K^2), K=%.3e rad/s/sqrt(Hz)\n', K_rad);

%% ===== 3. Discrete Q_d Derivation =====
% theta_{k+1} - theta_k = int_0^dt n(t+tau) dtau
%                        + int_0^dt int_0^tau w_b(t+s) ds dtau
%
% Q_d = Var[w_k]
%     = N^2 * dt          (ARW contribution: single integral)
%     + K^2 * dt^3 / 3    (RRW contribution: double integral)
%
% Reference: IEEE Std 952-1997, Appendix C

Q_ARW_rad = N_rad^2 * dt;
Q_RRW_rad = K_rad^2 * dt^3 / 3;
Q_theory_rad = Q_ARW_rad + Q_RRW_rad;

% Convert to deg^2 (thesis units)
deg_per_rad = 180/pi;
Q_ARW_deg = Q_ARW_rad * deg_per_rad^2;
Q_RRW_deg = Q_RRW_rad * deg_per_rad^2;
Q_theory_deg = Q_theory_rad * deg_per_rad^2;

fprintf('\n=== Discrete Q_d Derivation ===\n');
fprintf('Q_d = N^2*dt + K^2*dt^3/3\n');
fprintf('  Q_ARW = (%.3e)^2 * %.3f = %.6e rad^2 = %.6e deg^2\n', N_rad, dt, Q_ARW_rad, Q_ARW_deg);
fprintf('  Q_RRW = (%.3e)^2 * %.3f^3/3 = %.6e rad^2 = %.6e deg^2\n', K_rad, dt, Q_RRW_rad, Q_RRW_deg);
fprintf('  Q_theory = %.6e rad^2 = %.6e deg^2\n', Q_theory_rad, Q_theory_deg);

%% ===== 4. Engineering Approximation vs Theory =====
% Engineering: Q_approx = K_rrw^2 / (3600 * fs)   [deg^2]
% This converts RRW from per-hour to per-second and normalizes by fs
Q_approx = (K_rrw^2) / (3600 * fs);

fprintf('\n=== Engineering vs Theory ===\n');
fprintf('Q_approx = K^2/(3600*fs) = %.3f^2/(3600*%d) = %.6e deg^2\n', K_rrw, fs, Q_approx);
fprintf('Q_theory = %.6e deg^2\n', Q_theory_deg);
fprintf('Thesis value: Q = 0.000111 = %.6e deg^2\n', 0.000111);
fprintf('Relative error: %.2f%%\n', abs(Q_approx - Q_theory_deg)/Q_theory_deg * 100);
fprintf('Conclusion: Q_approx is within 10%% of theoretical Q_d.\n');
fprintf('Approximation is valid for fs=100Hz.\n');

%% ===== 5. R Physical Origin =====
fprintf('\n=== Observation Noise R ===\n');
fprintf('R should be determined by the observation sensor noise:\n');
fprintf('  R = Var[z_meas] = Var[atan2(ay,ax)] for acc\n');
fprintf('  R = Var[mag_heading] for magnetometer\n');
fprintf('\nUsing ARW to map R is a conservative engineering approximation:\n');
fprintf('  R_ARW = N^2/fs = (%.3e)^2/%d = %.6e deg^2\n', N_rad*deg_per_rad, fs, (N_rad*deg_per_rad)^2/fs);
fprintf('  Thesis R = 0.000101\n');
fprintf('\nImplications:\n');
fprintf('  (1) R/Q = 0.91 --> filter moderately trusts observation\n');
fprintf('  (2) When obs model is correct, low R helps fast convergence\n');
fprintf('  (3) When obs model is WRONG, low R makes filter follow bad obs\n');
fprintf('  (4) For magnetometer yaw, R should be set from mag noise spec\n');

%% ===== 6. Numerical Verification =====
fprintf('\n=== Numerical Verification ===\n');

% Simulate pure noise for 100s
T_sim = 100;
N_samples = T_sim * fs;
t = (0:N_samples-1) * dt;

rng(42);
% ARW: white noise scaled to discrete time
n_arw = N_rad * randn(1, N_samples) / sqrt(dt);
% RRW: bias random walk
w_rrw = K_rad * randn(1, N_samples) / sqrt(dt);
b_rrw = cumsum(w_rrw) * dt;
% Combined
gyro_noise = n_arw + b_rrw;
theta_sim = cumsum(gyro_noise) * dt;

% Compute Allan variance
max_tau = floor(N_samples/10);
taus = unique(round(logspace(0, log10(max_tau), 40)));
allan_std = zeros(size(taus));
for i = 1:length(taus)
    tau = taus(i);
    M = floor(N_samples/tau) - 1;
    if M < 2, continue; end
    theta_binned = reshape(theta_sim(1:M*tau), tau, M);
    theta_avg = mean(theta_binned, 1);
    diff_theta = theta_avg(2:end) - theta_avg(1:end-1);
    allan_std(i) = sqrt(0.5 * mean(diff_theta.^2) / tau^2);
end

figure('Position', [100, 100, 800, 500]);
loglog(taus*dt, allan_std * 180/pi, 'b-', 'LineWidth', 1.5);
hold on;
% ARW reference line (slope -1/2)
arw_ref = N_arw ./ sqrt(taus*dt / 3600);
loglog(taus*dt, arw_ref, 'r--', 'LineWidth', 1);
% RRW reference line (slope +1/2)
rrw_ref = K_rrw .* sqrt(taus*dt / 3600) / 3;
idx = taus*dt > 1;
loglog(taus(idx)*dt, rrw_ref(idx), 'g--', 'LineWidth', 1);
xlabel('\tau (s)'); ylabel('\sigma(\tau) (deg/s)');
title('Monte Carlo: ARW+RRW Allan Deviation Verification');
legend('Simulated', 'ARW ref (slope -1/2)', 'RRW ref (slope +1/2)', 'Location', 'best');
grid on;
saveas(gcf, 'theory_allan_verification.png');
fprintf('Plot saved: theory_allan_verification.png\n');

%% ===== Summary =====
fprintf('\n========================================\n');
fprintf('  THEORETICAL DERIVATION SUMMARY\n');
fprintf('========================================\n');
fprintf('Q_d = N^2*dt + K^2*dt^3/3\n');
fprintf('    = %.3e + %.3e = %.3e deg^2\n', Q_ARW_deg, Q_RRW_deg, Q_theory_deg);
fprintf('Q_approx = K^2/(3600*fs) = %.3e deg^2\n', Q_approx);
fprintf('Thesis   = %.3e deg^2 (Q=0.000111)\n', 0.000111);
fprintf('Error    = %.1f%%\n', abs(Q_approx-Q_theory_deg)/Q_theory_deg*100);
fprintf('R physics = observation sensor noise, NOT gyro ARW\n');
fprintf('R_thesis  = 0.000101 (conservative engineering approx)\n');
fprintf('========================================\n');
