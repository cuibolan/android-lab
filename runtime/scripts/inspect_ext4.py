"""只读解析 CM14.1 ext4 镜像：自解析目录项，列树、读引导/挂载配置。"""
import sys
import ext4

RAW = r"D:\WSA\Project1\android-lab\instances\cm14.raw"
PART_OFFSET = 63 * 512
FT = {1: "file", 2: "dir ", 7: "link"}


class RawStream:
    def __init__(self, f):
        self.f = f

    def read(self, n=-1):
        return self.f.read(n) if n is not None and n >= 0 else self.f.read()

    def tell(self):
        return self.f.tell()

    def seek(self, o, w=0):
        return self.f.seek(o, w)

    def peek(self, n):
        p = self.f.tell()
        d = self.f.read(n)
        self.f.seek(p)
        return d


def parse_dirents(data, has_filetype):
    out = []
    off = 0
    while off + 8 <= len(data):
        inode = int.from_bytes(data[off:off + 4], "little")
        rec_len = int.from_bytes(data[off + 4:off + 6], "little")
        if has_filetype:
            name_len, ftype = data[off + 6], data[off + 7]
            name = data[off + 8:off + 8 + name_len]
        else:
            name_len = int.from_bytes(data[off + 6:off + 8], "little")
            ftype, name = 0, data[off + 8:off + 8 + name_len]
        if rec_len == 0:
            break
        if inode and name_len:
            out.append((inode, ftype, name.decode("utf-8", "replace")))
        off += rec_len
    return out


def read_dir(vol, d):
    data = d._open().read()
    return parse_dirents(data, bool(d.has_filetype))


def walk(vol, d, path="", depth=0, max_depth=2):
    for ino, ftype, name in read_dir(vol, d):
        if name in (".", ".."):
            continue
        i = vol.inodes[ino]
        tag = FT.get(ftype, f"ft{ftype}")
        print(f"{path}/{name}  [{tag}] size={i.size} inode={ino}")
        if ftype == 2 and depth < max_depth:
            walk(vol, i, f"{path}/{name}", depth + 1, max_depth)


def dump_file(vol, path):
    try:
        ino = vol.inode_at(path)
    except Exception as e:
        print(f"[未找到 {path}] {e!r}")
        return
    data = ino._open().read()
    print(f"\n===== {path} ({len(data)} B) =====")
    try:
        print(data.decode("utf-8", errors="replace"))
    except Exception:
        print(data[:200].hex())


def main():
    f = open(RAW, "rb")
    vol = ext4.Volume(RawStream(f), offset=PART_OFFSET)
    print(f"块大小={vol.block_size} inodes={vol.superblock.s_inodes_count}\n")
    walk(vol, vol.root, max_depth=2)
    # 引导配置常见位置
    for p in ["/grub/menu.lst", "/grub/grub.cfg", "/grub/grub.lst",
              "/cm-x86-14.1-r5/initrd.img", "/fstab.x86", "/fstab"]:
        if p.endswith((".lst", ".cfg", ".rc", "fstab", "fstab.x86")):
            dump_file(vol, p)


if __name__ == "__main__":
    sys.exit(main())
