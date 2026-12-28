"""Linker: v1.10's code and start-up snapshot placed in P-ROM and RAM for the Neo Geo.

  .venv/bin/python -I tools/link.py --orig build/orig --preinit build/preinit \\
      --layout build/link/layout.json --out build/link [--groups a,b]          (make link)
  .venv/bin/python -I tools/link.py --digests --orig build/orig     (TABLE_SHA1, after a table edit)

Hook groups (GROUPS: title, demo, coop, presentation, autofire, kakushi, sound): the v0.10 port's
hook tables (TITLE_CODE with CONFIG_ROWS, TITLE_HOOKS, GAME_HOOKS, GAME_CODE, SHIM_ENTRIES,
SHIM_VARS, SOUND), each later plan's starting point, re-pointed to v1.10's sites group by group;
GROUP_OF gives every entry its group. Only the entries of the groups --groups names are linked
(none by default: v1.10 Plan 2); the rest of the link is "core". A group in V010_GROUPS (its
tables' sites still v0.10's) is refused outright; each later plan removed its group from it once
its sites were v1.10's (presentation, v1.10 Plan 3 Task 10; sound, Plan 4 Task 6; title, autofire
and kakushi, Plan 5 Tasks 2-4; demo, Plan 5 Task 6; coop, the v1.10 co-op plan's Task 2): none is
left. The code tables are also
digest-checked: a table none of whose entries is linked is not checked, one with any entry linked
is checked whole (TABLE_SHA1 is over all its sites); SHIM_ENTRIES (each entry's 6 bytes, or the
bytes its third field gives) and SHIM_VARS (each variable's witness instruction, which must hold a
relocation to the variable's offset) are digest-checked the same way since v1.10 Plan 3 Task 1, and emptied of v0.10's entries
(the presentation plan fills them with v1.10's); SOUND (v1.10 Plan 4 Task 6) the same way as
SHIM_VARS: each table's witness instruction must hold a relocation to it, the digest is over both.
patches.json gives each patch its group and lists the groups; game.inc defines GRP_<name> (the
shim's one assembler symbol per group) for the groups on only.

The group sound (v1.10 Plan 4; on in the cart as it ships, make link GROUPS=presentation,sound;
docs/notes/v110-sound.md) patches none of the game's code: the game's MCDRV calls are caught at
the trap #4 vector and its IOCS ADPCM calls at trap #15's, both the shim's, which records each in
its ring for the VBlank's drain to the Z80. What the group links: SOUND's two witnesses (se_play's
`lea` of the cue table, bgm_play's of the tune table: data checks, their digest TABLE_SHA1
["sound"]) and game.inc's SND_CUE_TABLE, SND_TUNE_PTR_<t> and SND_TUNE_PTRS (sound_equates: the 13
tunes in v110.TUNES' order); and one shim entry, BlankWait, a whole-routine jmp over the blank wait
$2FF62 (SHIM_ENTRIES: its 30 bytes digested), which gives _ADPCMSNS's busy model one game step for
each blank it waits (the menus, the stage start, the game over, the pause; in play the step's tick
is at xsp's queue wait, the shim's own). Like every hook, code edit and shim entry, it may not lie
on a fixed screen's xsp_out site or a relist clear (fixed_views()); none of the group's does.

The cabinet's four groups (v1.10 Plan 5; on in the cart as it ships, make link
GROUPS=presentation,sound,title,autofire,kakushi,demo; docs/notes/v110-cabinet.md, its map): title
(TITLE_CODE's title-menu edits, TITLE_HOOKS' Title_Hook sites, the settings' SHIM_VARS: the coin-op
title and its credits, the BIOS hand-over's title side, CREDITS, the title less its exit), autofire
(TITLE_CODE's CONFIGURE edits with CONFIG_ROWS, TITLE_HOOKS' Config_Hook sites: CONFIGURE's ten
lines, AUTO FIRE in SCREEN's place, the burst every 12 steps), kakushi (TITLE_CODE's gate and menu
edits, Title_Hook's two sites there: the v0.10 port's code on CONFIGURE, v1.10's own gate closed,
SAVE DEMO.REP gone) and demo (five SHIM_VARS: the BIOS's demo played by the game from DEMO.REP,
its reads ended at the recording's bound). Each left V010_GROUPS in its task (2, 3, 4, 6) with
v1.10's sites and digests. None lies on fixed_views()'s sites.

The group coop (the v1.10 co-op plan; on in the cart as it ships since its Task 2, make link
GROUPS=...,demo,coop; docs/notes/v110-coop.md): GAME_HOOKS' sites (v110.COOP["sites"]: the
play loop's ship call, the fire routine's bomb-timer read, the ship's box, the hit routine's shots
test, the game over's score_add read, the item spawner's extends read; since then the ending's
start and the name entry's two calls), GAME_CODE's bra.s over the play loop's other calls, and its
SHIM_VARS (Task 2's three -- the bomb timer, score_add, the stage counter Coop_Pass clears -- and
the later tasks' context runs, shots, list, score and stage words: 22 now); src/shim/coop.asm.

Inputs: sz2.bin/sz2.json (text, relocations), inventory.json (I/O operands, XSP entries), the
start-up snapshot (build/preinit: memory.bin, below_base.bin, snapshot.json; bgtext.bin if there:
v1.10 has none) and the object layout (build/link/layout.json, tools/layout.py). layout.json
decides every address; this tool only carries the bytes there and rewrites the words that hold
addresses.

Bytes. Every object takes its snapshot value (memory.bin; below_base.bin for the command line,
environment and PSP). The text sits in place at GAME_ROM; the other ROM objects at their layout
address (those the game reloads from a file after the resume point hold the file's bytes
instead: FILE_RELOADS); then SHIM_DEAD (64 bytes of $FF). RAM objects go into the RAM image
(RAM_LO .. RAM_LO + ram_used), kept in ROM as runs: the shim clears the window, then copies them.
The stack's live part (sp .. the original's top) is the stack image, put at the same distance
below the Neo Geo stack top. Shim and drop objects have no copy.

Words (patches.json lists each, with its old and new value and what it means):
  reloc / pointer  every relocation word and every snapshot pointer (memory.bin, below the base)
                   is rewritten where its holder object's bytes go (ROM, RAM image, stack image;
                   none for shim/drop holders). The target maps through the object that contains
                   it; an address not inside any object but at one's end maps to that object's
                   end; layout's end_pointers use their map_to. Targets in shim/drop objects map
                   into SHIM_DEAD (offset kept for objects of at most 64 bytes, else its start:
                   flagged "dead"). Tagged pointers (pointer_tags) keep their top byte. A pointer
                   word of POINTER_BIAS (a sentinel the code reaches another object through by a
                   displacement) maps through that object instead.
  xsp_entry        the 19 XSP entries (snapshot.json xsp_entries, each the same as inventory.json's
                   xsp_entries entry; the 7 XSP 1.99 has no name for named by v110.XSP_PORT_NAMES)
                   become `jmp XSPJT_<name>` (abs long, 6 bytes; abs short, 4 bytes, where the
                   next entry is less than 6 bytes on: xobj_set_st; XSP's code, v110.XSP_TEXT,
                   is dead). XSPJT_<name> is a 6-byte slot of the
                   jump table at XSP_JT in the shim's low P-ROM: game.asm pins each slot (its own
                   org) and fills it with `jmp (Shim_<name>).l`, resolved by the cart's
                   assembler. A missing Shim_<name> fails the assembly unless the shim opts out
                   explicitly with XSP_STUB_<name> (then the slot is `illegal`: a tripwire the
                   fault handler reports).
                   Relocation words under a jmp are superseded (listed).
  shim_entry       the game routines the shim replaces (SHIM_ENTRIES: {name: (entry, group)},
                   empty until the presentation plan) the same way: `jmp SHIMJT_<name>`, a slot
                   after the XSP slots filled with `jmp (Shim_<name>).l` (a missing Shim_<name>
                   fails the assembly). The game variables those replacements use (SHIM_VARS:
                   {name: (offset, written, size, witness_pc, group)}) get GV_<name>: their Neo
                   Geo address (the ones they write must be RAM); size bytes, which must lie in
                   one object; witness_pc an instruction that holds a relocation to the offset.
  io               absolute I/O operands ($E00000-$EFFFFF, inventory.json io, game and library
                   code: XSP's code, v110.XSP_TEXT, is dead; a PC-relative site's in its stub)
                   fold into the shadow at IO_SHADOW (shim.inc's SHIM_IOSH, IOSH_SIZE bytes):
                   the addresses are grouped in clusters (gaps under IO_CLUSTER_GAP), each
                   cluster placed whole (relative offsets and parity kept) one after the other;
                   the fold map is patches.json's io_fold. More than IOSH_SIZE bytes of
                   clusters, or an operand that cannot be found uniquely in its instruction,
                   fails the build. IO_REDIRECT sends chosen operands elsewhere instead (a
                   constant byte: see its note).
  io_ptr           register-based I/O whose READS the game depends on after the resume point
                   (IO_PTR_SHADOW, the Task 5 decisions in docs/notes/shim.md): the base
                   immediate becomes the shadow address of the same register (its cluster must
                   be folded). Every other register-based site stays (patches.json io_unfolded).
  io_code          game code reaching X68000 I/O through a register that runs after the resume
                   point (IO_CODE, Plan 3 Task 5: the game-start background builder): each
                   instruction becomes one of the same size that touches no I/O (the site's
                   bytes are checked: see "The tables" below; no relocation word may lie under
                   it).
  title_code       the title's own edits (TITLE_CODE, v1.10 Plan 5 Task 2: the cursor's wrap
                   over four items, so exit is never chosen; CONFIGURE's and kakushi's with their
                   groups, Tasks 3 and 4, and CONFIGURE's rows, CONFIG_ROWS; two of them a jump
                   table's words, TITLE_DATA). The same checks as io_code; a table of its own
                   because it is not I/O.
  title_hook       the title's hooks (TITLE_HOOKS, v1.10 Plan 5 Task 2: Title_Hook's four sites;
                   Task 3 adds CONFIGURE's, Task 4 kakushi's gate and labels): a 4-byte instruction with no
                   relocation word becomes `jsr HOOKJT_<label>.w`, a jump-table slot after the
                   shim entries' (one per label, whatever its sites) that game.asm fills with
                   `jmp (<label>).l` (a missing label fails the assembly); the shim's <label>
                   does the instruction's work too.
  game_hook        the game's own hooks (GAME_HOOKS, two-player plan Task 1: the co-op's, src/shim/
                   coop.asm; the labels lie above game.asm, coop.asm's COOP_CODE after PAL_DATA,
                   so no ifd: a missing one is an undefined symbol). A 4-byte site (no relocation
                   or pointer word under it) becomes `jsr GHOOKJT_<label>.w`, returning to at + 4:
                   a jump table of its own at GHOOK_JT ($7F00, GHOOK_MAX 6-byte slots, one per
                   label with a 4-byte site, in label order) that game.asm fills with
                   `jmp (<label>).l`. A 6-byte site (jsr abs.l or a move whose source is abs.l, its
                   one relocation word at at + 2 and no other word under it) becomes `jsr
                   (<label>).l` itself, returning to at + 6 (no slot: game.bin holds `jsr $0.l`
                   there and game.asm assembles the instruction between two pieces of game.bin);
                   its relocation word is superseded (listed) as under an XSP jmp. The site's
                   bytes are checked and must be one instruction (a 4-byte site whole
                   instructions: v1.10's ship_slot is two moveqs, the co-op plan's Task 2);
                   <label> does its work, CCR included.
  game_code        the game's own code edits around them (GAME_CODE, two-player plan R5: the play
                   loop's later calls -> a bra.s over them, Coop_Pass making them all):
                   as title_code, but relocation words wholly inside the edit are superseded
                   (listed); the site's bytes and the new ones must each decode to whole
                   instructions.
  pcrel            PC-relative reads of text variables now in RAM (layout's pcrel_fixups): the
                   site becomes `jsr <stub>.w` (+ nop padding) to a stub in PCREL_STUBS doing
                   the same access with an absolute long address, then rts (CCR kept). Forms the
                   stub cannot express (indexed, stack-relative, pea, flow control) fail.
  build_code       the build's own patches (BUILD_CODE, core, v1.10 Plan 2 Task 2): the pool patch
                   (256 slots; the debris spawner -> jmp GAME_DEBRIS_STUB), layout's cuts at their
                   entry (each cuts.functions entry must have a site), XSP's rotation option,
                   the input recorder's record halves bypassed. As game_code, whole instructions
                   both ways; a relocation word under a site lies wholly inside it and is
                   superseded when the edit changes its bytes, rewritten as usual when an Orig
                   piece keeps them; Addr pieces are original offsets' Neo Geo addresses, Sym
                   pieces the build stubs' (BUILD_STUBS: code after the PC-relative stubs in
                   stubs.bin, GAME_<name>). Then every instruction layout lists in
                   dropped_writers must be under a site or unreachable once main resumes in the
                   patched text (reachable_patched), or the link fails.
DOS F-line words, trap #15 and trap #4 are left as they are (the shim's vectors catch them).

The tables (IO_CODE, TITLE_CODE, TITLE_HOOKS, GAME_HOOKS, GAME_CODE, BUILD_CODE with BUILD_STUBS)
carry no byte of the original program. A site is its address and size; the bytes there are the
user's, checked by one SHA1 per table (TABLE_SHA1) over its sites' (address, size, bytes) in sz2.bin
(site_digest: a per-site hash of 2-6 bytes would give the bytes away). The new bytes are ours, as
hex, except where they hold 3 bytes or more in a row that the original has: that run is an Orig(at,
n) piece, n bytes copied from the user's text at link time (split_ours), its source in the table's
digest too. A table changed (a site, a size, an Orig piece) gets its digest printed by `link.py
--digests`.

Low P-ROM region reserved for the link (the shim must place nothing there; vasm refuses
overlapping sections): XSP_JT $7C00 (256 B: 42 slots of 6 bytes to $7CFB; its last two bytes are
IO_CONST_SET/CLR, v1.10 Plan 3 Task 1), PCREL_STUBS $7D00-$7EFF, GHOOK_JT $7F00-$7FFF (all abs.w
reachable).

Writes to --out:
  game.bin      GAME_ROM .. rom_end: text, ROM objects, SHIM_DEAD (the 6-byte game-hook sites hold
                `jsr $0.l` here: game.asm assembles the real jsr, p1.bin has the real bytes)
  stubs.bin     the PC-relative stubs (at PCREL_STUBS), then the build's (BUILD_STUBS)
  ramimage.bin  the RAM image RAM_LO .. RAM_LO + ram_used (RAMIMAGE_SIZE bytes) as runs (ram_runs:
                count.w, then dest.l, size.l per run, then the runs' bytes, each even; zero
                spans of RAM_RUN_GAP bytes or more left out): the shim clears RAMIMAGE_SIZE bytes
                at RAMIMAGE_DEST, then copies each run
  stack.bin     the stack image (copied to GAME_SP)
  iosh.bin      the I/O shadow's starting bytes (the folded registers' values at the resume
                point, snapshot io_final; 0 where never written), copied to IO_SHADOW at boot
  romfiles.bin  the ROM file table the shim's DOS _OPEN/_READ serve: the files the game opens
                after the resume point (name strings referenced by code reachable from it)
  bgtext.bin    preinit's bgtext.bin when there is one (BG text page 1 as v0.10's game-start
                loader reads it back through IOCS _BGTEXTGT), at BGTEXT for the shim
  game.inc      equates: GAME_ROM, GAME_RESUME, GAME_SP, GAME_SR, GAME_REGS (15 longs d0-d7/a0-a6
                in ROM, for movem.l), GAME_STACK_IMAGE/SIZE, RAMIMAGE_*, GAME_PSP, GRP_<name>,
                GAME_<name> (BUILD_STUBS: GAME_DEBRIS_STUB),
                XSP_<name> (entry in game ROM), XSPJT_<name>, XSPI_<call>_<arg> (XSP state the
                start-up set, pointers mapped), GAME_<name>/SHIMJT_<name> and GV_<name>
                (SHIM_ENTRIES, SHIM_VARS), HOOK_<label>_<n>/HOOKJT_<label> (TITLE_HOOKS),
                GHOOK_<label>_<n>/GHOOKJT_<label> (GAME_HOOKS), IO_SHADOW (+ IOSH_<addr> per
                folded address, IOSH_IMAGE/_SIZE), ROMFILES/_COUNT, the reserved regions, and, with
                the group sound on, the sound values that need the layout (Plan 4): SND_CUE_TABLE
                (the cue table in P-ROM), SND_TUNE_PTR_<t> (the tune table's relocated data
                pointer of tune index t, the a0 MCDRV fn $01 receives; SOUND) and SND_TUNE_PTRS
                (their count)
  game.asm      the cart include placing all of it: org/incbin per piece, the XSP jump table,
                GAME_REGS. Include it after the shim's code (with -Ibuild/link).
  patches.json  every patched word, the fold map, the stubs, the RAM image table, counts
After game.bin the link data follows (LINKDATA = rom_end): GAME_REGS, the stack image, the RAM
image's runs, the I/O shadow image, the ROM file table, the BG text page (if any); all of it must
end at or below $100000.
"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys
from bisect import bisect_right
from collections import namedtuple

import capstone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import layout  # noqa: E402
import shim_equates  # noqa: E402
import v110  # noqa: E402

GAME_ROM = layout.GAME_ROM
P1_END = 0x100000
RAM_LO = layout.RAM_LO
STACK_TOP = layout.STACK_TOP
IO_LO, IO_HI = 0xE00000, 0xF00000
# The I/O shadow: its block in the shim's map (src/shim/shim.inc SHIM_IOSH, IOSH_SIZE: 256 bytes
# since the v1.10 port's Plan 1 Task 2; v1.10's clusters take 92 at IO_CLUSTER_GAP $18; 4 KB at
# $10B800 before)
_SHIM = shim_equates.read(shim_equates.SHIM_INC)
IO_SHADOW = _SHIM["SHIM_IOSH"]
IO_SHADOW_SIZE = _SHIM["IOSH_SIZE"]
# Addresses less than this apart share a cluster. v1.10's game and library operands: $100 needs
# 1,048 bytes of shadow, $20 452, $13-$1E 92 (the CRTC block $E80000-$E8002C whole: the set-up's
# register base, lea $E80000 at $2FA64; the palette's registers $20 apart each a cluster of its
# own), $10-$12 74 but the CRTC block split in two ($E80000, $E80014-$E8002C)
IO_CLUSTER_GAP = 0x18
XSP_JT = 0x7C00
XSP_JT_SIZE = 0x100          # 42 slots ($7C00-$7CFB): 19 XSP entries, the shim entries, the title
                             # hooks' labels (v1.10 Plan 3 Task 1; 21 slots in 128 bytes before)
XSP_JT_SLOTS = (XSP_JT_SIZE - 2) // 6
PCREL_STUBS = XSP_JT + XSP_JT_SIZE
GHOOK_JT = 0x7F00            # the game hooks' jump table (GAME_HOOKS), to $7FFF
GHOOK_MAX = (0x8000 - GHOOK_JT) // 6
PCREL_STUBS_SIZE = GHOOK_JT - PCREL_STUBS
XSP_TEXT = v110.XSP_TEXT     # XSP's code and text variables [lo, hi): dead on the Neo Geo
XSP_TEXT_END = XSP_TEXT[1]
RAM_RUN_GAP = 32             # zero spans this long or longer are left out of the RAM image's runs
JMP_L, JMP_W, JSR_W, JSR_L, NOP, RTS, ILLEGAL = 0x4EF9, 0x4EF8, 0x4EB8, 0x4EB9, 0x4E71, 0x4E75, \
    0x4AFC
# Two constant bytes link.py places at the end of the XSP jump table's reserved area (low
# P-ROM): I/O polls whose wait means nothing on the Neo Geo read one of them and end at once.
# game.inc gives them to the shim (IO_CONST_SET / IO_CONST_CLR) and game.asm places them.
IO_CONST_SET = XSP_JT + XSP_JT_SIZE - 2     # $7CFE: $FF, every bit set
IO_CONST_CLR = XSP_JT + XSP_JT_SIZE - 1     # $7CFF: $00, every bit clear

# Register-based I/O reads the game depends on after the resume point: at -> why; the io_ptr
# immediate at the site becomes the shadow address of the same register (v1.10 Plan 2 Task 5:
# docs/notes/v110-boot.md "I/O reads").
IO_PTR_SHADOW = {
    0x2FA64: "the CRTC set-up $2FA5C (CONFIGURE's SCREEN through $4676): lea $E80000,a1; R20 read "
             "back at $2FA6E picks the write order; its writes through a1 land in the same cluster",
}
# Absolute I/O operands sent to a constant byte in low P-ROM (IO_CONST_SET / IO_CONST_CLR) instead
# of the shadow: polls whose wait means nothing on the Neo Geo end at once (at -> constant). v1.10
# Plan 2 Task 5: the CRTC set-up's H-sync wait (MFP GPIP bit 7, 7 pulses with interrupts masked at
# level 7, $2FAAC): no interrupt can move a shadow bit there, and the shadow's bit 7 stays 1
# (GPIP_IDLE), so the wait-while-1 loop would never end. Its wait only times X68000 CRTC writes.
IO_REDIRECT = {
    0x2FAB2: IO_CONST_SET,       # btst #7,$E88001; beq: wait while H-sync is 0 -> reads $FF
    0x2FABC: IO_CONST_CLR,       # btst #7,$E88001; bne: wait while H-sync is 1 -> reads $00
}
# A piece of a table's new bytes copied from the user's program: the `n` bytes of the text at
# base-0 `at` (split_ours makes them: runs of 3 bytes or more the original has).
Orig = namedtuple("Orig", "at n")
# BUILD_CODE's (and BUILD_STUBS') other pieces, 4 bytes each, resolved at link time: Addr(orig) the
# Neo Geo address of original offset `orig` (its object in ROM or RAM); Sym(name) the address of a
# link-made stub (BUILD_STUBS[name], GAME_<name> in game.inc)
Addr = namedtuple("Addr", "orig")
Sym = namedtuple("Sym", "name")
# Game code that reaches X68000 I/O through a register after the resume point: at -> (new, why):
# new a hex string, or a tuple of hex strings and Orig pieces (the runs the original has, copied
# from the user's text); the site's size is the new bytes' length, the bytes there checked by
# TABLE_SHA1["io_code"]. v0.10's sites (its game-start background builder) are gone. v1.10 Plan 2
# Task 5 adds none (docs/notes/v110-boot.md "I/O reads"): v1.10's graphic VRAM writers ($301F6 and
# $303A2, bases at $30208 / $303B4, the play loop's background tiles) only ever draw pages 0 and 1
# ($C00000-$CFFFFF: the Neo Geo's BIOS ROM, the writes lost), never $D00000-$DFFFFF, and the
# lock-step reads no graphic VRAM.
IO_CODE = {}
# The title's own code edits (v1.10 Plan 5 Task 2, group title; docs/notes/v110-cabinet.md "The hook
# plan", v110.CABINET_SITES): at -> (new, why), new a hex string or a tuple of hex strings and Orig
# pieces (the runs the original has, copied from the user's text); the same checks as IO_CODE
# (whole instructions; the site's bytes checked by TABLE_SHA1["title_code"]; no relocation word under
# it), a table of its own because it is not I/O. The title loses exit (the spec, 2026-12-02): the
# cursor wraps over four items, START to CREDITS, so item 4 ($302C: main's BUILD_CODE $3F48 back to
# the menu) is never chosen, and src/shim/title.asm prints the menu's first four lines alone (its
# hook on the menu's print, TITLE_HOOKS below). v0.10's title, CONFIG and KAKUSI entries ($2A94-$2F56)
# are gone (the pre-flight's F1: they lie inside v1.10's kakushi and title code); Tasks 3 and 4 add
# CONFIGURE's and kakushi's with groups autofire and kakushi. The title's code is not compared by the
# lock-step (it compares from the play loop's entry), but the menu it returns from is: make lockstep
# proves it again.
TITLE_CODE = {
    0x2F08: ((Orig(0x2F08, 3), "03"),
             "title: cmp.w #4,d5 -> #3 (the cursor's Down wrap; ble.b over the clr.w d5 follows): Down "
             "from CREDITS (3) wraps to START, so exit (4) is never the cursor's item"),
    0x2F40: ("7a03",
             "title: moveq #4,d5 -> #3 (the cursor's Up wrap, from START): Up wraps to CREDITS, not "
             "exit"),
}
# CONFIGURE (v1.10 Plan 5 Task 3, group autofire; docs/notes/v110-cabinet.md "The hook plan",
# src/shim/config.asm): the original's thirteen lines less SCREEN, XSP MODE, the XSP and the
# stick rotation options and the SELECT option, AUTO FIRE (ours) in SCREEN's place and FULL VIEW (ours,
# the FULL VIEW plan's Task 2) in XSP MODE's, the rest closed up in the original's order
# (config_port_rows). The menu is renumbered, not skipped: the cursor's three limits at 9 (nine items
# and exit), the dispatch's entries 0-2 as they are and 3-9 the kept handlers', so the cursor's d3 is
# the port's line and its rows, (d3 + 3) x 2, the closed-up rows with no edit; the handlers of the
# other three are never reached (entries 10-12 never read). The five's value prints are nops (their
# pushes stay: the loop pops them; AUTO FIRE's and FULL VIEW's values are Config_Hook's, TITLE_HOOKS
# below), and what follows the hook in SCREEN's and XSP MODE's handlers a bra back to the loop ($4A0FA
# and $4A100 never written, the CRTC set-up $4676 and xsp_mode never called). The labels are one
# string printed every pass:
# Config_Hook prints its kept lines on their port rows (TITLE_HOOKS). The dispatch's entries are a
# jump table's words (TITLE_DATA: data inside the code, offsets from its base, no relocation).
CONFIG_DISPATCH = 0x25EE              # the dispatch's 13 words (v110.CABINET config_dispatch)
_CONFIG_CODE = {
    0x2422: ("4e71", "CONFIGURE: SCREEN's number print jsr (a6) -> nop (AUTO FIRE's value is "
             "Config_Hook's, from $240E; the print's pushes stay, popped at $2424)"),
    0x243C: ("4e71", "CONFIGURE: XSP MODE's value print jsr (a6) -> nop (FULL VIEW's value is "
             "Config_Hook's, from $240E)"),
    0x2456: ("4e71", "CONFIGURE: XSP's rotation option's value print jsr (a3) -> nop (its line gone)"),
    0x2470: ("4e71", "CONFIGURE: the stick rotation option's value print jsr (a3) -> nop (its line gone)"),
    0x24AE: ("4e71", "CONFIGURE: the SELECT option's value print jsr (a3) -> nop (its line gone)"),
    0x2636: ((Orig(0x2702, 3), "ec"), "CONFIGURE: SCREEN's handler's rest, bne.b $2656; addq.w "
             "#1,d1 -> bra.w $2624 (the loop; Config_Hook at $2632 toggled AUTO FIRE): $4A0FA never "
             "written, the CRTC set-up $4676 never called"),
    0x267C: ((Orig(0x2702, 3), "a6"), "CONFIGURE: XSP MODE's handler's rest, bne.b $269E; addq.w "
             "#1,d1 -> bra.w $2624 (the loop; Config_Hook at $2678 toggled FULL VIEW): $4A100 never "
             "written, xsp_mode never called"),
    0x259A: ((Orig(0x259A, 3), "09"), "CONFIGURE: cmp.w #$C,d3 -> #9 (the cursor's Down wrap; "
             "ble.b over the clr.w d3 follows): nine items and exit, line 9"),
    0x25D4: ("7609", "CONFIGURE: moveq #$C,d3 -> #9 (the cursor's Up wrap, from line 0: to exit)"),
    0x25DA: ((Orig(0x25DA, 3), "09"), "CONFIGURE: the dispatch's range check cmp.w #$C,d3 -> #9"),
    0x25F4: ((Orig(CONFIG_DISPATCH + 2 * 5, 2), Orig(CONFIG_DISPATCH + 2 * 7, 12)),
             "CONFIGURE: the dispatch's entries 3-9 (data: offsets from $25EE) -> the original's "
             "5 and 7-12: the swap, MUTE SE, MUTE BGM, SE TEST, MUSIC TEST, the score reset, exit "
             "(entry 2 XSP MODE's own, FULL VIEW's hook in it; entries 10-12 never read)"),
}
TITLE_CODE.update(_CONFIG_CODE)
# kakushi (v1.10 Plan 5 Task 4, group kakushi; docs/notes/v110-cabinet.md "The hook plan",
# src/shim/title.asm Title_Gate, Title_KLabels). The gate is the shim's alone: CONFIGURE's entry
# ($3050-$307E, the title dispatch's entry 2) reads SELECT ($461E: the pad's Up+Down) and the stick
# ($456E) and opens kakushi ($29B8) on SELECT and the stick's 6, else CONFIGURE ($238C). SELECT's
# beq is a nop and the stick's test a hook (TITLE_HOOKS $3068: Title_Gate sets Z when the title's
# pass that chose CONFIGURE saw the v0.10 port's code, C and D held and A and B down within
# TITLE_KWAIT_PASSES frames of each other); both reads still run, deciding nothing. Where credits are
# counted the title's item 2 is AUTO FIRE's and the dispatch never takes entry 2. SAVE DEMO.REP goes:
# the cursor wraps over nine lines (eight items and exit: the two limits at 8), the trigger table's
# word for line 8 (d7 - 2 = 6) is exit's, so exit is line 8 on SAVE DEMO.REP's row (21) with no row
# edit (the cursor's row is 5 + 2 d7) and the save's handler ($2D32, its call of the DEMO.REP save
# $DBA) is never reached; Left / Right on line 8 already do nothing (the table at $2BC0 has the same
# word for lines 8 and 9). The labels are one string printed once as kakushi opens: Title_KLabels
# prints it without SAVE DEMO.REP's line, exit's on row 21 (TITLE_HOOKS $29E4). The trigger table's
# word is data (TITLE_DATA).
KAKUSHI_TRIGGERS = 0x2D6C             # A's table on lines 2-9, d7 - 2 (v110.CABINET kakushi_trigger_table)
_KAKUSHI_EDITS = {
    0x305E: ("4e71", "kakushi gate: beq.b $3076 (SELECT not held: CONFIGURE) -> nop: SELECT decides "
             "nothing; Title_Hook at $3068 decides (the v0.10 port's code)"),
    0x2B6E: ((Orig(0x2B6E, 3), "08"), "kakushi: cmp.w #9,d7 -> #8 (the cursor's Down wrap; ble.b over "
             "the clr.w d7 follows): eight items and exit, line 8 on SAVE DEMO.REP's row"),
    0x2BD2: ("7e08", "kakushi: moveq #9,d7 -> #8 (the cursor's Up wrap, from line 0: to exit)"),
    0x2D78: ((Orig(KAKUSHI_TRIGGERS + 2 * 7, 2),),
             "kakushi: the trigger table's word for line 8 (data: an offset from $2D6C; SAVE DEMO.REP's "
             "$2D32) -> exit's ($2D96), the word for line 9 (never read: the cursor stops at 8)"),
}
TITLE_CODE.update(_KAKUSHI_EDITS)
# TITLE_CODE's sites that are data, not code: {site: the jump table's base} (each word an offset
# from the base to a handler's first instruction inside CONFIGURE or kakushi; checked as such, the
# original's words and the new ones: tests/tools/test_link.py test_config_sites_are_v110,
# test_kakushi_save_line_gone)
TITLE_DATA = {0x25F4: CONFIG_DISPATCH, 0x2D78: KAKUSHI_TRIGGERS}


def kakushi_port_rows(menu=None):
    """kakushi's lines on the port: {name: text row}, in the original's order (v110.KAKUSHI_MENU)
    less SAVE DEMO.REP (kept False), then "exit" on the line after the last kept item (the cursor's
    row, 5 + 2 d7: SAVE DEMO.REP's)."""
    menu = v110.KAKUSHI_MENU if menu is None else menu
    names = [m[0] for m in menu if m[5]]
    return {n: menu[0][2] + 2 * i for i, n in enumerate(names + ["exit"])}


# The port's own lines in CONFIGURE: {the original's item whose place it takes: its name}
CONFIG_OURS = {"screen": "autofire", "xsp_mode": "fullview"}


def config_port_rows(menu=None):
    """CONFIGURE's lines on the port: {name: text row}, in the original's order (v110.CONFIG_MENU)
    less the lines the port drops (kept False), the port's own in the places CONFIG_OURS names (AUTO
    FIRE in SCREEN's, FULL VIEW in XSP MODE's), then "exit"; line i on the original's first row + 2 i
    (the cursor's row, (d3 + 3) x 2)."""
    menu = v110.CONFIG_MENU if menu is None else menu
    names = [CONFIG_OURS.get(m[0], m[0]) for m in menu if m[5] or m[0] in CONFIG_OURS]
    return {n: menu[0][2] + 2 * i for i, n in enumerate(names + ["exit"])}


# CONFIGURE's rows (the row word of a value print's `pea $yy.w`, for each value that moves; the
# swap's line is its value, printed at the labels' x): {site: (row, port row, what)}, entries of
# TITLE_CODE too (group autofire). GAME LEVEL's and AUTO FIRE's rows stay (6, 8); the score reset and
# exit have no value (Config_Hook prints their labels with the others).
_CONFIG_ROW_SITES = {0x248E: ("swap", "the swap's line"), 0x24C2: ("mute_se", "MUTE SE's value"),
                     0x24E0: ("mute_bgm", "MUTE BGM's value"), 0x24F6: ("se_test", "SE TEST's value"),
                     0x250C: ("music_test", "MUSIC TEST's value")}
CONFIG_ROWS = {at: ({m[0]: m[2] for m in v110.CONFIG_MENU}[name], config_port_rows()[name], what)
               for at, (name, what) in _CONFIG_ROW_SITES.items()}
for _at, (_y, _to, _what) in CONFIG_ROWS.items():
    TITLE_CODE[_at] = ("%04x" % _to,
                       "CONFIGURE: %s on row %d -> %d (the lines below the items that go close up)"
                       % (_what, _y, _to))
# The title's hook (v1.10 Plan 5 Task 2, src/shim/title.asm), one label at four sites (one jump-table
# slot; Title_Hook tells the sites apart by its return address and does the replaced instruction's
# work itself):
#   * the loop's pass ($2E22-$30AA), after its blank wait and its four reads (stick, SELECT, trigger,
#     START), at `or.w d0,d4; addq.l #8,a7` (START's answer or'ed into the triggers, the last two
#     reads' arguments popped): Title_Hook does both and may set the loop's registers before the
#     loop acts on them (d5 the cursor, d3 / a6 the stick now and last, d4 / d6 the triggers now and
#     last, d7 the idle count): the credits, START, the coin-op menu, the countdown;
#   * the redraw's menu print (`pea $D.w`, the x of the game's one string): Title_Hook pushes 13,
#     prints the string's lines on rows 20-26 itself (where credits are counted: none at 0 credits,
#     with credits five on rows 18-26, AUTO FIRE and FULL VIEW OFF / ON for its third) and gives the game's printer an empty string;
#   * the cursor's two draws (`pea $5.w`, its character: the redraw's and the moved cursor's):
#     Title_Hook pushes 5, or 0 (a blank cell) where credits are counted (with one in it draws the
#     cursor itself, on its five items' rows).
# at -> (size, label, why). Only 4-byte instructions with no relocation word under them.
TITLE_HOOKS = {
    0x2EBE: (4, "Title_Hook",
             "title loop: or.w d0,d4; addq.l #8,a7 -> jsr HOOKJT_Title_Hook.w (Title_Hook ors START's "
             "answer into the triggers and pops the two reads' arguments): once a pass, after the "
             "blank wait and the four reads, before the cursor's move and the choice"),
    0x2E4C: (4, "Title_Hook",
             "title redraw: pea $D.w (the menu's x) -> jsr HOOKJT_Title_Hook.w: pushes 13, prints the "
             "game's string's lines on rows 20-26 (exit's row 28 never; the coin-op lines), and "
             "replaces the string pushed at $2E42 by an empty one"),
    0x2E56: (4, "Title_Hook",
             "title redraw: pea $5.w (the cursor's character) -> jsr HOOKJT_Title_Hook.w: pushes 5, or "
             "0 (a blank cell) where credits are counted and none is in"),
    0x2F10: (4, "Title_Hook",
             "title loop: pea $5.w (the moved cursor's character) -> jsr HOOKJT_Title_Hook.w: the "
             "same"),
    # CONFIGURE's hook (v1.10 Plan 5 Task 3, group autofire, src/shim/config.asm): one label at four
    # sites, told apart by the return address
    0x23E2: (4, "Config_Hook",
             "CONFIGURE pass: pea $8.w (the labels' x) -> jsr HOOKJT_Config_Hook.w: pushes 8, prints "
             "the kept lines of the game's string on their port rows (SCREEN's as AUTO FIRE, XSP "
             "MODE's as FULL VIEW, ours) and replaces the string pushed at $23D8 by an empty one"),
    0x240E: (4, "Config_Hook",
             "CONFIGURE pass: pea $4.w (SCREEN's digits) -> jsr HOOKJT_Config_Hook.w: pushes 4, draws "
             "AUTO FIRE's and FULL VIEW's values, OFF / ON (ours; the number prints at $2422 and "
             "$243C nops)"),
    0x2632: (4, "Config_Hook",
             "CONFIGURE: SCREEN's handler, cmp.w #6,d0 -> jsr HOOKJT_Config_Hook.w: Right, Left or A "
             "(d0 6, 4, 1) toggle AUTO FIRE (the preserved block's byte, sealed); bra.w $2624 follows"),
    0x2678: (4, "Config_Hook",
             "CONFIGURE: XSP MODE's handler, cmp.w #6,d0 -> jsr HOOKJT_Config_Hook.w: Right, Left or A "
             "toggle FULL VIEW, as AUTO FIRE; bra.w $2624 follows"),
    # kakushi's (v1.10 Plan 5 Task 4, group kakushi, src/shim/title.asm): Title_Hook's label, told
    # apart by the return address (one jump-table slot)
    0x3068: (4, "Title_Hook",
             "kakushi gate: cmp.w #6,d0 (the stick's 6) -> jsr HOOKJT_Title_Hook.w (Title_Gate): Z set "
             "when the title's pass that chose CONFIGURE saw the v0.10 port's code; bne.b $3076 "
             "(CONFIGURE) follows, else bsr $29B8 (kakushi)"),
    0x29E4: (4, "Title_Hook",
             "kakushi opening: pea $7.w (the labels' x) -> jsr HOOKJT_Title_Hook.w (Title_KLabels): "
             "pushes 7, prints the game's string of labels without SAVE DEMO.REP's line, exit's on its "
             "row 21, and replaces the string pushed at $29DA by an empty one"),
}
_KAKUSHI_HOOKS = (0x29E4, 0x3068)
# The game's hooks (two-player plan Task 1, src/shim/coop.asm; docs/superpowers/specs/
# 2026-10-28-two-player-design.md; v1.10's sites since the v1.10 co-op plan's Task 2: tools/v110.py
# COOP["sites"], docs/notes/v110-coop.md): at -> (size, label, why). The 4-byte sites' slots are a
# table of their own (GHOOK_JT: TITLE_HOOKS's slots end at IO_CONST_SET); a 6-byte site calls its
# label directly. Coop_Tail, Coop_ShipSlot, Coop_Hit, Coop_Item and Coop_Names first test
# SHIM_COOP_2P (Coop_Pass with SHIM_COOP_NEW, one word); at 0 (until P2 first joins a game) each
# does the replaced work alone and writes no game RAM. Coop_Over (the game over, once a game: the
# joins' last look) and Coop_Final (the ending's start, once a game: the joins closed) do not test
# it: they run with one player too and write shim RAM alone (and the replaced instruction's own
# work).
_COOP_SITES = v110.COOP["sites"]
GAME_HOOKS = {
    _COOP_SITES["pass"][0]: (6, "Coop_Pass",
             "play loop: jsr $5E50.l (the ship: its move, its death and the game over), the first "
             "of its three calls -> jsr (Coop_Pass).l; 1P: jsr $5E50, jsr $6470 (the fire "
             "routine), clr.w $4A0C0, jmp $4094 (the objects' loop); its rts returns to $3D16: "
             "GAME_CODE's bra.s to $3D28"),
    _COOP_SITES["tail"][0]: (6, "Coop_Tail",
             "the fire routine's tail: move.w $59390.l,d5 (the bomb timer; bne.w $6A16 follows) -> "
             "jsr (Coop_Tail).l; 1P: move.w GV_BOMB_TIMER,d5, rts (N, Z for the bne)"),
    _COOP_SITES["ship_slot"][0]: (4, "Coop_ShipSlot",
             "the ship's box: moveq #3,d3; moveq #$1F,d4 (its half size and slot, before jsr "
             "$2F580.l, set_box) -> jsr GHOOKJT_Coop_ShipSlot.w; 1P: the two moveqs, rts (CCR "
             "dead: set_box's first instruction sets it)"),
    _COOP_SITES["hit"][0]: (4, "Coop_Hit",
             "hit routine: cmp.w #$1D,d3 (its shots' test; bhi.b $6D72 follows) -> jsr "
             "GHOOKJT_Coop_Hit.w; 1P: the cmp, rts (its CCR for the bhi)"),
    _COOP_SITES["over"][0]: (6, "Coop_Over",
             "the play loop's game over (its top found game_over set; once a game): move.l "
             "$4A0AA.l,d0 (score_add, flushed) -> jsr (Coop_Over).l: the joins' last look (a "
             "START accepted in that step joins: P1 out, P2 in, the loop goes on at $3B20), else "
             "the joins closed, the prompt's cells blanked, the move, rts"),
    _COOP_SITES["item"][0]: (6, "Coop_Item",
             "the item spawner's 1UP choice (the co-op plan's Task 6, ruling 3): move.w $4A0B2.l,d0 "
             "(the extends due; beq.b $170AA follows, then the shield's test) -> jsr (Coop_Item).l; "
             "1P, and P1 in with an extend due: the move, rts (its CCR for the beq); P1 out, or "
             "none of P1's due with P2 in (the user's ruling of 2026-12-17): P2's extends and "
             "shield"),
    _COOP_SITES["ending"][0]: (4, "Coop_Final",
             "the ending's start (loop 2's stage 7: `move.w #$300,$59328.l` at $DE28 before it, the "
             "co-op plan's Task 7 fix round 1): bra.w $CCBC -> jsr GHOOKJT_Coop_Final.w; one and two "
             "players: the joins closed (shim RAM only), then jmp $CCBC (its return dropped)"),
    _COOP_SITES["names_over"][0]: (6, "Coop_Names",
             "the game over's name entry (the co-op plan's Task 11): jsr $132C.l (the ranking: the "
             "score and the stage pushed) -> jsr (Coop_Names).l; 1P: jmp $132C (its rts the site's); "
             "two players: P1's entry, then P2's on P2's pad, each when its score ranks"),
    _COOP_SITES["names_ending"][0]: (6, "Coop_Names",
             "the ending's name entry (the stage -1): jsr $132C.l -> jsr (Coop_Names).l, as the game "
             "over's"),
    _COOP_SITES["names_grid"][0]: (6, "Names_Grid",
             "the name entry's opening: lea $30F8.l,a3 (the string print) -> jsr (Names_Grid).l: the "
             "lea, rts; with no rank (-$A8(a6) -1) on to $15C6, past the letters and their cursor"),
}
# The game's code edits that go with them (two-player plan ruling R5): at -> (new, why), as
# IO_CODE.
# The play loop's other calls (the fire routine $6470, $4A0C0's clear, the objects' loop $4094) are
# Coop_Pass's now (one hook, one test a step): their 18 bytes ($3D16-$3D27) become a bra.s over them,
# the rest dead (nops: the run at $39476's, Orig: no original run in a hex piece); their relocation
# words are superseded. No branch lands inside (test_coop_recon.py test_pass_site).
GAME_CODE = {
    v110.COOP["fire_call"]: (("6010",) + (Orig(0x39476, 4),) * 4,
             "play loop: jsr $6470.l; clr.w $4A0C0.l; jsr $4094.l -> bra.s $3D28 (+ 8 nops, never "
             "run): Coop_Pass (the hook at $3D10) makes the three, its rts returns here"),
}
# The build's own patches (v1.10 Plan 2 Task 2; core, whatever the groups): at -> (new, why), as
# GAME_CODE (whole instructions both ways; a relocation word under a site lies wholly inside it,
# superseded when the edit changes its bytes, rewritten as usual when an Orig piece keeps them),
# the pieces also Addr and Sym. The pool patch (v110.POOL_PATCH: 256 slots, the debris limit;
# tests/x68k/pool_patch.lua makes the same in the original's RAM), layout's cuts at their entry
# (layout.json cuts.functions: each one must have a site here; the return values: layout.py
# CUT_RETURNS), XSP's rotation option, the input recorder bypassed (its record halves return
# the pad's input and store nothing; the init and playback halves stay: the attract demo's).
# The title menu's exit (the user's ruling of 2026-11-30, option 2a): main's way out on the menu's
# item 4 goes back to the menu's call instead of into the cut exit (TRAP_CUT_CALLERS below).


def _bra_s(at, to):
    """bra.s from `at` to `to`, as hex: $6000 | the 8-bit displacement from at + 2 (not 0, not -1:
    those are the word and long forms)."""
    d = to - (at + 2)
    if not -128 <= d <= 127 or d in (0, -1):
        raise LinkError("bra.s $%X -> $%X: displacement %d" % (at, to, d))
    return "%04x" % (0x6000 | (d & 0xFF))


BUILD_CODE = {
    0x407A: ((Orig(0x407A, 2), "0101"),
             "pool patch: cmp.w #$180,d0 -> #$101 (POOL_CAP + 1): the build loop makes 256 slots"),
    0x4080: ((Orig(0x4080, 2), "0100", Orig(0x4084, 4)),
             "pool patch: move.w #$17F,free_count -> #$100 (POOL_CAP) free slots; the free count's "
             "relocation word kept (rewritten as usual)"),
    0x10972: (("4ef9", Sym("DEBRIS_STUB")),
              "pool patch: the debris spawner's first 6 bytes (move.l a3,-(a7); movea.l 8(a7),a3) "
              "-> jmp GAME_DEBRIS_STUB, which refuses a piece while fewer than DEBRIS_MIN slots "
              "are free (one random draw kept) and else runs them and jumps back"),
    0x0DBA: ((Orig(0xDE3C, 4),),
             "cut: the DEMO.REP save (its callers: the name entry's tail jmp $1FC6, whose caller "
             "ignores d0; kakushi SAVE DEMO.REP's $2D38, unreachable with group kakushi on: "
             "TITLE_CODE $2D78): link.w -> moveq #0,d0; rts"),
    0x1106: ((Orig(0xDE3C, 4), Orig(0x39476, 4)),
             "cut: the SCORE.DAT save (callers $1FA8, $2896 ignore d0; the table stays in RAM): "
             "move.l d3,-(a7); pea $3C22E.l -> moveq #0,d0; rts (+ 2 nops, never run)"),
    0x3966A: ((Orig(0xDE3C, 4),),
              "cut: printf (callers $34C4, $351A, $35BA, $4734 return or carry on, d0 unread): pea "
              "8(a7) -> moveq #0,d0; rts (nothing printed)"),
    0x468E: ("4afc",
             "cut: exit (its callers: TRAP_CUT_CALLERS, none reachable once main resumes): move.l "
             "a3,-(a7) -> illegal (vector 4 here)"),
    0x3F48: ("%04x" % NOP + _bra_s(0x3F4A, 0x3F3E),
             "main, the title menu's item 4 (exit; the user's ruling of 2026-11-30, option 2a): "
             "movem.l (a7)+,d3-d5/a3-a4 (main's epilogue before its jmp to exit $468E) -> nop; "
             "bra.s $3F3E: back to the menu's call (jsr (a4), a4 = $2DAC, d4/d5/a3 as main set them "
             "at $3F26-$3F38), so exit returns to the title; the jmp at $3F4C is not reached (the "
             "nop first: bra.s; nop would carry a 3-byte run of the original, "
             "test_tables_carry_no_original_runs)"),
    0x39B64: ("4afc4e71",
              "cut: the XC startup's exit after main returns (main never returns on the Neo Geo): "
              "lea $C(a7),a7 -> illegal (vector 4 here)"),
    0x2FD6A: ((Orig(0x38E08, 4),),
              "XSP's rotation option, turning PCG_DAT (called per pattern by $50D0, d0 unread): "
              "movea.l 4(a7),a0 -> rts (+ nop, never run): PCG_DAT is C-ROM on the Neo Geo"),
    0x303A2: ((Orig(0x38E08, 4),),
              "the cell routine's rotated form (v1.10 Plan 3 Task 8; its callers $5574, $56AE take "
              "it only under XSP's rotation option, $4A112 non-zero): movem.l d3-d5/a3-a5,-(a7) -> rts (+ "
              "nop, never run): not drawn (the straight form $301F6 is Shim_BgCell's)"),
    0x0F1C: ((Orig(0x39476, 4), Orig(0x39476, 4)),
             "recorder, stick init: move.w #$FFFF,$82000.l (the record half's first-frame flag, "
             "dropped) -> 4 nops"),
    0x0F52: (("605e", Orig(0x39476, 4)),
             "recorder, stick record half: move.l $3C22A.l,d1 -> bra.s $FB2 (+ 2 nops, never run): "
             "returns d0, the pad's stick ($456E, mapped through $3C20E when the stick rotation is on), "
             "and stores nothing"),
    0x1078: (("6046", Orig(0x39476, 4)),
             "recorder, buttons record half: movea.l $3C222.l,a0 -> bra.s $10C0 (+ 2 nops, never "
             "run): returns d0, the pad's buttons ($45AE, swapped when SWAP is on), and stores "
             "nothing"),
}
# The callers of each BUILD_CODE cut that traps (an illegal instruction: a cut whose callers must
# never reach it), each accounted for (v1.10 fix-v110-menu-nameentry, 2026-11-30: the exit cut's note
# named one caller, $474E, while main's jmp at $3F4C -- the title menu's item 4 -- reached it and
# stopped the machine with vector 4, the user's lock): cut -> {referencing instruction: why it never
# runs once main resumes}. tests/tools/test_link.py test_trap_cut_callers_accounted finds every
# reference (relocations, jsr/jmp/bsr/bra targets, absolute and PC-relative operands, jump tables) in
# the original and checks it is listed here and not reachable in the patched text (reachable_patched).
TRAP_CUT_CALLERS = {
    0x468E: {
        0x3F4C: "main's jmp on the title menu's item 4 (exit): BUILD_CODE $3F48's bra.s $3F3E before "
                "it, nothing else branches to it",
        0x474E: "fopen's wrapper ($4712), its failure path (print, key wait, exit): reached only by "
                "the saves' and the start-up's loads",
        0x4790: "malloc's wrapper ($4758), its failure path (print, key wait, exit): start-up only",
        0x5506: "a loader's size check ($54DE: more than $2000, print, key wait, exit): start-up only",
    },
    0x39B64: {},
}

# Code the link emits after the PC-relative stubs (in stubs.bin, at GAME_<name>): name -> (new,
# why), BUILD_CODE's pieces but Sym. Its Orig pieces' sources are in build_code's digest.
BUILD_STUBS = {
    "DEBRIS_STUB": ((Orig(0xCC2E, 4), Addr(v110.FREE_COUNT), "650c", Orig(0x10972, 6), "4ef9",
                     Addr(0x10978), "4eb9", Addr(v110.POOL_PATCH["rand"]), Orig(0xDE3C, 4)),
                    "the debris limit (pool_patch.lua's code table, its addresses mapped): cmpi.w "
                    "#DEBRIS_MIN,free_count; bcs.s refuse; the spawner's 6 bytes; jmp $10978; "
                    "refuse: jsr rand (the spawner's one draw per piece); moveq #0,d0; rts"),
}
# Each table's SHA1 over its sites' (address, size, bytes) in the tested program (site_digest; the
# sites: digest_sites). `link.py --digests` prints them for the tables as written. All are over
# v1.10's program: the co-op's code tables (game_hook, game_code) since the v1.10 co-op plan's Task 2
# (game_hook's is v110.COOP["sites_sha1"]), title_code and title_hook since v1.10 Plan 5 Task 2.
TABLE_SHA1 = {
    "io_code": "da39a3ee5e6b4b0d3255bfef95601890afd80709",      # empty (v1.10 Plan 2 Task 5)
    "build_code": "542165dc957e96db0d57df9fd2eed478c85f688f",
    "title_code": "ede017d58353c693c2be3271332adea4d44ae0d5",    # the wrap (Plan 5 Task 2),
                                                                  # CONFIGURE's edits and rows (Task 3),
                                                                  # kakushi's gate and menu (Task 4)
    "title_hook": "f045e0e517d1d41371d410098e8ec65f098df756",    # Title_Hook's four sites (Task 2),
                                                                  # Config_Hook's four (Task 3),
                                                                  # kakushi's gate and labels (Task 4)
    "game_hook": "121bba8d5ff720aca82a460334c7363a26aeb287",    # v110.COOP["sites_sha1"] (the co-op
                                                                  # plan's Task 2; the item, Task 6;
                                                                  # the ending, Task 7 fix round 1;
                                                                  # the name entry's two calls, Task 11)
    "game_code": "5a77fdf4fe509ba78a83131cb5ca652b44b3d4e7",    # the pass's bra.s at $3D16 (ditto)
    "shim_entries": "f5902c63387546bc61c1559754070da1694116c0",  # GPalet, BgCell, Text8, TextClear
                                                                  # (Plan 3 Tasks 7, 8, 9), BlankWait
                                                                  # (Plan 4 Task 6: $2FF62-$2FF7F)
    "shim_vars": "067277a5f41ac9c3dc3eca7220742bb04001bbef",     # the palettes', the background's,
                                                                  # TEXT_R21, FLASH, FLASH_TBL (Tasks 7-9),
                                                                  # PLAYER_Y, DEATH_TIMER, LIVES (Task 10),
                                                                  # the settings and TITLE_MENU (Plan 5
                                                                  # Task 2), FRAME (Task 3), the
                                                                  # demo's five (Task 6), SCORE_TABLE
                                                                  # and SCORE_HI (Task 8), the
                                                                  # co-op's three (co-op Task 2), its
                                                                  # context, shots and list (Task 4),
                                                                  # the game over, score, extends (Task 6),
                                                                  # the stage word and phase (Task 7)
                                                                  # and the pause's string (its fix
                                                                  # round 1)
    "sound": "f0948d46613505b1ad3d63c02be4a206c9ed40d1",          # the cue and tune tables' witnesses
                                                                  # (v1.10 Plan 4 Task 6)
}
# Game routines the shim replaces: name -> (entry (base-0), group). Each entry becomes
# `jmp SHIMJT_<name>` as the XSP entries do; Shim_<name> keeps the routine's stack arguments and
# register effects and draws on the Neo Geo. The table's digest (TABLE_SHA1["shim_entries"]) is over
# each entry's 6 bytes (the jmp's), checked whenever one of its entries is linked. v0.10's text
# routines ($1618, $173C, $1888) are gone (v1.10 Plan 3 Task 1); the presentation plan (Task 10)
# adds v1.10's ($2F06A, $2F176, $2F2AA ...) with its group. v1.10 Plan 3 Task 7: the XC library's
# palette write $39788 (gpalet's, under $39764's _SUPER wrapper: d1 = index, d2 = colour), whose
# `lea $E82000,a0` would land in unmapped space -- Shim_GPalet (palette.asm) writes the Neo entries
# graphic colour d1 feeds and returns d0 = 0, the original's write path (its three callers pass a
# colour, never -1: test_link.py test_gpalet_never_reads). v1.10 Plan 3 Task 8: the cell routine
# $301F6(pcg, cell, page, x, y), which draws a 32 x 32 cell into the graphic pages ($C00000: the Neo
# Geo's BIOS ROM) -- Shim_BgCell (sprites.asm) queues it for the VBlank's chains (its callers read
# none of d0-d2/a0-a2 after it: test_link.py test_bgcell_callers_ignore).
# v1.10 Plan 3 Task 9: the text routines $2F06A (x, y, ch: one 8 x 8 character) and $2F2AA (the
# clear), which write the X68000's text VRAM ($E00000: nothing on the Neo Geo) -- Shim_Text8 /
# Shim_TextClear (text.asm) write the shim's cell model, which the VBlank draws on the fix layer and
# the text sprites; d0, d1 and d2-d7/a2-a6 as the originals leave them, a0/a1 read by no caller
# (tests/tools/test_text_regs.py test_text_callers_ignore). $2F176 has no caller.
# v1.10 Plan 4 Task 6, group sound: the blank wait $2FF62(n) (n + 1 vertical blanks on MFP GPIP's
# V-DISP bit, no trap: v110.BLANK_WAIT, the one blank wait outside xsp's, called by every menu and
# by the play loop's stage start, game over and pause) -- Shim_BlankWait (resume.asm) waits the same
# blanks on the same bit (the shim's GPIP model, IOSH_E88001) and gives _ADPCMSNS's busy model one
# game step each (docs/notes/v110-sound.md "The busy model's tick"). A whole-routine jmp, not a
# displaced-instruction hook: $2FF66, inside the jmp's 6 bytes, is its loop's branch target. d1, d0
# and the flags as the original leaves them. (Fix round 1, review M6: an entry may give a third
# field, the bytes its digest covers when the shim re-implements more than the jmp's 6 -- here the
# whole routine, $2FF62-$2FF7F, 30 bytes to its rts.) A shim entry's jmp may not lie on a fixed
# screen's site or a relist clear (fixed_views(), as the hooks and code edits: fix round 1, I1).
SHIM_ENTRIES = {"GPalet": (0x39788, "core"), "BgCell": (0x301F6, "core"),
                "Text8": (0x2F06A, "core"), "TextClear": (0x2F2AA, "core"),
                "BlankWait": (v110.BLANK_WAIT, "sound", 30)}
# Game variables the shim's replacements use: name -> (base-0 offset, written by the shim, size,
# witness_pc, group): GV_<name> covers `size` bytes, which must lie in one layout object;
# witness_pc is an instruction of the game that holds a relocation to the offset (the link checks
# it: a wrong offset fails), and the table's digest (TABLE_SHA1["shim_vars"]) is over each witness
# instruction's bytes. v0.10's variables (the text routines', the view's, the settings', the demo's,
# the co-op's runs) are gone (v1.10 Plan 3 Task 1): each plan that brings its group back adds
# v1.10's with their group. v1.10 Plan 3 Task 7 (palette.asm Pal_Blank): the blank routine $5A3A's
# palette requests and buffers, read only (the routine clears its own requests), each witnessed by
# $5A3A's own instruction: the graphic request (`move.w $4A11A,d0` at $5A96) and its 256 colours
# (`lea $4A11C,a1` at $5AA4), the sprite request ($5AF0) and its blocks 1-15 ($5AFE); and the text
# colours _TPALET2's caller passes (TEXT_PAL).
SHIM_VARS = {
    "PAL_REQ_GR": (0x4A11A, False, 2, 0x5A96, "core"),
    "PAL_GR": (0x4A11C, False, 512, 0x5AA4, "core"),
    "PAL_REQ_SP": (0x4B51C, False, 2, 0x5AF0, "core"),
    "PAL_SP": (0x4B53E, False, 480, 0x5AFE, "core"),
    # _TPALET2's text colours 1-15: the words its one caller ($5204) passes, from $4B760
    # (`lea $4B760,a3` at $51F8); palette.asm's lap writes them in the VBlank (Task 7 fix round 1)
    "TEXT_PAL": (0x4B760, False, 30, 0x51F8, "core"),
    # v1.10 Plan 3 Task 8 (sprites.asm): the cell routine's chips table, both banks ($2000 each: the
    # bank = (pcg - GV_BG_PCG) >> 13; `adda.l #$8424a, a1` at $5604), and the X scroll $90464 (0 or
    # $100: the pages' half; `add.w $90464.l, d1` at $5622) the guard reads for the overlay sprites'
    # places, both read only
    "BG_PCG": (0x8424A, False, 0x4000, 0x5604, "core"),
    "BG_X": (0x90464, False, 2, 0x5622, "core"),
    # v1.10 Plan 3 Task 9 (text.asm Shim_TextClear): $2F2AA's saved CRTC R21 (compared state), written
    # as the original writes it (`move.w $e8002a.l, $2f3ca.l` at $2F2AE)
    "TEXT_R21": (0x2F3CA, True, 2, 0x2F2AE, "core"),
    # (palette.asm Flash_Pre) the flash counter $4A0BE, read only after the blank routine moved it:
    # not 0 while the flash runs (`move.w $4a0be.l, d0` at $5BF4, the routine's own read)
    "FLASH": (0x4A0BE, False, 2, 0x5BF4, "core"),
    # (fix round 1, palette.asm Flash_Early) the flash's table: 11 entries (VC R1's high bits, text
    # colour 0), read only ahead of the blank routine (`lea $48960.l, a0` at $5C06, the routine's)
    "FLASH_TBL": (0x48960, False, 44, 0x5C06, "core"),
    # v1.10 Plan 3 Task 10, group presentation (view.asm View_Build, sprites.asm Spr_Rooms), all read
    # only: the ship's y (1/64 px; v1.10 keeps x at $4CC9E, before it: a word, not v0.10's y:x long),
    # witnessed by the ship's move (`move.w d1, $4cca0.l` at $5FA0); the death timer (0 alive, 1 on
    # the hit and up: `move.w $59398.l, d0` at $5E94, the ship routine's test); the spare ships
    # (`cmp.w $5939c.l, d3` at $5D42, the HUD's lives print $5D36)
    "PLAYER_Y": (0x4CCA0, False, 2, 0x5FA0, "presentation"),
    "DEATH_TIMER": (0x59398, False, 2, 0x5E94, "presentation"),
    "LIVES": (0x5939C, False, 2, 0x5D42, "presentation"),
    # v1.10 Plan 5 Task 2, group title (resume.asm's preserved block, title.asm): the settings
    # CONFIGURE and kakushi set, their homes in the game's own RAM (v110.CONFIG_MENU, KAKUSHI_MENU),
    # written by Keep_Restore at a title-mode resume, each witnessed by its own menu's handler or
    # value print: GAME LEVEL, the shot/bomb swap (iocs.asm's auto-fire reads it too: the one SWAP,
    # the pre-flight's F2), MUTE SE, MUTE BGM, the SE TEST and MUSIC TEST numbers; kakushi's VWAIT,
    # MUTEKI, TD_SPEED, JK_SPEED, BOSS_ONLY, DEBUG_MODE, and the CONTINUE block's stage word (its low
    # nibble kakushi's STAGE, its high nibble ACCHO, v1.10's one word for both) and its copies of
    # TD_SPEED, JK_SPEED and BOSS_ONLY (the handlers write both: CONTINUE plays the copies). SWAP is
    # core since Task 4 (Task 3's review, the controller's ruling): iocs.asm's AUTO FIRE, demo.asm and
    # coop.asm read it whatever groups are on; Keep_Restore (group title) writes it
    "LEVEL": (0x4A0F8, True, 2, 0x2618, "title"),
    "SWAP": (0x4A10C, True, 2, 0x2746, "core"),
    "MUTE_SE": (0x4A116, True, 2, 0x2796, "title"),
    "MUTE_BGM": (0x4A118, True, 2, 0x27BE, "title"),
    "SE_TEST": (0x4A0FC, True, 2, 0x27E0, "title"),
    "MUSIC_TEST": (0x4A0FE, True, 2, 0x2820, "title"),
    "VWAIT": (0x4A102, True, 2, 0x2BD6, "title"),
    "MUTEKI": (0x4A104, True, 2, 0x2C04, "title"),
    "STAGE": (0x4A0E0, True, 2, 0x2C18, "title"),
    "TD_SPEED": (0x4A106, True, 2, 0x2C70, "title"),
    "JK_SPEED": (0x4A108, True, 2, 0x2CAA, "title"),
    "BOSS_ONLY": (0x4A10A, True, 2, 0x2CE4, "title"),
    "DEBUG": (0x4A110, True, 2, 0x2D06, "title"),
    "TD_COPY": (0x4A0E6, True, 2, 0x2C94, "title"),
    "JK_COPY": (0x4A0E8, True, 2, 0x2CCE, "title"),
    "BOSS_COPY": (0x4A0E4, True, 2, 0x2CF6, "title"),
    # (title.asm) the title menu's one string, read only: its lines printed by the shim on the
    # port's rows (`pea $3C793.l` at $2E42, the redraw's push of it; a ROM object of its own)
    "TITLE_MENU": (0x3C793, False, 42, 0x2E42, "title"),
    # v1.10 Plan 5 Task 3, group autofire (iocs.asm's AUTO FIRE): the game's step counter, read only
    # (the held shot reads released in the steps whose number is AUTOFIRE_PERIOD - 1 modulo it): the
    # play loop's `addq.w #1,$4a0ca.l` at a step's end ($3DFE; v110.STEP). One name for it, GV_FRAME
    # (the pre-flight's F2: iocs.asm's, coop.asm's and demo.asm's); the swap is Task 2's SWAP. Core
    # since Task 4 (Task 3's review, the controller's ruling: read by groups autofire, demo and coop)
    "FRAME": (0x4A0CA, False, 2, 0x3DFE, "core"),
    # v1.10 Plan 5 Task 6, group demo (demo.asm Demo_Frame, Demo_Title), all read only: the attract
    # demo is the game's own DEMO.REP, played by its playback halves (v110.RECORDER_PLAYBACK); the
    # shim ends it at the recording's end and at the title after its game. The playback's two
    # pointers (v110.DEMO_STATE: the stick's, `move.l $3c22a.l, d0` at $FF6; the buttons',
    # `movea.l $3c222.l, a0` at $10D2), the recording's bounds in P-ROM (DEMO_STICK_END_PTR, the
    # stick's last byte: `move.l a0, $3c226.l` at $FAC; DEMO_BUTTONS_PTR, the buttons' lowest:
    # `move.l $3c222.l, $3c21e.l` at $10B6) and main's demo flag (v110.AUTOPLAY demo: `move.w #1,
    # $4a0a4.l` at $4028; START clears it at $3F9A, CONTINUE at $3FCE)
    "DEMO_STICK": (0x3C22A, False, 4, 0xFF6, "demo"),
    "DEMO_BUTTONS": (0x3C222, False, 4, 0x10D2, "demo"),
    "DEMO_STICK_END": (0x3C226, False, 4, 0xFAC, "demo"),
    "DEMO_BUTTONS_LO": (0x3C21E, False, 4, 0x10B6, "demo"),
    "DEMO_ON": (0x4A0A4, False, 2, 0x4028, "demo"),
    # v1.10 Plan 5 Task 8, group title (resume.asm: the ranking kept until power-off): the score table
    # (v110.SCORE_TABLE, 240 bytes; the ledger's ruling: kept in place, so the shim only sums it for
    # the preserved block's mark: read only), witnessed by the score reset's copy's destination (`pea
    # $49fb4.l` at $114A); the HUD's HI (v110.SCORE_HI, a long in the demo flag's object), written by
    # the resume from the block's copy KEEP_HI, witnessed by the play loop's raise (`move.l d0,
    # $4a0a6.l` at $2368)
    "SCORE_TABLE": (0x49FB4, False, 240, 0x114A, "title"),
    "SCORE_HI": (0x4A0A6, True, 4, 0x2368, "title"),
    # The v1.10 co-op plan's Task 2, group coop (coop.asm's pass-through: the replaced instructions'
    # operands, and Coop_Pass's share of the play loop): the bomb timer (v110.AUTOPLAY["bomb"],
    # Coop_Tail's read; read only, witnessed by B's test `or.w $59390.l, d0` at $692A), score_add (Coop_Over's
    # read; `clr.l $4a0aa.l` at $3A68, the game over's own flush) and the stage handler's counter
    # Coop_Pass clears between the fire routine and the objects' loop, as the play loop did
    # (v110.COOP["pass_cleared"]; the play loop's start `clr.w $4a0c0.l` at $3A10)
    "BOMB_TIMER": (v110.AUTOPLAY["bomb"], True, 2, 0x692A, "coop"),
    "SCORE_ADD": (v110.COOP["score"]["add"], True, 4, 0x3A68, "coop"),
    "STAGE_COUNTER": (v110.COOP["pass_cleared"], True, 2, 0x3A10, "coop"),
    # The v1.10 co-op plan's Task 4, group coop (coop.asm's two-player pass; the bomb timer and
    # score_add above written since: a respawn's cut of the other player's bomb put back, P2's hits
    # moved to P2's score_add, both in Coop_Exchange's runs): player 2's context, the runs of
    # v110.COOP["context"] Coop_Exchange swaps (shim.inc COOP_P2_*), each witnessed by an instruction
    # of the ship code -- the ship's x (`move.w $4cc9e.l, d0` at $5ED8, the shield blast's), its serial
    # (`move.w $4ccc8.l, -$56(a6)` at $69C6, the bomb's spawn), the power ($5CA8's `movea.w $9047e.l,
    # a1`), the ship's state ($5DA8's `clr.w $9048e.l`), the shield ($5DFC's `clr.w $5938a.l`), the
    # stock ($5E32's `clr.w $59392.l`), the item chain ($5E26's `clr.w $4a0b6.l`); the shots
    # (Coop_Hit's damage: `lea $4bd1e.l, a3` at $6D0E, the hit's; slots 0-$1C, one layout object;
    # slot $1D's, Coop_P2Enter's retire, the next one: `lea $4cb9e.l, a2` at $671C, the tail's; placed
    # one after the other, coop.asm checks), the free shots' count and list (Coop_Take1D: `clr.w $9048c.l` at $5D06, `lea $904a0.l, a0` at $6530), and the
    # objects' list head (Coop_Objects, read only: `movea.l $4d33c.l, a3` at $4096, the loop's own)
    "SHIP": (v110.COOP["context"][0][0], True, 8, 0x5ED8, "coop"),
    "SERIAL": (v110.COOP["context"][1][0], True, 2, 0x69C6, "coop"),
    "POWER": (v110.COOP["context"][2][0], True, 14, 0x5CA8, "coop"),
    "SHIP_STATE": (v110.COOP["context"][3][0], True, 18, 0x5DA8, "coop"),
    "SHIELD": (v110.COOP["context"][4][0], True, 6, 0x5DFC, "coop"),
    "STOCK": (v110.COOP["context"][5][0], True, 12, 0x5E32, "coop"),
    "CHAIN": (v110.COOP["context"][7][0], True, 2, 0x5E26, "coop"),
    "SHOTS": (v110.FIRE["shots"], True, 29 * v110.SLOT, 0x6D0E, "coop"),
    "SHOT_1D": (v110.FIRE["shots_last"], True, v110.SLOT, 0x671C, "coop"),
    "SHOTS_FREE": (v110.FIRE["shots_free"], True, 2, 0x5D06, "coop"),
    "FREE_LIST": (v110.COOP["shared"][2][0], True, 60, 0x6530, "coop"),
    "OBJ_HEAD": (v110.G["list_head"], False, 4, 0x4096, "coop"),
    # The v1.10 co-op plan's Task 6, group coop (coop.asm Coop_Out, Coop_Join, Coop_Item): the game
    # over flag (a player out with another in clears the one the ship's code set), P1's score (its
    # flush at its out, 0 at its buy-in), P1's next extend and extends due (a buy-in's new game's;
    # Coop_Item's read), each witnessed by the play loop's entry, which sets them for a new game
    # (`clr.w $4a0c4.l` $38B0, `clr.l $4a0ea.l` $38B6, `clr.w $4a0b2.l` $38BC, `move.l #$f4240,
    # $4a0ae.l` $38C2)
    "GAME_OVER": (v110.G["game_over"], True, 2, 0x38B0, "coop"),
    "SCORE": (v110.G["game"], True, 4, 0x38B6, "coop"),
    "EXTENDS": (0x4A0B2, True, 2, 0x38BC, "coop"),
    "EXTEND": (0x4A0AE, True, 4, 0x38C2, "coop"),
    # The v1.10 co-op plan's Task 7, group coop (coop.asm Coop_Ending: no join in the ending), both
    # read only: the stage word (v110.G stage: low nibble the stage, bit 4 the second loop; the play
    # loop's `move.w $4a0ee.l, d0` at $3A16) and the stage's phase (v110.AUTOPLAY phase, $300 from
    # the ending's start in loop 2's stage 7: `move.w #$300, $59328.l` at $DE28)
    "PLAY_STAGE": (v110.G["stage"], False, 2, 0x3A16, "coop"),
    "PHASE": (v110.AUTOPLAY["phase"], False, 2, 0xDE28, "coop"),
    # (Task 7 fix round 1: coop.asm Coop_Paused) the game's own pause's string, read only: its
    # "pause", drawn at text cell (13, 16) while the pause runs (`pea $3CE80.l` at $3B98, the pause
    # loop's push of it)
    "PAUSE_STR": (0x3CE80, False, 5, 0x3B98, "coop"),
}
# The fixed screens' views (fix-v110-menu-nameentry; the user's rulings of 2026-11-30; measured again
# in v1.10 Plan 5 Task 5, the spec's "each fixed screen takes the smallest view that keeps all its
# content clear of the bottom 8 lines the user's TV crops"): a list xsp_out builds is a fixed screen's
# (only the play loop's xsp_out2 lists follow the ship); its view is the one of the game function that
# called xsp_out -- the call's return address inside [lo, hi) -- and VIEW_FIXED (0) for any other.
# name -> (lo, hi, view, xsp_out call sites inside, HUD follows). A screen that builds no list
# (CONFIGURE, CREDITS, kakushi, the ranking the idle title shows: $11CE) keeps the list before's
# view, the title's, unless RELISTS below gives it its own.
# A view is view_for(first, last) of the screen's text rows' lines (8 y to 8 y + 7; the HUD's row 0
# and the logo not counted: the logo's hidden lines are declared), the rows as the cabinet probe reads
# them on the port (build/cabinet/probe.json; tests/tools/test_link.py test_views_are_measured); a
# screen view_for refuses (taller than 216 lines) takes the view the user's ruling names, view_for of
# its rows but the ones the ruling leaves out (tests/frames/keys.json fixfit_allow).
# docs/notes/v110-graphics.md "The fixed screens' views":
#   NAME   the name entry (the ranking: $132C, from its link.w to the rts before $22B6; called at
#          $3B16 and $3E3A; the attract demo's game over shows its table alone): text rows 1-30, 240
#          lines, which view_for refuses; rows 2-3 are empty, so at 32 (the user's ruling of
#          2026-12-08: view_for of rows 4-30, lines 32-247) rows 4-30 show -- the table, the letter
#          grid, its cursor's bracket (its bottom, row 30, on screen lines 208-215, clear of the
#          cropped lines) and END -- and the ranking's title (row 1) goes off the top, as at 24 (the
#          user's ruling of 2026-11-30, option A, which left the bracket's bottom on the cropped
#          lines). The one screen whose HUD cells follow its view (the list's PB_HUDF; text.asm
#          Text_VRow: row 1 is a HUD row, off the top with the field)
#   TITLE  the title menu ($2DAC up to $30AA, the next function): the menu's four lines on rows 20-26
#          (five on rows 18-26 where credits are counted: AUTO FIRE and FULL VIEW, 2026-12-27)
#          (exit gone, Plan 5 Task 2; the coin-op MVS's INSERT COIN, TIME and CREDIT among them;
#          CONTINUE's cursor): lines 144-215, view 0 -- the logo whole from line 8 under the HUD's
#          row 0. Its list stays on through CONTINUE
# game.inc: SCREEN_<name>_LO / _HI (P-ROM addresses), SCREEN_<name>_VIEW (view.asm View_Fixed),
# SCREEN_NAME_HUD. fixed_views() checks the sites against the program and the views, and that no
# hook or build patch lies on a site or its return (a later plan's hook would otherwise send the
# screen back to view 0 unseen); tests/tools/test_link.py test_fixed_screen_sites the bounds
# (function starts) and that every xsp_out call is classified.
VIEWS = (0, 8, 16, 24, 32)            # the views on a fix row (view.asm VIEW_MAX 32)
VIEW_SHOWN = 216                      # screen lines clear of the 8 the user's TV crops (216-223)


def view_for(first_line, last_line):
    """The smallest view of VIEWS whose shown lines (view .. view + 215) hold a screen's text lines
    first_line .. last_line (field lines), or LinkError: the screen is taller than 216 lines (that
    view would be above its first line)."""
    for view in VIEWS:
        if last_line <= view + VIEW_SHOWN - 1:
            if view > first_line:
                break
            return view
    raise LinkError("view_for: lines %d-%d do not fit in %d lines" % (first_line, last_line, VIEW_SHOWN))


def _rows(first, last):
    """Text rows first .. last -> their field lines (first line, last line)."""
    return 8 * first, 8 * last + 7


FIXED_VIEWS = {"NAME": (0x132C, 0x22B6, view_for(*_rows(4, 30)), (0x1378, 0x137A, 0x18DE, 0x1F96, 0x1F98),
                        True),
               "TITLE": (0x2DAC, 0x30AA, view_for(*_rows(18, 26)), (0x2DD8, 0x2DDA, 0x2E18, 0x3002, 0x3028),
                         False)}
XSP_OUT = 0x2CF40                     # v110.XSP_ENTRIES' xsp_out
TEXT_CLEAR = 0x2F2AA                  # the text clear (SHIM_ENTRIES TextClear)
# A screen that builds no list but needs its own view: the text clear the screen makes as it opens is
# the signal (its call site: the return address Shim_TextClear sees), and the shim builds the title's
# last list again -- its logo, TITLE_LOGO below -- at the screen's view (view.asm View_Relist, a row
# of its table each) when the list on display has another; the title's redraw clear ($2E2C: each menu
# pass after a screen it opened returns, the title's first pass too) builds it again at the title's
# view. name -> (the clear's call site, a `jsr (aN)` with aN loaded with the text clear in the same
# function, or `jsr $2F2AA.l`; the view; the HUD following it). game.inc: SCREEN_RELIST_<name>_RET
# (the return address in P-ROM), _VIEW, _HUD.
#   CONFIG   CONFIGURE ($238C; its opening clear $2396, a4 from $2390): its header (row 3) and ten
#            lines to exit on row 24 (FULL VIEW Task 2; nine to row 22 before): lines 24-199, view 0
#            (2026-11-30: 24, its rows
#            3-30; the logo's top hidden)
#   CREDITS  CREDITS ($294A; its clear $294E): rows 8-27, lines 64-223, view 8 -- the logo's top 8
#            lines under the HUD's row 0 (2026-11-30: the title's 16, the logo's top 8 lines hidden)
#   RANKING  the idle title's ranking (the clear before it, $2F90, a3 from $2DCA; the ranking $11CE,
#            then up to $100 blanks; a trigger or the stick back to the menu, its redraw at $2E2C):
#            rows 5-28, lines 40-231, view 16 (as on 2026-11-30)
#   KAKUSHI  kakushi ($29B8; its opening clear $29C2, a5 from $29BC): its header (row 2), its
#            items to exit on row 21 (Plan 5 Task 4: SAVE DEMO.REP gone) and the original's build
#            settings on rows 26-30: lines 16-247, which view_for refuses; at 16, its view of
#            2026-11-30 (the user's ruling: a debug menu), rows 29-30 (the build's last two settings)
#            stay below the screen
RELISTS = {"CONFIG": (0x2396, view_for(*_rows(3, 24)), False),
           "TITLE": (0x2E2C, FIXED_VIEWS["TITLE"][2], False),
           "CREDITS": (0x294E, view_for(*_rows(8, 27)), False),
           "RANKING": (0x2F90, view_for(*_rows(5, 28)), False),
           "KAKUSHI": (0x29C2, 16, False)}
# The title's logo, as its opening's last pass sets it ($2DEC-$2E18: 64 passes, y from $4400 down by
# y * 15 / 16 each, then xobj_set(x, y, 0, info) and xsp_out): read from the program's own
# instructions by title_logo() -> game.inc TITLE_LOGO_X / _Y / _PT / _INFO.
TITLE_LOGO_AT = 0x2DEC


def title_logo(img):
    """The title's logo as its opening's last pass sets it (TITLE_LOGO_AT): {x, y, pt, info}, from
    the loop's instructions (checked by their mnemonics), or LinkError."""
    want = ["moveq", "move.w", "movea.w", "movea.w", "ext.l", "move.l", "lsl.l", "sub.l", "bpl.b",
            "moveq", "add.l", "asr.l", "move.w", "move.w", "clr.w", "move.w", "jsr", "jsr", "subq.w",
            "bne.b"]
    ins = []
    for i in _md.disasm(bytes(img[TITLE_LOGO_AT:TITLE_LOGO_AT + 0x40]), TITLE_LOGO_AT):
        ins.append(i)
        if len(ins) == len(want):
            break
    got = [i.mnemonic for i in ins]
    if got != want or ins[16].op_str != "$%x.l" % 0x2CA5E or ins[6].op_str != "#$4, d1" or \
            ins[11].op_str != "#$4, d1" or ins[0].op_str.split(", ")[1] != "d7":
        raise LinkError("title logo: $%X is not the opening's loop" % TITLE_LOGO_AT)
    num = lambda op: int(op.split(", ")[0].lstrip("#$"), 16)
    n, y, x, info = num(ins[0].op_str), num(ins[1].op_str), num(ins[2].op_str), num(ins[3].op_str)
    for _ in range(n):
        t = y * 15
        y = (t + (15 if t < 0 else 0)) >> 4
    return {"x": x, "y": y & 0xFFFF, "pt": 0, "info": info}


def _sweep(img, lo, hi):
    """The instructions of [lo, hi) in a linear sweep, a word that does not decode (a jump table's
    data) stepped over."""
    a = lo
    while a < hi:
        n = a
        for i in _md.disasm(bytes(img[a:hi]), a):
            yield i
            n = i.address + i.size
        a = n + 2                                # (the word at n did not decode, or n is hi)


def fixed_views(img, fixed=None, relists=None, patched=()):
    """FIXED_VIEWS and RELISTS checked against the program (base 0): the ranges apart, each view on
    a fix row (0-32, a multiple of 8), each listed site a jsr inside its range to xsp_out ($2CF40.l,
    or through a register a lea of $2CF40 in the range loads), each relist site a call of the text
    clear; no patched range (`patched`: (lo, hi) of every code table's site link() links -- build,
    title, game and I/O code, the hooks) over a site, its return address, or the instruction that
    loads its call register. {name: (lo, hi, view, hud)} and {name: (return address, view)}, or LinkError."""
    fixed = FIXED_VIEWS if fixed is None else fixed
    relists = (RELISTS if fixed is FIXED_VIEWS else {}) if relists is None else relists
    out = {}
    spans = sorted((v[0], v[1]) for v in fixed.values())
    if any(a[1] > b[0] for a, b in zip(spans, spans[1:])):
        raise LinkError("fixed views: ranges overlap")

    def guard(name, at, size):
        """name: "fixed view <screen>" or "relist <screen>" (the error names it)."""
        for lo, hi in patched:
            if lo < at + size + 2 and at < hi:      # (the call and its return address's word)
                raise LinkError("%s: a patch at $%X-$%X lies on its site $%X" % (
                    name, lo, hi, at))

    def calls_to(lo, hi, target):
        """jsr sites in [lo, hi) calling `target`: absolute, or through a register a lea of it in
        the range loads (the last load before the site): {site: (size, the load's address and
        size, or None)}."""
        held, sites = {}, {}
        for i in _sweep(img, lo, hi):
            ops = i.op_str.split(", ")
            if i.mnemonic in ("lea.l", "movea.l", "movea.w", "move.l") and len(ops) == 2 and \
                    ops[1].startswith("a") and len(ops[1]) == 2:
                held.pop(ops[1], None)
                if i.mnemonic == "lea.l" and ops[0] == "$%x.l" % target:
                    held[ops[1]] = (i.address, i.size)
            if i.mnemonic == "jsr" and i.op_str == "$%x.l" % target:
                sites[i.address] = (i.size, None)
            elif i.mnemonic == "jsr" and i.op_str.strip("()") in held:
                sites[i.address] = (i.size, held[i.op_str.strip("()")])
        return sites

    def guard_call(name, at, call):
        guard(name, at, call[0])
        if call[1]:                                 # the instruction loading the call register
            guard(name, call[1][0], call[1][1] - 2)
    for name, (lo, hi, view, sites, hud) in sorted(fixed.items()):
        if not 0 <= view <= 32 or view % 8:
            raise LinkError("fixed view %s: %d is not a view on a fix row (0-32, a multiple of 8)" % (
                name, view))
        calls = calls_to(lo, hi, XSP_OUT)
        for at in sites:
            if at not in calls:
                raise LinkError("fixed view %s: $%X is not a call of xsp_out in the range" % (name, at))
            guard_call("fixed view " + name, at, calls[at])
        out[name] = (lo, hi, view, bool(hud))
    rel = {}
    for name, (at, view, hud) in sorted(relists.items()):
        if not 0 <= view <= 32 or view % 8:
            raise LinkError("relist %s: %d is not a view on a fix row" % (name, view))
        lo = max([v[0] for v in fixed.values() if v[0] <= at] + [at - 0x400])
        calls = calls_to(lo, at + 8, TEXT_CLEAR)
        if at not in calls:
            raise LinkError("relist %s: $%X is not a call of the text clear" % (name, at))
        guard_call("relist " + name, at, calls[at])
        rel[name] = (at + calls[at][0], view, bool(hud))
    return out, rel


REGS = ["d%d" % i for i in range(8)] + ["a%d" % i for i in range(7)]
# ROM objects the game reloads from a file after the resume point (layout rule 5, "reloaded file
# data"): object start -> (file under the game folder, file offset, how the game reads it). link.py
# fills each with the bytes the game's fread stores there, min(object size, file size - offset) from
# the offset; the rest keeps its snapshot value. None in v1.10: no _OPEN is reachable after the
# resume (v0.10 had its game-start loader's three).
FILE_RELOADS = {}

# Sound (Plan 4, group sound; v1.10's since Task 6): the cue table and the tune table, each as
# (base-0 offset, witness_pc) -- witness_pc an instruction of the game that holds a relocation to the
# table (the link checks it, as SHIM_VARS' witnesses: a wrong address fails; the table's digest,
# TABLE_SHA1["sound"], is over the two witness instructions' bytes): se_play's `lea $8301A,a3`
# ($3528) and bgm_play's `lea $8401E,a3` ($35C8) -- and the tunes by tune index, the BGM numbers
# in v110.TUNES' order (tools/mksound.py's SND_TUNE_<i>, SND_CMD_PLAY + i); game.inc gets their
# P-ROM values (sound_equates: SND_CUE_TABLE, SND_TUNE_PTR_<i>, SND_TUNE_PTRS).
SOUND = {"cue_table": (v110.SOUND["cue_table"], 0x3528),
         "tune_table": (v110.SOUND["tune_table"], 0x35C8),
         "tune_size": v110.SOUND["tune_size"], "tunes": [n for n, _ in v110.TUNES]}
SOUND_TABLES = ("cue_table", "tune_table")      # SOUND's (offset, witness_pc) entries

# The hook groups: each later plan switches its group back on with v1.10's sites (make link
# GROUPS=a,b; the shim's GRP_<name>)
GROUPS = ("title", "demo", "coop", "presentation", "autofire", "kakushi", "sound")
# The groups whose tables still hold v0.10's sites or addresses: link() refuses to switch one on.
# A later plan removes its group from here once its entries are v1.10's (v1.10 Plan 3 Task 10:
# presentation's; Plan 4 Task 6: sound's, SOUND's witnesses and digest and the BlankWait entry; Plan
# 5 Task 2: title's, TITLE_CODE's wrap, TITLE_HOOKS' Title_Hook, the settings' SHIM_VARS; Task 3:
# autofire's, CONFIGURE's edits and rows, Config_Hook's sites; Task 4: kakushi's, its gate's and its
# menu's edits and Title_Hook's two sites there; Task 6: demo's, its five SHIM_VARS; the v1.10 co-op
# plan's Task 2: coop's, GAME_HOOKS and GAME_CODE at v110.COOP's sites, its three SHIM_VARS). None is
# left: the set stays for a table a later plan brings back with v0.10's sites.)
V010_GROUPS = frozenset(GROUPS) - {"presentation", "sound", "title", "autofire", "kakushi", "demo",
                                   "coop"}
# TITLE_CODE's entries of groups autofire (CONFIGURE, its rows among them: Task 3) and kakushi (its
# gate and menu: Task 4; v1.10 Plan 5 Task 2 removed v0.10's, the pre-flight's F1)
_AUTOFIRE_CODE = tuple(sorted(_CONFIG_CODE)) + tuple(sorted(CONFIG_ROWS))
_KAKUSHI_CODE = tuple(sorted(_KAKUSHI_EDITS))
# Every hook table entry's group: {table: {key: group}} (link()'s table kinds, and config_rows for
# CONFIG_ROWS, whose entries are TITLE_CODE's too); a key missing from a table given to link()
# directly is "core" (link()'s tags)
GROUP_OF = {
    "title_code": {at: "kakushi" if at in _KAKUSHI_CODE else
                   "autofire" if at in _AUTOFIRE_CODE else "title" for at in TITLE_CODE},
    "config_rows": {at: "autofire" for at in CONFIG_ROWS},
    "title_hook": {at: "autofire" if v[1] == "Config_Hook" else
                   "kakushi" if at in _KAKUSHI_HOOKS else "title" for at, v in TITLE_HOOKS.items()},
    "game_hook": {at: "coop" for at in GAME_HOOKS},
    "game_code": {at: "coop" for at in GAME_CODE},
    "shim_entries": {n: v[1] for n, v in SHIM_ENTRIES.items()},
    "shim_vars": {n: v[4] for n, v in SHIM_VARS.items()},
    "sound": {k: "sound" for k in SOUND},
}

_md = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_BIG_ENDIAN | capstone.CS_MODE_M68K_000)
_md.detail = True


