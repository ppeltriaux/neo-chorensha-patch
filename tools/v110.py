"""Every v1.10 address in one place (base-0 offsets in SZ2.X's image unless noted).

Evidence for each: docs/notes/v110-recon.md ("The globals", "The object pool's peak", "The 256-slot
pool with a debris limit"). The Lua side names the same ones: tests/x68k/lib.lua's lib.G (= G) and
lib.BASE, tests/x68k/pool_patch.lua's PP.K (= POOL_PATCH); tests/tools/test_v110.py keeps them equal.
"""

BASE = 0x065AE0      # where Human68k loads SZ2.X in MAME x68000 (absolute; lib.find_program's
                     # first match, $0151B6, is a disk buffer holding the file's first sector)
ENTRY = 0x398FC
TEXT, DATA, BSS = 246020, 57008, 298070

# The globals (words unless noted), the spec's table
G = {
    "game_over":     0x4A0C4,  # set 1 when out of lives ($6152); cleared at play-loop entry ($38B0)
    "kakushi_stage": 0x4A0E0,  # kakushi STAGE (low nibble) and loop (>> 4); the CONTINUE block's stage
    "game":          0x4A0EA,  # the current game's 14-byte block (the stage at +4)
    "stage":         0x4A0EE,  # low nibble the stage (1-7), bit 4 the second loop
    "muteki":        0x4A104,  # non-zero skips the player hit test
    "boss_only":     0x4A10A,  # kakushi BOSS_ONLY
    "debug":         0x4A110,  # kakushi DEBUG_MODE
    "player_x":      0x4CC9E,
    "player_y":      0x4CCA0,
    "free_stack":    0x4CD1E,  # the free-slot pointer stack (383 longs)
    "list_head":     0x4D33C,  # long: the active object list's head
    "pool":          0x4D39E,  # the object pool, 383 slots x $80
    "list_tail":     0x5931E,  # long: the active object list's tail
    "free_count":    0x59322,  # free slots
    "death_timer":   0x59398,  # 0 alive; 1 on the hit, counts up; respawn at $50, game over at $68
    "invuln":        0x5939A,  # $100 frames at (re)spawn
    "lives":         0x5939C,  # spare ships, 2 at start
    "replay":        0x61FFC,  # the input recorder's buffer (REPLAY)
    "str_start":     0x3C793,  # the title menu's "START" (data), read when the menu is drawn
}

# Objects in the pool: +$1E the next object (long), +$24 the per-frame handler (long)
SLOT = 0x80
POOL_SLOTS = 383
OBJ_NEXT, OBJ_HANDLER = 0x1E, 0x24
POOL = (0x4D39E, 0x5931E)
FREE_STACK = (0x4CD1E, 0x4D31E)
FREE_COUNT = 0x59322
XSP_BSS = (0x5939E, 0x61E80)
REPLAY = (0x61FFC, 0x82000)  # stick RLE up from $61FFC ($F26), buttons down from $81FFB ($1048)

# The fire routine and the player's shots (Task 9, docs/notes/v110-gate.md "The player's shots"; the
# chain from strig in tests/tools/test_v110.py test_fire_routine). The routine runs once a play frame
# (the play loop's jsr at $3D16): it reads the buttons through the input recorder ($1048), puts each
# new shot in an entry of a fixed 30-entry array in the game's bss (not the pool: it never calls the
# allocator), moves and draws the shots, and on B's edge sets off a bomb and runs it: the bomb's pool
# objects (FIRE_SPAWNS) are the only ones it spawns.
FIRE = {
    "routine":     0x6470,   # link a6: the fire routine
    "routine_end": 0x6BA6,   # the next function
    "buttons":     0x9049A,  # this frame's buttons, the routine's first read ($6478; $9049C last frame's)
    "exit_store":  0x6768,   # move.w d3,$9048C: its last store, every path runs through it
    "shots":       0x4BD1E,  # the shot array: SHOT_SLOTS entries x $80 (+0/+2 x/y, y 0 = free)
    "shots_last":  0x4CB9E,  # its last entry, where the update loop ($671C) starts
    "shots_free":  0x9048C,  # the entries free (their numbers in the list at $904A0)
    "obj_free":    0x410E,   # FREE, the pool's free routine (where a fired object leaves the pool)
    # (v1.10 Plan 5 Task 1, docs/notes/v110-cabinet.md "Recon": the fire read and the burst) The
    # routine's buttons come from the recorder's record half ($1048, its one caller $648A), which
    # reads them through the menus' trigger helper $45AE (`jsr $45AE.l` at $1054); $45AE pushes
    # d4, d3 and its argument and calls XC's strig ($39E58), whose trap #15 is _JOYGET. At the
    # trap the return address on top of the game's stack is $45AE's ($45BE: every trigger read's),
    # and read_depth bytes above it the recorder's, read_ret: the play loop's fire read alone.
    "read_ret":    0x105A,
    "read_depth":  16,
    # The burst: a press edge of A (bit 0 of buttons, last frame's clear) queues one (queue +1);
    # with one queued and none running the counter goes 0 (the queue cleared), and every step +1
    # until it passes $B ($66F6): burst_steps steps (counter 0-11), then -1 (idle). Shots spawn on
    # the steps whose counter ANDed with the power level's mask ($90480) is 0. (With $4A0BA set,
    # a phase of the stage handler's $DCB2, the other weapon's branch $6782 runs 3-step bursts.)
    "burst":       0x90496,  # the burst's step counter (-1 idle)
    "queue":       0x90498,  # the presses queued
    "burst_steps": 12,
}
SHOT_SLOTS = 30
# The pool objects the fire routine spawns, all in its bomb branch: handler -> (the data long the
# spawner loads it from, the type word it stores at +$22, the spawner, the routine's calls to it)
FIRE_SPAWNS = {
    0xF882: (0x46D00, 0x8A, 0xF82E, (0x69DE,)),            # the bomb, at B's edge
    0x10BD2: (0x476A0, 0x124, 0x10B7C, (0x69BC, 0x6B72)),  # blast effects ($E770 at the edge, $E71E
                                                           # while it runs, both through $10B7C)
    0xFF7E: (0x47460, 0x100, 0xFF3A, (0x6B5E,)),           # while the bomb runs
    0x107DE: (0x47550, 0x10F, 0x10314, (0x6AC2,)),         # while the bomb runs
}

ALLOC = 0x40B6         # pops the free stack (LIFO from the top slot); NULL when empty
FREE = 0x410E
DEBRIS_HANDLER = 0x109D0  # explosion debris (effect type $121), spawned by POOL_PATCH["debris"]

# The pool patch (spec "Memory", recon "The 256-slot pool with a debris limit"): CAP slots, and the
# debris spawner refusing while fewer than DEBRIS_MIN slots are free
POOL_CAP = 256
DEBRIS_MIN = 80
POOL_PATCH = {
    "cap_cmp":       0x407C,   # the immediate of cmp.w #$180,d0 at $407A: CAP + 1
    "cap_move":      0x4082,   # the immediate of move.w #$17F at $4080: CAP
    "pool_lea":      0x405E,   # lea's operand at $405C (the first slot + $28): moved up for CAP_TOP
    "debris":        0x10972,  # the debris spawner's first 6 bytes ($2F0B266F0008) -> jmp stub
    "rand":          0x345C8,  # the random number routine the spawner calls once per piece
    "alloc":         0x40B6,   # ALLOC: its read of the free count tells a failed allocation
    "debris_caller": 0x1097E,  # the spawner's return address from ALLOC
    "stub":          0x592A0,  # the stub, in the pool's last slot (a cap builds the bottom slots)
    "stub_top":      0x4D3A0,  # the stub under CAP_TOP, in the first slot (the top slots built)
}
# The reads past the capped pool (v1.10 Plan 2 Task 6, docs/notes/v110-boot.md "The reads past the
# capped pool"; tests/x68k/pool_reads.lua's PR): the census's 10 reads in slots 278-382 are one
# spawner's out-of-range index into the angle table (a raw random word, unmasked): the read values
# go to the child's +$4/+$6, which the child's handler rewrites before their only reader. Harmless:
# no patch; on the Neo Geo the read stays in P-ROM (the table's address +-128 KB).
POOL_CUT_READER = {
    "spawner":      0xF68A,   # the spawner (to spawner_end): reads table + 4 x (+$54), at $F710/$F71C
    "spawner_end":  0xF730,
    "handler_long": 0x46CF0,  # the data long it loads into the child's +$24 (read at $F6A4)
    "child":        0xF730,   # the child's handler (to child_end): masks the index, rewrites +$4/+$6
    "child_end":    0xF82E,
    "table":        0x3DBBC,  # the angle table: 256 entries of 4 bytes
    "read_a":       0xF710,   # move.w (a1,d0.l),d2: the table's word 1 at 4 x the unmasked index
    "read_b":       0xF71C,   # move.w 2(a1,d0.l),d0: its word 2
    "step":         0x50,     # the callers ($FECC, $106E4) add $50 to the template's index per call
    "calls":        4,        # and call the spawner 4 times
}

