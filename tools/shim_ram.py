#!/usr/bin/env python3
"""The shim's share of the Neo Geo's work RAM, measured from src/shim/shim.inc's map (the v1.10
port's Plan 1 Task 2; Task 9's memory gate consumes it).

The work RAM below the BIOS's area ($100000-$10F2FF, 62,208 bytes) holds, in address order: the
game's window (GAME_RAM_LO .. GAME_RAM_HI: its RAM objects; tools/layout.py's RAM_LIMIT), the
shim (the extension SHIM_EXT_LO .. SHIM_EXT_HI: the sprite pipeline; then the port reserve
SHIM_RES_LO .. the stack: the shim's state, the I/O shadow, the boot stack, the preserved block)
and the stack (STACK_TOP - STACK_SIZE .. STACK_TOP).

measure(shim_inc_path) -> {
    "shim_bytes":  every byte the shim owns: extension + reserve, free ranges included,
    "stack_bytes": STACK_SIZE,
    "game_ram_lo", "game_ram_hi": the game's RAM window,
    "stack_lo", "stack_top", "free_bytes",
    "blocks": [(name, start, size)], every block of the map and every free range (RES_FREE<n>),
              in address order}
Each block's start and end are read from its own equates (BLOCKS below), so a block that grows
into the next, or a gap left between two, shows as blocks that no longer tile the shim's range
(tests/tools/test_shim_ram.py). The equates are read as tests/tools/test_shim_map.py reads them
(tools/shim_equates.py), from shim.inc alone: it defines the whole map.

CLI: tools/shim_ram.py [shim.inc] prints the figures, then the blocks.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import shim_equates  # noqa: E402

# (name, start, end): equate expressions of shim.inc, in address order
BLOCKS = [
    # the shim extension: the sprite pipeline (docs/notes/shim-slim.md, Task 1)
    ("two published buffers (PB_COUNT x PB_SIZE)", "SHIM_PUB", "SHIM_PUB+PB_COUNT*PB_SIZE"),
    ("the open list", "SHIM_SPR_WORK", "SHIM_SPR_WORK+SPR_LIST_BYTES"),
    ("the chains' table (SHIM_SPR_HEADS)", "SHIM_SPR_HEADS", "SHIM_SPR_HEADS+4*64"),
    ("the rooms (SHIM_SPR_ROOM, SHIM_SPR_ROOM0)", "SHIM_SPR_ROOM", "SHIM_SPR_ROOM+4*SPR_BANDS"),
    ("the cut's bitmaps (SHIM_SPR_GWORK)", "SHIM_SPR_GWORK", "SHIM_SPR_GWORK+2*SPR_PREV_BYTES"),
    ("the drop records and their stamps", "SHIM_SPR_PREV", "SHIM_SPR_PREVSEQ+4*16"),
    ("MODE 3's candidate bands (SHIM_SPR_CIDX)", "SHIM_SPR_CIDX", "SHIM_SPR_CIDX+SPR_CAND_MAX"),
    ("the ring's buffer table (SHIM_XSP_BUF)", "SHIM_XSP_BUF", "SHIM_XSP_BUF+4*3"),
    # the port reserve: cleared at every resume from SHIM_STATE_LO to SHIM_HIGH_HI
    ("the fault record, heartbeat, magic, restarts (kept)", "SHIM_FAULT", "SHIM_RESTARTS+2"),
    ("the virtual supervisor flag, the call counters", "SHIM_SUPER", "SHIM_JOY_COUNT+4"),
    ("XSP's state", "SHIM_XSP_ON", "SHIM_XSP_PARAM+4*3"),
    ("DOS file handles", "SHIM_FILES", "SHIM_FILES_END"),
    ("the view, the sprite drawing's state", "SHIM_VIEW", "SHIM_SPR_AVAIL+2"),
    ("the sound ring's head, tail and count", "SHIM_SND_HEAD", "SHIM_SND_COUNT+4"),
    ("the sound ring", "SHIM_SND", "SHIM_SND_END"),
    ("the background's cell ring head and tail, view and pages", "SHIM_BG_HEAD", "SHIM_BG_END"),
    ("SHIM_PROF", "SHIM_PROF", "SHIM_PROF_END"),
    ("SHIM_SPR_PTR", "SHIM_SPR_PTR", "SHIM_SPR_PTR+4"),
    ("the sound drain's state", "SHIM_SND_DONE", "SHIM_SND_STATE_END"),
    ("the co-op's score split (SHIM_COOP_HITBY, SHIM_COOP_1E, SHIM_COOP_P1DMG)", "SHIM_COOP_HITBY",
     "SHIM_COOP_P1DMG+4"),
    ("player 2's colours' walk (SHIM_COOP_SPR, SHIM_COOP_SPRL)", "SHIM_COOP_SPR", "SHIM_COOP_SPRL+2"),
    ("the stage clear's tally's players (SHIM_COOP_TKEY, SHIM_COOP_TALLY)", "SHIM_COOP_TKEY",
     "SHIM_COOP_TALLY+2"),
    ("the text's wait with FULL VIEW on (SHIM_TEXT_WAIT)", "SHIM_TEXT_WAIT", "SHIM_TEXT_WAIT+2"),
    ("_ADPCMSNS's busy model", "SHIM_SE_BUSY", "SHIM_SE_END"),
    ("the BIOS layer's state", "SHIM_BIOS_MODE", "SHIM_BIOS_END"),
    ("the title hook's state", "SHIM_TITLE_STATE", "SHIM_TITLE_END"),
    ("the KAKUSI code's window", "SHIM_TITLE_KWAIT", "SHIM_KWAIT_END"),
    ("XSP's frame count (SHIM_XSP_OUTS)", "SHIM_XSP_OUTS", "SHIM_XSP_OUTS+4"),
    ("the palette upload's spread (SHIM_PAL_PEND, SHIM_PAL_POS)", "SHIM_PAL_PEND", "SHIM_PAL_POS+2"),
    ("the background's cell ring, overlay sprites and counts, _APAGE; gpalet's colour; the flash's "
     "word and map; the text's columns' mask", "SHIM_BG_RING", "SHIM_TEXT_COLS+4"),
    ("the test builds' words", "SHIM_TEST_UNTIL", "SHIM_TEST_END"),
    ("the text model", "SHIM_TEXT", "SHIM_TEXT_END"),
    ("the text clear's mark", "SHIM_TEXT_WIPED", "SHIM_TEXT_WIPED_END"),
    ("the co-op's state", "SHIM_COOP", "SHIM_COOP_END"),
    ("player 2's bomb bits, the prompt's credits, P2's START", "SHIM_BOMB_BITS2",
     "SHIM_COOP_P2KEY+1"),
    # not cleared by the resume's state clears: the I/O shadow (its own clear and image), the
    # boot stack, the preserved block
    ("the I/O shadow (IO_SHADOW)", "SHIM_IOSH", "SHIM_IOSH+IOSH_SIZE"),
    ("the boot stack", "SHIM_BOOT_LO", "SHIM_BOOT_SP"),
    ("the preserved block (kept)", "SHIM_KEEP", "SHIM_KEEP+KEEP_SIZE"),
]


def free_ranges(eq):
    out, n = [], 0
    while "RES_FREE%d" % n in eq:
        out.append((eq["RES_FREE%d" % n], eq["RES_FREE%d_END" % n]))
        n += 1
    return out


def measure(shim_inc_path=shim_equates.SHIM_INC):
    eq = shim_equates.read(shim_inc_path)

    def value(expr):
        v = shim_equates.evaluate(expr, eq)
        if v is None:
            raise ValueError("%s: cannot evaluate %r" % (shim_inc_path, expr))
        return v
    blocks = []
    for name, lo, hi in BLOCKS:
        a, b = value(lo), value(hi)
        blocks.append((name, a, b - a))
    free = free_ranges(eq)
    blocks += [("free (RES_FREE%d)" % n, lo, hi - lo) for n, (lo, hi) in enumerate(free)]
    blocks.sort(key=lambda b: b[1])
    stack_top, stack_bytes = eq["STACK_TOP"], eq["STACK_SIZE"]
    lo = eq["SHIM_EXT_LO"]
    return {
        "shim_bytes": stack_top - stack_bytes - lo,
        "stack_bytes": stack_bytes,
        "game_ram_lo": eq["GAME_RAM_LO"],
        "game_ram_hi": eq["GAME_RAM_HI"],
        "stack_lo": stack_top - stack_bytes,
        "stack_top": stack_top,
        "free_bytes": sum(hi - lo for lo, hi in free),
        "blocks": blocks,
    }


def main(argv):
    m = measure(argv[1] if len(argv) > 1 else shim_equates.SHIM_INC)
    print("game_ram $%X-$%X (%d bytes)" % (m["game_ram_lo"], m["game_ram_hi"] - 1,
                                           m["game_ram_hi"] - m["game_ram_lo"]))
    print("shim_bytes %d" % m["shim_bytes"])
    print("free_bytes %d" % m["free_bytes"])
    print("stack_bytes %d" % m["stack_bytes"])
    print("stack $%X-$%X" % (m["stack_lo"], m["stack_top"] - 1))
    for name, start, size in m["blocks"]:
        print("  $%06X-$%06X %6d  %s" % (start, start + size - 1, size, name))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
