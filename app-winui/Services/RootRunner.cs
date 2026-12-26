using System.Diagnostics;
using System.Text;

namespace LabWinUI.Services;

/// <summary>
/// 调用 Python CLI 的 root 编排子命令（<c>emu root ...</c>），异步收集标准输出/错误。
/// 编排逻辑仍在 Python core/avd_root.py，本层只起子进程、回填结果，不重复实现。
/// </summary>
public sealed class RootRunner
{
    private readonly string _projectRoot;

    public RootRunner(string projectRoot) => _projectRoot = projectRoot;

    public record Result(int Code, string Output);

    /// <summary>
    /// 执行 <c>python cli.py emu root [--variant &lt;v&gt;] &lt;subcmd&gt; ...</c>。
    /// </summary>
    /// <param name="rootArgs">传给 <c>emu root</c> 的完整参数（含 --variant 与子命令）。</param>
    /// <param name="progress">逐行回调，便于把输出实时刷到界面。</param>
    /// <param name="timeout">超时秒数。</param>
    public async Task<Result> RunAsync(IEnumerable<string> rootArgs,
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
        psi.ArgumentList.Add("cli.py");
        psi.ArgumentList.Add("emu");
        psi.ArgumentList.Add("root");
        foreach (var a in rootArgs) psi.ArgumentList.Add(a);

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
