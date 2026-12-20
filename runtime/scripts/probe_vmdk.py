"""一次性探针：用现成 vmdk 系统盘起 QEMU，验证能否引导并 adb 连通。

用法：
    python runtime/scripts/probe_vmdk.py

行为：
- 原 vmdk 以 readonly 挂载，不写下载源文件
- 起 QEMU 后台进程，轮询 adb 状态（最多 120s）
- 连上后读系统属性与 root 情况；进程保留不杀，便于手动观察
"""
from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QEMU = r"D:\Program Files\qemu\qemu-system-x86_64.exe"
ADB = r"D:\Program Files\platform-tools\adb.exe"
VMDK = r"D:\WSA\Project1\android-lab\instances\cm14.qcow2"
ADB_PORT = 5555
MONITOR_PORT = 6555
LOG = ROOT / "qemu-vmdk.log"
SERIAL0 = ROOT / "qemu-serial0.log"
SERIAL1 = ROOT / "qemu-serial1.log"


def run_adb(args: list[str], timeout: int = 15) -> tuple[int, str, str]:
    p = subprocess.run([ADB, *args], capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def main() -> int:
    vmdk = Path(VMDK)
    if not vmdk.exists():
        print(f"[err] vmdk 不存在: {vmdk}")
        return 1

    # 清掉残留 adb server 与幽灵设备
    run_adb(["kill-server"])
    time.sleep(1)
    run_adb(["start-server"])

    args = [
        QEMU,
        "-name", "cm14-probe",
        "-machine", "pc,accel=tcg",
        "-cpu", "max",
        "-smp", "4", "-m", "3072",
        "-rtc", "base=localtime",
        "-netdev", f"user,id=net0,hostfwd=tcp:127.0.0.1:{ADB_PORT}-:5555",
        "-device", "virtio-net-pci,netdev=net0",
        "-vga", "vmware",
        "-monitor", f"tcp:127.0.0.1:{MONITOR_PORT},server,nowait",
        "-serial", f"file:{SERIAL0}",
        "-serial", f"file:{SERIAL1}",
        "-boot", "order=c",
        "-drive", f"file={vmdk},if=virtio,format=qcow2",
    ]
    print("[*] 启动 QEMU:", " ".join(args))
    log_f = open(LOG, "w", encoding="utf-8")
    proc = subprocess.Popen(args, stdout=log_f, stderr=subprocess.STDOUT)
    print(f"[*] QEMU pid={proc.pid}，日志 {LOG}")

    serial = f"127.0.0.1:{ADB_PORT}"
    connected = False
    for i in range(18):  # 90s
        time.sleep(5)
        rc, out, _ = run_adb(["connect", serial])
        rc, devices, _ = run_adb(["devices"])
        state = "not_found"
        for line in devices.splitlines():
            if serial in line:
                parts = line.split()
                state = parts[1] if len(parts) > 1 else "unknown"
        print(f"[{i*5+5:>3}s] adb state={state}")
        if state == "device":
            connected = True
            break
        if proc.poll() is not None:
            print(f"[err] QEMU 已退出，code={proc.returncode}")
            break

    for tag, sl in (("ttyS0", SERIAL0), ("ttyS1", SERIAL1)):
        if sl.exists():
            tail = sl.read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
            print(f"\n== 串口 {tag} 尾部 ({sl.stat().st_size} 字节) ==")
            print("\n".join(tail) if tail else "(空)")

    if not connected:
        print("[x] 未连上 adb，查看日志:", LOG)
        return 2

    print("\n== 设备信息 ==")
    for key in ("ro.product.model", "ro.product.brand", "ro.build.version.release",
                "ro.build.version.sdk", "ro.product.cpu.abilist", "ro.build.type",
                "ro.debuggable", "sys.boot_completed"):
        rc, out, _ = run_adb(["-s", serial, "shell", f"getprop {key}"])
        print(f"  {key}: {out}")

    print("\n== root 探测 ==")
    for label, cmd in (("which su", "which su 2>/dev/null || command -v su 2>/dev/null"),
                       ("su -V", "su -V 2>/dev/null"),
                       ("magisk -v", "magisk -v 2>/dev/null"),
                       ("id", "id")):
        rc, out, err = run_adb(["-s", serial, "shell", cmd])
        print(f"  {label}: {out or err or '(空)'}")

    print("\n[ok] 探针结束，QEMU 进程保留 pid=", proc.pid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
