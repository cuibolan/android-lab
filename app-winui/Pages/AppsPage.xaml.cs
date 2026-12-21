using System.IO;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using LabWinUI.Services;

namespace LabWinUI.Pages;

/// <summary>应用表格的一行。</summary>
public sealed class PackageRow
{
    public string Name { get; set; } = "";
    public string Version { get; set; } = "";
    public string Kind { get; set; } = "";
    public string Status { get; set; } = "";
    public Brush? RowBackground { get; set; }
}

public sealed partial class AppsPage : Page
{
    private readonly AppState _state = AppState.Current;
    private List<PackageRow> _all = new();

    public AppsPage()
    {
        InitializeComponent();
        Loaded += (_, _) => _ = RefreshAsync();
    }

    private string KindKey => KindBox.SelectedIndex switch { 1 => "system", 2 => "all", _ => "third" };

    private async Task RefreshAsync()
    {
        if (!_state.Ready)
        {
            AppList.ItemsSource = null;
            App.MainWindow?.SetStatus("设备未连接，先在顶部「连接引擎」");
            return;
        }

        string kind = KindKey;
        App.MainWindow?.SetStatus("正在读取应用列表…");

        var rows = await Task.Run(() =>
        {
            var result = new List<PackageRow>();
            try
            {
                var arg = kind switch { "third" => "-3", "system" => "-s", _ => "" };
                var raw = _state.Adb.Shell($"pm list packages {arg} --show-versioncode", 90);

                var thirdParty = new HashSet<string>(StringComparer.Ordinal);
                if (kind == "all")
                {
                    var onlyThird = _state.Adb.Shell("pm list packages -3", 60);
                    foreach (var l in onlyThird.Split('\n'))
                        if (l.Trim().StartsWith("package:"))
                            thirdParty.Add(l.Trim().Substring(8).Trim());
                }

                var disabled = new HashSet<string>(StringComparer.Ordinal);
                try
                {
                    var dis = _state.Adb.Shell("pm list packages -d", 40);
                    foreach (var l in dis.Split('\n'))
                        if (l.Trim().StartsWith("package:"))
                            disabled.Add(l.Trim().Substring(8).Trim());
                }
                catch { }

                foreach (var line in raw.Split('\n'))
                {
                    var t = line.Trim();
                    if (!t.StartsWith("package:")) continue;
                    var rest = t.Substring(8);
                    var idx = rest.IndexOf(" versionCode:", StringComparison.Ordinal);
                    var name = idx > 0 ? rest.Substring(0, idx).Trim() : rest.Trim();
                    var ver = idx > 0 ? rest.Substring(idx + " versionCode:".Length).Trim() : "";
                    if (name.Length == 0) continue;

                    string pkgKind = kind switch
                    {
                        "third" => "第三方",
                        "system" => "系统",
                        _ => thirdParty.Contains(name) ? "第三方" : "系统",
                    };

                    result.Add(new PackageRow
                    {
                        Name = name,
                        Version = ver,
                        Kind = pkgKind,
                        Status = disabled.Contains(name) ? "已禁用" : "已启用",
                    });
                }
            }
            catch (Exception ex)
            {
                result.Add(new PackageRow { Name = "[错误] " + ex.Message, Kind = "-", Status = "-" });
            }
            return result;
        });

        _all = rows;
        ApplyFilter();
        App.MainWindow?.SetStatus($"应用列表已更新，共 {_all.Count} 项");
    }

    private void ApplyFilter()
    {
        var q = (FilterBox.Text ?? "").Trim();
        var view = string.IsNullOrEmpty(q)
            ? _all
            : _all.Where(r => r.Name.Contains(q, StringComparison.OrdinalIgnoreCase)).ToList();
        AppList.ItemsSource = view;
    }

    private PackageRow? Selected => AppList.SelectedItem as PackageRow;

    private void OnKindChanged(object sender, SelectionChangedEventArgs e) => _ = RefreshAsync();

    private void OnFilterChanged(object sender, TextChangedEventArgs e) => ApplyFilter();

    private async void OnRefresh(object sender, RoutedEventArgs e) => await RefreshAsync();

    private void OnSelectionChanged(object sender, SelectionChangedEventArgs e) { }

