using System.Globalization;
using System.IO;
using System.Text;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;
using Mpu6050Host.Core;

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
        Width = 420; Height = 200;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var sp = new StackPanel { Margin = new Thickness(16) };
        sp.Children.Add(new TextBlock
        {
            Text = "导出当前缓冲区数据为 CSV 文件。\n原始数据与滤波后数据各 9 通道。",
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

        var dlg = new SaveFileDialog
        {
            Filter = "CSV 文件 (*.csv)|*.csv",
            FileName = $"export_data_{DateTime.Now:yyyyMMdd_HHmmss}.csv",
        };
        if (dlg.ShowDialog() != true) return;

        try
        {
            var (t, filt) = _buffer.GetAll();
            var (_, raw) = _bufferRaw.GetAll();

            var sb = new StringBuilder();
            sb.AppendLine(
                "time,frame,ax_mg,ay_mg,az_mg,pitch_deg,roll_deg,yaw_deg,gx_dps,gy_dps,gz_dps," +
                "ax_filt,ay_filt,az_filt,pitch_filt,roll_filt,yaw_filt,gx_filt,gy_filt,gz_filt");

            int n = t.Length;
            for (int i = 0; i < n; i++)
            {
                sb.Append(t[i].ToString("F3", CultureInfo.InvariantCulture)).Append(',');
                sb.Append(i);
                for (int ch = 0; ch < 9; ch++)
                    sb.Append(',').Append(raw[ch][i].ToString("F2", CultureInfo.InvariantCulture));
                for (int ch = 0; ch < 9; ch++)
                    sb.Append(',').Append(filt[ch][i].ToString("F2", CultureInfo.InvariantCulture));
                sb.AppendLine();
            }

            File.WriteAllText(dlg.FileName, sb.ToString(), new UTF8Encoding(true));
            MessageBox.Show($"已导出 {n} 点\n{dlg.FileName}", "导出完成",
                MessageBoxButton.OK, MessageBoxImage.Information);
            Close();
        }
        catch (Exception ex)
        {
            MessageBox.Show($"导出失败: {ex.Message}", "错误", MessageBoxButton.OK, MessageBoxImage.Error);
        }
    }
}