# XSP's text, the XC library, miniz (Task 5: tools/inventory.py locates each by rule and its test
# keeps them equal; evidence in docs/notes/v110-inventory.md)
XSP_TEXT = (0x2C802, 0x2F060)  # XSP's code and work variables (every relocation into XSP_BSS)
XC_LIB = (0x38CAA, 0x3C104)    # the XC library, the startup (ENTRY) included, to the end of text
MINIZ = (0x34E60, 0x38CAA)     # miniz (the assets.tgz unpack), between the runtime's helpers and XC_LIB
# XSP's entry points: every place code outside XSP_TEXT lands inside it. (name, convention, what it
# does): the name is XSP 1.99's (XSP199.MAN) where the behaviour matches, None where 1.99 has no such
# function (v1.10's XSP is a newer build). "asm": arguments in registers (1.99's assembly entries);
# "c": arguments pushed as longs (C); "none": no arguments, all registers kept.
XSP_ENTRIES = {
    0x2C9FE: ("xsp_set", "asm", "d0-d3 = x, y, pt, info; 0 when x or y >= $4400 (off screen), else "
              "8 bytes appended to the sprite buffer"),
    0x2CA2C: ("xsp_set_st", "asm", "a0 = {x, y, pt, info}; as xsp_set"),
    0x2CA5A: ("xobj_set_st", "asm", "a0 = {x, y, pt, info}: loads d0-d3, runs into xobj_set"),
    0x2CA5E: ("xobj_set", "asm", "d0-d3 = x, y, pt, info: a composite sprite from xsp_objdat_set's table"),
    0x2CBB8: ("xsp_vsync", "c", "(n): waits until n vertical blanks have passed since the last call and "
              "returns how many; -1 when XSP is off"),
    0x2CBDA: (None, "c", "(n): waits while more than n frames given to xsp_out are not yet shown; 1 if "
              "it waited, -1 when XSP is off"),
    0x2CBF8: ("xsp_objdat_set", "c", "(ref): the composite sprite table xobj_set reads (1.99 takes "
              "frm and ref: here one pointer)"),
    0x2CC02: ("xsp_pcgdat_set", "c", "(pcg_dat, pcg_alt, alt_size): waits 3 blanks, clears the PCG "
              "allocation table, marks the patterns set"),
    0x2CCCE: ("xsp_mode2", "c", "(mode): the sprite algorithm, 0 or above 3 -> 3 (1.99: 1-4, 3 the "
              "default); CONFIGURE's XSP MODE"),
    0x2CCE8: ("xsp_vertical", "c", "(flag): CONFIGURE's XSP rotation option"),
    0x2CCF2: ("xsp_on", "none", "_B_SUPER; saves MFP AER/IERA/IERB/IMRA/IMRB, the V-DISP ($118) and "
              "raster ($138) vectors and CRTC R09; installs $2E0CA and $2E2A2"),
    0x2CDB4: ("xsp_off", "none", "restores what xsp_on saved"),
    0x2CE6C: (None, "c", "(proc): a routine the V-DISP interrupt calls each blank ($2E202); the game "
              "passes $5A3A"),
    0x2CE76: (None, "none", "resets that routine to an rts ($2E380); called at exit"),
    0x2CE98: (None, "c", "(flag): non-zero makes xsp_out run the band adjuster $2ED3A; start-up passes 1"),
    0x2CEC0: (None, "c", "(h): clamped to 24-32, the band height the adjuster keeps ($2ED6C-$2EFB4); "
              "start-up passes 24"),
    0x2CF24: (None, "c", "(n): 0 -> 1; the V-DISP interrupt moves to the next frame xsp_out queued "
              "only every n blanks ($2E100-$2E108); main passes kakushi VWAIT ($4A102)"),
    0x2CF3A: (None, "c", "(param): xsp_out storing a pointer with the queued frame"),
    0x2CF40: ("xsp_out", "none", "shows the sprites set since the last call (queues the frame); -1 "
              "unless XSP is on and the patterns set"),
}
# The port's names for the entries XSP 1.99 has none for (None above): the shim's Shim_<name>, the
# linker's XSPJT_<name> and XSPI_<name>_<arg>
XSP_PORT_NAMES = {0x2CBDA: "xsp_queue_wait", 0x2CE6C: "xsp_vproc_set", 0x2CE76: "xsp_vproc_off",
                  0x2CE98: "xsp_adjust", 0x2CEC0: "xsp_band_h", 0x2CF24: "xsp_vwait",
                  0x2CF3A: "xsp_out2"}

# The game step and its pacing (v1.10 Plan 2): the step counter (cleared at "clear", +1 a step by
# the addq at "addq"); the routine XSP's V-DISP interrupt calls each blank (the start-up's
# xsp_vproc_set argument: it writes game RAM every blank); the play loop's pacing block [lo, hi),
# which reads the blank counter
STEP = {"counter": 0x4A0CA, "clear": 0x38DA, "addq": 0x3DFE}
BLANK_PROC = 0x5A3A
PACING = (0x3C90, 0x3D0A)
# The state the blanks drive (the lock-step's timing state): the blank counter, the pacing block's
# own words, the flash, the palette requests
TIMING = {"blank_count": 0x4A0CC, "blank_last": 0x8421E, "ahead": 0x84220, "flash": 0x4A0BE,
          "pal_req_gr": 0x4A11A, "pal_req_sp": 0x4B51C}
# The random number routine (POOL_PATCH["rand"]), its index and its table [lo, hi)
RNG = {"routine": 0x345C8, "index": 0x345E0, "table": (0x345E2, 0x34DE2)}

# The start-up snapshot (Task 6, tools/preinit.py): main ($3E60) runs the start-up, then calls the
# title menu through a4 (`lea $2DAC,a4` at $3F32; `jsr (a4)` at $3F3E, the first time once the
# start-up is done; the loop comes back to $3F3E for each later visit of the title). Checked against
# MAME x68000: tests/x68k/preinit_dump.lua catches the menu's first data read (`tst.w $82018` at
# $2DB2) at frame 5,238 with a4 = BASE + TITLE, a3 = BASE + $38E18 (memmove), d4/d5 = BASE + $4A0EA /
# $4A0CE, as main loads them just before.
RESUME = 0x3F3E
TITLE = 0x2DAC
TITLE_PROBE = (0x82018, 0x2DB8)  # the menu's first data read, and MAME's pc when it reads it
PLAY_LOOP = 0x38A2               # the play loop's entry (clears game_over at $38B0)

# The image's sections, base-0 (Task 7)
TEXT_END = TEXT                    # $3C104
DATA_END = TEXT + DATA             # $49FB4
BSS_END = TEXT + DATA + BSS        # $92C0A
XC_BSS = (0x921C4, 0x92C0A)        # the XC library's bss: every relocation into it is from XC_LIB
MISC_BSS = (0x61E80, 0x61FFC)      # between XSP's bss and the recorder's buffer: the game's assembly
                                   # modules' ($61E80, $61F84) and the XC library's ($61F00) variables
# The XC startup's variables ($398FC): the C stack's bottom and top, the malloc arena's head and the
# break (the arena's end, moved by _SETBLOCK)
XC_STACK_VARS = (0x925FE, 0x92602)
XC_HEAP_HEAD = 0x92612
XC_HEAP_END = 0x9260E

# The per-byte census's regions (tests/x68k/ramcensus.lua's REGIONS, kept equal by
# tests/tools/test_census_report.py): the image cut where the relocations say whose memory it is.
# (name, kind, start, end); above BSS_END the run adds post_bss, the C stack, the arena's head and
# one region per malloc block.
CENSUS_REGIONS = [
    ("text", "text", 0x0, TEXT_END),
    ("data", "data", TEXT_END, DATA_END),
    ("game_bss", "bss", DATA_END, FREE_STACK[0]),     # score table, settings, globals, player shots
    ("free_stack", "bss", FREE_STACK[0], FREE_STACK[1]),
    ("game_bss_2", "bss", FREE_STACK[1], POOL[0]),    # the object list's head
    ("pool", "bss", POOL[0], POOL[1]),
    ("game_bss_3", "bss", POOL[1], XSP_BSS[0]),       # list tail, free count, death timer, lives
    ("xsp_bss", "bss", XSP_BSS[0], XSP_BSS[1]),
    ("misc_bss", "bss", MISC_BSS[0], MISC_BSS[1]),
    ("replay", "bss", REPLAY[0], REPLAY[1]),
    ("game_bss_4", "bss", REPLAY[1], XC_BSS[0]),      # the recorder's flags, the menus' work, ...
    ("xclib_bss", "bss", XC_BSS[0], XC_BSS[1]),
]

# The input recorder (recon "The globals"): every frame's input goes through it, in play and in
# the demo. Its code, and its state outside the buffer: $81FFC/$81FFE the stick value and its run
# (in REPLAY's last 4 bytes), $82000 the first-frame flag, $82002 the button frame count; the
# pointers in data $3C21E (buttons), $3C222 (buttons' limit), $3C226 (stick end), $3C22A (stick).
RECORDER_CODE = [(0xF06, 0xF26, "init_stick"), (0xF26, 0x1036, "stick"),
                 (0x1036, 0x1048, "init_buttons"), (0x1048, 0x1106, "buttons")]
RECORDER_VARS = (0x82000, 0x82004)
RECORDER_PTRS = (0x3C21E, 0x3C22E)
# Each routine takes a flag: 0 records (reads the pad, stores the buffer, returns the input), else
# plays back (the attract demo: reads the buffer through the pointers, moves them): the playback
# halves. DEMO.REP (18-byte header, stick, 4 bytes, buttons) is loaded by the start-up into the
# buffer's two ends: stick from REPLAY[0] to the stick end pointer $3C226, buttons from $3C21E to
# REPLAY[1] - 4.
RECORDER_PLAYBACK = [(0xFE6, 0x1036), (0x10C4, 0x1106)]
DEMO_STICK_END_PTR = 0x3C226      # the last stick byte (inclusive)
DEMO_BUTTONS_PTR = 0x3C21E        # the lowest button byte
# The attract demo's moving state (v1.10 Plan 2, the design's 14 bytes; (start, size)): what the
# playback halves and the init halves ($F06, $1036: at each demo or game start) write. The stick
# pointer $3C22A and the buttons pointer $3C222 (each compared with the other: the two ends of
# the buffer), the stick value and run $81FFC/$81FFE (REPLAY's last 4 bytes), the button frame
# count $82002. In RAM on the Neo Geo; the rest of the recorder's state is the record halves'
# only: $3C21E and $3C226 (DEMO.REP's bounds, read by the DEMO.REP save $DBA: ROM), $82000 (the
# first-frame flag: dropped, its init store patched out).
DEMO_STATE = [(0x3C222, 4), (0x3C22A, 4), (0x81FFC, 4), (0x82002, 2)]
# The save path: the floppy writes the port does not make (spec: no saves; the high-score table
# kept in RAM until power-off). Each opens its file with fopen "wb" ($4712), writes with fwrite
# ($38CAA) and closes ($392E2): XC stdio's malloc'd buffer, the arena and its head. The linker makes
# every call to them a no-op (the shim's save does nothing).
SAVE_PATH = {
    0x1106: "save the ranking's table to ETC_DAT/SCORE.DAT (after a name entry, the score reset)",
    0x0DBA: "save the recorder's buffer to ETC_DAT/DEMO.REP (kakushi SAVE DEMO.REP)",
}
# XC's FILE table (40 entries of $1A: the start-up clears it, $39A92) and the layout's RAM object
# of its entries 5-39 (the files fopen hands out; 0-4 the standard streams); the score save's
# stdio (fopen, fwrite, fclose: $1106) is what writes them after the resume (v1.10 Plan 3 Task 3)
FILE_TABLE = (0x921D0, 40, 0x1A)
FILE_ENTRIES = (0x921D0 + 5 * 0x1A, 35 * 0x1A)
SAVE_STDIO = {0x4712: "fopen (its failure: printf and exit)", 0x38CAA: "fwrite",
              0x392E2: "fclose"}
