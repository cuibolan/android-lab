using System.IO;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using LabWinUI.Services;

namespace LabWinUI.Pages;

public sealed partial class DiagPage : Page
{
    private readonly AppState _state = AppState.Current;
    private readonly CliRunner _runner;
    private bool _busy;

    public DiagPage()
    {
        InitializeComponent();
        _runner = new CliRunner(_state.Cfg.ProjectRoot);
        Loaded += (_, _) => _ = CheckAsync();
    }

    private async void OnFetchSdk(object sender, RoutedEventArgs e)
    {
        if (_busy) return;
        _busy = true;
        FetchSdkButton.IsEnabled = false;
        OutputCard.Visibility = Visibility.Visible;
        ClearOutput();
        AppendOutput("$ emu fetch-sdk");
        App.MainWindow?.SetStatus("开始下载 SDK 组件（emulator / platform-tools）…");
        try
        {
            var progress = new Progress<string>(AppendOutput);
            var result = await _runner.RunAsync(new[] { "emu", "fetch-sdk" }, progress, timeout: 1800);
            if (result.Code == 0) App.MainWindow?.SetStatus("SDK 组件已就绪");
            else App.MainWindow?.SetStatus($"SDK 组件下载失败（rc={result.Code}）");
        }
        catch (Exception ex)
        {
            AppendOutput("[异常] " + ex.Message);
            App.MainWindow?.SetStatus("SDK 下载失败：" + ex.Message);
        }
        finally
        {
            _busy = false;
            FetchSdkButton.IsEnabled = true;
            await CheckAsync();
        }
    }

    private async void OnRecheck(object sender, RoutedEventArgs e) => await CheckAsync();

    private async void OnRestartAdb(object sender, RoutedEventArgs e)
    {
        await Task.Run(() =>
        {
            try { _state.Adb.Run(new[] { "kill-server" }, 15); } catch { }
            try { _state.Adb.Run(new[] { "start-server" }, 20); } catch { }
            try { _state.Adb.Connect(); } catch { }
        });
        await _state.RefreshAsync();
        await CheckAsync();
    }

    private async Task CheckAsync()
    {
        var cfg = _state.Cfg;
        var items = new List<(bool Ok, string Title, string Desc)>();

        await _state.RefreshAsync();
        await Task.Run(() =>
        {
        try
        {
            // 1 emulator.exe
            bool emu = File.Exists(cfg.EmulatorExe);
            items.Add((emu, "检查 emulator.exe",
                emu ? $"已找到 {cfg.EmulatorExe}" : $"未找到 {cfg.EmulatorExe}，检查 lab.json 的 sdk_root"));

            // 2 adb.exe
            bool adb = File.Exists(cfg.AdbExe);
            items.Add((adb, "检查 adb.exe",
                adb ? $"已找到 {cfg.AdbExe}" : $"未找到 {cfg.AdbExe}，检查 lab.json 的 adb.exe"));

            // 3 AVD 配置
            bool avd = File.Exists(cfg.AvdConfigIni);
            items.Add((avd, "检查 AVD 配置",
                avd ? $"{cfg.Avd} · {cfg.AvdConfigIni}" : $"缺少 {cfg.AvdConfigIni}，先用 sdkmanager/avdmanager 建 lab1"));

            // 4 镜像目录 + sysdir 同步
            bool img = Directory.Exists(cfg.SysDir);
            string sysIni = "";
            try
            {
                if (avd)
                {
                    foreach (var line in File.ReadAllLines(cfg.AvdConfigIni))
                        if (line.TrimStart().StartsWith("image.sysdir.1"))
                            sysIni = line.Contains('=') ? line.Split('=', 2)[1].Trim() : "";
                }
            }
            catch { }
            bool synced = img && sysIni.Replace('\\', '/').TrimEnd('/')
                .Equals(cfg.SysDir.Replace('\\', '/').TrimEnd('/'), StringComparison.OrdinalIgnoreCase);
            items.Add((synced, "检查镜像路径",
                !img ? $"镜像目录不存在：{cfg.SysDir}"
                     : synced ? $"config.ini 指向 {sysIni}"
                              : $"config.ini 仍指向 {sysIni}，与 lab.json 不一致（下次启动会自动同步）"));

            // 5 镜像是否带 ARM 转译（读 build.prop，不用起机）
            string bridge = "";
            try
            {
                var bp = Path.Combine(cfg.SysDir, "build.prop");
                if (File.Exists(bp))
                {
                    foreach (var line in File.ReadAllLines(bp))
                    {
                        var t = line.Trim();
                        if (t.StartsWith("ro.dalvik.vm.native.bridge="))
                            bridge = t.Split('=', 2)[1].Trim();
                    }
                }
            }
            catch { }
            bool hasBridge = bridge.Length > 0 && bridge != "0";
            var bridgeDesc = string.IsNullOrEmpty(bridge) ? "空" : bridge;
            items.Add((hasBridge, "检查 ARM 转译层",
                !img ? "镜像目录不可读，无法判断"
                      : hasBridge ? $"镜像内置 {bridge}，可安装 ARM-only 应用"
                                  : $"镜像未内置转译（bridge={bridgeDesc}），只能跑 x86_64 应用"));

            // 6 引擎进程（实时探测，不读缓存）
            bool running;
            try { running = _state.Emu.Running(); } catch { running = false; }
            items.Add((running, "检查引擎是否在运行",
                running ? "qemu-system-x86_64 进程存在" : "引擎未启动，点主窗口顶部「连接引擎」"));

            // 7 adb 连接（实时探测，不读缓存）
            string adbState;
            try { adbState = _state.Adb.State(); } catch { adbState = "not_found"; }
            bool conn = adbState == "device";
            items.Add((conn, "检查 adb 是否连接",
                conn ? $"已连接 {cfg.AdbSerial}"
                     : $"当前状态 {adbState}，确保引擎启动且开发者模式已开"));

            // 8 在线时的转译实测
            if (conn)
            {
                string abi = "";
                try { abi = _state.Adb.Prop("ro.product.cpu.abilist"); } catch { }
                bool armOnline = abi.Contains("arm");
                items.Add((armOnline, "检查在线设备 ABI",
                    string.IsNullOrEmpty(abi) ? "读不到 ro.product.cpu.abilist"
                        : $"{abi}（{(armOnline ? "含 arm64，转译已生效" : "不含 arm，装不了 ARM-only 应用")}）"));
            }
        }
        catch (Exception ex)
        {
            items.Add((false, "诊断采集异常", ex.Message));
        }
        });

        DispatcherQueue.TryEnqueue(() =>
        {
            Cards.Children.Clear();
            foreach (var it in items) Cards.Children.Add(MakeCard(it.Ok, it.Title, it.Desc));
        });
    }

