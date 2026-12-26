using System.IO;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using LabWinUI.Services;

namespace LabWinUI.Pages;

/// <summary>文件表格的一行。</summary>
public sealed class RemoteRow
{
    public string Name { get; set; } = "";
    public string Size { get; set; } = "";
    public string Perm { get; set; } = "";
    public string Date { get; set; } = "";
    public string Type { get; set; } = "";
    public string Icon { get; set; } = "";
    public bool IsDir { get; set; }
}

public sealed partial class FilesPage : Page
{
    private readonly AppState _state = AppState.Current;
    private string _cwd = "/sdcard";
    private bool _loaded;

    public FilesPage()
    {
        InitializeComponent();
        PathBox.Text = _cwd;
        SharedPathText.Text = $"共享目录：{_state.Cfg.SharedDir}  ↔  {_state.Cfg.SharedRemote}（手动双向同步，非实时挂载）";
        _state.Updated += OnStateChanged;
        Loaded += (_, _) => _ = NavigateAsync(_cwd);
    }

    private void OnStateChanged()
    {
        // 启动时 Refresh 尚未完成就进入本页会先被判为未连接；状态变为就绪后补加载一次。
        if (!_state.Ready || _loaded) return;
        DispatcherQueue.TryEnqueue(() => _ = NavigateAsync(_cwd));
    }

    private async Task NavigateAsync(string path)
    {
        if (!_state.Ready)
        {
            App.MainWindow?.SetStatus("设备未连接，先在顶部「连接引擎」");
            return;
        }

        var asRoot = RootBrowse.IsChecked == true;
        var entries = await Task.Run(() =>
        {
            try { return _state.Adb.Ls(path, asRoot); }
            catch (Exception ex)
            {
                App.MainWindow?.SetStatus("列目录失败：" + ex.Message);
                return new List<RemoteEntry>();
            }
        });

        _cwd = path;
        PathBox.Text = path;

        var rows = entries.Select(e => new RemoteRow
        {
            Name = e.Name,
            Size = e.IsDir ? "" : e.Size,
            Perm = e.Perm,
            Date = e.Date,
            Type = e.Type,
            IsDir = e.IsDir,
            Icon = e.IsDir ? "📁" : "📄",
        }).ToList();

        FileList.ItemsSource = rows;
        _loaded = true;

        if (rows.Count == 0 && _state.Adb.LastAccessDenied)
        {
            var tip = "无权访问 " + path + "（Permission denied）" +
                (asRoot ? "；root 身份也被拒绝" : "，可勾选「Root 浏览」后刷新");
            EmptyTip.Text = tip;
            EmptyTip.Visibility = Visibility.Visible;
            App.MainWindow?.SetStatus(tip);
        }
        else
        {
            EmptyTip.Text = rows.Count == 0 ? "目录为空" : "";
            EmptyTip.Visibility = rows.Count == 0 ? Visibility.Visible : Visibility.Collapsed;
            App.MainWindow?.SetStatus($"{path} · {rows.Count} 项");
        }
    }

    private async void OnRootToggle(object sender, RoutedEventArgs e) => await NavigateAsync(_cwd);

    private RemoteRow? Selected => FileList.SelectedItem as RemoteRow;

    private async void OnUp(object sender, RoutedEventArgs e)
    {
        var p = _cwd.TrimEnd('/');
        var idx = p.LastIndexOf('/');
        var parent = idx <= 0 ? "/" : p.Substring(0, idx);
        await NavigateAsync(parent);
    }

    private async void OnGo(object sender, RoutedEventArgs e)
    {
        var p = (PathBox.Text ?? "").Trim();
        if (p.Length == 0) return;
        await NavigateAsync(p);
    }

    private async void OnRefresh(object sender, RoutedEventArgs e) => await NavigateAsync(_cwd);

    private async void OnPathKeyDown(object sender, KeyRoutedEventArgs e)
    {
        if (e.Key == Windows.System.VirtualKey.Enter)
        {
            e.Handled = true;
            await NavigateAsync((PathBox.Text ?? "").Trim());
        }
    }

    private async void OnRowDoubleTapped(object sender, DoubleTappedRoutedEventArgs e)
    {
        var row = Selected;
        if (row == null || !row.IsDir) return;
        var next = _cwd.TrimEnd('/') + "/" + row.Name;
        await NavigateAsync(next);
    }

