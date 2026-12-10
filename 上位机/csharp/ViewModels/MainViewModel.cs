using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Diagnostics;
using System.IO.Ports;
using System.Runtime.CompilerServices;
using System.Windows.Input;
using Mpu6050Host.Core;
using Mpu6050Host.Core.Filters;
using Mpu6050Host.Core.Fusion;
using Mpu6050Host.Core.Logging;
using Mpu6050Host.Core.Serial;

namespace Mpu6050Host.ViewModels;

/// <summary>
/// 主窗口 ViewModel：持有采集状态与业务逻辑，通过 INotifyPropertyChanged 与 ICommand 暴露给视图。
/// 不依赖任何 WPF 控件，可在无 UI 环境下单测。
/// </summary>
public sealed class MainViewModel : INotifyPropertyChanged
{
    private readonly Action<Action> _postToUi;
    private SerialReaderThread? _serialThread;
    private int _serialGeneration;

    private readonly double[] _currentRaw = new double[9];
    private readonly double[] _currentFilt = new double[9];
    private readonly Func<double> _now;
    private double _lastFrameAt = double.NegativeInfinity;
    private double _lastPlaybackAt = double.NegativeInfinity;
    private double _lastStatusUiAt = double.NegativeInfinity;
    private DateTime? _recEndTime;
    private bool _fftDirty;
    private int _paramMin, _paramMax;

    // 可绑定状态
    private string _statusFrameText = "帧数: 0";
    private string _statusFpsText = "帧率: 0 FPS";
    private string _statusDroppedText = "掉帧: 0";
    private string _statusErrorText = "错误: 0";
    private string _statusSeqText = "序列号: 0";
    private string _statusFilterText = "滤波: 关闭";
    private string _connectButtonText = "连接";
    private string _recordButtonText = "开始记录";
    private string _recordLabelText = "未记录";
    private string _recordCountdownText = "";
    private string _cliStatusText = "";
    private string _statusBarText = "就绪 — 请连接串口";
    private string _paramLabelText = "窗口:";
    private string _paramValueText = "10";
    private string _selectedPort = "";
    private string _selectedBaud = "460800";
    private bool _isConnected;
    private bool _isRecording;
    private string _cliCommandText = "";
    private bool _recTimerEnabled;
    private int _recHours = 3;
    private int _recMinutes;

    public MainViewModel(Action<Action>? postToUi = null, Func<double>? clock = null)
    {
        _postToUi = postToUi ?? (a => a());
        var stopwatch = Stopwatch.StartNew();
        _now = clock ?? (() => stopwatch.Elapsed.TotalSeconds);
        ConnectCommand = new RelayCommand(_ => ToggleConnection());
        RefreshPortsCommand = new RelayCommand(_ => RefreshPorts());
        ToggleRecordingCommand = new RelayCommand(_ => ToggleRecording());
        SendCliCommand = new RelayCommand(_ => SendCli());
        ResetFilterCommand = new RelayCommand(_ => FilterMgr.ResetAll());
        RefreshPorts();
    }

    // ── 模型对象（视图/对话框直接读取） ──
    public DataBuffer Buffer { get; } = new();
    public DataBuffer BufferRaw { get; } = new();
    public FilterManager FilterMgr { get; } = new("关闭", 6);
    public DataRecorder Recorder { get; } = new();
    public double[] CurrentFilt => _currentFilt;

    // ── 下拉项 ──
    public string[] FilterNames => FilterRegistry.Names;
    public string[] ChannelNames { get; } = { "AX", "AY", "AZ", "Pitch", "Roll", "Yaw", "GX", "GY", "GZ" };
    public string[] BaudItems { get; } = { "9600", "19200", "38400", "57600", "115200", "230400", "460800", "921600" };
    public ObservableCollection<string> Ports { get; } = new();

    // ── 命令 ──
    public ICommand ConnectCommand { get; }
    public ICommand RefreshPortsCommand { get; }
    public ICommand ToggleRecordingCommand { get; }
    public ICommand SendCliCommand { get; }
    public ICommand ResetFilterCommand { get; }

    // ── 事件（需要视图介入的动作） ──
    public event Action<string>? ErrorMessage;   // 视图弹 MessageBox
    public event PropertyChangedEventHandler? PropertyChanged;