SCORE_TABLE = (0x49FB4, 0x4A0A4)   # the ranking: 10 x $18 (score, stage, name at +8)
# SCORE.DAT's default table in data (the $F0 bytes the score reset restores), and the routine that
# copies it over SCORE_TABLE (pea $F0.w; pea SCORE_DEFAULT; pea SCORE_TABLE; jsr memmove)
SCORE_DEFAULT = 0x3C2C0
SCORE_COPY = 0x1140

# The menus (tests/x68k/autoplay.lua's AP.CONFIG and AP.KAKUSHI, kept equal by
# tests/tools/test_census_report.py). CONFIGURE ($238C): the variable each item sets, in menu order
# (the score reset clears the CONTINUE block's first long and saves the reset table). Kakushi
# ($29B8): opened from CONFIGURE with SELECT and the stick right held (with the SELECT option on, the
# default, SELECT is Up+Down on a pad: Up+Down+Right resolves to direction 6, $39E16).
CONFIG_ITEMS = {"level": 0x4A0F8, "screen": 0x4A0FA, "xsp_mode": 0x4A100, "xsp_vertical": 0x4A112,
                "stk_vertical": 0x4A114, "swap": 0x4A10C, "start_select": 0x4A10E,
                "mute_se": 0x4A116, "mute_bgm": 0x4A118, "se_test": 0x4A0FC, "music_test": 0x4A0FE,
                "init_score": 0x4A0DC}
KAKUSHI_ITEMS = {"vwait": 0x4A102, "muteki": 0x4A104, "stage": 0x4A0E0, "td_speed": 0x4A106,
                 "jk_speed": 0x4A108, "boss_only": 0x4A10A, "debug": 0x4A110}

# What autoplay.lua watches (AP.K): variables, strings and the code that writes or reads them
# (pc ranges [lo, hi]: the instruction's address to 2 past its end: MAME's pc at the access depends on its
# prefetch, e.g. $3F68 for the 10-byte move at $3F60, $38B8 for the 6-byte clr at $38B0)
AUTOPLAY = {
    "menu_flag": TITLE_PROBE[0],           # -1 once START or CONTINUE was chosen (the cursor starts
                                           # on CONTINUE then); the title menu's first read
    "title_pc_lo": 0x2DB2, "title_pc_hi": TITLE_PROBE[1] + 2,
    "poll_pc_lo": 0x45E8, "poll_pc_hi": 0x4654,   # the menus' input helpers reading the SELECT option
    "play_pc_lo": 0x38B0, "play_pc_hi": 0x38B8,   # the play loop's entry clearing game_over
    "demo": 0x4A0A4,                       # 1 while the attract demo plays (main $4028)
    "demo_pc_lo": 0x4028, "demo_pc_hi": 0x4032,
    "game_level": 0x4A0F0,                 # the game's level: copied at START ($3F60), CONTINUE ($3FBA)
    "start_pc_lo": 0x3F60, "start_pc_hi": 0x3F6C,
    "continue_pc_lo": 0x3FBA, "continue_pc_hi": 0x3FC6,
    "bomb": 0x59390,                       # set 1 when a bomb goes off ($6960, the B edge)
    "bomb_pc_lo": 0x6960, "bomb_pc_hi": 0x696A,
    "phase": 0x59328,                      # stage phase: $300 at the ending ($DE28, loop 2 stage 7)
    "ending_pc_lo": 0xDE28, "ending_pc_hi": 0xDE32, "ending_phase": 0x300,
    "score_table": SCORE_TABLE[0], "score_table_end": SCORE_TABLE[1],
    "name_pc_lo": 0x199A, "name_pc_hi": 0x19A6,   # name entry: a letter stored in the table
    "str_grid": 0x3C3B0,                   # the name entry's letters (drawn at $156C)
    "str_configure": 0x3C4F0, "str_kakushi": 0x3C684, "str_credits": 0x3C5A0,
    "config_lo": 0x238C, "config_hi": 0x294A,     # CONFIGURE's code
    "kakushi_lo": 0x29B8, "kakushi_hi": 0x2DAC,   # kakushi's code
}

# Sound (v1.10 Plan 4 Task 1; evidence: docs/notes/v110-sound.md "Recon", pinned by
# tests/tools/test_sound_recon.py and make sound-probe's build/snd/probe.json). Effects go through
# IOCS (_ADPCMOUT, _ADPCMSNS), music through MCDRV (trap #4); PCM8A is probed and never found.
# se_play(cue) plays a cue of the cue table (+0 STAT.w, +2 length.l, +6 sample.l, +$A priority.w),
# asking _ADPCMSNS first when the cue's priority is below se_priority's; se_queue(cue) keeps a
# step's highest cue in se_queued, se_flush plays it once a step; se_clear clears both words.
# bgm_play(n) plays the tune table's entry n (+0 data.l, +4 size.l) through the play wrapper
# (MCDRV fn $05, $05, $01, $02), nothing when its size is 0 or MCDRV is absent (mcdrv_id < 0);
# bgm_stop is fn $05, bgm_fade(speed) fn $14 with one of fade_speeds.
SOUND = {"cue_table": 0x8301A, "cue_size": 16, "cue_count": 256, "tune_table": 0x8401E,
         "tune_size": 8, "tune_count": 64, "se_play": 0x3500, "se_queue": 0x34AE,
         "se_flush": 0x3576, "se_clear": 0x34F2, "se_priority": 0x8401C, "se_queued": 0x8401A,
         "sns_test": 0x3570, "adpcmout": 0x398A8, "adpcmsns": 0x398AE, "bgm_play": 0x3590,
         "bgm_stop": 0x3882, "bgm_fade": 0x3872, "play_trap": 0x2F9F6, "mcdrv_id": 0x3CE7C,
         "fade_speeds": (0x0C, 0x10, 0x18, 0x20)}
# MCDRV's six trap #4 sites (site -> function; tools/inventory.py's "traps") and the game's
# wrappers around them (the play wrapper's fn $05, $01, $02; the stop's $05; the fade's $14; the
# PCM bank's $03), with the detect (reads vector $90, checks "-MCDRV0-", returns the version)
MCDRV_SITES = {0x2F9EE: 0x05, 0x2F9F2: 0x01, 0x2F9F6: 0x02, 0x2FA04: 0x05, 0x2FA16: 0x14,
               0x2FA50: 0x03}
MCDRV_WRAPPERS = {"detect": 0x2F9A6, "play": 0x2F9E0, "stop": 0x2F9FE, "fade": 0x2FA0C,
                  "pcm": 0x2FA42}
# The tune loader (start-up, called once at startup_call): the detect at detect_call, then
# SZ2_BGM.CNF line by line; a line naming the ADPCM file (a remark in the shipped file) is the only way
# to pcm_call, MCDRV fn $03
TUNE_LOADER = {"loader": 0x35EC, "startup_call": 0x5284, "detect_call": 0x360A, "pcm_call": 0x3832}
# PCM8A: on (start-up) and off (exit) call the probe; the probe enters supervisor mode (its
# _B_SUPER at super), compares the trap #2 handler's name, and only on a match calls _ADPCMMOD
# ($67, d1 = 'PCMA'); the four trap #2 sites (function $1FB) are on's and off's
PCM8A = {"on": 0x2FEBE, "off": 0x2FEE2, "probe": 0x2FF06, "super": 0x2FF0E, "adpcmmod": 0x2FF3E,
         "sites": (0x2FECE, 0x2FEDA, 0x2FEF2, 0x2FEFE), "name": 0x2FF54}
# The probe's name is its data: "PCM8A", then 3 bytes on "PCM8/048".
# The blank wait: n + 1 vertical blanks, polling MFP GPIP's V-DISP bit (no trap); the menus', the
# name entry's and the play loop's (stage start, game over, pause) waits
BLANK_WAIT = 0x2FF62
# The data accesses tests/x68k/snd_probe.lua catches the calls by (MAME's taps never see an opcode
# fetch): se_play's read of se_priority (its entry) and its store of the cue's priority (just before
# _ADPCMOUT); bgm_play's, bgm_stop's and bgm_fade's tests of mcdrv_id; the loader's store of the
# detect's result; the blank wait's two GPIP polls (the first loop: in blank; the second: in the
# display; blank_end the dbra)
SOUND_SITES = {"se_prio_read": 0x3530, "se_prio_store": 0x3548, "bgm_play_id": 0x359A,
               "bgm_stop_id": 0x3882, "bgm_fade_id": 0x3872, "loader_id": 0x3610,
               "blank_loop1": 0x2FF66, "blank_loop2": 0x2FF70, "blank_end": 0x2FF7A}
# The tunes the game loads (SZ2_BGM.CNF and the snapshot's tune table): (the lowest BGM number
# that names the file, its stem in BGM_DAT/original); SZ2_GO has no number
TUNES = [(0x03, "SZ2_TMP"), (0x04, "SZ2_NM"), (0x11, "SZ2_S1"), (0x12, "SZ2_S2"),
         (0x13, "SZ2_S3"), (0x14, "SZ2_S4"), (0x15, "SZ2_S6"), (0x16, "SZ2_S5"),
         (0x17, "SZ2_S0"), (0x18, "SZ2_END"), (0x20, "SZ2_B3"), (0x21, "SZ2_B1"),
         (0x26, "SZ2_B2")]
