"""v1.10's object layout for the Neo Geo: where every byte of the original's memory lives (the
v1.10 port's Plan 1 Task 8; v0.10's rules 1-5, with v1.10's addresses and its own rules below).

  .venv/bin/python -I tools/layout.py --orig build/orig --census data/census.json \\
      --preinit build/preinit --scenarios build/census/scen_*.json \\
      --out build/link/layout.json --md docs/notes/layout.md                       (make layout)

Inputs: sz2.bin/sz2.json (relocations) and inventory.json (build/orig), the census (data/census.json:
per-byte live / ROM candidate / init only / untouched, heap blocks and their classes, the replay
recorder's and the heap's writer pcs), the start-up snapshot (build/preinit: memory.bin [0, the
arena's end), below_base.bin, snapshot.json; base-0 offsets throughout), tools/v110.py (every
address), tools/shim_ram.py (the game's RAM window), and optionally the census's per-scenario files
(build/census/scen_*.json: which scenario each decision rests on).

Objects. Text is split into code runs and the data islands between them (bytes no decoded
instruction covers), the islands cut at every reference target (relocation targets, PC-relative
operands, snapshot pointers). Data and bss are cut at the relocation targets and at CUTS (the pool
patch's cut, the dropped objects' bounds, DEMO.REP's two pieces). Each heap block is its 12-byte
malloc header plus its data; the arena head, the gaps after bss and before the heap, the C stack
(its top STACK_SIZE bytes, the rest dead) and the command line / environment / PSP below the base
are objects of their own. Together they cover memory.bin once, plus the three pieces below the base.

v1.10's rules, before v0.10's (a fixed home beats every rule below):
  A. The pool patch (spec "Memory"): the pool is placed as POOL_CAP slots (POOL_RAM: 256 x $80 =
     32,768 bytes, one object) and the free-slot stack as POOL_CAP longs (FREE_STACK_RAM: 1,024);
     the slots and longs the patched build loop never makes are dropped (slots 256-382, longs
     256-383). The census ran with the patch, so it saw none of them written.
  B. Dropped with their writers (spec: no replays, no saves; the rotated-monitor layout is a
     non-goal): the recorder's buffer (REPLAY) and the recorder's first-frame flag ($82000);
     DEMO.REP's bytes in the buffer and its bounds ($3C21E, $3C226) stay, in ROM, and the demo's
     moving state (v110.DEMO_STATE, 14 bytes) goes to RAM (the attract demo plays DEMO.REP back:
     see layout.md; link.py's BUILD_CODE bypasses the record halves); the malloc arena's
     after-resume use (the arena head, the gaps, the free blocks
     stdio takes, every malloc header), written after the resume only by the saves (SAVE_PATH)
     and reachable otherwise only through exit and printf: CUTS, calls the linker makes no-ops
     or paths the port lacks, whose code is left out of the reachability below; PCG_DAT (XSP's pattern source: C-ROM on the Neo Geo) whose only writer
     is XSP's rotation option, in place. Every instruction that writes a dropped object is listed
     under dropped_writers in layout.json: the census's writer pcs (MAME's pc at the access, mapped
     back to the writing instruction: census_pc_insns) and the static scan's stores.
v0.10's rules, in order:
  1. Adjacent pieces of one array merge (merge_objects): a known array (KNOWN_ARRAYS); an access
     whose bytes cross a boundary; a displacement from a register holding an object's address that
     lands in another object; an indexed access (d8(An,Xn), d8(PC,Xn)) from a base, over the first
     element (the index's scale, found in the instructions before it: asl/lsl #k, add Xn,Xn, mulu
     #n); a census written-after-init run crossing a boundary. Merges stay inside one area (a census
     region, or one of rule A/B's pieces) and never take in code.
  2. A group any piece of which an instruction of the game or the XC library that can run after
     the resume point writes (static scan below; the port's reachability: _walk from
     tools/preinit.py's roots, CUTS left out) or that the census counts as game state (written after the resume by game,
     library or system code; census_report's "counted" owner) goes to RAM.
  3. XSP's text variables, its bss and the PCG_ALT / PCG_DAT heap blocks (anything only XSP's
     code wrote) go to the shim: no address in the game's RAM, every reference to SHIM_DEAD.
  4. The other malloc headers and free heap blocks, unreferenced gaps and the dead part of the
     stack are dropped (same treatment).
  5. Everything else (ROM candidates, init only, untouched, the heap blocks read after the resume
     or never touched: the tunes, the effects, the composite sprite table, the block the start-up
     builds) is ROM, holding its snapshot value. Code is ROM.

Static write scan (static_accesses): every decoded instruction outside XSP's text (XSP_TEXT: the
shim replaces it), every memory operand, with the 68000's write forms (move, clr, add/sub/and/or/
eor, neg/not/negx, addq/subq, bset/bclr/bchg, Scc, tas, movem, addx/subx/abcd/sbcd, ...; direction
from tools/inventory.py's _access). A destination counts when it is an absolute (relocated) or
PC-relative address, or an address register whose value a forward dataflow over the function knows
to be a program address: loaded by `lea abs,An` / `lea d(pc),An`, `move.l #abs,An` / `movea.l
#abs,An`, copied between registers, offset by lea d(An)/addq/subq/adda #, and carried into functions
reached only by direct calls (the meet of the callers' states). Loops make a register inexact (the
index is unknown): the store counts against the object the register started in. A register loaded
from a pointer variable counts only for pointers to the PSP, environment or command line. Stores
through registers the dataflow does not know are not resolved: those objects stay as the census
says.

Placement: text at GAME_ROM + offset (in place, so PC-relative code works), then the ROM objects
in original order (pieces adjacent in the original stay adjacent; an odd start keeps an odd
address), then SHIM_DEAD (SHIM_DEAD_SIZE bytes), all below ROM_END. RAM objects from RAM_LO in
original order the same way; ram_used is their extent (the memory gate, Task 9, takes it). The
stack's top STACK_SIZE bytes sit under STACK_TOP. Text variables placed in RAM leave their old bytes
in the text image; the instructions that reach them PC-relatively are listed in pcrel_fixups.
"""
import argparse
import bisect
import json
import os
import struct
import sys
from collections import Counter

import capstone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import census_report as cr  # noqa: E402
import inventory as inv  # noqa: E402
import shim_ram  # noqa: E402
import v110  # noqa: E402

GAME_ROM = 0x010000          # P-ROM address of the relocated text (the shim below it)
# The work RAM map is src/shim/shim.inc's, measured by tools/shim_ram.py: the game's window
# (GAME_RAM_LO .. GAME_RAM_HI, 44,374 bytes after Plan 1 Task 2), then the shim, then the stack's
# STACK_SIZE bytes under STACK_TOP.
_SHIM = shim_ram.measure()
RAM_LO = _SHIM["game_ram_lo"]
RAM_LIMIT = _SHIM["game_ram_hi"] - _SHIM["game_ram_lo"]
STACK_TOP = _SHIM["stack_top"]
STACK_SIZE = _SHIM["stack_bytes"]
ROM_END = 0x200000           # a 2 MB P-ROM read flat (spec, anti-goals: standard on AES and MVS)
SHIM_DEAD_SIZE = 64
XSP_TEXT = v110.XSP_TEXT     # XSP's code and text variables: the shim's
HEAP_HEADER = cr.HEAP_HEADER
CALLER_SAVED = ("d0", "d1", "d2", "a0", "a1", "a2")
# Rule A: the pool patch's 256 slots and their free-slot stack
POOL_RAM = (v110.POOL[0], v110.POOL[0] + v110.POOL_CAP * v110.SLOT)
FREE_STACK_RAM = (v110.FREE_STACK[0], v110.FREE_STACK[0] + 4 * v110.POOL_CAP)
# Rule A/B's fixed pieces: (lo, hi, area, home, why, writers group or None). DEMO.REP's two pieces
# are cut out of the recorder's buffer from the snapshot's pointers (demo_ranges); the demo's moving
# state (v110.DEMO_STATE) is RAM, the recorder's other state the record halves' only.
DEMO_STATE_WHY = ("the attract demo's moving state (v110.DEMO_STATE: %s): RAM, its playback and "
                  "init halves write it (v1.10 Plan 2)")
DEMO_STATE_NAMES = {0x3C222: "the buttons pointer", 0x3C22A: "the stick pointer",
                    0x81FFC: "the stick value and run", 0x82002: "the button frame count"}
BOUND_WHY = ("rule B: %s, DEMO.REP's bound as the start-up left it: ROM (only the record half and "
             "the DEMO.REP load and save write it; the record half's stores patched out)")
