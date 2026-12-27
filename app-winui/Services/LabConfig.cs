using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace LabWinUI.Services;

/// <summary>lab.json 里登记的一套系统镜像。</summary>
public sealed class ImageEntry
{
    public string Key { get; set; } = "";
    public int Api { get; set; }
    public string Tag { get; set; } = "";
    public string SysDir { get; set; } = "";
    public bool ArmTranslation { get; set; }
    public string Note { get; set; } = "";
    public bool Exists => Directory.Exists(SysDir);
    public string Label => $"{Key.ToUpperInvariant()} · API{Api}";
}

/// <summary>
/// 读取 android-lab/config/lab.json。解包运行时从 BaseDirectory 向上定位项目根；
/// 找不到再用绝对路径兜底。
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
    /// <summary>Vulkan guest HAL：on=启用，off=关闭（默认 off）。</summary>
    public string Vulkan { get; set; } = "off";
    public string AdbExe { get; set; } = "";
    public string Host { get; } = "127.0.0.1";
    public string AdbSerial => $"{Host}:{AdbPort}";

    /// <summary>主机侧共享目录（adb 双向同步，非实时挂载）。</summary>
    public string SharedDir { get; private set; } = "";
    /// <summary>设备侧共享目录。</summary>
    public string SharedRemote => "/sdcard/shared";

    public List<ImageEntry> Images { get; } = new();

    /// <summary>lab.json root 段：默认变体（空=finasu）与锁定版本（空=最新 stable）。</summary>
    public string RootVariant { get; private set; } = "";
    public string RootVersion { get; private set; } = "";

    public string AdbSerialForConsole => $"emulator-{ConsolePort}";
    public string AvdDir => Path.Combine(SdkRoot, "avd", $"{Avd}.avd");
    public string AvdConfigIni => Path.Combine(AvdDir, "config.ini");
    public string SnapshotsDir => Path.Combine(AvdDir, "snapshots");
    public string EmulatorExe => Path.Combine(SdkRoot, "emulator", "emulator.exe");
    public string ConfigPath => Path.Combine(ProjectRoot, "config", "lab.json");

    private LabConfig(string projectRoot) => ProjectRoot = projectRoot;

    public static LabConfig Load()
    {
        var root = LocateProjectRoot();
        var cfg = new LabConfig(root) { SdkRoot = Path.Combine(root, "sdk") };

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
                    cfg.Vulkan = GetStr(em, "vulkan", cfg.Vulkan);
                    cfg.SharedDir = GetStr(em, "shared_dir", Path.Combine(root, "shared"));
                }

                if (el.TryGetProperty("images", out var imgs) && imgs.ValueKind == JsonValueKind.Object)
                {
                    foreach (var prop in imgs.EnumerateObject())
                    {
                        var v = prop.Value;
                        cfg.Images.Add(new ImageEntry
                        {
                            Key = prop.Name,
                            Api = GetInt(v, "api", 0),
                            Tag = GetStr(v, "tag", ""),
                            SysDir = GetStr(v, "sysdir", ""),
                            ArmTranslation = v.TryGetProperty("arm_translation", out var at) &&
                                             at.ValueKind == JsonValueKind.True,
                            Note = GetStr(v, "note", ""),
                        });
                    }
                    cfg.Images.Sort((x, y) => y.Api.CompareTo(x.Api));
                }

                if (el.TryGetProperty("root", out var rootEl) && rootEl.ValueKind == JsonValueKind.Object)
                {
                    cfg.RootVariant = GetStr(rootEl, "variant", "");
                    cfg.RootVersion = GetStr(rootEl, "version", "");
                }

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

    /// <summary>把 emulator.sysdir 写回 lab.json（切换镜像）。</summary>
    public bool SaveSysDir(string newSysDir)
    {
        try
        {
            if (!File.Exists(ConfigPath)) return false;
            var node = JsonNode.Parse(File.ReadAllText(ConfigPath));
            if (node is not JsonObject root) return false;
            if (root["emulator"] is not JsonObject em) return false;
            em["sysdir"] = newSysDir;
            File.WriteAllText(ConfigPath,
                root.ToJsonString(new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
            SysDir = newSysDir;
            return true;
        }
        catch { return false; }
    }

    /// <summary>把内存 / 图形档位 / Vulkan 写回 lab.json（运行参数，需重启实例生效）。</summary>
    public bool SaveRuntimeSettings(int memoryMb, string gpu, string vulkan)
    {
        try
        {
            if (!File.Exists(ConfigPath)) return false;
            var node = JsonNode.Parse(File.ReadAllText(ConfigPath));
            if (node is not JsonObject root) return false;
            if (root["emulator"] is not JsonObject em) return false;
            em["memory_mb"] = memoryMb;
            em["gpu"] = gpu;
            em["vulkan"] = vulkan;
            File.WriteAllText(ConfigPath,
                root.ToJsonString(new JsonSerializerOptions { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping }));
            MemoryMb = memoryMb;
            Gpu = gpu;
            Vulkan = vulkan;
            return true;
        }
        catch { return false; }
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
        // 安装版没有仓库目录：落到用户可写数据目录，避免写死开发机绝对路径。
        var data = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "AndroidLab");
        Directory.CreateDirectory(data);
        return data;
    }

    private static string GetStr(JsonElement el, string name, string def) =>
        el.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.String
            ? v.GetString() ?? def : def;

    private static int GetInt(JsonElement el, string name, int def) =>
        el.TryGetProperty(name, out var v) && v.ValueKind == JsonValueKind.Number && v.TryGetInt32(out var n)
            ? n : def;
}
