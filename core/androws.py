"""应用宝电脑版（Androws）后端封装。

Androws 是腾讯基于 VirtualBox 改造的封闭模拟器（AndrowsBox 底座）：
- Android 13 x86_64，带 ARM/arm64 转译
- Magisk 31.1 root，su 位于 /vendor/bin/su -> ./magisk
- adb 走固定 TCP 127.0.0.1:5555（另会暴露一个 emulator-5554 本地通道，指向同一 guest）

本模块只做进程探测与启动；adb 链路仍由 AdbClient 负责。系统 platform-tools
adb 与自带 adb 共用 5037 daemon，协议兼容，控制层默认用系统 adb.exe。
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .config import Config


class AndrowsBackend:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.raw = cfg.androws
        self.host = self.raw.get("host", "127.0.0.1")
        self.port = int(self.raw.get("port", 5555))
        self.serial = self.raw.get("serial", f"{self.host}:{self.port}")
        self.launcher = Path(self.raw.get("launcher", ""))
        self.launch_args = self.raw.get("launch_args", [])
        self.processes = self.raw.get("processes", ["Androws.exe"])

    # ---- 进程就绪探测 ----
    def running(self) -> bool:
        proc = subprocess.run(
            ["tasklist"],
            capture_output=True, text=True, encoding="gbk", errors="replace",
            timeout=10,
        )
        out = proc.stdout or ""
        # processes 配置项即为完整映像名（含 .exe）
        return any(name in out for name in self.processes)

    # ---- 启动 ----
    def launch(self) -> tuple[int, str, str]:
        if not self.launcher.exists():
            return 1, "", f"启动器不存在: {self.launcher}"
        proc = subprocess.run(
            [str(self.launcher), *self.launch_args],
            capture_output=True, text=True, timeout=20,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
