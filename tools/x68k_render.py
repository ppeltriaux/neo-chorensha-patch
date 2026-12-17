#!/usr/bin/env python3
"""Reference renderer of Chorensha v1.10's frames on the X68000 (v1.10 Plan 3 Task 4): the oracle
the Neo Geo's picture is checked against (tools/framecheck.py, make framecheck).

From the state tests/x68k/frame_dump.lua dumps at a key (load_state) or any dict of that shape:

  sprites   the XSP request list of the frame as xsp_set / xobj_set wrote it, in set order:
            [x, y, pt, info], x and y in sprite coordinates (field origin (16, 16); XSP stores x
            and y as 10.6 fixed point and keeps the integer part: y's word carries x's fraction in
            bits 10-15, masked off here), pt the PCG_DAT pattern (0-1,816), info the XSP INFO word
            (bit 15 V flip, 14 H flip, 11-8 colour block, 5-0 priority)
  pcg       PCG_DAT, the 1,817 patterns XSP is given at start-up (xsp_pcgdat_set: 128 bytes each,
            four 8 x 8 quadrants TL, BL, TR, BR, 4 bytes a row, the left pixel in the high nibble)
  palette   512 words: $E82000 graphic colours 0-255, $E82200 text / sprite colours
  crtc      R0-R23 (R6/R7 the display's first raster and the one after its last; R10/R11 the text
            scroll; R12-R19 the graphic scroll, 512 wrapping both ways); vc: VC R0-R2
  text      text VRAM planes 0-3, rows 0-255, 32 bytes each (plane-major; bit 7 = leftmost), at the
            frame's end; text_writes, the writes made to it while the frame was displayed
            ([raster, offset, old, new]: "xsp" draws each row as it was when the beam drew it)
  gvram     graphic pages 0 and 1 (256-colour mode, 512 x 512 bytes each: the low byte of each
            GVRAM word, $C00000 + page * $80000 + y * $400 + x * 2)
  hw        (the "xsp" mode only) the sprite registers as the frame showed them: regs, the 128
            sprites x (x, y, code, priority) at the frame's end; writes, those made while the frame
            was displayed, [raster, register word, old, new] in order; pcg, PCG RAM (256 x 128 B)

Modes:
  "full"  every requested sprite in pure XSP priority order (higher priority in front, equal
          priority the earlier-set in front; priorities below $10 never shown). What the Neo Geo
          should show (the v0.10 port's rule: XSP's raster bands may re-order overlapping sprites on
          the X68000, an accepted artifact; the MODE cap and the Neo Geo's own drops are
          framecheck.py's).
  "xsp"   what the X68000 showed: per field line, the hardware sprites as the registers held them
          while the line was drawn (a write during the display shows from the lines below its
          raster; lower sprite numbers in front), each drawn from the list entry it shows -- found
          by its place, flips, colour block and its PCG slot's bytes equal to the entry's PCG_DAT
          pattern (none found: HardwareMismatch) -- so the picture goes through the same pattern
          and list decoders as "full"; then the hardware's LINE_LIMIT sprites a line (line_limit
          None switches it off).
  mame=True renders what MAME 0.289 x68000 shows: no per-line limit, and a text or sprite pixel
  whose colour is black ($0000) is transparent (MAME's mixer tests the RGB value, not the index);
  so is the graphic pages' pixel (page 0's non-zero index over page 1's) when its colour is black:
  the back shows there (black, or in the flash text colour 0; "full" too shows the lit back there,
  as the original does, and draws a black graphic pixel black otherwise).

Layers (LAYERS, back to front as the game sets VC R1 $12E4): graphic page 1, graphic page 0,
sprites, text; their order from VC R1 (bits 8-13: graphics, text, sprites; bits 0-7 the graphic
planes: page 0 is planes 0-1, page 1 planes 2-3), each switched on by VC R2. A page's colour 0
and a sprite's colour 0 are transparent. The back is text colour 0 when it is not black: the
screen flash ($5A3A: VC R1 low byte | $0600 or $1200, text colour 0 $D6BE / $52BE), as MAME shows
it: where nothing is drawn, and over everything behind the text while the text is in front of the
sprites ($0600 puts the sprites in front: then it is only the back). Colours as MAME converts them: each 5-bit channel + the I bit -> 6 bits -> 8.
"""
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x68k_gfx  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
W = H = 256
GV = x68k_gfx.GV_W               # 512: a graphic page's width and height in VRAM
LINE_LIMIT = 32                  # sprites per line on the X68000 (MAME does not model it)
LAYERS = ("gr1", "gr0", "sprite", "text")
PCG_SLOTS = 256                  # PCG RAM: 256 patterns of 128 bytes