    private Border MakeCard(bool ok, string title, string desc)
    {
        var res = Application.Current.Resources;
        var accent = (Brush)res[ok ? "AppSuccessBrush" : "AppDangerBrush"];
        var soft = (Brush)res[ok ? "AppSuccessSoftBrush" : "AppDangerSoftBrush"];

        var icon = new TextBlock
        {
            Text = ok ? "\u2713" : "\u2715",
            FontSize = 14,
            FontWeight = Microsoft.UI.Text.FontWeights.Bold,
            Foreground = accent,
            VerticalAlignment = VerticalAlignment.Top,
            Width = 16,
            TextAlignment = TextAlignment.Center,
            Margin = new Thickness(0, 1, 0, 0),
        };

        var titleBlock = new TextBlock
        {
            Text = title,
            FontSize = 13.5,
            FontWeight = Microsoft.UI.Text.FontWeights.SemiBold,
            Foreground = accent,
        };

        var descBlock = new TextBlock
        {
            Text = desc,
            FontSize = 12.5,
            TextWrapping = TextWrapping.Wrap,
            Foreground = (Brush)res["AppSecondaryTextBrush"],
            Margin = new Thickness(0, 3, 0, 0),
            IsTextSelectionEnabled = true,
        };

        var stack = new StackPanel { Spacing = 1 };
        stack.Children.Add(titleBlock);
        stack.Children.Add(descBlock);

        var grid = new Grid { ColumnSpacing = 12 };
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
        grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
        Grid.SetColumn(icon, 0);
        Grid.SetColumn(stack, 1);
        grid.Children.Add(icon);
        grid.Children.Add(stack);

        return new Border
        {
            Background = soft,
            BorderBrush = accent,
            BorderThickness = new Thickness(1),
            CornerRadius = new CornerRadius(6),
            Padding = new Thickness(16, 12, 16, 12),
            Opacity = 0.95,
            Child = grid,
        };
    }

    private void ClearOutput() => OutputBox.Text = "";

    private void AppendOutput(string line)
    {
        if (OutputBox.Text.Length > 0) OutputBox.Text += Environment.NewLine;
        OutputBox.Text += line;
        OutputScroll.ChangeView(null, OutputScroll.ScrollableHeight, null);
    }
}
