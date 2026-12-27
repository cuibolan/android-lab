using System.Diagnostics;
using System.Text;

namespace LabWinUI.Services;

/// <summary>
/// 通用 CLI 子进程封装：起 <c>python cli.py &lt;args&gt;</c>，异步收集标准输出/错误。
/// 下载、root 编排等较重逻辑都复用 Python 侧实现，本层只起进程、回填结果。
/// </summary>
public sealed class CliRunner
{
    private readonly string _projectRoot;

    public CliRunner(string projectRoot) => _projectRoot = projectRoot;

    public record Result(int Code, string Output);

    /// <summary>
    /// 执行 <c>python cli.py &lt;args&gt;</c>。<paramref name="args"/> 为 cli.py 之后的完整参数。
    /// </summary>
    public async Task<Result> RunAsync(IEnumerable<string> args,
                                       IProgress<string>? progress = null,
                                       int timeout = 300)
    {
        var psi = new ProcessStartInfo
        {
            FileName = "python",
            WorkingDirectory = _projectRoot,
            UseShellExecute = false,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            CreateNoWindow = true,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
        };
        // 强制 Python 以 UTF-8 写标准输出/错误，与上面的 UTF-8 解码对齐；
        // 否则 Windows 下 Python 默认按 locale（GBK）编码中文，按 UTF-8 读会乱码。
        psi.EnvironmentVariables["PYTHONUTF8"] = "1";
        psi.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
        // 关闭 Python 块缓冲：联网拉取上游脚本/资产等阶段的提示能逐行实时回到输出框，
        // 否则子进程非 TTY 时 stdout 攒在缓冲区，要等到进程退出才一次性吐出，页面像卡死。
        psi.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
        psi.ArgumentList.Add("cli.py");
        foreach (var a in args) psi.ArgumentList.Add(a);

        var sb = new StringBuilder();
        using var p = new Process { StartInfo = psi };
        p.Start();

        var readOut = ReadLinesAsync(p.StandardOutput, line =>
        {
            sb.AppendLine(line);
            progress?.Report(line);
        });
        var readErr = ReadLinesAsync(p.StandardError, line =>
        {
            sb.AppendLine(line);
            progress?.Report(line);
        });
        await Task.WhenAll(readOut, readErr);

        if (!await Task.Run(() => p.WaitForExit(timeout * 1000)))
        {
            try { p.Kill(); } catch { }
            sb.AppendLine($"[超时 {timeout}s]");
        }
        return new Result(p.ExitCode, sb.ToString().Trim());
    }

    private static async Task ReadLinesAsync(StreamReader reader, Action<string> onLine)
    {
        string? line;
        while ((line = await reader.ReadLineAsync()) != null) onLine(line);
    }
}