FIXED = [
    (POOL_RAM[1], v110.POOL[1], "pool_cut", "drop",
     "rule A: pool slots %d-%d, never built by the pool patch (%d slots)" % (
         v110.POOL_CAP, v110.POOL_SLOTS - 1, v110.POOL_CAP), "pool_cut"),
    (FREE_STACK_RAM[1], v110.FREE_STACK[1], "free_stack_cut", "drop",
     "rule A: free-slot stack longs %d-%d, never used by the pool patch" % (
         v110.POOL_CAP, (v110.FREE_STACK[1] - v110.FREE_STACK[0]) // 4 - 1), "free_stack_cut"),
] + [(a, a + n, "demo_state", "ram", DEMO_STATE_WHY % DEMO_STATE_NAMES[a], None)
     for a, n in v110.DEMO_STATE] + [
    (v110.DEMO_BUTTONS_PTR, v110.DEMO_BUTTONS_PTR + 4, "recorder_ptrs", "rom",
     BOUND_WHY % "the buttons' bound $3C21E (the lowest button byte)", "recorder_ptrs"),
    (v110.DEMO_STICK_END_PTR, v110.DEMO_STICK_END_PTR + 4, "recorder_ptrs", "rom",
     BOUND_WHY % "the stick's end $3C226 (the last stick byte)", "recorder_ptrs"),
    (v110.RECORDER_VARS[0], v110.RECORDER_VARS[0] + 2, "recorder_vars", "drop",
     "rule B: the record half's first-frame flag $82000: no replays (its init store patched "
     "out)", "recorder_vars"),
]
REPLAY_WHY = "rule B: the input recorder's buffer: no replays"
DEMO_WHY = ("rule B: DEMO.REP's %s, loaded into the recorder's buffer by the start-up: ROM (the attract "
            "demo reads it; the recorder's writes go)")
# census watched_writers' names -> the memory the census watched (the dropped objects in it, and
# the demo's state, RAM: dropped_writers lists only the stores into the dropped ones)
WATCHED = {"replay": v110.REPLAY, "recorder_vars": v110.RECORDER_VARS,
           "recorder_ptrs": v110.RECORDER_PTRS}
# Arrays known from the census and the disassembly (base-0 start, size, name).
KNOWN_ARRAYS = [
    (POOL_RAM[0], POOL_RAM[1] - POOL_RAM[0],
     "the object pool: %d slots x $80 (the pool patch)" % v110.POOL_CAP),
    (FREE_STACK_RAM[0], FREE_STACK_RAM[1] - FREE_STACK_RAM[0],
     "the free-slot pointer stack: %d longs (the pool patch)" % v110.POOL_CAP),
    (v110.SCORE_TABLE[0], v110.SCORE_TABLE[1] - v110.SCORE_TABLE[0], "the ranking's table, 10 x $18"),
] + [(a, n, "the attract demo's %s (one object)" % DEMO_STATE_NAMES[a]) for a, n in v110.DEMO_STATE]
# ROM tables kept whole at their offsets (base-0 lo, hi, shadows, why): tables indexed through forms
# the register scan does not follow (an immediate added to a computed index; a lea whose indexed use
# comes later), which rule 1 does not merge. place() puts their ROM pieces at the same distance from
# the table's start as in the original, so every index lands on its own entry. A piece with another
# home (RAM) keeps it for its absolute accesses and leaves a slot of its size in the block: link.py
# fills the slot with the piece's bytes as the snapshot holds them, relocated (layout.json
# rom_tables "shadows"). Each shadow is declared ({start: (size, why the slot's fixed bytes are what
# an index reads)}); place() refuses one not declared, or a declared one missing. unmerged_indexed()
# walks a base inside a table to the table's end only. v1.10 Plan 2 Task 8
# (docs/notes/v110-lockstep.md "Stage 1's difference (Task 8)": step 188).
ROM_TABLES = [
    (0x46460, 0x48960,
     {0x46860: (16, "entry 64: stored by the stage set-up $44A2 from loop 2 on; no indexed path "
                    "selects it: no object has type $40 ($6DA6), $1087A's +$78 is $101-$103 and "
                    "$EB48's $130-$13D (tests/tools/test_link.py test_type_64_never_indexed)")},
     "the object type table: 592 entries x 16 (+0 the handler long, +4 the spawn routine, +8 the "
     "score), indexed by an object's type at $EB48 (4(a4,d0.l), a4 = $46460), $1087A (add.l "
     "#$46464,d0: the spawn routine) and $6DA6 (add.l #$46468,d0: the score)"),
]
# The cuts (rule B and the port's reachability): calls the linker makes no-ops, or paths the port
# does not have; code reachable only through them is left out of the reachability rule 2 uses.
CUTS = dict(v110.SAVE_PATH)
CUTS.update({
    0x468E: "exit: the title menu's exit item ($3F4C; since 2026-11-30 not reached: exit returns to "
            "the title, link.py BUILD_CODE $3F48; the cabinet plan removes the item)",
    0x39B64: "the XC startup's exit after main returns (_EXIT: main never returns on the Neo Geo)",
    0x3966A: "printf (XC stdio to stdout: \"the C library's file I/O, malloc and printf go\", spec "
             "'How it's built'); called after the resume only to report an invalid effect or tune "
             "number ($34AE, $3500, $3590) and a failed fopen ($4712)",
})
# What link.py's BUILD_CODE puts at each cut's entry (v1.10 Plan 2 Task 2), and why that d0 (or
# trap) is what the callers need: each takes its nothing-saved / nothing-printed path, carries on.
CUT_RETURNS = {
    0xDBA: "moveq #0,d0; rts: its one caller, $2D38 (kakushi SAVE DEMO.REP), pops its argument and "
           "goes back to the menu loop ($2BEA) without reading d0",
    0x1106: "moveq #0,d0; rts (0, what fclose returns on success, the save's own return): its "
            "callers $1FA8 (after the name entry: tst.w -$A8(a6) next) and $2896 (the score reset, "
            "after $1140's copy: bra $2624 next) pop the argument and carry on without reading d0",
    0x3966A: "moveq #0,d0; rts (0 characters printed): its callers $34C4, $351A, $35BA (an effect "
             "or tune number out of range) pop and return at once, their valid paths returning no "
             "defined d0 either; $4734 (a failed fopen: only the saves', cut) goes on to its key "
             "wait and exit",
    0x468E: "illegal (vector 4 at that address): its callers (link.py TRAP_CUT_CALLERS) are main's "
            "jmp on the title menu's exit item ($3F4C, which link.py BUILD_CODE $3F48 makes "
            "unreachable: exit returns to the title, the user's ruling of 2026-11-30) and the failure "
            "paths of fopen ($474E), malloc ($4790) and a loader's size check ($5506), none reachable "
            "once main resumes",
    0x39B64: "illegal (vector 4 at that address): nothing reaches it once main resumes (main "
             "never returns on the Neo Geo)",
}
# Inventory pointers that are data, not code (reviewed): no function start for the port's walk.
NOT_CODE = {
    0x3BC64: "XC's errno table (`lea $3BC64,a0` at $3BC3E): decodes as code and runs into calloc",
}
# Reviewed verdicts on the indexed tables unmerged_indexed lists (v1.10 Plan 3 Task 1, ruling R10):
# {base object: "max $<hex> at $<pc>[, $<pc>...]: <why>"}. max: the highest byte offset from the
# base object's start any access reaches, its width included (the last byte); the pcs: the
# instructions that bound the index (in the review walk, review_reach), or the reason starts
# "start-up only" and no access is reached after the resume (then max is what the start-up code
# reaches, for the record).
# A base Plan 2's review named at an excluded word ("Carried from Plan 2's reviews") names the
# word it stops short of. "except R9 $pc, $pc": v110.POOL_CUT_READER's dead reads (unbounded).
# tests/tools/test_layout.py TestUnmergedReview checks the form, max < reach and the pcs.
UNMERGED_NOTES = {
    0x3C20E: "max $9 at $39E50, $45A8: $F4A remaps $456E(1)'s direction for the stick rotation option "
             "($4A114): stick(1) (0, or 1-9: $39E50 adds 5 to -4..4) or the keypad table "
             "$3CF86's byte (entries 0-9, $45A8); the remap table is 16 bytes",
    0x3C3B0: "max $39 at $16D4, $16F2, $16FA, $1702: the name entry's character grid, 2 rows x "
             "32: $199A reads row d6 x 32 + column d3, d3 0-25 ($16D4, $16F2 wrap it), d6 0-1 "
             "($16FA wraps 2 to 0, $1702 -1 to the rank flag -$a2, 0 or 1)",
    0x3C3F0: "max $FA at $1F4C, $1F6A: a random default name (rand & 15 at $1F4C, x 16) copied "
             "up to its NUL ($1F6A); each of the 16 names has its NUL within its 16 bytes, the "
             "last at +$A",
    0x3C7DC: "max $7 at $274E: SWAP $4A10C x 4 picks one of the 2 longs at $2488; its only store "
             "after the resume ($2752) keeps it 0-1 ($274E: & 1), its snapshot value 0",
    0x3C7F0: "max $7 at $26D6, $2726, $2776, $279E, $27C6: the ON/OFF string table (2 longs), "
             "indexed at $244A-$24DA by the CONFIG flags $4A112, $4A114, $4A10E, $4A116, $4A118 x "
             "4; each flag's only store after the resume is its toggle's & 1, the snapshot's "
             "values 0-1",
    0x3C812: "max $7 at $23F0: the level $4A0F8 & 1, x 4, picks one of the 2 longs at $2400",
    0x3C831: "max $F at $3174: the hex digits, indexed by d5 & 15 at $3176",
    0x3CF26: "max $17 at $264E: the CRTC set-up table (32 bytes a SCREEN mode): its only caller "
             "after the resume ($264E) clears SCREEN $4A0FA and passes it, 0; $2FA5C reads 10 "
             "words and the one at +$16",
    0x3CF86: "max $F at $458C: the keypad table, indexed by _BITSNS(7) >> 3 & 15 ($458C)",
    0x3D558: "max $23 at $530A: start-up only: the background file names' loop ($52E6: "
             "(a6)+ longs to $3D57C, $530A)",
    0x3D7BC: "max $3FF at $E832: a 256-long table read at the parent's byte angle x 4 "
             "($E832: +$55, moveq #0 first) and +2",
    0x3DFBC: "max $3FF at $1155E, $11564, $11626, $663C: the angle table's other copy (256 "
             "longs): each read at a byte angle x 4 and +2 (and.w #$ff / and.l #$ff before, or "
             "the field just stored masked: $11626; $6632's index is d2 & $FC, $663C)",
    0x3EBBE: "max $3FD at $6B0C, $6B40, $13B72, $14816, $1C9C0: the radius table's row 2 y "
             "words (256 longs, $3E3BC + $800 + 2): a byte angle x 4 ($6B0C: a byte; $13B72, "
             "$14816, $1C9C0: and.w #$ff, stored and reloaded at once)",
    0x3EC9E: "max $3D at $1E018, $1E036: row 2 entry $38 + rand & 15 ($1E018), its y word",
    0x3EFBE: "max $3FD at $117C8, $1180A, $148C6, $191C8: the radius table's row 3 y words: a "
             "byte angle x 4 (and.w #$ff at each)",
    0x3F3BE: "max $539 at $12BBE, $12BD6, $12CA4: min -$13C: the radius table's row 4 y words: a "
             "byte angle x 4 (and.w #$ff, a byte field), but $12BFE: atan ($12BBE: 0-255) plus "
             "or minus rand & $3F + $10 ($12BD6, $12CA4), -79 to 334, x 4: down into row 3's "
             "words and up into row 5's, the same ROM",
    0x3F7BE: "max $3FD at $24EEC, $24F1C: the radius table's row 5 y words: a byte angle x 4",
    0x3FFBE: "max $3FD at $67D8, $6806: the radius table's row 7 y words: a byte angle x 4 "
             "($67D8: a byte)",
    0x407BE: "max $3FD at $12DD4, $12DFE: the radius table's row 9 y words: a byte angle x 4",
    0x409BE: "max $5FD at $12D50, $12D6E: row $A's words at the byte angle +$55 ($12D50) x 4 "
             "($12D6E: a4 = $3E3BC + 4 x angle), +$2802 and +$2803",
    0x41FBE: "max $3FD at $16D1C, $16D58: the radius table's row $F y words: a byte angle x 4",
    0x427B8: "max $3 at $51B2: $5170 reads the radius table from row $10's last long down to "
             "$423B8 ((a0) and 2(a0), a0 - 4 each: $51B2), never above $427B8 + 3",
    0x433BE: "max $3FD at $1CBEE, $1CC40: the radius table's row $14 y words: a byte angle x 4",
    0x443BE: "max $3FD at $127EA, $12810: the radius table's row $18 y words: a byte angle x 4",
    0x46402: "max $7 at $555C: start-up only: the background's two file names ($548A: (a0, "
             "2 x d3), d3 2 then 0: $555C); short of $46860, entry 64's shadow",
    0x4642A: "max $7 at $53C6, $5452: start-up only: the background's two file names ($5410: "
             "(a0, d4), d4 4 then 0: $53C6, $5452); short of $46860, entry 64's shadow",
    0x46458: "max $7 at $53C6, $5452: start-up only: the background's two file names ($53DA: "
             "(a0, d4), d4 4 then 0: $53C6, $5452); short of $46860, entry 64's shadow",
    0x48960: "max $2B at $5C2A: start-up only (the blank routine $5A3A, not run on the Neo "
             "Geo): the flash $4A0BE 1-10 ($5C2A counts it to 10; the game stores 1), x 4, +2",
    0x49FB4: "max $EF at $1504, $1486, $1680, $19A8: the ranking's table, 10 x $18: the rank loop d7 "
             "0-9 ($1504); the shift down ($14C0's memmove, $1486) ends at $4A0A4; the name "
             "entry runs only for a rank ($1680), its characters at +8 + 0-11 and the terminator "
             "+9 ($19A8: the 12th ends it); $1226's display loop and $1F3A stay in entries 0-9",
    0x4A0A4: "max $277 at $DB96, $DBA2, $DC98: the fade stores the graphic palette buffer $4A11C "
             "(+$78) at a0 0-$1FE ($DC94); the other bases are leas of single variables ($4A0DC, "
             "$4A0EA, $4A0F8: (aN) only) and $14B8's memmove end (below the base); $5A3A's copy "
             "(512 bytes from $4A11C) is the blank routine, not run on the Neo Geo",
    0x4B31C: "max $1FF at $DB96, $DBA2, $DC98: the fade's other source (256 words), read at a0 "
             "0-$1FE ($DC32, $DC38, $DC5C), short of the sprite palette's request word $4B51C",
    0x4B51C: "max $201 at $1442, $DB96, $DBA2, $DC98: the request word, then the sprite palette "
             "buffer $4B51E stored at a0 0-$1FE ($143C, $DC2E: the loops as $4B71E's); its "
             "reader $5A3A (480 bytes from $4B53E) is the blank routine, not run on the Neo Geo",
    0x4B71E: "max $1FF at $1442, $DB96, $DBA2, $DC98: the sprite palette's source, 256 words: "
             "$13FE's loop a0 0-$1FE ($1442, cmpa #$200); the fade $DB60's a0 = 2 x ((d5 & 3) x "
             "64 + d6), d6 $3F-0 ($DB96, $DBA2, $DC98)",
    0x4B760: "max $1D at $5202, $521A: the 15 text colours (words: $5204's loop d3 1-15, $521A)",
    0x4B91E: "max $12E5 at $51B2, $11626, $6722, $6764, $6D02: [$4B91E, $4BD1E) is the scaled "
             "direction table (256 longs, built by $5170 from $4BD1A down: $51B2), read at a "
             "byte angle x 4 (and.w #$ff: $11626 and the others' masks); the 30 shots at $4BD1E "
             "+ slot x $80: the slot from the free-shot stack $904A0, whose only store $675A "
             "writes d4 29-0 ($6722, $6764), or $6CF6's argument (cmp.w #$1D: $6D02); fields to "
             "+$64 + 1; $5D0C's reset loop ends at slot 29's +$F",
    0x4CB9E: "max $3F at $5D12, $6722: slot 29 of the shots: $5D0C's and $671C's loops step -$80 "
             "from it ($5D12, $6722: 30 slots), fields to +$3E + 1",
    0x4CC9E: "max $7 at $631A: every lea $4CC9E is the player's {x, y, pt, info}: read or written "
             "as (aN) words, passed to xobj_set_st ($631A: its 8 bytes) or stored as a "
             "follower's anchor ($69C2)",
    0x4CD1E: "max $3FF at $407A, $40BC: the free-slot stack: the build loop fills 256 longs "
             "($407A, BUILD_CODE: #$101); the pop $40D2 at count - 1 after $40BC's beq (count "
             "1-256: $4080 #$100); the push $4126 at the count, at most 255 (one of the 256 "
             "slots is being returned)",
    0x4D39E: "max $7FFF at $407A, $40D2: the pool, 256 slots x $80: the build loop writes "
             "+$28/+$2A of slots 0-255 (BUILD_CODE's $407A: 256 slots: $7FAB); every other "
             "access goes through a slot pointer from the free-slot stack ($40D2: slots 0-255), "
             "an object's fields +$00-$7F: slot 255's last byte",
    0x5931E: "max $6B at $3D34, $5770: the scroll ring $5934A, 4 x 16 bytes at (step & 3) x 16 "
             "($3D34), +$C + 3; $56B2's page loop (d3 0 and 2: $5770) reads $59332 and $5933A "
             "+ 4 x page",
    0x61E80: "max $7F at $2FE3E, $2FE80: XSP's rotation option's buffer (the link cuts $2FD6A: "
             "BUILD_CODE rts): four 32-byte quarters at +0/$20/$40/$60, each written in 4 x 4 "
             "steps within its 32 bytes ($2FE3A, $2FE7C), copied back by movem (a1)+",
    0x61F84: "max -$1 at $3A008: start-up only: XC's atexit table, 32 longs read down from the "
             "base ($39FF4: -(a1); $3A008 cmp.l #$20)",
    0x61FFB: "max $163 at $D0E: start-up only: DEMO.REP's load (the stick run, $163 bytes from "
             "$61FFC, its count from the header, clamped at $CEA; $D12 makes its end pointer, "
             "$3C226); the demo's player reads the stick up to that pointer only (rule B)",
    0x8301A: "max $FFB at $34B6, $350C, $34EA, $3582: min $0: the 256 cues x 16: se_queue $34AE "
             "and se_play $3500 take a cue only when cmp.w #$FF passes ($34B6, $350C: a signed "
             "ble), then read to +$A + 1; the cue is never negative: se_queue's 246 callers push "
             "a constant 1-$FE, se_play's 13 push 4, $40 or $41, and $3582 passes the queued cue "
             "$8401A, which holds only se_queue's ($34EA) or 0; the loader $32F2 is start-up "
             "only",
    0x84014: "max $1 at $32FA, $330A: start-up only: the cues' priority clear ($32F2's loop, a0 "
             "0 down to -$FF0 by $10, cmpa #$F000), a word at $84014 + a0",
    0x8401E: "max $1FF at $35AC: the 64 tunes x 8 ($3590's cmp.w #$3F: $35AC), +4 + 3; it stops "
             "short of $8421E (the pacing block's last blank count, an excluded word); the "
             "loader $35EC ($375E, $37C0) is start-up only",
    0x8421A: "max $3 at $3602: start-up only: $35EC clears the tune table's longs from $8421A down "
             "($35FC; d0 0 to -$1F8, cmp.l #-$200: $3602)",
    0x8424A: "max $3FFF at $5972, $5998, $30238: the chips, 2 banks x 256 x 32: the bank $90462 "
             "is 0-1 ($5972 stores its argument, its callers push 1, 0, 1; $5998 clears it), the "
             "chip a cell word's low byte x 32 ($30238) read 32 bytes",
    0x8824A: "max $3FFF at $5972, $5998, $560E, $582C: the cells, 2 banks x 256 x 32: bank 0-1 "
             "(as the chips'), N a map byte & $FF ($560E, $582C), its 16 words read by $301F6",
    0x8C24C: "max $1 at $5464, $5552: start-up only: the two pages' map heights ((a4) words "
             "from $8C24C, then a4 - 2: $5552)",
    0x8C250: "max $1 at $546A, $5554: start-up only: the two pages' map widths ((a5) words "
             "from $8C250, then a5 - 2: $5554)",
    0x8C252: "max $3FFF at $55B2, $57A2, $55CC, $57C2, $56A2: the two pages' maps, $2000 each: "
             "((row word & $3FF) << 3) + (column & 7) ($55B2/$57A2 and $55CC/$57C2: the masks "
             "$90256 = $3FF, $90252 = 7 and the shift $9025A = 3, ROM since the start-up), + "
             "page x $2000 (page 0-1: $56A2, $5770)",
    0x90252: "max $3 at $5770, $56A2: the pages' column masks, (a1, d3/a6) with d3 and a6 0 or "
             "2 ($5770, $56A2); the start-up writes them ($5528)",
    0x90256: "max $3 at $5770, $56A2: the pages' row masks, (a1, d3/a6) with d3 and a6 0 or 2 "
             "($5770, $56A2); the start-up writes them ($5536)",
    0x9025A: "max $3 at $5770, $56A2: the pages' shifts, (a1, d3/a6) with d3 and a6 0 or 2 "
             "($5770, $56A2); the start-up writes them ($554E)",
    0x9025E: "max $1FB at $5770, $56A2, $57D0, $5790, $565E, $5652: the pages' scroll words "
             "((a3)+, (a3, a6) with a6 0-2: $56A2); the cell cache $90262 + page x $100 + row x "
             "16 + column: page 0-1 ($5770, $56A2), row 0-15 ($57D0: & $F; $565E), column 0-7 "
             "($5790: & 7; $5652)",
    0x90462: "max $79 at $5770, $6518, $658A, $6722, $6764: the scroll words at $9046A-$9047C "
             "indexed by d3 0 or 2 ($5770); the free-shot stack $904A0 (30 words) at its count "
             "- 1, the count 1-30 when read ($6518, $658A: >= 1; $6768 stores at most 30: $6722, "
             "$6764; every other store a decrement)",
    0x904EC: "max $9 at $1D8C, $1DBC, $1E04, $227C, $8558, $858A, $882C, $885E, $89FA, $8A2A, "
             "$8D62, $8DE8, $8F2A, $8F5A, $8F8A: the 5 path starts (words), read at k and k + 1 "
             "($15882, $1588C) with k the path number each of type $1A0's 15 spawns ($15808) "
             "stores in the template's +$64 just before the call: 0-3; type $1A1 ($158AC, from "
             "$15992) reads its parent's k ($159D6)",
    0x904FC: "max $1CC7 at $15BC6, $15BD0, $1588C: the path points (longs): $15B84 indexes only "
             "within [start, end) of its path ($15BC6, $15BD0), which $15808 sets from the "
             "starts at k and k + 1, - 1 ($15882-$15892), k 0-3: the last point $731",
    0x921D0: "max $40F at $39A9A: start-up only: XC's FILE table (40 x $1A): the start-up "
             "clears it ($39A92: $410 bytes, $39A9A); after the resume only $3B87A reads it, "
             "reached from XC's break handler $39B78 alone (_CTRLVC, set by DOS _INTVCS: no DOS "
             "on the Neo Geo calls it; the review walk leaves the DOS vectors out)",
    0x92252: "max $383 at $39F82, $39FAA: start-up only: XC's exit flush, 35 FILE entries x $1A "
             "from $92252 ($39F82 moveq #$22, $39FAA dbra), +$C + 3",
    0x92612: "max $3 at $3957C: start-up only: free()'s rover pointer, (a1) longs only",
    0x9262E: "max $13 at $39A86: start-up only: XC's handle table, 5 x 4 bytes set up at "
             "start-up ($39A86, cmp.w #5); its after-resume reader $3A650 is reached from the "
             "break handler $39B78 alone (_CTRLVC: no DOS on the Neo Geo calls it)",
    0x49DB4: "max $1FF at $34EFC: start-up only: never reached after the resume on the Neo Geo "
             "(the review walk): $34E66's index is a byte x 2 ($34EFC), $3673C's a match length "
             "- 3, x 2; the table ends the data at $49FB4, and no index from it is run to read "
             "$4A0BE, $4A0CC or $4A11A, the excluded words past it",
    # the radius and angle tables (v1.10 Plan 3 Task 1b): read by read in INDEX_SITES below
    0x3DBBC: "max $3FF at $67D8, $2C3CA, $2C5FE, $16558, $16898, $16CA6: the angle table, 256 "
             "longs, read at a byte angle x 4 and +2: 83 reads, each bounded in INDEX_SITES: 67 "
             "with the angle masked, or loaded as a byte, in the function ($67D8); 14 at an "
             "object's own +$54 (INDEX_OWN: types $241 and $1C1-$1C3, a byte whenever their "
             "handlers return: $2C3CA, $2C5FE, $16558, $16898, $16CA6); 2 in type $1C0's handler, "
             "never spawned (INDEX_NEVER); except R9 $F710, $F71C",
    0x3E3BC: "max $7FFF at $C2EE, $C2F6, $C380, $C446, $5CD0, $1197C: the radius table, 32 rows x "
             "256 longs (x, y words), read at (row x 256 + angle) x 4, +2: 248 reads, each "
             "bounded in INDEX_SITES: 188 with the row an immediate or masked and the angle "
             "masked, or a byte, in the function; 49 through an object's own field (INDEX_OWN: "
             "+$54 / +$56 a byte; the row +$6A at most 10 for types $139 / $13A: $1197C; +$7C >> "
             "3 at most 8 for $195) or a spawn request's (INDEX_REQUEST: the constants its "
             "callers store); the shots' 4 at the row $90484, the weapon table's 9-12 ($5CD0); "
             "the laser $C2D6's 2 at rows $C-$1F, a1 = d4 under its 7th argument ($C2EE, $C2F6, "
             "$C380, $C446): row 31, the table's last, the highest of all; 5 in types $193 and "
             "$1C0, never spawned (INDEX_NEVER)",
    0x3E7BE: "max $479 at $18F68, $18F76: min -$80: the radius table's row 1 y words: 74 reads at "
             "an angle x 4, each bounded in INDEX_SITES: 62 masked, or a byte, in the function, "
             "but $18FB4: the atan $2FB06's byte - $20 + rand & $3F ($18F68, $18F76), -32 to 286: "
             "down into row 0's words and up into row 2's, the same ROM; 11 through an object's "
             "own or a request's field (INDEX_OWN, INDEX_REQUEST); 1 in type $193's handler, "
             "never spawned (INDEX_NEVER)",
    0x403BE: "max $539 at $2B280, $2B298, $2B3CC: min -$13C: the radius table's row 8 y words: 17 "
             "reads at an angle x 4, each bounded in INDEX_SITES: 8 masked in the function, but "
             "$2B2C6: the atan's byte plus or minus rand & $3F + $10 ($2B280, $2B298, $2B3CC), "
             "-79 to 334 (as $3F3BE's $12BFE): into row 7's and row 9's words, the same ROM; 9 at "
             "an object's own +$54 (INDEX_OWN: types $1C2, $1C3, $241)",
    0x413BE: "max $3FD at $14460, $1446A, $1446E, $14472: the radius table's row $C y words: 7 "
             "reads at a byte angle x 4, each masked in its function (INDEX_SITES)",
    0x423BE: "max $3FD at $E914: the radius table's row $10 y words: 24 reads at a byte angle x "
             "4, each bounded in INDEX_SITES: 15 masked, or a byte ($E914), in the function; 7 at "
             "an object's own +$54 (INDEX_OWN: types $140, $1C1, $1C2, $241); 2 in type $1C0's "
             "handler, never spawned (INDEX_NEVER)",
    0x42BBE: "max $3FD at $1F288, $1F28A, $1F398: the radius table's row $12 y words: 5 reads at "
             "a byte angle x 4, each masked in its function (INDEX_SITES)",
    0x437BE: "max $BFD at $1F288, $1F28A, $1F398: the radius table's row $15 y words: 10 reads at "
             "a byte angle x 4, each masked in its function (INDEX_SITES); $1F472 reads row $17's "
             "($5C02 from the table's start: +$800 here), past its row, inside the radius table's "
             "ROM",
    0x44BBE: "max $3FD at $1F288, $1F28A, $1F29C: the radius table's row $1A y words: 4 reads at "
             "a byte angle x 4, each masked in its function (INDEX_SITES)",
    0x45BBE: "max $3FD at $16CA2, $16CA6, $16DB6: the radius table's row $1E y words: 4 reads at "
             "a byte angle x 4 (INDEX_SITES): 3 at type $1C3's own +$54 (INDEX_OWN: $16CA2, "
             "$16CA6), masked again ($16DB6), 1 masked in its function",
}
# Entries the review has not closed yet: {base object: what remains}. Empty since v1.10 Plan 3
# Task 1b; the whole-game lock-step waits on any entry here.
UNMERGED_PENDING = {}
# The radius and angle tables read by read (v1.10 Plan 3 Task 1b): the ten bases Task 1 left
# pending: 476 reads whose angle or row comes from an object's word or a local. {base object:
# {read pc: (lowest offset, highest offset, the instructions that bound it) or None}}: the offsets
# from the base object's start, the access's width included; the instructions: the mask (and #$FF,
# a byte load into a cleared register, the atan $2FB06's byte, a compare) or, for a value kept in a
# local, a field or a global across instructions, its stores. A read in a type's handler or spawn
# routine may also rest on the type's fields (INDEX_OWN, INDEX_REQUEST: then no instruction of its
# own need be listed). None: the read is in a routine of a type that is never spawned
# (INDEX_NEVER). The reads are the layout's (after the resume) and the ones it shows only as a base
# (the table in the index register: `move.w (a1, a0.l)`). How they were found: a scratch interval
# interpreter over the program (registers, frame and stack locals, each callee's saved registers
# from its own code), not kept; each row names the instructions it rests on, and
# tests/tools/test_layout.py TestIndexSites holds the rows against the real layout.
INDEX_SITES = {
    0x3DBBC: {
        0x65AA: (0x0, 0x3FD, (0x6512, 0x6598, 0x659A)),
        0x6838: (0x0, 0x3FD, (0x67D8,)),
        0x6846: (0x2, 0x3FF, (0x67D8,)),
        0x68C8: (0x0, 0x3FD, (0x6886,)),
        0x68D6: (0x2, 0x3FF, (0x6886,)),
        0xF7BE: (0x0, 0x3FD, (0xF7A4,)),
        0xF7CA: (0x2, 0x3FF, (0xF7A4,)),
        0x10DD2: (0x0, 0x3FD, (0x10DC2, 0x10DC4)),
        0x10DE2: (0x2, 0x3FF, (0x10DC2, 0x10DC4)),
        0x10F9A: (0x0, 0x3FD, (0x10F40,)),
        0x10FA8: (0x2, 0x3FF, (0x10F40,)),
        0x1117A: (0x0, 0x3FD, (0x11120,)),
        0x1118A: (0x2, 0x3FF, (0x11120,)),
        0x12D8E: (0x0, 0x3FD, (0x12D50,)),
        0x12D96: (0x2, 0x3FF, (0x12D50,)),
        0x12DC2: (0x0, 0x3FD, (0x12D50,)),
        0x12E20: (0x0, 0x3FD, (0x12DE2,)),
        0x12E28: (0x2, 0x3FF, (0x12DE2,)),
        0x12E54: (0x0, 0x3FD, (0x12E3C,)),
        0x12E5C: (0x2, 0x3FF, (0x12E3C,)),
        0x1358C: (0x0, 0x3FD, (0x13558,)),
        0x13598: (0x2, 0x3FF, (0x13558,)),
        0x1362E: (0x0, 0x3FD, (0x13614,)),
        0x1363A: (0x2, 0x3FF, (0x13614,)),
        0x13664: (0x0, 0x3FD, (0x1364E,)),
        0x13670: (0x2, 0x3FF, (0x1364E,)),
        0x154EE: (0x0, 0x3FD, (0x154BA,)),
        0x154FA: (0x2, 0x3FF, (0x154BA,)),
        0x15590: (0x0, 0x3FD, (0x15576,)),
        0x1559C: (0x2, 0x3FF, (0x15576,)),
        0x155C6: (0x0, 0x3FD, (0x155B0,)),
        0x155D2: (0x2, 0x3FF, (0x155B0,)),
        0x162BE: None,
        0x162CE: None,
        0x16570: (0x0, 0x3FD, (0x16554,)),
        0x16580: (0x2, 0x3FF, (0x16554,)),
        0x168B0: (0x0, 0x3FD, (0x16894,)),
        0x168C0: (0x2, 0x3FF, (0x16894,)),
        0x16CBE: (0x0, 0x3FD, (0x16CA2,)),
        0x16CD2: (0x2, 0x3FF, (0x16CA2,)),
        0x17798: (0x0, 0x3FD, (0x1775A, 0x1775C)),
        0x177A0: (0x2, 0x3FF, (0x1775A, 0x1775C)),
        0x177F6: (0x0, 0x3FD, (0x177B6, 0x177B8)),
        0x177FE: (0x2, 0x3FF, (0x177B6, 0x177B8)),
        0x17850: (0x0, 0x3FD, (0x17814, 0x17816)),
        0x17858: (0x2, 0x3FF, (0x17814, 0x17816)),
        0x1CC06: (0x0, 0x3FD, (0x1CBEE,)),
        0x1CC12: (0x2, 0x3FF, (0x1CBEE,)),
        0x1CC84: (0x0, 0x3FD, (0x1CBEE,)),
        0x1CC94: (0x2, 0x3FF, (0x1CBEE,)),
        0x1CD08: (0x0, 0x3FD, (0x1CBEE, 0x1CCA8)),
        0x1CD18: (0x2, 0x3FF, (0x1CBEE, 0x1CCA8)),
        0x1CD88: (0x0, 0x3FD, (0x1CBEE, 0x1CD2A)),
        0x1CD94: (0x2, 0x3FF, (0x1CBEE, 0x1CD2A)),
        0x1E792: (0x0, 0x3FD, (0x1E75E,)),
        0x1E79E: (0x2, 0x3FF, (0x1E75E,)),
        0x1E812: (0x0, 0x3FD, (0x1E7EC,)),
        0x1E81E: (0x2, 0x3FF, (0x1E7EC,)),
        0x258FC: (0x0, 0x3FD, (0x258E4,)),
        0x25908: (0x2, 0x3FF, (0x258E4,)),
        0x25948: (0x0, 0x3FD, (0x258E0, 0x2591E, 0x25A12)),
        0x25954: (0x2, 0x3FF, (0x258E0, 0x2591E, 0x25A12)),
        0x259CA: (0x0, 0x3FD, (0x258E0, 0x25A12)),
        0x259D6: (0x2, 0x3FF, (0x258E0, 0x25A12)),
        0x25A00: (0x0, 0x3FD, (0x258E0, 0x25A12)),
        0x2BDB6: (0x0, 0x3FD, ()),
        0x2BDBE: (0x2, 0x3FF, ()),
        0x2BE10: (0x0, 0x3FD, ()),
        0x2BE18: (0x2, 0x3FF, ()),
        0x2BEDA: (0x0, 0x3FD, (0x2BEA0,)),
        0x2BEE6: (0x2, 0x3FF, (0x2BEA0,)),
        0x2BF40: (0x0, 0x3FD, ()),
        0x2BF4C: (0x2, 0x3FF, ()),
        0x2BFCA: (0x2, 0x3FF, (0x2BF66, 0x2BFBA)),
        0x2C002: (0x0, 0x3FD, (0x2BF66, 0x2BFBA)),
        0x2C054: (0x0, 0x3FD, (0x2BF66, 0x2BFBA)),
        0x2C11C: (0x0, 0x3FD, (0x2C0DC,)),
        0x2C128: (0x2, 0x3FF, (0x2C0DC,)),
        0x2C182: (0x0, 0x3FD, ()),
        0x2C18E: (0x2, 0x3FF, ()),
        0x2C21C: (0x2, 0x3FF, (0x2C1A8, 0x2C20C)),
        0x2C24C: (0x0, 0x3FD, (0x2C1A8, 0x2C20C)),
        0x2C29E: (0x0, 0x3FD, (0x2C1A8, 0x2C20C)),
    },
    0x3E3BC: {
        0x2016: (0x1000, 0x13FD, (0x1FFE, 0x2002)),
        0x205E: (0x1000, 0x13FD, (0x1FFE, 0x2044)),
        0x20AA: (0x1000, 0x13FD, (0x1FFE, 0x2098)),
        0x20DE: (0x1000, 0x13FD, (0x1FFE, 0x20CE)),
        0x2116: (0x1000, 0x13FD, (0x1FFE, 0x2002)),
        0x2166: (0x1000, 0x13FD, (0x1FFE, 0x2156)),
        0x2190: (0x1000, 0x13FD, (0x1FFE, 0x2180)),
        0x21B8: (0x1000, 0x13FD, (0x1FFE, 0x2044)),
        0x21D2: (0x1000, 0x13FD, (0x1FFE, 0x2098)),
        0x5F52: (0x400, 0x7FD, (0x5F3C,)),
        0x65F6: (0x2400, 0x33FD, (0x5CB8, 0x5CD0, 0x5CFE, 0x5E0E, 0x63C4, 0x63CC, 0x6512, 0x6598,
            0x659A)),
        0x6602: (0x2402, 0x33FF, (0x5CB8, 0x5CD0, 0x5CFE, 0x5E0E, 0x63C4, 0x63CC, 0x6512, 0x6598,
            0x659A)),
        0x667A: (0x2400, 0x33FD, (0x5CB8, 0x5CD0, 0x5CFE, 0x5E0E, 0x63C4, 0x63CC, 0x6512, 0x6598,
            0x659A)),
        0x6686: (0x2402, 0x33FF, (0x5CB8, 0x5CD0, 0x5CFE, 0x5E0E, 0x63C4, 0x63CC, 0x6512, 0x6598,
            0x659A)),
        0x67FA: (0x1C00, 0x1FFD, (0x67D8,)),
        0x68A2: (0x1C00, 0x1FFD, (0x6886,)),
        0x6B2A: (0x800, 0xBFD, (0x6B0C,)),
        0xC3A4: (0x3002, 0x7FFF, (0xC2EE, 0xC2F6, 0xC2F8, 0xC380, 0xC398, 0xC444, 0xC446, 0xDA88,
            0xDA8C, 0xDAC2, 0xDAC6, 0xDCFE, 0xDD02, 0xDD64, 0xDD68, 0xDD94, 0xDD98)),
        0xC3A8: (0x3000, 0x7FFD, (0xC2EE, 0xC2F6, 0xC2F8, 0xC380, 0xC398, 0xC444, 0xC446, 0xDA88,
            0xDA8C, 0xDAC2, 0xDAC6, 0xDCFE, 0xDD02, 0xDD64, 0xDD68, 0xDD94, 0xDD98)),
        0xE922: (0x4000, 0x43FD, (0xE914,)),
        0xF5A8: (0x400, 0x7FD, (0xF590,)),
        0xF61A: (0x400, 0x7FD, (0xF58C, 0xF60A)),
        0xF7E2: (0x4000, 0x43FD, (0xF7A4,)),
        0x10532: (0x400, 0x7FD, (0x1050E,)),
        0x10606: (0x400, 0x7FD, (0x105D4,)),
        0x10840: (0x400, 0x7FD, (0x1080E,)),
        0x10E02: (0x400, 0x7FD, (0x10DC2, 0x10DC4)),
        0x10E26: (0x4000, 0x43FD, (0x10DC2, 0x10DC4)),
        0x10F58: (0x2000, 0x23FD, (0x10F40,)),
        0x11138: (0x1000, 0x13FD, (0x11120,)),
        0x11800: (0xC00, 0xFFD, (0x117C8,)),
        0x118E4: (0x400, 0x7FD, (0x118D0,)),
        0x119A0: (0x0, 0x2BFD, (0x1197C,)),
        0x119A6: (0x2, 0x2BFF, (0x1197C,)),
        0x11A94: (0x0, 0x2BFD, (0x11A60, 0x11A74)),
        0x11A9A: (0x2, 0x2BFF, (0x11A60, 0x11A74)),
        0x11B1C: (0x0, 0x2FFD, (0x11AFC,)),
        0x11B22: (0x2, 0x2FFF, (0x11AFC,)),
        0x11C8A: (0xC00, 0xFFD, (0x11C52,)),
        0x11D6E: (0x400, 0x7FD, (0x11D5A,)),
        0x11E32: (0x0, 0x2BFD, (0x11E0E,)),
        0x11E38: (0x2, 0x2BFF, (0x11E0E,)),
        0x11F26: (0x0, 0x2BFD, (0x11EF2, 0x11F06)),
        0x11F2C: (0x2, 0x2BFF, (0x11EF2, 0x11F06)),
        0x11FAE: (0x0, 0x2FFD, (0x11F8E,)),
        0x11FB4: (0x2, 0x2FFF, (0x11F8E,)),
        0x12746: (0x400, 0x7FD, (0x1271A,)),
        0x12802: (0x6000, 0x63FD, (0x127D8, 0x127E4, 0x127E6, 0x127EA)),
        0x12862: (0x6000, 0x63FD, (0x1284E,)),
        0x12990: (0x4000, 0x43FD, ()),
        0x12BEE: (0xEC4, 0x1539, (0x12BBE, 0x12BD6, 0x12CA4)),
        0x12C7C: (0x400, 0x13FD, (0x12C5E, 0x12C66)),
        0x12C82: (0x402, 0x13FF, (0x12C5E, 0x12C66)),
        0x12D80: (0x1000, 0x13FD, (0x12D50,)),
        0x12DB6: (0x2800, 0x2BFD, (0x12D50,)),
        0x12E10: (0x2400, 0x27FD, (0x12DD4,)),
        0x13090: (0x400, 0x7FD, (0x13076,)),
        0x1323E: (0x400, 0x7FD, (0x13224,)),
        0x134A4: (0x1000, 0x13FD, (0x13488,)),
        0x13580: (0x2000, 0x23FD, (0x13558,)),
        0x135D8: (0x4000, 0x43FD, (0x135AE,)),
        0x137AE: (0x400, 0x7FD, (0x13794,)),
        0x13912: (0x800, 0xBFD, (0x138F6,)),
        0x13A32: (0x400, 0x7FD, (0x13A0A, 0x13A14, 0x13AD0)),
        0x13B90: (0x800, 0xBFD, (0x13B72,)),
        0x13D42: None,
        0x13E84: None,
        0x13F1E: None,
        0x14154: (0x800, 0xBFD, (0x14138,)),
        0x141BA: (0x400, 0x7FD, (0x141AE,)),
        0x142C8: (0x1000, 0x13FD, (0x142A8, 0x142AE, 0x142BA)),
        0x143E4: (0xC00, 0xFFD, (0x143BA, 0x143C8, 0x143D2)),
        0x14486: (0x3000, 0x33FD, (0x14460, 0x1446A, 0x1446E, 0x14472)),
        0x144E4: (0x3000, 0x33FD, (0x144D0,)),
        0x14646: (0xC00, 0xFFD, (0x14606, 0x14622, 0x14632, 0x146AC)),
        0x14834: (0x800, 0xBFD, (0x14816,)),
        0x148E4: (0xC00, 0xFFD, (0x148C6,)),
        0x149F4: (0x0, 0x23FD, ()),
        0x14A08: (0x2, 0x23FF, ()),
        0x14AA8: (0x3000, 0x33FD, (0x14A7C, 0x14A86, 0x14A8A, 0x14A8E)),
        0x14B06: (0x3000, 0x33FD, (0x14AF2,)),
        0x14B72: (0x400, 0x7FD, (0x14B5C,)),
        0x14DD8: (0x800, 0xBFD, (0x14DC2, 0x14DC4)),
        0x14F8C: (0xC00, 0xFFD, (0x14F70,)),
        0x14FD0: (0x6000, 0x63FD, (0x14FB6, 0x14FBE)),
        0x15044: (0x400, 0x7FD, (0x15038,)),
        0x151A6: (0xC00, 0xFFD, (0x1517C, 0x1518A, 0x15194)),
        0x1520A: (0xC00, 0xFFD, (0x151F2, 0x151F8)),
        0x153FC: (0x1000, 0x13FD, (0x153E0,)),
        0x154E2: (0x2000, 0x23FD, (0x154BA,)),
        0x1553A: (0x4000, 0x43FD, (0x15510,)),
        0x15710: (0x400, 0x7FD, (0x156F6,)),
        0x16258: None,
        0x162EA: None,
        0x1659C: (0x4000, 0x43FD, (0x16554,)),
        0x1665C: (0x4000, 0x43FD, ()),
        0x168EE: (0x2000, 0x23FD, (0x16894, 0x168D2, 0x168D4)),
        0x16926: (0x2000, 0x23FD, (0x16894, 0x1690A, 0x1690C)),
        0x16956: (0x4000, 0x43FD, (0x16894, 0x1690A, 0x1693C)),
        0x16992: (0x4000, 0x43FD, (0x16894, 0x16974, 0x16976)),
        0x16A6A: (0x4000, 0x43FD, (0x16A52, 0x16A56)),
        0x16ACA: (0x4000, 0x43FD, (0x16AB6,)),
        0x16D00: (0x2000, 0x23FD, (0x16CA2, 0x16CE4, 0x16CE6)),
        0x16D38: (0x2000, 0x23FD, (0x16CA2, 0x16D1C, 0x16D1E)),
        0x16D68: (0x3C00, 0x3FFD, (0x16CA2, 0x16D1C, 0x16D4E)),
        0x16D9A: (0x3C00, 0x3FFD, (0x16CA2, 0x16D1C, 0x16D80)),
        0x16DD2: (0x7800, 0x7BFD, (0x16CA2, 0x16D1C, 0x16DB6)),
        0x16E06: (0x7800, 0x7BFD, (0x16CA2, 0x16D1C, 0x16DEC)),
        0x16ED0: (0x7800, 0x7BFD, (0x16C92, 0x16EA6, 0x16EAE, 0x16EBC, 0x16EBE, 0x16EC0)),
        0x16F3C: (0x7800, 0x7BFD, (0x16F28,)),
        0x17138: (0x400, 0x7FD, (0x17126, 0x17128)),
        0x171FE: (0x2000, 0x23FD, (0x171EA,)),
        0x17256: (0x2000, 0x23FD, (0x17242,)),
        0x174E2: (0x400, 0x7FD, (0x174D2,)),
        0x1751A: (0x5400, 0x57FD, (0x174F8,)),
        0x17590: (0x400, 0x7FD, (0x1757E, 0x17580)),
        0x175D4: (0x5400, 0x57FD, (0x175B0, 0x175B2)),
        0x1767C: (0x5400, 0x57FD, (0x17658, 0x1765A)),
        0x1778C: (0x3000, 0x33FD, (0x17770, 0x17772)),
        0x177EA: (0x3000, 0x33FD, (0x177CC, 0x177CE)),
        0x17846: (0x3000, 0x33FD, (0x17828, 0x1782A)),
        0x17894: (0x5400, 0x57FD, (0x17882,)),
        0x178BC: (0x400, 0x7FD, (0x17882,)),
        0x17912: (0x5400, 0x57FD, (0x178FE,)),
        0x1793A: (0x400, 0x7FD, (0x178FE,)),
        0x17994: (0x5400, 0x57FD, (0x17980,)),
        0x179BC: (0x400, 0x7FD, (0x17980,)),
        0x17A56: (0x5400, 0x57FD, (0x17A44,)),
        0x17B10: (0x5400, 0x57FD, (0x17AFC,)),
        0x17BCA: (0x5400, 0x57FD, (0x17BB6,)),
        0x17DD4: (0x400, 0x7FD, (0x17DC8,)),
        0x17F48: (0x4000, 0x41C1, (0x17F34,)),
        0x18106: (0x4000, 0x41C1, (0x180F8,)),
        0x1843A: (0x400, 0x7FD, (0x1842A, 0x1842C)),
        0x184CE: (0x400, 0x7FD, (0x184A4, 0x184B2, 0x184BC)),
        0x1890A: (0x400, 0x7FD, (0x188FA, 0x188FC)),
        0x18B78: (0x400, 0x7FD, (0x18B6A,)),
        0x18F9C: (0x380, 0x879, (0x18F68, 0x18F76)),
        0x191E6: (0xC00, 0xFFD, (0x191C8,)),
        0x19938: (0x400, 0x7FD, (0x1946E,)),
        0x199A4: (0x400, 0x7FD, (0x1946E,)),
        0x199F6: (0x400, 0x7FD, (0x1946E,)),
        0x19A66: (0x400, 0x7FD, (0x1946E,)),
        0x19EF6: (0x400, 0x7FD, (0x19EDC, 0x19EE8, 0x19EEA)),
        0x19F0E: (0x400, 0x7FD, (0x19EA8, 0x19EB0, 0x19EB2)),
        0x1A278: (0x400, 0x7FD, (0x1A252, 0x1A262, 0x1A264)),
        0x1B39E: (0x400, 0x7FD, (0x1B38C, 0x1B390, 0x1B392)),
        0x1B3C2: (0x400, 0x7FD, (0x1B3B0,)),
        0x1C9DE: (0x800, 0xBFD, (0x1C9C0,)),
        0x1CC58: (0x5000, 0x53FD, (0x1CBEE,)),
        0x1CC76: (0x5000, 0x53FD, (0x1CBEE,)),
        0x1CCDA: (0x5000, 0x53FD, (0x1CBEE, 0x1CCA8)),
        0x1CCFA: (0x5000, 0x53FD, (0x1CBEE, 0x1CCA8)),
        0x1CD5E: (0x5000, 0x53FD, (0x1CBEE, 0x1CD2A)),
        0x1CD7E: (0x5000, 0x53FD, (0x1CBEE, 0x1CD2A)),
        0x1CE1E: (0x400, 0x7FD, (0x1CDF4, 0x1CE10)),
        0x1CED2: (0x800, 0xBFD, (0x1CEC6,)),
        0x1CF3A: (0x6000, 0x63FD, (0x1CF28,)),
        0x1CFF4: (0x400, 0x7FD, (0x1CFCC, 0x1CFE6)),
        0x1D1D4: (0x500, 0x701, ()),
        0x1D214: (0x550, 0x661, ()),
        0x1D2E0: (0x400, 0x7FD, (0x1D2C8, 0x1D2CA)),
        0x1D91C: (0xAE4, 0xB21, (0x1D8FC,)),
        0x1E02E: (0x8E0, 0x91D, (0x1E01A,)),
        0x1E786: (0x2000, 0x23FD, (0x1E75E,)),
        0x1E7AC: (0x6002, 0x63FF, (0x1E75E,)),
        0x1E7BC: (0x6000, 0x63FD, (0x1E75E,)),
        0x1E806: (0x2000, 0x23FD, (0x1E7EC,)),
        0x1E82A: (0x6002, 0x63FF, (0x1E7EC,)),
        0x1E83C: (0x6000, 0x63FD, (0x1E7EC,)),
        0x1E99C: (0x400, 0x681, ()),
        0x1E9DC: (0x400, 0x681, ()),
        0x1EA80: (0x400, 0x7FD, (0x1EA68, 0x1EA6A)),
        0x1F158: (0x4000, 0x43FD, (0x1F140,)),
        0x1F1C4: (0x4000, 0x43FD, (0x1F1AA,)),
        0x1F2C0: (0x6800, 0x6BFD, (0x1F288, 0x1F28A, 0x1F29C)),
        0x1F30A: (0x6800, 0x6BFD, (0x1F288, 0x1F28A, 0x1F2EC)),
        0x1F362: (0x6800, 0x6BFD, (0x1F288, 0x1F28A, 0x1F32A)),
        0x1F3C4: (0x6800, 0x6BFD, (0x1F288, 0x1F28A, 0x1F398)),
        0x1F3F8: (0x5C02, 0x5FFF, (0x1F288, 0x1F28A, 0x1F32A)),
        0x1F40E: (0x5C00, 0x5FFD, (0x1F288, 0x1F28A, 0x1F32A)),
        0x1F456: (0x6000, 0x63FD, (0x1F288, 0x1F28A, 0x1F436)),
        0x1F486: (0x5C00, 0x5FFD, (0x1F288, 0x1F28A, 0x1F398)),
        0x1F4CC: (0x6000, 0x63FD, (0x1F288, 0x1F28A, 0x1F4AC)),
        0x1F53C: (0x4800, 0x4BFD, (0x1F288, 0x1F28A, 0x1F398)),
        0x1F576: (0x4800, 0x4BFD, (0x1F288, 0x1F28A, 0x1F398)),
        0x1F5D0: (0x4800, 0x4BFD, (0x1F288, 0x1F28A, 0x1F32A)),
        0x1F664: (0x6000, 0x63FD, (0x1F288, 0x1F28A, 0x1F4AC)),
        0x1F6CA: (0x4800, 0x4BFD, (0x1F288, 0x1F28A, 0x1F6A6)),
        0x1F78C: (0x4800, 0x4BFD, (0x1F288, 0x1F28A, 0x1F32A)),
        0x1F7B6: (0x6000, 0x63FD, (0x1F288, 0x1F28A, 0x1F436)),
        0x1F912: (0x400, 0x7FD, (0x1F8F2, 0x1F902, 0x1F904)),
        0x1FD82: (0x500, 0x601, (0x1FD64,)),
        0x1FDF8: (0x400, 0x7FD, (0x1FDEC,)),
        0x1FE26: (0x400, 0x7FD, (0x1FE08, 0x1FE16)),
        0x20A24: (0x400, 0x7FD, (0x209EA, 0x209FA, 0x209FC)),
        0x21404: (0x600, 0x601, ()),
        0x21444: (0x5C0, 0x6FD, ()),
        0x214EE: (0x400, 0x7FD, (0x214D6, 0x214D8)),
        0x21AB2: (0x400, 0x7FD, (0x21AA6,)),
        0x21F84: (0xC00, 0xFFD, (0x21F74, 0x21F76)),
        0x222C8: (0xC00, 0xFFD, (0x222B8, 0x222BA)),
        0x22850: (0x400, 0x7FD, (0x22844,)),
        0x228E0: (0xC00, 0xFFD, (0x228B6, 0x228C4, 0x228CE)),
        0x22B6E: (0x400, 0x7FD, (0x22B5C,)),
        0x243C0: (0x400, 0x7FD, (0x243A8, 0x243AA)),
        0x2492A: (0x400, 0x7FD, (0x248A4, 0x24918)),
        0x24F00: (0x1400, 0x17FD, (0x24EEC,)),
        0x24F84: (0x400, 0x7FD, (0x24F78,)),
        0x25452: (0x400, 0x7FD, (0x2543A, 0x2543C)),
        0x25720: (0x400, 0x7FD, (0x25714,)),
        0x257B0: (0xC00, 0xFFD, (0x25786, 0x25794, 0x2579E)),
        0x2584C: (0x5000, 0x53FD, (0x2583A,)),
        0x2593C: (0x4000, 0x43FD, (0x258E0, 0x2591E, 0x25A12)),
        0x25996: (0x5000, 0x53FD, (0x258E0, 0x25A12)),
        0x2599E: (0x5002, 0x53FF, (0x258E0, 0x25A12)),
        0x259B6: (0x5002, 0x53FF, (0x258E0, 0x25A12)),
        0x259BE: (0x5000, 0x53FD, (0x258E0, 0x25A12)),
        0x259E6: (0x7002, 0x73FF, (0x258E0, 0x25A12)),
        0x259F4: (0x7000, 0x73FD, (0x258E0, 0x25A12)),
        0x25B94: (0x400, 0x741, ()),
        0x25BDA: (0x4C0, 0x741, ()),
        0x25C20: (0x400, 0x6A1, ()),
        0x25D58: (0x400, 0x7FD, (0x25D3E, 0x25D40)),
        0x2642C: (0x400, 0x7FD, (0x26416, 0x2641A)),
        0x286A0: (0x400, 0x7FD, (0x2868A, 0x2868C)),
        0x2A31E: (0x400, 0x7FD, (0x2A308, 0x2A30A)),
        0x2B1D2: (0x400, 0x7FD, (0x2AE3C, 0x2B1B2, 0x2B1C0)),
        0x2B2B6: (0x1EC4, 0x2539, (0x2B280, 0x2B298, 0x2B3CC)),
        0x2B34A: (0x400, 0x23FD, (0x2B326, 0x2B32E)),
        0x2B350: (0x402, 0x23FF, (0x2B326, 0x2B32E)),
        0x2BE02: (0x4000, 0x43FD, ()),
        0x2BEB8: (0x4000, 0x43FD, (0x2BEA0,)),
        0x2BF32: (0x2000, 0x23FD, ()),
        0x2BFF6: (0x6000, 0x63FD, (0x2BF6E,)),
        0x2C048: (0x4000, 0x43FD, (0x2BF66, 0x2BFBA)),
        0x2C09E: (0x6000, 0x63FD, (0x2BF66, 0x2C06E)),
        0x2C0F4: (0x4000, 0x43FD, (0x2C0DC,)),
        0x2C174: (0x2000, 0x23FD, ()),
        0x2C244: (0x6000, 0x63FD, (0x2C1BC,)),
        0x2C294: (0x4000, 0x43FD, (0x2C1A8, 0x2C20C)),
        0x2C2EA: (0x6000, 0x63FD, (0x2C1A8, 0x2C2B8)),
        0x2C362: (0x400, 0x7FD, (0x2C350,)),
        0x2C404: (0x400, 0x7FD, (0x2C39C, 0x2C3AA, 0x2C3C6)),
        0x2C64A: (0x2000, 0x23FD, ()),
        0x2C6A4: (0x2000, 0x23FD, ()),
        0x2C6EE: (0x2000, 0x23FD, ()),
        0x2C75E: (0x400, 0x7FD, (0x2C740,)),
    },
    0x3E7BE: {
        0x5F62: (0x0, 0x3FD, (0x5F3C,)),
        0xF5BA: (0x0, 0x3FD, (0xF590,)),
        0xF62A: (0x0, 0x3FD, (0xF58C, 0xF60A)),
        0x10556: (0x0, 0x3FD, (0x1050E,)),
        0x1062A: (0x0, 0x3FD, (0x105D4,)),
        0x10856: (0x0, 0x3FD, (0x1080E,)),
        0x10E12: (0x0, 0x3FD, (0x10DC2, 0x10DC4)),
        0x11900: (0x0, 0x3FD, (0x118F0,)),
        0x11D8A: (0x0, 0x3FD, (0x11D7A,)),
        0x12756: (0x0, 0x3FD, (0x1271A,)),
        0x130A8: (0x0, 0x3FD, (0x13076,)),
        0x137C2: (0x0, 0x3FD, (0x13794,)),
        0x13A46: (0x0, 0x3FD, (0x13A0A, 0x13A14, 0x13AD0)),
        0x13E98: None,
        0x141E0: (0x0, 0x3F9, (0x141D2,)),
        0x1506A: (0x0, 0x3F9, (0x1505C,)),
        0x15724: (0x0, 0x3FD, (0x156F6,)),
        0x1715A: (0x0, 0x3FD, (0x17146, 0x17148)),
        0x178C2: (0x0, 0x3FD, (0x17882,)),
        0x17940: (0x0, 0x3FD, (0x178FE,)),
        0x179C2: (0x0, 0x3FD, (0x17980,)),
        0x17DF2: (0x0, 0x3F9, (0x17DE4,)),
        0x1845C: (0x0, 0x3FD, (0x1844A,)),
        0x184E4: (0x0, 0x3FD, (0x184A4, 0x184B2, 0x184BC)),
        0x18928: (0x0, 0x3FD, (0x1891A,)),
        0x18BA6: (0x0, 0x3FD, (0x18B6A,)),
        0x18FB4: (-0x80, 0x479, (0x18F68, 0x18F76)),
        0x1995C: (0x0, 0x3FD, (0x1946E,)),
        0x199B8: (0x0, 0x3FD, (0x1946E,)),
        0x19A0A: (0x0, 0x3FD, (0x1946E,)),
        0x19A92: (0x0, 0x3FD, (0x1946E,)),
        0x19EC6: (0x0, 0x3FD, (0x19EA8, 0x19EB0, 0x19EB2)),
        0x19F32: (0x0, 0x3FD, (0x19F16, 0x19F22, 0x19F24)),
        0x1A02E: (0x0, 0x3FD, (0x1A020,)),
        0x1A2A0: (0x0, 0x3FD, (0x1A28E,)),
        0x1A88C: (0x0, 0x3FD, (0x1A87C,)),
        0x1B3E4: (0x0, 0x3FD, (0x1B3B0,)),
        0x1CE3C: (0x0, 0x3FD, (0x1CDF4, 0x1CE10)),
        0x1D012: (0x0, 0x3FD, (0x1CFCC, 0x1CFE6)),
        0x1D1F4: (0x100, 0x301, ()),
        0x1D232: (0x150, 0x261, ()),
        0x1D304: (0x0, 0x3FD, (0x1D2F2,)),
        0x1E9BC: (0x0, 0x281, ()),
        0x1E9FA: (0x0, 0x281, ()),
        0x1EAA2: (0x0, 0x3FD, (0x1EA94,)),
        0x1F93E: (0x0, 0x3FD, (0x1F926, 0x1F92E, 0x1F930)),
        0x20A4A: (0x0, 0x3FD, (0x20A32, 0x20A3A, 0x20A3C)),
        0x21424: (0x200, 0x201, ()),
        0x21462: (0x1C0, 0x2FD, ()),
        0x21510: (0x0, 0x3FD, (0x21502,)),
        0x21AE6: (0x0, 0x3FD, (0x21AD4, 0x21AD6)),
        0x21EDC: (0x0, 0x3FD, (0x21ECE,)),
        0x21F2C: (0x0, 0x3FD, (0x21F1E,)),
        0x22872: (0x0, 0x3F9, (0x22864,)),
        0x22B9E: (0x0, 0x3FD, (0x22B8C, 0x22B8E)),
        0x22BFA: (0x0, 0x3FD, (0x22BE6, 0x22BE8)),
        0x243E4: (0x0, 0x3FD, (0x243D2,)),
        0x24954: (0x0, 0x3FD, (0x248A4, 0x24942, 0x24944)),
        0x24FA2: (0x0, 0x3F9, (0x24F94,)),
        0x25478: (0x0, 0x3FD, (0x25466,)),
        0x25742: (0x0, 0x3F9, (0x25734,)),
        0x25BB4: (0x0, 0x341, ()),
        0x25BFA: (0xC0, 0x341, ()),
        0x25C3E: (0x0, 0x2A1, ()),
        0x25D80: (0x0, 0x3FD, (0x25D6E, 0x25D70)),
        0x26458: (0x0, 0x3FD, (0x26416, 0x26446, 0x26448)),
        0x26496: (0x0, 0x3FD, (0x26482, 0x26484)),
        0x264C6: (0x0, 0x3FD, (0x264A4, 0x264B4, 0x264B6)),
        0x28666: (0x0, 0x3FD, (0x28658,)),
        0x2A2EC: (0x0, 0x3FD, (0x2A2DE,)),
        0x2B200: (0x0, 0x3FD, (0x2AE3C, 0x2B1B2, 0x2B1EE, 0x2B1F0)),
        0x2C37C: (0x0, 0x3F9, (0x2C36E,)),
        0x2C41C: (0x0, 0x3FD, (0x2C39C, 0x2C3AA, 0x2C3C6)),
        0x2C772: (0x0, 0x3FD, (0x2C740,)),
    },
    0x403BE: {
        0x10F6E: (0x0, 0x3FD, (0x10F40,)),
        0x1358A: (0x0, 0x3FD, (0x13558,)),
        0x154EC: (0x0, 0x3FD, (0x154BA,)),
        0x168F8: (0x0, 0x3FD, (0x16894, 0x168D2, 0x168D4)),
        0x16930: (0x0, 0x3FD, (0x16894, 0x1690A, 0x1690C)),
        0x16D0A: (0x0, 0x3FD, (0x16CA2, 0x16CE4, 0x16CE6)),
        0x16D42: (0x0, 0x3FD, (0x16CA2, 0x16D1C, 0x16D1E)),
        0x17216: (0x0, 0x3FD, (0x171EA,)),
        0x1726E: (0x0, 0x3FD, (0x17242,)),
        0x1E78E: (0x0, 0x3FD, (0x1E75E,)),
        0x1E80E: (0x0, 0x3FD, (0x1E7EC,)),
        0x2B2C6: (-0x13C, 0x539, (0x2B280, 0x2B298, 0x2B3CC)),
        0x2BF12: (0x0, 0x3FD, ()),
        0x2C154: (0x0, 0x3FD, ()),
        0x2C666: (0x0, 0x3FD, ()),
        0x2C6C0: (0x0, 0x3FD, ()),
        0x2C70A: (0x0, 0x3FD, ()),
    },
    0x413BE: {
        0x1449E: (0x0, 0x3FD, (0x14460, 0x1446A, 0x1446E, 0x14472)),
        0x144FC: (0x0, 0x3FD, (0x144D0,)),
        0x14AC0: (0x0, 0x3FD, (0x14A7C, 0x14A86, 0x14A8A, 0x14A8E)),
        0x14B1E: (0x0, 0x3FD, (0x14AF2,)),
        0x17796: (0x0, 0x3FD, (0x17770, 0x17772)),
        0x177F4: (0x0, 0x3FD, (0x177CC, 0x177CE)),
        0x1784E: (0x0, 0x3FD, (0x17828, 0x1782A)),
    },
    0x423BE: {
        0xE93A: (0x0, 0x3FD, (0xE914,)),
        0xF7EE: (0x0, 0x3FD, (0xF7A4,)),
        0x10E2C: (0x0, 0x3FD, (0x10DC2, 0x10DC4)),
        0x129A0: (0x0, 0x3FD, ()),
        0x135CC: (0x0, 0x3FD, (0x135AE,)),
        0x1552E: (0x0, 0x3FD, (0x15510,)),
        0x1626C: None,
        0x162EE: None,
        0x165A0: (0x0, 0x3FD, (0x16554,)),
        0x16672: (0x0, 0x3FD, ()),
        0x16960: (0x0, 0x3FD, (0x16894, 0x1690A, 0x1693C)),
        0x1699A: (0x0, 0x3FD, (0x16894, 0x16974, 0x16976)),
        0x16A82: (0x0, 0x3FD, (0x16A52, 0x16A56)),
        0x16AE2: (0x0, 0x3FD, (0x16AB6,)),
        0x17F66: (0x0, 0x1C1, (0x17F34,)),
        0x1812C: (0x0, 0x1C1, (0x180F8,)),
        0x1F172: (0x0, 0x3FD, (0x1F140,)),
        0x1F1DC: (0x0, 0x3FD, (0x1F1AA,)),
        0x25946: (0x0, 0x3FD, (0x258E0, 0x2591E, 0x25A12)),
        0x2BDE6: (0x0, 0x3FD, ()),
        0x2BECA: (0x0, 0x3FD, (0x2BEA0,)),
        0x2C030: (0x0, 0x3FD, (0x2BF66, 0x2BFBA)),
        0x2C106: (0x0, 0x3FD, (0x2C0DC,)),
        0x2C27C: (0x0, 0x3FD, (0x2C1A8, 0x2C20C)),
    },
    0x42BBE: {
        0x1F52A: (0x0, 0x3FD, (0x1F288, 0x1F28A, 0x1F398)),
        0x1F590: (0x0, 0x3FD, (0x1F288, 0x1F28A, 0x1F398)),
        0x1F5EE: (0x0, 0x3FD, (0x1F288, 0x1F28A, 0x1F32A)),
        0x1F6BA: (0x0, 0x3FD, (0x1F288, 0x1F28A, 0x1F6A6)),
        0x1F778: (0x0, 0x3FD, (0x1F288, 0x1F28A, 0x1F32A)),
    },
    0x437BE: {
        0x1750C: (0x0, 0x3FD, (0x174F8,)),
        0x175C2: (0x0, 0x3FD, (0x175B0, 0x175B2)),
        0x1766E: (0x0, 0x3FD, (0x17658, 0x1765A)),
        0x178AA: (0x0, 0x3FD, (0x17882,)),
        0x17928: (0x0, 0x3FD, (0x178FE,)),
        0x179AA: (0x0, 0x3FD, (0x17980,)),
        0x17A6E: (0x0, 0x3FD, (0x17A44,)),
        0x17B28: (0x0, 0x3FD, (0x17AFC,)),
        0x17BE2: (0x0, 0x3FD, (0x17BB6,)),
        0x1F472: (0x800, 0xBFD, (0x1F288, 0x1F28A, 0x1F398)),
    },
    0x44BBE: {
        0x1F2CA: (0x0, 0x3FD, (0x1F288, 0x1F28A, 0x1F29C)),
        0x1F314: (0x0, 0x3FD, (0x1F288, 0x1F28A, 0x1F2EC)),
        0x1F344: (0x0, 0x3FD, (0x1F288, 0x1F28A, 0x1F32A)),
        0x1F3AE: (0x0, 0x3FD, (0x1F288, 0x1F28A, 0x1F398)),
    },
    0x45BBE: {
        0x16DDC: (0x0, 0x3FD, (0x16CA2, 0x16D1C, 0x16DB6)),
        0x16E0E: (0x0, 0x3FD, (0x16CA2, 0x16D1C, 0x16DEC)),
        0x16EEA: (0x0, 0x3FD, (0x16C92, 0x16EA6, 0x16EAE, 0x16EBC, 0x16EBE, 0x16EC0)),
        0x16F54: (0x0, 0x3FD, (0x16F28,)),
    },
}
# An object's own fields, by type: {type: {field: (lowest, highest, the instructions)}}: the range
# the field keeps whenever the type's handler returns. It rests on: (1) an object running the type's
# handler was made by the type's spawn routine (the one reader of its table long, the one store of
# its number to +$22); (2) every store of the game to these fields is through a handler's own
# object or a spawn routine's new object (test_object_fields_stored_by_their_own_type: but two
# clears of +$6A), so only the type's own routines write them; (3) the instructions listed: the
# spawn routine's store (a constant, a masked value, or a request field: INDEX_REQUEST) and the
# handler's stores, each masked before the handler returns (a handler that adds to +$54 masks it
# on every path before its epilogue; the death paths free the object). +$6A of types $139 / $13A
# (the radius row): 3 at the spawn; state $10 lowers it while over 1; state $18, entered with +$7C
# cleared, adds 1 at most once a pass and ends after 5 passes; state $20 adds 1 while under 10.
# +$7C of type $195: the range while its state +$7A is $20 (entered with +$7C cleared, one more a
# pass, state $30 once over $40), the only state that reads it as a row (+$7C >> 3).
INDEX_OWN = {
    0x139: {
        0x54: (0, 255, (0x117C8, 0x117EE, 0x11A74, 0x11A78, 0x11AFC, 0x11B00)),
        0x6A: (0, 10, (0x117BE, 0x11A60, 0x11A68, 0x11AF0, 0x11ADA, 0x11B54, 0x11B5C, 0x1197C,
            0x11984)),
    },
    0x13A: {
        0x54: (0, 255, (0x11C52, 0x11C78, 0x11F06, 0x11F0A, 0x11F8E, 0x11F92)),
        0x6A: (0, 10, (0x11C48, 0x11EF2, 0x11EFA, 0x11F82, 0x11F6C, 0x11FE6, 0x11FEE, 0x11E0E,
            0x11E16)),
    },
    0x140: {
        0x54: (0, 255, (0x1271A, 0x1271E, 0x1961E)),
    },
    0x195: {
        0x56: (0, 255, (0x14606, 0x14622, 0x1462C, 0x14660, 0x146AC, 0x14816, 0x1481A, 0x148C6,
            0x148CA, 0x149A0, 0x149B8)),
        0x7C: (0, 64, (0x149BE, 0x14932, 0x14A26, 0x14A2A, 0x14A32)),
    },
    0x1C1: {
        0x54: (0, 255, (0x16440, 0x16554, 0x16558, 0x1D70A, 0x1D74E, 0x1DE26, 0x1DE6A)),
    },
    0x1C2: {
        0x54: (0, 255, (0x16776, 0x16894, 0x16898, 0x24318, 0x24334, 0x2434A, 0x24360)),
    },
    0x1C3: {
        0x54: (0, 255, (0x16BC4, 0x16CA2, 0x16CA6, 0x242D0, 0x242F0)),
    },
    0x241: {
        0x54: (0, 255, (0x2BD1E, 0x2BD40, 0x2C39C, 0x2C3AA, 0x2C3C6, 0x2C3CA, 0x2C468, 0x2C46C,
            0x2C4E6, 0x2C4EA, 0x2C5D0, 0x2C5DE, 0x2C5FA, 0x2C5FE)),
    },
}
# A spawn request's fields, by type: {type: (calls, {field: (lowest, highest, the stores)})}: what
# every caller of the type's spawn routine stores in the request (the $80-byte structure on its
# frame whose address it pushes) before the call. The routine is referenced by its table entry and
# by these direct calls alone, and the table's indexed callers select other types ($EB48:
# $130-$13D, $1087A: $101-$103).
INDEX_REQUEST = {
    0x140: (1, {
        0x54: (0, 255, (0x1961E,)),
    }),
    0x1C1: (12, {
        0x54: (136, 240, (0x1D70A, 0x1D74E, 0x1DE26, 0x1DE6A)),
    }),
    0x1C2: (4, {
        0x54: (80, 176, (0x24318, 0x24334, 0x2434A, 0x24360)),
    }),
    0x1C3: (2, {
        0x54: (128, 128, (0x242D0, 0x242F0)),
    }),
    0x20A: (8, {
        0x54: (64, 192, (0x9730, 0x9770, 0xA2AC, 0xA2EC, 0xA34C, 0xA38C, 0xA3EC, 0xA42C)),
        0x56: (84, 152, (0x9736, 0x9776, 0xA2B2, 0xA2F2, 0xA352, 0xA392, 0xA3F2, 0xA432)),
    }),
    0x20E: (12, {
        0x54: (0, 160, (0x1A4C, 0x1A84, 0x1AB2, 0x91AA, 0x9244, 0x92F2, 0x99F4, 0x9A64, 0x9AFC,
            0x9CF8, 0x9D76, 0x9DF2)),
        0x56: (0, 160, (0x1A52, 0x1A8A, 0x1AB6, 0x91B0, 0x924A, 0x92F8, 0x99FA, 0x9A6A, 0x9B02,
            0x9CFE, 0x9D7C, 0x9DF8)),
    }),
    0x212: (15, {
        0x54: (128, 128, (0xB128, 0xB168, 0xB5A2, 0xB5EE, 0xB63A, 0xBAB0, 0xBAF0, 0xBF80, 0xBFC0,
            0xC000, 0xC060, 0xC0A0, 0xC0E0, 0xC120, 0xC160)),
        0x56: (112, 191, (0xB12E, 0xB16E, 0xB5AE, 0xB5FA, 0xB640, 0xBAB6, 0xBAF6, 0xBF86, 0xBFC6,
            0xC006, 0xC066, 0xC0A6, 0xC0E6, 0xC126, 0xC166)),
    }),
    0x21F: (6, {
        0x54: (0, 208, (0x730E, 0x735A, 0x8FFE, 0x904E, 0xB220, 0xB278)),
        0x56: (48, 208, (0x7318, 0x7364, 0x900A, 0x905A, 0xB22C, 0xB284)),
        0x58: (0, 168, (0x7324, 0x7370, 0x9016, 0x9066, 0xB238, 0xB290)),
    }),
}
# Types never spawned: the spawn routine is referenced by its table entry alone (no call, no other
# pointer), the table's indexed callers select other types, and the handler is installed by that
# routine alone: their reads never run.
INDEX_NEVER = {
    0x193: "its spawn routine $13CD8 has no caller: handler $13DAE never runs",
    0x1C0: "its spawn routine $160BA has no caller: handler $1616A never runs",
}
HOMES = ["ram", "rom", "shim", "drop", "stack"]
STARTUP_NOTE = ("; stored only by code that cannot run after the resume on the Neo Geo (the "
                "start-up, or the cuts)")
# The coarse census's "1,715-byte malloc block above the image" (docs/notes/v110-recon.md, the
# spec's "Memory"): bytes $11F7C2-$11FED3 of build/v110/census's two maps, the heap block at
# $11F7B6 (data $11F7C2-$11FEDB): named from the snapshot.
COARSE_1715 = (0x11F7C2, 0x11FED4)

_md = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_BIG_ENDIAN | capstone.CS_MODE_M68K_000)
_md.detail = True


def _insn_text(img, at):
    """(text, size) of the instruction at `at` as capstone prints it, or (None, 0). Code is
    matched by its decoded form: no original bytes in the repository."""
    for i in _md.disasm(bytes(img[at:at + 10]), at):
        return ("%s %s" % (i.mnemonic, i.op_str)).strip(), i.size
    return None, 0


# ------------------------------------------------------------------------- static access scan

def _prog_val(img, relocs, ins, op):
    """The program address an abs or immediate operand holds, if relocated in this instruction."""
    if op.kind not in ("abs", "imm"):
        return None
    v = op.val & 0xFFFFFFFF
    return v if inv._is_prog_abs(img, ins, relocs, v) else None


def _transfer(img, relocs, outside, ins, st):
    """Register state after `ins`: {reg: (program address, exact)} (a7 is never tracked)."""
    st = dict(st)
    mn, ops = ins.mn, ins.ops
    if mn in ("link", "unlk"):
        st.pop(ops[0].reg, None)
        return st
    if mn in ("dos", "fefunc", "trap", "jsr", "bsr"):
        for r in CALLER_SAVED:
            st.pop(r, None)
        return st
    for op in ops:
        if op.kind in ("postinc", "predec") and op.reg in st:
            v, e = st[op.reg]
            if mn == "movem":
                st[op.reg] = (v, False)
            elif e:
                n = inv._size(ins)
                st[op.reg] = (v + (n if op.kind == "postinc" else -n), True)
    if mn == "movem" and ops and ops[-1].kind == "regs":
        bits = ops[-1].val
        for i in range(16):
            if bits >> i & 1:
                st.pop(("d%d" % i) if i < 8 else ("a%d" % (i - 8)), None)
        return st
    if mn == "exg":
        x, y = ops[0].reg, ops[1].reg
        vx, vy = st.pop(x, None), st.pop(y, None)
        if vx:
            st[y] = vx
        if vy:
            st[x] = vy
        return st
    if len(ops) != 2 or ops[1].kind not in ("areg", "dreg"):
        if len(ops) == 1 and ops[0].kind in ("areg", "dreg"):
            st.pop(ops[0].reg, None)
        return st
    src, dst = ops
    d = dst.reg
    cur = st.get(d)
    new = None
    if mn == "lea":
        if src.kind == "abs":
            v = _prog_val(img, relocs, ins, src)
            new = (v, True) if v is not None else None
        elif src.kind == "pcrel":
            new = (src.val, True)
        elif src.kind == "disp" and src.reg in st:
            v, e = st[src.reg]
            new = (v + src.val, True) if e else (v, False)
        elif src.kind == "ind" and src.reg in st:
            new = st[src.reg]
        elif src.kind == "idx" and src.reg in st:
            new = (st[src.reg][0] + src.val, False) if st[src.reg][1] else (st[src.reg][0], False)
        elif src.kind == "pcidx":
            new = (src.val, False)
    elif mn in ("move", "movea") and ins.sz == "l":
        if src.kind == "imm":
            v = _prog_val(img, relocs, ins, src)
            new = (v, True) if v is not None else None
        elif src.kind in ("areg", "dreg") and src.reg in st:
            new = st[src.reg]
        elif src.kind == "abs" and outside:
            v = _prog_val(img, relocs, ins, src)
            if v is not None and v in outside:
                new = (outside[v], True)
    elif mn in ("add", "adda", "addi", "addq", "sub", "suba", "subi", "subq"):
        sign = -1 if mn.startswith("sub") else 1
        if src.kind == "imm" and cur is not None and (ins.sz != "w" or dst.kind == "areg"):
            new = (cur[0] + sign * src.val, True) if cur[1] else cur
        elif src.kind == "imm" and cur is None and sign > 0:
            v = _prog_val(img, relocs, ins, src)
            new = (v, False) if v is not None else None
        elif cur is not None:
            new = (cur[0], False)
        elif src.kind in ("areg", "dreg") and src.reg in st and sign > 0:
            new = (st[src.reg][0], False)
    if new is None or d == "a7":
        st.pop(d, None)
    else:
        st[d] = new
    return st


def regstates(code, img, relocs, entry, outside=None):
    """Forward dataflow over the decoded code (inventory.regstates with program addresses): the
    register state at the entry of every instruction."""
    preds, called = set(), set()
    for a, ins in code.ins.items():
        preds.update(inv._successors(code, ins))
        t = inv._call_target(code, ins)
        if t is not None:
            called.add(t)
    fixed = set(code.pointers) | {entry}
    for t, refs in code.xrefs.items():
        if any(k not in ("call", "branch") for _, k in refs):
            fixed.add(t)
    fixed |= {f for f in code.functions if f not in called}
    fixed |= {a for a in code.ins if a not in preds and a not in called}
    states = {a: {} for a in fixed if a in code.ins}
    work = list(states)

    def push(t, st):
        if t not in code.ins or t in fixed:
            return
        if t not in states:
            states[t] = st
            work.append(t)
        else:
            m = inv._meet(states[t], st)
            if m != states[t]:
                states[t] = m
                work.append(t)

    while work:
        a = work.pop()
        ins = code.ins[a]
        st = states[a]
        out = _transfer(img, relocs, outside, ins, st)
        for t in inv._successors(code, ins):
            push(t, out)
        t = inv._call_target(code, ins)
        if t is not None:
            push(t, st)
    return states


def _index_reg(img, ins, opi):
    """The index register of an (An,Xn) / (PC,Xn) operand."""
    i = next(_md.disasm(img[ins.addr:ins.addr + 10], ins.addr, 1))
    r = i.operands[opi].mem.index_reg
    return _md.reg_name(r) if r else None


def _stride(code, prev_of, a, xreg, limit=10):
    """Scale applied to index register `xreg` in the instructions before `a` (same block):
    asl/lsl #k, add Xn,Xn and mulu/muls #n multiply; ext and and keep; any other write defines
    it and stops. None when neither a scale nor the defining instruction is in the block."""
    f, defined = 1, False
    for _ in range(limit):
        if a in code.labels or a in code.functions or a not in prev_of:
            break
        a = prev_of[a]
        ins = code.ins[a]
        ops = ins.ops
        if not ops or ops[-1].kind not in ("dreg", "areg") or ops[-1].reg != xreg:
            if ins.mn in ("jsr", "bsr", "trap", "dos", "fefunc", "movem", "exg", "swap"):
                break
            continue
        mn = ins.mn
        if mn in ("asl", "lsl") and len(ops) == 2 and ops[0].kind == "imm":
            f <<= ops[0].val
        elif mn in ("add", "adda") and len(ops) == 2 and ops[0].kind in ("dreg", "areg") \
                and ops[0].reg == xreg:
            f *= 2
        elif mn in ("mulu", "muls") and ops[0].kind == "imm":
            f *= ops[0].val
            defined = True
            break
        elif mn in ("ext", "and", "andi"):
            continue
        else:
            defined = True
            break
    return f if defined or f > 1 else None


def _skipped(a, skip):
    return any(lo <= a < hi for lo, hi in skip)


def static_accesses(img, meta, code=None, skip=(XSP_TEXT,), outside=None):
    """Memory accesses with a known program address by the code outside the `skip` ranges (XSP's
    text): [{at, target, size, write, exact, base, disp, stride, via, text}]. `base`: the
    register's exact value for d(An) and indexed forms (None for absolute, PC-relative and inexact
    registers)."""
    if code is None:
        code = inv.disassemble(img, meta)
    relocs = set(meta["relocs"])
    states = regstates(code, img, relocs, meta["entry"], outside)
    prev_of = {a + ins.size: a for a, ins in code.ins.items()}
    out = []
    for a in sorted(code.ins):
        if _skipped(a, skip):
            continue
        ins = code.ins[a]
        mn = ins.mn
        if mn in ("lea", "pea", "jmp", "jsr", "dos", "fefunc") or mn.startswith("db") or \
                (mn.startswith("b") and mn not in ("bset", "bclr", "bchg", "btst")):
            continue
        st = states.get(a, {})
        for i, op in enumerate(ins.ops):
            if op.kind not in ("abs", "pcrel", "pcidx", "ind", "postinc", "predec", "disp", "idx"):
                continue
            size = inv._size(ins)
            if mn == "movem":
                size *= bin(ins.ops[1 - i].val).count("1")
            write = "w" in inv._access(ins, i)
            e = {"at": a, "size": size, "write": write, "base": None, "disp": 0, "stride": None,
                 "text": ins.text}
            if op.kind == "abs":
                t = _prog_val(img, relocs, ins, op)
                if t is None:
                    continue
                e.update(target=t, exact=True, via="abs")
            elif op.kind == "pcrel":
                e.update(target=op.val, exact=True, via="pcrel")
            elif op.kind == "pcidx":
                e.update(target=op.val, exact=False, via="pcidx", base=op.val,
                         stride=_stride(code, prev_of, a, op.reg) if op.reg else None)
            elif op.reg in st:
                v, ex = st[op.reg]
                if op.kind == "idx":
                    xr = _index_reg(img, ins, i)
                    e.update(target=v + op.val, exact=False, via="reg", base=v if ex else None,
                             disp=op.val, stride=_stride(code, prev_of, a, xr) if ex and xr else None)
                elif op.kind == "predec":
                    e.update(target=v - size if ex else v, exact=ex, via="reg")
                else:
                    d = op.val if op.kind == "disp" else 0
                    e.update(target=v + d, exact=ex, via="reg",
                             base=v if ex and op.kind == "disp" else None, disp=d)
            else:
                continue
            out.append(e)
    return out


def write_census(img, meta, code=None, skip=(XSP_TEXT,)):
    """How far the scan resolves the stores of the code outside `skip`: memory-operand stores
    by kind (absolute, PC-relative, register known, register unknown, stack/frame)."""
    if code is None:
        code = inv.disassemble(img, meta)
    relocs = set(meta["relocs"])
    states = regstates(code, img, relocs, meta["entry"])
    c = Counter()
    for a, ins in code.ins.items():
        mn = ins.mn
        if _skipped(a, skip) or mn in ("lea", "pea", "jmp", "jsr", "dos", "fefunc") or \
                mn.startswith("db") or \
                (mn.startswith("b") and mn not in ("bset", "bclr", "bchg", "btst")):
            continue
        for i, op in enumerate(ins.ops):
            if op.kind not in ("abs", "pcrel", "ind", "postinc", "predec", "disp", "idx") or \
                    "w" not in inv._access(ins, i):
                continue
            if op.kind == "abs":
                c["absolute, program" if _prog_val(img, relocs, ins, op) is not None
                  else "absolute, hardware/system"] += 1
            elif op.kind == "pcrel":
                c["pc-relative"] += 1
            elif op.reg in states.get(a, {}):
                c["register, program address known"] += 1
            elif op.reg in ("a7", "a6"):
                c["stack or frame (a7/a6)"] += 1
            else:
                c["register, not resolved"] += 1
    return dict(c)


# ------------------------------------------------------------------------------------ merging

def _find(starts, objs, t):
    i = bisect.bisect_right(starts, t) - 1
    if i >= 0 and t < objs[i]["start"] + objs[i]["size"]:
        return i
    return None


def merge_objects(objs, accesses, known=(), live_runs=()):
    """Rule 1. `objs` sorted by start. Returns the groups, each a run of adjacent objects:
    [{"lo": first index, "hi": last index, "why": [reasons]}]."""
    starts = [o["start"] for o in objs]
    link = [None] * len(objs)            # link[i]: reasons joining objs[i] and objs[i + 1]

    def join(a, b, why):
        """Join every object overlapping [a, b) (b > a)."""
        if b <= a:
            return
        i = _find(starts, objs, a)
        j = _find(starts, objs, b - 1)
        if i is None:
            i = bisect.bisect_left(starts, a)
        if j is None:
            j = bisect.bisect_right(starts, b - 1) - 1
        if i >= len(objs) or j < i or i == j:
            return
        area = objs[i].get("area", objs[i].get("region"))
        rng = range(i, j + 1)
        if any(objs[k].get("area", objs[k].get("region")) != area or objs[k].get("code")
               for k in rng):
            return
        if any(objs[k]["start"] + objs[k]["size"] != objs[k + 1]["start"] for k in range(i, j)):
            return
        for k in range(i, j):
            if link[k] is None:
                link[k] = set()
            link[k].add(why)

    for s, n, label in known:
        join(s, s + n, "known array: " + label)
    for x in accesses:
        t, n, b, d = x["target"], x["size"], x.get("base"), x.get("disp", 0)
        if b is None:
            if x.get("exact", True):
                join(t, t + n, "access crossing at $%X" % x["at"])
            continue
        hi_end = b if d < 0 else b + 1             # a negative displacement: b may be an end
        lo_ = min(t, b if d >= 0 else b - 1)
        if x.get("exact", True):
            join(lo_, max(t + n, hi_end), "displacement from $%X at $%X" % (b, x["at"]))
        else:
            s = x.get("stride") or 0
            join(lo_, max(t + n, b + s, hi_end),
                 "indexed from $%X%s at $%X" % (b, " stride %d" % s if s else "", x["at"]))
    for a, b in live_runs:
        if b - a >= 2:
            join(a, b, "census: written run crosses")
    groups = []
    i = 0
    while i < len(objs):
        j = i
        why = set()
        while j < len(objs) - 1 and link[j]:
            why |= link[j]
            j += 1
        groups.append({"lo": i, "hi": j, "why": sorted(why)})
        i = j + 1
    return groups


# --------------------------------------------------------------------------------------- homes

def count_writes(objs, accesses, reach=None):
    """Mark each object with the static stores into it (o["static_writes"], o["writers"]).
    With `reach` (instructions that can run after the resume point), stores by other code (the
    start-up, whose results are in the snapshot) do not count; they are kept in
    o["startup_pcs"]."""
    objs_s = sorted(range(len(objs)), key=lambda k: objs[k]["start"])
    starts = [objs[k]["start"] for k in objs_s]
    sorted_objs = [objs[k] for k in objs_s]
    for x in accesses:
        if not x["write"]:
            continue
        span = x["size"] if x.get("exact", True) else 1
        hit = set()
        for t in range(x["target"], x["target"] + span):
            i = _find(starts, sorted_objs, t)
            if i is not None:
                hit.add(i)
        for i in hit:
            o = sorted_objs[i]
            if reach is not None and x["at"] not in reach:
                o.setdefault("startup_pcs", set()).add(x["at"])
                continue
            o["static_writes"] = o.get("static_writes", 0) + 1
            o.setdefault("writer_pcs", set()).add(x["at"])
            o.setdefault("writers", [])
            if len(o["writers"]) < 4:
                o["writers"].append(x["at"])


def home_of(objs):
    """Rules 2-5 for one group: (home, why)."""
    fixed = next((o for o in objs if o.get("fixed")), None)
    if fixed:
        return fixed["fixed"], fixed.get("fixed_why", "")
    if any(o.get("code") for o in objs):
        return "rom", "code"
    w = [o for o in objs if o.get("static_writes")]
    if w:
        at = sorted({a for o in w for a in o.get("writers", [])})[:3]
        return "ram", "rule 2: stored by game/library code (static%s)" % (
            ": " + ", ".join("$%X" % a for a in at) if at else "")
    if any(o.get("census_owner") == "counted" for o in objs):
        return "ram", "rule 2: written after init (census)"
    if any(o.get("xsp") or o.get("census_owner") == "xsp" for o in objs):
        return "shim", "rule 3: XSP's own (replaced by the shim)"
    if any(o.get("drop") or o.get("census_owner") == "drop" for o in objs):
        why = next((o.get("drop_why") for o in objs if o.get("drop_why")), "stdio or malloc")
        return "drop", "rule 4: " + why
    if any(o.get("census_owner") == "rom" for o in objs):
        return "rom", "rule 5: reloaded file data (the shim makes the reads no-ops)"
    return "rom", "rule 5: read-only after init, init only or untouched (snapshot value)"


# ------------------------------------------------------------------------------------ placing

def _even(v):
    return v + (v & 1)


def place(objs, rom_base, tables=()):
    """Give every object an address (o["addr"]): text in place at GAME_ROM + start, other ROM
    objects from `rom_base`, RAM from RAM_LO, both in original order (adjacent stays adjacent,
    parity kept); shim/drop at SHIM_DEAD after the ROM objects. Stack objects keep the address
    the caller gave. `tables` (ROM_TABLES' (lo, hi, shadows, why)): each a ROM block of hi - lo
    bytes, its ROM objects at their offset from lo; its other pieces (RAM, each a declared shadow)
    placed as usual, each leaving a slot in the block. Returns {ram_used, rom_end, shim_dead,
    rom_tables}."""
    cur = {"ram": RAM_LO, "rom": rom_base}
    last_end = {"ram": None, "rom": None}
    tabs = {lo: {"lo": lo, "hi": hi, "why": why, "addr": None, "shadows": [], "declared": dict(sh)}
            for lo, hi, sh, why in tables}
    for o in objs:
        for t in tabs.values():
            s, e = o["start"], o["start"] + o["size"]
            if s < t["hi"] and e > t["lo"] and not (t["lo"] <= s and e <= t["hi"]):
                raise ValueError("object $%X+%d crosses ROM table $%X-$%X" % (
                    s, o["size"], t["lo"], t["hi"]))
    for o in sorted(objs, key=lambda o: o["start"]):
        h = o["home"]
        if h == "rom" and o.get("region") == "text":
            o["addr"] = GAME_ROM + o["start"]
            continue
        t = next((t for t in tabs.values() if t["lo"] <= o["start"] < t["hi"]), None)
        if t is not None:
            if t["addr"] is None:
                if o["start"] != t["lo"] or h != "rom":
                    raise ValueError("ROM table $%X: its first piece $%X is not a ROM object at "
                                     "its start" % (t["lo"], o["start"]))
                c = cur["rom"]
                if (c - t["lo"]) & 1:
                    c += 1
                t["addr"] = c
                cur["rom"] = c + (t["hi"] - t["lo"])
                last_end["rom"] = t["hi"]
            slot = t["addr"] + o["start"] - t["lo"]
            if h == "rom":
                o["addr"] = slot
                continue
            if h != "ram":
                raise ValueError("ROM table $%X: piece $%X is %s (no bytes for its slot)" % (
                    t["lo"], o["start"], h))
            d = t["declared"].get(o["start"])
            if d is None or d[0] != o["size"]:
                raise ValueError("ROM table $%X: RAM piece $%X+%d is not a declared shadow" % (
                    t["lo"], o["start"], o["size"]))
            t["shadows"].append({"start": o["start"], "size": o["size"], "rom": slot,
                                 "why": d[1]})
        if h not in cur:
            continue
        c = cur[h]
        if last_end[h] != o["start"] and (c - o["start"]) & 1:
            c += 1
        o["addr"] = c
        cur[h] = c + o["size"]
        last_end[h] = o["start"] + o["size"]
    shim_dead = _even(max(cur["rom"], rom_base))
    for o in objs:
        if o["home"] in ("shim", "drop"):
            o["addr"] = shim_dead
    for t in tabs.values():
        missing = sorted(set(t["declared"]) - {sh["start"] for sh in t["shadows"]})
        if missing:
            raise ValueError("ROM table $%X: declared shadow(s) %s not RAM pieces" % (
                t["lo"], ", ".join("$%X" % m for m in missing)))
        del t["declared"]
        for sh in t["shadows"]:
            sh["ram"] = next(o["addr"] for o in objs if o["start"] == sh["start"])
    return {"ram_used": cur["ram"] - RAM_LO, "rom_end": shim_dead + SHIM_DEAD_SIZE,
            "shim_dead": shim_dead, "rom_tables": [tabs[lo] for lo in sorted(tabs)]}


# ----------------------------------------------------------------------------- the real build

def index_bases(img, meta, code, skip=(XSP_TEXT,)):
    """Table bases an index may be added to that the register scan does not follow to their
    indexed use (v1.10 Plan 2 Task 8, ruling R10): `add.l`/`adda.l`/`addi.l #imm` with a relocated
    program address (an index added to an immediate: `add.l #$46464,d0`, then `(a1)`), and
    `lea abs.l, aN` / `lea d(pc), aN` (the indexed use may come instructions later, past a label
    the scan does not cross). [{at, base, form ("imm_add" or "lea")}]."""
    relocs = set(meta["relocs"])
    out = []
    for a in sorted(code.ins):
        if _skipped(a, skip):
            continue
        ins = code.ins[a]
        ops = ins.ops
        if len(ops) != 2:
            continue
        if ins.mn in ("add", "adda", "addi") and inv._size(ins) == 4 and ops[0].kind == "imm":
            t = _prog_val(img, relocs, ins, ops[0])
            if t is not None:
                out.append({"at": a, "base": t, "form": "imm_add"})
        elif ins.mn == "lea" and ops[1].kind == "areg" and ops[0].kind in ("abs", "pcrel"):
            t = _prog_val(img, relocs, ins, ops[0]) if ops[0].kind == "abs" else ops[0].val
            if t is not None:
                out.append({"at": a, "base": t, "form": "lea"})
    return out


def _in_place_text(o):
    return o.get("region") == "text" and o["home"] == "rom"


def unmerged_indexed(objs, accesses, bases=(), reach=None, tables=()):
    """Bases an index may run on from into memory placed at another distance (rule 1 did not merge
    them): for each inexact access (indexed, or through a register a loop moves) and each of
    index_bases()'s, the placed objects (`objs`: layout's groups, sorted) are walked from the
    base's on while they keep its home (same home, adjacent: placed at the same distance); the
    first object with another home in the same region is listed (`next`, `reach` = next - the
    base object's start), however far (the type table's break was entry 64, $400 bytes on). A base
    inside a ROM_TABLES table walks to the table's end only (its offsets are kept, its shadows
    declared). Bases in the text in place (code, constants) and walks ending at a region's end or
    at the text in place are not listed. Listed for review (UNMERGED_NOTES); nothing is merged."""
    objs = sorted(objs, key=lambda o: o["start"])
    starts = [o["start"] for o in objs]
    cands = []
    for x in accesses:
        if x["exact"]:
            continue
        b = x["base"] if x.get("base") is not None else x["target"]
        kind = ("after_resume" if reach is None or x["at"] in reach else "startup") + \
            ("_writes" if x["write"] else "_reads")
        cands.append((b, x["at"], kind, "indexed", x.get("stride")))
    for x in bases:
        kind = ("after_resume" if reach is None or x["at"] in reach else "startup") + "_bases"
        cands.append((x["base"], x["at"], kind, x["form"], None))
    seen, out = {}, []
    for b, at, kind, form, stride in cands:
        i = _find(starts, objs, b)
        if i is None or _in_place_text(objs[i]) or objs[i]["home"] not in ("rom", "ram"):
            continue
        tab = next(((lo, hi) for lo, hi, *_ in tables if lo <= b < hi), None)
        j = i
        while j + 1 < len(objs):
            cur, nxt = objs[j], objs[j + 1]
            if cur["start"] + cur["size"] != nxt["start"] or nxt["region"] != objs[i]["region"] \
                    or _in_place_text(nxt):
                j = None
                break
            if tab and nxt["start"] >= tab[1]:
                j = None
                break
            if tab or nxt["home"] == objs[i]["home"]:
                j += 1
                continue
            break
        else:
            j = None
        if j is None:
            continue
        nxt = objs[j + 1]
        key = (i, j + 1)
        if key not in seen:
            e = {"at": at, "base": objs[i]["start"], "next": nxt["start"],
                 "reach": nxt["start"] - objs[i]["start"], "homes": [objs[i]["home"], nxt["home"]],
                 "stride": stride, "forms": [], "after_resume_reads": [], "after_resume_writes": [],
                 "after_resume_bases": [], "startup_reads": [], "startup_writes": [],
                 "startup_bases": [], "note": UNMERGED_NOTES.get(objs[i]["start"], ""),
                 "pending": UNMERGED_PENDING.get(objs[i]["start"], "")}
            seen[key] = e
            out.append(e)
        e = seen[key]
        if form not in e["forms"]:
            e["forms"].append(form)
        if stride and not e["stride"]:
            e["stride"] = stride
        e[kind].append(at)
    for e in out:
        e["forms"].sort()
    return out


def _boundary_tags(lay, t):
    """Names of the snapshot layout boundaries at offset `t` ("bss_end", "stack_area_start"...)."""
    out = []
    for k, v in lay.items():
        if not isinstance(v, list) or k in ("memory_bin", "below_base_bin"):
            continue
        if t == v[0]:
            out.append(k + "_start")
        if t == v[0] + v[1]:
            out.append(k + "_end")
    return sorted(out)


def _is_return_address(img, t):
    """True when the instruction ending at `t` is a jsr/bsr (a return address on the stack)."""
    for n in (2, 4, 6):
        txt, size = _insn_text(img, t - n)
        if txt and size == n and txt.split()[0] in ("jsr", "bsr", "bsr.w", "bsr.b", "bsr.s"):
            return True
    return False


def _walk(image, meta, inventory, roots, stop):
    """tools/preinit.py's descent (branches, calls, the switch tables, references to function
    starts), for the port: a function start counts as referenced only through an operand the
    program relocates (an absolute address), a PC-relative branch, call or pea, not through any
    number that happens to equal one (a displacement `$3c(a3)` made $3C, miniz's file writer,
    reachable, and with it XC's fwrite and malloc) nor a `lea d(pc)` (a table's); it stops after
    a call to a function that never returns (_noreturn: the walk ran on from the XC startup's DOS
    break handler past `jsr _exit` into the command-line parser); the inventory's
    pointers that are data (NOT_CODE: XC's errno table, which decodes as code and runs on into
    calloc) are no function starts; `stop` is never entered."""
    import re
    text = meta["text"]
    relocs = set(meta["relocs"])
    funcs = (set(inventory["functions"]) | {int(k) for k in inventory["pointers"]}) - set(NOT_CODE)
    tables = {t["at"]: t for t in inventory["tables"]}
    no_return = {0xFF00, 0xFF31, 0xFF4C}               # _EXIT, _KEEPPR, _EXIT2
    seen = set()
    work = list(roots)
    noret = _noreturn(image, funcs, text)
    while work:
        pc = work.pop()
        while 0 <= pc < text and not XSP_TEXT[0] <= pc < XSP_TEXT[1] and pc not in seen \
                and pc not in stop:
            w, = struct.unpack_from(">H", image, pc)
            seen.add(pc)
            if w & 0xF000 == 0xF000:
                if w in no_return:
                    break
                pc += 2
                continue
            ins = next(_md.disasm(image[pc:pc + 10], pc), None)
            if ins is None:
                break
            m, ops = ins.mnemonic, ins.op_str
            if pc in tables:
                t = tables[pc]
                work += [t["base"] + struct.unpack_from(">h", image, t["base"] + 2 * i)[0]
                         for i in range(t["cases"])]
            for r in range(pc + 2, pc + ins.size - 3):
                if r in relocs:
                    v = struct.unpack_from(">I", image, r)[0]
                    if v in funcs:
                        work.append(v)
            if m.startswith("pea"):
                for h in re.findall(r"\$([0-9a-f]+)\(pc\)", ops):
                    if int(h, 16) in funcs:
                        work.append(int(h, 16))
            flow = m.startswith(("b", "db", "jmp", "jsr")) and \
                not m.startswith(("btst", "bset", "bclr", "bchg"))
            tgt = re.match(r"^\$([0-9a-f]+)(\.[lw])?$", ops) or re.match(r"^\$([0-9a-f]+)\(pc\)$", ops)
            if flow and tgt:
                work.append(int(tgt.group(1), 16))
            elif flow and "," in ops and m.startswith("db"):
                t2 = re.search(r"\$([0-9a-f]+)$", ops)
                if t2:
                    work.append(int(t2.group(1), 16))
            if m.startswith(("bra", "jmp")) or m in ("rts", "rte", "rtr"):
                break
            if m.startswith(("jsr", "bsr")) and tgt and int(tgt.group(1), 16) in noret:
                break                                  # a call that never returns
            pc += ins.size
    return seen


def _noreturn(image, funcs, text, limit=8):
    """Function starts that end the program without returning: their first instructions, with
    no branch or return, reach DOS _EXIT, _KEEPPR or _EXIT2 (the XC library's _exit: `addq.l
    #6,a7; _EXIT2` at $3B876). The walk does not run on past a call to one."""
    out = set()
    for f in funcs:
        pc = f
        for _ in range(limit):
            if not 0 <= pc < text - 1:
                break
            w, = struct.unpack_from(">H", image, pc)
            if w in (0xFF00, 0xFF31, 0xFF4C):
                out.add(f)
                break
            if w & 0xF000 == 0xF000:
                pc += 2
                continue
            ins = next(_md.disasm(image[pc:pc + 10], pc), None)
            if ins is None or ins.mnemonic.startswith(("b", "db", "jmp", "jsr", "rt")) and \
                    not ins.mnemonic.startswith(("btst", "bset", "bclr", "bchg")):
                break
            pc += ins.size
    return out


def _is_return_address(img, t):
    """True when the instruction ending at `t` is a jsr/bsr (a return address on the stack)."""
    for n in (2, 4, 6):
        txt, size = _insn_text(img, t - n)
        if txt and size == n and txt.split()[0] in ("jsr", "bsr", "bsr.w", "bsr.b", "bsr.s"):
            return True
    return False


def review_reach(img, meta, snap, mem, inventory):
    """The review's walk (UNMERGED_NOTES, unmerged_indexed's columns): the port's, without the
    handlers the start-up installed through DOS _INTVCS (XC's break and error handlers, _CTRLVC and
    _ERRJVC): no DOS on the Neo Geo calls them. The homes keep the port's walk (with them)."""
    return _reachable_after_resume(img, meta, snap, mem, inventory, stop=tuple(CUTS), port=True,
                                   dos_vectors=False)


def _reachable_after_resume(img, meta, snap, mem, inventory, stop=(), port=False,
                            dos_vectors=True):
    """Instructions that can run once main resumes, from the roots of tools/preinit.py's
    reachability (main past its title call, the title menu, the play loop, the interrupt
    handlers the start-up installed and the code pointers the snapshot holds).
    port=False: preinit's own walk (the snapshot's after_resume count).
    port=True: the port's (_walk): `stop` never entered, function references only through
    relocated or PC-relative operands, and a code address in the live stack a root only as a
    return address (the word after a jsr/bsr): the XC startup's stack holds the program's entry
    ($398FC, Human68k's exec frame), which as a root makes main's whole start-up (the file loads)
    look reachable after the resume."""
    import preinit
    relocs = set(meta["relocs"])
    slo, sn = snap["layout"]["stack_area"]

    def code_addr(t):
        return 0 <= t < meta["text"] and not XSP_TEXT[0] <= t < XSP_TEXT[1]
    roots = {preinit.RESUME + 2, preinit.TITLE, preinit.PLAY_LOOP}
    roots |= {i["handler"] for i in snap.get("interrupts", ()) if code_addr(i["handler"]) and
              (dos_vectors or i.get("via") != "DOS _INTVCS")}
    for w in snap["pointers"]:
        if w >= meta["text"] or w not in relocs:
            t = struct.unpack_from(">I", mem, w)[0]
            if not code_addr(t):
                continue
            if port and slo <= w < slo + sn and not _is_return_address(img, t):
                continue
            roots.add(t)
    if port:
        return _walk(img, meta, inventory, sorted(roots - set(stop)), set(stop))
    seen, _ = preinit.reachable_after_resume(img, meta, inventory, sorted(roots))
    return seen


def _bits(r):
    return cr._region_bits(r)


def _set_bits(v):
    """Offsets of the set bits of int `v`."""
    out = []
    while v:
        low = v & -v
        out.append(low.bit_length() - 1)
        v ^= low
    return out


def _text_objects(meta, code, census, targets, snap_ptr_targets):
    """Text: code runs and data-island pieces cut at reference targets, each flagged with who
    writes it (census writes by class; XSP's own text variables)."""
    text = meta["text"]
    is_code = bytearray(text)
    for a, ins in code.ins.items():
        is_code[a:a + ins.size] = b"\1" * ins.size
    cuts = set(t for t in targets if 0 < t < text)
    for ins in code.ins.values():
        for op in ins.ops:
            if op.kind in ("pcrel", "pcidx") and 0 <= op.val < text:
                cuts.add(op.val)
    cuts |= {t for t in snap_ptr_targets if 0 < t < text}
    cuts |= {v110.POOL_PATCH[k] for k in ("cap_cmp", "cap_move", "debris")}
    bounds = {0, text}
    for i in range(1, text):
        if is_code[i] != is_code[i - 1]:
            bounds.add(i)
    for t in cuts:
        if not is_code[t]:
            bounds.add(t)
    bounds = sorted(bounds)
    objs = []
    for a, b in zip(bounds, bounds[1:]):
        objs.append({"start": a, "size": b - a, "region": "text", "area": "text",
                     "kind": "text", "code": bool(is_code[a]), "static_writes": 0,
                     "census_owner": None, "xsp": False, "drop": False})
    starts = [o["start"] for o in objs]
    r = next(r for r in census["regions"] if r["kind"] == "text")
    b = _bits(r)
    game_w = sum_others(b["writers"])
    xsp_w = b["writers"].get("xsp", 0)
    for off in _set_bits(game_w):
        i = _find(starts, objs, r["start"] + off)
        if not objs[i]["code"]:
            objs[i]["census_owner"] = "counted"
    for off in _set_bits(xsp_w):
        i = _find(starts, objs, r["start"] + off)
        if not objs[i]["code"] and objs[i]["census_owner"] is None:
            objs[i]["census_owner"] = "xsp"
    for o in objs:
        if XSP_TEXT[0] <= o["start"] < XSP_TEXT[1] and not o["code"]:
            o["xsp"] = True
    return objs


def demo_ranges(mem):
    """DEMO.REP's two pieces in the recorder's buffer at the resume: the stick bytes from the buffer's
    start to the stick end pointer (inclusive), the button bytes from the buttons pointer to the
    buffer's stick state (REPLAY[1] - 4). {"stick": (lo, hi), "buttons": (lo, hi)}."""
    end = struct.unpack_from(">I", mem, v110.DEMO_STICK_END_PTR)[0] + 1
    btn = struct.unpack_from(">I", mem, v110.DEMO_BUTTONS_PTR)[0]
    lo, hi = v110.REPLAY[0], v110.REPLAY[1] - 4
    if not lo < end <= btn < hi:
        raise ValueError("DEMO.REP's pointers $%X/$%X are not inside the recorder's buffer" % (end, btn))
    return {"stick": (lo, end), "buttons": (btn, hi)}


def _fixed_piece(s, demo):
    """Rule A/B's fixed home of a bss/data piece starting at `s`: (area, home, why, group, demo
    piece name) or None."""
    for name, (lo, hi) in sorted(demo.items()):
        if lo <= s < hi:
            return "demo_" + name, "rom", DEMO_WHY % ("%s bytes" % name), "replay", name
    for lo, hi, area, home, why, group in FIXED:
        if lo <= s < hi:
            return area, home, why, group, None
    if v110.REPLAY[0] <= s < v110.REPLAY[1]:
        return "replay", "drop", REPLAY_WHY, "replay", None
    return None


def _region_objects(census, r, cuts, heap_index, heap_class, referenced, demo):
    """Objects of one census region other than text and the stack, with census flags and rule
    A/B's fixed homes."""
    kind = r["kind"]
    name = r["name"]
    arena_why = ("rule B: the malloc arena: only the saves (SAVE_PATH: fopen/fwrite/fclose of "
                 "SCORE.DAT and DEMO.REP) write it after the resume; the linker cuts their calls "
                 "(and exit's, printf's: CUTS)")
    if name == "heap_head":
        return [{"start": r["start"], "size": r["size"], "region": "heap_head", "area": name,
                 "kind": "heap_head", "fixed": "drop", "fixed_why": arena_why + " (the arena head)",
                 "writers_group": "malloc_arena"}]
    if kind == "gap":
        o = {"start": r["start"], "size": r["size"], "region": "gap", "area": name, "kind": "gap"}
        if not referenced(r["start"], r["start"] + r["size"]):
            o.update(drop=True, drop_why="gap nothing refers to")
        return [o]
    if kind == "heap_gap":
        return [{"start": r["start"], "size": r["size"], "region": "heap_gap", "area": name,
                 "kind": "heap_gap", "fixed": "drop",
                 "fixed_why": arena_why + " (bytes between the arena head and its first block)",
                 "writers_group": "malloc_arena"}]
    b = _bits(r)
    wa = b["written_after_init"]
    fd = cr.decode_bitmap(r["file_data"], r["size"]) if r.get("file_data") else 0
    xsp_only = b["writers"].get("xsp", 0) & ~sum_others(b["writers"])
    content = r.get("content") or ""
    out = []
    for s, n in cr.region_objects(r, cuts):
        m = ((1 << n) - 1) << (s - r["start"])
        live = wa & m
        o = {"start": s, "size": n, "area": name, "kind": kind, "static_writes": 0,
             "census_owner": None, "xsp": False, "drop": False, "live": cr.popcount(live)}
        if kind in ("heap", "heap_free"):
            o["region"] = "heap:%d" % heap_index[r["start"]]
            hc = heap_class[r["start"]]
            o["heap_class"] = hc["class"]
            o["content"] = content
            if s == r["start"]:
                o.update(fixed="drop", fixed_why=arena_why + " (a malloc header)",
                         writers_group="malloc_arena")
            elif kind == "heap_free":
                o.update(fixed="drop", fixed_why=arena_why + " (free at the resume: %s)" % (
                    "stdio's buffer for the saves" if hc["class"] == "stdio" else "never used"),
                    writers_group="malloc_arena")
            elif "PCG_DAT" in content:
                o.update(xsp=True, writers_group="pcg_dat")
            elif any(x in content for x in cr.XSP_HEAP_LABELS):
                o["xsp"] = True
        else:
            o["region"] = "data" if kind == "data" else "bss"
            if any(a <= s < z for a, z in cr.XSP_RANGES):
                o["xsp"] = True
            f = _fixed_piece(s, demo)
            if f:
                area, home, why, group, dname = f
                o.update(area=area, fixed=home, fixed_why=why)
                if group:
                    o["writers_group"] = group
                if dname:
                    o["demo"] = dname
        if live:
            own = cr._owner(r, s, live, fd & m)
            if own == "counted" and not (live & ~fd & m & ~xsp_only):
                own = "xsp"                      # only XSP's code wrote it
            o["census_owner"] = own
        out.append(o)
    return out


def sum_others(writers):
    v = 0
    for c, x in writers.items():
        if c != "xsp":
            v |= x
    return v


# ------------------------------------------------------------------------- dropped objects' writers

MEM_KINDS = ("abs", "pcrel", "pcidx", "ind", "postinc", "predec", "disp", "idx")


def census_pc_insns(code, img, meta, pc, rng):
    """The instructions that can have made a census write at MAME pc `pc` into [lo, hi): MAME's
    pc at an access runs from the instruction's second word to 2 past its end, so the candidates
    are the instructions with addr + 2 <= pc <= end + 2 that store to memory; an absolute or
    PC-relative destination must overlap [lo, hi) (a register destination may)."""
    lo, hi = rng
    relocs = set(meta["relocs"])
    out = []
    for a in range(max(0, pc - 12), pc - 1):
        ins = code.ins.get(a)
        if ins is None or not a + 2 <= pc <= a + ins.size + 2:
            continue
        ok = False
        for i, op in enumerate(ins.ops):
            if op.kind not in MEM_KINDS or "w" not in inv._access(ins, i):
                continue
            n = inv._size(ins)
            if ins.mn == "movem":
                n *= bin(ins.ops[1 - i].val).count("1")
            if op.kind == "abs":
                t = _prog_val(img, relocs, ins, op)
                ok |= t is not None and t < hi and t + n > lo
            elif op.kind == "pcrel":
                ok |= op.val < hi and op.val + n > lo
            else:
                ok = True
        if ok:
            out.append(a)
    return out


def _recorder_path(a):
    """The replay recorder's routine (and its half) an instruction belongs to."""
    for lo, hi, name in v110.RECORDER_CODE:
        if lo <= a < hi:
            half = "playback" if any(p <= a < q for p, q in v110.RECORDER_PLAYBACK) else (
                "init" if name.startswith("init") else "record")
            return "%s (%s)" % (name, half)
    return None


GROUP_WHY = {
    "replay": "the input recorder's buffer: no replays (spec, non-goals). In play the recorder "
              "stores each frame's stick and buttons (the record halves, which link.py's "
              "BUILD_CODE bypasses); in the attract demo it reads DEMO.REP back (ROM) and moves "
              "its pointers and stick state (the demo's state: RAM).",
    "recorder_vars": "the input recorder's first-frame flag ($82000, the record half's only): no "
                     "replays; link.py's BUILD_CODE removes its init store ($F1C) and bypasses the "
                     "record halves. (The button frame count $82002 is the demo's state: RAM.)",
    "recorder_ptrs": "DEMO.REP's bounds, $3C21E (the lowest button byte) and $3C226 (the last "
                     "stick byte): ROM, their snapshot values; only the record halves move them "
                     "after the resume, and link.py's BUILD_CODE bypasses those. (The stick and "
                     "buttons pointers $3C22A and $3C222 are the demo's state: RAM.)",
    "pcg_dat": "PCG_DAT, XSP's pattern source (C-ROM on the Neo Geo): its only writer is XSP's "
               "rotation option, in place ($50D0 calls $2FD6A for every pattern), and CONFIGURE "
               "loses that option (spec: the rotated-monitor layout is a non-goal); link.py's "
               "BUILD_CODE makes $2FD6A return at its entry ($50D0 reads nothing back).",
    "pool_cut": "the pool slots the pool patch never builds (256-382): no writer seen or found "
                "(the census's own stub aside, in the last slot).",
    "free_stack_cut": "the free-slot stack's longs 256-383: no writer seen or found.",
    "malloc_arena": "the malloc arena's after-resume use: XC stdio's buffer, malloc and free, "
                    "written by the SCORE.DAT and DEMO.REP saves only (spec: no saves; the census "
                    "saw no arena write in the one scenario without a save); the linker makes the "
                    "cuts' calls no-ops (cut_at), so none of these instructions runs.",
}


def dropped_writers(objs, code, img, meta, census, accesses, reach, reach_full, heap_class):
    """{group: {why, ranges, writers: [{at, insn, census_pcs, writes, scenarios, static,
    reachable, path}], cut_at?}} for every group of objects whose writers must go: the census's
    writer pcs mapped to their instructions, plus the static scan's stores into the group's
    objects by code that can run after the resume (the save path included). A census pc two
    instructions can explain (the one ending 2 before it, the next one starting there) lists both:
    the second return value names them."""
    groups = {}
    for o in objs:
        g = o.get("writers_group")
        if g:
            e = groups.setdefault(g, {"why": GROUP_WHY[g], "ranges": [], "writers": {}})
            e["ranges"].append((o["start"], o["start"] + o["size"]))
    for e in groups.values():
        e["ranges"].sort()
        merged = []
        for lo, hi in e["ranges"]:
            if merged and merged[-1][1] == lo:
                merged[-1] = (merged[-1][0], hi)
            else:
                merged.append((lo, hi))
        e["ranges"] = merged

    def add(g, at, pc=None, n=0, scen=(), static=False):
        w = groups[g]["writers"].setdefault(at, {"at": at, "insn": code.ins[at].text,
                                                 "census_pcs": [], "writes": 0, "scenarios": [],
                                                 "static": False, "reachable": at in reach,
                                                 "reachable_uncut": at in reach_full})
        if pc is not None and pc not in w["census_pcs"]:
            w["census_pcs"].append(pc)
        w["writes"] += n
        w["scenarios"] = sorted(set(w["scenarios"]) | set(scen))
        w["static"] |= static
        p = _recorder_path(at)
        if p:
            w["path"] = p

    ambiguous = []
    # the recorder's memory: census watched writers (the census watched all of it: an instruction
    # whose stores land only outside the group's dropped objects, in the demo's state, goes)
    for name, pcs in (census.get("watched_writers") or {}).items():
        if name not in groups:
            continue
        for pcs_, n in pcs.items():
            pc = int(pcs_, 16)
            ats = census_pc_insns(code, img, meta, pc, WATCHED[name])
            if len(ats) != 1:
                ambiguous.append({"group": name, "pc": pc, "candidates": ats})
            for at in ats:
                if any(at in census_pc_insns(code, img, meta, pc, r)
                       for r in groups[name]["ranges"]):
                    add(name, at, pc, n)
    # the heap: census heap writers, by block (header and data together): the block's data
    # group (PCG_DAT, the free blocks: the arena), else the arena (a header relinked by malloc or
    # free); XSP's own block (PCG_ALT) is the shim's
    starts = [o["start"] for o in objs]
    for start_s, hw in sorted((census.get("heap_writers") or {}).items()):
        start = int(start_s)
        hc = heap_class.get(start)
        size = hc["size"] if hc else HEAP_HEADER + 4
        g = "malloc_arena"
        if hc:
            i = _find(starts, objs, start + HEAP_HEADER)
            d = objs[i] if i is not None else {}
            if d.get("writers_group"):
                g = d["writers_group"]
            elif d.get("home") == "shim" and hc["class"] == "ram":
                continue
        if g not in groups:
            continue
        for pcs_, n in hw["pcs"].items():
            pc = int(pcs_, 16)
            ats = census_pc_insns(code, img, meta, pc, (start, start + size))
            if len(ats) != 1:
                ambiguous.append({"group": g, "pc": pc, "candidates": ats})
            for at in ats:
                add(g, at, pc, n, hw.get("scenarios", ()))
    # static stores into the groups' objects
    for x in accesses:
        if not x["write"] or x["at"] not in reach_full:
            continue
        span = x["size"] if x.get("exact", True) else 1
        for g, e in groups.items():
            if any(x["target"] < hi and x["target"] + span > lo for lo, hi in e["ranges"]):
                add(g, x["at"], static=True)
    out = {}
    for g, e in sorted(groups.items()):
        out[g] = {"why": e["why"], "ranges": e["ranges"],
                  "writers": [e["writers"][a] for a in sorted(e["writers"])]}
        for w in out[g]["writers"]:
            w["census_pcs"].sort()
    if "malloc_arena" in out:
        out["malloc_arena"]["cut_at"] = {"$%X" % f: why for f, why in sorted(CUTS.items())}
    return out, ambiguous


def coverage(objs, live, groups):
    """Census-live bytes not accounted for: a live byte must sit in a RAM object, in a shim object
    that only XSP's code wrote, or in an object (ROM, dropped, shim) whose writers_group lists at
    least one writer. `live`: [(region start, offset, size, {writer class: bitmap})] with the
    bitmaps over [offset, offset + size) of the region. Returns [{start, size, home, live}]."""
    starts = [o["start"] for o in objs]
    bad = {}
    for rstart, off, size, writers in live:
        allw = 0
        for v in writers.values():
            allw |= v
        nonxsp = sum_others(writers)
        for k in _set_bits(allw):
            t = rstart + off + k
            i = _find(starts, objs, t)
            if i is None:
                bad.setdefault(("?", t), {"start": t, "size": 1, "home": None, "live": 0})["live"] += 1
                continue
            o = objs[i]
            h = o["home"]
            if h in ("ram", "stack"):
                continue
            if h == "shim" and not nonxsp >> k & 1:
                continue
            g = o.get("writers_group")
            if g and groups.get(g, {}).get("writers"):
                continue
            e = bad.setdefault(o["start"], {"start": o["start"], "size": o["size"], "home": h,
                                            "live": 0})
            e["live"] += 1
    return sorted(bad.values(), key=lambda e: e["start"])


def _census_live(census):
    """coverage()'s `live` from the census regions (the stack left out: the port's stack)."""
    out = []
    for r in census["regions"]:
        if r["kind"] == "stack":
            continue
        b = _bits(r)
        if b["written_after_init"]:
            ws = dict(b["writers"])
            rest = b["written_after_init"] & ~sum(ws.values()) if ws else b["written_after_init"]
            if rest:
                ws["?"] = rest
            out.append((r["start"], 0, r["size"], ws))
    return out


# ----------------------------------------------------------------------- one-scenario decisions

def single_scenario(out, census, paths):
    """Objects whose home rests on one scenario only (Review Focus 1: a byte live only on a path
    the census never ran would be placed in ROM): RAM objects the census alone put there (no
    static store) whose live bytes one scenario wrote, ROM objects (outside the text) read after
    the resume in one scenario only, and dropped or shim objects written in one scenario only.
    `paths`: the census's per-scenario files (build/census/scen_*.json)."""
    scens = []
    for p in paths:
        with open(p) as f:
            s = json.load(f)
        if s.get("scenario") in census["scenarios"]:
            scens.append(s)
    if not scens:
        return {"scenarios": [], "objects": [], "note": "no per-scenario files given"}
    per = []
    for s in scens:
        regs = {}
        for r in s["regions"]:
            b = _bits(r)
            regs[(r["start"], r["size"])] = (b["written_after_init"], b["read_after_init"])
        per.append((s["scenario"], regs))
    regions = sorted(((r["start"], r["size"]) for r in census["regions"] if r["kind"] != "stack"))
    rstarts = [a for a, _ in regions]
    res, census_only = [], []
    for o in out:
        if o["start"] < 0 or o["home"] == "stack" or (o["region"] == "text" and o["home"] == "rom"):
            continue
        i = bisect.bisect_right(rstarts, o["start"]) - 1
        if i < 0:
            continue
        rs, rn = regions[i]
        if o["start"] + o["size"] > rs + rn:
            continue
        m = ((1 << o["size"]) - 1) << (o["start"] - rs)
        wrote, read = [], []
        for name, regs in per:
            w, r = regs.get((rs, rn), (0, 0))
            if w & m:
                wrote.append(name)
            elif r & m:
                read.append(name)
        read_any = sorted(set(read) | set(wrote))
        if o["home"] == "ram" and o.get("census_only"):
            census_only.append({"start": o["start"], "size": o["size"], "area": o["area"],
                                "written_in": wrote})
        kind = None
        if o["home"] == "ram" and o.get("census_only") and len(wrote) == 1:
            kind, sc = "ram: written after the resume in one scenario only", wrote
        elif o["home"] == "rom" and not wrote and len(read) == 1:
            kind, sc = "rom: read after the resume in one scenario only", read
        elif o["home"] in ("drop", "shim") and len(wrote) == 1:
            kind, sc = "%s: written after the resume in one scenario only" % o["home"], wrote
        if kind:
            res.append({"start": o["start"], "size": o["size"], "area": o["area"],
                        "home": o["home"], "scenarios": sc, "kind": kind,
                        "read_in": read_any, "content": o.get("content", "")})
    return {"scenarios": [n for n, _ in per], "objects": res, "census_only_ram": census_only}


# ----------------------------------------------------------------------------- the real build

def _text_data_decisions(census, out):
    """census_report's text_data_writes (text and data objects written after the resume, or
    changed by the start-up only) with the layout's decision for each: ram, shim (XSP's), drop
    (with its writers listed), or patched (the pool patch's own writes: the build applies the
    patch to the ROM text, the census counted none of them as the game's; or a ROM object whose
    writers are listed and patched out: DEMO.REP's bounds)."""
    starts = [o["start"] for o in out]
    patch = {v110.POOL_PATCH[k]: k for k in ("cap_cmp", "cap_move", "debris")}
    rows = []
    for row in census.get("text_data_writes", []):
        s, n = row["start"], row["size"]
        objs = [out[i] for i in sorted({_find(starts, out, t) for t in range(s, s + n)} - {None})]
        homes = sorted({o["home"] for o in objs})
        groups = sorted({o["writers_group"] for o in objs if o.get("writers_group")})
        sites = [k for a, k in patch.items() if s <= a < s + n]
        if sites and not row["live"]:
            dec, why = "patched", "the pool patch's %s: the build writes it into the ROM text" % (
                ", ".join(sites))
        elif row["live"] and homes == ["rom"] and groups:
            dec = "patched"
            why = "ROM: its writers are listed (dropped_writers %s) and the build patches them " \
                "out (the record halves bypassed)" % ", ".join(groups)
        elif not row["live"]:
            dec, why = homes[0] if len(homes) == 1 else "/".join(homes), \
                "changed by the start-up only: its snapshot value"
        else:
            live_homes = [h for h in homes if h != "rom"] or homes
            dec = live_homes[0]
            why = {"ram": "game state written after the resume: RAM",
                   "shim": "XSP's own (its self-modified code and work variables): the shim's",
                   "drop": "dropped, its writers listed (dropped_writers)"}.get(dec, dec)
        name = TEXT_DATA_NAMES.get(s, "XSP's work variables inside its text" if
                                   XSP_TEXT[0] <= s < XSP_TEXT[1] else row.get("label", ""))
        rows.append(dict(row, decision=dec, why=why, homes=homes, name=name))
    return rows


def _breakdown(out):
    """RAM bytes by object class: pool, free_stack, game_bss (data and bss outside the classes
    below), text (text variables moved to RAM), heap, misc_bss, xc_bss, below_base, other."""
    def cls(o):
        s = o["start"]
        if POOL_RAM[0] <= s < POOL_RAM[1]:
            return "pool"
        if FREE_STACK_RAM[0] <= s < FREE_STACK_RAM[1]:
            return "free_stack"
        if o["region"] == "text":
            return "text"
        if o["region"] == "data":
            return "data"
        if o["region"].startswith("heap") or o["region"] == "gap":
            return "heap"
        if o["region"] == "below_base":
            return "below_base"
        if v110.MISC_BSS[0] <= s < v110.MISC_BSS[1]:
            return "misc_bss"
        if v110.XC_BSS[0] <= s < v110.XC_BSS[1]:
            return "xc_bss"
        return "game_bss"
    b = Counter()
    for o in out:
        if o["home"] == "ram":
            b[cls(o)] += o["size"]
    keys = ["pool", "free_stack", "game_bss", "data", "text", "misc_bss", "xc_bss", "heap",
            "below_base"]
    return {k: b.get(k, 0) for k in keys}


def _pool_cut_reads(census):
    """Bytes of the slots the pool patch leaves out that the census saw read after the resume
    (never written: zero in the patched original), the census's own stub left out:
    [{start, size, slot, offset, scenarios?}]."""
    r = next(x for x in census["regions"] if x["name"] == "pool")
    b = _bits(r)
    ro = b["read_after_init"] & ~b["written_after_init"]
    stub = v110.POOL_PATCH["stub"]
    out = []
    for off, n in cr.bit_runs(ro):
        a = r["start"] + off
        if a < POOL_RAM[1] or stub <= a < stub + 32:
            continue
        out.append({"start": a, "size": n, "slot": (a - v110.POOL[0]) // v110.SLOT,
                    "offset": (a - v110.POOL[0]) % v110.SLOT})
    return out


# What each text or data object written after the resume (or changed by the start-up) is.
TEXT_DATA_NAMES = {
    0x4034: "the pool build loop ($4034): the pool patch's cap immediates at $407C and $4082",
    0x10972: "the debris spawner ($10972): the pool patch's jmp to its stub",
    0x2CF40: "XSP's self-modified code (xsp_out)",
    0x2D888: "XSP's self-modified code",
    0x2F3C6: "a long of the game's assembly module after XSP, set by the start-up",
    0x2F3CA: "the CRTC R21 ($E8002A) copy $2F2AA keeps (the game's assembly module after XSP)",
    0x2F704: "the 512-byte table at $2F722 that $2F3CC fills (bit masks or'ed in by coordinate), "
             "a work area inside the assembly module's text",
    0x2FA58: "a long of the assembly module, set by the start-up",
    0x345E0: "the random number routine's ($345C8) state: 2 bytes at $345E0 (stored at $345BE, "
             "$345CE); the census's 2,050-byte span is cut to them",
    0x39F7C: "an XC library text variable (stored at $39EF0)",
    0x3B8BA: "XC library text variables (stored at $39EEA)",
    0x3C21E: "the replay recorder's pointers",
    0x3C222: "the replay recorder's pointers",
    0x3C226: "the replay recorder's pointers",
    0x3C22A: "the replay recorder's pointers",
    0x3CE7C: "a long the start-up sets (tested at $3872/$3882 before two calls)",
    0x46860: "game state in data, stored by $44A2 (a switch)",
    0x46864: "game state in data, stored by $44A2 (a switch)",
    0x4898C: "the palette oscillator (the per-blank routine $5A3A)",
    0x48990: "the palette oscillator (the per-blank routine $5A3A)",
}


def build(orig_dir, census_path, preinit_dir, scenario_paths=()):
    with open(os.path.join(orig_dir, "sz2.bin"), "rb") as f:
        img = f.read()
    with open(os.path.join(orig_dir, "sz2.json")) as f:
        meta = json.load(f)
    census = cr.load(census_path)
    with open(os.path.join(preinit_dir, "snapshot.json")) as f:
        snap = json.load(f)
    with open(os.path.join(preinit_dir, "memory.bin"), "rb") as f:
        mem = f.read()
    lay = snap["layout"]
    text, data, bss = meta["text"], meta["data"], meta["bss"]
    if (lay["text"], lay["data"], lay["bss"]) != ([0, text], [text, data], [text + data, bss]):
        raise ValueError("snapshot layout differs from sz2.json")
    # heap blocks at the resume: census and snapshot agree on every start and size
    cheap = [(h["start"], h["size"]) for h in census["heap_blocks"] if h.get("in_snapshot")]
    sheap = [(h["start"], h["size"]) for h in snap["heap"]]
    if cheap != sheap:
        raise ValueError("heap blocks differ between the census and the snapshot")
    heap_index = {s: i for i, (s, _) in enumerate(sheap)}
    heap_class = {h["start"]: h for h in census["heap"] if h.get("at_resume")}
    stack_lo, stack_n = lay["stack_area"]
    stack_hi = stack_lo + stack_n
    regions = sorted(census["regions"], key=lambda r: r["start"])
    st = next(r for r in regions if r["kind"] == "stack")
    if (st["start"], st["size"]) != (stack_lo, stack_n):
        raise ValueError("stack area differs between the census and the snapshot")
    pos = 0
    for r in regions:
        if r["start"] != pos:
            raise ValueError("census regions leave a hole at $%X" % pos)
        pos = r["start"] + r["size"]
    if pos != len(mem):
        raise ValueError("census regions end at $%X, memory.bin at $%X" % (pos, len(mem)))

    targets = cr.reloc_targets(img, meta["relocs"])
    demo = demo_ranges(mem)
    extra = {POOL_RAM[1], FREE_STACK_RAM[1], v110.REPLAY[1] - 4}
    for lo, hi, *_ in FIXED:
        extra |= {lo, hi}
    for lo, hi in demo.values():
        extra |= {lo, hi}
    cuts = sorted(set(targets) | extra)

    def ptr_target(p):
        v = struct.unpack_from(">I", mem, p)[0] & 0xFFFFFF
        return v - 0x1000000 if v & 0x800000 else v

    ptr_targets = {p: ptr_target(p) for p in snap["pointers"]}
    with open(os.path.join(preinit_dir, "below_base.bin"), "rb") as f:
        below = f.read()
    blo = lay["below_base_bin"][0]
    for p in snap["pointers_below_base"]:
        v = struct.unpack_from(">I", below, p - blo)[0] & 0xFFFFFF
        ptr_targets[p] = v - 0x1000000 if v & 0x800000 else v
    all_targets = sorted(set(targets) | set(ptr_targets.values()))

    def referenced(a, b):
        i = bisect.bisect_left(all_targets, a)
        return i < len(all_targets) and all_targets[i] < b

    outside = {p: t for p, t in ptr_targets.items() if t < 0}
    code = inv.disassemble(img, meta)
    accesses = static_accesses(img, meta, code, (XSP_TEXT,), outside)

    objs = _text_objects(meta, code, census, targets, set(ptr_targets.values()))
    for r in regions:
        if r["kind"] == "text":
            continue
        if r["kind"] == "stack":
            objs.append({"start": stack_lo, "size": stack_n - STACK_SIZE, "region": "stack",
                         "area": "stack", "kind": "stack", "fixed": "drop",
                         "fixed_why": "rule 4: C stack below the port's %d bytes (dead)" % STACK_SIZE})
            objs.append({"start": stack_hi - STACK_SIZE, "size": STACK_SIZE, "region": "stack",
                         "area": "stack", "kind": "stack", "fixed": "stack",
                         "fixed_why": "C stack top (live frames from sp $%X)" % snap["sp"]})
            continue
        objs.extend(_region_objects(census, r, cuts, heap_index, heap_class, referenced, demo))
    for name in ("cmdline", "env", "psp"):
        s, n = lay[name]
        objs.append({"start": s, "size": n, "region": "below_base", "area": name,
                     "kind": "below_base", "static_writes": 0, "census_owner": None})
    objs.sort(key=lambda o: o["start"])
    with open(os.path.join(orig_dir, "inventory.json")) as f:
        inventory = json.load(f)
    reach_full = _reachable_after_resume(img, meta, snap, mem, inventory)
    if len(reach_full) != snap["after_resume"]["instructions"]:
        raise ValueError("reachability after the resume point: %d instructions here, %d in the "
                         "snapshot" % (len(reach_full), snap["after_resume"]["instructions"]))
    reach = _reachable_after_resume(img, meta, snap, mem, inventory, stop=tuple(CUTS),
                                    port=True)
    reach_saves = _reachable_after_resume(img, meta, snap, mem, inventory, port=True)
    reach_run = review_reach(img, meta, snap, mem, inventory)
    cut_callers = sorted(a for a in reach_saves if code.ins.get(a) is not None and
                         inv._call_target(code, code.ins[a]) in CUTS)
    count_writes(objs, accesses, reach)
    bad = [o["start"] for o in objs if o.get("code") and o.get("static_writes")]
    if bad:
        raise ValueError("stores into code at %s" % ", ".join("$%X" % a for a in bad))

    live_runs = []
    for r in regions:
        if r["kind"] == "stack":
            continue
        b = _bits(r)
        fd = cr.decode_bitmap(r["file_data"], r["size"]) if r.get("file_data") else 0
        wa = b["written_after_init"] & sum_others(b["writers"]) & ~fd
        for off, span, _ in cr.live_runs(wa, r["size"], gap=1):
            live_runs.append((r["start"] + off, r["start"] + off + span))
    groups = merge_objects(objs, accesses, KNOWN_ARRAYS, live_runs)

    ghome = [home_of(objs[g["lo"]:g["hi"] + 1]) for g in groups]

    out = []
    startup_only = []
    for g, (home, why) in zip(groups, ghome):
        pieces = objs[g["lo"]:g["hi"] + 1]
        first = pieces[0]
        spcs = sorted({a for p in pieces for a in p.get("startup_pcs", ())})
        if spcs and home != "ram":
            why += STARTUP_NOTE
            startup_only.append({"start": first["start"], "size": sum(p["size"] for p in pieces),
                                 "area": first.get("area"), "home": home, "startup_pcs": spcs[:8]})
        o = {"start": first["start"], "size": sum(p["size"] for p in pieces),
             "region": first["region"], "area": first.get("area"), "home": home, "addr": None,
             "why": why, "pieces": len(pieces)}
        for k in ("writers_group", "demo", "content", "heap_class"):
            v = next((p[k] for p in pieces if p.get(k)), None)
            if v:
                o[k] = v
        if home == "ram":
            o["census_live"] = any(p.get("census_owner") == "counted" for p in pieces)
            o["census_only"] = not any(p.get("static_writes") for p in pieces) and \
                not any(p.get("fixed") for p in pieces)
        if g["why"]:
            o["merged"] = g["why"][:6] + (["+%d more" % (len(g["why"]) - 6)] if len(g["why"]) > 6 else [])
        if first.get("code"):
            o["code"] = True
        out.append(o)
    # text that stays in place: one object per run of in-place pieces
    merged = []
    for o in out:
        p = merged[-1] if merged else None
        if p and o["region"] == "text" and p["region"] == "text" and o["home"] == p["home"] == "rom" \
                and "merged" not in o and "merged" not in p:
            p["size"] += o["size"]
            p["pieces"] += o["pieces"]
            p["why"] = "text in place (code, constants, variables nothing stores to after init)"
            p.pop("code", None)
            continue
        merged.append(dict(o))
    out = merged
    for o in out:
        if o["region"] == "text" and o["home"] == "rom":
            o["why"] = o["why"] if o.get("merged") else \
                "text in place (code, constants, variables nothing stores to after init)"
            o.pop("code", None)
        if o["region"] == "stack" and o["home"] == "stack":
            o["addr"] = STACK_TOP - o["size"]
    res = place(out, _even(GAME_ROM + text), ROM_TABLES)
    unmerged = unmerged_indexed(out, accesses, index_bases(img, meta, code), reach_run, ROM_TABLES)
    ram_used, shim_dead = res["ram_used"], res["shim_dead"]
    if res["rom_end"] > ROM_END:
        raise ValueError("ROM overflows: ends at $%X (ROM_END $%X)" % (res["rom_end"], ROM_END))

    starts = [o["start"] for o in out]

    def obj_at(t):
        i = _find(starts, out, t)
        return out[i] if i is not None else None

    # PC-relative references (game/library code) into text that moved
    fix = []
    for a in sorted(code.ins):
        ins = code.ins[a]
        if XSP_TEXT[0] <= a < XSP_TEXT[1] or \
                ins.mn.startswith(("b", "db")) and ins.mn not in ("bset", "bclr", "bchg", "btst"):
            continue
        if ins.mn in ("jmp", "jsr"):
            continue
        for op in ins.ops:
            if op.kind in ("pcrel", "pcidx") and 0 <= op.val < text:
                o = obj_at(op.val)
                if o and o["home"] != "rom":
                    fix.append({"at": a, "size": ins.size, "insn": ins.text, "target": op.val,
                                "object": o["start"], "home": o["home"], "addr": o["addr"]})
    # references of the game/library (relocations outside XSP's text, snapshot pointers outside
    # XSP's own memory) into shim/drop objects: they point at SHIM_DEAD
    dead = []
    for rl in meta["relocs"]:
        if XSP_TEXT[0] <= rl < XSP_TEXT[1]:
            continue
        t = struct.unpack_from(">I", img, rl)[0]
        o = obj_at(t)
        if o and o["home"] in ("shim", "drop"):
            dead.append({"reloc": rl, "target": t, "home": o["home"], "object": o["start"]})
    ptr_dead = Counter()
    for p, t in ptr_targets.items():
        o, src = obj_at(t), obj_at(p)
        if o and o["home"] in ("shim", "drop") and src and src["home"] in ("ram", "rom", "stack"):
            ptr_dead[o["home"]] += 1
    ends = []
    end_of = {o["start"] + o["size"]: o for o in out}
    relocs = set(meta["relocs"])
    for p, t in sorted(ptr_targets.items()):
        prev, nxt, holder = end_of.get(t), obj_at(t), obj_at(p)
        if t == lay["ram_end"] and holder and holder["home"] not in ("shim", "drop"):
            ends.append({"pointer": p, "target": t, "tag": ["ram_end"], "map_to": RAM_LO + ram_used,
                         "map_why": "RAM end: the end of the game RAM used", "prev": None,
                         "prev_home": None, "prev_end_addr": None, "next": None, "next_home": None})
            continue
        if p in relocs or not prev or not nxt or nxt["region"].startswith("heap:") and \
                prev["region"] == nxt["region"]:
            continue
        if not holder or holder["home"] in ("shim", "drop"):
            continue
        if prev["home"] == nxt["home"] and prev["home"] in ("ram", "rom") and \
                prev["addr"] + prev["size"] == nxt["addr"]:
            continue
        prev_end = (prev["addr"] + prev["size"]) if prev["home"] in ("ram", "rom", "stack") else None
        tags = _boundary_tags(lay, t)
        if "stack_area_start" in tags:
            to, how = STACK_TOP - STACK_SIZE, "stack bottom: the Neo Geo stack region's start"
        elif "stack_area_end" in tags:
            to, how = STACK_TOP, "stack top"
        elif ("heap_head_start" in tags or "heap_start" in tags) and nxt["home"] == "ram":
            to, how = nxt["addr"], "malloc arena: its head / first block, in RAM"
        elif "heap_head_start" in tags or "heap_start" in tags:
            to, how = RAM_LO + ram_used, "malloc arena: the end of the game RAM used"
        elif "text_start" in tags:
            to, how = nxt["addr"], "program start: the text at game_rom"
        elif tags:
            to, how = prev_end, "end of the object before it"
        else:
            to, how = nxt["addr"], "start of the object it points to (no layout boundary here)"
        ends.append({"pointer": p, "target": t, "tag": tags or ["?"], "map_to": to, "map_why": how,
                     "prev": prev["start"], "prev_home": prev["home"], "prev_end_addr": prev_end,
                     "next": nxt["start"], "next_home": nxt["home"]})

    dw, ambiguous = dropped_writers(out, code, img, meta, census, accesses, reach, reach_saves,
                                   heap_class)
    violations = coverage(out, _census_live(census), dw)
    totals = {h: sum(o["size"] for o in out if o["home"] == h) for h in HOMES}
    static_ram = [{"start": o["start"], "size": o["size"], "area": o["area"], "why": o["why"]}
                  for o in out if o["home"] == "ram" and not o["census_live"]]
    rom_objs = [o for o in out if o["home"] == "rom"]
    rom_by = Counter()
    for o in rom_objs:
        k = "text" if o["region"] == "text" else "data" if o["region"] == "data" else \
            "bss" if o["region"] == "bss" else "heap" if o["region"].startswith("heap") else "other"
        rom_by[k] += o["size"]
    heap_rom = Counter()
    for o in rom_objs:
        c = o.get("content", "")
        if o["region"].startswith("heap"):
            heap_rom["tunes (MDC)" if ".MDC" in c else "effects (PCM)" if ".pcm" in c else
                     "composite sprite table" if "composite" in c else "built by the start-up"
                     if "built by the start-up" in c else "other"] += o["size"]
    c1715 = obj_at(COARSE_1715[0])
    named = {"1715": {"what": "%s (heap block $%X, data $%X-$%X): the coarse census's 1,715 bytes "
                              "at $%X-$%X; the per-byte census sees %d of its bytes written" % (
                                  c1715.get("content", "?"), c1715["start"] - HEAP_HEADER,
                                  c1715["start"], c1715["start"] + c1715["size"] - 1,
                                  COARSE_1715[0], COARSE_1715[1] - 1,
                                  next(h["live"] for h in census["heap"]
                                       if h["start"] == c1715["start"] - HEAP_HEADER)),
                      "home": c1715["home"], "start": c1715["start"], "size": c1715["size"]}}
    return {
        "legend": {
            "region": "text | data | bss | heap:<n> (n = index in snapshot.json's heap) | stack | "
                      "gap (after bss, before the heap) | heap_gap | heap_head (malloc arena "
                      "head) | below_base (area: cmdline, env, psp; negative offsets)",
            "home": "ram (RAM_LO..) | rom (text in place at game_rom + start, others after it) | "
                    "shim / drop (no copy: every reference -> shim_dead) | stack (top of the "
                    "original's C stack under stack.top)",
            "addr": "Neo Geo address of the object's first byte",
            "writers_group": "the dropped_writers entry listing every instruction that writes it",
        },
        "game_rom": GAME_ROM, "shim_dead": shim_dead, "shim_dead_size": SHIM_DEAD_SIZE,
        "rom_used": res["rom_end"] - GAME_ROM, "rom_end": res["rom_end"], "rom_limit": ROM_END,
        "rom_by_kind": dict(rom_by), "heap_rom": dict(heap_rom),
        "ram": [RAM_LO, RAM_LO + ram_used], "ram_used": ram_used, "ram_limit": RAM_LIMIT,
        "ram_end_addr": RAM_LO + ram_used, "breakdown": _breakdown(out),
        "stack": {"addr": STACK_TOP - STACK_SIZE, "top": STACK_TOP,
                  "orig": [stack_hi - STACK_SIZE, stack_hi], "sp": snap["sp"]},
        "memory_bin": len(mem), "totals": totals,
        "pool": {"slots": v110.POOL_CAP, "ram": list(POOL_RAM), "free_stack": list(FREE_STACK_RAM)},
        "demo": {"rom": [list(demo["stick"]), list(demo["buttons"])],
                 "bytes": sum(hi - lo for lo, hi in demo.values()),
                 "state": [{"start": o["start"], "size": o["size"], "addr": o["addr"],
                            "home": o["home"]} for a, _ in v110.DEMO_STATE
                           for o in [obj_at(a)]],
                 "pointers_at_resume": {"$%X" % a: struct.unpack_from(">I", mem, a)[0]
                                        for a in range(v110.RECORDER_PTRS[0],
                                                       v110.RECORDER_PTRS[1], 4)}},
        "cuts": {"functions": {"$%X" % f: w for f, w in sorted(CUTS.items())},
                 "returns": {"$%X" % f: w for f, w in sorted(CUT_RETURNS.items())},
                 "callers": cut_callers,
                 "instructions_left_out": len(reach_saves) - len(reach),
                 "not_code": {"$%X" % a: w for a, w in sorted(NOT_CODE.items())}},
        "reach": {"snapshot": len(reach_full), "port_uncut": len(reach_saves),
                  "port": len(reach), "review": len(reach_run)},
        "dropped_writers": dw, "ambiguous_census_pcs": ambiguous,
        "pool_cut_reads": _pool_cut_reads(census),
        "coverage_violations": violations,
        "text_data_writes": _text_data_decisions(census, out),
        "single_scenario": single_scenario(out, census, scenario_paths),
        "named": named,
        "objects": out,
        "pcrel_fixups": fix,
        "dead_relocs": dead, "dead_pointers": dict(ptr_dead),
        "end_pointers": ends,
        "unmerged_indexed": unmerged,
        "rom_tables": res["rom_tables"],
        "static_ram": static_ram, "startup_only": startup_only,
        "scan": write_census(img, meta, code),
        "scan_accesses": len(accesses),
    }


# ----------------------------------------------------------------------------------- report

def _h(v):
    return ("-$%X" % -v) if v < 0 else "$%X" % v


def _ranges(rs):
    return ", ".join("$%X-$%X" % (lo, hi - 1) for lo, hi in rs)


def render_md(lay):
    L = ["# v1.10's object layout on the Neo Geo", "",
         "Generated by `make layout` (`tools/layout.py`; rules in its docstring; the v1.10 port's "
         "Plan 1 Task 8). Offsets are base-0 (SZ2.X's image offsets, as in `ram-census.md`); "
         "addresses are the Neo Geo's. Sizes in bytes. Full list: `build/link/layout.json`. The "
         "memory gate (Task 9) takes `ram_used`; nothing here is its verdict.", ""]
    t = lay["totals"]
    L += ["## Totals", "",
          "| Home | Bytes | Objects | Where |", "|---|---|---|---|"]
    n = Counter(o["home"] for o in lay["objects"])
    where = {"ram": "work RAM $%06X-$%06X (%d bytes; the game's window is %d)" % (
                 lay["ram"][0], lay["ram"][1] - 1, lay["ram_used"], lay["ram_limit"]),
             "rom": "P-ROM from $%06X (text in place, then the ROM objects)" % lay["game_rom"],
             "shim": "nowhere: references go to SHIM_DEAD $%06X" % lay["shim_dead"],
             "drop": "nowhere: references go to SHIM_DEAD $%06X" % lay["shim_dead"],
             "stack": "stack $%06X-$%06X" % (lay["stack"]["addr"], lay["stack"]["top"] - 1)}
    for h in HOMES:
        L.append("| %s | %d | %d | %s |" % (h, t[h], n[h], where[h]))
    b = lay["breakdown"]
    what = {"pool": "the object pool, %d slots x $80 (rule A)" % lay["pool"]["slots"],
            "free_stack": "the free-slot stack, %d longs (rule A)" % lay["pool"]["slots"],
            "game_bss": "the game's bss (score table, settings, globals, player shots, the "
                        "menus' work, ...)",
            "data": "game state in data", "text": "text variables moved to RAM (the game's "
                                                  "assembly modules, the XC library's)",
            "misc_bss": "the assembly modules' and XC's variables ($61E80-$61FFB)",
            "xc_bss": "the XC library's bss (stdio's FILE table and buffers, the startup's "
                      "variables)",
            "heap": "malloc arena / heap blocks", "below_base": "PSP, environment, command line"}
    L += ["", "## RAM: `ram_used` = %d" % lay["ram_used"], "",
          "Bytes of game objects placed in RAM (their extent from $%06X), by class, beside the "
          "game's window from `tools/shim_ram.py` (%d bytes)." % (lay["ram"][0], lay["ram_limit"]),
          "", "| Class | Bytes | What |", "|---|---|---|"]
    for k, v in b.items():
        L.append("| %s | %d | %s |" % (k, v, what[k]))
    L += ["| **ram_used** | **%d** | the game's window: %d |" % (lay["ram_used"], lay["ram_limit"]),
          ""]
    co = lay["single_scenario"].get("census_only_ram") or []
    if co:
        L += ["RAM objects the census alone puts there (no store that the static scan resolves), with "
              "the scenarios that wrote them: %s. The XC library's (its bss from $921C4: stdio's "
              "state, $92612 the malloc arena's head pointer) were written only in the scenarios "
              "that saved the score table (not in impossible, which never saved): most likely by "
              "the save path, which the port cuts; the census has no writer pcs to prove it." % "; ".join(
                  "$%X %d (%s, %s)" % (o["start"], o["size"], o["area"],
                                       ", ".join(o["written_in"]) or "-") for o in co), ""]
    rb = lay["rom_by_kind"]
    L += ["## ROM", "",
          "- **rom_end $%06X** (%d bytes from $%06X, SHIM_DEAD's %d bytes last) of the 2 MB P-ROM "
          "read flat (ROM_END $%06X): %d bytes to spare." % (
              lay["rom_end"], lay["rom_used"], lay["game_rom"], lay["shim_dead_size"],
              lay["rom_limit"], lay["rom_limit"] - lay["rom_end"]),
          "- By kind: %s." % ", ".join("%s %d" % kv for kv in sorted(rb.items(), key=lambda x: -x[1])),
          "- Heap blocks in ROM (their data; the headers dropped): %s. The tunes and effects are "
          "here because the game reads them (the census: rule 5); the port plays recordings "
          "(V-ROM), so the sound data may later shrink to what the shim needs to tell one cue "
          "from another." % ", ".join("%s %d" % kv for kv in sorted(lay["heap_rom"].items(),
                                                                    key=lambda x: -x[1])),
          ""]
    pc = lay["pool_cut_reads"]
    L += ["## The pool (rule A)", "",
          "- The pool: $%X-$%X, %d bytes, one RAM object; the free-slot stack $%X-$%X, %d bytes. "
          "The slots the pool patch never builds and the longs it never uses are dropped." % (
              lay["pool"]["ram"][0], lay["pool"]["ram"][1] - 1,
              lay["pool"]["ram"][1] - lay["pool"]["ram"][0], lay["pool"]["free_stack"][0],
              lay["pool"]["free_stack"][1] - 1,
              lay["pool"]["free_stack"][1] - lay["pool"]["free_stack"][0]),
          "- Read in the dropped slots (never written, so zero in the patched original; the "
          "census's stub left out): %d places: %s. One reader, harmless (v1.10 Plan 2 Task 6, "
          "docs/notes/v110-boot.md \"The reads past the capped pool\"; v110.POOL_CUT_READER): "
          "the spawner $%X reads the angle table $%X at 4 x an unmasked random word (anywhere "
          "within +-128 KB, the pool's dropped tail included); the words it reads go only to the "
          "child's +$4/+$6, which the child's handler $%X rewrites before their only reader. On "
          "the Neo Geo the read stays in P-ROM (the table's ROM copy +-128 KB); no patch." % (
              len(pc), ", ".join("$%X (slot %d +$%X, %d)" % (x["start"], x["slot"], x["offset"],
                                                             x["size"]) for x in pc) or "none",
              v110.POOL_CUT_READER["spawner"], v110.POOL_CUT_READER["table"],
              v110.POOL_CUT_READER["child"]),
          ""]
    dw = lay["dropped_writers"]
    L += ["## Dropped objects and their writers (rule B)", "",
          "Every instruction that writes a dropped object (or DEMO.REP's ROM bytes, or PCG_DAT), "
          "for link.py to patch out: the census's writer pcs (MAME's pc at the access) mapped "
          "back to the writing instruction, and the static scan's stores by code that can run "
          "after the resume. %d instructions in %d groups." % (
              sum(len(e["writers"]) for e in dw.values()), len(dw)), ""]
    for g, e in dw.items():
        rs = e["ranges"]
        shown = _ranges(rs) if len(rs) <= 8 else "%s and %d more (malloc headers)" % (
            _ranges(rs[:4]), len(rs) - 4)
        L += ["### %s (%d)" % (g, len(e["writers"])), "", e["why"], "", "Objects: %s." % shown]
        if e.get("cut_at"):
            L.append("Cut at the call: %s." % "; ".join("%s %s" % kv for kv in e["cut_at"].items()))
        if e["writers"]:
            L += ["", "| Instruction | Code | Census pcs | Writes | Path | Reachable (port) |",
                  "|---|---|---|---|---|---|"]
            for w in e["writers"]:
                L.append("| $%X | `%s` | %s | %d | %s | %s |" % (
                    w["at"], w["insn"], ", ".join("$%X" % p for p in w["census_pcs"]) or
                    ("static" if w["static"] else "-"), w["writes"], w.get("path", "-"),
                    "yes" if w["reachable"] else "no (cut)" if w["reachable_uncut"]
                    else "no"))
        L.append("")
    amb = lay["ambiguous_census_pcs"]
    if amb:
        L += ["Census pcs two instructions explain (both listed): %s." % "; ".join(
            "$%X -> %s" % (a["pc"], ", ".join("$%X" % c for c in a["candidates"])) for a in amb), ""]
    d = lay["demo"]
    ptr = d["pointers_at_resume"]
    L += ["## The attract demo", "",
          "The start-up loads `ETC_DAT/DEMO.REP` (1,600 bytes: an 18-byte header into the game "
          "block $4A0CE, the stick bytes, a 4-byte count, the button bytes) into the recorder's "
          "buffer's two ends; in the attract demo the recorder's routines run their playback "
          "halves ($F26 with a non-zero flag: $FE6-$1035; $1048: $10C4-$1105) and read it back.",
          "",
          "- **Placed:** DEMO.REP's bytes, %d, in ROM: %s (the stick bytes up to the stick end "
          "pointer, the button bytes from the buttons pointer to the stick state)." % (
              d["bytes"], _ranges(d["rom"])),
          "- **In RAM (the demo's state, v110.DEMO_STATE, 14 bytes):** %s. The playback halves "
          "move them every frame and the init halves ($F06, $1036) reset them at each demo or "
          "game start: the stick pointer $3C22A (at the resume $%X), the buttons pointer $3C222 "
          "($%X), the stick value and run $81FFC/$81FFE, the button frame count $82002." % (
              ", ".join("$%X-$%X at $%06X" % (x["start"], x["start"] + x["size"] - 1, x["addr"])
                        for x in d["state"]), ptr["$3C22A"], ptr["$3C222"]),
          "- **ROM:** DEMO.REP's bounds $3C21E ($%X) and $3C226 ($%X), which only the record "
          "halves and the DEMO.REP load and save write." % (ptr["$3C21E"], ptr["$3C226"]),
          "- **Dropped:** the rest of the buffer and the first-frame flag $82000, with their "
          "writers above.",
          "- **Recording goes** (link.py's BUILD_CODE): in play the record halves only return the "
          "input ($456E stick, $45AE buttons; d0 is never changed after them), so each becomes "
          "one branch to its return ($F52 -> bra.s $FB2, $1078 -> bra.s $10C0) and the init "
          "store to $82000 ($F1C) goes. In the original a game's recording overwrote DEMO.REP's "
          "bytes, so the next attract demo replayed the last game played; the port always shows "
          "DEMO.REP. In play the original still moves the demo's state (the record halves); the "
          "port does not: the lock-step must not count those 14 bytes there.",
          ""]
    cu = lay["cuts"]
    L += ["## The saves, the cuts and the heap", "",
          "No saves (spec): the linker makes every call to the save functions a no-op, and the "
          "port has no exit and no printf (spec: the title loses exit; the C library's file I/O, "
          "malloc and printf go). These are the cuts; the calls to them in the reachable code are "
          "at %s. Code reachable only through them (%d instructions: fopen, fwrite, fclose, "
          "XC's malloc and free, the exit path) is left out of the reachability rule 2 uses." % (
              ", ".join("$%X" % a for a in cu["callers"]), cu["instructions_left_out"]),
          ""] + ["- %s: %s. **The build:** %s." % (k, w, cu["returns"][k])
                 for k, w in cu["functions"].items()] + [
          "",
          "Inventory pointers taken as data by the port's walk: %s." % "; ".join(
              "%s %s" % kv for kv in cu["not_code"].items()),
          "",
          "- **Kept:** the ranking's table ($49FB4-$4A0A3, in RAM: name entry writes it), "
          "SCORE.DAT's default copy in data ($3C2C0, ROM: the score reset copies it with $1140).",
          "- **Dropped, with their writers (group malloc_arena):** the arena head, the gap after it, "
          "the free blocks (stdio's buffer for the saves, the one made inside it after the "
          "resume, the never-used ones) and every malloc header.",
          "- **ROM:** every block read after the resume and never written (the 13 tunes, 31 of the "
          "33 effects, the composite sprite table, the block the start-up builds) and the 2 "
          "effects no scenario played (it_1up_g.pcm, it_all.pcm: untouched, kept as the game may "
          "play them).",
          "- **The shim's:** PCG_ALT (XSP's work table) and PCG_DAT (the patterns: C-ROM on the "
          "Neo Geo; its one writer, XSP's rotation option, listed in group pcg_dat).",
          "- **In RAM from the heap: %d bytes.**" % lay["breakdown"]["heap"],
          ""]
    hb = Counter()
    for o in lay["objects"]:
        if o["region"].startswith("heap:"):
            hb[(o.get("heap_class", "?") if o["size"] != HEAP_HEADER else "header", o["home"])] += o["size"]
    L += ["| Heap block class | Home | Bytes |", "|---|---|---|"]
    for (c, h), v in sorted(hb.items()):
        L.append("| %s | %s | %d |" % (c, h, v))
    L.append("")
    nm = lay["named"]["1715"]
    L += ["## The 1,715-byte block", "",
          "The coarse census's \"1,715-byte malloc block above the image\" (v110-recon.md, the "
          "spec's Memory) is %s. Home: %s (XSP's, as v0.10's PCG_ALT)." % (nm["what"], nm["home"]),
          ""]
    L += ["## Text and data written by the program", "",
          "census_report's list (written after the resume, or changed by the start-up only), with "
          "the layout's decision.", "",
          "| Start | Size | Written | Start-up only | Decision | What |", "|---|---|---|---|---|---|"]
    for r in lay["text_data_writes"]:
        L.append("| $%X | %d | %d | %d | %s | %s |" % (r["start"], r["size"], r["live"],
                                                      r["init_changed"], r["decision"], r["name"]))
    L.append("")
    ss = lay["single_scenario"]
    L += ["## Decisions resting on one scenario", ""]
    if not ss["scenarios"]:
        L += ["Not computed: %s." % ss.get("note", "no per-scenario files"), ""]
    else:
        by = Counter((o["kind"], o["scenarios"][0]) for o in ss["objects"])
        byb = Counter()
        for o in ss["objects"]:
            byb[(o["kind"], o["scenarios"][0])] += o["size"]
        L += ["From the census's per-scenario files (%s): objects whose home rests on what one "
              "scenario did (Review Focus 1)." % ", ".join(ss["scenarios"]), "",
              "| Kind | Scenario | Objects | Bytes |", "|---|---|---|---|"]
        for (k, sc), v in sorted(by.items()):
            L.append("| %s | %s | %d | %d |" % (k, sc, v, byb[(k, sc)]))
        L += ["", "Outside ROM, and ROM objects of 2 KB and more:", "",
              "| Start | Size | Area | Home | Scenario | What |", "|---|---|---|---|---|---|"]
        for o in ss["objects"]:
            if o["home"] != "rom" or o["size"] >= 2048:
                L.append("| $%X | %d | %s | %s | %s | %s |" % (
                    o["start"], o["size"], o["area"], o["home"], o["scenarios"][0],
                    o.get("content") or ""))
        L.append("")
    cv = lay["coverage_violations"]
    L += ["## Coverage", "",
          "Census-live bytes neither in RAM, nor XSP's own in the shim, nor in an object whose "
          "writers are listed: %d objects%s." % (
              len(cv), (": " + ", ".join("$%X (%s, %d live)" % (v["start"], v["home"], v["live"])
                                         for v in cv)) if cv else ""), ""]
    L += ["## Biggest RAM objects", "",
          "| Start | Size | Area | Neo Geo | Pieces | Why |", "|---|---|---|---|---|---|"]
    for o in sorted([o for o in lay["objects"] if o["home"] == "ram"],
                    key=lambda o: (-o["size"], o["start"]))[:25]:
        L.append("| %s | %d | %s | $%06X | %d | %s |" % (_h(o["start"]), o["size"], o["area"],
                                                       o["addr"], o["pieces"], o["why"]))
    L += ["", "## Merged objects", "",
          "Objects joined from several pieces (rule 1).", "",
          "| Start | Size | Area | Home | Pieces | Evidence |", "|---|---|---|---|---|---|"]
    for o in lay["objects"]:
        if o.get("merged"):
            L.append("| %s | %d | %s | %s | %d | %s |" % (_h(o["start"]), o["size"], o["area"],
                                                         o["home"], o["pieces"], "; ".join(o["merged"])))
    L += ["", "## ROM tables kept at their offsets", "",
          "Tables indexed through forms the static scan does not see as indexed (`ROM_TABLES`): "
          "their ROM pieces sit at their original distance from the table's start. A piece with "
          "another home keeps it and leaves a slot (a shadow) that link.py fills with its "
          "snapshot bytes, relocated.", "",
          "| Table | Size | Neo Geo | Shadows | What |", "|---|---|---|---|---|"]
    for t in lay.get("rom_tables", ()):
        L.append("| %s | %d | $%06X | %s | %s |" % (
            _h(t["lo"]), t["hi"] - t["lo"], t["addr"],
            ", ".join("%s+%d (RAM $%06X, slot $%06X)" % (_h(sh["start"]), sh["size"], sh["ram"],
                                                        sh["rom"]) for sh in t["shadows"])
            or "none", t["why"]))
    L += ["", "## RAM because code stores to them, not because the census saw it", "",
          "Objects with no game-state byte written after the resume in the census that the static "
          "scan finds a store to from code that can run after it. %d objects, %d bytes." % (
              len(lay["static_ram"]), sum(o["size"] for o in lay["static_ram"])),
          "", "| Start | Size | Area | Why |", "|---|---|---|---|"]
    for o in lay["static_ram"]:
        L.append("| %s | %d | %s | %s |" % (_h(o["start"]), o["size"], o["area"], o["why"]))
    so = lay["startup_only"]
    L += ["", "## Stored only by code that does not run after the resume: ROM", "",
          "Objects only code outside the port's reachability stores to (the start-up, the cuts): "
          "their snapshot value in ROM (or their home by rules 3-5). %d objects, %d bytes." % (
              len(so), sum(o["size"] for o in so)), "",
          "| Start | Size | Area | Home | Storing code |", "|---|---|---|---|---|"]
    for o in so:
        L.append("| %s | %d | %s | %s | %s |" % (_h(o["start"]), o["size"], o["area"], o["home"],
                                                ", ".join(_h(a) for a in o["startup_pcs"])))
    L += ["", "## Text variables moved out of the text", "",
          "| Start | Size | Home | Neo Geo |", "|---|---|---|---|"]
    for o in lay["objects"]:
        if o["region"] == "text" and o["home"] != "rom":
            L.append("| %s | %d | %s | $%06X |" % (_h(o["start"]), o["size"], o["home"], o["addr"]))
    fx = lay["pcrel_fixups"]
    r = lay["reach"]
    L += ["", "PC-relative references to them in game/library code (link.py must redirect "
          "these): %d, at %s." % (len(fx), ", ".join(_h(f["at"]) for f in fx) or "none"), ""]
    L += ["## For link.py", "",
          "- Reachability after the resume: %d instructions (the snapshot's walk); %d by the "
          "port's walk (a code address in the live stack a root only as a return address: the XC "
          "startup's stack holds the entry $398FC, which made main's start-up look reachable; "
          "function references only through relocated operands, PC-relative calls and peas); "
          "%d with the cuts left out: rule 2 uses the last; %d without the DOS break and error "
          "vectors as well (the review walk, `unmerged_indexed`'s columns)." % (
              r["snapshot"], r["port_uncut"], r["port"], r.get("review", r["port"])),
          "- Game/library relocations pointing into shim or drop objects (they get SHIM_DEAD): %d; "
          "snapshot pointers from kept objects into them: %s." % (
              len(lay["dead_relocs"]), ", ".join("%s %d" % kv for kv in sorted(lay["dead_pointers"].items())) or "none"),
          "- Snapshot pointers to an object's end where the next object lives elsewhere, or to "
          "the RAM end (`end_pointers`): %s." % (
              ", ".join("%s %s -> $%06X" % (_h(e["pointer"]), "/".join(e["tag"]), e["map_to"])
                        for e in lay["end_pointers"] if e["map_to"] is not None) or "none"),
          "- Bases an index may run on from into memory placed at another distance "
          "(`unmerged_indexed`, ruling R10): for each indexed access, `add.l #imm` base and `lea` "
          "base, the first object with another home past it in its region, however far (its "
          "reach), with no merge evidence and no ROM_TABLES declaration; the columns by the review "
          "walk (`review_reach`: the port's, without the DOS break and error vectors). **Every "
          "entry must be reviewed before the whole-game lock-step plan** (`UNMERGED_NOTES`: the "
          "highest offset reached and the instructions that bound it, `min` the lowest where an "
          "index goes below its base, or a ROM_TABLES entry; `UNMERGED_PENDING`: what the review "
          "has not closed; `INDEX_SITES`: the radius and angle tables' %d reads one by one, with "
          "`INDEX_OWN`, `INDEX_REQUEST` and `INDEX_NEVER` the object types' fields they rest on). "
          "%d entries, %d reviewed, %d pending, %d not reviewed." % (
              sum(len(v) for v in INDEX_SITES.values()),
              len(lay["unmerged_indexed"]), sum(1 for u in lay["unmerged_indexed"] if u["note"]),
              sum(1 for u in lay["unmerged_indexed"] if not u["note"] and u.get("pending")),
              sum(1 for u in lay["unmerged_indexed"]
                  if not u["note"] and not u.get("pending"))),
          ""]
    if lay["unmerged_indexed"]:
        L += ["| Code | Base object | Next object | Reach | Homes | Forms | Stride | After resume | "
              "Start-up | Review |", "|---|---|---|---|---|---|---|---|---|---|"]

        def rw(u, k):
            return " ".join("%s%d" % (c, len(u["%s_%s" % (k, n)]))
                            for c, n in (("r", "reads"), ("w", "writes"), ("b", "bases"))
                            if u["%s_%s" % (k, n)]) or "-"

        for u in lay["unmerged_indexed"]:
            L.append("| %s | %s | %s | %d | %s | %s | %s | %s | %s | %s |" % (
                _h(u["at"]), _h(u["base"]), _h(u["next"]), u["reach"], " / ".join(u["homes"]),
                ", ".join(u["forms"]), u["stride"] or "?", rw(u, "after_resume"),
                rw(u, "startup"), u["note"] or (("pending: " + u["pending"]) if u.get("pending")
                                                else "not reviewed")))
        L.append("")
    L += ["## Static scan coverage", "",
          "Stores (memory destinations) in the game and XC library code, by how the scan resolves "
          "them:", "", "| Destination | Instructions |", "|---|---|"]
    for k, v in sorted(lay["scan"].items(), key=lambda kv: -kv[1]):
        L.append("| %s | %d |" % (k, v))
    L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig", default="build/orig")
    ap.add_argument("--census", default="data/census.json")
    ap.add_argument("--preinit", default="build/preinit")
    ap.add_argument("--scenarios", nargs="*", default=[],
                    help="the census's per-scenario files (build/census/scen_*.json)")
    ap.add_argument("--out", default="build/link/layout.json")
    ap.add_argument("--md")
    a = ap.parse_args(argv)
    lay = build(a.orig, a.census, a.preinit, [p for p in a.scenarios if os.path.exists(p)])
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(lay, f, indent=1)
    if a.md:
        with open(a.md, "w") as f:
            f.write(render_md(lay))
    t = lay["totals"]
    print("layout: ram_used %d (window %d), rom_end $%X of $%X; RAM %d, ROM %d, shim %d, drop %d, "
          "stack %d B; %d objects; %d dropped writers; %d coverage violations" % (
              lay["ram_used"], RAM_LIMIT, lay["rom_end"], ROM_END, t["ram"], t["rom"], t["shim"],
              t["drop"], t["stack"], len(lay["objects"]),
              sum(len(e["writers"]) for e in lay["dropped_writers"].values()),
              len(lay["coverage_violations"])))
    print("layout: ram_used by class: %s" % ", ".join("%s %d" % kv for kv in lay["breakdown"].items()))
    return 1 if lay["coverage_violations"] else 0


if __name__ == "__main__":
    sys.exit(main())
