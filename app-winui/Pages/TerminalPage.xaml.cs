using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using LabWinUI.Services;

namespace LabWinUI.Pages;

public sealed partial class TerminalPage : Page
{
    private readonly AppState _state = AppState.Current;

    public TerminalPage()
    {
        InitializeComponent();
        Append($"# android-lab 终端 · {_state.Cfg?.Avd} · {_state.Cfg?.AdbSerial}");
        Append("# 设备未连接时命令会失败，先点顶部「连接引擎」\n");
        Loaded += (_, _) => CommandBox.Focus(FocusState.Programmatic);
    }

    private void OnCommandKeyDown(object sender, KeyRoutedEventArgs e)
    {
        if (e.Key == Windows.System.VirtualKey.Enter)
        {
            e.Handled = true;
            _ = RunAsync();
        }
    }

    private async void OnRun(object sender, RoutedEventArgs e) => await RunAsync();

    private async Task RunAsync()
    {
        var cmd = (CommandBox.Text ?? "").Trim();
        if (cmd.Length == 0) return;
        CommandBox.Text = "";
        Append("$ " + cmd);

        if (!_state.Ready)
        {
            Append("[离线] 设备未连接\n");
            return;
        }

        bool root = SuBox.IsChecked == true;
        try
        {
            var res = await Task.Run(() =>
                root ? _state.Adb.SuShell(cmd, 90) : _state.Adb.Shell(cmd, 90));
            Append(string.IsNullOrEmpty(res) ? "(无输出)" : res);
            Append("");
        }
        catch (Exception ex)
        {
            Append("[错误] " + ex.Message + "\n");
        }
    }

    private void Append(string text)
    {
        OutputBox.Text += text + "\n";
        OutputScroll.UpdateLayout();
        OutputScroll.ChangeView(null, OutputScroll.ScrollableHeight, null);
    }

    private async void OnQuickGetprop(object sender, RoutedEventArgs e) =>
        await RunQuick("getprop | grep -E 'release|abilist|native.bridge|debuggable'");

    private async void OnQuickPm(object sender, RoutedEventArgs e) =>
        await RunQuick("pm list packages -3 --show-versioncode");

    private async void OnQuickDf(object sender, RoutedEventArgs e) => await RunQuick("df -h");

    private async void OnQuickBattery(object sender, RoutedEventArgs e) => await RunQuick("dumpsys battery");

    private async Task RunQuick(string cmd)
    {
        CommandBox.Text = cmd;
        await RunAsync();
    }

    private void OnClear(object sender, RoutedEventArgs e) => OutputBox.Text = "";
}