class HardwareMismatch(Exception):
    """A hardware sprite no entry of the list asks for (the "xsp" mode)."""


# --- inputs ----------------------------------------------------------------------------------

def _read(path):
    with open(path, "rb") as f:
        return f.read()


def load_state(dump_dir, key):
    """A frame_dump.lua dump: <key>.json, _text.bin, _gvram.bin, _hw.bin (sprite registers and PCG
    RAM), _shot.bin (MAME's screen, as RGB bytes here) when present, and the run's pcg.bin."""
    with open(os.path.join(dump_dir, key + ".json")) as f:
        st = json.load(f)
    st["text"] = _read(os.path.join(dump_dir, key + "_text.bin"))
    st["gvram"] = x68k_gfx.gvram_pages(_read(os.path.join(dump_dir, key + "_gvram.bin")))
    st["pcg"] = _read(os.path.join(dump_dir, "pcg.bin"))
    p = os.path.join(dump_dir, key + "_hw.bin")
    if os.path.exists(p):
        raw = _read(p)
        st["hw"] = {"regs": list(struct.unpack(">512H", raw[:1024])), "pcg": raw[1024:],
                    "writes": st.get("hw_writes", [])}
    p = os.path.join(dump_dir, key + "_shot.bin")
    st["shot"] = None
    if os.path.exists(p):
        bgra = _read(p)
        rgb = bytearray(W * H * 3)
        rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
        st["shot"] = bytes(rgb)
    st.setdefault("xscroll", 0)
    return st


def save_state(dump_dir, key, st):
    """The other way round (tests: a made-up state written as frame_dump.lua writes it)."""
    js = {k: v for k, v in st.items()
          if k not in ("text", "gvram", "pcg", "hw", "shot") and not k.startswith("_")}
    if "hw" in st:
        js["hw_writes"] = st["hw"]["writes"]
    with open(os.path.join(dump_dir, key + ".json"), "w") as f:
        json.dump(js, f)
    with open(os.path.join(dump_dir, key + "_text.bin"), "wb") as f:
        f.write(st["text"])
    with open(os.path.join(dump_dir, key + "_gvram.bin"), "wb") as f:
        f.write(bytes(st["gvram"][0]) + bytes(st["gvram"][1]))
    with open(os.path.join(dump_dir, "pcg.bin"), "wb") as f:
        f.write(st["pcg"])
    if "hw" in st:
        with open(os.path.join(dump_dir, key + "_hw.bin"), "wb") as f:
            f.write(struct.pack(">512H", *st["hw"]["regs"]) + st["hw"]["pcg"])


def mame_rgb(w):
    """X68000 GGGGG RRRRR BBBBB I -> (r, g, b) as MAME's palette makes it (pal6bit)."""
    i = w & 1
    six = lambda c: (c << 1 | i)
    eight = lambda v: (v << 2) | (v >> 4)
    return (eight(six((w >> 6) & 31)), eight(six((w >> 11) & 31)), eight(six((w >> 1) & 31)))


# --- sprites ---------------------------------------------------------------------------------

def sprite_order(sprites):
    """XSP's priority order: indices of the shown entries, highest priority (info & $3F) first,
    equal priorities in set order. Entries below $10 are never shown."""
    keep = [i for i, s in enumerate(sprites) if (s[3] & 0x3F) >= 0x10]
    return sorted(keep, key=lambda i: -(sprites[i][3] & 0x3F))


def _pattern(state, pt):
    cache = state.setdefault("_pats", {})
    g = cache.get(pt)
    if g is None:
        g = cache[pt] = x68k_gfx.decode_pcg(state["pcg"][pt * 128:pt * 128 + 128])[0]
    return g


def _entry_xy(s):
    return s[0] & 0x3FF, s[1] & 0x3FF


