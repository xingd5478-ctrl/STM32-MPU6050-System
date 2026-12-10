using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using Microsoft.Win32;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Ai;
using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Dialogs;

/// <summary>
/// 智能诊断对话框：对选定的角速率/加速度通道自动给出噪声水平、异常模式与滤波
/// 参数建议。数据源支持实时缓冲（原始）与 CSV 文件，与 Allan 分析保持同一口径。
/// </summary>
public sealed class DiagnosticsDialog : Window
{
    private const double SampleRate = 100.0;

    /// <summary>参与诊断的通道。仅角速率与加速度（Allan 白噪声模型成立）。
    /// Candidates 为 CSV 中该通道可能出现过的列名，按优先级排列；不同来源的 CSV
    /// 列名与列序不一致（自录 ax_mg、仓库基准 ax_g），一律按列名解析。</summary>
    private sealed record ChannelInfo(string Name, int BufferIndex, string[] Candidates)
    {
        public override string ToString() => Name;
    }

    private static readonly ChannelInfo[] Channels =
    {
        new("AX", 0, new[] { "ax_mg", "ax_g" }),
        new("AY", 1, new[] { "ay_mg", "ay_g" }),
        new("AZ", 2, new[] { "az_mg", "az_g" }),
        new("GX", 6, new[] { "gx_dps" }),
        new("GY", 7, new[] { "gy_dps" }),
        new("GZ", 8, new[] { "gz_dps" }),
    };

    private static readonly Brush OkBrush = new SolidColorBrush(Color.FromRgb(0x2E, 0x7D, 0x32));
    private static readonly Brush InfoBrush = new SolidColorBrush(Color.FromRgb(0x15, 0x65, 0xC0));
    private static readonly Brush WarnBrush = new SolidColorBrush(Color.FromRgb(0xE6, 0x7E, 0x22));
    private static readonly Brush CritBrush = new SolidColorBrush(Color.FromRgb(0xC6, 0x28, 0x28));

    private readonly DataBuffer _buffer;
    private readonly ComboBox _chCombo = new();
    private readonly StackPanel _findingsPanel = new();
    private readonly StackPanel _recPanel = new();
    private readonly TextBox _summary = new();
    private readonly CheckBox _aiCheck = new() { Content = "用生成式AI润色结论（需联网与 DEEPSEEK_API_KEY）", Margin = new Thickness(0, 4, 0, 0) };
    private readonly TextBlock _statusText = new() { Foreground = Brushes.Gray, FontSize = 11, Margin = new Thickness(0, 4, 0, 0), TextWrapping = TextWrapping.Wrap };

    private double[,]? _csvData;
    private string[]? _csvHeader;
    private DiagnosisReport? _report;

