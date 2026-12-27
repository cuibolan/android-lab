using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using LabWinUI.Services;

namespace LabWinUI.Pages;

public sealed partial class RootPage : Page
{
    private readonly AppState _state = AppState.Current;
    private readonly CliRunner _runner;
    private bool _loaded;
    private bool _busy;

    public RootPage()
    {
        InitializeComponent();
        _runner = new CliRunner(_state.Cfg.ProjectRoot);
        // 变体默认取 lab.json root.variant，否则下拉第一项（finasu）。
        var preset = _state.Cfg.RootVariant;
        if (!string.IsNullOrEmpty(preset))
        {
            foreach (ComboBoxItem item in VariantBox.Items)
                if ((string)item.Tag == preset) { VariantBox.SelectedItem = item; break; }
        }
        VersionBox.Text = _state.Cfg.RootVersion;
        Loaded += (_, _) =>
        {
            _loaded = true;
            _ = RunStatusAsync();
        };
    }

    private string CurrentVariant =>
        (VariantBox.SelectedItem as ComboBoxItem)?.Tag as string ?? "finasu";

    private string CurrentVersion => (VersionBox.Text ?? "").Trim();

    private bool ForceReFetch => ForceBox.IsChecked == true;

    private bool AllowShell => AllowShellBox.IsChecked == true;

    private void OnVariantChanged(object sender, SelectionChangedEventArgs e)
    {
        if (_loaded && !_busy) _ = RunStatusAsync();
    }

    private void OnStatus(object sender, RoutedEventArgs e) => _ = RunStatusAsync();

    private async void OnList(object sender, RoutedEventArgs e) =>
        await RunActionAsync("list", null, quiet: true, busyText: "正在列出可下载清单…");

    private async void OnPatch(object sender, RoutedEventArgs e)
    {
        if (await ConfirmAsync(
                "打补丁确认",
                "将按当前镜像内核修补 ramdisk（注入内核模块）。打补丁后需冷启动引擎生效。继续？")
            != ContentDialogResult.Primary)
            return;
        await RunActionAsync("patch", "补丁已应用；请冷启动引擎后打开管理器确认。",
            busyText: "正在打补丁，请稍候…");
    }

    private async void OnRestore(object sender, RoutedEventArgs e)
    {
        if (await ConfirmAsync(
                "还原确认",
                "将还原 stock ramdisk，移除已打的 root 补丁。继续？")
            != ContentDialogResult.Primary)
            return;
        await RunActionAsync("restore", "已还原 stock ramdisk。", busyText: "正在还原 ramdisk…");
    }

    private async void OnManager(object sender, RoutedEventArgs e) =>
        await RunActionAsync("manager", "管理器已下载并安装到设备。", busyText: "正在下载并安装管理器…");

    private async void OnStart(object sender, RoutedEventArgs e) =>
        await RunActionAsync("start", "已冷启动引擎（不加载旧快照）。", busyText: "正在冷启动引擎…");

    private async Task RunStatusAsync() =>
        await RunActionAsync("status", null, quiet: true, busyText: "正在查询 root 状态…");

    private async Task RunActionAsync(string subcmd, string? doneText, bool quiet = false, string? busyText = null)
    {
        if (_busy) return;
        _busy = true;
        SetButtonsEnabled(false);
        SetBusy(true, busyText ?? "正在执行…");

        var args = new List<string> { "emu", "root", "--variant", CurrentVariant };
        if (CurrentVersion.Length > 0) args.AddRange(new[] { "--version", CurrentVersion });
        if (ForceReFetch) args.Add("--force");
        if (!AllowShell) args.Add("--no-allow-shell");
        args.Add(subcmd);

        AppendOutput($"$ {string.Join(" ", args)}");
        var progress = new Progress<string>(AppendOutput);
        try
        {
            var result = await _runner.RunAsync(args, progress, timeout: 300);
            if (result.Code != 0)
            {
                StatusText.Text = $"命令退出码 {result.Code}，详见下方输出。";
                App.MainWindow?.SetStatus($"Root {subcmd} 失败（rc={result.Code}）");
                return;
            }

            var summary = string.IsNullOrWhiteSpace(result.Output) ? "(无输出)"
                : result.Output.Split('\n').FirstOrDefault(l => l.Trim().Length > 0)?.Trim() ?? "(无输出)";
            StatusText.Text = doneText ?? summary;
            if (!quiet) App.MainWindow?.SetStatus(doneText ?? $"Root {subcmd} 完成");
        }
        catch (Exception ex)
        {
            AppendOutput("[异常] " + ex.Message);
            StatusText.Text = "执行失败：" + ex.Message;
            App.MainWindow?.SetStatus("Root 操作失败：" + ex.Message);
        }
        finally
        {
            _busy = false;
            SetButtonsEnabled(true);
            SetBusy(false);
        }
    }

    private void SetBusy(bool busy, string? text = null)
    {
        BusyRing.IsActive = busy;
        BusyRing.Visibility = busy ? Visibility.Visible : Visibility.Collapsed;
        if (busy && !string.IsNullOrEmpty(text)) StatusText.Text = text;
    }

    private void SetButtonsEnabled(bool enabled)
    {
        StatusButton.IsEnabled = enabled;
        ListButton.IsEnabled = enabled;
        PatchButton.IsEnabled = enabled;
        RestoreButton.IsEnabled = enabled;
        ManagerButton.IsEnabled = enabled;
        StartButton.IsEnabled = enabled;
        VariantBox.IsEnabled = enabled;
        VersionBox.IsEnabled = enabled;
        ForceBox.IsEnabled = enabled;
        AllowShellBox.IsEnabled = enabled;
    }

    private void AppendOutput(string line)
    {
        if (string.IsNullOrEmpty(line)) return;
        OutputBox.Text += (OutputBox.Text.Length > 0 ? "\n" : "") + line;
        OutputScroll.ChangeView(null, double.MaxValue, null);
        SyncStageText(line);
    }

    /// <summary>
    /// 忙碌期间把状态卡文案跟随后端实际阶段（联网解析 / 下载脚本 / 预取资产 / 装管理器），
    /// 避免长时间只显示开头那句"正在查询"，看起来像卡死。
    /// </summary>
    private void SyncStageText(string line)
    {
        if (!_busy) return;
        var s = line.Trim();
        string? label = null;
        if (s.Contains("正在查询上游") || s.Contains("正在联网解析上游"))
            label = "正在联网解析上游 release（本地未缓存）…";
        else if (s.Contains("正在下载上游脚本") || s.Contains("avd-ksu.py"))
            label = "正在下载上游脚本…";
        else if (s.Contains("正在下载"))
            label = "正在下载上游资产…";
        else if (s.Contains("资产:"))
            label = "正在预取 root 资产…";
        else if (s.Contains("管理器 APK"))
            label = "正在下载管理器 APK…";
        else if (s.Contains("上游脚本已缓存") || s.Contains("已下载上游脚本"))
            label = "脚本已就绪，正在查询 root 状态…";
        if (label != null) StatusText.Text = label;
    }

    private async Task<ContentDialogResult> ConfirmAsync(string title, string content)
    {
        var dlg = new ContentDialog
        {
            Title = title,
            Content = content,
            PrimaryButtonText = "继续",
            CloseButtonText = "取消",
            DefaultButton = ContentDialogButton.Close,
            XamlRoot = XamlRoot,
        };
        return await dlg.ShowAsync();
    }
}
