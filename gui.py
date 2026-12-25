"""android-lab 桌面控制台（Tkinter，零第三方依赖）。

前端只对接官方 Android Emulator 后端（AVD + Google sys-img）。
面板提供：后端运行状态、adb 状态、启停/连接/截图、系统属性表、shell 命令执行与输出。
所有阻塞调用（subprocess / adb）都放后台线程，结果经 after() 回主线程更新。

启动（必须用带 Tcl/Tk 运行时的系统 Python 3.14，沙箱 3.13 缺 Tcl）：
    py -3.14 gui.py
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path

from core.config import load_config
from core.adb import AdbClient
from core.emulator import EmulatorBackend

SHOT_DIR = Path(__file__).resolve().parent / "runtime" / "gui-shot"


class BasePanel(ttk.Frame):
    """面板公共骨架：状态行 / 按钮行 / 属性表 / 命令行 / 输出 / 截图。"""

    def __init__(self, master, cfg, make_adb):
        super().__init__(master)
        self.cfg = cfg
        self.make_adb = make_adb
        self.adb: AdbClient | None = None
        self._img = None
        self._build()

    # ---- 界面骨架 ----
    def _build(self) -> None:
        self.state_var = tk.StringVar(value="未连接")
        head = ttk.Frame(self)
        head.pack(fill="x", padx=10, pady=(8, 4))
        ttk.Label(head, text="状态：", width=8).pack(side="left")
        ttk.Label(head, textvariable=self.state_var).pack(side="left")

        self.btn_row = ttk.Frame(self)
        self.btn_row.pack(fill="x", padx=10, pady=2)
        self._buttons(self.btn_row)

        self.tree = ttk.Treeview(self, columns=("k", "v"), show="headings", height=7)
        self.tree.heading("k", text="属性")
        self.tree.heading("v", text="值")
        self.tree.column("k", width=190, anchor="w")
        self.tree.column("v", width=560, anchor="w")
        self.tree.pack(fill="x", padx=10, pady=4)

        cmdrow = ttk.Frame(self)
        cmdrow.pack(fill="x", padx=10, pady=2)
        ttk.Label(cmdrow, text="shell").pack(side="left")
        self.cmd = ttk.Entry(cmdrow)
        self.cmd.pack(side="left", fill="x", expand=True, padx=6)
        self.cmd.bind("<Return>", lambda _e: self.run_shell())
        ttk.Button(cmdrow, text="执行", command=self.run_shell).pack(side="right")

        self.out = tk.Text(self, height=8, wrap="word")
        self.out.pack(fill="both", expand=True, padx=10, pady=4)

        self.shot = ttk.Label(self, text="（截图）", anchor="center", padding=8)
        self.shot.pack(fill="x", padx=10, pady=4)

    def _buttons(self, row: ttk.Frame) -> None:
        """子类覆盖：往按钮行加按钮。"""

    # ---- 工具 ----
    def log(self, text: str) -> None:
        self.out.insert("end", str(text) + "\n")
        self.out.see("end")

    def async_run(self, fn, done=None) -> None:
        def worker() -> None:
            try:
                res = fn()
                err = None
            except Exception as e:  # noqa: BLE001
                res, err = None, str(e)
            self.after(0, lambda: done(res, err) if done else None)

        threading.Thread(target=worker, daemon=True).start()

    def _ensure_adb(self) -> AdbClient:
        if self.adb is None:
            self.adb = self.make_adb()
        return self.adb

    def fill_props(self, info: dict) -> None:
        for i in self.tree.get_children():
            self.tree.delete(i)
        for k, v in info.items():
            self.tree.insert("", "end", values=(k, v))

    # ---- 动作 ----
    def refresh(self) -> None:
        """采集后端/adb 状态并刷新界面。"""

    def run_shell(self) -> None:
        cmd = self.cmd.get().strip()
        if not cmd:
            return
        adb = self._ensure_adb()

        def worker():
            adb.connect()
            return adb.shell(cmd)

        def done(res, err):
            if err:
                self.log(f"[错误] {err}")
                return
            rc, out, errout = res
            self.log(f"$ {cmd}  (rc={rc})")
            if out:
                self.log(out)
            if errout:
                self.log(errout)

        self.async_run(worker, done)

    def take_shot(self) -> None:
        adb = self._ensure_adb()
        SHOT_DIR.mkdir(parents=True, exist_ok=True)
        path = SHOT_DIR / f"{self.__class__.__name__}.png"

        def worker():
            return adb.screenshot(path)

        def done(res, err):
            if err:
                self.log(f"[截图错误] {err}")
                return
            rc, p = res
            if rc == 0 and Path(p).exists():
                try:
                    img = tk.PhotoImage(file=str(p))
                    self.shot.configure(image=img, text="")
                    self._img = img
                    self.log(f"截图 -> {p}")
                except Exception as e:  # noqa: BLE001
                    self.shot.configure(text=f"截图解码失败: {e}", image="")
            else:
                self.log("[截图] 设备不在线或失败")

        self.async_run(worker, done)


# ---- Emulator 后端 ----

class EmulatorPanel(BasePanel):
    def __init__(self, master, cfg):
        self.emu = EmulatorBackend(cfg)
        super().__init__(master, cfg, lambda: AdbClient(self.emu.adb_exe, host=self.emu.host,
                                                         port=self.emu.port,
                                                         alt_serial=f"emulator-{self.emu.console_port}"))

    def _buttons(self, row) -> None:
        ttk.Button(row, text="启动(带窗口)", command=self.start).pack(side="left", padx=2)
        ttk.Button(row, text="停止", command=self.stop).pack(side="left", padx=2)
        ttk.Button(row, text="连接", command=self.connect).pack(side="left", padx=2)
        ttk.Button(row, text="截图", command=self.take_shot).pack(side="left", padx=2)
        ttk.Button(row, text="刷新", command=self.refresh).pack(side="left", padx=2)

    def start(self) -> None:
        def worker():
            return self.emu.start(headless=False)

        def done(res, err):
            if err:
                self.log(f"[错误] {err}")
                return
            rc, out, e = res
            self.log(f"启动 {self.emu.avd} (rc={rc}) {out} {e}")

        self.async_run(worker, done)

    def stop(self) -> None:
        def worker():
            return self.emu.stop()

        def done(res, err):
            if err:
                self.log(f"[错误] {err}")
                return
            rc, out, _ = res
            self.log(f"停止 {out} (rc={rc})")

        self.async_run(worker, done)

    def connect(self) -> None:
        adb = self._ensure_adb()

        def worker():
            return adb.connect()

        def done(res, err):
            if err:
                self.log(f"[错误] {err}")
                return
            rc, out, e = res
            self.log(out or e)
            self.refresh()

        self.async_run(worker, done)

    def refresh(self) -> None:
        adb = self._ensure_adb()

        def worker():
            running = self.emu.running()
            state = adb.state()
            info = adb.device_info() if state == "device" else {}
            return running, state, info

        def done(res, err):
            if err:
                self.state_var.set(f"状态采集失败: {err}")
                return
            running, state, info = res
            self.state_var.set(f"后端运行={running}  adb={state}  ({self.emu.host}:{self.emu.port})")
            if info:
                self.fill_props(info)

        self.async_run(worker, done)


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.cfg = load_config()
        self.title("android-lab 靶机控制台 · Emulator")
        self.geometry("1000x760")
        self.minsize(860, 640)

        self.panel = EmulatorPanel(self, self.cfg)
        self.panel.pack(fill="both", expand=True, padx=8, pady=8)

        self._tick()

    def _tick(self) -> None:
        # 周期刷新状态；不打断手动操作
        self.panel.refresh()
        self.after(5000, self._tick)


def main() -> None:
    try:
        app = App()
        app.mainloop()
    except Exception as e:  # noqa: BLE001
        messagebox.showerror("android-lab", f"启动失败: {e}")
        raise


if __name__ == "__main__":
    main()
