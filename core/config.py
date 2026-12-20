"""配置加载与路径常量。

所有路径以本文件所在位置为锚点，项目整体可移动。
"""
from __future__ import annotations

import json
from pathlib import Path

# 项目根目录（core/ 的上一级）
ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
INSTANCES_DIR = ROOT / "instances"
IMAGES_DIR = ROOT / "images"
RUNTIME_DIR = ROOT / "runtime"
LOGS_DIR = RUNTIME_DIR / "logs"

CONFIG_FILE = CONFIG_DIR / "lab.json"


class Config:
    """lab.json 的只读包装，缺失项给默认值。"""

    def __init__(self, raw: dict):
        self.raw = raw

    # ---- QEMU ----
    @property
    def qemu_home(self) -> Path:
        return Path(self.raw["qemu"]["home"])

    @property
    def qemu_system(self) -> Path:
        return self.qemu_home / self.raw["qemu"]["system"]

    @property
    def qemu_img(self) -> Path:
        return self.qemu_home / self.raw["qemu"]["img"]

    @property
    def accel(self) -> str:
        return self.raw["qemu"].get("accel", "whpx")

    # ---- adb ----
    @property
    def adb_exe(self) -> Path:
        return Path(self.raw["adb"]["exe"])

    # ---- WSA 后端（外部子系统，只走 adb，不经 QEMU 实例生命周期）----
    @property
    def wsa(self) -> dict:
        return self.raw.get("wsa", {})

    # ---- 应用宝 Androws 后端（外部模拟器，固定 5555，不经 QEMU 实例）----
    @property
    def androws(self) -> dict:
        return self.raw.get("androws", {})

    # ---- 标准 Oracle VirtualBox 后端 ----
    @property
    def vbox(self) -> dict:
        return self.raw.get("vbox", {})

    # ---- 官方 Android Emulator 后端（AVD + sys-img）----
    @property
    def emulator(self) -> dict:
        return self.raw.get("emulator", {})

    # ---- 默认实例配置 ----
    @property
    def default(self) -> dict:
        return self.raw.get("default", {})

    @property
    def image(self) -> dict:
        return self.raw.get("image", {})

    def sanity_check(self) -> list[str]:
        """返回缺失/异常项的告警列表（不抛异常，方便离线阅读）。"""
        warnings: list[str] = []
        for label, path in (
            ("qemu-system", self.qemu_system),
            ("qemu-img", self.qemu_img),
            ("adb", self.adb_exe),
        ):
            if not path.exists():
                warnings.append(f"未找到 {label}: {path}")
        img = self.image.get("path")
        if img and not Path(img).exists():
            warnings.append(f"镜像不存在: {img}")
        return warnings


def load_config(path: Path | None = None) -> Config:
    cfg_path = path or CONFIG_FILE
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    return Config(data)
