# 现成 vmdk 镜像探针记录（2026-12-20）

> 清理记录：2026-12-20 已删除 `instances\` 下的探针盘（cm14.raw/.qcow2、
> opai-a9.raw/.qcow2、test1.qcow2、edk2 fd、extracted/opai-extracted 解包目录、
> serial 日志），回收约 10.56GB；以下为历史结论，配套探针脚本保留在
> `runtime\scripts\`。

## 镜像资产

- 原文件：`E:\Users\Administrator.DESKTOP-3VRHSO4\Downloads\64bit\64bit\Lineage CM 14.1-R5 (64bit).vmdk`
- 压缩包：`E:\Users\Administrator.DESKTOP-3VRHSO4\Downloads\64bit.7z`（634MB，包内**仅有这一个 vmdk**，无配套 kernel/ramdisk/grub 配置）
- 规格（qemu-img info）：vmdk / monolithicSparse / 虚拟 100GiB / 实际 2.27GiB / 无 backing file
- 系统：LineageOS CM 14.1-R5 = Android 7.1.2，x86_64
- 已转换为实例盘：`instances\cm14.qcow2`（qcow2，兼容 1.1，实际 2.26GiB，原 vmdk 未改动）

## 已试参数组合与结果

| # | 加速器 | 机器 | 磁盘 if | 网卡 | 显卡 | 结果 |
|---|---|---|---|---|---|---|
| 1 | whpx | pc | ide | e1000 | vmware-svga（非法值） | 启动即退出：`unknown vga type: vmware-svga` |
| 2 | whpx | pc | ide | e1000 | vmware | 退出：`Block node is read-only`（readonly=on 挂 vmdk 触发） |
| 3 | whpx | pc | ide | e1000 | vmware | 退出：`WHPX: Unexpected VP exit code 4`（MSI injection failed c0350005） |
| 4 | tcg | pc | ide | e1000 | vmware | 进程存活，adb 持续 offline，串口 0 字节，120s 未进系统 |
| 5 | tcg | pc | virtio | e1000 | vmware | 同上，串口 0 字节，180s offline |
| 6 | tcg | pc | virtio | virtio-net-pci | vmware | 同上，双串口 ttyS0/ttyS1 均 0 字节，90s offline |

## monitor 侧路证据（组合 4/5，QEMU 10.1）

- `info status`：VM running
- `info block`：virtio0 挂 cm14.qcow2（qcow2，writeback）；ide1-cd0 未插入
- `info network`：e1000.0 挂 user net 10.0.2.0
- `info cpus`：4 核 model=max
- 寄存器：CS=0010 CS64，RIP=ffffffff938559c4（内核地址空间），CR3 已切页表，EFER=0xd01
  → **内核已解压并进入 64 位内核态在跑**，不是没引导起来；但串口无任何输出、网络/adbd 未起来。

## 卡点判断

1. **看不到 guest 屏幕**：GCU 读屏会话 `CU_PAUSED / CONTEXT_CLOSED`，需用户在桌面手动恢复后才能截图确认卡在 GRUB / 内核 panic / 桌面 / 黑屏。
2. 串口 0 字节：该镜像内核 console 很可能走帧缓冲而非 ttyS0/ttyS1，串口抓不到启动日志。
3. adb offline：5555 hostfwd 已监听，但 guest 内 adbd/网络栈未就绪；网卡 e1000 与 virtio-net-pci 都试过，未改善。
4. 待排除：磁盘内根分区设备名与挂载接口不匹配（盘内 fstab 写 vda/sda，换接口后找不到根分区）；镜像原本为其它虚拟化平台（雷电/MuMu/OurPlay 类）打包，含特定设备驱动。

## 已修代码问题

- `-vga` 参数非法值 `vmware-svga`：QEMU 合法值为 `vmware / std / cirrus / virtio`（`vmware-svga` 是对应设备名）。`instance.py` / `cli.py` / README 已改默认 `vmware`。

## whpx 崩溃规避（2026-12-20 下午，QEMU GitLab issues 定位）

- VP exit code 4 / c0350005 诱因：① `-cpu host` 在 whpx 下必崩；② 多核 APIC 中断注入失败；③ 嵌套虚拟化需 `vmx=off`。
- 规避方案 A（进程可存活）：`-machine pc,accel=whpx -cpu qemu64,vmx=off -smp 2 -m 3072` + e1000 + virtio 盘。
- 规避方案 B（A 基础上 `-machine pc,kernel-irqchip=off`）：20s 存活、日志**无 MSI 警告**；80s 内存 1.1GB、CPU 122s，adb 仍 offline，日志干净。
- 结论：换 cpu 模型 + 减核 + irqchip=off 可消除崩溃，但 guest 进内核后 Android 用户空间/adbd 仍未起来。

## CM14.1 镜像内部结构解析（ext4 只读，Python `ext4` 库）

- 单 ext4 分区（0x83，LBA 63，块 4096，卷名 `Android-x86`）；无独立 boot 分区。
- 根目录：`lost+found`、`grub/`、`cm-x86-14.1-r5/`。
- `grub/menu.lst` 内核命令行（首个条目）：
  `kernel /cm-x86-14.1-r5/kernel quiet root=/dev/ram0 androidboot.selinux=permissive buildvariant=userdebug SRC=/cm-x86-14.1-r5 nomodeset xforcevesa vga=834`；`initrd /cm-x86-14.1-r5/initrd.img`。
  - **无 `console=` 参数** → 串口抓不到 printk，印证双串口 0 字节。
  - `root=/dev/ram0`：根走 ramdisk；`SRC=` 指定硬盘上 system/data 目录。
- initrd.img = Android-x86 早期 initramfs（busybox sh 脚本 + scripts/0-auto-detect、2-mount…）；ramdisk.img = 真正 Android ramdisk（init.rc、fstab.cm_android_x86_64）。
- 早期 init 扫描循环：`for device in /dev/[hmnsv][dmrv][0-9a-z]*`（匹配 hd/sd/vd/nvme/mmc），逐个 ro 挂到 /mnt 找 `/mnt/$SRC/system/build.prop`，再 `switch_root /android /init`。
- build.prop：sdk25 / Android 7.1.2 / `ro.build.type=userdebug` / abi x86_64 / brand Android-x86；未显式列出 ro.debuggable/ro.secure。
- **ext4 库局限**：小文件（build.prop 文本）读取正确；大文件多 extent 提取不可信——提取的 kernel 6.91MB 但无 `HdrS`/`Linux version`/任何驱动名字符串，头部为 MZ，疑似 extent 块序错位，暂不能直接 `-kernel` 加载。
- 提取产物：`instances/extracted/`（kernel、initrd.img、ramdisk.img、build.prop、*.cpio）。

## opai Android 9 盘（备选后端 D）实测

- `aivm-x64-a9-d1-...vmdk`：GPT，p1 FAT16 UEFI/GRUB 分区（`\efi\boot\BOOTx64.EFI`、grubx64.efi、grub.cfg、x86_64-efi 模块、SHIM），p2 ext4 卷名 `ANDROID`（LBA 411648，2.87GB），结构 `/2025-01-13/{kernel,initrd.img,ramdisk.img,system/}`。
- 固件：QEMU 自带 `edk2-x86_64-code.fd` + `edk2-i386-vars.fd`（vars 需可写副本，已复制 `instances/edk2-code.fd`、`edk2-vars.fd`；code 路径含空格须复制到无空格目录）。
- **whpx + UEFI 崩**：`WHPX: Failed to emulate MMIO access with EmulatorReturnStatus: 2` / `Failed to exec a virtual processor`（code 3）。
- **TCG + UEFI 引导链路打通**：串口有完整内核日志，`Run /init`，`Detecting Android-x86... found at /dev/vda2`（内核带 virtio_blk，识别 /dev/vda2；cmdline `console=ttyS0,115200n8`，串口可用）。
- **卡点**：found vda2 后串口零增长（30257 B 不再涨），CPU 持续满载（652s/3min），内存 ~989MB，adb offline。initramfs 在 found 之后（detect_hardware/load_modules/mount_data/switch_root 之一）自旋或阻塞，普通模式未开 `set -x` 看不到跟踪。
- cmdline：`BOOT_IMAGE=/2025-01-13/kernel root=/dev/ram0 DATA=scsi-1-1 mitigations=off console=ttyS0,115200n8`。`DATA=scsi-1-1` 要求第二个 SCSI 盘作 data；本机只挂了 d1 系统盘，**m2.vdi（128GB 稀疏 670MB）疑为配套 data 盘，尚未挂载**。
- initrd 同源 Android-x86 脚本；mount_data 的 `scsi-*` 分支按 `/sys/class/scsi_disk/0:0:port:0/device/block/` 找盘，virtio 盘不走 SCSI 路径，data 挂载可能落空（脚本内无 tmpfs 兜底）。
- 提取产物：`instances/opai-extracted/`（initrd.img/ramdisk.img/build.prop/kernel/*.cpio/initrd-root/ram-root）。
- 待试：① 挂 m2.vdi 作第二 data 盘；② 改 GRUB cmdline 加 `DEBUG=2` 开 set -x 定位阻塞点；③ kernel 大文件经 ext4 库提取不可信（HdrS @514 非 0x20，疑似块序错位），暂不能直接 `-kernel`。

## 下一步选项

- A. 恢复读屏会话后截图，定位 guest 实际卡在哪一屏，再对症调参数
- B. 解析 qcow2 内部分区与 boot 配置（grub 内核命令行 / fstab 根分区设备名 / console 设备），核对磁盘接口与网卡驱动
- C. 换后端：直接用已装的应用宝 Androws（自带运行时）或装 MuMu12 开 root，先把控制层 adb 链路联调通；这个 CM14.1 盘作为后续研究对象
- D. 试其它现成盘：`E:\opaivmplayer\vms\aivm-x64-a9-d1-v2025.01.13-p0.vmdk`（Android 9 x64，2.29GB）

## 相关脚本

- `runtime/scripts/probe_vmdk.py`：起 QEMU + 轮询 adb + 读双串口
- `runtime/scripts/qemu_monitor.py`：连 QEMU monitor 读 status/block/network/cpus/registers
