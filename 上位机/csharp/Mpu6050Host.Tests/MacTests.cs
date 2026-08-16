using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Tests;

public class MacTests
{
    [Fact]
    public void IdenticalVectors_MacIsOne()
    {
        Assert.Equal(1.0, Mac.Compute(new[] { 1.0, 2.0, 3.0 }, new[] { 1.0, 2.0, 3.0 }), 12);
    }

    [Fact]
    public void OrthogonalVectors_MacIsZero()
    {
        Assert.Equal(0.0, Mac.Compute(new[] { 1.0, 0.0 }, new[] { 0.0, 1.0 }), 12);
    }

    [Fact]
    public void Matrix_DiagonalIsOne_OffDiagonalZero()
    {
        var modes = new[] { new[] { 1.0, 0.0, 0.0 }, new[] { 0.0, 1.0, 0.0 } };
        var mac = Mac.Matrix(modes);

        Assert.Equal(1.0, mac[0, 0], 12);
        Assert.Equal(1.0, mac[1, 1], 12);
        Assert.Equal(0.0, mac[0, 1], 12);
    }
}
