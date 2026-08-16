using System.Globalization;
using System.IO;

namespace Mpu6050Host.Core;

/// <summary>轻量 CSV 读取器：按列名加载数值数据，供 CLI 与测试复用。</summary>
public static class CsvReader
{
    public static string[] ReadHeader(string path)
    {
        using var r = new StreamReader(path);
        var line = r.ReadLine() ?? throw new InvalidDataException("CSV 为空");
        return line.Split(',');
    }

    /// <summary>加载单列数值。</summary>
    public static double[] LoadColumn(string path, string columnName)
    {
        using var r = new StreamReader(path);
        var header = (r.ReadLine() ?? throw new InvalidDataException("CSV 为空")).Split(',');
        int col = Array.IndexOf(header, columnName);
        if (col < 0) throw new InvalidDataException($"列 '{columnName}' 不存在");

        var values = new List<double>(800_000);
        while (r.ReadLine() is { } line)
        {
            var parts = line.Split(',');
            if (parts.Length > col &&
                double.TryParse(parts[col], NumberStyles.Float, CultureInfo.InvariantCulture, out var v))
                values.Add(v);
        }
        return values.ToArray();
    }

    /// <summary>加载多列数值，返回 data[channel, sample]。</summary>
    public static double[,] LoadColumns(string path, params string[] columnNames)
    {
        using var r = new StreamReader(path);
        var header = (r.ReadLine() ?? throw new InvalidDataException("CSV 为空")).Split(',');
        var cols = new int[columnNames.Length];
        for (int i = 0; i < columnNames.Length; i++)
        {
            cols[i] = Array.IndexOf(header, columnNames[i]);
            if (cols[i] < 0) throw new InvalidDataException($"列 '{columnNames[i]}' 不存在");
        }

        var rows = new List<double[]>(800_000);
        while (r.ReadLine() is { } line)
        {
            var parts = line.Split(',');
            var row = new double[columnNames.Length];
            bool ok = true;
            for (int i = 0; i < columnNames.Length; i++)
            {
                if (parts.Length <= cols[i] ||
                    !double.TryParse(parts[cols[i]], NumberStyles.Float, CultureInfo.InvariantCulture, out row[i]))
                {
                    ok = false;
                    break;
                }
            }
            if (ok) rows.Add(row);
        }

        var data = new double[columnNames.Length, rows.Count];
        for (int i = 0; i < rows.Count; i++)
            for (int c = 0; c < columnNames.Length; c++)
                data[c, i] = rows[i][c];
        return data;
    }
}
