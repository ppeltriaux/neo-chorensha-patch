; ==============================================================================
; RESUME: the original's start-up ran at build time (tools/preinit.py); its snapshot is in
; P-ROM (build/link). Shim_Resume (SYSTEM_IO served every frame of it) puts the RAM objects, the
; I/O shadow and the live stack
; in place, sets up the shim's state as the start-up left XSP, starts the timer that models
; MFP GPIP's V-DISP bit, loads main's registers and jumps to main's first title-menu call.
; Also here: the VBlank and timer interrupts, the shim's VBlank wait and the call fault.
; ==============================================================================

SHIM_TEST_CALL  EQU $FF7E           ; make cart SHIM_TEST_UNKNOWN=1: a DOS call nobody serves

    ifnd    IOSH_E88001
    fail    "IOSH_E88001 (MFP GPIP) not in the I/O shadow: the V-DISP model needs it"
    endif
    ; IO_SHADOW (game.inc: link.py reads shim.inc's SHIM_IOSH and IOSH_SIZE) is the I/O shadow's
    ; block of shim.inc's map of the port reserve, between the co-op's bytes and the boot stack
    RES_MEETS IO_SHADOW, SHIM_IOSH
    RES_MEETS IO_SHADOW+IO_SHADOW_SIZE, SHIM_BOOT_LO
    ; the RAM image's runs (game.inc RAMIMAGE_RUNS) inside the game's window, which the resume
    ; clears; their heads indexed by a word (Shim_Resume)
    if (RAMIMAGE_DEST<GAME_RAM_LO)|(RAMIMAGE_DEST+RAMIMAGE_SIZE>GAME_RAM_HI)
    fail    "the RAM image (game.inc RAMIMAGE_DEST, RAMIMAGE_SIZE) is not inside the game's window"
    endif
    if RAMIMAGE_RUNS_COUNT*8>$7FFF
    fail    "more RAM image runs than Shim_Resume's word index reaches (RAMIMAGE_RUNS_COUNT)"
    endif
    ifd     GRP_title
    ; (v1.10 Plan 5 Task 8) the score table the runs' last, a run of its own (link.py ram_runs'
    ; keep), the HUD's HI after it: a kept ranking's resume leaves the one out, writes the other
    if RAMIMAGE_SCORE_RUN!=RAMIMAGE_RUNS_COUNT-1
    fail    "the score table's run (RAMIMAGE_SCORE_RUN) is not the RAM image's last"
    endif
    if (RAMIMAGE_SCORE_LO!=GV_SCORE_TABLE)|(RAMIMAGE_SCORE_SIZE!=240)|(GV_SCORE_HI<GV_SCORE_TABLE+240)
    fail    "the score table's run is not GV_SCORE_TABLE's 240 bytes, or the HI not after them"
    endif
    endif

