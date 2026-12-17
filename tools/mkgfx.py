#!/usr/bin/env python3
"""Convert Chorensha v1.10's art for the Neo Geo (v1.10 Plan 3 Task 5; docs/notes/v110-graphics.md).

Inputs (the user's files; nothing derived is committed; and the side strips' art, which is ours):
  <preinit>/snapshot.json, memory.bin  the start-up snapshot: the XSP pattern heap block (1,817 PCG
                                       patterns, xsp_pcgdat_set's pcg)
  <orig>/disk/CRS68K/XSP_DAT/          the cell routine's art ($301F6, globals.md): bank 0
                                       bg_pcg.sp (256 8 x 8 chips) and map.chp (256 cells of 4 x 4
                                       chip words), bank 1 end_pcg.sp and end.chp (the ending's);
                                       map.bg0 / map.bg1 (the pages' cell maps: the gate figures
                                       only); SZ_TEXT.pcg (the text font); *.pal (the gate only)
  --strip art/strips/strip.png         the side strips (the v0.10 port's own art: tools/mkstrips.py)
Outputs in <out> (make gfx: build/gfx):
  c1.bin, c2.bin     the C-ROM pair (whole 1 MB chips)
  s1.bin             the S-ROM (128 KB): the font's 128 8 x 8 characters at FONT_FIX_BASE + code,
                     player 2's HUD copies of codes 0-$7E at P2_FONT_BASE + code, the side strips'
                     tiles from STRIP_TILE_BASE
  gfx.inc            the equates (at the include) and the tables (the GFX_DATA macro: boot.asm puts
                     them above the link data, in P1's free bytes)
  palettes.bin       the resume's palette RAM image (256 palettes x 16 big-endian words): black
                     ($8000) but the strips' colours, the backdrop and player 2's colours (the
                     game's colours come from its own buffers: Plan 3 Task 7)
  palette_map.json   X68000 colour -> [[Neo palette, entry], ...] it feeds ("graphic": 0-255,
                     "sprite": the text/sprite colours 0-255 as block * 16 + colour; decimal keys,
                     tools/framecheck.py's)
  bg_exceptions.json the pixels the near merges change (below), for tools/framecheck.py and Plan 3
                     Task 8's chain test
  gate.txt           the figures of the quarters of 16 or more colours (docs/notes/
                     v110-graphics.md "The split quarters")
Also read: data/bg_merges.json (tracked: the near merges, colour index pairs, no colour of the
original's; --remerge writes it again from the palette census, build/palcensus/census.json (make
pal-census gfx-merges); tests/tools/test_mkgfx.py test_near_merge_bound checks it against it).

C-ROM tiles (16 x 16): 0 blank | SPR_TILE_BASE + pt = XSP pattern pt (0-1,816, the identity of its
nibbles: palette PAL_SPR_BASE + colour block) | BG_TILE_BASE.. the background quarters' tiles
(deduplicated across both banks and the flips) | FONT_SPR_BASE + ch the font as sprite tiles (the
glyph in the top-left 8 x 8, palette PAL_TEXT) | FREE_TILE_BASE..FREE_TILE_END free.

The background. The game draws 32 x 32 cells ($301F6: 4 x 4 chips, each its chip, palette block
and flips; pixel = block * 16 + nibble, nibble 0 written as 0). A cell is four 16 x 16 quarters, a
Neo Geo tile each. BG_CELLS: 512 cells (bank * 256 + N), each its 4 quarters in the order TL, BL,
TR, BR (column-major: a chain sprite's two tiles, then the next sprite's), each (tile.w,
attribute.w) as SCB1 takes them (palette << 8 | V flip << 1 | H flip; tile < $10000). A quarter's
colours, graphic colour 0 left out (transparent: the tiles' pixel 0, on both pages as the
reference renderer has it), share one palette of 15 entries. A quarter of 16 or more colours cannot
be one tile: the user chose the near merges (Plan 3 Task 5b, docs/notes/v110-graphics.md "The split
quarters"): its colours merged (compute_merges: those every .pal file holds equal, then the
nearest at every palette the game shows with its bank: the palette census) until 15 are left,
data/bg_merges.json. A merged pixel whose two colours differ at some census palette of its bank
shows a colour the original does not draw there: bg_exceptions.json lists each (EXC_ABOUT), at most NEAR_MAX of 255 off in a channel.
Bank 1's quarters (the ending) are measured only at the palettes shown while each is on screen
(the user's (c), fix round 1); those still over NEAR_MAX are drawn pixel-exact in two tiles (the
user's (b)): the base in BG_CELLS with BG_OVL_FLAG ($0080, SCB1's tile bit 19: never set by a tile,
the shim clears it before SCB1), the overlay over it in BG_OVL, BG_OVL_COUNT entries (key.w = cell *
4 + quarter, tile.w, attribute.w), sorted by key (split_quarter: no pixel in both).
Palettes: the quarters' colour sets merged into PAL_BG_COUNT palettes from PAL_BG_BASE, the merge
minimising PAL_XTOTAL (the Neo entries the graphic colours feed: the cost of a full graphic
upload): a greedy packing of the maximal sets (the most shared colours first), relocations that
lower the total, MERGE_RESTARTS orders (a fixed seed: the output is reproducible).

Palettes: 0 = PAL_TEXT (fix palette 0: the fix layer's palette field has 4 bits; text colours 1-15,
but 1 and 5, which the font never uses: player 2's font, P2_HUD, fed by no X68000 colour); 10 and 11
entries 2-15 the side strips' (fix palettes); PAL_SPR_BASE + block (16-31) the sprite colour blocks
1-15 (v1.10's sprites use blocks 10 and 11 with entries 2-15, so the sprite palettes cannot be 0-15
as v0.10's: the strips hold 10/11); PAL_P2_BASE + block (48-63) player 2's (PAL_SPR_BASE + $20 +
block: INFO bit 13's $20 in sprites.asm ATTR; the co-op's Task 9: p2_palette, static);
PAL_BG_BASE.. the background's; 255 entry 15 the backdrop (black).
No X68000 colour feeds an entry 0 (refused): a colour the game changes at run time stays opaque.
PAL_XMAP, per X68000 colour (graphic 0-255, then text/sprite 256-511), the byte offset in PAL_XLIST
of its list: count, then the palette RAM byte offset (palette * 32 + entry * 2) of each Neo entry it
feeds (PAL_XLIST starts with the empty list; at most PAL_XMAX entries a colour). NEO_CHI / NEO_CLO:
neo_colour(w) = NEO_CHI[w >> 8] | NEO_CLO[w & $FF] (each output bit comes from one input bit).
BG0_TILEMAP (BG1_TILEMAP the same words): the blank maps sprites.asm Bg_Init writes until Plan 3
Task 8 draws the cells (tile 0 everywhere).
"""
import argparse
import collections
import colorsys
import glob
import json
import os
import random
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import x68k_gfx  # noqa: E402

C_TILE = 64                    # bytes per 16x16 tile per C-ROM chip
TILE_BLANK = 0
SPR_TILE_BASE = 0x0001
SPR_TILE_COUNT = 1817          # v1.10's XSP patterns (XSP_MEM.CNF PCG_MAX $719)
BG_TILE_BASE = 0x0720          # past the patterns' tiles (1 .. $719)
FONT_SPR_BASE = 0x1000         # the font as sprite tiles: tile = FONT_SPR_BASE + character
FONT_SPR_COUNT = 128
BG_SOLID_TILE = FONT_SPR_BASE + FONT_SPR_COUNT   # the name entry's solid page: every pixel entry 1
BG_SOLID_COLOUR = 1            # ... the X68000 graphic colour its _FILL draws (sprites.asm Iocs_FILL;
                               # test_link.py test_name_entry_fill), through palette PAL_SOLID entry 1
FREE_TILE_BASE = BG_SOLID_TILE + 1
FREE_TILE_END = 0x3FFF         # 1 MB per chip
S1_SIZE = 0x20000
FIX_TILE = 32
FONT_FIX_BASE = 0x0000         # the font is ASCII-ordered: code = tile, space and 0 blank
FONT_FIX_COUNT = 128
STRIP_TILE_BASE = 0x0180       # the side strips' tiles ($FF-$17F stay blank: $FF the BIOS's border)
STRIP_PALS = (10, 11)          # their palettes, entries 2-15 (tools/mkstrips.py)
STRIP_COLS = 4                 # fix columns 0-3 and 36-39 (screen x 0-31, 288-319) ...
STRIP_ROW, STRIP_ROWS = 2, 28  # ... rows 2-29: the 224 lines
FIX_FREE_END = S1_SIZE // FIX_TILE - 1
PAL_TEXT = 0
PAL_SPR_BASE = 16              # Neo palette = PAL_SPR_BASE + X68000 sprite block (1-15)
PAL_P2_BASE = PAL_SPR_BASE + 0x20   # player 2's sprite palettes (+ block 1-15): INFO bit 13 adds
                                    # $20 to sprites.asm ATTR's palette (boot.asm asserts it)
