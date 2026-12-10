using System.Globalization;
using System.IO;
using System.Windows;
using System.Windows.Controls;
using Microsoft.Win32;
using Mpu6050Host.Core;

namespace Mpu6050Host.Dialogs;

/// <summary>CSV 数据回放对话框（按原始时序把数据喂回主窗口缓冲区）。</summary>
public sealed class PlaybackDialog : Window
{
    private readonly DataBuffer _buffer;
    private readonly DataBuffer _bufferRaw;
    private readonly Action<int, double[]>? _onFrame;
    private readonly TextBlock _pathLabel = new();
    private readonly Button _playBtn = new();
    private readonly ComboBox _speedCombo = new();
    private readonly TextBox _status = new();

    private CancellationTokenSource? _cts;
    private string? _filepath;
    private double _speed = 1.0;
    private double _playStartTime;
    private bool _paused;
    private int _currentIndex;

    public PlaybackDialog(DataBuffer buffer, DataBuffer bufferRaw, Action<int, double[]>? onFrame = null)
    {
        _buffer = buffer;
        _bufferRaw = bufferRaw;
        _onFrame = onFrame;
        Title = "数据回放";
        Width = 500; Height = 320;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;

        var sp = new StackPanel { Margin = new Thickness(16) };

        var fileGroup = new GroupBox { Header = "文件", Padding = new Thickness(8) };
        var fileRow = new StackPanel { Orientation = Orientation.Horizontal };
        _pathLabel.Text = "未选择文件";
        _pathLabel.VerticalAlignment = VerticalAlignment.Center;
        var browseBtn = new Button { Content = "浏览...", Margin = new Thickness(8, 0, 0, 0), Padding = new Thickness(10, 2, 10, 2) };
        browseBtn.Click += (_, _) => Browse();
        fileRow.Children.Add(_pathLabel);
        fileRow.Children.Add(browseBtn);
        fileGroup.Content = fileRow;
        sp.Children.Add(fileGroup);

        var ctrlGroup = new GroupBox { Header = "控制", Padding = new Thickness(8), Margin = new Thickness(0, 8, 0, 0) };
        var ctrlRow = new StackPanel { Orientation = Orientation.Horizontal };
        _playBtn.Content = "▶ 播放";
        _playBtn.IsEnabled = false;
        _playBtn.Padding = new Thickness(14, 4, 14, 4);
        _playBtn.Click += (_, _) => TogglePlayback();
        ctrlRow.Children.Add(_playBtn);
        ctrlRow.Children.Add(new TextBlock { Text = "速度:", VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(16, 0, 4, 0) });
        foreach (string s in new[] { "0.25x", "0.5x", "1x", "2x", "4x" }) _speedCombo.Items.Add(s);
        _speedCombo.SelectedItem = "1x";
        _speedCombo.Width = 70;
        _speedCombo.SelectionChanged += (_, _) => _speed = ParseSpeed(_speedCombo.SelectedItem as string);
        ctrlRow.Children.Add(_speedCombo);
        ctrlGroup.Content = ctrlRow;
        sp.Children.Add(ctrlGroup);

        _status.IsReadOnly = true;
        _status.Height = 80;
        _status.Margin = new Thickness(0, 8, 0, 0);
        _status.Text = "就绪 — 请选择一个 CSV 记录文件";
        sp.Children.Add(_status);

        Content = sp;
        Closing += (_, _) => _cts?.Cancel();
    }

    /// <summary>设置界面状态用于出图（模拟已载入文件并正在回放）。</summary>
    public void SetShotState(string fileName, string status, bool playing)
    {
        _pathLabel.Text = fileName;
        _playBtn.IsEnabled = true;
        _playBtn.Content = playing ? "⏸ 暂停" : "▶ 播放";
        _status.Text = status;
    }

    private void Browse()
    {
        var dlg = new OpenFileDialog { Filter = "CSV 文件 (*.csv)|*.csv" };
        if (dlg.ShowDialog() != true) return;
        _filepath = dlg.FileName;
        _pathLabel.Text = Path.GetFileName(_filepath);
        _currentIndex = 0; // 换文件后从新文件头部开始，而非续播旧进度
        _playBtn.IsEnabled = true;
    }