# The effects: one per (file in PCM_DAT, STAT), the lowest cue that plays it (SZ2_PCM.CNF and the
# snapshot's cue table: 62 cues, 33 files, 35 effects); STAT $403 = 15,625 Hz, $303 = 10,416.7 Hz
EFFECTS = [(0x01, "bom1.pcm", 0x403), (0x02, "bom2.pcm", 0x403), (0x03, "bom3.pcm", 0x403),
           (0x04, "bom4.pcm", 0x403), (0x0A, "e_flash.pcm", 0x403), (0x0B, "bom5.pcm", 0x403),
           (0x11, "e_fire1.pcm", 0x403), (0x12, "e_fire2.pcm", 0x403),
           (0x18, "e_fire3.pcm", 0x403), (0x19, "e_fire4.pcm", 0x403),
           (0x1A, "e_fire5.pcm", 0x403), (0x20, "p_fire1.pcm", 0x403),
           (0x21, "p_fire2.pcm", 0x403), (0x22, "p_bom.pcm", 0x403), (0x28, "p_miss1.pcm", 0x403),
           (0x29, "p_damage.pcm", 0x403), (0x2A, "p_miss2.pcm", 0x403),
           (0x30, "it_1up_a.pcm", 0x403), (0x31, "it_1up_g.pcm", 0x403),
           (0x32, "it_pow.pcm", 0x403), (0x33, "it_bomb.pcm", 0x403), (0x34, "it_sh.pcm", 0x403),
           (0x35, "it_pt.pcm", 0x403), (0x36, "it_all.pcm", 0x403), (0x40, "cur_ent.pcm", 0x403),
           (0x41, "cur_move.pcm", 0x403), (0x42, "e_damage.pcm", 0x403),
           (0x43, "e_sh.pcm", 0x403), (0x45, "e_charge.pcm", 0x403),
           (0x60, "e_trans1.pcm", 0x403), (0x61, "e_fire6.pcm", 0x403),
           (0x91, "e_trans1.pcm", 0x303), (0x92, "e_trans2.pcm", 0x403),
           (0x94, "e_fire1.pcm", 0x303), (0xEF, "bom6.pcm", 0x403)]
# The original's frame in MAME x68000 at its start-up screen mode (SCREEN 0, CRTC mode 8), in
# seconds: make sound-probe's measure in stage 1 play (build/snd/probe.json "frame_s")
ORIG_FRAME_S = 0.0135238115


# ---- The cabinet (v1.10 Plan 5 Task 1; evidence: docs/notes/v110-cabinet.md "Recon", pinned by
# tests/tools/test_cabinet_recon.py and make cabinet-probe's build/cabinet/probe.json) ----
# The title menu ($2DAC up to $30AA), called by main at RESUME; it returns the item chosen. Its loop
# from "loop" (d5 the cursor 0-4, d3 / a6 the stick now and last, d4 / d6 the triggers now and
# last, d7 the idle count: 0 redraws). The redraw: the text clear (redraw_clear: a RELISTS site),
# the menu's ONE string (pushed at menu_push, printed by "print" at menu_xy), the cursor ("char":
# cursor_char at cursor_x, row 20 + 2 x d5). A pass: the blank wait, then the four reads at
# pass_reads (stick, SELECT -- read as Down --, trigger, START -- or'ed into the trigger). The
# cursor wraps over five items (wrap: cmp.w #4,d5; moveq #4,d5). A trigger edge plays cue $40 and
# dispatches through the six words at "dispatch" (items). Idle: d7 + 1 a pass; past idle_limit
# the ranking ("ranking": its clear, ranking_call, ranking_blanks blanks: a trigger or the stick
# back to the menu), then the item 5 (main sets the demo flag at main_demo). CONFIGURE's item is
# the kakushi gate (kakushi_gate: SELECT held and the stick at 6 call kakushi, else CONFIGURE).
# CREDITS, CONFIGURE and kakushi are each a function of its own; the name entry is FIXED_VIEWS' NAME.
CABINET = {
    "title": (0x2DAC, 0x30AA), "loop": 0x2E22, "redraw_clear": 0x2E2C, "menu_push": 0x2E42,
    "menu_string": 0x3C793, "menu_xy": (13, 20), "cursor_x": 12, "cursor_char": 5,
    "pass_reads": (0x2E8A, 0x2E92, 0x2EB0, 0x2EB8),
    "wrap": (0x2F08, 0x2F40), "dispatch": 0x2F72,
    "items": ("start", "continue", "configure", "credits", "exit", "idle"),
    "idle_limit": 0x180, "ranking": (0x2F90, 0x2FFA), "ranking_blanks": 0x100,
    "ranking_call": 0x11CE, "ranking_fn": (0x11CE, 0x132C), "name_entry": (0x132C, 0x22B6),
    "kakushi_gate": (0x3050, 0x307E),       # (the plan's 0x306E: entry 2 runs to CREDITS' $307E)
    "credits": (0x294A, 0x29B8), "configure": (0x238C, 0x294A), "kakushi": (0x29B8, 0x2DAC),
    "main_demo": 0x4028, "demo_trigger": 0x3C74,
    # the routines the menus share: the text clear, one character, a string (x, y, s: "\n" the next
    # row at x), a number in hex (x, y, value, digits); the four input helpers (each takes the port
    # 1): stick(1) through XC's stick and the keyboard's group 7; strig(1) (A 1, B 2) through XC's
    # strig and group $E; START and SELECT only while the SELECT option is on (else 0): START = the
    # pad's Left+Right or ESC (_BITSNS group 0 bit 1), SELECT = the pad's Up+Down or group 2 bit 0
    "text_clear": 0x2F2AA, "char": 0x2F06A, "print": 0x30F8, "number": 0x3142,
    "reads": {"stick": 0x456E, "select": 0x461E, "trigger": 0x45AE, "start": 0x45E8},
    "start_reads": (0x2552, 0x2990, 0x2B26, 0x2EB8, 0x3B86, 0x3BB0, 0x3BC8, 0x3BE0),
    "select_reads": (0x2530, 0x2B06, 0x2E92, 0x3054),
    # CONFIGURE: the labels one string at (8, 6), item k on row 6 + 2k, exit on config_exit_row; the
    # values printed every pass; the dispatch's 13 words (items and exit) at config_dispatch
    "config_exit_row": 30, "config_dispatch": 0x25EE,
    # kakushi: the labels one string at (7, 5), item k on row 5 + 2k, exit on kakushi_exit_row; the
    # cursor's wrap (cmp.w #9,d7; moveq #9,d7); A on items 2-9 through the table at
    # kakushi_trigger_table (d7 - 2): item 8 SAVE DEMO.REP (the save's call), item 9 exit
    "kakushi_exit_row": 23, "kakushi_wrap": (0x2B6E, 0x2BD2), "kakushi_trigger_table": 0x2D6C,
    "kakushi_save_call": 0x2D38, "kakushi_exit": 0x2D96,
}
# CONFIGURE's items in menu order: (name, variable, row, lowest, highest, kept by the port). The
# swap's row has no label: its value (the key line) is printed at the labels' x. SCREEN's place is
# AUTO FIRE's in the port, XSP MODE's FULL VIEW's (link.py CONFIG_OURS). init_score's variable is the
# CONTINUE block's first long (cleared; the
# table copied back and saved).
CONFIG_MENU = [
    ("level", 0x4A0F8, 6, 0, 1, True),
    ("screen", 0x4A0FA, 8, 0, 2, False),
    ("xsp_mode", 0x4A100, 10, 1, 3, False),
    ("xsp_vertical", 0x4A112, 12, 0, 1, False),
    ("stk_vertical", 0x4A114, 14, 0, 1, False),
    ("swap", 0x4A10C, 16, 0, 1, True),
    ("start_select", 0x4A10E, 18, 0, 1, False),
    ("mute_se", 0x4A116, 20, 0, 1, True),
    ("mute_bgm", 0x4A118, 22, 0, 1, True),
    ("se_test", 0x4A0FC, 24, 0, 0xFF, True),
    ("music_test", 0x4A0FE, 26, 0, 0x3F, True),
    ("init_score", 0x4A0DC, 28, 0, 0, True),
]
# kakushi's items: STAGE and ACCHO are one word, $4A0E0 (low nibble the stage, high nibble ACCHO,
# the loop; each handler writes the word & $FF). TD_SPEED, JK_SPEED and BOSS_ONLY are also copied
# to the CONTINUE block ($4A0E6, $4A0E8, $4A0E4) by their handlers. SAVE DEMO.REP has no variable.
KAKUSHI_MENU = [
    ("vwait", 0x4A102, 5, 0, 7, True),
    ("muteki", 0x4A104, 7, 0, 1, True),
    ("stage", 0x4A0E0, 9, 0, 0xFF, True),
    ("accho", 0x4A0E0, 11, 0, 0xFF, True),
    ("td_speed", 0x4A106, 13, 0, 0x3F, True),
    ("jk_speed", 0x4A108, 15, 0, 0x7F, True),
    ("boss_only", 0x4A10A, 17, 0, 1, True),
    ("debug", 0x4A110, 19, 0, 3, True),
    ("save_demo", None, 21, 0, 0, False),
]
# The game's own pause (the play loop, once a step): START's read (test; read_ret its return, with
# read_depth bytes above the _JOYGET / _BITSNS wrapper's return address); pressed: a blank, "pause"
# printed (13, 16), wait while START is held (no blank in that loop), wait (a blank each) for a
# press, wait for its release, a blank, the line cleared; then the step goes on. loop: [lo, hi); the
# START reads' return addresses (reads); its sound calls: none (the music runs on; MCDRV plays from
# its own interrupt on the X68000). START is the pad's Left+Right or ESC, and only while START
# SELECT is on (the default): on a Neo Geo stick, never.
PAUSE = {"test": 0x3B86, "read_ret": 0x3B8C, "read_depth": 8, "loop": (0x3B92, 0x3C06),
         "reads": (0x3B8C, 0x3BB6, 0x3BCE, 0x3BE6), "sound": ()}
