"""AVD 物化：把 config/avd/*.tmpl 渲染成 sdk/avd/<name>.ini 与 <name>.avd/config.ini。

为什么把 AVD 内置：一个 AVD 里真正需要落盘的只有两个纯文本文件——
`<avd>.ini`（指向 .avd 目录）和 `<avd>.avd/config.ini`（硬件参数与
image.sysdir.1）。`hardware-qemu.ini` 由 emulator 启动时自己生成，
`userdata.img` 是运行期数据、绝不能入库（几十 MB 且含个人数据）。

所以 clone 之后不需要手点 Android Studio 的 Device Manager，也不需要
sdkmanager 的 `avdmanager create avd`，第一次 start 时静默渲染一份即可。
"""
from __future__ import annotations

import re
from pathlib import Path

from .config import ROOT, Config

TMPL_DIR = ROOT / "config" / "avd"
INI_TMPL = TMPL_DIR / "avd.ini.tmpl"
CFG_TMPL = TMPL_DIR / "config.ini.tmpl"

_API_RE = re.compile(r"sysimg-(\d+)-r")


def _norm(p: str) -> str:
    return (p or "").replace("\\", "/").rstrip("/")


def _image_info(cfg: Config, sysdir: str) -> dict:
    """按 sysdir 反查 images 里登记的那一项（拿 api / tag）。"""
    want = _norm(sysdir).lower()
    for info in cfg.images.values():
        if want and _norm(str(info.get("sysdir", ""))).lower() == want:
            return info
    return {}


def _pick_sysdir(cfg: Config) -> str:
    """优先用 lab.json 的 emulator.sysdir；为空则退回 images 里第一个存在的。"""
    cur = str(cfg.emulator.get("sysdir") or "").strip()
    if cur:
        return cur
    for info in cfg.images.values():
        sd = str(info.get("sysdir") or "")
        if sd and Path(sd).exists():
            return sd
    for info in cfg.images.values():
        sd = str(info.get("sysdir") or "")
        if sd and "<" not in sd:
            return sd
    return ""


def _infer_api(sysdir: str, info: dict) -> int:
    if info.get("api"):
        return int(info["api"])
    m = _API_RE.search(_norm(sysdir))
    return int(m.group(1)) if m else 34


def target_paths(sdk_root: Path, avd: str) -> tuple[Path, Path]:
    """返回 (<avd>.ini, <avd>.avd/config.ini)。"""
    home = sdk_root / "avd"
    return home / f"{avd}.ini", home / f"{avd}.avd" / "config.ini"


def exists(sdk_root: Path, avd: str) -> bool:
    ini, cfg_ini = target_paths(sdk_root, avd)
    return ini.exists() and cfg_ini.exists()


def materialize(cfg: Config, sdk_root: Path, avd: str) -> tuple[bool, str]:
    """按模板渲染一份 AVD。已存在则不动（保留用户手改），返回 (是否新建, 说明)。"""
    ini, cfg_ini = target_paths(sdk_root, avd)
    if cfg_ini.exists() and ini.exists():
        return False, f"AVD {avd} 已存在"

    if not INI_TMPL.exists() or not CFG_TMPL.exists():
        return False, f"缺少 AVD 模板：{INI_TMPL} / {CFG_TMPL}"

    sysdir = _pick_sysdir(cfg)
    info = _image_info(cfg, sysdir)
    api = _infer_api(sysdir, info)
    tag = str(info.get("tag") or "google_apis_playstore")
    play = "yes" if "playstore" in tag else "no"

    fields = {
        "{AVD_NAME}": avd,
        "{AVD_HOME}": _norm(str(sdk_root / "avd")),
        "{SYSDIR}": _norm(sysdir),
        "{API}": str(api),
        "{CPUS}": str(int(cfg.emulator.get("cpus", 2))),
        "{MEM}": str(int(cfg.emulator.get("memory_mb", 2048))),
        "{GPU}": str(cfg.emulator.get("gpu", "swangle")),
        "{TAG}": tag,
        "{TAG_DISPLAY}": "Google Play" if play == "yes" else "Google APIs",
        "{PLAY}": play,
    }

    def render(path: Path) -> str:
        text = path.read_text(encoding="utf-8")
        for k, v in fields.items():
            text = text.replace(k, v)
        return text

    cfg_ini.parent.mkdir(parents=True, exist_ok=True)
    (sdk_root / "avd").mkdir(parents=True, exist_ok=True)
    cfg_ini.write_text(render(CFG_TMPL), encoding="utf-8")
    ini.write_text(render(INI_TMPL), encoding="utf-8")
    note = f"已按模板创建 AVD {avd}（API{api}，sysdir={sysdir or '未设置'}）"
    return True, note


def ensure(cfg: Config, sdk_root: Path, avd: str) -> tuple[bool, str]:
    """start 前的保险：AVD 缺了就补一份。"""
    try:
        return materialize(cfg, sdk_root, avd)
    except OSError as e:
        return False, f"创建 AVD 失败：{e}"
