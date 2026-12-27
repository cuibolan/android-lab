# 官方 Android Emulator 后端（Android 13 Play x86_64）

## 定位
与 Androws / WSA / VBox / 裸 QEMU 并列的可替换后端。系统镜像用 Google 官方
sys-img，运行时用官方 Android Emulator（QEMU 启动器）；自研控制层只做实例/
adb/脚本封装，镜像本身可替换。

## 镜像（已下载并校验）
- 名称：Android 13 (API 33) Google Play x86_64，revision r09
- 下载：`https://dl.google.com/android/repository/sys-img/google_apis_playstore/x86_64-33_r09.zip`
- 大小：1,670,173,438 字节（约 1.56GB）
- SHA1：`2ce85ed6dcabd321442059c1267cc5376e22e046`（已 MATCH）
- 压缩包：`images\x86_64-33_r09.zip`
- 解压目录（sysdir）：`images\sysimg-33-r09\x86_64\`

### 镜像内文件
| 文件 | 大小 | 说明 |
|------|------|------|
| kernel-ranchu | 23.6MB | QEMU/ranchu 平台内核，非 ISO 内核 |
| ramdisk.img | 1.5MB | 初始化 ramdisk（Magisk patch 对象） |
| system.img | 3.27GB | Android 13 + GMS，ext4 |
| vendor.img | 101.7MB | 厂商分区 |
| userdata.img | 1MB | 全零占位，真实 data 由 emulator 初始化 |
| encryptionkey.img | 18.9MB | 加密密钥 |
| build.prop / source.properties / advancedFeatures.ini | — | 镜像属性与特性 |

> 注意：sys-img 不是 ISO。标准 VBox BIOS 无法直接加载 kernel-ranchu +
> ramdisk.img 引导；只能由 Android Emulator 或裸 QEMU 按 ranchu 机器模型挂载。

## 运行时 SDK
- SDK root：`sdk\`
  - `sdk\emulator\emulator.exe`（37.3.8.0，build 16847572），含 qemu-img.exe / netsimd / bin64
  - `sdk\platform-tools\adb.exe`（37.0.3）+ AdbWinApi.dll / AdbWinUsbApi.dll / mke2fs
  - `sdk\avd\`（ANDROID_AVD_HOME）：AVD 数据与日志
- emulator 包：`tools\emulator.zip`（460,797,045 字节），来源
  `https://dl.google.com/android/repository/emulator-windows_x64-16847572.zip`
- 环境变量（后端 `_env()` 自动注入）：ANDROID_SDK_ROOT / ANDROID_HOME / ANDROID_AVD_HOME

## AVD
- AVD 名：`lab1`
- 顶层：`sdk\avd\lab1.ini`（path / target=android-33）
- 配置：`sdk\avd\lab1.avd\config.ini`
  - abi.type=x86_64，hw.cpu.arch=x86_64，2 核，2048MB，heap 256
  - image.sysdir.1 指向解压 sysdir
  - gpu=swangle（软件渲染兜底），hw.wifi=yes，PlayStore.enabled=yes
  - 1080x1920 @420dpi，无传感器/相机/GPS/麦克风
- 端口：控制台 5560，adb 5561（adb 端口 = 控制台 +1）

## 已验证（2026-12-20）
- `sys.boot_completed=1`，已进桌面（Play Store / Chrome / 相机 / 搜索栏）
- adb：`127.0.0.1:5561` = device
- 版本：Android 13，model sdk_gphone64_x86_64，build.type=user
- **GMS 完整**：`com.google.android.gms`、`com.google.android.vending`、
  `com.google.android.gsf`、maps、youtube、photos 等均在
- 控制层命令：
  - `python cli.py emu status`
  - `python cli.py emu start [--gui] [--wipe]`
  - `python cli.py emu stop`
  - `python cli.py emu info`
  - `python cli.py emu shell "<cmd>"`
  - `python cli.py emu su "<cmd>"`（当前无 root，会失败）
  - `python cli.py emu shot out.png`

## 现状短板（实测）
### 1. 无 ARM 转译
- `ro.product.cpu.abilist=x86_64`（无 arm64-v8a / armeabi-v7a）
- `ro.dalvik.vm.native.bridge=0`
- system/vendor 的 lib64、lib 下均无 `libndk_translation.so` / `libhoudini.so`，
  无 ndk_translation 目录
- 结论：**ARM-only 应用装不上 / 闪退**。要 ARM 兼容需另想办法：
  - 换带 houdini 的 Android-x86 镜像；或
  - 选 arm64-v8a 目标镜像走 QEMU 软件模拟 ARM；或
  - 自行把 ndk_translation 库与属性灌进镜像（研究项）

### 2. 无 root（user 生产镜像）
- `ro.debuggable=0`、`ro.secure=1`、`ro.build.type=user`
- `adb root` → `adbd cannot run as root in production builds`
- 无 `su`，shell 身份 uid=2000（u:r:shell:s0）
- root 可行路径（待做）：
  1. **Magisk patch ramdisk**（Androws / apkstart 同款）：自备已 patch 的
     `ramdisk-magisk.img`，emulator 加 `-ramdisk <文件>` 加载；magiskinit 第一阶段
     接管 /init。apkstart 也只做发现/校验/传参，不自动离线 patch。
  2. 换 userdebug / AOSP（非 Play）x86_64 镜像：默认 debuggable=1，`adb root`
     直接提权，配合 `-writable-system` 改 system；代价是无 GMS。

## 启动参数要点
- `-no-boot-anim`：关引导动画（之前被引导动画慢卡住）
- `-no-metrics`、`-no-snapshot-load`：不加载旧快照，但退出仍允许存新快照
- `-gpu swangle`：SwiftShader 软件渲染兜底，稳定；`-gpu host`：走主机 GPU 硬件加速
- `-feature Vulkan` / `-feature -Vulkan`：guest Vulkan HAL 开关（feature 名见
  `sdk/emulator/lib/advancedFeatures.ini`，默认 off）。启用后 Vulkan 后端随当前 gpu
  模式：host 走主机 GPU，swangle 走 SwiftShader 软件 ICD；无独立的「选 Vulkan 驱动」参数。
- GPU/加速实测（本机 Intel UHD Graphics 730 核显，驱动 32.0.101.7088，emulator 37.3.8）：
  - CPU 虚拟化：日志 `WHPX ... accelerator is operational`，正常。
  - `host` 后端：日志绑定 `Intel(R) UHD Graphics 730`、GLES 3.0，`hasSufficientHwGpu` 通过，干净 userdata 下可正常 boot、device online。
  - `UpdateLayeredWindowIndirect failed（连到系统上的设备没有发挥作用）` 是分层窗口绘制警告，非致命，不影响 boot。
  - 若实例反复 offline、guest 无内核输出，多为 userdata/快照被强杀污染，先 `emu start --gui --wipe` 冷启动；勿先归因 GPU 后端。
  - 核显性能有限，host 与 swangle 在日常界面差距不大；驱动异常回退 swangle 即可。
- `-netdelay none -netspeed full`、`-dns-server 223.5.5.5,119.29.29.29`
- 无头加 `-no-window`（控制层 `start` 默认无头，`--gui` 带窗口）

## 待办 / 研究项
- [ ] root：评估 Magisk ramdisk 离线 patch 链，或评估 userdebug 镜像
- [ ] ARM 兼容：确认是否需要，再决定 houdini / arm64 模拟 / 灌 ndk_translation
- [ ] 快照：首次冷启动结束后让其生成快照，缩短二次启动
- [ ] 控制层：emu 后端接入实例清单 list，统一多后端状态汇总
