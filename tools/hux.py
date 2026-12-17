"""Read a plain Human68k HU executable (.X, no packer: v1.10's SZ2.X) and list its relocations.

  .venv/bin/python -I tools/hux.py --x build/orig/disk/CRS68K/SZ2.X --out build/orig

Writes <out>/sz2.bin (text+data relocated to base 0) and <out>/sz2.json
{text, data, bss, entry, relocs}, the format tools/unplzx.py writes for v0.10's packed SZ2.X: each
reloc is the offset of a 32-bit word holding a base-0 address.

The HU header ($40 bytes): "HU", base address $04, entry $08, text $0C, data $10, bss $14, the
relocation table's size $18. Text, data and the table follow it. The table is a list of word deltas
from the previous relocation (the first from the start of text); a word $0001 is followed by the
delta as a long. An odd delta marks a 16-bit relocation, which sz2.json cannot hold: refused.
"""
import argparse
import json
import os
import struct
import sys

HDR = 0x40


def convert(x):
    """Return (meta, base0_image) for a plain HU .X (ValueError when it is not one)."""
    if len(x) < HDR or x[0:2] != b"HU":
        raise ValueError("not a Human68k HU executable")
    base, entry, text, data, bss, rsize = struct.unpack(">IIIIII", x[4:0x1C])
    n = text + data
    if len(x) < HDR + n + rsize:
        raise ValueError("file too short: %d bytes, the header says %d" % (len(x), HDR + n + rsize))
    img = bytearray(x[HDR:HDR + n])
    table = x[HDR + n:HDR + n + rsize]
    relocs = []
    pos, i = 0, 0
    while i < len(table):
        (d,) = struct.unpack_from(">H", table, i)
        i += 2
        if d == 1:
            if i + 4 > len(table):
                raise ValueError("relocation table ends inside a long delta")
            (d,) = struct.unpack_from(">I", table, i)
            i += 4
        if d & 1:
            raise ValueError("word relocation (delta $%X) at $%X: not supported" % (d, pos + d - 1))
        if relocs and d == 0:
            raise ValueError("zero delta after $%X" % pos)
        pos += d
        if pos + 4 > n:
            raise ValueError("relocation at $%X outside text+data ($%X)" % (pos, n))
        (w,) = struct.unpack_from(">I", img, pos)
        struct.pack_into(">I", img, pos, (w - base) & 0xFFFFFFFF)
        relocs.append(pos)
    meta = {"text": text, "data": data, "bss": bss, "entry": entry - base, "relocs": relocs}
    return meta, bytes(img)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--x", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    with open(a.x, "rb") as f:
        meta, img = convert(f.read())
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "sz2.bin"), "wb") as f:
        f.write(img)
    with open(os.path.join(a.out, "sz2.json"), "w") as f:
        json.dump(meta, f)
    print("sz2.bin %d bytes, %d relocs, entry $%X" % (len(img), len(meta["relocs"]), meta["entry"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