class LinkError(Exception):
    pass


def _h(v):
    return ("-$%X" % -v) if v < 0 else "$%X" % v


# ------------------------------------------------------------------------- the tables' bytes

HOOK_KINDS = ("title_hook", "game_hook")       # at -> (size, label, why); the others (new, why)


def _pieces(new):
    return (new,) if isinstance(new, str) else tuple(new)


def _piece_len(p):
    return p.n if isinstance(p, Orig) else 4 if isinstance(p, (Addr, Sym)) else len(p) // 2


def new_bytes(new, text, addr=None, sym=None):
    """A code table's new bytes: its hex pieces, its Orig pieces copied from `text` (the user's
    program, base 0); an Addr piece as addr(orig), a Sym piece as sym(name) (4 bytes each)."""
    out = b""
    for p in _pieces(new):
        if isinstance(p, Orig):
            if p.at < 0 or p.n <= 0 or p.at + p.n > len(text):
                raise LinkError("Orig($%X, %d) is not inside the text" % (p.at, p.n))
            out += bytes(text[p.at:p.at + p.n])
        elif isinstance(p, (Addr, Sym)):
            f = addr if isinstance(p, Addr) else sym
            if f is None:
                raise LinkError("%r: no address for it here" % (p,))
            out += struct.pack(">I", f(p[0]) & 0xFFFFFFFF)
        else:
            out += bytes.fromhex(p)
    return out


