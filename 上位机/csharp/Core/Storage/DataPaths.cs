using System;
using System.IO;

namespace Mpu6050Host.Core.Storage;

/// <summary>
/// 数据目录解析。
///
/// 上位机被放在 Program Files、只读 U 盘，或桌面/文档被安全软件（受控文件夹访问、
/// 第三方杀软）保护时，直接往这些位置写文件会被系统拒绝，Windows 就会弹出
/// “你没有权限在此位置中保存文件”。因此这里按
/// “exe 同级目录 → 文档\MPU6050 → 临时目录”的顺序，挑第一个**真正可写**的目录，
/// 避免把保存失败甩给用户。
/// </summary>
public static class DataPaths
{
    private const string AppFolder = "MPU6050";
    private static readonly object Gate = new();

    private static string? _recordingsDir;
    private static string? _exportsDir;

    /// <summary>exe 所在目录（安装目录可能是只读的）。</summary>
    public static string BaseDirectory => AppContext.BaseDirectory;

    /// <summary>“文档\MPU6050”。文档被重定向到 OneDrive 时同样指向真实位置。</summary>
    public static string DocumentsDirectory
    {
        get
        {
            string docs = Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments);
            if (string.IsNullOrWhiteSpace(docs)) docs = BaseDirectory;
            return Path.Combine(docs, AppFolder);
        }
    }

    /// <summary>最后兜底：当前用户的临时目录。</summary>
    public static string TempDirectory => Path.Combine(Path.GetTempPath(), AppFolder);

    /// <summary>连续记录目录：优先 exe 同级 recordings（便携版习惯），不可写则退到文档。</summary>
    public static string RecordingsDirectory
    {
        get
        {
            lock (Gate)
            {
                return _recordingsDir ??= ResolveWritableDirectory(
                    Path.Combine(BaseDirectory, "recordings"),
                    Path.Combine(DocumentsDirectory, "recordings"),
                    Path.Combine(TempDirectory, "recordings"));
            }
        }
    }

    /// <summary>导出目录：默认放文档，避免默认落在桌面/程序目录时被系统拒绝。</summary>
    public static string ExportsDirectory
    {
        get
        {
            lock (Gate)
            {
                return _exportsDir ??= ResolveWritableDirectory(
                    Path.Combine(DocumentsDirectory, "exports"),
                    Path.Combine(BaseDirectory, "exports"),
                    Path.Combine(TempDirectory, "exports"));
            }
        }
    }

    /// <summary>从候选目录里挑第一个可写目录；全都不可写时退回临时目录（仍失败则由调用方处理）。</summary>
    public static string ResolveWritableDirectory(params string[] candidates)
    {
        foreach (string dir in candidates)
        {
            if (string.IsNullOrWhiteSpace(dir)) continue;
            if (TryPrepareDirectory(dir)) return dir;
        }

        string temp = TempDirectory;
        Directory.CreateDirectory(temp);
        return temp;
    }

    /// <summary>
    /// 确保目录存在且当前进程能写入：创建目录后实际写一个探测文件再删掉。
    /// 只读目录、文件占位、被安全软件保护的目录都会返回 false。
    /// </summary>
    public static bool TryPrepareDirectory(string dir)
    {
        try
        {
            if (string.IsNullOrWhiteSpace(dir)) return false;
            if (File.Exists(dir)) return false; // 同名文件占着，建不了目录
            Directory.CreateDirectory(dir);

            string probe = Path.Combine(dir, $".write_probe_{Guid.NewGuid():N}");
            using (new FileStream(probe, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
            }
            File.Delete(probe);
            return true;
        }
        catch
        {
            return false;
        }
    }

    /// <summary>目录是否可写（不存在时会尝试创建）。</summary>
    public static bool IsWritableDirectory(string dir) => TryPrepareDirectory(dir);
}
