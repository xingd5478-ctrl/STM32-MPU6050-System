using System.IO;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Analysis;
using Mpu6050Host.Core.Reporting;

namespace Mpu6050Host.Tests;

public class ReportingTests
{
    [Fact]
    public void ReportGenerator_BuildDeviceSection_ContainsAllanAndFilter()
    {
        var allan = new AllanVariance.Result(
            new[] { 1.0 }, new[] { 0.1 }, 6.0844, 0.0065, 6.311, 1.01e-4, 1.11e-4);
        var filters = new List<FilterComparison.Result>
        {
            new("移动平均", "window=5", 0.5, 10.0, 1.0, Array.Empty<double>()),
        };

        var md = ReportGenerator.BuildDeviceSection("data.csv", allan, filters);

        Assert.Contains("6.0844", md);
        Assert.Contains("滤波对比", md);
        Assert.Contains("移动平均", md);
        Assert.Contains("Allan 方差", md);
    }

    [Fact]
    public void ReportGenerator_BuildCrossDevice_ComputesMean()
    {
        var devices = new (string File, double Arw)[]
        {
            ("unit1.csv", 6.0),
            ("unit2.csv", 8.0),
        };

        var md = ReportGenerator.BuildCrossDevice("gz_dps", devices);

        Assert.Contains("均值", md);
        Assert.Contains("7.0000", md); // (6+8)/2
    }

    [Fact]
    public void RecordingIndex_Scan_ReadsHeaderAndRows()
    {
        // 放测试程序目录下：部分受限环境（如本机沙箱）不允许写 %TEMP%
        string dir = Path.Combine(AppContext.BaseDirectory, "test-tmp", $"rec_{Guid.NewGuid():N}");
        Directory.CreateDirectory(dir);
        var file = Path.Combine(dir, "test.csv");
        File.WriteAllLines(file, new[] { "time,ax,ay", "0,1,2", "1,2,3", "2,3,4" });
        try
        {
            var entry = RecordingIndex.Scan(file);
            Assert.Equal(3, entry.Rows);
            Assert.Equal(new[] { "time", "ax", "ay" }, entry.Columns);
        }
        finally
        {
            Directory.Delete(dir, true);
        }
    }
}
