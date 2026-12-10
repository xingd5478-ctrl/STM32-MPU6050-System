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

    /// <summary>通道量纲。加计与陀螺的噪声系数单位不同；姿态角是角度而非角速率，
    /// Allan 方差的白噪声模型（σ ∝ τ^-1/2）对它不成立，故 IsRate=false 时禁用。</summary>
    private sealed record ChannelInfo(
        string Name, string RateUnit, string WalkUnit, string WalkName,
        string VarUnit, bool IsRate)
    {
        public override string ToString() => Name;
    }

    private static ChannelInfo Accel(string n) => new(n, "mg", "mg/√h", "VRW (速度随机游走)", "mg²", true);
    private static ChannelInfo Gyro(string n) => new(n, "°/s", "°/√h", "ARW (角度随机游走)", "°²", true);
    private static ChannelInfo Angle(string n) => new(n, "°", "", "", "", false);

    private static readonly ChannelInfo[] Channels =
    {
        Accel("AX"), Accel("AY"), Accel("AZ"),
        Angle("Pitch"), Angle("Roll"), Angle("Yaw"),
        Gyro("GX"), Gyro("GY"), Gyro("GZ"),
    };

    // 各通道在 CSV 中可能出现的列名，按优先级排列。不同来源的 CSV 列名与列序不一致
    // （自录 ax_mg 共 20 列、仓库基准 ax_g 共 15 列），一律按列名解析。
    private static readonly string[][] CsvNames =
    {
        new[] { "ax_mg", "ax_g" }, new[] { "ay_mg", "ay_g" }, new[] { "az_mg", "az_g" },
        new[] { "pitch_deg" }, new[] { "roll_deg" }, new[] { "yaw_deg" },
        new[] { "gx_dps" }, new[] { "gy_dps" }, new[] { "gz_dps" },
    };

    private readonly DataBuffer _buffer;
    private readonly ComboBox _chCombo = new();
    private readonly ScottPlot.WPF.WpfPlot _allanPlot = new();
    private readonly TextBox _info = new();
    private double[,]? _csvData;
    private string[]? _csvHeader;

    public AllanDialog(DataBuffer buffer)
    {
        _buffer = buffer;
        Title = "Allan 方差分析";
        Width = 900; Height = 620;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var root = new DockPanel { Margin = new Thickness(8) };

        var top = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 6) };
        top.Children.Add(new TextBlock { Text = "通道:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 4, 0) });
        foreach (var c in Channels) _chCombo.Items.Add(c);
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

    /// <summary>按名称选择通道，未知名称保持默认（供 CLI 出图调用）。</summary>
    public void SelectChannel(string name)
    {
        for (int i = 0; i < Channels.Length; i++)
            if (Channels[i].Name == name) { _chCombo.SelectedIndex = i; return; }
    }

    /// <summary>运行一次 Allan 分析并刷新界面（供 CLI 出图调用）。</summary>
    public void RunAnalysis() => Analyze();

    private void Analyze()
    {
        double[] data;
        double fs = SampleRate;
        int ch = _chCombo.SelectedIndex;
        var info = Channels[ch];

        if (!info.IsRate)
        {
            _allanPlot.Plot.Clear();
            _allanPlot.Refresh();
            _info.Text = $"{info.Name} 是姿态角（度），不是角速率。\n"
                       + "Allan 方差的白噪声模型（σ ∝ τ^-1/2）只适用于角速率或加速度，\n"
                       + "请改选 AX/AY/AZ（加计，mg）或 GX/GY/GZ（陀螺，°/s）。";
            return;
        }

        if (_csvData is not null)
        {
            var resolved = ResolveCsv(ch);
            if (resolved is null) { _info.Text = $"CSV 中找不到 {info.Name} 对应的列（候选：{string.Join("/", CsvNames[ch])}）"; return; }
            var (col, adj) = resolved.Value;
            info = adj;
            int rows = _csvData.GetLength(0);
            data = new double[rows];
            for (int r = 0; r < rows; r++) data[r] = _csvData[r, col];
        }
        else
        {
            var (_, d) = _buffer.GetChannel(ch);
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
        sb.AppendLine($"数据源: {(_csvData is not null ? "CSV" : "实时缓冲区（原始）")}  通道: {info.Name} ({info.RateUnit})  采样率: {fs:0} Hz");
        sb.AppendLine($"{info.WalkName}: {(double.IsNaN(res.AngleRandomWalk) ? "无法估计" : $"{res.AngleRandomWalk:F4} {info.WalkUnit}")}");
        sb.AppendLine($"零偏不稳定性: {res.BiasInstability:E6} {info.RateUnit}");
        if (!double.IsNaN(res.RateRandomWalk))
            sb.AppendLine($"RRW (速率随机游走): {res.RateRandomWalk:F4} {info.WalkUnit}");
        sb.AppendLine($"R_opt = {res.ROpt:E4} {info.VarUnit}   Q_opt = {(double.IsNaN(res.QOpt) ? "N/A" : res.QOpt.ToString("E4") + " " + info.VarUnit)}");
        _info.Text = sb.ToString();
    }

    private void LoadCsv()
    {
        var dlg = new OpenFileDialog { Filter = "CSV 文件 (*.csv)|*.csv" };
        if (dlg.ShowDialog() != true) return;

        try
        {
            var (header, data) = CsvReader.LoadMatrix(dlg.FileName);
            if (data.GetLength(0) < 100) { _info.Text = "CSV 有效行数不足（<100）"; return; }

            _csvHeader = header;
            _csvData = data;
            _info.Text = $"已加载 {data.GetLength(0)} 行 / {data.GetLength(1)} 列\n{Path.GetFileName(dlg.FileName)}";
        }
        catch (Exception ex)
        {
            _info.Text = $"CSV 加载失败: {ex.Message}";
        }
    }

    /// <summary>按列名解析通道列；加速度数据在 g 单位文件中改用 g 量纲标注。</summary>
    private (int Col, ChannelInfo Info)? ResolveCsv(int chIdx)
    {
        if (_csvHeader is null) return null;
        foreach (string name in CsvNames[chIdx])
        {
            int i = Array.IndexOf(_csvHeader, name);
            if (i < 0) continue;
            var info = Channels[chIdx];
            // "_g" 结尾且非 "_mg" 的加速度列以 g 计，量纲随之调整
            if (name.EndsWith("_g") && !name.EndsWith("_mg"))
                info = new ChannelInfo(info.Name, "g", "g/√h", info.WalkName, "g²", true);
            return (i, info);
        }
        return null;
    }
}
