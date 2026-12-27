"""android-lab 命令行入口。

单一后端：官方 Android Emulator（AVD + Google sys-img）。
镜像只维护两套：Android 14 (API34, google_apis_playstore, 带 ARM 转译)
与 Android 13 (API33, 同 tag，无转译，作对照)。切换靠改 lab.json 的
emulator.sysdir，启动时自动同步进 AVD 的 config.ini。

用法示例：
    python cli.py doctor
    python cli.py emu status
    python cli.py emu start --gui
    python cli.py emu start --gui --wipe
    python cli.py emu info
    python cli.py emu shell getprop ro.product.cpu.abilist
    python cli.py emu su id
    python cli.py emu shot shot.png
    python cli.py emu stop
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from core import avd as avdlib
from core import avd_root as avdroot
from core import images as imagelib
from core import sdk as sdklib
from core.adb import AdbClient
from core.config import CONFIG_FILE, IMAGES_DIR, ROOT, load_config
from core.emulator import EmulatorBackend


def _open() -> tuple[object, EmulatorBackend, AdbClient]:
    """加载配置、后端与 adb 三件套，顺带打印配置告警。"""
    cfg = load_config()
    for w in cfg.sanity_check():
        print(f"[warn] {w}")
    b = EmulatorBackend(cfg)
    return cfg, b, AdbClient(b.adb_exe, host=b.host, port=b.port,
                             alt_serial=f"emulator-{b.console_port}")


def cmd_doctor(args: argparse.Namespace) -> None:
    cfg, b, _ = _open()
    print("== 工具路径 ==")
    for label, path in (("emulator.exe", b.emu), ("adb.exe", b.adb_exe)):
        print(f"  {label:<14} {'OK ' if Path(path).exists() else '缺失'} {path}")
    print("== 版本 ==")
    print(f"  emulator       {b.version() or '不可用'}")
    print("== AVD ==")
    print(f"  名称           {b.avd}")
    print(f"  已物化         {avdlib.exists(b.sdk_root, b.avd)}"
          f"（缺了会在 start 时按 config/avd 模板自动创建）")
    print(f"  config.ini     {b._avd_dir() / 'config.ini'}")
    print(f"  lab.json 镜像  {b.sysdir}")
    ini = b._avd_dir() / "config.ini"
    want = (b.sysdir or "").replace("\\", "/").rstrip("/") + "/"
    if ini.exists():
        cur = ""
        for line in ini.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.strip().startswith("image.sysdir.1"):
                cur = line.split("=", 1)[1].strip() if "=" in line else ""
        same = cur == want
        print(f"  config.ini 值  {cur}")
        print(f"  同步状态       {'一致' if same else '不一致（下次 start 会自动改写）'}")
    print(f"  镜像目录存在   {Path(b.sysdir).exists()}")
    print("== 维护的镜像 ==")
    cur = str(Path(b.sysdir).parent) if b.sysdir else ""
    for key, info in sorted(cfg.images.items()):
        sd = info.get("sysdir", "")
        mark = "  <- 当前" if str(Path(sd).parent) == cur else ""
        arm = "带ARM转译" if info.get("arm_translation") else "无ARM转译"
        print(f"  {key:<4} API{info.get('api')}  {arm}  存在={Path(sd).exists()}{mark}")
        print(f"       {sd}")
    print("== 端口 ==")
    print(f"  console        {b.console_port}")
    print(f"  adb            {b.port}")
    print("== 运行状态 ==")
    print(f"  运行中         {b.running()}")


def cmd_emu_status(args: argparse.Namespace) -> None:
    cfg, b, adb = _open()
    if not b.available:
        print("emulator.exe 未找到（先准备 SDK root）")
        return
    print(f"emulator: {b.version()}")
    print(f"AVD: {b.avd}  运行中={b.running()}  "
          f"控制台 {b.console_port} / adb {b.port}")
    print(f"adb 目标 {adb.serial}  状态: {adb.state()}")


def cmd_emu_start(args: argparse.Namespace) -> None:
    cfg, b, adb = _open()
    # 命令行覆盖优先于 lab.json：内存 / 图形档位 / Vulkan。
    if args.memory_mb:
        b.raw["memory_mb"] = args.memory_mb
    if args.gpu:
        b.raw["gpu"] = args.gpu
    if args.vulkan:
        b.raw["vulkan"] = args.vulkan
    rc, out, err = b.start(headless=not args.gui, wipe=args.wipe)
    print(f"启动 {b.avd} (rc={rc})")
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    if rc == 0:
        # 开机后校正 captive portal 探测端点；容错，不阻断启动。
        if adb.wait_boot(timeout=120):
            print(f"portal 探测端点: {adb.fix_captive_portal()}")
        else:
            print("[warn] 等待开机超时，跳过 portal 校正（可稍后 emu shell 检查）")
    sys.exit(rc)


def cmd_emu_stop(args: argparse.Namespace) -> None:
    cfg, b, _ = _open()
    rc, out, err = b.stop()
    print(f"停止 {b.avd} (rc={rc}) {out}")
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_emu_connect(args: argparse.Namespace) -> None:
    cfg, b, adb = _open()
    rc, out, err = adb.connect()
    print(out or err)
    sys.exit(rc)


def cmd_emu_info(args: argparse.Namespace) -> None:
    cfg, b, adb = _open()
    print(f"AVD: {b.avd}  运行中={b.running()}  sysdir={b.sysdir}")
    adb.connect()
    for k, v in adb.device_info().items():
        print(f"{k}: {v}")
    print(f"shell id: {adb.whoami()}")


def cmd_emu_shell(args: argparse.Namespace) -> None:
    cfg, b, adb = _open()
    adb.connect()
    rc, out, err = adb.shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_emu_su(args: argparse.Namespace) -> None:
    cfg, b, adb = _open()
    adb.connect()
    rc, out, err = adb.su_shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_emu_shot(args: argparse.Namespace) -> None:
    cfg, b, adb = _open()
    adb.connect()
    rc, path = adb.screenshot(Path(args.out))
    print(f"截图 -> {path} (rc={rc})")


def cmd_emu_shared(args: argparse.Namespace) -> None:
    """主机 shared/ ↔ 设备 /sdcard/shared 双向同步（adb push/pull，非实时挂载）。"""
    cfg, b, adb = _open()
    if not b.running():
        print("引擎未运行，先 emu start")
        sys.exit(1)
    adb.connect()
    state = adb.state()
    if state != "device":
        print(f"设备未就绪（adb 状态: {state}）")
        sys.exit(1)

    local = cfg.shared_dir
    remote = cfg.shared_remote
    local.mkdir(parents=True, exist_ok=True)

    if args.action == "push":
        adb.ensure_remote_dir(remote)
        print(f"推送主机 -> 设备：{local}  ->  {remote}")
        rc, out, err = adb.push_dir(local, remote, timeout=300)
        print(out or err)
        sys.exit(rc)
    else:
        print(f"拉取设备 -> 主机：{remote}  ->  {local}")
        rc, out, err = adb.pull_dir(remote, local, timeout=300)
        print(out or err)
        sys.exit(rc)


def _write_sysdir(value: str) -> None:
    """把 emulator.sysdir 写回 lab.json，保持缩进与中文不转义。"""
    import json

    data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    data.setdefault("emulator", {})["sysdir"] = value
    CONFIG_FILE.write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def cmd_emu_fetch_sdk(args: argparse.Namespace) -> None:
    """下载 emulator 与 platform-tools 到本项目 sdk/，可走 sdkmanager 或直下 zip。"""
    cfg = load_config()
    sdk_root = Path(args.sdk_root) if args.sdk_root else Path(
        cfg.emulator.get("sdk_root") or ROOT / "sdk"
    )
    mode = "direct" if args.direct else ("sdkmanager" if args.sdkmanager else "auto")
    print("== Android SDK 组件 ==")
    try:
        sdklib.fetch(
            sdk_root,
            mode=mode,
            force=args.force,
            cmdline_build=args.cmdline_build,
            dry_run=args.dry_run,
        )
    except Exception as e:  # 网络、XML 结构变化、权限都可能挂，给出类型方便排查
        print(f"  [失败] {type(e).__name__}: {e}")
        sys.exit(1)
    if not args.dry_run:
        print("\n下一步：python cli.py emu provision a14 --set    # 拉系统镜像并设为当前")


def cmd_emu_provision(args: argparse.Namespace) -> None:
    """按 lab.json 的登记下载并解压官方 sys-img。"""
    cfg = load_config()
    if args.all:
        keys = list(cfg.images)
        if not keys:
            print("lab.json 的 images 段是空的，没有可拉取的镜像")
            return
    elif args.key:
        keys = [args.key]
    else:
        print(f"用法：emu provision <key> | --all    现有镜像：{', '.join(cfg.images)}")
        sys.exit(2)

    for key in keys:
        try:
            info = imagelib.resolve(cfg, key)
        except (KeyError, ValueError) as e:
            print(f"[{key}] {e}")
            continue
        print(f"== {key}  API{info['api']} r{info['rev']:02d}  {info['tag']} ==")
        print(f"   sysdir {info['sysdir']}")
        if info["sysdir"].exists() and not args.force:
            print(f"   已就绪：{imagelib.describe(info['sysdir'])}")
            if args.set:
                _write_sysdir(str(info["sysdir"]))
                print(f"   已写入 lab.json：emulator.sysdir -> {info['sysdir']}")
                print("   换镜像后首次启动请擦数据：python cli.py emu start --gui --wipe")
            continue
        if args.dry_run:
            print(f"   [dry-run] {info['url']}")
            continue
        try:
            zip_path = IMAGES_DIR / f"sysimg-{info['api']}-r{info['rev']}.zip"
            imagelib.download(info["url"], zip_path, force=args.force)
            imagelib.extract(zip_path, info["dest"], force=args.force)
            print(f"   已就绪：{imagelib.describe(info['sysdir'])}")
        except RuntimeError as e:
            print(f"   [失败] {e}")
            continue
        print(f"   压缩包保留在 {zip_path}（约 {zip_path.stat().st_size / 1048576:.0f} MB，可删）")
        if args.set:
            _write_sysdir(str(info["sysdir"]))
            print(f"   已写入 lab.json：emulator.sysdir -> {info['sysdir']}")
            print("   换镜像后首次启动请擦数据：python cli.py emu start --gui --wipe")


def _root_fetch_hint(e: Exception, cached: bool) -> str:
    """root 资产拉取失败后的分类提示：区分网络不可达与上游无此资产。"""
    if avdroot.is_network_error(e):
        if cached:
            return "网络不可达；本地已有缓存，可离线沿用；--force 才会重新下载。"
        return "网络不可达且本地未缓存 root 资产；请联网后重跑，--force 可强制重取。"
    return "上游未提供对应资产：检查 --variant/--version 是否匹配，或先 --force 刷新 release 信息。"


def cmd_emu_root(args: argparse.Namespace) -> None:
    """子进程调用上游 avd-ksu.py，按需下载最新版脚本到本地缓存。"""
    cfg = load_config()
    b = EmulatorBackend(cfg)
    variant = args.variant or cfg.root.get("variant") or avdroot.DEFAULT_VARIANT
    version = args.version or cfg.root.get("version") or None
    try:
        script, tag = avdroot.ensure_script(variant, version, force=args.force)
    except Exception as e:
        print(f"  [失败] 上游脚本: {type(e).__name__}: {e}\n"
              f"  {_root_fetch_hint(e, avdroot.has_cached_script(variant))}")
        sys.exit(1)

    rest = [a for a in args.root_args if a]
    ver = avdroot.version_tag(tag)

    # 本层动作：下载并安装管理器 APK（不传给上游脚本）。
    if rest and rest[0] == "manager":
        try:
            apk = avdroot.ensure_manager_apk(variant, ver, force=args.force, root_tag=tag)
        except Exception as e:
            print(f"  [失败] 管理器 APK: {type(e).__name__}: {e}\n"
                  f"  {_root_fetch_hint(e, avdroot.has_cached_manager(variant, ver))}")
            sys.exit(1)
        adb = AdbClient(b.adb_exe, host=b.host, port=b.port,
                        alt_serial=f"emulator-{b.console_port}")
        adb.connect()
        rc, out, err = adb.install_apk(apk)
        print(out or err)
        sys.exit(rc)

    assets_dir = None
    try:
        if rest and rest[0] == "patch":
            assets_dir = avdroot.prefetch_assets(variant, tag, force=args.force)
            avdroot.verify_target(b.sysdir, assets_dir)
    except Exception as e:
        print(f"  [失败] 资产预取: {type(e).__name__}: {e}\n"
              f"  {_root_fetch_hint(e, avdroot.has_cached_assets(ver))}")
        sys.exit(1)

    rest = avdroot.patch_args(rest, variant, tag, b.avd,
                              assets_dir=assets_dir, allow_shell=not args.no_allow_shell)
    env = avdroot.env_for(b.sdk_root)
    sys.exit(avdroot.run(script, rest, env=env))


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="android-lab", description="自研安卓靶机控制层")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("doctor", help="环境、AVD 与镜像诊断").set_defaults(func=cmd_doctor)

    em = sub.add_parser("emu", help="官方 Android Emulator（AVD + sys-img）")
    emsub = em.add_subparsers(dest="em_cmd", required=True)

    def _em(name: str, func, help_: str = "") -> argparse.ArgumentParser:
        q = emsub.add_parser(name, help=help_)
        q.set_defaults(func=func)
        return q

    _em("status", cmd_emu_status, "后端与 adb 状态")
    _em("connect", cmd_emu_connect, "adb connect")
    _em("info", cmd_emu_info, "读取系统属性")

    ems = _em("start", cmd_emu_start, "启动 AVD")
    ems.add_argument("--gui", action="store_true", help="带窗口启动（默认无头）")
    ems.add_argument("--wipe", action="store_true", help="擦除用户数据冷启动（换镜像后必须）")
    ems.add_argument("--memory-mb", type=int, default=None,
                     help="覆盖内存 MB（如 2048/4096/6144/8192），默认取 lab.json memory_mb")
    ems.add_argument("--gpu", choices=["host", "swangle"], default=None,
                     help="覆盖图形档位：host=高性能(主机 GPU) / swangle=节能(软件)")
    ems.add_argument("--vulkan", choices=["on", "off"], default=None,
                     help="覆盖 Vulkan：on=启用 guest Vulkan HAL / off=关闭")

    _em("stop", cmd_emu_stop, "停止 AVD")

    emsh = _em("shell", cmd_emu_shell, "在实例内执行 shell")
    emsh.add_argument("cmd", nargs="+")

    emsu = _em("su", cmd_emu_su, "以 root 执行（user 镜像通常不可用）")
    emsu.add_argument("cmd", nargs="+")

    emshot = _em("shot", cmd_emu_shot, "截屏")
    emshot.add_argument("out")

    emshared = _em("shared", cmd_emu_shared, "共享目录双向同步（主机 shared/ ↔ 设备 /sdcard/shared）")
    emshared.add_argument("action", choices=["push", "pull"],
                          help="push=主机→设备，pull=设备→主机")

    emprov = _em("provision", cmd_emu_provision, "下载并解压官方 sys-img（首次必做）")
    emprov.add_argument("key", nargs="?", help="lab.json 里 images 的键，如 a14 / a13")
    emprov.add_argument("--all", action="store_true", help="拉取 images 里登记的全部镜像")
    emprov.add_argument("--dry-run", action="store_true", help="只打印下载直链，不落地")
    emprov.add_argument("--force", action="store_true", help="已存在也重下/重解")
    emprov.add_argument("--set", action="store_true", help="完成后写入 lab.json 的 emulator.sysdir")

    emsdk = _em("fetch-sdk", cmd_emu_fetch_sdk, "下载 emulator 与 platform-tools")
    emsdk.add_argument("--sdk-root", help="目标 SDK root，默认取 lab.json 的 emulator.sdk_root")
    grp = emsdk.add_mutually_exclusive_group()
    grp.add_argument("--sdkmanager", action="store_true", help="走 cmdline-tools + sdkmanager（需 Java）")
    grp.add_argument("--direct", action="store_true", help="直接下官方 zip（不需 Java）")
    emsdk.add_argument("--cmdline-build", default=sdklib.CMDLINE_TOOLS_BUILD,
                       help=f"cmdline-tools 的 build 号，默认 {sdklib.CMDLINE_TOOLS_BUILD}")
    emsdk.add_argument("--force", action="store_true", help="已存在也重装")
    emsdk.add_argument("--dry-run", action="store_true", help="只打印将要下载的东西")

    emroot = _em("root", cmd_emu_root, "KernelSU/FinaSU 等 root（子进程调用上游 avd-ksu.py）")
    emroot.add_argument("--variant", choices=avdroot.VARIANTS, default=None,
                        help=f"root 变体，默认 {avdroot.DEFAULT_VARIANT}（或 lab.json root.variant）")
    emroot.add_argument("--version", default=None,
                        help="上游版本号（不带前缀，如 v1.8.0），默认最新 stable（或 lab.json root.version）")
    emroot.add_argument("--force", action="store_true", help="重新下载上游脚本与资产")
    emroot.add_argument("--no-allow-shell", action="store_true",
                        help="patch 时不允许 shell 升 root（默认允许，adb su 才可用）")
    emroot.add_argument("root_args", nargs=argparse.REMAINDER,
                        help="透传上游子命令：list / patch / restore / status / start / "
                             "ksud / susfs；manager 为本层动作，下载并安装管理器 APK")

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
