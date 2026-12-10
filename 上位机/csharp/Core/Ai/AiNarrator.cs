using System.Net.Http;
using System.Net.Http.Json;
using System.Text;
using System.Text.Json;
using Mpu6050Host.Core.Analysis;

namespace Mpu6050Host.Core.Ai;

/// <summary>
/// 生成式 AI 润色层：把规则式诊断引擎产出的结构化结论交给大模型，改写成一段
/// 面向工程师的自然语言诊断。模型只负责组织语言，不引入任何新数据——所有数字
/// 均来自 DiagnosisReport，避免"编数据"。未配置 API Key 或请求失败时返回 null，
/// 上层回退到规则版小结，功能不依赖网络。
/// </summary>
public static class AiNarrator
{
    private const string Endpoint = "https://api.deepseek.com/chat/completions";
    private const string Model = "deepseek-chat";

    private static readonly HttpClient Http = new() { Timeout = TimeSpan.FromSeconds(30) };

    public static string? LastError { get; private set; }
    public static string LastModel { get; private set; } = Model;

    public static async Task<string?> NarrateAsync(DiagnosisReport r, CancellationToken ct = default)
    {
        LastError = null;
        string? key = Environment.GetEnvironmentVariable("DEEPSEEK_API_KEY");
        if (string.IsNullOrWhiteSpace(key))
        {
            LastError = "未设置 DEEPSEEK_API_KEY 环境变量";
            return null;
        }

        string userPrompt = BuildPrompt(r);
        var body = new
        {
            model = Model,
            temperature = 0.3,
            messages = new object[]
            {
                new { role = "system", content = "你是惯性传感器数据分析助手。只依据给定的结构化诊断结果，用简洁、专业的中文写一段不超过 180 字的诊断结论与处置建议。不得编造任何未给出的数值或结论。" },
                new { role = "user", content = userPrompt },
            },
        };

        try
        {
            using var req = new HttpRequestMessage(HttpMethod.Post, Endpoint);
            req.Headers.Add("Authorization", $"Bearer {key}");
            req.Content = JsonContent.Create(body);

            using var resp = await Http.SendAsync(req, ct);
            string text = await resp.Content.ReadAsStringAsync(ct);
            if (!resp.IsSuccessStatusCode)
            {
                LastError = $"接口返回 {(int)resp.StatusCode}";
                return null;
            }

            using var doc = JsonDocument.Parse(text);
            string? content = doc.RootElement
                .GetProperty("choices")[0]
                .GetProperty("message")
                .GetProperty("content")
                .GetString();
            return string.IsNullOrWhiteSpace(content) ? null : content.Trim();
        }
        catch (Exception ex)
        {
            LastError = ex.Message;
            return null;
        }
    }

    private static string BuildPrompt(DiagnosisReport r)
    {
        var sb = new StringBuilder();
        sb.AppendLine($"通道：{r.Channel}，采样率 {r.SampleRate:0} Hz，样本 {r.SampleCount} 点。");
        sb.AppendLine($"均值 {r.Mean:F4}，标准差 {r.StdDev:F4}，峰峰值 {r.PeakToPeak:F4}，漂移 {r.DriftPerHour:F3}/h。");
        if (!double.IsNaN(r.Allan.AngleRandomWalk))
            sb.AppendLine($"Allan：ARW={r.Allan.AngleRandomWalk:F4}，BI={r.Allan.BiasInstability:E3}，RRW={r.Allan.RateRandomWalk:F3}。");
        sb.AppendLine("发现：");
        foreach (var f in r.Findings)
            sb.AppendLine($"- [{f.Level}] {f.Category}: {f.Message}");
        sb.AppendLine("建议：");
        foreach (var rec in r.Recommendations)
            sb.AppendLine($"- {rec.Filter} {rec.Parameter}（{rec.Reason}）");
        return sb.ToString();
    }
}
