"""root 工具编排（KernelSU / KernelSU-Next / FinaSU / BakaSU 等 LKM 方案）。

上游仓库：``imkamaran/avd-kernelsu-x86_64-MultiSU``，每个变体的 Release 里发布
与其内核精确匹配的 ``kernelsu.ko``、``ksud``、``ksuinit`` 和编排脚本 ``avd-ksu.py``。

本模块只做**薄编排**，不重写 ramdisk 补丁逻辑：

* 首次调用时把上游编排脚本 ``avd-ksu.py`` 按 release tag 缓存到
  ``tools/avd-root/<tag>/``（``tools/`` 已 gitignore，不进仓库、不进 Release zip）；
* 之后以子进程调用该脚本；ramdisk 补丁、资产下载、SHA256 校验都由上游完成；
* 上游的 ``.ko`` / ``ksud`` / ``ksuinit`` 等 GPL 产物在运行时由上游按需下载到其
  自身缓存目录，本仓库不内置、不重分发。

变体由调用方自选，见 :data:`VARIANTS`；默认 :data:`DEFAULT_VARIANT`。
"""
from __future__ import annotations

import json
import os
import platform
import socket
import struct
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .config import ROOT

REPO = "imkamaran/avd-kernelsu-x86_64-MultiSU"
CACHE_DIR = ROOT / "tools" / "avd-root"
SCRIPT_NAME = "avd-ksu.py"

# 代理探测结果缓存：_UNSET 表示未探测；None 表示无代理（直连）；其余为 http://host:port
_PROXY_UNSET = object()
_proxy_cached: object = _PROXY_UNSET

VARIANTS = ("kernelsu", "kernelsu-next", "kernelsu-next-susfs", "finasu", "bakasu")
DEFAULT_VARIANT = "finasu"

# 本项目维护的两套镜像 → 上游 targets 表里的 target id（仅作提示/校验用，
# 上游脚本实际按镜像里的 kernel-ranchu 精确匹配）。
TARGET_BY_API = {
    33: "a13-api33-5.15",
    34: "a14-api34-6.1",
}


