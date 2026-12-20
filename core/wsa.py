"""WSA 子系统控制封装。

WSA 是系统级外部后端：不建 qcow2、不拉起 QEMU 进程，生命周期由 WsaClient /
wsaservice 托管。本模块只做子系统动作与就绪探测，adb 链路仍由 AdbClient 负责。

WsaClient 命令行参数（逆向自本机 WsaClient.exe）：
    /restart                 重启子系统
    /launch wsa://<pkg>      拉起指定 Android 包
    /modify <pkg>            打开该包的设置
    /deeplink <uri>          内部深链；wsa-client://developer-settings 直达开发者设置
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from .config import Config


class WsaBackend:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.wsa = cfg.wsa
        self.host = self.wsa.get("host", "127.0.0.1")
        self.port = int(self.wsa.get("port", 58526))
        self.client = Path(self.wsa.get("client", ""))

    # ---- 进程就绪探测 ----
    def running(self) -> bool:
        """粗判：WsaClient.exe / wsaservice.exe 任一在进程表即视为子系统已拉起。"""
        proc = subprocess.run(
            ["tasklist"],
            capture_output=True, text=True, encoding="gbk", errors="replace",
            timeout=10,
        )
        out = proc.stdout or ""
        return any(name in out for name in ("WsaClient.exe", "wsaservice.exe"))

    # ---- WsaClient 动作 ----
    def _client(self, args: list[str]) -> tuple[int, str, str]:
        if not self.client.exists():
            return 1, "", f"WsaClient 不存在: {self.client}"
        proc = subprocess.run(
            [str(self.client), *args],
            capture_output=True, text=True, timeout=20,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()

    def restart(self) -> tuple[int, str, str]:
        return self._client(["/restart"])

    def open_developer_settings(self) -> tuple[int, str, str]:
        return self._client(["/deeplink",
                             self.wsa.get("settings_deeplink",
                                          "wsa-client://developer-settings")])

    def launch_package(self, pkg: str) -> tuple[int, str, str]:
        return self._client(["/launch", f"wsa://{pkg}"])