    private void TogglePlayback()
    {
        if (_cts is null)
        {
            // 开始播放（从 _currentIndex，即上次暂停的位置继续）
            if (string.IsNullOrEmpty(_filepath)) return;
            _paused = false;
            _cts = new CancellationTokenSource();
            _playBtn.Content = "⏸ 暂停";
            _ = PlayAsync(_filepath, _cts.Token);
        }
        else if (_paused)
        {
            // 继续播放
            _paused = false;
            _playBtn.Content = "⏸ 暂停";
        }
        else
        {
            // 暂停，保留当前画面与进度
            _paused = true;
            _playBtn.Content = "▶ 继续";
        }
    }

    private static double ParseSpeed(string? text) => text switch
    {
        "0.25x" => 0.25, "0.5x" => 0.5, "2x" => 2.0, "4x" => 4.0, _ => 1.0,
    };

    private async Task PlayAsync(string filepath, CancellationToken token)
    {
        try
        {
            var rows = await Task.Run(() => LoadCsv(filepath), token);
            if (rows.Count == 0)
            {
                _status.Text = "CSV 无有效数据";
                return;
            }

            if (_currentIndex == 0)
            {
                // 从头回放：先清掉缓冲区里残留的实时/上次数据，并以本文件首帧时间为零点。
                // 否则回放的绝对时间戳(如 21.8s)会排在缓冲区中实时数据的(如 79.6s)之前，
                // 波形时间窗口 xMin=max(t0, xMax-10) 会倒挂，画出来只有一条直线。
                _buffer.Clear();
                _bufferRaw.Clear();
                _playStartTime = rows[0].Time;
            }

            for (int i = _currentIndex; i < rows.Count && !token.IsCancellationRequested; i++)
            {
                // 暂停时自旋等待，保留画面与进度
                while (_paused && !token.IsCancellationRequested)
                {
                    await Task.Delay(50, token);
                }
                if (token.IsCancellationRequested) break;

                var row = rows[i];
                if (i > 0)
                {
                    double dt = (row.Time - rows[i - 1].Time) / _speed;
                    if (dt > 0)
                    {
                        await Task.Delay(TimeSpan.FromSeconds(dt), token);
                    }
                }
                if (token.IsCancellationRequested) break;

                double t = row.Time - _playStartTime;
                var raw9 = new double[]
                {
                    row.Ax, row.Ay, row.Az, row.Pitch, row.Roll, row.Yaw,
                    row.Gx, row.Gy, row.Gz,
                };
                _buffer.Push(raw9, t);
                _bufferRaw.Push(raw9, t);
                _onFrame?.Invoke(row.Frame, raw9);

                _currentIndex = i + 1;
                if (i % 50 == 0)
                    _status.Text = $"回放中: 帧 {row.Frame}  AX={row.Ax:F1}  Pitch={row.Pitch:F1}°";
            }
            _status.Text = "回放完成";
            _currentIndex = 0; // 播完重置，下次从头
        }
        catch (OperationCanceledException) { _status.Text = "回放已停止"; }
        catch (Exception ex) { _status.Text = $"回放错误: {ex.Message}"; }
        finally
        {
            _cts = null;
            _paused = false;
            _playBtn.Content = "▶ 播放";
        }
    }

    private static double StopwatchGetTimestamp()
        => System.Diagnostics.Stopwatch.GetTimestamp() / (double)System.Diagnostics.Stopwatch.Frequency;

    private static List<CsvRow> LoadCsv(string filepath)
    {
        var rows = new List<CsvRow>();
        var lines = File.ReadAllLines(filepath);
        for (int i = 1; i < lines.Length; i++)
        {
            var p = lines[i].Split(',');
            if (p.Length < 11) continue;
            if (!double.TryParse(p[0], NumberStyles.Float, CultureInfo.InvariantCulture, out double time)) continue;
            if (!int.TryParse(p[1], out int frame)) continue;
            double Parse(int idx) => double.TryParse(p[idx], NumberStyles.Float, CultureInfo.InvariantCulture, out double v) ? v : 0;
            rows.Add(new CsvRow(time, frame, Parse(2), Parse(3), Parse(4), Parse(5), Parse(6), Parse(7), Parse(8), Parse(9), Parse(10)));
        }
        return rows;
    }

    private readonly record struct CsvRow(
        double Time, int Frame, double Ax, double Ay, double Az,
        double Pitch, double Roll, double Yaw, double Gx, double Gy, double Gz);
}
