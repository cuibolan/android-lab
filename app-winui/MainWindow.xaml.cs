using System.IO;
using System.Runtime.InteropServices.WindowsRuntime;
using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.Storage.Streams;
using LabWinUI.Services;

namespace LabWinUI;

public sealed partial class MainWindow : Window
{
    private readonly LabConfig _cfg;
    private readonly EmulatorBackend _emu;
    private readonly AdbClient _adb;
    private DispatcherQueueTimer? _timer;

    public MainWindow()
    {
        InitializeComponent();

        _cfg = LabConfig.Load();
        _emu = new EmulatorBackend(_cfg);
        _adb = new AdbClient(_cfg.AdbExe, _cfg.Host, _cfg.AdbPort);

        AppWindow.Resize(new Windows.Graphics.SizeInt32(1000, 760));
        _ = LoadBrandIcon();
        _ = InitAsync();
    }

    private async Task InitAsync()
    {
        await RefreshAsync();
        _timer = DispatcherQueue.CreateTimer();
        _timer.Interval = TimeSpan.FromSeconds(5);
        _timer.Tick += (_, _) => _ = RefreshAsync();
        _timer.Start();
    }

    // ---- 状态采集 ----

    private async Task RefreshAsync()
    {
        var (running, state, info) = await Task.Run(() =>
        {
            bool r = _emu.Running();
            string s = _adb.State();
            Dictionary<string, string>? d = s == "device" ? _adb.DeviceInfo() : null;
            return (r, s, d);
        });

        StateText.Text = $"后端运行={running}  adb={state}  ({_cfg.Host}:{_cfg.AdbPort})";
        FillRows(info);
    }

    private void FillRows(Dictionary<string, string>? info)
    {
        PropRows.Items.Clear();
        if (info == null) return;

        var keyBrush = (Brush)Application.Current.Resources["AppSecondaryTextBrush"];
        var valBrush = (Brush)Application.Current.Resources["AppPrimaryTextBrush"];

        foreach (var kv in info)
        {
            var grid = new Grid { ColumnSpacing = 12, Padding = new Thickness(0, 4, 0, 4) };
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(220) });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });

            var key = new TextBlock { Text = kv.Key, Foreground = keyBrush };
            Grid.SetColumn(key, 0);
            var val = new TextBlock { Text = kv.Value, Foreground = valBrush };
            Grid.SetColumn(val, 1);

            grid.Children.Add(key);
            grid.Children.Add(val);
            PropRows.Items.Add(grid);
        }
    }

    // ---- 按钮动作 ----

    private async void OnStart(object sender, RoutedEventArgs e)
    {
        StartButton.IsEnabled = false;
        Append($"启动 {_cfg.Avd}（带窗口）…");
        try
        {
            int pid = await Task.Run(() => _emu.Start(headless: false));
            Append($"已拉起，pid={pid}");
        }
        catch (Exception ex)
        {
            Append($"[错误] {ex.Message}");
        }
        finally
        {
            StartButton.IsEnabled = true;
        }
        await RefreshAsync();
    }

    private async void OnStop(object sender, RoutedEventArgs e)
    {
        await Task.Run(() => _emu.Stop());
        Append("已停止");
        await RefreshAsync();
    }

    private async void OnConnect(object sender, RoutedEventArgs e)
    {
        var msg = await Task.Run(() => _adb.Connect());
        Append(msg);
        await RefreshAsync();
    }

    private async void OnShot(object sender, RoutedEventArgs e)
    {
        if (_adb.State() != "device")
        {
            Append("设备不在线，无法截图");
            return;
        }
        try
        {
            byte[] png = await Task.Run(() => _adb.Screenshot());
            if (png.Length == 0)
            {
                Append("截图结果为空");
                return;
            }
            await LoadImageAsync(png);
            var dir = Path.Combine(AppContext.BaseDirectory, "screenshots");
            Directory.CreateDirectory(dir);
            var path = Path.Combine(dir, $"shot_{DateTime.Now:yyyyMMdd_HHmmss}.png");
            await File.WriteAllBytesAsync(path, png);
            Append($"截图 -> {path}");
        }
        catch (Exception ex)
        {
            Append($"[截图错误] {ex.Message}");
        }
    }

    private async void OnRefresh(object sender, RoutedEventArgs e) => await RefreshAsync();

    // ---- shell ----

    private void OnCommandKeyDown(object sender, KeyRoutedEventArgs e)
    {
        if (e.Key == Windows.System.VirtualKey.Enter)
        {
            e.Handled = true;
            _ = RunShellAsync();
        }
    }

    private async void OnRunShell(object sender, RoutedEventArgs e) => await RunShellAsync();

    private async Task RunShellAsync()
    {
        var cmd = CommandBox.Text?.Trim() ?? "";
        if (string.IsNullOrEmpty(cmd)) return;
        Append($"$ {cmd}");
        try
        {
            var res = await Task.Run(() => _adb.Shell(cmd, 60));
            Append(res);
        }
        catch (Exception ex)
        {
            Append($"[错误] {ex.Message}");
        }
    }

    // ---- 辅助 ----

    private void Append(string text)
    {
        OutputBox.Text += text + "\n";
        OutputBox.SelectionStart = OutputBox.Text.Length;
    }

    private async Task LoadImageAsync(byte[] png)
    {
        var stream = new InMemoryRandomAccessStream();
        await stream.WriteAsync(png.AsBuffer());
        stream.Seek(0);
        var bmp = new BitmapImage();
        await bmp.SetSourceAsync(stream);
        ShotImage.Source = bmp;
    }

    private async Task LoadBrandIcon()
    {
        try
        {
            var ico = Path.Combine(AppContext.BaseDirectory, "app.ico");
            if (!File.Exists(ico)) return;
            using var fs = File.OpenRead(ico);
            var bmp = new BitmapImage();
            await bmp.SetSourceAsync(fs.AsRandomAccessStream());
            BrandIcon.Source = bmp;
        }
        catch { /* 图标失败不影响主流程 */ }
    }
}
