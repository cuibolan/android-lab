# 标准 Oracle VirtualBox 后端笔记（任务 #6）

## 目标
另装标准 Oracle VBox，自己挂 Android-x86 镜像做可定制后端，用 VBoxManage 接入控制层，
打通 adb 与 root。与 Androws（封闭模拟器）、WSA、QEMU 并列，后端可替换。

## 环境（2026-12-20）
- Win10 专业版 19045，i5-12400，RAM 15.7GB（可用约 6.8GB）
- Hyper-V/VMP/HYPERV 已启用，WSL2 已装（Stopped）。**保留 Hyper-V 共存**，VBox 自动走 NEM 执行引擎，
  未动系统、未重启。性能偏弱但可用。
- 工具：adb 系统版 `D:\Program Files\platform-tools\adb.exe`（37.0.3）

## VBox 安装
- 版本 7.2.22r175245，目录 `C:\Program Files\Oracle\VirtualBox`
- 安装包 `tools\VirtualBox-7.2.22-175245-Win.exe`，SHA256 `afd0ff16...f1713f`（已匹配）
- 可用下载源：南大镜像 `https://mirror.nju.edu.cn/virtualbox/7.2.22/`；官方 download.virtualbox.org
  主包整包数据流易 reset（HEAD/Range 通）。清华/中科大/北外/阿里云/华为云 403/404/SPA HTML。
- **静默安装参数**：`--silent -msiparams REBOOT=ReallySuppress`（不是 NSIS `/S`，不支持 `/D=` 目录）。
  误用 `/S` 类参数报 `VINF_GETOPT_NOT_OPTION`。需提权（Start-Process -Verb RunAs）。
- ExtPack 未装（USB2/3、VRDP、磁盘加密暂缺）。当前 NEM + 本地 GUI/headless 不强依赖。

## VM `android-x86-9`
- UUID `141fe6b7-a258-4906-9909-7648843ecb9d`
- 配置 `vbox-vms\android-x86-9\android-x86-9.vbox`；全局 machinefolder 指向 `vbox-vms`
- VDI `android-x86-9.vdi` 16384MB，挂 SATA(IntelAhci) 端口0设备0
- ISO `images\android-x86_64-9.0-r2.iso`（921MB，sha1 已校验），挂 IDE
- 基线参数：mem 2048 / cpus 2 / firmware bios / nic1 nat / nictype 82545EM(e1000) /
  audio off / mouse+keyboard ps2 / rtc-use-utc off / clipboard+dnd disabled / usb off / ostype Linux_64
- **端口转发**：宿主 `127.0.0.1:5556` → guest `5555`（与 Androws 5555 错开，避免并存冲突）

## 关键 VBoxManage 坑（7.2.22）
- 顶层 `natpf1` 子命令**已移除**，非法报 `Invalid command 'natpf1'`。
  - 静态规则（关机态）：`modifyvm <vm> --nat-pf1 "adb,tcp,127.0.0.1,5556,,5555"`
  - 运行时：`controlvm <vm> natpf1 "rule,..."`
- 同名规则不能直接覆盖（报 `A NAT rule of this name already exists`）。
  删除：`modifyvm <vm> --nat-pf1=delete=adb`（注意等号；`--nat-pf1 delete=adb` 解析失败）。
  若命令行删除仍失败，可直接改 `.vbox` XML 的 `<Forwarding ... hostport="5556"/>`（VM 关机态）。
- 参数名：`--rtc-use-utc off`（无 `--rtc-use-local-time`）；音频 `--audio-enabled off --audio-driver none`；
  USB 用 `--usb-xhci/ehci/ohci off`；拖放 `--drag-and-drop`（非 `--draganddrop`）。

## 安装过程（syslinux 菜单 → cfdisk → ext4 → GRUB → rw system）
1. 菜单选 `Installation`（方向键 + 回车）。
2. Choose Partition：磁盘未分区，按 `C`(Create/Modify partitions) 进入 cfdisk。
3. cfdisk：`New` → Primary → 全空间 17174MB → 勾 Bootable → `Write` → 输入 yes → `Quit`。
   - 菜单/按钮导航：`Tab` 在 OK/Cancel/列表间循环；列表项热键红色字母（C=Create/Modify, D=Detect）。
   - cfdisk 底部按钮：`New/Delete/Help/Maximize/Print/Quit/Type/Units/Write`，方向键移动焦点，回车触发；
     单键 W 报 Illegal command 时先把焦点移到按钮。
4. 回到分区列表选 `sda1` → 文件系统 `ext4` → Yes 确认格式化。
5. 装 GRUB：选 Yes（Skip 会导致硬盘不可引导）。
6. `/system` read-write：选 Yes（方便 root 调试/改系统分区）。
7. 安装完成选 `Run Android-x86`。

## 已验证
- 硬盘可引导：摘 ISO（IDE medium=none）、boot1=disk 后，GRUB 正常进入 Android 启动 logo。
- GUI：**显示控制器需 vboxvga**（vmsvga 下半屏黑/卡引导）；芯片组 piix3 可用。
  vboxvga 下欢迎向导（Hi there / START）渲染正常。
- SystemServer 已起来（logcat 见 AMS / CameraService / Netd / DnsDBS）。
- 控制层 CLI vbox 子命令已接通：status / connect / start / stop / info / shell / su / shot。

## 遗留卡点：adbd 一直 offline
- 现象：`adb connect 127.0.0.1:5556` 后 `adb devices` 恒为 `offline`；5556 宿主 TCP 可连（NAT 转发通）。
- guest 内：`adbd` running，netstat 监听 `:::5555`；`ro.adb.secure=1`，`ro.build.type=userdebug`；
  公钥已写入 `/data/misc/adb/adb_keys`（root 644）。
- 已排除：
  - 不是 adb 版本握手：Androws 自带 adb 33.0.2 连同样 offline。
  - 不是 NAT 转发：宿主 5556 TcpTestSucceeded=True。
  - 不是 Android 层没起来：SystemServer 已就绪到欢迎页。
- 待查方向：
  1. adbd 网络 transport 是否真正启用（Android-x86 默认偏 USB；需 `service.adb.tcp.port=5555` 持久化到
     default.prop / build.prop，重启 adbd 后验证）。
  2. adb_keys 的 SELinux 上下文是否正确（应为 `u:object_r:adb_keys_file:s0`）；Live CD 新建文件上下文可能不对。
  3. 未完成初始化向导前 adbd 可能保持 offline；先走完欢迎向导再复测。
  4. 对比更成熟镜像（Android 11/13 x86_64）是否同样 offline，定位是否本 ISO 兼容问题。

## root 现状
- Android-x86 控制台 `console:/ #` 提示符即 root（# 身份）。
- 与 Androws 的 Magisk root 不同；本镜像是否有可用 `su`、能否装 Magisk，待 adb 打通后实测。

## 控制层命令
- `python cli.py vbox status`   VM 列表 / 状态 / adb 状态
- `python cli.py vbox start <name> [--gui]`  启动（默认 headless）
- `python cli.py vbox stop <name> [--mode poweroff|savestate]`
- `python cli.py vbox connect`  连接 5556
- `python cli.py vbox info <name>`  VBox 信息 + adb 属性
- `python cli.py vbox shell <name> <cmd>`
- `python cli.py vbox su <name> <cmd>`
- `python cli.py vbox shot <name> <out>`
