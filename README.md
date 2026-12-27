# AndroidLab 引擎工具箱

**Windows 上的安卓实验台。** 一个零依赖的 Python 控制层 + 一个 WinUI 3 工具箱，把官方 Android Emulator 包成能天天用的靶机：起停、快照、装 APK、传文件、跑 shell、切镜像、一键截图，全部有 GUI，也全部有 CLI。

[![ci](https://github.com/cuibolan/android-lab/actions/workflows/ci.yml/badge.svg)](https://github.com/cuibolan/android-lab/actions/workflows/ci.yml)
[![release](https://img.shields.io/github/v/release/cuibolan/android-lab?include_prereleases&sort=semver)](https://github.com/cuibolan/android-lab/releases)
[![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

<sub>AndroidLab is a Windows Android lab console: a dependency-free Python control layer plus a WinUI 3 toolbox wrapping the official Android Emulator. GUI and CLI share the same backend. Windows x64 only.</sub>

**[下载 Release 产物](https://github.com/cuibolan/android-lab/releases/latest)**：便携 zip（解压即用）或 Inno 安装包（装到用户目录，可建开始菜单/桌面快捷方式），均自带 .NET 9 与 Windows App SDK 运行时 · [5 分钟跑起来](#5-分钟跑起来) · [命令行](#命令行)

![首页](docs/screenshots/home.jpg)

## 这是什么

- **给自己的靶机**：折腾 root、跑自动化脚本、验证 APK 兼容性，而不是给小白用的应用商店壳。
- **只维护一个后端**：官方 `emulator.exe` + Google `sys-img`。QEMU 裸跑、VirtualBox、WSA、厂商方案都试过，见[已知坑](#已知坑)，最后都不如官方这套省心。
- **镜像只留两套**，一用一对照：

| key | API | tag | ARM 转译 | 用途 |
|---|---|---|---|---|
| `a14` | 34 | `google_apis_playstore` r14 | ✅ `libndk_translation.so`<br>`abilist=x86_64,arm64-v8a` | 默认工作镜像，可直接装 ARM-only APK |
| `a13` | 33 | `google_apis_playstore` r09 | ❌ `abilist=x86_64`<br>镜像内 `native.bridge=0` | 对照镜像，跑不了 ARM-only 应用 |

## 这不是

- 不是 BlueStacks / MuMu 那类面向游戏玩家的模拟器，没有多开管理、键位映射、防检测。
- **不分发**任何镜像、`system.img`、GApps、`libndk_translation.so`。仓库只有代码，镜像由 `emu provision` 从 Google 官方源下载，落在本机 `images/`（已 gitignore）。
- 不提供绕过应用风控/反作弊的能力。

## 界面

工具箱式九页，左侧导航 + 顶栏「连接引擎」+ 底部状态栏（设备串号、端口、连接灯）。

| 应用管理 | 镜像 |
|---|---|
| ![应用管理](docs/screenshots/apps.jpg) | ![镜像](docs/screenshots/images.jpg) |
| 第三方/系统筛选、安装 APK、启停、清数据、禁用启用、导出 APK、卸载 | 顶部「运行环境」卡显示引擎与 AVD 状态；A14/A13 卡片一键「设为当前」并清快照 |

| 诊断 | 关于 |
|---|---|
| ![诊断](docs/screenshots/diag.jpg) | ![关于](docs/screenshots/about.jpg) |
| 8 项彩色状态卡：emulator / adb / AVD 配置 / 镜像路径 / ARM 转译 / 引擎进程 / adb 连接 / 端口 | 版本与运行时信息、构建时信息、第三方依赖致谢 |

其余四页：**实例**（启停、wipe、清快照）、**文件**（浏览/推送/拉取/删除/共享目录，可 Root）、**终端**（直跑 `adb shell`，可切 `su -c`）、**截图**（抓屏、复制、预览）。

## 5 分钟跑起来

**0. 前置**：Windows 10/11 x64。SDK 里的 `emulator` 与 `platform-tools` 可以交给下一条命令自己拉，也可以直接用你已装 Android Studio 的那份。**AVD 不用自己建**——`lab1` 的两份配置（`lab1.ini` + `lab1.avd/config.ini`）内置在 `config/avd/` 里，第一次启动时按模板渲染，不需要打开 Android Studio 的 Device Manager。

**1. 拿代码**

```powershell
git clone https://github.com/cuibolan/android-lab
cd android-lab
copy config\lab.example.json config\lab.json
```

**2. 拉 SDK 组件**（可选，已装 Android Studio 就跳过）

```powershell
python cli.py emu fetch-sdk          # 有 Java 走 sdkmanager，没有就直下 zip
python cli.py emu fetch-sdk --direct # 强制直下：emulator + platform-tools 两个 zip，不需要 JDK
```

`sdkmanager` 路线会自动 `--licenses` 全接受，再 `install emulator platform-tools`，产物落进项目的 `sdk/`，完全不碰你系统里的 Android Studio 环境。

**3. 改配置**

```powershell
notepad config\lab.json   # 只改 sdk_root 与 adb.exe 两处路径
```

**4. 拉镜像**（约 3 GB，直连 `dl.google.com`，部分网络需要代理）

```powershell
python cli.py emu provision a14 --set
```

**5. 开起来**

```powershell
python cli.py doctor          # 体检：工具、AVD、镜像、端口
python cli.py emu start --gui # 首次建议加 --wipe
python cli.py emu info        # 看 abilist 是不是 x86_64,arm64-v8a
```

`start` 会做三件前置检查：`emulator.exe` 在不在、AVD 在不在（不在就按 `config/avd/*.tmpl` 现渲染一份）、`config.ini` 的 `image.sysdir.1` 是否与 `lab.json` 一致（不一致就改写）。所以从 clone 到看见桌面，中间没有一步需要点鼠标。

**或者只用 GUI**：从 [Release](https://github.com/cuibolan/android-lab/releases/latest) 下载便携 zip（解压运行 `LabWinUI.exe`）或安装包（Inno Setup，装到用户目录），启动后点顶栏「连接引擎」。安装包仅打包 GUI；Python CLI、SDK、镜像不随包。

## 切换镜像

```powershell
python cli.py emu stop
python cli.py emu provision a13 --set        # 写 lab.json 的 emulator.sysdir
Remove-Item sdk\avd\lab1.avd\snapshots -Recurse -Force   # 换镜像必须删快照
python cli.py emu start --gui --wipe
```

`emulator.exe` 只认 AVD `config.ini` 里的 `image.sysdir.1`，不读 `lab.json`。控制层每次 `start` 会先同步，两边不一致时输出里会提示。

## 共享目录

主机 `shared/`（可用 `lab.json` 的 `emulator.shared_dir` 改路径）与设备 `/sdcard/shared/` 之间双向交换文件：

- `python cli.py emu shared push`：把主机目录内容推到设备；`pull`：把设备目录内容拉回主机。
- WinUI「文件」页有同款按钮：推送到设备 / 从设备拉回 / 打开主机目录。
- 基于 `adb push/pull` 递归复制，**是手动同步，不是实时挂载**——改动一侧后要执行一次同步才会到另一侧。官方 Android Emulator 没有 VirtualBox 那种宿主机目录直挂 guest 的共享目录机制。
- 目录复制走 `<dir>/.` 形式，避免在另一侧套出嵌套子目录；`shared/` 已 gitignore，不入库。

## 运行参数（内存 / 图形 / Vulkan）

`lab.json` 的 `emulator` 段可调三项，设备页与 CLI 都能改：

- **内存 RAM** `memory_mb`：2048 / 4096 / 6144 / 8192（2/4/6/8 GB），对应 `-memory`。
- **图形档位** `gpu`：`host`=高性能（主机 GPU 硬件加速）；`swangle`=节能（SwiftShader 软件渲染，兜底）。对应 `-gpu`。
- **Vulkan** `vulkan`：`off`=关闭 guest Vulkan HAL（默认）；`on`=启用，对应 `-feature Vulkan`。Vulkan 后端随当前 gpu 模式：host 走主机 GPU，swangle 走软件 ICD。

CLI 可临时覆盖（优先于 lab.json，**不写回文件**）：

```powershell
python cli.py emu start --gui --memory-mb 6144 --gpu host --vulkan on
```

WinUI「实例」页的「运行参数」卡片选好档位后点「保存并写入配置」；改动需**重启实例**后生效。

## Root（KernelSU/FinaSU）

Play 镜像都是 user 构建（`ro.debuggable=0`），`adb root` / `su` 直接不可用。这里的 root 走上游 **LKM（可加载内核模块）方案**修补 ramdisk，不替换内核、不刷 `boot.img`。

本项目只做**薄编排**，不重写补丁逻辑：

- 首次运行时把上游编排脚本 `avd-ksu.py` 按 release tag 缓存到 `tools/avd-root/<tag>/`（`tools/` 已 gitignore，**不进仓库、不进 Release zip**）；
- `patch` 前由本层把所需资产（`.ko` / `ksud` / `ksuinit` / targets 表 / 校验和）按 tag 预取到 `tools/avd-root/assets/<version>/`，再以 `--assets-dir` 传给上游；上游在本地目录模式下直接读文件，不再回连大列表 API；
- 之后以子进程调用该脚本；ramdisk 补丁、SHA256 校验都由上游完成；
- 上游的 `.ko` / `ksud` / `ksuinit` / Manager APK 等产物在运行时按需下载到本地缓存，本仓库不内置、不重分发。

**版本与缓存**：默认拉最新非 prerelease；`--version vX.Y.Z`（或 lab.json `root.version`）可锁定版本。本地已有缓存则直接复用，`--force` 强制重取脚本与资产。变体/版本也可写进 `lab.json` 的 `root` 段，命令行参数优先。

**启动与预校验**：

- `root start` 自动追加 `--cold`（冷启动，不加载旧 Quick Boot 快照），保证补丁 ramdisk 生效；普通 `emu start` 与 GUI 启动同样默认不加载旧快照。
- `patch` 前会比对当前镜像内核与缓存 targets 表；失配提前告警（建议 `--force` 重取资产），只提示、不阻断流程。
- 脚本/资产/APK 已缓存时不联网；联网拉取会自动探测本机可用代理（环境变量 > Windows 注册表代理 > 常见本地端口）。探测不到代理或下载超时/失败时不会静默卡死：会输出对应 release 页面链接和手动放置目录，可在浏览器下载后放入该缓存目录，重跑即复用、无需 `--force`。

### 变体（`--variant`，默认 `finasu`）

| 变体 | 说明 | 管理器来源 |
|---|---|---|
| `finasu` | FinaSU，默认首选，stable | 外部仓库 `LyraVoid/FinaSU` 同版本 release |
| `kernelsu` | KernelSU 官方 | 外部仓库 `tiann/KernelSU` 同版本 release |
| `kernelsu-next` | KernelSU-Next | 外部仓库 `KernelSU-Next/KernelSU-Next` 同版本 release（自动排除 spoofed 包） |
| `kernelsu-next-susfs` | KernelSU-Next + SUSFS | 随 MultiSU 自身 root release 附带的 Next 管理器 |
| `bakasu` | BakaSU（prerelease） | 随 MultiSU 自身 root release 附带的 BakaSU 管理器（优先 x86_64 包） |

### 常用命令

```powershell
python cli.py emu root list            # 列出本机 AVD、内核与 ramdisk 状态
python cli.py emu root status          # 当前 root / ramdisk 状态
python cli.py emu root patch           # 按当前镜像内核打补丁（自动补 --variant/--version/--avd）
python cli.py emu root restore         # 还原 stock ramdisk
python cli.py emu root start           # 带补丁 ramdisk 启动 AVD
python cli.py emu root manager         # 下载并安装对应变体管理器 APK 到设备
python cli.py emu root --variant kernelsu-next --version v3.4.2 status   # 指定变体 / 版本
python cli.py emu root --force patch    # 强制重新拉取上游脚本与资产后再补丁
python cli.py emu root --no-allow-shell patch   # 不允许 shell 升 root（默认允许，adb su 才可用）
```

`patch` 默认带 `--allow-shell`（允许 adb shell 升到 root，否则 LKM 虽加载、`su` 却不可用）；需要时用 `--no-allow-shell` 关闭。`manager` 为本层动作（不透传上游）：把对应变体管理器 APK 运行时下载到 `tools/avd-root/managers/<version>/` 再 `adb install -r`。五个变体均已接入：FinaSU / KernelSU / KernelSU-Next 取自各自外部仓库同版本 release，SUSFS / BakaSU 取自 MultiSU 当前 root release 附带的 APK；挑选时自动排除 spoofed 包与 arm64/armv7/riscv/wear 等非 x86_64 包，优先 x86_64、其次 universal。APK 不入库、不进 Release zip。上游其余子命令（`ksud` / `susfs` 等）与参数透传；`--variant` / `--version` / `--force` / `--no-allow-shell` 由本层解析，不会再传给上游。变体/版本缺省时取 `lab.json` 的 `root` 段，再回落默认 `finasu` / 最新 stable。WinUI 工具箱的「Root」页提供同款操作入口：变体下拉、版本号锁定（留空=最新 stable）、「强制重取资产」「允许 shell 升 root」开关，以及「冷启动引擎」按钮（对应 `root start`）。

**管理器激活时序（必要）**：`manager` 子命令只负责下载并安装 APK；装上后还需在带窗口的界面里**打开一次管理器**（FinaSU 显示 Working），由它把 `/data/adb/ksud` 落地并完成授权；随后**冷启动第二次**，`su` 才持久可用。无头/仅装 APK 而不打开管理器时，ksud 不会激活，表现为 `su: not found`。已在 a14（API34 r14）与 a13（API33 r09）上用 FinaSU v1.8.0 实测：两次冷启动后 `su -c id` 返回 `uid=0(root) gid=0(root) context=u:r:ksu:s0`。

> 上游仓库：[`imkamaran/avd-kernelsu-x86_64-MultiSU`](https://github.com/imkamaran/avd-kernelsu-x86_64-MultiSU)。补丁是否成功取决于镜像内核与上游目标表是否匹配；两套镜像的对应关系见 `core/avd_root.py` 的 `TARGET_BY_API`（a14 → `a14-api34-6.1`，a13 → `a13-api33-5.15`）。

### 为什么不走 Magisk ramdisk 补丁

官方模拟器（Google APIs / Play x86_64）上，Magisk 修补 ramdisk / boot 镜像在多个版本上报错，上游 issue 已记录：

| 现象 | 受影响版本 | 环境 | 出处 |
|---|---|---|---|
| `! Unsupported/Unknown image format`，安装失败 | v29.0、v27.0 | API 34 / API 33 Google APIs x86_64 模拟器（Pixel 4 镜像） | [topjohnwu/Magisk#9101](https://github.com/topjohnwu/Magisk/issues/9101) |
| 误判 `Ramdisk: No`，写 `magisk_patched.img` 失败 | v27.1+（含 v28.1）；v27.0 正常 | MEmu Android 12 x86_64（特定模拟器/环境） | [#8816](https://github.com/topjohnwu/Magisk/issues/8816)、[#8819](https://github.com/topjohnwu/Magisk/issues/8819) |

- **镜像格式报错的归因**：当 boot 镜像只含 header + ramdisk、文件未按页对齐时，`magiskboot` 解析偏移对齐后会越过文件尾，被越界断言中止（见 [#7733](https://github.com/topjohnwu/Magisk/issues/7733)，相关 commit `c97ab690`，26.1 之后引入的检查）；模拟器 ramdisk 体积小、对齐方式与真机 `boot.img` 不同，容易踩到。即便是 v27.0，在 API 34 模拟器上也未能幸免。
- **Ramdisk 检测误判是环境相关**：同一台 MEmu 上 v28.1 在 Android 9 可正常识别 `Ramdisk: Yes`，仅 Android 12 失败；并非所有 x86_64 模拟器都复现。
- 综合来看，Magisk 在 x86_64 模拟器上的兼容性随版本 / 环境波动较大，不作为本项目的 root 路线；这里改走上游 LKM（KernelSU / FinaSU）方案。

## 命令行

| 命令 | 作用 |
|---|---|
| `python cli.py doctor` | 环境、AVD、镜像、端口一体诊断 |
| `python cli.py emu fetch-sdk [--direct\|--sdkmanager] [--dry-run]` | 拉 emulator + platform-tools 到项目 sdk/ |
| `python cli.py emu provision <key> [--set] [--all] [--dry-run]` | 下载并解压官方 sys-img |
| `python cli.py emu status` | 后端与 adb 状态 |
| `python cli.py emu start [--gui] [--wipe]` | 启动 AVD（默认无头） |
| `python cli.py emu stop` | 停止（先 `emu kill`，再 taskkill 兜底） |
| `python cli.py emu connect` / `info` | `adb connect` / 读系统属性 |
| `python cli.py emu shell <cmd>` / `su <cmd>` | 实例内执行 |
| `python cli.py emu root [--variant …] [--version …] [--force] <子命令> …` | 编排上游 KernelSU/FinaSU 工具；`manager` 下载安装管理器 APK，见 Root 小节 |
| `python cli.py emu shot <out.png>` | 截屏 |
| `python cli.py emu shared push\|pull` | 共享目录双向同步：主机 `shared/` ↔ 设备 `/sdcard/shared/`（push=主机→设备，pull=设备→主机） |

## 目录结构

```
cli.py                      命令行入口（Python 标准库，零第三方依赖）
core/
  config.py                 读取 lab.json，路径与工具定位
  adb.py                    adb 封装（connect/root/su/shell/install/push/pull/shot）
  emulator.py               官方 Emulator 后端（AVD 生命周期 + sysdir 同步）
  avd.py                    AVD 物化：config/avd/*.tmpl → sdk/avd/lab1.{ini,avd}
  images.py                 sys-img 直链推断、下载、解压、build.prop 校验
  avd_root.py               root 编排：按需缓存上游 avd-ksu.py 与资产、管理器 APK，子进程调用（LKM 方案）
  sdk.py                    emulator / platform-tools 获取（sdkmanager 或直下 zip）
app-winui/                  WinUI 3 桌面前端（C# / XAML，net9.0-windows10.0.19041.0）
  Services/                 AdbClient / EmulatorBackend / LabConfig / AvdProvisioner / AppState / CliRunner
  Pages/                    十页：首页 / 实例 / 应用管理 / 文件 / 终端 / 截图 / 镜像 / Root / 诊断 / 关于
  MainWindow.xaml(.cs)      NavigationView 骨架 + 顶栏 + 状态栏
runtime/                    脚本任务与探针脚本
sdk/                        SDK root（不入库）
images/                     解压后的系统镜像（不入库）
config/avd/                 AVD 模板：avd.ini.tmpl + config.ini.tmpl（占位符渲染）
config/lab.example.json     配置模板（复制为 lab.json；lab.json 不入库）
docs/                       排查笔记、截图、ApkStart 源码对照
```

## 已知坑

| 现象 | 结论 |
|---|---|
| `PANIC: Unknown AVD name [lab1]` | AVD 没创建；本项目 `start` 会按 `config/avd/*.tmpl` 自动物化，不用先有 Device Manager |
| 换镜像后一直卡引导 / 反复重启 | 旧 userdata 的 APEX 与新镜像不兼容，必须 `--wipe` |
| 换了 `sysdir` 但起来的还是旧系统 | AVD `config.ini` 的 `image.sysdir.1` 没跟着变；本项目 `start` 会自动同步 |
| `abilist` 里没有 `arm64-v8a` | 一是镜像本身不带（API33 r09 就是这样），二是从旧快照恢复；先删 snapshots 再验 |
| `adb root` 被拒 | Play 镜像是 user 构建，`ro.debuggable=0`；要 root 需换 `google_apis`（非 Play）tag，或走本项目的 LKM 方案。Magisk ramdisk 补丁在 x86_64 模拟器上有版本兼容问题，见上文「为什么不走 Magisk ramdisk 补丁」 |
| adb 设备 offline | 先等 `sys.boot_completed=1`（冷启动约 2 分钟） |
| 设置里提示「网络受限 / 无互联网」 | 模拟器无 IPv6 出站，而 `www.google.com` 的 AAAA 解析出无效 v6 地址，HTTPS/fallback 探测超时被判部分连通；HTTP（gstatic 204）其实正常。`start` 开机后会自动把 HTTPS/fallback 探测端点改到纯 v4 的 gstatic 204（需 root，无 root 镜像跳过）；`--wipe` 或新建 AVD 后设置随 userdata 重算，由下次启动自动重写 |
| 引导动画慢 | `-no-boot-anim` 已默认开；首次冷启动仍慢属正常 |
| WinUI 窗口里 emoji 是灰的 | Win10 19045 上 Segoe UI Emoji 不出彩色，改用 `SymbolIcon` 或自绘文本 |

## 🙏 致谢 ApkStart

本项目在镜像选型、启动参数语义、root 路线上大量参考了 **[ApkStart](https://github.com/RoutineMiku/apkstart)**（上游 `RoutineMiku/apkstart`，Gitee 镜像 `daily-miku/apkstart`，**MIT 协议**）。

ApkStart 是 Windows 上的安卓应用运行器，基于 Google Android Emulator + 自持 adb / 引擎 / 镜像，是我见过把「官方引擎包成可用工具」这件事做得最扎实的参考实现。精读它的源码后，本项目借鉴了这些思路与结论（完整模块对照见 `docs/apkstart-reference.md`）：

- **镜像选型**：`google_apis_playstore` 的 x86_64 镜像是"既有 GMS 又带 ARM 转译"的少数组合，但版本要挑——API33 那批不带 native bridge，从 API34 起才稳定带 `libndk_translation.so`。
- **镜像文件在磁盘上 ≠ 当前模拟器开了翻译层**：复用旧快照拉起时 `abilist` 里没有 arm，必须作废旧快照重冷启动。本项目把这条落成了"换镜像前先删 snapshots"的固定流程。
- **快照语义**：有快照才传 `-snapshot`；无快照用 `-no-snapshot-load`（本次不加载、退出仍保存）；不用 `-no-snapshot`；wipe 后必须作废旧快照。
- **root / Magisk 路线**：模拟器上不能刷 `boot.img`，走修补 ramdisk；补丁失效会静默回退无 root 开机。
- **root 状态探测**：`which su` / `magisk -v` / `su -V` / `getprop ro.debuggable` 四条只读命令判定。
- **开机前诊断分级**：先出可读诊断，而不是启动后崩——这也是本项目「诊断」页的原型。

> ApkStart 的 `emulator.exe` 专属参数不能直接照搬到别的引擎；可迁移的是思路与踩坑结论。再次感谢作者开源了这份高质量参考实现。

## License

[MIT](LICENSE)，只覆盖本仓库的代码。第三方与上游项目的血缘、许可证分层与接入方式见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。

- **不分发第三方产物**：Android / Google APIs / Google Play 系统镜像、`emulator`、`platform-tools` 都是 Google 的产物，由使用者自行下载、受其条款约束，仓库里没有任何二进制。
- **root 上游工具的许可分层**：`avd-ksu.py` 编排脚本及其文档为 Apache-2.0；上游补丁文件与内核模块（`.ko`）为 GPL-2.0-only；`ksud` / `ksuinit` 为 GPL-3.0-or-later；管理器 APK 为 GPL-3.0，运行时从 FinaSU（[`LyraVoid/FinaSU`](https://github.com/LyraVoid/FinaSU)）、KernelSU（[`tiann/KernelSU`](https://github.com/tiann/KernelSU)）、KernelSU-Next（[`KernelSU-Next/KernelSU-Next`](https://github.com/KernelSU-Next/KernelSU-Next)）、BakaSU（[`Baka-SU/BakaSU`](https://github.com/Baka-SU/BakaSU)）对应 Release 下载。本仓库以「子进程调用、运行时按需下载缓存」的方式接入，不把这些 GPL 产物内置进源码或 Release 包；具体以其上游仓库 LICENSE 为准。
- **商标**：Android 机器人形象是 Google LLC 的商标，本项目图标为原创绘制，与 Google 无隶属或背书关系。
- **用途**：仅供本机测试、开发与学习，不支持绕过应用风控、反作弊或版权保护。
- **许可**：`fetch-sdk` 的 `sdkmanager` 路线会自动接受 Google SDK 的 license（`--licenses` 全 y）。执行该命令即视为你同意对应条款；不想授权就用 `--direct`，它只下载两个 zip，不签署任何东西。