# The demo's steps on the Neo Geo (make cabinet-probe, MVS Free Play and AES equal; the demo's step
# counter): the stick pointer past the stick's last byte (stick_out); the buttons pointer at the
# buttons' lowest byte, where it meets the stick pointer (the two runs end to end in P-ROM, the
# replay buffer's gap dropped): played out; the title's menu read again after the demo's own end
# (title_back: the port's playback of the other run's bytes up to there, not the original's)
DEMO_STEPS = {"stick_out": 4875, "played_out": 4887, "met": 4887, "title_back": 10266}
# The HUD's HI (a long after the demo flag): set from rank 1 at start-up ($11A4) and by INIT SCORE
# DATA's copy ($1156), raised in play when the score passes it ($2368); not part of SCORE_TABLE
SCORE_HI = 0x4A0A6
# Every instruction whose relocation points into SCORE_TABLE: at -> (its function, kind, what)
SCORE_REFS = {
    0x1124: (0x1106, "save", "fwrite's source: the SCORE.DAT save (cut on the port, BUILD_CODE $1106)"),
    0x114A: (0x1140, "copy", "memmove's destination: SCORE_COPY (the score reset; the start-up load's "
                             "fallback)"),
    0x118C: (0x1166, "load", "fread's destination: the start-up's load (before the resume point)"),
    0x11A4: (0x1166, "hi", "rank 1's score into the HUD's HI (SCORE_HI), at start-up only"),
    0x121C: (0x11CE, "ranking", "the ranking's last entry (lea): the ranking shown"),
    0x145C: (0x132C, "name_entry", "the rank search"),
    0x1490: (0x132C, "name_entry", "the entries moved down"),
    0x14A0: (0x132C, "name_entry", "the entries moved down"),
    0x160A: (0x132C, "name_entry", "the names drawn"),
    0x1792: (0x132C, "name_entry", "the new entry's name"),
    0x1976: (0x132C, "name_entry", "a letter stored"),
    0x1F3A: (0x132C, "name_entry", "the name drawn"),
}
# The readers outside the name entry, the ranking and the score reset: none runs in play (the save
# is cut; the HI's set-up is the start-up's)
SCORE_READERS = {a: w for a, (f, k, w) in SCORE_REFS.items() if k in ("save", "hi")}

# The hook plan (docs/notes/v110-cabinet.md "The hook plan"): each site the cabinet's groups will
# patch, at -> (size, table, group, kind, what). table: link.py's TITLE_CODE (new bytes),
# TITLE_HOOKS (a 4-byte jsr HOOKJT_<label>.w) or CONFIG_ROWS (a print's row word, linked through
# TITLE_CODE); kind: "code" (whole instructions), "row" (the word of a `pea $yy.w`), "table" (a
# jump table's words). No relocation word lies under any of them; none lies on a FIXED_VIEWS or
# RELISTS site, its return or its call register's load, nor on $2FF62-$2FF7F, $2FFA or $3020
# (tests/tools/test_cabinet_recon.py). The `what` starts with the plan's key.
CABINET_SITES = {
    # group title: the title (Task 2)
    0x2EBE: (4, "TITLE_HOOKS", "title", "code",
             "pass: or.w d0,d4; addq.l #8,a7 (after the four reads) -> Title_Hook, which does both "
             "(START or'ed into the trigger, the two reads' arguments popped) and may set d3-d7"),
    0x2E4C: (4, "TITLE_HOOKS", "title", "code",
             "menu_print: pea $D.w (the menu's x) -> Title_Hook: pushes 13 and replaces the string "
             "pushed at $2E42 (lines 0-3 of the game's string; the coin-op lines; or none)"),
    0x2E56: (4, "TITLE_HOOKS", "title", "code",
             "cursor_redraw: pea $5.w (the redraw's cursor) -> Title_Hook: pushes 5, or 0 (a blank) "
             "with no credit in"),
    0x2F10: (4, "TITLE_HOOKS", "title", "code",
             "cursor_move: pea $5.w (the moved cursor) -> Title_Hook: the same"),
    0x2F08: (4, "TITLE_CODE", "title", "code", "wrap: cmp.w #4,d5 -> #3 (Down from CREDITS to START)"),
    0x2F40: (2, "TITLE_CODE", "title", "code", "wrap_up: moveq #4,d5 -> #3 (Up from START to CREDITS)"),
    # group kakushi: the gate (Task 4)
    0x305E: (2, "TITLE_CODE", "kakushi", "code",
             "gate_select: beq.b $3076 -> nop: SELECT no longer sends to CONFIGURE"),
    0x3068: (4, "TITLE_HOOKS", "kakushi", "code",
             "gate_test: cmp.w #6,d0 -> Title_Hook: Z set when the code was entered (C+D, then A+B "
             "within 4 frames): bne.b $3076 follows (CONFIGURE), else bsr $29B8"),
    # group autofire: CONFIGURE (Task 3)
    0x23E2: (4, "TITLE_HOOKS", "autofire", "code",
             "config_labels: pea $8.w (the labels' x) -> Config_Hook: pushes 8, prints the kept lines "
             "of the game's string on their port rows (SCREEN's as AUTO FIRE, XSP MODE's as FULL "
             "VIEW) and replaces the string pushed at $23D8 by an empty one"),
    0x240E: (4, "TITLE_HOOKS", "autofire", "code",
             "autofire_value: pea $4.w (SCREEN's digits) -> Config_Hook: pushes 4, draws AUTO FIRE's and "
             "FULL VIEW's ON / OFF"),
    0x2422: (2, "TITLE_CODE", "autofire", "code", "autofire_print: jsr (a6) (SCREEN's number) -> nop"),
    0x243C: (2, "TITLE_CODE", "autofire", "code", "xsp_mode_value: jsr (a6) -> nop"),
    0x2456: (2, "TITLE_CODE", "autofire", "code", "xsp_vertical_value: jsr (a3) -> nop"),
    0x2470: (2, "TITLE_CODE", "autofire", "code", "stk_vertical_value: jsr (a3) -> nop"),
    0x24AE: (2, "TITLE_CODE", "autofire", "code", "start_select_value: jsr (a3) -> nop"),
    0x2632: (4, "TITLE_HOOKS", "autofire", "code",
             "autofire_handler: cmp.w #6,d0 (SCREEN's handler) -> Config_Hook: Right, Left or A "
             "toggle AUTO FIRE"),
    0x2636: (4, "TITLE_CODE", "autofire", "code",
             "autofire_rest: bne.b $2656; addq.w #1,d1 -> bra.w $2624: SCREEN's rest dead ($4A0FA "
             "never written, the CRTC set-up $4676 never called)"),
    0x2678: (4, "TITLE_HOOKS", "autofire", "code",
             "fullview_handler: cmp.w #6,d0 (XSP MODE's handler) -> Config_Hook: Right, Left or A "
             "toggle FULL VIEW (the FULL VIEW plan's Task 2)"),
    0x267C: (4, "TITLE_CODE", "autofire", "code",
             "fullview_rest: bne.b $269E; addq.w #1,d1 -> bra.w $2624: XSP MODE's rest dead ($4A100 "
             "never written, xsp_mode never called)"),
    0x259A: (4, "TITLE_CODE", "autofire", "code", "config_wrap: cmp.w #$C,d3 -> #9 (9 items, exit 9)"),
    0x25D4: (2, "TITLE_CODE", "autofire", "code", "config_wrap_up: moveq #$C,d3 -> #9"),
    0x25DA: (4, "TITLE_CODE", "autofire", "code", "config_range: the dispatch's cmp.w #$C,d3 -> #9"),
    0x25F4: (14, "TITLE_CODE", "autofire", "table",
             "config_dispatch: the table's entries 3-9 -> the swap, MUTE SE, MUTE BGM, SE TEST, MUSIC "
             "TEST, the score reset, exit (offsets from $25EE; entries 10-12 never read)"),
    0x248E: (2, "CONFIG_ROWS", "autofire", "row", "config_row: the swap's line 16 -> 12"),
    0x24C2: (2, "CONFIG_ROWS", "autofire", "row", "config_row: MUTE SE's value 20 -> 14"),
    0x24E0: (2, "CONFIG_ROWS", "autofire", "row", "config_row: MUTE BGM's value 22 -> 16"),
    0x24F6: (2, "CONFIG_ROWS", "autofire", "row", "config_row: SE TEST's value 24 -> 18"),
    0x250C: (2, "CONFIG_ROWS", "autofire", "row", "config_row: MUSIC TEST's value 26 -> 20"),
    # group kakushi: its menu (Task 4)
    0x29E4: (4, "TITLE_HOOKS", "kakushi", "code",
             "kakushi_labels: pea $7.w (the labels' x) -> Title_Hook: pushes 7, prints the game's "
             "string's lines 0-14 (rows 5-19) and exit on row 21, and replaces the string pushed at "
             "$29DA by an empty one"),
    0x2B6E: (4, "TITLE_CODE", "kakushi", "code", "kakushi_wrap: cmp.w #9,d7 -> #8 (exit, row 21)"),
    0x2BD2: (2, "TITLE_CODE", "kakushi", "code", "kakushi_wrap_up: moveq #9,d7 -> #8"),
    0x2D78: (2, "TITLE_CODE", "kakushi", "table",
             "kakushi_save: the trigger table's entry for item 8 (SAVE DEMO.REP's $2D32) -> exit's "
             "$2D96"),
}


def cab_probe_addrs():
    """The original offsets tests/neo/cab_probe.lua uses (make cabinet-probe writes them as
    build/cabinet/cab_addrs.lua: cab_probe_lua())."""
    C, F = CABINET, FIRE
    return {
        "menu_flag": TITLE_PROBE[0], "menu_pc": AUTOPLAY["title_pc_lo"], "menu_pc_hi": TITLE_PROBE[1] + 2,
        "menu_string": C["menu_string"], "menu_x": C["menu_xy"][0],
        "credits_string": AUTOPLAY["str_credits"],
        "config_lo": C["configure"][0], "config_hi": C["configure"][1],
        "kakushi_lo": C["kakushi"][0], "kakushi_hi": C["kakushi"][1],
        "ranking_lo": C["ranking_fn"][0], "ranking_hi": C["ranking_fn"][1],
        "name_lo": C["name_entry"][0], "name_hi": C["name_entry"][1],
        "score_table": SCORE_TABLE[0], "score_table_end": SCORE_TABLE[1],
        "level": CONFIG_ITEMS["level"], "vwait": KAKUSHI_ITEMS["vwait"],
        "demo": AUTOPLAY["demo"], "main_demo": C["main_demo"],
        "step": STEP["counter"], "game_over": G["game_over"], "play_entry": AUTOPLAY["play_pc_lo"],
        "lives": G["lives"], "death_timer": G["death_timer"], "game": G["game"],
        "demo_stick_ptr": DEMO_STATE[1][0], "demo_buttons_ptr": DEMO_STATE[0][0],
        "demo_stick_end": DEMO_STICK_END_PTR, "demo_buttons_lo": DEMO_BUTTONS_PTR,
        "fire_buttons": F["buttons"], "fire_burst": F["burst"], "fire_shots_free": F["shots_free"],
        "start_select": CONFIG_ITEMS["start_select"],
        "start_helper": C["reads"]["start"], "select_helper": C["reads"]["select"],
    }


