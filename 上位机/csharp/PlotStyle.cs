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
        // 图例走的是"字体名"查找，且关掉自动挑字体后不再回退；
        // 实测图例只认 "Microsoft YaHei UI"，用 "Microsoft YaHei" 会显示成方框。
        plot.Legend.SetBestFontOnEachRender = false;
        plot.Legend.FontName = "Microsoft YaHei UI";
    }
}
