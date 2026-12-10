using System;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Storage;

namespace Mpu6050Host.Dialogs;

/// <summary>数据导出对话框（CSV 格式，与记录格式一致，可被 Python/MATLAB 直接读取）。</summary>
public sealed class ExportDialog : Window
{
    private readonly DataBuffer _buffer;
    private readonly DataBuffer _bufferRaw;

    public ExportDialog(DataBuffer buffer, DataBuffer bufferRaw)
    {
        _buffer = buffer;
        _bufferRaw = bufferRaw;
        Title = "数据导出";
        Width = 480; Height = 270;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var sp = new StackPanel { Margin = new Thickness(16) };
        sp.Children.Add(new TextBlock
        {
            Text = "导出当前缓冲区数据为 CSV 文件。\n原始数据与滤波后数据各 9 通道。\n\n" +
                   $"默认保存到: {DataPaths.ExportsDirectory}\n" +
                   "若所选位置没有写入权限，会自动改存到上面的目录。",
            TextWrapping = TextWrapping.Wrap,
            Margin = new Thickness(0, 0, 0, 12),
        });

        var exportBtn = new Button { Content = "导出...", Height = 32 };
        exportBtn.Click += (_, _) => DoExport();
        sp.Children.Add(exportBtn);

        var cancelBtn = new Button { Content = "取消", Margin = new Thickness(0, 8, 0, 0) };
        cancelBtn.Click += (_, _) => Close();
        sp.Children.Add(cancelBtn);

        Content = sp;
    }

    private void DoExport()
    {
        if (_buffer.TotalCount <= 0)
        {
            MessageBox.Show("缓冲区无数据", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        // 初始目录用确定可写的“文档\MPU6050\exports”，不再沿用上次的位置
        // （上次可能在桌面/程序目录，正是 Windows 提示“没有权限在此位置中保存文件”的常见来源）
        string exportDir = DataPaths.ExportsDirectory;

        var dlg = new SaveFileDialog
        {
            Title = "导出 CSV 数据",
            Filter = "CSV 文件 (*.csv)|*.csv",
            DefaultExt = ".csv",
            AddExtension = true,
            OverwritePrompt = true,
            ValidateNames = true,
            RestoreDirectory = true, // 不改变进程当前目录
            InitialDirectory = exportDir,
            FileName = $"export_data_{DateTime.Now:yyyyMMdd_HHmmss}.csv",
        };
        if (dlg.ShowDialog() != true) return;

        try
        {
            var result = CsvExport.Save(_buffer, _bufferRaw, dlg.FileName, exportDir);

            if (result.Relocated)
            {
                MessageBox.Show(
                    $"所选位置无法写入（权限不足或被安全软件拦截），数据已改存到:\n{result.Path}\n\n共 {result.Rows} 点。",
                    "已改存到可写目录", MessageBoxButton.OK, MessageBoxImage.Information);
            }
            else
            {
                MessageBox.Show($"已导出 {result.Rows} 点\n{result.Path}", "导出完成",
                    MessageBoxButton.OK, MessageBoxImage.Information);
            }
            Close();
        }
        catch (Exception ex)
        {
            MessageBox.Show($"导出失败: {ex.Message}\n\n可尝试保存到“文档”文件夹。", "错误",
                MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }
}
