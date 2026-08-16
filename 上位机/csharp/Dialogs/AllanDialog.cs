using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Microsoft.Win32;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Dialogs;

/// <summary>Allan 方差分析对话框（双数据源：实时缓冲区 / CSV）。</summary>
public sealed class AllanDialog : Window
{
    private const double SampleRate = 100.0;
    private static readonly string[] ChannelNames =
        { "AX", "AY", "AZ", "Pitch", "Roll", "Yaw", "GX", "GY", "GZ" };
    // C# 自录 CSV 的列映射（20 列）：AX=2..GZ=10
    private static readonly int[] CsvChannelMap = { 2, 3, 4, 5, 6, 7, 8, 9, 10 };

    private readonly DataBuffer _buffer;
    private readonly ComboBox _chCombo = new();
    private readonly ScottPlot.WPF.WpfPlot _allanPlot = new();
    private readonly TextBox _info = new();
    private double[,]? _csvData;
    private int _csvColCount;

    public AllanDialog(DataBuffer buffer)
    {
        _buffer = buffer;
        Title = "Allan 方差分析";
        Width = 900; Height = 620;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var root = new DockPanel { Margin = new Thickness(8) };

        var top = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 6) };
        top.Children.Add(new TextBlock { Text = "通道:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 4, 0) });
        foreach (string n in ChannelNames) _chCombo.Items.Add(n);
        _chCombo.SelectedIndex = 0;
        _chCombo.Width = 100;
        top.Children.Add(_chCombo);
        var loadBtn = new Button { Content = "从 CSV 加载", Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(10, 2, 10, 2) };
        loadBtn.Click += (_, _) => LoadCsv();
        top.Children.Add(loadBtn);
        var runBtn = new Button { Content = "运行 Allan 分析", Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(10, 2, 10, 2) };
        runBtn.Click += (_, _) => Analyze();
        top.Children.Add(runBtn);

        DockPanel.SetDock(top, Dock.Top);
        root.Children.Add(top);

        _info.FontFamily = new FontFamily("Consolas");
        _info.FontSize = 11;
        _info.IsReadOnly = true;
        _info.Height = 130;
        DockPanel.SetDock(_info, Dock.Bottom);
        root.Children.Add(_info);

        _allanPlot.Plot.Title("Allan 方差");
        _allanPlot.Plot.XLabel("τ (s)");
        _allanPlot.Plot.YLabel("σ(τ)");
        PlotStyle.ApplyChineseFont(_allanPlot.Plot);
        root.Children.Add(_allanPlot);

        Content = root;
    }

    private void Analyze()
    {
        double[] data;
        double fs = SampleRate;

        if (_csvData is not null)
        {
            int ch = _chCombo.SelectedIndex;
            int col = CsvChannelMap[ch];
            if (col >= _csvColCount) { _info.Text = "CSV 列数不足"; return; }
            int rows = _csvData.GetLength(0);
            data = new double[rows];
            for (int r = 0; r < rows; r++) data[r] = _csvData[r, col];
        }
        else
        {
            var (_, d) = _buffer.GetChannel(_chCombo.SelectedIndex);
            if (d.Length < 100) { _info.Text = "数据不足（<100 点），请先采集或加载 CSV"; return; }
            data = d;
        }

        var res = AllanVariance.Analyze(data, fs);

        _allanPlot.Plot.Clear();
        var logTau = res.Tau.Select(Math.Log10).ToArray();
        var logAdev = res.Adev.Select(Math.Log10).ToArray();
        var sp = _allanPlot.Plot.Add.Scatter(logTau, logAdev, ScottPlot.Color.FromHex("#1f77b4"));
        sp.LineWidth = 1.5f;
        _allanPlot.Plot.XLabel("log10(τ)");
        _allanPlot.Plot.YLabel("log10(σ)");
        PlotStyle.ApplyChineseFont(_allanPlot.Plot);
        _allanPlot.Plot.Axes.AutoScale();
        _allanPlot.Refresh();

        var sb = new System.Text.StringBuilder();
        sb.AppendLine($"数据源: {(_csvData is not null ? "CSV" : "实时缓冲区")}  通道: {ChannelNames[_chCombo.SelectedIndex]}  采样率: {fs:0} Hz");
        sb.AppendLine($"ARW (角度随机游走): {(double.IsNaN(res.AngleRandomWalk) ? "无法估计" : $"{res.AngleRandomWalk:F4} °/√h")}");
        sb.AppendLine($"零偏不稳定性: {res.BiasInstability:F6} °/s");
        if (!double.IsNaN(res.RateRandomWalk))
            sb.AppendLine($"RRW (速率随机游走): {res.RateRandomWalk:F4} (°/s)/√h");
        sb.AppendLine($"R_opt = {res.ROpt:E4}   Q_opt = {(double.IsNaN(res.QOpt) ? "N/A" : res.QOpt.ToString("E4"))}");
        _info.Text = sb.ToString();
    }

    private void LoadCsv()
    {
        var dlg = new OpenFileDialog { Filter = "CSV 文件 (*.csv)|*.csv" };
        if (dlg.ShowDialog() != true) return;

        try
        {
            var lines = File.ReadAllLines(dlg.FileName);
            if (lines.Length < 2) { _info.Text = "CSV 无数据"; return; }

            // 用数据行的实际列数（Python 版 header 17 列但数据 20 列，不能信 header）
            var rows = new List<double[]>();
            foreach (string line in lines.Skip(1))
            {
                var parts = line.Split(',');
                var row = new double[parts.Length];
                bool ok = true;
                for (int c = 0; c < parts.Length; c++)
                {
                    if (!double.TryParse(parts[c], System.Globalization.NumberStyles.Float,
                        System.Globalization.CultureInfo.InvariantCulture, out row[c]))
                    { ok = false; break; }
                }
                if (ok) rows.Add(row);
            }

            if (rows.Count < 100) { _info.Text = "CSV 有效行数不足（<100）"; return; }

            _csvColCount = rows[0].Length;
            _csvData = new double[rows.Count, _csvColCount];
            for (int r = 0; r < rows.Count; r++)
                for (int c = 0; c < _csvColCount; c++)
                    _csvData[r, c] = rows[r][c];

            _info.Text = $"已加载 {rows.Count} 行 / {_csvColCount} 列\n{Path.GetFileName(dlg.FileName)}";
        }
        catch (Exception ex)
        {
            _info.Text = $"CSV 加载失败: {ex.Message}";
        }
    }
}
