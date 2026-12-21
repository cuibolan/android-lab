using System.IO;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using LabWinUI.Services;

namespace LabWinUI.Pages;

public sealed partial class HomePage : Page
{
    private readonly AppState _state = AppState.Current;

    public HomePage()
    {
        InitializeComponent();
        Loaded += OnLoaded;
        Unloaded += OnUnloaded;
    }

    private void OnLoaded(object sender, RoutedEventArgs e)
    {
        _state.Updated += OnStateUpdated;
        Render();
        _ = LoadDeviceAsync();
    }

    private void OnUnloaded(object sender, RoutedEventArgs e) => _state.Updated -= OnStateUpdated;

    private void OnStateUpdated() =>
        DispatcherQueue.TryEnqueue(() => { Render(); _ = LoadDeviceAsync(); });

    private void Render()
    {
        bool ok = _state.Ready;
        var res = Application.Current.Resources;
        Banner.Background = (Brush)res[ok ? "AppSuccessSoftBrush" : "AppDangerSoftBrush"];
        Banner.BorderBrush = (Brush)res[ok ? "AppSuccessBrush" : "AppDangerBrush"];
        BannerIconWrap.Background = (Brush)res[ok ? "AppSuccessBrush" : "AppDangerBrush"];
        BannerIconText.Text = ok ? "\u2713" : "!";
        BannerTitle.Foreground = (Brush)res[ok ? "AppSuccessBrush" : "AppDangerBrush"];
        BannerTitle.Text = ok ? "引擎已连接" : "无法连接至 Android 引擎！";
        BannerDesc.Text = ok
            ? $"当前设备 {_state.Cfg.AdbSerial} · {_state.Cfg.Avd}，可以开始折腾了。"
            : "请确保引擎已启动，并且 adb 已连接。点右侧「重试」，或顶部「连接引擎」。";
        RetryButton.Visibility = ok ? Visibility.Collapsed : Visibility.Visible;

        if (!ok)
        {
            VersionValue.Text = "—";
            AbiValue.Text = "—";
            MemValue.Text = "—";
        }
    }

    private async Task LoadDeviceAsync()
    {
        if (!_state.Ready) return;
        var (release, abi, mem) = await Task.Run(() =>
        {
            string rel = "", ab = "", mm = "";
            try { rel = _state.Adb.Prop("ro.build.version.release"); } catch { }
            try { ab = _state.Adb.Prop("ro.product.cpu.abilist"); } catch { }
            try
            {
                var info = _state.Adb.Shell("cat /proc/meminfo", 15);
                var line = info.Split('\n').FirstOrDefault(l => l.StartsWith("MemTotal:"));
                if (line != null)
                {
                    var parts = line.Split(' ', StringSplitOptions.RemoveEmptyEntries);
                    if (parts.Length >= 2 && long.TryParse(parts[1], out var kb))
                        mm = $"{kb / 1024.0 / 1024.0:0.0} GB";
                }
            }
            catch { }
            return (rel, ab, mm);
        });

        DispatcherQueue.TryEnqueue(() =>
        {
            VersionValue.Text = string.IsNullOrEmpty(release) ? "—" : $"Android {release}";
            if (string.IsNullOrEmpty(abi)) AbiValue.Text = "—";
            else AbiValue.Text = abi.Replace(",", " · ");
            AbiValue.FontSize = abi.Length > 18 ? 12 : 15;
            MemValue.Text = string.IsNullOrEmpty(mem) ? "—" : mem;
        });
    }

    // ---- 交互 ----

    private async void OnRetry(object sender, RoutedEventArgs e)
    {
        await Task.Run(() => { try { _state.Adb.Connect(); } catch { } });
        await _state.RefreshAsync();
    }

    private async void OnQuickStart(object sender, RoutedEventArgs e)
    {
        if (_state.EngineRunning) return;
        App.MainWindow?.SetStatus("正在启动引擎…");
        try { await Task.Run(() => _state.Emu.Start(headless: false)); }
        catch (Exception ex) { App.MainWindow?.SetStatus("启动失败：" + ex.Message); }
        await _state.RefreshAsync();
    }

    private void OnQuickImages(object sender, RoutedEventArgs e) => App.MainWindow?.GoTo("images");
    private void OnQuickDiag(object sender, RoutedEventArgs e) => App.MainWindow?.GoTo("diag");
    private void OnGoApps(object sender, RoutedEventArgs e) => App.MainWindow?.GoTo("apps");
    private void OnGoFiles(object sender, RoutedEventArgs e) => App.MainWindow?.GoTo("files");
    private void OnGoTerminal(object sender, RoutedEventArgs e) => App.MainWindow?.GoTo("terminal");
    private void OnGoShot(object sender, RoutedEventArgs e) => App.MainWindow?.GoTo("shot");
}