def insn_size(img, at):
    """The size of the instruction at `at` in `img` (capstone), or LinkError."""
    i = next(_md.disasm(bytes(img[at:at + 10]), at), None)
    if i is None:
        raise LinkError("no instruction at $%X" % at)
    return i.size


def witness_reloc(img, relocs, at, offset):
    """True when the instruction at `at` holds a relocation whose value is `offset` (base-0)."""
    n = insn_size(img, at)
    return any(r in relocs and struct.unpack_from(">I", img, r)[0] == offset
               for r in range(at + 2, at + n - 3))


def digest_sites(table, kind, stubs=None, img=None):
    """{at: size} a table's digest covers: its edit sites and its Orig pieces' sources (one entry
    per address: a source at a site's own address is covered by the larger of the two); `stubs`
    (BUILD_STUBS) adds its Orig pieces' sources. shim_entries: each entry's 6 bytes; shim_vars:
    each witness instruction (its size decoded from `img`)."""
    sites = {}
    if kind == "shim_entries":
        return {v[0]: v[2] if len(v) > 2 else 6 for v in table.values()}
    if kind == "shim_vars":
        return {v[3]: insn_size(img, v[3]) for v in table.values()}
    if kind == "sound":
        return {table[k][1]: insn_size(img, table[k][1]) for k in SOUND_TABLES if k in table}

    def add(at, n):
        sites[at] = max(sites.get(at, 0), n)

    def size(new):
        for p in _pieces(new):
            if isinstance(p, Orig):
                add(p.at, p.n)
        return sum(_piece_len(p) for p in _pieces(new))
    for at, v in table.items():
        if kind in HOOK_KINDS:
            add(at, v[0])
            continue
        add(at, size(v[0]))
    for v in (stubs or {}).values():
        size(v[0])
    return sites


