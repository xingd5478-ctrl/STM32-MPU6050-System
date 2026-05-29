classdef Quaternion
    % Quaternion  四元数工具方法
    %
    % 使用方法:
    %   [roll, pitch, yaw] = protocol.Quaternion.toEuler(q);
    %   q = protocol.Quaternion.fromEuler(roll, pitch, yaw);

    methods (Static)
        function [roll, pitch, yaw] = toEuler(q)
            % toEuler  四元数 → 欧拉角 (度)
            % q : [w, x, y, z]
            q0 = double(q(1)); q1 = double(q(2));
            q2 = double(q(3)); q3 = double(q(4));

            roll  = atan2d(2.0*(q0*q1 + q2*q3), 1.0 - 2.0*(q1*q1 + q2*q2));
            pitch = asind(max(-1, min(1, 2.0*(q0*q2 - q3*q1))));
            yaw   = atan2d(2.0*(q0*q3 + q1*q2), 1.0 - 2.0*(q2*q2 + q3*q3));
        end

        function q = fromEuler(roll, pitch, yaw)
            % fromEuler  欧拉角 (度) → 四元数
            cr = cosd(roll * 0.5);
            sr = sind(roll * 0.5);
            cp = cosd(pitch * 0.5);
            sp = sind(pitch * 0.5);
            cy = cosd(yaw * 0.5);
            sy = sind(yaw * 0.5);

            q = [cr*cp*cy + sr*sp*sy, ...
                 sr*cp*cy - cr*sp*sy, ...
                 cr*sp*cy + sr*cp*sy, ...
                 cr*cp*sy - sr*sp*cy];
        end
    end
end
