using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using LabWinUI.Services;

namespace LabWinUI.Pages;

public sealed partial class ImagesPage : Page
{
    private readonly AppState _state = AppState.Current;
    private readonly CliRunner _runner;
    private bool _busy;

    public ImagesPage()
    {
        InitializeComponent();
        _runner = new CliRunner(_state.Cfg.ProjectRoot);
        Loaded += (_, _) => Render();
    }

    private void Render()
    {
        var res = Application.Current.Resources;
        var cfg = _state.Cfg;
        RenderEnv();
        Cards.Children.Clear();

        if (cfg.Images.Count == 0)
        {
            Cards.Children.Add(new TextBlock
            {
                Text = "lab.json 里没有 images 段，先按 lab.example.json 补上。",
                Style = (Style)res["AppCaptionStyle"],
            });
            return;
        }

        string cur = (cfg.SysDir ?? "").Replace('\\', '/').TrimEnd('/');

        foreach (var img in cfg.Images)
        {
            bool isCur = img.SysDir.Replace('\\', '/').TrimEnd('/')
                .Equals(cur, StringComparison.OrdinalIgnoreCase);

            var card = new Border
            {
                Background = (Brush)res[isCur ? "AppAccentSoftBrush" : "AppCardBackgroundBrush"],
                BorderBrush = (Brush)res[isCur ? "AppAccentBrush" : "AppStrokeBrush"],
                BorderThickness = new Thickness(isCur ? 1.5 : 1),
                CornerRadius = new CornerRadius(8),
                Padding = new Thickness(16, 14, 16, 14),
            };

            var grid = new Grid { ColumnSpacing = 14 };
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            grid.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

            var icon = new Border
            {
                Width = 42,
                Height = 42,
                CornerRadius = new CornerRadius(8),
                Background = (Brush)res[isCur ? "AppCardBackgroundBrush" : "AppAccentSoftBrush"],
                VerticalAlignment = VerticalAlignment.Center,
                Child = new TextBlock
                {
                    Text = img.Api > 0 ? img.Api.ToString() : "?",
                    FontSize = 15,
                    FontWeight = Microsoft.UI.Text.FontWeights.SemiBold,
                    Foreground = (Brush)res["AppAccentBrush"],
                    HorizontalAlignment = HorizontalAlignment.Center,
                    VerticalAlignment = VerticalAlignment.Center,
                },
            };
            Grid.SetColumn(icon, 0);

            var info = new StackPanel { Spacing = 4 };

            var head = new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8 };
            head.Children.Add(new TextBlock
            {
                Text = img.Label,
                FontSize = 15,
                FontWeight = Microsoft.UI.Text.FontWeights.SemiBold,
                Foreground = (Brush)res["AppPrimaryTextBrush"],
                VerticalAlignment = VerticalAlignment.Center,
            });

            head.Children.Add(MakeBadge(
                img.ArmTranslation ? "ARM 转译" : "无转译",
                (Brush)res[img.ArmTranslation ? "AppSuccessBrush" : "AppWarnBrush"],
                (Brush)res[img.ArmTranslation ? "AppSuccessSoftBrush" : "AppWarnSoftBrush"]));

            if (isCur)
                head.Children.Add(MakeBadge("当前", (Brush)res["AppAccentBrush"],
                    (Brush)res["AppAccentSoftBrush"]));

            if (!img.Exists)
                head.Children.Add(MakeBadge("目录缺失", (Brush)res["AppDangerBrush"],
                    (Brush)res["AppDangerSoftBrush"]));

            info.Children.Add(head);

            info.Children.Add(new TextBlock
            {
                Text = $"{img.Tag} · {img.Note}",
                FontSize = 12,
                TextWrapping = TextWrapping.Wrap,
                Foreground = (Brush)res["AppSecondaryTextBrush"],
            });

            info.Children.Add(new TextBlock
            {
                Text = img.SysDir,
                FontSize = 11.5,
                FontFamily = new FontFamily("Consolas"),
                TextWrapping = TextWrapping.Wrap,
                Foreground = (Brush)res["AppTertiaryTextBrush"],
                IsTextSelectionEnabled = true,
            });

            Grid.SetColumn(info, 1);

            var actions = new StackPanel
            {
                Orientation = Orientation.Horizontal,
                Spacing = 8,
                VerticalAlignment = VerticalAlignment.Center,
            };

            var dlBtn = new Button
            {
                Content = "下载",
                Padding = new Thickness(14, 5, 14, 5),
                CornerRadius = new CornerRadius(4),
                VerticalAlignment = VerticalAlignment.Center,
                IsEnabled = !_busy && !img.Exists,
            };
            dlBtn.Click += (_, _) => _ = DownloadImage(img);
            actions.Children.Add(dlBtn);

            var btn = new Button
            {
                Content = isCur ? "已启用" : "设为当前",
                Padding = new Thickness(14, 5, 14, 5),
                CornerRadius = new CornerRadius(4),
                VerticalAlignment = VerticalAlignment.Center,
                IsEnabled = !isCur && img.Exists && !_busy,
            };
            btn.Click += (_, _) => SwitchTo(img);
            actions.Children.Add(btn);

            Grid.SetColumn(actions, 2);

            grid.Children.Add(icon);
            grid.Children.Add(info);
            grid.Children.Add(actions);
            card.Child = grid;
            Cards.Children.Add(card);
        }
    }

    private void RenderEnv()
    {
        var cfg = _state.Cfg;
        bool emuOk = System.IO.File.Exists(cfg.EmulatorExe);
        bool avdOk = AvdProvisioner.Exists(cfg);

        EmuLine.Text = emuOk
            ? $"emulator.exe 就绪 · {cfg.SdkRoot}"
            : "emulator.exe 缺失 — 在项目目录执行 python cli.py emu fetch-sdk";
        AvdLine.Text = avdOk
            ? $"AVD {cfg.Avd} 已就绪 · 端口 {cfg.ConsolePort}/{cfg.AdbPort}"
            : $"AVD {cfg.Avd} 未创建 — 启动引擎时会按 config/avd 模板自动生成，也可点右侧立即补齐";
        SdkHint.Text = emuOk
            ? ""
            : "引擎二进制与系统镜像体积太大，不入库；仓库只放源码与模板。";
        EnvState.Text = emuOk && avdOk ? "可用" : (emuOk ? "待补齐 AVD" : "缺引擎");
        FixButton.IsEnabled = emuOk && !avdOk;
        FixButton.Content = avdOk ? "已就绪" : "现在补齐";
    }

    private void OnFixEnv(object sender, RoutedEventArgs e)
    {
        var (_, note) = AvdProvisioner.Ensure(_state.Cfg);
        RenderEnv();
        App.MainWindow?.SetStatus(note);
    }

    private static Border MakeBadge(string text, Brush fg, Brush bg) => new()    {
        Background = bg,
        BorderBrush = fg,
        BorderThickness = new Thickness(1),
        CornerRadius = new CornerRadius(4),
        Padding = new Thickness(6, 1, 6, 1),
        VerticalAlignment = VerticalAlignment.Center,
        Child = new TextBlock { Text = text, FontSize = 10.5, Foreground = fg },
    };

    private async void SwitchTo(ImageEntry img)
    {
        if (_state.EngineRunning)
        {
            App.MainWindow?.SetStatus("引擎正在运行，先停止再切镜像");
            return;
        }

        bool saved = _state.Cfg.SaveSysDir(img.SysDir);
        if (!saved)
        {
            App.MainWindow?.SetStatus("写 lab.json 失败");
            return;
        }

        // 换镜像必须作废旧快照
        await Task.Run(() => _state.Emu.ClearSnapshots());

        _state.Reload();
        Render();
        App.MainWindow?.SetStatus($"已切到 {img.Label}，请到「实例」页冷启动（wipe）");
    }

    private async Task DownloadImage(ImageEntry img)
    {
        if (_busy) return;
        _busy = true;
        Render();
        OutputCard.Visibility = Visibility.Visible;
        ClearOutput();
        AppendOutput($"$ emu provision {img.Key}");
        App.MainWindow?.SetStatus($"开始下载镜像 {img.Label}，请耐心等待…");
        try
        {
            var progress = new Progress<string>(AppendOutput);
            var result = await _runner.RunAsync(new[] { "emu", "provision", img.Key }, progress, timeout: 1800);
            if (result.Code == 0) App.MainWindow?.SetStatus($"镜像 {img.Label} 已就绪");
            else App.MainWindow?.SetStatus($"镜像 {img.Label} 下载失败（rc={result.Code}）");
        }
        catch (Exception ex)
        {
            AppendOutput("[异常] " + ex.Message);
            App.MainWindow?.SetStatus("镜像下载失败：" + ex.Message);
        }
        finally
        {
            _busy = false;
            _state.Reload();
            Render();
        }
    }

    private void ClearOutput() => OutputBox.Text = "";

    private void AppendOutput(string line)
    {
        if (OutputBox.Text.Length > 0) OutputBox.Text += Environment.NewLine;
        OutputBox.Text += line;
        OutputScroll.ChangeView(null, OutputScroll.ScrollableHeight, null);
    }
}
