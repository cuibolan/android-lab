# android-lab

自研安卓靶机控制层 + 桌面前端。控制层只做 adb 封装与 AVD 生命周期（Python 标准库，零第三方依赖）；前端是 WinUI 3 控制台，直连 `adb.exe` / `emulator.exe`。

> 定位：给自己折腾 root、自动化脚本用的天天可用靶机，不做应用商店式图形壳。

**后端只有官方 Android Emulator**（AVD + Google sys-img）。镜像维护两套：Android 14 带 ARM 转译，日常用；Android 13 无转译，留作对照。

## 镜像

| key | API | tag | ARM 转译 | 说明 |
|---|---|---|---|---|
| `a14` | 34 | `google_apis_playstore` r14 | ✅ `libndk_translation.so`<br>`abilist=x86_64,arm64-v8a` | 默认工作镜像，能直接装 ARM-only APK |
| `a13` | 33 | `google_apis_playstore` r09 | ❌ `abilist=x86_64`<br>镜像内 `native.bridge=0` | 对照镜像，跑不了 ARM-only 应用 |

切换镜像：

```powershell
# 1. 先停
python cli.py emu stop
# 2. 改 config/lab.json 的 emulator.sysdir 指向另一套
# 3. 删旧快照（换镜像必须删，否则会从旧快照恢复，新镜像等于没换）
Remove-Item sdk\avd\lab1.avd\snapshots -Recurse -Force
# 4. 冷启动
python cli.py emu start --gui --wipe
```

`emulator.exe` 只认 AVD `config.ini` 里的 `image.sysdir.1`，不读 `lab.json`。控制层每次 `start` 会先把 `lab.json` 的值同步进 `config.ini`，两边不一致时会在输出里提示。

## 目录结构

```
cli.py                      命令行入口（Python 标准库，无第三方依赖）
gui.py                      早期 Tkinter 控制台（已被 app-winui 取代，保留参考）
core/
  config.py                 读取 lab.json，路径与工具定位
  adb.py                    adb 命令封装（connect/root/su/shell/push/pull/shot）
  emulator.py               官方 Android Emulator 后端（AVD + sys-img 生命周期）
app-winui/                  WinUI 3 桌面前端（C# / XAML，net9.0-windows10.0.19041.0）
  Services/                 AdbClient / EmulatorBackend / LabConfig / AppState
  Pages/                    九个页面：首页 / 实例 / 应用管理 / 文件 / 终端 / 截图 / 镜像 / 诊断 / 关于
  MainWindow.xaml(.cs)      NavigationView 骨架：左侧导航 + 顶栏全局动作 + 底部状态栏
runtime/
  task.py                   脚本任务注册、执行、日志
  scripts/                  镜像探针脚本（解包 system.img / 分区表 / ext4 结构）
sdk/                        SDK root（emulator + platform-tools + avd，不入库）
images/                     两套解压后的系统镜像（不入库）
config/lab.example.json     配置模板（复制为 lab.json 后按本机路径填写；lab.json 不入库）
docs/                       排查与参考项目笔记
```

## 快速上手

```powershell
# 环境、AVD、镜像、端口一把梭
python cli.py doctor

python cli.py emu status
python cli.py emu start --gui            # 带窗口；不加 --gui 为无头，适合自动化
python cli.py emu start --gui --wipe     # 擦除用户数据冷启动
python cli.py emu connect
python cli.py emu info
python cli.py emu shell "getprop ro.product.cpu.abilist"
python cli.py emu shot shot.png
python cli.py emu stop
```

### WinUI 前端

```powershell
cd app-winui
dotnet build LabWinUI.csproj -c Debug -r win-x64
# 产物：bin\Debug\net9.0-windows10.0.19041.0\win-x64\LabWinUI.exe
```

前端只对接 Emulator 后端，界面为左侧导航的九页工具箱：

