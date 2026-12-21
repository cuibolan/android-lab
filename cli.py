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

from core.adb import AdbClient
from core.config import load_config
from core.emulator import EmulatorBackend


def _open() -> tuple[object, EmulatorBackend, AdbClient]:
    """加载配置、后端与 adb 三件套，顺带打印配置告警。"""
    cfg = load_config()
    for w in cfg.sanity_check():
        print(f"[warn] {w}")
    b = EmulatorBackend(cfg)
    return cfg, b, AdbClient(b.adb_exe, host=b.host, port=b.port)


def cmd_doctor(args: argparse.Namespace) -> None:
    cfg, b, _ = _open()
    print("== 工具路径 ==")
    for label, path in (("emulator.exe", b.emu), ("adb.exe", b.adb_exe)):
        print(f"  {label:<14} {'OK ' if Path(path).exists() else '缺失'} {path}")
    print("== 版本 ==")
    print(f"  emulator       {b.version() or '不可用'}")
    print("== AVD ==")
    print(f"  名称           {b.avd}")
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
    cfg, b, _ = _open()
    rc, out, err = b.start(headless=not args.gui, wipe=args.wipe)
    print(f"启动 {b.avd} (rc={rc})")
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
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

    _em("stop", cmd_emu_stop, "停止 AVD")

    emsh = _em("shell", cmd_emu_shell, "在实例内执行 shell")
    emsh.add_argument("cmd", nargs="+")

    emsu = _em("su", cmd_emu_su, "以 root 执行（user 镜像通常不可用）")
    emsu.add_argument("cmd", nargs="+")

    emshot = _em("shot", cmd_emu_shot, "截屏")
    emshot.add_argument("out")

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