PAL_BG_BASE = 64               # the background's merged palettes ...
PAL_BACKDROP = 255             # ... below the backdrop's palette (entry 15)
P2_FONT_BASE = 0x80            # player 2's HUD font: fix tile P2_FONT_BASE + code (codes 0-$7E)
P2_FONT_COUNT = 0x7F
P2_FONT_ENTRIES = (1, 5)       # palette 0's entries the font never uses: P2's colours (fed by none)
P2_FONT_MAP = (0, 1, 1, 5, 5, 5, 5, 5, 1, 1, 1, 5, 5, 1, 1, 1)   # font colour index -> entry
# Player 2's colours (the v1.10 co-op plan's Task 9). Its sprites take Neo palette PAL_P2_BASE +
# block: coop.asm sets INFO bit 13 on everything player 2's pass sets (Coop_Colour: its ship, INFO
# $F3A and its blinks, and its muzzle flashes, block 2) and on its shots' attribute words (Coop_Own:
# blocks 2 and 5). The ship's pieces (patterns 526, 527) are block 9: xobj_set sets each piece's
# INFO ($6xx) ^ the object's ($F3A); its blinks' ($E3A, $A3A, $D3A, $83A) blocks 8, 12, 11, 14.
# Static in palettes.bin (Pal_Init's image at every resume; no X68000 colour feeds
# them, so one player pays nothing and the game's colour changes never reach them): p2_palette of
# the game's colours as the start-up leaves them (SPR_PAL_BUF: the sprite palette buffer, blocks
# 1-15; their entries 1 of blocks 1-11 the step ramp's start, static here). P2_TINTS: block -> how
# player 2's differ. "tint": every entry's hue made the given one (degrees), its saturation at least
# P2_TINT_SAT, its lightness kept (the ship's block 9 -- red, teal and pale blue -- made gold, the
# family of P2's font). "turn": the hue turned by the given degrees, lightness and saturation kept (the shots:
# block 2's orange to pink, 5's green to violet -- away from player 1's orange and green both, since
# gold shots would be player 1's orange ones). Every other block player 1's colours (the ship's
# blinks 8, 11, 12, 14: a blink's few frames in the original's look; gold there would hide it, the
# blocks' lightness close to block 9's). P2_HUD, palette 0's entries 1 and 5
# (P2_FONT_ENTRIES: player 2's HUD; the join prompt is in the normal font): gold and its orange
# shade (v0.10's), the ship's family.
SPR_PAL_BUF = 0x4B53E          # the sprite palette buffer, blocks 1-15 (link.py PAL_SP; framekeys.py)
P2_TINT_SAT = 0.85
P2_TINTS = {9: ("tint", 45), 2: ("turn", -70), 5: ("turn", 165)}
# The game's own INFO bit 13 (with bit 12: hi bytes $3x/$7x/$Bx/$Fx, XSP ignores both): patterns
# 488-496 of an explosion, blocks P2_GAME_BLOCKS, on 249 frames of the muteki record's whole game
# (measured: tests/neo/coop.lua colours_unused, which fails on any other block). In a one-player
# game too: they are drawn in PAL_P2_BASE + block. Since the co-op plan's Task 9b (the user's
# rulings of 2026-12-16: the original's colours, at no cost a sprite) those three palettes
# copy the plain ones: every X68000 colour of blocks P2_GAME_BLOCKS feeds PAL_P2_BASE + block's
# entry too (PAL_XMAP / PAL_XLIST: palette.asm's upload -- its lap and the cycle words -- writes a
# colour's entries together), and palettes.bin holds them as the plain ones. Player 2's sprites never take
# them: P2_REMAP sends those blocks to blocks player 2 never draws in (coop.asm Coop_P2Map: its ship
# 9 and blinks 8, 11, 12, 14, 15, its flashes 2, its shots 2 and 5), their palettes the source
# block's colours (p2_palette of the source).
P2_GAME_BLOCKS = (1, 5, 12)
P2_REMAP = {1: 3, 5: 6, 12: 13}
BG_COLS, BG_ROWS = 16, 32      # sprites.asm Bg_Init's chains (the blank maps until Task 8)
CELLS = 512                    # bank * 256 + N
EXC_ABOUT = ("The pixels the near merges change (tools/mkgfx.py, v1.10 Plan 3 Task 5b): each "
             "exception is a pixel of a background quarter, (bank, cell N, quarter in BG_CELLS' order "
             "TL BL TR BR, x 0-15, y 0-15 in the quarter as the cell routine $301F6 draws it): "
             "the cell's pixel (quarter >> 1) * 16 + x, (quarter & 1) * 16 + y holds graphic colour "
             "`original` in the original and shows `shown` on the Neo Geo, the two `diff` (1-%d) of "
             "255 apart in a channel at worst at the census palettes of the bank. cells: each "
             "listed cell's 32 x 32 graphic colour indices, row-major, as $301F6 draws it, so a "
             "picture check finds the cell in graphic VRAM by its pixels (tools/framecheck.py "
             "bg_exception_table).")
BG_OVL_FLAG = 0x0080           # BG_CELLS attribute: the quarter has a BG_OVL tile over it
GFX_ROM = 0x8000               # GFX_DATA's P-ROM home: $8000 up to the game (GAME_ROM, $10000)
NEAR_MAX = 8                   # the near merges' bound: of 255 in a channel, as MAME shows it
CENSUS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "build", "palcensus",
                           "census.json")
MERGES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "bg_merges.json")
MERGE_RESTARTS = 64
MERGE_SEED = 1
PULSE = (0x91, 0xA1, 0xD1, 0xE1)   # graphic colours $5A3A rewrites every blank (globals.md)
BANK_FILES = (("bg_pcg.sp", "map.chp"), ("end_pcg.sp", "end.chp"))
MAP_FILES = ("map.bg0", "map.bg1")  # the cell maps of page 0 and page 1 ($8C252 + page * $2000)
LINE_SPRITES = 96              # the Neo Geo's sprites a line
BG_LINE_SPRITES = 32           # the two shown pages' chains (16 sprites each) on every line


def rgb5(r, g, b):
    """5-bit channels (the X68000's) -> a Neo Geo palette word (bright: dark bit 0)."""
    return (r & 1) << 14 | (g & 1) << 13 | (b & 1) << 12 | (r >> 1) << 8 | (g >> 1) << 4 | (b >> 1)


P2_HUD = (rgb5(31, 26, 8), rgb5(26, 10, 0))   # player 2's font: gold, its orange shade (v0.10's)


# --- Neo Geo tile formats ----------------------------------------------------------------------

def encode_c_tile(g):
    """16x16 grid -> (C1 64 B, C2 64 B). Blocks TR, BR, TL, BL; per 8-px row the bytes of planes
    0, 1 (C1) and 2, 3 (C2), leftmost pixel = bit 0 (neo-r-type tools/png2crom.py)."""
    c1, c2 = bytearray(), bytearray()
    for bx, by in ((8, 0), (8, 8), (0, 0), (0, 8)):
        for y in range(8):
            planes = [0, 0, 0, 0]
            for x in range(8):
                v = g[by + y][bx + x]
                for p in range(4):
                    planes[p] |= ((v >> p) & 1) << x
            c1 += bytes(planes[0:2])
            c2 += bytes(planes[2:4])
    return bytes(c1), bytes(c2)


def decode_c_tile(c1, c2):
    g = [[0] * 16 for _ in range(16)]
    i = 0
    for bx, by in ((8, 0), (8, 8), (0, 0), (0, 8)):
        for y in range(8):
            planes = (c1[i], c1[i + 1], c2[i], c2[i + 1])
            i += 2
            for x in range(8):
                g[by + y][bx + x] = sum(((planes[p] >> x) & 1) << p for p in range(4))
    return g


FIX_PAIRS = (0x10, 0x18, 0x00, 0x08)   # row y: pixel pairs (0,1) (2,3) (4,5) (6,7); left = low nibble


def encode_fix_tile(g):
    out = bytearray(FIX_TILE)
    for y in range(8):
        for pair, base in enumerate(FIX_PAIRS):
            out[base + y] = (g[y][2 * pair] & 15) | (g[y][2 * pair + 1] & 15) << 4
    return bytes(out)


def decode_fix_tile(t):
    g = [[0] * 8 for _ in range(8)]
    for y in range(8):
        for pair, base in enumerate(FIX_PAIRS):
            g[y][2 * pair] = t[base + y] & 15
            g[y][2 * pair + 1] = t[base + y] >> 4
    return g


# --- the background's quarters -------------------------------------------------------------------

def cell_quarters(chips, cell):
    """The cell routine's 32 x 32 cell (x68k_gfx.cell_grid) as its four 16 x 16 quarters, in
    BG_CELLS' order TL, BL, TR, BR: tuples of rows of graphic colour indices."""
    g = x68k_gfx.cell_grid(chips, cell)
    return [tuple(tuple(row[(q >> 1) * 16:(q >> 1) * 16 + 16]) for row in g[(q & 1) * 16:(q & 1) * 16 + 16])
            for q in range(4)]


def flip(g, h, v):
    rows = g[::-1] if v else g
    return tuple(tuple(r[::-1]) if h else tuple(r) for r in rows)


def canonical(g):
    """(c, h, v): the least of g's four flips and the flips that make g of it: g = flip(c, h, v)."""
    return min((flip(g, h, v), h, v) for h in (0, 1) for v in (0, 1))


def colours(g):
    return frozenset(v for r in g for v in r) - {0}


