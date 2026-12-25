using System.IO;
using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media.Imaging;
using Microsoft.UI.Xaml.Navigation;
using LabWinUI.Services;

namespace LabWinUI;

public sealed partial class MainWindow : Window
{
    private readonly AppState _state = AppState.Current;
    private DispatcherQueueTimer? _timer;
    private bool _connecting;

    public MainWindow()
    {
        InitializeComponent();

        AppWindow.Resize(new Windows.Graphics.SizeInt32(1360, 860));

        _state.Reload();
        _state.Updated += OnStateUpdated;

        PaneVersion.Text = "v1.1.2";
        _ = LoadLogoAsync();

        // 调试用：LABWINUI_PAGE=apps/files/... 可直接打开指定页
        var startTag = Environment.GetEnvironmentVariable("LABWINUI_PAGE") ?? "home";
        GoTo(startTag);
        _ = InitAsync();
    }

    private async Task InitAsync()
    {
        await _state.RefreshAsync();
        _timer = DispatcherQueue.CreateTimer();
        _timer.Interval = TimeSpan.FromSeconds(3);
        _timer.Tick += (_, _) => _ = _state.RefreshAsync();
        _timer.Start();
    }

    // ---- 导航 ----

    private void OnNavSelectionChanged(NavigationView sender, NavigationViewSelectionChangedEventArgs args)
    {
        if (args.SelectedItem is NavigationViewItem item && item.Tag is string tag)
            NavigateTo(tag);
    }

    private void NavigateTo(string tag)
    {
        var type = tag switch
        {
            "home" => typeof(Pages.HomePage),
            "device" => typeof(Pages.DevicePage),
            "apps" => typeof(Pages.AppsPage),
            "files" => typeof(Pages.FilesPage),
            "terminal" => typeof(Pages.TerminalPage),
            "shot" => typeof(Pages.ShotPage),
            "images" => typeof(Pages.ImagesPage),
            "root" => typeof(Pages.RootPage),
            "diag" => typeof(Pages.DiagPage),
            "about" => typeof(Pages.AboutPage),
            _ => typeof(Pages.HomePage),
        };
        if (ContentFrame.CurrentSourcePageType == type) return;
        ContentFrame.Navigate(type);
    }

    private void OnFrameNavigated(object sender, NavigationEventArgs e)
    {
        // 页面标题由各页面自己渲染（对齐参考界面的层级），顶栏只放全局动作。
    }

    /// <summary>供页面内卡片点击跳转。</summary>
    public void GoTo(string tag)
    {
        foreach (var obj in Nav.MenuItems)
        {
            if (obj is NavigationViewItem it && it.Tag is string t && t == tag)
            {
                Nav.SelectedItem = it;
                break;
            }
        }
        NavigateTo(tag);
    }

    /// <summary>供页面把提示写到状态栏。</summary>
    public void SetStatus(string text)
    {
        StatusText.Text = text;
    }

    // ---- 连接引擎 ----

    private async void OnConnectEngine(object sender, RoutedEventArgs e)
    {
        if (_connecting) return;
        _connecting = true;
        ConnectButton.IsEnabled = false;
        try
        {
            if (_state.Ready)
            {
                _state.Adb.Disconnect();
                await _state.RefreshAsync();
                return;
            }

            // 引擎没起来就先拉起来（带窗口，方便看开机）
            if (!_state.EngineRunning && _state.Emu.EmulatorAvailable)
            {
                StatusText.Text = "正在启动引擎…";
                StatusDot.Fill = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources["AppWarnBrush"];
                await Task.Run(() => _state.Emu.Start(headless: false));
            }

            StatusText.Text = "正在连接 adb…";
            for (int i = 0; i < 40 && !_state.Ready; i++)
            {
                await Task.Run(() => { try { _state.Adb.Connect(); } catch { } });
                await _state.RefreshAsync();
                if (_state.Ready) break;
                await Task.Delay(1500);
            }
        }
        catch (Exception ex)
        {
            StatusText.Text = "连接失败：" + ex.Message;
        }
        finally
        {
            _connecting = false;
            ConnectButton.IsEnabled = true;
            await _state.RefreshAsync();
        }
    }

    private async void OnRefreshClick(object sender, RoutedEventArgs e) => await _state.RefreshAsync();

    // ---- 状态栏 ----

    private void OnStateUpdated()
    {
        DispatcherQueue.TryEnqueue(() =>
        {
            bool ok = _state.Ready;
            StatusDot.Fill = (Microsoft.UI.Xaml.Media.Brush)Application.Current.Resources[
                ok ? "AppSuccessBrush" : (_state.EngineRunning ? "AppWarnBrush" : "AppDangerBrush")];

            StatusText.Text = ok
                ? $"已连接 · {_state.Cfg.AdbSerial}"
                : (_state.EngineRunning
                    ? "引擎已启动但 adb 未连上，点「连接引擎」重试"
                    : "引擎未连接，先点顶部「连接引擎」");

            StatusRight.Text = $"{_state.Cfg.Avd} · console {_state.Cfg.ConsolePort} · adb {_state.Cfg.AdbPort}";
            ConnectText.Text = ok ? "断开" : "连接引擎";
        });
    }

    private async Task LoadLogoAsync()
    {
        try
        {
            var ico = Path.Combine(AppContext.BaseDirectory, "app.ico");
            if (!File.Exists(ico)) return;
            using var fs = File.OpenRead(ico);
            var bmp = new BitmapImage();
            await bmp.SetSourceAsync(fs.AsRandomAccessStream());
            PaneLogo.Source = bmp;
        }
        catch { }
    }
}
