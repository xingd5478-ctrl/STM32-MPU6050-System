using System.Windows;
using System.Windows.Controls;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Dialogs;

/// <summary>时频图（STFT 频谱图 + Welch PSD）对话框。</summary>
public sealed class SpectrogramDialog : Window
{
    private static readonly string[] ChannelNames =
        { "AX", "AY", "AZ", "Pitch", "Roll", "Yaw", "GX", "GY", "GZ" };

    private readonly DataBuffer _buffer;
    private readonly ComboBox _chCombo = new();
    private readonly ComboBox _nfftCombo = new();
    private readonly ScottPlot.WPF.WpfPlot _specPlot = new();
    private readonly ScottPlot.WPF.WpfPlot _psdPlot = new();

    public SpectrogramDialog(DataBuffer buffer)
    {
        _buffer = buffer;
        Title = "时频图 (Spectrogram)";
        Width = 900; Height = 650;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var root = new DockPanel { Margin = new Thickness(8) };

        var top = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 6) };
        top.Children.Add(new TextBlock { Text = "通道:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 4, 0) });
        foreach (string n in ChannelNames) _chCombo.Items.Add(n);
        _chCombo.SelectedIndex = 0;
        _chCombo.Width = 100;
        top.Children.Add(_chCombo);
        top.Children.Add(new TextBlock { Text = "NFFT:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 0, 4, 0) });
        foreach (int v in new[] { 32, 64, 128, 256, 512, 1024 }) _nfftCombo.Items.Add(v.ToString());
        _nfftCombo.SelectedItem = "128";
        _nfftCombo.Width = 70;
        top.Children.Add(_nfftCombo);
        var runBtn = new Button { Content = "分析", Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(10, 2, 10, 2) };
        runBtn.Click += (_, _) => Analyze();
        top.Children.Add(runBtn);
        DockPanel.SetDock(top, Dock.Top);
        root.Children.Add(top);

        var grid = new Grid();
        grid.RowDefinitions.Add(new RowDefinition { Height = new GridLength(2, GridUnitType.Star) });
        grid.RowDefinitions.Add(new RowDefinition { Height = new GridLength(1, GridUnitType.Star) });
        Grid.SetRow(_specPlot, 0);
        Grid.SetRow(_psdPlot, 1);
        grid.Children.Add(_specPlot);
        grid.Children.Add(_psdPlot);
        root.Children.Add(grid);

        _specPlot.Plot.Title("频谱图 (dB)");
        _specPlot.Plot.XLabel("时间 (s)");
        _specPlot.Plot.YLabel("频率 (Hz)");
        _psdPlot.Plot.Title("Welch PSD");
        _psdPlot.Plot.XLabel("频率 (Hz)");
        _psdPlot.Plot.YLabel("功率谱密度");
        PlotStyle.ApplyChineseFont(_specPlot.Plot);
        PlotStyle.ApplyChineseFont(_psdPlot.Plot);

        Content = root;
    }

    /// <summary>按名称选择通道（供 CLI 出图调用）。</summary>
    public void SelectChannel(string name)
    {
        int i = Array.IndexOf(ChannelNames, name);
        if (i >= 0) _chCombo.SelectedIndex = i;
    }

    /// <summary>运行一次时频分析并刷新界面（供 CLI 出图调用）。</summary>
    public void RunAnalysis() => Analyze();

    private void Analyze()
    {
        var (_, d) = _buffer.GetChannel(_chCombo.SelectedIndex);
        int nfft = int.Parse(_nfftCombo.Text);
        if (d.Length < nfft)
        {
            MessageBox.Show($"数据不足：当前 {d.Length} 点，NFFT 需要 {nfft} 点。请减小 NFFT 或先采集/回放更多数据。",
                "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }

        var (freqs, times, sxxDb) = Spectral.ComputeSpectrogram(d, 100.0, nfft);

        // Heatmap：行=频率(Y)，列=时间(X)
        int nFreq = freqs.Length, nTime = times.Length;
        var hm = new double[nFreq, nTime];
        for (int f = 0; f < nFreq; f++)
            for (int t = 0; t < nTime; t++)
                hm[f, t] = sxxDb[t, f];

        _specPlot.Plot.Clear();
        PlotStyle.ApplyChineseFont(_specPlot.Plot);
        var heat = _specPlot.Plot.Add.Heatmap(hm);
        heat.Extent = new ScottPlot.CoordinateRect(
            times[0], times[^1], freqs[^1], freqs[0]);
        _specPlot.Refresh();

        var (fpsd, psdDb) = Spectral.ComputeWelchPsd(d, 100.0, nfft * 2);

        _psdPlot.Plot.Clear();
        PlotStyle.ApplyChineseFont(_psdPlot.Plot);
        _psdPlot.Plot.Add.Scatter(fpsd, psdDb, ScottPlot.Color.FromHex("#1f77b4"));
        _psdPlot.Plot.YLabel("PSD (dB)");
        _psdPlot.Plot.Axes.AutoScale();
        _psdPlot.Refresh();
    }
}