def split_quarter(g, cost=None):
    """A quarter of 16 or more colours -> (base, overlay): two grids whose non-zero pixels are
    apart and together are g's, each of 15 colours or fewer. The cuts tried: by the four 8 x 8
    chips (each pixel to its chip's tile) and by colour block (each colour to its block's tile);
    the cheapest by cost(colour set) summed (default: the colours held, the larger tile's), the
    tile with more pixels the base. ValueError if no cut holds it."""
    cost = cost or len
    cands = []
    blocks = sorted({v >> 4 for r in g for v in r if v})
    for m in range(1, 8):                       # chip sets holding chip 0 (TL), not all four
        sel = {0} | {i + 1 for i in range(3) if m >> i & 1}
        if len(sel) == 4:
            continue
        pick = lambda x, y, v, sel=sel: ((y >> 3) | (x >> 3) << 1) in sel
        cands.append((0, m, pick))
    for m in range(1 << (len(blocks) - 1)):    # block sets holding the first block, not all
        sel = {blocks[0]} | {b for i, b in enumerate(blocks[1:]) if m >> i & 1}
        if len(sel) == len(blocks):
            continue
        pick = lambda x, y, v, sel=sel: (v >> 4) in sel
        cands.append((1, m, pick))
    best = None
    for kind, m, pick in cands:
        a = tuple(tuple(v if v and pick(x, y, v) else 0 for x, v in enumerate(r)) for y, r in enumerate(g))
        b = tuple(tuple(v if v and not pick(x, y, v) else 0 for x, v in enumerate(r)) for y, r in enumerate(g))
        ca, cb = colours(a), colours(b)
        if not ca or not cb or len(ca) > 15 or len(cb) > 15:
            continue
        score = (cost(ca) + cost(cb), max(len(ca), len(cb)), len(ca) + len(cb), kind, m)
        if best is None or score < best[0]:
            best = (score, a, b)
    if best is None:
        cs = sorted(colours(g))
        if len(cs) > 30:
            raise ValueError("a quarter of %d colours: two tiles hold 30" % len(cs))
        lo = set(cs[:15])
        a = tuple(tuple(v if v in lo else 0 for v in r) for r in g)
        b = tuple(tuple(v if v and v not in lo else 0 for v in r) for r in g)
        if len(colours(b)) > 15:
            raise ValueError("a quarter of %d colours" % len(cs))
        best = (None, a, b)
    _, a, b = best
    na, nb = (sum(1 for r in t for v in r if v) for t in (a, b))
    return (a, b) if na >= nb else (b, a)


def merge_quarter(g, pairs):
    """A quarter with its merged colours: each `from` of the (from, to[, diff]) pairs shown as its
    `to` (followed to the end of a chain), every other pixel as it is."""
    m = {p[0]: p[1] for p in pairs}

    def end(v):
        seen = set()
        while v in m and v not in seen:
            seen.add(v)
            v = m[v]
        return v
    return tuple(tuple(end(v) for v in r) for r in g)


def channel_diff(a, b):
    """The largest channel difference (of 255) between two X68000 palette words as MAME x68000
    shows them (x68k_render.mame_rgb: injective, so 0 only for equal words)."""
    import x68k_render
    return max(abs(x - y) for x, y in zip(x68k_render.mame_rgb(a), x68k_render.mame_rgb(b)))


def quarter_table(src):
    """The 512 cells' quarters -> (canonical quarters, uses {(cell, q): (index, h, v)}, first use
    {index: (cell, q)}): deduplicated across both banks and the flips."""
    quarters, index, uses, first = [], {}, {}, {}
    for c in range(CELLS):
        bank, n = divmod(c, 256)
        for q, g in enumerate(cell_quarters(src["chips"][bank], src["cells"][bank][n])):
            key, h, v = canonical(g)
            if key not in index:
                index[key] = len(quarters)
                quarters.append(key)
                first[index[key]] = (c, q)
            uses[(c, q)] = (index[key], h, v)
    return quarters, uses, first


def quarter_key(cq):
    c, q = cq
    return "%d:%d:%d" % (c >> 8, c & 255, q)


def census_basis(census):
    """The palette census (tools/palcensus.py, build/palcensus/census.json): {bank: [(key, 256
    words)]}, every distinct graphic palette the game showed while a cell of that bank was on
    screen, over the lock-step records' whole games."""
    pals = census["palettes"]
    return {b: [(k, pals[k]) for k in census["banks"][str(b)]] for b in (0, 1)}


def merge_groups(cs, cnt, basis, pal_files, where="a quarter"):
    """The near merges of one quarter's colours `cs` (pixel counts `cnt`) -> [[from, to, diff]].
    First the colours every .pal file holds equal (the pulse's four never merged); then, while more
    than 15 groups are left, the two nearest at the `basis` palettes (the largest channel
    difference over them and the groups' colours, the lowest indices on a tie); each group shown
    as its colour with the most pixels (the lowest on a tie); diff: that pair's largest channel
    difference at the basis (0: equal words at every one). A basis that does not separate the
    colours fails loudly: one with no palette, or none that shows the quarter lit -- in which its
    colours take at least half as many distinct words as it has colours (a fade to black or a
    flash collapses them to one or two: every pair would look equal, with no evidence)."""
    if not basis:
        raise SystemExit("error: %s: no palette of its banks in the census (make pal-census)" % where)
    most = max(len({p[a] for a in cs}) for p in basis)
    if 2 * most < len(cs):
        raise SystemExit("error: %s: no census palette separates its %d colours (at most %d distinct "
                         "words): a degenerate basis" % (where, len(cs), most))
    diff = lambda a, b: max(channel_diff(p[a], p[b]) for p in basis)
    groups = []
    for a in cs:
        for grp in groups:
            b = grp[0]
            if a not in PULSE and b not in PULSE and all(p[a] == p[b] for p in pal_files):
                grp.append(a)
                break
        else:
            groups.append([a])
    while len(groups) > 15:
        best = None
        for x in range(len(groups)):
            for y in range(x + 1, len(groups)):
                if any(a in PULSE for a in groups[x] + groups[y]):
                    continue
                d = max(diff(a, b) for a in groups[x] for b in groups[y])
                if best is None or d < best[0]:
                    best = (d, x, y)
        if best is None:
            raise SystemExit("error: %s: %d colours cannot merge to 15" % (where, len(cs)))
        _, x, y = best
        groups[x] += groups.pop(y)
    pairs = []
    for grp in groups:
        if len(grp) > 1:
            rep = max(grp, key=lambda a: (cnt[a], -a))
            pairs += [[a, rep, diff(a, rep)] for a in grp if a != rep]
    return sorted(pairs)


def compute_merges(src, census):
    """The near merges (the user's choice, Plan 3 Task 5b, fix round 1: measured against the palette
    census) -> {"merges": {"bank:N:quarter" of a quarter's first use: [[from, to, diff], ...]},
    "overlay": [first-use keys]} for every quarter of 16 or more colours, by merge_groups over a
    basis: a quarter drawn in bank 0 only, every palette the census saw while a bank 0 cell was on
    screen; one drawn in bank 1 (the ending), only the palettes shown while that quarter itself
    was on screen (the user's (c)). A bank 1 quarter whose best merges still differ by more than
    NEAR_MAX goes to "overlay": two tiles, pixel-exact (the user's (b)). A bank 0 quarter over the
    bound, or a quarter never on screen lit (merge_groups: a degenerate basis), fails loudly."""
    quarters, uses, first = quarter_table(src)
    basis = census_basis(census)
    pals = census["palettes"]
    pf = list(src["pal_files"].values())
    usesof = collections.defaultdict(list)
    for (c, q), (i, h, v) in uses.items():
        usesof[i].append(quarter_key((c, q)))
    merges, overlay = {}, []
    for i, g in enumerate(quarters):
        cs = sorted(colours(g))
        if len(cs) <= 15:
            continue
        key = quarter_key(first[i])
        if all(k.startswith("0:") for k in usesof[i]):
            plist = [p for _, p in basis[0]]
        else:
            plist = [pals[p] for p in sorted({p for k in usesof[i] for p in census["quarters"][k]["palettes"]})]
        cnt = collections.Counter(v for r in g for v in r if v)
        pairs = merge_groups(cs, cnt, plist, pf, "the quarter first drawn at %s" % key)
        if max([d for _, _, d in pairs] + [0]) <= NEAR_MAX:
            merges[key] = pairs
        elif key.startswith("0:"):
            raise SystemExit("error: bank 0's quarter %s cannot be merged within %d of 255" % (key, NEAR_MAX))
        else:
            overlay.append(key)
    return {"merges": merges, "overlay": sorted(overlay, key=lambda k: tuple(map(int, k.split(":"))))}


# --- palettes ------------------------------------------------------------------------------------

def _pack(order):
    """Greedy: each set into the palette it shares most colours with that still holds 15, else a
    new one -> [[set, ...] per palette]."""
    unions, members = [], []
    for s in order:
        best = None
        for i, u in enumerate(unions):
            ov = len(s & u)
            if ov and len(u | s) <= 15 and (best is None or ov > best[0]):
                best = (ov, i)
        if best is None:
            unions.append(set(s))
            members.append([s])
        else:
            unions[best[1]] |= s
            members[best[1]].append(s)
    return members


def _union(sets):
    u = set()
    for s in sets:
        u |= s
    return u


