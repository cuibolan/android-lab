using System.Diagnostics;
using System.IO;

namespace LabWinUI.Services;

/// <summary>
/// 官方 Android Emulator 后端：探测实例进程、按 build_args 拉起 AVD、停止实例。
/// 启动参数与环境变量对齐 Python core/emulator.py，包含 image.sysdir.1 同步。
/// </summary>
public sealed class EmulatorBackend
{
    private readonly LabConfig _cfg;

    public EmulatorBackend(LabConfig cfg)
    {
        _cfg = cfg;
        EmulatorExe = Path.Combine(cfg.SdkRoot, "emulator", "emulator.exe");
    }

    public string SdkRoot => _cfg.SdkRoot;
    public string Avd => _cfg.Avd;
    public int ConsolePort => _cfg.ConsolePort;
    public int AdbPort => _cfg.AdbPort;
    public string Host => _cfg.Host;
    public string EmulatorExe { get; }
    public bool EmulatorAvailable => File.Exists(EmulatorExe);

    /// <summary>最近一次 Start 时的 AVD 物化说明，供界面显示。</summary>
    public string LastProvisionNote { get; private set; } = "";

    /// <summary>官方 emulator 子进程即 qemu-system-x86_64。</summary>
    public bool Running()
    {
        try { return Process.GetProcessesByName("qemu-system-x86_64").Length > 0; }
        catch { return false; }
    }

    public string Version()
    {
        if (!EmulatorAvailable) return "";
        try
        {
            var psi = new ProcessStartInfo
            {
                FileName = EmulatorExe,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };
            psi.ArgumentList.Add("-version");
            using var p = Process.Start(psi);
            if (p is null) return "";
            var txt = (p.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd()).Trim();
            p.WaitForExit(30);
            return txt.Split('\n').FirstOrDefault()?.Trim() ?? "";
        }
        catch { return ""; }
    }

    /// <summary>
    /// 把 lab.json 的 sysdir 同步进 AVD config.ini。
    /// emulator.exe 只认 config.ini 的 image.sysdir.1，不读 lab.json；
    /// 不同步的表现是「配置改了，起来的还是旧镜像」。返回是否发生改写。
    /// </summary>
    public bool SyncSysDir()
    {
        var want = (_cfg.SysDir ?? "").Trim();
        if (want.Length == 0) return false;
        var ini = _cfg.AvdConfigIni;
        if (!File.Exists(ini)) return false;

        var target = want.Replace('\\', '/').TrimEnd('/') + "/";
        var lines = File.ReadAllLines(ini).ToList();
        bool changed = false, found = false;
        for (int i = 0; i < lines.Count; i++)
        {
            if (lines[i].TrimStart().StartsWith("image.sysdir.1"))
            {
                found = true;
                var cur = lines[i].Contains('=') ? lines[i].Split('=', 2)[1].Trim() : "";
                if (cur != target) { lines[i] = $"image.sysdir.1={target}"; changed = true; }
            }
        }
        if (!found) { lines.Add($"image.sysdir.1={target}"); changed = true; }
        if (changed) File.WriteAllLines(ini, lines);
        return changed;
    }

    public List<string> BuildArgs(bool headless, bool wipe = false)
    {
        var args = new List<string>
        {
            "-avd", _cfg.Avd,
            "-port", _cfg.ConsolePort.ToString(),
            "-no-boot-anim", "-no-metrics",
            "-gpu", _cfg.Gpu,
            "-memory", _cfg.MemoryMb.ToString(),
            "-cores", _cfg.Cpus.ToString(),
            "-netdelay", "none", "-netspeed", "full",
            "-dns-server", "223.5.5.5,119.29.29.29",
        };
        // Vulkan feature 名见 advancedFeatures.ini（Vulkan，默认 off）。
        var vulkan = (_cfg.Vulkan ?? "off").Trim().ToLowerInvariant();
        if (vulkan == "on") args.AddRange(new[] { "-feature", "Vulkan" });
        else if (vulkan == "off") args.AddRange(new[] { "-feature", "-Vulkan" });
        if (wipe) args.Add("-wipe-data");
        else args.Add("-no-snapshot-load");   // 不加载旧快照，退出时仍保存新快照
        if (headless) args.Add("-no-window");
        return args;
    }

    /// <summary>启动实例，返回进程 id（失败抛异常）。</summary>
    public int Start(bool headless, bool wipe = false)
    {
        if (!EmulatorAvailable)
            throw new FileNotFoundException("emulator.exe 未找到（先跑 python cli.py emu fetch-sdk）：" + EmulatorExe);

        // AVD 不存在就先按 config/avd 模板物化一份，否则 emulator 直接报 unknown AVD
        var (_, avdNote) = AvdProvisioner.Ensure(_cfg);
        LastProvisionNote = avdNote;
        SyncSysDir();

        var psi = new ProcessStartInfo
        {
            FileName = EmulatorExe,
            WorkingDirectory = Path.Combine(_cfg.SdkRoot, "emulator"),
            UseShellExecute = false,
        };
        foreach (var a in BuildArgs(headless, wipe)) psi.ArgumentList.Add(a);

        psi.EnvironmentVariables["ANDROID_SDK_ROOT"] = _cfg.SdkRoot;
        psi.EnvironmentVariables["ANDROID_HOME"] = _cfg.SdkRoot;
        psi.EnvironmentVariables["ANDROID_AVD_HOME"] = Path.Combine(_cfg.SdkRoot, "avd");

        var p = Process.Start(psi);
        return p?.Id ?? 0;
    }

    /// <summary>停止实例：优先 emulator console kill，兜底按进程名结束。</summary>
    public (int rc, string Message) Stop()
    {
        try
        {
            var psi = new ProcessStartInfo
            {
                FileName = _cfg.AdbExe,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };
            foreach (var a in new[] { "-s", $"emulator-{_cfg.ConsolePort}", "emu", "kill" })
                psi.ArgumentList.Add(a);
            using var kp = Process.Start(psi);
            kp?.WaitForExit(10);
        }
        catch { }

        foreach (var name in new[] { "qemu-system-x86_64", "emulator" })
        {
            try
            {
                foreach (var pr in Process.GetProcessesByName(name))
                    pr.Kill();
            }
            catch { }
        }
        return (0, "stopped");
    }

    /// <summary>换镜像前置动作：作废旧快照（否则会从旧快照恢复，新镜像等于没换）。</summary>
    public bool ClearSnapshots()
    {
        try
        {
            if (Directory.Exists(_cfg.SnapshotsDir))
            {
                Directory.Delete(_cfg.SnapshotsDir, true);
                return true;
            }
        }
        catch { }
        return false;
    }
}
