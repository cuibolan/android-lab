using System.Diagnostics;
using System.IO;
using System.Text;

namespace LabWinUI.Services;

/// <summary>
/// 直连 adb.exe 的轻量封装，对齐 Python core/adb.py 的对外接口。
/// 命令以参数列表交给进程（不经 shell），避免 Windows 路径空格截断。
/// </summary>
public sealed class AdbClient
{
    public string Exe { get; }
    public string Host { get; }
    public int Port { get; }
    public string Serial { get; }

    public AdbClient(string exe, string host, int port)
    {
        Exe = exe ?? "";
        Host = host;
        Port = port;
        Serial = $"{host}:{port}";
    }

    public bool Ready => !string.IsNullOrEmpty(Exe) && File.Exists(Exe);

    public string Connect() => Run(new[] { "connect", Serial }, 20);

    /// <summary>device / offline / unauthorized / not_found。</summary>
    public string State()
    {
        try
        {
            var outText = Run(new[] { "devices" }, 15);
            foreach (var line in outText.Split('\n'))
            {
                var t = line.Trim();
                if (t.Contains(Serial))
                {
                    var parts = t.Split(' ', StringSplitOptions.RemoveEmptyEntries);
                    return parts.Length > 1 ? parts[1] : "unknown";
                }
            }
            return "not_found";
        }
        catch
        {
            return "not_found";
        }
    }

    public Dictionary<string, string> DeviceInfo()
    {
        var info = new Dictionary<string, string>();
        foreach (var key in new[]
        {
            "ro.product.model", "ro.build.version.release", "ro.product.cpu.abilist",
            "sys.boot_completed", "ro.build.type"
        })
        {
            try { info[key] = Shell($"getprop {key}", 15).Trim(); }
            catch { info[key] = ""; }
        }
        return info;
    }

    public string Shell(string cmd, int timeout = 30) => Run(new[] { "shell", cmd }, timeout);

    public string Root() => Run(new[] { "root" }, 20);

    /// <summary>exec-out screencap -p 直读 PNG 二进制。</summary>
    public byte[] Screenshot()
    {
        if (!Ready) throw new InvalidOperationException("adb.exe 未找到");
        var cmd = Build(new[] { "exec-out", "screencap", "-p" });
        using var p = new Process { StartInfo = MakeInfo(cmd) };
        p.Start();
        using var ms = new MemoryStream();
        p.StandardOutput.BaseStream.CopyTo(ms);
        p.StandardError.ReadToEnd();
        p.WaitForExit(30);
        return ms.ToArray();
    }

    // ---- 底层执行 ----

    private static readonly HashSet<string> NoSerial = new()
    {
        "connect", "disconnect", "devices", "start-server", "kill-server", "version", "help"
    };

    private List<string> Build(IEnumerable<string> args)
    {
        var cmd = new List<string> { Exe };
        var first = args.FirstOrDefault();
        if (!string.IsNullOrEmpty(Serial) && first != null && !NoSerial.Contains(first))
            cmd.AddRange(new[] { "-s", Serial });
        cmd.AddRange(args);
        return cmd;
    }

    private ProcessStartInfo MakeInfo(List<string> cmd) => new()
    {
        FileName = cmd[0],
        Arguments = ArgString(cmd.Skip(1)),
        UseShellExecute = false,
        RedirectStandardOutput = true,
        RedirectStandardError = true,
        CreateNoWindow = true,
        StandardOutputEncoding = Encoding.UTF8,
        StandardErrorEncoding = Encoding.UTF8,
    };

    public string Run(IEnumerable<string> args, int timeout = 30)
    {
        if (!Ready) throw new InvalidOperationException("adb.exe 未找到");
        var cmd = Build(args);
        using var p = new Process { StartInfo = MakeInfo(cmd) };
        p.Start();
        var stdout = p.StandardOutput.ReadToEnd();
        var stderr = p.StandardError.ReadToEnd();
        if (!p.WaitForExit(timeout))
        {
            try { p.Kill(); } catch { }
            throw new InvalidOperationException($"adb 命令超时（{timeout}s）");
        }
        return ((stdout ?? "") + (stderr ?? "")).Trim();
    }

    private static string ArgString(IEnumerable<string> args) =>
        string.Join(" ", args.Select(a =>
        {
            var esc = a.Replace("\"", "\\\"");
            return esc.Contains(' ') ? $"\"{esc}\"" : esc;
        }));
}