def _improve(members):
    """Move a set to another palette while that lowers the total entries."""
    changed = True
    while changed:
        changed = False
        unions = [_union(m) for m in members]
        for a in range(len(members)):
            for s in list(members[a]):
                rest = [m for m in members[a] if m is not s]
                gain = len(unions[a]) - len(_union(rest))
                best = None
                for b in range(len(members)):
                    if b == a:
                        continue
                    nu = unions[b] | s
                    if len(nu) <= 15:
                        d = len(nu) - len(unions[b]) - gain
                        if d < 0 and (best is None or d < best[0]):
                            best = (d, b)
                if best:
                    b = best[1]
                    members[a] = rest
                    members[b].append(s)
                    unions[a], unions[b] = _union(rest), unions[b] | s
                    changed = True
        members = [m for m in members if m]
    return members


def merge_palettes(sets, restarts=MERGE_RESTARTS, seed=MERGE_SEED):
    """Colour sets (graphic indices, no 0) -> (palettes, assignment). A palette: 16 entries, entry
    0 None (transparent), then its colours ascending, None for the unused. Minimises the total
    entries (PAL_XTOTAL): the maximal sets packed greedily (largest first, then `restarts`
    shuffled orders from `seed`), each packing improved by relocations; every set then takes the
    smallest palette that holds it."""
    sets = [frozenset(s) for s in sets]
    for s in sets:
        if len(s) > 15 or 0 in s:
            raise ValueError("a tile's colour set of %d (max 15, colour 0 transparent)" % len(s))
    uniq = {s for s in sets if s}
    maximal = sorted((s for s in uniq if not any(s < t for t in uniq)), key=lambda s: (-len(s), sorted(s)))
    rng = random.Random(seed)
    best = None
    for it in range(restarts + 1):
        order = maximal[:]
        if it:
            order.sort(key=lambda s: -len(s) + 3 * rng.random())
        members = _improve(_pack(order))
        unions = [sorted(_union(m)) for m in members]
        key = (sum(map(len, unions)), len(unions))
        if best is None or key < best[0]:
            best = (key, unions)
    unions = best[1] if best else [[]]
    pals = [[None] + u + [None] * (15 - len(u)) for u in unions]
    held = [set(u) for u in unions]
    assign = []
    for s in sets:
        fits = [(len(h), k) for k, h in enumerate(held) if s <= h]
        assign.append(min(fits)[1])
    return pals, assign


def neo_colour_tables():
    """(NEO_CHI, NEO_CLO): 256 words each, neo_colour(w) = NEO_CHI[w >> 8] | NEO_CLO[w & $FF]
    (the high byte's colour without the dark bit, which the low byte's I decides)."""
    return ([x68k_gfx.neo_colour(h << 8) & 0x7FFF for h in range(256)],
            [x68k_gfx.neo_colour(lo) for lo in range(256)])


def colour_lists(gmap, smap):
    """(PAL_XMAP, PAL_XLIST, most entries one colour feeds) from the maps X68000 colour index ->
    [[Neo palette, entry], ...] (graphic, text/sprite)."""
    xmap, xlist, most = [], [0], 0
    for i in range(512):
        entries = gmap[i] if i < 256 else smap[i - 256]
        if any(e == 0 for _, e in entries):
            raise SystemExit("error: X68000 colour $%03X feeds a Neo entry 0 (transparent)" % i)
        if not entries:
            xmap.append(0)
            continue
        xmap.append(2 * len(xlist))
        xlist += [len(entries)] + [(p * 16 + e) * 2 for p, e in entries]
        most = max(most, len(entries))
    return xmap, xlist, most


# --- gfx.inc ---------------------------------------------------------------------------------

def write_inc(path, equates, data, header, macro=None, extra=(), org=None, limit="$100000"):
    """equates: name -> value or (value, comment); data: label -> words (dc.w), inside the macro
    `macro` when given (at `org` when given, with <macro>_START / <macro>_END labels around them and
    a check that they end at or below `limit`); extra: lines after the tables (in the macro)."""
    lines = ["; " + h if h else ";" for h in header.splitlines()]
    lines.append("")
    for name, v in equates.items():
        v, note = v if isinstance(v, tuple) else (v, "")
        lines.append(("%-16s EQU $%04X" % (name, v)) + ("    ; " + note if note else ""))
    body = []
    for label, words in data.items():
        body += ["", "    even", label + ":"]
        for i in range(0, len(words), 8):
            body.append("    dc.w    " + ",".join("$%04X" % w for w in words[i:i + 8]))
    body += list(extra)
    if macro:
        lines += ["", "%s macro" % macro, ("    org     %s" % org) if org else "    cnop    0, 2",
                  "%s_START:" % macro] + body + [
            "", "%s_END:" % macro, "    if %s_END>%s" % (macro, limit),
            '    fail "the art\'s tables (gfx.inc %s) end past %s"' % (macro, limit),
            "    endif", "    endm"]
    else:
        lines += body
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def read_inc(path):
    """gfx.inc -> (equates {name: int}, data {label: [words]}); a label made EQU another label
    takes its words."""
    eq, data, cur, alias = {}, {}, None, {}
    with open(path) as f:
        text = f.read()
    for line in text.splitlines():
        line = line.split(";")[0].rstrip()
        m = re.match(r"^(\w+)\s+EQU\s+\$([0-9A-Fa-f]+)$", line)
        if m:
            eq[m.group(1)] = int(m.group(2), 16)
            continue
        m = re.match(r"^(\w+)\s+EQU\s+([A-Za-z_]\w*)$", line)
        if m:
            alias[m.group(1)] = m.group(2)
            continue
        m = re.match(r"^(\w+):$", line)
        if m:
            cur = data.setdefault(m.group(1), [])
            continue
        m = re.match(r"^\s+dc\.w\s+(.*)$", line)
        if m and cur is not None:
            cur += [int(w.strip().lstrip("$"), 16) for w in m.group(1).split(",")]
    for name, target in alias.items():
        if target in data:
            data[name] = data[target]
    return eq, {k: v for k, v in data.items() if v or k not in ("GFX_DATA_START", "GFX_DATA_END")}


# --- sources ---------------------------------------------------------------------------------

def load_sources(orig, preinit):
    """The art as the start-up loaded it: pcg (1,817 x 128 B, the heap block of xsp_pcgdat_set),
    chips[bank] (8,192 B), cells[bank][N] (16 words), maps[page] (8,192 cell bytes), font,
    pal_files {name: 256 words}, spr_pal (the sprite palette buffer SPR_PAL_BUF as the start-up
    leaves it: 256 X68000 words, block 0's 16 zero)."""
    with open(os.path.join(preinit, "snapshot.json")) as f:
        snap = json.load(f)
    with open(os.path.join(preinit, "memory.bin"), "rb") as f:
        mem = f.read()
    xsp_dat = os.path.join(orig, "disk", "CRS68K", "XSP_DAT")
    (call,) = [c for c in snap["xsp_calls"] if c["name"] == "xsp_pcgdat_set"]
    pcg_at = int(call["args"]["pcg"], 16) if isinstance(call["args"]["pcg"], str) else call["args"]["pcg"]
    lo = snap["layout"]["memory_bin"][0]            # base-0 offset of memory.bin[0]
    (blk,) = [h for h in snap["heap"] if h["start"] <= pcg_at < h["start"] + h["size"]]
    size = sum(os.path.getsize(os.path.join(xsp_dat, f.split("/")[-1])) for f in blk["files"])
    if size % 128 or size // 128 != SPR_TILE_COUNT:
        raise SystemExit("error: the PCG heap block's files hold %d bytes, not %d patterns" % (size, SPR_TILE_COUNT))
    pcg = mem[pcg_at - lo:pcg_at - lo + size]

    def rd(name):
        with open(os.path.join(xsp_dat, name), "rb") as f:
            return f.read()
    chips, cells = [], []
    for pcg_name, chp_name in BANK_FILES:
        c, t = rd(pcg_name), rd(chp_name)
        if len(c) != 256 * 32 or len(t) != 8 + 256 * 32 or struct.unpack(">2I", t[:8]) != (4, 4):
            raise SystemExit("error: %s / %s: not 256 chips and 256 cells" % (pcg_name, chp_name))
        chips.append(c)
        cells.append([list(struct.unpack(">16H", t[8 + n * 32:8 + n * 32 + 32])) for n in range(256)])
    maps = []
    for name in MAP_FILES:
        m = rd(name)
        if len(m) != 16 + 8 * 1024 or struct.unpack(">4I", m[:16]) != (1, 1, 8, 0x400):
            raise SystemExit("error: %s: not 8 maps of 1,024 cells" % name)
        maps.append(m[16:])
    pal_files = {}
    for p in sorted(glob.glob(os.path.join(xsp_dat, "*.pal"))):
        with open(p, "rb") as f:
            pal_files[os.path.basename(p)] = list(struct.unpack(">256H", f.read()[:512]))
    spr_pal = [0] * 16 + list(struct.unpack(">240H", mem[SPR_PAL_BUF - lo:SPR_PAL_BUF - lo + 480]))
    return {"pcg": pcg, "chips": chips, "cells": cells, "maps": maps, "font": rd("SZ_TEXT.pcg"),
            "pal_files": pal_files, "spr_pal": spr_pal}


# --- conversion ------------------------------------------------------------------------------

def p2_glyph(g):
    """A font glyph (8 x 8 colour indices) in player 2's HUD colours: P2_FONT_MAP's entries."""
    return [[P2_FONT_MAP[v] for v in row] for row in g]


