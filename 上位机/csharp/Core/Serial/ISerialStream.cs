using System.IO.Ports;

namespace Mpu6050Host.Core.Serial;

/// <summary>串口流抽象：解耦 SerialReaderThread 与具体 SerialPort，便于注入 mock 做单元测试。</summary>
public interface ISerialStream : IDisposable
{
    bool IsOpen { get; }
    void Open();
    void Close();
    int Read(byte[] buffer, int offset, int count);
    void Write(byte[] buffer, int offset, int count);
}

/// <summary>基于 System.IO.Ports.SerialPort 的实现。</summary>
public sealed class SerialPortStream : ISerialStream
{
    private readonly SerialPort _port;

    public SerialPortStream(string portName, int baud)
    {
        _port = new SerialPort(portName, baud, Parity.None, 8, StopBits.One)
        {
            ReadTimeout = 5,
            WriteTimeout = 50,
        };
    }

    public bool IsOpen => _port.IsOpen;
    public void Open() => _port.Open();
    public void Close() => _port.Close();
    public int Read(byte[] buffer, int offset, int count) => _port.Read(buffer, offset, count);
    public void Write(byte[] buffer, int offset, int count) => _port.Write(buffer, offset, count);
    public void Dispose() => _port.Dispose();
}
