using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;

namespace LabWinUI.Services;

/// <summary>远程目录里的一项。</summary>
public sealed class RemoteEntry
{
    public string Name { get; set; } = "";
    public string Perm { get; set; } = "";
    public string Size { get; set; } = "";
    public string Date { get; set; } = "";
    public bool IsDir { get; set; }
    public string Type => IsDir ? "目录" : "文件";
}

/// <summary>已安装应用。</summary>
public sealed class PackageEntry
{
    public string Name { get; set; } = "";
    public string Version { get; set; } = "";
    public string Kind { get; set; } = "";
    public string Status { get; set; } = "";
}

/// <summary>
/// 直连 adb.exe 的轻量封装，对齐 Python core/adb.py。
/// 命令以参数列表交给进程（不经 shell），避免 Windows 路径空格截断。
/// </summary>
public sealed class AdbClient
{
    /// <summary>纯 IPv4 可达的 captive portal 204 探测端点（绕开 google.com 无效 v6 AAAA 导致的超时）。</summary>
    public const string PortalProbeUrl = "http://connectivitycheck.gstatic.com/generate_204";

    public string Exe { get; }
    public string Host { get; }
    public int Port { get; }
    public string Serial { get; }
    /// <summary>备选 serial（如 emulator-5560），adb server 重启后 TCP 条目可能未注册时用于状态识别。</summary>
    public string AltSerial { get; }
    /// <summary>最近一次探测到在线的 serial，命令执行优先使用。</summary>
    public string ActiveSerial { get; private set; } = "";

    public AdbClient(string exe, string host, int port, string? altSerial = null)
    {
        Exe = exe ?? "";
        Host = host;
        Port = port;
        Serial = $"{host}:{port}";
        AltSerial = altSerial ?? "";
    }

    public bool Ready => !string.IsNullOrEmpty(Exe) && File.Exists(Exe);

    public string Connect() => Run(new[] { "connect", Serial }, 20);

    public string Disconnect() => Run(new[] { "disconnect", Serial }, 15);

    /// <summary>device / offline / unauthorized / not_found。</summary>
    public string State()
    {
        try
        {
            var outText = Run(new[] { "devices" }, 15);
            foreach (var line in outText.Split('\n'))
            {
                var t = line.Trim();
                // adb devices 的设备行以 Tab 分隔，不是空格
                bool match = t.Contains(Serial) ||
                             (!string.IsNullOrEmpty(AltSerial) && t.Contains(AltSerial));
                if (!match) continue;
                ActiveSerial = (!string.IsNullOrEmpty(AltSerial) && t.StartsWith(AltSerial))
                    ? AltSerial : Serial;
                var parts = t.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
                return parts.Length > 1 ? parts[1] : "unknown";
            }
            return "not_found";
        }
        catch
        {
            return "not_found";
        }
    }

    public string Prop(string key)
    {
        try { return Shell($"getprop {key}", 15).Trim(); }
        catch { return ""; }
    }

    public Dictionary<string, string> DeviceInfo()
    {
        var info = new Dictionary<string, string>();
        foreach (var key in new[]
        {
            "ro.product.model", "ro.build.version.release", "ro.build.version.sdk",
            "ro.product.cpu.abilist", "sys.boot_completed", "ro.build.type", "ro.debuggable"
        })
        {
            info[key] = Prop(key);
        }
        return info;
    }

    public string Shell(string cmd, int timeout = 30) => Run(new[] { "shell", cmd }, timeout);

    /// <summary>轮询等待开机完成（sys.boot_completed=1），超时返回 false。</summary>
    public bool WaitBoot(int timeoutSec = 120, int pollMs = 2000)
    {
        var deadline = DateTime.UtcNow.AddSeconds(timeoutSec);
        while (DateTime.UtcNow < deadline)
        {
            try { Connect(); } catch { }
            if (Prop("sys.boot_completed") == "1") return true;
            Thread.Sleep(pollMs);
        }
        return false;
    }