| 页面 | 能力 |
|---|---|
| 首页 | 连接状态横幅、Android 版本 / ABI / 内存三卡、启动引擎 / 切换镜像 / 诊断快捷入口 |
| 实例 | 启动 · 停止 · 冷启动（wipe）· 清快照，AVD 属性表 |
| 应用管理 | 第三方 / 系统 / 全部筛选，安装 APK、启动、停止、清除数据、禁用启用、导出 APK、卸载 |
| 文件 | 目录浏览（可 Root）、推送 / 拉取 / 删除，双击进目录 |
| 终端 | 直接跑 `adb shell`，可切 `su -c`，四个常用命令一键填 |
| 截图 | 抓屏、复制到剪贴板、打开存档目录、预览 |
| 镜像 | A14 / A13 两套镜像卡片，显示 ABI 与 ARM 转译状态，一键「设为当前」（写 lab.json 并清快照） |
| 诊断 | 8 项彩色状态卡：emulator.exe / adb.exe / AVD 配置 / 镜像路径 / ARM 转译层 / 引擎进程 / adb 连接 / 端口 |
| 关于 | 版本与运行时信息、仓库链接、构建时信息、第三方依赖致谢 |

顶栏全局按钮「连接引擎」会在引擎未启动时带窗口拉起 AVD，再重试 `adb connect`；底部状态栏常驻设备串号、端口与连接灯。

## 🙏 致谢 ApkStart

本项目在镜像选型、启动参数语义、root 路线上大量参考了 **[ApkStart](https://github.com/RoutineMiku/apkstart)**（上游：`RoutineMiku/apkstart`，Gitee 镜像 `daily-miku/apkstart`，**MIT 协议**）。

ApkStart 是 Windows 上的安卓应用运行器，基于 Google Android Emulator + 自持 adb / 引擎 / 镜像。精读它的源码后，本项目借鉴了以下思路与结论（完整模块对照见 `docs/apkstart-reference.md`）：

- **镜像选型**：`google_apis_playstore` 标签的 x86_64 镜像是"既有 GMS 又带 ARM 转译"的少数组合，但版本要挑——API33 那批不带 native bridge，从 API34 起才稳定带 `libndk_translation.so`。
- **镜像文件在磁盘上 ≠ 当前模拟器开了翻译层**：复用旧快照拉起时 `abilist` 里没有 arm，必须作废旧快照重冷启动。本项目把这条落成了"换镜像前先删 snapshots"的固定流程。
- **快照语义**：有快照才传 `-snapshot`；无快照用 `-no-snapshot-load`（本次不加载、退出仍保存新快照）；不用 `-no-snapshot`；wipe 后必须作废旧快照。
- **root / Magisk 路线**：模拟器上不能刷 boot.img，走修补 ramdisk；补丁失效静默回退无 root 开机。
- **root 状态探测**：`which su` / `magisk -v` / `su -V` / `getprop ro.debuggable` 四条只读命令判定。
- **开机前诊断分级**：先出可读诊断，而不是启动后崩。

> 注：ApkStart 的 `emulator.exe` 专属参数不能直接照搬到别的引擎；可迁移的是思路与踩坑结论。再次感谢 ApkStart 作者开源了这份高质量参考实现。

## 实测已知坑

| 现象 | 结论 |
|---|---|
| 换镜像后一直卡引导 / 反复重启 | 旧 userdata 的 APEX 与新镜像不兼容，必须 `--wipe` |
| 换了 `sysdir` 但起来的还是旧系统 | AVD `config.ini` 的 `image.sysdir.1` 没跟着变；本项目 `_sync_sysdir()` 已自动处理 |
| `abilist` 里没有 `arm64-v8a` | 一是镜像本身不带（API33 r09 就是这样），二是从旧快照恢复；先删 snapshots 再验 |
| `adb root` 被拒 | Play 镜像是 user 构建，`ro.debuggable=0`；要 root 得换 `google_apis`（非 Play）tag 或走 Magisk ramdisk 补丁 |
| adb 设备 offline | 先等 `sys.boot_completed=1`（冷启动约 2 分钟） |
| 启动画面慢 | `-no-boot-anim` 已默认开；首次冷启动仍慢属正常 |

## 后续路线

- M2：adb 封装 + 脚本运行时（骨架完成；后续接 uiautomator2 做控件自动化）
- M3：快照/还原；root 定制（Play 镜像不可 root，需换 tag 或走 Magisk ramdisk 路线）；预装 APK

## 参考文档

- `docs/apkstart-reference.md`：ApkStart 源码对照笔记（模块映射、root 路线、参数踩坑、精读顺序）
- `docs/emulator-backend-notes.md`：官方 Emulator 后端落地与镜像校验
- `docs/celadon-build-feasibility.md`：Celadon/AOSP 本机编译可行性评估（未落地，存档）
