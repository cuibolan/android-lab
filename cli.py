"""android-lab 命令行入口。

用法示例：
    python cli.py list
    python cli.py create test1
    python cli.py start test1 --cdrom
    python cli.py start test1 --headless --accel tcg
    python cli.py info test1
    python cli.py shell test1 "getprop sys.boot_completed"
    python cli.py shot test1 shot.png
    python cli.py stop test1
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from core.adb import AdbClient
from core.androws import AndrowsBackend
from core.config import load_config
from core.instance import InstanceManager
from core.wsa import WsaBackend
from core.vbox import VBoxBackend
from core.emulator import EmulatorBackend


def _get_manager() -> InstanceManager:
    cfg = load_config()
    for w in cfg.sanity_check():
        print(f"[warn] {w}")
    return InstanceManager(cfg)


def _adb_for(inst) -> AdbClient:
    cfg = load_config()
    return AdbClient(cfg.adb_exe, host="127.0.0.1", port=inst.port)


def _wsa_adb(cfg) -> AdbClient:
    backend = WsaBackend(cfg)
    return AdbClient(cfg.adb_exe, host=backend.host, port=backend.port)


def _androws_adb(cfg) -> AdbClient:
    backend = AndrowsBackend(cfg)
    return AdbClient(cfg.adb_exe, host=backend.host, port=backend.port)


def cmd_list(args: argparse.Namespace) -> None:
    mgr = _get_manager()
    rows = mgr.list()
    if not rows:
        print("(暂无实例)")
        return
    print(f"{'NAME':<12} {'PORT':<6} {'MEM':<6} {'CPU':<4} {'STATUS':<10} ADB")
    for r in rows:
        adb = _adb_for(r)
        state = adb.state()
        print(f"{r.name:<12} {r.port:<6} {r.memory_mb:<6} {r.cpus:<4} "
              f"{r.status:<10} {state}")


def cmd_create(args: argparse.Namespace) -> None:
    mgr = _get_manager()
    inst = mgr.create(args.name, memory_mb=args.mem, cpus=args.cpus,
                      disk_gb=args.disk)
    print(f"已创建实例 {inst.name}  端口 {inst.port}  磁盘 {inst.disk}")


def cmd_start(args: argparse.Namespace) -> None:
    mgr = _get_manager()
    probe = mgr.detect_accel()
    accel = args.accel or probe["kind"]
    if not args.accel:
        print(f"[加速器] 探测结果: {probe['kind']} "
              f"(hv_present={probe['hv_present']}, dll={probe['dll']}, "
              f"qemu_whpx={probe['qemu_whpx']})")
    inst = mgr.start(
        args.name,
        accel=accel, machine=args.machine, vga=args.vga,
        cdrom=args.cdrom, headless=args.headless,
    )
    print(f"已启动 {inst.name}  pid={inst.pid}  adb 端口={inst.port}  "
          f"monitor 端口={inst.port + 1000}  accel={accel}")


def cmd_doctor(args: argparse.Namespace) -> None:
    cfg = load_config()
    mgr = _get_manager()
    print("== 工具路径 ==")
    for label, path in (("qemu-system", cfg.qemu_system),
                         ("qemu-img", cfg.qemu_img),
                         ("adb", cfg.adb_exe)):
        print(f"  {label:<12} {'OK ' if path.exists() else '缺失'} {path}")
    print("== 加速器探测 ==")
    probe = mgr.detect_accel()
    for k, v in probe.items():
        print(f"  {k:<14} {v}")
    print("== 镜像 ==")
    img = cfg.image
    print(f"  {img.get('name')}  sha1 校验={img.get('sha1_verified')}  "
          f"路径存在={Path(img.get('path', '')).exists()}")


def cmd_stop(args: argparse.Namespace) -> None:
    mgr = _get_manager()
    print("已停止" if mgr.stop(args.name) else "实例不存在")


def cmd_info(args: argparse.Namespace) -> None:
    mgr = _get_manager()
    inst = next((i for i in mgr.list() if i.name == args.name), None)
    if not inst:
        print("实例不存在"); return
    adb = _adb_for(inst)
    adb.connect()
    for k, v in adb.device_info().items():
        print(f"{k}: {v}")


def cmd_shell(args: argparse.Namespace) -> None:
    mgr = _get_manager()
    inst = next((i for i in mgr.list() if i.name == args.name), None)
    if not inst:
        print("实例不存在"); return
    adb = _adb_for(inst)
    adb.connect()
    rc, out, err = adb.shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_shot(args: argparse.Namespace) -> None:
    mgr = _get_manager()
    inst = next((i for i in mgr.list() if i.name == args.name), None)
    if not inst:
        print("实例不存在"); return
    adb = _adb_for(inst)
    adb.connect()
    rc, path = adb.screenshot(Path(args.out))
    print(f"截图 -> {path} (rc={rc})")


# ---- WSA 后端（外部子系统，固定 host/port，不经 QEMU 实例）----

def cmd_wsa_status(args: argparse.Namespace) -> None:
    cfg = load_config()
    wsa = WsaBackend(cfg)
    adb = _wsa_adb(cfg)
    print(f"WsaClient: {wsa.client}  存在={wsa.client.exists()}")
    print(f"子系统进程: {'运行中' if wsa.running() else '未运行'}")
    print(f"adb 目标: {adb.serial}  状态: {adb.state()}")


def cmd_wsa_connect(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _wsa_adb(cfg)
    rc, out, err = adb.connect()
    print(out or err)
    sys.exit(rc)


def cmd_wsa_info(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _wsa_adb(cfg)
    adb.connect()
    for k, v in adb.device_info().items():
        print(f"{k}: {v}")
    rc, out, _ = adb.shell("id")
    print(f"id: {out}")


def cmd_wsa_shell(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _wsa_adb(cfg)
    adb.connect()
    rc, out, err = adb.shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_wsa_shot(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _wsa_adb(cfg)
    adb.connect()
    rc, path = adb.screenshot(Path(args.out))
    print(f"截图 -> {path} (rc={rc})")


def cmd_wsa_root(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _wsa_adb(cfg)
    adb.connect()
    rc, out, err = adb.root()
    print(out or err)
    sys.exit(rc)


def cmd_wsa_settings(args: argparse.Namespace) -> None:
    cfg = load_config()
    wsa = WsaBackend(cfg)
    rc, _, err = wsa.open_developer_settings()
    print(f"打开开发者设置 (rc={rc})")
    if err:
        print(err, file=sys.stderr)


def cmd_wsa_restart(args: argparse.Namespace) -> None:
    cfg = load_config()
    wsa = WsaBackend(cfg)
    rc, out, err = wsa.restart()
    print(f"重启子系统 (rc={rc})")
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)


# ---- 应用宝 Androws 后端（固定 5555，Magisk root）----

def cmd_ar_status(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = AndrowsBackend(cfg)
    adb = _androws_adb(cfg)
    print(f"启动器: {b.launcher}  存在={b.launcher.exists()}")
    print(f"模拟器进程: {'运行中' if b.running() else '未运行'}")
    print(f"adb 目标: {adb.serial}  状态: {adb.state()}")
    if adb.state() == "device":
        print(f"身份: {adb.whoami()}")


def cmd_ar_connect(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _androws_adb(cfg)
    rc, out, err = adb.connect()
    print(out or err)
    sys.exit(rc)


def cmd_ar_info(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _androws_adb(cfg)
    adb.connect()
    for k, v in adb.device_info().items():
        print(f"{k}: {v}")
    print(f"shell id: {adb.whoami()}")
    rc, out, err = adb.su_shell("id")
    print(f"root id: {out or err}")


def cmd_ar_shell(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _androws_adb(cfg)
    adb.connect()
    rc, out, err = adb.shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_ar_su(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _androws_adb(cfg)
    adb.connect()
    rc, out, err = adb.su_shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_ar_shot(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _androws_adb(cfg)
    adb.connect()
    rc, path = adb.screenshot(Path(args.out))
    print(f"截图 -> {path} (rc={rc})")


def cmd_ar_launch(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = AndrowsBackend(cfg)
    rc, out, err = b.launch()
    print(f"启动模拟器 (rc={rc})")
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)


# ---- 官方 Android Emulator 后端（AVD + sys-img）----

def _emu_adb(cfg) -> AdbClient:
    b = EmulatorBackend(cfg)
    return AdbClient(b.adb_exe, host=b.host, port=b.port)


# ---- 标准 Oracle VirtualBox 后端（可定制镜像，NAT 转发 5556）----

def _vbox_adb(cfg) -> AdbClient:
    b = VBoxBackend(cfg)
    return AdbClient(cfg.adb_exe, host=b.host, port=b.host_port)


def cmd_vb_status(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = VBoxBackend(cfg)
    if not b.available:
        print("VBoxManage 未找到（先安装 Oracle VirtualBox）")
        return
    print(f"VBoxManage: {b.version()}  转发: {b.host}:{b.host_port} -> guest {b.guest_port}")
    adb = _vbox_adb(cfg)
    for vm in b.list_vms():
        st = b.state(vm["name"])
        adb_state = adb.state() if st == "running" else "-"
        print(f"  {vm['name']:<14} {st:<10} adb={adb_state}")


def cmd_vb_start(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = VBoxBackend(cfg)
    rc, out, err = b.start(args.name, headless=not args.gui)
    print(f"启动 {args.name} (rc={rc})")
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_vb_stop(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = VBoxBackend(cfg)
    rc, out, err = b.stop(args.name, mode=args.mode)
    print(f"停止 {args.name} (rc={rc})")
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_vb_connect(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _vbox_adb(cfg)
    rc, out, err = adb.connect()
    print(out or err)
    sys.exit(rc)


def cmd_vb_info(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = VBoxBackend(cfg)
    info = b.info(args.name)
    for k, v in info.items():
        print(f"{k}: {v}")
    adb = _vbox_adb(cfg)
    adb.connect()
    for k, v in adb.device_info().items():
        print(f"adb.{k}: {v}")
    print(f"shell id: {adb.whoami()}")


def cmd_vb_shell(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _vbox_adb(cfg)
    adb.connect()
    rc, out, err = adb.shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_vb_su(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _vbox_adb(cfg)
    adb.connect()
    rc, out, err = adb.su_shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_vb_shot(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = VBoxBackend(cfg)
    rc, msg = b.screenshot(args.name, str(Path(args.out)))
    print(f"截图 -> {args.out} (rc={rc}) {msg}")


# ---- 官方 Android Emulator 后端 ----

def cmd_emu_status(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = EmulatorBackend(cfg)
    if not b.available:
        print("emulator.exe 未找到（先准备 SDK root）")
        return
    print(f"emulator: {b.version()}")
    print(f"AVD: {b.avd}  运行中={b.running()}  "
          f"控制台 {b.console_port} / adb {b.port}")
    adb = _emu_adb(cfg)
    print(f"adb 目标 {adb.serial}  状态: {adb.state()}")


def cmd_emu_start(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = EmulatorBackend(cfg)
    rc, out, err = b.start(headless=not args.gui, wipe=args.wipe)
    print(f"启动 {b.avd} (rc={rc})")
    if out:
        print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_emu_stop(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = EmulatorBackend(cfg)
    rc, out, err = b.stop()
    print(f"停止 {b.avd} (rc={rc}) {out}")
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_emu_connect(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _emu_adb(cfg)
    rc, out, err = adb.connect()
    print(out or err)
    sys.exit(rc)


def cmd_emu_info(args: argparse.Namespace) -> None:
    cfg = load_config()
    b = EmulatorBackend(cfg)
    print(f"AVD: {b.avd}  运行中={b.running()}  sysdir={b.sysdir}")
    adb = _emu_adb(cfg)
    adb.connect()
    for k, v in adb.device_info().items():
        print(f"{k}: {v}")
    print(f"shell id: {adb.whoami()}")


def cmd_emu_shell(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _emu_adb(cfg)
    adb.connect()
    rc, out, err = adb.shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_emu_su(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _emu_adb(cfg)
    adb.connect()
    rc, out, err = adb.su_shell(" ".join(args.cmd))
    print(out)
    if err:
        print(err, file=sys.stderr)
    sys.exit(rc)


def cmd_emu_shot(args: argparse.Namespace) -> None:
    cfg = load_config()
    adb = _emu_adb(cfg)
    adb.connect()
    rc, path = adb.screenshot(Path(args.out))
    print(f"截图 -> {path} (rc={rc})")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="android-lab", description="自研安卓靶机控制层")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="列出实例与状态").set_defaults(func=cmd_list)

    c = sub.add_parser("create", help="创建实例")
    c.add_argument("name")
    c.add_argument("--mem", type=int, default=None)
    c.add_argument("--cpus", type=int, default=None)
    c.add_argument("--disk", type=int, default=None)
    c.set_defaults(func=cmd_create)

    s = sub.add_parser("start", help="启动实例")
    s.add_argument("name")
    s.add_argument("--accel", choices=["whpx", "tcg"], default=None)
    s.add_argument("--machine", choices=["pc", "q35"], default="pc")
    s.add_argument("--vga", choices=["vmware", "std", "cirrus", "virtio"], default="vmware")
    s.add_argument("--cdrom", action="store_true", help="挂载 ISO（安装阶段用）")
    s.add_argument("--headless", action="store_true", help="无窗口运行")
    s.set_defaults(func=cmd_start)

    sub.add_parser("doctor", help="环境与加速器诊断").set_defaults(func=cmd_doctor)

    st = sub.add_parser("stop", help="停止实例")
    st.add_argument("name")
    st.set_defaults(func=cmd_stop)

    i = sub.add_parser("info", help="读取系统属性")
    i.add_argument("name")
    i.set_defaults(func=cmd_info)

    sh = sub.add_parser("shell", help="在实例内执行 shell 命令")
    sh.add_argument("name")
    sh.add_argument("cmd", nargs="+")
    sh.set_defaults(func=cmd_shell)

    shot = sub.add_parser("shot", help="截屏")
    shot.add_argument("name")
    shot.add_argument("out")
    shot.set_defaults(func=cmd_shot)

    # ---- WSA 两级子命令 ----
    w = sub.add_parser("wsa", help="WSA 后端（外部子系统）")
    wsub = w.add_subparsers(dest="wsa_cmd", required=True)

    def _w(name: str, func) -> argparse.ArgumentParser:
        p = wsub.add_parser(name)
        p.set_defaults(func=func)
        return p

    _w("status", cmd_wsa_status)
    _w("connect", cmd_wsa_connect)
    _w("info", cmd_wsa_info)
    _w("settings", cmd_wsa_settings)
    _w("restart", cmd_wsa_restart)
    _w("root", cmd_wsa_root)

    wsh = _w("shell", cmd_wsa_shell)
    wsh.add_argument("cmd", nargs="+")

    wshot = _w("shot", cmd_wsa_shot)
    wshot.add_argument("out")

    # ---- Androws 两级子命令 ----
    ar = sub.add_parser("androws", help="应用宝 Androws 后端（固定 5555）")
    arsub = ar.add_subparsers(dest="ar_cmd", required=True)

    def _ar(name: str, func) -> argparse.ArgumentParser:
        p = arsub.add_parser(name)
        p.set_defaults(func=func)
        return p

    _ar("status", cmd_ar_status)
    _ar("connect", cmd_ar_connect)
    _ar("info", cmd_ar_info)
    _ar("launch", cmd_ar_launch)
    _ar("shot", cmd_ar_shot)

    arsh = _ar("shell", cmd_ar_shell)
    arsh.add_argument("cmd", nargs="+")

    arsu = _ar("su", cmd_ar_su)
    arsu.add_argument("cmd", nargs="+")

    # ---- 标准 VirtualBox 后端 ----
    vb = sub.add_parser("vbox", help="标准 Oracle VirtualBox 后端")
    vbsub = vb.add_subparsers(dest="vb_cmd", required=True)

    def _vb(name: str, func) -> argparse.ArgumentParser:
        p = vbsub.add_parser(name)
        p.set_defaults(func=func)
        return p

    _vb("status", cmd_vb_status)
    _vb("connect", cmd_vb_connect)

    vbi = _vb("info", cmd_vb_info)
    vbi.add_argument("name")

    vbsh = _vb("shot", cmd_vb_shot)
    vbsh.add_argument("name")
    vbsh.add_argument("out")

    vbs = _vb("start", cmd_vb_start)
    vbs.add_argument("name")
    vbs.add_argument("--gui", action="store_true", help="带窗口启动（默认 headless）")

    vbst = _vb("stop", cmd_vb_stop)
    vbst.add_argument("name")
    vbst.add_argument("--mode", choices=["poweroff", "savestate"], default="poweroff")

    vbsh = _vb("shell", cmd_vb_shell)
    vbsh.add_argument("name")
    vbsh.add_argument("cmd", nargs="+")

    vbsu = _vb("su", cmd_vb_su)
    vbsu.add_argument("name")
    vbsu.add_argument("cmd", nargs="+")

    # ---- 官方 Android Emulator 后端 ----
    em = sub.add_parser("emu", help="官方 Android Emulator（AVD + sys-img）")
    emsub = em.add_subparsers(dest="em_cmd", required=True)

    def _em(name: str, func) -> argparse.ArgumentParser:
        p = emsub.add_parser(name)
        p.set_defaults(func=func)
        return p

    _em("status", cmd_emu_status)
    _em("connect", cmd_emu_connect)
    _em("info", cmd_emu_info)

    ems = _em("start", cmd_emu_start)
    ems.add_argument("--gui", action="store_true", help="带窗口启动（默认无头）")
    ems.add_argument("--wipe", action="store_true", help="擦除用户数据冷启动")

    _em("stop", cmd_emu_stop)

    emsh = _em("shell", cmd_emu_shell)
    emsh.add_argument("cmd", nargs="+")

    emsu = _em("su", cmd_emu_su)
    emsu.add_argument("cmd", nargs="+")

    emshot = _em("shot", cmd_emu_shot)
    emshot.add_argument("out")

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
