"""配置加载与路径常量。

所有路径以本文件所在位置为锚点，项目整体可移动。
当前只维护官方 Android Emulator 一个后端，配置项相应收敛。
"""
from __future__ import annotations

import json
from pathlib import Path

# 项目根目录（core/ 的上一级）
ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
IMAGES_DIR = ROOT / "images"
RUNTIME_DIR = ROOT / "runtime"
LOGS_DIR = RUNTIME_DIR / "logs"

CONFIG_FILE = CONFIG_DIR / "lab.json"
EXAMPLE_FILE = CONFIG_DIR / "lab.example.json"


class Config:
    """lab.json 的只读包装，缺失项给默认值。"""

    def __init__(self, raw: dict):
        self.raw = raw

    # ---- adb ----
    @property
    def adb_exe(self) -> Path:
        return Path(self.raw["adb"]["exe"])

    # ---- 官方 Android Emulator 后端（AVD + sys-img）----
    @property
    def emulator(self) -> dict:
        return self.raw.get("emulator", {})

    # ---- 维护的两套镜像登记（a14 / a13），切换时改 emulator.sysdir ----
    @property
    def images(self) -> dict:
        return self.raw.get("images", {})

    # ---- root 默认变体 / 版本（lab.json 的 root 段；空值=最新 stable）----
    @property
    def root(self) -> dict:
        return self.raw.get("root", {})

    # ---- 共享目录：host 目录 ↔ 设备 /sdcard/shared（adb 双向同步，非实时挂载）----
    @property
    def shared_dir(self) -> Path:
        """主机侧共享目录，默认项目根下 shared/，可用 emulator.shared_dir 覆盖。"""
        raw = self.emulator.get("shared_dir") or str(ROOT / "shared")
        return Path(raw)

    @property
    def shared_remote(self) -> str:
        """设备侧共享目录（固定 /sdcard/shared）。"""
        return "/sdcard/shared"

    def sanity_check(self) -> list[str]:
        """返回缺失/异常项的告警列表（不抛异常，方便离线阅读）。"""
        warnings: list[str] = []
        emu = self.emulator
        sdk_root = emu.get("sdk_root")
        if sdk_root:
            exe = Path(sdk_root) / "emulator" / "emulator.exe"
            if not exe.exists():
                warnings.append(f"未找到 emulator.exe: {exe}")
        sysdir = emu.get("sysdir")
        if not sysdir:
            warnings.append("emulator.sysdir 未配置，AVD 会沿用 config.ini 里的旧路径")
        elif not Path(sysdir).exists():
            warnings.append(f"镜像目录不存在: {sysdir}")
        if not self.adb_exe.exists():
            warnings.append(f"未找到 adb: {self.adb_exe}")
        return warnings


def load_config(path: Path | None = None) -> Config:
    """读 lab.json；缺失时回退到 lab.example.json，保证首次 clone 后命令不会直接崩。"""
    cfg_path = path or CONFIG_FILE
    if not cfg_path.exists():
        if EXAMPLE_FILE.exists():
            print(f"[info] 未找到 {cfg_path.name}，本次使用 {EXAMPLE_FILE.name} 的默认值；"
                  f"复制一份并填本机路径：copy config\\lab.example.json config\\lab.json")
            cfg_path = EXAMPLE_FILE
        else:
            raise FileNotFoundError(f"配置文件不存在：{cfg_path}")
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    return Config(data)
