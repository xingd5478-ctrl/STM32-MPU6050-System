using System.Globalization;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Windows.Threading;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Dialogs;

/// <summary>模态分析（FDD）对话框：奇异值谱 + 固有频率 + 阻尼比 + 3D 振型动画。</summary>
public sealed class ModalAnalysisDialog : Window
{
    private static readonly string[] SvColors = { "#1f77b4", "#ff7f0e", "#2ca02c" };

    private readonly DataBuffer _buffer;
    private readonly ComboBox _nfftCombo = new();
    private readonly TextBox _thresholdBox = new();
    private readonly ScottPlot.WPF.WpfPlot _plot = new();
    private readonly TextBox _result = new();
    private readonly Button _runBtn;

    // 振型动画
    private readonly Viewport3D _view3d;
    private readonly ComboBox _modeCombo = new();
    private readonly ModelVisual3D _tipVisual = new();
    private double[][] _shapes = Array.Empty<double[]>();
    private double[] _freqs = Array.Empty<double>();
    private readonly DispatcherTimer _animTimer = new();
    private DateTime _lastTick;
    private double _animTime;

    public ModalAnalysisDialog(DataBuffer buffer)
    {
        _buffer = buffer;
        Title = "模态分析 (FDD)";
        Width = 1150; Height = 700;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var root = new DockPanel { Margin = new Thickness(8) };

        // ── 顶部控制 ──
        var top = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 6) };
        top.Children.Add(new TextBlock { Text = "NFFT:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 4, 0) });
        foreach (int v in new[] { 256, 512, 1024, 2048, 4096 }) _nfftCombo.Items.Add(v.ToString());
        _nfftCombo.SelectedItem = "2048";
        _nfftCombo.Width = 70;
        top.Children.Add(_nfftCombo);
        top.Children.Add(new TextBlock { Text = "阈值:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 0, 4, 0) });
        _thresholdBox.Text = "0.05";
        _thresholdBox.Width = 50;
        top.Children.Add(_thresholdBox);
        _runBtn = new Button { Content = "运行 FDD", Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(10, 2, 10, 2) };
        _runBtn.Click += async (_, _) => await RunAsync();
        top.Children.Add(_runBtn);
        top.Children.Add(new TextBlock { Text = "振型:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(16, 0, 4, 0) });
        _modeCombo.Width = 160;
        _modeCombo.SelectionChanged += (_, _) => UpdateTip();
        top.Children.Add(_modeCombo);
        DockPanel.SetDock(top, Dock.Top);
        root.Children.Add(top);

        // ── 底部结果 ──
        _result.FontFamily = new FontFamily("Consolas");
        _result.FontSize = 11;
        _result.IsReadOnly = true;
        _result.Height = 160;
        DockPanel.SetDock(_result, Dock.Bottom);
        root.Children.Add(_result);

        // ── 中部：频谱图 + 3D 振型 ──
        var center = new Grid();
        center.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(2, GridUnitType.Star) });
        center.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        _plot.Plot.Title("奇异值谱");
        _plot.Plot.XLabel("频率 (Hz)");
        _plot.Plot.YLabel("奇异值");
        PlotStyle.ApplyChineseFont(_plot.Plot);
        Grid.SetColumn(_plot, 0);
        center.Children.Add(_plot);

        _view3d = BuildView3d();
        Grid.SetColumn(_view3d, 1);
        center.Children.Add(_view3d);

        root.Children.Add(center);
        Content = root;

        // ── 动画定时器 ──
        _animTimer.Interval = TimeSpan.FromMilliseconds(30);
        _animTimer.Tick += (_, _) => OnAnimTick();
        Closed += (_, _) => _animTimer.Stop();
    }

    // ── 3D 视图 ──
    private Viewport3D BuildView3d()
    {
        var v = new Viewport3D { ClipToBounds = true };
        v.Children.Add(new ModelVisual3D { Content = new DirectionalLight(Colors.White, new Vector3D(-1, -1, -1)) });
        v.Camera = new PerspectiveCamera(
            new Point3D(2.5, 2.0, 2.5), new Vector3D(-2.5, -2.0, -2.5), new Vector3D(0, 1, 0), 45);

        var group = new Model3DGroup();
        AddAxis(group, new Vector3D(1, 0, 0), Colors.Red);
        AddAxis(group, new Vector3D(0, 1, 0), Colors.Green);
        AddAxis(group, new Vector3D(0, 0, 1), Colors.Blue);
        v.Children.Add(new ModelVisual3D { Content = group });

        _tipVisual.Content = new GeometryModel3D(
            BuildBoxMesh(new Point3D(-0.08, -0.08, -0.08), new Point3D(0.08, 0.08, 0.08)),
            new DiffuseMaterial(new SolidColorBrush(Colors.Cyan)));
        v.Children.Add(_tipVisual);
        return v;
    }

    private static void AddAxis(Model3DGroup group, Vector3D dir, Color color)
    {
        double len = 1.8, thick = 0.02;
        var model = new GeometryModel3D(
            BuildBoxMesh(new Point3D(-len / 2, -thick / 2, -thick / 2), new Point3D(len / 2, thick / 2, thick / 2)),
            new DiffuseMaterial(new SolidColorBrush(color)));
        var t = new Transform3DCollection();
        if (Math.Abs(dir.Y - 1.0) < 0.5) t.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(0, 0, 1), 90)));
        else if (Math.Abs(dir.Z - 1.0) < 0.5) t.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(0, 1, 0), -90)));
        t.Add(new TranslateTransform3D(dir * (len / 2.0)));
        model.Transform = new Transform3DGroup { Children = t };
        group.Children.Add(model);
    }

    private static MeshGeometry3D BuildBoxMesh(Point3D min, Point3D max)
    {
        var p = new[]
        {
            new Point3D(min.X, min.Y, min.Z), new Point3D(max.X, min.Y, min.Z),
            new Point3D(max.X, max.Y, min.Z), new Point3D(min.X, max.Y, min.Z),
            new Point3D(min.X, min.Y, max.Z), new Point3D(max.X, min.Y, max.Z),
            new Point3D(max.X, max.Y, max.Z), new Point3D(min.X, max.Y, max.Z),
        };
        int[] idx =
        {
            0,1,2, 0,2,3, 4,5,6, 4,6,7,
            0,1,5, 0,5,4, 3,2,6, 3,6,7,
            0,3,7, 0,7,4, 1,2,6, 1,6,5,
        };
        var mesh = new MeshGeometry3D { Positions = new Point3DCollection(p) };
        foreach (int i in idx) mesh.TriangleIndices.Add(i);
        return mesh;
    }

    // ── 振型动画 ──
    private void OnAnimTick()
    {
        _animTime += (DateTime.Now - _lastTick).TotalSeconds;
        _lastTick = DateTime.Now;
        UpdateTip();
    }

    private void UpdateTip()
    {
        if (_shapes.Length == 0 || _modeCombo.SelectedIndex < 0 || _modeCombo.SelectedIndex >= _shapes.Length) return;

        int idx = _modeCombo.SelectedIndex;
        var shape = _shapes[idx];
        double f = Math.Clamp(_freqs[idx], 0.3, 4.0); // 可视频率限幅

        double amp = Math.Sin(2.0 * Math.PI * f * _animTime);

        // 取前 3 个分量 (AX/AY/AZ) 作为 3D 振型方向
        var v = new Vector3D(
            shape.Length > 0 ? shape[0] : 0,
            shape.Length > 1 ? shape[1] : 0,
            shape.Length > 2 ? shape[2] : 0);
        double norm = v.Length;
        if (norm > 1e-12) v /= norm;
        v *= 1.5 * amp;

        _tipVisual.Transform = new TranslateTransform3D(v);
    }

    /// <summary>配置 NFFT 与峰值阈值（供 CLI 出图调用）。</summary>
    public void Configure(int nfft, double threshold)
    {
        string s = nfft.ToString(CultureInfo.InvariantCulture);
        foreach (var item in _nfftCombo.Items)
            if (item?.ToString() == s) { _nfftCombo.SelectedItem = item; break; }
        _thresholdBox.Text = threshold.ToString("0.####", CultureInfo.InvariantCulture);
    }

    /// <summary>运行一次 FDD 模态识别并刷新界面（供 CLI 出图调用，需在处理消息的线程上等待）。</summary>
    public Task RunForShot() => RunAsync();

    private async Task RunAsync()
    {
        var (t, data) = _buffer.GetAll();
        int nfft = int.Parse(_nfftCombo.Text);
        if (data[0].Length < nfft)
        {
            MessageBox.Show($"数据不足：当前 {data[0].Length} 点，NFFT 需要 {nfft} 点。请减小 NFFT 或先采集/回放更多数据。",
                "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
            return;
        }
        double threshold = double.TryParse(_thresholdBox.Text, out double th) ? th : 0.05;

        _runBtn.IsEnabled = false;
        _runBtn.Content = "运行中...";

        int nch = data.Length, n = data[0].Length;
        var mat = new double[nch, n];
        for (int c = 0; c < nch; c++)
            for (int i = 0; i < n; i++)
                mat[c, i] = data[c][i];

        var result = await Task.Run(() => Fdd.Run(mat, 100.0, nfft, 0.667, threshold, 6));

        _plot.Plot.Clear();
        PlotStyle.ApplyChineseFont(_plot.Plot);
        int nSave = result.SingularValues.GetLength(1);
        for (int k = 0; k < nSave; k++)
        {
            var sv = new double[result.Freqs.Length];
            for (int f = 0; f < result.Freqs.Length; f++)
                sv[f] = Math.Log10(Math.Max(result.SingularValues[f, k], 1e-15));
            var sp = _plot.Plot.Add.Scatter(result.Freqs, sv, ScottPlot.Color.FromHex(SvColors[k]));
            sp.LegendText = $"SV{k + 1}";
        }
        _plot.Plot.ShowLegend();
        _plot.Plot.YLabel("log10(奇异值)");
        _plot.Plot.Axes.AutoScale();
        _plot.Refresh();

        var sb = new System.Text.StringBuilder();
        if (result.Modes.Length == 0)
        {
            sb.AppendLine("未识别到模态，尝试降低阈值。");
            _shapes = Array.Empty<double[]>();
            _freqs = Array.Empty<double>();
            _modeCombo.Items.Clear();
            _animTimer.Stop();
        }
        else
        {
            sb.AppendLine("模态\t频率(Hz)\t阻尼比(%)");
            for (int i = 0; i < result.Modes.Length; i++)
            {
                var m = result.Modes[i];
                sb.AppendLine($"{i + 1}\t{m.Frequency:F3}\t{m.Damping * 100:F3}");
            }

            _shapes = result.Modes.Select(m => m.Shape).ToArray();
            _freqs = result.Modes.Select(m => m.Frequency).ToArray();
            _animTime = 0;
            _lastTick = DateTime.Now;
            _modeCombo.Items.Clear();
            for (int i = 0; i < result.Modes.Length; i++)
                _modeCombo.Items.Add($"模式 {i + 1} ({result.Modes[i].Frequency:F1} Hz)");
            _modeCombo.SelectedIndex = 0;
            _animTimer.Start();
        }
        _result.Text = sb.ToString();

        _runBtn.IsEnabled = true;
        _runBtn.Content = "运行 FDD";
    }
}
