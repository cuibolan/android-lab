using System.IO;
using System.Text;
using System.Text.RegularExpressions;

namespace LabWinUI.Services;

/// <summary>
/// AVD 物化：把 config/avd/*.tmpl 渲染成 sdk/avd/&lt;name&gt;.ini 与 &lt;name&gt;.avd/config.ini。
/// 与 Python 侧 core/avd.py 行为一致：clone 之后第一次启动不需要手点 Device Manager，
/// 也不必为先有 AVD 才能起床而犯难（hardware-qemu.ini 由 emulator 自己生成，
/// userdata.img 是运行期数据，不入库）。
/// </summary>
public static class AvdProvisioner
{
    private static readonly Regex ApiRe = new(@"sysimg-(\d+)-r", RegexOptions.IgnoreCase);

    public static string IniPath(LabConfig cfg) =>
        Path.Combine(cfg.SdkRoot, "avd", $"{cfg.Avd}.ini");

    public static bool Exists(LabConfig cfg) =>
        File.Exists(IniPath(cfg)) && File.Exists(cfg.AvdConfigIni);

    /// <summary>缺失时按模板创建。已存在则不动（保留用户手改），返回是否新建。</summary>
    public static (bool Created, string Note) Ensure(LabConfig cfg)
    {
        if (Exists(cfg)) return (false, $"AVD {cfg.Avd} 已存在");

        var tmplDir = Path.Combine(cfg.ProjectRoot, "config", "avd");
        var tIni = Path.Combine(tmplDir, "avd.ini.tmpl");
        var tCfg = Path.Combine(tmplDir, "config.ini.tmpl");
        if (!File.Exists(tIni) || !File.Exists(tCfg))
            return (false, "缺少 AVD 模板：" + tmplDir);

        var sysdir = (cfg.SysDir ?? "").Trim();
        var entry = cfg.Images.FirstOrDefault(i =>
            Norm(i.SysDir).Equals(Norm(sysdir), StringComparison.OrdinalIgnoreCase));
        if (sysdir.Length == 0)
        {
            entry = cfg.Images.FirstOrDefault(i => i.Exists) ?? cfg.Images.FirstOrDefault();
            sysdir = entry?.SysDir ?? "";
        }

        int api = entry?.Api ?? 0;
        if (api <= 0)
        {
            var m = ApiRe.Match(Norm(sysdir));
            api = m.Success ? int.Parse(m.Groups[1].Value) : 34;
        }

        var tag = string.IsNullOrEmpty(entry?.Tag) ? "google_apis_playstore" : entry!.Tag;
        bool play = tag.Contains("playstore", StringComparison.OrdinalIgnoreCase);

        string Render(string s) => s
            .Replace("{AVD_NAME}", cfg.Avd)
            .Replace("{AVD_HOME}", Norm(Path.Combine(cfg.SdkRoot, "avd")))
            .Replace("{SYSDIR}", Norm(sysdir))
            .Replace("{API}", api.ToString())
            .Replace("{CPUS}", cfg.Cpus.ToString())
            .Replace("{MEM}", cfg.MemoryMb.ToString())
            .Replace("{GPU}", cfg.Gpu)
            .Replace("{TAG}", tag)
            .Replace("{TAG_DISPLAY}", play ? "Google Play" : "Google APIs")
            .Replace("{PLAY}", play ? "yes" : "no");

        try
        {
            Directory.CreateDirectory(Path.Combine(cfg.SdkRoot, "avd"));
            Directory.CreateDirectory(cfg.AvdDir);
            var utf8 = new UTF8Encoding(false);
            File.WriteAllText(cfg.AvdConfigIni, Render(File.ReadAllText(tCfg, Encoding.UTF8)), utf8);
            File.WriteAllText(IniPath(cfg), Render(File.ReadAllText(tIni, Encoding.UTF8)), utf8);
            return (true, $"已按模板创建 AVD {cfg.Avd}（API{api}）");
        }
        catch (Exception ex)
        {
            return (false, "创建 AVD 失败：" + ex.Message);
        }
    }

    private static string Norm(string p) => (p ?? "").Replace('\\', '/').TrimEnd('/');
}
