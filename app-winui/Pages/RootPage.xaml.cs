using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using LabWinUI.Services;

namespace LabWinUI.Pages;

public sealed partial class RootPage : Page
{
    private readonly AppState _state = AppState.Current;
    private readonly RootRunner _runner;
    private bool _loaded;
    private bool _busy;

    public RootPage()
    {
        InitializeComponent();
        _runner = new RootRunner(_state.Cfg.ProjectRoot);
        Loaded += (_, _) =>
        {
            _loaded = true;
            _ = RunStatusAsync();
        };
    }

    private string CurrentVariant =>
        (VariantBox.SelectedItem as ComboBoxItem)?.Tag as string ?? "finasu";

    private void OnVariantChanged(object sender, SelectionChangedEventArgs e)
    {
        if (_loaded && !_busy) _ = RunStatusAsync();
    }

    private void OnStatus(object sender, RoutedEventArgs e) => _ = RunStatusAsync();

    private async void OnPatch(object sender, RoutedEventArgs e)
    {
        if (await ConfirmAsync(
                "打补丁确认",
                "将按当前镜像内核修补 ramdisk（注入内核模块）。打补丁后需冷启动引擎生效。继续？")
            != ContentDialogResult.Primary)
            return;
        await RunActionAsync("patch", "补丁已应用；请冷启动引擎后打开管理器确认。");
    }

    private async void OnRestore(object sender, RoutedEventArgs e)
    {
        if (await ConfirmAsync(
                "还原确认",
                "将还原 stock ramdisk，移除已打的 root 补丁。继续？")
            != ContentDialogResult.Primary)
            return;
        await RunActionAsync("restore", "已还原 stock ramdisk。");
    }

    private async void OnManager(object sender, RoutedEventArgs e) =>
        await RunActionAsync("manager", "管理器已下载并安装到设备。");

    private async Task RunStatusAsync() => await RunActionAsync("status", null, quiet: true);

    private async Task RunActionAsync(string subcmd, string? doneText, bool quiet = false)
    {
        if (_busy) return;
        _busy = true;
        SetButtonsEnabled(false);
        AppendOutput($"$ emu root --variant {CurrentVariant} {subcmd}");

        var args = new List<string> { "--variant", CurrentVariant, subcmd };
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
        }
    }

    private void SetButtonsEnabled(bool enabled)
    {
        StatusButton.IsEnabled = enabled;
        PatchButton.IsEnabled = enabled;
        RestoreButton.IsEnabled = enabled;
        ManagerButton.IsEnabled = enabled;
        VariantBox.IsEnabled = enabled;
    }

    private void AppendOutput(string line)
    {
        if (string.IsNullOrEmpty(line)) return;
        OutputBox.Text += (OutputBox.Text.Length > 0 ? "\n" : "") + line;
        OutputScroll.ChangeView(null, double.MaxValue, null);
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