def site_digest(sites, text):
    """SHA1 of each site's (address, size, bytes) in `text`, in address order."""
    h = hashlib.sha1()
    for at in sorted(sites):
        n = sites[at]
        h.update(struct.pack(">IH", at, n) + bytes(text[at:at + n]))
    return h.hexdigest()


def split_ours(new, text, minimum=3):
    """One literal as pieces: the runs of `minimum` bytes or more found anywhere in `text` (the
    longest at each point) become Orig pieces, the rest stays hex; no hex piece then holds
    `minimum` bytes in a row that `text` has (R-Type Plus's mkpatch.program_ops, one literal)."""
    index = {}
    for k in range(len(text) - minimum + 1):
        index.setdefault(bytes(text[k:k + minimum]), []).append(k)
    out, lit, i, j = [], 0, 0, len(new)
    while i < j:
        best = (0, 0)
        if j - i >= minimum:
            for p in index.get(bytes(new[i:i + minimum]), [])[:256]:
                n = minimum
                while i + n < j and p + n < len(text) and text[p + n] == new[i + n]:
                    n += 1
                if n > best[0]:
                    best = (n, p)
        if best[0]:
            if lit < i:
                out.append(bytes(new[lit:i]).hex())
            out.append(Orig(best[1], best[0]))
            i += best[0]
            lit = i
        else:
            i += 1
    if lit < j:
        out.append(bytes(new[lit:j]).hex())
    return tuple(out)


