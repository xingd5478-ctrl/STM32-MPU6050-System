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
}
