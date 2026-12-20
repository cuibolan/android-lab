"""连接 QEMU monitor 读设备状态（一次性诊断）。"""
import socket
import sys
import time

MONITOR = ("127.0.0.1", 6555)
CMDS = ["info status", "info block", "info network", "info cpus", "info registers"]


def main() -> int:
    try:
        s = socket.create_connection(MONITOR, timeout=5)
    except OSError as e:
        print(f"[err] 连不上 monitor: {e}")
        return 1

    s.settimeout(2)
    time.sleep(0.3)
    try:
        banner = s.recv(65536).decode("utf-8", errors="replace")
        print("== banner ==")
        print(banner)
    except socket.timeout:
        pass

    for cmd in CMDS:
        s.sendall((cmd + "\n").encode())
        time.sleep(0.6)
        chunks = []
        try:
            while True:
                chunks.append(s.recv(65536).decode("utf-8", errors="replace"))
        except socket.timeout:
            pass
        print(f"\n== {cmd} ==")
        print("".join(chunks).strip())

    s.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
