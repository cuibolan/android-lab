"""Android SDK 组件（emulator / platform-tools）的获取。

两条路，都能把 ``emulator.exe`` 和 ``adb.exe`` 落到本地 SDK root：

* **sdkmanager**（默认）：官方推荐组合，和 Android Studio 装出来的东西一致。
  代价是要有 JDK，还得逐个接受 license —— 所以本模块自动 ``--licenses`` 全接受。
* **直下 zip**：``emulator`` 和 ``platform-tools`` 都有稳定的官方直链，
  解开就能用，零 Java 依赖。

``--mode auto``（默认）检测不到 Java 时自动退回直下，不让人卡在
``JAVA_HOME is not set`` 上。

以上两种方式都只是「替用户执行下载」，产物仍受 Google 的 SDK 条款约束，
本项目不做重分发。
"""
from __future__ import annotations

import os
import shutil
import subprocess
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

from .images import download

BASE = "https://dl.google.com/android/repository"
REPO_URL = f"{BASE}/repository2-3.xml"
PLATFORM_TOOLS_LATEST = f"{BASE}/platform-tools-latest-windows.zip"

# cmdline-tools 的 build 号会随发布变化；给一个已知可用的，允许 --cmdline-build 覆盖。
CMDLINE_TOOLS_BUILD = "13114758"


# ---- 仓库清单 ----
def latest_emulator() -> tuple[str, str, int]:
    """从 repository2-3.xml 里挑出最新的 Windows x64 emulator 包。"""
    with urllib.request.urlopen(REPO_URL, timeout=60) as resp:
        root = ET.fromstring(resp.read())
    best: tuple[tuple[int, int, int], str, int] | None = None
    for node in root.iter("remotePackage"):
        if node.get("path") != "emulator":
            continue
        rev = node.find("revision")
        if rev is None:
            continue
        ver = tuple(int(rev.findtext(k) or 0) for k in ("major", "minor", "micro"))
        for arch in node.findall("archives/archive"):
            url = arch.findtext("complete/url") or ""
            if "windows" not in url:
                continue
            size = int(arch.findtext("complete/size") or 0)
            if best is None or ver > best[0]:
                best = (ver, url, size)
    if best is None:
        raise RuntimeError("repository2-3.xml 里没找到 Windows 版 emulator 包")
    ver, url, size = best
    return ".".join(str(x) for x in ver), f"{BASE}/{url}", size


# ---- 前置条件 ----
def java_exe() -> str | None:
    """返回可用的 java 可执行文件路径，没有就 None。"""
    found = shutil.which("java")
    if found:
        return found
    home = os.environ.get("JAVA_HOME")
    if home:
        cand = Path(home) / "bin" / "java.exe"
        if cand.exists():
            return str(cand)
    return None


def has_java() -> bool:
    exe = java_exe()
    if not exe:
        return False
    try:
        proc = subprocess.run([exe, "-version"], capture_output=True, text=True, timeout=30)
        return proc.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


# ---- 解压 ----
def unzip_into(zip_path: Path, dest: Path, only_top: str | None = None) -> None:
    """解压到 dest；only_top 指定只取某个顶层目录里的内容。"""
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        if only_top is None:
            zf.extractall(dest)
            return
        prefix = only_top.rstrip("/") + "/"
        for member in zf.namelist():
            if not member.startswith(prefix):
                continue
            rel = member[len(prefix):]
            if not rel:
                continue
            target = dest / rel
            if member.endswith("/"):
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, open(target, "wb") as dst:
                shutil.copyfileobj(src, dst)


# ---- 路线一：直下 zip ----
def fetch_direct(sdk_root: Path, force: bool = False) -> dict:
    ver, url, size = latest_emulator()
    print(f"  emulator {ver}  ({size / 1048576:.0f} MB)")
    zip_emu = sdk_root / f"emulator-{ver}.zip"
    download(url, zip_emu, force)
    unzip_into(zip_emu, sdk_root)
    zip_pt = sdk_root / "platform-tools-latest.zip"
    download(PLATFORM_TOOLS_LATEST, zip_pt, force)
    unzip_into(zip_pt, sdk_root)
    return {"mode": "direct", "emulator": ver}


# ---- 路线二：cmdline-tools + sdkmanager ----
def ensure_cmdline_tools(sdk_root: Path, build: str, force: bool = False) -> Path:
    latest = sdk_root / "cmdline-tools" / "latest"
    bat = latest / "bin" / "sdkmanager.bat"
    if bat.exists() and not force:
        print(f"  cmdline-tools 已存在：{latest}")
        return bat
    zip_path = sdk_root / f"cmdline-tools-{build}.zip"
    download(f"{BASE}/commandlinetools-win-{build}_latest.zip", zip_path, force)
    tmp = sdk_root / "cmdline-tools" / "_tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    unzip_into(zip_path, tmp)
    src = tmp / "cmdline-tools"
    if not src.exists():
        raise RuntimeError(f"cmdline-tools 包结构异常：{zip_path}")
    if latest.exists():
        shutil.rmtree(latest)
    latest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(latest))
    shutil.rmtree(tmp, ignore_errors=True)
    print(f"  cmdline-tools -> {latest}")
    return bat


