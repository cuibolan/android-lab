"""QEMU 实例生命周期管理。

实例元数据存为 instances/<name>.json；磁盘为 qcow2 差分盘。
后端（QEMU）与上层脚本通过 adb 连接，本模块只负责进程、磁盘与启动参数。

启动参数基线对齐参考实现 apkstart-ref/src/core/engine.js#buildArgs，
按裸 qemu-system-x86_64 翻译；与本机实测结论合并修正：

- 加速器：WHPX 优先，探测不可用自动回退 TCG；whpx 用 `-cpu host`，tcg 用 `-cpu max`
- 机器类型默认 pc(i440fx)；本机实测 whpx+q35 曾触发 "VP exit code 4" 崩溃，q35 仅作可选
- 网卡：pc 用 e1000，q35 用 virtio-net-pci；用户态 NAT，hostfwd 只绑 127.0.0.1
- 磁盘：virtio-blk + qcow2 + writeback 缓存
- 显卡默认 vmware（即 vmware-svga 设备），可切 std/cirrus/virtio
- 调试用 QEMU monitor 走独立 TCP 端口（adb 端口 + 1000），不占 555x 段
"""
from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import Config, INSTANCES_DIR

BASE_PORT = 5555
MONITOR_PORT_OFFSET = 1000
ACCEL_CACHE_TTL = 30.0  # 秒，避免每次启停都拉起 PowerShell 探测


@dataclass
class Instance:
    name: str
    disk: Path
    port: int
    image: str | None
    memory_mb: int
    cpus: int
    pid: int | None
    created_at: str
    status: str

    def to_meta(self) -> dict:
        return {
            "name": self.name,
            "disk": str(self.disk),
            "port": self.port,
            "image": self.image,
            "memory_mb": self.memory_mb,
            "cpus": self.cpus,
            "pid": self.pid,
            "created_at": self.created_at,
            "status": self.status,
        }


