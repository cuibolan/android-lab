# ApkStart 源码参考笔记

> 调研日期：2026-12-20
> 参考源码：`D:\WSA\Project1\apkstart-ref\`（Gitee 镜像浅克隆，只读，不装它的运行时）
> 上游仓库：GitHub `RoutineMiku/apkstart` · Gitee `daily-miku/apkstart` · MIT 协议 · v0.6.7

## 1. 基本信息

- **定位**：Windows 上的安卓应用运行器。双击 APK 安装、提取图标生成桌面/开始菜单快捷方式、每个应用一个独立窗口；模拟器主界面完全藏到幕后。
- **技术栈**：Electron 33 + Node ≥20，主进程 `src/main.js`；唯一运行时依赖 `@napi-rs/lzma`（解压镜像），壳层 ZIP/PNG/ICO/AXML 解析均手写。
- **内置底座**：Google Android Emulator（AOSP Emulator，API 34 / Android 14）+ 自持 adb / 引擎 / 系统镜像。`emulator.exe` 只是启动器，真正的 QEMU 被 spawn 成 detached 独立进程。
- **加速器**：WHPX 优先；不可用时回退 TCG 纯软件模拟。
- **注意**：README 个别旧表述提到"可复用已有运行时"，但代码现状（`src/core/backends/index.js`）自 0.5.6 起只保留 builtin 一个底座，已删除探测/接管 MuMu、雷电、蓝叠、WSA 等第三方模拟器的链路。

## 2. 模块对照（apkstart-ref ↔ 本项目 android-lab）

| ApkStart 源码 | 职责 | 对应本项目 | 可借鉴点 |
|---|---|---|---|
| `src/core/backends/base.js` | 后端基类 `Backend` + 能力位 `CAPS`；接口只要求三件事：adb serial、画面窗口 HWND、能启停 | `core/instance.py` | 把"安卓从哪来"抽成接口，QEMU / 导入镜像 / attach 设备各写一个实现 |
| `src/core/backends/index.js` | 底座注册表；当前固定 `BuiltinBackend` | 待做 | 注册表形式保留扩展落点，不预留自动探测分支 |
| `src/core/backends/builtin.js` | 自带运行时薄适配层，把 Runtime/EmulatorEngine 接口翻译成本层约定 | `core/instance.py` | 适配层与引擎主流程解耦的写法 |
| `src/core/engine.js`（77KB） | Runtime 生命周期：开机、quickboot 快照、空闲回收、镜像下载部署 | `config.py` + 实例管理 | 实例状态机、二次开机快照秒进 |
| `src/core/emulator.js`（90KB） | 引擎命令行拼装、数据分区扩容、快照管理、进程探测 | `core/instance.py` 的 `_build_args` | 加速器可用性判断、快照策略、参数去重（见第 3 节） |
| `src/core/adb.js`（57KB） | adb 封装 | `core/adb.py` | 超时、offline 重连、状态判定 |
| `src/core/magisk.js`（4.9KB） | Magisk root 发现/校验/参数注入/状态探测 | M3 root 定制 | 见第 4 节 |
| `src/core/provision.js`（68KB） | 镜像/引擎/adb 下载、校验、断点续传、分级安装 | 待做 | 组件拆分：runtime / adb / emulator / sysimg / qemu |
| `src/core/doctor.js` `preflight.js` | 环境预检：内存/磁盘/加速器/GPU 驱动 | 待做 | 开机前先出可读诊断，而不是启动后崩 |
| `src/core/autodebug.js` `autodebug-probe.js` | 自动调试探测 | 待做 | 启动后自助收集日志与设备状态 |
| `src/drivers/` | GPU/驱动配置示例：AMD iGPU swangle、Intel iGPU software、无 Hypervisor TCG | 待做 | 不同硬件的渲染后端预设 |

## 3. 启动参数与实测结论（来自 `emulator.js` 源码注释）

> **重要前提**：以下是 **AOSP `emulator.exe` 的控制台参数**（`-avd`/`-port`/`-gpu`/`-memory`/`-cores`…），不是裸 `qemu-system-x86_64` 参数。本项目当前走裸 QEMU 路线，**参数不能直接照搬**；可迁移的是背后的思路与踩坑结论。

### 3.1 快照策略（第二个致命点）

- 快照**真的存在**才传 `-snapshot <名>`；全新 AVD 传了它，QEMU 会一直等一份不存在的内存状态，进程活着但永远不开机，上层只看到"开机超时"。
- 没有快照时用 **`-no-snapshot-load`**：这次不加载，但退出时**照常保存**新快照。
- **不要**用 `-no-snapshot`：它同时禁掉退出时保存，第一次冷启动结束后永远产生不了快照，每次点开都是全量引导。
- 重置数据（wipe）时不能加载旧快照（数据对不上），但必须允许保存新快照，修复网络这类问题依赖"重置后第一次开机有网 → 立刻存快照"的链路。
- Magisk ramdisk 变了 → 旧快照内存状态对不上，必须作废重冷启动。

### 3.2 网络

- 默认走 QEMU 用户态 NAT（`-netdev user`），安卓侧拿 `10.0.2.x` 虚拟地址，出口复用主机物理网卡 NAT；**不创建虚拟网卡/虚拟交换机**（那必须 tap 或桥接，全程不启用）。
- 显式声明不限速：`-netdelay none -netspeed full`；否则某些 `-gpu`/`-net` 组合会带上保守配置，视频类应用首屏慢半拍。
- DNS：给国内公共 DNS 首选 `223.5.5.5,119.29.29.29`，失败时系统回退默认；主机走 VPN/公司网/特殊运营商时可关。

### 3.3 加速器与 GPU

- TCG 回退时：`-accel off`，并设环境变量 `ANDROID_I_WANT_MY_TCG=yes`。
- AMD + Emulator 37.x：host 后端 Vulkan 初始化会失败，进程起来十几秒后 exit 1，被永久退回 swangle 软件渲染。关 Vulkan 让它走 GL 才能吃到硬件加速：`-feature -Vulkan`（仅 host 后端生效）。
- 驱动层 `_resolveDrivers` 按加速器可用性与 Emulator 版本选 GPU 后端；驱动可强制 `forceTcg`，此时统一把 accel 置 off。
- 重复参数要去重：`-gpu`/`-accel` 已由统一逻辑处理，驱动声明的其它参数里跳过这两个，避免同一参数出现两次（不同 Emulator 版本对重复参数行为不一致）。

### 3.4 其它细节

- **语言**：`-prop persist.sys.locale=zh-CN` 无效（模拟器拦截受保护属性，`ro.product.locale` 又被镜像 build.prop 覆盖）；官方 `-change-locale <locale>` 才真正改系统语言并写进 `/data`，快照恢复也保留。
- **音频**：只有"声音"和"麦克风"都显式关闭时才传 `-no-audio`；关一边必须保留音频子系统，否则 `hw.audioInput=yes` 也白设。
- **崩溃上报**：`-crash-report-mode disabled`。历史崩溃报告存在时，Emulator 会弹"同意上传"模态框，主线程被卡住永远不开机（日志表现为 `Showing crashdialog to get consent`）。
- **窗口**：不能用 `-qt-hide-window`——它会让模拟器根本不创建 Qt 窗口，窗口代理靠 SetParent 嵌画面时 probe 永远找不到，看到全黑窗口；隐藏由窗口代理常驻压制完成。
- **无头注意**：无头模式下 Android 不出 VSYNC，应用进程活着但屏幕空白；产品形态要带窗口。

## 4. Root / Magisk 路线（`src/core/magisk.js`）

**核心结论：模拟器上不能刷 boot.img，走修补 ramdisk。**

- Android Emulator 没有可 fastboot 刷写的 boot.img，经典 Magisk"刷入修补 boot"流程不适用。
- 可行路线：用 Magisk App 对镜像的 `ramdisk.img` 打补丁，得到 `ramdisk-magisk.img`，启动时注入 `-ramdisk <文件>`；magiskinit 在第一阶段接管 `/init` 挂载 su。
- 模块职责边界：只做**发现 / 校验 / 生成启动参数 / 状态检测**；**不联网下载 Magisk 二进制，不自动改写用户系统镜像**；补丁文件失效时静默回退到无 root 开机，而不是把系统搞到开不了机。
- ramdisk 格式嗅探：gzip(`1f 8b`) / lz4(`04 22 4d 18`) / cpio-newc(`070701`) / cpio-odc(`070707`) / raw。
- root 状态探测（四条只读命令，不改变系统状态）：

```sh
which su 2>/dev/null || command -v su 2>/dev/null
magisk -v 2>/dev/null
su -V 2>/dev/null
getprop ro.debuggable
```

判定：`su` 路径存在，或 `magisk -v` 有版本且不含 `not found/no such/denied`，即视为 rooted；`ro.debuggable=1` 记为可调试。

## 5. 后端抽象设计（`backends/base.js`）

- **能力位 `CAPS`**：`provision`（自动部署组件）、`snapshot`（快速启动快照）、`resizeData`（扩数据分区）、`resetData`（重置 `/data`）、`rotatePanel`（真横屏，靠重启）、`priority`（进程优先级）、`shutdown`（彻底关闭）、`sharedHost`（画面窗口由第三方创建）。
- **接口约定**：
  - 所有方法可能被并发调用，实现要幂等；重复 `ensure()` 不能起两台。
  - 任何一步失败返回 `{ ok:false, error }`，不抛异常给上层。
  - 不假设自己独占 adb server；能用自带 adb 就用，用别人的要自己 connect。
  - `probe()` 必须快（<1.5s）且无副作用；`windowTargets()` 返回候选 HWND 列表，上层逐个试 SetParent。
- **为什么删掉第三方接管**（`index.js` 注释原话要点）：
  1. 留着探测分支，用户机器装了 MuMu 就可能被"顺手接管"，点开自己的工具却跑了别人家模拟器，数据/存档/镜像位置都对不上；
  2. 第三方升级、换端口、改配置都会让自己直接失效，而这些修不了；
  3. 商店包/便携版只带自己的运行时，不允许捆绑或依赖第三方模拟器。

## 6. 与本项目路线的差异（避免照搬出错）

| 维度 | ApkStart | 本项目 android-lab 现状 |
|---|---|---|
| 引擎 | AOSP Emulator（emulator.exe + QEMU detached） | 裸 `qemu-system-x86_64` |
| 系统镜像 | API 34 自带镜像；可导入 qcow2/raw/vmdk | Android-x86 9.0-r2 ISO；现成 vmdk 待试 |
| 产品形态 | 应用即窗口、桌面图标、文件关联 | 无头靶机 + root + 自动化脚本，不做图形壳 |
| 加速器 | 引擎内部探测 WHPX/TCG | 已验证 whpx+pc 存活、whpx+q35 崩溃、tcg 可引导 |
| 语言 | JavaScript / Electron | Python 标准库（控制层） |

**可直接抄的**：后端接口与能力位设计、快照保存/加载语义、root 状态探测命令、Magisk ramdisk 注入位置与失败回退、开机前诊断分级、不自动接管第三方模拟器的取舍。
**不能直接抄的**：`emulator.exe` 专属参数；裸 QEMU 对应的是 `-accel whpx|tcg`、`-machine`、`-netdev user,hostfwd=...`、`-device ...` 这一套。

## 7. 建议精读顺序

1. `src/core/backends/base.js` —— 接口约定与能力位（先看抽象）
2. `src/core/backends/index.js` —— 注册表与取舍理由
3. `src/core/magisk.js` —— root 边界与探测（最短最完整）
4. `src/core/emulator.js` —— `buildArgs()`（约 686–793 行）与快照/加速器判断
5. `src/core/engine.js` —— Runtime 状态机与镜像部署编排
6. `src/core/adb.js` —— 命令封装与重连
7. `src/core/doctor.js` `preflight.js` —— 环境预检清单

## 8. 参考链接

- GitHub：https://github.com/RoutineMiku/apkstart
- Gitee：https://gitee.com/daily-miku/apkstart
- 官网：https://apkstart.dev/