    private async void OnPush(object sender, RoutedEventArgs e)
    {
        if (!_state.Ready) { App.MainWindow?.SetStatus("设备未连接"); return; }
        try
        {
            var picker = new Windows.Storage.Pickers.FileOpenPicker();
            var hwnd = WinRT.Interop.WindowNative.GetWindowHandle(App.MainWindow);
            WinRT.Interop.InitializeWithWindow.Initialize(picker, hwnd);
            picker.FileTypeFilter.Add("*");
            var files = await picker.PickMultipleFilesAsync();
            if (files == null || files.Count == 0) return;

            App.MainWindow?.SetStatus($"正在推送 {files.Count} 个文件…");
            var msg = await Task.Run(() =>
            {
                var sb = new System.Text.StringBuilder();
                foreach (var f in files)
                {
                    try { sb.AppendLine(_state.Adb.PushFile(f.Path, _cwd)); }
                    catch (Exception ex) { sb.AppendLine($"[失败] {f.Name}: {ex.Message}"); }
                }
                return sb.ToString();
            });
            App.MainWindow?.SetStatus("推送完成：" + msg.Replace("\r", " ").Replace("\n", " ").Trim());
            await NavigateAsync(_cwd);
        }
        catch (Exception ex)
        {
            App.MainWindow?.SetStatus("推送失败：" + ex.Message);
        }
    }

    private async void OnPull(object sender, RoutedEventArgs e)
    {
        var row = Selected;
        if (row == null) { App.MainWindow?.SetStatus("先选中一个文件"); return; }
        if (row.IsDir) { App.MainWindow?.SetStatus("目录暂不支持整目录拉取"); return; }

        try
        {
            var picker = new Windows.Storage.Pickers.FolderPicker();
            var hwnd = WinRT.Interop.WindowNative.GetWindowHandle(App.MainWindow);
            WinRT.Interop.InitializeWithWindow.Initialize(picker, hwnd);
            picker.FileTypeFilter.Add("*");
            var folder = await picker.PickSingleFolderAsync();
            if (folder == null) return;

            var remote = _cwd.TrimEnd('/') + "/" + row.Name;
            var local = Path.Combine(folder.Path, row.Name);
            App.MainWindow?.SetStatus("正在拉取 " + row.Name + " …");
            var ok = await Task.Run(() => _state.Adb.PullFile(remote, local));
            App.MainWindow?.SetStatus(ok ? "已保存到 " + local : "拉取失败：" + remote);
        }
        catch (Exception ex)
        {
            App.MainWindow?.SetStatus("拉取失败：" + ex.Message);
        }
    }

    private async void OnDelete(object sender, RoutedEventArgs e)
    {
        var row = Selected;
        if (row == null) { App.MainWindow?.SetStatus("先选中一个项目"); return; }

        var dlg = new ContentDialog
        {
            Title = "删除确认",
            Content = $"将从设备删除 {_cwd.TrimEnd('/')}/{row.Name}，不可恢复。",
            PrimaryButtonText = "删除",
            CloseButtonText = "取消",
            DefaultButton = ContentDialogButton.Close,
            XamlRoot = XamlRoot,
        };
        if (await dlg.ShowAsync() != ContentDialogResult.Primary) return;

        var remote = _cwd.TrimEnd('/') + "/" + row.Name;
        string r = RootBrowse.IsChecked == true
            ? await Task.Run(() => _state.Adb.SuShell($"rm -rf '{remote}'", 60))
            : await Task.Run(() => _state.Adb.RemoveRemote(remote));
        App.MainWindow?.SetStatus("删除结果：" + (string.IsNullOrEmpty(r) ? "完成" : r));
        await NavigateAsync(_cwd);
    }

    // ---- 共享目录（主机 shared/ ↔ 设备 /sdcard/shared，adb 双向同步）----

    private async void OnSharedPush(object sender, RoutedEventArgs e)
    {
        if (!_state.Ready) { App.MainWindow?.SetStatus("设备未连接，先在顶部「连接引擎」"); return; }
        var local = _state.Cfg.SharedDir;
        var remote = _state.Cfg.SharedRemote;
        Directory.CreateDirectory(local);
        App.MainWindow?.SetStatus("正在推送共享目录到设备…");
        var msg = await Task.Run(() =>
        {
            try
            {
                _state.Adb.EnsureRemoteDir(remote);
                return _state.Adb.PushDir(local, remote);
            }
            catch (Exception ex) { return "[失败] " + ex.Message; }
        });
        App.MainWindow?.SetStatus("推送共享目录：" + msg.Replace("\r", " ").Replace("\n", " ").Trim());
    }

    private async void OnSharedPull(object sender, RoutedEventArgs e)
    {
        if (!_state.Ready) { App.MainWindow?.SetStatus("设备未连接，先在顶部「连接引擎」"); return; }
        var local = _state.Cfg.SharedDir;
        var remote = _state.Cfg.SharedRemote;
        Directory.CreateDirectory(local);
        App.MainWindow?.SetStatus("正在从设备拉回共享目录…");
        var msg = await Task.Run(() =>
        {
            try { return _state.Adb.PullDir(remote, local); }
            catch (Exception ex) { return "[失败] " + ex.Message; }
        });
        App.MainWindow?.SetStatus("拉回共享目录：" + msg.Replace("\r", " ").Replace("\n", " ").Trim());
    }

    private void OnOpenShared(object sender, RoutedEventArgs e)
    {
        var local = _state.Cfg.SharedDir;
        Directory.CreateDirectory(local);
        AppState.OpenInExplorer(local);
    }
}