def p2_palette(blk, words):
    """Player 2's Neo palette PAL_P2_BASE + blk from the game's colours of block blk (16 X68000
    words): entry 0 black (transparent); entries 1-15 P2_TINTS' change of each colour (HLS of its
    5-bit channels; the X68000's intensity bit dropped), or neo_colour's when the block has none.
    Never $0000 (a word a display may take as transparent): black is $8000."""
    how = P2_TINTS.get(blk)
    out = [x68k_gfx.neo_colour(0)]
    for w in words[1:16]:
        if how is None:
            out.append(x68k_gfx.neo_colour(w))
            continue
        h, l, s = colorsys.rgb_to_hls(((w >> 6) & 31) / 31, ((w >> 11) & 31) / 31, ((w >> 1) & 31) / 31)
        if how[0] == "tint":
            h, s = how[1] / 360, max(s, P2_TINT_SAT)
        else:
            h = (h + how[1] / 360) % 1
        out.append(rgb5(*(round(v * 31) for v in colorsys.hls_to_rgb(h, l, s))) or x68k_gfx.neo_colour(0))
    return out


def strips(strip):
    """The side strips (tools/mkstrips.py build() of the image or path `strip`): (tiles from
    STRIP_TILE_BASE, {palette: 16 words}, STRIP_MAP: the fix words of columns 0-3 then 36-39,
    each its rows STRIP_ROW..), as Text_Init writes them."""
    import mkstrips                                # (it imports this module)
    tl, tr, p10, p11, fixmap = mkstrips.build(strip)
    if mkstrips.TILE_BASE != STRIP_TILE_BASE or mkstrips.PALS != STRIP_PALS or \
            (mkstrips.W, mkstrips.H) != (8 * STRIP_COLS, 8 * STRIP_ROWS):
        raise SystemExit("error: tools/mkstrips.py's layout is not mkgfx's")
    words = [fixmap[side * 112 + r * STRIP_COLS + c] for side in (0, 1) for c in range(STRIP_COLS)
             for r in range(STRIP_ROWS)]
    return tl + tr, dict(zip(STRIP_PALS, (p10, p11))), words


def background(src, merges, overlay=()):
    """The 512 cells' quarters: those of 16 or more colours merged by `merges` (data/bg_merges.json:
    one tile), or, first drawn at a key in `overlay`, split in two tiles drawn one over the other
    (split_quarter: pixel-exact) -> {original: [canonical quarter], parts: {index: [grid] (one, or
    base and overlay)}, merged: {index: pairs}, overlay: {index}, uses: {(cell, q): (index, h, v)},
    first, pals, part_pal: {(index, k): palette}}."""
    quarters, uses, first = quarter_table(src)
    by_first = {quarter_key(cq): i for i, cq in first.items()}

    def big(key):
        i = by_first.get(key)
        if i is None or len(colours(quarters[i])) <= 15:
            raise SystemExit("error: %s: no quarter of 16 or more colours is first drawn there "
                             "(data/bg_merges.json: make gfx-merges)" % key)
        return i
    merged = {big(k): pairs for k, pairs in merges.items()}
    ovl = {big(k) for k in overlay}
    if ovl & set(merged):
        raise SystemExit("error: a quarter both merged and split (data/bg_merges.json)")
    small = [colours(g) for g in quarters if len(colours(g)) <= 15]
    pals0 = [set(p[1:]) - {None} for p in merge_palettes(small, restarts=0)[0]]

    def cost(st):
        return min([len(st - p) for p in pals0 if len(p | st) <= 15] + [len(st)])
    parts = {}
    for i, g in enumerate(quarters):
        if i in ovl:
            parts[i] = list(split_quarter(g, cost))
            continue
        m = merge_quarter(g, merged[i]) if i in merged else g
        if len(colours(m)) > 15:
            raise SystemExit("error: the quarter first drawn at %s has %d colours (data/bg_merges.json: "
                             "make gfx-merges)" % (quarter_key(first[i]), len(colours(m))))
        parts[i] = [m]
    keys = [(i, k) for i in range(len(quarters)) for k in range(len(parts[i]))]
    pals, assign = merge_palettes([colours(parts[i][k]) for i, k in keys])
    return {"original": quarters, "parts": parts, "merged": merged, "overlay": ovl, "uses": uses,
            "first": first, "pals": pals, "part_pal": dict(zip(keys, assign))}