# ---- 本机代理探测 ----
def _tcp_listening(host: str, port: int, timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _proxy_reachable(proxy_url: str) -> bool:
    """经代理对 GitHub 做一次短 HTTPS 探测；能建立 HTTP 连接即视为可用（403 匿名限流也算通）。"""
    try:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
        req = urllib.request.Request(
            "https://api.github.com",
            headers={"User-Agent": "android-lab", "Accept": "application/vnd.github+json"})
        with opener.open(req, timeout=5) as resp:
            return 200 <= resp.status < 500
    except Exception:
        return False


def _detect_proxy() -> str | None:
    """返回可用代理 URL（http://host:port）；探测不到返回 None（走直连）。

    顺序：环境变量 > Windows 注册表 ProxyServer（忽略其开关）> 常见本地端口。
    每个候选先确认本地端口在监听，再经代理访问 GitHub 验证可达。结果一次性缓存。
    """
    global _proxy_cached
    if _proxy_cached is not _PROXY_UNSET:
        return None if _proxy_cached is None else str(_proxy_cached)

    candidates: list[str] = []
    for var in ("HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        if os.environ.get(var):
            candidates.append(os.environ[var])

    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
            try:
                server, _ = winreg.QueryValueEx(key, "ProxyServer")
                for part in str(server).split(";"):
                    part = part.strip()
                    if "=" in part:
                        part = part.split("=", 1)[1]
                    if part:
                        candidates.append("http://" + part)
            finally:
                winreg.CloseKey(key)
        except OSError:
            pass

    for p in ("7890", "7897", "7891", "10809", "10808", "1080", "8888"):
        candidates.append(f"http://127.0.0.1:{p}")

    seen: set[str] = set()
    chosen: str | None = None
    for cand in candidates:
        if cand in seen:
            continue
        seen.add(cand)
        parsed = urllib.parse.urlparse(cand if "://" in cand else "http://" + cand)
        host, port = parsed.hostname, parsed.port
        if not host or not port:
            continue
        if not _tcp_listening(host, port):
            continue
        if _proxy_reachable(cand):
            chosen = cand
            break

    _proxy_cached = chosen
    return chosen


def _opener() -> urllib.request.OpenerDirector:
    proxy = _detect_proxy()
    if proxy:
        return urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    return urllib.request.build_opener()


def manual_hint(release_url: str, dest: Path, asset_label: str) -> None:
    """自动下载失败后的手动兜底：给出 release 链接、落盘目录与复用说明。"""
    print("  [手动兜底] 自动下载失败（网络不可达或超时），可改用浏览器下载：", flush=True)
    print(f"    release 页面：{release_url}", flush=True)
    print(f"  下载 {asset_label} 后放入目录：", flush=True)
    print(f"    {dest.parent}", flush=True)
    print("  文件放好后重新执行即可复用本地缓存，无需 --force。", flush=True)


# ---- Release 解析 ----
def http_json(url: str, retries: int = 3) -> dict | list:
    last: Exception | None = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(
                url,
                headers={"Accept": "application/vnd.github+json", "User-Agent": "android-lab"},
            )
            tok = os.environ.get("GITHUB_TOKEN")
            if tok:
                req.add_header("Authorization", f"Bearer {tok}")
            with _opener().open(req, timeout=60) as resp:
                return json.load(resp)
        except Exception as e:  # 网络抖动 / 大响应截断，重试一次
            last = e
    raise RuntimeError(f"请求 GitHub 失败：{last}")


def _download(url: str, dest: Path, expect: int | None = None, retries: int = 3,
              manual_url: str | None = None) -> None:
    """一次性读入内存落盘（脚本仅几十 KB），带大小校验与重试，绕开分块读取截断。"""
    last: Exception | None = None
    for attempt in range(retries):
        try:
            if attempt > 0:
                print(f"  重试下载 {dest.name}（第 {attempt + 1} 次）…", flush=True)
            else:
                print(f"  正在下载 {dest.name}…", flush=True)
            req = urllib.request.Request(url, headers={"User-Agent": "android-lab"})
            with _opener().open(req, timeout=120) as resp:
                data = resp.read()
            if expect and len(data) != expect:
                raise RuntimeError(f"大小不符：下载 {len(data)}，期望 {expect}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            return
        except Exception as e:
            last = e
            print(f"  下载第 {attempt + 1}/{retries} 次失败：{e}", flush=True)
    if manual_url:
        manual_hint(manual_url, dest, dest.name)
    raise RuntimeError(f"下载失败（重试 {retries} 次）：{last}")


def _version_key(tag: str):
    """把 ``finasu-v1.8.0`` 拆成可比较的版本元组，便于新旧排序。"""
    v = tag.split("-", 1)[1] if "-" in tag else tag
    parts: list[tuple[int, object]] = []
    for seg in v.lstrip("v").split("."):
        try:
            parts.append((0, int(seg)))
        except ValueError:
            parts.append((1, seg))
    return parts


def _variant_of(tag: str) -> str | None:
    """把 release tag 归属到具体变体；长变体名优先，避免 ``kernelsu-`` 误吞 ``kernelsu-next-``。"""
    for v in sorted(VARIANTS, key=len, reverse=True):
        if tag.startswith(f"{v}-"):
            return v
    return None


def find_release(variant: str, version: str | None = None) -> dict:
    """挑出指定变体的 release：给了 version 就精确匹配，否则取最新非 prerelease。

    先打轻量的 ``/tags`` 端点（只含名称，响应小、本机网络不会截断），再对命中
    的单个 tag 打 ``/releases/tags/{tag}`` 取资产明细；不直接用体积大的
    ``/releases`` 列表端点。
    """
    prefix = f"{variant}-"
    if variant not in VARIANTS:
        raise ValueError(f"未知变体 {variant!r}（可选：{', '.join(VARIANTS)}）")

    print(f"  正在查询上游 {variant} 的 release 列表…", flush=True)
    tags = http_json(f"https://api.github.com/repos/{REPO}/tags?per_page=30")
    names = [t["name"] for t in tags if _variant_of(t["name"]) == variant]

    if version is not None:
        target = f"{prefix}{version}"
        if target not in names:
            raise RuntimeError(f"上游仓库 {REPO} 里找不到 {target}")
        return _release_detail(target)

    names.sort(key=_version_key, reverse=True)
    pre: dict | None = None
    for tag in names:
        rel = _release_detail(tag)
        if rel.get("draft"):
            continue
        if rel.get("prerelease"):
            if pre is None:
                pre = rel
            continue
        return rel  # 非 prerelease 即最高版本（已按版本降序）

    if pre is not None:
        return pre
    raise RuntimeError(f"上游仓库 {REPO} 里找不到 {variant} 的 release")


def _release_detail(tag: str) -> dict:
    return http_json(f"https://api.github.com/repos/{REPO}/releases/tags/{tag}")


# ---- 脚本缓存 ----
def _cached_script(variant: str) -> tuple[Path, str] | None:
    """扫描本地 ``<variant>-*/avd-ksu.py``，返回版本最新的一份；没有则 None。"""
    if not CACHE_DIR.exists():
        return None
    cands: list[tuple[Path, str]] = []
    for d in CACHE_DIR.iterdir():
        if _variant_of(d.name) == variant:
            p = d / SCRIPT_NAME
            if p.exists():
                cands.append((p, d.name))
    if not cands:
        return None

    cands.sort(key=lambda item: _version_key(item[1]))
    return cands[-1]


def ensure_script(variant: str = DEFAULT_VARIANT, version: str | None = None,
                  force: bool = False) -> tuple[Path, str]:
    """确保上游 ``avd-ksu.py`` 已缓存到本地，返回 (脚本路径, release tag)。

    未指定版本且非强制更新时，优先复用本地已缓存的脚本，避免每次都打
    GitHub Release 列表 API（本机网络偶发截断该大响应）。
    """
    if version is None and not force:
        cached = _cached_script(variant)
        if cached:
            print(f"  上游脚本已缓存：{cached[0]}", flush=True)
            return cached

    print("  本地未缓存上游脚本，正在联网解析上游 release…", flush=True)
    try:
        rel = find_release(variant, version)
    except Exception:
        manual_hint(f"https://github.com/{REPO}/releases",
                    CACHE_DIR / "<release-tag>" / SCRIPT_NAME, SCRIPT_NAME)
        raise
    tag = rel["tag_name"]
    asset = next((a for a in rel["assets"] if a["name"] == SCRIPT_NAME), None)
    if asset is None:
        raise RuntimeError(f"release {tag} 里没有 {SCRIPT_NAME}（资产："
                           f"{', '.join(a['name'] for a in rel['assets'])}）")

    dest = CACHE_DIR / tag / SCRIPT_NAME
    if dest.exists() and not force:
        print(f"  上游脚本已缓存：{dest}", flush=True)
        return dest, tag

    release_url = f"https://github.com/{REPO}/releases/tag/{tag}"
    _download(asset["browser_download_url"], dest, expect=asset["size"], manual_url=release_url)
    print(f"  已下载上游脚本 {tag} -> {dest}", flush=True)
    return dest, tag


def host_triple() -> tuple[str, str]:
    """对齐上游 host triple 判定，用于选当前平台的 ksud 二进制。"""
    arch = "aarch64" if platform.machine().lower() in ("arm64", "aarch64") else "x86_64"
    if sys.platform == "win32":
        return "x86_64-pc-windows-gnu", ".exe"
    if sys.platform == "darwin":
        return f"{arch}-apple-darwin", ""
    return f"{arch}-unknown-linux-musl", ""


def prefetch_assets(variant: str, tag: str, force: bool = False) -> Path:
    """把 patch 所需 release 资产预取到本地目录，供 `--assets-dir` 使用。

    绕开上游脚本自身的 `/releases` 大列表端点（本机网络对该大响应偶发截断）：
    本层按 tag 打单条详情拿资产清单，再把 targets 表、校验和、当前平台 ksud、
    ksuinit、本项目支持目标（a13/a14）的 `.ko` 落到本地目录；上游 Assets 在 local
    模式下直接读文件，不再回连 API。
    """
    rel = _release_detail(tag)
    ver = version_tag(tag)
    triple, ext = host_triple()
    assets = {x["name"]: x for x in rel["assets"]}

    # 本层只对接 TARGET_BY_API 里的镜像（a13/a14），其余 api 的 .ko 不预取。
    supported = {"-".join(t.split("-")[:2]) for t in TARGET_BY_API.values()}
    ko_names = [
        n for n in assets
        if n.endswith("_kernelsu.ko")
        and "-".join(n.split("_")[0].split("-")[:2]) in supported
    ]
    wanted = [
        "avd-targets.json",
        "SHA256SUMS",
        f"ksud-{variant}-{ver}-{triple}{ext}",
        f"ksuinit-x86_64-{variant}-{ver}",
        *ko_names,
    ]

    out = CACHE_DIR / "assets" / ver
    out.mkdir(parents=True, exist_ok=True)
    release_url = f"https://github.com/{REPO}/releases/tag/{tag}"
    for name in wanted:
        asset = assets.get(name)
        if asset is None:
            continue  # 个别变体缺 ksuinit/某平台 ksud，留给上游本地模式报错
        dest = out / name
        if dest.exists() and not force and dest.stat().st_size == asset["size"]:
            continue
        _download(asset["browser_download_url"], dest, expect=asset["size"], manual_url=release_url)
        print(f"  资产: {name}", flush=True)
    return out


# ---- 管理器 APK（与 root 工具分开发布，运行时按需下载缓存）----
# 外部仓库：manager APK 在该变体自己的 release，tag 与 root 版本同名（如 v1.8.0）。
MANAGER_EXTERNAL_REPO = {
    "finasu": "LyraVoid/FinaSU",
    "kernelsu": "tiann/KernelSU",
    "kernelsu-next": "KernelSU-Next/KernelSU-Next",
}
# 随 MultiSU 自身 root release 分发：APK 就在当前 root tag 的资产里，不在外部仓库。
MANAGER_BUNDLED = {"kernelsu-next-susfs", "bakasu"}

# 挑选 APK 时排除的非 x86_64 / 非通用架构与变体后缀。
_MANAGER_SKIP_ARCH = ("arm64-v8a", "armeabi", "riscv", "wear")


def _pick_manager_apk(assets: list[dict]) -> dict | None:
    """从 release 资产里挑最合适的管理器 APK：优先 x86_64，其次 universal。

    排除 spoofed 变体与 arm64/armv7/riscv/wear 等非 x86_64 包；返回 None 表示无可用候选。
    """
    def score(name: str) -> int:
        n = name.lower()
        if not n.endswith("-release.apk"):
            return -1
        if "spoofed" in n:
            return -1
        if any(a in n for a in _MANAGER_SKIP_ARCH):
            return -1
        if "x86_64" in n:
            return 2
        if "universal" in n:
            return 1
        return 0

    best: dict | None = None
    best_score = -1
    for asset in assets:
        s = score(asset["name"])
        if s > best_score:
            best, best_score = asset, s
    return best


def ensure_manager_apk(variant: str, version: str, force: bool = False,
                      root_tag: str | None = None) -> Path:
    """下载并缓存对应变体的管理器 APK，返回本地路径。

    ``version`` 为不带变体前缀的上游版本（如 ``v1.8.0``）。外部仓库 manager tag 与
    之同名；bundled 变体从 ``root_tag``（MultiSU 当前 release）的资产里挑 APK。
    只挑 ``*-release.apk``，跳过 kernel-bundle.zip / 调试包 / 其他架构包。APK 不入库、
    不进 Release zip，仅落本地 ``tools/avd-root/managers/<version>/``。
    本地已缓存则直接复用，不再打 GitHub API（规避本机共享出口匿名限流）。
    """
    dest_dir = CACHE_DIR / "managers" / version
    if not force:
        cached = next(dest_dir.glob("*-release.apk"), None)
        if cached and cached.stat().st_size > 0:
            print(f"  管理器 APK 已缓存：{cached}", flush=True)
            return cached

    if variant in MANAGER_EXTERNAL_REPO:
        repo = MANAGER_EXTERNAL_REPO[variant]
        rel = http_json(f"https://api.github.com/repos/{repo}/releases/tags/{version}")
        apk = _pick_manager_apk(rel["assets"])
        manager_url = f"https://github.com/{repo}/releases/tag/{version}"
    elif variant in MANAGER_BUNDLED:
        if not root_tag:
            raise RuntimeError(f"变体 {variant} 的 manager 随 root release 分发，缺少 root tag")
        rel = _release_detail(root_tag)
        apk = _pick_manager_apk(rel["assets"])
        manager_url = f"https://github.com/{REPO}/releases/tag/{root_tag}"
    else:
        raise RuntimeError(
            f"变体 {variant} 暂未接入管理器 APK 下载，请手动安装对应上游管理器"
        )

    if apk is None:
        raise RuntimeError(
            f"release 里没有合适的 release APK（资产："
            f"{', '.join(a['name'] for a in rel['assets'])}）"
        )

    dest = dest_dir / apk["name"]
    if dest.exists() and not force and dest.stat().st_size == apk["size"]:
        print(f"  管理器 APK 已缓存：{dest}", flush=True)
        return dest
    _download(apk["browser_download_url"], dest, expect=apk["size"], manual_url=manager_url)
    print(f"  管理器 APK: {apk['name']}", flush=True)
    return dest


def version_tag(tag: str) -> str:
    """从 ``finasu-v1.8.0`` 拆出上游 patch/ksud 要的 ``v1.8.0``。"""
    return tag.split("-", 1)[1] if "-" in tag else tag


def match_target(api: int) -> str:
    """按 API level 给上游 target id 提示；匹配不到返回空串。"""
    return TARGET_BY_API.get(int(api), "")


def _kernel_release(kernel_path: Path) -> str:
    """复刻上游 bzImage 解析：取内核版本字符串（HdrS 偏移）；读不到返回空串。"""
    try:
        data = kernel_path.read_bytes()[:0x10000]
        if data[0x202:0x206] != b"HdrS":
            return ""
        off = struct.unpack_from("<H", data, 0x20E)[0] + 0x200
        end = data.index(b"\0", off)
        return data[off:end].decode(errors="replace").split(" ")[0]
    except (OSError, ValueError, IndexError, struct.error):
        return ""


def verify_target(sysdir: Path | str, assets_dir: Path) -> bool:
    """patch 前预校验当前镜像内核是否在缓存 targets 表内；仅提示，不阻断。

    返回 True 表示匹配（或缺信息放行）；False 表示明确不匹配，已打印告警。
    镜像内核随 SDK 更新可能变更，缓存的旧 ``.ko`` 会失配，这里提前提示。
    """
    sysdir = Path(sysdir) if sysdir else Path()
    targets_file = assets_dir / "avd-targets.json"
    if not sysdir.exists() or not targets_file.exists():
        return True  # 缺信息，交给上游脚本判断
    kernel = _kernel_release(sysdir / "kernel-ranchu")
    if not kernel:
        print("  [warn] 读不到镜像 kernel-ranchu 版本，跳过内核匹配预校验")
        return True
    try:
        targets = json.loads(targets_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"  [warn] targets 表读取失败，跳过预校验：{e}")
        return True
    for t in targets.get("targets", []):
        build_id = str(t.get("build_id", ""))
        if kernel == t.get("kernel_release") or (
            build_id and kernel.endswith("-ab" + build_id)
        ):
            print(f"  内核匹配：{kernel} -> {t.get('id')}")
            return True
    known = ", ".join(
        f"{t.get('id')}: {t.get('kernel_release')}" for t in targets.get("targets", [])
    )
    print(f"  [warn] 当前镜像内核 {kernel} 不在缓存 targets 表内：\n    {known}")
    print("  镜像内核可能已随 SDK 更新变更；建议 --force 重取资产后再 patch。")
    return False


# ---- 离线 / 缓存探测（供 CLI 给出友好报错）----
def is_network_error(exc: Exception) -> bool:
    """判断异常是否网络不可达类（DNS / 超时 / 断连 / SSL EOF / 代理拒绝）。"""
    if isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError, OSError)):
        return True
    msg = str(exc).lower()
    return any(k in msg for k in ("timed out", "timeout", "eof", "reset", "unreachable",
                                  "ssl", "connection", "proxy", "temporary failure"))


def has_cached_script(variant: str) -> bool:
    """本地是否已有该变体的上游脚本缓存。"""
    return _cached_script(variant) is not None


def has_cached_assets(version: str) -> bool:
    """本地是否已有该版本的 root 资产（targets 表 + 二进制）缓存。"""
    d = CACHE_DIR / "assets" / version
    return d.exists() and (d / "avd-targets.json").exists()


def has_cached_manager(variant: str, version: str) -> bool:
    """本地是否已有该变体/版本的管理器 APK 缓存。"""
    d = CACHE_DIR / "managers" / version
    return d.exists() and next(d.glob("*-release.apk"), None) is not None


# ---- 子进程调用 ----
def env_for(sdk_root: Path) -> dict:
    """上游脚本靠这些环境变量找 SDK 与 AVD，对齐 EmulatorBackend 的 _env。"""
    sdk_root = Path(sdk_root)
    env = dict(os.environ)
    env["ANDROID_SDK_ROOT"] = str(sdk_root)
    env["ANDROID_HOME"] = str(sdk_root)
    env["ANDROID_AVD_HOME"] = str(sdk_root / "avd")
    return env


def run(script: Path, args: list[str], env: dict | None = None) -> int:
    """以子进程跑上游脚本，透传标准输入输出，返回退出码。"""
    cmd = [sys.executable, str(script), *args]
    print("  > " + " ".join(cmd))
    proc = subprocess.run(cmd, env=env)
    return proc.returncode


def patch_args(rest: list[str], variant: str, tag: str, avd: str | None = None,
               assets_dir: Path | None = None, allow_shell: bool = True) -> list[str]:
    """自动补齐本层解析的参数：patch 补 --variant/--version/--assets-dir/--allow-shell；
    需要 AVD 的子命令补 --avd；start 补 --cold（冷启动，不加载旧快照）。"""
    args = list(rest)
    if not args:
        return args
    cmd = args[0]

    if cmd == "patch":
        if "--variant" not in args:
            args += ["--variant", variant]
        if "--version" not in args:
            args += ["--version", version_tag(tag)]
        if assets_dir and "--assets-dir" not in args:
            args += ["--assets-dir", str(assets_dir)]
        if allow_shell and "--allow-shell" not in args:
            args += ["--allow-shell"]

    if cmd in ("patch", "restore", "status", "start") and avd:
        if "--avd" not in args and "--image-dir" not in args:
            args += ["--avd", avd]

    if cmd == "start" and not any(
        a in args for a in ("--cold", "--no-snapshot", "--no-snapshot-load",
                             "--no-snapshot-save", "--wipe-data", "--wipe")
    ):
        # LKM 补丁依赖冷启动：加载旧 Quick Boot 快照会让补丁不生效。
        args += ["--cold"]
    return args
