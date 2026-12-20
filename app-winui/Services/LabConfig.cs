using System.IO;
using System.Text.Json;

namespace LabWinUI.Services;

/// <summary>
/// 读取 android-lab/config/lab.json 的 emulator 段。解包运行时从 BaseDirectory 向上
/// 定位项目根；找不到再用绝对路径兜底。
/// </summary>
public sealed class LabConfig
{
    public string ProjectRoot { get; }
    public string SdkRoot { get; set; } = "";
    public string Avd { get; set; } = "lab1";
    public int ConsolePort { get; set; } = 5560;
    public int AdbPort { get; set; } = 5561;
    public string SysDir { get; set; } = "";
    public int MemoryMb { get; set; } = 2048;
    public int Cpus { get; set; } = 2;
    public string Gpu { get; set; } = "swangle";
    public string AdbExe { get; set; } = "";
    public string Host { get; } = "127.0.0.1";
    public string AdbSerial => $"{Host}:{AdbPort}";

    private LabConfig(string projectRoot) => ProjectRoot = projectRoot;

    public static LabConfig Load()
    {
        var root = LocateProjectRoot();
        var cfg = new LabConfig(root)
        {
            SdkRoot = Path.Combine(root, "sdk"),
        };

        var jsonPath = Path.Combine(root, "config", "lab.json");
        try
        {
            if (File.Exists(jsonPath))
            {
                using var doc = JsonDocument.Parse(File.ReadAllText(jsonPath));
                var el = doc.RootElement;

                string? sysAdb = null;
                if (el.TryGetProperty("adb", out var adbNode) &&
                    adbNode.TryGetProperty("exe", out var a) && a.ValueKind == JsonValueKind.String)
                    sysAdb = a.GetString();

                if (el.TryGetProperty("emulator", out var em))
                {
                    cfg.SdkRoot = GetStr(em, "sdk_root", cfg.SdkRoot);
                    cfg.Avd = GetStr(em, "avd", cfg.Avd);
                    cfg.ConsolePort = GetInt(em, "console_port", cfg.ConsolePort);
                    cfg.AdbPort = GetInt(em, "adb_port", cfg.AdbPort);
                    cfg.SysDir = GetStr(em, "sysdir", cfg.SysDir);
                    cfg.MemoryMb = GetInt(em, "memory_mb", cfg.MemoryMb);
                    cfg.Cpus = GetInt(em, "cpus", cfg.Cpus);
                    cfg.Gpu = GetStr(em, "gpu", cfg.Gpu);
                }

                // 优先 SDK 自带 platform-tools/adb.exe，回退 lab.json 配置的系统 adb。
                var sdkAdb = Path.Combine(cfg.SdkRoot, "platform-tools", "adb.exe");
                cfg.AdbExe = File.Exists(sdkAdb) ? sdkAdb : (sysAdb ?? "");
            }
        }
        catch
        {
            // 配置损坏时用默认值
        }

        return cfg;
    }

    private static string LocateProjectRoot()
    {
        var dir = new DirectoryInfo(AppContext.BaseDirectory);
        while (dir != null)
        {
            if (File.Exists(Path.Combine(dir.FullName, "config", "lab.json")))
                return dir.FullName;
            dir = dir.Parent;
        }
        return @"D:\WSA\Project1\android-lab";
    }

    private static string GetStr(JsonElement el, string name, string def) =>
        el.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String
            ? v.GetString() ?? def : def;

    private static int GetInt(JsonElement el, string name, int def) =>
        el.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out var n)
            ? n : def;
}