    // ── 可绑定属性 ──
    public string StatusFrameText { get => _statusFrameText; set => Set(ref _statusFrameText, value); }
    public string StatusFpsText { get => _statusFpsText; set => Set(ref _statusFpsText, value); }
    public string StatusDroppedText { get => _statusDroppedText; set => Set(ref _statusDroppedText, value); }
    public string StatusErrorText { get => _statusErrorText; set => Set(ref _statusErrorText, value); }
    public string StatusSeqText { get => _statusSeqText; set => Set(ref _statusSeqText, value); }
    public string StatusFilterText { get => _statusFilterText; set => Set(ref _statusFilterText, value); }
    public string ConnectButtonText { get => _connectButtonText; set => Set(ref _connectButtonText, value); }
    public string RecordButtonText { get => _recordButtonText; set => Set(ref _recordButtonText, value); }
    public string RecordLabelText { get => _recordLabelText; set => Set(ref _recordLabelText, value); }
    public string RecordCountdownText { get => _recordCountdownText; set => Set(ref _recordCountdownText, value); }
    public string CliStatusText { get => _cliStatusText; set => Set(ref _cliStatusText, value); }
    public string StatusBarText { get => _statusBarText; set => Set(ref _statusBarText, value); }
    public string ParamLabelText { get => _paramLabelText; set => Set(ref _paramLabelText, value); }
    public string ParamValueText { get => _paramValueText; set => Set(ref _paramValueText, value); }
    public string SelectedPort { get => _selectedPort; set => Set(ref _selectedPort, value); }
    public string SelectedBaud { get => _selectedBaud; set => Set(ref _selectedBaud, value); }
    public bool IsConnected { get => _isConnected; set => Set(ref _isConnected, value); }
    public bool IsRecording { get => _isRecording; set => Set(ref _isRecording, value); }
    public string CliCommandText { get => _cliCommandText; set => Set(ref _cliCommandText, value); }
    public bool RecTimerEnabled { get => _recTimerEnabled; set => Set(ref _recTimerEnabled, value); }
    public int RecHours { get => _recHours; set => Set(ref _recHours, value); }
    public int RecMinutes { get => _recMinutes; set => Set(ref _recMinutes, value); }

    public int FftChannel { get; set; }

    // ── 串口 ──
    public void RefreshPorts()
    {
        Ports.Clear();
        try
        {
            foreach (string p in SerialPort.GetPortNames())
                Ports.Add(p);
            if (Ports.Count == 0) Ports.Add("无可用串口");
        }
        catch
        {
            Ports.Add("扫描失败");
        }
    }

    private void ToggleConnection()
    {
        if (_serialThread is not null) Disconnect();
        else Connect();
    }

    private void Connect()
    {
        string port = SelectedPort;
        if (port is "" or "无可用串口" or "扫描失败")
        {
            ErrorMessage?.Invoke("请选择有效串口");
            return;
        }
        if (!int.TryParse(SelectedBaud, out int baud)) baud = 460800;

        Buffer.Clear();
        BufferRaw.Clear();
        FilterMgr.ResetAll();
        Array.Clear(_currentRaw);
        Array.Clear(_currentFilt);
        _fftDirty = false;
        _lastFrameAt = double.NegativeInfinity;
        _lastPlaybackAt = double.NegativeInfinity;
        _lastStatusUiAt = double.NegativeInfinity;
        StatusFpsText = "帧率: 0 FPS";

        int gen = ++_serialGeneration;
        _serialThread = new SerialReaderThread { Recorder = Recorder };
        _serialThread.FrameReady += OnFrameReady;
        _serialThread.ErrorOccurred += msg => OnSerialError(msg, gen);
        _serialThread.CliResponse += OnCliResponse;
        _serialThread.Start(port, baud);

        IsConnected = true;
        ConnectButtonText = "断开";
        StatusBarText = $"已连接: {port} @ {baud}";
        FileLog.Info($"用户连接 {port} @ {baud}");
    }

    private void Disconnect()
    {
        if (IsRecording) ToggleRecording();
        if (_serialThread is not null)
        {
            _serialThread.FrameReady -= OnFrameReady;
            _serialThread.CliResponse -= OnCliResponse;
            _serialThread.Stop();
            _serialThread = null;
        }
        IsConnected = false;
        ConnectButtonText = "连接";
        CliStatusText = "";
        StatusFpsText = "帧率: 0 FPS";
        StatusBarText = "已断开";
    }

    private void OnFrameReady(FrameData fd, SerialStatus status)
    {
        _postToUi(() => ProcessFrame(fd, status));
    }

    private void OnSerialError(string msg, int gen)
    {
        _postToUi(() =>
        {
            if (gen != _serialGeneration) return; // 旧连接的延迟错误，忽略
            StatusBarText = $"错误: {msg}";
            Disconnect();
        });
    }

    private void OnCliResponse(string line)
    {
        _postToUi(() => CliStatusText = line.Trim());
    }

