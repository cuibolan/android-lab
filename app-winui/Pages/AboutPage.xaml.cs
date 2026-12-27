using System.Reflection;
using System.Runtime.InteropServices;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Windows.ApplicationModel.DataTransfer;
using LabWinUI.Services;

namespace LabWinUI.Pages;

public sealed partial class AboutPage : Page
{
    private const string RepoUrl = "https://github.com/cuibolan/android-lab";

    public AboutPage()
    {
        InitializeComponent();

        var asm = Assembly.GetExecutingAssembly().GetName();
        var ver = asm.Version ?? new Version(1, 0, 0);
        VersionText.Text = $"v{ver.Major}.{ver.Minor}.{ver.Build}";

        RuntimeText.Text = RuntimeInformation.FrameworkDescription;
        OsText.Text = RuntimeInformation.OSDescription;
        RootText.Text = AppState.Current.Cfg?.ProjectRoot ?? "—";

        BuildInfoText.Text =
            $"程序集      {asm.Name}\n" +
            $"版本        {ver}\n" +
            $"运行时      {RuntimeInformation.FrameworkDescription}\n" +
            $"架构        {RuntimeInformation.ProcessArchitecture}\n" +
            $"操作系统    {RuntimeInformation.OSDescription}\n" +
            $"项目根      {AppState.Current.Cfg?.ProjectRoot}\n" +
            $"SDK root    {AppState.Current.Cfg?.SdkRoot}\n" +
            $"AVD         {AppState.Current.Cfg?.Avd}\n" +
            $"镜像        {AppState.Current.Cfg?.SysDir}";
    }

    private void OnCopyRepo(object sender, RoutedEventArgs e)
    {
        var dp = new DataPackage();
        dp.SetText(RepoUrl);
        Clipboard.SetContent(dp);
        App.MainWindow?.SetStatus("仓库链接已复制到剪贴板");
    }

    private void OnOpenRepo(object sender, RoutedEventArgs e) => OpenUrl(RepoUrl);

    private void OnOpenLink(object sender, RoutedEventArgs e)
    {
        if (sender is HyperlinkButton btn && btn.Tag is string url)
            OpenUrl(url);
    }

    private void OpenUrl(string url)
    {
        try
        {
            System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(url)
            {
                UseShellExecute = true
            });
        }
        catch (Exception ex)
        {
            App.MainWindow?.SetStatus("打开链接失败：" + ex.Message);
        }
    }
}