    private async void OnInstallApk(object sender, RoutedEventArgs e)
    {
        if (!_state.Ready) { App.MainWindow?.SetStatus("设备未连接"); return; }
        try
        {
            var picker = new Windows.Storage.Pickers.FileOpenPicker();
            var hwnd = WinRT.Interop.WindowNative.GetWindowHandle(App.MainWindow);
            WinRT.Interop.InitializeWithWindow.Initialize(picker, hwnd);
            picker.FileTypeFilter.Add(".apk");
            var file = await picker.PickSingleFileAsync();
            if (file == null) return;

            App.MainWindow?.SetStatus($"正在安装 {file.Name} …");
            var r = await Task.Run(() => _state.Adb.Install(file.Path));
            App.MainWindow?.SetStatus(r.Contains("Success") ? $"安装成功：{file.Name}" : "安装结果：" + r);
            await RefreshAsync();
        }
        catch (Exception ex)
        {
            App.MainWindow?.SetStatus("安装失败：" + ex.Message);
        }
    }

    private async void OnLaunch(object sender, RoutedEventArgs e)
    {
        var row = Selected;
        if (row == null) { App.MainWindow?.SetStatus("先选中一个应用"); return; }
        await Task.Run(() => { try { _state.Adb.LaunchApp(row.Name); } catch { } });
        App.MainWindow?.SetStatus("已发送启动意图：" + row.Name);
    }

    private async void OnForceStop(object sender, RoutedEventArgs e)
    {
        var row = Selected;
        if (row == null) { App.MainWindow?.SetStatus("先选中一个应用"); return; }
        await Task.Run(() => { try { _state.Adb.ForceStop(row.Name); } catch { } });
        App.MainWindow?.SetStatus("已停止：" + row.Name);
    }

    private async void OnClearData(object sender, RoutedEventArgs e)
    {
        var row = Selected;
        if (row == null) { App.MainWindow?.SetStatus("先选中一个应用"); return; }
        var ok = await ConfirmAsync("清除数据", $"将清空 {row.Name} 的应用数据，确定？");
        if (!ok) return;
        var r = await Task.Run(() => _state.Adb.ClearData(row.Name));
        App.MainWindow?.SetStatus("清除结果：" + r);
    }

    private async void OnToggleEnabled(object sender, RoutedEventArgs e)
    {
        var row = Selected;
        if (row == null) { App.MainWindow?.SetStatus("先选中一个应用"); return; }
        bool enable = row.Status == "已禁用";
        var r = await Task.Run(() => _state.Adb.SetEnabled(row.Name, enable));
        App.MainWindow?.SetStatus((enable ? "已启用 " : "已禁用 ") + row.Name + "  " + r);
        await RefreshAsync();
    }

    private async void OnPermissions(object sender, RoutedEventArgs e)
    {
        var row = Selected;
        if (row == null) { App.MainWindow?.SetStatus("先选中一个应用"); return; }
        await Task.Run(() =>
        {
            try
            {
                _state.Adb.Shell(
                    $"am start -a android.settings.APPLICATION_DETAILS_SETTINGS -d package:{row.Name}", 20);
            }
            catch { }
        });
        App.MainWindow?.SetStatus("已在设备上打开应用详情页");
    }

    private async void OnExportApk(object sender, RoutedEventArgs e)
    {
        var row = Selected;
        if (row == null) { App.MainWindow?.SetStatus("先选中一个应用"); return; }

        App.MainWindow?.SetStatus("正在导出 " + row.Name + " …");
        var msg = await Task.Run(() =>
        {
            var remote = _state.Adb.ExportApk(row.Name);
            if (string.IsNullOrEmpty(remote)) return "取不到 APK 路径（可能是系统拆分包）";
            var dir = Path.Combine(_state.Cfg.ProjectRoot, "exports");
            Directory.CreateDirectory(dir);
            var local = Path.Combine(dir, row.Name + ".apk");
            return _state.Adb.PullFile(remote, local) ? "已导出到 " + local : "拉取失败：" + remote;
        });
        App.MainWindow?.SetStatus(msg);
    }

    private async void OnUninstall(object sender, RoutedEventArgs e)
    {
        var row = Selected;
        if (row == null) { App.MainWindow?.SetStatus("先选中一个应用"); return; }
        var ok = await ConfirmAsync("卸载应用", $"确定卸载 {row.Name}？");
        if (!ok) return;
        var r = await Task.Run(() => _state.Adb.Uninstall(row.Name));
        App.MainWindow?.SetStatus("卸载结果：" + r);
        await RefreshAsync();
    }

    private async Task<bool> ConfirmAsync(string title, string content)
    {
        var dlg = new ContentDialog
        {
            Title = title,
            Content = content,
            PrimaryButtonText = "确定",
            CloseButtonText = "取消",
            DefaultButton = ContentDialogButton.Close,
            XamlRoot = XamlRoot,
        };
        return await dlg.ShowAsync() == ContentDialogResult.Primary;
    }
}
