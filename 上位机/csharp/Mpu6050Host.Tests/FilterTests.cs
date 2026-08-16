using Mpu6050Host.Core.Filters;

namespace Mpu6050Host.Tests;

public class FilterTests
{
    [Fact]
    public void NoFilter_Passthrough()
    {
        var f = new NoFilter();
        Assert.Equal(3.14, f.Filter(3.14), 12);
        Assert.Equal(-7.0, f.Filter(-7.0), 12);
    }

    [Fact]
    public void MovingAverage_ComputesWindowMean()
    {
        var f = new MovingAverageFilter(window: 2);
        Assert.Equal(1.0, f.Filter(1.0), 12); // [1] → 1
        Assert.Equal(2.0, f.Filter(3.0), 12); // [1,3] → 2
        Assert.Equal(4.0, f.Filter(5.0), 12); // [3,5] → 4
    }

    [Fact]
    public void MovingAverage_SetWindow_ShrinksBuffer()
    {
        var f = new MovingAverageFilter(window: 4);
        f.Filter(1.0); f.Filter(3.0); f.Filter(5.0); f.Filter(7.0); // [1,3,5,7]
        f.SetWindow(2);                                            // 缩到 [5,7]
        Assert.Equal(3.5, f.Filter(0.0), 12);                      // [7,0] → 3.5
    }

    [Fact]
    public void MedianFilter_RejectsImpulse()
    {
        var f = new MedianFilter(window: 3);
        f.Filter(1.0);
        f.Filter(100.0);                       // 脉冲
        Assert.Equal(2.0, f.Filter(2.0), 12);  // 中值 2，脉冲被滤除
    }

    [Fact]
    public void ExponentialFilter_Blends()
    {
        var f = new ExponentialFilter(alpha: 0.5);
        Assert.Equal(10.0, f.Filter(10.0), 12); // 首值直通
        Assert.Equal(15.0, f.Filter(20.0), 12); // 0.5*20 + 0.5*10
    }

    [Fact]
    public void ComplementaryFilter_ConvergesToConstant()
    {
        var f = new ComplementaryFilter(alpha: 0.9);
        for (int i = 0; i < 200; i++) f.Filter(1.0);
        Assert.Equal(1.0, f.Filter(1.0), 2);
    }

    [Fact]
    public void KalmanFilter_ConvergesToConstant()
    {
        var f = new KalmanFilter();
        for (int i = 0; i < 300; i++) f.Filter(1.0);
        Assert.Equal(1.0, f.Filter(1.0), 1);
    }

    [Fact]
    public void AdaptiveKalmanFilter_ConvergesToConstant()
    {
        var f = new AdaptiveKalmanFilter();
        for (int i = 0; i < 300; i++) f.Filter(1.0);
        Assert.Equal(1.0, f.Filter(1.0), 1);
    }

    [Theory]
    [InlineData("移动平均", typeof(MovingAverageFilter))]
    [InlineData("巴特沃斯低通", typeof(ButterworthFilter))]
    [InlineData("中值滤波", typeof(MedianFilter))]
    [InlineData("指数加权平均", typeof(ExponentialFilter))]
    [InlineData("互补滤波", typeof(ComplementaryFilter))]
    [InlineData("卡尔曼滤波", typeof(KalmanFilter))]
    [InlineData("自适应卡尔曼", typeof(AdaptiveKalmanFilter))]
    [InlineData("关闭", typeof(NoFilter))]
    [InlineData("不存在的名字", typeof(NoFilter))] // 回退到直通
    public void Registry_CreatesCorrectType(string name, Type expected)
    {
        Assert.IsType(expected, FilterRegistry.Create(name));
    }

    [Fact]
    public void FilterManager_ChannelsAreIndependent()
    {
        var mgr = new FilterManager("移动平均", channelCount: 3);
        mgr.Apply(0, 100.0);                       // 通道 0 收到 100
        Assert.Equal(0.0, mgr.Apply(1, 0.0), 12);  // 通道 1 独立，不受影响

        mgr.ChangeFilter("关闭");
        Assert.Equal(7.0, mgr.Apply(0, 7.0), 12);  // 切换后直通
    }
}
