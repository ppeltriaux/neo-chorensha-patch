#!/usr/bin/env python3
"""Repackage the built cart as a stand-in for a Neo Geo set that arcade front-ends already know
(adapted from neo-r-type's tools/mkstandin.py, whose stand-in is quizkof; v0.10's was marukodq).

Arcade front-ends run Neo Geo games from MAME's game list, not from software-list carts, so the
cart goes out under the name of an existing set with that set's file layout. v1.10's set (Plan 4
Task 3; docs/notes/v110-sound.md "The stand-in") is lastblad (The Last Blade / Bakumatsu Roman -
Gekka no Kenshi, SNK 1997, NGM-2340; MAME snk/neogeo.cpp): a plain parent cart (the slot's plain
ROM board, no protection, no encryption, no init of its own; joystick controls) known to MAME 0.258
(an older MAME) and 0.289 with the same files, and a 16 MB V region with no ADPCM-B
region of its own, which holds v1.10's V-ROM (adpcm.VROM_SIZE) whole:

  234-p1.p1   1 MB     maincpu 0 (load16_word_swap)        our P1 as built (word-swapped)
  234-p2.sp2  4 MB     maincpu 1 MB (banked at $200000)    $FF (program space: nothing there)
  234-s1.s1   128 KB   fixed 0                             our S1
  234-m1.m1   128 KB   audiocpu 0                          our M1
  234-v1.v1   4 MB     ymsnd:adpcma 0                      our V-ROM's first 4 MB (the effects first)
  234-v2.v2   4 MB     ymsnd:adpcma 4 MB                   its second 4 MB
  234-v3.v3   4 MB     ymsnd:adpcma 8 MB                   its third
  234-v4.v4   4 MB     ymsnd:adpcma 12 MB                  its fourth
  234-c1.c1   8 MB     sprites 0, even bytes               our C1 (1 MB) padded with zeros
  234-c2.c2   8 MB     sprites 1, odd bytes                our C2 (1 MB) padded with zeros
  234-c3..c6  8, 8, 4, 4 MB   sprites from 16 MB           zeros

The C1/C2 pair is interleaved byte by byte from offset 0 as on our cart, so our 2 MB of tiles are
the region's first 2 MB, tile numbers unchanged. The V files split the V-ROM at the region's own
offsets, so every sample's address is the cart's (a V-ROM shorter than the set's V is padded with
zeros). MAME reports the checksums as wrong and runs it. The Neo Geo BIOS set (neogeo.zip) must sit
in the same folder.

Input: the cart tools/mkcart.py built (<build>/<ngh>-p1.p1 and the rest, make cart). Output:
build/standin/lastblad.zip by default (make standin). The zip holds the port's P-ROM, art and
sound, derived from the user's dump of the original: never committed (build/ is ignored).

  .venv/bin/python -I tools/mkstandin.py --frames A B KEY

compares one frame captured on the set (tests/neo/frames.lua --standin, into A) with the same
frame captured on the cart (B): <KEY>_screen.bin, _vram.bin and _pal.bin byte for byte (make
standin: one title frame, Task 3 review M2: MAME masks the set's sprite addresses by its 40 MB
region rounded up, the cart's by its 2 MB, so tiles from 16,384 up would differ; the port's are
below 4,300). Prints "standin title: ..." and exits 1 on a difference.
"""
import argparse
import glob
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mkcart  # noqa: E402

SET = "lastblad"
PREFIX = "234"
# The set's files in MAME's order: (file, size, the cart file's extension it comes from or None
# for fill, offset into that cart file)
LAYOUT = [
    ("234-p1.p1", 0x100000, "p1", 0),
    ("234-p2.sp2", 0x400000, None, 0),
    ("234-s1.s1", 0x020000, "s1", 0),
    ("234-m1.m1", 0x020000, "m1", 0),
    ("234-v1.v1", 0x400000, "v1", 0x000000),
    ("234-v2.v2", 0x400000, "v1", 0x400000),
    ("234-v3.v3", 0x400000, "v1", 0x800000),
    ("234-v4.v4", 0x400000, "v1", 0xC00000),
    ("234-c1.c1", 0x800000, "c1", 0),
    ("234-c2.c2", 0x800000, "c2", 0),
    ("234-c3.c3", 0x800000, None, 0),
    ("234-c4.c4", 0x800000, None, 0),
    ("234-c5.c5", 0x400000, None, 0),
    ("234-c6.c6", 0x400000, None, 0),
]
# Where MAME loads each file: (region, offset), as 0.289's -listxml and 0.258's ROM_START give them
# (tests/tools/test_mkstandin.py)
REGIONS = {
    "234-p1.p1": ("cslot1:maincpu", 0x000000),
    "234-p2.sp2": ("cslot1:maincpu", 0x100000),
    "234-s1.s1": ("cslot1:fixed", 0),
    "234-m1.m1": ("cslot1:audiocpu", 0),
    "234-v1.v1": ("cslot1:ymsnd:adpcma", 0x000000),
    "234-v2.v2": ("cslot1:ymsnd:adpcma", 0x400000),
    "234-v3.v3": ("cslot1:ymsnd:adpcma", 0x800000),
    "234-v4.v4": ("cslot1:ymsnd:adpcma", 0xC00000),
    "234-c1.c1": ("cslot1:sprites", 0x0000000),
    "234-c2.c2": ("cslot1:sprites", 0x0000001),
    "234-c3.c3": ("cslot1:sprites", 0x1000000),
    "234-c4.c4": ("cslot1:sprites", 0x1000001),
    "234-c5.c5": ("cslot1:sprites", 0x2000000),
    "234-c6.c6": ("cslot1:sprites", 0x2000001),
}
V_REGION = "cslot1:ymsnd:adpcma"
V_TOTAL = sum(n for f, n, _, _ in LAYOUT if REGIONS[f][0] == V_REGION)    # 16 MB


