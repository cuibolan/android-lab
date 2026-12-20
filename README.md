# android-lab

自研安卓靶机控制层 + 桌面前端。后端只写实例管理、adb 封装与脚本运行时（Python 标准库，零第三方依赖）；前端是 WinUI 3 控制台，直连 `adb.exe` / `emulator.exe`。系统镜像、运行时底座作为可替换后端，不捆绑在控制层里。

> 定位：给自己折腾 root、自动化脚本用的天天可用靶机，不做应用商店式图形壳。

## 目录结构

```
cli.py                      命令行入口（Python 标准库，无第三方依赖）
gui.py                      早期 Tkinter 控制台（已被 app-winui 取代，保留参考）
core/
  config.py                 读取 lab.json，路径与工具定位
  adb.py                    adb 命令封装（connect/root/su/shell/push/pull/shot）
  instance.py               QEMU 实例生命周期（建盘/启停/端口/加速器探测/参数拼装）
  emulator.py               官方 Android Emulator 后端（AVD + sys-img）
  androws.py                应用宝 Androws 外部后端封装
  vbox.py                   标准 Oracle VirtualBox 后端封装
  wsa.py                    WSA 外部后端封装
app-winui/                  WinUI 3 桌面前端（C# / XAML，net9.0-windows10.0.19041.0）
  Services/                 AdbClient / EmulatorBackend / LabConfig
  MainWindow.xaml(.cs)      单 Emulator 后端主窗口：状态 / 启停 / 连接 / 截图 / 属性表 / shell
runtime/
  task.py                   脚本任务注册、执行、日志
  scripts/                  自动化与探针脚本
config/lab.example.json     配置模板（复制为 lab.json 后按本机路径填写；lab.json 不入库）
docs/                       后端评估、排查与参考项目笔记
```

## 快速上手

### 后端 CLI

```powershell
# 环境与加速器诊断（工具路径 / WHPX 可用性 / 镜像校验）
python cli.py doctor

# 裸 QEMU 实例
python cli.py list
python cli.py create test1
python cli.py start test1 --cdrom      # 首次挂载 ISO 引导
python cli.py start test1 --headless   # 装完后硬盘启动，无头用于自动化
python cli.py info test1
python cli.py shell test1 "getprop sys.boot_completed"
python cli.py shot test1 shot.png
python cli.py stop test1
```

### 官方 Emulator 后端

```powershell
python cli.py emu status
python cli.py emu start --gui        # 带窗口；--headless 无头
python cli.py emu connect
python cli.py emu info
python cli.py emu shell "getprop ro.build.version.release"
python cli.py emu shot shot.png
python cli.py emu stop
```

### WinUI 前端

```powershell
cd app-winui
dotnet build LabWinUI.csproj -c Debug -r win-x64
# 产物：bin\Debug\net9.0-windows10.0.19041.0\win-x64\LabWinUI.exe
```

前端当前只对接官方 Emulator 后端：状态行、启动/停止/连接/截图/刷新、系统属性表、shell 命令执行与输出。

## 后端一览

| 后端 | 接入方式 | 现状 |
|---|---|---|
| 官方 Emulator | AVD + Google sys-img，`emulator.exe` 启动器 | Android 13 Play x86_64 (API33)，GMS 自带；无 ARM bridge；user 镜像默认无 root |
| Androws（应用宝） | 封闭模拟器，固定 `127.0.0.1:5555` | Android 13 x86_64 + ARM 转译，Magisk 31.1 root |
| VirtualBox | VBoxManage 管理 VM，NAT 端口转发 | Android-x86 9，adbd 链路排查中 |
| WSA | 外部子系统，只走 adb | 挂起 |
| 裸 QEMU | `qemu-system-x86_64` 自建实例 | 研究态 |

详见 `docs/` 下各后端笔记。

## 🙏 致谢 ApkStart

本项目在架构设计、启动参数语义、root 路线上大量参考了 **[ApkStart](https://github.com/RoutineMiku/apkstart)**（上游：`RoutineMiku/apkstart`，Gitee 镜像 `daily-miku/apkstart`，**MIT 协议**）。

ApkStart 是 Windows 上的安卓应用运行器，基于 Google Android Emulator + 自持 adb / 引擎 / 镜像。精读它的源码后，本项目借鉴了以下思路与结论（完整模块对照见 `docs/apkstart-reference.md`）：

- **后端抽象与能力位**：把"安卓从哪来"抽成接口，adb serial / 画面窗口 / 启停三件事，各后端实现各自能力位；后端适配层与引擎主流程解耦。
- **快照语义**：有快照才传 `-snapshot`；无快照用 `-no-snapshot-load`（本次不加载、退出仍保存新快照）；不用 `-no-snapshot`；wipe 与 Magisk ramdisk 变更后必须作废旧快照重冷启动。
- **root / Magisk 路线**：模拟器上不能刷 boot.img，走修补 ramdisk；模块只做发现 / 校验 / 生成参数 / 状态探测，不自动下载 Magisk 二进制、不改写用户镜像，补丁失效静默回退无 root 开机。
- **root 状态探测**：`which su` / `magisk -v` / `su -V` / `getprop ro.debuggable` 四条只读命令判定。
- **开机前诊断分级**：先出可读诊断，而不是启动后崩；以及不主动接管第三方模拟器的取舍。
- **网络与加速器基线**：用户态 NAT 不限速（`-netdelay none -netspeed full`）、国内公共 DNS、WHPX 优先 TCG 回退、GPU 后端按加速器与版本选择。

> 注：ApkStart 的 `emulator.exe` 专属参数不能直接照搬到裸 QEMU；可迁移的是思路与踩坑结论，参数需按对应引擎重新翻译。再次感谢 ApkStart 作者开源了这份高质量参考实现。

## 实测已知坑（2026-12-20）

| 现象 | 结论 |
|---|---|
| q35 + whpx 崩溃 `VP exit code 4` | 机器类型用 `pc`（i440fx） |
| whpx 引导菜单键盘失灵 | `--accel tcg` 兜底；或在实例内通过 adb 操作，不依赖引导菜单 |
| 显卡花屏/黑屏 | 切换 `--vga std` 对比 |
| adb 设备 offline | 先等 `sys.boot_completed=1`；新版 adb 与老镜像协议可能不匹配 |
| ISO 路径含空格 | 控制层用参数列表传参，不经 shell，安全 |

## 后续路线

- M1：实例管理器（建盘/启停/端口/元数据/加速器探测）✅
- M2：adb 封装 + 脚本运行时（骨架完成；后续接 uiautomator2 做控件自动化）
- M3：快照/还原；Magisk 模块与只读分区定制；预装 APK
- 后端可替换：Androws / WSA / Android-x86 / BlissOS / Celadon 预编译镜像，控制层不变

## 参考文档

- `docs/apkstart-reference.md`：ApkStart 源码对照笔记（模块映射、root 路线、参数踩坑、精读顺序）
- `docs/emulator-backend-notes.md`：官方 Emulator 后端落地与镜像校验
- `docs/androws-backend-notes.md`：Androws 后端实测
- `docs/vbox-backend-notes.md`：VirtualBox 后端
- `docs/wsa-setup-notes.md`：WSA 链路
- `docs/celadon-build-feasibility.md`：Celadon/AOSP 本机编译可行性评估
- `docs/vmdk-probe-notes.md`：裸 QEMU 镜像探针记录
