# 第三方与上游许可（Third-Party Licenses）

本仓库自身代码以 MIT 发布（见 [LICENSE](LICENSE)）。本文件列出本项目在开发与运行中参考、调用或下载的上游项目及其许可证。

## 接入方式（合规红线）

- 本仓库**不内置、不重分发**任何第三方源码或二进制。
- 上游脚本、内核模块（`.ko`）、`ksud` / `ksuinit`、管理器 APK、Google SDK / 系统镜像，均在运行时按需下载到本地缓存（`tools/`、`sdk/`、`images/`，均已 gitignore，不进源码与 Release zip）。
- 本项目只做**薄编排**：以子进程调用上游脚本，ramdisk 补丁与 SHA256 校验由上游完成。

## 上游血缘

| 项目 | 仓库 | 许可证 | 在本项目中的角色 |
|---|---|---|---|
| ApkStart | [RoutineMiku/apkstart](https://github.com/RoutineMiku/apkstart)（Gitee: `daily-miku/apkstart`） | MIT | 镜像选型、启动参数、root 路线的参考实现（思路借鉴，未复制源码） |
| avd-kernelsu-x86_64-MultiSU | [imkamaran/avd-kernelsu-x86_64-MultiSU](https://github.com/imkamaran/avd-kernelsu-x86_64-MultiSU) | Apache-2.0（仓库整体 LICENSE）；其发布产物按各自上游血缘分层 | root 薄编排上游：编排脚本 `avd-ksu.py`、ramdisk 补丁、`.ko` / `ksud` / `ksuinit` |
| FinaSU | [LyraVoid/FinaSU](https://github.com/LyraVoid/FinaSU) | GPL-3.0 | 可选的 root 管理器 APK（默认变体），运行时从其官方 Release 下载安装到设备 |
| KernelSU / KernelSU-Next / SUSFS / BakaSU | 各上游各自仓库 | GPL-3.0 | 其余可选变体的内核模块、用户态组件与管理器 APK |

### root 产物许可分层（avd-kernelsu 上游发布物）

- 编排脚本 `avd-ksu.py` 及其文档：Apache-2.0；
- 补丁文件与内核模块（`.ko`）：GPL-2.0-only；
- `ksud` / `ksuinit`：GPL-3.0-or-later；
- 管理器 APK：GPL-3.0，运行时从对应上游 Release 下载——FinaSU（[LyraVoid/FinaSU](https://github.com/LyraVoid/FinaSU)）、KernelSU（[tiann/KernelSU](https://github.com/tiann/KernelSU)）、KernelSU-Next（[KernelSU-Next/KernelSU-Next](https://github.com/KernelSU-Next/KernelSU-Next)）、BakaSU（[Baka-SU/BakaSU](https://github.com/Baka-SU/BakaSU)）；SUSFS 变体复用 KernelSU-Next 管理器。

> 以上分层以各上游仓库 LICENSE 为准；如上游更新，以其最新声明为准。

## Google 产物（不在本仓库内分发）

- Android / Google APIs / Google Play 系统镜像、`emulator`、`platform-tools` 为 Google LLC 产物，由使用者自行下载并受其服务条款与 SDK 许可协议约束。
- 商标：Android 机器人形象为 Google LLC 商标；本项目图标为原创绘制，与 Google 无隶属或背书关系。

## 免责

本项目仅供本机测试、开发与学习，不支持绕过应用风控、反作弊或版权保护。
