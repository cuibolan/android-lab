"""sys-img 系统镜像的获取与校验。

Google 的 sys-img 直链格式长期稳定：

    https://dl.google.com/android/repository/sys-img/{tag}/x86_64-{api}_r{rev}.zip

解开后是一个 ``x86_64/`` 目录（``system.img`` / ``vendor.img`` / ``build.prop``
等），AVD ``config.ini`` 的 ``image.sysdir.1`` 必须指向这个目录本身，
所以本项目统一解到 ``images/sysimg-{api}-r{rev}/x86_64``。

本模块只做下载、解压、读 build.prop 三件事，不碰 AVD。
"""
from __future__ import annotations

import re
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from .config import IMAGES_DIR, Config

BASE_URL = "https://dl.google.com/android/repository/sys-img"
ABI = "x86_64"


# ---- 路径 / 直链推断 ----
def parse_api_rev(sysdir: str) -> tuple[int | None, int | None]:
    """从 ``...\\images\\sysimg-34-r14\\x86_64`` 里取出 (34, 14)。"""
    if not sysdir:
        return None, None
    m = re.search(r"sysimg-(\d+)-r(\d+)", sysdir)
    if not m:
        return None, None
    return int(m.group(1)), int(m.group(2))


def target_dir(api: int, rev: int) -> Path:
    return IMAGES_DIR / f"sysimg-{api}-r{rev:02d}"


def download_url(tag: str, api: int, rev: int) -> str:
    # Google 的 rev 是两位补零：x86_64-34_r14.zip / x86_64-33_r09.zip
    return f"{BASE_URL}/{tag}/{ABI}-{api}_r{rev:02d}.zip"


def resolve(cfg: Config, key: str) -> dict:
    """把 lab.json 的一条镜像登记解析成 {api, rev, tag, url, dest, sysdir}。"""
    images = cfg.images
    if key not in images:
        raise KeyError(f"lab.json 的 images 里没有 {key!r}（现有：{', '.join(images) or '空'}）")
    info = images[key]
    tag = info.get("tag", "google_apis_playstore")
    api = int(info.get("api") or 0)
    rev = int(info.get("rev") or 0)
    if not api or not rev:
        api2, rev2 = parse_api_rev(info.get("sysdir", ""))
        api, rev = api or api2, rev or rev2
    if not api or not rev:
        raise ValueError(
            f"{key} 缺 api/rev：请在 lab.json 里补 \"rev\": 14，"
            f"或让 sysdir 目录名保持 sysimg-{{api}}-r{{rev}} 格式"
        )
    dest = target_dir(api, rev)
    return {
        "api": api,
        "rev": rev,
        "tag": tag,
        "url": download_url(tag, api, rev),
        "dest": dest,
        "sysdir": dest / ABI,
    }


# ---- 下载 ----
def download(url: str, dest_zip: Path, force: bool = False) -> Path:
    """下载到 dest_zip，先写 .part 再改名，中断不会留下半个文件。"""
    if dest_zip.exists() and not force:
        print(f"  已有压缩包，跳过下载：{dest_zip}")
        return dest_zip
    dest_zip.parent.mkdir(parents=True, exist_ok=True)
    part = dest_zip.with_suffix(dest_zip.suffix + ".part")
    print(f"  下载 {url}")
    try:
        with urllib.request.urlopen(url, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            step = 0
            with open(part, "wb") as fh:
                while True:
                    chunk = resp.read(1 << 20)
                    if not chunk:
                        break
                    fh.write(chunk)
                    done += len(chunk)
                    if total:
                        pct = done * 100 // total
                        if pct >= step:
                            print(f"\r  {pct:3d}%  {done / 1048576:.0f}/{total / 1048576:.0f} MB", end="")
                            step = pct + 5
        print()
    except urllib.error.HTTPError as e:
        part.unlink(missing_ok=True)
        raise RuntimeError(
            f"下载失败 HTTP {e.code}：{url}\n"
            f"  检查 tag/api/rev 是否正确，或该版本是否仍在下架列表里"
        ) from e
    except urllib.error.URLError as e:
        part.unlink(missing_ok=True)
        raise RuntimeError(
            f"网络不可达：{e.reason}\n"
            f"  dl.google.com 在部分网络下需要代理；也可手动下载后放到 {dest_zip}"
        ) from e
    part.replace(dest_zip)
    return dest_zip


# ---- 解压 ----
def extract(zip_path: Path, dest: Path, force: bool = False) -> Path:
    """把 zip 里的 x86_64/ 解到 dest/x86_64，返回 x86_64 目录。

    官方 zip 顶层就是 ``x86_64/``；若发现别的顶层名，原样保留，
    避免因为包结构微调把镜像解到意想不到的位置。
    """
    out = dest / ABI
    if out.exists() and not force:
        print(f"  镜像目录已存在，跳过解压：{out}")
        return out
    dest.mkdir(parents=True, exist_ok=True)
    print(f"  解压 -> {dest}")
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        top = {n.split("/", 1)[0] for n in names if n}
        if top == {ABI}:
            zf.extractall(dest)
        else:
            print(f"  [warn] 包内顶层不是单个 {ABI}/（实际：{sorted(top)}），按原结构解压")
            zf.extractall(dest)
    return out


# ---- 校验 ----
def read_build_prop(sysdir: Path) -> dict:
    """读 build.prop 里与本项目相关的几个键。

    注意镜像里的 ABI 列表键是 ``ro.system.product.cpu.abilist``，
    不是运行时 ``getprop ro.product.cpu.abilist`` 那个名字。
    """
    keys = (
        "ro.system.product.cpu.abilist",
        "ro.product.cpu.abilist",
        "ro.dalvik.vm.native.bridge",
        "ro.enable.native.bridge.exec",
        "ro.build.version.release",
        "ro.build.version.sdk",
    )
    out: dict[str, str] = {}
    prop = sysdir / "build.prop"
    if not prop.exists():
        return out
    for line in prop.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k in keys:
            out[k] = v.strip()
    return out


def describe(sysdir: Path) -> str:
    """给出一行人话结论：这镜像能不能跑 ARM-only 应用。

    判据以 native bridge 为主：``ro.dalvik.vm.native.bridge`` 非 0 就说明
    dalvik 能把 ARM 指令转给 x86 执行；abilist 里带 arm64-v8a 作佐证。
    """
    props = read_build_prop(sysdir)
    abi = props.get("ro.system.product.cpu.abilist") or props.get("ro.product.cpu.abilist", "")
    bridge = props.get("ro.dalvik.vm.native.bridge", "")
    sdk = props.get("ro.build.version.sdk", "?")
    rel = props.get("ro.build.version.release", "?")
    has_bridge = bool(bridge) and bridge not in ("0", "none")
    arm = has_bridge or "arm64-v8a" in abi or "armeabi" in abi
    return (
        f"Android {rel} (API{sdk})  abilist={abi or '未知'}  "
        f"native.bridge={bridge or '0'}  "
        f"{'带 ARM 转译，可装 ARM-only APK' if arm else '无 ARM 转译，只能装 x86_64 应用'}"
    )
