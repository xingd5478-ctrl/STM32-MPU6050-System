using Mpu6050Host.Core.Serial;

namespace Mpu6050Host.Tests;

/// <summary>帧率统计测试：窗口内帧数即 FPS，且与界面刷新快慢无关。</summary>
public class FrameRateMeterTests
{
    [Fact]
    public void CountsFramesWithinOneSecondWindow()
    {
        var meter = new FrameRateMeter();
        for (int i = 0; i < 100; i++) meter.Add(i / 100.0); // 0.00 .. 0.99 秒，100Hz

        Assert.Equal(100, meter.GetFps(0.99), 6);
        Assert.Equal(50, meter.GetFps(1.49), 6);  // 只保留 0.50..0.99
        Assert.Equal(0, meter.GetFps(2.50), 6);
    }

    [Fact]
    public void IgnoresFramesOlderThanWindow_WindowIsSmooth()
    {
        var meter = new FrameRateMeter();
        for (int i = 0; i < 100; i++) meter.Add(i / 100.0);

        // 掉帧：接下来 1 秒只来 30 帧
        for (int i = 0; i < 30; i++) meter.Add(1.0 + (i + 0.5) / 30.0);

        // 2.0s 时窗口是 (1.0, 2.0]，只统计掉帧后的 30 帧
        Assert.Equal(30, meter.GetFps(2.0), 6);
    }

    [Fact]
    public void CapacityKeepsNewestFrames()
    {
        var meter = new FrameRateMeter(capacity: 10);
        for (int i = 0; i < 25; i++) meter.Add(i * 0.001);

        Assert.Equal(10, meter.GetFps(0.025), 6);
    }

    [Fact]
    public void Reset_ClearsWindow()
    {
        var meter = new FrameRateMeter();
        for (int i = 0; i < 50; i++) meter.Add(i * 0.01);

        meter.Reset();

        Assert.Equal(0, meter.GetFps(0.5), 6);
    }
}
