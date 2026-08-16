using System;
using System.IO;

namespace Mpu6050Host.Core.Logging;

/// <summary>轻量文件日志。写入 exe 同级的 logs/ 目录，失败静默（日志不影响主流程）。</summary>
public static class FileLog
{
    private static readonly object Gate = new();
    private static string? _path;

    public static void Init()
    {
        lock (Gate)
        {
            if (_path is not null) return;
            var dir = Path.Combine(AppContext.BaseDirectory, "logs");
            try
            {
                Directory.CreateDirectory(dir);
                _path = Path.Combine(dir, $"app_{DateTime.Now:yyyyMMdd}.log");
            }
            catch
            {
                _path = null; // 目录不可写（如只读位置），放弃文件日志
            }
        }
    }

    public static void Info(string msg) => Write("INFO ", msg);

    public static void Error(string msg) => Write("ERROR", msg);

    private static void Write(string level, string msg)
    {
        lock (Gate)
        {
            if (_path is null) return;
            try
            {
                File.AppendAllText(_path, $"{DateTime.Now:yyyy-MM-dd HH:mm:ss.fff} [{level}] {msg}{Environment.NewLine}");
            }
            catch
            {
                // 忽略：磁盘满/权限等问题不应中断采集
            }
        }
    }
}
