# WSA 后端接入笔记（M0 联调）

## 定位
WSA 是系统级外部后端：不建 qcow2、不拉 QEMU 进程，生命周期由 WsaClient /
WsaService 托管。控制层只通过固定 `127.0.0.1:58526` 走 adb，不经 InstanceManager。

## 已落地的控制层改动
- `config/lab.json`：新增 `wsa` 段（host/port/client/settings_deeplink/package）。
- `core/config.py`：`wsa` 属性读该段。
- `core/wsa.py`：`WsaBackend`，`running()` 进程探测、`restart()`、
  `open_developer_settings()`、`launch_package()`。
- `cli.py`：新增两级子命令 `wsa <sub>`：
  - `status` 子系统进程 + adb 端口状态
  - `connect` / `info` / `shell <cmd>` / `shot <out>` / `root`
  - `settings` 拉起开发者设置页
  - `restart` 重启子系统

## 当前卡点（2026-12-20）
- 子系统进程运行中（WsaClient / WsaService），但 `127.0.0.1:58526` 未监听，
  adb `not_found`。原因：WSA 设置里的 Developer mode 开关尚未打开。
- Windows 侧开发者模式已开：`HKLM\...\AppModelUnlock\AllowDevelopmentWithoutDevLicense=1`。
- `HKCU\Software\Microsoft\WSA` 仅有 `continuousTaskState=0`、
  `partiallyRunningTaskState=0x2`，无 developer/adb 值。
- 设置状态实际落在被运行中 WSA 独占锁定的 `Settings\settings.dat` 注册表 hive
  （`D:\WpSystem\...\Settings\settings.dat`，带 LOG1/LOG2），文件被另一进程占用，
  离线读取/改写需先完全停止 WSA 释放锁，且键名尚未探明；暂不硬改，避免损坏 hive。
- 深链已确认：`wsa-client://developer-settings` 被 `WsaSettings.exe` 认可；
  `WsaClient.exe` 参数含 `/deeplink /launch /restart /modify /shutdown`。
- 直接从项目目录跑 `WsaClient.exe /deeplink ...` 退出码 0xC0000135（缺 DLL）；
  改用协议激活 `Start-Process "wsa-client://developer-settings"` 可把 UWP
  设置页弹到桌面（ApplicationFrameHost + WsaClient 标题"开发者选项"）。
- GCU 桌面会话处于 CU_PAUSED，需用户显式恢复后才能读屏点击开关。

## 待办链路（开关打开后依次执行）
1. `python cli.py wsa connect`（或 `adb connect 127.0.0.1:58526`）
2. 首次连接弹"始终允许此计算机"授权框，勾选 Allow / 确定。
3. `python cli.py wsa info`：看 `sys.boot_completed=1`、`id` 是否 root。
4. root 验证：`python cli.py wsa shell "su -c id"`、`magisk -v`；
   本包为 MagiskOnWSA 移植包（含 `com.topjohnwu.magisk`），root 走 Magisk，
   生产 build 下 `adb root` 预期失败，属正常。

## 关键路径
- 包 FullName：`MicrosoftCorporationII.WindowsSubsystemForAndroid_2407.40000.4.0_x64__8wekyb3d8bbwe`
- 安装目录：`D:\WSA\WSA_2407.40000.4.0_x64\`
  - `WsaClient\WsaClient.exe`、根目录 `WsaSettings.exe`、`wslrelay.exe`
- 包数据：`%LOCALAPPDATA%\Packages\MicrosoftCorporationII.WindowsSubsystemForAndroid_8wekyb3d8bbwe`
  （符号链接到 `D:\WpSystem\S-1-5-21-...\...`）
- userdata：`LocalCache\userdata.2.vhdx`；metadata：`LocalCache\metadata.2.vhdx`

## 备注
- 5.1 下查 Appx 必须走 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <纯ASCII.ps1>`；
  pwsh 7 加载 Appx 模块会报 0x80131539。
- 脚本文件须纯 ASCII：内联中文/全角引号在 5.1 按 GBK 读 UTF-8 无 BOM 时会损坏引号。
