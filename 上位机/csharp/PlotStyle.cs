using SkiaSharp;

namespace Mpu6050Host;

/// <summary>ScottPlot 图表统一样式：中文字体。</summary>
public static class PlotStyle
{
    /// <summary>把标题、轴标签、图例的字体设为微软雅黑，避免中文显示为方框。</summary>
    public static void ApplyChineseFont(ScottPlot.Plot plot)
    {
        var font = SKTypeface.FromFamilyName("Microsoft YaHei");
        if (font is null) return;
        plot.Axes.Title.Label.Font = font;
        plot.Axes.Bottom.Label.Font = font;
        plot.Axes.Left.Label.Font = font;
        plot.Axes.Right.Label.Font = font;
        plot.Axes.Top.Label.Font = font;
        plot.Legend.FontName = "Microsoft YaHei";
    }
}
