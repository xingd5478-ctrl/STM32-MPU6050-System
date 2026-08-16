using Mpu6050Host.Core;

namespace Mpu6050Host.Tests;

public class DataBufferTests
{
    private static double[] Row(double v) =>
        new[] { v, v, v, v, v, v, v, v, v };

    [Fact]
    public void GetRecent_ReturnsLastN_InOrder()
    {
        var buf = new DataBuffer(capacity: 10);
        for (int i = 0; i < 5; i++)
            buf.Push(Row(i), i);

        var (t, d) = buf.GetRecent(3);

        Assert.Equal(3, t.Length);
        Assert.Equal(2.0, t[0], 12);
        Assert.Equal(4.0, t[2], 12);
        Assert.Equal(4.0, d[0][2], 12);
    }

    [Fact]
    public void GetRecent_WrapAround_ReturnsLastN()
    {
        var buf = new DataBuffer(capacity: 8);
        for (int i = 0; i < 12; i++) // 触发环形回绕
            buf.Push(Row(i), i);

        var (t, d) = buf.GetRecent(4);

        Assert.Equal(4, t.Length);
        Assert.Equal(8.0, t[0], 12);
        Assert.Equal(11.0, t[3], 12);
        Assert.Equal(11.0, d[0][3], 12);
    }
}