def hw_lines(state):
    """Per field line 0-255, the 128 hardware sprites (x, y, code, priority) as the registers held
    them while the line's first raster (R6 + 2 y) was drawn: the frame's end registers with the
    writes made during the display at or below that raster taken back."""
    hw, crtc = state["hw"], state["crtc"]
    r6, r7 = crtc[6], crtc[7]
    disp = [w for w in hw["writes"] if r6 <= w[0] < r7]
    regs = list(hw["regs"])
    for raster, idx, old, new in reversed(disp):
        regs[idx] = old
    out, j = [], 0
    cur = tuple(tuple(regs[4 * n:4 * n + 4]) for n in range(128))
    for y in range(H):
        r = r6 + 2 * y
        changed = False
        while j < len(disp) and disp[j][0] < r:
            regs[disp[j][1]] = disp[j][3]
            j += 1
            changed = True
        if changed:
            cur = tuple(tuple(regs[4 * n:4 * n + 4]) for n in range(128))
        out.append(cur)
    return out


def _hw_matcher(state):
    """(x, y, code) of a hardware sprite -> the index of a list entry it shows."""
    sp, pcg = state["sprites"], state["pcg"]
    by = {}
    for i in sprite_order(sp):
        s = sp[i]
        k = _entry_xy(s) + (s[3] & 0xCF00, pcg[s[2] * 128:s[2] * 128 + 128])
        by.setdefault(k, i)
    hpcg = state["hw"]["pcg"]
    memo = {}

    def match(x, y, code):
        k = (x & 0x3FF, y & 0x3FF, code)
        if k not in memo:
            slot = code & 0xFF
            key = (k[0], k[1], code & 0xCF00, hpcg[slot * 128:slot * 128 + 128])
            if key not in by:
                raise HardwareMismatch("hardware sprite x %d y %d code %04X: no list entry shows it"
                                       % (k[0], k[1], code))
            memo[k] = by[key]
        return memo[k]
    return match


def _sprite_layer(state, mode, line_limit):
    """(256 x 256 text/sprite palette indices (block * 16 + colour; 0 = none), the list index each
    pixel comes from (None = none))."""
    sp = state["sprites"]
    layer = bytearray(W * H)
    owner = [None] * (W * H)
    if mode == "full":
        order = sprite_order(sp)
        per_line = [order] * H
    elif mode == "xsp":
        # (only the sprites a line shows are matched: a band's registers before XSP rewrites them
        # may hold sprites that never reach a line they cover)
        match = _hw_matcher(state)
        per_line = []
        for y, regs in enumerate(hw_lines(state)):
            per_line.append([match(x, sy, code) for x, sy, code, pr in regs
                             if pr & 3 and 0 <= y - ((sy & 0x3FF) - 16) < 16])
    else:
        raise ValueError("mode %r: want 'xsp' or 'full'" % (mode,))
    for y in range(H):
        seen = 0
        base = y * W
        for i in per_line[y]:
            sx, sy = _entry_xy(sp[i])
            row = y - (sy - 16)
            if not 0 <= row < 16:
                continue
            seen += 1
            if line_limit is not None and seen > line_limit:
                break
            info = sp[i][3]
            g = _pattern(state, sp[i][2])
            src = g[15 - row] if info & 0x8000 else g[row]
            if info & 0x4000:
                src = src[::-1]
            hi = ((info >> 8) & 15) << 4
            for dx in range(16):
                xx = sx - 16 + dx
                c = src[dx]
                if c and 0 <= xx < W and owner[base + xx] is None:
                    layer[base + xx] = hi | c
                    owner[base + xx] = i
    return layer, owner


def _line_limit(mode, line_limit, mame):
    if mame:
        return None
    if line_limit == "default":
        return LINE_LIMIT if mode == "xsp" else None
    return line_limit


def sprite_owners(state, mode, line_limit="default", mame=False):
    """Per pixel (row-major) the index into state["sprites"] of the sprite drawn there in the
    sprite layer (None: no sprite pixel), before the other layers are mixed in."""
    return _sprite_layer(state, mode, _line_limit(mode, line_limit, mame))[1]


# --- text and graphic VRAM -----------------------------------------------------------------------

