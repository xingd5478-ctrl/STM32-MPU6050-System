using Mpu6050Host.ViewModels;

namespace Mpu6050Host.Tests;

/// <summary>ViewModel 逻辑测试 —— MVVM 的核心收益：不用起 WPF 窗口就能测业务逻辑。</summary>
public class MainViewModelTests
{
    [Fact]
    public void ChangeFilter_UpdatesStatusAndParam()
    {
        var vm = new MainViewModel(); // 默认同步 postToUi，可在无 UI 下运行

        vm.ChangeFilter("中值滤波");

        Assert.Equal("滤波: 中值滤波", vm.StatusFilterText);
        Assert.Equal("窗口:", vm.ParamLabelText);
        Assert.Equal("7", vm.ParamValueText);
    }

    [Fact]
    public void ApplyFilterParam_ClampsToRange()
    {
        var vm = new MainViewModel();
        vm.ChangeFilter("中值滤波"); // 范围 3..21

        int clamped = vm.ApplyFilterParamFromText("999");

        Assert.Equal(21, clamped);
        Assert.Equal("21", vm.ParamValueText);
    }

    [Fact]
    public void ProcessPlaybackFrame_UpdatesStatus()
    {
        var vm = new MainViewModel();
        var raw9 = new double[] { 1, 2, 3, 4, 5, 6, 7, 8, 9 };

        vm.ProcessPlaybackFrame(42, raw9);

        Assert.Equal("帧数: 42", vm.StatusFrameText);
        Assert.Equal("帧率: 回放", vm.StatusFpsText);
        Assert.Equal("序列号: 42", vm.StatusSeqText);
    }

    [Fact]
    public void TickStatus_ResetsPlaybackFps_WhenNoNewFrames()
    {
        // 回放结束后不应一直显示“帧率: 回放”，1.5s 内没有新帧就归零
        double now = 0;
        var vm = new MainViewModel(clock: () => now);

        vm.ProcessPlaybackFrame(42, new double[9]);
        Assert.Equal("帧率: 回放", vm.StatusFpsText);

        now = 1.0;
        vm.TickStatus();
        Assert.Equal("帧率: 回放", vm.StatusFpsText); // 仍在回放窗口内

        now = 2.0;
        vm.TickStatus();
        Assert.Equal("帧率: 0 FPS", vm.StatusFpsText);
    }

    [Fact]
    public void TickStatus_WithoutRecording_DoesNotThrow()
    {
        var vm = new MainViewModel(clock: () => 0);

        vm.TickStatus();

        Assert.Equal("帧率: 0 FPS", vm.StatusFpsText);
    }
}
