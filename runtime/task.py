"""自动化脚本运行时骨架。

脚本是普通 Python 函数，签名：
    def script(adb: AdbClient, **opts) -> None

TaskRunner 负责：注册脚本、顺序执行、捕获异常、写运行日志。
后续可扩展：步骤拆分、失败重试、并发多实例、结果落盘。
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from core.adb import AdbClient
from core.config import LOGS_DIR

ScriptFunc = Callable[..., None]


@dataclass
class TaskResult:
    name: str
    ok: bool
    started_at: str
    ended_at: str | None = None
    error: str | None = None
    logs: list[str] = field(default_factory=list)


class TaskRunner:
    def __init__(self, adb: AdbClient):
        self.adb = adb
        self._scripts: dict[str, ScriptFunc] = {}
        LOGS_DIR.mkdir(parents=True, exist_ok=True)

    def register(self, name: str, func: ScriptFunc) -> None:
        self._scripts[name] = func

    def available(self) -> list[str]:
        return sorted(self._scripts)

    def run(self, name: str, **opts) -> TaskResult:
        if name not in self._scripts:
            raise KeyError(f"未注册脚本: {name}；可用: {self.available()}")

        logger = self._build_logger(name)
        result = TaskResult(name=name, ok=False, started_at=time.strftime("%F %T"))
        logger.info("脚本开始: %s opts=%s", name, opts)
        try:
            self._scripts[name](self.adb, **opts)
            result.ok = True
            logger.info("脚本成功: %s", name)
        except Exception as e:  # noqa: BLE001 - 运行时需要兜住所有异常
            result.error = f"{type(e).__name__}: {e}"
            logger.exception("脚本失败: %s", name)
        result.ended_at = time.strftime("%F %T")
        return result

    def _build_logger(self, name: str) -> logging.Logger:
        logger = logging.getLogger(f"task.{name}")
        logger.setLevel(logging.INFO)
        logger.handlers.clear()
        fh = logging.FileHandler(LOGS_DIR / f"{name}.log", encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        logger.addHandler(fh)
        return logger
