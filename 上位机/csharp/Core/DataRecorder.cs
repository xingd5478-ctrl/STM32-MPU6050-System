using System.Globalization;
using System.IO;
using System.Text;
using Mpu6050Host.Core.Storage;

namespace Mpu6050Host.Core;

/// <summary>CSV 数据记录器（线程安全）。</summary>
public sealed class DataRecorder
{
    private readonly object _lock = new();
    private StreamWriter? _writer;
    private string _baseDir;

    public bool IsRecording { get; private set; }
    public int PointCount { get; private set; }
    public string FilePath { get; private set; } = "";

    public DataRecorder(string? baseDir = null)
    {
        // 默认写在 exe 同级 recordings；该位置不可写（Program Files / 只读盘）时自动换到“文档”
        _baseDir = string.IsNullOrWhiteSpace(baseDir) ? DataPaths.RecordingsDirectory : baseDir;
    }

    /// <summary>开始记录，返回文件路径。目录不可写时自动改用可写目录。</summary>
    public string Start()
    {
        lock (_lock)
        {
            _baseDir = DataPaths.ResolveWritableDirectory(_baseDir, DataPaths.RecordingsDirectory);

            string ts = DateTime.Now.ToString("yyyyMMdd_HHmmss");
            FilePath = Path.Combine(_baseDir, $"mpu6050_{ts}.csv");
            try
            {
                _writer = new StreamWriter(FilePath, false, new UTF8Encoding(true));
            }
            catch (Exception ex) when (ex is IOException or UnauthorizedAccessException)
            {
                // 换一个可写目录再试一次，仍失败则把原因交给界面提示
                string retryDir = DataPaths.ResolveWritableDirectory(
                    Path.Combine(DataPaths.DocumentsDirectory, "recordings"),
                    Path.Combine(DataPaths.TempDirectory, "recordings"));
                _baseDir = retryDir;
                FilePath = Path.Combine(_baseDir, $"mpu6050_{ts}.csv");
                _writer = new StreamWriter(FilePath, false, new UTF8Encoding(true));
            }

            _writer.WriteLine(CsvExport.Header);
            IsRecording = true;
            PointCount = 0;
            return FilePath;
        }
    }

    /// <summary>写入一帧数据。raw 与 filtered 各 9 通道。</summary>
    public void Write(double t, int frame, ReadOnlySpan<double> raw, ReadOnlySpan<double> filtered)
    {
        if (!IsRecording || _writer is null) return;

        var sb = new StringBuilder();
        sb.Append(t.ToString("F3", CultureInfo.InvariantCulture)).Append(',');
        sb.Append(frame);
        Append9(sb, raw);
        Append9(sb, filtered);

        lock (_lock)
        {
            if (!IsRecording || _writer is null) return;
            try
            {
                _writer.WriteLine(sb.ToString());
                PointCount++;
                if (PointCount % 100 == 0)
                    _writer.Flush();
            }
            catch
            {
                // 写失败（磁盘满等）：停止记录但不中断串口数据接收
                IsRecording = false;
                try { _writer.Close(); } catch { /* 忽略 */ }
                _writer = null;
            }
        }
    }

    private static void Append9(StringBuilder sb, ReadOnlySpan<double> v)
    {
        for (int i = 0; i < 9; i++)
        {
            double val = i < v.Length ? v[i] : 0.0;
            sb.Append(',').Append(val.ToString("F2", CultureInfo.InvariantCulture));
        }
    }

    /// <summary>停止记录，返回 (文件路径, 点数)。</summary>
    public (string Path, int Count) Stop()
    {
        lock (_lock)
        {
            if (_writer is not null)
            {
                _writer.Flush();
                _writer.Close();
                _writer = null;
            }
            IsRecording = false;
            return (FilePath, PointCount);
        }
    }
}