def table_digests(img, tables):
    """{kind: site_digest} of `tables` ({kind: table}) over the program `img` (build_code's with
    BUILD_STUBS' Orig sources)."""
    return {kind: site_digest(digest_sites(t, kind, BUILD_STUBS if kind == "build_code" else None,
                                           img), img) for kind, t in tables.items()}


# Pointer words whose target the code only uses with a displacement that lands in another object:
# {pointer word: (that object's address, the displacement back to the target, why)}. The word maps
# to the object's Neo Geo address plus the displacement, so target + displacement lands in it there
# too (layout places the sentinel's own bytes apart: untouched, ROM). v1.10 Plan 2 Task 4: the
# tripwire caught ALLOC's tail->next store landing in ROM.
POINTER_BIAS = {
    0x404E: (0x4D33C, -0x1E, "the object list's tail starts at the sentinel $4D31E ($404C: move.l "
             "#$4D31E,$5931E), whose next field (+$1E) is the head $4D33C: ALLOC ($40F4) and FREE "
             "($414E) write tail->next, nothing touches the sentinel's other bytes"),
}


class Mapper:
    """Original (base-0) address -> Neo Geo address, through layout.json's objects."""

    def __init__(self, lay):
        self.objs = sorted(lay["objects"], key=lambda o: o["start"])
        self.starts = [o["start"] for o in self.objs]
        self.ends = {o["start"] + o["size"]: o for o in self.objs if o["size"]}
        self.dead = lay["shim_dead"]
        self.dead_size = lay["shim_dead_size"]
        self.end_ptrs = {e["pointer"]: e for e in lay.get("end_pointers", ())}

    def object_at(self, t):
        i = bisect_right(self.starts, t) - 1
        if i >= 0 and t < self.objs[i]["start"] + self.objs[i]["size"]:
            return self.objs[i]
        return None

    def _addr(self, o, off):
        if o["home"] in ("rom", "ram", "stack"):
            return o["addr"] + off, False
        if o["home"] in ("shim", "drop"):
            return self.dead + (off if o["size"] <= self.dead_size else 0), True
        raise LinkError("object %s has home %r" % (_h(o["start"]), o["home"]))

    def map(self, t, ptr=None):
        """(Neo Geo address, info) for target `t`; `ptr` is the pointer word's own offset (for
        layout's end_pointers)."""
        if ptr is not None and ptr in self.end_ptrs:
            e = self.end_ptrs[ptr]
            return e["map_to"], {"how": "end pointer (%s)" % "/".join(e.get("tag", [])),
                                 "dead": False, "object": None, "home": None}
        o = self.object_at(t)
        how = "in"
        if o is None:
            o = self.ends.get(t)
            how = "end of"
            if o is None:
                raise LinkError("address %s is in no object" % _h(t))
        a, dead = self._addr(o, t - o["start"])
        return a, {"how": how, "dead": dead, "object": o["start"], "home": o["home"]}


def fold_io(addrs):
    """{I/O address: access size} -> ({address: shadow address}, clusters). Addresses closer
    than IO_CLUSTER_GAP form a cluster placed whole (from an even start: parity kept)."""
    clusters = []
    for a in sorted(addrs):
        if not IO_LO <= a < IO_HI:
            raise LinkError("$%X is not an I/O address" % a)
        end = a + addrs[a]
        if clusters and a - clusters[-1][1] < IO_CLUSTER_GAP:
            clusters[-1][1] = max(clusters[-1][1], end)
            clusters[-1][2].append(a)
        else:
            clusters.append([a & ~1, end, [a]])
    fold, out, cur = {}, [], 0
    for lo, hi, members in clusters:
        hi += hi & 1
        for a in members:
            fold[a] = IO_SHADOW + cur + (a - lo)
        out.append({"lo": lo, "hi": hi, "shadow": IO_SHADOW + cur, "addrs": members})
        cur += hi - lo
    if cur > IO_SHADOW_SIZE:
        raise LinkError("I/O operands need %d bytes of shadow, %d available: %s" % (
            cur, IO_SHADOW_SIZE, ", ".join("$%X-$%X" % (c["lo"], c["hi"]) for c in out)))
    return fold, out


def _dis(b, at=0):
    try:
        return list(_md.disasm(bytes(b), at))
    except capstone.CsError:
        return []


def _sizes(b, at=0):
    """The sizes of the instructions `b` holds from its start, decoded with room past its end (a
    truncated instruction shows its whole size, capstone's own count stops at the bytes given)."""
    out, pos = [], 0
    while pos < len(b):
        ins = _dis(bytes(b[pos:]) + bytes(10), at + pos)
        if not ins:
            break
        out.append(ins[0].size)
        pos += ins[0].size
    return out


def pcrel_stub(insn, new):
    """The stub for PC-relative instruction bytes `insn` (d16(PC) source operand) reading the
    absolute long `new` instead: the instruction with mode 7/2 turned into 7/1, then rts."""
    ins = _dis(insn[:10])
    if not ins or ins[0].size != len(insn):
        raise LinkError("cannot decode %s" % insn.hex())
    i = ins[0]
    text = ("%s %s" % (i.mnemonic, i.op_str)).strip()
    op = struct.unpack_from(">H", insn)[0]
    if op & 0x3F != 0x3A:
        raise LinkError("%s: not a d16(pc) source operand" % text)
    if re.search(r"\b(a7|sp)\b", i.op_str) or i.mnemonic.split(".")[0] in (
            "pea", "jmp", "jsr", "bsr", "bra", "rtd", "rts", "rte", "link", "unlk"):
        raise LinkError("%s: stack-relative or flow control (jsr to a stub would change it)" % text)
    stub = struct.pack(">HI", (op & ~0x3F) | 0x39, new) + bytes(insn[4:]) + struct.pack(">H", RTS)
    want = re.sub(r"\$[0-9a-f]+\(pc\)", "$%x.l" % new, text)
    got = _dis(stub)
    if len(got) != 2 or got[0].size != len(stub) - 2 or got[1].mnemonic != "rts" or \
            ("%s %s" % (got[0].mnemonic, got[0].op_str)).strip() != want:
        raise LinkError("%s: the absolute form does not decode the same (%s)" % (
            text, ", ".join("%s %s" % (g.mnemonic, g.op_str) for g in got)))
    return stub


def io_operands(code, at):
    """The absolute long I/O operands of the instruction `code` (bytes from `at`):
    ([(offset from the instruction start, address)], text, size); none for register forms."""
    ins = _dis(code[:10], at)
    if not ins:
        raise LinkError("cannot decode the I/O instruction at $%X" % at)
    i = ins[0]
    vals = []
    for o in i.operands:
        if o.type == capstone.m68k.M68K_OP_MEM and \
                o.address_mode == capstone.m68k.M68K_AM_ABSOLUTE_DATA_LONG:
            v = o.imm & 0xFFFFFFFF
            if IO_LO <= v < IO_HI:
                vals.append(v)
    found = [(k, struct.unpack_from(">I", code, k)[0]) for k in range(2, i.size - 3, 2)
             if IO_LO <= struct.unpack_from(">I", code, k)[0] < IO_HI]
    if sorted(v for _, v in found) != sorted(vals):
        raise LinkError("I/O operands at $%X (%s %s): not found uniquely" % (
            at, i.mnemonic, i.op_str))
    return found, ("%s %s" % (i.mnemonic, i.op_str)).strip(), i.size


def _even(v):
    return v + (v & 1)


def imm_operand(code, at, value):
    """Offset (from the instruction start) of the long immediate/absolute `value` in the
    instruction `code` at `at`; LinkError unless found exactly once."""
    ins = _dis(code[:10], at)
    if not ins:
        raise LinkError("cannot decode the instruction at $%X" % at)
    i = ins[0]
    found = [k for k in range(2, i.size - 3, 2) if struct.unpack_from(">I", code, k)[0] == value]
    if len(found) != 1:
        raise LinkError("$%X (%s %s): $%X not found once" % (at, i.mnemonic, i.op_str, value))
    return found[0], ("%s %s" % (i.mnemonic, i.op_str)).strip()


def shadow_of(clusters, a):
    """The shadow address of I/O address `a` inside a folded cluster, else None."""
    for c in clusters:
        if c["lo"] <= a < c["hi"]:
            return c["shadow"] + (a - c["lo"])
    return None


def iosh_image(clusters, io_final):
    """The shadow's starting bytes: each folded register's value at the resume point."""
    size = sum(c["hi"] - c["lo"] for c in clusters)
    img = bytearray(_even(size))
    for w in io_final or ():
        for k in range(w["size"]):
            sh = shadow_of(clusters, w["addr"] + k)
            if sh is not None:
                img[sh - IO_SHADOW] = (w["value"] >> (8 * (w["size"] - 1 - k))) & 0xFF
    return bytes(img)


DOS_OPEN = 0xFF3D


def reachable(img, meta, snap, mem, inv):
    """Instructions that can run once main resumes: the same set tools/layout.py places by (the
    port's walk, its cuts never entered)."""
    return layout._reachable_after_resume(img, meta, snap, mem, inv, stop=tuple(layout.CUTS),
                                          port=True)


def build_text(img, build_code, text):
    """The text as BUILD_CODE's patches make it, base 0 (for the port's walk): each site's new
    bytes, an Addr piece as its original offset; a site with a Sym piece (a jump to a build stub)
    keeps its bytes, as the stub runs them and jumps back (DEBRIS_STUB: its refused branch calls
    the random routine, which the spawner's own bytes after it call too)."""
    out = bytearray(img[:text])
    for at, (new, _) in build_code.items():
        if any(isinstance(p, Sym) for p in _pieces(new)):
            continue
        b = new_bytes(new, img, addr=lambda t: t)
        out[at:at + len(b)] = b
    return bytes(out) + bytes(img[text:])


def reachable_patched(img, meta, snap, mem, inv, build_code):
    """Instructions that can run once main resumes in the text the build patches make
    (build_text): layout's port walk over it, never entering an illegal instruction (a trap:
    exit's cuts)."""
    patched = build_text(img, build_code, meta["text"])
    stop = {at for at in build_code
            if struct.unpack_from(">H", patched, at)[0] == ILLEGAL}
    return layout._reachable_after_resume(patched, meta, snap, mem, inv, stop=tuple(sorted(stop)),
                                          port=True)


def files_after_resume(img, meta, snap, mem, inv, game_dir):
    """[(NAME, bytes)]: the files named by strings that code reachable after the resume point
    references (lea/pea/move.l # operands), resolved on the disk as Human68k would (relative to
    the game folder); none when no DOS _OPEN is reachable (v1.10: the saves are cut). NAME is the
    path relative to the game folder, upper case, backslashes."""
    import x68k_hle
    out = {}
    text = meta["text"]
    reach = reachable(img, meta, snap, mem, inv)
    if not any(e["call"] == DOS_OPEN and e["at"] in reach for e in inv.get("dos", ())):
        return []
    for pc in sorted(reach):
        ins = _dis(img[pc:pc + 10], pc)
        if not ins or ins[0].mnemonic.split(".")[0] not in ("lea", "pea", "move", "movea"):
            continue
        for h in re.findall(r"\$([0-9a-f]+)", ins[0].op_str):
            t = int(h, 16)
            if not 0 <= t < text + meta["data"]:
                continue
            raw = bytes(img[t:t + 128]).split(b"\0")[0]
            if not 4 <= len(raw) < 128 or b"." not in raw or not all(32 < c < 127 for c in raw):
                continue
            path = x68k_hle.resolve(game_dir, raw)
            if path is None:
                continue
            name = os.path.relpath(path, game_dir).replace(os.sep, "\\").upper()
            with open(path, "rb") as f:
                out[name] = f.read()
    return sorted(out.items())


def game_file(game_dir, name):
    """The bytes of the game folder's file `name` (a Human68k path relative to it, any case)."""
    import x68k_hle
    path = x68k_hle.resolve(game_dir, name.encode("ascii"))
    if path is None:
        raise LinkError("no file %s under %s" % (name, game_dir))
    with open(path, "rb") as f:
        return f.read()


def romfiles_bin(files, at):
    """The ROM file table placed at `at`: count.w, then per file name.l, data.l, size.l (Neo
    Geo addresses), then the names (C strings), then the data (each from an even address)."""
    head = 2 + 12 * len(files)
    names = b"".join(n.encode("ascii") + b"\0" for n, _ in files)
    pos_names = at + head
    pos_data = _even(pos_names + len(names))
    table, blob = bytearray(struct.pack(">H", len(files))), bytearray()
    na = pos_names
    for n, data in files:
        table += struct.pack(">III", na, pos_data + len(blob), len(data))
        na += len(n) + 1
        blob += data + b"\0" * (len(data) & 1)
    out = table + names
    out += b"\0" * (pos_data - at - len(out))
    return bytes(out + blob)


def in_game_text(at, n, text, xsp_text):
    """[at, at + n) lies in the text and outside XSP's code (dead on the Neo Geo)."""
    return 0 <= at and at + n <= text and not (at < xsp_text[1] and xsp_text[0] < at + n)


def parse_groups(arg):
    """--groups "a,b" -> ("a", "b"); a name not in GROUPS fails."""
    out = tuple(g.strip() for g in arg.split(",") if g.strip())
    bad = [g for g in out if g not in GROUPS]
    if bad:
        raise LinkError("unknown hook group(s) %s (GROUPS: %s)" % (", ".join(bad),
                                                                   ", ".join(GROUPS)))
    return out


def ram_runs(image, dest, gap=RAM_RUN_GAP, keep=None):
    """The RAM image `image` (placed at `dest`) as runs: (blob, [(address, size)]). Zero spans of
    `gap` bytes or more are left out; each run starts at an even offset and has an even size. The
    blob: count.w, then address.l, size.l per run, then the runs' bytes one after the other.
    `keep` (lo, hi): addresses, both even, inside the image: those bytes are cut out of the runs
    around them and placed last, a run of their own, whole (v1.10 Plan 5 Task 8: the score table,
    which a kept ranking's resume leaves out of its clear and its copy)."""
    k0 = k1 = None
    if keep is not None:
        k0, k1 = keep[0] - dest, keep[1] - dest
        if k0 & 1 or k1 & 1 or not 0 <= k0 < k1 <= len(image):
            raise LinkError("the kept range $%X-$%X: not even, or not inside the RAM image" % keep)
    runs = []
    for i, b in enumerate(image):
        if not b or (k0 is not None and k0 <= i < k1):
            continue
        if runs and i - runs[-1][1] < gap and not (k0 is not None and runs[-1][1] <= k0 <= i):
            runs[-1][1] = i + 1
        else:
            runs.append([i, i + 1])
    if k0 is not None:
        runs.append([k0, k1])
    out, head, data = [], [], b""
    for lo, hi in runs:
        lo, hi = lo & ~1, hi + (hi & 1)
        out.append((dest + lo, hi - lo))
        head.append(struct.pack(">II", dest + lo, hi - lo))
        data += bytes(image[lo:hi]).ljust(hi - lo, b"\0")
    if len(out) > 0xFFFF:
        raise LinkError("%d RAM image runs: more than a count word holds" % len(out))
    return struct.pack(">H", len(out)) + b"".join(head) + data, out


