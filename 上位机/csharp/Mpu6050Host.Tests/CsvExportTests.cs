using System.IO;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Storage;

namespace Mpu6050Host.Tests;

/// <summary>CSV 导出与数据目录测试：导出的列格式、目标目录不可写时的自动改存。</summary>
public class CsvExportTests
{
    private static (DataBuffer Filtered, DataBuffer Raw) MakeBuffers(int n)
    {
        var filtered = new DataBuffer(64);
        var raw = new DataBuffer(64);
        for (int i = 0; i < n; i++)
        {
            var r = new double[9];
            var f = new double[9];
            for (int ch = 0; ch < 9; ch++)
            {
                r[ch] = ch + i;
                f[ch] = ch + i;
            }
            f[0] = 999; // 便于区分 raw / filtered 两段
            raw.Push(r, i * 0.01);
            filtered.Push(f, i * 0.01);
        }
        return (filtered, raw);
    }

    private static string NewTempDir()
    {
        // 用测试程序目录下的临时文件夹：部分机器/沙箱环境禁止往 %TEMP% 写，测试不该因此失败
        string root = Path.Combine(AppContext.BaseDirectory, "test-tmp");
        Directory.CreateDirectory(root);
        string dir = Path.Combine(root, "mpu_csv_" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        return dir;
    }

    [Fact]
    public void Build_WritesHeaderAndAllChannels()
    {
        var (filtered, raw) = MakeBuffers(3);

        string csv = CsvExport.Build(filtered, raw, out int rows);

        Assert.Equal(3, rows);
        string[] lines = csv.Replace("\r\n", "\n").TrimEnd('\n').Split('\n');
        Assert.Equal(4, lines.Length);
        Assert.Equal(CsvExport.Header, lines[0]);
        Assert.Equal(20, lines[1].Split(',').Length);   // 2 列索引 + 9 raw + 9 filt
        Assert.Equal("0.000", lines[1].Split(',')[0]);
        Assert.Equal("0", lines[1].Split(',')[1]);
        Assert.Equal("0.00", lines[1].Split(',')[2]);     // raw AX
        Assert.Equal("999.00", lines[1].Split(',')[11]);   // filt AX
    }

    [Fact]
    public void Save_ToWritablePath_KeepsTargetPath()
    {
        string root = NewTempDir();
        try
        {
            var (filtered, raw) = MakeBuffers(2);
            string target = Path.Combine(root, "ok.csv");

            var result = CsvExport.Save(filtered, raw, target, Path.Combine(root, "fallback"));

            Assert.False(result.Relocated);
            Assert.Equal(target, result.Path);
            Assert.Equal(2, result.Rows);
            Assert.Equal(3, File.ReadAllLines(target).Length);
        }
        finally
        {
            Directory.Delete(root, true);
        }
    }

    [Fact]
    public void Save_WhenTargetDirectoryCannotBeCreated_FallsBackToWritableDirectory()
    {
        string root = NewTempDir();
        try
        {
            // 用同名文件占住目录名，模拟“目标位置不可写/不可用”
            string blocker = Path.Combine(root, "blocked");
            File.WriteAllText(blocker, "not a directory");
            string target = Path.Combine(blocker, "export.csv");
            string fallbackDir = Path.Combine(root, "fallback");

            var (filtered, raw) = MakeBuffers(2);
            var result = CsvExport.Save(filtered, raw, target, fallbackDir);

            Assert.True(result.Relocated);
            Assert.Equal(2, result.Rows);
            Assert.True(File.Exists(result.Path));
            Assert.Equal(fallbackDir, Path.GetDirectoryName(result.Path));
            Assert.Equal("export.csv", Path.GetFileName(result.Path));
        }
        finally
        {
            Directory.Delete(root, true);
        }
    }

    [Fact]
    public void Save_WhenFallbackNameExists_DoesNotOverwrite()
    {
        string root = NewTempDir();
        try
        {
            string blocker = Path.Combine(root, "blocked");
            File.WriteAllText(blocker, "not a directory");
            string fallbackDir = Path.Combine(root, "fallback");
            Directory.CreateDirectory(fallbackDir);
            File.WriteAllText(Path.Combine(fallbackDir, "export.csv"), "old");

            var (filtered, raw) = MakeBuffers(1);
            var result = CsvExport.Save(filtered, raw, Path.Combine(blocker, "export.csv"), fallbackDir);

            Assert.True(result.Relocated);
            Assert.NotEqual(Path.Combine(fallbackDir, "export.csv"), result.Path);
            Assert.Equal("old", File.ReadAllText(Path.Combine(fallbackDir, "export.csv")));
        }
        finally
        {
            Directory.Delete(root, true);
        }
    }

    [Fact]
    public void ResolveWritableDirectory_SkipsUnusableCandidates()
    {
        string root = NewTempDir();
        try
        {
            string blocker = Path.Combine(root, "blocked");
            File.WriteAllText(blocker, "not a directory");
            string good = Path.Combine(root, "good");

            string resolved = DataPaths.ResolveWritableDirectory(Path.Combine(blocker, "sub"), good);

            Assert.Equal(good, resolved);
            Assert.True(Directory.Exists(good));
        }
        finally
        {
            Directory.Delete(root, true);
        }
    }

    [Fact]
    public void DataRecorder_WritesHeaderAndRow()
    {
        string dir = NewTempDir();
        try
        {
            var recorder = new DataRecorder(dir);
            string path = recorder.Start();

            var raw9 = new double[] { 1, 2, 3, 4, 5, 6, 7, 8, 9 };
            recorder.Write(0.01, 7, raw9, raw9);
            var (stoppedPath, count) = recorder.Stop();

            Assert.Equal(path, stoppedPath);
            Assert.Equal(1, count);
            string[] lines = File.ReadAllLines(path);
            Assert.Equal(CsvExport.Header, lines[0]);
            Assert.Equal(20, lines[1].Split(',').Length);
        }
        finally
        {
            Directory.Delete(dir, true);
        }
    }
}