    // ── 数据处理 ──
    private void ProcessFrame(FrameData fd, SerialStatus status)
    {
        double now = _now();
        _lastFrameAt = now;

        _currentRaw[0] = fd.AxMg; _currentRaw[1] = fd.AyMg; _currentRaw[2] = fd.AzMg;
        _currentRaw[3] = fd.Pitch; _currentRaw[4] = fd.Roll; _currentRaw[5] = fd.Yaw;
        _currentRaw[6] = fd.GxDps; _currentRaw[7] = fd.GyDps; _currentRaw[8] = fd.GzDps;

        for (int i = 0; i < 6; i++)
            _currentFilt[i] = FilterMgr.Apply(i, _currentRaw[i]);
        _currentFilt[6] = _currentRaw[6];
        _currentFilt[7] = _currentRaw[7];
        _currentFilt[8] = _currentRaw[8];

        Buffer.Push(_currentFilt, now);
        BufferRaw.Push(_currentRaw, now);

        // 状态栏文字按 10Hz 刷新即可（数据本身仍是 100Hz 全量进缓冲），
        // 避免每秒上百次属性变更拖慢界面。
        if (now - _lastStatusUiAt >= 0.1)
        {
            _lastStatusUiAt = now;
            StatusFrameText = $"帧数: {status.FrameCount}";
            StatusFpsText = $"帧率: {status.Fps:0} FPS";
            StatusDroppedText = $"掉帧: {status.Dropped}";
            StatusErrorText = $"错误: {status.ErrorCount}";
            StatusSeqText = $"序列号: {status.Seq}";
        }

        _fftDirty = true;
    }

    /// <summary>数据回放帧（视图从 PlaybackDialog 回调进入）。</summary>
    public void ProcessPlaybackFrame(int frame, double[] raw9)
    {
        _lastPlaybackAt = _now();

        for (int i = 0; i < 6; i++)
            _currentFilt[i] = FilterMgr.Apply(i, raw9[i]);
        _currentFilt[6] = raw9[6];
        _currentFilt[7] = raw9[7];
        _currentFilt[8] = raw9[8];
        _fftDirty = true;

        StatusFrameText = $"帧数: {frame}";
        StatusFpsText = "帧率: 回放";
        StatusDroppedText = "掉帧: 0";
        StatusErrorText = "错误: 0";
        StatusSeqText = $"序列号: {frame}";
    }

    /// <summary>脚本化投喂一帧原始数据：走与串口一致的处理链（滤波 + 双缓冲 + FFT 脏标记），
    /// 供 CLI 离屏出图填充主界面波形/频谱/姿态。</summary>
    public void FeedFrameForShot(double[] raw9, double t)
    {
        for (int i = 0; i < 9; i++) _currentRaw[i] = raw9[i];
        for (int i = 0; i < 6; i++) _currentFilt[i] = FilterMgr.Apply(i, raw9[i]);
        _currentFilt[6] = raw9[6];
        _currentFilt[7] = raw9[7];
        _currentFilt[8] = raw9[8];
        Buffer.Push(_currentFilt, t);
        BufferRaw.Push(_currentRaw, t);
        _fftDirty = true;
        StatusFrameText = $"帧数: {Buffer.TotalCount}";
        StatusFpsText = "帧率: 回放";
        StatusDroppedText = "掉帧: 0";
        StatusErrorText = "错误: 0";
        StatusSeqText = $"序列号: {Buffer.TotalCount}";
        StatusBarText = "就绪";
    }

    public bool ConsumeFftDirty()
    {
        bool d = _fftDirty;
        _fftDirty = false;
        return d;
    }

    public void MarkFftDirty() => _fftDirty = true;

    // ── 滤波 ──
    public void ChangeFilter(string name)
    {
        FilterMgr.ChangeFilter(name);
        StatusFilterText = $"滤波: {name}";

        (ParamLabelText, int val, _paramMin, _paramMax) = name switch
        {
            "移动平均" => ("窗口:", 10, 3, 50),
            "巴特沃斯低通" => ("截止(Hz):", 5, 1, 12),
            "中值滤波" => ("窗口:", 7, 3, 21),
            "指数加权平均" => ("α×100:", 30, 1, 99),
            "互补滤波" => ("α×100:", 98, 90, 999),
            "卡尔曼滤波" => ("Q×1000:", 1, 1, 100),
            "自适应卡尔曼" => ("强度:", 10, 1, 50),
            _ => ("-", 0, 0, 0),
        };
        ParamValueText = val.ToString();
        ApplyFilterParam(val);
    }

