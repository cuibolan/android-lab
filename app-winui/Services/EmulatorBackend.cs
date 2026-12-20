using System.Diagnostics;
using System.IO;

namespace LabWinUI.Services;

/// <summary>
/// 官方 Android Emulator 后端：探测实例进程、按 build_args 拉起 AVD、停止实例。
/// 启动参数与环境变量对齐 Python core/emulator.py。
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

    /// <summary>官方 emulator 子进程即 qemu-system-x86_64。</summary>
    public bool Running() =>
        Process.GetProcessesByName("qemu-system-x86_64").Length > 0;

    public List<string> BuildArgs(bool headless)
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
            "-no-snapshot-load",
        };
        if (headless) args.Add("-no-window");
        return args;
    }

    /// <summary>启动实例，返回进程 id（失败返回 0）。</summary>
    public int Start(bool headless)
    {
        if (!EmulatorAvailable)
            throw new FileNotFoundException("emulator.exe 未找到：" + EmulatorExe);

        var psi = new ProcessStartInfo
        {
            FileName = EmulatorExe,
            WorkingDirectory = Path.Combine(_cfg.SdkRoot, "emulator"),
            UseShellExecute = false,
        };
        foreach (var a in BuildArgs(headless)) psi.ArgumentList.Add(a);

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
            var serial = $"emulator-{_cfg.ConsolePort}";
            var killPsi = new ProcessStartInfo
            {
                FileName = _cfg.AdbExe,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
            };
            foreach (var a in new[] { "-s", serial, "emu", "kill" })
                killPsi.ArgumentList.Add(a);
            using var kp = Process.Start(killPsi);
            kp?.WaitForExit(10);
        }
        catch { /* console 不可达时走兜底 */ }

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
}
