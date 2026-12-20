"""标准 Oracle VirtualBox 后端封装。

通过 VBoxManage 命令行管理 VM：建机/启停/状态/端口转发，adb 链路仍由 AdbClient
走固定 5555。与 Hyper-V 共存时 VBox 自动走 NEM 执行引擎，无需额外配置。

VBoxManage 路径解析顺序：配置 vbox.manage -> vbox.manage_alt -> 环境变量
VBOX_INSTALL_DIR -> Program Files 常见安装位。
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .config import Config

STATE_MAP = {
    "running": "running",
    "poweroff": "poweroff",
    "saved": "saved",
    "aborted": "aborted",
    "paused": "paused",
}


class VBoxBackend:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.raw = cfg.vbox
        self._manage = self._resolve_manage()

    # ---- VBoxManage 定位 ----
    def _resolve_manage(self) -> Path | None:
        candidates = [
            self.raw.get("manage"),
            self.raw.get("manage_alt"),
            str(Path(os.environ.get("VBOX_INSTALL_DIR", "")) / "VBoxManage.exe")
            if os.environ.get("VBOX_INSTALL_DIR") else None,
            r"C:\Program Files\Oracle\VirtualBox\VBoxManage.exe",
            r"D:\Program Files\Oracle\VirtualBox\VBoxManage.exe",
        ]
        for c in candidates:
            if c and Path(c).exists():
                return Path(c)
        return None

    @property
    def available(self) -> bool:
        return self._manage is not None and self._manage.exists()

    # ---- 底层执行 ----
    def run(self, *args: str, timeout: int = 60) -> tuple[int, str, str]:
        if not self.available:
            return 1, "", "VBoxManage 未找到（先安装 VirtualBox）"
        proc = subprocess.run(
            [str(self._manage), *args],
            capture_output=True, text=True, timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()

    def version(self) -> str:
        rc, out, _ = self.run("--version")
        return out if rc == 0 else ""

    # ---- 枚举 ----
    def list_vms(self) -> list[dict]:
        rc, out, _ = self.run("list", "vms")
        vms: list[dict] = []
        for line in out.splitlines():
            line = line.strip()
            if not line:
                continue
            # 形如: "android-x86-9" {a1b2...}
            name = line.split("{", 1)[0].strip().strip('"')
            uuid = line.split("{", 1)[1].rstrip("}") if "{" in line else ""
            vms.append({"name": name, "uuid": uuid})
        return vms

    def running_vms(self) -> list[str]:
        rc, out, _ = self.run("list", "runningvms")
        names = []
        for line in out.splitlines():
            line = line.strip()
            if line:
                names.append(line.split("{", 1)[0].strip().strip('"'))
        return names

    def state(self, name: str) -> str:
        rc, out, _ = self.run("showvminfo", name, "--machinereadable")
        if rc != 0:
            return "unknown"
        for line in out.splitlines():
            if line.startswith("VMState="):
                return line.split("=", 1)[1].strip('"')
        return "unknown"

    # ---- 生命周期 ----
    def start(self, name: str, headless: bool = True) -> tuple[int, str, str]:
        mode = "headless" if headless else "gui"
        return self.run("startvm", name, "--type", mode, timeout=120)

    def stop(self, name: str, mode: str = "poweroff") -> tuple[int, str, str]:
        # mode: poweroff | savestate | acpidisplayoff
        return self.run("controlvm", name, mode)

    # ---- 网络 / adb 目标 ----
    @property
    def host(self) -> str:
        return self.raw.get("host", "127.0.0.1")

    @property
    def host_port(self) -> int:
        return int(self.raw.get("adb_port", 5556))

    @property
    def guest_port(self) -> int:
        return int(self.raw.get("guest_adb_port", 5555))

    @property
    def iso(self) -> str:
        return self.raw.get("iso", "")

    def _nat_rule(self) -> str:
        return (f"adb,tcp,{self.host},{self.host_port},,{self.guest_port}")

    def natpf(self, name: str) -> tuple[int, str, str]:
        # VBox 7.x 静态端口转发走 modifyvm --nat-pfN（旧 natpf1 子命令已移除）
        return self.run("modifyvm", name, "--nat-pf1", self._nat_rule())

    # ---- 建机（可复现脚本化创建）----
    def create_vm(self, name: str, memory_mb: int | None = None,
                   cpus: int | None = None, disk_gb: int | None = None,
                   attach_iso: bool = True) -> tuple[int, str, str]:
        mem = memory_mb or int(self.raw.get("default_mem_mb", 2048))
        cpu = cpus or int(self.raw.get("default_cpus", 2))
        disk = disk_gb or int(self.raw.get("default_disk_gb", 16))
        ostype = self.raw.get("ostype", "Linux_64")
        base = Path(self.raw.get("vm_dir", "")) / name
        vdi = base / f"{name}.vdi"

        rc, out, err = self.run("createvm", f"--name={name}",
                                f"--ostype={ostype}", "--register")
        if rc != 0:
            return rc, out, err

        self.run("modifyvm", name,
                 f"--memory={mem}", f"--cpus={cpu}",
                 "--chipset=ich9", "--graphicscontroller=vmsvga", "--vram=128",
                 "--nic1=nat", "--nic-type1=82545EM",
                 "--boot1=dvd", "--boot2=disk",
                 "--rtc-use-utc=off", "--audio-enabled=off", "--audio-driver=none",
                 "--mouse=ps2", "--keyboard=ps2",
                 "--clipboard-mode=disabled", "--drag-and-drop=disabled",
                 "--usb-xhci=off", "--usb-ehci=off", "--usb-ohci=off")

        self.run("createmedium", "disk", f"--filename={vdi}",
                 f"--size={disk * 1024}", "--format=VDI")
        self.run("storagectl", name, "--name=SATA", "--add=sata",
                 "--controller=IntelAhci", "--portcount=1")
        self.run("storageattach", name, "--storagectl=SATA", "--port=0",
                 "--device=0", "--type=hdd", f"--medium={vdi}")
        self.run("storagectl", name, "--name=IDE", "--add=ide")
        if attach_iso and self.iso and Path(self.iso).exists():
            self.run("storageattach", name, "--storagectl=IDE", "--port=0",
                     "--device=0", "--type=dvddrive", f"--medium={self.iso}")
        self.natpf(name)
        return 0, f"{name}  vdi={vdi}", ""

    # ---- 截图（VM 内画面，不经 adb）----
    def screenshot(self, name: str, out: str) -> tuple[int, str]:
        rc, _, err = self.run("controlvm", name, "screenshotpng", out)
        return rc, err

    # ---- 已注册 VM 的可读信息 ----
    def info(self, name: str) -> dict:
        rc, out, _ = self.run("showvminfo", name, "--machinereadable")
        info: dict = {"state": "unknown"}
        if rc != 0:
            return info
        for line in out.splitlines():
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip('"')
            if k == "VMState":
                info["state"] = v
            elif k == "Forwarding(0)":
                info["forward"] = v
            elif k in ("memory", "cpus", "VMStateChangeTime"):
                info[k] = v
        return info