def cab_probe_lua():
    """cab_probe_addrs() as a Lua chunk returning the table (name = 0x..., one a line)."""
    lines = ["-- generated by tools/v110.py --cab-lua (make cabinet-probe): original offsets", "return {"]
    lines += ["  %s = 0x%X," % (k, v) for k, v in sorted(cab_probe_addrs().items())]
    return "\n".join(lines + ["}", ""])


# ---- The co-op (v1.10 co-op plan Task 1; evidence: docs/notes/v110-coop.md "Recon", pinned by
# tests/tools/test_coop_recon.py and make coop-probe's build/coop-probe/probe.json) ----
# v0.10's co-op (src/shim/coop.asm, v0.10 addresses) runs the original's ship code a second time each
# step with player 2's context swapped into the game's globals. v1.10's code has the same shape: the
# ship's own routine and the fire routine called once a step from the play loop, the player's state
# in absolute globals (no base register), the 32-slot band collision (30 shots, the bomb, the ship:
# all used), one hit routine per slot. Each of v0.10's five hooks has a v1.10 place (sites: (address,
# size, its instructions' text); no byte of the original here: sites_sha1 is link.py's site_digest
# over the five):
#   pass      v0.10 $426A jsr $6CEC.l (the play loop's three calls). v1.10's three are not side by
#             side: the ship $3D10, the fire routine $3D16, `clr.w $4A0C0.l` $3D1C, the objects' loop
#             $3D22 (pass_calls); the hook takes the ship's call and does the four, $3D16-$3D27 a
#             bra.s to pass_end (as v0.10's GAME_CODE $4270).
#   tail      v0.10 $7470 move.w $2B8AC.l,d0 (the bomb timer, $70A0's tail). v1.10: the fire routine's
#             read of the bomb timer after the shots' spawning and B's edge (bne.w to the bomb's run
#             follows; the bomb's run and the shots' loop -- every shot moved, its box set, the free
#             list rebuilt, FIRE["exit_store"] -- are the tail; tail_epilogue its movem, unlk, rts).
#             The register is d5, not d0.
#   ship_slot v0.10 $6EFA pea $1F.w (the ship's box's slot). v1.10's box setter takes registers: the
#             4 bytes `moveq #3,d3; moveq #$1F,d4` before `jsr $2F580.l` (collision set_box).
#   hit       v0.10 $765E cmp.w #$1F,d3. v1.10's hit routine tests shots first (`cmp.w #$1D,d3; bhi.b`:
#             then the bomb $1E, the ship $1F): the hook takes that first test, so player 2's ship
#             (slot $1D, a shot's) and player 2's shots are seen before the original's shot path;
#             hit_epilogue its movem, unlk, rts (d0 the damage).
#   over      v0.10 $441E move.l $22200.l,d0 (the game over's first instruction). v1.10: the play
#             loop's game over (its top tests game_over each step, $3A50) reads score_add to flush it.
#   item      (none in v0.10; the co-op plan's Task 6, ruling 3) the item spawner ($17040, the item
#             type $1F8's: items["spawner"]) reads player 1's extends due ($4A0B2) and shield word
#             ($5938E) to make the item a 1UP (kind 4, one extend spent): the hook takes the extends'
#             read, so with player 1 out the choice is player 2's.
COOP = {
    "sites": {
        "pass": (0x3D10, 6, "jsr $5e50.l"),
        "tail": (0x6710, 6, "move.w $59390.l, d5"),
        "ship_slot": (0x6176, 4, "moveq #$3, d3; moveq #$1f, d4"),
        "hit": (0x6D02, 4, "cmp.w #$1d, d3"),
        "over": (0x3A60, 6, "move.l $4a0aa.l, d0"),
        "item": (0x17080, 6, "move.w $4a0b2.l, d0"),
        # (Task 7 fix round 1) the ending's start: loop 2's stage 7's `move.w #$300, $59328.l` at
        # $DE28 (AUTOPLAY ending_pc_lo) and the branch after it, reached from there alone; the hook
        # takes the branch (coop.asm Coop_Final: the joins closed, no test in any other step)
        "ending": (0xDE30, 4, "bra.w $ccbc"),
        # (Task 11) the name entry's two calls ("name_entry" callers below): the game over's and the
        # ending's; the hook (coop.asm Coop_Names) runs player 2's entry after player 1's
        "names_over": (0x3B16, 6, "jsr $132c.l"),
        "names_ending": (0x3E3A, 6, "jsr $132c.l"),
        # (the user, 2026-12-29) the name entry's opening: the first string of the letter grid
        # ($3C3B0) pushed, the print's address loaded; no rank: the grid and its cursor not drawn
        # (coop.asm Names_Grid), the opening going on at $15C6
        "names_grid": (0x157A, 6, "lea.l $30f8.l, a3"),
    },
    "sites_sha1": "121bba8d5ff720aca82a460334c7363a26aeb287",
    "pass_calls": (0x3D10, 0x3D16, 0x3D22),   # the ship, the fire routine, the objects' loop
    "pass_between": 0x3D1C, "pass_cleared": 0x4A0C0,   # clr.w $4A0C0.l (a stage handler's counter,
                                              # $D2CE; +1 by two handlers): kept before the objects
    "pass_end": 0x3D28,                       # jsr $3576.l (se_flush) follows
    "objects": 0x4094,                        # the objects' loop: the list from list_head, each
                                              # object's handler (+$24), its next (+$1E)
    "tail_epilogue": 0x676E,
    "hit_epilogue": 0x6D68,
    # the co-op plan's Task 4's calls (coop.asm): a new stock (power 0, bombs 3, no shield, the
    # chain, then the respawn $5DA8: P2's join), the bomb object's handler (FIRE_SPAWNS: its +$2C the
    # ship it follows)
    "two_player_calls": {"new_stock": 0x5E0E, "bomb_obj": 0xF882,
                         # (Task 6) P1's score print ($2336: the flush's and the game over's), the
                         # effect queue (se_queue, the item spawner's 1UP cue), the stage clear's
                         # tally object's handler (its type's entry $464E0; spawned by $DE46)
                         "score_show": 0x2336, "se_queue": 0x34AE, "tally": 0xDE7C,
                         # (Task 7) the play loop's step, $3A56's beq.w target: the game over's last
                         # look goes on there when a join was asked for (coop.asm Coop_Over)
                         "loop_step": 0x3B20,
                         # (Task 8) the return of the HUD's lives' print ($5D36's one jsr (a3) for
                         # row 1, a life or a blank: coop.asm Coop_Text8 clips player 1's there)
                         "lives_ret": 0x5D56,
                         # (Task 9b) the HUD's lives and bombs print itself: coop.asm Coop_Out prints
                         # player 1's again at player 2's out (its lives row whole: no clip then)
                         "hud_stock": 0x5D36,
                         # (Task 12) score_show's tail -- cmp.l HI,d0; ble; HI = d0 printed at x 23 --
                         # and the number print it calls through a3: coop.asm Coop_Hi2 raises the HUD's
                         # HI past player 2's score by player 1's rule
                         "hi_raise": 0x2360, "print_num": 0x3206},
    # the ship's own routine (v0.10 $6CEC: its move, death, respawn, its box and sprite), called only at
    # ship_call; the fire routine (FIRE) only at fire_call
    "ship": (0x5E50, 0x6330), "ship_call": 0x3D10, "fire_call": 0x3D16,
    # the player's code: the ship, the fire routine and the routines only they (and the items, the
    # debug keys) call: invulnerability >= $60 $5C94, the power's shot parameters $5CA8, the shots'
    # init $5D06, the HUD's lives and bombs $5D36, the respawn $5DA8, a new stock $5E0E, a new game
    # $5E42, the items' 1UP / power / bomb +1 $63B2-$6404, a bomb spent $6448, the shield + / - $6BA6 /
    # $6BE6, the kill $6C0E (v0.10 $6FE2)
    "player_code": (0x5C94, 0x6CF6),
    "power_mask": 0x90480,
    # The player's context (v0.10's 40 bytes: its player block, player_y/x, the pad bytes, score_add):
    # every global the player's code writes for the one player, plus the item handler's chain count
    # (an item's effect runs on the globals: a whole-context swap for player 2's items). (address,
    # size, name), even runs, each whole in one RAM object of the layout. 66 bytes in 8 runs.
    "context": [
        (0x4CC9E, 8, "ship: x, y (player_x / player_y), its sprite's pattern and attribute (the ship "
                     "object's first words: xobj_set_st's block at $6320; the two last are written "
                     "every pass, swapped with x and y as one 8-byte run)"),
        (0x4CCC8, 2, "ship_serial: +1 at each respawn ($5DC8); the bomb object keeps it ($69C6) and "
                     "frees itself when it changes ($F896)"),
        (0x9047E, 14, "power: the level (0-4) and its shot parameters ($5CA8 from the table at $489A6: "
                      "the burst's mask $90480, the shots' pattern, spread and speeds, damage $9048A)"),
        (0x9048E, 18, "ship_state: the bank $9048E, speed $90490 (the setting $4A0F6 at a respawn), the "
                      "hit's blink $90492, the stage end's fly-out $90494, the burst $90496 and its "
                      "queue $90498, the buttons $9049A and last step's $9049C, the shots' alternation "
                      "$9049E"),
        (0x5938A, 6, "shield: the shield blast's countdown $5938A (the slot-$1E blast that clears the "
                     "bullets, $5EB2), $5938C, the shield $5938E"),
        (0x59392, 12, "stock: $59392, bombs $59394, $59396, death_timer, invuln, lives"),
        (0x4A0AA, 4, "score_add: the hits, kills, items and bonuses add to it, the play loop adds it "
                     "to the score every 4th step ($3B4C)"),
        (0x4A0B6, 2, "item_chain: the item handler's bonus count ($1747A)"),
    ],
    "context_size": 66,
    # player 2's score state outside the swap (v0.10: SHIM_COOP_SCORE2): the play loop's own flush and
    # extend ($3B4C-$3B7C) are player 1's; the co-op keeps player 2's
    "score_p2": [
        (0x4A0EA, 4, "score (the game block's first long)"),
        (0x4A0AE, 4, "the next extend's score (+1,000,000 each)"),
        (0x4A0B2, 2, "extends due (the 1UP item's spawner $17040 takes them)"),
    ],
    # what the player's code writes that the two players share (address, size, why)
    "shared": [
        (0x4BD1E, 30 * 0x80, "the shot array (FIRE shots): one array, both players' shots"),
        (0x9048C, 2, "shots_free: the free entries' count"),
        (0x904A0, 60, "the free entries' list (30 words)"),
        (0x59390, 2, "the bomb's timer: one bomb on screen at a time (B does nothing while it runs, "
                     "$692A)"),
        (0x904DC, 8, "the bomb's place, angle and attribute (set at B's edge, $696E-$6998): the bomb's"),
        (0x4A0BE, 2, "the flash (a screen effect: the shield blast $5ED0, the bomb $6AC8)"),
        (0x4A0C4, 2, "game_over: set when a last ship's death ends ($6152): the co-op's out"),
    ],
    # the context's bytes referenced outside the player's code (player_x/y aside: "aim"): {address:
    # (functions)}: the score paths; $1747A the item handler; $6CF6 the hit (invuln: the ship's
    # damage); $6DD8 the stage end's fly-out (the stage handler $DB1A: player 2's must be set too);
    # $DE7C the stage clear's tally (player 1's bombs, shield and lives scored); $17040 the 1UP's
    # spawner (the shield); $132C the name entry (the cursor ship's death timer cleared)
    "context_outside": {
        0x4A0AA: (0x38A2, 0x416C, 0x6D9A, 0xDE7C, 0xE0D2, 0xE1D8, 0xE2A0, 0xE386, 0xE40E, 0xE534,
                  0xE5F6, 0x1747A),
        0x4A0B6: (0x1747A,),
        0x5938E: (0xDE7C, 0x17040),
        0x59394: (0xDE7C,),
        0x59398: (0x132C,),
        0x5939A: (0x6CF6, 0x1747A),
        0x5939C: (0xDE7C,),
        0x90494: (0x6DD8,),
    },
    # The collision (v0.10's: a 32-slot band bitmask, $21FE/$2420/$22EA/$2506): the band table (32
    # bands x an x long and a y long) and the boxes (32 slots x 8 bytes) are one 512-byte RAM object
    # (the text's $2F722, layout home ram). Each step: clear ($3D0A), the ship's box (slot $1F, only
    # alive and invulnerability below $80: $5E9E), the shield blast's and the bomb's (slot $1E), the
    # 30 shots' (the tail's loop: entry k's slot is k, +$C, set at a game's start: shot_slots_init).
    # The objects test their box (obj_test: their +$E mask ANDed) or a rectangle (rect_test) and pass
    # the slots hit to hits_score (the damages summed into score_add, x 1) or hits_noscore; both call
    # `hit`(slot) per slot: a shot ($0-$1D) its spark, the shot freed, its own damage (+$64, the
    # power's when fired); the bomb $1E $40; the ship $1F the kill ($6C0E) and $400 ($20 when
    # invulnerable). The bullets (aim) test the ship's place themselves and call the kill.
    "collision": {
        "bands": (0x2F722, 0x2F822), "boxes": (0x2F822, 0x2F922), "slots": 32,
        "clear": (0x2F704, (0x3D0A, 0x18D2)),                 # (the name entry's own steps too)
        "set_box": (0x2F580, (0x5EEC, 0x617A, 0x6A76)),       # d0 x, d2 y, d1 / d3 half sizes, d4 slot
        "set_box_slots": (0x1E, 0x1F, 0x1E),                  # the shield blast, the ship, the bomb
        "set_shot": (0x2F3CC, (0x6740,)),                     # a0 a shot: +0 x, +2 y, +8 / +$A, +$C slot
        # (the plan's names: the ship's box and the shots' boxes, routine and callers)
        "ship_test": (0x2F580, (0x617A,)), "shot_test": (0x2F3CC, (0x6740,)),
        "shot_slots_init": (0x5D06, 0x1D),
        "obj_test": (0x2F448, 56), "rect_test": (0x2F5E2, 18),   # (function, relocations)
        "hits_score": (0x416C, 56), "hits_noscore": (0x424C, 9),
        # (the co-op plan's Task 4 fix round 1) hits_score's eight unrolled jsr (a4) calls of the hit
        # routine (a4 = hit), one per slot of each byte of the collision mask: their returns, all
        # inside hits_score -- coop.asm's Coop_Credit tells a scored hit by its return in hits_score
        "hits_rets": (0x41AE, 0x41C2, 0x41D2, 0x41E4, 0x41F6, 0x4208, 0x421A, 0x4228),
        "hit": 0x6CF6, "kill": 0x6C0E,
        "slot_shots": (0, 0x1D), "slot_bomb": 0x1E, "slot_ship": 0x1F,
        # the tests that leave the ship's slot out (objects the ship never collides with): a +$E
        # mask of $7FFFFFFF (seven spawners) or $3FFFFFFF (one), and three bosses' rectangle tests
        # that clear bit $1F of the result. With player 2's ship on a shot's slot they would see it
        # as a shot: the co-op's hit must tell them apart (the object's +$E bit 31; the three by
        # their call sites) -- player 2's ship neither dies on them nor damages them
        "ship_blind": {"masks": (0x13026, 0x160CE, 0x163C8, 0x166FE, 0x16B58, 0x2421E, 0x2857A,
                                 0x2ACEA),
                       "bclr": (0x19FE8, 0x26FD6, 0x28144),
                       # (the co-op plan's Task 4) the hits routines' returns into these objects'
                       # handlers (hits_score's / hits_noscore's caller's, the hit's $2C(a6)): each
                       # mask object's one call, the bclr sites' calls of the rectangle test's hits
                       "returns": (0x13152, 0x1631A, 0x165CE, 0x169C4, 0x16E38, 0x24746, 0x292A4,
                                   0x2B15C, 0x26FFA, 0x2789A, 0x28162, 0x28262, 0x19E48)},
    },
    # player 2's ship's box: the last shot's slot (v0.10's choice): the ship code's own box call in
    # player 2's pass with d4 = $1D (the ship_slot hook), $1D off the free list while player 2 is in
    # (the tail rebuilds the list from slot $1D down, so a free $1D is its bottom entry, popped last).
    # One-player games never lose it: the hook passes through until player 2 joins
    "p2_ship": {"slot": 0x1D, "site": "ship_slot"},
    "shots_shared": 29,
    # What reads the player's place (v0.10: ~70 aimed shots through atan $1A04, 4 bullet handlers, 5
    # item tests): 77 functions, 432 references (player_x / player_y relocations) outside the player's
    # own code (own: the ship, the fire routine, the kill, the HUD/respawn routine, the name entry's
    # cursor): 59 aim through atan (207 calls), the 8 bullet handlers (a window |dx| <= $80, |dy| <=
    # $100, then the kill), the item handler, and 9 others: the stage callbacks' shards ($E1D8-$E5F6,
    # set at $44A2, called by the explosions $FFD0 / $100B2) and $12028. The co-op's objects' loop
    # makes it central: each object's target, its place swapped in (v0.10's Coop_Objects).
    "aim": {
        "atan": 0x2FB06, "atan_calls": 207, "atan_funcs": 59,
        "readers": 77, "reader_refs": 432,
        "own": (0x5E50, 0x6470, 0x6C0E, 0x5D36, 0x132C),
        "bullets": (0x10CAA, 0x10E4A, 0x10FF0, 0x11198, 0x112CC, 0x11418, 0x120BA, 0x12786),
        "bullet_window": (0x80, 0x100),
        "items": (0x1747A, 5),
        "others": (0xE1D8, 0xE2A0, 0xE324, 0xE386, 0xE40E, 0xE4C6, 0xE534, 0xE5F6, 0x12028),
    },
    # The score: everything adds to score_add; the play loop adds it to the score every 4th step
    # (flush) and the game over once (the over site). What tells who made a hit: the slot hit(slot)
    # is given (a shot's: its owner, the pass that took it from the free list, v0.10's Coop_Own; $1E:
    # the bomb's or the shield blast's owner; $1F / $1D: the ship that rammed). The adds outside
    # hits_score (adds: name -> (instruction, function)): the kill's value (kill_fn, after the
    # handler's hits: the object's type, the table at $46468), the items' bonus, the stage clear's
    # tally (player 1's stock: a two-player rule to settle), the stage callbacks' shards -- all inside
    # the objects' loop, so the object being run tells whose they are.
    "score": {
        "add": 0x4A0AA, "score": 0x4A0EA, "flush": 0x3B4C, "every": 4,
        "extend": (0x3B62, 0x4A0AE, 0x4A0B2),
        "kill_fn": 0x6D9A, "kill_calls": 58,
        "adds": {
            "hits": (0x423E, 0x416C), "kill": (0x6DB0, 0x6D9A),
            "item_a": (0x17AAC, 0x1747A), "item_b": (0x17B66, 0x1747A), "item_c": (0x17C48, 0x1747A),
            "tally": (0xDFD8, 0xDE7C),
            "shard_1": (0xE150, 0xE0D2), "shard_2": (0xE254, 0xE1D8), "shard_3": (0xE316, 0xE2A0),
            "shard_4": (0xE400, 0xE386), "shard_5": (0xE4AC, 0xE40E), "shard_6": (0xE5B6, 0xE534),
            "shard_7": (0xE6BC, 0xE5F6),
        },
    },
    # The items (v0.10's effect block $D8F2-$DD76): one handler (its data long at `data`), its
    # proximity tests on player_x/y; its effects call the player's routines on the globals
    "items": {
        "handler": 0x1747A, "end": 0x17C64, "data": 0x483E0, "spawner": 0x17040,
        "effects": {"power": 0x63BC, "bomb": 0x6404, "1up": 0x63B2, "shield": 0x6BA6,
                    "invuln": 0x5C94},
    },
    # The recorder: the fire routine's buttons through the record half $1048 (one caller), the ship's
    # stick through the stick's record half $F26 (one caller, $5F24). On the port both record halves
    # store nothing (link.py BUILD_CODE's cuts at $0F52 and $1078: the pad's value returned, no buffer
    # written), so player 2's pass reads through them as player 1's does and writes no record: no
    # bypass to add. Its pad: _JOYGET's port 0 reads REG_P2CNT while SHIM_COOP_PAD's P2 bit is set
    # (iocs.asm, v0.10's).
    "recorder": {"buttons": (0x1048, 0x648A), "stick": (0x0F26, 0x5F24), "cut": (0x0F52, 0x1078)},
    # The name entry (for Task 11): its input loop from `loop`[0] back to it at `loop`[1] (xsp_vsync,
    # the trigger and the stick through the menus' helpers, port 1: P1's pad), called from `callers`
    # (the game over's, the ending's: each a `jsr $132c.l`, the co-op's sites). Its way out: the done
    # flag (the name's END, its last letter, the demo's own) or its own end (Task 11's correction of
    # Task 1's "no timer, it waits forever"): the loop also runs the screen's attract animation, a
    # state word (-$B0(a6): $00 .. $50, then $00 again) whose `cycles` count (-$86(a6), tested at
    # `cycles`[0]) reaching 2 sends it to its closing state $70 (after the ending: $80, the credits'
    # scroll), whose counter (d5) runs to `closing`[1] ($1F00: then $1F08, the END's exit, what was
    # entered kept; $80's: $5FF, $21EA). `passes`: the loop's passes from the entry's start to that
    # end, measured on the cart (tests/neo/bios.lua name_timeout: 2 x 1,664 + 2,048; about 5,545
    # frames, 94 s) -- the user's ruling of 2026-12-16: no timeout added, that end is each entry's
    "name_entry": {"fn": (0x132C, 0x22B6), "loop": (0x1642, 0x191C), "reads": (0x1656, 0x1668),
                   "callers": (0x3B16, 0x3E3A), "cycles": (0x1EB6, 2), "closing": (0x1F00, 0x7FF),
                   "exit": 0x1F08, "passes": 5376},
    # The RAM the co-op needs beyond v0.10's block (SHIM_COOP, already in the shim's map): the
    # context's 66 bytes for v0.10's 40, SHIM_COOP_TGT a word per object for v1.10's 256 (v0.10: 128),
    # player 2's extend (threshold and count: 6 bytes; its score is v0.10's SHIM_COOP_SCORE2). 288
    # bytes, from the Global Constraints' order: the 130 free and 158 of the 274 reclaimable; the
    # game's margin (1,178) left whole for the pool's two-player need
    "ram": {"p2_context": 66, "v010_p2": 40, "tgt": 512, "v010_tgt": 256, "p2_score": 6,
            "grow": 288, "free": 130, "reclaimable": 274, "margin": 1178},
}