def convert(src, strip, merges, overlay=()):
    pats = x68k_gfx.decode_pcg(src["pcg"])
    bg = background(src, merges, overlay)
    pals, part_pal, parts = bg["pals"], bg["part_pal"], bg["parts"]
    if PAL_BG_BASE + len(pals) > PAL_BACKDROP:
        raise SystemExit("error: %d background palettes (palettes %d-%d)" % (len(pals), PAL_BG_BASE, PAL_BACKDROP - 1))

    # the background's tiles: each part in its palette's entries, deduplicated with the flips
    tiles, tindex, ptile = [], {}, {}
    for (i, k), p in sorted(part_pal.items()):
        entries = pals[p]
        neo = tuple(tuple(entries.index(v) if v else 0 for v in r) for r in parts[i][k])
        if not any(any(r) for r in neo):
            ptile[(i, k)] = (TILE_BLANK, 0, 0)
            continue
        key, h, v = canonical(neo)
        if key not in tindex:
            tindex[key] = BG_TILE_BASE + len(tiles)
            tiles.append(key)
        ptile[(i, k)] = (tindex[key], h, v)
    if BG_TILE_BASE + len(tiles) > FONT_SPR_BASE:
        raise SystemExit("error: %d background tiles overflow tile $%04X" % (len(tiles), FONT_SPR_BASE))

    def scb1(i, k, h, v):
        t, th, tv = ptile[(i, k)]
        return t, (PAL_BG_BASE + part_pal[(i, k)]) << 8 | (v ^ tv) << 1 | (h ^ th)
    cells, ovl, exceptions, listed = [], [], [], set()
    for c in range(CELLS):
        for q in range(4):
            i, h, v = bg["uses"][(c, q)]
            t, a = scb1(i, 0, h, v)
            if len(parts[i]) == 2:
                a |= BG_OVL_FLAG
                ovl += [c * 4 + q, *scb1(i, 1, h, v)]
            cells += [t, a]
            if i not in bg["merged"]:
                continue
            d = {x: (y, dd) for x, y, dd in bg["merged"][i]}
            orig, shown = flip(bg["original"][i], h, v), flip(parts[i][0], h, v)
            for y in range(16):
                for x in range(16):
                    o = orig[y][x]
                    if o in d and d[o][1]:
                        assert shown[y][x] == d[o][0]
                        exceptions.append({"bank": c >> 8, "cell": c & 255, "quarter": q, "x": x, "y": y,
                                           "original": o, "shown": d[o][0], "diff": d[o][1]})
                        listed.add(c)
    exc = {"about": EXC_ABOUT % NEAR_MAX, "exceptions": exceptions,
           "cells": {"%d:%d" % (c >> 8, c & 255): [v for r in x68k_gfx.cell_grid(
               src["chips"][c >> 8], src["cells"][c >> 8][c & 255]) for v in r] for c in sorted(listed)}}

    # C-ROM
    c1, c2 = bytearray((FREE_TILE_END + 1) * C_TILE), bytearray((FREE_TILE_END + 1) * C_TILE)
    glyphs = x68k_gfx.decode_text_font(src["font"])
    font_spr = [[[g[y][x] if x < 8 and y < 8 else 0 for x in range(16)] for y in range(16)]
                for g in glyphs]
    for t, g in [(SPR_TILE_BASE + i, p) for i, p in enumerate(pats)] + \
                [(BG_TILE_BASE + i, g) for i, g in enumerate(tiles)] + \
                [(FONT_SPR_BASE + ch, g) for ch, g in enumerate(font_spr)] + \
                [(BG_SOLID_TILE, [[1] * 16 for _ in range(16)])]:
        a, b = encode_c_tile(g)
        c1[t * C_TILE:(t + 1) * C_TILE] = a
        c2[t * C_TILE:(t + 1) * C_TILE] = b

    # S-ROM: the font, player 2's HUD copies, the side strips
    s1 = bytearray(S1_SIZE)
    for ch, g in enumerate(glyphs):
        t = FONT_FIX_BASE + ch
        s1[t * FIX_TILE:(t + 1) * FIX_TILE] = encode_fix_tile(g)
    if any(v in P2_FONT_ENTRIES for g in glyphs for r in g for v in r):
        raise SystemExit("error: the font uses palette 0's entry 1 or 5 (player 2's HUD colours)")
    if FONT_FIX_BASE + len(glyphs) > P2_FONT_BASE or P2_FONT_BASE + P2_FONT_COUNT > 0xFF:
        raise SystemExit("error: player 2's font copies overlap the font or tile $FF")
    for ch in range(P2_FONT_COUNT):
        t = P2_FONT_BASE + ch
        s1[t * FIX_TILE:(t + 1) * FIX_TILE] = encode_fix_tile(p2_glyph(glyphs[ch]))
    strip_tiles, strip_pal, strip_map = strips(strip)
    n_strip = len(strip_tiles) // FIX_TILE
    fix_free = STRIP_TILE_BASE + n_strip
    if fix_free > FIX_FREE_END + 1:
        raise SystemExit("error: %d strip tiles overflow the S-ROM" % n_strip)
    s1[STRIP_TILE_BASE * FIX_TILE:fix_free * FIX_TILE] = strip_tiles

    # palette RAM: black but the strips' colours (entries 2-15, never $0000: opaque) and the
    # backdrop; what each X68000 colour feeds
    black = x68k_gfx.neo_colour(0)
    ram = [black] * (256 * 16)
    for p, words in strip_pal.items():
        for e in range(2, 16):
            ram[p * 16 + e] = words[e] or black
    for w in strip_map:
        t = (w & 0xFFF) * FIX_TILE
        for row in decode_fix_tile(s1[t:t + FIX_TILE]):
            for i in row:
                if i < 2 or (w >> 12) not in STRIP_PALS or ram[(w >> 12) * 16 + i] == 0:
                    raise SystemExit("error: a strip pixel of fix word $%04X is not opaque (entry %d)" % (w, i))
    ram[PAL_BACKDROP * 16 + 15] = black
    if not (PAL_SPR_BASE + 16 <= PAL_P2_BASE and PAL_P2_BASE + 16 <= PAL_BG_BASE
            and PAL_SPR_BASE >= 16 and not set(STRIP_PALS) & {PAL_TEXT}):
        raise SystemExit("error: the palette blocks overlap")
    # player 2's: its sprite palettes and its font's colours (fed by no X68000 colour: static)
    p2_src = {t: s for s, t in P2_REMAP.items()}
    for blk in range(1, 16):
        if blk in P2_GAME_BLOCKS:
            continue                                # (the game's own: the plain block's copies, below)
        n, s = PAL_P2_BASE + blk, p2_src.get(blk, blk)
        ram[n * 16:n * 16 + 16] = p2_palette(s, src["spr_pal"][s * 16:s * 16 + 16])
    for e, w in zip(P2_FONT_ENTRIES, P2_HUD):
        ram[PAL_TEXT * 16 + e] = w
    gmap = {i: [] for i in range(256)}
    smap = {i: [] for i in range(256)}
    for c in range(1, 16):
        if c not in P2_FONT_ENTRIES:
            smap[c].append([PAL_TEXT, c])                 # the text colours: block 0
    for blk in range(1, 16):
        for c in range(1, 16):
            smap[blk * 16 + c].append([PAL_SPR_BASE + blk, c])
            if blk in P2_GAME_BLOCKS:              # (Task 9b: the game's own bit 13 in the plain colours)
                smap[blk * 16 + c].append([PAL_P2_BASE + blk, c])
    for k, entries in enumerate(pals):
        for e, i in enumerate(entries):
            if i is not None:
                gmap[i].append([PAL_BG_BASE + k, e])
    # the name entry's solid page (Task 8 fix round 1): graphic colour 1 feeds its own palette's entry 1
    pal_solid = PAL_BG_BASE + len(pals)
    if pal_solid >= PAL_BACKDROP or gmap[BG_SOLID_COLOUR]:
        raise SystemExit("error: no palette for the solid page, or graphic colour %d already feeds an "
                         "entry" % BG_SOLID_COLOUR)
    gmap[BG_SOLID_COLOUR].append([pal_solid, 1])
    xmap, xlist, xmax = colour_lists(gmap, smap)
    xtotal = sum(len(v) for v in gmap.values())
    chi, clo = neo_colour_tables()

    blank_map = [TILE_BLANK, PAL_BG_BASE << 8] * (BG_COLS * BG_ROWS)
    data = {"BG_CELLS": cells, "BG_OVL": ovl, "PAL_XMAP": xmap, "PAL_XLIST": xlist, "NEO_CHI": chi,
            "NEO_CLO": clo, "STRIP_MAP": strip_map, "BG0_TILEMAP": blank_map}
    equates = {
        "TILE_BLANK": (TILE_BLANK, "C-ROM tile 0: blank (transparent)"),
        "SPR_TILE_BASE": (SPR_TILE_BASE, "C-ROM tile of XSP pattern 0 (tile = SPR_TILE_BASE + pt)"),
        "SPR_TILE_COUNT": (len(pats), "XSP patterns 0-1,816"),
        "BG_TILE_BASE": (BG_TILE_BASE, "the background quarters' tiles (both banks, flips folded)"),
        "BG_TILE_COUNT": (len(tiles), ""),
        "FONT_SPR_BASE": (FONT_SPR_BASE, "the font as sprite tiles: character ch at FONT_SPR_BASE + ch,"),
        "FONT_SPR_COUNT": (FONT_SPR_COUNT, "its glyph top-left, the rest transparent (palette PAL_TEXT)"),
        "BG_SOLID_TILE": (BG_SOLID_TILE, "the solid page's tile: every pixel entry 1 (Iocs_FILL)"),
        "BG_SOLID_COLOUR": (BG_SOLID_COLOUR, "... the graphic colour it shows, through PAL_SOLID entry 1"),
        "FREE_TILE_BASE": (FREE_TILE_BASE, "free C-ROM tiles ..."),
        "FREE_TILE_END": (FREE_TILE_END, "... to here, inclusive (1 MB chips)"),
        "BG_CELLS_COUNT": (CELLS, "BG_CELLS: cell = bank * 256 + N, 4 quarters (TL, BL, TR, BR) x"),
        "BG_OVL_FLAG": (BG_OVL_FLAG, "(tile.w, attribute.w); this attribute bit: a BG_OVL tile over it"),
        "BG_OVL_COUNT": (len(ovl) // 3, "BG_OVL: (cell * 4 + quarter.w, tile.w, attribute.w), by key"),
        "BG_OVL_PER_CELL": (max(collections.Counter(ovl[3 * i] >> 2 for i in range(len(ovl) // 3)).values(),
                                default=0), "the most BG_OVL quarters one cell has (sprites.asm's cost)"),
        "GFX_ROM": (GFX_ROM, "GFX_DATA's home in P-ROM (up to GAME_ROM)"),
        "BG_COLS": (BG_COLS, "Bg_Init's blank maps (until Task 8): BG_COLS sprites of BG_ROWS"),
        "BG_ROWS": (BG_ROWS, "tiles, each (tile word, attribute word)"),
        "FONT_FIX_BASE": (FONT_FIX_BASE, "fix tile of text character 0 (tile = base + code, ASCII order)"),
        "FONT_FIX_COUNT": (FONT_FIX_COUNT, "characters 0-127; 16x16 glyph g = chars 4g..4g+3 (TL BL TR BR)"),
        "STRIP_TILE_BASE": (STRIP_TILE_BASE, "the side strips' fix tiles, palettes 10/11 entries 2-15"),
        "STRIP_TILE_COUNT": (n_strip, "this many ($FF-$17F below them blank; $FF the BIOS border tile)"),
        "STRIP_COLS": (STRIP_COLS, "STRIP_MAP: fix columns 0 .. STRIP_COLS - 1, then 40 - STRIP_COLS .. 39,"),
        "STRIP_ROW": (STRIP_ROW, "each its rows STRIP_ROW .. STRIP_ROW + STRIP_ROWS - 1 (the 224"),
        "STRIP_ROWS": (STRIP_ROWS, "lines), one fix word each"),
        "FIX_FREE_BASE": (fix_free, "free fix tiles ..."),
        "FIX_FREE_END": (FIX_FREE_END, "... to here, inclusive"),
        "PAL_TEXT": (PAL_TEXT, "fix palette of the text plane (X68000 text colours)"),
        "PAL_SPR_BASE": (PAL_SPR_BASE, "sprite palette = PAL_SPR_BASE + X68000 colour block (1-15)"),
        "PAL_P2_BASE": (PAL_P2_BASE, "player 2's sprite palettes: + block (attribute bit 13)"),
        **{"P2_MAP_%d" % b: (P2_REMAP.get(b, b), "player 2's block for block %d (coop.asm Coop_P2Map)" % b)
           for b in range(16)},
        "PAL_BG_BASE": (PAL_BG_BASE, "the background's merged palettes ..."),
        "PAL_BG_COUNT": (len(pals), "... this many"),
        "PAL_SOLID": (pal_solid, "the solid page's palette (entry 1: graphic colour BG_SOLID_COLOUR)"),
        "PAL_BACKDROP": (PAL_BACKDROP, "entry 15 = the backdrop colour"),
        "PAL_XTOTAL": (xtotal, "Neo entries the graphic colours feed (a full graphic upload)"),
        "PAL_XMAX": (xmax, "the most Neo entries one X68000 colour feeds (PAL_XMAP)"),
        "PAL_XFEED_G1": (len(gmap.get(1, [])), "Neo entries graphic colour 1 feeds (gpalet's: the "
                         "solid page's one)"),
        "PAL_XFEED_T0": (len(smap.get(0, [])), "Neo entries text colour 0 feeds (none: the flash's "
                         "back reaches the backdrop from the shadow, palette.asm Pal_Flash)"),
        "P2_FONT_BASE": (P2_FONT_BASE, "player 2's HUD font: fix tile P2_FONT_BASE + code, palette 0"),
        "P2_FONT_COUNT": (P2_FONT_COUNT, "codes 0 .. this - 1 (entries 1 and 5: P2's colours)"),
    }
    pmap = {
        "graphic": {str(i): v for i, v in gmap.items() if v},
        "sprite": {str(i): v for i, v in smap.items() if v},
        "neo": {"text": PAL_TEXT, "sprite_base": PAL_SPR_BASE, "bg_base": PAL_BG_BASE,
                "bg_count": len(pals), "p2_base": PAL_P2_BASE},
    }
    stats = {"patterns": len(pats), "quarters": len(bg["original"]), "merged": len(bg["merged"]),
             "overlay": len(bg["overlay"]), "ovl": len(ovl) // 3,
             "listed": len(exceptions), "bg_tiles": len(tiles), "palettes": len(pals), "xtotal": xtotal,
             "xmax": xmax, "strip_tiles": n_strip,
             "colours": sorted(collections.Counter(sum(1 for e in p[1:] if e is not None) for p in pals).items())}
    return {"c1": bytes(c1), "c2": bytes(c2), "s1": bytes(s1), "equates": equates, "data": data,
            "palettes": struct.pack(">%dH" % len(ram), *ram), "palette_map": pmap, "stats": stats,
            "bg": bg, "exceptions": exc}


# --- the gate: the split quarters' figures ---------------------------------------------------------

def gate_report(src, bg, ref=None):
    """The quarters of 16 or more colours (the gate of Plan 3 Task 5; the near merges chosen in
    Task 5b) -> text lines: per bank, the cells and maps that hold them, the most in one map row,
    in one 16-line band, in 256 lines and in a page's 512-line ring, by region (play: bank 0 on
    maps 1-7; the ending: bank 1 on map 0 rows 112-127, the right half the reference dumps show
    (s1_1000, s1_196664), and map 0 whole as an upper bound); the exact merges; the near merges and the pixels they list; with
    `ref` (build/ref) the stage -> map table read from the keys' graphic VRAM. Every figure
    docs/notes/v110-graphics.md uses."""
    quarters, uses, merged = bg["original"], bg["uses"], bg["merged"]
    split = {i for i, g in enumerate(quarters) if len(colours(g)) >= 16}
    out = []
    banks = collections.defaultdict(set)
    cells = collections.defaultdict(set)            # (bank, N) -> its quarters of 16+ colours
    for (c, q), (i, h, v) in uses.items():
        if i in split:
            banks[c >> 8].add(i)
            cells[(c >> 8, c & 255)].add(q)
    hist = collections.Counter(len(colours(quarters[i])) for i in split)
    out.append("distinct quarters (both banks, flips folded): %d; of 16 or more colours: %d (bank 0 "
               "play: %d, bank 1 ending: %d) on %d cell quarters; colours: %s" % (
                   len(quarters), len(split), len(banks[0]), len(banks[1]),
                   sum(len(v) for v in cells.values()),
                   ", ".join("%d: %d" % kv for kv in sorted(hist.items()))))
    for b in (0, 1):
        out.append("bank %d cells holding one (%d): %s" % (b, sum(1 for k in cells if k[0] == b),
                   " ".join("%d%s" % (n, "".join("TBtb"[q] for q in sorted(qs)))
                            for (bb, n), qs in sorted(cells.items()) if bb == b)))
    out.append("  (quarters: T top-left, B bottom-left, t top-right, b bottom-right)")

    def rowq(page, b, r, which):
        m = src["maps"][page]
        return [(c * 2 + (q >> 1), q & 1) for c, n in enumerate(m[r * 8:r * 8 + 8])
                for q in cells.get((b, n), ()) if which(b, n, q)]

    def figures(page, b, rows, which):
        per = [rowq(page, b, r, which) for r in rows]
        n = len(rows)
        win = lambda k: [per[(s + j) % n] for s in range(n) for j in range(k)]
        band = max([sum(1 for _, hh in x if hh == half) for x in per for half in (0, 1)] + [0])
        w8 = max(sum(len(per[(s + j) % n]) for j in range(min(8, n))) for s in range(n))
        ring = [[x for j in range(min(16, n)) for x in per[(s + j) % n]] for s in range(n)]
        return (max(len(x) for x in per), band, len({c for x in per for c, _ in x}), w8,
                max(len(x) for x in ring), max(len({c for c, _ in x}) for x in ring))
    pf = list(src["pal_files"].values())

    def exact_groups(i):
        g = []
        for a in sorted(colours(quarters[i])):
            for grp in g:
                if a not in PULSE and grp[0] not in PULSE and all(p[a] == p[grp[0]] for p in pf):
                    grp.append(a)
                    break
            else:
                g.append([a])
        return g
    fixed = {i for i in split if len(exact_groups(i)) <= 15}
    index_of = {}
    for (c, q), (i, h, v) in uses.items():
        index_of[(c >> 8, c & 255, q)] = i
    regions = [("page 0, play (bank 0, maps 1-7)", 0, 0, range(128, 1024)),
               ("page 1, play (bank 0, maps 1-7)", 1, 0, range(128, 1024)),
               ("page 0, ending (bank 1, map 0 rows 112-127: the right half at the keys)", 0, 1, range(112, 128)),
               ("page 1, ending (bank 1, map 0 rows 112-127: the right half at the keys)", 1, 1, range(112, 128)),
               ("page 0, bank 1 on all of map 0 (upper bound)", 0, 1, range(0, 128)),
               ("page 1, bank 1 on all of map 0 (upper bound)", 1, 1, range(0, 128))]
    out.append("regions: most in one map row (8 cells) | in one 16-line band | quarter columns | in 256 "
               "lines (8 map rows) | in a 512-line ring (16 map rows): quarters, columns")
    for label, page, b, rows in regions:
        for tag, which in (("all", lambda b, n, q: True),
                           ("after exact merges", lambda b, n, q: index_of[(b, n, q)] not in fixed)):
            f = figures(page, b, list(rows), which)
            out.append("  %s, %s: %d | %d | %d | %d | %d, %d" % ((label, tag) + f))
    out.append("maps (page p = map.bg<p>, 8 maps of 128 rows x 8 cells; every bank, drawn there or not):")
    for page in (0, 1):
        m = src["maps"][page]
        for k in range(8):
            for b in (0, 1):
                rows = [m[(k * 128 + r) * 8:(k * 128 + r) * 8 + 8] for r in range(128)]
                used = sorted({n for r in rows for n in r if (b, n) in cells})
                if not used:
                    continue
                f = figures(page, b, list(range(k * 128, k * 128 + 128)), lambda b, n, q: True)
                out.append("  page %d map %d bank %d: cells %s; %d | %d | %d | %d" % (
                    page, k, b, ",".join(map(str, used)), f[0], f[1], f[2], f[3]))
    out.append("exact merges (equal words in all %d .pal files, the pulse's 4 left out): %d of %d fit "
               "one tile (bank 0: %d, bank 1: %d); %d left" % (
                   len(pf), len(fixed), len(split), len(banks[0] & fixed), len(banks[1] & fixed),
                   len(split) - len(fixed)))
    # the near merges (data/bg_merges.json) and the pixels they list
    first = bg["first"]
    near = [i for i in sorted(merged) if any(d for _, _, d in merged[i])]
    listed = collections.Counter()
    for (c, q), (i, h, v) in uses.items():
        if i in merged:
            m = {a: d for a, _, d in merged[i]}
            listed[c >> 8] += sum(1 for r in quarters[i] for x in r if m.get(x))
    worst = max([d for i in merged for _, _, d in merged[i]] + [0])
    out.append("near merges (data/bg_merges.json): %d quarters merged, %d of them with colours that "
               "differ at some reference palette of their bank (the largest difference %d of 255); "
               "%d pixels listed (bank 0: %d, bank 1: %d), each cell use counted" % (
                   len(merged), len(near), worst, sum(listed.values()), listed[0], listed[1]))
    for i in sorted(merged, key=lambda i: first[i]):
        c, q = first[i]
        drawn = sorted(quarter_key(cq) for cq, (j, _, _) in uses.items() if j == i)
        out.append("  %s (%d colours; drawn at %s): %s" % (
            quarter_key(first[i]), len(colours(quarters[i])), " ".join(drawn),
            ", ".join("$%02X->$%02X%s" % (a, b, " (%d)" % d if d else "") for a, b, d in merged[i])))
    out.append("an overlay would have cost (not built: the user chose the near merges): 16 more "
               "sprites on every line a page shows one, %d + 32 = %d of the %d a line" % (
                   BG_LINE_SPRITES, BG_LINE_SPRITES + 32, LINE_SPRITES))
    if ref and os.path.isdir(os.path.join(ref, "muteki")):
        out += stage_maps(src, os.path.join(ref, "muteki"))
    return out


def stage_maps(src, ref_dir):
    """The maps each stage's keys show (the pages' left half, bank 0): each key's graphic VRAM, its
    32 x 32 cells looked up among bank 0's, against every map's every start row; the best match."""
    lut = {}
    for n in range(255, -1, -1):
        g = x68k_gfx.cell_grid(src["chips"][0], src["cells"][0][n])
        lut[bytes(v for r in g for v in r)] = n
    seen = collections.defaultdict(list)
    for path in sorted(glob.glob(os.path.join(ref_dir, "s*_gvram.bin"))):
        key = os.path.basename(path)[:-len("_gvram.bin")]
        with open(os.path.join(ref_dir, key + ".json")) as f:
            st = json.load(f)
        if st.get("xscroll", 0) or not st.get("stage"):
            continue
        with open(path, "rb") as f:
            pages = x68k_gfx.gvram_pages(f.read())
        best = []
        for p, page in enumerate(pages):
            rows = [[lut.get(bytes(page[(r * 32 + yy) * 512 + c * 32 + xx] for yy in range(32) for xx in range(32)))
                     for c in range(8)] for r in range(16)]
            m = src["maps"][p]
            top = None
            for k in range(8):
                for s0 in range(128):
                    sc = sum(1 for r in range(16) for c in range(8)
                             if rows[r][c] is not None and rows[r][c] == m[(k * 128 + (s0 + r) % 128) * 8 + c])
                    if top is None or sc > top[0]:
                        top = (sc, k)
            best.append(top[1])
        seen[st["stage"]].append((ordinal(key), tuple(best)))
    out = ["stage -> maps (page 0/page 1, in order of the keys; loop 2 = stage + 16), from the "
           "reference keys' graphic VRAM:"]
    for stage in sorted(seen):
        order = []
        for _, b in sorted(seen[stage]):
            if b not in order:
                order.append(b)
        out.append("  stage %d: %s" % (stage, ", ".join("%d/%d" % b for b in order)))
    return out


def ordinal(key):
    return int(re.sub(r"\D", "", key.split("_")[-1]) or 0)


def overlay_report(bg, census_path):
    """The figures Plan 3 Task 8 needs for the quarters drawn in two tiles (BG_OVL): which, where,
    and, from the palette census (census.json's per-quarter first and last steps; overlay.json:
    tools/palcensus.py --overlay-of, the peaks of those quarters alone), the most on screen at once
    and on one screen line."""
    first, uses = bg["first"], bg["uses"]
    ovl = sorted(bg["overlay"], key=lambda i: first[i])
    if not ovl:
        return ["overlay (BG_OVL): none"]
    cq = {i: sorted(quarter_key(k) for k, (j, _, _) in uses.items() if j == i) for i in ovl}
    out = ["overlay (BG_OVL, two tiles, pixel-exact: the user's (b)): %d quarters on %d cell quarters: %s" % (
        len(ovl), sum(len(v) for v in cq.values()), "; ".join(
            "%s (%d colours%s)" % (quarter_key(first[i]), len(colours(bg["original"][i])),
                                   ", also " + " ".join(cq[i][1:]) if len(cq[i]) > 1 else "") for i in ovl))]
    cen = None
    if census_path and os.path.exists(census_path):
        with open(census_path) as f:
            cen = json.load(f)
        for i in ovl:
            for k in cq[i]:
                d = cen["quarters"].get(k, {})
                out.append("  %s on screen %d frames, steps %s to %s" % (
                    k, d.get("frames", 0), d.get("first_step"), d.get("last_step")))
    peak = os.path.join(os.path.dirname(census_path or "."), "overlay.json")
    if os.path.exists(peak):
        with open(peak) as f:
            pk = json.load(f)
        want = sorted(k for v in cq.values() for k in v)
        if pk.get("only") != want:
            out.append("  (build/palcensus/overlay.json counts another set: make pal-census)")
        else:
            for b, v in sorted(pk["peak"].items()):
                if v["at_once"]:
                    out.append("  the most on screen at once: %d cell quarters; on one screen line: %d (bank %s; "
                               "last raised at %s)" % (v["at_once"], v["on_a_line"], b, v["last_raised"]))
    else:
        out.append("  (no build/palcensus/overlay.json: make pal-census for the peaks)")
    return out


HEADER = """generated by tools/mkgfx.py from v1.10's art (build/preinit, XSP_DAT), the near merges
(data/bg_merges.json) and the side strips' generated art (art/strips/strip.png) - do not edit
Chorensha v1.10's graphics on the Neo Geo: C-ROM/S-ROM layout, palette numbers, the background's
cells, the colour tables (tools/mkgfx.py's docstring).
C-ROM (c1/c2.bin): 0 blank | SPR_TILE_BASE.. XSP patterns | BG_TILE_BASE.. background quarters |
  FONT_SPR_BASE.. the font as sprite tiles | BG_SOLID_TILE (the name entry's solid page) |
  FREE_TILE_BASE..FREE_TILE_END free.
S-ROM (s1.bin): FONT_FIX_BASE.. the text font (code = tile) | P2_FONT_BASE.. player 2's HUD font
  (codes 0-$7E) | $FF-$17F blank | STRIP_TILE_BASE.. the side strips' tiles (art/strips/strip.png,
  tools/mkstrips.py) | FIX_FREE_BASE.. free.
Palettes (palettes.bin: black but the strips and the backdrop): 0 text (fix) | 10, 11 entries 2-15
  the strips (fix) | PAL_SPR_BASE + block the sprite blocks 1-15 | PAL_P2_BASE + 2, 5, 9 player 2's
  | PAL_BG_BASE.. the background's | 255/15 backdrop.
GFX_DATA (boot.asm; at GFX_ROM, up to the game's GAME_ROM): BG_CELLS, BG_OVL (the overlay tiles of
  the quarters drawn in two: BG_OVL_FLAG on their base), PAL_XMAP / PAL_XLIST (X68000
  colour -> the palette RAM offsets it feeds), NEO_CHI / NEO_CLO (the colour conversion by bytes),
  STRIP_MAP (the strips' fix words, Text_Init), BG0_TILEMAP = BG1_TILEMAP (Bg_Init's blank maps
  until Plan 3 Task 8)."""


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--orig", default="build/orig")
    ap.add_argument("--preinit", default="build/preinit")
    ap.add_argument("--out", default="build/gfx")
    ap.add_argument("--strip", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                                                    "art", "strips", "strip.png"),
                    help="the side strips' art (32x224 mode P: tools/mkstrips.py reduce)")
    ap.add_argument("--merges", default=MERGES_FILE, help="the near merges (data/bg_merges.json)")
    ap.add_argument("--remerge", action="store_true",
                    help="write --merges again from the palette census (--census)")
    ap.add_argument("--census", default="build/palcensus/census.json",
                    help="tools/palcensus.py's census (make pal-census): --remerge's basis")
    ap.add_argument("--gate", action="store_true", help="print the gate's figures (gate.txt)")
    ap.add_argument("--ref", default=None, help="the reference dumps (build/ref): the gate's stage -> map table")
    a = ap.parse_args(argv)
    src = load_sources(a.orig, a.preinit)
    if a.remerge:
        if not os.path.exists(a.census):
            ap.error("--remerge needs the palette census %s (make pal-census)" % a.census)
        with open(a.census) as f:
            res = compute_merges(src, json.load(f))            # first: a failure leaves the file
        with open(a.merges, "w") as f:
            json.dump({"about": "the near merges of the background's quarters of 16 or more colours "
                                "(tools/mkgfx.py compute_merges, v1.10 Plan 3 Task 5b, fix round 1): "
                                "merges: \"bank:N:quarter\" of a quarter's first use -> [graphic colour, the "
                                "colour shown for it, their largest channel difference of 255 at its basis: "
                                "bank 0's quarters every palette the census saw with a bank 0 cell on screen, "
                                "bank 1's the palettes shown while that quarter was on screen]; overlay: "
                                "bank 1's quarters still over 8 of 255 there, drawn as two tiles (BG_OVL)",
                       "merges": res["merges"], "overlay": res["overlay"]}, f, indent=1)
            f.write("\n")
    with open(a.merges) as f:
        doc = json.load(f)
    merges, overlay = doc["merges"], doc.get("overlay", [])
    r = convert(src, a.strip, merges, overlay)
    os.makedirs(a.out, exist_ok=True)
    for name in ("c1", "c2", "s1"):
        with open(os.path.join(a.out, name + ".bin"), "wb") as f:
            f.write(r[name])
    with open(os.path.join(a.out, "palettes.bin"), "wb") as f:
        f.write(r["palettes"])
    with open(os.path.join(a.out, "palette_map.json"), "w") as f:
        json.dump(r["palette_map"], f, indent=1)
    with open(os.path.join(a.out, "bg_exceptions.json"), "w") as f:
        json.dump(r["exceptions"], f)
    gate = gate_report(src, r["bg"], a.ref)
    gate += overlay_report(r["bg"], a.census)
    with open(os.path.join(a.out, "gate.txt"), "w") as f:
        f.write("\n".join(gate) + "\n")
    write_inc(os.path.join(a.out, "gfx.inc"), r["equates"], r["data"], HEADER, macro="GFX_DATA",
              extra=["BG1_TILEMAP      EQU BG0_TILEMAP"], org="GFX_ROM", limit="GAME_ROM")   # last
    s = r["stats"]
    print("gfx: %d patterns, %d background quarters (%d merged to 15 colours: %d pixels listed; %d in two "
          "tiles: %d BG_OVL entries), %d background tiles, %d palettes (colours: %s), PAL_XTOTAL %d, PAL_XMAX "
          "%d, %d font tiles, %d strip tiles -> %s" % (s["patterns"], s["quarters"], s["merged"], s["listed"],
                                 s["overlay"], s["ovl"], s["bg_tiles"],
                                 s["palettes"], ", ".join("%d: %d" % kv for kv in s["colours"]),
                                 s["xtotal"], s["xmax"], FONT_FIX_COUNT, s["strip_tiles"], a.out))
    if a.gate:
        print("\n".join(gate))
    return 0


if __name__ == "__main__":
    sys.exit(main())
