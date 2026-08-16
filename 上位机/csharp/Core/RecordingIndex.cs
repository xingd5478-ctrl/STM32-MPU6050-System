using System.IO;

namespace Mpu6050Host.Core;

/// <summary>记录文件索引：扫描目录，读取 CSV 元数据（大小/行数/列名）。</summary>
public static class RecordingIndex
{
    public sealed record Entry(string File, long Bytes, int Rows, string[] Columns);

    public static Entry Scan(string path)
    {
        var info = new FileInfo(path);
        using var reader = new StreamReader(path);
        var headerLine = reader.ReadLine();
        var columns = headerLine?.Split(',') ?? Array.Empty<string>();
        int rows = 0;
        while (reader.ReadLine() is not null) rows++;
        return new Entry(path, info.Length, rows, columns);
    }

    public static List<Entry> ScanDirectory(string directory)
    {
        return Directory.EnumerateFiles(directory, "*.csv")
            .Select(Scan)
            .OrderBy(e => e.File)
            .ToList();
    }
}
