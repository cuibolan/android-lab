using System.Diagnostics;

namespace LabWinUI.Services;

/// <summary>全局共享的配置/后端/adb 三件套与连接状态。页面统一从这里取。</summary>
public sealed class AppState
{
    public static AppState Current { get; } = new();

    public LabConfig Cfg { get; private set; } = null!;
    public EmulatorBackend Emu { get; private set; } = null!;
    public AdbClient Adb { get; private set; } = null!;

    /// <summary>adb 状态：device / offline / not_found / …</summary>
    public string AdbState { get; private set; } = "not_found";
    public bool EngineRunning { get; private set; }

    public bool Ready => AdbState == "device";
    public string EngineText => EngineRunning ? "引擎运行中" : "引擎未启动";

    /// <summary>状态刷新后触发，供主窗口更新状态栏与首页卡片。</summary>
    public event Action? Updated;

    private AppState() { }

    public void Reload()
    {
        Cfg = LabConfig.Load();
        Emu = new EmulatorBackend(Cfg);
        Adb = new AdbClient(Cfg.AdbExe, Cfg.Host, Cfg.AdbPort, Cfg.AdbSerialForConsole);
    }

    /// <summary>后台线程探测，回到 UI 线程触发 Updated。</summary>
    public async Task RefreshAsync()
    {
        if (Cfg == null) Reload();
        var (running, state) = await Task.Run(() =>
        {
            bool r = false; string s = "not_found";
            try { r = Emu.Running(); } catch { }
            try { s = Adb.State(); } catch { }
            return (r, s);
        });
        EngineRunning = running;
        AdbState = state;
        Updated?.Invoke();
    }

    public void Notify() => Updated?.Invoke();

    /// <summary>启动实例；开机完成后校正 captive portal 探测端点，任何一步失败都不阻断启动。</summary>
    public async Task StartEngineAsync(bool headless, bool wipe = false)
    {
        await Task.Run(() => Emu.Start(headless, wipe));
        try
        {
            if (Adb.WaitBoot(120))
                Adb.FixCaptivePortal();
        }
        catch { }
    }

    public static void OpenInExplorer(string path)
    {
        try
        {
            if (System.IO.Directory.Exists(path))
                Process.Start(new ProcessStartInfo("explorer.exe", $"\"{path}\"") { UseShellExecute = true });
        }
        catch { }
    }
}
