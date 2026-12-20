"""离线校验 GUI 三面板的采集逻辑（不启动 Tk）。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.config import load_config
from core.adb import AdbClient
from core.emulator import EmulatorBackend
from core.androws import AndrowsBackend
from core.vbox import VBoxBackend

cfg = load_config()

# Emulator
b = EmulatorBackend(cfg)
adb = AdbClient(b.adb_exe, host=b.host, port=b.port)
state = adb.state()
info = adb.device_info() if state == "device" else {}
print("EMU running=%s adb=%s info=%s" % (b.running(), state, info))

# Androws
a = AndrowsBackend(cfg)
aad = AdbClient(cfg.adb_exe, host=a.host, port=a.port)
ast = aad.state()
print("ANDR running=%s adb=%s serial=%s" % (a.running(), ast, a.serial))

# VBox
v = VBoxBackend(cfg)
print("VBOX available=%s version=%s" % (v.available, v.version()))
vms = v.list_vms()
print("VBOX vms=%s running=%s" % (vms, v.running_vms()))
for x in vms:
    print("   -", x["name"], v.state(x["name"]))
vad = AdbClient(cfg.adb_exe, host=v.host, port=v.host_port)
print("VBOX adb=%s" % vad.state())