def _run_sdkmanager(bat: Path, sdk_root: Path, args: list[str], feed_yes: int = 0) -> None:
    env = dict(os.environ)
    env["ANDROID_SDK_ROOT"] = str(sdk_root)
    env["ANDROID_HOME"] = str(sdk_root)
    print("  > sdkmanager " + " ".join(args))
    proc = subprocess.run(
        ["cmd", "/c", str(bat), f"--sdk_root={sdk_root}", *args],
        input=("y\n" * feed_yes) if feed_yes else None,
        text=True, capture_output=True, env=env, timeout=3600,
    )
    out = ((proc.stdout or "") + (proc.stderr or "")).strip()
    if out:
        tail = out[-1000:]
        print("    " + tail.replace("\n", "\n    "))
    if proc.returncode != 0:
        raise RuntimeError(f"sdkmanager 返回 {proc.returncode}")


def fetch_via_sdkmanager(sdk_root: Path, build: str, force: bool = False) -> dict:
    bat = ensure_cmdline_tools(sdk_root, build, force)
    # 自动接受全部 license（用户已通过运行本命令表达同意，条款文本由 Google 提供）
    _run_sdkmanager(bat, sdk_root, ["--licenses"], feed_yes=400)
    _run_sdkmanager(bat, sdk_root, ["--install", "emulator", "platform-tools"])
    return {"mode": "sdkmanager", "emulator": ""}


# ---- 入口 ----
def status(sdk_root: Path) -> dict:
    emu = sdk_root / "emulator" / "emulator.exe"
    adb = sdk_root / "platform-tools" / "adb.exe"
    return {
        "sdk_root": sdk_root,
        "emulator": emu if emu.exists() else None,
        "adb": adb if adb.exists() else None,
        "ready": emu.exists() and adb.exists(),
    }


def fetch(
    sdk_root: Path,
    mode: str = "auto",
    force: bool = False,
    cmdline_build: str = CMDLINE_TOOLS_BUILD,
    dry_run: bool = False,
) -> dict:
    """把 emulator 与 platform-tools 装进 sdk_root。"""
    sdk_root = Path(sdk_root)
    st = status(sdk_root)
    print(f"  sdk_root {sdk_root}")
    print(f"  emulator.exe  {'已存在' if st['emulator'] else '缺失'}")
    print(f"  adb.exe       {'已存在' if st['adb'] else '缺失'}")
    if st["ready"] and not force and not dry_run:
        print("  已就绪，无需下载（要重装加 --force）")
        return {"mode": "none", "emulator": ""}

    ver, url, size = latest_emulator()
    chosen = mode
    if mode == "auto":
        chosen = "sdkmanager" if has_java() else "direct"
        java_note = "检测到 Java" if chosen == "sdkmanager" else "未检测到 Java，走直下 zip（不需要 JDK）"
        print(f"  路线：{chosen}（{java_note}）")
    else:
        print(f"  路线：{chosen}（手动指定）")
        if mode == "sdkmanager" and not has_java():
            if dry_run:
                print("  [warn] 指定了 sdkmanager，但本机没有 Java；真跑会失败")
            else:
                raise RuntimeError("要求用 sdkmanager，但没找到 Java；装 JDK 17+ 或改用 --direct")

    if dry_run:
        print(f"  [dry-run] emulator {ver}  {size / 1048576:.0f} MB")
        print(f"            {url}")
        print(f"  [dry-run] platform-tools  {PLATFORM_TOOLS_LATEST}")
        if chosen == "sdkmanager":
            print(f"  [dry-run] cmdline-tools build {cmdline_build}（sdkmanager --licenses 全接受后 install）")
        return {"mode": chosen, "emulator": ver, "dry_run": True}

    sdk_root.mkdir(parents=True, exist_ok=True)
    result = (
        fetch_via_sdkmanager(sdk_root, cmdline_build, force)
        if chosen == "sdkmanager"
        else fetch_direct(sdk_root, force)
    )

    st = status(sdk_root)
    if not st["ready"]:
        raise RuntimeError(f"安装后仍缺文件：emulator={st['emulator']} adb={st['adb']}")
    print(f"  emulator.exe  {st['emulator']}")
    print(f"  adb.exe       {st['adb']}")
    return {**result, "dry_run": False}