    /// <summary>把 HTTPS / fallback 探测端点改到纯 v4 的 204 地址；无 root 时跳过。返回动作说明。</summary>
    public string FixCaptivePortal()
    {
        var who = SuShell("id", 15);
        if (!who.Contains("uid=0")) return "skipped (no root)";
        foreach (var key in new[] { "captive_portal_https_url", "captive_portal_fallback_url" })
            SuShell($"settings put global {key} {PortalProbeUrl}", 20);
        SuShell("svc data disable", 20);
        SuShell("svc data enable", 20);
        return "applied";
    }


    /// <summary>优先 su -c，失败退回 shell（Play 镜像无 root）。</summary>
    public string SuShell(string cmd, int timeout = 30)
    {
        var r = Run(new[] { "shell", $"su -c {Quote(cmd)}" }, timeout);
        if (r.Contains("not found") || r.Contains("Permission denied") || r.Contains("inaccessible"))
            r = Run(new[] { "shell", cmd }, timeout);
        return r;
    }

    public string Root() => Run(new[] { "root" }, 20);

    public string Whoami() => Shell("id", 15).Trim();

    // ---- 应用 ----

    /// <summary>kind: "third" 第三方 / "system" 系统 / "all" 全部。</summary>
    public List<string> ListPackages(string kind = "third")
    {
        var arg = kind switch { "third" => "-3", "system" => "-s", _ => "" };
        var cmd = string.IsNullOrEmpty(arg) ? "pm list packages" : $"pm list packages {arg}";
        var raw = Shell(cmd, 40);
        return raw.Split('\n')
            .Select(l => l.Trim())
            .Where(l => l.StartsWith("package:"))
            .Select(l => l.Substring("package:".Length).Trim())
            .Where(l => l.Length > 0)
            .OrderBy(l => l, StringComparer.OrdinalIgnoreCase)
            .ToList();
    }

    public string PackageVersion(string pkg)
    {
        try
        {
            var info = Shell($"dumpsys package {pkg}", 20);
            foreach (var line in info.Split('\n'))
            {
                var t = line.Trim();
                if (t.StartsWith("versionName=")) return t.Substring("versionName=".Length).Trim();
            }
        }
        catch { }
        return "";
    }

    public bool IsSystemPackage(string pkg)
    {
        try
        {
            var r = Shell($"pm path {pkg}", 15);
            return r.Contains("/system/") || r.Contains("/product/") || r.Contains("/vendor/");
        }
        catch { return false; }
    }

    public string Install(string apkPath) => Run(new[] { "install", "-r", apkPath }, 180);

    public string Uninstall(string pkg) => Run(new[] { "uninstall", pkg }, 60);

    public string LaunchApp(string pkg) =>
        Shell($"monkey -p {pkg} -c android.intent.category.LAUNCHER 1", 30);

    public string ForceStop(string pkg) => Shell($"am force-stop {pkg}", 20);

    public string ClearData(string pkg) => Shell($"pm clear {pkg}", 30);

    public string SetEnabled(string pkg, bool enabled) =>
        Shell($"pm {(enabled ? "enable" : "disable")} {pkg}", 20);

    public string ExportApk(string pkg)
    {
        var pathOut = Shell($"pm path {pkg}", 15);
        var line = pathOut.Split('\n').FirstOrDefault(l => l.StartsWith("package:"));
        return line == null ? "" : line.Substring("package:".Length).Trim();
    }

    public bool PullFile(string remote, string local)
    {
        var r = Run(new[] { "pull", remote, local }, 300);
        return r.Contains("1 file pulled") || r.Contains("pulled") && !r.Contains("error");
    }

    public string PushFile(string local, string remote) => Run(new[] { "push", local, remote }, 300);

    /// <summary>递归推送目录内容（`<dir>/.` 避免在设备侧套成嵌套子目录）。</summary>
    public string PushDir(string local, string remote)
    {
        var localArg = local.Replace("\\", "/").TrimEnd('/') + "/.";
        return Run(new[] { "push", localArg, remote.TrimEnd('/') + "/" }, 300);
    }