; The BIOS sees a coin only in SYSTEM_IO, so the resume serves it every frame too (final review I1:
; a coin pressed and let go while a resume ran with every interrupt masked, 12 frames then, was
; lost; and the BIOS counts a second coin only after two calls saw the first let go). Until
; Bios_Resume writes the mode, SHIM_BIOS_MODE is 0 and the VBlank does SYSTEM_IO alone
; (Shim_VBlank's settling part, as in Shim_Boot's settle frames): the clears and copies run with
; the VBlank on, on the stack's top (as Shim_Boot's); the VRAM's and the palettes' set-up (which
; the Universe BIOS's menu, opened from SYSTEM_IO, would write too) and the stack's own fill and
; the mode at the end run masked: a VBlank in them is served as they end (pending), never lost,
; while each masked stretch is shorter than a frame. On v1.10 the four set-ups together take about
; 1.2 frames (Bg_Init alone 0.7), so each runs masked on its own, the VBlank let in between them
; (each sets its own VRAM address and modulo; a nop after each unmask, so that a 68000 that takes
; a pending interrupt only after the instruction following the SR write gets it there too): v1.10
; Plan 5 Task 7, a coin's release lost in the title's resume after a DEMO_END (tests/neo/bios.lua
; coin_resume, coin 7). PLAYER_START refuses all along (SHIM_BIOS_MODE and SHIM_TITLE_ON 0), and
; a coin's DEMO_END and SYSTEM_RETURN (a demo's resume, USER_MODE 1) only abandon a resume the
; BIOS's next USER makes again. The whole resume takes about 2.2 frames (the clears and copies by
; movem: Shim_Clear).
; The ranking (v1.10 Plan 5 Task 8, group title; the ledger's ruling: kept in place at zero RAM):
; the score table survives every resume, title or demo, while the preserved block is valid and its
; mark (KEEP_SCORE_SUM) is the sum of the table as it lies and of the block's copy of the HUD's HI
; (Score_Kept): the clear of game RAM and the RAM image's copy leave the table's 240 bytes out (the
; runs' last: link.py), and the HUD's HI is put back from KEEP_HI. Else -- power-on, a reset (the
; BIOS's RAM test leaves the block invalid), a table changed since the last save -- the snapshot's
; table and HI, as before. Only a title-mode save writes the mark and KEEP_HI (Keep_Save, Keep_Seal):
; a demo, which may raise the HI in RAM, keeps nothing.
Shim_Resume:
    move.w  #$2700, sr
    lea     STACK_TOP, sp
    move.w  d7, -(sp)               ; the mode (bios.asm), kept over the clears
    move.b  d0, REG_WATCHDOG
    clr.w   SHIM_BIOS_MODE          ; the VBlank's settling part (SYSTEM_IO alone) from here
    clr.w   SHIM_TITLE_ON           ; (PLAYER_START refuses: the BIOS takes no credit)
    clr.w   SHIM_START_REQ
    move.w  #0, REG_LSPCMODE        ; timer off while the state is set up
    move.w  #IRQACK_ALL, REG_IRQACK
    move.w  #$2000, sr              ; the VBlank on (no timer)

    ; the ranking kept (d4 1: the block valid, its mark the table's; above) or not (d4 0)
    moveq   #0, d4
    ifd     GRP_title
    bsr     Score_Kept
    bne.s   .ram
    moveq   #1, d4
.ram:
    endif

    ; game RAM (the game's window and the shim extension): zero, then the RAM objects' snapshot
    ; values: the RAM image's runs (tools/link.py ram_runs: count.w, then address.l, size.l per
    ; run -- even, inside the window -- then the runs' bytes one after the other; the zero spans
    ; between them are the clear's); the ranking kept, the score table (the runs' last) left out of
    ; both (d4 is kept by Shim_Clear and Shim_Copy)
    lea     GAME_RAM_LO, a0
    ifd     GRP_title
    tst.w   d4
    beq.s   .whole
    move.l  #RAMIMAGE_SCORE_LO-GAME_RAM_LO, d0
    bsr     Shim_Clear              ; up to the table,
    lea     RAMIMAGE_SCORE_LO+RAMIMAGE_SCORE_SIZE, a0
    move.l  #SHIM_EXT_HI-RAMIMAGE_SCORE_LO-RAMIMAGE_SCORE_SIZE, d0
    bra.s   .clear                  ; then from past it
.whole:
    endif
    move.l  #SHIM_EXT_HI-GAME_RAM_LO, d0
.clear:
    bsr     Shim_Clear
    lea     RAMIMAGE_RUNS, a2
    move.w  (a2)+, d3               ; the runs
    move.w  d3, d0
    lsl.w   #3, d0
    lea     (a2,d0.w), a0           ; their bytes, after the heads
    sub.w   d4, d3                  ; (the ranking kept: the last, the table's, not copied)
    bra.s   .rtest
.run:
    movea.l (a2)+, a1               ; its address
    move.l  (a2)+, d0               ; its size
    bsr     Shim_Copy               ; (a0 on to the next run's bytes; d3/a2 kept)
.rtest:
    dbra    d3, .run
    ifd     GRP_title
    tst.w   d4
    beq.s   .hi
    move.l  SHIM_KEEP+KEEP_HI, GV_SCORE_HI  ; the HUD's HI as the last title-mode save found it
.hi:
    endif

    ; the shim's state and the I/O shadow
    lea     SHIM_STATE_LO, a0
    move.l  #SHIM_STATE_HI-SHIM_STATE_LO, d0
    bsr     Shim_Clear
    lea     SHIM_HIGH_LO, a0
    move.l  #SHIM_HIGH_HI-SHIM_HIGH_LO, d0
    bsr     Shim_Clear
    lea     IO_SHADOW, a0
    move.l  #IO_SHADOW_SIZE, d0
    bsr     Shim_Clear
    lea     IOSH_IMAGE, a0
    lea     IO_SHADOW, a1
    move.l  #IOSH_IMAGE_SIZE, d0
    bsr     Shim_Copy
    move.b  #GPIP_IDLE, IOSH_E88001 ; MFP GPIP: display period, H-sync high

    bsr     Xsp_Init                ; XSP as the start-up left it (xsp.asm)
    ; VRAM and palettes: masked, each set-up on its own, a VBlank pending served between them
    ; (the nop: the one instruction after the unmask a 68000 may run before it takes it)
    move.w  #$2700, sr
    bsr     Sprites_Init            ; the object sprites hidden (sprites.asm)
    move.w  #$2000, sr
    nop
    move.w  #$2700, sr
    bsr     Bg_Init                 ; the background chains, hidden (sprites.asm)
    move.w  #$2000, sr
    nop
    move.w  #$2700, sr
    bsr     Text_Init               ; the fix layer blank but the side strips, drawn once, the
    move.w  #$2000, sr              ; text sprites hidden (text.asm)
    nop
    move.w  #$2700, sr
    bsr     Pal_Init                ; the static colours, palettes.bin (palette.asm)
    move.w  #$2000, sr
    bsr     Snd_Init                ; the sound drain's tables (sound.asm)

    ; masked to the end: the stack below the stack top (this one's place: the boot stack's from
    ; here): STACK_FILL (the high-water mark: tests/neo/lib.lua's stack_depth), then main's live
    ; frames at GAME_SP
    move.w  #$2700, sr
    move.w  (sp)+, d7
    lea     SHIM_BOOT_SP, sp
    lea     STACK_LO, a0
    move.l  #STACK_SIZE, d0
    move.w  #STACK_FILL, d2
    bsr     Shim_Fill
    lea     GAME_STACK_IMAGE, a0
    lea     GAME_SP, a1
    move.l  #GAME_STACK_SIZE, d0
    bsr     Shim_Copy

    move.w  d7, d0
    bsr     Bios_Resume             ; the mode: SHIM_BIOS_MODE, the demo's frames, USER_MODE
    ifd     GRP_title
    cmpi.w  #USER_REQ_TITLE, SHIM_BIOS_MODE
    bne.s   .demo
    bsr     Keep_Restore            ; the title: the settings the preserved block keeps
    bra.s   .fresh
.demo:                              ; the demo: always the snapshot's settings, but FULL VIEW (drawing
    bsr     Keep_Valid              ; alone, its home the block): kept, or before any title its default
    beq.s   .fresh                  ; (the block stays invalid)
    bsr     Keep_FullDefault
.fresh:
    endif

    ; LSPC timer: fires GPIP_BLANK_LINES lines after every VBlank (Shim_Level2)
    move.w  #0, REG_TIMERHIGH
    move.w  #GPIP_BLANK_LINES*384-1, REG_TIMERLOW
    move.w  #LSPC_TIMER_ON, REG_LSPCMODE
    move.w  #IRQACK_ALL-IRQACK_VBLANK, REG_IRQACK  ; (a VBlank in the masked end still pending:
                                    ; its SYSTEM_IO runs as the game starts)
    move.b  d0, REG_WATCHDOG

    ifd     SHIM_TEST_ROMWRITE
    move.w  #$4E71, GAME_ROM        ; a write into P-ROM: the tripwire must report it
    endif

    ifd     SHIM_TEST_NORESUME
    ; make cart SHIM_TEST_NORESUME=1 (tests/neo/boot.lua): everything set up as for the game, but
    ; the game never runs: only the VBlank's work (its heartbeat, the sprite upload, the text,
    ; the sound drain, SYSTEM_IO), every frame
    move.w  #$2000, sr
.idle:
    move.b  d0, REG_WATCHDOG
    bra.s   .idle
    endif

    movem.l GAME_REGS, d0-d7/a0-a6
    lea     GAME_SP, sp
    move.w  #$2000, sr              ; supervisor (the game's own mode is virtual: SHIM_SUPER),
                                    ; VBlank and timer on
    ifd     SHIM_TEST_UNKNOWN
    dc.w    SHIM_TEST_CALL          ; an unimplemented DOS call: the shim must report it
    endif
    ifd     SHIM_TEST_TRAP2
    trap    #2                      ; PCM8A's trap: absent, vector 34 reported (boot.asm)
    endif
    jmp     GAME_RESUME

; ------------------------------------------------------------------------------
; Shim_Clear: zero d0.l bytes (even) from a0. Shim_Fill: the same with the word d2.
; Shim_Copy: d0.l bytes (even) a0 -> a1. a0 (and a1) end past the bytes; d0-d1 used, d2 too by
; Shim_Clear and Shim_Fill; every other register kept.
; SHIM_BLOCK bytes a movem (twelve longs), the rest by words: about 2.5 cycles a byte cleared and
; 4.8 copied (a word at a time took 24), so the whole resume takes about 2.2 frames (it took 12,
; all of them masked: final review I1, Shim_Resume above). d0.l < SHIM_BLOCK * 65,536 (divu): the
; largest is game RAM's 56,870 bytes (the game's window and the shim extension, since the v1.10
; port's Plan 1 Task 2; 44 KB before). The watchdog is kicked as each starts: the longest takes
; ~12 ms, the whole resume ~38 ms, well inside its ~0.13 s.
; ------------------------------------------------------------------------------
SHIM_BLOCK      EQU 48              ; d1-d7/a2-a6: 12 longs

Shim_Clear:
    moveq   #0, d2
Shim_Fill:
    move.b  d0, REG_WATCHDOG
    movem.l d3-d7/a2-a6, -(sp)
    move.w  d2, d1                  ; the word twice in each long
    swap    d2
    move.w  d1, d2
    move.l  d2, d1
    move.l  d2, d3
    move.l  d2, d4
    move.l  d2, d5
    move.l  d2, d6
    move.l  d2, d7
    movea.l d2, a2
    movea.l d2, a3
    movea.l d2, a4
    movea.l d2, a5
    movea.l d2, a6
    divu    #SHIM_BLOCK, d0         ; d0.w the blocks, its high word the rest (bytes, even)
    bra.s   .btest
.block:
    movem.l d1-d7/a2-a6, (a0)
    lea     SHIM_BLOCK(a0), a0
.btest:
    dbra    d0, .block
    swap    d0
    lsr.w   #1, d0
    bra.s   .wtest
.word:
    move.w  d2, (a0)+
.wtest:
    dbra    d0, .word
    movem.l (sp)+, d3-d7/a2-a6
    rts

Shim_Copy:
    move.b  d0, REG_WATCHDOG
    movem.l d2-d7/a2-a6, -(sp)
    divu    #SHIM_BLOCK, d0
    bra.s   .btest
.block:
    movem.l (a0)+, d1-d7/a2-a6
    movem.l d1-d7/a2-a6, (a1)
    lea     SHIM_BLOCK(a1), a1
.btest:
    dbra    d0, .block
    swap    d0
    lsr.w   #1, d0
    bra.s   .wtest
.word:
    move.w  (a0)+, (a1)+
.wtest:
    dbra    d0, .word
    movem.l (sp)+, d2-d7/a2-a6
    rts

    ifd     GRP_title
; ==============================================================================
; THE PRESERVED BLOCK (v0.10 Plan 5 Task 2; v1.10 Plan 5 Task 2: v1.10's settings; SHIM_KEEP,
; shim.inc), group title's (its settings' homes are the title's SHIM_VARS: game.inc GV_*):
; CONFIGURE's and kakushi's settings survive every return from the BIOS or the demo, the CONTINUE
; stage only if kakushi set it.
;   * Restore (Keep_Restore): at every title-mode resume, never a demo's (the demo always runs from
;     the snapshot). A valid block goes back into the settings' homes -- kakushi's TD_SPEED, JK_SPEED
;     and BOSS_ONLY into their CONTINUE copies too (its handlers write both: CONTINUE plays the
;     copies, so it never takes the snapshot's), its stage -- the CONTINUE block's stage word's low
;     byte, STAGE its low nibble and ACCHO its high one, kakushi's one "stage" (a game's end copies
;     the game's stage word there, whose bit 4 is the second loop: Task 2 fix round 1, review I1) --
;     only while KEEP_KSTAGE says kakushi set it last (else the snapshot's byte: a CONTINUE after a
;     return or a demo starts fresh, in the first loop); an invalid block (power-on) leaves the
;     snapshot's values and is made from them.
;   * Save (Keep_Save): the settings change only in CONFIGURE and kakushi, and the stage word at a
;     game's end (main's copy of the game's block into the CONTINUE block, $3FFE). Rather than a
;     check on every write to the homes or every menu pass (both on paths the game runs every
;     frame), the block is saved when a screen changes: the text clear $2F2AA (Shim_TextClear:
;     Keep_Screen) that the title, CONFIGURE, kakushi and the game over make as they open and close;
;     and on the game's own way back to the BIOS (bios.asm Bios_Return). In title mode only: the
;     demo saves nothing. Nothing of it runs every frame. A return from inside a menu (the BIOS's
;     test menu, a reset) keeps the settings that menu's visit found, not its changes.
;   * The stage's flag (KEEP_KSTAGE), from the clear's caller (its jsr's return address):
;     kakushi's opening clear ($29C2) notes the stage byte (KEEP_KENTRY); its exit's clear ($2DA0)
;     sets the flag if the byte changed meanwhile (the STAGE and ACCHO items: kakushi's writes of the
;     word). A save that finds the byte changed since the last one clears the flag (a game's end: the
;     CONTINUE block takes the stage word the game reached, its loop bit too). That compares values: a game that comes round to
;     kakushi's own stage again keeps the flag (the value restored is kakushi's anyway). v1.10's
;     START writes no CONTINUE-block value (main sets the game's own block, $3F6A): the title's
;     clear needs no rule of its own (v0.10's START rule went with v0.10's stage word).
;   * The ranking (v1.10 Plan 5 Task 8): every save and seal also writes the HUD's HI into KEEP_HI and
;     the mark KEEP_SCORE_SUM (Keep_Seal: the score table where it lies, with KEEP_HI); every resume,
;     the demo's too, keeps the table in place and puts KEEP_HI back while the mark holds
;     (Shim_Resume, Score_Kept). A demo saves nothing: a raise of the HI by its game is never kept.
; ==============================================================================
KEEP_AT_KAKUSHI EQU GAME_ROM+$29C4  ; kakushi's clear as it opens (`jsr (a5)` at $29C2)
KEEP_AT_EXIT    EQU GAME_ROM+$2DA2  ; kakushi's exit's clear (`jsr (a5)` at $2DA0)

; Keep_Restore (Shim_Resume, title mode): see above. Uses d0-d1/a0-a1.
Keep_Restore:
    bsr     Keep_Valid              ; a0 = SHIM_KEEP
    suba.l  a1, a1                  ; (no screen change; the condition codes kept)
    bne     Keep_Save               ; power-on: the snapshot's values stay; the block made of them
    moveq   #0, d0
    move.b  KEEP_LEVEL(a0), d0
    move.w  d0, GV_LEVEL
    move.b  KEEP_SWAP(a0), d0
    move.w  d0, GV_SWAP
    move.b  KEEP_MUTE_SE(a0), d0
    move.w  d0, GV_MUTE_SE
    move.b  KEEP_MUTE_BGM(a0), d0
    move.w  d0, GV_MUTE_BGM
    move.b  KEEP_SE_TEST(a0), d0
    move.w  d0, GV_SE_TEST
    move.b  KEEP_MUSIC_TEST(a0), d0
    move.w  d0, GV_MUSIC_TEST
    move.b  KEEP_VWAIT(a0), d0
    move.w  d0, GV_VWAIT
    move.b  KEEP_MUTEKI(a0), d0
    move.w  d0, GV_MUTEKI
    move.b  KEEP_TD_SPEED(a0), d0
    move.w  d0, GV_TD_SPEED
    move.w  d0, GV_TD_COPY
    move.b  KEEP_JK_SPEED(a0), d0
    move.w  d0, GV_JK_SPEED
    move.w  d0, GV_JK_COPY
    move.b  KEEP_BOSS_ONLY(a0), d0
    move.w  d0, GV_BOSS_ONLY
    move.w  d0, GV_BOSS_COPY
    move.b  KEEP_DEBUG(a0), d0
    move.w  d0, GV_DEBUG
    tst.b   KEEP_KSTAGE(a0)         ; the CONTINUE block's stage byte (STAGE and ACCHO) only while
    beq.s   .stage                  ; kakushi set it last; else the snapshot's stays
    move.b  KEEP_ACCHO(a0), d0
    lsl.b   #4, d0
    or.b    KEEP_STAGE(a0), d0
    move.b  d0, GV_STAGE+1          ; (its high byte the snapshot's)
.stage:
    rts

; Keep_Valid: Z set if the block is valid: its magic, its sum, and every setting in the range its
; menu gives it (KEEP_RANGES: a block another layout of these fields wrote -- a later version's,
; say -- most likely reads as invalid rather than putting a wrong value in a home: a reordered
; block can still be in range). a0 = SHIM_KEEP; d0-d1 used.
Keep_Valid:
    lea     SHIM_KEEP, a0
    bsr.s   Keep_Sum
    cmp.w   KEEP_SUM(a0), d0
    bne.s   .no
    cmpi.l  #KEEP_MAGIC_VALUE, KEEP_MAGIC(a0)
    bne.s   .no
    move.l  d2, -(sp)
    moveq   #0, d1
.range:
    moveq   #0, d0
    move.b  KEEP_RANGES(pc,d1.w), d0
    beq.s   .in                     ; (the table's end: Z set, valid)
    move.b  (a0,d0.w), d2
    cmp.b   KEEP_RANGES+1(pc,d1.w), d2
    blo.s   .out
    cmp.b   KEEP_RANGES+2(pc,d1.w), d2
    bhi.s   .out
    addq.w  #3, d1
    bra.s   .range
.out:
    moveq   #1, d0                  ; Z clear: invalid
.in:
    movem.l (sp)+, d2               ; (the condition codes kept)
.no:
    rts

; KEEP_RANGES: (offset, lowest, highest) of each byte of the block Keep_Restore puts back, as the
; menus bound them (v110.CONFIG_MENU, KAKUSHI_MENU: tests/tools/test_neo_cabinet.py
; test_keep_ranges_are_the_menus'), the stage byte's two nibbles, AUTO FIRE's byte (0 / 1), the
; stage byte kakushi last opened on (its word's high byte 0) and FULL VIEW's (0 / 1, the byte after it
; 0); offset 0 ends.
KEEP_RANGES:
    dc.b    KEEP_LEVEL, 0, 1
    dc.b    KEEP_SWAP, 0, 1
    dc.b    KEEP_MUTE_SE, 0, 1
    dc.b    KEEP_MUTE_BGM, 0, 1
    dc.b    KEEP_SE_TEST, 0, $FF
    dc.b    KEEP_MUSIC_TEST, 0, $3F
    dc.b    KEEP_VWAIT, 0, 7
    dc.b    KEEP_MUTEKI, 0, 1
    dc.b    KEEP_STAGE, 0, $F
    dc.b    KEEP_ACCHO, 0, $F
    dc.b    KEEP_TD_SPEED, 0, $3F
    dc.b    KEEP_JK_SPEED, 0, $7F
    dc.b    KEEP_BOSS_ONLY, 0, 1
    dc.b    KEEP_DEBUG, 0, 3
    dc.b    KEEP_AUTOFIRE, 0, 1
    dc.b    KEEP_KENTRY, 0, $FF
    dc.b    KEEP_KENTRY+1, 0, 0
    dc.b    KEEP_FULLVIEW, 0, 1
    dc.b    KEEP_FULLVIEW+1, 0, 0
    dc.b    0
    even
    if (KEEP_KENTRY&1)|(KEEP_SUM!=KEEP_KENTRY+2)|(KEEP_LEVEL!=4)|(KEEP_SCORE_SUM<KEEP_SUM+2)
    fail "resume.asm: the block's words KEEP_LEVEL .. KEEP_KENTRY, then KEEP_SUM, then KEEP_SCORE_SUM"
    endif

; Keep_Sum: d0.w = the sum of the block's words KEEP_LEVEL .. KEEP_KENTRY and KEEP_FULLVIEW (a0 =
; SHIM_KEEP). d1 used.
Keep_Sum:
    move.w  KEEP_FULLVIEW(a0), d0
    moveq   #KEEP_KENTRY, d1
.add:
    add.w   (a0,d1.w), d0
    subq.w  #2, d1
    cmpi.w  #KEEP_LEVEL, d1
    bge.s   .add
    rts

; Keep_Screen (Shim_TextClear, first): a screen change. 4(sp) = the clear's caller (its jsr's
; return address). Saves the block in title mode. Every register and the condition codes kept
; (Shim_TextClear's contract: tests/tools/test_text_regs.py).
Keep_Screen:
    move.w  sr, -(sp)
    cmpi.w  #USER_REQ_TITLE, SHIM_BIOS_MODE
    bne.s   .out
    movem.l d0-d1/a0-a1, -(sp)
    movea.l 2+16+4(sp), a1          ; (sr, d0-d1/a0-a1, Keep_Screen's return)
    bsr.s   Keep_Save
    movem.l (sp)+, d0-d1/a0-a1
.out:
    move.w  (sp)+, ccr
    rts

; Keep_Save: the settings' homes into the block, the stage's flag updated, the block sealed. a1 =
; the screen change's caller (Keep_Screen; else 0). Uses d0-d1/a0. A save cut short (the BIOS
; taking over in the middle: its test menu) leaves a block whose sum is wrong, unless the bytes
; written so far did not change: either way no wrong settings come back.
Keep_Save:
    bsr     Keep_Valid              ; a0 = SHIM_KEEP
    beq.s   .valid
    sf      KEEP_KSTAGE(a0)         ; power-on: kakushi has set nothing,
    sf      KEEP_AUTOFIRE(a0)       ; AUTO FIRE the soft DIP's default: OFF (0) unless, on an MVS,
    ifd     GRP_autofire
    tst.b   BIOS_MVS_FLAG           ; the operator's option 1 (header.asm) is ON (1); the AES and
    beq.s   .dip                    ; the home BIOSes have no soft DIP: their byte decides nothing
    cmpi.b  #1, SOFT_DIP_AUTOFIRE   ; (v1.10 Plan 5 Task 4; Task 3's review M2)
    bne.s   .dip
    move.b  #1, KEEP_AUTOFIRE(a0)
.dip:
    endif
    move.b  GV_STAGE+1, d0          ; (the stage byte as it is: no change below)
    move.b  d0, KEEP_KENTRY(a0)
    clr.b   KEEP_KENTRY+1(a0)
    bsr     Keep_FullDefault
    bra.s   .split
.valid:
    move.b  KEEP_ACCHO(a0), d1      ; the stage byte the last save kept (STAGE, ACCHO) ...
    lsl.b   #4, d1
    or.b    KEEP_STAGE(a0), d1
    move.b  GV_STAGE+1, d0          ; ... and the CONTINUE block's now: the whole byte compared
    cmp.b   d1, d0                  ; (its loop bit too)
    beq.s   .split
    sf      KEEP_KSTAGE(a0)         ; written since the last save (kakushi's own write: below)
.split:
    move.b  d0, d1
    lsr.b   #4, d1
    move.b  d1, KEEP_ACCHO(a0)
    move.b  d0, d1
    andi.b  #$0F, d1
    move.b  d1, KEEP_STAGE(a0)
    move.b  GV_LEVEL+1, KEEP_LEVEL(a0)
    move.b  GV_SWAP+1, KEEP_SWAP(a0)
    move.b  GV_MUTE_SE+1, KEEP_MUTE_SE(a0)
    move.b  GV_MUTE_BGM+1, KEEP_MUTE_BGM(a0)
    move.b  GV_SE_TEST+1, KEEP_SE_TEST(a0)
    move.b  GV_MUSIC_TEST+1, KEEP_MUSIC_TEST(a0)
    move.b  GV_VWAIT+1, KEEP_VWAIT(a0)
    move.b  GV_MUTEKI+1, KEEP_MUTEKI(a0)
    move.b  GV_TD_SPEED+1, KEEP_TD_SPEED(a0)
    move.b  GV_JK_SPEED+1, KEEP_JK_SPEED(a0)
    move.b  GV_BOSS_ONLY+1, KEEP_BOSS_ONLY(a0)
    move.b  GV_DEBUG+1, KEEP_DEBUG(a0)
    move.l  GV_SCORE_HI, KEEP_HI(a0) ; the HUD's HI (Task 8; the table is kept where it lies)
    cmpa.l  #KEEP_AT_KAKUSHI, a1
    bne.s   .exit
    move.b  d0, KEEP_KENTRY(a0)     ; kakushi opens: its stage byte before
    bra.s   Keep_Seal
.exit:
    cmpa.l  #KEEP_AT_EXIT, a1
    bne.s   Keep_Seal
    cmp.b   KEEP_KENTRY(a0), d0
    beq.s   Keep_Seal
    st      KEEP_KSTAGE(a0)         ; kakushi changed the stage: kakushi set it last
    ; (on into Keep_Seal)

; Keep_Seal: the block's sum, the ranking's mark (the score table as it lies, with KEEP_HI) and
; the magic (a0 = SHIM_KEEP): valid from here. Whatever writes the block's own bytes (title.asm's and
; CONFIGURE's AUTO FIRE and FULL VIEW) seals it again: in title mode only, as every save (a demo
; never seals: its table, its HI are not the cabinet's to keep). Uses d0-d1.
Keep_Seal:
    bsr     Keep_Sum
    move.w  d0, KEEP_SUM(a0)
    bsr.s   Score_Sum
    move.w  d0, KEEP_SCORE_SUM(a0)
    move.l  #KEEP_MAGIC_VALUE, KEEP_MAGIC(a0)
    rts

; Keep_FullDefault: FULL VIEW's default into KEEP_FULLVIEW (a0 = SHIM_KEEP): the soft DIP's on an MVS (as
; AUTO FIRE's above), ON elsewhere (the user, 2026-12-27). A power-on's block takes it, and a demo's resume that finds the
; block invalid (Shim_Resume): the first demo shows the operator's setting. Every register kept.
Keep_FullDefault:
    clr.w   KEEP_FULLVIEW(a0)
    ifd     GRP_autofire
    tst.b   BIOS_MVS_FLAG
    beq.s   .on
    cmpi.b  #1, SOFT_DIP_FULLVIEW
    bne.s   .off
.on:
    move.b  #1, KEEP_FULLVIEW(a0)
.off:
    endif
    rts

; Score_Kept (Shim_Resume, before the game's RAM is set up): Z set when the ranking is kept: the
; block valid (Keep_Valid) and its mark the sum of the score table in place and KEEP_HI (Score_Sum:
; the BIOS's RAM test at power-on or a reset leaves the block invalid; a table changed after the
; last save -- the BIOS taking the machine in the name entry -- leaves the mark wrong). d0-d1/a0 used.
Score_Kept:
    bsr     Keep_Valid              ; a0 = SHIM_KEEP
    bne.s   .no
    bsr.s   Score_Sum
    cmp.w   KEEP_SCORE_SUM(a0), d0
.no:
    rts

; Score_Sum: d0.w = the sum of the score table's 120 words where it lies (GV_SCORE_TABLE) and of
; KEEP_HI's two (a0 = SHIM_KEEP). d1 used; every other register kept.
Score_Sum:
    move.l  a1, -(sp)
    move.w  KEEP_HI(a0), d0
    add.w   KEEP_HI+2(a0), d0
    lea     GV_SCORE_TABLE, a1
    moveq   #RAMIMAGE_SCORE_SIZE/2-1, d1
.add:
    add.w   (a1)+, d0
    dbra    d1, .add
    movea.l (sp)+, a1
    rts
    endif                           ; (GRP_title: the preserved block)

; ------------------------------------------------------------------------------
; Level 1: VBlank. While the BIOS is in control it gets the interrupt. Once the game runs:
; the frame counter, MFP GPIP's V-DISP bit (vertical blank starts), and what XSP's V-DISP
; interrupt did that the game can see (xsp.asm: the frame queue): the blank count + 1, every
; SHIM_XSP_VWAIT blanks the next finished frame shown (xsp_out and xsp_queue_wait wait on it).
; Then the picture, the VRAM ports' only user from here on: a new list's sprites (sprites.asm
; Spr_Upload; v0.10's per-list colours, palette.asm Pal_Take, went with the co-op plan's Task 2:
; v1.10's lists set none);
; the text sprites at the new list's view (text.asm Text_Follow) and the flash's first claim
; (palette.asm Flash_Early); unless a flash walk is due, the background's cells the game queued
; (sprites.asm Bg_Flush, Plan 3 Task 8: up to BG_BUDGET, not in a late VBlank) and the text
; model's changes (text.asm Text_Flush, which stops when the display begins); then XSP's blank routine, the background's heads
; from the scroll it leaves in the shadow (sprites.asm Bg_Heads; with XSP off, alone), the palette
; uploads it asks for and the colour cycle (palette.asm Pal_Blank around Xsp_Proc: in the lines
; left, never once the display has begun; the user's ruling of 2026-11-18: the text before the
; palette lap). SHIM_VBL_LINES keeps the most raster lines one VBlank took to there
; (the test and profile builds: shim.inc COST_START). Then the sound ring's new calls go to the
; Z80 (sound.asm Snd_Drain): no VRAM, so it may run on into the display; only here, in the game's
; part (BIOS_SYSTEM_MODE bit 7 set: the BIOS owns the Z80 otherwise). Last, the BIOS's SYSTEM_IO
; (bios.asm Bios_Frame: no VRAM either), which may not return: nothing is left to do after it.
; Settling (SHIM_BIOS_MODE 0: Shim_Boot's settle frames, and Shim_Resume until it writes the mode,
; the state being set up): the frame counter and SYSTEM_IO alone, so the BIOS sees every frame's
; coins (final review I1) and nothing acts on a state half made.
; ------------------------------------------------------------------------------
Shim_VBlank:
    btst    #7, BIOS_SYSTEM_MODE
    bne.s   .game
    jmp     SYSTEM_INT1
.game:
    PROF_ON PROF_VBL
    move.w  #IRQACK_VBLANK, REG_IRQACK
    move.b  d0, REG_WATCHDOG
    move.l  d0, -(sp)
    tst.w   SHIM_BIOS_MODE
    bne.s   .running
    addq.l  #1, SHIM_HEARTBEAT      ; settling
    bra     .quiet                  ; (a word: the test builds put more between)
.running:
    ifd     SHIM_TEST_LATE
    ; test build: a VBlank late on purpose (tests/neo/sprites.lua SP_LATE): its work waits
    ; until the line counter reaches SHIM_TEST_UNTIL, as when the game masked the interrupt --
    ; a line of the blank's first part ($1F0-$1FF: Task 8 fix round 2) or of its second or the
    ; display ($0F8 ..)
.late:
    tst.w   SHIM_TEST_UNTIL
    beq.s   .ontime
    bsr     Spr_Line
    cmpi.w  #LSPC_LINE_VBL, SHIM_TEST_UNTIL
    bhs.s   .first
    cmpi.w  #LSPC_LINE_VBL, d0
    bhs.s   .late                   ; still before the counter wraps
    cmp.w   SHIM_TEST_UNTIL, d0
    blo.s   .late
    bra.s   .ontime
.first:
    cmpi.w  #LSPC_LINE_VBL, d0
    blo.s   .ontime                 ; (wrapped past it)
    cmp.w   SHIM_TEST_UNTIL, d0
    blo.s   .late
.ontime:
    endif
    COST_START                      ; the line it began on (the cost: test builds)
    addq.l  #1, SHIM_HEARTBEAT
    bclr    #GPIP_VDISP, IOSH_E88001
    tst.w   SHIM_XSP_ON
    beq.s   .done
    ; XSP's V-DISP handler ($2E0CA-$2E138): its blank count, an unsigned word xsp_vsync compares
    ; with (XSP's wraps after 65,536 blanks, 18 minutes of XSP on without an xsp_vsync; this one
    ; stops at the top, every count below that the same) ...
    addq.w  #1, SHIM_VSYNC
    bne.s   .counted
    subq.w  #1, SHIM_VSYNC
.counted:
    ; ... and every SHIM_XSP_VWAIT blanks the next frame shown, when xsp_out has finished it (the
    ; frame after the one shown is not the one being written): one frame less queued
    subq.w  #1, SHIM_XSP_VCOUNT
    bne.s   .done
    move.w  SHIM_XSP_VWAIT, SHIM_XSP_VCOUNT
    move.w  SHIM_XSP_D, d0
    addq.w  #1, d0
    cmpi.w  #3, d0
    blo.s   .ring
    moveq   #0, d0
.ring:
    cmp.w   SHIM_XSP_W, d0
    beq.s   .done
    move.w  d0, SHIM_XSP_D
    subq.w  #1, SHIM_XSP_QUEUED
.done:
    bsr     Spr_Upload
    bsr     Text_Follow             ; the text sprites shown at the new list's view (text.asm: Task 10)
    tst.w   SHIM_XSP_ON             ; the screen flash's pass first (palette.asm Flash_Early: Plan 3
    beq.s   .noflash                ; Task 9 fix round 1, the user's ruling B), when the blank
    tst.l   SHIM_XSP_PROC           ; routine will run
    beq.s   .noflash
    bsr     Flash_Early
    btst    #7, SHIM_FLASH+1        ; (FLASH_WAIT: a walk due -- the cells and the text wait this
    beq.s   .noflash                ; VBlank: the flash first, the user's ruling of 2026-11-19 on
                                    ; review I3; the HUD up to 4 frames late next to a flash, 6 to
    cmpi.w  #TEXT_WAIT_TURN, SHIM_TEXT_WAIT     ; (the VBlank Spr_Upload gave the text: FULL VIEW Task 8)
    beq.s   .flashtext
    tst.b   SHIM_TEXT_HUDANY        ; back-to-back ones) but a HUD cell of play waiting takes the lines the
    beq.s   .flashcut               ; walk leaves (FULL VIEW Task 5: Text_Room keeps FLASH_LAP_ROOM, a whole
    tst.w   SHIM_VIEW_PLAY          ; walk, off them; a blank with no new list has some 10 more). Ten digits
    beq.s   .flashcut               ; changed at once did not fit in the one free blank between two flashes,
.flashtext:
    bsr     Text_Flush              ; and the rest came 8 to 11 frames late at an unlucky phase
    bra.s   .flashcut
.noflash:
    bsr     Bg_Work                 ; the background's cells: after the sprites, before the text and
                                    ; the palette lap, which takes what is left (Task 8)
    bsr     Text_Flush
.flashcut:
    tst.b   SHIM_FULL               ; a squeezed picture: the VBlanks the text has waited (Spr_Upload gives it
    beq.s   .nowait                 ; one after TEXT_WAIT_MAX)
    tst.l   SHIM_TEXT_COLS
    bne.s   .waits
    tst.w   SHIM_TEXT_SPRDIRTY
    bne.s   .waits
    clr.w   SHIM_TEXT_WAIT
    bra.s   .nowait
.waits:
    clr.b   SHIM_TEXT_WAIT          ; (TEXT_WAIT_TURN)
    addq.w  #1, SHIM_TEXT_WAIT
.nowait:
    COST_END SHIM_VBL_LINES
    tst.w   SHIM_XSP_ON
    beq.s   .noproc
    tst.l   SHIM_XSP_PROC
    beq.s   .noproc
    bsr     Pal_Blank               ; XSP's blank routine (the game's: its RAM, every blank), the
    bra.s   .proc                   ; heads, then the colours it asks for, in the lines left
.noproc:
    bclr    #1, SHIM_FLASH+1        ; (no flash without the routine: FLASH_HIDE off)
    bsr     Bg_Heads                ; no blank routine: the heads from the shadow as it stands (with
.proc:                              ; BG_HEADS_ROOM lines left: sprites.asm)
    move.l  SHIM_SND_COUNT, d0      ; sound calls since the last drain: to the Z80 (sound.asm;
    cmp.l   SHIM_SND_DONE, d0       ; no VRAM: after the blank's work, outside its cost)
    beq.s   .quiet
    bsr     Snd_Drain
.quiet:
    bsr     Bios_Frame              ; last: SYSTEM_IO may not return (bios.asm)
    move.l  (sp)+, d0
    PROF_OFF PROF_VBL
    rte

; Xsp_Proc (Shim_VBlank, XSP on): the routine xsp_vproc_set gave, called as XSP's V-DISP handler
; calls it ($2E1FA-$2E208): the param of the frame shown pushed (its xsp_out2's; xsp_out's 0).
; v1.10's $5A3A writes game RAM every blank (the blank count $4A0CC the play loop's pacing reads,
; the flash, the palette requests: tools/v110.py TIMING). Every register kept (the routine, game
; code, may change any but d3-d7/a3-a6, XC's; XSP saves them all).
Xsp_Proc:
    movem.l d0-d7/a0-a6, -(sp)
    move.w  SHIM_XSP_D, d0
    add.w   d0, d0
    add.w   d0, d0
    lea     SHIM_XSP_PARAM, a0
    move.l  (a0,d0.w), -(sp)
    movea.l SHIM_XSP_PROC, a0
    jsr     (a0)
    addq.l  #4, sp
    movem.l (sp)+, d0-d7/a0-a6
    rts

; ------------------------------------------------------------------------------
; Level 2: the LSPC timer, GPIP_BLANK_LINES lines into the frame: the display period starts
; (GPIP bit 4 back to 1: the game's V-DISP poll $1F92 sees the blank end).
; ------------------------------------------------------------------------------
Shim_Level2:
    PROF_ON PROF_L2
    move.w  #IRQACK_TIMER, REG_IRQACK
    bset    #GPIP_VDISP, IOSH_E88001
    PROF_OFF PROF_L2
    rte

; ------------------------------------------------------------------------------
; Shim_WaitVBlank: wait for the next VBlank, kicking the watchdog. All registers kept.
; A caller whose SR masks the VBlank would wait forever: that is a call fault.
; ------------------------------------------------------------------------------
Shim_WaitVBlank:
    move.l  d0, -(sp)
    move.w  sr, d0
    andi.w  #$0700, d0
    bne.s   .masked
    PROF_ON PROF_WAIT
    move.l  SHIM_HEARTBEAT, d0
.wait:
    move.b  d0, REG_WATCHDOG
    cmp.l   SHIM_HEARTBEAT, d0
    beq.s   .wait
    move.l  (sp)+, d0
    PROF_OFF PROF_WAIT
    rts
.masked:
    move.l  (sp)+, d0
    movea.l (sp), a0                ; the caller
    move.l  #FAULT_WAIT_MASKED, d7
    bra     Shim_CallFault

    ifd     GRP_sound
; ------------------------------------------------------------------------------
; Shim_BlankWait (v1.10 Plan 4 Task 6, hook group sound; link.py SHIM_ENTRIES BlankWait): the game's
; blank wait $2FF62(n), whole -- n + 1 vertical blanks, each one a wait while GPIP's V-DISP bit is
; 0 (in blank) then while it is 1 (the display), on the shim's GPIP model (IOSH_E88001: the VBlank
; clears the bit, the LSPC timer sets it GPIP_BLANK_LINES lines later), as the original polls it --
; and one game step for _ADPCMSNS's busy model (SE_TICK) a blank waited: its tick outside play (every
; menu: the title, CONFIGURE, kakushi, the name entry; the play loop's stage start and game over:
; docs/notes/v110-sound.md "The busy model's tick"). The tick is at each pass's start, its flags
; kept (the stack's word): d1, d0 and the flags as $2FF62 leaves them (d1.w = -1, Z set by its last
; poll; N and Z of n, V and C clear from its first move). The game's own pause (v110.PAUSE loop:
; its caller's return address in PAUSE_LOOP_LO-PAUSE_LOOP_HI; v1.10 Plan 5 Task 9, the ruling of
; Task 1's review I5) waits its blanks with no tick (.paused): the paused frames are no game steps,
; so the busy model holds (and with it _ADPCMSNS's answers and $8401C after the pause, as in a
; replay that pauses: make lockstep-pause); and it counts them on the heartbeat, not on the GPIP
; model, whose poll misses a blank whenever the VBlank interrupt runs past GPIP_BLANK_LINES (most
; frames of play: a bomb's flash every frame of it).
; ------------------------------------------------------------------------------
PAUSE_LOOP_LO   EQU GAME_ROM+$3B92  ; the pause's loop (v110.PAUSE loop: [lo, hi))
PAUSE_LOOP_HI   EQU GAME_ROM+$3C06
Shim_BlankWait:
    PROF_ON PROF_WAIT
    cmpi.l  #PAUSE_LOOP_LO, (sp)
    blo.s   .ticked
    cmpi.l  #PAUSE_LOOP_HI, (sp)
    blo.s   .paused                 ; the pause's blanks: no tick
.ticked:
    move.w  6(sp), d1               ; n
.pass:
    move.w  sr, -(sp)
    SE_TICK
    move.w  (sp)+, ccr
.blank:
    btst    #GPIP_VDISP, IOSH_E88001
    beq.s   .blank                  ; in blank: wait for the display
.disp:
    btst    #GPIP_VDISP, IOSH_E88001
    bne.s   .disp                   ; the display: wait for the next blank
    dbra    d1, .pass
    PROF_OFF PROF_WAIT
    rts
.paused:
    move.l  d0, -(sp)               ; n + 1 VBlanks counted on the heartbeat, not polled on the
    move.w  10(sp), d1              ; GPIP model: the paused screen's VBlank (a flash's palettes)
    move.l  SHIM_HEARTBEAT, d0      ; may run past GPIP_BLANK_LINES, the LSPC timer then setting
.pbeat:                             ; the bit again before a poll could see it clear, and the poll
    cmp.l   SHIM_HEARTBEAT, d0      ; would wait for a lighter VBlank (none while a flash runs);
    beq.s   .pbeat                  ; no tick
    move.l  SHIM_HEARTBEAT, d0
    dbra    d1, .pbeat
    movem.l (sp)+, d0               ; (no flags)
    tst.w   6(sp)                   ; the flags as $2FF62 leaves them: N of n, V and C clear ...
    ori.b   #4, ccr                 ; ... Z set (its last poll's); d1.w = -1
    PROF_OFF PROF_WAIT
    rts
    endif

; ------------------------------------------------------------------------------
; Shim_CallFault: a call the shim does not serve. d7.l = its number (the F-line word, or
; FAULT_IOCS + fn, ...), a0 = where it was made, d1 = the caller's d1 (or an argument).
; Stores vector 0 and the number at SHIM_FAULT and halts, kicking the watchdog.
; ------------------------------------------------------------------------------
Shim_CallFault:
    move.w  #$2700, sr
    move.l  a0, SHIM_FAULT_PC
    move.l  d1, SHIM_FAULT_ARG
    clr.l   SHIM_FAULT
    move.l  d7, SHIM_FAULT+4
.halt:
    move.b  d0, REG_WATCHDOG
    bra.s   .halt