def text_as_drawn(state):
    """The text dump as MAME drew it line by line: text row y (field line y) is drawn at raster
    R6 + 2 y, so a write made during the display at or below that raster (text_writes: [raster,
    offset from $E00000, old word, new word]) is taken back on that row."""
    crtc = state["crtc"]
    r6, r7 = crtc[6], crtc[7]
    t = bytearray(state["text"])
    for raster, off, old, new in reversed(state.get("text_writes", [])):
        if not r6 <= raster < r7:
            continue
        p, rest = divmod(off, 0x20000)
        row, xb = divmod(rest, 128)
        if p < 4 and row < 256 and xb < 32 and raster >= r6 + 2 * row:
            o = p * 8192 + row * 32 + xb
            t[o] = old >> 8
            if xb + 1 < 32:
                t[o + 1] = old & 0xFF
    return bytes(t)


def _text_layer(state, mode="full"):
    crtc = state["crtc"]
    if crtc[10] & 0x3FF or crtc[11] & 0x3FF:
        raise NotImplementedError("text scroll %d,%d" % (crtc[10], crtc[11]))
    t = text_as_drawn(state) if mode == "xsp" else state["text"]
    out = bytearray(W * H)
    for y in range(H):
        for xb in range(32):
            b = [t[p * 8192 + y * 32 + xb] for p in range(4)]
            if not (b[0] | b[1] | b[2] | b[3]):
                continue
            for bit in range(8):
                m = 0x80 >> bit
                out[y * W + xb * 8 + bit] = ((1 if b[0] & m else 0) | (2 if b[1] & m else 0) |
                                             (4 if b[2] & m else 0) | (8 if b[3] & m else 0))
    return out


