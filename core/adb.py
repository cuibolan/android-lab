"""adb 命令封装。

所有命令以参数列表形式交给 subprocess（不经 shell），避免 Windows 路径空格截断。
每个方法返回 (rc, stdout, stderr)，调用方按需判断 rc。
"""
from __future__ import annotations

import subprocess
import time
from pathlib import Path


#: 纯 IPv4 可达的 captive portal 204 探测端点。
#: Play 镜像默认探测 www.google.com，其 AAAA 可能是模拟器不可达的无效 v6；
#: 模拟器无 IPv6 出站时 HTTPS/fallback 探测超时，被判「部分连通 / 受限」。
PORTAL_PROBE_URL = "http://connectivitycheck.gstatic.com/generate_204"


class AdbClient:
    def __init__(self, adb_exe: str | Path, host: str = "127.0.0.1", port: int = 5555,
                 alt_serial: str | None = None):
        self.adb_exe = str(adb_exe)
        self.host = host
        self.port = port
        self.serial = f"{host}:{port}"
        self.alt_serial = alt_serial or ""
        # 最近一次探测到在线的 serial，命令执行优先使用
        self.active_serial = ""

    def _target(self) -> str:
        return self.active_serial or self.serial

    # ---- 底层执行 ----
    def _run(self, args: list[str], timeout: int = 30, binary: bool = False) -> tuple[int, bytes, bytes]:
        cmd = [self.adb_exe, *args]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout,
        )
        return proc.returncode, proc.stdout, proc.stderr

    @staticmethod
    def _text(raw: bytes) -> str:
        return raw.decode("utf-8", errors="replace").strip()

    # ---- 连接管理 ----
    def connect(self) -> tuple[int, str, str]:
        rc, out, err = self._run(["connect", self.serial])
        return rc, self._text(out), self._text(err)

    def disconnect(self) -> tuple[int, str, str]:
        rc, out, err = self._run(["disconnect", self.serial])
        return rc, self._text(out), self._text(err)

    def state(self) -> str:
        """返回设备状态: device / offline / unauthorized / 未连接。"""
        rc, out, _ = self._run(["devices"])
        for line in self._text(out).splitlines():
            if self.serial in line:
                self.active_serial = self.serial
            elif self.alt_serial and self.alt_serial in line:
                self.active_serial = self.alt_serial
            else:
                continue
            parts = line.split()
            return parts[1] if len(parts) > 1 else "unknown"
        self.active_serial = ""
        return "not_found"

    # ---- 权限 ----
    def root(self) -> tuple[int, str, str]:
        """adb root；仅 userdebug/AOSP 镜像可用，production build 会失败。"""
        rc, out, err = self._run(["-s", self._target(), "root"])
        return rc, self._text(out), self._text(err)

    def su_shell(self, cmd: str, timeout: int = 30) -> tuple[int, str, str]:
        """走 Magisk/SuperSU 的 `su -c` 执行 root 命令（user build 下 adb root 不可用时用）。"""
        if isinstance(cmd, list):
            cmd = " ".join(cmd)
        rc, out, err = self._run(
            ["-s", self._target(), "shell", f"su -c '{cmd}'"], timeout=timeout,
        )
        return rc, self._text(out), self._text(err)

    def whoami(self) -> str:
        """返回 shell id 字符串；不可达时返回空。"""
        rc, out, _ = self.shell("id")
        return out if rc == 0 else ""

    # ---- 设备内命令 ----
    def shell(self, cmd: str | list[str], timeout: int = 30) -> tuple[int, str, str]:
        if isinstance(cmd, list):
            cmd = " ".join(cmd)
        rc, out, err = self._run(["-s", self._target(), "shell", cmd], timeout=timeout)
        return rc, self._text(out), self._text(err)

    def device_info(self) -> dict[str, str]:
        """抓一批常用系统属性。"""
        info: dict[str, str] = {}
        for key in ("ro.product.model", "ro.build.version.release",
                    "ro.product.cpu.abilist", "sys.boot_completed",
                    "ro.build.type"):
            rc, out, _ = self.shell(f"getprop {key}")
            info[key] = out
        return info

    def wait_boot(self, timeout: int = 120, poll: int = 2) -> bool:
        """轮询等待开机完成（sys.boot_completed=1），超时返回 False。"""
        deadline = time.time() + timeout
        while time.time() < deadline:
            self.connect()
            rc, out, _ = self.shell("getprop sys.boot_completed")
            if rc == 0 and out.strip() == "1":
                return True
            time.sleep(poll)
        return False

    def fix_captive_portal(self) -> str:
        """把 HTTPS / fallback 探测端点改到纯 v4 的 204 地址，绕开无效 v6 超时。

        无 root 时跳过（user 镜像未 patch）。返回动作说明字符串。
        """
        rc, who, _ = self.su_shell("id")
        if rc != 0 or "uid=0" not in who:
            return "skipped (no root)"
        for key in ("captive_portal_https_url", "captive_portal_fallback_url"):
            self.su_shell(f"settings put global {key} {PORTAL_PROBE_URL}")
        # 重连数据触发 NetworkMonitor 重新验证
        self.su_shell("svc data disable")
        self.su_shell("svc data enable")
        return "applied"

    # ---- 安装 ----
    def install_apk(self, local: str | Path, reinstall: bool = True,
                    timeout: int = 120) -> tuple[int, str, str]:
        """`adb install [-r] <apk>`，返回 (rc, stdout, stderr)。"""
        args = ["-s", self._target(), "install"]
        if reinstall:
            args.append("-r")
        args.append(str(local))
        rc, out, err = self._run(args, timeout=timeout)
        return rc, self._text(out), self._text(err)

    # ---- 文件传输 ----
    def ensure_remote_dir(self, remote: str) -> tuple[int, str, str]:
        """在设备侧递归创建目录。"""
        return self.shell(f"mkdir -p {remote}")

    def push(self, local: str | Path, remote: str, timeout: int = 60) -> tuple[int, str, str]:
        rc, out, err = self._run(
            ["-s", self._target(), "push", str(local), remote], timeout=timeout
        )
        return rc, self._text(out), self._text(err)

    def pull(self, remote: str, local: str | Path, timeout: int = 60) -> tuple[int, str, str]:
        rc, out, err = self._run(
            ["-s", self._target(), "pull", remote, str(local)], timeout=timeout
        )
        return rc, self._text(out), self._text(err)

    def push_dir(self, local: str | Path, remote: str, timeout: int = 300) -> tuple[int, str, str]:
        """递归推送目录内容（用 `<dir>/.` 避免把 local 目录本身套成嵌套子目录）。"""
        local_arg = str(Path(local)).replace("\\", "/").rstrip("/") + "/."
        return self.push(local_arg, remote.rstrip("/") + "/", timeout)

    def pull_dir(self, remote: str, local: str | Path, timeout: int = 300) -> tuple[int, str, str]:
        """递归拉取目录内容（用 `<dir>/.` 避免在 host 侧套成嵌套子目录）。"""
        remote_arg = remote.rstrip("/") + "/."
        return self.pull(remote_arg, Path(local), timeout)

    def screenshot(self, local_path: str | Path) -> tuple[int, str]:
        """exec-out screencap 直写 PNG，避免 shell 重定向丢二进制。"""
        local_path = Path(local_path)
        local_path.parent.mkdir(parents=True, exist_ok=True)
        proc = subprocess.run(
            [self.adb_exe, "-s", self._target(), "exec-out", "screencap", "-p"],
            capture_output=True,
            timeout=30,
        )
        local_path.write_bytes(proc.stdout)
        return proc.returncode, str(local_path)
