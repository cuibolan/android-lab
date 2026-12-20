# Celadon / AOSP 源码编译可行性评估

评估日期：2026-12-20
机器：i5-12400（6C12T）/ 15.7 GB RAM / Win10 19045，WSL2 Ubuntu 26.04

## 结论（先行）

**这台机器现阶段不具备从源码编译 Celadon / AOSP 的条件。** 不是"搭个环境就能编"，而是内存、磁盘两条硬线都不达标，且宿主是 Windows、WSL2 并非官方支持的编译环境。

可行方向：**不编译，直接用官方预编译镜像**；本机精力放在自研控制层（实例管理 / adb 封装 / 脚本框架），系统镜像作为后端接入。

## 一、官方要求 vs 本机实测

| 项目 | AOSP 官方要求 | Celadon 官方要求 | 本机实测 | 判定 |
|---|---|---|---|---|
| CPU | 64 位 x86 | 4 核以上（IoT 指南） | i5-12400 6 核 12 线程 | ✅ 达标 |
| 内存 RAM | ≥ 64 GB（Google 72 核 64GB 全量约 40 分钟；6 核 64GB 约 6 小时） | IoT 指南 ≥ 8 GB；build-source 未给硬线 | 物理 15.7 GB（可用 6.7 GB）；WSL2 上限 7.6 GB | ❌ 距 AOSP 线差约 4 倍；低于"能顺畅链接打包"的实际需求 |
| 磁盘 | ≥ 400 GB（250 GB 检出 + 150 GB 构建） | 约 350 GB | C 剩 28.3 / D 剩 196.2 / E 剩 166.8 GB，单盘最大 196 GB | ❌ 缺 150 GB+，无一盘达到 350 GB |
| 操作系统 | 64 位 Linux，glibc 2.17+；Android 11+ 需 Ubuntu 18.04+ | Ubuntu 22.04 | 宿主 Win10 19045；编译在 WSL2 Ubuntu 26.04 | ⚠️ 非原生 Linux；26.04 新于官方推荐的 22.04，工具链/openjdk-8 旧包兼容性有风险 |
| 磁盘性能 | 本地 ext4 SSD | 本地 ext4 SSD | WSL2 虚拟磁盘，跨 `/mnt/` 访问 Windows 盘很慢 | ⚠️ |

## 二、三条硬伤详解

### 1. 内存不足是最致命的
全量 AOSP/Celadon 在**链接（link）和打包（image 组装）**阶段内存峰值最高。16 GB 物理内存在此阶段极易 OOM，被迫大量换页，编译时间从小时级拖到不可用。WSL2 只分到 7.6 GB，物理内存再大也救不回来。
- Celadon IoT 指南写的"8 GB"是**能启动构建进程**的最低线，不等于能顺利编完。

### 2. 磁盘空间不够
- 源码检出（`repo sync`）本身约 250 GB，构建产物 `out/` 再需 150 GB。
- 本机单盘最大 196 GB，D/E 两盘空间不能合并给同一个构建目录。
- 即使只编一个分支子集，源码树这 250 GB 也绕不开。

### 3. WSL2 不是官方支持的编译环境
- 官方与 Celadon 文档均以**原生 Ubuntu** 为准；WSL2 能编部分模块，但在内核头、系统调用、overlay、磁盘 IO 上有已知坑，排错成本高。
- WSL2 Ubuntu 26.04 版本过新，Celadon 依赖的 `openjdk-8`、旧版 `python-is-python3`、`libncurses5` 等包在新发行版上可能缺失或改名。

## 三、不编译也能落地 Celadon 的路径

### 路径 A：用官方预编译镜像（推荐）
Celadon 在 GitHub 公开按版本提供预编译二进制（flashfiles 压缩包 / 整机镜像），无需源码：
- 二进制仓库：`https://github.com/projectceladon/celadon-binary`
- 版本目录形如 `CIV_00.23.04.51_A14`（Android 14），历史版本见 release notes
- 拿到镜像后作为后端接入自研控制层，与 Android-x86 / WSA 并列

> 注意：预编译镜像主要面向 Intel NUC / 虚拟机 / 容器场景，x86_64；在 QEMU 上的设备兼容（显卡、输入、网络）需实测。

### 路径 B：先不碰系统层，写控制层
自研的实例管理、adb 封装、脚本运行时与用什么系统镜像无关，先用任意能 adb 连通的现成后端把这层立住，Celadon 镜像以后作为后端之一接入。

### 路径 C：以后升级硬件再编译
满足下面条件后再考虑 `repo sync` + 本地编译：
- 内存 ≥ 32 GB（理想 64 GB）
- 单块 SSD ≥ 500 GB 空闲
- 原生 Ubuntu 22.04 双启动（不要用 WSL2 当编译环境）
- 选稳定 Release 的 manifest，不要用 master 默认 manifest（AOSP 更新快，Intel patch 容易编不过）

### 路径 D：云编译
本地编不动时，用大内存云主机 / 云桌面做一次性 `repo sync` + `make flashfiles`，产物镜像拉回本地；只付编译时段的机器费用，不升级硬件。

## 四、若将来真要编译，标准流程（备查）

```bash
# 1. 安装 repo 工具
mkdir -p ~/bin
curl https://storage.googleapis.com/git-repo-downloads/repo > ~/bin/repo
chmod a+x ~/bin/repo && export PATH=~/bin:$PATH

# 2. 选稳定 Release 的 manifest（勿用 master 默认）
repo init -u https://github.com/projectceladon/manifest.git -b master \
  -m stable-build/CIV_00.23.04.51_A14.xml
repo sync -c -q -j${nproc}

# 3. 环境与构建
source build/envsetup.sh
lunch caas-userdebug
make flashfiles -j$(nproc)
# 或整机镜像：
# make SPARSE_IMAGE=true gptimage -j$(nproc)
```

## 五、参考来源

- AOSP 硬件要求：https://source.android.google.cn/docs/setup/start/requirements
- Celadon 从源码构建：https://projectceladon.github.io/celadon-documentation/getting-started/build-source.html
- Celadon 预编译二进制：https://github.com/projectceladon/celadon-binary
- Celadon 版本与 manifest：https://projectceladon.github.io/celadon-documentation/
