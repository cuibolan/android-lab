using System.IO;
using System.Runtime.InteropServices.WindowsRuntime;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.ApplicationModel.DataTransfer;
using Windows.Storage.Streams;
using LabWinUI.Services;

namespace LabWinUI.Pages;

public sealed partial class ShotPage : Page
{
    private readonly AppState _state = AppState.Current;
    private byte[]? _last;
    private string _shotDir = "";

    public ShotPage()
    {
        InitializeComponent();
        _shotDir = Path.Combine(_state.Cfg.ProjectRoot, "screenshots");
    }

    private async void OnCapture(object sender, RoutedEventArgs e)
    {
        if (!_state.Ready)
        {
            HintText.Text = "设备未连接，先在顶部「连接引擎」";
            return;
        }

        HintText.Text = "正在截取…";
        try
        {
            var png = await Task.Run(() => _state.Adb.Screenshot());
            if (png.Length == 0)
            {
                HintText.Text = "截图结果为空";
                return;
            }

            _last = png;
            var stream = new InMemoryRandomAccessStream();
            await stream.WriteAsync(png.AsBuffer());
            stream.Seek(0);
            var bmp = new BitmapImage();
            await bmp.SetSourceAsync(stream);
            Preview.Source = bmp;

            Directory.CreateDirectory(_shotDir);
            var path = Path.Combine(_shotDir, $"shot_{DateTime.Now:yyyyMMdd_HHmmss}.png");
            await File.WriteAllBytesAsync(path, png);

            CopyButton.IsEnabled = true;
            OpenButton.IsEnabled = true;
            HintText.Text = $"已保存 · {Path.GetFileName(path)} · {png.Length / 1024} KB";
        }
        catch (Exception ex)
        {
            HintText.Text = "截图失败：" + ex.Message;
        }
    }

    private void OnCopy(object sender, RoutedEventArgs e)
    {
        if (_last == null) return;
        try
        {
            var dp = new DataPackage();
            var stream = new InMemoryRandomAccessStream();
            stream.WriteAsync(_last.AsBuffer()).AsTask().Wait();
            stream.Seek(0);
            dp.SetBitmap(RandomAccessStreamReference.CreateFromStream(stream));
            Clipboard.SetContent(dp);
            HintText.Text = "已复制到剪贴板";
        }
        catch (Exception ex)
        {
            HintText.Text = "复制失败：" + ex.Message;
        }
    }

    private void OnOpenFolder(object sender, RoutedEventArgs e) =>
        AppState.OpenInExplorer(_shotDir);
}
