using System.Windows;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Media3D;
using System.Windows.Threading;
using ScottPlot;
using ScottPlot.Plottables;
using ScottPlotColor = ScottPlot.Color;
using WpfColor = System.Windows.Media.Color;
using WpfColors = System.Windows.Media.Colors;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Analysis;
using Mpu6050Host.Dialogs;
using Mpu6050Host.ViewModels;

namespace Mpu6050Host;

public partial class MainWindow : Window
{
    private const double SampleRate = 100.0;
    private const int Nfft = 512;

    private static readonly string[] AccelColors = { "#ff4444", "#44bb44", "#4488ff" };
    private static readonly string[] AngleColors = { "#ff6644", "#44ff44", "#4488ff" };
    private static readonly string[] GyroColors = { "#ff44ff", "#ffaa00", "#00cccc" };

    private readonly MainViewModel _vm;

    // 曲线
    private readonly CurveBinding[] _accelCurves = new CurveBinding[3];
    private readonly CurveBinding[] _angleCurves = new CurveBinding[3];
    private readonly CurveBinding[] _gyroCurves = new CurveBinding[3];
    private CurveBinding? _specCurve;
    private CurveBinding? _specPeaks;

    /// <summary>封装 Scatter 的固定长度缓冲 + 显示范围控制，用于实时更新。</summary>
    private sealed class CurveBinding
    {
        public readonly Scatter Scatter;
        public readonly double[] Xs;
        public readonly double[] Ys;

        public CurveBinding(Plot plot, ScottPlotColor color, int capacity)
        {
            Xs = new double[capacity];
            Ys = new double[capacity];
            Scatter = plot.Add.Scatter(Xs, Ys, color);
        }

        public void Update(double[] xs, double[] ys)
        {
            int count = Math.Min(xs.Length, Xs.Length);
            if (count > 0)
            {
                Array.Copy(xs, Xs, count);
                Array.Copy(ys, Ys, count);
            }
            Scatter.Data.MinRenderIndex = 0;
            Scatter.Data.MaxRenderIndex = Math.Max(0, count - 1);
        }
    }

    private ModelVisual3D? _cubeVisual;

    private DispatcherTimer? _plotTimer;
    private DispatcherTimer? _spectrumTimer;
    private DispatcherTimer? _attitudeTimer;
    private DispatcherTimer? _recTimer;

    public MainWindow()
    {
        InitializeComponent();
        _vm = new MainViewModel(a => { Dispatcher.InvokeAsync(a); });
        DataContext = _vm;
        _vm.ErrorMessage += OnErrorMessage;
        FilterCombo.SelectedIndex = 0;
        FftChCombo.SelectedIndex = 0;
        InitPlots();
        BuildCube3D();
        SetupTimers();
        Loaded += OnLoaded;
    }

    private void OnLoaded(object sender, RoutedEventArgs e)
    {
        double scale = VisualTreeHelper.GetDpi(this).DpiScaleX;
        foreach (var wpfPlot in new[] { AccelPlot, AnglePlot, GyroPlot, SpecPlot })
        {
            wpfPlot.Plot.ScaleFactor = scale;
            wpfPlot.Refresh();
        }
    }

    // ── 脚本化出图入口（供 CLI 离屏渲染调用） ──

    /// <summary>装载回放数据，填充波形/频谱/姿态，用于出图。</summary>
    public void LoadReplayForShot(double[][] series)
    {
        for (int i = 0; i < series.Length; i++)
            _vm.FeedFrameForShot(series[i], i / SampleRate);
        if (FftChCombo.Items.Count > 8) FftChCombo.SelectedIndex = 8; // GZ 频谱
    }

    /// <summary>刷新波形/频谱/姿态（需在处理消息的线程上调用，否则图表空白）。</summary>
    public void RefreshForShot()
    {
        UpdatePlots();
        UpdateSpectrum();
        UpdateAttitude();
    }

    // ── 脚本化序列出图（供 CLI 渲染演示动画） ──

    /// <summary>增量投喂一帧原始数据（不重算频谱），用于逐帧动画。</summary>
    public void FeedOneForShot(double[] raw9) => _vm.FeedFrameForShot(raw9, _vm.Buffer.TotalCount / SampleRate);

    /// <summary>选择右侧 Tab：0=波形 1=频谱 2=3D姿态。</summary>
    public void SelectTabForShot(int index) => MainTabs.SelectedIndex = index;

    /// <summary>仅刷新波形（序列动画逐帧调用，避免每帧重算 FFT/姿态）。</summary>
    public void RefreshWaveForShot() => UpdatePlots();

    /// <summary>仅刷新频谱。</summary>
    public void RefreshSpectrumForShot() => UpdateSpectrum();

    /// <summary>仅刷新 3D 姿态。</summary>
    public void RefreshAttitudeForShot() => UpdateAttitude();