    public int ApplyFilterParamFromText(string text)
    {
        if (int.TryParse(text, out int v))
        {
            v = Math.Clamp(v, _paramMin, _paramMax);
            ApplyFilterParam(v);
            ParamValueText = v.ToString();
            return v;
        }
        return _paramMin;
    }

    private void ApplyFilterParam(int value)
    {
        string name = FilterMgr.FilterName;
        foreach (var f in FilterMgr.Filters)
        {
            switch (name)
            {
                case "移动平均" when f is MovingAverageFilter m: m.SetWindow(value); break;
                case "巴特沃斯低通" when f is ButterworthFilter b: b.SetCutoff(value, 100.0); break;
                case "中值滤波" when f is MedianFilter med: med.SetWindow(value % 2 == 0 ? value + 1 : value); break;
                case "指数加权平均" when f is ExponentialFilter ex: ex.SetAlpha(value / 100.0); break;
                case "互补滤波" when f is ComplementaryFilter cp: cp.SetAlpha(value / 100.0); break;
                case "卡尔曼滤波" when f is KalmanFilter kf: kf.SetQ(value / 1000.0); break;
                case "自适应卡尔曼" when f is AdaptiveKalmanFilter akf: akf.SetScaleMax(value); break;
            }
        }
    }

    // ── 记录 ──
    private void ToggleRecording()
    {
        if (!IsRecording) StartRecording();
        else StopRecording(manual: true);
    }

    private void StartRecording()
    {
        string path;
        try
        {
            path = Recorder.Start();
        }
        catch (Exception ex)
        {
            ErrorMessage?.Invoke($"无法开始记录: {ex.Message}\n\n请确认保存目录可写（程序会自动改用“文档\\MPU6050\\recordings”）。");
            return;
        }
        IsRecording = true;
        RecordButtonText = "停止记录";
        StatusBarText = $"记录开始: {path}";
        FileLog.Info($"开始记录: {path}");

        _recEndTime = RecTimerEnabled
            ? DateTime.Now.AddSeconds(RecHours * 3600 + RecMinutes * 60)
            : null;
    }

    private void StopRecording(bool manual)
    {
        var (path, count) = Recorder.Stop();
        IsRecording = false;
        RecordButtonText = "开始记录";
        RecordLabelText = $"已保存: {count} 点";
        RecordCountdownText = "";
        FileLog.Info($"停止记录: {path} ({count} 点)");
        StatusBarText = manual
            ? $"记录完成: {path} ({count} 点)"
            : $"定时结束: {path} ({count} 点)";
        if (!manual)
            ErrorMessage?.Invoke($"定时记录已自动停止\n\n保存路径: {path}\n总点数: {count}");
    }

    /// <summary>
    /// 每秒一次的界面刷新（由视图的 1s 定时器调用）：记录倒计时 + 帧率归零。
    /// 串口停止、回放结束或暂停后，帧率不会自己再变（没有新帧就没有新状态），
    /// 这里在 1.5s 没有新帧时把它归零，避免状态栏一直显示最后那个数。
    /// </summary>
    public void TickStatus()
    {
        if (IsRecording && Recorder.IsRecording)
            RecordLabelText = $"记录中: {Recorder.PointCount} 点";

        double now = _now();
        bool streaming = now - _lastFrameAt <= 1.5;
        bool playing = now - _lastPlaybackAt <= 1.5;
        if (!streaming && !playing && StatusFpsText != "帧率: 0 FPS")
            StatusFpsText = "帧率: 0 FPS";

        if (!IsRecording || _recEndTime is null) return;
        int remain = (int)(_recEndTime.Value - DateTime.Now).TotalSeconds;
        if (remain <= 0)
        {
            StopRecording(manual: false);
            return;
        }
        RecordCountdownText = $"剩余 {remain / 3600:00}:{remain % 3600 / 60:00}:{remain % 60:00}";
    }

    // ── CLI ──
    public void SendCli()
    {
        string cmd = CliCommandText.Trim();
        if (cmd.Length == 0 || _serialThread is null) return;
        _serialThread.SendCommand(cmd);
        CliStatusText = $"> {cmd}";
        CliCommandText = "";
    }

    private void Set<T>(ref T field, T value, [CallerMemberName] string? name = null)
    {
        if (EqualityComparer<T>.Default.Equals(field, value)) return;
        field = value;
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(name));
    }

    /// <summary>窗口关闭时清理资源。</summary>
    public void Shutdown()
    {
        if (IsRecording) Recorder.Stop();
        if (_serialThread is not null)
        {
            _serialThread.FrameReady -= OnFrameReady;
            _serialThread.CliResponse -= OnCliResponse;
            _serialThread.Stop();
            _serialThread = null;
        }
    }
}