def _page_slots(vc1, vc2):
    """The 256-colour pages in VC R1's graphic order, front first: [(page, slot)], each switched on
    by VC R2's bit of its slot (MAME's composition of VC R0 mode 1: plane 0 is page 0's, plane 2
    page 1's; a slot holding plane 1 or 3 draws nothing of its own)."""
    out = []
    for slot in range(4):
        plane = (vc1 >> (2 * slot)) & 3
        if plane in (0, 2) and vc2 & (1 << slot):
            out.append((plane // 2, slot))
    return out


def _page_layer(state, page):
    """256 x 256 graphic indices of one page (0: nothing drawn), through its scroll: the low
    nibble at (R12, R13) (page 1: R16, R17), the high nibble at (R14, R15) (R18, R19), both
    wrapping at 512."""
    crtc = state["crtc"]
    img = state["gvram"][page]
    plane = 2 * page
    x0, y0 = crtc[12 + plane * 2] & 0x1FF, crtc[13 + plane * 2] & 0x1FF
    x1, y1 = crtc[14 + plane * 2] & 0x1FF, crtc[15 + plane * 2] & 0x1FF
    out = bytearray(W * H)
    for y in range(H):
        ra, rb = ((y + y0) & 0x1FF) * GV, ((y + y1) & 0x1FF) * GV
        for x in range(W):
            out[y * W + x] = (img[ra + ((x + x0) & 0x1FF)] & 0x0F) | \
                             (img[rb + ((x + x1) & 0x1FF)] & 0xF0)
    return out


def layer_order(vc1, vc2):
    """The layers shown, front first: text, sprites and the graphic pages by VC R1's priorities
    (bits 8-9 graphics, 10-11 text, 12-13 sprites; equal ones text, sprites, graphics), the pages
    among themselves by their slots, each switched on by VC R2 (bit 5 text, 6 sprites, 0-4 the
    graphic slots)."""
    gfx_pri = min((vc1 >> 8) & 3, 2)
    text_pri = min((vc1 >> 10) & 3, 2)
    spr_pri = min((vc1 >> 12) & 3, 2)
    order = []
    for p in range(3):
        if text_pri == p and vc2 & 0x20:
            order.append("text")
        if spr_pri == p and vc2 & 0x40:
            order.append("sprite")
        if gfx_pri == p:
            order += ["gr%d" % page for page, _ in _page_slots(vc1, vc2)]
    return order


# --- composition -----------------------------------------------------------------------------

def render_layers(state, mode, line_limit="default", mame=False, layers=LAYERS):
    """(words, owners): per pixel (row-major) the X68000 colour word that shows there (text and
    sprite colours from $E82200, graphic colours from $E82000; the flash's back, text colour 0,
    where nothing else is; None where nothing is drawn: black on the X68000 and on the Neo Geo),
    and the layer it comes from ("text", "sprite", "gr0", "gr1", "back" or None). Layers not in
    `layers` are taken as transparent."""
    line_limit = _line_limit(mode, line_limit, mame)
    pal = state["palette"]
    tpal, gpal = pal[256:], pal[:256]
    vc1, vc2 = state["vc"][1], state["vc"][2]
    if vc2 & 0x1F and state["vc"][0] & 3 != 1:
        raise NotImplementedError("graphic mode VC R0 = %04X" % state["vc"][0])
    order = [n for n in layer_order(vc1, vc2) if n in layers]
    src = {}
    if "text" in order:
        src["text"] = _text_layer(state, mode)
    if "sprite" in order:
        src["sprite"] = _sprite_layer(state, mode, line_limit)[0]
    for n in order:
        if n.startswith("gr"):
            src[n] = _page_layer(state, int(n[2]))
    back = tpal[0] if tpal[0] else None       # the flash: text colour 0 lit
    full = layer_order(vc1, vc2)
    # the lit back hides what is behind the text only while the text is in front of the sprites
    # (the v0.10 port's MAME measurement); in the flash's $06E4 it is only the back
    hides = back is not None and "text" in full and (
        "sprite" not in full or full.index("text") < full.index("sprite"))
    words = [None] * (W * H)
    owners = [None] * (W * H)
    for i in range(W * H):
        for name in order:
            c = src[name][i]
            if name == "text" or name == "sprite":
                if c and (not mame or tpal[c]):
                    words[i], owners[i] = tpal[c], name
                    break
                if name == "text" and hides:
                    words[i], owners[i] = back, "back"       # the lit back hides what is behind
                    break
            elif c:
                if gpal[c] or (back is None and not mame):
                    words[i], owners[i] = gpal[c], name
                elif back is not None:           # the pages' black pixel shows the lit back
                    words[i], owners[i] = back, "back"
                break
        else:
            if back is not None:
                words[i], owners[i] = back, "back"
    return words, owners


def render_words(state, mode, line_limit="default", mame=False, layers=LAYERS):
    """The field as X68000 palette words (render_layers' words)."""
    return render_layers(state, mode, line_limit, mame, layers)[0]


def render(state, mode, line_limit="default", mame=False, layers=LAYERS):
    """The field (256 x 256 RGB bytes) of state in mode "xsp" or "full" through MAME x68000's
    colour conversion (None: black). line_limit: sprites per line for "xsp" (default LINE_LIMIT;
    None or mame=True: no limit). layers: the subset of LAYERS to draw."""
    words = render_words(state, mode, line_limit, mame, layers)
    cache = {}
    out = bytearray(W * H * 3)
    for i, w in enumerate(words):
        rgb = cache.get(w)
        if rgb is None:
            rgb = cache[w] = bytes(mame_rgb(w or 0))
        out[3 * i:3 * i + 3] = rgb
    return bytes(out)


def save_png(img, path, w=W, h=H):
    """RGB bytes -> PNG (zlib only)."""
    import zlib
    raw = b"".join(b"\0" + img[y * w * 3:(y + 1) * w * 3] for y in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
                chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="render a frame_dump.lua dump to PNG")
    ap.add_argument("dump_dir")
    ap.add_argument("key")
    ap.add_argument("--mode", default="xsp", choices=("xsp", "full"))
    ap.add_argument("--mame", action="store_true")
    ap.add_argument("--out", required=True)
    ap.add_argument("--diff", help="also write MAME's shot with the differing pixels in magenta")
    a = ap.parse_args(argv)
    st = load_state(a.dump_dir, a.key)
    img = render(st, a.mode, mame=a.mame)
    save_png(img, a.out)
    if a.diff and st["shot"]:
        d = bytearray(st["shot"])
        n = 0
        for i in range(0, len(d), 3):
            if img[i:i + 3] != st["shot"][i:i + 3]:
                d[i:i + 3] = b"\xff\x00\xff"
                n += 1
        save_png(bytes(d), a.diff)
        print("%s: %d pixels differ" % (a.key, n))
    return 0


if __name__ == "__main__":
    sys.exit(main())