    public DiagnosticsDialog(DataBuffer buffer)
    {
        _buffer = buffer;
        Title = "智能诊断";
        Width = 940; Height = 640;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var root = new DockPanel { Margin = new Thickness(8) };

        var top = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 6) };
        top.Children.Add(new TextBlock { Text = "通道:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 4, 0) });
        foreach (var c in Channels) _chCombo.Items.Add(c);
        _chCombo.SelectedIndex = 5;
        _chCombo.Width = 100;
        top.Children.Add(_chCombo);
        var loadBtn = new Button { Content = "从 CSV 加载", Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(10, 2, 10, 2) };
        loadBtn.Click += (_, _) => LoadCsv();
        top.Children.Add(loadBtn);
        var runBtn = new Button { Content = "运行智能诊断", Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(10, 2, 10, 2) };
        runBtn.Click += (_, _) => Analyze();
        top.Children.Add(runBtn);
        top.Children.Add(_aiCheck);
        var aiBtn = new Button { Content = "AI 润色", Margin = new Thickness(8, 4, 0, 0), Padding = new Thickness(10, 1, 10, 1) };
        aiBtn.Click += (_, _) => _ = NarrateAsync();
        top.Children.Add(aiBtn);
        DockPanel.SetDock(top, Dock.Top);
        root.Children.Add(top);

        _summary.FontFamily = new FontFamily("Microsoft YaHei UI");
        _summary.FontSize = 12;
        _summary.IsReadOnly = true;
        _summary.TextWrapping = TextWrapping.Wrap;
        _summary.Height = 132;
        _summary.VerticalScrollBarVisibility = ScrollBarVisibility.Auto;
        var bottom = new StackPanel();
        bottom.Children.Add(new TextBlock { Text = "诊断小结", FontWeight = FontWeights.Bold });
        bottom.Children.Add(_summary);
        bottom.Children.Add(_statusText);
        DockPanel.SetDock(bottom, Dock.Bottom);
        root.Children.Add(bottom);

        var grid = new Grid();
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

        grid.Children.Add(BuildPanel("异常与噪声发现", _findingsPanel, 0));
        grid.Children.Add(BuildPanel("处置建议", _recPanel, 1));
        root.Children.Add(grid);

        Content = root;
    }

    private static GroupBox BuildPanel(string title, StackPanel inner, int col)
    {
        var sv = new ScrollViewer { VerticalScrollBarVisibility = ScrollBarVisibility.Auto, Padding = new Thickness(6) };
        sv.Content = inner;
        var box = new GroupBox { Header = title, Padding = new Thickness(6), Margin = new Thickness(4) };
        box.Content = sv;
        Grid.SetColumn(box, col);
        return box;
    }

    private void Analyze()
    {
        var info = Channels[_chCombo.SelectedIndex];
        double[] data;
        string unit;

        if (_csvData is not null)
        {
            var resolved = ResolveColumn(info);
            if (resolved is null) { SetStatus($"CSV 中找不到 {info.Name} 对应的列（候选：{string.Join("/", info.Candidates)}）"); return; }
            var (col, u) = resolved.Value;
            unit = u;
            int rows = _csvData.GetLength(0);
            data = new double[rows];
            for (int r = 0; r < rows; r++) data[r] = _csvData[r, col];
        }
        else
        {
            var (_, d) = _buffer.GetChannel(info.BufferIndex);
            if (d.Length < 100) { SetStatus("数据不足（<100 点），请先采集或从 CSV 加载"); return; }
            data = d;
            unit = info.Name.StartsWith('G') ? "°/s" : "mg";
        }

        _report = Diagnostics.Run(data, SampleRate, info.Name, unit);
        RenderFindings(_report);
        RenderRecommendations(_report);
        _summary.Text = _report.Summary;
        SetStatus($"完成：{data.Length} 点，整体评估 {LevelName(_report.WorstLevel)}"
                + (_csvData is not null ? "（数据源：CSV）" : "（数据源：实时缓冲原始）"));
    }

    private void RenderFindings(DiagnosisReport r)
    {
        _findingsPanel.Children.Clear();
        if (r.Findings.Count == 0)
        {
            _findingsPanel.Children.Add(new TextBlock { Text = "未发现异常。", Foreground = OkBrush });
            return;
        }
        foreach (var f in r.Findings.OrderByDescending(x => x.Level))
        {
            var tb = new TextBlock
            {
                TextWrapping = TextWrapping.Wrap,
                Margin = new Thickness(0, 0, 0, 8),
                Foreground = BrushFor(f.Level),
            };
            tb.Inlines.Add(new System.Windows.Documents.Run($"[{LevelName(f.Level)}] {f.Category}\n") { FontWeight = FontWeights.Bold });
            tb.Inlines.Add(new System.Windows.Documents.Run(f.Message));
            _findingsPanel.Children.Add(tb);
        }
    }

    private void RenderRecommendations(DiagnosisReport r)
    {
        _recPanel.Children.Clear();
        foreach (var rec in r.Recommendations)
        {
            var tb = new TextBlock { TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 8) };
            tb.Inlines.Add(new System.Windows.Documents.Run($"● {rec.Filter}  {rec.Parameter}\n") { FontWeight = FontWeights.Bold, Foreground = InfoBrush });
            tb.Inlines.Add(new System.Windows.Documents.Run(rec.Reason));
            _recPanel.Children.Add(tb);
        }
    }

    private async Task NarrateAsync()
    {
        if (_report is null) { SetStatus("请先运行智能诊断"); return; }
        if (!_aiCheck.IsChecked.GetValueOrDefault()) { SetStatus("请先勾选「用生成式AI润色结论」"); return; }

        SetStatus("正在请求生成式AI…");
        var text = await AiNarrator.NarrateAsync(_report);
        if (text is null)
        {
            SetStatus($"AI 润色未完成：{AiNarrator.LastError}（已保留规则版小结）");
            return;
        }
        _summary.Text = text;
        SetStatus($"AI 润色完成（模型：{AiNarrator.LastModel}）");
    }

    private void LoadCsv()
    {
        var dlg = new OpenFileDialog { Filter = "CSV 文件 (*.csv)|*.csv" };
        if (dlg.ShowDialog() != true) return;
        try
        {
            var (header, data) = CsvReader.LoadMatrix(dlg.FileName);
            if (data.GetLength(0) < 100) { SetStatus("CSV 有效行数不足（<100）"); return; }
            _csvHeader = header;
            _csvData = data;
            SetStatus($"已加载 {data.GetLength(0)} 行 / {data.GetLength(1)} 列：{Path.GetFileName(dlg.FileName)}");
        }
        catch (Exception ex)
        {
            SetStatus($"CSV 加载失败: {ex.Message}");
        }
    }

    // ── 脚本化入口（供 CLI 出图 / 自动化测试调用，绕过文件对话框） ──

    /// <summary>直接注入 CSV 表头与数据矩阵。</summary>
    public void SetCsvData(string[] header, double[,] data)
    {
        _csvHeader = header;
        _csvData = data;
    }

    /// <summary>按列名解析通道列与单位；表中无匹配列时返回 null。</summary>
    private (int Col, string Unit)? ResolveColumn(ChannelInfo ch)
    {
        if (_csvHeader is null) return null;
        foreach (var cand in ch.Candidates)
        {
            int i = Array.IndexOf(_csvHeader, cand);
            if (i >= 0) return (i, UnitOf(cand));
        }
        return null;
    }

    private static string UnitOf(string columnName) =>
        columnName.Contains("_mg") ? "mg"
        : columnName.Contains("_dps") ? "°/s"
        : columnName.EndsWith("_g") ? "g"
        : "";

    /// <summary>按名称选择通道，未知名称保持默认。</summary>
    public void SelectChannel(string name)
    {
        for (int i = 0; i < Channels.Length; i++)
            if (Channels[i].Name == name) { _chCombo.SelectedIndex = i; return; }
    }

    /// <summary>运行一次诊断并刷新界面。</summary>
    public void RunDiagnosis() => Analyze();

    private void SetStatus(string s) => _statusText.Text = s;

    private static Brush BrushFor(Severity s) => s switch
    {
        Severity.Critical => CritBrush,
        Severity.Warning => WarnBrush,
        Severity.Info => InfoBrush,
        _ => OkBrush,
    };

    private static string LevelName(Severity s) => s switch
    {
        Severity.Critical => "严重",
        Severity.Warning => "警告",
        Severity.Info => "提示",
        _ => "正常",
    };
}
