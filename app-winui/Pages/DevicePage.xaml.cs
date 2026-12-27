using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using LabWinUI.Services;

namespace LabWinUI.Pages;

public sealed partial class DevicePage : Page
{
    private readonly AppState _state = AppState.Current;

    public DevicePage()
    {
        InitializeComponent();
        Loaded += (_, _) => { _ = RefreshAsync(); };
        Unloaded += (_, _) => { };
    }

    private async void OnRefresh(object sender, RoutedEventArgs e) => await RefreshAsync();

    private static void SelectByTag(ComboBox box, string tag)
    {
        foreach (var item in box.Items)
        {
            if (item is ComboBoxItem it &&
                string.Equals(it.Tag as string, tag, StringComparison.Ordinal))
            {
                box.SelectedItem = it;
                return;
            }
        }
        box.SelectedIndex = 0;
    }

    private static string? TagOf(ComboBox box) =>
        (box.SelectedItem as ComboBoxItem)?.Tag as string;

    private void OnSaveRuntime(object sender, RoutedEventArgs e)
    {
        var cfg = _state.Cfg;
        var memTag = TagOf(MemoryBox);
        int mem = int.TryParse(memTag, out var m) ? m : cfg.MemoryMb;
        var gpu = TagOf(GpuBox) ?? cfg.Gpu;
        var vulkan = TagOf(VulkanBox) ?? cfg.Vulkan;
        bool ok = cfg.SaveRuntimeSettings(mem, gpu, vulkan);
        RuntimeHint.Text = ok ? "已写入 lab.json，重启实例后生效" : "写入失败（配置文件不可写）";
        App.MainWindow?.SetStatus(ok ? "运行参数已保存，重启实例后生效" : "运行参数保存失败");
    }

    private async Task RefreshAsync()
    {
        var cfg = _state.Cfg;
        await _state.RefreshAsync();

        SelectByTag(MemoryBox, cfg.MemoryMb.ToString());
        SelectByTag(GpuBox, cfg.Gpu);
        SelectByTag(VulkanBox, cfg.Vulkan);

        var rows = new List<(string, string)>
        {
            ("AVD", cfg.Avd),
            ("引擎进程", _state.EngineRunning ? "运行中" : "未运行"),
            ("adb 状态", _state.AdbState),
            ("adb serial", cfg.AdbSerial),
            ("console 端口", cfg.ConsolePort.ToString()),
            ("adb 端口", cfg.AdbPort.ToString()),
            ("当前镜像", cfg.SysDir),
            ("内存 / CPU", $"{cfg.MemoryMb} MB / {cfg.Cpus} 核"),
            ("GPU 模式", cfg.Gpu),
            ("emulator.exe", cfg.EmulatorExe),
            ("AVD 配置", cfg.AvdConfigIni),
        };

        string ver = "", release = "", abi = "", boot = "", root = "";
        await Task.Run(() =>
        {
            try { ver = _state.Emu.Version(); } catch { }
            if (_state.Ready)
            {
                try { release = _state.Adb.Prop("ro.build.version.release"); } catch { }
                try { abi = _state.Adb.Prop("ro.product.cpu.abilist"); } catch { }
                try { boot = _state.Adb.Prop("sys.boot_completed"); } catch { }
                try { root = _state.Adb.Whoami(); } catch { }
            }
        });

        rows.Add(("emulator 版本", string.IsNullOrEmpty(ver) ? "—" : ver));
        if (_state.Ready)
        {
            rows.Add(("Android 版本", string.IsNullOrEmpty(release) ? "—" : release));
            rows.Add(("设备 ABI", string.IsNullOrEmpty(abi) ? "—" : abi));
            rows.Add(("boot_completed", string.IsNullOrEmpty(boot) ? "—" : boot));
            rows.Add(("shell 身份", string.IsNullOrEmpty(root) ? "—" : root));
        }

        PropRows.Items.Clear();
        var keyBrush = (Brush)Application.Current.Resources["AppSecondaryTextBrush"];
        var valBrush = (Brush)Application.Current.Resources["AppPrimaryTextBrush"];

        foreach (var (k, v) in rows)
        {
            var grid = new Grid { ColumnSpacing = 16, Padding = new Thickness(0, 5, 0, 5) };
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(150) });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

            var key = new TextBlock { Text = k, Foreground = keyBrush, FontSize = 12.5 };
            var val = new TextBlock
            {
                Text = string.IsNullOrEmpty(v) ? "—" : v,
                Foreground = valBrush,
                FontSize = 12.5,
                TextWrapping = TextWrapping.Wrap,
                IsTextSelectionEnabled = true,
            };
            Grid.SetColumn(key, 0);
            Grid.SetColumn(val, 1);
            grid.Children.Add(key);
            grid.Children.Add(val);
            PropRows.Items.Add(grid);
        }
    }

    private async void OnStartWindow(object sender, RoutedEventArgs e)
    {
        if (_state.EngineRunning) { App.MainWindow?.SetStatus("引擎已在运行"); return; }
        App.MainWindow?.SetStatus("正在启动引擎（带窗口）…");
        try { await _state.StartEngineAsync(headless: false); }
        catch (Exception ex) { App.MainWindow?.SetStatus("启动失败：" + ex.Message); }
        await RefreshAsync();
    }

    private async void OnStartHeadless(object sender, RoutedEventArgs e)
    {
        if (_state.EngineRunning) { App.MainWindow?.SetStatus("引擎已在运行"); return; }
        App.MainWindow?.SetStatus("正在启动引擎（无头）…");
        try { await _state.StartEngineAsync(headless: true); }
        catch (Exception ex) { App.MainWindow?.SetStatus("启动失败：" + ex.Message); }
        await RefreshAsync();
    }

    private async void OnWipe(object sender, RoutedEventArgs e)
    {
        var dlg = new ContentDialog
        {
            Title = "冷启动确认",
            Content = "将擦除设备用户数据并重新初始化，已装应用会全部丢失。继续？",
            PrimaryButtonText = "冷启动",
            CloseButtonText = "取消",
            DefaultButton = ContentDialogButton.Close,
            XamlRoot = XamlRoot,
        };
        if (await dlg.ShowAsync() != ContentDialogResult.Primary) return;

        if (_state.EngineRunning) await Task.Run(() => _state.Emu.Stop());
        try
        {
            await _state.StartEngineAsync(headless: false, wipe: true);
            App.MainWindow?.SetStatus("已发起冷启动，等待开机…");
        }
        catch (Exception ex)
        {
            App.MainWindow?.SetStatus("冷启动失败：" + ex.Message);
        }
        await RefreshAsync();
    }

    private async void OnStop(object sender, RoutedEventArgs e)
    {
        await Task.Run(() => _state.Emu.Stop());
        await RefreshAsync();
        App.MainWindow?.SetStatus("已停止引擎");
    }

    private async void OnClearSnapshots(object sender, RoutedEventArgs e)
    {
        bool ok = await Task.Run(() => _state.Emu.ClearSnapshots());
        App.MainWindow?.SetStatus(ok ? "已删除快照目录" : "没有可删除的快照");
        await RefreshAsync();
    }
}