def link(img, meta, snap, mem, below, lay, inv, xsp_text=XSP_TEXT, game_dir=None,
         io_ptr_shadow=None, io_redirect=None, bgtext=None, shim_entries=None, shim_vars=None,
         io_code=None, sound=None, title_code=None, title_hooks=None, game_hooks=None,
         game_code=None, digests=TABLE_SHA1, xsp_names=None, groups=(), tags=None,
         v010_groups=V010_GROUPS, build_code=None, build_stubs=None, fixed=None):
    """Everything link.py produces, in memory (see the module docstring). The bytes come from
    the snapshot (memory.bin holds the text as the start-up left it); `img` (sz2.bin) is the
    program the tables' sites are checked in (`digests`: {kind: SHA1}, TABLE_SHA1's) and their
    Orig pieces copied from. `groups`: the hook groups linked (GROUPS; none by default). A table
    left None is the module's, its entries' groups GROUP_OF's; a table given takes its entries'
    groups from `tags` ({kind: {key: group}}), an entry without one being core. `xsp_names`: the
    names of the XSP entries XSP 1.99 has none for (v110.XSP_PORT_NAMES). `v010_groups`: the
    groups refused (V010_GROUPS: their tables are still v0.10's). `build_code`, `build_stubs`:
    the build's own patches (BUILD_CODE, BUILD_STUBS: core)."""
    text = meta["text"]
    if len(img) < text:
        raise LinkError("sz2.bin is shorter than its text")
    relocs = set(meta["relocs"])
    xsp_names = v110.XSP_PORT_NAMES if xsp_names is None else xsp_names
    on = set(parse_groups(",".join(groups))) | {"core"}
    old = sorted(on & set(v010_groups))
    if old:
        raise LinkError("hook group(s) %s: the tables still hold v0.10's sites (V010_GROUPS); "
                        "re-point them to v1.10 first" % ", ".join(old))
    tags = {} if tags is None else tags
    build_code = BUILD_CODE if build_code is None else build_code
    build_stubs = BUILD_STUBS if build_stubs is None else build_stubs
    io_ptr_shadow = IO_PTR_SHADOW if io_ptr_shadow is None else io_ptr_shadow
    io_redirect = IO_REDIRECT if io_redirect is None else io_redirect
    # each hook table: (all its entries, the linked ones, {key: group})
    tabs = {}
    for kind, given, module in (
            ("io_code", io_code, IO_CODE), ("title_code", title_code, TITLE_CODE),
            ("title_hook", title_hooks, TITLE_HOOKS), ("game_hook", game_hooks, GAME_HOOKS),
            ("game_code", game_code, GAME_CODE), ("shim_entries", shim_entries, SHIM_ENTRIES),
            ("shim_vars", shim_vars, SHIM_VARS), ("sound", sound, SOUND)):
        full, t = (module, GROUP_OF.get(kind, {})) if given is None else (given, tags.get(kind, {}))
        tabs[kind] = (full, {k: v for k, v in full.items() if t.get(k, "core") in on}, t)

    def grp(kind, key):
        return tabs[kind][2].get(key, "core")
    io_code, title_code, title_hooks, game_hooks, game_code, shim_entries, shim_vars, sound = (
        tabs[k][1] for k in ("io_code", "title_code", "title_hook", "game_hook", "game_code",
                             "shim_entries", "shim_vars", "sound"))
    # the tables' sites hold the tested bytes (one SHA1 a table: see the module docstring); a
    # table none of whose entries is linked (its groups off) is not checked, one with any linked
    # entry is checked whole
    for kind in ("io_code", "title_code", "title_hook", "game_hook", "game_code", "shim_entries",
                 "shim_vars", "sound"):
        table, linked, _ = tabs[kind]
        if table and not linked:
            continue
        if kind == "sound" and not table:
            continue                            # (no sound given: nothing to check)
        sites = digest_sites(table, kind, img=img)
        got, want = site_digest(sites, img), digests.get(kind)
        if got != want:
            raise LinkError("%s: the bytes at its %d sites are not the tested ones (SHA1 %s, "
                            "expected %s): a site or size changed, or not this disk" % (
                                kind, len(sites), got, want))
        if kind == "shim_vars":
            for name, v in sorted(table.items()):
                if not witness_reloc(img, relocs, v[3], v[0]):
                    raise LinkError("shim_vars: %s's witness $%X holds no relocation to $%X" % (
                        name, v[3], v[0]))
        if kind == "sound":
            for name in SOUND_TABLES:
                off, wit = table[name]
                if not witness_reloc(img, relocs, wit, off):
                    raise LinkError("sound: %s's witness $%X holds no relocation to $%X" % (
                        name, wit, off))
    sites = digest_sites(build_code, "build_code", build_stubs)
    got, want = site_digest(sites, img), digests.get("build_code")
    if got != want:
        raise LinkError("build_code: the bytes at its %d sites are not the tested ones (SHA1 %s, "
                        "expected %s): a site or size changed, or not this disk" % (
                            len(sites), got, want))
    for k, why in sorted(lay.get("cuts", {}).get("functions", {}).items()):
        if int(k.lstrip("$"), 16) not in build_code:
            raise LinkError("layout's cut %s (%s): no build_code site at its entry" % (k, why))
    prog = bytes(img[:text])
    mp = Mapper(lay)
    if lay["game_rom"] != GAME_ROM:
        raise LinkError("layout's game_rom is $%X" % lay["game_rom"])
    rom_end = lay["rom_end"]
    game = bytearray(b"\xFF" * (rom_end - GAME_ROM))
    game[0:text] = mem[0:text]
    ram_used = lay["ram_used"]
    ramimage = bytearray(ram_used + (ram_used & 1))
    blo = snap["layout"]["below_base_bin"][0]

    def src(start, n):
        if start >= 0:
            if start + n > len(mem):
                raise LinkError("object %s past memory.bin" % _h(start))
            return mem[start:start + n]
        if start + n > 0 or start < blo:
            raise LinkError("object %s crosses the base" % _h(start))
        return below[start - blo:start - blo + n]

    ram_table = []
    for o in mp.objs:
        if o["region"] == "text" and o["home"] == "rom" and o["addr"] != GAME_ROM + o["start"]:
            raise LinkError("text ROM object %s at $%X, not in place at $%X" % (
                _h(o["start"]), o["addr"], GAME_ROM + o["start"]))
        if o["home"] == "rom" and o["region"] != "text":
            a = o["addr"] - GAME_ROM
            if a < text or a + o["size"] > lay["shim_dead"] - GAME_ROM:
                raise LinkError("ROM object %s at $%X outside the ROM objects' area" % (
                    _h(o["start"]), o["addr"]))
            game[a:a + o["size"]] = src(o["start"], o["size"])
        elif o["home"] == "ram":
            a = o["addr"] - RAM_LO
            if a < 0 or a + o["size"] > ram_used:
                raise LinkError("RAM object %s at $%X outside the RAM used" % (
                    _h(o["start"]), o["addr"]))
            ramimage[a:a + o["size"]] = src(o["start"], o["size"])
            ram_table.append({"start": o["start"], "size": o["size"], "addr": o["addr"],
                              "area": o.get("area")})
    sd = lay["shim_dead"] - GAME_ROM
    game[sd:sd + lay["shim_dead_size"]] = b"\xFF" * lay["shim_dead_size"]

    # ROM objects the game reloads from files: the bytes its freads store (FILE_RELOADS)
    reloads = []
    for o in mp.objs:
        if o["home"] != "rom" or not o.get("why", "").startswith("rule 5: reloaded file"):
            continue
        if o["start"] not in FILE_RELOADS:
            raise LinkError("ROM object %s holds reloaded file data: no FILE_RELOADS entry" %
                            _h(o["start"]))
        if game_dir is None:
            continue
        name, off, _ = FILE_RELOADS[o["start"]]
        data = game_file(game_dir, name)[off:off + o["size"]]
        if not data:
            raise LinkError("%s has no bytes at offset %d" % (name, off))
        a = o["addr"] - GAME_ROM
        game[a:a + len(data)] = data
        reloads.append({"object": o["start"], "addr": o["addr"], "file": name, "offset": off,
                        "size": len(data)})

    # the stack: sp .. the original's top, at the same distance below the Neo Geo stack top
    st = lay["stack"]
    sp, otop = snap["sp"], st["orig"][1]
    sobj = mp.object_at(sp)
    if sobj is None or sobj["home"] != "stack" or sobj["start"] + sobj["size"] != otop:
        raise LinkError("sp %s is not in the stack object" % _h(sp))
    new_sp = st["top"] - (otop - sp)
    if mp.map(sp)[0] != new_sp:
        raise LinkError("the stack object does not end at the stack top")
    stack = bytearray(mem[sp:otop])

    patches = []
    touched = {}          # (where, offset) -> patch kind: no byte is patched twice

    def where_of(w, n):
        """Where the bytes [w, w + n) are emitted: (where, buffer, offset, Neo Geo address)."""
        o = mp.object_at(w)
        if o is None or w + n > o["start"] + o["size"]:
            raise LinkError("word %s is not inside one object" % _h(w))
        off = w - o["start"]
        h = o["home"]
        if h == "rom":
            return "game", game, o["addr"] - GAME_ROM + off, o["addr"] + off
        if h == "ram":
            return "ram", ramimage, o["addr"] - RAM_LO + off, o["addr"] + off
        if h == "stack":
            if sp <= w < otop:
                return "stack", stack, w - sp, new_sp + (w - sp)
            return None
        return None

    def touch(wh, off, n, kind):
        for k in range(off, off + n):
            if (wh, k) in touched:
                raise LinkError("%s patch at %s offset $%X overlaps a %s patch" % (
                    kind, wh, k, touched[(wh, k)]))
            touched[(wh, k)] = kind

    def site_old(kind, at, n, buf, off):
        """The user's bytes at a table's site (the digest checked them in sz2.bin): the snapshot
        must hold the same (the start-up changes no code)."""
        old = bytes(buf[off:off + n])
        if old != prog[at:at + n]:
            raise LinkError("%s $%X: the snapshot holds %s, the program %s" % (
                kind, at, old.hex(), prog[at:at + n].hex()))
        return old

    # --- XSP entries (first: relocation words under them are superseded)
    # snapshot.json's {"$2C9FE": {name, conv}}, each the same as inventory.json's xsp_entries
    # entry; an entry XSP 1.99 has no name for takes the port's (xsp_names)
    inv_xsp = {e["at"]: e for e in inv.get("xsp_entries", ())}
    xsp_entries, xsp_bytes = {}, set()
    for key, e in snap["xsp_entries"].items():
        a = int(key.lstrip("$"), 16)
        ie = inv_xsp.get(a)
        if ie is None or (ie["name"], ie["conv"]) != (e["name"], e["conv"]):
            raise LinkError("XSP entry $%X (%s, %s): not inventory.json's xsp_entries entry" % (
                a, e["name"], e["conv"]))
        if not xsp_text[0] <= a < xsp_text[1]:
            raise LinkError("XSP entry $%X is not in XSP's code" % a)
        name = e["name"] or xsp_names.get(a)
        if not name:
            raise LinkError("XSP entry $%X has no name (XSP 1.99's none, the port's none)" % a)
        if name in xsp_entries:
            raise LinkError("XSP entries $%X and $%X are both %s" % (xsp_entries[name], a, name))
        xsp_entries[name] = a
        xsp_bytes |= set(range(a, a + 6))
    if set(inv_xsp) != set(xsp_entries.values()):
        raise LinkError("inventory.json's XSP entries %s are not in the snapshot" % ", ".join(
            "$%X" % a for a in sorted(set(inv_xsp) - set(xsp_entries.values()))))
    order = sorted(xsp_entries, key=lambda n: xsp_entries[n])
    # an entry the next one follows by less than 6 bytes (xobj_set_st runs into xobj_set 4 bytes
    # on) takes jmp abs.w (4 bytes: the slots are abs.w reachable), the others jmp abs.l
    jmp_size = {}
    for name, nxt in zip(order, order[1:] + [None]):
        gap = xsp_entries[nxt] - xsp_entries[name] if nxt else 6
        if gap < 4:
            raise LinkError("XSP entries %s and %s are %d bytes apart" % (name, nxt, gap))
        jmp_size[name] = 6 if gap >= 6 else 4
    sorder = sorted(shim_entries, key=lambda n: shim_entries[n][0])
    hooks = sorted(title_hooks.items())
    labels = sorted({v[1] for v in title_hooks.values()})      # one slot per label
    if len(order) + len(sorder) + len(labels) > XSP_JT_SLOTS:
        raise LinkError("%d XSP entries, %d shim entries and %d hooks do not fit the jump table "
                        "(%d slots)" % (len(order), len(sorder), len(labels), XSP_JT_SLOTS))
    for name in sorder:
        a = shim_entries[name][0]
        if not in_game_text(a, 6, text, xsp_text):
            raise LinkError("shim entry %s at $%X is not in the game's text" % (name, a))
        if xsp_bytes & set(range(a, a + 6)):
            raise LinkError("shim entry %s at $%X overlaps an XSP entry" % (name, a))
        xsp_bytes |= set(range(a, a + 6))
    xsp_jt, xsp_addr, shim_jt, shim_addr = {}, {}, {}, {}
    for k, (kind, name) in enumerate([("xsp_entry", n) for n in order] +
                                     [("shim_entry", n) for n in sorder]):
        a = xsp_entries[name] if kind == "xsp_entry" else shim_entries[name][0]
        n = jmp_size[name] if kind == "xsp_entry" else 6
        slot = XSP_JT + 6 * k
        loc = where_of(a, n)
        if loc is None or loc[0] != "game" or a >= text:
            raise LinkError("%s %s at $%X is not in the text in ROM" % (kind, name, a))
        wh, buf, off, addr = loc
        old = bytes(buf[off:off + n])
        buf[off:off + n] = struct.pack(">HI", JMP_L, slot) if n == 6 else \
            struct.pack(">HH", JMP_W, slot)
        touch(wh, off, n, kind)
        if kind == "xsp_entry":
            xsp_jt[name], xsp_addr[name] = slot, addr
            new, meaning = "jmp $%X%s (XSPJT_%s)" % (slot, "" if n == 6 else ".w", name), \
                "XSP entry %s -> the shim's jump table" % name
        else:
            shim_jt[name], shim_addr[name] = slot, addr
            new, meaning = "jmp $%X (SHIMJT_%s)" % (slot, name), \
                "game routine $%X -> the shim's Shim_%s (jump table)" % (a, name)
        patches.append({"kind": kind, "where": wh, "orig": a, "addr": addr, "words": n // 2,
                        "old": old.hex(), "new": new, "meaning": meaning,
                        "group": "core" if kind == "xsp_entry" else grp("shim_entries", name)})
    hook_jt, hook_addr = {}, {}
    hook_words = sorted(relocs | set(snap["pointers"]) | set(snap.get("pointers_below_base", ())))
    for at, (n, label, why) in hooks:
        slot = XSP_JT + 6 * (len(order) + len(sorder) + labels.index(label))
        if n != 4:
            raise LinkError("title_hook $%X: %d bytes, not 4 (jsr abs.w)" % (at, n))
        if not in_game_text(at, 4, text, xsp_text):
            raise LinkError("title_hook $%X is not in the game's text" % at)
        if any(w < at + 4 and w + 4 > at for w in hook_words):
            raise LinkError("title_hook $%X: a relocation or pointer word lies under it" % at)
        loc = where_of(at, 4)
        if loc is None or loc[0] != "game":
            raise LinkError("title_hook $%X is not in ROM" % at)
        wh, buf, off, addr = loc
        old = site_old("title_hook", at, 4, buf, off)
        buf[off:off + 4] = struct.pack(">HH", JSR_W, slot)
        touch(wh, off, 4, "title_hook")
        hook_jt[label] = slot
        hook_addr.setdefault(label, []).append(addr)
        patches.append({"kind": "title_hook", "where": wh, "at": at, "orig": at, "addr": addr,
                        "words": 2, "old": old.hex(),
                        "new": "jsr $%X.w (HOOKJT_%s: jmp %s)" % (slot, label, label),
                        "meaning": why, "group": grp("title_hook", at)})
    # --- the game's hooks (GAME_HOOKS): 4-byte sites through their own jump table at GHOOK_JT,
    # 6-byte sites calling their label directly (game.asm assembles the jsr)
    ghooks = sorted(game_hooks.items())
    glabels = sorted({v[1] for v in game_hooks.values() if v[0] == 4})        # a slot per label
    if len(glabels) > GHOOK_MAX:
        raise LinkError("%d game hook labels do not fit the game hooks' jump table (%d slots)" % (
            len(glabels), GHOOK_MAX))
    ghook_jt, ghook_addr, ghook_calls = {}, {}, []
    for at, (n, label, why) in ghooks:
        if n not in (4, 6):
            raise LinkError("game_hook $%X: %d bytes, not 4 (jsr abs.w) or 6 (jsr abs.l)" % (at, n))
        if not in_game_text(at, n, text, xsp_text):
            raise LinkError("game_hook $%X is not in the game's text" % at)
        under = [w for w in hook_words if w < at + n and w + 4 > at]
        if n == 4 and under:
            raise LinkError("game_hook $%X: a relocation or pointer word lies under it" % at)
        if n == 6 and set(under) - {at + 2}:
            raise LinkError("game_hook $%X: words under it at %s, not only at + 2" % (
                at, ", ".join("$%X" % w for w in under)))
        if n == 6 and at + 2 not in relocs:
            raise LinkError("game_hook $%X: no relocation word at + 2" % at)
        loc = where_of(at, n)
        if loc is None or loc[0] != "game":
            raise LinkError("game_hook $%X is not in ROM" % at)
        wh, buf, off, addr = loc
        old = site_old("game_hook", at, n, buf, off)
        ins = _dis(old, at)
        if (_sizes(old, at) != [n]) if n == 6 else (sum(_sizes(old, at)) != n):
            raise LinkError("game_hook $%X: %s is not %s" % (
                at, old.hex(), "one instruction" if n == 6 else "whole instructions"))
        op = struct.unpack_from(">H", old)[0]
        if n == 6 and not (op == JSR_L or (op >> 12 in (1, 2, 3) and op & 0x3F == 0x39)
                           or op & 0xF1FF == 0x41F9):
            raise LinkError("game_hook $%X: %s %s is not jsr abs.l, a move from abs.l or lea abs.l" % (
                at, ins[0].mnemonic, ins[0].op_str))
        if n == 4:
            slot = GHOOK_JT + 6 * glabels.index(label)
            buf[off:off + 4] = struct.pack(">HH", JSR_W, slot)
            new = "jsr $%X.w (GHOOKJT_%s: jmp %s)" % (slot, label, label)
            ghook_jt[label] = slot
        else:
            buf[off:off + 6] = struct.pack(">HI", JSR_L, 0)    # game.asm: jsr (<label>).l
            new = "jsr (%s).l (game.asm)" % label
            ghook_calls.append((addr, label))
            xsp_bytes |= set(range(at, at + 6))      # its relocation word: superseded
        touch(wh, off, n, "game_hook")
        ghook_addr.setdefault(label, []).append(addr)
        patches.append({"kind": "game_hook", "where": wh, "at": at, "orig": at, "addr": addr,
                        "words": n // 2, "old": old.hex(), "new": new, "meaning": why,
                        "group": grp("game_hook", at)})
    for at, (new, why) in sorted(game_code.items()):
        new = new_bytes(new, prog)
        n = len(new)
        if not n or n & 1:
            raise LinkError("game_code $%X: %d bytes, not whole words" % (at, n))
        if not in_game_text(at, n, text, xsp_text):
            raise LinkError("game_code $%X is not in the game's text" % at)
        under = [w for w in hook_words if w < at + n and w + 4 > at]
        if any(w < at or w + 4 > at + n or w not in relocs for w in under):
            raise LinkError("game_code $%X: a word under it is not a relocation word inside it" %
                            at)
        loc = where_of(at, n)
        if loc is None or loc[0] != "game":
            raise LinkError("game_code $%X is not in ROM" % at)
        wh, buf, off, addr = loc
        old = site_old("game_code", at, n, buf, off)
        for b in (old, new):
            if sum(_sizes(b, at)) != n:
                raise LinkError("game_code $%X: %s is not whole instructions" % (at, b.hex()))
        buf[off:off + n] = new
        xsp_bytes |= set(range(at, at + n))          # its relocation words: superseded
        touch(wh, off, n, "game_code")
        text_new = "; ".join("%s %s" % (i.mnemonic, i.op_str) if i.op_str else i.mnemonic
                             for i in _md.disasm(new, at))
        patches.append({"kind": "game_code", "where": wh, "at": at, "orig": at, "addr": addr,
                        "words": n // 2, "old": old.hex(), "new": text_new, "meaning": why,
                        "group": grp("game_code", at)})

    # --- the build's own patches (BUILD_CODE): whole instructions; a relocation word the edit
    # changes is superseded, one it keeps (an Orig piece of the same bytes) is rewritten as usual;
    # a Sym piece (a stub's address) is filled once the stubs are placed (below)
    def addr_of(t):
        try:
            a, info = mp.map(t)
        except LinkError as e:
            raise LinkError("build_code: Addr($%X): %s" % (t, e))
        if info["home"] not in ("rom", "ram"):
            raise LinkError("build_code: Addr($%X) is in a %s object: no address" % (
                t, info["home"]))
        return a
    build_fix, build_pat = [], []          # (game offset, stub name) per Sym piece; the patches
    for at in sorted(build_code):
        pieces = _pieces(build_code[at][0])
        for piece in pieces:
            if isinstance(piece, Sym) and piece.name not in build_stubs:
                raise LinkError("build_code $%X: no stub %s (BUILD_STUBS)" % (at, piece.name))
        new = new_bytes(pieces, prog, addr=addr_of, sym=lambda name: 0)
        n = len(new)
        if not n or n & 1:
            raise LinkError("build_code $%X: %d bytes, not whole words" % (at, n))
        if not in_game_text(at, n, text, xsp_text):
            raise LinkError("build_code $%X is not in the game's text" % at)
        under = [w for w in hook_words if w < at + n and w + 4 > at]
        if any(w < at or w + 4 > at + n or w not in relocs for w in under):
            raise LinkError("build_code $%X: a word lies under it that is not a relocation word "
                            "inside it" % at)
        loc = where_of(at, n)
        if loc is None or loc[0] != "game":
            raise LinkError("build_code $%X is not in ROM" % at)
        wh, buf, off, addr = loc
        old = site_old("build_code", at, n, buf, off)
        for b in (old, new):
            if sum(_sizes(b, at)) != n:
                raise LinkError("build_code $%X: %s is not whole instructions" % (at, b.hex()))
        keep = set()                          # the bytes of the relocation words it keeps
        for w in under:
            if new[w - at:w - at + 4] == old[w - at:w - at + 4]:
                keep |= set(range(w - at, w - at + 4))
            else:
                xsp_bytes |= set(range(w, w + 4))     # superseded
        buf[off:off + n] = new
        for k in range(n):
            if k not in keep:
                touch(wh, off + k, 1, "build_code")
        k = 0
        for piece in pieces:
            if isinstance(piece, Sym):
                build_fix.append((off + k, piece.name))
            k += _piece_len(piece)
        build_pat.append({"kind": "build_code", "where": wh, "at": at, "orig": at, "addr": addr,
                          "words": n // 2, "old": old.hex(), "new": None,
                          "meaning": build_code[at][1], "group": "core"})
        patches.append(build_pat[-1])

    gvars = {}
    for name, v in sorted(shim_vars.items()):
        off, writes, size = v[:3]
        try:
            new, info = mp.map(off)
        except LinkError as e:
            raise LinkError("shim variable %s ($%X): %s" % (name, off, e))
        if info["home"] not in ("rom", "ram") or (writes and info["home"] != "ram"):
            raise LinkError("shim variable %s ($%X) is %s, the shim %s it" % (
                name, off, info["home"], "writes" if writes else "reads"))
        o = mp.object_at(off)
        if size > 1 and (o is None or off + size > o["start"] + o["size"]):
            raise LinkError("shim variable %s ($%X, %d bytes) crosses its object's end" % (
                name, off, size))
        gvars[name] = new

    # --- game code reaching I/O through a register: the instruction replaced (IO_CODE)
    words = sorted(relocs | set(snap["pointers"]) | set(snap.get("pointers_below_base", ())))
    for kind, table in (("io_code", io_code), ("title_code", title_code)):
        for at in sorted(table):
            new, why = table[at]
            new = new_bytes(new, prog)
            n = len(new)
            if not n or n & 1:
                raise LinkError("%s $%X: %d bytes, not whole words" % (kind, at, n))
            if not in_game_text(at, n, text, xsp_text):
                raise LinkError("%s $%X is not in the game's text" % (kind, at))
            if any(w < at + n and w + 4 > at for w in words):
                raise LinkError("%s $%X: a relocation or pointer word lies under it" % (kind, at))
            loc = where_of(at, n)
            if loc is None or loc[0] != "game":
                raise LinkError("%s $%X is not in ROM" % (kind, at))
            wh, buf, off, addr = loc
            old = site_old(kind, at, n, buf, off)
            buf[off:off + n] = new
            touch(wh, off, n, kind)
            text_new = "; ".join("%s %s" % (i.mnemonic, i.op_str) if i.op_str else i.mnemonic
                                 for i in _md.disasm(new, at))
            patches.append({"kind": kind, "where": wh, "at": at, "orig": at, "addr": addr,
                            "words": n // 2, "old": old.hex(), "new": text_new, "meaning": why,
                            "group": grp(kind, at)})

    # --- relocation words and snapshot pointers
    tags = {int(k): v for k, v in snap.get("pointer_tags", {}).items()}
    superseded, not_emitted, dead = [], [], []
    for w in words:
        if xsp_bytes & set(range(w, w + 4)):
            superseded.append(w)
            continue
        loc = where_of(w, 4)
        if loc is None:
            not_emitted.append(w)
            continue
        wh, buf, off, addr = loc
        raw = struct.unpack_from(">I", buf, off)[0]
        t = raw & 0xFFFFFF
        t = t - 0x1000000 if t & 0x800000 else t
        if w not in tags and raw != t & 0xFFFFFFFF:
            raise LinkError("pointer word %s holds $%08X (top byte not a sign)" % (_h(w), raw))
        try:
            if w in POINTER_BIAS:
                anchor, disp, _why = POINTER_BIAS[w]
                if t != anchor + disp:
                    raise LinkError("holds %s, not %s %+d (POINTER_BIAS)" % (_h(t), _h(anchor),
                                                                            disp))
                new, info = mp.map(anchor)
                new += disp
                info = dict(info, how="biased (%+d) to" % disp)
            else:
                new, info = mp.map(t, w)
        except LinkError as e:
            raise LinkError("pointer word %s: %s" % (_h(w), e))
        if w in tags:
            new = (tags[w] << 24) | (new & 0xFFFFFF)
        struct.pack_into(">I", buf, off, new)
        touch(wh, off, 4, "pointer")
        kind = "reloc" if w in relocs else "pointer"
        meaning = "%s %s" % (info["how"], _h(info["object"])) if info["object"] is not None \
            else info["how"]
        if info["home"]:
            meaning += " (%s)" % info["home"]
        p = {"kind": kind, "where": wh, "orig": w, "addr": addr, "words": 2,
             "old": t, "new": new, "meaning": meaning}
        if info["dead"]:
            p["dead"] = True
            dead.append({"word": w, "target": t, "object": info["object"], "home": info["home"],
                         "map": new})
        if w in tags:
            p["tag"] = tags[w]
        patches.append(p)

    # --- I/O operands (game and library code): absolute long operands only. Sites that reach
    # I/O through a register (inventory's register tracking) have nothing to fold here: listed.
    sites, io_sizes, io_register = [], {}, []
    def outside_xsp(at):
        return not xsp_text[0] <= at < xsp_text[1]
    for at in sorted({e["at"] for e in inv.get("io", ()) if outside_xsp(e["at"])}):
        if at >= text:
            raise LinkError("I/O site $%X outside the text" % at)
        found, itext, n = io_operands(game[at:at + 10], at)
        if not found:
            io_register.append({"at": at, "insn": itext,
                                "addrs": sorted({e["addr"] for e in inv["io"] if e["at"] == at})})
            continue
        size = {"b": 1, "w": 2, "l": 4}.get(itext.split(" ")[0].partition(".")[2], 2)
        for _, v in found:
            io_sizes[v] = max(io_sizes.get(v, 0), size)
        sites.append((at, found, itext))
    fold, clusters = fold_io(io_sizes) if io_sizes else ({}, [])
    unknown = set(io_redirect) - {at for at, _, _ in sites}
    if unknown:
        raise LinkError("I/O redirect sites %s: no absolute I/O operand there" % ", ".join(
            "$%X" % a for a in sorted(unknown)))
    def io_new(at, v, itext):
        """The value an I/O operand becomes and what it means."""
        if at in io_redirect:
            return io_redirect[at], "%s: $%X -> redirected to $%X (a constant byte: " \
                "IO_REDIRECT)" % (itext, v, io_redirect[at])
        return fold[v], "%s: $%X -> I/O shadow" % (itext, v)
    # a PC-relative site's I/O operands are folded in its stub (below), not in place
    pcrel_io = {}
    pcrel_at = {f["at"] for f in lay.get("pcrel_fixups", ())}
    for at, found, itext in sites:
        if at in pcrel_at:
            pcrel_io[at] = (found, itext)
            continue
        for k, v in found:
            loc = where_of(at + k, 4)
            if loc is None or loc[0] != "game":
                raise LinkError("I/O site $%X is not in ROM" % at)
            wh, buf, off, addr = loc
            new, meaning = io_new(at, v, itext)
            struct.pack_into(">I", buf, off, new)
            touch(wh, off, 4, "io")
            patches.append({"kind": "io", "where": wh, "at": at, "orig": at + k, "addr": addr,
                            "words": 2, "old": v, "new": new, "meaning": meaning})
    io_ptr = [e for e in inv.get("io_ptr", ()) if outside_xsp(e["at"])]
    by_site = {e["at"]: e for e in io_ptr}
    for at in sorted(io_ptr_shadow):
        e = by_site.get(at)
        if e is None:
            raise LinkError("io_ptr site $%X is not in inventory's io_ptr" % at)
        sh = shadow_of(clusters, e["addr"])
        if sh is None:
            raise LinkError("io_ptr site $%X: $%X is in no folded cluster" % (at, e["addr"]))
        k, itext = imm_operand(game[at:at + 10], at, e["addr"])
        loc = where_of(at + k, 4)
        if loc is None or loc[0] != "game":
            raise LinkError("io_ptr site $%X is not in ROM" % at)
        wh, buf, off, addr = loc
        struct.pack_into(">I", buf, off, sh)
        touch(wh, off, 4, "io_ptr")
        patches.append({"kind": "io_ptr", "where": wh, "at": at, "orig": at + k, "addr": addr,
                        "words": 2, "old": e["addr"], "new": sh,
                        "meaning": "%s: base -> I/O shadow (%s)" % (itext, io_ptr_shadow[at])})
    iosh = iosh_image(clusters, snap.get("io_final"))

    # --- PC-relative reads of text variables now outside the text
    stubs = bytearray()
    stub_at = {}
    for f in lay.get("pcrel_fixups", ()):
        at, n = f["at"], f["size"]
        if n < 4 or n & 1:
            raise LinkError("PC-relative site $%X is %d bytes" % (at, n))
        new, info = mp.map(f["target"])
        if f.get("addr") is not None and new != f["addr"] + (f["target"] - f["object"]):
            raise LinkError("PC-relative site $%X: layout and link disagree" % at)
        insn = bytearray(mem[at:at + n])
        found, itext = pcrel_io.get(at, ((), ""))
        io_in_stub = []
        for k, v in found:            # its I/O operands (past the d16): folded in the stub
            io_in_stub.append((k, v) + io_new(at, v, itext))
            struct.pack_into(">I", insn, k, io_in_stub[-1][2])
        stub = pcrel_stub(bytes(insn), new)
        if stub not in stub_at:
            stub_at[stub] = PCREL_STUBS + len(stubs)
            stubs += stub
        s = stub_at[stub]
        for k, v, io_val, meaning in io_in_stub:      # the stub: op, abs.l, then insn[4:]
            patches.append({"kind": "io", "where": "stubs", "at": at, "orig": at + k,
                            "addr": s + k + 2, "words": 2, "old": v, "new": io_val,
                            "meaning": meaning + " (in the PC-relative site's stub)"})
        insn = bytes(mem[at:at + n])
        loc = where_of(at, n)
        if loc is None or loc[0] != "game":
            raise LinkError("PC-relative site $%X is not in ROM" % at)
        wh, buf, off, addr = loc
        buf[off:off + n] = struct.pack(">HH", JSR_W, s) + struct.pack(">H", NOP) * ((n - 4) // 2)
        touch(wh, off, n, "pcrel")
        patches.append({"kind": "pcrel", "where": wh, "at": at, "orig": at, "addr": addr,
                        "words": n // 2, "old": f.get("insn", insn.hex()),
                        "new": "jsr $%X.w" % s + " + nop" * ((n - 4) // 2),
                        "meaning": "stub at $%X reads $%X (%s %s)" % (
                            s, new, info["home"], _h(info["object"]))})
    # --- the build's stubs (BUILD_STUBS) after the PC-relative ones; BUILD_CODE's Sym pieces
    build_stub_at = {}
    for name in sorted(build_stubs):
        build_stub_at[name] = PCREL_STUBS + len(stubs)
        stubs += new_bytes(build_stubs[name][0], prog, addr=addr_of)
        if len(stubs) & 1:
            raise LinkError("build stub %s: an odd size" % name)
    if len(stubs) > PCREL_STUBS_SIZE:
        raise LinkError("PC-relative and build stubs: %d bytes, %d reserved" % (
            len(stubs), PCREL_STUBS_SIZE))
    for off, name in build_fix:
        struct.pack_into(">I", game, off, build_stub_at[name])
    build_new = {}
    for p in build_pat:
        off, n = p["addr"] - GAME_ROM, 2 * p["words"]
        build_new[p["at"]] = bytes(game[off:off + n])
        p["new"] = "; ".join("%s %s" % (i.mnemonic, i.op_str) if i.op_str else i.mnemonic
                             for i in _md.disasm(build_new[p["at"]], p["at"]))
    # every instruction layout lists as writing a dropped object (or a ROM one) is under a site
    # or cannot run once main resumes in the patched text
    dw = lay.get("dropped_writers")
    if dw:
        reach = reachable_patched(img, meta, snap, mem, inv, build_code)
        sites = [(p["at"], p["at"] + 2 * p["words"]) for p in build_pat]
        live = ["%s $%X" % (g, w["at"]) for g, e in sorted(dw.items()) for w in e["writers"]
                if w["at"] in reach and not any(lo <= w["at"] < hi for lo, hi in sites)]
        if live:
            raise LinkError("dropped objects' writers still reachable, not patched: %s" %
                            ", ".join(live))

    # --- registers and the resume point
    regs = {}
    for r in REGS:
        v = snap["regs"][r]
        if r in snap.get("pointer_regs", ()):
            regs[r] = mp.map(v)[0]
        else:
            regs[r] = v & 0xFFFFFFFF
    io_regs = {r: regs[r] for r in REGS
               if r not in snap.get("pointer_regs", ()) and IO_LO <= regs[r] < IO_HI}
    resume, rinfo = mp.map(snap["resume_pc"])
    if rinfo["home"] != "rom" or not snap["resume_pc"] < text:
        raise LinkError("the resume pc is not in the text in ROM")

    # the PSP (a5 = PSP + $10; DOS _GETPDB) and the XSP state the start-up set
    psp = next((o for o in mp.objs if o.get("area") == "psp"), None)
    psp_addr = mp.map(psp["start"])[0] if psp else 0
    xsp_init = {}
    try:
        import x68k_hle
        xsp_args = x68k_hle.XSP_ARGS
    except ImportError:                 # no unicorn: argument kinds unknown, pointers unmapped
        xsp_args = {}
    for c in sorted(snap.get("xsp_calls", ()), key=lambda c: c["seq"]):
        kinds = dict(xsp_args.get(c["name"], ()))
        name = c["name"]
        if name.startswith("$"):                     # an entry XSP 1.99 has no name for
            name = xsp_names.get(int(name[1:], 16))
            if not name:
                raise LinkError("XSP call to %s: no name (xsp_names)" % c["name"])
        if name in ("xsp_on", "xsp_off"):
            xsp_init["xsp_on"] = 1 if name == "xsp_on" else 0
        for an, v in (c.get("args") or {}).items():
            if kinds.get(an) == "ptr":
                v = mp.map(v)[0]
            xsp_init["%s_%s" % (name, an)] = v & 0xFFFFFFFF

    # --- ROM tables kept at their offsets (layout.json rom_tables, layout.ROM_TABLES): each RAM
    # piece's slot in the table's ROM block gets the piece's bytes as the RAM image holds them (the
    # snapshot's, relocated), so an index into the table reads there what it read at the resume
    rom_shadows = []
    for t in lay.get("rom_tables", ()):
        for sh in t["shadows"]:
            o = mp.object_at(sh["start"])
            if o is None or o["home"] != "ram" or o["addr"] != sh["ram"] or \
                    o["size"] != sh["size"]:
                raise LinkError("ROM table %s: shadow %s is not the RAM object" % (
                    _h(t["lo"]), _h(sh["start"])))
            if not t["addr"] <= sh["rom"] < sh["rom"] + sh["size"] <= t["addr"] + t["hi"] - t["lo"]:
                raise LinkError("ROM table %s: slot $%X outside its block" % (_h(t["lo"]),
                                                                            sh["rom"]))
            off, roff = sh["rom"] - GAME_ROM, sh["ram"] - RAM_LO
            if game[off:off + sh["size"]] != b"\xFF" * sh["size"]:
                raise LinkError("ROM table %s: slot $%X already written" % (_h(t["lo"]),
                                                                          sh["rom"]))
            game[off:off + sh["size"]] = ramimage[roff:roff + sh["size"]]
            touch("game", off, sh["size"], "rom shadow")
            rom_shadows.append({"table": t["lo"], "start": sh["start"], "size": sh["size"],
                                "rom": sh["rom"], "ram": sh["ram"]})

    files = files_after_resume(img, meta, snap, mem, inv, game_dir) if game_dir else []

    linkdata = _even(rom_end)
    regs_at = linkdata
    stack_at = regs_at + 4 * len(REGS)
    ram_at = _even(stack_at + len(stack))
    # (v1.10 Plan 5 Task 8) the score table a run of its own, the last: a kept ranking's resume
    # leaves it out of its clear and its copy (resume.asm Shim_Resume); none where the layout has no
    # object at v110.SCORE_TABLE (the synthetic tests)
    score_keep, keep = None, None
    o = mp.object_at(v110.SCORE_TABLE[0])
    if o is not None:
        size = v110.SCORE_TABLE[1] - v110.SCORE_TABLE[0]
        if (o["home"], o["start"], o["size"]) != ("ram", v110.SCORE_TABLE[0], size):
            raise LinkError("the score table $%X: not a RAM object of its own (%d bytes)" % (
                v110.SCORE_TABLE[0], size))
        keep = (o["addr"], o["addr"] + size)
    ram_blob, ram_runs_list = ram_runs(bytes(ramimage), RAM_LO, keep=keep)
    if keep:
        score_keep = (keep[0], keep[1] - keep[0], len(ram_runs_list) - 1)
    iosh_at = _even(ram_at + len(ram_blob))
    files_at = _even(iosh_at + len(iosh))
    romfiles = romfiles_bin(files, files_at)
    # BG text page as the game-start loader reads it back (preinit's bgtext.bin): _BGTEXTGT
    bgtext = bgtext or b""
    bgtext_page = snap.get("game_start", {}).get("page", 0xFFFF) if bgtext else 0xFFFF
    bgtext_at = _even(files_at + len(romfiles))
    end = bgtext_at + len(bgtext)
    if end > P1_END:
        raise LinkError("the link data ends at $%X, past P1" % end)
    snd = sound_equates(mp, game, ramimage, sound)
    # the fixed screens' views and the relists, no hook or build patch on their sites (M1 of the
    # fix's review: a later plan's hook there would send a screen back to view 0 unseen)
    # (the re-review's M1: every code table it links -- the build's patches, the title's, the
    # game's and the I/O code edits, the hooks)
    patched = [(p["at"], p["at"] + 2 * p["words"]) for p in build_pat] + \
        [(at, at + 6) for at in sorted(title_hooks)] + [(at, at + 6) for at in sorted(game_hooks)]
    for table in (title_code, game_code, io_code):
        for at, v in sorted(table.items()):
            patched.append((at, at + len(new_bytes(v[0], img, addr=lambda t: 0, sym=lambda n: 0))))
    # (Task 6 fix round 1, review I1) the shim entries' jmps too: an entry over a site would send
    # the screen back to view 0 as a hook would
    patched += [(v[0], v[0] + 6) for v in sorted(shim_entries.values())]
    fixed_out, relist_out = fixed_views(img, fixed, None if fixed is None else {}, patched)
    for p in patches:
        p.setdefault("group", "core")
    return {
        "sound": snd, "sound_tunes": list(sound["tunes"]) if sound else [],
        "game": bytes(game), "ramimage": bytes(ramimage), "stack": bytes(stack),
        "stubs": bytes(stubs), "regs": regs, "sp": new_sp, "sr": snap.get("sr", 0),
        "resume": resume, "xsp_jt": xsp_jt, "xsp_addr": xsp_addr, "shim_jt": shim_jt,
        "shim_addr": shim_addr, "hook_jt": hook_jt, "hook_addr": hook_addr,
        "title_hooks": {at: title_hooks[at][2] for at in sorted(title_hooks)},
        "ghook_jt": ghook_jt, "ghook_addr": ghook_addr, "ghook_calls": sorted(ghook_calls),
        "game_hooks": {at: game_hooks[at][2] for at in sorted(game_hooks)},
        "game_code": {at: game_code[at][1] for at in sorted(game_code)},
        "shim_vars": gvars, "io_fold": fold, "fixed_views": fixed_out, "relists": relist_out,
        "title_logo": title_logo(img) if fixed is None else None,
        "io_clusters": clusters, "io_register": io_register, "io_ptr": io_ptr,
        "io_regs": io_regs, "iosh_image": iosh, "iosh_at": iosh_at,
        "io_code": {at: io_code[at][1] for at in sorted(io_code)},
        "title_code": {at: title_code[at][1] for at in sorted(title_code)},
        "rom_files": files, "romfiles": romfiles, "romfiles_at": files_at,
        "file_reloads": reloads, "psp": psp_addr,
        "bgtext": bgtext, "bgtext_at": bgtext_at, "bgtext_page": bgtext_page, "xsp_init": xsp_init,
        "groups": {g: g in on for g in GROUPS},
        "ram_runs": ram_blob, "ram_runs_list": ram_runs_list, "score_keep": score_keep,
        "build_code": build_new, "build_stubs": build_stub_at,
        "patches": patches, "superseded": superseded,
        "not_emitted": not_emitted, "dead": dead, "ram_table": ram_table,
        "rom_shadows": rom_shadows,
        "linkdata": linkdata, "regs_at": regs_at, "stack_at": stack_at, "ram_at": ram_at,
        "linkdata_end": end, "ram_used": ram_used, "rom_end": rom_end,
        "shim_dead": lay["shim_dead"], "shim_dead_size": lay["shim_dead_size"],
        "ram_end_addr": lay.get("ram_end_addr", RAM_LO + ram_used),
    }


def emitted_long(mp, game, ramimage, t):
    """The long at original address `t` as the cart holds it (game.bin or the RAM image), patched."""
    o = mp.object_at(t)
    if o is None or t + 4 > o["start"] + o["size"]:
        raise LinkError("long %s is not inside one object" % _h(t))
    a = mp.map(t)[0]
    if o["home"] == "rom":
        return struct.unpack_from(">I", game, a - GAME_ROM)[0]
    if o["home"] == "ram":
        return struct.unpack_from(">I", ramimage, a - RAM_LO)[0]
    raise LinkError("long %s is in a %s object" % (_h(t), o["home"]))


def sound_equates(mp, game, ramimage, sound):
    """SND_CUE_TABLE, SND_TUNE_PTR_<t> and SND_TUNE_PTRS (module doc); {} when `sound` is empty."""
    if not sound:
        return {}
    cue_table, tune_table = sound["cue_table"][0], sound["tune_table"][0]
    o = mp.object_at(cue_table)
    if o is None or o["home"] != "rom":
        raise LinkError("sound: the cue table %s is not in ROM" % _h(cue_table))
    eq = {"SND_CUE_TABLE": mp.map(cue_table)[0], "SND_TUNE_PTRS": len(sound["tunes"])}
    for i, entry in enumerate(sound["tunes"]):
        ptr = emitted_long(mp, game, ramimage, tune_table + sound["tune_size"] * entry)
        if not ptr:
            raise LinkError("sound: tune $%02X has no data pointer" % entry)
        eq["SND_TUNE_PTR_%d" % i] = ptr
    return eq


def load(orig_dir, preinit_dir, layout_path):
    def rj(p):
        with open(p) as f:
            return json.load(f)

    def rb(p):
        with open(p, "rb") as f:
            return f.read()
    bgtext = os.path.join(preinit_dir, "bgtext.bin")        # v0.10's start-up only
    return {"img": rb(os.path.join(orig_dir, "sz2.bin")),
            "meta": rj(os.path.join(orig_dir, "sz2.json")),
            "inv": rj(os.path.join(orig_dir, "inventory.json")),
            "snap": rj(os.path.join(preinit_dir, "snapshot.json")),
            "mem": rb(os.path.join(preinit_dir, "memory.bin")),
            "below": rb(os.path.join(preinit_dir, "below_base.bin")),
            "bgtext": rb(bgtext) if os.path.exists(bgtext) else None,
            "lay": rj(layout_path),
            "game_dir": os.path.join(orig_dir, "disk", "CRS68K")}


# ------------------------------------------------------------------------------------ output

def _equ(name, v, note=""):
    return "%-24s EQU $%08X%s" % (name, v, ("   ; " + note) if note else "")


def render_inc(r):
    off = [g for g in GROUPS if not r["groups"][g]]
    L = ["; generated by tools/link.py - do not edit (make link)",
         "; The game's pieces on the Neo Geo: where they are, what the shim copies at boot.", "",
         "; --- hook groups linked (link.py GROUPS; make link GROUPS=a,b): one symbol per group on",
         ";     (off: %s)" % (", ".join(off) or "none")]
    L += [_equ("GRP_" + g, 1) for g in GROUPS if r["groups"][g]]
    L += ["", "; --- P-ROM", _equ("GAME_ROM", GAME_ROM, "relocated text, then the ROM objects"),
         _equ("GAME_ROM_END", r["rom_end"], "end of game.bin"),
         _equ("SHIM_DEAD", r["shim_dead"], "every reference to shim/drop objects lands here"),
         _equ("SHIM_DEAD_SIZE", r["shim_dead_size"]),
         _equ("LINKDATA", r["linkdata"], "GAME_REGS, stack image, RAM image runs"),
         _equ("LINKDATA_END", r["linkdata_end"]),
         "", "; --- resume state (main's first title-menu call)",
         _equ("GAME_RESUME", r["resume"], "jump here with the registers and SP below"),
         _equ("GAME_SP", r["sp"], "the stack image goes here (up to STACK_TOP)"),
         _equ("GAME_SR", r["sr"], "the original's SR at the resume point (user mode)"),
         _equ("GAME_REGS", r["regs_at"], "15 longs: movem.l GAME_REGS, d0-d7/a0-a6"),
         _equ("GAME_REGS_COUNT", len(REGS)),
         _equ("GAME_STACK_IMAGE", r["stack_at"], "ROM copy of the live stack"),
         _equ("GAME_STACK_SIZE", len(r["stack"])),
         _equ("RAMIMAGE_RUNS", r["ram_at"], "ramimage.bin: count.w, dest.l/size.l per run, bytes"),
         _equ("RAMIMAGE_RUNS_COUNT", len(r["ram_runs_list"])),
         _equ("RAMIMAGE_RUNS_SIZE", len(r["ram_runs"])),
         _equ("RAMIMAGE_DEST", RAM_LO, "cleared for RAMIMAGE_SIZE bytes, then the runs copied"),
         _equ("RAMIMAGE_SIZE", len(r["ramimage"])),
         ] + ([_equ("RAMIMAGE_SCORE_LO", r["score_keep"][0], "the score table: the runs' last, its own"),
               _equ("RAMIMAGE_SCORE_SIZE", r["score_keep"][1]),
               _equ("RAMIMAGE_SCORE_RUN", r["score_keep"][2], "(its index: RAMIMAGE_RUNS_COUNT - 1)")]
              if r.get("score_keep") else []) + [
         _equ("GAME_RAM_END", r["ram_end_addr"], "end of the game RAM used (malloc arena)"),
         _equ("GAME_PSP", r["psp"], "the PSP object (a5 = PSP + $10; DOS _GETPDB)"),
         "", "; --- ROM file table (romfiles.bin): count.w, then name.l, data.l, size.l per file",
         _equ("ROMFILES", r["romfiles_at"]),
         _equ("ROMFILES_COUNT", len(r["rom_files"]), ", ".join(n for n, _ in r["rom_files"])),
         "", "; --- BG text page as the game-start loader reads it back (_BGTEXTGT; bgtext.bin):",
         ";     64 x 64 words, row-major; BGTEXT_PAGE $FFFF = none",
         _equ("BGTEXT", r["bgtext_at"]), _equ("BGTEXT_PAGE", r["bgtext_page"]),
         _equ("BGTEXT_SIZE", len(r["bgtext"])),
         "", "; --- low P-ROM reserved for the link (the shim places nothing here)",
         _equ("XSP_JT", XSP_JT, "6-byte jmp slots, filled by game.asm"),
         _equ("XSP_JT_SIZE", XSP_JT_SIZE),
         _equ("IO_CONST_SET", IO_CONST_SET, "$FF (link.py IO_REDIRECT)"),
         _equ("IO_CONST_CLR", IO_CONST_CLR, "$00 (link.py IO_REDIRECT)"),
         _equ("PCREL_STUBS", PCREL_STUBS, "stubs.bin"),
         _equ("PCREL_STUBS_SIZE", PCREL_STUBS_SIZE),
         _equ("PCREL_STUBS_USED", len(r["stubs"]), "the build's stubs (GAME_<name>) included"),
         _equ("GHOOK_JT", GHOOK_JT, "6-byte jmp slots of the game hooks, filled by game.asm"),
         _equ("GHOOK_JT_SIZE", 0x8000 - GHOOK_JT),
         "", "; --- the build's stubs (link.py BUILD_STUBS): in stubs.bin, after the PC-relative"]
    L += [_equ("GAME_" + n, a) for n, a in sorted(r["build_stubs"].items())]
    L += ["", "; --- XSP entries: XSP_<name> = the entry in game ROM (now jmp XSPJT_<name>)"]
    for name in sorted(r["xsp_jt"], key=lambda n: r["xsp_jt"][n]):
        L.append(_equ("XSP_" + name, r["xsp_addr"][name]))
        L.append(_equ("XSPJT_" + name, r["xsp_jt"][name], "jmp Shim_%s" % name))
    L += ["", "; --- game routines the shim replaces: GAME_<name> = the entry in game ROM (now",
          ";     jmp SHIMJT_<name>), SHIMJT_<name> = its jump-table slot (jmp Shim_<name>)"]
    for name in sorted(r["shim_jt"], key=lambda n: r["shim_jt"][n]):
        L.append(_equ("GAME_" + name, r["shim_addr"][name]))
        L.append(_equ("SHIMJT_" + name, r["shim_jt"][name], "jmp Shim_%s" % name))
    L += ["", "; --- the title's hooks (link.py TITLE_HOOKS): HOOK_<label>_<n> = its sites in game ROM",
          ";     (now jsr HOOKJT_<label>.w), HOOKJT_<label> = its jump-table slot (jmp <label>)"]
    for name in sorted(r["hook_jt"], key=lambda n: r["hook_jt"][n]):
        for n, a in enumerate(r["hook_addr"][name]):
            L.append(_equ("HOOK_%s_%d" % (name, n), a))
        L.append(_equ("HOOKJT_" + name, r["hook_jt"][name], "jmp %s" % name))
    L += ["", "; --- the game's hooks (link.py GAME_HOOKS): GHOOK_<label>_<n> = its sites in game",
          ";     ROM (jsr (<label>).l, or jsr GHOOKJT_<label>.w), GHOOKJT_<label> = its GHOOK_JT",
          ";     slot (jmp <label>) where it has a 4-byte site"]
    for name in sorted(r["ghook_addr"]):
        for n, a in enumerate(r["ghook_addr"][name]):
            L.append(_equ("GHOOK_%s_%d" % (name, n), a))
        if name in r["ghook_jt"]:
            L.append(_equ("GHOOKJT_" + name, r["ghook_jt"][name], "jmp %s" % name))
    L += ["", "; --- game variables the shim's replacements use (Neo Geo addresses)"]
    for name in sorted(r["shim_vars"]):
        L.append(_equ("GV_" + name, r["shim_vars"][name]))
    if r["groups"].get("autofire"):
        L += ["", "; --- CONFIGURE's lines on the port (link.py config_port_rows, group autofire): the",
              ";     text row of each, in the original's order, the port's own (CONFIG_OURS) in it"]
        L += [_equ("CONFIG_ROW_" + n.upper(), y) for n, y in config_port_rows().items()]
    if r["groups"].get("kakushi"):
        L += ["", "; --- kakushi's lines on the port (link.py kakushi_port_rows, group kakushi): the text",
              ";     row of each, in the original's order less SAVE DEMO.REP (exit on its row)"]
        L += [_equ("KAKUSHI_ROW_" + n.upper(), y) for n, y in kakushi_port_rows().items()]
    L += ["", "; --- the fixed screens' views (link.py FIXED_VIEWS): a list xsp_out builds for a call",
          ";     returning into [SCREEN_<name>_LO, SCREEN_<name>_HI) has view SCREEN_<name>_VIEW"]
    for name, (lo, hi, view, hud) in sorted(r.get("fixed_views", {}).items()):
        L += [_equ("SCREEN_%s_LO" % name, GAME_ROM + lo), _equ("SCREEN_%s_HI" % name, GAME_ROM + hi),
              _equ("SCREEN_%s_VIEW" % name, view), _equ("SCREEN_%s_HUD" % name, int(hud))]
    for name, (ret, view, hud) in sorted(r.get("relists", {}).items()):
        L += [_equ("SCREEN_RELIST_%s_RET" % name, GAME_ROM + ret),
              _equ("SCREEN_RELIST_%s_VIEW" % name, view), _equ("SCREEN_RELIST_%s_HUD" % name, int(hud))]
    if r.get("title_logo"):
        L += ["; the title's logo as its opening's last pass sets it (link.py title_logo)"]
        L += [_equ("TITLE_LOGO_%s" % k.upper(), r["title_logo"][k]) for k in ("x", "y", "pt", "info")]
    L += ["", "; --- XSP state the start-up set (snapshot xsp_calls; pointers mapped)"]
    for k in sorted(r["xsp_init"]):
        L.append(_equ("XSPI_" + k, r["xsp_init"][k]))
    L += ["", "; --- I/O shadow: the game's absolute I/O operands, folded (patches.json io_fold)",
          _equ("IO_SHADOW", IO_SHADOW), _equ("IO_SHADOW_SIZE", IO_SHADOW_SIZE),
          _equ("IOSH_IMAGE", r["iosh_at"], "iosh.bin: the shadow's bytes at the resume point"),
          _equ("IOSH_IMAGE_SIZE", len(r["iosh_image"]))]
    for a in sorted(r["io_fold"]):
        L.append(_equ("IOSH_%06X" % a, r["io_fold"][a]))
    if r["sound"]:
        L += ["", "; --- sound (Plan 4): the cue table in P-ROM; by tune index, the data pointer MCDRV",
              ";     fn $01 receives in a0 (the relocated tune table's)",
              _equ("SND_CUE_TABLE", r["sound"]["SND_CUE_TABLE"],
                   "16 B per cue: +0 STAT, +2 length, +6 sample pointer, +A PR")]
        for k in sorted((n for n in r["sound"] if n.startswith("SND_TUNE_PTR_")),
                        key=lambda n: int(n[13:])):
            L.append(_equ(k, r["sound"][k], "tune $%02X" % r["sound_tunes"][int(k[13:])]))
        L.append(_equ("SND_TUNE_PTRS", r["sound"]["SND_TUNE_PTRS"],
                      "the tunes by index (sound.asm Snd_TunePtrs: SND_TUNE_COUNT)"))
    return "\n".join(L) + "\n"


def render_asm(r):
    L = ["; generated by tools/link.py - do not edit (make link)",
         "; Places the game in P-ROM. Include it after the shim's own code and labels, with",
         "; game.inc included first and -Ibuild/link (incbin paths). vasm refuses overlapping",
         "; sections: the shim must keep out of XSP_JT..$7FFF and GAME_ROM..LINKDATA_END.", "",
         "; XSP jump table: one pinned 6-byte slot per entry, jmp (Shim_<name>).l. A missing",
         "; Shim_<name> fails the assembly unless the shim defines XSP_STUB_<name> (explicit",
         "; opt-out: the slot is then `illegal`, reported by the fault handler)."]
    for name in sorted(r["xsp_jt"], key=lambda n: r["xsp_jt"][n]):
        L += ["    org     XSPJT_%s" % name,
              "    ifd     Shim_%s" % name, "    jmp     (Shim_%s).l" % name, "    else",
              "    ifd     XSP_STUB_%s" % name,
              "    dc.w    $%04X,$%04X,$%04X     ; illegal: XSP_STUB_%s" % (
                  ILLEGAL, ILLEGAL, ILLEGAL, name),
              "    else",
              '    fail    "Shim_%s missing: define it before including game.asm, or XSP_STUB_%s"'
              % (name, name),
              "    endif", "    endif"]
    L += ["", "; game routines the shim replaces (link.py SHIM_ENTRIES): jmp (Shim_<name>).l"]
    for name in sorted(r["shim_jt"], key=lambda n: r["shim_jt"][n]):
        L += ["    org     SHIMJT_%s" % name,
              "    ifd     Shim_%s" % name, "    jmp     (Shim_%s).l" % name, "    else",
              '    fail    "Shim_%s missing: define it before including game.asm"' % name,
              "    endif"]
    L += ["", "; the title's hooks (link.py TITLE_HOOKS): jmp (<label>).l"]
    for name in sorted(r["hook_jt"], key=lambda n: r["hook_jt"][n]):
        L += ["    org     HOOKJT_%s" % name,
              "    ifd     %s" % name, "    jmp     (%s).l" % name, "    else",
              '    fail    "%s missing: define it before including game.asm"' % name,
              "    endif"]
    L += ["", "; the game's hooks' 4-byte sites (link.py GAME_HOOKS): jmp (<label>).l. The labels",
          "; lie above this file (coop.asm's COOP_CODE): no ifd, a missing one is undefined"]
    for name in sorted(r["ghook_jt"], key=lambda n: r["ghook_jt"][n]):
        L += ["    org     GHOOKJT_%s" % name, "    jmp     (%s).l" % name]
    L += ["", "; constant bytes for I/O polls that end at once (link.py IO_REDIRECT)",
          "    org     IO_CONST_SET", "    dc.b    $FF", "    org     IO_CONST_CLR",
          "    dc.b    $00"]
    L += ["", "    org     PCREL_STUBS"]
    if r["stubs"]:
        L.append('    incbin  "stubs.bin"')
    # game.bin, with the game hooks' 6-byte sites (jsr (<label>).l) assembled between its pieces
    L += ["", "    org     GAME_ROM"]
    pos = 0
    for addr, label in r["ghook_calls"]:
        L += ['    incbin  "game.bin",$%X,$%X' % (pos, addr - GAME_ROM - pos),
              "    jsr     (%s).l               ; GAME_HOOKS: $%X" % (label, addr - GAME_ROM)]
        pos = addr - GAME_ROM + 6
    L += ['    incbin  "game.bin",$%X' % pos if pos else '    incbin  "game.bin"', "",
          "    org     GAME_REGS              ; d0-d7/a0-a6"]
    for k in range(0, len(REGS), 4):
        L.append("    dc.l    " + ",".join("$%08X" % r["regs"][x] for x in REGS[k:k + 4]))
    L += ["", "    org     GAME_STACK_IMAGE"]
    if r["stack"]:
        L.append('    incbin  "stack.bin"')
    L += ["", "    org     RAMIMAGE_RUNS", '    incbin  "ramimage.bin"', "",
          "    org     IOSH_IMAGE", '    incbin  "iosh.bin"', "",
          "    org     ROMFILES", '    incbin  "romfiles.bin"', ""]
    if r["bgtext"]:
        L += ["    org     BGTEXT", '    incbin  "bgtext.bin"', ""]
    return "\n".join(L) + "\n"


def summary(r):
    c = {}
    for p in r["patches"]:
        c[p["kind"]] = c.get(p["kind"], 0) + 1
    return {"sites": c, "words": sum(p["words"] for p in r["patches"]),
            "dead_pointers": len(r["dead"]), "superseded": r["superseded"],
            "pointer_words_not_emitted": len(r["not_emitted"]),
            "io_register_sites": len(r["io_register"]), "io_ptr_sites": len(r["io_ptr"]),
            "stubs_bytes": len(r["stubs"]), "game_bin": len(r["game"]),
            "ramimage": len(r["ramimage"]), "ram_runs": len(r["ram_runs_list"]),
            "ram_runs_bytes": len(r["ram_runs"]), "stack_image": len(r["stack"]),
            "linkdata_end": r["linkdata_end"]}


def write(r, out):
    os.makedirs(out, exist_ok=True)
    for name, key in (("game.bin", "game"), ("stubs.bin", "stubs"), ("ramimage.bin", "ram_runs"),
                      ("stack.bin", "stack"), ("iosh.bin", "iosh_image"),
                      ("romfiles.bin", "romfiles"), ("bgtext.bin", "bgtext")):
        if key == "bgtext" and not r[key]:
            continue
        with open(os.path.join(out, name), "wb") as f:
            f.write(r[key])
    with open(os.path.join(out, "game.inc"), "w") as f:
        f.write(render_inc(r))
    with open(os.path.join(out, "game.asm"), "w") as f:
        f.write(render_asm(r))
    stubs = []
    for p in r["patches"]:
        if p["kind"] == "pcrel":
            stubs.append({"site": p["at"], "stub": p["new"], "does": p["meaning"]})
    doc = {
        "legend": {
            "orig": "base-0 offset of the patched word in the original's memory (negative: below "
                    "the base); at: the instruction",
            "where": "game (game.bin, at addr) | ram (RAM image) | stack (stack image) | "
                     "stubs (stubs.bin: an I/O operand folded in a PC-relative site's stub)",
            "addr": "Neo Geo address of the patched word",
            "old/new": "reloc/pointer/io: the original address and the Neo Geo value written; "
                       "xsp_entry/pcrel/io_code/title_code/title_hook/game_hook/game_code/"
                       "build_code: the instruction bytes before and after",
            "dead": "the target is a shim/drop object: SHIM_DEAD",
            "group": "core, or the hook group of the table entry it comes from (groups: on/off)",
        },
        "groups": r["groups"],
        "summary": summary(r),
        "io_fold": [{"lo": c["lo"], "hi": c["hi"], "shadow": c["shadow"],
                     "addrs": {"$%X" % a: r["io_fold"][a] for a in c["addrs"]}}
                    for c in r["io_clusters"]],
        "xsp_jt": {n: {"entry": r["xsp_addr"][n], "slot": s} for n, s in r["xsp_jt"].items()},
        "shim_jt": {n: {"entry": r["shim_addr"][n], "slot": s} for n, s in r["shim_jt"].items()},
        "hook_jt": {n: {"sites": r["hook_addr"][n], "slot": s} for n, s in r["hook_jt"].items()},
        "ghook_jt": {n: {"sites": r["ghook_addr"][n], "slot": r["ghook_jt"].get(n)}
                     for n in r["ghook_addr"]},
        "shim_vars": r["shim_vars"],
        "io_unfolded": {
            "note": "I/O reached through a register: not folded (no operand to rewrite); the "
                    "base comes from an immediate (io_ptr). The io_ptr sites in io_ptr_shadow "
                    "point at the shadow (kind io_ptr patches); the io_code sites are replaced "
                    "(kind io_code patches); every other site stays (Plan 3's: docs/notes/"
                    "v110-boot.md). tests/neo/tripwire.lua reports every game access to "
                    "$C00000-$CFFFFF or $E00000-$EFFFFF (report-only in v1.10 Plan 2) and "
                    "play.lua fails a cart write to $D00000-$DFFFFF.",
            "io_code": {"$%X" % k: v for k, v in r["io_code"].items()},
            "title_code": {"$%X" % k: v for k, v in r["title_code"].items()},
            "io_ptr_shadow": {"$%X" % k: v for k, v in IO_PTR_SHADOW.items()},
            "io_redirect": {"$%X" % k: "$%X" % v for k, v in IO_REDIRECT.items()},
            "sites": r["io_register"], "io_ptr": r["io_ptr"],
            "resume_regs": {k: "$%X" % v for k, v in r["io_regs"].items()},
            "resume_regs_note": "resume registers (not pointer registers) holding I/O "
                                "addresses, kept as they are"},
        "pointer_words_not_emitted": {
            "note": "pointer/reloc words inside shim or drop objects (no copy), or in the stack "
                    "below sp: base-0 offsets",
            "words": r["not_emitted"]},
        "stubs": stubs,
        "build_stubs": {n: {"addr": a, "does": BUILD_STUBS.get(n, ("", ""))[1]}
                        for n, a in r["build_stubs"].items()},
        "rom_files": [{"name": n, "size": len(d)} for n, d in r["rom_files"]],
        "file_reloads": r["file_reloads"],
        "xsp_init": r["xsp_init"],
        "ram_table": r["ram_table"],
        "rom_shadows": r["rom_shadows"],
        "ram_runs": [{"dest": d, "size": n} for d, n in r["ram_runs_list"]],
        "dead": r["dead"],
        "patches": r["patches"],
    }
    with open(os.path.join(out, "patches.json"), "w") as f:
        json.dump(doc, f, indent=1)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--orig", default="build/orig")
    ap.add_argument("--preinit", default="build/preinit")
    ap.add_argument("--layout", default="build/link/layout.json")
    ap.add_argument("--out", default="build/link")
    ap.add_argument("--groups", default="",
                    help="the hook groups to link, comma-separated (GROUPS; default: none)")
    ap.add_argument("--digests", action="store_true",
                    help="print each table's SHA1 over --orig's sz2.bin (TABLE_SHA1) and stop")
    a = ap.parse_args(argv)
    if a.digests:
        with open(os.path.join(a.orig, "sz2.bin"), "rb") as f:
            img = f.read()
        for kind, d in table_digests(img, {
                "io_code": IO_CODE, "build_code": BUILD_CODE, "title_code": TITLE_CODE,
                "title_hook": TITLE_HOOKS, "game_hook": GAME_HOOKS,
                "game_code": GAME_CODE, "shim_entries": SHIM_ENTRIES,
                "shim_vars": SHIM_VARS, "sound": SOUND}).items():
            print('    "%s": "%s",' % (kind, d))
        return
    try:
        r = link(**load(a.orig, a.preinit, a.layout), groups=parse_groups(a.groups))
    except LinkError as e:
        sys.exit("link: %s" % e)
    write(r, a.out)
    s = summary(r)
    print("link: game.bin $%X-$%X, link data to $%X; RAM image %d B, stack %d B, stubs %d B" % (
        GAME_ROM, r["rom_end"], r["linkdata_end"], len(r["ramimage"]), len(r["stack"]),
        len(r["stubs"])))
    print("link: patches %s, %d words; %d dead pointers, %d superseded, %d not emitted" % (
        ", ".join("%s %d" % kv for kv in sorted(s["sites"].items())), s["words"],
        s["dead_pointers"], len(s["superseded"]), s["pointer_words_not_emitted"]))
    print("link: RAM image %d runs, %d B in ROM; hook groups on: %s" % (
        len(r["ram_runs_list"]), len(r["ram_runs"]),
        ", ".join(g for g in GROUPS if r["groups"][g]) or "none"))


if __name__ == "__main__":
    main()
