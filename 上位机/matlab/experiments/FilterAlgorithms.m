classdef FilterAlgorithms
    % 滤波算法静态方法库
    
    methods (Static)
        
        % ========== 移动平均滤波 ==========
        function [filteredValue, newState] = movingAverage(newSample, windowSize, state)
            % 输入: newSample - 新数据点
            %       windowSize - 窗口大小（整数）
            %       state - 滤波器状态结构体
            % 输出: filteredValue - 滤波后的值
            %       newState - 更新后的状态
            
            % 初始化状态（如果为空）
            if isempty(fieldnames(state))
                state.buffer = [];
                state.idx = 1;
            end
            
            % 将新样本添加到缓冲区
            if length(state.buffer) < windowSize
                state.buffer = [state.buffer, newSample];
            else
                state.buffer(state.idx) = newSample;
            end
            
            % 计算移动平均值
            filteredValue = mean(state.buffer);
            
            % 更新索引（循环缓冲区）
            state.idx = mod(state.idx, windowSize) + 1;
            newState = state;
        end
        
        % ========== 巴特沃斯低通滤波 ==========
        function [filteredValue, newState] = butterworthLPF(newSample, cutoffFreq, state, Fs)
            % 输入: cutoffFreq - 截止频率 (Hz)
            %       Fs - 采样频率 (Hz)，默认为50
            
            if nargin < 4
                Fs = 100; % 默认采样率 100Hz
            end
            
            % 初始化状态
            if isempty(fieldnames(state))
                % 设计二阶巴特沃斯低通滤波器
                Wn = cutoffFreq / (Fs/2);
                [state.b, state.a] = butter(2, Wn, 'low');
                state.x = zeros(1, 3); % 输入缓冲区
                state.y = zeros(1, 3); % 输出缓冲区
            end
            
            % 更新输入缓冲区
            state.x = [newSample, state.x(1:2)];
            
            % 应用滤波器差分方程: y[n] = b(1)*x[n] + b(2)*x[n-1] + ... - a(2)*y[n-1] - ...
            filteredValue = state.b(1)*state.x(1) + state.b(2)*state.x(2) + state.b(3)*state.x(3) ...
                          - state.a(2)*state.y(1) - state.a(3)*state.y(2);
            
            % 更新输出缓冲区
            state.y = [filteredValue, state.y(1:2)];
            newState = state;
        end
        
        % ========== 中值滤波 ==========
        function [filteredValue, newState] = medianFilter(newSample, windowSize, state)
            if isempty(fieldnames(state))
                state.buffer = [];
            end
            
            % 更新缓冲区
            if length(state.buffer) < windowSize
                state.buffer = [state.buffer, newSample];
            else
                state.buffer = [state.buffer(2:end), newSample];
            end
            
            % 计算中值
            filteredValue = median(state.buffer);
            newState = state;
        end
        
        % ========== 指数加权移动平均 (EWMA) ==========
        function [filteredValue, newState] = ewmaFilter(newSample, alpha, state)
            % alpha: 平滑系数 (0~1)，越小越平滑
            
            if isempty(fieldnames(state))
                state.previous = newSample; % 初始值
            end
            
            % EWMA公式: y_t = α * x_t + (1-α) * y_{t-1}
            filteredValue = alpha * newSample + (1-alpha) * state.previous;
            
            state.previous = filteredValue;
            newState = state;
        end
        
        % ========== 互补滤波 ==========
        function [filteredAngle, newState] = complementaryFilter(accelAngle, gyroRate, dt, alpha, state)
            % 注意：此算法需要角速度数据！
            % accelAngle: 从加速度计计算的角度
            % gyroRate: 陀螺仪角速度 (度/秒)
            % dt: 采样时间间隔 (秒)
            % alpha: 融合系数
            
            if isempty(fieldnames(state))
                state.angle = accelAngle; % 初始角度
            end
            
            % 互补滤波核心公式
            % 角度 = α*(加速度角度) + (1-α)*(上次角度 + 陀螺仪积分)
            state.angle = alpha * accelAngle + (1-alpha) * (state.angle + gyroRate * dt);
            
            filteredAngle = state.angle;
            newState = state;
        end
    end
end