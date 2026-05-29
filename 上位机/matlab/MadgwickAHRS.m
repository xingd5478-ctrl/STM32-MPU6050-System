classdef MadgwickAHRS < handle
    % MadgwickAHRS  姿态融合滤波器 (移植自 Python fusion.py)
    %
    %   使用加速度计和陀螺仪原始 LSB 值进行姿态估计。
    %   内部转换为物理单位后运行 Madgwick 算法。

    properties (Access = private)
        q           % 四元数 [w, x, y, z]
        integral    % 积分误差累积
        Kp          % 比例增益
        Ki          % 积分增益

        % 单位转换常量
        ACCEL_LSB_PER_G = 16384
        GYRO_LSB_PER_DPS = 131  % ±250dps (FS=0)
        DEG_TO_RAD = 0.01745329252
        RAD_TO_DEG = 57.29577951
    end

    methods
        function obj = MadgwickAHRS(kp, ki)
            % 构造函数
            % kp : 比例增益 (默认 8.0)
            % ki : 积分增益 (默认 0.005)
            if nargin < 1, kp = 8.0; end
            if nargin < 2, ki = 0.005; end
            obj.q = [1.0, 0.0, 0.0, 0.0];
            obj.integral = [0, 0, 0];
            obj.Kp = kp;
            obj.Ki = ki;
        end

        function q = update(obj, accel_lsb, gyro_lsb, dt)
            % update  用一帧传感器数据更新姿态
            %
            %   输入:
            %     accel_lsb : [ax, ay, az] 加速度原始 LSB (int16)
            %     gyro_lsb  : [gx, gy, gz] 陀螺原始 LSB (int16)
            %     dt        : 采样间隔 (秒)
            %   输出:
            %     q : [w, x, y, z] 更新后的四元数

            % 转换为物理单位
            ax = double(accel_lsb(1)) / obj.ACCEL_LSB_PER_G;
            ay = double(accel_lsb(2)) / obj.ACCEL_LSB_PER_G;
            az = double(accel_lsb(3)) / obj.ACCEL_LSB_PER_G;
            gx = double(gyro_lsb(1)) / obj.GYRO_LSB_PER_DPS * obj.DEG_TO_RAD;
            gy = double(gyro_lsb(2)) / obj.GYRO_LSB_PER_DPS * obj.DEG_TO_RAD;
            gz = double(gyro_lsb(3)) / obj.GYRO_LSB_PER_DPS * obj.DEG_TO_RAD;

            % 加速度归一化
            accel_norm = sqrt(ax*ax + ay*ay + az*az);
            if accel_norm < 1e-6
                q = obj.q;
                return;
            end
            recip = 1.0 / accel_norm;
            ax = ax * recip;
            ay = ay * recip;
            az = az * recip;

            q0 = obj.q(1); q1 = obj.q(2); q2 = obj.q(3); q3 = obj.q(4);

            % 从当前四元数估计重力方向
            halfvx = q1*q3 - q0*q2;
            halfvy = q0*q1 + q2*q3;
            halfvz = q0*q0 - 0.5 + q3*q3;

            % 误差 = 叉积 (测量与估计的重力方向)
            halfex = ay*halfvz - az*halfvy;
            halfey = az*halfvx - ax*halfvz;
            halfez = ax*halfvy - ay*halfvx;

            % 积分误差
            if obj.Ki > 0
                obj.integral(1) = obj.integral(1) + obj.Ki * halfex * dt;
                obj.integral(2) = obj.integral(2) + obj.Ki * halfey * dt;
                obj.integral(3) = obj.integral(3) + obj.Ki * halfez * dt;
                gx = gx + obj.integral(1);
                gy = gy + obj.integral(2);
                gz = gz + obj.integral(3);
            else
                obj.integral = [0, 0, 0];
            end

            % 比例反馈
            gx = gx + obj.Kp * halfex;
            gy = gy + obj.Kp * halfey;
            gz = gz + obj.Kp * halfez;

            % 一阶龙格库塔
            gx = gx * 0.5 * dt;
            gy = gy * 0.5 * dt;
            gz = gz * 0.5 * dt;
            qa = q0; qb = q1; qc = q2;
            q0 = q0 + (-qb*gx - qc*gy - q3*gz);
            q1 = q1 + ( qa*gx + qc*gz - q3*gy);
            q2 = q2 + ( qa*gy - qb*gz + q3*gx);
            q3 = q3 + ( qa*gz + qb*gy - qc*gx);

            % 归一化
            norm = sqrt(q0*q0 + q1*q1 + q2*q2 + q3*q3);
            if norm > 1e-6
                recip = 1.0 / norm;
                obj.q = [q0*recip, q1*recip, q2*recip, q3*recip];
            end

            q = obj.q;
        end

        function [roll, pitch, yaw] = getEuler(obj)
            % getEuler  从当前四元数计算欧拉角 (度)
            q0 = obj.q(1); q1 = obj.q(2); q2 = obj.q(3); q3 = obj.q(4);
            roll  = atan2d(2.0*(q0*q1 + q2*q3), 1.0 - 2.0*(q1*q1 + q2*q2));
            pitch = asind(max(-1, min(1, 2.0*(q0*q2 - q3*q1))));
            yaw   = atan2d(2.0*(q0*q3 + q1*q2), 1.0 - 2.0*(q2*q2 + q3*q3));
        end

        function reset(obj)
            obj.q = [1.0, 0.0, 0.0, 0.0];
            obj.integral = [0, 0, 0];
        end
    end
end
