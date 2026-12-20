# 应用宝电脑版（Androws）后端笔记（M0 联调通过）

## 定位
腾讯应用宝 PC 版，封闭模拟器。底座为 `AndrowsBox`（VirtualBox 改造：
VBoxC/VBoxDD/VBoxVMM/VBoxRT、VBoxNetDHCP/NAT、vbox-img）。作为当前主力靶机后端，
固定 TCP adb，不经 QEMU 实例生命周期。

## 实测环境（2026-12-20）
- Android 13，`ro.build.type=user`（生产 user build）
- ABI：`x86_64,arm64-v8a,x86,armeabi-v7a,armeabi`（带 ARM/arm64 转译，可跑 ARM 应用）
- model `AOSP on Intel Platform`，manufacturer Intel，brand SAMSUNG（伪装机型号）
- `sys.boot_completed=1`，SELinux `Enforcing`
- **Magisk 31.1**（versionCode 31100），包 `com.topjohnwu.magisk`
  - su：`/vendor/bin/su -> ./magisk`
  - `su -c id` = `uid=0(root) gid=0(root) context=u:r:magisk:s0`
- 已装应用 102 个

## adb 连接
- 标准 adb 端口：`127.0.0.1:5555`（Androws.exe 监听 0.0.0.0:5555）
- 另有本地通道 `emulator-5554`，与 5555 指向同一 guest，命令需带 `-s` 区分
- 内部控制端口（非 adb）：5283 / 5284（127.0.0.1）、15118（0.0.0.0）、13900/25120/64972/65095（Store）
- 自带 adb：`Application\5.10.8100.6910\adb.exe`（1.0.41 / 33.0.2）
- 系统 platform-tools adb（37.0.3）可直接连；两者共用 5037 daemon，协议兼容。控制层默认用系统 adb.exe。

## 进程
`Androws.exe`（主进程/5555）、`AndrowsVm.exe`（VM）、`AndrowsSvr.exe`（服务，Session 0）、
`ginkgo.exe`、`AndrowsStore.exe`（界面）、`AndrowsAssistant.exe`、`AndrowsDlSvr.exe`。

## 启动入口
`E:\Program Files\Tencent\Androws\Application\AndrowsLauncher.exe`
参数：`--from "4" --launch-proc-name "AndrowsStore.exe"`（开始菜单快捷方式解析得到）

## 控制层命令（cli.py）
- `python cli.py androws status`  进程/adb 状态/当前身份
- `python cli.py androws connect` 连接 5555
- `python cli.py androws info`    系统属性 + shell id + root id
- `python cli.py androws shell <cmd>`  普通 shell
- `python cli.py androws su <cmd>`     Magisk root 命令（`su -c`）
- `python cli.py androws shot <out>`   截屏
- `python cli.py androws launch`       拉起模拟器

配置：`config/lab.json -> androws`（host/port/serial/launcher/launch_args/processes/adb_exe）。

## 关键路径
- 安装根：`E:\Program Files\Tencent\Androws\`
  - `Application\5.10.8100.6910\`（主程序、adb、AndrowsBox 底座）
  - `Image\data.vhd`（13.5GB 系统/用户盘）、`swap.vhd`
- 运行数据：`E:\Program Files\Tencent\AndrowsData\app\`
  - `logs\logcatd*.log`（Android logcat 落盘）、`logs\serial_*.log`（内核/串口日志）
- Roaming 配置：`%APPDATA%\Tencent\Androws\`（cef、db、config 证书链）

## 踩坑记录
- 首次 `adb devices` 两台均 `offline`：VM 尚未就绪，等待约 20s 后重连即 `device`；
  offline 不是认证问题，先看启动进度。
- 进程探测：`processes` 配置项已是完整映像名（含 `.exe`），代码不得再拼 `.exe`，
  否则匹配成 `Androws.exe.exe` 导致误判未运行。
- user build 下 `adb root` 预期失败；root 一律走 Magisk `su -c`。
- 日志里 adbd 以 `host-20` 等内部 transport 名出现，走 wormhole/vsock 私有通道，
  宿主侧再由 Androws.exe 转发到 5555。

## 后续（M3）
- 快照/还原：data.vhd 是封闭格式，优先研究 adb 层备份（应用/数据/ Magisk 模块），
  不直接改 vhd。
- root 定制：Magisk 模块、hide、权限/只读分区挂载，均经 `androws su` 落地。
