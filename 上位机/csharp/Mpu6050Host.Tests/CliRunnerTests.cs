using System.IO;
using System.Text.Json;
using Mpu6050Host.Cli;

namespace Mpu6050Host.Tests;

public class CliRunnerTests
{
    [Fact]
    [Trait("Category", "Slow")]
    public void AllanCommand_WritesJsonWithBenchmarkArw()
    {
        var csv = TestData.Locate("实验/实验数据/4/static_2h.csv");
        // 放测试程序目录下：部分受限环境（如本机沙箱）不允许写 %TEMP%
        string dir = Path.Combine(AppContext.BaseDirectory, "test-tmp");
        Directory.CreateDirectory(dir);
        var output = Path.Combine(dir, $"allan_{Guid.NewGuid():N}.json");
        try
        {
            int code = CliRunner.Run(new[] { "--allan", csv, "--channel", "gz_dps", "--fs", "100", "--output", output });

            Assert.Equal(0, code);
            Assert.True(File.Exists(output));

            using var doc = JsonDocument.Parse(File.ReadAllText(output));
            double arw = doc.RootElement.GetProperty("angle_random_walk_deg_per_sqrt_h").GetDouble();
            Assert.InRange(arw, 5.7, 6.5); // 基准 ARW ≈ 6.0844 °/√h
        }
        finally
        {
            if (File.Exists(output)) File.Delete(output);
        }
    }
}