    /// <summary>递归拉取目录内容（`<dir>/.` 避免在主机侧套成嵌套子目录）。</summary>
    public string PullDir(string remote, string local)
    {
        var remoteArg = remote.TrimEnd('/') + "/.";
        return Run(new[] { "pull", remoteArg, local }, 300);
    }

    public string EnsureRemoteDir(string remote) => Shell($"mkdir -p {remote}", 20);

    // ---- 文件 ----

    /// <summary>最近一次列目录是否被权限拒绝（Permission denied）。</summary>
    public bool LastAccessDenied { get; private set; }

    public List<RemoteEntry> Ls(string remotePath, bool asRoot = false)
    {
        var list = new List<RemoteEntry>();
        LastAccessDenied = false;
        // -L 解引用符号链接：/sdcard 这类指向目录的链接直接列出目标内容，而不是只显示链接本身
        string raw;
        try
        {
            var cmd = $"ls -laL {Quote(remotePath)}";
            raw = asRoot ? SuShell(cmd, 30) : Shell(cmd, 30);
        }
        catch { return list; }

        if (raw.Contains("Permission denied", StringComparison.OrdinalIgnoreCase))
            LastAccessDenied = true;

        foreach (var line in raw.Split('\n'))
        {
            var t = line.TrimEnd();
            if (t.Length < 10 || t.StartsWith("total")) continue;
            var parts = t.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
            if (parts.Length < 7) continue;
            var perm = parts[0];
            if (perm.Length < 10 || perm.Contains('?')) continue;
            if (perm[0] != '-' && perm[0] != 'd' && perm[0] != 'l') continue;

            // 日期段：近期为 YYYY-MM-DD HH:MM；传统为 Mon DD HH:MM（或 Mon DD YYYY）
            int nameStart;
            string date;
            bool isoDate = parts[5].Length >= 4 && char.IsDigit(parts[5][0]);
            if (isoDate)
            {
                nameStart = 7;
                date = parts.Length >= 8 ? $"{parts[5]} {parts[6]}" : "";
            }
            else
            {
                nameStart = 8;
                date = string.Join(" ", parts.Skip(5).Take(3));
            }

            // 链接行名称去掉 " -> target" 后缀
            var arrow = Array.IndexOf(parts, "->");
            var nameParts = arrow >= 0
                ? parts.Skip(nameStart).Take(arrow - nameStart)
                : parts.Skip(nameStart);
            var name = string.Join(" ", nameParts);
            if (name is "." or ".." || name.Length == 0) continue;

            list.Add(new RemoteEntry
            {
                Perm = perm,
                Size = parts[4],
                Date = date,
                Name = name,
                IsDir = perm[0] == 'd',
            });
        }
        return list.OrderByDescending(e => e.IsDir).ThenBy(e => e.Name, StringComparer.OrdinalIgnoreCase).ToList();
    }

    public string MkDir(string remotePath) => Shell($"mkdir -p {Quote(remotePath)}", 20);

    public string RemoveRemote(string remotePath) => Shell($"rm -rf {Quote(remotePath)}", 60);

    // ---- 截图 ----

    /// <summary>exec-out screencap -p 直读 PNG 二进制。</summary>
    public byte[] Screenshot()
    {
        if (!Ready) throw new InvalidOperationException("adb.exe 未找到");
        var cmd = Build(new[] { "exec-out", "screencap", "-p" });
        var psi = MakeInfo(cmd);
        psi.StandardOutputEncoding = null; // 二进制流，不做文本解码
        using var p = new Process { StartInfo = psi };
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
        var useSerial = !string.IsNullOrEmpty(ActiveSerial) ? ActiveSerial : Serial;
        if (!string.IsNullOrEmpty(useSerial) && first != null && !NoSerial.Contains(first))
            cmd.AddRange(new[] { "-s", useSerial });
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

    private static string Quote(string s) => s.Contains(' ') ? $"'{s.Replace("'", "'\\''")}'" : s;

    private static string ArgString(IEnumerable<string> args) =>
        string.Join(" ", args.Select(a =>
        {
            var esc = a.Replace("\"", "\\\"");
            return esc.Contains(' ') ? $"\"{esc}\"" : esc;
        }));
}