# make coop-probe's twice step (tests/neo/coop_probe.lua; test_coop_recon.py TestProbeResults): player
# 2's copy of the context, made from player 1's word by word so that every run differs, each word
# safe for one pass with player 2 alive, steered (Left) and not firing. {word: (kind, value, after)}:
# kind: "aside" P2 = P1 -/+ value (toward the screen's middle); "set" value; "add" P1 + value;
# "xor" P1 ^ value; "bank" -8 if P1 >= 0 else 8 (the bank's two ends); "double" 2 x P1;
# "same" kept equal (a value other than P1's would change what the pass does: why in the comment).
# after: what the step leaves in each copy: "static" unchanged; "count" one less (to 0); "rewritten"
# written each pass (player 2's marker overwritten); "pad" from the player's own pad and speed;
# "prev" the copy's own buttons word from before the step (the fire routine's last-step buttons).
COOP_PROBE_P2 = {
    0x4CC9E: ("aside", 0x800, "pad"),       # x: 32 px apart
    0x4CCA0: ("aside", 0x200, "pad"),       # y: 8 px apart (no Up or Down: unchanged)
    0x4CCA2: ("set", 0x1234, "rewritten"),  # the sprite's pattern (from the bank, $6252-$62DE)
    0x4CCA4: ("set", 0x0123, "rewritten"),  # its attribute ($61E4-$63A6)
    0x4CCC8: ("add", 0x111, "static"),      # the serial (+1 a respawn)
    0x9047E: ("xor", 2, "static"),          # the power level (read on a change: $5CA8, the items)
    0x90480: ("xor", 0x10, "static"),       # the shot parameters: read when firing (P2 does not)
    0x90482: ("xor", 0x10, "static"),
    0x90484: ("xor", 0x10, "static"),
    0x90486: ("xor", 0x10, "static"),
    0x90488: ("xor", 0x10, "static"),
    0x9048A: ("xor", 0x10, "static"),
    0x9048E: ("bank", 8, "pad"),            # the bank: its stick moves it, -8 .. 8
    0x90490: ("double", 0, "static"),       # the speed: P2's dx from its own (twice P1's)
    0x90492: ("same", 0, "static"),         # the hit's blink: non-zero stops the ship ($5F7C)
    0x90494: ("same", 0, "static"),         # the stage end's fly-out: non-zero flies the ship off
    0x90496: ("same", 0, "static"),         # the burst: other than idle, P2 would fire
    0x90498: ("same", 0, "static"),         # the queue: likewise
    0x9049A: ("xor", 0x0100, "pad"),        # the buttons: P2's own (none) after the step
    0x9049C: ("xor", 0x0200, "prev"),       # last step's buttons: the copy's own $9049A before
    0x9049E: ("xor", 1, "static"),          # the shots' alternation (firing only)
    0x5938A: ("set", 2, "count"),           # the shield blast's countdown: 2 -> 1 (it blasts at 0)
    0x5938C: ("add", 5, "static"),
    0x5938E: ("add", 1, "static"),          # the shield (its routines: the items and the kill)
    0x59392: ("add", 7, "static"),
    0x59394: ("add", 1, "static"),          # bombs
    0x59396: ("add", 9, "static"),
    0x59398: ("same", 0, "static"),         # death_timer: both alive
    0x5939A: ("set", 0x50, "count"),        # invuln: below $80 (the box kept), one less a pass
    0x5939C: ("add", 2, "static"),          # lives
    0x4A0AA: ("set", 0x0001, "static"),     # score_add (a long): $12340
    0x4A0AC: ("set", 0x2340, "static"),
    0x4A0B6: ("add", 3, "static"),          # the item chain count
}


