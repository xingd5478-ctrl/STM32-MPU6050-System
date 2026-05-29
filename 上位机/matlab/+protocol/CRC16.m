classdef CRC16
    % CRC16  CRC16-CCITT 校验 (poly=0x1021, init=0xFFFF)
    %
    % 使用方法:
    %   crc = protocol.CRC16.compute(data_bytes);
    %   ok  = protocol.CRC16.verify(frame, crc_len);
    %   crc_bytes = protocol.CRC16.append(data_bytes);

    methods (Static)
        function crc = compute(data)
            % compute  计算 CRC16-CCITT
            % data : uint8 数组
            crc = uint16(0xFFFF);
            for i = 1:length(data)
                crc = bitxor(crc, bitshift(uint16(data(i)), 8));
                for j = 1:8
                    if bitand(crc, hex2dec('8000'))
                        crc = bitxor(bitand(bitshift(crc, 1), hex2dec('FFFF')), hex2dec('1021'));
                    else
                        crc = bitand(bitshift(crc, 1), hex2dec('FFFF'));
                    end
                end
            end
        end

        function ok = verify(frame, crc_len)
            % verify  验证 CRC
            % frame   : uint8 完整帧
            % crc_len : CRC 覆盖的字节数 (不含 CRC 本身)
            if nargin < 2
                crc_len = 28;  % FRAME_QUAT_ACCEL 默认
            end
            if length(frame) < crc_len + 2
                ok = false;
                return;
            end
            calc = protocol.CRC16.compute(frame(1:crc_len));
            stored = typecast(frame(crc_len+1:crc_len+2), 'uint16');
            ok = (calc == stored(1));
        end

        function frame_out = append(data)
            % append  计算并追加 CRC16
            crc = protocol.CRC16.compute(uint8(data));
            crc_bytes = typecast(crc, 'uint8');
            if ischar(data) || isstring(data)
                frame_out = [uint8(char(data)), crc_bytes];
            else
                frame_out = [uint8(data(:)'), crc_bytes];
            end
        end
    end
end
