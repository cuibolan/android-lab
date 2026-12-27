"""官方 Android Emulator 后端（AVD + Google sys-img）。

emulator.exe 是 Google 提供的 QEMU 启动器；AVD 描述在 config.ini，image.sysdir.1
指向解压出的系统镜像目录。环境变量 ANDROID_SDK_ROOT / ANDROID_HOME /
ANDROID_AVD_HOME 必须指向本后端 SDK root，否则 emulator 找不到 AVD。

与 Androws / 裸 QEMU / VBox 相比，这是唯一保留（也是唯一还在维护）的后端：
镜像官方、GMS 齐全、带 ARM 转译，缺点是 user 构建无 root。
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from . import avd as avdlib
from .config import Config


class EmulatorBackend:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.raw = cfg.emulator
        self.sdk_root = Path(self.raw.get("sdk_root", ""))
        self.emu = self.sdk_root / "emulator" / "emulator.exe"
        self.adb_exe = self.sdk_root / "platform-tools" / "adb.exe"
        if not self.adb_exe.exists():
            self.adb_exe = cfg.adb_exe

    # ---- 定位 / 基本属性 ----
    @property
    def available(self) -> bool:
        return self.emu.exists()

    @property
    def avd(self) -> str:
        return self.raw.get("avd", "lab1")

    @property
    def host(self) -> str:
        return "127.0.0.1"

    @property
    def console_port(self) -> int:
        return int(self.raw.get("console_port", 5560))

    @property
    def port(self) -> int:
        return int(self.raw.get("adb_port", self.console_port + 1))

    @property
    def sysdir(self) -> str:
        return self.raw.get("sysdir", "")

    def _env(self) -> dict:
        env = dict(os.environ)
        env["ANDROID_SDK_ROOT"] = str(self.sdk_root)
        env["ANDROID_HOME"] = str(self.sdk_root)
        env["ANDROID_AVD_HOME"] = str(self.sdk_root / "avd")
        return env

    def _avd_dir(self) -> Path:
        return self.sdk_root / "avd" / f"{self.avd}.avd"

    def _sync_sysdir(self) -> bool:
        """把 lab.json 的 sysdir 同步进 AVD 的 config.ini。

        emulator.exe 只认 config.ini 里的 image.sysdir.1，不读 lab.json。
        两边不一致时的表现是「配置明明改了，起来的还是旧镜像」，很容易误判成
        镜像本身的问题（比如以为新镜像没带 ARM 转译）。返回是否发生了改写。
        """
        want = (self.sysdir or "").strip()
        if not want:
            return False
        cfg_ini = self._avd_dir() / "config.ini"
        if not cfg_ini.exists():
            return False
        target = want.replace("\\", "/").rstrip("/") + "/"
        lines = cfg_ini.read_text(encoding="utf-8", errors="replace").splitlines()
        changed = False
        found = False
        for i, line in enumerate(lines):
            if line.strip().startswith("image.sysdir.1"):
                found = True
                cur = line.split("=", 1)[1].strip() if "=" in line else ""
                if cur != target:
                    lines[i] = f"image.sysdir.1={target}"
                    changed = True
        if not found:
            lines.append(f"image.sysdir.1={target}")
            changed = True
        if changed:
            cfg_ini.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return changed

    def version(self) -> str:
        if not self.available:
            return ""
        proc = subprocess.run(
            [str(self.emu), "-version"], capture_output=True, text=True,
            env=self._env(), timeout=30,
        )
        lines = (proc.stdout or proc.stderr).splitlines()
        return lines[0].strip() if lines else ""

    def list_avds(self) -> list[str]:
        if not self.available:
            return []
        proc = subprocess.run(
            [str(self.emu), "-list-avds"], capture_output=True, text=True,
            env=self._env(), timeout=30,
        )
        return [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]

    # ---- 生命周期 ----
    def build_args(self, headless: bool = True, wipe: bool = False,
                   extra: list[str] | None = None) -> list[str]:
        mem = int(self.raw.get("memory_mb", 2048))
        cpus = int(self.raw.get("cpus", 2))
        gpu = self.raw.get("gpu", "swangle")
        # Vulkan feature 名见 sdk/emulator/lib/advancedFeatures.ini（Vulkan，默认 off）。
        # on -> -feature Vulkan 强制启用 guest Vulkan HAL；off -> -feature -Vulkan 显式关闭；
        # 空/缺省不传，沿用镜像与 ini 默认。Vulkan 后端由当前 gpu 模式决定：host 走主机
        # GPU，swangle 走 SwiftShader 软件 ICD。
        vulkan = str(self.raw.get("vulkan", "off")).strip().lower()
        args = [
            "-avd", self.avd,
            "-port", str(self.console_port),
            "-no-boot-anim", "-no-metrics",
            "-gpu", gpu,
            "-memory", str(mem), "-cores", str(cpus),
            "-netdelay", "none", "-netspeed", "full",
            "-dns-server", "223.5.5.5,119.29.29.29",
        ]
        if vulkan == "on":
            args += ["-feature", "Vulkan"]
        elif vulkan == "off":
            args += ["-feature", "-Vulkan"]
        if wipe:
            args.append("-wipe-data")
        else:
            # 不加载旧快照，但退出时仍允许保存新快照
            args.append("-no-snapshot-load")
        if headless:
            args.append("-no-window")
        if extra:
            args.extend(extra)
        return args

    def start(self, headless: bool = True, wipe: bool = False) -> tuple[int, str, str]:
        if not self.available:
            return 1, "", "emulator.exe 未找到（先跑 python cli.py emu fetch-sdk）"
        created, note_avd = avdlib.ensure(self.cfg, self.sdk_root, self.avd)
        flipped = self._sync_sysdir()
        logdir = self.sdk_root / "avd"
        logdir.mkdir(parents=True, exist_ok=True)
        out = open(logdir / f"{self.avd}.out.log", "ab")
        err = open(logdir / f"{self.avd}.err.log", "ab")
        proc = subprocess.Popen(
            [str(self.emu), *self.build_args(headless=headless, wipe=wipe)],
            cwd=str(self.sdk_root / "emulator"),
            env=self._env(), stdout=out, stderr=err,
        )
        note = f"pid={proc.pid}"
        if created:
            note += f"（{note_avd}）"
        if flipped:
            # 换了镜像目录：旧 userdata/快照与新镜像的 APEX 不兼容，不带 -wipe-data
            # 可能一直卡在引导循环。这里只提示，是否真擦由调用方决定。
            note += "（已同步 image.sysdir.1，换镜像后首次启动建议加 --wipe）"
        return 0, note, ""

    def running(self) -> bool:
        proc = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq qemu-system-x86_64.exe"],
            capture_output=True, text=True, encoding="gbk", errors="replace",
            timeout=15,
        )
        out = proc.stdout or ""
        return "qemu-system-x86_64.exe" in out

    def stop(self) -> tuple[int, str, str]:
        # 优先走 emulator console（serial 为 emulator-<控制台端口>）
        serial = f"emulator-{self.console_port}"
        proc = subprocess.run(
            [str(self.adb_exe), "-s", serial, "emu", "kill"],
            capture_output=True, text=True, env=self._env(), timeout=20,
        )
        if proc.returncode == 0:
            return 0, "emu kill", ""
        # 兜底：按进程名结束
        subprocess.run(["taskkill", "/IM", "qemu-system-x86_64.exe", "/F"],
                       capture_output=True, text=True, timeout=20)
        subprocess.run(["taskkill", "/IM", "emulator.exe", "/F"],
                       capture_output=True, text=True, timeout=20)
        return 0, "taskkill (fallback)", ""