FRAME_PARTS = ("screen", "vram", "pal")     # a frames.lua capture: the picture, sprite VRAM, palette


def vfile_at(addr):
    """The set's V file that holds V-ROM address addr (the V files split the V-ROM at their region
    offsets)."""
    for name, size, _, _ in LAYOUT:
        region, off = REGIONS[name]
        if region == V_REGION and off <= addr < off + size:
            return name
    raise ValueError("V-ROM address %#x is past the set's %#x bytes of V" % (addr, V_TOTAL))


def frame_diff(a, b, key):
    """One frame's capture in folder a against the same in folder b (tests/neo/frames.lua's
    <key>_<part>.bin, FRAME_PARTS) -> what differs ([] when every part is the same)."""
    bad = []
    for part in FRAME_PARTS:
        name = "%s_%s.bin" % (key, part)
        try:
            with open(os.path.join(a, name), "rb") as f:
                x = f.read()
            with open(os.path.join(b, name), "rb") as f:
                y = f.read()
        except OSError as e:
            bad.append("%s: %s" % (part, e))
            continue
        if len(x) != len(y):
            bad.append("%s: %d bytes against %d" % (part, len(x), len(y)))
        elif x != y:
            d = [i for i in range(len(x)) if x[i] != y[i]]
            bad.append("%s: %d bytes differ (the first at %#x)" % (part, len(d), d[0]))
    return bad


def fill(name):
    """The byte a file (or its tail) is filled with: $FF in program space, else 0."""
    return 0xFF if REGIONS[name][0] == "cslot1:maincpu" else 0


def cart_file(build, ext):
    """The cart's file of that extension: its prefix is the NGH number mkcart.py read from p1.bin
    (so another NGH's files left in the folder are not taken); without p1.bin, the one such file."""
    found = [p for p in glob.glob(os.path.join(build, "*-%s.%s" % (ext, ext)))
             if os.path.basename(p)[:3] != PREFIX]
    p1 = os.path.join(build, "p1.bin")
    if os.path.exists(p1):
        own = "%03x-" % mkcart.ngh(mkcart.read(p1))
        found = [p for p in found if os.path.basename(p).startswith(own)]
    if len(found) != 1:
        sys.exit("%s: %s cart file(s) *-%s.%s: build the cart first (make cart)" % (
            build, len(found) or "no", ext, ext))
    return found[0]


def roms(build):
    """{file name in the set: bytes} (module doc's table)."""
    src = {}
    for _, _, ext, _ in LAYOUT:
        if ext and ext not in src:
            with open(cart_file(build, ext), "rb") as f:
                src[ext] = f.read()
    # the V files are the V-ROM split at their region offsets
    for name, _, ext, off in LAYOUT:
        if REGIONS[name][0] == V_REGION and (ext, off) != ("v1", REGIONS[name][1]):
            sys.exit("%s: not the V-ROM at its region offset %#x" % (name, REGIONS[name][1]))
    # every byte of the cart has a place: P/S/M exactly, V and C within the files they fill
    room = {ext: sum(n for _, n, e, _ in LAYOUT if e == ext) for ext in src}
    for ext, data in src.items():
        if ext in ("p1", "s1", "m1") and len(data) != room[ext]:
            sys.exit("%s is %#x bytes, the set's %s is %#x" % (ext, len(data), ext, room[ext]))
        if len(data.rstrip(b"\0")) > room[ext]:
            sys.exit("%s: %#x bytes used, more than the set's %#x" % (
                ext, len(data.rstrip(b"\0")), room[ext]))
    out = {}
    for name, size, ext, off in LAYOUT:
        data = src[ext][off:off + size] if ext else b""
        out[name] = data.ljust(size, bytes([fill(name)]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--build", default="build/neo", help="the cart (tools/mkcart.py's output)")
    ap.add_argument("-o", "--out", default="build/standin/%s.zip" % SET)
    ap.add_argument("--frames", nargs=3, metavar=("SET_DIR", "CART_DIR", "KEY"),
                    help="compare one frame captured on the set with the cart's (no build)")
    a = ap.parse_args(argv)
    if a.frames:
        bad = frame_diff(*a.frames)
        print("standin title: %s (%s) %s" % (a.frames[2], ", ".join(FRAME_PARTS),
              "as the cart's, byte for byte" if not bad else "FAIL: " + "; ".join(bad)))
        return 1 if bad else 0
    files = roms(a.build)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    mkcart.write_zip(a.out, files)
    print("%s: %d bytes, set %s (%s)" % (a.out, os.path.getsize(a.out), SET,
                                         ", ".join("%s %#x" % (n, len(d)) for n, d in files.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
