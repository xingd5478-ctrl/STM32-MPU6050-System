using System;
using System.Globalization;
using System.IO;
using System.Text;
using Mpu6050Host.Core.Storage;

namespace Mpu6050Host.Core;

/// <summary>导出结果：实际写入路径、是否因权限问题改存、数据行数。</summary>
public readonly record struct ExportResult(string Path, bool Relocated, int Rows);

/// <summary>
/// 把界面缓冲区导出成 CSV（格式与连续记录文件一致，Python/MATLAB/pandas 可直接读）。
/// 目标位置不可写时自动改存到可写目录，而不是把 Windows 的“没有权限”错误甩给用户。
/// </summary>
public static class CsvExport
{
    public const string Header =
        "time,frame,ax_mg,ay_mg,az_mg,pitch_deg,roll_deg,yaw_deg,gx_dps,gy_dps,gz_dps," +
        "ax_filt,ay_filt,az_filt,pitch_filt,roll_filt,yaw_filt,gx_filt,gy_filt,gz_filt";

    /// <summary>生成 CSV 文本（含表头），<paramref name="rows"/> 为数据行数。</summary>
    public static string Build(DataBuffer filtered, DataBuffer raw, out int rows)
    {
        var (t, filt) = filtered.GetAll();
        var (_, rawData) = raw.GetAll();

        int n = t.Length;
        if (rawData.Length > 0) n = Math.Min(n, rawData[0].Length);
        rows = n;

        var sb = new StringBuilder(n * 190 + Header.Length);
        sb.AppendLine(Header);
        for (int i = 0; i < n; i++)
        {
            sb.Append(t[i].ToString("F3", CultureInfo.InvariantCulture)).Append(',');
            sb.Append(i);
            for (int ch = 0; ch < DataBuffer.ChannelCount; ch++)
                sb.Append(',').Append(rawData[ch][i].ToString("F2", CultureInfo.InvariantCulture));
            for (int ch = 0; ch < DataBuffer.ChannelCount; ch++)
                sb.Append(',').Append(filt[ch][i].ToString("F2", CultureInfo.InvariantCulture));
            sb.AppendLine();
        }
        return sb.ToString();
    }

    /// <summary>生成 CSV 文本（含表头）。</summary>
    public static string Build(DataBuffer filtered, DataBuffer raw) => Build(filtered, raw, out _);

    /// <summary>
    /// 保存 CSV。若 <paramref name="targetPath"/> 所在位置不可写（只读目录、被安全软件保护、
    /// 文件被占用等），自动改存到 <paramref name="fallbackDirectory"/>（缺省为“文档\MPU6050\exports”）。
    /// </summary>
    public static ExportResult Save(DataBuffer filtered, DataBuffer raw, string targetPath,
        string? fallbackDirectory = null)
    {
        string csv = Build(filtered, raw, out int rows);
        var utf8Bom = new UTF8Encoding(encoderShouldEmitUTF8Identifier: true);

        try
        {
            File.WriteAllText(targetPath, csv, utf8Bom);
            return new ExportResult(targetPath, Relocated: false, rows);
        }
        catch (Exception ex) when (ex is IOException or UnauthorizedAccessException
                                       or ArgumentException or NotSupportedException)
        {
            // 目标目录不可写 → 换一个确定可写的位置，用户至少能拿到数据
            string dir = DataPaths.ResolveWritableDirectory(
                fallbackDirectory ?? "",
                DataPaths.ExportsDirectory);

            string name = Path.GetFileName(targetPath);
            if (string.IsNullOrWhiteSpace(name)) name = $"export_data_{DateTime.Now:yyyyMMdd_HHmmss}.csv";
            string fallbackPath = UniquePath(Path.Combine(dir, name));

            File.WriteAllText(fallbackPath, csv, utf8Bom);
            return new ExportResult(fallbackPath, Relocated: true, rows);
        }
    }

    private static string UniquePath(string path)
    {
        if (!File.Exists(path)) return path;

        string dir = Path.GetDirectoryName(path) ?? "";
        string stem = Path.GetFileNameWithoutExtension(path);
        string ext = Path.GetExtension(path);
        for (int i = 1; i < 1000; i++)
        {
            string candidate = Path.Combine(dir, $"{stem}_{i}{ext}");
            if (!File.Exists(candidate)) return candidate;
        }
        return Path.Combine(dir, $"{stem}_{DateTime.Now:HHmmssfff}{ext}");
    }
}
