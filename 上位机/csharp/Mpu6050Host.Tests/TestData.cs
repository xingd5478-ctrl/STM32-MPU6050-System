using System.Globalization;
using System.IO;

namespace Mpu6050Host.Tests;

/// <summary>定位仓库根目录下的基准数据文件，并解析 CSV 列。</summary>
internal static class TestData
{
    /// <summary>
    /// 从仓库根目录相对路径定位文件。优先读取环境变量 MPU6050_TEST_DATA_DIR，
    /// 否则从输出目录 / 当前目录向上逐级查找。
    /// </summary>
    public static string Locate(string relativeToRepoRoot)
    {
        var env = Environment.GetEnvironmentVariable("MPU6050_TEST_DATA_DIR");
        if (!string.IsNullOrEmpty(env))
        {
            var p = Path.Combine(env, relativeToRepoRoot);
            if (File.Exists(p)) return p;
        }

        foreach (var start in new[] { AppContext.BaseDirectory, Directory.GetCurrentDirectory() })
        {
            var dir = new DirectoryInfo(start);
            while (dir is not null)
            {
                var candidate = Path.Combine(dir.FullName, relativeToRepoRoot);
                if (File.Exists(candidate)) return candidate;
                dir = dir.Parent;
            }
        }
        throw new FileNotFoundException($"未找到基准数据: {relativeToRepoRoot}");
    }

    /// <summary>读取 CSV 首行列名定位列，返回该列所有数值。</summary>
    public static double[] LoadColumn(string csvPath, string columnName)
    {
        using var reader = new StreamReader(csvPath);
        var headerLine = reader.ReadLine()
            ?? throw new InvalidDataException("CSV 为空");
        var header = headerLine.Split(',');
        int col = Array.IndexOf(header, columnName);
        if (col < 0) throw new InvalidDataException($"列 '{columnName}' 不存在");

        var values = new List<double>(800_000);
        while (reader.ReadLine() is { } line)
        {
            var parts = line.Split(',');
            if (parts.Length > col &&
                double.TryParse(parts[col], NumberStyles.Float, CultureInfo.InvariantCulture, out var v))
            {
                values.Add(v);
            }
        }
        return values.ToArray();
    }
}
