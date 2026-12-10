using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Dialogs;

/// <summary>滤波对比对话框。</summary>
public sealed class FilterCompareDialog : Window
{
    private static readonly string[] ChannelNames =
        { "AX", "AY", "AZ", "Pitch", "Roll", "Yaw", "GX", "GY", "GZ" };
    private static readonly string[] Palette =
        { "#e41a1c", "#377eb8", "#4daf4a", "#984ea3", "#ff7f00" };

    private readonly DataBuffer _buffer;
    private readonly ComboBox _chCombo = new();
    private readonly ScottPlot.WPF.WpfPlot _plot = new();
    private readonly TextBox _result = new();
    private readonly Button _runBtn;

    public FilterCompareDialog(DataBuffer buffer)
    {
        _buffer = buffer;
        Title = "滤波对比";
        Width = 1000; Height = 700;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var root = new DockPanel { Margin = new Thickness(8) };

        var top = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 6) };
        top.Children.Add(new TextBlock { Text = "通道:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 4, 0) });
        foreach (string n in ChannelNames) _chCombo.Items.Add(n);
        _chCombo.SelectedIndex = 0;
        _chCombo.Width = 100;
        top.Children.Add(_chCombo);
        _runBtn = new Button { Content = "运行对比", Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(10, 2, 10, 2) };
        _runBtn.Click += async (_, _) => await RunAsync();
        top.Children.Add(_runBtn);
        DockPanel.SetDock(top, Dock.Top);
        root.Children.Add(top);

        _result.FontFamily = new FontFamily("Consolas");
        _result.FontSize = 11;
        _result.IsReadOnly = true;
        _result.Height = 200;
        DockPanel.SetDock(_result, Dock.Bottom);
        root.Children.Add(_result);

        root.Children.Add(_plot);
        Content = root;
    }

    /// <summary>按名称选择通道（供 CLI 出图调用）。</summary>
    public void SelectChannel(string name)
    {
        int i = Array.IndexOf(ChannelNames, name);
        if (i >= 0) _chCombo.SelectedIndex = i;
    }

    /// <summary>运行一次滤波对比并刷新界面（供 CLI 出图调用，需在处理消息的线程上等待）。</summary>
    public Task RunForShot() => RunAsync();

    private async Task RunAsync()
    {
        var (_, d) = _buffer.GetChannel(_chCombo.SelectedIndex);
        if (d.Length < 10)
        {
            MessageBox.Show("数据不足（<10 点）", "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        _runBtn.IsEnabled = false;
        _runBtn.Content = "运行中...";

        double[] data = d.Length > 5000 ? d.Take(5000).ToArray() : d;

        var results = await Task.Run(() => FilterComparison.Run(data, 100.0));
        var ordered = results.OrderByDescending(r => r.Snr).ToList();

        _plot.Plot.Clear();
        // 原始曲线
        var orig = _plot.Plot.Add.Scatter(
            data.Take(500).Select((_, i) => (double)i).ToArray(),
            data.Take(500).ToArray(), ScottPlot.Color.FromHex("#000000"));
        orig.LineWidth = 2;
        orig.LegendText = "原始";

        int idx = 0;
        foreach (var r in ordered.Take(5))
        {
            var sp = _plot.Plot.Add.Scatter(
                data.Take(500).Select((_, i) => (double)i).ToArray(),
                r.Filtered.Take(500).ToArray(), ScottPlot.Color.FromHex(Palette[idx]));
            sp.LegendText = $"{r.Name} (SNR={r.Snr:0.0})";
            idx++;
        }
        _plot.Plot.ShowLegend();
        PlotStyle.ApplyChineseFont(_plot.Plot);
        _plot.Plot.Axes.AutoScale();
        _plot.Refresh();

        var sb = new System.Text.StringBuilder();
        sb.AppendLine("名称\t参数\tRMSE\tSNR(dB)\t耗时(ms)");
        foreach (var r in ordered)
            sb.AppendLine($"{r.Name}\t{r.ParamStr}\t{r.Rmse:F4}\t{(double.IsPositiveInfinity(r.Snr) ? "inf" : r.Snr.ToString("F2"))}\t{r.TimeMs:F2}");
        _result.Text = sb.ToString();

        _runBtn.IsEnabled = true;
        _runBtn.Content = "运行对比";
    }
}
