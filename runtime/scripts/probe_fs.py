"""探测单分区文件系统类型，打印超级块签名/块大小/卷名。"""
import struct

RAW = r"D:\WSA\Project1\android-lab\instances\cm14.raw"
SECTOR = 512
START = 63 * SECTOR

with open(RAW, "rb") as f:
    f.seek(START)
    head = f.read(4096)

# ext4 superblock: 分区内偏移 1024，magic 0xEF53 在 0x38
ext_magic = struct.unpack("<H", head[1024 + 0x38:1024 + 0x3A])[0]
print(f"ext magic @sb+0x38: 0x{ext_magic:04X}")
if ext_magic == 0xEF53:
    # ext 超级块字段
    inodes, blocks = struct.unpack("<II", head[1024:1032])
    log_block = struct.unpack("<I", head[1024 + 0x18:1024 + 0x1C])[0]
    block_size = 1024 << log_block
    vol_name = head[1024 + 0x78:1024 + 0x88].split(b"\x00")[0]
    last_mount = head[1024 + 0x60:1024 + 0x78].split(b"\x00")[0]
    print(f"-> ext4/ext3/ext2 块大小={block_size} inodes={inodes} blocks={blocks}")
    print(f"-> 卷名={vol_name!r} 最近挂载={last_mount!r}")

# f2fs 魔数
f2fs_magic = head[0x400:0x404]
print(f"f2fs magic @0x400: {f2fs_magic!r}")

# 顶部 ASCII 串扫描
import re
strings = re.findall(rb"[\x20-\x7e]{6,}", head)
print("\n头部可见字符串:")
for s in strings[:30]:
    print("  ", s.decode(errors="replace"))