    /// <summary>出图专用：把 3D 相机后移，避免立方体被裁切。</summary>
    public void SetShotCameraForShot()
    {
        if (AttitudeViewport.Camera is PerspectiveCamera pc)
        {
            pc.Position = new Point3D(0, 0, 7.0);
            pc.LookDirection = new Vector3D(0, 0, -1);
        }
    }

    private void OnErrorMessage(string msg)
    {
        MessageBox.Show(msg, "提示", MessageBoxButton.OK, MessageBoxImage.Warning);
    }

    // ═══════════════════════════════════════════════
    //  绘图初始化（视图专属，不进入 ViewModel）
    // ═══════════════════════════════════════════════

    private void InitPlots()
    {
        InitWaveformPlot(AccelPlot, "加速度 (mg)", "mg", new[] { "AX", "AY", "AZ" }, AccelColors, _accelCurves);
        InitWaveformPlot(AnglePlot, "角度 (°)", "deg", new[] { "Pitch", "Roll", "Yaw" }, AngleColors, _angleCurves);
        InitWaveformPlot(GyroPlot, "角速度 (°/s)", "dps", new[] { "GX", "GY", "GZ" }, GyroColors, _gyroCurves);

        SpecPlot.Plot.Title("频谱分析");
        SpecPlot.Plot.XLabel("频率 (Hz)");
        SpecPlot.Plot.YLabel("幅值 (dB)");
        PlotStyle.ApplyChineseFont(SpecPlot.Plot);
        _specCurve = new CurveBinding(SpecPlot.Plot, ScottPlotColor.FromHex("#ff8800"), Nfft / 2 + 1);
        _specCurve.Scatter.LineWidth = 2;
        _specPeaks = new CurveBinding(SpecPlot.Plot, ScottPlotColor.FromHex("#ff0000"), 8);
        _specPeaks.Scatter.MarkerShape = MarkerShape.FilledCircle;
        _specPeaks.Scatter.MarkerSize = 8;
        _specPeaks.Scatter.LineWidth = 0;
    }

    private static void InitWaveformPlot(ScottPlot.WPF.WpfPlot wpfPlot, string title,
        string yLabel, string[] names, string[] colors, CurveBinding[] curves)
    {
        var plot = wpfPlot.Plot;
        plot.Title(title);
        plot.XLabel("时间 (s)");
        plot.YLabel(yLabel);
        plot.ShowLegend();
        plot.Legend.Alignment = Alignment.UpperRight;
        plot.Legend.BackgroundColor = ScottPlotColor.FromHex("#00000000");
        PlotStyle.ApplyChineseFont(plot);
        for (int i = 0; i < 3; i++)
        {
            var binding = new CurveBinding(plot, ScottPlotColor.FromHex(colors[i]), DataBuffer.DefaultCapacity);
            binding.Scatter.LegendText = names[i];
            binding.Scatter.LineWidth = 1.5f;
            curves[i] = binding;
        }
    }

    private void SetupTimers()
    {
        _plotTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(33) };
        _plotTimer.Tick += (_, _) => UpdatePlots();
        _plotTimer.Start();

