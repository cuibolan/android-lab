"""从 CM14.1 ext4 镜像提取 kernel/initrd/ramdisk/build.prop 到本地目录。"""
import os
import ext4

exec(open(r"D:\WSA\Project1\android-lab\runtime\scripts\inspect_ext4.py").read().split("def main")[0])

OUT = r"D:\WSA\Project1\android-lab\instances\extracted"
os.makedirs(OUT, exist_ok=True)

FILES = [
    ("/cm-x86-14.1-r5/kernel", "kernel"),
    ("/cm-x86-14.1-r5/initrd.img", "initrd.img"),
    ("/cm-x86-14.1-r5/ramdisk.img", "ramdisk.img"),
    ("/cm-x86-14.1-r5/system/build.prop", "build.prop"),
]

f = open(RAW, "rb")
vol = ext4.Volume(RawStream(f), offset=PART_OFFSET)

for path, name in FILES:
    ino = vol.inode_at(path)
    data = ino._open().read()
    dst = os.path.join(OUT, name)
    with open(dst, "wb") as w:
        w.write(data)
    print(f"{name:14s} {len(data):>10} B  head={data[:8].hex()}  -> {dst}")