class InstanceManager:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        INSTANCES_DIR.mkdir(parents=True, exist_ok=True)
        self._accel_cache: dict | None = None
        self._accel_cache_at = 0.0

    # ---- 元数据 ----
    def _meta_path(self, name: str) -> Path:
        return INSTANCES_DIR / f"{name}.json"

    def _read_meta(self, name: str) -> Instance | None:
        p = self._meta_path(name)
        if not p.exists():
            return None
        d = json.loads(p.read_text(encoding="utf-8"))
        return Instance(
            name=d["name"],
            disk=Path(d["disk"]),
            port=d["port"],
            image=d.get("image"),
            memory_mb=d["memory_mb"],
            cpus=d["cpus"],
            pid=d.get("pid"),
            created_at=d["created_at"],
            status=d.get("status", "created"),
        )

    def _write_meta(self, inst: Instance) -> None:
        self._meta_path(inst.name).write_text(
            json.dumps(inst.to_meta(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ---- 端口分配 ----
    def _used_ports(self) -> set[int]:
        used: set[int] = set()
        for p in INSTANCES_DIR.glob("*.json"):
            d = json.loads(p.read_text(encoding="utf-8"))
            if "port" in d:
                used.add(d["port"])
        return used

    def _next_port(self) -> int:
        used = self._used_ports()
        port = BASE_PORT
        while port in used:
            port += 1
        return port

    # ---- 加速器探测 ----
    def detect_accel(self) -> dict:
        """判断 WHPX 是否可用，返回 {kind, hv_present, dll, qemu_whpx, note}。

        探测分层（对齐 provision.js#hypervisor）：
        1. 快检：C:\\Windows\\System32\\WinHvPlatform.dll 是否存在（毫秒级文件检查）
        2. CIM：HypervisorPresent 表示虚拟机监控程序正在运行
        3. QEMU：`qemu-system -accel help` 输出里是否列出 whpx
        三者同时满足才判 whpx，否则回退 tcg；结果缓存 30 秒。
        """
        now = time.time()
        if self._accel_cache and now - self._accel_cache_at < ACCEL_CACHE_TTL:
            return self._accel_cache

        result: dict = {"kind": "tcg", "hv_present": False,
                        "dll": False, "qemu_whpx": False, "note": ""}

        dll = Path(r"C:\Windows\System32\WinHvPlatform.dll")
        result["dll"] = dll.exists()

        # CIM 探测（非 Windows 直接跳过）
        if Path(r"C:\Windows").exists():
            try:
                proc = subprocess.run(
                    ["powershell", "-NoProfile", "-Command",
                     "(Get-CimInstance Win32_ComputerSystem).HypervisorPresent"],
                    capture_output=True, text=True, timeout=10,
                )
                result["hv_present"] = proc.stdout.strip().lower() == "true"
            except Exception as e:  # noqa: BLE001
                result["note"] = f"HypervisorPresent 探测失败: {e}"

        # QEMU 加速器列表
        try:
            proc = subprocess.run(
                [str(self.cfg.qemu_system), "-accel", "help"],
                capture_output=True, text=True, timeout=10,
            )
            result["qemu_whpx"] = "whpx" in (proc.stdout + proc.stderr).lower()
        except Exception as e:  # noqa: BLE001
            result["note"] = f"QEMU 加速器列表探测失败: {e}"

        if result["dll"] and result["hv_present"] and result["qemu_whpx"]:
            result["kind"] = "whpx"
        else:
            result["note"] = result["note"] or "WHPX 不可用，回退 TCG 软件模拟"

        self._accel_cache = result
        self._accel_cache_at = now
        return result

    # ---- 生命周期 ----
    def create(self, name: str, memory_mb: int | None = None,
               cpus: int | None = None, disk_gb: int | None = None,
               image: str | None = None) -> Instance:
        if self._read_meta(name):
            raise ValueError(f"实例已存在: {name}")
        default = self.cfg.default
        mem = memory_mb or int(default.get("memory_mb", 3072))
        cpu = cpus or int(default.get("cpus", 4))
        disk_gb = disk_gb or int(default.get("disk_gb", 10))
        image = image or self.cfg.image.get("path")

        disk = INSTANCES_DIR / f"{name}.qcow2"
        subprocess.run(
            [str(self.cfg.qemu_img), "create", "-f", "qcow2", str(disk), f"{disk_gb}G"],
            check=True,
        )
        inst = Instance(
            name=name, disk=disk, port=self._next_port(), image=image,
            memory_mb=mem, cpus=cpu, pid=None,
            created_at=datetime.now().isoformat(timespec="seconds"),
            status="created",
        )
        self._write_meta(inst)
        return inst

    @staticmethod
    def _net_device(machine: str) -> str:
        # pc(i440fx) 用 e1000；q35 用 virtio-net-pci
        return "virtio-net-pci" if machine == "q35" else "e1000"

    def _build_args(self, inst: Instance, accel: str, machine: str,
                    vga: str, cdrom: bool, with_usb: bool,
                    headless: bool, disk_if: str = "virtio") -> list[str]:
        # whpx 才能用 host  CPU 模型；tcg 必须用 max
        cpu_model = "host" if accel == "whpx" else "max"
        monitor_port = inst.port + MONITOR_PORT_OFFSET
        net_dev = self._net_device(machine)

        args = [
            str(self.cfg.qemu_system),
            "-name", inst.name,
            "-machine", f"{machine},accel={accel}",
            "-cpu", cpu_model,
            "-smp", str(inst.cpus),
            "-m", str(inst.memory_mb),
            "-rtc", "base=localtime",
            "-netdev", f"user,id=net0,hostfwd=tcp:127.0.0.1:{inst.port}-:5555",
            "-device", f"{net_dev},netdev=net0",
            "-vga", vga,
            "-monitor", f"tcp:127.0.0.1:{monitor_port},server,nowait",
        ]
        if with_usb:
            # 参考基线只挂 tablet；usb-kbd 历史上未解决引导菜单键盘问题，默认不带
            args += ["-usb", "-device", "usb-tablet"]
        if headless:
            args += ["-display", "none"]

        if cdrom and inst.image:
            args += ["-boot", "order=d", "-cdrom", inst.image]
        else:
            args += ["-boot", "order=c"]

        args += ["-drive",
                 f"file={inst.disk},if={disk_if},format=qcow2,cache=writeback"]
        return args

    def start(self, name: str, accel: str | None = None, machine: str = "pc",
              vga: str = "vmware", cdrom: bool = False,
              with_usb: bool = True, headless: bool = False) -> Instance:
        inst = self._read_meta(name)
        if not inst:
            raise ValueError(f"实例不存在: {name}")
        if inst.pid and self._pid_alive(inst.pid):
            raise RuntimeError(f"实例已在运行: pid={inst.pid}")

        # 加速器：显式指定则尊重；否则探测，whpx 不可用自动降 tcg
        if accel:
            resolved = accel
        else:
            resolved = self.detect_accel()["kind"]

        args = self._build_args(inst, resolved, machine, vga, cdrom,
                                with_usb, headless)
        proc = subprocess.Popen(args)
        inst.pid = proc.pid
        inst.status = f"running ({resolved})"
        self._write_meta(inst)
        return inst

    def stop(self, name: str) -> bool:
        inst = self._read_meta(name)
        if not inst:
            return False
        if inst.pid and self._pid_alive(inst.pid):
            subprocess.run(["taskkill", "/PID", str(inst.pid), "/T", "/F"],
                           capture_output=True)
        inst.pid = None
        inst.status = "stopped"
        self._write_meta(inst)
        return True

    def list(self) -> list[Instance]:
        out: list[Instance] = []
        for p in sorted(INSTANCES_DIR.glob("*.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            inst = Instance(
                name=d["name"], disk=Path(d["disk"]), port=d["port"],
                image=d.get("image"), memory_mb=d["memory_mb"], cpus=d["cpus"],
                pid=d.get("pid"), created_at=d["created_at"],
                status=d.get("status", "created"),
            )
            if inst.pid and self._pid_alive(inst.pid):
                inst.status = "running"
            out.append(inst)
        return out

    @staticmethod
    def _pid_alive(pid: int) -> bool:
        proc = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
            capture_output=True, text=True, encoding="gbk", errors="replace",
        )
        return str(pid) in (proc.stdout or "")