        _spectrumTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(300) };
        _spectrumTimer.Tick += (_, _) => UpdateSpectrum();
        _spectrumTimer.Start();

        _attitudeTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(100) };
        _attitudeTimer.Tick += (_, _) => UpdateAttitude();
        _attitudeTimer.Start();

        _recTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(1) };
        _recTimer.Tick += (_, _) => _vm.TickStatus();
        _recTimer.Start();
    }

    // ═══════════════════════════════════════════════
    //  视图事件处理（薄委托给 ViewModel）
    // ═══════════════════════════════════════════════

    private void FilterCombo_SelectionChanged(object sender, System.Windows.Controls.SelectionChangedEventArgs e)
    {
        if (FilterCombo.SelectedItem is null) return;
        string name = FilterCombo.SelectedItem.ToString() ?? "关闭";
        _vm.ChangeFilter(name);
        ParamBox.Text = _vm.ParamValueText;
    }

    private void ParamBox_KeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter) ApplyParam();
    }

    private void ParamBox_LostFocus(object sender, RoutedEventArgs e) => ApplyParam();

    private void ApplyParam()
    {
        ParamBox.Text = _vm.ApplyFilterParamFromText(ParamBox.Text).ToString();
    }

    private void FftChCombo_SelectionChanged(object sender, System.Windows.Controls.SelectionChangedEventArgs e)
    {
        _vm.FftChannel = FftChCombo.SelectedIndex;
        _vm.MarkFftDirty();
    }

    private void CliInput_KeyDown(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.Enter) _vm.SendCli();
    }

    // ── 分析工具箱菜单 ──

    private void Export_Click(object sender, RoutedEventArgs e)
        => new ExportDialog(_vm.Buffer, _vm.BufferRaw) { Owner = this }.ShowDialog();

    private void Playback_Click(object sender, RoutedEventArgs e)
        => new PlaybackDialog(_vm.Buffer, _vm.BufferRaw, OnPlaybackFrame) { Owner = this }.Show();

    private void OnPlaybackFrame(int frame, double[] raw9) => _vm.ProcessPlaybackFrame(frame, raw9);

    private void Spectrogram_Click(object sender, RoutedEventArgs e)
        => new SpectrogramDialog(_vm.Buffer) { Owner = this }.ShowDialog();

    private void Modal_Click(object sender, RoutedEventArgs e)
        => new ModalAnalysisDialog(_vm.Buffer) { Owner = this }.ShowDialog();

    private void Damping_Click(object sender, RoutedEventArgs e)
        => new ModalAnalysisDialog(_vm.Buffer) { Owner = this }.ShowDialog();

    private void Allan_Click(object sender, RoutedEventArgs e)
        // Allan 方差刻画的是传感器自身噪声，必须用未滤波的原始数据
        => new AllanDialog(_vm.BufferRaw) { Owner = this }.ShowDialog();

    private void FilterCompare_Click(object sender, RoutedEventArgs e)
        => new FilterCompareDialog(_vm.Buffer) { Owner = this }.ShowDialog();

    private void Diagnose_Click(object sender, RoutedEventArgs e)
        // 诊断针对传感器原始噪声，与 Allan 一致使用未滤波缓冲
        => new DiagnosticsDialog(_vm.BufferRaw) { Owner = this }.ShowDialog();

    // ═══════════════════════════════════════════════
    //  波形 / 频谱 / 姿态更新（读取 ViewModel 数据）
    // ═══════════════════════════════════════════════

    private void UpdatePlots()
    {
        var (t, d) = _vm.Buffer.GetRecent(1000); // 最近 10 秒 (100Hz)，避免全量 6000×9 分配
        if (t.Length < 2) return;

        for (int i = 0; i < 3; i++)
            _accelCurves[i].Update(t, d[i]);
        for (int i = 0; i < 3; i++)
            _angleCurves[i].Update(t, d[3 + i]);
        for (int i = 0; i < 3; i++)
            _gyroCurves[i].Update(t, d[6 + i]);

        double xMax = t[^1];
        double xMin = Math.Max(t[0], xMax - 10.0);
        if (xMin >= xMax)
        {
            // 时间戳非单调（回放数据与实时数据交错）会让 10s 窗口倒挂，退化为全窗避免画成一条直线
            xMin = t.Min();
            xMax = t.Max();
            if (xMin >= xMax) return;
        }
        foreach (var plot in new[] { AccelPlot, AnglePlot, GyroPlot })
        {
            plot.Plot.Axes.AutoScale();
            plot.Plot.Axes.SetLimitsX(xMin, xMax);
            plot.Refresh();
        }
    }

    private void UpdateSpectrum()
    {
        if (!_vm.ConsumeFftDirty()) return;

        var (_, d) = _vm.Buffer.GetChannel(_vm.FftChannel);
        if (d.Length < Nfft)
        {
            SpecInfo.Text = $"频谱待采集 ({d.Length}/{Nfft} 点)";
            return;
        }

        double[] seg = new double[Nfft];
        Array.Copy(d, d.Length - Nfft, seg, 0, Nfft);

        var (freqs, mag) = Spectral.ComputeFft(seg, SampleRate, detrend: false);
        for (int i = 0; i < mag.Length; i++)
            mag[i] = 20.0 * Math.Log10(mag[i] + 1e-10);

        _specCurve!.Update(freqs, mag);

        var peaks = new List<(double Freq, double Db)>();
        for (int i = 2; i < mag.Length - 1; i++)
        {
            if (mag[i] > mag[i - 1] && mag[i] > mag[i + 1] && mag[i] > 0.01)
                peaks.Add((freqs[i], mag[i]));
        }
        peaks.Sort((a, b) => b.Db.CompareTo(a.Db));
        var top5 = peaks.Take(5).ToArray();

        if (top5.Length > 0)
        {
            _specPeaks!.Update(
                top5.Select(p => p.Freq).ToArray(),
                top5.Select(p => p.Db).ToArray());
            SpecInfo.Text = "峰值: " + string.Join("  |  ",
                top5.Select(p => $"{p.Freq:0.0}Hz ({p.Db:0}dB)"));
        }
        else
        {
            _specPeaks!.Update(Array.Empty<double>(), Array.Empty<double>());
            SpecInfo.Text = "频谱已就绪";
        }
        SpecPlot.Plot.Axes.AutoScale();
        SpecPlot.Refresh();
    }

    private void UpdateAttitude()
    {
        if (_cubeVisual is null) return;
        var raw = _vm.CurrentFilt;
        double roll = raw[4];
        double pitch = raw[3];
        double yaw = raw[5];

        var group = new Transform3DGroup();
        group.Children.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(1, 0, 0), roll)));
        group.Children.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(0, 1, 0), pitch)));
        group.Children.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(0, 0, 1), yaw)));
        _cubeVisual.Transform = group;
    }

    // ═══════════════════════════════════════════════
    //  3D 立方体
    // ═══════════════════════════════════════════════

    private void BuildCube3D()
    {
        double s = 0.8;
        var verts = new[]
        {
            new Point3D(-s, -s, -s), new Point3D(s, -s, -s), new Point3D(s, s, -s), new Point3D(-s, s, -s),
            new Point3D(-s, -s, s), new Point3D(s, -s, s), new Point3D(s, s, s), new Point3D(-s, s, s),
        };

        var faces = new[]
        {
            (Idx: new[] { 0, 1, 2, 3 }, Color: WpfColor.FromRgb(0x33, 0x33, 0xcc)), // back blue
            (Idx: new[] { 4, 5, 6, 7 }, Color: WpfColor.FromRgb(0xcc, 0x33, 0x33)), // front red
            (Idx: new[] { 0, 1, 5, 4 }, Color: WpfColor.FromRgb(0x33, 0xcc, 0x33)), // bottom green
            (Idx: new[] { 3, 2, 6, 7 }, Color: WpfColor.FromRgb(0xcc, 0xcc, 0x33)), // top yellow
            (Idx: new[] { 0, 3, 7, 4 }, Color: WpfColor.FromRgb(0xcc, 0x33, 0xcc)), // left purple
            (Idx: new[] { 1, 2, 6, 5 }, Color: WpfColor.FromRgb(0x33, 0xcc, 0xcc)), // right cyan
        };

        var group = new Model3DGroup();
        foreach (var face in faces)
        {
            var mesh = new MeshGeometry3D
            {
                Positions = new Point3DCollection
                {
                    verts[face.Idx[0]], verts[face.Idx[1]], verts[face.Idx[2]], verts[face.Idx[3]],
                },
                TriangleIndices = new Int32Collection { 0, 1, 2, 0, 2, 3 },
            };
            group.Children.Add(new GeometryModel3D(mesh, new DiffuseMaterial(new SolidColorBrush(face.Color))));
        }

        AddAxisLine(group, new Vector3D(1, 0, 0), WpfColors.Red);
        AddAxisLine(group, new Vector3D(0, 1, 0), WpfColors.Green);
        AddAxisLine(group, new Vector3D(0, 0, 1), WpfColors.Blue);

        _cubeVisual = new ModelVisual3D { Content = group };

        AttitudeViewport.Children.Add(new ModelVisual3D
        {
            Content = new DirectionalLight(WpfColors.White, new Vector3D(-1, -1, -1)),
        });
        AttitudeViewport.Children.Add(_cubeVisual);
        AttitudeViewport.Camera = new PerspectiveCamera(
            new Point3D(0, 0, 4), new Vector3D(0, 0, -1), new Vector3D(0, 1, 0), 55);
    }

    private static void AddAxisLine(Model3DGroup group, Vector3D dir, WpfColor color)
    {
        double len = 1.8, thick = 0.02;
        var mesh = BuildBoxMesh(
            new Point3D(-len / 2, -thick / 2, -thick / 2),
            new Point3D(len / 2, thick / 2, thick / 2));

        var model = new GeometryModel3D(mesh, new DiffuseMaterial(new SolidColorBrush(color)));

        var transforms = new Transform3DCollection();
        if (Math.Abs(dir.Y - 1.0) < 0.5)
            transforms.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(0, 0, 1), 90)));
        else if (Math.Abs(dir.Z - 1.0) < 0.5)
            transforms.Add(new RotateTransform3D(new AxisAngleRotation3D(new Vector3D(0, 1, 0), -90)));
        transforms.Add(new TranslateTransform3D(dir * (len / 2.0)));

        model.Transform = new Transform3DGroup { Children = transforms };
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
            0,1,2, 0,2,3,
            4,5,6, 4,6,7,
            0,1,5, 0,5,4,
            3,2,6, 3,6,7,
            0,3,7, 0,7,4,
            1,2,6, 1,6,5,
        };
        var mesh = new MeshGeometry3D { Positions = new Point3DCollection(p) };
        foreach (int i in idx) mesh.TriangleIndices.Add(i);
        return mesh;
    }

    // ═══════════════════════════════════════════════
    //  生命周期
    // ═══════════════════════════════════════════════

    protected override void OnClosed(EventArgs e)
    {
        _vm.Shutdown();
        base.OnClosed(e);
    }
}
