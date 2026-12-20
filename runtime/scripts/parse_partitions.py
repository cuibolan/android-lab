"""解析 raw 镜像的分区表（MBR/GPT），输出起始扇区/类型/大小，供核对根分区设备名。"""
import struct
import sys

RAW = r"D:\WSA\Project1\android-lab\instances\cm14.raw"
SECTOR = 512

# 常见分区类型
TYPES = {
    0x00: "empty", 0x83: "Linux", 0x82: "Linux swap", 0x0B: "FAT32 LBA",
    0x0C: "FAT32 LBA", 0x07: "NTFS/HPFS", 0x1C: "Hidden FAT32",
    0xEE: "GPT Protective MBR", 0xDA: "Non-FS", 0x85: "Linux ext",
    0xEA: "Android-x86", 0xEF: "EFI System", 0x65: "BeOS",
}


def mbr(table: bytes):
    parts = []
    for i in range(4):
        e = table[i * 16:(i + 1) * 16]
        status, ptype = e[0], e[4]
        lba_start, nsect = struct.unpack("<II", e[8:16])
        parts.append({
            "idx": i + 1, "status": status, "type": ptype,
            "start": lba_start, "sectors": nsect,
            "size_mb": round(nsect * SECTOR / 1024 / 1024, 1),
            "name": TYPES.get(ptype, f"0x{ptype:02X}"),
        })
    return parts


def main() -> int:
    with open(RAW, "rb") as f:
        mbr_sig = f.read(512)
        if mbr_sig[510:512] != b"\x55\xaa":
            print("无 MBR 签名 0x55AA")
            return 1
        parts = mbr(mbr_sig[446:510])
        gpt = parts[0]["type"] == 0xEE
        print(f"镜像: {RAW}")
        print(f"GPT 保护: {gpt}\n")
        print(f"{'#':<2} {'状态':<4} {'类型':<22} {'起始扇区':>10} {'扇区数':>12} {'大小MB':>10}")
        for p in parts:
            print(f"{p['idx']:<2} {p['status']:<4} {p['name']:<22} {p['start']:>10} {p['sectors']:>12} {p['size_mb']:>10}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