def coop_probe_addrs():
    """The original offsets tests/neo/coop_probe.lua uses (make coop-probe writes them, with the
    context's runs, as build/coop-probe/coop_addrs.lua: coop_probe_lua())."""
    C, F = COOP, FIRE
    return {
        "ship": C["ship"][0], "fire": F["routine"], "pass_site": C["sites"]["pass"][0],
        "fire_call": C["fire_call"], "step": STEP["counter"], "step_addq": STEP["addq"],
        "play_entry": AUTOPLAY["play_pc_lo"], "game_over": G["game_over"], "demo": AUTOPLAY["demo"],
        "player_x": G["player_x"], "player_y": G["player_y"], "lives": G["lives"],
        "death_timer": G["death_timer"], "invuln": G["invuln"], "bombs": 0x59394, "power": 0x9047E,
        "score": C["score"]["score"], "score_add": C["score"]["add"], "shots_free": F["shots_free"],
        "shots": F["shots"], "free_count": G["free_count"], "pool": G["pool"], "rng": RNG["index"],
        "bomb": AUTOPLAY["bomb"], "menu_flag": TITLE_PROBE[0], "menu_pc": AUTOPLAY["title_pc_lo"],
        "menu_pc_hi": TITLE_PROBE[1] + 2, "text_end": TEXT_END,
    }


def coop_probe_lua():
    """coop_probe_addrs() and the context's runs as a Lua chunk returning the table."""
    lines = ["-- generated by tools/v110.py --coop-lua (make coop-probe): original offsets", "return {"]
    lines += ["  %s = 0x%X," % (k, v) for k, v in sorted(coop_probe_addrs().items())]
    lines += ["  context = {"] + ["    { 0x%X, %d }," % (a, n) for a, n, _ in COOP["context"]] + ["  },"]
    lines += ["  slots = %d, shot_slots = %d," % (POOL_CAP, SHOT_SLOTS)]
    words = [w for a, n, _ in COOP["context"] for w in range(a, a + n, 2)]
    lines += ["  p2 = {"] + ['    { 0x%X, "%s", 0x%X, "%s" },' % ((w,) + COOP_PROBE_P2[w]) for w in words] + ["  },"]
    return "\n".join(lines + ["}", ""])


# What the X68000 sound runs take from this file (the Makefile's stamps, so that an edit elsewhere in
# it re-makes nothing): "rec" -- tools/record_sound.py's names (make sound-rec's recordings: the
# tunes and effects, the call sites rec_sound.lua taps, the two test numbers); "probe" -- make
# sound-probe's (tests/x68k/snd_probe.lua's SP table is kept equal to these by
# tests/tools/test_sound_recon.py, and the Makefile passes TUNES and EFFECTS)
def sound_inputs(kind):
    tests = {k: CONFIG_ITEMS[k] for k in ("se_test", "music_test")}
    rec = {"SOUND": SOUND, "SOUND_SITES": SOUND_SITES, "TUNES": TUNES, "EFFECTS": EFFECTS,
           "CONFIG_ITEMS": tests}
    if kind == "rec":
        return rec
    if kind == "probe":
        return dict(rec, STEP=STEP, BSS_END=BSS_END, PCM8A=PCM8A, MCDRV_WRAPPERS=MCDRV_WRAPPERS)
    raise ValueError(kind)


def sound_digest(kind):
    """The SHA-1 of sound_inputs(kind)'s repr (sorted keys): changes only when those do."""
    import hashlib
    d = sound_inputs(kind)
    return hashlib.sha1(repr(sorted(d.items())).encode()).hexdigest()


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--cab-lua"]:
        sys.stdout.write(cab_probe_lua())
    elif sys.argv[1:] == ["--coop-lua"]:
        sys.stdout.write(coop_probe_lua())
    elif sys.argv[1:2] == ["--sound-digest"] and len(sys.argv) == 3:
        print(sound_digest(sys.argv[2]))
    else:
        sys.exit("usage: v110.py --cab-lua | --coop-lua | --sound-digest rec|probe")
